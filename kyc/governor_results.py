"""Who was elected governor on November 3, 2026, as far as the results this
site reads have called it (rule 107).

From the day after Election Day the state pages, the map and the share pages
said only that "this site names no state winner", over 39 races whose results
were published. This module reads each race's result, and no page shows it
yet: phase 1a is the reader and its cache, ``data/governor_results.json``;
the words and the map come after it, from this cache alone.

It is an adapter onto the Congress reader, never a second one (rule 12):
:func:`results.read_race` reads each race, under the rule that elects the
office (``kyc/election_law.py``, keyed on the state and "G"), with every gate
of rule 63 as it stands - a mark or an infobox's declaration stands only on a
list's name, where the counts lead, not ongoing, at enough reporting, and a
lead under ``results.CLOSE_MARGIN`` only beside the infobox's declaration;
a refused mark keeps the last read; a renamed row is read as rule 63 reads
one. What this module adds is what a race for governor needs before that
reader can be asked:

- **The people are the election office's list** (``data/statewide_candidates.json``,
  through ``odds.governor_races``, rule 91), never a profile and never a name
  the page alone gives. Each list candidate is a "filing" of its own id,
  ``G-<ST>-2026:<n>``.
- **Tickets.** Nineteen tables write a ticket ``{{ubl|[[Nominee]]|[[Running
  mate]]}}``, which the Congress reader reads as nobody, and three more
  ``[[Nominee]]<br>[[Running mate]]``, which it reads as one run-together
  name. :func:`ticket_parts` splits ``{{ubl}}``, ``{{unbulleted list}}``,
  ``{{plainlist}}`` and ``<br>`` at depth zero. A row is a list's ticket only
  where its nominee fits that ticket's nominee *and* its running mate fits
  that same ticket's running mate (:func:`match_ticket`): a running mate alone
  names nobody, and a nominee's part that fits any ticket's running mate - the
  Northern Mariana Islands' "Edith DeLeon Guerrero", Camacho's running mate,
  fits Ralph Deleon Guerrero Torres by the Congress reader's own test (the
  critique's H3) - holds the race. A row the list's names fit only loosely
  holds it too, unless its running mate ties it and it leads nothing. Each row
  the list's ticket fits is written back under the list's own name before the
  Congress reader reads the section, so nothing it decides rests on a name
  this module did not tie.
- **A table read in part concludes nothing** (the critique's M9): where a
  November table's rows with a count outnumber the rows read, someone on the
  ballot was dropped, and the race is held.
- **A table whose printed shares disagree with its own counts** by more than
  :data:`SHARE_TOLERANCE` points concludes nothing: New Hampshire's (rev.
  1385988826, 2026-11-16) put 632,398 on its write-in line, the named rows'
  very sum, and every share and margin read from it was halved.
- **A majority law** (Georgia, Guam, the Virgin Islands, the Northern Mariana
  Islands, Vermont; Alaska's first choices) calls nobody on an infobox alone
  (the critique's H1: a majority is of every vote a table counts, and an
  infobox prints no such base), and calls a winner, or sends two to a runoff,
  only where the share is at least ``CLOSE_MARGIN`` from half of every vote
  the table counts (M6), and where that table counts every vote: a count for
  everyone the list prints, and a total or write-in line for the votes none
  of them holds (:func:`_every_vote_table`). A runoff is the law's: the two highest in a runoff
  table that follows from the counts (rule 63's ``_runoff_stands``), never
  inferred from a first round on the page.
- **The Northern Mariana Islands are decided by the Commonwealth Election
  Commission's own results page alone** (H2), read as this project
  (``kyc/agent.py``): a round its page calls unofficial, or still counting,
  concludes nothing, and the Wikipedia table (93% reporting when the critique
  read it) is never taken.

What is shown is the verdict the check records, found on today's list by
its names, once a read of the page has confirmed it (:func:`conclude`): a
read that decides nothing, the same, or only the runoff a checked December
winner was between keeps the last confirmation (rule 8), said kept and from
which day; one that decides anything else is held, neither shown, until a
read decides the same again (rule 64's way). A verdict is never rebuilt from
names an earlier record stored. A race whose
call, or runoff, this site has not checked against the jurisdiction's own
results is never written with it: the check is recorded in
``overrides.GOVERNOR_CALLS_CHECKED`` (the day, who checked it - this
project's reader, an agent, unless a person's name is given - and each
report it was checked against, of what kind, in its own words), and until
then the race is held "not checked". A compilation's table or a news report
is a lead (rules 50 and 102), never the check. The refresh publishes without
a person; a call not compared with the office's own count waits for one. A
record's ``status`` says only what its result does (:func:`status_of`): a
held or uncalled record carries none, and a row's ``marked`` is the page's
mark, never a verdict.

Standard library only.
"""

import datetime
import html
import json
import os
import re
import urllib.request

from . import election_law, odds, results, statewide

CACHE_PATH = os.path.join("candidate_profiles_site", "data", "governor_results.json")
OFFICE = "G"
CYCLE = results.CYCLE

# Points: a share the table prints may differ from its count over the table's
# own total by rounding (two decimals print within 0.005), never by this much.
SHARE_TOLERANCE = 0.1

# The pace and budget of a read (rule 78's way): Wikimedia is asked one page
# at a time, as the Congress reader asks it.
WIKI_GAP = 2.2

CNMI_RESULTS = "https://www.votecnmi.gov.mp/general-election-2026.php"
CNMI_BY = "Commonwealth Election Commission"

HELD, CALLED, UNCALLED, RUNOFF = "held", "called", "uncalled", "runoff"



class GovernorResultsError(RuntimeError):
    """A table of this module's that breaks its own rules: the build's error."""


# ------------------------------------------------------------------- people

def list_people(root="."):
    """``{race id: [person]}``: each race's election office's list (rule 91),
    one person per ticket, as ``odds.governor_races`` reads it (rule 12):
    ``{"id", "name" (the list's name, first name first), "key" (the same as
    the Congress reader writes and reads it), "mate", "forms" (an evidenced
    short form of the nominee's name, ``STATEWIDE_NAME_FORMS``), "party",
    "writeIn"}``."""
    _races, people = odds.governor_races(root)
    out = {}
    for rid, rows in people.items():
        listed = []
        for n, row in enumerate(rows, start=1):
            mate = row.get("runningMate")
            forms = [a for a in row.get("aliases") or () if a != mate]
            listed.append({"id": f"{rid}:{n}", "name": row["name"], "key": _key(row["name"]),
                           "mate": mate, "forms": forms, "party": row.get("party"),
                           "writeIn": bool(row.get("writeIn"))})
        out[rid] = listed
    return out


def _key(name):
    """A list's name as the Congress reader reads it back unchanged
    (``results.clean_name`` drops brackets and bold or italic quotes)."""
    text = re.sub(r"\([^()]*\)", " ", str(name or ""))
    text = text.replace("''", "")
    return " ".join(text.split())


def code_of(rid):
    return rid[len(odds.GOVERNOR_PREFIX):-5]


# ------------------------------------------------------------------ matching

_QUOTED = re.compile(r"[\"“‘']([^\"”’']+)[\"”’']")


def _nicknames(listed):
    """The words a list's name gives in quotes: 'Adlah "Foncie" Donastorg'."""
    return [w for q in _QUOTED.findall(listed or "") for w in results._tokens(q)]


def fits(page, listed):
    """Whether a page's *page* name is the list's *listed* name, strictly:
    the same words; or the same surname (one word, or two run together:
    "Black Wolf") with the page's first given name the list's first given
    name, one of its quoted names, or its second where the first is an
    initial (``results._given_fits``: a nickname or a shortening). A given
    name never fits a word of the other name's surname, as the Congress
    reader's looser test lets it (the critique's H3: "Edith DeLeon Guerrero"
    is no Ralph Deleon Guerrero Torres)."""
    if not page or not listed:
        return False
    if results._words(page) == results._words(listed):
        return True
    mine, theirs = results._tokens(page), results._tokens(listed)
    if len(mine) < 2 or len(theirs) < 2:
        return False
    quoted = _nicknames(listed)
    for surname, given in results._surname_forms(mine):
        for other, other_given in results._surname_forms(theirs):
            if surname != other or not given or not other_given:
                continue
            allowed = [other_given[0]] + quoted
            if len(other_given[0]) == 1 and len(other_given) > 1:
                allowed.append(other_given[1])
            if any(results._given_fits(given[0], a) for a in allowed if a):
                return True
    return False


def _loosely(page, listed):
    """The Congress reader's own looser test (``results._one_person``): a
    spelling a letter apart, a name nested in another; or the same surname
    under a first given name a letter apart ("Erik Mulder", "Eric Mulder")."""
    if not (page and listed):
        return False
    if results._one_person(page, listed):
        return True
    mine, theirs = results._tokens(page), results._tokens(listed)
    if len(mine) < 2 or len(theirs) < 2:
        return False
    if mine[-1] == theirs[-1]:
        return results._one_edit(mine[0], theirs[0])
    # The same first given name over a surname a letter apart ("Gustav
    # Jame", "Gustav James", the Virgin Islands' table of 2026-11-27).
    return (results._given_fits(mine[0], theirs[0]) and min(len(mine[-1]), len(theirs[-1])) >= 4
            and results._one_edit(mine[-1], theirs[-1]))


def _fits_person(name, person):
    return fits(name, person["name"]) or any(fits(name, f) for f in person["forms"])


