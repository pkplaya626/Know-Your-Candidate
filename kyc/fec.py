"""Campaign finance from the FEC's OpenFEC API.

Campaign finance is one of the project's four stated pillars, yet 67% of
sitting members had no receipts figure at all. This fills that gap from the
authoritative source and records where every number came from.

An API key is required. Get a free one at https://api.data.gov/signup/ and
export it::

    export FEC_API_KEY=...            # Linux/macOS
    $env:FEC_API_KEY = "..."          # PowerShell

Without a key the module falls back to ``DEMO_KEY``, which the FEC rate-limits
to a handful of requests per hour - enough to try it out, not enough to fill
594 profiles. Results are cached in ``candidate_profiles_site/data/finance.json``
so a run resumes exactly where the previous one stopped.

    python build_profile_site.py finance --limit 50
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.open.fec.gov/v1"
CACHE_PATH = os.path.join("candidate_profiles_site", "data", "finance.json")
CYCLE = 2026

_UA = {"User-Agent": "know-your-candidate/2.1 (open-source civic data project)"}
_TIMEOUT = 30
_GAP = 0.4  # be polite; the documented limit is 1000/hour on a real key


class FecError(RuntimeError):
    pass


ENV_FILE = ".env"


def _key_from_env_file(root="."):
    """Read ``FEC_API_KEY`` from a local ``.env``, if there is one.

    A convenience so the key can live in one gitignored file instead of a
    shell profile. ``.gitignore`` already covers ``*.env``; there is a test
    that asserts it, because committing an API key is the kind of mistake
    that is trivial to make once and permanent afterwards.
    """
    path = os.path.join(root, ENV_FILE)
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                name, _, value = line.partition("=")
                if name.strip() == "FEC_API_KEY":
                    return value.strip().strip("'\"")
    except OSError:
        return ""
    return ""


def api_key(root="."):
    """The FEC key: the environment first, then ``.env``, then ``DEMO_KEY``."""
    return (
        os.environ.get("FEC_API_KEY", "").strip()
        or _key_from_env_file(root)
        or "DEMO_KEY"
    )


def using_demo_key(root="."):
    return api_key(root) == "DEMO_KEY"


def fetch_pages(path, params, sort, per_page=100, pause=0.25):
    """Every row of a paginated OpenFEC endpoint, in a stable order.

    The API pages with LIMIT/OFFSET, so each page request sorts afresh. Over a
    sort key with ties - "-receipts", where 1,386 House filers share $0 - the
    tied rows come back in a different order on every request: some appear on
    two pages and as many on none. One 2026 field fetch returned 3,754 rows of
    which only 3,342 were distinct, and Rhode Island's Senate primary went
    missing from the 243-row election calendar the same way. *sort* must
    therefore end in a key that is unique per row. Returns ``(rows, count)``,
    the count being the API's own total, for the caller to check against.
    """
    rows, page, count = [], 1, None
    while True:
        payload = _get(path, dict(params, per_page=per_page, page=page, sort=list(sort)))
        results = payload.get("results") or []
        rows.extend(results)
        pagination = payload.get("pagination") or {}
        if count is None:
            count = pagination.get("count", 0)
        if not results or page >= pagination.get("pages", 1):
            break
        page += 1
        time.sleep(pause)
    return rows, count


# Requests are spaced to stay under the key's own limit. The key reports it in
# X-RateLimit-Limit: 60 a minute, not the 1,000 an hour the docs suggest. A
# local run kept under it only because home latency held requests near one a
# second; on a GitHub runner `finance --refresh` sent 61 in well under a minute,
# was cut off with HTTP 429, and the field fetch after it failed outright.
RATE_WINDOW = 60.0
_RATE = {"interval": 1.05, "last": 0.0}


def _learn_limit(headers):
    """Widen the spacing if the key's advertised limit calls for it."""
    try:
        limit = int((headers or {}).get("X-RateLimit-Limit") or 0)
    except (TypeError, ValueError):
        return
    if limit > 0:
        _RATE["interval"] = max(_RATE["interval"], RATE_WINDOW / limit * 1.05)


def _pace(now=time.monotonic, sleep=time.sleep):
    wait = _RATE["last"] + _RATE["interval"] - now()
    if wait > 0:
        sleep(wait)
    _RATE["last"] = now()


