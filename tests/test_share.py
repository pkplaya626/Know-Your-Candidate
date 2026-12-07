"""Share pages and the state pages' plain lists (rule 96; TECH-09, TECH-10).

A profile or a race lives behind a fragment that crawlers drop, so every
shared person unfurled as the home page's card; and a state page with
scripts off read "Loading..." for ever. The words each page gives a person
are the profile dialog's, which the render suite compares for every profile
(``testSharePages``); these check the pipeline's side.
"""

import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kyc import emit, overrides, pages, share  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def person(**kwargs):
    base = {"id": "X000001", "name": "Test Member", "chamber": "House", "party": "Republican",
            "state": "TX", "district": "District 3", "districtNum": 3,
            "officeLabel": "House • TX-3", "status": "Active Member", "isCandidate": False,
            "raceId": "H-TX-03-2026", "raceStatus": "nominee", "quality": {}}
    base.update(kwargs)
    return base


def race(**kwargs):
    base = {"id": "H-TX-03-2026", "chamber": "House", "state": "TX", "district": 3,
            "label": "TX-3 — U.S. House", "year": 2026, "incumbentIds": ["X000001"],
            "candidateIds": [], "primaryDate": "2026-03-03", "results": {},
            "incumbent": {"name": "Test Member", "party": "Republican", "seated": True}}
    base.update(kwargs)
    return base


def words(item, *others, races=(), post=False):
    by_id = {p["id"]: p for p in (item,) + others}
    return share.status_words(item, by_id, {r["id"]: r for r in races}, post)


