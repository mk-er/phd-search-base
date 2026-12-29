"""Checks of the repository itself: links and paths in the guides, and the files that agents write by hand.

The data checks run on the invented example and on the real data of this copy. A failure names the file and the
problem. When you change the data format (guides/data-files.md), change these checks with it. No network.
"""
from __future__ import annotations

import ast
import collections
import json
import re
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import repo_paths
from pages.shapes import LIMITS, fitting
from watch.posts import keys_of
from watch.registry import available

ROOT = Path(__file__).resolve().parents[1]
HOMES = [ROOT / "tests" / "example", ROOT]
GUIDES = [ROOT / "AGENTS.md", ROOT / "README.md", ROOT / "agent_temp_folders/README.md", *sorted((ROOT / "guides").glob("*.md"))]
TABLE_ID, SEARCH_KEY = re.compile(r"[A-Z]-\d{3,}"), re.compile(r"S-(\d{4}-\d{2}-\d{2})-\d{3}")
REGION_STATUS = {"found", "chosen", "not chosen", "watched", "dropped"}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def data(path: Path, default=None):
    return json.loads(text(path)) if path.exists() else default


def is_date(value) -> bool:
    try:
        return bool(date.fromisoformat(value))
    except (TypeError, ValueError):
        return False


class Problems(unittest.TestCase):
    """Collects every problem before it fails, so that one run shows them all."""

    def none(self, problems: list[str]) -> None:
        shown = f"\n{len(problems)} problems" + (", the first 40:" if len(problems) > 40 else ":")
        self.assertEqual(problems[:40], [], shown + "\n" + "\n".join(problems[:40]))


def broken_links(path: Path, markdown: str) -> list[str]:
    """What is wrong with the links of a document to files of the repository. A bracket without "." and "/" is no link, such as x[i](t)."""
    problems = []
    for quoted, plain in re.findall(r"\]\((?:<([^<>\n]*)>|((?:[^()\n]|\([^()\n]*\))+))\)", markdown):
        target = quoted or re.sub(r"\s+[\"'].*[\"']$", "", plain)
        if not target or not re.search(r"[./]", target) or re.match(r"[a-zA-Z][a-zA-Z+.-]*:|#", target):
            continue
        if not (path.parent / unquote(target.split("#")[0])).exists():
            problems.append(f"the link {target} leads nowhere")
        elif not quoted and " " in target:
            problems.append(f"the link {target} has a space, so write it as <{target}>")
    return problems


class DocumentTests(Problems):
    def test_every_link_to_a_file_works(self):
        """The person's own documents are left out."""
        documents = [*GUIDES, *(p for p in (ROOT / "people").rglob("*.md") if "documents" not in p.parts), *(ROOT / "data").rglob("*.md")]
        self.none([f"{path.relative_to(ROOT).as_posix()}: {problem}" for path in documents for problem in broken_links(path, text(path))])

    def test_the_link_check_knows_every_way_to_write_a_link(self):
        """A path between < > can hold spaces and brackets. A path with a space and without < > is no link in Markdown."""
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.md"
            (Path(tmp) / "my file (1).md").write_text("", encoding="utf-8")
            (Path(tmp) / "plain.md").write_text("", encoding="utf-8")
            good = '[a](plain.md) [b](plain.md#part) [c](<my file (1).md>) [d](my%20file%20(1).md) [e](https://example.org/x) [f](plain.md "Title") [g](#part)'
            self.assertEqual(broken_links(page, good), [])
            self.assertEqual(broken_links(page, "[a](gone.md) [b](<gone too.md>) [c](my file (1).md)"),
                             ["the link gone.md leads nowhere", "the link gone too.md leads nowhere",
                              "the link my file (1).md has a space, so write it as <my file (1).md>"])

    def test_every_path_in_a_guide_exists(self):
        """Paths with a placeholder, and files that only appear when they are needed, are left out."""
        later = {"people/search-places.md", "data/professors/search-log.md", "people/together.md", "people/<key>/private-checks.md", "people/limits.json", "people/feedback.jsonl", "data/posts/grades.json", "data/posts/search-finds.json",
                 "data/posts/marks.json", "data/posts/search-runs.md", "data/posts/INDEX.md", "data/watch/runs.jsonl", ".github/workflows/daily-watch.yml", ".github/workflows/"}
        tops = {p.name for p in ROOT.iterdir()} | {".github"}
        problems = []
        for path in GUIDES:
            for quoted in re.findall(r"`([^`\n]+)`", text(path)):
                for word in (w.rstrip(".,;:") for w in quoted.split()):
                    if "/" not in word or word.split("/")[0] not in tops or re.search(r"[<>*…]", word) or word in later:
                        continue
                    if word.startswith(("results/", ".venv/", "agent_temp_folders/")) or SEARCH_KEY.search(word):
                        continue
                    if not (ROOT / word).exists():
                        problems.append(f"{path.relative_to(ROOT).as_posix()}: {word} does not exist")
        self.none(problems)

    def test_the_start_page_leads_to_every_guide_and_stays_short(self):
        start = text(ROOT / "AGENTS.md")
        self.none([f"AGENTS.md does not link {g.name}" for g in (ROOT / "guides").glob("*.md") if f"guides/{g.name}" not in start])
        self.assertLess(len(start), 8000, "AGENTS.md is read in every conversation, so move details to a guide")
        self.assertIn("full authority", start[:400])
        self.assertIn("@AGENTS.md", text(ROOT / "CLAUDE.md"))

    def test_the_guides_name_only_commands_that_exist(self):
        commands = set(re.findall(r"add_parser\(\"([a-z-]+)\"", text(ROOT / "scripts" / "phd_search.py")))
        used = {(g.name, c) for g in GUIDES for c in re.findall(r"phd_search\.py ([a-z-]+)", text(g))}
        self.none([f"{name}: there is no command {c}" for name, c in sorted(used) if c not in commands])


