"""What the repository knows, as text for an agent: one post, one professor or group, a list of posts, or the state of the search."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import repo_paths
from data_files import read_json, read_records

from .common import fold, show_date
from .matching import _norm, has_alias
from .people import NAMES
from .posts import STATUSES, days_left, load_grades, load_marks, load_register, post_number, search_keys, url_key
from .table import NOT_GRADED, failing_sources, files_key, heading, rows


def _all_rows(root: Path, today: date | None, warnings: list[str]) -> tuple[list[dict], dict]:
    grades = load_grades(root, warnings)
    return [r for rs in rows(load_register(root), today or date.today(), grades, load_marks(root, warnings)).values() for r in rs], grades


def _records(root: Path, folder: str, warnings: list[str]) -> list[tuple[Path, dict]]:
    return [(root / folder / f"{name}.json", record) for name, record in read_records(root / folder, warnings).items()]


def _feedback(root: Path, names: set[str]) -> list[str]:
    path = root / repo_paths.FEEDBACK
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [f"- {f['date']}, {NAMES.get(f['given_by'], f['given_by'])}: grade {f['agent_grade']} to {f['given_grade']}. \"{f['words']}\""
            for f in map(json.loads, filter(str.strip, lines)) if f["key"] in names]


def _group(root: Path, path: Path) -> str:
    return f"## Group findings ({path.relative_to(root).as_posix()})\n\n{path.read_text(encoding='utf-8').strip()}"


def _post(root: Path, r: dict, grades: dict) -> str:
    item, grade, posts = r["item"], r["grade"] or {}, root / repo_paths.POSTS
    key = files_key(item, grades)
    out = [f"# {r['id']}: {r['title']}", "", f"- For: {NAMES[item['person']]}"]
    if item["title"] != r["title"]:
        out.append(f"- Title in the advert: {item['title']}")
    by = f" (by {NAMES.get(grade['graded_by'], grade['graded_by'])} on {show_date(grade['graded_on'])}, confidence {grade['confidence']})" if grade else ""
    out += [f"- Grade: {r['grade_text']}{by}", f"- Status: {r['status']}", f"- Deadline: {r['deadline']}", f"- Expected start: {r['start']}",
            f"- Supervisor / group: {r['supervisor']}", f"- Employer and place: {r['employer']}, {r['location']}", f"- Complications: {r['complications']}",
            f"- Link: {r['url']}", f"- Regions: {', '.join(sorted({m['region'] for m in item.get('matches', [])})) or 'none'}"]
    if item.get("matches"):
        out.append(f"- Why it is in the table: {item['matches'][0]['reason']}")
    if grade:
        out.append(f"- Main reason for the grade: {grade['reason']}")
        out += [f"- Earlier grade: {h['grade']} on {show_date(h['graded_on'])}. {h.get('why_changed', '')}".rstrip() for h in grade.get("history", [])]
    feedback = _feedback(root, {item["id"], key})
    if feedback:
        out += ["", "## Feedback", "", *feedback]
    advert, note = posts / "adverts" / f"{key}.txt", posts / "notes" / f"{key}.md"
    out += ["", f"Saved advert: {advert.relative_to(root).as_posix()}" if advert.exists() else f"Saved advert: none. A new one belongs in {advert.relative_to(root).as_posix()}"]
    out += ["", f"## Note ({note.relative_to(root).as_posix()})", "", note.read_text(encoding="utf-8").strip()] if note.exists() else ["", f"No note. A new one belongs in {note.relative_to(root).as_posix()}"]
    for slug in grade.get("group_files") or []:
        path = posts / "groups" / f"{slug}.md"
        out += ["", _group(root, path)] if path.exists() else ["", f"The group file {slug}.md does not exist."]
    return "\n".join(out)


def _professor(root: Path, path: Path, p: dict) -> str:
    out = [f"## {p['name']}, {p.get('university') or 'university unknown'} ({path.relative_to(root).as_posix()})", "", f"- Group: {p.get('group') or 'unknown'}", f"- Region: {p.get('region')}"]
    out += [f"- Fit for {NAMES.get(k, k)}: {f.get('grade')}. {f.get('why', '')}" for k, f in (p.get("fit") or {}).items()]
    out += [f"- Accepts students: {p.get('accepts_students', 'unknown')}. {p.get('accepts_evidence', '')}".rstrip(), f"- Themes: {', '.join(p.get('themes', []))}"]
    out += [f"- {link['title']}: {link['url']}" for link in p.get("links", [])]
    return "\n".join(out + [f"- Checked: {show_date(p.get('checked'))} ({p.get('depth', 'light')} look)"])


def show(root: Path, query: str, today: date | None = None) -> str:
    """The text for a post ID, a search key, a link, a site's number of the post, or a part of a name, a title, a university or a city."""
    warnings: list[str] = []
    posts, (all_rows, grades) = root / repo_paths.POSTS, _all_rows(root, today, warnings)
    wanted = fold(query.strip())
    if not wanted:
        raise SystemExit("Give a post ID such as A-021, a link, or a part of a name, a title or a university.")
    exact = [r for r in all_rows if wanted in (fold(r["id"]), *map(fold, search_keys(r["item"])))]
    if not exact and re.match(r"https?://", query.strip()):
        exact = [r for r in all_rows if url_key(r["url"]) == url_key(query.strip())]
        if not exact:
            return "No post in the table has this link. The table may have the post under another link, so search for its title too."
    if not exact:  # the site's own number of the post, such as 365744
        exact = [r for r in all_rows if wanted == post_number(r["url"]) or wanted in (fold(s.partition(":")[2]) for s in r["item"]["source_ids"])]
    if exact:
        return "\n\n".join([*warnings, *(_post(root, r, grades) for r in exact)])
    hits = [r for r in all_rows if any(wanted in fold(str(r[f] or "")) for f in ("title", "supervisor", "employer", "location")) or wanted in fold(r["item"]["title"])]
    files = [p for p in sorted((posts / "groups").glob("*.md")) if wanted in fold(p.stem) or wanted in fold(heading(p))]
    professors = [(p, d) for p, d in _records(root, repo_paths.PROFESSORS, warnings) if any(wanted in fold(d.get(f) or "") for f in ("name", "group", "university"))]
    if not hits and not files and not professors:
        return f"Nothing found for \"{query}\". The table has {len(all_rows)} posts."
    if len(hits) == 1:
        return "\n\n".join([*warnings, _post(root, hits[0], grades), *(_professor(root, *p) for p in professors[:5])])
    out = [*warnings, f"# {len(hits) or 'No'} posts in the table for \"{query}\"", ""]
    out += [f"- {r['id']}, grade {r['grade_text']}, deadline {r['deadline']}: {r['title']} ({r['supervisor']}; {r['employer']})" for r in hits]
    out += [part for p in professors[:5] for part in ("", _professor(root, *p))]
    if len(professors) > 5:
        out += ["", f"{len(professors) - 5} more professors: " + ", ".join(d["name"] for _, d in professors[5:])]
    if len(files) <= 3:
        out += [part for path in files for part in ("", _group(root, path))]
    else:
        out += ["", "Group findings: " + ", ".join(p.relative_to(root).as_posix() for p in files)]
    return "\n".join(out)


