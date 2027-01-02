"""His voice and ears, without a microphone and without the big models. tests/voice.py tries the real ones."""
import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tarfile
import threading
import time
import unittest
import wave
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_igris import Base, says  # noqa: E402

from igris import keybox, rules, simple, voice  # noqa: E402
from igris.voice import fetch, words  # noqa: E402

try:
    import numpy as np
    from igris.voice import box, ears, effect, mouth, sound
except ImportError:  # his own start needs no packages, so neither do these tests
    np = None


class Web(ThreadingHTTPServer):
    """A pretend company. answer(path, body, headers) gives (code, bytes)."""
    daemon_threads = True

    def __init__(self, answer):
        self.seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                self.server.seen.append((self.path, body, self.headers))
                code, data = answer(self.path, body, self.headers)
                self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(data)
            do_POST = do_GET
        super().__init__(("127.0.0.1", 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server_address[1]}"


class Words(unittest.TestCase):
    def test_his_name_as_it_was_really_heard(self):
        for t in ("Igris, rest", "Itgrees, rest", "Arees, Clear our talk", "Herees, rest.", "Agrees? No", "Igrees, Clear our talk", "aggrees. Rest", "Igress, rest", "ag grist, rest"):
            self.assertTrue(words.heard(t)[0], t)
        for t in ("Here's the thing", "Areas near the gate", "Degrees are in Celsius", "I agree with you", "Arise", "Progress is slow", "Are you there", "Errors happen"):
            self.assertFalse(words.heard(t)[0], t)

    def test_arise(self):
        for t in ("Arise", "Aise", "Arise.", "Arrive", "I rise", "Arise, Igris", "Arise ag grist", "Igress arise", "Eges arise", "Hey Igris, arise!"):
            self.assertEqual(words.wakes(t), "", t)
        self.assertEqual(words.wakes("Arise, what time is it?"), "what time is it?")
        self.assertEqual(words.wakes("Arise Igris, open Chrome"), "open Chrome")
        for t in ("A rise in prices is coming", "Problems arise every day", "The sun will rise at six", "I rise at six", "Hello there", "", "Alright"):
            self.assertIsNone(words.wakes(t), t)
        self.assertFalse(words.nearly("Alright"))
        self.assertFalse(words.nearly("that was a good film"))

    def test_unfinished(self):
        for t in ("Open", "Remind me to", "Search for", "Igris", "What is the", "Write an email to my", "Play,"):
            self.assertTrue(words.unfinished(t), t)
        for t in ("Open Chrome.", "Turn the light on.", "What time is it?", "Yes.", "Stop", "Igris, rest", "What is it about?"):
            self.assertFalse(words.unfinished(t), t)

    def test_how_sure(self):
        self.assertEqual(words.sure([]), 0)
        self.assertGreater(words.sure([-.01, -.1, -.2, .9, -.05]), .9)
        self.assertLess(words.sure([-.01, -1.5, -2, -.9, -1]), .4)
        self.assertEqual(words.listen_for(["My friend Ramesh has the key."])[0], "Igris")
        self.assertIn("Ramesh", words.listen_for(["My friend Ramesh has the key."]))

    def test_his_name(self):
        for t in ("Igress, what time is it", "Agress what time is it", "Hey Agress, what time is it", "Egis, what time is it", "Igrith what time is it", "Iris, what time is it"):
            self.assertEqual(words.heard(t), (True, "what time is it"), t)
        self.assertEqual(words.heard("Arace, what time is it", before=True), (True, "what time is it"))
        self.assertEqual(words.heard("Hey Igris"), (True, ""))
        for t in ("Agree with him", "Again please", "What time is it"):
            self.assertFalse(words.heard(t)[0], t)
        for t in ("Uh.", "yeah", "the", "Hmm"):
            self.assertEqual(words.heard(t)[1], "", t)

    def test_times(self):
        for a, b in (("remind me at ten thirty to lock", "remind me at 10:30 to lock"), ("at quarter past seven in the evening", "at 7:15 in the evening"), ("at half past six", "at 6:30"),
                     ("at seven forty-five p.m. call", "at 7:45 pm call"), ("at ten oh five", "at 10:05"), ("at twenty to nine", "at 8:40"), ("every night at ten PM, remind me", "every night at 10 pm, remind me"),
                     ("at nine people", "at nine people"), ("look at ten", "look at ten")):
            self.assertEqual(words.times(a), b)
        self.assertEqual(simple.find_time(words.times("Remind me at ten thirty to lock the gate"))[0], "10:30")

    def test_names_of_places(self):
        self.assertEqual(words.mend("What is the gold price in Hyderabod today"), "What is the gold price in Hyderabad today")
        self.assertEqual(words.mend("Whether in Warrangal"), "Weather in Warangal")
        self.assertEqual(words.mend("open the calculator and plane the music"), "open the calculator and plane the music")
        self.assertEqual(words.mend("call Ramesch", ["My friend Ramesh has the key."]), "call Ramesh")

    def test_yes_needs_a_clear_word(self):
        for t in ("Yes.", "yes do it", "Do it", "go ahead", "Haan"):
            self.assertEqual(words.yes_or_no(t), "yes", t)
        for t in ("No", "no don't", "Stop"):
            self.assertEqual(words.yes_or_no(t), "no", t)
        for t in ("yeah", "I said yes to my friend yesterday and he was happy", "maybe", ""):
            self.assertEqual(words.yes_or_no(t), "", t)

    def test_how_he_says_it(self):
        t = words.spoken('It is 22:00! STOP. I read it on https://www.goldprice.org/x?y=1 [shouting] & "so" on\nNew line')
        self.assertEqual(t, "It is 10 PM. STOP. I read it on goldprice.org and so on. New line")
        self.assertEqual(words.spoken("It is 09:05, and 14:22."), "It is 9:05 AM, and 2:22 PM.")
        self.assertEqual(words.spoken("WARNING now"), "warning now")
        self.assertNotIn("4111", words.spoken("The card is 4111 1111 1111 1111."))
        p = words.pieces("I am awake, Monarch. Good evening. " + "This is one more sentence of a long answer. " * 30)
        self.assertEqual(p[0], "I am awake, Monarch. Good evening.")
        self.assertTrue(all(len(x) <= words.MOST + 60 for x in p))
        self.assertEqual(words.pieces("..."), [])


class Talk(Base):
    """The side of Igris: what he hears is his or not, and what he says goes to the voice box."""
    def setUp(self):
        super().setUp()
        for name, value in (("possible", lambda: ""), ("missing", lambda all_of_it=True: self.gone)):
            p = mock.patch.object(fetch, name, value); p.start(); self.addCleanup(p.stop)
        self.gone = []
        self.v = self.me.speech = voice.Voice(self.me)
        self.sent = []
        self.v.order = lambda do, **more: self.sent.append((do, more))
        self.v.hear = self.me.hear  # at once, in the same thread
        self.v.on_ready(""); self.v.on_mic("ok")
        threading.Thread(target=self.v.listen, daemon=True).start()
        self.addCleanup(self.me.stopping.set)

    def said(self): return [m["text"] for d, m in self.sent if d == "say"]

    def settle(self):
        """Until he has read all that was told."""
        self.until(lambda: self.v.ears.empty()); time.sleep(.05)

    def hears(self, text, sound=False, **kw): self.v.on_heard({"text": text, "sound": sound, **kw})

    def test_a_spoken_talk(self):
        self.assertTrue(self.me.voice)
        self.v.on_woke("")
        self.assertTrue(self.me.awake)
        self.until(lambda: self.said())
        self.assertIn("I am awake", self.said()[0])
        self.hears("What time is it")
        self.until(lambda: len(self.said()) > 1)
        self.assertIn("It is", self.said()[1])
        self.hears("Rest.")
        self.assertFalse(self.me.awake)
        self.until(lambda: ("mode", {"ears": "rest", "talk": True}) in self.sent[3:])
        self.assertIn(("mode", {"ears": "rest", "talk": True}), self.sent[3:])

    def test_arise_with_an_order(self):
        self.v.on_woke("what time is it")
        self.assertIn("It is", self.last())

    def test_not_everything_is_for_him(self):
        self.me.wake()
        n = len(self.me.mem.talk())
        self.hears("what time is it", sound=True)  # the television, or a film on the laptop
        self.hears("yeah")
        self.hears("stop")
        self.settle()
        self.v.heard_at = time.time() - 1000
        self.v.sound = 0
        self.hears("what time is it")
        self.assertEqual(len(self.me.mem.talk()), n)
        self.v.mode()
        self.assertEqual(self.me.ear, "Say Igris first")
        self.hears("Igress, what time is it", sound=True)
        self.assertIn("It is", self.last())
        self.hears("Hey Igris")
        self.assertIn("I am listening", self.last())

    def test_asks_when_he_is_not_sure(self):
        self.me.wake()
        did = []
        with mock.patch.object(self.v, "hear", did.append):
            self.hears("Closed the widow", sure=.6)
            self.assertEqual((did, self.last()), ([], "Did you say: Closed the widow?"))
            self.hears("Close the window", sure=.95)
            self.assertEqual(did, ["Close the window"])
            self.hears("Open the dun looks", sure=.6)
            self.hears("Yeah, right", sure=.9)
            self.assertEqual(did[1:], ["Open the dun looks"])
            self.hears("Open the dun looks", sure=.6)
            self.hears("No", sure=.9)
            self.assertIn("say it again", self.last())
            self.hears("blue mess the", sure=.2)
            self.assertIn("did not hear that well", self.last())
            self.assertEqual(len(did), 2)
            n = len(self.me.mem.talk())
            self.v.heard_at = time.time() - 60
            self.hears("people who talk in the room", sure=.6)
            self.assertEqual((len(self.me.mem.talk()), len(did)), (n, 2))
            self.hears("Igris, open Chrome", sure=.8, named=True)
            self.assertEqual(did[-1], "open Chrome")
            self.hears("Open Chrome", sure=.9, named=True)  # only the small ears heard his name
            self.assertEqual(did[-1], "Open Chrome")

    def test_offers_better_ears(self):
        self.gone = [("x", "u", "s", 482_000_000)]
        self.me.wake()
        self.settle()
        with mock.patch.object(fetch, "ready", lambda: True):
            self.v.heard_at = time.time() - 10
            self.v._quiet()
            self.assertIn("better ears", self.last())
            self.assertIn("482 MB", self.last())
            with mock.patch.object(fetch, "get", lambda *a: self.gone.clear()):
                self.me.hear("yes")
                self.until(lambda: "in place" in self.last())
                self.until(lambda: not any("_fetch" in x.name for x in threading.enumerate()))
        self.assertIn(("better", {}), self.sent)

    def test_questions(self):
        self.me.wake()
        self.hears("Clear our talk")
        self.assertTrue(self.me.pending)
        self.hears("yeah")
        self.assertTrue(self.me.pending)
        self.hears("yes", sound=True)  # said in a film
        self.assertTrue(self.me.pending)
        self.v.sound = 0
        self.hears("No.")
        self.assertIsNone(self.me.pending)
        self.assertIn("leave it", self.last())
        self.settle(); self.sent.clear()
        self.me.ask_about_step("Shall I press Send?", 30)
        self.until(lambda: self.said())
        self.assertEqual(self.said(), ["Shall I press Send?"])

    def test_answers_come_early_and_once(self):
        self.me.wake()
        self.until(lambda: self.said()); self.sent.clear()
        self.me.early, self.me.asked_at = [], time.time()
        self.me.show_early("Gold is at 7000.")
        self.me.tell("Gold is at 7000. It is warm.", early=self.me.early)
        self.until(lambda: len(self.said()) > 1)
        self.assertEqual(self.said(), ["Gold is at 7000.", "It is warm."])

    def test_typing_ends_what_he_says(self):
        self.me.wake()
        self.settle(); self.sent.clear()
        self.me.hear("what time is it")
        self.until(lambda: self.said())
        self.assertEqual(self.sent[0][0], "hush")

    def test_quiet_and_deaf(self):
        self.me.wake()
        self.me.hear("be quiet")
        self.until(lambda: any(m.get("talk") is False for d, m in self.sent))
        self.sent.clear()
        self.me.hear("what time is it")
        time.sleep(.2)
        self.assertEqual(self.said(), [])
        self.me.hear("speak again")
        self.me.hear("stop listening")
        self.assertFalse(self.me.voice)
        self.assertEqual(self.v.sent, ("off", True))
        self.me.hear("listen again")
        self.assertTrue(self.me.voice)
        self.assertIn("All fine", self.v.health()[1])
        self.v.on_mic("I found no microphone")
        self.assertFalse(self.me.voice)
        self.assertEqual(self.v.health(), (False, "I found no microphone."))

    def test_he_goes_to_rest_by_himself(self):
        self.me.wake()
        n = len(self.me.mem.talk())
        self.v.heard_at = time.time() - 700
        self.v._quiet()
        self.assertFalse(self.me.awake)
        self.assertEqual(len(self.me.mem.talk()), n)

    def test_offers_to_fetch_and_fetches(self):
        self.gone = [(Path(self.dir) / "voice" / "x", "u", "s", 222_000_000)]
        self.me.wake()
        self.settle()
        self.v.heard_at = time.time() - 10
        self.v._quiet()
        self.assertIn("222 MB", self.last())
        self.me.hear("no")
        self.assertIn("set up your voice", self.last())
        self.settle()
        self.v.offered = False
        self.v.heard_at = time.time() - 10
        self.v._quiet()
        self.assertIsNone(self.me.pending)  # he does not ask again by himself
        self.me.hear("set up your voice")
        seen = []

        def get(progress, halt):
            time.sleep(.3); progress(.5); seen.append(self.me.task.label); self.gone = []
        with mock.patch.object(fetch, "get", get):
            self.me.hear("yes")
            self.until(lambda: "in place" in self.last())
            self.until(lambda: not any("_fetch" in x.name for x in threading.enumerate()))
        self.assertEqual(seen, ["Fetching my voice, 50 percent"])
        self.assertIn("say Arise", self.last())
        self.assertIsNone(self.me.task)

    def test_settings_are_kept(self):
        self.v.choose(listen=False)
        self.me.set(owl=False)
        self.assertEqual((self.me.settings()["voice"], self.me.settings()["owl"]), ({"listen": False}, False))

    def test_brain_knows_that_he_speaks(self):
        f = self.brain("gemini", says("It is warm."))
        self.me.wake()
        self.me.hear("how are you today my friend")
        self.assertIn("You have ears and a voice", f.seen[0]["messages"][0]["content"])

    def test_box_that_falls(self):
        """A fall of the voice box never reaches Igris, and it is started again."""
        del self.v.order
        self.v.command = [sys.executable, "-c", "import json,sys;print(json.dumps({'kind':'ready','data':''}));print(json.dumps({'kind':'mic','data':'ok'}));sys.stdout.flush();sys.stdin.readline();sys.exit(3)"]
        self.v.up, self.v.sent = False, None
        threading.Thread(target=self.v.run_box, daemon=True).start()
        with self.assertLogs("igris", "WARNING") as logs:
            self.until(lambda: logs.output, 30)
        self.until(lambda: not self.me.voice and "start it again" in (self.v.trouble or ""))
        self.assertFalse(self.me.voice)
        self.assertIn("start it again", self.v.trouble)


class Fetch(Base):
    def test_download_goes_on_and_is_checked(self):
        pack = io.BytesIO()
        with tarfile.open(fileobj=pack, mode="w:bz2") as t:
            for n in ("./m/a.txt", "m/deep/b.txt", "./m/test_wavs/c.wav"):
                i = tarfile.TarInfo(n); i.size = 4; t.addfile(i, io.BytesIO(b"abcd"))
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as z:
            z.writestr("pack/__init__.py", "x = 1"); z.writestr("pack-1.data/data/big.dll", "no")
        files, first = {"/m.tar.bz2": pack.getvalue(), "/p.whl": wheel.getvalue(), "/q.whl": wheel.getvalue()}, [True]

        def answer(path, body, head):
            data = files[path]
            if head.get("Range"):
                return 206, data[int(head["Range"][6:-1]):]
            if path == "/m.tar.bz2" and first and first.pop():
                return 200, data[:50]  # the line was cut
            return 200, data
        w = Web(answer); self.addCleanup(w.server_close); self.addCleanup(w.shutdown)
        row = lambda n, to: (to, w.url + n, hashlib.sha256(files[n]).hexdigest(), len(files[n]))
        home = fetch.folder()
        rows = [row("/p.whl", home / "py"), row("/q.whl", home / "py"), row("/m.tar.bz2", home / "model")]
        with mock.patch.object(fetch, "missing", lambda a=True: [r for r in rows if not r[0].exists()]), mock.patch.object(fetch, "BOTH", (w.url + "/q.whl", "", 0)):
            shares = []
            fetch.get(shares.append)
            self.assertTrue((home / "py" / "pack" / "__init__.py").exists())
            self.assertFalse((home / "py" / "pack-1.data").exists())
            self.assertTrue((home / "model" / "a.txt").exists() and (home / "model" / "deep" / "b.txt").exists())
            self.assertFalse((home / "model" / "test_wavs").exists())
            self.assertEqual(shares[-1], 1.0)
            self.assertEqual(list(home.glob("*.part")), [])
            rows.append((home / "bad", w.url + "/p.whl", "0" * 64, len(files["/p.whl"])))
            with mock.patch.object(fetch.time, "sleep", lambda s: None), self.assertRaises(RuntimeError):
                fetch.get()
            self.assertFalse((home / "bad").exists())
        self.assertTrue(any(h.get("Range") == "bytes=50-" for _, _, h in w.seen))

    def test_a_python_that_does_not_fit(self):
        """With a Python that is too new he brings a small one for his voice."""
        pack = io.BytesIO()
        with zipfile.ZipFile(pack, "w") as z:
            for n in ("tools/python.exe", "tools/Lib/json/__init__.py", "tools/include/Python.h", "python.nuspec"):
                z.writestr(n, "x")
        with mock.patch.object(sys, "version_info", (3, 15, 1)):
            rows = [r[0].name for r in fetch.missing()]
            self.assertEqual((fetch.kind(), rows[:2], rows.count("python313-1")), ("own", ["python", "python313-1"], 3))
            self.assertEqual(Path(fetch.python()), fetch.folder() / "python" / "python.exe")
        for v in ((3, 10, 0), (3, 14, 2)):
            with mock.patch.object(sys, "version_info", v), mock.patch.object(fetch.sysconfig, "get_config_var", lambda n: 0):
                self.assertEqual((fetch.python(), fetch.packages().name), (sys.executable, f"python{v[0]}{v[1]}-1"))
        to = Path(self.dir) / "own"; to.mkdir()
        fetch._unpack(pack, "https://x/python.nupkg", to)
        self.assertEqual(sorted(p.name for p in to.rglob("*") if p.is_file()), ["__init__.py", "python.exe"])

    def test_no_strange_paths(self):
        for n in ("../x", "/x", "C:\\x", "a\\..\\b"):
            with self.assertRaises(RuntimeError):
                fetch._safe([n])

    def test_everything_has_a_fingerprint(self):
        for row in [r for v in fetch.PYTHONS.values() for r in v] + [fetch.BOTH, fetch.OWN] + [m[2:] for m in fetch.MODELS]:
            self.assertRegex(row[1], r"^[0-9a-f]{64}$")
            self.assertGreater(row[2], 100_000)
            self.assertFalse(row[0].startswith("http:"))


def tone(seconds=1.0, rate=24000):
    t = np.arange(int(rate * seconds)) / rate
    return .3 * np.sin(2 * np.pi * 120 * t) * (1 + .5 * np.sin(2 * np.pi * 4 * t))


def wav(x, rate=24000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((x * 32767).astype("<i2").tobytes())
    return b.getvalue()


@unittest.skipUnless(np, "numpy comes with the voice")
class Sound(unittest.TestCase):
    def test_effect(self):
        x = tone(2)
        y = effect.wear(x, 24000, 1.15)
        self.assertAlmostEqual(len(y) / 24000, 2 / 1.15 + 2.3, delta=.03)
        self.assertEqual(y.dtype, np.dtype("<i2"))
        self.assertLess(np.abs(y.astype(int)).max(), 30000)
        self.assertGreater(np.abs(y.astype(int)).max(), 5000)
        self.assertAlmostEqual(len(effect.rate_to(x, 24000, 16000)), 32000, delta=1)
        f = np.abs(np.fft.rfft(effect.faster(x, 24000, 1.3)))
        self.assertAlmostEqual(f.argmax() * 24000 / len(effect.faster(x, 24000, 1.3)), 120, delta=5)  # quicker, but not higher

    def test_pieces_run_into_each_other(self):
        got, state = [], []

        class Out:
            def write(s, b): got.append(np.frombuffer(b, "<i2").reshape(-1, 2)[:, 0].copy())
            def stop(s): got.append(None)
            def close(s): pass
        s = sound.Speaker(Out, state.append)
        y = np.full((24000, 2), 1000, np.int16)
        s.add(y, 6000, 6000); s.add(y, 6000, 6000, gap=0)
        end = time.time() + 5
        while s.sounds and time.time() < end:
            time.sleep(.01)
        time.sleep(.1)
        s.closing = True
        x = np.concatenate(got)
        self.assertEqual(len(np.flatnonzero(x == 2000)), 12000)  # the tail of the first lies under the beginning of the second
        self.assertEqual(state, [True, False])

    def test_his_own_voice_is_taken_out(self):
        r = np.random.default_rng(1)
        own = np.convolve(r.normal(size=16000 * 5), np.ones(8) / 8, "same") * .2
        way = np.concatenate([np.zeros(2500), r.normal(size=800) * np.exp(-np.arange(800) / 150) * .2])
        mic = np.convolve(own, way)[:len(own)]
        e = ears.Echo()
        left = np.concatenate([e.take(mic[i:i + 512], own[i:i + 512]) for i in range(0, len(mic) - 511, 512)])
        self.assertLess(effect.rms(left[-16000:]), effect.rms(mic[-16000:]) * .3)


@unittest.skipUnless(np, "numpy comes with the voice")
class Mouths(Base):
    def setUp(self):
        super().setUp()
        self.eleven = lambda path, body, head: (200, (tone() * 32767).astype("<i2").tobytes())
        self.google = lambda path, body, head: (200, json.dumps({"steps": [{"type": "model_output", "content": [{"type": "audio", "data": base64.b64encode(wav(tone())).decode()}]}]}).encode())
        self.webs = {}
        for name, env in (("eleven", "IGRIS_ELEVENLABS_URL"), ("google", "IGRIS_GOOGLE_VOICE_URL")):
            w = self.webs[name] = Web(lambda p, b, h, name=name: getattr(self, name)(p, b, h))
            self.addCleanup(w.server_close); self.addCleanup(w.shutdown)
            e = mock.patch.dict(os.environ, {env: w.url}); e.start(); self.addCleanup(e.stop)
        keybox.save("elevenlabs", "secret-eleven"); keybox.save("gemini", "secret-google")
        self.m = mouth.Mouth(Path(self.dir) / "none")
        self.m.voices[0].looked = time.time()

    def speak(self, *parts): return [v.id for _, v in self.m.speak(parts or ("I am awake, Monarch.",))]

    def test_his_real_voice_first_and_stored(self):
        self.assertEqual(self.speak(), ["elevenlabs"])
        path, body, head = self.webs["eleven"].seen[0]
        self.assertIn(mouth.VOICE, path); self.assertIn("pcm_24000", path)
        self.assertEqual((json.loads(body)["model_id"], head["xi-api-key"]), ("eleven_v4", "secret-eleven"))
        self.assertTrue(json.loads(body)["text"].startswith("[whispers, dangerous, low] "))
        self.m.voices[0].until = time.time() + 99  # also when it cannot speak now, a stored line comes from the disk
        self.assertEqual(self.speak(), ["elevenlabs"])
        self.assertEqual(len(self.webs["eleven"].seen), 1)
        self.m.forget()
        self.assertEqual(self.speak(), ["google"])

    def test_google_when_the_letters_are_gone(self):
        self.eleven = lambda p, b, h: (401, b'{"detail":{"status":"quota_exceeded","message":"This request exceeds your quota."}}') if "speech" in p else (200, b'{"character_count":10000,"character_limit":10000,"next_character_count_reset_unix":%d}' % (time.time() + 9999))
        self.assertEqual(self.speak("One.", "Two."), ["google", "google"])
        body = json.loads(self.webs["google"].seen[0][1])
        self.assertEqual((self.webs["google"].seen[0][0], body["generation_config"]["speech_config"][0]["voice"], body["store"]), ("/interactions", "Algenib", False))
        self.assertIn("never shouting", body["input"][0]["content"][0]["annotations"][0]["style"])
        self.assertIn("letters of this month", self.m.status()[0]["problem"])
        self.assertEqual(self.speak("Three."), ["google"])
        self.assertEqual(sum("speech" in p for p, _, _ in self.webs["eleven"].seen), 1)  # it is left alone now

    def test_problems_in_simple_words(self):
        for code, text, want in ((401, '{"detail":{"code":"invalid_api_key"}}', "not accepted"), (403, '{"detail":{"code":"missing_permissions"}}', "allow Text to Speech"),
                                 (404, '{"detail":{"code":"voice_not_found"}}', "does not have the voice"), (401, '{"detail":{"status":"detected_unusual_activity"}}', "VPN"), (429, "{}", "busy"), (500, "x", "500")):
            self.m.voices[0].wake()
            self.eleven = lambda p, b, h: (code, text.encode())
            self.speak(f"Word {code} {want}.")
            self.assertIn(want, self.m.voices[0].why)

    def test_google_in_its_older_form(self):
        keybox.save("elevenlabs", "")

        def answer(path, body, head):
            if "generateContent" not in path:
                return 400, b'{"error":{"message":"Unknown name"}}'
            return 200, json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode((tone() * 32767).astype("<i2").tobytes()).decode()}}]}}]}).encode()
        self.google = answer
        self.assertEqual(self.speak("One.", "Two."), ["google", "google"])
        self.assertEqual(len(self.webs["google"].seen), 4)  # the way that works is remembered

    def test_google_second_model_when_the_first_is_used_up(self):
        keybox.save("elevenlabs", "")
        good = self.google
        self.google = lambda p, b, h: (429, b'{"error":{"message":"Quota exceeded, limit: 10, PerDay"}}') if b"lite" in b else good(p, b, h)
        self.assertEqual(self.speak("One."), ["google"])

    def test_no_voice_at_all(self):
        keybox.save("elevenlabs", ""); keybox.save("gemini", "")
        with self.assertRaises(mouth.Silent):
            self.speak()


