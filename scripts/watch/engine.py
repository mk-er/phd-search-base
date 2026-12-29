"""The daily run: read the job sites of the watched regions, match new adverts to each person, and keep the register.

Files in data/watch/ (guides/data-files.md):
  register.json  every matched post for each person: the master record of the table
  state.json     every advert already read, and how each job site is doing
  runs.jsonl     one line for each run, with the counts and errors of every site
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone
from pathlib import Path

import repo_paths
from data_files import read_json, write_json

from .common import START_READER, Stub, extract_start, looks_like_phd
from .matching import LEVEL_NAMES, WatchList, load_watchlist, match_post, near_miss, prefilter
from .people import NAMES, PREFIX
from .posts import find_duplicate, keys_of, load_finds, load_register, search_keys, url_key
from .registry import month_first

SEARCH_LEVEL = 4  # LEVEL_NAMES[4]: found by a deep search
# A site that answers slowly or not at all must not use up the time of the others. What is left is read in the next run.
MINUTES_PER_SITE, MINUTES_IN_ALL, FAILURES_IN_A_ROW = 10, 40, 5


class Store:
    """The files of the watch. Nothing is written before save()."""

    def __init__(self, root: Path):
        self.dir = root / repo_paths.WATCH
        self.register = load_register(root)
        self.state = read_json(self.dir / "state.json", {"seen": {}, "health": {}, "watching": None})

    def save(self, *, state: bool = True) -> None:
        write_json(self.dir / "register.json", self.register)  # first, so that a stopped write loses no post
        if state:
            write_json(self.dir / "state.json", self.state)

    def log_run(self, entry: dict) -> None:
        with open(self.dir / "runs.jsonl", "a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def add(self, person: str, stub: Stub, today: date, **fields) -> dict:
        prefix = PREFIX[person]
        number = self.register["next"].get(prefix, 1)
        self.register["next"][prefix] = number + 1
        item = {"id": f"{prefix}-{number:03d}", "person": person, "title": stub.title, "employer": stub.employer, "location": stub.location,
                "url": stub.url, "deadline": stub.deadline, "first_seen": today.isoformat(), "start_reader": START_READER, **fields}
        self.register["items"].append(item)
        return item


# ---------------------------------------------------------------- posts of deep searches

def _add_finds(store: Store, finds: list, root: Path, today: date, warnings: list[str]) -> tuple[list[dict], list[str]]:
    """Add the posts of data/posts/search-finds.json that the register does not have yet. When the register already has
    the post for that person under the same link, that item gets the find's key, and nothing new is added. Titles are
    not compared, because general titles such as "Research assistant" would hide a post behind another one."""
    done = {k for i in store.register["items"] for k in search_keys(i)}
    added, linked = [], []
    for find in finds:
        key = find.get("key") if isinstance(find, dict) else None
        if not isinstance(key, str) or not key.strip():
            warnings.append(f"a search find without a key was not added: {find!r}"[:300])
            continue
        if key in done:
            continue
        person, title = find.get("person"), find.get("title")
        if person not in NAMES or not isinstance(title, str) or not title.strip():
            warnings.append(f"search find {key} was not added: it needs a title, and a person ({' or '.join(NAMES)})")
            continue
        done.add(key)
        text = lambda field: find[field].strip() if isinstance(find.get(field), str) else ""
        url = url_key(text("url"))
        item = next((i for i in store.register["items"] if i["person"] == person and url and url_key(i.get("url")) == url), None)
        if item:
            if item.get("search_key"):
                item.setdefault("other_search_keys", []).append(key)
            else:
                item["search_key"] = key
            linked.append(item["id"])
            continue
        advert = root / text("advert_text") if text("advert_text") else None
        start = extract_start(advert.read_text(encoding="utf-8", errors="replace"), month_first=month_first(text("url"))) if advert and advert.is_file() else None
        added.append(store.add(
            person, Stub("search", key, text("url"), title.strip(), text("employer"), text("location"), text("deadline") or None), today,
            source_ids=[f"search:{key}"], start=start, found_by="search", search_key=key,
            matches=[{"region": r, "level": SEARCH_LEVEL, "reason": LEVEL_NAMES[SEARCH_LEVEL]} for r in find.get("regions") or []],
            **{k: find.get(k) for k in ("kind", "miss_code")}))
    return added, linked


def add_finds(root: Path, *, today: date | None = None) -> dict:
    """Put the finds of a deep search into the table now, without reading any job site."""
    store, warnings = Store(root), []
    added, linked = _add_finds(store, load_finds(root, warnings), root, today or date.today(), warnings)
    if added or linked:
        store.save(state=False)
    return {"added": added, "linked": linked, "warnings": warnings}


# ---------------------------------------------------------------- the daily run

def _read_saved_starts(store: Store, root: Path) -> list[str]:
    """After a change of the start reader (START_READER in common.py), read the start of every post with a saved advert once more.
    run() reads the open adverts of the job sites again. Returns the IDs of the posts with another start."""
    changed = []
    for item in store.register["items"]:
        advert = next((f for key in keys_of(item) if (f := root / repo_paths.POSTS / "adverts" / f"{key}.txt").is_file()), None)
        if item.get("start_reader") == START_READER or advert is None:
            continue
        text, old = advert.read_text(encoding="utf-8", errors="replace"), item.get("start")
        start, one_line = extract_start(text, month_first=month_first(item["url"])), lambda s: " ".join(s.split())
        # A saved advert can be shorter than the page. So a start that the reader finds no more is dropped only when its sentence is there.
        if start != old and (start or one_line(old.get("quote", "")) in one_line(text)):
            item["start"] = start
            changed.append(item["id"])
        item["start_reader"] = START_READER
    return changed


def _follow_deadline(register: dict, stub: Stub, record: dict, today: date) -> None:
    """Most lists give the deadline of every post each day. When the list's date changes, the employer moved the
    deadline, and the register follows. The two dates of the list are compared with each other and not with the
    register's date, because that one comes from the advert, and some lists always show a later date.
    record is the post's entry in state.json."""
    if not stub.deadline or stub.deadline == record.get("deadline"):
        return
    record["deadline"] = stub.deadline
    for item in register["items"]:
        same_post = f"{stub.source}:{stub.source_id}" in item["source_ids"] or url_key(item["url"]) == url_key(stub.url)  # a find has only the link
        if same_post and item.get("deadline") != stub.deadline:
            item.update(deadline=stub.deadline, deadline_moved_on=today.isoformat())


