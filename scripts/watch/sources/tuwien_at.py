"""Austria: TU Wien, Vienna (jobs.tuwien.ac.at).

https://jobs.tuwien.ac.at/Jobs shows every open job. The browser draws the table from a JSON record that stands in the
page itself ({"RegionsViewModel": ..., "Jobs": [...], "TotalJobsCount": n}), so one request is enough.

The titles are general: "University Assistant Prae-Doc (all genders)", in English or German, and the subject is only in
the advert. So the institute is added to the title. Posts that a project pays are often called "Project Assistant"; for
these the text of the advert decides (LOOSE_PHD_FILTER).

The field "Location" holds the last day and the institute: "BWF: 14.01.2027 | Institute of Computer Engineering".
"""
from __future__ import annotations

import json
import re

from ..common import Stub, fold, html_to_text, http_get, looks_like_phd, parse_date

NAME = "tuwien_at"
DESCRIPTION = "TU Wien, Vienna (jobs.tuwien.ac.at): prae-doc and project assistants"
INSTITUTIONS = ["TU Wien"]
EXPECT_NONEMPTY = False  # an empty list of all jobs raises
LOOSE_PHD_FILTER = True

URL = "https://jobs.tuwien.ac.at/Jobs?culture=en"
_PROJECT = re.compile(r"\b(project assistants?|projektassistent\w*|projektmitarbeiter\w*|project (staff|employee)\w*)\b")


def _model(page: str) -> dict:
    start = page.find('{"RegionsViewModel"')
    if start < 0:
        raise RuntimeError(f"no list of jobs in {URL}; the page may have changed")
    model, _ = json.JSONDecoder().raw_decode(page[start:])
    jobs, total = model.get("Jobs"), model.get("TotalJobsCount")
    if not isinstance(jobs, list) or not jobs:
        raise RuntimeError(f"the list of jobs in {URL} is empty; the page may have changed")
    if total != len(jobs):
        raise RuntimeError(f"{URL} announces {total} jobs and lists {len(jobs)}; it may show them on several pages now")
    return model


def list_posts() -> list[Stub]:
    stubs = []
    for job in _model(http_get(URL))["Jobs"]:
        if not job.get("Id") or not job.get("Title") or "Location" not in job:
            raise RuntimeError(f"a job in {URL} has no number, title or institute; the page may have changed: {job}")
        title, where = re.sub(r"\s+", " ", job["Title"]).strip(), re.sub(r"\s+", " ", job["Location"] or "").strip()
        if not looks_like_phd(title) and not _PROJECT.search(fold(title)):
            continue
        day, _, institute = where.rpartition("|")
        institute = institute.strip()
        stubs.append(Stub(source=NAME, source_id=str(job["Id"]), url=f"https://jobs.tuwien.ac.at/Job/{job['Id']}",
                          title=f"{title}, {institute}" if institute else title, employer=f"TU Wien, {institute}" if institute else "TU Wien",
                          location="Vienna", deadline=parse_date(day.replace("BWF:", "").strip()),
                          extra={"hours": (job.get("SubTitle") or "").strip() or None, "department": institute or None}))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    body = re.search(r'<div class="jobAdContent">(.*?)(?:<footer\b|<script\b|</body>)', page, re.S)
    text = html_to_text(body.group(1)) if body else ""
    if len(text) < 300:
        raise RuntimeError(f"no text of the advert in {stub.url}; the page may have changed")
    stub.text = text[:30000]
    return stub
