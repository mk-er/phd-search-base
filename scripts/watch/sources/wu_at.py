"""Austria: WU Vienna University of Economics and Business job portal (jobs.wu.ac.at, rexx systems).

The old www.wu.ac.at vacancies URL returns 404; https://www.wu.ac.at/karriere/ redirects to
https://jobs.wu.ac.at/, whose list page ``/stellenangebote.html`` is server-rendered and shows
up to 100 posts at once (17 posts on 30 November 2026). Each card gives the title, a
"details" line with the career levels ("Prae doc-Level, Wissenschaftliches Personal") and a
teaser "<ID> - <institute or department>". PhD-level posts are the cards with "Prae doc-Level"
(titles such as "Research and Teaching Associate", "project staff member pre doc",
"wiss. Projektmitarbeiter*in prae doc") plus any title that reads as a PhD post.

The advert page states "published till: YYYY-MM-DD" ("Publizierung bis: DD.MM.YYYY" on German
adverts) and usually "submit your application by <date> (ID nnnn)" ("bewerben Sie sich bitte
bis spätestens <date>"); the application date is preferred, the publication end is the fallback.
"""
from __future__ import annotations

import html
import re
from datetime import date

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "wu_at"
DESCRIPTION = "WU Vienna job portal (rexx), prae-doc and PhD posts"
INSTITUTIONS = ["WU Vienna University of Economics and Business"]
EXPECT_NONEMPTY = False   # WU often has only a handful of prae-doc posts open; zero is possible

BASE = "https://jobs.wu.ac.at"
LIST_URL = BASE + "/stellenangebote.html"

_CARD = re.compile(r'<article class="joboffer_container"(.*?)</article>', re.S)
_LINK = re.compile(r'<a[^>]+href="(https://jobs\.wu\.ac\.at/[^"]*-j(\d+)\.html)"[^>]*>(.*?)</a>', re.S)
_PREDOC = re.compile(r"\b(prae|pre|prä)[ -]?doc", re.I)


def _clean(fragment: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


def list_posts() -> list[Stub]:
    page = http_get(LIST_URL)
    container = re.search(r'id="joboffer_table_container"[^>]*data-all-count="(\d+)"', page)
    cards = _CARD.findall(page)
    if not container:
        raise RuntimeError("WU job list container not found; layout may have changed")
    all_count = int(container.group(1))
    if all_count and not cards:
        raise RuntimeError(f"WU reports {all_count} posts but no job cards were parsed; layout may have changed")
    if all_count > len(cards):
        raise RuntimeError(f"WU reports {all_count} posts but the page shows {len(cards)}; paging is now needed")
    if cards and not any('class="job_details_second"' in card for card in cards):
        raise RuntimeError("WU job cards have no career levels; layout may have changed")
    stubs = []
    for card in cards:
        link = _LINK.search(card)
        if not link:
            raise RuntimeError("WU job card without an advert link; layout may have changed")
        title = _clean(link.group(3))
        details = re.search(r'class="job_details_second">(.*?)</span>', card, re.S)
        details = _clean(details.group(1)) if details else ""
        teaser = re.search(r'class="job_teaser">(.*?)</div>', card, re.S)
        teaser = _clean(teaser.group(1)) if teaser else ""
        if not (_PREDOC.search(fold(details)) or _PREDOC.search(fold(title)) or looks_like_phd(title)):
            continue
        # teaser looks like "2966 - Department of ..." or "ID 2960 - Institut für ..."
        unit = re.sub(r"^(?:Job\s+)?(?:ID\s*)?\d+\s*(?:-\s*)?", "", teaser).strip()
        stubs.append(Stub(
            source=NAME, source_id=link.group(2), url=link.group(1), title=title,
            employer=f"WU Vienna, {unit}" if unit else "WU Vienna",
            location="Vienna (WU Campus, Welthandelsplatz 1, 1020 Vienna)",
            extra={"levels": details, "teaser": teaser},
        ))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('id="jobTplContainer"')
    if start < 0:
        raise RuntimeError(f"WU advert {stub.source_id} has no job template block; layout may have changed")
    start = page.rfind("<", 0, start)
    ends = [i for i in (page.find("<style", start), page.find('id="menu_', start), page.find("<footer", start)) if i > 0]
    stub.text = html_to_text(page[start: min(ends) if ends else None])[:30000]
    due = None
    m = re.search(r"(?:application|bewerb\w*)[^.\n]{0,80}?\b(?:by|until|bis(?:\s+spätestens|\s+zum)?|spätestens)\s+([^\n(]{6,40})",
                  stub.text, re.I)
    if m:
        due = parse_date(m.group(1))
    end = re.search(r"(?:published till|publizierung bis|veröffentlicht bis|online bis)\s*:?\s*(\S+)", stub.text, re.I)
    end = parse_date(end.group(1)) if end else None
    if due and end and (date.fromisoformat(end) - date.fromisoformat(due)).days > 60:
        stub.extra["deadline_suspect"] = f"stated deadline {due} is long before the end of the publication {end}"
        due = None
    if not due:
        m = re.search(r"(?:published till|publizierung bis|veröffentlicht bis|online bis)\s*:?\s*(\S+)", stub.text, re.I)
        if m:
            due = parse_date(m.group(1))
            stub.extra["deadline_basis"] = "advert end date"
    stub.deadline = due or stub.deadline
    return stub
