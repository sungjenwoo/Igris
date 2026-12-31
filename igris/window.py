"""Opens Igris's window, puts his icon on the desktop and starts him with Windows when asked."""
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import ROOT, paths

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


def open_design() -> None:
    p = design()
    if sys.platform == "win32":
        os.startfile(p)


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


def desktop_icon() -> None:
    """A shortcut named Igris on the desktop. Made again on each start, so it is right after the folder moves."""
    if sys.platform != "win32":
        return
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    script = ("$w = New-Object -ComObject WScript.Shell; "
              "$s = $w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Igris.lnk')); "
              f"$s.TargetPath = {q(_quiet_python())}; $s.Arguments = {q(chr(34) + str(ROOT / 'start.py') + chr(34))}; "
              f"$s.WorkingDirectory = {q(ROOT)}; $s.IconLocation = {q(ROOT / 'igris' / 'ui' / 'igris.ico')}; "
              "$s.Description = 'Igris'; $s.Save()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=30, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired):
        pass
