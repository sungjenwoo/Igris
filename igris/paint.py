"""Draws Igris's bar: a steel visor with two eyes and a red plume. It uses GDI+, which every Windows has.

paint() only draws what it is told, so the bar can become an animated character later without touching bar.py.
"""
import ctypes
import math
import sys
from ctypes import POINTER, byref, c_float, c_int, c_uint, c_void_p, c_wchar_p

W, H = 660, 440            # the canvas, in units of a normal 100% screen
BAR = (50, 346, 560, 70)   # x, y, width, height of the visor
TEXT = (168, 346, 412, 70)  # where the words stand in it
SIZE, WORDS = 20, 18       # letter sizes in the bar and in the bubble


class Pt(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float)]


class Box(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float), ("w", c_float), ("h", c_float)]


class _Start(ctypes.Structure):
    _fields_ = [("version", c_uint), ("debug", c_void_p), ("no_thread", c_int), ("no_codecs", c_int)]


P = c_void_p
_CALLS = {
    "GdipCreateBitmapFromScan0": [c_int, c_int, c_int, c_int, P, POINTER(P)], "GdipGetImageGraphicsContext": [P, POINTER(P)],
    "GdipDisposeImage": [P], "GdipDeleteGraphics": [P], "GdipSetSmoothingMode": [P, c_int], "GdipSetTextRenderingHint": [P, c_int],
    "GdipGraphicsClear": [P, c_uint], "GdipScaleWorldTransform": [P, c_float, c_float, c_int], "GdipFlush": [P, c_int],
    "GdipCreatePath": [c_int, POINTER(P)], "GdipDeletePath": [P], "GdipClosePathFigure": [P],
    "GdipAddPathLine": [P, c_float, c_float, c_float, c_float], "GdipAddPathBezier": [P] + [c_float] * 8,
    "GdipAddPathArc": [P] + [c_float] * 6, "GdipAddPathEllipse": [P] + [c_float] * 4,
    "GdipFillPath": [P, P, P], "GdipDrawPath": [P, P, P], "GdipCreateSolidFill": [c_uint, POINTER(P)], "GdipDeleteBrush": [P],
    "GdipCreateLineBrush": [POINTER(Pt), POINTER(Pt), c_uint, c_uint, c_int, POINTER(P)],
    "GdipCreatePathGradientFromPath": [P, POINTER(P)], "GdipSetPathGradientCenterColor": [P, c_uint],
    "GdipSetPathGradientSurroundColorsWithCount": [P, POINTER(c_uint), POINTER(c_int)],
    "GdipCreatePen1": [c_uint, c_float, c_int, POINTER(P)], "GdipDeletePen": [P],
    "GdipCreateFontFamilyFromName": [c_wchar_p, P, POINTER(P)], "GdipGetGenericFontFamilySansSerif": [POINTER(P)],
    "GdipCreateFont": [P, c_float, c_int, c_int, POINTER(P)], "GdipDeleteFont": [P],
    "GdipStringFormatGetGenericTypographic": [POINTER(P)], "GdipCloneStringFormat": [P, POINTER(P)], "GdipSetStringFormatFlags": [P, c_int],
    "GdipSetStringFormatTrimming": [P, c_int], "GdipSetStringFormatAlign": [P, c_int],
    "GdipDrawString": [P, c_wchar_p, c_int, P, POINTER(Box), P, P],
    "GdipMeasureString": [P, c_wchar_p, c_int, P, POINTER(Box), P, POINTER(Box), POINTER(c_int), POINTER(c_int)],
}


