"""Tests for prediction-market prices and polling averages (kyc/odds.py).

A price or a poll shown against the wrong race looks entirely normal on the
page, so most of these pin attribution: which seat a market is about, which
people a label names, and which table on a page is the November matchup.
"""

import datetime
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kyc import emit, odds, validate  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")

RACES = [
    {"id": "S-TX-2026", "chamber": "Senate", "state": "TX", "district": None},
    {"id": "S-KY-2026", "chamber": "Senate", "state": "KY", "district": None},
    {"id": "S-LA-2026", "chamber": "Senate", "state": "LA", "district": None},
    {"id": "S-VA-2026", "chamber": "Senate", "state": "VA", "district": None},
    {"id": "S-WV-2026", "chamber": "Senate", "state": "WV", "district": None},
    {"id": "H-CA-22-2026", "chamber": "House", "state": "CA", "district": 22},
    {"id": "H-CA-03-2026", "chamber": "House", "state": "CA", "district": 3},
    {"id": "H-AK-00-2026", "chamber": "House", "state": "AK", "district": 0},
]
INDEX = odds.race_index(RACES)


def kalshi_senate(ticker, question, rule_state, label, price, party="Republican party"):
    return {"ticker": ticker, "status": "active", "title": question,
            "rules_primary": f"If a representative of the {party} is sworn in as a Senator of "
                             f"{rule_state} for the term beginning in 2027, then the market "
                             "resolves to Yes.",
            "yes_sub_title": label, "subtitle": f"{party}:: {party}",
            "last_price_dollars": str(price), "yes_bid_dollars": None, "yes_ask_dollars": None,
            "volume_fp": "100"}


def kalshi_house(ticker, asked, ruled, label, price, party="Democratic"):
    return {"ticker": ticker, "status": "active",
            "title": f"Will {party} win the House race for {asked}?",
            "rules_primary": f"If the House member sworn in for {ruled} for the term beginning in "
                             f"2027 is a member of the {party} Party, then the market resolves to Yes.",
            "yes_sub_title": label, "subtitle": "", "last_price_dollars": str(price),
            "yes_bid_dollars": None, "yes_ask_dollars": None, "volume_fp": "100"}


class TestKalshiAttribution(unittest.TestCase):
    """A market belongs to the seat its own question and rules name."""

    def test_a_ticker_that_says_one_state_cannot_place_another_states_race(self):
        # SENATELA-26 is Kentucky's race on Kalshi, labelled with Kentucky's
        # nominees; Louisiana's lives under KXSENATELA.
        event = {"event_ticker": "SENATELA-26", "sub_title": "In 2026", "markets": [
            kalshi_senate("SENATELA-26-R", "Will Republicans win the Senate race in Kentucky?",
                          "Kentucky", "Andy Barr", 0.958),
            kalshi_senate("SENATELA-26-D", "Will Democratics win the Senate race in Kentucky?",
                          "Kentucky", "Charles Booker", 0.034, party="Democratic party")]}
        race, record = odds.kalshi_market(event, "SENATELA", INDEX)
        self.assertEqual(race, "S-KY-2026")
        self.assertEqual([(o["label"], o["party"]) for o in record["outcomes"]],
                         [("Andy Barr", "r"), ("Charles Booker", "d")])

    def test_a_question_and_rules_that_disagree_place_it_nowhere(self):
        market = kalshi_senate("X-26-R", "Will Republicans win the Senate race in Texas?",
                               "Louisiana", "Ken Paxton", 0.4)
        race, note = odds.kalshi_place(market, INDEX)
        self.assertIsNone(race)
        self.assertIn("asks about S-TX-2026 but resolves on S-LA-2026", note)

    def test_west_virginia_is_not_virginia(self):
        self.assertEqual(odds.senate_race("the Senate race in West Virginia", INDEX), "S-WV-2026")
        self.assertEqual(odds.senate_race("the Senate race in Virginia", INDEX), "S-VA-2026")

    def test_a_house_market_is_placed_by_the_district_its_question_and_rules_name(self):
        market = kalshi_house("HOUSECA3-26-D", "CA-3", "CA-03", "Ami Bera", 0.97)
        self.assertEqual(odds.kalshi_place(market, INDEX), ("H-CA-03-2026", None))
        moved = kalshi_house("X-26-D", "CA-22", "CA-03", "Someone", 0.5)
        race, note = odds.kalshi_place(moved, INDEX)
        self.assertIsNone(race)
        self.assertIn("asks about H-CA-22-2026 but resolves on H-CA-03-2026", note)

    def test_an_at_large_seat_answers_to_al_00_and_01(self):
        for code in ("AL", "00", "01"):
            self.assertEqual(odds.house_race("AK", code, INDEX), "H-AK-00-2026", code)
        self.assertIsNone(odds.house_race("CA", "99", INDEX))     # not on the ballot here

    def test_a_market_with_no_last_trade_takes_the_middle_of_its_spread(self):
        market = kalshi_senate("T-26-R", "Will Republicans win the Senate race in Texas?",
                               "Texas", "Ken Paxton", None)
        market.update(last_price_dollars=None, yes_bid_dollars="0.36", yes_ask_dollars="0.40")
        other = kalshi_senate("T-26-D", "Will Democratics win the Senate race in Texas?",
                              "Texas", "James Talarico", 0.62, party="Democratic party")
        race, record = odds.kalshi_market({"event_ticker": "T-26", "markets": [market, other]},
                                          "T", INDEX)
        self.assertEqual(record["outcomes"][1]["price"], 0.38)

    def test_only_the_2026_contest(self):
        self.assertTrue(odds._is_2026({"sub_title": "In 2026", "event_ticker": "SENATETX-26"}))
        self.assertTrue(odds._is_2026({"event_ticker": "KXSENATELA-26NOV"}))
        self.assertTrue(odds._is_2026({"sub_title": "AL-01", "event_ticker": "KXHOUSERACE-AL01-26"}))
        self.assertFalse(odds._is_2026({"sub_title": "In 2028", "event_ticker": "SENATEGA-28"}))

    def test_series_are_found_by_ticker_or_title_but_never_a_primary(self):
        self.assertTrue(odds._race_series({"ticker": "SENATEAL", "title": "Alabama"}))
        self.assertTrue(odds._race_series({"ticker": "HOUSECA3", "title": "House CA3"}))
        self.assertTrue(odds._race_series({"ticker": "KXHOUSERACE", "title": "House Race Winner?"}))
        self.assertFalse(odds._race_series({"ticker": "KXSENATEFLD",
                                            "title": "Florida Democratic Senate nominee"}))
        self.assertFalse(odds._race_series({"ticker": "KXHOUSEEXPEL",
                                            "title": "How many House members will be expelled?"}))


