"""results/regions.html: the short list for the decision "which regions deserve a closer look?"."""
from __future__ import annotations

from pages.countries import excluded
from pages.judge import SET_ASIDE, is_rough
from pages.money import number
from pages.style import badge, day, grade, link, page, text

SHOWN = 5  # professors on a card; the others are folded below them
_STATUS = {"found": "found, waits for your decision", "chosen": "chosen for the life check", "watched": "watched every day"}
_ROUGH = "rough guess, not checked"
_ACCEPTS_ORDER = {"yes": 0, "unknown": 1, "no": 2}


def _grade(professor: dict, person: str) -> float:
    """The grade for this person, and 0 when the professor does not fit them or has no grade yet."""
    return number(((professor.get("fit") or {}).get(person) or {}).get("grade")) or 0


def _accepts(professor: dict) -> str:
    found = professor.get("accepts_students")
    return found if found in _ACCEPTS_ORDER else "unknown"


def _best(professors: list[dict], people: dict) -> list[dict]:
    """The professors, best first. Those who take no students come last."""
    return sorted(professors, key=lambda p: (_accepts(p) == "no", -max((_grade(p, k) for k in people), default=0),
                                             -sum(_grade(p, k) for k in people), _ACCEPTS_ORDER[_accepts(p)], str(p.get("name"))))


def region_order(professors: list[dict], people: dict) -> tuple:
    """The sort key of a region. The best region has good grades for everyone who searches, so the person with the
    worst best grade decides, and a region that has nobody for one person comes after all that have somebody for each.
    A professor who takes no students does not count."""
    open_to = [p for p in professors if _accepts(p) != "no"]
    top = [sorted((_grade(p, k) for p in open_to), reverse=True)[:SHOWN] for k in people]
    best = [grades[0] if grades else 0 for grades in top]
    return (sum(b == 0 for b in best), -min(best, default=0), -sum(best), -sum(map(sum, top)))


def _for_the_card(professors: list[dict], people: dict) -> tuple[list[dict], list[dict]]:
    """The professors to show and those to fold. The best one for each person is always shown."""
    ordered = _best(professors, people)
    firsts = [max(ordered, key=lambda p: (_accepts(p) != "no" and _grade(p, k) > 0, _grade(p, k)), default=None) for k in people]
    shown = []
    for p in [p for p in firsts if p is not None]:
        if not any(p is s for s in shown):  # the best for two people may be the same professor
            shown.append(p)
    for p in ordered:
        if len(shown) < SHOWN and not any(p is s for s in shown):
            shown.append(p)
    return [p for p in ordered if any(p is s for s in shown)], [p for p in ordered if not any(p is s for s in shown)]


def _professor(p: dict, people: dict, named: bool = True) -> str:
    """One professor. `named` says for whom each grade is."""
    fits = {k: f for k, f in (p.get("fit") or {}).items() if k in people}
    out = [f"<li><p><strong>{text(p.get('name'))}</strong>"
           + "".join(f", {text(p[field])}" for field in ("group", "university") if p.get(field)) + "</p>"]
    for key, fit in fits.items():
        who = f"For {text(people[key])}: " if named and len(people) > 1 else ""
        out.append(f"<p>{who}{grade(fit.get('grade'))} {text(fit.get('why'))}</p>")
    if not fits:
        out.append(f"<p>{grade(None)}</p>")
    facts = [fact for fact in p.get("facts") or [] if isinstance(fact, str)]
    if facts:
        out.append("<ul>" + "".join(f"<li>{text(fact)}</li>" for fact in facts) + "</ul>")
    accepts = _accepts(p)
    # Most groups say nothing about open places. That is normal, so it stands there quietly.
    said = {"yes": "Accepts students: <strong>yes</strong>.", "no": "Accepts students: <strong>no</strong>."}.get(accepts, "Open places: not known.")
    out.append(f"<p{' class=\"small muted\"' if accepts == 'unknown' else ''}>{said} {text(p.get('accepts_evidence'))}</p>")
    links = [link(text(entry.get("title") or entry.get("url")), entry.get("url")) for entry in p.get("links") or []]
    themes = f"Works on {text(', '.join(p['themes']))}. " if p.get("themes") else ""
    out.append(f'<p class="small muted">{themes}{" · ".join(links + ["Checked on " + day(p.get("checked"))])}</p></li>')
    return "".join(out)


