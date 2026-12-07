"""Share pages for the governors and the candidates for governor (rules 91, 96).

The governor cards open an overlay behind "#/official/gov-<ST>", which
crawlers drop. Each governor and each candidate on an election office's list
now has o/<id>.html, in the overlay's words (``shareWords`` in
kyc-governor.js), which the render suite compares for every one of them
(``testGovernorSharePages``) and asks every case of this fixture about on
both clocks; these check the pipeline's side.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kyc import emit, federal_build, governor_share, guide_photos, official_share  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
HOST = "example.org"
LIST = {"url": "https://sos.example.gov/list.pdf", "source": "the Secretary of State’s list",
        "read": "2026-10-18"}
STATUS = {"holder": "Brian Kemp", "source": "https://sos.example.gov/list.pdf", "cite": "the list",
          "why": "not-listed", "text": "Brian Kemp is not among the candidates for this office"}
SOURCES = {"nga": ["National Governors Association, current governors",
                   "https://www.nga.org/governors/", "2026-11-02"]}


def payload(people=None, up=True, governor=None):
    gov = governor or {"id": "gov-GA", "name": "Brian Kemp", "party": "Republican", "partyKey": "R",
                       "since": "January 14, 2019", "profile": "https://www.nga.org/governors/georgia/",
                       "headshot": "https://www.nga.org/wp-content/uploads/kemp.jpg",
                       "headshotBy": "National Governors Association"}
    item = {"selection": "elected", "up": up, "note": "4-year term; term begins 01/2027",
            "source": "https://sos.example.gov/offices", "holderStatus": STATUS}
    if up:
        item["candidates"] = dict(LIST, candidates=people if people is not None else [
            {"id": "gov-GA-keisha-lance-bottoms", "name": "Keisha Lance Bottoms", "party": "Democratic",
             "photo": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/61/K.jpg/250px-K.jpg",
             "photoCredit": {"by": "Executive Office of the President", "licence": "Public domain",
                             "page": "https://commons.wikimedia.org/wiki/File:K.jpg",
                             "via": "Wikimedia Commons", "year": 2022}},
            {"id": "gov-GA-david-c-byrne", "name": "David C. Byrne", "writeIn": True,
             "photo": "https://example.org/nope.jpg", "photoCredit": {"by": "Nobody"}},
        ])
    else:
        item.pop("holderStatus")
        item["next"] = {"year": 2029, "source": "https://law.example.gov/"}
    return {"states": {"GA": {"governor": gov, "ballot2026": {"offices": {"governor": item}}}},
            "sources": SOURCES}


def found(oid, data=None):
    return governor_share.governors(data or payload())[oid]


class TestWordsTable(unittest.TestCase):
    """Every case is in tests/fixtures/governor_share_words.json, which the
    render suite asks ``KYC.governor.shareWords`` about on both clocks."""

    def test_the_fixture_is_this_codes(self):
        with open(governor_share.WORDS_TABLE, encoding="utf-8", newline="") as handle:
            on_disk = handle.read()
        self.assertEqual(on_disk, governor_share.words_table_text(),
                         'regenerate: python -c "from kyc import governor_share; '
                         'governor_share.write_words_table()" after making the same change in '
                         "assets/kyc-governor.js")

    def test_it_holds_both_kinds_both_clocks_and_every_mark(self):
        rows = governor_share.words_table()["cases"]
        # Three clocks: the campaign's, after Election Day, and a January day
        # after the terms the 2026 election chose have begun (kyc/terms_begin.py).
        self.assertEqual({(row[0], row[2]) for row in rows},
                         {(False, "governor"), (True, "governor"), (False, "candidate"), (True, "candidate"),
                          ("2027-01-10", "governor"), ("2027-01-10", "candidate")})
        marks = {row[7]["mark"] for row in rows}
        for words in ("This office is on the Nov 3, 2026 ballot", "This office was on the Nov 3, 2026 ballot",
                      "Not elected in 2026 Next elected: November 2029",
                      "Not elected in 2026 Next election: October 2027", "Not elected in 2026"):
            self.assertIn(words, marks)
        statuses = {row[7]["status"] for row in rows}
        # The race's result as this site has checked it names a candidate in
        # the status table's own card words (KYC.raceStatus, rule 107), after
        # the election alone.
        results = {"Elected", "Re-elected", "Lost in November", "Lost re-election",
                   "Won Dec 1 runoff", "Lost Dec 1 runoff", "In the runoff",
                   "Awaiting the Dec 1 runoff result"}
        self.assertEqual(statuses - {""}, {"On the Nov 3, 2026 ballot", "Was on the Nov 3, 2026 ballot",
                                           "Write-in candidate", "Was a write-in candidate"} | results)
        self.assertFalse({row[7]["status"] for row in rows if not row[0]} & results)
        self.assertFalse([row for row in rows if not row[0] and row[7]["statusTitle"]])
        # A runoff is "In the runoff" until its day, then awaiting its result.
        self.assertIn("In the runoff", {row[7]["status"] for row in rows if row[0] is True})
        self.assertIn("Awaiting the Dec 1 runoff result",
                      {row[7]["status"] for row in rows if row[0] == "2027-01-10"})

    def test_it_holds_a_term_with_its_provision_and_without_on_every_clock(self):
        # The render suite asks the page code every row, so the overlay's
        # "Term" names the provision exactly as the share page does (rule 79),
        # on each of the table's three clocks: the cited rows were on the
        # first two alone (the review of the term's provision).
        rows = governor_share.words_table()["cases"]
        terms = {}
        for post, _code, kind, _person, state, _src, _results, words in rows:
            item = state.get("ballot2026", {}).get("offices", {}).get("governor") or {}
            if kind == "candidate":
                terms.setdefault((post, bool(item.get("termSource"))), set()).add(words["term"])
            if kind == "governor":
                self.assertEqual(words["term"], "", "a governor's own words carry no term")
        self.assertIn("Term 4 years (if elected; Const. art. IV, s. 2)", terms[(False, True)])
        self.assertIn("Term 2 years (Const. ch. II, s. 49)", terms[(True, True)])
        self.assertIn("Term 4 years (Const. art. IV, s. 2)", terms[("2027-01-10", True)])
        self.assertIn("Term 2 years (Const. ch. II, s. 49)", terms[("2027-01-10", True)])
        self.assertIn("", terms[(False, True)], "a note with no length cites nothing")
        self.assertIn("", terms[("2027-01-10", True)], "a note with no length cites nothing")
        self.assertIn("Term 4 years (if elected)", terms[(False, False)])
        self.assertIn("Term 4 years", terms[(True, False)])
        self.assertIn("Term 4 years", terms[("2027-01-10", False)])
        for (post, cited), said in terms.items():
            for words in said - {""}:
                self.assertEqual("Const." in words, cited, words)
                self.assertEqual("if elected" in words, not post, words)


class TestWords(unittest.TestCase):

    def test_a_governor_in_the_overlays_words(self):
        words = governor_share.share_words(found("gov-GA"), False, SOURCES)
        self.assertEqual(words["kind"], "Governor")
        self.assertEqual(words["office"], "Governor of Georgia")
        self.assertEqual(words["since"], "In office since January 14, 2019")
        self.assertEqual(words["mark"], "This office is on the Nov 3, 2026 ballot")
        self.assertEqual(words["holder"], "Open seat: Brian Kemp is not among the candidates for this "
                                          "office (the list).")
        self.assertEqual(words["source"],
                         "Governor: National Governors Association, current governors, read Nov. 2, 2026.")
        self.assertEqual(words["past"], "")

    def test_a_candidate_in_the_lists_words_alone(self):
        words = governor_share.share_words(found("gov-GA-keisha-lance-bottoms"), False, SOURCES)
        self.assertEqual((words["kind"], words["seeking"], words["office"]),
                         ("Governor (Candidate)", "Running for", "Governor • GA"))
        self.assertEqual(words["status"], "On the Nov 3, 2026 ballot")
        self.assertEqual(words["term"], "Term 4 years (if elected)")
        self.assertEqual(words["source"], "Source: the Secretary of State’s list (read Oct. 18, 2026).")
        # Never a party's money, a platform or a profile (rules 25, 27).
        self.assertEqual(words["record"], "")

    def test_a_term_its_entrys_source_does_not_state_names_the_provision_that_does(self):
        # South Dakota's and Vermont's governors cite a candidate list that
        # names no term (ballot2026.TERMS): the ballot mark named the
        # constitution while the overlay and this page said "Term 4 years"
        # with none (rule 79).
        data = payload()
        item = data["states"]["GA"]["ballot2026"]["offices"]["governor"]
        item["note"] = "4-year term"
        item["termSource"] = {"url": "https://sdlegislature.gov/api/Statutes/0N-4-2.html",
                              "cite": "S.D. Const. art. IV, s. 2"}
        who = found("gov-GA-keisha-lance-bottoms", data)
        self.assertEqual(governor_share.share_words(who, False, SOURCES)["term"],
                         "Term 4 years (if elected; S.D. Const. art. IV, s. 2)")
        self.assertEqual(governor_share.share_words(who, True, SOURCES)["term"],
                         "Term 4 years (S.D. Const. art. IV, s. 2)")
        # The share page links it, as the overlay does.
        for post in (False, True):
            page = governor_share.render_governor("gov-GA-keisha-lance-bottoms", who, HOST, post, SOURCES)
            self.assertIn('<a href="https://sdlegislature.gov/api/Statutes/0N-4-2.html" target="_blank" '
                          'rel="noopener noreferrer">S.D. Const. art. IV, s. 2</a>)</p>', page)
        # The governor's own words carry no term, cited or not.
        self.assertEqual(governor_share.share_words(found("gov-GA", data), False, SOURCES)["term"], "")
        # A provision whose address is not https is named, never linked.
        item["termSource"] = {"url": "http://law.example.gov/", "cite": "Const. art. IV, s. 2"}
        page = governor_share.render_governor("gov-GA-keisha-lance-bottoms", who, HOST, False, SOURCES)
        self.assertIn('<p class="share-term">Term 4 years (if elected; Const. art. IV, s. 2)</p>', page)
        # Without one the words and the page are as they were.
        del item["termSource"]
        self.assertEqual(governor_share.share_words(who, False, SOURCES)["term"], "Term 4 years (if elected)")
        page = governor_share.render_governor("gov-GA-keisha-lance-bottoms", who, HOST, False, SOURCES)
        self.assertIn('<p class="share-term">Term 4 years (if elected)</p>', page)

    def test_one_form_for_a_terms_provision(self):
        # ballot2026.with_term_cite, KYC.stategov.withTermCite word for word:
        # the cite joins the parenthesis the words close with, else one of
        # its own, and nothing is added where the entry cites none.
        from kyc.ballot2026 import with_term_cite

        item = {"termSource": {"url": "https://law.example.gov/", "cite": "S.D. Const. art. IV, s. 2"}}
        self.assertEqual(with_term_cite("4 years (if elected)", item),
                         "4 years (if elected; S.D. Const. art. IV, s. 2)")
        self.assertEqual(with_term_cite("4-year term", item), "4-year term (S.D. Const. art. IV, s. 2)")
        self.assertEqual(with_term_cite("all (2-year terms)", item),
                         "all (2-year terms; S.D. Const. art. IV, s. 2)")
        for bare in ({}, None, {"termSource": {"url": "https://law.example.gov/"}}):
            self.assertEqual(with_term_cite("4 years (if elected)", bare), "4 years (if elected)")

    def test_after_election_day_the_past_tense_the_results_and_no_winner_unread(self):
        # A race whose result this site holds no record of (rule 107):
        # "not read", a claim about this site (rule 19), never a winner.
        words = governor_share.share_words(found("gov-GA-keisha-lance-bottoms"), True, SOURCES,
                                           "https://results.example.gov/")
        self.assertEqual(words["seeking"], "Ran for")
        self.assertEqual(words["status"], "Was on the Nov 3, 2026 ballot")
        self.assertEqual(words["statusTitle"], "")
        self.assertEqual(words["term"], "Term 4 years")
        self.assertEqual(words["past"], "This site has not read this race’s result")
        self.assertEqual(words["results"], "https://results.example.gov/")
        gov = governor_share.share_words(found("gov-GA"), True, SOURCES, "https://results.example.gov/")
        self.assertEqual(gov["mark"], "This office was on the Nov 3, 2026 ballot")
        self.assertEqual(gov["holder"], "", "after the election the holder line is not said")
        page = governor_share.render_governor("gov-GA-keisha-lance-bottoms",
                                              found("gov-GA-keisha-lance-bottoms"), HOST, True, SOURCES,
                                              "https://results.example.gov/")
        self.assertIn('This site has not read this race’s result. <a href="https://results.example.gov/"', page)
        self.assertIn(">See the official results</a>.", page)
        self.assertIn("ran for governor of Georgia", page)
        self.assertNotRegex(page, r"(?i)\b(won|winner|elected)\b")

    def test_after_election_day_a_governors_description_says_no_winner_is_named(self):
        # The integration of PR #180 on results-day data: the governor's
        # unfurl read "This office was on the Nov 3, 2026 ballot." and
        # stopped, while the candidates' said this site names no winner.
        unread = "This site has not read this race’s result"
        f = found("gov-GA")
        words = governor_share.share_words(f, True, SOURCES, "https://results.example.gov/")
        _, description = governor_share.describe(f, words)
        self.assertIn("This office was on the Nov 3, 2026 ballot. " + unread, description)
        _, before = governor_share.describe(f, governor_share.share_words(f, False, SOURCES))
        self.assertNotIn(unread, before)
        data = payload(up=False)
        f = found("gov-GA", data)
        _, off = governor_share.describe(f, governor_share.share_words(f, True, SOURCES, "https://r.example.gov/"))
        self.assertNotIn(unread, off, "an office not on the ballot has no result to point to")

    def test_a_governor_not_on_this_ballot_says_when_next(self):
        data = payload(up=False)
        words = governor_share.share_words(found("gov-GA", data), True, SOURCES, "https://r.example.gov/")
        self.assertEqual(words["mark"], "Not elected in 2026 Next elected: November 2029")
        self.assertEqual((words["past"], words["results"]), ("", ""))
        self.assertEqual(list(governor_share.governors(data)), ["gov-GA"])

    def test_the_description_writes_the_marks_two_parts_as_two_sentences(self):
        # PR #180 review: "Not elected in 2026 Next elected: November 2029."
        # ran the mark's two parts together in the unfurl. The overlay's
        # words (the mark) stay as they are; the description punctuates them.
        data = payload(up=False)
        f = found("gov-GA", data)
        words = governor_share.share_words(f, False, SOURCES)
        _, description = governor_share.describe(f, words)
        self.assertIn("Not elected in 2026. Next elected: November 2029.", description)
        self.assertNotIn("2026 Next", description)
        data["states"]["GA"]["ballot2026"]["offices"]["governor"]["next"] = {
            "year": 2027, "month": "October", "source": "https://law.example.gov/"}
        f = found("gov-GA", data)
        _, description = governor_share.describe(f, governor_share.share_words(f, False, SOURCES))
        self.assertIn("Not elected in 2026. Next election: October 2027.", description)
        page = governor_share.render_governor("gov-GA", f, HOST, False, SOURCES)
        self.assertIn("Not elected in 2026. Next election: October 2027.", page)

    def test_a_write_in_cites_the_list_of_write_ins_that_names_them(self):
        # PR #180 review: Georgia's, Maine's, Texas's and Wisconsin's
        # write-ins were cited to the printed list, which does not hold
        # their names; the office keeps their own list apart (rules 19, 91).
        data = payload()
        data["states"]["GA"]["ballot2026"]["offices"]["governor"]["candidates"]["writeIns"] = {
            "url": "https://sos.example.gov/writeins.pdf", "by": "the Secretary of State",
            "read": "2026-10-28", "source": "the Secretary of State’s list of certified write-in candidates"}
        byrne = found("gov-GA-david-c-byrne", data)
        words = governor_share.share_words(byrne, False, SOURCES)
        self.assertEqual(words["source"], "Source: the Secretary of State’s list of certified write-in "
                                          "candidates (read Oct. 28, 2026).")
        page = governor_share.render_governor("gov-GA-david-c-byrne", byrne, HOST, False, SOURCES)
        self.assertIn('<a href="https://sos.example.gov/writeins.pdf"', page)
        self.assertNotIn("https://sos.example.gov/list.pdf", page.split('class="share-source')[1])
        # A printed candidate keeps the printed list; with no list of
        # write-ins apart, a write-in keeps it too.
        printed = governor_share.share_words(found("gov-GA-keisha-lance-bottoms", data), False, SOURCES)
        self.assertEqual(printed["source"], "Source: the Secretary of State’s list (read Oct. 18, 2026).")
        alone = governor_share.share_words(found("gov-GA-david-c-byrne"), False, SOURCES)
        self.assertEqual(alone["source"], "Source: the Secretary of State’s list (read Oct. 18, 2026).")
        # The fixture the render suite asks the page code about holds such a case.
        self.assertTrue(any(row[3].get("writeIn") and "write-in candidates" in row[7]["source"]
                            for row in governor_share.words_table()["cases"]))


class TestPicture(unittest.TestCase):

    def test_the_ngas_headshot_with_its_credit(self):
        image, credit = governor_share.picture(found("gov-GA"), HOST)
        self.assertEqual(image, "https://www.nga.org/wp-content/uploads/kemp.jpg")
        self.assertEqual(credit["by"], "National Governors Association")
        no_credit = payload(governor={"id": "gov-GA", "name": "X", "headshot": "https://e.org/x.jpg"})
        self.assertEqual(governor_share.picture(found("gov-GA", no_credit), HOST), (None, None))

    def test_a_copy_and_a_hosted_file_on_the_sites_host(self):
        heavy = dict(found("gov-GA")["person"], photoCopy={
            "src": "photos/0123456789abcdef0123.jpg", "of": "https://www.nga.org/wp-content/uploads/kemp.jpg",
            "ofBytes": 2_250_000})
        image, credit = governor_share.picture({"kind": "governor", "code": "GA", "person": heavy}, HOST)
        self.assertEqual(image, "https://example.org/photos/0123456789abcdef0123.jpg")
        self.assertIn("2.3 MB", official_share.credit_html(credit, HOST))
        hosted = {"kind": "candidate", "code": "GA", "person": {
            "name": "X", "photo": "photos/abcdefabcdefabcdefab.png",
            "photoCredit": {"by": "Washington Secretary of State", "page": "https://voter.example.gov/x"}}}
        self.assertEqual(governor_share.picture(hosted, HOST)[0],
                         "https://example.org/photos/abcdefabcdefabcdefab.png")
        self.assertEqual(governor_share.picture(hosted, None), (None, None))

    def test_a_write_in_shows_none(self):
        self.assertEqual(governor_share.picture(found("gov-GA-david-c-byrne"), HOST), (None, None))
        page = governor_share.render_governor("gov-GA-david-c-byrne", found("gov-GA-david-c-byrne"), HOST)
        self.assertIn("assets/social-card.png", page)
        self.assertNotIn("share-photo-credit", page)


class TestPages(unittest.TestCase):

    def test_its_own_address_and_the_overlay_it_opens(self):
        page = governor_share.render_governor("gov-GA", found("gov-GA"), HOST, False, SOURCES)
        self.assertIn('<link rel="canonical" href="https://example.org/o/gov-GA.html">', page)
        self.assertIn('href="../states/ga.html#/official/gov-GA"', page)
        self.assertIn('<a href="../states/ga.html#governor">Georgia’s page</a> names the governor', page)
        self.assertIn('data-share="governor"', page)
        cand = governor_share.render_governor("gov-GA-keisha-lance-bottoms",
                                              found("gov-GA-keisha-lance-bottoms"), HOST, False, SOURCES)
        self.assertIn('href="../states/ga.html#/official/gov-GA-keisha-lance-bottoms"', cand)
        self.assertIn('<a href="https://sos.example.gov/list.pdf"', cand)
        self.assertIn("Keisha Lance Bottoms (Democratic): running for governor of Georgia.", cand)
        self.assertNotIn(" • GA.", cand.split("<body")[0], "no card's bullet in the description")

    def test_everyone_the_overlay_answers_to_and_no_profile(self):
        data = guide_photos.read_stategov(ROOT)
        everyone = governor_share.governors(data)
        self.assertTrue(all(governor_share.is_governor_id(gid) for gid in everyone))
        for code, state in data["states"].items():
            self.assertIn(f"gov-{code}", everyone)
            item = governor_share.office_item(state) or {}
            for person in ((item.get("candidates") or {}).get("candidates") or []) if item.get("up") else []:
                self.assertEqual(everyone[person["id"]]["kind"], "candidate")


class TestBuiltAndVerified(unittest.TestCase):
    """Written beside the officials' pages, checked by verify, cleaned up
    when a candidate is no longer listed, never rewritten unchanged, and
    left alone - with the officials' - when data/stategov.js is missing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        os.makedirs(os.path.join(root, emit.SITE_DIR))
        with open(os.path.join(root, emit.CNAME_FILE), "w", encoding="utf-8") as f:
            f.write("example.org\n")
        self.root = root
        self.site = os.path.join(root, emit.SITE_DIR)
        self.folder = os.path.join(self.site, official_share.OFFICIAL_DIR)

    def tearDown(self):
        self.tmp.cleanup()

    def patched(self, data):
        broken = mock.patch.object(federal_build, "build",
                                   side_effect=federal_build.FederalBuildError("no caches"))
        return broken, mock.patch.object(guide_photos, "read_stategov", lambda root: data)

    def write(self, data):
        a, b = self.patched(data)
        with a, b:
            return emit.write_state_pages([], self.root, summary={"states": {}}, stamp_from=ROOT, races=[])

    def check(self, data):
        a, b = self.patched(data)
        with a, b:
            return emit.check_state_pages([], self.root, {"states": {}}, ROOT, [])

    def test_written_checked_cleaned_up_and_kept(self):
        data = payload()
        self.write(data)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["gov-GA-david-c-byrne.html", "gov-GA-keisha-lance-bottoms.html", "gov-GA.html"])
        with open(os.path.join(self.site, "sitemap.xml"), encoding="utf-8") as f:
            self.assertIn("<loc>https://example.org/o/gov-GA.html</loc>", f.read())
        self.assertEqual([p for p in self.check(data) if "gov-" in p[0]], [])
        page = os.path.join(self.folder, "gov-GA.html")
        os.utime(page, (1_000_000_000, 1_000_000_000))
        self.assertNotIn(page, self.write(data))
        # An official's page stays while the federal build cannot run.
        with open(os.path.join(self.folder, "x-someone.html"), "w", encoding="utf-8") as f:
            f.write("<!DOCTYPE html>")
        # A candidate no longer on the list is an orphan, and removed.
        smaller = payload(people=[])
        stale = {os.path.basename(rel): why for rel, why in self.check(smaller)
                 if os.path.dirname(rel).endswith(os.sep + "o")}
        self.assertEqual(stale, {"gov-GA-david-c-byrne.html": "orphaned",
                                 "gov-GA-keisha-lance-bottoms.html": "orphaned"})
        self.write(smaller)
        self.assertEqual(sorted(os.listdir(self.folder)), ["gov-GA.html", "x-someone.html"])
        # Without data/stategov.js none is written and none removed.
        self.write({})
        self.assertEqual(sorted(os.listdir(self.folder)), ["gov-GA.html", "x-someone.html"])
        self.assertEqual([p for p in self.check({}) if "o" + os.sep in p[0]], [])


