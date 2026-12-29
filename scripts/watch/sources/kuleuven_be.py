"""KU Leuven: open PhD posts on the KU Leuven jobsite.

The jobsite (https://www.kuleuven.be/personeel/jobsite/jobs/phd?lang=en) is a Vue
"filter-component" whose results come from a public search API on KU Leuven's ICTS cloud:

  POST https://icts-p-fii-toep-component-filter2.cloud.icts.kuleuven.be/api/projects/<project>/search?page=N
  body {"_locale": "en", "environment": "production", "release": ""}

It returns 15 hits per page (the page size is fixed server-side) plus the total hit count.
Two projects are read:

* ``Jobsite_phd``: the jobsite's PhD tab, i.e. every vacancy KU Leuven tags with the "PhD"
  category (34 on 2026-11-30, many without "PhD" in the title). All are kept.
* ``Jobsite_academic``: the academic staff tab (56), which also holds the PhD-tagged posts
  plus a few untagged PhD posts ("Doctoral Assistant ...", "PhD position on ..."). Only hits
  whose title reads as a PhD post (including Dutch "doctoraat", "bursaal") are added.

The advert page (https://www.kuleuven.be/personeel/jobsite/jobs/<id>?lang=en) is server-rendered
and carries a schema.org JobPosting with ``validThrough``; ``fetch_detail`` reads it.

Listing per run: 1 GET of the jobsite page (to read the search host, which is an ICTS cloud
host name that may change) + 3 + 4 POST requests at current volumes (pages of 15), one second apart.
"""
from __future__ import annotations

import json
import re
import time

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "kuleuven_be"
DESCRIPTION = "KU Leuven jobsite (PhD tab + PhD-titled academic posts) via the jobsite's search API"
INSTITUTIONS = ["KU Leuven"]
EXPECT_NONEMPTY = True  # 34 PhD-tagged posts on 2026-11-30; KU Leuven always has some open

JOBSITE = "https://www.kuleuven.be/personeel/jobsite/jobs/phd?lang=en"
API_BASE = "https://icts-p-fii-toep-component-filter2.cloud.icts.kuleuven.be"  # as of 2026-11-30; re-read from JOBSITE
API = "{base}/api/projects/{project}/search?page={page}"
ADVERT = "https://www.kuleuven.be/personeel/jobsite/jobs/{id}?lang=en"
MAX_PAGES = 15
ATTEMPTS = 3
_DUTCH_PHD = re.compile(r"\b(doctoraat\w*|doctoraats\w*|\w*bursaal|doctorand\w*)\b")


def _api_base() -> str:
    """The jobsite page names the search host in a script variable; fall back to the known host."""
    try:
        page = http_get(JOBSITE)
    except RuntimeError:
        return API_BASE
    m = re.search(r'filter_component_api_base_url\s*=\s*"(https://[^"]+)"', page)
    return m.group(1).rstrip("/") if m else API_BASE


def _search(base: str, project: str) -> list[dict]:
    """Every post of one search. The pages of the search are not stable: on 28 December 2026 one post was on two pages
    and another on none, and a second reading was complete. So an incomplete list is read again."""
    found: dict = {}
    for _ in range(ATTEMPTS):
        hits, total = _read_pages(base, project)
        found.update({(h.get("_source") or {}).get("id") or h.get("_id"): h for h in hits})
        if len(found) >= total:
            return list(found.values())
    raise RuntimeError(f"KU Leuven search API ({project}): got {len(found)} of {total} hits")


def _read_pages(base: str, project: str) -> tuple[list[dict], int]:
    body = json.dumps({"_locale": "en", "environment": "production", "release": ""}).encode()
    hits: list[dict] = []
    total = 0
    for page in range(MAX_PAGES):
        time.sleep(1)
        raw = http_get(API.format(base=base, project=project, page=page), data=body, method="POST",
                       headers={"Content-Type": "application/json", "Accept": "application/json"})
        data = json.loads(raw)
        if not isinstance(data, dict) or "hits" not in data or "total_nb_hits" not in data:
            raise RuntimeError(f"KU Leuven search API ({project}): unexpected response shape")
        total = int(data["total_nb_hits"])
        batch = data["hits"] or []
        hits.extend(batch)
        if not batch or len(hits) >= total:
            break
    return hits, total