class TestPolymarket(unittest.TestCase):
    def market(self, title, question, price, active=True):
        return {"groupItemTitle": title, "question": question, "active": active,
                "closed": False, "outcomePrices": json.dumps([str(price), str(1 - price)])
                if price is not None else None, "bestBid": None, "bestAsk": None, "volume": "10"}

    def test_placeholders_are_not_outcomes_and_parties_are_read_from_the_market(self):
        event = {"slug": "texas-senate-election-winner", "title": "Texas Senate Election Winner",
                 "markets": [
                     self.market("James Talarico (D)", "Will the Democrats win the Texas Senate "
                                 "race in 2026?", 0.605),
                     self.market("Ken Paxton (R)", "Will the Republicans win the Texas Senate "
                                 "race in 2026?", 0.385),
                     self.market("Person A", "Will Person A win?", None, active=False)]}
        record = odds.polymarket_market(event)
        self.assertEqual([(o["label"], o["party"], o["price"]) for o in record["outcomes"]],
                         [("James Talarico (D)", "d", 0.605), ("Ken Paxton (R)", "r", 0.385)])
        self.assertEqual(record["url"], "https://polymarket.com/event/texas-senate-election-winner")

    def test_a_party_named_as_a_party_is_coloured_as_one(self):
        control = {"slug": "which-party-will-win-the-senate-in-2026", "title": "Which party?",
                   "markets": [self.market("Democratic Party", "Will the Democratic Party "
                                           "control the Senate?", 0.645),
                               self.market("Republican Party", "Will the Republican Party "
                                           "control the Senate?", 0.355)]}
        self.assertEqual([o["party"] for o in odds.polymarket_market(control)["outcomes"]],
                         ["d", "r"])

    def test_events_are_placed_when_title_and_description_agree(self):
        house = {"slug": "ca-22", "title": "CA-22 House Election Winner",
                 "description": "This market will resolve according to the party of the candidate "
                                "who wins the CA-22 congressional district seat."}
        self.assertEqual(odds.polymarket_place(house, INDEX), ("H-CA-22-2026", None))
        split = dict(house, description="... wins the CA-03 congressional district seat.")
        race, note = odds.polymarket_place(split, INDEX)
        self.assertIsNone(race)
        self.assertIn("do not name one seat", note)
        senate = {"slug": "texas", "title": "Texas Senate Election Winner",
                  "description": "the winner of the 2026 midterm Texas U.S. Senate election"}
        self.assertEqual(odds.polymarket_place(senate, INDEX), ("S-TX-2026", None))
        self.assertEqual(odds.polymarket_place({"title": "Which party wins?"}, INDEX), (None, None))


TABLE = """{| class="wikitable sortable"
!Source of poll<br>aggregation
! Dates<br />administered
! Dates<br />updated
! style="width:100px;" |Ken<br />Paxton (R)
! style="width:100px;" |James<br />Talarico (D)
! style="width:100px;" |Other/<br />Undecided{{Efn|name=calculated}}
! Margin
|-
|[[270toWin]]<ref name="270toWin">{{cite web|title=2026 Polls|url=https://www.270towin.com/2026-senate-polls/texas|website=[[270toWin]]}}</ref>
|September 15–28, 2026<!--publication dates-->
|October 2, 2026
|45.6%
|{{party shading/Democratic}} |'''48.6%'''
|5.8%
|{{party shading/Democratic}} |'''Talarico +3.0%'''
|-
|[[Silver Bulletin]]<ref name="silver"/>
|through September 30, 2026
|October 1, 2026
|45.3%
|{{party shading/Democratic}}|'''48.7%'''
|6.0%
|{{party shading/Democratic}}|'''Talarico +3.4%'''
|}"""

PAGE = ("== Republican primary ==\n=== Polling ===\n'''Aggregate polls'''\n"
        + TABLE.replace("Ken<br />Paxton (R)", "John<br />Cornyn").replace(
            "James<br />Talarico (D)", "Wesley<br />Hunt")
        + "\n== General election ==\n=== Polling ===\n'''Aggregate polls'''\n" + TABLE
        + "\n== References ==\n")

PEOPLE = [{"id": "FEC_P", "name": "Ken Paxton", "party": "Republican"},
          {"id": "FEC_T", "name": "James Talarico", "party": "Democrat"}]


class TestPollingAverages(unittest.TestCase):
    def test_the_general_election_table_is_read_as_the_page_wrote_it(self):
        table = odds.aggregate_table(odds.general_election(PAGE))
        rows, reason = odds.parse_aggregates(table, PEOPLE)
        self.assertIsNone(reason)
        self.assertEqual(rows[0]["aggregator"], "270toWin")
        self.assertEqual(rows[0]["url"], "https://www.270towin.com/2026-senate-polls/texas")
        self.assertEqual([(r["label"], r["party"], r["pct"]) for r in rows[0]["results"]],
                         [("Ken Paxton (R)", "r", 45.6), ("James Talarico (D)", "d", 48.6)])
        self.assertEqual((rows[0]["updated"], rows[0]["other"], rows[0]["margin"]),
                         ("October 2, 2026", 5.8, "Talarico +3.0%"))
        # A named reference with nothing in it gives no link, not a wrong one.
        self.assertEqual((rows[1]["aggregator"], rows[1]["url"]), ("Silver Bulletin", None))

    def test_a_table_about_other_people_is_not_this_race(self):
        primary = odds.aggregate_table(PAGE)       # the first table is the primary's
        rows, reason = odds.parse_aggregates(primary, PEOPLE)
        self.assertIsNone(rows)
        self.assertIn("names nobody in the race", reason)

    def test_no_general_election_section_no_table(self):
        self.assertEqual(odds.aggregate_table(odds.general_election("== Background ==\n")), "")


