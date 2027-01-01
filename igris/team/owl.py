"""The Night Owl: he works while the laptop is idle.

He prepares answers to the questions that come often, tries out the saved tools, lets the Traitor attack once a week, and
keeps the morning words ready. He stops at once when somebody touches the laptop, runs only on the charger and with
internet, and has a small budget for every day, so that the free limits of the brains stay for the Monarch."""
import logging
import random
import sys
import threading
import time
from datetime import date, datetime

from .. import paths
from .toolsmith import Broken
from .web import Lost

log = logging.getLogger("igris")
IDLE = 300        # seconds without mouse and keyboard
A_DAY = 24        # questions he may look up in one day
TEST_TOOLS = 20 * 3600
ATTACK = 7 * 86400


def idle() -> float:
    """Seconds since somebody touched the laptop."""
    if sys.platform != "win32":
        return 0.0
    import ctypes

    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    x = Last(8)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(x)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - x.time) & 0xFFFFFFFF) / 1000


def plugged() -> bool:
    """Is the laptop on the charger?"""
    if sys.platform != "win32":
        return True
    import ctypes
    b = (ctypes.c_ubyte * 12)()
    return not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(b)) or b[0] != 0


class Owl:
    def __init__(self, me):
        self.me, self.halt, self.thread = me, threading.Event(), None
        self.idle, self.plugged = idle, plugged

    # ---- what he remembers of his own work
    def _book(self):
        b = paths.read_json(paths.home() / "owl.json", {})
        b = b if isinstance(b, dict) else {}
        if b.get("day") != date.today().isoformat():
            b.update(day=date.today().isoformat(), used=0)
        return b

    def _write(self, **change):
        paths.write_json(paths.home() / "owl.json", {**self._book(), **change})

    # ---- when he flies
    def look(self):
        """Called every few seconds: may he work now?"""
        free = self.me.settings()["owl"] and self.idle() > IDLE and self.plugged() and not self.me.working and self.me.brain.ready() and self.me.ghosts.possible()
        if not free:
            if self.thread:
                self.halt.set()
            return
        if not self.thread and time.time() - self._book().get("looked", 0) > 600:
            self.halt.clear()
            self.thread = threading.Thread(target=self._fly, daemon=True)
            self.thread.start()

    def _fly(self):
        try:
            self._write(looked=time.time())
            self.work()
        except Exception:
            log.exception("night owl")
        finally:
            self.thread = None

    def likely(self, now=None):
        """The questions that will probably come next, best first: asked often, and around this time of the day."""
        now, out = now or datetime.now(), []
        for r in self.me.mem.often(2):
            if not all(n == "look_up" for n, _ in r["jobs"]) or self.me.ahead.fresh(r):
                continue
            near = sum(min((h - now.hour) % 24, (now.hour - h) % 24) <= 2 for h in r["hours"])
            out.append((near * 2 + r["times"], r))
        return [r for _, r in sorted(out, key=lambda x: -x[0])]

    def work(self):
        """One flight. Returns what he did, for the log and for the tests."""
        did, used = [], self._book().get("used", 0)
        for r in self.likely()[:6]:
            if self.halt.is_set() or used >= A_DAY:
                break
            used += 1
            self._write(used=used)
            if self.me.ahead.prepare(r, "the laptop is idle", self.halt):
                did.append("answer")
        book = self._book()
        if not self.halt.is_set() and time.time() - book.get("tools", 0) > TEST_TOOLS:
            did += self._try_tools()
            self._write(tools=time.time())
        if not self.halt.is_set() and time.time() - book.get("attack", 0) > ATTACK:
            self._write(attack=time.time())
            self.me.traitor.attack(self.halt)
            did.append("attack")
        if did:
            log.info("night owl: %s", ", ".join(did))
        return did

    def _try_tools(self):
        """Does every tool for the web still work? One that is broken three times in a row is put away."""
        did = []
        for t in self.me.smith.rows():
            if self.halt.is_set() or t["recipe"]["kind"] != "web":
                continue
            try:
                self.me.smith.web(t["recipe"], t["recipe"]["slots"], self.halt)
                self.me.mem.change_tool(t["id"], bad=0)
                did.append("tool fine")
            except (Broken, Lost):
                if self.halt.is_set():
                    break
                self.me.mem.change_tool(t["id"], bad=t["bad"] + 1)
                if t["bad"] + 1 >= 3:
                    self.me.mem.drop_tool(t["id"])
                    self._write(gone=[*self._book().get("gone", []), t["name"]][-5:])
                did.append("tool broken")
            self.halt.wait(random.uniform(1, 3))
        return did

    # ---- the first words of the day
    def morning(self):
        """What he has ready when the Monarch wakes Igris for the first time on a day."""
        b = self._book()
        if b.get("greeted") == b["day"]:
            return ""
        self._write(greeted=b["day"], gone=[], tricks="")
        words, ready = [], [r for r in self.me.mem.often(2) if self.me.ahead.fresh(r) and r["text"] in self.me.ahead.guessed]
        today = [o for o in self.me.mem.orders() if o["time"] and (not o["day"] or o["day"] == b["day"]) and o["time"] > f"{datetime.now():%H:%M}"]
        if len(today) > 1:
            words.append(f"You have {len(today)} reminders today.")
        if ready:
            words.append("While you were away I looked up what you often ask. " + " ".join(r["said"] for r in ready[:2]))
        if b.get("gone"):
            words.append(f"My tool {b['gone'][0]} did not work any more, so I put it away.")
        if b.get("tricks"):
            words.append(b["tricks"])
        return " ".join(words)
