"""Switzerland: EPFL job portal (careers.epfl.ch, SAP SuccessFactors career site).

The portal front page is filled by JavaScript, but the search page
``/search/?q=&sortColumn=referencedate&sortDirection=desc&startrow=N`` is server-rendered HTML
(86 posts in 4 pages of 25 on 30 November 2026). Each row gives the title, the city
("Lausanne", "Neuchâtel", "Genève", "Sion", "Fribourg"), the job category ("PhD Student",
"Post-doc / Collab. scientifique", ...) and contract type. The adapter reads all pages and keeps
rows in the "PhD Student" / "Doctorant" category or with a PhD-reading title (14 on 30
November 2026).

Most EPFL PhD students are still admitted through the doctoral schools' fixed calls; the posts
here are lab-specific PhD positions, which often also require a doctoral-school application by
its deadline. The advert text is free-form, so the deadline is taken from phrases such as
"Application deadline(s): January 15, 2027" and may be missing.
"""
from __future__ import annotations

import html
import re
import time

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "epfl_ch"
DESCRIPTION = "EPFL job portal (SuccessFactors), PhD Student category and PhD-titled posts"
INSTITUTIONS = ["EPFL"]
EXPECT_NONEMPTY = True   # 14 PhD posts on 30 November 2026; an empty result most likely means breakage

BASE = "https://careers.epfl.ch"
SEARCH = BASE + "/search/?q=&locale=en_US&sortColumn=referencedate&sortDirection=desc"
PAGE = 25
MAX_PAGES = 12

_ROW = re.compile(r'<tr class="data-row">(.*?)</tr>', re.S)
_TITLE = re.compile(r'<a href="(/job/[^"]+/(\d+)/)" class="jobTitle-link">([^<]+)</a>')
_TOTAL = re.compile(r"Results\s+\d+\s+to\s+\d+\s+of\s+(\d+)", re.I)
_PHD_CATEGORY = re.compile(r"phd|doctor|doctoral", re.I)
_STAFF = re.compile(r"administratif|technique|apprenti|informati", re.I)
_NOT_PHD = re.compile(r"\b(post-?doc|postdoctoral|professor|lecturer)\b")
_UNIT = re.compile(r"\b((?:Laboratory|Lab|Chair|Group|Institute|Center|Centre)\s+(?:of|for|on)\s+[A-Z][^.;()\n]{3,80}?)"
                   r"(?=\s+(?:at|in|within|is|are|invites|has|seeks|offers|welcomes|led|headed)\b|\s*[.;(\n]|,\s+(?:EPFL|the|which|located)\b)")


def _cell(row: str, cls: str) -> str:
    m = re.search(rf'<td class="col{cls}[^"]*"[^>]*>.*?<span class="job{cls}">(.*?)</span>', row, re.S)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def list_posts() -> list[Stub]:
    rows: list[dict] = []
    total = None
    for page_no in range(MAX_PAGES):
        url = SEARCH + (f"&startrow={page_no * PAGE}" if page_no else "")
        page = http_get(url)
        found = []
        for raw in _ROW.findall(page):
            t = _TITLE.search(raw)
            if not t:
                raise RuntimeError("EPFL result row without a job link; layout may have changed")
            found.append({"path": t.group(1), "id": t.group(2), "title": html.unescape(t.group(3)).strip(),
                          "city": _cell(raw, "Shifttype"), "category": _cell(raw, "Department"),
                          "contract": _cell(raw, "Facility")})
        if page_no == 0:
            m = _TOTAL.search(page)
            if not found or not m:
                raise RuntimeError("EPFL search page has no result rows or count; layout may have changed")
            total = int(m.group(1))
        rows.extend(found)
        if len(found) < PAGE or len(rows) >= (total or 0):
            break
        time.sleep(1)
    if len(rows) < (total or 0):
        raise RuntimeError(f"EPFL search announces {total} posts, but {len(rows)} were read")
    stubs = []
    for r in rows:
        title_phd = looks_like_phd(r["title"]) and not _NOT_PHD.search(fold(r["title"]))
        if not (_PHD_CATEGORY.search(r["category"]) or (title_phd and not _STAFF.search(r["category"]))):
            continue
        stubs.append(Stub(
            source=NAME, source_id=r["id"], url=BASE + r["path"], title=r["title"], employer="EPFL",
            location=r["city"] or "Lausanne",
            extra={"category": r["category"], "contract": r["contract"]},
        ))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('itemprop="description"')
    if start < 0:
        raise RuntimeError(f"EPFL advert {stub.source_id} has no description block; layout may have changed")
    start = page.find(">", start) + 1
    stop = page.find('<div class="applylink', start)
    if stop < 0:
        stop = page.find('<aside id="similar-jobs"', start)
    stub.text = html_to_text(page[start: stop if stop > start else None])[:30000]
    # EPFL writes 09/01/2027 for 1 September in some adverts and for 9 January in others, so such a start says nothing.
    stub.text = re.sub(r"(Contract Start Date\s*:\s*)(?:0?[1-9]|1[0-2])/(?:0?[1-9]|1[0-2])/20\d\d", r"\1", stub.text)
    m = re.search(r"(?:application deadlines?|deadline for applications?|closing date|apply (?:by|before)|"
                  r"applications? (?:should|must) be (?:submitted|received) (?:by|before|no later than)|date limite[^:]*)\s*:?\s*([^\n]{4,80})",
                  stub.text, re.I)
    posted = re.search(r'itemprop="datePosted" content="\w{3} (\w{3}) (\d{1,2}) [\d:]+ \w+ (20\d\d)"', page)
    if posted:
        stub.extra["posted"] = parse_date(f"{posted[2]} {posted[1]} {posted[3]}")
    if m:
        due = parse_date(m.group(1))
        stub.extra["deadline_text"] = m.group(0)[:160].strip()
        if due and stub.extra.get("posted") and due < stub.extra["posted"]:
            stub.extra["deadline_suspect"] = f"stated deadline {due} is before the posting date"
        elif due:
            stub.deadline = due
    unit = _UNIT.search(stub.text[:2500])
    if unit:
        stub.employer = f"EPFL, {unit.group(1).strip()}"
    return stub
