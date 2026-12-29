"""The posts of the table: reading and writing their files, and small questions about one post."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import repo_paths
from data_files import DataError, read_json

from .common import Stub, fold, show_date, show_start

STATUSES = {"open": "open", "applied": "applied", "not_applying": "will not apply"}
OPEN_WITHOUT_DEADLINE_DAYS = 60  # after that, a post without a deadline counts as old


# ---------------------------------------------------------------- files

def read_agents_file(path: Path, field: str, empty, warnings: list[str]):
    """One field of a file that agents write. A missing file is empty. A file that cannot be read is also taken as
    empty, with a warning, because a typing error must not stop the daily run."""
    try:
        value = read_json(path, {}).get(field, empty)
        if not isinstance(value, type(empty)):
            raise DataError(f'{path.name} could not be read: "{field}" is not a {type(empty).__name__}')
        return value
    except DataError as error:
        warnings.append(f"{error}. It is ignored until somebody repairs it."[:300])
    except AttributeError:
        warnings.append(f'{path.name} could not be read: it has no "{field}". It is ignored until somebody repairs it.')
    return empty


def load_grades(root: Path, warnings: list[str]) -> dict:
    """{key: grade record}. The key is a table ID or a search key."""
    return read_agents_file(root / repo_paths.POSTS / "grades.json", "grades", {}, warnings)


def load_finds(root: Path, warnings: list[str]) -> list:
    return read_agents_file(root / repo_paths.POSTS / "search-finds.json", "finds", [], warnings)


def load_marks(root: Path, warnings: list[str]) -> dict:
    """{key: mark}. A mark with an unknown word is left out with a warning."""
    marks = read_agents_file(root / repo_paths.POSTS / "marks.json", "marks", {}, warnings)
    good = {key: mark for key, mark in marks.items() if isinstance(mark, dict) and mark.get("status") in STATUSES}
    warnings += [f"marks.json: {key} has no status that the program knows ({', '.join(STATUSES)}), so it counts as open" for key in marks if key not in good]
    return good


def load_register(root: Path) -> dict:
    return read_json(root / repo_paths.WATCH / "register.json", {"items": [], "next": {}})


# ---------------------------------------------------------------- one post

def search_keys(item: dict) -> list[str]:
    return ([item["search_key"]] if item.get("search_key") else []) + item.get("other_search_keys", [])


def keys_of(item: dict) -> list[str]:
    """The keys under which the grade, the mark and the files of a post can stand, the right one first. For a post that a
    deep search found, this is its search key, because its table ID can change when two versions of the table are put
    together. A post of the watch keeps its table ID, also when a deep search finds it later."""
    return [*search_keys(item), item["id"]] if item.get("found_by") == "search" else [item["id"], *search_keys(item)]


def record_for(item: dict, grades: dict) -> dict:
    """What an agent wrote about a post, also when it holds only corrections and no grade."""
    return grade_for(item, grades) or next((grades[key] for key in keys_of(item) if isinstance(grades.get(key), dict)), {})


def grade_for(item: dict, grades: dict) -> dict | None:
    """The grade record of a post, or None."""
    for key in keys_of(item):
        record = grades.get(key)
        if isinstance(record, dict) and record.get("grade") is not None:
            return record
    return None


def mark_for(item: dict, marks: dict) -> dict:
    """What the person said about applying."""
    return next((marks[key] for key in keys_of(item) if isinstance(marks.get(key), dict)), {})


def days_left(deadline: str | None, today: date) -> int | None:
    try:
        return (date.fromisoformat(deadline) - today).days if deadline else None
    except ValueError:
        return None


def corrected(item: dict, grades: dict) -> dict:
    """The item with the deadline that an agent wrote in grades.json, when there is one (guides/data-files.md). When
    the watch saw the deadline move after the agent checked it, the watch's date is the newer one and counts."""
    grade = record_for(item, grades)
    if "deadline" not in grade or (item.get("deadline_moved_on") or "") > (grade.get("deadline_checked") or ""):
        return item
    return {**item, "deadline": grade["deadline"]}


def is_live(item: dict, today: date) -> bool:
    left = days_left(item.get("deadline"), today)
    return left >= 0 if left is not None else (today - date.fromisoformat(item["first_seen"])).days <= OPEN_WITHOUT_DEADLINE_DAYS


