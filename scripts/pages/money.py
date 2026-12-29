"""Is enough money left in a region, do the savings pay for the move, and is the way to work acceptable?

Pure functions on the data that guides/data-files.md describes. They read no files and write no HTML.

What is unknown stays unknown: it never counts as zero, and it never passes. A value that is not a number, such as
"350" in quotation marks, counts as unknown too. All results are in the region's currency and without cents. A pay, a
home or a cost may have a `currency` of its own, and is converted with the `rates` of the region.

An estimate stays an estimate: when one number of a sum is one, the result is rounded, and a result that is nearer to
the limit than its rounding neither passes nor fails.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from itertools import product

PASSES, UNKNOWN, FAILS = "passes", "unknown", "fails"
_ORDER = (PASSES, UNKNOWN, FAILS)

# The words for a way to travel, and the kind that people/limits.json names in commute_modes
_KINDS = {
    "public transport": "public transport transit bus buses minibus shuttle coach trolleybus tram trams tramway streetcar train trains rail "
                        "railway metro subway underground tube bahn sbahn ubahn monorail ferry ferries boat funicular gondola cableway",
    "bicycle": "bicycle bicycles bike bikes ebike biking cycling cycle",
    "car": "car cars carpool carpooling driving drive taxi",
    "walking": "walking walk foot",
    "motorbike": "motorbike motorcycle moped",
    "plane": "plane airplane aeroplane flight helicopter",
}
_CABLE_CAR = re.compile(r"\b(cable|tram)[ -]?cars?\b")
_NO_CAR = re.compile(r"\b(no|not|without|never)( (need|for|a|an|any|by|your|own|the))* cars?\b|\bcar[ -]?free\b")


def rank(state: str) -> int:
    return _ORDER.index(state)


def worst(states) -> str:
    """One thing that fails makes the whole fail. Without that, one unknown thing makes the whole unknown."""
    return max(states, key=rank, default=UNKNOWN)


def number(value) -> float | None:
    """The value when it is a real number, otherwise None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


# ---------------------------------------------------------------- the way to work

@dataclass(frozen=True)
class Commute:
    state: str
    why: str = ""  # one sentence when it fails, is unknown, or was accepted by the person


def _kinds(mode: str) -> set[str]:
    """The kinds of transport that a text names. A cable car is no car, and neither is "no car needed"."""
    words = set(re.findall(r"[^\W\d_]+", _NO_CAR.sub(" ", _CABLE_CAR.sub("cableway", mode.lower()))))
    return {kind for kind, names in _KINDS.items() if words & set(names.split())}


def way(name: str) -> str:
    """A way to travel as part of a sentence, such as "on foot" or "by bicycle"."""
    return "on foot" if _kinds(name) == {"walking"} else f"by {name}"


def _minutes_of(kind: str, trip: dict) -> float | None:
    """How many minutes of a trip are of one kind, or None when nobody knows. `parts` says it, and two parts of one kind
    are added. A kind that `parts` does not name is zero only when the parts explain the whole trip. Without `parts`, a
    trip of one kind is that kind from door to door, and nearly every trip by bus or train has a part on foot."""
    parts = [(next(iter(_kinds(name)), name), number(part)) for name, part in (trip.get("parts") or {}).items()]
    kinds = _kinds(str(trip.get("mode") or ""))
    if parts:
        mine, everything = [part for name, part in parts if name == kind], [part for _, part in parts]
        if mine:
            return None if None in mine else sum(mine)
        whole_trip = number(trip.get("minutes"))
        return 0 if None not in everything and whole_trip is not None and sum(everything) >= whole_trip else None
    if kinds == {kind}:
        return number(trip.get("minutes"))
    return None if not kinds or kind in kinds or (kind == "walking" and "public transport" in kinds) else 0


def limits_of(limits: dict, person: str | None) -> dict:
    """The limits with what holds only for this person, for example when only one of two people drives."""
    return {**limits, **((limits.get("commute_by_person") or {}).get(person) or {})}


