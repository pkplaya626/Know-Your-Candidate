"""Headline figures for the page chrome, derived once at build time.

Both pages used to print ``53 R | 47 D/I``, ``35`` Senate seats up and ``435``
House seats as literal text in their sidebars, and recomputed the House split
in a copy-pasted ``updateElectionWatchBadge`` function. Four numbers about real
people, hand-typed into two templates, with nothing tying them to the rosters
they claim to describe.

They are counted here instead, from the same profiles the grid renders, and
shipped in the build metadata. If the roster changes, the sidebar changes.
"""

from .normalize import TERRITORIES
from .photos import HOST_CREDITS

ELECTION_YEAR = 2026

# Every House seat is a two-year term, so the whole chamber is on every
# ballot. This is the size of the chamber, not a count of our rows: a
# mid-term vacancy does not take the seat off the ballot.
HOUSE_SEATS = 435


def _party_bucket(profile):
    """Reduce a party label to the four buckets the site displays.

    Kept in one place because "Democrat", "Democratic" and
    "Democratic-Farmer Labor" all appear in the rosters, and every page that
    counted them re-derived the test slightly differently.
    """
    party = str(profile.get("party") or "")
    if party == "Vacant" or profile.get("status") == "Vacant":
        return "vacant"
    if "Democrat" in party:
        return "D"
    if party == "Republican":
        return "R"
    return "I"


def _split(profiles):
    counts = {"D": 0, "R": 0, "I": 0, "vacant": 0}
    for profile in profiles:
        counts[_party_bucket(profile)] += 1
    counts["total"] = len(profiles)
    return counts


def committee_table(committees, profiles):
    """``{code: {name, url, parent | chamber}}`` for every committee a profile
    sits on. A full committee carries its chamber ("house", "senate",
    "joint"); a subcommittee, its parent's code."""
    names = (committees or {}).get("committees") or {}
    used = {seat["code"] for p in profiles for seat in p.get("committeeList") or []}
    table = {}
    for code in sorted(used):
        info = names.get(code) or {}
        parent = names.get(info.get("parent") or "") or {}
        entry = {"name": info.get("name") or code}
        if info.get("url") or parent.get("url"):
            entry["url"] = info.get("url") or parent.get("url")
        if info.get("parent"):
            entry["parent"] = info["parent"]
        elif info.get("chamber"):
            entry["chamber"] = info["chamber"]
        table[code] = entry
    return table


def district_maps():
    """``{code: {page, name, redrawn}}``: every state's district map page, so
    a state page and a profile can link to it."""
    from . import districts

    return districts.index()


def seated_up(senators, races):
    """Who sits in the Senate seats on the 2026 ballot, by party: the
    balance bar hatches them (VISUALS-21). A seat is matched by its state
    and class, never by who held it when the record was frozen, so an
    appointee or a special election's winner seated since is counted in
    the seat they sit in (rule 65)."""
    seats = {(r["state"], r.get("senateClass")) for r in races or ()
             if r.get("chamber") == "Senate" and r.get("senateClass")}
    return _split([p for p in senators if (p.get("state"), p.get("senateClass")) in seats])


# The posts each Congress fills whose holders the search names first, as
# legislators.held_posts titles them: the presiding officers and the floor
# leaders. "Leaders in Congress" says which of them the record does not hold
# yet for the sitting Congress.
PRINCIPAL_POSTS = ("Speaker of the House", "House Majority Leader", "House Minority Leader",
                   "President Pro Tempore of the Senate", "Senate Majority Leader",
                   "Senate Minority Leader")


def _either(titles):
    """``["A"]`` -> "A"; ``["A", "B"]`` -> "A or B"; three or more -> "A, B, or C"."""
    if len(titles) < 3:
        return " or ".join(titles)
    return ", ".join(titles[:-1]) + ", or " + titles[-1]