def list_problems(people):
    """Why a list's own names cannot be told apart by :func:`fits` (rule 25's
    look-alikes, a race's own): a nominee's name that fits another ticket's
    nominee or running mate. Any such pair holds the race: the reader could
    not say which of them a row names."""
    out = []
    for person in people:
        for other in people:
            if other is person:
                continue
            for name in [other["name"]] + ([other["mate"]] if other.get("mate") else []):
                if fits(person["name"], name) or fits(name, person["name"]):
                    out.append(f"the list's {person['name']!r} and {name!r} fit each other")
    return sorted(set(out))


class Hold(Exception):
    """A row this module cannot tie to the list, and must not leave to a
    looser test: the race concludes nothing."""


def match_ticket(nominee, mate, people, leads=False):
    """The list's person a row is, or None for a stranger the list's names do
    not fit even loosely (a vandal's name, which the Congress reader then
    refuses: rule 63). Raises :class:`Hold` where the row may be someone on
    the list but is not tied to them: it fits two, fits a running mate, gives
    a running mate that is not that ticket's, or fits only loosely. A loose
    fit stands only for a row that leads nothing (*leads*) and whose running
    mate is that very ticket's: the Virgin Islands' "Gustav Jame" beside
    "Randolph Bennett"."""
    mates = [p for p in people if p.get("mate")
             and (fits(nominee, p["mate"]) or _loosely(nominee, p["mate"]))]
    if mates:
        raise Hold(f"the row's nominee {nominee!r} fits {mates[0]['mate']!r}, "
                   f"{mates[0]['name']}'s running mate on the list: a running mate names nobody")
    strict = [p for p in people if _fits_person(nominee, p)]
    if len(strict) > 1:
        raise Hold(f"the row's nominee {nominee!r} fits {len(strict)} of the list's names")
    person = strict[0] if strict else None
    loose = [p for p in people if p not in strict
             and (_loosely(nominee, p["name"]) or any(_loosely(nominee, f) for f in p["forms"]))]
    if person is None and loose:
        theirs = loose[0]
        if (len(loose) == 1 and mate and theirs.get("mate") and fits(mate, theirs["mate"])
                and not leads):
            person = theirs
        else:
            raise Hold(f"the row's nominee {nominee!r} fits {theirs['name']!r} on the list only "
                       "loosely" + (", and the row leads" if leads else ""))
    if person is None:
        tied = [p for p in people if p.get("mate") and mate and fits(mate, p["mate"])]
        if tied:
            raise Hold(f"the row's running mate {mate!r} is {tied[0]['name']}'s, and its nominee "
                       f"{nominee!r} is not")
        return None
    if mate:
        if not person.get("mate"):
            raise Hold(f"the row gives {person['name']} a running mate, {mate!r}, the list "
                       "does not print")
        if not fits(mate, person["mate"]):
            raise Hold(f"the row's running mate {mate!r} is not {person['name']}'s on the list "
                       f"({person['mate']})")
    return person


# ------------------------------------------------------------------- tickets

_TICKET_LISTS = ("ubl", "unbulleted list", "unbulleted", "ublist")
_PLAIN_LISTS = ("plainlist", "plain list")
_BR = re.compile(r"<br\s*/?\s*>", re.I)


