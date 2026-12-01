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
            record["hold"] = (f"the row {raw.strip()[:80]!r} gives {len(parts)} names, not a "
                              "ticket's two")
            holds.append(record["hold"])
            return record, None
        leads = record["marked"] or bool(count and count == top)
        try:
            person = match_ticket(nominee, mate, people, leads=leads)
        except Hold as exc:
            record["hold"] = str(exc)
            holds.append(record["hold"])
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
            # Said, as every table declined is (its eighth review: skipped
            # without a word).
            note = (f"the table titled {_title_of(box)!r} is not read as the general runoff: "
                    "the page holds a table titled as the governor's runoff")
            notes.append(note)
            log(f"    [note] {rid}: {note}")
            continue
        unrewritten = box
        box, read, why = read_rows(box, people)
        # Anyone but the list's tickets, a write-in's row too: rule 63 reads a
        # general runoff only of the November count's two (its seventh review:
        # admitted, a write-in's row held the December round under words about
        # the November share).
        # A row that fits a ticket only loosely, or reads as more than one
        # ticket, is no stranger: it may be a ticket misspelt, and its hold
        # holds the race (its eighth review: declined as "no ticket on the
        # list", the table dropped its hold with it).
        strangers = [r["name"] for r in read if not r.get("id") and not r.get("hold")]
        if not own_title and (not read or strangers):
            note = (f"the table titled {_title_of(unrewritten)!r} is not read as the general "
                    "runoff: " + ((f"{_listed(strangers)} in it "
                                   + ("is no ticket" if len(strangers) == 1 else "are no tickets")
                                   + " on the list") if strangers else "it names nobody"))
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
                "sumTotal": _sum_total(box, read),
                "uncounted": _uncounted(results.parse_boxes(box))})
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
    if late:
        # The two the December round was between, whatever the holds: a
        # decision the reader's gates held is still weighed by its pair.
        out["runoffPair"] = [by_id[cid]["name"] for cid in decided_in if cid in by_id]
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
    november_tables = [t for t in tables
                       if results._stage(results._clean_title(t[0])) == "general"]
    if elected and not holds:
        person = by_id[elected[0]]
        if late:
            # The runoff's own table, never November's (its eighth review: a
            # December table with a line not yet counted read the winner by
            # his November share, short of a majority).
            pool = [t for t in tables if results._stage(results._clean_title(t[0])) == "runoff"]
            where = "the December runoff table"
        else:
            pool, where = base, "the November table"
        counts = _counts(pool, person["key"])
        if majority and not counts:
            holds.append(f"{law_name(code)} elects by a majority of every vote counted, and "
                         + _no_count(pool, person["name"], where))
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
            # The table that counts every vote, required above, gives both of
            # them a share (a line with no count is no such table): none is
            # ever taken as 100% of every vote, as a missing one was before
            # its eighth review, and none missing passes unnoticed.
            leader = max(_counts(base, by_id[cid]["key"])["share"] for cid in runoff)
            if leader > 0.5 - results.CLOSE_MARGIN:
                holds.append(f"the leader's {100 * leader:.2f}% of every vote counted is within "
                             f"{100 * results.CLOSE_MARGIN:g} points of a majority: a runoff "
                             "is not sure")
            else:
                out["runoff"] = {"ids": runoff, "names": [by_id[cid]["name"] for cid in runoff],
                                 "date": law.general_runoff}
    marked = [r["name"] for _t, table in tables for r in table
              if r.get("won") and not r.get("withdrawn") and not r.get("refused")
              and results._stage(results._clean_title(_t)) != "runoff"]
    december = [r["name"] for _t, table in tables for r in table
                if r.get("won") and not r.get("withdrawn") and not r.get("refused")
                and results._stage(results._clean_title(_t)) == "runoff"]
    declared = _declared(infobox)
    named = marked[0] if marked else declared
    if majority and not elected and not runoff and not holds and december and not marked:
        # A December round's mark the reader did not read as the general
        # runoff: never said with a November share (its seventh review).
        holds.append(f"the page marks {december[0]} in a December round table that rule 63 "
                     "does not read as the general runoff (a general runoff is of the November "
                     "count's two)")
    if majority and not elected and not runoff and not holds and named:
        # A mark or a declaration the majority gate would not let stand (rule
        # 63's): say so, and why, rather than read it as a race with no result.
        how = "page marks" if marked else "page's infobox declares"
        tail = (f"{law_name(code)} elects by a majority of every vote counted"
                + (", and the General Assembly elects where nobody has one"
                   if election_law.elected_by(code, OFFICE)
                   == election_law.MAJORITY_OR_LEGISLATURE else ""))
        counts = _counts(results.parse_boxes(every["box"]) if every else november_tables, named)
        if counts and every:
            holds.append(f"the {how} {named}, who holds {100 * counts['share']:.2f}% of every "
                         f"vote the November table counts: {tail}")
        elif counts:
            # A share of the rows a table holds is no share of every vote
            # (its eighth review: called so, beside printed candidates the
            # table gives no row).
            holds.append(f"the {how} {named}, who holds {100 * counts['share']:.2f}% of the "
                         "votes the November table's rows hold" + (f", and {short}" if short else "")
                         + f": {tail}")
        else:
            holds.append(f"the {how} {named}, and "
                         + _no_count(november_tables, named, "the November table") + f": {tail}")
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
    nothing. The named rows are each person once (``results._counted``: a
    fusion table's "Total" row where it gives one), or a fusion table's Total
    read as less than its rows (its eighth review)."""
    named = sum(results._counted(rows).values())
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
    """How a table's Total with a count stands to its named rows' sum:
    "equal", "below", "above", or None where it prints none; each person
    once, as :func:`_counts_other_votes` counts them."""
    named = sum(results._counted(rows).values())
    for other in results._BOX_COUNTED.finditer(box):
        if other.group("kind").lower() != "total":
            continue
        count = results._count(results.template_fields(other.group("body")).get("votes"))
        if count is not None:
            return "equal" if count == named else "below" if count < named else "above"
    return None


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
        if (table["lines"] and all(p["id"] in table["ids"] for p in printed)
                and not table.get("uncounted")):
            return table, None
    declared = [p["name"] for p in people if p["writeIn"]]
    table = november[0]
    if table.get("uncounted"):
        # Before any row it ties nobody to: a printed candidate whose row
        # has no count yet has a row (its ninth review).
        return None, ("the November table holds a line with no count yet: its counts cannot be "
                      "read as every vote")
    missing = [p["name"] for p in printed if p["id"] not in table["ids"]]
    if missing:
        why = (f"the November table gives no row the reader ties to {_listed(missing)}, whom "
               "the list prints")
        if table["untied"]:
            why += (f" (it holds rows with a count tied to nobody on the list: "
                    f"{_listed(table['untied'])})")
        return None, why + ": its counts cannot be read as every vote"
    if table.get("sumTotal") == "equal" and declared:
        return None, ("the November table's Total is its named rows' sum, and the list declares "
                      f"write-in candidates ({_listed(declared)}) whose votes no line counts")
    if table.get("sumTotal") == "below":
        return None, ("the November table's Total is less than its named rows' sum: its counts "
                      "do not say every vote")
    return None, ("the November table gives no total or write-in line with a count: its "
                  "counts are its named rows' alone, not every vote")


def _uncounted(tables):
    """Whether a table among *tables* holds a line with no count - a "TBD"
    slot, a write-in line not yet counted (``boxOnce`` None), or a named row
    whose count is blank, a withdrawn candidate's too - so that every vote
    it counts cannot be read: rule 63's majority counts a withdrawn
    candidate's votes, and concludes nothing beside a row with none
    (``results._majority``). Its ninth review found a named row with no
    count counted as none, and a table holding one passed as every vote's."""
    return any(rows and (all(r.get("boxOnce") is None for r in rows)
                         or any(r.get("votes") is None for r in rows))
               for _t, rows in tables)


def _no_count(tables, name, where):
    """Why no share of every vote is read for *name* (one or more, in a
    sentence) from *tables*, *where* naming them ("the November table"), in
    words true of the page: no such table, a line it holds with no count, or
    no count of theirs (its eighth review: each was said as an infobox
    alone, or as 100% of every vote)."""
    if not tables:
        return ("no November table on the page gives a count: an infobox alone never meets it"
                if where == "the November table" else f"the page holds no {where[4:]}")
    if _uncounted(tables):
        return f"{where} holds a line with no count yet, so no share of every vote can be read"
    return f"{where} gives {name} no count"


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


def represent(rid, last, people, today):
    """A race this run did not read, presented again from the page's last
    decision it keeps and the check as it stands now (:func:`present`): an
    edited check is never shown on an older page's word, read or not (its
    seventh review: a check changed while the page was unread left the old
    verdict shown)."""
    record = dict(last)
    ev = entry_verdict(rid, people)
    decided = _today_ids(_decided_of(last), people)
    confirmed = _today_ids(_confirmed_of(last), people)
    record.pop("decided", None)
    record.pop("confirmed", None)
    if decided:
        record["decided"] = decided
    if confirmed:
        record["confirmed"] = confirmed
    record["rows"] = _rows_today(last.get("rows"), people)
    office = record.get("office")
    if isinstance(office, dict) and office.get("tickets"):
        # The Commission's tickets as today's list numbers its people, as
        # the rows are (its ninth review).
        record["office"] = dict(office, tickets=_rows_today(office["tickets"], people))
    source = "the Commission's page" if record.get("office") is not None else "the page"
    return present(rid, record, last, ev, people, today, source=source, how="notRead",
                   held=_kept_held(rid, last, decided))


def _kept_held(rid, last, decided):
    """The hold a race this run did not read keeps, as its last read gave
    it: that read's own reason (``readHeld``: its gates', the
    Commission's), else, where the page's latest word is that read's call
    or runoff, whether the check as it stands covers it. Its eighth review
    found each such race made "uncalled", its reason erased, on the first
    run that did not read its page."""
    if isinstance(last.get("readHeld"), str) and last["readHeld"]:
        return last["readHeld"]
    if decided and decided.get("gated") and decided.get("day") == last.get("read"):
        return _not_checked(rid, decided)
    return None


def _not_checked(rid, decided):
    """ "not checked: ..." of a gated decision the check as it stands does
    not cover (:func:`unchecked_why`, :func:`unchecked_runoff_why`), as a
    read of it says; None where it covers it."""
    why = (unchecked_why(rid, decided["call"]) if decided.get("call")
           else unchecked_runoff_why(rid, decided.get("runoff")))
    return f"not checked: {why}" if why else None


def _no_check(rid):
    """Why no check covers the race, in words: no entry, or one resting on
    leads alone (rule 50)."""
    from .overrides import GOVERNOR_CALLS_CHECKED

    entry = GOVERNOR_CALLS_CHECKED.get(rid)
    if not entry:
        return "overrides.GOVERNOR_CALLS_CHECKED records no check of the race"
    return f"the check recorded does not check it: {_office_backed(entry)}"


def _rows_today(rows, people):
    """A kept read's rows with today's list's ids: a row keeps its id where
    today's list gives that id a person its name fits, else takes the one
    person on the list it fits, else has none (a list's ids are its order:
    its eighth review found a row under an old id beside a status in
    today's numbering, one id two people in one record)."""
    people = list(people or ())
    by_id = {p["id"]: p for p in people}
    out = []
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict):
            continue                    # a hand edit's row that is no row
        row = dict(row)
        if row.get("id"):
            person = by_id.get(row["id"])
            if not (person and _fits_person(row.get("name"), person)):
                fitting = [p["id"] for p in people if _fits_person(row.get("name"), p)]
                if len(fitting) == 1:
                    row["id"] = fitting[0]
                else:
                    row.pop("id")
        out.append(row)
    return out