class TestCheckedOutcomes(unittest.TestCase):
    def test_a_label_naming_someone_else_of_a_known_party_is_a_conflict(self):
        # Kalshi's Louisiana page was Kentucky's: "Andy Barr" where this site
        # knows the Republican.
        people = PEOPLE
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Andy Barr", "party": "r", "price": 0.96},
            {"label": "Republican party", "party": "r", "price": 0.5}]}, people)
        self.assertEqual((out[0]["label"], out[0]["marketLabel"], out[0]["mismatch"],
                          out[0]["conflict"]), ("Republican party", "Andy Barr", True, True))
        self.assertNotIn("mismatch", out[1])

    def test_a_nominee_too_small_for_a_profile_is_shown_as_the_party_not_flagged(self):
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Robin Littau (R)", "party": "r", "price": 0.03}]},
            [{"id": "FEC_D", "name": "Audrey Denney", "party": "Democrat"}])
        self.assertEqual((out[0]["label"], out[0]["mismatch"], out[0]["conflict"]),
                         ("Republican party", True, False))

    def test_a_nominee_the_results_page_lists_counts_as_in_the_race(self):
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Bernadette Greene-Placentia", "party": "d", "price": 0.2}]},
            PEOPLE + [{"name": "Bernadette Greene-Placentia"}])
        self.assertNotIn("mismatch", out[0])

    def test_a_label_naming_two_people_still_names_someone_in_the_race(self):
        # Alaska's race holds Dan Sullivan and a different Daniel J Sullivan.
        people = [{"id": "S001198", "name": "Dan Sullivan", "party": "Republican"},
                  {"id": "FEC_S6AK00326", "name": "Daniel J Sullivan", "party": "Republican"},
                  {"id": "FEC_X", "name": "Mary Peltola", "party": "Democrat"}]
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Sen. Dan Sullivan", "party": None, "price": 0.28},
            {"label": "Mary Peltola", "party": None, "price": 0.71}]}, people)
        self.assertEqual([(o.get("mismatch"), o["party"]) for o in out],
                         [(None, "r"), (None, "d")])


# ----------------------------------------------------------------- governors

GOV_RACES = RACES + [
    {"id": "G-GA-2026", "chamber": "Governor", "state": "GA", "district": None},
    {"id": "G-TX-2026", "chamber": "Governor", "state": "TX", "district": None},
    {"id": "G-AK-2026", "chamber": "Governor", "state": "AK", "district": None},
    {"id": "G-WV-2026", "chamber": "Governor", "state": "WV", "district": None},
]
GOV_INDEX = odds.race_index(GOV_RACES)
# The election office's list for Georgia's governor (odds.governor_races):
# a running mate as an alias of the ticket's nominee, a write-in marked.
def listed(*rows):
    """Rows as odds.governor_races writes them: the list's party key, and
    marked as an election office's list."""
    return [dict(row, partyKey=odds.list_party_key(row.get("party")), listed=True) for row in rows]


GA_LIST = listed({"name": "Rick Jackson", "party": "Republican"},
                 {"name": "Keisha Lance Bottoms", "party": "Democratic", "aliases": ["Pat Mate"]},
                 {"name": "David C. Byrne", "party": None, "writeIn": True})
# Alaska's list writes a party as the voter registered it (rule 91).
AK_LIST = listed({"name": "Dave Bronson", "party": "Registered Republican"},
                 {"name": "Bernadette Wilson", "party": "Registered Republican"},
                 {"name": "Jonathan Kreiss-Tomkins", "party": "Registered Democrat"},
                 {"name": "Ramadhani “Ram” Greer", "party": "Registered Libertarian"})
# Nevada's holds two Fords.
NV_LIST = listed({"name": "Joseph Lombardo", "party": "Republican"},
                 {"name": "Aaron D. Ford", "party": "Democratic"},
                 {"name": "Danielle Ford", "party": "Libertarian Party of Nevada"})


def kalshi_gov(ticker, question, rule_state, label, price, party="Democratic", rule=None):
    return {"ticker": ticker, "status": "active", "title": question,
            "rules_primary": rule or (f"If a representative of the {party} party is inaugurated as "
                                      f"the governor of {rule_state} pursuant to the 2026 election, "
                                      "then the market resolves to Yes."),
            "yes_sub_title": label, "subtitle": f"{party}:: {party} party",
            "last_price_dollars": str(price), "yes_bid_dollars": None, "yes_ask_dollars": None,
            "volume_fp": "100"}


