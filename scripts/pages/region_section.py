"""One region of the life check in detail: the calculation line by line, the move, the topics, the universities, the
homes, the permit and the sources."""
from __future__ import annotations

from pages import money
from pages.judge import SET_ASIDE, Judged, verdict
from pages.money import FAILS, PASSES, UNKNOWN
from pages.region_words import RegionWords, sentence, trip, universities, words_of
from pages.style import amount, badge, day, link, table, text

_CERTAINTY = {"official": "Official number", "estimate": "Estimate"}


def counts(judged: Judged) -> str:
    """How many limits hold, fail or are unknown, with the names of those that do not hold."""
    out = []
    for state, word in ((FAILS, "fail"), (UNKNOWN, "unknown"), (PASSES, "hold")):
        names = [check.name for check in judged.checks if check.state == state]
        if names:
            word = word + "s" if len(names) == 1 and state != UNKNOWN else word
            out.append(badge(state, f"{len(names)} {word}") + ("" if state == PASSES else " " + text(", ".join(names))))
    return "<br>".join(out)


def _sum_table(rows: list[tuple], total: tuple, after: list[tuple] = ()) -> str:
    """A calculation: rows of (what, amount, note), the total, and what comes after it. All of them are HTML."""
    def row(what: str, value: str, note: str = "", kind: str = "") -> str:
        return f'<tr{kind}><td>{what}{f"<br><span class=muted>{note}</span>" if note else ""}</td><td class="num">{value}</td></tr>'
    return ('<div class="box"><table><tbody>' + "".join(row(*r) for r in rows) + row(*total, kind=' class="sum"')
            + "".join(row(*r) for r in after) + "</tbody></table></div>")


def _calculation(j: Judged, limits: dict, people: dict) -> str:
    """The best combination, line by line: a normal month, then the extra payments of a year and the average."""
    r, best, rows, after = words_of(j, limits), j.best, [], []
    for key, university in best.universities.items():
        who = f" of {text(people[key])}" if len(people) > 1 else ""
        if university is None:
            rows.append((f"Pay{who}", "unknown", f"No university with a department that fits {text(people[key])} is known here."))
            continue
        found, net = university.get("pay") or {}, money.pay(j.region, university)
        notes = ["an estimate" if found.get("certainty") == "estimate" else "", r.converted(found, "net_per_month")]
        rows.append((f"Pay{who} at {text(university.get('name'))}{r.refs(found) if net is not None else ''}", r.amount(net), ", ".join(filter(None, notes))))
        if net is not None and "once_a_year" in found:
            extra = money.pay(j.region, university, "once_a_year")
            after.append((f"Extra payments of a year{who}", r.amount(extra), "not counted, because the amount is unknown" if extra is None
                          else f"after tax, such as holiday pay; one twelfth is {r.amount(money.whole(extra / 12))}"))
    if best.home:
        what, value, note = r.cost(best.home, "Home: ", "cost_per_month")
        rows.append((what + ("" if best.home.get("fits") is True else f" {badge(UNKNOWN, 'unknown whether it fits')}"), value, note))
    else:
        rows.append(("Home", "unknown", "No home that fits is known."))
    rows += [r.cost(item) for item in j.region.get("costs_per_month") or []] or [("Costs of living", "unknown", "")]
    if after or best.counts == money.AVERAGE:
        after.append(("<strong>Left on average over the year</strong>", f"<strong>{r.amount(best.average, best.step)}</strong>", "" if after else "No extra payments are saved."))
    after.append((f"Your limit, {r.when}" if r.has_limit else "You set no limit, so the pay only has to cover the costs", r.limit(best.limit)))
    out = [_sum_table(rows, ("Left in a normal month", r.amount(best.normal, best.step)), after)]
    if best.step and best.left is not None:
        out.append(f'<p class="small muted">Some of these numbers are estimates or have no source. So the results are rounded to {r.amount(best.step)}.</p>')
    return "".join(out)


def _fold(summary: str, content: str) -> str:
    """Details that open with a click. In three trials, people read the results and stopped at a long page."""
    return f"<details><summary>{summary}</summary>{content}</details>" if content else ""


def _money_result(j: Judged, limits: dict) -> str:
    """Whether the money is enough, in a sentence."""
    out = f"<p>{sentence(words_of(j, limits), j.best)}</p>"
    if j.pay_is_open:
        out += f"<p>{badge(UNKNOWN)} Another university could be enough. Missing: {text('; '.join(j.pay_is_open))}.</p>"
    return out


def _best_combination(j: Judged, limits: dict, people: dict) -> str:
    """Which combination is calculated, and why it is not the one with the most money."""
    if len(j.combinations) == 1:
        return ""
    r, out = words_of(j, limits), f"With the best combination of universities: {universities(j.best, people)}."
    if higher := money.why_not_the_highest(j.combinations):
        top, reason = higher
        out += f" More is left with {universities(top, people)} ({r.both(top.left, top.step)}), but {reason}."
    return f"<p>{out}</p>"


