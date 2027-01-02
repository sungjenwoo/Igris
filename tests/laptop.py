"""The screen agent on a real Windows desktop: real screen, mouse, keyboard, windows and bar. Only the brain is pretended.
With a folder as argument it also saves pictures there."""
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ["IGRIS_HOME"] = tempfile.mkdtemp()
import ctypes  # noqa: E402
import ctypes.wintypes  # noqa: E402

import test_igris as t  # noqa: E402
from igris import bar, core, hands, hidden  # noqa: E402
from igris.team import screen  # noqa: E402

FORM = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$f=New-Object Windows.Forms.Form; $f.Text='Igris test'; $f.StartPosition='Manual'; $f.Location='100,60'; $f.Size='500,260'; $f.TopMost=$true
$a=New-Object Windows.Forms.TextBox; $a.Location='20,20'; $a.Width=400; $a.Add_TextChanged({ [IO.File]::WriteAllText($args[0].Tag,$args[0].Text) }); $a.Tag='OUT'; $a.AccessibleName='Words'
$p=New-Object Windows.Forms.TextBox; $p.Location='20,70'; $p.Width=400; $p.UseSystemPasswordChar=$true; $p.AccessibleName='Secret'
$b=New-Object Windows.Forms.Button; $b.Text='Send'; $b.Location='20,120'; $b.Size='120,40'; $b.Add_Click({ [IO.File]::WriteAllText('OUT.sent','yes') })
$f.Controls.AddRange(@($a,$p,$b)); [void]$f.ShowDialog()
"""
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="   %(asctime)s %(message)s")
U = ctypes.WinDLL("user32")
hands._aware()
out = Path(tempfile.mkdtemp()) / "typed.txt"
form = subprocess.Popen(["powershell", "-NoProfile", "-Command", FORM.replace("OUT", str(out))])
me = core.Igris()
me.smith.consider_screen = lambda *a, **k: None  # only the tool below is made, and by hand
me.wake()
ui = bar.start(me, lambda page: None)
assert ui, "no bar"


bad = []


def check(what, ok):
    """Goes on after a mistake, so that one run shows all of them."""
    print(("ok: " if ok else "not ok: ") + what, flush=True)
    if not ok:
        bad.append(what)
        print("   typed:", repr(out.read_text(encoding="utf-8")) if out.exists() else "", "said:", [t["text"] for t in me.mem.talk(2)], flush=True)


def save(name, data):
    if len(sys.argv) > 1:
        (Path(sys.argv[1]) / f"{name}.jpg").write_bytes(data)


for _ in range(100):
    spot = U.FindWindowW(None, "Igris test")
    if spot:
        break
    time.sleep(.2)
time.sleep(1.5)
began = time.time()
while time.time() - began < 60 and not any(x.get("name") == "Words" for x in hands.Hands.NAMES.things(spot, most=20)[0]):  # the part of Windows that knows the names of fields wakes up slowly on a new computer
    time.sleep(.2)
print(f"   the names in the window were there after {time.time() - began:.1f} s", flush=True)
r = ctypes.wintypes.RECT()
U.GetClientRect(spot, ctypes.byref(r))
o = ctypes.wintypes.POINT(0, 0)
U.ClientToScreen(spot, ctypes.byref(o))
zoom = r.right / 484
W, H = hands.Hands.size()


def at(x, y):
    return {"x": round((o.x + x * zoom) * 1000 / W), "y": round((o.y + y * zoom) * 1000 / H)}


fake = None
os.environ["GEMINI_API_KEY"] = "test"


def work(*steps, yes=None, after=None):
    global fake
    fake = f = t.Fake(steps)
    os.environ["IGRIS_GEMINI_URL"] = f.url
    a = screen.Agent(me, "test", hands.Hands())
    a.start()
    end, began = time.time() + 45, time.time()
    while me.task and time.time() < end:
        if me.pending and yes is not None:
            me.answer(me.pending["id"], yes)
        if after and time.time() - began > 3:
            after()
            after = None
        time.sleep(.1)
    f.shutdown()
    return me.mem.talk(1)[-1]["text"]


field = dict(name="Words", kind="field")
said = work(t.steps(t.one("type", "Golconda Fort \u0928\u092e\u0938\u094d\u0924\u0947", **field)), t.step("done", "typed"))
check("he finds a field by its name and types in it: " + said, said == "typed" and out.read_text(encoding="utf-8") == "Golconda Fort \u0928\u092e\u0938\u094d\u0924\u0947")
began = time.time()
said = work(t.steps(t.one("click", **field), t.one("key", "end"), t.one("type", "Charminar Hyderabad", **field)), t.step("done", "quick"))
took = time.time() - began
check(f"two looks and three steps took {took:.1f} s without the thinking", said == "quick" and out.read_text(encoding="utf-8") == "Charminar Hyderabad" and took < 4)
sent = fake.seen[0]["messages"][0]["content"]
check("the brain gets names and no picture", isinstance(sent, str) and 'field "Words"' in sent and 'button "Send"' in sent)
number = lambda what, body: int(re.search(r"(\d+) " + re.escape(what), body["messages"][0]["content"])[1])
said = work(lambda body: t.steps(t.one("click", n=number('field "Words"', body)), t.one("type", "By its number", n=number('field "Words"', body))) if len(fake.seen) == 1 else t.step("done", "numbered"))
check("he works with the numbers of the list: " + said, said == "numbered" and out.read_text(encoding="utf-8") == "By its number")
said = work(t.step("type", "tiger", name="Secret", kind="field"))
check("he never types into a password field: " + said, "password" in said)
said = work(t.step("type", "tiger", **at(200, 80)), t.step("click", **at(200, 80)), t.step("type", "tiger"))
check("also not when the brain points at it in a picture: " + said, "password" in said)
said = work(t.step("click", name="Send", kind="button"), yes=False)
check("he asks before he presses Send and keeps to a no", said.startswith("Then I leave it") and not Path(f"{out}.sent").exists())
said = work(t.step("click", **at(80, 140)), t.step("done", "sent"), yes=True)
check("after a yes he presses it", said == "sent" and Path(f"{out}.sent").exists())
said = work(*[t.step("wait", label="Waiting")] * 15, after=lambda: (U.keybd_event(27, 0, 0, 0), U.keybd_event(27, 0, 2, 0)))
check("Esc stops him: " + said, "as you wished" in said and me.awake)
said = work(*[t.step("wait", label="Waiting")] * 3, t.step("type", "After the mouse", name="Words", kind="field"), t.step("click", name="Send", kind="button"), t.step("done", "went on"), yes=True, after=lambda: U.SetCursorPos(W // 2, 20))
check("moving the mouse does not stop him: " + said, said == "went on" and out.read_text(encoding="utf-8") == "After the mouse")

# a tool repeats the same steps without any brain
me.smith.make_screen = type(me.smith).make_screen.__get__(me.smith)
fake = t.Fake([t.calls("tool", useful=True, name="Write in the test", say=["write {words} in the test window"], slots=[{"slot": "words", "was": "Good morning"}], steps=[{"step": 1, "text": "{words}"}, {"step": 2}], last="I wrote it.")])
os.environ["IGRIS_GEMINI_URL"] = fake.url
i = me.smith.make_screen("write Good morning in the test window", "Write Good morning", [{"do": "type", "kind": "field", "name": "Words", "text": "Good morning", "window": "x | y"}, {"do": "key", "kind": "", "name": "", "text": "end", "window": "x | y"}], 20)
me.do("keep_tool", {"id": i}, said_yes=True)
began = time.time()
me.hear("write Happy new year in the test window")
while me.task and time.time() - began < 20:
    time.sleep(.02)
took = time.time() - began
check(f"his own tool did it in {took:.1f} s without a brain", out.read_text(encoding="utf-8") == "Happy new year" and len(fake.seen) == 1 and me.mem.talk(1)[-1]["text"] == "I wrote it.")


def press(x, y):
    U.SetCursorPos(x, y)
    time.sleep(.3)
    U.mouse_event(2, 0, 0, 0, 0)
    time.sleep(.09)
    U.mouse_event(4, 0, 0, 0, 0)
    time.sleep(.5)


def spot_of(x, y):
    return int(o.x + x * zoom), int(o.y + y * zoom)


# "watch me": a person uses the window, and he learns the names
fake = t.Fake([t.calls("tool", useful=True, name="Say hello in the test", say=["say hello in the test window"], steps=[{"step": n} for n in range(1, 9)], last="Done.")])
os.environ["IGRIS_GEMINI_URL"] = fake.url
me.do("watch_me", {"said": "say hello in the test window"}, said_yes=True)
time.sleep(.5)
w = me.task
press(*spot_of(400, 30))
hands.Hands().clear()
for c in "HELLO YOU":
    U.keybd_event(0x20 if c == " " else ord(c), 0, 0, 0); U.keybd_event(0x20 if c == " " else ord(c), 0, 2, 0)
    time.sleep(.05)
press(*spot_of(200, 80))
for c in "TIGER":
    U.keybd_event(ord(c), 0, 0, 0); U.keybd_event(ord(c), 0, 2, 0)
    time.sleep(.05)
press(*spot_of(80, 140))
me.hear("done")
for _ in range(100):
    if me.smith.offers:
        break
    time.sleep(.1)
seen = [(s["do"], s["name"], s["text"]) for s in w.steps]
check(f"he learned by watching: {seen}", seen == [("type", "Words", "hello you"), ("click", "Send", "")] and "tiger" not in str(fake.seen) and len(me.smith.offers) == 1)

h = hands.Hands()
h.begin()
a = screen.Agent(me, "x", h)
me.begin(a)
time.sleep(1)
eyes = h.look()
save("eyes", eyes)
me.end(a)
check(f"his picture of the screen is small enough ({len(eyes) // 1024} KB)", 5_000 < len(eyes) < 180_000)
form.kill()
photo = Path(out.parent / "photo.jpg")
photo.write_bytes(eyes)
check("he can make a photo smaller", hands.shrink(photo)[:2] == b"\xff\xd8")

# a page in the real browser, from this laptop itself
PAGE = b"""<!DOCTYPE html><title>Shop of the test</title><h1>Shop</h1><input aria-label="Search the shop" onkeydown="if(event.key=='Enter')document.getElementById('r').innerHTML='<a href=#red>Red lamp for the garden</a>'">
<input type=password aria-label="Your key"><p id=r>Nothing was searched yet.</p><p>Words about lamps.</p>"""


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)


shop = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
threading.Thread(target=shop.serve_forever, daemon=True).start()
subprocess.Popen([hidden.browser(), "--no-first-run", "--no-default-browser-check", f"http://127.0.0.1:{shop.server_address[1]}/"])  # without the welcome of a browser that was never used
for _ in range(60):
    time.sleep(.5)
    if "Shop of the test" in h.window() and any(x["name"] == "Search the shop" for x in h.things()[0]):
        break
began = time.time()
things, words = h.things()
took = time.time() - began
field = next((x for x in things if x["name"] == "Search the shop"), None)
check(f"he reads a web page in {took:.2f} s: {len(things)} things, {len(words)} words, window {h.window()}", bool(field) and any("Words about lamps" in x for x in words))
check("and knows a password field there", any(x["secret"] for x in things if x["name"] == "Your key"))
if field:
    now = h.at(field["x"], field["y"])
    check(f"he knows what is under a point of the page: {now}", bool(now) and now["name"] == "Search the shop" and screen.same(now, field))
began = time.time()
said = work(t.steps(t.one("type", "lamp", name="Search the shop", kind="field", enter=True), t.one("click", name="Red lamp", kind="link")), t.step("done", "found the lamp"))
took = time.time() - began
things, words = h.things()
check(f"he searches in the page and presses what comes then, {took:.1f} s: {said}", said == "found the lamp" and any("#red" in x["value"] for x in things))
link = next((x for x in things if "Red lamp" in x["name"]), None)
if link:
    now = h.at(link["x"], link["y"])
    check(f"and what is under a link: {now}", bool(now) and screen.same(now, link))
save("shop", h.look())
check("he finds an app: " + hands.open_app("notepad"), True)
time.sleep(4)
check("Notepad is open: " + h.window(), "notepad" in h.window().lower())
things, words = h.things()
check(f"he sees its white area as a field: {[(x['kind'], x['name']) for x in things]}", any(x["kind"] == "field" for x in things))
said = work(t.step("open_page", "https://www.google.com/maps/search/?api=1&query=Charminar+Hyderabad"), t.step("wait", label="Looking at the map"), t.step("wait", label="Looking at the map"),
            t.step("wait", label="Looking at the map"), t.step("done", "Here is Charminar on the map."))
time.sleep(1)
save("map", h.look())
check("the browser opens for the map: " + h.window(), "chrome_widgetwin" in h.window().lower())
me.close()
time.sleep(.5)
raise SystemExit(f"{len(bad)} things were not right" if bad else 0)
