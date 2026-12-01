"""Who was elected governor, as the reader reads it (kyc/governor_results.py,
rule 107).

Each test makes the state it tests. The pages are saved revisions of real
races (tests/fixtures/governors/, each naming its revision), trimmed to what
the reader reads; a test that needs a page in another state - a vandal's
name, a renamed row, a count below half - makes it from one of them. The
lists are written here, as the election offices print them, so a change to
data/statewide_candidates.json changes no test.
"""

import datetime
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from kyc import election_law, governor_results as G, overrides, results, validate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "governors")
AFTER = datetime.date(2026, 11, 29)          # the day after Election Day and later
NIGHT = datetime.date(2026, 11, 3)           # Election Day: no count is read


def page(name, subs=()):
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as fh:
        out = json.load(fh)
    for old, new in subs:
        assert old in out["text"], (name, old)
        out["text"] = out["text"].replace(old, new)
    return out


def ticket_list(rid, rows):
    """A race's list as kyc/governor_results.list_people gives one: rows of
    ``(name, running mate or None, party)``, write-ins marked by a fourth
    True."""
    out = []
    for n, row in enumerate(rows, start=1):
        name, mate, party = row[:3]
        out.append({"id": f"{rid}:{n}", "name": name, "key": G._key(name), "mate": mate,
                    "forms": [], "party": party, "writeIn": len(row) > 3 and row[3]})
    return out


AZ = ticket_list("G-AZ-2026", [("Andy Biggs", "Sine Kerr", "Republican"),
                               ("Katie Hobbs", "John Giles", "Democratic"),
                               ("Teri Ann Hourihan", "Angela Harrolle Mohan", "Independent"),
                               ("Risa Lombardo", "Lisa Castillo", "Independent"),
                               ("Gertritrude Gonzalez", None, None, True),
                               ("Alice Novoa", None, None, True)])
FL = ticket_list("G-FL-2026", [("Byron Donalds", "Bryan Avila", "Republican"),
                               ("David Jolly", "Gwen Graham", "Democratic"),
                               ("Scott Eckhard Jewett", "Nicole Skelly", "Libertarian"),
                               ("Charles Burkett", "Ruben A. Coto", "No Party Affiliation"),
                               ("Frank J. Russo", "Rachel Rodriguez", "No Party Affiliation"),
                               ('Moliere "Moe" Dimanche', "Benjiman Rojas", "No Party Affiliation"),
                               ("Dean Ocean Abrams", "Joe Van Vactor", "No Party Affiliation"),
                               ('Jeffrey Peter "Dr. Jeff" Datto', "Juan Santana",
                                "No Party Affiliation")])
CT = ticket_list("G-CT-2026", [("Ned Lamont", "Susan Bysiewicz", "Democratic"),
                               ("Ryan Fazio", "Matt Corey", "Republican")])
GA = ticket_list("G-GA-2026", [("Rick Jackson", None, "Republican"),
                               ("Keisha Lance Bottoms", None, "Democratic"),
                               ("David C. Byrne", None, None, True)])
NH = ticket_list("G-NH-2026", [("Cinde Warmington", None, "Democratic"),
                               ("Kelly Ayotte", None, "Republican"),
                               ("Stephen Villee", None, "Libertarian")])
VI = ticket_list("G-VI-2026", [('Adlah "Foncie" Donastorg', "Positive Nelson", "Independent"),
                               ("Warren Mosler", "Colin Robertson", "Independent"),
                               ("Stacey E. Plaskett", "Milton E. Potter", "Democratic"),
                               ("Oakland Benta", "Merwin Potter", "Independent"),
                               ("Gustav James", "Randolph Bennett", "Independent")])
AK = ticket_list("G-AK-2026", [("Dave Bronson", "Josh Church", "Registered Republican"),
                               ("Jonathan S. “JKT” Kreiss-Tomkins", "Zac Johnson",
                                "Registered Democrat"),
                               ("Treg Taylor", "Candi English", "Registered Republican"),
                               ("Bernadette M. Wilson", "Michael K. Shower",
                                "Registered Republican")])
VT = ticket_list("G-VT-2026", [("June Goodband", None, "Peace and Justice"),
                               ("Amanda Janoo", None, "Democratic/Progressive"),
                               ("Brian Judd", None, "Independent"),
                               ("Dean Roy", None, "Freedom and Unity"),
                               ("Phil Scott", None, "Republican")])
# Vermont's 2014 ballot, the test's own list for its own race.
VT2014 = ticket_list("G-VT-2026", [("Peter Shumlin", None, "Democratic"),
                                   ("Scott Milne", None, "Republican"),
                                   ("Dan Feliciano", None, "Libertarian"),
                                   ("Emily Peyton", None, "Independent"),
                                   ("Peter Diamondstone", None, "Liberty Union"),
                                   ("Bernard Peters", None, "Independent"),
                                   ("Cris Ericson", None, "Independent")])
GA2022 = ticket_list("G-GA-2026", [("Raphael Warnock", None, "Democratic"),
                                   ("Herschel Walker", None, "Republican"),
                                   ("Chase Oliver", None, "Libertarian")])
MP = ticket_list("G-MP-2026", [('Blas Jonathan "BJ" Tenorio Attao',
                                "Edmund Joseph Sablan Villagomez", "Independent"),
                               ("Ralph Anthony Deleon Guerrero Torres",
                                "Benjamin Mendiola Jones Jr.", "Republican"),
                               ("Lawrence Fejeran Camacho", "Edith E. Deleon Guerrero",
                                "Independent")])
TN_NAMES = ["Marsha Blackburn", "Jerri Green", "Misam Abidi", "Dean Brewer", "Ray Brown",
            "David Hatley", "Wendell Jackson", "Charles Van Morgan", "Eddie Lee Murphy",
            "Lauren Pinkston", "Victor L. Scoggin", "Dave Seeman", "Karl Knox Smithson",
            "L. Webb Taylor", "Robert C. Vick"]
TN = ticket_list("G-TN-2026", [(n, None, None) for n in TN_NAMES])

# The Georgia 2022 Senate page as a race for governor of 2026 under
# Georgia's majority-or-runoff law: its titles, November's two marks (each
# marked to advance) taken off, as an editor who marks no one in November
# would leave it, and its infobox's declaration blanked, as it stood before
# the runoff (an infobox giving no counts of its own declares nobody the
# November table can stand on: rule 63's _call_stands).
GA2022_AS_2026 = (("2022 United States Senate runoff election in Georgia",
                   "2026 Georgia gubernatorial runoff election"),
                  ("2022 United States Senate election in Georgia",
                   "2026 Georgia gubernatorial election"),
                  ("| after_election = [[Raphael Warnock]]", "| after_election = "))


def ga2022(after_runoff=False, subs=()):
    p = page("GA_2022_senate_runoff", GA2022_AS_2026 + tuple(subs))
    box = next(m for m in results._BOX.finditer(p["text"])
               if results._stage(results._clean_title(m.group(1))) == "general")
    november = box.group(0).replace("{{Election box winning candidate", "{{Election box candidate")
    p["text"] = p["text"][:box.start()] + november + p["text"][box.end():]
    return p


def read(rid, p, people, today=AFTER):
    return G.read_page(rid, p, people, today, log=lambda *_: None)


def who(out, people):
    names = {p["id"]: p["name"] for p in people}
    return {names[cid]: st for cid, st in out["status"].items()}


# ------------------------------------------------------------------ the law

class TestTheGovernorsLaw(unittest.TestCase):

    def test_each_governors_entry_cites_its_law(self):
        for (state, office), entry in election_law.ELECTION_LAWS.items():
            if office == "G":
                self.assertIn(entry["elect"], election_law.RULES, state)
                self.assertTrue(entry.get("law"), state)

    def test_the_runoffs_are_the_voting_dates_days(self):
        # Rule 84: one day in both. Guam's and the Virgin Islands' governor
        # and Delegate share theirs; the Northern Mariana Islands' is the
        # Commission's November 20.
        from kyc import voting_dates
        with open(os.path.join(ROOT, voting_dates.CACHE_PATH), encoding="utf-8") as fh:
            data = json.load(fh)
        for state in ("GA", "GU", "VI", "MP"):
            day = election_law.general_runoff(state, "G")[0]
            self.assertEqual(day, data["states"][state]["runoff"]["date"], state)
        self.assertEqual(voting_dates.problems(data), [])

    def test_maines_governor_is_plurality_and_alaskas_ranked_choice(self):
        self.assertFalse(election_law.ranked_choice("ME", "G"))
        self.assertTrue(election_law.ranked_choice("ME", "H"))
        self.assertTrue(election_law.ranked_choice("AK", "G"))
        self.assertTrue(G.law_of("VT", AFTER).majority)
        self.assertFalse(G.law_of("TX", AFTER).majority)

    def test_congresss_views_and_runoff_days_are_unmoved(self):
        # The share pages' status table asks Congress's runoff days alone
        # (kyc/share.py): the Northern Mariana Islands' November 20 is not one.
        self.assertEqual(election_law.runoff_days(), ["2026-11-17", "2026-12-01"])
        self.assertNotIn("MP", election_law.GENERAL_RUNOFFS_BY_STATE)
        self.assertNotIn("VT", election_law.GENERAL_RUNOFFS_BY_STATE)


# ---------------------------------------------------------------- matching

class TestTickets(unittest.TestCase):

    def test_ticket_parts(self):
        self.assertEqual(G.ticket_parts("{{ubl|[[Katie Hobbs]] (incumbent)|[[John Giles "
                                        "(American politician)|John Giles]]}}"),
                         ["[[Katie Hobbs]] (incumbent)",
                          "[[John Giles (American politician)|John Giles]]"])
        self.assertEqual(G.ticket_parts("{{unbulleted list|A B|C D}}"), ["A B", "C D"])
        self.assertEqual(G.ticket_parts("{{plainlist|\n* [[A B]]\n* [[C D]]\n}}"),
                         ["[[A B]]", "[[C D]]"])
        self.assertEqual(G.ticket_parts("[[Byron Donalds]]<br />[[Bryan Avila]]"),
                         ["[[Byron Donalds]]", "[[Bryan Avila]]"])
        # A <br> inside a link or a template is not a ticket's seam.
        self.assertEqual(G.ticket_parts("{{nowrap|A<br>B}}"), ["{{nowrap|A<br>B}}"])
        self.assertEqual(G.ticket_parts("{{ubl|Michael Minogue|Shawn Oliver (withdrawn)"
                                        "{{efn|name=Oliver}}}}"),
                         ["Michael Minogue", "Shawn Oliver (withdrawn){{efn|name=Oliver}}"])

    def test_a_given_name_never_fits_a_word_of_another_surname(self):
        # The critique's H3: the Congress reader's own test ties Camacho's
        # running mate to Torres; this one never does.
        torres = "Ralph Anthony Deleon Guerrero Torres"
        self.assertTrue(results._one_person("Edith DeLeon Guerrero", torres))
        self.assertFalse(G.fits("Edith DeLeon Guerrero", torres))
        self.assertFalse(G.fits("Joaquin Deleon Guerrero Torres", torres))
        self.assertTrue(G.fits("Ralph DLG Torres", torres))
        self.assertTrue(G.fits("Ralph Torres", torres))
        self.assertTrue(G.fits("Edith DeLeon Guerrero", "Edith E. Deleon Guerrero"))
        self.assertTrue(G.fits("Mike Shower", "Michael K. Shower"))
        self.assertTrue(G.fits("Foncie Donastorg", 'Adlah "Foncie" Donastorg'))
        self.assertFalse(G.fits("Danielle Ford", "Aaron D. Ford"))

    def test_a_running_mate_alone_names_nobody(self):
        # Camacho's running mate written where a nominee goes: the race holds.
        p = page("MP_election_table")
        p["text"] += ("\n{{Election box begin|title=2026 Northern Mariana Islands gubernatorial "
                      "election}}\n{{Election box winning candidate|candidate=[[Edith DeLeon "
                      "Guerrero]]|party=Independent|votes=6,437|percentage=49.45}}\n"
                      "{{Election box candidate|candidate=[[Blas T. Attao]]<br>[[Edmund "
                      "Villagomez]]|party=Independent|votes=5,043|percentage=38.74}}\n"
                      "{{Election box total|votes=13,017}}\n{{Election box end}}")
        out = read("G-MP-2026", p, MP)
        self.assertIsNone(out["call"])
        self.assertIn("running mate names nobody", out["held"])

    def test_the_other_tickets_running_mate_is_not_this_tickets(self):
        p = page("FL_br_ticket", [("[[Byron Donalds]]<br />[[Bryan Avila]]",
                                   "[[Byron Donalds]]<br />[[Gwen Graham]]")])
        out = read("G-FL-2026", p, FL)
        self.assertIsNone(out["call"])
        self.assertIn("'Gwen Graham' is not Byron Donalds's on the list", out["held"])

    def test_an_infobox_pairing_a_nominee_with_another_tickets_running_mate(self):
        # The infobox's running mate is a field of its own, whose spelling
        # decides nothing ("Mathew Corey" for the list's "Matt Corey"); but
        # another ticket's running mate there is a crossed pair.
        p = page("AZ_ubl_ticket", [("| running_mate1 = '''[[John Giles (American politician)|"
                                    "John Giles]]'''", "| running_mate1 = [[Sine Kerr]]")])
        out = read("G-AZ-2026", p, AZ)
        self.assertIsNone(out["call"])
        self.assertIn("is Andy Biggs's on the list", out["held"])
        p = page("AZ_ubl_ticket", [("| running_mate1 = '''[[John Giles (American politician)|"
                                    "John Giles]]'''", "| running_mate1 = [[Jon Gyles]]")])
        self.assertEqual(read("G-AZ-2026", p, AZ)["call"]["name"], "Katie Hobbs")

    def test_a_loose_fit_stands_only_beside_its_own_running_mate_and_leading_nothing(self):
        out = read("G-VI-2026", page("VI_table"), VI)
        self.assertEqual(out["call"]["name"], "Stacey E. Plaskett")
        self.assertEqual(who(out, VI)["Gustav James"], results.DEFEATED)
        # Without its running mate the same misspelling holds the race.
        p = page("VI_table", [("Gustav Jame<br>Randolph Bennett", "Gustav Jame")])
        self.assertIn("only loosely", read("G-VI-2026", p, VI)["held"])
        # A misspelt winner holds it, whatever the running mate.
        p = page("VI_table", [("[[Stacey Plaskett]]<br>", "[[Stacey Plaskettt]]<br>")])
        self.assertIn("only loosely, and the row leads", read("G-VI-2026", p, VI)["held"])

    def test_a_lists_own_look_alikes_hold_its_race(self):
        twins = ticket_list("G-NH-2026", [("Kelly Ayotte", None, "Republican"),
                                          ("Kelly A. Ayotte", None, "Independent"),
                                          ("Cinde Warmington", None, "Democratic"),
                                          ("Stephen Villee", None, "Libertarian")])
        out = read("G-NH-2026", page("NH_inconsistent", [("632,398", "745")]), twins)
        self.assertIsNone(out["call"])
        self.assertIn("fit each other", out["held"])


# ------------------------------------------------------------------ calls

class TestCalls(unittest.TestCase):

    def test_a_ubl_ticket_table_is_read(self):
        out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
        self.assertEqual((out["call"]["name"], out["call"]["route"]), ("Katie Hobbs", "table"))
        self.assertIsNone(out["held"])
        self.assertEqual(who(out, AZ)["Andy Biggs"], results.DEFEATED)
        tied = {r["name"]: r.get("id") for r in out["rows"]}
        self.assertEqual(tied["Katie Hobbs"], "G-AZ-2026:2")

    def test_a_br_ticket_table_is_read(self):
        out = read("G-FL-2026", page("FL_br_ticket"), FL)
        self.assertEqual(out["call"]["name"], "Byron Donalds")
        self.assertEqual(out["call"]["votes"], 4135955)
        self.assertEqual(who(out, FL)["David Jolly"], results.DEFEATED)

    def test_a_fusion_tickets_total_row_is_its_count(self):
        out = read("G-CT-2026", page("CT_fusion_ticket"), CT)
        self.assertEqual(out["call"]["name"], "Ned Lamont")
        self.assertEqual(out["call"]["votes"], 772249)

    def test_nothing_is_read_before_the_day_after_election_day(self):
        out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ, today=NIGHT)
        self.assertIsNone(out["call"])
        self.assertNotIn(results.ELECTED, out["status"].values())

    def test_the_infobox_calls_where_no_table_marks_and_the_table_counts(self):
        # This revision's table prints a Total that is its two rows' sum. With
        # no write-in declared that is every vote; with the list's declared
        # write-in (David C. Byrne) it leaves his votes out, and Georgia's
        # majority is of every vote: held, said why.
        printed_only = [p for p in GA if not p["writeIn"]]
        out = read("G-GA-2026", page("GA_infobox_call"), printed_only)
        self.assertEqual((out["call"]["name"], out["call"]["route"]),
                         ("Keisha Lance Bottoms", "infobox"))
        self.assertAlmostEqual(out["call"]["share"], 2273861 / 4184771, places=5)
        held = read("G-GA-2026", page("GA_infobox_call"), GA)
        self.assertIsNone(held["call"])
        self.assertIn("Total is its named rows' sum, and the list declares write-in candidates "
                      "(David C. Byrne) whose votes no line counts", held["held"])

    def test_a_plurality_under_half_elects_where_no_entry_says_otherwise(self):
        out = read("G-TN-2026", page("TN_plurality"), TN)
        self.assertEqual(out["call"]["name"], "Marsha Blackburn")
        self.assertLess(out["call"]["share"], 0.5)