def _split_depth_zero(text, at):
    """*text* split at each match of the pattern *at* outside ``[[...]]`` and
    ``{{...}}`` (rule 31's way)."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        two = text[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1
            i += 2
            continue
        if two in ("]]", "}}"):
            depth = max(depth - 1, 0)
            i += 2
            continue
        if depth == 0:
            match = at.match(text, i)
            if match:
                parts.append(text[start:i])
                i = start = match.end()
                continue
        i += 1
    parts.append(text[start:])
    return parts


def ticket_parts(raw):
    """A results cell's parts, in order: ``{{ubl|[[A]]|[[B]]}}``,
    ``{{unbulleted list|...}}``, ``{{plainlist|* [[A]] * [[B]]}}`` and
    ``[[A]]<br>[[B]]``, split at depth zero; anything else is one part. The
    first part is a ticket's nominee and the second its running mate; an
    empty part (a ``<br>`` before a note in ``<small>``) is dropped by the
    caller once cleaned."""
    text = (raw or "").strip()
    if text.startswith("{{"):
        body = results.template_body(text, 0)
        whole = text[:len(body) + 4] == "{{" + body + "}}" and len(body) + 4 == len(text)
        parts = list(results.template_fields_positional(body))
        head = parts[0].strip().lower() if parts else ""
        if whole and head in _TICKET_LISTS:
            return [p for p in parts[1:] if not re.match(r"^\s*[a-z_]+\s*=", p)]
        if whole and head in _PLAIN_LISTS:
            inner = "|".join(p for p in parts[1:] if not re.match(r"^\s*[a-z_]+\s*=", p))
            return [line.strip().lstrip("*").strip() for line in inner.splitlines()
                    if line.strip().startswith("*")]
    return _split_depth_zero(text, _BR)


# ----------------------------------------------------------------- the page

_HEADING2 = re.compile(r"^==(?!=)\s*(.*?)\s*==\s*$", re.M)
_GOVERNOR_TITLE = re.compile(r"\bgubernatorial\b|\bgovernor\b", re.I)
# Another office's race, whatever else the title says: "2026 Vermont
# lieutenant gubernatorial election" holds the word this race's tables do,
# and its mark read as a second one (its fourth review).
_OTHER_OFFICE = re.compile(
    r"\blieutenant\b|\bsenat\w*|\bhouse\b|\bcongress\w*|\battorney\b|\bsecretary\b|"
    r"\btreasurer\b|\bauditor\b|\bcomptroller\b|\bcommissioner\b|\bmayor\w*|"
    r"\bdistrict\b|\bassembly\b|\blegislat\w*", re.I)


def general_section(text):
    """``(infobox, boxes, prose)`` of a race's own article: its infobox's
    text, the text of each table titled as this cycle's general election
    (``results._stage``), and the prose of the top-level section that holds
    the first of them, with every table in it left out. A primary's tables
    are not read: the ballot is the office's list, and its losers' names are
    no one this race needs."""
    text = text or ""
    infobox = ""
    found = results._INFOBOX.search(text)
    if found:
        infobox = "{{" + results.template_body(text, found.start()) + "}}"
    boxes, first = [], None
    for match in results._BOX.finditer(text):
        title = results._clean_title(match.group(1).strip())
        # A table titled as another race is that race's: on election night
        # Alaska's article held "2026 Alaska's at-large congressional
        # district election" where its own table was to go (rev. 1383728713).
        stage = results._stage(title)
        # The November table, and a general runoff's (a runoff table naming
        # no party: Georgia's December round, rule 63's way).
        november = stage == "general" or (stage == "runoff" and results._unpartisan_runoff(title))
        # A November table names the race; a general runoff's may be titled
        # by itself alone ("Runoff results", rule 63's shape of Georgia's
        # December table), which the race's own article holds for no other
        # office. Never another office's table.
        ours = _GOVERNOR_TITLE.search(title) or (stage == "runoff" and results._unpartisan_runoff(title))
        if november and ours and not _OTHER_OFFICE.search(title):
            boxes.append(match.group(0))
            first = match.start() if first is None else first
    prose = ""
    if first is not None:
        heads = [m.start() for m in _HEADING2.finditer(text)]
        start = max([h for h in heads if h <= first] or [0])
        end = min([h for h in heads if h > first] or [len(text)])
        prose = results._BOX.sub("", text[start:end])
    return infobox, boxes, prose


def _rewrite_fields(body, change):
    """*body* (a template's text after its name) with each ``|name = value``
    part *change*(name, value) returns a new value for replaced, its order
    and every other part kept."""
    parts = list(results.template_fields_positional(body))
    out = []
    for part in parts:
        name, eq, value = part.partition("=")
        if eq and name.strip():
            new = change(name.strip().lower(), value)
            if new is not None:
                lead = value[:len(value) - len(value.lstrip())]
                tail = value[len(value.rstrip()):]
                part = f"{name}={lead}{new}{tail}"
        out.append(part)
    return "|".join(out)


def _written(person, raw_nominee, raw):
    """The cell a row the list's ticket fits is written back as: the list's
    name, the article the page links for the nominee, and the page's own
    "(withdrawn)" or "(write-in)" of the nominee's part."""
    return _cell(person["key"], raw_nominee, raw)


def _stranger(raw_nominee, raw):
    """The cell of a row the list's names do not fit even loosely: its
    nominee's part alone, as the page writes it, so the Congress reader reads
    the name (and refuses a mark on it, rule 63) rather than nobody."""
    return _cell(results.clean_name(raw_nominee), raw_nominee, raw)


def _cell(name, raw_nominee, raw):
    target = results.link_target(raw_nominee)
    cell = f"[[{target}|{name}]]" if target else name
    if results._is_withdrawn(raw_nominee):
        cell += " (withdrawn)"
    if results._WRITE_IN_ROW.search(raw or ""):
        cell += " (write-in)"
    return cell


def _percent(value):
    text = re.sub(r"<ref.*", "", value or "", flags=re.S)
    text = re.sub(r"\{\{\s*formatnum\s*:\s*|\}\}|'|%", "", text).strip()
    try:
        return float(text)
    except ValueError:
        return None


def _title_of(box):
    head = results._BOX.match(box or "")
    return results._clean_title(head.group(1).strip()) if head else ""


def _stage_of(box):
    return results._stage(_title_of(box))


def read_rows(box, people):
    """``(box, rows, holds)``: one November table with each row the list's
    ticket fits written under the list's name, the rows as read, and why the
    race must conclude nothing, if anything here says so."""
    holds, rows = [], []
    raws = []
    for row in results._ROW.finditer(box):
        fields = results.template_fields(row.group("body"))
        raws.append((row, fields))
    counted = [results._count(f.get("votes")) for _r, f in raws]
    top = max([c for c in counted if c] or [0])

    def rewrite(row, fields, count):
        raw = fields.get("candidate", "")
        parts = [p for p in ticket_parts(raw) if results.clean_name(p)]
        if not parts:
            return None, None
        nominee_raw = parts[0]
        nominee = results.clean_name(nominee_raw)
        if results._PLACEHOLDER.match(nominee):
            return None, None
        mate = results.clean_name(parts[1]) if len(parts) > 1 else None
        # "marked": the page's own mark ("winning candidate"), as read - the
        # page's word, never this site's verdict, which is the record's
        # result and call alone.
        record = {"name": nominee, "mate": mate, "votes": count,
                  "share": _percent(fields.get("percentage")),
                  "party": results.clean_name(fields.get("party", "")) or None,
                  "marked": row.group("kind").lower().startswith("winning")}
        if (results._WRITE_IN_ROW.search(raw)
                or results._WRITE_IN_LINE.match((fields.get("party") or "").strip())):
            record["writeIn"] = True
        if len(parts) > 2:
            holds.append(f"the row {raw.strip()[:80]!r} gives {len(parts)} names, not a ticket's two")
            return record, None
        leads = record["marked"] or bool(count and count == top)
        try:
            person = match_ticket(nominee, mate, people, leads=leads)
        except Hold as exc:
            holds.append(str(exc))
            return record, None
        if person is None:
            return record, _stranger(nominee_raw, raw)
        record["id"] = person["id"]
        return record, _written(person, nominee_raw, raw)

    out, last = [], 0
    for (row, fields), count in zip(raws, counted):
        record, cell = rewrite(row, fields, count)
        if record:
            rows.append(record)
        out.append(box[last:row.start("body")])
        body = row.group("body")
        if cell is not None:
            body = _rewrite_fields(body, lambda name, value: cell if name == "candidate" else None)
        out.append(body)
        last = row.end("body")
    out.append(box[last:])
    box = "".join(out)
    # A table read in part concludes nothing (M9): a row with a count the
    # reader reads as nobody, that is not a write-in or other line.
    parsed = results.parse_boxes(box)
    named = sum(len(r) for _t, r in parsed)
    with_counts = 0
    for row, fields in ((r, results.template_fields(r.group("body")))
                        for r in results._ROW.finditer(box)):
        name = results.clean_name(fields.get("candidate", ""))
        if results._count(fields.get("votes")) is not None and not (
                name and results._PLACEHOLDER.match(name)):
            with_counts += 1
    if with_counts > named:
        holds.append(f"the table has {with_counts} rows with a count and the reader reads "
                     f"{named}: a row in a shape it does not read")
    holds.extend(share_problems(parsed, rows))
    return box, rows, holds


def share_problems(parsed, rows):
    """Why a November table's printed shares do not follow from its counts
    over every vote it counts once (``boxOnce``), by more than
    :data:`SHARE_TOLERANCE` points; empty where they do, or where it prints
    none."""
    base = next((r["boxOnce"] for _t, table in parsed for r in table if r.get("boxOnce")), None)
    if not base:
        return []
    for row in rows:
        if row.get("votes") is None or row.get("share") is None:
            continue
        own = 100.0 * row["votes"] / base
        if abs(own - row["share"]) > SHARE_TOLERANCE:
            return [f"the table prints {row['share']:g}% for {row['name']} and its counts give "
                    f"{own:.2f}% of the {base:,} votes it counts: its counts do not add up"]
    return []


def read_infobox(infobox, people):
    """``(infobox, holds)``: the infobox with each nominee the list's ticket
    fits, and the declared winner (``after_election``'s first line), written
    under the list's name."""
    if not infobox:
        return infobox, []
    holds = []
    body = infobox[2:-2]
    fields = results.template_fields("|" + body.split("|", 1)[-1])

    def change(name, value):
        if re.match(r"^(?:nominee|candidate)\d+$", name):
            nominee = results.clean_name(value)
            if not nominee or results._PLACEHOLDER.match(nominee):
                return None
            # The infobox gives the running mate a field of its own: the
            # nominee is read as a name alone, and the running mate need
            # only not be another ticket's (a crossed pair), since its
            # spelling decides nothing the table does not ("Mathew Corey"
            # for the list's "Matt Corey", Connecticut, 2026-11-29).
            number = re.sub(r"\D", "", name)
            mate = results.clean_name(fields.get(f"running_mate{number}", "")) or None
            try:
                person = match_ticket(nominee, None, people)
                crossed = [p for p in people if mate and p.get("mate") and p is not person
                           and fits(mate, p["mate"])]
                if person and crossed:
                    raise Hold(f"its running mate {mate!r} for {person['name']} is "
                               f"{crossed[0]['name']}'s on the list")
            except Hold as exc:
                holds.append(f"the infobox: {exc}")
                return None
            return _written(person, value, value) if person else _stranger(value, value)
        if name == "after_election":
            # Its first line is the name; the party is often under it.
            parts = re.split(r"(<br\s*/?>|\n)", value.strip(), maxsplit=1, flags=re.I)
            first, rest = parts[0], "".join(parts[1:])
            declared = results.clean_name(first)
            if not declared or results._PLACEHOLDER.match(declared):
                return None
            strict = [p for p in people if _fits_person(declared, p)]
            if len(strict) == 1 and not any(p.get("mate") and fits(declared, p["mate"])
                                            for p in people):
                return _written(strict[0], first, first) + rest
            return None
        return None

    return "{{" + _rewrite_fields(body, change) + "}}", holds


# ----------------------------------------------------------------- one race

def law_of(code, today):
    """The race's :class:`results.RaceLaw`: the governor's own entry in
    ``kyc/election_law.py``, plurality where there is none."""
    return results.race_law(code, OFFICE, None, today)


def read_page(rid, page, people, today, log=print):
    """Read one race's result from *page* (``results.fetch_revision``'s
    ``{"text", "title", "revid", "timestamp"}``) against *people*, its list.

    ``{"rows", "status", "round", "call", "runoff", "held", "refusedMarks",
    "refusedRows", "refusedNames", "unsettledRows", "renamedRows", "notes"}``:
    ``call`` is the elected person (``{"id", "name", "party", "route",
    "round", "votes", "share", "of"}``, and for a December round's winner
    the two it was between, ``runoffNames``) or None, ``runoff`` the two a
    December round is between, ``held`` why the read concludes nothing where
    it does not, ``round`` the round that decided whoever the status reads as
    elected ("general" or "runoff"), whatever the gates made of it."""
    code = code_of(rid)
    law = law_of(code, today)
    majority = election_law.needs_majority(code, OFFICE)
    infobox, boxes, prose = general_section(page["text"])
    holds, rows, written = list(list_problems(people)), [], []
    # Each November table: its people with a count, its rows with a count
    # that it ties to nobody, whether it counts the votes no printed
    # candidate holds, and its text - what "every vote" is under a majority
    # law, and the one table a November share is then taken from.
    november, notes = [], []
    # A runoff table titled by itself ("Runoff results") is the general
    # runoff only where no governor-titled runoff table is on the page and
    # every row it holds is a ticket on the list: Wikipedia titles a party's
    # June primary runoff the same way, and read as the general one it lost
    # Georgia's November runoff and its December winner (its fifth review).
    titled_runoff = any(_stage_of(box) == "runoff" and _GOVERNOR_TITLE.search(_title_of(box))
                        for box in boxes)
    for box in boxes:
        own_title = _GOVERNOR_TITLE.search(_title_of(box))
        if not own_title and titled_runoff:
            continue
        unrewritten = box
        box, read, why = read_rows(box, people)
        strangers = [r["name"] for r in read if not r.get("id") and not r.get("writeIn")]
        if not own_title and (not read or strangers):
            note = (f"the table titled {_title_of(unrewritten)!r} is not read as the general "
                    "runoff: " + (f"{_listed(strangers)} in it is no ticket on the list"
                                  if strangers else "it names nobody"))
            notes.append(note)
            log(f"    [note] {rid}: {note}")
            continue
        written.append(box)
        rows.extend(read)
        holds.extend(why)
        head = results._BOX.match(box)
        if head and results._stage(results._clean_title(head.group(1).strip())) == "general":
            november.append({
                "ids": {r["id"] for r in read if r.get("id") and r.get("votes") is not None},
                "untied": [r["name"] for r in read if not r.get("id") and r.get("votes") is not None],
                "lines": _counts_other_votes(box, read, people), "box": box,
                "sumTotal": _sum_total(box, read)})
    infobox, why = read_infobox(infobox, people)
    holds.extend(why)
    section = "\n".join([infobox] + written + [prose])
    by_id = {p["id"]: p for p in people}
    filings = [{"candidate_id": p["id"], "name": p["key"]} for p in people]
    aliases = [(p["key"], p["id"]) for p in people]
    from .certified import BALLOT, WRITE_IN
    printed = {"entries": [{"name": p["key"], "kind": WRITE_IN if p["writeIn"] else BALLOT,
                            "party": p.get("party")} for p in people],
               "complete": False}
    race_people = results.RacePeople(filings, aliases=aliases, printed=printed)
    out = {"rows": rows, "status": {}, "round": None, "call": None, "runoff": None,
           "held": None, "notes": notes}
    read = results.read_race(rid, page["title"], section, race_people, law, today,
                             log=log, national=None)
    for key in ("refusedMarks", "refusedRows", "refusedNames", "unsettledRows",
                "renamedRows"):
        out[key] = read.get(key) or []
    race = read.get("race") or {}
    status = dict(race.get("status") or {})
    out["status"] = status
    elected = sorted(cid for cid, st in status.items() if st == results.ELECTED)
    runoff = sorted(cid for cid, st in status.items() if st == results.RUNOFF)
    # The round that decided it: a December runoff's own table where the
    # runoff decided the race (``decidedIn``), else November's.
    decided_in = sorted((race.get("decidedIn") or {}).get("ids") or ())
    late = bool(decided_in)
    out["round"] = ("runoff" if late else "general") if elected else None
    tables = results.parse_boxes("\n".join(written))
    # Under a majority law a November share is of the one table that counts
    # every vote (:func:`_every_vote_table`), and of no other on the page.
    every, short = _every_vote_table(november, people) if majority else (None, None)
    base = results.parse_boxes(every["box"]) if every else tables
    if read.get("refusedMarks") or any(r.get("marked") for r in read.get("refusedRows") or ()):
        holds.append("the page's mark or row was refused (rule 63): "
                     + "; ".join(f"{i['name']}: {i['why']}"
                                 for i in (read.get("refusedMarks") or read.get("refusedRows"))))
    if elected and len(elected) != 1:
        holds.append(f"{len(elected)} people read as elected")
    # November's tables decide a November verdict; a December round's winner
    # stands on the runoff's own table (its fourth review: a whole runoff
    # table was held for a November table missing a row).
    if majority and ((elected and not late) or runoff):
        if short:
            holds.append(f"{law_name(code)} elects by a majority of every vote counted, and {short}")
        elif len(november) > 1:
            # Two November tables that give one person two counts: which is
            # every vote's is the page's to settle, not this reader's.
            for cid in (elected or runoff):
                key = by_id[cid]["key"]
                given = {(_counts(results.parse_boxes(n["box"]), key) or {}).get("votes")
                         for n in november} - {None}
                if len(given) > 1:
                    holds.append(f"the page's November tables give {by_id[cid]['name']} "
                                 f"{_listed(sorted(f'{v:,}' for v in given))} votes: which is "
                                 "of every vote counted is the page's to settle")
    if elected and not holds:
        person = by_id[elected[0]]
        if late:
            ordered = sorted(tables, key=lambda t: results._stage(results._clean_title(t[0]))
                             != "runoff")
            counts = _counts(ordered, person["key"])
        else:
            counts = _counts(base, person["key"])
        if majority and not counts:
            holds.append(f"{law_name(code)} elects by a majority of every vote counted, and "
                         "no November table on the page gives a count: an infobox alone "
                         "never meets it")
        elif majority and counts and counts["share"] - 0.5 < results.CLOSE_MARGIN:
            # A majority by less than CLOSE_MARGIN of every vote, or none: the
            # majority gate's own reading is asked again here, so that no call
            # under a majority law rests on the gates upstream alone (M6).
            holds.append(f"{person['name']}'s {100 * counts['share']:.2f}% of every vote the "
                         f"table counts is not a majority by {100 * results.CLOSE_MARGIN:g} "
                         "points, as the law asks for one")
        if not holds:
            out["call"] = dict({"id": person["id"], "name": person["name"],
                                "party": person.get("party"), "route": read.get("call"),
                                "round": out["round"]}, **(counts or {}))
            if late:
                out["call"]["runoffNames"] = [by_id[cid]["name"] for cid in decided_in
                                              if cid in by_id]
    if runoff and not holds:
        if not majority or len(runoff) != 2:
            holds.append("the page sends a race to a runoff that the law does not hold, or "
                         "not between two")
        else:
            leader = max((_counts(base, by_id[cid]["key"]) or {}).get("share", 1.0)
                         for cid in runoff)
            if leader > 0.5 - results.CLOSE_MARGIN:
                holds.append(f"the leader's {100 * leader:.2f}% of every vote counted is within "
                             f"{100 * results.CLOSE_MARGIN:g} points of a majority: a runoff "
                             "is not sure")
            else:
                out["runoff"] = {"ids": runoff, "names": [by_id[cid]["name"] for cid in runoff],
                                 "date": law.general_runoff}
    marked = [r["name"] for _t, table in tables for r in table
              if r.get("won") and not r.get("withdrawn") and not r.get("refused")]
    declared = _declared(infobox)
    named = marked[0] if marked else declared
    if majority and not elected and not runoff and not holds and named:
        # A mark or a declaration the majority gate would not let stand (rule
        # 63's): say so, and why, rather than read it as a race with no result.
        counts = _counts(base, named)
        how = "page marks" if marked else "page's infobox declares"
        if counts:
            holds.append(f"the {how} {named}, who holds {100 * counts['share']:.2f}% of "
                         f"every vote the November table counts: {law_name(code)} elects by a "
                         "majority of every vote counted"
                         + (", and the General Assembly elects where nobody has one"
                            if election_law.elected_by(code, OFFICE)
                            == election_law.MAJORITY_OR_LEGISLATURE else ""))
        else:
            holds.append(f"the {how} {named}, and {law_name(code)} elects by a majority "
                         "of every vote counted, which no November table on the page shows: an "
                         "infobox alone never meets it")
    if holds:
        out["held"] = "; ".join(dict.fromkeys(holds))
        out["call"] = None
        out["runoff"] = None
    return out


_OTHER_VOTES = re.compile(r"^(write-?ins?|others?|scattering|blank)\b", re.I)


def _counts_other_votes(box, rows, people):
    """Whether a November table counts the votes no printed candidate
    holds: a write-in line that carries a count; a Total whose count is
    more than its named rows'; a row on a write-in or other-votes line
    ("Write-ins", party "Write-in", "(write-in)" in the cell), or the list's
    own write-in's row, that carries a count. A Total that is the named
    rows' sum shows no other vote, so it counts them only where the list
    declares no write-in candidate (Vermont's, the Virgin Islands' and
    Guam's lists this year; Georgia's 2026 list declares seven, so its tables
    need a write-in line): an undeclared write-in's votes a table leaves out
    are the office's count's to show, which the check is made against. A
    line with no count, a blank or "TBD" Total on election night, counts
    nothing."""
    named = sum(r["votes"] for r in rows if r.get("votes") is not None)
    declared = any(p["writeIn"] for p in people)
    for other in results._BOX_COUNTED.finditer(box):
        count = results._count(results.template_fields(other.group("body")).get("votes"))
        if count is None:
            continue
        if (other.group("kind").lower() != "total" or count > named
                or (count == named and not declared)):
            return True
    for row in results._ROW.finditer(box):
        fields = results.template_fields(row.group("body"))
        raw = fields.get("candidate", "")
        name = results.clean_name(raw)
        line = (results._WRITE_IN_LINE.match((fields.get("party") or "").strip())
                or (name and _OTHER_VOTES.match(name)) or results._WRITE_IN_ROW.search(raw))
        if line and results._count(fields.get("votes")) is not None:
            return True
    write_ins = {p["id"] for p in people if p["writeIn"]}
    return any(r.get("id") in write_ins and r.get("votes") is not None for r in rows)


def _sum_total(box, rows):
    """Whether a table's Total carries a count equal to its named rows'."""
    named = sum(r["votes"] for r in rows if r.get("votes") is not None)
    for other in results._BOX_COUNTED.finditer(box):
        if other.group("kind").lower() != "total":
            continue
        count = results._count(results.template_fields(other.group("body")).get("votes"))
        if count is not None and count == named:
            return True
    return False


def _every_vote_table(november, people):
    """``(table, why)``: the first November table that counts every vote -
    a count on a row tied to each candidate the list prints, and a line with
    a count for the votes none of them holds - and None beside why none
    does. Under a majority law a share of fewer rows is a share of less than
    every vote: its review made a page from Vermont's for the test, Phil
    Scott's count lowered to 146,000 and three printed candidates' rows and
    the write-in and total lines taken out, and the reader called him elected
    at 50.76% of what was left, short of half of every vote on that made
    ballot, where the General Assembly would elect. With no table at all
    the infobox-alone hold says why."""
    if not november:
        return None, None
    printed = [p for p in people if not p["writeIn"]]
    for table in november:
        if table["lines"] and all(p["id"] in table["ids"] for p in printed):
            return table, None
    declared = [p["name"] for p in people if p["writeIn"]]
    table = november[0]
    missing = [p["name"] for p in printed if p["id"] not in table["ids"]]
    if missing:
        why = (f"the November table gives no row the reader ties to {_listed(missing)}, whom "
               "the list prints")
        if table["untied"]:
            why += (f" (it holds rows with a count tied to nobody on the list: "
                    f"{_listed(table['untied'])})")
        return None, why + ": its counts cannot be read as every vote"
    if table.get("sumTotal") and declared:
        return None, ("the November table's Total is its named rows' sum, and the list declares "
                      f"write-in candidates ({_listed(declared)}) whose votes no line counts")
    return None, ("the November table gives no total or write-in line with a count: its "
                  "counts are its named rows' alone, not every vote")


def _listed(names):
    """*names* in a sentence: "A", "A and B", "A, B and C"; "nobody" for
    none (total, as the normalisation helpers are)."""
    names = [str(n) for n in names or ()]
    if not names:
        return "nobody"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _declared(infobox):
    """The name the infobox declares (``after_election``'s first line), as
    written back: the list's name where the list's ticket fits it."""
    rows = results.infobox_nominees(infobox or "")
    return next((r["declared"] for r in rows if r.get("declared")
                 and not results._PLACEHOLDER.match(r["declared"])), None)


def _counts(tables, key):
    """``{"votes", "share", "of"}`` of the person read under *key* in the
    November tables: their count (a fusion table's "Total" row where it
    gives one) over every vote the table counts once; None without one."""
    for _title, table in tables:
        mine = results._counted(table).get(key)
        base = next((r["boxOnce"] for r in table if r.get("boxOnce")), None)
        if mine and base:
            return {"votes": mine, "share": round(mine / base, 6), "of": base}
    return None


def law_name(code):
    """The place's name in a held line's sentence (rule 75)."""
    from .pages import sentence_place
    return sentence_place(code)


# --------------------------------------------- the Northern Mariana Islands

def read_cnmi(page, people):
    """The Commonwealth Election Commission's own results page for the
    governor and lieutenant governor (the critique's H2), *page* its HTML:
    ``{"heading", "date", "banner", "counted", "tickets": [{"name", "mate",
    "party", "votes", "id"}], "call", "runoff", "held"}``.

    It decides only where the page calls the round's results certified or
    official, never "unofficial", and says nothing of ballots still being
    counted; every ticket on the list is in it under the list's two names
    (:func:`match_ticket`); and under 1 CMC 6509 a ticket holds more than
    half of the votes counted, at least ``CLOSE_MARGIN`` over, or - in the
    first round, nobody within ``CLOSE_MARGIN`` of half - the two highest go
    to the runoff, as this site reads the certified counts (no Commission
    page says which race went to one: rule 84)."""
    text = page or ""
    flat = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)))
    heading = _first(r'<h2[^>]*class="[^"]*er-section-heading[^"]*"[^>]*>(.*?)</h2>', text)
    date = _first(r'<div[^>]*class="[^"]*er-section-heading__date[^"]*"[^>]*>(.*?)</div>', text)
    # The page's own line on its count: the longest it gives ("Run-Off
    # Election ballots are currently being counted - Awaiting ABS ballots
    # due by December 4."), never a guess at it.
    lines = re.findall(r"((?:General|Run-Off) Election (?:results|ballots)[^.<]{0,160}\.?)",
                       flat, flags=re.I)
    banner = max(lines, key=len).strip() if lines else None
    out = {"heading": heading, "date": date, "banner": banner, "counted": None,
           "tickets": [], "call": None, "runoff": None, "held": None}
    start = re.search(r'<h2[^>]*class="er-office__title"[^>]*>\s*Governor/Lt\.? Governor\s*</h2>',
                      text, re.I)
    if not start:
        out["held"] = "the Commission's page holds no Governor/Lt. Governor results in the shape read"
        return out
    rest = text[start.end():]
    end = re.search(r'<div class="er-office"', rest)
    block = rest[:end.start()] if end else rest
    counted = _first(r'er-office__total">\s*([\d,]+) votes counted', block)
    out["counted"] = int(counted.replace(",", "")) if counted else None
    names = re.findall(r'<span class="er-candidate__name">(.*?)</span>', block, re.S)
    parties = re.findall(r'<span class="er-candidate__party"[^>]*>(.*?)</span>', block, re.S)
    votes = re.findall(r'<span class="er-candidate__votes">\s*([\d,]+) votes\s*</span>', block)
    if not names or len(names) != len(votes):
        out["held"] = "the Commission's page gives its tickets in a shape the reader does not read"
        return out
    holds = []
    top = max(int(v.replace(",", "")) for v in votes)
    for i, raw in enumerate(names):
        name = html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()
        nominee, _, mate = (part.strip() for part in name.partition("/"))
        count = int(votes[i].replace(",", ""))
        ticket = {"name": nominee, "mate": mate or None, "votes": count,
                  "party": html.unescape(re.sub(r"<[^>]+>", "", parties[i])).strip()
                  if i < len(parties) else None}
        try:
            person = match_ticket(nominee, mate or None, people, leads=count == top)
        except Hold as exc:
            holds.append(str(exc))
            person = None
        if person is None and not holds:
            holds.append(f"the Commission's ticket {name!r} is no ticket on the list")
        if person:
            ticket["id"] = person["id"]
        out["tickets"].append(ticket)
    words = " ".join(filter(None, [heading, banner]))
    if re.search(r"\bunofficial\b", words, re.I):
        holds.append(f"the Commission's page reads {heading!r}"
                     + (f" ({banner})" if banner else "") + ": unofficial")
    elif re.search(r"being counted|awaiting", words, re.I):
        holds.append(f"the Commission's page says {banner!r}: still counting")
    elif not re.search(r"\b(?:certified|official)\b", words, re.I):
        holds.append(f"the Commission's page reads {heading!r}, which does not call its results "
                     "certified or official")
    listed = {p["id"] for p in people if not p["writeIn"]}
    if not holds and {t.get("id") for t in out["tickets"]} != listed and not re.search(
            r"run-?off", heading or "", re.I):
        holds.append("the Commission's page does not give every ticket on the list")
    base = out["counted"] or sum(t["votes"] for t in out["tickets"])
    ranked = sorted(out["tickets"], key=lambda t: -t["votes"])
    if not holds and base:
        share = ranked[0]["votes"] / base
        runoff_round = bool(re.search(r"run-?off", heading or "", re.I))
        if share - 0.5 >= results.CLOSE_MARGIN:
            out["call"] = {"id": ranked[0]["id"], "votes": ranked[0]["votes"],
                           "share": round(share, 6), "of": base,
                           "round": "runoff" if runoff_round else "general"}
        elif not runoff_round and 0.5 - share >= results.CLOSE_MARGIN and len(ranked) >= 2:
            out["runoff"] = {"ids": sorted(t["id"] for t in ranked[:2]),
                             "date": election_law.general_runoff("MP", OFFICE)[0]}
        else:
            holds.append(f"the leader's {100 * share:.2f}% of the votes counted is within "
                         f"{100 * results.CLOSE_MARGIN:g} points of half")
    if holds:
        out["held"] = "; ".join(dict.fromkeys(holds))
        out["call"] = out["runoff"] = None
    return out