class TestGovernorRaces(unittest.TestCase):
    """A market belongs to the race for governor its own question and rules
    name (rule 40), under an id of its own (G-<ST>-2026), and its labels are
    matched against the election office's list (rule 91)."""

    def test_the_id_scheme_never_collides_with_congress(self):
        self.assertEqual(odds.governor_race_id("GA"), "G-GA-2026")
        ids = odds.governor_ids()
        self.assertTrue(ids and all(i.startswith("G-") and i.endswith("-2026") for i in ids))
        self.assertFalse(any(i.startswith(("S-", "H-")) for i in ids))
        self.assertIn("G-GA-2026", ids)
        self.assertNotIn("G-VA-2026", ids)       # elected in 2025

    def test_a_question_and_rules_naming_the_same_governorship_place_it(self):
        market = kalshi_gov("GOVPARTYGA-26-D",
                            "Will the Democratic party win the governorship in Georgia", "Georgia",
                            "Keisha Lance Bottoms", 0.69)
        self.assertEqual(odds.kalshi_place(market, GOV_INDEX), ("G-GA-2026", None))
        # The candidate markets' wording.
        who = kalshi_gov("KXGOVAK-26-TBEG", "Who will win the governorship in Alaska?", "Alaska",
                         "Tom Begich", 0.4, rule="If Tom Begich is elected the governor of Alaska "
                         "pursuant to the election in 2026, then the market resolves to Yes.")
        self.assertEqual(odds.kalshi_place(who, GOV_INDEX), ("G-AK-2026", None))

    def test_a_question_naming_one_state_with_rules_naming_another_places_nowhere(self):
        market = kalshi_gov("GOVPARTYGA-26-D",
                            "Will the Democratic party win the governorship in Georgia", "Texas",
                            "Keisha Lance Bottoms", 0.69)
        race, note = odds.kalshi_place(market, GOV_INDEX)
        self.assertIsNone(race)
        self.assertIn("asks about G-GA-2026 but resolves on G-TX-2026", note)

    def test_west_virginias_governor_is_not_virginias(self):
        market = kalshi_gov("X", "Will the Republican party win the governorship in West Virginia",
                            "West Virginia", "Republican party", 0.9, party="Republican")
        self.assertEqual(odds.kalshi_place(market, GOV_INDEX), ("G-WV-2026", None))

    def test_a_senate_market_of_the_same_state_is_never_the_governors(self):
        senate = kalshi_senate("KXSENATEGA-26-D", "Will Democrats win the Senate race in Georgia?",
                               "Georgia", "Jon Ossoff", 0.55, party="Democratic party")
        race, _note = odds.kalshi_place(senate, GOV_INDEX)
        self.assertNotEqual(race, "G-GA-2026")
        # A combination market speaks of both: nowhere.
        combo = kalshi_gov("KXGASENGOVCOMBO-26", "Will the Democratic party win both the Senate "
                           "race and the governorship in Georgia?", "Georgia", "Both", 0.3)
        self.assertEqual(odds.kalshi_place(combo, GOV_INDEX), (None, None))

    def test_series_discovery_takes_the_governor_series_and_not_its_side_markets(self):
        self.assertTrue(odds._race_series({"ticker": "GOVPARTYGA", "title": "Georgia Governor"}))
        self.assertTrue(odds._race_series({"ticker": "KXGOVPARTYAK", "title": "Alaska Governor"}))
        self.assertTrue(odds._race_series({"ticker": "KXGOVCA", "title": "California Governor's race"}))
        for ticker, title in (("KXLTGOVID", "Lt. Gov in Idaho"), ("KXGOVORNOMR", "Gov OR Nom R"),
                              ("KXGASENGOVCOMBO", "Georgia Senate-Governor Combo"),
                              ("KXAPCALLWIGOV", "When will AP call the Wisconsin Governor election?"),
                              ("KXCLOSESTGOVERNOR", "closest governor's race"),
                              ("KXNVGOVNOTC", "Nevada Governor None of These Candidates vote share")):
            self.assertFalse(odds._race_series({"ticker": ticker, "title": title}), ticker)

    def test_a_polymarket_event_is_placed_when_title_and_description_agree(self):
        event = {"slug": "georgia-governor-winner-2026", "title": "Georgia Governor Election Winner",
                 "description": "This market will resolve according to the winner of the 2026 Georgia "
                                "gubernatorial election."}
        self.assertEqual(odds.polymarket_place(event, GOV_INDEX), ("G-GA-2026", None))
        split = dict(event, description="the winner of the 2026 Texas gubernatorial election")
        race, note = odds.polymarket_place(split, GOV_INDEX)
        self.assertIsNone(race)
        self.assertIn("do not name one governorship", note)
        # Another office's: the first read took "Georgia Lieutenant" for the state.
        lt = {"slug": "georgia-lieutenant-governor-election-winner-2026",
              "title": "Georgia Lieutenant Governor Election Winner",
              "description": "the winner of the 2026 Georgia lieutenant gubernatorial election"}
        self.assertEqual(odds.polymarket_place(lt, GOV_INDEX), (None, None))
        senate = {"slug": "georgia-senate", "title": "Georgia Senate Election Winner",
                  "description": "the winner of the 2026 Georgia U.S. Senate election"}
        self.assertNotEqual(odds.polymarket_place(senate, GOV_INDEX)[0], "G-GA-2026")

    def test_labels_are_matched_against_the_election_offices_list(self):
        market = {"outcomes": [
            {"label": "Keisha Lance Bottoms (D)", "party": "d", "price": 0.7},
            {"label": "Rick Jackson (R)", "party": "r", "price": 0.3},
            # A running mate's name names the ticket.
            {"label": "Pat Mate", "party": None, "price": 0.01},
            # A write-in is on the list.
            {"label": "David Byrne", "party": None, "price": 0.005},
            # A label naming nobody on the list: shown as its party, and a
            # conflict where the list has a candidate of that party.
            {"label": "Brian Kemp", "party": "r", "price": 0.02},
            {"label": "Republican party", "party": "r", "price": 0.3}]}
        out = odds.checked_outcomes(market, GA_LIST)
        self.assertFalse(out[0].get("mismatch"))
        self.assertFalse(out[1].get("mismatch"))
        self.assertFalse(out[2].get("mismatch"))
        self.assertEqual(out[2]["party"], "d")
        self.assertFalse(out[3].get("mismatch"))
        self.assertTrue(out[4]["mismatch"] and out[4]["conflict"])
        self.assertEqual((out[4]["label"], out[4]["marketLabel"]), ("Republican party", "Brian Kemp"))
        self.assertFalse(out[5].get("mismatch"))

    def test_a_poll_column_naming_nobody_on_the_list_is_not_this_race(self):
        table = TABLE.replace("Ken<br />Paxton (R)", "Rick<br />Jackson (R)").replace(
            "James<br />Talarico (D)", "Keisha Lance<br />Bottoms (D)")
        rows, reason = odds.parse_aggregates(table, GA_LIST)
        self.assertIsNone(reason)
        self.assertEqual([r["label"] for r in rows[0]["results"]],
                         ["Rick Jackson (R)", "Keisha Lance Bottoms (D)"])
        other = TABLE.replace("Ken<br />Paxton (R)", "Brian<br />Kemp (R)").replace(
            "James<br />Talarico (D)", "Keisha Lance<br />Bottoms (D)")
        rows, reason = odds.parse_aggregates(other, GA_LIST)
        self.assertIsNone(rows)
        self.assertIn("names nobody in the race", reason)

    def test_the_polls_are_read_from_the_races_own_article(self):
        self.assertEqual(odds.governor_page_title("GA"), "2026 Georgia gubernatorial election")
        asked = []

        def fetch(title):
            asked.append(title)
            return PAGE.replace("Ken<br />Paxton (R)", "Rick<br />Jackson (R)").replace(
                "James<br />Talarico (D)", "Keisha Lance<br />Bottoms (D)")

        found, notes = odds.fetch_polls([GOV_RACES[-4]], lambda race: GA_LIST, log=lambda m: None,
                                        fetch=fetch)
        self.assertEqual(asked, ["2026 Georgia gubernatorial election"])
        self.assertEqual(found["G-GA-2026"]["page"], "2026 Georgia gubernatorial election")
        self.assertEqual(notes, [])

    def test_governor_races_come_from_the_ballot_table_and_the_lists(self):
        races, people = odds.governor_races(ROOT)
        self.assertEqual([r["id"] for r in races], odds.governor_ids())
        self.assertTrue(all(r["chamber"] == "Governor" for r in races))
        ga = people["G-GA-2026"]
        self.assertTrue(any(p["name"] == "Keisha Lance Bottoms" and p["party"] == "Democratic" for p in ga))
        self.assertTrue(all(set(p) <= {"name", "party", "partyKey", "listed", "aliases", "writeIn",
                                         "runningMate"}
                            for p in ga))
        # Every list's party words key as the list means them: Alaska's
        # "Registered Republican" is a Republican (PR #195 review).
        # A short form only through its evidenced entry (rule 91).
        nv = [p for p in people["G-NV-2026"] if "Lombardo" in p["name"]]
        self.assertEqual(len(nv), 1)
        self.assertIn("Joe Lombardo", nv[0].get("aliases") or [])
        self.assertTrue(odds.named("Joe Lombardo (R)", people["G-NV-2026"]))
        ak = people["G-AK-2026"]
        self.assertTrue(ak and all(p["listed"] for p in ak))
        for p in ak + ga:
            party = p.get("party") or ""
            if "Republican" in party and ";" not in party:
                self.assertEqual(p["partyKey"], "r", p)
            if re.search(r"^(Registered )?Democrat", party):
                self.assertEqual(p["partyKey"], "d", p)

    def test_a_lists_party_words_key_as_the_list_means_them(self):
        for words, key in (("Republican", "r"), ("Registered Republican", "r"),
                           ("Republican Party", "r"), ("Democratic", "d"),
                           ("Registered Democrat", "d"), ("Democratic Party", "d"),
                           ("Democratic-Farmer-Labor", "d"), ("Democratic-NPL", "d"),
                           ("Democratic; Working Families", "d"),
                           ("Republican; Conservative", "r"),
                           ("Registered Libertarian", "i"), ("Libertarian Party of Nevada", "i"),
                           ("Independent", "i"), ("Party Not Designated", "i"),
                           ("Undeclared", "i"), (None, None), ("", None)):
            self.assertEqual(odds.list_party_key(words), key, words)
        self.assertEqual(odds._party_key(AK_LIST[0]), "r")

    def test_a_label_with_no_party_takes_its_persons_real_party(self):
        # Kalshi's candidate markets carry no party of their own.
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Bernadette Wilson", "party": None, "price": 0.3},
            {"label": "Jonathan Kreiss-Tomkins", "party": None, "price": 0.4},
            {"label": "Ram Greer", "party": None, "price": 0.01}]}, AK_LIST)
        self.assertEqual([(o.get("mismatch"), o["party"]) for o in out],
                         [(None, "r"), (None, "d"), (None, "i")])

    def test_a_label_naming_someone_of_a_party_on_the_list_is_a_conflict(self):
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Mike Dunleavy", "party": "r", "price": 0.2}]}, AK_LIST)
        self.assertTrue(out[0]["mismatch"] and out[0]["conflict"])
        issues = validate.check_odds(GOV_RACES, {"fetched": "2026-11-02", "races": {
            "G-AK-2026": {"markets": [{"source": "kalshi", "outcomes": out}]}}},
            today=datetime.date(2026, 11, 2))
        self.assertTrue(any(i.code == "odds-label-mismatch" and "Mike Dunleavy" in i.detail[0]
                            for i in issues))

    def test_a_namesake_or_a_bare_surname_names_nobody_on_the_list(self):
        out = odds.checked_outcomes({"outcomes": [
            # A namesake: Georgia's list holds Rick Jackson, not John.
            {"label": "John Jackson", "party": None, "price": 0.02},
            # A running mate's surname alone never names the ticket.
            {"label": "Mate", "party": None, "price": 0.01},
            # A bare surname that fits one person on the list names them.
            {"label": "Bottoms", "party": None, "price": 0.6}]}, GA_LIST)
        self.assertEqual([o.get("mismatch") for o in out], [True, True, None])
        self.assertEqual(out[0]["label"], "Other")
        self.assertEqual(out[2]["party"], "d")
        # Two Fords on Nevada's list: "Ford" names neither; the whole name
        # names one, in any order of the list's words.
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Ford", "party": None, "price": 0.3},
            {"label": "Aaron Ford", "party": None, "price": 0.4},
            {"label": "Ford, Danielle", "party": None, "price": 0.01},
            {"label": "Joe Lombardo", "party": "r", "price": 0.5}]}, NV_LIST)
        self.assertTrue(out[0]["mismatch"])
        self.assertEqual((out[1].get("mismatch"), out[1]["party"]), (None, "d"))
        self.assertEqual((out[2].get("mismatch"), out[2]["party"]), (None, "i"))
        # A short form the list does not print is not the list's words.
        self.assertTrue(out[3]["mismatch"])
        self.assertEqual(odds.named("Aaron Ford", NV_LIST), [NV_LIST[1]])
        self.assertEqual(odds.named("Ford", NV_LIST), [])

    def test_a_mismatched_labels_own_party_suffix_gives_the_party(self):
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Chris Carr (R)", "party": None, "price": 0.02}]}, GA_LIST)
        self.assertTrue(out[0]["mismatch"])
        self.assertEqual((out[0]["party"], out[0]["label"]), ("r", "Republican party"))
        self.assertTrue(out[0]["conflict"])

    def test_a_poll_column_with_a_namesake_or_a_shared_surname_is_not_this_race(self):
        table = TABLE.replace("Ken<br />Paxton (R)", "Joseph<br />Lombardo (R)").replace(
            "James<br />Talarico (D)", "Ford (D)")
        rows, reason = odds.parse_aggregates(table, NV_LIST)
        self.assertIsNone(rows)
        self.assertIn("'Ford (D)' names nobody", reason)
        rows, reason = odds.parse_aggregates(table.replace("Ford (D)", "Aaron<br />Ford (D)"),
                                             NV_LIST)
        self.assertIsNone(reason)

    def test_a_combination_places_nowhere_whichever_pattern_matches_first(self):
        # The Senate pattern matched first and placed this on S-GA-2026.
        combo = {"ticker": "KXSENATEGOVGA-26", "title": "Will Democrats win the Senate race in "
                 "Georgia and the governorship?",
                 "rules_primary": "If a Democrat is sworn in as Senator of Georgia and a "
                                  "Democrat is inaugurated as the governor of Georgia ..."}
        self.assertEqual(odds.kalshi_place(combo, GOV_INDEX), (None, None))
        # Rules that resolve on both, under a question that names one.
        both = dict(combo, title="Will Democrats win the Senate race in Georgia?")
        self.assertEqual(odds.kalshi_place(both, GOV_INDEX), (None, None))
        # A series titled with "governor" that is not one state's governor
        # series is refused, whatever its ticker.
        self.assertFalse(odds._race_series({"ticker": "KXSENATEGOVGA",
                                            "title": "Georgia Senate and Governor"}))
        # A governor market never reaches the Senate race.
        gov = kalshi_gov("GOVPARTYGA-26-D", "Will the Democratic party win the governorship in "
                         "Georgia", "Georgia", "Keisha Lance Bottoms", 0.6)
        self.assertNotEqual(odds.kalshi_place(gov, GOV_INDEX)[0], "S-GA-2026")

    def test_a_polymarket_description_speaking_of_a_partys_nominee_is_still_the_governors(self):
        # Every one of Polymarket's descriptions says whom a party outcome
        # stands for with "the nominee of the party"; asked of the title's
        # words, all 37 were refused.
        event = {"slug": "georgia-governor-winner-2026", "title": "Georgia Governor Election Winner",
                 "description": "This market will resolve according to the winner of the 2026 "
                                "Georgia gubernatorial election.\n\nA candidate shall be "
                                "considered to represent a party in the event that he or she is "
                                "the nominee of the party in question."}
        self.assertEqual(odds.polymarket_place(event, GOV_INDEX), ("G-GA-2026", None))
        primary = dict(event, title="Georgia Governor Republican Primary Winner")
        self.assertEqual(odds.polymarket_place(primary, GOV_INDEX)[0], None)

    def test_the_builds_line_counts_the_governor_races(self):
        cache = {"fetched": "2026-11-03", "races": {"G-GA-2026": {"markets": [{}],
                                                                  "polls": {"rows": [1]}}}}
        line = odds.build_line(cache, RACES)
        self.assertIn(f"markets for 1/{len(odds.governor_ids())} governor races", line)
        self.assertIn("polling averages for 1 (fetched", line)

    def test_a_fusion_line_keys_as_its_first_party_however_the_list_joins_it(self):
        # Split on ";" alone, Oregon's "Democrat, Working Families" and
        # "Republican, Libertarian" and Vermont's "Democratic/Progressive"
        # all keyed i (PR #195's second review).
        for words, key in (("Democrat, Working Families", "d"), ("Republican, Libertarian", "r"),
                           ("Democratic/Progressive", "d"), ("Republican/Democratic", "r"),
                           ("Progressive/Democratic", "i")):
            self.assertEqual(odds.list_party_key(words), key, words)
        oregon = listed({"name": "Tina Kotek", "party": "Democrat, Working Families"},
                        {"name": "Christine Drazan", "party": "Republican, Libertarian"},
                        {"name": "Brett Smith", "party": "Pacific Green"})
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Tina Kotek", "party": None, "price": 0.7},
            {"label": "Christine Drazan", "party": None, "price": 0.3}]}, oregon)
        self.assertEqual([(o.get("mismatch"), o["party"]) for o in out], [(None, "d"), (None, "r")])
        # With a Republican on the list, a Republican label naming someone
        # else is a conflict, not a party label.
        other = odds.checked_outcomes({"outcomes": [
            {"label": "Jane Roe", "party": "r", "price": 0.2}]}, oregon)
        self.assertTrue(other[0]["mismatch"] and other[0]["conflict"])

    def test_a_running_mate_printed_with_a_party_still_names_the_ticket(self):
        # Alaska prints "Zac Johnson (Nonpartisan)": taken whole, the
        # alias's last word was a party's, and "Zac Johnson" named nobody.
        from unittest import mock
        from kyc import statewide
        lists = {"states": {"AK": {"offices": {"governor": {"candidates": [
            {"name": "Jonathan Kreiss-Tomkins", "party": "Registered Democrat",
             "runningMate": "Zac Johnson (Nonpartisan)"},
            {"name": "Treg Taylor", "party": "Registered Republican",
             "runningMate": "Candi English"}]}}}}}
        with mock.patch.object(statewide, "load", return_value=lists):
            _races, people = odds.governor_races(ROOT)
        ak = people["G-AK-2026"]
        self.assertEqual(ak[0]["aliases"], ["Zac Johnson"])
        out = odds.checked_outcomes({"outcomes": [
            {"label": "Zac Johnson", "party": None, "price": 0.4},
            {"label": "Johnson", "party": None, "price": 0.1}]}, ak)
        self.assertEqual(out[0].get("mismatch"), None)
        self.assertEqual(out[0]["party"], "d")
        # A running mate's surname alone never names the ticket.
        self.assertTrue(out[1].get("mismatch"))

    def test_gubernatorial_is_a_governor_word_to_the_combination_guard(self):
        senate = {"ticker": "KXSENATEGOVGA-26-D",
                  "title": "Will Democrats win the Senate race in Georgia and the gubernatorial race?",
                  "rules_primary": "If a Democrat is sworn in as a Senator of Georgia and the "
                                   "Democratic party wins the governorship of Georgia ..."}
        self.assertEqual(odds.kalshi_place(senate, GOV_INDEX), (None, None))
        house = dict(senate, title="Will Democrats win the House race for GA-2 and the "
                                   "gubernatorial race?")
        self.assertEqual(odds.kalshi_place(house, GOV_INDEX), (None, None))
        self.assertFalse(odds._race_series({"ticker": "KXSENATEGOVGA",
                                            "title": "Georgia Senate & Gubernatorial"}))
        self.assertFalse(odds._race_series({"ticker": "KXGOVGA",
                                            "title": "Georgia gubernatorial and Senate"}))

    def test_validate_knows_the_governor_ids(self):
        cache = {"fetched": "2026-11-02", "races": {"G-GA-2026": {"markets": []}, "G-ZZ-2026": {}}}
        issues = validate.check_odds(RACES, cache, today=datetime.date(2026, 11, 2))
        unknown = [i for i in issues if i.code == "odds-unknown-race"]
        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0].detail, ["G-ZZ-2026"])

    def test_coverage_counts_governor_races_apart(self):
        cache = {"races": {"G-GA-2026": {"markets": [{}], "polls": {"rows": [1]}},
                           "S-TX-2026": {"polls": {"rows": [1]}}}}
        reach = odds.coverage(cache, GOV_RACES)
        self.assertEqual(reach["governor"], (1, 4))
        self.assertEqual((reach["polls"], reach["governorPolls"]), (1, 1))


