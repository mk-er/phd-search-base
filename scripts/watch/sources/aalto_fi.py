"""Finland: Aalto University's open positions page (aalto.fi).

https://www.aalto.fi/en/open-positions is a server-rendered Drupal list, 12 positions per page with
``?page=N`` paging (3 pages, 30 positions on 30 November 2026). Each item has the title, the school
or unit, the posting date and the closing date. It mirrors Aalto's Workday job site
(aalto.wd3.myworkdayjobs.com, also 30 positions that day), so the list is complete. All job types
are mixed, so PhD posts are picked by title ("Doctoral Researcher", "PhD", ...). The advert page
adds the job category (e.g. "Doctoral Researchers") and the Workday requisition number.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse

from ..common import Stub, html_to_text, http_get, looks_like_phd, parse_date

NAME = "aalto_fi"
DESCRIPTION = "Aalto University open positions (aalto.fi), doctoral researcher posts"
INSTITUTIONS = ["Aalto University"]
# A day without an open doctoral post is possible, so emptiness is not treated as breakage by the
# engine; an empty position list (all job types) raises instead.
EXPECT_NONEMPTY = False

BASE = "https://www.aalto.fi"
LIST_URL = f"{BASE}/en/open-positions"
MAX_PAGES = 10
PAGE_SIZE = 12
# Aalto's positions are at the Otaniemi campus in Espoo (Workday location "Otaniemi, Espoo, Finland").
DEFAULT_LOCATION = "Otaniemi, Espoo"

_ITEM = re.compile(r'<div class="aalto-listing__item aalto-listing__item--vacancy\b')


def _parse_items(page: str) -> list[dict]:
    starts = [m.start() for m in _ITEM.finditer(page)]
    items = []
    for i, start in enumerate(starts):
        chunk = page[start: starts[i + 1] if i + 1 < len(starts) else start + 6000]
        link = re.search(r'<a class="aalto-listing__link" href="([^"]+)"[^>]*>(.*?)</a>', chunk, re.S)
        if not link:
            raise RuntimeError("a position in Aalto's list has no link; the page layout may have changed")
        unit = re.search(r'<span class="aalto-listing__meta-item">\s*(.*?)\s*</span>', chunk, re.S)
        closes = re.search(r"Closes on:\s*<time[^>]*>([^<]*)</time>", chunk)
        posted = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', chunk)
        items.append({
            "path": html.unescape(link.group(1)),
            "title": re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", link.group(2)))).strip(),
            "unit": re.sub(r"\s+", " ", html.unescape(unit.group(1))).strip() if unit else "",
            "closes": closes.group(1).strip() if closes else "",
            "posted": posted.group(1) if posted else None,
        })
    return items


def _last_page(page: str) -> int | None:
    m = re.search(r'href="\?(?:[^"]*&amp;)?page=(\d+)[^"]*"[^>]*title="Go to last page"', page)
    if m:
        return int(m.group(1))
    pages = [int(n) for n in re.findall(r'href="\?(?:[^"]*&amp;)?page=(\d+)', page)]
    return max(pages) if pages else None


def list_posts() -> list[Stub]:
    stubs: dict[str, Stub] = {}
    page_no, last = 0, 0
    while page_no <= min(last, MAX_PAGES - 1):
        url = LIST_URL if page_no == 0 else f"{LIST_URL}?page={page_no}"
        page = http_get(url)
        items = _parse_items(page)
        if page_no == 0:
            if not items:
                raise RuntimeError(f"no positions found on {url}; the page layout may have changed")
            last = _last_page(page) or 0
            if not last and len(items) >= PAGE_SIZE:
                raise RuntimeError(f"{url} is full but names no other page; the page layout may have changed")
        elif not items:
            raise RuntimeError(f"no positions found on {url}, although the first page names it; the page layout may have changed")
        for it in items:
            if not looks_like_phd(it["title"]):
                continue
            slug = it["path"].rstrip("/").rsplit("/", 1)[-1]
            unit = it["unit"]
            stubs.setdefault(slug, Stub(
                source=NAME, source_id=slug, url=urllib.parse.urljoin(BASE, it["path"]), title=it["title"],
                employer=f"Aalto University, {unit}" if unit else "Aalto University",
                location=DEFAULT_LOCATION, deadline=parse_date(it["closes"]),
                extra={"unit": unit or None, "published": it["posted"]},
            ))
        page_no += 1
        if page_no <= last:
            time.sleep(1)
    return list(stubs.values())


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    m = re.search(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if not m:
        raise RuntimeError(f"no <main> content in {stub.url}; the page layout may have changed")
    text = html_to_text(m.group(1))
    start = text.find(stub.title[:40])
    if start > 0:
        text = text[start:]
    cut = re.search(r"\n\s*Updated:\s*\d", text)
    if cut:
        text = text[:cut.start()]
    if len(text) < 300:
        raise RuntimeError(f"advert text for {stub.url} is unexpectedly short")
    stub.text = text[:30000]
    closes = re.search(r"Application closes on\s*\n?\s*(\d{1,2}\.\d{1,2}\.20\d\d)", stub.text)
    if closes:
        stub.deadline = parse_date(closes.group(1)) or stub.deadline
    category = re.search(r"Job category\s*\n\s*([^\n]+)", stub.text)
    unit = re.search(r"\nUnit\s*\n\s*([^\n]+)", stub.text)
    req = re.search(r"myworkdayjobs\.com/[^\"']*?_(R\d+)", page)
    if unit and not stub.extra.get("unit"):
        stub.extra["unit"] = unit.group(1).strip()
        stub.employer = f"Aalto University, {stub.extra['unit']}"
    stub.extra.update({"job_category": category.group(1).strip() if category else None,
                       "workday_requisition": req.group(1) if req else None})
    dept = re.search(r"\b(Department of [A-Z][A-Za-z&\- ]{3,80}?)(?=\s*[.,;()]| at | in |\n)", stub.text)
    if dept:
        stub.extra["department_mentioned"] = dept.group(1).strip()
    return stub
