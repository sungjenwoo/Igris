"""Reads the real names of buttons, fields and links in a window, with their exact places. Windows only.

Windows keeps this list for people who cannot see the screen (UI Automation). Igris uses it so that he presses a button by its
name and not by a guess from a picture. Everything runs in its own thread, because a program that hangs would hold him up."""
import ctypes
import logging
import queue
import re
import sys
import threading
import time

log = logging.getLogger("igris")
KINDS = {50000: "button", 50031: "button", 50002: "box", 50003: "list", 50004: "field", 50005: "link", 50007: "item", 50011: "menu", 50013: "choice", 50015: "slider", 50019: "tab",
         50024: "item", 50029: "item", 50030: "page", 50020: "text"}
MOST = 90  # things in one list


def tidy(rows, width, height):
    """The things a person could press now, in reading order, without doubles: (things, words on the screen)."""
    things, words, seen = [], [], set()
    for r in sorted(rows, key=lambda r: (r["rect"][1] // 14, r["rect"][0])):
        x1, y1, x2, y2 = r["rect"]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(width, x2), min(height, y2)
        name = " ".join(r["name"].split())
        if x2 - x1 < 4 or y2 - y1 < 4 or not (name or r["kind"] == "field"):
            continue
        if r["kind"] in ("text", "page"):
            if r["kind"] == "text" and name not in seen:
                words.append(name)
                seen.add(name)
            continue
        at = (name, x1 // 12, y1 // 12)
        if at in seen or (x2 - x1) * (y2 - y1) > width * height * .6 and r["kind"] != "field":
            continue
        seen.add(at)
        things.append({**r, "name": name[:100], "value": "" if r["secret"] else " ".join(r["value"].split())[:80], "rect": (x1, y1, x2, y2), "x": (x1 + x2) // 2, "y": (y1 + y2) // 2})
    if len(things) > MOST:  # fields first, because there are few of them and they matter
        few = sorted(range(len(things)), key=lambda i: (things[i]["kind"] not in ("field", "button", "tab", "menu"), i))[:MOST]
        things = [things[i] for i in sorted(few)]
    return things, words


if sys.platform == "win32":
    from ctypes import wintypes as w

    V, I = ctypes.c_void_p, ctypes.c_int
    OLE, AUT, U = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32"), ctypes.WinDLL("user32")
    AUT.SysFreeString.argtypes, AUT.SysAllocString.argtypes, AUT.SysAllocString.restype = [V], [w.LPCWSTR], V
    AUT.VariantClear.argtypes = [V]
    OLE.CoCreateInstance.argtypes = [V, V, w.DWORD, V, V]
    U.GetForegroundWindow.restype = w.HWND
    U.GetWindowThreadProcessId.argtypes = [w.HWND, V]
    U.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, I]
    U.IsWindowVisible.argtypes = [w.HWND]
    EACH = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    U.EnumThreadWindows.argtypes = [w.DWORD, EACH, w.LPARAM]

    class Variant(ctypes.Structure):
        _fields_ = [("vt", w.WORD), ("r", w.WORD * 3), ("v", ctypes.c_longlong), ("v2", ctypes.c_longlong)]

    def _id(text):
        out = (ctypes.c_ubyte * 16)()
        OLE.CLSIDFromString(text, out)
        return out

    def _do(obj, at, *pairs):
        """Call function number `at` of a COM object with (type, value) pairs. Returns 0 when it went well."""
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(V))[0], ctypes.POINTER(V))
        return ctypes.WINFUNCTYPE(ctypes.c_long, V, *[t for t, _ in pairs])(table[at])(obj, *[v for _, v in pairs])

    def _get(obj, at, *pairs):
        """The same for functions that give back another object."""
        out = V()
        if _do(obj, at, *pairs, (V, ctypes.byref(out))) or not out:
            return None
        return out

    def _free(obj):
        if obj:
            _do(obj, 2)

    class Reader:
        """Lives in the reading thread."""
        def __init__(self):
            try:  # the same exact places as on the screen, also when Windows makes things bigger
                U.SetThreadDpiAwarenessContext.argtypes = [V]
                U.SetThreadDpiAwarenessContext(V(-4))
            except AttributeError:
                pass
            OLE.CoInitializeEx(None, 0)
            self.a = V()
            for clsid, iid in (("{e22ad333-b25f-460c-83d0-0581107395c9}", "{34723aff-0c9d-49d0-9896-7ab52df8cd8a}"), ("{ff48dba4-60ef-4201-aa87-54103eef594e}", "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")):
                if not OLE.CoCreateInstance(_id(clsid), None, 1, _id(iid), ctypes.byref(self.a)):
                    break
            if not self.a:
                raise OSError("Windows did not give the list of names")
            self.keep = _get(self.a, 20)  # what Windows shall send along with every thing it finds
            for p in (30001, 30003, 30005, 30008, 30010, 30012, 30019, 30045):
                _do(self.keep, 3, (I, p))
            _do(self.keep, 11, (I, 0))
            seen = _get(self.a, 23, (I, 30022), (Variant, Variant(vt=11, v=0)))     # on the screen
            on = _get(self.a, 23, (I, 30010), (Variant, Variant(vt=11, v=0xFFFF)))  # and not greyed out
            kinds = (V * len(KINDS))(*[_get(self.a, 23, (I, 30003), (Variant, Variant(vt=3, v=k))) for k in KINDS])
            any_kind = _get(self.a, 30, (V, kinds), (I, len(KINDS)))
            self.rule = _get(self.a, 25, (V, _get(self.a, 25, (V, seen), (V, on))), (V, any_kind))
            self.woken = set()

        def _text(self, e, at):
            out = V()
            if _do(e, at, (V, ctypes.byref(out))) or not out:
                return ""
            try:
                return ctypes.wstring_at(out)
            finally:
                AUT.SysFreeString(out)

        def _number(self, e, at):
            out = I()
            return 0 if _do(e, at, (V, ctypes.byref(out))) else out.value

        def _one(self, e):
            r, v = w.RECT(), Variant()
            _do(e, 75, (V, ctypes.byref(r)))
            value = ""
            if not _do(e, 12, (I, 30045), (V, ctypes.byref(v))) and v.vt == 8 and v.v:
                value = ctypes.wstring_at(v.v)[:300]
            AUT.VariantClear(ctypes.byref(v))
            kind = KINDS.get(self._number(e, 53), "thing")
            if kind == "page" and re.match(r"edit|rich|scintilla|_wwg", self._text(e, 62), re.I):
                kind = "field"  # the big white area of Notepad, WordPad or Word
            return {"kind": kind, "name": self._text(e, 55)[:300], "value": value, "rect": (r.left, r.top, r.right, r.bottom),
                    "secret": bool(self._number(e, 67)), "focus": bool(self._number(e, 58))}

        def _all(self, hwnd):
            root = _get(self.a, 6, (w.HWND, hwnd))
            if not root:
                return []
            found, out = _get(root, 8, (I, 4), (V, self.rule), (V, self.keep)), []
            if found:
                for i in range(min(self._number(found, 3), 1500)):
                    e = _get(found, 4, (I, i))
                    if e:
                        out.append(self._one(e))
                        _free(e)
            _free(found)
            _free(root)
            return out

        def window(self, hwnd):
            """Everything in this window and in its open menus."""
            hwnds, me = [hwnd], U.GetWindowThreadProcessId(hwnd, None)
            U.EnumThreadWindows(me, EACH(lambda h, _: bool(hwnds.append(h) or True) if h != hwnd and U.IsWindowVisible(h) else True), 0)
            kind = ctypes.create_unicode_buffer(60)
            U.GetClassNameW(hwnd, kind, 60)
            rows = self._all(hwnd)
            for _ in range(4):  # a browser makes its list only after the first question
                if hwnd in self.woken or not kind.value.startswith(("Chrome_WidgetWin", "MozillaWindow")) or any(r["kind"] == "link" for r in rows) or sum(r["kind"] == "text" for r in rows) > 8:
                    break
                time.sleep(.2)
                rows = self._all(hwnd)
            self.woken.add(hwnd)
            for h in hwnds[1:4]:
                rows += self._all(h)
            return rows

        def point(self, x, y):
            e = _get(self.a, 11, (w.POINT, w.POINT(x, y)), (V, self.keep))
            out = self._one(e) if e else None
            _free(e)
            return out

        def focus(self):
            e = _get(self.a, 12, (V, self.keep))
            out = self._one(e) if e else None
            _free(e)
            return out

    class Names:
        """Asks the reading thread and never waits long for it."""
        def __init__(self):
            self.q = None

        def _work(self, q):
            try:
                r = Reader()
            except OSError:
                log.exception("names")
                r = None
            while (job := q.get()) is not None:
                what, args, box = job
                try:
                    box.put(getattr(r, what)(*args) if r else None)
                except OSError:
                    box.put(None)

        def ask(self, what, *args, most=1.5):
            if not self.q:
                self.q = queue.Queue()
                threading.Thread(target=self._work, args=(self.q,), daemon=True).start()
            box = queue.Queue()
            self.q.put((what, args, box))
            try:
                return box.get(timeout=most)
            except queue.Empty:
                log.info("names: %s took too long", what)
                self.q.put(None)  # this thread ends when the hanging program lets it go, and the next question gets a new one
                self.q = None
                return None

        def things(self, hwnd=None, most=1.5):
            """(things that can be pressed or filled in, words on the screen) of the window in front."""
            rows = self.ask("window", hwnd or U.GetForegroundWindow(), most=most)
            return tidy(rows or [], U.GetSystemMetrics(0), U.GetSystemMetrics(1))