class TestMajorityLaws(unittest.TestCase):

    def test_georgias_majority(self):
        out = read("G-GA-2026", page("GA_majority_marked"), GA)
        self.assertEqual(out["call"]["name"], "Keisha Lance Bottoms")
        self.assertGreater(out["call"]["share"], 0.5 + results.CLOSE_MARGIN)

    def test_a_majority_within_the_close_margin_of_half_concludes_nothing(self):
        # The critique's M6: 2,101,000 of 4,185,654 is 50.20%, a majority by
        # less than half a point of every vote.
        p = page("GA_majority_marked", [("2,273,918", "2,101,000"), ("54.33", "50.20"),
                                        ("1,910,926", "2,083,844"), ("45.65", "49.79")])
        out = read("G-GA-2026", p, GA)
        self.assertIsNone(out["call"])
        self.assertIn("not a majority by 0.5 points", out["held"])

    def test_a_mark_short_of_a_majority_elects_nobody(self):
        p = page("GA_majority_marked", [("2,273,918", "2,080,000"), ("54.33", "49.69"),
                                        ("1,910,926", "2,104,844"), ("45.65", "50.29")])
        # The mark stays on Bottoms, now behind: refused by rule 63's gates.
        out = read("G-GA-2026", p, GA)
        self.assertIsNone(out["call"])
        self.assertTrue(out["held"])

    def test_an_infobox_alone_never_meets_a_majority_law(self):
        # The critique's H1: the Virgin Islands' article of 2026-11-06 had an
        # infobox declaring Plaskett at 100% reporting and no table.
        out = read("G-VI-2026", page("VI_infobox_only"), VI)
        self.assertIsNone(out["call"])
        self.assertIn("an infobox alone never meets it", out["held"])
        self.assertNotIn(results.ELECTED, out["status"].values())

    def test_the_adapter_asks_for_a_table_whatever_the_reader_upstream_says(self):
        # Defence in depth (H1): were the Congress reader to read someone
        # elected under a majority law with no November table behind it,
        # this module still calls nobody.
        elected = {"race": {"status": {"G-VI-2026:3": results.ELECTED}}, "call": "infobox"}
        with mock.patch.object(results, "read_race", return_value=elected):
            out = read("G-VI-2026", page("VI_infobox_only"), VI)
        self.assertIsNone(out["call"])
        self.assertIn("an infobox alone never meets it", out["held"])

    def test_a_runoff_comes_from_a_runoff_table_the_counts_send_them_to(self):
        before = read("G-GA-2026", ga2022(), GA2022, today=datetime.date(2026, 11, 29))
        self.assertIsNone(before["held"])
        names = {p["id"]: p["name"] for p in GA2022}
        self.assertEqual({names[i] for i in before["runoff"]["ids"]},
                         {"Raphael Warnock", "Herschel Walker"})
        self.assertEqual(before["runoff"]["date"], "2026-12-01")
        self.assertEqual(who(before, GA2022)["Chase Oliver"], results.DEFEATED)
        after = read("G-GA-2026", ga2022(), GA2022, today=datetime.date(2026, 12, 2))
        self.assertEqual(after["call"]["name"], "Raphael Warnock")
        # Its share is the runoff's own count's, not November's.
        self.assertGreater(after["call"]["share"], 0.5)

    def test_a_runoff_too_near_a_majority_concludes_nothing(self):
        # Warnock at 49.70% of every vote the November table counts.
        p = ga2022(subs=[("1,946,117", "1,956,500"), ("1,908,442", "1,898,059"),
                         ("49.44%", "49.71%"), ("48.49%", "48.22%")])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 11, 29))
        self.assertIsNone(out["runoff"])
        self.assertIn("a runoff is not sure", out["held"])

    def test_vermonts_majority_elects(self):
        out = read("G-VT-2026", page("VT_majority"), VT)
        self.assertEqual(out["call"]["name"], "Phil Scott")
        self.assertGreater(out["call"]["share"], 0.5)

    def test_vermont_with_no_majority_is_the_general_assemblys(self):
        # 2014: Shumlin 46.36%; the General Assembly elected him in January.
        p = page("VT_2014_no_majority", [("2014 Vermont gubernatorial election",
                                          "2026 Vermont gubernatorial election")])
        out = read("G-VT-2026", p, VT2014)
        self.assertIsNone(out["call"])
        self.assertIn("General Assembly elects", out["held"])
        # Under a plurality law the same page elects him.
        texas = read("G-TX-2026", p, ticket_list("G-TX-2026", [(r["name"], None, r["party"])
                                                               for r in VT2014]))
        self.assertEqual(texas["call"]["name"], "Peter Shumlin")

    def test_alaskas_first_choice_majority_elects(self):
        out = read("G-AK-2026", page("AK_first_choice_majority"), AK)
        self.assertEqual(out["call"]["name"], "Jonathan S. “JKT” Kreiss-Tomkins")
        self.assertAlmostEqual(out["call"]["share"], 142591 / 279995, places=5)

    def test_alaskas_first_choices_below_half_elect_nobody(self):
        p = page("AK_first_choice_majority", [("142,591", "132,591"), ("78,305", "88,305")])
        out = read("G-AK-2026", p, AK)
        self.assertIsNone(out["call"])
        self.assertNotIn(results.ELECTED, out["status"].values())

    def test_another_races_table_is_not_this_races(self):
        # Alaska's article on election night held its at-large House table.
        out = read("G-AK-2026", page("AK_election_night"), AK)
        self.assertIsNone(out["call"])
        self.assertEqual(out["rows"], [])
        self.assertFalse(out["refusedRows"])


# ------------------------------------------------------- what concludes nothing

class TestTablesThatConcludeNothing(unittest.TestCase):

    def test_a_table_whose_shares_disagree_with_its_counts(self):
        out = read("G-NH-2026", page("NH_inconsistent"), NH)
        self.assertIsNone(out["call"])
        self.assertIn("do not add up", out["held"])
        # The line as the page later corrected it reads.
        fixed = read("G-NH-2026", page("NH_inconsistent", [("632,398", "745")]), NH)
        self.assertEqual(fixed["call"]["name"], "Kelly Ayotte")

    def test_a_table_read_in_part(self):
        # The critique's M9: a row in a wrapper the reader does not read.
        p = page("AZ_ubl_ticket", [("{{ubl|Risa Lombardo|Lisa Castillo}}",
                                    "{{collapsible list|Risa Lombardo|Lisa Castillo}}")])
        out = read("G-AZ-2026", p, AZ)
        self.assertIsNone(out["call"])
        self.assertIn("a row in a shape it does not read", out["held"])

    def test_a_vandals_name_is_refused(self):
        # Rule 63's "Peter Griffin": a marked row no list names.
        p = page("TN_plurality", [("[[Marsha Blackburn]]", "[[Peter Griffin]]")])
        out = read("G-TN-2026", p, TN)
        self.assertIsNone(out["call"])
        self.assertTrue(out["refusedMarks"] or out["refusedRows"])
        self.assertNotIn(results.ELECTED, out["status"].values())
        # It concludes nothing, said so: the race keeps its last read.
        self.assertIn("was refused (rule 63)", out["held"])

    def test_a_vandals_nominee_beside_the_tickets_own_running_mate(self):
        p = page("AZ_ubl_ticket", [("{{ubl|[[Katie Hobbs]] (incumbent)|",
                                    "{{ubl|[[Peter Griffin]]|")])
        out = read("G-AZ-2026", p, AZ)
        self.assertIsNone(out["call"])
        self.assertIn("is Katie Hobbs's, and its nominee 'Peter Griffin' is not", out["held"])

    def test_a_renamed_row_never_makes_the_nominee_withdrawn(self):
        # Rule 63: a party's row renamed to a name nobody filed or listed.
        p = page("VT_majority", [("| candidate = Amanda Janoo", "| candidate = Jeanne Hendricks")])
        out = read("G-VT-2026", p, VT)
        self.assertNotEqual(who(out, VT).get("Amanda Janoo"), results.WITHDRAWN)
        self.assertTrue(out["refusedRows"] or out["unsettledRows"] or out["renamedRows"])


# ---------------------------------------------------- the Northern Mariana Islands

class TestTheCommissionDecides(unittest.TestCase):

    def html(self, subs=()):
        with open(os.path.join(FIXTURES, "MP_commission_runoff_unofficial.html"),
                  encoding="utf-8") as fh:
            text = fh.read()
        for old, new in subs:
            assert old in text, old
            text = text.replace(old, new)
        return text

    def test_an_unofficial_count_concludes_nothing(self):
        out = G.read_cnmi(self.html(), MP)
        self.assertIsNone(out["call"])
        self.assertIn("unofficial", out["held"])
        self.assertEqual([t.get("id") for t in out["tickets"]], ["G-MP-2026:1", "G-MP-2026:2"])

    def test_a_certified_runoff_decides(self):
        out = G.read_cnmi(self.html([
            ("UNOFFICIAL RUN-OFF ELECTION RESULTS", "CERTIFIED RUN-OFF ELECTION RESULTS"),
            ("Run-Off Election ballots are currently being counted - Awaiting ABS ballots due "
             "by December 4.", "")]), MP)
        self.assertIsNone(out["held"])
        self.assertEqual(out["call"]["id"], "G-MP-2026:2")
        self.assertEqual(out["call"]["round"], "runoff")

    def test_still_counting_concludes_nothing_whatever_the_heading(self):
        out = G.read_cnmi(self.html([("UNOFFICIAL RUN-OFF ELECTION RESULTS",
                                      "CERTIFIED RUN-OFF ELECTION RESULTS")]), MP)
        self.assertIsNone(out["call"])
        self.assertIn("still counting", out["held"])

    def test_the_wikipedia_table_is_never_taken(self):
        # The page's election table is not an Election box: the Congress
        # reader reads nothing from it, and build takes the Commission's word.
        out = read("G-MP-2026", page("MP_election_table"), MP)
        self.assertIsNone(out["call"])
        with tempfile.TemporaryDirectory() as root:
            cache = G.build(root, today=AFTER, people={"G-MP-2026": MP},
                            fetch=lambda title: page("MP_election_table"),
                            fetch_office=lambda url: self.html(), log=lambda *_: None)
        record = cache["races"]["G-MP-2026"]
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("unofficial", record["held"])
        self.assertEqual(record["office"]["by"], "Commonwealth Election Commission")


# ------------------------------------------------------------------ the cache

OFFICE_AZ = {"kind": "office", "source": "the office's results, as a test makes them",
             "url": "https://example.invalid/az", "words": "Katie Hobbs 1,434,824"}
LEAD_AZ = {"kind": "compilation", "source": "a compilation's table", "url":
           "https://example.invalid/compiled", "words": "Arizona | Katie Hobbs | D"}
CHECKED_AZ = {"G-AZ-2026": {"name": "Katie Hobbs", "route": "table", "checked": "2026-11-29",
                            "by": "test", "against": [LEAD_AZ, OFFICE_AZ]}}


class TestTheCache(unittest.TestCase):

    def build(self, root, fetch, checked=None, today=AFTER):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked or {}, clear=True):
            return G.build(root, today=today, people={"G-AZ-2026": AZ}, fetch=fetch,
                           log=lambda *_: None)

    def test_a_call_nobody_checked_is_held_not_checked(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.build(root, lambda t: page("AZ_ubl_ticket"))
        record = cache["races"]["G-AZ-2026"]
        self.assertEqual(record["result"], G.HELD)
        self.assertTrue(record["held"].startswith("not checked"))
        self.assertNotIn("call", record)
        self.assertEqual(record["page"]["revid"], page("AZ_ubl_ticket")["revid"])

    def test_a_checked_call_is_written_with_its_check(self):
        check = CHECKED_AZ
        with tempfile.TemporaryDirectory() as root:
            cache = self.build(root, lambda t: page("AZ_ubl_ticket"), check)
        record = cache["races"]["G-AZ-2026"]
        self.assertEqual((record["result"], record["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(record["checked"]["by"], "test")
        # A check of someone else, or by another route, checks nothing.
        for other in (dict(check["G-AZ-2026"], route="infobox"),
                      dict(check["G-AZ-2026"], name="Andy Biggs")):
            with tempfile.TemporaryDirectory() as root:
                cache = self.build(root, lambda t: page("AZ_ubl_ticket"), {"G-AZ-2026": other})
            self.assertEqual(cache["races"]["G-AZ-2026"]["result"], G.HELD)
            self.assertIn("the check recorded is of", cache["races"]["G-AZ-2026"]["held"])

    def test_a_lead_alone_checks_nothing(self):
        # A compilation's table, or a news report, is a lead (rules 50 and
        # 102): beside the reader's call it is no check of it.
        for against in ([LEAD_AZ], [LEAD_AZ, dict(LEAD_AZ, kind="news")], [], [dict(OFFICE_AZ, kind=None)]):
            lead = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], against=against)}
            with tempfile.TemporaryDirectory() as root:
                cache = self.build(root, lambda t: page("AZ_ubl_ticket"), lead)
            record = cache["races"]["G-AZ-2026"]
            self.assertEqual(record["result"], G.HELD, against)
            self.assertNotIn("call", record)
            self.assertIn("none is the jurisdiction's own results", record["held"])

    def test_a_kept_call_must_still_be_checked(self):
        # A read that concludes nothing keeps the last call only while the
        # table still checks it: an entry withdrawn, or left a lead alone,
        # takes the kept call with it.
        vandal = page("AZ_ubl_ticket", [("{{ubl|[[Katie Hobbs]] (incumbent)|",
                                         "{{ubl|[[Peter Griffin]]|")])
        for later in ({}, {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], against=[LEAD_AZ])}):
            with tempfile.TemporaryDirectory() as root:
                G.save_cache(self.build(root, lambda t: page("AZ_ubl_ticket"), CHECKED_AZ), root)
                second = self.build(root, lambda t: vandal, later,
                                    today=datetime.date(2026, 11, 30))
            record = second["races"]["G-AZ-2026"]
            self.assertEqual(record["result"], G.HELD, later)
            self.assertNotIn("call", record)
            self.assertNotIn("keptFrom", record)

    def test_a_read_that_concludes_nothing_keeps_the_last_call(self):
        check = CHECKED_AZ
        vandal = page("AZ_ubl_ticket", [("{{ubl|[[Katie Hobbs]] (incumbent)|",
                                         "{{ubl|[[Peter Griffin]]|")])
        with tempfile.TemporaryDirectory() as root:
            first = self.build(root, lambda t: page("AZ_ubl_ticket"), check)
            G.save_cache(first, root)
            second = self.build(root, lambda t: vandal, check,
                                today=datetime.date(2026, 11, 30))
        record = second["races"]["G-AZ-2026"]
        self.assertEqual(record["result"], G.CALLED)
        self.assertEqual(record["call"]["name"], "Katie Hobbs")
        self.assertEqual(record["keptFrom"], "2026-11-29")
        self.assertIn("Peter Griffin", record["held"])

    def test_a_page_that_cannot_be_read_keeps_the_last_record(self):
        def refuse(title):
            raise OSError("429")
        check = CHECKED_AZ
        with tempfile.TemporaryDirectory() as root:
            G.save_cache(self.build(root, lambda t: page("AZ_ubl_ticket"), check), root)
            again = self.build(root, refuse, check, today=datetime.date(2026, 11, 30))
            self.assertEqual(again["races"]["G-AZ-2026"]["call"]["name"], "Katie Hobbs")
            self.assertIn("could not be read", again["unread"]["G-AZ-2026"])
            # Written whole: no temporary file is left beside it.
            path = G.save_cache(again, root)
            self.assertEqual(os.listdir(os.path.dirname(path)), ["governor_results.json"])

    def test_nothing_is_read_on_election_day(self):
        with tempfile.TemporaryDirectory() as root:
            cache = self.build(root, lambda t: page("AZ_ubl_ticket"), today=NIGHT)
        self.assertEqual(cache["races"], {})

    def test_the_command_takes_a_budget(self):
        from kyc import cli
        args = cli.build_parser().parse_args(["governors", "--max-minutes", "8"])
        self.assertEqual((args.command, args.max_minutes), ("governors", 8))
        self.assertTrue(cli.build_parser().parse_args(["governors", "--check"]).check)

    def test_the_refresh_runs_it_as_a_step_of_its_own(self):
        # The critique's M8 and rule 78: its own step, allowed to fail, Python
        # as the step's own process, inside a budget, in a results-only run.
        with open(os.path.join(ROOT, ".github", "workflows", "refresh.yml"), encoding="utf-8") as fh:
            text = fh.read()
        start = text.index("- name: Read the races for governor")
        step = text[start:text.index("\n\n", start)]
        self.assertIn("continue-on-error: true", step)
        self.assertNotIn("results_only", step)
        command = re.search(r"run: (.+)", step).group(1)
        self.assertTrue(command.startswith("exec python build_profile_site.py governors"))
        budget = float(re.search(r"--max-minutes (\d+(?:\.\d+)?)", command).group(1))
        limit = float(re.search(r"timeout-minutes: (\d+)", step).group(1))
        self.assertLessEqual(budget, limit - 5)
        self.assertNotIn("build_profile_site.py governors", text[:text.index(
            "- name: Refresh the candidate field and primary results")])


class TestValidate(unittest.TestCase):

    def codes(self, cache, today=AFTER):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            return {i.code: i.level for i in validate.check_governor_results(cache, today)}

    def test_held_unchecked_refused_and_stale_are_warnings(self):
        cache = {"asOf": "2026-11-20", "unread": {"G-TX-2026": "429"}, "races": {
            "G-NH-2026": {"result": "held", "held": "its counts do not add up"},
            "G-AZ-2026": {"result": "held", "held": "not checked: the reader calls Katie Hobbs"},
            "G-TN-2026": {"result": "uncalled", "refusedMarks": [{"name": "Peter Griffin",
                                                                   "why": "no list names them"}]}}}
        codes = self.codes(cache, datetime.date(2026, 11, 29))
        for code in ("governor-race-held", "governor-call-unchecked", "governor-mark-refused",
                     "governor-results-unread", "governor-results-stale"):
            self.assertEqual(codes.get(code), "warn", code)
        self.assertNotIn("error", codes.values())

    def test_a_missing_cache_is_a_warning_after_election_day_only(self):
        self.assertEqual(self.codes(None), {"governor-results-unread": "warn"})
        self.assertEqual(self.codes(None, NIGHT), {})

    def test_a_check_no_call_names_is_stale(self):
        cache = {"asOf": "2026-11-29", "races": {"G-AZ-2026": {"result": "uncalled"}}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED,
                             {"G-AZ-2026": {"name": "Katie Hobbs", "route": "table",
                                            "against": [OFFICE_AZ]}}, clear=True):
            codes = {i.code for i in validate.check_governor_results(cache, AFTER)}
        self.assertIn("stale-governor-check", codes)
        # An entry resting on leads alone is no check: never called one.
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED,
                             {"G-AZ-2026": {"name": "Katie Hobbs", "route": "table",
                                            "against": [LEAD_AZ]}}, clear=True):
            codes = {i.code for i in validate.check_governor_results(cache, AFTER)}
        self.assertNotIn("stale-governor-check", codes)
        # A race the cache holds no record of is unread, not stale: Guam's
        # article was moved on 2026-11-29 and its old title left no redirect.
        cache = {"asOf": "2026-11-29", "unread": {"G-GU-2026": "no article"}, "races": {}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED,
                             {"G-GU-2026": {"name": "Vicente A. Ada", "route": "table"}}, clear=True):
            codes = {i.code for i in validate.check_governor_results(cache, AFTER)}
        self.assertNotIn("stale-governor-check", codes)
        self.assertIn("governor-results-unread", codes)


