"""IT University of Copenhagen (ITU): open PhD posts.

careers.itu.dk does not exist (public DNS answers NXDOMAIN), so it is not a source. ITU's
vacancy page (https://en.itu.dk/About-ITU/Vacancies, about 870 KB) renders a table whose
links point to Talentech HR-Manager (customer alias ``ituniversitetet``, cid 119). This adapter
reads HR-Manager's public position-list API for that customer instead of the heavy page:

  https://api.hr-manager.net/jobportal.svc/ituniversitetet/positionlist/json/?take=500

On 2026-11-30 the API and the vacancy page listed the same 6 posts (2 PhD). A post is kept
when its position category is a PhD category ("PhD Studerende") or its title reads as a PhD
post. The advert is HR-Manager's public advertisement page, read by ``fetch_detail``.

ITU often has no open PhD call at all, so an empty result is normal (EXPECT_NONEMPTY False);
a response with no ITU posts of any kind still raises.

Listing: 1 request per run. Shares the HR-Manager helpers in ``ku_dk``.
"""
from __future__ import annotations

from ..common import Stub, fold, http_get, http_json, looks_like_phd
from .ku_dk import advert_text, hrm_date, text_deadline

NAME = "itu_dk"
DESCRIPTION = "IT University of Copenhagen: HR-Manager position-list API behind en.itu.dk/About-ITU/Vacancies (PhD category + PhD titles)"
INSTITUTIONS = ["IT University of Copenhagen"]
EXPECT_NONEMPTY = False  # ITU is small; weeks without an open PhD call are normal

CUSTOMER = "ituniversitetet"
LIST_URL = f"https://api.hr-manager.net/jobportal.svc/{CUSTOMER}/positionlist/json/?take=500"


def list_posts() -> list[Stub]:
    data = http_json(LIST_URL)
    status = (data.get("TransactionStatus") or {}).get("StatusCode")
    items = data.get("Items")
    if status not in (0, None) or not isinstance(items, list):
        raise RuntimeError(f"HR-Manager position list for ITU: unexpected response (status {status})")
    if fold(data.get("CustomerAlias") or CUSTOMER) != CUSTOMER:
        raise RuntimeError(f"HR-Manager answered for customer {data.get('CustomerAlias')!r}, not {CUSTOMER!r}")
    if not items:
        # ITU always has some vacancy (student jobs, postdocs, tutors); none at all suggests the API changed.
        raise RuntimeError("HR-Manager returned no ITU positions of any kind; check en.itu.dk/About-ITU/Vacancies")

    if not any(i.get("Name") and (i.get("AdvertisementUrlSecure") or i.get("AdvertisementUrl")) for i in items):
        raise RuntimeError("HR-Manager position list for ITU: no post has a title and a link; the API may have changed")

    stubs: list[Stub] = []
    for item in items:
        title = (item.get("Name") or "").strip()
        category = ((item.get("PositionCategory") or {}).get("Name") or "").strip()
        is_phd_cat = "phd" in fold(category).replace(".", "")
        if not title or not (is_phd_cat or looks_like_phd(title)):
            continue
        dept = item.get("Department") or {}
        workplace = (item.get("WorkPlace") or "").strip()
        address = ", ".join(x for x in ((dept.get("Address") or "").strip(),
                                        " ".join(x for x in ((dept.get("Zip") or "").strip(), (dept.get("City") or "").strip()) if x)) if x)
        url = item.get("AdvertisementUrlSecure") or item.get("AdvertisementUrl")
        if not url:
            continue
        stubs.append(Stub(
            source=NAME,
            source_id=str(item.get("Id")),
            url=url,
            title=title,
            employer="IT University of Copenhagen" + (f", {workplace}" if workplace else ""),
            location=address or "Rued Langgaards Vej 7, 2300 København S",
            deadline=hrm_date(item.get("ApplicationDue")),
            extra={"category": category, "published": hrm_date(item.get("Published"))},
        ))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    text = advert_text(http_get(stub.url))
    if len(text) < 200:
        raise RuntimeError(f"ITU advert {stub.source_id}: advert text missing or too short")
    category = stub.extra.get("category") or ""
    stub.text = (f"ITU position category: {category}\n" if category else "") + text
    stub.extra["deadline_in_text"] = text_deadline(text)
    stub.deadline = stub.deadline or stub.extra["deadline_in_text"]
    return stub
