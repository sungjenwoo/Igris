"""Igris's hands and eyes on the laptop: the picture of the screen, mouse, keyboard, apps and pages. Windows only."""
import contextlib
import ctypes
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from . import paths

log = logging.getLogger("igris")
WIDE = 1280    # the picture for the brain is made this wide at most
QUALITY = 58   # and this good: small pictures travel faster, and one company takes no big ones


class Last(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]


def ready():
    return sys.platform == "win32"


def open_page(url: str) -> None:
    os.startfile(url)


_apps = []


def apps() -> list:
    """The apps he knows so far, without asking Windows again."""
    return _apps


def know_apps() -> list:
    """Read the list of apps from the Start menu. It takes a second or two, so it is done once and kept."""
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    t = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command",
                        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)"],
                       capture_output=True, timeout=40, stdin=subprocess.DEVNULL, creationflags=0x08000000)
    try:
        _apps[:] = json.loads(t.stdout.decode("utf-8", "replace") or "[]")
    except ValueError:
        pass
    return _apps


def open_app(name: str) -> str:
    """Start an app from the Start menu. Returns its real name, or '' when there is none."""
    found = best_app(name, _apps) or best_app(name, know_apps())
    if not found:
        return ""
    subprocess.Popen([str(Path(os.environ.get("SystemRoot") or r"C:\Windows") / "explorer.exe"), "shell:AppsFolder\\" + found["AppID"]])
    return found["Name"]


def best_app(name, apps):
    """The app whose name fits best. 'chrome' finds Google Chrome, not Chrome Remote Desktop or an uninstaller."""
    want = name.lower().split()
    fits = [a for a in apps if want and all(w in a["Name"].lower() for w in want) and not any(w in a["Name"].lower() for w in ("uninstall", "help", "readme"))]
    return min(fits, key=lambda a: (a["Name"].lower() != name.lower(), not a["Name"].lower().endswith(want[-1]), len(a["Name"])), default=None)


