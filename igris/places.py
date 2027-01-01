"""Places: where a photo was taken, from the position the camera wrote into it."""
import struct
from urllib.parse import quote


def on_map(place: str) -> str:
    return "https://www.google.com/maps/search/?api=1&query=" + quote(place)


FIND = {"android": "https://www.google.com/android/find", "iphone": "https://www.icloud.com/find"}


def position(data: bytes):
    """(latitude, longitude) from a JPEG photo, or None when there is none inside."""
    try:
        return _exif(data)
    except (struct.error, IndexError, ValueError, ZeroDivisionError):
        return None


def _exif(data):
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while data[i] == 0xFF and data[i + 1] != 0xDA:
        kind, size = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if kind == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
            return _gps(data[i + 10:i + 2 + size])
        i += 2 + size
    return None


def _gps(t):
    e = {b"II": "<", b"MM": ">"}[t[:2]] if t[:2] in (b"II", b"MM") else None
    if not e:
        return None

    def table(at):
        n = struct.unpack(e + "H", t[at:at + 2])[0]
        return {tag: (kind, count, at + 2 + 12 * k + 8) for k in range(n)
                for tag, kind, count in [struct.unpack(e + "HHI", t[at + 2 + 12 * k:at + 10 + 12 * k])]}
    long = lambda at: struct.unpack(e + "I", t[at:at + 4])[0]
    main = table(long(4))
    if 0x8825 not in main:
        return None
    g = table(long(main[0x8825][2]))
    if not {1, 2, 3, 4} <= set(g):
        return None

    def degrees(tag):
        at = long(g[tag][2])
        v = struct.unpack(e + "6I", t[at:at + 24])
        return v[0] / v[1] + v[2] / v[3] / 60 + v[4] / (v[5] or 1) / 3600
    lat = degrees(2) * (-1 if t[g[1][2]:][:1] == b"S" else 1)
    lon = degrees(4) * (-1 if t[g[3][2]:][:1] == b"W" else 1)
    return (round(lat, 6), round(lon, 6)) if (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180 else None
