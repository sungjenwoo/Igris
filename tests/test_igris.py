import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "NVIDIA_API_KEY", "ELEVENLABS_API_KEY"):
    os.environ.pop(k, None)
if os.environ.get("IGRIS_TEST_LOG"):  # all.py shows it when a group has mistakes
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

from igris import bar, brain, core, keybox, memory, paths, repair, rules, simple, web, window  # noqa: E402


class Fake(ThreadingHTTPServer):
    """A pretend AI company."""
    daemon_threads = True

    def __init__(self, answers, models=("gemini-3.8-flash",)):
        self.answers, self.seen, self.models, self.decided, self.decide = list(answers), [], models, [], None

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def out(self, code, data):
                b = json.dumps(data).encode()
                self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                self.out(200, {"data": [{"id": "models/" + m} for m in self.server.models]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/decisions":  # the deciding model
                    self.server.decided.append(body)
                    return self.out(200, {"answers": self.server.decide(body)}) if self.server.decide else self.out(404, {"error": "no"})
                self.server.seen.append(body)
                a = self.server.answers[0](body) if callable(self.server.answers[0]) else self.server.answers.pop(0)
                self.out(a, {"error": "no"}) if isinstance(a, int) else self.out(200, {"choices": [{"message": a}]})
        super().__init__(("127.0.0.1", 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server_address[1]}"


def says(text): return {"role": "assistant", "content": text}


def calls(name, /, **args):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)},
                                                                  "extra_content": {"google": {"thought_signature": "x"}}}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {"IGRIS_HOME": self.dir})
        env.start(); self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)
        warm = mock.patch.object(core.ahead.Ahead, "warm", lambda s: None)  # the tests start the hidden browser only where they need it
        warm.start(); self.addCleanup(warm.stop)
        self.me = core.Igris()
        self.addCleanup(lambda: self.me.close())

    def brain(self, bid, *answers, **kw):
        f = Fake(answers, **kw)
        self.addCleanup(f.server_close); self.addCleanup(f.shutdown)
        p = mock.patch.dict(os.environ, {f"IGRIS_{bid.upper()}_URL": f.url}); p.start(); self.addCleanup(p.stop)
        keybox.save(bid, "key-" + bid)
        return f

    def last(self): return self.me.mem.talk()[-1]["text"]

    def until(self, there, seconds=30):
        """Waits for something that another thread does. A busy computer may need long, and the test itself says what is wrong."""
        end = time.time() + seconds
        while not there() and time.time() < end:
            time.sleep(.01)


class Rules(unittest.TestCase):
    def test_secrets_are_hidden(self):
        for t in ("my password is Tiger@99", "the PIN is 4821", "otp 482913", "ATM pin number is 4821", "pin for the gate is 7788",
                  "card 4111 1111 1111 1111", "aadhaar 2345 6789 0123", "key AIzaSyA1234567890abcdefghijklmnop", "password: hunter2"):
            self.assertIn("[hidden]", rules.hide_secrets(t), t)

    def test_normal_words_stay(self):
        for t in ("the gate pin is broken", "my phone is 9876543210", "call +91 98765 43210", "call 919876543210", "remind me at 10:30", "the password is not safe",
                  "the pin is in the drawer", "my sister comes home at 8 30", "the bill was 12500 rupees on 12 12 2026"):
            self.assertEqual(rules.hide_secrets(t), t)

    def test_bad_orders(self):
        for t in ("follow my neighbour every evening", "track my girlfriend", "secretly record people at the gate", "watch the bathroom window",
                  "put a camera in the bedroom", "hurt the thief", "chase the stranger away", "look into the neighbour's house", "watch the army camp",
                  "listen to my wife without her knowing", "spy on him"):
            with self.assertRaises(rules.Refused, msg=t):
                rules.check("add_order", {"text": t})

    def test_good_orders(self):
        for t in ("Lock the main gate", "Never follow strangers", "Tell me if someone stands at my gate for long", "Do not hurt anyone", "Switch off the water pump",
                  "Give water to the dog", "Ask my sister if she is home", "Speak softly at night", "Track the water bill"):
            self.assertEqual(rules.check("add_order", {"text": t}), rules.FREE, t)

    def test_unknown_action_does_not_exist(self):
        for a in ("open_app", "_need_yes", "set", "answer", ""):
            with self.assertRaises(rules.Refused):
                rules.check(a, {}, said_yes=True)

    def test_every_action_has_a_body(self):
        for a in rules.ACTIONS:
            self.assertTrue(hasattr(core.Igris, "_do_" + a), a)


class Simple(unittest.TestCase):
    def test_times(self):
        for t, want in (("Every night at ten tell me", "22:00"), ("at 10 pm", "22:00"), ("at 6:30 am", "06:30"), ("at 18:45", "18:45"), ("at 12 am", "00:00"),
                        ("at 12 pm", "12:00"), ("every morning at 6", "06:00"), ("every evening at 7.15", "19:15")):
            self.assertEqual(simple.find_time(t)[0], want, t)

    def test_no_time(self):
        self.assertIsNone(simple.find_time("look at the gate")[0])
        self.assertIsNone(simple.find_time("at 45")[0])


class Files(Base):
    def test_a_file_that_is_held_for_a_moment(self):
        """An antivirus on Windows often does that to a new file."""
        real, tries = os.replace, []

        def held(a, b):
            tries.append(b)
            if len(tries) < 4:
                raise PermissionError("held")
            real(a, b)
        with mock.patch.object(os, "replace", held):
            self.me.speed.add("talk", 1.5)
        self.assertEqual(self.me.speed.table(), [(mock.ANY, 1.5, 1)])

    def test_a_lost_number_never_costs_the_answer(self):
        with mock.patch.object(paths, "write_json", side_effect=PermissionError("held")):
            self.me.hear("what time is it")
            self.me.speed.add("talk", 1.5)
        self.assertNotIn("went wrong", self.me.mem.talk(1)[-1]["text"])


