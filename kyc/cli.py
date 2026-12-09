"""Command-line entry point for the Know Your Candidate pipeline."""

import argparse
import json
import os
import re
import sys

from . import (
    __version__,
    campaigns,
    districts as districts_mod,
    emit,
    fec,
    geo as geo_mod,
    candidates,
    disclosures,
    enrich,
    legislators,
    odds as odds_mod,
    overrides,
    portraits,
    profiles as profiles_mod,
    races as races_mod,
    results as results_mod,
    sources,
    statewide as statewide_mod,
    summary as summary_mod,
    validate,
    voteview,
    voting as voting_mod,
    voting_dates as voting_dates_mod,
)
from .profiles import build_profiles, screen_field
from . import federal as federal_mod
from . import judiciary as judiciary_mod
from . import vacancies as vacancies_mod
from . import ballot_measures as measures_mod
from . import local_measures as local_measures_mod
from . import search_index as search_index_mod
from . import guide_sources as guide_sources_mod
from . import official_share


def _load(args):
    """Read the rosters, or report why we cannot."""
    try:
        raw = sources.load_all(args.root)
    except sources.MissingRosterError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return None
    return raw


def _legislature_links(root):
    """Print what the legislature pages leave off or label otherwise
    (``legislature.link_report``): portraits that are a search engine's
    thumbnail - not yet reported to Open States - or that 'statelegs'
    confirmed missing, members with no page, a page on a party caucus's
    site only, and pages withheld because two members were given one."""
    from . import legislature as legislature_mod
    report = legislature_mod.link_report(root)
    for kind, why, warn in (
            ("thumbnail", "legislator portraits left off, image-search thumbnails", True),
            ("broken", "legislator portraits left off, confirmed missing", True),
            ("notImage", "legislator portraits left off, the address answering with a page or a "
                         "one-pixel image (statelegs.check_portrait)", True),
            ("sharedImage", "legislator portraits left off, one Open States file given to two "
                            "members (statelegs.mark_shared_images)", True),
            ("notAPortrait", "legislator portraits left off, a file a person refused "
                             "(overrides.NOT_A_PORTRAIT: someone else in the frame)", False),
            ("legislature", "legislator portraits from the legislature's own records "
                            "(legphotos), where Open States has none", False),
            ("oversized", "legislator portraits left out, the legislature offering only a file "
                          "over 300 KB or 1,200 px (legphotos)", False),
            ("sharedPage", "legislator pages withheld, the same page given to two members", True),
            ("noPage", "legislators with no page to link, on the legislature's site or a caucus's "
                       "(legislature.LEGISLATURE_HOSTS, CAUCUS_SITES)", False),
            ("caucus", "legislators linked only to a party caucus's page "
                       "(legislature.CAUCUS_SITES)", False)):
        found = report.get(kind) or {}
        if found:
            print(f"  {'[warn] ' if warn else ''}{why}: {sum(found.values())} ("
                  + ", ".join(f"{code} {n}" for code, n in sorted(found.items())) + ")")