class OldPythonTests(unittest.TestCase):
    def test_an_old_python_gets_a_sentence_and_no_strange_error(self):
        """On a real computer, "py -3" chose Python 3.8, and 91 tests failed without a word about the version."""
        for name in ("scripts/phd_search.py", "tests/conftest.py"):
            source = text(ROOT / name)
            tree = ast.parse(source, feature_version=(3, 8))  # an old Python must be able to read the file up to the check
            check = next(n for n, node in enumerate(tree.body) if isinstance(node, ast.If) and "version_info" in ast.unparse(node.test))
            standard = {"argparse", "os", "sys", "datetime", "pathlib", "__future__"}
            before = {a.name for node in tree.body[:check] if isinstance(node, ast.Import) for a in node.names} | {node.module for node in tree.body[:check] if isinstance(node, ast.ImportFrom)}
            self.assertLessEqual(before, standard, name)


class DataTests(Problems):
    """Each test looks at the example and at the real data. A new copy has no data yet, and then nothing is checked there."""

    def homes(self):
        return [(home, (data(home / repo_paths.SETTINGS) or {}).get("people") or {}) for home in HOMES]

    def records(self, home: Path, folder: str) -> dict[str, dict]:
        return {p.stem: data(p) for p in sorted((home / folder).glob("*.json"))}

    def test_the_people(self):
        for home, people in self.homes():
            problems = []
            for key, person in people.items():
                missing = {"name", "id_prefix", "profile"} - set(person)
                if missing or not re.fullmatch(r"[a-z][a-z0-9_-]*", key):
                    problems.append(f"{key}: the key is not simple, or {sorted(missing)} is missing")
                elif not re.fullmatch(r"[A-RT-Z]", person["id_prefix"]):
                    problems.append(f"{key}: id_prefix must be one capital letter, and not S")
            repeated = [p for p, n in collections.Counter(p.get("id_prefix") for p in people.values()).items() if n > 1]
            self.none(problems + [f"two people share the id_prefix {p}" for p in repeated])

    def test_the_limits(self):
        for home, _ in self.homes():
            limits, problems = data(home / repo_paths.LIMITS, {}), []
            fitting(limits, LIMITS, "", problems)
            money = limits.get("money_left_per_month")
            if money and money.get("amount") is not None and not (isinstance(money["amount"], (int, float)) and re.fullmatch(r"[A-Z]{3}", money.get("currency") or "")):
                problems.append("money_left_per_month needs a number and a currency such as EUR")
            for topic in limits.get("topics", []):
                if topic.get("kind") not in {"limit", "wish"} or not topic.get("id") or not topic.get("name"):
                    problems.append(f"topic {topic.get('id')}: it needs an id, a name, and the kind \"limit\" or \"wish\"")
            self.none(problems)

    def test_the_professors(self):
        for home, people in self.homes():
            regions, problems = self.records(home, repo_paths.REGIONS), []
            for slug, p in self.records(home, repo_paths.PROFESSORS).items():
                bad = lambda why: problems.append(f"{repo_paths.PROFESSORS}/{slug}.json: {why}")
                if not all(p.get(k) for k in ("name", "university", "region", "fit", "links", "checked")):
                    bad("name, university, region, fit, links and checked are needed")
                    continue
                if p["region"] not in regions:
                    bad(f"there is no region {p['region']}")
                if p.get("accepts_students") not in {"yes", "no", "unknown"}:
                    bad("accepts_students must be yes, no or unknown")
                for key, fit in p["fit"].items():
                    if key not in people or fit.get("grade") not in range(6) or not fit.get("why"):
                        bad(f"fit for {key}: an unknown person, no grade from 0 to 5, or no reason")
            self.none(problems)

    def test_the_regions(self):
        for home, people in self.homes():
            problems = []
            for name, r in self.records(home, repo_paths.REGIONS).items():
                bad = lambda why: problems.append(f"{repo_paths.REGIONS}/{name}.json: {why}")
                if r.get("status") not in REGION_STATUS or not all(r.get(k) for k in ("name", "country", "currency", "why")):
                    bad("status, name, country, currency or why is missing or wrong")
                sources = [s.get("id") for s in r.get("sources", [])]
                if len(set(sources)) != len(sources):
                    bad("two sources share an id")
                parts = [*r.get("homes", []), *r.get("costs_per_month", []), r.get("permit") or {}, *(r.get("topics") or {}).values(),
                         *(u.get(k) or {} for u in r.get("universities", []) for k in ("pay", "commute"))]
                problems += [f"{repo_paths.REGIONS}/{name}.json: there is no source {s}" for part in parts for s in part.get("sources", []) if s not in sources]
                for topic, found in (r.get("topics") or {}).items():
                    if found.get("verdict") not in {"good", "ok", "bad", "mixed", "unknown"}:
                        bad(f"topic {topic}: a wrong verdict")
                for u in r.get("universities", []):
                    pay = u.get("pay") or {}
                    if pay and (pay.get("certainty") not in {"official", "estimate", "unknown"} or (pay.get("net_per_month") is None) != (pay["certainty"] == "unknown")):
                        bad(f"{u.get('name')}: the pay needs a certainty, and \"unknown\" goes with the number null")
                    problems += [f"{repo_paths.REGIONS}/{name}.json: there is no reader {x}" for x in u.get("readers", []) if x not in available() and home == ROOT]
                    problems += [f"{repo_paths.REGIONS}/{name}.json: departments for an unknown person {x}" for x in {**(u.get("departments") or {}), **(u.get("every_post_from") or {})} if x not in people]
            self.none(problems)

    def test_the_grades(self):
        needed = {"person", "grade", "supervisor", "group", "supervisor_source", "complications", "confidence", "reason", "graded_on", "graded_by", "history"}
        for home, people in self.homes():
            grades, problems, posts = data(home / repo_paths.POSTS / "grades.json", {"grades": {}})["grades"], [], home / repo_paths.POSTS
            for key, g in grades.items():
                bad = lambda why: problems.append(f"grades.json, {key}: {why}")
                if not (TABLE_ID.fullmatch(key) or SEARCH_KEY.fullmatch(key)):
                    bad("the key is no table ID and no search key")
                if "grade" not in g and not set(g) - {"person", "deadline", "deadline_checked", "start_text", "start_date", "display_title"}:
                    continue  # only corrections of what the watch read
                if needed - set(g):
                    bad(f"missing {sorted(needed - set(g))}")
                    continue
                if g["person"] not in people or g["graded_by"] not in {"agent", *people}:
                    bad("person or graded_by names nobody")
                for value in [g["grade"], *(h.get("grade") for h in g["history"])]:
                    if value != "call" and not (type(value) is int and 0 <= value <= 5):
                        bad(f"grade {value!r}")
                if g["supervisor_source"] not in {"advert", "inferred", "unknown"} or g["confidence"] not in {"high", "medium", "low"} or type(g["complications"]) is not bool:
                    bad("supervisor_source, confidence or complications has a wrong value")
                listed = g.get("problems", [])
                if not isinstance(listed, list) or bool(listed) != (g["complications"] is True) or not all(isinstance(p, str) and p.strip() for p in listed):
                    bad("\"problems\" names each complication in a few words, and there are none when complications is false")
                problems += [f"grades.json, {key}: {f} {g[f]!r} is no date" for f in ("graded_on", "group_checked", "deadline", "deadline_checked", "start_date") if g.get(f) is not None and not is_date(g[f])]
                if ("deadline" in g) != bool(g.get("deadline_checked")) or ("group_checked" in g) != bool(g.get("group_files")):
                    bad("deadline goes with deadline_checked, and group_checked with group_files")
                problems += [f"grades.json, {key}: groups/{s}.md does not exist" for s in g.get("group_files", []) if not (posts / "groups" / f"{s}.md").is_file()]
                note = posts / "notes" / f"{key}.md"
                if not note.is_file():
                    bad("no note")
                    continue
                heading = re.search(r"(?mi)^#+ grade[^\n]*\n", text(note))
                line = re.compile(r"(?mi)^[^\n]*?\b([0-5]|call)\b[^\n]*$").search(text(note), heading.end()) if heading else None
                if not line or line[1].lower() != str(g["grade"]):
                    bad(f"the note does not give the grade {g['grade']} first under a heading \"Grade\"")
            self.none(problems)

    def test_the_finds(self):
        needed = {"key", "person", "title", "employer", "location", "url", "deadline", "regions", "kind", "found_on", "miss_code", "miss_detail"}
        for home, people in self.homes():
            finds, regions, problems = data(home / repo_paths.POSTS / "search-finds.json", {"finds": []})["finds"], self.records(home, repo_paths.REGIONS), []
            for f in finds:
                bad = lambda why: problems.append(f"search-finds.json, {f.get('key')}: {why}")
                if needed - set(f):
                    bad(f"missing {sorted(needed - set(f))}")
                    continue
                key = SEARCH_KEY.fullmatch(f["key"])
                if not key or key[1] != f["found_on"]:
                    bad("the key must be S-<found_on>-<three digits>")
                if f["person"] not in people or f["kind"] not in {"job", "call"} or not re.fullmatch(r"M[1-8]", f["miss_code"]) or not re.match(r"https?://", f["url"]):
                    bad("person, kind, miss_code or url has a wrong value")
                if (f["deadline"] is not None and not is_date(f["deadline"])) or set(f["regions"]) - set(regions):
                    bad("the deadline is no date, or a region does not exist")
                if f.get("advert_text") and not (home / f["advert_text"]).is_file():
                    bad(f"{f['advert_text']} does not exist")
            repeated = [k for k, n in collections.Counter(f.get("key") for f in finds).items() if n > 1]
            self.none(problems + [f"search-finds.json: the key {k} is used twice" for k in repeated])

    def test_a_grade_that_a_person_gave_is_never_overwritten(self):
        for home, people in self.homes():
            path, problems, latest = home / repo_paths.FEEDBACK, [], {}
            grades = dict(data(home / repo_paths.POSTS / "grades.json", {"grades": {}})["grades"])
            for slug, professor in self.records(home, repo_paths.PROFESSORS).items():  # a remark about a professor has the slug as its key
                grades.update({(slug, person): fit for person, fit in (professor.get("fit") or {}).items()})
            items = (data(home / repo_paths.WATCH / "register.json") or {}).get("items") or []
            keys = {item["id"]: keys_of(item) for item in items}
            known = {key for some in keys.values() for key in some} | {find.get("key") for find in (data(home / repo_paths.POSTS / "search-finds.json") or {}).get("finds") or []}
            lessons = set(re.findall(r"\bL-\d+\b", text(home / repo_paths.LESSONS))) if (home / repo_paths.LESSONS).exists() else set()
            for n, line in enumerate(text(path).splitlines() if path.exists() else [], 1):
                f = json.loads(line)
                key = next((k for k in [*keys.get(f["key"], [f["key"]]), (f["key"], f["person"])] if k in grades), None)
                if f["given_by"] not in people or f["cause"] not in {"document", "missed", "judgement", "new"}:
                    problems.append(f"feedback.jsonl, line {n}: given_by or cause has a wrong value")
                if key is None and (f["given_grade"] is not None or f["key"] not in known):
                    problems.append(f"feedback.jsonl, line {n}: {f['key']} has no grade" if f["key"] in known else f"feedback.jsonl, line {n}: there is no {f['key']}")
                    continue
                if f.get("lesson") and f["lesson"] not in lessons:
                    problems.append(f"feedback.jsonl, line {n}: people/lessons.md has no {f['lesson']}")
                if f["given_grade"] is not None:
                    latest[key] = f
            for key, f in latest.items():
                g = grades.get(key, {})
                if (g.get("grade"), g.get("graded_by")) != (f["given_grade"], f["given_by"]):
                    problems.append(f"the grade of {key}: {f['given_by']} gave {f['given_grade']}, but the record says {g.get('grade')} by {g.get('graded_by')}")
            self.none(problems)

    def test_the_check_of_the_grades_sees_a_change(self):
        """Two people gave the same professor a grade. The check once kept only one of them."""
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            shutil.copytree(ROOT / "tests" / "example", home)
            path = home / repo_paths.PROFESSORS / "wrenfield-lkt.json"
            before = text(path)
            with unittest.mock.patch.object(sys.modules[__name__], "HOMES", [home]):
                self.test_a_grade_that_a_person_gave_is_never_overwritten()
                for old, new in (('"grade": 3, "why": "Pulls', '"grade": 5, "why": "Pulls'), ('"grade": 2, "why": "Timber', '"grade": 4, "why": "Timber')):
                    path.write_text(before.replace(old, new), encoding="utf-8")
                    with self.assertRaises(AssertionError):
                        self.test_a_grade_that_a_person_gave_is_never_overwritten()


if __name__ == "__main__":
    unittest.main()
