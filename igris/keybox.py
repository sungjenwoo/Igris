"""Keeps the keys of his brain and his voice. On Windows they are locked with your Windows account (DPAPI)."""
import base64
import os
import sys

from . import paths

_open = {}  # locked key -> the key, so that Windows is not asked again for every question
ENV = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY", "nvidia": "NVIDIA_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY"}


def _dpapi(data: bytes, lock: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    fn = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):  # 1 = no pop-up
        raise OSError(ctypes.get_last_error(), "Windows could not open the key box")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def _file():
    return paths.home() / "keys.json"


def save(name: str, key: str) -> None:
    if name not in ENV:
        raise ValueError("unknown brain")
    box = paths.read_json(_file(), {})
    key = key.strip()
    if key:
        raw = key.encode()
        box[name] = ("win:" + base64.b64encode(_dpapi(raw, True)).decode() if sys.platform == "win32"
                     else "raw:" + base64.b64encode(raw).decode())
    else:
        box.pop(name, None)
    paths.write_json(_file(), box)
    if sys.platform != "win32":
        os.chmod(_file(), 0o600)


def load(name: str) -> str:
    kept = paths.read_json(_file(), {}).get(name, "")
    try:
        if kept in _open:
            return _open[kept]
        raw = base64.b64decode(kept[4:])
        if kept.startswith("win:"):
            _open[kept] = _dpapi(raw, False).decode()
            return _open[kept]
        if kept.startswith("raw:"):
            return raw.decode()
    except (OSError, ValueError, AttributeError):
        pass
    return os.environ.get(ENV.get(name, ""), "").strip()
