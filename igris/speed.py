"""How fast Igris is on this laptop. He measures every answer himself, so nobody has to believe a promise."""
import logging
import statistics
import threading
import time

from . import paths

KINDS = {"direct": "Clear orders", "ready": "Prepared answers", "tool": "My own tools", "talk": "Short talk", "web": "Questions for the internet", "first": "First answer when you ask several things", "hard": "Hard questions", "screen": "Work on your screen"}


class Speed:
    def __init__(self):
        self.lock = threading.Lock()

    def _rows(self):
        rows = paths.read_json(paths.home() / "speed.json", [])
        return [r for r in rows if isinstance(r, list) and len(r) == 3] if isinstance(rows, list) else []

    def add(self, kind, seconds):
        with self.lock:
            self._keep(kind, seconds)

    def _keep(self, kind, seconds):
        try:
            paths.write_json(paths.home() / "speed.json", [*self._rows(), [kind, round(seconds, 2), int(time.time())]][-300:])
        except OSError as e:  # a number that is lost must never cost the answer
            logging.getLogger("igris").info("speed: not written down, %s", e)

    def table(self):
        """[(words, seconds in the middle, how often)], newest thirty of each kind."""
        rows, out = self._rows(), []
        for kind, name in KINDS.items():
            took = [s for k, s, _ in rows if k == kind][-30:]
            if took:
                out.append((name, round(statistics.median(took), 1), len(took)))
        return out

    def words(self, brain=()):
        t = self.table()
        if not t:
            return "I have measured nothing yet. Give me a few tasks first, and then ask me again."
        said = "I measured this on your laptop. " + " ".join(f"{name}: {s:g} seconds." for name, s, _ in t)
        quick = next(iter(brain), None)
        return said + (f" My quickest model is {quick[1].split('/')[-1]}, with {quick[0]:.1f} seconds." if quick else "")