def trip_of(university: dict | None, person: str | None) -> dict:
    """The way to a university: the one of this person, or the one that is saved for everybody."""
    return ((university or {}).get("commute_by_person") or {}).get(person) or (university or {}).get("commute") or {}


def commute(university: dict | None, limits: dict, person: str | None = None) -> Commute:
    """Compare a way to a university with commute_minutes, commute_minutes_by_mode and commute_modes. Walking is always
    accepted as a way to travel."""
    limits, trip = limits_of(limits, person), trip_of(university, person)
    longest, modes = limits.get("commute_minutes"), limits.get("commute_modes") or []
    minutes, mode, found = number(trip.get("minutes")), str(trip.get("mode") or ""), [Commute(PASSES)]
    if longest is not None:
        if number(longest) is None or minutes is None:
            found.append(Commute(UNKNOWN, "The travel time is unknown."))
        elif minutes > longest:
            found.append(Commute(FAILS, f"It takes {minutes:g} minutes, and your limit is {longest:g} minutes."))
    for name, most in (limits.get("commute_minutes_by_mode") or {}).items():
        kind = next(iter(_kinds(name)), name)
        part = _minutes_of(kind, trip)
        if number(most) is None or (minutes is not None and minutes <= most):
            continue
        if part is None:
            found.append(Commute(UNKNOWN, f"It is unknown how many of the minutes are {way(kind)}."))
        elif part > most:
            found.append(Commute(FAILS, f"It takes {part:g} minutes {way(kind)}, and your limit for that is {most:g} minutes."))
    if modes and mode.lower() not in [m.lower() for m in modes]:
        accepted = {"walking"}.union(*map(_kinds, modes))
        if _kinds(mode) - accepted:
            found.append(Commute(FAILS, f"The way is by {mode}, and you want {' or '.join(modes)}."))
        elif not _kinds(mode):
            found.append(Commute(UNKNOWN, "It is unknown whether you would accept this way to travel."))
    worst_part = max(found, key=lambda c: rank(c.state))
    if worst_part.state == FAILS and str(trip.get("accepted") or "no").strip().lower() not in ("no", "false"):
        # The person said yes to this one way, although it is over a limit. Every limit that it breaks is named, and what
        # nobody knows about the way stays unknown.
        open_part = next((c for c in found if c.state == UNKNOWN), None)
        why = " ".join(c.why for c in found if c.state == FAILS)
        return Commute(UNKNOWN if open_part else PASSES, f"{why} You accepted it: {trip['accepted']}" + (f" {open_part.why}" if open_part else ""))
    return worst_part


# ---------------------------------------------------------------- money

NORMAL_MONTH, AVERAGE = "normal month", "average"  # what money_left_per_month in people/limits.json counts
PAY_DOUBT = 0.05  # how much an estimated net pay can be wrong


@dataclass(frozen=True)
class Combination:
    """One university for each person who searches, and the money that this leaves."""
    universities: dict[str, dict | None]  # None: no university of the region is known to fit this person
    home: dict | None                     # the first home that fits, or the first where nobody knows whether it fits
    normal: float | None                  # what is left in a normal month
    average: float | None                 # what is left on average, with the extra payments of a year
    counts: str                           # which of the two the limit is about
    limit: float | None                   # what must be left, in the region's currency
    unknown: tuple[str, ...]              # what is missing for the calculation
    commute: str                          # the worst commute of the people
    alone: dict[str, float | None]        # what is left when only this person has the position
    step: int                             # the result is rounded to this when a number is an estimate, otherwise 0
    pay_is_estimate: bool
    without_professor: int                # how many people have no saved professor at their university
    doubt: int = 0                        # how much the estimated pays can be wrong together

    @property
    def margin(self) -> int:
        """How near to the limit nobody can say whether it holds."""
        return max(self.step, self.doubt)

    @property
    def left(self) -> float | None:
        """What is compared with the limit."""
        return self.average if self.counts == AVERAGE else self.normal

    @property
    def close(self) -> bool:
        """An estimate that is nearer to the limit than it can be wrong. Nobody can say whether the limit holds."""
        return None not in (self.left, self.limit) and abs(self.left - self.limit) < self.margin

    @property
    def money(self) -> str:
        if self.left is None or self.limit is None or self.close:
            return UNKNOWN
        return PASSES if self.left >= self.limit else FAILS

    @property
    def missing(self) -> float:
        """How much money is missing each month. Zero unless the money fails."""
        return self.limit - self.left if self.money == FAILS else 0

    @property
    def state(self) -> str:
        return worst([self.money, self.commute])


