"""results/posts.html, the table of posts that a person opens, and data/posts/INDEX.md, the same posts for agents."""
from __future__ import annotations

import re
from datetime import date
from html import escape
from pathlib import Path

import repo_paths
from data_files import read_json

from .common import show_date
from .people import NAMES
from .posts import STATUSES, corrected, grade_for, grade_sort, is_live, iso_or_empty, keys_of, load_grades, load_marks, load_register, mark_for, record_for, start_text

NOT_GRADED = "—"
UNKNOWN = "unknown"
_RANK = {"open": 0, "open (old, no deadline)": 1, "closed": 2, STATUSES["applied"]: 3, STATUSES["not_applying"]: 4}


def _supervisor(grade: dict | None) -> str:
    if grade is None:
        return NOT_GRADED
    known = [str(grade[k]).strip() for k in ("supervisor", "group") if grade.get(k) and str(grade[k]).strip()]
    if grade.get("supervisor_source") == "unknown" or not known:
        return UNKNOWN
    return ", ".join(known) + (" (inferred)" if grade.get("supervisor_source") == "inferred" else "")


def _complications(grade: dict | None) -> str:
    if grade is None or not isinstance(grade.get("complications"), bool):
        return NOT_GRADED
    if not grade["complications"]:
        return "none"
    problems = grade.get("problems")
    return "; ".join(str(p).strip() for p in (problems if isinstance(problems, list) else []) if str(p).strip()) or "yes, see the note"


def rows(register: dict, today: date, grades: dict, marks: dict) -> dict[str, list[dict]]:
    """The rows of the table for each person, in the table's order: open posts first, then the soonest deadline."""
    out: dict[str, list[dict]] = {person: [] for person in NAMES}
    for item in (corrected(i, grades) for i in register["items"]):
        if item["person"] not in out:
            continue
        grade, mark, live = grade_for(item, grades), mark_for(item, marks), is_live(item, today)
        status = STATUSES[mark.get("status", "open")]
        if status == "open" and not live:
            status = "closed" if item.get("deadline") else "open (old, no deadline)"
        record = record_for(item, grades)
        title = record.get("display_title") if isinstance(record.get("display_title"), str) else None
        start, start_sort = start_text(item, record)
        out[item["person"]].append({
            "item": item, "id": item["id"], "grade": grade, "grade_text": str(grade["grade"]) if grade else NOT_GRADED,
            "status": status + (f": {mark['note']}" if mark.get("note") else ""), "rank": _RANK[status], "live": live and _RANK[status] < 2,
            "deadline": show_date(item["deadline"]) if item.get("deadline") else "not stated", "start": start, "start_sort": start_sort,
            "title": (title or "").strip() or item["title"], "url": item["url"], "supervisor": _supervisor(grade),
            "employer": item["employer"], "location": item["location"], "complications": _complications(grade),
        })
    for person in out:
        out[person].sort(key=lambda r: (r["rank"], r["item"].get("deadline") or "9999", id_number(r["id"])))
    return out


def id_number(post_id: str) -> int:
    """12 for A-012, so that A-1000 comes after A-999."""
    return int(re.sub(r"\D", "", post_id) or 0)


# ---------------------------------------------------------------- the page
#
# The page needs no other file: the style and the sorting script are inside it. Every text value is escaped.

def _text(value) -> str:
    """A text value for the page: on one line, with &, <, >, " and ' escaped."""
    return escape(" ".join(("" if value is None else str(value)).split()), quote=True)


def _td(text: str, sort: str | None = None, cls: str = "") -> str:
    """One table cell. text is already escaped HTML. sort is the value the column sorts by, when it is not the text."""
    attrs = (f' class="{cls}"' if cls else "") + (f' data-sort="{_text(sort)}"' if sort is not None else "")
    return f"<td{attrs}>{text}</td>"