def _build(args):
    raw = _load(args)
    if raw is None:
        return 2

    for name, count in raw["found"]:
        print(f"  read {name} ({count} rows)")
    for name in raw["missing"]:
        print(f"  [warn] {name} not found - skipped")

    snapshot = legislators.load_snapshot(args.root)
    if snapshot:
        age = legislators.snapshot_age_days(snapshot)
        print(f"  read {legislators.SNAPSHOT_FILE} ({snapshot['count']} legislators"
              + (f", {age} days old)" if age is not None else ")"))
    else:
        print(f"  [warn] no {legislators.SNAPSHOT_FILE}; falling back to the "
              "curated 2026 Senate table. Run 'congress' to fetch one.")

    field = candidates.load_cache(args.root)
    if field:
        print(f"  read {candidates.CACHE_PATH} ({field['count']} FEC filers)")
    else:
        print(f"  [warn] no FEC candidate field; run 'field'. Races will report "
              "only the roster's challengers.")

    finance = fec.load_cache(args.root)
    committees = legislators.load_committees(args.root)
    if committees:
        print(f"  read {legislators.COMMITTEES_FILE} "
              f"({len(committees['members'])} members with assignments)")
    profiles, stats = build_profiles(raw, snapshot=snapshot, field=field,
                                     finance=finance, committees=committees)
    # The same screen build_profiles applied: filedCount and validation must
    # count the field the profiles were built from.
    field = screen_field(field, profiles, raw.get("record"))
    if field:
        print(f"  field: {field['count']} filings for races on the 2026 ballot "
              f"({stats['field_stale']} stale registrations and "
              f"{stats['field_phantom']} filings for seats not up set aside)")
    stats["fec"] = fec.apply_cache(profiles, finance) if finance else 0
    # Filed candidates arrive with their totals from the field register, so
    # the finance cache covers only the roster. Count what the page shows.
    stats["with_finance"] = sum(1 for p in profiles if p.get("financeSource") == "FEC")
    if finance:
        print(f"  finance: {stats['with_finance']}/{len(profiles)} with FEC totals "
              f"({stats['fec']} roster profiles from the finance cache, the rest "
              f"from the candidate field)")

    filings = disclosures.load_cache(args.root)
    stats["disclosures"] = disclosures.apply_cache(profiles, filings) if filings else 0
    if filings:
        print(f"  disclosures: {stats['disclosures']} members linked to a filing")

    sites = campaigns.load_cache(args.root)
    stats["campaign_sites"] = campaigns.apply_cache(profiles, sites) if sites else 0
    if sites:
        withheld = len(campaigns.blocked_sites(sites))
        print(f"  campaigns: {stats['campaign_sites']} profiles with a campaign website"
              f" ({withheld} withheld as lapsed or hijacked)")

    outcomes = results_mod.load_cache(args.root)
    stats["results"] = (results_mod.apply_cache(profiles, outcomes, field=field)
                        if outcomes else 0)
    if outcomes:
        print(f"  results: {stats['results']} candidates with a primary outcome "
              f"(as of {outcomes.get('asOf')})")
    else:
        print("  [warn] no primary results; run 'results'. Eliminated candidates "
              "will still show as running.")

    # After the results: a challenger's portrait comes only through the
    # article their ballot page links, and that link - and the name on the
    # ballot the portrait cache is keyed on - arrives with them (rule 24).
    # A link that leads somewhere else is withheld first, so it delivers no
    # portrait either (rule 33).
    enrichment = enrich.load_cache(args.root)
    withheld = enrich.withhold_links(profiles, enrichment)
    cache = portraits.load_cache(args.root)
    if cache:
        # A legislature's photograph stands while its roster seats them.
        stats["portraits"] = portraits.apply_cache(profiles, cache,
                                                   **_legislature(args.root))
        print(f"  portraits: {stats['portraits']}/{len(profiles)} verified "
              f"({100 * stats['portraits'] / max(len(profiles), 1):.0f}%)")
    else:
        stats["portraits"] = 0
        print("  [warn] no portrait cache; run 'portraits' to resolve them")

    # After the results: who is still running, and the article and campaign
    # site their state's election page links, both arrive with them.
    if enrichment:
        filled = enrich.apply_cache(profiles, enrichment, as_of=_age_date(stats))
        if withheld:
            filled["wikipedia_withheld"] += withheld
        stats["enriched"] = dict(sorted(filled.items()))
        print("  enrich: " + ", ".join(f"{n} {k}" for k, n in sorted(filled.items()))
              + f" (read {enrichment.get('checked')})")
    else:
        print("  [warn] no enrichment cache; run 'enrich' to read candidates' "
              "articles and campaign sites")
    # A candidate's portrait offered only over the caps is shown all the
    # same and said here (rule 87; the owner's decision of 2026-10-25):
    # never the silhouette for its weight. Where this site made a smaller
    # copy of it (rule 101) the copy is drawn; the copies' line says how many.
    from . import nominee_photos, photos as photos_mod
    heavy = ((stats.get("enriched") or {}).get("portrait_heavy", 0)
             + nominee_photos.heavy_shown(profiles, cache or {}))
    stats["portraits_heavy"] = heavy
    print(f"  candidates' portraits no resizer serves under "
          f"{photos_mod.MAX_PORTRAIT_BYTES // 1000} KB or {photos_mod.MAX_PORTRAIT_PX}px, "
          f"shown all the same (at full size, or as this site's copy): {heavy}")
    # The election office's own guide's photograph, hosted here unmodified,
    # for a nominee no other route gives one (kyc/guide_photos.py; the
    # owner's decision of 2026-10-25).
    from . import guide_photos, photocopies
    stats["guide_photos"] = guide_photos.apply_people(
        profiles, guide_photos.load_cache(args.root), photocopies.load(args.root))
    if stats["guide_photos"]:
        print(f"  election offices' guides: {stats['guide_photos']} nominees' photographs "
              "(hosted here, unmodified or decoded losslessly, or linked where the guide "
              "gives the file an address)")
    # Whose photograph each portrait is, once every source has had its say;
    # then the smaller copy of a heavy one this site made (rule 101).
    from .photos import assign_credits
    stats["photo_credits"] = assign_credits(profiles)
    stats["photo_copies"] = photocopies.apply_people(profiles, photocopies.load(args.root))
    # The offices each person has held, by id; a challenger's only while
    # their profile links the article they were read from (rule 20).
    from . import history as history_mod
    lineage = history_mod.load_cache(args.root)
    if lineage:
        stats["history"] = history_mod.apply_cache(profiles, lineage, snapshot=snapshot)
        print(f"  history: public offices for {stats['history']} people (read {lineage['read']})")
    else:
        print("  [warn] no political history cache; run 'history'")
    # Members' education, careers and platform, each from a source tied to
    # them by id and badged; the roster's typed columns are never read (rule 86).
    from . import members as members_mod
    member_sources = members_mod.load_cache(args.root)
    filled = members_mod.apply_cache(profiles, member_sources)
    if enrichment:
        # A seated winner's article facts read while they ran, after the
        # members' own sources so the Directory's record wins.
        kept = enrich.apply_to_winners(profiles, enrichment, as_of=_age_date(stats))
        if kept:
            print("  seated winners, from the reads made while they ran: " +
                  ", ".join(f"{n} {k}" for k, n in sorted(kept.items())))
    stats["member_sources"] = dict(sorted(filled.items()))
    if member_sources:
        print("  members: " + ", ".join(f"{n} {k}" for k, n in sorted(filled.items()))
              + f" (read {member_sources.get('read')})")

    race_list = races_mod.build(profiles, candidates.filing_counts(field),
                                results=outcomes, dates=results_mod.load_dates(args.root),
                                filed=candidates.filed_rows(field), record=raw.get("record"),
                                snapshot=snapshot)
    stats.update(races_mod.stats(race_list))
    counts, money_problems = _outside_and_seats(args.root, profiles, race_list,
                                                record=raw.get("record"), snapshot=snapshot)
    stats.update(counts)
    print(f"  outside spending: {counts['outside_spending']} profiles; last elections: "
          f"{counts['last_elections']} races")
    markets = odds_mod.load_cache(args.root)
    if markets:
        print("  " + odds_mod.build_line(markets, race_list))
    else:
        print("  [warn] no odds cache; run 'odds' for market prices and polling averages")
    # The results settle who is on the ballot, so count after applying them.
    stats["not_seeking"] = sum(
        1 for p in profiles
        if p["seatUp2026"] and not p["isCandidate"] and not p["seekingReelection2026"]
    )

    # The map geometry is a separate artefact with a separate source, so a
    # missing atlas degrades the map rather than failing the whole build.
    geo = None
    try:
        geo = geo_mod.build(args.root)
        stats.update(geo_mod.stats(geo))
    except geo_mod.AtlasError as exc:
        print(f"  [warn] map geometry unavailable: {exc}")

    # The before-and-after district maps are vendored and checked in, so a
    # failure here is a data error, not a missing download: validation
    # reports it as one, and --strict refuses to write.
    district_maps, district_error = None, None
    try:
        district_maps = districts_mod.build(args.root)
        stats.update(districts_mod.stats(district_maps))
    except districts_mod.DistrictsError as exc:
        district_error = str(exc)

    print(
        f"\n[+] {stats['total']} profiles "
        f"({stats['members']} sitting members, {stats['candidates']} candidates)"
    )
    print(
        f"    {stats['senate_seats_up']} Senate seats up in 2026 | "
        f"{stats['voting_house']} voting House seats | "
        f"{stats['not_seeking']} incumbents not seeking re-election | "
        f"{stats['cross_linked']} members cross-linked to their own candidacy"
    )
    print(
        f"    {stats['races']} seats on the 2026 ballot | "
        f"{stats['contested']} with a declared challenger | "
        f"{stats['open_seats']} open (incumbent not running)"
    )
    if geo:
        print(f"    {stats['geo_states']} state shapes | "
              f"{stats['geo_territories']} territories")
    if district_maps:
        redrawn = sorted(c for c, s in district_maps.items() if len(s["plans"]) == 2)
        print(f"    {len(district_maps)} district maps; redrawn for 2026: "
              f"{', '.join(redrawn)}")

    issues = validate.run(profiles, raw, races=race_list, geo=geo,
                          snapshot=snapshot, finance=finance, campaigns=sites,
                          results=outcomes, field=field, enrichment=enrichment,
                          odds=markets, district_maps=district_maps,
                          district_error=district_error,
                          voting=voting_mod.load_cache(args.root) or {},
                          federal=federal_mod.load_cache(args.root),
                          judiciary=judiciary_mod.load_cache(args.root),
                          judge_disclosures=_load_judge_disclosures(args.root),
                          vacancies=vacancies_mod.load_cache(args.root),
                          history=lineage,
                          voting_dates=voting_dates_mod.load(args.root),
                          statewide=statewide_mod.load(args.root),
                          # {} when the cache is missing, so validate's
                          # error says so under --check too (PR #120 review).
                          measures=measures_mod.load(args.root) or {},
                          local_measures=local_measures_mod.load(args.root) or {},
                          portraits=portraits.load_cache(args.root),
                          photo_routes=_photo_routes(args.root),
                          guides=guide_photos.load_cache(args.root),
                          photo_manifest=photocopies.load(args.root),
                          legislators=_legislators(args.root),
                          officers=_officer_cache(args.root),
                          # Whether the guide's sources still open: warnings
                          # only (kyc/guide_sources.py, rule 48).
                          guide_sources=guide_sources_mod.load_cache(args.root),
                          root=args.root)
    from . import oge as oge_mod
    for level, code, message, detail in oge_mod.problems(oge_mod.load_cache(args.root),
                                                         federal_mod.load_cache(args.root)):
        issues.append(validate.Issue(level, code, message, detail))
    for level, code, message, detail in members_mod.problems(profiles, member_sources):
        issues.append(validate.Issue(level, code, message, detail))
    issues.extend(validate.check_state_terms(args.root))
    # The governors' results read (rule 107): warnings and info only.
    from . import governor_results as governor_results_mod
    try:
        governor_people = governor_results_mod.list_people(args.root)
    except Exception as exc:                # said, never a crash (rule 8)
        governor_people = None
        issues.append(validate.Issue("warn", "governor-lists-unread",
                                     f"the races' lists could not be read to check the governors' "
                                     f"cache against: {exc}"))
    issues.extend(validate.check_governor_results(governor_results_mod.load_cache(args.root),
                                                  people=governor_people))
    departed_rows, departed_problems = _departed(args.root, snapshot, profiles)
    for level, code, message, detail in departed_problems + money_problems:
        issues.append(validate.Issue(level, code, message, detail))
    # The summary, the state governments, the federal payload and the
    # legislatures before anything is written: who appears here in more than
    # one role is joined across all of them, by ids, and written onto each
    # card's record (kyc/identity.py, rule 105).
    summary = summary_mod.build(profiles, races=race_list,
                                committees=legislators.load_committees(args.root),
                                results=outcomes, snapshot=snapshot, root=args.root,
                                incoming=True)
    summary["voting"] = voting_mod.for_page(voting_mod.load_cache(args.root),
                                          voting_dates_mod.load(args.root))
    summary["departed"] = departed_rows
    from . import seat_history as seat_history_mod
    summary["lastElectionSources"] = seat_history_mod.page_sources()
    from . import stategov, federal_build, legislature as legislature_mod
    try:
        state_gov, gov_problems = stategov.build(args.root)
        fed_payload, fed_courts, fed_search, fed_problems = federal_build.build(args.root)
        dropped = {}
        legislatures = legislature_mod.build(args.root, dropped=dropped)
    except (stategov.StateGovError, federal_build.FederalBuildError,
            legislature_mod.LegislatureError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    links = _identity(args.root, profiles, race_list, summary, state_gov, fed_payload,
                      fed_courts, departed_rows, legislatures)
    from . import identity as identity_mod
    for level, code, message, detail in identity_mod.problems(links):
        issues.append(validate.Issue(level, code, message, detail))
    # The members shown as another office's nominee whose race's result this
    # site has not checked: asked once _identity has joined the results
    # (stategov.other_office_results, rule 107).
    issues.extend(validate.check_other_office_after(profiles))
    # What the judges' Wikipedia and portrait join withheld (kyc/judge_links.py):
    # said by every build, not only by the refresh that found it.
    from . import judge_links as judge_links_mod, statewide_photos as statewide_photos_mod
    for level, code, message, detail in judge_links_mod.problems(
            judge_links_mod.load_cache(args.root),
            elsewhere=statewide_photos_mod.doubted(statewide_photos_mod.load_cache(args.root))):
        issues.append(validate.Issue(level, code, message, detail))
    # The roll calls (kyc/rollcalls.py): votes given to nobody, and why.
    from . import rollcalls
    roll_calls = rollcalls.load_cache(args.root)
    for level, code, message, detail in rollcalls.problems(roll_calls, snapshot):
        issues.append(validate.Issue(level, code, message, detail))
    # "Find who represents me" answers from lookup_maps/: a ZIP code there
    # naming a district the maps do not draw is an error (kyc/lookup.py).
    from . import lookup as lookup_mod
    try:
        lookup_mod.build(args.root, district_maps=district_maps)
    except lookup_mod.LookupMapError as exc:
        issues.append(validate.Issue("error", "lookup-map", str(exc), ""))
    # The people are written one state to a file (rule 94): someone whose
    # race or seat is filed under another state would be missing from it.
    for problem in emit.split_problems(profiles, race_list):
        issues.append(validate.Issue("error", "people-split", problem, ""))
    # The state legislators' portraits taken from the legislatures' own
    # records: each with its evidence, weight and credit (kyc/legphotos.py).
    from . import legphotos, statelegs
    for level, code, message in legphotos.problems(
            legphotos.load_cache(args.root), (statelegs.load_cache(args.root) or {}).get("states")):
        issues.append(validate.Issue(level, code, message, ""))
    # The smaller copies of heavy portraits (rule 101): every file under
    # photos/ in the manifest with its hash, within its size.
    from . import photocopies
    for level, code, message in photocopies.problems(photocopies.load(args.root), args.root):
        issues.append(validate.Issue(level, code, message, ""))
    # The election offices' guides' photographs (kyc/guide_photos.py): each
    # with its page, the guide's words and the day read, and the file the
    # manifest hosts for that person.
    from . import guide_photos
    for message in guide_photos.problems(guide_photos.load_cache(args.root),
                                         photocopies.load(args.root)):
        issues.append(validate.Issue("error", "photo-guide", message, ""))
    if args.check:
        # And each copy shown only for its own original and record, credited,
        # with what is left to weigh or copy (rule 101), where a reviewer
        # runs the documented validate-only command (the reviewers of PR
        # #137); a writing build checks the same after it builds.
        try:
            copies_shown = photocopies.gather(args.root, people=profiles)
        except Exception as exc:  # noqa: BLE001 - reported, never silent
            issues.append(validate.Issue("error", "photo-copy-unchecked",
                                         f"the records showing copies could not be built: {exc}", ""))
        else:
            for level, code, message in photocopies.problems(
                    photocopies.load(args.root), args.root, copies_shown, files=False):
                issues.append(validate.Issue(level, code, message, ""))
            if not args.json:
                print(f"  smaller copies of heavy portraits: "
                      f"{photocopies.stats(photocopies.load(args.root), copies_shown)}")
    # The seats elected so far to the Congress the cycle elects (rule 104):
    # its chambers must add up, here too, where build --check is run.
    from . import incoming as incoming_mod
    try:
        incoming_mod.build(profiles, race_list, results=outcomes, snapshot=snapshot)
    except incoming_mod.IncomingError as exc:
        issues.append(validate.Issue("error", "incoming-count", str(exc), ""))
    errors = [i for i in issues if i.level == "error"]

    if args.json:
        print(json.dumps(validate.as_dict(issues, stats), indent=2))
    elif issues:
        print()
        print(validate.format_report(issues, verbose=args.verbose))

    if errors and args.strict:
        print("\n[error] --strict set and errors found; not writing output.",
              file=sys.stderr)
        return 1

    if args.check:
        if not args.json:
            # What the legislature pages leave off, here too, where a
            # reviewer looks (PR #96 review).
            _legislature_links(args.root)
            print("\n[check] validation only, nothing written.")
        return 1 if errors else 0

    people_files = emit.write_people(profiles, stats, args.root, races=race_list, summary=summary)
    print(f"\n[ok] wrote {people_files[0][0]} and {len(people_files) - 1} people file(s) under "
          f"{emit.PEOPLE_DIR} ({sum(size for _, size in people_files) / 1024:.0f} KB)")

    # Each chamber's roll calls, before any page that names them is stamped.
    vote_files = emit.write_votes(rollcalls.payloads(roll_calls), args.root)
    for vote_path, vote_size in vote_files:
        print(f"[ok] wrote {vote_path} ({vote_size / 1024:.0f} KB)")

    if geo:
        geo_path, geo_size = emit.write_geo(geo, args.root)
        print(f"[ok] wrote {geo_path} ({geo_size / 1024:.0f} KB)")
    if district_maps:
        files = emit.write_districts(district_maps, args.root)
        print(f"[ok] wrote {len(files)} district maps under {emit.DISTRICTS_DIR} "
              f"({sum(size for _, size in files) / 1024:.0f} KB)")

    # Rewritten only when the prices changed, so a roster rebuild leaves the
    # odds refresh's file alone.
    page_odds = odds_mod.payload(markets)
    odds_file = os.path.join(args.root, emit.ODDS_FILE)
    if emit.read_signature(path=odds_file) != emit.odds_signature(page_odds):
        odds_path, odds_size = emit.write_odds(page_odds, args.root)
        print(f"[ok] wrote {odds_path} ({odds_size / 1024:.0f} KB)")

    # Each state's legislature: districts and members, rewritten per state
    # only when its content changed (built above, with each member's other
    # roles here: rule 105).
    written_legs = emit.write_legislature(legislatures, args.root)
    leg_stats = legislature_mod.stats(legislatures)
    print(f"[ok] state legislatures: {leg_stats['states']} states, {leg_stats['districts']:,} "
          f"districts, {leg_stats['placed']:,} members placed, {leg_stats['unplaced']} listed off "
          f"the map; {len(written_legs)} file(s) rewritten")
    _legislature_links(args.root)

    # Each state's counties and their local governments.
    from . import counties as counties_mod
    city_problems = []
    try:
        local_maps = counties_mod.build(args.root, problems=city_problems)
    except counties_mod.CountiesError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    for problem in city_problems:
        print(f"  [warn] {problem}")
    from . import localsites
    for problem in localsites.problems(localsites.load_cache(args.root),
                                       set(localsites.targets(args.root))):
        print(f"  [warn] {problem}")
    written_local = emit.write_local(local_maps, args.root)

    # Where a ZIP code or a location falls, for "Find who represents me":
    # one file per state, checked against the maps, the county pages and the
    # legislature pages it answers with; then the index that versions them.
    try:
        lookups = lookup_mod.build(args.root, local=local_maps, legislatures=legislatures,
                                   district_maps=district_maps)
    except lookup_mod.LookupMapError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    written_lookup = emit.write_lookup(lookups, args.root)
    # With the dates: a place whose record says it holds no election is
    # marked in the index (lookup.place_info, rule 92).
    emit.write_lookup_index(lookup_mod.index(lookups, emit.lookup_stamps(lookups, args.root),
                                             voting_mod.for_page(voting_mod.load_cache(args.root),
                                                                 voting_dates_mod.load(args.root))),
                            args.root)
    lookup_stats = lookup_mod.stats(lookups)
    print(f"[ok] lookup: {lookup_stats['lookup_zips']:,} ZIP areas in "
          f"{lookup_stats['lookup_states']} states and territories; "
          f"{len(written_lookup)} file(s) rewritten")
    local_stats = counties_mod.stats(local_maps)
    print(f"[ok] counties: {local_stats['counties']:,} counties, {local_stats['governments']:,} "
          f"governments and school systems placed, {local_stats['unmatched']} under county areas "
          f"not on the map; {local_stats['cities']:,} cities and towns, "
          f"{local_stats['cities_joined']:,} joined to their government; "
          f"{local_stats['towns']:,} town and township governments placed; "
          f"{len(written_local)} file(s) rewritten")

    # Who runs each state: governors and party control, checked against NCSL
    # (built above, with each card's other roles here: rule 105).
    for problem in gov_problems:
        print(f"  [warn] {problem}")
    gov_file = os.path.join(args.root, emit.STATEGOV_FILE)
    if emit.read_signature(path=gov_file) != emit.stategov_signature(state_gov):
        gov_path, gov_size = emit.write_stategov(state_gov, args.root)
        print(f"[ok] wrote {gov_path} ({gov_size / 1024:.0f} KB)")
    # Each state's part, for its own page.
    gov_states = emit.write_stategov_states(state_gov, args.root)
    if gov_states:
        print(f"[ok] wrote {len(gov_states)} file(s) under {emit.STATEGOV_DIR}")
    gov_stats = stategov.stats(state_gov)
    print(f"[ok] state government: {gov_stats['governors']} governors; " + ", ".join(
        f"{n} {k}" for k, n in sorted(gov_stats["trifectas"].items())))
    # The first day of each office's new term (kyc/terms_begin.py): the
    # offices no provision was read for are listed by name, a gap for a
    # person to read (never a guess).
    from . import terms_begin as terms_mod
    term_gaps = terms_mod.gaps()
    print(f"[ok] terms begin: {len(terms_mod.up_offices()) - len(term_gaps)} offices on the 2026 "
          f"ballot dated from their jurisdiction's own law; {len(term_gaps)} with no day: " +
          ", ".join(f"{c} {k}" for c, k, _why in term_gaps))
    from . import legislative_terms as legterms_mod
    leg_terms = legterms_mod.stats()
    print(f"[ok] legislative terms begin: {leg_terms['on'] + leg_terms['by']} chambers on the "
          f"2026 ballot dated from their state's own law ({leg_terms['on']} on a day, "
          f"{leg_terms['by']} by a day); {leg_terms['gaps']} with no day: " +
          ", ".join(f"{c} {w}" for c, w, _why in legterms_mod.unknown(None)))
    listed = statewide_mod.stats(statewide_mod.load(args.root))
    print(f"[ok] statewide candidates: {listed['candidates']} on the ballot and "
          f"{listed['writeIns']} write-ins for {listed['offices']} offices; "
          f"{listed['certified']} list(s) whose own words certify them, "
          f"{listed['notState']} not the state's own")

    # The statewide questions (rule 95): a cache that breaks its rules is
    # validate's error above, and is never written to the page.
    measures_cache = measures_mod.load(args.root)
    if measures_cache and not measures_mod.problems(measures_cache):
        measures = measures_mod.for_page(measures_cache)
        measures_file = os.path.join(args.root, emit.MEASURES_FILE)
        if emit.read_signature(path=measures_file) != emit.measures_signature(measures):
            m_path, m_size = emit.write_measures(measures, args.root)
            print(f"[ok] wrote {m_path} ({m_size / 1024:.0f} KB)")
        m_stats = measures_mod.stats(measures_cache)
        print(f"[ok] ballot measures: {m_stats['measures']} in {m_stats['with']} jurisdictions "
              f"(and {m_stats['local']} on every ballot, decided locally); "
              f"{m_stats['none']} with none; {m_stats['unknown']} with no official list found")
    else:
        print(f"[error] {measures_mod.CACHE_PATH} is missing or breaks its rules; "
              f"{emit.MEASURES_FILE} not written", file=sys.stderr)
        return 2

    # The local questions of the most populous counties (rule 102), the
    # same way: a cache that breaks its rules is validate's error above.
    local_cache = local_measures_mod.load(args.root)
    if local_cache and not local_measures_mod.problems(local_cache):
        written_lm = emit.write_local_measures(
            emit.local_measures_payloads(local_cache, local_measures_mod.load_samples(args.root)),
            args.root)
        for lm_path, lm_size in written_lm:
            print(f"[ok] wrote {lm_path} ({lm_size / 1024:.0f} KB)")
        lm_stats = local_measures_mod.stats(local_cache)
        print(f"[ok] local measures: {lm_stats['measures']} in {lm_stats['counties']} counties and "
              f"{lm_stats['cities']} cities; {lm_stats['none']} with none, {lm_stats['unlisted']} "
              f"listing none, {lm_stats['notFound']} with no official list read")
    else:
        print(f"[error] {local_measures_mod.CACHE_PATH} is missing or breaks its rules; "
              f"{emit.LOCAL_MEASURES_DIR} not written", file=sys.stderr)
        return 2

    # The federal executive and courts (kyc/federal_build.py): one file for
    # the hub, one per court, each rewritten only when what it says changed.
    # What is wrong with either cache is validate's to report (built above,
    # with each card's other roles here: rule 105).
    # What the pages leave out and why (an office in the line of succession
    # nobody can be named for): said here as well as by validate.
    for problem in fed_problems:
        print(f"  [warn] federal pages: {problem}")
    fed_written = emit.write_federal(fed_payload, fed_courts, fed_search, args.root)
    from . import court_districts
    county_courts = court_districts.county_courts(args.root)
    if emit.read_signature(path=os.path.join(args.root, emit.COURT_COUNTIES_FILE)) != \
            emit.federal_signature(county_courts):
        fed_written.append(emit.write_court_counties(county_courts, args.root))
    print(f"[ok] federal government: {len(fed_payload['offices'])} Cabinet offices, "
          f"{fed_payload['judges']:,} judges on {len(fed_courts)} courts; "
          f"{len(fed_written)} file(s) rewritten")

    # Each copy shown only for its own original, credited; and what is left
    # to weigh or copy, by kind (rule 101: never silent).
    shown = photocopies.Shown().add_legislatures(legislatures, legphotos.load_cache(args.root))
    shown.add_people(profiles).add_stategov(state_gov).add_federal(fed_payload)
    copy_issues = photocopies.problems(photocopies.load(args.root), args.root, shown, files=False)
    for level, code, message in copy_issues:
        print(f"  [{'error' if level == 'error' else 'warn'}] {code}: {message}",
              file=sys.stderr if level == "error" else sys.stdout)
    print(f"[ok] smaller copies of heavy portraits: {photocopies.stats(photocopies.load(args.root), shown)}")
    if any(level == "error" for level, _, _ in copy_issues):
        return 2

    # The guide's maps: rewritten only when what they say changed, in the
    # tense of the build's day, as the guide's pages are.
    from . import government, government_maps
    guide_maps = government_maps.payload(government.clock(summary, args.root))
    guide_file = os.path.join(args.root, emit.GOVERNMENT_FILE)
    if emit.read_signature(path=guide_file) != emit.government_signature(guide_maps):
        guide_path, guide_size = emit.write_government(guide_maps, args.root)
        print(f"[ok] wrote {guide_path} ({guide_size / 1024:.0f} KB)")

    # The home search's places and bodies (rule 97): rewritten only when
    # what it says changed. One that would answer wrongly is not written.
    search_payload = _search_index(args.root, local_maps, profiles, summary)
    search_wrong = search_index_mod.problems(search_payload)
    if search_wrong:
        print(f"[error] search index: {'; '.join(search_wrong[:5])}; "
              f"{emit.SEARCH_FILE} not written", file=sys.stderr)
        return 2
    search_file = os.path.join(args.root, emit.SEARCH_FILE)
    if emit.read_signature(path=search_file) != emit.search_signature(search_payload):
        s_path, s_size = emit.write_search(search_payload, args.root)
        print(f"[ok] wrote {s_path} ({s_size / 1024:.0f} KB)")

    # The sitemap and the share pages (rule 96) are written with the rest.
    written = emit.write_state_pages(profiles, args.root, summary=summary, races=race_list,
                                     federal=(fed_payload, fed_courts))
    maps = [w for w in written
            if os.path.normpath(emit.DISTRICT_PAGES_DIR) in os.path.normpath(w)]
    states = [w for w in written if os.path.normpath(emit.STATES_DIR) in os.path.normpath(w)]
    share_dirs = {os.path.normpath(os.path.join(args.root, d)) for d in emit.SHARE_DIRS}
    shared = [w for w in written if os.path.normpath(os.path.dirname(w)) in share_dirs]
    officials_dir = os.path.join(args.root, emit.SITE_DIR, official_share.OFFICIAL_DIR)
    in_o = (sorted(f for f in os.listdir(officials_dir) if f.endswith(".html"))
            if os.path.isdir(officials_dir) else [])
    governors = sum(1 for f in in_o if f.startswith("gov-"))
    officials = len(in_o) - governors
    print(f"[ok] wrote {len(states)} state pages under {emit.STATES_DIR}, "
          f"{len(maps)} district pages under {emit.DISTRICT_PAGES_DIR} and "
          f"{len(shared)} changed share page(s) of {len(profiles) + len(race_list)} profiles "
          f"and races, {officials} federal officials and judges and {governors} governors "
          "and candidates for governor")
    from . import assets
    restamped = assets.stamp_templates(args.root)
    if restamped:
        print(f"[ok] restamped the asset versions in {', '.join(restamped)}")

    for page, ok, note in emit.check_pages(args.root):
        if ok and page.startswith(("states/", "districts/")):
            continue                    # 113 identical "ok" lines say nothing
        print(f"     {'ok  ' if ok else 'WARN'} {page}: {note}")

    return 0


def _fetch(args):
    print(f"Downloading DW-NOMINATE data from {voteview.VOTEVIEW_URL} ...")
    try:
        rows = voteview.fetch_members()
    except voteview.VoteviewError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    alignment = voteview.build_alignment_map(rows)
    print(f"  parsed {len(rows)} rows -> {len(alignment)} scored members")

    total_updated = 0
    for roster in sources.MEMBER_ROSTERS:
        path = f"{args.root}/{roster}"
        updated, count = voteview.apply_to_roster(path, alignment)
        total_updated += updated
        if count:
            print(f"  {roster}: updated {updated} of {count} rows")
        else:
            print(f"  [warn] {roster} not found - skipped")

    if total_updated == 0:
        print("\n[warn] No rows changed. Bioguide IDs may not match the Voteview data.")
    else:
        print(f"\n[ok] Updated {total_updated} rows. Run 'build' to regenerate the site data.")
    return 0


def _legislators(root):
    """The state legislators' roster (``statelegs``), or ``None``."""
    from . import statelegs
    return statelegs.load_cache(root) or None


def _officer_cache(root):
    """The statewide officers' cache (``officers``), or ``None``."""
    from . import officers
    return officers.load_cache(root)


def _legislature(root):
    """``portraits.apply_cache``'s keywords for a nominee's portrait from
    their legislature: the roster that must still seat them, and the
    ``legphotos`` cache the card that must still show the file reads."""
    from . import legphotos
    return {"legislators": _legislators(root), "legislator_photos": legphotos.load_cache(root)}


def _portraits(args):
    raw = _load(args)
    if raw is None:
        return 2
    # The whole field, with results applied: a filed candidate is only
    # resolvable through the article their state's ballot page links to,
    # and that title arrives with the primary results.
    finance = fec.load_cache(args.root)
    field = candidates.load_cache(args.root)
    profiles, _ = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                 field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    results_mod.apply_cache(profiles, results_mod.load_cache(args.root),
                            field=screen_field(field, profiles, raw.get("record")))
    # A ballot link that leads somewhere else is not resolved (rule 33).
    enrich.withhold_links(profiles, enrich.load_cache(args.root))
    cache, _summary = portraits.resolve_all(
        profiles, root=args.root, refresh=args.refresh
    )
    # Two more routes for the people on the ballot with none: Wikidata by
    # their own FEC id, and their state legislature's page for a sitting
    # member of it (kyc/nominee_photos.py). A source that cannot be read
    # keeps what it gave before and stops nothing (rule 8).
    from . import history as history_mod
    from . import nominee_photos
    try:
        kw = _legislature(args.root)
        nominee_photos.resolve_all(profiles, cache, history=history_mod.load_cache(args.root),
                                   legislators=kw["legislators"],
                                   legislator_photos=kw["legislator_photos"])
        portraits.save_cache(cache, args.root)
    except Exception as exc:                     # never the refresh's end
        print(f"  [warn] nominee portraits stopped: {exc}; the cache is as it was")
    unresolved = sorted(
        record.get("name", key) for key, record in cache.items()
        if not record.get("url")
    )
    if unresolved:
        print(f"\n  {len(unresolved)} without a portrait:")
        shown = unresolved if args.verbose else unresolved[:10]
        for name in shown:
            print(f"    - {name}")
        if len(shown) < len(unresolved):
            print(f"    ... {len(unresolved) - len(shown)} more (--verbose)")
    print(f"\n[ok] portrait cache: {portraits.CACHE_PATH}")
    return 0


def _campaigns(args):
    """Look up campaign websites from each candidate's principal committee."""
    raw = _load(args)
    if raw is None:
        return 2
    field = candidates.load_cache(args.root)
    finance = fec.load_cache(args.root)
    profiles, _ = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                 field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    # Statuses decide who is worth a request: nobody the primary removed.
    results_mod.apply_cache(profiles, results_mod.load_cache(args.root),
                            field=screen_field(field, profiles, raw.get("record")))
    if args.check:
        cache = campaigns.load_cache(args.root)
        if not cache:
            print(f"[error] no {campaigns.CACHE_PATH}; run 'campaigns' first.",
                  file=sys.stderr)
            return 2
        on_ballot = campaigns.wanted(profiles)
        known = sum(1 for p in on_ballot if p["fecCandidateId"] in cache)
        sites = sum(1 for p in on_ballot if (cache.get(p["fecCandidateId"]) or {}).get("url"))
        print(f"  campaigns: {known} of {len(on_ballot)} people on a ballot looked up, "
              f"{sites} with a website")
        return 0
    _, stats = campaigns.resolve_all(profiles, root=args.root, limit=args.limit,
                                     refresh=args.refresh)
    print(f"\n[ok] campaigns cache: {campaigns.CACHE_PATH}")
    return 1 if stats.get("stopped") else 0


def _outside_and_seats(root, profiles, race_list, record=None, snapshot=None):
    """Outside spending on the profiles (kyc/outside.py) and each seat's
    last election on the races (kyc/seat_history.py), from their caches;
    the counts and what a build says about them. The record and the
    snapshot say who has held a seat since its last counted election."""
    from . import outside, seat_history
    spending = outside.load_cache(root)
    applied, refused = outside.apply(profiles, spending) if spending else (0, [])
    history = seat_history.load_cache(root)
    shown = seat_history.apply(race_list, history, record=record, snapshot=snapshot)
    problems = outside.problems(spending, refused) + seat_history.problems(history, race_list)
    return {"outside_spending": applied, "last_elections": shown}, problems


def _search_index(root, local_maps, profiles, summary):
    """The home search's places and bodies (kyc/search_index.py, rule 97):
    the county maps' names, the committee table the Congress guide shows,
    and the tribal governments the guide's map lists."""
    from . import tribes
    return search_index_mod.build(local_maps, profiles, (summary or {}).get("committees"),
                                  tribes.load_cache(root))


def _departed(root, snapshot, profiles):
    """The members who left the sitting Congress, for the grid's search,
    and what is wrong with the list (kyc/departed.py)."""
    from . import departed as departed_mod

    return departed_mod.for_page(departed_mod.load_cache(root), snapshot, profiles)


def _identity(root, profiles, race_list, summary, state_gov, fed, courts, departed_rows,
              legislatures):
    """Who appears here in more than one role (kyc/identity.py, rule 105):
    joined by ids and corroborated records, and written onto every record a
    card is drawn from - the profiles, the departed rows, the state
    governments, the federal payload and its courts' files, and the
    legislatures - before any of them is written or checked."""
    from . import departed as departed_mod, history as history_mod, identity
    from . import judge_links as judge_links_mod, statelegs, stategov

    # A member of Congress who ran for governor: their note says the race's
    # result as this site has checked it (rule 107), as the race's card does
    # - here, where the build and verify both pass, or the two disagree.
    if state_gov:
        stategov.other_office_results(state_gov, profiles)
    history = history_mod.load_cache(root)
    links = identity.build(profiles, race_list, summary, stategov=state_gov, federal=fed,
                           courts=courts, history=history,
                           judge_links=judge_links_mod.load_cache(root),
                           departed=departed_rows, departed_cache=departed_mod.load_cache(root),
                           legislators=statelegs.load_cache(root), legislatures=legislatures)
    identity.attach(links)
    identity.attach_courts(links, courts)
    identity.attach_legislatures(links, legislatures)
    identity.congress_bios(links, history=history)
    return links


def _age_date(stats):
    """The date the build computes every age at (``profiles.age_as_of``)."""
    import datetime

    return datetime.date.fromisoformat(stats["ageAsOf"])


def _history(args):
    """The public offices each person has held (kyc/history.py): Congress
    from congress-legislators, other offices from Wikidata where the
    person's own Wikipedia article agrees. A read that fails keeps the
    committed cache (rule 8)."""
    from . import federal, history

    if args.check:
        cache = history.load_cache(args.root)
        if not cache:
            print(f"[error] no {history.CACHE_PATH}; run 'history'", file=sys.stderr)
            return 2
    else:
        raw = _load(args)
        if raw is None:
            return 2
        field = candidates.load_cache(args.root)
        profiles, _stats = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                          field=field, finance=fec.load_cache(args.root))
        # The article each challenger's election page links (rule 33).
        results_mod.apply_cache(profiles, results_mod.load_cache(args.root),
                                field=screen_field(field, profiles, raw.get("record")))
        # The sitting governors by the NGA roster's Wikidata items, and the
        # candidates for governor by the article their race's article links
        # (kyc/stategov.py governor_candidate_articles; rules 69, 91).
        from . import executives, stategov
        governors = (executives.load_cache(args.root) or {}).get("governors") or {}
        try:
            cache = history.fetch(profiles, executive=federal.load_cache(args.root),
                                  governors=governors,
                                  candidates=stategov.governor_candidate_articles(args.root))
        except history.HistoryError as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
        lacking = history.short(cache, history.load_cache(args.root))
        if lacking:
            print(f"[error] the read came back short ({lacking}); the committed cache is "
                  "unchanged", file=sys.stderr)
            return 2
    people = cache["people"]
    offices = sum(len(p["offices"]) for p in people.values())
    congress = sum(1 for p in people.values() if p["congress"])
    print(f"  {len(people)} people: {congress} with service in Congress, {offices} other offices "
          f"shown, {sum(len(p['withheld']) for p in people.values())} withheld (as read "
          f"{cache['read']})")
    for level, code, message, detail in history.problems(cache):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
    if not args.check:
        print(f"[ok] wrote {history.save_cache(cache, args.root)}")
    return 0


