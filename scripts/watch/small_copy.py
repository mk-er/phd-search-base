"""The small copy: what the daily watch needs on GitHub, and nothing personal.

For a person who does not want the interview, CV, limits and money on GitHub, also not in a private repository. Then this
repository stays on their computer and is never pushed. The small copy is another folder with its own Git repository.
It is always written from a fixed list, so a new file here never gets there by itself.

  python scripts/watch/small_copy.py ../phd-watch            fetch what the watch found, and write the small copy again
  python scripts/watch/small_copy.py ../phd-watch --push     the same, and push it (only with the person's word)

What goes there: the program with the readers of the watched regions, the names of the watched universities and
professors, the keywords, and the public posts that the watch found. A person becomes "person-a", with the letter of
their post IDs. Grades, pay, homes, topics and every text about a person are left out. guides/daily-watch.md says when to use it.

The register in the small copy is the master, because the watch writes there. So it is fetched first. Then the finds of
a deep search are added again, which is safe because each find has its own key.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import repo_paths  # noqa: E402
from data_files import read_json, read_records  # noqa: E402
from watch.matching import watched_departments  # noqa: E402

PROGRAM = ("scripts/phd_search.py", "scripts/watch/__init__.py", "scripts/watch/sources/__init__.py", "scripts/watch/daily.sh")
# Files of your own that the watch on GitHub needs too, such as "scripts/watch/alerts.py". Read them first: do they hold an address or a name?
OWN_FILES: tuple[str, ...] = ()
WATCH_FILES = ("register.json", "state.json", "runs.jsonl")
README = "# Daily watch\n\nA small program that reads public job sites once a day. scripts/watch/small_copy.py of another repository writes this folder. Do not change it by hand.\n"


def _dump(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def aliases(root: Path) -> dict[str, str]:
    """{key of a person: "person-a"}, with the letter of the post IDs, because it stays when people join or leave."""
    people = (read_json(root / repo_paths.SETTINGS) or {}).get("people") or {}
    if not people:
        raise SystemExit("people/settings.json has nobody who searches.")
    return {key: f"person-{p['id_prefix'].lower()}" for key, p in people.items()}


def _swap(text: str, names: dict[str, str]) -> str:
    """Replace each key where it stands as a whole JSON text."""
    for old, new in names.items():
        text = text.replace(json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False))
    return text


def _program(root: Path, readers: set[str]) -> list[str]:
    """The files of the program: PROGRAM, the readers of the watched regions, and what these files import. A new file
    never gets there by itself."""
    wanted, found = [*PROGRAM, *OWN_FILES, *(f"scripts/watch/sources/{name}.py" for name in sorted(readers))], []
    while wanted:
        name = wanted.pop()
        if name in found or not (root / name).is_file() or name.endswith("small_copy.py"):
            continue
        found.append(name)
        if not name.endswith(".py"):
            continue
        for dots, module, names in re.findall(r"^\s*(?:from +(\.*)([\w.]*) +)?import +([\w, ]+)", (root / name).read_text(encoding="utf-8"), re.M):
            base = (root / name).parents[len(dots) - 1] if dots else root / "scripts"
            start = base.joinpath(*filter(None, module.split(".")))
            for path in [start.with_suffix(".py"), *(start / f"{part.split()[0]}.py" for part in names.split(",") if part.strip())]:
                if path.is_file() and "pages" not in path.relative_to(root).parts:  # the pages are written on the person's computer
                    wanted.append(path.relative_to(root).as_posix())
    return sorted(found)


def _public(name: str, text: str) -> str:
    """A file of the watch without what an agent wrote about a person: the warnings of a run can repeat a text of a find."""
    if name == "runs.jsonl":
        return "".join(json.dumps({**json.loads(line), "warnings": []}, ensure_ascii=False) + "\n" for line in text.splitlines() if line.strip())
    if name == "register.json":
        register = json.loads(text)
        for item in register["items"]:
            item.pop("miss_detail", None)
        return _dump(register)
    return text


def build(root: Path) -> dict[str, str]:
    """Every file of the small copy: its path and its text."""
    settings, names, files, warnings = read_json(root / repo_paths.SETTINGS), aliases(root), {}, []
    files[repo_paths.SETTINGS] = _dump({
        "people": {names[key]: {"name": p["id_prefix"], "id_prefix": p["id_prefix"], "profile": [], "keywords": p.get("keywords") or {}}
                   for key, p in settings["people"].items()},
        "others": [], "keyword_threshold": settings.get("keyword_threshold", 4)})
    watched = {name: r for name, r in read_records(root / repo_paths.REGIONS, warnings).items() if r.get("status") == "watched"}
    for name, r in watched.items():
        universities = [{**{k: u[k] for k in ("name", "aliases", "cities", "readers") if u.get(k)},
                         "departments": {names[key]: d for key, d in watched_departments(u).items() if key in names}}
                        for u in r.get("universities") or []]
        files[f"{repo_paths.REGIONS}/{name}.json"] = _dump({**{k: r[k] for k in ("name", "country", "cities", "out_of_reach") if r.get(k)},
                                                           "status": "watched", "universities": universities})
    for slug, p in read_records(root / repo_paths.PROFESSORS, warnings, ("name", "region", "fit")).items():
        fits = {names[key]: {"grade": 3} for key, f in p["fit"].items() if key in names and (f.get("grade") or 0) >= 3}  # only that they fit
        if p["region"] in watched and fits:
            files[f"{repo_paths.PROFESSORS}/{slug}.json"] = _dump({"name": p["name"], "region": p["region"], "fit": fits})
    for name in _program(root, {reader for r in watched.values() for u in r.get("universities") or [] for reader in u.get("readers") or []}):
        files[name] = (root / name).read_text(encoding="utf-8")
    workflow = (root / "scripts/watch/daily-watch.yml").read_text(encoding="utf-8").replace("\r\n", "\n").rstrip()
    files[".github/workflows/daily-watch.yml"] = workflow + '\n        env:\n          RENDER: "true"  # the pages are written on the person\'s computer\n'
    for name in WATCH_FILES:
        path = root / repo_paths.WATCH / name
        if path.exists():
            files[f"{repo_paths.WATCH}/{name}"] = _swap(_public(name, path.read_text(encoding="utf-8")), names)
    files[f"{repo_paths.RESULTS}/.gitkeep"], files["README.md"] = "", README
    for warning in warnings:
        print("Warning:", warning)
    return files


def private_words(root: Path) -> set[str]:
    """"never_send" in people/settings.json: words that must never appear in the small copy."""
    return {str(word) for word in read_json(root / repo_paths.SETTINGS).get("never_send") or []}


def _names(root: Path) -> set[str]:
    """The full names of the people. A first name alone is not looked for, because a professor or an institute may have
    the same one, as in "Max Planck"."""
    return {p["name"] for p in read_json(root / repo_paths.SETTINGS)["people"].values() if len(p["name"].split()) > 1}


def found_private(files: dict[str, str], words: set[str], names: set[str]) -> list[str]:
    """Where a private word stands: a word of never_send in any file, and a name outside of the program and the posts."""
    return [f"{name}: {word}" for name, text in files.items()
            for word in sorted(words if name.startswith((repo_paths.WATCH, "scripts/")) else words | names)
            if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I)]


def fetch(root: Path, target: Path) -> bool:
    """Bring what the watch found into this repository."""
    names, found = {alias: key for key, alias in aliases(root).items()}, False
    for name in WATCH_FILES:
        source = target / repo_paths.WATCH / name
        if source.exists():
            (root / repo_paths.WATCH).mkdir(parents=True, exist_ok=True)
            (root / repo_paths.WATCH / name).write_text(_swap(source.read_text(encoding="utf-8"), names), encoding="utf-8", newline="\n")
            found = True
    return found


def write(files: dict[str, str], target: Path) -> None:
    for old in target.iterdir():
        if old.name != ".git":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    for name, text in files.items():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str], root: Path = ROOT) -> int:
    places = [a for a in argv if not a.startswith("--")]
    if len(places) != 1:
        raise SystemExit(__doc__)
    target = Path(places[0]).resolve()
    if target == root.resolve() or root.resolve() in target.parents or target in root.resolve().parents:
        raise SystemExit("The small copy must lie outside of this repository.")
    git = lambda *a: subprocess.run(["git", "-C", str(target), *a], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    if not (target / ".git").exists():
        if target.exists() and any(target.iterdir()):
            raise SystemExit(f"{target} is not empty, and it is no Git repository. Choose another folder.")
        target.mkdir(parents=True, exist_ok=True)
        git("init", "-q", "-b", "main")
    elif not (target / "README.md").exists() or (target / "README.md").read_text(encoding="utf-8") != README:
        raise SystemExit(f"{target} is another repository, and this command would replace everything in it. Choose another folder.")
    if git("remote") and git("ls-remote", "--heads", "origin", "main"):
        # GitHub's version is the newest one. What was written here without --push is written again below.
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "FETCH_HEAD")
    if fetch(root, target):
        from watch import engine
        result = engine.add_finds(root)
        print(f"{len(result['added'])} finds of the deep search were added to the table.")
    files = build(root)
    problems = found_private(files, private_words(root), _names(root))
    if problems:
        raise SystemExit("Nothing was written, because private words were found. When a word stands only in a public post, ask the person whether it may stay in never_send:\n" + "\n".join(problems))
    write(files, target)
    git("add", "-A")
    if git("status", "--porcelain"):
        # Not with the name and the address of this computer's Git settings, unless they were set for this folder.
        own = subprocess.run(["git", "-C", str(target), "config", "--local", "user.email"], capture_output=True, text=True).stdout.strip()
        git(*([] if own else ["-c", "user.name=daily-watch", "-c", "user.email=daily-watch@localhost"]), "commit", "-q", "-m", "Update the watch")
        if not own:
            print("The commit names nobody. GitHub starts the watch by itself only when the address of the commit belongs to an account (guides/daily-watch.md).")
    print("\n".join(files))
    print(f"{len(files)} files in {target}. Only these go to GitHub.")
    if "--push" in argv:
        git("push", "-q", "origin", "HEAD:main")
        print("Pushed.")
    elif git("remote"):
        print("Not pushed. The watch on GitHub works with the old words and regions until you run this with --push.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
