"""Shared helpers for the speed-work edit scripts in scripts/mods/ (each owned by one work package).
Every edit must find its anchor exactly as given (or be applied already), so an upstream change stops the build."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])


def edit(rel, old, new, count=1):
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        return
    found = text.count(old)
    if found != count:
        sys.exit(f"{pathlib.Path(sys.argv[0]).name}: {rel}: expected {count} of {old!r}, found {found}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def edit_all(rel, old, new):
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        if new in text:
            return
        sys.exit(f"{pathlib.Path(sys.argv[0]).name}: {rel}: {old!r} not found")
    path.write_text(text.replace(old, new), encoding="utf-8")
