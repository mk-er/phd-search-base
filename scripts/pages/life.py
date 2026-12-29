"""results/life.html: what life would be like, for the decision "which regions should be watched?".

The page is calculated from the saved numbers each time, so it follows every change in people/limits.json. This file
holds the tables at the top. region_section.py writes the part about one region.
"""
from __future__ import annotations

from pages import money
from pages.judge import Judged, is_rough, select, verdict
from pages.money import FAILS, UNKNOWN
from pages.region_section import counts, section
from pages.region_words import RegionWords, sentence, trip, universities, words_of
from pages.style import amount, badge, day, page, table, text


def _commute_in_words(limits: dict) -> str:
    words = [text(f"by {' or '.join(limits['commute_modes'])}")] if limits.get("commute_modes") else []
    if limits.get("commute_minutes") is not None:
        words.append(f"at most {text(limits['commute_minutes'])} minutes from door to door")
    words += [text(f"at most {most} minutes {money.way(name)}") for name, most in (limits.get("commute_minutes_by_mode") or {}).items() if most is not None]
    return ", ".join(words)


def _limits_in_words(limits: dict, people: dict) -> str:
    left, savings = limits.get("money_left_per_month") or {}, limits.get("savings") or {}
    if left.get("amount") is None:
        out = ["Money left each month: you set no limit, so the pay only has to cover the costs."]
    else:
        least = f"at least {amount(money.number(left['amount']), left.get('currency'))}"
        out = [f"Money left: {least} each month on average over the year. Extra payments, such as holiday pay, count."
               if left.get("counts") == money.AVERAGE else f"Money left: {least} in a normal month. Extra payments of a year, such as holiday pay, do not count."]
    if savings.get("amount") is not None:
        out.append(f"Savings for the move: {amount(money.number(savings['amount']), savings.get('currency'))}. The costs of the move must not be higher.")
    ways: dict[str, list[str]] = {}
    for key, name in people.items():
        ways.setdefault(_commute_in_words(money.limits_of(limits, key)), []).append(text(name))
    out += [f"Commute{'' if len(ways) == 1 else ' of ' + ' and '.join(names)}: {words}." for words, names in ways.items() if words]
    names = [str(t.get("name")) for t in limits.get("topics") or [] if t.get("kind") != "wish"]
    if names:
        out.append(f"Topics that must be fine: {text(', '.join(names))}.")
    countries = [str(c.get("country")) for c in limits.get("excluded_countries") or []]
    if countries:
        out.append(f"Countries that you ruled out: {text(', '.join(countries))}.")
    out.append("A residence permit must be possible, and a home that fits must be known.")
    first, last = limits.get("earliest_start"), limits.get("latest_start")
    if first or last:
        when = " and ".join(part for part in (f"not before {day(first)}" if first else "", f"not after {day(last)}" if last else "") if part)
        out.append(f"Start: {when}. This page does not check it, because the start depends on the post.")
    return "<ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>"


def _shortest(judged: Judged, limits: dict, people: dict) -> str:
    """The shortest commute that each person could have. One that you accept comes before a shorter one that you do not."""
    lines = []
    for key, name in people.items():
        options = [(money.rank(money.commute(u, limits, key).state), minutes, n, u) for n, u in enumerate(money.places(judged.region, key))
                   if (minutes := money.number(money.trip_of(u, key).get("minutes"))) is not None]
        if options:
            u = min(options)[3]
            way = money.commute(u, limits, key)
            lines.append((name, f"{trip(u, key)}, to {text(u.get('name'))}<br>{badge(way.state)}" + (f" {text(way.why)}" if way.state == money.PASSES else "")))
        else:
            lines.append((name, badge(UNKNOWN)))
    if len({words for _, words in lines}) == 1:
        return lines[0][1]
    return "<br>".join(f"{text(name)}: {words}" for name, words in lines)