class TestStatusWords(unittest.TestCase):
    """The profile dialog's words (KYC.standing, "long"), status by status."""

    def test_a_member_renominated_and_a_challenger_on_the_ballot(self):
        self.assertEqual(words(person()), "Renominated for 2026")
        self.assertEqual(words(person(isCandidate=True, id="FEC_1")), "On the November ballot")

    def test_a_member_leaving_and_an_appointee_leaving(self):
        self.assertEqual(words(person(raceStatus="unlisted")), "Not running for re-election in 2026")
        self.assertEqual(words(person(raceStatus="withdrawn")), "Not running for re-election in 2026")
        self.assertEqual(words(person(raceStatus="unlisted", appointed=True)), "Not running in 2026")

    def test_an_independent_nominee_did_not_win_a_primary(self):
        self.assertEqual(words(person(isCandidate=True, party="Independent")), "On the November ballot")

    def test_an_all_party_primary_and_a_certified_list(self):
        self.assertEqual(words(person(allPartyPrimary="top-two")), "Advanced to the November ballot")
        self.assertEqual(words(person(raceStatusSource="certified")), "On the November ballot")
        self.assertEqual(words(person(isCandidate=True, raceStatus="unlisted",
                                      raceStatusSource="certified")), "Not on the November ballot")

    def test_louisianas_qualified_list(self):
        self.assertEqual(words(person(isCandidate=True, raceStatus="qualified",
                                      raceStatusSource="qualified")),
                         "On the November 3 open-primary ballot")
        self.assertEqual(words(person(isCandidate=True, raceStatus="unlisted",
                                      raceStatusSource="qualified")),
                         "Not on the November 3 open-primary ballot")

    def test_after_election_day_a_nominee_awaits_the_result(self):
        self.assertEqual(words(person(), post=True), "On the November ballot: awaiting result")
        self.assertEqual(words(person(raceStatus="elected"), post=True), "Re-elected in November")
        self.assertEqual(words(person(isCandidate=True, raceStatus="defeated"), post=True),
                         "Lost the November election")

    def test_a_filer_the_results_do_not_settle(self):
        self.assertEqual(words(person(isCandidate=True, raceStatus=None, maybeNamed=["A B"])),
                         "Result not matched")
        self.assertEqual(words(person(isCandidate=True, raceStatus=None, ballotUnknown=True)),
                         "Ballot status not known")
        self.assertEqual(words(person(isCandidate=True, raceStatus=None,
                                      unprinted={"kind": "write-in"})), "Write-in candidate")
        # No primary in the calendar and no results read: not known either.
        none = race(primaryDate=None, results=None)
        self.assertEqual(words(person(isCandidate=True, raceStatus=None), races=[none]),
                         "Ballot status not known")
        self.assertIsNone(words(person(isCandidate=True, raceStatus=None), races=[race()]))

    def test_a_member_running_for_another_seat_reads_as_that_race(self):
        member = person(raceStatus="unlisted", contestRaceId="S-TX-2026",
                        contestLabel="Senate • TX", alsoRunningId="FEC_S1")
        filing = person(id="FEC_S1", isCandidate=True, raceId="S-TX-2026", raceStatus="nominee")
        # The seat in words, as the dialog's status line says it (rules 4,
        # 96): "On the November ballot for Senate • TX" ran the card's label
        # into the line. A district is its code.
        self.assertEqual(words(member, filing), "On the November ballot for the U.S. Senate in Texas")
        moved = person(raceStatus="eliminated", contestRaceId="H-TX-33-2026",
                       raceStatusRace="H-TX-33-2026", contestLabel="House • TX-33")
        self.assertEqual(words(moved), "Lost the 2026 primary for TX-33")

    def test_the_seat_a_member_holds_is_in_words(self):
        # "; holds House • CA-3 until 2027-01-03" and "not seeking
        # re-election to House • IA-2" ran a card's label into a hover; the
        # seat held is one of a state's two Senate seats, a district's code,
        # or the one House seat of the District or a territory in its words
        # (rule 75), and anything else as it is.
        self.assertEqual(share.held_seat_in_words("Senate • KY"), "a U.S. Senate seat from Kentucky")
        self.assertEqual(share.held_seat_in_words("House • IA-2"), "IA-2")
        self.assertEqual(share.held_seat_in_words("House • WY-AL"), "WY-AL")
        self.assertEqual(share.held_seat_in_words("House • DC-AL"),
                         "the District of Columbia’s seat in the U.S. House")
        self.assertEqual(share.held_seat_in_words("House • VI-AL"),
                         "the U.S. Virgin Islands’ seat in the U.S. House")
        self.assertEqual(share.held_seat_in_words("House • PR-AL"), "Puerto Rico’s seat in the U.S. House")
        self.assertEqual(share.held_seat_in_words("Governor"), "Governor")
        self.assertEqual(share.held_seat_in_words(None), "")
        # One House seat, one form: the seat run for is written as the seat
        # held ("PR-AL" run for beside Puerto Rico's seat held, the first
        # version), and a state's at-large seat is its code both ways.
        for code in ("AS", "DC", "GU", "MP", "PR", "VI", "WY"):
            label = f"House • {code}-AL"
            self.assertEqual(share.seat_in_words(label), share.held_seat_in_words(label), label)
        self.assertEqual(share.seat_in_words("House • GU-AL"), "Guam’s seat in the U.S. House")
        # The table the render suite asks KYC.heldSeatInWords about holds
        # every state's Senate seat and every place's seat that is no state.
        rows = dict(share.status_table()["heldSeatWords"])
        self.assertEqual(rows["Senate • KY"], "a U.S. Senate seat from Kentucky")
        self.assertTrue(all(f"House • {code}-AL" in rows for code in ("AS", "DC", "GU", "MP", "PR", "VI")))
        self.assertFalse(any(" • " in words for label, words in rows.items() if label != "Governor"))

    def test_the_other_office_is_read_on_a_day_in_words(self):
        # "(read 2026-10-17)" stood on the share page beside the other
        # office, as in KYC.otherOffice's hover.
        member = person(otherOffice={"text": "Republican nominee for Governor of Alabama",
                                     "source": "https://en.wikipedia.org/wiki/X", "checked": "2026-10-17"})
        html = share.render_profile(member, "example.org", {member["id"]: member}, {})
        self.assertIn("(read Oct. 17, 2026)", html)
        self.assertNotIn("2026-10-17", html)

    def test_a_ballot_line_not_the_partys(self):
        self.assertEqual(words(person(isCandidate=True, ballotLine="Speak The Truth")),
                         "On the November ballot – Speak The Truth line")

    def test_a_senator_whose_seat_is_not_up_has_none(self):
        self.assertIsNone(words(person(chamber="Senate", raceId=None, raceStatus=None)))

    def test_post_election_is_the_day_the_results_were_read(self):
        self.assertFalse(share.post_election({"election": {"resultsAsOf": "2026-11-03"}}))
        self.assertTrue(share.post_election({"election": {"resultsAsOf": "2026-11-04"}}))
        self.assertEqual(share.post_election({"election": {"resultsAsOf": "2026-11-04T09:00"}}),
                         "2026-11-04")
        self.assertFalse(share.post_election({}))

    def test_an_open_primarys_december_round_is_its_general_election(self):
        # Louisiana's House seats: the Secretary of State's "Open U.S.
        # Representative General" on December 12, never a runoff (rule 75).
        la = race(id="H-LA-05-2026", state="LA", district=5, primaryKind="open",
                  generalRunoff="2026-12-12", primaryDate="2026-11-03")
        filer = person(id="FEC_LA", isCandidate=True, raceId="H-LA-05-2026", state="LA",
                       raceStatus="runoff", raceStatusRace="H-LA-05-2026")
        self.assertEqual(words(filer, races=[la], post="2026-11-05"),
                         "In the December 12 general election")
        # The day itself is not passed; the day after, with no result read,
        # it is in the past tense and awaiting one (rule 63).
        self.assertEqual(words(filer, races=[la], post="2026-12-12"),
                         "In the December 12 general election")
        self.assertEqual(words(filer, races=[la], post="2026-12-13"),
                         "Ran in the December 12 general election: awaiting result")
        # Read with no day (a bare True), the round is not said to be over.
        self.assertEqual(words(filer, races=[la], post=True), "In the December 12 general election")
        # The source is still the results page's.
        self.assertEqual(share.status_source(filer, {}), "Wikipedia's election results page")

    def test_georgias_runoff_keeps_its_words(self):
        ga = race(id="H-GA-13-2026", state="GA", district=13, generalRunoff="2026-12-01")
        filer = person(id="FEC_GA", isCandidate=True, raceId="H-GA-13-2026", state="GA",
                       raceStatus="runoff", raceStatusRace="H-GA-13-2026")
        self.assertEqual(words(filer, races=[ga], post="2026-11-05"),
                         "In the general election runoff")
        # A top-two primary's race with a runoff is not an open primary.
        ca = race(id="H-CA-03-2026", state="CA", primaryKind="top-two", generalRunoff="2026-12-01")
        other = dict(filer, raceId=ca["id"], raceStatusRace=ca["id"])
        self.assertEqual(words(other, races=[ca], post="2026-11-05"),
                         "In the general election runoff")

    def test_georgias_runoff_is_in_the_past_tense_after_its_day(self):
        # December 1 (overrides.GENERAL_RUNOFFS): on the day itself the two
        # are still in it; read after it with no result marked, they ran in
        # it and await the result, as Louisiana's December round does
        # (rule 63). Nothing here knows Georgia: the date is the race's.
        day = overrides.GENERAL_RUNOFFS["GA"][0]
        ga = race(id="H-GA-13-2026", state="GA", district=13, generalRunoff=day)
        filer = person(id="FEC_GA", isCandidate=True, raceId="H-GA-13-2026", state="GA",
                       raceStatus="runoff", raceStatusRace="H-GA-13-2026")
        self.assertEqual(words(filer, races=[ga], post=day), "In the general election runoff")
        self.assertEqual(words(filer, races=[ga], post="2026-12-02"),
                         "Ran in the December 1 general election runoff: awaiting result")
        # Read with no day (a bare True), the runoff is not said to be over.
        self.assertEqual(words(filer, races=[ga], post=True), "In the general election runoff")
        # A sitting member in it reads the same words.
        member = person(raceId="H-GA-13-2026", state="GA", raceStatus="runoff",
                        raceStatusRace="H-GA-13-2026")
        self.assertEqual(words(member, races=[ga], post="2026-12-02"),
                         "Ran in the December 1 general election runoff: awaiting result")
        self.assertEqual(share.status_source(filer, {}), "Wikipedia's election results page")
        # Once the result is read, it is the runoff's result, not "awaiting".
        won = dict(filer, raceStatus="elected", raceStatusDecided={"date": day, "open": False})
        self.assertEqual(words(won, races=[ga], post="2026-12-02"), "Won the December 1 runoff")
        lost = dict(won, raceStatus="defeated")
        self.assertEqual(words(lost, races=[ga], post="2026-12-02"), "Lost the December 1 runoff")

    def test_every_general_runoff_is_in_the_past_tense_after_its_own_day(self):
        # Guam's and the Virgin Islands' November 17 (GENERAL_RUNOFFS since
        # results night), read beside Georgia's: each by its race's own date,
        # so read on November 18 one has been held and the other has not, and
        # Louisiana's December round is still ahead.
        for state, entry in overrides.GENERAL_RUNOFFS.items():
            day = entry[0]
            year, month, number = (int(part) for part in day.split("-"))
            named = f"{share._MONTHS[month - 1]} {number}"
            ahead = race(id=f"H-{state}-01-2026", state=state, generalRunoff=day)
            filer = person(id="FEC_RUNOFF", isCandidate=True, raceId=ahead["id"], state=state,
                           raceStatus="runoff", raceStatusRace=ahead["id"])
            self.assertEqual(words(filer, races=[ahead], post=day), "In the general election runoff")
            after = f"{year}-{month:02d}-{number + 1:02d}"
            self.assertEqual(words(filer, races=[ahead], post=after),
                             f"Ran in the {named} general election runoff: awaiting result")
        guam = race(id="H-GU-AL-2026", state="GU", generalRunoff="2026-11-17")
        ga = race(id="H-GA-13-2026", state="GA", generalRunoff="2026-12-01")
        la = race(id="H-LA-05-2026", state="LA", primaryKind="open", generalRunoff="2026-12-12")
        read = {}
        for each in (guam, ga, la):
            filer = person(id="FEC_RUNOFF", isCandidate=True, raceId=each["id"],
                           raceStatus="runoff", raceStatusRace=each["id"])
            read[each["state"]] = words(filer, races=[each], post="2026-11-18")
        self.assertEqual(read, {
            "GU": "Ran in the November 17 general election runoff: awaiting result",
            "GA": "In the general election runoff",
            "LA": "In the December 12 general election"})

    def test_a_members_other_run_in_a_runoff_ran_once_it_was_held(self):
        # KYC.contestLine's "awaiting" stage: Mike Collins, a House member in
        # Georgia's Senate runoff, "is running" until it is held, then "ran";
        # asked of the status table too, with no race, it never met the day.
        for day, kind in ((overrides.GENERAL_RUNOFFS["GA"][0], None),
                          (overrides.GENERAL_RUNOFFS["GU"][0], None),
                          ("2026-12-12", "open")):
            rows = [row for row in share.status_table()["contestRounds"]
                    if row[1] == day and row[0] == kind and not row[3]]
            self.assertEqual([row[4] for row in rows],
                             ["is running for the U.S. Senate in Alabama",
                              "is running for the U.S. Senate in Alabama",
                              "ran for the U.S. Senate in Alabama; the result is awaited"], day)

    def test_no_other_status_reads_georgias_runoff(self):
        ga = race(id="H-GA-13-2026", state="GA", generalRunoff="2026-12-01")
        for status in ("elected", "defeated", "nominee", "eliminated", "withdrawn", "unlisted"):
            filer = person(id="FEC_GA", isCandidate=True, raceId=ga["id"], raceStatus=status,
                           raceStatusRace=ga["id"])
            plain = dict(filer, raceId="H-TX-03-2026", raceStatusRace="H-TX-03-2026")
            self.assertEqual(words(filer, races=[ga], post="2026-12-02"),
                             words(plain, races=[race()], post="2026-12-02"), status)

    def test_no_other_status_reads_the_december_round(self):
        la = race(id="H-LA-05-2026", primaryKind="open", generalRunoff="2026-12-12")
        for status in ("elected", "defeated", "nominee", "qualified", "eliminated"):
            filer = person(id="FEC_LA", isCandidate=True, raceId=la["id"], raceStatus=status,
                           raceStatusRace=la["id"])
            plain = dict(filer, raceId="H-TX-03-2026", raceStatusRace="H-TX-03-2026")
            self.assertEqual(words(filer, races=[la], post="2026-12-13"),
                             words(plain, races=[race()], post="2026-12-13"), status)


