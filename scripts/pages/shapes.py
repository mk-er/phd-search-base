"""What the data files of the pages look like, and what happens to a part with another form.

Agents write these files by hand. A part with the wrong form, such as a sentence where a list should be, is left out with
a warning that names the file and the place. Then it counts as missing, and what is missing is unknown on the pages.
Fields that are not named here do not matter to the pages.
"""
from __future__ import annotations

import math

WORD, NUMBER, ANY_KEY = "a text", "a number without quotation marks", "*"
# A tuple of texts means that only one of them is allowed.

_SOURCES = [WORD]
_COST = {"what": WORD, "amount": NUMBER, "currency": WORD, "certainty": WORD, "note": WORD, "comes_back": WORD, "sources": _SOURCES}
_TRIP = {"minutes": NUMBER, "parts": {ANY_KEY: NUMBER}, "mode": WORD, "from": WORD, "accepted": WORD, "sources": _SOURCES}
_COMMUTE = {"commute_minutes": NUMBER, "commute_minutes_by_mode": {ANY_KEY: NUMBER}, "commute_modes": [WORD]}
_MONEY = {"amount": NUMBER, "currency": WORD}

REGION = {
    "name": WORD, "country": WORD, "currency": WORD, "status": WORD, "status_why": WORD, "why": WORD, "cities": [WORD],
    "rough": WORD, "money_hint": WORD,
    "universities": [{
        "name": WORD, "about": WORD, "aliases": [WORD], "cities": [WORD], "departments": {ANY_KEY: [WORD]}, "every_post_from": {ANY_KEY: [WORD]},
        "pay": {"net_per_month": NUMBER, "once_a_year": NUMBER, "currency": WORD, "year": WORD, "duration_years": WORD, "basis": WORD, "certainty": WORD, "sources": _SOURCES},
        "commute": _TRIP, "commute_by_person": {ANY_KEY: _TRIP}}],
    "homes": [{"what": WORD, "cost_per_month": NUMBER, "currency": WORD, "certainty": WORD, "fits": WORD, "note": WORD, "sources": _SOURCES}],
    "costs_per_month": [_COST], "once": [_COST],
    "permit": {"possible": WORD, "text": WORD, "sources": _SOURCES},
    "topics": {ANY_KEY: {"verdict": WORD, "text": WORD, "sources": _SOURCES}},
    "rates": {ANY_KEY: NUMBER}, "unknown": [WORD],
    "sources": [{"id": WORD, "title": WORD, "url": WORD, "read": WORD}], "checked": WORD,
}
PROFESSOR = {
    "name": WORD, "group": WORD, "university": WORD, "region": WORD, "fit": {ANY_KEY: {"grade": NUMBER, "why": WORD}},
    "accepts_students": WORD, "accepts_evidence": WORD, "themes": [WORD], "links": [{"title": WORD, "url": WORD}], "checked": WORD,
}
LIMITS = {
    "excluded_countries": [{"country": WORD, "code": WORD, "why": WORD}], "savings": _MONEY,
    "money_left_per_month": {**_MONEY, "counts": ("normal month", "average")},
    **_COMMUTE, "commute_by_person": {ANY_KEY: _COMMUTE}, "earliest_start": WORD, "latest_start": WORD,
    "topics": [{"id": WORD, "name": WORD, "kind": WORD, "note": WORD}],
}


_NAMES = {list: lambda _: "a list [...]", dict: lambda _: "a record {...}", tuple: lambda words: " or ".join(f'"{word}"' for word in words)}


def _is(value, shape) -> bool:
    if isinstance(shape, tuple):
        return value in shape if isinstance(value, str) else False
    if shape == NUMBER:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return not isinstance(value, (dict, list)) if shape == WORD else isinstance(value, type(shape))


def fitting(value, shape, place: str, problems: list[str]):
    """The value without the parts that have the wrong form. Each of them is named in `problems`. An entry of a list of
    records becomes an empty record and does not disappear, because a cost that disappears would make a sum too good."""
    if value is None:
        return None
    if not _is(value, shape):
        problems.append(f"{place or 'the file'} should be {_NAMES.get(type(shape), str)(shape)}")
        return None
    if isinstance(shape, list):
        empty = {} if isinstance(shape[0], dict) else None
        found = [fitting(entry, shape[0], f"{place}, entry {n}", problems) for n, entry in enumerate(value, 1)]
        return [empty if entry is None else entry for entry in found if entry is not None or empty is not None]
    if isinstance(shape, dict):
        return {key: fitting(part, shape.get(key, shape.get(ANY_KEY)), f"{place}, {key}" if place else key, problems)
                if key in shape or ANY_KEY in shape else part for key, part in value.items()}
    return value
