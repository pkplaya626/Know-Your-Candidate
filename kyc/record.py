"""The frozen record of a cycle's races: which seats were on the ballot, and
who held each one when it was.

Until now the 2026 races were re-derived on every build from whoever is
sitting - a Senate seat was "up" because its senator's term ends at the
election. That derivation dies twice: when the Ohio and Florida special
elections' winners are seated in December (their terms end in 2029, so the
seats stop looking "up" and two Senate races, with their results, would
vanish), and on January 3, when the whole membership changes. So the race
set is frozen once, from the 119th Congress, before the election
(``record --freeze``), and the site reads it from then on (audit CG-7).

``races`` is frozen: its signature is pinned in ``cycle.RECORD_SIGNATURES``
and ``verify`` fails when it changes. ``incumbents`` names who held each seat
on the ballot, with the ids the site links through (rule 32).
"""

import json
import os

from . import cycle as cycle_mod


class RecordError(RuntimeError):
    pass


# The person fields kept for an incumbent: who they are, the seat, the term,
# and the ids every outbound link is built from - never a name to match on.
_INCUMBENT_FIELDS = ("bioguide", "name", "party", "termStart", "termEnd", "govtrack",
                     "opensecrets", "votesmart", "ballotpedia", "wikipedia")


def _incumbent(person, seat):
    out = {key: person.get(key) for key in _INCUMBENT_FIELDS}
    out["seat"] = seat
    # Every FEC id the person has filed under, both chambers: a member's own
    # candidacy for the other one is linked through it.
    out["fec"] = sorted(set(person.get("fecAll") or person.get("fec") or []))
    out["appointed"] = person.get("how") == "appointment"
    return out


def freeze(profiles, snapshot, cycle=None):
    """The record dict for *cycle*, from the sitting members.

    *profiles* are the built member profiles (their ``raceId``s name the race
    set, :func:`kyc.races.contestable`); *snapshot* is the committed
    membership. Refuses a snapshot that is not of the Congress before the one
    the cycle elects, and a Senate race set that does not match the senators
    whose terms end at this election.
    """
    from . import legislators, races as races_mod

    cycle = cycle or cycle_mod.CYCLE
    electing = cycle_mod.electing_congress(cycle)
    sitting = cycle_mod.snapshot_congress(snapshot)
    if sitting != electing - 1:
        raise RecordError(f"the {cycle} record is frozen from the "
                          f"{cycle_mod.ordinal(electing - 1)} Congress; the snapshot is "
                          f"of the {cycle_mod.ordinal(sitting)}")
    regular_end = f"{cycle + 1}-01-03"

    contests = races_mod.contestable(profiles, cycle)
    up = legislators.senators_up(snapshot, cycle)
    senate_states = {p["state"] for p in up}
    listed = {rid.split("-")[1] for rid in contests if rid.startswith("S-")}
    if listed != senate_states:
        raise RecordError(f"Senate races {sorted(listed)} do not match the senators "
                          f"whose terms end at the {cycle} election {sorted(senate_states)}")

    races, incumbents = {}, {}
    by_state = {p["state"]: p for p in up}
    house = {}
    for person in (snapshot or {}).get("legislators", []):
        if person.get("chamber") == "House":
            rid = races_mod.race_id("House", person["state"], person.get("district") or 0)
            house[rid] = person

    for rid in sorted(contests):
        kind, state = rid.split("-")[0], rid.split("-")[1]
        if kind == "S":
            senator = by_state[state]
            special = senator.get("termEnd") != regular_end
            # The source says so too, for an appointee's seat: the two must
            # agree, or the record would call a regular race special.
            end_type = senator.get("endType")
            if end_type is not None and special != (end_type == "special-election"):
                raise RecordError(f"{rid}: the term end and the source's end-type "
                                  f"disagree about a special election")
            races[rid] = {"chamber": "Senate", "state": state,
                          "senateClass": senator.get("senateClass"), "special": special}
            incumbents[rid] = _incumbent(senator, races_mod.seat_label(rid))
        else:
            district = int(rid.split("-")[2])
            races[rid] = {"chamber": "House", "state": state, "district": district}
            person = house.get(rid)
            incumbents[rid] = _incumbent(person, races_mod.seat_label(rid)) if person else None

    return {
        "cycle": cycle,
        "sittingCongress": sitting,
        "electing": electing,
        "electionDay": cycle_mod.general_election_day(cycle).isoformat(),
        "frozenFrom": {"snapshotFetched": (snapshot or {}).get("fetched")},
        "races": races,
        "incumbents": incumbents,
    }


