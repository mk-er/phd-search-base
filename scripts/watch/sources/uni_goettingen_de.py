"""Germany: University of Göttingen, all faculties, and a few posts of its Max Planck neighbours.

The page https://www.uni-goettingen.de/de/644546.html loads its table from a public address that returns JSON:

  https://www.uni-goettingen.de/api/v1/get/vacancies?lang=en     every open post, in one answer (57 on 29 December 2026)
  https://www.uni-goettingen.de/api/v1/get/vacancies/<id>        one post with its full text, German and English

German universities rarely write "PhD" in a title. Most PhD posts are called "wissenschaftliche*r Mitarbeiter*in" or
"Research assistant", with the pay grade 13 and a contract for some years. So the list keeps every post of grade 13 (or
without a grade) that has an end and is no post-doc, teaching or office post, and every post with PhD in its title.
fetch_detail then reads whether the text names a doctorate ("Promotion", "promovieren", "PhD"), and writes the answer as the
first line of the text. With LOOSE_PHD_FILTER the watch leaves out the posts where it does not.

Two requests at most for each new post, and one for the list. robots.txt does not forbid /api/.
"""
from __future__ import annotations

import re

from ..common import Stub, fold, html_to_text, http_json, looks_like_phd, parse_date

NAME = "uni_goettingen_de"
DESCRIPTION = "University of Göttingen, all faculties: the JSON list behind its job page, posts that can lead to a doctorate"
INSTITUTIONS = ["University of Göttingen"]
EXPECT_NONEMPTY = True   # 21 kept posts on 29 December 2026
LOOSE_PHD_FILTER = True  # the titles are too general, so the text decides
MONTH_FIRST_DATES = True  # English texts write "3/1/2027" for 1 March 2027. German dates have points and are not touched.

API = "https://www.uni-goettingen.de/api/v1/get/vacancies"
PAGE = "https://www.uni-goettingen.de/en/644546.html?details="

# "Mitarbeiter*in an der Professur für Bodenkunde" can be a PhD post, so a professorship counts only at the beginning.
_OTHER_WORK = re.compile(r"post-?\s?doc|^\W*(junior|w[123][- ])?\W*(professur|professor)|lehrkraft|lecturer|senior scientist|experienced research|hilfskraft|"
                         r"koordination|coordinat|referent|gleichstellung|entwickler|sekretar|ausbildung|volontar")
_DOCTORATE = re.compile(r"\bpromotion\w*|\bpromovier\w*|\bpromovend\w*|\bdoktorand\w*|\bdoktorarbeit|\bdissertation|\bph\.?\s?d\b|"
                        r"(?<!post)(?<!post-)\bdoctoral\b|\bdoctorate\b")
_HAS_DOCTORATE = re.compile(r"(abgeschlossene\w*|erfolgreiche\w*|completed|finished|successful)\s+(promotion|ph\.?\s?d|doctorate|doctoral)|"
                            r"\b(ph\.?\s?d|doctorate|doctoral degree|promotion) (is|ist) (required|erforderlich|vorausgesetzt)")
YES = "PhD post: the advert names a doctorate."
NO = "Nothing in the advert says that this post leads to a degree."  # without any word that the watch takes for a PhD post


def _clean(markup: str | None) -> str:
    return re.sub(r"\s+", " ", html_to_text(markup or "")).strip()


def _keep(title: str, title_de: str, grade: str, duration: str) -> bool:
    both = fold(f"{title} {title_de}")
    if looks_like_phd(title) or looks_like_phd(title_de) or "promotion" in both:
        return True
    if _OTHER_WORK.search(both) or "unbefristet" in fold(duration):
        return False
    return "13" in grade or grade in ("", "TV-L")


def list_posts() -> list[Stub]:
    data = http_json(f"{API}?lang=en")
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("Göttingen: the list of posts has no rows; the address or its form may have changed")
    if data.get("total") != len(rows):
        raise RuntimeError(f"Göttingen: the list announces {data.get('total')} posts and holds {len(rows)}")
    stubs = []
    for row in rows:
        missing = [k for k in ("id", "titel", "titelEng", "institut", "besoldGrp", "frist", "dauer") if k not in row]
        if missing:
            raise RuntimeError(f"Göttingen: a post of the list has no {', '.join(missing)}; the form may have changed")
        title_de, institute = _clean(row["titel"]), _clean(row["institut"])
        title = _clean(row["titelEng"]) or title_de
        if not title or not _keep(title, title_de, _clean(row["besoldGrp"]), _clean(row["dauer"])):
            continue
        own = "" if "max planck" in fold(institute) else "University of Göttingen, "
        stubs.append(Stub(source=NAME, source_id=str(row["id"]), url=f"{PAGE}{row['id']}", title=title, employer=own + institute,
                          location="Göttingen", deadline=parse_date(row["frist"]),
                          extra={"title_de": title_de, "pay_grade": _clean(row["besoldGrp"]), "duration": _clean(row["dauer"]),
                                 "hours": _clean(row.get("arbeitszeit"))}))
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    data = http_json(f"{API}/{stub.source_id}")
    if not isinstance(data, dict) or str(data.get("ID")) != stub.source_id:
        raise RuntimeError(f"Göttingen: post {stub.source_id} cannot be read; the form may have changed")
    english = [_clean_lines(data.get(k)) for k in ("DescriptionEng", "ApplicationTextEng")]
    german = [_clean_lines(data.get(k)) for k in ("Description", "ApplicationText")]
    text = "\n".join(dict.fromkeys(part for part in english + german if part))
    if len(text) < 200:
        raise RuntimeError(f"Göttingen: the text of post {stub.source_id} is missing or too short")
    words = fold(f"{stub.title} {stub.extra.get('title_de', '')} {text}")
    phd = _DOCTORATE.search(_HAS_DOCTORATE.sub(" ", words))
    grade, hours, lasts = (stub.extra.get(k) for k in ("pay_grade", "hours", "duration"))
    facts = "; ".join(x for x in (f"pay grade {grade}" if grade else "", hours or "", lasts or "") if x)
    begins = parse_date(str(data.get("CastDate") or "").split(" ")[0]) if str(data.get("IsNextPossibleDate")).lower() != "true" else None
    stub.text = "\n".join(x for x in [YES if phd else NO, facts, f"Start date: {begins}" if begins else "", text] if x)
    until = str(data.get("ApplicationDeadline") or "").split(" ")[0]
    stub.deadline = None if until.endswith(".9999") else parse_date(until) or stub.deadline  # 31.12.9999 means no deadline
    return stub


def _clean_lines(markup: str | None) -> str:
    return html_to_text(markup or "")
