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
        out = read("G-GA-2026", page("GA_infobox_call"), GA)
        self.assertEqual((out["call"]["name"], out["call"]["route"]),
                         ("Keisha Lance Bottoms", "infobox"))
        self.assertAlmostEqual(out["call"]["share"], 2273861 / 4184771, places=5)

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
                             {"G-AZ-2026": {"name": "Katie Hobbs", "route": "table"}}, clear=True):
            codes = {i.code for i in validate.check_governor_results(cache, AFTER)}
        self.assertIn("stale-governor-check", codes)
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
            self.assertIn(entry["name"], {p["name"] for p in people[rid]}, rid)
            self.assertIn(entry["route"], ("table", "infobox", "office"), rid)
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


if __name__ == "__main__":
    unittest.main()