def _first(pattern, text, flags=re.S | re.I):
    found = re.search(pattern, text or "", flags)
    if not found:
        return None
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", found.group(1))).split()) or None


def fetch_cnmi(url=CNMI_RESULTS, timeout=45):
    """The Commission's page as this project asks for it (rule 103): one
    plain request, never posing as a browser; a refusal raises, and concludes
    nothing (rule 8)."""
    from .agent import HEADERS, walled

    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", errors="replace")
        status = response.status
    if status != 200 or walled(body):
        raise OSError(f"the Commission's page answered {status} without its results")
    return body


# ---------------------------------------------------------------- the cache

# The kinds of report a check rests on. Only the jurisdiction's own results
# - its election office's results page, count or certification, opened as
# this project - check a call; a compilation's table (MultiState's) or a news
# report is a lead (rules 50 and 102), recorded beside it and never enough.
OFFICE_REPORT, COMPILATION, NEWS = "office", "compilation", "news"
REPORT_KINDS = (OFFICE_REPORT, COMPILATION, NEWS)


def _office_backed(entry):
    """Why the reports beside *entry* check nothing, or None where one of
    them is the jurisdiction's own results (:data:`OFFICE_REPORT`)."""
    against = entry.get("against") or ()
    if any(item.get("kind") == OFFICE_REPORT for item in against):
        return None
    kinds = sorted({item.get("kind") or "unstated" for item in against})
    return (f"the reports recorded beside it ({', '.join(kinds) or 'none'}) are leads "
            "(rule 50): none is the jurisdiction's own results")


