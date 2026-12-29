"""University of Valencia (UV): the calls for PhD contracts of its research projects.

The human resources office lists every call for "investigador/a en formación" (a person with a PhD contract) on two pages:

  .../convocatorias/investigador-formacion-1285931506678.html   contracts of all kinds of projects
  .../convocatorias/fpi-1285937983159.html                      contracts of the state projects (the former FPI)

Both pages keep old calls, so each entry has a state ("Estado"). Only "Presentación de solicitudes" is open. On
29 December 2026 the pages held 39 and 32 calls, and 2 of them were open. Most state contracts come in one large call at
the end of September, and people have only 10 working days to apply.

The page of a call gives the project, its leader and the days for applications, in Catalan or Spanish ("Del 23 de desembre
de 2026 fins al 8 de gener de 2027"). It names no department. The requirements are in a PDF, which the standard library
cannot read, so the text holds only what the page says and the link of the English PDF.

Requests: 2 for the lists, and 1 for each new open call.
"""
from __future__ import annotations

import html
import re
import time

from ..common import Stub, fold, html_to_text, http_get

NAME = "uv_es"
DESCRIPTION = "University of Valencia: calls for PhD contracts of research projects (two lists of the human resources office)"
INSTITUTIONS = ["University of Valencia"]
EXPECT_NONEMPTY = False  # between two rounds of calls, nothing may be open

BASE = "https://www.uv.es/uvweb/servicio-recursos-humanos-pas/es/gestion-personal-investigacion/convocatorias/"
LISTS = (BASE + "investigador-formacion-1285931506678.html", BASE + "fpi-1285937983159.html")
OPEN = "presentacion de solicitudes"
STATES = {OPEN, "pendiente de resolucion", "resultados y propuesta", "resolucion"}

_ENTRY = re.compile(r'<div class="text grande">\s*<a href="([^"]+)">([^<]*)</a>(.*?)</div>', re.S)
_MONTHS = {name: n for n, names in enumerate((
    "gener enero", "febrer febrero", "marc marzo", "abril", "maig mayo", "juny junio", "juliol julio", "agost agosto",
    "setembre septiembre", "octubre", "novembre noviembre", "desembre diciembre"), 1) for name in names.split()}
_DATE = re.compile(r"(\d{1,2})\s+(?:de\s+|d['’]\s*)([a-z]+)\s+(?:de|del)\s+(20\d\d)")


def _clean(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _last_date(words: str) -> str | None:
    """The last date in the text, because a period ends with its deadline."""
    found = [(int(y), _MONTHS[m], int(d)) for d, m, y in _DATE.findall(fold(words)) if m in _MONTHS]
    return "{:04d}-{:02d}-{:02d}".format(*found[-1]) if found else None


def _entries(page: str, url: str) -> list[tuple[str, str, str, str]]:
    """Link, code, project and state of every call on one page."""
    entries = []
    for link, code, rest in _ENTRY.findall(page):
        words = _clean(rest)
        found = re.search(r"Proyecto:\s*(.+?)\s*Estado:\s*(.+)$", words)
        if not found:
            raise RuntimeError(f"University of Valencia: the call {code} has no project or no state; the page changed ({url})")
        entries.append((html.unescape(link), code.strip(), found[1], fold(found[2]).strip(" .")))
    if not entries:
        raise RuntimeError(f"University of Valencia: no calls on the page; it changed ({url})")
    unknown = {e[3] for e in entries} - STATES
    if unknown:  # a new word for "open" would hide every new call
        raise RuntimeError(f"University of Valencia: unknown state {sorted(unknown)} ({url})")
    return entries


def _title(project: str, code: str) -> str:
    """The project without quotation marks and codes, such as "PhD contract: Marine litter in the western Mediterranean"."""
    name = re.sub(rf"\(?\b{re.escape(code)}\b\)?", " ", project, flags=re.I)
    name = re.sub(r"\((?:PID|CIPROM|CIDEXG|CNS|TED|CIAICO|CIGE)[^)]*\)", " ", name)
    return "PhD contract: " + " ".join(name.replace("«", " ").replace("»", " ").split()).strip(" .,")


def list_posts() -> list[Stub]:
    stubs: dict[str, Stub] = {}
    for n, url in enumerate(LISTS):
        if n:
            time.sleep(1)
        for link, code, project, state in _entries(http_get(url), url):
            if state == OPEN:
                stubs.setdefault(code, Stub(source=NAME, source_id=code, url=link, title=_title(project, code),
                                            employer="University of Valencia (Universitat de València)", location="Valencia"))
    return list(stubs.values())


def fetch_detail(stub: Stub) -> Stub:
    page = http_get(stub.url)
    start = page.find('<div class="convocatoria">')
    end = page.find('<div id="footer">', start)
    if start < 0 or end < 0:
        raise RuntimeError(f"University of Valencia: {stub.source_id} has no block with the call; the page changed")
    block = page[start:end]
    period = re.search(r"Plazo de presentaci[^:]*:\s*([^<]+)", block)
    if not period:
        raise RuntimeError(f"University of Valencia: {stub.source_id} gives no days for applications; the page changed")
    stub.deadline = _last_date(html.unescape(period[1])) or stub.deadline
    pdf = re.search(r'href="([^"]+)"[^>]*>\s*ENGLISH INFORMATION', block, re.I)
    stub.text = "\n".join(["PhD contract (investigador/a en formación) in a research project of the University of Valencia", stub.title,
                           html_to_text(block)] + ([f"English information (PDF): {html.unescape(pdf[1])}"] if pdf else []))
    return stub