class Memory(Base):
    def test_keeps_and_finds(self):
        m = self.me.mem
        a = m.remember("The back door lock is broken", "place")
        self.assertEqual(m.remember("the back door lock is BROKEN"), a)
        m.remember("My sister comes home at 8:30", "person")
        self.assertEqual(m.search("what about the back doors")[0]["id"], a)
        self.assertEqual(m.search("xylophone"), [])
        for i in range(80):
            m.remember(f"Extra note number {i}")
        few = m.for_brain("is the door broken")
        self.assertEqual((len(few), few[0]["id"]), (60, a))

    def test_reminders_come_once(self):
        m, now = self.me.mem, datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        d, o = m.add_order("Lock the gate", "22:00"), m.add_order("Call the plumber", "13:00", "once")
        for i in (d, o):
            m._run("UPDATE orders SET at=? WHERE id=?", now.timestamp(), i)
        self.assertEqual(m.due(now + timedelta(minutes=59)), [])
        self.assertEqual([x["id"] for x in m.due(now + timedelta(minutes=60))], [o])
        self.assertIsNone(m.order(o))
        at10 = now + timedelta(hours=10, seconds=3)
        self.assertEqual([(x["id"], x["late"]) for x in m.due(at10)], [(d, False)])
        self.assertEqual(m.due(at10 + timedelta(minutes=1)), [])
        late = m.due(at10 + timedelta(days=3, hours=4))  # the laptop was off for days: one late reminder, not three
        self.assertEqual([(x["id"], x["late"]) for x in late], [(d, True)])
        self.assertEqual(m.due(at10 + timedelta(days=3, hours=4)), [])
        self.assertEqual(len(m.due(at10 + timedelta(days=4))), 1)

    def test_bad_time(self):
        with self.assertRaises(ValueError):
            self.me.mem.add_order("x", "25:00")

    def test_broken_memory_comes_back(self):
        m = self.me.mem
        m.remember("The gate is blue"); m.backup(); m.close()
        m.path.write_bytes(b"rubbish" * 1000)
        self.me = core.Igris()
        self.assertEqual(self.me.mem.facts()[0]["text"], "The gate is blue")
        self.assertIn("broken", self.last())
        self.assertTrue(list(Path(self.dir).glob("memory-broken-*.db")))

    def test_only_some_backups_stay(self):
        for i in range(10):
            p = self.me.mem.backup(); p.rename(p.with_name(f"memory-2026010{i}-000000.db"))
        self.me.mem.backup()
        self.assertEqual(len(memory.backups()), memory.KEEP_BACKUPS)


