"""The pages that a person opens to decide (scripts/pages/): the profile, the regions and the life check.

The tests render the invented example of tests/example/, with changes. They look for what would hurt a person: a region
that is missing, an unknown that looks known, and text from a data file that becomes HTML.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repo_paths  # noqa: E402
from pages import write_pages  # noqa: E402
from pages.markdown import to_html  # noqa: E402
from pages.regions import SHOWN  # noqa: E402
from pages.style import amount, day, link  # noqa: E402

TAGS = set("html head meta title style body main section h1 h2 h3 h4 h5 h6 p ul ol li a strong em code pre br hr span div "
           "table thead tbody tr th td details summary".split())
ATTRIBUTES = {"lang", "charset", "name", "content", "http-equiv", "href", "rel", "class", "id", "start", "open"}


class Reader(HTMLParser):
    """The visible text of a page, its tags, attributes and link targets, and tags that were not closed in order."""

    def __init__(self, page: str):
        super().__init__(convert_charrefs=True)
        self.words, self.tags, self.attributes, self.hrefs, self.ids, self.stack, self.wrong = [], set(), set(), [], [], [], []
        self.feed(page)
        self.text = re.sub(r"\s+", " ", " ".join(self.words))

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attributes.update(name for name, _ in attrs)
        self.hrefs += [value for name, value in attrs if name == "href"]
        self.ids += [value for name, value in attrs if name == "id"]
        if tag not in ("meta", "br", "hr"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.wrong.append(tag)

    def handle_data(self, data):
        if "style" not in self.stack:
            self.words.append(data)


class PagesCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "copy"
        shutil.copytree(ROOT / "tests" / "example", self.root)
        shutil.rmtree(self.root / repo_paths.RESULTS, ignore_errors=True)

    def change(self, name: str, change) -> None:
        """Change one data file. `name` is a path in the repository, and `change` gets the data and edits it."""
        path = self.root / name
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def region(self, key: str, **fields) -> None:
        self.change(f"{repo_paths.REGIONS}/{key}.json", lambda data: data.update(fields))

    def money_limit(self, value) -> None:
        self.change(repo_paths.LIMITS, lambda data: data.update(money_left_per_month={"amount": value, "currency": "EUR"}))

    def only_ada(self) -> None:
        self.change(repo_paths.SETTINGS, lambda data: data["people"].pop("bo"))

    def html(self, name: str) -> str:
        write_pages(self.root)
        return (self.root / name).read_text(encoding="utf-8")

    def warnings(self) -> list[str]:
        found: list[str] = []
        write_pages(self.root, found)
        return found

    def text(self, name: str) -> str:
        return Reader(self.html(name)).text

    def part(self, name: str, start: str, end: str) -> str:
        """The text of a page from the first `start` to the next `end`."""
        text = self.text(name)
        self.assertIn(start, text)
        return text[text.index(start):].split(end)[0]


class WritePages(PagesCase):
    def test_all_three_pages_are_written(self):
        expected = [self.root / p for p in (repo_paths.PROFILE_PAGE, repo_paths.REGIONS_PAGE, repo_paths.LIFE_PAGE)]
        self.assertEqual(write_pages(self.root), expected)
        first = [path.read_bytes() for path in expected]
        self.assertEqual([path.read_bytes() for path in write_pages(self.root)], first)
        self.assertNotIn(b"\r", b"".join(first))

    def test_a_page_without_data_is_not_written(self):
        shutil.rmtree(self.root / "data")
        self.assertEqual([p.name for p in write_pages(self.root)], ["profile.html"])
        empty = self.root / "empty"
        self.assertEqual(write_pages(empty), [])
        self.assertFalse(empty.exists())

    def test_a_page_never_keeps_old_numbers(self):
        self.assertIn("Harrowmere", self.text(repo_paths.LIFE_PAGE))
        shutil.rmtree(self.root / "data")
        self.assertNotIn("Harrowmere", self.text(repo_paths.LIFE_PAGE))

    def test_nothing_else_is_changed(self):
        other = self.root / repo_paths.POSTS_PAGE
        other.parent.mkdir()
        other.write_text("the posts", encoding="utf-8")
        write_pages(self.root)
        self.assertEqual(other.read_text(encoding="utf-8"), "the posts")

    def test_the_example_has_no_mistakes(self):
        self.assertEqual(self.warnings(), [])


class Mistakes(PagesCase):
    """A mistake in one file costs only what depends on it, and a warning names the file."""

    def assert_warned(self, words: str, pages: int = 3) -> None:
        found: list[str] = []
        self.assertEqual(len(write_pages(self.root, found)), pages)
        self.assertRegex("\n".join(found), words)

    def test_a_damaged_region_or_professor_is_left_out(self):
        (self.root / repo_paths.REGIONS / "gb-harrowmere.json").write_text("{", encoding="utf-8")
        (self.root / repo_paths.PROFESSORS / "achterby-lkt.json").write_text("[1]", encoding="utf-8")
        self.assert_warned("gb-harrowmere.json(.|\n)*achterby-lkt.json")
        self.assertIn("Lakemouth", self.text(repo_paths.LIFE_PAGE))
        self.assertNotIn("Achterby", self.text(repo_paths.REGIONS_PAGE))
        self.assertIn("Imogen Tarrable", self.part(repo_paths.REGIONS_PAGE, "Professors without a region", "</"))

    def test_a_region_with_missing_parts_still_has_a_page(self):
        complete = json.loads((self.root / repo_paths.REGIONS / "ca-lakemouth.json").read_text(encoding="utf-8"))
        for field in [f for f in complete if f not in ("name", "status")]:
            for value in (None, "remove", [], {}):
                region = {k: v for k, v in complete.items() if k != field} if value == "remove" else {**complete, field: value}
                (self.root / repo_paths.REGIONS / "ca-lakemouth.json").write_text(json.dumps(region), encoding="utf-8")
                found: list[str] = []
                self.assertEqual(len(write_pages(self.root, found)), 3, (field, value, found))
        (self.root / repo_paths.REGIONS / "ca-lakemouth.json").write_text(json.dumps({"name": "Lakemouth", "status": "chosen"}), encoding="utf-8")
        self.assertRegex(self.text(repo_paths.LIFE_PAGE), "Missing: a university with a department that fits Ada; .*a home that fits; the costs of living; the exchange rate")

    def test_a_part_with_the_wrong_form_counts_as_missing(self):
        for field, value, words in (("permit", "yes", "ca-lakemouth.json: permit should be a record"), ("homes", {"what": "x"}, "homes should be a list"),
                                    ("universities", ["LKT"], "universities, entry 1 should be a record"), ("rates", {"EUR": "1.6"}, "rates, EUR should be a number"),
                                    ("topics", {"nature": "good"}, "topics, nature should be a record"), ("sources", "s1", "sources should be a list"),
                                    ("cities", [["Lakemouth"]], "cities, entry 1 should be a text"), ("status", ["watched"], "status should be a text")):
            with self.subTest(field):
                shutil.copyfile(ROOT / "tests/example" / repo_paths.REGIONS / "ca-lakemouth.json", self.root / repo_paths.REGIONS / "ca-lakemouth.json")
                self.region("ca-lakemouth", **{field: value})
                self.assert_warned(words)

    def test_a_cost_with_the_wrong_form_does_not_make_the_sum_better(self):
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", lambda data: data["costs_per_month"].__setitem__(0, "Food 860"))
        self.assert_warned("costs_per_month, entry 1 should be a record")
        self.assertIn("Missing: the cost of: something without a name", self.text(repo_paths.LIFE_PAGE))

    def test_a_mistake_in_the_limits_never_looks_like_no_limit(self):
        before = self.html(repo_paths.LIFE_PAGE)
        for limits in ('{"money_left_per_month": 300}', '{"money_left_per_month": {"amount": "300", "currency": "EUR"}}', "[]", "{"):
            (self.root / repo_paths.LIMITS).write_text(limits, encoding="utf-8")
            self.assert_warned("results/life.html was not written: .*limits.json.* still shows what it showed before", pages=1)
        self.assertEqual((self.root / repo_paths.LIFE_PAGE).read_text(encoding="utf-8"), before)

    def test_one_page_that_cannot_be_written_does_not_stop_the_others(self):
        with mock.patch("pages.regions.render", side_effect=KeyError("something")):
            self.assert_warned("results/regions.html was not written: KeyError: 'something'", pages=2)

    def test_damaged_settings_change_nothing(self):
        before = self.html(repo_paths.LIFE_PAGE)
        for settings in ("{", "[]", '{"people": ["ada"]}'):
            (self.root / repo_paths.SETTINGS).write_text(settings, encoding="utf-8")
            self.assert_warned("No page was written, because people/settings.json", pages=0)
        self.assertEqual((self.root / repo_paths.LIFE_PAGE).read_text(encoding="utf-8"), before)

    def test_an_excluded_country_with_another_name(self):
        def excluded(name):
            self.change(repo_paths.LIMITS, lambda data: data.update(excluded_countries=[{"country": name, "why": "x"}]))
        excluded("the netherlands")
        self.assertEqual(self.warnings(), [])
        self.assertIn("You ruled out this country", self.part(repo_paths.REGIONS_PAGE, ". Zilverdam, Netherlands", "Professors"))
        excluded("Kanada")
        self.assert_warned('rules out "Kanada", and the region ca-lakemouth is in "Canada"')


class Safety(PagesCase):
    ATTACK = "<script>alert(1)</script><img src=x onerror=alert(1)>\"'><b onclick=x>"

    def check(self, page: str) -> Reader:
        reader = Reader(page)
        self.assertEqual((reader.tags - TAGS, reader.attributes - ATTRIBUTES), (set(), set()))
        self.assertEqual((reader.wrong, reader.stack), ([], []))
        for href in reader.hrefs:
            self.assertRegex(href, r"^(https?://|mailto:|#)")
        return reader

    def test_the_pages_are_well_formed_and_load_nothing(self):
        for path in write_pages(self.root):
            page = path.read_text(encoding="utf-8")
            reader = self.check(page)
            self.assertNotRegex(page, r"url\(|@import|\bsrc=")
            self.assertIn("default-src 'none'", page)
            self.assertEqual(len(reader.ids), len(set(reader.ids)))
            self.assertEqual([h for h in reader.hrefs if h.startswith("#") and h[1:] not in reader.ids], [])

    def test_text_from_a_data_file_never_becomes_html(self):
        keep = {"status", "id", "region", "fits", "possible", "verdict", "certainty", "accepts_students", "kind", "currency", "profile", "sources"}

        def poison(value, key=""):
            if isinstance(value, dict):
                return {k: poison(v, k) for k, v in value.items()}
            if isinstance(value, list) and key not in keep:
                return [poison(v) for v in value]
            return value + self.ATTACK if isinstance(value, str) and key not in keep else value

        for path in [self.root / repo_paths.SETTINGS, self.root / repo_paths.LIMITS, *(self.root / "data").rglob("*.json")]:
            path.write_text(json.dumps(poison(json.loads(path.read_text(encoding="utf-8")))), encoding="utf-8")
        for path in (self.root / "people").rglob("*.md"):
            path.write_text(path.read_text(encoding="utf-8").replace("\n", self.ATTACK + "\n"), encoding="utf-8")
        for path in write_pages(self.root):
            self.assertIn("<script>alert(1)</script>", self.check(path.read_text(encoding="utf-8")).text)

    def test_values_that_the_code_compares_are_escaped_too(self):
        self.region("gb-harrowmere", status=self.ATTACK, currency=self.ATTACK, checked=self.ATTACK)
        self.region("ca-lakemouth", currency=self.ATTACK, sources=[{"id": "s1", "title": "x", "url": "javascript:alert(1)", "read": self.ATTACK}])
        for path in write_pages(self.root):
            self.check(path.read_text(encoding="utf-8"))

    def test_only_web_and_mail_addresses_become_links(self):
        for url in ("https://example.org/a?b=1&c=2", "http://example.org", "mailto:ada@example.org"):
            self.assertIn("<a href=", link("words", url))
        for url in ("javascript:alert(1)", " javascript:alert(1)", "data:text/html,x", "file:///etc", "//example.org", "", None, 7, "https://a b"):
            self.assertEqual(link("words", url), "words")


class RegionsPage(PagesCase):
    PAGE = repo_paths.REGIONS_PAGE

    def cards(self) -> list[str]:
        return re.findall(r"<h2>\d+\. ([^,<]+)", self.html(self.PAGE))

    def professor(self, slug: str, region: str, accepts: str = "unknown", **grades) -> None:
        self.change(f"{repo_paths.PROFESSORS}/{slug}.json", lambda data: data.update(
            name=slug, region=region, accepts_students=accepts, fit={who: {"grade": g, "why": "x"} for who, g in grades.items()}))

    def test_the_best_region_for_both_is_first_and_one_without_anybody_for_bo_is_last(self):
        self.assertEqual(self.cards(), ["Lakemouth", "Harrowmere", "Modrohrad", "Zilverdam", "Falkenquell"])
        self.professor("star", "at-falkenquell", ada=5)
        self.assertEqual(self.cards()[-1], "Falkenquell")
        self.assertIn("No professor who may accept students was found here for Bo", self.part(self.PAGE, ". Falkenquell", "Regions that you"))
        self.professor("other-star", "at-falkenquell", bo=5)
        self.assertEqual(self.cards()[0], "Falkenquell")

    def test_a_professor_who_takes_no_students_does_not_lift_a_region(self):
        self.professor("star", "nl-zilverdam", accepts="no", ada=5, bo=5)
        self.assertEqual(self.cards()[3], "Zilverdam")

    def test_the_best_professor_for_each_person_is_on_the_card(self):
        for n in range(SHOWN + 1):
            self.professor(f"ada-only-{n}", "gb-harrowmere", ada=5)
        self.professor("tarrable-harrowmere", "gb-harrowmere", bo=2)
        shown, folded = self.html(self.PAGE).split(". Harrowmere, ")[1].split("</section>")[0].split("<details>")
        self.assertIn("tarrable-harrowmere", shown)
        self.assertEqual(shown.count("<li>"), SHOWN)
        self.assertEqual(folded.count("<li>"), 3)

    def test_a_professor_who_is_the_best_for_both_does_not_take_a_place_away(self):
        for n in range(SHOWN):
            self.professor(f"other-{n}", "nl-zilverdam", ada=2, bo=2)
        shown = self.html(self.PAGE).split(". Zilverdam, ")[1].split("<details>")[0]
        self.assertEqual(shown.count("<li>"), SHOWN)

    def test_everybody_has_a_side_of_their_own(self):
        """The first person stands on the left in every region, also when the second one has the better grade."""
        self.professor("tarrable-harrowmere", "gb-harrowmere", bo=5)
        self.professor("one-for-both", "gb-harrowmere", ada=2, bo=2)
        card = self.html(self.PAGE).split(". Harrowmere, ")[1].split("</section>")[0]
        order = ["For Ada and Bo</h4>", "one-for-both", 'class="sides"', "For Ada</h4>", "Rowan Pellwick", "For Bo</h4>", "tarrable-harrowmere"]
        self.assertEqual([card.count(words) for words in order], [1] * len(order))
        self.assertEqual(sorted(order, key=card.index), order)
        self.only_ada()
        self.assertNotIn('class="sides"', self.html(self.PAGE))

    def test_a_first_hint_about_money_is_marked_as_a_guess(self):
        self.assertIn("First guess about money, before the life check: A doctoral salary there", self.part(self.PAGE, ". Zilverdam, Netherlands", "Professors"))

    def test_a_rough_guess_is_marked(self):
        self.assertIn("Lingonfors, Sweden (not chosen, rough guess, not checked)", self.text(self.PAGE))
        self.region("se-lingonfors", status="found")
        self.assertIn("Lingonfors, Sweden found, waits for your decision rough guess, not checked", self.text(self.PAGE))

    def test_an_employer_is_explained(self):
        self.assertIn("Old Mill College (A small public college for building trades, with a few PhD places in timber research)", self.text(self.PAGE))

    def test_unknown_places_look_normal(self):
        page = self.html(self.PAGE)
        self.assertIn("Open places: not known. The group page says nothing about open places.", page)
        self.professor("achterby-lkt", "ca-lakemouth", accepts="maybe", bo=4)
        self.assertIn("Open places: not known", self.html(self.PAGE).split("achterby-lkt")[1])

    def test_a_professor_shows_for_whom_they_are(self):
        words = self.part(self.PAGE, "Philippa Wrenfield", "Accepts")
        self.assertRegex(words, "For Ada: 3, possible fit .* For Bo: 2, weak fit")
        self.only_ada()
        words = self.text(self.PAGE)
        self.assertNotIn("For Ada", words)
        self.assertNotIn("Bo:", words)

    def test_every_region_is_on_the_page(self):
        self.region("nl-zilverdam", status="a new word")
        self.region("cz-modrohrad", status="dropped", status_why="The pay was never found.")
        folded = self.part(self.PAGE, "Regions that you did not choose or dropped (2)", "</")
        for words in ("Lingonfors", "Only one group, and it fits Ada weakly.", "Modrohrad", "The pay was never found."):
            self.assertIn(words, folded)
        self.assertEqual(self.cards(), ["Lakemouth", "Harrowmere", "Zilverdam", "Falkenquell"])

    def test_facts_that_matter_to_the_person_are_shown(self):
        path = next((self.root / "data/professors").glob("*.json"))
        record = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(record | {"facts": ["Group: 3 students & <1> postdoc", 7]}), encoding="utf-8")
        self.assertIn("<ul><li>Group: 3 students &amp; &lt;1&gt; postdoc</li></ul>", self.html("results/regions.html"))

    def test_a_professor_with_a_wrong_region_is_not_lost(self):
        self.professor("lost-soul", "xx-nowhere", ada=5)
        self.assertIn("lost-soul", self.part(self.PAGE, "Professors without a region", "</"))

    def test_a_country_that_was_ruled_out_later_is_marked(self):
        self.change(repo_paths.LIMITS, lambda data: data["excluded_countries"].append({"country": "Canada", "why": "too dark"}))
        self.assertIn("You ruled out this country: too dark", self.part(self.PAGE, "Lakemouth", "Professors"))


class LifePage(PagesCase):
    PAGE = repo_paths.LIFE_PAGE

    def section(self, key: str) -> str:
        """The text of the section of one region."""
        return Reader(self.html(self.PAGE).split(f'<section class="card" id="{key}">')[1].split("</section>")[0]).text

    def test_what_the_person_accepted_and_what_comes_back_is_shown(self):
        def decide(data):
            data["universities"][0]["commute"].update(minutes=70, accepted="We work in the train.")
            data["once"].append({"what": "Second deposit", "amount": 4321, "comes_back": True})
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", decide)
        section = self.section("ca-lakemouth")
        self.assertRegex(section, r"your limit is 45 minutes\.\s+You accepted it: We work in the train\.")
        self.assertRegex(section, r"comes back later, so it is not counted above: Second deposit.*4,321 CAD")

    def test_the_way_of_each_person_is_shown(self):
        self.change(repo_paths.LIMITS, lambda data: data.update(commute_by_person={"bo": {"commute_modes": ["car"], "commute_minutes_by_mode": None}}))
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", lambda data: data["universities"][0].update(commute_by_person={"bo": {"minutes": 17, "mode": "car"}}))
        page = self.text(self.PAGE)
        self.assertIn("Commute of Bo: by car, at most 45 minutes from door to door.", page)
        self.assertRegex(page, r"Bo\s*: 17 minutes by car, to LKT")
        self.assertRegex(self.section("ca-lakemouth"), r"Bo\s*: 17 minutes by car")

    def test_the_wishes_are_grouped_with_the_worst_first(self):
        self.region("ca-lakemouth", topics={"nature": {"verdict": "good", "text": "x"}, "dark": {"verdict": "mixed", "text": "x"}})
        self.change(repo_paths.LIMITS, lambda data: data.update(topics=[{"id": i, "name": i, "kind": "wish"} for i in ("nature", "sun", "dark")]))
        self.assertRegex(self.part(self.PAGE, "Comparison", "Modrohrad"), r"mixed\s*: dark\s*unknown\s*: sun\s*good\s*: nature")

    def too_little(self) -> str:
        """The text of the table "Too little money", or nothing when there is none."""
        parts = self.html(self.PAGE).split("<h2>Too little money")
        return Reader(parts[1].split("</table>")[0]).text if len(parts) > 1 else ""

    def test_every_chosen_or_watched_region_has_a_row_and_a_section(self):
        page = self.html(self.PAGE)
        for key in ("ca-lakemouth", "gb-harrowmere", "cz-modrohrad", "at-falkenquell"):
            self.assertIn(f'<a href="#{key}">', page)
            self.assertIn(f'<section class="card" id="{key}">', page)
        self.assertNotIn("Zilverdam", page)

    def test_the_region_that_fails_only_because_of_money(self):
        words = self.too_little()
        self.assertIn("158 GBP (about 184 EUR)", words)
        self.assertIn("116 EUR in place of 300 EUR", words)
        self.assertNotIn("Falkenquell", words)  # it fails because of the language

    def test_a_lower_limit_lets_it_pass(self):
        self.money_limit(116)
        page = self.text(self.PAGE)
        self.assertNotIn("Too little money", page)
        self.assertRegex(page, r"100 GBP \(about 116 EUR\) passes")

    def test_a_higher_limit_brings_more_regions_into_the_list(self):
        self.money_limit(5000)
        self.assertRegex(self.too_little(), "Lakemouth , Canada watched .* A limit of 562 EUR in place of 5,000 EUR")

    def test_a_dropped_region_keeps_its_numbers_and_comes_back(self):
        self.region("gb-harrowmere", status="dropped", status_why="Too expensive.")
        words = self.too_little()
        self.assertRegex(words, "Harrowmere , United Kingdom dropped 158 GBP")
        self.money_limit(100)
        words = self.part(self.PAGE, "Put aside, but nothing fails now", "Lakemouth, Canada")
        self.assertIn("Harrowmere (dropped): Too expensive.", words)
        self.assertIn('id="gb-harrowmere"', self.html(self.PAGE))

    def test_a_region_that_fails_for_another_reason_too_is_not_promised(self):
        self.money_limit(5000)  # now Falkenquell has too little money, and the language still fails
        self.assertNotIn("Falkenquell", self.too_little())
        self.assertRegex(self.section("at-falkenquell"), "2 fail Money each month, Daily life in English")
        self.region("at-falkenquell", status="dropped")
        self.money_limit(300)
        self.assertNotIn("Falkenquell", self.text(self.PAGE))  # it was dropped, and the language still fails

    def test_pay_that_does_not_cover_the_costs(self):
        self.only_ada()
        words = self.too_little()
        self.assertIn("No limit helps, because the pay does not cover the costs. You would need 1,700 GBP (about 1,977 EUR) each month", words)

    def test_unknown_pay_is_never_a_number(self):
        words = self.section("cz-modrohrad")
        for expected in ("unknown Missing: the pay at Modrohrad Technical University.", "Pay of Ada at Modrohrad Technical University unknown",
                         "Left in a normal month unknown", "The pay at Modrohrad Technical University"):
            self.assertIn(expected, words)
        self.assertNotRegex(words, r"(?<![\d,])0 CZK|None|null|nan")

    def test_the_calculation_is_shown_line_by_line(self):
        words = self.section("gb-harrowmere")
        for line in ("Pay of Ada at University of Harrowmere [1] 1,800 GBP", "Home: 2 rooms, 50 m², Millgate [3] listing of 12 January 2027 −2,150 GBP",
                     "Food [4] −520 GBP", "Council tax [4] students do not pay it 0 GBP", "Left in a normal month 100 GBP", "Your limit, in a normal month 258 GBP (300 EUR)"):
            self.assertIn(line, words)

    def test_an_estimate_and_a_missing_source_are_named(self):
        self.assertIn("Estimate for 2027.", self.text(self.PAGE))
        self.assertIn("English is the language of the country. (no source)", self.text(self.PAGE))
        self.region("at-falkenquell", sources=[])
        self.assertIn("(source s1 is missing)", self.text(self.PAGE))

    def test_a_topic_that_nobody_looked_at_is_unknown(self):
        self.assertIn("Not too dark in winter wish unknown Nobody has looked at this yet.", self.section("cz-modrohrad"))

    def test_an_amount_in_another_currency_is_converted_and_both_are_shown(self):
        def in_yen(data):
            data["universities"][0]["pay"].update(net_per_month=250000, currency="JPY")
            data["homes"][1].update(currency="EUR", cost_per_month=1000)
            data["rates"]["JPY"] = 0.0095
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", in_yen)
        words = self.section("ca-lakemouth")
        self.assertIn("[1] 250,000 JPY, at a rate of 0.0095 2,375 CAD", words)
        self.assertIn("1,000 EUR, at a rate of 1.6 −1,600 CAD", words)
        self.assertIn(f"Left in a normal month {2 * 2375 - 1600 - 1950:,} CAD", words)
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", lambda data: data["rates"].pop("JPY"))
        self.assertIn("unknown Missing: the exchange rate from JPY to CAD.", self.section("ca-lakemouth"))
        self.assertIn("250,000 JPY, and the exchange rate is unknown", self.section("ca-lakemouth"))

    def test_the_savings_and_the_start_are_in_the_list_of_limits(self):
        words = self.part(self.PAGE, "These are your limits", "Comparison")
        self.assertIn("Savings for the move: 5,000 EUR.", words)
        self.assertIn("Start: not before 1 August 2027 and not after 1 February 2028.", words)
        self.change(repo_paths.LIMITS, lambda data: data.update(savings=None, earliest_start=None, latest_start=None))
        words = self.part(self.PAGE, "These are your limits", "Comparison")
        self.assertNotRegex(words, "Savings|Start")

    def test_the_costs_of_the_move(self):
        self.assertRegex(self.section("gb-harrowmere"), "Your savings pay for the move, and 500 GBP .* Visas for two .* 1,050 GBP .* Costs of the move 3,800 GBP Your savings 4,300 GBP \\(5,000 EUR\\)")
        self.assertIn("unknown Missing: the costs of the move.", self.section("cz-modrohrad"))
        self.money_limit(100)
        self.change(repo_paths.LIMITS, lambda data: data["savings"].update(amount=4000))
        self.assertRegex(self.section("gb-harrowmere"), "1 fails Costs of the move")
        words = self.too_little()
        self.assertRegex(words, "Harrowmere , United Kingdom chosen 360 GBP \\(about 419 EUR\\) for the move Savings of 4,419 EUR in place of 4,000 EUR")
        self.assertNotIn("Falkenquell", words)
        self.change(repo_paths.LIMITS, lambda data: data["savings"].update(amount=4419))
        self.assertEqual(self.too_little(), "")

    def test_a_dropped_region_with_too_little_savings_is_not_called_fine(self):
        self.region("gb-harrowmere", status="dropped")
        self.money_limit(100)
        self.assertIn("Put aside, but nothing fails now", self.text(self.PAGE))
        self.change(repo_paths.LIMITS, lambda data: data["savings"].update(amount=4000))
        self.assertNotIn("Put aside, but nothing fails now", self.text(self.PAGE))
        self.assertIn("Harrowmere , United Kingdom dropped 360 GBP", self.too_little())

    def test_what_one_pay_alone_leaves(self):
        words = self.section("ca-lakemouth")
        self.assertIn("Only Ada: −1,450 CAD (about −906 EUR) . The pay does not cover the home and the costs.", words)
        self.assertIn("Only Bo: −1,450 CAD", words)
        self.assertIn("With only one pay: Ada −1,450 CAD, Bo −1,450 CAD", self.part(self.PAGE, "Comparison", "Too little"))
        self.assertIn("Only Ada: unknown", self.section("cz-modrohrad"))
        self.only_ada()
        self.assertNotRegex(self.text(self.PAGE), "Only Ada|only one p")

    def test_without_a_money_limit_nobody_speaks_of_one(self):
        self.change(repo_paths.LIMITS, lambda data: data.update(money_left_per_month=None))
        self.assertNotRegex(self.text(self.PAGE).lower(), r"your (current |money )?limit\b(?! is 45 minutes)")
        self.assertIn("900 CAD (about 562 EUR) is left in a normal month. You set no limit, so the pay only has to cover the costs.", self.section("ca-lakemouth"))
        self.only_ada()
        self.assertNotRegex(self.text(self.PAGE).lower(), r"your (current |money )?limit\b(?! is 45 minutes)|no limit helps")
        self.assertRegex(self.too_little(), "Lakemouth , Canada watched 1,450 CAD .* in a normal month The pay does not cover the costs.")

    def test_a_normal_month_and_the_average_stand_side_by_side(self):
        words = self.section("at-falkenquell")
        for line in ("passes about 1,210 EUR is left in a normal month. That is about 910 EUR more than your limit.", "Left in a normal month about 1,210 EUR", "Extra payments of a year of Ada after tax, such as holiday pay; one twelfth is 320 EUR 3,840 EUR",
                     "Left on average over the year about 1,850 EUR", "Your limit, in a normal month 300 EUR", "Only Ada: about −720 EUR", "2,250 EUR on average"):
            self.assertIn(line, words)
        self.assertIn("at least 300 EUR in a normal month", self.part(self.PAGE, "These are your limits", "Comparison"))
        self.assertIn("about 1,210 EUR in a normal month passes about 1,850 EUR on average over the year", self.part(self.PAGE, "Comparison", "Too little"))
        self.change(repo_paths.LIMITS, lambda data: data["money_left_per_month"].update(counts="average"))
        words = self.section("at-falkenquell")
        for line in ("passes about 1,850 EUR is left each month on average over the year. That is about 1,550 EUR more than your limit.", "Your limit, each month on average over the year 300 EUR", "Only Ada: about −400 EUR"):
            self.assertIn(line, words)
        self.assertIn("at least 300 EUR each month on average over the year", self.part(self.PAGE, "These are your limits", "Comparison"))
        self.assertNotRegex(self.text(self.PAGE), "(missing|limit|passes|fails),? in a normal month")

    def test_the_average_is_offered_when_only_a_normal_month_is_too_little(self):
        self.region("at-falkenquell", topics={"language": {"verdict": "good"}})
        self.money_limit(1500)
        self.assertRegex(self.too_little(), "Falkenquell .* about 290 EUR in a normal month A limit of 1,200 EUR in place of 1,500 EUR Or a limit for the average over the year: there, about 1,850 EUR is left.")

    def test_a_wrong_word_for_what_the_limit_counts_is_a_mistake(self):
        self.change(repo_paths.LIMITS, lambda data: data["money_left_per_month"].update(counts="yearly"))
        self.assertRegex(" ".join(self.warnings()), 'counts should be "normal month" or "average"')

    def test_no_amount_has_cents(self):
        def with_cents(data):
            data["universities"][0]["pay"]["net_per_month"] = 1799.97
            data["costs_per_month"][0]["amount"] = 520.49
        self.change(f"{repo_paths.REGIONS}/gb-harrowmere.json", with_cents)
        self.money_limit(299.5)
        for path in write_pages(self.root):
            self.assertNotRegex(Reader(path.read_text(encoding="utf-8")).text, r"\d\.\d\d")

    def test_a_result_with_an_estimate_is_rounded_and_too_close_is_no_fail(self):
        self.change(f"{repo_paths.REGIONS}/gb-harrowmere.json", lambda data: data["costs_per_month"][0].update(amount=523, certainty="estimate"))
        self.assertIn("fails about 100 GBP (about 110 EUR) is left in a normal month. That is about 160 GBP (about 190 EUR) less than your limit.", self.section("gb-harrowmere"))
        self.change(repo_paths.LIMITS, lambda data: data["money_left_per_month"].update(amount=100, currency="GBP"))
        words = self.section("gb-harrowmere")
        self.assertIn("too close to say about 100 GBP is left in a normal month, and your limit is 100 GBP. Some of the numbers are estimates.", words)
        self.assertNotRegex(words.split("What is unknown")[0], "fail")
        self.assertEqual(self.too_little(), "")
        self.region("gb-harrowmere", status="dropped")
        self.assertIn('id="gb-harrowmere"', self.html(self.PAGE))

    def test_a_rough_guess_is_never_judged(self):
        words = self.part(self.PAGE, "Rough guesses, not checked", "Lakemouth, Canada")
        for expected in ("Lingonfors , Sweden not chosen about 19,000 SEK (about 1,700 EUR)", "Lingonfors University: about 26,000 SEK the salary ladder of another university", "2 rooms near the centre: about 11,000 SEK"):
            self.assertIn(expected, words)
        for status in ("chosen", "watched", "dropped"):
            self.region("se-lingonfors", status=status)
            page = self.html(self.PAGE)
            self.assertNotIn('id="se-lingonfors"', page)
            self.assertEqual(page.count("Lingonfors</strong>"), 1)
            self.assertNotRegex(self.part(self.PAGE, "Rough guesses, not checked", "Lakemouth, Canada"), "pass|fail|fits|unknown|limit is")

    def test_only_rough_guesses_are_enough_for_a_page(self):
        for path in (self.root / repo_paths.REGIONS).glob("*.json"):
            if path.stem != "se-lingonfors":
                path.unlink()
        self.assertIn("Lingonfors", self.text(self.PAGE))

    def test_a_home_that_nobody_checked(self):
        words = self.section("cz-modrohrad")
        self.assertIn("Home: 2 rooms, 55 m², Horní Zahrady [2] unknown whether it fits", words)
        self.assertIn("Whether the home fits: 2 rooms, 55 m², Horní Zahrady", words)
        self.assertNotIn("does not fit", words)

    def test_the_parts_of_a_trip_and_their_limit(self):
        self.assertIn("at most 45 minutes from door to door, at most 15 minutes on foot", self.part(self.PAGE, "These are your limits", "Comparison"))
        self.assertIn("22 minutes by bus from Elm Row (6 on foot, 16 by public transport)", self.section("ca-lakemouth"))
        self.change(repo_paths.LIMITS, lambda data: data.update(commute_minutes_by_mode={"on foot": 5}))
        self.assertIn("It takes 6 minutes on foot, and your limit for that is 5 minutes.", self.section("ca-lakemouth"))

    def test_the_best_combination_says_why_it_is_not_the_highest(self):
        def add(data):
            data["universities"][1]["pay"].update(net_per_month=2900, certainty="official", sources=["s1"])
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", add)
        self.assertRegex(self.section("ca-lakemouth"), r"Ada and Bo at LKT.* More is left with Ada at LKT.*, Bo at Old Mill College \(1,450 CAD \(about 906 EUR\)\), but the commute fails there\.")
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", lambda data: data["universities"][1].update(commute={"minutes": 9, "mode": "walking"}))
        self.assertRegex(self.section("ca-lakemouth"), "More is left with .* but no professor is saved there")
        self.assertIn("9 minutes on foot", self.section("ca-lakemouth"))

    def test_unknown_pay_does_not_hide_the_calculation(self):
        self.change(f"{repo_paths.REGIONS}/ca-lakemouth.json", lambda data: data["universities"][1].update(commute={"minutes": 9, "mode": "walking"}))
        self.money_limit(1000)
        self.assertIn("unknown Another university could be enough. Missing: the pay at Old Mill College.", self.section("ca-lakemouth"))
        self.assertIn("900 CAD (about 562 EUR) in a normal month unknown Not enough with this pay. Missing: the pay at Old Mill College.", self.part(self.PAGE, "Comparison", "Too little"))
        self.assertNotIn("Lakemouth", self.too_little())

    def test_an_employer_is_explained_where_the_name_appears_first(self):
        words = self.section("ca-lakemouth")
        self.assertTrue(words[words.index("Old Mill College"):].startswith("Old Mill College : A small public college"))

    def test_the_partner_who_does_not_search_is_explained(self):
        self.assertNotIn("not counted", self.text(self.PAGE))
        self.change(repo_paths.SETTINGS, lambda data: data.update(others=[{"who": "partner"}]))
        self.assertIn("does not search is not counted", self.text(self.PAGE))


class ProfilePage(PagesCase):
    PAGE = repo_paths.PROFILE_PAGE

    def test_the_profiles_of_all_people(self):
        reader = Reader(self.html(self.PAGE))
        self.assertIn("tell your agent what is wrong", reader.text)
        for path in (self.root / "people").rglob("*.md"):
            heading = path.read_text(encoding="utf-8").splitlines()[0].strip("# ")
            self.assertIn(heading, reader.text)

    def test_what_they_need_together_has_a_card_of_its_own_at_the_top(self):
        page = self.html(self.PAGE)
        self.assertLess(page.index("What you need together</h2>"), page.index("Ada&#x27;s profile</h2>"))
        self.assertEqual(page.count('<section class="card">'), 3)
        (self.root / "people/together.md").write_text("A kitchen.", encoding="utf-8")
        self.assertIn("What you need together A kitchen. Ada's profile", self.text(self.PAGE))
        (self.root / "people/together.md").unlink()
        self.assertNotIn("What you need together", self.text(self.PAGE))

    def test_a_missing_profile_is_named(self):
        (self.root / "people/bo/profile.md").unlink()
        self.assertIn("Bo There is no profile yet.", self.text(self.PAGE))


class Markdown(unittest.TestCase):
    def same(self, source: str, expected: str) -> None:
        self.assertEqual(to_html(source).replace("\n", ""), expected)

    def test_running_text(self):
        self.same("One **bold *and* word**, _it_, `a<b` and\nmore.", "<p>One <strong>bold <em>and</em> word</strong>, <em>it</em>, <code>a&lt;b</code> andmore.</p>")
        self.same("# Title #\n## `x`", "<h1>Title</h1><h2><code>x</code></h2>")
        self.same("snake_case_name, 2 * 3 * 4, 5*3*2, **open", "<p>snake_case_name, 2 * 3 * 4, 5*3*2, **open</p>")
        self.same(r"\*no\* `*no*`", "<p>*no* <code>*no*</code></p>")
        self.same("one\n\ntwo\n\n---", "<p>one</p><p>two</p><hr>")
        self.same("```\n<b> *x*\n```", "<pre><code>&lt;b&gt; *x*</code></pre>")

    def test_links(self):
        a = '<a href="https://example.org/a_(b)" rel="noreferrer">'
        self.same("[the *page*](https://example.org/a_(b))", f"<p>{a}the <em>page</em></a></p>")
        self.same("See https://example.org/a_b.", '<p>See <a href="https://example.org/a_b" rel="noreferrer">https://example.org/a_b</a>.</p>')
        self.same("[https://example.org](https://example.org/a_(b))", f"<p>{a}https://example.org</a></p>")
        self.same("[x](javascript:alert(1))", "<p>[x](javascript:alert(1))</p>")
        self.same('[x](https://e.org/"onclick="y)', '<p><a href="https://e.org/&quot;onclick=&quot;y" rel="noreferrer">x</a></p>')

    def test_lists(self):
        self.same("- a\n- b\n  goes on\n\nend", "<ul><li>a</li><li>bgoes on</li></ul><p>end</p>")
        self.same("3. c\n4. d", '<ol start="3"><li>c</li><li>d</li></ol>')
        self.same("1. a\n   - x\n   - y\n2. b", '<ol start="1"><li>a<ul><li>x</li><li>y</li></ul></li><li>b</li></ol>')
        self.same("- a\n\n- b", "<ul><li>a</li><li>b</li></ul>")
        self.same("- a\n    - b\n        - deep", "<ul><li>a<ul><li>b</li><li>deep</li></ul></li></ul>")
        self.same("I start in\n2027. That is late.", "<p>I start in2027. That is late.</p>")
        self.same("Likes:\n- a", "<p>Likes:</p><ul><li>a</li></ul>")

    def test_tables(self):
        page = to_html("| A | B |\n| --- | :-: |\n| 1 | x \\| **y** |\n| 2 |\n\nend")
        self.assertIn("<th>A</th><th>B</th>", page)
        self.assertIn("<td>1</td><td>x | <strong>y</strong></td>", page)
        self.assertIn("<td>2</td><td></td>", page)
        self.assertIn("<p>end</p>", page)

    def test_html_in_the_text_stays_text(self):
        for source in ("<script>x</script>", "- <b>", "# <b>", "| <b> |\n| --- |\n| <i> |", "**<b>**", "[<b>](https://e.org)", "```\n</code>", "<!-- x -->", "&lt;"):
            self.assertNotRegex(to_html(source), r"<(script|b>|i>|!--)|</code>.*</code>")
        self.same("&lt;", "<p>&amp;lt;</p>")

    def test_no_words_are_lost(self):
        for path in (ROOT / "tests/example/people").rglob("*.md"):
            source = path.read_text(encoding="utf-8")
            plain = re.sub(r"\(https?://\S+\)", "", source)
            self.assertEqual(re.findall(r"[^\W\d_]+", Reader(to_html(source)).text), re.findall(r"[^\W\d_]+", plain))


class Words(unittest.TestCase):
    def test_days_and_amounts(self):
        self.assertEqual(day("2027-01-10"), "10 January 2027")
        self.assertEqual([day(None), day("soon"), day("2027-13-01")], ["unknown", "soon", "2027-13-01"])
        amounts = [amount(v, "EUR").replace("\u00a0", " ") for v in (34500, 0, -200, 0.01, 299.6, None)]
        self.assertEqual(amounts, ["34,500 EUR", "0 EUR", "−200 EUR", "0 EUR", "300 EUR", "unknown"])


if __name__ == "__main__":
    unittest.main()