def _decision(read, people):
    """What a read decides, by rule 63's gates, or None where it decides
    nothing: ``{"result", "ids", "names", "round", "pair", "gated", "call" or
    "runoff"}``. ``gated`` where the reader's own gates passed it (a call or
    a runoff it would write), with its counts; else read from the statuses
    alone - a decision the reader's gates held, which can contradict a check
    but never confirm one. A December winner's ``pair`` is the two its round
    was between, by the list's names, where the read gives them."""
    names = {p["id"]: p["name"] for p in people or ()}
    elected, runoff, round_ = _named(read)
    call, run = read.get("call"), read.get("runoff")
    pair = None
    if call:
        out = {"result": CALLED, "ids": [call["id"]], "round": _round_of(call), "gated": True,
               "call": call}
        pair = call.get("runoffNames")
    elif run:
        out = {"result": RUNOFF, "ids": sorted(run.get("ids") or ()), "round": None,
               "gated": True, "runoff": run}
    elif elected:
        out = {"result": CALLED, "ids": sorted(elected), "round": round_ or "general",
               "gated": False}
        pair = read.get("runoffPair")
    elif runoff:
        out = {"result": RUNOFF, "ids": sorted(runoff), "round": None, "gated": False}
    else:
        return None
    out["names"] = sorted(names.get(cid, cid) for cid in out["ids"])
    if pair and out["result"] == CALLED and out["round"] == "runoff":
        out["pair"] = sorted(pair)
    return out


