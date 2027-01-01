"""Starts a browser on a Windows desktop that nobody sees. It cannot touch the Monarch's screen, mouse or keyboard."""
import ctypes
import logging
import os
import shlex
import socket
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("igris")
FLAGS = ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-extensions", "--disable-component-update", "--mute-audio",
         "--deny-permission-prompts", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-background-timer-throttling",
         "--disable-features=CalculateNativeWinOcclusion,Translate", "--window-size=1200,900"]


def browser() -> str:
    """Edge or Chrome, or '' when there is none."""
    if os.environ.get("IGRIS_BROWSER"):
        return os.environ["IGRIS_BROWSER"]
    if sys.platform == "win32":
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            for tail in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
                p = Path(os.environ.get(base) or "C:\\none") / tail
                if p.exists():
                    return str(p)
    return ""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(exe: str, folder: Path, port: int, quiet=False):
    """Start the browser. quiet: without any window at all, when a hidden desktop is not possible. Returns an object with alive() and kill()."""
    args = [exe, f"--user-data-dir={folder}", f"--remote-debugging-port={port}", *FLAGS, *shlex.split(os.environ.get("IGRIS_BROWSER_ARGS", ""))]
    if sys.platform == "win32" and not quiet:
        return Hidden([*args, "about:blank"])
    return Plain([*args, "--headless=new", "about:blank"])


class Plain:
    def __init__(self, args):
        self.p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000 if sys.platform == "win32" else 0)

    def alive(self):
        return self.p.poll() is None

    def kill(self):
        self.p.terminate()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()


if sys.platform == "win32":
    from ctypes import wintypes as w

    U, K = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    V = ctypes.c_void_p

    class Startup(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("r", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), *[(f"a{i}", w.DWORD) for i in range(8)], ("show", w.WORD), ("n", w.WORD), ("b", V),
                    ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]

    class Process(ctypes.Structure):
        _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]

    class Limits(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64 * 2), ("flags", w.DWORD), ("b", ctypes.c_size_t * 2), ("c", w.DWORD), ("d", ctypes.c_size_t), ("e", w.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    for lib, name, back, args in ((U, "CreateDesktopW", w.HANDLE, [w.LPCWSTR, V, V, w.DWORD, w.DWORD, V]), (U, "CloseDesktop", w.BOOL, [w.HANDLE]),
                                  (K, "CreateProcessW", w.BOOL, [w.LPCWSTR, w.LPWSTR, V, V, w.BOOL, w.DWORD, V, w.LPCWSTR, ctypes.POINTER(Startup), ctypes.POINTER(Process)]),
                                  (K, "CreateJobObjectW", w.HANDLE, [V, w.LPCWSTR]), (K, "SetInformationJobObject", w.BOOL, [w.HANDLE, ctypes.c_int, V, w.DWORD]),
                                  (K, "AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE]), (K, "ResumeThread", w.DWORD, [w.HANDLE]), (K, "CloseHandle", w.BOOL, [w.HANDLE]),
                                  (K, "WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]), (K, "TerminateJobObject", w.BOOL, [w.HANDLE, w.UINT])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    class Hidden:
        """A program on its own desktop, inside a box that Windows empties when Igris ends, so nothing ever stays behind."""
        def __init__(self, args):
            self.desk = U.CreateDesktopW("IgrisGhosts", None, None, 0, 0x10000000, None)
            if not self.desk:
                raise ctypes.WinError(ctypes.get_last_error())
            self.box = K.CreateJobObjectW(None, None)
            rule = Limits(flags=0x2000)
            K.SetInformationJobObject(self.box, 9, ctypes.byref(rule), ctypes.sizeof(rule))
            si, self.pi = Startup(size=ctypes.sizeof(Startup), desktop="winsta0\\IgrisGhosts"), Process()
            line = ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
            if not K.CreateProcessW(None, line, None, None, False, 0x4 | 0x01000000, None, None, ctypes.byref(si), ctypes.byref(self.pi)):  # asleep, and allowed to leave an older box
                if not K.CreateProcessW(None, line, None, None, False, 0x4, None, None, ctypes.byref(si), ctypes.byref(self.pi)):
                    error = ctypes.WinError(ctypes.get_last_error())
                    self._close()
                    raise error
            if not K.AssignProcessToJobObject(self.box, self.pi.process):
                log.warning("the hidden browser is not in its box (%s)", ctypes.get_last_error())
            K.ResumeThread(self.pi.thread)

        def alive(self):
            return bool(self.pi.process) and K.WaitForSingleObject(self.pi.process, 0) == 0x102

        def kill(self):
            K.TerminateJobObject(self.box, 0)
            self._close()

        def _close(self):
            for h in (self.pi.thread, self.pi.process, self.box):
                if h:
                    K.CloseHandle(h)
            self.pi, self.box = Process(), None
            if self.desk:
                U.CloseDesktop(self.desk)
                self.desk = None