def _row(index: int, r: dict) -> str:
    sort = grade_sort(r["grade"])
    colour = f"g{sort}" if sort in {"0", "1", "2", "3", "4", "5"} else "gx"
    why = f'<div class="why">{_text(r["grade"]["reason"])}</div>' if r["live"] and (r["grade"] or {}).get("reason") else ""
    problem = (r["grade"] or {}).get("complications") is True
    title = _text(r["title"])
    if re.match(r"https?://", r["url"] or "", re.I):  # only web links; a "javascript:" link would run a script
        title = f'<a href="{_text(r["url"])}" target="_blank" rel="noopener noreferrer">{title}</a>'
    cells = [
        _td(_text(r["id"]), str(id_number(r["id"])), "id"),
        _td(f'<span class="grade {colour}">{_text(r["grade_text"])}</span>', sort, "num"),
        _td(_text(r["status"]), str(r["rank"]), "status"),
        _td(_text(r["deadline"]), iso_or_empty(r["item"].get("deadline")), "date"),
        _td(_text(r["start"]), r["start_sort"], "start"),
        _td(title + why, r["title"] if why else None, "post"),
        _td(_text(r["supervisor"]), "" if r["supervisor"] in {NOT_GRADED, UNKNOWN} else None, "sup"),
        _td(", ".join(_text(v) for v in (r["employer"], r["location"]) if v), None, "place"),
        _td(_text(r["complications"]).replace("; ", "<br>") if problem else _text(r["complications"]), "" if r["complications"] in {NOT_GRADED, "none"} else None, "comp warn" if problem else "comp"),
    ]
    muted = "" if r["live"] else ' class="closed"'
    return f'<tr data-index="{index}"{muted}>{"".join(cells)}</tr>'


# (header, how the column sorts, the direction of the first click). Grades sort from the best down at first.
_COLUMNS = [("ID", "num", "ascending"), ("Grade", "num", "descending"), ("Status", "num", "ascending"), ("Deadline", "date", "ascending"),
            ("Expected start", "date", "ascending"), ("Post", "text", "ascending"), ("Supervisor / group", "text", "ascending"),
            ("Employer and place", "text", "ascending"), ("Complications", "text", "ascending")]

_STYLE = """
:root {
  color-scheme: light dark;
  --bg: #f5f6f8; --surface: #ffffff; --text: #1f2328; --muted: #6e7781; --border: #d8dee4;
  --head: #eaeef2; --alt: #f9fafb; --hover: #eef4fc; --link: #0a5bb5; --warn: #9a5b00;
  --g5-bg: #1a7f37; --g5-fg: #ffffff; --g4-bg: #b4ebc1; --g4-fg: #0d4a1f; --g3-bg: #fdefc0; --g3-fg: #6a4b00;
  --g2-bg: #ffdcbf; --g2-fg: #8a3b00; --g1-bg: #ffd5d5; --g1-fg: #8c1c1c; --g0-bg: #e4e7eb; --g0-fg: #57606a;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --surface: #151b23; --text: #e6edf3; --muted: #8b949e; --border: #30363d;
    --head: #1f2630; --alt: #121820; --hover: #1c2633; --link: #6cb6ff; --warn: #e3b341;
    --g5-bg: #238636; --g5-fg: #ffffff; --g4-bg: #1d4a2a; --g4-fg: #9fe3ae; --g3-bg: #4a3a05; --g3-fg: #f2cc60;
    --g2-bg: #5a2c0c; --g2-fg: #ffb77c; --g1-bg: #5c1d1d; --g1-fg: #ffa0a0; --g0-bg: #2d333b; --g0-fg: #9aa4ae;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
main { padding: 1.25rem clamp(0.75rem, 2.5vw, 2rem) 2.5rem; }
h1 { font-size: 1.35rem; margin: 0; }
.updated { margin: 0.2rem 0 0; color: var(--muted); font-size: 0.9rem; }
section { margin-top: 1.6rem; }
.head { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem; }
h2 { font-size: 1.15rem; margin: 0; }
.reset { font: inherit; font-size: 0.8rem; padding: 0.15rem 0.6rem; border: 1px solid var(--border); border-radius: 6px;
  background: var(--surface); color: var(--text); cursor: pointer; }
.reset[hidden] { display: none; }
.box { overflow: auto; max-height: calc(100vh - 4.5rem); max-height: calc(100dvh - 4.5rem);
  border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }
table { border-collapse: separate; border-spacing: 0; width: 100%; min-width: 1100px; font-size: 14px; }
th, td { text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); }
td { padding: 0.5rem 0.65rem; }
tbody tr:last-child td { border-bottom: 0; }
thead th { position: sticky; top: 0; z-index: 1; background: var(--head); padding: 0; white-space: nowrap; }
th button { display: flex; align-items: center; gap: 0.35rem; width: 100%; margin: 0; padding: 0.55rem 0.65rem;
  border: 0; background: none; color: inherit; font: inherit; font-weight: 600; text-align: left; cursor: pointer; }
th button:hover { color: var(--link); }
th button:focus-visible { outline: 2px solid var(--link); outline-offset: -2px; }
.arrow::after { content: "\\2195"; opacity: 0.35; font-size: 0.85em; }
th[aria-sort="ascending"] .arrow::after { content: "\\25B2"; opacity: 1; }
th[aria-sort="descending"] .arrow::after { content: "\\25BC"; opacity: 1; }
tbody tr:nth-child(even) td { background: var(--alt); }
tbody tr:hover td { background: var(--hover); }
td.id, td.date { white-space: nowrap; }
td.comp { min-width: 10rem; }
td.num { text-align: center; }
td.status { min-width: 6rem; }
td.start { min-width: 7rem; }
td.post { min-width: 17rem; }
.why { margin-top: 0.2rem; color: var(--muted); font-size: 0.92em; }
td.sup, td.place { min-width: 9rem; }
td.warn { color: var(--warn); }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
.grade { display: inline-block; min-width: 1.75em; padding: 0.05rem 0.45rem; border-radius: 999px;
  font-weight: 700; text-align: center; }
.g5 { background: var(--g5-bg); color: var(--g5-fg); }
.g4 { background: var(--g4-bg); color: var(--g4-fg); }
.g3 { background: var(--g3-bg); color: var(--g3-fg); }
.g2 { background: var(--g2-bg); color: var(--g2-fg); }
.g1 { background: var(--g1-bg); color: var(--g1-fg); }
.g0 { background: var(--g0-bg); color: var(--g0-fg); }
.gx { color: var(--muted); }
tr.closed td, tr.closed td.warn, tr.closed a { color: var(--muted); }
tr.closed .grade { opacity: 0.5; }
.empty { color: var(--muted); }
@media (max-width: 640px) {
  body { font-size: 14px; }
  table { font-size: 13px; }
}
"""

