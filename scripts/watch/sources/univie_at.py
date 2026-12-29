"""Austria: University of Vienna job portal (jobs.univie.ac.at, SAP SuccessFactors career site).

The portal front page fills its job list with JavaScript, but the category pages under
``/go/...`` are server-rendered HTML tables. The "Praedoc" category
(``/go/Praedoc/8877001/``) holds every prae-doc post: "Universitätsassistent*in Praedoc",
"Wiss. Projektmitarbeiter*in Praedoc", "PhD Position: ..." (31 rows on 30 November 2026,
25 rows per page, paged by ``/go/Praedoc/8877001/<startrow>/``). Rows give title, faculty
("39 Faculty of Computer Science") and posting date. The advert page carries the full text
and "Application deadline: MM/DD/YYYY" (English pages) or "Bewerbungsfrist: DD.MM.YYYY"
(German pages).

Most posts are listed twice, as a German and an English advert with different ids. When a
German and an English row share faculty code and posting date and their ids are close
(within 5000), only the English row is returned and the German id is kept in
``extra["twin_id"]``. A German-only post (no English twin) is returned as it is.

The category RSS feed (``/services/rss/category/?catid=8877001``) is not used because it
returns only the 10 newest items.
"""
from __future__ import annotations

import html
import re
import time

from ..common import Stub, html_to_text, http_get, parse_date

NAME = "univie_at"
DESCRIPTION = "University of Vienna job portal, Praedoc category (all prae-doc / PhD posts)"
INSTITUTIONS = ["University of Vienna"]
EXPECT_NONEMPTY = True
MONTH_FIRST_DATES = True  # English pages write MM/DD/YYYY ("Application deadline: 01/15/2027")

BASE = "https://jobs.univie.ac.at"
CATEGORY = "/go/Praedoc/8877001/"
PAGE = 25
MAX_PAGES = 8
SORT = "?q=&sortColumn=referencedate&sortDirection=desc"

_ROW = re.compile(r'<tr class="data-row">(.*?)</tr>', re.S)
_TITLE = re.compile(r'<a href="(/job/[^"]+/(\d+)/)" class="jobTitle-link">([^<]+)</a>')
_TOTAL = re.compile(r"(?:Results|Ergebnisse)\s+\d+\s+(?:to|bis)\s+\d+\s+(?:of|von)\s+(\d+)", re.I)
_GERMAN = re.compile(r"(\*in\b|ä|ö|ü|ß|fakultät|zentrum|institut für|universitätsassistent|projektmitarbeiter|wiss\.)", re.I)


def _cell(row: str, cls: str) -> str:
    m = re.search(rf'<td class="col{cls}[^"]*"[^>]*>.*?<span class="job{cls}">(.*?)</span>', row, re.S)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def _iso_eu(text: str) -> str | None:
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(20\d\d)", text)
    return parse_date(f"{m[3]}-{m[2]}-{m[1]}") if m else None


def _rows(page: str) -> list[dict]:
    rows = []
    for raw in _ROW.findall(page):
        t = _TITLE.search(raw)
        if not t:
            continue
        facility = _cell(raw, "Facility")
        code = re.match(r"(\d+)\s+(.*)", facility)
        rows.append({
            "id": t.group(2), "path": t.group(1), "title": html.unescape(t.group(3)).strip(),
            "category": _cell(raw, "Department"), "facility": code.group(2) if code else facility,
            "code": code.group(1) if code else facility, "posted": _iso_eu(_cell(raw, "Date")),
        })
    return rows


def _is_german(row: dict) -> bool:
    return bool(_GERMAN.search(row["title"] + " " + row["facility"]))


def _drop_german_twins(rows: list[dict]) -> list[dict]:
    """Pair each German row with the nearest-id English row of the same faculty and date."""
    german = [r for r in rows if _is_german(r)]
    english = [r for r in rows if not _is_german(r)]
    used: set[str] = set()
    for de in german:
        candidates = [en for en in english if en["id"] not in used and en["code"] == de["code"]
                      and en["posted"] == de["posted"] and abs(int(en["id"]) - int(de["id"])) <= 5000]
        if candidates:
            en = min(candidates, key=lambda r: abs(int(r["id"]) - int(de["id"])))
            used.add(en["id"])
            en["twin_id"] = de["id"]
            de["drop"] = True
    return [r for r in rows if not r.get("drop")]


def list_posts() -> list[Stub]:
    rows: list[dict] = []
    total = None
    for page_no in range(MAX_PAGES):
        start = page_no * PAGE
        url = BASE + CATEGORY + (f"{start}/" if start else "") + SORT
        page = http_get(url)
        found = _rows(page)
        if page_no == 0:
            m = _TOTAL.search(page)
            if not m and not found:
                raise RuntimeError("Univie Praedoc page has no result rows and no result count; layout may have changed")
            total = int(m.group(1)) if m else None
        if 'class="data-row"' in page and not found:
            raise RuntimeError("Univie result rows found but titles could not be parsed; layout may have changed")
        rows.extend(found)
        if not found or len(found) < PAGE or (total is not None and len(rows) >= total):
            break
        time.sleep(1)
    if total is not None and len(rows) < total:
        raise RuntimeError(f"Univie Praedoc page announces {total} posts, but {len(rows)} were read")
    stubs = []
    for r in _drop_german_twins(rows):
        extra = {"category": r["category"], "faculty_code": r["code"], "posted": r["posted"]}
        if r.get("twin_id"):
            extra["twin_id"] = r["twin_id"]
        stubs.append(Stub(
            source=NAME, source_id=r["id"], url=BASE + r["path"], title=r["title"],
            employer=f"University of Vienna, {r['facility']}" if r["facility"] else "University of Vienna",
            location="Vienna", extra=extra,
        ))
    return stubs


def _deadline(page: str) -> str | None:
    m = re.search(r"(Application deadline|Bewerbungsfrist)\s*:?\s*(?:</[^>]+>\s*)*(\d{1,2})([./])(\d{1,2})\3(20\d\d)", page, re.I)
    if m:
        a, sep, b, year = m.group(2), m.group(3), m.group(4), m.group(5)
        month, day = (a, b) if sep == "/" else (b, a)   # English pages use MM/DD/YYYY
        iso = parse_date(f"{year}-{month}-{day}")
        if iso:
            return iso
    m = re.search(r'itemprop="validThrough" content="\w{3} (\w{3}) (\d{1,2}) [\d:]+ \w+ (20\d\d)"', page)
    return parse_date(f"{m[2]} {m[1]} {m[3]}") if m else None


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('itemprop="description"')
    if start < 0:
        raise RuntimeError(f"Univie advert {stub.source_id} has no description block; layout may have changed")
    start = page.find(">", start) + 1
    stop = page.find('<div id="jobCategoryToken"', start)
    if stop < 0:
        stop = page.find('<aside id="similar-jobs"', start)
    stub.text = html_to_text(page[start: stop if stop > start else None])[:30000]
    stub.deadline = _deadline(page) or stub.deadline
    ref = re.search(r"(?:Job ID|Stellen ID)\s*:\s*(\d+)", stub.text)
    if ref:
        stub.extra["job_id"] = ref.group(1)
    return stub
