"""Vrije Universiteit Brussel (VUB): open PhD / doctoral posts on jobs.vub.be.

jobs.vub.be is a server-rendered SAP SuccessFactors career site. Category pages list every
open posting as table rows (title, faculty, location), 25 or more per page, paginated as
/go/<category>/<id>/<startrow>/. This adapter reads four category pages:

  https://jobs.vub.be/go/NL_ALL-JOBS/3776001/   all Dutch-locale postings (VUB posts every job in Dutch)
  https://jobs.vub.be/go/EN_ALL-JOBS/3775601/   all English-locale postings
  https://jobs.vub.be/go/NL_PHD/3776201/        Dutch PhD category
  https://jobs.vub.be/go/EN_PHD/3775801/        English PhD category

The PhD category is narrow (2 of 5 doctoral posts on 2026-11-30); most doctoral posts sit in
other categories with titles such as "Doctoral Fellowship", "PhD Researcher" or
"Doctoraatsbursaal". A posting is kept when it is in a PhD category or its title reads as a
doctoral post (English, or Dutch "doctoraat", "bursaal", "doctorand", "(mandaat)assistent").

Each vacancy is posted once per language with different ids. On every pair seen on 2026-11-30
the English and Dutch ids differed by exactly 100. The listing has no other link between them,
so the adapter emits one stub per Dutch posting (stable id), notes an English posting 100 ids
away as the probable English version only when that pairing is unambiguous, and emits English
postings that have no unambiguous Dutch twin separately (a possible duplicate, never a miss,
except in the rare case described under fetch_detail). ``fetch_detail`` reads the Dutch advert,
follows its own "English (United Kingdom)" language link (the verified twin), and reports the
English title, URL and text with the Dutch text appended.

Listing: 4 requests per run (more only if a category exceeds one page).
"""
from __future__ import annotations

import html
import re
import time
from datetime import datetime

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "vub_be"
DESCRIPTION = "VUB jobs.vub.be (SuccessFactors): Dutch + English postings, PhD category + doctoral titles, EN/NL twins merged"
INSTITUTIONS = ["Vrije Universiteit Brussel"]
EXPECT_NONEMPTY = False  # 5 doctoral posts on 2026-11-30; a quiet week with none is plausible

BASE = "https://jobs.vub.be"
PAGES = {
    "nl_all": "/go/NL_ALL-JOBS/3776001/",
    "en_all": "/go/EN_ALL-JOBS/3775601/",
    "nl_phd": "/go/NL_PHD/3776201/",
    "en_phd": "/go/EN_PHD/3775801/",
}
MAX_PAGES = 10
BRUSSELS = {"elsene", "ixelles", "etterbeek", "jette", "anderlecht", "brussel", "bruxelles", "brussels", "schaerbeek",
            "schaarbeek", "evere", "ukkel", "uccle", "sint-jans-molenbeek", "molenbeek"}

_ROW = re.compile(r'<tr class="data-row".*?</tr>', re.S)
_LINK = re.compile(r'<a href="(/job/[^"]*/(\d+)/)" class="jobTitle-link">(.*?)</a>', re.S)
_FACILITY = re.compile(r'<span class="jobFacility">(.*?)</span>', re.S)
_LOCATION = re.compile(r'<td class="colLocation[^"]*"[^>]*>\s*<span class="jobLocation">(.*?)</span>', re.S)
_LABEL = re.compile(r'class="paginationLabel"[^>]*>(.*?)</span>', re.S)
_DUTCH_PHD = re.compile(r"\b(doctoraat\w*|doctoraats\w*|\w*bursaal|doctorand\w*|(mandaat)?assistent)\b")


def _clean(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment or "")).split())