class TestOneTitleForAGovernorsRace(unittest.TestCase):
    """The race's own article is asked for by one name, whoever asks: the
    polls' reader (``odds.governor_page_title``) built "2026 Virgin Islands
    gubernatorial election" from the roster's name while the photographs'
    (``statewide_photos.race_titles``) built "2026 United States Virgin
    Islands gubernatorial election" by a special case of its own - the
    title the article has. One helper, ``results.title_name``."""

    @staticmethod
    def governed():
        from kyc import ballot2026
        return sorted(code for table in (ballot2026.STATES, ballot2026.TERRITORIES)
                      for code, entry in table.items() if entry.get("governor"))

    def test_the_polls_and_the_photographs_ask_for_the_same_article(self):
        from kyc import statewide_photos
        codes = self.governed()
        self.assertGreater(len(codes), 50)
        for code in codes:
            self.assertEqual(odds.governor_page_title(code),
                             statewide_photos.race_titles(code, "governor")[0], code)

    def test_a_place_a_title_names_otherwise_is_named_so_by_every_reader(self):
        # The state is made here: a place the roster names one way and an
        # article's title another, whichever places that is true of today.
        from kyc import results, statewide_photos
        saved = dict(results.TITLE_NAMES)
        saved_governor = dict(results.GOVERNOR_TITLE_NAMES)
        results.TITLE_NAMES.clear()
        results.GOVERNOR_TITLE_NAMES.clear()
        results.TITLE_NAMES["GU"] = "Territory of Guam"
        try:
            want = "2026 Territory of Guam gubernatorial election"
            self.assertEqual(odds.governor_page_title("GU"), want)
            self.assertEqual(statewide_photos.race_titles("GU", "governor"), [want])
            self.assertIn(want, statewide_photos.race_titles("GU", "lt"))
            self.assertIn("2026 United States House of Representatives election in the "
                          "Territory of Guam", results.page_titles("GU", "H"))
            # And a place with no entry keeps the roster's name everywhere.
            self.assertEqual(odds.governor_page_title("VI"), "2026 Virgin Islands gubernatorial election")
            self.assertEqual(statewide_photos.race_titles("VI", "governor"),
                             ["2026 Virgin Islands gubernatorial election"])
        finally:
            results.TITLE_NAMES.clear()
            results.TITLE_NAMES.update(saved)
            results.GOVERNOR_TITLE_NAMES.clear()
            results.GOVERNOR_TITLE_NAMES.update(saved_governor)

    def test_a_race_for_governor_titled_by_the_places_adjective_is_asked_for_so(self):
        # Made here: Wikipedia titles Guam's races for governor "Guamanian"
        # and moved the 2026 article so on 2026-11-29; the refresh of the day
        # after failed on the test above, the photographs' reader having
        # recorded where the old title's redirect ended. Both readers ask for
        # the adjective's title; the place's House race and its other
        # offices keep its name.
        from kyc import results, statewide_photos
        saved = dict(results.GOVERNOR_TITLE_NAMES)
        results.GOVERNOR_TITLE_NAMES.clear()
        results.GOVERNOR_TITLE_NAMES["GU"] = "Guamanian"
        try:
            want = "2026 Guamanian gubernatorial election"
            self.assertEqual(odds.governor_page_title("GU"), want)
            self.assertEqual(statewide_photos.race_titles("GU", "governor"), [want])
            self.assertEqual(statewide_photos.race_titles("GU", "lt"),
                             ["2026 Guamanian lieutenant gubernatorial election", want])
            self.assertIn("2026 United States House of Representatives election in Guam",
                          results.page_titles("GU", "H"))
            for office in ("ag", "sos"):
                self.assertFalse(any("Guamanian" in title
                                     for title in statewide_photos.race_titles("GU", office)))
            # A place with no entry is asked for by title_name's name.
            self.assertEqual(odds.governor_page_title("TX"), "2026 Texas gubernatorial election")
        finally:
            results.GOVERNOR_TITLE_NAMES.clear()
            results.GOVERNOR_TITLE_NAMES.update(saved)

    def test_the_article_the_photographs_read_is_the_one_the_polls_ask_for(self):
        # The real record: every governor's race whose article the
        # photographs' reader found (data/statewide_photos.json records the
        # title it read) is asked for under that very title by the polls.
        with open(os.path.join(ROOT, "candidate_profiles_site", "data", "statewide_photos.json"),
                  encoding="utf-8") as handle:
            articles = json.load(handle).get("articles") or {}
        read = {}
        for key, entry in articles.items():
            code, office = key.split("|")[:2]
            if office == "governor" and isinstance(entry, dict) and entry.get("page"):
                read.setdefault(code, set()).add(entry["page"])
        if not read:
            self.skipTest("no governor's race's article is recorded")
        for code, pages in sorted(read.items()):
            self.assertEqual(pages, {odds.governor_page_title(code)}, code)

    def test_only_the_polls_reader_asks_for_the_title(self):
        # Rule 41: data/odds.js is a pure function of data/odds.json. The
        # title is the network reader's alone (fetch_polls): nothing that
        # writes the page file calls it, so changing the title changes no
        # generated file, and the roster build still touches no odds file.
        import inspect
        self.assertIn("governor_page_title", inspect.getsource(odds.fetch_polls))
        self.assertNotIn("governor_page_title", inspect.getsource(odds.payload))
        callers = []
        folder = os.path.join(ROOT, "kyc")
        for name in sorted(os.listdir(folder)):
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    if "governor_page_title(" in handle.read():
                        callers.append(name)
        # The governors' results reader (rule 107) is the other network
        # reader that asks for the race's article, in its read alone; it
        # writes data/governor_results.json, never an odds file.
        self.assertEqual(callers, ["governor_results.py", "odds.py"])
        from kyc import governor_results
        self.assertIn("governor_page_title", inspect.getsource(governor_results.build))
        self.assertNotIn("odds.js", inspect.getsource(governor_results))
        same = {"fetched": "2026-10-03T05:00:00+00:00", "races": {}}
        self.assertEqual(odds.payload(same), odds.payload(json.loads(json.dumps(same))))