if sys.platform == "win32":
    from ctypes import wintypes as w

    from . import names, paint

    U, G, A = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("oleacc")
    V, I = ctypes.c_void_p, ctypes.c_int

    class Key(ctypes.Structure):
        _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t), ("pad", w.DWORD * 2)]

    class Input(ctypes.Structure):
        _fields_ = [("type", w.DWORD), ("key", Key)]

    class Variant(ctypes.Structure):
        _fields_ = [("vt", w.WORD), ("r", w.WORD * 3), ("v", ctypes.c_longlong), ("v2", ctypes.c_longlong)]

    class Want(ctypes.Structure):
        _fields_ = [("what", ctypes.c_ubyte * 16), ("n", w.ULONG), ("kind", w.ULONG), ("value", V)]

    class Save(ctypes.Structure):  # how good the JPEG shall be
        _fields_ = [("count", w.UINT), ("want", Want)]

    class Gui(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("active", w.HWND), ("focus", w.HWND), ("capture", w.HWND), ("menu", w.HWND), ("move", w.HWND),
                    ("caret", w.HWND), ("rect", w.RECT)]

    class Dialog(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("owner", w.HWND), ("inst", V), ("filter", w.LPCWSTR), ("custom", V), ("maxc", w.DWORD), ("index", w.DWORD), ("file", V),
                    ("maxf", w.DWORD), ("title", V), ("maxt", w.DWORD), ("dir", w.LPCWSTR), ("head", w.LPCWSTR), ("flags", w.DWORD), ("off", w.WORD),
                    ("ext", w.WORD), ("defext", w.LPCWSTR), ("data", V), ("hook", V), ("tmpl", V), ("res", V), ("res2", w.DWORD), ("flags2", w.DWORD)]

    for lib, name, back, args in ((U, "GetDC", V, [V]), (U, "ReleaseDC", I, [V, V]), (G, "CreateCompatibleDC", V, [V]), (G, "CreateCompatibleBitmap", V, [V, I, I]),
                                  (G, "SelectObject", V, [V, V]), (G, "DeleteObject", I, [V]), (G, "DeleteDC", I, [V]), (G, "SetStretchBltMode", I, [V, I]), (G, "GetBitmapBits", w.LONG, [V, w.LONG, V]),
                                  (G, "StretchBlt", I, [V, I, I, I, I, V, I, I, I, I, w.DWORD]),
                                  (G, "BitBlt", I, [V, I, I, I, I, V, I, I, w.DWORD]), (U, "SendInput", w.UINT, [w.UINT, V, I]),
                                  (U, "GetForegroundWindow", w.HWND, []), (U, "GetWindowTextW", I, [w.HWND, w.LPWSTR, I]), (U, "GetClassNameW", I, [w.HWND, w.LPWSTR, I]),
                                  (U, "GetGUIThreadInfo", I, [w.DWORD, V]), (U, "GetWindowLongW", w.LONG, [w.HWND, I]),
                                  (U, "GetWindowRect", I, [w.HWND, V]), (U, "IsWindow", I, [w.HWND]), (U, "IsIconic", I, [w.HWND]), (U, "IsWindowVisible", I, [w.HWND]), (U, "IsHungAppWindow", I, [w.HWND]),
                                  (U, "ShowWindow", I, [w.HWND, I]), (U, "SetForegroundWindow", I, [w.HWND]), (U, "BringWindowToTop", I, [w.HWND]), (U, "PrintWindow", I, [w.HWND, V, w.UINT]),
                                  (U, "GetWindowThreadProcessId", w.DWORD, [w.HWND, V]), (U, "AttachThreadInput", I, [w.DWORD, w.DWORD, I]), (U, "WindowFromPoint", w.HWND, [w.POINT]), (U, "GetAncestor", w.HWND, [w.HWND, w.UINT]), (U, "GetAsyncKeyState", ctypes.c_short, [I]),
                                  (A, "AccessibleObjectFromPoint", ctypes.c_long, [w.POINT, ctypes.POINTER(V), ctypes.POINTER(Variant)])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    CODES = {"enter": 13, "backspace": 8, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
             "down": 0x28, "f5": 0x74, "tab": 9, "ctrl": 0x11, "alt": 0x12, **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"}}
    FAR = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28}

    EACH = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    U.EnumWindows.argtypes = [EACH, w.LPARAM]
    BROWSER = ("Chrome_WidgetWin", "MozillaWindow")

    def _kind(h):
        b = ctypes.create_unicode_buffer(100)
        U.GetClassNameW(h, b, 100)
        return b.value

    def _title(h):
        a = ctypes.create_unicode_buffer(300)
        U.GetWindowTextW(h, a, 300)
        return a.value

    def _process(h):
        p = w.DWORD()
        U.GetWindowThreadProcessId(h, ctypes.byref(p))
        return p.value

    def _windows():
        """The open windows that have a title, the front one first. Windows keeps some more that nobody can see."""
        out, dwm = [], ctypes.WinDLL("dwmapi")
        dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, V, w.DWORD]

        def cloaked(h):
            x = w.DWORD()
            return not dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(x), 4) and x.value
        U.EnumWindows(EACH(lambda h, _: bool(out.append(h) or True) if U.IsWindowVisible(h) and _title(h) and _kind(h) != "IgrisBar" and not cloaked(h) else True), 0)
        return out

    def _program(h):
        """The file of the program that owns this window."""
        k = ctypes.WinDLL("kernel32")
        k.OpenProcess.restype, k.OpenProcess.argtypes, k.CloseHandle.argtypes = V, [w.DWORD, I, w.DWORD], [V]
        k.QueryFullProcessImageNameW.argtypes = [V, w.DWORD, w.LPWSTR, V]
        p, b, n = k.OpenProcess(0x1000, 0, _process(h)), ctypes.create_unicode_buffer(600), w.DWORD(600)
        try:
            return b.value if p and k.QueryFullProcessImageNameW(p, 0, b, ctypes.byref(n)) else ""
        finally:
            if p:
                k.CloseHandle(p)

    def _aware():
        try:
            U.SetThreadDpiAwarenessContext.argtypes = [V]
            U.SetThreadDpiAwarenessContext(V(-4))
        except AttributeError:
            pass

    def _jpeg(gdi, image, width, height, to_width):
        """Save a GDI+ image as JPEG, made smaller when it is wide."""
        d, k = gdi.dll, min(1, to_width / max(width, height * 1.3))
        sw, sh = max(1, int(width * k)), max(1, int(height * k))
        small, gr, clsid = V(), V(), (ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex("01f47c55041ad3119a730000f81ef32e"))
        out, good = paths.home() / f"eyes-{time.time_ns()}.jpg", w.LONG(QUALITY)
        how = Save(1, Want((ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex("b5e45b1d4afa2d459cdd5db35105e7eb")), 1, 4, ctypes.cast(ctypes.byref(good), V)))
        d.GdipCreateBitmapFromScan0(sw, sh, 0, 0x21808, None, ctypes.byref(small))
        d.GdipGetImageGraphicsContext(small, ctypes.byref(gr))
        d.GdipSetInterpolationMode(gr, 7)
        d.GdipDrawImageRectI.argtypes = [V, V, I, I, I, I]
        d.GdipSaveImageToFile.argtypes = [V, w.LPCWSTR, V, V]
        d.GdipSetInterpolationMode.argtypes = [V, I]
        d.GdipDrawImageRectI(gr, image, 0, 0, sw, sh)
        try:
            if d.GdipSaveImageToFile(small, str(out), ctypes.byref(clsid), ctypes.byref(how)):
                raise OSError("the picture could not be made")
            return out.read_bytes()
        finally:
            d.GdipDeleteGraphics(gr)
            d.GdipDisposeImage(small)
            out.unlink(missing_ok=True)

    def shrink(path) -> bytes:
        """A photo, small enough for the brain and without its hidden data."""
        gdi, img, a, b = paint.Gdi(), V(), w.UINT(), w.UINT()
        d = gdi.dll
        d.GdipLoadImageFromFile.argtypes = [w.LPCWSTR, ctypes.POINTER(V)]
        if d.GdipLoadImageFromFile(str(path), ctypes.byref(img)):
            raise OSError("I cannot read this picture.")
        for f, v in ((d.GdipGetImageWidth, a), (d.GdipGetImageHeight, b)):
            f.argtypes = [V, ctypes.POINTER(w.UINT)]
            f(img, ctypes.byref(v))
        try:
            return _jpeg(gdi, img, a.value, b.value, 1280)
        finally:
            d.GdipDisposeImage(img)

    def choose_photo() -> str:
        """Windows's own window for choosing a file. Returns '' when it is closed."""
        buf = ctypes.create_unicode_buffer(1024)
        o = Dialog(size=ctypes.sizeof(Dialog), filter="Photos\0*.jpg;*.jpeg;*.png\0\0", file=ctypes.cast(buf, V), maxf=1024, head="Choose the photo for Igris",
                   owner=U.GetForegroundWindow(), flags=0x80000 | 0x1000 | 0x800 | 0x8)
        f = ctypes.WinDLL("comdlg32").GetOpenFileNameW
        f.argtypes = [ctypes.POINTER(Dialog)]
        return buf.value if f(ctypes.byref(o)) else ""

    NAMES = names.Names()

    class Hands:
        def __init__(self):
            self.gdi, self.last = None, {"name": "", "secret": False}
            self.mine = None      # the window he works in. The Monarch may use another one meanwhile
            self.sent = self.touched = 0  # when he used the mouse or the keyboard himself, and when the Monarch did
            self.theirs = self.front = self.was = None
            self.pid, self.gone = 0, False
            self.open, self.began, self.job = {}, 0, ("", "")
            self.small, self.woken, self.names, self.down = b"", set(), NAMES, {}

        def begin(self):
            _aware()
            ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
            self.gdi = self.gdi or paint.Gdi()

        # ---- his own window, beside the one that the Monarch uses
        def stay(self):
            """From now on he works in the window that is in front."""
            h = U.GetForegroundWindow()
            self._take(h if h and _kind(h) != "IgrisBar" else next(iter(_windows()), None))

        def _take(self, h):
            self.mine, self.pid = h, _process(h) if h else 0

        def _next(self):
            """His window was closed: another one of the same program, or the one in front."""
            same = next((h for h in _windows() if self.pid and _process(h) == self.pid), None)
            self.gone = self.gone or not same
            self._take(same or U.GetForegroundWindow())

        def lost(self) -> bool:
            """Was his window closed, and is he in one now that he has not looked at? Asked once."""
            gone, self.gone = self.gone, False
            return gone

        def here(self):
            """His window, also when it is behind another one."""
            if self.mine and not (U.IsWindow(self.mine) and U.IsWindowVisible(self.mine)):
                self._next()
            if self.mine and U.IsIconic(self.mine):
                U.ShowWindow(self.mine, 4)  # visible again, but the keyboard stays with the Monarch
            return self.mine or U.GetForegroundWindow()

        def behind(self):
            """Is another window in front of his?"""
            return bool(self.mine) and U.GetForegroundWindow() != self.mine

        def away(self) -> float:
            """Seconds since the Monarch touched the mouse or the keyboard. What Igris does himself does not count."""
            last = Last(8)
            now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            if U.GetLastInputInfo(ctypes.byref(last)) and last.time > self.sent + 20:
                self.touched = last.time
            return (now - self.touched) / 1000

        def _mine_now(self):
            self.sent = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF

        @staticmethod
        def _front(h):
            """Bring a window to the front. Windows allows it only to the program that was used last, so he asks as that one."""
            if not h or U.GetForegroundWindow() == h:
                return bool(h)
            me, other = ctypes.windll.kernel32.GetCurrentThreadId(), U.GetWindowThreadProcessId(U.GetForegroundWindow(), None)
            for again in (False, True):
                if again:
                    U.keybd_event(0xE8, 0, 0, 0)  # a key that means nothing
                    U.keybd_event(0xE8, 0, 2, 0)
                U.AttachThreadInput(me, other, True)
                U.BringWindowToTop(h)
                U.SetForegroundWindow(h)
                U.AttachThreadInput(me, other, False)
                for _ in range(15):
                    if U.GetForegroundWindow() == h:
                        return True
                    time.sleep(.01)
            return False

        @contextlib.contextmanager
        def borrow(self, halt):
            """The real mouse and keyboard for a moment, for programs that take nothing else. He waits for a tiny pause of the Monarch's hands, and puts everything back."""
            end = time.time() + 3
            while self.away() < .3 and time.time() < end and not halt.wait(.02):
                pass
            busy, front, spot, began = self.away() < 5, U.GetForegroundWindow(), self._mouse(), time.time()
            if not self._front(self.here()):
                raise OSError("his window did not come to the front")
            self._mine_now()
            try:
                yield
            finally:
                self._mine_now()
                if front and front != self.mine and U.IsWindow(front) and _kind(front) != "IgrisBar":
                    time.sleep(.03)
                    self.theirs = front
                if busy or self.theirs:
                    U.SetCursorPos(*spot)
                self._back()
                log.info("hands: had the mouse and keyboard for %.2f s", time.time() - began)

        def _back(self):
            """The Monarch's window comes to the front again."""
            if self.theirs and U.IsWindow(self.theirs):
                self._front(self.theirs)
                self._mine_now()
            self.theirs = None

        def _follow(self):
            """Did his last step open another window? Then that one is his now. A window that the Monarch opened is not."""
            do, text = self.job
            f, alive = U.GetForegroundWindow(), self.mine and U.IsWindow(self.mine) and U.IsWindowVisible(self.mine)
            if not f or f == self.mine and do not in ("open_app", "open_page"):
                return False
            self.away()
            quiet = self.touched < self.began  # nobody else has done anything since the step began
            words = [x for x in text.lower().split() if x not in ("google", "microsoft", "app")]
            there = do == "open_app" and alive and self.mine != self.was  # he is in the app already, and an old window of the same app is not wanted
            fits = lambda h: do == "open_page" and _kind(h).startswith(BROWSER) or do == "open_app" and words and all(x in _title(h).lower() for x in words) or h not in self.open and alive and _process(h) == _process(self.mine)
            own = lambda h: _kind(h) not in ("IgrisBar", "Shell_TrayWnd", "Progman", "WorkerW", "XamlExplorerHostIslandWindow")
            late = do == "open_app" and (ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF) - self.began > 1200  # it was open already and could not come to the front
            hit = f if f != self.mine and own(f) and (quiet and f != self.front or fits(f)) else next((h for h in _windows() if h != self.mine and fits(h) and (late and not there or self.open.get(h) != _title(h))), None)
            if not hit and not alive:
                self._next()
                self.small = b""
                return True
            if not hit or hit == self.mine:
                return False
            log.info("hands: now in another window (%s)", "the front one" if hit == f else "behind")
            self._take(hit)
            self.open = {h: _title(h) for h in _windows()}
            self.small = b""
            if self.front and self.front != hit and U.GetForegroundWindow() == hit and self.away() < (1.5 if self.front == self.was else 20):  # it came up over the Monarch's work
                self.theirs = self.front
                self._back()
            return True

        # ---- without mouse and keyboard
        def press(self, thing, do) -> bool:
            """Press it through Windows itself. False when this program does not take that."""
            if not thing.get("ref") or do == "right_click" or thing["kind"] == "field":
                return False
            return self.names.ask("press", thing["ref"], thing["kind"], do == "double_click", most=1.2) is not False  # no answer: it was pressed and has opened something that holds it up

        def fill(self, thing, text) -> bool:
            """Write into a field through Windows itself. What stands in a small field is replaced, a long text gets the words at its end."""
            if not thing.get("ref") or thing["kind"] != "field":
                return False
            if thing["rect"][3] - thing["rect"][1] >= 70 and self.names.ask("add", thing["ref"], text, most=3):
                return True
            return (thing["rect"][3] - thing["rect"][1] < 70 or not thing.get("value")) and bool(self.names.ask("fill", thing["ref"], text, most=1.5))

        def fresh(self, thing):
            """The same thing in a new list, because the old one may be gone."""
            return next((x for x in self.things()[0] if x["name"] == thing["name"] and x["kind"] == thing["kind"] and abs(x["y"] - thing["y"]) < 60), None)

        def enter(self, thing) -> bool:
            """Enter in this field alone, without the real keyboard. Only older programs take that."""
            now = self.fresh(thing)
            return bool(now and self.names.ask("enter", now["ref"], most=.6))

        def keyboard(self, thing):
            """Inside borrow(): this field, from a new list, gets the keyboard."""
            return bool(thing and self.names.ask("keyboard", thing["ref"], most=.6))

        def things(self):
            """(what can be pressed or filled in, the words on the screen), straight from Windows."""
            return self.names.things(self.here())

        def at(self, x, y):
            """The thing that is at this point now, or None."""
            if self.behind():
                h = U.GetAncestor(U.WindowFromPoint(w.POINT(x, y)), 2)
                if h != self.mine and _process(h) != _process(self.mine):
                    return None  # the Monarch's window is there
            return self.names.ask("point", x, y, most=.6)

        def focus(self):
            """The field where the keyboard is, or None."""
            return self.names.ask("focus", most=.4)

        def mouse(self):
            return self._mouse()

        @staticmethod
        def window_at(x, y) -> str:
            """Title and kind of the window at this point, also when it is not in front."""
            h, a, b = U.GetAncestor(U.WindowFromPoint(w.POINT(x, y)), 2), ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
            U.GetWindowTextW(h, a, 300)
            U.GetClassNameW(h, b, 100)
            return f"{a.value} | {b.value}"

        def pressed(self):
            """Which of these went down since the last question: both mouse buttons, Enter and Tab. Other keys are never asked for."""
            out = set()
            for code, name in ((1, "click"), (2, "right_click"), (13, "enter"), (9, "tab")):
                state = U.GetAsyncKeyState(code)
                down = bool(state & 0x8000)
                if down and not self.down.get(code) or state & 1 and not down and not self.down.get(code):
                    out.add(name)
                self.down[code] = down
            return out

        def tiny(self) -> bytes:
            """The screen as 96 x 54 grey dots, enough to see that something changed."""
            sw, sh = self.size()
            screen = U.GetDC(None)
            dc, bmp = G.CreateCompatibleDC(screen), G.CreateCompatibleBitmap(screen, 96, 54)
            old = G.SelectObject(dc, bmp)
            try:
                G.SetStretchBltMode(dc, 4)
                if self.behind():  # only his own window counts, the Monarch's work changes all the time
                    with self._printed(screen) as (page, pw, ph):
                        G.StretchBlt(dc, 0, 0, 96, 54, page, 0, 0, pw, ph, 0x00CC0020)
                else:
                    G.StretchBlt(dc, 0, 0, 96, 54, screen, 0, 0, sw, sh, 0x00CC0020)
                buf = ctypes.create_string_buffer(96 * 54 * 4)
                G.GetBitmapBits(bmp, len(buf), buf)
                return buf.raw[1::4]
            finally:
                G.SelectObject(dc, old)
                G.DeleteObject(bmp)
                G.DeleteDC(dc)
                U.ReleaseDC(None, screen)

        @contextlib.contextmanager
        def _printed(self, screen):
            """A picture of his window alone, also when it is behind another one: (where it is drawn, width, height)."""
            r = w.RECT()
            U.GetWindowRect(self.here(), ctypes.byref(r))
            pw, ph = max(1, r.right - r.left), max(1, r.bottom - r.top)
            dc, bmp = G.CreateCompatibleDC(screen), G.CreateCompatibleBitmap(screen, pw, ph)
            old = G.SelectObject(dc, bmp)
            try:
                if not U.IsHungAppWindow(self.mine):
                    U.PrintWindow(self.mine, dc, 2)
                yield dc, pw, ph
            finally:
                G.SelectObject(dc, old)
                G.DeleteObject(bmp)
                G.DeleteDC(dc)

        @staticmethod
        def same(a, b):
            return len(a) == len(b) and sum(abs(x - y) > 6 for x, y in zip(a, b)) < 4

        def mark(self, do="", text=""):
            """Remember the screen as it is before a step."""
            self.away()
            self.job, self.open, self.front, self.was = (do, text), {h: _title(h) for h in _windows()}, U.GetForegroundWindow(), self.mine
            self.began = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            self.small = self.tiny()

        def settle(self, halt, most, calm_for=2) -> bool:
            """Wait only as long as the screen needs: until it has changed and then stands still. Returns whether it changed."""
            end, last, calm, changed = time.time() + most, self.small, 0, False
            need = calm_for if most < 2 else 5 if most < 6 else 9  # a new page is often empty for a moment
            while time.time() < end and not halt.wait(.05):
                if self._follow():
                    changed = True
                now = self.tiny()
                changed = changed or not self.same(now, self.small)
                calm = calm + 1 if self.same(now, last) else 0
                last = now
                if calm >= need and (changed or end - time.time() < most * .6):
                    break
            return changed

        @staticmethod
        def _mouse():
            p = w.POINT()
            U.GetCursorPos(ctypes.byref(p))
            return p.x, p.y

        @staticmethod
        def size():
            return U.GetSystemMetrics(0), U.GetSystemMetrics(1)

        def look(self) -> bytes:
            sw, sh = self.size()
            screen = U.GetDC(None)
            dc, bmp = G.CreateCompatibleDC(screen), G.CreateCompatibleBitmap(screen, sw, sh)
            old, img = G.SelectObject(dc, bmp), V()
            try:
                if self.behind():
                    r = w.RECT()
                    U.GetWindowRect(self.here(), ctypes.byref(r))
                    with self._printed(screen) as (page, pw, ph):
                        G.BitBlt(dc, r.left, r.top, pw, ph, page, 0, 0, 0x00CC0020)
                else:
                    G.BitBlt(dc, 0, 0, sw, sh, screen, 0, 0, 0x00CC0020)
                G.SelectObject(dc, old)
                self.gdi.dll.GdipCreateBitmapFromHBITMAP.argtypes = [V, V, ctypes.POINTER(V)]
                if self.gdi.dll.GdipCreateBitmapFromHBITMAP(bmp, None, ctypes.byref(img)):
                    raise OSError("no picture of the screen")
                return _jpeg(self.gdi, img, sw, sh, WIDE)
            finally:
                if img:
                    self.gdi.dll.GdipDisposeImage(img)
                G.DeleteObject(bmp)
                G.DeleteDC(dc)
                U.ReleaseDC(None, screen)

        def window(self) -> str:
            """Title and kind of his window, or of the one in front when he has none."""
            h = self.here()
            return f"{_title(h)} | {_kind(h)}"

        def under(self, x, y) -> dict:
            """The real name of the thing at this point, and whether it is a password field."""
            out = {"name": "", "secret": False}
            front = U.GetForegroundWindow()
            for turn in range(1 if front in self.woken else 2):  # a browser wakes this up on the first question
                obj, child = V(), Variant()
                if A.AccessibleObjectFromPoint(w.POINT(x, y), ctypes.byref(obj), ctypes.byref(child)) or not obj:
                    break
                table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(V))[0], ctypes.POINTER(V))
                name, state = V(), Variant()
                if ctypes.WINFUNCTYPE(ctypes.c_long, V, Variant, ctypes.POINTER(V))(table[10])(obj, child, ctypes.byref(name)) == 0 and name:
                    out["name"] = " ".join(ctypes.wstring_at(name).split())[:120]
                    free = ctypes.WinDLL("oleaut32").SysFreeString
                    free.argtypes = [V]
                    free(name)
                if ctypes.WINFUNCTYPE(ctypes.c_long, V, Variant, ctypes.POINTER(Variant))(table[14])(obj, child, ctypes.byref(state)) == 0 and state.vt == 3:
                    out["secret"] = bool(state.v & 0x20000000)
                ctypes.WINFUNCTYPE(ctypes.c_ulong, V)(table[2])(obj)
                if not turn and front not in self.woken:
                    time.sleep(.2)
            self.woken.add(front)
            self.last = out
            return out

        def secret(self) -> bool:
            """Is the keyboard in a password field?"""
            now = self.names.ask("focus", most=.5)
            if now:
                return now["secret"]
            g = Gui(ctypes.sizeof(Gui))
            plain = U.GetGUIThreadInfo(0, ctypes.byref(g)) and g.focus and self._edit(g.focus) and U.GetWindowLongW(g.focus, -16) & 0x20
            return bool(plain or self.last["secret"])

        @staticmethod
        def _edit(h):
            b = ctypes.create_unicode_buffer(60)
            U.GetClassNameW(h, b, 60)
            return "edit" in b.value.lower()

        def click(self, x, y, kind):
            """False when a person moves the mouse at this moment, so the click would go somewhere else."""
            seen = set()
            for _ in range(4):
                U.SetCursorPos(x, y)
                time.sleep(.02)
                seen.add(self._mouse())
                if abs(self._mouse()[0] - x) + abs(self._mouse()[1] - y) < 4:
                    break
            else:
                if len(seen) > 1:
                    return False
            down, up = (8, 16) if kind == "right_click" else (2, 4)
            for _ in range(2 if kind == "double_click" else 1):
                U.mouse_event(down, 0, 0, 0, 0)
                time.sleep(.02)
                U.mouse_event(up, 0, 0, 0, 0)
                time.sleep(.03)

        @staticmethod
        def _send(*keys):
            n = (Input * len(keys))(*(Input(1, Key(vk, scan, flags)) for vk, scan, flags in keys))
            if U.SendInput(len(keys), ctypes.byref(n), ctypes.sizeof(Input)) != len(keys):
                raise OSError("Windows did not take the keys")

        def type(self, text):
            units = text.encode("utf-16-le")
            for i in range(0, len(units), 2):
                c = units[i] | units[i + 1] << 8
                self._send((0, c, 4), (0, c, 6))
                if i % 24 == 22:
                    time.sleep(.01)

        def key(self, name):
            codes = [CODES[k] for k in name.split("+")]
            self._send(*[(c, 0, 1 if c in FAR else 0) for c in codes], *[(c, 0, 3 if c in FAR else 2) for c in reversed(codes)])

        def clear(self):
            """Mark everything in a small field, so that the next word takes its place. Older programs do not know Ctrl+A."""
            self._send((0x23, 0, 1), (0x23, 0, 3), (0x10, 0, 0), (0x24, 0, 1), (0x24, 0, 3), (0x10, 0, 2))

        def scroll(self, down, at):
            if at:
                U.SetCursorPos(*at)
            for _ in range(5):
                U.mouse_event(0x800, 0, 0, w.DWORD(-120 if down else 120), 0)
                time.sleep(.015)

        def page(self, url):
            self.last = {"name": "", "secret": False}
            f = U.GetForegroundWindow()
            if self.away() < 20 and f != self.mine and _kind(f).startswith(BROWSER) and (exe := _program(f)):  # the Monarch reads in this browser, so he takes a window of his own
                subprocess.Popen([exe, "-new-window" if "firefox" in exe.lower() else "--new-window", url])
            else:
                open_page(url)

        def app(self, name):
            self.last = {"name": "", "secret": False}
            return "opened " + n if (n := open_app(name)) else "there is no such app"