def _decided_of(last):
    """The page's latest decision a record keeps (``decided``), else None.
    No record of an earlier shape is read for one: its eighth review found
    an older hold's kept confirmation read as the page's latest word, a
    later contradiction lost, and its ninth an older held line carried
    forward saying what no read had decided - so no cache of an earlier
    shape is committed. A value that is no decision (a hand edit) is read
    as none (rule 8)."""
    decided = (last or {}).get("decided")
    return decided if isinstance(decided, dict) and decided.get("names") else None


def _match(decided, ev):
    """How a decision stands to the check's verdict: "same" (the same
    person in the same round, a December winner over the same two, or the
    same two in a runoff), "unknown" (a December winner whose decision gives
    no pair), or "other"."""
    if decided.get("result") != ev["result"] or decided.get("names") != sorted(ev["names"]):
        return "other"
    if ev["result"] == CALLED:
        if (decided.get("round") or "general") != ev["round"]:
            return "other"
        if ev["round"] == "runoff":
            if not decided.get("pair"):
                return "unknown"
            if decided["pair"] != sorted(ev["entry"].get("runoff") or ()):
                return "other"
    return "same"


def _beside(D, ev):
    """"behind" where a December winner is checked and the read decides only
    the runoff that round was between (rule 64's page behind); "ahead" where
    a runoff is checked and the read names one of its two the December
    round's winner, which no check covers yet; else None. Neither confirms
    nor contradicts the check."""
    pair = sorted(ev["entry"].get("runoff") or ())
    if (ev["result"] == CALLED and ev["round"] == "runoff" and D["result"] == RUNOFF
            and D["names"] == pair):
        return "behind"
    if (ev["result"] == RUNOFF and D["result"] == CALLED and D.get("round") == "runoff"
            and len(D["names"]) == 1 and set(D["names"]) <= set(ev["names"])
            and (not D.get("pair") or D["pair"] == sorted(ev["names"]))):
        # Over the checked two, or no two said: a December winner over
        # another pair is another verdict (its eighth review: read as ahead,
        # it left the checked runoff shown).
        return "ahead"
    return None


