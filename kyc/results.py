"""Primary election results: who is still in each race.

The FEC's register says who *filed*. It does not say who lost. TX-18 held its
primary on 3 March 2026 and a runoff on 26 May, and in September every
candidate who lost was still ``candidate_status=C, candidate_inactive=False``
- the only person the FEC had marked inactive was one who had died. So a page
built from the FEC alone showed twelve people for a seat with two nominees,
which is misleading in the opposite direction from the problem it fixed.

No free, structured, authoritative source of primary results exists. What does
exist is Wikipedia's per-state election pages, whose results tables are built
from a small family of templates with the winner marked *by template name*:

    {{Election box winning candidate with party link no change
    | candidate = [[Christian Menefee]] (incumbent)
    | votes = 43,750

That explicit marker is what makes this usable. Nothing here infers a result
from a vote count, and nothing is ever deleted: a candidate the page says lost
gets ``raceStatus = "eliminated"`` on their profile and is hidden from the
default view behind a toggle, which is reversible and visible.

Two gates keep it conservative:

* The FEC's own election calendar decides whether a primary has happened. A
  race whose primary is in the future is never touched, however Wikipedia has
  drafted its tables.
* A Wikipedia name is matched to a filing only within one race, on an exact
  folded surname plus a given-name prefix, and only when exactly one filing
  matches. Anything ambiguous is reported and left alone.

    python build_profile_site.py results          # refresh
    python build_profile_site.py results --check  # report from the cache
"""

import collections
import datetime
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from . import election_law
from .normalize import fill_field


CACHE_PATH = os.path.join("candidate_profiles_site", "data", "primary_results.json")

WIKI_API = "https://en.wikipedia.org/w/api.php"
_UA = {"User-Agent": "know-your-candidate/2.1 (open-source civic data project)"}
_TIMEOUT = 45
_GAP = 1.5  # Wikimedia throttles unregistered clients hard; a full run is ~85 pages

CYCLE = 2026

NOMINEE = "nominee"
ELIMINATED = "eliminated"
WITHDRAWN = "withdrawn"
ADVANCED = "advanced"   # through to a runoff that has not happened yet

# Filed with the FEC, but absent from the primary results for a race whose
# primary has happened. This is not "eliminated" - the page never listed them
# as running - and it is not an inference about why. Primary tables are copied
# from official returns, which name everyone who was on the ballot, so it means
# what it says: they filed, and they were not listed.
UNLISTED = "unlisted"

# After the general election, from the same pages and the same template: the
# November table's marked winner, everyone else on that ballot, and the two a
# general-election runoff is between (Georgia's, Louisiana's December round).
# Read only once Election Day has passed (general_held); a table with no
# marked winner leaves everyone as they were - the count is continuing.
ELECTED = "elected"
DEFEATED = "defeated"
RUNOFF = "runoff"

# On a state's list of candidates qualified for a November open primary,
# before it is counted (kyc/qualified.py: Louisiana's House seats). Not a
# nominee: nobody has won anything yet.
QUALIFIED = "qualified"

# Off the November ballot: the primary settled them out. Someone DEFEATED in
# November was on it, and stays in view beside the person who beat them.
OFF_BALLOT = (ELIMINATED, WITHDRAWN, UNLISTED)
# On the November ballot, before and after it is counted.
NOVEMBER = (NOMINEE, ELECTED, DEFEATED, RUNOFF, QUALIFIED)

# Who is elected, and how the candidates reach the ballot, are one table keyed
# on the state and the office (kyc/election_law.py): an all-party primary
# (California's and Washington's top two, Alaska's top four), a count by
# ranked choice (Maine's and Alaska's for Congress), a majority or a runoff
# (Georgia's, and Guam's and the Virgin Islands' Delegates). These two names
# are views of it by state, kept for one release; nothing here decides by them.
ALL_PARTY_PRIMARIES = election_law.ALL_PARTY_PRIMARIES_BY_STATE
RANKED_CHOICE = election_law.RANKED_CHOICE_BY_STATE


class ResultsError(RuntimeError):
    pass


# ------------------------------------------------------------------ calendar

# A total order for /election-dates/ rows (see fec.fetch_pages).
CALENDAR_SORT = ("election_state", "office_sought", "election_type_id",
                 "election_district", "election_date", "create_date")


def fetch_dates(cycle=CYCLE):
    """``{(state, office): {"primary": date, "runoff": date}}`` from the FEC."""
    from . import fec

    # Unsorted, the three calendar pages shuffled between requests and Rhode
    # Island's Senate primary was never returned. This order is unique except
    # for rows the FEC itself lists twice, which are identical.
    rows, count = fec.fetch_pages("/election-dates/", {"election_year": cycle}, CALENDAR_SORT)
    if len(rows) != count:
        raise ResultsError(f"the FEC calendar returned {len(rows)} of {count} rows")
    out = {}
    for row in rows:
        state = row.get("election_state")
        office = row.get("office_sought")
        kind = row.get("election_type_id") or ""
        when = (row.get("election_date") or "")[:10]
        if not (state and office in ("H", "S") and when):
            continue
        slot = out.setdefault((state, office), {"primary": None, "runoff": None})
        # Some states list a date per district; keep the earliest primary
        # and the latest runoff, which brackets the whole process.
        if kind == "P" and (slot["primary"] is None or when < slot["primary"]):
            slot["primary"] = when
        elif kind == "R" and (slot["runoff"] is None or when > slot["runoff"]):
            slot["runoff"] = when
    if not out:
        raise ResultsError("the FEC returned no election dates")
    return out


def effective_dates(dates, senate_states=(), log=None):
    """The FEC calendar with the curated corrections laid over it.

    Returns ``(dates, notes)``. Two corrections:

    * ``overrides.OPEN_PRIMARY_SEATS`` replaces a seat's slot outright. The
      FEC's "primary" for Louisiana's House seats in 2026 is the end of
      qualifying, not an election, and reading it as one crowned every person
      Wikipedia listed in a vote-less November box as the nominee.
    * A state with a Senate race whose Senate slot has no primary date takes
      its House primary date. State primaries are held statewide on one day;
      the FEC listed Rhode Island's House primary (2026-09-09) and no Senate
      one, so S-RI-2026 could never settle.

    Each correction is described in ``notes``, and *log* (when given) is
    told, so a borrowed date is never silent.
    """
    from .overrides import OPEN_PRIMARY_SEATS

    out = {key: dict(slot) for key, slot in (dates or {}).items()}
    notes = []
    for state in sorted(set(senate_states)):
        # Only where the FEC lists a 2026 Senate election at all. People
        # file for Senate seats that are not up this cycle (Arizona,
        # California, New York ...); those states have no Senate slot, and
        # borrowing a date for them would "settle" a race that does not exist.
        slot = out.get((state, "S"))
        house = (out.get((state, "H")) or {}).get("primary")
        if slot is not None and not slot.get("primary") and house:
            out[(state, "S")] = dict(slot, primary=house)
            notes.append({"kind": "senate-from-house", "seat": f"{state}-S",
                          "text": f"{state} Senate: the FEC calendar has no primary date; "
                                  f"using {state}'s House primary date {house} "
                                  f"(state primaries are statewide)"})
    for (state, office, cycle), fixed in sorted(OPEN_PRIMARY_SEATS.items()):
        if cycle != CYCLE:
            continue
        fec_slot = (dates or {}).get((state, office)) or {}
        out[(state, office)] = {"primary": fixed["primary"], "runoff": fixed.get("runoff")}
        if (fec_slot.get("primary"), fec_slot.get("runoff")) != (fixed["primary"], fixed.get("runoff")):
            notes.append({"kind": "open-primary", "seat": f"{state}-{office}",
                          "text": f"{state}-{office}: open primary {fixed['primary']}, runoff "
                                  f"{fixed.get('runoff')} per overrides.OPEN_PRIMARY_SEATS; "
                                  f"the FEC calendar says primary {fec_slot.get('primary')}, "
                                  f"runoff {fec_slot.get('runoff')}"})
    for note in notes:
        if log:
            log(f"    [note] {note['text']}")
    return out, notes


def seat_slot(dates, rid):
    """``{"primary", "runoff"}`` for one seat: the state's calendar, or the
    seat's own where ``overrides.SEAT_PRIMARY_DATES`` holds one (Alabama's
    four districts moved to an August special primary)."""
    from .overrides import SEAT_PRIMARY_DATES

    fixed = SEAT_PRIMARY_DATES.get(rid)
    if fixed:
        return {"primary": fixed["primary"], "runoff": fixed.get("runoff")}
    parts = rid.split("-")
    return dict((dates or {}).get((parts[1], "S" if parts[0] == "S" else "H")) or {})


def open_primary(state, office, cycle=CYCLE):
    """True for a seat whose first round is a nonpartisan primary in November."""
    from .overrides import OPEN_PRIMARY_SEATS

    return (state, office, cycle) in OPEN_PRIMARY_SEATS


def primary_settled(dates, state, office, today, open_seat=False):
    """True when this seat's results can be read.

    For a party primary that is once the primary - and its runoff, if any -
    has happened: a first round alone cannot say who the nominee is, and the
    page may never tabulate the runoff (TX-32's Ryan Binkley).

    *open_seat* is a seat whose first round is a nonpartisan primary on
    general-election day (:func:`open_primary`). That first round is itself a
    result - who advanced, who is out, or who won outright - so the seat
    opens once the primary has happened. Waiting for the runoff, as the
    party-primary gate does, kept every Louisiana House candidate "still
    running" for the six weeks between November 3 and the December 12
    runoff. :func:`resolve_race` reads the runoff table only once
    :func:`runoff_held`.

    A seat with no primary at all (``overrides.NO_PRIMARY_SEATS``: American
    Samoa's, the Northern Mariana Islands') opens from the day after
    Election Day, when its November table can be read as a result: with no
    primary date it was never read, and no result could reach it.
    """
    from .overrides import NO_PRIMARY_SEATS

    if (state, office) in NO_PRIMARY_SEATS:
        return general_held(today)
    slot = dates.get((state, office))
    if not slot or not slot.get("primary"):
        return False
    latest = slot["primary"] if open_seat else (slot.get("runoff") or slot["primary"])
    return latest < today.isoformat()


def general_day(year=CYCLE):
    """Election Day: the Tuesday after the first Monday in November."""
    day = datetime.date(year, 11, 1)
    while day.weekday() != 0:
        day += datetime.timedelta(days=1)
    return day + datetime.timedelta(days=1)


def general_held(today, year=CYCLE):
    """True from the day after Election Day: no November table is read as a
    result before the polls have closed everywhere."""
    return today > general_day(year)


def general_runoff_held(state, today, office):
    """True when the law holds a general election runoff for *office* in
    *state* (kyc/election_law.py) and its date has passed."""
    entry = election_law.general_runoff(state, office)
    return bool(entry) and entry[0] < today.isoformat()


def _general_runoffs():
    """The states any of whose offices go to a general election runoff, by
    state (a view for one release; the reader asks election_law by office)."""
    return election_law.GENERAL_RUNOFFS_BY_STATE


def runoff_held(dates, state, office, today):
    """True when this seat has a runoff date and it has passed."""
    runoff = (dates.get((state, office)) or {}).get("runoff")
    return bool(runoff) and runoff < today.isoformat()


# ----------------------------------------------------------------- wikipedia

_STATE_NAMES = None


def state_name(code):
    """``"TX"`` -> ``"Texas"``, in the casing Wikipedia titles use."""
    global _STATE_NAMES
    if _STATE_NAMES is None:
        from .normalize import US_STATES

        small = {"of"}
        _STATE_NAMES = {}
        for name, abbr in US_STATES.items():
            words = [w.lower() if w.lower() in small else w.capitalize()
                     for w in name.split()]
            _STATE_NAMES[abbr] = " ".join(words)
    return _STATE_NAMES.get(code)


def page_titles(state, office, cycle=CYCLE):
    """Candidate article titles for a state's races, most likely first."""
    name = state_name(state)
    if not name:
        return []
    if office == "H":
        # Territories and DC take "the" and some a longer name: on 2026-10-01
        # the delegates' articles were "... election in the District of
        # Columbia", "... in the United States Virgin Islands" and "... in the
        # Northern Mariana Islands". Asking only for the bare name read no
        # outcome for Norton or Plaskett at all.
        names = [name, f"the {title_name(state)}"]
        titles = []
        for n in names:
            titles += [
                f"{cycle} United States House of Representatives elections in {n}",
                f"{cycle} United States House of Representatives election in {n}",
            ]
        return titles
    return [
        f"{cycle} United States Senate election in {name}",
        f"{cycle} United States Senate special election in {name}",
    ]


# The name a territory goes by in an article title, where it is not the
# roster's. "Virgin Islands" alone is the British territory too.
TITLE_NAMES = {"VI": "United States Virgin Islands"}


def title_name(code):
    """The name a Wikipedia article's title gives a place: the roster's
    ("Texas", "Northern Mariana Islands"), or ``TITLE_NAMES``'s where the
    title takes a longer one. One helper for every reader that builds a
    title from a place (rule 12): the House races' here, the governors'
    race's for the polls (``odds.governor_page_title``) and for the
    photographs (``statewide_photos.race_titles``). Each built its own:
    the polls' reader asked for "2026 Virgin Islands gubernatorial
    election" while the photographs' asked, by a special case of its own,
    for "2026 United States Virgin Islands gubernatorial election", the
    title data/statewide_photos.json records as the article's."""
    return TITLE_NAMES.get(code) or state_name(code)


# The form the title of a race for governor's own article gives a place,
# where it is not ``title_name``'s. Wikipedia titles Guam's races for
# governor by its adjective ("2018 Guamanian gubernatorial election", "2022
# Guamanian gubernatorial election") and moved the 2026 article to "2026
# Guamanian gubernatorial election" on 2026-11-29 (read 2026-12-01: the old
# title redirects there), while its House race stays "... election in Guam".
# The refresh of 2026-11-30 failed on TestOneTitleForAGovernorsRace: the
# photographs' reader followed the redirect and recorded the new title, which
# the polls' reader, asking for the old one, did not.
GOVERNOR_TITLE_NAMES = {"GU": "Guamanian"}


def governor_title_name(code):
    """The place as the title of its race for governor writes it:
    ``GOVERNOR_TITLE_NAMES``'s form, else :func:`title_name`'s. One helper
    for the polls' reader (``odds.governor_page_title``) and the
    photographs' (``statewide_photos.race_titles``), rule 12."""
    return GOVERNOR_TITLE_NAMES.get(code) or title_name(code)


class PageMissing(Exception):
    """The article definitely does not exist - a fact, not a failure."""


def fetch_wikitext(title):
    """The article's source, following redirects.

    Raises :class:`PageMissing` when Wikipedia says the page does not exist,
    and :class:`~kyc.portraits.PortraitError` when the request could not be
    completed. The distinction is rule 8: a throttled request (Wikipedia
    returns 429 freely) is not evidence the page is absent, and treating it as
    such silently emptied results for 55 states on the first full run.
    """
    return fetch_wikitext_titled(title)[0]


def fetch_wikitext_titled(title):
    """``(source, title)``: the article's source, following redirects, and
    the title of the article the redirects end at - the one a page quoting
    the article names (rule 75: a title a source gives in quotation marks
    is the source's). "2024 United States House of Representatives election
    in District of Columbia" is a redirect to "... in the District of
    Columbia", and "2018 ... election in American Samoa" to "2018 American
    Samoan general election": quoted as asked, the seat fold named 21
    articles by titles they do not have. Raises as :func:`fetch_wikitext`."""
    read = fetch_revision(title)
    return read["text"], read["title"]


def fetch_revision(title):
    """``{"text", "title", "revid", "timestamp"}``: :func:`fetch_wikitext_titled`
    with the revision the text is, for a reader whose cache records what each
    read relied on (kyc/governor_results.py, rule 107). One request, the
    same as theirs. Raises as :func:`fetch_wikitext`."""
    from .portraits import _get  # the backoff that honours Retry-After

    params = {
        "action": "query", "prop": "revisions", "rvprop": "content|ids|timestamp",
        "rvslots": "main", "titles": title, "redirects": "1",
        "format": "json", "formatversion": "2",
    }
    url = f"{WIKI_API}?{urllib.parse.urlencode(params)}"
    payload = json.loads(_get(url, timeout=_TIMEOUT).decode("utf-8"))
    page = (payload.get("query", {}).get("pages") or [{}])[0]
    if page.get("missing") or "revisions" not in page:
        raise PageMissing(title)
    revision = page["revisions"][0]
    return {"text": revision["slots"]["main"]["content"], "title": page.get("title") or title,
            "revid": revision.get("revid"), "timestamp": revision.get("timestamp")}


# ------------------------------------------------------------------- parsing

_BOX = re.compile(r"\{\{Election box begin[^}]*?\|\s*title\s*=\s*([^\n|}]+).*?\{\{Election box end\}\}",
                  re.S | re.I)
# A row's body is any text and templates nested up to two deep. The body
# once had to resume with "|" after a nested template, so a row holding
# "|candidate = {{nowrap|[[Raphael Warnock]] (incumbent)}}" or "|change =
# {{nowrap|N/A}}" on a line of its own matched nothing: the 2022 Georgia
# Senate page lost both runoff candidates' November rows, and Warnock read
# as "withdrawn".
_ROW = re.compile(
    r"\{\{Election box (?P<kind>winning candidate|candidate)[^|}]*"
    r"(?P<body>(?:[^{}]|\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\})*)\}\}",
    re.S | re.I,
)
_LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_MARKUP = re.compile(r"'{2,}|<[^>]+>|\([^)]*\)")


def template_fields(body):
    """``{name: value}`` from the ``|name=value`` parameters of one template.

    Splits on the pipes that separate parameters and on nothing else. A value
    routinely contains its own pipes - every piped link does,
    ``[[Al Green (politician)|Al Green]]`` - so a naive split truncated names
    at the link's display text; the line-based regex that replaced it then
    swallowed whole one-line rows, so Michigan's Senate page yielded a
    candidate named ``"Haley Stevens|party=Democratic Party |votes=731,160"``
    and every one of that state's primary results went unread.
    """
    fields, depth, start = {}, 0, 0
    text = body or ""
    parts = []
    i = 0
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
        if text[i] == "|" and depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    for part in parts:
        name, eq, value = part.partition("=")
        if eq and name.strip():
            fields[name.strip().lower()] = value.strip()
    return fields


# A ballot line that is not a person: an undecided slot or the write-in tally.
_PLACEHOLDER = re.compile(
    r"^(tbd|tba|to be (determined|announced)|none|vacant|write-?ins?|others?|"
    r"scattering|blank|no candidate|nominee|over-?votes?|under-?votes?)\b", re.I)


def link_target(raw):
    """The article a ballot line links to, or ``None``.

    ``[[Al Green (politician)|Al Green]]`` -> ``Al Green (politician)``. The
    state's election page linking a candidate to an article is the same kind
    of authority as the bioguide -> Wikipedia mapping for members: an editor
    asserted that this article is about this person on this ballot. It is
    what lets a filed candidate carry a portrait (rule 24 forbids guessing
    one) and a link to their article.
    """
    for match in _LINK.finditer(raw or ""):
        target = match.group(1).split("#")[0].strip()
        if target and ":" not in target:   # skip File:, Category:, wikt: ...
            return target[0].upper() + target[1:]
    return None


_TEMPLATE = re.compile(r"\{\{([^{}]*)\}\}")

# Templates whose parameters are the words of a name, in order.
_NAME_TEMPLATES = {"sortname", "sort name"}


def _unwrap_template(match):
    """``{{nowrap|John Salvesen}}`` -> ``John Salvesen``.

    A formatting template wrapped around a name is still the name: GA-5's
    infobox wrote ``{{nowrap|John Salvesen}}`` and the race listed him twice,
    once under each spelling. ``{{sortname|First|Last}}`` is the name's two
    halves. Anything else - a citation, a flag - is not part of the name.
    """
    parts = list(template_fields_positional(match.group(1)))
    head = parts[0].strip().lower() if parts else ""
    args = [p.strip() for p in parts[1:] if "=" not in p]
    if head in _NAME_TEMPLATES:
        return " ".join(args[:2])
    if head in ("nowrap", "nobr", "nowrap begin", "small", "big", "nobold",
                "noitalic", "abbr", "lang", "nowr", "no wrap"):
        return args[-1] if head == "lang" else (args[0] if args else "")
    return ""


def template_fields_positional(body):
    """A template's parts split on its top-level pipes, name first."""
    depth, start, i = 0, 0, 0
    text = body or ""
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
        if text[i] == "|" and depth == 0:
            yield text[start:i]
            start = i + 1
        i += 1
    yield text[start:]


def clean_name(raw):
    """``[[Al Green (politician)|Al Green]] (incumbent)`` -> ``Al Green``."""
    text = raw or ""
    for _ in range(4):                      # innermost templates first
        unwrapped = _TEMPLATE.sub(_unwrap_template, text)
        if unwrapped == text:
            break
        text = unwrapped
    text = _LINK.sub(lambda m: m.group(2) or m.group(1), text)
    text = _MARKUP.sub("", text)
    text = text.replace("{{", "").replace("}}", "")
    return " ".join(text.split())


def _is_withdrawn(raw):
    return "withdrawn" in (raw or "").lower() or "withdrew" in (raw or "").lower()


def parse_boxes(text):
    """Every results table in *text*, as ``(title, rows)``.

    A row is ``{"name", "won", "withdrawn", "votes"}``. ``won`` comes only from
    the template's own name - "winning candidate" - never from the count.
    Each row also carries ``boxVotes``: every vote its table counts - the
    larger of the table's own total and the sum of its lines, placeholders
    and write-ins included - or ``None`` while a line it holds has no count
    (a "TBD" slot). A majority is of that, never of the named rows alone.
    ``boxOnce`` is the same with each person counted once (their "Total" row
    where a fusion table gives one, :func:`_counted`): what a margin is a
    share of.
    """
    boxes = []
    for match in _BOX.finditer(text or ""):
        title = match.group(1).strip()
        rows, lines, uncounted = [], [], False
        for row in _ROW.finditer(match.group(0)):
            fields = template_fields(row.group("body"))
            raw = fields.get("candidate", "")
            name = clean_name(raw)
            count = _count(fields.get("votes"))
            if not name or _PLACEHOLDER.match(name):
                if count is None:
                    uncounted = True
                else:
                    lines.append(count)
                continue
            lines.append(count or 0)
            rows.append({
                "name": name,
                "won": row.group("kind").lower().startswith("winning"),
                "withdrawn": _is_withdrawn(raw),
                # Through _count: a bold or referenced count is a count.
                "votes": count,
                # "Democratic Party (United States)", "[[Independent
                # politician|Independent]]" - the ballot's word on party.
                "party": clean_name(fields.get("party", "")) or None,
                "article": link_target(raw),
                # "[[Brian McGinnis]] (Write-in)", or a row on the "Write-in"
                # line: named, and not printed on the ballot (rule 77).
                "writeIn": bool(_WRITE_IN_ROW.search(raw + " " + fields.get("party", ""))
                                or _WRITE_IN_LINE.match(fields.get("party", "").strip())),
            })
        total = 0
        for other in _BOX_COUNTED.finditer(match.group(0)):
            count = _count(template_fields(other.group("body")).get("votes"))
            if other.group("kind").lower() == "total":
                total = max(total, count or 0)          # the larger, if two
            elif count is None:
                uncounted = True
            else:
                lines.append(count)
        named = sum(r["votes"] or 0 for r in rows)
        once = max(total, sum(lines) - named + sum(_counted(rows).values()))
        total = max(total, sum(lines))
        for row in rows:
            row["boxVotes"] = None if uncounted else total
            # The same with each person counted once: New York's fusion
            # tables give a person a row a line and a "Total" row besides,
            # and summed line by line every vote is there twice.
            row["boxOnce"] = None if uncounted else once
        if rows:
            boxes.append((title, rows))
    return boxes


_WRITE_IN_ROW = re.compile(r"\(\s*write[- ]?in(?: candidate)?\s*\)", re.I)
_WRITE_IN_LINE = re.compile(r"(?:\[\[[^\]|]*\|)?\s*write[- ]?in(?: candidate)?\s*(?:\]\])?$", re.I)


# A table's other counted lines: its total, and a write-in tally kept in a
# template of its own ("Election box write-in with party link").
_BOX_COUNTED = re.compile(
    r"\{\{Election box (?P<kind>total|write-in)[^|}]*"
    r"(?P<body>(?:[^{}]|\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\})*)\}\}", re.I)


def _count(value):
    """``"197,151"`` -> 197151; anything else (blank, "TBD", a ref) -> None."""
    digits = re.sub(r"<ref.*", "", value or "", flags=re.S).replace(",", "").replace("'", "").strip()
    return int(digits) if digits.isdigit() else None


_INFOBOX = re.compile(r"\{\{\s*Infobox election\b", re.I)
_NOMINEE_FIELD = re.compile(r"^(?:nominee|candidate)\d+$")
_PARTY_FIELD = re.compile(r"^party(\d+)$")

INFOBOX_TITLE = "Infobox nominees"
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_BREAK = re.compile(r"<br\s*/?>|\n", re.I)


