"""The Toolsmith: when something took long, he builds a small tool for it, tries it out and asks for the Monarch's yes.
The next time it needs no thinking any more.

A tool is a list of known steps with open places such as {city}. It is never program code. The strong brain only proposes how
to say it and which parts may change; plain code checks every part of it against what really happened, and tries it out."""
import difflib
import logging
import re
import threading
import time
from urllib.parse import quote, quote_plus, unquote_plus

from .. import rules, simple
from ..brain import NoBrain, calls
from . import checker
from .ghosts import Ghost, Work
from .web import Lost

log = logging.getLogger("igris")
SLOW = 9.0         # seconds: what took longer is worth a tool
SHOW = 12          # tools that the brain gets to see
A_DAY = 6          # tools he offers in one day at most
PAUSE = 1.0        # before he starts to build, so that the Monarch gets his answer first

MAKE = {"type": "function", "function": {"name": "tool", "description": "The tool, or useful false.", "parameters": {"type": "object", "required": ["useful"], "properties": {
    "useful": {"type": "boolean", "description": "false when the owner will hardly ask for this kind of thing again"},
    "name": {"type": "string", "description": "What it does, in three to six simple words"},
    "say": {"type": "array", "items": {"type": "string"}, "description": "Two to five short sentences the owner could say for it, with {slots}. Example: gold price in {city}"},
    "slots": {"type": "array", "items": {"type": "object", "properties": {
        "slot": {"type": "string", "description": "One short word, such as city"}, "was": {"type": "string", "description": "Its words this time, exactly as the owner said them"},
        "other": {"type": "string", "description": "Another common value, to try the tool with"}}}, "description": "Only the parts that the owner would change next time. Empty when nothing changes."},
    "question": {"type": "string", "description": "For a question: the whole question with {slots}"},
    "steps": {"type": "array", "items": {"type": "object", "properties": {"step": {"type": "integer"}, "name": {"type": "string"}, "text": {"type": "string"}}},
              "description": "For work on the screen: the numbers of the steps that are needed, in order and without detours. name and text only where a {slot} belongs in them, or where a shorter fixed part of the name is enough."},
    "last": {"type": "string", "description": "For work on the screen: one short sentence to say when it is done, with {slots}"},
    "read": {"type": "boolean", "description": "For work on the screen: true when the owner wanted to know something that has to be read from the screen at the end"}}}}}

ASK = """You help Igris, an assistant on a Windows laptop, to turn work that was done once into a small tool, so that the next time is quick.
The owner said: {said}
{what}
Answer with one call of the function tool. Keep it simple and general: the owner should be able to use it again with other words in the {{slots}}."""

_NUMBER = re.compile(r"(?:[₹$€£]|rs\.?|inr)?\s?\d(?:[\d,.:]*\d)?(?:\s?(?:%|°\s?[cf]?|[ap]\.m\.|[ap]m\b))?", re.I)
_GAPS = {"+": quote_plus, "%20": quote, "-": lambda t: quote(re.sub(r"\s+", "-", t)), "_": lambda t: quote(re.sub(r"\s+", "_", t)), "": lambda t: quote(re.sub(r"\s+", "", t))}
_CASES = {"small": str.lower, "title": str.title, "same": str}
_STYLES = {f"{c} {g}".strip(): (lambda t, case=case, gap=gap: gap(case(t))) for c, case in _CASES.items() for g, gap in _GAPS.items()}  # how an address writes New Delhi: new-delhi, New+Delhi, NewDelhi


class Broken(Exception):
    """A tool does not fit the page or the screen any more."""


# ---- saying it ------------------------------------------------------------
def pattern(say: str):
    """'gold price in {city}' as something that can be compared with what the Monarch says, or None when it is too general."""
    parts = re.split(r"\{(\w+)\}", say)
    fixed = [w for w in simple.plain(" ".join(parts[::2])).split() if len(w) > 2 and w not in ("the", "for", "and", "what", "how", "open", "show", "tell", "find", "get", "please", "with", "from")]
    if len(fixed) < (2 if len(parts) > 1 else 1) or len(parts) > 7 or len(set(parts[1::2])) < len(parts) // 2:
        return None
    out = ""
    for i, p in enumerate(parts):
        out += f"(?P<{p}>.{{2,200}}?)" if i % 2 else r"\s*".join(re.escape(w) for w in [" ".join(simple.plain(p).split())])
        out += r"\s*"
    return re.compile(r"\s*" + out.replace(r"\ ", r"\s+") + "$", re.I)