def _read_category(path: str) -> dict[int, dict]:
    rows: dict[int, dict] = {}
    start = 0
    for page in range(MAX_PAGES):
        if page:
            time.sleep(1)
        markup = http_get(BASE + path + (f"{start}/" if start else ""))
        if 'id="noresults"' in markup:
            # An empty category shows "There are currently no open jobs in this category" and
            # then rows of unrelated jobs, which must not be read as category members.
            return rows
        label = _LABEL.search(markup)
        nums = [int(n) for n in re.findall(r"\d+", _clean(label.group(1)))] if label else []
        found = _ROW.findall(markup)
        if not label and not found:
            raise RuntimeError(f"VUB {path}: neither result rows nor the result counter found; layout changed?")
        for row in found:
            link = _LINK.search(row)
            if not link:
                raise RuntimeError(f"VUB {path}: result row without a job link; layout changed?")
            fac = _FACILITY.search(row)
            loc = _LOCATION.search(row)
            rows[int(link.group(2))] = {"href": html.unescape(link.group(1)), "title": _clean(link.group(3)),
                                        "facility": _clean(fac.group(1)) if fac else "",
                                        "location": _clean(loc.group(1)) if loc else ""}
        total = nums[-1] if len(nums) >= 3 else len(rows)
        if not found or len(rows) >= total:
            break
        start += len(found)
    return rows


def _phd_title(title: str) -> bool:
    t = fold(title)
    if re.search(r"doctor-?assistent|management", t):
        return looks_like_phd(title)
    return looks_like_phd(title) or bool(_DUTCH_PHD.search(t))


def _location(shown: str) -> str:
    city = shown.split(",")[0].strip()
    return f"{shown} (Brussels)" if fold(city) in BRUSSELS and "brussel" not in fold(city) else shown


def _unique_neighbour(job_id: int, other: dict[int, dict]) -> int | None:
    hits = [j for j in (job_id - 100, job_id + 100) if j in other]
    return hits[0] if len(hits) == 1 else None


def _make(job_id: int, row: dict, locale: str, phd_category: bool, twin: tuple[int, dict] | None) -> Stub:
    extra = {"locale": locale, "facility": row["facility"], "phd_category": phd_category}
    if twin:
        extra["probable_english_version"] = {"id": twin[0], "title": twin[1]["title"], "url": BASE + twin[1]["href"],
                                             "basis": "English posting id is 100 away and unambiguous; verified in fetch_detail"}
    return Stub(
        source=NAME,
        source_id=str(job_id),
        url=BASE + row["href"],
        title=row["title"],
        employer="Vrije Universiteit Brussel (VUB)" + (f", {row['facility']}" if row["facility"] else ""),
        location=_location(row["location"]),
        extra=extra,
    )


def list_posts() -> list[Stub]:
    pages = {}
    for i, (key, path) in enumerate(PAGES.items()):
        if i:
            time.sleep(1)
        pages[key] = _read_category(path)
    nl, en = pages["nl_all"], pages["en_all"]
    if not nl and not en:
        raise RuntimeError("VUB: no postings in either language; layout or category ids changed?")
    nl_phd, en_phd = set(pages["nl_phd"]), set(pages["en_phd"])
    # Category pages can carry postings the all-jobs pages do not show; keep them too.
    for key, target in (("nl_phd", nl), ("en_phd", en)):
        for job_id, row in pages[key].items():
            target.setdefault(job_id, row)

    pairs: dict[int, int] = {}  # nl id -> en id, only when each is the other's single neighbour
    for n in nl:
        e = _unique_neighbour(n, en)
        if e is not None and _unique_neighbour(e, nl) == n:
            pairs[n] = e

    stubs: list[Stub] = []
    for n, row in nl.items():
        e = pairs.get(n)
        phd_cat = n in nl_phd or (e is not None and e in en_phd)
        phd = phd_cat or _phd_title(row["title"]) or (e is not None and _phd_title(en[e]["title"]))
        if phd:
            stubs.append(_make(n, row, "nl_NL", phd_cat, (e, en[e]) if e is not None else None))
    paired_en = set(pairs.values())
    for e, row in en.items():
        if e in paired_en:
            continue
        if e in en_phd or _phd_title(row["title"]):
            stubs.append(_make(e, row, "en_GB", e in en_phd, None))
    return stubs


