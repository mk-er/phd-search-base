"""Load the readers of the job sites. A reader is a module in scripts/watch/sources/ (guides/write-a-reader.md).

The watch runs the readers that the watched regions name in "readers" (data/regions/<id>.json).
"""
from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace


def available() -> list[str]:
    return sorted(p.stem for p in (Path(__file__).parent / "sources").glob("*.py") if p.stem != "__init__")


def _unloadable(name: str, why: str) -> SimpleNamespace:
    """A source that always fails, in place of a reader that could not be loaded, so that the log shows it."""
    def fail():
        raise RuntimeError(f"the reader could not be loaded: {why}")
    return SimpleNamespace(NAME=name, INSTITUTIONS=[name], list_posts=fail)


def load_sources(names: list[str]) -> list:
    sources = []
    for name in dict.fromkeys(names):
        try:
            if name not in available():
                raise ImportError(f"there is no scripts/watch/sources/{name}.py")
            sources.append(importlib.import_module(f"watch.sources.{name}"))
        except Exception as exc:  # noqa: BLE001 - one broken reader must not stop the others
            sources.append(_unloadable(name, f"{type(exc).__name__}: {exc}"))
    return sources
