"""What the tests of the watch share. This file holds no tests of its own."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import repo_paths
from watch import engine
from watch.common import Stub

EXAMPLE = Path(__file__).resolve().parent / "example"
DAY = date(2027, 1, 12)


def day(number: int) -> date:
    return DAY + timedelta(days=number)


def advert(number, title="PhD candidate in bridge design", text="We use sensors and steel.", **changes) -> dict:
    """A post in Lakemouth that fits Bo."""
    return {"source_id": str(number), "url": f"https://example.org/{number}", "title": title, "employer": "LKT - Lakemouth University of Technology",
            "location": "Lakemouth", "deadline": None, "text": text, **changes}


def source(name, adverts=(), *, fails=None, unreadable=(), **settings) -> SimpleNamespace:
    """A fake reader. `fails` is an error of the list, and `unreadable` names the adverts whose page cannot be read."""
    adverts = list(adverts)

    def list_posts():
        if fails:
            raise fails
        return [Stub(source=name, **{**a, "text": ""}) for a in adverts]

    def fetch_detail(stub):
        if stub.source_id in unreadable:
            raise RuntimeError("the page changed")
        stub.text = next(a["text"] for a in adverts if a["source_id"] == stub.source_id)
        return stub
    return SimpleNamespace(**{"NAME": name, "INSTITUTIONS": ["Fake University"], "EXPECT_NONEMPTY": False, "list_posts": list_posts, "fetch_detail": fetch_detail, **settings})


def grade(person, value, supervisor=None, **changes) -> dict:
    return {"person": person, "grade": value, "supervisor": supervisor, "group": None, "supervisor_source": "advert" if supervisor else "unknown", "complications": False,
            "confidence": "high", "reason": "The reason.", "graded_on": "2027-01-10", "graded_by": "agent", "history": [], **changes}


def find(key, person="ada", **changes) -> dict:
    return {"key": key, "person": person, "title": "PhD position on membrane proteins", "employer": "LKT", "location": "Lakemouth", "url": f"https://example.org/{key}",
            "deadline": None, "regions": ["ca-lakemouth"], "kind": "job", "found_on": "2027-01-11", "miss_code": "M1", "miss_detail": "Not read.", **changes}


class RepositoryCase(unittest.TestCase):
    """Each test gets its own copy of the example's people and regions, without posts."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copytree(EXAMPLE / "people", self.root / "people")
        (self.root / repo_paths.REGIONS).mkdir(parents=True)
        shutil.copyfile(EXAMPLE / repo_paths.REGIONS / "ca-lakemouth.json", self.root / repo_paths.REGIONS / "ca-lakemouth.json")
        for folder in ("notes", "adverts", "groups"):
            (self.root / repo_paths.POSTS / folder).mkdir(parents=True)

    def write(self, path: str, value) -> None:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8", newline="\n")

    def read(self, path: str):
        return json.loads((self.root / path).read_text(encoding="utf-8"))

    def grades(self, **records) -> None:
        self.write(f"{repo_paths.POSTS}/grades.json", {"grades": {k.replace("_", "-"): v for k, v in records.items()}})

    def finds(self, *finds) -> None:
        self.write(f"{repo_paths.POSTS}/search-finds.json", {"finds": list(finds)})

    def run_day(self, *sources, on: date = DAY, dry_run: bool = False) -> list[str]:
        """One daily run. Returns the titles of the new posts."""
        result = engine.run(self.root, list(sources), today=on, dry_run=dry_run, pause=0)
        self.log = result["log"]
        return [i["title"] for i in result["new"]]

    @property
    def items(self) -> list[dict]:
        return self.read(f"{repo_paths.WATCH}/register.json")["items"]

    @property
    def state(self) -> dict:
        return self.read(f"{repo_paths.WATCH}/state.json")