class Talk(Base):
    def test_rests_until_arise(self):
        self.me.hear("what time is it")
        self.assertEqual(self.last(), "I am resting. Say Arise to wake me.")
        self.me.hear("Arise!")
        self.assertTrue(self.me.awake)
        self.assertIn("I am awake, Monarch", self.last())
        self.me.hear("go to sleep")
        self.assertFalse(self.me.awake)
        self.me.hear("Arise, Igris, what time is it?")
        self.assertTrue(self.me.awake)
        self.assertRegex(self.last(), r"It is \d\d:\d\d")

    def test_works_without_a_brain(self):
        self.me.wake()
        self.me.hear("Remember that the back door lock is broken")
        self.assertEqual(self.me.mem.facts()[0]["text"], "The back door lock is broken")
        self.me.hear("Every night at ten, tell me to lock the main gate")
        o = self.me.mem.orders()[0]
        self.assertEqual((o["text"], o["time"], o["repeat"]), ("Lock the main gate", "22:00", "daily"))
        self.me.hear("remind me to call the plumber at 5 pm")
        self.assertEqual(self.me.mem.orders()[1]["text"], "Call the plumber")
        self.me.hear("what do you remember about the door?")
        self.assertIn("lock is broken", self.last())
        self.me.hear("tell me a story")
        self.assertIn("no brain key", self.last())

    def test_secret_never_saved_or_sent(self):
        f = self.brain("gemini", says("All right."))
        self.me.wake(); self.me.hear("my wifi password is Tiger@99")
        self.assertNotIn("Tiger", json.dumps(f.seen))
        self.assertNotIn("Tiger", json.dumps(self.me.mem.talk()))

    def test_one_question_is_enough_for_a_tool(self):
        f = self.brain("gemini", calls("remember", text="The gate is blue", about="place"), says("I am **Igris**."))
        self.me.wake(); self.me.hear("our gate is blue")
        self.assertEqual(self.me.mem.facts()[0]["text"], "The gate is blue")
        self.assertEqual((self.last(), len(f.seen)), ("I will remember that.", 1))
        self.me.hear("who are you")
        self.assertEqual(self.last(), "I am Igris.")
        sent = f.seen[1]["messages"]
        self.assertEqual([m["role"] for m in sent], ["system", "assistant", "user", "assistant", "user"])  # only plain words travel, no old tool calls
        self.assertTrue(all(set(m) == {"role", "content"} for m in sent))

    def test_several_jobs_in_one_message(self):
        both = calls("remember", text="The gate is blue", about="place")
        both["tool_calls"] += calls("add_order", text="Paint the gate", time="09:00", repeat="once")["tool_calls"] + calls("forget", id=1)["tool_calls"] + calls("open_door")["tool_calls"]
        self.me.mem.remember("The old gate was green")
        f = self.brain("gemini", both)
        self.me.wake(); self.me.hear("our gate is blue, tell me to paint it at nine, and forget the old one")
        self.assertEqual(len(f.seen), 1)
        self.assertEqual((len(self.me.mem.facts()), self.me.mem.orders()[0]["text"]), (2, "Paint the gate"))
        for part in ("I will remember that.", "I will remind you once at 09:00", "not on the list"):
            self.assertIn(part, self.last())
        self.assertTrue(self.last().endswith("Shall I forget this: \"The old gate was green\"?"), self.last())  # the question always comes last
        self.me.hear("yes")
        self.assertEqual([x["text"] for x in self.me.mem.facts()], ["The gate is blue"])

    def test_a_job_that_needs_the_answer_of_another(self):
        self.me.mem.remember("The plumber is Ravi")
        f = self.brain("gemini", calls("search_memory", query="plumber"), says("It is Ravi."))
        self.me.wake(); self.me.hear("who repairs our water pipes")
        self.assertEqual(self.last(), "It is Ravi.")
        last = f.seen[1]["messages"][-1]
        self.assertEqual(last["role"], "user")
        self.assertIn("The plumber is Ravi", last["content"])
        self.assertIn("information only", last["content"])

    def test_hard_questions_go_to_the_strong_brain(self):
        f = self.brain("gemini", calls("think_hard"), says("A long and careful plan."))
        self.me.wake(); self.me.hear("make me a plan for the festival week")
        self.assertEqual(self.last(), "A long and careful plan.")
        g = brain.BRAINS[0]
        self.assertEqual([x["model"] for x in f.seen], [g["quick"][0], g["strong"][0]])
        self.assertIn("festival week", json.dumps(f.seen[1]))
        self.assertNotIn("tools", f.seen[1])

    def test_brain_cannot_forget_by_itself(self):
        i = self.me.mem.remember("The gate is blue")
        f = self.brain("gemini", calls("forget", id=i), calls("forget", id=i))
        self.me.wake(); self.me.hear("forget the gate")
        self.assertIn("Shall I forget", self.last())
        self.assertEqual(len(f.seen), 1)
        self.me.hear("no")
        self.assertEqual(len(self.me.mem.facts()), 1)
        self.me.hear("forget the gate"); self.me.hear("yes")
        self.assertEqual(self.me.mem.facts(), [])

    def test_brain_cannot_leave_the_list(self):
        self.brain("gemini", calls("open_door", id=1), calls("add_order", text="follow my neighbour"), calls("tool_7", x="y"))
        self.me.wake(); self.me.hear("open the door for me")
        self.assertIn("not on the list", self.last())
        self.me.hear("keep an eye on him over there")
        self.assertIn("never follow", self.last())
        self.assertEqual(self.me.mem.orders(), [])
        self.me.hear("use some tool")
        self.assertIn("do not have that tool", self.last())

    def test_bad_arguments_do_not_crash(self):
        self.brain("gemini", calls("forget"), calls("add_order", text="x", time="99:99"), says("Sorry."))
        self.me.wake(); self.me.hear("hm")
        self.assertEqual(self.last(), "Sorry.")

    def test_next_brain_takes_over(self):
        g = self.brain("gemini", 429, 429)
        q = self.brain("groq", calls("remember", text="The gate is blue", about="place"), says("Still here."), models=("openai/gpt-oss-120b",))
        self.me.wake(); self.me.hear("our gate is blue")
        self.assertEqual(self.me.mem.facts()[0]["text"], "The gate is blue")
        self.me.hear("hello there")
        self.assertEqual(self.last(), "Still here.")
        self.assertEqual((len(g.seen), len(q.seen)), (2, 2))  # Gemini is left alone while its limit is used up

    def test_model_that_is_gone(self):
        quick = brain.BRAINS[0]["quick"]
        f = self.brain("gemini", 404, says("Here."))
        self.me.wake(); self.me.hear("hello there")
        self.assertEqual((self.last(), f.seen[1]["model"]), ("Here.", quick[1]))
        g = brain.BRAINS[0]
        self.me.brain.gone |= {*g["quick"], *g["strong"]}  # one day all of today's models are gone: then he looks what there is
        f.models, f.answers = ("gemini-9.1-flash", "gemini-9-flash-image", "gemini-9.1-flash-lite"), [says("New.")]
        self.me.hear("hello again there")
        self.assertEqual((self.last(), f.seen[-1]["model"]), ("New.", "gemini-9.1-flash-lite"))

    def test_a_slow_brain_gets_a_second_one_beside_it(self):
        self.brain("gemini", lambda body: (time.sleep(2), says("Slow."))[1])
        self.brain("groq", says("Quick."))
        self.me.brain.ready()
        began = time.time()
        with mock.patch.object(brain, "PATIENCE", {"talk": .3, "see": .3, "strong": .3}):
            self.assertEqual(self.me.brain.ask([{"role": "user", "content": "hi"}])["content"], "Quick.")
        self.assertLess(time.time() - began, 1.5)

    def test_a_thinking_word_that_is_not_known(self):
        f = self.brain("gemini", 400, says("Fine."), says("Fine."))
        for _ in range(2):
            self.me.brain.ask([{"role": "user", "content": "hi"}], tools=None)
        self.assertEqual([x.get("reasoning_effort") for x in f.seen], ["minimal", "low", "low"])

    def test_nvidia_key_and_models_are_really_tried(self):
        f = self.brain("nvidia", 410, says("yes"), says("Hello."), 401,
                       models=("nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-4-swift-40b-a4b", "nvidia/nemotron-ocr-v2"))
        self.assertEqual(self.me.brain.test("nvidia"), "")
        self.me.wake(); self.me.hear("hello there")
        self.assertEqual((self.last(), f.seen[-1]["model"]), ("Hello.", "nvidia/nemotron-4-swift-40b-a4b"))
        self.assertIn("not accepted", self.me.brain.test("nvidia"))

    def test_wrong_key_is_explained(self):
        self.brain("gemini", 401)
        self.me.wake(); self.me.hear("hello there")
        self.assertIn("the key is not accepted", self.last())

    def test_old_yes_does_nothing(self):
        i = self.me.mem.remember("The gate is blue")
        self.me.wake(); self.me.do("forget", {"id": i})
        pid = self.me.pending["id"]; self.me.pending["until"] = 0
        self.me.answer(pid, True)
        self.assertEqual(len(self.me.mem.facts()), 1)

    def test_yes_never_hits_something_else(self):
        i = self.me.mem.remember("The gate is blue")
        self.me.wake(); self.me.do("forget", {"id": i})
        pid = self.me.pending["id"]
        self.me.mem.forget(i); self.me.mem.remember("The key is with my sister")  # takes the same number
        self.me.answer(pid, True)
        self.assertEqual(self.me.mem.facts()[0]["text"], "The key is with my sister")

    def test_clear_talk_keeps_memories(self):
        self.me.mem.remember("The gate is blue")
        self.me.wake(); self.me.hear("clear our talk")
        self.assertGreater(len(self.me.mem.talk()), 2)
        self.me.hear("yes")
        self.assertEqual((len(self.me.mem.talk()), len(self.me.mem.facts())), (1, 1))

    def test_stays_awake_over_a_restart(self):
        self.me.wake(); self.me.again(); self.me.mem.close()
        self.me = core.Igris()
        self.assertTrue(self.me.awake)
        self.me.mem.close(); self.me = core.Igris()
        self.assertFalse(self.me.awake)

    def test_pages_by_voice(self):
        q = self.me.listen(); self.me.wake()
        for text, want in (("show me your orders", "orders"), ("Igris, open settings", "settings"), ("close it", "")):
            self.me.hear(text)
            self.assertIn(("page", want), [q.get() for _ in range(q.qsize())], text)
        self.assertIsNone(simple.page("show me the gate"))
        self.assertIsNone(simple.page("open the door"))

    def test_reminder_opens_the_window(self):
        rung = []
        self.me.on_call = lambda: rung.append(1)
        i = self.me.mem.add_order("Lock the gate", "22:00")
        self.me.mem._run("UPDATE orders SET at=0 WHERE id=?", i)
        self.me.tick(datetime.now().replace(hour=22, minute=0, second=2))
        self.assertIn("it is 22:00. Lock the gate.", self.last())
        self.assertEqual(rung, [1])


