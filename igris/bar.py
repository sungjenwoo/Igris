"""Igris on the desktop: his bar floats over everything, comes when he wakes and goes when he rests. Windows only.

It reads from igris.listen() and speaks through igris.hear(), like the window and the voice do. How he looks is in paint.py.
"""
import ctypes
import logging
import queue
import re
import sys
import threading
import time

from . import paint

log = logging.getLogger("igris")
SIZE = 0.9            # how big he is on the screen
KEYS = ((0x0002 | 0x0001, 0x49, "Ctrl+Alt+I"), (0x0002 | 0x0001 | 0x0004, 0x49, "Ctrl+Alt+Shift+I"))


def parts(text, most=330):
    """A long answer in pieces that fit above the bar, cut between sentences where possible."""
    out = []
    for s in re.findall(r"\S.*?(?:[.!?](?=\s)|\n|$)", text.strip(), re.S):
        s = " ".join(s.split())
        while len(s) > most:
            cut = s.rfind(" ", 0, most)
            cut = cut if cut > 0 else most
            out.append(s[:cut])
            s = s[cut:].strip()
        if out and len(out[-1]) + len(s) < most:
            out[-1] += " " + s
        elif s:
            out.append(s)
    return [p for p in out if p] or [""]


class Line:
    """The words being typed."""
    def __init__(self):
        self.text, self.at, self._high = "", 0, ""

    def add(self, s):
        s = self._high + s
        self._high = ""
        if s and 0xD800 <= ord(s[-1]) < 0xDC00:  # the first half of a sign such as an emoji
            self._high, s = s[-1], s[:-1]
        s = s.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
        s = "".join(c if c.isprintable() else " " for c in s)[:max(0, 2000 - len(self.text))]
        self.text = self.text[:self.at] + s + self.text[self.at:]
        self.at += len(s)

    def back(self, word=False):
        start = self.at - 1 if not word else len(self.text[:self.at].rstrip().rpartition(" ")[0])
        start = max(0, start)
        self.text, self.at = self.text[:start] + self.text[self.at:], start

    def delete(self):
        self.text = self.text[:self.at] + self.text[self.at + 1:]

    def go(self, to):
        self.at = max(0, min(len(self.text), to))

    def take(self):
        t, self.text, self.at = self.text.strip(), "", 0
        return t


class Mind:
    """What the bar shows and when, without any Windows in it, so it can be tested anywhere."""
    def __init__(self, igris, key=""):
        self.me, self.key, self.line = igris, key, Line()
        self.ears = igris.listen()
        self.focus, self.hover, self.heard = False, "", ""
        self.said, self.until, self.wanted = [], 0.0, 0.0
        self.open = False  # is this answer still growing?
        self.chime = False
        if igris.awake or igris.fresh:
            row = next((r for r in reversed(igris.mem.talk(3)) if r["who"] != "me"), None)
            if row:
                self.say(row["text"])

    def say(self, text, stay=False, now=None):
        self.said, self.stay, self.whole = parts(text), stay, text
        self._turn(now or time.time())

    def more(self, text, now=None):
        """Another part of the same answer. What is being read now stays until it was read."""
        if text and not self.said:
            self.say(text, now=now)
        elif text:
            self.said += parts(text)
            self.whole += " " + text

    def _turn(self, now):
        self.until = now + 3600 * 12 if self.stay else now + max(5.0, len(self.said[0]) * .075)

    def next(self, now=None):
        """The next piece of a long answer, or nothing."""
        self.said = self.said[1:]
        if self.said:
            self._turn(now or time.time())

    def look(self, now=None):
        """Read what happened since the last look."""
        now = now or time.time()
        while True:
            try:
                kind, data = self.ears.get_nowait()
            except queue.Empty:
                break
            if kind == "talk" and data["who"] == "me":
                self.heard, self.said, self.open = data["text"], [], False
            elif kind == "part":
                self.more(data, now)
                self.open = True
            elif kind == "talk" and "new" in data:
                self.heard, self.open = "", False
                self.more(data["new"], now)
            elif kind == "talk":
                self.heard = ""
                self.chime = self.chime or data["who"] == "reminder"
                self.say(data["text"], data["who"] == "reminder", now)
                self.open = False
            elif kind == "hearing":
                self.heard = str(data or "")
        if self.ears not in self.me.ears:  # he spoke faster than the bar could follow
            self.me.ears.add(self.ears)
        if self.said and now > self.until and self.hover != "bubble" and (len(self.said) > 1 or not self.open):
            self.next(now)

    def asks(self, now=None):
        p = self.me.pending
        return p if p and p["until"] > (now or time.time()) else None

    def shown(self, now=None):
        now = now or time.time()
        return bool(self.me.awake or self.said or self.line.text or now < self.wanted)

    def model(self, now=None):
        """What paint() needs."""
        me, ask, task = self.me, self.asks(now), self.me.task
        busy = me.mood == "thinking" or bool(task)
        if not me.awake:
            hint = "Say Arise" if me.voice else "Type Arise" if self.focus else f"Press {self.key}, then type Arise" if self.key else "Click here and type Arise"
        elif task:
            hint = f"{task.label}. Esc stops me." if task.on_screen else f"{task.label}."
        elif busy:
            hint = "Thinking"
        else:
            hint = me.ear if me.voice else f"Tell me, {me.name}"
        mood = "resting" if not me.awake and not busy else "thinking" if busy else "hearing" if self.line.text or self.heard else "calm"
        return {"mood": mood, "text": self.line.text, "caret": self.line.at, "hint": hint if task else self.heard or hint, "heard": bool(self.heard or task), "focus": self.focus,
                "hover": self.hover, "bubble": self.said[0] if self.said else ask["ask"] if ask else "",
                "ask": bool(ask) and (not self.said or len(self.said) == 1 and self.whole.endswith(ask["ask"]))}

    def enter(self):
        text = self.line.take()
        if text:
            self.later(self.me.hear, text)
        return text

    def answer(self, yes):
        p = self.asks()
        if p:
            self.later(self.me.answer, p["id"], yes)

    @staticmethod
    def later(fn, *a):
        threading.Thread(target=fn, args=a, daemon=True).start()