def save(record, root=".", cycle=None, force=False):
    """Write the record, atomically (rule 7). Refuses to overwrite one."""
    path = cycle_mod.record_path(root, cycle or record["cycle"])
    if os.path.exists(path) and not force:
        raise RecordError(f"{path} exists; the record is frozen (pass --force to replace it)")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, indent=1, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def live_races(profiles, snapshot, cycle=None):
    """Today's race set, independent of any record: House seats from the
    sitting members' districts, Senate seats from the snapshot's term dates.

    The Senate half must not come from ``seatUp2026``: with a record that
    flag *is* the record, and the drift check would compare the record with
    itself."""
    from . import legislators, races as races_mod

    cycle = cycle or cycle_mod.CYCLE
    members = [p for p in profiles if seated(p)]
    house = {rid for rid in races_mod.contestable(members, cycle) if rid.startswith("H-")}
    senate = {races_mod.race_id("Senate", p["state"], None)
              for p in legislators.senators_up(snapshot, cycle)}
    return house | senate


def race_ids(record):
    return set((record or {}).get("races") or {})


def seated(profile):
    """Sitting in Congress now: a member profile, not a candidate's and not a
    former member's (``formerMember``, a record incumbent who has left).

    Every view that answers "who represents me" counts with this, never with
    ``not isCandidate`` alone: a former member keeps the member shape so
    their race, money, portrait and links still find them (rule 27)."""
    return not profile.get("isCandidate") and not profile.get("formerMember")


def held_races(record):
    """``{bioguide: race id}`` for every record incumbent."""
    return {inc["bioguide"]: rid
            for rid, inc in ((record or {}).get("incumbents") or {}).items() if inc}


# How long after a new Congress's terms begin a winner may still be seated
# for the term the election decided - a contested count (New York's 22nd was
# seated on 2021-02-11). Beyond it a seating is a special election or an
# appointment, never the cycle's result.
LATE_SEATING_DAYS = 90


def decided_term(record, rid):
    """``(latest seating day, term end)`` of the term record race *rid*'s
    election decided: a House term to the next Congress, a Senate term of
    six years, or - a special election - the rest of the seat's class term."""
    import datetime

    races = (record or {}).get("races") or {}
    race = races[rid]
    cycle = (record or {}).get("cycle") or cycle_mod.CYCLE
    electing = (record or {}).get("electing") or cycle_mod.electing_congress(cycle)
    begins = cycle_mod.congress_start(electing)
    latest = (begins + datetime.timedelta(days=LATE_SEATING_DAYS)).isoformat()
    if race.get("chamber") != "Senate":
        return latest, cycle_mod.congress_start(electing + 1).isoformat()
    if race.get("special"):
        regular = 2022 + 2 * int(race.get("senateClass") or 0)
        while regular <= cycle:
            regular += 6
        return latest, f"{regular + 1}-01-03"
    return latest, cycle_mod.congress_start(electing + 3).isoformat()


def seat_changes(record, snapshot):
    """Who sits in a record race's seat since Election Day without having
    held it in the record: ``{"winners": {bioguide: rid}, "successors":
    {bioguide: rid}}``.

    A **winner** was seated for the very term the race decided: seated
    between Election Day and a few weeks into the new Congress, for a term
    ending when that term ends, by election - not by appointment, and not by
    a special election for some other term. Everyone else seated in the seat
    since Election Day is a **successor**: Texas's 23rd district filled by a
    special election on the same day for the rest of the old term, an
    appointee after a 2026 winner resigns. Naming either of those the 2026
    race's winner would name the wrong person (TX-18 in 2024: one person won
    the special, another the regular race).

    The seat is the race's: same state and Senate class, or same state and
    district number (the races use the plan the election was held under,
    which is the plan the winners sit in). A record incumbent re-seated in
    their own seat is neither; one seated in another seat - a representative
    elected to the Senate, a member who ran in a renumbered district - is
    that seat's winner, and still the incumbent of their own.
    """
    races = (record or {}).get("races") or {}
    held = (record or {}).get("incumbents") or {}
    day = (record or {}).get("electionDay") or cycle_mod.general_election_day(
        (record or {}).get("cycle") or cycle_mod.CYCLE).isoformat()
    seats = {}
    for rid, race in races.items():
        if race.get("chamber") == "Senate":
            seats[("Senate", race["state"], race.get("senateClass"))] = rid
        else:
            seats[("House", race["state"], race.get("district"))] = rid
    out = {"winners": {}, "successors": {}}
    for person in (snapshot or {}).get("legislators", []):
        start = person.get("termStart") or ""
        if start < day:
            continue
        if person.get("chamber") == "Senate":
            key = ("Senate", person.get("state"), person.get("senateClass"))
        else:
            key = ("House", person.get("state"), person.get("district") or 0)
        rid = seats.get(key)
        if not rid or (held.get(rid) or {}).get("bioguide") == person["bioguide"]:
            continue
        latest, ends = decided_term(record, rid)
        how = person.get("how")
        elected = how != "appointment" and (
            races[rid].get("special") or how != "special-election")
        kind = ("winners" if elected and start <= latest and person.get("termEnd") == ends
                else "successors")
        out[kind][person["bioguide"]] = rid
    return out