def _read_post(mod, stub: Stub, watch: WatchList, store: Store, entry: dict, seen: dict, new: list, today: date, pause: float) -> None:
    """Read one new advert, match it, and put it into the register."""
    note = seen[stub.source_id] = {"first_seen": today.isoformat(), "title": stub.title, "deadline": stub.deadline}
    if not prefilter(stub.to_dict(), watch):
        return
    try:
        stub = mod.fetch_detail(stub)
        entry["fetched"] += 1
        if not getattr(mod, "FROM_MEMORY", False):
            time.sleep(pause)
    except Exception:  # noqa: BLE001 - tried again in the next run, because it is not marked as seen
        entry["unreadable"] += 1
        del seen[stub.source_id]
        return
    if getattr(mod, "LOOSE_PHD_FILTER", False) and not looks_like_phd(stub.title, stub.text):
        return
    matches = match_post(stub.to_dict(), watch)
    note["matched"] = sorted(matches)
    if not matches and (near := near_miss(stub.to_dict(), watch)):
        entry.setdefault("near", []).append((*near, stub.title))
    ref, us_dates = f"{stub.source}:{stub.source_id}", getattr(mod, "MONTH_FIRST_DATES", False)
    for person, found in matches.items():
        entry["matched"] += 1
        known = find_duplicate(store.register, person, stub, watch.universities_of, today)
        if known:
            same_page = ref in known["source_ids"]
            if not same_page:
                known["source_ids"].append(ref)
            known["deadline"] = known.get("deadline") or stub.deadline
            if not known.get("start") or known.get("start_reader") != START_READER:
                start = extract_start(stub.text, month_first=us_dates)
                known.update(start=start if start or same_page else known.get("start"), start_reader=START_READER)
            continue
        new.append(store.add(person, stub, today, source_ids=[ref], start=extract_start(stub.text, month_first=us_dates), found_by="watch",
                             matches=sorted(found, key=lambda f: f["level"])))