class TestStatusTable(unittest.TestCase):
    """The words a page without scripts shows, for every case the status
    table has, are in tests/fixtures/share_status_words.json, which the
    render suite asks the page code (KYC.raceStatus) about, row by row: a
    word changed on one side fails the day it changes, not the night a
    November result is first read (PR #121 review)."""

    def test_the_fixture_is_this_codes(self):
        with open(share.STATUS_TABLE, encoding="utf-8", newline="") as handle:
            on_disk = handle.read()
        self.assertEqual(on_disk, share.status_table_text(),
                         'regenerate: python -c "from kyc import share; share.write_status_table()" '
                         "after making the same change in assets/kyc.js")

    def test_it_holds_every_status_and_the_november_words(self):
        table = share.status_table()
        labels = {row[-2] for row in table["statuses"]}
        for words in ("Elected in November", "Re-elected in November", "Lost re-election in November",
                      "In the general election runoff", "On the November ballot: awaiting result",
                      "In the December 12 general election",
                      "Ran in the December 12 general election: awaiting result",
                      "Ran in the December 1 general election runoff: awaiting result",
                      "Elected on December 12", "Lost the December 12 general election",
                      "Re-elected on December 12", "Lost re-election on December 12",
                      "Won the December 1 runoff", "Lost the December 1 runoff",
                      "Re-elected in the December 1 runoff",
                      "Lost re-election in the December 1 runoff",
                      "Advanced to the November ballot", "Not on the November 3 open-primary ballot"):
            self.assertIn(words, labels)
        self.assertEqual({row[0] for row in table["statuses"]}, set(share._RACE_STATUS))

    def test_the_record_phase_says_a_member_who_did_not_run_left(self):
        # On January 10 a member who left on January 3 read "Leaving seat"
        # and "Not running for re-election in 2026" (PR #225 review).
        table = share.status_table()
        # A statuses row: status, allParty, source, round, runoff, held,
        # decided, own, appointed, unconfirmed, minor, post, label, off.
        after = {tuple(row[:3] + row[7:10]): row[12] for row in table["statuses"]
                 if row[11] and not row[3] and not row[4] and not row[5] and not row[6]
                 and not row[10]}
        record = {tuple(row[:6]): row[6] for row in table["record"]}
        labels = set(record.values())
        self.assertIn("Did not run for re-election in 2026", labels)
        self.assertIn("Did not run in 2026", labels)
        self.assertFalse({w for w in labels if w.startswith("Not running")})
        for key, words in record.items():
            leaving = after[key].startswith("Not running")
            self.assertEqual(words.startswith("Did not run"), leaving, key)
            if not leaving:
                self.assertEqual(words, after[key], key)

    def test_post_election_carries_the_record_phase(self):
        campaign = share.post_election({"election": {"resultsAsOf": "2026-11-10",
                                                     "phase": "campaign"}})
        record = share.post_election({"election": {"resultsAsOf": "2027-01-04",
                                                   "phase": "record"}})
        self.assertEqual((campaign, campaign.record), ("2026-11-10", False))
        self.assertEqual((record, record.record), ("2027-01-04", True))
        member = {"id": "X", "isCandidate": False, "raceStatus": "unlisted", "raceId": "H-AL-02-2026"}
        self.assertEqual(share.standing(member, {}, {}, campaign)[0],
                         "Not running for re-election in 2026")
        self.assertEqual(share.standing(member, {}, {}, record)[0],
                         "Did not run for re-election in 2026")
        self.assertEqual(share.standing(dict(member, appointed=True), {}, {}, record)[0],
                         "Did not run in 2026")

    def test_a_former_member_has_left_once_the_election_has_passed(self):
        # A December resignation is archived before January 3, and read "Not
        # running for re-election in 2026" and "Leaving seat" about someone
        # who had left (PR #226 review): past tense from the day after
        # Election Day, whatever the phase. A sitting member keeps the
        # campaign's words until the new Congress sits.
        after = share.ResultsDay("2026-12-16")
        member = {"id": "X", "isCandidate": False, "raceStatus": "unlisted",
                  "raceId": "H-AL-02-2026"}
        gone = dict(member, formerMember={"left": "2026-12-15", "congress": 119})
        self.assertEqual(share.standing(member, {}, {}, after)[0],
                         "Not running for re-election in 2026")
        self.assertEqual(share.standing(gone, {}, {}, after)[0],
                         "Did not run for re-election in 2026")
        self.assertEqual(share.standing(dict(gone, appointed=True), {}, {}, after)[0],
                         "Did not run in 2026")
        self.assertEqual(share.standing(gone, {}, {}, False)[0],
                         "Not running for re-election in 2026")
        rows = share.status_table()["former"]
        self.assertTrue(any(r[2] and not r[3] and r[4] == "Did not run for re-election in 2026"
                            for r in rows))
        self.assertFalse(any(r[2] and (r[4] or "").startswith("Not running") for r in rows))

    def test_the_others_on_a_ballot_whose_seat_the_record_fills(self):
        # LA-4's head read "Seated: Mike Johnson" over four people "Awaiting
        # result" (the review of PR #227): once the record seats someone for
        # the term, the others were on the ballot, credited to the record,
        # never awaiting and never said to have lost. A member who moved and
        # sits elsewhere fills nobody's seat.
        record = share.ResultsDay("2026-11-10", record=True)
        race = {"id": "H-LA-04-2026", "incumbentIds": ["J000299"],
                "candidateIds": ["J000299", "FEC_X"],
                "incumbent": {"profileId": "J000299", "seated": True}}
        winner = {"id": "J000299", "name": "Mike Johnson", "isCandidate": False,
                  "raceId": "H-LA-04-2026", "raceStatus": "nominee",
                  "term_start": "2027-01-03 - 2029-01-03"}
        other = {"id": "FEC_X", "name": "Pat Other", "isCandidate": True,
                 "raceId": "H-LA-04-2026", "raceStatus": "nominee"}
        by_id = {p["id"]: p for p in (winner, other)}
        races = {race["id"]: race}
        self.assertEqual(share.standing(winner, by_id, races, record)[0], "Seated for the 2027–2029 term")
        self.assertEqual(share.standing(other, by_id, races, record)[0], "Was on the November ballot")
        self.assertEqual(share.status_source(other, by_id, races, record), share.SEATED_SOURCE)
        # Before the new Congress sits, or with nobody seated in the seat,
        # the result is still awaited.
        self.assertEqual(share.standing(other, by_id, races, share.ResultsDay("2026-11-10"))[0],
                         "On the November ballot: awaiting result")
        moved = dict(race, incumbent={"profileId": "J000299", "seated": False})
        self.assertEqual(share.standing(other, by_id, {race["id"]: moved}, record)[0],
                         "On the November ballot: awaiting result")