def _short_of(fact, ev):
    """Why *fact*, a decision of the check's verdict (or of its December
    winner with no pair said), does not confirm it, in words; None where it
    does."""
    if _match(fact, ev) == "unknown":
        return "without the two its December round was between"
    if not fact.get("gated"):
        return "only by a read whose own gates held"
    route = (fact.get("call") or {}).get("route")
    if fact.get("result") == CALLED and route not in routes(ev["entry"]):
        listed = "/".join(sorted(routes(ev["entry"]))) or "none"
        return (f"by the {route} route, where the check lists {listed}" if route
                else f"by a read that recorded no route, where the check lists {listed}")
    return None


def _confirms(fact, ev):
    """Whether *fact*, a decision, confirms the check's verdict as the check
    stands: exactly that verdict (:func:`_match`), by the reader's own gates
    (rule 63) and - a call - by a route the check lists now. Asked as a read
    is made and again whenever the record is presented: asked only of the
    read, a check that dropped a route went on showing the verdict that
    route had read."""
    return bool(fact) and _match(fact, ev) == "same" and _short_of(fact, ev) is None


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


def _shown(ev, decided):
    """The verdict the check records, as shown: its people as today's list
    numbers them and names them, a December winner's two as the check names
    them, with the counts of the read that decided it."""
    if ev["result"] == CALLED:
        call = dict(decided.get("call") or {}, id=ev["ids"][0], name=ev["names"][0])
        call.setdefault("round", ev["round"])
        if ev["round"] == "runoff":
            call["runoffNames"] = list(ev["entry"].get("runoff") or ())
        return {"call": call}
    runoff = dict(decided.get("runoff") or {}, ids=list(ev["ids"]), names=list(ev["names"]))
    return {"runoff": runoff}


def _what(ev):
    """The verdict the check records, in words."""
    if ev["result"] == CALLED:
        if ev["round"] == "runoff":
            return (f"{ev['names'][0]}'s December round win over "
                    f"{_listed(sorted(ev['entry'].get('runoff') or ()))}")
        return f"{ev['names'][0]}'s November win"
    return f"the runoff between {_listed(ev['names'])}"