def template_body(text, start):
    """The text inside the template that opens at *start*, balanced."""
    depth, i = 0, start
    while i < len(text):
        two = text[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
        elif two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return text[start + 2:i - 2]
        else:
            i += 1
    return text[start + 2:]


def infobox_nominees(text):
    """Who the section's infobox puts on the November ballot.

    ``{{Infobox election}}`` carries ``nominee1``, ``nominee2``... and it is
    the one thing on a page editors keep current: Washington's 3rd had Marie
    Gluesenkamp Perez in its infobox while the general-election table below
    still listed only her opponent. Returned as rows in the shape
    :func:`parse_boxes` uses, so they merge with everything else.
    """
    match = _INFOBOX.search(text or "")
    if not match:
        return []
    body = template_body(text, match.start())
    fields = template_fields("|" + body.split("|", 1)[-1])
    # Its counts as the page shows them: an editor keeps the third candidate
    # in a comment until they reach one (Iowa's, 2026-11-04).
    shown = template_fields("|" + _COMMENT.sub("", body).split("|", 1)[-1])
    ongoing = shown.get("ongoing", "").strip().lower() in ("yes", "y", "true", "1", "on")
    reporting, unread = _reporting(shown.get("reporting", ""))
    # Whom the infobox declares the seat's holder after the election: the
    # field an editor fills once the race is called and blanks when the call
    # is taken back (Minnesota's 1st, 2026-11-06 to -08).
    # Its first line: the party is often written under the name
    # ("[[Name]]<br />[[Democratic Party (United States)|Democratic]]"), and
    # run together the two named nobody.
    declared = clean_name(_BREAK.split(shown.get("after_election", "").strip(), 1)[0])
    rows = []
    for key, value in fields.items():
        if not _NOMINEE_FIELD.match(key):
            continue
        name = clean_name(value)
        if not name or _PLACEHOLDER.match(name):
            continue
        number = re.sub(r"\D", "", key)
        party = clean_name(fields.get(f"party{number}", "")) or None
        rows.append({"name": name, "won": False, "withdrawn": False,
                     "votes": None, "party": party, "article": link_target(value),
                     # The infobox's own count, apart from ``votes``: nothing
                     # but refuse_marks reads it, and no table's verdict rests
                     # on it (rule 63).
                     "popular": _count(shown.get(f"popular_vote{number}", "").replace("'", "")),
                     "ongoing": ongoing,
                     "declared": declared,
                     "reporting": reporting,
                     "reportingUnread": unread})
    return rows


_REF_TAG = re.compile(r"<ref\b[^>]*/>|<ref\b.*?</ref>", re.S | re.I)


def _reporting(value):
    """``(share, unread)`` from an infobox's ``reporting`` field: its first
    number, whatever is around it ("15%<ref>AP</ref>", "{{percent|15}}", "under
    15%"). A field that says something and gives no number concludes nothing
    (*unread*), rather than reading as a field that says nothing."""
    text = _REF_TAG.sub("", value or "").strip()
    if not text:
        return None, False
    found = re.search(r"\d+(?:\.\d+)?", text)
    return (float(found.group(0)), False) if found else (None, True)


WITHDRAWN_LIST = "Withdrawn list"
WITHDREW_NOMINEE_LIST = "Withdrew after nomination list"
ELIMINATED_LIST = "Eliminated list"
# Pseudo-tables built from a page's candidate lists or infobox: they name
# people, but no one was counted in them.
LIST_TITLES = (WITHDRAWN_LIST, WITHDREW_NOMINEE_LIST, ELIMINATED_LIST)

_HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$", re.M)


def _list_kind(heading):
    lowered = clean_name(heading).lower()
    if re.fullmatch(r"withdrew after (?:nomination|winning)[^=]*", lowered):
        return WITHDREW_NOMINEE_LIST
    if re.fullmatch(r"withdrawn|withdrew(?: (?:from|before|during|prior)\b[^=]*)?", lowered):
        return WITHDRAWN_LIST
    if re.fullmatch(r"eliminated (?:in|at) [^=]*", lowered):
        return ELIMINATED_LIST
    return None


def _bullet_name(line):
    """``* [[Janet Mills]], governor of Maine ...`` -> raw ``[[Janet Mills]]``."""
    text = re.split(r"<ref|<!--", line, maxsplit=1)[0]
    depth, paren, i = 0, 0, 0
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
        # A comma inside a closed aside is the aside's: "Adam Perez Arquette
        # ''(endorsed Alvarado, remained on ballot)''" was cut to "Adam Perez
        # Arquette (endorsed Alvarado", a name no filing fits.
        if text[i] == "(" and depth == 0 and ")" in text[i:]:
            paren += 1
        elif text[i] == ")" and paren:
            paren -= 1
        elif text[i] in ",;:" and depth == 0 and not paren:
            return _linked_name(text[:i])
        i += 1
    return _linked_name(text)


# A bullet that opens with the person's link, then their party, then words
# about them with no comma between: "[[Dixon McMakin]] (Republican) [[Louisiana
# State House of Representatives|state representative]] from the 68th
# district" read as a person named "Dixon McMakin state representative from
# the 68th district" (LA-5's Withdrawn list, 2026-11-01). Lower-case words or
# another link after the name and its asides are not the name; a suffix is
# written in capitals ("[[John Smith]] Jr.").
_LINKED_NAME = re.compile(r"\s*\[\[[^\[\]]+\]\](?:\s*'*\([^()]*\)'*)*(?=\s*(?:\[\[|[a-z]))")


def _linked_name(raw):
    match = _LINKED_NAME.match(raw)
    return match.group(0) if match else raw


# A heading that lists people who are on, or running for, a ballot line, and
# one that lists people who are not. A person an "Eliminated" list names is
# out only of the contest that list belongs to; where the page lists them a
# second time decides whether they carry on.
_BALLOT_HEADING = re.compile(
    r"(?:presumptive )?nominees?|declared|candidates|on the ballot|qualified|certified")
_OFF_BALLOT_HEADING = re.compile(
    r"filed(?: paperwork)?|potential|publicly expressed interest|declined|"
    r"withdrawn|withdrew\b.*|eliminated\b.*|disqualified|failed to qualify|"
    r"removed from (?:the )?ballot|lost\b.*|endorsements?|fundraising|polling|results")
# ''(running as an independent)'', ''(filed to run as an independent)'',
# ''(running on the Working Families line)''. A write-in is not a ballot line.
_CONTINUES = re.compile(r"''\((?![^)]*write-in)[^)]*\b(?:running|run) (?:as|on)\b[^)]*\)''", re.I)


def _list_bullets(text):
    """Every bullet under every heading, with the contest it belongs to.

    The contest is the nearest enclosing heading that is not a bare
    "Candidates": "Democratic primary", "Independents", "Write-in candidates".
    """
    out = []
    headings = list(_HEADING.finditer(text or ""))
    for n, heading in enumerate(headings):
        level, contest = len(heading.group(1)), ""
        for parent in reversed(headings[:n]):
            label = clean_name(parent.group(2)).lower()
            if len(parent.group(1)) < level and label != "candidates":
                contest = label
                break
            level = min(level, len(parent.group(1)))
        end = headings[n + 1].start() if n + 1 < len(headings) else len(text)
        for line in text[heading.end():end].splitlines():
            line = line.strip()
            if not line.startswith("*"):
                continue
            raw = _bullet_name(line.lstrip("*").strip())
            name = clean_name(raw)
            if len(name.split()) < 2 or _PLACEHOLDER.match(name):
                continue
            out.append({"heading": heading, "contest": contest, "name": name,
                        "raw": raw, "line": line})
    return out


def _continues_elsewhere(bullet, bullets):
    """Does the page say this person, on an "Eliminated" list, runs on?

    Andrew Rice (CT-3) sits under the Democrats' "Eliminated at convention"
    marked ''(running as an independent)''. Where the page lists him again
    decides it: a "Declared" heading in the independents' section is a run,
    a "Filed paperwork" heading is not. On 2026-09-13 the page had him under
    "Declared" and in the infobox; on 2026-09-15 an editor moved him to
    "Filed paperwork" and out of the infobox, noting he had not qualified for
    the ballot by petition. The annotation was never updated, so it decides
    only for someone the page lists nowhere else.

    A second listing counts as a run only in another party's contest and not
    as a write-in. Hampton Harris (AL-2) is a "Nominee" of the voided May
    Republican primary and "Eliminated" in the special Republican primary
    that replaced it; the first does not undo the second.
    """
    mine = party_key(bullet["contest"])
    for other in bullets:
        if (other["heading"].start() == bullet["heading"].start()
                or not _same_spelling(other["name"], bullet["name"])):
            continue
        heading = clean_name(other["heading"].group(2)).lower()
        if _OFF_BALLOT_HEADING.fullmatch(heading):
            return False
        if (_BALLOT_HEADING.fullmatch(heading) and "write-in" not in other["contest"]
                and party_key(other["contest"]) != mine):
            return True
    return bool(_CONTINUES.search(re.split(r"<ref", bullet["line"], maxsplit=1)[0]))


_PIPED_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_EXTERNAL_LINK = re.compile(r"\[(https?://[^\s\]]+)\s+([^\]]+)\]")
_SITE_HEADING = re.compile(r"campaign (?:web)?sites?|official campaign|external links", re.I)
# Notes about the listing itself, not about the person.
_LISTING_NOTE = re.compile(
    r"\(\s*(?:running|filed|withdrew|write-in|previously|incumbent|campaign)[^)]*\)", re.I)


def plain_text(wikitext):
    """Wiki markup as a reader sees it: links to their labels, notes dropped."""
    text = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^/]*/>|<!--.*?-->", "", wikitext or "", flags=re.S)
    text = re.sub(r"\{\{(?:nowrap|small|nobr)\|([^{}]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = _PIPED_LINK.sub(r"\1", text)
    text = _EXTERNAL_LINK.sub(r"\2", text)
    text = re.sub(r"'{2,}|<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip(" ,;:.")


def candidate_descriptors(section):
    """``{name: description}`` from the race's candidate lists.

    Election pages describe each listed candidate in a few words - "molecular
    biologist and DSA member", "former state senator". Only ballot headings
    are read (Declared, Nominee, Candidates), and only the text the page puts
    after the name; nothing is inferred.
    """
    out = {}
    for bullet in _list_bullets(section):
        heading = clean_name(bullet["heading"].group(2)).lower()
        if not _BALLOT_HEADING.search(heading) or _OFF_BALLOT_HEADING.search(heading):
            continue
        line = bullet["line"].lstrip("*").strip()
        rest = line[len(bullet["raw"]):] if line.startswith(bullet["raw"]) else ""
        # A note that runs on past the bullet's line is cut off in it: its
        # "<ref>" and "{{cite news |last=Kamisar ..." never close here, and
        # MI-13's and TN-9's challengers carried the citation's markup as
        # their careers (rule 10). An unclosed note or template goes to the
        # end of the line.
        rest = re.sub(r"<ref(?:\s[^>]*)?(?<!/)>(?![\s\S]*</ref>)[\s\S]*$", "", rest, flags=re.I)
        rest = re.sub(r"\{\{(?![\s\S]*\}\})[\s\S]*$", "", rest)
        # Links to their labels before a note is dropped: a note's link can
        # hold a bracket of its own ("''(previously ran as a [[Democratic
        # Party (United States)|Democrat]])''"), and the note's pattern
        # stopped there and left "cybersecurity technician |Democrat]])" on
        # a West Virginia candidate's careers.
        text = plain_text(_LISTING_NOTE.sub("", plain_text(rest.lstrip(",;: "))))
        if 3 <= len(text) <= 200 and bullet["name"] not in out:
            out[bullet["name"]] = text
    return out


def campaign_sites(section):
    """``{name: url}`` from the race's "Campaign websites" list."""
    out = {}
    headings = list(_HEADING.finditer(section or ""))
    for n, heading in enumerate(headings):
        if not _SITE_HEADING.search(heading.group(2)):
            continue
        end = headings[n + 1].start() if n + 1 < len(headings) else len(section)
        for url, label in _EXTERNAL_LINK.findall(section[heading.end():end]):
            name = clean_name(re.sub(r"\s*\([^)]*\)\s*$", "", plain_text(label)))
            if len(name.split()) >= 2 and name not in out:
                out[name] = url
    return out


def candidate_lists(text):
    """The people a page files under "Withdrawn" or "Eliminated" headings.

    Returned as ``(title, rows)`` in the shape :func:`parse_boxes` uses, with
    one of :data:`LIST_TITLES` as the title. A results table records a vote;
    these lists record what happened afterwards. Chuck Edwards won NC-11's
    Republican primary with 70% and ended his bid on 2026-08-05, and the only
    place the page said so in a form a parser can read was the heading he was
    moved under: "Withdrew after nomination".

    An "Eliminated" list belongs to one party's contest. Someone the page
    says carries on under another line (:func:`_continues_elsewhere`) is left
    out of it, so the November ballot, the infobox or nothing decides them.
    """
    out = {}
    bullets = _list_bullets(text)
    for bullet in bullets:
        kind = _list_kind(bullet["heading"].group(2))
        if not kind:
            continue
        if kind == ELIMINATED_LIST and _continues_elsewhere(bullet, bullets):
            continue
        out.setdefault(kind, []).append({
            "name": bullet["name"], "won": False, "withdrawn": kind != ELIMINATED_LIST,
            "votes": None, "party": None, "article": link_target(bullet["raw"]),
            # Which heading's list: one kind's list gathers every heading of
            # the page, and two of them are not one table (_tables).
            "list": bullet["heading"].start()})
    return [(kind, rows) for kind, rows in out.items()]


def house_sections(text, at_large=False):
    """``{district_number: section_text}`` from a state's House page.

    Only an at-large seat's page is read whole. A state with districts whose
    page has no "District N" headings is a page this cannot read - California's
    was split into two sub-articles on 2026-09-20 - and treating it as one
    at-large race silently dropped all 52 of its races.
    """
    sections = {}
    parts = re.split(r"\n==+\s*District (\d+)\s*==+", text or "")
    # parts = [preamble, num, body, num, body, ...]
    for i in range(1, len(parts) - 1, 2):
        try:
            sections[int(parts[i])] = parts[i + 1]
        except ValueError:
            continue
    if not sections and text and at_large:
        # At-large states have no district headings; the whole page is it.
        sections[0] = text
    return sections


_MAIN = re.compile(r"\{\{\s*(?:main|main article)\s*\|([^{}]*)\}\}", re.I)


def sub_articles(text, title):
    """Articles a page hands its districts to: ``{{main|<title> (districts 1–26)}}``."""
    found = []
    for match in _MAIN.finditer(text or ""):
        for target in template_fields_positional(match.group(1)):
            target = target.strip()
            if "=" in target:
                continue
            target = target[0].upper() + target[1:] if target else target
            if target.startswith(f"{title} (") and target not in found:
                found.append(target)
    return found


# ---------------------------------------------------------------- resolving

# A November table titled by its seat alone: "Florida's 1st congressional
# district, 2024", "2024 Delaware's at-large congressional district".
_SEAT_TITLE = re.compile(r"\bcongressional district\b", re.I)


_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def _stage(title, cycle=True):
    """A results table's stage from its title: "primary", "runoff",
    "general" or None (not read).

    A table titled with another year than *cycle* (``True``: the cycle
    this site reads, :data:`CYCLE`) is another election's: a past cycle's
    result left in a 2026 section ("Texas's 28th congressional district,
    2024", as the 2024 pages titled theirs) would otherwise be read beside
    this year's, and its mark taken for a 2026 winner. ``cycle=None`` reads
    the words alone, for a past cycle's own page (kyc/seat_history.py).
    """
    lowered = title.lower()
    if cycle is True:
        cycle = CYCLE
    if cycle is not None and any(int(y) != cycle for y in _YEAR.findall(lowered)):
        return None
    if "runoff" in lowered or "run-off" in lowered:
        return "runoff"
    # A state party's assembly (Colorado's) places candidates on the primary
    # ballot and decides no nomination: it is neither the primary nor the
    # general, and is not read.
    if "assembly" in lowered:
        return None
    if "primary" in lowered or "convention" in lowered or "caucus" in lowered:
        return "primary"
    if "election" in lowered or "general" in lowered:
        return "general"
    if _SEAT_TITLE.search(lowered):
        # The 2024 pages of Alabama, Arkansas, Florida, Georgia, Kentucky,
        # Maine, New Hampshire, New York, Pennsylvania, West Virginia and
        # Delaware titled their November tables this way: 83 seats whose
        # result, marked on the certified revision, was never read (the
        # November rehearsal of 2026-11-01).
        return "general"
    return None


def _clean_title(title):
    # "Republican primary results<ref name=...>{{cite web" -> the title only.
    return re.split(r"<ref|\{\{", title)[0].strip()


def _same_spelling(a, b):
    """Two spellings on one page that name one person.

    "Norma J. Torres" / "Norma Torres", "Dave Dawson" / "David Dawson",
    'John "Drew" Williams' / "Drew Williams", "Terri Yarbrough" / "Terri
    Yarbrough Green". The surname must match or sit inside the other name,
    and some given-name word must fit. This is applied within one race's
    page only, where two different people whose names nest like that do not
    occur - it is never used to decide between two FEC filings.
    """
    a, b = _tokens(a), _tokens(b)
    if len(a) < 2 or len(b) < 2:
        return False
    if a[-1] != b[-1] and a[-1] not in b and b[-1] not in a:
        # One surname written with a space and with a hyphen: CA-40's page
        # lists "Esther Kim Varet" and its results box "Esther Kim-Varet".
        # Kept apart, both fitted her one filing once the matcher folded
        # surnames (Black Wolf / BLACKWOLF), the filing read "ambiguous" and
        # a primary loser became "Not on the November ballot".
        return any(x == y and gx and gy and any(_given_fits(p, q) for p in gx for q in gy)
                   for x, gx in _surname_forms(a) for y, gy in _surname_forms(b))
    if (len(a) >= 3 and len(b) >= 3 and len(a[1]) == 1 and len(b[1]) == 1
            and a[1] != b[1]):
        # Two middle initials that disagree are two people: Alaska's Senate
        # page has "Dan S. Sullivan" and "Daniel J. Sullivan Jr.", and read
        # as one, the second - certified for the November ballot - vanished.
        return False
    return any(_given_fits(x, y) for x in a[:-1] for y in b[:-1])


def _tables(boxes, near=None):
    """The set of names each table holds, for "names that share a table are
    two people". A candidate-list pseudo-table gathers one kind of list from
    every heading on the page, so it is split back into its headings: New
    Jersey's Senate page lists "Natalie Rivera" as withdrawn from the
    Republican primary and "Natalie Lynn Rivera" as withdrawn as an
    independent, and read as one table the two were two people who both
    fitted her one filing, which then read "ambiguous"."""
    near = near or {}
    out = []
    for title, rows in boxes:
        if title in LIST_TITLES:
            groups = {}
            for r in rows:
                groups.setdefault(r.get("list"), set()).add(near.get(r["name"], r["name"]))
            out.extend(groups.values())
        else:
            out.append({near.get(r["name"], r["name"]) for r in rows})
    return out


def _near_spellings(boxes):
    """``{spelling: spelling kept}`` for one person written a letter apart.

    NM-1's page has Didi Okpareke winning the Republican primary and "Didi
    Okapareke" on the November ballot. Read as two people, the primary
    winner was "withdrawn" (won, and not on the ballot) and the nominee
    matched no filing. Two different people whose names are a letter apart
    would be listed together somewhere - in one primary, or on one November
    ballot - so names that share a table are never merged; the given names
    must be the same words, and the surnames five letters or more and one
    letter apart. The spelling kept is the one more tables use. Six, as it
    once was, left GA-9's Democratic primary winner Caitlyn Gegen "withdrawn"
    beside a November nominee spelt "Caitlyn Gegan" with no profile.
    """
    tables, order, uses = _tables(boxes), [], collections.Counter()
    for _title, rows in boxes:
        uses.update({r["name"] for r in rows})
        order.extend(r["name"] for r in rows if r["name"] not in order)
    ranked = sorted(order, key=lambda n: (-uses[n], order.index(n)))
    alias = {}
    for i, kept in enumerate(ranked):
        if kept in alias:
            continue
        a = _tokens(kept)
        for other in ranked[i + 1:]:
            b = _tokens(other)
            if (other in alias or len(a) < 2 or len(b) < 2 or a[:-1] != b[:-1]
                    or a[-1] == b[-1] or min(len(a[-1]), len(b[-1])) < 5
                    or not _near(a[-1], b[-1])):
                continue
            if any(kept in t and other in t for t in tables):
                continue
            alias[other] = kept
    return alias


def _one_edit(a, b):
    """Two different words one letter apart - a letter added, dropped or
    changed, or two neighbouring letters swapped - whatever their length."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def _infobox_spellings(boxes):
    """``{infobox spelling: November table's spelling}`` for a nominee the
    infobox alone misspells.

    On results night (2026-11-04) UT-1's infobox read "nominee1 = Riley
    Owens" over a page - nominee list, summary and November table - that
    writes "Riley Owen", and MO-8's "Christopher Riechard" over tables
    writing "Reichard". :func:`_near_spellings` folds neither (a four-letter
    surname; two letters swapped), so each infobox spelling was a second
    nominee of the party, matching no filing: "Also on the November ballot
    ... Riley Owens (Republican)", a person who does not exist, still on
    the ballot once the table's winner was marked.

    The infobox names the November ballot: the November table's people, or,
    where the page has no November table yet (MO-8's), the primaries' marked
    winners. A name only the infobox gives is folded into the one such row
    of the same party whose given names are its own and whose surname is a
    letter apart; never a row the infobox names as well (two names in one
    box are two people), never where the party is unknown on either side or
    two rows fit.
    """
    infobox, general, winners, elsewhere = [], [], [], set()
    for title, rows in boxes:
        clean = _clean_title(title)
        if clean == INFOBOX_TITLE:
            infobox.extend(rows)
            continue
        elsewhere.update(r["name"] for r in rows)
        if clean in LIST_TITLES:
            continue
        stage = _stage(clean)
        if stage == "general":
            general.extend(r for r in rows if not r["withdrawn"])
        elif stage in ("primary", "runoff"):
            winners.extend(r for r in rows if r["won"] and not r["withdrawn"])
    general = general or winners
    boxed = {r["name"] for r in infobox}
    alias = {}
    for row in infobox:
        name = row["name"]
        a = _tokens(name)
        if name in elsewhere or len(a) < 2 or not row.get("party"):
            continue
        fits = set()
        for other in general:
            b = _tokens(other["name"])
            if (other["name"] in boxed or len(b) < 2 or a[:-1] != b[:-1]
                    or not other.get("party")
                    or party_key(other["party"]) != party_key(row["party"])
                    or not _one_edit(a[-1], b[-1])):
                continue
            fits.add(other["name"])
        if len(fits) == 1:
            alias[name] = fits.pop()
    return alias


def _hyphen_spellings(boxes):
    """``{spelling: spelling kept}`` for one name written with a hyphen in
    one table and a space in another.

    CA-40's page lists "Esther Kim Varet" among the eliminated and its
    results box says "[[Esther Kim-Varet]]", a redirect to her article,
    "Esther Kim Varet". The spelling kept is the one more tables use; on a
    tie, the one without the hyphen, since a hyphen the page writes only
    sometimes is no evidence of how the person writes it. Names that share
    a table are never merged.
    """
    tables, order, uses = _tables(boxes), [], collections.Counter()
    for _title, rows in boxes:
        uses.update({r["name"] for r in rows})
        order.extend(r["name"] for r in rows if r["name"] not in order)
    groups = {}
    for name in order:
        words = tuple(_sequence(name))
        if len(words) >= 2:
            groups.setdefault(words, []).append(name)
    alias = {}
    for names in groups.values():
        if len(names) < 2:
            continue
        kept = sorted(names, key=lambda n: (-uses[n], n.count("-"), order.index(n)))[0]
        for other in names:
            if other != kept and not any(kept in t and other in t for t in tables):
                alias[other] = kept
    return alias


# Lines of a ballot no party nominates one person for.
_NO_NOMINEE_LINES = ("", "all", "independent", "none", "write-in", "total")
# A primary's title that says whose it is. One that names no party is every
# party's: Washington's "Blanket primary results", Alaska's "Top-four primary
# results", and California's, titled "Primary results" alone.
_A_PARTYS = re.compile(r"convention|caucus|party|democrat|republican|libertarian|green|\bdfl\b",
                       re.I)


def _displaced(boxes, filed=None):
    """Where a party's nominee is missing from the November tables and they
    hold a row of that party under a name the page gives nowhere else but,
    at most, its infobox: ``[{"party", "nominees": [names], "rows": [rows],
    "popular": {name: the infobox's count}}]``, from *boxes* already in their
    first spellings. *filed(name)* is whether a filing holds a name.

    On 2026-11-05 the November table of Minnesota's 8th had its DFL row
    renamed "Jeanne Hendricks", a name the page gives nowhere else, over the
    primary's winner and the infobox's nominee, Trina Swanson, with her very
    count; its 5th's wrote the Republican "Joe Nagel" for the primary's and
    the infobox's John Nagel. Read as they stood, each nominee had "withdrawn"
    (won the primary, and not on the ballot) and a person nobody filed as had
    lost in their place.

    The nominee is a party primary's or runoff's one marked winner; each
    person a primary whose title names no party (California's and
    Washington's top two) marks as advancing, for their own party; or whom
    the infobox names for
    the party where a filing holds that name. Never someone the page's own
    primary eliminated, whom a stale infobox may still name with a count;
    never someone a Withdrawn list or a ''(withdrawn)'' names, who left as
    the page says. An infobox is one editor's word: the name it gives a
    row is no second source for it, so a row whose name only the November
    table and the infobox give is one of these rows too. A line no party
    nominates one person for (an independent's, a write-in's) displaces
    nobody, but a top-two primary's finisher with no party preference, on
    that line.

    A rename may change the row's party as well (PR #214's second reader:
    California's Republican finisher read "withdrawn" beside a second
    "Democrat" nobody filed as). Where one nominee alone is missing, the
    table holds no row of their party at all, and one row alone stands under
    such a name on a line whose own nominee is already in the table - a line
    with one row too many - that row is returned for them, marked
    ``anyLine``. A line's own nominee is anyone standing on it whom the page
    names elsewhere or a filing holds, not only a primary's winner: a party
    unopposed in its primary often has no table on the page, and asked of
    the primaries alone, its line never stood and the rename was silent
    (PR #217's second reader). A row read as standing in their place only so
    - not by a line whose nominee a primary or the infobox names - is marked
    ``held``: the nominee read "withdrawn" there before, and a fold would
    make them "defeated" on the row's count or surname alone, so it is
    refused for a person instead (PR #241's third read). The wider test adds
    such a row and takes none away: the one row on a line a primary or the
    infobox names is returned as it always was, unheld, whatever stands on
    the lines a filing alone holds. A line with no nominee of its own in the
    table (a minor party's only row), or one no party nominates one person
    for, is never taken: its person may simply have no filing.
    """
    infobox, general, left, elsewhere = [], [], set(), set()
    primaries, runoffs, out_by_list = {}, {}, set()
    for raw_title, rows in boxes:
        title = _clean_title(raw_title)
        if title == INFOBOX_TITLE:
            infobox.extend(rows)
            continue
        if title in LIST_TITLES:
            (out_by_list if title == ELIMINATED_LIST else left).update(r["name"] for r in rows)
        else:
            stage = _stage(title)
            if stage == "general":
                general.extend(rows)
                continue
            if stage in ("primary", "runoff") and not _COUNTY_CONVENTION.search(title):
                (runoffs if stage == "runoff" else primaries).setdefault(title, []).extend(rows)
                left.update(r["name"] for r in rows if r["withdrawn"])
        elsewhere.update(r["name"] for r in rows)
    there = {r["name"] for r in general}
    left.update(r["name"] for r in general if r["withdrawn"])
    lost = _losers(primaries, runoffs) | out_by_list
    later = {r["name"] for rows in runoffs.values() for r in rows}
    nominees, popular, standing = {}, {}, set()

    def add(key, name, any_line=False):
        if (key in _NO_NOMINEE_LINES and not any_line) or name in left:
            return
        if name in there:
            standing.add(key)
        elif name not in nominees.setdefault(key, []):
            nominees[key].append(name)

    for title, rows in list(primaries.items()) + list(runoffs.items()):
        winners = [r for r in rows if r["won"] and not r["withdrawn"]]
        if title in primaries and not _A_PARTYS.search(title):
            # A top-two or top-four primary: whoever it sends on stands in
            # November for the party their own row gives, and with no party
            # preference for that line.
            for row in winners:
                if row.get("party") and row["name"] not in later:
                    add(party_key(row["party"]), row["name"], any_line=True)
            continue
        if len(winners) != 1 or (title in primaries and winners[0]["name"] in later):
            continue                # two advance, or a runoff decides it
        add(party_key(winners[0].get("party") or _party_of(title)), winners[0]["name"])
    for row in infobox:
        if not row.get("party"):
            continue
        key, name = party_key(row["party"]), row["name"]
        if row.get("popular"):
            popular[(key, name)] = row["popular"]
        if name not in lost and filed and filed(name):
            add(key, name)
    # Whose filings the missing nominees are: a row that is one of them under
    # another spelling is no one else standing on its line.
    missing_ids = set()
    for names in nominees.values():
        for name in names:
            missing_ids.update((filed(name) or ()) if filed else ())

    def a_person(row):
        """Someone standing on the row's line in their own right: the page
        names them elsewhere, or a filing that is no missing nominee's holds
        them."""
        if row["name"] in elsewhere:
            return True
        own = set(filed(row["name"]) or ()) if filed else set()
        return bool(own) and not own & missing_ids

    counted = [r for r in general
               if not (r["withdrawn"] or r.get("writeIn") or not r.get("party"))]
    # The lines whose own nominee a primary or the infobox names: before PR
    # #241 the only ones a row was read as standing in another's place on.
    named_lines = set(standing)
    for row in counted:
        key = party_key(row["party"])
        if key not in _NO_NOMINEE_LINES and a_person(row):
            standing.add(key)
    found, loose, loose_before = {}, [], []
    for row in counted:
        if row["name"] in elsewhere:
            continue
        key = party_key(row["party"])
        if nominees.get(key):
            found.setdefault(key, []).append(row)
            continue
        if key in standing and not a_person(row):
            loose.append(row)
        if key in named_lines:
            loose_before.append(row)
    out = [{"party": key, "nominees": nominees[key], "rows": rows,
            "popular": {name: count for (k, name), count in popular.items() if k == key}}
           for key, rows in found.items()]
    missing = [(key, name) for key, names in nominees.items() for name in names]
    if (not found and len(missing) == 1
            and not any(r.get("party") and party_key(r["party"]) == missing[0][0]
                        for r in general)):
        key, name = missing[0]
        item = {"party": key, "nominees": [name], "anyLine": True,
                "popular": {n: count for (k, n), count in popular.items() if k == key}}
        # The row read so before PR #241 is read so still, whatever the wider
        # test finds beside it: asked of the wider test alone, a second line
        # standing by a filing, with a row of its own no filing holds, made
        # two rows of one, and the nominee the very count made "defeated"
        # read "withdrawn" without a word (PR #241's third read).
        if len(loose_before) == 1:
            out.append(dict(item, rows=loose_before))
        # Read as standing in their place only by the line's own nominee a
        # filing or the page's other words hold, the row is no one's by a
        # fold: before, the nominee read "withdrawn" there, and a fold made
        # them "defeated" where nothing but the row's count or surname tied
        # them. It is held, refused for a person.
        if len(loose) == 1 and loose != loose_before:
            out.append(dict(item, rows=loose, held=True))
    return out


# How a page's own sentence says a nominee left the race (rule 63): said of
# the primary's winner, the November row under another name is the
# replacement the page says it is. The first version took their surname and
# then any of the words anywhere after it; of the 1,106 people standing on
# the November tables of the pages saved on 2026-11-09 it said nine had left,
# seven of them their primary's winner ("Prior to the date of the forum,
# Ollivant withdrew", "after Troy Nehls withdrew" of Trever Nehls, "Graham's
# brother ... died"), and each would have lost the protection without a word.
# So a sentence counts only where it is plainly theirs and plainly about the
# race; any other is not honoured, and the row goes on to the folds and the
# refusal, which a person sees.
_DIED = r"died|dies|passed away|(?:was|were) killed"
# Said with nothing after it, these count beside the November row's own name.
_LEFT_CORE = (r"withdrew|withdrawn|withdraws|dropped out|drops out|quit|exited|"
              r"stepped (?:aside|down)|stood down|"
              r"(?:was|were|is|been) (?:(?:later|then|subsequently|ruled|declared|found|deemed) )?"
              r"(?:replaced|succeeded|removed|disqualified|ineligible|substituted)")
# As readily said of anything else, these count only with what they were said
# of: "left the race", "ended her bid", "declined the nomination".
_LEFT_ANY = r"left|ended|suspended|abandoned|declined|resigned|relinquished|vacated"
# What may stand between their name and the words, and nothing else may:
# "Swan, who had beaten Gull, withdrew" is not read.
_LEFT_AFTER = re.compile(
    r"(?:,? (?:had|has|have|then|later|subsequently|also|officially|formally|eventually|"
    rf"ultimately|soon))* (?:(?P<died>{_DIED})|(?P<core>{_LEFT_CORE})|(?:{_LEFT_ANY}))\b")
# The race itself, directly after the words or the name: never a forum, a
# debate, a committee, an endorsement, a primary long past, the race for
# another office or another party's nomination.
_THE_RACE = re.compile(
    r"(?: (?:from|out of|of|in|on|for))? (?:the|this|his|her|their|its) "
    r"(?:general election|november election|race|contest|nomination|ballot|ticket|campaign|"
    r"candidacy|bid)\b(?! (?:for|of)\b)"
    r"| as (?:the|its|their|a|his|her) (?:[\w'’-]+ ){0,3}(?:nominee|candidate)\b")
# A capitalised word that is nobody's given name: how a sentence opens, a
# title, a party. Any other capitalised word directly before a surname names
# another person of it ("Chuy García ... withdrew" is not Patty García).
_NO_ONES_NAME = frozenset("""
    a an the and but or as at by for from in of on to with after before when once while since
    because following although though however then thus so despite unlike like both neither
    either without against under meanwhile instead
    incumbent nominee candidate challenger democrat democratic republican libertarian
    independent green representative rep senator sen congressman congresswoman delegate
    mayor governor judge dr mr mrs ms former state""".split())
# The shapes above are the only ones the reader honours, and it honours no
# more than it ever did (PR #241's third read). Each widening tried - an age,
# a party's bracket, an appositive, "her re-election bid", "the race for
# health reasons", a month or a word that opens a sentence before the surname,
# images' captions left unread - brought new sentences about another race,
# another party's candidate or another year that it honoured, and a nominee
# main read rightly as "defeated" read "withdrawn": "Swan ended her
# re-election bid and ran for Congress", "Swan, the Republican nominee,
# withdrew from the race", "Swan, 81, died in 2019". A sentence of these
# shapes is a doubt instead (:func:`_departure`): it takes no fold, and the
# row is refused for a person. The words of a party's name, and no other, may
# stand in such an appositive.
_PARTY_NAME_WORDS = ("democratic|republican|libertarian|green|constitution|independent|"
                     "independence|dfl|farmer|labor|working|families|conservative|reform|"
                     "progressive|socialist|forward|unity|party")
# An age ("Swan, 58, died"), a party's bracket ("Swan (D) withdrew", "(D-OH)"),
# an appositive of a party's words and a title ("Swan, the Democratic nominee,
# withdrew").
_LEFT_AFTER_DOUBTED = re.compile(
    r"(?: \([a-z]{1,4}(?:[-–][a-z.]{1,15})?\)|, \d{1,3},"
    rf"|, the (?:(?:{_PARTY_NAME_WORDS})[ -])*(?:nominee|incumbent|candidate),)?"
    r"(?:,? (?:had|has|have|then|later|subsequently|also|officially|formally|eventually|"
    rf"ultimately|soon))* (?:(?P<died>{_DIED})|(?P<core>{_LEFT_CORE})|(?:{_LEFT_ANY}))\b")
# What follows a race of re-election when it is another chamber's or another
# office's: "her race for re-election to the Ohio Senate", "... as mayor".
_ELSEWHERE = r"(?! (?:to|in|for|as|of)\b)"
_RACE_WORDS = (r"(?:general election|november election|race|contest|nomination|ballot|ticket|"
               r"campaign|candidacy|bid)\b")
# "Her re-election bid", "the race for health reasons".
_THE_RACE_DOUBTED = re.compile(
    r"(?: (?:from|out of|of|in|on|for))? (?:the|this|his|her|their|its) "
    rf"(?:(?:re-?election|reelection) {_RACE_WORDS}{_ELSEWHERE}"
    rf"|(?:november )?{_RACE_WORDS}(?! of\b)"
    r"(?! for\b(?! (?:[\w'’-]+ ){0,3}reasons?\b"
    rf"| (?:re-?election|reelection)\b{_ELSEWHERE})))"
    r"| as (?:the|its|their|a|his|her) (?:[\w'’-]+ ){0,3}(?:nominee|candidate)\b")
# A word that opens a sentence, or a month no one is named, before the
# surname ("Later Swan withdrew", "In September Swan withdrew"). April, May,
# June and August are given names, and are no such word.
_NO_ONES_NAME_DOUBTED = _NO_ONES_NAME | frozenset("""
    later subsequently eventually ultimately shortly soon afterwards afterward initially
    originally finally previously earlier also today yesterday recently nevertheless
    nonetheless consequently additionally furthermore moreover separately reportedly
    officially formally suddenly unexpectedly sadly tragically here there this that these
    those his her their its she he they it we who which what where why how not only just even
    still yet now again last next first second third
    january february march july september october november december""".split())
# A sentence that undoes or doubts a departure: "a court reversed Swan's
# removal from the ballot", "Swan withdrew but re-entered the race", "reports
# that Swan withdrew were false". The departure is a doubt (:func:`_departure`).
_UNDONE = re.compile(
    r"\b(?:reinstat\w*|re-?enter\w*|reentr\w*|re-?join\w*|revers\w*|overturn\w*|rescind\w*|"
    r"false\w*|untrue|den(?:y|ies|ied|ying)|retract\w*|rumou?r\w*|erroneous\w*|mistaken\w*)\b"
    r"|\breturn\w* to the (?:race|ballot|campaign)\b")
# An image and its caption, whatever links the caption holds: a wikilink
# ("[[August 20]]") or an external one ("[https://x source]").
_FILE_LINK = re.compile(
    r"\[\[\s*(?:file|image)\s*:(?:[^\[\]]|\[\[[^\[\]]*\]\]|\[[^\[\]]*\])*\]\]", re.I)
# "Left" as the verb of departure it is in "left the race", "left the party",
# "left office", "left the stage early" - never the direction or the politics
# (PR #241's fourth read: "her left-wing rival", "the left", "her left",
# "from left to right" and "to the left of Stone" each doubted a surname). It
# is no verb where it is hyphenated ("left-wing", "centre-left") or an
# image's alignment ("|left|thumb|"); after an article or a possessive
# pronoun, with or without the word that makes it a wing ("the left", "his
# left", "the far left"), or "from", "at", "right and", "right or"; before
# "to right", "and right", "or right", "wing", "hand", "side" or "of" ("left
# of centre" - "left of her own accord" is a departure); after a name's
# possessive where the clause ends there ("ran to Morelle's left,"); or alone
# in brackets, a caption's "(left)". Anywhere else it is still a word of
# leaving, however loosely said ("the last progressive left the race", "This
# left Stone unopposed"): when in doubt, a doubt.
_LEFT_AFTER_THESE = ("the", "a", "her", "his", "its", "their")
_LEFT_VERB = (
    r"(?<![\w|–-])"
    + "".join(rf"(?<!\b{before} )" for before in _LEFT_AFTER_THESE + tuple(
        f"{article} {wing}" for article in _LEFT_AFTER_THESE
        for wing in ("far", "hard", "new", "centre", "center", "political"))
        + ("from", "at", "right and", "right or"))
    + r"left(?![\w|–-])(?! (?:to right|(?:and|or) right|wing|hand|side)\b)"
    r"(?! of\b(?! (?:his|her|their|its) own\b))(?!(?<=\(left)\))"
    r"(?!(?:(?<=['’]s left)|(?<=s['’] left))\s*(?:[,.;:)]|$))")
# Any word of leaving at all, however loosely said (the first version's test,
# PR #214): never enough to honour a sentence, enough to doubt a surname.
_LEFT_LOOSE = re.compile(
    r"\b(?:withdr\w*|drop(?:s|ped)? out|quit(?:s|ting)?|exit(?:s|ed|ing)?|"
    r"step(?:s|ped)? (?:aside|down)|"
    r"st(?:and|ands|ood) down|replac\w*|succeed\w*|substitut\w*|remov\w*|disqualif\w*|"
    r"ineligib\w*|declin\w*|resign\w*|relinquish\w*|vacat\w*|suspend\w*|end(?:s|ed)|"
    rf"abandon\w*|{_LEFT_VERB}|leav\w*|die[sd]?|death|dead|passed away|passing|killed|"
    r"depart\w*)\b")
# A year: a departure dated to another year than the cycle's is another race's.
_A_YEAR = re.compile(r"(?<![\w-])(1[89]\d\d|20\d\d)(?![\w-])")
_TITLE_WORDS = frozenset("the then former incumbent nominee candidate primary winner representative "
                         "rep senator sen congressman congresswoman state mayor dr mr mrs ms".split())
_PARTY_TITLES = frozenset("democrat democrats democratic republican republicans libertarian "
                          "green independent dfl".split())
_TITLES_BEFORE = (r"(?:(?:the|then|former|incumbent|democrat|democratic|republican|nominee|"
                  r"candidate|primary|winner|representative|rep\.?|senator|sen\.?|congressman|"
                  r"congresswoman|state|mayor|dr\.?|mr\.?|mrs\.?|ms\.?) ){0,4}")
# Directly before their name: "to replace Swan", "the death of Trina Swan",
# never "succeeded in holding off Swan".
_LEFT_BEFORE = re.compile(
    r"\b(?:(?P<died>death of)|replac(?:e|ed|es|ing)|replacement for|succeed(?:s|ed|ing)?|"
    r"withdrawal of|disqualification of|removal of|"
    rf"substitut(?:e|ed|es|ing) [^.;]{{0,60}}? for) {_TITLES_BEFORE}$")
# "After Swan's death in September, her husband was nominated in her place."
_LEFT_OWN = re.compile(r"['’]s? (?:(?P<died>death|passing)|withdrawal|disqualification|"
                       r"resignation|replacement|removal|departure|exit)\b")
# Said before their name, the words are a question, not a report.
_IN_DOUBT = frozenset("if whether unless should had would not".split())
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+(?=[\"'“‘(\[]*[A-Z0-9])")
_WORDS_BEFORE = re.compile(r"((?:[^\W\d_][\w'’.-]* )*)$")
_SENTENCE_QUOTED = 400
# Lines that are no sentences: a table's, a template's, a heading's, and (to
# the reader that honours) a list's bullets.
_NOT_PROSE = ("|", "{", "}", "!", "=")
_NOT_SENTENCES = _NOT_PROSE + ("*", "#", ":", ";")


def _cased_and_lowered(text):
    """``(cased, lowered)``: *text* without its accents, and the same in lower
    case, a character for a character."""
    normal = unicodedata.normalize("NFD", str(text or ""))
    cased = "".join(c for c in normal if unicodedata.category(c) != "Mn")
    return cased, "".join(c.lower() if len(c.lower()) == 1 else c for c in cased)


def _quoted(sentence):
    return (sentence if len(sentence) <= _SENTENCE_QUOTED
            else sentence[:_SENTENCE_QUOTED - 3].rstrip() + "...")


def _read_lines(section):
    """``[(line, [(sentence, own)])]``: a race's section as the reader has
    always read it - every line but a table's, a template's, a heading's and
    a list's bullets, so an image's caption and a gallery's entries too - each
    line's sentences as plain text, and whether each is the page's own text
    (*own*) rather than a caption's (``[[File:...]]``, a gallery's: "Swan
    withdrew in 2024" under a photograph is a caption)."""
    out, gallery = [], False
    for line in (section or "").splitlines():
        lowered = line.strip().lower()
        caption = gallery or "<gallery" in lowered
        if caption:
            gallery = "</gallery>" not in lowered
        if line.lstrip().startswith(_NOT_SENTENCES):
            continue
        caption = caption or bool(re.match(r"(?:file|image)\s*:", lowered))
        own = set() if caption else {
            s.strip() for s in _SENTENCE_END.split(plain_text(_FILE_LINK.sub(" ", line)))}
        out.append((line, [(s, s.strip() in own) for s in _SENTENCE_END.split(plain_text(line))]))
    return out


def _reads_left(name, lines, row="", others=(), doubted=False):
    """Every sentence of *lines* (:func:`_read_lines`) the reader takes as
    saying *name* left the race or was replaced in it: ``[(at, sentence, own,
    places)]``, *at* where it stands, *own* whether it is the page's own text,
    and *places* each place in it that says so, ``(capitalised, the words
    before the name)``. *row* is the name of the November row standing where
    they should, *others* the folded name words of everyone else in the race.
    With *doubted*, the shapes that are only ever doubted (an age, a bracket,
    an appositive, a re-election, a word that opens a sentence), the surname
    as a name, capitalised, alone; else the reader's own, unchanged since the
    readers of PR #217 (:func:`_departure`).

    A sentence is theirs where it gives their surname with their own given
    name before it, or bare - never after another capitalised given name
    ("after Troy Nehls withdrew" is not Trever Nehls), never bare where the
    section's sentences, captions or links name such a namesake at all (any
    capitalised word before the surname that is no title and no way to open
    a sentence counts as one: when in doubt the sentence is nobody's), never
    "Swan's" something else ("Graham's brother ... died"), and never after
    "if" or "whether". It says they left by the words directly after their
    name, an auxiliary or an adverb at most between ("Swan withdrew", "Swan
    had later dropped out"); by "replace", "succeeded", "the withdrawal of",
    "the death of" or "substituted ... for" directly before it; or by their
    own "death" or "withdrawal" ("Swan's death").

    And it must be about the race: a death; the race itself directly after
    the words ("from the race", "the nomination", "from the ballot", "the
    general election", "the ticket", "her campaign", "as the nominee"); or
    the November row's own name in the sentence ("replaced by Jeanne
    Hendry", "in favour of Hendry": its surname, or its whole name where the
    surname is the nominee's too, or someone else's in the race). "Withdrew"
    from a forum, a debate, a committee or an endorsement is not. Lists,
    tables and templates are not sentences: a Withdrawn list is read as a
    list, and another candidate's bullet is about that candidate.
    """
    tokens, theirs = _tokens(name), _tokens(row)
    if len(tokens) < 2:
        return []
    surname, given = tokens[-1], tokens[:-1]
    a_surname = re.compile(rf"(?<![\w'’-]){re.escape(surname)}(?![\w-])")
    no_ones = _NO_ONES_NAME_DOUBTED if doubted else _NO_ONES_NAME
    left_after = _LEFT_AFTER_DOUBTED if doubted else _LEFT_AFTER
    the_race = _THE_RACE_DOUBTED if doubted else _THE_RACE

    def found_in(cased, low):
        found = list(a_surname.finditer(low))
        return [m for m in found if cased[m.start()].isupper()] if doubted else found

    def own(word):
        return any(_given_fits(_fold(word), first) for first in given)

    def before(cased, start):
        """The words directly before the name at *start*, nearest first, an
        initial passed over."""
        words = _WORDS_BEFORE.search(cased[:start]).group(1).split()
        return [w.rstrip(".") for w in reversed(words) if not re.fullmatch(r"[A-Z]\.?", w)]

    def another(word):
        return (word[:1].isupper() and _fold(word) not in no_ones and not own(word))

    sentences, namesake = [], False
    for at_line, (line, said) in enumerate(lines):
        # Whom the section names with this surname, in its links' targets too
        # ("[[Lindsey Graham|Lindsey]]"). The row's own name is no third person.
        for target in re.findall(r"\[\[([^\]|#]+)", line):
            words = _tokens(target)
            if (surname in words[1:] and not own(words[words.index(surname) - 1])
                    and words[words.index(surname) - 1] not in theirs[:-1]):
                namesake = True
        for at, (sentence, is_own) in enumerate(said):
            cased, low = _cased_and_lowered(sentence)
            hits = found_in(cased, low)
            if not hits:
                continue
            sentences.append(((at_line, at), sentence.strip(), is_own, cased, low))
            for found in hits:
                words = before(cased, found.start())
                if words and another(words[0]) and _fold(words[0]) not in theirs[:-1]:
                    namesake = True

    def carried(cased, low):
        if len(theirs) < 2:
            return False
        if theirs[-1] != surname and theirs[-1] not in others:
            return any(cased[m.start()].isupper()
                       for m in re.finditer(rf"\b{re.escape(theirs[-1])}\b", low))
        return bool(re.search(rf"\b{re.escape(theirs[0])} (?:[\w.'’-]+ ){{0,2}}"
                              rf"{re.escape(theirs[-1])}\b", low))

    def says(cased, low):
        places = []
        for found in found_in(cased, low):
            words, start = before(cased, found.start()), found.start()
            first = words[0] if words else ""
            if first and own(first):
                for word in words:              # back over their own given names
                    if not own(word):
                        break
                    start = low.rfind(word.lower(), 0, start)
            elif another(first) or namesake or _fold(first) in _IN_DOUBT:
                continue                        # a namesake's, or nobody's for certain
            if _fold(next(iter(before(cased, start)), "")) in _IN_DOUBT:
                continue
            head, rest = low[:start], low[found.end():]
            told = carried(cased, low)
            place = (cased[found.start()].isupper(), before(cased, start))
            after = left_after.match(rest)
            if after and (after.group("died") or the_race.match(rest[after.end():])
                          or (after.group("core") and told)):
                places.append(place)
                continue
            mine = _LEFT_OWN.match(rest)
            if mine and (mine.group("died") or told or the_race.match(rest[mine.end():])):
                places.append(place)
                continue
            if re.match(r"['’]", rest):
                continue                        # "the death of Peltola's husband"
            ahead = _LEFT_BEFORE.search(head)
            if ahead and (ahead.group("died") or told or the_race.match(rest)):
                places.append(place)
        return places

    out = []
    for at, sentence, is_own, cased, low in sentences:
        places = says(cased, low)
        if places:
            out.append((at, sentence, is_own, places))
    return out


def _may_have_left(name, section):
    """The first sentence of the race's section that holds *name*'s surname
    and any word of leaving at all, in any case and anywhere in it, or "":
    the first version's loose test (PR #214), lists' bullets and images'
    captions included. It honours nothing (:func:`_departure` does that); it
    only doubts. A row is never the nominee's by a shared surname alone
    beside such a sentence: read narrowly, "Swan withdrew from the race for
    health reasons" and "Swan, 58, died" were not honoured, and the departed
    nominee took the row of the relative named in her place, and its loss,
    with only a renamed row's warning (PR #217's second reader)."""
    tokens = _tokens(name)
    if len(tokens) < 2:
        return ""
    a_surname = re.compile(rf"(?<![\w'’-]){re.escape(tokens[-1])}(?![\w-])")
    for line in (section or "").splitlines():
        if line.lstrip().startswith(_NOT_PROSE):
            continue
        for sentence in _SENTENCE_END.split(plain_text(line)):
            low = _cased_and_lowered(sentence)[1]
            if a_surname.search(low) and _LEFT_LOOSE.search(low):
                return _quoted(sentence.strip())
    return ""


def _left_in_prose(name, section, row="", others=()):
    """The sentence of the race's own section that says *name* left the race
    or was replaced in it, or "": :func:`_departure`'s first, where nothing
    in the section doubts it."""
    return _departure(name, section, row, others)[0]


def _departure(name, section, row="", others=(), party=None):
    """``(left, doubt, why)``: the sentence of the race's own section that
    says *name* left the race or was replaced in it (:func:`_reads_left`), or
    ""; or, where a sentence may say so and the reader cannot honour it, that
    sentence as *doubt* and *why* (*left* is then ""). *row* is the name of
    the November row standing where they should, *others* the folded name
    words of everyone else in the race, *party* the key of the line the
    nominee stands for.

    The reader honours only the sentences it honoured before PR #241, and
    not every one of them: of those, a sentence is a doubt where it is an
    image's caption, not the page's own text (main's reader read captions,
    and "Swan withdrew from the race in 2024" under a photograph made a
    nominee "withdrawn"); where it does not write their surname as a name ("a
    swan died on the lake"); where it names another year than the cycle's
    ("Swan withdrew from the race in 2018"); where the title before their
    name is another party's ("Republican Swan withdrew" is not a Democrat's);
    or where any sentence naming them, or the next sentence, speaks of a
    reinstatement, a re-entry, a reversal, a denial or a report that was
    false ("Swan withdrew from the race. A court reinstated her."). And any
    sentence in a shape the reader does not honour - an age, a party's
    bracket or title, a re-election, a word that opens a sentence before the
    surname - is a doubt (PR #241's third read: each such shape, honoured,
    made a nominee main reads rightly "defeated" read "withdrawn" over a
    sentence about another race).

    A doubt is never dropped and never honoured: anywhere in the section, it
    takes the place of any departure honoured beside it, and
    :func:`november_row_names` takes neither fold and refuses the row for a
    person, on any party's line, the sentence and why quoted. Read as no
    sentence at all, an undone departure left the row to the infobox's very
    count, and the nominee the page says withdrew took the row's loss (PR
    #241's second reader).
    """
    tokens = _tokens(name)
    if len(tokens) < 2:
        return "", "", ""
    lines = _read_lines(section)
    a_surname = re.compile(rf"(?<![\w'’-]){re.escape(tokens[-1])}(?![\w-])")
    undoing, following = "", {}
    for at_line, (_line, said) in enumerate(lines):
        for at, (sentence, _own) in enumerate(said):
            following[(at_line, at)] = said[at + 1][0].strip() if at + 1 < len(said) else ""
            cased, low = _cased_and_lowered(sentence)
            if (not undoing and _UNDONE.search(low)
                    and any(cased[m.start()].isupper() for m in a_surname.finditer(low))):
                undoing = sentence.strip()

    def undone(at):
        after = following.get(at, "")
        by = undoing or (after if _UNDONE.search(_cased_and_lowered(after)[1]) else "")
        return (json.dumps(_quoted(by), ensure_ascii=False) + " may say that was undone or untrue"
                if by else "")

    def otherwise(words):
        """Whether the titles directly before their name give another party."""
        for word in words[:4]:
            folded = _fold(word)
            if folded in _PARTY_TITLES:
                if party_key(folded) != party:
                    return True
            elif folded not in _TITLE_WORDS:
                break
        return False

    def why_doubted(at, sentence, is_own, places):
        """Why a sentence that may say they left is not honoured, or ""."""
        years = sorted({year for year in _A_YEAR.findall(sentence) if int(year) != CYCLE})
        by = undone(at)
        if by:
            return by
        if not is_own:
            return "it is an image's caption, not the page's own text"
        if not any(capitalised for capitalised, _words in places):
            return "it does not write their surname as a name"
        if years:
            return f"it names {', '.join(years)}, not {CYCLE}"
        if party and not any(capitalised and not otherwise(words) for capitalised, words in places):
            return "the title before their name is another party's"
        return ""

    left, doubts = [], []
    honoured = _reads_left(name, lines, row, others)
    for at, sentence, is_own, places in honoured:
        why = why_doubted(at, sentence, is_own, places)
        (doubts if why else left).append((at, sentence, why))
    seen = {item[0] for item in honoured}
    for at, sentence, is_own, places in _reads_left(name, lines, row, others, doubted=True):
        if at not in seen:
            doubts.append((at, sentence, why_doubted(at, sentence, is_own, places)
                           or "this reader does not take a sentence of that shape as a departure "
                              "from this race"))
    if doubts:
        _at, sentence, why = min(doubts, key=lambda item: item[0])
        return "", _quoted(sentence), why
    return (_quoted(left[0][1]) if left else ""), "", ""


def november_row_names(boxes, rows, aliases=None, on_a_list=None, section="", complete=False,
                       listed=()):
    """``(boxes, renamed, refused, looked, marked)``: whose a November row
    is, where it stands under another name in the place of a party's nominee
    (rule 63). *complete* is whether the state's list *on_a_list* asks is
    the race's whole ballot, and *listed* the ``(name, party)`` it prints
    that no filing holds.

    A party's primary winner, or the infobox's nominee a filing holds, missing
    from the November table is never "withdrawn" on that alone when the table
    holds a row of their party under a name the page gives nowhere else but,
    at most, its infobox (:func:`_displaced`). Each such row is decided here,
    where the filings are known, in this order:

    - a row whose name is the nominee's own filing - by the matcher, or by an
      evidenced ``overrides.RESULT_NAMES`` entry keyed on their FEC id - is
      theirs; a ``held`` row (:func:`_displaced`: one read as standing in
      their place only since PR #241) only by such an entry or the curated
      roster's name, a person's record, never by the matcher alone;
    - a row a filing or a state's list holds is a person, and the race reads
      as the page says: a replacement who filed loses nothing to the primary's
      winner, whatever count a stale infobox still credits that winner with.
      So does a nominee a Withdrawn list names;
    - a nominee the state's whole list for the race does not print has left,
      as a Withdrawn list says (rule 77: the list is the ballot), and one a
      sentence of the section says left the race or was replaced in it
      (:func:`_left_in_prose`: a sentence plainly theirs and plainly about
      the race, never one about a forum, a relative or a namesake). The row
      reads as the page has it, and never silently: it is *looked* at, with
      the sentence quoted, so a person sees it the day it happens. A sentence
      that is not about the race changes nothing;
    - where nothing can tell whether the nominee left - the state's whole
      list prints, under their party, a name no filing holds that may be
      theirs (:func:`certify_race`'s test: a legal name the matcher cannot
      tie to them, or a relative named in their place), or a sentence of the
      section may say they left and the reader does not honour it - a shape it
      does not honour, a caption, another year, a departure another sentence
      undoes (:func:`_departure`'s doubt) - or where the row is ``held``,
      neither fold below is taken, and the row is refused on any party's
      line, with what a person may record (PR #241's readers: by the folds
      the nominee took the row's loss over the list's own relative, or over
      the page's word that she withdrew; honoured, such a sentence about
      another race made a nominee main reads rightly "defeated" read
      "withdrawn");
    - a row carrying the very count the infobox credits the party's one
      missing nominee with is theirs (Minnesota's 8th's "Jeanne Hendricks" on
      168,350 is the infobox's Trina Swanson on 168,350): one nominee and one
      row only, a count above zero, and a count a vote apart is another count;
    - an unmarked row sharing the one nominee's surname, where no other filer
      in the race carries it, is theirs (its 5th's "Joe Nagel"), but never
      beside a sentence of the section holding their surname and any word of
      leaving (:func:`_may_have_left`): the row is then refused, on any
      party's line, never read as the page has it - "Free withdrew from the
      October debate" would otherwise make a minor party's filed nominee
      "withdrawn". A marked one never is by the surname alone: a
      relative named in a nominee's place shares it, and the departed nominee
      would read "elected". *marked* names each such marked row, ``{name:
      {"for": [nominee], "remedy"}}``, for the mark's refusal to say whose
      surname it shares and how a person ties it to them.

    *renamed* lists the rows that are the nominee's, ``{"name", "as", "why"}``.
    Such a row is renamed in *boxes*, in the infobox too where it repeats the
    name: the nominee takes its result, the page's spelling is not shown,
    nobody is listed twice, and the row carries none of its own link - the
    article a stranger's name links is not the nominee's (rules 24 and 33).

    Any other such row on a Democratic or Republican line, and any refused
    above on any line, is *refused*,
    ``{"name", "for": [nominees], "why"}``, as a mark on such a name is: it is
    flagged ``refused`` in *boxes*, gives its name no status wherever the page
    writes it, and the table decides nothing for the nominees it stands in for,
    who read as before the count (:func:`resolve_race`); its count still
    stands in the table, so the winner's own mark is held to the same gates.
    Its "why" says what a person may record to settle it, where the row
    shares the nominee's surname or the list prints a name that may be
    theirs. On any other line it reads as the page has it and is *looked* at,
    ``{"name", "for", "why"}`` (and ``"sentence"`` where one is why): a minor
    party substitutes its candidates, and theirs often have no filing. A
    marked row is left to the mark's own refusal (:func:`refuse_marks`, and
    the filing a mark needs) - but one refused above for a doubt, the list's
    name or being ``held`` is refused as an unmarked one is, on any day: its
    mark elects nobody, and the race reads as before the count (left to the
    mark's refusal, it stood as the page has it until the count, and after
    it wherever anything else vouched for its name). Such a row says
    ``"marked"``: after the count the race keeps its last read, as a refused
    mark's does (:func:`carry_refused`), so a call an earlier read took is
    not undone by a row renamed beside a sentence the reader only doubts.
    """
    from .candidates import display_name

    canon = _canonical(boxes)
    spelled = {}
    for (_title, raw), (_same, fixed) in zip(boxes, canon):
        for before, after in zip(raw, fixed):
            spelled.setdefault(after["name"], set()).add(before["name"])

    def ids(name):
        """Every filing a page's name is, by any spelling the page gives it."""
        out = set()
        for form in sorted(spelled.get(name, set()) | {name}):
            out.update(_certified_ids(form, rows, aliases))
        return out

    pool = [(row["candidate_id"], _tokens(display_name(row.get("name")))) for row in rows]
    pool += [(cid, _tokens(name)) for name, cid in (aliases or []) if name and cid]
    fold, renamed, refused, looked, marked = {}, [], {}, [], {}
    on_page = {r["name"] for _title, fixed in canon for r in fixed}

    def theirs(name, nominee, why):
        fold[name] = nominee
        renamed.append({"name": name, "as": nominee, "why": why})

    def everyone_but(name):
        """The name words of every filer and of everyone else the page names."""
        words = {word for _cid, tokens in pool for word in tokens}
        return words.union(*(_tokens(other) for other in on_page if other != name))

    def listed_as(nominee, party):
        """The names the state's list prints, under *party*, that no filing
        holds and that may be *nominee* under another name - a legal name the
        matcher cannot tie to them, or a relative of theirs named in their
        place: nothing here can tell which - by :func:`certify_race`'s own
        test (rule 12). A name under another party is neither."""
        if not listed:
            return []
        mine = [nominee] + sorted({display_name(r.get("name")) for r in rows
                                   if r["candidate_id"] in ids(nominee)})
        return [n for n, of in listed
                if party_key(of) == party
                and any(_one_person(m, n) or _maybe_named({"name": m}, {"unmatched": {n: NOMINEE}})
                        for m in mine)]

    def remedy(nominee):
        held = sorted(ids(nominee))
        return ("an evidenced overrides.RESULT_NAMES entry on their FEC id"
                + (f" ({', '.join(held)})" if held else ""))

    def recorded(name, nominee):
        """Whether a person's own record gives the row's *name* as *nominee*:
        an evidenced ``overrides.RESULT_NAMES`` entry on a filing of theirs,
        or the curated roster's name for one."""
        from . import overrides
        mine, key = ids(nominee), " ".join(_fold(name).split())
        return (any(cid in mine and alias == name
                    for cid, (alias, _why) in overrides.RESULT_NAMES.items())
                or any(cid in mine and " ".join(_fold(alias).split()) == key
                       for alias, cid in (aliases or []) if alias and cid))

    for item in _displaced(canon, filed=ids):
        for row in item["rows"]:
            name = row["name"]
            found, unclear = match_names([name], rows, aliases)
            filings = set(found.get(name) or ()) | set(_exact_filing(name, rows))
            holders = [n for n in item["nominees"] if filings & ids(n)]
            # A held row (:func:`_displaced`) is theirs only on a person's
            # own record of it: read before as nobody's place, it is no one's
            # by the matcher's word alone either.
            fitted = len(holders) == 1 and item.get("held") and not recorded(name, holders[0])
            if len(holders) == 1 and not fitted:
                theirs(name, holders[0], "a filing of theirs, or an evidenced overrides.RESULT_NAMES "
                                         "entry, gives that row's name")
                continue
            if not fitted and (filings or unclear or (on_a_list and on_a_list(name))):
                continue                    # a person a filing or a list holds
            of = ("of their party" if not item.get("anyLine")
                  else "on a line whose own nominee already stands")
            under = ("under a name the page gives nowhere else" if fitted
                     else "under a name no filing and no state's list holds")
            # The whole list leaves a nominee out only where it prints no name,
            # under their party, that may be theirs: under a legal name the
            # matcher cannot tie to them, they had "left" (PR #217's second
            # reader); a relative named in their place is such a name too, so
            # neither fold may give them the row (PR #241's).
            unprinted = [n for n in item["nominees"]
                         if complete and on_a_list and not on_a_list(n)]
            printed_as = {n: listed_as(n, item["party"]) for n in unprinted}
            gone = {n: "the state's whole list for the race does not print them"
                    for n in unprinted if not printed_as[n]}
            told = {n: _departure(n, section, name, everyone_but(name), party=item["party"])
                    for n in item["nominees"] if n not in gone}
            said = {n: left for n, (left, _doubt, _why) in told.items()}
            nominees = [n for n in item["nominees"] if n not in gone and not said[n]]
            if not nominees:
                # The list or the page's own sentence says they left: the row
                # stands as the page has it, and a person is told why.
                sentence = next((said[n] for n in item["nominees"] if said.get(n)), "")
                why = ("the page's own sentence says the nominee left the race: "
                       + json.dumps(sentence, ensure_ascii=False)
                       if sentence else "the state's whole list for the race does not print "
                                        "the nominee")
                looked.append(dict({"name": name, "for": list(item["nominees"]),
                                    "why": f"a November row {of} {under}, where the nominee "
                                           f"should stand; {why}; read as the page has it"},
                                   **({"sentence": sentence} if sentence else {})))
                continue
            # What a person is told beside a refusal, to settle it. Each of
            # these leaves nothing able to tell whether the nominee left: no
            # fold is taken, and the row is refused on any party's line.
            notes = [f"the state's whole list prints, under their party, "
                     f"{', '.join(json.dumps(p, ensure_ascii=False) for p in printed_as[n])}, "
                     f"which no filing holds and which may be {n} under another name, or "
                     f"someone named in their place: if it is them, {remedy(n)} ties them; if "
                     f"it is someone in their place, the refusal stands until the page gives "
                     f"the name the list prints"
                     for n in nominees if printed_as.get(n)]
            notes += [f"the section's sentence {json.dumps(told[n][1], ensure_ascii=False)} may "
                      f"say {n} left the race, but {told[n][2]}, so it is not honoured, and "
                      f"neither it nor the row's count settles whose the row is: if it is "
                      f"theirs, {remedy(n)} reads it as theirs; if it is a replacement the state "
                      f"certified, the state's list for the race in overrides.CERTIFIED_BALLOTS"
                      for n in nominees if told[n][1]]
            if item.get("held"):
                notes += [f"the row is read as standing in {n}'s place only because its line's "
                          f"own nominee is one a filing or the page's other words hold, not a "
                          f"primary or the infobox, so neither its count nor its surname"
                          + (", nor its name fitting a filing of theirs," if fitted else "") +
                          f" settles whose it is: if it is theirs, {remedy(n)} reads it as "
                          f"theirs; if it is someone the state certified, the state's list for "
                          f"the race in overrides.CERTIFIED_BALLOTS"
                          for n in nominees]
            unsure = bool(notes)
            votes = row.get("votes")
            twins = [r for r in item["rows"] if r is not row and r.get("votes") == votes]
            fits = [n for n in nominees if votes and item["popular"].get(n) == votes]
            if len(fits) == 1 and not twins and not unsure:
                theirs(name, fits[0], "the infobox names them for that party with the very count "
                                      "that row carries")
                continue
            tokens = _tokens(name)
            kin = [n for n in nominees
                   if len(tokens) >= 2 and len(_tokens(n)) >= 2 and _tokens(n)[-1] == tokens[-1]]
            if row["won"] and not unsure:
                # The mark's own refusal takes the table: never the nominee's
                # by a shared surname alone, or a relative named in the place
                # of a nominee who left would make the one who left "elected".
                # That refusal says whose surname it shares, and how a person
                # ties the row to them where it is theirs.
                if len(kin) == 1:
                    marked[name] = {"for": kin, "remedy": remedy(kin[0])}
                continue
            if row["won"]:
                # Beside what doubts whose the row is, a marked row is refused
                # as an unmarked one is, on any day: the very count would have
                # made the mark the nominee's, and left to the mark's refusal
                # alone the row stood as the page has it until the count - the
                # nominee "withdrawn" without a word - and after it wherever
                # anything vouched for the row's name. Refused, its mark
                # elects nobody, and the race reads as before the count.
                notes.append("the table's mark is on this row, and elects nobody while it is "
                             "refused: after the count the race keeps the last read of it")
            if (len(nominees) == 1 and kin and len(item["rows"]) == 1 and not unsure
                    and not {cid for cid, words in pool if tokens[-1] in words} - ids(nominees[0])):
                # Never by the surname alone where any sentence holds theirs
                # and a word of leaving, however loosely: a relative named in
                # the place of a nominee who left shares it, and the departed
                # nominee would take the row's loss with only a renamed row's
                # warning (PR #217's second reader). Refused instead, loudly,
                # on any party's line: read as the page has it, a minor
                # party's filed nominee was "withdrawn" for "Free withdrew
                # from the October debate" (PR #241's).
                doubt = _may_have_left(nominees[0], section)
                if not doubt:
                    theirs(name, nominees[0], ("the row is their party's," if not item.get("anyLine")
                                               else "the row, " + of + ",") +
                           " shares their surname, and no other filer in the race carries it")
                    continue
                # A person settles it either way (rule 63): the alias where
                # the row is theirs; the state's list where it is someone
                # certified in their place - the one remedy there is for a
                # nominee with no filing to key an alias on.
                notes.append("the row shares their surname, but the section's sentence "
                             + json.dumps(doubt, ensure_ascii=False) + " may say they left the "
                             "race, so the surname alone does not make the row theirs: if it is "
                             "theirs, " + remedy(nominees[0]) + " reads it as theirs; if it is a "
                             "replacement the state certified, the state's list for the race in "
                             "overrides.CERTIFIED_BALLOTS")
                unsure = True
            note = "".join("; " + text for text in notes)
            if item["party"] in _MAJOR or unsure:
                refused[name] = {"name": name, "for": list(nominees),
                                 "why": (f"a November row {of}" if item["party"] in _MAJOR
                                         else "a minor party's November row" if not item.get("anyLine")
                                         else "a November row " + of) +
                                        f" {under}, standing where the nominee should" + note}
                if row["won"]:
                    # It bore the table's mark: the race's last read is kept,
                    # as a refused mark's is (carry_refused, rule 8).
                    refused[name]["marked"] = True
            else:
                looked.append({"name": name, "for": list(nominees),
                               "why": ("a minor party's November row" if not item.get("anyLine")
                                       else "a November row " + of) +
                                      f" {under}, where its nominee should stand" + note
                                      + "; read as the page has it"})
    if fold or refused:
        out = []
        for (title, raw), (_same, fixed) in zip(boxes, canon):
            clean = _clean_title(title)
            november = clean == INFOBOX_TITLE or (clean not in LIST_TITLES
                                                  and _stage(clean) == "general")
            changed = []
            for before, after in zip(raw, fixed):
                if november and after["name"] in fold:
                    # Read as someone else's, it carries none of its own link.
                    changed.append(dict(before, name=fold[after["name"]], article=None))
                elif november and clean != INFOBOX_TITLE and after["name"] in refused:
                    changed.append(dict(before, refused=True,
                                        standsFor=refused[after["name"]]["for"]))
                else:
                    changed.append(before)
            out.append((title, changed))
        boxes = out
    return (boxes, renamed, [refused[name] for name in sorted(refused)],
            sorted(looked, key=lambda item: item["name"]), marked)


def _canonical(boxes):
    """Rewrite every row's name to the first spelling seen for that person.

    Pages routinely write a candidate one way in the primary table and
    another on the general ballot ("Norma J. Torres" / "Norma Torres").
    Treating those as two people made both ambiguous and left the real one
    unlabelled. A letter-apart misspelling is folded in first
    (:func:`_near_spellings`).
    """
    near = _near_spellings(boxes)
    near.update({k: v for k, v in _hyphen_spellings(boxes).items() if k not in near})
    near.update({k: near.get(v, v) for k, v in _infobox_spellings(boxes).items() if k not in near})
    # Two names in one table are two people, however alike: a top-four
    # primary listed both Alaska Sullivans.
    tables = _tables(boxes, near)
    seen = []
    out = []
    for title, rows in boxes:
        fixed = []
        for row in rows:
            name = near.get(row["name"], row["name"])
            if name not in seen:
                same = [s for s in seen if _same_spelling(s, name)
                        and not any(s in t and name in t for t in tables)]
                if len(same) == 1:
                    name = same[0]
                else:
                    seen.append(name)
            fixed.append(dict(row, name=name))
        out.append((title, fixed))
    return out


def _spellings(boxes):
    """``{name resolve_race reports: every spelling the page uses for them}``."""
    out = {}
    for (_title, raw), (_same, fixed) in zip(boxes, _canonical(boxes)):
        for before, after in zip(raw, fixed):
            out.setdefault(after["name"], set()).add(before["name"])
    return out


def _match_spellings(outcome, boxes, rows, aliases, matched, ambiguous):
    """Match a person by another spelling their page gives them.

    The kept spelling is the first the page uses, and that may be the one
    no filing fits: ID-1's November table writes "Sarah Zabel Peterson",
    its infobox "Sarah Zabel", and the filing is ZABEL, SARAH. A filing
    another name already matched is never taken.
    """
    taken = {cid for cids in matched.values() for cid in cids}
    for name, spellings in _spellings(boxes).items():
        if name not in outcome or name in matched or name in ambiguous:
            continue
        for other in sorted(spellings - {name}):
            found, unsure = match_names([other], rows, aliases)
            cids = found.get(other) or []
            if cids and not unsure and not taken & set(cids):
                matched[name] = cids
                taken |= set(cids)
                break
    return matched


_COUNTY_CONVENTION = re.compile(r"\bcounty\b.*\bconvention\b", re.I)


def resolve_race(boxes, has_runoff=False, open_primary=False, runoff_held=True,
                 general_held=False, general_runoff=False, general_runoff_held=False,
                 ranked_choice=False, late=None, called=None, majority=False):
    """Who is still standing, from a race's results tables.

    *called* names a November winner a route other than a table's mark gives
    (the national route, :func:`national_call`); a call the infobox route put
    on the page's own rows (:func:`infobox_call`) is read from them. Either is
    settled by :func:`_settle_general`, as a mark is.

    Returns ``{name: status}`` for everyone named in a primary-stage table,
    on the general ballot, in the infobox, or in a Withdrawn / Eliminated
    candidate list. *late*, a set, is given the names whose ELECTED or
    DEFEATED the December round decided (an open primary's general
    election, Georgia's general election runoff), so the page can say so in
    that round's words, never "in November" (PR #170 review).

    The general-election table, when the page has one, is the authority: the
    people in it are the nominees and everyone else named in a primary or
    runoff table is out. It exists for exactly this purpose and it is the
    table editors update first. Without one, a party's runoff table decides
    for the people in it. Without that either, a primary's marked winner is
    the nominee - unless the state holds runoffs and the primary marked two
    winners, in which case they only *advanced* and the page has not caught
    up with the runoff yet.

    Leaving the race is not losing it. A marked primary winner who is not on
    the general ballot withdrew (Chuck Edwards, NC-11; Graham Platner, Maine
    Senate); a primary loser is eliminated however the page annotates their
    row (Janet Mills suspended her campaign, stayed on the ballot and lost).

    *open_primary* is a seat whose first round is a nonpartisan primary on
    general-election day (Louisiana's House seats in 2026). Its November table
    is that primary: nobody has any status until it marks a result (see
    :func:`_open_rounds`), the two marked winners only advance and everyone
    else in it is out, one marked winner with a majority of the counted vote
    is elected outright, and once *runoff_held* a December runoff table that
    marks a winner decides it.

    Once *general_held* (the day after Election Day), the November table's
    marked winner is ELECTED and everyone else on it DEFEATED; with no
    marked winner, or several and no runoff, nothing changes (rule 29). In a
    state with *general_runoff* (Georgia), a runoff table with no party in its
    title is the general runoff: its two are in a RUNOFF, everyone else on
    the November ballot is DEFEATED, and once *general_runoff_held* its marked
    winner is ELECTED. An open primary's first round is the November election
    itself: its majority winner is ELECTED, its top two are in a RUNOFF, and
    the rest are DEFEATED. Where the count is by *ranked_choice* (Maine,
    Alaska), a marked winner is ELECTED only beside a majority of the votes
    in a November table that marks them: first choices are a lead, never a
    win, until the rounds are tabulated. Where *majority* alone elects and no
    runoff follows (Vermont's governor, whom the General Assembly elects where
    nobody has one: kyc/election_law.py), a mark stands only beside a
    majority, as under ranked choice.
    """
    if open_primary:
        boxes = _open_rounds(boxes, runoff_held)
        if not any(r["won"] for title, rows in boxes
                   if title in (OPEN_PRIMARY_TITLE, OPEN_RUNOFF_TITLE) for r in rows):
            # Election night before the page has a result: no statuses at
            # all, so nothing is inferred from anyone's absence either.
            return {}
    primaries, runoffs, generals, infobox, lists = {}, {}, [], [], {}
    general_runoff_rows, general_tables, held, nobody = [], [], set(), set()
    for raw_title, rows in _canonical(boxes):
        title = _clean_title(raw_title)
        if title == INFOBOX_TITLE:
            infobox.extend(rows)
            continue
        if title in LIST_TITLES:
            lists.setdefault(title, []).extend(rows)
            continue
        stage = _stage(title)
        if general_runoff and not open_primary and _unpartisan_runoff(title):
            # "Runoff results", no party named: Georgia's December round, or a
            # party runoff an editor titled without its party. Kept with the
            # runoffs as well; _settle_general tells them apart by who is in it.
            general_runoff_rows.extend(rows)
        if stage == "runoff":
            runoffs.setdefault(title, []).extend(rows)
        elif stage == "primary":
            primaries.setdefault(title, []).extend(rows)
        elif stage == "general":
            # A row whose name was refused (november_row_names) names nobody,
            # and a write-in is not printed: neither is read as on the ballot
            # or as left off it (rule 77). Their counts stay in the table.
            generals.extend(r for r in rows if not _names_nobody(r))
            general_tables.append(rows)
            held.update(name for r in rows if r.get("refused") for name in r.get("standsFor", ()))
            nobody.update(r["name"] for r in rows if r.get("refused"))

    status = _resolve_tables(primaries, runoffs, generals, has_runoff or open_primary)
    for name in held:
        # The nominee a refused row stands in the place of: the table says
        # nothing of them, so they did not leave the race by its silence, and
        # nothing below settles them. They read as before the count.
        if status.get(name) in (None, WITHDRAWN):
            status[name] = NOMINEE

    # Who lost a decided contest. Nothing below may turn them into anything
    # else: a convention's "Withdrawn" list naming a primary loser, or a
    # ''(withdrawn)'' on their primary row, does not undo the count.
    # A county convention is not one of them: New Jersey's award the
    # county's ballot line, and the primary comes after. NJ-7's Megan
    # O'Rourke lost two and withdrew before the primary; once the page's
    # two apostrophes were read as one name, those tables made her
    # "eliminated" - "Lost the primary" - over the Withdrawn list.
    decided = {t: rows for t, rows in primaries.items() if not _COUNTY_CONVENTION.search(t)}
    lost = _losers(decided, runoffs) - {r["name"] for r in generals if not r["withdrawn"]}
    for name in lost:
        status[name] = ELIMINATED

    ballot = {r["name"] for r in generals if not r["withdrawn"]}
    after_nomination = {r["name"] for r in lists.get(WITHDREW_NOMINEE_LIST, [])}
    withdrew = {r["name"] for r in lists.get(WITHDRAWN_LIST, [])}
    for name in after_nomination | withdrew:
        if name in lost:
            continue
        # A generic "Withdrawn" list does not outrank the November ballot -
        # someone can leave a party's primary and run as an independent. A
        # "Withdrew after nomination" list is about the nominee and does.
        if name in ballot and name not in after_nomination:
            continue
        status[name] = WITHDRAWN
    for row in lists.get(ELIMINATED_LIST, []):
        status.setdefault(row["name"], ELIMINATED)

    # The infobox names the November ballot and is kept current before the
    # tables are. It adds nominees the tables do not know about and settles a
    # runoff the runoff table has not caught up with. It never overrules a
    # table's verdict: an infobox still showing a presumptive nominee who
    # then lost the primary would otherwise put them back on the ballot, and
    # an infobox showing only the incumbent must not strike out a challenger
    # the primary table has crowned. An open primary has no nominees to name.
    if not open_primary:
        for row in infobox:
            # A name the November table's refused row gives is nobody's in
            # the infobox either: one editor's word in two places.
            if row["name"] not in nobody and status.get(row["name"]) in (None, ADVANCED):
                status[row["name"]] = NOMINEE
    if general_held and open_primary:
        _settle_open_primary(status, boxes, late)
    elif general_held:
        # A seat won only by a majority - ranked choice (Maine, Alaska), or a
        # December runoff below one (Georgia) - is not decided by a mark on a
        # leader short of it.
        needs_majority = ranked_choice or general_runoff or majority
        if not general_tables:
            # The infobox route's call with no November table (infobox_call),
            # once refuse_marks has let it stand.
            on_box = {r["name"] for r in infobox if r.get("called") == CALLED_INFOBOX}
            called = called or (on_box.pop() if len(on_box) == 1 else None)
        _settle_general(status, generals, general_runoff_rows, general_runoff_held,
                        majority_of=(general_tables, ({r["name"] for r in infobox} - nobody) | held)
                        if needs_majority else None, late=late, called=called)
    return status


_PARTY_WORDS = re.compile(
    r"primary|convention|caucus|party|democrat|republican|libertarian|green|\bdfl\b", re.I)


def _names_nobody(row):
    """A November row that puts nobody on the ballot: one whose name was
    refused, or a write-in the table does not mark the winner."""
    return bool(row.get("refused") or (row.get("writeIn") and not row["won"]))


def _unpartisan_runoff(title):
    """A runoff table that names no party and no primary ("Runoff results")."""
    return _stage(title) == "runoff" and not _PARTY_WORDS.search(title)


def _settle_general(status, generals, runoff_rows, runoff_held, majority_of=None, late=None,
                    called=None):
    """Who won in November, from the general table's marked winner.

    Someone already WITHDRAWN - listed as having withdrawn after the ballots
    were printed, their row left in the table - stays withdrawn unless the
    table marks them the winner. The two a decided general runoff settles
    go in *late* (:func:`resolve_race`). *called* is a winner a route other
    than a table's mark names where no row is marked (rule 63): settled by
    the same lines, the majority gate with them - which no call with no
    table behind it can meet."""
    ballot = [r for r in generals if not r["withdrawn"]]
    names = {r["name"] for r in ballot
             if status.get(r["name"]) != WITHDRAWN or r["won"]}
    in_runoff = {r["name"] for r in runoff_rows if not r["withdrawn"]}
    # A general runoff is between people on the November ballot. A party
    # runoff's loser never was, so a table holding anyone else is not one.
    if len(in_runoff) >= 2 and in_runoff <= names:
        for name in names - in_runoff:
            status[name] = DEFEATED
        decided = runoff_held and any(r["won"] for r in runoff_rows if not r["withdrawn"])
        for row in runoff_rows:
            if row["withdrawn"]:
                continue
            status[row["name"]] = (ELECTED if row["won"] else DEFEATED) if decided else RUNOFF
            if decided and late is not None:
                late.add(row["name"])
        return
    winners = {r["name"] for r in ballot if r["won"]}
    if called and not winners:
        # A call with no mark in a table (the infobox route with no November
        # table, the national route): settled as a mark on them is, over the
        # November table where there is one, else over the page's nominees.
        if not generals:
            if status.get(called) != NOMINEE:
                return
            names = {n for n, s in status.items() if s == NOMINEE}
        elif called not in names:
            return
        winners = {called}
    if len(winners) != 1:
        return                      # count continuing, or a page mid-edit
    if majority_of is not None:
        tables, nominees = majority_of
        if not any(_majority(rows, winners) for rows in tables):
            return                  # first choices, or a count short of a majority
        if not nominees <= {r["name"] for r in generals}:
            return                  # a November table that leaves out a nominee
    for name in names:
        status[name] = ELECTED if name in winners else DEFEATED


# ------------------------------------------- what a November mark stands on

# Under this share reporting, by the infobox's own word, its count is no count
# behind a mark in a table that has none: on the night of 2026-11-04 Massachusetts'
# named its winner at 15, Iowa's and Colorado's at 0. Waiting costs a read, and
# a count that has come on is shown by the next one (rule 8).
REPORTING_FLOOR = 50

# A lead under this share of every vote the table counts is one a canvass, late
# ballots or a recount can undo: half a point is the margin at which Florida and
# Arizona recount without being asked. A mark on such a lead is an editor's
# call, not a count's: on 2026-11-06 the page for Minnesota's 1st marked Jake
# Johnson the winner on 163,055 to 162,733 (322 votes, 0.10 points) with its
# infobox declaring him, and by 2026-11-08 the infobox's "after_election" and
# "ongoing = no" were blanked while the table kept its mark. So such a mark
# stands only while the same page's infobox still declares that person.
CLOSE_MARGIN = 0.005

LEADS, BEHIND, UNCOUNTED = "leads", "behind", "uncounted"


def _counted(rows, field="votes"):
    """Each person's count in a table: their "Total" row where one is filled,
    else the sum of their lines. New York's fusion tables give a person a line
    a party, and read line by line a mark on the larger second line stood over
    someone with more votes in all."""
    lines, totals = {}, {}
    for row in rows:
        count = row.get(field)
        if not count:
            continue
        if (row.get("party") or "").strip().lower() == "total":
            totals[row["name"]] = max(count, totals.get(row["name"], 0))
        else:
            lines[row["name"]] = lines.get(row["name"], 0) + count
    return {**lines, **totals}


def _lead(rows, name, field="votes"):
    """Whether *name* leads a table's counts (or an infobox's, *field*
    "popular"): LEADS, BEHIND, or UNCOUNTED where fewer than two rows hold a
    count above zero. Zero is no count: a table waiting for its first returns
    prints one for everybody."""
    counted = _counted(rows, field)
    if len(counted) < 2:
        return BEHIND if counted and name not in counted else UNCOUNTED
    if name not in counted:
        return BEHIND
    return LEADS if all(counted[name] > v for n, v in counted.items() if n != name) else BEHIND


def _close(rows, name, field="votes"):
    """*name*'s lead over the runner-up where it is under CLOSE_MARGIN of every
    vote the table counts, as ``(votes, share)``; else None. Every vote once
    (``boxOnce``): the table's own total line, or its people's counts with its
    write-in and unnamed lines, whichever is larger - never ``boxVotes``, which
    a fusion table's "Total" rows double, so that New York's threshold was one
    point and the share printed to a person half the true one."""
    margin = _margin(rows, name, field)
    if not margin:
        return None
    lead, base = margin
    return (lead, lead / base) if lead < CLOSE_MARGIN * base else None


def _margin(rows, name, field="votes"):
    """``(lead, every vote)``: *name*'s lead over the runner-up and every vote
    the table counts once, as :func:`_close` measures them; None where
    *name* has no count or nobody else does."""
    counted = _counted(rows, field)
    if name not in counted or len(counted) < 2:
        return None
    lead = counted[name] - max(v for n, v in counted.items() if n != name)
    boxed = [r["boxOnce"] for r in rows if r.get("boxOnce")] if field == "votes" else []
    return lead, max(boxed + [sum(counted.values())])


def _declared(name, infobox):
    """Whether the page's infobox declares *name* the seat's holder after the
    election ("after_election"), and does not mark the count ongoing."""
    return (not any(r.get("ongoing") for r in infobox)
            and any(r.get("declared") and _one_person(r["declared"], name) for r in infobox))


def _too_close(rows, name, infobox, field="votes"):
    """Why a leading mark on *name* does not stand for its margin, or None."""
    close = _close(rows, name, field)
    if not close or _declared(name, infobox):
        return None
    votes, share = close
    return (f"their lead of {votes:,} votes ({100 * share:.2f} points) is under "
            f"{100 * CLOSE_MARGIN:g} points of the count, and the page's infobox does not "
            "declare them (after_election, not ongoing)")


def _no_other_name(name, ballot, infobox, crowned, entries, same):
    """True where nobody but *name* is on the whole ballot, so no count may
    ever come: Florida prints no unopposed candidate. The certified list is
    asked first, and anyone else on it - a write-in too, who is counted -
    settles it (the list's whole, *entries*, kinds off the ballot aside). A
    list naming them alone says so only where it is the whole ballot. Without
    one, the page: the table and the infobox name nobody else, and no primary
    on it holds anyone else who may be running (*crowned*: its marked winners,
    and anyone in a primary table *name* is not in, an unopposed nominee is
    often left unmarked; both less whoever a Withdrawn list names). A Democrat
    a primary table crowned, whom a November table left off, reads "withdrawn"
    to the status table, and would have left the Republican alone on the
    ballot."""
    from .certified import BALLOT, UNOPPOSED, WRITE_IN

    if entries is not None:
        running = [e for e in entries["entries"] if e["kind"] in (BALLOT, UNOPPOSED, WRITE_IN)]
        if any(not same(name, e["name"]) for e in running):
            return False
        if running and entries.get("complete"):
            return True
    return not (({r["name"] for r in ballot if not r["withdrawn"]} |
                 {r["name"] for r in infobox} | crowned) - {name})


def _call_stands(name, rows, infobox, alone):
    """Why the infobox's declaration of *name* (:func:`infobox_call`) is no
    November call, or None: the infobox route's own gates, beside every gate
    a table's mark meets (rule 63, the lead's decision of 2026-11-10).

    The declaration is no exemption from anything here, as it is for a mark
    on a close lead (:func:`_too_close`): it is the whole of the call. The
    infobox declares them and does not mark the count ongoing; the November
    table's counts, where it gives any (*rows*), lead with them; the infobox
    gives two counts above zero and theirs leads; its share reporting, where
    it gives one, is at least REPORTING_FLOOR and can be read; and the lead is
    at least CLOSE_MARGIN of the count (the table's every vote where it has
    counts, else the infobox's). A declaration with no counts anywhere stands
    only where nobody else is on the ballot (*alone*), as an unopposed mark
    does."""
    if any(r.get("ongoing") for r in infobox):
        return "the infobox marks the count ongoing"
    if not _declared(name, infobox):
        return "the infobox does not declare them"
    lead = _lead(rows, name)
    if lead == BEHIND:
        return "the November table's own counts do not lead with them"
    shown = _lead(infobox, name, "popular")
    if shown == BEHIND:
        return "the infobox's own counts do not lead with them"
    if shown == UNCOUNTED:
        if alone and lead == UNCOUNTED:
            return None
        return "the infobox declares them and gives no two counts above zero"
    if any(r.get("reportingUnread") for r in infobox):
        return "the infobox's share reporting cannot be read"
    low = [r["reporting"] for r in infobox if r.get("reporting") is not None]
    if low and min(low) < REPORTING_FLOOR:
        return f"the infobox's counts stand at {min(low):g} reporting"
    close = _close(rows, name) if lead == LEADS else _close(infobox, name, "popular")
    if close:
        votes, share = close
        return (f"their lead of {votes:,} votes ({100 * share:.2f} points) is under "
                f"{100 * CLOSE_MARGIN:g} points of the count, and a declaration with no "
                "mark does not call so close a race")
    return None


def _mark_stands(name, rows, infobox, alone):
    """Why the mark on *name* in the November table *rows* does not stand, or
    None. A table's counts must lead with them. A table with no counts stands
    only on the same page's infobox, counts above zero and them leading it, not
    marked ongoing, and at least REPORTING_FLOOR reporting where it says; or on
    nobody else being on the ballot (*alone*). A lead under CLOSE_MARGIN of the
    count stands only while the infobox declares them (:func:`_too_close`).
    A mark the infobox's declaration put there (:func:`infobox_call`) is held
    to :func:`_call_stands` instead, which grants no such exemption."""
    lead = _lead(rows, name)
    if lead == LEADS:
        return _too_close(rows, name, infobox)
    if lead == BEHIND:
        return "the table's own counts do not lead with them"
    if alone:
        return None
    shown = _lead(infobox, name, "popular")
    if shown == BEHIND:
        return "the table has no counts, and the infobox's do not lead with them"
    if shown == UNCOUNTED:
        return "the table has no counts, and the infobox gives no leading count"
    if any(r.get("ongoing") for r in infobox):
        return "the table has no counts, and the infobox marks the count ongoing"
    if any(r.get("reportingUnread") for r in infobox):
        return "the table has no counts, and the infobox's share reporting cannot be read"
    low = [r["reporting"] for r in infobox if r.get("reporting") is not None]
    if low and min(low) < REPORTING_FLOOR:
        return (f"the table has no counts, and the infobox's stand at {min(low):g} "
                "reporting")
    return _too_close(infobox, name, infobox, "popular")


def _top_two(rows, names):
    """Whether *names*, an open primary's two marks, hold the table's two
    highest counts, above zero and above everyone else's."""
    counted = _counted(rows)
    if not all(n in counted for n in names):
        return False
    floor = min(counted[n] for n in names)
    return all(v < floor for n, v in counted.items() if n not in names)


def _runoff_stands(ballot, names):
    """Whether a general runoff between *names* follows from the November
    counts (*ballot*): the two highest, and nobody at a majority of every vote
    the table counts (:func:`_majority`). An editor prepares the table before
    the count, and read as it stood it settled the race with nothing behind
    it: both named "in the runoff", the rest of the ballot defeated."""
    if len(names) != 2 or not _top_two(ballot, names):
        return False
    counted = _counted(ballot)
    boxed = [r["boxVotes"] for r in ballot if r.get("boxVotes")]
    base = max(boxed + [sum(counted.values())])
    return all(2 * votes <= base for votes in counted.values())


def _unmark(boxes, tables):
    """*boxes* with the marks gone from the tables titled in *tables*, and any
    call :func:`infobox_call` put there."""
    return [(title, [dict(r, won=False, called=None) for r in rows]
             if _clean_title(title) in tables else rows)
            for title, rows in boxes]


CALLED_TABLE, CALLED_INFOBOX, CALLED_NATIONAL = "table", "infobox", "national"
# A race decided by a state election office's own results, read as they are
# published (kyc/la_results.py: Louisiana's House seats, rule 64). The race's
# "source" says the same, and the page credits the office, never Wikipedia.
CALLED_OFFICE = OFFICE = "office"


# ------------------------------------------- the national summary's mark

# The national article's table of every district marks each winner with
# {{aye}} (rule 63's national route, the owner's decision of 2026-11-10: "Yes,
# with checks"). It is read only for a House race whose state's page marks and
# declares nobody, and gives no count or counts that put the same person first
# (national_counts).
NATIONAL_HOUSE = "2026 United States House of Representatives elections"

# A row of the table of every district: its header cell keys the district
# ({{ushr|ST|N|X}}, at-large "AL"); other tables of the article (retirements,
# special elections) key rows the same way; this one gives each district's PVI
# ({{shading PVI}}), and sits in its state's own section (national_rows).
_NATIONAL_ROW = re.compile(
    r"\n!\s*(?:[^|\n{]*\|\s*)?\{\{\s*ushr\s*\|\s*([A-Za-z]{2})\s*\|\s*(\d+|AL)\b[^{}]*\}\}"
    r"(.*?)(?=\n\|-|\n\|\}|\Z)", re.S | re.I)
_AYE = re.compile(r"\{\{\s*aye\s*\}\}", re.I)
_AYE_NAME = re.compile(
    r"\{\{\s*aye\s*\}\}\s*'*\s*(\[\[[^\]]+\]\]|[^(*\n\[]+?)\s*'*\s*\(([^()]*)\)", re.I)
_NATIONAL_WORDS = re.compile(
    r"\b(?:incumbent (?P<re>re-?elected)|incumbent lost (?P<lost>re-?election|renomination)"
    r"|(?P<new>new member elected)|(?P<party>[A-Z][\w'’]*(?:[ –-][A-Z][\w'’]*)*) "
    r"(?P<shift>hold|gain))\b", re.I)


def fetch_national(title=NATIONAL_HOUSE):
    """``{"title", "revid", "timestamp", "text"}``: the national article as
    read now, through the same request every results page goes through.
    Raises as :func:`fetch_wikitext` does; a failure concludes nothing."""
    from .portraits import _get

    params = {
        "action": "query", "prop": "revisions", "rvprop": "content|ids|timestamp",
        "rvslots": "main", "titles": title, "redirects": "1",
        "format": "json", "formatversion": "2",
    }
    url = f"{WIKI_API}?{urllib.parse.urlencode(params)}"
    payload = json.loads(_get(url, timeout=_TIMEOUT).decode("utf-8"))
    page = (payload.get("query", {}).get("pages") or [{}])[0]
    if page.get("missing") or "revisions" not in page:
        raise PageMissing(title)
    revision = page["revisions"][0]
    return {"title": page.get("title") or title, "revid": revision.get("revid"),
            "timestamp": revision.get("timestamp"),
            "text": revision["slots"]["main"]["content"]}


def national_url(title, revid=None):
    """The address of the national article, at the revision read."""
    base = "https://en.wikipedia.org/w/index.php?title=" + urllib.parse.quote(
        str(title).replace(" ", "_"))
    return base + (f"&oldid={revid}" if revid else "")


# A level-2 heading ("==Ohio=="), never a deeper one ("===Republican===").
_SECTION_HEAD = re.compile(r"^==(?!=)(.*?)==\s*$", re.M)


def _national_sections(text):
    """``[(start, heading)]`` for the national article's level-2 sections,
    each heading as plain words ("Ohio")."""
    out = []
    for match in _SECTION_HEAD.finditer(text):
        words = _COMMENT.sub("", match.group(1))
        words = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", words)
        out.append((match.start(), " ".join(words.split())))
    return out


def national_rows(text):
    """``{(state, district): row}`` from the national article's table of
    every district, the row's text after its header cell; a district two
    such rows key is None (which of them would be guessing).

    That table is the article's section for each state ("==Ohio=="), which
    lists every one of its districts with the district's PVI. A row anywhere
    else is another table's, however it is keyed: the "Crossover seats"
    tables list eight districts again with their PVI (revision 1384925256,
    2026-11-10), and read with the rest they made each of NE-2, NY-17, PA-1,
    CA-1, CA-3, CA-41, CA-48 and UT-1 two rows, and so none."""
    import bisect

    out = {}
    text = text or ""
    sections = _national_sections(text)
    starts = [start for start, _heading in sections]
    for match in _NATIONAL_ROW.finditer(text):
        body = match.group(3)
        if "shading pvi" not in body.lower():
            continue
        at = bisect.bisect_right(starts, match.start()) - 1
        if at < 0 or sections[at][1] != state_name(match.group(1).upper()):
            continue
        if "rowspan" in body.lower():
            # A district two members held (Texas's 18th and 33rd after the
            # redraw) spans two rows, the second with no header cell: its
            # words are the row's too, and must agree as well.
            more = re.search(r"\n\|-\s*\n!|\n\|\}", text[match.end():])
            body += text[match.end():match.end() + more.start()] if more else ""
        key = _national_key(match)
        out[key] = None if key in out else body
    return out


def _national_key(match):
    """``(state, district)`` of a national row (:data:`_NATIONAL_ROW`)."""
    return (match.group(1).upper(), 0 if match.group(2).upper() == "AL" else int(match.group(2)))


def national_unkeyed(text, keyed):
    """The districts a row of the national article names, with its PVI, in
    any of its tables, that :func:`national_rows` (*keyed*) did not find in
    their state's own section; every one of them where it keyed none.

    Rule 36: count what came back. The route reads each district in the
    section named for its state, so an article restructured - its states under
    a "Results" heading at level 3, a heading carrying a template - would key
    fewer districts or none, and every call the last read made would drop to
    "Awaiting result" on a refresh that merges itself (PR #224 review). Any
    district named and not keyed makes the article unread (rule 8)."""
    named = {_national_key(match) for match in _NATIONAL_ROW.finditer(text or "")
             if "shading pvi" in match.group(3).lower()}
    missing = [f"{s}-{d}" for s, d in sorted(named - set(keyed or ()))]
    return missing if keyed else missing or ["no district at all"]


def national_row(body):
    """What one district's row says: ``{"ayes", "name", "party", "words"}``.

    ``ayes`` counts the {{aye}} marks; ``name`` and ``party`` are the marked
    person's as the row writes them ("'''[[Jonathan Jackson (Illinois
    politician)|Jonathan Jackson]]''' (Democratic)"); ``words`` are the
    status cell's phrases: ``["re-elected"]``, ``["lost re-election"]``,
    ``["lost renomination"]``, ``["new member"]``, ``["hold", "Democratic"]``
    or ``["gain", "Republican"]``."""
    block = re.search(r"\{\{\s*plainlist\s*\}\}.*?(?:\{\{\s*endplainlist\s*\}\}|$)", body, re.S | re.I)
    status, people = ((body[:block.start()] + body[block.end():], block.group(0)) if block
                      else (body, body))
    found = _AYE_NAME.search(people)
    plain = _REF_TAG.sub(" ", status)
    plain = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", plain)
    plain = re.sub(r"\{\{[^{}]*\}\}", " ", plain)
    words = []
    for match in _NATIONAL_WORDS.finditer(plain):
        if match.group("re"):
            words.append(["re-elected"])
        elif match.group("lost"):
            words.append(["lost re-election" if "elect" in match.group("lost").lower()
                          else "lost renomination"])
        elif match.group("new"):
            words.append(["new member"])
        else:
            words.append([match.group("shift").lower(), match.group("party")])
    return {"ayes": len(_AYE.findall(people)),
            "name": clean_name(found.group(1)) if found else None,
            "party": found.group(2).strip() if found else None,
            "words": words}


def national_barred(state, rid, open_seat=False, listed=()):
    """Why no national call may be made in *rid*'s state, or None: a count
    by ranked choice, a seat won only by a majority (a general election
    runoff, Georgia's among them: both kyc/election_law.py's, by office), or an open primary's first round or a seat on a qualified list
    (Louisiana's): those wait for their page's counts. Nor D.C. or a
    territory: the call's credit speaks of "the state's page", which rule 75
    forbids of them (PR #220 review); none was called this way when it was
    written, and their pages wait for a count or a declaration."""
    from .normalize import TERRITORIES

    if state in TERRITORIES:
        return "not a state: the national call's credit speaks of the state's page"
    office = election_law.office_of(rid)[1]
    if election_law.ranked_choice(state, office):
        return "a ranked-choice count"
    if election_law.general_runoff(state, office):
        return "a seat won only by a majority"
    if open_seat or rid in listed:
        return "an open primary's round, or a seat on a qualified list"
    return None


def national_words_agree(record, is_incumbent, holder_party):
    """Why the row's own words do not agree with its mark, or None. At least
    one phrase is needed, and every one must agree: "Incumbent re-elected"
    only for the race's record incumbent; "Incumbent lost re-election",
    "lost renomination" and "New member elected" only for someone else; "<Party>
    hold" only where the marked person's party is the holder's, "<Party> gain"
    only where it is not - in both the party named the marked person's own.
    A word that cannot be checked (no holder on the record) agrees with
    nothing."""
    words = record.get("words") or []
    if not words:
        return "the row's own words say nothing of the result"
    theirs = party_key(record.get("party") or "")
    holder = party_key(holder_party or "") if holder_party else None
    for word in words:
        kind = word[0]
        if kind == "re-elected" and not is_incumbent:
            return "the row says the incumbent was re-elected, and marks someone else"
        if kind in ("lost re-election", "lost renomination", "new member") and is_incumbent:
            return f"the row says {kind}, and marks the incumbent"
        if kind in ("hold", "gain"):
            named = party_key(word[1])
            if not record.get("party") or named != theirs:
                return f"the row's \"{word[1]} {kind}\" is not the marked person's party"
            if holder is None:
                return f"the row's \"{word[1]} {kind}\" cannot be checked: no holder on the record"
            if (kind == "hold") != (named == holder):
                return f"the row's \"{word[1]} {kind}\" disagrees with the seat's holder's party"
    return None


def national_person(who, names, matched, rows, aliases, on_a_list, same):
    """``(ids, fits)``: the filings the national row's *who* is (rule 62's
    matching, or an evidenced ``overrides.RESULT_NAMES`` entry), and which of
    the page's *names* are that person - by those filings, else, where a
    state's list running the race names *who*, by the list's spelling.
    ``fits`` is None where neither a filing nor a list names them.

    One reading for the call (:func:`national_call`) and for the withdrawal of
    the last read's call, so the two ask the page about the same person: read
    by the row's spelling, a withdrawal said "the counts put Pat Stone first"
    of a row marking "James Stone", Pat Stone's filing "STONE, PAT JAMES", and
    the call was made again for him in the same read (PR #224 review)."""
    found, unclear = match_names([who], rows, aliases)
    ids = [] if who in unclear else list(found.get(who) or [])
    ids = ids or _exact_filing(who, rows)
    if ids:
        return ids, [n for n in names if set(matched.get(n) or ()) & set(ids)]
    if on_a_list(who):
        return ids, [n for n in names if n not in matched and same(n, who)]
    return ids, None


def national_call(record, outcome, matched, ambiguous, rows, aliases, on_a_list, same,
                  incumbent):
    """``(page name, None)`` for the November nominee the national row
    (:func:`national_row`) marks, or ``(None, why)``.

    The row marks exactly one person; that person is exactly one of the
    race's November nominees as this read has them (*outcome*), by a filing
    (rule 62's matching, or an evidenced ``overrides.RESULT_NAMES`` entry)
    or a state's list - never a name only the national row gives - with no
    look-alike beside them (rule 25); the row's party, where a filing gives a
    major party, is theirs; and the row's own words agree
    (:func:`national_words_agree`) with *incumbent*, the race's record
    incumbent (``{"bioguide", "fec", "party"}``)."""
    ayes = record.get("ayes") or 0
    if ayes != 1 or not record.get("name"):
        return None, ("the row marks nobody" if not ayes else
                      "the row marks more than one person")
    who = record["name"]
    nominees = [n for n, status in outcome.items() if status == NOMINEE]
    ids, fits = national_person(who, nominees, matched, rows, aliases, on_a_list, same)
    if fits is None:
        return None, f"no filing and no state's list in this race names {who!r}"
    look_alike = [n for n in nominees if n not in fits and _one_person(n, who)]
    if len(fits) != 1 or look_alike:
        return None, f"{who!r} is not one November nominee of the race, alone"
    fit = fits[0]
    theirs = set(matched.get(fit) or ids)
    filed = {party_key(r.get("party")) for r in rows if r["candidate_id"] in theirs}
    major = filed & {"democratic", "republican"}
    if major and record.get("party") and party_key(record["party"]) not in major:
        return None, f"the row's party for {who!r} is not their filing's"
    incumbent = incumbent or {}
    held_by = ({incumbent.get("bioguide")} | set(incumbent.get("fec") or ())) - {None}
    why = national_words_agree(record, bool(theirs & held_by), incumbent.get("party"))
    return (None, why) if why else (fit, None)


def _page_names_winner(boxes):
    """Whom a race's section names the November winner by its own hand: a
    November table's mark, or the infobox's declaration (``after_election``,
    a placeholder aside). Either is the table's or the infobox's route to
    decide (:func:`refuse_marks`, :func:`infobox_call`), whatever it
    concludes, and never the national summary's."""
    names = set()
    for title, rows in _canonical(boxes):
        clean = _clean_title(title)
        if clean == INFOBOX_TITLE:
            names.update(r["declared"] for r in rows
                         if r.get("declared") and not _PLACEHOLDER.match(r["declared"]))
        elif clean not in LIST_TITLES and _stage(clean) == "general":
            names.update(r["name"] for r in rows if r["won"])
    return names


def _page_counts(boxes):
    """``(infobox rows, any count, measured, shown)`` of a race's section:
    whether a November table or the infobox gives any count above zero, each
    November table that counts two people (``(rows, "votes")``), and the
    infobox where it counts two (``(rows, "popular")``)."""
    canon = _canonical(boxes)
    infobox = [r for title, rows in canon if _clean_title(title) == INFOBOX_TITLE for r in rows]
    tables = [rows for title, rows in canon
              if _clean_title(title) not in LIST_TITLES + (INFOBOX_TITLE,)
              and _stage(_clean_title(title)) == "general"]
    counts = any(_counted(rows) for rows in tables) or bool(_counted(infobox, "popular"))
    measured = [(rows, "votes") for rows in tables if len(_counted(rows)) >= 2]
    shown = [(infobox, "popular")] if len(_counted(infobox, "popular")) >= 2 else []
    return infobox, counts, measured, shown


def _count_leaders(boxes):
    """Whom a race's section's counts put first: each November table's that
    counts two people, and the infobox's where it counts two."""
    _infobox, _counts, measured, shown = _page_counts(boxes)
    leaders = set()
    for rows, field in measured + shown:
        counted = _counted(rows, field)
        top = max(counted.values())
        leaders.update(n for n, v in counted.items() if v == top)
    return leaders


def national_counts(boxes, name):
    """``(case, why)``: whether a race's section, which marks and declares
    nobody (:func:`_page_names_winner`), lets the national summary's mark on
    *name* stand (rule 63's national route, one test for the first read and
    every later one).

    A section with no count at all - no November table with a count above
    zero, no infobox count above zero - lets it stand: ``({"pageCounts":
    False}, None)``. A section with counts lets it stand only where they are
    a second source agreeing: every November table that counts two people,
    and the infobox where it counts two, put *name* first and nobody beside
    them; the infobox's share reporting, where it gives one, can be read and
    is at least REPORTING_FLOOR; and *name*'s lead is at least CLOSE_MARGIN
    of the count (each such table's every vote, else the infobox's) - the
    gates a call from the page itself meets (:func:`_call_stands`). Then
    ``case`` says so, with whom the counts put first as the page writes them,
    the lead and its share the gate measured, and the share reporting where
    the infobox gives one. Anything else is ``(None, why)``: a count for one
    person alone is no lead.

    Until 2026-11-11 a section with counts let a call stand only where the
    last read had already called it from the national summary, over a page
    with none: New Jersey's 2nd was called for Zack Mullock from the pages
    saved at 19:50 UTC on 2026-11-10, while by the refresh of about 22:00 its
    page counted him 137,999 to Jeff Van Drew's 130,631, marked nobody and
    marked the count ongoing, and the race, read for the first time that way,
    stayed "Awaiting result"."""
    infobox, counts, measured, shown = _page_counts(boxes)
    if not counts:
        return {"pageCounts": False}, None
    if not measured and not shown:
        return None, "the state's page gives a count for one person alone"
    others = sorted(n for n in _count_leaders(boxes) if not _one_person(n, name))
    if others:
        return None, f"the state's page's counts put {', '.join(others)} first"
    if any(r.get("reportingUnread") for r in infobox):
        return None, "the state's page's share reporting cannot be read"
    low = [r["reporting"] for r in infobox if r.get("reporting") is not None]
    if low and min(low) < REPORTING_FLOOR:
        return None, f"the state's page's counts stand at {min(low):g} reporting"
    case = None
    for rows, field in measured or shown:
        counted = _counted(rows, field)
        theirs = [n for n in counted if _one_person(n, name)]
        if len(theirs) != 1:
            return None, "the state's page's counts do not name them as one person"
        # A table's lines that name nobody ("Write-ins", scattering) are no
        # leader of their own, so a line that could out-count them is held
        # against the call: all such votes together, at least theirs, say
        # nothing of who is first (PR #224 review).
        unnamed = max([r.get("boxOnce") or 0 for r in rows] + [0]) - sum(counted.values())
        if field == "votes" and unnamed >= counted[theirs[0]]:
            return None, (f"the state's page counts {unnamed:,} votes on lines that name nobody, "
                          f"no fewer than their {counted[theirs[0]]:,}")
        close = _close(rows, theirs[0], field)
        if close:
            votes, share = close
            return None, (f"their lead on the state's page is {votes:,} votes ({100 * share:.2f} "
                          f"points), under {100 * CLOSE_MARGIN:g} points of the count")
        lead, base = _margin(rows, theirs[0], field)
        if case is None or lead / base < case["pageMargin"]:
            case = {"pageCounts": True, "pageLeader": theirs[0], "pageLead": lead,
                    "pageMargin": round(lead / base, 4),
                    "pageReporting": min(low) if low else None}
    return case, None


def _november_indexes(boxes):
    """Where *boxes* holds a November table."""
    return [i for i, (title, _rows) in enumerate(boxes)
            if _clean_title(title) not in LIST_TITLES + (INFOBOX_TITLE,)
            and _stage(_clean_title(title)) == "general"]


def infobox_call(boxes, vouched=None):
    """``(boxes, refused)``: the infobox route to a November winner (rule 63,
    the lead's decision of 2026-11-10, for the owner's "it seems we are
    missing some confirmed election results across the site").

    A week after the count 241 races read "Awaiting result" over a page whose
    infobox declared the winner (``after_election``, not ongoing) and whose
    counts led with them, because no November table marked anyone with the
    "winning candidate" template: Alabama's editors bold the winner's row,
    Texas's tables stand blank and only the infobox is filled. Where no
    November table marks anyone, the person the infobox declares is marked as
    the November table's winner - their row, the larger if they have several
    (a fusion table's "Total") - or, with no November table, on the infobox's
    own row; ``called`` says the mark is this route's. Nothing else decides
    it: :func:`refuse_marks` holds it to every gate a table's mark meets and
    to :func:`_call_stands`, and :func:`resolve_race` settles it as a mark
    (rule 12), the ranked-choice and majority gates with it.

    Declared, it must be one person on the November ballot as the page has
    it - one of the November table's rows, or with none one of the infobox's
    nominees - whom a filing, a state's list or an evidenced
    ``overrides.RESULT_NAMES`` entry names (*vouched*): a name only the
    infobox gives is refused, as :func:`refuse_marks` refuses one, and said.
    """
    infobox = [r for title, rows in boxes if _clean_title(title) == INFOBOX_TITLE for r in rows]
    declared = {r["declared"] for r in infobox
                if r.get("declared") and not _PLACEHOLDER.match(r["declared"])}
    if len(declared) != 1 or any(r.get("ongoing") for r in infobox):
        return boxes, []
    declared = declared.pop()
    november = _november_indexes(boxes)
    if any(r["won"] and not r["withdrawn"] for i in november for r in boxes[i][1]):
        return boxes, []                    # the table's own mark decides
    pool = ([r for i in november for r in boxes[i][1]
             if not r["withdrawn"] and not _names_nobody(r)] if november else infobox)
    fits = sorted({r["name"] for r in pool if _one_person(r["name"], declared)})
    if len(fits) != 1:
        return boxes, [{"name": declared,
                        "why": "the infobox declares a name that is not one person on the page's "
                               "November ballot"}]
    name = fits[0]
    if vouched is not None and not (vouched(name) or vouched(declared)):
        return boxes, [{"name": name, "why": "the infobox declares them, and no filing and no "
                                             "state's list in this race names them"}]
    out = [(title, list(rows)) for title, rows in boxes]
    if november:
        theirs = [(i, j) for i in november for j, r in enumerate(out[i][1])
                  if r["name"] == name and not r["withdrawn"]]
        i, j = max(theirs, key=lambda at: out[at[0]][1][at[1]].get("votes") or 0)
        out[i][1][j] = dict(out[i][1][j], won=True, called=CALLED_INFOBOX)
    else:
        for title, rows in out:
            if _clean_title(title) == INFOBOX_TITLE:
                rows[:] = [dict(r, called=CALLED_INFOBOX) if r["name"] == name else r
                           for r in rows]
    return out, []


def refuse_marks(boxes, entries=None, same=None, open_primary=False,
                 general_runoff=False, round_held=False):
    """``(boxes, [{"name", "why"}])``: *boxes* with every November mark taken
    off that does not stand on a count, and what was refused.

    The reader publishes without a person, and a mark is one editor's word in
    the minutes after a poll closes: on the night of 2026-11-04 South Carolina's
    infobox read "Peter Griffin" for a minute, and two Senate tables carried a
    mark over empty count columns. A refused mark concludes nothing: the race
    reads as before the count, and the read reports it (rule 63). This sits
    beside the gates of :func:`resolve_race` (two marks, ranked choice, a
    majority) and weakens none: what they refuse, they still refuse.

    *entries* is the state's certified list for this race, ``{"entries": [...],
    "complete": bool}``; *same(page name, list name)* whether they are one
    person.
    """
    same = same or _one_person
    infobox, november, rounds, crowned, left = [], [], [], set(), set()
    primary_tables = []
    for title, rows in _canonical(boxes):
        clean = _clean_title(title)
        if clean == INFOBOX_TITLE:
            infobox.extend(rows)
        elif clean in LIST_TITLES:
            if clean != ELIMINATED_LIST:
                left.update(r["name"] for r in rows)
        else:
            stage = _stage(clean)
            if stage == "general":
                november.append((clean, rows))
            elif stage == "runoff" and (open_primary or (general_runoff and _unpartisan_runoff(clean))):
                rounds.append((clean, rows))
            elif stage in ("primary", "runoff"):
                crowned.update(r["name"] for r in rows if r["won"] and not r["withdrawn"])
                primary_tables.append(rows)
    refused, off, gone = [], set(), set()
    ballot = [r for _title, rows in november for r in rows]
    marked = sorted({r["name"] for r in ballot if r["won"] and not r["withdrawn"]})
    # Marks the infobox's declaration put there (infobox_call): held to its
    # gates in every November table, whichever holds the mark.
    called = {r["name"] for r in ballot if r["won"] and r.get("called") == CALLED_INFOBOX}
    if not november:
        called = {r["name"] for r in infobox if r.get("called") == CALLED_INFOBOX}
        marked = sorted(called)

    def alone_on_ballot(name):
        # Anyone in a primary table the marked person is not in may be on the
        # ballot too: an unopposed nominee is often left unmarked.
        rivals = {r["name"] for rows in primary_tables if not any(r["name"] == name for r in rows)
                  for r in rows if not r["withdrawn"]}
        return _no_other_name(name, ballot, infobox, (crowned | rivals) - left, entries, same)

    def check_call(name):
        alone = alone_on_ballot(name)
        whys = [_call_stands(name, rows, infobox, alone) for _title, rows in november] or [
            _call_stands(name, [], infobox, alone)]
        why = next((w for w in whys if w), None)
        if why:
            refused.append({"name": name, "why": why, "calledBy": CALLED_INFOBOX})
            off.update(title for title, _rows in november)
            off.add(INFOBOX_TITLE)

    if open_primary:
        # The November table is an open primary's first round: the top two, or
        # one with a majority (_first_round_decided asks the second).
        if len(marked) == 2 and not _top_two(ballot, marked):
            why = "two marks that are not the table's two highest counts"
            refused += [{"name": name, "why": why} for name in marked]
            off.update(title for title, _rows in november)
        elif len(marked) == 1 and marked[0] in called:
            check_call(marked[0])
        elif len(marked) == 1 and _lead(ballot, marked[0]) != LEADS:
            refused.append({"name": marked[0], "why": "the table's own counts do not lead with them"})
            off.update(title for title, _rows in november)
    elif len(marked) > 1:
        refused += [{"name": name, "why": "two marks in the November tables"} for name in marked]
        off.update(title for title, _rows in november)
    elif marked and marked[0] in called:
        check_call(marked[0])
    elif marked:
        name = marked[0]
        alone = alone_on_ballot(name)
        for title, rows in november:
            if not any(r["name"] == name and r["won"] for r in rows):
                continue
            why = _mark_stands(name, rows, infobox, alone)
            if why:
                refused.append({"name": name, "why": why})
                off.add(title)
    if general_runoff and not open_primary:
        # Georgia's: a table between people on the November ballot (a party
        # runoff's loser never was, _settle_general) must follow from its count.
        on_it = {r["name"] for r in ballot if not r["withdrawn"]}
        for title, rows in rounds:
            pair = {r["name"] for r in rows if not r["withdrawn"]}
            if len(pair) >= 2 and pair <= on_it and not _runoff_stands(ballot, pair):
                why = ("a general runoff the November counts do not send them to: not the two "
                       "highest, or someone holds a majority")
                refused += [{"name": name, "why": why} for name in sorted(pair)]
                gone.add(title)
    if round_held:
        for title, rows in rounds:
            won = sorted({r["name"] for r in rows if r["won"] and not r["withdrawn"]})
            if title not in gone and len(won) == 1 and _lead(rows, won[0]) != LEADS:
                refused.append({"name": won[0], "why": "the December table's own counts do not "
                                                       "lead with them"})
                off.add(title)
    if off:
        boxes = _unmark(boxes, off)
    if gone:
        boxes = [(title, rows) for title, rows in boxes if _clean_title(title) not in gone]
    return boxes, refused


def _eliminated_on_this_line(boxes, name, general_runoff=False):
    """True where the page's own decided primary eliminated *name* and their
    November row names no other ballot line. A vandal who renames a row to a
    real filer's name passes the filing test; a person who lost a party's primary
    and stands on another line (New York's fusion lines, a sore loser's own
    party) does not fall here."""
    primaries, runoffs, november = {}, {}, []
    for title, rows in _canonical(boxes):
        clean = _clean_title(title)
        if clean == INFOBOX_TITLE or clean in LIST_TITLES:
            continue
        stage = _stage(clean)
        if stage == "primary" and not _COUNTY_CONVENTION.search(clean):
            primaries[clean] = rows
        elif stage == "runoff" and not (general_runoff and _unpartisan_runoff(clean)):
            runoffs[clean] = rows
        elif stage == "general":
            november.extend(r for r in rows if r["name"] == name)
    if name not in _losers(primaries, runoffs):
        return False
    lines = {(r.get("party") or "").strip().lower() for r in november} - {"", "total"}
    if not lines:
        return True
    for title, rows in list(primaries.items()) + list(runoffs.items()):
        for row in rows:
            if row["name"] != name:
                continue
            party = (row.get("party") or "").strip().lower()
            lost_on = {party} if party else {line for line in lines
                                             if line.split()[0] in title.lower()}
            if lines <= lost_on:
                return True
    return False


def _without_the_november_tables(boxes, names, open_primary=False, general_runoff=False):
    """*boxes* as if the page had no November table, and *names* nowhere: a
    table whose marked winner matches no filing and no list is a page nobody
    can vouch for tonight, and its other rows are no better. Struck from the
    table but left in place, a real nominee a vandal's edit renamed would read
    "withdrawn". The primaries, the infobox and the lists are what they were."""
    out = []
    for title, rows in boxes:
        clean = _clean_title(title)
        if clean not in LIST_TITLES and clean != INFOBOX_TITLE:
            stage = _stage(clean)
            if stage == "general":
                continue
            if stage == "runoff" and (open_primary or (general_runoff and _unpartisan_runoff(clean))):
                continue
        rows = [r for r in rows if r["name"] not in names]
        if rows:
            out.append((title, rows))
    return out


def _majority(rows, winners):
    """True when one table marks a winner holding a majority of every vote
    it counts.

    Of every vote, not of the rows that name someone: a table listing two
    candidates and two "TBD" slots, or dropping its write-ins, would make a
    first-choice leader on 49% a majority. The table's own total and its
    write-in lines count (``boxVotes``), withdrawn candidates' votes count,
    and a line with no count concludes nothing.
    """
    marked = [r for r in rows if r["won"] and not r["withdrawn"] and r["name"] in winners]
    votes = [r.get("votes") for r in rows]
    if len(marked) != 1 or any(v is None for v in votes):
        return False
    counted = [r["boxVotes"] for r in rows if "boxVotes" in r]
    if any(c is None for c in counted):
        return False
    base = max(counted + [sum(votes)])
    return bool(base) and 2 * marked[0]["votes"] > base


def _settle_open_primary(status, boxes, late=None):
    """An open primary's first round is the November election itself. The
    two its December general election settles go in *late*
    (:func:`resolve_race`)."""
    final = {r["name"]: r for title, rows in boxes if _clean_title(title) == OPEN_RUNOFF_TITLE
             for r in rows}
    first = {r["name"] for title, rows in boxes if _clean_title(title) == OPEN_PRIMARY_TITLE
             for r in rows}
    for name, current in list(status.items()):
        if name in final and not final[name]["withdrawn"]:
            status[name] = ELECTED if final[name]["won"] else DEFEATED
            if late is not None:
                late.add(name)
        elif current == NOMINEE:
            status[name] = ELECTED          # a majority on the first round
        elif current == ADVANCED:
            status[name] = RUNOFF
        elif current == ELIMINATED and name in first:
            status[name] = DEFEATED


OPEN_PRIMARY_TITLE = "Nonpartisan primary results"
OPEN_RUNOFF_TITLE = "Nonpartisan runoff results"


def _open_rounds(boxes, runoff_held=True):
    """An open-primary seat's tables, rewritten as its two rounds.

    The November box is titled like a general election ("2026 Louisiana's
    5th congressional district election") and is the first round; it becomes
    one ``OPEN_PRIMARY_TITLE`` table. Its marked winners count only when they
    are a result the rules allow: the top two, or one candidate holding a
    majority of the counted vote (Louisiana elects outright with a majority).
    Anything else - one winner with no vote count, three winners - is a page
    mid-edit, and its markers are dropped rather than read as a verdict.

    A runoff box becomes ``OPEN_RUNOFF_TITLE``, and is kept only once the
    runoff has been held and it marks a winner. A vote-less December box put
    up the morning after the first round would otherwise eliminate both
    people still running.

    Infobox, candidate-list and party-primary tables pass through untouched.
    """
    out, first, at = [], [], None
    for raw_title, rows in boxes:
        title = _clean_title(raw_title)
        if title == INFOBOX_TITLE or title in LIST_TITLES:
            out.append((raw_title, rows))
            continue
        stage = _stage(title)
        if stage == "general":
            if at is None:
                at = len(out)
                out.append(None)
            first.extend(rows)
        elif stage == "runoff":
            if runoff_held and any(r["won"] for r in rows):
                out.append((OPEN_RUNOFF_TITLE, rows))
        else:
            out.append((raw_title, rows))
    if at is not None:
        if not _first_round_decided(first):
            first = [dict(r, won=False) for r in first]
        out[at] = (OPEN_PRIMARY_TITLE, first)
    return out


def _first_round_decided(rows):
    """True when an open primary's marked winners are a complete result.

    One marked winner is elected only with a majority of every vote the
    table counts (:func:`_majority`: its total, a line naming no one, a
    withdrawn candidate's votes), never of the named rows alone, as in
    November everywhere else (rule 63): a leader on 46% of a table that
    names some of its candidates and counts the rest in its total would
    otherwise read "Elected" over a December 12 general election."""
    winners = {r["name"] for r in rows if r["won"] and not r["withdrawn"]}
    if len(winners) == 2:
        return True
    if len(winners) != 1:
        return False
    return _majority(rows, winners)


def _losers(primaries, runoffs):
    """Everyone the count put out: unmarked in a table that marked a winner."""
    out = set()
    later = {r["name"] for rows in runoffs.values() for r in rows}
    for title, rows in list(primaries.items()) + list(runoffs.items()):
        if not any(r["won"] for r in rows):
            continue
        is_runoff = title in runoffs
        for row in rows:
            if not row["won"] and (is_runoff or row["name"] not in later):
                out.add(row["name"])
    return out


def _resolve_tables(primaries, runoffs, generals, has_runoff):

    named = set()
    for rows in list(primaries.values()) + list(runoffs.values()):
        named.update(r["name"] for r in rows)
    withdrawn = {r["name"] for rows in list(primaries.values()) + list(runoffs.values())
                 for r in rows if r["withdrawn"]}

    status = {}
    if generals:
        ballot = {r["name"] for r in generals if not r["withdrawn"]}
        struck = {r["name"] for r in generals if r["withdrawn"]}
        won_final = _final_winners(primaries, runoffs, has_runoff)
        for name in named:
            if name in withdrawn or name in struck:
                status[name] = WITHDRAWN
            elif name in ballot:
                status[name] = NOMINEE
            elif name in won_final:
                # Won their party's nomination and is not on the November
                # ballot: they left the race. Calling that "eliminated" told
                # readers Graham Platner lost a primary he won by 40 points.
                status[name] = WITHDRAWN
            else:
                status[name] = ELIMINATED
        # Someone on the general ballot who skipped the primary (a
        # convention nominee, a party-switcher) is still a nominee - unless
        # the ballot itself marks them withdrawn.
        for name in ballot - named:
            status[name] = NOMINEE
        for name in struck - named:
            status[name] = WITHDRAWN
        return status

    runoff_names = set()
    for rows in runoffs.values():
        # A runoff table nobody has marked is a runoff the page has not
        # reported yet, not one everybody lost: reading it that way knocked
        # both runoff candidates out of a race the moment an editor posted the
        # empty box. They are still in it until a winner is marked.
        decided = any(r["won"] for r in rows)
        for row in rows:
            runoff_names.add(row["name"])
            if row["withdrawn"]:
                status[row["name"]] = WITHDRAWN
            elif not decided:
                status[row["name"]] = ADVANCED
            else:
                status[row["name"]] = NOMINEE if row["won"] else ELIMINATED

    for title, rows in primaries.items():
        party_runoff = any(_party_of(title) == _party_of(rt) for rt in runoffs)
        winners = [r for r in rows if r["won"] and not r["withdrawn"]]
        for row in rows:
            if row["name"] in runoff_names:
                continue
            if row["withdrawn"]:
                status[row["name"]] = WITHDRAWN
            elif not winners and not party_runoff:
                # A table with nobody marked as winning is a table the page
                # has not filled in - a candidate list, not a result. Reading
                # it as "everyone lost" turned an unreported primary into a
                # field of eliminated candidates.
                continue
            elif not row["won"]:
                status[row["name"]] = ELIMINATED
            elif party_runoff:
                status[row["name"]] = ELIMINATED   # marked, but absent from the runoff
            elif has_runoff and len(winners) > 1:
                status[row["name"]] = ADVANCED     # runoff not reported yet
            else:
                status[row["name"]] = NOMINEE
    return status


def _final_winners(primaries, runoffs, has_runoff):
    """People whose last contest on the page marked them as its winner.

    A first-round winner in a runoff state whose runoff the page does not
    show is left out: they may have lost a runoff nobody tabulated (TX-32's
    Ryan Binkley), and the absence cannot tell which.
    """
    out = set()
    in_runoff = {r["name"] for rows in runoffs.values() for r in rows}
    for rows in runoffs.values():
        out.update(r["name"] for r in rows if r["won"])
    for rows in primaries.values():
        winners = [r for r in rows if r["won"]]
        if has_runoff and len(winners) > 1:
            continue
        out.update(r["name"] for r in winners if r["name"] not in in_runoff)
    return out


def ballot_articles(boxes):
    """``{name: article title}`` for every ballot line that links one."""
    # Which link names the article, when one person's rows link more than
    # one title:
    # 0. a piped link, whose title an editor wrote apart from the text
    #    shown: NM-3's "[[Martin R. Zamora|Martin Zamora]]" over a bare
    #    "[[Martin Zamora]]", a redirect;
    # 1. a bare link titled as the spelling kept: CA-40's "[[Esther Kim
    #    Varet]]" over the box's "[[Esther Kim-Varet]]", a redirect;
    # 2. otherwise the first seen.
    articles, rank = {}, {}
    for (_title, raw), (_same, fixed) in zip(boxes, _canonical(boxes)):
        for before, row in zip(raw, fixed):
            if not row.get("article"):
                continue
            name, title = row["name"], row["article"]
            order = 0 if title != before["name"] else 1 if title == name else 2
            if name not in articles or order < rank[name]:
                articles[name], rank[name] = title, order
    return articles


def ballot_parties(boxes):
    """``{name: party key}`` as the page lists each person.

    The general-election table wins over a primary's, because that is where
    a party switch shows: Seth Bodnar is in no Montana primary table and on
    the November ballot as an independent, while a roster row called him a
    Democrat.
    """
    parties, general = {}, {}
    for raw_title, rows in _canonical(boxes):
        title = _clean_title(raw_title)
        stage = "general" if title == INFOBOX_TITLE else _stage(title)
        for row in rows:
            if not row.get("party"):
                continue
            key = party_key(row["party"])
            if stage == "general":
                general[row["name"]] = key
            else:
                parties.setdefault(row["name"], key)
    parties.update(general)
    return parties


def ballot_labels(boxes):
    """``{name: line}`` as the November ballot spells a minor-party line.

    :func:`ballot_parties` folds a label into a key for comparison, which is
    the wrong form to show: "speak the truth" is "Speak The Truth" on the
    page. Only lines that are not a major party's are kept, and only from the
    general-election table or the infobox - a primary row is not a November
    line.
    """
    out = {}
    for raw_title, rows in _canonical(boxes):
        title = _clean_title(raw_title)
        if title != INFOBOX_TITLE and _stage(title) != "general":
            continue
        for row in rows:
            label = re.sub(r"\s*\([^()]*\)\s*$", "", row.get("party") or "").strip()
            if label and party_key(label) not in BALLOT_LABELS:
                out.setdefault(row["name"], label)
    return out


# Ballot "parties" that are not a line a voter sees.
_NOT_A_LINE = ("", "none", "all", "write-in", "n/a", "nan")
_SMALL_WORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to"}
LINE_LABELS = {"democratic": "Democratic", "republican": "Republican",
               "libertarian": "Libertarian", "green": "Green",
               "independent": "Independent"}


def _line_title(key):
    words = key.split()
    return " ".join(w if i and w in _SMALL_WORDS else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


def ballot_line(name, party, key, label=None):
    """The November line to show beside a nominee, or ``None``.

    Jose Vega (NY-15) lost the Democratic primary and is on the ballot on the
    "Speak The Truth" line; the roster still calls him a Democrat, which put
    two Democratic nominees side by side on the page. The line is shown, the
    party is never overwritten. Nothing is returned when the line is the
    person's own party's, is no line at all ("none", a write-in), or is the
    person's own name - New York's independent petitions name a line after
    the candidate (Karen Ortiz, NY-12), which is an independent nomination,
    not a party.
    """
    key = str(key or "").strip().lower()
    if key in _NOT_A_LINE:
        return None
    words, own = set(_tokens(key)), _tokens(name or "")
    if len(own) >= 2 and own[-1] in words and words <= set(own):
        key, label = "independent", None
    if key == party_key(party):
        return None
    if label and party_key(label) == key:
        return label
    return LINE_LABELS.get(key) or _line_title(key)


def coverage(boxes, open_primary=False, runoff_held=True):
    """What the page has actually decided, for people it does not name.

    ``{"general": bool, "parties": [keys]}`` - whether a general-election
    table exists, and which parties' primaries (or a nonpartisan primary,
    keyed ``"all"``) have a marked winner. Someone the page never mentions is
    only out of the race when the page has decided the contest they were in:
    a Democrat is not eliminated because the Republican table is complete.
    """
    if open_primary:
        # Louisiana's November table is a nonpartisan primary, read by the
        # same rules resolve_race applies to it.
        boxes = _open_rounds(boxes, runoff_held)
    general, parties = False, set()
    for raw_title, rows in boxes:
        title = _clean_title(raw_title)
        if title == INFOBOX_TITLE or title in LIST_TITLES:
            continue          # names people; decides nothing about the rest
        stage = _stage(title)
        if stage == "general":
            general = True
        elif stage in ("primary", "runoff") and any(r["won"] for r in rows):
            parties.add(party_key(_party_of(title)))
    return {"general": general, "parties": sorted(parties)}


def _party_of(title):
    return title.lower().split(" primary")[0].split(" runoff")[0].strip()


_PARTY_KEYS = (
    ("democrat", "democratic"), ("dfl", "democratic"), ("farmer", "democratic"),
    ("republican", "republican"), ("libertarian", "libertarian"),
    ("green", "green"),
    ("nonpartisan", "all"), ("non-partisan", "all"), ("top-two", "all"),
    ("top two", "all"), ("top-four", "all"), ("top four", "all"),
    ("blanket", "all"), ("jungle", "all"), ("open", "all"), ("unified", "all"),
    ("independent", "independent"), ("unaffiliated", "independent"),
    ("no party", "independent"), ("nonpartisan", "independent"),
)

_FEC_PARTY_KEYS = {"DEM": "democratic", "DFL": "democratic", "REP": "republican",
                   "LIB": "libertarian", "GRE": "green", "GRN": "green",
                   "IND": "independent", "NON": "independent", "NNE": "independent",
                   "UNK": "independent", "NOP": "independent", "UN": "independent"}


def party_key(label):
    """One key for a party however a page, the FEC or the roster spells it."""
    text = str(label or "").strip()
    if text.upper() in _FEC_PARTY_KEYS:
        return _FEC_PARTY_KEYS[text.upper()]
    lowered = text.lower()
    if lowered in ("", "primary", "results"):
        return "all"
    for marker, key in _PARTY_KEYS:
        if marker in lowered:
            return key
    return lowered


# ----------------------------------------------------------------- matching

def _fold(text):
    normal = unicodedata.normalize("NFD", str(text or ""))
    return "".join(c for c in normal if unicodedata.category(c) != "Mn").lower()


_SUFFIX_TOKENS = {"jr", "sr", "ii", "iii", "iv", "v", "md", "phd", "esq"}
# Honorifics and credentials the FEC lets a filer type into the name field:
# "URIBE, CHARLES MR. JR.", "RAZACK, MD JD, NIZAM", "BAIRD, JAMES R DR.".
_TITLE_TOKENS = {"mr", "mrs", "ms", "miss", "dr", "hon", "honorable", "rev", "sen", "rep",
                 "md", "jd", "phd", "esq", "dds", "cpa", "ret", "usaf", "usmc",
                 "usn", "usa", "col", "capt", "maj", "lt", "sgt"}

# Formal name -> the short forms people campaign under. The Wikipedia ballot
# says "Nick Begich III"; the FEC files "BEGICH, NICHOLAS III", and "nick" is
# not a prefix of "nicholas". Only the common English pairs are listed, and
# the pairing is used one way: a filed name and a ballot name match when
# either is the other's nickname, never on a guess about an unlisted one.
NICKNAMES = {
    "abraham": ("abe",), "albert": ("al", "bert"), "alexander": ("alex", "al", "sandy", "xander"),
    "alexandra": ("alex", "lexy", "lexi", "sasha", "sandy"), "alexandria": ("alex", "lexi"),
    "alexis": ("lexi",), "alfred": ("al", "fred"), "andrew": ("andy", "drew"),
    "angela": ("angie",), "anthony": ("tony",), "arthur": ("art",), "augustus": ("gus",),
    "barbara": ("barb", "barbie"), "benjamin": ("ben", "benny", "benji"),
    "bernard": ("bernie", "berney", "bern"), "beverly": ("bev",), "bradley": ("brad",),
    "calvin": ("cal",), "cameron": ("cam",), "caroline": ("carrie",), "carolyn": ("carrie",),
    "catherine": ("cathy", "kate", "katie", "cat"), "charles": ("chuck", "charlie", "chas"),
    "charlotte": ("charlie", "lottie"), "christina": ("chris", "tina"),
    "christine": ("chris", "chrissy"), "christopher": ("chris", "kit"), "clifford": ("cliff",),
    "clinton": ("clint",), "cynthia": ("cindy",), "daniel": ("dan", "danny"),
    "danielle": ("dani",), "david": ("dave", "davey"), "deborah": ("debbie", "deb"),
    "debra": ("debbie", "deb"), "dennis": ("denny",), "dominic": ("dom",),
    "donald": ("don", "donnie"), "dorothy": ("dot", "dottie"), "douglas": ("doug",),
    "edmund": ("ed", "ned"), "edward": ("ed", "eddie", "ted", "ned"), "edwin": ("ed",),
    "eleanor": ("ellie", "nell"), "elinor": ("ellie",),
    "elizabeth": ("liz", "beth", "betsy", "eliza", "lisa", "libby", "betty"),
    "emanuel": ("manny",), "ernest": ("ernie",), "eugene": ("gene",), "ezekiel": ("zeke",),
    "frances": ("fran", "frankie"), "francis": ("frank",), "francisco": ("frank", "paco"),
    "franklin": ("frank",), "frederick": ("fred", "rick"), "gabriel": ("gabe",),
    "gabriela": ("gabby",), "gabriella": ("gabby",), "geoffrey": ("geoff", "jeff"),
    "gerald": ("jerry", "gerry"), "gerard": ("gerry",), "gilbert": ("gil",),
    "gregory": ("greg",), "gregorio": ("greg",), "harold": ("hal", "harry"),
    "harrison": ("harry",), "henry": ("hank", "harry"), "herbert": ("herb",),
    "howard": ("howie",), "irving": ("irv",), "isaac": ("ike",), "jacob": ("jake",),
    "jacqueline": ("jackie",), "james": ("jim", "jimmy", "jamie", "jay"), "janet": ("jan",),
    "janice": ("jan",), "jeffrey": ("jeff",), "jennifer": ("jen", "jenny", "jennie"),
    "jeremiah": ("jerry",), "jerome": ("jerry",), "jessica": ("jess", "jessie"),
    "joanne": ("jo",), "john": ("jack", "johnny", "jon"), "jonathan": ("jon", "jonny"),
    "joseph": ("joe", "joey"), "josephine": ("jo", "josie"), "joshua": ("josh",),
    "judith": ("judy",), "julius": ("jules",), "katherine": ("kathy", "kate", "katie", "kat"),
    "kathleen": ("kathy", "kate", "katie"), "kathryn": ("kathy", "kate", "katie"),
    "kenneth": ("ken", "kenny"), "kimberly": ("kim",), "lawrence": ("larry",),
    "leonard": ("len", "lenny", "leo"), "lester": ("les",), "louis": ("lou",),
    "louise": ("lou",), "lucille": ("lucy",), "madeline": ("maddie",), "malcolm": ("mal",),
    "manuel": ("manny",), "marcus": ("mark", "marc"), "margaret": ("peggy", "meg", "maggie", "marge"),
    "marjorie": ("margie",), "martha": ("marty",), "martin": ("marty",),
    "matthew": ("matt",), "maximilian": ("max",), "maxwell": ("max",), "melissa": ("mel", "missy"),
    "melvin": ("mel",), "michael": ("mike", "mikey", "mick"), "mitchell": ("mitch",),
    "montgomery": ("monty",), "nancy": ("nan",), "natalie": ("nat",), "nathan": ("nate",),
    "nathaniel": ("nate",), "nicholas": ("nick",), "nicole": ("nikki",), "norman": ("norm",),
    "oliver": ("ollie",), "pamela": ("pam",), "patricia": ("pat", "patty", "tricia", "trish"),
    "patrick": ("pat", "paddy"), "penelope": ("penny",), "peter": ("pete",),
    "philip": ("phil",), "phillip": ("phil",), "randall": ("randy",), "randolph": ("randy",),
    "raymond": ("ray",), "rebecca": ("becky", "becca"), "reginald": ("reggie",),
    "regina": ("gina",), "ricardo": ("rick",), "richard": ("rick", "dick", "rich", "richie", "ricky"),
    "robert": ("bob", "rob", "bobby", "robby", "robbie"), "roberta": ("bobbie",),
    "roderick": ("rod",), "rodney": ("rod",), "ronald": ("ron", "ronnie"),
    "rosemary": ("rosie",), "rudolph": ("rudy",), "russell": ("russ",),
    "salvatore": ("sal",), "samuel": ("sam", "sammy"), "sandra": ("sandy",),
    "sebastian": ("seb",), "sidney": ("sid",), "solomon": ("sol",), "stanley": ("stan",),
    "stephanie": ("steph",), "stephen": ("steve",), "steven": ("steve",),
    "susan": ("sue", "susie"), "suzanne": ("sue", "suzy", "suzie"), "tamara": ("tammy", "tamie"),
    "terrence": ("terry",),
    "terence": ("terry",), "theresa": ("terry", "tess"), "theodore": ("ted", "teddy"),
    "thaddeus": ("tad", "thad"), "thomas": ("tom", "tommy"), "timothy": ("tim",),
    "tobias": ("toby",), "valerie": ("val",), "vernon": ("vern",), "victor": ("vic",),
    "victoria": ("vicky", "tori"), "vincent": ("vince",), "virginia": ("ginny",),
    "wallace": ("wally",), "walter": ("walt",), "wesley": ("wes",),
    "william": ("bill", "will", "billy", "willie", "liam"), "woodrow": ("woody",),
    "zachary": ("zach", "zack"), "zachariah": ("zach",),
}
_FORMAL = {}
for _formal, _shorts in NICKNAMES.items():
    for _short in _shorts:
        _FORMAL.setdefault(_short, set()).add(_formal)


# Only after a one-letter prefix (D', O', L'): elsewhere an apostrophe
# still parts the word, as it always did, so TX-37's page "Ge'Neill Gary"
# still fits the filing's "GARY, GE'NELL" on "Ge", where joined the two
# given names disagreed and a primary loser lost her result.
_INNER_APOSTROPHE = re.compile(r"(?<=\b[a-z])['’](?=[a-z])")


def _tokens(name):
    """Folded name words, without suffixes, honorifics or quote marks.

    "Warren Kenneth Paxton Jr." must end in "paxton", not "jr", or the surname
    test fails for everyone the FEC files with a suffix. A quoted nickname -
    ``HENRY C. 'HANK'`` - stays as a word of its own, because it is the name
    the ballot uses.
    """
    text = _fold(name).replace(".", " ").replace('"', " ")
    # An apostrophe inside a word is part of the name: "D'ARRIGO, TONY C"
    # read as surname "arrigo" with a middle "d", which disagreed with the
    # filing's "c", and Florida's certified "Tony D'Arrigo" matched no one.
    text = _INNER_APOSTROPHE.sub("", text).replace("'", " ").replace("’", " ")
    text = text.replace("(", " ").replace(")", " ")     # "(RANDY)", "(J.D.)"
    words = [w for w in text.split() if w]
    while len(words) > 1 and words[-1] in _SUFFIX_TOKENS:
        words.pop()
    kept = [w for w in words if w not in _TITLE_TOKENS]
    return kept if len(kept) >= 2 else words


def _given_fits(ballot, filed):
    """Does one given-name word fit another - exactly, as a nickname, or as
    a prefix of at least two letters ("Dan" / "Daniel"; never "C" / "Chris")."""
    if ballot == filed:
        return True
    if filed in NICKNAMES.get(ballot, ()) or ballot in NICKNAMES.get(filed, ()):
        return True
    if _FORMAL.get(ballot, set()) & _FORMAL.get(filed, set()):
        return True      # "Bob" and "Rob" are both Robert
    if len(ballot) >= 2 and len(filed) >= 2:
        return filed.startswith(ballot) or ballot.startswith(filed)
    return False


def _middle_conflict(ballot, filed):
    """A middle initial on both sides that disagrees.

    Alaska's Senate page writes the senator "Dan S. Sullivan"; the FEC holds
    "SULLIVAN, DAN" and a different "SULLIVAN, DANIEL J". The J rules the
    second one out, which is what lets the first stand as the only fit.
    """
    # Only a bare initial on the ballot side counts: 'Ergin "Batman" Tek'
    # against "TEK, ERGIN AKA BATMAN" is not a conflict, and a quoted
    # nickname of two initials ('LaShonda "L.J." Holloway') is not a middle
    # name at all.
    if len(ballot) != 3 or len(filed) < 3 or len(ballot[1]) != 1 or len(ballot[0]) == 1:
        return False                      # "J.D. Ford" is two initials, not a middle
    return ballot[1][0] != filed[1][0]


def _same_person(a, b):
    """Two filed names that can only be one person registered twice.

    Identical after folding - "BAKER, AARON" twice, "CLEMMONS, MITCHELL" and
    "CLEMMONS, MITCHELL" - and nothing looser. "SULLIVAN, DAN" and "SULLIVAN,
    DANIEL J" look like one person and are not: Alaska's Senate race holds
    Senator Dan Sullivan and a different Daniel J Sullivan (rule 25), so a
    shorter name inside a longer one stays ambiguous.
    """
    return a == b


def _surname_forms(tokens):
    """``[(surname, given words)]`` with spaces and hyphens folded out of
    the surname: "Michael Black Wolf" is ``("blackwolf", ["michael"])`` as
    well as ``("wolf", ["michael", "black"])``."""
    forms = [(tokens[-1].replace("-", ""), tokens[:-1])]
    if len(tokens) >= 3:
        forms.append(((tokens[-2] + tokens[-1]).replace("-", ""), tokens[:-2]))
    return forms


def _folded_surname_fit(ballot, filed):
    """Does a given name fit once the surnames' spaces and hyphens are
    folded away? ``None`` when the folded surnames differ.

    Montana's page writes "Michael Black Wolf"; the FEC files "BLACKWOLF,
    MICHAEL JAMES". Read as two surnames, he was "Not on the 2026 primary
    ballot" beside the page's unmatched "Michael Black Wolf: eliminated".
    The letters of the surname must be the same, in order; only the gaps
    between them are ignored.
    """
    fit = None
    for surname, given in _surname_forms(ballot):
        for other, other_given in _surname_forms(filed):
            if surname != other or not given or not other_given:
                continue
            fit = bool(fit) or any(_given_fits(b, g) for b in given for g in other_given)
    return fit


def match_names(wiki_names, field_rows, aliases=None):
    """``{wiki_name: [candidate_ids]}`` where the filings that fit are one person.

    Exact folded surname plus a given name that fits, inside one race only. A
    Wikipedia name that fits two different people is left unmatched and
    reported, as is a filing that two Wikipedia names fit. Two filings under
    one identical name - a duplicate registration - both take the status,
    which is how the page shows it either way.

    *aliases* are ``(display name, candidate_id)`` pairs from the curated
    roster, tried first on an exact folded match. They cover the names no
    rule can: the FEC files someone under a legal name that shares nothing
    with the one they campaign under.
    """
    from .candidates import display_name

    matches, ambiguous = {}, []
    claimed, unsure = {}, set()
    known = {_fold(name): cid for name, cid in (aliases or []) if name and cid}
    # An alias is one more spelling of a person, matched by the same rules
    # as a filed name. The roster's "Nicolas LaLota", the snapshot's "Nick
    # LaLota" and a filing all point at one id, and several spellings that
    # agree are one fit, not an ambiguity.
    pool = [(row["candidate_id"], _tokens(display_name(row.get("name"))))
            for row in field_rows]
    pool += [(cid, _tokens(name)) for name, cid in (aliases or []) if name and cid]
    for wiki in wiki_names:
        w = _tokens(wiki)
        if len(w) < 2:
            continue
        exact = known.get(_fold(wiki))
        if exact and exact not in claimed:
            matches[wiki] = [exact]
            claimed[exact] = wiki
            continue
        fits = {}
        for cid, f in pool:
            if len(f) < 2:
                continue
            # The surname may not be the last token: the FEC files Ashley
            # Hinson as "ARENHOLZ, ASHLEY HINSON". Accept it anywhere in the
            # filed name, but then require the given name to match exactly
            # rather than loosely, so the looser rule buys no false matches.
            if f[-1] == w[-1]:
                given_ok = any(_given_fits(b, g) for b in w[:-1] for g in f[:-1])
                if given_ok and _middle_conflict(w, f):
                    given_ok = False
            elif w[-1] in f[1:]:
                given_ok = f[0] == w[0]
            else:
                given_ok = _folded_surname_fit(w, f)
                if given_ok is None:
                    continue
            if given_ok:
                fits.setdefault(cid, f)
        fits = list(fits.items())
        if len(fits) > 1 and all(_same_person(fits[0][1], other) for _, other in fits[1:]):
            fits = [(cid, fits[0][1]) for cid, _ in fits]   # one person, several ids
        elif len(fits) > 1:
            ambiguous.append(wiki)
            unsure.update(cid for cid, _ in fits)
            continue
        if not fits:
            continue
        ids = [cid for cid, _ in fits]
        holder = next((claimed[cid] for cid in ids if cid in claimed), None)
        if holder:
            ambiguous.append(wiki)
            ambiguous.append(holder)
            unsure.update(ids)
            unsure.update(matches.pop(holder, []))
            continue
        matches[wiki] = ids
        for cid in ids:
            claimed[cid] = wiki
    for wiki in set(ambiguous):
        matches.pop(wiki, None)
    match_names.unsure = sorted(unsure)
    return matches, sorted(set(ambiguous))


def _alias_given(alias, names):
    """Whether any of *names* - a page's, a list's - is the alias *alias*,
    letter for letter: the only way an ``overrides.RESULT_NAMES`` entry is
    ever applied (:func:`_exact_filing`, :func:`_claim_unmatched`,
    :func:`_ballot_name`, ``november_row_names``' ``recorded``).

    An alias a name only folds to or fits is not given: beside the page's
    "Kit Swán", "Kit R. Swan", "KIT SWAN", "Kitty Swan" or "Kit Swan Jr." the
    entry "Kit Swan" settles nobody, and a refusal's remedy typed a letter
    off the row's own spelling leaves the row refused. Called "given" there
    (PR #241, until its fourth read), such an entry was no longer reported
    stale though it no longer applied - invisible, and quietly doing
    nothing."""
    return alias in names


# --------------------------------------------------------------------- build

def _qualified_race(listed, rows, aliases, source):
    """A race's entry from a state's list of qualified candidates.

    The names are matched to filings as a results page's are. Anyone on the
    list is QUALIFIED, or WITHDRAWN where the list marks a withdrawal; the
    ballot's party is kept as a page's is. The list is the whole ballot, so
    the contest is decided (``decided.general``) and a filer it does not
    name is not on it.
    """
    status = {q["name"]: WITHDRAWN if q["withdrew"] else QUALIFIED for q in listed}
    parties = {q["name"]: party_key(q["party"]) for q in listed}
    matched, ambiguous = match_names(list(status), rows, aliases)
    by_id, party = {}, {}
    for name, cids in matched.items():
        for cid in cids:
            by_id[cid] = status[name]
            party[cid] = parties[name]
    return {
        "page": source,
        "source": "qualified",
        "status": by_id,
        "party": party,
        "label": {}, "article": {}, "about": {}, "site": {},
        "unsure": match_names.unsure,
        "unmatched": {n: s for n, s in sorted(status.items())
                      if n not in matched and n not in ambiguous},
        "ambiguous": ambiguous,
        "decided": {"general": True, "parties": ["all"]},
    }


def _office_race(listed, first, second, rows, aliases, rounds):
    """A race's entry from the office's own results (kyc/la_results.py).

    *first* is the first round's verdict and *second* the December round's,
    or None (:func:`kyc.la_results.judge`), each ``{list name: status}``;
    the names are the office's qualified list's, matched to filings exactly
    as :func:`_qualified_race` matches them (``match_names``,
    ``overrides.RESULT_NAMES`` through the aliases). The list's withdrawals
    stay WITHDRAWN, and a filer neither names is not on the ballot
    (``decided.general``). *rounds* is the ``office`` record the page
    credits: which rounds decided it, whether the office marks them official,
    and when they were read.
    """
    status = {q["name"]: WITHDRAWN for q in listed if q.get("withdrew")}
    status.update(first)
    late = set(second or ())
    status.update(second or {})
    parties = {q["name"]: party_key(q["party"]) for q in listed}
    matched, ambiguous = match_names(list(status), rows, aliases)
    unsure = match_names.unsure
    by_id, party = {}, {}
    for name, cids in matched.items():
        for cid in cids:
            by_id[cid] = status[name]
            party[cid] = parties[name]
    race = {
        "page": rounds.get("source") or "",
        "source": OFFICE,
        "status": by_id,
        "party": party,
        "label": {}, "article": {}, "about": {}, "site": {},
        "unsure": unsure,
        "unmatched": {n: s for n, s in sorted(status.items())
                      if n not in matched and n not in ambiguous},
        "ambiguous": ambiguous,
        "decided": {"general": True, "parties": ["all"]},
        "office": rounds,
    }
    late_ids = sorted(cid for name in late for cid in matched.get(name, ())
                      if by_id.get(cid) in (ELECTED, DEFEATED))
    if late_ids:
        race["decidedIn"] = {"date": rounds["rounds"][-1], "open": True, "ids": late_ids}
    return race


def _decided_people(race):
    """``{status: (ids, names)}`` of who a race's entry elects or sends to a
    runoff: its filings' ids, and the names that matched none."""
    out = {}
    for st in (ELECTED, RUNOFF):
        out[st] = ({cid for cid, s in (race.get("status") or {}).items() if s == st},
                   sorted(n for n, s in (race.get("unmatched") or {}).items() if s == st))
    return out


def _same_result(page, office, names_of=None):
    """Whether a page's result and the office's elect, and send to a runoff,
    the same people: the same filings, and names with no filing that are one
    person (:func:`_one_person`).

    A name the page gives that fits no filing is still the person of a
    filing the office's result holds where it is that filing's list name
    (*names_of*, ``{candidate id: list name}``) as a page writes it
    (:func:`_one_person`, which reads a quoted nickname; an evidenced
    ``RESULT_NAMES`` alias already fits the page's name to the filing): a
    page writing a runoff's "Bubba Moore", whom the matcher does not fit to
    MOORE, PATRICIA, agrees with the office's Patricia "Bubba" Moore."""
    a, b = _decided_people(page), _decided_people(office)
    names_of = names_of or {}

    def stands_for(name, cid):
        listed = names_of.get(cid)
        return bool(listed) and _one_person(name, listed)

    for st in (ELECTED, RUNOFF):
        page_ids, page_names = set(a[st][0]), list(a[st][1])
        office_ids, office_names = set(b[st][0]), list(b[st][1])
        for cid in sorted(office_ids - page_ids):
            fits = [n for n in page_names if stands_for(n, cid)]
            if len(fits) == 1:
                page_ids.add(cid)
                page_names.remove(fits[0])
        if page_ids != office_ids or len(page_names) != len(office_names):
            return False
        if not all(any(_one_person(x, y) for y in office_names) for x in page_names):
            return False
    return True


def _says(race):
    """A race's result in words, for a log line and validate."""
    people = _decided_people(race)
    parts = []
    for st in (ELECTED, RUNOFF):
        ids, others = people[st]
        if ids or others:
            parts.append(f"{st} " + ", ".join(sorted(ids) + others))
    return "; ".join(parts) or "nobody decided"


def _against_ranking(page, ranking, names_of):
    """Why a page's decided people are not what the office's counts rank, or
    None: a page's winner must lead them, its runoff's two be their two
    highest. *ranking* is :func:`kyc.la_results.ranking`'s, *names_of*
    ``{candidate id: list name}``; a page name no list name fits, or a
    filing the list does not hold among the counted, is someone the office's
    results do not rank."""
    if not ranking:
        return None
    people = _decided_people(page)

    def list_names(status):
        ids, names = people[status]
        out = set()
        for cid in ids:
            if names_of.get(cid) not in {n for n, _v in ranking}:
                return None
            out.add(names_of[cid])
        for name in names:
            fits = [n for n, _v in ranking if _one_person(name, n)]
            if len(fits) != 1:
                return None
            out.add(fits[0])
        return out

    elected, runoff = list_names(ELECTED), list_names(RUNOFF)
    counts = [v for _n, v in ranking]
    lead = ", ".join(f"{n} {v:,}" for n, v in ranking[:3])
    if elected is None or runoff is None:
        return f"the page names someone the office's counts do not (they lead {lead})"
    leaders = {n for n, v in ranking if v == counts[0]}
    top_two = {n for n, v in ranking if len(counts) > 1 and v >= counts[1]}
    if elected and (runoff or len(elected) != 1 or not elected <= leaders):
        return (f"the page elects {', '.join(sorted(elected))}; the office's counts lead "
                f"{lead}")
    if runoff and (len(runoff) != 2 or not runoff <= top_two):
        return (f"the page sends {', '.join(sorted(runoff))} to the runoff; the office's "
                f"counts lead {lead}")
    return None


# A held line's clause about a page's call that waits (``pageHeld``), and the
# words a December wait says where the seat has no held line of its own.
_PAGE_CALL = "; the page's call ("
_NO_DECEMBER_YET = "the office has posted no December count for the seat yet"


def _held_without_the_call(item, line):
    """A seat's held line without its clause about the page's call: the
    reason the ``pageHeld`` record keeps apart (``why``, None where the seat
    was held for the page's call alone), else, for a record written before
    it was kept, the line up to the clause."""
    if "why" in item:
        return item["why"]
    base = str(line or "").split(_PAGE_CALL)[0]
    return None if base in ("", _NO_DECEMBER_YET) else base


def _kept_facts(facts, since):
    """A round's record as the last read held it, said to be kept and from
    which read (``keptFrom``: the day of the read that wrote it, through any
    number of reads that kept it)."""
    if not isinstance(facts, dict):
        return facts
    return dict(facts, keptFrom=facts.get("keptFrom") or since)


def _december_call_waits(rid, page, entry, december, listed, names_of, meta, log):
    """Whether a page's call of a seat's December round, once it is held,
    waits for the office's (rule 64), and so is no disagreement: the office's
    first round sent two to December, its December count is not posted or a
    gate holds it, and the page elects one of the two, whom the office's
    December counts, where posted, lead. The office's runoff stands
    meanwhile: called against it, the seat went back to the qualified list,
    its ten first-round candidates "qualified" again, on the night the page
    marked December's winner first. A page winner the December counts do not
    lead is still a disagreement."""
    from . import la_results

    page_people, office_people = _decided_people(page), _decided_people(entry)
    ids, names = page_people[ELECTED]
    two_ids, two_names = office_people[RUNOFF]
    if (page_people[RUNOFF] != (set(), []) or len(ids) + len(names) != 1
            or len(two_ids) + len(two_names) != 2 or office_people[ELECTED] != (set(), [])):
        return False
    two = {names_of.get(cid) for cid in two_ids} | set(two_names)
    if ids:
        winner = names_of.get(next(iter(ids))) if next(iter(ids)) in two_ids else None
    else:
        fits = [n for n in two if n and _one_person(names[0], n)]
        winner = fits[0] if len(fits) == 1 else None
    if not winner:
        return False
    ranking = la_results.ranking(december, listed or []) if december else None
    if ranking and winner not in {n for n, v in ranking if v == ranking[0][1]}:
        return False
    meta.setdefault("pageHeld", {})[rid] = {"page": page.get("page"), "pageSays": _says(page),
                                            "why": meta["held"].get(rid)}
    said = meta["held"].get(rid) or _NO_DECEMBER_YET
    meta["held"][rid] = f"{said}{_PAGE_CALL}{_says(page)}) waits for the office's"
    log(f"    [warn] {rid}: {page.get('page')!r} says {_says(page)}; it waits for the "
        "Secretary of State's December count, and the runoff stands")
    return True


def _first_round_verdict(rid, first_day, meta, prev_meta):
    """The office's first-round verdict for a seat, ``{list name: status}``:
    this read's record of the round where it holds one, else the last
    read's (a read that wrote none - unread, no list - keeps it), else
    None."""
    for record in (meta.get("races") or {}, prev_meta.get("races") or {}):
        found = ((record.get(rid) or {}).get(first_day) or {}).get("verdict")
        if isinstance(found, dict) and found:
            return found
    return None


def _page_behind_december(page, entry, first_verdict, second_day, rows, aliases, names_of):
    """Whether a page that disagrees with the office's December result marks
    no December result at all (rule 64): the office's entry was decided
    in its December round, and the page's only call is the first round's
    runoff, of exactly the two the office's first round sent to December -
    the page as it stood before December 12, or with an unmarked December
    box an editor prepared. Such a page lags; it does not contradict the
    office, which is shown as it is beside a page that makes no call. Read
    as a disagreement, a refresh on the night of the count, between the
    office's posting and an editor's mark, put LA-5 back on the qualified
    list, its eight first-round losers "qualified" again. A page that marks a
    December winner, or whose runoff is not the office's two, still
    disagrees."""
    if not (second_day and second_day in ((entry.get("office") or {}).get("rounds") or ())):
        return False
    if not isinstance(first_verdict, dict) or \
            sorted(s for s in first_verdict.values() if s == RUNOFF) != [RUNOFF, RUNOFF]:
        return False
    status = dict(first_verdict)
    matched, ambiguous = match_names(list(status), rows, aliases)
    if any(status.get(n) == RUNOFF for n in ambiguous):
        return False
    near = {"status": {cid: status[n] for n, cids in matched.items() for cid in cids},
            "unmatched": {n: s for n, s in status.items()
                          if n not in matched and n not in ambiguous}}
    # The page's call is the first round's very result: its two in the
    # runoff, nobody elected (a December mark is a call, and is asked as one).
    return _same_result(page, near, names_of)


def _page_beside_a_held_round(rid, page, held_round, listed, names_of, rows, aliases,
                              races, calls, meta, log):
    """A page that decides a seat whose first round a gate of the office's
    held (rule 64). The office's files were read whole, so its counts still
    speak: a page whose winner they do not lead, or whose runoff is not
    their two highest, disagrees with them, and neither is shown. Where the
    close margin alone held the office's result, the page's call of it waits
    for the office's official results too, agreeing or not: half a point is
    a count's to settle, never an editor's (rule 63's ``CLOSE_MARGIN``)."""
    from . import la_results

    race, would = held_round
    if would is not None:
        near = _office_race(listed, would, None, rows, aliases, {"rounds": []})
        if _same_result(page, near, names_of):
            races.pop(rid, None)
            calls.pop(rid, None)
            meta.setdefault("pageHeld", {})[rid] = {"page": page.get("page"),
                                                    "pageSays": _says(page),
                                                    "why": meta["held"].get(rid)}
            meta["held"][rid] = (f"{meta['held'].get(rid)}{_PAGE_CALL}"
                                 f"{_says(page)}) waits for them too")
            log(f"    [warn] {rid}: {page.get('page')!r} says {_says(page)}, which the "
                "Secretary of State holds for its close margin: it waits for the official "
                "results")
            return
        why = f"once official, the office's counts would give {_says(near)}"
    else:
        why = _against_ranking(page, la_results.ranking(race, listed), names_of)
        if why is None:
            return
    meta["disagree"][rid] = {"page": page.get("page"), "pageSays": _says(page),
                             "officeSays": f"nothing yet ({meta['held'].get(rid)}); {why}"}
    races.pop(rid, None)
    calls.pop(rid, None)
    log(f"    [warn] {rid}: {page.get('page')!r} says {_says(page)}; the Secretary of State's "
        f"counts do not ({why}): neither is shown")


def _keep_last_hold(rid, page, prev_meta, why, races, calls, meta, log):
    """A page that decides a seat for which this read of the office's results
    concludes nothing (rule 8: the office unread, a round's file older than
    the last read's, no qualified list to check the names against, a December
    round held, a first round a gate holds where the hold stood on December's
    verdict), where the last read set the page's call aside - its counts
    contradicting it (``disagree``), or its close margin holding it until the
    official results (``pageHeld``). The call stays set aside, as that read
    set it aside, and the record is kept with the day of the read it is kept
    from (``keptFrom``), so validate names it again: one failed request made
    the call the office's counts contradicted go live, credited to Wikipedia,
    with no warning (the last verifier of PR #265). A read that itself
    decides - the office's result, or its counts beside a held round - never
    comes here; nor does a page that no longer decides the seat."""
    for kind in ("disagree", "pageHeld"):
        item = (prev_meta.get(kind) or {}).get(rid)
        if item:
            break
    else:
        return
    since = item.get("keptFrom") or prev_meta.get("read")
    kept = dict(item, page=page.get("page"), pageSays=_says(page), keptFrom=since)
    kept.pop("pageSilentOn", None)      # the page makes the call again
    races.pop(rid, None)
    calls.pop(rid, None)
    base = why or "no read of the office's results was made this run"
    if kind == "pageHeld":
        # The seat's own reason, apart from the page's call: this read's, or
        # with no read made the last read's (its line, rebuilt without the
        # clause before any seat is asked) - and beside it the reason the
        # read that held the call found (the close margin), which a later
        # read's own reason no longer said (the reader of the fix that keeps
        # a hold).
        line, seat = _held_line_beside(item, why or meta["held"].get(rid), since,
                                       prev_meta.get("held") or {}, rid)
        kept["why"], kept["seatWhy"] = line, seat
        meta["held"][rid] = (f"{line or base}{_PAGE_CALL}{_says(page)}) waits for the office's "
                             f"official results, as the read of {since} found")
    else:
        meta["held"].setdefault(rid, base)
        if kept.get("pageSays") == kept.get("officeSays"):
            kept["pageAgrees"] = True
        else:
            kept.pop("pageAgrees", None)
    meta.setdefault(kind, {})[rid] = kept
    log(f"    [warn] {rid}: {page.get('page')!r} says {_says(page)}; this read of the Secretary "
        f"of State's results concludes nothing for the seat ({base}), and the read of {since} "
        + ("found its counts say otherwise: neither is shown" if kind == "disagree" else
           "held the page's call for the official results: it still waits"))


def _seat_reason(item, prev_held, rid):
    """The reason a ``pageHeld`` record's seat was held when the read that
    held the page's call found it (the close margin), apart from the call:
    kept as ``seatWhy`` once the hold is kept, else the record's own ``why``,
    else, for a record written before either was kept, its held line up to
    the clause."""
    if "seatWhy" in item:
        return item["seatWhy"]
    return _held_without_the_call(item, prev_held.get(rid))


def _held_line_beside(item, this, since, prev_held, rid):
    """A kept ``pageHeld`` seat's held line without the page's call - this
    read's reason, and beside it the seat's own as the read that held the
    call found it - and that seat's reason: ``(line, seat)``."""
    seat = _seat_reason(item, prev_held, rid)
    if seat and this and seat not in this:
        return f"{this}; as the read of {since} found, {seat}", seat
    return this or seat, seat


def _carry_silent_hold(rid, prev_meta, why, today, meta, log):
    """A seat whose page makes no call this run, for which this read of the
    office's results concludes nothing, where the last read set the page's
    call aside (``disagree``, ``pageHeld``). Nothing is shown that the page
    no longer says, but the hold is carried, from the read that found it
    (``keptFrom``) and marked as made while the page is silent
    (``pageSilentOn``): dropped, a page silent for one run (its fetch failed
    with the office's) and calling again on a run whose office read
    concluded nothing let the call the office's counts contradicted go live,
    credited to Wikipedia, with no warning (the verifier of the fix that
    keeps a hold). It clears only on a read that decides the seat."""
    for kind in ("disagree", "pageHeld"):
        item = (prev_meta.get(kind) or {}).get(rid)
        if item:
            break
    else:
        return
    since = item.get("keptFrom") or prev_meta.get("read")
    kept = dict(item, keptFrom=since, pageSilentOn=item.get("pageSilentOn") or today.isoformat())
    kept.pop("pageAgrees", None)
    if kind == "pageHeld":
        line, seat = _held_line_beside(item, why or meta["held"].get(rid), since,
                                       prev_meta.get("held") or {}, rid)
        kept["why"], kept["seatWhy"] = line, seat
        if line:
            meta["held"][rid] = line
        else:
            meta["held"].pop(rid, None)
    meta.setdefault(kind, {})[rid] = kept
    log(f"    [note] {rid}: the page makes no call of the seat now; the read of {since} set its "
        f"call ({item.get('pageSays')}) aside, and it stays set aside until a read of the "
        "Secretary of State's results decides the seat")


def apply_office_results(races, calls, office, listed, by_race, aliases, previous, today,
                         log=print):
    """Lay Louisiana's own results over its open-primary House seats (rule 64).

    *office* is :func:`kyc.la_results.fetch`'s read, ``{"unread": why}`` where
    it failed, or None where none was attempted; *listed* this run's qualified
    lists. Each seat's race is the office's result where every gate of
    :func:`kyc.la_results.judge` passes, ahead of the page; where a gate
    fails, the read fails, or the list was not read to check the names
    against, it concludes nothing (rule 8) and the seat keeps what it had -
    the last office result read for it, else the page's or the list's, as
    before. Where the page also decides the seat and elects or sends to the
    runoff someone else, two sources disagree and neither is shown: the seat
    goes back to the qualified list, and validate says so.

    Returns the cache's ``officeResults`` record, or None where no seat is
    an office's to read.
    """
    from . import la_results
    from .overrides import OPEN_PRIMARY_SEATS

    fixed = OPEN_PRIMARY_SEATS.get(("LA", "H", CYCLE))
    prev_races = (previous or {}).get("races") or {}
    prev_meta = (previous or {}).get("officeResults") or {}
    # A seat the last read set aside - the page's call against the office's
    # counts, or waiting for them - is asked again even with no list read:
    # a read that concludes nothing must not let that call go live (rule 8).
    rids = sorted({rid for rid in listed if rid.startswith("H-LA-")}
                  | {rid for rid, race in prev_races.items() if race.get("source") == OFFICE}
                  | set(prev_meta.get("disagree") or {}) | set(prev_meta.get("pageHeld") or {}))
    if not fixed or (not rids and not office):
        return None
    first_day, second_day = fixed["primary"], fixed.get("runoff")
    office = office or {}
    unread = office.get("unread")
    elections = office.get("elections") or {}
    meta = {"source": la_results.SOURCE, "page": la_results.PAGE, "read": office.get("read"),
            "elections": {day: {k: e.get(k) for k in ("id", "official", "written", "version",
                                                      "urls")}
                          for day, e in sorted(elections.items())},
            "races": {}, "held": {}, "kept": [], "disagree": {}}
    if unread:
        meta["unread"] = unread
    tried = bool(office)
    if not tried and prev_meta:
        # Nothing read this run (no request made): the last read's record stands.
        meta = dict(prev_meta, carried=True)
        meta["held"] = dict(prev_meta.get("held") or {})
        meta["kept"], meta["disagree"] = [], {}
        meta.pop("pageHeld", None)         # each seat's is carried below, or not at all
        meta.pop("pageBehind", None)       # each seat's is asked again below
        # So is its held line's clause about the page's call: the line goes
        # back to the seat's own reason, or goes where it had none, and the
        # clause is said again only where the page still makes the call. Kept
        # whole, it said "the page's call (...) waits" of a page that had
        # stopped making it (the reader of the fix that keeps a hold).
        for rid, item in sorted((prev_meta.get("pageHeld") or {}).items()):
            base = _held_without_the_call(item, meta["held"].get(rid))
            if base:
                meta["held"][rid] = base
            else:
                meta["held"].pop(rid, None)
    elif unread and prev_meta:
        meta = dict(prev_meta, carried=True, unread=unread, unreadOn=today.isoformat())
        meta["held"], meta["kept"], meta["disagree"] = {}, [], {}
        meta.pop("pageHeld", None)
        meta.pop("pageBehind", None)

    # A file written before the one the last read relied on concludes
    # nothing for its round (rule 8): the three files are fetched one by one,
    # and a cached copy of one beside a fresh other would pair old counts
    # with a new official flag. The newer read's record stays the baseline.
    prev_elections = prev_meta.get("elections") or {}
    stale = {}
    if tried and not unread:
        for day in sorted(elections):
            last = prev_elections.get(day) or {}
            why = la_results.older(elections[day].get("written"), last.get("written"),
                                   "races file's WriteTime") or \
                la_results.older(elections[day].get("version"), last.get("version"),
                                 "votes file's VersionDateTime")
            if why:
                stale[day] = why
                meta["elections"][day] = dict(last, staleRead={
                    "written": elections[day].get("written"),
                    "version": elections[day].get("version"), "on": today.isoformat()})
                log(f"    [warn] the Secretary of State's {day} results conclude nothing: {why}")
    # An election the last read listed and this one does not - December's, or
    # the first round's once a later dates file drops it - is no sign it was
    # never held: its record stays the baseline a later file is compared
    # with (rule 8).
    for day in (first_day, second_day):
        if tried and not unread and day and day not in elections and day in prev_elections:
            meta["elections"][day] = dict(prev_elections[day], unlistedOn=today.isoformat())

    def facts(race, verdict, why):
        return {"officeId": race["officeId"], "title": race["title"],
                "reporting": race["reporting"], "canHaveRunoff": race["canHaveRunoff"],
                "total": sum(c["votes"] for c in race["choices"]),
                "choices": [{"name": c["desc"], "votes": c["votes"], "outcome": c["outcome"]}
                            for c in race["choices"]],
                "verdict": verdict, "why": why}

    for rid in rids:
        n = int(rid.split("-")[2])
        entry, why = None, None
        held_round = None      # (race, verdict once official) of a first round a gate held
        december_round = None  # the December race a gate held, its first round a runoff
        had_december = False   # the last read had the office's December verdict for the seat
        first_verdict_held = False  # a gate holds a first round the last read had a verdict of
        if not tried:
            pass
        elif unread:
            why = f"the office's results could not be read: {unread}"
        elif rid not in listed:
            why = "the qualified list was not read this run, so no name can be checked against it"
        elif first_day not in elections:
            # Never "yet" of an election the last read had: it was held.
            why = (None if first_day > today.isoformat() else
                   f"the office lists no results for {first_day}, where its last read had them"
                   if first_day in prev_elections else
                   f"the office lists no results for {first_day} yet")
        elif first_day in stale:
            why = f"{first_day}: {stale[first_day]}"
        elif n not in (elections[first_day].get("races") or {}):
            why = f"the office's {first_day} results hold no race for district {n}"
        else:
            r1 = elections[first_day]["races"][n]
            official = bool(elections[first_day].get("official"))
            v1, why = la_results.judge(r1, listed[rid], official, CLOSE_MARGIN)
            record = {first_day: facts(r1, v1, why)}
            prev_first = ((prev_meta.get("races") or {}).get(rid) or {}).get(first_day)
            if v1 is None:
                # What the counts would give once the office marks them
                # official: a verdict only where the close margin alone held it.
                held_round = (r1, None if official else
                              la_results.judge(r1, listed[rid], True, CLOSE_MARGIN)[0])
                if isinstance(prev_first, dict) and prev_first.get("verdict"):
                    # The last read's first round held a verdict, and this
                    # read's file has gone back to partial counts (or a gate
                    # holds it): the record the hold or the kept result stands
                    # on stays the record, this read's counts beside it, and
                    # a hold that stood on it stands (rule 8). Asked of the
                    # partial counts, a page call the full count had
                    # contradicted went live wherever they led it (the
                    # verifier of the fix that keeps a hold).
                    first_verdict_held = True
                    record[first_day] = dict(
                        _kept_facts(prev_first, prev_meta.get("read")),
                        heldRead=dict(facts(r1, None, why), on=today.isoformat()))
            v2, written, decided_by = None, elections[first_day].get("written"), [first_day]
            later = elections.get(second_day) if second_day else None
            r2 = ((later or {}).get("races") or {}).get(n)
            prev = prev_races.get(rid) or {}
            prev_december = ((prev_meta.get("races") or {}).get(rid) or {}).get(second_day) \
                if second_day else None
            had_december = bool(second_day) and bool(
                (prev.get("source") == OFFICE and prev.get("decidedIn"))
                or (prev_december or {}).get("verdict"))
            if v1 and r2 is None and had_december and RUNOFF in v1.values():
                # The last read had December's result - shown, or set aside
                # beside a page that named someone else, its record kept; a
                # dates file that lists no December election, or a December
                # file with no race for the seat, is no sign the runoff was
                # never held (rule 8).
                why2 = (f"the office lists no results for {second_day}, where its last read "
                        "had them" if later is None else
                        f"the office's {second_day} results hold no race for district {n}, "
                        "where its last read had one")
                meta["held"][rid] = f"{second_day}: {why2}"
                log(f"    [warn] {rid}: the Secretary of State's {second_day} results conclude "
                    f"nothing ({why2}); the last read stands")
                if prev_december:
                    record[second_day] = _kept_facts(prev_december, prev_meta.get("read"))
                v1, why = None, f"{second_day}: {why2}"
            elif v1 and r2 is not None:
                if RUNOFF not in v1.values():
                    why2 = "a December race for a seat its first round decided"
                elif second_day in stale:
                    why2 = stale[second_day]
                else:
                    v2, why2 = la_results.judge(r2, listed[rid], bool(later.get("official")),
                                                CLOSE_MARGIN, before=v1)
                if second_day not in stale:
                    record[second_day] = facts(r2, v2, why2)
                elif prev_december:
                    # An older file's counts are not kept as this read's.
                    record[second_day] = _kept_facts(prev_december, prev_meta.get("read"))
                if v2:
                    official, written = bool(later.get("official")), later.get("written")
                    decided_by.append(second_day)
                else:
                    meta["held"][rid] = f"{second_day}: {why2}"
                    log(f"    [warn] {rid}: the Secretary of State's {second_day} results "
                        f"conclude nothing ({why2}); the first round stands")
                    if RUNOFF in v1.values() and second_day not in stale:
                        december_round = r2
                    if had_december:
                        # Keep the last read, which the December round decided:
                        # its result where it was shown, and where a page that
                        # named someone else set it aside (``disagree``,
                        # ``pageHeld``), that too. Its December record has the
                        # verdict the hold stands on; a file gone back to
                        # partial counts, or an older one, made a contradicted
                        # call a runoff the page's call merely waited on.
                        v1 = None
                        why = f"{second_day}: {why2}"
                        if prev_december and second_day not in stale:
                            # The record the kept result stands on stays the
                            # record; this read's counts are kept beside it.
                            record[second_day] = dict(
                                _kept_facts(prev_december, prev_meta.get("read")),
                                heldRead=dict(facts(r2, v2, why2), on=today.isoformat()))
            meta["races"][rid] = record
            if v1:
                entry = _office_race(listed[rid], v1, v2, by_race.get(rid, []),
                                     (aliases or {}).get(rid), {
                                         "source": la_results.credit(official),
                                         "rounds": decided_by, "official": official,
                                         "read": today.isoformat(), "written": written,
                                         "url": la_results.PAGE})
        if entry is None:
            if why:
                meta["held"].setdefault(rid, why)
                log(f"    [warn] {rid}: the Secretary of State's results conclude nothing: {why}")
            prev = prev_races.get(rid)
            if prev and prev.get("source") == OFFICE:
                entry = prev
                meta["kept"].append(rid)
                log(f"    [warn] {rid}: kept the Secretary of State's result read on "
                    f"{(prev.get('office') or {}).get('read')}")
        page = races.get(rid)
        names_of = {}
        if rid in listed:
            found, _ambiguous = match_names([q["name"] for q in listed[rid]],
                                            by_race.get(rid, []), (aliases or {}).get(rid))
            names_of = {cid: name for name, cids in found.items() for cid in cids}
        page_decides = bool(page) and page.get("source") != OFFICE and any(
            ids or names for ids, names in _decided_people(page).values())
        if entry is None:
            # A first round a gate holds says nothing of December: where the
            # last read had December's verdict and set the page's call aside
            # beside it, that hold stands. Asked of the first round's counts
            # alone, a December winner they led went live over the December
            # count that had contradicted the call.
            # So does a first round gone back to partial counts where the
            # last read's full count had a verdict.
            set_aside = (had_december or first_verdict_held) and any(
                rid in (prev_meta.get(kind) or {}) for kind in ("disagree", "pageHeld"))
            if held_round is not None and page_decides and not set_aside:
                _page_beside_a_held_round(rid, page, held_round, listed[rid], names_of,
                                          by_race.get(rid, []), (aliases or {}).get(rid),
                                          races, calls, meta, log)
            elif page_decides:
                _keep_last_hold(rid, page, prev_meta, why, races, calls, meta, log)
            else:
                # The page makes no call: nothing to set aside this run, and
                # nothing decided either - the hold is carried (rule 8).
                _carry_silent_hold(rid, prev_meta, why, today, meta, log)
            continue
        if page_decides and not _same_result(page, entry, names_of) and _page_behind_december(
                page, entry, _first_round_verdict(rid, first_day, meta, prev_meta), second_day,
                by_race.get(rid, []), (aliases or {}).get(rid), names_of):
            # The page has not yet caught up with December: it says nothing
            # of the round the office decided, and the office's result is
            # shown as beside a silent page, with a note (rule 64).
            meta.setdefault("pageBehind", {})[rid] = {"page": page.get("page"),
                                                      "pageSays": _says(page),
                                                      "officeSays": _says(entry)}
            log(f"    [note] {rid}: {page.get('page')!r} still says {_says(page)}, the first "
                f"round's runoff; the Secretary of State's {second_day} results say "
                f"{_says(entry)}, which is shown")
        elif page_decides and not _same_result(page, entry, names_of) and not (
                second_day and second_day < today.isoformat() and _december_call_waits(
                    rid, page, entry, december_round, listed.get(rid), names_of, meta, log)):
            meta["disagree"][rid] = {"page": page.get("page"), "pageSays": _says(page),
                                     "officeSays": _says(entry)}
            races.pop(rid, None)
            calls.pop(rid, None)
            log(f"    [warn] {rid}: {page.get('page')!r} says {_says(page)}; the Secretary of "
                f"State's results say {_says(entry)}: neither is shown")
            continue
        races[rid] = entry
        calls[rid] = CALLED_OFFICE
    # A round this read wrote no record of for a seat - no list to check its
    # names against, a round's file older than the last read's, the first
    # round dropped from the dates file or holding no race for the district,
    # a December the read never reached behind a first round a gate held -
    # keeps the last read's record (rule 8), said to be kept and from which
    # read. Dropped, the next read no longer knew the office had counted
    # December, and said of a seat whose page it had contradicted that "the
    # office has posted no December count for the seat yet" (the reader of
    # the fix that keeps a hold).
    # (Where the office was unread or no read was made, the whole record is
    # the last read's already, under its ``read`` day and ``carried``.)
    if meta.get("races") is not prev_meta.get("races"):
        since = prev_meta.get("read")
        for rid, record in sorted((prev_meta.get("races") or {}).items()):
            mine = meta["races"].setdefault(rid, {})
            for day, found in sorted((record or {}).items()):
                if day not in mine:
                    mine[day] = _kept_facts(found, since)
    meta["kept"] = sorted(meta.get("kept") or [])
    return meta


_NO_PARTY = ("nonpartisan", "undeclared", "unaffiliated", "no party affiliation", "no party",
             "by petition", "independent")


def certified_party_key(label):
    """The party key of a certified list's party label. "Nonpartisan" is a
    person with no party, not an all-party primary (:func:`party_key`'s
    reading of a table title). A list that prints no party at all - American
    Samoa's, for an election held without parties - says nothing about one,
    and ``None`` is returned: read as "Independent", it would have relabelled
    a Democratic filer."""
    text = str(label or "").strip().lower()
    if not text:
        return None
    return "independent" if text in _NO_PARTY else party_key(label)


def list_party_words(label):
    """A certified list's party label in the words the site uses beside a
    name: "Democratic" for Alaska's "Democrat" and Colorado's "Democratic
    Party", "Libertarian" for Florida's "Libertarian Party of Florida"; a
    party of another name, or no party ("Unaffiliated", "No Party
    Affiliation"), as the list prints it; "" for none printed."""
    text = str(label or "").strip()
    key = certified_party_key(text)
    if key is None:
        return ""
    if key in LINE_LABELS and key != "independent" and not _names_a_party(text, key):
        return LINE_LABELS[key]
    return text


def _cased(name):
    """A name a list prints in capitals, as a name is written: "ALEX
    MCMENEMY" -> "Alex McMenemy", "D'ARRIGO" -> "D'Arrigo". Any other name
    as printed."""
    if not name.isupper():
        return name

    def word(w):
        if w.strip(".,") in ("II", "III", "IV"):
            return w
        out =re.sub(r"[A-Za-z]+", lambda m: m.group(0)[:1] + m.group(0)[1:].lower(), w)
        return re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), out)
    return " ".join(word(w) for w in name.split())


def _names_a_party(label, key):
    """True when a list's party label is a party's own name that the key
    alone would lose: Florida's "Independent Party of Florida" is a party,
    not the absence of one."""
    text = str(label or "").strip()
    if not text or key is None:
        return False
    return key not in BALLOT_LABELS or (key == "independent" and text.lower() not in _NO_PARTY)


def _certified_ids(name, rows, aliases):
    """The filing ids a certified list's name is, by the rules a results
    page's name is matched by (rule 62): the matcher; an evidenced alias in
    ``overrides.RESULT_NAMES``; or the filing's own words in any order (a
    bracketed nickname aside), unique among every filer in the race."""
    found, _ambiguous = match_names([name], rows, aliases)
    if found.get(name):
        return found[name]
    return _exact_filing(name, rows)


def _exact_filing(name, rows):
    """The filing *name* is by an exact signal (rule 62), or []: an evidenced
    alias in ``overrides.RESULT_NAMES``, or the filing's own words in any
    order, unique among every filer in the race."""
    from . import overrides
    from .candidates import display_name

    ids = {row["candidate_id"] for row in rows}
    alias = [cid for cid, (alias_name, _why) in overrides.RESULT_NAMES.items()
             if cid in ids and alias_name == name]
    if len(alias) == 1:
        return alias
    words = _words(name)
    same = {row["candidate_id"] for row in rows
            if len(words) >= 2 and words in _word_forms(display_name(row.get("name")))}
    return sorted(same) if len(same) == 1 else []


def _one_person(a, b):
    """Two spellings, a page's and a list's, that are one person: the same
    words, a spelling the page itself would fold together, or a letter-apart
    surname under the same given names."""
    if _words(a) == _words(b) or _same_spelling(a, b):
        return True
    x, y = _tokens(a), _tokens(b)
    return len(x) >= 2 and x[:-1] == y[:-1] and _near(x[-1], y[-1])


def certify_race(race, spec, rows, aliases=None, ranked_choice=False, no_primary=False):
    """Lay a state's certified list over a race's results (rule 77).

    *race* is the results page's entry, or ``None`` for a seat no page
    decided (American Samoa holds no primary). *spec* is one state's list
    (kyc/certified.py) and its entries for this race under ``"entries"``.

    - Someone the list prints is on the November ballot (NOMINEE) whatever
      the page said - "withdrawn" included: Alaska promoted Eric Hafner and
      Jim McDermott when four top-four finishers withdrew, and the page's
      reading of that had them out. After the count a result stands.
    - Someone the list marks withdrawn, or as having lost the primary, is
      that, unless a result already says so.
    - A write-in and a Florida candidate unopposed in November are named but
      not printed: their status is left as the page has it.
    - Where the list is the whole ballot (``complete``), a filer the page
      put on the November ballot and the list does not name is not on it
      (UNLISTED), unless a name on the list that matched no filing may be
      theirs; and a page name on its November ballot that the list does
      not name is not counted on it.

    - After the count, everyone else the list prints lost to the page's
      marked winner, or to the two in its runoff. Where the count is by
      *ranked_choice* (Maine, Alaska), a winner the page marked in November
      tables that leave out anyone the list prints is no result: the seat
      is read as before the count.

    Every status the list set is recorded under ``certifiedIds``, so the
    page credits the list for it and not the results page.
    """
    from .certified import BALLOT, LOST_PRIMARY, UNOPPOSED, WITHDRAWN as LIST_WITHDREW, WRITE_IN

    race = race or {"page": None, "source": "certified", "status": {}, "party": {},
                    "label": {}, "article": {}, "about": {}, "site": {}, "unsure": [],
                    "unmatched": {}, "ambiguous": [], "decided": {"general": False,
                                                                  "parties": []}}
    status = race.setdefault("status", {})
    party = race.setdefault("party", {})
    label = race.setdefault("label", {})
    unmatched = race.setdefault("unmatched", {})
    if isinstance(unmatched, list):
        unmatched = race["unmatched"] = {}
    complete = bool(spec.get("complete"))
    names = race.setdefault("names", {})
    other_party = race.setdefault("unmatchedParty", {})
    changed, named, loose, unprinted, printed_ids = {}, set(), [], [], set()
    for item in spec["entries"]:
        name, kind = item["name"], item["kind"]
        cids = _certified_ids(name, rows, aliases)
        named.update(cids)
        key = certified_party_key(item.get("party"))
        if kind in (WRITE_IN, UNOPPOSED):
            # Named, not printed. A matched one keeps the page's status and
            # is never "not on the state's certified list" (apply_cache);
            # an unmatched one may still be a page nominee's other spelling.
            if cids:
                race.setdefault("certifiedUnprinted", {}).update(
                    {cid: kind for cid in cids})
            else:
                unprinted.append(name)
            continue
        # The page's own spelling of someone the list names gives way to
        # the list's: one person, one status - but not to capitals: Texas
        # prints "ALEX MCMENEMY", and the page's "Alex McMenemy" is his name.
        spelled_so = [n for n in unmatched if _one_person(n, name)]
        popped = [n for n in spelled_so if cids or n != name]
        # What the page's November count said of that spelling stands: the
        # list says who was printed, never who won. Spelled as the list spells
        # them too, or a winner with no filing read "nominee" under a name the
        # page and the list agree on.
        counted = {unmatched[n] for n in spelled_so if unmatched[n] in (ELECTED, DEFEATED, RUNOFF)}
        counted = counted.pop() if len(counted) == 1 else None
        for page_name in popped:
            unmatched.pop(page_name)
            other_party.pop(page_name, None)
        if not cids:
            loose.append(dict(item, name=popped[0] if popped and name.isupper()
                              else _cased(name), counted=counted))
            continue
        for cid in cids:
            # The state's spelling, whatever the entry says of them: Florida
            # lists "Yen Bailey" as having lost the primary, the FEC "BAILEY,
            # HUY-YEN CAM", and the page's own spelling was popped above.
            race.setdefault("listNames", {})[cid] = name          # as printed
            if not name.isupper():
                names[cid] = name
            if kind == BALLOT:
                # Printed beside a name with no profile, in the site's words
                # for the five parties and the list's for any other:
                # Colorado's "Unaffiliated", not "Independent". A list that
                # prints no party (American Samoa's) gives none, and the
                # filing's is not put in its place.
                race.setdefault("listParty", {})[cid] = list_party_words(item.get("party"))
            now = status.get(cid)
            if kind == BALLOT:
                printed_ids.add(cid)
                new = now if now in (ELECTED, DEFEATED, RUNOFF) else (counted or NOMINEE)
                if key:
                    party[cid] = key
                    if _names_a_party(item.get("party"), key):
                        label[cid] = item["party"]
            elif kind == LIST_WITHDREW:
                new = now if now in (ELIMINATED, WITHDRAWN, ELECTED, DEFEATED) else WITHDRAWN
            elif kind == LOST_PRIMARY:
                new = now if now in (ELIMINATED, WITHDRAWN) else ELIMINATED
            else:
                continue
            # A seat with no primary (overrides.NO_PRIMARY_SEATS): the
            # page's "nominee" there is no primary's word, so the list is
            # what puts everyone it prints on the ballot (rule 77).
            if new != now or (no_primary and kind == BALLOT and new == NOMINEE):
                status[cid] = new
                changed[cid] = new
    # Names the list holds that match no filing: on the race by name, in the
    # list's spelling, with the list's party.
    for item in loose:
        if item["kind"] == BALLOT:
            unmatched[item["name"]] = item.get("counted") or NOMINEE
            if item.get("party"):
                other_party[item["name"]] = list_party_words(item["party"])
        elif item["kind"] == LIST_WITHDREW:
            unmatched.setdefault(item["name"], WITHDRAWN)
        elif item["kind"] == LOST_PRIMARY:
            unmatched.setdefault(item["name"], ELIMINATED)
    # After the count: the page has marked the seat's winner, or the two in
    # its general runoff (resolve_race does neither before the day after
    # Election Day). Everyone else the list prints was on that ballot and
    # lost it, whether or not the page's November table names them - those
    # tables are copied from the major parties' primaries. Left "nominee",
    # Colorado's, Florida's, Iowa's, Nebraska's and Texas's minor-party and
    # unaffiliated candidates read "Awaiting result: the results this site
    # last read had not marked a winner" under a race badged "Won by" (the
    # November rehearsal of 2026-11-01).
    counts = list(status.values()) + list(unmatched.values())
    uncounted = ([cid for cid in sorted(printed_ids) if status.get(cid) == NOMINEE] +
                 [i["name"] for i in loose
                  if i["kind"] == BALLOT and unmatched.get(i["name"]) == NOMINEE])
    if ranked_choice and ELECTED in counts and uncounted:
        # The review of PR #168: Alaska's at-large table of 2026-11-01 names
        # two of the four the list prints. A mark on Begich there, read as a
        # majority, made Eric Hafner and Jim McDermott "defeated" by a count
        # that never named them. Nobody's November status stands.
        withdrew = {cid for i in spec["entries"] if i["kind"] == LIST_WITHDREW
                    for cid in _certified_ids(i["name"], rows, aliases)}
        for cid, now in list(status.items()):
            if now not in (ELECTED, DEFEATED):
                continue
            status[cid] = WITHDRAWN if cid in withdrew else NOMINEE
            if cid in printed_ids or cid in withdrew:
                changed[cid] = status[cid]
            else:
                changed.pop(cid, None)
        for page_name, now in list(unmatched.items()):
            if now in (ELECTED, DEFEATED):
                unmatched[page_name] = NOMINEE
    elif ELECTED in counts or RUNOFF in counts:
        for cid in sorted(printed_ids):
            if status.get(cid) == NOMINEE:
                status[cid] = DEFEATED
                changed[cid] = DEFEATED
        for item in loose:
            if item["kind"] == BALLOT and unmatched.get(item["name"]) == NOMINEE:
                unmatched[item["name"]] = DEFEATED
    if complete:
        printed = [i["name"] for i in spec["entries"] if i["kind"] == BALLOT]
        loose_printed = [i["name"] for i in loose if i["kind"] == BALLOT] + unprinted
        held = []
        for cid, now in list(status.items()):
            # A loss in November is no more than a place on its ballot: one
            # the whole list does not print was never on it, whatever the
            # page's November table holds (FL-6's Michael Gist, in the table
            # with no count, read "Lost the November election" once the
            # infobox route called the race, 2026-11-10).
            if cid in named or now not in (NOMINEE, ADVANCED, QUALIFIED, DEFEATED):
                continue
            row = next((r for r in rows if r["candidate_id"] == cid), None)
            mine = _row_name(row)
            if mine and any(_one_person(mine, n) or _maybe_named(
                    {"name": mine}, {"unmatched": {n: NOMINEE}}) for n in loose_printed):
                held.append(cid)          # the list may name them another way
                continue
            status[cid] = UNLISTED
            changed[cid] = UNLISTED
        for page_name, now in list(unmatched.items()):
            if now in NOVEMBER and not any(_one_person(page_name, n)
                                           for n in printed + unprinted):
                unmatched[page_name] = UNLISTED
        race["certifiedHeld"] = sorted(held)
        decided = race.setdefault("decided", {"general": False, "parties": []})
        decided["general"] = True
    race["certifiedIds"] = dict(sorted(changed.items()))
    race["certified"] = {k: spec[k] for k in ("source", "url", "fetched", "complete")
                         if k in spec}
    if spec.get("carried"):
        race["certified"]["carried"] = True
    return race


# ------------------------------------------------------------------ one race

class RacePeople:
    """The people one race's result is read against, as its caller knows them.

    ``rows`` are their filings, each with a ``candidate_id`` and a ``name``
    (for Congress, the FEC's); ``aliases`` the names a roster ties to those
    filings (``[(name, id)]``, and an evidenced ``overrides.RESULT_NAMES``
    entry on an id); ``printed`` the state's certified list for the race
    (``{"entries", "complete"}``, rule 77); ``qualified`` a state's list of
    those qualified for it (Louisiana's, rule 64), which has the same standing
    and holds people with no filing. Every test :func:`read_race` makes of
    whether a page's name is someone on the ballot asks this object, so
    nothing the reading decides rests on a closure of its caller's.
    """

    def __init__(self, rows, aliases=None, printed=None, qualified=()):
        self.rows = rows
        self.aliases = aliases
        self.printed = printed
        self.qualified = qualified or ()

    @property
    def complete(self):
        """Whether the state's certified list for the race is the whole ballot."""
        return bool((self.printed or {}).get("complete"))

    def entries(self):
        """The state's certified list's entries for the race, as read."""
        return (self.printed or {}).get("entries", ())

    def _printed_on(self):
        from .certified import LOST_PRIMARY, WITHDRAWN as LIST_WITHDREW
        for e in self.entries():
            if e["kind"] not in (LOST_PRIMARY, LIST_WITHDREW):
                yield e

    def same(self, page, listed_name):
        """Whether the page's name and a list's are one person: the names
        themselves, or the same filing behind both."""
        return _one_person(page, listed_name) or bool(
            set(_certified_ids(page, self.rows, self.aliases)) &
            set(_certified_ids(listed_name, self.rows, self.aliases)))

    def on_a_list(self, name):
        """Whether a state's list running this race names them: its
        certified list, or Louisiana's qualified one (rule 64), which
        has the same standing and holds people with no FEC filing."""
        return any(self.same(name, e["name"]) for e in self._printed_on()) or any(
            self.same(name, q["name"]) for q in self.qualified if not q.get("withdrew"))

    def vouched(self, name):
        """A filing (rule 62's matching, or an evidenced RESULT_NAMES
        entry) or a state's list running this race names them."""
        found, unclear = match_names([name], self.rows, self.aliases)
        return bool((found.get(name) and name not in unclear)
                    or _exact_filing(name, self.rows) or self.on_a_list(name))

    def untied(self):
        """The names the state's lists print that no filing holds, each with
        its party: one may be a nominee of that party under a legal name the
        matcher cannot tie to them."""
        named = [(e["name"], e.get("party")) for e in self._printed_on()] + [
            (q["name"], q.get("party")) for q in self.qualified if not q.get("withdrew")]
        return [(n, p) for n, p in named if not _certified_ids(n, self.rows, self.aliases)]

    def listed_names(self):
        """Every name the state's lists give for the race, printed or not."""
        return {e["name"] for e in self.entries()} | {q["name"] for q in self.qualified}


class RaceLaw:
    """How one race is decided: what its calendar and the law that elects the
    office say (``kyc/election_law.py``, keyed on the state and the office,
    never the state alone: Maine counts its races for Congress by ranked
    choice and elects its governor by plurality).

    *open_primary*: the seat's first round is an open primary (Louisiana's
    House seats), *runoff* that round's own second round's day, and
    *runoff_held* whether it has passed; *general_runoff* the day of the
    general election runoff the law holds where nobody has a majority, and
    *general_runoff_held* whether it has passed; *ranked_choice* whether the
    November count is by ranked choice.
    """

    def __init__(self, open_primary=False, runoff=None, runoff_held=False,
                 general_runoff=None, general_runoff_held=False, ranked_choice=False,
                 majority=False):
        self.open_primary = bool(open_primary)
        self.runoff = runoff or None
        self.runoff_held = bool(runoff_held)
        self.general_runoff = general_runoff or None
        self.general_runoff_held = bool(general_runoff_held)
        self.ranked_choice = bool(ranked_choice)
        # A majority that elects with no runoff behind it (Vermont's
        # governor; kyc/election_law.py's MAJORITY_OR_LEGISLATURE).
        self.majority = bool(majority)

    def kinds(self):
        """The keywords :func:`resolve_race` reads."""
        return dict(has_runoff=bool(self.runoff), open_primary=self.open_primary,
                    runoff_held=self.runoff_held, general_runoff=bool(self.general_runoff),
                    general_runoff_held=self.general_runoff_held,
                    ranked_choice=self.ranked_choice, majority=self.majority)

    @property
    def late_round(self):
        """The day of the round after November that decides a race late: an
        open primary's own second round, else the general election runoff."""
        return self.runoff if self.open_primary else (self.general_runoff or "")


def race_law(state, office, slot, today):
    """The :class:`RaceLaw` of the race for *office* in *state*, whose seat's
    calendar is *slot*, read on *today*."""
    from . import election_law

    runoff = (slot or {}).get("runoff")
    general = election_law.general_runoff(state, office)
    return RaceLaw(open_primary=open_primary(state, office), runoff=runoff,
                   runoff_held=bool(runoff) and runoff < today.isoformat(),
                   general_runoff=general[0] if general else None,
                   general_runoff_held=general_runoff_held(state, today, office),
                   ranked_choice=election_law.ranked_choice(state, office),
                   majority=election_law.elected_by(state, office)
                   == election_law.MAJORITY_OR_LEGISLATURE)


class NationalRoute:
    """The national summary's route to a call for one race (rule 63): the
    summary's rows as this read keyed them (``index``, None where it was not
    read), the read's address and revision (``meta``), the race's record in
    the last read (``previous``), the frozen record's incumbent of the race
    (``incumbent``) and the race's key in the index (``key``: state and
    district)."""

    def __init__(self, index, meta, previous=None, incumbent=None, key=None):
        self.index = index
        self.meta = meta or {}
        self.previous = previous or {}
        self.incumbent = incumbent
        self.key = key


def read_race(rid, title, section, people, law, today, log=print, national=None):
    """Read one race's result from *section*, its part of the page *title*.

    *people* is the :class:`RacePeople` of the race, *law* its
    :class:`RaceLaw`, *national* its :class:`NationalRoute` where the
    national summary may call it (None where it may not). Everything the
    reading concludes is in what it returns, nothing in its caller:

    ``{"race": the race's record or None (the page settled nothing),
    "call": how its winner, if any, was called, "refusedMarks",
    "refusedNames", "refusedRows", "unsettledRows", "renamedRows",
    "staleAliases": lists, each empty where there is nothing to say,
    "nationalWithdrawn", "nationalRefused": a record or None}``.
    """
    from .overrides import RESULT_NAMES as _RESULT_NAMES

    out = {"race": None, "call": None, "refusedMarks": [], "refusedNames": [],
           "refusedRows": [], "unsettledRows": [], "renamedRows": [], "staleAliases": [],
           "nationalWithdrawn": None, "nationalRefused": None}
    rows, race_aliases, printed = people.rows, people.aliases, people.printed
    same, on_a_list, vouched = people.same, people.on_a_list, people.vouched
    is_open, held, kinds = law.open_primary, law.runoff_held, law.kinds()
    boxes = parse_boxes(section)
    nominees = infobox_nominees(section)
    if nominees:
        boxes.append((INFOBOX_TITLE, nominees))
    boxes.extend(candidate_lists(section))
    page_names = {r["name"] for _title, rows_ in boxes for r in rows_}
    late = set()
    struck = []

    # A November row under another name in the place of a party's nominee
    # is theirs, or on a major party's line is refused; it never makes
    # them "withdrawn" there (rule 63).
    row_names, row_refused, row_marked = [], [], {}
    if not is_open:
        boxes, row_names, row_refused, row_looked, row_marked = november_row_names(
            boxes, rows, race_aliases, on_a_list, section,
            complete=people.complete, listed=people.untied())
        for item in row_names:
            log(f"    [note] {rid}: the November row {item['name']!r} on {title!r} is read "
                f"as {item['as']!r}: {item['why']}")
        for item in row_refused:
            # A refused row that bore the table's mark keeps the race's
            # last read (carry_refused) only once there is a count to
            # mark: before it no mark is read, and none can be refused.
            if item.get("marked") and not general_held(today):
                del item["marked"]
            log(f"    [REFUSED] {rid}: the November row {item['name']!r} on {title!r}: "
                f"{item['why']} ({', '.join(item['for'])}), who reads as before the count"
                + ("; the row bore the table's mark, and the race keeps the last read of it"
                   if item.get("marked") else ""))
        for item in row_looked:
            # A sentence that is why a row stands is a note, said the day
            # it is read; either way a person is told (validate).
            log(f"    [{'note' if item.get('sentence') else 'warn'}] {rid}: "
                f"the November row {item['name']!r} on {title!r}: "
                f"{item['why']} ({', '.join(item['for'])})")
        out["refusedRows"] = row_refused
        out["unsettledRows"] = row_looked
    # The section as the page gives it, before any route marks or refuses:
    # what the national route asks of it (national_counts).
    page_boxes = boxes
    how = None

    if general_held(today):
        # The infobox's declared winner, where no November table marks
        # anyone, as the table's mark (infobox_call): held to everything
        # below as a mark is, and to its own gates.
        boxes, struck = infobox_call(boxes, vouched=vouched)
        for item in struck:
            item["calledBy"] = CALLED_INFOBOX
        # A mark needs a count behind it, and a filing or a list's name
        # under it (rule 63). Both refusals conclude nothing: the race
        # reads as before the count.
        boxes, more = refuse_marks(
            boxes, entries=printed, same=same, open_primary=is_open,
            general_runoff=kinds["general_runoff"],
            round_held=held if is_open else kinds["general_runoff_held"])
        struck = struck + more
    outcome = resolve_race(boxes, general_held=general_held(today), late=late, **kinds)

    def read_names():
        found, unclear = match_names(list(outcome), rows, race_aliases)
        not_sure = match_names.unsure       # before _match_spellings calls it again
        return (_match_spellings(outcome, boxes, rows, race_aliases, found, unclear),
                unclear, not_sure)

    matched, ambiguous, unsure = read_names()
    if general_held(today):
        unvouched = {}
        for name, st in outcome.items():
            if st != ELECTED and not (st == RUNOFF and (is_open or kinds["general_runoff"])):
                continue
            if on_a_list(name):
                continue
            if people.complete:
                unvouched[name] = "the state's certified list, the whole ballot, does not print them"
            elif name not in matched and not _exact_filing(name, rows):
                # Fitting two filings is no filing to stand on, and nothing
                # here tells them apart; but it is not "no filing".
                unvouched[name] = ("it fits more than one filing, and nothing here tells them "
                                   "apart" if name in ambiguous
                                   else "no filing and no state's list in this race names them")
            elif not is_open and _eliminated_on_this_line(
                    boxes, name, general_runoff=kinds["general_runoff"]):
                unvouched[name] = "the page's own primary eliminated them, and their November " \
                                  "row names no other ballot line"
        if unvouched:
            struck += [{"name": name, "why": why} for name, why in sorted(unvouched.items())]
            boxes = _without_the_november_tables(
                boxes, set(unvouched), open_primary=is_open,
                general_runoff=kinds["general_runoff"])
            late = set()
            outcome = resolve_race(boxes, general_held=True, late=late, **kinds)
            matched, ambiguous, unsure = read_names()
        # An infobox is one editor's word in the minutes after a poll
        # closes, and the night's vandal could stand there with no mark
        # anywhere: after the count a name only it gives, with no filing
        # and no list, adds nobody. No other name in the race is touched,
        # so the race is not held back as a refused mark's is.
        tabled = {r["name"] for title_, rows_ in _canonical(boxes)
                  if _clean_title(title_) != INFOBOX_TITLE for r in rows_}
        only_infobox = sorted(
            name for name, st in outcome.items()
            if st == NOMINEE and not is_open and name not in tabled and name not in matched
            and name not in ambiguous and not _exact_filing(name, rows) and not on_a_list(name))
        if only_infobox:
            out["refusedNames"] = [{"name": name, "why": "only the infobox names them, with no "
                                                         "filing and no state's list"}
                                   for name in only_infobox]
            for name in only_infobox:
                log(f"    [REFUSED] {rid}: {name!r} on {title!r}: only the infobox names them, "
                    "with no filing and no state's list; not shown")
            boxes = [(title_, [r for r in rows_ if r["name"] not in only_infobox])
                     if _clean_title(title_) == INFOBOX_TITLE else (title_, rows_)
                     for title_, rows_ in _canonical(boxes)]
            late = set()
            outcome = resolve_race(boxes, general_held=True, late=late, **kinds)
            matched, ambiguous, unsure = read_names()
    national_record = None
    if general_held(today) and national is not None:
        # The national summary's mark, where the state's page marks and
        # declares nobody, and gives no count or counts that agree
        # (national_call, national_counts, rule 63): one test, whatever
        # the last read concluded.
        prev = national.previous
        before = prev.get("national") if prev.get("calledBy") == CALLED_NATIONAL else None
        if before:
            # Where the state's page now elects someone else, or its
            # counts put someone else first or are too close or too early
            # to stand behind the call (national_counts), the last read's
            # national call is withdrawn, and a person is told (validate);
            # it is never made again past them. The page is asked about
            # the person the call names, found as the call finds them
            # (national_person: by filing, never by the row's spelling),
            # and a page whose own route elects them withdraws nothing
            # (PR #224 review): the same page reads alike whatever the
            # last read concluded.
            who = before.get("name") or ""
            _ids, theirs = national_person(who, list(outcome), matched, rows, race_aliases,
                                           on_a_list, same)
            theirs = theirs or [n for n in outcome if _one_person(n, who)]
            pulled, others = None, []
            if not any(outcome.get(n) == ELECTED for n in theirs):
                name = theirs[0] if len(theirs) == 1 else who
                elsewhere = sorted(n for n, st in outcome.items() if st == ELECTED)
                _case, pulled = national_counts(page_boxes, name)
                others = elsewhere or sorted(n for n in _count_leaders(page_boxes)
                                             if n not in theirs and not _one_person(n, name))
                if elsewhere:
                    pulled = f"the state's page now elects {', '.join(elsewhere)}"
            if pulled:
                out["nationalWithdrawn"] = {"name": before.get("name"), "leaders": others,
                                            "why": pulled, "revid": before.get("revid")}
                log(f"    [warn] {rid}: the national summary's call of {before.get('name')!r} "
                    f"is withdrawn: {pulled}")
                before = None
        if national.index is None:
            record = dict(before, kept=True) if before else None
        else:
            body = national.index.get(national.key)
            record = dict(national_row(body), **national.meta, read=today.isoformat()) \
                if body else None
        decided = any(st in (ELECTED, RUNOFF) for st in outcome.values())
        if record and not struck and not row_refused and not decided:
            said = sorted(_page_names_winner(page_boxes))
            fit, why, case = None, None, None
            if said:
                why = (f"the state's page marks or declares {', '.join(said)}: its own "
                       "route decides")
            else:
                fit, why = national_call(record, outcome, matched, ambiguous, rows,
                                         race_aliases, on_a_list, same, national.incumbent)
            if fit:
                case, why = national_counts(page_boxes, fit)
                fit = fit if case else None
            if fit:
                called = resolve_race(boxes, general_held=True, late=set(), called=fit, **kinds)
                if called.get(fit) == ELECTED:
                    # A record kept from the last read keeps the case it
                    # was made in, as its credit does (rule 8).
                    record = record if record.get("kept") else dict(record, **case)
                    outcome, how, national_record = called, CALLED_NATIONAL, record
                    matched, ambiguous, unsure = read_names()
                    log(f"    [note] {rid}: called from the national summary for {fit!r} "
                        f"(revision {record.get('revid')}"
                        f"{', kept from the last read' if record.get('kept') else ''}"
                        + (f"; the state's page counts them ahead by "
                           f"{record.get('pageLead'):,} votes, "
                           f"{100 * record.get('pageMargin', 0):.2f} points"
                           if record.get("pageCounts") else
                           "; the state's page gives no count") + ")")
                else:
                    why = "the call settles nobody on the page's November ballot"
            if why:
                out["nationalRefused"] = {"name": record.get("name"), "why": why}
                log(f"    [note] {rid}: the national summary's row gives no call: {why}")
    for item in struck:
        # A refused mark on a row sharing the surname of the party's
        # nominee the November table leaves out says so, and what a person
        # records where it is them (PR #217's second reader).
        near = row_marked.get(item["name"]) or {}
        if near.get("for") and "sharesSurnameOf" not in item:
            item["sharesSurnameOf"] = list(near["for"])
            item["why"] = (f"{item['why']}; the row shares the surname of "
                           f"{', '.join(near['for'])}, their party's nominee, whom the "
                           f"November table leaves out: where the row is them under a name "
                           f"their campaign uses, {near['remedy']} reads it as theirs")
    if struck:
        out["refusedMarks"] = struck
        for item in struck:
            log(f"    [REFUSED] {rid}: the mark on {item['name']!r} on {title!r}: "
                f"{item['why']}; the race reads as before the count")
    if not outcome:
        if is_open and any(r.get("won") for _, rs in boxes for r in rs):
            # Winners are marked, but not as a result the open-primary
            # rules allow (the top two, or one with a majority of the
            # counted vote). Left unread, and said so.
            log(f"    [warn] {rid}: the page marks winners that are not a "
                f"complete open-primary result; left unsettled")
        return out
    # An evidenced alias is the name exactly as this race's page writes it
    # (overrides.RESULT_NAMES). One the page read here no longer gives, nor
    # the state's list, does nothing: said, for a person to correct. Only
    # of a page that was read (rule 8).
    given = page_names | people.listed_names()
    unused = [{"id": row["candidate_id"], "name": _RESULT_NAMES[row["candidate_id"]][0]}
              for row in rows if row["candidate_id"] in _RESULT_NAMES
              and not _alias_given(_RESULT_NAMES[row["candidate_id"]][0], given)]
    if unused:
        out["staleAliases"] = sorted(unused, key=lambda item: item["id"])
    status, party, article, label, about, site = {}, {}, {}, {}, {}, {}
    names = {}
    for item in row_refused:
        # Whose result the refused row left unread, for the last read of
        # them to be kept (carry_refused).
        item["ids"] = sorted(cid for name in item["for"] for cid in matched.get(name, ()))
    if row_names:
        out["renamedRows"] = row_names
    listed = ballot_parties(boxes)
    linked = ballot_articles(boxes)
    spelled = ballot_labels(boxes)
    described = candidate_descriptors(section)
    sites = campaign_sites(section)
    for name, cids in matched.items():
        for cid in cids:
            status[cid] = outcome[name]
            names[cid] = name                 # as the page writes them
            if listed.get(name):
                party[cid] = listed[name]
            if linked.get(name):
                article[cid] = linked[name]
            if spelled.get(name):
                label[cid] = spelled[name]
            if described.get(name):
                about[cid] = described[name]
            if sites.get(name):
                site[cid] = sites[name]
    race = {
        "page": title,
        "status": status,
        "party": party,
        # A minor-party November line as the page spells it, per filing.
        "label": label,
        # The article the ballot line links to, per filing.
        "article": article,
        # The page's own few words about each candidate, and the campaign
        # site its "Campaign websites" list gives - per filing.
        "about": about,
        "site": site,
        # Ids a Wikipedia name fitted but could not be told apart. No
        # status, and no inference from their absence either.
        "unsure": unsure,
        # Named on the page but matching no filing. Their status is kept:
        # a nominee with no FEC filing over $5,000 is still on the ballot,
        # and a race header that omits them is wrong.
        "unmatched": {name: outcome[name] for name in sorted(set(outcome) - set(matched))},
        # The page's name for each filing it matched, and the party of
        # each name it matched to none - shown beside that name.
        "names": names,
        "unmatchedParty": {name: _party_label(listed.get(name), spelled.get(name))
                           for name in sorted(set(outcome) - set(matched))
                           if _party_label(listed.get(name), spelled.get(name))},
        "ambiguous": ambiguous,
        "decided": coverage(boxes, open_primary=is_open, runoff_held=held),
    }
    out["race"] = race
    # How the winner, if any, was called (rule 63): a table's mark, the
    # infobox's declaration (infobox_call), or the national summary
    # (national_call). Kept by the caller only where someone stands elected.
    out["call"] = how or (CALLED_INFOBOX if any(r.get("called") == CALLED_INFOBOX
                                                for _t, rs in boxes for r in rs)
                          else CALLED_TABLE)
    if national_record:
        # The national article's address and revision are this call's
        # source; the state's page stays the source of everything else.
        # Whether the state's page gave counts at that read, and what the
        # gate measured of them (national_counts), say which credit is true.
        race["national"] = {k: national_record.get(k) for k in (
            "name", "party", "ayes", "words", "url", "revid", "read", "kept",
            "pageCounts", "pageLeader", "pageLead", "pageMargin", "pageReporting")
            if k in national_record}
    # Whose result the December round decided, and which round: an
    # open primary's general election on the seat's own date, or the
    # general election runoff the law holds (kyc/election_law.py). The
    # page says it in that round's words (KYC.decidedRound), never "in
    # November" (PR #170 review).
    late_ids = sorted(cid for cid, name in names.items()
                      if name in late and status.get(cid) in (ELECTED, DEFEATED))
    if late_ids:
        date = law.late_round
        if date:
            race["decidedIn"] = {"date": date, "open": bool(is_open), "ids": late_ids}
    return out


def _row_name(row):
    from .candidates import display_name
    return display_name(row.get("name")) if row else ""


def build(field, dates, today=None, log=print, fetch=fetch_wikitext, aliases=None,
          qualified=None, certified=None, national=None, previous=None, incumbents=None,
          office_results=None):
    """Resolve every settled race. Returns the cache structure.

    ``{"asOf": date, "races": {race_id: {"status": {candidate_id: status},
    "unmatched": [names], "page": title}}, "pending": [race_ids]}``

    *qualified* is ``(races, meta)`` from :func:`kyc.qualified.fetch`: the
    ballot of an open-primary seat before its count, used for a seat whose
    page has decided nothing - before November 3, or after it until the
    page marks a result.

    *office_results* is :func:`kyc.la_results.fetch`'s read of the Secretary of
    State's own results for those seats, ``{"unread": why}`` where it failed,
    or None where none was attempted (:func:`apply_office_results`): a
    complete result there decides the seat ahead of the page.

    *national* is :func:`fetch_national`'s read of the national article, or
    None where it could not be read; *previous* the last cache, whose
    national calls stand while it cannot be (rule 8); *incumbents* the frozen
    record's incumbent of each race (``{race_id: {"bioguide", "fec",
    "party"}}``), which the national row's words are checked against.
    """
    # Named apart from the loop's own ``listed`` (a race's ballot parties),
    # which once overwrote it, so every Louisiana seat stayed pending.
    qualified_lists, qualified_meta = qualified or ({}, {})
    qualified_source = (qualified_meta or {}).get("source", "")
    from .candidates import race_id

    today = today or datetime.date.today()
    by_race = {}
    for row in (field or {}).get("candidates", []):
        rid = race_id(row)
        if rid:
            by_race.setdefault(rid, []).append(row)

    states = sorted({(row.get("state"), row.get("office"))
                     for rows in by_race.values() for row in rows[:1]})

    senate_states = {row.get("state") for rows in by_race.values() for row in rows[:1]
                     if row.get("office") == "S"}
    dates, calendar_notes = effective_dates(dates, senate_states, log=log)

    races, pending, missing_pages, failed, unparsed = {}, [], [], [], []
    pages = {}
    refused_marks, refused_names, refused_rows, renamed_rows, looked_rows = {}, {}, {}, {}, {}
    stale_aliases, calls = {}, {}
    # The national summary (rule 63's national route): its rows, or None
    # where it was not read this time - then the last read's calls stand
    # (rule 8) - and where it keys fewer districts than its rows name
    # (national_unkeyed, rule 36), it is read as unread too.
    withdrawn_calls, national_refused = {}, {}
    national_index, national_meta = None, {}
    keyed = national_rows(national["text"]) if national and national.get("text") else None
    unkeyed = national_unkeyed(national["text"], keyed) if keyed is not None else []
    if unkeyed:
        log(f"    [warn] the national summary (revision {national.get('revid')}) keys "
            f"{len(keyed)} districts in their states' own sections and not "
            f"{len(unkeyed)} its rows name ({', '.join(unkeyed[:8])}"
            f"{', ...' if len(unkeyed) > 8 else ''}): taken as unread, and the last read's "
            "national calls stand")
    elif keyed is not None:
        national_index = keyed
        national_meta = {"revid": national.get("revid"),
                         "url": national_url(national.get("title") or NATIONAL_HOUSE,
                                             national.get("revid"))}
    def fetch_first(titles):
        """``(title, text)`` for the first title that exists, and whether a
        request failed on the way (rule 8: that is not evidence of absence)."""
        trouble = False
        for title in titles:
            try:
                text = fetch(title)
            except PageMissing:
                text = None          # a fact: try the next spelling
            except Exception as exc:  # inconclusive: say so, do not conclude
                log(f"    [warn] could not fetch {title!r}: {exc}")
                trouble = True
                text = None
            time.sleep(_GAP)
            if text:
                return title, text, trouble
        return None, None, trouble

    for state, office in states:
        if not primary_settled(dates, state, office, today,
                               open_seat=open_primary(state, office)):
            pending.extend(rid for rid, rows in by_race.items()
                           if rows[0].get("state") == state and rows[0].get("office") == office)
            continue
        used, text, trouble = fetch_first(page_titles(state, office))
        if not text:
            (failed if trouble else missing_pages).append(f"{state}-{office}")
            continue
        if office == "S":
            pages[(state, office)] = {0: (used, text)}
            continue
        districts = {int(rid.split("-")[2]) for rid, rows in by_race.items()
                     if rows[0].get("state") == state and rows[0].get("office") == "H"}
        at_large = districts <= {0}
        sections = {n: (used, body) for n, body in house_sections(text, at_large).items()}
        # A page split into sub-articles hands its districts to them through
        # {{main|...}}: California's on 2026-09-20.
        for sub in sub_articles(text, used):
            sub_used, sub_text, sub_trouble = fetch_first([sub])
            if not sub_text:
                (failed if sub_trouble else missing_pages).append(f"{state}-{office}: {sub}")
                continue
            for n, body in house_sections(sub_text).items():
                sections.setdefault(n, (sub_used, body))
        if not sections:
            # Never fall back to reading the page as one at-large race: that
            # silently dropped every California seat.
            log(f"    [ERROR] {used!r} has no 'District N' sections for {state}'s "
                f"{len(districts)} seats; its results were not read")
            unparsed.append(f"{state}-{office}: {used}")
            continue
        pages[(state, office)] = sections

    for rid, rows in sorted(by_race.items()):
        state, office = rows[0].get("state"), rows[0].get("office")
        if (state, office) not in pages:
            continue
        key = int(rid.split("-")[2]) if office == "H" else 0
        title, section = pages[(state, office)].get(key, (None, None))
        if not section:
            continue
        slot = seat_slot(dates, rid)
        is_open = open_primary(state, office)
        if not primary_settled({(state, office): slot}, state, office, today, open_seat=is_open):
            pending.append(rid)          # this seat's own primary is still to come
            continue
        spec = (certified or {}).get(state) or {}
        printed = ({"entries": spec["races"][rid], "complete": bool(spec.get("complete"))}
                   if rid in (spec.get("races") or {}) else None)
        people = RacePeople(rows, (aliases or {}).get(rid), printed, qualified_lists.get(rid, ()))
        law = race_law(state, office, slot, today)
        # The national summary may call a House race (rule 63's national
        # route), never one its bar holds (national_barred).
        route = None
        if office == "H" and not national_barred(state, rid, is_open, qualified_lists):
            route = NationalRoute(national_index, national_meta,
                                  previous=(((previous or {}).get("races") or {}).get(rid) or {}),
                                  incumbent=(incumbents or {}).get(rid), key=(state, key))
        read = read_race(rid, title, section, people, law, today, log=log, national=route)
        if read["refusedRows"]:
            refused_rows[rid] = read["refusedRows"]
        if read["unsettledRows"]:
            looked_rows[rid] = read["unsettledRows"]
        if read["refusedNames"]:
            refused_names[rid] = read["refusedNames"]
        if read["nationalWithdrawn"]:
            withdrawn_calls[rid] = read["nationalWithdrawn"]
        if read["nationalRefused"]:
            national_refused[rid] = read["nationalRefused"]
        if read["refusedMarks"]:
            refused_marks[rid] = read["refusedMarks"]
        if read["race"] is None:
            continue
        if read["staleAliases"]:
            stale_aliases[rid] = read["staleAliases"]
        if read["renamedRows"]:
            renamed_rows[rid] = read["renamedRows"]
        races[rid] = read["race"]
        calls[rid] = read["call"]

    # Louisiana's own results for those seats (kyc/la_results.py, rule 64):
    # where complete, ahead of the page; where they conclude nothing, the
    # seat keeps what it had; where the page names someone else, neither.
    # (Named apart from the loop's ``office``, a seat's chamber.)
    office_meta = apply_office_results(races, calls, office_results, qualified_lists, by_race,
                                       aliases, previous, today, log=log)

    # An open-primary seat its page has not settled - before its count, or
    # after it while the page marks no result, cannot be fetched, is missing
    # or has no section for it: the state's qualified list is its ballot
    # (Louisiana's House seats, kyc/qualified.py). A failed page never takes
    # the list away (rule 8).
    for rid in sorted(qualified_lists):
        if rid in races:
            continue
        races[rid] = _qualified_race(qualified_lists[rid], by_race.get(rid, []),
                                     (aliases or {}).get(rid), qualified_source)
        if rid in pending:
            pending.remove(rid)
        elif general_held(today):
            log(f"    [warn] {rid}: still shown from the qualified list after Election Day; "
                f"its page has no result this reader can use")

    # A state's certified list of November candidates, laid over whatever
    # the page decided (rule 77). Louisiana's open-primary seats keep their
    # qualified list (rule 64).
    from .overrides import NO_PRIMARY_SEATS
    for state, spec in sorted((certified or {}).items()):
        for rid, entries in sorted(spec.get("races", {}).items()):
            if (races.get(rid) or {}).get("source") in ("qualified", OFFICE):
                continue
            races[rid] = certify_race(races.get(rid), dict(spec, entries=entries),
                                      by_race.get(rid, []), (aliases or {}).get(rid),
                                      ranked_choice=election_law.ranked_choice(
                                          state, rid.split("-")[0]),
                                      no_primary=(state, rid.split("-")[0])
                                      in NO_PRIMARY_SEATS)
            if rid in pending:
                pending.remove(rid)
            for cid in races[rid].get("certifiedHeld") or []:
                log(f"    [warn] {rid}: {cid} is on the page's November ballot and not "
                    f"matched on {state}'s certified list; left as the page has them")

    routes = {}
    for rid, race in races.items():
        elected = ELECTED in (race.get("status") or {}).values() or \
            ELECTED in (race.get("unmatched") or {}).values()
        race.pop("calledBy", None)
        if elected and rid in calls:
            race["calledBy"] = calls[rid]
            routes[calls[rid]] = routes.get(calls[rid], 0) + 1
        elif calls.get(rid) == CALLED_NATIONAL:
            race.pop("national", None)        # a list laid over it unsettled the call
    # A national call the last read made that this one, reading the race's
    # page, no longer makes - its row lost its mark, became two, or went - with
    # no state's page result in its place and no withdrawal said: a person is
    # told (validate), never left to a line of the log (PR #220 review). A
    # refused mark's race keeps its last read (carry_refused), so is not one;
    # nor is the race of a refused row that bore the mark.
    dropped_calls = {}
    for rid, prev in sorted(((previous or {}).get("races") or {}).items()):
        if (prev.get("calledBy") != CALLED_NATIONAL or rid not in races
                or races[rid].get("calledBy") or rid in withdrawn_calls or rid in refused_marks
                or any(item.get("marked") for item in refused_rows.get(rid, ()))):
            continue
        dropped_calls[rid] = {
            "name": (prev.get("national") or {}).get("name"),
            "revid": (prev.get("national") or {}).get("revid"),
            "why": (national_refused.get(rid) or {}).get("why")
            or "the national summary's row no longer gives a call"}
        log(f"    [warn] {rid}: the last read's national call of "
            f"{dropped_calls[rid]['name']!r} is not made again: {dropped_calls[rid]['why']}")
    log("    races called, by route: " + ", ".join(
        f"{route} {routes.get(route, 0)}" for route in (CALLED_TABLE, CALLED_INFOBOX, CALLED_NATIONAL,
                                                        CALLED_OFFICE)))
    log(f"    settled races with results: {len(races)}   "
        f"pending primaries: {len(pending)}   pages missing: {len(missing_pages)}   "
        f"fetches failed: {len(failed)}   unparsed: {len(unparsed)}")
    return {
        "asOf": today.isoformat(),
        "cycle": CYCLE,
        "races": races,
        "pending": sorted(pending),
        # Where a qualified list was read, and when (kyc/qualified.py).
        "qualified": (dict(qualified_meta or {}, races=sorted(qualified_lists))
                      if qualified_lists else None),
        # The Secretary of State's own results for Louisiana's open-primary
        # House seats as this read found them (kyc/la_results.py): each
        # election's date, id, official flag, write time and addresses; each
        # seat's names, codes, counts, outcomes and reporting as printed, the
        # verdict or why it concluded nothing ("held"); the seats that kept
        # the last read ("kept"), and those the page contradicts ("disagree").
        "officeResults": office_meta,
        # Each state's certified list as read, so a failed read next time
        # can keep it (kyc/certified.py, rule 8): names, parties and kinds.
        "certified": dict(sorted((certified or {}).items())) or None,
        "missingPages": sorted(missing_pages),
        "fetchFailed": sorted(failed),
        # Pages that exist but whose districts could not be found. Every
        # race on them is unread, so validate makes this an error.
        "unparsedPages": sorted(unparsed),
        # Each November mark this read refused, and why (rule 63): the race
        # reads as before the count, and validate names it to a person.
        "refusedMarks": dict(sorted(refused_marks.items())),
        # Each name only an infobox gave, with no filing and no list, that this
        # read left out after the count (rule 63). The race reads on without it.
        "refusedNames": dict(sorted(refused_names.items())),
        # Each November row of a major party under a name no filing and no list
        # holds, standing where the party's nominee should, that this read
        # refused (rule 63): the nominee reads as before the count - and where
        # the row bore the table's mark ("marked"), the race keeps its last
        # read (carry_refused); and each such row, on any line, read as the
        # nominee's own, with why.
        "refusedRows": dict(sorted(refused_rows.items())),
        "renamedRows": dict(sorted(renamed_rows.items())),
        # Each such row read as the page has it, for a person to look at: on a
        # minor party's line that nothing settled; or where the page's own
        # sentence (quoted, "sentence") says the nominee left the race, or the
        # state's whole list does not print them.
        "unsettledRows": dict(sorted(looked_rows.items())),
        # Each overrides.RESULT_NAMES alias that no name on its race's page,
        # as read here, and no name on the state's list for it matches.
        "staleAliases": dict(sorted(stale_aliases.items())),
        # The national summary this read used (rule 63's national route), or
        # that it could not be read and the last read's calls were kept.
        "national": (dict(national_meta, title=(national or {}).get("title") or NATIONAL_HOUSE)
                     if national_index is not None else None),
        # A national call the state's page has since put someone else ahead
        # of, withdrawn (validate warns); and each national row that gave no
        # call for a race whose page held no result, and why.
        "nationalWithdrawn": dict(sorted(withdrawn_calls.items())),
        "nationalRefused": dict(sorted(national_refused.items())),
        # A national call the last read made that this one does not, with no
        # state's page result in its place and no withdrawal (validate warns).
        "nationalDropped": dropped_calls,
        # Every place the calendar above is not the FEC's, and why.
        "calendarNotes": calendar_notes,
        # The calendar travels with the results so `build` needs no network
        # to know whether a race's primary has happened.
        "dates": {f"{state}-{office}": slot for (state, office), slot in sorted(dates.items())},
    }


# --------------------------------------------------------------------- cache

def save_cache(cache, root="."):
    path = os.path.join(root, CACHE_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(cache, handle, indent=1, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def load_cache(root="."):
    path = os.path.join(root, CACHE_PATH)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            cache = json.load(handle)
    except (ValueError, OSError):
        return None
    if cache.get("races") is None:
        return None
    return respect_open_primaries(cache)


def carry_qualified(cache, previous):
    """Keep the last qualified list read when this run could not read one.

    A failed request is not evidence that nobody qualified (rule 8): every
    race the previous cache showed from the list, and whose page has still
    settled nothing, is kept as it was, with the day it was read.
    """
    if not previous or cache.get("qualified") or not previous.get("qualified"):
        return []
    kept = []
    for rid, race in sorted((previous.get("races") or {}).items()):
        if race.get("source") != "qualified" or rid in cache["races"]:
            continue
        cache["races"][rid] = race
        if rid in cache.get("pending", []):
            cache["pending"].remove(rid)
        kept.append(rid)
    if kept:
        cache["qualified"] = dict(previous["qualified"], carried=True)
    return kept


def carry_refused(cache, previous):
    """A race whose November mark this read refused keeps the last read of it.

    A refused mark concludes nothing (rule 8): a result an earlier read took,
    or a table the mid-edit page has since lost, is not undone by a page that
    cannot be vouched for tonight. ``refusedMarks`` still names the race.

    So does the race of a November row refused for its name that bore the
    table's mark (``refusedRows``, ``"marked"``: a doubt beside it, the
    list's name, a held row): its mark elects nobody, exactly as a refused
    mark's, and ``refusedRows`` still names it. Kept out of this, a race
    called yesterday lost its call - the winner and the loser both "nominee"
    again - the day the winner's row was renamed beside a sentence the
    reader only doubts, where main, refusing the mark, kept it (PR #241's
    fourth read).

    Except a national call this read withdrew (``nationalWithdrawn``): the
    state's page's own counts no longer stand behind it - too close, too early
    or led by someone else - and keeping it would read "Elected" over the very
    refusal of the page's own declaration for that reason (PR #220 review).

    And except a race this read took from Louisiana's own results (rule 64,
    ``source`` "office"): a page's refused mark has no bearing on the
    office's count, and a vandal's name on the page must not take a correct
    office result off the site, nor put a December race the office decided
    back to its runoff."""
    kept = []
    withdrawn = (cache or {}).get("nationalWithdrawn") or {}
    marked_rows = {rid for rid, items in ((cache or {}).get("refusedRows") or {}).items()
                   if any(item.get("marked") for item in items)}
    for rid in sorted(set((cache or {}).get("refusedMarks") or {}) | marked_rows):
        if ((cache.get("races") or {}).get(rid) or {}).get("source") == OFFICE:
            continue
        race = ((previous or {}).get("races") or {}).get(rid)
        if race and rid in withdrawn and race.get("calledBy") == CALLED_NATIONAL:
            continue
        if race:
            cache["races"][rid] = race
            kept.append(rid)
    # A nominee whose November row was refused for its name keeps a loss the
    # last read took for them, while this read still names the race's winner:
    # the row's new name undoes no count.
    for rid, items in sorted(((cache or {}).get("refusedRows") or {}).items()):
        race = (cache.get("races") or {}).get(rid) or {}
        before = (((previous or {}).get("races") or {}).get(rid) or {}).get("status") or {}
        now = race.get("status") or {}
        if rid in kept or ELECTED not in now.values() or race.get("source") == OFFICE:
            continue
        for item in items:
            for cid in item.get("ids") or ():
                if now.get(cid) == NOMINEE and before.get(cid) == DEFEATED:
                    now[cid] = DEFEATED
                    if rid not in kept:
                        kept.append(rid)
    return kept


def respect_open_primaries(cache):
    """Withdraw results a cache holds for an open-primary seat not yet decided.

    A cache written before ``OPEN_PRIMARY_SEATS`` existed read Louisiana's
    vote-less November boxes as a ballot of nominees. The seat's first round
    is that November election, so as of the cache's own date nothing about
    it was settled; its races go back to pending rather than being shown.
    """
    from .overrides import OPEN_PRIMARY_SEATS

    as_of = cache.get("asOf")
    try:
        day = datetime.date.fromisoformat(as_of) if as_of else None
    except ValueError:
        day = None
    for (state, office, cycle), fixed in OPEN_PRIMARY_SEATS.items():
        if cycle != cache.get("cycle", CYCLE):
            continue
        slot = {"primary": fixed["primary"], "runoff": fixed.get("runoff")}
        # Results for the seat are kept only from a run that used this
        # calendar - it travels with the cache - and only once its first
        # round had happened by that run's date.
        built_with = (cache.get("dates") or {}).get(f"{state}-{office}")
        if (day and built_with == slot
                and primary_settled({(state, office): slot}, state, office, day,
                                    open_seat=True)):
            continue
        prefix = f"{office}-{state}-"
        stale = [rid for rid, race in cache["races"].items() if rid.startswith(prefix)
                 and race.get("source") != "qualified"]
        for rid in stale:
            del cache["races"][rid]
        if stale:
            cache["pending"] = sorted(set(cache.get("pending") or []) | set(stale))
        if f"{state}-{office}" in (cache.get("dates") or {}):
            cache["dates"][f"{state}-{office}"] = slot
    return cache


def load_dates(root="."):
    """The calendar as cached by the last ``results`` run, overrides applied."""
    cache = load_cache(root)
    out = {}
    for key, slot in ((cache or {}).get("dates") or {}).items():
        state, _, office = key.rpartition("-")
        if state and office:
            out[(state, office)] = slot
    return out


def _words(name):
    """A name's folded words as a set, hyphenated parts split apart.

    "Bernadette Greene-Placentia" on the page and "GREENE PLACENTIA,
    BERNADETTE" at the FEC are one spelling; so are "Lisa Carlquist" and a
    filing typed with the names reversed, "LISA, CARLQUIST".
    """
    return frozenset(part for word in _tokens(name or "") for part in word.split("-") if part)


_PARENTHESISED = re.compile(r"\([^()]*\)")


def _word_forms(name):
    """The name's words (:func:`_words`), and the same without a nickname
    the filer put in brackets: "WIRTH, CYNTHIA (CINDE)" is also the page's
    "Cynthia Wirth". Taking the bracket out is all it does; the nickname
    never stands in for the name it follows."""
    forms = {_words(name)}
    if name and _PARENTHESISED.search(name):
        forms.add(_words(_PARENTHESISED.sub(" ", name)))
    return {f for f in forms if f}


def _sequence(name):
    """A name's folded words in order, hyphens as spaces: "Conyears-Ervin"
    and "Conyears Ervin" are one spelling; "Carlquist Lisa" and "Lisa
    Carlquist" are not."""
    return [part for word in _tokens(name or "") for part in word.split("-") if part]


def _race_of(profile):
    from .candidates import race_id
    return profile.get("contestRaceId") or race_id({
        "state": profile.get("state"),
        "office": "S" if "Senate" in profile.get("chamber", "") else "H",
        "district_number": profile.get("districtNum"),
    })


def _claim_unmatched(profiles, races, field=None):
    """Give a filing the status of a results-page name that is exactly it.

    The matcher leaves a page name unmatched when it cannot fit it to one
    filing. Two cases are not guesses and are settled here, inside the
    filing's own race only:

    - the same words in any order, with hyphens as spaces: "Jay J. Bowman"
      against a filing typed "JAY, BOWMAN J";
    - an alias in ``overrides.RESULT_NAMES``, keyed on the FEC id and
      evidenced by the campaign's own committee: "Buddy Carter".

    A name that fits two filings, or a filing two names fit, is left alone,
    and so is a name the matcher already found ambiguous. With *field* (the
    FEC register, every filer), a word-for-word claim must be unique in the
    race across everyone who filed, not only the profiles: a $0 filer with
    the same words is another candidate for the name. The cache is changed
    in memory, so the race counts built from it after this (races.build)
    agree with the profiles.
    """
    from . import overrides
    from .candidates import display_name, race_id

    filers, filed = {}, {}
    for row in (field or {}).get("candidates", []) if isinstance(field, dict) else []:
        rid = race_id(row)
        if rid:
            for words in _word_forms(display_name(row.get("name"))):
                filers.setdefault(rid, []).append((row["candidate_id"], words))
            filed.setdefault(rid, []).append(row)
    # One person's several registrations (candidates.registrations: one
    # committee, the same money), as the profile that holds them.
    kept_of = {}
    for profile in profiles:
        for other in profile.get("otherFecIds") or []:
            if profile.get("fecCandidateId"):
                kept_of[other] = profile["fecCandidateId"]

    named = {cid for race in races.values() for cid in (race.get("status") or {})}
    waiting = {}
    for profile in profiles:
        cid = profile.get("fecCandidateId")
        if not profile.get("isCandidate") or not cid or cid in named:
            continue
        rid = _race_of(profile)
        if rid in races:
            waiting.setdefault(rid, []).append((profile, cid))

    claimed = {}
    for rid, people in waiting.items():
        race = races[rid]
        unmatched = race.get("unmatched")
        if not isinstance(unmatched, dict):
            continue
        fits = {}
        ambiguous = set(race.get("ambiguous") or [])
        mine = {cid for _p, cid in people}
        for name in unmatched:
            if name in ambiguous:
                # Ambiguous when read only because two of its fits were one
                # person's two registrations: "Dan Miressi" fitted both "DAN"
                # and "DANIEL", filed for one committee. Read again over every
                # filer in the race, each person's registrations as one, a
                # single fit that is a profile here is that person - and any
                # other filer the name fits still leaves it ambiguous.
                rows = [dict(row, candidate_id=kept_of.get(row["candidate_id"],
                                                           row["candidate_id"]))
                        for row in filed.get(rid, [])]
                again, _still = match_names([name], rows)
                ids = again.get(name) or []
                folded = any(kept_of.get(row["candidate_id"]) == (ids or [None])[0]
                             for row in filed.get(rid, []))
                if len(ids) == 1 and ids[0] in mine and folded:
                    fits[name] = ids[0]
                    continue
                if not filed.get(rid):
                    # Only the register can say no other filer has these
                    # words, and without it an ambiguous name stays so.
                    continue
            alias = [cid for _p, cid in people
                     if (overrides.RESULT_NAMES.get(cid) or (None,))[0] == name]
            words = _words(name)
            # Ambiguous to the matcher - "Daniel J. Sullivan Jr." fits both
            # Alaska Sullivans' filings, "Cynthia Wirth" both of IN-6's
            # names for one filing - is still settled by an exact signal:
            # the filing's own words, unique among every filer below.
            same = [(p, cid) for p, cid in people if len(words) >= 2 and any(
                words in _word_forms(n) for n in (p.get("name"), p.get("filedName")) if n)]
            if alias:
                found = set(alias)
            else:
                found = {cid for _p, cid in same}
                if len(found) == 1:
                    owner = same[0][0]
                    own = {owner.get("fecCandidateId")} | set(owner.get("otherFecIds") or [])
                    if any(w == words and cid not in own for cid, w in filers.get(rid, [])):
                        continue          # another filer has the same words
            if len(found) == 1:
                fits[name] = found.pop()
        taken = collections.Counter(fits.values())
        for name, cid in fits.items():
            if taken[cid] > 1:
                continue                      # two page names fit one filing
            status = unmatched.pop(name)
            race.setdefault("status", {})[cid] = status
            race.setdefault("claimed", {})[cid] = name
            claimed[cid] = (rid, status)
    return claimed


def _maybe_named(profile, race):
    """Page names in this race that may be this person under another spelling.

    "Max Ganorkar" for "GANORKAR, MAHESH", "Mark Su" for "SU, DONGBO": the
    surname of one is a word of the other. Such a person is not inferred
    absent from a race whose page may name them (rule 30); ``validate``
    lists them for a person to settle with an evidenced alias.
    """
    unmatched = race.get("unmatched")
    if not isinstance(unmatched, dict):
        return []
    names = [n for n in (profile.get("name"), profile.get("filedName"),
                         profile.get("rosterName")) if n]
    mine = frozenset().union(*(_words(n) for n in names)) if names else frozenset()
    my_last = {part for n in names for part in (_tokens(n) or [""])[-1].split("-") if part}
    hits = []
    for name in unmatched:
        tokens = _tokens(name)
        if len(tokens) < 2:
            continue
        last = {part for part in tokens[-1].split("-") if part}
        rest = frozenset(part for word in tokens[1:] for part in word.split("-") if part)
        if (any(_near(a, b) for a in last for b in mine)
                or any(_near(a, b) for a in my_last for b in rest)):
            hits.append(name)
    return sorted(hits)


def _near(a, b):
    """The same word, or, for five letters or more, one letter apart.

    For holding back a claim, and, inside one race's page, for folding a
    misspelling that never shares a table with its correct form into it
    (:func:`_near_spellings`) - never for matching a name to a filing.
    """
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = edits = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        edits += 1
        if edits > 1:
            return False
        if len(a) == len(b):
            i += 1
        j += 1
    return edits + (len(b) - j) + (len(a) - i) <= 1


def _display_key(name):
    """A name as shown, without case, full stops, commas or extra spaces."""
    return " ".join(str(name or "").replace(".", " ").replace(",", " ").lower().split())


def _drops_hyphen(mine, theirs):
    """The same words, where *mine* is hyphenated and *theirs* is not:
    "Conyears-Ervin" is kept against a page's "Conyears Ervin"."""
    return (_sequence(mine) == _sequence(theirs) and "-" in (mine or "")
            and "-" not in (theirs or ""))


def _shorter_given(page, filed):
    """Is the page's first given name a short form of the filed one -
    "Bob" for Robert, "Chris" for Christopher - and not the other way?"""
    if not page or not filed or page == filed:
        return False
    if page in NICKNAMES.get(filed, ()):
        return True
    return len(page) >= 3 and len(page) < len(filed) and filed.startswith(page)


def _ballot_name(profile, race, cid):
    """``(name to show, how)`` for a filed candidate, or ``(None, alias)``.

    The FEC holds the name a person filed under; the ballot and the press
    often use another. Which source may replace it, and when:

    - a name settled word for word or through an evidenced
      ``overrides.RESULT_NAMES`` alias (rule 62), whether the matcher, the
      claim or a state's list settled it: shown unless it is the filed
      words again with nothing added but a lost hyphen. "Neil J.
      Gillespie", whom the FEC misspells "GILESPIE"; "Yen Bailey" for
      "Huy-Yen Cam Bailey";
    - a state's certified list (rule 77), as printed, unless it differs
      only in case and full stops, drops a hyphen, or is printed in
      capitals: Alaska's "Daniel J. Sullivan Jr." beside Senator Dan
      Sullivan;
    - the results page's name only where it adds a hyphen to the same
      words ("Greene-Placentia") or its first name is the short form of the
      filed one ("Bob Harvie" for ROBERT J). A page that writes the formal
      name ("Matthew Dunlap") does not replace the name a campaign filed
      under, and that form is returned as an alias instead.

    Only a filed candidate's name changes; a member's comes from Congress.
    """
    from . import overrides

    if profile.get("source") != "fec-field":
        return None, None
    mine = profile.get("name") or ""
    claimed = (race.get("claimed") or {}).get(cid)
    listed = (race.get("listNames") or {}).get(cid)
    page = (race.get("names") or {}).get(cid)
    alias = (overrides.RESULT_NAMES.get(cid) or (None,))[0]
    exact = claimed or (alias if alias in (page, listed) else None)
    if exact:
        same = _sequence(mine) == _sequence(exact)
        if mine != exact and (not same or ("-" in exact and "-" not in mine)):
            return exact, ("certified-list" if exact == listed else "election-page")
        return None, None
    if listed and not listed.isupper():
        if _display_key(listed) != _display_key(mine) and not _drops_hyphen(mine, listed):
            return listed, "certified-list"
        return None, None
    if not page or page == mine or _display_key(page) == _display_key(mine):
        return None, None
    if _sequence(page) == _sequence(mine):
        return (page, "election-page") if "-" in page and "-" not in mine else (None, None)
    ours, theirs = _tokens(mine), _tokens(page)
    if (len(ours) >= 2 and len(theirs) >= 2 and ours[-1] == theirs[-1]
            and _goes_by(theirs[:-1], ours[:-1], mine)):
        return page, "election-page"
    return None, page if _words(page) != _words(mine) else None


_NICKNAME_MARKS = re.compile(r"\(([^()]+)\)|\"([^\"]+)\"|'([^']+)'")


def _goes_by(page_given, filed_given, filed):
    """Is the page's given name the one a filer goes by - the short form of
    the filed first name ("Bob" for Robert), a later given name or its short
    form ("Ashtyn Kennedy" for KENNEDY, KIMBERLY ASHTYN; "Jay Feely" for
    FEELY, THOMAS JAMES), or the nickname the filing itself brackets
    ("J.D. Ford" for "JAMES (J.D.) DAVID FORD")? Never the formal form of a
    filed nickname: "Matthew Dunlap" for MATT."""
    if not page_given or not filed_given or page_given[0] == filed_given[0]:
        return False
    for match in _NICKNAME_MARKS.finditer(filed or ""):
        nick = _tokens(next(g for g in match.groups() if g) + " x")[:-1]
        if nick and nick == page_given:
            return True
    first = page_given[0]
    if len(first) < 2:
        return False
    if _shorter_given(first, filed_given[0]):
        return True
    return any(len(g) >= 2 and (first == g or _shorter_given(first, g))
               for g in filed_given[1:])


def apply_cache(profiles, cache, field=None):
    """Set ``raceStatus`` on every filed candidate the results name.

    Nothing is removed. A candidate the page says lost keeps their profile and
    gains a status the page can badge and hide behind a toggle. *field*, the
    FEC register, lets a name be settled only when no other filer has it.
    """
    if not cache:
        return 0
    cache["unclear"] = []
    _claim_unmatched(profiles, cache.get("races", {}), field)
    by_id, party_of, article_of, label_of, unsure = {}, {}, {}, {}, set()
    about_of, site_of = {}, {}
    races = cache.get("races", {})
    for rid, race in races.items():
        for cid, status in race.get("status", {}).items():
            by_id[cid] = (rid, status)
        party_of.update(race.get("party") or {})
        article_of.update(race.get("article") or {})
        about_of.update(race.get("about") or {})
        site_of.update(race.get("site") or {})
        label_of.update(race.get("label") or {})
        unsure.update(race.get("unsure") or [])
    from .races import race_id as seat_id, seat_label

    applied = 0
    for profile in profiles:
        candidate_id = profile.get("fecCandidateId")
        if candidate_id not in by_id and profile.get("id") in by_id:
            candidate_id = profile["id"]     # matched through a roster alias
        if candidate_id and candidate_id in by_id:
            rid, status = by_id[candidate_id]
            race = races.get(rid) or {}
            if (status == WITHDRAWN and profile.get("isCandidate")
                    and candidate_id not in (race.get("certifiedIds") or {})
                    and race.get("source") not in ("qualified", OFFICE)):
                # (A list's withdrawal - the qualified list's, under its own
                # race or the office's results - is the office's word.)
                # "Withdrawn" is the page's reading of a primary winner it
                # does not find on its November ballot. If that ballot names
                # someone who may be them - a letter apart, another form of
                # the name - the absence is not established (rule 62).
                november = [n for n in _maybe_named(profile, race)
                            if (race.get("unmatched") or {}).get(n) in NOVEMBER]
                if november:
                    cache["unclear"].append((profile["name"], rid, november))
                    profile["maybeNamed"] = november
                    continue
            profile["raceStatus"] = status
            profile["raceStatusRace"] = rid
            late = race.get("decidedIn") or {}
            if status in (ELECTED, DEFEATED) and candidate_id in (late.get("ids") or ()):
                # Decided in the December round, said in its words
                # (KYC.decidedRound): {date, open}.
                profile["raceStatusDecided"] = {"date": late["date"], "open": bool(late.get("open"))}
            kind = election_law.all_party_primary(*election_law.office_of(rid))
            if kind and status in NOVEMBER:
                # Through to November from an all-party primary: the page
                # says "advanced", never "won" or "renominated". Kept on a
                # decided status too, which no word reads: the race was
                # all-party whoever won it, and the render suite's rewind to
                # the campaign reads it back.
                profile["allPartyPrimary"] = kind[0]
            _source_of(profile, races.get(rid), candidate_id)
            ballot_name, via = _ballot_name(profile, race, candidate_id)
            if ballot_name:
                # The name on the ballot: "Lisa Carlquist", not the FEC's
                # reversed "Carlquist Lisa"; "Max Ganorkar", whose filing
                # says Mahesh; Alaska's "Daniel J. Sullivan Jr.". The filed
                # form stays searchable, and the page says "files with the
                # FEC as" it (PERSONA-20).
                profile["aliases"] = sorted(set(profile.get("aliases") or []) | {profile["name"]})
                profile["fecName"] = profile["name"]
                profile["name"] = ballot_name
                profile["nameVia"] = via
            elif via and via != profile.get("name"):
                # Another form the page uses - "Matthew Dunlap" for a
                # campaign filed as "Matt Dunlap" - finds them, and is not
                # shown in place of the name they campaign under.
                profile["aliases"] = sorted(set(profile.get("aliases") or []) | {via})
            if candidate_id in about_of and profile.get("source") == "fec-field":
                # The election page's own description of a filed candidate,
                # shown as their background and credited to the page.
                fill_field(profile, "previous_professions", about_of[candidate_id],
                           "election-page")
            if candidate_id in site_of:
                # Not linked yet: a site the page lists is checked for
                # hijacking and dead domains by `enrich` before it is shown.
                profile["electionPageSite"] = site_of[candidate_id]
            if candidate_id in article_of and not profile.get("wikipedia"):
                # A member's title comes from the bioguide mapping; for a
                # filed candidate the ballot's own link is the authority.
                profile["wikipedia"] = article_of[candidate_id]
                profile["wikipediaVia"] = "election-page"
            if candidate_id in party_of:
                profile["ballotParty"] = party_of[candidate_id]
                # The FEC record's party is what the person typed when they
                # first filed; the ballot line is what voters will see. For a
                # filed candidate the ballot wins, and the original stays on
                # the profile. A roster row that disagrees is reported by
                # ``validate`` for a person to correct.
                label = BALLOT_LABELS.get(party_of[candidate_id])
                if (label is None and profile.get("source") == "fec-field"
                        and party_key(profile.get("party")) in _NAMELESS_PARTY):
                    # The FEC says only "Other"; the ballot names the party.
                    # Joseph Tache is the Party for Socialism and Liberation's
                    # Senate nominee in Massachusetts, and the page called him
                    # "Other" beside a badge reading "Nominee - Party for
                    # Socialism and Liberation line".
                    label = ballot_line(profile.get("name"), profile.get("party"),
                                        party_of[candidate_id], label_of.get(candidate_id))
                if (profile.get("source") == "fec-field" and label
                        and party_key(profile.get("party")) != party_of[candidate_id]):
                    profile["fecParty"] = profile["party"]
                    profile["party"] = label
            if status in NOVEMBER:
                # Shown beside "On the November ballot", or "Elected"; never
                # a new party.
                line = ballot_line(profile.get("name"), profile.get("party"),
                                   party_of.get(candidate_id), label_of.get(candidate_id))
                if line:
                    profile["ballotLine"] = line
            applied += 1
            # A member seated since Election Day in a record seat
            # (``raceRole``): the build has said which race is theirs and
            # which they held; the seat they sit in now says neither.
            if not profile.get("isCandidate") and not profile.get("raceRole"):
                seat = seat_id(profile["chamber"], profile["state"], profile.get("districtNum"))
                if rid != seat:
                    # Named on another seat's ballot: that is the seat they
                    # are contesting, whatever the filing said.
                    profile["contestRaceId"] = rid
                    profile["contestLabel"] = seat_label(rid)
                    if profile.get("seatUp2026"):
                        profile["seekingReelection2026"] = False
                elif status in (NOMINEE, ADVANCED, ELECTED, RUNOFF, DEFEATED, QUALIFIED):
                    # On their own seat's ballot, or were in November. That
                    # outranks a roster status line and a candidacy
                    # elsewhere: Russell Fry lost
                    # South Carolina's special Senate primary and is still the
                    # House nominee for SC-7.
                    profile["contestRaceId"] = None
                    profile["contestLabel"] = None
                    if profile.get("seatUp2026"):
                        profile["seekingReelection2026"] = True
                elif status in (ELIMINATED, WITHDRAWN):
                    # A sitting member who lost the primary is not on the
                    # November ballot, whatever the roster's status column
                    # says. The seat is open in every sense that matters.
                    profile["seekingReelection2026"] = False
        elif (not profile.get("isCandidate") and profile.get("seatUp2026")
              and not profile.get("raceRole")):
            # The page has decided this member's own party's primary, or
            # shows the November ballot, and does not name them: they are not
            # running. The roster said "Active Member" for thirty-nine
            # retiring representatives, and a roster cannot notice a
            # retirement (rule 16). Their name, the snapshot's name and the
            # Wikipedia title all fed the matcher, so an absence is a
            # finding; ``validate`` lists every one so a miss would be seen.
            rid = seat_id(profile["chamber"], profile["state"], profile.get("districtNum"))
            if candidate_id in unsure or profile.get("id") in unsure:
                continue
            if rid in races and decided_for(races[rid], profile.get("party")):
                maybe = _maybe_named(profile, races[rid])
                if maybe:
                    cache["unclear"].append((profile["name"], rid, maybe))
                    if not _all_out(races[rid], maybe):
                        continue
                    # Out whichever reading is right: not named, or named
                    # and beaten. Said as that, never as "not on the
                    # primary ballot".
                    profile["raceStatusUnconfirmed"] = True
                profile["raceStatus"] = UNLISTED
                profile["raceStatusRace"] = rid
                _source_of(profile, races[rid], candidate_id,
                           absent=bool((races[rid].get("certified") or {}).get("complete")))
                profile["seekingReelection2026"] = False
                applied += 1
        elif profile.get("isCandidate"):
            rid = _race_of(profile)
            if rid in races and (races[rid].get("certified") or {}).get("complete"):
                # The state's certified list is the whole November ballot
                # (rule 77), and it does not name them - unless a name on it
                # that matched no filing may be theirs.
                race = races[rid]
                if candidate_id in (race.get("certifiedUnprinted") or {}):
                    # The list names them - a certified write-in, or
                    # Florida's unopposed candidate - and prints them not:
                    # neither "on the November ballot" nor "not on the
                    # state's certified list". Counted as neither; the
                    # page says which and whose list (``unprinted``):
                    # "the results do not name them" was false of Texas's
                    # two declared write-ins for the Senate.
                    profile["ballotUnknown"] = True
                    profile["unprinted"] = {
                        "kind": race["certifiedUnprinted"][candidate_id],
                        "source": (race.get("certified") or {}).get("source", "")}
                    continue
                maybe = [n for n in _maybe_named(profile, race)
                         if (race.get("unmatched") or {}).get(n) in NOVEMBER]
                if maybe:
                    cache["unclear"].append((profile["name"], rid, maybe))
                    profile["maybeNamed"] = maybe
                    continue
                profile["raceStatus"] = UNLISTED
                profile["raceStatusRace"] = rid
                _source_of(profile, race, candidate_id, absent=True)
                applied += 1
                continue
            if candidate_id in unsure and not (rid in races and _maybe_named(profile, races[rid])):
                continue
            # Unsure - a page name fitted them and another filing alike - is
            # still decided when every name that may be them is out: Josh
            # Weil withdrew from Florida's Senate race and, with no status,
            # read as a challenger whose primary had not been held, counted
            # on the ballot. Otherwise they are undecided, as below.
            if rid in races and not _own_contest_decided(races[rid], profile.get("party"), rid) and (
                    (races[rid].get("decided") or {}).get("parties")
                    or set((races[rid].get("status") or {}).values()) & set(NOVEMBER)):
                # The primary has been held - the page decided another
                # party's, or names its nominees (Florida holds no primary
                # for an unopposed one) - but not a contest of theirs: an
                # independent or a minor party's filer the page does not
                # name, such as FL-18's Deva Simmons. Whether they
                # are on the November ballot is not known here (rule 19), and
                # never "the primary has not been held yet". Nor is a minor
                # party's or an unaffiliated filer off it because the page's
                # November table leaves them out: those tables are copied
                # from the major parties' primaries, and Colorado's
                # certified list held seventeen more names than the pages.
                profile["ballotUnknown"] = True
                continue
            if rid in races and decided_for(races[rid], profile.get("party")):
                # A refused match is not an absence: "Max Ganorkar" is the
                # NC-4 Republican nominee and was shown as "Not on the 2026
                # primary ballot" because the FEC files him as Mahesh.
                maybe = _maybe_named(profile, races[rid])
                if maybe:
                    cache["unclear"].append((profile["name"], rid, maybe))
                    if not _all_out(races[rid], maybe):
                        # A name the page puts on the ballot may be them.
                        # Undecided, and counted once, as that name
                        # (races.build).
                        profile["maybeNamed"] = maybe
                        continue
                    # J.D. Scholten withdrew and Trey Trainor lost; with no
                    # status at all they read as still running. Whichever
                    # reading is right, they are off the November ballot,
                    # and the page says exactly that.
                    profile["raceStatusUnconfirmed"] = True
                elif _given_name_kin(profile, races[rid], field, rid):
                    # The page names someone of their first name, unique in
                    # the race, who lost or withdrew: CA-2's "Nicolette
                    # Niman" is Nicolette Hahn, on the June ballot as
                    # Nicolette Hahn Niman. Not a match - nothing is
                    # claimed - but "Not on the 2026 primary ballot" may be
                    # false, and "not on the November ballot" is true
                    # whichever reading is right.
                    profile["raceStatusUnconfirmed"] = True
                profile["raceStatus"] = UNLISTED
                _source_of(profile, races[rid])
                applied += 1
    return applied


_MAJOR = ("democratic", "republican")


def _own_contest_decided(race, party, rid=""):
    """Has the page settled the contest this filer was in?

    As :func:`decided_for`, except that a November table alone does not
    settle a minor party's or an unaffiliated filer: such a party holds no
    primary the page tabulates, and a November table copied from the major
    parties' primaries leaves its people out. Their absence from it is
    "ballot status not known", never "not on the ballot" (rule 19).
    """
    decided = race.get("decided")
    if decided is None:
        return True
    parties = set(decided.get("parties") or [])
    key = party_key(party)
    if "all" in parties or key in parties:
        return True
    if decided.get("general") and election_law.all_party_primary(*election_law.office_of(rid)):
        # California's, Washington's and Alaska's primaries hold every
        # filer whatever the party: a November table there is the result
        # of everyone's contest. CA-2's Nicolette Hahn, No Party
        # Preference, ran in it and lost.
        return True
    return bool(decided.get("general")) and key in _MAJOR


def _given_name_kin(profile, race, field, rid):
    """Off-ballot page names that share this person's first name and that
    nobody else in the race could be: one only weakens an "unlisted"."""
    from .candidates import display_name

    names = [n for n in (profile.get("name"), profile.get("filedName")) if n]
    firsts = {(_tokens(display_name(n) if "," in n else n) or [""])[0] for n in names}
    firsts = {f for f in firsts if len(f) >= 3}
    if not firsts:
        return []
    unmatched = race.get("unmatched") or {}
    kin = [n for n in unmatched if len(_tokens(n)) >= 2 and _tokens(n)[0] in firsts]
    if len(kin) != 1 or unmatched[kin[0]] not in (ELIMINATED, WITHDRAWN):
        return []
    from .candidates import race_id
    mine = {profile.get("fecCandidateId")} | set(profile.get("otherFecIds") or [])
    for row in (field or {}).get("candidates", []) if isinstance(field, dict) else []:
        if row.get("candidate_id") in mine or race_id(row) != rid:
            continue
        if (_tokens(display_name(row.get("name"))) or [""])[0] in firsts:
            return []                 # another filer has that first name
    return kin


def _source_of(profile, race, cid=None, absent=False):
    """Where a status came from, when it is not a results page: a state's
    qualified list (kyc/qualified.py), or its certified list of November
    candidates (kyc/certified.py) where that list set the status or the
    person is absent from it. The page credits it, not Wikipedia."""
    race = race or {}
    if race.get("source") == "qualified":
        profile["raceStatusSource"] = "qualified"
        return
    if race.get("source") == OFFICE:
        # The office's results set who won, lost or went to the runoff, in the
        # words the page credits them with (unofficial until the canvass);
        # who withdrew, or was never on the ballot, is still its qualified
        # list's word (rule 64).
        status = profile.get("raceStatus")
        if not absent and status in (ELECTED, DEFEATED, RUNOFF):
            profile["raceStatusSource"] = OFFICE
            profile["raceStatusSourceName"] = (race.get("office") or {}).get("source") or ""
        else:
            profile["raceStatusSource"] = "qualified"
        return
    # A winner, or a loser, the national summary called (rule 63's national
    # route): its source is that summary, which gives no count, never the
    # state's page, which had none (rule 19). Asked before the certified list:
    # a minor-party nominee the list prints and the page's table left off reads
    # "defeated" only because of the call, and was credited to "Wikipedia's
    # election results page" (six Texans, PR #220 review). The list stays the
    # source of whom it leaves off or holds as on the ballot.
    # Where the state's page, read the same day, gave counts that put the same
    # person first and named no winner, the credit says so ("national-counts").
    if (cid and not absent and race.get("calledBy") == CALLED_NATIONAL
            and (race.get("status") or {}).get(cid) in (ELECTED, DEFEATED)):
        profile["raceStatusSource"] = ("national-counts"
                                       if (race.get("national") or {}).get("pageCounts")
                                       else "national")
        return
    certified = race.get("certified") or {}
    if certified and (absent or cid in (race.get("certifiedIds") or {})):
        profile["raceStatusSource"] = "certified"
        profile["raceStatusSourceName"] = certified.get("source", "")


def _all_out(race, names):
    """True when every page name that may be this person is off the ballot."""
    unmatched = race.get("unmatched") or {}
    return all(unmatched.get(name) in OFF_BALLOT for name in names)


def _party_label(key, spelled=None):
    """A party to show beside a name: the page's own minor-party label, or
    the name of a party key it knows; "" when it knows none."""
    if spelled:
        return spelled
    return LINE_LABELS.get(key or "", "")


BALLOT_LABELS = {"democratic": "Democrat", "republican": "Republican",
                 "libertarian": "Libertarian", "green": "Green",
                 "independent": "Independent"}
# FEC party fields that name no party, which the ballot's own label replaces.
_NAMELESS_PARTY = ("other", "oth", "unknown", "none", "")


def decided_for(race, party):
    """Has the page settled the contest this person was in?

    True when it carries the general-election ballot, or a marked winner for
    a nonpartisan primary or for this person's own party's primary. A cache
    written before coverage was recorded answers yes for everyone, which is
    what it always did.
    """
    decided = race.get("decided")
    if decided is None:
        return True
    if decided.get("general"):
        return True
    parties = set(decided.get("parties") or [])
    return "all" in parties or party_key(party) in parties


def on_ballot(profile):
    """True unless the primary has settled this person out of the race."""
    return profile.get("raceStatus") not in OFF_BALLOT


def results_source_url(race):
    """The address of the page a race's statuses were read from: the
    Secretary of State's Candidate Inquiry for a ballot read from its
    qualified list, else the Wikipedia results page the cache names, or
    ``None`` when it names none."""
    import urllib.parse

    if (race or {}).get("source") == "qualified":
        from .qualified import PORTAL
        return PORTAL
    if (race or {}).get("source") == OFFICE:
        from .la_results import PAGE
        return PAGE
    title = str((race or {}).get("page") or "").strip()
    if not title:
        return None
    return "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def race_summary(cache, race_id):
    """``{"nominees": n, "eliminated": n, "withdrawn": n, ...}`` or ``None``.

    ``otherNominees`` names everyone the page puts on the November ballot
    whom no filing matched, before and after the count; ``otherElected``,
    ``otherDefeated`` and ``otherRunoff`` say which of them won, lost, or are
    in a runoff."""
    race = (cache or {}).get("races", {}).get(race_id)
    if not race:
        return None
    counts = {NOMINEE: 0, ELIMINATED: 0, WITHDRAWN: 0, ADVANCED: 0,
              ELECTED: 0, DEFEATED: 0, RUNOFF: 0, QUALIFIED: 0}
    for status in race.get("status", {}).values():
        counts[status] = counts.get(status, 0) + 1
    unmatched = race.get("unmatched") or {}
    if isinstance(unmatched, list):        # a cache written before statuses were kept
        unmatched = {}
    summary = _race_summary(race, counts, unmatched)
    if race.get("calledBy") == CALLED_NATIONAL:
        # Whether the state's page, read with the national summary, counted the
        # winner ahead (true) or gave no count (false): the credit says which.
        summary["nationalCounts"] = bool((race.get("national") or {}).get("pageCounts"))
    return summary


def _race_summary(race, counts, unmatched):
    """:func:`race_summary`'s fields every race carries."""
    return {"nominees": counts[NOMINEE], "eliminated": counts[ELIMINATED],
            "withdrawn": counts[WITHDRAWN], "advanced": counts[ADVANCED],
            "elected": counts[ELECTED], "defeated": counts[DEFEATED], "runoff": counts[RUNOFF],
            "qualified": counts[QUALIFIED],
            # The race's ballot is a state's qualified list, not a result.
            "fromQualifiedList": race.get("source") == "qualified",
            # Or its result is the state election office's own (rule 64):
            # credited to it, and unofficial until its canvass where it says
            # so (kyc/la_results.py).
            "fromOfficeResults": race.get("source") == OFFICE,
            "officeResults": ({k: (race.get("office") or {}).get(k)
                               for k in ("source", "official", "read")}
                              if race.get("source") == OFFICE else None),
            # Where a reader checks it (TRUST-06): the results page the
            # statuses were read from, by the title the cache holds (rule 32),
            # or the Secretary of State's list a qualified ballot came from.
            "sourceUrl": results_source_url(race),
            # How its winner was called (rule 63), and where the national
            # summary is, at the revision read, for a winner called from it.
            "calledBy": race.get("calledBy") or None,
            "nationalUrl": ((race.get("national") or {}).get("url") or None)
            if race.get("calledBy") == CALLED_NATIONAL else None,
            # Who certified the November ballot, where a state's list was
            # read (rule 77), and the party of each name with no profile.
            "certifiedBy": (race.get("certified") or {}).get("source") or None,
            "certifiedAsOf": (race.get("certified") or {}).get("fetched") or None,
            "certifiedComplete": bool((race.get("certified") or {}).get("complete")),
            # One vocabulary beside every name: "Libertarian", whether the
            # list printed "Libertarian Party" or "Libertarian Party of
            # Florida", as the cards beside them say.
            "otherParties": {n: list_party_words(p)
                             for n, p in sorted((race.get("unmatchedParty") or {}).items())
                             if unmatched.get(n) in NOVEMBER and list_party_words(p)},
            "otherNominees": sorted(n for n, st in unmatched.items() if st in NOVEMBER),
            "otherElected": sorted(n for n, st in unmatched.items() if st == ELECTED),
            "otherDefeated": sorted(n for n, st in unmatched.items() if st == DEFEATED),
            "otherRunoff": sorted(n for n, st in unmatched.items() if st == RUNOFF)}