def _professors(professors: list[dict], people: dict, everyone: list[dict]) -> str:
    """The professors of a card. With two people or more, each person has a side of their own, always the same one, so
    that nobody has to search for their name. A professor for several people stands above the sides, and one for nobody
    below. `everyone` holds all professors of the region, and says whether somebody was found for a person."""
    def listed(some: list[dict], named: bool = True) -> str:
        return f'<ul class="people">{"".join(_professor(p, people, named) for p in some)}</ul>' if some else ""

    if len(people) < 2:
        return listed(professors)
    whose = [(p, [key for key in people if key in (p.get("fit") or {})]) for p in professors]
    sides, empty = [], True
    for key, name in people.items():
        own = listed([p for p, keys in whose if keys == [key]], named=False)
        if not any(_grade(p, key) and _accepts(p) != "no" for p in everyone):
            own = f"<p>No professor who may accept students was found here for {text(name)}.</p>" + own
        empty = empty and not own
        sides.append(f"<div><h4>For {text(name)}</h4>{own or '<p class=\"small muted\">Nobody else.</p>'}</div>")
    shared = [p for p, keys in whose if len(keys) > 1]
    return (f"<h4>For {text(' and '.join(people.values())) if len(people) == 2 else 'several of you'}</h4>{listed(shared)}" if shared else "") \
        + ("" if empty else f'<div class="sides">{"".join(sides)}</div>') + listed([p for p, keys in whose if not keys])


def _card(position: int, key: str, region: dict, professors: list[dict], people: dict, limits: dict) -> str:
    status, universities = region.get("status"), region.get("universities") or []
    out = ['<section class="card">', f"<h2>{position}. {text(region.get('name'))}, {text(region.get('country'))} "
           f"{badge('', _STATUS.get(status, str(status or 'no status')))}{' ' + badge('', _ROUGH) if is_rough(region) else ''}</h2>", f"<p>{text(region.get('why'))}</p>"]
    if region.get("money_hint"):
        out.append(f"<p>First guess about money, before the life check: {text(region['money_hint'])}</p>")
    if ruled_out := excluded(key, region, limits):
        out.append(f"<p>{badge('fails', 'ruled out')} You ruled out this country: {text(ruled_out.get('why'))}</p>")
    if universities:
        named = "; ".join(f"{u.get('name')} ({str(u['about']).rstrip('. ')})" if u.get("about") else str(u.get("name")) for u in universities)
        out.append(f'<p class="small muted">Universities within reach: {text(named)}</p>')
    shown, folded = _for_the_card(professors, people)
    out.append(f"<h3>{'The best professors' if folded else 'Professors'}</h3>")
    out.append(_professors(shown, people, professors) if shown else "<p>No professor is saved for this region yet.</p>")
    if folded:
        out.append(f"<details><summary>{len(folded)} more</summary>{_professors(folded, people, professors)}</details>")
    out.append("</section>")
    return "".join(out)


def _set_aside(region: dict, professors: list[dict], people: dict) -> str:
    best = [f"{text(name)} {int(top)}" if len(people) > 1 else str(int(top)) for key, name in people.items()
            if (top := max((_grade(p, key) for p in professors), default=0))]
    grades = f" Best grade: {', '.join(best)}." if best else ""
    rough = f", {_ROUGH}" if is_rough(region) else ""
    return (f"<li><strong>{text(region.get('name'))}, {text(region.get('country'))}</strong> ({text(region.get('status'))}{rough}). "
            f"{text(region.get('status_why') or 'The reason was not saved.')}{grades}"
            f'<br><span class="muted">Why it was on the list: {text(region.get("why"))}</span></li>')


def render(regions: dict[str, dict], professors: list[dict], people: dict[str, str], limits: dict) -> str:
    """`regions` maps IDs to regions, and `people` maps keys to names."""
    of = {key: [p for p in professors if p.get("region") == key] for key in regions}
    ordered = sorted(regions, key=lambda key: (region_order(of[key], people), str(regions[key].get("name"))))
    cards = [key for key in ordered if regions[key].get("status") not in SET_ASIDE]
    aside = [key for key in ordered if regions[key].get("status") in SET_ASIDE]
    lost = [p for p in professors if p.get("region") not in regions]
    waiting = [str(regions[key].get("name")) for key in cards if regions[key].get("status") == "found"]
    everyone = " and ".join(people.values())
    out = ["<p><strong>Which regions deserve a closer look? Tell your agent their names.</strong> "
           "For each region that you choose, the agent then checks the pay, homes, costs, commutes and the residence permit.</p>",
           f"<p>The region with the best grades{' for both ' + text(everyone) if len(people) == 2 else ''} comes first. "
           "A grade from 1 to 5 says how well the research fits. It says nothing about life in the region.</p>",
           f"<p>These wait for your decision: {text(', '.join(waiting))}.</p>" if waiting else "",
           "" if cards else "<p>No region is on the list yet.</p>"]
    out += [_card(n, key, regions[key], of[key], people, limits) for n, key in enumerate(cards, 1)]
    if aside:
        out.append(f"<details><summary>Regions that you did not choose or dropped ({len(aside)})</summary>"
                   "<p>You can come back to each of them. Tell your agent.</p><ul>"
                   + "".join(_set_aside(regions[key], of[key], people) for key in aside) + "</ul></details>")
    if lost:
        out.append("<section><h2>Professors without a region</h2><p>The file of their region is missing or damaged. The agent has to repair it.</p>"
                   '<ul class="people">' + "".join(_professor(p, people) for p in _best(lost, people)) + "</ul></section>")
    return page("Regions", *out)