class TestThePageFile(unittest.TestCase):
    CACHE = {"fetched": "2026-10-03T05:00:00+00:00", "notes": ["x"], "races": {
        "S-TX-2026": {"markets": [{"source": "kalshi", "event": "SENATETX-26", "title": "T",
                                   "url": "https://kalshi.com/markets/senatetx", "outcomes": [
                                       {"label": "Ken Paxton", "party": "r", "price": 0.38,
                                        "bid": 0.37, "ask": 0.38, "volume": 9.0,
                                        "question": "Will Republicans win?"}]}]},
        "H-CA-22-2026": {}},
        "control": {"house": [{"source": "kalshi", "outcomes": [
            {"label": "Democratic Party", "party": "d", "price": 0.92}]}]}}

    def test_the_page_gets_what_it_shows_and_nothing_else(self):
        page = odds.payload(self.CACHE)
        self.assertEqual(set(page), {"asOf", "races", "control"})
        self.assertEqual(list(page["races"]), ["S-TX-2026"])      # empty entries dropped
        outcome = page["races"]["S-TX-2026"]["markets"][0]["outcomes"][0]
        self.assertEqual(set(outcome), {"label", "party", "price", "question"})
        self.assertEqual(page["control"]["house"][0]["outcomes"][0]["price"], 0.92)

    def test_the_page_file_is_a_function_of_the_cache_alone(self):
        # A fresh fetch holds its rows in the order they were built; odds.json
        # holds them sorted. The first scheduled run wrote odds.js from the
        # one and verified it against the other, and failed.
        fresh = json.loads(json.dumps(self.CACHE))
        fresh["races"]["S-TX-2026"]["polls"] = {"page": "P", "url": "U", "rows": [
            {"aggregator": "270toWin", "url": None, "updated": "Oct 2", "results": [
                {"label": "Ken Paxton (R)", "party": "r", "pct": 45.6, "id": None}]}]}
        saved = json.loads(json.dumps(fresh, sort_keys=True))
        self.assertEqual(emit.odds_signature(odds.payload(fresh)),
                         emit.odds_signature(odds.payload(saved)))
        with tempfile.TemporaryDirectory() as root:
            path, _ = emit.write_odds(odds.payload(self.CACHE), root)
            self.assertEqual(emit.read_signature(path=path),
                             emit.odds_signature(odds.payload(self.CACHE)))
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("window.kycOdds = ", text)
            self.assertNotIn('"volume"', text)