def build(profiles, races=None, committees=None, results=None, snapshot=None, root=None,
          incoming=False):
    """Chamber balance and 2026 election headline figures. *results*, the
    results cache, dates what the page says about who won. Given *root*,
    the House tile layout is laid out from the district maps under it
    (``kyc/tiles.py``). With *incoming*, the build's whole race set, the
    seats elected so far to the Congress the cycle elects (kyc/incoming.py,
    rule 104), until it sits.

    The balance counts who sits now (``record.seated``); the seats up and
    who defends them count the record's incumbents, a former member among
    them, so a seat whose holder has left is still one of the 35."""
    from .record import seated, seated_since_election

    members = [p for p in profiles if seated(p)]

    senate = [p for p in members if "Senate" in p["chamber"]]
    # Delegates from the territories sit in the House but cannot vote on
    # legislation, so they are excluded from the partisan balance.
    house_voting = [
        p for p in members
        if "House" in p["chamber"] and p["state"] not in TERRITORIES
    ]
    delegates = [
        p for p in members
        if "House" in p["chamber"] and p["state"] in TERRITORIES
    ]

    holders = [p for p in profiles if not p.get("isCandidate") and p.get("seatUp2026")]

    def held(p, kind):
        # The seat they held on the ballot (``heldRaceId``, from the record),
        # not the one they sit in: Andy Barr, KY-6, seated a senator.
        if p.get("heldRaceId"):
            return p["heldRaceId"].startswith(kind[0])
        return kind in p["chamber"]

    senate_up = [p for p in holders if held(p, "Senate")]
    house_up = [p for p in holders if held(p, "House") and p["state"] not in TERRITORIES]

    summary = {
        # Which Congress the membership is of, from the snapshot's own term
        # dates (cycle.snapshot_congress): the pages print it, never a
        # typed "119th" that January 3 would make false.
        "congress": _congress(snapshot),
        # Whose photograph a government portrait is, by its host: the page
        # credits a fallback photograph by this when the first fails to load.
        "photoCredits": dict(sorted(HOST_CREDITS.items())),
        "senate": _split(senate),
        "house": dict(_split(house_voting), seats=HOUSE_SEATS),
        "delegates": len(delegates),
        "election": {
            "year": ELECTION_YEAR,
            # "campaign" until the Congress this cycle elects is sitting, then
            # "record": the cycle's races are a record, no longer the next
            # election for any seat (kyc/cycle.phase).
            "phase": _phase(snapshot),
            "senateSeatsUp": len(senate_up),
            "senateDefending": _split(senate_up),
            "houseSeatsUp": HOUSE_SEATS,
            # The grid's "Not seeking re-election" filter, counted alike: a
            # member running again under a new district number is seeking it,
            # and one seated since Election Day in the seat of a race they ran
            # in is not leaving it (Kevin Hern, sworn in on 2026-11-30).
            "notSeeking": sum(
                1 for p in holders
                if not p.get("seekingReelection2026") and not p.get("renumbered")
                and not seated_since_election(p)
            ),
            "challengers": sum(1 for p in profiles if p.get("isCandidate")),
            "filedCandidates": sum(
                1 for p in profiles if p.get("source") == "fec-field"
            ),
            # The day the results pages were last read: after Election Day a
            # race with no winner yet says "not marked as of" this, which is
            # a claim about us, not about the count (rule 19).
            "resultsAsOf": (results or {}).get("asOf"),
        },
    }

    # Who leads each chamber, where no sitting member holds a principal
    # post recorded in the sitting Congress (legislators.held_posts, rule
    # 68): on the January rehearsal "Speaker" answered with former state
    # speakers' careers and no word that the new Congress's leaders were not
    # recorded yet, which the federal page says of its Speaker. Asked post
    # by post, as the federal page asks, since the file may record one
    # chamber's leaders before the other's (the review of PR #229). The
    # search's answer reads these words (kyc-search.js leaders).
    held = {title for p in members for title in (p.get("leadership") or [])}
    missing = [title for title in PRINCIPAL_POSTS if title not in held]
    if summary["congress"] and members and missing:
        from .federal_build import not_yet_recorded
        what = "leaders" if len(missing) == len(PRINCIPAL_POSTS) else _either(missing)
        summary["leadersUnrecorded"] = (not_yet_recorded(summary["congress"], what) +
                                        "; this site names them once it does.")

    # What the job pays: the year and sources of each profile's figure
    # (kyc/pay.py), where the membership is of the Congress they are for.
    from . import pay as pay_mod
    pay = pay_mod.for_page(summary["congress"])
    if pay:
        summary["pay"] = pay

    if races is not None:
        summary["races"] = {
            "total": len(races),
            "contested": sum(1 for r in races if r.get("contested")),
            "open": sum(1 for r in races if r.get("openSeat")),
        }
    summary["states"] = by_state(profiles, races)
    # On the ballot, as every race header counts it: the sidebar read 587
    # while the race headers summed to 840, the difference the nominees the
    # results name with no profile here (rule 22).
    summary["election"]["challengersOnBallot"] = sum(
        s["challengersOnBallot"] for s in summary["states"].values())
    # Of them, the people running for open seats, whom nobody is challenging:
    # the sidebar shows the two apart, as the state strips do (RACES-14).
    summary["election"]["openCandidates"] = sum(
        s["openCandidates"] for s in summary["states"].values())
    if races is not None and any("candidateCount" in r for r in races):
        # Its two parts, each counted from the races, so the sidebar's
        # breakdown needs no subtraction: profiles still on the ballot
        # (members running under a new district number among them, and a
        # page name that may be a profile's), and the names with no profile.
        maybe = sum(len((r.get("results") or {}).get("maybeProfiled") or {}) for r in races)
        summary["election"]["challengersWithProfile"] = sum(
            r.get("candidateCount", 0) for r in races if ballot_known(r)) + maybe
        summary["election"]["challengersUnprofiled"] = sum(
            len((r.get("results") or {}).get("otherNominees") or []) for r in races) - maybe
        summary["election"]["challengersUnprofiledBySource"] = unprofiled_by_source(races)
        summary["election"]["renumbered"] = sum(1 for r in races if r.get("holderMoved"))
        # Of the profiles that figure counts, those now seated in Congress
        # for a race they won (a newcomer, a House member now a senator),
        # beside the renumbered holders: no longer filings, they are under
        # Sitting members, and the Challengers chip's note says so. On the
        # January rehearsal of 2026-11-11 the chip's 491 and the note's terms
        # summed to 476 under the sidebar's 602 (rule 73). Before January too:
        # a special election's winner seated in December (raceRole "winner")
        # is under Sitting members, and the chip's note summed one short of
        # the sidebar (the review of PR #227). Outside the record phase only
        # such a member: a member running elsewhere is in a race's people too.
        # So is one seated since for the rest of the old term in the seat of
        # a race they ran in (record.seated_since_election): Kevin Hern and
        # Mark Tedford, sworn in on 2026-11-30, left the Challengers chip for
        # Sitting members and the note counted neither.
        from .results import on_ballot

        record_phase = summary["election"]["phase"] == "record"
        by_id = {p["id"]: p for p in profiles}
        if record_phase:
            # And each state's members seated for a district with a new
            # number, for its district page's introduction (pages.district_moves).
            for p in profiles:
                if (p.get("renumbered") and not p.get("isCandidate") and seated(p)
                        and p.get("state") in summary["states"]):
                    entry = summary["states"][p["state"]]
                    entry["renumberedSeated"] = entry.get("renumberedSeated", 0) + 1
        winners = sum(
            1 for r in races if ballot_known(r) for pid in r.get("candidateIds") or []
            if pid in by_id and not by_id[pid].get("isCandidate")
            and (record_phase or seated_since_election(by_id[pid]))
            and not by_id[pid].get("renumbered") and seated(by_id[pid])
            and on_ballot(by_id[pid]))
        if winners:
            summary["election"]["winnersSeated"] = winners
    if races is not None:
        # The same vacancies, nationally: 433 members of a 435-seat House
        # read as a complete chamber when two seats were empty.
        summary["house"]["vacant"] = sum(
            s["balance"]["house"]["vacant"] for s in summary["states"].values()
            if not s["territory"])
    if races is not None and summary["election"]["phase"] == "campaign":
        # Only while the races are the next election: once the Congress the
        # cycle elects sits, no seat in it is "on the 2026 ballot" any more.
        summary["senate"]["up"] = seated_up(senate, races)
    summary["districtMaps"] = district_maps()
    # Each chamber's left-right scores, for the ticks beside a member's own
    # in the profile dialog, which opens on pages holding one state's people
    # (rule 94).
    from .voteview import chamber_scores
    summary["chamberScores"] = chamber_scores(profiles)
    # Where each state sits on the tile maps: the States & territories
    # picker and the House's one square per seat (kyc/tiles.py).
    from . import tiles
    summary["stateGrid"] = {code: list(at) for code, at in sorted(tiles.STATE_GRID.items())}
    if root is not None:
        layout = tiles.house(root)
        # Each block holds the state's seats: its members and its vacancies.
        seats = {code: sum(s["balance"]["house"].values()) for code, s in summary["states"].items()
                 if not s.get("territory") and code in layout["states"]}
        problems = tiles.check(layout, seats if races is not None else None)
        if problems:
            # A square on the wrong place reads as normal on the page: never
            # ship one (a silent data error is the worst failure here).
            raise tiles.TileError("; ".join(problems))
        summary["houseTiles"] = layout
    if committees:
        summary["committees"] = committee_table(committees, profiles)
    if incoming and races is not None:
        # Raises when the seats do not add up to each chamber's: never shipped.
        from . import incoming as incoming_mod
        elected = incoming_mod.build(profiles, races, results=results, snapshot=snapshot)
        if elected:
            summary["incoming"] = elected
            if root is not None and "houseTiles" in summary:
                problems = incoming_mod.tile_problems(summary["houseTiles"], elected)
                if problems:
                    raise incoming_mod.IncomingError("; ".join(problems))
    return summary


