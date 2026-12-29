"""Stress-aware timetabling."""

from pathlib import Path


def stamp() -> list[tuple]:
    """Changes whenever a file of this package does."""
    files = sorted(Path(__file__).parent.glob("*.py"))
    return [(f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files]


LOADED = stamp()  # what the running program was made from, see app.py