def _said(decided):
    """A decision, in words."""
    if decided.get("result") == CALLED:
        out = _listed(decided.get("names") or ["someone"])
        if decided.get("round") == "runoff":
            out += " (December round" + (f", over {_listed(decided['pair'])}"
                                         if decided.get("pair") else "") + ")"
        elif decided.get("round"):
            out += f" ({decided['round']} round)"
        return out
    return f"a runoff between {_listed(decided.get('names') or ['?'])}"


_DISPLAY = ("result", "call", "runoff", "checked", "status", "listNames", "keptFrom", "held",
            "contradicts", "listChanged", "entryUnlisted", "awaitingPage", "pageBehind",
            "released")


def conclude(rid, read, previous, today, page=None, office=None, people=None):
    """The race's record in the cache.

    The record keeps two facts of the page's. ``decided`` is its latest word
    - whatever a read decided, by rule 63's gates or by its statuses alone
    while the reader's own gates held, by the list's names that day - and
    ``confirmed`` the latest read that decided exactly the check's verdict by
    the reader's own gates and a route the check lists, with its counts. A
    read that decides nothing, or decides only what a check behind or ahead
    of the page allows, leaves both; a read while the check names someone
    the list does not give once is the page's word all the same (its
    seventh review: passed over, a contradiction read during such a hold was
    lost); a withdrawn check leaves no confirmation. Everything else is presented from them and the check
    (:func:`present`), the same way read or not, so an edited check is never
    shown on an older page's word (its seventh review: a check changed and
    changed back, a typo in the entry, or a check changed while the page was
    unread, showed a verdict a later read had contradicted)."""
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
    held = read.get("held")
    for verdict, why in ((read.get("call"), unchecked_why(rid, read.get("call"))
                          if read.get("call") else None),
                         (read.get("runoff"), unchecked_runoff_why(rid, read.get("runoff"))
                          if read.get("runoff") else None)):
        if verdict and why:
            held = f"not checked: {why}"
    D = _decision(read, people)
    decided = _decided_of(last)
    confirmed = _confirmed_of(last)
    side = _beside(D, ev) if D is not None and ev is not None and not ev["missing"] else None
    if D is not None and side != "behind" and not (side == "ahead" and not D.get("pair")):
        # A read behind the check (only the runoff a checked December winner
        # was between) says nothing new and never replaces the latest word:
        # read as one, a page fallen behind released a December call set
        # aside for another winner. A read ahead of it, a checked runoff's
        # December winner over those very two, is the page's latest word
        # (its eighth review: dropped, the check brought up to that winner
        # said no read had decided it); one that names no two says nothing
        # of them, and is not.
        decided = dict(D, day=today.isoformat())
        # A check whose names the list does not give once matches no
        # decision: a decision's names, its December pair's included, are
        # the list's (_match).
        if ev is not None and _confirms(D, ev):
            confirmed = dict(D, day=today.isoformat())
    decided, confirmed = _today_ids(decided, people), _today_ids(confirmed, people)
    if decided:
        record["decided"] = decided
    if confirmed:
        record["confirmed"] = confirmed
    # The read's own reason, apart from whether a check covers it: a race
    # not read next time keeps it (:func:`_kept_held`).
    record["readHeld"] = read.get("held") or None
    source = "the Commission's page" if office is not None else "the page"
    if D is None:
        how = "silent"
    elif ev is None:
        how = "decides"
    else:
        how = _beside(D, ev) or ("agrees" if _match(D, ev) in ("same", "unknown") else "decides")
    return present(rid, record, last, ev, people, today, source=source, how=how, held=held,
                   now=(D or {}).get("names"))


def _confirmed_of(last):
    """The last confirmation a record keeps (``confirmed``), else None - as
    :func:`_decided_of` reads ``decided``."""
    conf = (last or {}).get("confirmed")
    return conf if isinstance(conf, dict) and conf.get("names") else None


def _today_ids(fact, people):
    """*fact*, a decision a record keeps, with today's list's ids for its
    names - its call's and its runoff's too - and none where a name is not
    on the list once, which :func:`_off_list` then holds (a list's ids are
    its order: its ninth review found rows renumbered beside a decision
    under the old ids, one id two people in one record)."""
    if not fact:
        return fact
    people = people or ()
    fact = dict(fact)
    ids = _ids_by_name(list(fact.get("names") or ()), people)
    fact["ids"] = sorted(ids) if ids else []
    if fact.get("call"):
        own = _ids_by_name([fact["call"].get("name")], people)
        fact["call"] = dict(fact["call"], id=own[0] if own else None)
    if fact.get("runoff"):
        own = _ids_by_name(list(fact["runoff"].get("names") or ()), people)
        fact["runoff"] = dict(fact["runoff"], ids=own or [])
    return fact


