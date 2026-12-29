"""Sweden: Linköping University's own vacancies pages (liu.se).

https://liu.se/en/work-at-liu/vacancies and its Swedish twin https://liu.se/jobba-pa-liu/lediga-jobb
list every open LiU job in one table (``#jobListingsTable``) with title, last application date,
reference number (diarienummer), city, department, occupational area and the advert URL. The
list is complete without paging; filtering happens in the browser.

Until 30 November 2026 the table rows were in the page itself. Since LiU's site update that
evening the table body is empty and the browser fills it from the JSON address in the table's
``data-ajax-url`` attribute (/api/job/listings), one array of cells per job in the column order
of the table header. That address returns Swedish text by default and English with
``sc_lang=en``; the English list has the same jobs, but only adverts published in English have
a title there (19 of 89 on 1 December 2026). The adapter reads the header from the page and the
rows from the JSON address, and still reads rows from the page if they come back.

The reference number is the stable id and is shared by both language versions. Some doctoral
posts are advertised only in Swedish (2 of 17 on 30 November 2026), so both lists are read:
four listing requests per run. The same data is in the ReachMee RSS feeds linked from the page
(liu.se/rss/liu-jobs-en.rss and -sv.rss); the table is used because it gives liu.se advert URLs.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse

from ..common import Stub, fold, html_to_text, http_get, http_json, looks_like_phd, parse_date

NAME = "liu_se"
DESCRIPTION = "Linköping University vacancies (liu.se, English and Swedish lists), doctoral student posts"
INSTITUTIONS = ["Linköping University"]
# Zero doctoral posts can happen in quiet periods, so emptiness is not treated as breakage by the
# engine; a missing or empty job table (all job types) raises instead.
EXPECT_NONEMPTY = False

LISTS = (("en", "https://liu.se/en/work-at-liu/vacancies"), ("sv", "https://liu.se/jobba-pa-liu/lediga-jobb"))
EMPLOYER = "Linköping University"
_HEADERS = {
    "job": "title", "anställning": "title",
    "published to": "deadline", "sista ans. dag": "deadline",
    "employment type": "employment", "anställningsform": "employment",
    "external id": "ref", "diarienummer": "ref",
    "city": "city", "ort": "city",
    "department": "department", "institution": "department",
    "occupational area": "area", "yrkesområde": "area",
    "position": "position", "befattning": "position",
    "url": "url",
}
_DOCTORAL = re.compile(r"\b(phd students?|doktorand(er)?)\b", re.I)


def _cell_text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _table(page: str, url: str, lang: str) -> list[dict]:
    m = re.search(r'(<table[^>]*\bid="jobListingsTable"[^>]*>)(.*?)</table>', page, re.S)
    if not m:
        raise RuntimeError(f"no job table (#jobListingsTable) in {url}; the page layout may have changed")
    head = re.search(r"<thead>(.*?)</thead>", m.group(2), re.S)
    body = re.search(r"<tbody>(.*?)</tbody>", m.group(2), re.S)
    if not head or not body:
        raise RuntimeError(f"job table in {url} has no header or body")
    keys = [_HEADERS.get(_cell_text(h).lower(), "") for h in re.findall(r"<th[^>]*>(.*?)</th>", head.group(1), re.S)]
    for needed in ("title", "url"):
        if needed not in keys:
            raise RuntimeError(f"job table in {url} has no {needed!r} column (headers changed?)")
    raw = [[_cell_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
           for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body.group(1), re.S)]
    ajax = re.search(r'\bdata-ajax-url="([^"]+)"', m.group(1))
    if not any(len(cells) == len(keys) for cells in raw) and ajax:
        api = urllib.parse.urljoin(url, html.unescape(ajax.group(1)))
        if lang == "en":
            api += ("&" if "?" in api else "?") + "sc_lang=en"
        data = http_json(api)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise RuntimeError(f"job list at {api} is not the expected JSON ({{'data': [...]}})")
        raw = [[_cell_text(str(c)) for c in cells] for cells in data["data"] if isinstance(cells, list)]
        url = api
    rows = []
    for cells in raw:
        if len(cells) != len(keys):
            continue
        row = {k: v for k, v in zip(keys, cells) if k}
        if row.get("title") and row.get("url"):  # the English list leaves Swedish-only adverts untitled
            rows.append(row)
    if not rows:
        raise RuntimeError(f"job table in {url} has no rows; the page layout may have changed")
    return rows


def _is_doctoral(row: dict) -> bool:
    if _DOCTORAL.search(" ".join([row.get("area", ""), row.get("position", "")])):
        return True
    title = row.get("title", "")
    return looks_like_phd(title) and not re.search(r"\b(postdoc|post-doc|postdoktor|postdoctoral)", fold(title))


def _key(row: dict) -> str:
    ref = row.get("ref", "").strip()
    if ref:
        return ref
    m = re.search(r"/(\d+)/?$", row.get("url", ""))
    if not m:
        raise RuntimeError(f"LiU job row without reference number or advert number: {row}")
    return f"ad-{m.group(1)}"


def list_posts() -> list[Stub]:
    by_ref: dict[str, Stub] = {}
    for i, (lang, url) in enumerate(LISTS):
        if i:
            time.sleep(1)
        for row in _table(http_get(url), url, lang):
            if not _is_doctoral(row):
                continue
            ref = _key(row)
            deadline = parse_date(row.get("deadline", ""))
            city = row.get("city", "")
            if ref in by_ref:  # English version already listed; keep its title and URL
                stub = by_ref[ref]
                stub.extra.setdefault(f"title_{lang}", row.get("title"))
                stub.extra.setdefault(f"url_{lang}", row.get("url"))
                if lang == "sv" and city:
                    stub.location = city  # Swedish spelling, e.g. Linköping instead of Linkoping
                stub.deadline = stub.deadline or deadline
                continue
            dept = row.get("department", "")
            by_ref[ref] = Stub(
                source=NAME, source_id=ref, url=row["url"], title=row.get("title", ""),
                employer=f"{EMPLOYER}, {dept}" if dept else EMPLOYER, location=city, deadline=deadline,
                extra={"reference": row.get("ref") or None, "language": lang, f"title_{lang}": row.get("title"),
                       f"url_{lang}": row.get("url"), "employment": row.get("employment") or None},
            )
    return list(by_ref.values())


# "Your application must reach Linköping University no later than December 18, 2026." /
# "Din ansökan ska vara Linköpings universitet tillhanda senast den 11 december 2026."
_DEADLINE_TEXT = re.compile(
    r"(?:application must reach[^.\n]{0,40}?(?:no|not) later than|tillhanda senast(?: den)?)\s+([^\n.]{4,40})", re.I)


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    m = re.search(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if not m:
        raise RuntimeError(f"no <main> content in {stub.url}; the page layout may have changed")
    text = html_to_text(m.group(1))
    cut = re.search(r"\n\s*(Share on|Dela på)\b", text)
    if cut:
        text = text[:cut.start()]
    if len(text) < 300:
        raise RuntimeError(f"advert text for {stub.url} is unexpectedly short")
    stub.text = text[:30000]
    found = _DEADLINE_TEXT.search(stub.text)
    iso = parse_date(found.group(1)) if found else None
    if iso and iso != stub.deadline:
        stub.extra["deadline_in_text"] = iso  # the table's date is kept; a mismatch is only recorded
    stub.deadline = stub.deadline or iso
    return stub
