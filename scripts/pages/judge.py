"""Does a region hold the limits of the person? The life check (life.py) shows the answers of this file.

Pure functions, without files and HTML. What nobody has looked at is unknown, and it never holds.
"""
from __future__ import annotations

from dataclasses import dataclass

from pages import money
from pages.countries import excluded
from pages.money import FAILS, PASSES, UNKNOWN, Combination, Move, rank

SET_ASIDE = ("not chosen", "dropped")
_TOPIC_STATES = {"good": PASSES, "ok": PASSES, "bad": FAILS, "mixed": UNKNOWN}  # "mixed" waits for the person


@dataclass(frozen=True)
class Check:
    name: str
    state: str
    is_money: bool = False


@dataclass(frozen=True)
class Judged:
    """A region with everything that the page says about it."""
    key: str
    region: dict
    combinations: list[Combination]  # the best first
    deciding: Combination            # the one that money and the commute are judged by
    move: Move
    checks: list[Check]

    @property
    def best(self) -> Combination:
        return self.combinations[0]

    @property
    def state(self) -> str:
        return money.worst(check.state for check in self.checks)

    @property
    def pay_is_open(self) -> tuple[str, ...]:
        """What is missing at another university when the best known one leaves too little. Then nobody can say that the
        region fails, because the missing pay could be enough."""
        return self.deciding.unknown if self.deciding.left is None and self.best.left is not None and self.best.money == FAILS else ()

    @property
    def fails_other_than_money(self) -> bool:
        return any(check.state == FAILS for check in self.checks if not check.is_money)

    @property
    def lacks_money(self) -> bool:
        """Too little money each month, or too little savings for the move."""
        return any(check.state == FAILS for check in self.checks if check.is_money)


def verdict(region: dict, topic: dict) -> str:
    """What was found about a topic: "good", "ok", "bad", "mixed" or "unknown"."""
    found = ((region.get("topics") or {}).get(topic.get("id")) or {}).get("verdict")
    return found if found in _TOPIC_STATES else UNKNOWN


def is_rough(region: dict) -> bool:
    """A quick first guess without a life check. It is never compared with the limits."""
    return bool(region.get("rough"))


def judge(key: str, region: dict, limits: dict, people: dict[str, str], professors: list[dict] = ()) -> Judged:
    """Compare a region with every limit. `professors` are those of this region.

    One combination of universities where money and the commute hold is enough. A permit that is impossible counts as a
    limit that fails, a home that nobody has checked is unknown, and a wish never counts."""
    found = money.combinations(region, limits, people, professors)
    deciding = min(found, key=lambda c: (rank(c.state), c.left is None, rank(c.commute)))
    move = money.move(region, limits)
    checks = [Check("Money each month", deciding.money, is_money=True)]
    if (limits.get("savings") or {}).get("amount") is not None:
        checks.append(Check("Costs of the move", move.state, is_money=True))
    if limits.get("commute_minutes") is not None or any(limits.get(name) for name in ("commute_minutes_by_mode", "commute_modes", "commute_by_person")):
        checks.append(Check("Commute", deciding.commute))
    checks.append(Check("A home that fits", PASSES if (found[0].home or {}).get("fits") is True else UNKNOWN))
    checks.append(Check("Permit", {"yes": PASSES, "no": FAILS}.get((region.get("permit") or {}).get("possible"), UNKNOWN)))
    if excluded(key, region, limits):
        checks.append(Check("Country that you ruled out", FAILS))
    for topic in limits.get("topics") or []:
        if topic.get("kind") != "wish":
            checks.append(Check(str(topic.get("name")), _TOPIC_STATES.get(verdict(region, topic), UNKNOWN)))
    return Judged(key, region, found, deciding, move, checks)


def select(regions: dict[str, dict], limits: dict, people: dict[str, str], professors: list[dict] = ()) -> tuple[list[Judged], list[Judged], list[Judged]]:
    """The regions for the comparison table, those that fail only because of money, and those that the person put aside
    although nothing fails now. A region that was put aside keeps its numbers, so it can come back when a limit changes. A rough guess is in none of the lists."""
    judged = [judge(key, region, limits, people, [p for p in professors if p.get("region") == key])
              for key, region in regions.items() if not is_rough(region)]

    def order(j: Judged) -> tuple:
        worth = money.rate(j.region, (limits.get("money_left_per_month") or {}).get("currency") or j.region.get("currency"))
        left = j.best.left / worth if j.best.left is not None and worth else float("-inf")
        return money.rank(j.state), -left, str(j.region.get("name"))

    judged.sort(key=order)
    compared = [j for j in judged if j.region.get("status") in ("chosen", "watched")]
    aside = [j for j in judged if j.region.get("status") in SET_ASIDE and not j.fails_other_than_money]
    too_little = [j for j in compared + aside if j.lacks_money and not j.fails_other_than_money]
    return compared, too_little, [j for j in aside if (j.best.money == PASSES or j.best.close) and not j.lacks_money]