def _off_list(decided, people):
    """Whether a decision names someone the race's list no longer gives
    once: it was read before the list changed, and today's names cannot say
    whether it is the check's verdict or another."""
    names = list(decided.get("names") or ()) + list(decided.get("pair") or ())
    return any(_ids_by_name([n], people or ()) is None for n in names)


def present(rid, record, last, ev, people, today, source="the page", how="silent", held=None,
            now=None):
    """*record*'s result and every field said of it, from its ``decided``
    and ``confirmed`` and the check as it stands (*ev*,
    :func:`entry_verdict`), *last* the race's previous record (for the days a
    hold was first seen). *how* says what this run's read did ("silent",
    "agrees", "behind", "ahead", "decides", "notRead"), *held* is
    the read's own reason and *now* the names it decided.

    The check's verdict is shown where the page's latest word does not
    decide otherwise (being behind or ahead of it is not otherwise) and a
    read confirms exactly that verdict as the check stands
    (:func:`_confirms`): the latest word itself, else the latest
    confirmation the record keeps. A withdrawn check keeps no confirmation,
    and a word read, or carried, while no check stood confirms nothing
    (``noCheck``): a check recorded or restored waits for a read made under
    it (its fifth review). Held otherwise, saying why: a contradiction since
    the day of the word, a name the list does not give once, a word read
    under names the list no longer gives, or no read that confirms the check
    as it stands, with the one reason each read falls short."""
    for key in _DISPLAY:
        record.pop(key, None)
    decided = record.get("decided")
    confirmed = record.get("confirmed")
    today_s = today.isoformat()
    last = last or {}

    def since(kind, names):
        before = last.get(kind) or {}
        return before.get("since") if sorted(before.get("names") or ()) == sorted(names) else None

    def hold(why_):
        record.update(result=HELD, held=why_ + (f"; {held}" if held and held not in why_ else ""))

    def awaiting(why_, after=False):
        record["awaitingPage"] = {"names": list(ev["names"]), "since": (
            (last.get("listChanged") or {}).get("since") if after and last.get("listChanged")
            else None) or since("awaitingPage", ev["names"]) or today_s}
        if after:
            record["awaitingPage"]["afterList"] = True
        hold(why_)

    if ev is None:
        # A withdrawn check keeps no confirmation, whoever presents the
        # record, and the page's word read or carried meanwhile confirms
        # nothing: a check recorded or restored waits for a read made under
        # it (its fifth review).
        record.pop("confirmed", None)
        if decided and not decided.get("noCheck"):
            record["decided"] = decided = dict(decided, noCheck=today_s)
        if decided:
            # The page's latest word, as a read of it says, and a later
            # read's own reason beside it (its eighth review: said
            # otherwise, an unchecked call left governor-call-unchecked for
            # a hold; its ninth: a read held by its own gates dropped the
            # call the record still keeps).
            line = _not_checked(rid, decided) if decided.get("gated") else None
            if line and held and held.startswith("not checked"):
                why_ = held
            else:
                why_ = ((f"{line} (the read of {decided.get('day')})" if line else
                         f"{source} decided {_said(decided)} on {decided.get('day')} by its "
                         f"statuses alone, its own gates holding, and {_no_check(rid)}: "
                         "nothing is shown") + (f"; {held}" if held else ""))
            record.update(result=HELD, held=why_)
        elif held:
            record.update(result=HELD, held=held)
        else:
            record["result"] = UNCALLED
    elif ev["missing"]:
        before = set((last.get("listNames") or {}).values())
        for fact in (decided, confirmed):
            if fact:
                before.update(fact.get("names") or ())
                before.update(fact.get("pair") or ())
        before.update((last.get("listChanged") or {}).get("names") or ())
        before.update((last.get("contradicts") or {}).get("was") or ())
        changed = [n for n in ev["missing"] if n in before]
        unlisted = [n for n in ev["missing"] if n not in before]
        if changed:
            record["listChanged"] = {"names": changed,
                                     "since": since("listChanged", changed) or today_s}
        if unlisted:
            record["entryUnlisted"] = {"names": unlisted,
                                       "since": since("entryUnlisted", unlisted) or today_s}
        if last.get("contradicts"):
            record["contradicts"] = last["contradicts"]
        hold("the check records " + _what(ev) + ", and "
             + (f"the race's list no longer gives {_listed(changed)} once" if changed else "")
             + (" and " if changed and unlisted else "")
             + (f"the race's list does not print {_listed(unlisted)} once (the entry may "
                "misspell the name)" if unlisted else "")
             + ": nothing is shown until the entry and the list give the same names "
             "(a list's ids are its order)")
    elif not decided:
        awaiting(f"the check records {_what(ev)}, which no read of {source} has decided as "
                 "this reader reads it")
    elif _off_list(decided, people):
        # Read under names the list no longer gives: whether it is the
        # check's verdict or another, today's names cannot say.
        awaiting(f"the check records {_what(ev)}, and the read of {decided.get('day')} "
                 f"decided {_said(decided)} under names the race's list no longer gives: "
                 f"shown once a read of {source} decides it")
    else:
        match, beside = _match(decided, ev), _beside(decided, ev)
        # The latest word confirms the check itself where it can - read
        # under a check a person has since corrected to it, it was said to
        # have held its own gates when it had not - but never a word read,
        # or carried, while no check stood; else the latest confirmation the
        # record keeps.
        proof = next((fact for fact in (decided, confirmed)
                      if _confirms(fact, ev) and not fact.get("noCheck")), None)
        if match == "other" and not beside:
            aside = {
                "was": list(ev["names"]), "wasResult": ev["result"], "wasRound": ev["round"],
                "now": list(decided.get("names") or ()), "nowResult": decided.get("result"),
                "nowRound": decided.get("round")}
            if ev["round"] == "runoff":
                aside["wasPair"] = sorted(ev["entry"].get("runoff") or ())
            if decided.get("pair"):
                aside["nowPair"] = decided["pair"]
            # The same set-aside keeps the day it began, whatever later read
            # decides it again (its ninth review: it moved to each).
            before = last.get("contradicts") or {}
            begun = (before.get("since") if {k: v for k, v in before.items() if k != "since"}
                     == aside else None) or decided.get("day")
            record["contradicts"] = dict(aside, since=begun)
            hold(f"since {begun} {source} has decided {_said(decided)}, where the "
                 f"check records {_what(ev)}: neither is shown until a read decides the check's "
                 "verdict, or a person checks the page against the office's count (rule 64)")
        elif proof is None:
            if match in ("same", "unknown"):
                short = _short_of(decided, ev)
                if short is None:
                    # It confirms the check but for when it was read: while
                    # no check stood, or before a check was withdrawn.
                    short = ("while no check of the race stood"
                             if decided["noCheck"] == decided.get("day")
                             else f"; from {decided['noCheck']} no check of the race stood")
                why_ = (f"the check records {_what(ev)}, which {source} decided on "
                        f"{decided.get('day')}" + ("" if short.startswith(";") else " ")
                        + short)
            elif beside == "behind":
                why_ = (f"the check records {_what(ev)}; the page's latest word, the read of "
                        f"{decided.get('day')}, decides only the runoff that round was between")
            elif beside == "ahead":
                why_ = (f"the check records {_what(ev)}; the page's latest word, the read of "
                        f"{decided.get('day')}, names {_listed(decided.get('names'))} the "
                        "December round's winner over "
                        f"{_listed(decided.get('pair') or sorted(ev['names']))}, which no check "
                        "covers yet")
            else:
                why_ = (f"the check records {_what(ev)}, which no read of {source} has decided "
                        "as this reader reads it")
            if confirmed and confirmed != decided:
                why_ += (f"; the read of {confirmed.get('day')} confirmed "
                         + (f"{_said(confirmed)}, which is not the check's verdict as it stands"
                            if _match(confirmed, ev) == "other"
                            else f"it {_short_of(confirmed, ev)}"))
            awaiting(why_ + ": shown once a read confirms it")
        else:
            record.update(_shown(ev, proof), result=ev["result"], checked=ev["entry"])
            if proof.get("day") != today_s:
                record["keptFrom"] = proof.get("day")
            if how == "behind" or beside == "behind":
                record["pageBehind"] = today_s
            last_kind = next((k for k in ("contradicts", "listChanged", "awaitingPage")
                              if last.get(k)), None)
            if last.get("result") == HELD and last_kind:
                kind = ("listChanged" if last_kind == "listChanged" or (
                    last_kind == "awaitingPage" and last["awaitingPage"].get("afterList"))
                    else {"contradicts": "setAside", "awaitingPage": "awaitingPage"}[last_kind])
                record["released"] = {kind: last[last_kind].get("since")}
            said = {
                "silent": f"{source} decides nothing now",
                "notRead": ("this run did not read the race's page" if source == "the page"
                            else f"this run did not read {source}"),
                "agrees": f"{source} decides the same now",
                "decides": f"{source} decides the same now",
                "ahead": (f"{source} names {_listed(now or [])} the December round's winner, "
                          "which no check covers yet"),
                "behind": (f"{source} shows only the runoff the checked December round was "
                           "between"),
            }.get(how)
            if record.get("keptFrom"):
                record["held"] = (f"{said}: the checked verdict stands (rule 8)"
                                  + (f"; {held}" if held else ""))
            elif held:
                record["held"] = held
            if beside == "ahead" and how != "ahead":
                record["held"] = ((record.get("held") + "; ") if record.get("held") else "") + (
                    f"the page's latest word, the read of {decided.get('day')}, names "
                    f"{_listed(decided.get('names'))} the December round's winner, which no "
                    "check covers yet")
    if record.get("office") and not (record.get("result") in (CALLED, RUNOFF)
                                     and not record.get("keptFrom")):
        # The office's own read is evidence, never a verdict one field down:
        # its call stands in the record only where it is the record's own
        # checked verdict, and an unchecked one is in the held line alone.
        record["office"] = dict(record["office"], call=None, runoff=None)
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
    last = {}
    for rid, record in (previous.get("races") or {}).items():
        if isinstance(record, dict):
            last[rid] = record
        else:
            # A hand-edited record that is no record is read as none, never a
            # crash that loses every other race's read (rule 8).
            log(f"    [warn] {rid}: the cache's record is not a record ({record!r}); read afresh")
    people = people or list_people(root)
    rids = sorted(people, key=lambda rid: ((last.get(rid) or {}).get("read") or "", rid))
    if only:
        rids = [rid for rid in rids if rid in only]
    started = time.monotonic()
    out = {"races": dict(last), "unread": {}}
    read_any = False
    attempted, read_today = set(), set()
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
        except OfficeUnread as exc:
            out["unread"][rid] = f"{exc}; the last read stands"
            log(f"    [warn] {rid}: {exc}; the last read stands")
            continue
        except Exception as exc:                   # one page's surprise stops no other
            out["unread"][rid] = (f"the reader failed on {title!r} ({type(exc).__name__}: "
                                  f"{exc}); the last read stands")
            log(f"    [warn] {rid}: the reader failed on {title!r} ({exc!r}); the last read stands")
            continue
        read_any = True
        read_today.add(rid)
        record = out["races"][rid]
        log(f"  {rid}: {record['result']}"
            + (f" - {record['call']['name']} ({record['call'].get('route')})"
               if record.get("call") else "")
            + (f" - {record['held']}" if record.get("held") else ""))
    # Every race this run did not read is presented again from the page's
    # last decision and the check as it stands: a check withdrawn or changed
    # while the page was unread is never shown on an older word (its sixth
    # and seventh reviews).
    for rid in sorted(out["races"]):
        if rid not in read_today and rid in people:
            try:
                out["races"][rid] = represent(rid, out["races"][rid], people[rid], today)
            except Exception as exc:       # a hand-edited record no reader can take
                # Read as none, as a record that is no record is, never a
                # crash that loses every other race's read (its ninth review).
                out["races"].pop(rid)
                earlier = out["unread"].get(rid)
                out["unread"][rid] = (f"the cache's record could not be read ({type(exc).__name__}"
                                      f": {exc}), so nothing of it stands"
                                      + (f" (and this run: {earlier})" if earlier else ""))
                log(f"    [warn] {rid}: the cache's record could not be read ({exc!r}); "
                    "nothing of it stands")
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
            # The race's one source unread: the race is unread, its last read
            # standing, as any page's (its eighth review: recorded as read
            # that day, it moved asOf, re-dated a read nobody made and was
            # never stale).
            raise OfficeUnread(f"the Commission's page could not be read: {exc}") from exc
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


class OfficeUnread(Exception):
    """The Commission's page, the Northern Mariana Islands' one source,
    could not be read: the race is unread this run (rule 8)."""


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
