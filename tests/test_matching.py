"""Which advert goes to whom, on a small invented watch list. No network."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import repo_paths
from watch.matching import Region, University, WatchList, has_alias, keyword_score, load_watchlist, match_post, name_variants, prefilter, single_names

UNI = University("Testburg University", ["Testburg University", "TBU"], ["Testburg", "Harbour Campus"],
                 {"ada": ["Department of Physics & Biology"], "bo": ["Department of Structures"]}, ["fake"])
REGION = Region("xx-testburg", "Testburg", ["Testburg", "Harbour Campus"], [UNI], {"ada": ["Anna B. de Vries"], "bo": ["Boris Çınar"]})
WATCH = WatchList([REGION], {"ada": {"core": ["cryo-EM", "proteins"], "support": ["lasers", "optics"]},
                             "bo": {"core": ["timber structures"], "support": ["steel"]}}, 4, [])


def post(title="PhD position", text="", employer="Testburg University", location="Testburg"):
    return {"title": title, "text": text, "employer": employer, "location": location}


def levels(advert, person="ada"):
    return [m["level"] for m in match_post(advert, WATCH).get(person, [])]


class NameTests(unittest.TestCase):
    def test_a_professor_is_found_everywhere_by_the_full_name(self):
        for text in ("Supervisor: Anna de Vries", "Prof. Anna B. de Vries", "ANNA DE VRIES", "Anna de\n Vries"):
            self.assertEqual(levels(post(text=text, employer="Elsewhere", location="Oslo")), [1], text)
        self.assertEqual(levels(post(text="Contact Boris Cinar.", employer="Elsewhere", location="Oslo"), "bo"), [1])  # Ç as C

    def test_the_short_name_counts_only_at_the_own_university(self):
        self.assertEqual(levels(post(text="Contact A. de Vries.")), [1])
        self.assertEqual(levels(post(text="Contact A. de Vries.", employer="Elsewhere", location="Oslo")), [])

    def test_a_longer_name_or_the_surname_alone_does_not_count(self):
        for text in ("Anna de Vriesman", "Prof. de Vries", "Hanna de Vries"):
            self.assertEqual(levels(post(text=text)), [], text)

    def test_a_record_with_two_professors_watches_both(self):
        self.assertEqual(single_names("Ada Lovelace and Mary Somerville"), ["Ada Lovelace", "Mary Somerville"])
        self.assertEqual(single_names("Ada Lovelace & Mary Somerville"), ["Ada Lovelace", "Mary Somerville"])
        for name in ("Alexandra Sand", "Ada Lovelace, PhD", "Plato", "Nat Ingman", "Emma Drost"):
            self.assertEqual(single_names(name), [name.split(",")[0]])

    def test_titles_and_the_order_of_a_name_do_not_matter(self):
        for name in ("Prof. Dr. Ada Lovelace", "Lovelace, Ada", "Univ.-Prof. Dr.-Ing. Ada Lovelace", "Dr. rer. nat. habil. Ada Lovelace", "Associate Professor Ada Lovelace", "Ada Lovelace, M.Sc.", "Prof. dr. ir. Ada Lovelace", "PD Dr. Ada Lovelace",
                     "Priv.-Doz. Dr. Ada Lovelace"):
            self.assertEqual(single_names(name), ["Ada Lovelace"], name)
        self.assertEqual(single_names("Lovelace, Ada B."), ["Ada B. Lovelace"])
        self.assertEqual(single_names("Lovelace, Ada; Somerville, Mary"), ["Ada Lovelace", "Mary Somerville"])

    def test_forms_of_a_name(self):
        self.assertEqual(name_variants("Anna B. de Vries", short=False), ["anna b. de vries", "anna de vries"])
        self.assertEqual(name_variants("Plato"), ["plato"])


class PlaceTests(unittest.TestCase):
    def test_the_department_counts_at_the_own_university_in_the_city(self):
        text = "You join the Department of Physics and Biology."  # the list writes it with "&"
        self.assertEqual(levels(post(text=text)), [2])
        self.assertEqual(levels(post(text=text, employer="Elsewhere")), [])
        self.assertEqual(levels(post(text=text, employer="Elsewhere", location="Oslo")), [])
        self.assertEqual(levels(post(text=text, location="Harbour Campus, building 3")), [2])

    def test_without_a_place_the_employer_and_the_text_decide(self):
        text = "Department of Structures. The post is in Testburg."
        self.assertEqual(levels(post(text=text, location=""), "bo"), [2])
        self.assertEqual(levels(post(text="Department of Structures.", location="", employer="TBU"), "bo"), [2])

    def test_a_place_that_the_region_does_not_name_counts_and_is_reported(self):
        """Real adverts of the University of Copenhagen say "København". A strict check lost all of them in silence."""
        advert = post(text="Department of Physics and Biology", location="Prøveborg K")
        [match] = match_post(advert, WATCH)["ada"]
        self.assertEqual((match["level"], match["unknown_place"]), (2, "Prøveborg K"))
        far = WatchList([replace(REGION, out_of_reach=["Prøveborg"])], WATCH.keywords, 4, [])
        self.assertEqual(match_post(advert, far), {})
        self.assertNotIn("unknown_place", match_post(post(text="Department of Physics and Biology"), WATCH)["ada"][0])

    def test_only_the_strongest_reason_is_kept(self):
        everything = post("PhD in proteins", "Anna de Vries, Department of Physics & Biology, cryo-EM, lasers")
        self.assertEqual(levels(everything), [1])

    def test_the_first_check_lets_every_possible_post_through(self):
        self.assertTrue(prefilter(post(location="Testburg", employer="Company"), WATCH))
        self.assertTrue(prefilter(post(location="Oslo", employer="TBU"), WATCH))
        self.assertTrue(prefilter(post(location="", employer=""), WATCH))  # nothing known, so the advert must be read
        self.assertTrue(prefilter(post(location=" ", employer="Company"), WATCH))  # its page may name the place
        self.assertFalse(prefilter(post(location="Oslo", employer="Company"), WATCH))

    def test_short_names_are_compared_with_their_capitals(self):
        self.assertTrue(has_alias("TBU", "PhD at TBU, Testburg", "phd at tbu, testburg"))
        self.assertFalse(has_alias("TBU", "the word tbu", "the word tbu"))
        self.assertFalse(has_alias("TBU", "TBU/XY and TBUX", "tbu/xy and tbux"))


class TopicTests(unittest.TestCase):
    def test_words_in_the_title_count_twice_and_one_main_word_is_needed(self):
        words = WATCH.keywords["ada"]
        self.assertEqual(keyword_score("PhD in proteins", "with lasers", words), (5, ["proteins", "lasers"]))
        self.assertEqual(keyword_score("PhD in optics", "lasers and optics", words), (0, ["lasers", "optics"]))
        self.assertEqual(keyword_score("PhD in lipoproteins", "", words)[0], 0)

    def test_singular_and_plural_are_the_same_word(self):
        """Real keywords once missed the best post of the day, because the advert said "mobile robot"."""
        for word, text in (("mobile robots", "a mobile robot"), ("mobile robot", "two mobile robots"), ("battery", "old batteries"), ("batteries", "a battery"),
                           ("cryo-EM", "cryo EM"), ("self driving labs", "a self-driving lab"), ("data-driven", "datadriven"), ("physics", "physics"), ("process", "processes"), ("survey", "surveys")):
            self.assertEqual(keyword_score("", text, {"core": [word]})[0], 2, word)
        for word, text in (("robot", "robotic"), ("gas", "gate"), ("DNA", "dnas")):
            self.assertEqual(keyword_score("", text, {"core": [word]})[0], 0, word)

    def test_a_short_keyword_in_capitals_does_not_match_an_ordinary_word(self):
        words = {"core": ["OR"], "support": []}
        self.assertEqual(keyword_score("Physics or biology", "one or two", words)[0], 0)
        self.assertEqual(keyword_score("PhD in OR", "", words)[0], 4)

    def test_a_topic_counts_only_in_the_city_and_above_the_threshold(self):
        self.assertEqual(levels(post("PhD in proteins", employer="Company")), [3])
        self.assertEqual(levels(post("PhD in proteins", employer="Company", location="Oslo")), [])
        self.assertEqual(levels(post("PhD", "proteins", employer="Company")), [])


class WatchListTests(unittest.TestCase):
    """load_watchlist on invented files."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ("people", repo_paths.REGIONS, repo_paths.PROFESSORS):
            (self.root / folder).mkdir(parents=True)
        self.write(repo_paths.SETTINGS, {"people": {"ada": {"name": "Ada", "id_prefix": "A", "keywords": {"core": ["proteins"]}}}, "keyword_threshold": 3})
        self.region("aa-one", "watched")

    def write(self, path, data):
        (self.root / path).write_text(json.dumps(data), encoding="utf-8")

    def region(self, name, status, **changes):
        uni = {"name": "One University", "aliases": ["OU"], "cities": ["Two"], "readers": ["x", "y"], "departments": {"ada": ["AI"]}}
        self.write(f"{repo_paths.REGIONS}/{name}.json", {"name": name, "status": status, "cities": ["One"], "universities": [uni], **changes})

    def test_only_watched_regions_are_watched(self):
        for status in ("found", "chosen", "not chosen", "dropped"):
            self.region("bb-two", status)
            self.assertEqual([r.id for r in load_watchlist(self.root).regions], ["aa-one"], status)
        watch = load_watchlist(self.root)
        self.assertEqual((watch.regions[0].cities, watch.readers, watch.threshold, watch.warnings), (["One", "Two"], ["x", "y"], 3, []))

    def test_the_names_of_professors_who_fit_are_watched(self):
        for name, grade, region, person in (("Fits Well", 3, "aa-one", "ada"), ("Fits Little", 2, "aa-one", "ada"), ("Far Away", 5, "zz-else", "ada"), ("For Nobody", 5, "aa-one", "carl")):
            self.write(f"{repo_paths.PROFESSORS}/{name[:6].strip().lower().replace(' ', '')}.json", {"name": name, "region": region, "fit": {person: {"grade": grade}}})
        self.assertEqual(load_watchlist(self.root).regions[0].professors, {"ada": ["Fits Well"]})

    def test_a_narrow_list_replaces_a_broad_department(self):
        uni = lambda **more: [{"name": "One University", "readers": ["x"], "departments": {"ada": ["Faculty of Science"], "bo": ["Law"]}, **more}]
        for more, wanted in (({}, ["Faculty of Science"]), ({"every_post_from": {"ada": ["Protein Lab"]}}, ["Protein Lab"]), ({"every_post_from": {"ada": []}}, [])):
            self.region("aa-one", "watched", universities=uni(**more))
            found = load_watchlist(self.root).regions[0].universities[0].departments
            self.assertEqual((found["ada"], found["bo"]), (wanted, ["Law"]))

    def test_a_university_without_a_reader_gives_a_warning(self):
        self.region("aa-one", "watched", universities=[{"name": "New University"}])
        watch = load_watchlist(self.root)
        self.assertIn("no reader for New University", watch.warnings[0])
        self.assertEqual(watch.regions[0].universities[0].aliases, ["New University"])

    def test_the_fingerprint_follows_regions_and_professors(self):
        """A professor who is saved later is also looked for in the adverts that were read before."""
        first = load_watchlist(self.root).fingerprint
        self.write(f"{repo_paths.PROFESSORS}/a.json", {"name": "A B", "region": "aa-one", "fit": {"ada": {"grade": 2}}})
        self.assertEqual(load_watchlist(self.root).fingerprint, first)  # no fit, so nothing changes
        self.write(f"{repo_paths.PROFESSORS}/a.json", {"name": "A B", "region": "aa-one", "fit": {"ada": {"grade": 4}}})
        second = load_watchlist(self.root).fingerprint
        self.region("bb-two", "watched")
        third = load_watchlist(self.root).fingerprint
        self.region("bb-two", "watched", out_of_reach=["Farport"])
        self.assertEqual(len({first, second, third, load_watchlist(self.root).fingerprint}), 4)

    def test_a_place_out_of_reach_wins_over_the_list_of_campuses(self):
        self.region("aa-one", "watched", out_of_reach=["TWO"])
        self.assertEqual(load_watchlist(self.root).regions[0].cities, ["One"])

    def test_the_own_name_of_a_university_always_counts(self):
        self.region("aa-one", "watched", universities=[{"name": "One University", "aliases": ["OU", "Uni One"], "readers": ["x"]}])
        self.assertEqual(load_watchlist(self.root).regions[0].universities[0].aliases, ["One University", "OU", "Uni One"])

    def test_a_damaged_file_is_left_out_with_a_warning(self):
        (self.root / repo_paths.REGIONS / "bb-two.json").write_text('{"name": "Two",', encoding="utf-8")
        self.write(f"{repo_paths.REGIONS}/cc-three.json", {"status": "watched"})
        self.write(f"{repo_paths.REGIONS}/dd-four.json", {"name": "Four", "status": "watched"})  # no universities yet
        self.write(f"{repo_paths.PROFESSORS}/x.json", ["no", "record"])
        (self.root / repo_paths.SETTINGS).write_bytes(b"\xef\xbb\xbf" + (self.root / repo_paths.SETTINGS).read_bytes())  # written by a Windows program
        watch = load_watchlist(self.root)
        self.assertEqual([r.id for r in watch.regions], ["aa-one", "dd-four"])
        self.assertEqual([any(name in w for w in watch.warnings) for name in ("bb-two.json", "cc-three.json", "x.json")], [True] * 3)

    def test_an_empty_repository_watches_nothing(self):
        self.write(repo_paths.SETTINGS, {"people": {}})
        (self.root / repo_paths.REGIONS / "aa-one.json").unlink()
        watch = load_watchlist(self.root)
        self.assertEqual((watch.regions, watch.people, match_post(post(), watch), prefilter(post(), watch)), ([], [], {}, False))


if __name__ == "__main__":
    unittest.main()
