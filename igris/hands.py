"""Igris's hands and eyes on the laptop: the picture of the screen, mouse, keyboard, apps and pages. Windows only."""
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import paths

WIDE = 1280    # the picture for the brain is made this wide at most
QUALITY = 58   # and this good: small pictures travel faster, and one company takes no big ones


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
                                  (U, "WindowFromPoint", w.HWND, [w.POINT]), (U, "GetAncestor", w.HWND, [w.HWND, w.UINT]), (U, "GetAsyncKeyState", ctypes.c_short, [I]),
                                  (A, "AccessibleObjectFromPoint", ctypes.c_long, [w.POINT, ctypes.POINTER(V), ctypes.POINTER(Variant)])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    CODES = {"enter": 13, "backspace": 8, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
             "down": 0x28, "f5": 0x74, "tab": 9, "ctrl": 0x11, "alt": 0x12, **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"}}
    FAR = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28}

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
            self.gdi, self.spot, self.last = None, None, {"name": "", "secret": False}  # spot: where he left the mouse
            self.small, self.woken, self.names, self.down = b"", set(), NAMES, {}

        def begin(self):
            _aware()
            ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
            self.gdi = self.gdi or paint.Gdi()
            self.spot = self._mouse()

        def rest(self):
            self.spot = self._mouse()

        def things(self):
            """(what can be pressed or filled in, the words on the screen), straight from Windows."""
            return self.names.things()

        def at(self, x, y):
            """The thing that is at this point now, or None."""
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
                G.StretchBlt(dc, 0, 0, 96, 54, screen, 0, 0, sw, sh, 0x00CC0020)
                buf = ctypes.create_string_buffer(96 * 54 * 4)
                G.GetBitmapBits(bmp, len(buf), buf)
                return buf.raw[1::4]
            finally:
                G.SelectObject(dc, old)
                G.DeleteObject(bmp)
                G.DeleteDC(dc)
                U.ReleaseDC(None, screen)

        @staticmethod
        def same(a, b):
            return len(a) == len(b) and sum(abs(x - y) > 6 for x, y in zip(a, b)) < 4

        def mark(self):
            """Remember the screen as it is before a step."""
            self.small = self.tiny()

        def settle(self, halt, most, calm_for=2) -> bool:
            """Wait only as long as the screen needs: until it has changed and then stands still. Returns whether it changed."""
            end, last, calm, changed = time.time() + most, self.small, 0, False
            need = calm_for if most < 2 else 5 if most < 6 else 9  # a new page is often empty for a moment
            while time.time() < end and not halt.wait(.05):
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

        def taken(self):
            """True when a person moved the mouse since the last step."""
            x, y = self._mouse()
            return abs(x - self.spot[0]) + abs(y - self.spot[1]) > 200

        @staticmethod
        def size():
            return U.GetSystemMetrics(0), U.GetSystemMetrics(1)

        def look(self) -> bytes:
            sw, sh = self.size()
            screen = U.GetDC(None)
            dc, bmp = G.CreateCompatibleDC(screen), G.CreateCompatibleBitmap(screen, sw, sh)
            old, img = G.SelectObject(dc, bmp), V()
            try:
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

        @staticmethod
        def window() -> str:
            """Title and kind of the window in front."""
            h, a, b = U.GetForegroundWindow(), ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
            U.GetWindowTextW(h, a, 300)
            U.GetClassNameW(h, b, 100)
            return f"{a.value} | {b.value}"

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
            U.SetCursorPos(x, y)
            time.sleep(.02)
            down, up = (8, 16) if kind == "right_click" else (2, 4)
            for _ in range(2 if kind == "double_click" else 1):
                U.mouse_event(down, 0, 0, 0, 0)
                time.sleep(.02)
                U.mouse_event(up, 0, 0, 0, 0)
                time.sleep(.03)
            self.spot = x, y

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
                self.spot = at
            for _ in range(5):
                U.mouse_event(0x800, 0, 0, w.DWORD(-120 if down else 120), 0)
                time.sleep(.015)

        def page(self, url):
            self.last = {"name": "", "secret": False}
            open_page(url)

        def app(self, name):
            self.last = {"name": "", "secret": False}
            return "opened " + n if (n := open_app(name)) else "there is no such app"
