"""Tries the real voice on a real Windows computer: fetches it, listens to Windows' own voices, and, when there is a sound cable, talks to the running Igris.
usage: python tests/voice.py parts | echo | talk [folder for the sound he made]"""
import base64
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from igris import paths  # noqa: E402
from igris.voice import fetch  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
SAY = ["Arise!", "Arise, Igris.", "Igris, what time is it?", "Show me your orders.", "Remind me at ten thirty to lock the main gate.", "Stop!", "Clear our talk.", "No.", "Rest.", "Igris, clear our talk.", "Igris, no.", "Igris, rest."]


def human(folder):
    """Lines spoken by the voices that Windows brings, as 16-bit sound, 16000 numbers a second."""
    import numpy as np
    script = ["Add-Type -AssemblyName System.Speech", "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer", "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')",
              "$n = 0; foreach ($v in $s.GetInstalledVoices()) { $s.SelectVoice($v.VoiceInfo.Name)"]
    for i, t in enumerate(SAY):
        script.append(f"$s.SetOutputToWaveFile('{folder}\\' + $n + '-{i}.wav', $f); $s.Speak('{t}')")
    subprocess.run(["powershell", "-NoProfile", "-Command", "; ".join(script) + "; $n++ }; $s.Dispose()"], check=True, timeout=120)
    out = {}
    for p in sorted(folder.glob("*.wav")):
        n, i = p.stem.split("-")
        with wave.open(str(p)) as w:
            out[int(n), SAY[int(i)]] = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    return out


def in_the_right_python():
    """His parts may need another Python than this one: then the rest runs there."""
    if fetch.python() != sys.executable:
        sys.stdout.flush()
        os._exit(subprocess.run([fetch.python(), *sys.argv]).returncode)


def parts():
    began = time.time()
    fetch.get(lambda share: None)
    print(f"ok: everything is fetched in {time.time() - began:.0f} s, missing now: {fetch.missing()}")
    in_the_right_python()
    began = time.time()
    fetch.get()
    assert time.time() - began < 1
    sys.path.insert(0, str(fetch.packages()))
    import numpy as np

    from igris.voice import ears, effect, mouth, words
    began = time.time()
    h = ears.Hearing(fetch.folder())
    print(f"ok: his ears are ready after {time.time() - began:.1f} s")
    began = time.time()
    assert h.better(), "the better ears did not start"
    h.names = "/".join(words.listen_for())
    print(f"ok: his better ears are ready after {time.time() - began:.1f} s")
    folder = paths.sub("human")
    lines, right, total = human(folder), 0, 0
    for (n, text), x in lines.items():
        got = []
        e = ears.Ears(h, lambda k, d: got.append((k, d)))
        e.mode = "rest" if "Arise" in text else "awake"
        x, began = np.concatenate([np.zeros(16000, "<i2"), x, np.zeros(16000, "<i2")]), time.time()
        for i in range(0, len(x) - 511, 512):
            e.take(x[i:i + 512])
        got = [(k, d if k == "woke" else words.mend(words.heard(d["text"], d["named"] and d["sure"] is None)[1])) for k, d in got if k in ("woke", "heard")]
        good = bool(got) and (got[0][0] == "woke" if "Arise" in text else words.simple.plain(got[0][1]) == words.simple.plain(words.heard(text)[1]))
        right, total = right + good, total + 1
        print("ok " if good else "-- ", n, text, "->", got, f"({time.time() - began:.2f} s for {len(x) / 16000:.1f} s, the last sentence {h.took[-1] if h.took else 0:.2f} s)")
    assert right >= total * .8, f"only {right} of {total}"
    m = mouth.Mouth(fetch.folder() / fetch.LAST)
    os.environ.update(ELEVENLABS_API_KEY="sk_wrong", GEMINI_API_KEY="wrong")  # both companies must answer that the key is wrong, and not that they do not know the address
    for v, want in ((m.voices[0], "the key is not accepted"), (m.voices[1], "the Gemini key is not accepted")):
        try:
            v.say("I am here.")
            raise SystemExit(f"{v.id} took a wrong key")
        except mouth.Silent as e:
            print("ok " if str(e) == want else "not ok", v.id, "with a wrong key:", e)
            assert str(e) == want
    del os.environ["ELEVENLABS_API_KEY"], os.environ["GEMINI_API_KEY"]
    for text in ("I am awake, Monarch. Good evening.", "My Monarch, you called, and I have risen. It is 22:00, and your home is quiet."):
        began = time.time()
        sound = [(effect.wear(x, mouth.RATE, v.speed), v.id) for x, v in m.speak(words.pieces(words.spoken(text)))]
        y = np.concatenate([a for a, _ in sound])
        print(f"ok: {sound[0][1]} made {len(y) / mouth.RATE:.1f} s in {time.time() - began:.1f} s:", h.words(effect.rate_to(y.mean(axis=1) / 32768, mouth.RATE, 16000).astype(np.float32)))


