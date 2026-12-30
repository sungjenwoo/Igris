"""Where Igris keeps his own data. It is never inside the program folder."""
import json
import os
import sys
from pathlib import Path


def home() -> Path:
    if os.environ.get("IGRIS_HOME"):
        p = Path(os.environ["IGRIS_HOME"])
    elif sys.platform == "win32":
        p = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Igris"
    else:
        p = Path.home() / ".igris"
    p.mkdir(parents=True, exist_ok=True)
    return p


def sub(name: str) -> Path:
    p = home() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_json(path: Path, data) -> None:
    """Write in one step, so a power cut never leaves half a file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