class TestSharePhoto(unittest.TestCase):
    """A share image is a photograph that came by a sourced route (rule 24),
    or the site's card: never a URL from a fallback chain."""

    def test_the_articles_own_sizes_the_clerks_and_a_credited_campaigns(self):
        sized = person(photoSet=[[120, "https://u.test/120px-a.jpg"], [330, "https://u.test/330px-a.jpg"],
                                 [960, "https://u.test/960px-a.jpg"]],
                       photo_url="https://u.test/960px-a.jpg", photoSource="wikipedia")
        self.assertEqual(share.og_photo(sized), "https://u.test/330px-a.jpg")
        clerk = person(photo_url="https://clerk.house.gov/images/members/X000001.jpg",
                       photoSource="clerk.house.gov")
        self.assertEqual(share.og_photo(clerk), clerk["photo_url"])
        campaign = person(photo_url="https://site.test/me.jpg", photoSource="campaign-site",
                          photoCredit={"by": "The campaign"})
        self.assertEqual(share.og_photo(campaign), campaign["photo_url"])

    def test_anything_else_is_the_card(self):
        for item in (person(photo_url="https://site.test/me.jpg", photoSource="campaign-site"),
                     person(photo_url="https://upload.wikimedia.org/x.jpg", photoSource="wikipedia"),
                     person(photo_url="https://en.wikipedia.org/wiki/Special:FilePath/Test_Member.jpg",
                            photoSource="clerk.house.gov"),
                     person(photo_url="http://clerk.house.gov/images/members/X.jpg",
                            photoSource="clerk.house.gov"),
                     person(photos=["https://clerk.house.gov/images/members/X.jpg"])):
            self.assertIsNone(share.og_photo(item), item)
        page = share.render_profile(person(), "example.org", {}, {})
        self.assertIn('<meta property="og:image" content="https://example.org/assets/social-card.png">', page)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)


