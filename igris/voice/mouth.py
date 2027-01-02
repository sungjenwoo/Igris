"""Igris's three voices, best first. Each one turns a piece of text into sound without the effect, which comes after (effect.py).

1. His real voice, from ElevenLabs. It needs the Monarch's own key, and the free plan ends after 10,000 letters a month.
2. The backup, Algenib from Google, with the free Gemini key that his brain uses too.
3. The laptop's own voice. It needs no internet.
"""
import base64
import hashlib
import http.client
import io
import json
import logging
import os
import re
import threading
import time
import wave

import numpy as np

from .. import keybox, paths
from ..brain import Lines, _wait
from . import effect

log = logging.getLogger("igris")
RATE = 24000
VOICE = "LmiiHnbomAOg7zs855l6"  # "Igris" in the Monarch's own ElevenLabs account. It opens only with their key
TONE = "[whispers, dangerous, low] "
STYLE = "A deep, dark, raspy whisper. An undead shadow knight kneeling before his king: dangerous, patient, quietly devoted, slow, never shouting."
KEEP = 200_000_000  # bytes of spoken lines that stay on the disk


class Silent(Exception):
    """This voice cannot speak now. wait: seconds until it is worth another try."""
    def __init__(self, why, wait=30.0):
        super().__init__(why)
        self.wait = wait