def routes(entry):
    """The routes an entry checks a call by: its ``route``, one or a list
    (the same person read from the table on one day and the infobox on
    another is the same check)."""
    route = entry.get("route")
    if isinstance(route, (list, tuple)):
        return set(route)
    return {route} if route else set()


def _round_of(call):
    """The round a call was made in: "runoff" for a December round's
    winner, else "general" (a call read before rounds were recorded was
    November's)."""
    return (call or {}).get("round") or "general"


def unchecked_why(rid, call):
    """Why *call* is not checked (``overrides.GOVERNOR_CALLS_CHECKED``), or
    None where it is: an entry for the race of the same person, by the list's
    name, by one of its routes, in the round the entry records - a December
    round's where the entry records the runoff it was between, else
    November's - resting on at least one report of the jurisdiction's own
    (:data:`OFFICE_REPORT`). A check of a December winner is no check of the
    same person called outright in November: the entry itself says there was
    a runoff (its third review)."""
    from .overrides import GOVERNOR_CALLS_CHECKED

    if not call:
        return "the reader calls nobody"
    said = f"the reader calls {call['name']} ({call.get('route')}, {_round_of(call)} round)"
    entry = GOVERNOR_CALLS_CHECKED.get(rid)
    if not entry:
        return (f"{said}, and overrides.GOVERNOR_CALLS_CHECKED records no second report of "
                "the call")
    if entry.get("name") != call.get("name") or call.get("route") not in routes(entry):
        recorded = (f"{entry.get('name')} ({'/'.join(sorted(routes(entry)))})" if entry.get("name")
                    else f"a runoff between {_listed(sorted(entry.get('runoff') or ()))}")
        return f"{said}, and the check recorded is of {recorded}"
    wanted = "runoff" if entry.get("runoff") else "general"
    if _round_of(call) != wanted:
        return (f"{said}, and the check recorded is of the "
                + ("December round's winner, the runoff it was between named beside it"
                   if wanted == "runoff" else "November count, with no runoff"))
    if wanted == "runoff" and sorted(call.get("runoffNames") or ()) != sorted(entry["runoff"]):
        # A December winner is checked over the runoff the entry names: the
        # same person winning a round between two others is no such win.
        return (f"{said} over {_listed(sorted(call.get('runoffNames') or ['nobody named']))}, "
                f"and the check recorded is of a December round between "
                f"{_listed(sorted(entry['runoff']))}")
    why = _office_backed(entry)
    return f"{said}, and {why}" if why else None