def start_text(item: dict, grade: dict | None) -> tuple[str, str]:
    """The expected start and its sort date (YYYY-MM-DD, or empty when it has no date). A grading agent writes
    start_text and start_date in grades.json when the watch missed the start or read it wrong."""
    text = grade.get("start_text") if grade and isinstance(grade.get("start_text"), str) else None
    if text and text.strip():
        return text.strip(), iso_or_empty(grade.get("start_date"))
    return show_start(item.get("start")) or "not stated", _start_sort_date(item)


# ---------------------------------------------------------------- the same advert twice

_TITLE_NOISE = {"m", "f", "x", "d", "w", "phd", "ph", "position", "positions", "candidate", "student", "doctoral", "fellow",
                "the", "in", "of", "and", "for", "on", "a", "an", "at", "to", "with", "en", "eng",
                # words that say what kind of post it is, and nothing about its topic
                "research", "researcher", "assistant", "associate", "junior", "early", "stage", "funded", "fully", "project", "job", "vacancy", "fellowship",
                "scholarship", "studentship", "all", "genders", "gender", "welcome", "pre", "prae", "doc", "predoctoral", "university",
                "wissenschaftliche", "wissenschaftlicher", "mitarbeiter", "mitarbeiterin", "mitarbeitende", "r", "innen", "universitatsassistent",
                "universitatsassistentin", "projektassistent", "doktorand", "doktorandin", "stipendiat", "promovendus"}


def _title_tokens(title: str) -> set[str]:
    return {t for t in re.split(r"\W+", fold(title)) if t and t not in _TITLE_NOISE}


_PLACE_NOISE = {"university", "universitat", "universiteit", "universitet", "universite", "institute", "technology", "science", "sciences",
                "department", "faculty", "school", "campus", "of", "and", "the", "for", "de", "van"}


def _same_place(item: dict, stub: Stub, universities_of) -> bool:
    """Whether two posts can be at the same employer. When both employers are universities that the watch knows, their
    names decide. When only one is, the employers must have a word in common. Otherwise it is False only when both
    name an employer or a place and the two have no word in common."""
    first, second = universities_of(item.get("employer")), universities_of(stub.employer)
    if first and second:
        return bool(first & second)
    words = lambda *texts: {w for w in re.split(r"[\W\d_]+", fold(" ".join(t or "" for t in texts))) if len(w) > 1 and w not in _PLACE_NOISE}
    if (first or second) and item.get("employer") and stub.employer:
        return bool(words(item["employer"]) & words(stub.employer))
    a, b = words(item.get("employer"), item.get("location")), words(stub.employer, stub.location)
    return not a or not b or bool(a & b)


def find_duplicate(register: dict, person: str, stub: Stub, universities_of=lambda employer: set(), today: date | None = None) -> dict | None:
    """The same advert often appears on a national board and on EURAXESS with slightly different
    titles. Treat it as a duplicate when the URL matches, or when the titles share most words and
    the deadlines do not contradict each other. Two adverts from one source with different ids are
    never duplicates: two real adverts of one university had the same title and deadline but other topics.
    A reader that finds one advert in two languages gives the ID of the other one in extra["twin_id"].
    universities_of gives the watched universities that an employer's name stands for.
    A post that is closed or old is never the same as a new advert with a similar title, because many posts have the
    same title every year."""
    tokens = _title_tokens(stub.title)
    ref, twin = f"{stub.source}:{stub.source_id}", f"{stub.source}:{(stub.extra or {}).get('twin_id')}"
    for item in register["items"]:
        if item["person"] != person:
            continue
        if twin in item["source_ids"] or ref in item["source_ids"]:
            return item
        same_source = [r for r in item["source_ids"] if r.partition(":")[0] == stub.source]
        if item["url"] == stub.url or (stub.url and url_key(item["url"]) == url_key(stub.url)):
            return item
        if same_source or not is_live(item, today or date.today()):
            continue
        other = _title_tokens(item["title"])
        both_dates = bool(item.get("deadline") and stub.deadline)
        # "Research assistant" is the title of many posts, and one word such as "robotics" says little. Then a second row
        # for the same post is better than a post that nobody sees.
        if not tokens or not other or (min(len(tokens), len(other)) == 1 and not both_dates):
            continue
        overlap = len(tokens & other) / len(tokens | other)
        same_deadline = not both_dates or item["deadline"] == stub.deadline
        if overlap >= 0.75 and same_deadline and _same_place(item, stub, universities_of):
            return item
    return None


