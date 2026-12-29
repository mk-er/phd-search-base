"""The commands of this repository.

  python scripts/phd_search.py status                 where the search stands: run it when a conversation starts
  python scripts/phd_search.py show A-021             everything known about one post
  python scripts/phd_search.py show Lovelace          the posts, the professor and the group findings for a name or a link
  python scripts/phd_search.py list --person ada --min-grade 3 --closes-within 21
  python scripts/phd_search.py list --not-graded      the open posts that still need a grade
  python scripts/phd_search.py mark A-021 applied     also: not_applying, open
  python scripts/phd_search.py render                 write the pages in results/ again from the data
  python scripts/phd_search.py add-finds              put the finds of a deep search into the table
  python scripts/phd_search.py run [--dry-run] [--sources nav_no]     read the job sites now
  python scripts/phd_search.py run --dry-run --again  try changed keywords on the adverts of the last dry run
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

if sys.version_info < (3, 12):
    raise SystemExit("This needs Python 3.12 or newer, and this is Python " + sys.version.split()[0] + ". AGENTS.md says how to set it up.")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import repo_paths  # noqa: E402
from data_files import DataError, write_json  # noqa: E402
from watch import engine, lookup, table  # noqa: E402
from watch.matching import load_watchlist  # noqa: E402
from watch.people import HOME as ROOT, NAMES  # noqa: E402
from watch.posts import STATUSES, keys_of, load_register, read_agents_file  # noqa: E402
from watch.registry import load_sources  # noqa: E402
from watch.saved_run import SavedSource  # noqa: E402


def render() -> int:
    import pages
    from pages import private
    warnings: list[str] = []
    written = pages.write_pages(ROOT, warnings) + table.write_table(ROOT, date.today(), warnings)
    warnings += private.shown(ROOT)
    for warning in dict.fromkeys(warnings):
        print("Warning:", warning)
    print("Wrote " + ", ".join(p.relative_to(ROOT).as_posix() for p in written) if written else "There is no data for a page yet.")
    return 0


def _tell(name: str, e: dict) -> None:
    """One line for a job site, printed as soon as it is read, so that a long run does not look stuck."""
    for note in e.get("notes", []):
        print(f"{name}: {note}")
    print(f"{name:22} {'ok' if e['ok'] and not e.get('error') else 'PROBLEM':8} listed {e['listed']:4}  new {e['new']:4}  read {e['fetched']:3}  matched {e['matched']:3}  {e.get('error', '')}", flush=True)


def run(args) -> int:
    watch = load_watchlist(ROOT)
    names = [s.strip() for s in args.sources.split(",") if s.strip()] or watch.readers
    if not watch.regions or not names:
        print("Nothing to read: no region has the status \"watched\" with a reader for its universities (guides/daily-watch.md).")
        return 0
    if args.again and not args.dry_run:
        raise SystemExit("--again needs --dry-run: only a dry run may use saved adverts.")
    print("Using the adverts of the last dry run." if args.again else f"Reading {len(names)} job sites, one after the other. A site can take up to {engine.MINUTES_PER_SITE} minutes the first time.", flush=True)
    sources = load_sources(names)
    if args.dry_run:
        sources = [SavedSource(source, ROOT, args.again) for source in sources]
    result = engine.run(ROOT, sources, dry_run=args.dry_run, tell=_tell)
    for warning in result["log"]["warnings"]:
        print("Warning:", warning)
    for item in result["new"]:
        print(f"{item['id']}: {item['title']} ({item['employer']}, {item['location']}), deadline {item['deadline'] or 'not stated'}"
              + (f"\n    because: {item['matches'][0]['reason']}" if item["matches"] else ""))
    if args.dry_run and result["near"]:
        print("Read and not matched, with some of the words (the closest 15). Should one of them be in the table?")
        for points, words, title in result["near"][:15]:
            print(f"    {title}: {words}")
    print(f"{len(result['new'])} new posts." + (" A dry run saves nothing." if args.dry_run else ""))
    return 0 if args.dry_run or args.no_pages else render()


def mark(args) -> int:
    post_id, warnings = args.id.strip().upper(), []
    item = next((i for i in load_register(ROOT)["items"] if i["id"] == post_id), None)
    if not item:
        raise SystemExit(f"No post with the ID {post_id} in the table.")
    marks = read_agents_file(ROOT / repo_paths.POSTS / "marks.json", "marks", {}, warnings)  # also those with a wrong word, so that none is lost
    if warnings:  # never write over a file that could not be read
        raise SystemExit(warnings[0])
    for key in keys_of(item):
        marks.pop(key, None)
    if args.status != "open":
        marks[keys_of(item)[0]] = {"status": args.status, "date": date.today().isoformat(), "note": args.note.strip()}
    write_json(ROOT / repo_paths.POSTS / "marks.json", {"marks": marks})
    print(f"{post_id} is now \"{STATUSES[args.status]}\": {item['title']}")
    return render()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Say where the search stands.")
    sub.add_parser("render", help="Write the pages in results/ again from the data.")
    sub.add_parser("add-finds", help="Put the new posts of data/posts/search-finds.json into the table.")
    p = sub.add_parser("show", help="Print everything known about a post, a professor or a group.")
    p.add_argument("query", nargs="+", help="A post ID, a link, or a part of a name, a title, a university or a city.")
    p = sub.add_parser("list", help="Print the open posts that fit, with the soonest deadline first.")
    p.add_argument("--person", metavar="KEY", help="Only this person's posts: " + (" or ".join(NAMES) or "nobody is searching yet"))
    p.add_argument("--min-grade", type=int, default=0, choices=range(6), help="Only this grade or better. 4 and 5 are good, 3 is possible.")
    p.add_argument("--closes-within", type=int, metavar="DAYS", help="Only posts whose deadline is at most this many days away.")
    p.add_argument("--not-graded", action="store_true", help="Only posts without a grade.")
    p = sub.add_parser("mark", help="Write down that the person applied to a post, or will not.")
    p.add_argument("id")
    p.add_argument("status", choices=list(STATUSES))
    p.add_argument("--note", default="")
    p = sub.add_parser("run", help="Read the job sites of the watched regions now.")
    p.add_argument("--dry-run", action="store_true", help="Read everything and save nothing.")
    p.add_argument("--again", action="store_true", help="With --dry-run: match the adverts of the last dry run again, after you changed the keywords.")
    p.add_argument("--no-pages", action="store_true", help="Save the posts and leave the pages in results/ as they are.")
    p.add_argument("--sources", default="", help="Only these readers, separated by commas (default: those of the watched regions).")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # a Windows terminal may not know every letter in a name

    if getattr(args, "person", None) and args.person not in NAMES:
        parser.error(f"nobody has the key {args.person!r}; people/settings.json has {', '.join(NAMES) or 'nobody yet'}")
    if args.command == "status":
        print(lookup.status(ROOT))
    elif args.command == "show":
        print(lookup.show(ROOT, " ".join(args.query)))
    elif args.command == "list":
        print(lookup.list_posts(ROOT, args.person, args.min_grade, args.closes_within, args.not_graded))
    elif args.command == "add-finds":
        result = engine.add_finds(ROOT)
        for warning in result["warnings"]:
            print("Warning:", warning)
        for item in result["added"]:
            print(f"{item['id']} from {item['search_key']}: {item['title']}")
        print(f"{len(result['added'])} finds added, {len(result['linked'])} linked to posts that the table already had ({', '.join(result['linked']) or 'none'}).")
        return render()
    elif args.command == "mark":
        return mark(args)
    elif args.command == "render":
        return render()
    else:
        return run(args)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DataError as error:
        raise SystemExit(str(error)) from error