class TestSharePages(unittest.TestCase):

    def page(self, item=None, **kwargs):
        item = item or person(**kwargs)
        return share.render_profile(item, "example.org", {item["id"]: item},
                                    {"H-TX-03-2026": race()})

    def test_its_own_address_title_description_and_view(self):
        page = self.page()
        self.assertIn('<link rel="canonical" href="https://example.org/p/X000001.html">', page)
        self.assertIn('<meta property="og:url" content="https://example.org/p/X000001.html">', page)
        self.assertIn("<title>Test Member — Know Your Candidate</title>", page)
        # The seat in words, and who says where they stand (PR #121 review):
        # "member for House • TX-3" read as a glitch in an unfurl.
        self.assertIn('content="Test Member (Republican), member of the U.S. House for TX-3: '
                      'Renominated for 2026, per Wikipedia&#x27;s election results page."', page)
        self.assertIn('<p class="share-source faint">Source: Wikipedia&#x27;s election results '
                      'page.</p>', page)
        self.assertIn('<a id="shareView" href="../index.html#/profile/X000001">', page)
        self.assertIn('<a href="../r/H-TX-03-2026.html">TX-3 — U.S. House</a>', page)
        self.assertIn('<script src="../assets/kyc-share.js"></script>', page)

    def test_no_inline_script_nothing_dated_and_small(self):
        page = self.page()
        self.assertEqual(emit.inline_script_problems(page), [])
        self.assertNotIn('http-equiv="refresh"', page)
        self.assertIsNone(re.search(r"20\d\d-\d\d-\d\d", page))
        self.assertLess(len(page.encode("utf-8")), 4000)

    def test_a_candidate_and_a_former_member_say_so(self):
        self.assertIn("(Republican), candidate for the U.S. House in TX-3",
                      self.page(person(id="FEC_1", isCandidate=True)))
        self.assertIn("former member of the U.S. House for TX-3",
                      self.page(person(formerMember={"left": "2026-12-01"})))
        self.assertIn("member of the U.S. Senate for Texas",
                      self.page(person(chamber="Senate", officeLabel="Senate • TX")))
        self.assertIn("member of the U.S. House for Alaska (at large)",
                      self.page(person(state="AK", officeLabel="House • AK-AL")))

    def test_a_territory_is_not_the_state(self):
        page = self.page(person(state="GU", officeLabel="House • GU-AL"))
        self.assertIn("Guam&#x27;s page</a>", page)
        self.assertNotIn("the state", page)

    def test_a_races_page_splits_its_people_as_the_state_page_does(self):
        moved = person(contestRaceId="H-TX-04-2026", contestLabel="House • TX-4", renumbered=True)
        running = person(id="FEC_A", name="Ann Able", isCandidate=True, party="Democrat")
        out = person(id="FEC_B", name="Bo Bee", isCandidate=True, raceStatus="eliminated")
        r = race(candidateIds=["FEC_A", "FEC_B"],
                 results={"otherNominees": ["Cy Dee"], "otherParties": {"Cy Dee": "Green"}})
        by_id = {p["id"]: p for p in (moved, running, out)}
        page = share.render_race(r, "example.org", by_id, {r["id"]: r})
        self.assertIn('Held by <a href="../p/X000001.html">Test Member</a>, who is running in TX-4 '
                      "under the state’s new district map.", page)
        self.assertIn('<li data-id="FEC_A"><a href="../p/FEC_A.html">Ann Able</a> (Democrat): '
                      '<span class="share-standing">On the November ballot</span></li>', page)
        self.assertIn('data-race-out="H-TX-03-2026">\n    <li data-id="FEC_B">', page)
        self.assertIn("with no FEC filing over $5,000 and so no profile here: Cy Dee (Green).", page)
        self.assertIn('href="../states/tx.html#race-H-TX-03-2026"', page)
        description = re.search(r'<meta name="description" content="([^"]*)"', page).group(1)
        self.assertIn("Ann Able (Democrat): On the November ballot.", description)
        self.assertNotIn("Bo Bee", description)

    def test_where_a_member_leaving_is_going_and_when_a_seat_not_up_is_next(self):
        other = {"text": "Republican nominee for Governor of Texas",
                 "source": "https://en.wikipedia.org/wiki/2026_Texas_gubernatorial_election",
                 "checked": "2026-10-17"}
        leaving = person(raceStatus="unlisted", otherOffice=other)
        page = self.page(leaving)
        self.assertIn('<p class="share-other">Republican nominee for Governor of Texas.', page)
        self.assertIn("Not running for re-election in 2026, per Wikipedia&#x27;s election results "
                      "page; Republican nominee for Governor of Texas.", page)
        # Not a race he is in: the seat's.
        self.assertIn("The seat’s 2026 race: <a", page)
        after = share.render_profile(leaving, "example.org", {"X000001": leaving},
                                     {"H-TX-03-2026": race()}, post=True)
        self.assertIn("Was the Republican nominee for Governor of Texas", after)
        senator = person(chamber="Senate", officeLabel="Senate • TX", raceId=None, raceStatus=None,
                         seatUp2026=False, electionYear=2030)
        page = self.page(senator)
        self.assertIn('<p class="share-next">Seat up in 2030</p>', page)
        self.assertIn("member of the U.S. Senate for Texas: seat up in 2030.", page)
        self.assertNotIn("share-next", self.page(person(seatUp2026=True, electionYear=2026)))

    def test_each_status_credits_its_source(self):
        by_id = {}
        self.assertEqual(share.status_source(person(), by_id), "Wikipedia's election results page")
        self.assertEqual(share.status_source(person(raceStatusSource="certified",
                                                    raceStatusSourceName="the Test Division"), by_id),
                         "the Test Division")
        self.assertEqual(share.status_source(person(raceStatus="qualified", isCandidate=True,
                                                    raceStatusSource="qualified"), by_id),
                         "the Secretary of State's Candidate Inquiry")
        self.assertEqual(share.status_source(person(isCandidate=True, raceStatus=None,
                                                    unprinted={"kind": "write-in", "source": "the list"}),
                                             by_id), "the list")
        self.assertIsNone(share.status_source(person(isCandidate=True, raceStatus=None,
                                                     ballotUnknown=True), by_id))
        # A member running elsewhere: their filing's source.
        member = person(raceStatus="unlisted", contestRaceId="S-TX-2026",
                        contestLabel="Senate • TX", alsoRunningId="FEC_S1")
        filing = person(id="FEC_S1", isCandidate=True, raceId="S-TX-2026", raceStatus="nominee",
                        raceStatusSource="certified", raceStatusSourceName="the Texas list")
        self.assertEqual(share.status_source(member, {"FEC_S1": filing}), "the Texas list")
        self.assertIn("On the November ballot for the U.S. Senate in Texas, per the Texas list.",
                      share.describe(member, {"FEC_S1": filing, member["id"]: member}, {})[1])

    def test_a_race_marks_its_holder_and_says_who_says_where_each_stands(self):
        challenger = person(id="FEC_A", name="Ann Able", isCandidate=True, party="Democrat",
                            raceStatusSource="certified", raceStatusSourceName="the Texas list")
        holder = person(name="Test M. Member")
        r = race(candidateIds=["FEC_A"], special=True,
                 incumbent={"name": "Test Middle Member", "party": "Republican", "seated": True})
        by_id = {p["id"]: p for p in (holder, challenger)}
        page = share.render_race(r, "example.org", by_id, {r["id"]: r})
        self.assertIn('<a href="../p/X000001.html">Test M. Member</a> (Republican), '
                      '<span class="share-holder">holds the seat</span>: ', page)
        self.assertNotIn('Ann Able</a> (Democrat), <span class="share-holder">', page)
        self.assertIn("Where each stands: per Wikipedia&#x27;s election results page and the "
                      "Texas list.", page)
        self.assertIn("<h1>TX-3 — U.S. House: the 2026 special election</h1>", page)
        description = share.describe_race(r, by_id, {r["id"]: r})
        # The holder under the name the list gives them, not the record's.
        self.assertIn("Held by Test M. Member (Republican).", description)
        # Who says so comes before the list, where an unfurler's cut cannot
        # reach it (PR #123 review).
        self.assertIn("Where each stands, per Wikipedia's election results page and the Texas "
                      "list: ", description)
        self.assertTrue(description.endswith("."), description)

    def test_a_long_race_description_stops_and_says_how_many_more(self):
        ids = [f"FEC_{i:02d}" for i in range(12)]
        people = [person(id=i, name=f"Candidate Number {i} Longname", isCandidate=True,
                         party="Republican", raceStatusSource="certified",
                         raceStatusSourceName="the Texas list") for i in ids]
        r = race(candidateIds=ids)
        by_id = {p["id"]: p for p in people}
        description = share.describe_race(r, by_id, {r["id"]: r})
        self.assertLessEqual(len(description), share.DESCRIPTION_MAX, description)
        self.assertLess(description.index("Where each stands, per"), 200, description)
        shown = description.count("Candidate Number")
        self.assertGreaterEqual(shown, 1)
        self.assertTrue(description.endswith(f"; and {12 - shown} more in this race."), description)
        # A race that fits is listed whole.
        short = race(candidateIds=ids[:2])
        whole = share.describe_race(short, by_id, {short["id"]: short})
        self.assertEqual(whole.count("Candidate Number"), 2)
        self.assertNotIn("more in this race", whole)

    def test_a_decided_race_names_its_winner_first(self):
        # KY-6's description named two who lost and cut to "and 1 more in this
        # race": a shared link never said who won (PR #218 review).
        ids = [f"FEC_{i:02d}" for i in range(12)]
        people = [person(id=i, name=f"Aaron Candidate {i} Longname", isCandidate=True,
                         party="Republican", raceStatus="defeated") for i in ids]
        people[-1].update(name="Zach Zed Winner", raceStatus="elected")
        r = race(candidateIds=ids)
        by_id = {p["id"]: p for p in people}
        description = share.describe_race(r, by_id, {r["id"]: r}, post=True)
        self.assertIn("more in this race", description)
        self.assertIn("Zach Zed Winner", description)
        self.assertLess(description.index("Zach Zed Winner"),
                        description.index("Aaron Candidate"), description)

    def test_a_holder_who_has_left_holds_nothing(self):
        r = race(incumbent={"name": "Gone Member", "party": "Republican", "seated": False},
                 incumbentIds=[])
        self.assertNotIn("Held by", share.describe_race(r, {}, {}))

    # Once the new Congress sits (the January rehearsal of 2026-11-10): a
    # member seated for the seat they won has no other run on their profile,
    # and the share pages marked Andy Barr, a senator, "holds the seat" on
    # KY-6, Ken Calvert on CA-41 and Blake Moore on UT-1.
    def _seat_left(self, mover, sits=False):
        dembo = person(id="FEC_D", name="Zach Dembo", isCandidate=True, party="Democrat",
                       raceId="H-KY-06-2026", raceStatus="elected")
        r = race(id="H-KY-06-2026", state="KY", district=6, label="KY-6 — U.S. House",
                 incumbentIds=[mover["id"]], candidateIds=["FEC_D"],
                 incumbent={"name": mover["name"], "party": "Republican",
                            "profileId": mover["id"], "seated": sits})
        by_id = {p["id"]: p for p in (mover, dembo)}
        return r, by_id, share.render_race(r, "example.org", by_id, {r["id"]: r},
                                           post=True), share.describe_race(r, by_id, {r["id"]: r}, post=True)

    def test_a_member_seated_for_the_senate_seat_they_won_holds_nothing_they_left(self):
        barr = person(id="B001282", name="Andy Barr", state="KY", raceId="S-KY-2026",
                      raceRole="winner", heldRaceId="H-KY-06-2026", officeLabel="Senate • KY",
                      chamber="Senate", raceStatus="elected", raceStatusRace="S-KY-2026")
        r, by_id, page, description = self._seat_left(barr)
        self.assertTrue(share.moved_from(r, barr))
        self.assertFalse(share.sits_in(r, barr))
        self.assertFalse(share.holds(r, barr))
        self.assertIn('<a href="../p/B001282.html">Andy Barr</a>, who held this seat, won the race '
                      "for the U.S. Senate in Kentucky.", page)
        self.assertNotIn("holds the seat", page)
        self.assertNotIn("Held by", page + description)
        self.assertIn("Andy Barr, who held this seat, won the race for the U.S. Senate in "
                      "Kentucky.", description)
        # Apart from the race's people: never "Elected" on the seat he left.
        self.assertNotIn('data-id="B001282"', page)
        self.assertNotIn("Andy Barr (Republican): Elected", description)

    def test_one_seated_early_in_the_seat_they_won_is_said_to_have_won_it(self):
        # Kevin Hern won Oklahoma's Senate special election and its regular
        # one and was sworn in on 2026-11-30 for the rest of the old term
        # (raceRole "successor"): OK-1, which he held, said he "ran for" the
        # U.S. Senate in Oklahoma, the result he won left out.
        hern = person(id="H001082", name="Kevin Hern", state="OK", raceId="S-OK-2026",
                      raceRole="successor", heldRaceId="H-OK-01-2026", officeLabel="Senate • OK",
                      chamber="Senate", raceStatus="elected", raceStatusRace="S-OK-2026")
        r, by_id, page, description = self._seat_left(dict(hern, id="H001082"))
        self.assertTrue(share.won_elsewhere(r, hern))
        self.assertIn("Kevin Hern, who held this seat, won the race for the U.S. Senate in "
                      "Oklahoma.", description)
        self.assertNotIn("ran for", page + description)
        # Seated there and beaten, or never elected in it: no win is said.
        for status in ("defeated", "nominee"):
            self.assertFalse(share.won_elsewhere(r, dict(hern, raceStatus=status)), status)
        self.assertFalse(share.won_elsewhere(r, dict(hern, raceStatusRace="H-OK-01-2026")))

    def test_a_member_reelected_under_a_new_number_is_said_so_on_the_seat_they_left(self):
        calvert = person(id="C000059", name="Ken Calvert", state="CA", raceId="H-CA-40-2026",
                         raceRole="winner", renumbered=True, officeLabel="House • CA-40",
                         raceStatus="elected", raceStatusRace="H-CA-40-2026")
        r, by_id, page, _description = self._seat_left(calvert)
        self.assertIn("Ken Calvert</a>, who held this seat, was re-elected in CA-40 under the "
                      "state’s new district map.", page)
        self.assertNotIn("holds the seat", page)

    def test_a_holder_who_left_after_running_elsewhere_is_never_held_by(self):
        kiley = person(id="K000401", name="Kevin Kiley", state="CA", raceId="H-CA-03-2026",
                       formerMember={"left": "2027-01-03"}, renumbered=True,
                       contestRaceId="H-CA-06-2026", contestLabel="House • CA-6",
                       raceStatus="defeated", raceStatusRace="H-CA-06-2026")
        r, by_id, page, description = self._seat_left(kiley)
        self.assertIn("Kevin Kiley</a>, who held this seat, ran in CA-6 under the state’s new "
                      "district map, and lost in November.", page)
        self.assertNotIn("Held by", page + description)
        # While they sat in it, the campaign's words are unchanged.
        sitting = dict(kiley)
        sitting.pop("formerMember")
        r, by_id, page, description = self._seat_left(sitting, sits=True)
        self.assertIn("Held by <a", page)
        self.assertTrue(description.split(" — U.S. House. ")[1].startswith(
            "Held by Kevin Kiley, who ran in CA-6"), description)

    def test_a_seat_in_a_sentence_is_in_words(self):
        # "Held by Andy Barr, who was elected to Senate KY in November": the
        # card's label with its bullet taken out, run into a sentence (rules
        # 4, 96). A Senate seat is in words, a House district its code.
        self.assertEqual([share.seat_in_words(label) for label in (
            "Senate • KY", "House • TX-33", "House • WY-AL", "Governor")],
            ["the U.S. Senate in Kentucky", "TX-33", "WY-AL", "Governor"])
        table = share.status_table()
        clauses = ([row[-1] for row in table["contest"]] + [row[-1] for row in table["contestRounds"]]
                   + [row[-1] for row in table["contestSeats"]] + [row[-1] for row in table["moved"]])
        label = re.compile(r"\b(?:Senate|House) [A-Z]{2}\b|•")
        self.assertEqual([c for c in clauses if label.search(c)], [])
        for status in ("", "nominee", "elected", "defeated", "eliminated", "withdrawn", "unlisted"):
            for post in (False, "2026-11-05"):
                for rid, seat, words in (("S-KY-2026", "Senate • KY", "the U.S. Senate in Kentucky"),
                                         ("H-TX-33-2026", "House • TX-33", "TX-33")):
                    member = person(id="M", contestLabel=seat, contestRaceId=rid,
                                    raceStatusRace=rid, raceStatus=status)
                    clause = share.contest_clause(member, {}, {}, post)
                    self.assertIn(" " + words, clause, (status, post))
        # Every stage the decided words name, and the moved holder's.
        self.assertIn("was elected to the U.S. Senate in Alabama in November",
                      [row[-1] for row in table["contest"]])
        self.assertIn("A Member, who held this seat, won the race for the U.S. Senate in Alabama.",
                      [row[-1] for row in table["moved"]])

    def test_the_seat_words_of_a_race_id(self):
        self.assertEqual([share.seat_words(r) for r in ("S-KY-2026", "H-CA-40-2026", "H-WY-00-2026")],
                         ["Senate KY", "CA-40", "WY-AL"])

    def test_the_pages_do_not_carry_the_builds_time(self):
        profiles = [person(), person(id="FEC_A", isCandidate=True)]
        races = [race(candidateIds=["FEC_A"])]
        before = os.environ.get("SOURCE_DATE_EPOCH")
        try:
            os.environ["SOURCE_DATE_EPOCH"] = "1000000000"
            first = share.render_all(profiles, races, "example.org")
            os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
            second = share.render_all(profiles, races, "example.org")
        finally:
            if before is None:
                os.environ.pop("SOURCE_DATE_EPOCH", None)
            else:
                os.environ["SOURCE_DATE_EPOCH"] = before
        self.assertEqual(first, second)
        self.assertEqual(sorted(first), ["p/FEC_A.html", "p/X000001.html", "r/H-TX-03-2026.html"])


