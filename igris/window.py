"""Opens Igris's window, puts his icon on the desktop and starts him with Windows when asked."""
import logging
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import ROOT

log = logging.getLogger("igris")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _browser():
    if sys.platform == "win32":
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            for tail in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
                p = Path(os.environ.get(base) or "C:\\none") / tail
                if p.exists():
                    return str(p)
        return None
    return shutil.which("google-chrome") or shutil.which("chromium")


def show(url: str) -> None:
    exe = _browser()
    if exe:
        try:
            subprocess.Popen([exe, f"--app={url}", "--window-size=1180,800", "--no-first-run", "--no-default-browser-check"],  # without the welcome of a browser that was never used
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    webbrowser.open(url)


def workspace(url: str, page="") -> None:
    """Bring the workspace to the front, or open it when it is closed. page opens one of the rooms behind it."""
    if not _front():
        show(url + (f"#{page}" if page and page != "workspace" else ""))


def _front() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes as w
    user, found = ctypes.WinDLL("user32"), []
    proc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = [proc, w.LPARAM]
    for f in (user.IsWindowVisible, user.IsIconic, user.SetForegroundWindow):
        f.argtypes = [w.HWND]
    user.ShowWindow.argtypes, user.GetWindowTextW.argtypes, user.GetClassNameW.argtypes = [w.HWND, ctypes.c_int], [w.HWND, w.LPWSTR, ctypes.c_int], [w.HWND, w.LPWSTR, ctypes.c_int]

    def look(h, _):
        a, b = ctypes.create_unicode_buffer(80), ctypes.create_unicode_buffer(80)
        user.GetWindowTextW(h, a, 80)
        user.GetClassNameW(h, b, 80)
        if a.value in ("Igris", "Reminder from Igris") and b.value.startswith("Chrome_WidgetWin") and user.IsWindowVisible(h):
            found.append(h)
        return True
    user.EnumWindows(proc(look), 0)
    if not found:
        return False
    if user.IsIconic(found[0]):
        user.ShowWindow(found[0], 9)
    user.SetForegroundWindow(found[0])
    return True


def _quiet_python() -> str:
    p = Path(sys.executable)
    q = p.with_name("pythonw.exe")
    return str(q if q.exists() else p)


def _command():
    return f'"{_quiet_python()}" "{ROOT / "start.py"}" --no-window'


def autostart():
    """True or False on Windows, None where it is not possible."""
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return winreg.QueryValueEx(k, "Igris")[0] == _command()
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if on:
            winreg.SetValueEx(k, "Igris", 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(k, "Igris")
            except OSError:
                pass


def _desktop() -> Path:
    """The real desktop folder, also when OneDrive has moved it."""
    import ctypes
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
        return Path(buf.value)
    return Path.home() / "Desktop"


def _shortcut(link: Path) -> str:
    """Make a Windows shortcut. Returns '' or the reason why it did not work."""
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    script = (f"$ErrorActionPreference = 'Stop'; $s = (New-Object -ComObject WScript.Shell).CreateShortcut({q(link)}); "
              f"$s.TargetPath = {q(_quiet_python())}; $s.Arguments = {q(chr(34) + str(ROOT / 'start.py') + chr(34))}; "
              f"$s.WorkingDirectory = {q(ROOT)}; $s.IconLocation = {q(ROOT / 'igris' / 'ui' / 'igris.ico')}; "
              "$s.Description = 'Igris'; $s.Save()")
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        t = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script], timeout=90, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)[:300]
    return "" if link.exists() else (t.stderr.strip() or "Windows gave no reason")[:300]


def desktop_icon() -> str:
    """Igris's icon on the desktop. When a shortcut is not possible, a small starter file does the same work.
    Made again on each start, so it is right after the folder moves. Returns what happened, in simple words."""
    if sys.platform != "win32":
        return "The icon works only on Windows."
    desk = _desktop()
    link, plain = desk / "Igris.lnk", desk / "Igris.bat"
    why = _shortcut(link)
    if not why:
        plain.unlink(missing_ok=True)
        return f"My icon is on your desktop, in {desk}."
    log.warning("the desktop shortcut did not work: %s", why)
    try:
        plain.write_text(f'@echo off\r\nstart "" "{_quiet_python()}" "{ROOT / "start.py"}"\r\n', encoding="mbcs", newline="")
        return f"My starter file, Igris.bat, is on your desktop, in {desk}."
    except (OSError, UnicodeError) as e:
        log.warning("the starter file on the desktop did not work: %s", e)
        return f"Windows did not let me write on your desktop ({desk}). The reason: {e}"
