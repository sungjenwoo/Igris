import argparse
import importlib
import json
import logging
import sys
import threading
import time
import urllib.request
from pathlib import Path

from . import VERSION, bar, hands, paths, window


def running():
    """The Igris that already runs, if there is one."""
    r = paths.read_json(paths.home() / "run.json", {})
    if not r:
        return None
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{r['port']}/api/state", headers={"X-Igris": r["token"]})
        with urllib.request.urlopen(req, timeout=3) as x:
            return r if "awake" in json.load(x) else None
    except (OSError, ValueError, KeyError):
        return None


def call_him(r):
    """His icon was opened while he runs: he shows himself."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # so that he can take the keyboard
    req = urllib.request.Request(f"http://127.0.0.1:{r['port']}/api/show", b"{}", {"X-Igris": r["token"], "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).close()


def selftest() -> int:
    """A quick look before an update is trusted: can this version start, remember and keep its rules?"""
    from . import rules
    from .core import Igris
    me = Igris()
    me.ahead.warmed = time.time()  # no browser for this short look
    me.mem.remember("The front door faces the road.", "place")
    try:
        rules.check("open_any_app", {})
        return 1
    except rules.Refused:
        pass
    me.wake()
    ok = me.awake and me.mem.facts() and (Path(__file__).parent / "ui" / "index.html").exists()
    me.close()
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(prog="igris")
    ap.add_argument("--no-window", action="store_true", help="start quietly, without showing himself")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("igris")

    already = running()
    if already:
        if not a.no_window:
            call_him(already)
        return 0

    from .core import Igris
    from .web import Door
    me = Igris()
    old = paths.read_json(paths.home() / "run.json", {})  # the same door after a restart, so an open window finds him again
    door = Door(me, int(old.get("port") or 47873), old.get("token"))
    paths.write_json(paths.home() / "run.json", {"port": door.port, "token": door.token})
    me.on_call = lambda: window.show(door.url)
    me.on_page = lambda page: window.workspace(door.url, page)
    on_desktop = bar.start(me, me.on_page)
    if on_desktop:
        me.on_call = on_desktop.call
    threading.Thread(target=door.serve_forever, daemon=True).start()
    threading.Thread(target=me.run, daemon=True).start()
    threading.Thread(target=window.desktop_icon, daemon=True).start()
    if hands.ready():
        threading.Thread(target=hands.know_apps, daemon=True).start()
    if me.awake:  # he started again by himself, so the next question can come at once
        me.ahead.warm()
    if (Path(__file__).parent / "voice.py").exists():  # the voice part, see VOICE.md
        try:
            importlib.import_module("igris.voice").start(me)
            me.voice = True
        except Exception:
            log.exception("the voice part did not start")
            me.tell("My voice part did not start. The reason is in igris.log.")
    log.info("Igris %s is ready on port %s", VERSION, door.port)
    if not a.no_window:
        me.on_call()
    try:
        while not me.stopping.wait(1):
            pass
    except KeyboardInterrupt:
        pass
    door.shutdown()
    if not me.restart:
        (paths.home() / "run.json").unlink(missing_ok=True)
    me.close()
    log.info("Igris stopped")
    return 42 if me.restart else 0


if __name__ == "__main__":
    sys.exit(main())