class TestSharePagesAreBuiltAndVerified(unittest.TestCase):
    """Generated on every build, and checked by verify like every other
    generated page (rule 18): a hand edit, a missing page and a page for
    someone the data no longer holds are each reported."""

    def test_written_checked_and_cleaned_up(self):
        people = [person(), person(id="FEC_A", isCandidate=True, name="Ann Able")]
        races = [race(candidateIds=["FEC_A"])]
        summary = {"states": {}}
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, emit.SITE_DIR))
            with open(os.path.join(tmp, emit.CNAME_FILE), "w", encoding="utf-8") as f:
                f.write("example.org\n")
            emit.write_state_pages(people, tmp, summary=summary, stamp_from=ROOT, races=races)
            site = os.path.join(tmp, emit.SITE_DIR)
            self.assertEqual(sorted(os.listdir(os.path.join(site, "p"))),
                             ["FEC_A.html", "X000001.html"])
            self.assertEqual(os.listdir(os.path.join(site, "r")), ["H-TX-03-2026.html"])
            with open(os.path.join(site, "sitemap.xml"), encoding="utf-8") as f:
                xml = f.read()
            self.assertIn("<loc>https://example.org/p/FEC_A.html</loc>", xml)
            self.assertIn("<loc>https://example.org/r/H-TX-03-2026.html</loc>", xml)
            with open(os.path.join(site, "states", "tx.html"), encoding="utf-8") as f:
                state = f.read()
            self.assertIn('<h1 class="state-title">Texas</h1>', state)
            self.assertIn('<a href="../p/FEC_A.html">Ann Able</a>', state)
            self.assertEqual(emit.check_state_pages(people, tmp, summary, ROOT, races), [])

            with open(os.path.join(site, "p", "FEC_A.html"), "a", encoding="utf-8") as f:
                f.write("<!-- by hand -->")
            with open(os.path.join(site, "p", "GONE.html"), "w", encoding="utf-8") as f:
                f.write("<!DOCTYPE html>")
            found = {os.path.basename(rel): why
                     for rel, why in emit.check_state_pages(people, tmp, summary, ROOT, races)}
            self.assertEqual(found, {"FEC_A.html": "stale", "GONE.html": "orphaned"})
            # The data changed: the state page and the sitemap with it.
            fewer = people[:1]
            found = {os.path.basename(rel)
                     for rel, _ in emit.check_state_pages(fewer, tmp, summary, ROOT, [race()])}
            self.assertTrue({"tx.html", "sitemap.xml", "FEC_A.html", "GONE.html"} <= found, found)

            emit.write_state_pages(people, tmp, summary=summary, stamp_from=ROOT, races=races)
            self.assertFalse(os.path.exists(os.path.join(site, "p", "GONE.html")))
            self.assertEqual(emit.check_state_pages(people, tmp, summary, ROOT, races), [])

    def test_a_page_shared_under_an_id_the_profile_no_longer_has_stays(self):
        # Filings fold (rule 25) and filers are seated: the id a link was
        # shared under stops being a profile's. Its page is kept, as the
        # profile's, pointing at its own page - never a 404 - and no page is
        # made for an id nobody shared.
        people = [person(), person(id="FEC_A", isCandidate=True, name="Ann Able",
                                   otherFecIds=["H6TX03999"], fecCandidateId="H6TX03111")]
        races = [race(candidateIds=["FEC_A"])]
        summary = {"states": {}}
        self.assertEqual(sorted(share.aliases(people)), ["FEC_H6TX03111", "FEC_H6TX03999"])
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, emit.SITE_DIR, "p"))
            with open(os.path.join(tmp, emit.CNAME_FILE), "w", encoding="utf-8") as f:
                f.write("example.org\n")
            old = os.path.join(tmp, emit.SITE_DIR, "p", "FEC_H6TX03999.html")
            with open(old, "w", encoding="utf-8") as f:
                f.write("<!DOCTYPE html><title>Ann Able, before the fold</title>")
            emit.write_state_pages(people, tmp, summary=summary, stamp_from=ROOT, races=races)
            pages_dir = os.path.join(tmp, emit.SITE_DIR, "p")
            self.assertEqual(sorted(os.listdir(pages_dir)),
                             ["FEC_A.html", "FEC_H6TX03999.html", "X000001.html"])
            with open(old, encoding="utf-8") as f:
                kept = f.read()
            self.assertIn('<link rel="canonical" href="https://example.org/p/FEC_A.html">', kept)
            self.assertIn('<a id="shareView" href="../index.html#/profile/FEC_A">', kept)
            self.assertEqual(emit.check_state_pages(people, tmp, summary, ROOT, races), [])
            with open(os.path.join(tmp, emit.SITE_DIR, "sitemap.xml"), encoding="utf-8") as f:
                self.assertNotIn("FEC_H6TX03999", f.read())
            # A hand edit to it is seen like any other.
            with open(old, "a", encoding="utf-8") as f:
                f.write("<!-- by hand -->")
            self.assertEqual(emit.check_state_pages(people, tmp, summary, ROOT, races),
                             [(os.path.join(emit.SITE_DIR, "p", "FEC_H6TX03999.html"), "stale")])

    def test_the_share_folders_are_committed(self):
        # Whether the committed pages are this build's is verify's question,
        # asked of the real site in the CI gate (emit.check_state_pages);
        # here, only that the folders exist and hold pages.
        site = os.path.join(ROOT, emit.SITE_DIR)
        self.assertGreater(len(os.listdir(os.path.join(site, "p"))), 500)
        self.assertGreater(len(os.listdir(os.path.join(site, "r"))), 400)


