"""What the tests of the job-site readers share (test_reader_*.py). This file holds no tests of its own.

Every answer of a job site comes from a saved page in tests/fixtures/<source>/. The network is replaced below
http_get, so the readers' own requests, headers, retries and decoding run as they do in the daily run. A request
that a test does not expect fails the test. No test waits, and no test depends on today's date.

The pages were saved on 28 December 2026 and cut down to a few posts. The contact persons in them are invented.
"""
from __future__ import annotations

import email.message
import importlib
import io
import json
import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from watch import common  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MAINTENANCE = "<!DOCTYPE html><html><head><title>Maintenance</title></head><body><h1>We will be back soon</h1></body></html>"


def fixed_date(day: date) -> type:
    """The class date, with a today() that always gives the same day."""
    return type("FixedDate", (date,), {"today": classmethod(lambda cls: cls(day.year, day.month, day.day))})


class Answer(io.BytesIO):
    """What urlopen returns, as far as http_get and the readers use it."""

    def __init__(self, body: bytes, content_type: str = "text/html; charset=utf-8", **headers: str):
        super().__init__(body)
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type
        for name, value in headers.items():
            self.headers[name.replace("_", "-")] = value


class SiteCase(unittest.TestCase):
    """A test whose web requests are answered by the test itself."""
    TODAY = date(2026, 12, 28)

    def setUp(self):
        self.requests: list[tuple[str, str]] = []  # (URL, form or JSON body) of every request, in order
        self.pauses: list[float] = []
        self._answers: list[tuple[tuple[str, str], str, object]] = []
        self._unexpected: list[str] = []
        self.use(mock.patch("urllib.request.OpenerDirector.open", autospec=True, side_effect=self._open))
        self.use(mock.patch("time.sleep", side_effect=self.pauses.append))
        self.use(mock.patch.object(common, "date", fixed_date(self.TODAY)))
        self.addCleanup(lambda: self.assertEqual(self._unexpected, [], "the reader asked for pages that the test does not serve"))

    def use(self, patch):
        started = patch.start()
        self.addCleanup(patch.stop)
        return started

    def answer(self, url: str, page, *, also: str = "", body: str = "") -> None:
        """Answer each request whose URL contains `url` and `also`, and whose form or JSON body contains `body`. The most
        precise answer wins (the one with the longest texts), and among equals the last one, so a test can replace
        one page. `page` is a text, bytes, an exception, a function that gives one of these, or anything else, which is
        sent as JSON."""
        self._answers.insert(0, ((url, also), body, page))

    def _open(self, _opener, request, data=None, timeout=None):
        url, body = request.full_url, (request.data or b"").decode("utf-8")
        self.requests.append((url, body))
        fitting = [a for a in self._answers if all(part in url for part in a[0]) and a[1] in body]
        if not fitting:
            self._unexpected.append(f"{url} {body}".strip())
            raise AssertionError(f"no saved page for {url} {body}")
        page = max(fitting, key=lambda a: len("".join(a[0]) + a[1]))[2]
        if callable(page):
            page = page()
        if isinstance(page, Exception):
            raise page
        if isinstance(page, Answer):
            return page
        if isinstance(page, (str, bytes)):
            return Answer(page.encode("utf-8") if isinstance(page, str) else page)
        return Answer(json.dumps(page).encode("utf-8"), "application/json; charset=utf-8")


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.org/", code, "Error", email.message.Message(), io.BytesIO(b""))


class ReaderCase(SiteCase):
    """One reader. A subclass names it in SOURCE and serves its saved pages in serve_site()."""
    SOURCE = ""

    def setUp(self):
        super().setUp()
        self.reader = importlib.import_module(f"watch.sources.{self.SOURCE}")
        if hasattr(self.reader, "date"):
            self.use(mock.patch.object(self.reader, "date", fixed_date(self.TODAY)))

    def saved(self, name: str) -> str:
        return (FIXTURES / self.SOURCE / name).read_text(encoding="utf-8")

    def saved_json(self, name: str):
        return json.loads(self.saved(name))

    def changed(self, page: str, old: str, new: str) -> str:
        """The page after the site renamed something. It fails when the page does not hold the old text."""
        self.assertIn(old, page)
        return page.replace(old, new)

    def listed(self) -> dict:
        """The posts that the reader lists, by ID. Every post must hold what the watch needs."""
        posts = self.reader.list_posts()
        self.assertEqual(len({p.source_id for p in posts}), len(posts), "two posts share an ID")
        for p in posts:
            self.assertEqual(p.source, self.reader.NAME)
            self.assertTrue(p.source_id and p.title and p.employer and p.location, p)
            self.assertRegex(p.url, r"^https://")
            for text in (p.title, p.employer, p.location):
                self.assertNotRegex(text, r"&amp;|&#|<[a-z/]|\s\s|^\s|\s$")
            if p.deadline is not None:
                self.assertEqual(date.fromisoformat(p.deadline).isoformat(), p.deadline)
        return {p.source_id: p for p in posts}

    def listing_error(self) -> str | None:
        """The error that the watch records for this source, or None. As in engine.run, an empty list counts as an
        error only for a reader with EXPECT_NONEMPTY."""
        try:
            posts = self.reader.list_posts()
        except Exception as error:  # noqa: BLE001 - the watch records every error
            return f"{type(error).__name__}: {error}"
        return "no posts" if not posts and self.reader.EXPECT_NONEMPTY else None

    def assert_listing_fails(self, reason: str = ".") -> None:
        error = self.listing_error()
        self.assertIsNotNone(error, "the site changed, and the reader reported no error")
        self.assertRegex(error, reason)


class SharedReaderTests:
    """Tests that every reader must pass. A subclass gives serve_site() and one listed post in a_post()."""

    def test_a_site_that_is_down_is_reported(self):
        self.answer("", lambda: http_error(503))
        self.assert_listing_fails("503")

    def test_a_maintenance_page_is_reported(self):
        self.answer("", MAINTENANCE)
        self.assert_listing_fails()

    def test_an_advert_that_cannot_be_read_is_reported(self):
        # Otherwise the watch marks the post as read, and nobody ever hears of it.
        post = self.a_post()
        self.answer(post.url.split("//")[1], MAINTENANCE)
        with self.assertRaises(Exception):
            self.reader.fetch_detail(post)