class TestTheCommittedCache(unittest.TestCase):

    def test_every_call_in_it_was_checked(self):
        cache = G.load_cache(ROOT)
        if cache is None:
            self.skipTest("no governors' results cache committed")
        for rid, record in cache["races"].items():
            self.assertIn(rid, set(G.odds.governor_ids()))
            if record.get("result") == G.CALLED and not record.get("keptFrom"):
                entry = overrides.GOVERNOR_CALLS_CHECKED.get(rid)
                self.assertTrue(entry, rid)
                self.assertEqual(entry["name"], record["call"]["name"], rid)
                self.assertTrue(G.checked(rid, record["call"]), rid)
                self.assertIn(G.OFFICE_REPORT, [r.get("kind") for r in entry["against"]], rid)

    def test_every_checked_call_names_a_list_candidate(self):
        people = G.list_people(ROOT)
        for rid, entry in overrides.GOVERNOR_CALLS_CHECKED.items():
            listed = {p["name"] for p in people[rid]}
            # A call, a runoff, or both (November's runoff, then December's
            # winner): each the list's names.
            self.assertTrue(entry.get("name") or entry.get("runoff"), rid)
            if entry.get("name"):
                self.assertIn(entry["name"], listed, rid)
                self.assertTrue(G.routes(entry), rid)
                self.assertLessEqual(G.routes(entry), {"table", "infobox", "office"}, rid)
            if entry.get("runoff"):
                self.assertEqual(len(set(entry["runoff"])), 2, rid)
                self.assertLessEqual(set(entry["runoff"]), listed, rid)
            self.assertRegex(entry["checked"], r"^\d{4}-\d\d-\d\d$", rid)
            self.assertIn("agent", entry["by"], rid)
            for item in entry["against"]:
                self.assertTrue(item.get("source") and item.get("url") and item.get("words"), rid)
                self.assertIn(item.get("kind"), G.REPORT_KINDS, rid)
                # No telephone number a results file prints is copied here.
                self.assertNotRegex(item["words"], r"\(\d{3}\) \d{3}-\d{4}", rid)

    def test_no_list_holds_look_alikes(self):
        # The critique's H3 as a build check: every pair of names in each
        # race's list is told apart by the reader's own test.
        for rid, people in G.list_people(ROOT).items():
            self.assertEqual(G.list_problems(people), [], rid)



# ------------------------------------------- what its review found (phase 1a)

def _drop(text, start, end="}}\n"):
    """*text* without the template beginning at its first *start*."""
    i = text.index(start)
    return text[:i] + text[text.index(end, i) + len(end):]


def vt_trimmed(keep_lines=False):
    """Vermont's table with three of its printed candidates' rows taken out,
    and its write-in and total lines unless *keep_lines*, the shares written
    as its counts give them (so that no other hold fires first)."""
    p = page("VT_majority", [("| votes = 162,048\n| percentage = 52.43",
                              "| votes = 146,000\n| percentage = 50.76"),
                             ("| votes = 141,631\n| percentage = 45.83",
                              "| votes = 141,631\n| percentage = 49.24")])
    text = p["text"]
    for row in ("| candidate = Brian Judd", "| candidate = June Goodband",
                "| candidate  = Dean Roy"):
        i = text.index(row)
        start = text.rindex("{{Election box candidate", 0, i)
        text = text[:start] + text[text.index("}}\n", i) + 3:]
    if not keep_lines:
        text = _drop(text, "{{Election box write-in with party link")
        text = _drop(text, "{{Election box total")
    p["text"] = text
    return p


class TestEveryVote(unittest.TestCase):
    """A majority is of every vote the November table counts, and a table
    that leaves out a printed candidate, or prints no line for the votes
    none of them holds, is not every vote."""

    def test_a_table_leaving_out_printed_candidates_calls_nobody(self):
        # The review's probe, a page made for the test: Scott's count lowered
        # to 146,000, 50.76% of the 287,631 named-row votes left and short of
        # half of every vote on that made ballot.
        out = read("G-VT-2026", vt_trimmed(), VT)
        self.assertIsNone(out["call"])
        self.assertIn("gives no row the reader ties to June Goodband, Brian Judd and Dean Roy", out["held"])
        # The same trimmed table under a plurality law elects him: the test
        # is the majority law's.
        texas = read("G-TX-2026", vt_trimmed(),
                     ticket_list("G-TX-2026", [(p["name"], None, p["party"]) for p in VT]))
        self.assertEqual(texas["call"]["name"], "Phil Scott")

    def test_every_printed_candidate_but_no_line_for_other_votes_calls_nobody(self):
        p = page("VT_majority")
        p["text"] = _drop(_drop(p["text"], "{{Election box write-in with party link"),
                          "{{Election box total")
        out = read("G-VT-2026", p, VT)
        self.assertIsNone(out["call"])
        self.assertIn("gives no total or write-in line with a count", out["held"])

    def test_a_write_in_need_not_have_a_row(self):
        # Georgia's list holds a write-in candidate the table gives no row:
        # the write-in line counts their votes.
        out = read("G-GA-2026", page("GA_majority_marked"), GA)
        self.assertEqual(out["call"]["name"], "Keisha Lance Bottoms")


RUNOFF_OFFICE = {"kind": "office", "source": "the office's results, as a test makes them",
                 "url": "https://example.invalid/ga", "words": "Warnock 1,946,117 Walker 1,908,442"}
CHECKED_RUNOFF = {"G-GA-2026": {"runoff": ["Herschel Walker", "Raphael Warnock"],
                                "checked": "2026-11-29", "by": "test", "against": [RUNOFF_OFFICE]}}