def _retry_after(exc):
    """Seconds a 429 asks us to wait; the whole window when it does not say."""
    value = (getattr(exc, "headers", None) or {}).get("Retry-After")
    try:
        return max(1.0, float(value))
    except (TypeError, ValueError):
        return RATE_WINDOW


def _get(path, params, retries=4):
    params = dict(params, api_key=api_key())
    # doseq: several OpenFEC parameters are repeatable (office=H&office=S).
    # Without it a list is encoded as its Python repr and the API returns 422.
    url = f"{API_ROOT}{path}?{urllib.parse.urlencode(params, doseq=True)}"
    delay = 1.5
    last = None
    for attempt in range(retries):
        wait = delay
        try:
            _pace()
            req = urllib.request.Request(url, headers=_UA)
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as response:
                _learn_limit(response.headers)
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429:
                if using_demo_key():
                    raise FecError(
                        "FEC rate limit hit on DEMO_KEY. Set FEC_API_KEY to a free "
                        "key from https://api.data.gov/signup/ to continue."
                    ) from exc
                # A short backoff never outlasted the window; wait it out.
                _learn_limit(exc.headers)
                wait = _retry_after(exc)
            elif exc.code not in (500, 502, 503, 504):
                raise FecError(f"FEC {exc.code} for {path}") from exc
        except Exception as exc:
            last = exc
        if attempt < retries - 1:
            time.sleep(wait)
            delay *= 2
    raise FecError(f"FEC request failed: {path} ({last})")


def _surname(name):
    parts = [p for p in re.sub(r"[^\w\s-]", "", str(name)).split() if p]
    return parts[-1].lower() if parts else ""


def find_candidate(name, state, chamber, cycle=CYCLE):
    """Best FEC candidate record for a person, or ``None``.

    The FEC files people under their legal name - Ashley Hinson appears as
    "ARENHOLZ, ASHLEY HINSON" - so the surname must appear somewhere in the
    filed name rather than matching it exactly.
    """
    office = "S" if "Senate" in chamber else "H"
    params = {
        "q": name,
        "office": office,
        "election_year": cycle,
        "per_page": 10,
        "sort": "-first_file_date",
    }
    if state and state != "N/A":
        params["state"] = state

    payload = _get("/candidates/search/", params)
    surname = _surname(name)

    for result in payload.get("results", []):
        filed = str(result.get("name", "")).lower()
        if surname and surname in filed:
            return {
                "candidate_id": result.get("candidate_id"),
                "filed_name": result.get("name"),
                "office": result.get("office"),
                "state": result.get("state"),
                "party": result.get("party"),
            }
    return None


# The single definition of "how much has this person raised". The FEC reports
# a candidate's money two ways: per two-year cycle, and per *election period*
# (election_full), which runs from the end of their last election for this
# office to the next one. A House election period is normally the two-year
# cycle; a Senate one is the whole six-year term. The field endpoint,
# /candidates/totals/?election_year=2026, returns election-period totals, and
# so do the FEC's own candidate pages. The per-candidate endpoint defaults to
# election_full=false - the two-year cycle - so it measured Chris Coons over
# 2025-26 ($4,168,081) while the field query beside it measured the 2026
# election period from 2021 ($6,897,138 for Coons himself). An incumbent and a
# challenger shown side by side were counted over different periods, and
# nothing on the page said so. Every figure now comes from the election period.
ELECTION_FULL = {"election_full": "true", "sort": "-cycle", "per_page": 100}

# What a finance record measured. Records cached before the election-period
# lookup carry no ``election_year``: they are two-year cycle totals, and the
# page says so rather than relabelling them.
PERIOD_ELECTION = "election"
PERIOD_CYCLE = "cycle"


def election_row(rows, election_year=CYCLE):
    """``(year, row)`` for the next election at or after *election_year*.

    Someone on the 2026 ballot gets their 2026 period, which is exactly what
    the field endpoint reports for them. A senator next up in 2028 or 2030 has
    no 2026 period at all; the honest figure is the period they are raising
    in now, and the profile says which election it is for. A period for an
    election already held is never used: 2024 receipts on a 2026 page read as
    current money (rule 19). ``None`` when there is no such period.
    """
    best = None
    for row in rows:
        try:
            year = int(row.get("candidate_election_year"))
        except (TypeError, ValueError):
            continue
        if year >= election_year and (best is None or year < best[0]):
            best = (year, row)
    return best