def _is_phd_title(title: str) -> bool:
    return looks_like_phd(title) or bool(_DUTCH_PHD.search(fold(title)))


def _location(city: str, unit: str) -> str:
    """City plus the campus named at the end of the unit description, e.g. 'Leuven (Arenberg)'."""
    tail = unit.rsplit(",", 1)[1].strip() if "," in unit else ""
    if not tail:
        m = re.search(r"\((?:main )?work address ([^)]+)\)", unit, re.I)
        tail = m.group(1).strip() if m else ""
    if tail and fold(city) and fold(city) in fold(tail):
        return tail if fold(tail).startswith(fold(city)) else f"{city} – {tail}"
    if tail and "campus" in fold(tail):
        same_city = {"brugge": "bruges", "kortrijk": "kortrijk", "brussel": "brussels", "gent": "ghent"}
        if same_city.get(fold(city), "\0") in fold(tail):
            return f"{city} – {tail}"
        return f"{tail} (jobsite city: {city})" if city else tail
    return city


def _stub(hit: dict, phd_tagged: bool) -> Stub | None:
    src = hit.get("_source") or {}
    vid = str(src.get("id") or hit.get("_id") or "").strip()
    title = ((src.get("posting") or {}).get("title") or "").strip()
    if not vid or not title:
        return None
    unit = (src.get("orgUnitDescription") or "").strip()
    city = (src.get("city") or "").strip()
    apply_before = str(src.get("applyBefore") or "")
    deadline = None
    if re.fullmatch(r"20\d{6}", apply_before):
        deadline = parse_date(f"{apply_before[:4]}-{apply_before[4:6]}-{apply_before[6:]}")
    return Stub(
        source=NAME,
        source_id=vid,
        url=ADVERT.format(id=vid),
        title=title,
        employer="KU Leuven" + (f", {unit}" if unit else ""),
        location=_location(city, unit),
        deadline=deadline,
        extra={"unit": unit, "city": city, "phd_tagged": phd_tagged, "occupation": src.get("occupation"),
               "teaser": ((src.get("posting") or {}).get("teaser") or "").strip()},
    )


def list_posts() -> list[Stub]:
    base = _api_base()
    stubs: dict[str, Stub] = {}
    for hit in _search(base, "Jobsite_phd"):
        stub = _stub(hit, True)
        if stub:
            stubs[stub.source_id] = stub
    for hit in _search(base, "Jobsite_academic"):
        stub = _stub(hit, False)
        if stub and stub.source_id not in stubs and _is_phd_title(stub.title):
            stubs[stub.source_id] = stub
    return list(stubs.values())


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('<div class="col-md-8 m-b-1">')
    end = page.find('<div id="side-bar"', start)
    if start < 0 or end < 0:
        raise RuntimeError(f"KU Leuven advert {stub.source_id}: main column not found")
    text = html_to_text(page[start:end])
    if len(text) < 200:
        raise RuntimeError(f"KU Leuven advert {stub.source_id}: advert text missing or too short")
    side = html_to_text(page[end:page.find("Working at KU Leuven", end) if "Working at KU Leuven" in page[end:] else end + 4000])
    tags_m = re.search(r"Tags:\s*(.*?)(?:View function|Working at KU Leuven|$)", side, re.S)
    tags = re.sub(r"\s*,\s*", ", ", " ".join(tags_m.group(1).split())).strip(" ,") if tags_m else ""
    head = []
    if stub.extra.get("phd_tagged"):
        head.append("KU Leuven jobsite category: PhD")
    if tags:
        head.append("Tags: " + tags)
        stub.extra["tags"] = tags
    stub.text = "\n".join(head + [text])

    deadline = None
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            ld = json.loads(block)
        except ValueError:
            continue
        if isinstance(ld, dict) and ld.get("@type") == "JobPosting" and ld.get("validThrough"):
            deadline = parse_date(str(ld["validThrough"])[:10])
            break
    if not deadline:
        m = re.search(r"Apply until:\s*([^\n]+)", side)
        deadline = parse_date(m.group(1)) if m else None
    stub.deadline = deadline or stub.deadline
    return stub