_SCRIPT = """
(function () {
  "use strict";
  var collator = new Intl.Collator(undefined, {numeric: true, sensitivity: "base"});
  function value(row, col) {
    var cell = row.cells[col];
    return cell.hasAttribute("data-sort") ? cell.getAttribute("data-sort") : cell.textContent.trim();
  }
  function compare(type, a, b) {
    if (type === "num") { return parseFloat(a) - parseFloat(b); }
    if (type === "date") { return a < b ? -1 : (a > b ? 1 : 0); }
    return collator.compare(a, b);
  }
  function byIndex(a, b) { return a.getAttribute("data-index") - b.getAttribute("data-index"); }
  Array.prototype.forEach.call(document.querySelectorAll("section.person"), function (section) {
    var table = section.querySelector("table");
    var reset = section.querySelector("button.reset");
    if (!table) { return; }
    var body = table.tBodies[0];
    var heads = Array.prototype.slice.call(table.tHead.rows[0].cells);
    function show(rows, col, dir) {
      rows.forEach(function (row) { body.appendChild(row); });
      heads.forEach(function (th, i) {
        if (i === col) { th.setAttribute("aria-sort", dir); } else { th.removeAttribute("aria-sort"); }
      });
      reset.hidden = col < 0;
    }
    function sortBy(col, dir) {
      var type = heads[col].getAttribute("data-type");
      var sign = dir === "ascending" ? 1 : -1;
      var rows = Array.prototype.slice.call(body.rows);
      rows.sort(function (a, b) {
        var va = value(a, col), vb = value(b, col);
        if (va === "" || vb === "") {
          if (va !== vb) { return va === "" ? 1 : -1; }  // rows without a value stay last in both directions
        } else {
          var c = compare(type, va, vb);
          if (c) { return sign * c; }
        }
        return byIndex(a, b);
      });
      show(rows, col, dir);
    }
    heads.forEach(function (th, col) {
      th.querySelector("button").addEventListener("click", function () {
        var now = th.getAttribute("aria-sort");
        sortBy(col, now ? (now === "ascending" ? "descending" : "ascending") : th.getAttribute("data-first"));
      });
    });
    reset.addEventListener("click", function () {
      show(Array.prototype.slice.call(body.rows).sort(byIndex), -1, "");
    });
  });
})();
"""


def failing_sources(state: dict) -> list[str]:
    """One line for each job site that could not be read in the last run."""
    return [f"{name}: not read since {show_date(h['last_ok']) if h.get('last_ok') else 'the start'}. {h.get('last_error') or ''}".strip()
            for name, h in sorted(state.get("health", {}).items()) if h.get("status") != "ok"]


