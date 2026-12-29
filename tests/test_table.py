"""results/posts.html, data/posts/INDEX.md, and what the commands show, list, status and mark say. No network."""
import contextlib
import io
import re
import unittest
from html.parser import HTMLParser
from unittest import mock

import phd_search
import repo_paths
from base import DAY, RepositoryCase, advert, day, find, grade, source
from watch.posts import url_key
from watch import engine, lookup, table

KEY = "S-2027-01-11-001"


class Page(HTMLParser):
    """The rows of the page, as {column: text}, for each person."""

    def __init__(self, text):
        super().__init__()
        self.people, self.columns, self.cell, self.links, self.scripts, self.why = {}, [], None, [], 0, False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section":
            self.rows = self.people[attrs["id"]] = []
            self.columns = []
        elif tag == "tr" and "data-index" in attrs:
            self.rows.append([])
        elif tag == "td":
            self.cell = ""
        elif attrs.get("class") == "why":
            self.why = True
        elif tag == "a":
            self.links.append(attrs["href"])
        elif tag == "script":
            self.scripts += 1

    def handle_data(self, text):
        if self.cell is not None and not self.why:  # the reason of a grade stands in the cell of the title
            self.cell += text

    def handle_endtag(self, tag):
        self.why = self.why and tag != "div"
        if tag == "td":
            self.rows[-1].append(self.cell)
            self.cell = None

    def table(self, person):
        names = [c[0] for c in table._COLUMNS]
        return [dict(zip(names, row)) for row in self.people[person]]


class TableCase(RepositoryCase):
    """Two posts for Ada (one of a deep search) and one for Bo."""

    def setUp(self):
        super().setUp()
        self.finds(find(KEY, title="Vague title", deadline="2027-02-01"))
        self.run_day(source("site", [advert(1, "PhD in protein folding", "Planning.", deadline="2027-01-20"), advert(2, deadline="2027-01-11")]))
        self.grades(**{KEY: grade("ada", 5, "Jörg Müller", display_title="PhD position on moving proteins", group="Protein Lab", supervisor_source="inferred", complications=True,
                                  group_checked="2027-01-11", group_files=["mueller-lkt"], graded_by="ada",
                                  history=[{"grade": 4, "graded_on": "2027-01-10", "graded_by": "agent", "why_changed": "Ada's feedback."}])})
        posts = repo_paths.POSTS
        self.write(f"{posts}/notes/{KEY}.md", "# Note\n\n## Fit\n\nWhy it fits.\n\n## Complications\n\n- It starts\n- too early.\n\n## History\n\nOld.\n")
        self.write(f"{posts}/adverts/{KEY}.txt", "advert")
        self.write(f"{posts}/groups/mueller-lkt.md", "# Jörg Müller, LKT\n\nWatches single proteins.\n")
        self.write(repo_paths.FEEDBACK, f'{{"date": "2027-01-11", "given_by": "ada", "key": "{KEY}", "agent_grade": 4, "given_grade": 5, "words": "Fun."}}\n')
        self.write(f"{repo_paths.PROFESSORS}/lovelace-lkt.json", {"name": "Ada Lovelace", "group": "Protein Lab", "university": "LKT", "region": "ca-lakemouth",
                                                                 "fit": {"ada": {"grade": 4, "why": "Moving proteins."}}, "accepts_students": "unknown", "themes": ["folding"]})

    def page(self, on=DAY):
        self.warnings = []
        table.write_table(self.root, on, self.warnings)
        self.text = (self.root / repo_paths.POSTS_PAGE).read_text(encoding="utf-8")
        return Page(self.text)


