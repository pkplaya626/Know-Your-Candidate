"""Tests for who is contesting which seat.

The roster seats a member at the district they hold; the FEC filing says
what they are running for; the state's results page says whether they are
on the ballot. These pin the derivations that reconcile the three, each of
which was a shipped error: thirteen members redistricted into new numbers
and shown as seeking re-election to the old ones, seven House members
running for the Senate shown the same way, and thirty-nine retirements the
roster never recorded.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kyc import races, results, validate  # noqa: E402
from kyc.profiles import _apply_filings, _cross_link  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def member(pid, name, state, district, party="Democrat", fec=None, seat_up=True):
    return {
        "id": pid, "name": name, "chamber": "House", "state": state,
        "districtNum": district, "district": str(district),
        "officeLabel": f"House • {state}-{district}", "party": party,
        "isCandidate": False, "seatUp2026": seat_up,
        "seekingReelection2026": seat_up, "status": "Active Member",
        "fecCandidateId": fec,
    }


def candidate(pid, name, state, chamber="House", district=None, party="Democrat",
              fec=None, source=None):
    label = (f"Senate • {state}" if chamber == "Senate"
             else f"House • {state}-{district}")
    out = {
        "id": pid, "name": name, "chamber": f"{chamber} (Candidate)", "state": state,
        "districtNum": district, "district": str(district or "N/A"),
        "officeLabel": label, "party": party, "isCandidate": True,
        "seatUp2026": True, "seekingReelection2026": False,
        "status": "Filed with the FEC", "fecCandidateId": fec,
    }
    if source:
        out["source"] = source
    return out


def filing(cid, name, office="H", state="TX", district=None, party="DEM"):
    return {"candidate_id": cid, "name": name, "office": office, "state": state,
            "district_number": district, "party": party, "receipts": 100000.0}


class TestSeatFromFiling(unittest.TestCase):
    def test_a_member_filed_for_another_district_is_contesting_it(self):
        casar = member("C001131", "Gregorio Casar", "TX", 35, fec="H2TX35144")
        field = {"candidates": [filing("H2TX35144", "CASAR, GREG", district=37)]}
        moved, reseated = _apply_filings([casar], field, finance=None)
        self.assertEqual(casar["contestRaceId"], "H-TX-37-2026")
        self.assertEqual(casar["contestLabel"], "House • TX-37")
        self.assertFalse(casar["seekingReelection2026"])
        self.assertEqual(casar["officeLabel"], "House • TX-35")   # still holds it
        self.assertEqual(moved, [("Gregorio Casar", "House • TX-35", "House • TX-37")])
        self.assertEqual(reseated, [])

    def test_a_member_filed_for_their_own_seat_is_left_alone(self):
        fry = member("F000478", "Russell Fry", "SC", 7, fec="H2SC07280", party="Republican")
        field = {"candidates": [filing("H2SC07280", "FRY, RUSSELL", state="SC", district=7)]}
        _apply_filings([fry], field, finance=None)
        self.assertNotIn("contestRaceId", fry)
        self.assertTrue(fry["seekingReelection2026"])

    def test_a_roster_challenger_is_reseated_where_the_filing_says(self):
        allred = candidate("CAND_8", "Colin Allred", "TX", district=32, fec="H8TX32098")
        field = {"candidates": [filing("H8TX32098", "ALLRED, COLIN", district=33)]}
        _, reseated = _apply_filings([allred], field, finance=None)
        self.assertEqual(allred["districtNum"], 33)
        self.assertEqual(allred["officeLabel"], "House • TX-33")
        self.assertEqual(allred["rosterSeat"], "House • TX-32")
        self.assertEqual(reseated, [("Colin Allred", "House • TX-32", "House • TX-33")])

    def test_the_finance_cache_supplies_the_id_when_the_profile_lacks_one(self):
        from kyc import fec
        casar = member("C001131", "Gregorio Casar", "TX", 35)
        finance = {fec.profile_key(casar): {"candidate_id": "H2TX35144"}}
        field = {"candidates": [filing("H2TX35144", "CASAR, GREG", district=37)]}
        _apply_filings([casar], field, finance)
        self.assertEqual(casar["fecCandidateId"], "H2TX35144")
        self.assertEqual(casar["contestRaceId"], "H-TX-37-2026")

    def test_at_large_spellings_are_one_seat(self):
        # The FEC numbers the Northern Mariana Islands delegate 1 and Alaska's
        # 0; the roster says at-large. All of them are district 0.
        self.assertEqual(races.race_id("House", "MP", 0), "H-MP-00-2026")
        from kyc import candidates
        self.assertEqual(candidates.race_id(filing("H0MP00001", "X, Y", state="MP", district=1)),
                         "H-MP-00-2026")
        self.assertEqual(candidates.race_id(filing("H0AK00001", "X, Y", state="AK", district=0)),
                         "H-AK-00-2026")
        self.assertEqual(races.race_label("House", "AK", 0), "AK — At-Large")


class TestCrossLink(unittest.TestCase):
    def test_a_member_running_for_the_other_chamber_is_not_seeking_reelection(self):
        stevens = member("S001215", "Haley Stevens", "MI", 11)
        senate = candidate("FEC_S6MI00426", "Haley Stevens", "MI", chamber="Senate",
                           fec="S6MI00426", source="fec-field")
        self.assertEqual(_cross_link([stevens, senate]), 1)
        self.assertEqual(stevens["alsoRunningId"], "FEC_S6MI00426")
        self.assertEqual(stevens["contestRaceId"], "S-MI-2026")
        self.assertFalse(stevens["seekingReelection2026"])
        self.assertEqual(senate["incumbentId"], "S001215")

    def test_middle_names_do_not_break_the_link(self):
        carter = member("C001103", "Earl Carter", "GA", 1, party="Republican")
        senate = candidate("FEC_S6GA00374", "Earl Leroy Carter", "GA", chamber="Senate",
                           party="Republican", fec="S6GA00374")
        self.assertEqual(_cross_link([carter, senate]), 1)
        self.assertFalse(carter["seekingReelection2026"])

    def test_a_filing_under_an_initial_links_through_its_evidenced_name(self):
        # "KRISHNAMOORTHI, S": RESULT_NAMES has the name his own committee
        # uses, keyed on the filing's id.
        raja = member("K000391", "Raja Krishnamoorthi", "IL", 8)
        senate = candidate("FEC_S6IL00482", "S Krishnamoorthi", "IL", chamber="Senate",
                           fec="S6IL00482", source="fec-field")
        self.assertEqual(_cross_link([raja, senate]), 1)
        self.assertEqual(raja["alsoRunningId"], "FEC_S6IL00482")
        self.assertEqual(raja["contestRaceId"], "S-IL-2026")
        # Without the entry's id, an initial links nobody.
        other = candidate("FEC_S6IL99999", "S Krishnamoorthi", "IL", chamber="Senate",
                          fec="S6IL99999", source="fec-field")
        self.assertEqual(_cross_link([member("K000391", "Raja Krishnamoorthi", "IL", 8), other]), 0)

    def test_same_name_in_another_state_is_not_linked(self):
        rogers = member("R000575", "Mike Rogers", "AL", 3, party="Republican")
        other = candidate("FEC_S6MI00001", "Mike Rogers", "MI", chamber="Senate",
                          party="Republican")
        self.assertEqual(_cross_link([rogers, other]), 0)
        self.assertTrue(rogers["seekingReelection2026"])

    def test_a_filing_congress_lists_for_the_member_is_theirs_whatever_the_name(self):
        # The roster names Andy Barr "Garland Barr", so his Kentucky Senate
        # filing never met his member card, which read only "Not running for
        # this seat" while he was the Republican nominee. Congress's own
        # record lists the filing's id for him.
        def pair():
            barr = member("B001282", "Garland Barr", "KY", 6, party="Republican",
                          fec="H0KY06104")
            senate = candidate("CAND_36", "Andy Barr", "KY", chamber="Senate",
                               party="Republican", fec="S6KY00286")
            return barr, senate
        barr, senate = pair()
        self.assertEqual(_cross_link([barr, senate]), 0)
        barr, senate = pair()
        people = {"B001282": {"fecAll": ["H0KY06104", "S6KY00286"]}}
        self.assertEqual(_cross_link([barr, senate], people), 1)
        self.assertEqual(barr["alsoRunningId"], "CAND_36")
        self.assertEqual(barr["contestRaceId"], "S-KY-2026")
        self.assertEqual(senate["incumbentId"], "B001282")
        # A member who has left is not linked by their old ids.
        barr, senate = pair()
        barr["formerMember"] = {"left": "2026-09-01"}
        self.assertEqual(_cross_link([barr, senate], people), 0)

    def test_a_winner_seated_since_election_day_runs_for_nothing_else(self):
        # Seated in January for the race they won, a member's filing for
        # another seat is one they left: the TX-33 winner's withdrawn Senate
        # filing, linked by name, made him the Senate race's contestant and
        # his "elected" a second winner there (multiple-elected), in the
        # January rehearsal once it seated November's winners.
        allred = member("Z900098", "Colin Allred", "TX", 33, fec="H8TX32098", seat_up=False)
        allred.update(raceRole="winner", raceId="H-TX-33-2026", raceStatus="elected")
        senate = candidate("FEC_S4TX00722", "Colin Allred", "TX", chamber="Senate",
                           fec="S4TX00722", source="fec-field")
        self.assertEqual(_cross_link([allred, senate]), 0)
        self.assertNotIn("contestRaceId", allred)
        self.assertNotIn("alsoRunningId", allred)
        self.assertNotIn("incumbentId", senate)
        # A sitting member who is no such winner is still linked.
        sitting = member("V000131", "Colin Allred", "TX", 33)
        senate = candidate("FEC_S4TX00722", "Colin Allred", "TX", chamber="Senate",
                           fec="S4TX00722", source="fec-field")
        self.assertEqual(_cross_link([sitting, senate]), 1)
        self.assertEqual(sitting["contestRaceId"], "S-TX-2026")


class TestRaceOrder(unittest.TestCase):
    """One order for the people in a race, in every view (TRUST-15): the race
    view listed them in build order (curated rows first) and the profile by
    first name, so one race read Cooper, Whatley, Dublin in one and Dublin,
    Whatley, Cooper in the other."""

    def test_by_surname_not_by_first_name_or_build_order(self):
        people = [candidate("CAND_1", "Roy Cooper", "NC", chamber="Senate"),
                  candidate("CAND_2", "Michael Whatley", "NC", chamber="Senate"),
                  candidate("FEC_S6NC1", "Michael Louis Dublin Jr.", "NC", chamber="Senate"),
                  candidate("FEC_S6NC2", "Don Brown", "NC", chamber="Senate")]
        by_id = {p["id"]: p for p in people}
        self.assertEqual([by_id[i]["name"] for i in races.order_people(list(by_id), by_id)],
                         ["Don Brown", "Roy Cooper", "Michael Louis Dublin Jr.",
                          "Michael Whatley"])

    def test_a_surname_of_two_words_is_one_surname(self):
        # Filed "WASSERMAN SCHULTZ, DEBBIE": under W, not under S.
        dws = candidate("W1", "Debbie Wasserman Schultz", "FL", district=20, fec="H1")
        spalding = candidate("S1", "Carla Spalding", "FL", district=20, fec="H2")
        filed = {"H1": {"name": "WASSERMAN SCHULTZ, DEBBIE"}, "H2": {"name": "SPALDING, CARLA"}}
        by_id = {"W1": dws, "S1": spalding}
        self.assertEqual(races.order_people(["W1", "S1"], by_id, filed), ["S1", "W1"])
        self.assertEqual(races.surname(dws, filed), "wasserman schultz")

    def test_a_filed_name_the_page_does_not_show_is_not_used(self):
        # A legal name ("ARENHOLZ, ASHLEY HINSON") or swapped names ("LISA,
        # CARLQUIST") would put someone under a surname the reader cannot see.
        hinson = candidate("CAND_17", "Ashley Hinson", "IA", chamber="Senate", fec="S1")
        carlquist = candidate("X1", "Lisa Carlquist", "UT", district=1, fec="H9")
        filed = {"S1": {"name": "ARENHOLZ, ASHLEY HINSON"}, "H9": {"name": "LISA, CARLQUIST"}}
        self.assertEqual(races.surname(hinson, filed), "hinson")
        self.assertEqual(races.surname(carlquist, filed), "carlquist")

    def test_a_member_is_under_the_surname_congress_records(self):
        # "Earl L. 'Buddy' Carter": the record's surname, not a nickname.
        carter = member("C001103", "Earl L. “Buddy” Carter", "GA", 1)
        self.assertEqual(races.surname(carter, people={"C001103": {"last": "Carter"}}), "carter")

    def test_the_built_race_is_ordered(self):
        holder = member("C001103", "Earl Carter", "GA", 1, party="Republican")
        zed = candidate("FEC_H6GA1", "Ann Zed", "GA", district=1)
        abe = candidate("FEC_H6GA2", "Zoe Abe", "GA", district=1)
        race = {r["id"]: r for r in races.build([holder, zed, abe])}["H-GA-01-2026"]
        self.assertEqual(race["incumbentIds"], ["C001103"])
        self.assertEqual(race["candidateIds"], ["FEC_H6GA2", "FEC_H6GA1"])


class TestRacesWithContests(unittest.TestCase):
    def test_a_member_contesting_another_seat_is_in_both_races(self):
        casar = member("C001131", "Gregorio Casar", "TX", 35, fec="H2TX35144")
        casar["contestRaceId"] = "H-TX-37-2026"
        casar["contestLabel"] = "House • TX-37"
        casar["seekingReelection2026"] = False
        garcia = candidate("FEC_H6TX35095", "Johnny Garcia", "TX", district=35)
        race_list = {r["id"]: r for r in races.build([casar, garcia])}
        self.assertEqual(race_list["H-TX-35-2026"]["incumbentIds"], ["C001131"])
        self.assertTrue(race_list["H-TX-35-2026"]["openSeat"])
        self.assertEqual(race_list["H-TX-37-2026"]["candidateIds"], ["C001131"])
        # Nobody holds TX-37, but a sitting member is on its ballot under
        # Texas's new map, so it is not open; TX-35, which he holds and no
        # sitting member is running for, is - and says where he went.
        self.assertFalse(race_list["H-TX-37-2026"]["openSeat"])
        self.assertTrue(casar["renumbered"])
        self.assertEqual(race_list["H-TX-35-2026"]["holderMoved"]["to"], "House • TX-37")
        self.assertEqual(race_list["H-TX-37-2026"]["label"], "TX-37 — U.S. House")

    def test_a_move_in_a_state_whose_map_did_not_change_is_not_a_renumbering(self):
        # Iowa's map did not change: a member running in a neighbouring
        # district is running for another seat, not under a new number.
        m = member("Z000001", "Zed Example", "IA", 1, fec="H2IA01001")
        m.update(contestRaceId="H-IA-02-2026", contestLabel="House • IA-2",
                 seekingReelection2026=False)
        race_list = {r["id"]: r for r in races.build([m])}
        self.assertNotIn("renumbered", m)
        self.assertNotIn("holderMoved", race_list["H-IA-01-2026"])
        self.assertTrue(race_list["H-IA-02-2026"]["openSeat"])

    def test_a_member_re_elected_under_a_new_number_keeps_the_move_once_seated(self):
        # January: Utah's members sit for the seats they won under the new
        # map, their profiles hold no other run (no contestRaceId), and the
        # record names the seat each held. Read from contestRaceId alone, all
        # four seats were "open" on the rehearsal of 2026-11-10. UT-1, which
        # none of them ran for, is open; UT-2 and UT-3, where a member ran
        # under the new number, are not; each says where its holder went.
        def seated(pid, name, district):
            m = member(pid, name, "UT", district, party="Republican")
            rid = f"H-UT-0{district}-2026"
            m.update(raceId=rid, raceRole="winner", raceStatus="elected",
                     raceStatusRace=rid, seekingReelection2026=False)
            return m
        moore = seated("M001213", "Blake Moore", 2)
        maloy = seated("M001228", "Celeste Maloy", 3)
        mcadams = seated("Z900054", "Ben McAdams", 1)
        record = {"races": {f"H-UT-0{n}-2026": {"chamber": "House"} for n in (1, 2, 3)},
                  "incumbents": {
                      "H-UT-01-2026": {"bioguide": "M001213", "name": "Blake Moore", "party": "R"},
                      "H-UT-02-2026": {"bioguide": "M001228", "name": "Celeste Maloy", "party": "R"},
                      "H-UT-03-2026": {"bioguide": "K000403", "name": "Mike Kennedy", "party": "R"}}}
        built = {r["id"]: r for r in races.build([moore, maloy, mcadams], record=record)}
        self.assertTrue(built["H-UT-01-2026"]["openSeat"])
        self.assertEqual(built["H-UT-01-2026"]["holderMoved"]["to"], "House • UT-2")
        self.assertFalse(built["H-UT-02-2026"]["openSeat"])
        self.assertEqual(built["H-UT-02-2026"]["holderMoved"]["to"], "House • UT-3")
        self.assertFalse(built["H-UT-03-2026"]["openSeat"])
        self.assertTrue(moore["renumbered"] and maloy["renumbered"])
        self.assertNotIn("renumbered", mcadams)

    def test_a_member_with_a_separate_candidacy_is_not_added_twice(self):
        stevens = member("S001215", "Haley Stevens", "MI", 11)
        senate = candidate("FEC_S6MI00426", "Haley Stevens", "MI", chamber="Senate")
        _cross_link([stevens, senate])
        race_list = {r["id"]: r for r in races.build([stevens, senate])}
        self.assertEqual(race_list["S-MI-2026"]["candidateIds"], ["FEC_S6MI00426"])


class TestResultsSettleMembers(unittest.TestCase):
    def cache(self, **races_):
        return {"asOf": "2026-09-13", "races": races_, "pending": [], "dates": {}}

    def race(self, status, decided=None, party=None, unsure=None):
        return {"status": status, "unmatched": {}, "ambiguous": [],
                "decided": decided or {"general": True, "parties": []},
                "party": party or {}, "unsure": unsure or []}

    def test_nominated_for_their_own_seat_means_seeking_reelection(self):
        fry = member("F000478", "Russell Fry", "SC", 7, fec="H2SC07280", party="Republican")
        fry["contestRaceId"], fry["seekingReelection2026"] = "S-SC-2026", False
        cache = self.cache(**{"H-SC-07-2026": self.race({"H2SC07280": "nominee"})})
        results.apply_cache([fry], cache)
        self.assertTrue(fry["seekingReelection2026"])
        self.assertIsNone(fry["contestRaceId"])
        self.assertEqual(fry["raceStatusRace"], "H-SC-07-2026")

    def test_named_on_another_seats_ballot_means_contesting_it(self):
        casar = member("C001131", "Gregorio Casar", "TX", 35, fec="H2TX35144")
        cache = self.cache(**{"H-TX-37-2026": self.race({"H2TX35144": "nominee"})})
        results.apply_cache([casar], cache)
        self.assertEqual(casar["contestRaceId"], "H-TX-37-2026")
        self.assertFalse(casar["seekingReelection2026"])

    def test_absent_from_a_decided_primary_means_not_on_the_ballot(self):
        pelosi = member("P000197", "Nancy Pelosi", "CA", 11)
        cache = self.cache(**{"H-CA-11-2026": self.race(
            {"H6CA11999": "nominee"}, decided={"general": False, "parties": ["all"]})})
        results.apply_cache([pelosi], cache)
        self.assertEqual(pelosi["raceStatus"], "unlisted")
        self.assertFalse(pelosi["seekingReelection2026"])

    def test_absence_from_an_undecided_primary_means_nothing(self):
        member_ = member("X000001", "Ann Able", "TX", 1, party="Republican")
        cache = self.cache(**{"H-TX-01-2026": self.race(
            {"H6TX01999": "nominee"}, decided={"general": False, "parties": ["democratic"]})})
        results.apply_cache([member_], cache)
        self.assertNotIn("raceStatus", member_)
        self.assertTrue(member_["seekingReelection2026"])

    def test_an_ambiguous_member_is_never_inferred_absent(self):
        # Alaska: the page's "Dan S. Sullivan" fitted two filings once.
        sullivan = member("S001198", "Dan Sullivan", "AK", 0, party="Republican",
                          fec="S4AK00214")
        sullivan["chamber"], sullivan["officeLabel"] = "Senate", "Senate • AK"
        cache = self.cache(**{"S-AK-2026": self.race(
            {"S6AK00001": "nominee"}, decided={"general": True, "parties": []},
            unsure=["S4AK00214", "S6AK00326"])})
        results.apply_cache([sullivan], cache)
        self.assertNotIn("raceStatus", sullivan)
        self.assertTrue(sullivan["seekingReelection2026"])

    def test_a_member_matched_through_their_bioguide_id(self):
        lalota = member("X000001", "Nicolas LaLota", "NY", 1, party="Republican",
                        fec="H2NY01234")
        cache = self.cache(**{"H-NY-01-2026": self.race({"X000001": "nominee"})})
        results.apply_cache([lalota], cache)
        self.assertEqual(lalota["raceStatus"], "nominee")

    def test_the_ballot_party_overrides_a_stale_fec_party_for_a_filer(self):
        bengs = candidate("FEC_S6SD00001", "Brian Bengs", "SD", chamber="Senate",
                          fec="S6SD00001", source="fec-field")
        cache = self.cache(**{"S-SD-2026": self.race(
            {"S6SD00001": "nominee"}, party={"S6SD00001": "independent"})})
        results.apply_cache([bengs], cache)
        self.assertEqual(bengs["party"], "Independent")
        self.assertEqual(bengs["fecParty"], "Democrat")
        # A roster row is reported, not rewritten.
        roster = candidate("CAND_1", "Brian Bengs", "SD", chamber="Senate", fec="S6SD00001")
        results.apply_cache([roster], cache)
        self.assertEqual(roster["party"], "Democrat")
        self.assertEqual(roster["ballotParty"], "independent")


class TestValidation(unittest.TestCase):
    def test_two_nominees_from_one_party_is_an_error(self):
        a = candidate("FEC_1", "Ann Able", "MT", chamber="Senate", fec="S1")
        b = candidate("FEC_2", "Bo Baker", "MT", chamber="Senate", fec="S2")
        for p in (a, b):
            p["raceStatus"], p["raceId"] = "nominee", "S-MT-2026"
        race = {"id": "S-MT-2026", "state": "MT", "settled": True,
                "incumbentIds": [], "candidateIds": ["FEC_1", "FEC_2"], "results": {}}
        codes = [i.code for i in validate.check_results([a, b], [race])]
        self.assertIn("multiple-nominees", codes)
        # ...unless they are independents, who have no primary to share.
        for p in (a, b):
            p["party"] = "Independent"
        codes = [i.code for i in validate.check_results([a, b], [race])]
        self.assertNotIn("multiple-nominees", codes)

    def test_two_nominees_of_one_party_are_allowed_where_the_offices_law_sends_two(self):
        # The office's own law (kyc/election_law.py, keyed on the state and
        # the office), never a copy of the states kept here: a made-up state
        # whose House primary sends two through and whose Senate's does not.
        from kyc import election_law
        made = {("ZZ", "H"): {"primary": ("top-two", "Made Code 2: the two leaders go through")}}
        election_law.ELECTION_LAWS.update(made)
        try:
            for rid, chamber, district, expected in (("H-ZZ-01-2026", "House", 1, False),
                                                     ("S-ZZ-2026", "Senate", None, True)):
                a = candidate("FEC_1", "Ann Able", "ZZ", chamber=chamber, district=district, fec="X1")
                b = candidate("FEC_2", "Bo Baker", "ZZ", chamber=chamber, district=district, fec="X2")
                for p in (a, b):
                    p["raceStatus"], p["raceId"] = "nominee", rid
                race = {"id": rid, "state": "ZZ", "settled": True,
                        "incumbentIds": [], "candidateIds": ["FEC_1", "FEC_2"], "results": {}}
                codes = [i.code for i in validate.check_results([a, b], [race])]
                self.assertEqual("multiple-nominees" in codes, expected, rid)
        finally:
            for key in made:
                del election_law.ELECTION_LAWS[key]

    def test_one_person_registered_twice_is_one_nominee(self):
        a = candidate("FEC_1", "Hillary Herzig", "NJ", district=6, fec="H1", party="Republican")
        b = candidate("FEC_2", "Hillary Herzig", "NJ", district=6, fec="H2", party="Republican")
        for p in (a, b):
            p["raceStatus"], p["raceId"] = "nominee", "H-NJ-06-2026"
        race = {"id": "H-NJ-06-2026", "state": "NJ", "settled": True,
                "incumbentIds": [], "candidateIds": ["FEC_1", "FEC_2"], "results": {}}
        codes = [i.code for i in validate.check_results([a, b], [race])]
        self.assertNotIn("multiple-nominees", codes)

    def test_a_member_is_judged_in_the_race_they_contest(self):
        casar = member("C001131", "Gregorio Casar", "TX", 35)
        casar.update(raceId="H-TX-35-2026", contestRaceId="H-TX-37-2026",
                     raceStatus="nominee", seekingReelection2026=False)
        garcia = candidate("FEC_1", "Johnny Garcia", "TX", district=35, fec="H1")
        garcia.update(raceId="H-TX-35-2026", raceStatus="nominee")
        race = {"id": "H-TX-35-2026", "state": "TX", "settled": True,
                "incumbentIds": ["C001131"], "candidateIds": ["FEC_1"], "results": {}}
        codes = [i.code for i in validate.check_results([casar, garcia], [race])]
        self.assertNotIn("multiple-nominees", codes)

    def test_a_holder_is_judged_in_the_race_their_result_is_for(self):
        # Kevin Hern, seated on 2026-11-30 in the Senate seat he won
        # (raceRole "successor", no contest left on his profile), read as
        # OK-1's "nominee" whom the roster marks as not seeking re-election.
        hern = member("H001082", "Kevin Hern", "OK", 1)
        hern.update(raceId="S-OK-2026", raceRole="successor", raceStatus="elected",
                    raceStatusRace="S-OK-2026", seekingReelection2026=False)
        race = {"id": "H-OK-01-2026", "state": "OK", "settled": True,
                "incumbentIds": ["H001082"], "candidateIds": [], "results": {}}
        codes = [i.code for i in validate.check_results([hern], [race])]
        self.assertNotIn("nominee-marked-retiring", codes)
        # A result for that very race is still judged there.
        hern.update(raceId="H-OK-01-2026", raceRole=None, raceStatus="nominee",
                    raceStatusRace="H-OK-01-2026")
        codes = [i.code for i in validate.check_results([hern], [race])]
        self.assertIn("nominee-marked-retiring", codes)

    def test_a_cross_party_link_is_an_error(self):
        a = member("M1", "Mike Rogers", "AL", 3, party="Republican")
        b = candidate("FEC_1", "Mike Rogers", "AL", chamber="Senate", party="Democrat")
        a["alsoRunningId"] = "FEC_1"
        codes = [i.code for i in validate.check_seats_contested([a, b])]
        self.assertIn("cross-party-link", codes)

    def test_a_reseated_roster_row_is_reported(self):
        allred = candidate("CAND_8", "Colin Allred", "TX", district=33)
        allred["rosterSeat"] = "House • TX-32"
        codes = [i.code for i in validate.check_seats_contested([allred])]
        self.assertIn("roster-seat-disagrees-with-fec", codes)


class RealBuildChecks:
    """Checks of the real build, its profiles and races laid over the results
    cache ``results_cache()`` gives: the committed one here, and one holding
    Louisiana's own results in tests/test_la_results.py (rule 64)."""

    @classmethod
    def results_cache(cls):
        return results.load_cache(ROOT)

    @classmethod
    def setUpClass(cls):
        from kyc import candidates, fec, legislators
        from kyc.profiles import build_profiles
        from kyc.sources import load_all
        raw = load_all(ROOT)
        cls.profiles, _ = build_profiles(
            raw, snapshot=legislators.load_snapshot(ROOT),
            field=candidates.load_cache(ROOT), finance=fec.load_cache(ROOT))
        fec.apply_cache(cls.profiles, fec.load_cache(ROOT))
        cache = cls.results_cache()
        results.apply_cache(cls.profiles, cache)
        cls.races = {r["id"]: r for r in races.build(cls.profiles, results=cache,
                                                      record=raw["record"])}
        cls.by_id = {p["id"]: p for p in cls.profiles}

    def test_no_member_seeks_reelection_to_a_seat_they_are_not_contesting(self):
        for p in self.profiles:
            if not p["isCandidate"] and p.get("contestRaceId"):
                self.assertFalse(p["seekingReelection2026"], p["name"])

    def test_every_contested_race_exists_and_lists_the_member(self):
        for p in self.profiles:
            rid = p.get("contestRaceId")
            if rid and not p["isCandidate"] and not p.get("alsoRunningId"):
                self.assertIn(p["id"], self.races[rid]["candidateIds"], p["name"])

    def test_at_large_incumbents_share_a_race_with_their_challengers(self):
        for state in ("AK", "WY", "MP", "GU"):
            race = self.races.get(f"H-{state}-00-2026")
            self.assertIsNotNone(race, state)
            self.assertTrue(race["incumbentIds"], state)
            self.assertNotIn(f"H-{state}-01-2026", self.races)
            self.assertNotIn(f"H-{state}-AL-2026", self.races)

    def test_no_race_gives_one_party_two_nominees(self):
        issues = validate.check_results(self.profiles, list(self.races.values()))
        self.assertEqual([i for i in issues if i.level == "error"], [])


