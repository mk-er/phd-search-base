"""How the life check writes the numbers and sentences of one region. life.py and region_section.py use it."""
from __future__ import annotations

import math

from pages import money
from pages.judge import Judged
from pages.money import FAILS, PASSES, UNKNOWN, Combination
from pages.style import amount, badge, text

WHEN = {money.NORMAL_MONTH: "in a normal month", money.AVERAGE: "each month on average over the year"}


def nearest(value: float, step: int) -> float:
    """The value rounded to a multiple of the step. A step of zero leaves it as it is."""
    return math.floor(value / step + 0.5) * step if step else value


class RegionWords:
    """Writes the amounts and the sources of one region. A `step` rounds an estimated result and puts "about" before it."""

    def __init__(self, key: str, region: dict, limits: dict):
        self.key, self.region, self.currency = key, region, region.get("currency")
        self.given = limits.get("money_left_per_month") or {}
        self.has_limit = self.given.get("amount") is not None
        self.counts = self.given.get("counts") or money.NORMAL_MONTH
        self.when = WHEN[self.counts]
        self.other = self.given.get("currency") or (limits.get("savings") or {}).get("currency")
        self.rate = money.rate(region, self.other)
        self.sources = {source.get("id"): n for n, source in enumerate(region.get("sources") or [], 1)}

    def amount(self, value: float | None, step: int = 0) -> str:
        return amount(value, self.currency) if value is None or not step else f"about {amount(nearest(value, step), self.currency)}"

    def both(self, value: float | None, step: int = 0) -> str:
        """The amount, and what it is in the currency of the person's limit (or of their savings, without a limit)."""
        if value is None or self.rate is None or self.other == self.currency:
            return self.amount(value, step)
        other_step = 10 ** max(1, round(math.log10(step / self.rate))) if step else 0
        return f"{self.amount(value, step)} (about {amount(nearest(value / self.rate, other_step), self.other)})"

    def limit(self, value: float | None) -> str:
        """The limit in the region's currency, and as the person gave it."""
        same = not self.has_limit or self.other == self.currency or value is None
        return self.amount(value) + ("" if same else f" ({amount(self.given['amount'], self.other)})")

    def converted(self, entry: dict, field: str = "amount") -> str:
        """The amount before it was converted, such as "10,900 DKK at a rate of 1.52". Nothing without a currency of its own."""
        currency = entry.get("currency")
        if not currency or currency == self.currency or money.number(entry.get(field)) is None or entry.get("certainty") == UNKNOWN:
            return ""
        worth = money.rate(self.region, currency)
        return f"{amount(entry[field], currency)}, " + (f"at a rate of {worth:g}" if worth else "and the exchange rate is unknown")

    def cost(self, entry: dict, before: str = "", field: str = "amount", sign: int = -1) -> tuple[str, str, str]:
        """One line of a calculation: what it is, the amount, and a note."""
        found = money.value(self.region, entry, field)
        what = before + text(entry.get("what") or "something without a name") + self.refs(entry)
        notes = ["an estimate" if entry.get("certainty") == "estimate" else "", text(entry.get("note")), self.converted(entry, field)]
        return what, self.amount(sign * found if found else found), "; ".join(filter(None, notes))

    def refs(self, entry: dict) -> str:
        """The numbers of the sources, as links to the list at the end of the region."""
        ids = entry.get("sources") or []
        if not ids:
            return ' <span class="muted small">(no source)</span>'
        return "".join(f' <a class="small" href="#{text(self.key)}-{self.sources[i]}">[{self.sources[i]}]</a>' if i in self.sources
                       else f' <span class="muted small">(source {text(i)} is missing)</span>' for i in ids)


def words_of(j: Judged, limits: dict) -> RegionWords:
    return RegionWords(j.key, j.region, limits)


def universities(combination: Combination, people: dict) -> str:
    """Such as "Ada at LKT, Bo at OMC", or only the university when one person searches."""
    names = {key: (u or {}).get("name") or "an unknown university" for key, u in combination.universities.items()}
    if len(people) == 1:
        return text(", ".join(names.values()))
    if len(set(names.values())) == 1:
        return text(f"{' and '.join(people.values())} at {next(iter(names.values()))}")
    return text(", ".join(f"{people[key]} at {name}" for key, name in names.items()))


def sentence(r: RegionWords, c: Combination) -> str:
    """What the money of a combination means. It always says whether a normal month or the average is compared."""
    if c.left is None or c.limit is None:
        return f"{badge(UNKNOWN)} Missing: {text('; '.join(c.unknown))}."
    if c.close:
        compared = f"your limit is {r.limit(c.limit)}" if r.has_limit else "that only just covers the costs"
        return f"{badge(UNKNOWN, 'too close to say')} {r.both(c.left, c.step)} is left {r.when}, and {compared}. " + (
            f"The pay is an estimate and can be wrong by {r.both(c.doubt, c.step)}." if c.doubt > c.step else "Some of the numbers are estimates.")
    if c.money == FAILS:
        left = f"{r.both(c.left, c.step)} is left {r.when}. " if c.left >= 0 and r.has_limit else ""
        return f"{badge(FAILS)} {left}{'That is ' if left else ''}{r.both(c.missing, c.step)} {'less than your limit' if left else f'is missing {r.when}'}."
    if not r.has_limit:
        return f"{badge(PASSES)} {r.both(c.left, c.step)} is left {r.when}. You set no limit, so the pay only has to cover the costs."
    return f"{badge(PASSES)} {r.both(c.left, c.step)} is left {r.when}. That is {r.both(c.left - c.limit, c.step)} more than your limit."


def trip(university: dict, person: str | None = None) -> str:
    """Such as "22 minutes by bus from Elm Row (6 on foot, 16 by public transport)"."""
    found = money.trip_of(university, person)
    minutes = money.number(found.get("minutes"))
    parts = [f"{part:g} {money.way(name)}" for name, part in (found.get("parts") or {}).items() if part is not None]
    return text((f"{minutes:g} minutes" if minutes is not None else "unknown time") + (f" {money.way(str(found['mode']))}" if found.get("mode") else "")
                + (f" from {found['from']}" if found.get("from") else "") + (f" ({', '.join(parts)})" if parts else ""))
