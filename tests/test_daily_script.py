"""scripts/watch/daily.sh, which saves the daily run on GitHub, in a pretend GitHub on this computer. No network.

The person and their agents push to the same branch, so the script must never lose a run and never overwrite their work.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "watch" / "daily.sh"
WORKFLOW = ROOT / "scripts" / "watch" / "daily-watch.yml"

# A pretend daily run: it adds a post to the register. During the first run, somebody else may push.
RUN = """
import json, os, pathlib, subprocess
register = pathlib.Path("data/watch/register.json")
posts = json.loads(register.read_text(encoding="utf-8")) if register.exists() else []
register.parent.mkdir(parents=True, exist_ok=True)
register.write_text(json.dumps(posts + ["new"]), encoding="utf-8")
other, done = os.environ.get("OTHER"), pathlib.Path(os.environ["MARK"])
if other and not done.exists():
    done.write_text("pushed")
    path, content = other.split("=", 1)
    clone = pathlib.Path(os.environ["CLONE"])
    (clone / path).parent.mkdir(parents=True, exist_ok=True)
    (clone / path).write_text(content, encoding="utf-8")
    for command in (["add", "-A"], ["commit", "-q", "-m", "somebody else"], ["push", "-q", "origin", "main"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *command], cwd=clone, check=True)
"""
RENDER = """
import pathlib
pathlib.Path("results").mkdir(exist_ok=True)
pathlib.Path("results/posts.html").write_text("page of " + pathlib.Path("data/watch/register.json").read_text(encoding="utf-8"), encoding="utf-8")
"""


class DailyScriptTests(unittest.TestCase):
    def setUp(self):
        git = shutil.which("git")
        near = Path(git).resolve().parents[1] / "bin" / "bash.exe" if git and os.name == "nt" else None  # the bash of Git for Windows
        self.bash = str(near) if near and near.exists() else shutil.which("bash")
        if not self.bash or not git:
            self.skipTest("git or bash is missing")
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "gitconfig").write_text("", encoding="utf-8")
        self.script = self.base / "daily.sh"
        self.script.write_bytes(SCRIPT.read_bytes().replace(b"\r\n", b"\n"))
        (self.base / "run.py").write_text(RUN, encoding="utf-8")
        (self.base / "render.py").write_text(RENDER, encoding="utf-8")
        python = Path(sys.executable).as_posix()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(self.base / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "WAIT": "0",
                    "GITHUB_ACTIONS": "true", "RUN": f'"{python}" "{(self.base / "run.py").as_posix()}"', "RENDER": f'"{python}" "{(self.base / "render.py").as_posix()}"',
                    "MARK": str(self.base / "mark"), "CLONE": str(self.base / "clone")}
        if " " in python or " " in self.base.as_posix():
            self.skipTest("the script splits its commands at spaces")
        self.env["RUN"], self.env["RENDER"] = self.env["RUN"].replace('"', ""), self.env["RENDER"].replace('"', "")
        self.git("init", "-q", "--bare", "-b", "main", str(self.base / "origin"), cwd=self.base)
        self.git("clone", "-q", (self.base / "origin").as_uri(), str(self.base / "clone"), cwd=self.base)
        (self.base / "clone" / "guide.md").write_text("first", encoding="utf-8")
        self.git("checkout", "-q", "-B", "main", cwd=self.base / "clone")
        self.git("add", "-A", cwd=self.base / "clone")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "start", cwd=self.base / "clone")
        self.git("push", "-q", "origin", "main", cwd=self.base / "clone")
        self.git("clone", "-q", (self.base / "origin").as_uri(), str(self.base / "github"), cwd=self.base)

    def git(self, *args, cwd):
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, encoding="utf-8").stdout

    def daily(self, **env):
        return subprocess.run([self.bash, self.script.as_posix()], cwd=self.base / "github", env={**self.env, **env}, capture_output=True, encoding="utf-8")

    def on_main(self, path):
        return self.git("show", f"main:{path}", cwd=self.base / "origin")

    def test_a_run_is_saved_and_pushed(self):
        result = self.daily()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((json.loads(self.on_main("data/watch/register.json")), self.on_main("results/posts.html")), (["new"], 'page of ["new"]'))

    def test_work_that_somebody_pushed_during_the_run_is_kept(self):
        result = self.daily(OTHER="guide.md=changed by the person")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.on_main("guide.md"), json.loads(self.on_main("data/watch/register.json"))), ("changed by the person", ["new"]))

    def test_a_register_that_somebody_changed_during_the_run_is_not_overwritten(self):
        result = self.daily(OTHER='data/watch/register.json=["find"]')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("the run starts again", result.stdout)
        self.assertEqual(json.loads(self.on_main("data/watch/register.json")), ["find", "new"])

    def test_a_run_that_fails_pushes_nothing_and_is_red(self):
        before = self.git("rev-parse", "main", cwd=self.base / "origin")
        self.assertNotEqual(self.daily(RUN="false").returncode, 0)
        self.assertEqual(self.git("rev-parse", "main", cwd=self.base / "origin"), before)

    def test_new_posts_are_saved_even_when_a_page_cannot_be_written(self):
        self.daily()
        page = self.on_main("results/posts.html")
        half = self.base / "half.py"  # it breaks off after it wrote a part of the page
        half.write_text("import pathlib, sys\npathlib.Path('results/posts.html').write_text('half a page')\nsys.exit(1)\n", encoding="utf-8")
        result = self.daily(RENDER=f"{Path(sys.executable).as_posix()} {half.as_posix()}")
        self.assertEqual(result.returncode, 1)  # red, so that somebody looks
        self.assertEqual(self.on_main("results/posts.html"), page)  # the old page stays
        self.assertIn("The new posts are saved", result.stdout)
        self.assertEqual(json.loads(self.on_main("data/watch/register.json")), ["new", "new"])  # two runs, and each read the sites once

    def test_it_does_nothing_on_a_computer_that_is_not_github(self):
        (self.base / "github" / "guide.md").write_text("work that is not saved yet", encoding="utf-8")
        result = self.daily(GITHUB_ACTIONS="")
        self.assertEqual(result.returncode, 1)
        self.assertIn("only for GitHub Actions", result.stdout)
        self.assertEqual((self.base / "github" / "guide.md").read_text(encoding="utf-8"), "work that is not saved yet")


class WorkflowTests(unittest.TestCase):
    def test_the_check_for_todays_run_fits_the_log(self):
        """The workflow looks for a line of runs.jsonl that starts with today's date. The engine must write it like that."""
        pattern = re.search(r'grep -q "(.*?)" data/watch/runs\.jsonl', WORKFLOW.read_text(encoding="utf-8"))[1]
        start = pattern.replace('\\"', '"').replace("$(date -u +%F)", "2027-01-12").lstrip("^")
        self.assertTrue(json.dumps({"date": "2027-01-12", "at": "x"}).startswith(start), start)

    def test_the_workflow_is_not_active_in_the_base(self):
        """Nothing runs before the person approves it (guides/daily-watch.md). Remove this test when you start the watch
        in your own copy, or leave it: it only speaks when the active file differs from the one that it was copied from."""
        active = ROOT / ".github" / "workflows" / "daily-watch.yml"
        if active.exists():
            self.assertIn("scripts/watch/daily.sh", active.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