class Gdi:
    def __init__(self):
        self.dll = ctypes.WinDLL("gdiplus") if sys.platform == "win32" else ctypes.CDLL("libgdiplus.so.0")
        for name, args in _CALLS.items():
            f = getattr(self.dll, name)
            f.argtypes = [P if a is c_wchar_p else a for a in args] if sys.platform != "win32" else args
            f.restype = c_int
        self.dll.GdiplusStartup.argtypes = [POINTER(P), POINTER(_Start), P]
        token = P()
        if self.dll.GdiplusStartup(byref(token), byref(_Start(1, None, 0, 0)), None):
            raise OSError("GDI+ did not start")
        fam = P()
        for name in ("Segoe UI Variable Text", "Segoe UI", "Inter", None):
            if name and not self.dll.GdipCreateFontFamilyFromName(self.s(name), None, byref(fam)):
                break
            if not name:
                self.dll.GdipGetGenericFontFamilySansSerif(byref(fam))
        self.family, self.fonts = fam, {}
        base = P()
        self.dll.GdipStringFormatGetGenericTypographic(byref(base))
        self.one, self.many = P(), P()
        for f, flags, trim in ((self.one, 0x1000 | 0x800, 0), (self.many, 0x2000, 3)):  # one line with its spaces; many lines with ...
            self.dll.GdipCloneStringFormat(base, byref(f))
            self.dll.GdipSetStringFormatFlags(f, flags)
            self.dll.GdipSetStringFormatTrimming(f, trim)

    @staticmethod
    def s(text):
        """Text the way GDI+ wants it. Outside Windows a letter of wchar_t is too wide, so it is packed by hand."""
        return text if sys.platform == "win32" else ctypes.cast(ctypes.create_string_buffer(text.encode("utf-16-le") + b"\0\0"), P)

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = P()
            self.dll.GdipCreateFont(self.family, size, 0, 2, byref(self.fonts[size]))
        return self.fonts[size]