def totals(candidate_id, election_year=CYCLE):
    """Receipts/disbursements/cash for one candidate's election period.

    See :data:`ELECTION_FULL`. ``election_year`` is not a filter on this
    endpoint - it returns every period whatever it is given, and
    ``cycle=2026`` with ``election_full`` returns nothing for a senator next
    up in 2028 - so the period is chosen here by :func:`election_row`.
    """
    payload = _get(f"/candidate/{candidate_id}/totals/", dict(ELECTION_FULL))
    picked = election_row(payload.get("results") or [], election_year)
    if not picked:
        return None
    year, row = picked
    return {
        "election_year": year,
        "coverage_start": (row.get("coverage_start_date") or "")[:10],
        "receipts": row.get("receipts"),
        "disbursements": row.get("disbursements"),
        "cash_on_hand": row.get("last_cash_on_hand_end_period"),
        "individual_contributions": row.get("individual_contributions"),
        "pac_contributions": row.get("other_political_committee_contributions"),
        "party_contributions": row.get("political_party_committee_contributions"),
        "self_funding": row.get("candidate_contribution"),
        # The rest of what the FEC counts as receipts. Without them the
        # shares were of four categories only, and Jefferson Shreve's
        # $2,000,000 loan to his own campaign - 79% of his receipts - left
        # him reading "PACs 70%".
        "candidate_loans": row.get("loans_made_by_candidate"),
        "other_loans": row.get("all_other_loans"),
        "transfers": row.get("transfers_from_other_authorized_committee"),
        "offsets": row.get("offsets_to_operating_expenditures"),
        "other_receipts": row.get("other_receipts"),
        "coverage_end": (row.get("coverage_end_date") or "")[:10],
    }


# --------------------------------------------------------------------- cache

def profile_key(profile):
    """Cache key: the roster spelling, state and chamber.

    ``rosterName`` is set only where the displayed name was replaced by the
    one the member goes by ("C. Franklin" shows as Scott Franklin); keying on
    the roster spelling keeps the cached filing attached to the same person
    instead of reading as "nobody has looked".

    A filer from the FEC's register is keyed on their candidate id (rule 17):
    the field holds people who share a name and a state, and their money is
    looked up by that id alone (:func:`resolve_field`).
    """
    if profile.get("source") == "fec-field" and profile.get("fecCandidateId"):
        return f"fec:{profile['fecCandidateId']}"
    name = profile.get("rosterName") or profile["name"]
    return f"{name.lower()}|{profile['state']}|{'S' if 'Senate' in profile['chamber'] else 'H'}"


def load_cache(root="."):
    path = os.path.join(root, CACHE_PATH)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (ValueError, OSError):
        return {}


