"""Europe-wide: EURAXESS job search (euraxess.ec.europa.eu/jobs/search), server-rendered HTML.

The RSS URL (/jobs/search/rss) returns 404, but the search page is plain HTML and takes Drupal
facet filters in the query string:

    f[0]=job_country:791 ...                          one for each country (COUNTRIES below, OR-ed)
    f[n]=job_research_profile:447                     First Stage Researcher (R1)
    f[n]=offer_type:job_offer                         job offers only (not funding / hosting)
    sort[name]=created&sort[direction]=DESC           "Newest offers first"
    page=N                                             0-based, 10 offers per page

The page size is fixed at 10 and those filters matched about 660 open offers on 30 November
2026 (66 pages), far too many to read daily. The adapter therefore reads newest first and stops
once a whole page is older than WINDOW_DAYS (14), which took about 15-25 pages at roughly 12
new R1 offers a day (33 requests on 30 November 2026). Posts first published more than 14 days
ago are therefore not returned, and on very busy days the MAX_PAGES cap (35) can shorten the
window further; the newest posts always come first, so daily detection of new posts is kept.

Each result card gives the offer id, title, poster ("KU Leuven", "X via Varbi",
"AcademicTransfer"), "Posted on" date, "Work Locations: Number of offers: 1, Country,
Organisation, City[, postcode, street]", researcher profiles and the application deadline.

R1 is applied loosely by posters (many post-doc offers are tagged R1), so a card is kept when
its title reads as a PhD post, or when R1 is its only profile and the title does not name a
post-doc, professor, lecturer, engineer, technician, medical-doctor, student-assistant,
administrative or manager post (on 30 November 2026, 45 of 281 kept offers had no PhD wording in
the title, e.g. KU Leuven project titles and Ghent University "Assistant department of ...").
The city in the card is the fourth comma-separated part and can be wrong when the organisation
name contains a comma; fetch_detail replaces it with the advert's "City" field. Many offers mirror national boards (Varbi, Jobbnorge,
AcademicTransfer), so the same post may also arrive from another source.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse
from datetime import date, timedelta

import repo_paths
from data_files import read_records

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date
from ..people import HOME

NAME = "euraxess"
DESCRIPTION = "EURAXESS job search: offers of the first career stage from the last 14 days, in the countries of the watched regions"
INSTITUTIONS = ["all employers posting on EURAXESS in the countries of the watched regions"]
EXPECT_NONEMPTY = True
LOOSE_PHD_FILTER = True  # posters apply R1 loosely, so the engine also checks the advert reads as PhD-level

BASE = "https://euraxess.ec.europa.eu"
# The site's number of each country. Tried in December 2026. To add one, choose the country in the site's own search and
# read job_country in the address.
COUNTRIES = {"Austria": 791, "Belgium": 792, "Denmark": 757, "Finland": 760, "France": 793, "Germany": 794, "Italy": 781, "Netherlands": 798,
             "Norway": 768, "Portugal": 784, "Slovenia": 787, "Spain": 788, "Sweden": 770, "Switzerland": 799}
R1 = 447
WINDOW_DAYS = 14
MAX_PAGES = 35
PAGE = 10
WAIT = 2  # seconds between two pages; with less, the site once answered "too many requests" after ten pages
LAST_RUN_NOTES: list[str] = []

_NOT_PHD = re.compile(r"\b(post-?doc\w*|postdok\w*|postdoctoral|professor\w*|lecturer|tenure|engineer|technician|"
                     r"medical doctor|student assistant|administrative|manager|coordinator|senior scientist|teacher)\b")


def watched_countries() -> dict[str, int]:
    """The countries of the watched regions, so that few pages have to be read. A country without a number is an error,
    because its posts would be missing in silence."""
    watched = {r.get("country") for r in read_records(HOME / repo_paths.REGIONS, []).values() if r.get("status") == "watched"
               and any(NAME in (u.get("readers") or []) for u in r.get("universities") or [])}
    unknown = sorted(str(c) for c in watched - set(COUNTRIES))
    if unknown:
        raise RuntimeError(f"EURAXESS: no number for {', '.join(unknown)}; add it to COUNTRIES in scripts/watch/sources/euraxess.py")
    return {name: COUNTRIES[name] for name in sorted(watched)} or COUNTRIES


def search_url(page: int) -> str:
    facets = [f"job_country:{number}" for number in watched_countries().values()]
    facets += [f"job_research_profile:{R1}", "offer_type:job_offer"]
    params = [(f"f[{i}]", v) for i, v in enumerate(facets)]
    params += [("sort[name]", "created"), ("sort[direction]", "DESC")]
    if page:
        params.append(("page", str(page)))
    return f"{BASE}/jobs/search?" + urllib.parse.urlencode(params)


def _clean(fragment: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


_UNITLIKE = re.compile(r"\b(department|institute|faculty|school|centre|center|university|college|division|unit|"
                       r"laboratory|lab|group|section)\b", re.I)


def _locations(block: str) -> list[dict]:
    """'Number of offers: 1, Sweden, Karolinska Institutet (KI), Stockholm' -> country/org/city."""
    found = []
    for part in re.split(r"Number of offers:\s*", _clean(block)):
        bits = [b.strip() for b in part.split(",") if b.strip()]
        if len(bits) < 2:
            continue
        # bits: count, country, organisation, then usually city, postcode, street; an organisation
        # name with commas pushes the city right, so skip unit-like parts and postcodes.
        rest = [b for b in bits[3:] if not _UNITLIKE.search(b) and not re.search(r"\d", b)]
        found.append({"count": bits[0], "country": bits[1], "org": bits[2] if len(bits) > 2 else "",
                      "city": rest[0] if rest else "", "raw": ", ".join(bits[1:])})
    return found


def _tidy_city(city: str) -> str:
    return city.title() if city.isupper() else city


def _cards(page: str) -> list[dict]:
    cards = []
    for art in page.split('<article class="ecl-content-item">')[1:]:
        link = re.search(r'href="/jobs/(\d+)"', art)
        title = re.search(r'<h3[^>]*>.*?<span>(.*?)</span>', art, re.S)
        posted = re.search(r"Posted on:\s*([^<]+)", art)
        if not (link and title and posted):
            raise RuntimeError("EURAXESS result card without id, title or date; layout may have changed")
        poster = re.search(r'primary-meta-item"><a[^>]*>(.*?)</a>', art, re.S)
        locs = re.search(r"Work Locations:.*?ecl-u-flex-column\">(.*?)</div>", art, re.S)
        deadline = re.search(r'id-Application-Deadline.*?<time datetime="(\d{4}-\d\d-\d\d)', art, re.S)
        profiles = re.findall(r'aria-label="Filter by ([^"]+\(R\d\))"', art)
        cards.append({
            "id": link.group(1), "title": _clean(title.group(1)), "posted": parse_date(posted.group(1)),
            "poster": _clean(poster.group(1)) if poster else "",
            "locations": _locations(locs.group(1)) if locs else [],
            "deadline": deadline.group(1) if deadline else None,
            "profiles": [html.unescape(p) for p in profiles],
        })
    return cards


def _keep(card: dict) -> bool:
    if looks_like_phd(card["title"]):
        return True
    only_r1 = card["profiles"] == ["First Stage Researcher (R1)"]
    return only_r1 and not _NOT_PHD.search(fold(card["title"]))


def list_posts() -> list[Stub]:
    cutoff = (date.today() - timedelta(days=WINDOW_DAYS)).isoformat()
    stubs, asked = {}, watched_countries()
    LAST_RUN_NOTES.clear()
    for page_no in range(MAX_PAGES):
        try:
            page = http_get(search_url(page_no))
        except RuntimeError as error:
            if not page_no:
                raise
            # The newest offers stand first, so what was read is worth keeping. The rest comes in one of the next runs.
            LAST_RUN_NOTES.append(f"only the first {page_no} pages could be read: {str(error)[-60:]}")
            break
        cards = _cards(page)
        if page_no == 0:
            if not cards:
                raise RuntimeError("EURAXESS search returned no result cards; layout or facet ids may have changed")
            # A facet id that stops matching is dropped silently by the site, so check the filters held.
            if not any(loc["country"] in asked for c in cards for loc in c["locations"]):
                # Include what came back, so a failure on GitHub's servers can be diagnosed from the log.
                title = re.search(r"<title>(.*?)</title>", page, re.S)
                seen = sorted({loc["country"] for c in cards for loc in c["locations"]})[:6]
                raise RuntimeError("EURAXESS first page has no offer in the selected countries; country facet ids may have changed. "
                                   f"Page title: {title.group(1).strip()[:80] if title else '?'}; {len(cards)} cards; countries: {seen}; "
                                   f"page length {len(page)}")
            if sum("First Stage Researcher (R1)" in c["profiles"] for c in cards) < len(cards) / 2:
                raise RuntimeError("EURAXESS first page is mostly non-R1 offers; the R1 facet id may have changed")
        for card in cards:
            if not card["posted"] or card["posted"] < cutoff or not _keep(card):
                continue
            ours = [loc for loc in card["locations"] if loc["country"] in asked] or card["locations"]
            loc = ours[0] if ours else {}
            stubs.setdefault(card["id"], Stub(
                source=NAME, source_id=card["id"], url=f"{BASE}/jobs/{card['id']}", title=card["title"],
                employer=loc.get("org") or card["poster"], location=_tidy_city(loc.get("city", "")),
                deadline=card["deadline"],
                extra={"country": loc.get("country", ""), "posted": card["posted"], "poster": card["poster"],
                       "profiles": card["profiles"], "work_locations": [l["raw"] for l in card["locations"]]},
            ))
        if len(cards) < PAGE or all(c["posted"] and c["posted"] < cutoff for c in cards):
            break
        time.sleep(WAIT)
    # Reaching MAX_PAGES only shortens the look-back window on a busy day; new posts sit on the
    # first pages, so this is not treated as a failure.
    return list(stubs.values())


_DLPAIR = re.compile(r'<dt class="ecl-description-list__term">(.*?)</dt>\s*<dd class="ecl-description-list__definition">(.*?)</dd>', re.S)


def _pairs(markup: str) -> list[tuple[str, str]]:
    return [(_clean(k), _clean(v)) for k, v in _DLPAIR.findall(markup)]


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('id="job-information"')
    if start < 0:
        raise RuntimeError(f"EURAXESS offer {stub.source_id} has no job information block; layout may have changed")
    start = page.rfind("<", 0, start)
    stops = [i for i in (page.find("Share this page", start), page.find("<footer", start)) if i > 0]
    body = page[start: min(stops) if stops else None]
    body_lines = re.sub(r"</dt>", ": ", re.sub(r"</dd>", "\n</dd>", body))
    stub.text = html_to_text(body_lines)[:30000]
    info_end = body.find('id="offer-description"')
    info = dict(_pairs(body[: info_end if info_end > 0 else None]))
    org, dept = info.get("Organisation/Company", ""), info.get("Department", "")
    if org:
        stub.employer = f"{org}, {dept}" if dept and fold(dept) != fold(org) else org
    due = re.search(r'Application Deadline</dt>\s*<dd[^>]*>.*?<time datetime="(\d{4}-\d\d-\d\d)', body, re.S)
    if due:
        stub.deadline = parse_date(due.group(1)) or stub.deadline
    w0, w1 = body.find('id="work-locations"'), body.find('id="contact"')
    if w0 > 0:
        work = _pairs(body[w0: w1 if w1 > w0 else None])
        cities = [v for k, v in work if k == "City"]
        countries = [v for k, v in work if k == "Country"]
        ours = [c for c, n in zip(cities, countries) if n in COUNTRIES] or cities
        if ours:
            stub.location = _tidy_city(ours[0])
        if len(cities) > 1:
            stub.extra["cities"] = [_tidy_city(c) for c in cities]
    return stub
