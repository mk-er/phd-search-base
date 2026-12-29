"""The daily run, above all when something goes wrong: a site, an advert or a file. Fake sources, no network."""
import json
import unittest
from unittest import mock

import repo_paths
from base import DAY, RepositoryCase, advert, day, find, grade, source
from watch import engine
from watch.common import START_READER, Stub
from watch.saved_run import SavedSource

HUB = "PhD candidate in bridge design"
WATCH, REGION = repo_paths.WATCH, f"{repo_paths.REGIONS}/ca-lakemouth.json"


class NewPostTests(RepositoryCase):
    def test_a_post_is_added_once(self):
        site = source("site", [advert(1)])
        self.assertEqual([self.run_day(site), self.run_day(site, on=day(1))], [[HUB], []])
        [item] = self.items
        self.assertEqual((item["id"], item["person"], item["first_seen"], item["matches"][0]["region"]), ("B-001", "bo", "2027-01-12", "ca-lakemouth"))

    def test_a_post_for_both_people_gets_an_id_for_each(self):
        self.run_day(source("site", [advert(1, "PhD in single-molecule sensors for fatigue", "With fluorescence, microscopy, steel and vibration.")]))
        self.assertEqual(sorted(i["id"] for i in self.items), ["A-001", "B-001"])

    def test_the_run_says_what_almost_matched(self):
        result = engine.run(self.root, [source("site", [advert(1, "PhD candidate in glass towers", "Vibration of glass."), advert(2, "PhD candidate in law", "Contracts.")])], today=DAY, dry_run=True, pause=0)
        self.assertEqual([(title, words) for _, words, title in result["near"]], [("PhD candidate in glass towers", "vibration (bo)")])
        self.assertNotIn("near", result["log"]["sources"]["site"])

    def test_each_site_is_reported_as_soon_as_it_is_read(self):
        # A first run takes many minutes. Without a word in between, a person thought that it was stuck.
        told, sites = [], [source("one", [advert(1)]), source("two", [])]
        sites[1].list_posts = lambda: told.append("reading two") or []
        engine.run(self.root, sites, today=DAY, dry_run=True, pause=0, tell=lambda name, entry: told.append((name, entry["listed"])))
        self.assertEqual(told, [("one", 1), "reading two", ("two", 0)])

    def test_changed_keywords_are_tried_on_the_saved_adverts(self):
        # Every change of a keyword once meant to read all sites again, until one of them refused to answer.
        site = source("site", [advert(1), advert(2, "PhD candidate in glass towers", "Vibration of glass.")], MONTH_FIRST_DATES=True)
        run = lambda again, module=site: [i["title"] for i in engine.run(self.root, [SavedSource(module, self.root, again)], today=DAY, dry_run=True, pause=0)["new"]]
        self.assertEqual(run(False), [HUB])
        settings = self.read(repo_paths.SETTINGS)
        settings["people"]["bo"]["keywords"]["core"].append("glass tower")
        self.write(repo_paths.SETTINGS, settings)
        silent = source("site", fails=RuntimeError("asked again"), unreadable=("1", "2"))
        self.assertEqual(run(True, silent), [HUB, "PhD candidate in glass towers"])
        self.assertTrue(SavedSource(site, self.root, True).MONTH_FIRST_DATES)
        self.assertFalse((self.root / WATCH).exists())

    def test_a_dry_run_saves_nothing(self):
        self.assertEqual(self.run_day(source("site", [advert(1)]), dry_run=True), [HUB])
        self.assertFalse((self.root / WATCH).exists())

    def test_posts_that_are_no_phd_are_left_out_of_a_loose_source(self):
        posts = [advert(1, "Researcher in bridge design", "A permanent post."), advert(2, "Researcher in timber structures", "You work towards a PhD degree. Sensors and steel.")]
        self.assertEqual(self.run_day(source("loose", posts, LOOSE_PHD_FILTER=True)), ["Researcher in timber structures"])

    def test_the_source_says_in_which_order_it_writes_dates(self):
        text = "Sensors and steel. Entry date: 02/01/2027"
        self.run_day(source("us", [advert(1, text=text)], MONTH_FIRST_DATES=True), source("eu", [advert(2, "PhD candidate in timber structures", text)]))
        self.assertEqual({i["title"]: i["start"]["parts"][0]["date"] for i in self.items}, {HUB: "2027-02-01", "PhD candidate in timber structures": "2027-01-02"})


