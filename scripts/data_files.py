"""Read and write the JSON files of this repository (guides/data-files.md).

Agents write most of these files by hand, so a mistake in one of them is normal. It must not stop the daily watch or
hide the rest of a page. The readers below skip what they cannot use, and say which file it was.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


class DataError(ValueError):
    """A file that cannot be read. The message names the file and the place."""


def read_json(path: Path, default=None):
    """The content of a JSON file, or the default when there is no file."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))  # some Windows programs put a mark at the beginning
    except (ValueError, OSError) as error:
        raise DataError(f"{path.name} could not be read: {error}") from error


def read_records(folder: Path, warnings: list[str], needed: tuple[str, ...] = ("name",)) -> dict[str, dict]:
    """{file name without .json: record} for every usable file of a folder. A file that is damaged, or lacks one of
    the needed fields, is left out with a warning."""
    records = {}
    for path in sorted(folder.glob("*.json")):
        try:
            record = read_json(path)
        except DataError as error:
            warnings.append(f"{folder.name}/{error}. It is left out until somebody repairs it.")
            continue
        missing = [field for field in needed if not isinstance(record, dict) or not record.get(field)]
        if missing:
            warnings.append(f"{folder.name}/{path.name} is left out, because it has no {', '.join(missing)}")
        else:
            records[path.stem] = record
    return records


def write_json(path: Path, data) -> None:
    """A stopped write leaves either the old complete file or the new complete file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
