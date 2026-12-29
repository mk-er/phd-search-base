"""Build the watch list from the watched regions, and match adverts against it.

Match levels (1 is strongest):
  1  the advert names a professor who fits the person (data/professors/, grade 3 or better);
  2  the advert is at a university of a watched region and names a department that fits the person;
  3  the advert is in a watched region, and its text holds enough of the person's keywords;
  4  a deep search found the post (data/posts/search-finds.json). match_post never gives this level.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import repo_paths
from data_files import read_json, read_records

from .common import fold

LEVEL_NAMES = {1: "names a professor who fits", 2: "in a department that fits", 3: "the topic fits, in a watched region",
               4: "found by a deep search"}
PROFESSOR_FITS_FROM = 3  # the lowest grade with which a professor's name is watched


def _norm(text: str) -> str:
    text = fold(text).replace("&", " and ")
    return re.sub(r"\s+", " ", text)


def has_alias(alias: str, raw: str, normed: str) -> bool:
    """Short all-caps aliases (IØT, DTU, SBE) match case-sensitively as whole words in the raw text;
    everything else matches accent- and case-insensitively as whole words."""
    if len(alias) <= 5 and alias.upper() == alias:
        return re.search(r"(?<![\w/])" + re.escape(alias) + r"(?![\w/])", raw) is not None
    return re.search(r"(?<!\w)" + re.escape(_norm(alias)) + r"(?!\w)", normed) is not None


def has_topic(word: str, raw: str, normed: str) -> bool:
    """Like has_alias, and the last word may stand in the singular or the plural: "mobile robots" also finds "mobile
    robot", and "battery" finds "batteries". A hyphen, a space and nothing are the same: "cryo-EM", "cryo EM", "cryoEM"."""
    if len(word) <= 5 and word.upper() == word:
        return has_alias(word, raw, normed)
    stem, ending = _norm(word), "(?:e?s)?"
    if re.search(r"(?:[^aeiou]y|ies)$", stem):
        stem, ending = re.sub(r"(?:y|ies)$", "", stem), "(?:y|ies)"
    elif len(stem) > 3 and re.search(r"[^s]s$", stem):
        stem = stem[:-1]
    stem = r"[\s-]?".join(map(re.escape, re.split(r"[\s-]+", stem)))
    return re.search(r"(?<!\w)" + stem + ending + r"(?!\w)", normed) is not None


_TITLES = re.compile(r"\b(?:(?:univ|assoc|asst|assistant|associate|apl)\.?[- ]+)?prof(?:essor\b|\b\.?)|\bdr\b\.?(?:[- ]*(?:rer|nat|phil|ing|habil|med|techn|sc)\.)*|"
                     r"\bph\.? ?d\b\.?|\b[mb]\.? ?sc\b\.?|\bdipl\.?-ing\b\.?|\bpriv\.?-doz\b\.?|\b(?:ir|mr|drs|pd)\.(?=\W|$)|\bpd\b(?= *(?:dr|prof))", re.I)


def single_names(name: str) -> list[str]:
    """The people in the name of a record, because "Ada Lovelace and Mary Somerville" never stands like that in an advert."""
    if ";" in name:
        return [one for part in name.split(";") if part.strip() for one in single_names(part)]
    name = " ".join(_TITLES.sub(" ", name).split()).strip(" ,") or name
    if re.fullmatch(r"[^,&/]+, *[^\s,&/]+(?: [A-Z]\.)*", name):  # "Lovelace, Ada B."
        name = " ".join(reversed(re.split(r", *", name)))
    parts = [part.strip() for part in re.split(r"\s+(?:and|und|et|og|och|en)\s+|[&,;/]", name)]
    return [part for part in parts if len(part.split()) > 1] or [name]