@unittest.skipUnless(np, "numpy comes with the voice")
class Ears(unittest.TestCase):
    def setUp(self):
        self.got, self.text, self.hit = [], "", False
        me = self

        class Hearing:
            def words(s, x): return me.text
            def sentence(s, x): return me.text, me.sure
            def speech(s, x): return float(np.abs(x).max()) > .1
            def called(s, x): return me.hit
            def stops(s, x): return False
            def reset(s): pass

        class Meter:
            def level(s): return me.level
        self.level, self.sure = 0.0, .9
        self.e = ears.Ears(Hearing(), lambda k, d: self.got.append((k, d)), meter=Meter)

    def hear(self, text, seconds=1.0, then=1.0):
        self.text = text
        for loud, n in ((6000, seconds), (3, then)):
            for _ in range(int(n * 16000 / 512)):
                self.e.take((np.ones(512) * loud).astype("<i2"))
        return [(k, d) for k, d in self.got if k not in ("mic", "speech")]

    def test_rests_until_arise(self):
        self.assertEqual(self.hear("what time is it"), [])
        self.assertEqual(self.hear("Arise, what time is it"), [("woke", "what time is it")])

    def test_second_ear_for_a_noisy_room(self):
        self.hit = True
        self.assertEqual(self.hear("I was told that prices arise here"), [])
        self.assertEqual(self.hear("Oise"), [("woke", "")])

    def test_sentences(self):
        self.e.mode = "awake"
        got = self.hear("open Chrome", 2)
        self.assertEqual(got[0], ("hearing", {"text": "open Chrome", "sound": False}))
        self.assertEqual((got[-1][0], got[-1][1]["text"]), ("heard", "open Chrome"))
        self.level, self.e.looked, self.got[:] = .5, 0.0, []
        self.assertTrue(self.hear("open Chrome", 2)[-1][1]["sound"])

    def test_waits_when_the_sentence_has_no_end(self):
        self.e.mode = "awake"
        ends = lambda got: [d["text"] for k, d in got if k == "heard"]
        self.assertEqual(ends(self.hear("Remind me to", 1, .9)), [])  # he thinks for a moment
        self.assertEqual(ends(self.hear("Remind me to call Ravi", 1, .9)), ["Remind me to call Ravi"])
        self.assertEqual(ends(self.hear("Open the", 1, 1.8))[-1], "Open the")
        self.assertEqual(self.got[-1][1]["sure"], .9)

    def test_a_loud_voice_in_a_quiet_room_keeps_its_shape(self):
        seen, self.e.mode, self.e.gain, self.e.floor = [], "awake", 15.0, 2e-4
        self.e.hearing.sentence = lambda x: (seen.append(x), ("open Chrome", .9))[1]
        for n in range(90):
            wave_ = np.sin(np.arange(512) * .2) * (14000 if n < 40 else 2)
            self.e.take(wave_.astype("<i2"))
        self.assertLess((np.abs(seen[0]) > .99 * np.abs(seen[0]).max()).mean(), .15)  # a cut wave stays at its top

    def test_a_short_word_that_the_better_ears_lost_is_read_again(self):
        self.e.mode, self.e.now = "awake", [np.ones(16000, np.float32) * .1]
        for answers, small, want in (([("I agrees.", .8), ("Agrees, rest.", .9)], "Agrees, rest", ("Agrees, rest.", .9)),
                                     ([("I agrees.", .8), ("Agrees.", .8)], "Agrees, rest", ("Agrees, rest", None)),
                                     ([("Agrees.", .8), ("Agrees.", .8)], "Agrees, paint the moon", ("Agrees, paint the moon", words.DOUBTFUL)),
                                     ([("Igris.", .9)], "Igris", ("Igris.", .9)),
                                     ([("Open Chrome.", .9)], "Open Rome", ("Open Chrome.", .9))):
            reads = list(answers)
            self.e.hearing.sentence, self.e.hearing.words = lambda x: reads.pop(0), lambda x: small
            self.assertEqual(self.e._read(), want)

    def test_words_said_right_after_he_spoke(self):
        self.e.mode = "awake"
        self.e.speaking(True, "Here it is.")
        self.hear("here", 1, .3)
        self.e.speaking(False)
        self.hear("open Chrome", .3, 0)  # the last sound of his own is still in the room
        self.e.quiet_until = 0
        self.assertEqual(self.hear("open Chrome", 1)[-1][1]["text"], "open Chrome")
        self.assertGreater(self.got[-1][1]["seconds"], 1.5)

    def test_not_himself_but_stop(self):
        self.e.mode = "awake"
        self.e.speaking(True, "The gold price is high")
        self.assertEqual(self.hear("the gold price is high", 2), [])
        self.assertEqual(self.hear("the gold stop", 2), [("stop", None)])
        self.got.clear(); self.e.stopped = 0
        self.e.speaking(True, "Say stop when you want")
        self.assertEqual(self.hear("say stop when", 2), [])

    def test_microphone_that_gives_nothing(self):
        self.e.since = time.time() - 9
        self.e.take(np.zeros(512, "<i2"))
        self.assertIn("only silence", self.got[-1][1])
        self.hear("")
        self.assertIn(("mic", "ok"), self.got)


class Rule(unittest.TestCase):
    def test_his_ears_are_in_the_rules(self):
        self.assertEqual(rules.check("set_up_voice", {}), rules.ASK)
        self.assertTrue(any("ears" in a for a, _ in rules.RULES))


if __name__ == "__main__":
    unittest.main()