class SameAdvertTests(RepositoryCase):
    TITLE, TEXT = "PhD position in protein folding", "With microscopy."

    def test_titles_that_share_half_of_their_words_are_two_posts(self):
        self.two(advert(1, "PhD in bridge design with steel"), advert(9, "PhD in bridge design for railways", url="https://other.example/9"))
        self.assertEqual(len(self.items), 2)

    def test_a_general_title_never_hides_another_post(self):
        for n, title in enumerate(("Wissenschaftliche*r Mitarbeiter*in (w/m/d)", "PhD position in dynamics")):
            text = "With bridge design, steel and vibration. PhD."
            self.two(advert(f"a{n}", title, text, url=f"https://one.example/{n}"), advert(f"b{n}", title, text, url=f"https://two.example/{n}", deadline="2027-03-01"))
            self.assertEqual(len([i for i in self.items if i["title"] == title]), 2, title)
        self.two(advert("c", "PhD position in fatigue", text, url="https://one.example/c", deadline="2027-03-01"), advert("d", "PhD in fatigue", text, url="https://two.example/d", deadline="2027-03-01"))
        self.assertEqual(len([i for i in self.items if "fatigue" in i["title"]]), 1)  # one word, and both name the same day

    def test_a_second_site_adds_what_the_first_one_did_not_say(self):
        self.two(advert(1), advert(9, text="Sensors and steel. Start date: 1 October 2027", url="https://other.example/9", deadline="2027-03-01"))
        [item] = self.items
        self.assertEqual((item["deadline"], item["start"]["parts"][0]["date"]), ("2027-03-01", "2027-10-01"))

    def test_a_closed_post_does_not_hide_a_new_one_with_the_same_title(self):
        self.run_day(source("board", [advert(1, deadline="2027-01-20")]))
        new = advert("n", url="https://lkt.example/new")
        self.assertEqual(self.run_day(source("own", [new]), on=day(5)), [])  # still open, so it is the same post
        self.assertEqual(self.run_day(source("other", [{**new, "source_id": "m", "url": "https://lkt.example/june"}]), on=day(150)), [HUB])
        self.assertEqual(self.run_day(source("own", [new]), on=day(151)), [])  # this one was joined to the first post, and stays there

    def test_a_deadline_that_moved_is_seen_although_a_keyword_changed(self):
        site = lambda deadline: source("site", [advert(1, deadline=deadline)])
        self.run_day(site("2027-01-20"))
        settings = self.read(repo_paths.SETTINGS)
        settings["people"]["bo"]["keywords"]["core"].append("glass towers")
        self.write(repo_paths.SETTINGS, settings)
        self.run_day(source("unrelated"), on=day(2))  # a run that stops before this site does not lose the old date
        self.run_day(site("2027-02-28"), on=day(3))
        self.assertEqual([i["deadline"] for i in self.items], ["2027-02-28"])

    def two(self, first, second):
        return self.run_day(source("one", [first]), source("two", [second]))

    def test_the_same_post_on_two_sites_is_one_post(self):
        self.two(advert(1, deadline="2027-02-15"), advert(9, "PhD Candidate: Bridge Design", deadline="2027-02-15", url="https://other.example/9"))
        self.assertEqual([i["source_ids"] for i in self.items], [["one:1", "two:9"]])

    def test_another_deadline_or_another_university_is_another_post(self):
        self.two(advert(1, deadline="2027-02-15"), advert(9, deadline="2027-03-15", url="https://other.example/9"))
        self.assertEqual(len(self.items), 2)
        self.two(advert(3, self.TITLE, self.TEXT, deadline="2027-02-15"),
                 advert(8, self.TITLE, self.TEXT, employer="Harbour College", location="Old Mill", deadline="2027-02-15", url="https://other.example/8"))
        self.assertEqual(len([i for i in self.items if i["title"] == self.TITLE]), 2)

    def test_two_universities_of_one_city_are_never_the_same(self):
        title, text = "University assistant predoctoral", "Sensors, steel and bridge design."
        self.two(advert(1, title, text), advert(9, title, text, employer="Old Mill College", location="Lakemouth", url="https://other.example/9"))
        self.assertEqual(len(self.items), 2)
        self.two(advert(1, title, text), advert(8, title, text, employer="Lakeside Institute", location="Lakemouth", url="https://other.example/8"))
        self.assertEqual(len(self.items), 3)  # also when the watch does not know the other one

    def test_the_second_language_of_an_advert_is_the_same_post(self):
        self.run_day(source("site", [advert(1)]))
        later = source("site", [advert(1), advert(2, "Doctoral candidate, bridge design (English)")])
        stubs = later.list_posts
        later.list_posts = lambda: [s if s.source_id == "1" else Stub(**{**vars(s), "extra": {"twin_id": "1"}}) for s in stubs()]
        self.assertEqual(self.run_day(later, on=day(1)), [])

    def test_posts_whose_links_differ_only_after_the_hash_are_different(self):
        self.run_day(source("app", [advert(n, title, url=f"https://jobs.example/#/job/{n}") for n, title in ((1, HUB), (2, "PhD candidate in timber structures"))]))
        self.assertEqual(len(self.items), 2)

    def test_two_ids_with_the_same_link_are_one_post_and_two_links_of_one_site_are_two(self):
        self.run_day(source("site", [advert(1), advert(2, url="https://example.org/1"), advert(3)]))
        self.assertEqual([i["source_ids"] for i in self.items], [["site:1", "site:2"], ["site:3"]])