def _phase(snapshot):
    from . import cycle

    if not snapshot:
        return "campaign"
    try:
        return cycle.phase(snapshot)
    except cycle.CycleError:
        return "campaign"


def _congress(snapshot):
    from . import cycle

    if not snapshot:
        return None
    try:
        return cycle.snapshot_congress(snapshot)
    except cycle.CycleError:
        return None


def ballot_known(race):
    """False for a race with no primary whose ballot nobody has read: its
    filers are filers, not people on the ballot. A race with a primary
    counts as it always has - its filers are on the ballot until the
    primary decides otherwise. A race built without results or dates
    (neither key present) is not known to have no primary."""
    no_primary = "primaryDate" in race and not race["primaryDate"]
    return not (no_primary and race.get("settled") is False)


def unprofiled_by_source(races):
    """``[[words, count]]``, most first: whose word each name the races put on
    the ballot with no profile here is (``challengersUnprofiled`` counted by
    its sources), in the words the race's own head credits
    (``share.ballot_source``, ``KYC.ballotSource``). The sidebar's hover
    credited every one of them to "Wikipedia's results pages" while some
    were Louisiana's own results', its list of qualified candidates' and the
    states' certified lists' (rules 64, 77), as the map's state panel
    already counts them apart. A list of qualified candidates is named with
    its state's name, since the sidebar speaks of every state."""
    from .pages import state_name
    from .share import ballot_source

    counts, races_of = {}, {}
    for race in races or ():
        res = race.get("results") or {}
        n = len(res.get("otherNominees") or []) - len(res.get("maybeProfiled") or {})
        if n <= 0:
            continue
        words = ballot_source(race)
        if res.get("fromQualifiedList"):
            words = (f"per the {state_name(race.get('state') or race['id'].split('-')[1])} "
                     "Secretary of State's list of qualified candidates")
        counts[words] = counts.get(words, 0) + n
        races_of[words] = races_of.get(words, 0) + 1
    out = []
    for words, n in counts.items():
        if races_of[words] > 1 and words.endswith("results page"):
            words += "s"        # Wikipedia's results pages, one a state
        out.append([words, n])
    return sorted(out, key=lambda item: (-item[1], item[0]))