def places(region: dict, person: str) -> list[dict]:
    """The universities where this person could work: those with a department for them, and those where nobody has
    looked for departments yet."""
    return [u for u in region.get("universities") or [] if not u.get("departments") or u["departments"].get(person)]


def rate(region: dict, currency: str | None) -> float | None:
    """What one unit of `currency` is worth in the region's currency."""
    if currency and currency == region.get("currency"):
        return 1
    found = number((region.get("rates") or {}).get(currency))
    return found if found and found > 0 else None


def whole(amount: float) -> int:
    """Without cents. Every amount is made whole when it is read, so that the lines of a sum add up on the page."""
    return math.floor(amount + 0.5)


def value(region: dict, entry: dict | None, field: str = "amount") -> int | None:
    """An amount of a pay, a home or a cost in the region's currency, or None when the number or the rate is unknown."""
    amount, currency = number((entry or {}).get(field)), (entry or {}).get("currency")
    worth = rate(region, currency) if currency else 1
    return None if amount is None or worth is None else whole(amount * worth)


def pay(region: dict, university: dict | None, field: str = "net_per_month") -> int | None:
    """The net pay of a normal month (or `once_a_year`, the extra payments of a year). None when it is unknown. A number
    with the certainty "unknown" does not count."""
    found = (university or {}).get("pay") or {}
    return None if found.get("certainty") == UNKNOWN else value(region, found, field)


def is_estimate(entry: dict | None, field: str = "amount") -> bool:
    """Whether a home or a cost is somebody's estimate: it says so, or it names no source. A cost of zero is none."""
    entry = entry or {}
    return entry.get("certainty") == "estimate" or bool(entry.get(field) and not entry.get("sources") and entry.get("certainty") != "official")


def guess(amount: float) -> int:
    """The amount with two digits that count, such as 26,000 for 25,830. For regions with a rough guess only."""
    step = 10 ** max(0, len(str(int(abs(amount)))) - 2)
    return whole(amount / step) * step


def rounding(amount: float | None) -> int:
    """What an estimate of this size is rounded to: about one percent, such as 10 for 2,900 and 100 for 34,000."""
    return 10 ** max(1, len(str(int(abs(amount or 0)))) - 3)


def _no_rate(region: dict, entry: dict | None, field: str = "amount") -> str:
    """Why a value is unknown although its number is known: the exchange rate is missing. Otherwise an empty text."""
    currency = (entry or {}).get("currency")
    if currency and number((entry or {}).get(field)) is not None and (entry or {}).get("certainty") != UNKNOWN and rate(region, currency) is None:
        return f"the exchange rate from {currency} to {region.get('currency')}"
    return ""


def _total(region: dict, items: list[dict], none: str) -> tuple[int | None, list[str]]:
    """The sum of the costs, and what is missing for it. `none` says what is missing when there are no costs."""
    amounts = [value(region, item) for item in items]
    missing = [_no_rate(region, item) or f"the cost of: {item.get('what') or 'something without a name'}"
               for item, amount in zip(items, amounts) if amount is None]
    return (None, missing or [none]) if missing or not items else (sum(amounts), [])


def _given(region: dict, money: dict, name: str) -> tuple[int | None, str]:
    """An amount from people/limits.json in the region's currency, and what is missing to say it. It needs a currency."""
    amount, worth = number(money.get("amount")), rate(region, money.get("currency"))
    if amount is None:
        return None, name
    if worth is None:
        return None, f"the exchange rate from {money.get('currency')} to {region.get('currency')}"
    return whole(amount * worth), ""