def save_cache(cache, root="."):
    path = os.path.join(root, CACHE_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(cache, handle, indent=1, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def known_ids(snapshot, active_ids=None, record=None):
    """``{bioguide: fec_candidate_id}`` from the authoritative membership.

    ``congress-legislators`` records the FEC candidate id for 537 of the 539
    sitting members, already scoped to the seat they currently hold. Using it
    removes the name search for every incumbent, which is where the risk
    lives: the FEC files people under their legal name - Ashley Hinson appears
    as "ARENHOLZ, ASHLEY HINSON" - so matching is fuzzy by necessity, and a
    fuzzy match that lands on the wrong person puts someone else's money on a
    profile without anything looking wrong.

    *active_ids* is the set of candidate ids the FEC lists for the current
    cycle. Fifteen members carry more than one id, and simply taking the first
    was wrong for four of them: Glenn Ivey's committee for this cycle is his
    second id, so the lookup asked about a committee with no 2026 activity and
    the profile reported "No filing this cycle" while $674,406 sat under the
    other one. An old committee id looks exactly as authoritative as a current
    one, which is why the cycle has to be the tie-breaker.

    *record*, the frozen race record, covers a record incumbent who has left
    and so is not in the snapshot: their ids for the chamber of the seat they
    held, as the record kept them. Without it their money would be looked
    up by a name search.
    """
    people = list((snapshot or {}).get("legislators", []))
    sitting = {p["bioguide"] for p in people}
    for rid, inc in ((record or {}).get("incumbents") or {}).items():
        if inc and inc["bioguide"] not in sitting:
            people.append({"bioguide": inc["bioguide"],
                           "fec": [i for i in inc.get("fec") or [] if i[:1] == rid[:1]]})
    ids = {}
    for person in people:
        candidate_ids = person.get("fec") or []
        if not candidate_ids:
            continue
        if active_ids:
            live = [i for i in candidate_ids if i in active_ids]
            if live:
                ids[person["bioguide"]] = live[0]
                continue
        ids[person["bioguide"]] = candidate_ids[0]
    return ids


def resolve_all(profiles, root=".", limit=None, refresh=False, snapshot=None,
                active_ids=None, log=print, record=None):
    """Look up finance totals, resuming from the cache.

    Requests are sequential and rate-limited on purpose; the FEC key allows
    1000 requests an hour. A profile with a known FEC id costs one request
    instead of two, so passing *snapshot* roughly halves a full run as well as
    making it exact.
    """
    cache = load_cache(root)
    # A pin fixes WHO a profile is - a filing that both the id lookup and the
    # name search miss - not what they have raised. Pinned records used to be
    # skipped outright, which froze Darline Graham Nordone's July figures
    # through every refresh and left them labelled a two-year total. They are
    # now refreshed like any other record, through the pinned id.
    #
    # A curated candidate carries their FEC id in the roster. A cached record
    # for another id, or for none, was found by an earlier name search and is
    # looked up again through the roster's id.
    def stale(profile):
        record = cache.get(profile_key(profile))
        if record is None:
            return True
        # Read before loans and transfers were: its shares would be of the
        # wrong total, so it is read again (and a run resumes after a stop).
        if record.get("receipts") is not None and "candidate_loans" not in record:
            return True
        roster_id = profile.get("rosterFecId")
        return bool(roster_id) and record.get("candidate_id") != roster_id

    # A filer from the field is looked up by id alone (resolve_field), never
    # through the name search below.
    todo = [p for p in profiles
            if p.get("source") != "fec-field" and (refresh or stale(p))]

    if limit:
        todo = todo[:limit]
    if not todo:
        log(f"  finance: {len(cache)} cached, nothing to look up")
        return cache, {"cached": len(cache)}

    if using_demo_key():
        log("  [warn] using DEMO_KEY - the FEC will throttle after a few requests.")
        log("         Set FEC_API_KEY from https://api.data.gov/signup/ for a full run.")

    authoritative = known_ids(snapshot, active_ids, record)
    if authoritative:
        covered = sum(1 for p in todo if p["id"] in authoritative or p.get("rosterFecId"))
        log(f"  finance: {covered} of {len(todo)} have an authoritative FEC id")

    log(f"  finance: looking up {len(todo)} profile(s) ...")
    found = stopped = by_id = 0

    # A full run is several hundred requests over several minutes. The cache
    # used to be written once at the end, so the documented promise that a run
    # "resumes exactly where the previous one stopped" only held for a clean
    # rate-limit stop - a Ctrl-C or a dropped connection threw the whole run
    # away. Checkpointing costs one small write per 25 lookups.
    CHECKPOINT = 25

    for done, profile in enumerate(todo, start=1):
        key = profile_key(profile)
        pinned = cache.get(key) if (cache.get(key) or {}).get("pinned") else None
        try:
            if pinned:
                match = {"candidate_id": pinned["candidate_id"], "via": "pinned"}
            elif profile.get("rosterFecId"):
                match = {"candidate_id": profile["rosterFecId"], "via": "roster"}
                by_id += 1
            else:
                candidate_id = authoritative.get(profile["id"])
                if candidate_id:
                    match = {"candidate_id": candidate_id, "via": "congress-legislators"}
                    by_id += 1
                else:
                    match = find_candidate(
                        profile["name"], profile["state"], profile["chamber"]
                    )
                    time.sleep(_GAP)
                    if match:
                        match["via"] = "fec-search"

            if not match:
                cache[key] = {"found": False, "name": profile["name"]}
                continue

            figures = totals(match["candidate_id"])
            time.sleep(_GAP)
            if pinned:
                # The pin and its note stay; only the figures move. An empty
                # answer for a pinned id discards nothing (rule 8).
                if figures:
                    cache[key] = {**pinned, **figures, "found": True}
                    found += 1
            else:
                cache[key] = {
                    "found": bool(figures),
                    "name": profile["name"],
                    **match,
                    **(figures or {}),
                }
                if figures:
                    found += 1
        except FecError as exc:
            log(f"  [stop] {exc}")
            stopped = 1
            break
        except KeyboardInterrupt:
            log(f"  [stop] interrupted after {done} of {len(todo)}")
            stopped = 1
            break

        if done % CHECKPOINT == 0:
            save_cache(cache, root)
            log(f"    {done}/{len(todo)} looked up ({found} with totals)")

    save_cache(cache, root)
    hits = sum(1 for r in cache.values() if r.get("receipts") is not None)
    log(f"  finance: {hits}/{len(cache)} cached profiles have FEC totals"
        + (f" ({by_id} matched by authoritative id)" if by_id else ""))
    return cache, {"cached": len(cache), "found": found, "stopped": stopped,
                   "by_id": by_id}


# On ``--refresh`` a challenger's own totals are read again once they are this
# many days old, at most FIELD_PER_RUN a run, oldest first. Re-reading all
# ~590 every day would more than double the daily refresh's requests; this
# reads each about weekly and spreads the load across the days.
FIELD_STALE_DAYS = 6
FIELD_PER_RUN = 150


def resolve_field(profiles, root=".", refresh=False, limit=None, log=print, today=None):
    """Each filer's own totals, through their candidate id alone.

    The register the field comes from (``/candidates/totals/``) reports only
    itemized individual gifts, so a split built from it would understate
    individual giving (see :mod:`kyc.candidates`). Every challenger still on a
    ballot is looked up here instead, at ``/candidate/{id}/totals/`` - the
    endpoint members' figures come from - so a challenger's funding line is
    read the same way as the incumbent's beside them. One request each,
    paced by :func:`_get` (rule 37); the cache is written every 25, so an
    interrupted run resumes where it stopped.

    Anyone never read (or cached before loans were recorded) is always read.
    ``refresh`` adds the records read :data:`FIELD_STALE_DAYS` or more days
    ago - one with no ``read`` date counts as oldest - up to
    :data:`FIELD_PER_RUN` of them, oldest first.
    """
    import datetime
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    cache = load_cache(root)
    wanted = [p for p in profiles
              if p.get("source") == "fec-field" and p.get("fecCandidateId")]

    def read_on(profile):
        try:
            return datetime.date.fromisoformat(
                (cache.get(profile_key(profile)) or {}).get("read") or "")
        except ValueError:
            return None

    todo = [p for p in wanted if "candidate_loans" not in
            (cache.get(profile_key(p)) or {})]
    if refresh:
        unread = {p["id"] for p in todo}
        stale = [p for p in wanted if p["id"] not in unread
                 and (read_on(p) is None
                      or (today - read_on(p)).days >= FIELD_STALE_DAYS)]
        stale.sort(key=lambda p: read_on(p) or datetime.date.min)
        todo += stale[:FIELD_PER_RUN]
    if limit:
        todo = todo[:limit]
    log(f"  finance: {len(todo)} of {len(wanted)} filers on a ballot to look up")
    found = stopped = 0
    for done, profile in enumerate(todo, start=1):
        candidate_id = profile["fecCandidateId"]
        try:
            figures = totals(candidate_id)
        except FecError as exc:
            log(f"  [stop] {exc}")
            stopped = 1
            break
        except KeyboardInterrupt:
            log(f"  [stop] interrupted after {done} of {len(todo)}")
            stopped = 1
            break
        if figures:
            cache[profile_key(profile)] = {"found": True, "name": profile["name"],
                                           "candidate_id": candidate_id,
                                           "via": "fec-field", "read": today.isoformat(),
                                           **figures}
            found += 1
        if done % 25 == 0:
            save_cache(cache, root)
            log(f"    {done}/{len(todo)} looked up ({found} with totals)")
    save_cache(cache, root)
    log(f"  finance: {found} filers' own totals read")
    return cache, {"found": found, "stopped": stopped, "wanted": len(wanted)}


def period_fields(election_year, start, end):
    """The profile fields that say what period a money figure covers.

    ``financePeriod`` is ``"election"`` for an election-period total, with
    ``financeElection`` naming the election, or ``"cycle"`` for a record
    cached before the election-period lookup, which measured the two-year
    2025-26 cycle. ``financeSince`` is the FEC's own coverage start date and
    is ``None`` when the cache never recorded one - it is not reconstructed
    from the period's nominal start, because a committee's first report can
    begin later than that, or earlier (H0FL01146's 2026 period starts
    2024-10-01).
    """
    fields = {
        "financeSince": (start or "")[:10] or None,
        "financeAsOf": (end or "")[:10] or None,
    }
    try:
        year = int(election_year)
    except (TypeError, ValueError):
        year = None
    if year:
        fields["financePeriod"] = PERIOD_ELECTION
        fields["financeElection"] = year
    else:
        fields["financePeriod"] = PERIOD_CYCLE
        fields["financeCycle"] = CYCLE
    return fields


def _money(value):
    from .normalize import money
    return money(value) if value is not None else None


# Every kind of receipt the FEC's totals report, as (label, cache field(s)).
# Their sum is the receipts figure: contributions (individual, PAC, party,
# the candidate's own) plus loans, transfers from the campaign's other
# committees, and offsets and other receipts. The candidate's own money is
# one line whether given or lent: a loan from the candidate is their money
# in the campaign until it is repaid, and the FEC reports it as theirs - and
# the label says so when a loan is in it (SELF_WITH_LOANS). The labels are
# read by people who do not know the FEC's categories, so each says whose
# money it is: "Transfers" alone did not say from whom.
FUNDING_PARTS = (
    ("Individual", ("individual_contributions",)),
    ("PACs", ("pac_contributions",)),
    ("Party", ("party_contributions",)),
    ("Self-funded", ("self_funding", "candidate_loans")),
    ("Bank and other loans", ("other_loans",)),
    ("Transfers from other committees", ("transfers",)),
    ("Other", ("offsets", "other_receipts")),
)
SELF_WITH_LOANS = "Self-funded (incl. loans)"


def funding(record):
    """``(breakdown, line)`` for one FEC totals record, or ``(None, None)``.

    Each share is of the record's total receipts, never of the categories
    that happened to be read: the first version summed four contribution
    types and called that 100%, so a candidate whose campaign was mostly
    his own loan read as PAC-funded (Jefferson Shreve, IN-6: loans $2,000,000
    of $2,532,230 received, shown as "PACs 70%"). A record cached before the
    loans and transfers were read has no breakdown at all - its shares would
    be of the wrong total - until ``finance --refresh`` reads it again.

    A category can be negative (an adjustment the FEC deducts: Shri
    Thanedar's other receipts are -$774,378 against $2,970,000 of his own
    loans). Negative parts are left out and the shares are then of the
    positive parts, which add up to more than the receipts figure;
    :func:`funding_base` gives that larger sum so the page can say what the
    shares are of. Shares of the net figure would add up to more than 100%.
    """
    if "candidate_loans" not in record:
        return None, None
    parts = {}
    for label, fields in FUNDING_PARTS:
        amount = sum(float(record.get(f) or 0) for f in fields)
        if label == "Self-funded" and float(record.get("candidate_loans") or 0) > 0:
            label = SELF_WITH_LOANS
        if amount > 0:
            parts[label] = round(amount, 2)
    if not parts:
        return None, None
    total = float(record.get("receipts") or 0)
    # Refunds can leave a category above the net total; never show a share
    # of a total smaller than its parts.
    total = max(total, sum(parts.values()))

    def share(amount):
        ratio = amount / total
        return "<1%" if ratio < 0.005 else f"{ratio:.0%}"

    line = ", ".join(f"{label} {share(amount)}"
                     for label, amount in sorted(parts.items(), key=lambda kv: -kv[1]))
    return parts, line


def funding_base(record, parts):
    """The sum the shares are of, when it is not the receipts figure: the
    positive parts, where adjustments brought the net total below them.
    ``None`` when the shares are of the receipts shown beside them."""
    if not parts:
        return None
    receipts = float(record.get("receipts") or 0)
    gross = round(sum(parts.values()), 2)
    return gross if gross - receipts >= 0.01 else None


def totals_by_candidate_id(cache):
    """``{candidate id: record}`` over every record in the finance cache that
    holds figures, whatever key it is cached under: a filer's (``fec:<id>``)
    and a member's or curated row's (name, state and chamber) alike. Where
    two records carry one id, the one read through the later date stands,
    then the first key in order, so a build is the same every time."""
    out = {}
    for key in sorted(cache):
        record = cache[key]
        if not isinstance(record, dict):
            continue
        fid = record.get("candidate_id")
        if not fid or record.get("receipts") is None:
            continue
        held = out.get(fid)
        if held is None or (record.get("coverage_end") or "") > (held.get("coverage_end") or ""):
            out[fid] = record
    return out


def apply_cache(profiles, cache):
    """Overlay FEC figures onto profiles, replacing roster estimates."""
    from .normalize import NO_FILING, NOT_READ_NEW_TERM, STATUS_LABELS, UNKNOWN

    from .record import seated_since_election

    applied = checked = 0
    by_id = totals_by_candidate_id(cache)
    for profile in profiles:
        record = cache.get(profile_key(profile)) or {}
        own_id = False
        if record.get("receipts") is None and seated_since_election(profile):
            # A winner Congress seats is a member, keyed by name, state and
            # chamber, which the finance step has not read yet: the 2026
            # campaign's own totals, read under any of their FEC ids (rule
            # 17), are theirs still. "Raised No data" stood in January over
            # filings that raised millions a week before (the review of PR
            # #227). The totals are found by the id whatever key holds them:
            # a curated Senate row's are keyed by the name it ran under
            # ("andy barr|KY|S"), which the seated member's roster spelling
            # ("Garland Barr") never meets, and looked up under "fec:" alone
            # the page said this site held no totals for three campaigns
            # whose totals it held (the review of PR #229).
            for fid in [profile.get("fecCandidateId"), *(profile.get("otherFecIds") or [])]:
                if fid and fid in by_id:
                    record = by_id[fid]
                    own_id = True
                    break
            if record.get("receipts") is None and not record.get("candidate_id"):
                # No record this site holds carries any of their FEC ids
                # with figures: said as that, never "No data" (rule 19).
                # Their funding box says the same, not a second absence
                # beside it ("No data"), unless it holds something real.
                quality = profile.setdefault("quality", {})
                for field in ("receipts", "disbursements", "funding_sources"):
                    if field == "funding_sources" and quality.get(field) not in (UNKNOWN, None):
                        continue
                    if field == "funding_sources" and quality.get(field) is None \
                            and profile.get(field) not in (None, "", STATUS_LABELS[UNKNOWN]):
                        continue
                    quality[field] = NOT_READ_NEW_TERM
                    profile[field] = STATUS_LABELS[NOT_READ_NEW_TERM]
                continue
        roster_id = profile.get("rosterFecId")
        # Totals found by the profile's own FEC id are its own: the roster's
        # id is the seat they held before, never a reason to refuse them.
        if roster_id and not own_id and record.get("candidate_id") not in (None, roster_id):
            # Found by an older name search, for a filing the roster says is
            # not this person's. Show nothing until resolve_all looks again.
            continue

        if record.get("receipts") is None and profile.get("source") == "fec-field":
            # A filer's money is the field register's until their own totals
            # are read; an empty answer takes nothing away (rule 8).
            continue
        if record.get("receipts") is None:
            # We identified this person at the FEC and it holds nothing for
            # this cycle. That is a different fact from "nobody has looked",
            # and the reader is entitled to the difference: several sitting
            # members here are running for a *different* seat, so their money
            # is in another committee entirely.
            if record.get("candidate_id") and not record.get("found"):
                # Record the id even with no totals: it is how the FEC field
                # import recognises that this person already has a profile.
                # Omitting it duplicated four sitting members.
                profile["fecCandidateId"] = record["candidate_id"]
                quality = profile.setdefault("quality", {})
                for field in ("receipts", "disbursements"):
                    quality[field] = NO_FILING
                    profile[field] = STATUS_LABELS[NO_FILING]
                profile["financeCycle"] = CYCLE
                profile["hasRealFinance"] = False
                checked += 1
            continue

        profile["receipts"] = _money(record["receipts"])
        profile["disbursements"] = _money(record.get("disbursements"))
        profile["cashOnHand"] = _money(record.get("cash_on_hand"))
        profile["financeSource"] = "FEC"
        profile.update(period_fields(
            record.get("election_year"), record.get("coverage_start"),
            record.get("coverage_end")))
        profile["fecCandidateId"] = record.get("candidate_id")

        breakdown, line = funding(record)
        profile.pop("fundingBreakdown", None)
        profile.pop("fundingBase", None)
        quality = profile.setdefault("quality", {})
        quality.pop("receipts", None)
        quality.pop("disbursements", None)
        if breakdown:
            profile["fundingBreakdown"] = breakdown
            quality.pop("funding_sources", None)
            profile["funding_sources"] = line
            base = funding_base(record, breakdown)
            if base is not None:
                profile["fundingBase"] = _money(base)
        profile["hasRealFinance"] = True
        applied += 1
    return applied