def name_variants(full: str, short: bool = True) -> list[str]:
    """'Anna B. de Vries' -> full forms ['anna b. de vries', 'anna de vries'] and, with short=True, also
    initial forms ['a. de vries', 'a.de vries']."""
    full = re.sub(r"\s*\(.*?\)", "", full).strip()
    tokens = full.split()
    if len(tokens) < 2:
        return [_norm(full)]
    first = tokens[0]
    rest = [t for t in tokens[1:] if not re.fullmatch(r"[A-Z]\.?", t)]
    last = " ".join(rest) if rest else tokens[-1]
    out = {full, f"{first} {last}"}
    if short:  # initial forms only; "Prof. Thomas" also matches people whose first name is Thomas
        out |= {f"{first[0]}. {last}", f"{first[0]}.{last}"}
    return sorted({_norm(v) for v in out})


def _names(norm_text: str, variants: list[str]) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", norm_text) for v in variants)


@dataclass
class University:
    name: str
    aliases: list[str]
    cities: list[str]
    departments: dict  # person -> names of departments
    readers: list[str]


@dataclass
class Region:
    id: str
    name: str
    cities: list[str]
    universities: list[University]
    professors: dict = field(default_factory=dict)  # person -> names
    out_of_reach: list[str] = field(default_factory=list)  # other places of these universities, too far from here


@dataclass
class WatchList:
    regions: list[Region]
    keywords: dict  # person -> {"core": [...], "support": [...]}
    threshold: int
    warnings: list[str]

    @property
    def people(self) -> list[str]:
        return list(self.keywords)

    @property
    def readers(self) -> list[str]:
        return list(dict.fromkeys(name for r in self.regions for u in r.universities for name in u.readers))

    def universities_of(self, employer: str | None) -> set[str]:
        """The watched universities that an employer's name stands for."""
        raw = employer or ""
        norm = _norm(raw)
        return {u.name for r in self.regions for u in r.universities if any(has_alias(x, raw, norm) for x in u.aliases)} if raw.strip() else set()

    @property
    def fingerprint(self) -> str:
        """Changes when a region, a university, a professor or a keyword changes. The watch then reads the open adverts again."""
        parts = [[r.id, r.cities, r.out_of_reach, [vars(u) for u in r.universities], {p: sorted(names) for p, names in r.professors.items()}] for r in self.regions] + [self.keywords, self.threshold]
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def watched_departments(university: dict) -> dict:
    """The departments from which every PhD post goes into the table of a person. A narrower list in "every_post_from"
    replaces "departments", which may be broad because the life page shows it. An empty list means none."""
    return {**(university.get("departments") or {}), **(university.get("every_post_from") or {})}


def load_watchlist(root: Path) -> WatchList:
    """The watched regions. A damaged file is left out with a warning, so that it does not stop the others."""
    settings = read_json(root / repo_paths.SETTINGS) or {}
    people = settings.get("people") or {}
    warnings, regions = [], []
    for name, record in read_records(root / repo_paths.REGIONS, warnings).items():
        if record.get("status") != "watched":
            continue
        universities = [University(u["name"], list(dict.fromkeys([u["name"], *(u.get("aliases") or [])])), u.get("cities") or [], watched_departments(u), u.get("readers") or [])
                        for u in record.get("universities") or [] if u.get("name")]
        warnings += [f"{name}: no reader for {u.name}, so its posts are not watched" for u in universities if not u.readers]
        far = {_norm(place) for place in record.get("out_of_reach") or []}  # wins over the cities of a university
        cities = list(dict.fromkeys([*(record.get("cities") or []), *(c for u in universities for c in u.cities if _norm(c) not in far)]))
        regions.append(Region(name, record["name"], cities, universities, {p: [] for p in people}, record.get("out_of_reach") or []))
    by_id = {r.id: r for r in regions}
    for record in read_records(root / repo_paths.PROFESSORS, warnings, ("name", "region", "fit")).values():
        for person, fit in record["fit"].items():
            if record["region"] in by_id and person in people and isinstance(fit, dict) and (fit.get("grade") or 0) >= PROFESSOR_FITS_FROM:
                by_id[record["region"]].professors[person] += single_names(record["name"])
    return WatchList(regions, {p: person.get("keywords") or {} for p, person in people.items()}, settings.get("keyword_threshold", 4), warnings)