def seated_winners(record, snapshot):
    """``{bioguide: race id}`` for each race's winner by the seating
    (:func:`seat_changes`)."""
    return seat_changes(record, snapshot)["winners"]


def senate_incumbents(record):
    """Bioguide ids of the senators whose seats are the record's Senate races."""
    return {inc["bioguide"] for rid, inc in ((record or {}).get("incumbents") or {}).items()
            if rid.startswith("S-") and inc}


def drift(record, live, snapshot):
    """Race ids where the live race set and the record differ, and why.

    The only difference allowed is a race whose record incumbent's term has
    ended by the time the snapshot was read: a special election's seat once
    its winner is seated (Florida's and Ohio's Senate seats in December).
    Anything else - a district the record does not have, a seat that stopped
    being up for another reason - is reported.
    """
    fetched = ((snapshot or {}).get("fetched") or "")[:10]
    held = (record or {}).get("incumbents") or {}
    out = []
    for rid in sorted(race_ids(record) ^ set(live)):
        inc = held.get(rid)
        ended = bool(inc and fetched and (inc.get("termEnd") or "9999") <= fetched)
        if rid in race_ids(record) and ended:
            continue
        out.append(f"{rid}: " + ("in the record, not among today's seats"
                                 if rid in race_ids(record) else
                                 "a seat today that the record does not have"))
    return out


def seated_since_election(profile):
    """A member seated since Election Day in the seat of a race of the cycle
    they ran in, a seat they did not hold: its winner, seated for the term
    it decided (``raceRole`` "winner": a newcomer, or a House member now a
    senator), or a successor seated for the rest of the old term whose own
    filing is in it (``raceRole`` "successor" with a ``raceId``). What was
    read under the filing folded into their profile while they ran is
    theirs: Kevin Hern, sworn in to Oklahoma's Senate seat on 2026-11-30
    after winning its special election and its regular one, and Mark
    Tedford, seated in OK-1 the same day, were successors, and read as
    winners alone Tedford's profile said "Raised No data" over a campaign
    that had spent $2.3 million."""
    return seated(profile) and (profile.get("raceRole") == "winner" or (
        profile.get("raceRole") == "successor" and bool(profile.get("raceId"))))


def filing_ids(profile):
    """The profile ids of the filings folded into *profile* (``FEC_`` and
    each FEC id it holds: its own and the merged, ``otherFecIds``; and a
    curated row's own id, ``otherIds``, rules 61 and 68), which caches keyed
    while they ran still hold their reads under, as ``share.aliases``
    resolves them; never its own id. Without the curated row's id Juliana
    Stratton, Illinois's Senate winner from the curated row CAND_33, lost
    her record of offices on January 3 - the Lieutenant Governor of
    Illinois read under CAND_33 - and with it the "Also on this site" line
    her officer card's join rests on (rule 105; the January rehearsal of
    2026-11-17)."""
    ids = [profile.get("fecCandidateId"), *(profile.get("otherFecIds") or [])]
    out = [f"FEC_{fid}" for fid in ids if fid and f"FEC_{fid}" != profile.get("id")]
    for curated in profile.get("otherIds") or []:
        if curated and str(curated) != profile.get("id") and str(curated) not in out:
            out.append(str(curated))
    return out
