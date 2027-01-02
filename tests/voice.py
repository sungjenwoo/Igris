"""Tries the real voice on a real Windows computer: fetches it, listens to Windows' own voices, and, when there is a sound cable, talks to the running Igris.
usage: python tests/voice.py parts | talk [folder for the sound he made]"""
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from igris import paths  # noqa: E402
from igris.voice import fetch  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
SAY = ["Arise!", "Arise, Igris.", "Igris, what time is it?", "Show me your orders.", "Remind me at ten thirty to lock the main gate.", "Stop!", "Clear our talk.", "No.", "Rest."]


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
    folder = paths.sub("human")
    lines, right, total = human(folder), 0, 0
    for (n, text), x in lines.items():
        got = []
        e = ears.Ears(h, lambda k, d: got.append((k, d)))
        e.mode = "rest" if "Arise" in text else "awake"
        x, began = np.concatenate([np.zeros(16000, "<i2"), x, np.zeros(16000, "<i2")]), time.time()
        for i in range(0, len(x) - 511, 512):
            e.take(x[i:i + 512])
        got = [(k, d if k == "woke" else words.mend(words.heard(d["text"], d["named"])[1])) for k, d in got if k in ("woke", "heard")]
        good = bool(got) and (got[0][0] == "woke" if "Arise" in text else words.simple.plain(got[0][1]) == words.simple.plain(words.heard(text)[1]))
        right, total = right + good, total + 1
        print("ok " if good else "-- ", n, text, "->", got, f"({time.time() - began:.2f} s for {len(x) / 16000:.1f} s)")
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


def talk():
    """Speaks into the sound cable and looks what the running Igris does. His own voice comes back through the same cable, much louder than in a room."""
    in_the_right_python()
    sys.path.insert(0, str(fetch.packages()))
    import numpy as np

    from igris.voice import effect, sound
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
        y = effect.rate_to(lines[n, text] / 32768, 16000, sound.RATE)
        y = np.repeat((y * 26000).astype("<i2")[:, None], 2, axis=1)
        out = sound.Out()
        for i in range(0, len(y), sound.BLOCK):
            out.write(np.concatenate([y[i:i + sound.BLOCK], np.zeros((max(0, sound.BLOCK - len(y) + i), 2), "<i2")]).tobytes())
        time.sleep(.3)
        out.close()

    def quiet():
        """Until he has finished speaking: one second without sound in the cable."""
        time.sleep(1)
        end = time.time() + 40
        while time.time() < end:
            with lock:
                x = np.concatenate(heard[-32:])
            if np.abs(x.astype(int)).max() < 60:
                return time.sleep(.6)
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
    say("Stop!")
    time.sleep(1.2)
    with lock:
        x = np.concatenate(heard[-20:])
    print("loudness after stop:", int(np.abs(x.astype(int)).max()))
    quiet()
    n = len(call("state")["talk"])
    say("Clear our talk.")
    until("he asks before he clears", lambda s: bool(s["pending"]))
    quiet()
    say("No.")
    until("a spoken no counts", last("leave it as it is"))
    quiet()
    say("Rest.")
    until("he rests", lambda s: not s["awake"])
    quiet()
    print("talk:", *(f"\n  {r['who']}: {r['text']}" for r in call("state")["talk"]), "\nlines before:", n)
    stop.set()
    if len(sys.argv) > 2:
        with wave.open(str(Path(sys.argv[2]) / "cable.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(np.concatenate(heard).tobytes())


if __name__ == "__main__":
    {"parts": parts, "talk": talk}[sys.argv[1]]()
    sys.stdout.flush()
    os._exit(0)
