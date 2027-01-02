"""Igris's ears. Everything here stays on the laptop: no sound is stored or sent.

While he rests, only the word Arise goes further. While he speaks, only the word stop does, so that he never listens to himself.
"""
import collections
import logging
import os
import threading
import time

import numpy as np

from .. import simple
from . import sound, words

log = logging.getLogger("igris")
HEAR, WINDOW = sound.HEAR, sound.WINDOW
BEFORE, PAUSE, THINKS, LONGEST = .6, .5, 1.5, 28.0    # seconds: kept from before the first word, waited for more words, waited when the sentence has no end yet, one sentence at most
LOW = 32
SOFT = np.sinc(np.arange(-LOW // 2, LOW // 2 + 1) * .62) * np.hanning(LOW + 3)[1:-1]  # leaves out what is too high for the microphone's pace
SOFT /= SOFT.sum()
PAD = np.zeros(int(HEAR * .4), np.float32)
KEEP = .35  # seconds
BOOST = 1.0  # how much a known name is preferred
SLOW = 2.5  # seconds: when the better ears need longer than this again and again, the small ones go on alone


class Hearing:
    """Turns sound into words (NVIDIA Parakeet), knows speech from noise (Silero), and has a second ear for the word Arise alone (Zipformer)."""
    def __init__(self, folder):
        import sherpa_onnx as so
        d = next(folder.glob("*parakeet*110m*"))
        self.model = so.OfflineRecognizer.from_nemo_ctc(model=str(d / "model.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2)
        self.folder, self.big, self.names, self.took = folder, None, "", collections.deque(maxlen=4)
        c = so.VadModelConfig()
        c.silero_vad.model = str(folder / "silero_vad.onnx")
        c.silero_vad.threshold, c.silero_vad.min_silence_duration, c.silero_vad.min_speech_duration, c.silero_vad.max_speech_duration = .45, .30, .12, 30
        c.silero_vad.window_size, c.sample_rate, c.num_threads = WINDOW, HEAR, 1
        self.vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=60)

        d = next(folder.glob("*kws*"))
        name = lambda part, kind="": str(d / f"{part}-epoch-12-avg-2-chunk-16-left-64{kind}.onnx")

        def one_word(file, lines):
            (folder / file).write_text(lines, encoding="utf-8")
            return so.KeywordSpotter(tokens=str(d / "tokens.txt"), encoder=name("encoder", ".int8"), decoder=name("decoder"), joiner=name("joiner", ".int8"),
                                     keywords_file=str(folder / file), keywords_threshold=.1, keywords_score=1.5, num_threads=1)
        self.caller, self.stopper, self.over = one_word("arise.txt", "▁A RI SE @ARISE\n▁A ▁RI SE @A_RISE\n"), one_word("stop.txt", "▁ST O P @STOP\n"), None

    def better(self):
        """Load the better ears, when they are there. The small ones work meanwhile, and always for the words so far."""
        import sherpa_onnx as so
        from . import fetch
        d = self.folder / fetch.BETTER
        if self.big or not d.exists():
            return bool(self.big)
        try:
            began, file = time.time(), self.folder / "names.txt"
            file.write_text("Igris\n", encoding="utf-8")
            big = so.OfflineRecognizer.from_transducer(encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"), joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"),
                                                       num_threads=min(4, max(2, (os.cpu_count() or 4) // 2)), model_type="nemo_transducer", decoding_method="modified_beam_search",
                                                       hotwords_file=str(file), hotwords_score=BOOST, modeling_unit="bpe", bpe_vocab=str(d / "bpe.vocab"))
            s = big.create_stream()
            s.accept_waveform(HEAR, np.zeros(HEAR, np.float32))
            big.decode_stream(s)  # the first time is slow
            self.big = big
            log.info("better ears are ready after %.1f s", time.time() - began)
        except Exception:
            log.exception("better ears")
        return bool(self.big)

    def sentence(self, x):
        """A whole sentence, as well as he can: (words, how sure he is from 0 to 1, or None when only the small ears heard it)."""
        if not self.big:
            return self.words(x), None
        began = time.time()
        s = self.big.create_stream(self.names) if self.names else self.big.create_stream()
        s.accept_waveform(HEAR, np.concatenate([PAD, x, PAD]))
        self.big.decode_stream(s)
        self.took.append(time.time() - began)
        if len(self.took) == self.took.maxlen and min(self.took) > SLOW:
            log.warning("the better ears are too slow here (%.1f s), so the small ones go on", min(self.took))
            self.big = None
        return " ".join(s.result.text.split()), words.sure(s.result.ys_log_probs)

    def called(self, x):
        """Is the word Arise in this short sound? It finds more than words() in a noisy room, but it also takes 'a price' for it."""
        s, hit = self.caller.create_stream(), False
        s.accept_waveform(HEAR, np.concatenate([PAD, x, PAD, PAD]))
        while self.caller.is_ready(s) and not hit:
            self.caller.decode_stream(s)
            hit = bool(self.caller.get_result(s))
        return hit

    def stops(self, x):
        """Goes on piece by piece while he speaks: was it 'stop'?"""
        self.over = self.over or self.stopper.create_stream()
        self.over.accept_waveform(HEAR, x)
        hit = False
        while self.stopper.is_ready(self.over):
            self.stopper.decode_stream(self.over)
            hit = hit or bool(self.stopper.get_result(self.over))
        return hit

    def words(self, x):
        s = self.model.create_stream()
        s.accept_waveform(HEAR, np.concatenate([PAD, x, PAD]))
        self.model.decode_stream(s)
        return s.result.text.strip()

    def speech(self, x):
        """Is somebody speaking now?"""
        self.vad.accept_waveform(x)
        while not self.vad.empty():
            self.vad.pop()
        return self.vad.is_speech_detected()

    def reset(self):
        self.vad.reset()
        self.over = None


class Echo:
    """Takes his own voice out of the microphone, because he knows what he is saying. While he speaks it learns the way from the
    speaker to the microphone: a Kalman filter for each piece of that way (Enzner and Vary, 2006), so it learns fast and is not confused when somebody else speaks."""
    PARTS, KEEP, TRUST = 16, .999 ** 2, .5  # 16 pieces of 32 ms: the sound may come half a second later

    def __init__(self):
        n = WINDOW + 1
        self.way, self.past, self.old = np.zeros((self.PARTS, n), complex), np.zeros((self.PARTS, n), complex), np.zeros(WINDOW)
        self.unsure, self.rest = np.full((self.PARTS, n), .02), np.zeros(n)  # how wrong the way may still be; how loud everything else is
        self.came, self.stays = 0.0, 0.0

    def again(self):
        """He begins to speak: the sound may take a little longer or shorter than the last time."""
        self.unsure = np.maximum(self.unsure, .02)

    def take(self, mic, own):
        n = WINDOW
        self.past = np.roll(self.past, 1, 0)
        self.past[0] = np.fft.rfft(np.concatenate([self.old, own]))
        self.old = own
        left = mic - np.fft.irfft((self.way * self.past).sum(0))[n:]
        self.came, self.stays = .95 * self.came + float((mic ** 2).sum()), .95 * self.stays + float((left ** 2).sum())
        if self.stays > 50 * self.came + 1e-2:  # it learned something wrong
            self.__init__()
            return mic
        e, loud = np.fft.rfft(np.concatenate([np.zeros(n), left])), np.abs(self.past) ** 2
        self.rest = .8 * self.rest + .2 * np.abs(e) ** 2 if self.rest.any() else np.abs(e) ** 2
        step = self.unsure / (.5 * (self.unsure * loud).sum(0) + self.TRUST * self.rest + 1e-10)
        self.unsure = self.KEEP * (1 - .5 * step * loud) * self.unsure + (1 - self.KEEP) * np.abs(self.way) ** 2
        d = np.fft.irfft(step * self.past.conj() * e, axis=1)
        d[:, n:] = 0
        self.way += np.fft.rfft(d, axis=1)
        return left if self.stays < self.came else mic


class Ears:
    """tell(kind, data) gets: woke (the words after Arise), hearing (words so far), heard (a whole sentence), stop, mic (ok, or what is wrong)."""
    def __init__(self, hearing, tell, mic=None, meter=None):
        self.hearing, self.tell, self.mic, self.meter_ = hearing, tell, mic or sound.Mic, meter or sound.Meter
        self.mode, self.closing, self.state = "rest", False, ""
        self.quiet_until, self.stopped, self.own = 0.0, 0.0, ""        # he speaks, or spoke a moment ago; what he says
        self.came, self.talking, self.echo, self.played, self.before, self.sounds = 0.0, False, Echo(), np.zeros(0), np.zeros(LOW), threading.Lock()
        self._clear()
        self.old, self.meter, self.loud_at, self.looked = collections.deque(maxlen=int(BEFORE * HEAR / WINDOW)), None, 0.0, 0.0
        self.floor, self.back, self.tried, self.gain, self.peak, self.since = .004, collections.deque(maxlen=int(1.5 * HEAR / WINDOW)), 0, 1.0, 0, time.time()

    def _clear(self):
        self.now, self.on, self.ended, self.shown, self.text, self.named, self.sure = [], False, 0, 0, "", False, None

    def speaking(self, on, words_=""):
        """Called when he begins and ends to speak."""
        self.own = words_ or self.own
        if on and not self.talking:
            with self.sounds:
                self.played = np.zeros(int(min(WINDOW, max(0.0, time.time() - self.came) * HEAR)))  # where the microphone is now, so that his voice comes back after the same time as before
                self.echo.again()
        self.talking = on
        if not on:
            self.quiet_until = time.time() + .5  # the last sound is still in the room

    def playing(self, block):
        """Each block that goes to the speaker, left and right, 24000 numbers a second."""
        x = np.concatenate([self.before, np.frombuffer(block, "<i2").reshape(-1, 2).mean(axis=1) / 32768])
        self.before = x[-LOW:]
        y = np.convolve(x, SOFT, "valid")[1:]
        with self.sounds:
            self.played = np.concatenate([self.played, np.interp(np.arange(0, len(y), 1.5), np.arange(len(y)), y)])[-HEAR * 3:]

    # ---- the microphone
    def run(self):
        wait = 1.0
        while not self.closing:
            if self.mode == "off":
                time.sleep(.2)
                continue
            dev = None
            try:
                dev = self.mic()
                wait = 1.0
                self.since, self.peak = time.time(), 0
                while not self.closing and self.mode != "off":
                    self.take(dev.read())
            except sound.NoSound as e:
                if "another" not in str(e):
                    self._mic(sound.blocked() or str(e))
                    for _ in range(int(wait * 10)):
                        if not self.closing:
                            time.sleep(.1)
                    wait = min(wait * 1.5, 15)
            except Exception:
                log.exception("ears")
                time.sleep(2)
            finally:
                if dev:
                    dev.close()
                self._clear()

    def _mic(self, state):
        if state != self.state:
            self.state = state
            log.info("microphone: %s", state)
            self.tell("mic", state)

    def _level(self, raw):
        """Is there any sound at all? A microphone that is switched off gives only zeros."""
        self.peak = max(self.peak, int(np.abs(raw.astype(np.int32)).max()) if len(raw) else 0)
        if self.peak > 2:
            self._mic("ok")
        if time.time() - self.since > 8:
            if self.peak <= 2:
                self._mic(sound.blocked() or "the microphone gives only silence. Look if it is switched off")
            self.since, self.peak = time.time(), 0

    def _louder(self, x):
        """Help a quiet microphone. The room's own noise tells how far this may go."""
        r = float(np.sqrt((x ** 2).mean()))
        self.floor = min(self.floor * 1.004 + 1e-7, r) if r > 1e-6 else self.floor
        self.gain += .02 * (min(20.0, max(1.0, .004 / max(self.floor, 2e-4))) - self.gain)
        return np.clip(x * self.gain, -1, 1)

    def _laptop_plays(self):
        """Does the laptop play a video, music or a call? Then he needs his name first."""
        now = time.time()
        if now - self.looked > .25:
            self.looked = now
            try:
                self.meter = self.meter or self.meter_()
                if self.meter.level() > .004:
                    self.loud_at = now
            except OSError:
                pass
        return now - self.loud_at < 1.5

    # ---- what the sound means
    def take(self, raw):
        """One piece of 32 ms."""
        self.came = time.time()
        self._level(raw)
        x = raw.astype(np.float32) / 32768
        louder = self._louder(x)
        if self.talking or time.time() < self.quiet_until:
            self.old.clear()
            if self.on or self.now:
                self._clear()
            return self._only_stop(raw.astype(float) / 32768)
        if self.back:  # he has just ended. What was said since a moment before that is kept, without his own voice
            self.old.extend(list(self.back)[-int(KEEP * HEAR / WINDOW):])
            self.back.clear()
            self.hearing.reset()
        plays = self.mode == "awake" and self._laptop_plays()
        speech = self.hearing.speech(louder)  # only to find the voice. A loud voice in a quiet room would lose its tops this way, so the words are read from the sound as it came
        if not self.on:
            self.old.append(x)
            if speech:
                self.on, self.now, self.ended, self.shown = True, list(self.old), 0, len(self.old)
                self.tell("speech", True)
            return
        self.now.append(x)
        n = len(self.now)
        if n * WINDOW > LONGEST * HEAR:
            self.text, self.sure = self._read()
            return self._end(self.text, plays)
        if speech:
            self.ended = 0
            if self.mode == "awake" and (n - self.shown) * WINDOW > .5 * HEAR:
                self.shown = n
                so_far = self.hearing.words(self._all())
                if so_far:
                    self.named = self.named or words.heard(so_far)[0]
                    self.tell("hearing", {"text": so_far, "sound": plays})
            return
        if not self.ended:  # the first moment of silence: read it now, and wait a little for more words
            self.ended = n
            self.text, self.sure = self._read()
            if self.mode != "awake" or simple.command(words.heard(self.text)[1]):
                return self._end(self.text, plays)
        elif (n - self.ended) * WINDOW > (THINKS if words.unfinished(self.text) else PAUSE) * HEAR:
            self._end(self.text, plays)

    def _all(self):
        """The whole sentence, as loud as his ears like it."""
        x = np.concatenate(self.now)
        return x * min(20.0, .5 / max(float(np.abs(x).max()), 1e-3))

    def _read(self):
        """(the words of the whole sentence, how sure)"""
        x = self._all()
        if self.mode != "awake":
            return self.hearing.words(x), None
        text, sure = self.hearing.sentence(x)
        if sure is None or words.heard(text)[1]:
            return text, sure
        # No order in it. A rest of his own voice before a short word can make the better ears lose that word: 'Igris.' and not 'Igris, rest.'
        small = self.hearing.words(x)
        if not words.heard(small)[1]:
            return text, sure
        again, how = self.hearing.sentence(x[int(KEEP * HEAR):])
        if words.heard(again)[1]:
            return again, how
        return small, None if simple.command(words.heard(small)[1]) else words.DOUBTFUL

    def _end(self, text, plays):
        took, named, sure, x = len(self.now) * WINDOW / HEAR, self.named, self.sure, self._all()
        self._clear()
        self.old.clear()
        self.hearing.reset()
        self.tell("speech", False)
        if self.mode == "awake":
            self.tell("heard", {"text": text, "named": named, "sound": plays, "seconds": round(took, 1), "sure": sure})
        else:
            rest = self._woken(text, x)
            if rest is None and len(x) < 4 * HEAR:  # a short word is easy to miss, so it is read once more with its tops cut, which brings out the soft "A"
                x = np.clip(x * 4, -1, 1)
                rest = self._woken(self.hearing.words(x), x)
            if rest is not None:
                self.tell("woke", rest)

    def _woken(self, text, x):
        """The words after Arise, or None when it was not said."""
        rest = words.wakes(text)
        return "" if rest is None and words.nearly(text) and self.hearing.called(x) else rest

    def _only_stop(self, x):
        """While he speaks: listen for 'stop' over his own voice, but not when he says the word himself."""
        with self.sounds:
            own, self.played = (self.played[:WINDOW], self.played[WINDOW:]) if len(self.played) >= WINDOW else (np.zeros(WINDOW), self.played)
        x = self.echo.take(x, own).astype(np.float32) if len(x) == WINDOW else x.astype(np.float32)
        self.back.append(x)
        self.tried += 1
        if self.mode == "off" or words.STOP.search(self.own) or time.time() - self.stopped < 2:
            return
        hit = self.hearing.stops(x)
        if not hit and not self.tried % 11 and len(self.back) > 20:
            y = np.concatenate(self.back)
            hit = np.abs(y).max() > .01 and words.STOP.search(self.hearing.words(y))
        if hit:
            self.back.clear()
            self.stopped = time.time()
            self.tell("stop", None)


def start(ears):
    threading.Thread(target=ears.run, daemon=True).start()
