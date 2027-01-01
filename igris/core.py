"""Igris himself: awake or resting, what he hears, what he answers and what he is allowed to do."""
import json
import logging
import queue
import re
import threading
import time
from datetime import datetime

from . import VERSION, agent, hands, paths, places, repair, rules, simple
from .brain import Brain, NoBrain, prompt
from .memory import Memory

log = logging.getLogger("igris")
WAIT_FOR_YES = 180


class Igris:
    def __init__(self):
        self.mem = Memory()
        self.brain = Brain()
        self.task = None               # the screen agent, while it works
        self.words = ""                # what the Monarch said last
        self.awake = False
        self.voice = False             # True when the voice part runs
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
        return {"me": str(s.get("me") or "Monarch"), "models": s.get("models") if isinstance(s.get("models"), dict) else {}}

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

    def tell(self, text, kind="igris"):
        row = self.mem.say(kind, text)
        self.send("talk", row)
        return row

    def hearing(self, text):
        """The voice part can show words here while they are still being spoken."""
        self.send("hearing", " ".join(str(text).split())[:300])

    def _mood(self, m):
        self.mood = m
        self.send("state")

    def state(self):
        p = self.pending
        if p and p["until"] < time.time():
            p = self.pending = None
        return {"awake": self.awake, "mood": self.mood, "version": VERSION, "me": self.me, "voice": self.voice, "new_version": self.new_version,
                "facts": self.mem.facts(), "orders": self.mem.orders(), "rules": rules.RULES, "brains": self.brain.status(),
                "last_brain": self.brain.last, "health": self.health, "pending": {"id": p["id"], "ask": p["ask"]} if p else None}

    # ---- waking and resting
    def wake(self):
        with self.busy:
            if self.awake:
                return self.tell(f"I am already awake, {self.me}.")
            self.awake = True
            self._mood("calm")
            h = datetime.now().hour
            part = "Good morning" if 4 <= h < 12 else "Good afternoon" if h < 17 else "Good evening"
            words = [f"I am awake, {self.me}. {part}."]
            timed = [o for o in self.mem.orders() if o["time"]]
            if timed:
                now = f"{datetime.now():%H:%M}"
                nxt = min(timed, key=lambda o: (o["time"] <= now, o["time"]))
                words.append(f"Your next reminder is at {nxt['time']}: {nxt['text'].rstrip('.')}.")
            if self.new_version:
                words.append(f"A newer version of me is ready, {self.new_version}. Say \"update yourself\" when you want it.")
            if not self.brain.ready():
                words.append("I have no brain key yet, so I can only do simple things. Say \"open brain\" and add a free key there.")
            return self.tell(" ".join(words))

    def rest(self):
        if self.task:
            self.task.stop()
        with self.busy:
            self.awake, self.pending = False, None
            self._mood("resting")
            return self.tell(f"I will rest, {self.me}. Your reminders still work. Say Arise when you need me.")

    # ---- hearing
    def hear(self, text: str):
        """Everything the Monarch says comes in here, typed today and spoken later."""
        text = rules.hide_secrets(" ".join(text.split())[:4000])
        if not text:
            return
        if self.task and not self.pending and simple.command(text) in ("no", "rest"):  # "stop" works at once
            return self.task.stop()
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
        if what in ("check", "repair", "check_update", "update", "clear"):
            self._mood("thinking")
            action = {"check": "check_self", "repair": "repair_self", "update": "install_update", "clear": "clear_talk"}.get(what, what)
            return self.tell(self.do(action, {}))
        page = simple.page(text)
        if page is not None:  # "show me your orders", "close it"
            self.send("page", "" if page == "workspace" else page)
            if page:
                self.on_page(page)
            return self.tell(f"Here {'are my' if page in ('orders', 'rules', 'settings') else 'is my'} {page}." if page else "Closed.")
        self._mood("thinking")
        try:
            self.tell(self._think(text))
        except NoBrain as e:
            done = simple.answer(text, self.mem, self.me)
            if done and done[0] == "say":
                self.tell(done[1])
            elif done:
                self.tell(self.do(done[1], done[2]))
            else:
                self.tell(("I am awake. " if woke else "") + str(e))

    def _think(self, text):
        talk = [t for t in self.mem.talk(17) if t["who"] in ("me", "igris")][:-1]
        msgs = [{"role": "system", "content": prompt(self.me, self.mem.for_brain(text), self.mem.orders())}]
        msgs += [{"role": "user" if t["who"] == "me" else "assistant", "content": t["text"]} for t in talk]
        msgs.append({"role": "user", "content": text})
        did = []
        for _ in range(6):
            try:
                a = self.brain.ask(msgs)
            except NoBrain:
                if did:  # the work is done, only the last sentence is missing
                    return " ".join(did)
                raise
            calls = a.get("tool_calls") or []
            if not calls:
                return _tidy(a["content"])
            msgs.append(a)
            for c in calls:
                name = c.get("function", {}).get("name", "")
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                    result = self.do(name, args if isinstance(args, dict) else {})
                except rules.Refused as e:
                    result = f"Refused by my rules: {e}"
                except (ValueError, KeyError, TypeError):
                    result = "That did not work, because something was missing or written wrongly."
                did.append(result)
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": name, "content": result})
            if not self.awake or self.pending:  # he went to rest, or he waits for a yes: these words are fixed
                return did[-1]
        return " ".join(did)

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
            if self.task:
                return "I am still busy with the last task. Say stop if I should leave it."
            if not hands.ready() or not eyes:
                return "For that I need a Windows laptop." if not hands.ready() else "For that I need a brain that can look at pictures. Say \"open brain\" and add a free key from Google Gemini or Groq."
            ask = f"Shall I use your laptop for this: {text.rstrip('.')}? Pictures of your screen go to {eyes} while I work. Press Esc or move the mouse to stop me."
        else:
            ask = "Shall I clear our whole talk? My memories and your orders stay." if action == "clear_talk" else \
                "My memory needs to be brought back from the last good copy. Newer things may be missing. Shall I do it?"
        self._n += 1
        self.pending = {"id": self._n, "action": action, "args": args, "text": text, "ask": ask, "until": time.time() + WAIT_FOR_YES}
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
                return self.tell("Then I leave it as it is.")
            row = {"forget": self.mem.fact, "cancel_order": self.mem.order}.get(p["action"])
            if row and (row(int(p["args"]["id"])) or {"text": None})["text"] != p["text"]:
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
        return "The page is open."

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
        place, clue = agent.guess_place(self.brain, hands.shrink(path))
        if not place:
            return "There is no position inside this photo, and I see nothing in it that tells me the place."
        hands.open_page(places.on_map(place))
        return f"There is no position inside this photo, so this is only my guess: {place}. {clue}"

    def _do_use_laptop(self, a):
        if self.task:
            return "I am still busy with the last task."
        agent.Agent(self, " ".join(str(a["task"]).split())[:600], hands.Hands()).start()
        return "I am on it."

    def _do_remember(self, a):
        self.mem.remember(str(a["text"]), str(a.get("about", "other")))
        return "I will remember that."

    def _do_search_memory(self, a):
        hits = self.mem.search(str(a.get("query", "")))
        return "\n".join(f"{f['id']}. {f['text']}" for f in hits) or "Nothing in memory fits."

    def _do_forget(self, a):
        return "It is forgotten." if self.mem.forget(int(a["id"])) else "I have no memory with that number."

    def _do_add_order(self, a):
        i = self.mem.add_order(str(a["text"]), a.get("time") or None, str(a.get("repeat") or "once"))
        o = self.mem.order(i)
        if not o["time"]:
            return f"Your order is kept: {o['text'].rstrip('.')}."
        return f"I will remind you {'every day' if o['repeat'] == 'daily' else 'once'} at {o['time']}: {o['text'].rstrip('.')}."

    def _do_cancel_order(self, a):
        return "The order is gone." if self.mem.cancel_order(int(a["id"])) else "I have no order with that number."

    def _do_check_self(self, a):
        self.health = repair.check(self.mem, self.brain)
        bad = [c for c in self.health if not c["ok"]]
        if not bad:
            return "I checked everything in me. All is well."
        text = " ".join(f"{c['name']}: {c['text']}" for c in bad)
        return text + (" Say \"repair yourself\" and I will mend what I can." if any(c["fix"] for c in bad) else "")

    def _do_repair_self(self, a):
        said, restart, ask = repair.repair(self.mem, self.brain)
        self.health = repair.check(self.mem, self.brain)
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
        self.awake, self.pending = False, None
        return f"I will rest, {self.me}. Your reminders still work. Say Arise when you need me."

    def again(self):
        self.restart = True
        if self.awake:
            (paths.home() / "stay-awake").touch()
        threading.Timer(1.5, self.stopping.set).start()

    # ---- the quiet work behind
    def tick(self, now=None):
        for o in self.mem.due(now):
            text = o["text"].rstrip(".")
            self.tell(f"{self.me}, you asked me to remind you at {o['time']} on {o['moment']:%d %b}, but I was not running. {text}." if o["late"]
                      else f"{self.me}, it is {o['time']}. {text}.", "reminder")
            self.send("state")
            if not self.ears:
                self.on_call()

    def run(self):
        """Reminders, a daily copy of the memory and a daily look for a newer version."""
        began, looked = time.time(), 0.0
        while not self.stopping.wait(5):
            try:
                self.tick()
                if time.time() - began > 30:  # this version stands, so the way back is no longer needed
                    (paths.home() / "updated.json").unlink(missing_ok=True)
                if time.time() - looked > 6 * 3600:
                    looked = time.time()
                    self.mem.backup_today()
                    self._do_check_update({})
                    self.send("state")
            except Exception:
                log.exception("quiet work")


def _tidy(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"[*_`#]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}", "", text).strip()
    return rules.hide_secrets(text) or "I am here."