def _complications(root: Path, key: str, grade: dict) -> str:
    """The short list in the grade, or else the text under the note's heading "Complications", on one line."""
    if isinstance(grade.get("problems"), list) and grade["problems"]:
        return "; ".join(str(p).strip() for p in grade["problems"])
    path = root / repo_paths.POSTS / "notes" / f"{key}.md"
    found = re.search(r"^#+ [^\n]*complication[^\n]*\n(.*?)(?=^#+ |\Z)", path.read_text(encoding="utf-8"), re.M | re.S | re.I) if path.exists() else None
    return " ".join(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", line) for line in (found[1] if found else "").splitlines()).strip()


def list_posts(root: Path, person: str | None = None, min_grade: int = 0, closes_within: int | None = None, not_graded: bool = False,
               today: date | None = None) -> str:
    """The open posts that fit, soonest deadline first, one block for each post."""
    today, warnings = today or date.today(), []
    all_rows, grades = _all_rows(root, today, warnings)
    chosen, calls = [], []
    for r in all_rows:
        grade, left = (r["grade"] or {}).get("grade"), days_left(r["item"].get("deadline"), today)
        if not r["live"] or person not in (None, r["item"]["person"]) or (not_graded and r["grade"]):
            continue
        if closes_within is not None and (left is None or left > closes_within):
            continue
        if min_grade and not (isinstance(grade, int) and grade >= min_grade):
            calls += [f"{r['id']} ({'closes ' + r['deadline'] if left is not None else 'no deadline'})"] if grade == "call" else []
            continue
        chosen.append((left is None, left or 0, -grade if isinstance(grade, int) else 1, r["id"], r))
    what = " without a grade" if not_graded else f" with grade {min_grade} or better" if min_grade else ""
    out = [*warnings, f"{len(chosen)} open posts{what}" + (f" that close within {closes_within} days" if closes_within is not None else "") + (f", for {NAMES[person]}" if person else "") + "."]
    for no_deadline, left, *_, r in sorted(chosen, key=lambda c: c[:4]):
        out += ["", f"{r['id']}, " + ("not graded" if r["grade_text"] == NOT_GRADED else f"grade {r['grade_text']}") + ", "
                + ("no deadline" if no_deadline else f"closes {r['deadline']} ({left} days)") + f": {r['title']}",
                f"  {r['supervisor'] if r['grade'] else 'supervisor not looked up'}; {r['employer']}, {r['location']}; start: {r['start']}"]
        if (r["grade"] or {}).get("complications"):
            text = _complications(root, files_key(r["item"], grades), r["grade"])
            out.append("  Complications: " + (text[:400] + ("…" if len(text) > 400 else "") if text else "see the note"))
    if calls:
        out += ["", f"Also open: {len(calls)} call{'s' if len(calls) > 1 else ''} where the person writes the project, so there is no grade: {', '.join(calls)}"]
    return "\n".join(out)


def _open_places(root: Path, items: list[dict], warnings: list[str]) -> list[str]:
    """The question about each place that an advert named and that its region does not know."""
    regions, asked = read_records(root / repo_paths.REGIONS, warnings), {}
    for item in items:
        for match in item.get("matches") or []:
            region, place = regions.get(match.get("region")) or {}, match.get("unknown_place")
            known = [*(region.get("cities") or []), *(region.get("out_of_reach") or []), *(c for u in region.get("universities") or [] for c in u.get("cities") or [])]
            if place and region.get("status") == "watched" and not any(has_alias(name, place, _norm(place)) for name in known):
                asked.setdefault((match["region"], place), []).append(item["id"])
    return [f"Question about {region}: is \"{place}\" within reach? {', '.join(ids)} would be there. Add it to \"cities\" or to \"out_of_reach\"" for (region, place), ids in sorted(asked.items())]


def status(root: Path, today: date | None = None) -> str:
    """Where the search stands. An agent runs this at the start of a conversation."""
    warnings: list[str] = []
    all_rows, _ = _all_rows(root, today, warnings)
    decisions = root / repo_paths.DECISIONS
    step = next((line.strip() for line in decisions.read_text(encoding="utf-8").splitlines() if line.lower().startswith("current step:")), None) if decisions.exists() else None
    regions = [r.get("status", "found") for _, r in _records(root, repo_paths.REGIONS, warnings)]
    out = [step or "Current step: 1. Start (nothing is recorded yet; read guides/start.md)",
           f"People who search: {', '.join(NAMES.values()) or 'none yet'}", f"Professors: {len(_records(root, repo_paths.PROFESSORS, warnings))}",
           "Regions: " + (", ".join(f"{regions.count(s)} {s}" for s in ("watched", "chosen", "found", "not chosen", "dropped") if s in regions) or "none yet")]
    live = [r for r in all_rows if r["live"]]
    out.append(f"Posts: {len(all_rows)} in the table, {len(live)} open, {sum(not r['grade'] for r in live)} open without a grade")
    out += [f"  {STATUSES[s].capitalize()}: {n}" for s in ("applied", "not_applying") if (n := sum(r["status"].startswith(STATUSES[s]) for r in all_rows))]
    runs = root / repo_paths.WATCH / "runs.jsonl"
    last = [line for line in runs.read_text(encoding="utf-8").splitlines() if line.strip()][-1:] if runs.exists() else []
    if last:
        ran = date.fromisoformat(json.loads(last[0])["date"])
        out.append(f"Last run of the watch: {show_date(ran.isoformat())}, {((today or date.today()) - ran).days} days ago")
    else:
        out.append("The watch has not run yet")
    out += _open_places(root, [r["item"] for r in live], warnings)
    out += [f"Job site with a problem: {line}" for line in failing_sources(read_json(root / repo_paths.WATCH / "state.json", {}))]
    return "\n".join(out + [f"Warning: {w}" for w in dict.fromkeys(warnings)])
