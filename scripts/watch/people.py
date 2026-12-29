"""Who the search is for, read from people/settings.json.

Each person has a key (such as "ada"), a name, and the first letter of their post IDs. The code names nobody.
The tests set PHD_SEARCH_HOME to the invented example in tests/example, so they never read or change real data.
"""
from __future__ import annotations

import os
from pathlib import Path

import repo_paths
from data_files import DataError, read_json

HOME = Path(os.environ.get("PHD_SEARCH_HOME") or Path(__file__).resolve().parents[2])
try:
    PEOPLE: dict[str, dict] = (read_json(HOME / repo_paths.SETTINGS) or {}).get("people") or {}
except DataError as error:
    raise SystemExit(f"people/{error}") from error
NAMES = {key: person["name"] for key, person in PEOPLE.items()}
PREFIX = {key: person["id_prefix"] for key, person in PEOPLE.items()}
if len(set(PREFIX.values())) != len(PREFIX) or not all(len(p) == 1 and p.isascii() and p.isupper() and p != "S" for p in PREFIX.values()):
    raise SystemExit("people/settings.json: every person needs their own id_prefix, one capital letter from A to Z and not S")