class ProblemTests(RepositoryCase):
    def test_a_failing_site_does_not_stop_the_others(self):
        self.assertEqual(self.run_day(source("bad", fails=ValueError("not JSON")), source("good", [advert(1)])), [HUB])
        self.assertEqual(self.log["sources"]["bad"]["error"], "ValueError: not JSON")
        self.assertEqual({k: v["status"] for k, v in self.state["health"].items()}, {"bad": "failing", "good": "ok"})

    def test_an_empty_list_is_a_problem_only_where_posts_are_expected(self):
        self.run_day(source("busy", EXPECT_NONEMPTY=True), source("quiet"))
        self.assertIn("the list is empty", self.log["sources"]["busy"]["error"])
        self.assertTrue(self.log["sources"]["quiet"]["ok"])

    def test_an_advert_that_cannot_be_read_is_tried_again(self):
        self.assertEqual(self.run_day(source("site", [advert(1)], unreadable={"1"})), [])
        self.assertEqual((self.log["sources"]["site"]["unreadable"], self.state["seen"]["site"], self.state["health"]["site"]["status"]), (1, {}, "ok"))
        self.assertEqual(self.run_day(source("site", [advert(1)]), on=day(1)), [HUB])

    def test_a_site_without_any_readable_advert_is_reported(self):
        self.run_day(source("site", [advert(1), advert(2)], unreadable={"1", "2"}))
        self.assertIn("2 new adverts could not be read", self.state["health"]["site"]["last_error"])

    def test_a_site_whose_adverts_do_not_answer_is_left_after_a_few_tries(self):
        """Each advert that does not answer costs minutes. One such site must not use up the time of the whole run."""
        adverts = [advert(n) for n in range(30)]
        self.run_day(source("dead", adverts, unreadable={str(n) for n in range(30)}), source("good", [advert(99)]))
        entry = self.log["sources"]["dead"]
        self.assertEqual((entry["unreadable"], entry["notes"]), (5, ["25 new adverts are left for the next run, because 5 in a row could not be read"]))
        self.assertEqual((self.state["seen"]["dead"], [i["url"] for i in self.items]), ({}, ["https://example.org/99"]))

    def test_a_slow_site_continues_in_the_next_run(self):
        site = source("slow", [advert(1), advert(2, "PhD candidate in timber structures")])
        with mock.patch.object(engine, "MINUTES_PER_SITE", -1):
            self.assertEqual(self.run_day(site), [])
        self.assertIn("because the time was over", self.log["sources"]["slow"]["notes"][0])
        self.assertEqual(len(self.run_day(site, on=day(1))), 2)

    def test_a_reader_that_nobody_uses_any_more_is_no_problem(self):
        self.run_day(source("typo", fails=RuntimeError("there is no such reader")))
        self.run_day(source("site"), on=day(1))
        self.assertEqual(list(self.state["health"]), ["site"])

    def test_a_damaged_region_does_not_stop_the_run(self):
        self.write(f"{repo_paths.REGIONS}/zz-broken.json", '{"name": ')
        self.assertEqual(self.run_day(source("site", [advert(1)])), [HUB])
        self.assertIn("zz-broken.json", " ".join(self.log["warnings"]))

    def test_an_unknown_place_is_asked_about(self):
        self.run_day(source("site", [advert(1, location="Vieux-Moulin")]))
        self.assertIn('ca-lakemouth: is "Vieux-Moulin" within reach?', " ".join(self.log["warnings"]))

    def test_one_broken_post_does_not_stop_the_run_and_is_tried_again(self):
        site = source("site", [advert(1)])
        with mock.patch.object(engine, "find_duplicate", side_effect=TypeError("a mistake")):
            self.assertEqual(self.run_day(site), [])
        self.assertIn("1: TypeError: a mistake", self.log["sources"]["site"]["error"])
        self.assertEqual(self.run_day(site, on=day(1)), [HUB])

    def test_a_stopped_run_keeps_what_it_found(self):
        class Stop(BaseException):
            pass
        with self.assertRaises(Stop):
            self.run_day(source("first", [advert(1)]), source("second", fails=Stop()))
        self.assertEqual([i["id"] for i in self.items], ["B-001"])

    def test_a_damaged_file_of_an_agent_stops_nothing(self):
        self.write(f"{repo_paths.POSTS}/search-finds.json", "[1, 2")
        self.assertEqual(self.run_day(source("site", [advert(1)])), [HUB])
        self.assertIn("search-finds.json could not be read", self.log["warnings"][-1])


