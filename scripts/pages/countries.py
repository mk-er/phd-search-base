"""Whether a region lies in a country that the person ruled out, also when the two names are written differently."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Usual short and long forms of a few countries. Any other pair of names is only compared letter by letter.
_FORMS = {
    "ae": "united arab emirates, uae, emirates",
    "ch": "switzerland, swiss confederation",
    "cn": "china, peoples republic of china, prc",
    "cz": "czechia, czech republic",
    "de": "germany, federal republic of germany",
    "gb": "united kingdom, uk, great britain, britain, england, scotland, wales, northern ireland",
    "ie": "ireland, republic of ireland",
    "kr": "south korea, republic of korea, korea",
    "nl": "netherlands, holland",
    "nz": "new zealand, aotearoa",
    "ru": "russia, russian federation",
    "tr": "turkey, turkiye",
    "us": "united states, united states of america, usa, us, america",
}
_CODES = {name: code for code, names in _FORMS.items() for name in names.split(", ")}
_PARTS = ("england", "scotland", "wales", "northern ireland")  # a part that is ruled out does not rule out the whole
_OTHER_CODES = {"uk": "gb", "el": "gr"}


def _plain(name) -> str:
    """A name without capitals, accents, dots and "the"."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", str(name or "").casefold()) if not unicodedata.combining(c))
    words = re.sub(r"[^\w\s]", " ", re.sub(r"[.'’]", "", letters)).split()
    return " ".join(word for word in words if word != "the")


def _code(text) -> str:
    """A code of two letters in one form, or an empty text."""
    code = str(text or "").strip().lower()
    return _OTHER_CODES.get(code, code) if re.fullmatch("[a-z]{2}", code) else ""


def _codes(ruled_out: dict) -> set[str]:
    """The codes of an excluded country: the one that was given, or the one that its name stands for."""
    if _code(ruled_out.get("code")):
        return {_code(ruled_out["code"])}
    name = _plain(ruled_out.get("country"))
    return set() if name in _PARTS else {_code(name), _CODES.get(name, "")} - {""}


def _region_codes(key: str, region: dict) -> set[str]:
    """The codes of a region: the beginning of its ID, and the one that the name of its country stands for."""
    return {_code(key.split("-")[0]), _CODES.get(_plain(region.get("country")), "")} - {""}


def excluded(key: str, region: dict, limits: dict) -> dict | None:
    """The entry of excluded_countries that rules out this region, or None."""
    name = _plain(region.get("country"))
    for ruled_out in limits.get("excluded_countries") or []:
        if (name and _plain(ruled_out.get("country")) == name) or _codes(ruled_out) & _region_codes(key, region):
            return ruled_out
    return None


_ALL_BUT = re.compile(r"\b(outside|except|but|other than)\b")  # "everything outside Canada" does not rule out Canada


def doubts(regions: dict[str, dict], limits: dict) -> list[str]:
    """A sentence for each excluded country that looks like the country of a region and does not rule it out. When both
    have a code, the codes decide, and there is no doubt."""
    found = []
    for ruled_out in limits.get("excluded_countries") or []:
        name = _plain(ruled_out.get("country"))
        for key, region in regions.items():
            other = _plain(region.get("country"))
            if not name or not other or _ALL_BUT.search(name) or excluded(key, region, {"excluded_countries": [ruled_out]}):
                continue
            if _code(ruled_out.get("code")) and _code(key.split("-")[0]):
                continue
            alike = SequenceMatcher(None, name, other).ratio() >= 0.8 or f" {name} " in f" {other} " or f" {other} " in f" {name} "
            if alike or (name in _PARTS and _CODES[name] in _region_codes(key, region)):
                found.append(f"people/limits.json rules out \"{ruled_out.get('country')}\", and the region {key} is in \"{region.get('country')}\". "
                             "The region does not count as ruled out. If it is the same country, write the same name. If not, add the \"code\" of the country.")
    return found