def _limit(region: dict, limits: dict) -> tuple[int | None, str]:
    """What must be left in the region's currency, and what is missing to say it. Without a limit, the pay must at
    least cover the costs, so the limit is zero."""
    limit = limits.get("money_left_per_month") or {}
    return (0, "") if limit.get("amount") is None else _given(region, limit, "the amount of your money limit")


def _words(name) -> str:
    return " " + " ".join(re.findall(r"\w+", str(name or "").casefold())) + " "


def has_professor(university: dict | None, person: str, professors: list[dict]) -> bool:
    """Whether a professor is saved for this person at this university who may take students."""
    names = [_words(name) for name in ((university or {}).get("name"), *((university or {}).get("aliases") or [])) if _words(name).strip()]
    return any(person in (p.get("fit") or {}) and p.get("accepts_students") != "no" and any(name in _words(p.get("university")) for name in names)
               for p in professors)


def _best_first(c: Combination) -> tuple:
    """The sort key of combinations(). An estimated pay counts five percent lower than it says, so that it does not
    come before a certain one that is only slightly lower."""
    amount = -math.inf if c.left is None else c.left
    if c.state == PASSES:
        order = (c.without_professor, c.doubt - amount)
    else:
        order = (0, -amount)
    return (c.commute == FAILS, c.left is None, rank(c.state), rank(c.commute), *order)


def combinations(region: dict, limits: dict, people: dict[str, str], professors: list[dict] = ()) -> list[Combination]:
    """Every combination of universities, one for each person, the best first. `people` maps keys to names, and
    `professors` are those of this region. There is always at least one combination, because a person without a
    university counts as unknown.

    First come those whose commute does not fail and whose pay is known. Among them, one where everything holds comes
    before one with something unknown, and that before one that fails. Where everything holds, a university with a saved
    professor comes first, and then the most money left. Among those that fail, only the money counts."""
    unknown = [] if people else ["who searches (people/settings.json)"]
    homes = region.get("homes") or []
    home = next((h for h in homes if h.get("fits") is True), None) or next((h for h in homes if h and h.get("fits") is not False), None)
    rent = value(region, home, "cost_per_month")
    if home is None:
        unknown.append("a home that fits")
    elif rent is None:
        unknown.append(_no_rate(region, home, "cost_per_month") or f"the cost of the home ({home.get('what') or 'without a name'})")
    items = region.get("costs_per_month") or []
    costs, missing_costs = _total(region, items, "the costs of living")
    unknown += missing_costs
    limit, missing = _limit(region, limits)
    if missing:
        unknown.append(missing)
    counts = (limits.get("money_left_per_month") or {}).get("counts") or NORMAL_MONTH
    guessed = is_estimate(home, "cost_per_month") or any(map(is_estimate, items))

    def left_from(income: float | None) -> float | None:
        return None if None in (income, rent, costs) else income - rent - costs

    found = []
    for choice in product(*(places(region, person) or [None] for person in people)):
        chosen = dict(zip(people, choice))
        pays = {person: pay(region, university) for person, university in chosen.items()}
        extras = {person: pay(region, university, "once_a_year") or 0 for person, university in chosen.items()}
        averages = {person: None if amount is None else whole(amount + extras[person] / 12) for person, amount in pays.items()}
        no_pay = [f"a university with a department that fits {people[person]}" if chosen[person] is None
                  else _no_rate(region, chosen[person].get("pay"), "net_per_month") or f"the pay at {chosen[person].get('name') or 'a university without a name'}"
                  for person, amount in pays.items() if amount is None]
        income = sum(pays.values()) if pays and None not in pays.values() else None
        normal = left_from(income)
        # Extra payments that exist and that nobody knows never count as zero. They do not matter when a normal month is enough.
        no_extras = [f"the extra payments of a year at {u.get('name') or 'a university without a name'}" for person, u in chosen.items()
                     if u and pays[person] is not None and "once_a_year" in (u.get("pay") or {}) and pay(region, u, "once_a_year") is None]
        extras_are_open = bool(no_extras) and counts == AVERAGE and not (None not in (normal, limit) and normal >= limit)
        pay_is_estimate = any(((u or {}).get("pay") or {}).get("certainty") != "official" for u in choice)
        found.append(Combination(
            universities=chosen, home=home, normal=normal, average=None if normal is None or extras_are_open else normal + whole(sum(extras.values()) / 12),
            counts=counts, limit=limit, unknown=tuple(dict.fromkeys(no_pay + (no_extras if extras_are_open else []) + unknown)), commute=worst(commute(u, limits, person).state for person, u in chosen.items()),
            alone={person: left_from(amount) for person, amount in (averages if counts == AVERAGE else pays).items()},
            step=rounding(income) if pay_is_estimate or guessed else 0, pay_is_estimate=pay_is_estimate,
            doubt=whole(PAY_DOUBT * sum(amount or 0 for person, amount in pays.items() if ((chosen[person] or {}).get("pay") or {}).get("certainty") != "official")),
            without_professor=sum(not has_professor(u, person, professors) for person, u in chosen.items())))
    return sorted(found, key=_best_first)