def _members(args):
    """Members' platforms, education, careers, contact pages and district
    offices, each from a source tied to the member by id (kyc/members.py).
    A read that fails keeps the last one (rule 8)."""
    from . import federal, members

    raw = _load(args)
    if raw is None:
        return 2
    from .cycle import snapshot_congress

    snapshot = legislators.load_snapshot(args.root)
    profiles, _stats = build_profiles(raw, snapshot=snapshot,
                                      committees=legislators.load_committees(args.root))
    if args.check:
        cache = members.load_cache(args.root)
        if not cache:
            print(f"[error] no {members.CACHE_PATH}; run 'members'", file=sys.stderr)
            return 2
    else:
        ids = set(args.id) if args.id else None
        if args.all:
            # Every site again, however recent its last read: after a change
            # to the reader, so no member is read by the old rules.
            ids = {p["id"] for p in profiles if members.is_member(p)}
        cache = members.refresh(profiles, root=args.root, executive=federal.load_cache(args.root),
                                limit=args.limit, sites=not args.no_sites, ids=ids,
                                congress=snapshot_congress(snapshot) if snapshot else None,
                                key=fec.api_key(args.root))
        print(f"[ok] wrote {members.CACHE_PATH}")
    counts = members.apply_cache(profiles, cache)
    print("  members: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    for level, code, message, detail in members.problems(profiles, cache):
        print(f"  [{level}] {code}: {message}")
        for line in (detail if args.verbose else detail[:10]):
            print(f"           - {line}")
    return 0


def _seats(args):
    """Each seat's last election (kyc/seat_history.py): the Clerk of the
    House's official statistics, checked against a second compilation. A
    read that fails keeps the committed cache (rule 8)."""
    from . import seat_history

    if args.check:
        cache = seat_history.load_cache(args.root)
        if not cache:
            print(f"[error] no {seat_history.CACHE_PATH}; run 'seats'", file=sys.stderr)
            return 2
    else:
        raw = _load(args)
        if raw is None:
            return 2
        record = raw.get("record") or {}
        try:
            races = record.get("races") or {}
            cache = seat_history.build(list(races.values()) if isinstance(races, dict) else races)
        except (seat_history.ClerkFormatError, OSError, portraits.PortraitError) as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
    earlier = cache.get("houseEarlier") or {}
    print(f"  {len(cache['house'])} House results and {len(cache['senate'])} Senate results "
          f"shown, {len(cache['withheld'])} withheld (read {cache['read']})")
    for year in sorted(earlier):
        print(f"  {year}: {len(earlier[year])} House results shown, "
              f"{sum(1 for w in cache['withheld'] if w['year'] == int(year) and '-' in w['seat'] and w['seat'].count('-') == 1)} "
              f"withheld, {len((cache.get('noResult') or {}).get(year) or [])} with no result listed")
    for item in cache["withheld"]:
        print(f"    withheld {item['seat']} {item['year']}: {item['why']}"
              + (f" ({item['page']})" if item.get("page") else ""))
    if not args.check:
        print(f"[ok] wrote {seat_history.save_cache(cache, args.root)}")
    return 0


def _outside(args):
    """Independent expenditures for and against each candidate
    (kyc/outside.py), by FEC candidate id at the key's pace (rule 37). A
    read that fails keeps the committed cache (rule 8)."""
    from . import outside

    raw = _load(args)
    if raw is None:
        return 2
    field = candidates.load_cache(args.root)
    finance = fec.load_cache(args.root)
    profiles, _stats = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                      field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    if args.check:
        cache = outside.load_cache(args.root)
        if not cache:
            print(f"[error] no {outside.CACHE_PATH}; run 'outside'", file=sys.stderr)
            return 2
    else:
        ids = [i for p in profiles for i in outside.profile_ids(p)]
        try:
            cache = outside.fetch(ids)
        except (outside.OutsideError, fec.FecError) as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
    applied, refused = outside.apply(profiles, cache)
    print(f"  {len(cache['candidates'])} of {cache['asked']} candidate ids with independent "
          f"expenditures; {applied} profiles show them (read {cache['read']})")
    for level, code, message, detail in outside.problems(cache, refused):
        print(f"  [{level}] {code}: {message}" + (f" ({detail[:5]})" if detail else ""))
    if not args.check:
        print(f"[ok] wrote {outside.save_cache(cache, args.root)}")
    return 0


def _enrich(args):
    """Read the articles and campaign sites of everyone still running."""
    raw = _load(args)
    if raw is None:
        return 2
    field = candidates.load_cache(args.root)
    finance = fec.load_cache(args.root)
    profiles, stats = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                     field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    campaigns.apply_cache(profiles, campaigns.load_cache(args.root))
    # Who is still running, and the article and site the election page links.
    results_mod.apply_cache(profiles, results_mod.load_cache(args.root),
                            field=screen_field(field, profiles, raw.get("record")))
    if args.check:
        cache = enrich.load_cache(args.root)
        if not cache:
            print(f"[error] no {enrich.CACHE_PATH}; run 'enrich' first.", file=sys.stderr)
            return 2
        # As in build: a withheld link delivers no portrait (rule 33), and a
        # campaign-site portrait is taken only where none came by id or link.
        withheld = enrich.withhold_links(profiles, cache)
        portraits.apply_cache(profiles, portraits.load_cache(args.root),
                              **_legislature(args.root))
        filled = enrich.apply_cache(profiles, cache, as_of=_age_date(stats))
        if withheld:
            filled["wikipedia_withheld"] += withheld
        print("  enrich: " + ", ".join(f"{n} {k}" for k, n in sorted(filled.items())))
    else:
        cache, _counts = enrich.resolve_all(profiles, root=args.root, refresh=args.refresh,
                                            limit=args.limit,
                                            only_unreachable=args.unreachable)
        # The sites whose portrait only a browser draws, for the people with
        # none by any other route (enrich.render_portraits). No Chrome, or a
        # page it cannot read, keeps the last drawn read and stops nothing.
        if args.render:
            enrich.withhold_links(profiles, cache)
            portraits.apply_cache(profiles, portraits.load_cache(args.root),
                                  **_legislature(args.root))
            try:
                if enrich.render_portraits(profiles, cache, root=args.root, limit=args.render):
                    enrich.save_cache(cache, args.root)
            except Exception as exc:                 # never the refresh's end
                print(f"  [warn] drawn campaign pages stopped: {exc}")
        print(f"\n[ok] enrichment cache: {enrich.CACHE_PATH}")
    found = enrich.problems(profiles, cache)
    for title, lines in (("withdrawn as hijacked or parked", found["withdrawn"]),
                         ("kept, but the page could not confirm them", found["unconfirmed"]),
                         ("kept, but compromised with hidden gambling links",
                          found["compromised"])):
        if lines:
            print(f"\n  {len(lines)} committee site(s) {title}:")
            for line in (lines if args.verbose else lines[:10]):
                print(f"    - {line}")
            if not args.verbose and len(lines) > 10:
                print(f"    ... {len(lines) - 10} more (--verbose)")
    return 0


def _odds(args):
    """Market prices and polling averages for every 2026 Senate race."""
    raw = _load(args)
    if raw is None:
        return 2
    field = candidates.load_cache(args.root)
    finance = fec.load_cache(args.root)
    profiles, _ = build_profiles(raw, snapshot=legislators.load_snapshot(args.root),
                                 field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    outcomes = results_mod.load_cache(args.root)
    results_mod.apply_cache(profiles, outcomes, field=screen_field(field, profiles, raw.get("record")))
    screened = screen_field(field, profiles, raw.get("record"))
    race_list = races_mod.build(profiles, candidates.filing_counts(screened),
                                results=outcomes, dates=results_mod.load_dates(args.root),
                                filed=candidates.filed_rows(screened), record=raw.get("record"),
                                snapshot=legislators.load_snapshot(args.root))
    by_id = {p["id"]: p for p in profiles}
    # The races for governor (rule 91): their own ids beside Congress's, and
    # the election office's list of candidates as the people a label or a
    # poll column may name (kyc/odds.py governor_races).
    governor_races, governor_people = odds_mod.governor_races(args.root)
    race_list = race_list + governor_races

    def people_of(race):
        if race["id"] in governor_people:
            return governor_people[race["id"]]
        # Who a market label or a poll column may name: anyone still in it,
        # and the nominees the results page lists with no FEC filing over
        # $5,000 - in the race, though they have no profile here.
        ids = race.get("incumbentIds", []) + race.get("candidateIds", [])
        people = [by_id[i] for i in ids
                  if i in by_id and by_id[i].get("raceStatus") not in results_mod.OFF_BALLOT]
        unfiled = ((race.get("results") or {}).get("otherNominees") or [])
        return people + [{"name": name} for name in unfiled]

    if args.check:
        cache = odds_mod.load_cache(args.root)
        if not cache:
            print(f"[error] no {odds_mod.CACHE_PATH}; run 'odds' first.", file=sys.stderr)
            return 2
    else:
        cache = odds_mod.build(race_list, people_of)
        odds_mod.save_cache(cache, args.root)
        odds_path, _ = emit.write_odds(odds_mod.payload(cache), args.root)
        print(f"\n[ok] odds cache: {odds_mod.CACHE_PATH}; page data: {odds_path}")
    reach = odds_mod.coverage(cache, race_list)
    print(f"  markets for {reach['senate'][0]} of {reach['senate'][1]} Senate and "
          f"{reach['house'][0]} of {reach['house'][1]} House races; polling averages for "
          f"{reach['polls']}; markets for {reach['governor'][0]} of {reach['governor'][1]} "
          f"governor races and polling averages for {reach['governorPolls']}; control of "
          f"{' and '.join(sorted(cache.get('control') or {})) or 'neither chamber'} "
          f"(fetched {cache.get('fetched')})")
    notes = cache.get("notes") or []
    if notes:
        print(f"\n  {len(notes)} note(s):")
        for note in (notes if args.verbose else notes[:12]):
            print(f"    - {note}")
    return 0


def _finance(args):
    raw = _load(args)
    if raw is None:
        return 2
    snapshot = legislators.load_snapshot(args.root)
    profiles, _ = build_profiles(raw, snapshot=snapshot)
    field = candidates.load_cache(args.root)
    active = {r["candidate_id"] for r in (field or {}).get("candidates", [])}
    if not args.field_only:
        _cache, stats = fec.resolve_all(profiles, root=args.root, limit=args.limit,
                                        refresh=args.refresh, snapshot=snapshot,
                                        active_ids=active, record=raw.get("record"))
        if stats.get("stopped"):
            # A stop keeps every figure already cached, dated as it was read,
            # and the next run resumes. It is not fatal: the daily refresh
            # runs the field and the results after this step, and a 429 here
            # must not keep a day's results off the site.
            print("  [warn] finance stopped early; cached figures kept, "
                  "the next run resumes")
            return 0
    # Then every challenger still on a ballot, by their own filing's id: who
    # that is comes from the results, as on the page.
    finance = fec.load_cache(args.root)
    profiles, _ = build_profiles(raw, snapshot=snapshot, field=field, finance=finance)
    fec.apply_cache(profiles, finance)
    results_mod.apply_cache(profiles, results_mod.load_cache(args.root),
                            field=screen_field(field, profiles, raw.get("record")))
    _cache, stats = fec.resolve_field([p for p in profiles if enrich.running(p)],
                                      root=args.root, refresh=args.refresh, limit=args.limit)
    if stats.get("stopped"):
        print("  [warn] challengers' totals stopped early; cached figures kept, "
              "the next run resumes")
    print(f"\n[ok] finance cache: {fec.CACHE_PATH}")
    return 0


def _congress(args):
    """Reconcile the roster CSVs against the authoritative membership."""
    raw = _load(args)
    if raw is None:
        return 2
    # The membership as committed, before this run writes a new one: who
    # leaves is still in it, with the term a 2026 winner was seated for.
    previous = legislators.load_snapshot(args.root)

    if args.check:
        snapshot = legislators.load_snapshot(args.root)
        if snapshot is None:
            print(f"[error] no {legislators.SNAPSHOT_FILE}; run 'congress' first.",
                  file=sys.stderr)
            return 2
        age = legislators.snapshot_age_days(snapshot)
        print(f"  snapshot: {snapshot['count']} legislators, fetched "
              f"{snapshot.get('fetched', '?')}"
              + (f" ({age} days ago)" if age is not None else ""))
    elif args.snapshot:
        try:
            with open(args.snapshot, "r", encoding="utf-8") as handle:
                snapshot = json.load(handle)
        except (OSError, ValueError) as exc:
            print(f"[error] could not read {args.snapshot}: {exc}", file=sys.stderr)
            return 2
        if not snapshot.get("legislators"):
            print(f"[error] {args.snapshot} lists no legislators", file=sys.stderr)
            return 2
        path = legislators.save_snapshot(snapshot, args.root)
        print(f"  wrote {path} from {args.snapshot} ({len(snapshot['legislators'])} "
              f"legislators, read {snapshot.get('fetched', '?')})")
    else:
        print(f"Downloading the current roster from {legislators.SOURCE_URL} ...")
        try:
            rows = legislators.fetch()
        except legislators.LegislatorsError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        # The companion files are supplementary: a failure is reported and
        # the membership snapshot is still written, because a missing
        # Twitter handle is an absence and a missing member is an error.
        social = None
        try:
            social = legislators.fetch_json(legislators.SOCIAL_URL)
            print(f"  social media: {len(social)} accounts")
        except legislators.LegislatorsError as exc:
            print(f"  [warn] {exc}")
        snapshot = legislators.build_snapshot(rows, social=social)
        path = legislators.save_snapshot(snapshot, args.root)
        print(f"  wrote {path} ({snapshot['count']} legislators)")
        try:
            membership = legislators.fetch_json(legislators.MEMBERSHIP_URL)
            committees = legislators.fetch_json(legislators.COMMITTEES_URL)
        except legislators.LegislatorsError as exc:
            print(f"  [warn] {exc}")
        else:
            data = legislators.build_committees(membership, committees)
            path = legislators.save_committees(data, args.root)
            print(f"  wrote {path} ({len(data['committees'])} committees, "
                  f"{len(data['members'])} members with assignments)")

    # Whoever has left: by id, from legislators-historical, downloaded only
    # when somebody has. A failed download decides nothing (rule 8): nobody is
    # archived, those people stay "departed", and the build says so.
    absent = legislators.roster_ids(raw["members"]) - set(legislators.by_bioguide(snapshot))
    historical = None
    if absent and args.historical:
        try:
            with open(args.historical, "r", encoding="utf-8") as handle:
                historical = json.load(handle)
        except (OSError, ValueError) as exc:
            print(f"  [warn] could not read {args.historical}: {exc}")
    elif absent and not args.check and not args.snapshot:
        try:
            historical = legislators.fetch(legislators.HISTORICAL_URL)
            print(f"  legislators-historical: {len(historical)} people")
        except legislators.LegislatorsError as exc:
            print(f"  [warn] {exc}; nobody is archived this run")
    ended = legislators.departures(absent, snapshot, historical=historical)

    # Everyone who has left the sitting Congress, for the grid's search
    # (kyc/departed.py, GRID-08): from the same historical file, read when
    # the membership was. A failed download keeps the last list (rule 8).
    if not args.check and not args.snapshot:
        from . import departed as departed_mod
        if historical is None and not args.historical:
            try:
                historical = legislators.fetch(legislators.HISTORICAL_URL)
            except legislators.LegislatorsError as exc:
                print(f"  [warn] {exc}; the list of departed members is kept as it was")
        if historical is not None:
            data = departed_mod.build(historical, snapshot)
            path = departed_mod.save_cache(data, args.root)
            from .cycle import ordinal
            print(f"  wrote {path} ({len(data['members'])} who left the "
                  f"{ordinal(data['congress'])} Congress)")

    drift = legislators.reconcile(raw["members"], snapshot, ended=ended)
    print(f"\n  reconciliation: {drift.summary()}")
    for person in legislators.winners_leaving(drift, previous, raw.get("record")):
        print(f"    - {person['name']} won {person['raceId']} and has left: the archive keeps "
              f"the race and their FEC ids ({', '.join(person['fec']) or 'none listed'})")

    for person in drift.missing:
        seat = (
            f"{person['state']}-{person['district']}"
            if person["chamber"] == "House" else person["state"]
        )
        print(f"    + serving but not in the roster: {person['name']} "
              f"({person['chamber']} {seat}, {person['party']}, "
              f"since {person['termStart']})")

    for person in drift.expected:
        print(f"    - left office {person['left']} ({person['via']}): {person['name']} "
              f"({person['bioguide']})")

    for person in drift.departed:
        print(f"    - in the roster, no longer serving, and no record of leaving: "
              f"{person['name']} ({person['bioguide']})")

    # Every re-elected member begins a new term on January 3: one line for
    # those whose seat is unchanged, one each for a new seat.
    renewed = [s for s in drift.reseated if not s["moved"]]
    if renewed:
        print(f"    ~ {len(renewed)} member{'s' if len(renewed) != 1 else ''} began a new "
              f"term in the same seat")
    for seat in drift.reseated:
        if seat["moved"]:
            moved = ", ".join(f"{c['field']} {c['roster']!r} -> {c['authoritative']!r}"
                              for c in seat["moved"])
            print(f"    ~ a new term in a new seat: {seat['name']} ({moved})")

    for name in drift.twice:
        print(f"    ! on more than one roster row: {name}")

    shown = drift.changed if args.verbose else drift.changed[:10]
    for change in shown:
        print(f"    ~ {change['name']}: {change['field']} "
              f"roster={change['roster']!r} authoritative={change['authoritative']!r}")
    if len(shown) < len(drift.changed):
        print(f"    ... {len(drift.changed) - len(shown)} more (--verbose)")

    # The frozen race record against today's seats (kyc/record.py).
    from . import record as record_mod
    record = raw.get("record")
    if record:
        # Today's seats, from the sitting members and the snapshot's terms.
        sitting, _ = build_profiles(dict(raw, record=None), snapshot=snapshot)
        live = record_mod.live_races(sitting, snapshot)
        apart = record_mod.drift(record, live, snapshot)
        if apart:
            print(f"\n  [warn] {len(apart)} races differ between the 2026 record and "
                  f"today's seats:")
            for line in apart:
                print(f"    {line}")
        else:
            print(f"\n  ok  the 2026 record's {len(record['races'])} races agree with "
                  f"today's seats")

    if args.apply:
        report = legislators.apply(drift, args.root)
        for roster, names in sorted(report["added"].items()):
            print(f"\n[ok] added {len(names)} row(s) to {roster}:")
            for name in names:
                print(f"       {name}")
        for roster, names in sorted(report["reseated"].items()):
            print(f"\n[ok] renewed the term of {len(names)} row(s) in {roster}")
        if report["archived"]:
            print(f"\n[ok] moved {len(report['archived'])} row(s) to "
                  f"{legislators.FORMER_ROSTER}:")
            for name in report["archived"]:
                print(f"       {name}")
        if not any(report.values()):
            print("\n[ok] nothing to write.")
        else:
            print("\nOnly the fields the dataset actually knows were written. "
                  "Run `python build_profile_site.py` to regenerate the site.")
        if drift.departed:
            print(f"\n[error] {len(drift.departed)} roster member(s) are absent from "
                  "the membership, and legislators-historical (if it could be read) does "
                  "not say they left. They stay in the roster, and the build fails, "
                  "until somebody looks.")
        return 0

    if not drift.clean:
        print("\n[warn] the roster has drifted. Run `congress --apply` to write it in, "
              "or `--verbose` to see every difference.")
    return 0


def _field(args):
    """Refresh the FEC's register of who has filed for the cycle."""
    if args.check:
        cache = candidates.load_cache(args.root)
        if cache is None:
            print(f"[error] no {candidates.CACHE_PATH}; run 'field' first.",
                  file=sys.stderr)
            return 2
    else:
        print("Downloading the 2026 candidate field from the FEC ...")
        try:
            cache = candidates.build_cache(candidates.fetch(log=print))
        except (candidates.FieldError, fec.FecError) as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        path = candidates.save_cache(cache, args.root)
        print(f"  wrote {path}")

    # Screen exactly as the build does, so these numbers are the site's.
    raw_count = cache["count"]
    raw = _load(args)
    if raw is None:
        return 2
    profiles, _ = build_profiles(raw, snapshot=legislators.load_snapshot(args.root))
    cache = screen_field(cache, profiles, raw.get("record"))
    screened = cache["screened"]
    print(f"\n  {raw_count} registrations list {cache['cycle']}; set aside "
          f"{len(screened['stale'])} with no report since {screened['cycleStart']} "
          f"and {len(screened['phantom'])} for seats not on the ballot")
    if getattr(args, "verbose", False):
        for kind in ("stale", "phantom"):
            for row in screened[kind]:
                print(f"    {kind:7} {row['candidate_id']} {row.get('name')} "
                      f"{candidates.race_id(row)} (through {row.get('coverage_end_date')})")

    counts = candidates.filing_counts(cache)
    keep = candidates.eligible(cache)
    print(f"\n  {cache['count']} people have filed for {cache['cycle']}")
    print(f"  {len(counts)} seats have at least one filing")
    print(f"  {len(keep)} are past the ${candidates.STATUTORY_THRESHOLD:,} "
          f"statutory threshold and not flagged by the FEC as an incumbent's "
          f"(the flag is no record of who sits: rule 17)")

    busiest = sorted(counts.items(), key=lambda kv: -kv[1])[:8]
    print("\n  most contested seats by filings:")
    for rid, n in busiest:
        print(f"    {rid:18} {n:>3} filed")
    return 0


def _disclosures(args):
    """Link members to their filed financial disclosures."""
    import datetime

    raw = _load(args)
    if raw is None:
        return 2
    profiles, _ = build_profiles(
        raw, snapshot=legislators.load_snapshot(args.root)
    )

    if args.check:
        found = disclosures.load_cache(args.root)
        if not found:
            print(f"[error] no {disclosures.CACHE_PATH}; run 'disclosures' first.",
                  file=sys.stderr)
            return 2
    else:
        year = datetime.date.today().year
        filings = []
        for which in (year, year - 1):
            print(f"Downloading the {which} House disclosure index ...")
            try:
                got = disclosures.fetch_year(which)
            except disclosures.DisclosureError as exc:
                print(f"  [warn] {exc}")
                continue
            print(f"  {len(got)} filings")
            filings.extend(got)
        if not filings:
            print("[error] no disclosure index could be read.", file=sys.stderr)
            return 2
        found = disclosures.match(profiles, filings)
        print("Searching the Senate's eFD for senators' annual reports ...")
        try:
            found.update(disclosures.match_senate(profiles))
        except disclosures.DisclosureError as exc:
            # The House links stand on their own; a Senate outage keeps last
            # run's Senate links rather than writing them out (rule 8).
            print(f"  [warn] {exc}; keeping the cached Senate links")
            previous = disclosures.load_cache(args.root)
            found.update({k: v for k, v in previous.items()
                          if v.get("source") == disclosures.SENATE_SOURCE})
        print(f"  wrote {disclosures.save_cache(found, args.root)}")

    from .record import seated as sits

    members = [p for p in profiles if sits(p)]
    for chamber in ("House", "Senate"):
        seated = [p for p in members if p["chamber"] == chamber]
        have = sum(1 for p in seated if p["id"] in found)
        print(f"  {have} of {len(seated)} {chamber} members have an annual report on file")
    return 0


def _governors(args):
    """Who was elected governor on November 3, as called on each race's own
    article and, for the Northern Mariana Islands, the Commission's own page
    (kyc/governor_results.py, rule 107). Its own step: a read that fails keeps
    the committed cache and touches nothing else (rule 8)."""
    from . import governor_results

    if args.check:
        cache = governor_results.load_cache(args.root)
        if cache is None:
            print(f"[error] no {governor_results.CACHE_PATH}; run 'governors' first.",
                  file=sys.stderr)
            return 2
    else:
        budget = args.max_minutes * 60 if args.max_minutes else None
        print("Reading the 2026 races for governor ...")
        cache = governor_results.build(args.root, budget=budget,
                                       only=set(args.race) if args.race else None)
        governor_results.save_cache(cache, args.root)
        print(f"\n[ok] {governor_results.CACHE_PATH}")
    counts = governor_results.summary(cache)
    print(f"  governors as of {cache.get('asOf')}: "
          + ", ".join(f"{n} {kind}" for kind, n in sorted(counts.items()))
          + (f"; {len(cache.get('unread') or {})} unread this run" if cache.get("unread") else ""))
    return 0


def _results(args):
    """Resolve primary results: who is still in each race."""
    import datetime

    field = candidates.load_cache(args.root)
    if field is None:
        print(f"[error] no {candidates.CACHE_PATH}; run 'field' first.", file=sys.stderr)
        return 2

    if args.check:
        cache = results_mod.load_cache(args.root)
        if cache is None:
            print(f"[error] no {results_mod.CACHE_PATH}; run 'results' first.",
                  file=sys.stderr)
            return 2
        print(f"  results as of {cache.get('asOf')}")
    else:
        print("Fetching the 2026 election calendar from the FEC ...")
        try:
            dates = results_mod.fetch_dates()
        except (results_mod.ResultsError, fec.FecError) as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        print(f"  {len(dates)} state/office calendars")
        # Curated roster candidates carry a display name the FEC does not use
        # ("Ken Paxton" for "PAXTON, WARREN KENNETH JR."), and the finance
        # lookup has already tied that name to a candidate id.
        aliases = {}
        # Matched against the same screened field the build uses: only
        # races on the 2026 ballot. The raw register listed Senate "races"
        # for states with no seat up (S-AZ, S-CA, S-NY ...) as pending
        # primaries, and stale registrations as people to match.
        raw = _load(args)
        if raw is None:
            return 2
        snapshot = legislators.load_snapshot(args.root)
        profiles, _ = build_profiles(raw, snapshot=snapshot)
        field = screen_field(field, profiles, raw.get("record"))
        print(f"  field: {field['count']} filings for races on the 2026 ballot "
              f"({len(field['screened']['stale'])} stale and "
              f"{len(field['screened']['phantom'])} for absent races set aside)")
        fec.apply_cache(profiles, fec.load_cache(args.root))
        filed = {row["candidate_id"]: row for row in field["candidates"]}
        known = {person["bioguide"]: person
                 for person in (snapshot or {}).get("legislators", [])}
        # A record incumbent who has left is no longer in the snapshot; the
        # record holds their official name and article title.
        for inc in ((raw.get("record") or {}).get("incumbents") or {}).values():
            if inc and inc["bioguide"] not in known:
                known[inc["bioguide"]] = inc
        for profile in profiles:
            cid = profile.get("fecCandidateId")
            # A member with no filing this cycle is keyed on their
            # bioguide id instead, so the page can still say whether they
            # are on the ballot: the FEC field lacked Nick LaLota while
            # New York's page had him on the November ballot.
            key = cid if cid in filed else (
                profile["id"] if not profile["isCandidate"] else cid)
            if not key:
                continue
            # The alias belongs to the race the filing is for, which is
            # not always the seat the roster gives: after redistricting
            # Ami Bera holds CA-6 and is filed for CA-3, and the CA-3
            # results name him.
            rid = candidates.race_id(filed[cid]) if cid in filed else candidates.race_id({
                "state": profile["state"],
                "office": "S" if "Senate" in profile["chamber"] else "H",
                "district_number": profile.get("districtNum"),
            })
            if not rid:
                continue
            names = {profile["name"]}
            person = known.get(profile["id"])
            if person:
                # The article title is the spelling the election page
                # links to: "Andy Barr", not the roster's "Garland Barr".
                names.update(
                    re.sub(r"\s*\([^)]*\)\s*$", "", n)      # "Dan Sullivan (U.S. senator)"
                    for n in (person.get("name"), person.get("wikipedia")) if n
                )
            for name in sorted(names):
                aliases.setdefault(rid, []).append((name, key))
        # Louisiana's House ballot before its November open primary. A failed
        # read leaves those races pending, as they were; it is never read as
        # nobody having qualified (rule 8).
        from . import qualified as qualified_mod
        try:
            listed = qualified_mod.fetch()
            print(f"  qualified: {sum(len(v) for v in listed[0].values())} candidates for "
                  f"{len(listed[0])} Louisiana House seats ({qualified_mod.SOURCE})")
        except Exception as exc:          # inconclusive: say so, conclude nothing
            print(f"  [warn] Louisiana's qualified list could not be read: {exc}")
            listed = None
        # The Secretary of State's own results for those seats, once their
        # round has come (kyc/la_results.py, rule 64). A failed read concludes
        # nothing: each seat keeps what it had (rule 8).
        from . import la_results
        from .overrides import OPEN_PRIMARY_SEATS
        office = None
        rounds = [d for (st, off, cyc), fixed in OPEN_PRIMARY_SEATS.items()
                  if (st, off, cyc) == ("LA", "H", results_mod.CYCLE)
                  for d in (fixed["primary"], fixed.get("runoff")) if d]
        if rounds and min(rounds) <= datetime.date.today().isoformat():
            try:
                office = la_results.fetch(rounds, log=print)
                print(f"  Louisiana's results: {', '.join(sorted(office['elections'])) or 'none'} "
                      f"read ({la_results.SOURCE})")
            except Exception as exc:      # inconclusive: say so, conclude nothing
                office = {"unread": la_results.failure(exc)}
                print(f"  [warn] Louisiana's results could not be read: {office['unread']}")
        previous = results_mod.load_cache(args.root)
        # Each state's certified November ballot, where one is published
        # (rule 77). A state whose list cannot be read keeps the last one
        # read; it is never read as nobody being certified (rule 8).
        from . import certified as certified_mod
        print("Reading the states' certified November ballots ...")
        ballots, unread = certified_mod.fetch(log=print)
        for state in certified_mod.carry(ballots, unread, previous):
            print(f"  [warn] kept {state}'s certified list read on "
                  f"{ballots[state].get('fetched')}")
        # The national summary of the House elections, read once (rule 63's
        # national route): a failed read concludes nothing, and the last
        # read's national calls stand (rule 8).
        national = None
        if results_mod.general_held(datetime.date.today()):
            try:
                national = results_mod.fetch_national()
                print(f"  read {national['title']!r} at revision {national.get('revid')}")
            except Exception as exc:       # inconclusive: say so, conclude nothing
                print(f"  [warn] the national summary could not be read ({exc}); "
                      "the last read's national calls are kept")
        print("Reading primary results from Wikipedia ...")
        cache = results_mod.build(field, dates, today=datetime.date.today(), log=print,
                                  aliases=aliases, qualified=listed, certified=ballots,
                                  national=national, previous=previous,
                                  incumbents=(raw.get("record") or {}).get("incumbents") or {},
                                  office_results=office)
        kept = results_mod.carry_qualified(cache, previous)
        if kept:
            print(f"  [warn] kept the qualified list read on "
                  f"{cache['qualified'].get('fetched')} for {len(kept)} seats")
        carried = results_mod.carry_refused(cache, previous)
        if carried:
            print(f"  [warn] kept the last read of {len(carried)} races whose November mark, "
                  f"or a November row's name, was refused: {', '.join(carried)}")
        print(f"  wrote {results_mod.save_cache(cache, args.root)}")

    import collections
    tally = collections.Counter(
        status for race in cache["races"].values() for status in race["status"].values()
    )
    print(f"\n  races with results: {len(cache['races'])}   "
          f"primaries still to come: {len(cache.get('pending', []))}")
    for status, n in sorted(tally.items()):
        print(f"    {status:12} {n:>5}")
    unmatched = sum(len(r.get("unmatched") or ()) for r in cache["races"].values())
    ambiguous = sum(len(r.get("ambiguous", [])) for r in cache["races"].values())
    print(f"    names on Wikipedia with no matching filing: {unmatched}")
    print(f"    names left alone as ambiguous:              {ambiguous}")
    if cache.get("missingPages"):
        print(f"    state pages not found: {', '.join(cache['missingPages'])}")
    if args.verbose:
        for rid, race in sorted(cache["races"].items()):
            if race.get("ambiguous"):
                print(f"    ~ {rid}: ambiguous {race['ambiguous']}")
    return 0


def _record(args):
    """Freeze the cycle's race record, or report the one on disk."""
    from . import cycle as cycle_mod, record as record_mod

    raw = _load(args)
    if raw is None:
        return 2
    snapshot = legislators.load_snapshot(args.root)
    if not args.freeze:
        record = raw.get("record")
        if not record:
            print("  no record; run: python build_profile_site.py record --freeze")
            return 1
        print(f"  the {record['cycle']} record: {len(record['races'])} races, frozen from the "
              f"{cycle_mod.ordinal(record['sittingCongress'])} Congress "
              f"(snapshot {record['frozenFrom'].get('snapshotFetched')}); signature "
              f"{cycle_mod.record_signature(record)}")
        return 0
    raw = dict(raw, record=None)          # frozen from the live seats, never itself
    profiles, _ = build_profiles(raw, snapshot=snapshot)
    try:
        record = record_mod.freeze(profiles, snapshot)
        path = record_mod.save(record, args.root, force=args.force)
    except record_mod.RecordError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    senate = sum(1 for r in record["races"].values() if r["chamber"] == "Senate")
    print(f"  wrote {path}: {len(record['races'])} races ({senate} Senate)")
    print(f"  signature, to pin in cycle.RECORD_SIGNATURES[{record['cycle']}]:")
    print(f"    {cycle_mod.record_signature(record)}")
    return 0


def _verify(args):
    """Assert the committed data files still match the sources.

    CI used to answer this by rebuilding and running `git diff --exit-code`.
    That conflates two questions: whether the data is in sync, and when it was
    built. Because a rebuild stamps a fresh timestamp, keeping the diff quiet
    would have meant committing the fixed SOURCE_DATE_EPOCH date and showing
    2001 to readers as the site's freshness stamp.

    Comparing content signatures answers only the first question, works
    without git, and tells a contributor what to run.
    """
    raw = _load(args)
    if raw is None:
        return 2

    finance = fec.load_cache(args.root)
    profiles, stats = build_profiles(
        raw,
        snapshot=legislators.load_snapshot(args.root),
        field=candidates.load_cache(args.root),
        finance=finance,
        committees=legislators.load_committees(args.root),
    )
    stats["fec"] = fec.apply_cache(profiles, finance) if finance else 0
    filings = disclosures.load_cache(args.root)
    stats["disclosures"] = disclosures.apply_cache(profiles, filings) if filings else 0
    stats["campaign_sites"] = campaigns.apply_cache(profiles, campaigns.load_cache(args.root))

    field = screen_field(candidates.load_cache(args.root), profiles, raw.get("record"))
    outcomes = results_mod.load_cache(args.root)
    stats["results"] = (results_mod.apply_cache(profiles, outcomes, field=field)
                        if outcomes else 0)
    enrichment = enrich.load_cache(args.root)
    enrich.withhold_links(profiles, enrichment)
    cache = portraits.load_cache(args.root)
    stats["portraits"] = (portraits.apply_cache(profiles, cache, **_legislature(args.root))
                          if cache else 0)
    enrich.apply_cache(profiles, enrichment, as_of=_age_date(stats))
    from . import guide_photos, photocopies
    guide_photos.apply_people(profiles, guide_photos.load_cache(args.root),
                              photocopies.load(args.root))
    from .photos import assign_credits
    stats["photo_credits"] = assign_credits(profiles)
    stats["photo_copies"] = photocopies.apply_people(profiles, photocopies.load(args.root))
    from . import history as history_mod
    history_mod.apply_cache(profiles, history_mod.load_cache(args.root),
                            snapshot=legislators.load_snapshot(args.root))
    from . import members as members_mod
    members_mod.apply_cache(profiles, members_mod.load_cache(args.root))
    # As the build does: a seated winner's reads made while they ran.
    enrich.apply_to_winners(profiles, enrichment, as_of=_age_date(stats))
    race_list = races_mod.build(
        profiles, candidates.filing_counts(field),
        results=outcomes, dates=results_mod.load_dates(args.root),
        filed=candidates.filed_rows(field), record=raw.get("record"),
        snapshot=legislators.load_snapshot(args.root),
    )
    stats.update(races_mod.stats(race_list))
    stats.update(_outside_and_seats(args.root, profiles, race_list, record=raw.get("record"),
                                    snapshot=legislators.load_snapshot(args.root))[0])
    summary = summary_mod.build(profiles, races=race_list,
                                committees=legislators.load_committees(args.root),
                                results=outcomes,
                                snapshot=legislators.load_snapshot(args.root),
                                root=args.root, incoming=True)
    summary["voting"] = voting_mod.for_page(voting_mod.load_cache(args.root),
                                          voting_dates_mod.load(args.root))
    summary["departed"] = _departed(args.root, legislators.load_snapshot(args.root), profiles)[0]
    from . import seat_history as seat_history_mod
    summary["lastElectionSources"] = seat_history_mod.page_sources()

    problems = []
    # The state governments, the federal payload and the legislatures, as
    # the build makes them: each card's record with the person's other roles
    # here (kyc/identity.py, rule 105), joined before any is compared.
    from . import stategov, federal_build
    from . import legislature as legislature_mod
    gov_built = fed = legislatures = None
    try:
        gov_built = stategov.build(args.root)[0]
    except stategov.StateGovError as exc:
        problems.append(str(exc))
    try:
        fed = federal_build.build(args.root)
    except federal_build.FederalBuildError as exc:
        problems.append(str(exc))
    try:
        legislatures = legislature_mod.build(args.root)
    except legislature_mod.LegislatureError as exc:
        problems.append(f"state legislatures unavailable: {exc}")
    _identity(args.root, profiles, race_list, summary, gov_built, fed[0] if fed else None,
              fed[1] if fed else {}, summary["departed"], legislatures)
    from . import cycle as cycle_mod
    record = raw.get("record")
    if record is None:
        problems.append(f"no {cycle_mod.record_path(args.root)}; run: "
                        f"python build_profile_site.py record --freeze")
    else:
        pinned = cycle_mod.RECORD_SIGNATURES.get(record.get("cycle"))
        found = cycle_mod.record_signature(record)
        if found != pinned:
            problems.append(f"the {record.get('cycle')} race record's races are {found[:16]}..., "
                            f"cycle.RECORD_SIGNATURES pins {str(pinned)[:16]}...: the set "
                            f"of races changed without a reviewed code change")
        else:
            print(f"  ok  the {record['cycle']} race record matches its pinned signature "
                  f"({found[:16]}...)")

    expected = emit.data_signature(profiles, race_list, summary)
    committed = emit.read_signature(args.root)
    if committed is None:
        problems.append(f"{emit.DATA_FILE} is missing or carries no signature")
    elif committed != expected:
        problems.append(
            f"{emit.DATA_FILE} is stale\n"
            f"       committed {committed[:16]}...\n"
            f"       rebuilt   {expected[:16]}..."
        )
    else:
        print(f"  ok  {emit.DATA_FILE} matches the rosters ({expected[:16]}...)")
    # Each state's people and the index of everyone, from the same build
    # (rule 94): a stale one would put another build beside this one.
    stale_people = emit.check_people(profiles, race_list, summary, args.root)
    if stale_people:
        problems.append(f"{len(stale_people)} people file(s) are not this build's: "
                        + "; ".join(f"{os.path.basename(p)} {why}" for p, why in stale_people[:6]))
    else:
        print(f"  ok  {emit.PEOPLE_DIR}: the index and every state's file are this build's")

    from . import rollcalls
    stale_votes = emit.check_votes(rollcalls.payloads(rollcalls.load_cache(args.root)), args.root)
    if stale_votes:
        problems.append(f"{len(stale_votes)} vote file(s) are {stale_votes[0][1]}: "
                        + ", ".join(os.path.basename(p) for p, _ in stale_votes))
    else:
        print(f"  ok  {emit.VOTES_DIR}: both chambers match {rollcalls.CACHE_PATH}")

    stale_pages = emit.check_state_pages(profiles, args.root, summary=summary, races=race_list,
                                         federal=fed[:2] if fed else None)
    if stale_pages:
        problems.append(f"{len(stale_pages)} state page(s) are {stale_pages[0][1]}: "
                        + ", ".join(rel for rel, _ in stale_pages[:5])
                        + (" ..." if len(stale_pages) > 5 else ""))
    else:
        print(f"  ok  {emit.STATES_DIR} pages, the share pages and the sitemap match the template")

    odds_expected = emit.odds_signature(odds_mod.payload(odds_mod.load_cache(args.root)))
    odds_committed = emit.read_signature(path=os.path.join(args.root, emit.ODDS_FILE))
    if odds_committed is None:
        problems.append(f"{emit.ODDS_FILE} is missing or carries no signature")
    elif odds_committed != odds_expected:
        problems.append(f"{emit.ODDS_FILE} is stale")
    else:
        print(f"  ok  {emit.ODDS_FILE} matches odds.json ({odds_expected[:16]}...)")

    if legislatures is not None:
        stale_legs = emit.check_legislature(legislatures, args.root)
        if stale_legs:
            problems.append(f"{len(stale_legs)} legislature file(s) are {stale_legs[0][1]}: "
                            + ", ".join(os.path.basename(p) for p, _ in stale_legs[:5]))
        else:
            print(f"  ok  {emit.LEGISLATURE_DIR}: every state matches its maps and roster")

    from . import counties as counties_mod
    local_maps = None
    try:
        local_maps = counties_mod.build(args.root)
        stale_local = emit.check_local(local_maps, args.root)
    except counties_mod.CountiesError as exc:
        problems.append(f"county pages unavailable: {exc}")
    else:
        if stale_local:
            problems.append(f"{len(stale_local)} county file(s) are {stale_local[0][1]}: "
                            + ", ".join(os.path.basename(p) for p, _ in stale_local[:5]))
        else:
            print(f"  ok  {emit.LOCAL_DIR}: every state matches its counties and listing")

    # The home search's places and bodies (rule 97): the committed file is
    # what the maps, the rosters and the directory say now.
    if local_maps is not None:
        search_payload = _search_index(args.root, local_maps, profiles, summary)
        search_committed = emit.read_signature(path=os.path.join(args.root, emit.SEARCH_FILE))
        search_wrong = search_index_mod.problems(search_payload)
        if search_wrong:
            problems.append(f"search index: {search_wrong[0]}")
        elif search_committed is None:
            problems.append(f"{emit.SEARCH_FILE} is missing or carries no signature")
        elif search_committed != emit.search_signature(search_payload):
            problems.append(f"{emit.SEARCH_FILE} is stale")
        else:
            print(f"  ok  {emit.SEARCH_FILE} matches the county maps, the committee rosters and "
                  f"the tribal directory ({search_committed[:16]}...)")

    gov_expected = emit.stategov_signature(gov_built) if gov_built is not None else None
    gov_committed = emit.read_signature(path=os.path.join(args.root, emit.STATEGOV_FILE))
    if gov_expected is None:
        pass
    elif gov_committed is None:
        problems.append(f"{emit.STATEGOV_FILE} is missing or carries no signature")
    elif gov_committed != gov_expected:
        problems.append(f"{emit.STATEGOV_FILE} is stale")
    else:
        print(f"  ok  {emit.STATEGOV_FILE} matches the governor, legislator and NCSL caches "
              f"({gov_expected[:16]}...)")
    if gov_built is not None:
        gov_parts = emit.check_stategov_states(gov_built, args.root)
        problems += [f"{path} is {why}" for path, why in gov_parts]
        if not gov_parts:
            print(f"  ok  {emit.STATEGOV_DIR} holds each state's part of it")

    # The statewide questions (rule 95): the page's file is the cache's.
    measures_cache = measures_mod.load(args.root)
    unfit = measures_mod.problems(measures_cache) if measures_cache else ["missing"]
    measures_committed = emit.read_signature(path=os.path.join(args.root, emit.MEASURES_FILE))
    if unfit:
        problems.append(f"{measures_mod.CACHE_PATH}: {len(unfit)} problem(s): {unfit[0]}")
    elif measures_committed is None:
        problems.append(f"{emit.MEASURES_FILE} is missing or carries no signature")
    elif measures_committed != emit.measures_signature(measures_mod.for_page(measures_cache)):
        problems.append(f"{emit.MEASURES_FILE} is stale")
    else:
        print(f"  ok  {emit.MEASURES_FILE} matches {measures_mod.CACHE_PATH} "
              f"({measures_committed[:16]}...)")

    # The local questions (rule 102): each file is the cache's.
    local_cache = local_measures_mod.load(args.root)
    unfit = local_measures_mod.problems(local_cache) if local_cache else ["missing"]
    if unfit:
        problems.append(f"{local_measures_mod.CACHE_PATH}: {len(unfit)} problem(s): {unfit[0]}")
    else:
        stale = emit.check_local_measures(
            emit.local_measures_payloads(local_cache, local_measures_mod.load_samples(args.root)),
            args.root)
        problems.extend(f"{path} is {why}" for path, why in stale)
        if not stale:
            print(f"  ok  {emit.LOCAL_MEASURES_DIR} matches {local_measures_mod.CACHE_PATH}")

    if fed is not None:
        stale_fed = emit.check_federal(*fed[:3], root=args.root)
        if stale_fed:
            problems.append(f"{len(stale_fed)} federal file(s) are missing or stale: "
                            + ", ".join(os.path.basename(p) for p, _ in stale_fed[:5]))
        else:
            print(f"  ok  {emit.FEDERAL_FILE} and {len(fed[1])} court files match the "
                  f"executive and judiciary caches")
    from . import court_districts
    county_courts = emit.read_signature(path=os.path.join(args.root, emit.COURT_COUNTIES_FILE))
    if county_courts is None:
        problems.append(f"{emit.COURT_COUNTIES_FILE} is missing or carries no signature")
    elif county_courts != emit.federal_signature(court_districts.county_courts(args.root)):
        problems.append(f"{emit.COURT_COUNTIES_FILE} is stale")
    else:
        print(f"  ok  {emit.COURT_COUNTIES_FILE} matches 28 U.S.C. 81-131 as read")

    from . import government, government_maps
    guide_expected = emit.government_signature(
        government_maps.payload(government.clock(summary, args.root)))
    guide_committed = emit.read_signature(path=os.path.join(args.root, emit.GOVERNMENT_FILE))
    if guide_committed is None:
        problems.append(f"{emit.GOVERNMENT_FILE} is missing or carries no signature")
    elif guide_committed != guide_expected:
        problems.append(f"{emit.GOVERNMENT_FILE} is stale")
    else:
        print(f"  ok  {emit.GOVERNMENT_FILE} matches kyc/government_maps.py "
              f"({guide_expected[:16]}...)")

    try:
        geo = geo_mod.build(args.root)
    except geo_mod.AtlasError as exc:
        problems.append(f"map geometry unavailable: {exc}")
    else:
        geo_expected = emit.geo_signature(geo)
        geo_committed = emit.read_signature(
            path=os.path.join(args.root, emit.GEO_FILE)
        )
        if geo_committed is None:
            problems.append(f"{emit.GEO_FILE} is missing or carries no signature")
        elif geo_committed != geo_expected:
            problems.append(f"{emit.GEO_FILE} is stale")
        else:
            print(f"  ok  {emit.GEO_FILE} matches the atlas ({geo_expected[:16]}...)")

    try:
        district_maps = districts_mod.build(args.root)
    except districts_mod.DistrictsError as exc:
        problems.append(f"district maps unavailable: {exc}")
    else:
        stale_maps = emit.check_districts(district_maps, args.root)
        if stale_maps:
            problems.append(f"{len(stale_maps)} district map file(s) are "
                            f"{stale_maps[0][1]}: " + ", ".join(
                                os.path.basename(p) for p, _ in stale_maps[:5]))
        else:
            print(f"  ok  {emit.DISTRICTS_DIR}: {len(district_maps)} maps match "
                  f"{districts_mod.MAPS_DIR}")

        from . import lookup as lookup_mod
        try:
            lookups = lookup_mod.build(args.root, local=local_maps, legislatures=legislatures,
                                       district_maps=district_maps)
        except lookup_mod.LookupMapError as exc:
            problems.append(f"lookup files unavailable: {exc}")
        else:
            stale_lookup = emit.check_lookup(lookups, args.root)
            if stale_lookup:
                problems.append(f"{len(stale_lookup)} lookup file(s) are {stale_lookup[0][1]}: "
                                + ", ".join(os.path.basename(p) for p, _ in stale_lookup[:5]))
            else:
                print(f"  ok  {emit.LOOKUP_DIR}: {len(lookups)} states and the index match "
                      f"{lookup_mod.LOOKUP_DIR}")

    for page, ok, note in emit.check_pages(args.root):
        if ok:
            print(f"  ok  {page} loads its data in the right order")
        else:
            problems.append(f"{page}: {note}")
    from . import assets
    stale_stamps = assets.stamp_templates(args.root, write=False)
    if stale_stamps:
        problems.append(f"{', '.join(stale_stamps)}: a script or stylesheet changed and its "
                        f"version stamp did not; run the build (kyc/assets.py)")
    else:
        print(f"  ok  {', '.join(assets.TEMPLATES)} load their code at its current version")

    for name, ok, note in emit.check_hostname(args.root):
        if ok:
            print(f"  ok  {name}: {note}")
        else:
            problems.append(f"{name}: {note}")

    # The smaller copies of heavy portraits (rule 101): each on disk with its
    # hash, and each shown only in place of its own original, credited.
    from . import photocopies
    from . import legphotos
    shown = photocopies.Shown().add_legislatures(legislatures, legphotos.load_cache(args.root))
    shown.add_people(profiles).add_stategov(gov_built).add_federal(fed[0] if fed else None)
    copy_errors = [(code, message) for level, code, message in photocopies.problems(
        photocopies.load(args.root), args.root, shown) if level == "error"]
    from . import guide_photos
    copy_errors += [("photo-guide", message) for message in guide_photos.problems(
        guide_photos.load_cache(args.root), photocopies.load(args.root))]
    for code, message in copy_errors:
        problems.append(f"{code}: {message}")
    if not copy_errors:
        print(f"  ok  {photocopies.PHOTOS_DIR}: every copy is in {photocopies.CACHE_PATH} with "
              f"its hash, and shown only for its own original")

    if problems:
        print("\n[error] the committed site is not self-consistent:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        # Only the generated files are fixed by rebuilding. The pages, CNAME,
        # robots.txt and sitemap.xml are hand-maintained, and telling someone
        # to run a build that cannot touch them wastes their time.
        if any("is stale" in p or "signature" in p for p in problems):
            print("\nFor stale data: run `python build_profile_site.py` and commit "
                  "the result.", file=sys.stderr)
        if any("CNAME says" in p or "names no host" in p for p in problems):
            print("\nFor the hostname: candidate_profiles_site/CNAME is the source "
                  "of truth. Update the pages, robots.txt and sitemap.xml to match "
                  "it.", file=sys.stderr)
        return 1

    print("\n[ok] committed data is in sync with the sources.")
    return 0


def _local_sites(args):
    """Open every website the Census listing gives a local government and
    record what it is now (kyc/localsites.py)."""
    from . import localsites
    codes = [c.strip().upper() for c in (args.states or "").split(",") if c.strip()] or None
    recheck = tuple(v.strip() for v in (args.recheck or "").split(",") if v.strip())
    unknown = [v for v in recheck if v not in localsites.VERDICTS]
    if unknown:
        print(f"[error] --recheck: not a verdict: {', '.join(unknown)}", file=sys.stderr)
        return 2
    budget = args.max_minutes * 60 if args.max_minutes else None
    cache = localsites.check_all(args.root, codes=codes, workers=args.workers, limit=args.limit,
                                 refresh=args.refresh, recheck=recheck, max_seconds=budget)
    counts = localsites.summary(cache)
    total = sum(counts.values())
    print(f"[ok] {total:,} addresses in {localsites.CACHE_PATH}: " + ", ".join(
        f"{counts[v]:,} {v}" for v in localsites.VERDICTS if counts.get(v)))
    withdrawn = sum(counts.get(v, 0) for v in localsites.WITHDRAWN)
    print(f"     {withdrawn:,} withdrawn by the build; {counts.get(localsites.UNREAD, 0):,} could "
          f"not be read and stay linked, marked unchecked")
    return 0


def _guide_sources(args):
    """Open each source the guide, its maps and the 2026 ballot table cite, and
    the statutes the page code links, and record what each answered
    (kyc/guide_sources.py, rule 48). A source that cannot be read concludes
    nothing and stops nothing (rule 8): the command never fails on another
    site's answer."""
    cited = guide_sources_mod.citations(args.root)
    if args.check:
        cache = guide_sources_mod.load_cache(args.root)
    else:
        budget = args.max_minutes * 60 if args.max_minutes else None
        cache = guide_sources_mod.check_all(args.root, workers=args.workers, limit=args.limit,
                                            refresh=args.refresh, max_seconds=budget)
    counts = guide_sources_mod.summary(cache, cited)
    print(f"[ok] {sum(counts.values())} of {len(cited)} cited addresses in "
          f"{guide_sources_mod.CACHE_PATH}: " + ", ".join(
              f"{counts[v]} {v}" for v in guide_sources_mod.VERDICTS if counts.get(v)))
    unread = guide_sources_mod.unread_hosts(cache, cited)
    if unread:
        print("     could not be read (concludes nothing): " +
              ", ".join(f"{host} {n}" for host, n in unread.items()))
    for _level, code, message, detail in guide_sources_mod.problems(cache, cited):
        print(f"  [warn] {code}: {message}")
        for item in detail[:5]:
            print(f"           - {item}")
    return 0


def _localgov(args):
    """Every local government, county by county, checked against the
    published table before anything is written (kyc/localgov.py)."""
    from . import census, localgov
    if getattr(args, "check_sites", False):
        return _local_sites(args)
    table = census.load_cache(args.root)
    if not table:
        print(f"[error] no {census.CACHE_PATH}; run 'census' first", file=sys.stderr)
        return 2
    try:
        by_state = localgov.fetch()
    except localgov.LocalGovError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    problems = localgov.check_against_table(by_state, table)
    if problems:
        print("[error] the listing disagrees with the published table:", file=sys.stderr)
        for problem in problems[:20]:
            print(f"    {problem}", file=sys.stderr)
        return 1
    paths = localgov.save(by_state, args.root)
    total = sum(len(e["governments"]) for s in by_state.values() for e in s["counties"].values())
    print(f"[ok] wrote {len(paths)} files under {localgov.OUT_DIR}: {total:,} governments and "
          f"school systems in {sum(len(s['counties']) for s in by_state.values()):,} counties; "
          f"every count agrees with the published table")
    return 0


def _courts(args):
    """Every state's court of last resort and who sits on it, read from each
    court's own roster (kyc/courts.py); and the District of Columbia's and
    the territories' own highest courts (courts.OWN_COURTS)."""
    from . import courts
    from .government_maps import STATES
    if args.check:
        cache = courts.load_cache(args.root)
        if not cache:
            print(f"[error] no {courts.CACHE_PATH}; run 'courts'", file=sys.stderr)
            return 2
        read, problems = cache["courts"], []
    else:
        pages = {}
        read, problems = courts.fetch(root=args.root, pages=pages)
        # A court that could not be read this time keeps its last good read
        # (rule 8): a timeout is not a court with no members.
        old = courts.load_cache(args.root) or {}
        before = old.get("courts", {})
        # Each justice's photograph from the court's own pages (rule 87):
        # a heavy one is shown all the same and said.
        from . import court_photos
        problems.extend(court_photos.add_justice_photos(read, pages, before))
        for code in sorted(set(courts.COURTS) - set(read)):
            if code in before:
                # With the day it was read, which this run's save does not
                # change: dated by the cache's "fetched", rewritten every
                # run, a court that never read again would never grow old.
                read[code] = dict(before[code], read=before[code].get("read")
                                  or str(old.get("fetched") or "")[:10])
                problems.append(f"{code}: kept the last good read, of {read[code]['read']}")
        problems.extend(courts.shrunk(before, read))
        problems.extend(courts.changed(before, read))
    for code, court in sorted(read.items()):
        short = court["seats"] - court["listed"]
        print(f"  {code}: {court['listed']} of {court['seats']}" + (f" ({short} with nobody listed)"
              if short else "") + (f"; chief {court['chief']}" if court["chief"] else "; no chief listed"))
    curated = courts.curated()
    unfit = courts.curated_errors()
    for problem in unfit:
        print(f"  [error] {problem}", file=sys.stderr)
    problems.extend(courts.curated_stale())
    problems.extend(courts.stale({"courts": read}))
    missing = [c for c in list(STATES) + sorted(courts.OWN_COURTS)
               if c not in read and c not in courts.UNREADABLE and c not in curated]
    for problem in problems:
        print(f"  [warn] {problem}")
    print(f"  {len(read)} courts read; {len(curated)} read by hand from the court's own page "
          f"({', '.join(sorted(curated))}); {len(courts.UNREADABLE)} cannot be read at all"
          + (f"; no recipe or no result for {', '.join(missing)}" if missing else ""))
    own = sorted(c for c in courts.OWN_COURTS if c in read)
    print(f"  of those, the District's and the territories' own courts: {', '.join(own) or 'none'} "
          "(no photograph is read for them)")
    from . import court_photos
    seen = court_photos.counts({"courts": read})
    print(f"  photographs: {seen['shown']} of {seen['members']} justices from their court's own "
          f"pages ({seen['smaller']} shown smaller and {seen['heavy']} at full size, offered "
          "only above the caps); "
          f"{seen['unknown']} could not be read; {seen['none'] + seen['shape']} with none that "
          "passes")
    if not args.check:
        print(f"[ok] wrote {courts.save_cache(read, args.root)}")
    return 2 if unfit else 0


def _voting(args):
    """Each state's official voting pages, as NASS's "Can I Vote" lists them
    (kyc/voting.py): registration status, polling place, absentee and early
    voting, registering."""
    from . import voting
    if args.check:
        cache = voting.load_cache(args.root)
        if not cache:
            print(f"[error] no {voting.CACHE_PATH}; run 'voting'", file=sys.stderr)
            return 2
    else:
        try:
            cache = voting.fetch()
        except voting.VotingError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        print(f"[ok] wrote {voting.save_cache(cache, args.root)}")
    states = cache.get("states") or {}
    print(f"  {len(states)} jurisdictions, {len(voting.PAGES)} official pages each "
          f"(source: {cache.get('source')})")
    links = cache.get("links") or {}
    if links:
        counts = {s: sum(1 for v in links.values() if v == s)
                  for s in (voting.LIVE, voting.UNKNOWN, voting.DEAD)}
        print(f"  opened {len(links)} links: {counts[voting.LIVE]} answered, "
              f"{counts[voting.UNKNOWN]} inconclusive (bot walls, timeouts), "
              f"{counts[voting.DEAD]} dead")
    for line in voting.dead_links(cache):
        print(f"  [dead] {line} - not shown; add an overrides.VOTING_LINKS entry")
    for line in voting.stale_overrides(cache):
        print(f"  [stale override] {line}")
    return 0


def _photo_routes(root):
    """The images every route besides the campaign sites' reached or passed
    over - a court's, a statewide candidate's, an attorney general's
    office's, a judge's, a profile's portrait cache, a legislator's and an
    election office's guide's - for validate's
    ``NOT_A_PORTRAIT`` staleness check (``photos.not_a_portrait`` records
    what each refused)."""
    from . import court_photos, courts, judge_links, officers, portraits, statewide_photos
    from .photos import refused_urls
    out = (court_photos.refused_offered(courts.load_cache(root))
           | statewide_photos.doubted(statewide_photos.load_cache(root)))
    officer_cache = officers.load_cache(root) or {}
    for office in ("ag", "lt", "sos"):
        for row in (officer_cache.get(office) or {}).values():
            if isinstance(row, dict):
                out.update([row.get("photo")] + list(row.get("notPortraits") or ())
                           + [h.get("url") for h in row.get("photoHeavy") or ()
                              if isinstance(h, dict)])
    judges = judge_links.load_cache(root) or {}
    # {nid: [url]}, or the flat list a cache wrote before.
    out.update(refused_urls(judges.get("notPortraits")))
    for entry in (judges.get("judges") or {}).values():
        out.add(judge_links.source_url((entry.get("portrait") or {}).get("source")))
    for record in portraits.load_cache(root).values():
        if isinstance(record, dict):
            # And what a person refused that it stands in for (a nominee's
            # route asked again, nominee_photos.replaced).
            out.update(portraits.addresses(record) + list(record.get("replaces") or ()))
    # A legislator's card: Open States's file, as listed and as loaded.
    from . import legphotos, statelegs
    for roster in ((statelegs.load_cache(root) or {}).get("states") or {}).values():
        for member in roster:
            if member.get("image"):
                out.update([member["image"], statelegs.secure(member["image"])])
    for entry in ((legphotos.load_cache(root) or {}).get("people") or {}).values():
        # And a file the legislature offers that the checks set aside
        # (a seat's file older than its member, one over the caps).
        out.update([entry.get("image"), entry.get("offered")])
    # An election office's guide: the addresses a refusal of a hosted
    # photograph is keyed on, and what a person refused of the guides.
    from . import guide_photos
    guides = guide_photos.load_cache(root) or {}
    for rec in (guides.get("photos") or {}).values():
        if isinstance(rec, dict):
            out.update(guide_photos.own_addresses(rec.get("state"), rec.get("page"),
                                                  rec.get("photo")))
    out.update(refused_urls(guides.get("notPortraits")))
    # The President's, the Vice President's and the Cabinet's (the White
    # House's and the offices' pages: federal_build.withhold_refused).
    from . import federal, federal_build
    out.update(federal_build.photo_addresses(federal.load_cache(root)))
    out.discard(None)
    return out


def _tribes(args):
    """Every tribal government and its leader, as the BIA's Tribal Leaders
    Directory lists them (kyc/tribes.py), for the guide's tribal map."""
    from . import tribes
    if args.check:
        cache = tribes.load_cache(args.root)
        if not cache:
            print(f"[error] no {tribes.CACHE_PATH}; run 'tribes'", file=sys.stderr)
            return 2
    else:
        try:
            cache = tribes.fetch()
        except tribes.TribesError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        print(f"[ok] wrote {tribes.save_cache(cache, args.root)}")
    placed, _ = tribes.placed(cache)
    print(f"  {cache.get('count')} rows, edited {cache.get('edited')}: "
          f"{sum(len(v) for v in placed.values())} listed in {len(placed)} states "
          f"(source: {cache.get('source')})")
    for line in tribes.problems(cache):
        print(f"  [warn] {line}")
    return 0


def _ballotphotos(args):
    """A photograph beside each statewide candidate, by the routes in
    kyc/statewide_photos.py (rules 24, 33, 87 and 91)."""
    import json as _json
    from . import statewide, statewide_photos
    # The budget runs from the command's start (rule 78): the Monday read
    # of 2026-11-09 ran past its step's fifty minutes.
    budget = statewide_photos.Budget(args.max_minutes * 60 if args.max_minutes else None)
    previous = statewide_photos.load_cache(args.root)
    if args.check:
        if not previous:
            print(f"[error] no {statewide_photos.CACHE_PATH}; run 'ballotphotos'", file=sys.stderr)
            return 2
        cache, problems = previous, []
    else:
        lists = statewide.load(args.root)
        if lists is None:
            print(f"[error] no {statewide.CACHE_PATH}", file=sys.stderr)
            return 2
        with open(os.path.join(args.root, "congress_snapshot.json"), encoding="utf-8") as handle:
            snapshot = _json.load(handle)
        from . import statelegs
        legislators = statelegs.load_cache(args.root) or None
        if args.curated_only:
            # Only the photographs a person chose (overrides.STATEWIDE_PHOTOS),
            # where no other route pictures the candidate: nothing else is
            # read, changed or dropped.
            cache, problems = statewide_photos.with_curated(
                previous or {}, statewide_photos.lists_of(lists), legislators=legislators)
        elif args.articles_only:
            # Only the candidates' own articles, as the races' articles link
            # them (rule 33), whatever route pictures them: no photograph is
            # read, changed or dropped.
            late = []
            cache = statewide_photos.with_articles(
                previous or {}, statewide_photos.lists_of(lists), previous,
                budget=budget, unreached=late)
            problems = ([f"the candidates' own articles: {len(late)} race(s) not reached within "
                         f"the time budget, their last read kept: {', '.join(late)}"]
                        if late else [])
        else:
            cache, problems = statewide_photos.fetch(lists, snapshot, previous,
                                                     wikipedia=not args.no_wikipedia,
                                                     budget=budget, legislators=legislators)
        recorded = (cache.get("articles") or {}).values()
        print(f"  candidates' own articles: {sum('article' in r for r in recorded)} linked, "
              f"{sum(r.get('none') == 'not-linked' for r in recorded)} not linked, "
              f"{sum('none' in r and r['none'] != 'not-linked' for r in recorded)} not confirmed "
              f"(read {cache.get('articlesRead')})")
    errors = statewide_photos.problems(cache)
    seen = statewide_photos.counts(cache)
    print(f"  {seen['shown']} statewide candidates' photographs cached ("
          + ", ".join(f"{n} {route}" for route, n in sorted(seen["routes"].items()))
          + f"); {seen['heavy']} of them at full size, offered only above the caps; "
          f"{seen['withheld']} withheld by a person's list or the licence test; "
          f"{seen['waiting']} waiting for a person's look")
    for line in problems:
        print(f"  [warn] {line}")
    for line in errors:
        print(f"  [error] {line}", file=sys.stderr)
    if errors:
        return 2
    if not args.check:
        print(f"[ok] wrote {statewide_photos.save_cache(cache, args.root)}")
    return 0


def _guidephotos(args):
    """The election offices' guides' photographs, hosted here unmodified
    (kyc/guide_photos.py; rules 24, 87, 91 and 101)."""
    from . import guide_photos, photocopies
    if args.check:
        cache, problems = guide_photos.load_cache(args.root), []
    else:
        cache, problems = guide_photos.fetch(args.root)
    errors = guide_photos.problems(cache, photocopies.load(args.root))
    found = guide_photos.counts(cache)
    print("  election offices' guides' photographs: "
          + (", ".join(f"{n} {code}" for code, n in sorted(found.items())) or "none")
          + "".join(f"; not read: {code}, {why}"
                    for code, why in sorted(guide_photos.ELSEWHERE.items())))
    for line in problems:
        print(f"  [warn] {line}")
    for line in errors:
        print(f"  [error] {line}", file=sys.stderr)
    if not args.check:
        print(f"[ok] wrote {guide_photos.save_cache(cache, args.root)}")
        # A heavy one is shown as a smaller copy made now, the way rule
        # 101 makes them, not a day later.
        report = guide_photos.copy_heavy(cache, args.root)
        if report:
            print(f"  smaller copies: {report}")
    return 2 if errors else 0


def _officers(args):
    """Every lieutenant governor and secretary of state, from the NLGA's and
    NASS's own rosters, cross-checked where they overlap (kyc/officers.py)."""
    from . import officers
    from .government_maps import STATES
    if args.check:
        cache = officers.load_cache(args.root)
        if not cache:
            print(f"[error] no {officers.CACHE_PATH}; run 'officers'", file=sys.stderr)
            return 2
    else:
        try:
            cache = officers.fetch(previous=officers.load_cache(args.root))
        except officers.OfficersError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
    incomplete = False
    for office, rows in (("secretaries of state (NASS)", cache["sos"]),
                         ("lieutenant governors (NLGA)", cache["lt"])):
        missing = [c for c in STATES if c not in rows]
        print(f"  {len(rows)} {office}" + (f"; none listed for {', '.join(missing)}" if missing else ""))
        incomplete = incomplete or bool(missing)
    if incomplete and not args.check:
        print("[error] a roster is missing states; the cache is not written", file=sys.stderr)
        return 1
    for code, office, nass, nlga in officers.overlaps(cache["sos"], cache["lt"]):
        print(f"  [warn] {code}: NASS lists {nass} as {office}, NLGA {nlga}; neither is shown")
    ag = cache.get("ag", {})
    confirmed = sum(1 for row in ag.values() if row.get("name") and not row.get("unconfirmed"))
    kept = sum(1 for row in ag.values() if row.get("confirmationKept"))
    print(f"  {confirmed} of {len(STATES)} attorneys general confirmed on their office's own page"
          + (f" ({kept} kept from an earlier read: the site did not answer)" if kept else "") + "; "
          f"{sum(1 for row in ag.values() if row.get('photo'))} with their office's photograph; "
          f"{sum(1 for row in ag.values() if row.get('photoHeavy'))} of them offered only above "
          "the caps (kept, and said)")
    for problem in cache.pop("agProblems", officers.ag_problems(ag)):
        print(f"  [warn] {problem}")
    for problem in cache.pop("sosProblems", []):
        print(f"  [warn] {problem}")
    if not args.check:
        print(f"[ok] wrote {officers.save_cache(cache, args.root)}")
    return 0


def _oge(args):
    """Financial disclosures of the President, the Vice President and the
    Cabinet, from the Office of Government Ethics' index, attributed by
    office (kyc/oge.py). A read that fails keeps the committed cache
    (rule 8)."""
    from . import federal, oge

    executive = federal.load_cache(args.root)
    if executive is None:
        print(f"[error] no {federal.CACHE_PATH}; run 'federal'", file=sys.stderr)
        return 2
    previous = oge.load_cache(args.root)
    if args.check:
        cache = previous
        if not cache:
            print(f"[error] no {oge.CACHE_PATH}; run 'oge'", file=sys.stderr)
            return 2
    else:
        try:
            cache = oge.build(executive, previous=previous)
        except oge.OGEError as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
    people = cache["people"]
    print(f"  {sum(1 for p in people.values() if p['filed'])} of {len(people)} officers in OGE's "
          f"index, {sum(1 for p in people.values() for d in p['documents'] if d['url'])} reports "
          f"linked (read {cache['read']})")
    failed = 0
    for level, code, message, detail in oge.problems(cache, executive):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
        failed += level == "error"
    if not args.check:
        print(f"[ok] wrote {oge.save_cache(cache, args.root)}")
    return 1 if failed else 0


def _votes(args):
    """Every roll call of the Congress the 2026 record is about, from the
    House Clerk's and the Senate's own records, attributed to members by id
    (kyc/rollcalls.py). Resumable: what each run reads is saved as it goes,
    and a source that refuses or fails keeps what was read (rule 8)."""
    from . import rollcalls

    previous = rollcalls.load_cache(args.root)
    if args.check:
        cache = previous
        if not cache:
            print(f"[error] no {rollcalls.CACHE_PATH}; run 'votes'", file=sys.stderr)
            return 2
    else:
        chambers = (args.chamber,) if args.chamber else rollcalls.CHAMBERS
        failed = None
        try:
            cache = rollcalls.fetch(previous, chambers=chambers, limit=args.limit,
                                    pause=args.pause,
                                    save=lambda c: rollcalls.save_cache(c, args.root))
        except rollcalls.RollCallError as exc:
            failed = exc
            cache = rollcalls.load_cache(args.root)
            if not cache:
                print(f"[error] {exc}", file=sys.stderr)
                return 2
        if failed:
            print(f"  [warn] {failed}; what was read is saved, and the next run goes on "
                  "from there")
    for chamber in rollcalls.CHAMBERS:
        part = cache.get(chamber) or {}
        rolls = part.get("rolls") or []
        print(f"  {chamber}: {len(rolls)} roll calls"
              + (f", {rolls[0]['date']} to {rolls[-1]['date']}" if rolls else "")
              + f" (read {part.get('read') or 'never'})")
    for level, code, message, detail in rollcalls.problems(
            cache, legislators.load_snapshot(args.root)):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
    if not args.check:
        print(f"[ok] wrote {rollcalls.CACHE_PATH}")
    return 0


def _vacancies(args):
    """Vacancies in the federal courts, as the courts list them on
    uscourts.gov: current, announced and emergencies (kyc/vacancies.py). A
    list that cannot be read, or whose rows do not add up to its own totals,
    keeps the committed cache (rule 8)."""
    from . import judiciary, vacancies

    if args.check:
        cache = vacancies.load_cache(args.root)
        if not cache:
            print(f"[error] no {vacancies.CACHE_PATH}; run 'vacancies'", file=sys.stderr)
            return 2
    else:
        try:
            cache = vacancies.fetch()
        except vacancies.VacanciesError as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
    print(f"  {cache['totals']['vacancies']} vacancies, {cache['totals']['nominees']} with a "
          f"nominee pending, as of {cache['asOf']}; {len(cache['future'])} announced; "
          f"{sum(1 for r in cache['current'] if r.get('emergency'))} judicial emergencies")
    failed = 0
    for level, code, message, detail in vacancies.problems(
            cache, judiciary=judiciary.load_cache(args.root)):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
        failed += level == "error"
    if not args.check:
        print(f"[ok] wrote {vacancies.save_cache(cache, args.root)}")
    return 1 if failed else 0


def _judiciary(args):
    """Every sitting Article III judge, from the Federal Judicial Center's
    directory, and the Supreme Court's members as the Court lists them
    (kyc/judiciary.py). A source that cannot be read, or reads short, keeps
    the committed cache (rule 8)."""
    from . import federal_courts, judiciary

    previous = judiciary.load_cache(args.root)
    links_only = getattr(args, "links_only", False)
    chiefs_only = getattr(args, "chiefs_only", False)
    disclosures_only = getattr(args, "disclosures_only", False)
    if chiefs_only or disclosures_only:
        if not previous:
            print(f"[error] no {judiciary.CACHE_PATH}; run 'judiciary'", file=sys.stderr)
            return 2
        if chiefs_only:
            _court_chiefs(previous, previous, args)
            if not args.check:
                print(f"[ok] wrote {judiciary.save_cache(previous, args.root)}")
        if disclosures_only:
            _judge_disclosures(previous, args)
        return 0
    if args.check or links_only:
        cache = previous
        if not cache:
            print(f"[error] no {judiciary.CACHE_PATH}; run 'judiciary'", file=sys.stderr)
            return 2
    else:
        try:
            cache = judiciary.fetch(previous=previous)
        except judiciary.JudiciaryError as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
        # The territorial courts' judges, from each court's own site
        # (kyc/territorial_courts.py); a page not read keeps the last roster.
        from . import territorial_courts
        cache["territorial"], trouble = territorial_courts.fetch((previous or {}).get("territorial"))
        for line in trouble:
            print(f"  [warn] territorial court: {line}; its last roster stands")
        # A chief the directory's record cannot settle, from the court's own
        # site (kyc/court_chiefs.py); a page not read keeps the last read.
        _court_chiefs(cache, previous, args)
    # A retired justice is listed apart and never counted as sitting.
    judges = {k: j for k, j in cache["judges"].items() if not j.get("retiredJustice")}
    active = sum(1 for j in judges.values() if j["status"] == "active")
    print(f"  {len(judges)} sitting judges: {active} active, {len(judges) - active} senior "
          f"(directory as of {cache['asOf']})")
    scotus = cache["courts"]["scotus"]
    print("  Supreme Court: " + "; ".join(judges[i]["name"] for i in scotus["judges"]))
    if scotus.get("retired"):
        print("  retired justices, not members: "
              + "; ".join(cache["judges"][i]["name"] for i in scotus["retired"]))
    for kind in ("appeals", "trade", "district", "territorial"):
        ids = [c for c, court in federal_courts.COURTS.items() if court["kind"] == kind]
        listed = [c for c in ids if cache["courts"][c]["listed"]]
        print(f"  {federal_courts.KINDS[kind]}: {len(ids)} courts, "
              f"{sum(cache['courts'][c]['active'] for c in ids)} active and "
              f"{sum(cache['courts'][c]['senior'] for c in ids)} senior judges"
              + ("" if len(listed) == len(ids) else
                 f"; {len(ids) - len(listed)} not in the FJC's directory of Article III judges"))
    failed = 0
    for level, code, message, detail in judiciary.problems(cache):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
        failed += level == "error"
    if not args.check:
        if not links_only:
            print(f"[ok] wrote {judiciary.save_cache(cache, args.root)}")
        # Each judge's Wikipedia article and portrait, joined through the
        # FJC id on Wikidata (kyc/judge_links.py). A failure keeps the last
        # links and does not fail the refresh (rule 8).
        from . import judge_links
        try:
            links = judge_links.refresh(cache, args.root)
        except judge_links.JudgeLinksError as exc:
            print(f"  [warn] judge links: {exc}; the committed links are unchanged")
        else:
            print(f"  judge links: {len(links['judges'])} judges on Wikidata, "
                  f"{sum(1 for j in links['judges'].values() if j.get('portrait'))} portraits, "
                  f"{len(links['problems'])} withheld, {len(links.get('oversized') or [])} "
                  f"offered only over the size caps; {links['unread']} FJC pages to read again")
            for line in links["problems"][:10]:
                print(f"           - {line}")
            print(f"[ok] wrote {judge_links.CACHE_PATH}")
        if not links_only:
            _judge_disclosures(cache, args)
    return 1 if failed else 0


def _load_judge_disclosures(root):
    from . import judge_disclosures
    return judge_disclosures.load_cache(root)


def _court_chiefs(cache, previous, args):
    """Each court's own word on its chief, where a recipe reads it
    (kyc/court_chiefs.py), into *cache*'s ``courtChiefs``. With ``--check``
    the committed reads are only reported."""
    from . import court_chiefs

    if not args.check:
        reads, trouble = court_chiefs.fetch(cache["judges"], (previous or {}).get("courtChiefs"))
        cache["courtChiefs"] = reads
        for line in trouble:
            print(f"  [warn] court chief: {line}")
    for cid, entry in sorted((cache.get("courtChiefs") or {}).items()):
        said = entry.get("words") or entry.get("refused") or "not read"
        print(f"  {cid}: the court's site: {said} ({entry.get('read') or 'never read'})")
    for level, code, message, detail in court_chiefs.problems(cache):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")


def _judge_disclosures(cache, args):
    """The judges' financial disclosure reports as CourtListener holds them,
    joined by FJC id (kyc/judge_disclosures.py). A failed read keeps the
    committed cache and fails nothing (rule 8)."""
    from . import judge_disclosures

    previous = judge_disclosures.load_cache(args.root)
    judges = {k: j for k, j in cache["judges"].items()}
    if args.check:
        found = previous
    else:
        try:
            found = judge_disclosures.fetch(judges, previous)
        except judge_disclosures.JudgeDisclosuresError as exc:
            print(f"  [warn] judges' disclosures: {exc}; the committed cache is unchanged")
            found = previous
        else:
            print(f"[ok] wrote {judge_disclosures.save_cache(found, args.root)}")
    for level, code, message, detail in judge_disclosures.problems(found, judges):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")


def _federal(args):
    """The federal executive (kyc/federal.py): who holds each office, from the
    White House's pages, each office's own page and the Senate's roll calls.
    A source that cannot be read keeps the last good cache (rule 8)."""
    from . import federal

    previous = federal.load_cache(args.root)
    if args.check:
        cache = previous
        if not cache:
            print(f"[error] no {federal.CACHE_PATH}; run 'federal'", file=sys.stderr)
            return 2
    else:
        try:
            cache = federal.fetch(previous=previous)
        except federal.FederalError as exc:
            print(f"[error] {exc}; the committed cache is unchanged", file=sys.stderr)
            return 2
    for person, title in ((cache["president"], "President"),
                          (cache["vicePresident"], "Vice President")):
        print(f"  {title}: {person['name']} ({person.get('party')}), "
              f"{person['termStart']} to {person['termEnd']}")
    for office in cache["offices"]:
        holder = office.get("holder")
        if not holder:
            print(f"  {office['office']}: not listed by the White House")
            continue
        senate = holder.get("senate")
        print(f"  {office['office']}: {holder['name']} - own page {holder['page']['status']}"
              + (", acting" if holder["page"].get("acting") else "")
              + (f"; confirmed {senate['date']}, {senate['yeas']}-{senate['nays']} "
                 f"(vote {senate['vote']})" if senate else "; no Senate roll call found"))
    failed = 0
    for level, code, message, detail in federal.problems(cache):
        print(f"  [{level}] {code}: {message}")
        for line in detail[:10]:
            print(f"           - {line}")
        failed += level == "error"
    if not args.check:
        print(f"[ok] wrote {federal.save_cache(cache, args.root)}")
    return 1 if failed else 0


def _executives(args):
    """Every governor, from the NGA's roster, cross-checked against Wikidata,
    and NCSL's count of each legislature's parties (kyc/executives.py,
    kyc/stategov.py)."""
    from . import executives, stategov
    from .government_maps import STATES
    if args.check:
        cache = executives.load_cache(args.root)
        if not cache:
            print(f"[error] no {executives.CACHE_PATH}; run 'executives'", file=sys.stderr)
            return 2
        governors = cache["governors"]
    else:
        try:
            governors = executives.fetch(previous=executives.load_cache(args.root))
        except executives.ExecutivesError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        for code, gov in sorted(governors.items()):
            if gov.get("unread"):
                print(f"  [warn] {code}: the NGA page has contact fields the parser does not "
                      f"read: {', '.join(gov['unread'])}")
            if gov.get("headshot") and gov.get("headshotBytes") is None:
                print(f"  [warn] {code}: the headshot's size could not be measured; it is left "
                      f"off the card until it can be")
    missing = [code for code in STATES if code not in governors]
    if missing:
        print(f"[error] no governor for {', '.join(missing)}", file=sys.stderr)
        return 1
    if not args.check:
        wikidata = executives.wikidata_governors()
        if not wikidata:
            # Unreachable is not "no record" (rule 8): keep the last run's
            # confirmation for anyone still in office.
            kept = executives.carry_over(governors, executives.load_cache(args.root))
            print(f"  [warn] Wikidata could not be reached; kept the last check for {kept}")
        else:
            # A state its answer says nothing of today - no term held on the
            # day - is no finding either: keep the last check for the same
            # governor there, and say so.
            previous = executives.load_cache(args.root) or {}
            silent = sorted(code for code in governors if code not in wikidata
                            and ((previous.get("governors") or {}).get(code) or {}).get("wikidata"))
            kept = executives.carry_over(governors, previous, silent)
            if silent:
                print(f"  [warn] Wikidata holds no term on today's date for {', '.join(silent)}; "
                      f"kept the last check for {kept}")
        agree, disagree = executives.cross_check(governors, wikidata)
        print(f"  Wikidata confirms {len(agree)} of {len(governors)}")
        for code, ours, theirs in disagree:
            print(f"  [warn] {code}: NGA says {ours!r}, Wikidata {theirs!r}")
        try:
            table = stategov.fetch_ncsl()
        except stategov.StateGovError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        # A table re-dated after the election is kept apart until a person
        # adopts it (rule 54; the incoming-states critique, M10).
        from .cycle import CYCLE, general_election_day
        table, held = stategov.hold_post_election(table, stategov.load_ncsl(args.root),
                                                  general_election_day(CYCLE))
        if held:
            print(f"  [warn] {held}")
        print(f"[ok] wrote {executives.save_cache(governors, args.root)}")
        print(f"[ok] wrote {stategov.save_ncsl(table, args.root)} (NCSL, updated {table['updated']})")
    try:
        _, problems = stategov.build(args.root)
    except stategov.StateGovError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"  [warn] {problem}")
    parties = {}
    for gov in governors.values():
        parties[gov["partyKey"]] = parties.get(gov["partyKey"], 0) + 1
    print(f"  {len(governors)} governors: " +
          ", ".join(f"{n} {k}" for k, n in sorted(parties.items())))
    return 0


def _statelegs(args):
    """Every state legislator from Open States, matched to the district maps."""
    from . import statelegs
    from .government_maps import STATES
    fetched = None
    if args.check or args.images_only:
        cache = statelegs.load_cache(args.root)
        if not cache:
            print(f"[error] no {statelegs.CACHE_PATH}; run 'statelegs'", file=sys.stderr)
            return 2
        by_state = cache["states"]
        fetched = cache.get("fetched")
    else:
        try:
            by_state = statelegs.fetch(STATES)
        except statelegs.StateLegislatorsError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
    unplaced_total = 0
    for code in STATES:
        topo = statelegs.load_map(code, args.root)
        if not topo:
            print(f"  [warn] {code}: no legislative_maps/{code.lower()}.json; run "
                  f"tools/fetch_legislative_maps.py")
            continue
        unplaced = statelegs.match(code, by_state[code], topo)
        unplaced_total += len(unplaced)
        if unplaced:
            reasons = sorted({why for _, why in unplaced})
            print(f"  {code}: {len(unplaced)} not placed on the map ({'; '.join(reasons)}): "
                  + ", ".join(sorted({r['district'] for r, _ in unplaced})[:6]))
    if not args.check and not args.no_images:
        # Each portrait, checked the tristate way: only a definite answer
        # drops one from the page (rule 8).
        report = {}
        images = statelegs.check_images(by_state, previous=statelegs.load_cache(args.root),
                                        report=report)
        # A host that did not answer is said, and concludes nothing (rule 8).
        if report.get("unanswered"):
            print("  [warn] portraits not confirmed, the check concluding nothing (no answer, "
                  "a refusal or a throttle; the last answer stands): "
                  + ", ".join(f"{h} {n}" for h, n in report["unanswered"].items()))
    else:
        images = {code: {"ok": 0, "broken": 0, "notImage": 0, "unknown": 0} for code in by_state}
        for code, records in by_state.items():
            for r in records:
                if r.get("image"):
                    images[code][r.get("imageStatus") or "unknown"] += 1
    broken = {code: c["broken"] for code, c in images.items() if c["broken"]}
    pages = {code: c["notImage"] for code, c in images.items() if c.get("notImage")}
    print(f"  portraits: {sum(c['ok'] for c in images.values()):,} load, "
          f"{sum(broken.values())} confirmed missing and left off the page"
          + (f" ({', '.join(f'{c} {n}' for c, n in sorted(broken.items()))})" if broken else "")
          + f", {sum(pages.values())} answered with no portrait (a page or a pixel) and left off"
          + (f" ({', '.join(f'{c} {n}' for c, n in sorted(pages.items()))})" if pages else "")
          + f", {sum(c['unknown'] for c in images.values()):,} not checked or inconclusive")
    report = statelegs.seats_report(by_state)
    short = [f"{c} {ch} {n}/{s}" for c, v in report.items() for ch, (n, s) in v.items() if n < s]
    over = [f"{c} {ch} {n}/{s}" for c, v in report.items() for ch, (n, s) in v.items() if n > s]
    total = sum(len(v) for v in by_state.values())
    print(f"  {total:,} legislators in {len(by_state)} states; {unplaced_total} not placed")
    if short:
        print(f"  seats with nobody listed: {', '.join(short)}")
    if over:
        print(f"[error] more legislators than seats: {', '.join(over)}", file=sys.stderr)
        return 1
    if not args.check:
        path = statelegs.save_cache(by_state, args.root, fetched=fetched)
        print(f"[ok] wrote {path}")
    return 0


def _photocopies(args):
    """Weigh every portrait the build shows outside Wikimedia and make a
    smaller copy of each over the caps, in headless Chrome (rule 101,
    kyc/photocopies.py)."""
    from . import photocopies
    if args.check:
        issues = photocopies.problems(photocopies.load(args.root), args.root,
                                      photocopies.gather(args.root))
        for level, code, message in issues:
            print(f"  [{level}] {code}: {message}")
        return 1 if any(level == "error" for level, _, _ in issues) else 0
    report = photocopies.run(args.root, limit=args.limit, max_minutes=args.max_minutes,
                             force=args.force)
    print("  " + ", ".join(f"{n} {k}" for k, n in report.items()))
    issues = photocopies.problems(photocopies.load(args.root), args.root,
                                  photocopies.gather(args.root))
    for level, code, message in issues:
        print(f"  [{level}] {code}: {message}")
    print(f"[ok] wrote {photocopies.CACHE_PATH}")
    return 1 if any(level == "error" for level, _, _ in issues) else 0


def _legphotos(args):
    """Portraits of the state legislators Open States has none for, from
    each legislature's own pages and records (kyc/legphotos.py)."""
    from . import legphotos, statelegs
    roster = statelegs.load_cache(args.root)
    if not roster:
        print(f"[error] no {statelegs.CACHE_PATH}; run 'statelegs'", file=sys.stderr)
        return 2
    by_state = roster["states"]
    previous = legphotos.load_cache(args.root)
    if args.check:
        cache = previous
    else:
        codes = {c.upper() for c in args.state} if args.state else None
        fetched = roster.get("fetched") or ""
        year = int(fetched[:4]) if fetched[:4].isdigit() else 0
        cache, counts = legphotos.refresh(by_state, previous, codes=codes, year=year,
                                          force=args.force)
        for code, c in sorted(counts.items()):
            if any(c.values()):
                print(f"  {code}: {c['shown']} shown, {c['oversized']} offered only over the caps, "
                      f"{c['withheld']} withheld, {c['kept']} kept from the last read, "
                      f"{c['none']} not found")
    for code, why in sorted(legphotos.NOT_READ.items()):
        print(f"  {code}: not read: {why}")
    for code, why in sorted(legphotos.SCRIPT_DRAWN.items()):
        print(f"  {code}: as last seen, {why}: a member with no entry there is unread, not unpictured")
    report = legphotos.report(cache, by_state)
    need = sum(len(v) for v in legphotos.needing(by_state, unread=True).values())
    for kind, words in (("legislature", "shown from the legislature's own records"),
                        ("oversized", "left out: the legislature offers only a file over "
                                      "300 KB or 1,200 px"),
                        ("withheld", "withheld")):
        found = report.get(kind) or {}
        print(f"  {sum(found.values())} of {need} members without an Open States portrait {words}"
              + (" (" + ", ".join(f"{c} {n}" for c, n in sorted(found.items())) + ")" if found else ""))
    issues = legphotos.problems(cache, by_state)
    for level, code, message in issues:
        print(f"  [{level}] {code}: {message}", file=sys.stderr if level == "error" else sys.stdout)
    if args.check:
        return 1 if any(level == "error" for level, _, _ in issues) else 0
    path = legphotos.save_cache(cache, args.root)
    print(f"[ok] wrote {path}")
    return 0


def _census(args):
    """The Census of Governments' counts of local governments, by state, for
    the guide's local map (kyc/census.py)."""
    from . import census
    if args.check:
        cache = census.load_cache(args.root)
        if not cache:
            print(f"[error] no {census.CACHE_PATH}; run 'census' to fetch it", file=sys.stderr)
            return 2
        print(f"  {census.CACHE_PATH}: {len(cache['states']) - 1} states and D.C., "
              f"{cache['national']['total']:,} local governments ({cache['year']})")
        return 0
    try:
        national, states = census.fetch()
    except census.CensusError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    path = census.save_cache(national, states, args.root)
    print(f"[ok] wrote {path}: {len(states) - 1} states and D.C., "
          f"{national['total']:,} local governments; every column adds up to the table's total")
    return 0


def _geo(args):
    try:
        geo = geo_mod.build(args.root)
    except geo_mod.AtlasError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    path, size = emit.write_geo(geo, args.root)
    print(f"[ok] wrote {path} ({size / 1024:.0f} KB) "
          f"- {len(geo['states'])} states, {len(geo['territories'])} territories")
    try:
        district_maps = districts_mod.build(args.root)
    except districts_mod.DistrictsError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    files = emit.write_districts(district_maps, args.root)
    print(f"[ok] wrote {len(files)} district maps under {emit.DISTRICTS_DIR} "
          f"({sum(size for _, size in files) / 1024:.0f} KB)")
    return 0


def _add_build_flags(parser):
    parser.add_argument("--check", action="store_true",
                        help="validate only; do not write output")
    parser.add_argument("--strict", action="store_true",
                        help="refuse to write when validation reports an error")
    parser.add_argument("--json", action="store_true",
                        help="print the validation report as JSON")


def _subcommand_flags():
    """``--root`` / ``--verbose`` again, for use *after* the subcommand.

    ``build --check --strict --verbose`` is the obvious thing to type, and it
    used to fail with "unrecognized arguments: --verbose" because the flag
    existed only on the top-level parser.

    Two details here are load-bearing:

    * The defaults are ``SUPPRESS`` so that ``--verbose build`` is not undone
      by the subparser writing its own default back over the namespace.
    * These are a *separate* parser from the top-level flags rather than one
      shared parent, because ``parents=`` shares the action objects and
      ``set_defaults`` mutates ``action.default`` in place - so seeding a
      default on the top-level parser silently replaced the SUPPRESS in every
      subparser and reintroduced exactly the bug it was meant to prevent.
    """
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--root", default=argparse.SUPPRESS,
                        help="repository root (default: .)")
    shared.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS,
                        help="list every item in a validation finding")
    return shared


