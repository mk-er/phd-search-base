"""Try the keywords again without asking the job sites again.

A dry run saves what it read in agent_temp_folders/dry-run/, which Git ignores. "run --dry-run --again" matches the same
adverts with the keywords and regions of now. It takes seconds and sends nothing. Only an advert that was not read
before is read from its site.
"""
from __future__ import annotations

import json
from pathlib import Path

from .common import Stub

FOLDER = "agent_temp_folders/dry-run"


class SavedSource:
    """A reader that remembers its answers. With again=True, it answers from the last dry run where it can."""

    def __init__(self, module, root: Path, again: bool):
        self._module, self._path = module, root / FOLDER / f"{module.NAME}.json"
        self._saved = json.loads(self._path.read_text(encoding="utf-8")) if again and self._path.exists() else {"listed": None, "read": {}}
        self.FROM_MEMORY = False  # whether the last answer was a saved one, so that no pause is needed

    def __getattr__(self, name: str):  # everything else, such as NAME and LOOSE_PHD_FILTER, is that of the reader
        return getattr(self._module, name)

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._saved, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")

    def list_posts(self) -> list[Stub]:
        if self._saved["listed"] is None:
            self._saved["listed"] = [stub.to_dict() for stub in self._module.list_posts()]
            self._save()
        return [Stub(**stub) for stub in self._saved["listed"]]

    def fetch_detail(self, stub: Stub) -> Stub:
        self.FROM_MEMORY = stub.source_id in self._saved["read"]
        if not self.FROM_MEMORY:
            self._saved["read"][stub.source_id] = self._module.fetch_detail(stub).to_dict()
            self._save()
        return Stub(**self._saved["read"][stub.source_id])