class MovedDeadlineTests(RepositoryCase):
    """The list of a site shows that an employer moved a deadline. The watch follows only a real change."""

    def list_says(self, number, listed, in_advert=None):
        site = source("site", [advert(1, deadline=listed)])
        if in_advert:
            read = site.fetch_detail

            def fetch_detail(stub):
                stub = read(stub)
                stub.deadline = in_advert
                return stub
            site.fetch_detail = fetch_detail
        self.run_day(site, on=day(number))
        return self.items[0]["deadline"]

    def test_a_moved_deadline_is_followed_in_both_directions(self):
        self.assertEqual([self.list_says(n, d) for n, d in enumerate(["2027-02-01", "2027-02-01", "2027-03-01", "2027-02-20"])],
                         ["2027-02-01", "2027-02-01", "2027-03-01", "2027-02-20"])
        self.assertEqual(self.items[0]["deadline_moved_on"], "2027-01-15")

    def test_a_list_that_always_shows_another_date_than_the_advert_changes_nothing(self):
        self.assertEqual({self.list_says(n, "2027-03-31", in_advert="2027-02-10") for n in range(3)}, {"2027-02-10"})

    def test_a_list_without_a_date_changes_nothing(self):
        self.list_says(0, "2027-02-01")
        self.assertEqual(self.list_says(1, None), "2027-02-01")

    def test_a_post_of_a_deep_search_is_followed_by_its_link(self):
        site = lambda deadline: source("site", [advert(1, "A title that fits nobody", "Nothing.", deadline=deadline)])
        self.finds(find("S-2027-01-11-001", url="http://www.example.org/1/", deadline="2027-02-01"))
        self.run_day(site("2027-02-01"))
        self.run_day(site("2027-03-01"), on=day(1))
        self.assertEqual([i["deadline"] for i in self.items], ["2027-03-01"])


