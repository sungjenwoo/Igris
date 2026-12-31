"""Opens Igris's window, puts his icon on the desktop and starts him with Windows when asked."""
import logging
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import ROOT, paths

log = logging.getLogger("igris")
PICTURES = ("svg", "png", "webp", "jpg", "jpeg", "gif")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def design() -> Path:
    """The Monarch's own look for Igris. It is with his memory, so an update never touches it."""
    p = paths.sub("design")
    css = p / "my.css"
    if not css.exists():
        css.write_text("/* Your own look for Igris. DESIGN.md in his folder explains it. */\n", encoding="utf-8")
    return p


def face() -> str:
    """The name of the Monarch's own face picture for Igris, or ''."""
    return next((f"face.{e}" for e in PICTURES if (design() / f"face.{e}").exists()), "")


def picture_kind(data: bytes) -> str:
    """What sort of picture this really is, whatever its name says."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if b"<svg" in data[:2000].lower():
        return "svg"
    return ""


def put_face(data: bytes) -> str:
    """Use this picture as his face. The one before is kept in the folder as old-face."""
    kind = picture_kind(data)
    if not kind:
        raise ValueError("I cannot use that file. Please choose a PNG, JPG, WEBP, GIF or SVG picture.")
    drop_face()
    (design() / f"face.{kind}").write_bytes(data)
    return f"face.{kind}"


def drop_face() -> None:
    for e in PICTURES:
        p = design() / f"face.{e}"
        if p.exists():
            p.replace(design() / f"old-face.{e}")


def real_design() -> str:
    """Python from the Microsoft Store keeps AppData in a hidden place. This is the path that Explorer can open."""
    return os.path.realpath(design() / "my.css").rsplit(os.sep, 1)[0]


def open_design() -> None:
    if sys.platform == "win32":
        try:
            os.startfile(real_design())
        except OSError as e:
            log.warning("the design folder did not open: %s", e)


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
            subprocess.Popen([exe, f"--app={url}", "--window-size=1180,800"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    webbrowser.open(url)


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
