"""Sweden: universities whose vacancies are in the recruitment system Varbi (<code>.varbi.com).

https://uu.varbi.com/en/ is the public list of every open post of Uppsala University, in one table
(``#table-position``) without paging: title, town, department and last application date. The same page exists for
other universities, so one reader serves them all. To add one, open https://<code>.varbi.com/en/ in a browser and
write it into SITES.

The list holds all kinds of posts and has no category, so the title decides what is a PhD post. Many adverts are in
Swedish ("Doktorand i ..."), and the shared words cover both languages.

Karolinska Institutet (code "ki") is left out on purpose: on 29 December 2026 its list held 83 jobs and no PhD post,
because it announces them on a page of its own.
"""
from __future__ import annotations

import html
import re
import time

from ..common import Stub, html_to_text, http_get, looks_like_phd, parse_date

NAME = "varbi_se"
SITES = {
    "uu": "Uppsala University",
    "kth": "KTH Royal Institute of Technology",
    "su": "Stockholm University",
}
DESCRIPTION = "Sweden: vacancies in the system Varbi (" + ", ".join(SITES.values()) + ")"
INSTITUTIONS = list(SITES.values())
EXPECT_NONEMPTY = False  # weeks without PhD posts can happen at a small university; an empty table of all jobs raises
WAIT = 1.0  # seconds between two requests

_CELL = {key: re.compile(rf'<td[^>]*\bpos-{key}\b[^>]*>(.*?)</td>', re.S) for key in ("title", "town", "subcompany", "ends")}
_LINK = re.compile(r'href="(https://[a-z0-9-]+\.varbi\.com/[^"]*?jobID:(\d+)/?)"')


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _department(text: str) -> str:
    """The department without the name of the university in front and the number of the organisation at the end, such as
    "Department of Physics" for "Uppsala universitet, Department of Physics, 202100-2932"."""
    text = re.sub(r",?\s*\d{6}-\d{4}\s*$", "", text)
    return re.sub(r"^(Uppsala (universitet|University)|KTH( Royal Institute of Technology)?|Kungliga Tekniska högskolan|Stockholms? (universitet|University))\s*(,\s*|$)", "", text, flags=re.I)


def _rows(page: str, url: str) -> list[dict]:
    table = re.search(r'<table[^>]*\bid="table-position"[^>]*>(.*?)</table>', page, re.S)
    if not table:
        raise RuntimeError(f"no table of jobs (#table-position) in {url}; the page may have changed")
    rows = []
    for markup in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(1), re.S):
        if "<td" not in markup:
            continue  # the heading
        found = {key: pattern.search(markup) for key, pattern in _CELL.items()}
        link = _LINK.search(markup)
        if not link or not found["title"] or not found["ends"]:
            raise RuntimeError(f"a job in {url} has no link, title or last date; the page may have changed: {_text(markup)[:100]}")
        rows.append({"url": link.group(1), "id": link.group(2), **{key: _text(cell.group(1)) if cell else "" for key, cell in found.items()}})
    if not rows:
        raise RuntimeError(f"the table of jobs in {url} is empty; the page may have changed")
    return rows


def list_posts() -> list[Stub]:
    stubs = []
    for n, (code, employer) in enumerate(SITES.items()):
        if n:
            time.sleep(WAIT)
        url = f"https://{code}.varbi.com/en/"
        for row in _rows(http_get(url), url):
            if not looks_like_phd(row["title"]):
                continue
            department = _department(row["subcompany"])
            stubs.append(Stub(source=NAME, source_id=f"{code}-{row['id']}", url=row["url"], title=row["title"],
                              employer=", ".join(filter(None, [employer, department])), location=row["town"],
                              deadline=parse_date(row["ends"]), extra={"department": department or None}))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    body = re.search(r'<div class="job-desc\b[^>]*>(.*?)<table[^>]*\bquick-info\b[^>]*>(.*?)</table>', page, re.S)
    if not body:
        raise RuntimeError(f"no text of the advert in {stub.url}; the page may have changed")
    text = html_to_text(body.group(1)) + "\n" + html_to_text(body.group(2))
    if len(text) < 300:
        raise RuntimeError(f"the text of the advert in {stub.url} is very short; the page may have changed")
    stub.text = text[:30000]
    ends = re.search(r'<tr class="quick-info-ends">.*?<td>(.*?)</td>', body.group(2), re.S)
    stub.deadline = stub.deadline or (parse_date(_text(ends.group(1)).replace(".", " ")) if ends else None)
    return stub