def unchecked_runoff_why(rid, runoff):
    """Why *runoff* - the two a December round is between - is not checked,
    or None where it is: as a call is (:func:`unchecked_why`), an entry whose
    ``runoff`` names the same two by the list's names, resting on a report of
    the jurisdiction's own. A runoff is a verdict on November's count as much
    as a call is, and the page's word alone writes neither."""
    from .overrides import GOVERNOR_CALLS_CHECKED

    names = sorted((runoff or {}).get("names") or ())
    said = (f"the reader sends {_listed(names) if names else 'nobody named'} to the runoff "
            f"of {(runoff or {}).get('date')}")
    entry = GOVERNOR_CALLS_CHECKED.get(rid)
    if not entry:
        return f"{said}, and overrides.GOVERNOR_CALLS_CHECKED records no second report of it"
    if sorted(entry.get("runoff") or ()) != names or len(names) != 2:
        recorded = (f"a runoff between {_listed(sorted(entry['runoff']))}" if entry.get("runoff")
                    else f"a call of {entry.get('name')} ({'/'.join(sorted(routes(entry)))})")
        return f"{said}, and the check recorded is of {recorded}"
    if entry.get("name"):
        # The check records the December round's winner: the runoff is no
        # verdict of its own any more, and a page showing it alone is behind.
        return (f"{said}, and the check recorded is of {entry['name']}'s December round win, "
                "the runoff named beside it")
    why = _office_backed(entry)
    return f"{said}, and {why}" if why else None


def checked(rid, call):
    """Whether *call* has been checked against the jurisdiction's own
    results (:func:`unchecked_why`)."""
    return unchecked_why(rid, call) is None


def checked_runoff(rid, runoff):
    """Whether *runoff* has been checked (:func:`unchecked_runoff_why`)."""
    return unchecked_runoff_why(rid, runoff) is None


def _ids_by_name(names, people):
    """The ids the race's list gives *names* today, one each, or None where
    a name is not on it exactly once: a list's ids are its order (``:n``),
    and a list edited since a record was read numbers its people anew."""
    ids = []
    for name in names:
        found = [p["id"] for p in people if p["name"] == name]
        if len(found) != 1:
            return None
        ids.append(found[0])
    return ids


def entry_verdict(rid, people):
    """The verdict the check records for the race, on today's list - the
    person's word against the jurisdiction's own count, which is what is
    shown, never a verdict rebuilt from names an earlier record stored (its
    fourth review: a December winner whose name a person corrected in the
    list and the entry was replaced by the runoff, with no word):

    ``{"result", "names", "round", "ids", "pair", "missing", "entry"}`` -
    a call of the entry's ``name`` (in the December round where the entry
    names the runoff it was between, else November's), or the runoff its
    ``runoff`` names where it names no winner; ``ids`` and ``pair`` (a
    December winner's two) as today's list gives them; ``missing`` each name
    the entry gives that the list does not give once. None where there is no
    entry, or it rests on leads alone (rule 50)."""
    from .overrides import GOVERNOR_CALLS_CHECKED

    entry = GOVERNOR_CALLS_CHECKED.get(rid)
    if not entry or _office_backed(entry) is not None:
        return None
    pair_names = list(entry.get("runoff") or ())
    if entry.get("name"):
        result, names = CALLED, [entry["name"]]
        made_in = "runoff" if pair_names else "general"
    elif len(pair_names) == 2:
        result, names, made_in = RUNOFF, pair_names, None
    else:
        return None
    people = people or ()
    every = names + [n for n in pair_names if n not in names]
    missing = [n for n in every if _ids_by_name([n], people) is None]
    ids = None if missing else _ids_by_name(names, people)
    pair = set(_ids_by_name(pair_names, people) or ()) if pair_names and not missing else set()
    return {"result": result, "names": names, "round": made_in, "ids": ids, "pair": pair,
            "missing": missing, "entry": entry}


def _confirmation(last):
    """The last page confirmation a record keeps - the read that decided
    what the check records, with its counts and day: ``{"result", "call" or
    "runoff", "read"}`` - or None. A record written before confirmations
    were kept confirms what it showed, or the verdict it kept inside a hold."""
    last = last or {}
    if last.get("confirmed"):
        return last["confirmed"]
    if last.get("result") in (CALLED, RUNOFF) and (last.get("call") or last.get("runoff")):
        out = {k: last[k] for k in ("result", "call", "runoff") if last.get(k)}
        out["read"] = last.get("keptFrom") or last.get("read")
        return out
    inside = ((last.get("contradicts") or {}).get("verdict")
              or (last.get("listChanged") or {}).get("verdict"))
    if inside and inside.get("result") in (CALLED, RUNOFF):
        out = {k: inside[k] for k in ("result", "call", "runoff") if inside.get(k)}
        out["read"] = inside.get("read")
        return out
    return None


def _confirms(confirmed, ev):
    """Whether a confirmation is of the verdict the check records: the same
    person in the same round, or the same two, by the list's names."""
    if not confirmed or not ev or confirmed.get("result") != ev["result"]:
        return False
    if ev["result"] == CALLED:
        call = confirmed.get("call") or {}
        if call.get("name") != ev["names"][0] or _round_of(call) != ev["round"]:
            return False
        # A December winner is confirmed only by a read of the runoff the
        # check names: Warnock beating Walker confirms no check of Warnock
        # beating Oliver (its fifth review).
        return ev["round"] != "runoff" or sorted(call.get("runoffNames") or ()) == sorted(
            ev["entry"].get("runoff") or ())
    return sorted((confirmed.get("runoff") or {}).get("names") or ()) == sorted(ev["names"])


def _named(read):
    """``(elected, runoff, round)``: the list ids this read decides -
    elected, or sent to a runoff - by the gates of rule 63 (a refused mark
    decides nothing, wherever it is written: rule 64's "nor does a refused
    page mark"), and the round that decided whoever is elected. Where an
    office decides (the Northern Mariana Islands' Commission), :func:`read_one`
    has made the read of the office's word alone, never the page's."""
    status = read.get("status") or {}
    elected = {cid for cid, st in status.items() if st == results.ELECTED}
    runoff = {cid for cid, st in status.items() if st == results.RUNOFF}
    if read.get("call"):
        elected.add(read["call"]["id"])
    if read.get("runoff"):
        runoff.update(read["runoff"].get("ids") or ())
    return elected, runoff, read.get("round")


def _weigh(ev, elected, runoff, round_):
    """How this read stands to the verdict the check records:

    - "silent": it decides nothing;
    - "agrees": it decides the same - the same winner in the same round, or
      the same two sent to the runoff;
    - "ahead": a runoff is checked, and the read names one of its two the
      December round's winner, which no check covers yet;
    - "behind": a December winner is checked, and the read decides only the
      runoff that round was between (rule 64's page behind);
    - "contradicts": anything else - another winner, another round (a
      November winner the page now says won a December round, or the
      reverse), a runoff beside a call, an outright November win beside a
      runoff."""
    if not elected and not runoff:
        return "silent"
    ids = set(ev["ids"])
    if ev["result"] == CALLED:
        if elected and round_ and round_ != ev["round"]:
            return "contradicts"
        if elected and elected <= ids and not runoff:
            return "agrees"
        if not elected and ev["round"] == "runoff" and ev["pair"] and runoff == ev["pair"]:
            return "behind"
        return "contradicts"
    if not elected and runoff <= ids:
        return "agrees"
    if len(elected) == 1 and elected <= ids and not (runoff - ids) and round_ == "runoff":
        return "ahead"
    return "contradicts"


def _names_of(ids, people, *records):
    """The list's names for *ids*, from *people* or the records' calls,
    runoffs and rows."""
    known = {p["id"]: p["name"] for p in people or ()}
    for record in records:
        record = record or {}
        if record.get("call"):
            known.setdefault(record["call"].get("id"), record["call"].get("name"))
        runoff = record.get("runoff") or {}
        for cid, name in zip(runoff.get("ids") or (), runoff.get("names") or ()):
            known.setdefault(cid, name)
        for row in record.get("rows") or ():
            if row.get("id"):
                known.setdefault(row["id"], row.get("name"))
    return [known.get(cid) or cid for cid in sorted(ids)]


def status_of(record, people=None):
    """A record's ``status``, ``{list id: status}``, saying only what its
    result says: a call's winner elected and every other printed candidate
    defeated; a runoff's two in it and every other printed candidate
    defeated; a write-in nothing, unless elected (rule 77). None for a
    record that decides nothing - held, uncalled, or set aside - so that no
    reader of the cache can take an unchecked call for a verdict (its
    review: 24 records held "not checked" named the unchecked winner
    "elected" in a field every Congress view reads). *people* is the race's
    list; without it, the ids the record's own fields give."""
    result = record.get("result")
    if result not in (CALLED, RUNOFF):
        return None
    if people is not None:
        printed = [p["id"] for p in people if not p["writeIn"]]
    else:
        printed = sorted({r["id"] for r in record.get("rows") or () if r.get("id")})
    if result == CALLED:
        winner = record["call"]["id"]
        out = {cid: results.DEFEATED for cid in printed if cid != winner}
        out[winner] = results.ELECTED
        return out
    two = list(record["runoff"].get("ids") or ())
    out = {cid: results.DEFEATED for cid in printed if cid not in two}
    out.update({cid: results.RUNOFF for cid in two})
    return out


def _shown(ev, confirmed):
    """The verdict the check records, as shown: its people as today's list
    numbers them, with the counts of the read that confirmed it."""
    if ev["result"] == CALLED:
        call = dict(confirmed.get("call") or {}, id=ev["ids"][0], name=ev["names"][0])
        if ev["round"] == "runoff":
            call["runoffNames"] = list(ev["entry"].get("runoff") or ())
        return {"call": call}
    runoff = dict(confirmed.get("runoff") or {}, ids=list(ev["ids"]), names=list(ev["names"]))
    return {"runoff": runoff}