def _money_cell(j: Judged, limits: dict, people: dict) -> str:
    """What is left with the best combination, both in a normal month and on average when they differ."""
    r, best = words_of(j, limits), j.best
    if best.left is None or best.limit is None:
        lines = [sentence(r, best)]
    else:
        lines = [f"<strong>{r.both(best.left, best.step)}</strong> {r.when}",
                 f"{badge(UNKNOWN)} Not enough with this pay. Missing: {text('; '.join(j.pay_is_open))}." if j.pay_is_open
                 else badge(best.money, "too close to say" if best.close else "")]
    small = []
    if best.normal != best.average:
        small.append(f"{r.both(best.average, best.step)} on average over the year" if r.counts == money.NORMAL_MONTH else f"{r.both(best.normal, best.step)} in a normal month")
    small.append(universities(best, people))
    one_pay = [f"{text(people[key])} {r.amount(rest, best.step)}" for key, rest in best.alone.items() if rest is not None] if len(people) > 1 else []
    if one_pay:
        small.append("With only one pay: " + ", ".join(one_pay))
    return "<br>".join(lines) + f'<br><span class="muted small">{"<br>".join(small)}</span>'


def _name(key: str, region: dict, linked: bool = True) -> str:
    name = f"<strong>{text(region.get('name'))}</strong>"
    return (f'<a href="#{text(key)}">{name}</a>' if linked else name) + f', {text(region.get("country"))}<br><span class="muted">{text(region.get("status"))}</span>'


def _wishes(region: dict, wishes: list[dict]) -> str:
    """The wishes in groups, the worst first, so that a long list stays easy to read."""
    groups = [(word, [str(w.get("name")) for w in wishes if verdict(region, w) == word]) for word in ("bad", "mixed", UNKNOWN, "ok", "good")]
    return "<br>".join(f"<strong>{word}</strong>: {text('; '.join(names))}" for word, names in groups if names)


def _comparison(judged: list[Judged], limits: dict, people: dict) -> str:
    rows, wishes = [], [topic for topic in limits.get("topics") or [] if topic.get("kind") == "wish"]
    for j in judged:
        permit = (j.region.get("permit") or {}).get("possible")
        rows.append([
            _name(j.key, j.region), _money_cell(j, limits, people), _shortest(j, limits, people),
            badge(permit if permit in ("yes", "no") else UNKNOWN, {"yes": "possible", "no": "not possible"}.get(permit, UNKNOWN)),
            counts(j), _wishes(j.region, wishes)])
    head = ["Region", "Money left", "Shortest commute", "Permit", "Your limits", "Your wishes"]
    return table(head if wishes else head[:-1], rows if wishes else [row[:-1] for row in rows], wide=True)


def _cures(j: Judged, limits: dict) -> tuple[list[str], list[str]]:
    """What is missing in a region that fails only because of money, and what would let it pass."""
    r, best, move, missing, cures = words_of(j, limits), j.best, j.move, [], []
    limit, savings = limits.get("money_left_per_month") or {}, limits.get("savings") or {}
    if best.money == FAILS:
        missing.append(f"<strong>{r.both(best.missing, best.step)}</strong> {r.when}")
        needed = money.limit_that_passes(best, j.region, limits)
        if best.left < 0:
            cures.append(f"{'No limit helps, because the' if r.has_limit else 'The'} pay does not cover the costs. "
                         f"You would need {r.both(max(-best.left, best.step), best.step)} each month from somewhere else.")
        elif needed < 0:
            cures.append(f"The pay is an estimate, and only {r.both(best.left, best.step)} is left. So no limit passes for certain until the pay is known.")
        else:
            cures.append(f"A limit of <strong>{amount(needed, limit.get('currency'))}</strong> in place of {amount(limit['amount'], limit.get('currency'))}")
        if r.counts == money.NORMAL_MONTH and best.average - best.limit >= best.margin:
            cures.append(f"Or a limit for the average over the year: there, {r.both(best.average, best.step)} is left.")
    if move.state == FAILS:
        missing.append(f"<strong>{r.both(move.missing, move.step)}</strong> for the move")
        cures.append(f"Savings of <strong>{amount(money.savings_that_pass(j.region, limits), savings.get('currency'))}</strong> "
                     f"in place of {amount(savings['amount'], savings.get('currency'))}")
    open_questions = [check.name for check in j.checks if check.state == UNKNOWN]
    if open_questions:
        cures.append(f"Still unknown: {text(', '.join(open_questions))}")
    return missing, cures


