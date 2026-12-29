"""University of Liège (ULiège): open scientific posts that may be doctoral posts.

www.recrutement.uliege.be does not exist (public DNS answers NXDOMAIN). ULiège's job offers
live on its CMS: "Travailler à l'ULiège" links to four lists, of which the scientific-posts
page is the one that can hold PhD-level posts:

  https://www.uliege.be/cms/c_9131376/fr/travailler-a-l-uliege-postes-scientifiques

The page (about 300 KB, server-rendered) lists only posts still open for applications, under
three headings: "Scientifiques définitifs" (permanent posts such as "1er assistant" and
"logisticien de recherche"), "Scientifiques temporaires à charge du budget ordinaire"
(temporary posts, including the assistant posts that are usually PhD-track in the French
Community of Belgium) and "Scientifiques à charge des sources extérieures de financement"
(project-funded researchers). Each entry gives faculty or unit, title, a link and the deadline
("Echéance"). Kept: every entry whose title reads as doctoral (PhD, doctorant, thèse,
aspirant, FRIA, chercheur), plus every entry under the two temporary headings except postdocs,
permanent grades and support roles. That is a deliberate superset: the match with the person's
keywords decides.

Limits:
* Each advert link resolves to a PDF. The standard library cannot extract text from these
  PDFs (CID fonts with ToUnicode maps), so ``fetch_detail`` makes no request and fills ``text``
  with the listing context and the PDF link only. Matching on department or keywords in the
  advert body is therefore not possible for this source.
* The page says ULiège also advertises research posts on EURAXESS; many ULiège PhD posts
  (and faculty or lab pages such as HEC Liège or Montefiore) appear only there or on unit
  sites, which this adapter does not read.
* DNS: on 2026-11-30 www.uliege.be failed DNSSEC validation at Google Public DNS (SERVFAIL)
  while Cloudflare resolved it (139.165.240.47); a validating resolver will make this source fail.

Listing: 1 request per run.
"""
from __future__ import annotations

import html
import re

from ..common import Stub, fold, http_get, looks_like_phd, parse_date

NAME = "uliege_be"
DESCRIPTION = "ULiège scientific-posts page (uliege.be CMS): doctoral titles + temporary/externally funded scientific posts; adverts are PDFs"
INSTITUTIONS = ["University of Liège"]
EXPECT_NONEMPTY = False  # most days nothing on this page reads as a PhD post

LIST_URL = "https://www.uliege.be/cms/c_9131376/fr/travailler-a-l-uliege-postes-scientifiques"

_FR_PHD = re.compile(r"\b(doctorant\w*|doctorat|th[eè]se|aspirant\w*|fria|phd)\b")
_RESEARCHER = re.compile(r"\bchercheu\w*")
_TEMP_ROLE = re.compile(r"\b(assistant\w*|collaborat\w*|scientifique)\b")
_EXCLUDE = re.compile(r"post-?doc|\b1\s?er\s+assistant|premier assistant|logisticien|professeu|charg[ée]e? de cours|chef de travaux")
_TOKEN = re.compile(r"<h2[^>]*>(.*?)</h2>|<h4[^>]*>(.*?)</h4>|<li[^>]*>(.*?)</li>", re.S | re.I)


def _clean(fragment: str) -> str:
    # Inline tags (as in "1<sup>er</sup>") are removed without inserting a space.
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment or "")).replace("\xa0", " ").split())


def _location(unit: str) -> str:
    u = fold(unit)
    if "gembloux" in u:
        return "Gembloux (ULiège Gembloux Agro-Bio Tech)"
    if "arlon" in u:
        return "Arlon (ULiège Arlon Campus)"
    return "Liège (campus not stated in the listing)"


def list_posts() -> list[Stub]:
    page = http_get(LIST_URL)
    start = page.find('itemprop="text"')
    if start < 0:
        raise RuntimeError("ULiège scientific posts: content block not found; layout changed?")
    end = page.find('class="text-right"', start)
    region = page[start:end if end > 0 else None]

    section, unit = "", ""
    sections_seen = links_seen = 0
    stubs: list[Stub] = []
    for m in _TOKEN.finditer(region):
        if m.group(1) is not None:
            section = _clean(m.group(1))
            sections_seen += 1
            unit = ""
            continue
        if m.group(2) is not None:
            unit = _clean(m.group(2))
            continue
        item = m.group(3)
        link = re.search(r'<a\b[^>]*href="(https?://www\.uliege\.be/cms/(c_\d+)/[^"]*)"[^>]*>(.*?)</a>', item, re.S)
        if not link:
            continue
        links_seen += 1
        url, cid, title = link.group(1), link.group(2), _clean(link.group(3))
        after = _clean(item[link.end():])
        due = re.search(r"[ée]ch[ée]ance\s*:?\s*(.+)", after, re.I)
        deadline_text = due.group(1).strip() if due else after
        s = fold(section)
        temporary = "temporaire" in s or "exterieure" in s
        t = fold(title)
        doctoral = (looks_like_phd(title) or bool(_FR_PHD.search(t))) and not re.search(r"post-?doc", t)
        broad = bool(_RESEARCHER.search(t) or (temporary and _TEMP_ROLE.search(t))) and not _EXCLUDE.search(t)
        if not (doctoral or broad):
            continue
        stubs.append(Stub(
            source=NAME,
            source_id=cid,
            url=url,
            title=title,
            employer="University of Liège (ULiège)" + (f", {unit}" if unit else ""),
            location=_location(unit),
            deadline=parse_date(deadline_text),
            extra={"section": section, "unit": unit, "deadline_text": deadline_text,
                   "match": "doctoral title" if doctoral else "researcher, or temporary / externally funded scientific post (possible PhD track)"},
        ))
    if sections_seen and not links_seen:
        raise RuntimeError("ULiège scientific posts: headings but no links to posts; layout changed?")
    if sections_seen == 0:
        raise RuntimeError("ULiège scientific posts: no section headings found; layout changed?")
    return stubs


def fetch_detail(stub: Stub) -> Stub:
    """No request: the advert is a PDF whose text the standard library cannot extract."""
    lines = [
        stub.title,
        f"Section: {stub.extra.get('section', '')}",
        f"Faculty or unit: {stub.extra.get('unit', '')}",
        f"Échéance (deadline as listed): {stub.extra.get('deadline_text', '')}",
        f"[Advert text not extracted: ULiège publishes this advert as a PDF at {stub.url}]",
    ]
    stub.text = "\n".join(lines)
    return stub