def _what(ev):
    """The verdict the check records, in words."""
    if ev["result"] == CALLED:
        return (f"{ev['names'][0]}'s "
                + ("December round win" if ev["round"] == "runoff" else "November win"))
    return f"the runoff between {_listed(ev['names'])}"


def conclude(rid, read, previous, today, page=None, office=None, people=None):
    """The race's record in the cache.

    What is shown is the verdict the check records (:func:`entry_verdict`:
    ``overrides.GOVERNOR_CALLS_CHECKED``, the person's word against the
    jurisdiction's own count) once a page read has confirmed it - decided
    the same, by the gates of rule 63 - and while no read since decides
    otherwise:

    - A read whose own call or runoff is checked (:func:`unchecked_why`,
      :func:`unchecked_runoff_why`: the entry's person or two, route and
      round) confirms the verdict, and is shown with its counts.
    - A read that decides nothing, the same by another route, the runoff
      the checked December winner was between (the page behind), or the
      checked runoff's December winner ahead of its check, keeps the last
      confirmation (``confirmed``), said kept and from which day (rule 8).
    - A read that decides otherwise sets the race aside (``contradicts``,
      rule 64's way): neither is shown, and the hold is carried, from the
      read that found it, until a read decides the same again or confirms
      it; while the check stands only.
    - A name the entry gives that the list does not give once holds the
      race (``listChanged``) until it does: a list's ids are its order.
    - With no check, nothing is shown, whatever the page says.

    The last record supplies only its confirmation and the days it carries:
    a verdict is never rebuilt from names an earlier record stored."""
    record = {"read": today.isoformat(), "rows": read.get("rows") or []}
    for key in ("refusedMarks", "refusedRows", "refusedNames", "unsettledRows",
                "renamedRows", "notes"):
        if read.get(key):
            record[key] = read[key]
    if page:
        record["page"] = {"title": page["title"], "revid": page.get("revid"),
                          "timestamp": page.get("timestamp"),
                          "url": "https://en.wikipedia.org/w/index.php?oldid="
                                 f"{page.get('revid')}" if page.get("revid") else None}
    if office:
        record["office"] = office
    last = previous or {}
    ev = entry_verdict(rid, people)
    call, runoff, held = read.get("call"), read.get("runoff"), read.get("held")
    fresh = None
    if call:
        why = unchecked_why(rid, call)
        held = f"not checked: {why}" if why else held
        fresh = None if why else {"result": CALLED, "call": call}
    elif runoff:
        why = unchecked_runoff_why(rid, runoff)
        held = f"not checked: {why}" if why else held
        fresh = None if why else {"result": RUNOFF, "runoff": runoff}
    confirmed = _confirmation(last) if ev is not None else None
    set_aside = last.get("contradicts") if last.get("result") == HELD else None
    waiting = None
    if last.get("result") == HELD:
        after = last.get("awaitingPage") or {}
        waiting = last.get("listChanged") or (after if after.get("afterList") else None)
    if set_aside and ev is not None and (
            sorted(set_aside.get("was") or ()) != sorted(ev["names"])
            or set_aside.get("wasResult") != ev["result"]
            or set_aside.get("wasRound") != ev["round"]):
        # A set-aside is of the check it was found against: once a person
        # changes the check, the race is weighed afresh against the new one,
        # and nothing is shown until a read confirms it (its sixth review).
        set_aside = None
    elected, runoff_ids, round_ = _named(read)
    source = "the Commission's page" if office is not None else "the page"
    unread = ((office or {}).get("held") or "").startswith("the Commission's page could not be read")
    if fresh:
        confirmed = dict(fresh, read=today.isoformat())
    if confirmed:
        record["confirmed"] = confirmed

    def hold(why_):
        record.update(result=HELD, held=why_ + (f"; {held}" if held and held not in why_ else ""))

    if ev is None:
        # No check stands: nothing is shown, whatever the page says, and
        # nothing of a check withdrawn is carried - its confirmation, its
        # set-aside, its list's hold: a check restored waits for a read that
        # confirms it again (its fifth review).
        if held:
            record.update(result=HELD, held=held)
        elif elected or runoff_ids:
            record.update(result=HELD, held=f"{source} decides {_listed(_names_of(elected | runoff_ids, people, read))}, and overrides.GOVERNOR_CALLS_CHECKED records no check of it")
        else:
            record["result"] = UNCALLED
    elif ev["missing"]:
        # A name the check gives that the list does not give once. Said a
        # change of the list only where a record of the race held the name
        # (its listNames, its confirmation); else the entry names someone
        # the list never printed, and the entry is what to look at.
        before = set((last.get("listNames") or {}).values()) | set(
            (last.get("listChanged") or {}).get("names") or ())
        if confirmed:
            before.add((confirmed.get("call") or {}).get("name"))
            before.update((confirmed.get("call") or {}).get("runoffNames") or ())
            before.update((confirmed.get("runoff") or {}).get("names") or ())
        changed = [n for n in ev["missing"] if n in before]
        unlisted = [n for n in ev["missing"] if n not in before]
        if changed:
            record["listChanged"] = {"names": changed,
                                     "since": (waiting or {}).get("since") or today.isoformat()}
        if unlisted:
            record["entryUnlisted"] = {"names": unlisted, "since": (
                (last.get("entryUnlisted") or {}).get("since") or today.isoformat())}
        # The read is weighed all the same, by names: a page deciding anyone
        # else is set aside beside the hold, so a list given back releases
        # nothing until a read decides the same (its fifth review).
        # The read is not weighed while the list and the check disagree about
        # a name: today's names cannot say whether the page decides the
        # checked person (its sixth review: a renamed winner read as someone
        # else). Once they agree again, the verdict is shown only after a read
        # decides the same (``waiting`` below), so nothing decided meanwhile
        # is passed over.
        if set_aside:
            record["contradicts"] = set_aside
        hold("the check records " + _what(ev) + ", and "
             + (f"the race's list no longer gives {_listed(changed)} once" if changed else "")
             + (" and " if changed and unlisted else "")
             + (f"the race's list does not print {_listed(unlisted)} once (the entry may "
                "misspell the name)" if unlisted else "")
             + ": nothing is shown until the entry and the list give the same names "
             "(a list's ids are its order)")
    elif fresh:
        # Shown as the check names it (a December winner's two the entry's).
        record.update(_shown(ev, confirmed), result=fresh["result"], checked=ev["entry"])
        if set_aside:
            record["released"] = {"setAside": set_aside.get("since"), "by": "a checked read"}
        if waiting:
            record["released"] = dict(record.get("released") or {}, listChanged=waiting.get("since"))
    else:
        how = _weigh(ev, elected, runoff_ids, round_)
        if (how == "agrees" and call and ev["result"] == CALLED and ev["round"] == "runoff"
                and call.get("runoffNames")
                and sorted(call["runoffNames"]) != sorted(ev["entry"].get("runoff") or ())):
            # The same winner over another runoff is another verdict.
            how = "contradicts"
        now = _names_of(elected | runoff_ids, people, read)
        if how == "contradicts":
            carried = dict(set_aside or {}, was=ev["names"], wasResult=ev["result"],
                           wasRound=ev["round"], now=now, nowRound=round_ if elected else None)
            carried.setdefault("since", today.isoformat())
            carried.pop("pageSilentOn", None)
            record["contradicts"] = carried
            if set_aside:
                record["keptFrom"] = carried["since"]
            hold(f"{source} now decides {_listed(now)}"
                 + (f" ({round_} round)" if elected and round_ else "")
                 + f", and the check records {_what(ev)}: neither is shown until a person "
                 "checks the page against the office's count (rule 64)"
                 + (f"; set aside since {carried['since']}" if set_aside else ""))
        elif set_aside and how != "agrees":
            # Set aside, and this read decides nothing more: carried, from
            # the read that found it (rule 64), its own day kept.
            carried = dict(set_aside, pageSilentOn=today.isoformat())
            record["contradicts"] = carried
            # Kept from the read that found it, whatever came between (a
            # list's hold moved the day: its fourth review).
            record["keptFrom"] = set_aside.get("since") or last.get("read")
            hold(f"set aside since {set_aside.get('since')}: {source} decided "
                 f"{_listed(set_aside.get('now') or ['someone else'])}"
                 + (f" ({set_aside['nowRound']} round)" if set_aside.get("nowRound") else "")
                 + f" where the check records {_what(ev)}, and no read since decides the same "
                 "or confirms it (rule 64)")
        elif waiting and how in ("silent", "behind", "ahead"):
            # The list gives the check's names again: shown once a read
            # decides the same, never on a page that decides nothing.
            record["awaitingPage"] = {"names": ev["names"], "since": waiting.get("since"),
                                      "afterList": True}
            hold(f"the race's list gives {_listed(waiting.get('names') or ev['names'])} again, "
                 f"and the check records {_what(ev)}: shown again once a read of {source} "
                 "decides the same")
        elif not _confirms(confirmed, ev):
            # The check records a verdict no read of the page has confirmed
            # as this reader reads it (yet, or under the names it gives now).
            last_said = ""
            if confirmed:
                ccall = confirmed.get("call") or {}
                shown = ccall.get("name") or _listed((confirmed.get("runoff") or {}).get("names")
                                                    or ["?"])
                if (ev["result"] == CALLED and ccall.get("name") == ev["names"][0]
                        and _round_of(ccall) == ev["round"]):
                    last_said = (f"; the read of {confirmed.get('read')} confirmed {shown}'s "
                                 f"December round win over "
                                 f"{_listed(sorted(ccall.get('runoffNames') or ['nobody named']))}, "
                                 "where the check now names "
                                 f"{_listed(sorted(ev['entry'].get('runoff') or ()))}")
                else:
                    last_said = (f"; the read of {confirmed.get('read')} confirmed {shown}, whom "
                                 "the check no longer records as it did")
            record["awaitingPage"] = {"names": ev["names"], "since": (
                (last.get("awaitingPage") or {}).get("since") or today.isoformat())}
            if set_aside:
                record["released"] = dict(record.get("released") or {}, setAside=set_aside.get(
                    "since"), by="a read deciding the same, by a route the check does not list")
            hold(f"the check records {_what(ev)}, which no read of {source} has confirmed as "
                 f"this reader reads it{last_said}")
        else:
            record.update(_shown(ev, confirmed), result=ev["result"], checked=ev["entry"],
                          keptFrom=confirmed.get("read"))
            if set_aside:
                record["released"] = {"setAside": set_aside.get("since"), "by": "a read deciding the same"}
            if waiting:
                record["released"] = dict(record.get("released") or {},
                                          listChanged=waiting.get("since"))
            if how == "behind":
                record["pageBehind"] = today.isoformat()
            said = {
                "silent": (f"{source} could not be read" if unread
                           else f"{source} decides nothing now"),
                "agrees": f"{source} decides the same now",
                "ahead": (f"{source} names {_listed(now)} the December round's winner, which no "
                          "check covers yet"),
                "behind": (f"{source} shows only the runoff the checked December round was "
                           "between"),
            }[how]
            record["held"] = (f"{said}: the checked verdict stands (rule 8)"
                              + (f"; {held}" if held and not (unread and how == "silent") else ""))
    if office and not (record.get("result") in (CALLED, RUNOFF) and not record.get("keptFrom")):
        # The office's own read is evidence, never a verdict one field down:
        # its call stands in the record only where it is the record's own
        # checked verdict, and an unchecked one is in the held line alone.
        record["office"] = dict(office, call=None, runoff=None)
    status = status_of(record, people)
    if status is not None:
        record["status"] = status
        if people is not None:
            # The list's names for the ids the status uses, as read today: a
            # reader of the cache checks its ids against the list it holds.
            names = {p["id"]: p["name"] for p in people}
            record["listNames"] = {cid: names[cid] for cid in status if cid in names}
    return record