def by_state(profiles, races=None):
    """``{code: {...}}`` - the headline figures each state page opens with.

    Names come from ``pages.STATE_NAMES`` so the page and the pipeline agree
    on the spelling; everything else is counted from the same profiles the
    page renders.
    """
    from .pages import state_name

    out = {}
    for p in profiles:
        code = p.get("state")
        if not code or code == "N/A":
            continue
        entry = out.setdefault(code, {
            "name": state_name(code), "senators": 0, "house": 0, "delegates": 0,
            "seatsUp": 0, "open": 0, "renumbered": 0, "challengersOnBallot": 0,
            "challengersOut": 0, "openCandidates": 0,
            "races": 0, "territory": code in TERRITORIES,
            # The state's own delegation by party, for its sidebar. A
            # territory's delegate sits in the House, so counts there.
            "balance": {"senate": {"D": 0, "R": 0, "I": 0, "vacant": 0},
                        "house": {"D": 0, "R": 0, "I": 0, "vacant": 0}},
        })
        if p.get("isCandidate"):
            if p.get("raceStatus") in ("eliminated", "withdrawn", "unlisted"):
                entry["challengersOut"] += 1
            elif not p.get("ballotUnknown"):
                entry["challengersOnBallot"] += 1
            continue
        if p.get("formerMember"):
            # Held a seat on the ballot and has left: still that seat's
            # incumbent in the 2026 race, never in the state's delegation.
            if p.get("seatUp2026"):
                entry["seatsUp"] += 1
            continue
        if "Senate" in p["chamber"]:
            entry["senators"] += 1
        elif code in TERRITORIES:
            entry["delegates"] += 1
        else:
            entry["house"] += 1
        chamber = "senate" if "Senate" in p["chamber"] else "house"
        entry["balance"][chamber][_party_bucket(p)] += 1
        if p.get("seatUp2026"):
            entry["seatsUp"] += 1
    house_races = {}
    if races:
        # Every seat on the ballot is a race, held or not. Counted from the
        # members, Texas and Florida each read one seat short: their vacant
        # districts (TX-18 before, TX-23 and FL-20 now) have a race and no
        # member, and "38 seats on the 2026 ballot" sat over 39 races.
        for entry in out.values():
            entry["seatsUp"] = 0
    # Once the races are counted (races.build), a state's figure is the sum
    # of its race headers: the profiles still on the ballot, and the people
    # the published results put there with no profile here. Counted from the
    # profiles alone, Michigan's page read 16 over race headers summing 58.
    counted = any("candidateCount" in race for race in races or [])
    if counted:
        for entry in out.values():
            entry["challengersOnBallot"] = 0
    for race in races or []:
        entry = out.get(race.get("state"))
        if entry is None:
            continue
        if counted and not ballot_known(race):
            # No primary and no ballot read (a territory whose list this
            # site has no reader for - which says nothing about whether one
            # is published, rule 19): people have filed, and nobody can be
            # counted on the ballot. "0 challengers on the ballot" over six
            # filers read as an uncontested seat (rule 22).
            entry["challengersFiled"] = entry.get("challengersFiled", 0) + race.get(
                "candidateCount", 0)
        elif counted:
            listed = race.get("candidateCount", 0) + len(
                (race.get("results") or {}).get("otherNominees") or [])
            entry["challengersOnBallot"] += listed
            if race.get("noHolder", race.get("openSeat")):
                # Of them, the people running for a seat nobody holds on its
                # ballot: candidates, not challengers (RACES-14). The total
                # stays the race headers' sum (rule 73); the page splits it.
                entry["openCandidates"] += listed
        entry["races"] += 1
        entry["seatsUp"] += 1
        if race.get("holderMoved"):
            entry["renumbered"] += 1
        if race.get("openSeat"):
            entry["open"] += 1
        if race.get("chamber") == "House":
            house_races[race["state"]] = house_races.get(race["state"], 0) + 1
    # Every House seat is on the ballot, so a state's House races are its
    # seats. The roster has no row for a seat nobody holds; a seat with a
    # race but no member is vacant, and is counted, not left out of the sum.
    for code, seats in house_races.items():
        balance = out[code]["balance"]["house"]
        balance["vacant"] += max(0, seats - sum(balance.values()))
    # A state has two Senate seats, and one nobody sits in is vacant. The
    # Now view's step is the elected view's, by one helper (rule 12,
    # incoming.senate_step): one senator beside an empty seat was drawn as
    # both of that senator's party (rule 104's review).
    from .incoming import senate_step
    for entry in out.values():
        senate = entry["balance"]["senate"]
        if not entry["territory"]:
            senate["vacant"] = max(0, 2 - senate["D"] - senate["R"] - senate["I"])
        entry["senateStep"] = "none" if entry["territory"] else senate_step(
            senate["D"], senate["R"], senate["I"], senate["vacant"])
    _vacancies(out, profiles)
    _delegate_seats(out)
    return out