def start(igris, show_workspace):
    """Put him on the desktop. Returns the bar, or None when this computer cannot show it."""
    if sys.platform != "win32":
        return None
    b = Bar(igris, show_workspace)
    threading.Thread(target=b.run, daemon=True).start()
    b.ready.wait(20)
    return b if b.works else None


if sys.platform == "win32":
    from ctypes import wintypes as w

    U, G, K = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    PROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class Class(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE), ("icon", w.HANDLE),
                    ("cursor", w.HANDLE), ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

    class Blend(ctypes.Structure):
        _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_ubyte)]

    class Head(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("w", w.LONG), ("h", w.LONG), ("planes", w.WORD), ("bits", w.WORD), ("rest", w.DWORD * 6)]

    class Monitor(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("all", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]

    V, B, I = ctypes.c_void_p, w.BOOL, ctypes.c_int
    for lib, name, back, args in (
            (K, "GetModuleHandleW", w.HMODULE, [w.LPCWSTR]), (K, "GlobalLock", V, [V]), (K, "GlobalUnlock", B, [V]),
            (U, "DefWindowProcW", LRESULT, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]), (U, "RegisterClassW", w.ATOM, [ctypes.POINTER(Class)]),
            (U, "CreateWindowExW", w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, I, I, I, I, w.HWND, V, V, V]), (U, "LoadCursorW", V, [V, V]),
            (U, "UpdateLayeredWindow", B, [w.HWND, V, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), V, ctypes.POINTER(w.POINT), w.DWORD, ctypes.POINTER(Blend), w.DWORD]),
            (U, "ShowWindow", B, [w.HWND, I]), (U, "SetWindowPos", B, [w.HWND, w.HWND, I, I, I, I, w.UINT]), (U, "SetForegroundWindow", B, [w.HWND]),
            (U, "GetForegroundWindow", w.HWND, []), (U, "UnregisterHotKey", B, [w.HWND, I]), (U, "SetWindowDisplayAffinity", B, [w.HWND, w.DWORD]), (U, "SetFocus", w.HWND, [w.HWND]), (U, "IsWindow", B, [w.HWND]),
            (U, "GetWindowLongW", w.LONG, [w.HWND, I]), (U, "SetWindowLongW", w.LONG, [w.HWND, I, w.LONG]), (U, "GetCursorPos", B, [ctypes.POINTER(w.POINT)]),
            (U, "MonitorFromPoint", V, [w.POINT, w.DWORD]), (U, "GetMonitorInfoW", B, [V, ctypes.POINTER(Monitor)]), (U, "RegisterHotKey", B, [w.HWND, I, w.UINT, w.UINT]),
            (U, "PeekMessageW", B, [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]), (U, "DispatchMessageW", LRESULT, [ctypes.POINTER(w.MSG)]),
            (U, "TranslateMessage", B, [ctypes.POINTER(w.MSG)]), (U, "MsgWaitForMultipleObjects", w.DWORD, [w.DWORD, V, B, w.DWORD, w.DWORD]),
            (U, "GetKeyState", ctypes.c_short, [I]), (U, "SetCapture", w.HWND, [w.HWND]), (U, "ReleaseCapture", B, []), (U, "DestroyWindow", B, [w.HWND]),
            (U, "OpenClipboard", B, [w.HWND]), (U, "GetClipboardData", V, [w.UINT]), (U, "CloseClipboard", B, []),
            (U, "CreatePopupMenu", V, []), (U, "AppendMenuW", B, [V, w.UINT, ctypes.c_size_t, w.LPCWSTR]), (U, "DestroyMenu", B, [V]),
            (U, "TrackPopupMenu", I, [V, w.UINT, I, I, I, w.HWND, V]), (G, "CreateCompatibleDC", V, [V]), (G, "SelectObject", V, [V, V]), (G, "DeleteObject", B, [V]),
            (G, "CreateDIBSection", V, [V, V, w.UINT, ctypes.POINTER(V), V, w.DWORD])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    TOPMOST, THROUGH = w.HWND(-1), 0x20

    class Bar:
        def __init__(self, igris, show_workspace):
            self.me, self.workspace = igris, show_workspace
            self.ready, self.works, self._call = threading.Event(), False, False
            self.hwnd = self.bits = self.dc = None
            self.places, self.rise, self.scale, self.corner = {}, 0.0, 1.0, (0, 0)
            self.press, self.moved, self.through = None, (0, 0), True
            self.before, self.working, self.esc = None, False, False

        def call(self):
            """Show him now, ready for typing. Used by his icon."""
            self._call = True
            self.me.ahead.warm()

        # ---- life
        def run(self):
            try:
                self._open()
                self.works = True
                self.ready.set()
                self._live()
            except Exception:
                log.exception("the bar on the desktop")
                self.works = False
            finally:
                self.ready.set()
                if self.hwnd:
                    U.DestroyWindow(self.hwnd)

        def _open(self):
            try:  # sharp on every screen, also when Windows makes things bigger
                U.SetThreadDpiAwarenessContext.argtypes = [V]
                U.SetThreadDpiAwarenessContext(V(-4))
            except AttributeError:
                pass
            self.gdi = paint.Gdi()
            self.proc, inst = PROC(self._message), K.GetModuleHandleW(None)
            U.RegisterClassW(ctypes.byref(Class(0, self.proc, 0, 0, inst, None, U.LoadCursorW(None, V(32512)), None, None, "IgrisBar")))
            self.hwnd = U.CreateWindowExW(0x80000 | 0x8 | 0x80 | THROUGH, "IgrisBar", "Igris on the desktop", 0x80000000, 0, 0, 10, 10, None, None, inst, None)
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            key = next((name for mods, k, name in KEYS if U.RegisterHotKey(self.hwnd, 1, mods | 0x4000, k)), "")
            self.mind = Mind(self.me, key)
            self.dc = G.CreateCompatibleDC(None)

        def _live(self):
            msg, old, top = w.MSG(), time.time(), 0.0
            while not self.me.stopping.is_set():
                while U.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    U.TranslateMessage(ctypes.byref(msg))
                    U.DispatchMessageW(ctypes.byref(msg))
                now, m = time.time(), self.mind
                m.look(now)
                if self._call:
                    self._call = False
                    m.wanted = now + 30
                    self._place()
                    self._front()
                if m.chime:
                    m.chime = False
                    self._sound()
                self._task()
                want = m.shown(now)
                if want and not self.rise:
                    self._place()
                self.rise = max(0.0, min(1.0, self.rise + (now - old) * (4 if want else -3)))
                old = now
                if self.rise:
                    self._mouse()
                    self._draw(now)
                    if now - top > 2:  # stay over the other windows
                        top = now
                        U.SetWindowPos(self.hwnd, TOPMOST, 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)
                elif top:
                    top = 0.0
                    U.ShowWindow(self.hwnd, 0)
                quick = self.rise and (self.rise < 1 or self.me.mood == "thinking")
                U.MsgWaitForMultipleObjects(0, None, False, 25 if quick else 60 if self.rise else 150, 0x4FF)

        # ---- picture
        def _place(self):
            """Bottom middle of the screen where the mouse is, just above the taskbar."""
            p, mon = w.POINT(), Monitor(ctypes.sizeof(Monitor))
            U.GetCursorPos(ctypes.byref(p))
            h = U.MonitorFromPoint(p, 2)
            U.GetMonitorInfoW(h, ctypes.byref(mon))
            dpi = w.UINT(96)
            try:
                ctypes.WinDLL("shcore").GetDpiForMonitor(V(h), 0, ctypes.byref(dpi), ctypes.byref(w.UINT()))
            except (OSError, AttributeError):
                pass
            r = mon.work
            scale = min(dpi.value / 96 * SIZE, (r.right - r.left) / paint.W)
            self.size = int(paint.W * scale), int(paint.H * scale)
            self.corner, self.moved = (r.left + (r.right - r.left - self.size[0]) // 2, r.bottom - self.size[1]), (0, 0)
            if scale != self.scale or not self.bits:
                self.scale, bits = scale, V()
                head = Head(40, self.size[0], -self.size[1], 1, 32)
                bmp = G.CreateDIBSection(None, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
                if not bmp:
                    raise OSError("no memory for the picture")
                old = G.SelectObject(self.dc, bmp)
                if self.bits:
                    G.DeleteObject(old)
                self.bits = bits

        def _draw(self, now):
            c = paint.Canvas(self.gdi, self.bits, *self.size, self.scale)
            try:
                self.places = paint.paint(c, self.mind.model(now), now % 3600)
            finally:
                c.done()
            ease = 1 - (1 - self.rise) ** 3
            at = w.POINT(self.corner[0] + self.moved[0], self.corner[1] + self.moved[1] + int((1 - ease) * 40 * self.scale))
            U.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(at), ctypes.byref(w.SIZE(*self.size)), self.dc, ctypes.byref(w.POINT()), 0,
                                  ctypes.byref(Blend(0, 0, int(255 * ease), 1)), 2)

        # ---- mouse: only the bar and the bubble can be touched, the glow lets every click through
        def _under(self):
            p = w.POINT()
            U.GetCursorPos(ctypes.byref(p))
            x, y = ((p.x - self.corner[0] - self.moved[0]) / self.scale, (p.y - self.corner[1] - self.moved[1]) / self.scale)
            return next((n for n in ("yes", "no", "bubble", "bar") if n in self.places and 0 <= x - self.places[n][0] < self.places[n][2]
                         and 0 <= y - self.places[n][1] < self.places[n][3]), ""), (p.x, p.y)

        def _mouse(self):
            self.mind.hover = self._under()[0]
            through = not self.mind.hover and not self.press or self.working and not self.mind.asks()
            if through != self.through:
                self.through = through
                style = U.GetWindowLongW(self.hwnd, -20)
                U.SetWindowLongW(self.hwnd, -20, style & ~THROUGH if not through else style | THROUGH)

        def _task(self):
            """While he uses the laptop: the keyboard goes back to the other window, Esc stops him, and his own bar is not in his pictures."""
            task = self.me.task
            busy, esc = bool(task and task.on_screen), bool(task and task.esc)
            if busy != self.working:
                self.working = busy
                U.SetWindowDisplayAffinity(self.hwnd, 0x11 if busy else 0)
            if esc != self.esc:
                self.esc = esc
                if esc:
                    U.RegisterHotKey(self.hwnd, 2, 0x4000, 0x1B)
                else:
                    U.UnregisterHotKey(self.hwnd, 2)
            if busy and self.mind.focus and not self.mind.asks() and self.before and U.IsWindow(self.before):
                U.SetForegroundWindow(self.before)

        def _front(self):
            front = U.GetForegroundWindow()
            if front and front != self.hwnd:
                self.before = front
            U.ShowWindow(self.hwnd, 8)
            U.SetForegroundWindow(self.hwnd)
            U.SetFocus(self.hwnd)

        @staticmethod
        def _sound():
            try:
                import winsound
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
            except (ImportError, RuntimeError):
                pass

        def _menu(self):
            menu = U.CreatePopupMenu()
            for i, text in ((1, "Open his workspace"), (2, "Rest" if self.me.awake else "Arise"),
                            *([(4, "Stop listening" if self.me.speech.wish("listen") else "Listen again")] if self.me.speech and self.me.speech.up else []), (3, "Switch him off")):
                U.AppendMenuW(menu, 0, i, text)
            p = w.POINT()
            U.GetCursorPos(ctypes.byref(p))
            self._front()
            pick = U.TrackPopupMenu(menu, 0x100 | 0x20, p.x, p.y, 0, self.hwnd, None)
            U.DestroyMenu(menu)
            if pick == 1:
                Mind.later(self.workspace, "")
            elif pick == 2:
                Mind.later(self.me.rest if self.me.awake else self.me.wake)
            elif pick == 3:
                self.me.stopping.set()
            elif pick == 4:
                Mind.later(self.me.hear, "stop listening" if self.me.speech.wish("listen") else "listen again")

        def _paste(self):
            if not U.OpenClipboard(self.hwnd):
                return
            try:
                h = U.GetClipboardData(13)
                p = K.GlobalLock(h) if h else None
                if p:
                    self.mind.line.add(ctypes.wstring_at(p))
                    K.GlobalUnlock(h)
            finally:
                U.CloseClipboard()

        def _message(self, hwnd, msg, wp, lp):
            try:
                if self._handled(msg, wp):
                    return 0
            except Exception:
                log.exception("the bar")
            return U.DefWindowProcW(hwnd, msg, wp, lp)

        def _handled(self, msg, wp):
            if msg == 0x312 and wp == 2:                       # Esc while he works
                task = self.me.task
                if task and task.esc:
                    task.stop()
            elif msg == 0x312:                                 # the keys that call him
                self.call()
                if not self.me.awake:
                    Mind.later(self.me.wake)
            elif msg in (0x7, 0x8):                            # the keyboard comes and goes
                self.mind.focus = msg == 0x7
                if msg == 0x8:
                    self.mind.wanted = 0.0
                return False
            elif msg == 0x201:
                name, at = self._under()
                self._front()
                if name == "bar":
                    self.press = at, self.moved
                    U.SetCapture(self.hwnd)
                elif name == "bubble":
                    self.mind.next()
                elif name:
                    self.mind.answer(name == "yes")
            elif msg == 0x200 and self.press:                  # drag him to another place
                (x, y), at = self.press[0], self._under()[1]
                if self.moved != self.press[1] or abs(at[0] - x) + abs(at[1] - y) > 6:
                    self.moved = self.press[1][0] + at[0] - x, self.press[1][1] + at[1] - y
            elif msg in (0x202, 0x215):
                self.press = None
                if msg == 0x202:
                    U.ReleaseCapture()
            elif msg == 0x205:
                self._menu()
            elif msg == 0x102:
                self._char(wp)
            elif msg == 0x100:
                line, ctrl = self.mind.line, U.GetKeyState(0x11) < 0
                go = {0x25: line.at - 1, 0x27: line.at + 1, 0x24: 0, 0x23: len(line.text)}.get(wp)
                if go is not None:
                    line.go(go)
                elif wp == 0x2E:
                    line.delete()
                elif wp == 0x56 and ctrl:
                    self._paste()
                else:
                    return False
            else:
                return False
            return True

        def _char(self, code):
            m = self.mind
            m.wanted = time.time() + 20  # somebody is typing, so he stays
            if code == 13:
                m.enter()
            elif code == 8 or code == 127:
                m.line.back(code == 127)
            elif code == 27:
                if m.line.text:
                    m.line.take()
                elif self.me.speech and self.me.speech.talking:
                    self.me.speech.order("hush")
                elif self.me.task:
                    self.me.stop_work()
                else:
                    m.said, m.wanted = [], 0.0
                    if self.me.awake:
                        m.later(self.me.rest)
            elif code >= 32:
                m.line.add(chr(code))
                if self.me.awake:
                    self.me.ahead.warm()
