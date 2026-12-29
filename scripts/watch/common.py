"""What every reader of a job site uses, and the contract that a reader keeps (guides/write-a-reader.md).

Only the Python standard library is used, so the daily run on GitHub needs no installation.

The contract of a reader
------------------------
Each module in ``scripts/watch/sources/`` defines:

    NAME: str                      # stable short id, e.g. "nav_no"
    DESCRIPTION: str               # one line: which site it reads, and which universities
    INSTITUTIONS: list[str]        # institutions it covers, e.g. ["NTNU", "NHH"]
    EXPECT_NONEMPTY: bool          # True if an empty listing almost certainly means breakage

  and, only when they are needed:

    LOOSE_PHD_FILTER = True        # the list holds other posts too: the watch keeps those whose title or text reads as a PhD post
    MONTH_FIRST_DATES = True       # the site writes 02/01/2027 for 1 February
    LAST_RUN_NOTES: list[str]      # set by list_posts: remarks for the log, such as "26 posts announced, 19 listed"

    def list_posts() -> list[Stub]
        Return currently open PhD-level posts (or a superset the engine filters).
        Must not fetch detail pages; keep it to a few listing requests.

    def fetch_detail(stub: Stub) -> Stub
        Return the stub completed with ``text`` (plain text of the advert) and,
        when found, ``deadline`` (ISO date). Called only for posts not seen before.

Raise an exception on any fetch or parse failure; the engine records it as a source
failure rather than as "no posts". Never return fabricated or placeholder posts.
"""
from __future__ import annotations

import gzip
import html
import json
import os
import re
import ssl
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date

USER_AGENT = "Mozilla/5.0 (compatible; phd-search-base/1.0; private job search)"
TIMEOUT = 40


def _ssl_context() -> ssl.SSLContext:
    """Default context; on a python.org macOS build without its certificate bundle installed,
    fall back to the system bundle so local test runs work (GitHub's runners need no fallback)."""
    ctx = ssl.create_default_context()
    try:  # adds roots that some local bundles lack (HARICA, used by univie.ac.at, vub.be, aalto.fi)
        import certifi
        ctx.load_verify_locations(certifi.where())
    except ImportError:
        if not ctx.cert_store_stats().get("x509_ca") and os.path.exists("/etc/ssl/cert.pem"):
            ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


SSL_CONTEXT = _ssl_context()


@dataclass
class Stub:
    source: str              # adapter NAME
    source_id: str           # stable id unique within the source (advert id or canonical URL)
    url: str                 # public advert URL
    title: str
    employer: str = ""       # institution / department as shown
    location: str = ""       # city or address text as shown
    deadline: str | None = None   # ISO date YYYY-MM-DD when known
    text: str = ""           # plain text of the advert (filled by fetch_detail)
    extra: dict = field(default_factory=dict)  # anything else useful (department, published date)

    def to_dict(self) -> dict:
        return asdict(self)


def _wait(exc: Exception, attempt: int) -> float:
    """Seconds before the next try. A site that says "too many requests" gets the time that it asks for, up to a minute."""
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
        asked = str((exc.headers or {}).get("Retry-After") or "")
        return min(int(asked), 60) if asked.isdigit() else 20 * (attempt + 1)
    return 2 * (attempt + 1)


def http_get(url: str, *, headers: dict | None = None, retries: int = 2, timeout: int = TIMEOUT,
             data: bytes | None = None, method: str | None = None) -> str:
    """GET (or POST when data is given) and return decoded text. Raises on failure."""
    hdrs = {"User-Agent": USER_AGENT, "Accept-Language": "en,nb;q=0.8,de;q=0.6,nl;q=0.5", "Accept-Encoding": "gzip"}
    hdrs.update(headers or {})
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs, data=data, method=method)
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CONTEXT) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404, 410):
                break
            if attempt < retries:
                time.sleep(_wait(exc, attempt))
    raise RuntimeError(f"GET failed for {url}: {last}")


def http_json(url: str, **kwargs):
    return json.loads(http_get(url, headers={"Accept": "application/json", **kwargs.pop("headers", {})}, **kwargs))


