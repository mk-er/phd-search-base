# Write or repair a reader

A reader is a small program that reads one job site, in `scripts/watch/sources/<name>.py`. Each university of a watched region needs one. The readers that are here are working examples.

## The contract

`scripts/watch/common.py` describes it at the top. In short:

- `NAME`, `DESCRIPTION`, `INSTITUTIONS`, and `EXPECT_NONEMPTY` (true when an empty list almost surely means that something broke).
- `list_posts()` returns a `Stub` for every open PhD post: a stable ID, the link, the title, the employer, the place, and the deadline when the list shows it. It reads only the list, and not every advert.
- `fetch_detail(stub)` returns the same stub with the full text of the advert, and a deadline when the text gives one.

**The most important rule:** when the page changes its form, the reader must fail with an error that says what is wrong. An empty or short list without an error is the worst case, because posts are missing and nobody knows. So check: the number of posts that the page announces against the number you read, the marks that every row must have, and that an advert really is an advert.

## How to write one

1. **Look at the site.** Many job sites get their list from a hidden address that returns JSON. That is easier to read and changes less often than a page. Look at the requests of the page before you read its HTML. Often one system serves many universities, so check whether an existing reader already speaks to the same one.
2. **Respect it.** Read only public pages. Follow `robots.txt` and the terms of the site. Wait at least a second between requests, or longer when the site asks for it. Never log in.
3. **Start from the reader that is most alike:** JSON from an address of its own (`dtu_dk`, `kuleuven_be`, `ku_dk`), a list in HTML (`vub_be`, `epfl_ch`, `univie_at`), data inside a page (`academictransfer_nl`), a national job board (`nav_no`).
4. **Decide what a PhD post is on this site.** Use the site's own filter or category when it has one. Otherwise use `looks_like_phd(title)`. When titles are too general, set `LOOSE_PHD_FILTER = True`, and the watch looks at the text too.
5. **Save real pages** in `tests/fixtures/<name>/`: one list and one or two adverts. Cut them down to a few posts, and replace the names, e-mail addresses and phone numbers of persons with invented ones. Look into the links too: an address such as `/people/<name>` names somebody. Replace the running text of an advert with a few sentences of your own, because it belongs to its publisher.
6. **Write the test** `tests/test_reader_<name>.py`, like the others. Test that the posts have the right title, link, deadline, employer and place, that other posts are left out, and that a changed page gives an error.
7. **Try it live:** `python scripts/phd_search.py run --dry-run --sources <name>`. Compare the list with what you see in a browser.
8. Name it in `readers` in the region's file, and add it to the list in [daily-watch.md](daily-watch.md).

Use only Python's standard library, so that the daily run needs no installation.

## Limits of the shared helpers

- `parse_date` knows month names in English, Dutch, German, French, Danish, Norwegian and Swedish. Add others in `scripts/watch/common.py`.
- It reads 03/04/2027 with the day first. For a site that writes the month first, call it with `month_first=True` and set `MONTH_FIRST_DATES = True`.
- `extract_start` reads the expected start from the text of an advert. When it misses a wording, or takes another date for the start, add the sentence to `tests/test_start_dates.py`, change the rules in `scripts/watch/common.py`, and raise `START_READER` there by one. The next run then reads the starts of the open posts again, so that old mistakes do not stay.
- Names and keywords are found as whole words between spaces. That does not work for Chinese or Japanese, so use the English text of the advert, or change `has_alias` in `scripts/watch/matching.py`.
- Python's standard library cannot read PDF files. When the text of an advert is only in a PDF, give the link in the text, and take what the page says. The watch then matches by the title.
- When a site answers 401 or 403, or asks for a login, do not work around it. Look for another public list of the same posts.
- Two adverts with the same link count as one post. Give each post its own link.
- When a site has one advert in two languages, keep one of them, and give the ID of the other in `extra["twin_id"]`.

## How to repair one

1. Save the page as it is today, as a new fixture. Change the test so that it uses it, and see it fail.
2. Repair the reader until the test passes, and check it live.
3. Ask what the change could have hidden before it was noticed. Look for posts of those days.