def keyword_score(title: str, text: str, kw: dict) -> tuple[int, list[str]]:
    """The points of an advert, and the words that gave them. Short words in capitals, such as OR, count only in capitals."""
    nt, nx = _norm(title), _norm(text)
    score, hits, core_hit = 0, [], False
    for weight, words in ((2, kw.get("core", [])), (1, kw.get("support", []))):
        for word in words:
            if has_topic(word, title, nt):
                score += 2 * weight
            elif has_topic(word, text, nx):
                score += weight
            else:
                continue
            hits.append(word)
            core_hit = core_hit or weight == 2
    return (score if core_hit else 0), hits


def match_post(post: dict, watch: WatchList) -> dict:
    """Return {person: [{region, level, reason}, ...]} for a complete advert.

    When a university of the region gives a place that the region does not name, the post counts, and the match says
    "unknown_place". It may be the same city in another language, a suburb, or a campus far away. It is better to
    ask once than to lose every post of that university (see "cities" and "out_of_reach" in guides/data-files.md)."""
    raw_all = " \n ".join([post.get("title") or "", post.get("employer") or "", post.get("location") or "", post.get("text") or ""])
    norm_all = _norm(raw_all)
    # The city is read from the location field. Employer names often contain a city ("KU Leuven", "TU Delft") even for
    # posts on another campus, so they are used only when no location is given.
    raw_place = post["location"] if (post.get("location") or "").strip() else " ".join([post.get("employer") or "", (post.get("text") or "")[:3000]])
    norm_place = _norm(raw_place)
    # The institution is read from the employer field, because advert texts often mention partner universities.
    raw_emp = post["employer"] if (post.get("employer") or "").strip() else " ".join([post.get("title") or "", post.get("text") or ""])
    norm_emp = _norm(raw_emp)
    out: dict = {}
    for region in watch.regions:
        here = [u for u in region.universities if any(has_alias(x, raw_emp, norm_emp) for x in u.aliases)]
        in_region, unknown_place = any(has_alias(c, raw_place, norm_place) for c in region.cities), None
        if not in_region and here and not any(has_alias(c, raw_place, norm_place) for c in region.out_of_reach):
            in_region, unknown_place = True, (post.get("location") or "").strip() or None
        for person in watch.people:
            found = None
            for name in region.professors.get(person, []):
                # Full names count anywhere. Short forms ("Dr. Martin", "L. Martin") count only at a university of the region.
                if _names(norm_all, name_variants(name, short=False)) or (here and _names(norm_all, name_variants(name))):
                    found = {"level": 1, "reason": f"names {name}"}
                    break
            if not found and in_region:
                for uni in here:
                    dept = next((d for d in uni.departments.get(person, []) if has_alias(d, raw_all, norm_all)), None)
                    if dept:
                        found = {"level": 2, "reason": f"{uni.name}, {dept}"}
                        break
            if not found and in_region:
                score, hits = keyword_score(post.get("title") or "", post.get("text") or "", watch.keywords[person])
                if score >= watch.threshold:
                    found = {"level": 3, "reason": f"{region.name}; keywords: {', '.join(hits[:5])}"}
            if found:
                out.setdefault(person, []).append({"region": region.id, **found, **({"unknown_place": unknown_place} if unknown_place else {})})
    return out


def near_miss(post: dict, watch: WatchList) -> tuple[int, str] | None:
    """How close an advert came to a match by its words: (points, the words), or None when it holds none of them. For the
    dry run, in which the keywords are chosen."""
    best = max((keyword_score(post.get("title") or "", post.get("text") or "", {"core": [*k.get("core", []), *k.get("support", [])]}) + (person,)
                for person, k in watch.keywords.items()), default=(0, [], ""))
    return (best[0], f"{', '.join(best[1][:6])} ({best[2]})") if best[1] else None


def prefilter(stub: dict, watch: WatchList) -> bool:
    """A cheap check of the listing: is the advert at a watched university or in a watched region? An advert without a
    place is always kept, because its own page may name one."""
    if not (stub.get("location") or "").strip():
        return True
    raw = " ".join([stub.get("title") or "", stub.get("employer") or "", stub.get("location") or ""])
    norm = _norm(raw)
    return any(has_alias(name, raw, norm) for r in watch.regions for name in [*r.cities, *(x for u in r.universities for x in u.aliases)])
