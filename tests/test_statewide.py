"""The candidates for governor and the statewide offices (kyc/statewide.py,
rule 91).

States marked 36 governorships and some 90 other offices "on the Nov 3,
2026 ballot" and named no one running for any of them (audit 2026-10-17,
FRESHNESS-05, STATEGOV-14, PERSONA-08, RACES-16). The lists are each
election office's own, and the office's holder is read from them for
whoever the rosters name today.
"""

import copy
import re
import unittest
from unittest import mock

from kyc import ballot2026, share, stategov, statewide

LIST = "https://sos.ga.gov/a-list.pdf"

# The build's reminders that a page read by hand is old enough to be read
# again ("NV sos: ... was confirmed by hand 47 days ago", "NV: the court's
# roster was read by hand 55 days ago") are the calendar's, not a fault in a
# state's list or its holder lines: they are tested where they are made
# (test_officers' BY_HAND_STALE_DAYS checks), and the checks below ask for
# everything else. Left in, the reminder for Nevada's secretary of state,
# read by hand on 2026-10-26, failed every daily refresh from 2026-12-11,
# the day it was 46 days old: a check of the rule, not the day's data.
BY_HAND_REMINDER = re.compile(r"\b(?:confirmed|read) by hand \d+ days? ago\b")


def state_problems(problems, prefix):
    """The build's problems that begin with *prefix*, without the calendar's
    reminders to read a page by hand again."""
    return [p for p in problems if p.startswith(prefix) and not BY_HAND_REMINDER.search(p)]


def office(**over):
    """A synthetic Georgia governor's list that keeps every rule."""
    out = {
        "title": "Governor", "certified": False,
        "list": {"url": LIST, "title": "A list", "quote": "Governor | Pat Example | R",
                 "by": "Georgia Secretary of State", "dated": None, "read": "2026-10-18",
                 "kind": "candidate list"},
        "holderResearched": "Brian Kemp", "holderOnList": False,
        "candidates": [
            {"name": "Pat Example", "surname": "Example", "party": "R", "runningMate": None,
             "writeIn": False, "holder": False},
            {"name": "Lee Sample", "surname": "Sample", "party": "D", "runningMate": None,
             "writeIn": False, "holder": False},
        ],
    }
    out.update(over)
    return out