class TestValidateOdds(unittest.TestCase):
    TODAY = datetime.date(2026, 10, 3)

    def codes(self, entries, races=None, fetched="2026-10-03T05:00:00+00:00"):
        races = races if races is not None else [{"id": rid, "chamber": "Senate"} for rid in entries]
        return {i.code: i for i in validate.check_odds(
            races, {"fetched": fetched, "races": entries}, today=self.TODAY)}

    def market(self, outcomes):
        return {"markets": [{"source": "kalshi", "outcomes": outcomes}]}

    def test_only_a_real_conflict_is_a_warning(self):
        found = self.codes({"S-LA-2026": self.market([
            {"label": "Republican party", "marketLabel": "Andy Barr", "mismatch": True,
             "conflict": True, "price": 0.92},
            {"label": "Democratic party", "marketLabel": "Robin Littau", "mismatch": True,
             "conflict": False, "price": 0.06},
            {"label": "Other", "marketLabel": "Ann Diener", "mismatch": True, "conflict": True,
             "price": 0.0005}])})
        self.assertEqual(len(found["odds-label-mismatch"].detail), 1)
        self.assertIn("Andy Barr", found["odds-label-mismatch"].detail[0])

    def test_uncovered_senate_races_incoherent_prices_stale_and_unknown_races(self):
        races = [{"id": "S-LA-2026", "chamber": "Senate"}, {"id": "S-TX-2026", "chamber": "Senate"},
                 {"id": "H-CA-22-2026", "chamber": "House"}]
        found = self.codes({"S-LA-2026": self.market([{"label": "A", "price": 0.3},
                                                      {"label": "B", "price": 0.2}]),
                            "H-ZZ-01-2026": self.market([{"label": "A", "price": 0.5},
                                                         {"label": "B", "price": 0.5}])},
                           races=races, fetched="2026-09-20T05:00:00+00:00")
        self.assertEqual(set(found), {"odds-incoherent", "odds-uncovered", "odds-stale",
                                      "odds-unknown-race"})
        self.assertEqual(found["odds-uncovered"].detail, ["S-TX-2026"])   # House is not listed