def play(x):
    """A person speaks: the sound goes into the cable, like his own voice."""
    import numpy as np

    from igris.voice import effect, sound
    y = effect.rate_to(x / 32768, 16000, sound.RATE)
    y = np.repeat((y * 26000).astype("<i2")[:, None], 2, axis=1)
    out = sound.Out()
    for i in range(0, len(y), sound.BLOCK):
        out.write(np.concatenate([y[i:i + sound.BLOCK], np.zeros((max(0, sound.BLOCK - len(y) + i), 2), "<i2")]).tobytes())
    time.sleep(.3)
    out.close()


def show(name, x):
    """A line that was not understood, written into the log, so that it can be listened to. These voices are made by Windows, and nobody's room is in it."""
    import numpy as np
    y = np.asarray(x, float) / 32768
    small = ((np.sign(y) * np.log1p(255 * np.abs(y)) / np.log(256) + 1) * 127.5).astype(np.uint8).tobytes()
    text = base64.b64encode(zlib.compress(small, 9)).decode()
    print(f"SOUND {name}", *(text[i:i + 3000] for i in range(0, len(text), 3000)), "END", sep="\n", flush=True)


def echo():
    """He speaks into the cable and hears himself as loud as the person. How well does he take his own voice out, and does he hear 'stop'?"""
    in_the_right_python()
    sys.path.insert(0, str(fetch.packages()))
    import numpy as np

    from igris.voice import ears, effect, mouth, sound, words
    h, m, news, rows = ears.Hearing(fetch.folder()), mouth.Mouth(fetch.folder() / fetch.LAST), [], []
    assert h.better()
    parts_ = [effect.wear(x, mouth.RATE, v.speed) for x, v in m.speak(["My Monarch, you called, and I have risen.", "The house is quiet, every door is closed, and nobody walks in your yard tonight.", "I keep my watch until the morning comes."])]
    e = ears.Ears(h, lambda k, d: (news.append((time.time(), k, d)), print(f"   {time.time() - began:.2f} s: {k} {d}"))[0])
    e.mode, began, real = "awake", time.time(), e.echo.take

    def watched(mic, own):
        left = real(mic, own)
        rows.append((time.time(), mic.copy(), own.copy(), left.copy()))
        return left
    e.echo.take = watched
    ears.start(e)
    sp = sound.Speaker(sound.Out, e.speaking, e.playing)
    time.sleep(1.5)
    lines, good = human(paths.sub("human")), 0
    for n in (0, 1):
        rows.clear(); news.clear(); e.stopped = 0
        for y in parts_:
            sp.add(y, int(effect.LEAD * mouth.RATE), int(effect.TAIL * mouth.RATE))
        time.sleep(5)
        said = time.time()
        for again in (True, False):  # like a person, who says it once more
            play(lines[n, "Stop!"])
            time.sleep(1.5)
            hit = [t for t, k, d in news if k == "stop"]
            if hit:
                break
            print("   the first stop was not heard" if again else "   the second one neither")
        sp.stop()
        time.sleep(1.5)
        mic, own, left = (np.concatenate([r[i] for r in rows]) for i in (1, 2, 3))
        k = min(len(mic), 16000 * 5)
        c = np.fft.irfft(np.fft.rfft(mic[:k], 2 * k) * np.conj(np.fft.rfft(own[:k], 2 * k)))
        late = int(np.argmax(np.abs(c)))
        late -= 2 * k if late > k else 0
        loud = lambda x: [round(float(np.sqrt((x[i:i + 16000] ** 2).mean())), 4) for i in range(0, k, 16000)]
        print(f"his sound comes back after {late / 16} ms. Microphone {loud(mic)}, his own {loud(own)}, left {loud(left)}, pieces {len(rows)}")
        print("ok: stop was heard" if hit else "not ok: stop was not heard", [round(t - said, 2) for t in hit])
        good += bool(hit)
    raw, take, missed = [], e.take, 0
    e.take = lambda x: (raw.append(x.copy()), take(x))
    for n in (0, 1):  # short lines right after he has spoken
        for text in ("Igris, no.", "Igris, rest.", "Igris, clear our talk."):
            sp.add(parts_[0], int(effect.LEAD * mouth.RATE), int(effect.TAIL * mouth.RATE))
            time.sleep(len(parts_[0]) / mouth.RATE - effect.TAIL + 1.5)
            news.clear(); raw.clear()
            play(lines[n, text])
            time.sleep(.9)
            got = [(words.heard(d["text"])[0] or d["named"], d["text"]) for _, k, d in news if k == "heard"]
            if not any(named for named, _ in got):
                missed += 1
                show(f"{n} {text}", np.concatenate(raw))
    print(f"{'ok' if not missed else 'not ok'}: {6 - missed} of 6 short lines with his name")
    assert good == 2 and not missed