class TestPlainStatePages(unittest.TestCase):
    """TECH-10: a state page is written with its facts, the script draws
    over them, and every page says what needs JavaScript."""

    def test_the_lists_come_from_the_build(self):
        profiles = [person(chamber="Senate", id="S1", name="Sen One", officeLabel="Senate • TX",
                           raceId=None, raceStatus=None),
                    person(id="H2", name="Rep Two", districtNum=2, officeLabel="House • TX-2"),
                    person(), person(id="FEC_A", isCandidate=True, name="Ann Able"),
                    person(id="OLD", formerMember={"left": "2026-01-01"}, name="Gone")]
        races = [race(candidateIds=["FEC_A"]), race(id="H-CA-01-2026", state="CA")]
        html = pages.render_state("TX", "example.org",
                                  {"states": {"TX": {"vacancies": [{"district": 9}]}}},
                                  profiles, races)
        senators = re.search(r'id="senators">(.*?)</section>', html, re.S).group(1)
        house = re.search(r'id="delegation">(.*?)</section>', html, re.S).group(1)
        self.assertEqual(re.findall(r'data-id="([^"]+)"', senators), ["S1"])
        # By district, a former member left out (rule 67), a vacancy said.
        self.assertEqual(re.findall(r'data-id="([^"]+)"', house), ["H2", "X000001"])
        self.assertIn("District 9: vacant", house)
        self.assertEqual(re.findall(r'<h3 class="race-title" id="race-([^"]+)">', html), ["H-TX-03-2026"])
        self.assertIn('<a href="../r/H-TX-03-2026.html">', html)
        self.assertNotIn("Loading&hellip;", html)

    def test_the_statewide_questions_are_listed_too(self):
        # Rule 95's questions, from the record data/measures.js is written
        # from, in KYC.ballot's words: a page without scripts listed the races
        # and left the ballot's questions out (integration of #120 and #121).
        src = "https://www.sos.example.gov/q"
        listed = {"has": True, "by": "Texas Secretary of State", "read": "2026-10-19",
                  "list": {"url": src, "title": "Questions"},
                  "measures": [{"designation": "Proposition 1", "title": "Water", "text": "x",
                                "source": src + "/1"},
                               {"designation": "Proposition 2", "title": None, "text": "y",
                                "source": src + "/2"},
                               {"designation": "Question 3", "title": None, "text": "z",
                                "source": src + "/3", "local": True}]}
        profiles = [person()]
        html = pages.render_state("TX", "example.org", {"states": {}}, profiles, [race()],
                                  {"TX": listed})
        section = re.search(r'id="measures">(.*?)</section>', html, re.S).group(1)
        self.assertIn("Statewide questions on the Nov 3, 2026 ballot</h2>", section)
        self.assertIn("2 statewide questions are on the Nov 3, 2026 ballot, as the Texas "
                      "Secretary of State lists them", section)
        statewide = re.search(r'data-measures="statewide">(.*?)</ol>', section, re.S).group(1)
        self.assertEqual(re.findall(r'data-measure="(\d+)" id="([^"]+)">([^(<]*) \(', statewide),
                         [("0", "measure-TX-0", "Proposition 1: Water"),
                          ("1", "measure-TX-1", "Proposition 2")])
        # The ids the full section gives each question, so a link to one
        # (the search's answers, rule 97) lands before data/measures.js.
        self.assertIn('id="measure-TX-2"', section)
        self.assertIn('data-measures="local">', section)
        self.assertIn("One more question is on every ballot, but is not one statewide decision",
                      section)
        self.assertIn("does not say what a yes or a no vote does", section)
        self.assertLess(html.index('id="races"'), html.index('id="measures"'))
        # After Election Day, in the past tense, as the dialog's words are.
        past = pages.measures_static("TX", listed, True)
        self.assertIn("that were on the Nov 3, 2026 ballot</h2>", past)
        self.assertIn("This site does not read the results of ballot questions.", past)
        # "None" rests on what the record quotes; "not found" is never "none".
        none = pages.measures_static("GU", {"has": False, "by": "Guam Election Commission",
                                            "read": "2026-10-19", "none": {"from": "ballots"},
                                            "list": {"url": src, "title": "Sample ballot"}}, False)
        self.assertIn("Territory-wide questions on the Nov 3, 2026 ballot", none)
        self.assertIn("No territory-wide question is on the Nov 3, 2026 ballot.", none)
        self.assertIn("and it prints no territory-wide question", none)
        self.assertNotIn("county", none)
        unknown = pages.measures_static("ME", {"has": None, "by": "Maine Secretary of State",
                                               "read": "2026-10-19",
                                               "office": {"url": src, "name": "Elections"}}, False)
        self.assertIn("has not found an official list of statewide questions", unknown)
        self.assertNotIn("No statewide question", unknown)
        # Nothing recorded, or no election there that day (Puerto Rico).
        self.assertEqual(pages.measures_static("TX", None, False), "")
        no_vote = {"voting": {"_dates": {"states": {"PR": {"lines": [{"k": "none"}]}}}}}
        self.assertEqual(pages.measures_static("PR", {"has": None}, False, no_vote), "")

    def test_the_built_pages_list_the_questions_the_record_holds(self):
        from kyc import ballot_measures

        cache = ballot_measures.load(ROOT)
        if not cache:
            self.skipTest("no ballot measures cache")
        record = ballot_measures.for_page(cache)
        for code in ("CA", "TX", "ME", "NH"):
            with open(os.path.join(ROOT, emit.SITE_DIR, "states", code.lower() + ".html"),
                      encoding="utf-8") as f:
                html = f.read()
            rec = record[code]
            self.assertIn('id="measures">', html, code)
            got = re.findall(r'data-measure="(\d+)"', html)
            want = [str(i) for i, _ in enumerate(rec.get("measures") or [])]
            self.assertEqual(sorted(got, key=int), want, code)
        with open(os.path.join(ROOT, emit.SITE_DIR, "states", "pr.html"), encoding="utf-8") as f:
            self.assertNotIn('id="measures"', f.read())

    def test_without_the_build_data_the_heading_still_names_the_state(self):
        html = pages.render_state("TX", "example.org")
        self.assertIn('<h1 class="state-title">Texas</h1>', html)
        self.assertIn("Loading&hellip;", html)

    def test_the_directory_of_states_lists_each_page(self):
        html = pages.render_states_index("example.org", ["TX", "AK"])
        self.assertIn('<li><a href="ak.html">Alaska</a></li>', html)
        self.assertLess(html.index("ak.html"), html.index("tx.html"))

    def test_every_generated_page_says_what_needs_javascript(self):
        for html in (pages.render_state("TX", "example.org"), pages.render_404("example.org"),
                     pages.render_court_page("ca9", "example.org")):
            self.assertIn('<noscript><p class="noscript-note" role="note">The maps, filters and '
                          "search on this site need JavaScript", html)
        ballot = pages.render_ballot_page("example.org")
        self.assertEqual(ballot.count("<noscript>"), 1)
        self.assertIn("looks your ZIP code up in your browser", ballot)

    def test_a_page_that_lists_nothing_without_a_script_says_so(self):
        # The general line promised "what this page lists in plain text"
        # over a legislature or a county page that lists nobody without it.
        for html in (pages.render_legislature_page("NE", "example.org"),
                     pages.render_counties_page("LA", "example.org")):
            note = re.search(r"<noscript>(.*?)</noscript>", html).group(1)
            self.assertIn("this page lists none of them without it", note)
            self.assertNotIn("in plain text", note)
        self.assertIn("The map of parishes", pages.render_counties_page("LA", "example.org"))
        note = re.search(r"<noscript>(.*?)</noscript>",
                         pages.render_district_page("AK", "example.org")).group(1)
        self.assertIn('<a href="../states/ak.html">Alaska&#x27;s page</a> lists its members of '
                      "Congress and its races in plain text", note)

    def test_the_hand_maintained_pages_say_it_too(self):
        for name in ("index.html", "map.html"):
            with open(os.path.join(ROOT, emit.SITE_DIR, name), encoding="utf-8") as f:
                self.assertIn('<noscript><p class="noscript-note"', f.read(), name)


if __name__ == "__main__":
    unittest.main()
