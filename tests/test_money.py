"""The calculation of the life check (scripts/pages/money.py) and the limits of a region (scripts/pages/judge.py).

The mistakes that would hurt a person most: a wrong sum, something unknown that counts as zero or passes, and a limit
that changes without changing the verdict.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pages import money, shapes  # noqa: E402
from pages.countries import doubts, excluded  # noqa: E402
from pages.judge import judge  # noqa: E402
from pages.life import _cures, _shortest  # noqa: E402
from pages.region_section import _one_pay  # noqa: E402

EXAMPLE = ROOT / "tests" / "example"
BOTH = {"ada": "Ada", "bo": "Bo"}
ADA = {"ada": "Ada"}


def region(key: str) -> dict:
    return json.loads((EXAMPLE / "data/regions" / f"{key}.json").read_text(encoding="utf-8"))


def limits(**changes) -> dict:
    return {**json.loads((EXAMPLE / "people/limits.json").read_text(encoding="utf-8")), **changes}


def euros(amount) -> dict:
    return {"amount": amount, "currency": "EUR"}


class SecondInspection(unittest.TestCase):
    """Mistakes that an inspection found before the first public version. Each of them gave a wrong answer that looked right."""

    def place(self, *universities, **more) -> dict:
        """A region with a home for 900 and costs of 800, so that 1,700 has to be paid."""
        return {"name": "X", "currency": "EUR", "homes": [{"what": "h", "cost_per_month": 900, "fits": True, "sources": ["s"]}],
                "costs_per_month": [{"what": "c", "amount": 800, "sources": ["s"]}], "universities": list(universities), **more}

    def uni(self, name, net, minutes=20, certainty="official", **pay) -> dict:
        return {"name": name, "pay": {"net_per_month": net, "certainty": certainty if net is not None else "unknown", **pay},
                "commute": {"minutes": minutes, "mode": "bicycle"} if minutes else {}}

    def given(self, amount=300, **more) -> dict:
        return {"money_left_per_month": euros(amount) | more, "commute_minutes": 45}

    def test_two_walks_of_one_trip_are_added(self):
        given = {"commute_minutes_by_mode": {"walking": 15}}
        way = lambda minutes, **parts: money.commute({"commute": {"minutes": minutes, "mode": "train", "parts": {k.replace("_", " "): v for k, v in parts.items()}}}, given).state
        self.assertEqual(way(39, walking_to_the_station=10, train=20, walking_to_work=9), "fails")
        self.assertEqual(way(29, walking=9, train=20), "passes")
        self.assertEqual(way(39, walking=None, train=20), "unknown")
        self.assertEqual(way(39, train=20), "unknown")  # nobody said what the other 19 minutes are
        self.assertEqual(way(20, train=20), "passes")

    def test_a_known_pay_that_is_enough_is_not_called_too_little(self):
        place = self.place(self.uni("A", 2300, minutes=None), self.uni("B", None))
        found = judge("xx-x", place, self.given(), ADA)
        self.assertEqual((found.best.universities["ada"]["name"], found.pay_is_open), ("A", ()))
        self.assertEqual({c.name: c.state for c in found.checks if c.name in ("Money each month", "Commute")}, {"Money each month": "passes", "Commute": "unknown"})
        found = judge("xx-x", self.place(self.uni("A", 1800), self.uni("B", None)), self.given(), ADA)
        self.assertEqual(found.pay_is_open, ("the pay at B",))

    def test_extra_payments_that_nobody_knows_are_not_zero(self):
        average = self.given(counts="average")
        best = lambda net, **pay: money.combinations(self.place(self.uni("A", net, **pay)), average, ADA)[0]
        self.assertEqual((best(1900, once_a_year=None).money, best(1900, once_a_year=None).unknown), ("unknown", ("the extra payments of a year at A",)))
        self.assertEqual((best(1900).money, best(1900, once_a_year=2400).money, best(2100, once_a_year=None).money), ("fails", "passes", "passes"))

    def test_only_the_estimated_pay_is_doubted_and_in_the_currency_of_the_region(self):
        place = self.place(self.uni("A", 30000, certainty="estimate", currency="SEK"), rates={"SEK": 0.1})
        self.assertEqual(money.combinations(place, self.given(), ADA)[0].doubt, 150)
        place["universities"].append(self.uni("B", 2900))
        self.assertEqual(money.combinations(place, self.given(), ADA)[0].universities["ada"]["name"], "B")  # 2,900 for sure before about 3,000

    def test_an_estimated_pay_near_the_limit_is_too_close_to_say(self):
        money_of = lambda net, certainty: money.combinations(self.place(self.uni("A", net, certainty=certainty)), self.given(), ADA)[0].money
        self.assertEqual([money_of(2050, "estimate"), money_of(2050, "official"), money_of(2200, "estimate"), money_of(1850, "estimate")], ["unknown", "passes", "passes", "fails"])

    def test_the_sentences_for_only_one_pay(self):
        a, b, c = ({**self.uni(name, net), "departments": {who: ["x"]}} for name, net, who in (("A", 1900, "ada"), ("B", 2100, "bo"), ("C", 1500, "cy")))
        people = {**BOTH, "cy": "Cy"}
        found = _one_pay(judge("xx-x", self.place(a, b, c), self.given(), people), self.given(), people)
        for who, words in (("Ada", "This is less than your limit."), ("Bo", "This is enough."), ("Cy", "The pay does not cover the home and the costs.")):
            self.assertRegex(found, rf"Only {who}: [^.]*\. {words}")

    def test_the_average_is_offered_only_when_it_is_enough(self):
        cures = lambda extra: " ".join(_cures(judge("xx-x", self.place(self.uni("A", 1900, once_a_year=extra)), self.given(), ADA), self.given())[1])
        self.assertIn("Or a limit for the average over the year", cures(2400))
        self.assertNotIn("average", cures(600))

    def test_a_little_money_from_an_estimated_pay_gets_no_false_sentence(self):
        cures = lambda net, **pay: " ".join(_cures(judge("xx-x", self.place(self.uni("A", net, certainty="estimate", **pay)), self.given(), ADA), self.given())[1]).replace("\xa0", " ")
        self.assertIn("only about 50 EUR is left. So no limit passes for certain", cures(1750))
        self.assertNotIn("does not cover", cures(1750))
        self.assertIn("does not cover the costs", cures(1600))
        self.assertNotIn("Or a limit for the average", cures(1850, once_a_year=2400))  # 350 on average is too close to 300 with this pay
        self.assertIn("Or a limit for the average", cures(1850, once_a_year=4800))

    def test_the_limit_that_the_page_names_really_passes(self):
        place = self.place(self.uni("A", 1850, certainty="estimate"))
        best = money.combinations(place, self.given(), ADA)[0]
        needed = money.limit_that_passes(best, place, self.given())
        self.assertEqual(money.combinations(place, self.given(needed), ADA)[0].money, "passes")

    def test_a_shorter_way_that_the_person_does_not_want_is_not_the_shortest(self):
        far, car = self.uni("Far", 2300, minutes=40), self.uni("Car", 2300)
        car["commute"] = {"minutes": 10, "mode": "car"}
        given = {**self.given(), "commute_modes": ["bicycle"]}
        shortest = lambda: _shortest(judge("xx-x", self.place(car, far), given, ADA), given, ADA)
        self.assertIn("to Far", shortest())
        car["commute"]["accepted"] = "Fine."
        self.assertIn("to Car", shortest())

    def test_an_accepted_way_names_every_limit_and_leaves_the_unknown_open(self):
        given = {"commute_minutes": 45, "commute_modes": ["public transport"], "commute_minutes_by_mode": {"walking": 15}}
        way = lambda **trip: money.commute({"commute": trip}, given)
        self.assertEqual(way(minutes=70, mode="train", accepted="Fine.").state, "unknown")  # how long is the walk?
        car = way(minutes=70, mode="car", accepted="Fine.")
        self.assertEqual(car.state, "passes")
        self.assertIn("70 minutes", car.why)
        self.assertIn("by car", car.why)
        self.assertEqual([way(minutes=70, mode="car", accepted=word).state for word in ("no", False, "")], ["fails"] * 3)


class WhatThePersonDecided(unittest.TestCase):
    def test_a_long_way_passes_only_when_the_person_accepted_it(self):
        trip = {"minutes": 70, "mode": "train", "parts": {"walking": 5, "public transport": 65}}
        self.assertEqual(money.commute({"commute": trip}, limits()).state, "fails")
        found = money.commute({"commute": {**trip, "accepted": "Ada can work in the train."}}, limits())
        self.assertEqual(found.state, "passes")
        self.assertIn("Ada can work in the train.", found.why)
        self.assertEqual(money.commute({"commute": {"mode": "train", "accepted": "Yes."}}, limits()).state, "unknown")  # nobody can accept what nobody knows

    def test_each_person_can_have_an_own_limit_and_an_own_way(self):
        """In a real couple only one drove, and only that one could reach the second university."""
        given = limits(commute_by_person={"bo": {"commute_modes": ["car"], "commute_minutes": 60}})
        far = {"commute": {"minutes": 80, "mode": "bus"}, "commute_by_person": {"bo": {"minutes": 50, "mode": "car"}}}
        self.assertEqual([money.commute(far, given, person).state for person in ("ada", "bo", None)], ["fails", "passes", "fails"])
        place = region("ca-lakemouth")
        place["universities"][0].update(far)
        self.assertEqual({c.commute for c in money.combinations(place, given, {"bo": "Bo"})[:1]}, {"passes"})
        self.assertEqual({c.commute for c in money.combinations(place, given, BOTH)}, {"fails"})

    def test_a_mixed_finding_never_passes(self):
        place = region("ca-lakemouth")
        place["topics"]["language"] = {"verdict": "mixed", "text": "x"}
        self.assertEqual({c.name: c.state for c in judge("ca-lakemouth", place, limits(), BOTH).checks}["Daily life in English"], "unknown")

    def test_a_deposit_that_comes_back_is_not_counted(self):
        place = region("ca-lakemouth")
        before = money.move(place, limits())
        place["once"].append({"what": "Second deposit", "amount": 90000, "comes_back": True})
        self.assertEqual(money.move(place, limits()), before)


class Sums(unittest.TestCase):
    def test_two_people_add_their_pay_and_share_the_costs(self):
        best = money.combinations(region("ca-lakemouth"), limits(), BOTH)[0]
        self.assertEqual(best.home["cost_per_month"], 1850)  # the first home that fits, not the cheaper one before it
        self.assertEqual(best.left, 2350 + 2350 - 1850 - (860 + 210 + 240 + 640))
        self.assertEqual(best.limit, 480)  # 300 EUR at 1.6
        self.assertEqual((best.money, best.missing), ("passes", 0))

    def test_one_person_has_only_their_own_pay(self):
        best = money.combinations(region("ca-lakemouth"), limits(), ADA)[0]
        self.assertEqual(best.left, 2350 - 1850 - 1950)
        self.assertEqual((best.money, best.missing), ("fails", 1930))

    def test_every_combination_is_calculated_and_the_best_is_first(self):
        found = money.combinations(region("gb-harrowmere"), limits(), BOTH)
        self.assertEqual([[u["name"] for u in c.universities.values()] for c in found],
                         [["University of Harrowmere"] * 2, ["University of Harrowmere", "Harrowmere College of Building"]])
        self.assertEqual([c.left for c in found], [100, 0])
        self.assertEqual([c.missing for c in found], [158, 258])

    def test_a_person_works_only_where_a_department_fits(self):
        # Old Mill College has a department for Bo only.
        found = money.combinations(region("ca-lakemouth"), limits(), BOTH)
        self.assertEqual({c.universities["ada"]["name"][:3] for c in found}, {"LKT"})
        self.assertEqual(len(found), 2)

    def test_exactly_the_limit_passes_and_a_little_less_fails(self):
        place = region("ca-lakemouth")
        self.assertEqual(money.combinations(place, limits(money_left_per_month={"amount": 900, "currency": "CAD"}), BOTH)[0].money, "passes")
        best = money.combinations(place, limits(money_left_per_month={"amount": 901, "currency": "CAD"}), BOTH)[0]
        self.assertEqual((best.money, best.missing), ("fails", 1))

    def test_every_amount_is_whole_so_that_the_lines_add_up(self):
        place = region("ca-lakemouth")
        place["universities"][0]["pay"]["net_per_month"] = 2350.4
        place["homes"][1]["cost_per_month"] = 1000.5
        place["costs_per_month"] = [{"what": "a", "amount": 0.4, "sources": ["s1"]}, {"what": "b", "amount": 0.4, "sources": ["s1"]}]
        self.assertEqual(money.combinations(place, limits(), ADA)[0].left, 2350 - 1001 - 0 - 0)


class AMonthAndAYear(unittest.TestCase):
    """The limit is about a normal month or about the average over the year, and everything follows that choice."""
    AVERAGE = {"amount": 300, "currency": "EUR", "counts": "average"}

    def test_both_are_calculated_and_the_chosen_one_is_compared(self):
        for limit, left in ((euros(300), 1210), ({**euros(300), "counts": "normal month"}, 1210), (self.AVERAGE, 1850)):
            best = money.combinations(region("at-falkenquell"), limits(money_left_per_month=limit), BOTH)[0]
            self.assertEqual((best.normal, best.average), (2 * 1930 - 1150 - 1500, 2 * (1930 + 3840 / 12) - 1150 - 1500))
            self.assertEqual(best.left, left)

    def test_the_verdict_the_one_pay_and_the_cure_follow_the_choice(self):
        def best(counts):
            given = limits(money_left_per_month={"amount": 1500, "currency": "EUR", "counts": counts})
            found = money.combinations(region("at-falkenquell"), given, BOTH)[0]
            return found.money, found.missing, found.alone["ada"], money.limit_that_passes(found, region("at-falkenquell"), given)
        self.assertEqual(best("normal month"), ("fails", 290, 1930 - 2650, 1200))
        self.assertEqual(best("average"), ("passes", 0, 2250 - 2650, 1840))

    def test_the_best_combination_follows_the_choice(self):
        place = region("at-falkenquell")
        steady = copy.deepcopy(place["universities"][0])
        steady.update(name="Steady Institute")
        steady["pay"].update(net_per_month=2000, once_a_year=None)
        place["universities"].append(steady)
        names = [money.combinations(place, limits(money_left_per_month=limit), ADA)[0].universities["ada"]["name"] for limit in (euros(-2000), {**self.AVERAGE, "amount": -2000})]
        self.assertEqual(names, ["Steady Institute", "University of Falkenquell"])


class Estimates(unittest.TestCase):
    """One estimate in a sum makes the result an estimate, and a small difference then decides nothing."""

    def state(self, limit: float, **change) -> str:
        place = region("ca-lakemouth")
        place["costs_per_month"][3].update(change)
        return money.combinations(place, limits(money_left_per_month={"amount": limit, "currency": "CAD"}), BOTH)[0].money

    def test_what_is_an_estimate(self):
        for entry, expected in (({"amount": 5, "sources": ["s1"]}, False), ({"amount": 5, "sources": ["s1"], "certainty": "estimate"}, True), ({"amount": 5}, True),
                                ({"amount": 5, "certainty": "official"}, False), ({"amount": 0}, False), (None, False)):
            self.assertEqual(money.is_estimate(entry), expected, entry)

    def test_too_close_to_say_is_neither_a_pass_nor_a_fail(self):
        for change in ({"certainty": "estimate"}, {"sources": []}):
            self.assertEqual([self.state(limit, **change) for limit in (890, 891, 900, 909, 910)], ["passes", "unknown", "unknown", "unknown", "fails"])
        self.assertEqual([self.state(limit) for limit in (899, 900, 901)], ["passes", "passes", "fails"])

    def test_an_estimated_pay_counts_too(self):
        place = region("ca-lakemouth")
        self.assertEqual(money.combinations(place, limits(), BOTH)[0].step, 0)
        place["universities"][0]["pay"]["certainty"] = "estimate"
        self.assertEqual(money.combinations(place, limits(), BOTH)[0].step, 10)

    def test_the_rounding_follows_the_size(self):
        self.assertEqual([money.rounding(v) for v in (None, 950, 2925, 34000, 250000)], [10, 10, 10, 100, 1000])
        self.assertEqual([money.guess(v) for v in (25830, 11450, 430, 7, 0)], [26000, 11000, 430, 7, 0])

    def test_the_move(self):
        place = region("ca-lakemouth")
        place["once"][0]["sources"] = []
        self.assertEqual([money.move(place, limits(savings={"amount": a, "currency": "CAD"})).state for a in (4910, 4911, 4929, 4930)], ["fails", "unknown", "unknown", "passes"])
        self.assertEqual(money.move(place, limits(savings=euros(money.savings_that_pass(place, limits())))).state, "passes")


class TheHome(unittest.TestCase):
    def test_a_home_that_nobody_checked_is_used_and_the_region_does_not_fully_pass(self):
        for value in (None, "remove", "maybe"):
            place = region("ca-lakemouth")
            place["homes"][1]["fits"] = value
            if value == "remove":
                del place["homes"][1]["fits"]
            found = judge("x", place, limits(), BOTH)
            self.assertEqual((found.best.left, found.best.money, found.state), (900, "passes", "unknown"))
            self.assertEqual([c.name for c in found.checks if c.state != "passes"], ["A home that fits"])

    def test_a_home_that_fits_comes_first(self):
        place = region("ca-lakemouth")
        place["homes"][0]["fits"] = None
        self.assertEqual(money.combinations(place, limits(), BOTH)[0].home["cost_per_month"], 1850)


class TheBest(unittest.TestCase):
    """Which university is named as the best, and why."""

    def found(self, change, professors=(), people=None, **given):
        place = region("ca-lakemouth")
        other = copy.deepcopy(place["universities"][0])
        other.update(name="Other University", aliases=["OU"])
        change(other)
        place["universities"] = [place["universities"][0], other]
        return money.combinations(place, limits(money_left_per_month=euros(-1000), **given), people or ADA, professors)

    def names(self, *args, **more) -> list[str]:
        return [c.universities["ada"]["name"][:5] for c in self.found(*args, **more)]

    def professor(self, university: str, **changes) -> dict:
        return {"name": "x", "university": university, "fit": {"ada": {"grade": 4}}, "accepts_students": "unknown", **changes}

    def test_a_certain_amount_comes_before_an_estimate_that_is_only_slightly_higher(self):
        self.assertEqual(self.names(lambda u: u["pay"].update(net_per_month=2400, certainty="estimate")), ["LKT -", "Other"])
        self.assertEqual(self.names(lambda u: u["pay"].update(net_per_month=2400)), ["Other", "LKT -"])
        self.assertEqual(self.names(lambda u: u["pay"].update(net_per_month=2900, certainty="estimate")), ["Other", "LKT -"])

    def test_a_saved_professor_comes_first(self):
        richer = lambda u: u["pay"].update(net_per_month=2900)  # noqa: E731
        self.assertEqual(self.names(richer, [self.professor("the LKT, Department of Physics")]), ["LKT -", "Other"])
        for professor in (self.professor("Other University"), self.professor("LKT", accepts_students="no"), self.professor("LKT", fit={"bo": {"grade": 5}}), self.professor("ALKTA")):
            self.assertEqual(self.names(richer, [professor]), ["Other", "LKT -"], professor)

    def test_the_reason_is_named_when_another_one_leaves_more(self):
        def reason(*args):
            top = money.why_not_the_highest(self.found(*args))
            return top and (top[0].universities["ada"]["name"], top[1])
        self.assertIsNone(reason(lambda u: u["pay"].update(net_per_month=2000)))
        self.assertIsNone(reason(lambda u: None))
        self.assertEqual(reason(lambda u: u["pay"].update(net_per_month=2400, certainty="estimate")), ("Other University", "the pay there is only an estimate"))
        self.assertEqual(reason(lambda u: u["pay"].update(net_per_month=2900), [self.professor("LKT")]), ("Other University", "no professor is saved there"))
        self.assertEqual(reason(lambda u: (u["pay"].update(net_per_month=2900), u["commute"].update(minutes=90))), ("Other University", "the commute fails there"))
        self.assertEqual(reason(lambda u: (u["pay"].update(net_per_month=2900), u["commute"].update(minutes=None))), ("Other University", "the commute there is unknown"))

    def test_unknown_pay_does_not_hide_a_known_calculation(self):
        place = region("ca-lakemouth")
        place["universities"][1]["commute"]["minutes"] = 20  # now only the pay at Old Mill College is missing
        found = judge("x", place, limits(money_left_per_month=euros(5000), commute_minutes_by_mode=None), BOTH)
        self.assertEqual((found.best.left, found.best.money), (900, "fails"))
        # The missing pay could be enough, so nobody can say that the region fails.
        self.assertEqual((found.checks[0].state, found.pay_is_open), ("unknown", ("the pay at Old Mill College",)))
        self.assertEqual(judge("x", place, limits(), BOTH).pay_is_open, ())
        # A known pay is no help when nobody can get there.
        place["universities"][0]["commute"]["minutes"] = 90
        best, other = money.combinations(place, limits(commute_minutes_by_mode=None), {"bo": "Bo"})
        self.assertEqual((best.universities["bo"]["name"], best.left), ("Old Mill College", None))
        self.assertEqual(money.why_not_the_highest([best, other]), (other, "the commute fails there"))


class Unknown(unittest.TestCase):
    """What is missing makes the money unknown, says its name, and never counts as zero."""

    def assert_unknown(self, place: dict, words: str, given: dict | None = None, people: dict | None = None) -> None:
        for combination in money.combinations(place, given or limits(), BOTH if people is None else people):
            self.assertEqual(combination.money, "unknown")
            self.assertNotEqual(combination.state, "passes")
            self.assertEqual(combination.missing, 0)
            self.assertRegex("; ".join(combination.unknown), words)

    def test_unknown_pay(self):
        self.assert_unknown(region("cz-modrohrad"), "the pay at Modrohrad Technical University")

    def test_one_unknown_pay_of_two(self):
        found = money.combinations(region("ca-lakemouth"), limits(commute_minutes=None, commute_minutes_by_mode=None), BOTH)
        self.assertEqual([c.money for c in found], ["passes", "unknown"])
        self.assertIsNone(found[1].left)

    def test_a_number_that_nobody_is_sure_of_is_unknown_pay(self):
        place = region("at-falkenquell")
        place["universities"][0]["pay"]["certainty"] = "unknown"
        self.assert_unknown(place, "the pay at University of Falkenquell")

    def test_a_number_written_as_text_is_unknown(self):
        for change in (lambda p: p["universities"][0]["pay"].update(net_per_month="2250"),
                       lambda p: p["homes"][0].update(cost_per_month="1150"),
                       lambda p: p["costs_per_month"][0].update(amount="700")):
            place = region("at-falkenquell")
            change(place)
            self.assert_unknown(place, "the pay|the cost of")

    def test_missing_parts_of_the_calculation(self):
        for field, words in (("homes", "a home that fits"), ("costs_per_month", "the costs of living"), ("universities", "a university")):
            place = region("at-falkenquell")
            del place[field]
            self.assert_unknown(place, words)

    def test_a_home_that_does_not_fit_is_not_used(self):
        place = region("at-falkenquell")
        place["homes"][0]["fits"] = False
        self.assert_unknown(place, "a home that fits")

    def test_one_unknown_cost(self):
        place = region("at-falkenquell")
        place["costs_per_month"][1]["amount"] = None
        self.assert_unknown(place, "the cost of: Transport")

    def test_an_unknown_exchange_rate(self):
        for rates in ({"CAD": 1}, {"EUR": 0}, {"EUR": None}, None):
            self.assert_unknown({**region("ca-lakemouth"), "rates": rates}, "the exchange rate from EUR to CAD")

    def test_a_limit_that_cannot_be_read_does_not_disappear(self):
        self.assert_unknown(region("at-falkenquell"), "the amount of your money limit", limits(money_left_per_month=euros("300")))

    def test_a_person_without_a_university_does_not_pass_on_the_pay_of_the_other(self):
        place = region("at-falkenquell")
        place["universities"][0]["departments"] = {"ada": ["Institute of Biophysics"]}
        self.assert_unknown(place, "a university with a department that fits Bo")

    def test_nobody_who_searches(self):
        self.assert_unknown(region("at-falkenquell"), "who searches", people={})

    def test_the_example_has_the_form_that_the_pages_expect(self):
        problems: list[str] = []
        for path in (EXAMPLE / "data/regions").glob("*.json"):
            self.assertEqual(shapes.fitting(region(path.stem), shapes.REGION, "", problems), region(path.stem))
        shapes.fitting(limits(), shapes.LIMITS, "", problems)
        self.assertEqual(problems, [])

    def test_an_empty_region(self):
        self.assert_unknown({}, "a home that fits")
        self.assertEqual(judge("x", {}, limits(), BOTH).state, "unknown")


class Limits(unittest.TestCase):
    """The verdict follows every change of a limit."""

    def test_the_money_limit(self):
        place = region("gb-harrowmere")
        self.assertEqual(money.combinations(place, limits(), BOTH)[0].money, "fails")
        self.assertEqual(money.combinations(place, limits(money_left_per_month=euros(100)), BOTH)[0].money, "passes")

    def test_the_named_limit_passes_and_one_more_fails(self):
        for key, people in (("gb-harrowmere", BOTH), ("at-falkenquell", BOTH), ("ca-lakemouth", BOTH)):
            place = region(key)
            needed = money.limit_that_passes(money.combinations(place, limits(), people)[0], place, limits())
            self.assertEqual(money.combinations(place, limits(money_left_per_month=euros(needed)), people)[0].money, "passes", key)
            higher = money.combinations(place, limits(money_left_per_month=euros(needed + (30 if key == "at-falkenquell" else 1))), people)[0]
            self.assertEqual(higher.money, "fails", key)  # Falkenquell has an estimate, so its limit is ten or twenty lower

    def test_without_a_limit_the_pay_must_cover_the_costs(self):
        for none in (None, euros(None)):
            given = limits(money_left_per_month=none)
            self.assertEqual(money.combinations(region("gb-harrowmere"), given, BOTH)[0].money, "passes")
            self.assertEqual(money.combinations(region("ca-lakemouth"), given, ADA)[0].money, "fails")

    def test_the_commute_limit(self):
        lut, mill = region("ca-lakemouth")["universities"]
        self.assertEqual([money.commute(u, limits()).state for u in (lut, mill)], ["passes", "fails"])
        self.assertEqual(money.commute(mill, limits(commute_minutes=52, commute_minutes_by_mode=None)).state, "passes")
        self.assertEqual(money.commute(lut, limits(commute_minutes=20)).state, "fails")
        self.assertEqual(money.commute(mill, limits(commute_minutes=None, commute_minutes_by_mode=None)).state, "passes")

    def test_a_limit_for_one_way_to_travel(self):
        def state(mode, minutes=30, parts=None, **by_mode):
            trip = {"minutes": minutes, "mode": mode, **({"parts": parts} if parts else {})}
            return money.commute({"commute": trip}, limits(commute_modes=None, commute_minutes_by_mode=by_mode)).state
        self.assertEqual([state("walking", minutes, walking=15) for minutes in (15, 16)], ["passes", "fails"])
        self.assertEqual([state("tram", parts={"on foot": part, "tram": 30 - part}, walking=15) for part in (15, 16)], ["passes", "fails"])
        self.assertEqual(state("tram", parts={"tram": 30}, walking=15), "passes")
        self.assertEqual(state("tram", walking=15), "unknown")  # nearly every trip has a part on foot
        self.assertEqual(state("tram", 12, walking=15), "passes")
        self.assertEqual([state("bicycle", minutes, bicycle=15) for minutes in (15, 17)], ["passes", "fails"])
        self.assertEqual([state("tram", bicycle=15), state("tram and bicycle", bicycle=15), state("hoverboard", bicycle=15)], ["passes", "unknown", "unknown"])
        self.assertEqual(state("walking", 50, walking=60), "fails")  # the limit from door to door still holds
        self.assertEqual(state("walking", None, walking=15), "unknown")

    def test_an_unknown_commute_does_not_pass(self):
        for trip in (None, {}, {"minutes": None, "mode": "bus"}, {"minutes": "20", "mode": "bus"}):
            self.assertEqual(money.commute({"commute": trip}, limits()).state, "unknown")
        self.assertEqual(money.commute(None, limits()).state, "unknown")

    def test_the_way_to_travel(self):
        def state(mode, modes=("public transport", "bicycle")):
            return money.commute({"commute": {"minutes": 20, "mode": mode}}, limits(commute_modes=list(modes), commute_minutes_by_mode=None)).state
        self.assertEqual([state(m) for m in ("bus", "Tram and train", "bicycle", "on foot", "public transport")], ["passes"] * 5)
        self.assertEqual([state(m) for m in ("car", "car and train")], ["fails"] * 2)
        self.assertEqual([state(m) for m in ("hoverboard", None)], ["unknown"] * 2)
        for mode in ("cable car", "tram, then cable-car", "train, no car needed", "without a car, by bus", "buses", "coach", "S-Bahn", "U-Bahn", "trolleybus",
                     "railway", "light rail", "streetcar", "ferry", "e-bike", "car-free, on foot"):
            self.assertEqual(state(mode), "passes", mode)
        for mode in ("cable car and car", "car sharing", "bus and motorbike", "taxi", "no bus, by car"):
            self.assertEqual(state(mode), "fails", mode)
        self.assertEqual([state(m, ["cable car"]) for m in ("cable car", "car")], ["passes", "fails"])
        self.assertEqual(state("no car needed"), "unknown")
        self.assertEqual(state("bicycle", ["public transport"]), "fails")
        self.assertEqual(state("hoverboard", ["hoverboard"]), "passes")
        self.assertEqual(state("car", []), "passes")

    def test_a_university_too_far_away_does_not_make_a_region_pass(self):
        place = region("ca-lakemouth")
        far = copy.deepcopy(place["universities"][0])
        far.update(name="Far University", commute={"minutes": 90, "mode": "train"})
        far["pay"]["net_per_month"] = 6000
        place["universities"].append(far)
        self.assertEqual({u["name"][:3] for u in money.combinations(place, limits(), BOTH)[0].universities.values()}, {"LKT"})


class Currencies(unittest.TestCase):
    """A pay, a home and a cost may have a currency of their own."""

    def best(self, place: dict):
        return money.combinations(place, limits(), BOTH)[0]

    def test_each_part_is_converted(self):
        for change, left in ((lambda p: p["universities"][0]["pay"].update(currency="EUR"), 2 * 2350 * 1.6 - 1850 - 1950),
                             (lambda p: p["homes"][1].update(currency="EUR"), 4700 - 1850 * 1.6 - 1950),
                             (lambda p: p["costs_per_month"][0].update(currency="EUR"), 4700 - 1850 - 1950 - 860 * 0.6),
                             (lambda p: p["costs_per_month"][0].update(currency="CAD"), 900)):
            place = region("ca-lakemouth")
            change(place)
            self.assertEqual(self.best(place).left, round(left, 2))

    def test_without_a_rate_it_is_unknown(self):
        for change in (lambda p: p["universities"][0]["pay"].update(currency="DKK"), lambda p: p["homes"][1].update(currency="DKK"),
                       lambda p: p["costs_per_month"][0].update(currency="DKK")):
            place = region("ca-lakemouth")
            change(place)
            self.assertEqual((self.best(place).money, self.best(place).unknown), ("unknown", ("the exchange rate from DKK to CAD",)))


class OnePay(unittest.TestCase):
    def test_what_is_left_when_only_one_has_the_position(self):
        best = money.combinations(region("gb-harrowmere"), limits(), BOTH)[1]  # Ada at the university, and Bo at the college
        self.assertEqual(best.alone, {"ada": 1800 - 2150 - 1350, "bo": 1700 - 2150 - 1350})
        place = region("gb-harrowmere")
        place["universities"][1]["pay"]["net_per_month"] = None
        found = next(c for c in money.combinations(place, limits(), BOTH) if c.left is None)
        self.assertEqual(found.alone, {"ada": -1700, "bo": None})


class TheMove(unittest.TestCase):
    """The costs in `once` are compared with the savings, and they never change the monthly sum."""

    def test_the_savings(self):
        place = region("ca-lakemouth")
        self.assertEqual(money.move(place, limits()).costs, 1850 + 470 + 2600)
        self.assertEqual(money.move(place, limits()).savings, 8000)  # 5,000 EUR at 1.6
        for savings, state, missing in ((3075, "passes", 0), (3074, "fails", 2), (None, "unknown", 0), ("5000", "unknown", 0)):
            found = money.move(place, limits(savings=euros(savings)))
            self.assertEqual((found.state, found.missing), (state, missing))
        self.assertEqual(money.savings_that_pass(place, limits()), 3075)

    def test_the_monthly_sum_stays(self):
        place = region("ca-lakemouth")
        with_move = money.combinations(place, limits(), BOTH)[0].left
        del place["once"]
        self.assertEqual(money.combinations(place, limits(), BOTH)[0].left, with_move)

    def test_what_is_missing_is_unknown(self):
        for once, words in ((None, "the costs of the move"), ([], "the costs of the move"), ([{"what": "Visa", "amount": None}], "the cost of: Visa"),
                            ([{"what": "Visa", "amount": 5, "currency": "USD"}], "the exchange rate from USD to CAD")):
            found = money.move({**region("ca-lakemouth"), "once": once}, limits())
            self.assertEqual((found.state, found.unknown), ("unknown", (words,)))

    def test_it_is_a_limit_of_its_own(self):
        def checks(**changes):
            return {c.name: c.state for c in judge("ca-lakemouth", region("ca-lakemouth"), limits(**changes), BOTH).checks}
        self.assertEqual(checks()["Costs of the move"], "passes")
        self.assertEqual((checks(savings=euros(100))["Costs of the move"], checks(savings=euros(100))["Money each month"]), ("fails", "passes"))
        self.assertNotIn("Costs of the move", checks(savings=None))


class Countries(unittest.TestCase):
    """A country that is ruled out is recognized when it is written in another way."""

    def ruled_out(self, name: str, key: str, country: str, **more) -> bool:
        return excluded(key, {"country": country}, {"excluded_countries": [{"country": name, **more}]}) is not None

    def test_other_ways_to_write_the_same_country(self):
        for name, key, country in (("The Netherlands", "nl-x", "Netherlands"), ("netherlands", "xx-x", "Netherlands"), ("NL", "nl-x", "Netherlands"),
                                   ("USA", "us-x", "United States"), ("U.S.A.", "xx-x", "the United States of America"), ("UK", "gb-x", "Scotland"),
                                   ("Türkiye", "tr-x", "Turkey"), ("Czech Republic", "cz-x", "Czechia"), ("Côte d’Ivoire", "xx-x", "Cote d'Ivoire"),
                                   ("Holland", "nl-x", "Nederland"), ("Great Britain", "uk-x", "")):
            self.assertTrue(self.ruled_out(name, key, country), (name, key, country))

    def test_the_code_decides(self):
        self.assertTrue(self.ruled_out("Österreich", "at-x", "Austria", code="AT"))
        self.assertTrue(self.ruled_out("Netherlands", "nl-x", "Netherlands", code="not a code"))
        self.assertFalse(self.ruled_out("Australia", "at-x", "Austria", code="AU"))

    def test_other_countries_stay(self):
        for name, key, country in (("Australia", "at-x", "Austria"), ("England", "gb-x", "United Kingdom"), ("", "nl-x", "Netherlands"), ("Atlantis", "ca-x", ""),
                                   ("Ireland", "gb-x", "Northern Ireland")):
            self.assertFalse(self.ruled_out(name, key, country), (name, key, country))

    def test_a_name_that_looks_alike_gives_a_warning(self):
        def warnings(name, key, country, **more):
            return doubts({key: {"country": country}}, {"excluded_countries": [{"country": name, **more}]})
        for case in (("Irland", "ie-x", "Ireland"), ("England", "gb-x", "United Kingdom"), ("Australia", "at-x", "Austria"), ("Ireland", "gb-x", "Northern Ireland")):
            self.assertEqual(len(warnings(*case)), 1, case)
            self.assertIn(case[1], warnings(*case)[0])
        self.assertEqual(warnings("The Netherlands", "nl-x", "Netherlands"), [])
        self.assertEqual(warnings("Atlantis", "ca-x", "Canada"), [])
        self.assertEqual(warnings("everything outside Europe and Canada", "ca-x", "Canada"), [])
        self.assertEqual(warnings("Australia", "at-x", "Austria", code="AU"), [])


class Judged(unittest.TestCase):
    """All limits of a region together."""

    def failing(self, place: dict, given: dict | None = None) -> list[str]:
        return [check.name for check in judge("x", place, given or limits(), BOTH).checks if check.state == "fails"]

    def test_the_examples(self):
        self.assertEqual({key: (judge(key, region(key), limits(), BOTH).state, self.failing(region(key)))
                          for key in ("ca-lakemouth", "gb-harrowmere", "cz-modrohrad", "at-falkenquell")},
                         {"ca-lakemouth": ("passes", []), "gb-harrowmere": ("fails", ["Money each month"]), "cz-modrohrad": ("unknown", []),
                          "at-falkenquell": ("fails", ["Daily life in English"])})

    def test_a_wish_never_fails_and_a_limit_does(self):
        given = limits()
        self.assertEqual(self.failing(region("ca-lakemouth"), given), [])  # the winter is bad, and it is a wish
        next(t for t in given["topics"] if t["id"] == "winter")["kind"] = "limit"
        self.assertEqual(self.failing(region("ca-lakemouth"), given), ["Not too dark in winter"])

    def test_a_country_that_is_written_differently_fails(self):
        for name in ("canada", "The Canada", "CA"):
            self.assertEqual(judge("ca-lakemouth", region("ca-lakemouth"), limits(excluded_countries=[{"country": name}]), BOTH).state, "fails", name)

    def test_a_limit_that_nobody_looked_at_is_unknown(self):
        given = limits(topics=[{"id": "health", "name": "Health care", "kind": "limit"}])
        self.assertEqual(judge("x", region("ca-lakemouth"), given, BOTH).state, "unknown")

    def test_a_topic_may_have_the_name_of_the_money(self):
        given = limits(topics=[{"id": "language", "name": "Money each month", "kind": "limit"}])
        self.assertTrue(judge("x", region("at-falkenquell"), given, BOTH).fails_other_than_money)
        self.assertFalse(judge("x", region("gb-harrowmere"), given, BOTH).fails_other_than_money)

    def test_the_permit_and_a_country_that_is_ruled_out(self):
        place = region("ca-lakemouth")
        self.assertEqual(self.failing(place, limits(excluded_countries=[{"country": "Canada", "why": "too dark"}])), ["Country that you ruled out"])
        place["permit"]["possible"] = "no"
        self.assertEqual(self.failing(place), ["Permit"])
        del place["permit"]
        self.assertEqual(judge("x", place, limits(), BOTH).state, "unknown")


if __name__ == "__main__":
    unittest.main()
