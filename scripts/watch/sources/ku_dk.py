"""University of Copenhagen (UCPH / KU): open PhD posts in all faculties.

UCPH recruits through the Danish state's shared Talentech HR-Manager system ("Statens
Rekrutteringsløsning", customer alias ``statensrekrutteringsloesning_tr``). The UCPH job
portal (https://employment.ku.dk/all-vacancies/, also /phd/ and an RSS feed) showed only 13
vacancies on 2026-11-30 and its PhD page listed none, while HR-Manager's public position-list
API for UCPH's publication channel (media id 4918, the id in the portal's own "apply" links)
returned 71 UCPH posts, 19 of them PhD posts. This adapter therefore reads that API:

  https://api.hr-manager.net/jobportal.svc/statensrekrutteringsloesning_tr/positionlist/json/?mediaId=4918&take=500

One request lists every UCPH post with title, department (Danish and English), faculty,
address and deadline. A post is kept when its position category is the PhD category
("Ph.d.-stillinger") or its title reads as a PhD post (for example "Research Assistant
followed by a Double Degree PhD position"). The advert itself is HR-Manager's public
advertisement page, which ``fetch_detail`` reads.

Listing: 1 request per run.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from ..common import Stub, fold, html_to_text, http_get, http_json, looks_like_phd, parse_date

NAME = "ku_dk"
DESCRIPTION = "University of Copenhagen, all faculties: HR-Manager position-list API for UCPH's job channel (PhD category + PhD titles)"
INSTITUTIONS = ["University of Copenhagen"]
EXPECT_NONEMPTY = True  # 19 open PhD posts on 2026-11-30; UCPH practically always has some

CUSTOMER = "statensrekrutteringsloesning_tr"
MEDIA_ID = 4918
LIST_URL = f"https://api.hr-manager.net/jobportal.svc/{CUSTOMER}/positionlist/json/?mediaId={MEDIA_ID}&take=500"
INSTITUTION_NODE = "kobenhavns universitet"  # folded name of UCPH's node in the department tree

FACULTIES = {
    "det natur- og biovidenskabelige fakultet": "Faculty of Science",
    "det sundhedsvidenskabelige fakultet": "Faculty of Health and Medical Sciences",
    "det samfundsvidenskabelige fakultet": "Faculty of Social Sciences",
    "det humanistiske fakultet": "Faculty of Humanities",
    "det juridiske fakultet": "Faculty of Law",
    "det teologiske fakultet": "Faculty of Theology",
    "universitetsadministrationen": "University Administration",
}


def hrm_date(value: str | None) -> str | None:
    """'/Date(1799189999000+0100)/' -> '2027-01-05' (the date in the stated UTC offset)."""
    m = re.match(r"/Date\((-?\d+)([+-]\d{4})?\)/", value or "")
    if not m:
        return None
    offset = timedelta(0)
    if m.group(2):
        sign = 1 if m.group(2)[0] == "+" else -1
        offset = sign * timedelta(hours=int(m.group(2)[1:3]), minutes=int(m.group(2)[3:5]))
    return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone(offset)).date().isoformat()


def _tree_names(node: dict | None) -> list[str]:
    if not node:
        return []
    names = [node.get("Name") or ""]
    for sub in node.get("SubItems") or []:
        names += _tree_names(sub)
    return names


def _category(item: dict) -> str:
    cats = [c.get("Name") or "" for c in item.get("PositionCategoryMultiSelection") or []]
    if item.get("PositionCategory"):
        cats.insert(0, item["PositionCategory"].get("Name") or "")
    return next((c for c in cats if c), "")


def list_posts() -> list[Stub]:
    data = http_json(LIST_URL)
    status = (data.get("TransactionStatus") or {}).get("StatusCode")
    items = data.get("Items")
    if status not in (0, None) or not isinstance(items, list):
        raise RuntimeError(f"HR-Manager position list: unexpected response (status {status})")
    ucph = [i for i in items if any(INSTITUTION_NODE in fold(n) for n in _tree_names(i.get("DepartmentTree")))]
    if not ucph:
        raise RuntimeError(f"HR-Manager media {MEDIA_ID} returned {len(items)} posts but none under Københavns Universitet; "
                           "the channel id may have changed (see the 'apply' links on employment.ku.dk)")

    stubs: list[Stub] = []
    for item in ucph:
        title = (item.get("Name") or "").strip()
        category = _category(item)
        is_phd_cat = "ph.d" in fold(category) or "phd" in fold(category)
        if not title or not (is_phd_cat or looks_like_phd(title)):
            continue
        dept = item.get("Department") or {}
        dept_da = (dept.get("Name") or "").strip()
        workplace = (item.get("WorkPlace") or "").strip()
        faculties = [l.get("Name") or "" for l in item.get("PositionLocationMultiSelection") or []]
        if not faculties and item.get("PositionLocation"):
            faculties = [item["PositionLocation"].get("Name") or ""]
        faculty_da = next((f for f in faculties if f), "")
        faculty = FACULTIES.get(fold(faculty_da).strip(), faculty_da)

        unit = workplace or dept_da
        if dept_da and dept_da != unit and "administration" not in fold(dept_da):
            unit = f"{unit} ({dept_da})" if unit else dept_da
        employer = ", ".join(x for x in ("University of Copenhagen", unit, faculty) if x)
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
            employer=employer,
            location=address,
            deadline=hrm_date(item.get("ApplicationDue")),
            extra={
                "category": category,
                "department_da": dept_da,
                "faculty_da": faculty_da,
                "published": hrm_date(item.get("Published")),
                "start": hrm_date(item.get("StartDate")),
                "languages": [l.get("Code") for l in item.get("Languages") or []],
                "address_note": "address of the hiring unit as registered in HR-Manager (can be an administrative office)",
            },
        ))
    return stubs


def advert_text(page: str) -> str:
    """Main advert body of an HR-Manager advertisement page."""
    start = page.find('id="AdvertisementInnerContent"')
    if start < 0:
        start = page.find('id="AdvertisementContent"')
    if start < 0:
        raise RuntimeError("HR-Manager advert page: advertisement container not found")
    start = page.rfind("<", 0, start)
    end = page.find('id="column2"', start)
    if end < 0:
        end = page.find('id="ApplyButton_Content"', start)
    if end > 0:
        end = page.rfind("<", start, end)
    body = page[start:end if end > 0 else None]
    return html_to_text(body)


_DEADLINE = re.compile(r"(?:application deadline|deadline for applications?|no later than|ansøgningsfrist(?:en)?)"
                       r"[^0-9a-z\n]{0,20}(?:is\s*|er\s*)?(?:on\s*|den\s*)?([^\n]{0,60})", re.I)


def text_deadline(text: str) -> str | None:
    """First date stated after a deadline phrase in the advert text (English or Danish)."""
    for m in _DEADLINE.finditer(text):
        found = parse_date(m.group(1))
        if found:
            return found
    return None


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    text = advert_text(page)
    if len(text) < 200:
        raise RuntimeError(f"UCPH advert {stub.source_id}: advert text missing or too short")
    category = stub.extra.get("category") or ""
    # UCPH's own classification goes first so the engine's PhD check sees it in the advert head.
    stub.text = (f"UCPH position category: {category}\n" if category else "") + text
    stub.deadline = stub.deadline or text_deadline(text)
    stub.extra["deadline_in_text"] = text_deadline(text)
    return stub