def from_wav(data, rate=RATE):
    """Sound from a company as numbers between -1 and 1, whether it has a head or not."""
    if data[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(data)) as w:
                rate, many, wide = w.getframerate(), w.getnchannels(), w.getsampwidth()
                data = w.readframes(w.getnframes())
        except (wave.Error, EOFError) as e:
            raise Silent(f"it sent a sound I could not read ({e})")
        if wide != 2:
            raise Silent("it sent a sound I could not read")
    else:
        many = 1
    x = np.frombuffer(data[:len(data) // (2 * many) * 2 * many], "<i2").reshape(-1, many).mean(axis=1) / 32768
    return effect.rate_to(x, rate, RATE)


def trim(x, before=.03, after=.12):
    """Without the silence at both ends."""
    loud = np.flatnonzero(np.abs(x) > max(.004, np.abs(x).max() * .02)) if len(x) else []
    return x[max(0, loud[0] - int(before * RATE)):loud[-1] + int(after * RATE)] if len(loud) else x[:0]


class Voice:
    """What the three have in common: the stored lines, and resting after a problem."""
    id = name = ""
    speed = 1.0
    stored = True

    def __init__(self, lines):
        self.lines, self.why, self.until = lines, "", 0.0

    def _file(self, text):
        return paths.sub("voice") / "lines" / (hashlib.sha1(f"{self.id}|{self.kind()}|{text}".encode()).hexdigest() + ".wav")

    def kind(self):
        """Changes when the same words would sound different."""
        return ""

    def kept(self, text):
        return self.stored and self._file(text).exists()

    def ready(self, letters=0):
        return self.until <= time.time()

    def rest(self, e):
        self.why, self.until = str(e), time.time() + e.wait
        log.info("voice %s: %s (again in %.0f s)", self.id, e, e.wait)

    def wake(self):
        self.why, self.until = "", 0.0

    def say(self, text):
        """The sound of these words, from the disk when he has said them before."""
        f = self._file(text)
        if self.stored:
            try:
                x = from_wav(f.read_bytes())
                os.utime(f)
                return x
            except (OSError, Silent):
                pass
        x = trim(self._say(text))
        if len(x) < RATE // 20:
            raise Silent("it sent no sound", 20)
        self.why = ""
        if self.stored:
            try:
                f.parent.mkdir(exist_ok=True)
                tmp = f.with_suffix(f".{threading.get_ident()}.tmp")
                with wave.open(str(tmp), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
                    w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
                os.replace(tmp, f)
            except OSError as e:
                log.info("the spoken line was not stored: %s", e)
        return x

    def _post(self, url, head, body, timeout=20):
        try:
            return self.lines.ask(url, {"Content-Type": "application/json", "User-Agent": "Igris/3", **head}, json.dumps(body).encode() if body is not None else None, timeout)
        except TimeoutError:
            raise Silent("it took too long", 20)
        except (OSError, http.client.HTTPException, ValueError):
            raise Silent("I could not reach it over the internet", 20)


class Eleven(Voice):
    id, name, speed = "elevenlabs", "His real voice, from ElevenLabs", 1.15
    models = ["eleven_v4", "eleven_v3"]

    def __init__(self, lines):
        super().__init__(lines)
        self.used = self.limit = self.opens = 0  # letters this month, as ElevenLabs counts them
        self.looked, self.model = 0.0, 0

    def url(self):
        return os.environ.get("IGRIS_ELEVENLABS_URL", "https://api.elevenlabs.io/v1")

    def kind(self):
        return VOICE + TONE

    def ready(self, letters=0):
        return super().ready() and bool(keybox.load(self.id)) and (not self.limit or self.limit - self.used >= letters or time.time() > self.opens > 0)

    def left(self):
        return max(0, self.limit - self.used) if self.limit else None

    def count(self):
        """Ask how many letters are left. A key without this right still speaks."""
        self.looked = time.time()
        try:
            code, _, data = self._post(self.url() + "/user/subscription", {"xi-api-key": keybox.load(self.id)}, None, 10)
            a = json.loads(data) if code == 200 else {}
            self.used, self.limit, self.opens = int(a.get("character_count") or 0), int(a.get("character_limit") or 0), int(a.get("next_character_count_reset_unix") or 0)
        except (Silent, ValueError, TypeError, AttributeError):
            pass

    def _say(self, text):
        if time.time() - self.looked > 3600:
            threading.Thread(target=self.count, daemon=True).start()
        while True:
            code, head, data = self._post(f"{self.url()}/text-to-speech/{VOICE}?output_format=pcm_24000", {"xi-api-key": keybox.load(self.id)},
                                          {"text": TONE + text, "model_id": self.models[self.model]}, 25)
            if code == 200:
                self.used += len(TONE + text)
                return from_wav(data)
            try:
                d = json.loads(data).get("detail")
                d = d if isinstance(d, dict) else {"message": str(d)}
            except (ValueError, AttributeError):
                d = {}
            what = f"{d.get('code') or ''} {d.get('status') or ''} {d.get('message') or ''}".lower()
            if "model" in what and code in (400, 403, 404, 422) and self.model + 1 < len(self.models):
                self.model += 1
                continue
            raise self._problem(code, what)

    def _problem(self, code, what):
        log.info("elevenlabs said %s: %s", code, what[:200])
        if "quota" in what or "credits" in what or code == 402:
            self.used = self.limit = max(self.limit, 1)
            threading.Thread(target=self.count, daemon=True).start()
            return Silent("the letters of this month are used up", 3 * 3600)
        if "unusual" in what:
            return Silent("ElevenLabs stopped the free plan on this internet connection. A VPN is often the reason", 3600)
        if code == 429:
            return Silent("it is busy", 8)
        if "permission" in what:
            return Silent("the key may not make speech. Make a new key and allow Text to Speech", 3600)
        if code == 401:
            return Silent("the key is not accepted", 3600)
        if code == 404 or "voice" in what:
            return Silent("this key belongs to an account that does not have the voice Igris", 3600)
        return Silent(f"it had a problem ({code})", 60)


class Google(Voice):
    id, name, speed = "google", "The backup voice, from Google", 1.35
    models = ["gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"]

    def __init__(self, lines):
        super().__init__(lines)
        self.way, self.tired = 0, {}

    def url(self):
        return os.environ.get("IGRIS_GOOGLE_VOICE_URL", "https://generativelanguage.googleapis.com/v1beta")

    def kind(self):
        return "Algenib" + STYLE

    def ready(self, letters=0):
        return super().ready() and bool(keybox.load("gemini"))

    @staticmethod
    def ways(model, text):
        """The same question in the three forms that Google knows. The newest comes first."""
        part = {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": STYLE}]}
        new = {"model": model, "input": [{"type": "user_input", "content": [part]}], "response_format": {"type": "audio"},
               "generation_config": {"speech_config": [{"voice": "Algenib"}]}}
        old = {"contents": [{"parts": [{"text": text, "speechMetadata": {"style": STYLE}}]}], "generationConfig": {
            "responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Algenib"}}}}}
        return [("/interactions", {**new, "store": False}), ("/interactions", new), (f"/models/{model}:generateContent", old)]

    def _say(self, text):
        free = [m for m in self.models if self.tired.get(m, 0) <= time.time()]
        last = Silent("the free limit is used up for now", max(5.0, min(self.tired.values(), default=0) - time.time()))
        for model in free:
            for i in range(self.way, 3):
                path, body = self.ways(model, text)[i]
                code, head, data = self._post(self.url() + path, {"x-goog-api-key": keybox.load("gemini")}, body, 25)
                said = data[:3000].decode("utf-8", "replace") if code != 200 else ""
                if code == 200:
                    sound = self._sound(data)
                    if sound is None:
                        last = Silent("it sent no sound", 20)
                        break
                    self.way = i
                    return sound
                log.info("google voice %s, way %s: %s %s", model, i, code, " ".join(said.split())[:200])
                if code in (401, 403) or "api key" in said.lower():
                    raise Silent("the Gemini key is not accepted", 600)
                if code == 429:
                    gone = re.search(r'quotaValue"?\s*:\s*"?0\b|limit: 0\b', said)
                    self.tired[model] = time.time() + (86400 if gone else _wait(said, head))
                    last = Silent("the free limit is used up for now", 5 if len(free) > 1 else self.tired[model] - time.time())
                    break
                if code not in (400, 404, 422):
                    last = Silent(f"it had a problem ({code})", 20)
                    break
                last = Silent("it did not understand the question", 300)
        raise last

    @staticmethod
    def _sound(data):
        """The sound inside the answer, wherever it stands."""
        def look(a):
            if isinstance(a, dict):
                kind = str(a.get("mime_type") or a.get("mimeType") or a.get("type") or "")
                if isinstance(a.get("data"), str) and kind.startswith("audio"):
                    yield kind, a["data"]
                for v in a.values():
                    yield from look(v)
            elif isinstance(a, list):
                for v in a:
                    yield from look(v)
        try:
            got = [(k, base64.b64decode(d)) for k, d in look(json.loads(data))]
        except ValueError:
            return None
        if not got:
            return None
        m = re.search(r"rate=(\d+)", got[0][0])
        return np.concatenate([from_wav(d, int(m[1]) if m else RATE) for _, d in got])


class Laptop(Voice):
    """Piper's voice alan, made deeper and breathier, so that it comes near to his real voice."""
    id, name, stored = "laptop", "The laptop's own voice", False
    AIR, POINTS, TONES = .9, [113, 226, 453, 800, 1265, 2000, 3162, 4899, 7348], [2.6, -3.2, -4.7, -3.5, -2.2, 4.9, 6.6, -1.7, .6]

    def __init__(self, lines, folder):
        super().__init__(lines)
        self.folder, self.tts, self.lock = folder, None, threading.Lock()

    def ready(self, letters=0):
        return super().ready() and (self.folder / "tokens.txt").exists()

    def load(self):
        try:
            with self.lock:
                self.tts or self._load()
        except (RuntimeError, ImportError, OSError, ValueError) as e:
            self.rest(Silent(f"it did not start ({e})", 600))

    def _load(self):
        import sherpa_onnx as so
        d = str(self.folder)
        self.tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(
            model=f"{d}/en_GB-alan-medium.onnx", tokens=f"{d}/tokens.txt", data_dir=f"{d}/espeak-ng-data"), num_threads=2)))

    def _say(self, text):
        with self.lock:
            try:
                if not self.tts:
                    self._load()
                text, parts, rate = re.sub(r"\.\.+", ",", text), [], 22050
                for m in re.finditer(r"[^.,?;:]+(?:[.,:](?=\d)[^.,?;:]+)*[.,?;:]*", text):
                    s = m.group().strip()
                    if not re.search(r"\w", s):
                        continue
                    a = self.tts.generate(s, speed=.88)
                    rate, x = a.sample_rate, np.asarray(a.samples, float)
                    k = np.flatnonzero(abs(x) > .003)
                    if len(k):
                        parts += [x[max(0, k[0] - 600):k[-1] + 2500], np.zeros(int(rate * (.16 if s[-1] in ",;:" else .42)))]
            except (RuntimeError, ImportError, OSError, ValueError) as e:
                raise Silent(f"it did not start ({e})", 600)
        if not parts:
            return np.zeros(0)
        x = effect.deeper(np.concatenate(parts[:-1]), rate, -1.2)
        b = effect.shape(effect.breath(x, rate, 3, 7), rate, effect.above(350))
        y = effect.shape(x + self.AIR * b * (effect.rms(x) / effect.rms(b)), rate, effect.tones(self.POINTS, self.TONES))
        return effect.rate_to(y / (np.abs(y).max() + 1e-9) * .6, rate, RATE)