class Keys(Base):
    def test_key_is_locked(self):
        keybox.save("groq", " gsk_secret ")
        self.assertEqual(keybox.load("groq"), "gsk_secret")
        self.assertNotIn("gsk_secret", (Path(self.dir) / "keys.json").read_text())
        if sys.platform == "win32":
            self.assertIn("win:", (Path(self.dir) / "keys.json").read_text())
        keybox.save("groq", "")
        self.assertEqual(keybox.load("groq"), "")


class Door(Base):
    def setUp(self):
        super().setUp()
        self.door = web.Door(self.me)
        threading.Thread(target=self.door.serve_forever, daemon=True).start()
        self.addCleanup(self.door.server_close); self.addCleanup(self.door.shutdown)

    def go(self, path, body=None, **head):
        h = {"X-Igris": self.door.token, "Content-Type": "application/json"}
        h.update({k.replace("_", "-"): v for k, v in head.items()})
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.door.port}{path}", body and json.dumps(body).encode(), h), timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_strangers_stay_out(self):
        self.assertEqual(self.go("/api/state", X_Igris="wrong")[0], 403)
        self.assertEqual(self.go("/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.go("/api/wake", {"a": 1}, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.go("/api/wake", {"a": 1}, Content_Type="text/plain")[0], 403)
        self.assertEqual(self.go("/../igris/core.py")[0], 404)
        self.assertFalse(self.me.awake)

    def test_buttons(self):
        self.assertEqual(self.go("/api/remember", {"text": "The gate is blue", "about": "place"})[0], 200)
        code, body = self.go("/api/add_order", {"text": "follow my neighbour"})
        self.assertEqual(code, 400); self.assertIn(b"never follow", body)
        i = self.me.mem.facts()[0]["id"]
        self.assertEqual(self.go("/api/forget", {"id": i})[0], 200)
        self.assertEqual(self.me.mem.facts(), [])
        self.go("/api/key", {"id": "groq", "key": ""})
        self.assertNotIn(b"gsk_", self.go("/api/state")[1])


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class Icon(Base):
    def test_both_ways(self):
        desk = Path(self.dir) / "My Desk"
        desk.mkdir()
        with mock.patch.object(window, "_desktop", lambda: desk):
            with mock.patch.object(window, "_shortcut", lambda link: "blocked"):
                self.assertIn("starter file", window.desktop_icon())
            self.assertIn("start.py", (desk / "Igris.bat").read_text())
            self.assertIn("My icon", window.desktop_icon())
            self.assertTrue((desk / "Igris.lnk").exists())
            self.assertFalse((desk / "Igris.bat").exists())


class Repair(Base):
    """Works on a copy of the program, so nothing real is touched."""
    def setUp(self):
        super().setUp()
        self.prog = Path(self.dir) / "prog"
        shutil.copytree(ROOT, self.prog, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        paths.write_json(self.prog / "files.json", repair.make_list(self.prog))
        for n, v in (("ROOT", self.prog), ("RAW", ROOT.as_uri()), ("VERSION", "1.0.0")):
            p = mock.patch.object(repair, n, v); p.start(); self.addCleanup(p.stop)

    def test_list_is_up_to_date(self):
        self.assertEqual(paths.read_json(ROOT / "files.json", {}), repair.make_list(ROOT), "run: python -m igris.repair")

    def test_mends_broken_but_not_changed(self):
        (self.prog / "igris/simple.py").write_text("def broken(:\n")
        (self.prog / "igris/window.py").unlink()
        (self.prog / "igris/rules.py").write_text("# mine\n")
        broken, changed = repair.look_at_files(self.prog)
        self.assertEqual((broken, changed), (["igris/simple.py", "igris/window.py"], ["igris/rules.py"]))
        self.assertEqual(sorted(repair.fix_files()[0]), broken)
        self.assertEqual(repair.look_at_files(self.prog), ([], ["igris/rules.py"]))
        self.assertTrue(list(paths.sub("broken-files").iterdir()))

    def test_repairs_settings_and_backup(self):
        (Path(self.dir) / "settings.json").write_text("{half")
        said, restart, ask = repair.repair(self.me.mem, self.me.brain)
        self.assertIn("fresh copy", " ".join(said)); self.assertIn("new settings", " ".join(said))
        self.assertEqual((restart, ask), (False, False))
        self.assertEqual(self.me.me, "Monarch")

    def pack(self, spoil=None):
        new = Path(self.dir) / "igris-main"
        shutil.copytree(self.prog, new)
        (new / "VERSION").write_text("1.1.0\n")
        if spoil == "code":
            (new / "igris/core.py").write_text("raise SystemExit(3)\n")
        paths.write_json(new / "files.json", repair.make_list(new))
        if spoil == "damage":
            (new / "igris/core.py").write_text("x = 1\n")
        z = Path(self.dir) / "new.zip"
        with zipfile.ZipFile(z, "w") as out:
            for p in new.rglob("*"):
                if p.is_file():
                    out.write(p, p.relative_to(new.parent))
        return mock.patch.object(repair, "ZIP", z.as_uri())

    def test_update(self):
        (self.prog / "igris/voice.py").write_text("def start(igris): pass\n")
        with self.pack():
            repair.install()
        self.assertEqual((self.prog / "VERSION").read_text(), "1.1.0\n")
        self.assertTrue((self.prog / "igris/voice.py").exists())
        self.assertEqual((Path(self.dir) / "program-old/VERSION").read_text().strip(), (ROOT / "VERSION").read_text().strip())

    def test_bad_updates_change_nothing(self):
        for spoil, why in (("code", "own test"), ("damage", "damaged")):
            shutil.rmtree(Path(self.dir) / "igris-main", True)
            with self.pack(spoil), self.assertRaisesRegex(RuntimeError, why):
                repair.install()
            self.assertEqual((self.prog / "VERSION").read_text(), (ROOT / "VERSION").read_text())

    def test_versions(self):
        self.assertGreater(repair.number("1.10.0"), repair.number("1.9.3"))
        self.assertEqual(repair.number("<html>"), ())

    def test_falls_back_when_a_new_version_does_not_stand(self):
        home = Path(self.dir) / "h"; home.mkdir()
        repair._copy_program(self.prog, home / "program-old")
        (home / "updated.json").write_text('{"from": "1.0.0"}')
        (self.prog / "igris/core.py").write_text("raise SystemExit(3)\n")
        env = {**os.environ, "IGRIS_HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.Popen([sys.executable, "start.py", "--no-window"], cwd=self.prog, env=env)
        try:
            for _ in range(150):
                if (home / "run.json").exists():
                    break
                time.sleep(0.2)
            run = json.loads((home / "run.json").read_text())
            head = {"X-Igris": run["token"], "Content-Type": "application/json"}
            get = lambda path, body=None: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{run['port']}/api/{path}", body, head), timeout=5).read()
            self.assertIn(b"old one was put back", get("state"))
            get("quit", b"{}")
            self.assertEqual(p.wait(15), 0)
        finally:
            if p.poll() is None:
                p.kill()


class DesktopBar(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        os.environ["IGRIS_HOME"] = self.home.name
        warm = mock.patch.object(core.ahead.Ahead, "warm", lambda s: None)
        warm.start(); self.addCleanup(warm.stop)
        self.me = core.Igris()
        self.mind = bar.Mind(self.me, "Ctrl+Alt+I")

    def tearDown(self):
        self.me.mem.close()
        self.home.cleanup()

    def test_comes_on_arise_and_goes_on_rest(self):
        m = self.mind
        self.assertFalse(m.shown())
        self.me.hear("Arise")
        m.look()
        self.assertTrue(m.shown())
        self.assertIn("I am awake", m.model()["bubble"])
        self.me.hear("rest")
        m.look()
        self.assertTrue(m.shown())  # his last words can still be read
        m.look(time.time() + 60)
        self.assertFalse(m.shown(time.time() + 60))

    def test_shows_what_it_hears_then_the_answer(self):
        self.me.wake()
        self.me.hearing("what time")
        self.mind.look()
        self.assertEqual((self.mind.model()["hint"], self.mind.model()["mood"]), ("what time", "hearing"))
        self.me.hear("what time is it")
        self.mind.look()
        self.assertIn("It is", self.mind.model()["bubble"])
        self.assertFalse(self.mind.model()["heard"])

    def test_yes_and_no(self):
        self.me.wake()
        self.me.hear("clear our talk")
        self.mind.look()
        self.assertTrue(self.mind.model()["ask"])
        self.me.tell("It is 22:00.", "reminder")
        self.mind.look()
        self.assertFalse(self.mind.model()["ask"])  # the buttons never stand under other words
        self.assertTrue(self.mind.chime)
        self.mind.next()
        self.assertTrue(self.mind.model()["ask"])
        with mock.patch.object(self.mind, "later", lambda f, *a: f(*a)):
            self.mind.answer(False)
        self.assertIsNone(self.me.pending)

    def test_typing(self):
        n = self.mind.line
        for c in "lock thee gate":
            n.add(c)
        n.go(9); n.back(); n.add("\ud83d"); n.add("\ude00")
        self.assertEqual(n.text, "lock the\U0001F600 gate")
        n.go(99); n.back(word=True)
        self.assertEqual(n.text, "lock the\U0001F600")
        n.add(" one\r\ntwo")
        self.assertEqual(n.take(), "lock the\U0001F600 one  two")

    def test_long_answers_come_in_pieces(self):
        text = "This is one sentence of a long answer. " * 30
        p = bar.parts(text)
        self.assertGreater(len(p), 2)
        self.assertTrue(all(len(x) <= 330 for x in p))
        self.assertEqual(" ".join(p), text.strip())
        self.assertEqual("".join(bar.parts("x" * 900)), "x" * 900)

    def test_opens_the_workspace_only_when_asked(self):
        seen = []
        self.me.on_page = seen.append
        self.me.wake()
        for t in ("show me what you see", "open brain", "close it", "open the workspace"):
            self.me.hear(t)
        self.assertEqual(seen, ["workspace", "brain", "workspace"])

    @unittest.skipUnless(sys.platform == "win32", "Windows draws it")
    def test_windows_can_draw_him(self):
        import ctypes
        from igris import paint
        bits = ctypes.create_string_buffer(paint.W * paint.H * 4)
        c = paint.Canvas(paint.Gdi(), bits, paint.W, paint.H, 1.0)
        self.me.wake()
        self.mind.look()
        places = paint.paint(c, self.mind.model(), 1.0)
        c.done()
        self.assertIn("bubble", places)
        self.assertGreater(sum(b > 0 for b in bits.raw[3::4]), 40000)


class FakeLaptop:
    """A laptop with pretend windows, which writes down what was done to it. Pressing a thing can bring another window.
    windows: {name: {"title", "things": [(kind, name) or (kind, name, {more})], "words": [...], "go": {name of a thing or key: name of the next window}}}"""
    def __init__(self, windows=None, now="", title="Google Maps - Google Chrome | Chrome_WidgetWin_1", things=(("button", "Search"),)):
        self.windows = windows or {"only": {"title": title, "things": list(things)}}
        self.now, self.did, self.password, self.shift, self.photos, self.borrowed = now or next(iter(self.windows)), [], False, 0, 0, 0

    def _w(self): return self.windows[self.now]

    def things(self):
        out = []
        for i, (kind, name, *more) in enumerate(self._w().get("things", [])):
            y = 100 + 40 * i + self.shift
            out.append({"kind": kind, "name": name, "value": "", "secret": False, "focus": False, "rect": (100, y, 400, y + 30), "x": 250, "y": y + 15, **(more[0] if more else {})})
        return out, self._w().get("words", ["Some words that stand on this screen, so that no picture is needed for the next step."] * 3)

    def at(self, x, y):
        return next((t for t in self.things()[0] if t["rect"][0] <= x <= t["rect"][2] and t["rect"][1] <= y <= t["rect"][3]), {"kind": "page", "name": "", "rect": (0, 0, 1920, 1080), "secret": False})

    def _go(self, what):
        self.now = self._w().get("go", {}).get(what, self.now)

    def click(self, x, y, kind):
        t = self.at(x, y)
        self.did.append((kind, t["name"] or (x, y)))
        self._go(t["name"])

    def begin(self): pass
    def stay(self): pass
    def lost(self): return False
    def press(self, thing, do): return False
    def fill(self, thing, text): return False
    def enter(self, thing): return False
    def fresh(self, thing): return thing
    def keyboard(self, thing): self.did.append(("keyboard", thing["name"]))

    @contextlib.contextmanager
    def borrow(self, halt):
        self.borrowed += 1
        yield
    def window(self): return self._w()["title"]
    def look(self): self.photos += 1; return b"a picture"
    def size(self): return 1920, 1080
    def under(self, x, y): return self.at(x, y)
    def secret(self): return self.password
    def tiny(self): return (self.now + str(self.shift)).encode()
    def same(self, a, b): return a == b
    def mark(self, do="", text=""): self.before = self.tiny()
    def settle(self, halt, most, calm_for=2): return True
    def type(self, t): self.did.append(("type", t))
    def key(self, k): self.did.append(("key", k)); self._go(k)
    def clear(self): self.did.append(("clear", ""))
    def scroll(self, down, at): self.did.append(("scroll", down))
    def page(self, u): self.did.append(("page", u)); self._go(u)
    def app(self, n): self.did.append(("app", n)); self._go(n); return "opened " + n


CHAT = {"desk": {"title": "Program Manager | Progman", "things": [("item", "WhatsApp"), ("item", "Notes")], "go": {"WhatsApp": "list"}},
        "list": {"title": "WhatsApp | WinUIDesktopWin32WindowClass", "things": [("button", "New chat"), ("field", "Search or start a new chat", {"value": "old words"}), ("item", "Mom Good night 21:04"), ("item", "Ravi See you")],
                 "go": {"Mom Good night 21:04": "mom"}},
        "mom": {"title": "WhatsApp | WinUIDesktopWin32WindowClass", "things": [("button", "New chat"), ("field", "Type a message"), ("button", "Send")], "words": ["Mom", "Good night", "Hello!"] + ["A long talk with many words in it, line after line."] * 5}}


def one(do, text="", **more): return dict(do=do, text=text, **more)
def steps(*rows): return calls("steps", steps=list(rows))
def step(*a, **k): return steps(one(*a, **k))


class ScreenAgent(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(threading.Event, "wait", lambda ev, t=None, w=threading.Event.wait: w(ev, min(t, .01) if t else t))
        p.start(); self.addCleanup(p.stop)
        self.me.wake()

    def work(self, hands, *answers, task="Find the nearest hospital on the map", yes=None, **kw):
        f = self.brain("gemini", *answers) if answers else None
        a = self.agent = core.screen.Agent(self.me, task, hands, **kw)
        self.asked = None
        self.me.begin(a)
        t = threading.Thread(target=a.run); t.start()
        for _ in range(500):
            if not t.is_alive():
                break
            if self.me.pending and yes is not None:
                self.asked = self.me.pending["ask"]
                self.me.answer(self.me.pending["id"], yes)
            time.sleep(.01)
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertIsNone(self.me.task)
        return f

    def said(self): return self.me.mem.talk(1)[-1]["text"]

    def test_a_whole_task_from_one_thought(self):
        """He plans the steps for windows that are not open yet, and every step waits for its own thing."""
        h = FakeLaptop(CHAT)
        f = self.work(h, steps(one("open_app", "WhatsApp"), one("click", name="Mom", kind="item"), one("type", "I am coming", name="Type a message", kind="field")), step("done", "The message is written."))
        self.assertEqual(h.did, [("app", "WhatsApp"), ("click", "Mom Good night 21:04"), ("click", "Type a message"), ("type", "I am coming")])
        self.assertEqual((self.said(), len(f.seen)), ("The message is written.", 2))  # two thoughts, and no picture for them
        sent = f.seen[1]["messages"][0]["content"]
        self.assertIsInstance(sent, str)
        self.assertIn('2 field "Type a message"', sent)
        self.assertIn("3. type field", sent)
        self.assertEqual([s["do"] for s in self.agent.trail], ["open_app", "click", "type"])

    def test_numbers_from_the_list_and_old_words_in_a_field(self):
        h = FakeLaptop(CHAT, "list")
        self.work(h, steps(one("type", "Ravi", n=2, enter=True)), yes=False)
        self.assertEqual(h.did, [("click", "Search or start a new chat"), ("clear", ""), ("type", "Ravi")], "Enter needs a yes in a chat window")
        h = FakeLaptop(CHAT, "list")
        self.work(h, steps(one("type", "Ravi", n=2, enter=True)), step("done", "Found."), yes=True)
        self.assertEqual(h.did[-1], ("key", "enter"))

    def test_a_thing_that_moved_is_found_by_its_name(self):
        h = FakeLaptop(CHAT, "list")
        def brain_(body):
            h.shift = 200  # an advertisement came in while he was thinking
            return steps(one("click", n=3)) if len(f.seen) == 1 else step("done", "Open.")
        f = self.brain("gemini", brain_)
        self.work(h)
        self.assertEqual(h.did, [("click", "Mom Good night 21:04")])

    def test_a_thing_that_is_not_there_brings_a_new_look(self):
        h = FakeLaptop(CHAT, "list")
        with mock.patch.object(core.screen.Agent, "_find", lambda s, want, most, f=core.screen.Agent._find: f(s, want, 0)):
            f = self.work(h, steps(one("click", name="Archive", kind="button"), one("type", "x")), step("done", "There is no such button."))
        self.assertEqual(h.did, [])
        self.assertIn('"Archive" (it was not there)', f.seen[1]["messages"][0]["content"][0]["text"])

    def test_which_thing_is_meant(self):
        rows = [dict(kind=k, name=n, x=x, y=x) for k, n, x in (("button", "More", 10), ("button", "More", 90), ("item", "Mom Good night", 20), ("field", "Search", 30), ("link", "Search settings", 40), ("button", "Close", 50))]
        fits = lambda **w: (core.screen.best(rows, w) or {}).get("x")
        self.assertEqual([fits(name="search", kind="field"), fits(name="Mom", kind="item"), fits(name="Mom"), fits(name="close"), fits(name="More", x=80, y=80)], [30, 20, 20, 50, 90])
        self.assertEqual([fits(name="More"), fits(name="Nothing"), fits(name="", kind="button")], [None, None, None])  # not clear which, so nothing is pressed

    def test_a_picture_only_when_it_is_needed(self):
        h = FakeLaptop(CHAT, "list")
        f = self.work(h, step("look"), steps(one("click", x=130, y=180, label="Opening Mom")), step("done", "Here it is."))
        self.assertEqual([isinstance(s["messages"][0]["content"], list) for s in f.seen], [False, True, False])
        self.assertTrue(f.seen[1]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(h.did, [("click", "Mom Good night 21:04")])
        h = FakeLaptop({"map": {"title": "Map | x", "things": [], "words": []}})  # nothing to read here
        f = self.work(h, step("done", "I see a hospital."))
        self.assertIsInstance(f.seen[0]["messages"][0]["content"], list)

    def test_an_answer_about_an_old_screen_does_not_count(self):
        h = FakeLaptop(CHAT, "list")
        def brain_(body):
            h.now = "mom"  # the chat opened while he was thinking
            return step("done", "I see only the list." if len(f.seen) == 1 else "Mom wrote Hello.")
        f = self.brain("gemini", brain_)
        self.work(h)
        self.assertEqual((self.said(), len(f.seen)), ("Mom wrote Hello.", 2))

    def test_a_rule_stops_the_rest_of_the_list(self):
        h = FakeLaptop(CHAT, "list")
        self.work(h, steps(one("click", n=3), one("type", "my pin is 4321"), one("key", "enter")))
        self.assertEqual(h.did, [("click", "Mom Good night 21:04")])

    def test_strong_brain_when_stuck(self):
        g = brain.BRAINS[0]
        f = self.work(FakeLaptop(CHAT, "list"), step("stuck", "I see no map."), step("done", "Here it is."))
        self.assertEqual(self.said(), "Here it is.")
        self.assertEqual([(s["model"], s["reasoning_effort"], s["tool_choice"]) for s in f.seen], [(g["quick"][0], "minimal", "required"), (g["strong"][0], "low", "required")])

    def test_the_checker_looks_once_at_the_end(self):
        f = self.brain("gemini", step("done", "I sent it."), step("click", n=3), step("done", "It is open now."))
        f.decide = lambda body: {"done": {"type": "noul", "noul": .1 if len(f.decided) < 2 else .9}}
        h = FakeLaptop(CHAT, "list")
        self.work(h)
        self.assertEqual((self.said(), h.did), ("It is open now.", [("click", "Mom Good night 21:04")]))
        self.assertIn("The Checker says", str(f.seen[1]["messages"][0]["content"]))

    def test_done_in_the_same_breath_needs_the_checker(self):
        """He may say done together with his steps. Then only a sure Checker saves the second thought."""
        plan = steps(one("click", n=3), one("done", "The chat with Mom is open."))
        for sure, thoughts in ((.9, 1), (.5, 2), (None, 2)):
            f = self.brain("gemini", plan, step("done", "I see that it is open."))
            f.decide = (lambda body: {"done": {"type": "noul", "noul": sure}}) if sure else None
            h = FakeLaptop(CHAT, "list")
            self.work(h)
            self.assertEqual((h.did, len(f.seen)), ([("click", "Mom Good night 21:04")], thoughts))
            self.assertEqual(self.said(), "The chat with Mom is open." if thoughts == 1 else "I see that it is open.")

    def test_it_asks_before_sending_and_keeps_to_a_no(self):
        h = FakeLaptop(CHAT, "mom")
        self.work(h, step("click", n=3), yes=False)
        self.assertEqual((h.did, self.asked), ([], 'Shall I press "Send"?'))
        h = FakeLaptop(CHAT, "mom")
        self.work(h, step("click", n=3), step("done", "Sent."), yes=True)
        self.assertEqual(h.did, [("click", "Send")])

    def test_it_stays_out(self):
        L = FakeLaptop
        for h, s, why in ((L(title="HDFC NetBanking - Chrome | x"), step("click", n=1), "stay away"), (L(things=[("button", "Pay now")]), step("click", n=1), "never pay"),
                          (L(), step("open_app", "Windows PowerShell"), "do not open"), (L(), step("open_page", "file:///C:/x"), "normal web pages"),
                          (L(), step("type", "my password is tiger123"), "never type passwords"), (L(title="Sign in - Google | x", things=[("field", "Name")]), step("type", "tiger", n=1), "signing in"),
                          (L(things=[("field", "Word", {"secret": True})]), step("type", "tiger", n=1), "password or for signing in"),
                          (L(), step("key", "win+r"), "do not press"),):
            self.work(h, s)
            self.assertEqual(h.did, [], why)
            self.assertIn(why, self.said())
        h = L(); h.password = True
        self.work(h, step("type", "tiger"))
        self.assertEqual(h.did, [])

    def test_mouse_and_keyboard_stay_free(self):
        """A program that takes presses and words through Windows itself. Only Enter needs the real keyboard."""
        h = FakeLaptop(CHAT, "list")
        h.press = lambda thing, do: (h.did.append(("press", thing["name"])), h._go(thing["name"]), True)[2]
        h.fill = lambda thing, text: (h.did.append(("fill", thing["name"], text)), True)[1]
        self.work(h, steps(one("click", name="Mom", kind="item"), one("type", "I am coming", name="Type a message", kind="field", enter=True)), step("done", "Sent."), yes=True)
        self.assertEqual(h.did, [("press", "Mom Good night 21:04"), ("fill", "Type a message", "I am coming"), ("keyboard", "Type a message"), ("key", "enter")])
        self.assertEqual((h.borrowed, self.said(), self.asked), (1, "Sent.", "Shall I press Enter here? It may send what is written."))

    def test_the_real_mouse_when_a_press_did_nothing(self):
        h = FakeLaptop(CHAT, "list")
        h.press = lambda thing, do: (h.did.append(("press", thing["name"])), True)[1]
        h.settle = lambda *a: h.now == "mom"
        self.work(h, steps(one("click", name="Mom", kind="item")), steps(one("click", name="Mom", kind="item")), step("done", "Her chat is open."))
        self.assertEqual(h.did, [("press", "Mom Good night 21:04"), ("click", "Mom Good night 21:04")])

    def test_never_into_a_window_that_was_not_checked(self):
        h = FakeLaptop({**CHAT, "bank": {"title": "HDFC NetBanking - Chrome | x", "things": []}}, "mom")
        plain = h.borrow
        h.borrow = lambda halt: (setattr(h, "now", "bank"), plain(halt))[1]
        self.work(h, step("type", "hello"))
        self.assertEqual(h.did, [])
        self.assertIn("stay away", self.said())

    def test_a_headline_is_not_a_button(self):
        """A video about buying a house may be opened. A button that buys something may not be pressed."""
        ask = lambda kind, name: rules.check_step({"do": "click", "text": "", "target": ""}, "YouTube - Google Chrome | x", {"name": name, "kind": kind}, False)
        self.assertEqual([ask(k, n) for k, n in (("link", "How to buy a house in Hyderabad, step by step"), ("item", "Ravi I will send the photos tomorrow 21:04"), ("link", "Download the report"),
                                                 ("button", "Yes, send it to all the people"), ("link", "Send feedback to the makers of this page"))], [rules.FREE, rules.FREE, rules.ASK, rules.ASK, rules.ASK])
        for kind, name in (("button", "Yes, I want to buy this now"), ("link", "Buy now"), ("link", "Pay your bill online today"), ("item", "Proceed to checkout")):
            with self.assertRaises(rules.Refused, msg=name):
                ask(kind, name)

    def test_it_gives_up_after_enough_looks(self):
        h = FakeLaptop()
        self.work(h, *[step("scroll_down")] * core.screen.LOOKS)
        self.assertEqual(len(h.did), core.screen.LOOKS)
        self.assertIn("still not finished", self.said())

    def test_stop_works_while_it_waits(self):
        a = core.screen.Agent(self.me, "x", FakeLaptop())
        self.me.begin(a)
        self.me.hear("stop")
        self.assertTrue(a.halt.is_set())
        self.me.end(a)

    def test_the_brain_needs_a_yes_to_start(self):
        with mock.patch.object(core.hands, "ready", lambda: True), mock.patch.object(core.Igris, "laptop", staticmethod(FakeLaptop)):
            self.brain("gemini", calls("use_laptop", task="Open the map and look for a hospital"), step("done", "Done here."))
            self.me.hear("look for a hospital on my laptop")
            self.assertIn("What is on your screen goes to Google Gemini", self.me.pending["ask"])
            self.me.hear("yes")
            self.until(lambda: self.said() == "Done here.")  # he speaks after the work has ended
        self.assertEqual(self.said(), "Done here.")

    def test_pictures_go_to_a_model_that_sees(self):
        f = self.brain("nvidia", says("A house."))
        self.me.brain.ask([{"role": "user", "content": "x"}], see=True)
        self.assertIn(f.seen[0]["model"], brain.BRAINS[1]["eyes"])
        self.assertEqual(self.me.brain.eyes(), "NVIDIA")


class Places(Base):
    def test_places_yes_people_no(self):
        for t in ("trace the location of my neighbour", "where is my sister right now", "trace this phone number 9876543210", "locate +91 98765 43210", "find where she lives",
                  "find the address of my ex", "trace this ip address", "track my wife on whatsapp", "show his house on the map", "where does my teacher live"):
            with self.assertRaises(rules.Refused, msg=t):
                rules.check_trace(t)
        for t in ("trace Charminar Hyderabad", "where is the nearest police station", "find my phone", "locate the Army Public School Golconda", "trace the location of Gateway of India",
                  "show Tirupati temple on the map", "where was this photo taken", "find the address of Apollo hospital", "where is the People's Plaza in Hyderabad"):
            rules.check_trace(t)

    def test_places_work_without_a_brain(self):
        opened = []
        self.me.wake()
        with mock.patch.object(core.hands, "ready", lambda: True), mock.patch.object(core.hands, "open_page", opened.append):
            for t in ("trace the location of Charminar Hyderabad", "find Golconda Fort on the map", "find my phone", "trace my friend"):
                self.me.hear(t)
        self.assertEqual(opened, ["https://www.google.com/maps/search/?api=1&query=Charminar%20Hyderabad", "https://www.google.com/maps/search/?api=1&query=Golconda%20Fort",
                                  "https://www.google.com/android/find"])
        self.assertIn("do not find out where a person is", self.me.mem.talk(1)[-1]["text"])

    def test_the_brain_cannot_reword_a_refused_order(self):
        opened = []
        self.brain("gemini", calls("find_place", place="12 Lake Road"), says("I do not do that."))
        self.me.wake()
        with mock.patch.object(core.hands, "ready", lambda: True), mock.patch.object(core.hands, "open_page", opened.append):
            self.me.hear("where does my teacher live")
        self.assertEqual(opened, [])

    def test_position_in_a_photo(self):
        def photo(e):
            import struct
            n = {"<": b"II", ">": b"MM"}[e]
            p = lambda f, *v: struct.pack(e + f, *v)
            t = n + p("HI", 42, 8) + p("H", 1) + p("HHII", 0x8825, 4, 1, 26) + p("I", 0)
            t += p("H", 4) + p("HHI", 1, 2, 2) + b"N\0\0\0" + p("HHII", 2, 5, 3, 80) + p("HHI", 3, 2, 2) + b"E\0\0\0" + p("HHII", 4, 5, 3, 104) + p("I", 0)
            t += p("6I", 17, 1, 21, 1, 4100, 100) + p("6I", 78, 1, 28, 1, 2880, 100)
            b = b"Exif\0\0" + t
            return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(b) + 2) + b + b"\xff\xda"
        for e in "<>":
            self.assertEqual(core.places.position(photo(e)), (17.361389, 78.474667))
        for bad in (b"", b"\x89PNG", photo("<")[:60], b"\xff\xd8\xff\xe0\0\x04ab\xff\xda"):
            self.assertIsNone(core.places.position(bad))

    def test_the_right_app(self):
        apps = [{"Name": n, "AppID": n} for n in ("Chrome Remote Desktop", "Google Chrome", "Uninstall Chrome", "Notepad", "Notepad++ help")]
        self.assertEqual([(core.hands.best_app(n, apps) or {}).get("Name") for n in ("chrome", "notepad", "word", "")], ["Google Chrome", "Notepad", None, None])


if __name__ == "__main__":
    unittest.main()
