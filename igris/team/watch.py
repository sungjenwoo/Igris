"""Watch me: Igris looks at the Monarch's hands once, after a yes, and learns the steps.

He asks Windows for the name of the button under each click and for what stands in a field when it is finished. He does not
read the keys. Password fields, bank windows and his own bar are left out, and his bar says the whole time that he watches."""
import logging
import re
import threading
import time

from .. import rules
from ..brain import NoBrain
from .ghosts import Work
from .toolsmith import Broken

log = logging.getLogger("igris")
MOST = 300  # seconds
_SHELL = re.compile(r"\| (?:Shell_TrayWnd|Shell_SecondaryTrayWnd|Progman|WorkerW|Windows\.UI\.Core\.CoreWindow|XamlExplorerHostIslandWindow)$")
_OWN = re.compile(r"\| IgrisBar$|^Igris \|")
_ADDRESS = re.compile(r"address and search|search or enter (?:web )?address|address bar", re.I)


class Watch(Work):
    esc = True

    def __init__(self, me, said, hands, app=lambda name: ""):
        super().__init__("I am watching your hands. Say done, or press Esc")
        self.me, self.said, self.hands, self.app = me, said, hands, app
        self.steps, self.field, self.gone = [], None, False
        self.last_click = (0.0, 0, 0)

    def start(self):
        self.me.begin(self)
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self, why=""):  # Esc and "done" are the same: he has seen enough
        self.halt.set()

    def drop(self):
        self.gone = True
        self.halt.set()

    def run(self):
        began = time.time()
        try:
            self.hands.begin()
            self.hands.pressed()
            while time.time() - began < MOST and not self.halt.wait(.02):
                self.tick()
            self._finish_field()
        except Exception:
            log.exception("watch")
        finally:
            self.me.end(self)
        if self.me.stopping.is_set():
            return
        if self.gone or not self.steps:
            return self.me.tell("I learned nothing." if self.gone else "I saw no steps that I could learn. I see clicks on buttons and text in fields.")
        self.me.tell(f"I saw {len(self.steps)} steps. Give me a moment to make a tool out of them.")
        try:
            i = self.me.smith.make_screen(self.said, self.said, self.steps, time.time() - began, watched=True)
            self.me.smith.offers.append(i)
        except (Broken, NoBrain) as e:
            log.info("watch: %s", e)
            self.me.tell("I could not make a tool out of that. Show it to me once more, with fewer steps.")

    # ---- one moment
    def tick(self):
        h = self.hands
        now, keys = time.time(), h.pressed()
        front = h.window()
        try:
            rules.check_window(front)
        except rules.Refused:
            self.field = None
            return
        if "enter" in keys or "tab" in keys:
            self._finish_field("enter" in keys)
        for kind in ("click", "right_click"):
            if kind in keys:
                self._finish_field()
                self._click(kind, now)
        self._watch_field(front)

    def _click(self, kind, now):
        x, y = self.hands.mouse()
        where, thing = self.hands.window_at(x, y), self.hands.at(x, y)
        try:
            rules.check_window(where)
        except rules.Refused:
            return
        if _OWN.search(where) or not thing or thing["secret"]:
            return
        t, a, b = self.last_click
        self.last_click = now, x, y
        name = " ".join(thing["name"].split())[:100]
        if _SHELL.search(where):  # the taskbar, the start menu or the desktop: an app is started
            app = self.app(re.split(r" - |, ", name)[0]) if name else ""
            if app and not (self.steps and self.steps[-1]["do"] == "open_app" and self.steps[-1]["text"] == app):
                self._add("open_app", "", "", app, where)
            return
        if kind == "click" and now - t < .5 and abs(x - a) + abs(y - b) < 8 and self.steps and self.steps[-1]["do"] == "click":
            self.steps[-1]["do"] = "double_click"
        elif name or thing["kind"] == "field":
            self._add(kind, thing["kind"], name, "", where)

    def _add(self, do, kind, name, text, window):
        self.steps.append({"do": do, "kind": "" if kind in ("text", "thing", "page") else kind, "name": name, "text": text, "window": window})
        self.label = f"I am watching your hands, {len(self.steps)} steps so far. Say done, or press Esc"
        self.me.send("state")

    def _watch_field(self, front):
        """Keep in mind what stands in the field where the keyboard is."""
        if _OWN.search(front) or _SHELL.search(front):
            self.field = None
            return
        now = self.hands.focus()
        if not now or now["secret"] or now["kind"] not in ("field", "box", "thing", "page") or now["kind"] == "page" and now["value"].startswith(("http", "file", "C:")):
            self._finish_field()
            self.field = None
            return
        f = self.field
        if f and (f["name"], f["rect"][:2]) == (now["name"], now["rect"][:2]):
            f["value"] = now["value"]
        else:
            self._finish_field()
            self.field = {**now, "was": now["value"], "window": front}

    def _finish_field(self, enter=False):
        f = self.field
        if f and f["value"].strip() and f["value"] != f["was"]:
            if _ADDRESS.search(f["name"]):  # a browser's address: where he arrived matters, not what he typed
                if enter:
                    self._arrived()
                    self.field = None
                return
            if self.steps and self.steps[-1]["do"] == "click" and self.steps[-1]["name"] == f["name"] and self.steps[-1]["kind"] == f["kind"]:
                self.steps.pop()  # typing brings its own click
            self._add("type", f["kind"], f["name"], f["value"].strip(), f["window"])
            if enter:
                self._add("key", "", "", "enter", f["window"])
            f["was"] = f["value"]

    def _arrived(self):
        last = ""
        for _ in range(30):
            self.halt.wait(.15)
            bar = next((t for t in self.hands.things()[0] if t["kind"] == "field" and _ADDRESS.search(t["name"])), None)
            if bar and bar["value"] and bar["value"] == last and re.match(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/|$)", last):
                break
            last = bar["value"] if bar else ""
        if last and "." in last:
            url = last if "://" in last else "https://" + last
            try:
                rules.check_page(url)
                self._add("open_page", "", "", url, "")
            except rules.Refused:
                pass
