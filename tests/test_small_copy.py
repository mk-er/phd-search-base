"""The small copy for the watch (scripts/watch/small_copy.py): nothing personal gets into it, and nothing gets lost on the
way back. In temporary folders, without a network."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
import unittest.mock
from pathlib import Path

import repo_paths
from base import EXAMPLE, RepositoryCase, advert, find, source
from watch import small_copy

ROOT = Path(__file__).resolve().parents[1]
GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}


def remove(folder: Path) -> None:
    """Delete a folder with a Git repository. On Windows, Git's files are read-only, so that this must be changed first."""
    def writable_first(delete, path, _):
        os.chmod(path, 0o700)
        delete(path)
    if folder.exists():
        shutil.rmtree(folder, onexc=writable_first)


class SmallCopyTests(RepositoryCase):
    def setUp(self):
        super().setUp()
        shutil.copytree(EXAMPLE / repo_paths.PROFESSORS, self.root / repo_paths.PROFESSORS)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.write("people/ada/interview.md", "A secret about Ada's family in Greenfield.")
        self.target = self.root.parent / f"{self.root.name}-watch"
        self.addCleanup(remove, self.target)
        before = {k: os.environ.get(k) for k in GIT}
        os.environ.update(GIT)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in before.items()])

    def make(self, *options):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            small_copy.main([str(self.target), *options], self.root)
        return out.getvalue()

    def all_text(self):
        return {p.relative_to(self.target).as_posix(): p.read_text(encoding="utf-8") for p in self.target.rglob("*") if p.is_file() and ".git" not in p.relative_to(self.target).parts[:1]}

    def test_only_what_the_watch_needs_is_copied(self):
        self.run_day(source("site", [advert(1)]))
        self.make()
        files = self.all_text()
        self.assertEqual({name.split("/")[0] for name in files}, {".github", "README.md", "data", "people", "results", "scripts"})
        self.assertEqual([n for n in files if n.startswith("people/")], ["people/settings.json"])
        text = "\n".join(t for n, t in files.items() if not n.startswith("scripts/"))
        for private in ('"ada"', '"bo"', "Greenfield", "net_per_month", "cost_per_month", "verdict", "permit", "too far from family", "why"):
            self.assertNotIn(private, text)
        self.assertIn("Lakemouth", text)
        self.assertEqual(json.loads(files[f"{repo_paths.WATCH}/register.json"])["items"][0]["person"], "person-b")

    def test_what_an_agent_wrote_about_a_person_stays_here(self):
        self.finds({**find("S-2027-01-12-001", "bo"), "miss_detail": "It is near Ada's mother in Greenfield."}, {"title": "No key, near Greenfield"})
        self.run_day(source("site", [advert(1)]))
        self.write("scripts/watch/alerts.py", "TO = 'ada@example.org'  # Greenfield\n")
        self.write("scripts/watch/sources/greenfield_jobs.py", "NAME = 'greenfield_jobs'\n")
        self.make()
        files = self.all_text()
        self.assertNotIn("Greenfield", "\n".join(files.values()))
        self.assertNotIn("scripts/watch/alerts.py", files)
        readers = {name.split("/")[-1] for name in files if "/sources/" in name}
        self.assertEqual(readers, {"__init__.py"})  # the reader of the example region is invented, so there is no file

    def test_no_text_field_of_the_data_gets_there(self):
        """A marker word stands in every text of the settings, the regions, the professors and the finds, except in the
        names that the watch compares with adverts. A field that somebody adds later is checked too."""
        needed = {"name", "country", "cities", "out_of_reach", "status", "aliases", "departments", "every_post_from", "readers", "region", "id_prefix", "core", "support"}
        def mark(value, field=""):
            if field in needed:
                return value
            if isinstance(value, dict):
                return {key: mark(part, key) for key, part in value.items()}
            if isinstance(value, list):
                return [mark(part) for part in value]
            return f"{value} Zebrafinch" if isinstance(value, str) or value is None else value
        settings = self.read(repo_paths.SETTINGS)
        settings["others"] = [{"who": "partner", "works_there": "wants to", "note": "needs a permit"}]
        self.write(repo_paths.SETTINGS, mark({**settings, "never_show": ["illness"]}))
        place = self.read(f"{repo_paths.REGIONS}/ca-lakemouth.json")
        place.update(status_why="x", money_hint="x", a_new_field="x")
        place["universities"][0].update(about="x", commute_by_person={"ada": {"minutes": 5, "from": "her street", "accepted": "x"}})
        self.write(f"{repo_paths.REGIONS}/ca-lakemouth.json", mark(place))
        for path in (self.root / repo_paths.PROFESSORS).glob("*.json"):
            name = f"{repo_paths.PROFESSORS}/{path.name}"
            self.write(name, mark({**self.read(name), "facts": ["x"], "a_new_field": "x"}))
        self.finds({**find("S-2027-01-12-001", "bo"), "miss_detail": "Zebrafinch", "note": "Zebrafinch", "advert_text": None})
        self.run_day(source("site", [advert(1)]))
        self.make()
        files = self.all_text()
        self.assertGreater(len([name for name in files if name.startswith(repo_paths.PROFESSORS)]), 0)
        self.assertEqual([name for name, text in files.items() if "Zebrafinch" in text], [])

    def test_places_out_of_reach_are_known_there(self):
        name = f"{repo_paths.REGIONS}/ca-lakemouth.json"
        self.write(name, {**self.read(name), "out_of_reach": ["Farport"]})
        self.make()
        self.assertEqual(json.loads(self.all_text()[name])["out_of_reach"], ["Farport"])

    def test_a_reader_comes_with_what_it_imports(self):
        self.write("scripts/watch/sources/one.py", "from ..common import Stub\nfrom .two import helper\nimport one_more\n")
        self.write("scripts/watch/sources/two.py", "from .. import own_helper\n")
        self.write("scripts/watch/own_helper.py", "X = 1\n")
        found = small_copy._program(self.root, {"one"})
        for name in ("sources/one", "sources/two", "own_helper", "engine", "matching", "table", "saved_run", "registry"):
            self.assertIn(f"scripts/watch/{name}.py", found)
        self.assertIn("scripts/data_files.py", found)
        self.assertFalse([name for name in found if "pages" in name or "small_copy" in name])

    def test_a_change_without_a_push_does_not_block_the_next_one(self):
        """The watch on GitHub goes on in the meantime, and its version is the one that counts."""
        git = lambda place, *a: subprocess.run(["git", "-C", str(place), *a], check=True, capture_output=True, text=True, encoding="utf-8").stdout
        github, other = self.target.parent / f"{self.target.name}-github.git", self.target.parent / f"{self.target.name}-other"
        for place in (github, other):
            self.addCleanup(remove, place)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(github)], check=True)
        self.make()
        git(self.target, "remote", "add", "origin", str(github))
        self.make("--push")
        settings = self.read(repo_paths.SETTINGS)
        settings["people"]["bo"]["keywords"]["core"].append("glass towers")
        self.write(repo_paths.SETTINGS, settings)
        self.assertIn("Not pushed", self.make())
        subprocess.run(["git", "clone", "-q", str(github), str(other)], check=True)
        (other / repo_paths.WATCH).mkdir(parents=True, exist_ok=True)
        (other / repo_paths.WATCH / "register.json").write_text(json.dumps({"items": [{"id": "B-001", "person": "person-b", "title": "New", "url": "https://example.org/1", "employer": "LKT",
                                                                                      "location": "", "deadline": None, "source_ids": ["site:1"], "first_seen": "2027-01-12"}], "next": {"B": 2}}), encoding="utf-8")
        git(other, "add", "-A"), git(other, "commit", "-qm", "Daily watch"), git(other, "push", "-q", "origin", "HEAD:main")
        self.assertIn("Pushed", self.make("--push"))
        self.assertEqual([(i["id"], i["person"]) for i in self.items], [("B-001", "bo")])
        self.assertIn("glass towers", git(github, "show", "main:people/settings.json"))

    def test_the_watch_runs_in_the_small_copy(self):
        self.make()
        env = {k: v for k, v in os.environ.items() if k != "PHD_SEARCH_HOME"}
        result = subprocess.run([sys.executable, "-X", "utf8", "scripts/phd_search.py", "run", "--no-pages", "--sources", "no_such_reader"], cwd=self.target, env=env,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0 new posts", result.stdout)
        self.assertTrue((self.target / repo_paths.WATCH / "runs.jsonl").exists())

    def test_what_the_watch_found_comes_back_and_finds_are_kept(self):
        self.make()
        register = {"items": [{"id": "B-001", "person": "person-b", "title": "New", "employer": "LKT", "location": "Lakemouth", "url": "https://example.org/1", "deadline": None,
                               "source_ids": ["site:1"], "first_seen": "2027-01-12", "matches": []}], "next": {"B": 2}}
        (self.target / repo_paths.WATCH).mkdir(parents=True, exist_ok=True)
        (self.target / repo_paths.WATCH / "register.json").write_text(json.dumps(register), encoding="utf-8")
        self.finds(find("S-2027-01-12-001", "bo"))
        self.make()
        self.assertEqual([(i["id"], i["person"]) for i in self.items], [("B-001", "bo"), ("B-002", "bo")])
        self.make()
        self.assertEqual(len(self.items), 2)

    def test_a_first_name_that_a_professor_shares_is_no_private_word(self):
        settings = self.read(repo_paths.SETTINGS)
        settings["people"]["ada"]["name"] = "Noor Example"
        self.write(repo_paths.SETTINGS, settings)
        self.make()  # Noor Castellane is a professor of the example
        settings["people"]["ada"]["keywords"]["support"].append("noor example")
        self.write(repo_paths.SETTINGS, settings)
        with self.assertRaisesRegex(SystemExit, "Noor Example"):
            self.make()

    def test_the_commits_do_not_name_the_person(self):
        for name in GIT:
            os.environ.pop(name)
        home = self.root / "home"
        self.write("home/.gitconfig", "[user]\n\tname = Ada Secret\n\temail = ada@secret.example\n")
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home), "GIT_CONFIG_GLOBAL": str(home / ".gitconfig")}):
            self.assertIn("names nobody", self.make())
            log = subprocess.run(["git", "-C", str(self.target), "log", "--format=%an %ae %cn %ce"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(set(log.split()), {"daily-watch", "daily-watch@localhost"})

    def test_a_private_word_stops_everything(self):
        settings = self.read(repo_paths.SETTINGS)
        settings["never_send"] = ["Greenfield"]
        settings["people"]["ada"]["keywords"]["support"].append("greenfield")
        self.write(repo_paths.SETTINGS, settings)
        with self.assertRaisesRegex(SystemExit, "private words were found"):
            self.make()
        self.assertEqual(self.all_text(), {})

    def test_it_never_replaces_another_folder(self):
        self.target.mkdir()
        (self.target / "work.txt").write_text("important", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "not empty"):
            self.make()
        subprocess.run(["git", "init", "-q"], cwd=self.target, check=True)
        with self.assertRaisesRegex(SystemExit, "another repository"):
            self.make()
        self.assertEqual((self.target / "work.txt").read_text(encoding="utf-8"), "important")
        for inside in (self.root, self.root / "x", self.root.parent):
            with self.assertRaisesRegex(SystemExit, "outside"):
                small_copy.main([str(inside)], self.root)


if __name__ == "__main__":
    unittest.main()
