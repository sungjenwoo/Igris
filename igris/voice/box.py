"""The voice box: his ears and his mouth in a process of their own, so that his bar stays smooth and a fall here never stops Igris.

It is started by igris/voice/__init__.py. Orders come in and news goes out as lines of JSON.
in:  say {text}, hush, mode {ears: off|rest|awake, talk}, names {names}, better, keys, try {voice}, forget, quit
out: ready, woke, hearing, heard, speech, stop, speaking, mic, voices, fell, tried
"""
import json
import logging
import os
import queue
import sys
import threading
import time

from . import fetch

log = logging.getLogger("igris")
SAMPLE = "I am here, my Monarch. This is how I speak."


class Box:
    def __init__(self, tell, out=None, mic=None, meter=None, hearing=None):
        from . import ears, mouth, sound
        self.tell, self.jobs, self.turn, self.closing = tell, queue.Queue(), 0, threading.Event()
        self.now = ""  # the words he says at this moment
        self.ears, self.trouble, self.fell, self.talk = None, "", set(), True
        self.mouth = mouth.Mouth(fetch.folder() / fetch.LAST)
        self.speaker = sound.Speaker(out or sound.Out, self._speaking, lambda block: self.ears and self.ears.playing(block))
        try:
            self.ears = ears.Ears(hearing or ears.Hearing(fetch.folder()), self._heard, mic, meter)
            self.ears.mode = "off"
            ears.start(self.ears)
            self._better()
        except Exception as e:
            log.exception("ears")
            self.trouble = f"my ears did not start ({type(e).__name__})"
        threading.Thread(target=self._talker, daemon=True).start()
        threading.Thread(target=self.mouth.tidy, daemon=True).start()
        self.tell("ready", self.trouble)
        self.voices()

    def _better(self):
        """His better ears need some seconds to start. The small ones hear meanwhile."""
        if self.ears and hasattr(self.ears.hearing, "better"):
            threading.Thread(target=self.ears.hearing.better, daemon=True).start()

    def voices(self):
        self.tell("voices", {"voices": self.mouth.status(), "last": self.mouth.last, "speaker": self.speaker.why})

    # ---- from the ears
    def _heard(self, kind, data):
        if kind == "speech" and data:
            threading.Thread(target=self.mouth.warm, daemon=True).start()
        if kind in ("stop", "woke"):
            self.hush()
        self.tell(kind, data)

    def _speaking(self, on):
        if self.ears:
            self.ears.speaking(on, self.now)
        self.tell("speaking", on)

    # ---- speaking
    def hush(self):
        self.turn += 1
        while True:
            try:
                self.jobs.get_nowait()
            except queue.Empty:
                break
        self.speaker.stop()
        if self.ears:
            self.ears.stopped = time.time()  # his own word, cut in the middle, can sound like "stop"

    def _talker(self):
        import numpy as np
        from . import effect, mouth, words
        while not self.closing.is_set():
            text, turn, only = self.jobs.get()
            on, first, said = (lambda: turn == self.turn and not self.closing.is_set()), True, False
            parts = words.pieces(words.spoken(text))
            row = [v for v in self.mouth.voices if v.id == only]
            old, before = self.mouth.voices, [v.until for v in self.mouth.voices]
            try:
                if row:
                    row[0].wake()
                    self.mouth.voices = row
                for x, v in self.mouth.speak(parts, on):
                    y = effect.wear(x, mouth.RATE, v.speed)
                    lead, tail = int(effect.LEAD * mouth.RATE), int(effect.TAIL * mouth.RATE)
                    if first and not self.speaker.busy():  # the echo before the first word may be short
                        cut, soft = lead // 2, mouth.RATE // 20
                        y, lead = y[cut:].copy(), lead - cut
                        y[:soft] = (y[:soft] * np.linspace(0, 1, soft)[:, None]).astype(y.dtype)
                    wait = time.time() + 3
                    while first and on() and self.ears and self.ears.on and time.time() < wait:
                        time.sleep(.03)  # he does not speak into the Monarch's words
                    while on() and len(self.speaker.sounds) > 3:
                        time.sleep(.05)
                    if not on():
                        break
                    self.now = (self.now + " " + text)[-2000:] if self.speaker.busy() else text
                    self.speaker.add(y, lead, tail)
                    first, said = False, True
                if only:
                    self.tell("tried", {"voice": only, "problem": self.speaker.why if said else "it said nothing"})
            except mouth.Silent as e:
                log.info("no voice: %s", e)
                if only:
                    self.tell("tried", {"voice": only, "problem": str(e)})
            except Exception:
                log.exception("talker")
                if only:
                    self.tell("tried", {"voice": only, "problem": "something went wrong"})
            finally:
                self.mouth.voices = old
            v = old[0]
            if v.until != before[0] and v.until > time.time() + 600 and v.why not in self.fell and not only:
                self.fell.add(v.why)
                self.tell("fell", v.why)
            self.voices()

    # ---- orders from Igris
    def order(self, a):
        do = a.get("do")
        if do == "say" and self.talk:
            self.jobs.put((str(a["text"]), self.turn, ""))
        elif do == "hush":
            self.hush()
        elif do == "mode":
            self.talk = a.get("talk") is not False
            if not self.talk:
                self.hush()
            if self.ears:
                self.ears.mode = a["ears"]
                if a["ears"] == "awake":
                    threading.Thread(target=self.mouth.warm, daemon=True).start()
        elif do == "better":
            self._better()
        elif do == "names":
            if self.ears:
                self.ears.hearing.names = "/".join(str(n).replace("/", " ") for n in a["names"])
        elif do == "keys":
            for v in self.mouth.voices:
                v.wake()
            self.mouth.voices[0].looked = 0
            self.fell.clear()
            threading.Thread(target=lambda: (self.mouth.voices[0].count() if self.mouth.voices[0].ready() else None, self.voices()), daemon=True).start()
        elif do == "try":
            self.hush()
            self.jobs.put((SAMPLE, self.turn, str(a["voice"])))
        elif do == "forget":
            self.mouth.forget()
        elif do == "quit":
            self.close()

    def close(self):
        self.closing.set()
        self.hush()
        self.speaker.closing = True
        if self.ears:
            self.ears.closing = True


def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s voice %(message)s")
    news, lock = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n"), threading.Lock()
    try:
        os.dup2(2, 1)  # what a library prints goes to the log and not into the news
    except OSError:
        pass
    sys.path.insert(0, str(fetch.packages()))

    def tell(kind, data=None):
        with lock:
            try:
                news.write(json.dumps({"kind": kind, "data": data}) + "\n")
                news.flush()
            except OSError:
                os._exit(0)
    box = Box(tell)
    for line in sys.stdin:
        try:
            box.order(json.loads(line))
        except (ValueError, KeyError, TypeError):
            log.exception("order")
        if box.closing.is_set():
            break
    box.close()
    time.sleep(.2)
    os._exit(0)  # Igris is gone or wants it so. Nothing here needs more time


if __name__ == "__main__":
    main()
