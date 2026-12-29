"""Austria: Johannes Kepler University Linz job exchange (karriere.jku.at, "engage" HCM jobexchange).

https://www.jku.at/karriere/ redirects to
https://karriere.jku.at/hcm/jobexchange/showJobOfferList.do. That page is a shell: the list is
loaded by JavaScript through session-bound POST requests. The adapter repeats them with a
cookie session:

1. GET  showJobOfferList.do                      -> JSESSIONID cookie and the ``_csrf`` token
2. POST showJobOfferList.do?search=true           -> "<n> hits" (no filters = all open posts)
3. POST showJobOfferList.do showNextJobOffers=true -> HTML <li class="jobOffer"> cards, repeated
   until it returns no cards (all 20 posts came in one batch on 30 November 2026)

Cards give the title, organisational unit, reference number, start date and campus. The advert
page (showJobOfferDetail.do?jobOfferId=...) works without a session and carries the text,
"Application due date" and the street address.

JKU titles name the level by degree: "Graduate Teaching Assistant (must hold a Diploma/Master's
degree)" and "Graduate Project Assistant (...)" are the prae-doc / PhD posts, while
"University Assistant (must hold a Doctorate/Ph.D. degree)" is post-doc. The generic
``looks_like_phd`` would wrongly accept the latter because of "Ph.D.", so a JKU-specific rule
is used. Dates on the English pages are MM/DD/YYYY, though some fields are typed as DD.MM.YYYY.
"""
from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.parse
import urllib.request

from .. import common
from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "jku_at"
DESCRIPTION = "JKU Linz job exchange (karriere.jku.at), prae-doc / PhD posts"
INSTITUTIONS = ["Johannes Kepler University Linz"]
EXPECT_NONEMPTY = False   # JKU had 8 PhD-level posts among 20 on 30 November 2026; zero is possible
MONTH_FIRST_DATES = True  # "Entry date: 02/01/2027" is 1 February 2027 (other adverts show 01/18/2027, 03/16/2027)

BASE = "https://karriere.jku.at/hcm/jobexchange/"
LIST = BASE + "showJobOfferList.do"
DETAIL = BASE + "showJobOfferDetail.do?jobOfferId="
MAX_BATCHES = 10

_PHD = re.compile(r"graduate (teaching |project |research )?assistant|diploma/master|prae ?doc|pre-?doc|praedoc|"
                  r"doktorand|ph\.? ?d\.? ?(student|position|candidate|researcher)|doctoral (student|candidate|researcher|position)")
_NOT_PHD = re.compile(r"must hold a doctorate|post-?doc|professor|lecturer|senior scientist")
_LINZ_SITES = re.compile(r"campus linz|med campus|life science park|science park|kepler", re.I)


def is_phd_title(title: str) -> bool:
    t = fold(title)
    if re.search(r"\blecturer\b", t) and not re.search(r"\b(graduate|ph\.? ?d|pre-?doc|prae ?doc|doctoral)\b", t):
        return False  # a lecturer's post that only asks for a "Diploma/Master"
    if _PHD.search(t):
        return True
    return looks_like_phd(title) and not _NOT_PHD.search(t)


class _Session:
    """Minimal cookie session; the JKU list endpoints need JSESSIONID and a CSRF token."""

    def __init__(self) -> None:
        handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
        ctx = getattr(common, "SSL_CONTEXT", None)
        if ctx is not None:
            handlers.append(urllib.request.HTTPSHandler(context=ctx))
        self.opener = urllib.request.build_opener(*handlers)
        self.headers = {"User-Agent": common.USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}

    def request(self, url: str, form: dict | None = None) -> str:
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        last: Exception | None = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=data, headers=self.headers)
                with self.opener.open(req, timeout=common.TIMEOUT) as resp:
                    return resp.read().decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
            except Exception as exc:  # noqa: BLE001 - re-raised below with context
                last = exc
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"JKU request failed for {url}: {last}")