class Mouth:
    def __init__(self, folder):
        self.lines = Lines()
        self.voices = [Eleven(self.lines), Google(self.lines), Laptop(self.lines, folder)]
        self.last = ""

    def warm(self):
        """Get ready while the Monarch is still speaking."""
        v = next((v for v in self.voices if v.ready(150)), None)
        if v and v.id == "laptop":
            v.load()
        elif v:
            try:
                self.lines.warm(v.url())
            except (OSError, http.client.HTTPException, ValueError):
                pass

    def speak(self, parts, go_on=lambda: True):
        """Yields the sound of each piece with the effect on it: (left and right, the voice that spoke, its speed). One answer has one voice, as far as possible."""
        size = sum(len(p) + len(TONE) for p in parts)
        row = [v for v in self.voices if all(v.kept(p) for p in parts) or v.ready(size)]
        why = ""
        for p in parts:
            while row and go_on():
                v = row[0]
                try:
                    began, x = time.time(), v.say(p)
                    self.last = v.id
                    log.info("voice %s: %.1f s of sound after %.1f s", v.id, len(x) / RATE, time.time() - began)
                    yield x, v
                    break
                except Silent as e:
                    v.rest(e)
                    why = str(e)
                    row.pop(0)
                except Exception as e:  # a voice that falls must not take the others with it
                    log.exception("voice %s", v.id)
                    v.rest(Silent(f"something went wrong ({type(e).__name__})", 60))
                    row.pop(0)
            if not go_on():
                return
            if not row:
                raise Silent(why or "no voice is ready")

    def tidy(self):
        """Throw the oldest lines away when they take too much room."""
        rows = sorted(((f.stat().st_mtime, f.stat().st_size, f) for f in (paths.sub("voice") / "lines").glob("*.wav")), reverse=True)
        size = 0
        for _, n, f in rows:
            size += n
            if size > KEEP:
                f.unlink(missing_ok=True)

    def forget(self):
        for f in (paths.sub("voice") / "lines").glob("*.wav"):
            f.unlink(missing_ok=True)

    def status(self):
        e = self.voices[0]
        return [{"id": v.id, "name": v.name, "ready": v.ready(), "problem": v.why if v.until > time.time() else "",
                 **({"used": e.used, "limit": e.limit} if v is e else {})} for v in self.voices]