class TestAgainstTheRealBuild(RealBuildChecks, unittest.TestCase):
    pass


class TestNomineesUnderTheThreshold(unittest.TestCase):
    """TX-12 read "No challenger on the ballot" over a Democratic nominee
    whose filing raised nothing, and 53 decided races like it (rule 22). The
    results page had matched her to her FEC id; she simply had no profile."""

    def build(self, statuses, rows, extra=()):
        holder = member("G000999", "Kay Granger", "TX", 12, party="Republican", fec="H6TX12001")
        cache = {"races": {"H-TX-12-2026": {"status": statuses, "unmatched": {}}}}
        filed = {r["candidate_id"]: r for r in rows}
        built = races.build([holder, *extra], results=cache, filed=filed)
        return {r["id"]: r for r in built}["H-TX-12-2026"]

    def row(self, cid, name, challenge="C"):
        return dict(filing(cid, name, district=12), receipts=0.0, incumbent_challenge=challenge)

    def test_a_nominee_with_no_profile_makes_the_race_contested(self):
        race = self.build({"H6TX12001": "nominee", "H6TX12169": "nominee"},
                          [self.row("H6TX12169", "RODRIGUEZ PRILLIMAN, ANGELA")])
        self.assertTrue(race["contested"])
        self.assertEqual(race["candidateCount"], 0)            # still no profile
        self.assertEqual(race["results"]["belowThreshold"],
                         [{"id": "H6TX12169", "name": "Angela Rodriguez Prilliman", "status": "nominee",
                           "party": "Democratic"}])
        self.assertEqual(race["results"]["otherNominees"], ["Angela Rodriguez Prilliman"])
        # Named with her party (PERSONA-09): a bare name beside a market
        # line for "Republican party" left the reader to guess who was whom.
        self.assertEqual(race["results"]["otherParties"],
                         {"Angela Rodriguez Prilliman": "Democratic"})

    def test_the_incumbents_own_registration_is_never_a_challenger(self):
        # A member matched under an id their profile does not carry is still
        # the incumbent: the FEC's own flag says so.
        race = self.build({"H6TX12002": "nominee"},
                          [self.row("H6TX12002", "GRANGER, KAY", challenge="I")])
        self.assertFalse(race["contested"])
        self.assertNotIn("belowThreshold", race["results"])

    def test_a_winner_the_fec_flags_incumbent_is_still_named(self):
        # From 2026-11-12 the FEC flags a November winner as the incumbent
        # weeks before they are seated. Under the threshold they have no
        # profile, and the flag alone took them out of the race's names: it
        # sets aside only a filing that carries the surname of a member in
        # the race (the member's own, above).
        race = self.build({"H6TX12001": "defeated", "H6TX12169": "elected"},
                          [self.row("H6TX12169", "RODRIGUEZ PRILLIMAN, ANGELA", challenge="I")])
        self.assertEqual([b["name"] for b in race["results"]["belowThreshold"]],
                         ["Angela Rodriguez Prilliman"])
        # Nor beside a holder who shares the surname: both names are the
        # member's, or the filing is someone else's (Trever beside Troy Nehls).
        race = self.build({"H6TX12001": "defeated", "H6TX12170": "elected"},
                          [self.row("H6TX12170", "GRANGER, TREVER", challenge="I")])
        self.assertEqual([b["name"] for b in race["results"]["belowThreshold"]], ["Trever Granger"])

    def test_the_members_flagged_filing_under_a_longer_name_is_theirs(self):
        # Only the flag beside her own first and last names sets this aside:
        # the name's words are not the profile's, so no name fold does.
        race = self.build({"H6TX12002": "nominee"},
                          [self.row("H6TX12002", "GRANGER, KAY MULLENDORE", challenge="I")])
        self.assertFalse(race["contested"])
        self.assertNotIn("belowThreshold", race["results"])
        # Unflagged, the same filing is a nominee with no profile.
        race = self.build({"H6TX12002": "nominee"},
                          [self.row("H6TX12002", "GRANGER, KAY MULLENDORE", challenge="C")])
        self.assertEqual(len(race["results"]["belowThreshold"]), 1)

    def test_someone_with_a_profile_is_not_counted_twice(self):
        profiled = candidate("FEC_H6TX12300", "Jo Doe", "TX", district=12, fec="H6TX12300")
        profiled["raceStatus"] = "nominee"
        race = self.build({"H6TX12001": "nominee", "H6TX12300": "nominee"},
                          [self.row("H6TX12300", "DOE, JO")], extra=(profiled,))
        self.assertEqual(race["candidateCount"], 1)
        self.assertEqual(race["results"]["otherNominees"], [])

    def test_a_second_registration_of_a_profiled_person_is_not_another_nominee(self):
        # The page's one name matched both of Jeremy Ryan Todd's ids (KY-4).
        todd = candidate("FEC_H6TX12205", "Jeremy Ryan Todd", "TX", district=12, fec="H6TX12205")
        todd["raceStatus"] = "nominee"
        race = self.build({"H6TX12001": "nominee", "H6TX12205": "nominee", "H6TX12213": "nominee"},
                          [self.row("H6TX12213", "TODD, JEREMY RYAN")], extra=(todd,))
        self.assertEqual(race["results"].get("belowThreshold", []), [])
        self.assertEqual(race["candidateCount"], 1)

    def test_one_page_name_and_an_undecided_profile_are_one_person(self):
        zabel = candidate("FEC_H6TX12318", "Sarah Zabel", "TX", district=12, fec="H6TX12318")
        zabel["maybeNamed"] = ["Sarah Zabel Peterson"]
        holder = member("G000999", "Kay Granger", "TX", 12, party="Republican", fec="H6TX12001")
        cache = {"races": {"H-TX-12-2026": {"status": {"H6TX12001": "nominee"},
                                            "unmatched": {"Sarah Zabel Peterson": "nominee"}}}}
        race = {r["id"]: r for r in races.build([holder, zabel], results=cache, filed={})}["H-TX-12-2026"]
        self.assertEqual(race["candidateCount"], 0)            # counted once, as the page name
        self.assertEqual(race["results"]["otherNominees"], ["Sarah Zabel Peterson"])

    def test_a_loser_under_the_threshold_is_not_on_the_ballot(self):
        race = self.build({"H6TX12001": "nominee", "H6TX12169": "eliminated"},
                          [self.row("H6TX12169", "RODRIGUEZ PRILLIMAN, ANGELA")])
        self.assertFalse(race["contested"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