_BLOCK = re.compile(r"</?(p|div|li|ul|ol|h[1-6]|br|tr|td|th|section|article|header|footer|table)\b[^>]*>", re.I)


def html_to_text(markup: str) -> str:
    """Strip scripts, styles and tags; keep line breaks at block elements."""
    markup = re.sub(r"<(script|style|noscript|svg|path)\b[^>]*>.*?</\1>", " ", markup, flags=re.S | re.I)
    markup = re.sub(r"<!--.*?-->", " ", markup, flags=re.S)
    markup = _BLOCK.sub("\n", markup)
    markup = re.sub(r"<[^>]+>", " ", markup)
    text = html.unescape(markup)
    text = re.sub(r"[ \t\r\f\v ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def fold(text: str) -> str:
    """Lower-case and strip accents, for matching (Müller -> muller, Kovačić -> kovacic)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().replace("ø", "o").replace("æ", "ae").replace("ß", "ss").replace("ł", "l").replace("ı", "i").replace("đ", "d")


_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
_MONTHS.update({k[:3]: v for k, v in list(_MONTHS.items())})
_MONTHS.update({  # Norwegian, Danish, Swedish, Dutch, German, French month names
    "januar": 1, "februar": 2, "mars": 3, "marts": 3, "april": 4, "mai": 5, "maj": 5, "juni": 6, "juli": 7,
    "august": 8, "augusti": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12, "december": 12,
    "januari": 1, "februari": 2, "maart": 3, "mei": 5, "augustus": 8, "jänner": 1, "januar": 1, "märz": 3, "maerz": 3,
    "dezember": 12, "janvier": 1, "fevrier": 2, "février": 2, "avril": 4, "juin": 6, "juillet": 7, "aout": 8, "août": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12, "décembre": 12, "okt": 10, "sept": 9, "dec": 12, "des": 12,
})


def parse_date(text: str, *, today: date | None = None, month_first: bool = False) -> str | None:
    """Parse common date formats (ISO, 15.01.2027, 15/01/2027, 15 January 2027, January 15, 2027,
    'fredag 15. januar' without a year). Returns ISO or None. A date without a year is placed in
    the next 12 months from today. With month_first, 02/01/2027 is 1 February. A number above 12 is always the day."""
    if not text:
        return None
    t = fold(text)
    today = today or date.today()
    m = re.search(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b", t)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d\d)\b", t)
    if m:
        day, month = (int(m[2]), int(m[1])) if (month_first or int(m[2]) > 12) and int(m[1]) <= 12 else (int(m[1]), int(m[2]))
        return _iso(int(m[3]), month, day)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th|er)?\.?\s+(?:of\s+)?([a-zé]+)\.?,?\s+(20\d\d)\b", t)
    if m and m[2] in _MONTHS_FOLDED:
        return _iso(int(m[3]), _MONTHS_FOLDED[m[2]], int(m[1]))
    m = re.search(r"\b([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", t)
    if m and m[1] in _MONTHS_FOLDED:
        return _iso(int(m[3]), _MONTHS_FOLDED[m[1]], int(m[2]))
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th|er)?\.?\s+(?:of\s+)?([a-zé]+)\b", t)
    if m and m[2] in _MONTHS_FOLDED:
        year = today.year
        iso = _iso(year, _MONTHS_FOLDED[m[2]], int(m[1]))
        if iso and iso < today.isoformat():
            iso = _iso(year + 1, _MONTHS_FOLDED[m[2]], int(m[1]))
        return iso
    return None


def _iso(y: int, mo: int, d: int) -> str | None:
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


# ---------------------------------------------------------------- expected start date
#
# Adverts state the start in free text ("Preferred starting date: 1 April 2027", "The starting date is
# by agreement, preferably before March 1, 2027", "Start date: as soon as possible"). extract_start()
# keeps only what the advert says: a sentence must name the start and give a value after it. Anything
# else is "not stated", never a guess. Traps it skips, all seen in real adverts: "state your earliest
# possible starting date" in the application instructions, "applications will be reviewed starting
# 8 January", "we will start reviewing candidates immediately", "the salary starts at", and "within
# three months of your contract start date".
# The blocking words are checked only in the clause just before the label, so "invites applications for
# a PhD position starting on 1 April 2027" still gives a start. A label at the end of its line, such as
# "Entry date:" on JKU or "Offer Starting Date:" on EURAXESS, takes its value from the next line.
# "..., starting in January 2027" after a comma is a weak label: every word of the sentence before it counts as its clause,
# because "we review applications every week, starting 8 January 2027" is about the applications.
# Raise START_READER whenever a change here can give another start for the same advert. The watch then reads the start of
# every open post once more, so that old mistakes do not stay.

START_READER = 2

_MONTHS_FOLDED = {fold(k): v for k, v in _MONTHS.items()}
_MONTH_ALT = "|".join(sorted(_MONTHS_FOLDED, key=len, reverse=True))
_NOT_SELECTION = r"(?!\s+(?:interview|review|screen|select|assess|evaluat))"  # "we will start reviewing candidates"
_JOB = r"(?:positions?|jobs?|vacanc(?:y|ies)|employment|appointments?|contracts?|phds?|candidates?|you)"
_WEAK_LABEL = r"(?:,\s*starting|\band\s+(?:will\s+)?starts?)\b(?=\s+(?:preferabl[ey]|ideally|in|on|from|as|by|between|around|no\s+later|\d))"
_START_LABEL = re.compile(
    rf"(?P<weak>{_WEAK_LABEL})|"
    r"start(?:ing)?\s*(?:date|time)|date\s+of\s+(?:start|entry|commencement|employment)|commencement\s+date|\bentry\s+date\b|"
    rf"\b{_JOB}\b[^.;:\n]{{0,40}}?"
    rf"\b(?:start|starts|starting|begin|begins|commence|commences|commencing)\b(?!\s+(?:at|with)\b){_NOT_SELECTION}|"
    rf"\b(?:to|will|can|could|should|would)\s+(?:start|begin|commence)\b{_NOT_SELECTION}|"
    r"^\W*starting\b(?!\s+(?:salary|point))|\bcommencing\b|"
    r"^\W*start\b(?=\s*:)|\b(?:expected|anticipated|planned|preferred|tentative|intended|envisaged|estimated|earliest)\s+start\b(?!\s*(?:date|time))|"
    rf"\b{_JOB}\s+(?:is|are|will\s+be)\s+available\b(?=\s+(?:from|as|in|immediately|starting)\b)|"
    r"\bvoraussichtlich\s+ab\b|"
    r"^\W*ab(?:\s+dem)?(?=\s+\d)|"  # German "Ab 01.01.2027 befristet ..." at the start of a line
    r"\boppstart|\btiltredelse|\btiltraedelse|\btilltrade\w*|\bstartdatum|\bingangsdatum|\baanvangsdatum|"
    r"\bbesetzung\s+ab\b|\bdienstantritt|\barbeitsbeginn|\beintritt\w*|\bbeginn\b|\bentree\s+en\s+fonction|\bdate\s+de\s+debut")
# Words just before the label, or inside it, that show the sentence is about something other than the job's start.
_START_NOT = re.compile(r"\b(applications?|apply|review\w*|screen\w*|interview\w*|salary|salaries|degree|admission|admitted|"
                        r"motivation|letter|profile|constraints?|seminar|deadline|grant|evaluations?|selection|assessments?|bewerbung\w*)\b")
_OTHER_START = re.compile(r"\b(projects?|courses?|semester|workshops?|lectures?|schools?)\b")  # things that start too, before a weak label
# The clause just before a label starts after the last of these. "for" ends "invites applications for".
# "and" is no break: "submit your application and state your preferred start date (e.g. 1 March)" gives no start.
_CLAUSE_BREAK = re.compile(r"[,;:()]|\bfor\b")
_D, _M = r"(\d{1,2})(?:st|nd|rd|th)?", rf"({_MONTH_ALT})\.?"
_Y = r"(20\d\d)(?!\d)"  # no word end after it, because some adverts write "28 January 2027or as agreed"
_TO = r"(?:\s*[-\u2013\u2014/]\s*|\s+(?:to|and|or)\s+)"
_START_VALUES = [  # (kind, pattern), most specific first; overlapping later matches are dropped
    ("date_ymd", re.compile(rf"\b{_Y}-(\d{{1,2}})-(\d{{1,2}})\b")),
    ("date_dmy", re.compile(rf"\b(\d{{1,2}})([./])(\d{{1,2}})\2{_Y}")),  # D/M/Y, or M/D/Y on month-first sites
    ("dates", re.compile(rf"(?<=\bbetween )(?:the )?{_D}\.?\s+(?:of\s+)?{_M}{_TO}(?:the )?{_D}\.?\s+(?:of\s+)?{_M},?\s+{_Y}")),
    ("date_dMy", re.compile(rf"\b{_D}(?:\.?\s+(?:of\s+)?|-){_M}(?:,?\s+|-){_Y}")),
    ("date_Mdy", re.compile(rf"\b{_M}\s+{_D},?\s+{_Y}")),
    ("season", re.compile(rf"\b(?:(early|late|mid)[- ]?\s*)?(spring|summer|fall|autumn|winter)\s+(?:of\s+)?{_Y}")),
    ("months", re.compile(rf"\b{_M}({_TO}){_M},?\s+(?:of\s+)?{_Y}")),
    ("month", re.compile(rf"\b{_M},?\s+(?:of\s+)?{_Y}")),
    ("part", re.compile(rf"\b(early|late|mid|beginning of|start of|end of)[- ]?\s*{_Y}")),
    ("quarter", re.compile(rf"\bq([1-4])\s+{_Y}")),
    ("year", re.compile(rf"\b(?:in|during)\s+{_Y}")),
    ("month_only", re.compile(rf"\b(?:in|from|on|by)\s+{_M}(?!\s*,?\s*\d)\b")),
    ("asap", re.compile(r"\b(?:as soon as possible|asap|immediately|snarest|snarast|hurtigst muligt|so bald wie moglich|"
                        r"ehestmoglich|ab sofort|des que possible|zo snel mogelijk|zo spoedig mogelijk|per direct)\b")),
    ("agreement", re.compile(r"\b(?:(?:by|upon|on|after|according\s+to)\s+(?:mutual\s+)?(?:agreement|arrangement)|"
                             r"as\s+(?:mutually\s+)?agreed|(?:to|will|shall|can)\s+be\s+(?:mutually\s+)?agreed|"
                             r"negotiable|etter avtale|efter aftale|enligt overenskommelse|nach vereinbarung|"
                             r"in overleg|a convenir)\b")),
    ("flexible", re.compile(r"\b(?:flexible|fleksibel|flexibel)\b")),
]


def _start_part(kind: str, m: re.Match, month_first: bool = False) -> dict | None:
    g = m.groups()
    if kind == "date_ymd":
        iso = _iso(int(g[0]), int(g[1]), int(g[2]))
    elif kind == "date_dmy":
        day, month = int(g[0]), int(g[2])
        if (g[1] == "/" and month_first and day <= 12) or day <= 12 < month:
            day, month = month, day
        iso = _iso(int(g[3]), month, day)
    elif kind == "date_dMy":
        iso = _iso(int(g[2]), _MONTHS_FOLDED[g[1]], int(g[0]))
    elif kind == "date_Mdy":
        iso = _iso(int(g[2]), _MONTHS_FOLDED[g[0]], int(g[1]))
    else:
        iso = None
    if kind.startswith("date_"):
        return {"kind": "date", "date": iso} if iso else None
    if kind == "month":
        return {"kind": "month", "month": _MONTHS_FOLDED[g[0]], "year": int(g[1])}
    if kind == "month_only":
        return {"kind": "month_only", "month": _MONTHS_FOLDED[g[0]]}
    if kind == "season":
        return {"kind": "season", "season": "autumn" if g[1] == "fall" else g[1], "part": g[0], "year": int(g[2])}
    if kind == "part":
        part = {"beginning of": "early", "start of": "early", "end of": "late"}.get(g[0], g[0])
        return {"kind": "part", "part": part, "year": int(g[1])}
    if kind == "quarter":
        return {"kind": "quarter", "quarter": int(g[0]), "year": int(g[1])}
    if kind == "year":
        return {"kind": "year", "year": int(g[0])}
    return {"kind": kind}


def _start_pair(kind: str, m: re.Match) -> list[dict]:
    """The two ends of "January or February 2027", "February \u2013 March 2027" or "between 1 April and 1 May 2027". Only the
    second one names the year, so an end that comes later in the calendar belongs to the year before."""
    g = m.groups()
    if kind == "months":
        first, second, year = _MONTHS_FOLDED[g[0]], _MONTHS_FOLDED[g[2]], int(g[3])
        return [{"kind": "month", "month": first, "year": year - (first > second)},
                {"kind": "month", "month": second, "year": year, "join": "or" if g[1].strip() == "or" else "to"}]
    first, second, year = _MONTHS_FOLDED[g[1]], _MONTHS_FOLDED[g[3]], int(g[4])
    ends = [_iso(year - (first > second), first, int(g[0])), _iso(year, second, int(g[2]))]
    return [{"kind": "date", "date": ends[0]}, {"kind": "date", "date": ends[1], "join": "to"}] if all(ends) else []


def _start_values(rest: str, month_first: bool = False) -> list[dict]:
    """The start values in the part of a sentence after its start label, in order, with modifiers."""
    found: list[tuple[int, int, list[dict]]] = []
    for kind, pattern in _START_VALUES:
        for m in pattern.finditer(rest):
            if any(m.start() < e and s < m.end() for s, e, _ in found):
                continue
            values = _start_pair(kind, m) if kind in ("dates", "months") else [_start_part(kind, m, month_first)]
            if values and all(v and (v.get("year") or 2020) >= 2020 and (v.get("date") or "2020") >= "2020" for v in values):
                found.append((m.start(), m.end(), values))
    found.sort(key=lambda f: f[0])
    parts, prev_end = [], 0
    for s, e, (part, *more) in found:
        gap = rest[prev_end:s]
        if parts and re.search(r"\b(or|eller|oder|ou)\b", gap):
            part["join"] = "or"
        elif len(parts) == 1 and re.fullmatch(r"\s*and\s+(?:the\s+)?", gap) and re.search(r"\bbetween\s+(?:the\s+)?$", rest[:found[0][0]]):
            part["join"] = "to"  # "between 1 April 2027 and 1 May 2027"
        if re.search(r"\b(preferabl[ey]|ideally|preferred)\b", gap):
            part["preferably"] = True
        if re.search(r"\b(before|prior to)\W*$", gap):
            part["bound"] = "before"
        elif re.search(r"\b(no later than|not later than|at the latest by|latest by|latest|by)\W*$", gap):
            part["bound"] = "latest"
        parts += [part, *more]
        prev_end = e
    return parts


def extract_start(text: str, *, month_first: bool = False) -> dict | None:
    """The expected start as the advert states it: {"parts": [...], "quote": sentence}, or None.
    month_first: the site writes slash dates as MM/DD/YYYY (a source sets MONTH_FIRST_DATES = True)."""
    lines = (text or "").split("\n")
    for n, line in enumerate(lines):
        sentences = re.split(r"(?<=[.!?;])\s+", line)
        for k, sentence in enumerate(sentences):
            folded = fold(sentence)
            pos = 0
            while label := _START_LABEL.search(folded, pos):
                pos = label.start() + 1  # a rejected label may hide a shorter one inside it
                before = folded[:label.start()]
                clause = before if label["weak"] else _CLAUSE_BREAK.split(before)[-1]
                if _START_NOT.search(clause + label.group(0)) or (label["weak"] and _OTHER_START.search(before)):
                    continue
                rest, quote = folded[label.end():label.end() + 160], sentence.strip()
                if not rest.strip(" \t:.-") and k == len(sentences) - 1:  # "Entry date:" with the value on the next line
                    after = next((x for x in lines[n + 1:] if x.strip()), "")
                    rest, quote = fold(after)[:160], f"{quote} {after.strip()}"
                parts = _start_values(rest, month_first)
                if parts:
                    return {"parts": parts, "quote": quote[:240]}
    return None


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def show_date(iso: str | None) -> str:
    """2027-01-15 -> 15 January 2027. Returns the input unchanged when it is not an ISO date."""
    try:
        d = date.fromisoformat(iso or "")
    except ValueError:
        return iso or ""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def _same_year_follows(parts: list[dict], n: int) -> bool:
    """True when part n and the next one are the two ends of a range or a choice in the same year."""
    if n + 1 >= len(parts) or parts[n]["kind"] not in ("date", "month") or parts[n + 1]["kind"] != parts[n]["kind"]:
        return False
    year = lambda p: str(p.get("date") or p["year"])[:4]
    return parts[n + 1].get("join") in ("to", "or") and year(parts[n]) == year(parts[n + 1])


def show_start(start: dict | None) -> str:
    """The start that extract_start read, as text, e.g. "by agreement, preferably before 1 March 2027"."""
    if not start or not start.get("parts"):
        return ""
    out = []
    for n, p in enumerate(start["parts"]):
        kind = p["kind"]
        if kind == "date":
            s = show_date(p["date"])
        elif kind == "month":
            s = f"{MONTHS[p['month'] - 1]} {p['year']}"
        elif kind == "month_only":
            s = MONTHS[p["month"] - 1]
        elif kind == "season":
            s = (f"{p['part']} " if p.get("part") else "") + f"{p['season']} {p['year']}"
        elif kind == "part":
            s = f"{p['part']} {p['year']}"
        elif kind == "quarter":
            s = f"quarter {p['quarter']} of {p['year']}"
        elif kind == "year":
            s = f"in {p['year']}"
        else:
            s = {"asap": "as soon as possible", "agreement": "by agreement", "flexible": "flexible"}[kind]
        if _same_year_follows(start["parts"], n):  # "February – March 2027" names the year once
            s = s.rpartition(" ")[0]
        if p.get("bound") == "before":
            s = f"before {s}"
        elif p.get("bound") == "latest":
            s = f"no later than {s}"
        if p.get("preferably"):
            s = f"preferably {s}"
        if out:
            out.append({"or": " or ", "to": " – "}.get(p.get("join"), ", "))
        out.append(s)
    return "".join(out)


PHD_WORDS = re.compile(
    r"\b(ph\.?\s?d|d\.?phil|studentship|(?:offre|sujet|projet) de these|these (?:cifre|en|sur)\b|(?<!post-)(?<!post )doctoral|doctorate|stipendiat|doktorand|doktorgrad|promovend|promotie|"
    r"doctoraat\w*|\w*bursaal|doctorat\b|doctorant|doctorandus|"
    r"pre[- ]?doc|prae[- ]?doc|praedoc|predoctoral|doctorant|these de doctorat|thesis\b.*doctor|early[- ]stage researcher|"
    r"wissenschaftliche[rn]? mitarbeiter.{0,20}(prae|pre)|universitatsassistent.{0,20}(prae|pre)|"
    r"assistent.{0,10}prae ?doc|first stage researcher|r1\b|"
    # German. "Promotion" alone also means an advert for a product, or a doctorate that somebody must have already.
    r"promovieren\b|promovierende|promotions(stelle|student|vorhaben|projekt|stipendi)\w*|zur promotion\b|doktorats?(stelle|student)\w*|"
    r"doctorand[oa]s?|(?<!post-)(?<!pos-)doctorado|tesis doctoral|"                               # Spanish
    r"(?<!post-)dottorat[oi]|dottorand[oaie]|"                                                    # Italian
    r"(?<!pos-)doutoramento|(?<!pos-)doutorado|doutorand[oa]s?|"                             # Portuguese
    r"doktorant\w*|(?<!post-)doktorsk\w*|"                                                        # Polish, Czech, Slovak
    r"vaitoskirja\w*|tohtorikoulutettava\w*|tohtoriopiskelija\w*|"                               # Finnish
    r"doktora ogrenci\w*)", re.I)                                                                # Turkish


def looks_like_phd(title: str, text: str = "") -> bool:
    """True when the title (or, failing that, the first part of the text) reads as a PhD-level post."""
    if PHD_WORDS.search(fold(title)):
        return True
    head = fold(text[:1500])
    return bool(PHD_WORDS.search(head)) and not re.search(r"\b(postdoc|post-doc|postdoctoral|professor|lecturer)\b", fold(title))
