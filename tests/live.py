"""Talks to an Igris that is already running, then switches him off. Used on a real Windows machine."""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from igris import paths  # noqa: E402

run = json.loads((paths.home() / "run.json").read_text())


def call(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{run['port']}/api/{path}", json.dumps(body).encode() if body is not None else None,
                                 {"X-Igris": run["token"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def last(want):
    for _ in range(100):
        talk = call("state")["talk"]
        if talk and want in talk[-1]["text"]:
            return print("ok:", talk[-1]["text"])
        time.sleep(0.1)
    raise SystemExit(f"waited for {want!r}, got {talk[-3:]}")


call("say", {"text": "Arise"})
last("I am awake")
call("say", {"text": "Remember that the back door lock is broken"})
last("I will remember that")
print(call("add_order", {"text": "Lock the main gate", "time": "22:00", "repeat": "daily"})["text"])
for c in (call("check_self", {}), call("state"))[1]["health"]:
    print("ok " if c["ok"] else "-- ", c["name"], "|", c["text"])
    assert c["ok"] or c["id"] in ("brain", "backup", "net", "voice"), c
if sys.platform == "win32":
    call("settings", {"autostart": True})
    assert call("state")["autostart"] is True
    call("settings", {"autostart": False})
    assert call("state")["autostart"] is False
    import os
    import subprocess
    desk = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"], capture_output=True, text=True).stdout.strip()
    assert os.path.exists(os.path.join(desk, "Igris.lnk")), "no icon on the desktop"
    os.remove(os.path.join(desk, "Igris.lnk"))
    print("ok:", call("icon", {})["text"])
    assert os.path.exists(os.path.join(desk, "Igris.lnk")), "the button did not bring the icon back"
    print("ok: icon on the desktop, start with Windows on and off")
call("quit", {})
time.sleep(4)
assert not (paths.home() / "run.json").exists(), "he did not stop"
print("ok: switched off")
