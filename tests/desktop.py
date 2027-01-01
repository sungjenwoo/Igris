"""Uses the real keyboard and mouse on a real Windows desktop: call him, type to him, press yes. Igris must be running.
With a folder as argument it also saves pictures of the screen there."""
import ctypes
import json
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes as w
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from igris import paint, paths  # noqa: E402

U = ctypes.WinDLL("user32")
U.SetProcessDPIAware()
U.FindWindowW.restype, U.FindWindowW.argtypes = w.HWND, [w.LPCWSTR, w.LPCWSTR]
U.IsWindowVisible.argtypes, U.GetWindowRect.argtypes = [w.HWND], [w.HWND, ctypes.POINTER(w.RECT)]
U.GetForegroundWindow.restype = w.HWND
run = json.loads((paths.home() / "run.json").read_text())
n = 0


def state():
    req = urllib.request.Request(f"http://127.0.0.1:{run['port']}/api/state", headers={"X-Igris": run["token"]})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def picture(name):
    if len(sys.argv) > 1:
        out = Path(sys.argv[1]) / f"{name}.png"
        subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
                        f"$i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('{out}')"], check=True)


def keys(*codes):
    for c in codes:
        U.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        U.keybd_event(c, 0, 2, 0)
    time.sleep(.03)


def typed(text):
    for c in text:
        keys(*([0x10] if c.isupper() else []), 0x20 if c == " " else ord(c.upper()))


def until(what, test, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return print("ok:", what)
        time.sleep(.1)
    picture("failed")
    raise SystemExit(f"not ok: {what}. Talk: {state()['talk'][-3:]}")


def last(words):
    return lambda: words in (state()["talk"] or [{"text": ""}])[-1]["text"]


bar = U.FindWindowW("IgrisBar", None)
assert bar, "there is no bar: " + (paths.home() / "igris.log").read_text()[-2000:]


def seen():
    return bool(U.IsWindowVisible(bar))


until("hidden while he rests", lambda: not seen())
keys(0x11, 0x12, 0x49)
until("Ctrl+Alt+I brings him", lambda: seen() and state()["awake"])
until("the keyboard is his", lambda: U.GetForegroundWindow() == bar)
time.sleep(1)
picture("awake")
typed("remember that the gate is green")
picture("typing")
keys(13)
until("typed words reach him", last("I will remember that"))
typed("clear our talk")
keys(13)
until("he asks first", lambda: bool(state()["pending"]))
time.sleep(1)
picture("asking")
r = w.RECT()
U.GetWindowRect(bar, ctypes.byref(r))
zoom = (r.right - r.left) / paint.W
x = r.left + int((paint.BAR[0] + paint.BAR[2] / 2 + 50) * zoom)  # the No button, found from below
for y in range(r.top + int(330 * zoom), r.top, -int(14 * zoom)):
    U.SetCursorPos(x, y)
    time.sleep(.15)
    U.mouse_event(2, 0, 0, 0, 0); U.mouse_event(4, 0, 0, 0, 0)
    time.sleep(.15)
    if not state()["pending"]:
        break
until("the No button works", last("leave it as it is"))
U.SetCursorPos(5, 5)
typed("open orders")
keys(13)
time.sleep(8)
picture("workspace")
U.keybd_event(0x11, 0, 0, 0); U.keybd_event(0x12, 0, 0, 0); U.keybd_event(0x49, 0, 0, 0)
U.keybd_event(0x49, 0, 2, 0); U.keybd_event(0x12, 0, 2, 0); U.keybd_event(0x11, 0, 2, 0)
until("he comes back over the workspace", lambda: U.GetForegroundWindow() == bar)
keys(27)
until("Esc lets him rest", lambda: not state()["awake"])
until("and he goes", lambda: not seen(), 20)
subprocess.run([sys.executable, "start.py"], check=True, timeout=30)  # the same as his icon
until("his icon shows him", seen)
time.sleep(1)
picture("icon")
print("focus after the icon:", U.GetForegroundWindow() == bar)
until("he goes again when he is not needed", lambda: not seen(), 45)