def why_not_the_highest(found: list[Combination]) -> tuple[Combination, str] | None:
    """The combination that leaves the most money, and why another one is named as the best. None when it is the best."""
    best, known = found[0], [c for c in found if c.left is not None]
    top = max(known, key=lambda c: c.left, default=best)
    if top is best or (best.left is not None and top.left <= best.left):
        return None
    if top.commute != PASSES and top.commute != best.commute:
        return top, "the commute fails there" if top.commute == FAILS else "the commute there is unknown"
    if top.without_professor > best.without_professor:
        return top, "no professor is saved there"
    return top, "the pay there is only an estimate"


def limit_that_passes(combination: Combination, region: dict, limits: dict) -> int | None:
    """The highest whole limit, in the currency of the person's limit, with which the money would clearly pass. It is
    negative when the pay does not cover the costs."""
    worth = rate(region, (limits.get("money_left_per_month") or {}).get("currency") or region.get("currency"))
    if combination.left is None or worth is None:
        return None
    limit = math.floor(round((combination.left - combination.margin) / worth, 6))
    return limit // 10 * 10 if combination.step else limit


# ---------------------------------------------------------------- the costs of the move

@dataclass(frozen=True)
class Move:
    """What is paid once, before and during the move, and whether the savings are enough for it."""
    costs: float | None
    savings: float | None     # in the region's currency
    unknown: tuple[str, ...]
    step: int = 0             # as in Combination

    @property
    def close(self) -> bool:
        return None not in (self.costs, self.savings) and abs(self.savings - self.costs) < self.step

    @property
    def state(self) -> str:
        if self.costs is None or self.savings is None or self.close:
            return UNKNOWN
        return PASSES if self.savings >= self.costs else FAILS

    @property
    def missing(self) -> float:
        """How much money is missing for the move. Zero unless it fails."""
        return self.costs - self.savings if self.state == FAILS else 0


def move(region: dict, limits: dict) -> Move:
    """Compare the costs in `once` with the savings of the person, without what comes back, such as a deposit that the
    person can lay out."""
    items = [item for item in region.get("once") or [] if not item.get("comes_back")]
    costs, unknown = _total(region, items, "the costs of the move")
    savings, missing = _given(region, limits.get("savings") or {}, "the amount of your savings")
    return Move(costs, savings, tuple(dict.fromkeys(unknown + [missing] if missing else unknown)), rounding(costs) if any(map(is_estimate, items)) else 0)


def savings_that_pass(region: dict, limits: dict) -> int | None:
    """The lowest whole amount of savings, in the currency of the person's savings, that clearly pays for the move."""
    found, worth = move(region, limits), rate(region, (limits.get("savings") or {}).get("currency"))
    if found.costs is None or worth is None:
        return None
    savings = math.ceil(round((found.costs + found.step) / worth, 6))
    return -(-savings // 10) * 10 if found.step else savings