# ---------------------------------------------------------------- posts found by deep searches

# Parameters that only say where a click came from, or in which language the page is shown.
_NOT_THE_POST = re.compile(r"(?:utm_\w+|fbclid|gclid|msclkid|mc_[ce]id|trk|trackingid|_ga|lang|language|locale)=", re.I)
# Where job sites write the number of a post: after "job", "vacancies" or "stilling" in the path, as "...-j2966.html" at WU, as
# "jobID:12345" at Varbi, or as a parameter. A year is not a number of a post.
_ID = r"((?!20\d\d(?:[/?]|$))\d{4,}|[0-9a-f]{8}-[0-9a-f-]{27})"
_POST_NUMBER = re.compile(rf"/(?:jobs?|vacanc(?:y|ies)|vacatures?|stilling|lediga-jobb)/(?:[^/?]+/)*?{_ID}(?=[/?]|$)|"
                          r"-j(\d+)\.html|/jobid:(\d+)|[?&](?:jobofferid|projectid|jobid|vacancyid)=([\w-]+)", re.I)


def post_number(url: str | None) -> str:
    """The number that the site gave the post, as it stands in the link, or an empty string."""
    m = _POST_NUMBER.search(re.sub(r"#.*$", "", url or "", flags=re.S))
    return next(filter(None, m.groups()), "").lower() if m else ""


def url_key(url: str | None) -> str:
    """What a link says about the post, for comparing links that people copied, that a source adapter gave, or that belong to another
    language of the same page. It is the site and the site's number of the post. A link without such a number counts as a whole,
    without its scheme, "www.", fragment, final slash and the parameters that do not name the post."""
    u = re.sub(r"#(?![/!]).*$", "", (url or "").strip(), flags=re.S)  # after #/ or #! some sites name the post
    u = re.sub(r"^https?://(www\.)?", "", u, flags=re.I)
    host, sep, rest = u.partition("/")
    if number := post_number("/" + rest):
        return f"{host.lower()} {number}"
    path, _, query = rest.partition("?")
    query = "&".join(p for p in query.split("&") if p and not _NOT_THE_POST.match(p))
    return (host.lower() + sep + path).rstrip("/") + ("?" + query if query else "")


# ---------------------------------------------------------------- sort dates

_SEASON_MONTH = {"spring": 3, "summer": 6, "autumn": 9, "winter": 12}
_PART_MONTH = {"early": 1, "mid": 6, "late": 10}


def iso_or_empty(value) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return ""


def _start_sort_date(item: dict) -> str:
    """The earliest date that the expected start allows, as YYYY-MM-DD, for sorting the page by start. It comes from
    the first part of the start that names a year. It is empty when the start names no date, as in "as soon as
    possible" or a month without a year, so such rows sort last."""
    for p in (item.get("start") or {}).get("parts") or []:
        try:
            kind, year = p.get("kind"), p.get("year")
            if kind == "date":
                return date.fromisoformat(p["date"]).isoformat()
            if kind == "month":
                return date(year, p["month"], 1).isoformat()
            if kind == "season":
                month = _SEASON_MONTH[p["season"]] + {"mid": 1, "late": 2}.get(p.get("part"), 0)
                return date(year, min(month, 12), 1).isoformat()
            if kind == "part":
                return date(year, _PART_MONTH[p["part"]], 1).isoformat()
            if kind == "quarter":
                return date(year, 3 * p["quarter"] - 2, 1).isoformat()
            if kind == "year":
                return date(year, 1, 1).isoformat()
        except (KeyError, TypeError, ValueError):
            continue
    return ""


def grade_sort(grade: dict | None) -> str:
    if grade is None or isinstance(grade.get("grade"), bool):
        return ""
    try:
        return format(float(grade["grade"]), "g")
    except (TypeError, ValueError):
        return ""