class Canvas:
    """One picture. bits is the memory of a 32-bit image, scale is the screen's zoom."""
    def __init__(self, gdi, bits, w, h, scale):
        self.g, self.d = gdi, gdi.dll
        self.img, self.gr = P(), P()
        self.d.GdipCreateBitmapFromScan0(w, h, w * 4, 0xE200B, bits, byref(self.img))
        self.d.GdipGetImageGraphicsContext(self.img, byref(self.gr))
        self.d.GdipSetSmoothingMode(self.gr, 4)
        self.d.GdipSetTextRenderingHint(self.gr, 4)
        self.d.GdipGraphicsClear(self.gr, 0)
        self.d.GdipScaleWorldTransform(self.gr, scale, scale, 0)

    def done(self):
        self.d.GdipFlush(self.gr, 1)
        self.d.GdipDeleteGraphics(self.gr)
        self.d.GdipDisposeImage(self.img)

    def shape(self, *steps):
        """('L', x, y, x, y, ...) for lines, ('C', eight numbers) for a curve."""
        p = P()
        self.d.GdipCreatePath(0, byref(p))
        for kind, *n in steps:
            if kind == "L":
                for i in range(0, len(n) - 2, 2):
                    self.d.GdipAddPathLine(p, *n[i:i + 4])
            else:
                self.d.GdipAddPathBezier(p, *n)
        self.d.GdipClosePathFigure(p)
        return p

    def rounded(self, x, y, w, h, r):
        p = P()
        self.d.GdipCreatePath(0, byref(p))
        for ax, ay, a in ((x, y, 180), (x + w - 2 * r, y, 270), (x + w - 2 * r, y + h - 2 * r, 0), (x, y + h - 2 * r, 90)):
            self.d.GdipAddPathArc(p, ax, ay, 2 * r, 2 * r, a, 90)
        self.d.GdipClosePathFigure(p)
        return p

    def fill(self, path, c1, c2=None, a=(0, 0), b=(0, 1)):
        br = P()
        if c2 is None:
            self.d.GdipCreateSolidFill(c1, byref(br))
        else:
            self.d.GdipCreateLineBrush(byref(Pt(*a)), byref(Pt(*b)), c1, c2, 3, byref(br))
        self.d.GdipFillPath(self.gr, br, path)
        self.d.GdipDeleteBrush(br)

    def line(self, path, color, width):
        pen = P()
        self.d.GdipCreatePen1(color, width, 2, byref(pen))
        self.d.GdipDrawPath(self.gr, pen, path)
        self.d.GdipDeletePen(pen)

    def drop(self, *paths):
        for p in paths:
            self.d.GdipDeletePath(p)

    def glow(self, cx, cy, rx, ry, color):
        p, br = P(), P()
        self.d.GdipCreatePath(0, byref(p))
        self.d.GdipAddPathEllipse(p, cx - rx, cy - ry, 2 * rx, 2 * ry)
        self.d.GdipCreatePathGradientFromPath(p, byref(br))
        self.d.GdipSetPathGradientCenterColor(br, color)
        edge, n = (c_uint * 1)(color & 0xFFFFFF), c_int(1)
        self.d.GdipSetPathGradientSurroundColorsWithCount(br, edge, byref(n))
        self.d.GdipFillPath(self.gr, br, p)
        self.d.GdipDeleteBrush(br)
        self.d.GdipDeletePath(p)

    def size(self, text, size, width=100000, height=1000, many=False):
        out, a, b = Box(), c_int(), c_int()
        self.d.GdipMeasureString(self.gr, self.g.s(text), len(text.encode("utf-16-le")) // 2, self.g.font(size), byref(Box(0, 0, width, height)),
                                 self.g.many if many else self.g.one, byref(out), byref(a), byref(b))
        return out.w, out.h

    def text(self, text, size, color, x, y, w, h, many=False, center=False):
        br, f = P(), self.g.many if many else self.g.one
        self.d.GdipCreateSolidFill(color, byref(br))
        self.d.GdipSetStringFormatAlign(f, 1 if center else 0)
        self.d.GdipDrawString(self.gr, self.g.s(text), len(text.encode("utf-16-le")) // 2, self.g.font(size), byref(Box(x, y, w, h)), f, br)
        self.d.GdipSetStringFormatAlign(f, 0)
        self.d.GdipDeleteBrush(br)


def argb(a, rgb):
    return (max(0, min(255, int(a))) << 24) | rgb


def _short(c, text, width):
    """The end of a long line matters most while he listens, so the beginning is cut."""
    if c.size(text, SIZE)[0] <= width:
        return text
    text = text[-120:]
    while text and c.size("... " + text, SIZE)[0] > width:
        text = text[1:]
    return "... " + text


def paint(c, m, t):
    """Draw the bar. m: mood, text, caret, hint, bubble, ask, focus, hover. t: seconds. Returns the places that can be pressed."""
    x, y, w, h = BAR
    mood = m["mood"]
    places = {"bar": (x, y, w, h)}

    # light under him
    beat = .5 + .5 * math.sin(t * (7 if mood == "thinking" else 1.6))
    c.glow(x + w / 2, y + h + 2, w * .53, 30, argb(70 + 50 * beat, 0xE0233C))

    # plume: it moves a little, as in a slow wind
    s = math.sin(t * 1.3) * 5
    back = c.shape(("C", x + 52, y + 4, x + 70, y - 42, x + 150, y - 50 + s, x + 226, y - 14 + s), ("C", x + 226, y - 14 + s, x + 176, y - 22, x + 140, y - 12, x + 120, y + 6))
    front = c.shape(("C", x + 44, y + 4, x + 56, y - 30, x + 116, y - 40 + s * .6, x + 176, y - 12 + s * .8), ("C", x + 176, y - 12 + s * .8, x + 136, y - 14, x + 112, y - 8, x + 96, y + 6))
    c.fill(back, 0xFF6D0B1B)
    c.fill(front, 0xFFE0263F, 0xFF8E1024, (x + 44, y - 36), (x + 176, y + 6))
    c.drop(back, front)

    # visor
    body = c.shape(("L", x + 30, y, x + w - 30, y, x + w, y + 26, x + w - 26, y + h - 6, x + w / 2 + 26, y + h - 6, x + w / 2, y + h,
                    x + w / 2 - 26, y + h - 6, x + 26, y + h - 6, x, y + 26))
    c.fill(body, 0xF23A424F, 0xF511141A, (0, y - 1), (0, y + h + 1))
    c.line(body, argb(230 if m["focus"] else 150, 0x9AA5B6), 1.4)
    c.drop(body)
    well = c.shape(("L", x + 104, y + 10, x + w - 34, y + 10, x + w - 14, y + 27, x + w - 34, y + h - 15, x + 104, y + h - 15, x + 92, y + 32))
    c.fill(well, 0xB0050608)
    c.drop(well)

    # eyes
    blink = (t % 5.2) < .13 and mood != "thinking"
    wide = {"thinking": .45, "hearing": 1.25}.get(mood, 1.0) * (.12 if blink else 1)
    shine = {"resting": 70, "thinking": 150 + 105 * beat}.get(mood, 255)
    look = math.sin(t * 3.2) * 2.5 if mood == "thinking" else 0
    for side in (-1, 1):
        ex, ey = x + 54 + side * 19 + look, y + 31
        c.glow(ex, ey, 22, 15, argb(shine * .5, 0xFF3148))
        e = c.shape(("L", ex - side * 12, ey + 5 * wide, ex - side * 9, ey - 1 * wide, ex + side * 13, ey - 8 * wide, ex + side * 11, ey + 2 * wide))
        c.fill(e, argb(shine, 0xFF5566))
        c.drop(e)

    # a light that runs along the edge while he thinks
    if mood == "thinking":
        c.glow(x + 60 + (w - 120) * (.5 + .5 * math.sin(t * 2.6)), y + h - 6, 70, 5, 0xFFFF5566)

    # words in the bar
    tx, ty, tw, th = TEXT
    _, lh = c.size("Ag", SIZE)
    top = y + (h - 5 - lh) / 2
    text, caret = m["text"], m["caret"]
    if text:
        start = 0
        while start < caret and c.size(text[start:caret], SIZE)[0] > tw - 8:
            start += 1
        end = len(text)
        while end > caret and c.size(text[start:end], SIZE)[0] > tw:
            end -= 1
        c.text(text[start:end], SIZE, 0xFFF3F1F3, tx, top, tw + 20, lh + 4)
        cx = tx + (c.size(text[start:caret], SIZE)[0] if caret > start else 0)
    else:
        c.text(_short(c, m["hint"], tw), SIZE, 0xFFF3F1F3 if m.get("heard") else 0xFF98A1AF, tx, top, tw + 20, lh + 4)
        cx = tx
    if m["focus"] and t % 1.1 < .6:
        bar = c.shape(("L", cx + 1, top + 2, cx + 3, top + 2, cx + 3, top + lh - 2, cx + 1, top + lh - 2))
        c.fill(bar, 0xFFFF5566)
        c.drop(bar)

    # what he says, above the bar
    if m["bubble"]:
        bw, bh = c.size(m["bubble"], WORDS, 500, 230, many=True)
        bw, bh = max(bw + 2, 190 if m["ask"] else 60), min(bh, 230)
        extra = 52 if m["ask"] else 0
        bx, by = x + w / 2 - bw / 2 - 20, y - 62 - bh - extra
        box = c.rounded(bx, by, bw + 40, bh + 26 + extra, 9)
        c.fill(box, 0xF00C0E12)
        c.line(box, 0x70E0233C if not m["ask"] else 0xFFE0233C, 1.3)
        c.drop(box)
        c.text(m["bubble"], WORDS, 0xFFF3F1F3, bx + 20, by + 12, bw + 2, bh + 4, many=True, center=True)
        if m["ask"]:
            for i, (name, word) in enumerate((("yes", "Yes"), ("no", "No"))):
                px, py = x + w / 2 - 94 + i * 98, by + bh + 22
                b = c.rounded(px, py, 90, 38, 6)
                c.fill(b, (0xFFE2334B if name == "yes" else 0xFF2D3440) if m["hover"] != name else 0xFF5C6675)
                c.drop(b)
                c.text(word, WORDS, 0xFFFFFFFF, px, py + (38 - lh * WORDS / SIZE) / 2, 90, 30, center=True)
                places[name] = (px, py, 90, 38)
        places["bubble"] = (bx, by, bw + 40, bh + 26 + extra)
    return places