def load_cache(root="."):
    path = os.path.join(root, CACHE_PATH)
    try:
        with open(path, encoding="utf-8") as handle:
            cache = json.load(handle)
    except (OSError, ValueError):
        return None
    return cache if isinstance(cache.get("races"), dict) else None


def save_cache(cache, root="."):
    """Written whole or not at all (rule 7), as the other caches are."""
    path = os.path.join(root, CACHE_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(cache, handle, indent=1, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def build(root=".", today=None, fetch=None, fetch_office=None, log=print,
          budget=None, only=None, people=None):
    """Read every race for governor (or *only* those ids) and return the
    cache: ``{"asOf", "races": {rid: record}, "unread": {rid: why}}``. A race
    whose page cannot be read, or that the *budget* (seconds) leaves unread,
    keeps its last record (rule 8)."""
    import time

    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    fetch = fetch or results.fetch_revision
    fetch_office = fetch_office or fetch_cnmi
    previous = load_cache(root) or {}
    last = previous.get("races") or {}
    people = people or list_people(root)
    rids = sorted(people, key=lambda rid: ((last.get(rid) or {}).get("read") or "", rid))
    if only:
        rids = [rid for rid in rids if rid in only]
    started = time.monotonic()
    out = {"races": dict(last), "unread": {}}
    read_any = False
    attempted = set()
    if not results.general_held(today):
        log("  governors: the November count is not read before the day after Election Day")
        out["asOf"] = previous.get("asOf")
        return out
    for n, rid in enumerate(rids):
        if budget is not None and time.monotonic() - started > budget:
            for left in rids[n:]:
                out["unread"][left] = "not reached inside this run's time budget; the last read stands"
            log(f"  governors: the budget ended the read with {len(rids) - n} race(s) unread")
            break
        title = odds.governor_page_title(code_of(rid))
        if n and fetch is results.fetch_revision:
            time.sleep(WIKI_GAP)
        attempted.add(rid)
        page_why = None
        try:
            page = fetch(title)
        except results.PageMissing:
            page, page_why = None, f"Wikipedia has no article {title!r}"
        except Exception as exc:                   # throttled, refused: nothing concluded
            page, page_why = None, f"{title!r} could not be read: {exc}"
            log(f"    [warn] {rid}: {title!r} could not be read ({exc})")
        if page is None and code_of(rid) != "MP":
            # The Commission decides the Northern Mariana Islands whatever
            # the article does; any other race's read waits for its page,
            # and its last read stands.
            out["unread"][rid] = page_why
            continue
        try:
            out["races"][rid] = read_one(rid, page, people[rid], last.get(rid), today,
                                         fetch_office, log, page_why=page_why)
        except Exception as exc:                   # one page's surprise stops no other
            out["unread"][rid] = (f"the reader failed on {title!r} ({type(exc).__name__}: "
                                  f"{exc}); the last read stands")
            log(f"    [warn] {rid}: the reader failed on {title!r} ({exc!r}); the last read stands")
            continue
        read_any = True
        record = out["races"][rid]
        log(f"  {rid}: {record['result']}"
            + (f" - {record['call']['name']} ({record['call'].get('route')})"
               if record.get("call") else "")
            + (f" - {record['held']}" if record.get("held") else ""))
    # A shown verdict whose check a person has withdrawn is not shown, read
    # or not: a race left unread keeps its record, but never a call or a
    # runoff no check stands behind (its sixth review).
    for rid, record in out["races"].items():
        if (record.get("result") in (CALLED, RUNOFF) and rid in people
                and entry_verdict(rid, people[rid]) is None):
            out["races"][rid] = {k: v for k, v in record.items()
                                 if k not in ("call", "runoff", "checked", "status", "listNames",
                                              "keptFrom", "confirmed")}
            out["races"][rid].update(result=HELD, held=(
                "its check is withdrawn, or rests on leads alone: nothing is shown until a read "
                "against a check confirms it"))
    # A race this run did not try (a --race run's others) keeps its last
    # run's word on why it is unread, so no run's silence hides it.
    for rid, why in sorted((previous.get("unread") or {}).items()):
        if rid not in attempted and rid not in out["unread"] and rid in people:
            out["unread"][rid] = why
    # As of the last day a race was read: a run that read none (every page
    # refused, the budget spent at once) claims no day of its own; each
    # record keeps its own day, which the stale warning reads.
    out["asOf"] = today.isoformat() if read_any else previous.get("asOf")
    return out


def read_one(rid, page, people, last, today, fetch_office=None, log=print, page_why=None):
    """One race's record from its *page*: read against its list, and for
    the Northern Mariana Islands decided by the Commission's own page alone
    (H2) - read whatever the article does (missing, unreadable, or a shape
    that stops the reader: *page* None and *page_why* why), and the page's
    call, status, marks, rows and refusals never taken."""
    mp = code_of(rid) == "MP"
    read = dict(_EMPTY_READ)
    if page is not None:
        try:
            read = read_page(rid, page, people, today, log=log)
        except Exception as exc:
            if not mp:
                raise
            page_why = f"the reader failed on the article ({type(exc).__name__}: {exc})"
    elif not mp:
        raise ValueError(f"no page for {rid}")
    office = None
    if mp:
        try:
            office = dict(read_cnmi((fetch_office or fetch_cnmi)(CNMI_RESULTS), people),
                          url=CNMI_RESULTS, by=CNMI_BY, read=today.isoformat())
        except Exception as exc:
            office = {"url": CNMI_RESULTS, "by": CNMI_BY, "read": today.isoformat(),
                      "held": f"the Commission's page could not be read: {exc}",
                      "call": None, "runoff": None}
        read = dict(_EMPTY_READ)
        by_id = {p["id"]: p for p in people}
        if office.get("call"):
            person = by_id[office["call"]["id"]]
            read["call"] = dict(office["call"], name=person["name"],
                                party=person.get("party"), route="office")
            read["round"] = office["call"].get("round")
            if read["round"] == "runoff":
                # The run-off's own two, as the Commission's page counts them.
                read["call"]["runoffNames"] = [by_id[t["id"]]["name"] for t in
                                               office.get("tickets") or () if t.get("id") in by_id]
        elif office.get("runoff"):
            read["runoff"] = dict(office["runoff"],
                                  names=[by_id[cid]["name"] for cid in office["runoff"]["ids"]])
        else:
            read["held"] = office.get("held") or "the Commission's page decides nothing"
    record = conclude(rid, read, last, today, page=page, office=office, people=people)
    if page_why:
        record["pageUnread"] = page_why
    return record


# A read that decides nothing and holds nothing: the page's part of a race
# an office decides (the Northern Mariana Islands), never taken.
_EMPTY_READ = {"rows": [], "status": {}, "round": None, "call": None, "runoff": None,
               "held": None, "notes": [], "refusedMarks": [], "refusedRows": [],
               "refusedNames": [], "unsettledRows": [], "renamedRows": []}


def summary(cache):
    """``{result: count}`` over the cache's races."""
    counts = {}
    for record in ((cache or {}).get("races") or {}).values():
        kind = (record.get("result") if isinstance(record, dict) else None) or "no result"
        counts[kind] = counts.get(kind, 0) + 1
    return counts