def posts_page(all_rows: dict[str, list[dict]], today: date, failing: list[str]) -> str:
    head = "".join(f'<th data-type="{kind}" data-first="{first}"><button type="button" title="Sort by {_text(name)}">{_text(name)}'
                   '<span class="arrow" aria-hidden="true"></span></button></th>' for name, kind, first in _COLUMNS)
    out = ["<!DOCTYPE html>", "<!-- Written by scripts/phd_search.py render. Do not edit by hand. -->", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">', '<meta name="color-scheme" content="light dark">',
           "<title>PhD posts</title>", f"<style>{_STYLE}</style>", "</head>", "<body>", "<main>", "<h1>PhD posts</h1>",
           f'<p class="updated">Updated {show_date(today.isoformat())}. Grades go from 1 (no fit) to 5 (great fit). \"{NOT_GRADED}\" means not graded yet, and \"call\" means that you write the project yourself, so the fit depends on what you propose. The main reason for a grade stands below the title. Click a column to sort. '
           "Check the deadline on the advert before you rely on it.</p>"]
    if failing:
        out.append('<p class="updated">Some job sites could not be read, so new posts may be missing. Ask your agent to repair them: ' + _text(", ".join(f.split(":")[0] for f in failing)) + ".</p>")
    for person, rs in all_rows.items():
        out += [f'<section class="person" id="{_text(person)}">', f'<div class="head"><h2>{_text(NAMES[person])}</h2><button type="button" class="reset" hidden>Default order</button></div>']
        if rs:
            out += ['<div class="box">', "<table>", f"<thead><tr>{head}</tr></thead>", "<tbody>", *(_row(n, r) for n, r in enumerate(rs)), "</tbody>", "</table>", "</div>", "</section>"]
        else:
            out += ['<p class="empty">No posts yet.</p>', "</section>"]
    out += ["</main>", f"<script>{_SCRIPT}</script>", "</body>", "</html>", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- the index for agents

def heading(path: Path) -> str:
    """The first heading of a Markdown file, or the file's name when it has none."""
    return next((line[2:].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("# ")), path.stem)


def files_key(item: dict, grades: dict) -> str:
    """The name of the post's note, advert and mark: the search key of the deep search that found it, or its table ID. A
    post of the watch that a deep search found later too keeps the name under which it was graded."""
    return next((k for k in keys_of(item) if k in grades), keys_of(item)[0])


def index(all_rows: dict[str, list[dict]], grades: dict, posts: Path, warnings: list[str]) -> str:
    cell = lambda s: " ".join(str(s or "").replace("|", "/").split())
    link = lambda folder, name, text: f"[{text}]({folder}/{name})" if (posts / folder / name).exists() else NOT_GRADED
    out = ["# Index of posts, groups and findings", "", "`python scripts/phd_search.py render` writes this file; do not edit it by hand. "
           "`python scripts/phd_search.py show <ID or name>` prints everything about one post or group.", ""]
    posts_of: dict[str, list[str]] = {}
    for person, rs in all_rows.items():
        out += [f"## {NAMES[person]}", "", "| ID | Grade | Post | Supervisor | Group findings | Note | Advert |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for r in sorted(rs, key=lambda r: id_number(r["id"])):
            key, found = files_key(r["item"], grades), []
            for slug in (r["grade"] or {}).get("group_files") or []:
                posts_of.setdefault(slug, []).append(r["id"])
                if (posts / "groups" / f"{slug}.md").exists():
                    found.append(f"[{slug}](groups/{slug}.md)")
                else:
                    warnings.append(f"{r['id']}: grades.json names the group file {slug}.md, which does not exist")
            out.append(f"| {r['id']} | {cell(r['grade_text'])} | {cell(r['title'])} | {cell((r['grade'] or {}).get('supervisor')) or NOT_GRADED} | "
                       f"{', '.join(found) or NOT_GRADED} | {link('notes', key + '.md', 'note')} | {link('adverts', key + '.txt', 'advert')} |")
        out.append("")
    out += ["## Groups", "", "| Group | Findings | Posts |", "| --- | --- | --- |"]
    out += [f"| {cell(heading(p))} | [{p.stem}](groups/{p.name}) | {', '.join(posts_of.get(p.stem, [])) or NOT_GRADED} |" for p in sorted((posts / "groups").glob("*.md"))]
    return "\n".join(out).rstrip() + "\n"


def write_table(root: Path, today: date, warnings: list[str]) -> list[Path]:
    """Write the page and the index from the register, the grades and the marks. Changes no data."""
    grades = load_grades(root, warnings)
    all_rows = rows(load_register(root), today, grades, load_marks(root, warnings))
    failing = failing_sources(read_json(root / repo_paths.WATCH / "state.json", {}))
    written = []
    if not any(all_rows.values()) and not (root / repo_paths.POSTS_PAGE).exists():
        return written  # no post yet, so there is nothing to look at
    for path, text in ((repo_paths.POSTS_PAGE, posts_page(all_rows, today, failing)), (f"{repo_paths.POSTS}/INDEX.md", index(all_rows, grades, root / repo_paths.POSTS, warnings))):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8", newline="\n")
        written.append(root / path)
    return written