def build_parser():
    parser = argparse.ArgumentParser(
        prog="build_profile_site.py",
        description="Build the Know Your Candidate site data from the roster CSVs.",
    )
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    parser.add_argument("--verbose", action="store_true",
                        help="list every item in a validation finding")
    parser.add_argument("--version", action="version",
                        version=f"know-your-candidate {__version__}")

    shared = _subcommand_flags()
    sub = parser.add_subparsers(dest="command")

    def add(name, **kwargs):
        return sub.add_parser(name, parents=[shared], **kwargs)

    _add_build_flags(add("build", help="generate candidate_profiles_site/data/*.js"))

    add("fetch", help="refresh DW-NOMINATE scores from Voteview")
    add("geo", help="regenerate the map geometry: the state atlas and every "
                    "state's district maps")
    add("verify", help="check the committed data still matches the sources")

    disc = add("disclosures", help="link members to their filed financial disclosures")
    disc.add_argument("--check", action="store_true",
                      help="use the committed cache; make no network call")

    rec = add("record", help="the frozen record of the cycle's races (kyc/record.py)")
    rec.add_argument("--freeze", action="store_true",
                     help="write it from the sitting Congress; refuses to overwrite")
    rec.add_argument("--force", action="store_true", help="replace an existing record")

    res = add("results", help="resolve primary results: who is still in each race")
    res.add_argument("--check", action="store_true",
                     help="use the committed cache; make no network call")

    gov = add("governors", help="who was elected governor, as each race's own article and "
                                "the Northern Mariana Islands' Commission call it (rule 107)")
    gov.add_argument("--check", action="store_true",
                     help="report the committed cache; make no network call")
    gov.add_argument("--max-minutes", type=float, default=None,
                     help="start no race after N minutes; the rest keep their last read")
    gov.add_argument("--race", action="append", default=None,
                     help="read only this race id (G-GA-2026); may be given more than once")

    camp = add("campaigns", help="look up campaign websites from FEC committee filings")
    camp.add_argument("--check", action="store_true",
                      help="report coverage from the committed cache; no network")
    camp.add_argument("--limit", type=int, default=None,
                      help="look up at most N committees this run")
    camp.add_argument("--refresh", action="store_true",
                      help="look everyone up again, not just the uncached")

    odds = add("odds", help="market prices and polling averages for the 2026 races")
    odds.add_argument("--check", action="store_true",
                      help="report coverage from the committed cache; no network")

    rich = add("enrich", help="read candidates' Wikipedia infoboxes and campaign sites")
    rich.add_argument("--check", action="store_true",
                      help="report what the committed cache fills; no network")
    rich.add_argument("--limit", type=int, default=None,
                      help="read at most N people this run")
    rich.add_argument("--refresh", action="store_true",
                      help="read everyone again, not just those read over six days ago")
    rich.add_argument("--render", type=int, default=enrich.RENDER_LIMIT, metavar="N",
                      help="draw at most N campaign sites with no portrait in a headless "
                           "browser and read them again (0: none)")
    rich.add_argument("--unreachable", action="store_true",
                      help="read again only the committee sites the last read could not reach")

    field = add("field", help="refresh the FEC register of 2026 candidates")
    field.add_argument("--check", action="store_true",
                       help="use the committed cache; make no network call")

    congress = add("congress",
                   help="reconcile the rosters against the authoritative membership")
    congress.add_argument("--check", action="store_true",
                          help="use the committed snapshot; make no network call")
    congress.add_argument("--apply", action="store_true",
                          help="write the drift into the roster CSVs: add the newly "
                               "seated, renew terms, archive whoever the records say left")
    congress.add_argument("--snapshot", metavar="FILE",
                          help="take the membership from FILE, a congress_snapshot.json, "
                               "instead of downloading it (a rehearsal)")
    congress.add_argument("--historical", metavar="FILE",
                          help="read legislators-historical.json from FILE instead of "
                               "downloading it")

    local = add("localgov", help="every local government, county by county (Census listing)")
    local.add_argument("--check-sites", action="store_true",
                       help="open every listed website and record what it is now "
                            "(data/local_sites.json); one request at a time per host")
    local.add_argument("--workers", type=int, default=24,
                       help="hosts checked at once (default 24)")
    local.add_argument("--limit", type=int, default=None,
                       help="check at most this many addresses this run (it resumes)")
    local.add_argument("--max-minutes", type=float, default=None,
                       help="open no new address after this many minutes, then save and stop "
                            "(it resumes); keep it well inside a CI step's time limit")
    local.add_argument("--refresh", action="store_true",
                       help="check every address again, not only those due")
    local.add_argument("--recheck", default="",
                       help="also check again every address with these verdicts, comma-separated "
                            "(after a change to how one is reached; gambling stays for a person)")
    local.add_argument("--states", default="",
                       help="only these states, comma-separated codes")

    sources_cmd = add("guidesources", help="open each source the guide, its maps and the 2026 "
                                           "ballot table cite, and the statutes the page code "
                                           "links; record what each answered "
                                           "(data/guide_sources.json)")
    sources_cmd.add_argument("--check", action="store_true",
                             help="report the committed cache; make no network call")
    sources_cmd.add_argument("--workers", type=int, default=8,
                             help="hosts read at once (default 8); one request at a time per host")
    sources_cmd.add_argument("--limit", type=int, default=None,
                             help="open at most this many addresses this run, oldest first")
    sources_cmd.add_argument("--max-minutes", type=float, default=None,
                             help="open no new address after this many minutes, then save and "
                                  "stop (it resumes); keep it well inside a CI step's time limit")
    sources_cmd.add_argument("--refresh", action="store_true",
                             help="open every address again, not only those due")

    courts_cmd = add("courts", help="every state's highest court and its members, from the courts")
    courts_cmd.add_argument("--check", action="store_true",
                            help="report the committed cache; make no network call")

    guides_cmd = add("guidephotos", help="the election offices' guides' photographs (Washington's "
                                         "voters' guide, Alaska's pamphlet), hosted unmodified")
    guides_cmd.add_argument("--check", action="store_true",
                            help="report the committed cache; make no network call")

    photos_cmd = add("ballotphotos", help="photographs of the statewide candidates: the holder's "
                                         "office photograph, members by bioguide id, the "
                                         "official guides, the race's own Wikipedia article")
    photos_cmd.add_argument("--check", action="store_true",
                            help="report the committed cache; make no network call")
    photos_cmd.add_argument("--no-wikipedia", action="store_true",
                            help="read only the official guides and members; keep the "
                                 "Wikipedia photographs last read")
    photos_cmd.add_argument("--articles-only", action="store_true",
                            help="read only the article each race's Wikipedia article links for "
                                 "a candidate for governor; change no photograph")
    photos_cmd.add_argument("--curated-only", action="store_true",
                            help="read only the photographs a person chose "
                                 "(overrides.STATEWIDE_PHOTOS); change no other photograph")
    photos_cmd.add_argument("--max-minutes", type=float, default=None,
                            help="begin no race's article after this many minutes, then save "
                                 "and stop, keeping the last read of every race not reached "
                                 "(the oldest are read first next time); keep it well inside "
                                 "a CI step's time limit")

    tribes_cmd = add("tribes", help="every tribal government and its leader (BIA Tribal Leaders "
                                    "Directory)")
    tribes_cmd.add_argument("--check", action="store_true",
                            help="report the committed cache; make no network call")

    voting_cmd = add("voting", help="each state's official voting pages (NASS Can I Vote)")
    voting_cmd.add_argument("--check", action="store_true",
                            help="report the committed cache; make no network call")

    officers_cmd = add("officers", help="every lieutenant governor and secretary of state (NLGA, NASS)")
    officers_cmd.add_argument("--check", action="store_true",
                              help="report the committed cache; make no network call")

    jud = add("judiciary", help="every sitting federal judge (Federal Judicial Center) and the "
                                 "Supreme Court as the Court lists it")
    jud.add_argument("--check", action="store_true",
                     help="report the committed cache; make no network call")
    jud.add_argument("--links-only", action="store_true",
                     help="read only the judges' Wikipedia articles and portraits "
                          "(kyc/judge_links.py), for the committed directory")
    jud.add_argument("--chiefs-only", action="store_true",
                     help="read only each court's own word on its chief where the directory's "
                          "record cannot settle it (kyc/court_chiefs.py)")
    jud.add_argument("--disclosures-only", action="store_true",
                     help="read only the judges' financial disclosures as CourtListener holds "
                          "them (kyc/judge_disclosures.py), for the committed directory")

    og = add("oge", help="financial disclosures of the President, the Vice President and the "
                         "Cabinet, from the Office of Government Ethics")
    og.add_argument("--check", action="store_true",
                    help="report the committed cache; make no network call")

    mem = add("members", help="members' platforms (official sites), education and careers "
                              "(their Wikipedia infobox), contact pages and district offices")
    mem.add_argument("--check", action="store_true",
                     help="report what the committed cache fills; no network")
    mem.add_argument("--limit", type=int, default=None,
                     help="read at most N official sites this run")
    mem.add_argument("--id", action="append", default=None,
                     help="read this member's official site again (a bioguide id; repeatable)")
    mem.add_argument("--all", action="store_true",
                     help="read every member's official site again, however recent the last read")
    mem.add_argument("--no-sites", action="store_true",
                     help="read the district offices and articles only")

    vt = add("votes", help="every roll call of the Congress, from the House Clerk's and the "
                           "Senate's records, attributed to members by id")
    vt.add_argument("--check", action="store_true",
                    help="report the committed cache; make no network call")
    vt.add_argument("--chamber", choices=("house", "senate"),
                    help="read one chamber only")
    vt.add_argument("--limit", type=int, default=None,
                    help="read at most this many roll calls a chamber this run")
    vt.add_argument("--pause", type=float, default=1.0,
                    help="seconds between requests (never less than 1)")

    hist = add("history", help="the public offices each person has held: Congress from "
                               "congress-legislators, other offices from Wikidata")
    hist.add_argument("--check", action="store_true",
                      help="report the committed cache; make no network call")

    seats = add("seats", help="each seat's last election: the Clerk of the House's official "
                              "statistics, checked against a second compilation")
    seats.add_argument("--check", action="store_true",
                       help="report the committed cache; make no network call")

    out = add("outside", help="independent expenditures for and against each candidate, "
                              "from the FEC")
    out.add_argument("--check", action="store_true",
                     help="report the committed cache; make no network call")

    vac = add("vacancies", help="vacancies in the federal courts, as uscourts.gov lists them")
    vac.add_argument("--check", action="store_true",
                     help="report the committed cache; make no network call")

    fed = add("federal", help="the President, the Vice President and the Cabinet, from the "
                              "White House, each office's page and the Senate's votes")
    fed.add_argument("--check", action="store_true",
                     help="report the committed cache; make no network call")

    execs = add("executives", help="every governor, from the National Governors Association")
    execs.add_argument("--check", action="store_true",
                       help="report the committed cache; make no network call")

    legs = add("statelegs", help="every state legislator, from Open States")
    legs.add_argument("--check", action="store_true",
                      help="match the committed cache to the district maps; no network")
    legs.add_argument("--no-images", action="store_true",
                      help="do not check whether each portrait loads")
    legs.add_argument("--images-only", action="store_true",
                      help="check the committed roster's portraits again; do not refetch it")

    photos = add("legphotos", help="state legislators' portraits from each legislature's own records")
    photos.add_argument("--check", action="store_true",
                        help="report the committed cache; make no network call")
    photos.add_argument("--state", action="append", metavar="ST",
                        help="read only this state (repeatable)")
    photos.add_argument("--force", action="store_true",
                        help="read again entries younger than legphotos.RECHECK_DAYS")

    copies = add("photocopies", help="weigh the portraits shown and make smaller copies of the "
                                     "heavy ones in headless Chrome (rule 101)")
    copies.add_argument("--check", action="store_true",
                        help="report the committed copies and what is left; no network")
    copies.add_argument("--limit", type=int, default=None,
                        help="read at most N addresses, oldest first")
    copies.add_argument("--max-minutes", type=float, default=None,
                        help="read no new address after this many minutes, then make the copies, "
                             "save and stop (it resumes)")
    copies.add_argument("--force", action="store_true",
                        help="read again addresses read in the last photocopies.RECHECK_DAYS")

    census = add("census", help="count each state's local governments (Census of Governments)")
    census.add_argument("--check", action="store_true",
                        help="report the committed cache; make no network call")

    pics = add("portraits", help="resolve and verify portrait URLs")
    pics.add_argument("--refresh", action="store_true",
                      help="re-verify every portrait, not just missing ones")

    money = add("finance", help="look up FEC campaign finance totals")
    money.add_argument("--limit", type=int, default=None,
                       help="stop after N lookups (useful on a rate-limited key)")
    money.add_argument("--refresh", action="store_true",
                       help="re-query profiles already cached")
    money.add_argument("--field-only", action="store_true",
                       help="only the challengers still on a ballot, by their own filing")

    _add_build_flags(add("refresh", help="fetch, then build"))
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    # A bare invocation keeps the historical behaviour: just build.
    if args.command is None:
        args.command = "build"
        for flag in ("check", "strict", "json"):
            setattr(args, flag, False)

    if args.command == "fetch":
        return _fetch(args)
    if args.command == "geo":
        return _geo(args)
    if args.command == "legphotos":
        return _legphotos(args)
    if args.command == "photocopies":
        return _photocopies(args)
    if args.command == "census":
        return _census(args)
    if args.command == "statelegs":
        return _statelegs(args)
    if args.command == "localgov":
        return _localgov(args)
    if args.command == "guidesources":
        return _guide_sources(args)
    if args.command == "executives":
        return _executives(args)
    if args.command == "federal":
        return _federal(args)
    if args.command == "judiciary":
        return _judiciary(args)
    if args.command == "vacancies":
        return _vacancies(args)
    if args.command == "history":
        return _history(args)
    if args.command == "members":
        return _members(args)
    if args.command == "seats":
        return _seats(args)
    if args.command == "outside":
        return _outside(args)
    if args.command == "oge":
        return _oge(args)
    if args.command == "votes":
        args.pause = max(1.0, args.pause)
        return _votes(args)
    if args.command == "courts":
        return _courts(args)
    if args.command == "officers":
        return _officers(args)
    if args.command == "voting":
        return _voting(args)
    if args.command == "tribes":
        return _tribes(args)
    if args.command == "ballotphotos":
        return _ballotphotos(args)
    if args.command == "guidephotos":
        return _guidephotos(args)
    if args.command == "verify":
        return _verify(args)
    if args.command == "congress":
        return _congress(args)
    if args.command == "field":
        return _field(args)
    if args.command == "disclosures":
        return _disclosures(args)
    if args.command == "record":
        return _record(args)
    if args.command == "results":
        return _results(args)
    if args.command == "governors":
        return _governors(args)
    if args.command == "campaigns":
        return _campaigns(args)
    if args.command == "enrich":
        return _enrich(args)
    if args.command == "odds":
        return _odds(args)
    if args.command == "portraits":
        return _portraits(args)
    if args.command == "finance":
        return _finance(args)
    if args.command == "refresh":
        code = _fetch(args)
        if code:
            return code
        print()
    return _build(args)


if __name__ == "__main__":
    raise SystemExit(main())