class TestRunoffsAreChecked(unittest.TestCase):

    def conclude(self, p, checked, today=AFTER, previous=None):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked, clear=True):
            out = read("G-GA-2026", p, GA2022, today=today)
            return G.conclude("G-GA-2026", out, previous, today, page=p, people=GA2022)

    def test_a_runoff_nobody_checked_is_held(self):
        record = self.conclude(ga2022(), {})
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("runoff", record)
        self.assertIn("not checked: the reader sends Herschel Walker and Raphael Warnock to the "
                      "runoff of 2026-12-01", record["held"])
        self.assertNotIn("status", record)
        # A check of a call, or of another pair, checks no runoff.
        for other in ({"name": "Raphael Warnock", "route": "table", "against": [RUNOFF_OFFICE]},
                      dict(CHECKED_RUNOFF["G-GA-2026"], runoff=["Chase Oliver", "Raphael Warnock"]),
                      dict(CHECKED_RUNOFF["G-GA-2026"], against=[dict(RUNOFF_OFFICE,
                                                                      kind="compilation")])):
            record = self.conclude(ga2022(), {"G-GA-2026": other})
            self.assertEqual(record["result"], G.HELD, other)
            self.assertNotIn("runoff", record)

    def test_a_checked_runoff_is_written_with_its_status(self):
        record = self.conclude(ga2022(), CHECKED_RUNOFF)
        self.assertEqual(record["result"], G.RUNOFF)
        self.assertEqual(sorted(record["runoff"]["names"]), ["Herschel Walker", "Raphael Warnock"])
        # The ids and the names name the same two, pair by pair.
        names = {p["id"]: p["name"] for p in GA2022}
        self.assertEqual([names[c] for c in record["runoff"]["ids"]], record["runoff"]["names"])
        names = {p["id"]: p["name"] for p in GA2022}
        self.assertEqual({names[c]: s for c, s in record["status"].items()},
                         {"Raphael Warnock": results.RUNOFF, "Herschel Walker": results.RUNOFF,
                          "Chase Oliver": results.DEFEATED})

    def test_a_kept_runoff_gives_way_to_a_third_name_and_is_said_past_its_day(self):
        first = self.conclude(ga2022(), CHECKED_RUNOFF)
        # December 2: the runoff's winner, not checked, keeps the runoff.
        after = self.conclude(ga2022(), CHECKED_RUNOFF, today=datetime.date(2026, 12, 2),
                              previous=first)
        self.assertEqual((after["result"], after["keptFrom"]), (G.RUNOFF, "2026-11-29"))
        self.assertIn("not checked: the reader calls Raphael Warnock", after["held"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-12-02", "races": {"G-GA-2026": after}}, datetime.date(2026, 12, 2))}
        self.assertIn("governor-runoff-past", codes)
        # A read naming someone neither of the two is a contradiction.
        third = {"call": None, "held": "a test's hold", "runoff": None, "round": "general",
                 "rows": [{"id": "G-GA-2026:3", "name": "Chase Oliver", "marked": True}],
                 "status": {"G-GA-2026:3": results.ELECTED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            record = G.conclude("G-GA-2026", third, after, datetime.date(2026, 12, 3),
                                people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("runoff", record)
        self.assertEqual(record["contradicts"]["now"], ["Chase Oliver"])


class TestWhatTheCacheKeeps(unittest.TestCase):

    def first(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            return G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)

    def later(self, read_out, previous, day=datetime.date(2026, 11, 30), checked=CHECKED_AZ):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked, clear=True):
            return G.conclude("G-AZ-2026", read_out, previous, day, people=AZ)

    def test_a_page_calling_someone_else_shows_neither(self):
        first = self.first()
        self.assertEqual(first["result"], G.CALLED)
        biggs = {"call": {"id": "G-AZ-2026:1", "name": "Andy Biggs", "route": "table"},
                 "runoff": None, "held": None, "rows": [], "status": {"G-AZ-2026:1": "elected"}}
        record = self.later(biggs, first)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("status", record)
        self.assertEqual((record["contradicts"]["was"], record["contradicts"]["now"]),
                         (["Katie Hobbs"], ["Andy Biggs"]))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            issues = validate.check_governor_results({"asOf": "2026-11-30",
                                                      "races": {"G-AZ-2026": record}},
                                                     datetime.date(2026, 11, 30))
        codes = {i.code: i.level for i in issues}
        self.assertEqual(codes.get("governor-call-contradicted"), "warn")
        self.assertNotIn("stale-governor-check", codes)
        # A mark alone on someone else, the gates refusing it, decides
        # nothing and takes no checked call away (rule 64's "nor does a
        # refused page mark"), wherever it is written.
        marked = {"call": None, "runoff": None, "held": "a test's hold", "status": {},
                  "rows": [{"id": "G-AZ-2026:1", "name": "Andy Biggs", "marked": True}],
                  "refusedMarks": [{"name": "Andy Biggs", "why": "the counts do not lead"}]}
        kept_call = self.later(marked, first)
        self.assertEqual((kept_call["result"], kept_call["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertNotIn("contradicts", kept_call)
        # Set aside, it stays so while no read writes a checked verdict...
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        kept = self.later(quiet, record, day=datetime.date(2026, 12, 1))
        self.assertEqual(kept["result"], G.HELD)
        self.assertEqual(kept["contradicts"]["since"], "2026-11-30")
        self.assertNotIn("call", kept)
        # ...and a checked read clears it.
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            again = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
        cleared = self.later(again, kept, day=datetime.date(2026, 12, 2))
        self.assertEqual((cleared["result"], cleared["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertNotIn("contradicts", cleared)

    def test_a_read_that_calls_nobody_keeps_the_checked_call(self):
        first = self.first()
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        record = self.later(quiet, first)
        self.assertEqual((record["result"], record["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(record["keptFrom"], "2026-11-29")
        self.assertIn("decides nothing now", record["held"])
        self.assertEqual(record["status"]["G-AZ-2026:2"], results.ELECTED)

    def test_a_held_record_names_nobody_elected(self):
        # The 24 records held "not checked": no status, and a row's mark is
        # the page's, under its own name.
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            self.assertIn(results.ELECTED, out["status"].values())
            record = G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("status", record)
        self.assertTrue(any(r["marked"] for r in record["rows"]))
        self.assertFalse(any("won" in r for r in record["rows"]))

    def test_a_calls_status_says_only_what_the_call_says(self):
        record = self.first()
        names = {p["id"]: p["name"] for p in AZ}
        self.assertEqual({names[c]: s for c, s in record["status"].items()},
                         {"Katie Hobbs": results.ELECTED, "Andy Biggs": results.DEFEATED,
                          "Teri Ann Hourihan": results.DEFEATED,
                          "Risa Lombardo": results.DEFEATED})

    def test_a_tickets_third_name_holds_the_race(self):
        p = page("AZ_ubl_ticket", [("{{ubl|[[Katie Hobbs]] (incumbent)|[[John Giles (American "
                                    "politician)|John Giles]]}}",
                                    "{{ubl|[[Katie Hobbs]] (incumbent)|[[John Giles (American "
                                    "politician)|John Giles]]|[[Sine Kerr]]}}")])
        out = read("G-AZ-2026", p, AZ)
        self.assertIsNone(out["call"])
        self.assertIn("gives 3 names, not a ticket's two", out["held"])


class TestTheCommissionsGates(unittest.TestCase):

    html = TestTheCommissionDecides.html

    def certified(self, subs=()):
        return self.html([("UNOFFICIAL RUN-OFF ELECTION RESULTS", "CERTIFIED RUN-OFF ELECTION RESULTS"),
                          ("Run-Off Election ballots are currently being counted - Awaiting ABS "
                           "ballots due by December 4.", "")] + list(subs))

    def test_a_close_certified_round_concludes_nothing(self):
        # 6,020 of 11,961 is 50.33%: a majority by less than half a point.
        out = G.read_cnmi(self.certified([("6,352 votes", "6,020 votes"),
                                          ("5,609 votes", "5,941 votes")]), MP)
        self.assertIsNone(out["call"])
        self.assertIn("within 0.5 points of half", out["held"])

    def test_the_pages_call_is_never_taken_however_checked(self):
        # Were the page to call a ticket the overrides check, the Commission
        # still decides: its page still counting, the race is held.
        torres = {"call": {"id": "G-MP-2026:2", "name": "Ralph Anthony Deleon Guerrero Torres",
                           "route": "table", "votes": 6352, "share": 0.53, "of": 11961},
                  "runoff": None, "held": None, "rows": [], "notes": [],
                  "status": {"G-MP-2026:2": results.ELECTED}}
        checked = {"G-MP-2026": {"name": "Ralph Anthony Deleon Guerrero Torres", "route": "table",
                                 "checked": "2026-11-29", "by": "test",
                                 "against": [dict(OFFICE_AZ, url="https://example.invalid/mp")]}}
        with mock.patch.object(G, "read_page", return_value=torres), \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked, clear=True):
            record = G.read_one("G-MP-2026", page("MP_election_table"), MP, None, AFTER,
                                fetch_office=lambda url: self.html(), log=lambda *_: None)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("status", record)
        self.assertIn("unofficial", record["held"])


class TestTheRun(unittest.TestCase):

    def test_one_page_that_breaks_the_reader_stops_no_other(self):
        real = G.read_page

        def flaky(rid, p, people, today, log=print):
            if rid == "G-AZ-2026":
                raise KeyError("a shape nobody foresaw")
            return real(rid, p, people, today, log=log)

        pages = {"G-AZ-2026": page("AZ_ubl_ticket"), "G-TN-2026": page("TN_plurality")}
        titles = {G.odds.governor_page_title(G.code_of(rid)): rid for rid in pages}
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.object(G, "read_page", side_effect=flaky):
            cache = G.build(root, today=AFTER, people={"G-AZ-2026": AZ, "G-TN-2026": TN},
                            fetch=lambda title: pages[titles[title]], log=lambda *_: None)
        self.assertIn("the reader failed", cache["unread"]["G-AZ-2026"])
        self.assertNotIn("G-AZ-2026", cache["races"])
        self.assertIn(cache["races"]["G-TN-2026"]["result"], (G.HELD, G.CALLED))
        self.assertEqual(cache["asOf"], AFTER.isoformat())

    def test_a_run_that_reads_nothing_claims_no_day(self):
        def refuse(title):
            raise OSError("HTTP 429")
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            G.save_cache(G.build(root, today=AFTER, people={"G-AZ-2026": AZ},
                                 fetch=lambda t: page("AZ_ubl_ticket"), log=lambda *_: None), root)
            later = datetime.date(2026, 12, 9)
            cache = G.build(root, today=later, people={"G-AZ-2026": AZ}, fetch=refuse,
                            log=lambda *_: None)
        self.assertEqual(cache["asOf"], AFTER.isoformat())
        cache["races"]["G-AZ-2026"]["result"] = G.HELD      # a race not settled
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            codes = {i.code for i in validate.check_governor_results(cache, later)}
        self.assertIn("governor-results-stale", codes)


class TestValidateReadsAHandEditedCache(unittest.TestCase):

    def test_null_fields_are_fields_missing(self):
        cache = {"asOf": "2026-11-29", "races": {
            "G-AZ-2026": {"result": "held", "call": None, "held": None, "runoff": None},
            "G-TN-2026": None,
            "G-NH-2026": {"call": None}}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            issues = validate.check_governor_results(cache, AFTER)
        self.assertNotIn("error", {i.level for i in issues})
        self.assertIn("stale-governor-check", {i.code for i in issues})
        cache["asOf"] = "not a day"
        cache["races"]["G-AZ-2026"]["read"] = "not a day"
        validate.check_governor_results(cache, AFTER)



# ------------------------------------------ what its second review found

def _with(people, rid, rows):
    """*people* as a list renumbered: its tickets in *rows*' order, each
    ``(name, mate, party)`` or a name from *people*."""
    known = {p["name"]: p for p in people}
    out = []
    for row in rows:
        if isinstance(row, str):
            p = known[row]
            row = (p["name"], p["mate"], p["party"]) + ((True,) if p["writeIn"] else ())
        out.append(row)
    return ticket_list(rid, out)


class TestTheListsOrder(unittest.TestCase):
    """A list's ids are its order: a kept verdict finds its people on the
    list by their names, and concludes nothing where it cannot."""

    def first(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            return G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)

    def later(self, people, day=datetime.date(2026, 11, 30)):
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            return G.conclude("G-AZ-2026", quiet, self.first(), day, people=people)

    def test_a_kept_call_is_found_on_the_list_by_its_name(self):
        # The review's probe: a printed candidate added second, and Hobbs
        # is no longer :2. Read by position, "Jane Doe" read "elected".
        renumbered = _with(AZ, "G-AZ-2026", ["Andy Biggs", ("Jane Doe", None, "Independent"),
                                             "Katie Hobbs", "Teri Ann Hourihan", "Risa Lombardo",
                                             "Gertritrude Gonzalez", "Alice Novoa"])
        record = self.later(renumbered)
        names = {p["id"]: p["name"] for p in renumbered}
        self.assertEqual((record["result"], record["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(names[record["call"]["id"]], "Katie Hobbs")
        self.assertEqual([names[c] for c, s in record["status"].items() if s == results.ELECTED],
                         ["Katie Hobbs"])
        self.assertEqual(record["listNames"][record["call"]["id"]], "Katie Hobbs")

    def test_a_kept_call_the_list_no_longer_names_concludes_nothing(self):
        renamed = [dict(p, name="Kathleen Hobbs") if p["name"] == "Katie Hobbs" else p for p in AZ]
        record = self.later(renamed)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("status", record)
        self.assertEqual(record["listChanged"]["names"], ["Katie Hobbs"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-11-30", "races": {"G-AZ-2026": record}}, datetime.date(2026, 11, 30))}
        self.assertIn("governor-list-changed", codes)
        self.assertNotIn("stale-governor-check", codes)

    def test_validate_names_a_record_whose_ids_the_list_now_names_otherwise(self):
        record = self.first()
        renumbered = _with(AZ, "G-AZ-2026", ["Katie Hobbs", "Andy Biggs", "Teri Ann Hourihan",
                                             "Risa Lombardo", "Gertritrude Gonzalez", "Alice Novoa"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            issues = validate.check_governor_results(
                {"asOf": "2026-11-29", "races": {"G-AZ-2026": record}}, AFTER,
                people={"G-AZ-2026": renumbered})
        changed = [i for i in issues if i.code == "governor-list-changed"]
        self.assertTrue(changed)
        self.assertIn("now 'Andy Biggs'", " ".join(changed[0].detail))


class TestASetAsideRelease(unittest.TestCase):

    def test_a_page_that_agrees_again_by_another_route_releases_it(self):
        keeps = TestWhatTheCacheKeeps()
        first = keeps.first()
        biggs = {"call": {"id": "G-AZ-2026:1", "name": "Andy Biggs", "route": "table"},
                 "runoff": None, "held": None, "rows": [], "status": {"G-AZ-2026:1": "elected"}}
        aside = keeps.later(biggs, first)
        self.assertEqual(aside["result"], G.HELD)
        # The page calls Hobbs again, by the infobox (a route the entry does
        # not list): it agrees with the checked call, which is shown again.
        again = {"call": {"id": "G-AZ-2026:2", "name": "Katie Hobbs", "route": "infobox"},
                 "runoff": None, "held": None, "rows": [], "status": {"G-AZ-2026:2": "elected"},
                 "round": "general"}
        record = keeps.later(again, aside, day=datetime.date(2026, 12, 1))
        self.assertEqual((record["result"], record["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(record["keptFrom"], "2026-11-29")
        self.assertEqual(record["released"]["setAside"], "2026-11-30")
        self.assertNotIn("contradicts", record)
        self.assertNotIn("over the checked call of Katie Hobbs", record["held"])

    def test_a_silent_page_carries_it_and_says_so(self):
        keeps = TestWhatTheCacheKeeps()
        first = keeps.first()
        biggs = {"call": None, "runoff": None, "held": None, "rows": [],
                 "status": {"G-AZ-2026:1": "elected"}}
        aside = keeps.later(biggs, first)
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        record = keeps.later(quiet, aside, day=datetime.date(2026, 12, 1))
        self.assertEqual(record["result"], G.HELD)
        self.assertEqual(record["contradicts"]["now"], ["Andy Biggs"])
        self.assertEqual(record["contradicts"]["since"], "2026-11-30")


CHECKED_BOTH = {"G-GA-2026": dict(CHECKED_RUNOFF["G-GA-2026"], name="Raphael Warnock",
                                  route="table")}


class TestARunoffAndItsRounds(unittest.TestCase):

    conclude = TestRunoffsAreChecked.conclude

    def test_an_outright_november_call_beside_a_checked_runoff_contradicts_it(self):
        first = self.conclude(ga2022(), CHECKED_RUNOFF)
        outright = {"call": None, "runoff": None, "held": "a test's hold", "rows": [],
                    "status": {"G-GA-2026:1": results.ELECTED, "G-GA-2026:2": results.DEFEATED},
                    "round": "general"}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            record = G.conclude("G-GA-2026", outright, first, datetime.date(2026, 11, 30),
                                people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("runoff", record)
        self.assertEqual(sorted(record["contradicts"]["was"]), ["Herschel Walker", "Raphael Warnock"])
        self.assertEqual(record["contradicts"]["nowRound"], "general")
        # The same winner from the December round agrees with the runoff.
        december = dict(outright, round="runoff")
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            record = G.conclude("G-GA-2026", december, first, datetime.date(2026, 12, 2),
                                people=GA2022)
        self.assertEqual(record["result"], G.RUNOFF)

    def test_a_december_call_stands_over_a_page_fallen_behind(self):
        nov = self.conclude(ga2022(), CHECKED_BOTH)
        dec = self.conclude(ga2022(), CHECKED_BOTH, today=datetime.date(2026, 12, 2), previous=nov)
        self.assertEqual((dec["result"], dec["call"]["name"]), (G.CALLED, "Raphael Warnock"))
        self.assertEqual(sorted(dec["call"]["runoffNames"]), ["Herschel Walker", "Raphael Warnock"])
        # The page loses its December table and shows the runoff alone: the
        # checked runoff never replaces the call its own round made...
        behind = {"call": None, "held": None, "rows": [], "round": None,
                  "runoff": {"ids": ["G-GA-2026:1", "G-GA-2026:2"],
                             "names": ["Raphael Warnock", "Herschel Walker"], "date": "2026-12-01"},
                  "status": {"G-GA-2026:1": results.RUNOFF, "G-GA-2026:2": results.RUNOFF,
                             "G-GA-2026:3": results.DEFEATED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            record = G.conclude("G-GA-2026", behind, dec, datetime.date(2026, 12, 3),
                                people=GA2022)
        self.assertEqual((record["result"], record["call"]["name"]),
                         (G.CALLED, "Raphael Warnock"))
        self.assertEqual(record["pageBehind"], "2026-12-03")
        # ...nor where the list and the entry have since corrected a name of
        # the two: the pair is the entry's, found on today's list (its third
        # review: matched against the call's stored names, the runoff
        # replaced the December winner with no word).
        corrected = [dict(p, name="Herschel J. Walker") if p["name"] == "Herschel Walker" else p
                     for p in GA2022]
        entry = dict(CHECKED_BOTH["G-GA-2026"], runoff=["Herschel J. Walker", "Raphael Warnock"])
        later = dict(behind, runoff=dict(behind["runoff"],
                                         names=["Raphael Warnock", "Herschel J. Walker"]))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            record = G.conclude("G-GA-2026", later, dec, datetime.date(2026, 12, 3),
                                people=corrected)
        # The December winner is confirmed only by a read of the runoff the
        # check names, as it names it: the stored read named the old
        # spelling, so the race waits for a read of the corrected one (its
        # fifth review: a read of another pair confirmed the check).
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("awaitingPage", record)
        fresh = dict(dec["call"], runoffNames=["Raphael Warnock", "Herschel J. Walker"])
        confirming = {"call": fresh, "runoff": None, "held": None, "rows": [], "round": "runoff",
                      "status": {"G-GA-2026:1": results.ELECTED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            again = G.conclude("G-GA-2026", confirming, record, datetime.date(2026, 12, 4),
                               people=corrected)
        self.assertEqual((again["result"], again["call"]["runoffNames"]),
                         (G.CALLED, ["Herschel J. Walker", "Raphael Warnock"]))
        # And a December winner's check is no check of the same person called
        # outright in November: the entry itself records a runoff.
        outright = {"call": {"id": "G-GA-2026:1", "name": "Raphael Warnock", "route": "table",
                             "round": "general"}, "runoff": None, "held": None, "rows": [],
                    "round": "general", "status": {"G-GA-2026:1": results.ELECTED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            self.assertIn("the check recorded is of the December round's winner",
                          G.unchecked_why("G-GA-2026", outright["call"]))
            record = G.conclude("G-GA-2026", outright, dec, datetime.date(2026, 12, 4),
                                people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertEqual(record["contradicts"]["was"], ["Raphael Warnock"])

    def test_a_kept_runoff_must_still_be_checked(self):
        first = self.conclude(ga2022(), CHECKED_RUNOFF)
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        for later in ({}, {"G-GA-2026": dict(CHECKED_RUNOFF["G-GA-2026"],
                                              against=[dict(RUNOFF_OFFICE, kind="news")])}):
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, later, clear=True):
                record = G.conclude("G-GA-2026", quiet, first, datetime.date(2026, 11, 30),
                                    people=GA2022)
            self.assertNotEqual(record["result"], G.RUNOFF, later)
            self.assertNotIn("runoff", record)


# The run-off's winner, the run-off it was between named beside him (a
# December round's check names its runoff: unchecked_why's round).
CHECKED_MP = {"G-MP-2026": {"name": "Ralph Anthony Deleon Guerrero Torres", "route": "office",
                            "runoff": ['Blas Jonathan "BJ" Tenorio Attao',
                                       "Ralph Anthony Deleon Guerrero Torres"],
                            "checked": "2026-11-29", "by": "test",
                            "against": [dict(OFFICE_AZ, url="https://example.invalid/mp")]}}


class TestTheCommissionAlone(unittest.TestCase):

    certified = TestTheCommissionsGates.certified
    html = TestTheCommissionDecides.html

    def test_the_commissions_december_call_carries_its_runoffs_two(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            record = G.read_one("G-MP-2026", page("MP_election_table"), MP, None, AFTER,
                                fetch_office=lambda url: self.certified(), log=lambda *_: None)
        self.assertEqual(record["result"], G.CALLED)
        self.assertEqual(sorted(record["call"]["runoffNames"]),
                         sorted(['Blas Jonathan "BJ" Tenorio Attao',
                                 "Ralph Anthony Deleon Guerrero Torres"]))

    def test_the_commission_is_read_without_an_article(self):
        def missing(title):
            raise results.PageMissing(title)
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            cache = G.build(root, today=AFTER, people={"G-MP-2026": MP}, fetch=missing,
                            fetch_office=lambda url: self.certified(), log=lambda *_: None)
        record = cache["races"]["G-MP-2026"]
        self.assertEqual((record["result"], record["call"]["name"]),
                         (G.CALLED, "Ralph Anthony Deleon Guerrero Torres"))
        self.assertIn("no article", record["pageUnread"])
        self.assertNotIn("G-MP-2026", cache["unread"])

    def test_a_held_record_keeps_neither_the_commissions_unchecked_call_nor_the_page(self):
        page_call = {"call": {"id": "G-MP-2026:3", "name": "Lawrence Fejeran Camacho",
                              "route": "table"}, "runoff": None, "held": None, "notes": [],
                     "round": "general", "status": {"G-MP-2026:3": results.ELECTED},
                     "rows": [{"id": "G-MP-2026:3", "name": "Lawrence Fejeran Camacho",
                               "marked": True, "votes": 9}],
                     "refusedMarks": [{"name": "Somebody", "why": "a test's refusal"}]}
        with mock.patch.object(G, "read_page", return_value=page_call), \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            record = G.read_one("G-MP-2026", page("MP_election_table"), MP, None, AFTER,
                                fetch_office=lambda url: self.certified(), log=lambda *_: None)
        self.assertEqual(record["result"], G.HELD)
        self.assertTrue(record["held"].startswith("not checked: the reader calls Ralph"))
        self.assertIsNone(record["office"]["call"])
        self.assertEqual(record["rows"], [])
        self.assertNotIn("refusedMarks", record)

    def test_the_pages_word_never_reaches_a_kept_commission_call(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            first = G.read_one("G-MP-2026", page("MP_election_table"), MP, None, AFTER,
                               fetch_office=lambda url: self.certified(), log=lambda *_: None)
        self.assertEqual(first["result"], G.CALLED)
        # The Commission's page back to counting, while the article calls
        # another ticket: only the Commission decides, so nothing is set aside.
        page_call = {"call": None, "runoff": None, "held": None, "notes": [], "round": "general",
                     "status": {"G-MP-2026:3": results.ELECTED},
                     "rows": [{"id": "G-MP-2026:3", "name": "Lawrence Fejeran Camacho",
                               "marked": True}]}
        with mock.patch.object(G, "read_page", return_value=page_call), \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            record = G.read_one("G-MP-2026", page("MP_election_table"), MP, first,
                                datetime.date(2026, 11, 30), fetch_office=lambda url: self.html(),
                                log=lambda *_: None)
        self.assertEqual((record["result"], record["call"]["name"]),
                         (G.CALLED, "Ralph Anthony Deleon Guerrero Torres"))
        self.assertNotIn("contradicts", record)


def _vt_box(p):
    i = p["text"].index("{{Election box begin")
    return p["text"][i:p["text"].index("{{Election box end}}", i) + len("{{Election box end}}")]


class TestEveryVoteTable(unittest.TestCase):

    def test_two_november_tables_that_disagree_conclude_nothing_in_either_order(self):
        # The review's probe: a partial table with other counts beside the
        # complete one, the share taken from whichever came first.
        p = page("VT_majority")
        box = _vt_box(p)
        partial = ("{{Election box begin\n|title = 2026 Vermont gubernatorial election\n}}\n"
                   "{{Election box winning candidate with party link\n| party = Vermont Republican "
                   "Party\n| candidate = [[Phil Scott]] (incumbent)\n| votes = 153,900\n"
                   "| percentage = 50.68\n}}\n{{Election box candidate\n| party = Democratic\n"
                   "| candidate = Amanda Janoo\n| votes = 149,779\n| percentage = 49.32\n}}\n"
                   "{{Election box end}}")
        for text in (p["text"].replace(box, partial + "\n" + box),
                     p["text"].replace(box, box + "\n" + partial)):
            out = read("G-VT-2026", dict(p, text=text), VT)
            self.assertIsNone(out["call"])
            self.assertIn("give Phil Scott", out["held"])
        # Two tables giving the same counts are one count: the call stands,
        # its share of the complete table.
        same = (partial.replace("153,900", "162,048").replace("149,779", "141,631")
                .replace("50.68", "53.36").replace("49.32", "46.64"))
        out = read("G-VT-2026", dict(p, text=p["text"].replace(box, same + "\n" + box)), VT)
        self.assertEqual(out["call"]["of"], 309055)

    def test_a_total_line_with_no_count_counts_nothing(self):
        p = page("VT_majority")
        p["text"] = _drop(p["text"], "{{Election box write-in with party link")
        for blank in ("", "TBD"):
            text = p["text"].replace("| votes = 309,055", f"| votes = {blank}")
            out = read("G-VT-2026", dict(p, text=text), VT)
            self.assertIsNone(out["call"], blank)
            self.assertIn("gives no total or write-in line with a count", out["held"])

    def test_a_write_in_row_is_a_write_in_line(self):
        p = page("VT_majority")
        text = _drop(_drop(p["text"], "{{Election box write-in with party link"),
                     "{{Election box total")
        text = text.replace("{{Election box hold", "{{Election box candidate\n| party = Write-in\n"
                            "| candidate = Write-ins\n| votes = 398\n| percentage = 0.13\n}}\n"
                            "{{Election box hold", 1)
        out = read("G-VT-2026", dict(p, text=text), VT)
        self.assertEqual(out["call"]["name"], "Phil Scott")
        self.assertEqual(out["call"]["of"], 309055)

    def test_an_untied_row_is_named_in_the_hold(self):
        p = page("VT_majority", [("| candidate  = Dean Roy", "| candidate  = Dean Royce")])
        out = read("G-VT-2026", p, VT)
        self.assertIsNone(out["call"])
        self.assertIn("gives no row the reader ties to Dean Roy", out["held"])
        self.assertIn("tied to nobody on the list: Dean Royce", out["held"])

    def test_alaskas_final_round_table_before_its_first_choices_calls_nobody(self):
        # The review's probe: a final-round table placed first gave the
        # share of its own count, not the first choices'. Two November tables
        # giving one ticket two counts conclude nothing, in either order.
        p = page("AK_first_choice_majority")
        box = p["text"][p["text"].index("{{Election box begin"):]
        title = re.search(r"\|\s*title\s*=\s*([^\n|}]+)", box).group(1).strip()
        final = ("{{Election box begin\n|title = " + title + "\n}}\n"
                 "{{Election box winning candidate with party link\n| party = Democratic\n"
                 "| candidate = {{ubl|[[Jonathan Kreiss-Tomkins]]|[[Zac Johnson]]}}\n"
                 "| votes = 148,500\n| percentage = 55.00\n}}\n{{Election box candidate\n"
                 "| party = Republican\n| candidate = {{ubl|[[Bernadette Wilson]]|[[Mike Shower]]}}\n"
                 "| votes = 121,500\n| percentage = 45.00\n}}\n{{Election box total\n"
                 "| votes = 270,000\n}}\n{{Election box end}}\n")
        i = p["text"].index("{{Election box begin")
        out = read("G-AK-2026", dict(p, text=p["text"][:i] + final + p["text"][i:]), AK)
        self.assertIsNone(out["call"])
        self.assertIn("give Jonathan S.", out["held"])


class TestRoutesAndWords(unittest.TestCase):

    def test_an_entry_may_list_its_routes(self):
        entry = dict(CHECKED_AZ["G-AZ-2026"], route=["table", "infobox"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-AZ-2026": entry}, clear=True):
            for route in ("table", "infobox"):
                self.assertTrue(G.checked("G-AZ-2026", {"name": "Katie Hobbs", "route": route}))
            self.assertFalse(G.checked("G-AZ-2026", {"name": "Katie Hobbs", "route": "office"}))

    def test_a_record_not_read_for_days_is_stale_whatever_the_cache_says(self):
        cache = {"asOf": "2026-12-09", "races": {
            "G-TN-2026": {"result": "held", "held": "a page that refuses", "read": "2026-11-29"},
            "G-AZ-2026": {"result": "held", "held": "today's hold", "read": "2026-12-09"}}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            issues = validate.check_governor_results(cache, datetime.date(2026, 12, 9))
        stale = [i for i in issues if i.code == "governor-results-stale"]
        self.assertTrue(stale)
        self.assertEqual([d.split(":")[0] for d in stale[0].detail], ["G-TN-2026"])

    def test_a_race_a_run_did_not_try_keeps_its_unread_line(self):
        def refuse(title):
            raise OSError("HTTP 429")
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            G.save_cache(G.build(root, today=AFTER, people={"G-AZ-2026": AZ, "G-TN-2026": TN},
                                 fetch=refuse, log=lambda *_: None), root)
            cache = G.build(root, today=datetime.date(2026, 11, 30),
                            people={"G-AZ-2026": AZ, "G-TN-2026": TN},
                            fetch=lambda t: page("AZ_ubl_ticket"), only={"G-AZ-2026"},
                            log=lambda *_: None)
        self.assertIn("429", cache["unread"]["G-TN-2026"])
        self.assertNotIn("G-AZ-2026", cache["unread"])

    def test_a_kept_call_is_said_kept_and_a_route_change_said_so(self):
        keeps = TestWhatTheCacheKeeps()
        first = keeps.first()
        infobox = {"call": {"id": "G-AZ-2026:2", "name": "Katie Hobbs", "route": "infobox"},
                   "runoff": None, "held": None, "rows": [], "status": {"G-AZ-2026:2": "elected"},
                   "round": "general"}
        record = keeps.later(infobox, first)
        self.assertEqual(record["result"], G.CALLED)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            issues = validate.check_governor_results(
                {"asOf": "2026-11-30", "races": {"G-AZ-2026": dict(record, read="2026-11-30")}},
                datetime.date(2026, 11, 30))
        codes = {i.code: i for i in issues}
        self.assertNotIn("governor-call-unchecked", codes)
        self.assertEqual(codes["governor-call-kept"].level, "info")
        self.assertIn("the page decides the same now", codes["governor-call-kept"].detail[0])
        self.assertIn("Katie Hobbs (infobox", codes["governor-call-kept"].detail[0])
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        kept = keeps.later(quiet, first)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            issues = validate.check_governor_results(
                {"asOf": "2026-11-30", "races": {"G-AZ-2026": dict(kept, read="2026-11-30")}},
                datetime.date(2026, 11, 30))
        self.assertEqual({i.code: i.level for i in issues}.get("governor-call-kept"), "info")
        self.assertNotIn("governor-race-held", {i.code for i in issues})



# ------------------------------------------- what its third review found

class TestTheThirdReview(unittest.TestCase):

    def test_a_list_that_lost_a_name_holds_its_verdict_from_read_to_read(self):
        # The review's probe: renamed, the list held the race for one read,
        # and the next silent read wrote "uncalled", the verdict gone for good.
        order = TestTheListsOrder()
        renamed = [dict(p, name="Katherine Hobbs") if p["name"] == "Katie Hobbs" else p
                   for p in AZ]
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            first = order.first()
            d2 = G.conclude("G-AZ-2026", quiet, first, datetime.date(2026, 11, 30), people=renamed)
            d3 = G.conclude("G-AZ-2026", quiet, d2, datetime.date(2026, 12, 1), people=renamed)
            d4 = G.conclude("G-AZ-2026", quiet, d3, datetime.date(2026, 12, 2), people=AZ)
        self.assertEqual((d2["result"], d3["result"]), (G.HELD, G.HELD))
        self.assertEqual(d3["listChanged"]["since"], "2026-11-30")
        self.assertEqual(d3["listChanged"]["names"], ["Katie Hobbs"])
        self.assertEqual(d3["confirmed"]["call"]["name"], "Katie Hobbs")
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-12-01", "races": {"G-AZ-2026": d3}}, datetime.date(2026, 12, 1))}
        self.assertIn("governor-list-changed", codes)
        self.assertNotIn("governor-race-held", codes)
        # The list gives the name again, and the page decided nothing in
        # between: the checked verdict is shown again, said released.
        self.assertEqual((d4["result"], d4["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(d4["released"]["listChanged"], "2026-11-30")
        self.assertEqual(d4["keptFrom"], "2026-11-29")

    def test_a_set_aside_december_call_is_not_released_by_the_runoff_alone(self):
        rounds = TestARunoffAndItsRounds()
        nov = rounds.conclude(ga2022(), CHECKED_BOTH)
        dec = rounds.conclude(ga2022(), CHECKED_BOTH, today=datetime.date(2026, 12, 2),
                              previous=nov)
        walker = {"call": None, "runoff": None, "held": "a test's hold", "rows": [],
                  "round": "runoff",
                  "status": {"G-GA-2026:2": results.ELECTED, "G-GA-2026:1": results.DEFEATED}}
        behind = {"call": None, "held": None, "rows": [], "round": None,
                  "runoff": {"ids": ["G-GA-2026:1", "G-GA-2026:2"],
                             "names": ["Raphael Warnock", "Herschel Walker"], "date": "2026-12-01"},
                  "status": {"G-GA-2026:1": results.RUNOFF, "G-GA-2026:2": results.RUNOFF}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            aside = G.conclude("G-GA-2026", walker, dec, datetime.date(2026, 12, 3), people=GA2022)
            self.assertEqual(aside["result"], G.HELD)
            # The runoff alone, checked or not, says no more of December than
            # silence does: the hold is carried, nothing released.
            for read_out in (behind, dict(behind, runoff=None)):
                record = G.conclude("G-GA-2026", read_out, aside, datetime.date(2026, 12, 4),
                                    people=GA2022)
                self.assertEqual(record["result"], G.HELD)
                self.assertNotIn("released", record)
                self.assertEqual(record["contradicts"]["now"], ["Herschel Walker"])

    def test_a_commission_december_call_stands_over_its_first_round_shown_again(self):
        # The review's probe: the Commission's call carries no runoffNames,
        # and its certified first round shown again replaced the December
        # winner with the runoff, with no held line.
        first = {"call": None, "held": None, "rows": [], "status": {}, "round": None,
                 "runoff": {"ids": ["G-MP-2026:1", "G-MP-2026:2"],
                            "names": ['Blas Jonathan "BJ" Tenorio Attao',
                                      "Ralph Anthony Deleon Guerrero Torres"],
                            "date": "2026-11-20"}}
        december = {"call": {"id": "G-MP-2026:2", "name": "Ralph Anthony Deleon Guerrero Torres",
                             "route": "office", "round": "runoff", "votes": 6352,
                             "share": 0.531059, "of": 11961,
                             # read_one gives the Commission's December call
                             # the two its run-off page counts.
                             "runoffNames": ['Blas Jonathan "BJ" Tenorio Attao',
                                             "Ralph Anthony Deleon Guerrero Torres"]},
                    "runoff": None, "held": None, "rows": [], "status": {}, "round": "runoff"}
        office = {"url": G.CNMI_RESULTS, "by": G.CNMI_BY, "call": None, "runoff": None}
        # As a person records it: the runoff first, then its winner beside it.
        runoff_only = {"G-MP-2026": dict(CHECKED_MP["G-MP-2026"], name=None, route=None)}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, runoff_only, clear=True):
            nov = G.conclude("G-MP-2026", first, None, AFTER, office=office, people=MP)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            dec = G.conclude("G-MP-2026", december, nov, datetime.date(2026, 12, 5),
                             office=dict(office, call=december["call"]), people=MP)
            again = G.conclude("G-MP-2026", first, dec, datetime.date(2026, 12, 6),
                               office=office, people=MP)
            # With the winner recorded, the runoff is no verdict of its own:
            # a first read that shows only it waits for the page, said so.
            early = G.conclude("G-MP-2026", first, None, AFTER, office=office, people=MP)
        self.assertEqual(early["result"], G.HELD)
        self.assertIn("which no read of the Commission's page has decided", early["held"])
        self.assertEqual(nov["result"], G.RUNOFF)
        self.assertEqual(dec["result"], G.CALLED)
        self.assertEqual((again["result"], again["call"]["name"]),
                         (G.CALLED, "Ralph Anthony Deleon Guerrero Torres"))
        self.assertEqual(again["pageBehind"], "2026-12-06")
        self.assertIn("the Commission's page shows only the runoff", again["held"])

    def test_a_kept_runoff_keeps_no_unchecked_commission_call(self):
        # The review's probe: a kept runoff carried the Commission's unchecked
        # December call in office.call, under words about "the page".
        runoff_only = {"G-MP-2026": dict(CHECKED_MP["G-MP-2026"], name=None, route=None)}
        first = {"call": None, "held": None, "rows": [], "status": {}, "round": None,
                 "runoff": {"ids": ["G-MP-2026:1", "G-MP-2026:2"],
                            "names": ['Blas Jonathan "BJ" Tenorio Attao',
                                      "Ralph Anthony Deleon Guerrero Torres"],
                            "date": "2026-11-20"}}
        call = {"id": "G-MP-2026:2", "name": "Ralph Anthony Deleon Guerrero Torres",
                "route": "office", "round": "runoff"}
        december = {"call": call, "runoff": None, "held": None, "rows": [], "status": {},
                    "round": "runoff"}
        office = {"url": G.CNMI_RESULTS, "by": G.CNMI_BY, "call": None, "runoff": None}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, runoff_only, clear=True):
            nov = G.conclude("G-MP-2026", first, None, AFTER, office=office, people=MP)
            dec = G.conclude("G-MP-2026", december, nov, datetime.date(2026, 12, 5),
                             office=dict(office, call=call), people=MP)
            issues = validate.check_governor_results(
                {"asOf": "2026-12-05", "races": {"G-MP-2026": dec}}, datetime.date(2026, 12, 5))
        self.assertEqual((dec["result"], dec["keptFrom"]), (G.RUNOFF, "2026-11-29"))
        self.assertIsNone(dec["office"]["call"])
        # Never "decides the same": it names the December winner the check
        # does not cover yet (its fourth review, rule 19).
        self.assertIn("the Commission's page names Ralph Anthony Deleon Guerrero Torres the "
                      "December round's winner, which no check covers yet", dec["held"])
        self.assertNotIn("decides the same", dec["held"])
        past = [i for i in issues if i.code == "governor-runoff-past"]
        self.assertIn("read but not checked: the reader calls Ralph", past[0].detail[0])



# ------------------------------------------- what its fourth review found

class TestTheCheckIsTheVerdict(unittest.TestCase):
    """What is shown is the verdict the check records, on today's list, once a
    read has confirmed it; the last record supplies only that confirmation."""

    rounds = TestARunoffAndItsRounds

    def december(self, checked=CHECKED_BOTH):
        r = self.rounds()
        nov = r.conclude(ga2022(), CHECKED_RUNOFF)
        return r.conclude(ga2022(), checked, today=datetime.date(2026, 12, 2), previous=nov)

    behind = {"call": None, "held": None, "rows": [], "round": None,
              "runoff": {"ids": ["G-GA-2026:1", "G-GA-2026:2"],
                         "names": ["Raphael Warnock", "Herschel Walker"], "date": "2026-12-01"},
              "status": {"G-GA-2026:1": results.RUNOFF, "G-GA-2026:2": results.RUNOFF,
                         "G-GA-2026:3": results.DEFEATED}}

    def test_a_winner_renamed_in_the_list_and_the_entry_is_never_replaced_by_the_runoff(self):
        # The review's probe: the stored call kept the old name, the runoff
        # read passed its check, and the runoff replaced the December winner.
        dec = self.december()
        self.assertEqual(dec["result"], G.CALLED)
        renamed = [dict(p, name="Raphael G. Warnock") if p["name"] == "Raphael Warnock" else p
                   for p in GA2022]
        entry = dict(CHECKED_BOTH["G-GA-2026"], name="Raphael G. Warnock",
                     runoff=["Herschel Walker", "Raphael G. Warnock"])
        later = dict(self.behind, runoff=dict(self.behind["runoff"],
                                              names=["Raphael G. Warnock", "Herschel Walker"]))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            record = G.conclude("G-GA-2026", later, dec, datetime.date(2026, 12, 3),
                                people=renamed)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("runoff", record)
        self.assertNotIn("status", record)
        self.assertIn("decided Raphael Warnock (December round, over Herschel Walker and "
                      "Raphael Warnock) under names the race's list no longer gives", record["held"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-12-03", "races": {"G-GA-2026": record}}, datetime.date(2026, 12, 3))}
        self.assertIn("governor-check-unconfirmed", codes)
        self.assertNotIn("governor-race-held", codes)
        self.assertNotIn("stale-governor-check", codes)
        # The page confirming the corrected name shows it again.
        call = dict(dec["call"], name="Raphael G. Warnock",
                    runoffNames=["Raphael G. Warnock", "Herschel Walker"])
        confirmed = {"call": call, "runoff": None, "held": None, "rows": [], "round": "runoff",
                     "status": {"G-GA-2026:1": results.ELECTED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            again = G.conclude("G-GA-2026", confirmed, record, datetime.date(2026, 12, 4),
                               people=renamed)
        self.assertEqual((again["result"], again["call"]["name"]), (G.CALLED, "Raphael G. Warnock"))

    def test_a_december_winner_the_check_does_not_name_contradicts_a_checked_runoff(self):
        # The review's probe: a page calling Walker the December winner, the
        # entry naming Warnock, read as "the page decides the same now".
        nov = self.rounds().conclude(ga2022(), CHECKED_RUNOFF)
        walker = {"call": {"id": "G-GA-2026:2", "name": "Herschel Walker", "route": "table",
                           "round": "runoff"}, "runoff": None, "held": None, "rows": [],
                  "round": "runoff",
                  "status": {"G-GA-2026:2": results.ELECTED, "G-GA-2026:1": results.DEFEATED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            record = G.conclude("G-GA-2026", walker, nov, datetime.date(2026, 12, 2), people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertEqual(record["contradicts"]["now"], ["Herschel Walker"])
        self.assertNotIn("decides the same", record["held"])

    def test_a_loser_renamed_on_the_list_alone_holds_on_the_list_never_a_contradiction(self):
        dec = self.december()
        renamed = [dict(p, name="Herschel J. Walker") if p["name"] == "Herschel Walker" else p
                   for p in GA2022]
        later = dict(self.behind, runoff=dict(self.behind["runoff"],
                                              names=["Raphael Warnock", "Herschel J. Walker"]))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            record = G.conclude("G-GA-2026", later, dec, datetime.date(2026, 12, 3), people=renamed)
        self.assertEqual(record["result"], G.HELD)
        self.assertEqual(record["listChanged"]["names"], ["Herschel Walker"])
        self.assertNotIn("contradicts", record)

    def test_a_set_aside_whose_check_is_withdrawn_is_not_carried(self):
        dec = self.december()
        walker = {"call": None, "runoff": None, "held": "a test's hold", "rows": [],
                  "round": "runoff",
                  "status": {"G-GA-2026:2": results.ELECTED, "G-GA-2026:1": results.DEFEATED}}
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            aside = G.conclude("G-GA-2026", walker, dec, datetime.date(2026, 12, 3), people=GA2022)
        self.assertEqual(aside["contradicts"]["nowRound"], "runoff")
        for withdrawn in ({}, {"G-GA-2026": dict(CHECKED_BOTH["G-GA-2026"], against=[
                dict(RUNOFF_OFFICE, kind="compilation")])}):
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, withdrawn, clear=True):
                record = G.conclude("G-GA-2026", quiet, aside, datetime.date(2026, 12, 4),
                                    people=GA2022)
            self.assertNotIn("contradicts", record, withdrawn)
            self.assertNotEqual(record["result"], G.CALLED)

    def test_a_carried_set_aside_keeps_its_own_day_and_is_listed_once(self):
        dec = self.december()
        walker = {"call": None, "runoff": None, "held": "a test's hold", "rows": [],
                  "round": "runoff",
                  "status": {"G-GA-2026:2": results.ELECTED, "G-GA-2026:1": results.DEFEATED}}
        quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
        renamed = [dict(p, name="Raphael G. Warnock") if p["name"] == "Raphael Warnock" else p
                   for p in GA2022]
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            aside = G.conclude("G-GA-2026", walker, dec, datetime.date(2026, 12, 3), people=GA2022)
            listed = G.conclude("G-GA-2026", quiet, aside, datetime.date(2026, 12, 4),
                                people=renamed)
            issues = validate.check_governor_results(
                {"asOf": "2026-12-04", "races": {"G-GA-2026": listed}}, datetime.date(2026, 12, 4))
            back = G.conclude("G-GA-2026", quiet, listed, datetime.date(2026, 12, 5), people=GA2022)
        codes = {i.code: i for i in issues}
        self.assertIn("governor-list-changed", codes)
        self.assertNotIn("governor-call-contradicted", codes)
        self.assertIn("set aside since 2026-12-03", codes["governor-list-changed"].detail[0])
        self.assertEqual(back["result"], G.HELD)
        self.assertEqual(back["contradicts"]["since"], "2026-12-03")
        self.assertIn("Herschel Walker (December round)", back["held"])

    def test_an_unread_commission_page_is_said_unread(self):
        runoff = {"G-MP-2026": dict(CHECKED_MP["G-MP-2026"], name=None, route=None)}
        first = {"call": None, "held": None, "rows": [], "status": {}, "round": None,
                 "runoff": {"ids": ["G-MP-2026:1", "G-MP-2026:2"],
                            "names": ['Blas Jonathan "BJ" Tenorio Attao',
                                      "Ralph Anthony Deleon Guerrero Torres"],
                            "date": "2026-11-20"}}
        office = {"url": G.CNMI_RESULTS, "by": G.CNMI_BY, "call": None, "runoff": None}

        def refuse(url):
            raise OSError("HTTP Error 403: Forbidden")
        # Its eighth review: an unread Commission page is the race unread, its
        # last read standing - never a read of that day, which moved asOf and
        # re-dated a read nobody made.
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, runoff, clear=True):
                nov = G.conclude("G-MP-2026", first, None, AFTER, office=office, people=MP)
                G.save_cache({"asOf": AFTER.isoformat(), "races": {"G-MP-2026": nov},
                              "unread": {}}, root)
                cache = G.build(root, today=datetime.date(2026, 11, 30), people={"G-MP-2026": MP},
                                fetch=lambda t: page("MP_election_table"), fetch_office=refuse,
                                log=lambda *_: None)
        record = cache["races"]["G-MP-2026"]
        self.assertEqual(record["result"], G.RUNOFF)
        self.assertEqual(record["read"], AFTER.isoformat())
        self.assertEqual(cache["asOf"], AFTER.isoformat())
        self.assertTrue(cache["unread"]["G-MP-2026"].startswith(
            "the Commission's page could not be read"))
        self.assertIn("this run did not read the Commission's page", record["held"])
        self.assertNotIn("decides nothing", record["held"])


class TestEveryVoteFourthReview(unittest.TestCase):

    def test_a_total_that_is_the_named_rows_sum_counts_no_declared_write_in(self):
        p = page("VT_majority")
        text = _drop(p["text"], "{{Election box write-in with party link")
        text = text.replace("| votes = 309,055", "| votes = 308,657")
        declared = VT + [{"id": "G-VT-2026:6", "name": "Jane Writein",
                          "key": G._key("Jane Writein"), "mate": None, "forms": [],
                          "party": None, "writeIn": True}]
        out = read("G-VT-2026", dict(p, text=text), declared)
        self.assertIsNone(out["call"])
        self.assertIn("Total is its named rows' sum, and the list declares write-in candidates "
                      "(Jane Writein) whose votes no line counts", out["held"])
        # No write-in declared: the sum is every vote the list allows for.
        self.assertEqual(read("G-VT-2026", dict(p, text=text), VT)["call"]["name"], "Phil Scott")
        # A Total above the named rows counts the others.
        above = text.replace("| votes = 308,657", "| votes = 309,055")
        self.assertEqual(read("G-VT-2026", dict(p, text=above), declared)["call"]["name"],
                         "Phil Scott")

    def test_a_write_in_row_named_for_a_person_is_a_write_in_line(self):
        p = page("GA_majority_marked")
        text = _drop(_drop(p["text"], "{{Election box write-in"), "{{Election box total")
        text = text.replace("{{Election box end}}", "{{Election box candidate\n"
                            "| party = Independent politician\n"
                            "| candidate = David C. Byrne (write-in)\n| votes = 810\n}}\n"
                            "{{Election box end}}", 1)
        out = read("G-GA-2026", dict(p, text=text), GA)
        self.assertEqual(out["call"]["name"], "Keisha Lance Bottoms", out["held"])
        # A write-in the list does not declare: the cell's "(write-in)" alone
        # makes it the write-in line.
        stranger = text.replace("David C. Byrne (write-in)", "John Smith (write-in)")
        out = read("G-GA-2026", dict(p, text=stranger), GA)
        self.assertEqual(out["call"]["name"], "Keisha Lance Bottoms", out["held"])

    def test_a_december_call_stands_on_the_runoff_table(self):
        # The review's probe: a whole runoff table, held for a November
        # table missing a row.
        # Oliver's November row given a name the reader ties to nobody.
        p = ga2022(subs=[("candidate=[[Chase Oliver]]|votes=81", "candidate=[[Jane Doe]]|votes=81")])
        november = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 11, 29))
        self.assertIsNone(november["runoff"])
        self.assertIn("gives no row the reader ties to Chase Oliver", november["held"])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertEqual((out["call"]["name"], out["call"]["round"]), ("Raphael Warnock", "runoff"))

    def test_a_runoff_table_titled_by_itself_is_read(self):
        p = ga2022(subs=[("2026 Georgia gubernatorial runoff election", "Runoff results")])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertEqual(out["call"]["name"], "Raphael Warnock")

    def test_another_offices_table_is_never_this_races(self):
        p = page("VT_majority")
        box = _vt_box(p)
        lieutenant = (box.replace("2026 Vermont gubernatorial election",
                                  "2026 Vermont lieutenant gubernatorial election")
                      .replace("[[Phil Scott]] (incumbent)", "[[John S. Rodgers]]"))
        out = read("G-VT-2026", dict(p, text=p["text"].replace(box, box + "\n" + lieutenant)), VT)
        self.assertEqual(out["call"]["name"], "Phil Scott", out["held"])



# ------------------------------------------- what its fifth review found

class TestTheFifthReview(unittest.TestCase):

    def first(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            return G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)

    quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
    biggs = {"call": None, "runoff": None, "held": "a test's hold", "rows": [], "round": "general",
             "status": {"G-AZ-2026:1": results.ELECTED}}

    def test_a_december_winner_is_confirmed_only_by_the_runoff_the_check_names(self):
        rounds = TestARunoffAndItsRounds()
        nov = rounds.conclude(ga2022(), CHECKED_RUNOFF)
        dec = rounds.conclude(ga2022(), CHECKED_BOTH, today=datetime.date(2026, 12, 2),
                              previous=nov)
        self.assertEqual(dec["result"], G.CALLED)
        # The person records Oliver as the runoff's other: the read of
        # Warnock beating Walker confirms no such check.
        oliver = {"G-GA-2026": dict(CHECKED_BOTH["G-GA-2026"],
                                    runoff=["Chase Oliver", "Raphael Warnock"])}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, oliver, clear=True):
            record = G.conclude("G-GA-2026", self.quiet, dec, datetime.date(2026, 12, 3),
                                people=GA2022)
        # The page's latest word is Warnock over Walker; the check is
        # Warnock over Oliver: another verdict, set aside, nothing shown.
        self.assertEqual(record["result"], G.HELD)
        self.assertEqual(record["contradicts"]["nowPair"], ["Herschel Walker", "Raphael Warnock"])
        self.assertNotIn("call", record)

    def test_a_primary_runoff_titled_by_itself_is_never_the_general_runoff(self):
        # The review's probe: a Republican primary runoff "Runoff results"
        # table read as the general runoff lost both rounds.
        primary = ("{{Election box begin\n|title = Runoff results\n}}\n"
                   "{{Election box winning candidate with party link\n"
                   "| party = Republican Party (United States)\n"
                   "| candidate = [[Herschel Walker]]\n| votes = 400,000\n| percentage = 55.00\n}}\n"
                   "{{Election box candidate with party link\n"
                   "| party = Republican Party (United States)\n"
                   "| candidate = [[Gary Black]]\n| votes = 327,273\n| percentage = 45.00\n}}\n"
                   "{{Election box end}}\n")
        # Beside the governor-titled runoff, and with the general runoff
        # titled by itself too (then only the table whose every row is a
        # ticket on the list is the general runoff).
        cases = [(day, check, subs) for day, check in ((datetime.date(2026, 11, 29), "runoff"),
                                                         (datetime.date(2026, 12, 2), "call"))
                 for subs in ((), (("2026 Georgia gubernatorial runoff election",
                                    "Runoff results"),))]
        for day, check, subs in cases:
            p = ga2022(subs=subs)
            i = p["text"].index("{{Election box begin")
            p["text"] = p["text"][:i] + primary + p["text"][i:]
            out = read("G-GA-2026", p, GA2022, today=day)
            if check == "runoff":
                self.assertEqual(sorted(out["runoff"]["names"]),
                                 ["Herschel Walker", "Raphael Warnock"], out["held"])
            else:
                self.assertEqual(out["call"]["name"], "Raphael Warnock", out["held"])

    def test_a_self_titled_copy_gives_way_to_the_governor_titled_runoff(self):
        # An editor's stale copy of the runoff, its rows all tickets on the
        # list but its counts and its mark not the race's: only the table
        # titled as the governor's runoff is read.
        stale = ("{{Election box begin\n|title = Runoff results\n}}\n"
                 "{{Election box winning candidate with party link\n"
                 "| party = Republican Party (United States)\n"
                 "| candidate = [[Herschel Walker]]\n| votes = 1,900,000\n| percentage = 52.00\n}}\n"
                 "{{Election box candidate with party link\n"
                 "| party = Democratic Party (United States)\n"
                 "| candidate = [[Raphael Warnock]]\n| votes = 1,753,846\n| percentage = 48.00\n}}\n"
                 "{{Election box end}}\n")
        p = ga2022()
        i = p["text"].index("{{Election box begin")
        p["text"] = p["text"][:i] + stale + p["text"][i:]
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertEqual(out["call"]["name"], "Raphael Warnock", out["held"])

    def test_a_withdrawn_check_leaves_no_confirmation_to_come_back_to(self):
        first = self.first()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            gone = G.conclude("G-AZ-2026", self.quiet, first, datetime.date(2026, 11, 30),
                              people=AZ)
        self.assertNotIn("confirmed", gone)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            back = G.conclude("G-AZ-2026", self.quiet, gone, datetime.date(2026, 12, 1), people=AZ)
        self.assertEqual(back["result"], G.HELD)
        self.assertIn("awaitingPage", back)

    def test_after_a_list_hold_the_verdict_waits_for_a_read_deciding_it(self):
        # Its sixth review: weighed by today's names, a list renaming the
        # checked winner read the page's own winner as someone else. The hold
        # weighs nothing; once the list gives the name again the verdict is
        # shown only after a read decides it, so nothing decided meanwhile is
        # passed over.
        first = self.first()
        renamed = [dict(p, name="Katherine Hobbs") if p["name"] == "Katie Hobbs" else p
                   for p in AZ]
        hobbs = {"call": None, "runoff": None, "held": "a test's hold", "rows": [],
                 "round": "general", "status": {"G-AZ-2026:2": results.ELECTED}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            held = G.conclude("G-AZ-2026", self.biggs, first, datetime.date(2026, 11, 30),
                              people=renamed)
            back = G.conclude("G-AZ-2026", self.quiet, held, datetime.date(2026, 12, 1), people=AZ)
            still = G.conclude("G-AZ-2026", self.quiet, back, datetime.date(2026, 12, 2), people=AZ)
            agreed = G.conclude("G-AZ-2026", hobbs, still, datetime.date(2026, 12, 3), people=AZ)
            other = G.conclude("G-AZ-2026", self.biggs, still, datetime.date(2026, 12, 3), people=AZ)
        self.assertEqual(held["listChanged"]["names"], ["Katie Hobbs"])
        for record in (back, still):
            self.assertEqual(record["result"], G.HELD)
            self.assertEqual(record["contradicts"]["now"], ["Andy Biggs"])
            self.assertNotIn("call", record)
        self.assertEqual((agreed["result"], agreed["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(agreed["released"]["setAside"], "2026-11-30")
        self.assertEqual(other["result"], G.HELD)
        self.assertEqual(other["contradicts"]["now"], ["Andy Biggs"])

    def test_a_set_aside_is_of_the_check_it_was_found_against(self):
        # Its sixth review: released on names alone, a set-aside over another
        # round was said settled. A person changing the check drops it, and
        # the race is weighed afresh against the new check.
        first = self.first()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            aside = G.conclude("G-AZ-2026", self.biggs, first, datetime.date(2026, 11, 30),
                               people=AZ)
        self.assertIn("contradicts", aside)
        changed = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Andy Biggs")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, changed, clear=True):
            record = G.conclude("G-AZ-2026", self.quiet, aside, datetime.date(2026, 12, 1),
                                people=AZ)
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-12-01", "races": {"G-AZ-2026": record}}, datetime.date(2026, 12, 1))}
            biggs = {"call": {"id": "G-AZ-2026:1", "name": "Andy Biggs", "route": "table",
                              "round": "general"}, "runoff": None, "held": None, "rows": [],
                     "round": "general", "status": {"G-AZ-2026:1": results.ELECTED}}
            shown = G.conclude("G-AZ-2026", biggs, record, datetime.date(2026, 12, 2), people=AZ)
        self.assertNotIn("contradicts", record)
        self.assertNotIn("governor-call-contradicted", codes)
        # Nothing shown until a read of the page confirms the new check...
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("awaitingPage", record)
        # ...and a read that does shows it.
        self.assertEqual((shown["result"], shown["call"]["name"]), (G.CALLED, "Andy Biggs"))

    def test_an_entry_naming_someone_the_list_never_printed_is_the_entrys_to_fix(self):
        typo = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Katy Hobbs")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, typo, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            record = G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-11-29", "races": {"G-AZ-2026": record}}, AFTER)}
        self.assertEqual(record["entryUnlisted"]["names"], ["Katy Hobbs"])
        self.assertNotIn("listChanged", record)
        self.assertIn("does not print Katy Hobbs once (the entry may misspell the name)",
                      record["held"])
        self.assertIn("governor-check-unlisted", codes)
        self.assertNotIn("governor-list-changed", codes)

    def test_an_unread_commission_page_is_said_once(self):
        runoff = {"G-MP-2026": dict(CHECKED_MP["G-MP-2026"], name=None, route=None)}
        first = {"call": None, "held": None, "rows": [], "status": {}, "round": None,
                 "runoff": {"ids": ["G-MP-2026:1", "G-MP-2026:2"],
                            "names": ['Blas Jonathan "BJ" Tenorio Attao',
                                      "Ralph Anthony Deleon Guerrero Torres"],
                            "date": "2026-11-20"}}
        office = {"url": G.CNMI_RESULTS, "by": G.CNMI_BY, "call": None, "runoff": None}

        def refuse(url):
            raise OSError("refused")
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, runoff, clear=True):
                nov = G.conclude("G-MP-2026", first, None, AFTER, office=office, people=MP)
                G.save_cache({"asOf": AFTER.isoformat(), "races": {"G-MP-2026": nov},
                              "unread": {}}, root)
                cache = G.build(root, today=datetime.date(2026, 11, 30), people={"G-MP-2026": MP},
                                fetch=lambda t: page("MP_election_table"), fetch_office=refuse,
                                log=lambda *_: None)
        said = cache["races"]["G-MP-2026"]["held"] + " " + cache["unread"]["G-MP-2026"]
        self.assertEqual(said.count("could not be read"), 1, said)



# ------------------------------------------- what its sixth review found

class TestTheSixthReview(unittest.TestCase):

    quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}

    def december(self):
        rounds = TestARunoffAndItsRounds()
        nov = rounds.conclude(ga2022(), CHECKED_RUNOFF)
        return rounds.conclude(ga2022(), CHECKED_BOTH, today=datetime.date(2026, 12, 2),
                               previous=nov)

    def test_a_fresh_december_call_over_another_pair_is_no_check_of_it(self):
        # Its sixth review: the pair rule held only for kept confirmations, so
        # a first read of Warnock beating Walker confirmed a check of Warnock
        # beating Oliver.
        oliver = {"G-GA-2026": dict(CHECKED_BOTH["G-GA-2026"],
                                    runoff=["Chase Oliver", "Raphael Warnock"])}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, oliver, clear=True):
            out = read("G-GA-2026", ga2022(), GA2022, today=datetime.date(2026, 12, 2))
            self.assertIn("the check recorded is of a December round between Chase Oliver "
                          "and Raphael Warnock", G.unchecked_why("G-GA-2026", out["call"]))
            record = G.conclude("G-GA-2026", out, None, datetime.date(2026, 12, 2), people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("confirmed", record)
        # Beside a confirmation of the check's own pair, it contradicts it.
        dec = self.december()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            other = dict(out, call=dict(out["call"], runoffNames=["Chase Oliver",
                                                                  "Raphael Warnock"]))
            record = G.conclude("G-GA-2026", other, dec, datetime.date(2026, 12, 3), people=GA2022)
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("contradicts", record)

    def test_a_withdrawn_check_is_not_shown_while_its_page_is_unread(self):
        def refuse(title):
            raise OSError("HTTP 429")
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
                G.save_cache(G.build(root, today=AFTER, people={"G-AZ-2026": AZ},
                                     fetch=lambda t: page("AZ_ubl_ticket"), log=lambda *_: None),
                             root)
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
                cache = G.build(root, today=datetime.date(2026, 11, 30), people={"G-AZ-2026": AZ},
                                fetch=refuse, log=lambda *_: None)
        record = cache["races"]["G-AZ-2026"]
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("status", record)
        # Said as a read of it says, an unchecked call (its eighth review).
        self.assertTrue(record["held"].startswith("not checked: the reader calls Katie Hobbs"),
                        record["held"])
        # A record shown with no check behind it (a hand edit) is named.
        shown = {"asOf": "2026-11-30", "races": {"G-AZ-2026": {
            "result": "called", "read": "2026-11-30", "call": {"name": "Katie Hobbs"}}}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            codes = {i.code for i in validate.check_governor_results(
                shown, datetime.date(2026, 11, 30))}
        self.assertIn("governor-shown-unchecked", codes)

    def test_an_entry_unlisted_beside_a_set_aside_is_listed_once_with_both(self):
        record = {"result": "held", "read": "2026-11-30",
                  "held": "the check records Kati Hobbs's November win, and the race's list does "
                          "not print Kati Hobbs once (the entry may misspell the name)",
                  "entryUnlisted": {"names": ["Kati Hobbs"], "since": "2026-11-30"},
                  "contradicts": {"was": ["Katie Hobbs"], "now": ["Andy Biggs"],
                                  "since": "2026-11-29"}}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            issues = validate.check_governor_results(
                {"asOf": "2026-11-30", "races": {"G-AZ-2026": record}}, datetime.date(2026, 11, 30))
        codes = {i.code: i for i in issues}
        self.assertNotIn("governor-call-contradicted", codes)
        self.assertIn("set aside since 2026-11-29", codes["governor-check-unlisted"].detail[0])

    def test_a_write_in_row_does_not_disqualify_a_self_titled_runoff_and_a_declined_table_is_noted(self):
        p = ga2022(subs=[("2026 Georgia gubernatorial runoff election", "Runoff results")])
        box_end = p["text"].rindex("{{Election box end}}")
        with_write_in = (p["text"][:box_end] + "{{Election box candidate\n| party = Write-in\n"
                         "| candidate = Kandiss Taylor (write-in)\n| votes = 512\n}}\n"
                         + p["text"][box_end:])
        out = read("G-GA-2026", dict(p, text=with_write_in), GA2022, today=datetime.date(2026, 12, 2))
        # Its seventh review: admitted, a write-in's row held the December
        # round under words about the November share. A general runoff is
        # of the November count's two (rule 63): the table is declined, said.
        self.assertTrue(any("Kandiss Taylor in it is no ticket on the list" in n
                            for n in out["notes"]))
        stranger = (p["text"][:box_end] + "{{Election box candidate\n| party = Independent\n"
                    "| candidate = Jane Doe\n| votes = 512\n}}\n" + p["text"][box_end:])
        out = read("G-GA-2026", dict(p, text=stranger), GA2022, today=datetime.date(2026, 12, 2))
        self.assertTrue(any("Jane Doe in it is no ticket on the list" in n for n in out["notes"]))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            record = G.conclude("G-GA-2026", out, None, datetime.date(2026, 12, 2), people=GA2022)
        self.assertTrue(any("is not read as the general runoff" in n for n in record["notes"]))

    def test_a_changed_pair_is_said_as_a_pair(self):
        dec = self.december()
        corrected = [dict(p, name="Herschel J. Walker") if p["name"] == "Herschel Walker" else p
                     for p in GA2022]
        entry = dict(CHECKED_BOTH["G-GA-2026"], runoff=["Herschel J. Walker", "Raphael Warnock"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {"G-GA-2026": entry}, clear=True):
            record = G.conclude("G-GA-2026", self.quiet, dec, datetime.date(2026, 12, 3),
                                people=corrected)
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("decided Raphael Warnock (December round, over Herschel Walker and "
                      "Raphael Warnock) under names the race's list no longer gives", record["held"])
        self.assertIn("Herschel J. Walker", record["held"])



# ------------------------------------------- what its seventh review found

class TestTheSeventhReview(unittest.TestCase):

    quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
    biggs = {"call": None, "runoff": None, "held": "a test's hold", "rows": [], "round": "general",
             "status": {"G-AZ-2026:1": results.ELECTED}}

    def first(self):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            return G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)

    def test_a_check_changed_while_its_page_is_unread_is_never_shown_on_the_old_word(self):
        def refuse(title):
            raise OSError("HTTP 429")
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
                G.save_cache(G.build(root, today=AFTER, people={"G-AZ-2026": AZ},
                                     fetch=lambda t: page("AZ_ubl_ticket"), log=lambda *_: None),
                             root)
            changed = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Andy Biggs")}
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, changed, clear=True):
                cache = G.build(root, today=datetime.date(2026, 11, 30), people={"G-AZ-2026": AZ},
                                fetch=refuse, log=lambda *_: None)
        record = cache["races"]["G-AZ-2026"]
        self.assertEqual(record["result"], G.HELD)
        self.assertNotIn("call", record)
        self.assertNotIn("status", record)
        # The page's last word was Hobbs: against a check of Biggs it is
        # another verdict, said with its day.
        self.assertEqual(record["contradicts"]["now"], ["Katie Hobbs"])

    def test_a_check_changed_and_changed_back_keeps_the_pages_latest_word(self):
        first = self.first()
        hourihan = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Teri Ann Hourihan")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            aside = G.conclude("G-AZ-2026", self.biggs, first, datetime.date(2026, 11, 30),
                               people=AZ)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, hourihan, clear=True):
            other = G.conclude("G-AZ-2026", self.quiet, aside, datetime.date(2026, 12, 1), people=AZ)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            back = G.conclude("G-AZ-2026", self.quiet, other, datetime.date(2026, 12, 2), people=AZ)
        self.assertEqual(back["result"], G.HELD)
        self.assertEqual(back["contradicts"]["now"], ["Andy Biggs"])
        self.assertNotIn("call", back)

    def test_a_contradiction_read_while_the_entry_is_mistyped_is_not_passed_over(self):
        first = self.first()
        typo = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Katy Hobbs")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, typo, clear=True):
            held = G.conclude("G-AZ-2026", self.biggs, first, datetime.date(2026, 11, 30),
                              people=AZ)
        self.assertIn("entryUnlisted", held)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            fixed = G.conclude("G-AZ-2026", self.quiet, held, datetime.date(2026, 12, 1), people=AZ)
        self.assertEqual(fixed["result"], G.HELD)
        self.assertEqual(fixed["contradicts"]["now"], ["Andy Biggs"])

    def test_a_december_mark_the_reader_does_not_read_is_said_as_one(self):
        # A write-in's row in the governor-titled runoff table: rule 63 reads
        # no general runoff of it, and the hold said the December winner's
        # November share.
        p = ga2022()
        box_end = p["text"].rindex("{{Election box end}}")
        p["text"] = (p["text"][:box_end] + "{{Election box candidate\
| party = Write-in\
"
                     "| candidate = Kandiss Taylor (write-in)\
| votes = 512\
}}\
"
                     + p["text"][box_end:])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertIsNone(out["call"])
        self.assertIn("marks Raphael Warnock in a December round table that rule 63 does not "
                      "read as the general runoff", out["held"])
        self.assertNotIn("November table counts", out["held"])

    def test_a_total_below_its_named_rows_is_said_so(self):
        p = page("VT_majority")
        text = _drop(p["text"], "{{Election box write-in with party link")
        text = text.replace("| votes = 309,055", "| votes = 300,000")
        out = read("G-VT-2026", dict(p, text=text), VT)
        self.assertIsNone(out["call"])
        self.assertIn("Total is less than its named rows' sum", out["held"])


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------- what its mutation pass found

class TestWhatConfirmsACheck(unittest.TestCase):
    """A confirmation is asked of the check as it stands whenever the record
    is presented, read or not; the page's latest word confirms it where it
    can; and a held line gives the one reason each read falls short."""

    quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}
    hobbs = {"call": None, "runoff": None, "held": "a test's hold", "rows": [], "round": "general",
             "status": {"G-AZ-2026:2": results.ELECTED}}
    biggs = {"call": None, "runoff": None, "held": "a test's hold", "rows": [], "round": "general",
             "status": {"G-AZ-2026:1": results.ELECTED}}

    def first(self, checked=CHECKED_AZ):
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked, clear=True):
            out = read("G-AZ-2026", page("AZ_ubl_ticket"), AZ)
            return G.conclude("G-AZ-2026", out, None, AFTER, people=AZ)

    def test_a_route_the_check_drops_confirms_nothing(self):
        first = self.first()
        self.assertEqual((first["result"], first["call"]["route"]), (G.CALLED, "table"))
        infobox = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], route="infobox")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, infobox, clear=True):
            later = G.conclude("G-AZ-2026", self.quiet, first, datetime.date(2026, 11, 30),
                               people=AZ)
            unread = G.represent("G-AZ-2026", first, AZ, datetime.date(2026, 11, 30))
            # A later read decides the same by its statuses alone: both reads
            # are said, each with the one reason it falls short.
            status = G.conclude("G-AZ-2026", self.hobbs, first, datetime.date(2026, 11, 30),
                                people=AZ)
        for record in (later, unread):
            self.assertEqual(record["result"], G.HELD)
            self.assertNotIn("call", record)
            self.assertIn("which the page decided on 2026-11-29 by the table route, where the "
                          "check lists infobox: shown once a read confirms it", record["held"])
        self.assertEqual(status["result"], G.HELD)
        self.assertIn("which the page decided on 2026-11-30 only by a read whose own gates held; "
                      "the read of 2026-11-29 confirmed it by the table route, where the check "
                      "lists infobox: shown once a read confirms it", status["held"])

    def test_a_withdrawn_check_restored_waits_for_a_read_that_confirms_it(self):
        first = self.first()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            withdrawn = G.conclude("G-AZ-2026", self.hobbs, first, datetime.date(2026, 11, 30),
                                   people=AZ)
        self.assertNotIn("call", withdrawn)
        self.assertNotIn("confirmed", withdrawn)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            restored = G.conclude("G-AZ-2026", self.quiet, withdrawn, datetime.date(2026, 12, 1),
                                  people=AZ)
            unread = G.represent("G-AZ-2026", withdrawn, AZ, datetime.date(2026, 12, 1))
        for record in (restored, unread):
            self.assertEqual(record["result"], G.HELD)
            self.assertNotIn("call", record)
            self.assertIn("which the page decided on 2026-11-30 only by a read whose own gates "
                          "held: shown once a read confirms it", record["held"])

    def test_the_pages_latest_word_confirms_a_check_corrected_to_it(self):
        # The check named someone else as the page was read: corrected, the
        # page's gated word confirms it, said kept, never "its own gates held"
        # (the race weighed afresh, rule 107).
        aside = self.first(checked={"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Andy Biggs")})
        self.assertEqual(aside["result"], G.HELD)
        self.assertEqual(aside["contradicts"]["now"], ["Katie Hobbs"])
        self.assertNotIn("confirmed", aside)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            corrected = G.conclude("G-AZ-2026", self.quiet, aside, datetime.date(2026, 11, 30),
                                   people=AZ)
            unread = G.represent("G-AZ-2026", aside, AZ, datetime.date(2026, 11, 30))
        for record in (corrected, unread):
            self.assertEqual((record["result"], record["call"]["name"]), (G.CALLED, "Katie Hobbs"))
            self.assertEqual(record["call"]["route"], "table")
            self.assertEqual(record["keptFrom"], "2026-11-29")
            self.assertEqual(record["released"]["setAside"], "2026-11-29")

    def test_a_word_read_while_no_check_stood_waits_for_a_read_made_under_one(self):
        # Its fifth review: a check recorded or restored waits for a read
        # made under it. Said as what it is - never "its own gates held".
        before = self.first(checked={})
        self.assertEqual(before["result"], G.HELD)
        self.assertNotIn("call", before)
        self.assertEqual(before["decided"]["noCheck"], "2026-11-29")
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            recorded = G.represent("G-AZ-2026", before, AZ, datetime.date(2026, 11, 30))
            again = G.conclude("G-AZ-2026", read("G-AZ-2026", page("AZ_ubl_ticket"), AZ),
                               recorded, datetime.date(2026, 12, 1), people=AZ)
        self.assertEqual(recorded["result"], G.HELD)
        self.assertNotIn("call", recorded)
        self.assertIn("which the page decided on 2026-11-29 while no check of the race stood: "
                      "shown once a read confirms it", recorded["held"])
        self.assertEqual((again["result"], again["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertNotIn("keptFrom", again)

    def test_a_check_withdrawn_and_restored_says_when_no_check_stood(self):
        first = self.first()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
            gone = G.conclude("G-AZ-2026", self.quiet, first, datetime.date(2026, 11, 30),
                              people=AZ)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            back = G.represent("G-AZ-2026", gone, AZ, datetime.date(2026, 12, 1))
        self.assertEqual(back["result"], G.HELD)
        self.assertIn("which the page decided on 2026-11-29; from 2026-11-30 no check of the "
                      "race stood: shown once a read confirms it", back["held"])

    def test_a_kept_confirmation_stands_beside_a_later_word_its_gates_held(self):
        first = self.first()
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            later = G.conclude("G-AZ-2026", self.hobbs, first, datetime.date(2026, 11, 30),
                               people=AZ)
        self.assertEqual((later["result"], later["call"]["name"]), (G.CALLED, "Katie Hobbs"))
        self.assertEqual(later["keptFrom"], "2026-11-29")

    def test_a_confirmation_of_another_verdict_is_said_so(self):
        first = self.first()
        biggs = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], name="Andy Biggs")}
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, biggs, clear=True):
            record = G.conclude("G-AZ-2026", self.biggs, first, datetime.date(2026, 11, 30),
                                people=AZ)
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("which the page decided on 2026-11-30 only by a read whose own gates held; "
                      "the read of 2026-11-29 confirmed Katie Hobbs (general round), which is not "
                      "the check's verdict as it stands: shown once a read confirms it",
                      record["held"])


# ------------------------------------------- what its eighth review found

def _refuse(title):
    raise OSError("HTTP 429")


class TestTheEighthReview(unittest.TestCase):
    """Each check made by undoing it."""

    quiet = {"call": None, "runoff": None, "held": None, "rows": [], "status": {}}

    @staticmethod
    def ids(people):
        return {p["name"]: p["id"] for p in people}

    def two_days(self, people, fetch, checked, today=datetime.date(2026, 11, 30), first=None):
        """A race read on AFTER and not read the next day; the first cache
        and the second, and validate's codes of the second."""
        rid = people[0]["id"].split(":")[0]
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, checked, clear=True):
                was = G.build(root, today=AFTER, people={rid: first or people}, fetch=fetch,
                              log=lambda *_: None)
                G.save_cache(was, root)
                now = G.build(root, today=today, people={rid: people}, fetch=_refuse,
                              log=lambda *_: None)
                codes = {i.code for i in validate.check_governor_results(
                    now, today, people={rid: people})}
        return was["races"][rid], now["races"][rid], codes

    # --- the record

    def test_a_december_winner_over_another_pair_contradicts_a_checked_runoff(self):
        nov = TestARunoffAndItsRounds().conclude(ga2022(), CHECKED_RUNOFF)
        self.assertEqual(nov["result"], G.RUNOFF)
        ids = self.ids(GA2022)
        gated = dict(self.quiet, round="runoff",
                     call={"id": ids["Raphael Warnock"], "name": "Raphael Warnock",
                           "route": "table", "round": "runoff",
                           "runoffNames": ["Raphael Warnock", "Chase Oliver"]},
                     status={ids["Raphael Warnock"]: results.ELECTED})
        alone = dict(self.quiet, round="runoff", held="a test's hold",
                     status={ids["Raphael Warnock"]: results.ELECTED},
                     runoffPair=["Raphael Warnock", "Chase Oliver"])
        for read_ in (gated, alone):
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
                record = G.conclude("G-GA-2026", read_, nov, datetime.date(2026, 12, 2),
                                    people=GA2022)
            self.assertEqual(record["result"], G.HELD)
            self.assertNotIn("runoff", record)
            self.assertEqual(record["contradicts"]["nowPair"], ["Chase Oliver", "Raphael Warnock"])

    def test_a_december_winner_over_the_checked_two_is_the_pages_latest_word(self):
        rounds = TestARunoffAndItsRounds()
        nov = rounds.conclude(ga2022(), CHECKED_RUNOFF)
        ahead = rounds.conclude(ga2022(), CHECKED_RUNOFF, today=datetime.date(2026, 12, 2),
                                previous=nov)
        self.assertEqual(ahead["result"], G.RUNOFF)
        self.assertEqual(ahead["decided"]["names"], ["Raphael Warnock"])
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            unread = G.represent("G-GA-2026", ahead, GA2022, datetime.date(2026, 12, 3))
        self.assertEqual(unread["result"], G.RUNOFF)
        self.assertIn("names Raphael Warnock the December round's winner, which no check covers "
                      "yet", unread["held"])
        # Brought up to that winner, the check is shown on the page's word at
        # once, never "no read of the page has decided it".
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            brought = G.represent("G-GA-2026", ahead, GA2022, datetime.date(2026, 12, 3))
            quiet = G.conclude("G-GA-2026", self.quiet, ahead, datetime.date(2026, 12, 3),
                               people=GA2022)
        for record in (brought, quiet):
            self.assertEqual((record["result"], record["call"]["name"]),
                             (G.CALLED, "Raphael Warnock"))
            self.assertEqual(record["keptFrom"], "2026-12-02")

    def test_a_race_held_for_its_reads_reason_keeps_it_unread(self):
        was, now, codes = self.two_days(VI, lambda t: page("VI_infobox_only"), {})
        self.assertEqual(was["result"], G.HELD)
        self.assertTrue(was["held"])
        self.assertEqual((now["result"], now["held"]), (G.HELD, was["held"]))
        self.assertIn("governor-race-held", codes)

    def test_an_unchecked_call_stays_unchecked_on_a_day_its_page_is_unread(self):
        leads = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], against=[LEAD_AZ])}
        was, now, codes = self.two_days(AZ, lambda t: page("AZ_ubl_ticket"), leads)
        for record in (was, now):
            self.assertTrue(record["held"].startswith("not checked: the reader calls Katie Hobbs"),
                            record["held"])
        self.assertIn("governor-call-unchecked", codes)
        self.assertNotIn("governor-race-held", codes)
        # Unread, the line is the read's own, word for word.
        self.assertEqual(now["held"], was["held"])
        # And on a day its page is read and decides nothing.
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, leads, clear=True):
            quiet = G.conclude("G-AZ-2026", self.quiet, was, datetime.date(2026, 11, 30), people=AZ)
        self.assertTrue(quiet["held"].startswith("not checked: the reader calls Katie Hobbs"),
                        quiet["held"])

    def test_every_committed_hold_stays_held_on_a_day_its_page_is_unread(self):
        cache = G.load_cache(ROOT)
        if not cache:
            self.skipTest("no governors cache is committed")
        people = G.list_people(ROOT)
        held = [rid for rid, record in cache["races"].items()
                if rid in people and isinstance(record, dict) and record.get("result") == G.HELD]
        if not held:
            self.skipTest("the committed cache holds no race")
        for rid in held:
            again = G.represent(rid, cache["races"][rid], people[rid], datetime.date(2026, 12, 1))
            self.assertEqual(again["result"], G.HELD, rid)
            self.assertTrue(again.get("held"), rid)

    def test_kept_rows_take_todays_ids(self):
        grown = ticket_list("G-AZ-2026", [("Jane Doe", None, "Independent")]
                            + [(p["name"], p["mate"], p["party"]) + ((True,) if p["writeIn"] else ())
                               for p in AZ])
        _was, now, _codes = self.two_days(grown, lambda t: page("AZ_ubl_ticket"), CHECKED_AZ,
                                          first=AZ)
        by_id = {p["id"]: p for p in grown}
        tied = [r for r in now["rows"] if r.get("id")]
        self.assertTrue(tied)
        for row in tied:
            self.assertTrue(G._fits_person(row["name"], by_id[row["id"]]), row)
        hobbs = next(r for r in now["rows"] if "Hobbs" in r["name"])
        self.assertEqual(hobbs["id"], self.ids(grown)["Katie Hobbs"])
        self.assertEqual(now["status"][hobbs["id"]], results.ELECTED)

    def test_a_hold_of_an_earlier_shape_gives_no_latest_word(self):
        old = {"result": "held", "read": "2026-11-30",
               "awaitingPage": {"names": ["Andy Biggs"], "since": "2026-11-30"},
               "confirmed": {"result": "called", "read": "2026-11-29",
                             "call": {"id": "G-AZ-2026:2", "name": "Katie Hobbs", "route": "table"}},
               "contradicts": {"was": ["Katie Hobbs"], "now": ["Andy Biggs"],
                               "verdict": {"result": "called", "read": "2026-11-29",
                                           "call": {"id": "G-AZ-2026:2", "name": "Katie Hobbs",
                                                    "route": "table"}}}}
        self.assertIsNone(G._decided_of(old))
        self.assertIsNone(G._confirmed_of(old))
        # Nor a verdict an earlier shape showed, with no decision kept (its
        # ninth review: no cache of an earlier shape is committed).
        shown = {"result": "called", "read": "2026-11-29",
                 "call": {"id": "G-AZ-2026:2", "name": "Katie Hobbs", "route": "table"}}
        self.assertIsNone(G._decided_of(shown))
        self.assertIsNone(G._confirmed_of(shown))

    def test_a_record_that_is_no_record_is_read_as_none(self):
        typo = {"G-VT-2026": {"name": "Phil Scot", "route": "table", "checked": "2026-11-29",
                              "by": "test", "against": [OFFICE_AZ]}}
        with tempfile.TemporaryDirectory() as root:
            G.save_cache({"asOf": "2026-11-29", "unread": {}, "races": {
                "G-AZ-2026": None,
                "G-VT-2026": {"result": "held", "read": "2026-11-29", "rows": [], "held": "x",
                              "readHeld": "x", "listNames": None}}}, root)
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, typo, clear=True):
                cache = G.build(root, today=datetime.date(2026, 11, 30),
                                people={"G-AZ-2026": AZ, "G-VT-2026": VT}, fetch=_refuse,
                                log=lambda *_: None)
        self.assertNotIn("G-AZ-2026", cache["races"])
        self.assertIn("G-AZ-2026", cache["unread"])
        self.assertIn("entryUnlisted", cache["races"]["G-VT-2026"])

    def test_a_record_that_is_no_record_of_a_race_no_list_holds_is_dropped(self):
        # A race no list holds is never presented again: a null record of it
        # would stay in the cache for validate to trip on.
        with tempfile.TemporaryDirectory() as root:
            G.save_cache({"asOf": "2026-11-29", "unread": {}, "races": {"G-ZZ-2026": None}}, root)
            with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
                cache = G.build(root, today=datetime.date(2026, 11, 30),
                                people={"G-AZ-2026": AZ}, fetch=_refuse, log=lambda *_: None)
        self.assertNotIn("G-ZZ-2026", cache["races"])
        validate.check_governor_results(cache, datetime.date(2026, 11, 30),
                                        people={"G-AZ-2026": AZ})

    # --- the page

    def test_a_december_winner_stands_on_the_runoffs_own_table(self):
        p = ga2022()
        i = p["text"].rindex("{{Election box total")
        p["text"] = (p["text"][:i] + "{{Election box write-in with party link\n| votes = \n}}\n"
                     + p["text"][i:])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertIsNone(out["call"])
        self.assertIn("the December runoff table holds a line with no count yet", out["held"])
        self.assertNotIn("49.45", out["held"])

    def test_a_runoff_beside_a_november_line_not_yet_counted_says_so(self):
        p = ga2022()
        start = p["text"].index("|title=2026 Georgia gubernatorial election}}")
        i = p["text"].index("{{Election box total", start)
        p["text"] = (p["text"][:i] + "{{Election box candidate\n| candidate = Others\n"
                     "| votes = TBD\n}}\n" + p["text"][i:])
        out = read("G-GA-2026", p, GA2022)
        self.assertIsNone(out["runoff"])
        # A table with a line not yet counted is no table of every vote.
        self.assertIn("Georgia elects by a majority of every vote counted, and the November "
                      "table holds a line with no count yet: its counts cannot be read as every "
                      "vote", out["held"])
        self.assertNotIn("100.00%", out["held"])

    def test_a_fusion_tables_total_rows_are_each_person_once(self):
        box = ("{{Election box begin\n|title = 2026 Vermont gubernatorial election\n}}\n"
               "{{Election box total\n| votes = 464,978\n}}\n{{Election box end}}")
        rows = [{"name": "Amanda Janoo", "party": "Democratic", "votes": 50000},
                {"name": "Amanda Janoo", "party": "Progressive", "votes": 10000},
                {"name": "Amanda Janoo", "party": "Total", "votes": 60000},
                {"name": "Phil Scott", "party": "Republican", "votes": 404978}]
        self.assertEqual(G._sum_total(box, rows), "equal")
        self.assertTrue(G._counts_other_votes(box, rows, VT))

    def test_a_mark_on_a_table_short_of_every_vote_is_said_so(self):
        p = page("VT_majority", [("| votes = 162,048\n| percentage = 52.43",
                                  "| votes = 140,000\n| percentage = 49.12"),
                                 ("| votes = 141,631\n| percentage = 45.83",
                                  "| votes = 135,000\n| percentage = 47.37"),
                                 ("| votes = 2,614\n| percentage = 0.84",
                                  "| votes = 10,000\n| percentage = 3.51")])
        text = p["text"]
        for row in ("| candidate = June Goodband", "| candidate  = Dean Roy"):
            i = text.index(row)
            start = text.rindex("{{Election box candidate", 0, i)
            text = text[:start] + text[text.index("}}\n", i) + 3:]
        text = _drop(_drop(text, "{{Election box write-in with party link"), "{{Election box total")
        out = read("G-VT-2026", dict(p, text=text), VT)
        self.assertIsNone(out["call"])
        self.assertIn("the page marks Phil Scott, who holds 49.12% of the votes the November "
                      "table's rows hold", out["held"])
        self.assertIn("June Goodband and Dean Roy", out["held"])
        self.assertNotIn("of every vote the November table counts", out["held"])

    def test_a_self_titled_runoff_with_a_loosely_fitting_row_holds_the_race(self):
        p = ga2022(subs=[("2026 Georgia gubernatorial runoff election", "Runoff results")])
        i = p["text"].rindex("[[Herschel Walker]]")
        p["text"] = p["text"][:i] + "Herschel Walkr" + p["text"][i + len("[[Herschel Walker]]"):]
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertIsNone(out["call"])
        self.assertIn("only loosely", out["held"] or "")
        self.assertFalse(any("no ticket on the list" in n for n in out["notes"]), out["notes"])

    def test_a_marked_table_with_a_line_not_yet_counted_says_so(self):
        p = page("VT_majority", [("{{Election box write-in with party link\n| votes = 398\n",
                                  "{{Election box write-in with party link\n| votes = \n")])
        out = read("G-VT-2026", p, VT)
        self.assertIsNone(out["call"])
        self.assertIn("the November table holds a line with no count yet", out["held"])
        self.assertNotIn("infobox", out["held"])

    def test_a_self_titled_table_declined_beside_a_governor_titled_runoff_is_said(self):
        stale = ("{{Election box begin\n|title = Runoff results\n}}\n"
                 "{{Election box winning candidate with party link\n"
                 "| party = Republican Party (United States)\n"
                 "| candidate = [[Herschel Walker]]\n| votes = 1,900,000\n| percentage = 52.00\n}}\n"
                 "{{Election box candidate with party link\n"
                 "| party = Democratic Party (United States)\n"
                 "| candidate = [[Raphael Warnock]]\n| votes = 1,753,846\n| percentage = 48.00\n}}\n"
                 "{{Election box end}}\n")
        p = ga2022()
        i = p["text"].index("{{Election box begin")
        p["text"] = p["text"][:i] + stale + p["text"][i:]
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertEqual(out["call"]["name"], "Raphael Warnock", out["held"])
        self.assertTrue(any("'Runoff results' is not read as the general runoff: the page holds "
                            "a table titled as the governor's runoff" in n for n in out["notes"]),
                        out["notes"])

    def test_a_december_winner_naming_no_two_releases_no_set_aside(self):
        # A December winner the page gives no two for says nothing of the
        # checked runoff's pair: never the latest word, it releases no
        # set-aside over another pair.
        nov = TestARunoffAndItsRounds().conclude(ga2022(), CHECKED_RUNOFF)
        ids = self.ids(GA2022)
        other = dict(self.quiet, held="a test's hold",
                     status={ids["Raphael Warnock"]: results.RUNOFF,
                             ids["Chase Oliver"]: results.RUNOFF})
        alone = dict(self.quiet, round="runoff", held="a test's hold",
                     status={ids["Raphael Warnock"]: results.ELECTED})
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            aside = G.conclude("G-GA-2026", other, nov, datetime.date(2026, 11, 30), people=GA2022)
            later = G.conclude("G-GA-2026", alone, aside, datetime.date(2026, 12, 2), people=GA2022)
        for record in (aside, later):
            self.assertEqual(record["result"], G.HELD)
            self.assertEqual(record["contradicts"]["now"], ["Chase Oliver", "Raphael Warnock"])
        self.assertNotIn("released", later)

    def test_a_call_by_a_route_the_check_does_not_list_is_said_on_an_unread_day(self):
        infobox = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], route="infobox")}
        was, now, _codes = self.two_days(AZ, lambda t: page("AZ_ubl_ticket"), infobox)
        self.assertIn("not checked: the reader calls Katie Hobbs (table", was["held"])
        self.assertEqual((now["result"], now["held"]), (G.HELD, was["held"]))

    def test_a_wait_beside_a_page_showing_only_the_runoff_says_so(self):
        nov = TestARunoffAndItsRounds().conclude(ga2022(), CHECKED_RUNOFF)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_BOTH, clear=True):
            record = G.represent("G-GA-2026", nov, GA2022, datetime.date(2026, 12, 3))
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("the page's latest word, the read of 2026-11-29, decides only the runoff "
                      "that round was between", record["held"])

    def test_a_wait_beside_a_page_ahead_of_a_checked_runoff_says_so(self):
        dec = TestARunoffAndItsRounds().conclude(ga2022(), CHECKED_BOTH,
                                                 today=datetime.date(2026, 12, 2))
        self.assertEqual((dec["result"], dec["call"]["name"]), (G.CALLED, "Raphael Warnock"))
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            record = G.represent("G-GA-2026", dec, GA2022, datetime.date(2026, 12, 3))
        self.assertEqual(record["result"], G.HELD)
        self.assertIn("names Raphael Warnock the December round's winner over Herschel Walker and "
                      "Raphael Warnock, which no check covers yet", record["held"])


# ------------------------------------------- what its ninth review found

class TestTheNinthReview(unittest.TestCase):
    """Each check made by undoing it."""

    quiet = TestTheEighthReview.quiet
    two_days = TestTheEighthReview.two_days
    ids = staticmethod(TestTheEighthReview.ids)

    def test_a_record_no_reader_can_take_stops_no_other_race(self):
        def fetch(title):
            return page("VT_majority") if "Vermont" in title else _refuse(title)
        crash = {"decided": {"result": "called", "names": ["Katie Hobbs"], "gated": True,
                             "call": 5, "day": "2026-11-29"}}
        for bad in ({"rows": [None]}, {"rows": 5}, {"rows": ["x"]}, {"decided": "x"},
                    {"readHeld": 5}, crash):
            with tempfile.TemporaryDirectory() as root:
                G.save_cache({"asOf": "2026-11-29", "unread": {}, "races": {
                    "G-AZ-2026": dict({"result": "held", "read": "2026-11-29", "held": "x",
                                       "readHeld": "x", "rows": []}, **bad)}}, root)
                with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, {}, clear=True):
                    cache = G.build(root, today=datetime.date(2026, 11, 30),
                                    people={"G-AZ-2026": AZ, "G-VT-2026": VT}, fetch=fetch,
                                    log=lambda *_: None)
            self.assertEqual(cache["races"]["G-VT-2026"]["read"], "2026-11-30", bad)
            validate.check_governor_results(cache, datetime.date(2026, 11, 30),
                                            people={"G-AZ-2026": AZ, "G-VT-2026": VT})
            if bad is crash:
                self.assertIn("the cache's record could not be read",
                              cache["unread"]["G-AZ-2026"], bad)
            else:
                self.assertIn("G-AZ-2026", cache["races"], bad)
        # One no reader can take is read as none, and said so.
        self.assertNotIn("G-AZ-2026", cache["races"])

    def test_a_kept_decision_takes_todays_ids(self):
        grown = ticket_list("G-AZ-2026", [("Jane Doe", None, "Independent")]
                            + [(p["name"], p["mate"], p["party"]) + ((True,) if p["writeIn"] else ())
                               for p in AZ])
        hobbs = self.ids(grown)["Katie Hobbs"]
        was, now, _codes = self.two_days(grown, lambda t: page("AZ_ubl_ticket"), CHECKED_AZ,
                                         first=AZ)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            quiet = G.conclude("G-AZ-2026", self.quiet, was, datetime.date(2026, 11, 30),
                               people=grown)
        for record in (now, quiet):
            for fact in (record["decided"], record["confirmed"]):
                self.assertEqual(fact["ids"], [hobbs])
                self.assertEqual(fact["call"]["id"], hobbs)

    def test_the_commissions_kept_tickets_take_todays_ids(self):
        moved = ticket_list("G-MP-2026", [(p["name"], p["mate"], p["party"])
                                          for p in (MP[1], MP[2], MP[0])])
        certified = TestTheCommissionAlone().certified()

        def refuse(url):
            raise OSError("refused")
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_MP, clear=True):
            G.save_cache(G.build(root, today=AFTER, people={"G-MP-2026": MP},
                                 fetch=lambda t: page("MP_election_table"),
                                 fetch_office=lambda url: certified, log=lambda *_: None), root)
            cache = G.build(root, today=datetime.date(2026, 11, 30), people={"G-MP-2026": moved},
                            fetch=lambda t: page("MP_election_table"), fetch_office=refuse,
                            log=lambda *_: None)
        record = cache["races"]["G-MP-2026"]
        by_id = {p["id"]: p for p in moved}
        tied = [ticket for ticket in record["office"]["tickets"] if ticket.get("id")]
        self.assertTrue(tied)
        for ticket in tied:
            self.assertTrue(G._fits_person(ticket["name"], by_id[ticket["id"]]), ticket)
        self.assertEqual(record["decided"]["call"]["id"],
                         self.ids(moved)["Ralph Anthony Deleon Guerrero Torres"])

    def test_a_past_runoff_names_the_december_winner_the_page_last_named(self):
        rounds = TestARunoffAndItsRounds()
        nov = rounds.conclude(ga2022(), CHECKED_RUNOFF)
        ahead = rounds.conclude(ga2022(), CHECKED_RUNOFF, today=datetime.date(2026, 12, 2),
                                previous=nov)
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_RUNOFF, clear=True):
            silent = G.conclude("G-GA-2026", self.quiet, ahead, datetime.date(2026, 12, 3),
                                people=GA2022)
            unread = G.represent("G-GA-2026", silent, GA2022, datetime.date(2026, 12, 4))
            for day, record in ((datetime.date(2026, 12, 3), silent),
                                (datetime.date(2026, 12, 4), unread)):
                past = [i for i in validate.check_governor_results(
                    {"asOf": day.isoformat(), "races": {"G-GA-2026": record}}, day,
                    people={"G-GA-2026": GA2022}) if i.code == "governor-runoff-past"]
                self.assertTrue(past, day)
                self.assertIn("names Raphael Warnock the December round's winner",
                              " ".join(past[0].detail), day)

    def test_a_set_aside_keeps_the_day_it_began(self):
        first = TestTheSeventhReview().first()
        biggs = TestTheSeventhReview.biggs
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, CHECKED_AZ, clear=True):
            d1 = G.conclude("G-AZ-2026", biggs, first, datetime.date(2026, 11, 30), people=AZ)
            d2 = G.conclude("G-AZ-2026", biggs, d1, datetime.date(2026, 12, 1), people=AZ)
            d3 = G.conclude("G-AZ-2026", biggs, d2, datetime.date(2026, 12, 2), people=AZ)
        for record in (d1, d2, d3):
            self.assertEqual(record["contradicts"]["since"], "2026-11-30")
            self.assertIn("since 2026-11-30", record["held"])

    def test_a_read_held_by_its_gates_keeps_the_unchecked_call_beside_its_reason(self):
        leads = {"G-AZ-2026": dict(CHECKED_AZ["G-AZ-2026"], against=[LEAD_AZ])}
        was, _now, _codes = self.two_days(AZ, lambda t: page("AZ_ubl_ticket"), leads)
        held_read = dict(self.quiet, held="the page's mark or row was refused (rule 63): a test's")
        with mock.patch.dict(overrides.GOVERNOR_CALLS_CHECKED, leads, clear=True):
            later = G.conclude("G-AZ-2026", held_read, was, datetime.date(2026, 12, 1), people=AZ)
            unread = G.represent("G-AZ-2026", later, AZ, datetime.date(2026, 12, 2))
            codes = {i.code for i in validate.check_governor_results(
                {"asOf": "2026-12-02", "races": {"G-AZ-2026": unread}},
                datetime.date(2026, 12, 2), people={"G-AZ-2026": AZ})}
        for record in (later, unread):
            self.assertTrue(record["held"].startswith("not checked: the reader calls Katie Hobbs"),
                            record["held"])
            self.assertIn("the page's mark or row was refused", record["held"])
        self.assertIn("governor-call-unchecked", codes)
        self.assertNotIn("governor-race-held", codes)

    def test_a_named_row_with_no_count_is_a_line_not_yet_counted(self):
        # A stranger's row with no count in the November table: no runoff.
        p = ga2022()
        start = p["text"].index("|title=2026 Georgia gubernatorial election}}")
        i = p["text"].index("{{Election box total", start)
        p["text"] = (p["text"][:i] + "{{Election box candidate\n| candidate = Jane Q. Public\n"
                     "| votes = TBD\n}}\n" + p["text"][i:])
        out = read("G-GA-2026", p, GA2022)
        self.assertIsNone(out["runoff"])
        self.assertIn("the November table holds a line with no count yet", out["held"])
        # A printed candidate's row with no count: said so, never that the
        # table gives them no row.
        vt = page("VT_majority", [(" | votes      = 1,137", " | votes      = ")])
        out = read("G-VT-2026", vt, VT)
        self.assertIsNone(out["call"])
        self.assertIn("holds a line with no count yet", out["held"])
        self.assertNotIn("gives no row the reader ties to Dean Roy", out["held"])

    def test_a_december_table_with_a_row_not_yet_counted_elects_nobody(self):
        # The infobox declaring the winner and the loser's December count
        # blank: rule 63's own gates refuse the mark, whatever share the
        # table's Total would give.
        p = ga2022(subs=[("| after_election = ", "| after_election = [[Raphael Warnock]]"),
                         ("|candidate=[[Herschel Walker]]|votes=1,721,244",
                          "|candidate=[[Herschel Walker]]|votes=TBD")])
        out = read("G-GA-2026", p, GA2022, today=datetime.date(2026, 12, 2))
        self.assertIsNone(out["call"])
        self.assertIn("refused", out["held"])

    def test_a_withdrawn_row_with_no_count_is_a_line_not_yet_counted(self):
        # Rule 63's majority counts a withdrawn candidate's votes and holds
        # beside a row with none: said so, never "52.43% of every vote".
        p = page("VT_majority")
        i = p["text"].index("{{Election box write-in with party link")
        p["text"] = (p["text"][:i] + "{{Election box candidate\n| party = Independent\n"
                     "| candidate = Jane Doe (withdrawn)\n| votes = \n}}\n" + p["text"][i:])
        out = read("G-VT-2026", p, VT)
        self.assertIsNone(out["call"])
        self.assertIn("holds a line with no count yet", out["held"])
        self.assertNotIn("of every vote the November table counts", out["held"])