def _parse_advert(markup: str) -> dict:
    title = re.search(r'itemprop="title"[^>]*>(.*?)</span>', markup, re.S)
    start = markup.find('class="jobdescription"')
    if not title or start < 0:
        raise RuntimeError("VUB advert: title or description not found; layout changed?")
    start = markup.rfind("<", 0, start)
    end = markup.find('class="job-location"', start)
    end = markup.rfind("<", start, end) if end > 0 else -1
    text = html_to_text(markup[start:end if end > 0 else None])
    category = re.search(r'data-careersite-propertyid="customfield1"[^>]*>(.*?)</span>', markup, re.S)
    valid = re.search(r'itemprop="validThrough" content="([^"]+)"', markup)
    posted = re.search(r'itemprop="datePosted" content="([^"]+)"', markup)
    langs = {m.group(2): (int(m.group(1).rstrip("/").rsplit("/", 1)[1]), m.group(1))
             for m in re.finditer(r'<a role="menuitem" href="(https://jobs\.vub\.be/job/[^"]+/\d+/)" lang="([a-z]{2}-[A-Z]{2})"', markup)}
    return {"title": _clean(title.group(1)), "text": text, "category": _clean(category.group(1)) if category else "",
            "valid_through": _rmk_date(valid.group(1)) if valid else None,
            "posted": _rmk_date(posted.group(1)) if posted else None, "languages": langs}


def _rmk_date(value: str) -> str | None:
    """'Wed Dec 02 23:00:00 UTC 2026' -> '2026-12-02' (the UTC date; 23:00 UTC is local midnight)."""
    try:
        return datetime.strptime(value.strip(), "%a %b %d %H:%M:%S UTC %Y").date().isoformat()
    except ValueError:
        return parse_date(value)


_DEADLINE = re.compile(r"(?:at the latest on|no later than|before|deadline[^\n]{0,20}?:|ten laatste op|uiterlijk op|uiterlijk|"
                       r"vóór|voor)\s*([0-3]?\d[-/.][01]?\d[-/.]20\d\d|[0-3]?\d\s+\w+\s+20\d\d)", re.I)


def _text_deadline(text: str) -> str | None:
    for m in _DEADLINE.finditer(text):
        found = parse_date(re.sub(r"(\d)-(\d)", r"\1/\2", m.group(1)))
        if found:
            return found
    return None


def fetch_detail(stub: Stub) -> Stub:
    """Read the advert; for a Dutch posting also read its English version via the page's own
    language link. If the listing's probable English twin turns out to be a different posting,
    that is recorded in extra['twin_mismatch'] (the other posting was then not emitted today:
    the one way this adapter can miss a post)."""
    first = _parse_advert(http_get(stub.url))
    english = None
    if stub.extra.get("locale") == "nl_NL" and "en-GB" in first["languages"]:
        en_id, en_url = first["languages"]["en-GB"]
        time.sleep(1)
        english = _parse_advert(http_get(en_url))
        guessed = (stub.extra.get("probable_english_version") or {}).get("id")
        if guessed is not None and guessed != en_id:
            stub.extra["twin_mismatch"] = {"guessed_english_id": guessed, "actual_english_id": en_id}
        stub.extra.update(nl_title=stub.title, nl_url=stub.url, en_id=en_id)
        stub.title, stub.url = english["title"] or stub.title, en_url

    category = (english or first)["category"] or first["category"]
    parts = [f"VUB job category: {category}" if category else ""]
    if english:
        parts += [english["text"], "--- Nederlandstalige versie ---", first["text"]]
    else:
        parts.append(first["text"])
    stub.text = "\n".join(p for p in parts if p)
    if len(stub.text) < 200:
        raise RuntimeError(f"VUB advert {stub.source_id}: advert text missing or too short")
    stub.deadline = first["valid_through"] or (_text_deadline(english["text"]) if english else None) or _text_deadline(first["text"])
    stub.extra.update(category=category, posted=first["posted"], posting_valid_through=first["valid_through"])
    return stub