class PostsPageTests(TableCase):
    def test_the_rows_show_what_is_known(self):
        page = self.page()
        first, second = page.table("ada")
        self.assertEqual((first["ID"], first["Grade"], first["Status"], first["Deadline"], first["Supervisor / group"], first["Complications"]), ("A-002", "—", "open", "20 January 2027", "—", "—"))
        self.assertEqual((second["ID"], second["Grade"], second["Post"], second["Supervisor / group"], second["Complications"]),
                         ("A-001", "5", "PhD position on moving proteins", "Jörg Müller, Protein Lab (inferred)", "yes, see the note"))
        self.assertEqual(page.table("bo")[0]["Status"], "closed")

    def test_the_table_names_each_complication(self):
        # A person once saw a column that said only "complications", and had to ask for every post what it meant.
        self.grades(B_001=grade("bo", 3, complications=True, problems=["It starts <early>", "Dutch is required"], reason="Bridges & towers.",
                                deadline="2027-03-01", deadline_checked="2027-01-12"))
        self.assertIn("It starts &lt;early&gt;<br>Dutch is required", (self.page(), self.text)[1])
        self.assertIn('<div class="why">Bridges &amp; towers.</div>', self.text)
        self.assertIn("Complications: It starts <early>; Dutch is required", lookup.list_posts(self.root, "bo", today=DAY))
        self.grades(B_001=grade("bo", 3))
        self.assertEqual(self.page().table("bo")[0]["Complications"], "none")

    def test_a_correction_counts_also_without_a_grade(self):
        self.grades(B_001={"person": "bo", "deadline": "2027-03-01", "deadline_checked": "2027-01-12", "start_text": "May 2027", "start_date": "2027-05-01"})
        [row] = self.page().table("bo")
        self.assertEqual((row["Status"], row["Deadline"], row["Expected start"], row["Grade"]), ("open", "1 March 2027", "May 2027", "—"))

    def test_calls_are_named_when_only_good_grades_are_asked_for(self):
        self.grades(A_002=grade("ada", "call"))
        self.assertIn("Also open: 1 call where the person writes the project, so there is no grade: A-002 (closes 20 January 2027)", lookup.list_posts(self.root, min_grade=3, today=DAY))
        self.assertNotIn("Also open", lookup.list_posts(self.root, min_grade=3, closes_within=2, today=DAY))

    def test_a_correction_of_an_agent_replaces_what_the_watch_read(self):
        self.grades(B_001=grade("bo", 3, start_text="1 October 2027", start_date="2027-10-01", deadline="2027-03-01", deadline_checked="2027-01-12"))
        [row] = self.page().table("bo")
        self.assertEqual((row["Status"], row["Deadline"], row["Expected start"]), ("open", "1 March 2027", "1 October 2027"))

    def test_the_newer_date_counts_when_the_watch_saw_the_deadline_move_later(self):
        self.grades(B_001=grade("bo", 3, deadline="2027-03-01", deadline_checked="2027-01-12"))
        self.run_day(source("site", [advert(2, deadline="2027-04-01")]), on=day(3))
        self.assertEqual(self.page().table("bo")[0]["Deadline"], "1 April 2027")

    def test_a_post_is_open_on_the_day_of_its_deadline(self):
        self.assertEqual([self.page(day(n)).table("bo")[0]["Status"] for n in (-1, 0)], ["open", "closed"])  # it closes on 11 January, the day before DAY

    def test_a_post_without_a_deadline_becomes_old(self):
        self.run_day(source("new", [advert(7, "PhD candidate in timber structures")]))
        self.assertEqual([[r["Status"] for r in self.page(day(n)).table("bo")][0] for n in (0, 60, 61)], ["open", "open", "open (old, no deadline)"])

    def test_text_from_an_advert_never_becomes_html_or_a_script(self):
        evil = "PhD in bridge design <script>alert(1)</script><img src=x onerror=alert(1)>"
        self.run_day(source("evil", [advert(8, evil, url="javascript:alert(1)")]), on=day(1))
        page = self.page(day(1))
        self.assertEqual(page.scripts, 1)  # only the page's own
        self.assertNotIn("<img", self.text)
        self.assertFalse([link for link in page.links if not link.startswith("https://")])
        self.assertIn(evil, [r["Post"] for r in page.table("bo")])

    def test_a_job_site_with_a_problem_is_named_on_the_page(self):
        self.assertNotIn("could not be read", self.page() and self.text)
        self.run_day(source("site", fails=RuntimeError("down")), on=day(1))
        self.page(day(1))
        self.assertIn("could not be read, so new posts may be missing. Ask your agent to repair them: site.", self.text)

    def test_a_new_copy_gets_its_posts_page_with_the_first_post(self):
        (self.root / repo_paths.WATCH / "register.json").unlink()
        self.assertEqual(table.write_table(self.root, DAY, []), [])

    def test_a_page_that_exists_never_shows_posts_that_are_gone(self):
        self.page()
        (self.root / repo_paths.WATCH / "register.json").unlink()
        self.assertEqual(self.page().people, {"ada": [], "bo": []})
        self.assertIn("No posts yet.", self.text)

    def test_ids_are_ordered_by_their_number(self):
        register = self.read(f"{repo_paths.WATCH}/register.json")
        one = next(i for i in register["items"] if i["person"] == "bo")
        register["items"] += [{**one, "id": f"B-{n}", "deadline": None} for n in (1000, 998, 999)]
        self.write(f"{repo_paths.WATCH}/register.json", register)
        self.assertEqual([r["ID"] for r in self.page().table("bo")], ["B-998", "B-999", "B-1000", "B-001"])

    def test_the_index_links_each_post_to_its_files(self):
        self.page()
        text = (self.root / repo_paths.POSTS / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn(f"| A-001 | 5 | PhD position on moving proteins | Jörg Müller | [mueller-lkt](groups/mueller-lkt.md) | [note](notes/{KEY}.md) | [advert](adverts/{KEY}.txt) |", text)
        self.assertIn("| Jörg Müller, LKT | [mueller-lkt](groups/mueller-lkt.md) | A-001 |", text)
        self.assertEqual(self.warnings, [])


class ShowTests(TableCase):
    def show(self, query):
        return lookup.show(self.root, query, DAY)

    def test_an_id_a_key_or_a_link_gives_everything_about_the_post(self):
        for query in ("A-001", " a-001 ", KEY, f"http://www.example.org/{KEY}/"):
            out = self.show(query)
            for part in ("# A-001: PhD position on moving proteins", "Title in the advert: Vague title", "Grade: 5 (by Ada on 10 January 2027", "Earlier grade: 4",
                         "Ada: grade 4 to 5. \"Fun.\"", "Why it fits.", "Watches single proteins.", "Regions: ca-lakemouth"):
                self.assertIn(part, out, query)
            self.assertNotIn("A-002", out)

    def test_other_links_to_the_same_post_find_it(self):
        register = self.read(f"{repo_paths.WATCH}/register.json")
        next(i for i in register["items"] if i["id"] == "A-001")["url"] = "https://www.academictransfer.com/en/jobs/365744/phd-position-on-proteins/"
        self.write(f"{repo_paths.WATCH}/register.json", register)
        for query in ("https://www.academictransfer.com/nl/jobs/365744/phd-positie/", "https://www.academictransfer.com/en/jobs/365744/",
                      "https://www.academictransfer.com/en/jobs/365744/phd-position-on-proteins/?utm_source=x", "365744"):
            self.assertIn("# A-001:", self.show(query), query)
        self.assertIn("No post in the table has this link", self.show("https://www.academictransfer.com/en/jobs/365745/"))
        self.assertIn("Nothing found", self.show("365745"))

    def test_which_links_belong_to_one_post(self):
        same = [("https://jobs.wu.ac.at/Research-eng-j2966.html", "https://jobs.wu.ac.at/Forschung-deu-j2966.html"),
                ("https://www.kuleuven.be/personeel/jobsite/jobs/60789281?lang=en", "https://www.kuleuven.be/personeel/jobsite/jobs/60789281"),
                ("https://liu.se/en/work-at-liu/vacancies/30232", "https://liu.se/jobba-pa-liu/lediga-jobb/30232"),
                ("https://careers.epfl.ch/job/Lausanne-PhD-2027/1458287074/", "https://careers.epfl.ch/job/x/1458287074/?locale=fr_FR"),
                ("https://karriere.jku.at/a/showJobOfferDetail.do?jobOfferId=8a7ec363a2", "https://karriere.jku.at/a/showJobOfferDetail.do?j=&jobOfferId=8a7ec363a2"),
                ("https://example.org/open-post?utm_source=x", "http://example.org/open-post/"),
                ("https://example.org/open-post?id=3&lang=de", "https://example.org/open-post?id=3")]
        same.append(("https://uu.varbi.com/en/what:job/jobID:779123/", "https://uu.varbi.com/what:job/jobID:779123/type:job/"))
        other = [("https://jobs.tuwien.ac.at/Job/270011", "https://jobs.tuwien.ac.at/Job/270012"), ("https://a.org/jobs/365744", "https://b.org/jobs/365744"),
                 ("https://example.org/jobs/2027/phd-a", "https://example.org/jobs/2027/phd-b"), ("https://example.org/post?id=3", "https://example.org/post?id=4"),
                 ("https://example.org/#/job/2001", "https://example.org/#/job/2002")]
        for a, b in same:
            self.assertEqual(url_key(a), url_key(b))
        for a, b in other:
            self.assertNotEqual(url_key(a), url_key(b))

    def test_a_name_finds_posts_groups_and_professors(self):
        self.assertIn("# A-001", self.show("muller"))  # accents and capitals do not matter
        self.assertIn("3 posts in the table", self.show("Lakemouth"))
        out = self.show("lovelace")
        for part in ("No posts in the table", "Ada Lovelace, LKT", "Fit for Ada: 4. Moving proteins.", "Accepts students: unknown."):
            self.assertIn(part, out)

    def test_what_is_not_there_is_said(self):
        self.assertIn("Nothing found", self.show("Nobody"))
        self.assertIn("No post in the table has this link", self.show("https://example.org/none"))
        self.assertIn(f"A new one belongs in {repo_paths.POSTS}/notes/A-002.md", self.show("A-002"))
        with self.assertRaises(SystemExit):
            self.show(" ")


class ListAndStatusTests(TableCase):
    def ids(self, **options):
        return re.findall(r"^([A-Z]-\d+),", lookup.list_posts(self.root, today=DAY, **options), re.M)

    def test_the_list_holds_open_posts_with_the_soonest_deadline_first(self):
        self.assertEqual(self.ids(), ["A-002", "A-001"])  # B-001 is closed
        self.assertEqual((self.ids(min_grade=4), self.ids(closes_within=10), self.ids(not_graded=True), self.ids(person="bo")), (["A-001"], ["A-002"], ["A-002"], []))
        self.assertIn("Complications: It starts too early.", lookup.list_posts(self.root, today=DAY))

    def test_posts_that_the_person_applied_to_are_left_out(self):
        self.write(f"{repo_paths.POSTS}/marks.json", {"marks": {"A-002": {"status": "applied", "date": "2027-01-12", "note": ""}}})
        self.assertEqual(self.ids(), ["A-001"])

    def test_a_post_without_a_deadline_does_not_close_soon(self):
        self.run_day(source("new", [advert(7, "PhD candidate in timber structures")]))
        self.assertEqual((self.ids(person="bo"), self.ids(person="bo", closes_within=300)), (["B-002"], []))

    def test_the_status_asks_about_a_place_until_somebody_answers(self):
        self.run_day(source("far", [advert(8, "PhD candidate in timber structures", location="Farport", deadline="2027-03-01")]))
        self.assertIn('Question about ca-lakemouth: is "Farport" within reach? B-002 would be there.', lookup.status(self.root, DAY))
        name = f"{repo_paths.REGIONS}/ca-lakemouth.json"
        for field in ("cities", "out_of_reach"):
            before = self.read(name)
            self.write(name, {**before, field: [*before.get(field, []), "Farport"]})
            self.assertNotIn("Farport", lookup.status(self.root, DAY))
            self.write(name, before)

    def test_the_status_says_where_the_search_stands(self):
        self.write(repo_paths.DECISIONS, "# Decisions\n\nCurrent step: 5. Daily watch\n")
        self.run_day(source("site", fails=RuntimeError("down")), on=day(1))
        out = lookup.status(self.root, day(1))
        for part in ("Current step: 5. Daily watch", "People who search: Ada, Bo", "Professors: 1", "Regions: 1 watched", "3 in the table, 2 open, 1 open without a grade",
                     "Last run of the watch: 13 January 2027, 0 days ago", "site: not read since 12 January 2027. RuntimeError: down"):
            self.assertIn(part, out)


class CommandTests(TableCase):
    def call(self, *args):
        out = io.StringIO()
        with mock.patch.object(phd_search, "ROOT", self.root), contextlib.redirect_stdout(out):
            self.assertEqual(phd_search.main(list(args)), 0)
        return out.getvalue()

    def test_mark_is_shown_in_the_table_and_can_be_undone(self):
        self.assertIn('A-002 is now "applied"', self.call("mark", "a-002", "applied", "--note", "sent by email"))
        row = lambda: next(r for r in Page((self.root / repo_paths.POSTS_PAGE).read_text(encoding="utf-8")).table("ada") if r["ID"] == "A-002")
        self.assertEqual(row()["Status"], "applied: sent by email")
        self.assertIn("Applied: 1", self.call("status"))
        self.call("mark", "A-002", "open")
        self.assertNotIn("applied", row()["Status"])

    def test_grades_and_marks_follow_a_find_whose_table_id_changes(self):
        # When two versions of the table are put together, a find can get another number. Its old number then belongs to another post.
        self.call("mark", "A-001", "applied")
        register = self.read(f"{repo_paths.WATCH}/register.json")
        for item in register["items"]:
            item["id"] = {"A-001": "A-002", "A-002": "A-001"}.get(item["id"], item["id"])
        self.write(f"{repo_paths.WATCH}/register.json", register)
        self.call("render")
        rows = {r["ID"]: (r["Grade"], r["Status"]) for r in Page((self.root / repo_paths.POSTS_PAGE).read_text(encoding="utf-8")).table("ada")}
        self.assertEqual(rows, {"A-002": ("5", "applied"), "A-001": ("—", "open")})
        self.call("mark", "A-002", "open")
        self.assertEqual(self.read(f"{repo_paths.POSTS}/marks.json"), {"marks": {}})

    def test_a_later_find_never_hides_the_grade_that_a_person_gave(self):
        self.grades(A_002=grade("ada", 1, graded_by="ada"), **{"S-2027-01-12-009": grade("ada", 4)})
        self.finds(find(KEY), find("S-2027-01-12-009", url="https://example.org/1"))  # the link of A-002
        self.call("add-finds")
        rows = {r["ID"]: r["Grade"] for r in Page((self.root / repo_paths.POSTS_PAGE).read_text(encoding="utf-8")).table("ada")}
        self.assertEqual((rows["A-002"], len(rows)), ("1", 2))

    def test_a_new_find_is_saved_under_its_search_key(self):
        self.finds(find(KEY), find("S-2027-01-12-001", title="Another find"))
        self.call("add-finds")
        self.assertIn(f"{repo_paths.POSTS}/notes/S-2027-01-12-001.md", self.call("show", "Another find"))

    def test_a_private_word_on_a_page_is_reported(self):
        # Two private reasons once reached the pages, although the agent had promised to keep them off.
        settings = self.read(repo_paths.SETTINGS)
        self.write(repo_paths.SETTINGS, {**settings, "never_show": ["asthma", "Child"]})
        self.assertNotIn("PRIVATE", self.call("render"))
        place = self.read(f"{repo_paths.REGIONS}/ca-lakemouth.json")
        place["sources"].append({"id": "s99", "title": "Air", "url": "https://example.org/asthma-report", "read": "2027-01-10"})
        self.write(f"{repo_paths.REGIONS}/ca-lakemouth.json", place)
        self.grades(B_001=grade("bo", 3, reason="Good, and childcare is near."))
        out = self.call("render")
        self.assertIn('PRIVATE: results/life.html shows "asthma"', out)
        self.assertIn('PRIVATE: the grade of B-001 shows "Child"', out)
        self.assertEqual(out.count("PRIVATE"), 2)

    def test_a_wrong_word_in_the_marks_stops_nothing(self):
        self.write(f"{repo_paths.POSTS}/marks.json", {"marks": {"A-002": {"status": "not applying"}, "B-001": "applied"}})
        out = self.call("render")
        self.assertEqual(out.count("has no status that the program knows"), 2)
        self.call("mark", "A-002", "applied")
        marks = self.read(f"{repo_paths.POSTS}/marks.json")["marks"]
        self.assertEqual((marks["A-002"]["status"], marks["B-001"]), ("applied", "applied"))  # the other wrong one is not deleted

    def test_mark_refuses_an_unknown_post_and_a_damaged_file(self):
        with self.assertRaisesRegex(SystemExit, "No post"):
            self.call("mark", "A-999", "applied")
        self.write(f"{repo_paths.POSTS}/marks.json", "{")
        with self.assertRaisesRegex(SystemExit, "could not be read"):
            self.call("mark", "A-002", "applied")
        self.assertEqual((self.root / repo_paths.POSTS / "marks.json").read_text(encoding="utf-8"), "{")

    def test_add_finds_and_render_write_the_pages(self):
        self.finds(find(KEY), find("S-2027-01-12-001", title="Another find"))
        out = self.call("add-finds")
        self.assertIn("A-003 from S-2027-01-12-001: Another find", out)
        self.assertIn(repo_paths.POSTS_PAGE, out)

    def test_run_writes_the_pages_too(self):
        with mock.patch.object(phd_search, "load_sources", side_effect=lambda names: [source(n) for n in names]):
            self.assertIn(repo_paths.POSTS_PAGE, self.call("run"))
            self.assertNotIn(repo_paths.POSTS_PAGE, self.call("run", "--no-pages"))

    def test_an_unknown_person_is_named(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(err):
            self.call("list", "--person", "carl")
        self.assertIn("nobody has the key 'carl'", err.getvalue())

    def test_run_without_a_watched_region_reads_nothing(self):
        for path in (self.root / repo_paths.REGIONS).glob("*.json"):
            path.unlink()
        self.assertIn("Nothing to read", self.call("run"))

    def test_run_uses_the_readers_of_the_watched_regions(self):
        with mock.patch.object(phd_search, "load_sources", side_effect=lambda names: [source(n) for n in names]) as load:
            self.call("run", "--dry-run")
            self.call("run", "--dry-run", "--sources", "x, y")
        self.assertEqual([c.args[0] for c in load.call_args_list], [["lakemouth_jobs"], ["x", "y"]])


if __name__ == "__main__":
    unittest.main()
