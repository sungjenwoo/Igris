"""One Step Ahead: he prepares the next step before anybody asks for it.

Three other parts of him live where they are needed: Ghost Hands open the best pages while the brain still reads the list of
results, the screen agent plans steps for windows that are not open yet, and the brain asks a second model when the first is
slow. Here he opens the lines to the brains and the hidden browser as soon as the Monarch calls Igris, and he learns what
usually comes after what. He never sends out words that were not sent yet."""
import logging
import threading
import time
from datetime import datetime

from .. import simple

log = logging.getLogger("igris")
FRESH = 3 * 3600   # an answer that was prepared counts this long
QUICK = 20 * 60    # and only this long, when it is about something that changes all the time
AGAIN = 90         # seconds before he warms everything up again


class Ahead:
    def __init__(self, me):
        self.me, self.warmed, self.busy = me, 0.0, threading.Lock()
        self.before = ""   # what was asked last
        self.guessed = {}  # what he has prepared by himself, to see how often he was right

    def warm(self):
        """The Monarch is about to speak: open everything that takes time."""
        if time.time() - self.warmed < AGAIN:
            return
        self.warmed = time.time()
        threading.Thread(target=self._warm, daemon=True).start()

    def _warm(self):
        try:
            self.me.brain.warm()
            if self.me.brain.ready() and self.me.ghosts.possible():
                self.me.ghosts.warm()
        except Exception as e:  # it is only a preparation, so a failure is no news for the Monarch
            log.info("ahead: %s", e)

    # ---- answers that are there before the question
    @staticmethod
    def fresh(row, now=None):
        """Is the prepared answer still good?"""
        now = now or time.time()
        fast = simple.changes_fast(row["text"])
        return bool(row and row["said"]) and now - row["said_at"] < (QUICK if fast else FRESH)

    def ready(self, text):
        """An answer that he or the Night Owl has prepared, or ''. It says when it was looked up, when that is some time ago."""
        row = self.me.mem.known(text)
        if not row or not self.fresh(row) or not simple.stands_alone(text):
            return ""
        if text in self.guessed:
            log.info("ahead: the guess was right")
        old = time.time() - row["said_at"]
        return row["said"] + (f" I looked that up at {datetime.fromtimestamp(row['said_at']):%H:%M}." if old > 240 else "")

    def next(self, text):
        """What usually comes after this? When it is nearly always the same, its answer is prepared now."""
        before, self.before = self.before, text
        if not self.me.ghosts.possible():
            return before
        for row in self.me.mem.often(3):
            after = [b for b in row["before"] if b]
            if row["text"] != text and len(after) > 2 and after.count(text) >= .6 * len(after) and not self.fresh(row):
                threading.Thread(target=self.prepare, args=(row, "it usually comes next"), daemon=True).start()
                break
        return before

    def prepare(self, row, why, halt=None):
        """Look up the answer to a question that was asked before. True when it is there."""
        from .ghosts import Work
        jobs = [a for n, a in row["jobs"] if n == "look_up"]
        if len(jobs) != len(row["jobs"]) or not jobs or not self.busy.acquire(blocking=False):
            return False
        try:
            work = Work()
            work.halt = halt or work.halt
            out = self.me.ghosts.look_up(jobs, work)
            if all(o and o["sure"] for o in out):
                self.me.mem.ready(row["text"], self.me.sentences(out))
                self.guessed[row["text"]] = time.time()
                log.info("ahead: an answer is ready, because %s", why)
                return True
        finally:
            self.busy.release()
        return False
