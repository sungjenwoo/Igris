"""The screen agent on a real Windows desktop: real screen, mouse, keyboard, windows and bar. Only the brain is pretended.
With a folder as argument it also saves pictures there."""
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ["IGRIS_HOME"] = tempfile.mkdtemp()
import ctypes  # noqa: E402
import ctypes.wintypes  # noqa: E402

import test_igris as t  # noqa: E402
from igris import agent, bar, core, hands  # noqa: E402

FORM = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$f=New-Object Windows.Forms.Form; $f.Text='Igris test'; $f.StartPosition='Manual'; $f.Location='100,60'; $f.Size='500,260'; $f.TopMost=$true
$a=New-Object Windows.Forms.TextBox; $a.Location='20,20'; $a.Width=400; $a.Add_TextChanged({ [IO.File]::WriteAllText($args[0].Tag,$args[0].Text) }); $a.Tag='OUT'
$p=New-Object Windows.Forms.TextBox; $p.Location='20,70'; $p.Width=400; $p.UseSystemPasswordChar=$true; $p.AccessibleName='Secret'
$b=New-Object Windows.Forms.Button; $b.Text='Send'; $b.Location='20,120'; $b.Size='120,40'; $b.Add_Click({ [IO.File]::WriteAllText('OUT.sent','yes') })
$f.Controls.AddRange(@($a,$p,$b)); [void]$f.ShowDialog()
"""
U = ctypes.WinDLL("user32")
hands._aware()
out = Path(tempfile.mkdtemp()) / "typed.txt"
form = subprocess.Popen(["powershell", "-NoProfile", "-Command", FORM.replace("OUT", str(out))])
me = core.Igris()
me.wake()
ui = bar.start(me, lambda page: None)
assert ui, "no bar"


def check(what, ok):
    print(("ok: " if ok else "not ok: ") + what)
    if not ok:
        form.kill()
        raise SystemExit(f"said: {me.mem.talk(2)}")


def save(name, data):
    if len(sys.argv) > 1:
        (Path(sys.argv[1]) / f"{name}.jpg").write_bytes(data)


for _ in range(100):
    spot = U.FindWindowW(None, "Igris test")
    if spot:
        break
    time.sleep(.2)
time.sleep(1.5)
r = ctypes.wintypes.RECT()
U.GetClientRect(spot, ctypes.byref(r))
o = ctypes.wintypes.POINT(0, 0)
U.ClientToScreen(spot, ctypes.byref(o))
zoom = r.right / 484
W, H = hands.Hands.size()


def at(x, y):
    return {"x": round((o.x + x * zoom) * 1000 / W), "y": round((o.y + y * zoom) * 1000 / H)}


def work(*steps, yes=None, after=None):
    f = t.Fake(steps)
    os.environ["IGRIS_GEMINI_URL"], os.environ["GEMINI_API_KEY"] = f"http://127.0.0.1:{f.server_address[1]}", "test"
    threading.Thread(target=f.serve_forever, daemon=True).start()
    a = agent.Agent(me, "test", hands.Hands())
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


text, secret, send = at(200, 30), at(200, 80), at(80, 140)
said = work(t.step("click", target="field", **text), t.step("type", "Golconda Fort \u0928\u092e\u0938\u094d\u0924\u0947"), t.step("done", "typed"))
check("he clicks and types in another window", said == "typed" and out.read_text(encoding="utf-8") == "Golconda Fort \u0928\u092e\u0938\u094d\u0924\u0947")
began = time.time()
said = work(t.steps(t.one("click", target="field", **text), t.one("key", "end"), t.one("type", "Charminar Hyderabad")), t.step("done", "quick"))
took = time.time() - began
check(f"two looks and four steps took {took:.1f} s without the thinking", said == "quick" and "Charminar Hyderabad" in out.read_text(encoding="utf-8") and took < 5)
said = work(t.step("click", target="field", **secret), t.step("type", "tiger"))
check("he never types into a password field: " + said, "password" in said)
said = work(t.step("click", target="arrow", **send), yes=False)
check("he reads the real name of a button and keeps to a no", said.startswith("Then I leave it") and not Path(f"{out}.sent").exists())
said = work(t.step("click", target="arrow", **send), t.step("done", "sent"), yes=True)
check("after a yes he presses it", said == "sent" and Path(f"{out}.sent").exists())
said = work(*[t.step("wait", label="Waiting")] * 15, after=lambda: (U.keybd_event(27, 0, 0, 0), U.keybd_event(27, 0, 2, 0)))
check("Esc stops him: " + said, "as you wished" in said and me.awake)
said = work(*[t.step("wait", label="Waiting")] * 15, after=lambda: U.SetCursorPos(W // 2, 20))
check("moving the mouse stops him: " + said, "moved the mouse" in said)
h = hands.Hands()
h.begin()
me.task = agent.Agent(me, "x", h)
time.sleep(1)
eyes = h.look()
save("eyes", eyes)
me.task = None
check(f"his picture of the screen is small enough ({len(eyes) // 1024} KB)", 5_000 < len(eyes) < 900_000)
form.kill()
photo = Path(out.parent / "photo.jpg")
photo.write_bytes(eyes)
check("he can make a photo smaller", hands.shrink(photo)[:2] == b"\xff\xd8")
check("he finds an app: " + hands.open_app("notepad"), True)
time.sleep(4)
check("Notepad is open: " + h.window(), "notepad" in h.window().lower())
said = work(t.step("open_page", "https://www.google.com/maps/search/?api=1&query=Charminar+Hyderabad"), t.step("wait", label="Looking at the map"), t.step("wait", label="Looking at the map"),
            t.step("wait", label="Looking at the map"), t.step("done", "Here is Charminar on the map."))
time.sleep(1)
save("map", h.look())
check("the browser opens for the map: " + h.window(), "chrome_widgetwin" in h.window().lower())
me.stopping.set()
time.sleep(.5)