def _clean(fragment: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


def _cards(fragment: str) -> list[dict]:
    cards = []
    for li in fragment.split('<li class="jobOffer"')[1:]:
        jid = re.search(r"jobOfferId=([0-9a-f]{16,})", li)
        title = re.search(r'class="jobOfferDescription">(.*?)</h2>', li, re.S)
        if not (jid and title):
            raise RuntimeError("JKU job card without id or title; layout may have changed")
        fields = {m.group(1): _clean(m.group(2)) for m in re.finditer(
            r'class="fieldHeader fh_(\w+)"[^>]*>.*?<div class="value">(.*?)</div>', li, re.S)}
        group = re.search(r'class="accountUserGroupText">(.*?)</span>', li, re.S)
        cards.append({"id": jid.group(1), "title": _clean(title.group(1)), "fields": fields,
                      "group": _clean(group.group(1)) if group else ""})
    return cards


def _location(place: str) -> str:
    if not place:
        return "Linz"
    if "linz" in place.lower():
        return place
    return f"{place}, Linz" if _LINZ_SITES.search(place) else place


def list_posts() -> list[Stub]:
    session = _Session()
    shell = session.request(LIST)
    token = re.search(r'name="_csrf" value="([^"]+)"', shell)
    if not token:
        raise RuntimeError("JKU job list page has no CSRF token; layout may have changed")
    csrf = token.group(1)
    time.sleep(1)
    result = session.request(LIST + "?search=true", {"j": "", "freeText": "", "_csrf": csrf})
    hits = re.search(r'class="searchResultInfo">\s*(\d+)\s+(?:hits?|Treffer)', result)
    if not hits:
        raise RuntimeError("JKU search returned no hit count; layout may have changed")
    total = int(hits.group(1))
    cards = _cards(result)
    for _ in range(MAX_BATCHES):
        if len(cards) >= total:
            break
        time.sleep(1)
        batch = _cards(session.request(LIST, {"showNextJobOffers": "true", "j": "", "_csrf": csrf}))
        if not batch:
            break
        cards.extend(batch)
    if len(cards) < total:
        raise RuntimeError(f"JKU reported {total} posts but {len(cards)} were loaded")
    stubs = []
    for card in cards:
        if not is_phd_title(card["title"]):
            continue
        f = card["fields"]
        unit = f.get("OrganizationUnit_description", "")
        stubs.append(Stub(
            source=NAME, source_id=card["id"], url=DETAIL + card["id"], title=card["title"],
            employer=f"JKU Linz, {unit}" if unit else "JKU Linz",
            location=_location(f.get("JobOffer_exertionPlaceAddress", "")),
            extra={"reference": f.get("JobOffer_identifier", ""), "start": f.get("JobOffer_engagementDateText", ""),
                   "hours": f.get("JobOffer_employementDimension", ""), "contract": f.get("JobOffer_jobPosition", ""),
                   "staff_group": card["group"]},
        ))
    return stubs


def _date(text: str) -> str | None:
    """MM/DD/YYYY (English pages) or DD.MM.YYYY; falls back to parse_date for written dates."""
    m = re.search(r"\b(\d{1,2})([./])(\d{1,2})\2(20\d\d)\b", text)
    if m:
        a, sep, b, year = m.group(1), m.group(2), m.group(3), m.group(4)
        month, day = (a, b) if sep == "/" else (b, a)
        return parse_date(f"{year}-{month}-{day}")
    return parse_date(text)


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url, headers={"Accept-Language": "en-US,en;q=0.9"})
    start = page.find('class="preamble')
    if start < 0:
        start = page.find('class="jobOfferDetailView"')
    if start < 0:
        raise RuntimeError(f"JKU advert {stub.source_id} has no advert body; layout may have changed")
    start = page.rfind("<", 0, start)
    stop = page.find('class="footerLeft"', start)
    stub.text = html_to_text(page[start: page.rfind("<", 0, stop) if stop > 0 else None])[:30000]
    due = re.search(r"(?:Application due date|Bewerbungsfrist|Application deadline)\s*:?\s*:?\s*([^\n]{6,40})", stub.text, re.I)
    if due:
        stub.deadline = _date(due.group(1)) or stub.deadline
    where = re.search(r"(?:Location|Dienstort|Standort)\s*:?\s*:?\s*\n((?:[^\n]{1,60}\n?){1,5})", stub.text)
    if where:
        address = re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", where.group(1))).strip(" ,")
        if address:
            stub.extra["address"] = address
            if "linz" in address.lower() and "linz" not in stub.location.lower():
                stub.location = f"{stub.location}, {address}"
    return stub