class TestTheCommittedCache(unittest.TestCase):
    def test_every_market_and_poll_is_attributed_and_priced(self):
        cache = odds.load_cache(ROOT)
        if not cache:
            self.skipTest("no odds cache committed")
        for rid, entry in cache["races"].items():
            # Congress's races, and the races for governor under their own ids.
            self.assertRegex(rid, r"^(S-[A-Z]{2}|H-[A-Z]{2}-\d{2}|G-[A-Z]{2})-2026$", rid)
            if rid.startswith("G-"):
                self.assertIn(rid, odds.governor_ids(), rid)
            for market in entry.get("markets") or []:
                self.assertIn(market["source"], odds.SOURCES, rid)
                self.assertGreaterEqual(len(market["outcomes"]), 2, rid)
                for outcome in market["outcomes"]:
                    self.assertTrue(0 <= outcome["price"] <= 1, (rid, outcome))
            for row in (entry.get("polls") or {}).get("rows", []):
                self.assertTrue(all(0 < r["pct"] < 100 for r in row["results"]), (rid, row))

    def test_the_committed_page_file_matches_the_cache(self):
        cache = odds.load_cache(ROOT)
        if not cache:
            self.skipTest("no odds cache committed")
        self.assertEqual(emit.read_signature(path=os.path.join(ROOT, emit.ODDS_FILE)),
                         emit.odds_signature(odds.payload(cache)))


if __name__ == "__main__":
    unittest.main()
