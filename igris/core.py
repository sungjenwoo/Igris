"""Igris himself: awake or resting, what he hears, what he answers and what he is allowed to do. He leads the team in team/."""
import logging
import queue
import re
import threading
import time
from datetime import datetime

from . import VERSION, facts, hands, paths, places, repair, rules, simple
from .brain import Brain, NoBrain, tidy
from .memory import Memory
from .speed import Speed
from .voice import fetch
from .team import ahead, ghosts, owl, screen, splitter, toolsmith, traitor, watch

log = logging.getLogger("igris")
WAIT_FOR_YES = 180


class Igris:
    def __init__(self):
        self.mem = Memory()
        self.brain = Brain()
        self.speed = Speed()
        self.traitor = traitor.Traitor(self)
        self.ghosts = ghosts.Ghosts(self.brain, lessons=self.traitor.lessons)
        self.smith = toolsmith.Toolsmith(self)
        self.ahead = ahead.Ahead(self)
        self.owl = owl.Owl(self)
        self.working = []              # what he is busy with: helpers that read, the screen agent, watching
        self.words = ""                # what the Monarch said last
        self.early, self.asked_at = [], 0.0  # answers that were shown before the others were there
        self.found, self.given = [], {}  # what the helpers brought back for this message, and which prepared answers were used
        self.awake = False
        self.voice = False             # True while he listens
        self.ear = "Listening"         # what the bar says then
        self.speech = None             # his voice and ears, see igris/voice
        self.mood = "resting"          # resting, calm, thinking
        self.pending = None            # {id, action, args, ask, until}
        self.health = []
        self.new_version = ""
        self.restart = False
        self.busy = threading.RLock()  # one thing at a time
        self.ears = set()              # queues of the open windows (and later the voice)
        self.stopping = threading.Event()
        self.on_call = lambda: None    # opens the window when he must speak and none is open
        self.on_page = lambda page: None  # brings the workspace to the front
        self.fresh = False             # True when he started with something to say
        self.name = self.settings()["me"]  # what he calls the Monarch
        self._n = 0
        back = paths.home() / "stay-awake"
        if back.exists():  # he was awake when he started again by himself
            back.unlink(missing_ok=True)
            self.awake, self.mood = True, "calm"
            self.tell(f"I am back, {self.me}. This is version {VERSION}.")
        for note in (self.mem.note, self._went_back()):
            if note:
                self.fresh = True
                self.tell(note)

    @staticmethod
    def _went_back():
        p = paths.home() / "went-back.txt"
        if not p.exists():
            return ""
        text = p.read_text(encoding="utf-8")
        p.unlink(missing_ok=True)
        return text

    # ---- settings
    def settings(self):
        s = paths.read_json(paths.home() / "settings.json", {})
        s = s if isinstance(s, dict) else {}
        return {"me": str(s.get("me") or "Monarch"), "models": s.get("models") if isinstance(s.get("models"), dict) else {}, "owl": s.get("owl") is not False,
                "voice": s.get("voice") if isinstance(s.get("voice"), dict) else {}}

    def set(self, **change):
        paths.write_json(paths.home() / "settings.json", {**self.settings(), **change})
        self.name = self.settings()["me"]
        self.send("state")

    @property
    def me(self):
        return self.name

    # ---- telling the windows
    def listen(self):
        q = queue.Queue(maxsize=200)
        self.ears.add(q)
        return q

    def send(self, kind, data=None):
        for q in list(self.ears):
            try:
                q.put_nowait((kind, data))
            except queue.Full:
                self.ears.discard(q)

    def tell(self, text, kind="igris", early=()):
        """early: the parts of this answer that were shown already."""
        row, new = self.mem.say(kind, text), text
        for t in early:
            new = new.replace(t, "", 1)
        self.send("talk", {**row, "new": " ".join(new.split())} if early else row)  # new: what was not shown yet
        return row

    def show_early(self, text):
        """One of several answers is there. The Monarch sees it at once and does not wait for the slowest one."""
        if text:
            log.info("first answer after %.1f s" if not self.early else "next answer after %.1f s", time.time() - self.asked_at)
            if not self.early:
                self.speed.add("first", time.time() - self.asked_at)
            self.early.append(text)
            self.send("part", text)

    def hearing(self, text):
        """The voice part can show words here while they are still being spoken."""
        self.ahead.warm()
        self.send("hearing", " ".join(str(text).split())[:300])

    def _mood(self, m):
        self.mood = m
        self.send("state")

    # ---- work that takes longer
    @property
    def task(self):
        """What he is busy with, for the bar. The screen agent comes first, because he holds the mouse."""
        row = list(self.working)
        return next((t for t in row if t.on_screen), row[-1] if row else None)

    def begin(self, work):
        self.working.append(work)
        self.send("state")

    def end(self, work):
        if work in self.working:
            self.working.remove(work)
        self.send("state")

    def stop_work(self):
        for t in list(self.working):
            t.stop()

    @staticmethod
    def laptop():
        """His hands, or None when this is not a Windows laptop."""
        return hands.Hands() if hands.ready() else None

    def state(self):
        p = self.pending
        if p and p["until"] < time.time():
            p = self.pending = None
        return {"awake": self.awake, "mood": self.mood, "version": VERSION, "me": self.me, "voice": self.voice, "new_version": self.new_version,
                "facts": self.mem.facts(), "orders": self.mem.orders(), "rules": rules.RULES, "brains": self.brain.status(),
                "last_brain": self.brain.last, "health": self.health, "pending": {"id": p["id"], "ask": p["ask"]} if p else None,
                "tools": [{"id": t["id"], "name": t["name"], "say": toolsmith.fill(t["recipe"]["say"][0], t["recipe"]["slots"]), "uses": t["uses"], "seconds": t["seconds"], "before": t["before"]} for t in self.mem.tools()],
                "owl": self.settings()["owl"], "speed": self.speed.table(), "sees": self.sees(),
                "speech": self.speech.state() if self.speech else None}

    def sees(self):
        """What can be looked at in the workspace now: the pages of the hidden helpers, or the picture the screen agent got."""
        on = next((t for t in list(self.working) if t.on_screen), None)
        return [on.label] if on and getattr(on, "picture", b"") else [label for label, tab in self.ghosts.pictures() if tab]

    def eye(self, n):
        """Picture number n of sees(), as JPEG, or b''."""
        on = next((t for t in list(self.working) if t.on_screen), None)
        if on:
            return getattr(on, "picture", b"") if n == 0 else b""
        tabs = [tab for _, tab in self.ghosts.pictures() if tab]
        try:
            return tabs[n].picture(45) if 0 <= n < len(tabs) else b""
        except ghosts.Lost:
            return b""

    # ---- waking and resting
    def wake(self):
        with self.busy:
            if self.awake:
                return self.tell(f"I am already awake, {self.me}.")
            self.awake = True
            self._mood("calm")
            self.ahead.warm()
            h = datetime.now().hour
            part = "Good morning" if 4 <= h < 12 else "Good afternoon" if h < 17 else "Good evening"
            words = [f"I am awake, {self.me}. {part}."]
            nxt = self.mem.next_order()
            if nxt:
                day = "" if nxt["moment"].date() == datetime.now().date() else f" on {nxt['moment']:%A}" if (nxt["moment"] - datetime.now()).days < 6 else f" on {nxt['moment']:%d %B}"
                words.append(f"Your next reminder is{day} at {nxt['time']}: {nxt['text'].rstrip('.')}.")
            if (ready := self.owl.morning()):
                words.append(ready)
            if self.new_version:
                words.append(f"A newer version of me is ready, {self.new_version}. Say \"update yourself\" when you want it.")
            if not self.brain.ready():
                words.append("I have no brain key yet, so I can only do simple things. Say \"open brain\" and add a free key there.")
            return self.tell(" ".join(words))

    def rest(self):
        self.stop_work()
        with self.busy:
            self.awake, self.pending = False, None
            self._mood("resting")
            return self.tell(f"I will rest, {self.me}. Your reminders still work. Say Arise when you need me.")

    def doze(self):
        """Rest without a word, after a long silence."""
        if self.busy.acquire(blocking=False):
            try:
                self.awake, self.pending = False, None
                self._mood("resting")
            finally:
                self.busy.release()

    # ---- hearing
    def hear(self, text: str):
        """Everything the Monarch says comes in here, typed or spoken."""
        text = rules.hide_secrets(" ".join(text.split())[:4000])
        if not text:
            return
        what = simple.command(text)
        if self.task and not self.pending and what in ("no", "rest", "watched"):  # "stop" works at once
            drop = getattr(self.task, "drop", None)
            return drop() if drop and what == "no" and not re.search(r"\bstop\b", text, re.I) else self.stop_work() if what != "watched" or drop else None
        with self.busy:
            self.words = text
            self.send("talk", self.mem.say("me", text))
            try:
                self._hear(text)
            except rules.Refused as e:
                self.tell(str(e))
            except Exception:
                log.exception("while answering")
                self.tell("Something went wrong inside me while I was answering. Say \"check yourself\" and I will look.")
            finally:
                self._mood("calm" if self.awake else "resting")

    def _hear(self, text):
        what = simple.command(text)
        woke = False
        if not self.awake:
            m = re.match(r"\s*(?:igris[, ]+)?arise\b[\s,.!]*(?:igris\b[\s,.!]*)?(.*)", text, re.I | re.S)
            if not m and what != "wake":
                return self.tell("I am resting. Say Arise to wake me.")
            text = m[1] if m else ""
            if not text:
                return self.wake()
            self.awake, woke = True, True
            what = simple.command(text)
        if what in ("yes", "no") and self.state()["pending"]:
            return self.answer(self.pending["id"], what == "yes")
        if what in ("wake", "rest"):
            return self.wake() if what == "wake" else self.rest()
        if what in simple.ACTIONS:
            self._mood("thinking")
            return self.tell(self.do(*simple.ACTIONS[what]))
        page = simple.page(text)
        if page is not None:  # "show me your orders", "close it"
            self.send("page", "" if page == "workspace" else page)
            if page:
                self.on_page(page)
            return self.tell(f"Here {'are my' if page in ('orders', 'rules', 'settings', 'tools') else 'is my'} {page}." if page else "Closed.")
        if (said := simple.know(text, self.mem, self.me)):  # the time, the date, the orders
            return self.tell(said)
        if (job := simple.special(text, self.mem)):  # "watch me", "forget the tool"
            return self.tell(job if isinstance(job, str) else self.do(*job))
        self._mood("thinking")
        try:
            said = self._work(text)
            if said:
                self.tell(said, early=self.early)
        except NoBrain as e:
            done = simple.answer(text, self.mem, self.me)
            if done and done[0] == "say":
                self.tell(done[1])
            elif done:
                self.tell(self.do(done[1], done[2]))
            else:
                self.tell(("I am awake. " if woke else "") + str(e))

    def _work(self, text):
        """The fastest way to an answer: prepared, by a tool, by clear words, split like the last time, and only then by thinking."""
        began, key, self.found, self.early = time.time(), simple.plain(text), [], []
        self.asked_at = began
        before = self.ahead.next(key)
        if time.time() - self.given.get(key, 0) > 300 and not re.search(r"\b(?:again|refresh|latest|right now|live)\b", text, re.I) and (said := self.ahead.ready(key)):
            self.given[key] = time.time()
            self.speed.add("ready", time.time() - began)
            return said
        jobs, how = self.smith.match(text), "tool"
        if not jobs:
            jobs, how = splitter.direct(text, hands.apps(), [f["text"] for f in self.mem.facts()]), "direct"
            if jobs and any(n == "look_up" for n, _ in jobs):
                if self.ghosts.possible() and self.brain.ready():
                    how = "web"
                else:
                    jobs = None
        old = None if jobs else self.mem.known(key)
        if old and simple.stands_alone(key):
            jobs, how = old["jobs"], "web" if any(n == "look_up" for n, _ in old["jobs"]) else "talk"  # the same words as before need the same jobs
        if jobs:
            log.info("splitter: %s", ", ".join(n for n, _ in jobs))
            said = " ".join(o["text"] for o in splitter.run(self, jobs) if o["text"])
        else:
            said, jobs, how = splitter.think(self, text)
        took = time.time() - began
        log.info("answered in %.1f s (%s)", took, how)
        self.speed.add(how, took)
        sure = [f for f in self.found if f["sure"]]
        if how == "web" and jobs and simple.stands_alone(key) and all(n == "look_up" and a and a.get("then") != "go_on" for n, a in jobs):
            self.mem.asked(key, text, jobs, took, said if len(sure) == len(jobs) else "", before)
            if len(jobs) == 1 and sure:
                self.smith.consider(text, sure[0], took, (old or {}).get("times", 0) + 1)
        elif jobs and [n for n, _ in jobs] == ["use_laptop"] and simple.stands_alone(key):
            self.mem.asked(key, text, jobs, took, "", before)
        return said

    # ---- the hidden helpers
    def look_up(self, jobs, each=lambda i, said: None):
        """Send a helper for each question, all at the same time. Returns what they found, each with 'said'. each: gets every answer as soon as it is there."""
        work = ghosts.Work("Searching")
        self.begin(work)
        try:
            out = self.ghosts.look_up(jobs, work, lambda: self.send("state"), lambda i, got: each(i, "" if work.halt.is_set() else self.sentences([got])))
        finally:
            self.end(work)
        out = [o or {"question": j["question"], "answer": "", "why": "I stopped", "sure": False, "url": "", "host": "", "links": set()} for o, j in zip(out, jobs)]
        self.found += out
        for o in out:
            o["said"] = self.sentences([o])
        if work.halt.is_set():
            out[0]["said"] = "I stopped looking, as you wished."
            for o in out[1:]:
                o["said"] = ""
        return out

    @staticmethod
    def sentences(out):
        """What the helpers brought back, as something to say."""
        said = []
        for o in out:
            words = rules.hide_secrets(tidy(o["answer"])) if o["answer"] else ""
            if not words:
                said.append(f"I could not find out this: {o['question'].rstrip('?. ')}.")
            elif not o["sure"]:
                said.append(words if re.search(r"\b(?:not|no)\b", words[:60]) else f"I am not sure about this: {words}")
            else:
                said.append(words + ("" if words[-1] in ".!?" else ".") + (f" I read it on {o['host']}." if o["host"] else " I read it in the results of a web search." if o["url"] else ""))
        return " ".join(said)

    # ---- doing
    def do(self, action: str, args: dict, said_yes=False) -> str:
        """The only way to act. The rules look at it first."""
        if rules.check(action, args, said_yes) == rules.ASK:
            return self._need_yes(action, args)
        text = getattr(self, "_do_" + action)(args)
        self.send("state")
        return text

    def _need_yes(self, action, args):
        text = None
        if action == "forget":
            f = self.mem.fact(int(args["id"]))
            if not f:
                return "I have no memory with that number."
            text = f["text"]
            ask = f"Shall I forget this: \"{text}\"?"
        elif action == "cancel_order":
            o = self.mem.order(int(args["id"]))
            if not o:
                return "I have no order with that number."
            text = o["text"]
            ask = f"Shall I drop this order: \"{text}\"?"
        elif action == "install_update":
            words = self._do_check_update({})
            if not self.new_version:
                return words
            _, changed = repair.look_at_files()
            ask = f"Version {self.new_version} is ready. Shall I update myself and start again?"
            if changed:
                ask += f" You changed {len(changed)} of my files. They will be replaced, and I keep a copy of yours."
        elif action == "use_laptop":
            text, eyes = " ".join(str(args["task"]).split())[:600], self.brain.eyes()
            if any(t.on_screen for t in self.working):
                return "I am still busy with the last task. Say stop if I should leave it."
            if not hands.ready() or not eyes:
                return "For that I need a Windows laptop." if not hands.ready() else "For that I need a brain. Say \"open brain\" and add a free key there."
            ask = f"Shall I use your laptop for this: {text.rstrip('.')}? What is on your screen goes to {eyes} while I work. You can use your mouse and keyboard meanwhile. Press Esc to stop me."
        elif action == "watch_me":
            if not hands.ready():
                return "I can watch your hands only on Windows."
            if self.task:
                return "I am still busy with the last task. Say stop if I should leave it."
            ask = ("Shall I watch your hands to learn this? I see the names of the buttons you press and the text you leave in fields. I leave out password fields and bank windows. "
                   "The steps then go to my brain once, to make a tool out of them. Say done when you are finished.")
        elif action == "set_up_voice":
            if not self.speech or not self.speech.missing():
                return self.speech.set_up() if self.speech else "My voice part did not start. The reason is in igris.log."
            ask = (f"I can get better ears, {self.me}, so that I understand you much better. Shall I fetch them? It is a download of {self.speech.missing()} MB, once. "
                   "They work only on this laptop, and no sound leaves it.") if fetch.ready() else (f"My voice is ready to come onto your laptop, {self.me}. Shall I fetch it? It is a download of {self.speech.missing()} MB, once. Then you can say Arise, and I hear you and speak. "
                   "I listen only on this laptop, and no sound leaves it.")
        elif action in ("keep_tool", "forget_tool"):
            t = self.mem.tool(int(args["id"]))
            if not t:
                return "I have no tool with that number."
            text, ask = t["name"], self.smith.words(t) if action == "keep_tool" else f"Shall I throw away this tool: {t['name']}?"
        else:
            ask = "Shall I clear our whole talk? My memories and your orders stay." if action == "clear_talk" else \
                "My memory needs to be brought back from the last good copy. Newer things may be missing. Shall I do it?"
        self._n += 1
        self.pending = {"id": self._n, "action": action, "args": args, "text": text, "ask": ask, "until": time.time() + WAIT_FOR_YES, "words": self.words}
        self.send("state")
        return ask

    def answer(self, pid, yes: bool):
        """The Monarch's yes or no. The brain has no way to call this."""
        with self.busy:
            p = self.pending
            if not p or p["id"] != pid or p["until"] < time.time():
                self.pending = None
                self.send("state")
                return self.tell("That question is closed. Ask me again if you still want it.")
            self.pending = None
            if p["action"] == "step":
                if self.task and self.task.reply:
                    self.task.reply.put(yes)
                return self.send("state")
            if not yes:
                self.send("state")
                if p["action"] == "keep_tool":
                    self.mem.change_tool(int(p["args"]["id"]), kept=2)
                if p["action"] == "set_up_voice":
                    self.speech.choose(offer=False)
                    return self.tell("Then I leave it as it is. Say \"set up your voice\" when you want it.")
                return self.tell("Then I leave it as it is.")
            self.words = p.get("words", self.words)  # what he wanted, not his yes
            row = {"forget": self.mem.fact, "cancel_order": self.mem.order, "keep_tool": self.mem.tool, "forget_tool": self.mem.tool}.get(p["action"])
            now = row and row(int(p["args"]["id"])) or {}
            if row and now.get("text", now.get("name")) != p["text"]:
                self.send("state")
                return self.tell("That has changed since I asked, so I left it alone. Please ask me again.")
            try:
                return self.tell(self.do(p["action"], p["args"], said_yes=True))
            except rules.Refused as e:
                return self.tell(str(e))

    def ask_about_step(self, ask, seconds):
        self._n += 1
        self.pending = {"id": self._n, "action": "step", "args": {}, "text": None, "ask": ask, "until": time.time() + seconds}
        self.send("state")

    # ---- the laptop
    def _do_open_app(self, a):
        if not hands.ready():
            return "I can open apps only on Windows."
        name = hands.open_app(str(a["name"]))
        return f"I opened {name}." if name else f"I found no app named {a['name']} on your laptop."

    def _do_open_page(self, a):
        if not hands.ready():
            return "I can open pages only on Windows."
        hands.open_page(str(a["address"]))
        name = str(a.get("_name") or "The page")
        return f"{name[0].upper()}{name[1:]} is open."

    def _do_find_place(self, a):
        rules.check_trace(self.words)  # also what the Monarch really said, not only how the brain put it
        place = " ".join(str(a["place"]).split())[:200]
        if not place:
            return "Which place shall I look for?"
        return f"Here is {place} on the map." if "open" in self._do_open_page({"address": places.on_map(place)}) else "I can open the map only on Windows."

    def _do_find_my_device(self, a):
        kind = "iphone" if str(a.get("kind")).lower() == "iphone" else "android"
        rules.check_trace(self.words)
        said = self._do_open_page({"address": places.FIND[kind]})
        return "The page that finds your phone is open. Sign in there yourself, with the account that is on the phone." if "is open" in said else said

    def _do_photo_place(self, a):
        rules.check_trace(self.words)
        if not hands.ready():
            return "I can choose a photo only on Windows."
        path = hands.choose_photo()
        if not path:
            return "You chose no photo."
        with open(path, "rb") as f:
            at = places.position(f.read(1_000_000))
        if at:
            hands.open_page(places.on_map(f"{at[0]},{at[1]}"))
            return f"The camera wrote the place into this photo: {at[0]}, {at[1]}. It is open on the map."
        place, clue = screen.guess_place(self.brain, hands.shrink(path))
        if not place:
            return "There is no position inside this photo, and I see nothing in it that tells me the place."
        hands.open_page(places.on_map(place))
        return f"There is no position inside this photo, so this is only my guess: {place}. {clue}"

    def _do_use_laptop(self, a):
        if any(t.on_screen for t in self.working):
            return "I am still busy with the last task."
        a = screen.Agent(self, " ".join(str(a["task"]).split())[:600], self.laptop())
        a.said = self.words
        a.start()
        return "I am on it."

    def screen_done(self, agent, took):
        """Called by the screen agent at his end."""
        if agent.good:
            self.speed.add("tool" if agent.steps else "screen", took)
            said = getattr(agent, "said", "") or agent.task
            self.smith.consider_screen(said, agent, took, (self.mem.known(simple.plain(said)) or {}).get("times", 1))

    # ---- facts from the internet and the team
    def _do_look_up(self, a):
        if not self.ghosts.possible():  # no browser for the helpers, so at least a search on the screen
            return self._do_open_page({"address": "https://www.google.com/search?q=" + ghosts.quote_plus(str(a.get("search") or a["question"])), "_name": "A web search for it"})
        return self.look_up([a])[0]["said"]

    def _do_weather(self, a):
        try:
            return facts.weather(str(a["place"]), self.brain.lines)
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.info("weather: %s", e)
            if self.brain.ready() and self.ghosts.possible():  # then a helper looks for it
                return self._do_look_up({"question": f"What is the weather in {a['place']} now and tomorrow?", "search": f"weather {a['place']}"})
            return "I cannot reach the weather service. Please check the internet."

    def _do_play(self, a):
        if not hands.ready():
            return "I can play something only on Windows."
        what = " ".join(str(a["what"]).split())[:120]
        url, first = facts.video(what)
        hands.open_page(url)
        return f"I play {what} on YouTube." if first else f"Here are the videos for {what}."

    def _do_think_hard(self, a):
        return self.brain.ask([{"role": "user", "content": str(a.get("question") or self.words)}], tools=None, strong=True)["content"]

    def _do_run_tool(self, a):
        return self.smith.run(int(a["id"]), a.get("slots") if isinstance(a.get("slots"), dict) else {})

    def _do_keep_tool(self, a):
        self.mem.change_tool(int(a["id"]), kept=1)
        t = self.mem.tool(int(a["id"]))
        return f"I keep it. Say \"{toolsmith.fill(t['recipe']['say'][0], t['recipe']['slots'])}\" whenever you need it."

    def _do_forget_tool(self, a):
        return "The tool is gone." if self.mem.drop_tool(int(a["id"])) else "I have no tool with that number."

    def _do_watch_me(self, a):
        said = " ".join(str(a.get("said") or "").split())[:200]
        watch.Watch(self, said, self.laptop(), lambda name: (hands.best_app(name, hands.apps()) or {}).get("Name", "")).start()
        return "I am watching. Do it once, slowly, and then say done."

    def _do_test_tricks(self, a):
        if not self.brain.ready() or not self.ghosts.possible():
            return "For that my helpers need a brain key and Edge or Chrome."
        if self.traitor.lock.locked():
            return "The attack is already running."
        work = ghosts.Work("The Traitor attacks my helpers")
        self.begin(work)

        def go():
            try:
                said = self.traitor.attack(work.halt)
            finally:
                self.end(work)
            if said:
                self.tell(said)
        threading.Thread(target=go, daemon=True).start()
        return f"I attack my own helpers now, with {len(traitor.TRICKS)} harmless tricks on my own pages. It takes about a minute, and then I tell you."

    def _do_night_work(self, a):
        self.set(owl=a.get("on") is not False)
        return "I will prepare things while the laptop is idle and on the charger." if self.settings()["owl"] else "I will not work while the laptop is idle any more."

    def _do_set_up_voice(self, a):
        return self.speech.set_up()

    def _do_voice_talk(self, a):
        on = a.get("on") is not False
        if not self.speech:
            return "My voice part did not start. The reason is in igris.log."
        self.speech.choose(talk=on)
        return ("I speak again." if fetch.ready() else "My voice is not here yet. Say \"set up your voice\".") if on else "I am quiet now, and I still write. Say \"speak again\" when you want to hear me."

    def _do_voice_listen(self, a):
        on = a.get("on") is not False
        if not self.speech:
            return "My voice part did not start. The reason is in igris.log."
        self.speech.choose(listen=on)
        return ("I listen again." if fetch.ready() else "My ears are not here yet. Say \"set up your voice\".") if on else "I do not listen any more, and the microphone is off. Type \"listen again\" or right-click me when you want it back."

    def _do_speed(self, a):
        return self.speed.words(self.brain.speed())

    def _do_remember(self, a):
        self.mem.remember(str(a["text"]), str(a.get("about", "other")))
        return "I will remember that."

    def _do_search_memory(self, a):
        hits = self.mem.search(str(a.get("query", "")))
        return "\n".join(f"{f['id']}. {f['text']}" for f in hits) or "Nothing in memory fits."

    def _do_forget(self, a):
        return "It is forgotten." if self.mem.forget(int(a["id"])) else "I have no memory with that number."

    def _do_add_order(self, a):
        try:
            i = self.mem.add_order(str(a["text"]), a.get("time") or None, str(a.get("repeat") or "once"), a.get("day") or None)
        except ValueError as e:
            if "already over" in str(e):
                return "That moment is already over, so I cannot remind you then."
            raise
        o = self.mem.order(i)
        if not o["time"]:
            return f"Your order is kept: {o['text'].rstrip('.')}."
        when = "every day" if o["repeat"] == "daily" else "once"
        if o["day"]:
            ahead_ = (datetime.fromisoformat(o["day"]).date() - datetime.now().date()).days
            when = "today" if not ahead_ else "tomorrow" if ahead_ == 1 else f"on {datetime.fromisoformat(o['day']):%A, %d %B}"
        return f"I will remind you {when} at {o['time']}: {o['text'].rstrip('.')}."

    def _do_cancel_order(self, a):
        return "The order is gone." if self.mem.cancel_order(int(a["id"])) else "I have no order with that number."

    def _look(self):
        out = repair.check(self.mem, self.brain)
        if self.speech:
            good, text = self.speech.health()
            out.append({"id": "voice", "name": "My voice and ears", "ok": good, "text": text, "fix": ""})
        return out

    def _do_check_self(self, a):
        self.health = self._look()
        bad = [c for c in self.health if not c["ok"]]
        if not bad:
            return "I checked everything in me. All is well."
        text = " ".join(f"{c['name']}: {c['text']}" for c in bad)
        return text + (" Say \"repair yourself\" and I will mend what I can." if any(c["fix"] for c in bad) else "")

    def _do_repair_self(self, a):
        said, restart, ask = repair.repair(self.mem, self.brain)
        self.health = self._look()
        if ask:
            said.append(self._need_yes("restore_backup", {}))
        if restart:
            said.append("I will start again now.")
            self.again()
        return " ".join(said) or "Nothing in me is broken, so there is nothing to repair."

    def _do_restore_backup(self, a):
        try:
            when = self.mem.restore()
        except RuntimeError as e:
            return str(e)
        self.send("cleared")  # the talk is the one from the copy now
        return f"My memory is back, from the copy of {when}."

    def _do_clear_talk(self, a):
        self.mem.clear_talk()
        self.send("cleared")
        return "Our talk is cleared. The older copies of my memory may still hold it until newer copies replace them."

    def _do_check_update(self, a):
        try:
            self.new_version = repair.newer()
        except (OSError, RuntimeError):
            return "I could not look for a newer version. Please check the internet."
        return f"A newer version is ready: {self.new_version}." if self.new_version else f"I am the newest version, {VERSION}."

    def _do_install_update(self, a):
        try:
            self.mem.backup()
            repair.install()
        except Exception as e:
            log.exception("update")
            return f"The update did not work: {e}. I am still the old version, and nothing is lost."
        self.again()
        return "The new version is in place. I will start again now."

    def _do_rest(self, a):
        self.stop_work()
        self.awake, self.pending = False, None
        return f"I will rest, {self.me}. Your reminders still work. Say Arise when you need me."

    def again(self):
        self.restart = True
        if self.awake:
            (paths.home() / "stay-awake").touch()
        threading.Timer(1.5, self.stopping.set).start()

    def close(self):
        """The end: no helper, no hidden browser and no open memory stays behind."""
        self.stopping.set()
        self.stop_work()
        self.owl.halt.set()
        self.ghosts.browser.close(last=True)
        with self.busy:
            self.mem.close()

    # ---- the quiet work behind
    def tick(self, now=None):
        for o in self.mem.due(now):
            text = o["text"].rstrip(".")
            self.tell(f"{self.me}, you asked me to remind you at {o['time']} on {o['moment']:%d %b}, but I was not running. {text}." if o["late"]
                      else f"{self.me}, it is {o['time']}. {text}.", "reminder")
            self.send("state")
            if not self.ears:
                self.on_call()

    def offer(self):
        """The Toolsmith has something new: ask for the yes in a quiet moment."""
        last = self.mem.talk(1)
        if not self.smith.offers or not self.awake or self.pending or self.working or last and time.time() - last[-1]["at"] < 4 or not self.busy.acquire(blocking=False):
            return
        try:
            i = self.smith.offers.pop(0)
            if (self.mem.tool(i) or {"kept": 1})["kept"] == 0:
                self.tell(self.do("keep_tool", {"id": i}))
        finally:
            self.busy.release()

    def run(self):
        """Reminders, new tools, the Night Owl, a daily copy of the memory and a daily look for a newer version."""
        began, looked = time.time(), 0.0
        while not self.stopping.wait(5):
            try:
                self.tick()
                self.offer()
                self.owl.look()
                self.ghosts.browser.rest()
                if time.time() - began > 30:  # this version stands, so the way back is no longer needed
                    (paths.home() / "updated.json").unlink(missing_ok=True)
                if time.time() - looked > 6 * 3600:
                    looked = time.time()
                    self.mem.backup_today()
                    self._do_check_update({})
                    self.send("state")
            except Exception:
                log.exception("quiet work")