class ChangedWatchListTests(RepositoryCase):
    def test_open_adverts_are_read_again_when_a_keyword_or_a_region_changes(self):
        site = source("site", [advert(1, "PhD candidate in glass towers", "Glass and wind."), advert(2)])
        self.assertEqual(self.run_day(site), [HUB])
        settings = self.read(repo_paths.SETTINGS)
        settings["people"]["bo"]["keywords"]["core"].append("glass towers")
        self.write(repo_paths.SETTINGS, settings)
        self.assertEqual(self.run_day(site, on=day(1)), ["PhD candidate in glass towers"])  # and the known post is not added again
        self.assertEqual(self.run_day(site, on=day(2)), [])

    def older_reader(self):
        """The register and the state as a start reader of before left them, with a wrong start."""
        register, state = self.read(repo_paths.WATCH + "/register.json"), self.read(repo_paths.WATCH + "/state.json")
        for item in register["items"]:
            item.update(start={"parts": [{"kind": "asap"}], "quote": "The evaluation will begin immediately."}, start_reader=START_READER - 1)
        self.write(repo_paths.WATCH + "/register.json", register)
        self.write(repo_paths.WATCH + "/state.json", {**state, "start_reader": START_READER - 1})

    def test_a_better_start_reader_reads_the_starts_again(self):
        site = source("site", [advert(1, HUB, "Sensors and steel. Start date: 1 March 2027."), advert(2, "PhD candidate in bridge design for railways", "Sensors and steel.")])
        self.run_day(site)
        self.finds(find("S-2027-01-11-001"))
        self.write(repo_paths.POSTS + "/adverts/S-2027-01-11-001.txt", "Start date: 1 May 2027.")
        self.run_day(site, on=day(1))
        self.older_reader()
        self.assertEqual(self.run_day(site, on=day(2)), [])  # no post is added a second time
        starts = lambda: {i["title"]: i["start"] and i["start"]["parts"][0]["date"] for i in self.items}
        want = {HUB: "2027-03-01", "PhD candidate in bridge design for railways": None, "PhD position on membrane proteins": "2027-05-01"}
        self.assertEqual(starts(), want)
        self.assertEqual({i["start_reader"] for i in self.items}, {START_READER})

    def test_a_start_is_kept_when_the_saved_advert_does_not_name_it(self):
        self.run_day(source("site", [advert(1, HUB, "Sensors and steel. Start date: 1 March 2027.")]))
        self.write(repo_paths.POSTS + f"/adverts/{self.items[0]['id']}.txt", "A summary by an agent.")
        register = self.read(repo_paths.WATCH + "/register.json")
        register["items"][0].pop("start_reader")  # as before readers had a version
        self.write(repo_paths.WATCH + "/register.json", register)
        self.run_day(source("site", []), on=day(1))
        self.assertEqual(self.items[0]["start"]["parts"][0]["date"], "2027-03-01")

    def test_a_post_that_one_person_has_is_offered_to_a_person_who_joins_later(self):
        settings = self.read(repo_paths.SETTINGS)
        ada = settings["people"].pop("ada")
        self.write(repo_paths.SETTINGS, settings)
        site = source("site", [advert(1, "PhD in single-molecule sensors for fatigue", "With fluorescence, microscopy, steel and vibration.")])
        self.run_day(site)
        self.write(repo_paths.SETTINGS, {**settings, "people": {**settings["people"], "ada": ada}})
        self.run_day(site, on=day(1))
        self.assertEqual(sorted(i["id"] for i in self.items), ["A-001", "B-001"])

    def test_a_region_that_is_no_longer_watched_adds_nothing_new_and_loses_nothing(self):
        self.run_day(source("site", [advert(1)]))
        self.write(REGION, {**self.read(REGION), "status": "dropped"})
        self.assertEqual(self.run_day(source("site", [advert(1), advert(2)]), on=day(1)), [])
        self.assertEqual(len(self.items), 1)


class SearchFindTests(RepositoryCase):
    KEY = "S-2027-01-11-001"

    def add(self):
        return engine.add_finds(self.root, today=DAY)

    def test_a_find_gets_the_next_id_and_is_added_once(self):
        self.write(f"{repo_paths.POSTS}/adverts/{self.KEY}.txt", "The start date is 1 September 2027.")
        self.finds(find(self.KEY, advert_text=f"{repo_paths.POSTS}/adverts/{self.KEY}.txt"))
        self.assertEqual([i["id"] for i in self.add()["added"]], ["A-001"])
        self.assertEqual(self.add()["added"], [])
        self.assertEqual((self.items[0]["search_key"], self.items[0]["start"]["parts"][0]["date"]), (self.KEY, "2027-09-01"))
        self.assertFalse((self.root / WATCH / "state.json").exists())  # it reads no site

    def test_a_find_that_the_table_has_under_the_same_link_is_linked(self):
        self.run_day(source("site", [advert(1)]))
        self.finds(find(self.KEY, "bo", url="http://www.example.org/1/#apply"), find("S-2027-01-11-002", "bo", url="https://example.org/1"))
        self.assertEqual(self.add()["linked"], ["B-001", "B-001"])
        self.assertEqual((self.items[0]["search_key"], self.items[0]["other_search_keys"], len(self.items)), (self.KEY, ["S-2027-01-11-002"], 1))

    def test_a_find_for_an_unknown_person_or_without_a_title_is_reported(self):
        self.finds(find("S-1", person="carl"), find("S-2", title=" "), {"title": "no key"})
        result = self.add()
        self.assertEqual((result["added"], len(result["warnings"])), ([], 3))

    def test_the_daily_run_adds_finds_too(self):
        self.finds(find(self.KEY))
        self.assertEqual(self.run_day(source("site")), ["PhD position on membrane proteins"])


if __name__ == "__main__":
    unittest.main()
