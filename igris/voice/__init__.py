"""Igris's voice and ears, seen from Igris's side: what he says aloud, what he hears, and for whom it was meant.

start(igris) is called once when he starts. The work with sound is done by box.py in a process of its own.
"""
import json
import logging
import queue
import subprocess
import sys
import threading
import time

from .. import ROOT, simple
from . import fetch, words

log = logging.getLogger("igris")
FREE = 180       # seconds after the last words in which he needs no name
SURE, LOST = .72, .45  # below the first he asks whether he heard right, below the second he asks for the words again
DOUBT = 25       # seconds that "Did you say ...?" waits for its answer
DOZE = 600       # seconds without a word after which he goes to rest by himself
HIDE = 0x08000000 if sys.platform == "win32" else 0


class Voice:
    def __init__(self, igris, command=None):
        self.me, self.command, self.box, self.lock = igris, command, None, threading.Lock()
        self.ears = igris.listen()
        self.mic, self.voices, self.speaker, self.trouble, self.last = "", [], "", "", ""
        self.share, self.halt, self.up, self.talking, self.sound = None, threading.Event(), False, False, 0.0
        self.heard_at, self.asked, self.sent, self.offered, self.falls, self.tried = time.time(), 0, None, False, [], queue.Queue()
        self.doubt, self.names = ("", 0.0), None  # what he was not sure about, and the names his ears know

    # ---- what the Monarch chose
    def wish(self, name):
        return self.me.settings()["voice"].get(name) is not False

    def choose(self, **change):
        self.me.set(voice={**self.me.settings()["voice"], **change})
        self.mode()

    def state(self):
        return {"possible": fetch.possible(), "there": fetch.ready(), "fetching": self.share, "up": self.up, "speaking": self.talking, "talk": self.wish("talk"), "listen": self.wish("listen"),
                "mic": self.mic, "speaker": self.speaker, "trouble": self.trouble, "voices": self.voices, "last": self.last}

    def health(self):
        """(good, words) for 'check yourself'."""
        if (why := fetch.possible()):
            return False, why[0].upper() + why[1:] + "."
        if not fetch.ready():
            return False, "It is not here yet. Say \"set up your voice\" and I fetch it."
        bad = [w for w in (self.trouble, self.mic if self.mic != "ok" and self.wish("listen") else "", self.speaker) if w]
        if not self.up and not bad:
            bad = ["it has not started yet"]
        return not bad, " ".join(w[0].upper() + w[1:] + "." for w in bad) if bad else \
            "All fine. I speak with " + next((v["name"][0].lower() + v["name"][1:] for v in self.voices if v["ready"]), "no voice") + "."

    # ---- the voice box
    def order(self, do, **more):
        box = self.box
        if box:
            try:
                with self.lock:
                    box.stdin.write(json.dumps({"do": do, **more}) + "\n")
                    box.stdin.flush()
            except (OSError, ValueError):
                pass

    def mode(self):
        """Tell the box and the bar whether he listens now."""
        ears = "off" if not self.wish("listen") else "awake" if self.me.awake else "rest"
        if self.up and (ears, self.wish("talk")) != self.sent:
            self.sent = ears, self.wish("talk")
            self.order("mode", ears=ears, talk=self.wish("talk"))
        if self.up and ears == "awake" and (names := words.listen_for(f["text"] for f in self.me.mem.facts())) != self.names:
            self.names = names
            self.order("names", names=names)
        listens = self.up and ears != "off" and self.mic == "ok"
        ear = "Listening" if self.free() else "Say Igris first"
        if (listens, ear) != (self.me.voice, self.me.ear):
            self.me.voice, self.me.ear = listens, ear
            self.me.send("state")

    def free(self):
        """Can the Monarch speak without his name? For three minutes after the last words, while the laptop plays nothing."""
        return time.time() - self.heard_at < FREE and time.time() - self.sound > 3

    def run_box(self):
        while not self.me.stopping.is_set():
            if fetch.possible() or not fetch.ready():
                self.me.stopping.wait(2)
                continue
            began = time.time()
            try:
                with subprocess.Popen(self.command or [fetch.python(), "-m", "igris.voice.box"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", creationflags=HIDE) as self.box:
                    for line in self.box.stdout:
                        try:
                            a = json.loads(line)
                            getattr(self, "on_" + a["kind"], lambda data: None)(a["data"])
                        except Exception:
                            log.exception("news from the voice")
                code = self.box.returncode
            except (OSError, ValueError) as e:
                code = str(e)
            self.box, self.up, self.sent, self.talking = None, False, None, False
            if self.me.stopping.is_set():
                return
            log.warning("the voice box fell (%s)", code)
            self.falls = [t for t in self.falls if time.time() - t < 900] + [time.time()]
            self.trouble = "my voice fell, and I start it again"
            self.mode()
            if len(self.falls) > 4:
                self.trouble = "my voice falls again and again. The reason is in igris.log"
                self.me.send("state")
                self.me.stopping.wait(900)
            else:
                self.me.stopping.wait(1 if time.time() - began > 60 else 4)

    # ---- news from the voice box
    def on_ready(self, trouble):
        self.up, self.trouble, self.sent, self.names = True, trouble or "", None, None
        self.mode()

    def on_voices(self, data):
        self.voices, self.last, self.speaker = data["voices"], data["last"], data["speaker"]
        self.me.send("state")

    def on_mic(self, state):
        self.mic = state
        self.mode()
        self.me.send("state")

    def on_speaking(self, on):
        self.talking = on
        self.heard_at = time.time()

    def on_stop(self, _):
        self.heard_at = time.time()
        if self.me.task:
            self.me.stop_work()

    def on_woke(self, rest):
        self.heard_at, self.sound = time.time(), 0.0
        rest = self.mend(words.heard(rest)[1])
        if not self.me.awake:
            self.hear("Arise" + (f", {rest}" if rest else ""))
        elif rest:
            self.hear(rest)

    def on_tried(self, data):
        self.tried.put(data)

    def on_fell(self, why):
        """His real voice cannot go on. Said once, in the voice that took its place."""
        if "letters" in why:
            self.me.tell(f"My real voice is used up for this month, {self.me.me}. I go on with the second one.")
        else:
            self.me.tell(f"I cannot use my real voice, {self.me.me}: {why}. I go on with the second one.")

    def for_him(self, data, named):
        if data["sound"]:
            self.sound = time.time()
        return self.me.awake and (named or self.free() or words.wakes(data["text"]) is not None)

    def on_hearing(self, data):
        named, _ = words.heard(data["text"])
        if self.for_him(data, named):
            self.me.hearing(data["text"])

    def on_heard(self, data):
        sure = data.get("sure")
        named, text = words.heard(data["text"], data.get("named", False) and sure is None)
        named = named or data.get("named", False)
        fresh, (doubt, asked), self.doubt = time.time() - self.heard_at < 40, self.doubt, ("", 0.0)
        if not self.for_him(data, named):
            log.info("heard something that was not for him (%.1f s)", data.get("seconds", 0))
            self.me.send("hearing", "")
            return self.mode()
        pending, what = self.me.pending, simple.command(text)
        if not text and not (named and not simple.plain(data["text"]).split()[1:]):
            return self.me.send("hearing", "")
        self.heard_at = time.time()
        if pending and (said := words.yes_or_no(text)):
            return self.hear(said)
        if doubt and time.time() - asked < DOUBT and (said := words.right_or_wrong(text)):
            return self.hear(doubt) if said == "yes" else self.me.tell(f"Then please say it again, {self.me.me}.")
        if not text or pending and what == "yes":
            return self.me.tell(f"Please say yes or no, {self.me.me}." if pending else f"I am listening, {self.me.me}.")
        if what == "no" and not pending and not self.me.task:  # "stop", and there is nothing to stop
            return self.me.send("hearing", "")
        if words.STOP.fullmatch(text.strip(" .")) and self.me.task:
            text = "stop"
        text = self.mend(text)
        if sure is not None and sure < SURE and not (sure >= LOST and (what or simple.know(text, self.me.mem, self.me.me))):
            log.info("not sure what I heard (%.2f)", sure)
            if not fresh and not named:  # people who talk in the room
                return self.me.send("hearing", "")
            if sure < LOST:
                return self.me.tell(f"I did not hear that well, {self.me.me}. Please say it again.")
            self.doubt = text, time.time()
            return self.me.tell(f"Did you say: {text.rstrip('.?!')}?")
        self.hear(text)

    def hear(self, text):
        threading.Thread(target=self.me.hear, args=(text,), daemon=True).start()

    def mend(self, text):
        return words.mend(text, [f["text"] for f in self.me.mem.facts()])

    # ---- what he says
    def say(self, text):
        if text and self.up and self.wish("talk"):
            self.order("say", text=text)

    def listen(self):
        """Everything that Igris tells the windows comes here too."""
        while not self.me.stopping.is_set():
            try:
                kind, data = self.ears.get(timeout=1)
            except queue.Empty:
                kind, data = "", None
            if self.ears not in self.me.ears:
                self.me.ears.add(self.ears)
            try:
                if kind == "talk" and data["who"] == "me":  # a new order: what he was saying is over
                    self.heard_at = time.time()
                    self.order("hush")
                elif kind == "talk" and data["who"] in ("igris", "reminder"):
                    self.heard_at = time.time()
                    self.say(data.get("new", data["text"]))
                elif kind == "part":
                    self.say(data)
                elif kind == "state":
                    p = self.me.pending
                    if p and p["id"] != self.asked:
                        self.asked = p["id"]
                        if p["action"] == "step":  # the other questions are told as talk
                            self.say(p["ask"])
                elif kind == "cleared":
                    self.order("forget")
                self.mode()
                if not kind:
                    self._quiet()
            except Exception:
                if not self.me.stopping.is_set():
                    log.exception("voice")

    def _quiet(self):
        """In a quiet second: offer to fetch the voice, or rest after a long silence."""
        me = self.me
        if not me.awake or me.pending or me.working or self.talking:
            return
        if fetch.missing() and not fetch.possible() and not self.offered and self.wish("offer") and time.time() - self.heard_at > 4:
            if me.busy.acquire(blocking=False):
                try:
                    self.offered = True
                    me.tell(me.do("set_up_voice", {}))
                finally:
                    me.busy.release()
        elif me.voice and time.time() - self.heard_at > DOZE:
            me.doze()

    # ---- bringing it onto the laptop
    @staticmethod
    def missing():
        """Megabytes that are not here yet."""
        return 0 if fetch.possible() else round(sum(r[3] for r in fetch.missing()) / 1e6)

    def set_up(self):
        """After the Monarch's yes."""
        if (why := fetch.possible()):
            return f"That is not possible here: {why}."
        if not fetch.missing():
            self.choose(talk=True, listen=True)
            return "My voice is already here."
        if self.share is not None:
            return "I am already fetching it."
        from ..team.ghosts import Work
        self.share, work = 0.0, Work("Fetching my voice")
        self.me.begin(work)
        threading.Thread(target=self._fetch, args=(work,), daemon=True).start()
        return "I fetch my voice now. It takes a few minutes, and you can go on meanwhile."

    def _fetch(self, work):
        shown, had = [0], fetch.ready()

        def progress(share):
            self.share = share
            if int(share * 100) != shown[0]:
                shown[0] = int(share * 100)
                work.label = f"Fetching my voice, {shown[0]} percent"
                self.me.send("state")
        try:
            fetch.get(progress, work.halt)
            said = ""
        except fetch.Stopped:
            said = "I stopped. Say \"set up your voice\" and I go on where I was."
        except Exception as e:
            log.exception("fetching the voice")
            said = f"I could not fetch my voice: {e}. Say \"set up your voice\" and I try again."
        finally:
            self.share = None
            self.me.end(work)
        if said:
            return self.me.tell(said)
        if had:
            self.order("better")
            return self.me.tell(f"My better ears are in place, {self.me.me}. Speak to me the way you like.")
        end = time.time() + 40
        while not (self.up and self.mic) and time.time() < end and not self.me.stopping.is_set():
            time.sleep(.2)
        bad = f" But I do not hear you yet: {self.mic or 'the microphone did not answer'}." if self.mic != "ok" else " Speak to me, and say Arise when I rest."
        self.me.tell(f"My voice is in place, {self.me.me}." + bad)

    def try_voice(self, name):
        """Say one line with one of the three voices. Returns '' or the problem."""
        if not self.up:
            return "my voice is not in place yet"
        while not self.tried.empty():
            self.tried.get()
        self.order("keys")
        self.order("try", voice=name)
        end = time.time() + 40
        while time.time() < end:
            try:
                got = self.tried.get(timeout=max(.1, end - time.time()))
                if got["voice"] == name:
                    return got["problem"]
            except queue.Empty:
                break
        return "it took too long"


def start(igris):
    igris.speech = v = Voice(igris)
    for f in (v.listen, v.run_box):
        threading.Thread(target=f, daemon=True).start()
    if (why := fetch.possible()):
        log.info("voice: %s", why)
    return v