def fill(text: str, slots: dict) -> str:
    """Put the words into the open places. In an address they are written the way the address needs it."""
    def one(m):
        value = str(slots.get(m[1], ""))
        return _STYLES[m[2]](value) if m[2] is not None else value
    return re.sub(r"\{(\w+)(?::([^{}]*))?\}", one, text)


def open_places(url: str, slots: dict) -> str:
    """The address with its changing parts opened: .../hyderabad.html becomes .../{city:-}.html"""
    for name, was in slots.items():
        for style, write in _STYLES.items():
            part = write(was)
            at = url.rfind(part)
            if len(part) > 2 and at > 8 and "/" in url[8:at + 1]:
                url = url[:at] + "{" + name + ":" + style + "}" + url[at + len(part):]
                break
    return url


# ---- finding the answer without thinking ------------------------------------
def _shape(number: str) -> str:
    """What kind of number it is: a price, a time, a percentage."""
    n = number.strip().lower()
    return ("money" if re.match(r"[₹$€£]|rs|inr", n) else "") + ("time" if ":" in n or re.search(r"[ap]\.?m", n) else "") + ("%" if "%" in n else "") + ("." if re.search(r"\.\d", n) else "")


def places(answer: str, question: str, lines: list):
    """How to find every number of the answer again: the words that stand before it on the page. None when one of them has no clear place."""
    asked, out, cut = re.sub(r"[\s,]", "", question), [], []
    for m in _NUMBER.finditer(answer):
        digits = re.sub(r"[^\d.:]", "", m[0]).strip(".:")
        if digits in asked:
            continue  # a part of the question, such as 2 litres
        rows = [(i, line, [n for n in _NUMBER.finditer(line) if re.sub(r"[^\d.:]", "", n[0]).strip(".:") == digits]) for i, line in enumerate(lines)]
        if len(digits) < 3 and not _shape(m[0]) and any(line[n.end():n.end() + 1].isalpha() for _, line, hits in rows for n in hits):
            continue  # a part of a name, such as 24K gold
        for i, line, hits in rows:
            if not hits:
                continue
            n = hits[0]
            left = re.sub(r"\[\d+[^\]]*\]|[|•·]", " ", line[:n.start()])
            label = " ".join(re.split(r"\d", left)[-1].split())[-50:]
            back = 0
            while len(label) < 4 and back < 3 and i - back > 0:  # the words stand in a line above
                back += 1
                label = " ".join(re.sub(r"\[\d+[^\]]*\]|[|•·]", " ", lines[i - back]).split())[-50:]
                if re.search(r"\d{3}|\d[:.]\d", label):
                    label = ""
            if len(label) > 3:
                nth = sum(label.lower() in " ".join(re.sub(r"\[\d+[^\]]*\]|[|•·]", " ", x).split()).lower() for x in lines[:i - back])
                out.append({"label": label, "nth": nth, "shape": _shape(n[0])})
                cut.append(m.span())
                break
        else:
            return None
    if not out:
        return None
    say, last = "", 0
    for i, (a, b) in enumerate(cut):
        say += answer[last:a] + (" " if answer[a:a + 1] == " " else "") + "{#" + str(i) + "}"
        last = b
    return {"say": say + answer[last:], "values": out}


def pick(recipe: dict, lines: list, slots=None) -> str:
    """The answer, straight from the same places of the page. Raises Broken when something is not where it was."""
    clean, found = [" ".join(re.sub(r"\[\d+[^\]]*\]|[|•·]", " ", x).split()) for x in lines], []
    for v in recipe["values"]:
        label = fill(v["label"], slots or {}).lower()
        rows = [i for i, x in enumerate(clean) if label in x.lower()]
        if len(rows) <= v["nth"]:
            raise Broken(f"\"{label}\" is not on the page any more")
        i = rows[v["nth"]]
        text = clean[i][clean[i].lower().index(label) + len(label):] + "\n" + "\n".join(clean[i + 1:i + 4])
        hit = next((n for n in _NUMBER.finditer(text) if _shape(n[0]) == v["shape"]), None)
        if not hit:
            raise Broken(f"there is no number after \"{label}\"")
        found.append(hit[0].strip())
    return re.sub(r"\{#(\d+)\}", lambda m: found[int(m[1])], recipe["say"])