class TestTheCache(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")

    def test_the_committed_cache_keeps_every_rule(self):
        self.assertEqual(statewide.problems(self.cache), [])

    def test_it_lists_exactly_the_offices_on_the_ballot(self):
        every = dict(ballot2026.STATES, **ballot2026.TERRITORIES)
        for code, entry in every.items():
            up = {k for k in ballot2026.OFFICES if k in entry and entry[k][1]}
            have = set(((self.cache["states"].get(code) or {}).get("offices")) or {})
            self.assertEqual(up, have, code)

    def broken(self, mutate):
        cache = copy.deepcopy(self.cache)
        mutate(cache)
        return " | ".join(statewide.problems(cache))

    def test_an_office_on_the_ballot_with_no_list_fails(self):
        self.assertIn("with no list", self.broken(
            lambda c: c["states"]["GA"]["offices"].pop("governor")))

    def test_a_list_for_an_office_not_on_the_ballot_fails(self):
        def add(c):
            c["states"]["VA"] = {"offices": {"governor": office()}}
        self.assertIn("does not put on the 2026 ballot", self.broken(add))

    def test_a_compiled_table_is_never_the_source(self):
        def wiki(c):
            c["states"]["GA"]["offices"]["lt"]["list"]["url"] = \
                "https://ballotpedia.org/Georgia_elections,_2026"
        self.assertIn("compiled table", self.broken(wiki))

    def test_another_jurisdictions_office_is_not_this_ones(self):
        def elsewhere(c):
            c["states"]["FL"]["offices"]["ag"]["list"]["url"] = LIST
        self.assertIn("not an election office's list", self.broken(elsewhere))

    def test_a_list_needs_its_quote_and_the_day_it_was_read(self):
        def bare(c):
            lst = c["states"]["GA"]["offices"]["lt"]["list"]
            lst["quote"] = ""
            lst["read"] = "yesterday"
        found = self.broken(bare)
        self.assertIn("no quote", found)
        self.assertIn("is not a date", found)

    def test_a_list_names_the_kind_of_document_it_is(self):
        self.assertIn("the source has no kind", self.broken(
            lambda c: c["states"]["GA"]["offices"]["lt"]["list"].pop("kind")))

    # "Certified" is the document's word, never the researcher's (PR #109
    # review: a county's sample ballot read "Certified by" the county).
    def test_certified_needs_the_documents_own_words(self):
        self.assertIn("needs the document's own words", self.broken(
            lambda c: c["states"]["GA"]["offices"]["lt"].update(certified=True)))

        def unrecorded(c):
            c["states"]["GA"]["offices"]["lt"].update(certified=True,
                                                      certifiedQuote="certified by nobody")
        self.assertIn("needs the document's own words", self.broken(unrecorded))

        def stray(c):
            c["states"]["CA"]["offices"]["lt"]["certified"] = False
        found = self.broken(stray)
        self.assertIn("'certifiedQuote' on a list not marked certified", found)
        self.assertIn("says certified; the list is not marked so", found)

    def test_a_county_list_is_never_the_states_certification(self):
        def county(c):
            o = c["states"]["AR"]["offices"]["governor"]
            o.update(certified=True, certifiedQuote="certified Notice")
            o["notes"] = (o.get("notes") or "") + " certified Notice"
        self.assertIn("is not the state's election office", self.broken(county))

    def test_a_list_that_is_not_the_states_says_why(self):
        self.assertIn("says why ('notStateList')", self.broken(
            lambda c: c["states"]["AR"]["offices"]["ag"].pop("notStateList")))
        self.assertIn("'notStateList' on the state's own list", self.broken(
            lambda c: c["states"]["GA"]["offices"]["ag"].update(notStateList="why")))

    def test_an_elsewhere_entry_no_list_uses_is_reported(self):
        with mock.patch.dict("kyc.overrides.STATEWIDE_LISTS_ELSEWHERE",
                             {"https://www.example-county.gov/": (("FL",), "A county", False,
                                                                  "evidence")}):
            found = " | ".join(statewide.problems(self.cache))
        self.assertIn("https://www.example-county.gov/ is no list's source", found)

    def test_a_party_code_with_no_words_is_refused(self):
        def code(c):
            c["states"]["GA"]["offices"]["lt"]["candidates"][0]["party"] = "XYZ"
        self.assertIn("party 'XYZ' is a code the page cannot spell out", self.broken(code))

    def test_a_record_of_ones_own_is_an_election_offices(self):
        def record(c):
            c["states"]["GA"]["offices"]["lt"]["candidates"][0]["record"] = \
                "https://ballotpedia.org/Someone"
        self.assertIn("is not an election office's", self.broken(record))

    def test_no_portrait_money_or_platform_for_these_people(self):
        def photo(c):
            c["states"]["GA"]["offices"]["lt"]["candidates"][0]["photo"] = "https://x/y.jpg"
        self.assertIn("fields a list does not print: photo", self.broken(photo))

    def test_two_holders_on_one_list_fail(self):
        def two(c):
            for p in c["states"]["GA"]["offices"]["lt"]["candidates"]:
                p["holder"] = True
        self.assertIn("marked as the holder", self.broken(two))

    def test_a_holder_said_off_the_list_whose_surname_is_on_it_fails(self):
        def namesake(c):
            o = c["states"]["GA"]["offices"]["governor"]
            o["candidates"][0]["name"] = "Pat Kemp"
            o["candidates"][0]["surname"] = "Kemp"
        self.assertIn("is said not to be on the list", self.broken(namesake))

    def test_a_namesake_needs_to_be_on_the_list_and_say_why(self):
        def stray(c):
            c["states"]["TN"]["offices"]["governor"]["namesakes"]["Nobody Here"] = ""
        found = self.broken(stray)
        self.assertIn("is not on the list", found)
        self.assertIn("says nothing of why", found)

    def test_every_list_not_the_states_says_so_and_is_never_certified(self):
        seen = 0
        for code, entry in self.cache["states"].items():
            for key, o in entry["offices"].items():
                if statewide.not_the_states(o["list"]):
                    seen += 1
                    self.assertTrue(o["notStateList"].strip(), (code, key))
                    self.assertFalse(o["certified"], (code, key))
                if o["certified"]:
                    self.assertIn("certif", o["certifiedQuote"].lower(), (code, key))
        self.assertTrue(seen)


class TestNames(unittest.TestCase):

    def test_surnames_as_lists_print_them(self):
        self.assertEqual(statewide.surname("Lombardo, Joseph"), "Lombardo")
        self.assertEqual(statewide.surname("Leland Jake Olinger, II"), "Olinger")
        self.assertEqual(statewide.surname("Brian P. Kemp"), "Kemp")
        self.assertEqual(statewide.surname('Kreiss-Tomkins, Jonathan S. “JKT”'), "Kreiss-Tomkins")
        self.assertEqual(statewide.surname("ROBERT E BROOKS SR"), "BROOKS")

    def test_a_short_given_name_is_the_same_one(self):
        self.assertTrue(statewide.same_given_name("Kim Driscoll", "Kimberley Driscoll"))
        self.assertTrue(statewide.same_given_name("Sarah Huckabee Sanders",
                                                  "Governor Sarah Huckabee Sanders"))
        self.assertTrue(statewide.same_given_name("Raúl Torrez", "RAUL TORREZ"))

    def test_a_hyphen_and_a_space_are_one_spelling(self):
        # Rule 77: "Kim-Varet" and "Kim Varet".
        self.assertTrue(statewide.has_surname("Kim-Varet", "Jane Kim Varet"))
        self.assertTrue(statewide.has_surname("Varet", "Jane Kim-Varet"))
        self.assertTrue(statewide.has_surname("Kreiss-Tomkins", "Kreiss-Tomkins, Jonathan S."))
        self.assertFalse(statewide.has_surname("Kim-Varet", "Varet Kim"))

    def test_names_shown_first_name_first_in_ordinary_capitals(self):
        shown = statewide.display_name
        self.assertEqual(shown("Ford, Aaron D."), "Aaron D. Ford")
        self.assertEqual(shown("JOSH SHAPIRO"), "Josh Shapiro")
        self.assertEqual(shown("JEFF McLAUGHLIN"), "Jeff McLaughlin")
        self.assertEqual(shown("SAMUEL ISAIAH KANE, SR"), "Samuel Isaiah Kane Sr.")
        self.assertEqual(shown("Leland Jake Olinger, II"), "Leland Jake Olinger II")
        self.assertEqual(shown("ADA, Vicente A."), "Vicente A. Ada")
        self.assertEqual(shown("Governor Sarah Huckabee Sanders"), "Sarah Huckabee Sanders")
        self.assertEqual(shown("State Senator Fred Love"), "Fred Love")
        self.assertEqual(shown("Greer, Ramadhani “Ram” (Registered Democrat)"),
                         "Ramadhani “Ram” Greer (Registered Democrat)")
        # Mixed case is the list's own: kept.
        self.assertEqual(shown("JB Pritzker"), "JB Pritzker")
        self.assertEqual(shown("Kreiss-Tomkins, Jonathan S. “JKT”"),
                         "Jonathan S. “JKT” Kreiss-Tomkins")
        self.assertEqual(shown("AMANDA LÓPEZ ASKIN"), "Amanda López Askin")
        # Florida's "Arias, V. Michael": a first initial, not a suffix (rule 77).
        self.assertEqual(shown("Arias, V. Michael"), "V. Michael Arias")

    def test_parties_in_words(self):
        words = statewide.party_words
        self.assertEqual(words("FL", "LPF"), "Libertarian Party of Florida")
        self.assertEqual(words("FL", "NPA"), "No Party Affiliation")
        # A list's own words are kept: Nevada's certified list spells out
        # "Independent American Party".
        self.assertEqual(words("NV", "Independent American Party"), "Independent American Party")
        self.assertEqual(words("PA", "DEM"), "Democratic")
        # One party, one word on every state page (wave 2d review).
        self.assertEqual(words("GU", "DEMOCRAT"), "Democratic")
        self.assertEqual(words("AL", "Democrat"), "Democratic")
        self.assertEqual(words("LA", "Registered Democrat"), "Registered Democrat")
        self.assertEqual(words("GA", "R"), "Republican")
        self.assertEqual(words("VT", "FREEDOM AND UNITY"), "Freedom and Unity")
        self.assertEqual(words("TX", "GREEN"), "Green")
        self.assertEqual(words("ND", "Democratic-NPL"), "Democratic-NPL")
        # PR #140 review: Nevada's list's "Democratic Party" sat under a
        # holder line reading "Democratic". The major parties read as one
        # word, each part of a fusion line alike; a minor party's own name,
        # or a state's branch of one, is the list's.
        self.assertEqual(words("NV", "Democratic Party"), "Democratic")
        self.assertEqual(words("NV", "Republican Party"), "Republican")
        self.assertEqual(words("CO", "Libertarian Party"), "Libertarian")
        self.assertEqual(words("NV", "Libertarian Party of Nevada"), "Libertarian Party of Nevada")
        self.assertEqual(words("CT", "Republican Party; Independent Party"),
                         "Republican; Independent Party")
        self.assertEqual(words("MI", "U.S. Taxpayers Party"), "U.S. Taxpayers Party")
        self.assertEqual(words("IN", "Write-In (National Socialist American Workers')", True),
                         "National Socialist American Workers'")
        self.assertIsNone(words("FL", "WRI", True))
        self.assertEqual(words("XX", "QQQ"), "QQQ")   # refused by problems()

    def test_a_different_given_name_is_not(self):
        # Rule 56: "Joe" is not a prefix of "Joseph"; that takes an evidenced
        # form (overrides.STATEWIDE_NAME_FORMS).
        self.assertFalse(statewide.same_given_name("Joe Lombardo", "Lombardo, Joseph"))
        self.assertFalse(statewide.same_given_name("Bill Lee", "Eddie Lee Murphy"))


class TestNevadasOwnList(unittest.TestCase):
    """Nevada's statewide offices cited Clark County's notice of the general
    election, "the Secretary of State's own certified list could not be
    read (nvsos.gov refused every request)": the office's site challenges
    every script and serves only a person's browser. Its certified list was
    read by hand from the office's own page on 2026-10-25 (rule 91, as rule
    57 reads a court's), and is now the source for all four offices."""

    # The list's rows: (Name on Ballot, Party), compared name by name and
    # party by party with Clark County's notice, which named the same.
    ROWS = {
        "governor": [("Ford, Aaron D.", "Democratic Party"),
                     ("Ford, Danielle", "No Political Party"),
                     ("Lombardo, Joseph", "Republican Party")],
        "lt": [("Anthony, Stavros", "Republican Party"),
               ("Hansen, Janine", "Independent American Party"),
               ("Jauregui, Sandra", "Democratic Party")],
        "sos": [('Aguilar, Francisco "Cisco"', "Democratic Party"),
                ("Barnhill, Brad Lee", "Independent American Party"),
                ("Kennedy, John T.", "Libertarian Party of Nevada"),
                ("Marchant, Jim", "Republican Party")],
        "ag": [("Cannizzaro, Nicole Jeanette", "Democratic Party"),
               ("Guzmán Fralick, Adriana", "Republican Party")],
    }
    URL = "https://www.nvsos.gov/home/showpublisheddocument/20105/639232733439300000"

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")
        cls.payload, cls.problems = stategov.build(".")

    def test_the_list_is_the_secretary_of_states_own_and_certified(self):
        from kyc import voting_dates
        for key in self.ROWS:
            o = statewide.office(self.cache, "NV", key)
            self.assertNotIn("notStateList", o, key)
            self.assertFalse(statewide.not_the_states(o["list"]), key)
            self.assertIsNone(statewide.elsewhere(o["list"]["url"]), key)
            self.assertEqual(o["list"]["url"], self.URL, key)
            self.assertEqual(o["list"]["by"], "Nevada Secretary of State", key)
            # On Nevada's own domain, not by an evidenced exception.
            self.assertTrue(voting_dates.official_source(o["list"]["url"], "NV")[0], key)
            self.assertTrue(o["certified"], key)
            self.assertIn("Certified", o["certifiedQuote"], key)
            self.assertEqual(o["list"]["read"], "2026-10-25", key)

    def test_the_four_offices_names_and_parties(self):
        for key, rows in self.ROWS.items():
            o = statewide.office(self.cache, "NV", key)
            self.assertEqual(sorted((p["name"], p["party"]) for p in o["candidates"]),
                             sorted(rows), key)
            for name, party in rows:
                self.assertIn(f"{name} | ", o["list"]["quote"], key)
            # The page reads the major parties as the holder line does.
            parties = {p["printed"]: p.get("party") for p in
                       self.payload["states"]["NV"]["ballot2026"]["offices"][key]
                       ["candidates"]["candidates"]}
            for name, party in rows:
                self.assertEqual(parties[name], {"Democratic Party": "Democratic",
                                                 "Republican Party": "Republican"}.get(party, party))
            shown = self.payload["states"]["NV"]["ballot2026"]["offices"][key]["candidates"]
            self.assertEqual(shown["source"],
                             "the Nevada Secretary of State’s certified list of candidates")
            self.assertNotIn("notStateList", shown)

    def test_the_holder_lines(self):
        offices = self.payload["states"]["NV"]["ballot2026"]["offices"]
        for key in ("governor", "lt", "sos"):
            status = offices[key]["holderStatus"]
            self.assertEqual(status["why"], "listed", key)
            self.assertEqual(status["source"], self.URL, key)
        self.assertEqual(offices["governor"]["holderStatus"]["name"], "Lombardo, Joseph")
        self.assertEqual(offices["lt"]["holderStatus"]["name"], "Anthony, Stavros")
        self.assertEqual(offices["sos"]["holderStatus"]["name"], 'Aguilar, Francisco "Cisco"')
        # The attorney general is on the governor's list, not his own.
        ag = offices["ag"]["holderStatus"]
        self.assertEqual(ag["why"], "not-listed")
        self.assertIn("Ford", ag["holder"])
        self.assertFalse(state_problems(self.problems, "NV "), self.problems)

    def test_no_exception_stands_for_nevadas_own_office_or_its_county(self):
        from kyc import overrides
        self.assertFalse([p for p in overrides.STATEWIDE_LISTS_ELSEWHERE
                          if "clarkcountynv" in p or "nvsos" in p])
        self.assertFalse([p for p in overrides.MEASURE_SOURCES_ELSEWHERE if "nvsos" in p])


class TestArizonasOwnList(unittest.TestCase):
    """Arizona's statewide offices cited the Citizens Clean Elections
    Commission's voter education guide, "the Secretary of State's own list
    could not be read (it is behind a bot check)": apps.arizona.vote answers
    every script with a Cloudflare challenge. The Secretary of State's
    candidate listing was read by hand from the office's own page on
    2026-10-26 (rule 91), and is now the source for all four offices. It
    calls itself neither certified nor official, so it is neither."""

    URL = "https://apps.arizona.vote/electioninfo/Election/69"
    # The listing's State tab: (name, party code, running mate) as printed.
    ROWS = {
        "governor": [("BIGGS, ANDY", "REP", "Kerr, Sine"),
                     ("HOBBS, KATIE", "DEM", "Giles, John"),
                     ("HOURIHAN, TERI ANN", "NOL", "Harrolle Mohan, Angela"),
                     ("LOMBARDO, RISA", "GRN", "Castillo, Lisa")],
        "lt": [("Kerr, Sine", "REP", "BIGGS, ANDY"),
               ("Giles, John", "PND", "HOBBS, KATIE"),
               ("Harrolle Mohan, Angela", "PND", "HOURIHAN, TERI ANN"),
               ("Castillo, Lisa", "GRN", "LOMBARDO, RISA")],
        "sos": [("KOLODIN, ALEXANDER", "REP", None), ("FONTES, ADRIAN", "DEM", None),
                ("COLLIER, DUWAYNE", "GRN", None)],
        "ag": [("PETERSEN, WARREN", "REP", None), ("MAYES, KRIS", "DEM", None)],
    }
    WRITE_INS = [("GONZALEZ, GERTRITRUDE", "REP"), ("NOVOA, ALICE", "REP")]

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")
        cls.payload, cls.problems = stategov.build(".")

    def shown(self, key):
        return self.payload["states"]["AZ"]["ballot2026"]["offices"][key]["candidates"]

    def test_the_list_is_the_secretary_of_states_own_and_not_called_certified(self):
        from kyc import voting_dates
        for key in self.ROWS:
            o = statewide.office(self.cache, "AZ", key)
            self.assertNotIn("notStateList", o, key)
            self.assertNotIn("certifiedQuote", o, key)
            self.assertFalse(o["certified"], key)
            self.assertFalse(statewide.not_the_states(o["list"]), key)
            self.assertIsNone(statewide.elsewhere(o["list"]["url"]), key)
            self.assertEqual(o["list"]["url"], self.URL, key)
            self.assertEqual(o["list"]["by"], "Arizona Secretary of State", key)
            self.assertNotIn("certif", o["list"]["kind"].lower(), key)
            # On Arizona's own domain (arizona.vote, voting.OFFICIAL_HOSTS),
            # not by an evidenced exception, and Arizona's alone.
            self.assertTrue(voting_dates.official_source(o["list"]["url"], "AZ")[0], key)
            self.assertFalse(voting_dates.official_source(o["list"]["url"], "NV")[0], key)
            self.assertEqual(o["list"]["read"], "2026-10-26", key)
            self.assertNotIn("writeInList", o, key)
            shown = self.shown(key)
            self.assertNotIn("notStateList", shown)
            self.assertFalse(shown["certified"])
            self.assertEqual(shown["source"], "the Arizona Secretary of State’s candidate listing")

    def test_the_secretary_of_states_domains_are_arizonas(self):
        from kyc import voting_dates
        for url in (self.URL, "https://azsos.gov/media/718",
                    "https://apps.azsos.gov/election/2026/candidates/ltgov/hobbs/x.pdf"):
            self.assertTrue(voting_dates.official_source(url, "AZ")[0], url)
            self.assertFalse(voting_dates.official_source(url, "NM")[0], url)

    def test_the_four_offices_names_parties_and_tickets(self):
        for key, rows in self.ROWS.items():
            o = statewide.office(self.cache, "AZ", key)
            printed = [p for p in o["candidates"] if not p["writeIn"]]
            self.assertEqual(sorted((p["name"], p["party"], p["runningMate"]) for p in printed),
                             sorted(rows), key)
            for name, party, _mate in rows:
                self.assertIn(f"{name} ({party})", o["list"]["quote"], key)

    def test_the_tickets_agree_both_ways(self):
        governors = {p["name"]: p["runningMate"]
                     for p in statewide.office(self.cache, "AZ", "governor")["candidates"]
                     if not p["writeIn"]}
        mates = {p["name"]: p["runningMate"]
                 for p in statewide.office(self.cache, "AZ", "lt")["candidates"]}
        self.assertEqual({mate: governor for governor, mate in governors.items()}, mates)

    def test_the_write_ins_apart(self):
        o = statewide.office(self.cache, "AZ", "governor")
        found = sorted((p["name"], p["party"]) for p in o["candidates"] if p["writeIn"])
        self.assertEqual(found, sorted(self.WRITE_INS))
        self.assertTrue(all(p["runningMate"] is None and not p["holder"]
                            for p in o["candidates"] if p["writeIn"]))
        rows = [p for p in self.shown("governor")["candidates"] if p.get("writeIn")]
        self.assertEqual(sorted(p["name"] for p in rows), ["Alice Novoa", "Gertritrude Gonzalez"])
        self.assertTrue(all(p["party"] == "Republican" for p in rows))
        for key in ("lt", "sos", "ag"):
            self.assertFalse([p for p in statewide.office(self.cache, "AZ", key)["candidates"]
                              if p["writeIn"]], key)

    def test_the_page_spells_each_code_out(self):
        words = {"REP": "Republican", "DEM": "Democratic", "GRN": "Green", "NOL": "No Labels",
                 "PND": "Party Not Designated"}
        for key, rows in self.ROWS.items():
            parties = {p["printed"]: p.get("party") for p in self.shown(key)["candidates"]}
            for name, code, _mate in rows:
                self.assertEqual(parties[name], words[code], (key, name))
        lt = {p["name"]: p for p in self.shown("lt")["candidates"]}
        # Never the Clean Elections guide's "Independent" for the listing's PND.
        self.assertEqual(lt["John Giles"]["party"], "Party Not Designated")
        self.assertEqual(lt["Angela Harrolle Mohan"]["party"], "Party Not Designated")
        self.assertEqual(lt["John Giles"]["runningMate"], "Katie Hobbs")
        gov = {p["name"]: p for p in self.shown("governor")["candidates"]}
        self.assertEqual(gov["Teri Ann Hourihan"]["runningMate"], "Angela Harrolle Mohan")

    def test_the_holder_lines(self):
        offices = self.payload["states"]["AZ"]["ballot2026"]["offices"]
        for key, name in (("governor", "HOBBS, KATIE"), ("sos", "FONTES, ADRIAN"),
                          ("ag", "MAYES, KRIS")):
            status = offices[key]["holderStatus"]
            self.assertEqual(status["why"], "listed", key)
            self.assertEqual(status["name"], name, key)
            self.assertEqual(status["source"], self.URL, key)
            self.assertFalse(status["certified"], key)
            self.assertEqual(status["cite"], "the Arizona Secretary of State’s candidate listing")
            self.assertIn("is among the candidates for this office", status["text"], key)
        # The lieutenant governor's office is new in 2026: no holder to read.
        self.assertNotIn("holderStatus", offices["lt"])
        lt = statewide.office(self.cache, "AZ", "lt")
        self.assertIsNone(lt["holderOnList"])
        self.assertFalse([p for p in lt["candidates"] if p["holder"]])
        self.assertFalse(state_problems(self.problems, "AZ "), self.problems)

    def test_no_other_body_is_cited_as_arizonas_source(self):
        # The Clean Elections guide stays in the notes, as what the listing
        # was compared with; no source field cites it (PR #144 review: the
        # lieutenant governor's holderSource still did).
        for key, entry in self.cache["states"]["AZ"]["offices"].items():
            for field in ("list", "holderSource", "writeInList"):
                url = (entry.get(field) or {}).get("url") or ""
                if url:
                    self.assertNotIn("storageccec", url, (key, field))
                    self.assertRegex(url, r"^https://(apps\.arizona\.vote|azsos\.gov|www\.azleg\.gov)/",
                                     (key, field))

    def test_no_exception_stands_for_arizonas_own_office(self):
        from kyc import overrides
        self.assertFalse([p for p in overrides.STATEWIDE_LISTS_ELSEWHERE
                          if "storageccec" in p or "arizona.vote" in p or "azsos" in p])
        self.assertFalse([e for e in overrides.STATEWIDE_LISTS_ELSEWHERE.values()
                          if "AZ" in e[0]])


class TestTheNorthernMarianaIslandsAttorneyGeneral(unittest.TestCase):
    """The Northern Mariana Islands elect their attorney general (N.M.I.
    Const. art. III, s.11, as amended in 2012), and three candidates for it
    were on the November 3 specimen ballots, but the ballot table held the
    territory's governor and lieutenant governor only: its page said nothing
    of an office its voters elected that day (rule 19), while the cache's
    own notes said the office was "outside this batch". Read 2026-11-11 from
    the Commonwealth Election Commission's specimen ballots and candidates
    listing and the Commonwealth's constitution on cnmilaw.gov."""

    SPECIMEN = "https://www.votecnmi.gov.mp/downloads/2026/2026_GE_BALLOT_SPECIMEN.pdf"
    LISTING = "https://www.votecnmi.gov.mp/candidate/2026-certified-candidates-listing"
    # The specimen ballots' column, in the ballot's own order: no party is
    # printed beside any, as art. III, s.11(d) has it.
    ROWS = ["EVANGELISTA, Michael Norita", "TORRES, Joaquin Deleon Guerrero",
            "GLASS, Jonathan Robert"]

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")
        cls.payload, cls.problems = stategov.build(".")

    def test_the_ballot_table_puts_the_office_on_the_ballot(self):
        selection, up, note, source = ballot2026.TERRITORIES["MP"]["ag"]
        self.assertEqual(selection, "elected")
        self.assertTrue(up)
        self.assertTrue(note.startswith("4-year term;"), note)
        self.assertIn("art. III, s.11", note)
        self.assertEqual(source, self.LISTING)
        record = ballot2026.for_state("MP")
        self.assertTrue(record["territory"])
        self.assertEqual(sorted(record["offices"]), ["ag", "governor", "lt"])
        # Guam's was read too (TestGuamsAttorneyGeneral); no other
        # territory's has been, and a record without one is not a finding
        # that it elects none.
        for code in ("AS", "PR", "VI"):
            self.assertNotIn("ag", ballot2026.TERRITORIES[code], code)

    def test_a_territorys_office_beyond_the_governors_must_be_elected(self):
        territories = copy.deepcopy(ballot2026.TERRITORIES)
        territories["MP"]["ag"] = ("appointed", False, "Appointed", self.LISTING)
        with self.assertRaises(ballot2026.Ballot2026Error) as caught:
            ballot2026.check(territories=territories)
        self.assertIn("MP ag", str(caught.exception))
        territories = copy.deepcopy(ballot2026.TERRITORIES)
        territories["MP"]["upper"] = ("Senate", 9, 3, "all", self.LISTING)
        with self.assertRaises(ballot2026.Ballot2026Error):
            ballot2026.check(territories=territories)

    def test_the_list_is_the_commissions_specimen_ballot(self):
        from kyc import voting_dates
        o = statewide.office(self.cache, "MP", "ag")
        self.assertEqual(o["title"], "Attorney General")
        self.assertEqual(o["list"]["url"], self.SPECIMEN)
        self.assertEqual(o["list"]["by"], "Commonwealth Election Commission")
        self.assertEqual(o["list"]["kind"], "specimen ballot")
        self.assertEqual(o["list"]["read"], "2026-11-11")
        self.assertTrue(voting_dates.official_source(o["list"]["url"], "MP")[0])
        self.assertFalse(statewide.not_the_states(o["list"]))
        # The specimen ballots never call themselves certified.
        self.assertFalse(o["certified"])
        self.assertNotIn("certifiedQuote", o)
        self.assertIn(self.LISTING, o["list"]["title"])
        self.assertNotIn("outside this batch", self.cache["states"]["MP"]["notes"])

    def test_the_names_as_the_ballot_prints_them_and_no_party(self):
        o = statewide.office(self.cache, "MP", "ag")
        self.assertEqual([p["name"] for p in o["candidates"]], self.ROWS)
        quote = o["list"]["quote"]
        for i, name in enumerate(self.ROWS, 1):
            self.assertIn(f"{i} {name}", quote)
        for person in o["candidates"]:
            self.assertIsNone(person["party"], person)
            self.assertFalse(person["writeIn"], person)
            self.assertIsNone(person["runningMate"], person)
        self.assertIn("nonpartisan", o["notes"])
        shown = self.payload["states"]["MP"]["ballot2026"]["offices"]["ag"]["candidates"]
        # First name first, in ordinary capitals, as the listing page writes
        # them (rule 77), in the page's order of surname.
        self.assertEqual([c["name"] for c in shown["candidates"]],
                         ["Michael Norita Evangelista", "Jonathan Robert Glass",
                          "Joaquin Deleon Guerrero Torres"])
        self.assertFalse([c for c in shown["candidates"] if "party" in c])
        self.assertEqual(shown["source"], "the Commonwealth Election Commission’s specimen ballot")

    def test_the_holder_is_recorded_but_no_roster_names_one_for_the_page(self):
        o = statewide.office(self.cache, "MP", "ag")
        self.assertEqual(o["holderResearched"], "Edward E. Manibusan")
        self.assertFalse(o["holderOnList"])
        self.assertTrue(o["holderSource"]["url"].startswith("https://www.cnmioag.org/"))
        self.assertIn("Manibusan", o["holderSource"]["quote"])
        # No association's roster lists the Commonwealth's attorney general,
        # so the page names no holder, and no holder line is read for one
        # (rule 91: the line is read for the roster's holder, never copied
        # from the research).
        state = self.payload["states"]["MP"]
        self.assertNotIn("ag", state)
        item = state["ballot2026"]["offices"]["ag"]
        self.assertNotIn("holderStatus", item)
        self.assertNotIn("outgoing", item)
        self.assertFalse(state_problems(self.problems, "MP ag"), self.problems)

    def test_the_new_term_begins_on_the_constitutions_day(self):
        from kyc import terms_begin
        term = self.payload["states"]["MP"]["ballot2026"]["offices"]["ag"]["termBegins"]
        self.assertEqual(term["day"], "2027-01-11")
        self.assertEqual(term["kind"], "on")
        self.assertTrue(term["counted"])
        self.assertEqual(term["source"], "https://cnmilaw.gov/constitution")
        self.assertIn("art. VIII, s.4", term["cite"])
        self.assertIn("art. III, s.11", term["cite"])
        self.assertNotIn(("MP", "ag"), terms_begin.GAPS)
        record = terms_begin.record_for("MP", "ag")
        quotes = [q for _source, qs in record["sources"] for q in qs]
        self.assertIn("The attorney general shall be elected at large within the Commonwealth for "
                      "a term of office of four years.", quotes)
        # One day for the governor's term and the attorney general's.
        self.assertEqual(terms_begin.for_page("MP", "governor")["day"], term["day"])


class TestGuamsAttorneyGeneral(unittest.TestCase):
    """Guam elects its attorney general (5 GCA s.30101), and five candidates
    for it were on the Guam Election Commission's 2026 general election
    sample ballot, but the ballot table held the territory's governor and
    lieutenant governor only, and its page said the office was "not covered
    here" (rule 19). Read 2026-11-11 from the Commission's sample ballot, the
    same file its governor's list is read from, and the Compiler of Laws'
    Title 5, ch. 30."""

    SAMPLE = "https://drive.google.com/file/d/1RKr3bLuivj8n0n29XKbQVHEgdUYwILMN/view?usp=sharing"
    LAW = "https://col.guamcourts.gov/sites/default/files/05gc030_2026-10-26.pdf"
    # The ballot's column, in its own order: no party beside any of them.
    ROWS = ["TYDINGCO, Phillip James", "PAULUHN, Jordan Lawrence Evangelista",
            "FISHER, Thomas Joseph", "SANTOS, Peter John", "MOYLAN, Douglas B."]

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")
        cls.payload, cls.problems = stategov.build(".")

    def test_the_ballot_table_puts_the_office_on_the_ballot(self):
        selection, up, note, source = ballot2026.TERRITORIES["GU"]["ag"]
        self.assertEqual((selection, up), ("elected", True))
        self.assertTrue(note.startswith("4-year term;"), note)
        self.assertIn("5 GCA s.30101", note)
        self.assertEqual(source, self.SAMPLE)

    def test_the_list_is_the_commissions_sample_ballot(self):
        from kyc import voting_dates
        o = statewide.office(self.cache, "GU", "ag")
        self.assertEqual(o["list"]["url"], self.SAMPLE)
        # The governor's list is read from the same file.
        self.assertEqual(o["list"]["url"], statewide.office(self.cache, "GU", "governor")["list"]["url"])
        self.assertEqual((o["list"]["by"], o["list"]["kind"], o["list"]["read"]),
                         ("Guam Election Commission", "sample ballot", "2026-11-11"))
        self.assertTrue(statewide.official(o["list"]["url"], "GU")[0])
        self.assertFalse(statewide.not_the_states(o["list"]))
        self.assertFalse(o["certified"])
        self.assertNotIn("certifiedQuote", o)
        self.assertFalse(voting_dates.official_source(o["list"]["url"], "MP")[0])

    def test_the_names_as_the_ballot_prints_them_and_no_party(self):
        o = statewide.office(self.cache, "GU", "ag")
        self.assertEqual([p["name"] for p in o["candidates"]], self.ROWS)
        quote = o["list"]["quote"]
        for i, name in enumerate(self.ROWS, 1):
            self.assertIn(f"{i}. {name}", quote)
        for person in o["candidates"]:
            self.assertIsNone(person["party"], person)
            self.assertFalse(person["writeIn"], person)
            self.assertIsNone(person["runningMate"], person)
        self.assertIn("declare no political party", o["notes"])
        shown = self.payload["states"]["GU"]["ballot2026"]["offices"]["ag"]["candidates"]
        self.assertEqual([c["name"] for c in shown["candidates"]],
                         ["Thomas Joseph Fisher", "Douglas B. Moylan",
                          "Jordan Lawrence Evangelista Pauluhn", "Peter John Santos",
                          "Phillip James Tydingco"])
        self.assertFalse([c for c in shown["candidates"] if "party" in c or "holder" in c])

    def test_the_holder_the_ballot_marks_is_not_named_on_the_page(self):
        o = statewide.office(self.cache, "GU", "ag")
        self.assertTrue(o["holderOnList"])
        self.assertEqual(o["holderResearched"], "Douglas B. Moylan")
        self.assertEqual([p["name"] for p in o["candidates"] if p["holder"]], ["MOYLAN, Douglas B."])
        self.assertIn("(Incumbent)", o["holderSource"]["quote"])
        # No roster read here lists Guam's attorney general, so the page reads
        # no holder line for one (rule 91) and marks no candidate the holder.
        state = self.payload["states"]["GU"]
        self.assertNotIn("ag", state)
        item = state["ballot2026"]["offices"]["ag"]
        self.assertNotIn("holderStatus", item)
        self.assertNotIn("outgoing", item)
        self.assertFalse(state_problems(self.problems, "GU ag"), self.problems)

    def test_the_new_term_begins_on_the_statutes_day(self):
        from kyc import terms_begin
        term = self.payload["states"]["GU"]["ballot2026"]["offices"]["ag"]["termBegins"]
        self.assertEqual((term["day"], term["kind"], term["source"]), ("2027-01-04", "on", self.LAW))
        self.assertTrue(term["counted"])
        self.assertEqual(term["cite"], "5 GCA s.30101")
        self.assertNotIn(("GU", "ag"), terms_begin.GAPS)
        quotes = [q for _source, qs in terms_begin.record_for("GU", "ag")["sources"] for q in qs]
        self.assertTrue(any("elected by the people of Guam for a term of four (4) years" in q
                            for q in quotes), quotes)


class TestTheDistrictsAttorneyGeneral(unittest.TestCase):
    """The District of Columbia elects its attorney general, and the Board of
    Elections' 2026 sample ballots printed two candidates for it, while every
    page named the office among "the District's own contests ... which this
    site does not list" (rule 19). The District elects a mayor, not a
    governor, so its record is its own (ballot2026.DISTRICT, stategov's
    `district`), never a state's or a territory's (rule 75). Read 2026-11-11
    from the Board's sample ballots and ballot access page."""

    BALLOT = ("https://www.dcboe.org/getContentAsset/6190836f-7916-4ce3-a985-5c675ccc941e/"
              "5ebbd046-860b-4ee1-81c8-43d0e3bc446e/Ward2478C.pdf?language=en")

    @classmethod
    def setUpClass(cls):
        cls.cache = statewide.load(".")
        cls.payload, cls.problems = stategov.build(".")

    def test_the_list_is_the_boards_sample_ballot(self):
        o = statewide.office(self.cache, "DC", "ag")
        self.assertEqual(o["list"]["url"], self.BALLOT)
        self.assertEqual((o["list"]["by"], o["list"]["kind"], o["list"]["read"]),
                         ("District of Columbia Board of Elections", "sample ballot", "2026-11-11"))
        self.assertTrue(statewide.official(o["list"]["url"], "DC")[0])
        self.assertFalse(o["certified"])
        self.assertNotIn("writeInList", o)
        self.assertIn("names no one for Attorney General", o["notes"])
        # The cache holds exactly the offices the table puts on the ballot.
        self.assertEqual(sorted(self.cache["states"]["DC"]["offices"]), ["ag"])

    def test_the_names_and_parties_as_the_ballot_prints_them(self):
        o = statewide.office(self.cache, "DC", "ag")
        self.assertEqual([(p["name"], p["party"]) for p in o["candidates"]],
                         [("Manuel Rivera", "Republican"), ("Brian L. Schwalb", "Democratic")])
        for name in ("Manuel Rivera Republican", "Brian L. Schwalb Democratic"):
            self.assertIn(name, o["list"]["quote"])
        self.assertTrue(o["list"]["quote"].startswith("ATTORNEY GENERAL FOR THE DISTRICT OF COLUMBIA"))

    def test_its_record_is_the_districts_own(self):
        self.assertNotIn("DC", self.payload["states"])
        record = self.payload["district"]["DC"]
        self.assertTrue(record["district"])
        self.assertEqual(sorted(record["ballot2026"]["offices"]), ["ag"])
        item = record["ballot2026"]["offices"]["ag"]
        self.assertTrue(item["up"])
        self.assertEqual(item["candidates"]["source"],
                         "the District of Columbia Board of Elections’ sample ballot")
        self.assertEqual([c["name"] for c in item["candidates"]["candidates"]],
                         ["Manuel Rivera", "Brian L. Schwalb"])
        # No roster read here names the holder: no holder line, nobody marked.
        self.assertNotIn("holderStatus", item)
        self.assertNotIn("outgoing", item)
        self.assertFalse([c for c in item["candidates"]["candidates"] if c.get("holder")])
        self.assertFalse(state_problems(self.problems, "DC "), self.problems)
        # The governors' count is the states' entries', and the District holds none.
        self.assertEqual(stategov.stats(self.payload)["governors"], len(self.payload["states"]))

    def test_the_holder_is_recorded_from_the_office_but_not_shown(self):
        o = statewide.office(self.cache, "DC", "ag")
        self.assertTrue(o["holderOnList"])
        self.assertEqual(o["holderResearched"], "Brian L. Schwalb")
        self.assertTrue(o["holderSource"]["url"].startswith("https://oag.dc.gov/"))
        self.assertIn("second independent elected attorney general", o["holderSource"]["quote"])

    def test_the_new_terms_day_is_a_gap_until_a_person_reads_the_code(self):
        from kyc import terms_begin
        self.assertIsNone(terms_begin.record_for("DC", "ag"))
        why, source = terms_begin.GAPS[("DC", "ag")]
        self.assertIn("code.dccouncil.gov", why)
        self.assertIn("1-204.35", why)
        self.assertTrue(source.startswith("https://www.dcboe.org/"))
        self.assertNotIn("termBegins", self.payload["district"]["DC"]["ballot2026"]["offices"]["ag"])
        self.assertIn(("DC", "ag"), terms_begin.up_offices())


class TestTheListsPartyKeys(unittest.TestCase):
    """Rule 91: a code a list prints is spelled out from the list's own key
    or statute. Arizona's listing prints REP, DEM, GRN, NOL and PND with no
    key; the Secretary of State's own party-preference key spells them, and
    keeps "Party Not Designated" apart from "Independent"."""

    def test_arizonas_codes_from_the_secretary_of_states_key(self):
        words = statewide.party_words
        self.assertEqual(words("AZ", "GRN"), "Green")
        self.assertEqual(words("AZ", "NOL"), "No Labels")
        self.assertEqual(words("AZ", "PND"), "Party Not Designated")
        self.assertEqual(words("AZ", "IND"), "Independent")
        self.assertEqual(words("AZ", "LBT"), "Libertarian")
        self.assertEqual(words("AZ", "REP"), "Republican")
        self.assertEqual(words("AZ", "DEM"), "Democratic")
        self.assertNotEqual(words("AZ", "PND"), words("AZ", "IND"))

    def test_a_code_is_one_lists_own(self):
        # Arizona's key is Arizona's: another list's "PND" is not spelled out
        # from it, and problems() refuses it.
        self.assertEqual(statewide.party_words("NV", "PND"), "PND")
        cache = statewide.load(".")
        broken = copy.deepcopy(cache)
        broken["states"]["NV"]["offices"]["governor"]["candidates"][0]["party"] = "PND"
        self.assertTrue([p for p in statewide.problems(broken) if "is a code" in p])

    def test_without_its_key_arizonas_list_fails(self):
        with mock.patch.dict(statewide.PARTY_CODES, {"AZ": {}}):
            found = [p for p in statewide.problems(statewide.load(".")) if p.startswith("AZ ")]
        self.assertTrue([p for p in found if "'PND'" in p], found)
        self.assertTrue([p for p in found if "'NOL'" in p], found)
        self.assertTrue([p for p in found if "'GRN'" in p], found)


class TestHolderStatus(unittest.TestCase):
    """Rule 79: "not running" is the list's word, for whoever holds the
    office now; "on the list" only where the list's own holder is them."""

    def test_a_holder_the_list_does_not_name(self):
        status, problem = statewide.holder_status("GA", "governor", office(), "Brian Kemp")
        self.assertIsNone(problem)
        self.assertEqual(status["why"], "not-listed")
        self.assertEqual(status["text"], "Brian Kemp is not among the candidates for this office")
        # The document named as what it is.
        self.assertEqual((status["source"], status["cite"]),
                         (LIST, "the Georgia Secretary of State’s candidate list"))

    def test_a_holder_on_the_list_is_on_it_never_running_for_re_election(self):
        entry = office(holderResearched="Pat Example", holderOnList=True)
        entry["candidates"][0]["holder"] = True
        status, problem = statewide.holder_status("GA", "governor", entry, "Pat Example")
        self.assertIsNone(problem)
        self.assertEqual(status["why"], "listed")
        self.assertNotIn("re-election", status["text"])
        self.assertEqual(status["text"], "Pat Example is among the candidates for this office")

    def test_a_list_is_never_called_certified_by_the_holder_line(self):
        entry = office()
        entry["list"]["kind"] = "official sample ballot"
        status, _ = statewide.holder_status("GA", "governor", entry, "Brian Kemp")
        self.assertNotIn("certified", status["text"] + status["cite"])
        self.assertEqual(status["cite"], "the Georgia Secretary of State’s official sample ballot")

    def test_a_holder_spelled_with_a_hyphen_is_still_found(self):
        # A carrier the list writes "Kim-Varet" is never read as absent for
        # a holder the roster writes "Kim Varet": unsettled, not "not listed".
        entry = office(holderResearched="Jane Kim Varet")
        entry["candidates"][0].update(name="Jane Kim-Varet", surname="Kim-Varet")
        status, problem = statewide.holder_status("GA", "governor", entry, "Jane Kim Varet")
        self.assertIsNone(status)
        self.assertIn("may or may not be", problem)

    def test_a_holders_own_record_is_the_source(self):
        entry = office(holderResearched="Pat Example", holderOnList=True)
        entry["candidates"][0].update(holder=True, record="https://sos.ga.gov/record/1")
        status, _ = statewide.holder_status("GA", "governor", entry, "Pat Example")
        self.assertEqual(status["source"], "https://sos.ga.gov/record/1")

    def test_a_namesake_settles_nothing(self):
        # A candidate carrying the holder's surname whom the list does not
        # mark as the holder: never guessed either way (rule 25).
        entry = office()
        entry["candidates"][0]["name"] = "Pat Kemp"
        status, problem = statewide.holder_status("GA", "governor", entry, "Brian Kemp")
        self.assertIsNone(status)
        self.assertIn("may or may not be Brian Kemp", problem)

    def test_a_recorded_namesake_is_set_aside_for_that_holder_only(self):
        entry = office(namesakes={"Pat Kemp": "a different given name"})
        entry["candidates"][0]["name"] = "Pat Kemp"
        status, _ = statewide.holder_status("GA", "governor", entry, "Brian Kemp")
        self.assertEqual(status["why"], "not-listed")
        status, problem = statewide.holder_status("GA", "governor", entry, "Chris Kemp")
        self.assertIsNone(status)
        self.assertIn("read with Brian Kemp", problem)

    def test_a_marked_holder_with_another_given_name_needs_an_evidenced_form(self):
        entry = office(holderResearched="Joe Example", holderOnList=True)
        entry["candidates"][0].update(name="Example, Joseph", holder=True)
        status, problem = statewide.holder_status("GA", "governor", entry, "Joe Example")
        self.assertIsNone(status)
        self.assertTrue(problem)
        with mock.patch.dict("kyc.overrides.STATEWIDE_NAME_FORMS",
                             {("GA", "governor", "Joe Example"): ("Example, Joseph", "evidence")}):
            status, problem = statewide.holder_status("GA", "governor", entry, "Joe Example")
        self.assertEqual(status["why"], "listed")

    def test_a_new_holder_is_still_read_against_the_list(self):
        # The list was read for Brian Kemp; someone else holding the office
        # is not on it either, and the change is reported.
        status, problem = statewide.holder_status("GA", "governor", office(), "Chris Carr")
        self.assertEqual(status["why"], "not-listed")
        self.assertIn("read with Brian Kemp", problem)


class TestHolderLine(unittest.TestCase):

    def test_a_term_limit_stays_beside_the_list(self):
        status, problem = stategov.holder_line("FL", "governor", "Ron DeSantis", 2,
                                               office(holderResearched="Ron DeSantis"))
        self.assertIsNone(problem)
        self.assertEqual(status["why"], "term-limit")
        self.assertEqual(status["text"], "Ron DeSantis is term-limited")
        self.assertEqual(status["then"]["text"], "is not among the candidates for this office")

    def test_a_term_limited_holder_the_list_names_is_shown_as_neither(self):
        entry = office(holderResearched="Ron DeSantis", holderOnList=True)
        entry["candidates"][0].update(name="Ron DeSantis", surname="DeSantis", holder=True)
        status, problem = stategov.holder_line("FL", "governor", "Ron DeSantis", 2, entry)
        self.assertEqual(status["why"], "unchecked")
        self.assertIn("neither is shown", problem)

    def test_no_list_falls_back_to_the_table(self):
        status, _ = stategov.holder_line("MN", "governor", "Pat Holder", 2, None)
        self.assertEqual(status["why"], "unchecked")


class TestThePage(unittest.TestCase):

    def test_printed_names_first_then_write_ins_each_by_surname(self):
        entry = office()
        entry["candidates"] += [
            {"name": "Ann Zed", "surname": "Zed", "party": "WRI", "runningMate": None,
             "writeIn": True, "holder": False},
            {"name": "Bo Able", "surname": "Able", "party": None, "runningMate": None,
             "writeIn": True, "holder": False},
        ]
        page = statewide.for_page("GA", entry)
        self.assertEqual([p["name"] for p in page["candidates"]],
                         ["Pat Example", "Lee Sample", "Bo Able", "Ann Zed"])
        # A write-in's "party" that only says it is a write-in is dropped.
        self.assertNotIn("party", page["candidates"][3])
        self.assertEqual(page["candidates"][0]["party"], "Republican")
        self.assertEqual(page["by"], "Georgia Secretary of State")
        self.assertEqual(page["source"], "the Georgia Secretary of State’s candidate list")

    def test_write_ins_are_certified_only_by_their_own_documents_title(self):
        # Georgia's main list is not marked certified; its write-in list is
        # titled "Final List of Certified Write-In Candidates", so the search
        # may say "certified" of the write-ins alone. Arizona's, Maine's,
        # Texas's and Wisconsin's say no such thing (PR #144 review).
        cache = statewide.load(".")
        seen = {}
        for code, state in cache["states"].items():
            for key, entry in state["offices"].items():
                if entry.get("writeInList") and any(p.get("writeIn") for p in entry["candidates"]):
                    page = statewide.for_page(code, entry)
                    seen[(code, key)] = (bool(page["certified"]),
                                         bool(page["writeIns"].get("certified")))
        self.assertEqual(seen[("GA", "governor")], (False, True))
        for where, (main, write_ins) in seen.items():
            if where != ("GA", "governor"):
                self.assertFalse(write_ins, where)
        # The cache's own words around the quoted title never count.
        self.assertFalse(statewide.write_ins_certified(
            {"title": "Certified by nobody: Example County, 'Write-in list'"}))
        self.assertTrue(statewide.write_ins_certified(
            {"title": "Example, 'List of Certified Write-In Candidates' (1/1/26)"}))

    def test_the_lists_own_form_stays_beside_the_name_shown(self):
        entry = office()
        entry["candidates"][0].update(name="EXAMPLE, PAT", runningMate="DOE, JAN")
        entry["candidates"].append({"name": "James", "surname": "James", "party": None,
                                    "runningMate": None, "writeIn": False, "holder": False})
        rows = {p["name"]: p for p in statewide.for_page("GA", entry)["candidates"]}
        self.assertEqual(rows["Pat Example"]["printed"], "EXAMPLE, PAT")
        self.assertEqual(rows["Pat Example"]["runningMate"], "Jan Doe")
        self.assertNotIn("printed", rows["Lee Sample"])
        # Massachusetts prints its independent ticket by surnames only.
        self.assertTrue(rows["James"]["surnameOnly"])

    def test_the_build_lists_every_office_on_the_ballot(self):
        # The holder line is the page's only until the election
        # (stategov.holder_line's *after*), so the build is asked as it stood
        # before it, whatever day the data is from: read on today's, an
        # unsettled line went unreported and the test failed the refresh of
        # 2026-12-08, the day after Alaska's new governor, on its list but not
        # the holder it was read for, took office.
        with mock.patch.object(share, "post_election", return_value=None):
            payload, problems = stategov.build(".")
        # After the election the same line is no problem for a person to
        # settle: nothing says "may or may not be", and no line changes.
        with mock.patch.object(share, "post_election", return_value=True):
            after, after_problems = stategov.build(".")
        self.assertFalse([p for p in after_problems if "may or may not be" in p])
        for code, state in payload["states"].items():
            for key, item in ((state.get("ballot2026") or {}).get("offices") or {}).items():
                self.assertEqual(item.get("holderStatus"),
                                 after["states"][code]["ballot2026"]["offices"][key]
                                 .get("holderStatus"), (code, key))
        for code, state in payload["states"].items():
            for key, item in ((state.get("ballot2026") or {}).get("offices") or {}).items():
                if not item["up"]:
                    self.assertNotIn("candidates", item, (code, key))
                    continue
                self.assertTrue(item["candidates"]["candidates"], (code, key))
                for person in item["candidates"]["candidates"]:
                    # The list's words, and a photograph only with whose it is
                    # (rule 91, the owner's decision of 2026-10-19): never a
                    # figure or a profile id (rules 24, 25, 27). A heavy one is
                    # drawn as the smaller copy made here (rule 101,
                    # ``photoCopy``): an election office's guide's, hosted
                    # here, can be (kyc/guide_photos.py).
                    # A candidate for governor also carries the overlay's id,
                    # the article the race's article links for them (rule 33)
                    # and the offices two sources agree on (rule 69), what the
                    # race's article was found to link (``articleNone``, the
                    # day read), and the member of Congress an evidenced entry
                    # ties them to: never money or a platform.
                    self.assertLessEqual(set(person), {"name", "party", "runningMate",
                                                       "ballotName", "writeIn", "holder",
                                                       "printed", "surnameOnly", "record",
                                                       "photo", "photoCredit", "photoCopy",
                                                       "id", "wikipedia", "politicalHistory",
                                                       "articleNone", "articleRead", "member",
                                                       # that member no longer seated
                                                       "memberFormer",
                                                       # where the race's result as this
                                                       # site has checked it names them
                                                       # (rule 107: governor only)
                                                       "result"})
                    if person.get("result"):
                        self.assertEqual(key, "governor")
                        self.assertIn(person["result"], ("elected", "defeated", "runoff"))
                    if key == "governor":
                        self.assertEqual(person["id"], statewide.candidate_id(code, person["name"]))
                    else:
                        self.assertNotIn("id", person)
                    if person.get("photoCopy"):
                        self.assertEqual(person["photoCopy"]["of"], person["photo"], person)
                    self.assertEqual("photo" in person, bool((person.get("photoCredit") or {})
                                                             .get("by") or (person.get(
                                                                 "photoCredit") or {}).get(
                                                                 "licence")), person)
                    self.assertFalse(person.get("writeIn") and person.get("photo"), person)
                    # Never a name in capitals (rule 77), never a party code.
                    self.assertNotEqual(person["name"], person["name"].upper(), person)
                    self.assertNotIn(",", person["name"].split("(")[0], person)
                # With a list in hand, "not checked" is said only where the
                # list did not settle the holder, and the build says why.
                status = item.get("holderStatus") or {}
                if status.get("why") == "unchecked":
                    self.assertTrue([p for p in problems if p.startswith(f"{code} {key}:")],
                                    (code, key))



class TestMembersOnAList(unittest.TestCase):
    """A sitting member whose name a statewide list carries is a lead, never
    a join (rule 25): Amy Klobuchar was on Minnesota's governor ballot while
    her profile said nothing of it (PR #109 review)."""

    MEMBER = {"bioguide": "X000001", "state": "GA", "name": "Pat Example",
              "nameParts": {"first": "Pat", "last": "Example", "official_full": "Pat Example"}}

    def cache(self):
        return {"states": {"GA": {"offices": {"governor": office()}}}}

    def test_a_member_on_a_list_with_no_note_is_a_lead(self):
        leads = statewide.member_leads(self.cache(), [self.MEMBER], set())
        self.assertEqual(len(leads), 1)
        self.assertIn("X000001", leads[0])

    def test_a_noted_member_or_another_state_is_not(self):
        self.assertEqual(statewide.member_leads(self.cache(), [self.MEMBER], {"X000001"}), [])
        self.assertEqual(statewide.member_leads(self.cache(), [dict(self.MEMBER, state="AL")],
                                                set()), [])

    def test_a_namesake_with_another_given_name_is_not(self):
        other = dict(self.MEMBER, name="Chris Example",
                     nameParts={"first": "Chris", "last": "Example"})
        self.assertEqual(statewide.member_leads(self.cache(), [other], set()), [])

    def test_every_member_on_the_lists_is_noted(self):
        import json
        from kyc import cycle, overrides
        with open("congress_snapshot.json", encoding="utf-8") as handle:
            snapshot = json.load(handle)
        if cycle.snapshot_congress(snapshot) >= cycle.electing_congress():
            self.skipTest("the lists are the 2026 campaign's")
        self.assertEqual(statewide.member_leads(statewide.load("."), snapshot["legislators"],
                                                set(overrides.OTHER_OFFICE_NOMINEES)), [])


if __name__ == "__main__":
    unittest.main()
