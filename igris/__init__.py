"""Igris, the Monarch's silent guard. This package is the part that lives in the laptop."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