def _too_little_money(judged: list[Judged], limits: dict) -> str:
    """The regions that fail only because of money, with the limit or the savings that would let each of them pass."""
    rows = []
    for j in judged:
        r, (missing, cures) = words_of(j, limits), _cures(j, limits)
        rows.append([_name(j.key, j.region), "<br>".join(missing), "<br>".join(cures), r.both(j.best.left, j.best.step), r.limit(j.best.limit)])
    return table(["Region", "Missing", "What would let it pass", "Money left", "What must be left"], rows, wide=True)


def _rough_guesses(regions: dict[str, dict], limits: dict, people: dict, professors: list[dict]) -> str:
    """The regions without a life check. They are never compared with a limit, and their numbers are rounded more."""
    rows = []
    for key, region in regions.items():
        r = RegionWords(key, region, limits)
        best = money.combinations(region, limits, people, [p for p in professors if p.get("region") == key])[0]
        used = [((u or {}).get("name") or "A university", money.pay(region, u), ((u or {}).get("pay") or {}).get("basis")) for u in {id(u): u for u in best.universities.values()}.values()]
        used += [(best.home.get("what"), money.value(region, best.home, "cost_per_month"), best.home.get("note"))] if best.home else [("A home", None, "")]
        used += [(item.get("what"), money.value(region, item), item.get("note")) for item in region.get("costs_per_month") or []] or [("The costs of living", None, "")]
        assumed = "".join(f"<li>{text(what)}: {'unknown' if value is None else 'about ' + r.amount(money.guess(value))}"
                          f"{f'<br><span class=muted>{text(note)}</span>' if note else ''}</li>" for what, value, note in used)
        rows.append([_name(key, region, linked=False), f"{r.both(best.left, 10 * (best.step or 10))} {r.when}" if best.left is not None else "unknown",
                     f"<details><summary>The assumptions</summary><ul>{assumed}</ul></details>"])
    return table(["Region", "Money left, a rough guess", "Behind the guess"], rows)


# ---------------------------------------------------------------- the page

def render(regions: dict[str, dict], limits: dict, people: dict[str, str], others: list[dict], professors: list[dict] = ()) -> str:
    compared, too_little, back = select(regions, limits, people, professors)
    out = ["<p><strong>Which of these regions should be watched for open PhD positions? Tell your agent their names.</strong></p>",
           "<p>These are your limits. When you change one, tell your agent. The page is then calculated again, and a region that failed can pass.</p>",
           _limits_in_words(limits, people)]
    if len(people) > 1 or others:
        out.append("<p>The home and the costs are for everyone who lives together."
                   + (f" The pay of {text(' and '.join(people.values()))} is added." if len(people) > 1 else "")
                   + (" The pay of a person who moves along but does not search is not counted, because it is not certain." if others else "") + "</p>")
    out += ["<h2>Comparison</h2>", _comparison(compared, limits, people) if compared else "<p>No region is chosen for the life check yet.</p>"]
    if too_little:
        has_limit = (limits.get("money_left_per_month") or {}).get("amount") is not None
        out += [f"<h2>Too little money{' with your current limit' if has_limit else ''}</h2>",
                "<p>These regions fail only because of money. Nothing else is known to fail. The table says what would let each of them pass.</p>",
                _too_little_money(too_little, limits)]
    if back:
        out += ["<h2>Put aside, but nothing fails now</h2>",
                "<p>You did not choose these regions, or you dropped them. Nothing is known to fail with your limits of today. "
                "Tell your agent if one should come back.</p>",
                "<ul>" + "".join(f'<li><a href="#{text(j.key)}">{text(j.region.get("name"))}</a> ({text(j.region.get("status"))}): '
                                 f"{text(j.region.get('status_why') or 'the reason was not saved')}</li>" for j in back) + "</ul>"]
    rough = {key: region for key, region in regions.items() if is_rough(region)}
    if rough:
        out += ["<h2>Rough guesses, not checked</h2>",
                "<p>Nobody has done the life check for these regions. The numbers are quick guesses, so they are rounded and not compared with your limits. "
                "Tell your agent when one of them deserves the life check.</p>", _rough_guesses(rough, limits, people, professors)]
    shown = {j.key: j for j in compared + too_little + back}
    out += [section(j, limits, people) for j in shown.values()]
    return page("Life check", *out)