def _vacancies(out, profiles):
    """Each empty House seat's story, where ``overrides.SEAT_VACANCIES``
    records it: who left, when, how, and whether a special election has
    been called. "1 Vacant" alone left a reader of FL-20 and TX-23 - empty
    since April 2026, with no special election - to guess why, or to assume
    one was coming. Shown only while nobody sits in the seat: the entry
    stops being shown the day someone is seated there, and ``validate``
    reports it then."""
    from .overrides import SEAT_VACANCIES
    from .record import seated

    held = {(p.get("state"), p.get("districtNum")) for p in profiles
            if seated(p) and "House" in str(p.get("chamber") or "")}
    for (code, district), entry in sorted(SEAT_VACANCIES.items()):
        if code not in out or (code, district) in held:
            continue
        out[code].setdefault("vacancies", []).append({
            "district": district, "name": entry["name"], "left": entry["left"],
            "how": entry["how"], "special": entry["special"], "checked": entry["checked"]})


def _delegate_seats(out):
    """A non-voting member's title (Puerto Rico's is "Resident
    Commissioner", not "delegate"), and for a House seat that is not on this
    cycle's ballot, why: its term and the years it is elected, from the
    statute races.FOUR_YEAR_HOUSE_SEATS encodes - never typed into a page."""
    from .history import DELEGATE_TITLES
    from .races import ELECTION_YEAR, FOUR_YEAR_HOUSE_SEATS, house_seat_up, house_term_end_year

    for code, entry in out.items():
        if code in DELEGATE_TITLES:
            entry["delegateTitle"] = DELEGATE_TITLES[code]
        period = FOUR_YEAR_HOUSE_SEATS.get(code)
        if period and not house_seat_up(code, ELECTION_YEAR):
            following = house_term_end_year(code, ELECTION_YEAR) - 1
            entry["houseTerm"] = {"years": period, "last": following - period, "next": following}