def _read_source(mod, watch: WatchList, store: Store, new: list, today: date, pause: float, stop_at: float) -> dict:
    """Read one job site. Whatever goes wrong is written down, and never stops the other sites. stop_at is the time
    (of time.monotonic) after which no further advert is read."""
    health = store.state["health"].setdefault(mod.NAME, {"last_ok": None})
    entry = {"ok": False, "listed": 0, "new": 0, "fetched": 0, "matched": 0, "unreadable": 0}
    stop_at = min(stop_at, time.monotonic() + 60 * MINUTES_PER_SITE)
    try:
        stubs = mod.list_posts()
        if not stubs and getattr(mod, "EXPECT_NONEMPTY", False):
            raise RuntimeError("the list is empty, which usually means that the page changed")
    except Exception as exc:  # noqa: BLE001
        entry["error"] = f"{type(exc).__name__}: {exc}"[:300]
        health.update(status="failing", last_error=entry["error"])
        return entry
    entry.update(ok=True, listed=len(stubs))
    notes = getattr(mod, "LAST_RUN_NOTES", None)
    if notes:
        entry["notes"] = [str(n)[:300] for n in (notes if isinstance(notes, list) else [notes])][:10]
    before, waiting = {}, store.state.setdefault("read_again", [])
    if mod.NAME in waiting:  # the old entries still say which deadline the site gave last time
        before, store.state["seen"][mod.NAME] = store.state["seen"].get(mod.NAME, {}), {}
        waiting.remove(mod.NAME)
    seen, in_a_row, left = store.state["seen"].setdefault(mod.NAME, {}), 0, 0
    for stub in stubs:
        if stub.source_id in before:
            _follow_deadline(store.register, stub, before[stub.source_id], today)
        if stub.source_id in seen:
            _follow_deadline(store.register, stub, seen[stub.source_id], today)
            continue
        entry["new"] += 1
        if in_a_row >= FAILURES_IN_A_ROW or time.monotonic() > stop_at:
            left += 1
            continue
        post_id, unreadable = stub.source_id, entry["unreadable"]
        try:
            _read_post(mod, stub, watch, store, entry, seen, new, today, pause)
        except Exception as exc:  # noqa: BLE001 - one broken post must not stop the run
            seen.pop(post_id, None)  # so that the next run tries it again
            entry["error"] = f"{post_id}: {type(exc).__name__}: {exc}"[:300]
        in_a_row = in_a_row + 1 if entry["unreadable"] > unreadable else 0
    if left:
        entry.setdefault("notes", []).append(f"{left} new adverts are left for the next run, because " + (
            f"{FAILURES_IN_A_ROW} in a row could not be read" if in_a_row >= FAILURES_IN_A_ROW else "the time was over"))
    if entry["unreadable"] > 1 and (not entry["fetched"] or in_a_row >= FAILURES_IN_A_ROW):  # one advert alone may just have been removed
        entry["error"] = f"{entry['unreadable']} new adverts could not be read"
        health.update(status="failing", last_error=entry["error"])
    else:
        health.update(status="ok", last_ok=today.isoformat(), last_error=None)
    return entry


def run(root: Path, sources: list, *, today: date | None = None, dry_run: bool = False, pause: float = 1.0, tell=lambda name, entry: None) -> dict:
    """Read every source and add the new posts that match. A dry run reads the same and saves nothing.
    tell is called with the name and the counts of each site as soon as it is read."""
    today = today or date.today()
    watch = load_watchlist(root)
    store, warnings = Store(root), list(watch.warnings)
    better_reader = bool(store.state["seen"]) and store.state.get("start_reader") != START_READER
    starts_corrected = _read_saved_starts(store, root)
    if store.state.get("watching") not in (None, watch.fingerprint) or better_reader:
        # A person, a region, a professor or a keyword changed, so an open advert may now match somebody it did not match
        # before. Or the start reader got better, and old mistakes must not stay. All of them are read again. A post that is in
        # the table already is recognized and not added twice.
        store.state["read_again"] = list(store.state["seen"])
    store.state.update(watching=watch.fingerprint, start_reader=START_READER)
    in_use = {*watch.readers, *(mod.NAME for mod in sources)}  # a reader that nobody uses any more has no problems
    store.state["health"] = {name: health for name, health in store.state["health"].items() if name in in_use}
    new, linked = _add_finds(store, load_finds(root, warnings), root, today, warnings)
    log = {"date": today.isoformat(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    stop_at = time.monotonic() + 60 * MINUTES_IN_ALL
    for mod in sources:
        log["sources"][mod.NAME] = _read_source(mod, watch, store, new, today, pause, stop_at)
        tell(mod.NAME, log["sources"][mod.NAME])
        if not dry_run:
            store.save()  # after each site, so that a stopped run loses little
    places = sorted({(m["region"], m["unknown_place"]) for i in new for m in i.get("matches", []) if m.get("unknown_place")})
    warnings += [f"{region}: is \"{place}\" within reach? Add it to \"cities\" or to \"out_of_reach\"" for region, place in places]
    near = sorted((n for entry in log["sources"].values() for n in entry.pop("near", [])), reverse=True)
    log.update(new=[i["id"] for i in new], linked=linked, warnings=warnings, starts_corrected=starts_corrected)
    if not dry_run:
        store.save()
        store.log_run(log)
    return {"log": log, "new": new, "near": near}
