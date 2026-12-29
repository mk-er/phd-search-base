"""Netherlands: AcademicTransfer (academictransfer.com), the job board used by all Dutch universities.

The job search pages are server-rendered by Nuxt and embed the search result as JSON in
``<script id="__NUXT_DATA__">``. The website's own filters work in the page URL:
``function_types=1`` (job type "PhD", which AcademicTransfer maps to its function types 9 and 22),
``organisation=<id>`` and ``order=published|deadline``. A page carries only the first 10 results;
"Load more" in the browser calls api.academictransfer.com, whose robots.txt disallows all
automated clients, so this adapter does not use the API.

Each university is searched separately, newest first and then soonest deadline first (both orders are
10 results each). A university with more PhD posts than those two pages show is listed incompletely.
Until 22 December 2026 the rest came from its older employer page (``/en/employer/<slug>/``), which had
full pagination. Those pages are now CMS pages that show 10 jobs and load more through the API, so that
fallback is gone. On 28 December 2026 the two pages showed 88 of 116 posts. The watch acts only on posts
it has not seen, and a new post is on the newest-first page unless a university publishes more than 10
PhD posts between two runs. The note for an incomplete listing therefore says how far back that page
reaches, and warns when it is ``SHORT_REACH_DAYS`` days or less. ``page=`` and ``scientific_fields=`` have
no effect in the search URL; ``research_fields=15.0`` does work and could split a large search if needed.

Until 22 December 2026 each search result held the full vacancy record: the job type
(``function_types``), the advert text, the department and the address. Since about 23 December 2026 a
result holds only short fields: id, title, a short excerpt, city, dates, language and the organisation.
The site still applies the job-type filter. On 28 December 2026 Maastricht's PhD search listed 11
posts, all with PhD titles. Its search without the filter listed 21, and 5 of the first 10 were
postdoc and staff posts. The page's own search key also names the PhD types (``scientific-9,22``).
So the adapter now trusts the site's filter and checks it in three ways:

1. every result must belong to the searched organisation;
2. on each search page the titles must read as PhD posts: when at least ``ODD_TITLES_LIMIT`` titles,
   and more than a third of them, do not, the site has ignored the filter and the source fails;
3. the advert page still holds the job type. ``list_posts`` reads the page of the first listed post on
   every run as a sample, and the source fails when that post is not a PhD post or its page holds no
   advert text. ``fetch_detail`` reads each new advert's page and refuses a post that is not a PhD post.

A result that still carries ``function_types`` (the format before 23 December 2026) is checked by
its job type, as before.

``fetch_detail`` reads the advert page for the advert text, deadline, department and address, unless
the search result already holds the advert text (the older format).

robots.txt asks for a 10-second crawl delay, which this adapter keeps between its own requests
(about 13 listing requests a day, one sample advert, and one request for each new advert).
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
from datetime import date

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd

NAME = "academictransfer_nl"
DESCRIPTION = "AcademicTransfer, PhD posts at Maastricht, TU Delft, Leiden, UvA, VU Amsterdam, TU/e and CWI"
INSTITUTIONS = ["Maastricht University", "TU Delft", "Leiden University", "University of Amsterdam",
                "Vrije Universiteit Amsterdam", "TU Eindhoven", "CWI"]
EXPECT_NONEMPTY = True  # 78 open PhD posts at these six universities on 30 November 2026

BASE = "https://www.academictransfer.com"
CRAWL_DELAY = 10.0  # seconds, from robots.txt
PHD_CHOICE = "1"  # the website's job-type filter value for "PhD"
PHD_TYPES = {9, 22}  # AcademicTransfer function types behind that filter
# A search page with at least this many titles that do not read as PhD posts, which are also more than a
# third of its results, means that the site ignored the filter. All 71 AcademicTransfer titles that the
# watch saw before 23 December 2026 read as PhD posts; Maastricht's search without the filter on
# 28 December 2026 showed 5 such titles out of 10.
ODD_TITLES_LIMIT = 3
_DUTCH_PHD_TITLE = re.compile(r"\b(aio|oio)\b")  # older Dutch names for a PhD candidate, not in looks_like_phd
SHORT_REACH_DAYS = 3  # an incomplete listing whose newest-first page reaches back no further may hide new posts

# AcademicTransfer organisation id -> employer name used in stubs. CWI is the national research institute for
# mathematics and computer science in Amsterdam.
ORGANISATIONS: dict[int, str] = {
    640: "Maastricht University",
    634: "Delft University of Technology (TU Delft)",
    359: "Leiden University (Universiteit Leiden)",
    676: "University of Amsterdam (UvA)",
    710: "Vrije Universiteit Amsterdam (VU Amsterdam)",
    636: "Eindhoven University of Technology (TU/e)",
    118: "Centrum Wiskunde & Informatica (CWI)",
}

# Notes about incomplete coverage in the last run (also printed to stderr). Not part of the contract.
LAST_RUN_NOTES: list[str] = []

_records: dict[str, dict] = {}  # source_id -> full vacancy record from the last listing
_last_request = 0.0


def _get(url: str) -> str:
    global _last_request
    wait = CRAWL_DELAY - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    try:
        return http_get(url)
    finally:
        _last_request = time.monotonic()


# --- Nuxt payload -------------------------------------------------------------------------------

def _nuxt_payload(page: str, url: str):
    """Decode the devalue-encoded ``__NUXT_DATA__`` JSON that Nuxt embeds in server-rendered pages."""
    m = re.search(r'<script[^>]*\bid="__NUXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        raise RuntimeError(f"no __NUXT_DATA__ payload in {url}; the page layout may have changed")
    raw = json.loads(m.group(1))
    if not isinstance(raw, list) or not raw:
        raise RuntimeError(f"unexpected __NUXT_DATA__ format in {url}")
    memo: dict[int, object] = {}

    def value(i):
        if not isinstance(i, int) or isinstance(i, bool):
            return i
        if i < 0:  # devalue constants: undefined, hole, NaN, Infinity, -Infinity, -0
            return None
        if i in memo:
            return memo[i]
        v = raw[i]
        if isinstance(v, dict):
            out: dict = {}
            memo[i] = out
            for k, x in v.items():
                out[k] = value(x)
            return out
        if isinstance(v, list):
            if v and isinstance(v[0], str):  # a typed value: ["Reactive", 5], ["Set", ...], ["Date", "..."]
                kind = v[0]
                if kind in ("Reactive", "ShallowReactive", "Ref", "ShallowRef") and len(v) == 2:
                    memo[i] = None
                    memo[i] = value(v[1])
                    return memo[i]
                if kind == "Set":
                    memo[i] = [value(x) for x in v[1:]]
                    return memo[i]
                if kind in ("Map", "null"):
                    memo[i] = {str(value(v[j])): value(v[j + 1]) for j in range(1, len(v) - 1, 2)}
                    return memo[i]
                if kind == "Date" and len(v) == 2:
                    memo[i] = v[1]
                    return v[1]
                memo[i] = None  # EmptyRef, NuxtError, Island and other types are not needed here
                return None
            out_list: list = []
            memo[i] = out_list
            out_list.extend(value(x) for x in v)
            return out_list
        memo[i] = v
        return v

    return value(0)


# --- listing ------------------------------------------------------------------------------------

def _reads_as_phd(title: str) -> bool:
    return looks_like_phd(title) or bool(_DUTCH_PHD_TITLE.search(fold(title)))


def _search(org_id: int, order: str) -> tuple[int, list[dict], str]:
    url = f"{BASE}/en/jobs/?" + urllib.parse.urlencode({"function_types": PHD_CHOICE, "organisation": org_id, "order": order})
    payload = _nuxt_payload(_get(url), url)
    try:
        data = payload["pinia"]["vacancies-store"]["searchData"]
        count = int(data["count"])
        results = [r for r in data["results"] if isinstance(r, dict)]
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"no vacancy search data in {url}; the page layout may have changed") from exc
    kept: list[dict] = []
    checked = 0  # results whose job type is not in the record, so only the site's filter vouches for them
    odd: list[str] = []  # those among them whose title does not read as a PhD post
    for rec in results:
        if "organisation" not in rec:
            raise RuntimeError(f"search results in {url} no longer name the organisation; the page layout may have changed")
        right_org = rec.get("organisation") == org_id
        types = rec.get("function_types")  # in search results until 22 December 2026 only
        title = rec.get("title") or ""
        phd = bool(set(types) & PHD_TYPES) if types is not None else None
        if rec.get("is_spotlight"):
            # A promoted advert can appear whatever the filter. Keep it only when it is clearly a PhD post here.
            if right_org and (phd if phd is not None else _reads_as_phd(title)):
                kept.append(rec)
            continue
        if not right_org or phd is False:
            raise RuntimeError(f"search filter not applied in {url} (vacancy {rec.get('external_id')} is "
                               f"organisation {rec.get('organisation')}, function types {types})")
        if phd is None:
            checked += 1
            if not _reads_as_phd(title):
                odd.append(f"{rec.get('external_id')} {title[:60]!r}")
        kept.append(rec)
    if len(odd) >= ODD_TITLES_LIMIT and 3 * len(odd) > checked:
        raise RuntimeError(f"search filter probably not applied in {url}: {len(odd)} of {checked} titles do not read "
                           f"as PhD posts ({'; '.join(odd[:3])})")
    if count > 0 and not kept:
        raise RuntimeError(f"{url} reports {count} PhD posts but lists none")
    return count, kept, url


_CITY_NAMES = {"'s-gravenhage": "Den Haag ('s-Gravenhage)"}  # Leiden's Campus The Hague uses the official name


def _location(rec: dict) -> str:
    city = (rec.get("city") or "").strip()
    city = _CITY_NAMES.get(city.lower(), city)
    address = (rec.get("address") or "").strip()
    return f"{address}, {city}" if address and city else city or address


def _employer(org_id: int, rec: dict) -> str:
    name = ORGANISATIONS.get(org_id) or rec.get("organisation_name") or ""
    dept = (rec.get("department_name") or "").strip()
    return f"{name}, {dept}" if dept else name


def _stub_from_record(org_id: int, rec: dict) -> Stub:
    sid = str(rec["external_id"])
    url = rec.get("absolute_url") or f"{BASE}/en/jobs/{sid}/"
    url = url.replace("/nl/jobs/", "/en/jobs/")
    end = rec.get("end_date") or ""
    return Stub(
        source=NAME, source_id=sid, url=url, title=(rec.get("title") or "").strip(),
        employer=_employer(org_id, rec), location=_location(rec),
        deadline=end[:10] if re.match(r"\d{4}-\d\d-\d\d", end) else None,
        extra={"published": (rec.get("start_date") or "")[:10] or None, "organisation_id": org_id,
               "function_types": rec.get("function_types"), "language": rec.get("language_code"),
               "department": rec.get("department_name") or None},
    )


def _reach(results: list[dict], today: date) -> str:
    """How far back a newest-first page reaches (promoted adverts can be out of order, so they do not count)."""
    dates = [(r.get("start_date") or "")[:10] for r in results if not r.get("is_spotlight")]
    if not dates or not re.fullmatch(r"\d{4}-\d\d-\d\d", dates[-1]):
        return "publication dates unknown, so new posts may be missing"
    text = f"newest-first page reaches back to {dates[-1]}"
    if (today - date.fromisoformat(dates[-1])).days <= SHORT_REACH_DAYS:
        text += ", so new posts may be missing"
    return text


def list_posts() -> list[Stub]:
    today = date.today()
    LAST_RUN_NOTES.clear()
    _records.clear()
    out: list[Stub] = []
    for org_id, name in ORGANISATIONS.items():
        found: dict[str, Stub] = {}
        count, reach = 0, ""
        for order in ("published", "deadline"):
            count, results, _url = _search(org_id, order)
            if order == "published":
                reach = _reach(results, today)
            for rec in results:
                stub = _stub_from_record(org_id, rec)
                _records[stub.source_id] = rec
                found.setdefault(stub.source_id, stub)
            if len(found) >= count:
                break
        if len(found) < count:
            LAST_RUN_NOTES.append(f"{name}: {count} PhD posts on AcademicTransfer, {len(found)} listed; {reach}")
        out.extend(found.values())
    for note in LAST_RUN_NOTES:
        print(f"[{NAME}] incomplete listing: {note}", file=sys.stderr)
    _check_sample_advert(out)
    return out


def _check_sample_advert(stubs: list[Stub]) -> None:
    """Read the page of the first listed post (the newest at the first university) as a sample, on every run.
    The watch now depends on advert pages for the text and the job type, so a change there must stop the source
    loudly and not only fail each new advert quietly. The page must hold the advert text and, when it names the
    job type, a PhD type. The record is kept, so fetch_detail reads this advert without a second request."""
    sample = stubs[0] if stubs else None
    if sample is None or (_records.get(sample.source_id) or {}).get("description"):
        return  # nothing listed, or the search results still hold the full record (the format before 23 December 2026)
    rec = _advert_record(sample)
    if len(_advert_text(rec, sample.title)) < 200:
        raise RuntimeError(f"the advert page {sample.url} holds no advert text; the page layout may have changed")
    types = rec.get("function_types")
    if types is None:
        note = f"the advert page {sample.url} no longer names the job type, so only the titles check the PhD filter"
        LAST_RUN_NOTES.append(note)
        print(f"[{NAME}] {note}", file=sys.stderr)
    elif not set(types) & PHD_TYPES:
        raise RuntimeError(f"search filter not applied: the first listed post {sample.url} has function types {types}")
    _records[sample.source_id] = rec


# --- detail -------------------------------------------------------------------------------------

_SECTIONS = (("description", ""), ("requirements", "Requirements"), ("contract_terms", "Conditions of employment"),
             ("additional_info", "Additional information"), ("organisation_description", "Employer"),
             ("department_description", "Department"), ("extra_info", "Extra information"))


def _advert_record(stub: Stub) -> dict:
    page = _get(stub.url)
    payload = _nuxt_payload(page, stub.url)
    for item in (payload.get("data") or {}).values():
        if isinstance(item, dict) and isinstance(item.get("vacancy"), dict):
            return item["vacancy"]
    raise RuntimeError(f"no vacancy data in {stub.url}; the page layout may have changed")


def _advert_text(rec: dict, title: str) -> str:
    parts = [rec.get("title") or title]
    for key, heading in _SECTIONS:
        body = html_to_text(rec.get(key) or "")
        if body:
            parts.append(f"{heading}\n{body}" if heading else body)
    return "\n\n".join(parts)[:30000]


def fetch_detail(stub: Stub) -> Stub:
    rec = _records.get(stub.source_id)
    if not (rec and rec.get("description")):
        # Since about 23 December 2026 search results hold no advert text and no job type; the advert page has both.
        rec = _advert_record(stub)
    types = rec.get("function_types")
    if types is not None and not set(types) & PHD_TYPES:
        # The PhD search listed a post of another job type. The error keeps the post out of the matches, and the
        # engine tries it again on the next run.
        msg = f"vacancy {stub.source_id} is not a PhD post (function types {types}), although the PhD search listed it"
        print(f"[{NAME}] {msg}", file=sys.stderr)
        raise RuntimeError(msg)
    stub.text = _advert_text(rec, stub.title)
    if len(stub.text) < 200:
        raise RuntimeError(f"advert text for {stub.url} is unexpectedly short")
    org_id = rec.get("organisation") if rec.get("organisation") in ORGANISATIONS else stub.extra.get("organisation_id")
    if org_id in ORGANISATIONS:
        stub.employer = _employer(org_id, rec)
    stub.location = _location(rec) or stub.location
    end = rec.get("end_date") or ""
    if re.match(r"\d{4}-\d\d-\d\d", end):
        stub.deadline = end[:10]
    stub.extra.update({"published": (rec.get("start_date") or "")[:10] or stub.extra.get("published"),
                       "function_types": rec.get("function_types"), "language": rec.get("language_code"),
                       "apply_url": rec.get("application_url") or rec.get("apply_url")})
    return stub