class Toolsmith:
    def __init__(self, me):
        self.me, self.building = me, threading.Lock()
        self.offers = [t["id"] for t in me.mem.tools(0)][-1:]  # the last one that got no answer is offered once more

    # ---- using tools
    def rows(self):
        return self.me.mem.tools()

    def match(self, text):
        """The tool that the Monarch means with these words, as a job, or None."""
        said = " ".join(re.sub(r"[^\w\s:'.@+-]", " ", re.sub(r"(?i)\b(?:igris|please|hey|okay|ok)\b|[.?!,]+(?=\s|$)", " ", text)).split())
        for t in self.rows():
            for say in t["recipe"]["say"]:
                p = pattern(say)
                m = p and p.match(said)
                if m:
                    return [("run_tool", {"id": t["id"], "slots": {k: v.strip().title() if v.isupper() else v.strip() for k, v in m.groupdict().items()}})]
        return None

    def functions(self):
        """The tools as the brain sees them, for when the Monarch says it in other words."""
        return [{"type": "function", "function": {"name": f"tool_{t['id']}", "description": f"Your own quick tool: {t['name']}. The Monarch says for example: {t['recipe']['say'][0]}", "parameters": {
            "type": "object", "required": list(t["recipe"]["slots"]), "properties": {k: {"type": "string", "description": f"for example {v}"} for k, v in t["recipe"]["slots"].items()}}}} for t in self.rows()[:SHOW]]

    def run(self, i, slots):
        """Use one tool. Returns what to say. When it does not fit any more, the team does the work in the usual way."""
        t = self.me.mem.tool(i)
        if not t:
            return "I do not have that tool any more."
        r, began = t["recipe"], time.time()
        slots = {k: " ".join(str(slots.get(k) or v).split())[:300] for k, v in r["slots"].items()}
        if r["kind"] == "screen":
            return self._run_screen(t, slots)
        question = fill(r["question"], slots)
        rules.check("look_up", {"question": question})
        try:
            said = self.web(r, slots)
        except (Broken, Lost) as e:
            log.info("toolsmith: tool %d: %s", i, e)
            self.me.mem.change_tool(i, bad=t["bad"] + 1)
            return self.me.look_up([{"question": question, "address": fill(r["address"], slots)}])[0]["said"]
        took = time.time() - began
        self.me.mem.change_tool(i, uses=t["uses"] + 1, bad=0, seconds=round(t["seconds"] * .6 + took * .4, 1))
        log.info("toolsmith: tool %d answered in %.1f s", i, took)
        return said

    def web(self, r, slots, halt=None):
        """The answer of a web tool, without a brain."""
        url, team = fill(r["address"], slots), self.me.ghosts
        rules.check_ghost({"do": "open", "text": url}, "", {})
        tab = team.browser.tab(team.stage)
        try:
            page, end = tab.go(url, 7, halt), time.time() + 2.5
            while True:
                try:
                    return fill(pick(r["pick"], page["lines"], slots), slots)
                except Broken:
                    if time.time() > end or halt and halt.is_set():
                        raise
                time.sleep(.15)  # some pages write their numbers a little later
                page = tab.read()
        finally:
            tab.close()

    def _run_screen(self, t, slots):
        from . import screen
        me, r = self.me, t["recipe"]
        if me.task and me.task.on_screen:
            return "I am still busy with the last task. Say stop if I should leave it."
        if not me.laptop():
            return "For that I need a Windows laptop."
        steps = [{**s, "name": fill(s["name"], slots), "text": fill(s["text"], slots)} for s in r["steps"]]
        a = screen.Agent(me, fill(r["task"], slots), me.laptop(), steps, fill(r["last"], slots))
        a.tool, a.read = t["id"], r.get("read")
        a.start()
        return ""

    def broke(self, agent):
        t = self.me.mem.tool(getattr(agent, "tool", 0))
        if t:
            self.me.mem.change_tool(t["id"], bad=t["bad"] + 1)

    # ---- building tools
    def consider(self, text, found, seconds, times):
        """After an answer from the internet: is this worth a tool? found: what the helper brought back."""
        if (seconds < SLOW and times < 2) or not found.get("sure") or not found.get("host") or self._have(text) or self._tired():
            return
        threading.Thread(target=self._quietly, args=(self.make_web, text, found, seconds), daemon=True).start()

    def consider_screen(self, text, agent, seconds, times=1):
        """The same after work on the screen."""
        if not agent.good or agent.steps or len(agent.trail) < 2 or seconds < SLOW and agent.looks < 3 and times < 2 or self._have(text) or self._tired():
            return
        threading.Thread(target=self._quietly, args=(self.make_screen, text, agent.task, agent.trail, seconds), daemon=True).start()

    def _have(self, text):
        return bool(self.match(text)) or any(difflib.SequenceMatcher(None, simple.plain(text), t["recipe"]["text"]).ratio() > .9 for t in self.me.mem.tools(None))

    def _tired(self):
        return sum(time.time() - t["at"] < 86400 for t in self.me.mem.tools(None)) >= A_DAY

    def _quietly(self, make, *a):
        with self.building:
            try:
                time.sleep(PAUSE)
                t = make(*a)
                if t:
                    self.offers.append(t)
            except (NoBrain, Lost, Broken, rules.Refused) as e:
                log.info("toolsmith: no tool, %s", e)
            except Exception:
                log.exception("toolsmith")

    def _plan(self, said, what):
        a = self.me.brain.ask([{"role": "user", "content": ASK.format(said=said, what=what)}], tools=[MAKE], strong=True, must=True)
        d = next((args for _, args in calls(a) if args), None)
        if not d or not d.get("useful"):
            raise Broken("the brain thinks that it is not worth it")
        slots, text = {}, simple.plain(said)
        others = {}
        for s in d.get("slots") or []:
            name, was = re.sub(r"\W", "", str(s.get("slot") or "")).lower()[:20], " ".join(str(s.get("was") or "").split())
            if re.fullmatch(r"[a-z]\w*", name) and len(was) > 1 and simple.plain(was) in text and len(slots) < 3:
                slots[name], others[name] = was, " ".join(str(s.get("other") or "").split())[:60]
        return d, slots, others

    @staticmethod
    def _sayings(d, said, slots):
        """How it can be said. The Monarch's own words of today always work again."""
        own = simple.plain(said)
        for k, was in slots.items():
            own = re.sub(r"\b" + re.escape(simple.plain(was)) + r"\b", "{" + k + "}", own, count=1)
        out = []
        for s in [own, *(d.get("say") or [])]:
            s = " ".join(str(s).split())[:150]
            used = set(re.findall(r"\{(\w+)\}", s))
            if used == set(slots) and pattern(s) and s.lower() not in [x.lower() for x in out]:
                out.append(s)
        if not out:
            raise Broken("there is no clear way to say it")
        return out[:6]

    def make_web(self, said, found, before):
        """A tool for a question: one page, and the places on it where the answer stands."""
        team, began = self.me.ghosts, time.time()
        rules.check_page(found["url"])
        tab = team.browser.tab(team.stage)
        try:
            page = tab.go(found["url"], 8)
        finally:
            tab.close()
        where = places(found["answer"], found["question"], page["lines"])
        if not where:
            raise Broken("the answer has no clear place on the page")
        d, slots, others = self._plan(said, f"The question was: {found['question']}\nThe answer: {found['answer']}\nIt stood on this page: {found['url']} ({page['title'][:90]})")
        address = open_places(found["url"], slots)
        slots = {k: v for k, v in slots.items() if "{" + k + ":" in address}
        r = {"kind": "web", "text": simple.plain(said), "slots": slots, "address": address, "question": " ".join(str(d.get("question") or found["question"]).split())[:300], "pick": where}
        if set(re.findall(r"\{(\w+)\}", r["question"])) != set(slots):
            r["question"] = found["question"]
            for k, v in slots.items():
                r["question"] = re.sub(re.escape(v), "{" + k + "}", r["question"], flags=re.I)
        for k, v in slots.items():
            for part in (r["pick"], *r["pick"]["values"]):
                part.update({w: re.sub(re.escape(v), "{" + k + "}", part[w], flags=re.I) for w in ("say", "label") if w in part})
        r["say"] = self._sayings(d, said, slots)
        # the trial: once with the words of today, once with other words
        began = time.time()
        again = self.web(r, slots)
        took = time.time() - began
        if checker.unfounded(again, found["answer"] + " " + "\n".join(page["lines"])):
            raise Broken("the trial gave other numbers")
        tried = list(slots.values())
        if slots:
            other = {k: others[k] for k in slots}
            if not all(other.values()) or not self._right(r, other):
                log.info("toolsmith: it works only for the words of today")
                fixed = {**r, "address": fill(address, slots), "question": fill(r["question"], slots), "slots": {}, "pick": {"say": fill(r["pick"]["say"], slots), "values": [{**v, "label": fill(v["label"], slots)} for v in r["pick"]["values"]]}}
                r = {**fixed, "say": self._sayings({"say": []}, said, {})}
                tried = []
            else:
                tried += list(other.values())
        if took > before * .6:
            raise Broken("it is not faster")
        name = " ".join(str(d.get("name") or "").split())[:60] or simple.plain(said)[:60]
        log.info("toolsmith: a new tool, %.1f s instead of %.1f s", took, before)
        r["tried"] = tried
        return self.me.mem.add_tool(name, r, round(took, 1), round(before, 1))

    def _right(self, r, slots):
        """Does the tool also work with other words? The Checker, or a helper who reads the same page, looks at the answer."""
        try:
            said = self.web(r, slots)
            question, url = fill(r["question"], slots), fill(r["address"], slots)
            g = Ghost(self.me.ghosts, question, address=url)
            try:
                g._keep(*g._ahead(url))
                verdict = checker.answer(self.me.brain, question, said, g._text()).get("right")
                if verdict is None:
                    verdict = 0.0 if checker.unfounded(str(g._think().get("answer") or ""), said) else 1.0
            finally:
                for t in g.tabs:
                    t.close()
            log.info("toolsmith: trial with other words, %.2f", verdict)
            return verdict >= .6
        except (Broken, Lost, NoBrain, rules.Refused) as e:
            log.info("toolsmith: trial with other words: %s", e)
            return False

    def make_screen(self, said, task, trail, before, watched=False):
        """A tool for work on the screen: only steps that were really done, by the names of the buttons."""
        rows = "\n".join(f"{i}. {s['do']} {s['kind']} \"{s['name'][:70]}\"" + (f" text \"{s['text'][:120]}\"" if s["text"] else "") + f" (window: {s['window'].split(' | ')[0][:50]})" for i, s in enumerate(trail, 1))
        d, slots, _ = self._plan(said, f"The task was: {task}\n{'The owner did it by hand, and these were the steps' if watched else 'These steps were done on the screen'}:\n{rows}")
        steps = []
        for w in d.get("steps") or []:
            i = w.get("step") if isinstance(w, dict) else None
            if not isinstance(i, int) or not 0 < i <= len(trail) or steps and i <= steps[-1]["was"]:
                continue
            s = trail[i - 1]
            name, text = " ".join(str(w.get("name") or s["name"]).split()), str(w.get("text") or s["text"])
            if fill(name, slots).casefold() not in s["name"].casefold() or len(fill(name, slots)) < min(3, len(s["name"])):  # a step may only press what was pressed before
                name = s["name"]
            if fill(text, slots).casefold().strip() != s["text"].casefold().strip():
                text = s["text"]
            steps.append({"do": s["do"], "kind": s["kind"], "name": name, "text": text, "was": i, **({"at": s["at"]} if "at" in s else {})})
        if not steps or any("at" in s for s in steps) and len(steps) < 2:
            raise Broken("there were no steps to repeat")
        used = set(re.findall(r"\{(\w+)\}", " ".join(s["name"] + s["text"] for s in steps)))
        slots = {k: v for k, v in slots.items() if k in used}
        last = " ".join(str(d.get("last") or "It is done.").split())[:200]
        last = last if set(re.findall(r"\{(\w+)\}", last)) <= set(slots) else "It is done."
        r = {"kind": "screen", "text": simple.plain(said), "slots": slots, "steps": steps, "last": last, "read": d.get("read") is True, "task": task, "say": self._sayings(d, said if not watched else d.get("name") or said, slots) if not watched else self._watched(d, said, slots)}
        for k, v in slots.items():
            r["task"] = re.sub(re.escape(v), "{" + k + "}", r["task"], flags=re.I)
        name = " ".join(str(d.get("name") or "").split())[:60] or simple.plain(said)[:60]
        return self.me.mem.add_tool(name, r, 0, round(before, 1))

    def _watched(self, d, said, slots):
        """What he learned by watching gets its words from the brain, and from the Monarch when he gave it a name."""
        say = [*([said] if len(simple.plain(said).split()) > 1 else []), *(d.get("say") or []), str(d.get("name") or "")]
        out = [s for s in dict.fromkeys(" ".join(str(s).split())[:150] for s in say) if set(re.findall(r"\{(\w+)\}", s)) == set(slots) and pattern(s)]
        if not out:
            raise Broken("there is no clear way to say it")
        return out[:6]

    # ---- the Monarch's yes
    def words(self, t):
        """The question for a new tool."""
        r = t["recipe"]
        example = fill(r["say"][0], r["slots"])
        if r["kind"] == "web":
            tried = f" I tried it with {' and '.join(r['tried'][:2])}." if r.get("tried") else " I tried it, and it works."
            return f"I built a tool: {t['name']}. Say \"{example}\", and it takes about {max(1, round(t['seconds']))} second{'s' * (round(t['seconds']) > 1)} instead of {round(t['before'])}.{tried} Shall I keep it?"
        eyes = f" At the end I read the answer, and for that the screen goes to {self.me.brain.eyes()}." if r.get("read") and self.me.brain.eyes() else ""
        return f"I can do this by myself now: {t['name']}. Say \"{example}\", and I do the {len(r['steps'])} steps without thinking.{eyes} The first time is the test. Shall I keep it?"
