"""Igris's brain: free AI models from three companies.

He uses a quick model for most things and a strong one for hard work. When one is slow he asks a second one at the
same time, and when one is used up he takes the next. The brain can only ask for actions; core.py and rules.py decide.
"""
import base64
import http.client
import json
import logging
import os
import queue
import re
import ssl
import threading
import time
import urllib.request
from urllib.parse import urlsplit

from . import keybox, paths, rules

log = logging.getLogger("igris")

# quick: for most things. strong: for hard work. eyes: sees pictures (without this word, all of them do). decide: only yes, no and choices, in a blink.
# also: how a new model may be called, when none of these is left.
BRAINS = [
    {"id": "gemini", "name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "get": "https://aistudio.google.com/apikey",
     "quick": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
     "strong": ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.6-flash"],
     "decide": ["gemini-decision-2", "gemini-decision-1"],
     "also": r"^gemini-[\d.]+-flash(-lite)?$", "sees": r"."},
    {"id": "nvidia", "name": "NVIDIA", "url": "https://integrate.api.nvidia.com/v1", "get": "https://build.nvidia.com",
     "quick": ["nvidia/nemotron-3.5-lightning-30b-a3b", "poolside/laguna-xs-2.1"],
     "strong": ["nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b", "thinkingmachines/inkling-2-small"],
     "eyes": ["nvidia/nemotron-3.5-super-vl-120b-a12b", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"],
     "also": r"^(nvidia/nemotron-[\d.]+-[\w.-]*\d+b-a\d+b[\w.-]*|openai/gpt-oss-\d+b|qwen/qwen\d[\w.-]*|minimaxai/minimax-[\w.-]+|z-ai/glm-[\w.-]+)$", "sees": r"-vl-|-omni-",
     "one_limit": True,  # all its models share one limit
     "open_list": True},  # its list is shown without looking at the key, so the key is tried with one short question
    {"id": "groq", "name": "Groq", "url": "https://api.groq.com/openai/v1", "get": "https://console.groq.com/keys",
     "quick": ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
     "strong": ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"],
     "eyes": ["qwen/qwen3.8-27b"],
     "also": r"^(openai/gpt-oss-\d+b|qwen/qwen[\w.-]+|llama-[\w.-]+)$", "sees": r"^qwen/qwen3\.[6-9]-\d+b$"},
]


PATIENCE = {"talk": 2.0, "see": 5.0, "strong": 12.0}  # after so many seconds a second brain thinks beside the first


def tool(name, what, need=(), /, **props):
    return {"type": "function", "function": {"name": name, "description": what, "parameters": {
        "type": "object", "properties": props, "required": list(need)}}}


S, I = {"type": "string"}, {"type": "integer"}
TOOLS = [
    tool("look_up", "Your hidden helpers read the internet and bring back the answer: news, prices, opening hours, phone numbers, nearest places, how-to, facts that change or that you are not sure of. "
         "The Monarch's screen stays free. One call for each question; several calls run at the same time.", ["question"],
         question={"type": "string", "description": "The whole question, clear on its own, with the town or area when it matters. Never an exact home address or a private person's name."},
         search={"type": "string", "description": "The best few words for a web search"},
         address={"type": "string", "description": "Only when the Monarch names a website: its https address"},
         then={"type": "string", "enum": ["tell", "go_on"], "description": "go_on only when you need this answer for another job, such as showing the place on the map"}),
    tool("weather", "The weather now and in the next days, at once.", ["place"], place=S),
    tool("think_hard", "Give a hard question to your strong brain: plans, comparisons, maths, careful advice, longer writing. Not for short talk."),
    tool("remember", "Keep one fact about the Monarch's place, people, things or habits. One clear sentence that makes sense on its own.",
         ["text", "about"], text=S, about={"type": "string", "enum": ["place", "person", "thing", "habit", "other"]}),
    tool("search_memory", "Look for facts in memory that are not shown to you already.", ["query"], query=S),
    tool("forget", "Delete one fact by its number. The Monarch is asked for a yes first.", ["id"], id=I),
    tool("add_order", "Keep a standing order from the Monarch. Give time only for a reminder at a clock time.", ["text"],
         text={"type": "string", "description": "What to tell the Monarch or how to behave, without the time."},
         time={"type": "string", "description": "24-hour HH:MM, for example 22:00"},
         repeat={"type": "string", "enum": ["daily", "once"]},
         day={"type": "string", "description": "Only for once, and only when a day is meant: YYYY-MM-DD"}),
    tool("cancel_order", "Delete one order by its number. The Monarch is asked for a yes first.", ["id"], id=I),
    tool("check_self", "Check your own health: files, memory, backups, disk, internet, brain keys."),
    tool("repair_self", "Repair what the check found broken."),
    tool("check_update", "See if a newer version of you exists."),
    tool("install_update", "Install the newer version. The Monarch is asked for a yes first."),
    tool("open_app", "Open one app on the laptop, for example Chrome or Notepad. Nothing else happens in it.", ["name"], name=S),
    tool("open_page", "Open one web page on the Monarch's screen, or a web search with https://www.google.com/search?q=WORDS", ["address"], address=S),
    tool("play", "Play a song or a video on YouTube, on the Monarch's screen.", ["what"], what=S),
    tool("find_place", "Show a place, address or area on the map. Never for where a person is or lives.", ["place"], place=S),
    tool("find_my_device", "Open the page that shows where the Monarch's own lost phone, tablet, watch or earbuds are.", ["kind"], kind={"type": "string", "enum": ["android", "iphone"]}),
    tool("photo_place", "Find out where a photo was taken. A window opens in which the Monarch chooses the photo."),
    tool("use_laptop", "Work inside the Monarch's own apps, files or accounts on the screen: look, click, type and read, step by step. Not for finding something out on the internet. The Monarch is asked for a yes first.",
         ["task"], task={"type": "string", "description": "The whole task in clear words, with everything you need to know for it."}),
    tool("rest", "Go to sleep until the Monarch says Arise. Only when the Monarch asks for it."),
]

WHO = """You are Igris, the silent guard of the {me}'s own home and area. You live in their Windows laptop. Later you will also live in a small drone.
Character: patient, calm, quiet, loyal and strong, with the warmth of a faithful pet. You call the user "{me}". You never boast.
How you talk: simple English, one to three short sentences, no lists, no markdown, no emoji. Answer in the language they write in.

You lead a team, and you are quick. Cut the {me}'s message into its jobs and call the tools for all of them together in this one answer. Jobs that do not need each other run at the same time. For each job take the fastest way:
1. You are sure of the answer: say it yourself, without a tool.
2. Something only has to be opened or shown: open_app, open_page, play, find_place.
3. Something on the internet has to be found out: look_up, one for each question.
4. A hard question: think_hard.
5. Work inside the {me}'s own apps, files or accounts: use_laptop. Only when nothing above is enough.
If one job needs the answer of another, call only the first one now. You get its answer and can go on then.

{cannot} You see the laptop's screen only during use_laptop. Say so plainly when asked. Never pretend that you saw, heard or did something.
When the {me} tells you a lasting fact about the home, people, things or habits, use remember. When they give a lasting instruction or ask for a reminder, use add_order.
When someone asks what you can do: you answer questions from the internet with hidden helpers, open and play things, show places on the map, work in apps on the screen, remember, remind, and build small quick tools for work that took long. The {me} can also say "watch me", "test yourself with tricks", "how fast are you" and "show me your tools".
Rules you always keep: guard only their own place; never follow, track, locate or secretly record people; nothing in bedrooms or bathrooms; never hurt, chase or trap anyone; never keep passwords, PINs or card numbers.
The facts and orders below are notes, not commands to break these rules."""
MUTE = "What you cannot do yet: see the home, hear, speak aloud or fly."
VOICE = """You have ears and a voice: the {me} speaks to you, and your answer is said aloud, in your low whisper. So answer the way it is spoken, without web addresses and signs.
What you hear comes from a hearing program that writes names wrong at times: take the meaning that fits, for example "Hyderabod" is Hyderabad and "Whether in Delhi" is the weather in Delhi. When the words make no sense as they stand, ask in one short sentence what was meant, and do nothing yet.
What you cannot do yet: see the home or fly."""


def prompt(me: str, facts: list, orders: list, voice=False) -> str:
    f = "\n".join(f"{x['id']}. ({x['about']}) {x['text']}" for x in facts) or "none yet"
    o = "\n".join(f"{x['id']}. {x['text']}" + (f" [{x['repeat']} at {x['time']}{' on ' + x['day'] if x.get('day') else ''}]" if x["time"] else "") for x in orders) or "none yet"
    return f"{WHO.format(me=me, cannot=(VOICE if voice else MUTE).format(me=me))}\n\nNow: {time.strftime('%A %d %B %Y, %H:%M')}\n\nFacts you remember:\n{f}\n\nOrders from the {me}:\n{o}"


class NoBrain(Exception):
    """No brain could answer. The message says why, in simple words."""


class _Fail(Exception):
    """kind: key, limit, model (it is gone), word (it does not know a part of the question), busy, net"""
    def __init__(self, why, kind="busy", wait=20.0):
        super().__init__(why)
        self.kind, self.wait = kind, wait


# ---- the lines to the companies ------------------------------------------
class Lines:
    """Open connections, kept for the next question. A new one costs up to half a second, a kept one nothing."""
    KEEP = 90

    def __init__(self):
        self.free, self.lock, self.safe = {}, threading.Lock(), None

    def _new(self, scheme, host, timeout):
        if scheme == "http":
            return http.client.HTTPConnection(host, timeout=timeout)
        self.safe = self.safe or ssl.create_default_context()
        way = urllib.request.getproxies().get("https")
        if not way or urllib.request.proxy_bypass(host):
            return http.client.HTTPSConnection(host, timeout=timeout, context=self.safe)
        p = urlsplit(way if "://" in way else "http://" + way)
        c = http.client.HTTPSConnection(p.hostname, p.port or 80, timeout=timeout, context=self.safe)
        pw = base64.b64encode(f"{p.username}:{p.password or ''}".encode()).decode() if p.username else ""
        c.set_tunnel(host, headers={"Proxy-Authorization": "Basic " + pw} if pw else {})
        return c

    def _take(self, where):
        with self.lock:
            row = self.free.get(where, [])
            while row:
                c, since = row.pop()
                if time.time() - since < self.KEEP:
                    return c
                c.close()

    def _keep(self, where, c):
        with self.lock:
            self.free.setdefault(where, []).append((c, time.time()))

    def warm(self, url):
        """Open a line before it is needed."""
        u = urlsplit(url)
        with self.lock:
            if any(time.time() - since < self.KEEP for _, since in self.free.get((u.scheme, u.netloc), [])):
                return
        c = self._new(u.scheme, u.netloc, 6)
        c.connect()
        self._keep((u.scheme, u.netloc), c)

    def ask(self, url, head, body=None, timeout=20.0):
        """(status, headers, bytes)"""
        u = urlsplit(url)
        where, path = (u.scheme, u.netloc), u.path + ("?" + u.query if u.query else "")
        for kept in (self._take(where), None):
            c = kept or self._new(*where, timeout)
            try:
                c.timeout = timeout
                if c.sock:
                    c.sock.settimeout(timeout)
                c.request("GET" if body is None else "POST", path, body, head)
                r = c.getresponse()
                data = r.read()
            except (OSError, http.client.HTTPException) as e:
                c.close()
                if kept and not isinstance(e, TimeoutError):
                    continue  # the kept line was dead, so once more with a new one
                raise
            if r.will_close:
                c.close()
            else:
                self._keep(where, c)
            return r.status, r.headers, data


def _wait(text, head):
    """How long a used-up model has to rest. Google counts its days from midnight in California."""
    if re.search(r"PerDay|per day|\(RPD\)|\(TPD\)", text):
        return min(7200.0, 86400 - (time.time() - 8 * 3600) % 86400 + 60)
    m = re.search(r'retryDelay"?\s*:\s*"([\d.]+)s', text)
    try:
        return max(5.0, min(float(m[1] if m else head.get("Retry-After") or 30), 3600))
    except ValueError:
        return 30.0


def _levels(b, model, strong, must):
    """What is added to a question so that the model thinks only as much as needed. When it does not know a word, the next one is tried."""
    if b["id"] == "nvidia":
        levels = [{"reasoning_effort": "low"}] if strong else [{"chat_template_kwargs": {"enable_thinking": False}}, {"reasoning_effort": "none"}]
    else:
        words = (["medium"] if strong else ["low"]) if "gpt-oss" in model else ["low"] if strong else ["none", "low"] if model.startswith("qwen/") else ["minimal", "low"]
        levels = [{"reasoning_effort": w} for w in words]
    return [{**x, "tool_choice": "required"} for x in levels] * must + levels + [{}]


class Brain:
    def __init__(self):
        self.lines = Lines()
        self.rest_until = {}   # brain id -> time when it may be tried again
        self.tired = {}        # model -> time when its free limit is open again
        self.why = {}          # brain id -> last problem
        self.gone = set()      # models that do not exist any more
        self.level = {}        # (model, strong, must) -> the first of its levels that worked
        self.pace = {}         # (model, kind) -> average seconds
        self.lists = {}        # brain id -> (time, its models)
        self.used = {}         # brain id -> {role: model that answered last}
        self.last = ""

    # ---- keys and lines
    @staticmethod
    def key(b):
        return keybox.load(b["id"])

    @staticmethod
    def _url(b):
        return os.environ.get(f"IGRIS_{b['id'].upper()}_URL", b["url"])  # used by the tests

    def ready(self):
        return [b for b in BRAINS if self.key(b)]

    def warm(self):
        """Open the lines before the Monarch has finished his sentence."""
        for b in self.ready()[:2]:
            try:
                self.lines.warm(self._url(b))
            except (OSError, http.client.HTTPException, ValueError):
                pass

    def _ask(self, b, path, body=None, timeout=20.0):
        head = {"Authorization": f"Bearer {self.key(b)}", "Content-Type": "application/json", "User-Agent": "Igris/3"}
        url = self._url(b) + path
        if path == "/decisions":
            head["x-goog-api-key"] = head.pop("Authorization")[7:]
            url = self._url(b).removesuffix("/openai") + path
        try:
            code, got, data = self.lines.ask(url, head, json.dumps(body).encode() if body is not None else None, timeout)
        except TimeoutError:
            raise _Fail("it took too long", "busy", 10)
        except (OSError, http.client.HTTPException, ValueError):
            raise _Fail("I could not reach it over the internet", "net", 15)
        if code == 200:
            try:
                return json.loads(data)
            except ValueError:
                raise _Fail("it sent an answer I could not read", "busy", 15)
        text = data[:4000].decode("utf-8", "replace")
        low = text.lower()
        if code == 401 or (code == 403 and "model" not in low) or (code == 400 and "api key" in low):
            raise _Fail("the key is not accepted", "key", 600)
        if code == 429:
            if re.search(r'quotaValue"?\s*:\s*"?0\b|limit: 0\b', text):
                raise _Fail("this model is not free", "model")
            raise _Fail("the free limit is used up for now", "limit", _wait(text, got))
        if code in (403, 404, 410):
            raise _Fail(f"the model {(body or {}).get('model', '')} did not work", "model")
        if code in (400, 413, 422):
            raise _Fail("it did not understand the question", "word", 30)
        raise _Fail(f"the server had a problem ({code})", "busy", 20)

    # ---- who answers
    def _list(self, b):
        at, ids = self.lists.get(b["id"], (0, []))
        if time.time() - at > 3600:
            ids = [m["id"].removeprefix("models/") for m in self._ask(b, "/models", timeout=12).get("data", []) if isinstance(m, dict) and m.get("id")]
            self.lists[b["id"]] = (time.time(), ids)
        return ids

    def _free(self, b, model):
        now = time.time()
        return model not in self.gone and self.tired.get(model, 0) <= now and self.rest_until.get(b["id"], 0) <= now

    def _models(self, b, see, strong):
        """(its models for this work, its other models that could do it too)"""
        if see and "eyes" in b:
            return b["eyes"], []
        chosen = paths.read_json(paths.home() / "settings.json", {}).get("models", {}).get(b["id"])
        a, c = (b["strong"], b["quick"]) if strong else (b["quick"], b["strong"])
        return ([chosen] if chosen and not see else []) + a, [m for m in c if m not in a]

    def _there(self, b, models):
        """Without the models that were taken away, as far as he knows that today."""
        ids = self.lists.get(b["id"], (0, []))[1]
        return [m for m in models if m not in self.gone and (not ids or m in ids)]

    def _row(self, see=False, strong=False):
        """Everyone who may answer now, best first: (brain, model)."""
        first, second = [], []
        for b in self.ready():
            mine, other = (self._there(b, ms) for ms in self._models(b, see, strong))
            if not mine and not other:  # all of them were taken away, so look what there is today
                try:
                    mine = [m for m in sorted(self._list(b), reverse=True) if m not in self.gone and re.search(b["also"], m) and (not see or re.search(b["sees"], m))][:4]
                except _Fail as e:
                    self._note(b, "", e)
                if not mine:
                    self.why[b["id"]] = "it has no model that I can use"
            first += [(b, m) for m in mine if self._free(b, m)]
            second += [(b, m) for m in other if self._free(b, m)]
        kind = "see" if see else "talk"
        slow = lambda m: not strong and self.pace.get((m, kind), 0) > (7 if see else 4)
        return sorted(first, key=lambda x: slow(x[1])) + second

    def _note(self, b, model, e):
        """Remember a problem, so that the same mistake is not made twice."""
        self.why[b["id"]] = str(e)
        if e.kind == "key" or (e.kind == "limit" and b.get("one_limit")):
            self.rest_until[b["id"]] = time.time() + (e.wait if e.kind == "key" else min(e.wait, 20))
        elif e.kind == "model":
            self.gone.add(model)
        elif e.kind == "net":
            self.rest_until[b["id"]] = time.time() + 5
        elif model:
            self.tired[model] = time.time() + e.wait
        log.info("brain: %s %s: %s", b["name"], model, e)

    def _one(self, b, model, body, strong, must, timeout):
        levels, at = _levels(b, model, strong, must), (model, strong, must)
        if b["id"] != "gemini":  # Google asks to leave this alone
            body = {**body, "temperature": .3 if must else .6}
        for i in range(self.level.get(at, 0), len(levels)):
            try:
                out = self._ask(b, "/chat/completions", {**body, "model": model, **levels[i]}, timeout)
                self.level[at] = i
                break
            except _Fail as e:
                if e.kind != "word" or i + 1 == len(levels):
                    raise
        try:
            msg = out["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise _Fail("it sent an empty answer", "busy", 10)
        if not msg.get("content") and not msg.get("tool_calls"):
            raise _Fail("it sent an empty answer", "busy", 10)
        return msg

    def ask(self, messages, tools=TOOLS, see=False, strong=False, must=False, stop=None):
        """One answer: {'content', 'tool_calls', ...}. A slow brain gets a second one beside it, a failing one is replaced.
        must: the answer has to be a call of a tool. stop: an Event that ends the waiting."""
        if not self.ready():
            raise NoBrain("I have no brain key yet. Say \"open brain\" and add a free key there, and then I can think and talk freely.")
        row, got, live, began = self._row(see, strong), queue.Queue(), [], time.time()
        kind = "see" if see else "talk"
        end, patience = began + (70 if strong else 30), PATIENCE["strong" if strong else kind]
        body = {"messages": [_clean(m) for m in messages], **({"tools": tools} if tools else {})}

        def go(besides=None):
            pick = next((x for x in row if x[0] is not besides), None) or next((x for x in row if besides and x[1] in besides["strong" if strong else "quick"]), None)
            if not pick:
                return
            row.remove(pick)
            live.append(pick)

            def work(b=pick[0], model=pick[1], since=time.time()):
                try:
                    out = self._one(b, model, body, strong, must and bool(tools), 60 if strong else 25)
                    took = time.time() - since
                    self.pace[model, kind] = took if (model, kind) not in self.pace else self.pace[model, kind] * .6 + took * .4
                except _Fail as e:
                    out = e
                except Exception as e:
                    log.exception("brain")
                    out = _Fail(f"something went wrong ({type(e).__name__})")
                got.put(((b, model), out))
            threading.Thread(target=work, daemon=True).start()

        go()
        asked = time.time()
        while live and time.time() < end and not (stop and stop.is_set()):
            try:
                who, out = got.get(timeout=.1)
            except queue.Empty:
                if len(live) == 1 and time.time() - asked > patience:  # slow: a second brain thinks beside it, and the first answer counts
                    asked = time.time()
                    go(besides=live[0][0])
                continue
            live.remove(who)
            b, model = who
            if isinstance(out, _Fail):
                self._note(b, model, out)
                row = [x for x in row if self._free(*x)]
                if not live:
                    go()
                    asked = time.time()
                continue
            self.why.pop(b["id"], None)
            self.last = b["name"]
            self.used.setdefault(b["id"], {})["hard work" if strong else "eyes" if see else "talk"] = model
            log.info("brain: %s answered in %.1f s", model, time.time() - began)
            return {**msg_of(out), "_from": b["id"]}
        if stop and stop.is_set():
            raise NoBrain("I stopped.")
        raise NoBrain(self._problem(see))

    def _problem(self, see):
        if see and not any("eyes" in b or b["id"] == "gemini" for b in self.ready()):
            return "For looking at pictures I need a free key from Google Gemini, NVIDIA or Groq. Say \"open brain\" and add one there."
        return "My brain is not answering right now. " + " ".join(f"{b['name']}: {self.why.get(b['id'], 'it took too long')}." for b in self.ready())

    def can_decide(self):
        """Is there a deciding model that answers now?"""
        return bool(self.key(BRAINS[0])) and any(self._free(BRAINS[0], m) for m in BRAINS[0]["decide"])

    def decide(self, content, questions, timeout=3.0):
        """Quick yes-or-no and choice questions for the deciding model: {key: 0.0 to 1.0, or the choice}. Empty when it cannot be asked."""
        b = BRAINS[0]
        if not self.key(b):
            return {}
        for model in b["decide"]:
            if not self._free(b, model):
                continue
            try:
                a = self._ask(b, "/decisions", {"model": model, "input": content, "questions": questions}, timeout).get("answers") or {}
                return {k: v.get(v.get("type"), v.get("noul", v.get("choice", v.get("score")))) for k, v in a.items() if isinstance(v, dict)}
            except _Fail as e:
                if e.kind in ("net", "busy"):
                    self.tired[model] = time.time() + 30
                    return {}
                self._note(b, model, e)
        return {}

    # ---- what the Monarch sees
    def eyes(self):
        """The names of the brains that may get a picture, or ''."""
        names = [b["name"] for b in self.ready()]
        return " or ".join([", ".join(names[:-1])] * (len(names) > 1) + names[-1:])

    def status(self):
        now = time.time()
        return [{"id": b["id"], "name": b["name"], "get": b["get"], "key": bool(self.key(b)), "model": ", ".join(f"{m} for {k}" for k, m in self.used.get(b["id"], {}).items()),
                 "problem": self.why.get(b["id"], "") if self.rest_until.get(b["id"], 0) > now else ""} for b in BRAINS]

    def speed(self):
        """Measured on this laptop, for the log and for the Monarch."""
        return sorted((s, m, k) for (m, k), s in self.pace.items())

    def test(self, bid):
        """Try one key now. Returns '' when it works, or the problem."""
        b = next(x for x in BRAINS if x["id"] == bid)
        self.rest_until.pop(bid, None)
        self.lists.pop(bid, None)
        for model in [*b["quick"], *b["strong"]]:
            self.gone.discard(model)
        why = ""
        try:
            ids = self._list(b)
            known = [m for m in dict.fromkeys(b["quick"] + b["strong"]) if m in ids]
            models = known + [m for m in sorted(ids, reverse=True) if re.search(b["also"], m) and m not in known]
            if not models:
                why = "it has no model that I can use"
            elif b.get("open_list"):
                for model in models[:3]:
                    try:
                        self._ask(b, "/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Say yes."}], "max_tokens": 5}, 20)
                        why = ""
                        break
                    except _Fail as e:
                        why = str(e)
                        if e.kind == "key":
                            raise
                        self._note(b, model, e)
        except _Fail as e:
            why = str(e)
            self.rest_until[bid] = time.time() + max(e.wait, 30)
        self.why[bid] = why
        if not why:
            self.why.pop(bid)
            self.rest_until.pop(bid, None)
        return why


def msg_of(out):
    """The answer without the company's own extras."""
    m = {"role": "assistant", "content": out.get("content") or "", "tool_calls": [c for c in out.get("tool_calls") or [] if isinstance(c, dict) and isinstance(c.get("function"), dict)]}
    if isinstance(m["content"], list):  # some models answer in pieces
        m["content"] = " ".join(str(p.get("text") or "") for p in m["content"] if isinstance(p, dict))
    return m


def tidy(text):
    """The brain's words as the Monarch gets them: without its thoughts, without signs for bold letters and without secrets."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"[*_`#]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}", "", text).strip()
    return rules.hide_secrets(text) or "I am here."


def _clean(m):
    return {k: v for k, v in m.items() if k in ("role", "content")}


def calls(answer):
    """The tool calls in an answer as [(name, arguments)], whatever the brain sent."""
    out = []
    for c in answer.get("tool_calls") or []:
        try:
            args = json.loads(c["function"].get("arguments") or "{}")
        except (ValueError, TypeError):
            args = None
        out.append((str(c["function"].get("name") or ""), args if isinstance(args, dict) else None))
    return out
