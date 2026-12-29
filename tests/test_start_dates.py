"""The reader of the expected start (extract_start), on wordings of real adverts. No network."""
import unittest

from watch.common import extract_start, show_date, show_start


class StartDateTests(unittest.TestCase):
    """Wordings of real adverts (December 2026)."""

    def start(self, text, **kw):
        return show_start(extract_start(text, **kw))

    def test_stated_starts(self):
        cases = {
            "Preferred starting date: 1 April 2027.": "1 April 2027",
            "The expected starting date is March 2027, or as soon as possible thereafter": "March 2027 or as soon as possible",
            "The preferred starting date is 01/03/2027.": "1 March 2027",
            "The start date is flexible (but no later than Fall 2027) and there are multiple positions available.": "flexible, no later than autumn 2027",
            "The starting date is 1 May 2027 (or as mutually agreed).": "1 May 2027 or by agreement",
            "Starting January 01, 2027, and ending after 6 years": "1 January 2027",
            "Expected start date: September 1st, 2027.": "1 September 2027",
            "Starting date by agreement, preferably during early 2027.": "by agreement, preferably early 2027",
            "The starting date is by agreement, preferably, before March 1, 2027.": "by agreement, preferably before 1 March 2027",
            "Start date: as soon as possible, by mutual agreement.": "as soon as possible, by agreement",
            "One NWO funded PhD position (4 years) to start as soon as possible in the field of biophysics.": "as soon as possible",
            "Tiltredelse: etter avtale.": "by agreement",
            "Beginn: 01.03.2027": "1 March 2027",
        }
        for text, want in cases.items():
            self.assertEqual(self.start(text), want, text)

    def test_traps_are_not_start_dates(self):
        for text in [
            "Profile: Your master's degree, thesis title, and earliest possible starting date.",
            "Applications will be reviewed starting January 8, 2027.",
            "The gross monthly salary for a full-time PhD position starts at €3,204 in the first year.",
            "You gain admission within three months of your employment contract start date of 1 March 2027.",
            "The master's degree must be obtained before starting the position and no later than 31 July 2027.",
            "Starting salary for our PhD students is SEK 36 500.",
            "The employment period is 3 years.",
        ]:
            self.assertIsNone(extract_start(text), text)

    def test_apply_earlier_in_the_sentence_does_not_block(self):
        itu = "The IT University of Copenhagen invites highly motivated individuals to apply for a PhD position starting on 1 April 2027 or soon thereafter."
        self.assertEqual(self.start(itu), "1 April 2027")
        ucph = ("The Department of Computer Science at the University of Copenhagen (DIKU) invites applications for PhD positions in "
                "theoretical computer science and/or combinatorial optimization, tentatively commencing 1 July 2027 (but the starting date is negotiable).")
        self.assertEqual(self.start(ucph), "1 July 2027, by agreement")

    def test_more_start_wordings(self):
        cases = {
            "The starting date will be agreed with the selected candidate.": "by agreement",  # KU Leuven 60789281
            "This full-time position at DTU Lyngby Campus is expected to start on 1 June 2027 or according to mutual agreement.":
                "1 June 2027 or by agreement",  # DTU 8827
            " Ab 01.01.2027 befristet für die Dauer von 6 Jahren ": "1 January 2027",  # WU 2980
        }
        for text, want in cases.items():
            self.assertEqual(self.start(text), want, text)

    def test_value_on_the_next_line(self):
        from watch.sources import jku_at
        self.assertTrue(jku_at.MONTH_FIRST_DATES)
        jku = "Entry date: : \n 02/01/2027\n Term from : \n 02/01/2027\n Temporary until: : \n 01/31/2030"
        self.assertEqual(self.start(jku, month_first=jku_at.MONTH_FIRST_DATES), "1 February 2027")
        self.assertEqual(self.start("Entry date: : \n as soon as possible\n Job Reference Number: : \n 38200-2026-002208"), "as soon as possible")
        euraxess = " Hours Per Week: \n38\n Offer Starting Date: \n 1 Jan 2027 \n Is the job funded through the EU Research Framework Programme?: \nNot funded"
        self.assertEqual(self.start(euraxess), "1 January 2027")
        self.assertIsNone(extract_start("Entry date: : \n Job Reference Number: : \n 38200-2026-002208"))

    def test_starts_in_other_words(self):
        cases = {
            "The start date of this position is 01-MAR-2027 and you will be based in The Hague.": "1 March 2027",
            "Start: September 2027. Earlier or later start dates may be possible.": "September 2027",
            "The position is limited to 4 years for 40 hours/week. Expected start: January 2027.": "January 2027",
            "A graduate student will carry out doctoral studies in management, starting preferably in January or February 2027 (or later).":
                "preferably January or February 2027",
            "Eine Stelle als Universitätsassistent_in (Prae-Doc), voraussichtlich ab Januar 2027 (30 Wochenstunden)": "January 2027",
            "All three positions are full-time, start on 1 September 2027 and run for 36 months.": "1 September 2027",
            "All positions must start no later than August 16th, 2027.": "no later than 16 August 2027",
            "The anticipated start is around August 2027, with the exact date to be agreed.": "August 2027, by agreement",
            "The position is located in Espoo, Finland, and starts on 28 January 2027or as agreed.": "28 January 2027 or by agreement",
            "Preferred starting date: February – March 2027.": "February – March 2027",
            "The position is available from January 2027.": "January 2027",
            "The anticipated start date is between 1 April 2027 and 1 May 2027.": "1 April – 1 May 2027",
            "The start date is between 1 December and 1 February 2027.": "1 December 2026 – 1 February 2027",
            "Start date: December or January 2027.": "December 2026 or January 2027",
            "Starting date by agreement, but latest May 1, 2027.": "by agreement, no later than 1 May 2027",
        }
        for text, want in cases.items():
            self.assertEqual(self.start(text), want, text)

    def test_other_things_that_begin_are_not_the_start_of_the_post(self):
        for text in [
            "The evaluation of candidates will begin immediately and continue until the position is filled.",
            "We review applications every week, starting 8 January 2027.",
            "Interviews are held online, starting on 15 January 2027.",
            "The project is funded by the Research Council and starts in March 2027.",
            "Start of the semester: March 2027",
            "Bewerbungen sind voraussichtlich ab Januar 2027 möglich.",
            "The position is available for candidates with a degree from 2027.",
        ]:
            self.assertIsNone(extract_start(text), text)

    def test_the_link_says_in_which_order_a_site_writes_dates(self):
        from watch.registry import month_first
        for url, want in {"https://karriere.jku.at/hcm/jobexchange/showJobOfferDetail.do?jobOfferId=1": True, "https://jobs.univie.ac.at/job/x/1/": True,
                          "https://www.uni-goettingen.de/en/644546.html?details=1": True, "https://liu.se/en/work-at-liu/vacancies/1": False, "": False}.items():
            self.assertIs(month_first(url), want, url)

    def test_start_reviewing_is_not_a_start(self):
        # Aalto: the post itself states no start.
        self.assertIsNone(extract_start("We encourage you to apply early, as we will start reviewing candidates immediately. "
                                        "Applications will be considered until the position is filled."))

    def test_month_first_slash_dates(self):
        self.assertEqual(self.start("Job vacancy starting: 02/01/2027 | Working hours: 30.00", month_first=True), "1 February 2027")
        self.assertEqual(self.start("Job vacancy starting: 02/01/2027"), "2 January 2027")
        self.assertEqual(self.start("Start date: 01/15/2027."), "15 January 2027")  # a number above 12 must be the day

    def test_dates_are_shown_in_english(self):
        self.assertEqual(show_date("2027-01-15"), "15 January 2027")
        self.assertEqual(show_date("2026-12-01"), "1 December 2026")


if __name__ == "__main__":
    unittest.main()