def _one_pay(j: Judged, limits: dict, people: dict) -> str:
    """What is left when only one of the people has the position. The home and the costs stay the same."""
    if len(people) < 2:
        return ""
    r, best, items = words_of(j, limits), j.best, []
    for key, left in best.alone.items():
        meaning = ("" if None in (left, best.limit) else " The pay does not cover the home and the costs." if left < 0
                   else " This is too close to say whether it is enough." if abs(left - best.limit) < best.margin
                   else " This is less than your limit." if left < best.limit else " This is enough.")
        items.append(f"<li>Only {text(people[key])}: <strong>{r.both(left, best.step)}</strong>.{meaning}</li>")
    return (f"<p>You may not all start in the same month. This is left {r.when} when only one person has the position, with the same home and the same costs:</p>"
            "<ul>" + "".join(items) + "</ul>")


def _move(j: Judged, limits: dict) -> str:
    """The costs that are paid once, compared with the savings."""
    r, move, items, savings = words_of(j, limits), j.move, j.region.get("once") or [], limits.get("savings") or {}
    if savings.get("amount") is None:
        words = "You named no savings, so the costs are not compared with them." if items else "Nobody has looked at the costs of the move yet."
    elif move.close:
        words = f"{badge(UNKNOWN, 'too close to say')} Your savings are about as high as the costs, and some of the costs are estimates."
    elif move.state == UNKNOWN:
        words = f"{badge(UNKNOWN)} Missing: {text('; '.join(move.unknown))}."
    elif move.state == FAILS:
        words = f"{badge(FAILS)} {r.both(move.missing, move.step)} is missing."
    else:
        words = f"{badge(PASSES)} Your savings pay for the move, and {r.both(move.savings - move.costs, move.step)} is left of them."
    back = [r.cost(item, sign=1) for item in items if item.get("comes_back")]
    later = "".join(f"<p>You pay this at the start too, and it comes back later, so it is not counted above: {what}, <strong>{value}</strong>"
                    f"{f' ({note})' if note else ''}.</p>" for what, value, note in back)
    own = "" if savings.get("currency") == j.region.get("currency") or move.savings is None else f" ({amount(savings['amount'], savings.get('currency'))})"
    return f"<p>{words}</p>" + _fold("The costs of the move, line by line", _sum_table(
        [r.cost(item, sign=1) for item in items if not item.get("comes_back")], ("Costs of the move", r.amount(move.costs, move.step)),
        [("Your savings", r.amount(move.savings) + own)] if savings.get("amount") is not None else []) + later if items else "")


def _other_combinations(j: Judged, limits: dict, people: dict) -> str:
    if len(j.combinations) == 1:
        return ""
    r, extras = words_of(j, limits), any(c.average != c.normal for c in j.combinations)
    rows = [[universities(c, people), r.both(c.normal, c.step), *([r.both(c.average, c.step)] if extras else []), sentence(r, c), badge(c.commute)]
            for c in j.combinations]
    head = ["Universities", "Left in a normal month", *(["Left on average over the year"] if extras else []), "Money", "Commute"]
    return _fold(f"Every combination of universities ({len(rows)})", table(head, rows, wide=extras))


def _pay(r: RegionWords, university: dict) -> str:
    """The pay of a university, with the extra payments of a year and where the number comes from."""
    found, net = university.get("pay") or {}, money.pay(r.region, university)
    if net is None:
        return f'<strong>unknown</strong><br><span class="muted">{text(found.get("basis"))}</span>'
    extra, lines = money.pay(r.region, university, "once_a_year"), []
    if extra:
        lines.append(f"And {r.both(extra)} of extra payments a year, so {r.both(money.whole(net + extra / 12))} on average.")
    details = [f"{r.converted(found, 'net_per_month')}. " if r.converted(found, "net_per_month") else "",
               text(f"{_CERTAINTY.get(found.get('certainty'), 'Number of unknown certainty')} for {found['year']}. ") if found.get("year") else "",
               text(f"The position lasts {found['duration_years']} years. ") if found.get("duration_years") else "", text(found.get("basis"))]
    return f'<strong>{r.both(net)}</strong>{r.refs(found)}<br>{" ".join(lines)}{"<br>" if lines else ""}<span class="muted">{"".join(details)}</span>'


def _university_table(j: Judged, limits: dict, people: dict) -> str:
    r, rows = words_of(j, limits), []
    for u in j.region.get("universities") or []:
        ways = {}
        for key, name in people.items():
            way, sources = money.commute(u, limits, key), r.refs(money.trip_of(u, key)) if money.trip_of(u, key) else ""
            ways.setdefault(f"{trip(u, key)}{sources}<br>{badge(way.state)} {text(way.why)}", []).append(text(name))
        if not u.get("departments"):
            departments = "not looked up yet"
        else:
            departments = "<br>".join((f"{text(people[key])}: " if len(people) > 1 else "") + text(", ".join(names))
                                      for key, names in u["departments"].items() if key in people and names) or "none that fits"
        rows.append([
            f'<strong>{text(u.get("name"))}</strong><br><span class="muted">{text(", ".join(u.get("cities") or []))}</span>', departments, _pay(r, u),
            "<br>".join(words if len(ways) == 1 else f"{' and '.join(names)}: {words}" for words, names in ways.items())])
    if not rows:
        return "<p>unknown</p>"
    return table(["University", "Departments that fit", "Net pay in a normal month", "Commute"], rows, wide=True)


