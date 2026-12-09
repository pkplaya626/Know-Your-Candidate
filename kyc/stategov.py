"""Who runs each state: its governor, and which party holds each chamber.

The governor comes from the NGA's roster (kyc/executives.py). Chamber
control is counted from the legislators Open States lists
(``data/state_legislators.json``) against each chamber's seats as NCSL
counts them (kyc/government_maps.SEATS): a party holds a chamber when it has
more than half of *all* its seats, so a seat with nobody listed is never
counted for anyone, and never called vacant (rule 19).

NCSL's table of partisan composition is a second, independent count. It is
dated - NCSL updates it a few times a year - and where it and Open States
disagree about which party holds a chamber, the page shows neither and says
the sources disagree (rule 53). Neither is quietly preferred.

A majority of seats is not always a majority that governs. Alaska's two
chambers are run by coalitions across parties; COALITIONS records that,
with the evidence, and ``check`` reports the note once the seat counts no
longer fit it.
"""

import datetime
import html
import json
import os
import re
import urllib.request

from .government_maps import LOWER_CHAMBER, SEATS, STATES

NCSL_URL = "https://www.ncsl.org/about-state-legislatures/state-partisan-composition"
NCSL_SOURCE = "National Conference of State Legislatures, State Partisan Composition"
NCSL_CACHE = os.path.join("candidate_profiles_site", "data", "partisan_composition.json")
USER_AGENT = "Mozilla/5.0 (compatible; know-your-candidate/1.0)"

# Chambers whose majority of seats does not run them. The Legislature's own
# roster names a Republican as minority leader in both chambers although
# Republicans hold a majority of the seats in each: the majorities that elect
# the leaders are coalitions of members from both parties.
#
# A note holds for one legislature. *session* is read from the legislators'
# own links (Open States lists each Alaska member's akleg.gov page, whose
# address carries the legislature's number): once the members listed belong
# to a later legislature, or the seats stop fitting, the note is not shown
# and ``build`` reports it.
COALITIONS = {
    "AK": {
        "party": "R",
        "chambers": ("upper", "lower"),
        "session": 34,
        "sessionLink": r"akleg\.gov/basis/Member/Detail/(\d+)",
        "text": ("Republicans hold a majority of the seats in both chambers, but the "
                 "Legislature's roster lists a Republican as minority leader in each: both "
                 "chambers are run by coalitions of members from both parties."),
        "source": "https://www.akleg.gov/basis/mbr_info.asp?session=34",
        "checked": "2026-10-05",
    },
}


def coalition_holds(code, records, chambers):
    """``(holds, why)`` for a state's coalition note against the current
    records and seat counts."""
    note = COALITIONS[code]
    for which in note["chambers"]:
        if (chambers.get(which) or {}).get("majority") != note["party"]:
            return False, (f"the note says {note['party']} holds a majority of the {which} "
                           f"chamber's seats; it no longer does")
    sessions = [int(n) for r in records for link in r.get("links", ())
                for n in re.findall(note["sessionLink"], link)]
    if not sessions or max(sessions) != note["session"]:
        return False, (f"the note is about legislature {note['session']}; the members listed "
                       f"belong to {max(sessions) if sessions else 'an unknown one'}")
    return True, ""



class StateGovError(RuntimeError):
    """The NCSL table could not be read, or does not have the expected shape."""


# -------------------------------------------------------------------- NCSL

def _cells(row):
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
            for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


_HEAD = ["State", "Total House", "House Dem", "House Rep", "House Third Party",
         "House Vacancies", "Total Senate", "Senate Dem", "Senate Rep", "Senate Third Party",
         "Senate Vacancies", "Legislative Control", "Governor Party", "State Control"]


def parse_ncsl(page):
    """``{"updated", "states": {code: {...}}}`` from NCSL's composition page."""
    from .normalize import US_STATES
    start = page.find('<table id="partisanComp"')
    if start < 0:
        raise StateGovError("NCSL's page has no partisanComp table")
    table = page[start:page.find("</table>", start)]
    heads = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", h)).split())
             for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
    if heads != _HEAD:
        raise StateGovError(f"NCSL's table changed its columns: {heads}")
    by_name = {name.title(): code for name, code in US_STATES.items()}
    states = {}

    def num(text):
        return int(text) if text.isdigit() else 0

    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S):
        cells = _cells(row)
        if not cells or cells[0] not in by_name:
            continue
        lower = {"seats": num(cells[1]), "D": num(cells[2]), "R": num(cells[3]),
                 "other": num(cells[4]), "vacant": num(cells[5])}
        upper = {"seats": num(cells[6]), "D": num(cells[7]), "R": num(cells[8]),
                 "other": num(cells[9]), "vacant": num(cells[10])}
        states[by_name[cells[0]]] = {"upper": upper, "lower": lower, "legislature": cells[11],
                                     "governor": cells[12], "control": cells[13]}
    updated = re.search(r"Updated\s+([A-Z][a-z]+ \d{1,2}, \d{4})", page)
    missing = [c for c in STATES if c not in states]
    if missing:
        raise StateGovError(f"NCSL's table has no row for {', '.join(missing)}")
    return {"updated": updated.group(1) if updated else "", "states": states}


