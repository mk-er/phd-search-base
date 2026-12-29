"""Norway: NAV's national job database (arbeidsplassen.nav.no), which mirrors Jobbnorge.

NTNU, NHH, UiO, UiB and the other Norwegian universities publish PhD posts on Jobbnorge,
and NAV carries them. A search for "PhD" and for "stipendiat" covers Norwegian PhD posts
(127 on 30 November 2026). Result cards are server-rendered HTML with title, employer,
place and deadline; the advert text needs one request per new post.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse
from datetime import date, timedelta

from ..common import Stub, html_to_text, http_get, looks_like_phd, parse_date

NAME = "nav_no"
DESCRIPTION = "NAV job database (mirrors Jobbnorge), all Norwegian PhD posts"
INSTITUTIONS = ["NTNU", "NHH", "University of Oslo", "University of Bergen", "all Norwegian employers"]
EXPECT_NONEMPTY = True

BASE = "https://arbeidsplassen.nav.no"
QUERIES = ("PhD", "stipendiat")
PAGE = 25
MAX_PAGES = 12

_CARD = re.compile(r'<a[^>]+href="/stillinger/stilling/([0-9a-f-]{36})"[^>]*>(.*?)</a>', re.S)


def _deadline(text: str, today: date) -> str | None:
    t = text.lower()
    if "i overmorgen" in t:
        return (today + timedelta(days=2)).isoformat()
    if "i morgen" in t:
        return (today + timedelta(days=1)).isoformat()
    if "i dag" in t:
        return today.isoformat()
    if "snarest" in t or "løpende" in t:
        return None
    return parse_date(text, today=today)


def _cards(page: str, today: date) -> list[Stub]:
    found = list(_CARD.finditer(page))
    stubs = []
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else m.end() + 8000
        chunk = html.unescape(re.sub(r"(\s*\|\s*)+", " | ", re.sub(r"<[^>]+>", " | ", re.sub(r"<(svg|path)\b.*?</\1>", "", page[m.end():end], flags=re.S))))
        employer = re.search(r"Arbeidsgiver \| (.*?) \|", chunk)
        place = re.search(r"Sted \| (.*?) \|", chunk)
        due = re.search(r"(Søk senest[^|]*|Snarest|Løpende)", chunk, re.I)
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        # NAV shows the job title on a line below the heading, and the heading may be an advertising text.
        below = re.match(r"\s*</h2>\s*</div>\s*<p[^>]*>(.*?)</p>", page[m.end():end], re.S)
        job_title = html.unescape(re.sub(r"<[^>]+>", "", below.group(1))).strip() if below else ""
        stubs.append(Stub(
            source=NAME, source_id=m.group(1), extra={"job_title": job_title} if job_title else {}, url=f"{BASE}/stillinger/stilling/{m.group(1)}", title=title,
            employer=employer.group(1).strip() if employer else "", location=place.group(1).strip() if place else "",
            deadline=_deadline(due.group(1), today) if due else None,
        ))
    return stubs


def list_posts() -> list[Stub]:
    today = date.today()
    by_id: dict[str, Stub] = {}
    for query in QUERIES:
        total_links, announced = 0, None
        for page_no in range(MAX_PAGES):
            url = f"{BASE}/stillinger?" + urllib.parse.urlencode({"q": query, "from": page_no * PAGE})
            page = http_get(url)
            cards = _cards(page, today)
            hits = re.search(r"<span>([\d\s.]+)treff</span>", page)
            if page_no == 0:
                if not hits:
                    raise RuntimeError(f"NAV search page for {query!r} does not say how many posts there are; layout may have changed")
                announced = int(re.sub(r"\D", "", hits.group(1)) or 0)
            for stub in cards:
                by_id.setdefault(stub.source_id, stub)
            total_links += len(cards)
            if len(cards) < PAGE:
                break
            time.sleep(1)
        if total_links < announced - 2:  # one or two posts can be taken down while the pages are read
            raise RuntimeError(f"NAV announces {announced} posts for {query!r}, but {total_links} were read; layout may have changed, or MAX_PAGES is too small")
        time.sleep(1)
    reads_as_phd = lambda text: looks_like_phd(text) or "stipendiat" in text.lower()
    return [s for s in by_id.values() if reads_as_phd(s.title) or reads_as_phd(s.extra.get("job_title", ""))]


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    text = html_to_text(page)
    start = text.find("Om jobben")
    if start < 0:
        raise RuntimeError(f"NAV advert {stub.source_id} has no advert text; layout may have changed")
    stop = text.find("Annonsedata")
    stub.text = text[start if start >= 0 else 0: stop if stop > start else None][:30000]
    m = re.search(r"(?:application deadline|søknadsfrist)\s*:?\s*([^\n]{4,40})", stub.text, re.I)
    if m:
        stub.deadline = parse_date(m.group(1)) or stub.deadline
    return stub
