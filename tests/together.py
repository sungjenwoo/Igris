"""Igris and a person use the same real Windows desktop at the same time. The person types and moves the mouse in one window,
Igris works in others behind it. Nobody may disturb the other. Only the brain is pretended."""
import contextlib
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
os.environ["IGRIS_HOME"] = tempfile.mkdtemp()
import ctypes  # noqa: E402

import test_igris as t  # noqa: E402
from igris import bar, core, hands, hidden  # noqa: E402
from igris.team import screen  # noqa: E402

FORM = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$f=New-Object Windows.Forms.Form; $f.Text='TITLE'; $f.StartPosition='Manual'; $f.Location='X,60'; $f.Size='W,400'
$a=New-Object Windows.Forms.TextBox; $a.Location='20,20'; $a.Width=300; $a.AccessibleName='FIELD'; $a.Tag='OUT'; $a.Add_TextChanged({ [IO.File]::WriteAllText($args[0].Tag,$args[0].Text) })
$a.Add_KeyDown({ if($args[1].KeyCode -eq 'Enter'){ [IO.File]::WriteAllText('OUT.enter','x') } }); $b=New-Object Windows.Forms.Button; $b.Text='Show'; $b.Location='20,120'; $b.Size='120,40'; $b.Add_Click({ [IO.File]::AppendAllText('OUT.pressed','x') })
$f.Controls.AddRange(@($a,$b)); [void]$f.ShowDialog()
"""
PAGE = b"""<!DOCTYPE html><title>Shop of the test</title><h1>Shop</h1><input aria-label="Search the shop" onkeydown="if(event.key=='Enter')document.getElementById('r').innerHTML='<a href=#red>Red lamp for the garden</a>'">
<button onclick="document.getElementById('r').innerHTML='<p>The blue lamp costs 40</p>'">Show the blue one</button><p id=r>Nothing was searched yet.</p><p>Words about lamps.</p>"""
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="   %(asctime)s %(message)s")
U = ctypes.WinDLL("user32")
U.FindWindowW.restype = U.GetForegroundWindow.restype = ctypes.c_void_p
hands._aware()
folder, bad = Path(tempfile.mkdtemp()), []
mine, theirs = folder / "igris.txt", folder / "person.txt"


def check(what, ok):
    print(("ok: " if ok else "not ok: ") + what, flush=True)
    if not ok:
        bad.append(what)


def form(title, field, x, wide, out):
    p = subprocess.Popen(["powershell", "-NoProfile", "-Command", FORM.replace("TITLE", title).replace("FIELD", field).replace("X,60", f"{x},60").replace("W,400", f"{wide},400").replace("OUT", str(out))])
    while not U.FindWindowW(None, title):
        time.sleep(.1)
    time.sleep(1)
    return p


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)


class Person(threading.Thread):
    """Writes words with short pauses, as people do, and moves the mouse over his own window all the time."""
    WORDS = "my own letter goes on while the other one works here ".split()

    def __init__(self):
        super().__init__(daemon=True)
        self.end, self.typed, self.fronts, self.jumps, self.at = threading.Event(), "", [], [], None

    def run(self):
        k = 0
        while not self.end.is_set():
            for c in self.WORDS[k % len(self.WORDS)] + " ":
                code = 0x20 if c == " " else ord(c.upper())
                U.keybd_event(code, 0, 0, 0)
                U.keybd_event(code, 0, 2, 0)
                self.typed += c
                self.fronts.append(U.GetForegroundWindow())
                for _ in range(3):
                    U.mouse_event(1, 6 if k % 2 else -6, 2 if k % 2 else -2, 0, 0)
                    time.sleep(.03)
            k += 1
            time.sleep(.45)


me = core.Igris()
me.wake()
assert bar.start(me, lambda page: None), "no bar"
borrowed = []
real = hands.Hands.borrow


@contextlib.contextmanager
def counted(self, halt):
    began = time.time()
    with real(self, halt):
        yield
    borrowed.append(round(time.time() - began, 2))


hands.Hands.borrow = counted
os.environ["GEMINI_API_KEY"] = "test"


def together(name, *steps, first=None):
    """Igris begins in the window `first`, then the person goes on with his own work, and both are busy."""
    me.brain.__init__()
    f = t.Fake(steps)
    os.environ["IGRIS_GEMINI_URL"] = f.url
    borrowed.clear()
    h = hands.Hands()
    if first:
        h._front(first)
        time.sleep(.5)
    a = screen.Agent(me, "test", h)
    real_stay = h.stay
    h.stay = lambda: (real_stay(), h._front(own), time.sleep(.4), person.start())
    theirs.unlink(missing_ok=True)
    person = Person()
    U.SendMessageW(ctypes.c_void_p(U.FindWindowExW(ctypes.c_void_p(own), None, None, None)), 12, 0, "")
    began = time.time()
    a.start()
    while me.task and time.time() - began < 40:
        time.sleep(.02)
    took = time.time() - began
    time.sleep(.3)
    person.end.set()
    person.join()
    time.sleep(.5)
    f.shutdown()
    got = theirs.read_text(encoding="utf-8") if theirs.exists() else ""
    away = sum(x != own for x in person.fronts)
    print(f"   {name}: {took:.1f} s, borrowed {borrowed}, the person wrote {person.typed!r}, there is {got!r}, {away} of {len(person.fronts)} letters met another window in front", flush=True)
    rest = iter(person.typed.strip())
    lost = len(person.typed.strip()) - len(got.strip())
    check(f"{name}: the person's words are there, {lost} letters went into another window", all(c in rest for c in got.strip()) and lost <= len(borrowed) + ("opens" in name))  # Windows itself puts a program that starts in front for a moment
    check(f"{name}: the person's window is in front at the end", U.GetForegroundWindow() == own)
    return me.mem.talk(1)[-1]["text"], h


server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
threading.Thread(target=server.serve_forever, daemon=True).start()
p1 = form("Igris works here", "Words", 200, 400, mine)
subprocess.Popen([hidden.browser(), "--no-first-run", "--no-default-browser-check", f"http://127.0.0.1:{server.server_address[1]}/"])
h = hands.Hands()
h.begin()
for _ in range(60):
    time.sleep(.5)
    if "Shop of the test" in h.window() and any(x["name"] == "Search the shop" for x in h.things()[0]):
        break
browser = U.GetForegroundWindow()
p2 = form("My own letter", "Letter", 100, 800, theirs)  # it covers the first window
own = U.FindWindowW(None, "My own letter")
field = lambda name: dict(name=name, kind="field")
button = lambda name: dict(name=name, kind="button")

said, _ = together("a program behind", t.steps(t.one("type", "Golconda Fort", **field("Words")), t.one("click", **button("Show")), t.one("type", "Charminar", enter=True, **field("Words")), t.one("click", **button("Show"))), t.step("done", "written"), first=U.FindWindowW(None, "Igris works here"))
check("a program behind: he did his work: " + said, said == "written" and mine.read_text(encoding="utf-8") == "Charminar" and Path(f"{mine}.pressed").read_text() == "xx" and Path(f"{mine}.enter").exists())
check("a program behind: without the real mouse and keyboard", not borrowed)

said, h = together("a page behind", t.steps(t.one("click", **button("Show the blue one"))), t.steps(t.one("type", "lamp", enter=True, **field("Search the shop")), t.one("click", name="Red lamp", kind="link")), t.step("done", "found"), first=browser)
things, words = h.things()
check(f"a page behind: he did his work: {said}, {[x['value'] for x in things if x['kind'] == 'field']}", said == "found" and any("#red" in x["value"] for x in things))
check("a page behind: only Enter needed the real keyboard", len(borrowed) == 1)

said, h = together("a program that he opens", t.steps(t.one("open_app", "Notepad")), t.steps(t.one("type", "milk, rice, tea", **field(""))), t.step("done", "list"))
check("a program that he opens: without the real mouse and keyboard", not borrowed)
check("a program that he opens: " + h.window(), "notepad" in h.window().lower())
things, words = h.things()
check(f"a program that he opens: the list is there: {[x['value'] for x in things if x['kind'] == 'field']}", any("milk, rice, tea" in x["value"] for x in things))
for p in (p1, p2):
    p.kill()
me.close()
time.sleep(.5)
raise SystemExit(f"{len(bad)} things were not right" if bad else 0)