def _homes(j: Judged, limits: dict) -> str:
    r, items = words_of(j, limits), []
    for home in j.region.get("homes") or []:
        fits = badge("yes", "fits") if home.get("fits") is True else badge("no", "does not fit") if home.get("fits") is False else badge(UNKNOWN, "unknown whether it fits")
        used = " <strong>Used in the calculation.</strong>" if home is j.best.home else ""
        _, _, note = r.cost(home, field="cost_per_month")
        note = f'<br><span class="muted">{note}</span>' if note else ""
        items.append(f"<li>{text(home.get('what'))}: {r.both(money.value(j.region, home, 'cost_per_month'))} each month{r.refs(home)} {fits}{used}{note}</li>")
    return "<ul>" + "".join(items) + "</ul>" if items else "<p>unknown</p>"


def _topics(j: Judged, limits: dict) -> str:
    """Every topic of the person, also those that nobody has looked at, and then what else is saved for the region."""
    r, found = words_of(j, limits), j.region.get("topics") or {}
    asked = {topic.get("id"): topic for topic in limits.get("topics") or []}
    rows = []
    for key in [*asked, *(key for key in found if key not in asked)]:
        topic, answer = asked.get(key, {}), found.get(key) or {}
        kind = "not on your list" if key not in asked else "wish" if topic.get("kind") == "wish" else "limit"
        words = text(answer["text"]) + r.refs(answer) if answer.get("text") else "Nobody has looked at this yet."
        note = f'<br><span class="muted">{text(topic["note"])}</span>' if topic.get("note") else ""
        rows.append([f"<strong>{text(topic.get('name') or key)}</strong>{note}", kind, badge(verdict(j.region, {"id": key})), words])
    return table(["Topic", "Kind", "Verdict", "What we found"], rows) if rows else "<p>You named no topics.</p>"


def _sources(j: Judged) -> str:
    items = [f'<li id="{text(j.key)}-{n}">{link(text(s.get("title") or s.get("url")), s.get("url"))}, read on {day(s.get("read"))}</li>'
             for n, s in enumerate(j.region.get("sources") or [], 1)]
    return "<ol>" + "".join(items) + "</ol>" if items else "<p>No sources are saved.</p>"


def section(j: Judged, limits: dict, people: dict) -> str:
    region, r = j.region, words_of(j, limits)
    permit = region.get("permit") or {}
    possible = permit.get("possible")
    missing = [u for c in j.combinations for u in c.unknown] + (list(j.move.unknown) if (limits.get("savings") or {}).get("amount") is not None else [])
    unknown = list(dict.fromkeys([str(u) for u in region.get("unknown") or []] + [u[0].upper() + u[1:] for u in missing]))
    if j.best.home and j.best.home.get("fits") is not True:
        unknown.insert(0, f"Whether the home fits: {j.best.home.get('what') or 'no name'}")
    about = [u for u in region.get("universities") or [] if u.get("about")]  # here the names appear for the first time
    why_aside = region.get("status_why") if region.get("status") in SET_ASIDE else None
    return "".join([
        f'<section class="card" id="{text(j.key)}"><h2>{text(region.get("name"))}, {text(region.get("country"))}</h2>',
        f"<p>{badge(PASSES, 'all your limits hold') if j.state == PASSES else counts(j)}</p>",
        f"<p>{text(region.get('why'))}</p>",
        f'<p class="small muted">Status: {text(region.get("status"))}{f" ({text(why_aside)})" if why_aside else ""}. Checked on {day(region.get("checked"))}.</p>',
        "<ul>" + "".join(f"<li><strong>{text(u.get('name'))}</strong>: {text(u['about'])}</li>" for u in about) + "</ul>" if about else "",
        "<h3>What is unknown</h3>",
        "<ul>" + "".join(f"<li>{text(u)}</li>" for u in unknown) + "</ul>" if unknown else "<p>Nothing is marked as unknown.</p>",
        "<h3>Money</h3>",
        _best_combination(j, limits, people), _money_result(j, limits), _one_pay(j, limits, people),
        _fold("The calculation, line by line", _calculation(j, limits, people)), _other_combinations(j, limits, people),
        "<h3>Costs of the move</h3>", _move(j, limits),
        "<h3>Topics that matter to you</h3>", _topics(j, limits),
        "<details><summary>Universities, homes and the residence permit</summary>",
        "<h3>Universities within reach</h3>", _university_table(j, limits, people),
        "<h3>Homes</h3>", _homes(j, limits),
        "<h3>Residence permit</h3>",
        f"<p>{badge(possible if possible in ('yes', 'no') else UNKNOWN, {'yes': 'possible', 'no': 'not possible'}.get(possible, UNKNOWN))} "
        f"{text(permit.get('text'))}{r.refs(permit) if permit.get('text') else ''}</p>",
        "</details><details><summary>Sources</summary>", _sources(j), "</details></section>"])