def talk():
    """Speaks into the sound cable and looks what the running Igris does. His own voice comes back through the same cable, much louder than in a room."""
    in_the_right_python()
    sys.path.insert(0, str(fetch.packages()))
    import numpy as np

    from igris.voice import sound
    run = json.loads((paths.home() / "run.json").read_text())

    def call(path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{run['port']}/api/{path}", json.dumps(body).encode() if body is not None else None, {"X-Igris": run["token"], "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    def until(what, test, seconds=25):
        began = time.time()
        while time.time() - began < seconds:
            s = call("state")
            if test(s):
                return print(f"ok: {what} ({time.time() - began:.1f} s)")
            time.sleep(.1)
        with lock:
            show(what, np.concatenate(heard[-1000:]))
        raise SystemExit(f"not ok: {what}. Talk: {s['talk'][-4:]} Voice: {s['speech']}")
    heard, lock, stop = [], threading.Lock(), threading.Event()

    def record():
        mic = sound.Mic()
        while not stop.is_set():
            x = mic.read()
            with lock:
                heard.append(x.copy())
        mic.close()
    threading.Thread(target=record, daemon=True).start()
    last = lambda words: lambda s: s["talk"] and words in s["talk"][-1]["text"]
    lines = human(paths.sub("human"))

    def say(text, n=0):
        play(lines[n, text])

    def quiet():
        """Until he has said what he had to say."""
        end = time.time() + 8
        while time.time() < end and not call("state")["speech"]["speaking"]:
            time.sleep(.1)
        since, end = time.time(), time.time() + 40
        while time.time() < end and time.time() - since < 1.5:
            if call("state")["speech"]["speaking"]:
                since = time.time()
            time.sleep(.1)
    if not call("state")["speech"]["there"]:  # he runs in another Python than the first step, and brings what that one needs
        print("he says:", call("set_up_voice", {})["text"])
    until("he has the microphone", lambda s: bool(s["speech"]["mic"]), 90)  # an empty cable is more silent than any room, and he says so
    say("Arise!")
    until("Arise wakes him", lambda s: s["awake"])
    until("he knows that he hears", lambda s: s["voice"] and s["speech"]["mic"] == "ok", 5)
    quiet()
    say("Igris, what time is it?")
    until("he understands a question", last("It is"))
    quiet()
    call("say", {"text": "What can you do for me today"})
    time.sleep(3.5)
    assert call("state")["speech"]["speaking"], "he has to be speaking now"
    for n in (0, 1):  # like a person, who says it once more
        began = time.time()
        say("Stop!", n)
        while call("state")["speech"]["speaking"] and time.time() - began < 3:
            time.sleep(.05)
        if not (speaking := call("state")["speech"]["speaking"]):
            break
        print("   he did not hear the first stop" if not n else "   nor the second")
    print(f"{'not ok' if speaking else 'ok'}: stop makes him quiet ({time.time() - began:.1f} s, said {n + 1} times)")
    assert not speaking
    time.sleep(.3)
    with lock:
        heard.clear()
    time.sleep(.7)
    with lock:
        x = np.concatenate(heard)
    loud = int(np.abs(x.astype(int)).max())
    print("loudness after stop:", loud)
    assert loud < 300
    quiet()
    n = len(call("state")["talk"])
    say("Igris, clear our talk.")  # the person comes out of the laptop here, so his name is needed
    until("he asks before he clears", lambda s: bool(s["pending"]))
    quiet()
    say("Igris, no.")
    until("a spoken no counts", last("leave it as it is"))
    quiet()
    say("Igris, rest.")
    until("he rests", lambda s: not s["awake"])
    quiet()
    print("talk:", *(f"\n  {r['who']}: {r['text']}" for r in call("state")["talk"]), "\nlines before:", n)
    stop.set()
    if len(sys.argv) > 2:
        with wave.open(str(Path(sys.argv[2]) / "cable.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(np.concatenate(heard).tobytes())


if __name__ == "__main__":
    {"parts": parts, "echo": echo, "talk": talk}[sys.argv[1]]()
    sys.stdout.flush()
    os._exit(0)