def fetch_ncsl():
    request = urllib.request.Request(NCSL_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            page = response.read().decode("utf-8", errors="replace")
    except OSError as exc:
        raise StateGovError(f"could not fetch {NCSL_URL}: {exc}") from exc
    return parse_ncsl(page)


def save_ncsl(table, root="."):
    payload = dict(table, source=NCSL_SOURCE, url=NCSL_URL, fetched=datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds"))
    path = os.path.join(root, NCSL_CACHE)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")
    os.replace(path + ".tmp", path)
    return path


def load_ncsl(root="."):
    path = os.path.join(root, NCSL_CACHE)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def ncsl_day(text):
    """The date in NCSL's "Updated October 06, 2026", or None."""
    try:
        return datetime.datetime.strptime(text or "", "%B %d, %Y").date()
    except ValueError:
        return None


def hold_post_election(table, previous, election_day):
    """``(table, note)``: what the NCSL step saves, and a line saying why.
    NCSL re-dates its table after an election, and then may count the
    members elected that day rather than those who sit, or only re-date it
    for a vacancy (the incoming-states critique, M10). Compared with Open
    States' sitting members (rule 54), every chamber that changed hands
    would then read "The sources disagree" months before its new members
    sit. So where the cache holds a table dated on or before
    *election_day*, a table read dated after it - or undated, its words no
    longer giving a day - is kept apart as ``postElection``, and the
    cache's own table stays the one the Now views compare, until a person
    adopts it by hand (the cache is hand-editable); every build says so
    (``build``). Otherwise the table is saved as read, and a
    ``postElection`` the cache held goes with the old table."""
    kept = ncsl_day((previous or {}).get("updated"))
    day = ncsl_day(table.get("updated"))
    if kept is None or kept > election_day or (day is not None and day <= election_day):
        return table, ""
    held = {"updated": previous["updated"], "states": previous["states"],
            "postElection": {"updated": table.get("updated", ""), "states": table["states"]}}
    return held, (f"NCSL's table is dated {table.get('updated') or 'with no day'}, after the "
                  f"election: kept apart; the Now views go on comparing the sitting members "
                  f"with its table of {previous['updated']} until a person adopts it")


# ----------------------------------------------------------------- counting

def majority(counts, seats):
    """The party holding more than half of *seats*, else ``None``."""
    for key in ("D", "R"):
        if counts.get(key, 0) * 2 > seats:
            return key
    return None


def chamber(records, which, seats):
    """Party counts for one chamber from the Open States records."""
    counts = {"D": 0, "R": 0, "I": 0, "N": 0}
    for record in records:
        if record["chamber"] == which and not record.get("tribalSeat"):
            counts[record["partyKey"]] += 1
    listed = sum(counts.values())
    return dict(counts, seats=seats, listed=listed, majority=majority(counts, seats))


def _date(text):
    try:
        return datetime.datetime.strptime(text.strip(), "%B %d, %Y").date()
    except ValueError:
        return None


def in_office_since(terms):
    """The first day of the governor's current unbroken run of terms, and how
    many terms it spans. A gap of more than a month starts a new run."""
    spans = []
    for term in terms:
        start, _, end = term.partition(" - ")
        spans.append((_date(start), None if end.strip() == "Current" else _date(end), start.strip()))
    if not spans or spans[-1][0] is None:
        return "", 0
    run = [spans[-1]]
    for earlier in reversed(spans[:-1]):
        if earlier[1] is None or run[0][0] is None or (run[0][0] - earlier[1]).days > 31:
            break
        run.insert(0, earlier)
    return run[0][2], len(run)


def _governor(gov, problems=None):
    """What the page shows of a governor. The first day in office is shown
    only when Wikidata records the same date for them in that office: the
    NGA's pages give Kay Ivey April 19, 2017 and Kim Reynolds May 27, 2017,
    and they were sworn in on April 10 and May 24."""
    since, terms = in_office_since(gov.get("terms", []))
    first = _date(since) if since else None
    confirmed = first is not None and first.isoformat() in (gov.get("wikidataStarts") or ())
    if since and not confirmed and problems is not None and gov.get("wikidataStarts"):
        problems.append(f"{gov.get('state', '?')}: the NGA says {gov['name']} took office on "
                        f"{since}; Wikidata records {', '.join(gov['wikidataStarts'])}")
    out = {"name": gov["name"], "party": gov["party"], "partyKey": gov["partyKey"],
           "since": since if confirmed else "", "terms": terms, "profile": gov["profile"]}
    if not confirmed:
        # Why no first day is shown, in rule 19's terms: the page words
        # each (a disagreement only where both dates exist and differ).
        out["sinceWhy"] = since_why(gov, since)
    return _governor_rest(gov, out)


def since_why(gov, since):
    """Why the governor's first day in office is not shown: "no-nga" (the
    NGA's roster gives none), "no-item" (the roster's cross-check holds no
    Wikidata item for them, so nothing was compared), "no-date" (the item
    records no start in the office) or "disagree" (both dates exist and
    differ: Kay Ivey's, Kim Reynolds's)."""
    if not since or _date(since) is None:
        return "no-nga"
    if not gov.get("wikidata"):
        return "no-item"
    if not gov.get("wikidataStarts"):
        return "no-date"
    return "disagree"


def _governor_rest(gov, out):
    for key in ("website", "phone", "address"):
        if gov.get(key):
            out[key] = gov[key]
    shown = headshot(gov)
    if shown:
        out["headshot"] = shown
        out["headshotBy"] = "National Governors Association"
    return out


def agreed_birth(nga, wikidata):
    """The governor's date of birth where the NGA's page ("May 5, 1961") and
    the Wikidata item's P569 give the same day (the pattern rule 54 uses
    for the first day in office): ``{"date": iso, "nga": text}`` or
    ``None``. A disagreement, or a date one source lacks, shows nothing."""
    first = _date(nga) if nga else None
    if first is None or not wikidata or wikidata.get("precision") != "day":
        return None
    if first.isoformat() != wikidata.get("date"):
        return None
    return {"date": first.isoformat(), "nga": nga.strip()}


def candidate_article(photo_cache, code, printed_name):
    """The candidate's own article as the race's article links it, checked
    as rule 33 checks a ballot page's link (kyc/statewide_photos.py's
    wikipedia route), or ``None``: the one route an article reaches a
    candidate for governor by."""
    from . import statewide_photos

    rec = statewide_photos.article_of(photo_cache, code, "governor", printed_name)
    return (rec or {}).get("article")


def candidate_member(photo_cache, code, printed_name):
    """The bioguide id of the member of Congress an evidenced
    ``overrides.OTHER_OFFICE_NOMINEES`` entry ties to this candidate, as the
    ballot photographs' member route matched them (kyc/statewide_photos.py
    read_members: the entry, and the list's name for the office theirs), or
    ``None``."""
    from . import statewide_photos
    from .overrides import OTHER_OFFICE_NOMINEES

    rec = ((photo_cache or {}).get("photos") or {}).get(
        statewide_photos.key(code, "governor", printed_name)) or {}
    if rec.get("route") == "member" and rec.get("bioguide") in OTHER_OFFICE_NOMINEES:
        return rec["bioguide"]
    return None


def governor_candidate_articles(root="."):
    """``{candidate id: (article title, name)}`` for every candidate for
    governor whose race's article links their own (``candidate_article``):
    what the ``history`` command reads their offices through."""
    from . import statewide, statewide_photos

    lists = statewide.load(root) or {"states": {}}
    photo_cache = statewide_photos.load_cache(root) or {}
    out = {}
    for code in sorted(lists.get("states") or {}):
        listed = statewide.office(lists, code, "governor") or {}
        for person in listed.get("candidates") or ():
            article = candidate_article(photo_cache, code, person["name"])
            if article:
                name = statewide.display_name(person["name"])
                out[statewide.candidate_id(code, name)] = (article, name)
    return out


def attach_history(code, entry, raw, cache, photo_cache, problems, as_of=None, sitting=(),
                   record=False):
    """Give the governor's card and the candidates' their offices held and
    articles from the history cache (kyc/history.py, rule 69), by the
    overlay's ids: the governor's only while the cache's item is the one
    the NGA roster's cross-check holds for them (``executives.wikidata``),
    a candidate's only while the cache was read from the article the
    race's article links for them now (``asked``, rule 69's
    ``history-stale``). The governor's date of birth where the NGA and
    Wikidata agree (``agreed_birth``); a disagreement is reported, never
    shown. A seat in Congress is current only while the membership snapshot
    (read *as_of*) seats the person (*sitting*, bioguide ids), as on a
    member's profile: in January the six members of Congress who ran for
    governor read "U.S. Representative since 2017" here and "2017-2027" on
    their own profile. Once the Congress the cycle elects sits (*record*), a
    candidate's other office the record found open is said to have been
    open when it was read (``history.for_page``'s *before_seat*), never
    current: a defeated candidate's "Governor of X since 2023" or "Member
    of the State Senate since 2014" went on reading as held after the term
    could have ended, a day this site does not read (rule 19)."""
    from . import history, statewide, statewide_photos

    people = (cache or {}).get("people") or {}
    gov = entry["governor"]
    gov["id"] = statewide.governor_id(code)
    rec = people.get(history.governor_key(code))
    # Why no date of birth is shown, in rule 19's terms: no item to check
    # the NGA's against, the item not read, no date on one side, or two
    # dates that differ (``bornWhy``; the page words each).
    if not raw.get("wikidata"):
        gov["bornWhy"] = "no-item"
    elif not (rec and rec.get("wikidata") == raw["wikidata"]):
        gov["bornWhy"] = "not-read"
    if rec and raw.get("wikidata") and rec.get("wikidata") == raw["wikidata"]:
        gov["politicalHistory"] = history.for_page(rec, as_of, rec.get("bioguide") in sitting,
                                                   read=(cache or {}).get("read"))
        gov["wikidata"] = rec["wikidata"]
        if rec.get("wikipedia"):
            gov["wikipedia"] = rec["wikipedia"]
        born = agreed_birth(raw.get("born"), rec.get("born"))
        if born:
            gov["born"] = born
        elif not (raw.get("born") and _date(raw["born"])):
            gov["bornWhy"] = "no-nga"
        elif not rec.get("born") or rec["born"].get("precision") != "day":
            gov["bornWhy"] = "no-date"
        else:
            gov["bornWhy"] = "disagree"
            problems.append(f"{code}: the NGA says {gov['name']} was born {raw['born']}; "
                            f"Wikidata records {rec['born']['date']} ({rec['born']['precision']}); "
                            "neither is shown")
    elif rec and raw.get("wikidata") and rec.get("wikidata") != raw["wikidata"]:
        problems.append(f"{code}: the offices-held record for {gov['name']} was read from "
                        f"{rec.get('wikidata')}; the NGA cross-check now holds {raw['wikidata']}; "
                        "not shown; run 'history'")
    item = ((entry.get("ballot2026") or {}).get("offices") or {}).get("governor") or {}
    listed = item.get("candidates")
    if not listed:
        return
    for row in listed["candidates"]:
        row["id"] = statewide.candidate_id(code, row["name"])
        if row.get("writeIn"):
            continue
        printed = row.get("printed") or row["name"]
        member = candidate_member(photo_cache, code, printed)
        if member:
            row["member"] = member
            # A member of Congress no longer seated is a former one, wherever
            # the overlay or its share page says whose profile it links.
            if as_of and member not in sitting:
                row["memberFormer"] = True
        found = statewide_photos.article_of(photo_cache, code, "governor", printed)
        if found and found.get("read"):
            row["articleRead"] = found["read"]
        article = (found or {}).get("article")
        if not article:
            # What the race's article said of them, where it was read: it
            # links none ("not-linked"), or a link that could not be
            # confirmed as theirs; nothing where it was not read (rule 19).
            if found and found.get("none"):
                row["articleNone"] = found["none"]
            continue
        row["wikipedia"] = article
        rec = people.get(row["id"])
        if rec and rec.get("asked") == article:
            row["politicalHistory"] = history.for_page(rec, as_of, rec.get("bioguide") in sitting,
                                                       read=(cache or {}).get("read"),
                                                       before_seat=record)
        elif rec:
            problems.append(f"{code}: {row['name']}'s offices were read from {rec.get('asked')}; the "
                            f"race's article now links {article}; not shown; run 'history'")


def office_reports(record):
    """The election offices' own results a call was checked against (rule
    107): ``[{"office", "url"}]``, each office named as its report's source
    opens - "Alaska Division of Elections", "Wyoming Secretary of State" -
    the words before its first comma, and its address. The check's leads (a
    compilation, a news report) are never named as a check (rule 50)."""
    from .governor_results import OFFICE_REPORT

    out = []
    for report in ((record or {}).get("checked") or {}).get("against") or ():
        if report.get("kind") != OFFICE_REPORT:
            continue
        office = str(report.get("source") or "").split(",")[0].strip()
        if office and report.get("url"):
            out.append({"office": office, "url": report["url"]})
    return out


def governor_result(code, item, cache, people):
    """``(result, problems)``: what this site shows of *code*'s race for
    governor (rule 107), from ``data/governor_results.json`` alone, or
    ``(None, [])`` where the office is not on the ballot or its list was not
    read. Each candidate row the result names gains ``result`` ("elected",
    "defeated" or "runoff"), found by the list's own name for the id the
    record used (``listNames``) - never by position, since a list's ids are
    its order (rule 107) - and only where today's list gives that name to
    that id and the page's list gives it once.

    ``result`` is ``{"kind", "read", ...}``:

    - "called": ``winner`` (the page's id), ``round`` ("general" or
      "runoff", ``pair`` the runoff's two for a December round's winner),
      ``partyKey`` (the winner's, for the map's fill);
    - "runoff": ``pair``, the two in it, and ``day``, the runoff's;
    - "none": a record that shows nothing - held, uncalled, set aside, or
      naming someone the page's list does not give once (said to the
      build);
    - "unread": no record of the race.

    A shown result carries its credit: ``source`` ("wikipedia", or "office"
    where the Commission's own page decides it, ``url``), the day the read
    that confirms it was made (``read``: the kept confirmation's, rule 8)
    and the election offices' results it was checked against
    (``checked``)."""
    from . import election_law
    from .governor_results import CALLED, RUNOFF

    listed = (item or {}).get("candidates")
    if not ((item or {}).get("up") and listed):
        return None, []
    rid = f"G-{code}-2026"
    record = ((cache or {}).get("races") or {}).get(rid)
    if not isinstance(record, dict):
        return {"kind": "unread"}, []
    out = {"kind": "none", "read": record.get("read")}
    if record.get("result") not in (CALLED, RUNOFF) or not isinstance(record.get("status"), dict):
        return out, []
    rows = listed.get("candidates") or []
    today = {p["id"]: p["name"] for p in (people or {}).get(rid) or ()}
    names = record.get("listNames") or {}
    found, problems = {}, []
    for cid in record["status"]:
        name = names.get(cid)
        hits = [r for r in rows if r.get("name") == name]
        if not name or today.get(cid) != name or len(hits) != 1:
            problems.append(f"{code}: the governor's result names {name or cid} ({cid}), whom the "
                            "page's list does not give once under that id; no result is shown")
            continue
        found[cid] = hits[0]
    if problems:
        return out, problems
    by = record.get("office") or {}
    call = record.get("call") or {}
    if record["result"] == CALLED and call.get("id") not in found:
        return out, [f"{code}: the governor's result calls {call.get('name') or 'nobody'}, whom "
                     "its own status does not name; no result is shown"]
    if by:
        # The Northern Mariana Islands: the Commission's own page decides
        # the race, never the article (rule 107, H2).
        if not by.get("url"):
            return out, [f"{code}: the Commission's read names no page; no result is shown"]
        out.update(source="office", url=by["url"], by=by.get("by") or "")
    else:
        title = ((record.get("page") or {}).get("title") or "").strip()
        if not title:
            return {"kind": "none", "read": record.get("read")}, [
                f"{code}: the governor's result names no article it was read from; not shown"]
        import urllib.parse
        out.update(source="wikipedia", url="https://en.wikipedia.org/wiki/"
                   + urllib.parse.quote(title.replace(" ", "_")))
    out["read"] = record.get("keptFrom") or record.get("read")
    out["checked"] = office_reports(record)
    if not out["checked"]:
        return {"kind": "none", "read": record.get("read")}, [
            f"{code}: the governor's result rests on no election office's own results; not shown"]
    if record["result"] == CALLED:
        from .odds import list_party_key
        winner = found[call["id"]]
        # The governor-elect's party as the list writes it, keyed as the
        # markets key a list's words (a fusion line is its first party's):
        # the map's 2026 governor's races view fills by it (rule 107).
        out.update(kind="called", winner=winner["id"], round=call.get("round") or "general",
                   partyKey=(list_party_key(winner.get("party")) or "i").upper())
        if out["round"] == "runoff":
            out["pair"] = [r["id"] for cid, r in sorted(found.items())
                           if cid in set(_pair_ids(record, today))]
    else:
        two = (record.get("runoff") or {}).get("ids") or []
        out.update(kind="runoff", pair=[found[cid]["id"] for cid in two])
    law = election_law.general_runoff(code, "G")
    if law and (out["kind"] == "runoff" or out.get("round") == "runoff"):
        out["day"] = law[0]
    # Only a result shown marks the people it names.
    for cid, status in record["status"].items():
        found[cid]["result"] = status
    return out, problems


def other_office_results(payload, profiles):
    """Each member of Congress on a list for governor - tied to the list's
    row by bioguide id through an evidenced ``OTHER_OFFICE_NOMINEES`` entry
    (the row's ``member``, rule 91), never by a name - whose race's result
    as this site has checked it names them (rule 107): their profile's
    ``otherOffice`` gains ``result``, the note's words once the result is in
    (``governor_share.other_office_result``: "Elected Governor of Alabama",
    "Lost the race for Governor of Alabama"), which ``KYC.otherOffice`` and
    ``share.other_office`` say from the day after Election Day in place of
    "this site does not show that race's result" (the critique's M7: the
    overlay called Tuberville governor-elect while his own profile said the
    site showed no result). Returns how many."""
    from .governor_share import other_office_result

    by_id = {p.get("id"): p for p in profiles}
    count = 0
    for code, entry in sorted(((payload or {}).get("states") or {}).items()):
        item = ((entry.get("ballot2026") or {}).get("offices") or {}).get("governor") or {}
        for row in ((item.get("candidates") or {}).get("candidates") or []):
            profile = by_id.get(row.get("member"))
            if not profile or not profile.get("otherOffice"):
                continue
            said = other_office_result(row, item, code)
            if said:
                profile["otherOffice"]["result"] = said
                count += 1
    return count


def _pair_ids(record, today):
    """The list's ids of the two a December round was between, by the names
    the call gives them (``runoffNames``) on today's list."""
    names = set((record.get("call") or {}).get("runoffNames") or ())
    return [cid for cid, name in today.items() if name in names]


def headshot(gov):
    """The NGA headshot the card shows, or ``""``: the file itself when it is
    within the caps every portrait is held to (``photos.too_heavy``), else
    the same file smaller (``executives.weigh_headshot``), else none - the
    NGA's run to 7.6 MB, for a circle of 40-72px (TECH-13). A headshot
    never weighed is not shown: unknown is not small."""
    from .photos import too_heavy

    if not gov.get("headshot"):
        return ""
    weight = gov.get("headshotWeight") or (
        {"bytes": gov["headshotBytes"]} if gov.get("headshotBytes") else None)
    if not weight:
        return ""
    if not too_heavy(weight):
        return gov["headshot"]
    small = gov.get("headshotSmallWeight")
    if gov.get("headshotSmall") and small and not too_heavy(small):
        return gov["headshotSmall"]
    return ""


def officer_photos(code, entry):
    """Apply ``overrides.OFFICER_PHOTOS`` to one state's offices, in place:
    a photograph for a holder whose roster has none - or whose office offers
    its own only above the caps, the lighter card going first - while the
    roster names
    the person the entry was checked for. Returns a problem for each entry
    that no longer fits - the office changed hands, or the roster now has a
    photograph of its own - so a stale one is never shown (rule 87)."""
    from .overrides import OFFICER_PHOTOS
    from .photos import refused

    problems = []
    for (state, office), photo in sorted(OFFICER_PHOTOS.items()):
        if state != code:
            continue
        if refused(photo["photo"]):
            # One test for every route (rule 38): a curated card a person
            # has since refused is not shown.
            problems.append(f"{code} {office}: {refused(photo['photo'])}; not shown")
            continue
        holder = entry.get(office)
        field, by_field, page_field = (("headshot", "headshotBy", "headshotPage")
                                       if office == "governor"
                                       else ("photo", "photoBy", "photoPage"))
        name = " ".join(str((holder or {}).get("name") or "").split())
        if (not isinstance(holder, dict) or holder.get("unconfirmed") or holder.get("disputed")
                or holder.get("notMember") or name != photo["name"]):
            problems.append(f"{code} {office}: overrides.OFFICER_PHOTOS is for {photo['name']}; "
                            f"the roster names {name or 'no confirmed holder'}, so no "
                            "photograph is shown")
            continue
        heavy = (holder.get("photoHeavy") or [{}])[0].get("kept")
        if holder.get(field) and not heavy:
            problems.append(f"{code} {office}: the roster now has a photograph of {name}; "
                            "overrides.OFFICER_PHOTOS may be unneeded")
            continue
        # Both are tied to the person (rule 87): where the office offers its
        # own only above the caps and nothing serves it smaller, the
        # association's lighter card goes first.
        holder[field] = photo["photo"]
        holder[by_field] = photo["by"]
        holder[page_field] = photo["page"]
    # Whether the office's file is heavy is the build's to say, not the
    # page's: stategov.js carries the photograph and whose it is.
    for holder in entry.values():
        if isinstance(holder, dict):
            holder.pop("photoHeavy", None)
    return problems


def court_photo_problems(court_cache):
    """The justices' photographs: a read or an evidenced override's record
    that lacks what ties it to the justice stops the build (rule 87: never
    dropped from the page without a word); one a person's list withholds,
    one whose justice the court no longer lists, and the count shown though
    offered only above the caps, are said."""
    from . import court_photos
    members = {code: read.get("members") or []
               for code, read in ((court_cache or {}).get("courts") or {}).items()}
    errors, warnings = court_photos.curated_problems(members)
    if errors:
        raise StateGovError("overrides.JUSTICE_PHOTOS: " + "; ".join(errors))
    errors, withheld = court_photos.read_problems(court_cache)
    if errors:
        raise StateGovError("courts.json photographs: " + "; ".join(errors))
    warnings.extend(withheld)
    seen = court_photos.counts(court_cache)
    if seen["smaller"] or seen["heavy"]:
        # Shown all the same (rule 87; the owner's decision of 2026-10-25):
        # smaller from the same file where a resizer serves it, else at
        # full size until rule 101's copies serve it lighter.
        warnings.append(f"{seen['smaller'] + seen['heavy']} justices' photographs are offered "
                        f"by their court only above the caps: {seen['smaller']} shown smaller "
                        f"from the same file, {seen['heavy']} at full size")
    return warnings


def unpictured(states):
    """One line per office naming the confirmed holders the card shows
    without a photograph (STATEGOV-13): a person's to look for one from
    their office or its association, never a search."""
    out = []
    for office, label in (("governor", "governors"), ("lt", "lieutenant governors"),
                          ("sos", "secretaries of state"), ("ag", "attorneys general")):
        codes = []
        for code, entry in sorted(states.items()):
            holder = entry.get(office) or {}
            if not holder.get("name") or any(holder.get(k) for k in (
                    "unconfirmed", "disputed", "unlisted", "vacant", "none", "notMember")):
                continue
            if not holder.get("headshot" if office == "governor" else "photo"):
                codes.append(code)
        if codes:
            out.append(f"{len(codes)} {label} have no photograph from their office or its "
                       f"association: {', '.join(codes)}")
    return out


def office_links(code, entry):
    """Apply ``overrides.OFFICE_LINKS`` to one state's offices, in place.
    Returns a problem for each entry whose roster no longer lists what it
    replaces: the roster changed, and the entry may now be unneeded."""
    from .overrides import OFFICE_LINKS

    problems = []
    for (state, office, field), (listed, shown, _evidence) in sorted(OFFICE_LINKS.items()):
        if state != code:
            continue
        holder = entry.get(office)
        if not isinstance(holder, dict) or holder.get("none") or not holder.get("name"):
            problems.append(f"{code} {office} {field}: overrides.OFFICE_LINKS names no holder here")
            continue
        if holder.get(field) != listed:
            problems.append(f"{code} {office} {field}: the roster now lists "
                            f"{holder.get(field) or 'nothing'}, not {listed or 'nothing'}; "
                            f"overrides.OFFICE_LINKS may be unneeded")
            continue
        if shown:
            holder[field] = shown
        else:
            holder.pop(field, None)
    return problems


def stale_name_forms(states):
    """An ``overrides.STATEWIDE_NAME_FORMS`` entry whose holder the rosters
    no longer name, or whose list no longer prints that name, settles
    nothing: reported, so it is removed rather than left to match someone
    else."""
    from .overrides import STATEWIDE_NAME_FORMS

    out = []
    for (code, key, name), (form, _evidence) in sorted(STATEWIDE_NAME_FORMS.items()):
        entry = states.get(code) or {}
        holder = (entry.get(key) or {}).get("name")
        item = ((entry.get("ballot2026") or {}).get("offices") or {}).get(key) or {}
        # The list's own form: the page shows "Joseph Lombardo", printed as
        # "Lombardo, Joseph".
        names = [p.get("printed") or p["name"]
                 for p in (item.get("candidates") or {}).get("candidates", ())]
        if holder != name or form not in names:
            out.append(f"{code} {key}: overrides.STATEWIDE_NAME_FORMS is for {name} as "
                       f"'{form}'; the rosters name {holder or 'nobody'} and the list "
                       f"{'prints' if form in names else 'does not print'} that name")
    return out


def holder_line(code, key, holder, terms, listed, after=False):
    """``(record, problem)``: what an office on the ballot says about its
    holder. The election office's list of candidates answers wherever it is
    in hand (``statewide.holder_status``); a term limit in
    ``ballot2026.OPEN_SEATS`` stays as the reason, the list beside it. The
    two must agree: a term-limited holder the list names, or a list entry
    that does not settle the holder, is reported and the line says it was
    not checked. With no list, OPEN_SEATS alone answers, as before.
    *after*: the results read are November's (``share.post_election``). The
    page shows no holder line then (the office has had its election), so a
    list entry that does not settle the holder is no longer a problem for a
    person to settle: every build after the election warned "may or may not
    be" of a line nobody would see."""
    from . import ballot2026, statewide

    seat, seat_problem = ballot2026.open_seat(code, key, holder, terms)
    if not listed or not holder:
        return seat, seat_problem
    status, problem = statewide.holder_status(code, key, listed, holder)
    if status is None:
        return ballot2026.unchecked(holder), None if after else problem
    if seat and seat["why"] == "term-limit":
        if status["why"] == "listed":
            return ballot2026.unchecked(holder), (
                f"{code} {key}: OPEN_SEATS says {holder} is term-limited; "
                f"{status['cite']} names them; neither is shown")
        return dict(seat, then={"text": "is not among the candidates for this office",
                                "source": status["source"], "cite": status["cite"]}), problem
    if seat and seat["why"] in ("not-listed", "listed") and seat["why"] != status["why"]:
        return ballot2026.unchecked(holder), (
            f"{code} {key}: OPEN_SEATS says {seat['why']}; the list of candidates says "
            f"{status['why']}; neither is shown")
    return status, problem or seat_problem


# -------------------------------------------------------------------- build

def build(root="."):
    """``(payload, problems)``: what ``data/stategov.js`` holds, and every
    disagreement between the sources."""
    from . import (ballot2026, courts, executives, legislative_terms, officers, statelegs,
                   statewide, terms_begin)
    unfit = terms_begin.problems()
    if unfit:
        raise StateGovError("kyc/terms_begin.py: " + "; ".join(unfit))
    # The legislative chambers' days, and a person's word that a roster has
    # caught up with one (rule 106): a table or an entry that breaks its own
    # rules stops the build.
    unfit = legislative_terms.problems() + legislative_terms.current_problems()
    if unfit:
        raise StateGovError("kyc/legislative_terms.py: " + "; ".join(unfit))
    exec_cache, leg_cache, ncsl, officer_cache = (
        executives.load_cache(root), statelegs.load_cache(root), load_ncsl(root),
        officers.load_cache(root))
    # The statewide candidates are a hand-edited cache: one that breaks its
    # rules stops the build, as a hand-read court roster does (rule 91).
    lists = statewide.load(root)
    if lists is None:
        raise StateGovError(f"no {statewide.CACHE_PATH}")
    unfit = statewide.problems(lists)
    if unfit:
        raise StateGovError(f"{statewide.CACHE_PATH}: " + "; ".join(unfit))
    # The candidates' photographs (kyc/statewide_photos.py): optional, but a
    # cached one without what ties it to the person stops the build (rule 87).
    from . import statewide_photos
    photo_cache = statewide_photos.load_cache(root) or {}
    unfit = statewide_photos.problems(photo_cache)
    if unfit:
        raise StateGovError(f"{statewide_photos.CACHE_PATH}: " + "; ".join(unfit))
    # And the election offices' own guides' photographs, hosted here
    # unmodified, for a candidate no other route pictures (kyc/guide_photos.py).
    from . import guide_photos, history, photocopies
    guide_cache = guide_photos.load_cache(root)
    copies_manifest = photocopies.load(root)
    # The offices held (kyc/history.py): optional; a state whose governor
    # or candidates it does not hold shows "No linked record" (rule 19).
    history_cache = history.load_cache(root)
    # Whether a seat in Congress is current is the membership snapshot's to
    # say, as on a member's profile (history.attach).
    from . import legislators
    snapshot = legislators.load_snapshot(root)
    as_of, sitting = history.membership(snapshot)
    # The two tests of the phase every page written from the build uses
    # (rule 96): the results read after Election Day (share.post_election),
    # and the Congress the cycle elects sitting (cycle.phase).
    from . import cycle, results, share
    after = bool(share.post_election({"election": {
        "resultsAsOf": (results.load_cache(root) or {}).get("asOf")}}))
    try:
        record = bool(snapshot) and cycle.phase(snapshot) == "record"
    except cycle.CycleError:
        record = False
    candidates_heavy = 0
    # Who was elected governor, as the results this site reads have called
    # it and its check confirms (rule 107): optional, a race it does not
    # hold reads "unread" (rule 19).
    from . import governor_results
    gov_cache = governor_results.load_cache(root)
    gov_people = governor_results.list_people(root)
    # The photographs a person chose that another route stands ahead of
    # (statewide_photos.attach): their entries stand for nothing.
    shadowed = []
    for cache, path, command in ((exec_cache, executives.CACHE_PATH, "executives"),
                                 (leg_cache, statelegs.CACHE_PATH, "statelegs"),
                                 (ncsl, NCSL_CACHE, "executives"),
                                 (officer_cache, officers.CACHE_PATH, "officers")):
        if not cache:
            raise StateGovError(f"no {path}; run '{command}'")
    governors = exec_cache["governors"]
    legislators = leg_cache["states"]
    problems = []
    # NCSL's table re-dated after the election, kept apart (hold_post_election):
    # said by every build until a person adopts it.
    later = ncsl.get("postElection")
    if later:
        problems.append(f"NCSL's table of {later.get('updated') or 'no stated day'}, read after the "
                        f"election, is kept apart ({NCSL_CACHE}'s postElection): the legislature and "
                        f"trifecta views compare the sitting members with its table of "
                        f"{ncsl.get('updated')}. Adopt it by hand once it is seen to count the "
                        f"members who sit, its chambers' new terms begun (rule 54)")
    disputes = officers.overlaps(officer_cache["sos"], officer_cache["lt"])
    # The courts' cache is optional: a state whose court was never read
    # simply has no court block, rather than the build failing.
    court_cache = courts.load_cache(root)
    for code, office, theirs, ours in disputes:
        problems.append(f"{code}: NASS lists {theirs} as {office}, NLGA {ours}; neither is shown")
    problems.extend(officers.ag_problems(officer_cache.get("ag", {})))
    problems.extend(officers.bio_page_problems(officer_cache.get("ag", {})))
    # A photograph the office offers only above the caps is kept, heavy
    # (rule 87; the owner's decision of 2026-10-25): shown where nothing
    # lighter ties to the person, the association's card first where there
    # is one (officer_photos). The build says how many.
    heavy = sorted(c for c, row in officer_cache.get("ag", {}).items()
                   if (row.get("photoHeavy") or [{}])[0].get("kept"))
    if heavy:
        problems.append(f"{len(heavy)} attorneys general's own office photographs are offered "
                        f"only above the caps ({', '.join(heavy)}); the association's card "
                        "goes first where one is recorded, else the office's is shown heavy")
    # A roster typed in from a court's page is held to what a read one is
    # (courts.read_court refuses it): one that does not fit its court stops
    # the build. Age is a warning: a person must read the page again.
    unfit = courts.curated_errors()
    if unfit:
        raise StateGovError("overrides.COURT_ROSTERS: " + "; ".join(unfit))
    # The District's and the territories' own highest courts: each with its
    # name, its words and whose words give its seats, or the build stops.
    unfit = courts.own_court_problems()
    if unfit:
        raise StateGovError("courts.OWN_COURTS: " + "; ".join(unfit))
    problems.extend(courts.curated_stale())
    problems.extend(courts.stale(court_cache))
    # An officer confirmed from the office's page read by hand is held to
    # what a read page is (officers.names_holder): an entry that could not
    # confirm anyone stops the build; its age is a warning.
    unfit = officers.by_hand_errors()
    if unfit:
        raise StateGovError("overrides.OFFICERS_READ_BY_HAND: " + "; ".join(unfit))
    problems.extend(officers.by_hand_stale())
    def ballot_record(code, entry):
        """Which of these offices and seats are elected on November 3, and
        for each office on it, who the election office lists as its
        candidates and whether its holder is among them - or, said in
        words, that nothing here checked. *entry*: what the rosters hold
        for *code* (its governor and officers; nothing for the District)."""
        nonlocal candidates_heavy
        record = ballot2026.for_state(code)
        for key, item in record["offices"].items():
            if not item["up"]:
                continue
            holder = entry["governor"] if key == "governor" else entry.get(key) or {}
            listed = statewide.office(lists, code, key)
            status, problem = holder_line(code, key, holder.get("name"), holder.get("terms"),
                                          listed, after)
            if problem:
                problems.append(problem)
            if status:
                item["holderStatus"] = status
            # The day the term this election chooses begins, from the
            # state's own law (kyc/terms_begin.py), and the holder who
            # will not hold it past then: once it has begun, on the
            # reader's day, the page says so in place of "In office
            # since" (the January sweep, state-exec-past-inauguration).
            term = terms_begin.for_page(code, key)
            if term:
                item["termBegins"] = term
            leaving = terms_begin.outgoing(
                key, holder, status, (exec_cache if key == "governor"
                                      else officer_cache).get("fetched", "")[:10])
            if leaving:
                item["outgoing"] = leaving
            if listed:
                item["candidates"] = statewide.for_page(
                    code, listed, status.get("name") if status and status["why"] == "listed"
                    else None)
                candidates_heavy += statewide_photos.attach(
                    code, key, item["candidates"]["candidates"], listed, holder, status,
                    photo_cache, guide_cache, copies_manifest, legislators=leg_cache,
                    shadowed=shadowed)
        return record

    states = {}
    for code in sorted(governors):
        entry = {"governor": _governor(dict(governors[code], state=code), problems)}
        if code not in STATES:
            # A territory: the page calls it one, and says its legislature
            # and its other courts are not covered rather than leaving them
            # out silently; its own highest court is courts.own_court's.
            entry["territory"] = True
        entry.update(officers.for_state(code, officer_cache, disputes))
        problems.extend(office_links(code, entry))
        problems.extend(officer_photos(code, entry))
        entry.update(courts.for_state(code, court_cache))
        # Its federal courts: the district courts in it and its court of
        # appeals (kyc/federal_courts.py), each linked to its own page.
        from .federal_courts import federal_for_state
        if federal_for_state(code):
            entry["federalCourts"] = federal_for_state(code)
        if code in ballot2026.STATES or code in ballot2026.TERRITORIES:
            entry["ballot2026"] = ballot_record(code, entry)
        # The offices held, articles and the agreed date of birth for the
        # governor's overlay and the candidates' (rule 91, rule 69).
        attach_history(code, entry, governors[code], history_cache, photo_cache, problems,
                       as_of, sitting, record)
        # Who was elected governor, as far as this site has checked it
        # (rule 107): from data/governor_results.json alone.
        item = ((entry.get("ballot2026") or {}).get("offices") or {}).get("governor")
        result, unfit = governor_result(code, item, gov_cache, gov_people)
        problems.extend(unfit)
        if result is not None:
            item["result"] = result
        if code in STATES:
            entry.update(_legislature(code, legislators.get(code, []), ncsl["states"].get(code),
                                      entry["governor"]["partyKey"], problems,
                                      leg_cache.get("fetched", "")[:10]))
            theirs = (ncsl["states"].get(code) or {}).get("governor", "")
            if theirs and theirs != entry["governor"]["partyKey"]:
                problems.append(f"{code}: the NGA lists a {entry['governor']['party']} governor; "
                                f"NCSL's table ({ncsl['updated']}) says {theirs}")
        states[code] = entry
    missing = [c for c in STATES if c not in states]
    if missing:
        problems.append(f"no governor for {', '.join(missing)}")
    # The District of Columbia elects a mayor, not a governor, so it has no
    # entry among the states, every one of which holds a governor (their
    # count, their cards and overlays, and the places a page offers a
    # governor for, emit.stategov_state_payload's `governed`); but its own
    # law elects an office of the four, its attorney general, and the Board
    # of Elections lists the candidates (ballot2026.DISTRICT). No roster read
    # here names its holder, so the record holds the office and its list.
    # Its own highest court, the District of Columbia Court of Appeals, is
    # read as a state's is (courts.OWN_COURTS, rule 57).
    # The federal courts for it are listed after it, as a state's are: the
    # U.S. Court of Appeals for the D.C. Circuit is another court.
    from .federal_courts import federal_for_state
    district = {code: {"district": True, "ballot2026": ballot_record(code, {}),
                       **courts.for_state(code, court_cache),
                       **({"federalCourts": federal_for_state(code)}
                          if federal_for_state(code) else {})}
                for code in sorted(ballot2026.DISTRICT)}
    problems.extend(unpictured(states))
    if candidates_heavy:
        # Shown all the same (rule 87; the owner's decision of 2026-10-25).
        problems.append(f"{candidates_heavy} statewide candidates' photographs shown at full "
                        "size: their source offers them only above the caps")
    problems.extend(statewide_photos.withheld(photo_cache))
    problems.extend(statewide_photos.stale_looks(photo_cache))
    # validate names the entries the cache or the lists leave standing for
    # nothing (stale-statewide-photo-override); the build, those a route
    # applied here stands ahead of.
    problems.extend(f"overrides.STATEWIDE_PHOTOS {line} stands ahead of it; remove the entry"
                    for line in sorted(shadowed))
    problems.extend(court_photo_problems(court_cache))
    problems.extend(stale_name_forms(states))
    payload = {
        "states": states,
        "district": district,
        "sources": {
            "nga": [executives.SOURCE, executives.ROSTER_URL, exec_cache.get("fetched", "")[:10]],
            "openstates": [statelegs.SOURCE, "https://openstates.org/",
                           leg_cache.get("fetched", "")[:10]],
            "ncsl": [NCSL_SOURCE, NCSL_URL, ncsl.get("updated", "")],
            "nass": ["National Association of Secretaries of State, membership roster",
                     officers.NASS_URL, officer_cache.get("fetched", "")[:10]],
            "nlga": ["National Lieutenant Governors Association, members", officers.NLGA_URL,
                     officer_cache.get("fetched", "")[:10]],
            "raga": ["Republican Attorneys General Association, members", officers.RAGA_URL,
                     officer_cache.get("fetched", "")[:10]],
            "daga": ["Democratic Attorneys General Association, members", officers.DAGA_URL,
                     officer_cache.get("fetched", "")[:10]],
            # Each state's own record, linked per office and chamber.
            "ballot2026": ["Each state's constitution, statutes and election office",
                           "", ballot2026.REVIEWED],
        },
    }
    # The headshots and officers' photographs, as the smaller copies this
    # site made of the heavy ones (rule 101).
    from . import photocopies
    photocopies.apply_stategov(payload, photocopies.load(root))
    return payload, problems


def filled_where_vacant(code, which, ours, theirs):
    """Open States names more members for a chamber than NCSL counts seated:
    someone listed may have left. Only *which party holds* the chamber is
    compared on the page; the seat counts are Open States', so this is
    reported for a person to check against the chamber's own roster - never
    changed on NCSL's word alone, since NCSL can lag a special election too.
    A seat Open States lists nobody for and NCSL fills is the opposite lag,
    and is already said on the page ("nobody listed")."""
    seated = theirs.get("D", 0) + theirs.get("R", 0) + theirs.get("other", 0)
    if ours["listed"] > seated and theirs.get("vacant"):
        return [f"{code} {which}: Open States lists {ours['listed']} members, NCSL {seated} with "
                f"{theirs['vacant']} vacant; check the chamber's own roster for a member who has left"]
    return []


def legislative_term(code, which, roster_read):
    """What the page needs to say, on the reader's day, that a chamber's new
    term has begun while the roster may still list members whose terms ended
    then (rule 106): its seats on the 2026 ballot (``upSeats``), the day the
    term of the members elected on November 3 began (``termBegins``, from
    kyc/legislative_terms.py) and whether the roster, read on *roster_read*,
    may be behind it (``rosterBehind``: until a person records it caught
    up); for a gap, ``termUnknown`` (the provision to read, where the gap
    names one). ``{}`` for a chamber not on that ballot."""
    from . import ballot2026, legislative_terms
    from .legislature import special_numbers
    entry = (ballot2026.STATES.get(code) or {}).get(which)
    if not entry or not entry[2]:
        return {}
    out = {"upSeats": entry[2]}
    # Seats on that ballot for the rest of a term, beside the regular ones:
    # Hawaii's Senate had 13 regular seats and a special in district 19 (the
    # review of the branch, 2026-11-27), and "13 of its 25 seats" left the
    # special out while its district said a special election was there.
    specials = len(special_numbers(code, which))
    if specials:
        out["specialSeats"] = specials
    term = legislative_terms.for_page(code, which)
    if term:
        out["termBegins"] = term
        out["rosterBehind"] = legislative_terms.roster_behind(code, which, term, roster_read)
    else:
        # A gap: the page says, after the election, that this site has not
        # read the day, so it cannot say whether the roster is behind (rule
        # 19), linking the provision a person should read where there is one.
        gap = legislative_terms.gap_for(code, which)
        if gap:
            out["termUnknown"] = {"source": gap["source"]} if gap["source"] else {}
    return out


def _legislature(code, records, theirs, governor_key, problems, roster_read=""):
    upper_seats, lower_seats = SEATS[code]
    out = {"upper": dict(chamber(records, "upper", upper_seats),
                         title="Legislature" if code == "NE" else "Senate",
                         **legislative_term(code, "upper", roster_read))}
    if lower_seats:
        out["lower"] = dict(chamber(records, "lower", lower_seats),
                            title=LOWER_CHAMBER.get(code, "House of Representatives"),
                            **legislative_term(code, "lower", roster_read))
    if code == "NE":
        out["legislature"] = "nonpartisan"
        out["trifecta"] = "nonpartisan"
        return out
    disputed = False
    for which in ("upper", "lower"):
        if not theirs:
            continue
        problems.extend(filled_where_vacant(code, which, out[which], theirs[which]))
        ncsl = majority(theirs[which], theirs[which]["seats"] or out[which]["seats"])
        if ncsl != out[which]["majority"]:
            disputed = True
            out[which]["ncsl"] = ncsl or "none"
            problems.append(f"{code} {which}: Open States gives "
                            f"{out[which]['majority'] or 'no majority'}, NCSL "
                            f"{ncsl or 'no majority'}")
    upper, lower = out["upper"]["majority"], out["lower"]["majority"]
    holds, why = coalition_holds(code, records, out) if code in COALITIONS else (False, "")
    if why:
        problems.append(f"{code}: coalition note not shown: {why}")
    if disputed:
        out["legislature"] = out["trifecta"] = "disputed"
    elif holds:
        out["legislature"] = "coalition"
        out["trifecta"] = "divided"
        out["note"] = COALITIONS[code]["text"]
        out["noteSource"] = COALITIONS[code]["source"]
    elif upper and upper == lower:
        out["legislature"] = upper
        out["trifecta"] = upper if governor_key == upper else "divided"
    else:
        out["legislature"] = "split"
        out["trifecta"] = "divided"
    return out


def stats(payload):
    states = [s for c, s in payload["states"].items() if c in STATES]
    count = {}
    for s in states:
        count[s["trifecta"]] = count.get(s["trifecta"], 0) + 1
    return {"governors": len(payload["states"]), "trifectas": count}