WIKI = "https://en.wikipedia.org/wiki/2026_Georgia_gubernatorial_election"
CHECK = [{"office": "Georgia Secretary of State", "url": "https://results.example.gov/ga"}]


def with_result(result, statuses):
    """The payload with the race's result as stategov.governor_result
    writes it: the race's record and each named row's status."""
    data = payload()
    item = data["states"]["GA"]["ballot2026"]["offices"]["governor"]
    item["result"] = result
    for row in item["candidates"]["candidates"]:
        if row["id"] in statuses:
            row["result"] = statuses[row["id"]]
    return data


class TestTheCheckedResult(unittest.TestCase):
    """Rule 107, phase 1b: a race's result is said only as far as this site
    has checked it - a call checked against the election office's own
    results, credited to the page it was read on and the day, and to that
    office - and only from the day after the election."""

    CALLED = {"kind": "called", "winner": "gov-GA-keisha-lance-bottoms", "round": "general",
              "source": "wikipedia", "url": WIKI, "read": "2026-12-07", "checked": CHECK}

    def test_a_call_names_the_winner_with_what_was_checked(self):
        data = with_result(self.CALLED, {"gov-GA-keisha-lance-bottoms": "elected"})
        f = found("gov-GA-keisha-lance-bottoms", data)
        words = governor_share.share_words(f, "2026-12-08", SOURCES, "https://results.example.gov/")
        self.assertEqual(words["status"], "Elected")
        self.assertEqual(words["past"], "Elected: Keisha Lance Bottoms (Democratic), as called on "
                         "Wikipedia’s page for the race (read Dec. 7, 2026) and checked against the "
                         "results published by the Georgia Secretary of State")
        self.assertEqual(words["statusTitle"], "Elected Governor of Georgia on Nov 3, 2026, as called "
                         "on Wikipedia’s page for the race (read Dec. 7, 2026) and checked against the "
                         "results published by the Georgia Secretary of State.")
        page = governor_share.render_governor("gov-GA-keisha-lance-bottoms", f, HOST, "2026-12-08",
                                              SOURCES, "https://results.example.gov/")
        self.assertIn(f'<a href="{WIKI}"', page)
        self.assertIn('<a href="https://results.example.gov/ga"', page)
        # The write-in has no status of their own: rule 77.
        writein = governor_share.share_words(found("gov-GA-david-c-byrne", data), "2026-12-08", SOURCES)
        self.assertEqual(writein["status"], "Was a write-in candidate")
        self.assertEqual(writein["statusTitle"], "")
        # Never before the election, whatever the data holds.
        early = governor_share.share_words(f, False, SOURCES)
        self.assertEqual((early["status"], early["statusTitle"], early["past"]),
                         ("On the Nov 3, 2026 ballot", "", ""))

    def test_the_sitting_governor_who_won_is_re_elected_and_one_who_lost_lost_re_election(self):
        for status, label in (("elected", "Re-elected"), ("defeated", "Lost re-election")):
            person = {"id": "gov-GA-brian-kemp", "name": "Brian Kemp", "party": "Republican",
                      "holder": True, "result": status}
            item = {"up": True, "result": dict(self.CALLED, winner=(
                "gov-GA-brian-kemp" if status == "elected" else "gov-GA-keisha-lance-bottoms"))}
            self.assertEqual(governor_share.badge_words(person, "2026-12-08", item), label)

    def test_a_result_this_site_has_not_confirmed_names_nobody(self):
        data = with_result({"kind": "none", "read": "2026-12-07"}, {})
        f = found("gov-GA-keisha-lance-bottoms", data)
        words = governor_share.share_words(f, "2026-12-08", SOURCES, "https://results.example.gov/")
        self.assertEqual(words["status"], "Was on the Nov 3, 2026 ballot")
        self.assertEqual(words["past"], "This site has not confirmed a result for this race (it last "
                         "read the results on Dec. 7, 2026): it names a winner only once a call is "
                         "checked against the election office’s own count")
        # A row that somehow carries a status beside a race that shows none
        # is never badged: the race's record decides (rule 107).
        data = with_result({"kind": "none", "read": "2026-12-07"},
                           {"gov-GA-keisha-lance-bottoms": "elected"})
        words = governor_share.share_words(found("gov-GA-keisha-lance-bottoms", data), "2026-12-08",
                                           SOURCES)
        self.assertEqual(words["status"], "Was on the Nov 3, 2026 ballot")

    def test_a_runoff_and_its_december_round(self):
        runoff = {"kind": "runoff", "pair": ["gov-GA-keisha-lance-bottoms", "gov-GA-burt-jones"],
                  "day": "2026-12-01", "source": "wikipedia", "url": WIKI, "read": "2026-11-20",
                  "checked": CHECK}
        person = {"id": "gov-GA-burt-jones", "name": "Burt Jones", "party": "Republican",
                  "result": "runoff"}
        item = {"up": True, "result": runoff, "candidates": {"candidates": [person]}}
        self.assertEqual(governor_share.badge_words(person, "2026-11-20", item), "In the runoff")
        self.assertEqual(governor_share.badge_words(person, "2026-12-02", item),
                         "Awaiting the Dec 1 runoff result")
        decided = dict(self.CALLED, winner="gov-GA-burt-jones", round="runoff", day="2026-12-01",
                       pair=["gov-GA-keisha-lance-bottoms", "gov-GA-burt-jones"])
        item = {"up": True, "result": decided}
        self.assertEqual(governor_share.badge_words(dict(person, result="elected"), "2026-12-08", item),
                         "Won Dec 1 runoff")
        lost = {"id": "gov-GA-keisha-lance-bottoms", "result": "defeated"}
        self.assertEqual(governor_share.badge_words(lost, "2026-12-08", item), "Lost Dec 1 runoff")
        other = {"id": "gov-GA-someone-else", "result": "defeated"}
        self.assertEqual(governor_share.badge_words(other, "2026-12-08", item), "Lost in November")

    def test_a_members_note_says_the_result(self):
        data = with_result(self.CALLED, {"gov-GA-keisha-lance-bottoms": "elected"})
        item = data["states"]["GA"]["ballot2026"]["offices"]["governor"]
        row = item["candidates"]["candidates"][0]
        said = governor_share.other_office_result(row, item, "GA")
        self.assertEqual(said["text"], "Elected Governor of Georgia")
        self.assertTrue(said["title"].startswith("Elected Governor of Georgia on Nov 3, 2026, as called "
                                                 "on Wikipedia’s page for the race"))
        self.assertIsNone(governor_share.other_office_result(
            row, dict(item, result={"kind": "none", "read": "2026-12-07"}), "GA"))


if __name__ == "__main__":
    unittest.main()
