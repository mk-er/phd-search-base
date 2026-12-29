"""Technical University of Denmark (DTU): open PhD posts in all departments.

DTU's vacancy page (https://www.dtu.dk/english/about/job-and-career/vacant-positions) holds
no list; it links to DTU's Oracle Recruiting Cloud candidate site
(https://efzu.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/requisitions).
That site is a JavaScript app over Oracle's public, unauthenticated REST resources, which this
adapter reads directly:

* ``recruitingCEJobRequisitions`` lists every open requisition in one call (limit 200), with
  facet counts. One call lists everything; a second call filters on the "Phd" job category
  (its id is looked up by name in the first call's facets). A post is kept when it is in that
  category or its title reads as a PhD post.
* ``recruitingCEJobRequisitionDetails`` returns one advert: HTML description and the posting
  end date (the application deadline, 23:59 Danish time).

Listing: 2 requests per run.
"""
from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone

from ..common import Stub, fold, html_to_text, http_json, looks_like_phd, parse_date

NAME = "dtu_dk"
DESCRIPTION = "DTU, all departments: Oracle Recruiting Cloud REST API behind dtu.dk vacant positions (PhD category + PhD titles)"
INSTITUTIONS = ["DTU"]
EXPECT_NONEMPTY = True  # DTU had 48 open PhD posts on 2026-11-30; zero would mean the API changed

BASE = "https://efzu.fa.em2.oraclecloud.com"
SITE = "CX_1"
PUBLIC_JOB_URL = BASE + "/hcmUI/CandidateExperience/en/sites/" + SITE + "/job/{id}"
_PAGE = 200
_LIST = (BASE + "/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList"
         "&finder=findReqs;siteNumber=" + SITE + ",facetsList=CATEGORIES;ORGANIZATIONS{extra},limit={limit},offset={offset},"
         "sortBy=POSTING_DATES_DESC")
_DETAIL = (BASE + "/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
           "&finder=ById;Id=%22{id}%22,siteNumber=" + SITE)
_DANISH_TIME = timezone(timedelta(hours=1))  # deadlines are 23:59 Danish time; +1h keeps the date in CET and CEST


def _search(extra: str = "") -> dict:
    """Run the requisition search, following offsets until every requisition is collected."""
    result: dict | None = None
    reqs: list[dict] = []
    for page in range(20):
        data = http_json(_LIST.format(extra=extra, limit=_PAGE, offset=page * _PAGE))
        items = data.get("items")
        if not isinstance(items, list) or not items or "requisitionList" not in items[0]:
            raise RuntimeError("DTU requisition search: unexpected response shape")
        item = items[0]
        result = result or item
        batch = item.get("requisitionList") or []
        reqs.extend(batch)
        if not batch or len(reqs) >= int(item.get("TotalJobsCount") or 0):
            break
    assert result is not None
    if len(reqs) < int(result.get("TotalJobsCount") or 0):
        raise RuntimeError(f"DTU requisition search: got {len(reqs)} of {result['TotalJobsCount']} posts")
    result = dict(result)
    result["requisitionList"] = reqs
    return result


def _department(title: str, org_name: str) -> str:
    """Titles end with ' - DTU Construct' or similar; prefer that English name over the facet name."""
    m = re.search(r"\s[-–]\s*((?:DTU|BRIGHT)\b[^-–]*)$", title)
    dept = (m.group(1).strip() if m else "") or org_name
    return "" if "technical university of denmark" in fold(dept) else dept


def list_posts() -> list[Stub]:
    everything = _search()
    total = int(everything.get("TotalJobsCount") or 0)
    if total == 0 or not everything["requisitionList"]:
        raise RuntimeError("DTU requisition search returned no requisitions at all; the API or site id may have changed")

    orgs = {str(o.get("Id")): o.get("Name", "") for o in everything.get("organizationsFacet") or []}
    phd_cats = [c for c in everything.get("categoriesFacet") or [] if fold(c.get("Name", "")).replace(".", "") == "phd"]
    phd_ids: set[str] = set()
    for cat in phd_cats:
        filtered = _search(",selectedCategoriesFacet=" + urllib.parse.quote(str(cat["Id"])))
        phd_ids.update(str(r.get("Id")) for r in filtered["requisitionList"])

    stubs: list[Stub] = []
    for req in everything["requisitionList"]:
        rid = str(req.get("Id") or "").strip()
        title = (req.get("Title") or "").strip()
        if not rid or not title:
            continue
        in_category = rid in phd_ids
        if not (in_category or looks_like_phd(title)):
            continue
        dept = _department(title, orgs.get(str(req.get("OrganizationId")), ""))
        stubs.append(Stub(
            source=NAME,
            source_id=rid,
            url=PUBLIC_JOB_URL.format(id=rid),
            title=title,
            employer="Technical University of Denmark (DTU)" + (f", {dept}" if dept else ""),
            location=(req.get("PrimaryLocation") or "").strip(),
            extra={
                "department": dept,
                "published": req.get("PostedDate"),
                "phd_category": in_category,
                "summary": (req.get("ShortDescriptionStr") or "").strip(),
            },
        ))
    if not phd_cats:
        # The listing still works through titles, but say so: the category filter is gone.
        for s in stubs:
            s.extra["warning"] = "DTU 'Phd' job category not found in facets; PhD posts matched on title only"
    return stubs


def _iso_from_api(value: str | None) -> str | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return parse_date(value)
    if dt.tzinfo:
        dt = dt.astimezone(_DANISH_TIME)
    return dt.date().isoformat()


def fetch_detail(stub: Stub) -> Stub:
    data = http_json(_DETAIL.format(id=urllib.parse.quote(stub.source_id)))
    items = data.get("items") or []
    if not items:
        raise RuntimeError(f"DTU requisition {stub.source_id}: no detail returned")
    item = items[0]
    parts = [item.get(k) or "" for k in ("ShortDescriptionStr", "ExternalDescriptionStr", "ExternalResponsibilitiesStr",
                                          "ExternalQualificationsStr", "CorporateDescriptionStr")]
    text = html_to_text("\n".join(f"<div>{p}</div>" for p in parts if p.strip()))
    if not text:
        raise RuntimeError(f"DTU requisition {stub.source_id}: empty advert text")
    category = (item.get("Category") or "").strip()
    function = (item.get("JobFunction") or "").strip()
    label = " / ".join(x for x in (category, function) if x)
    # DTU's own classification goes first so the check for PhD posts sees it at the beginning of the text.
    stub.text = (f"DTU job category: {label}\n" if label else "") + text

    deadline = None
    m = re.search(r"(?:no later than|deadline[^.\n]{0,40}?(?:is|:))\s*([^\n]{0,60})", text, re.I)
    if m:
        deadline = parse_date(m.group(1))
    stub.deadline = _iso_from_api(item.get("ExternalPostedEndDate")) or deadline
    if item.get("PrimaryLocation"):
        stub.location = item["PrimaryLocation"].strip()
    stub.extra.update({
        "job_function": item.get("JobFunction"),
        "category": item.get("Category"),
        "posted": _iso_from_api(item.get("ExternalPostedStartDate")),
        "posting_end": _iso_from_api(item.get("ExternalPostedEndDate")),
    })
    return stub
