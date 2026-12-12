# CLAUDE.md

Guidance for working in this repository. See `README.md` for the user-facing
overview.

## What this project is

A non-partisan civic dashboard covering the 119th U.S. Congress and the 2026
midterms. It makes factual claims about real, named people, so **a silent data
error is the worst failure mode here** — worse than a crash, which at least
announces itself. Prefer loud failure and explicit validation over defensive
fallbacks that paper over bad input.

## Architecture

Static site. No backend, no bundler, **no third-party Python packages, and no
third-party CSS or JavaScript on the page either**. Keep it that way: `pandas`
was removed from the pipeline deliberately, and CI fails if a
`requirements.txt` appears, if `pyproject.toml` grows a runtime dependency, or
if a page loads a remote script, stylesheet or font.

```text
*.csv (repo root)           ──┐
us_atlas_states_topo.json   ──┤
district_maps/*.json        ──┤   (every state's districts; tools/fetch_district_maps.py)
legislative_maps/*.json     ──┤   (state senate and house districts, counties; tools/fetch_legislative_maps.py)
local_governments/*.json    ──┤   (every local government, from the Census listing; localgov)
local_maps/*.json           ──┤   (every incorporated place and county subdivision, a point each; tools/fetch_local_maps.py)
lookup_maps/*.json          ──┤   (ZIP code areas' shares, finer lines for a location; tools/fetch_lookup_maps.py)
congress_snapshot.json      ──┤
data/fec_field.json         ──┤   (the FEC's 2026 candidate register)
data/disclosures.json       ──┤
data/primary_results.json   ──┤
data/governor_results.json  ──┤   (who was elected governor, as each race's article and the CNMI Commission call it, each call checked against the office's count: governors; read into stategov.js, rule 107)
data/committees.json        ──┤   (committee rosters, with rank and title)
data/campaigns.json         ──┤
data/enrichment.json        ──┤
data/odds.json              ──┤
data/census_governments.json ─┤
data/state_legislators.json ──┤
data/legislator_photos.json ──┤   (portraits Open States lacks, from each legislature: kyc/legphotos.py)
data/executives.json        ──┤   (every governor, from the NGA)
data/statewide_officers.json ─┤   (lieutenant governors, secretaries of state, attorneys general)
data/courts.json            ──┤   (each state's highest court, from the courts)
data/voting_links.json      ──┤   (each state's official voting pages: NASS Can I Vote)
data/voting_dates.json      ──┤   (each jurisdiction's key dates, from its own pages: hand-edited, kyc/voting_dates.py)
data/statewide_candidates.json ┤  (who is on the ballot for governor and the statewide offices: hand-edited, kyc/statewide.py)
data/statewide_photos.json  ──┤   (those candidates' photographs, by the routes rule 91 names: ballotphotos)
data/guide_photos.json      ──┤   (the election offices' guides' photographs, hosted under photos/: guidephotos)
data/ballot_measures.json   ──┤   (each jurisdiction's statewide questions, from its own list: hand-edited, kyc/ballot_measures.py)
data/local_measures.json    ──┤   (the 50 most populous counties' local questions, from their own documents: hand-edited, kyc/local_measures.py)
data/federal_executive.json ──┤   (President, VP, Cabinet: White House, office pages, Senate votes)
data/judiciary.json         ──┤   (every sitting federal judge: FJC directory; the Supreme Court's own list)
data/judicial_vacancies.json ─┤   (vacancies, announced vacancies and emergencies: uscourts.gov)
data/judge_links.json       ──┤   (judges' articles and portraits: FJC slug -> Wikidata P2736)
data/judge_disclosures.json ──┤   (judges' financial disclosures: CourtListener's bulk files, by FJC judge id)
data/court_districts.json   ──┤   (which district court covers each county: 28 U.S.C. 81-131)
data/political_history.json ──┤   (public offices held: congress-legislators; Wikidata the article confirms)
data/oge_disclosures.json   ──┤   (the executive's financial reports: Office of Government Ethics, by office)
data/tribal_leaders.json    ──┤   (every tribal government and its leader: BIA Tribal Leaders Directory)
data/local_sites.json       ──┤   (each local government's listed website, opened: localgov --check-sites)
data/guide_sources.json     ──┤   (each source the guide and the ballot table cite, opened: guidesources; rule 48)
data/members.json           ──┤   (members' platforms, education, careers, offices: members)
data/roll_calls.json        ──┤   (every roll call of the Congress: House Clerk, Senate LIS; votes)
data/record_2026.json       ──┤   (the frozen 2026 race set: record --freeze)
data/seat_history.json      ──┤   (each seat's elections, 2018-2024: the Clerk's statistics, checked; seats)
data/outside_spending.json  ──┤   (independent expenditures by candidate: FEC Schedule E; outside)
data/departed_members.json  ──┤   (who left this Congress: congress, from legislators-historical)
data/photo_copies.json      ──┤   (each heavy portrait's original and its copy, and each photograph hosted here: rule 101)
data/partisan_composition.json ┴─> kyc/ ──> candidate_profiles_site/
                                             data/people/meta.js (the build's figures and signature)
                                             data/people/index.js (everyone's cards and search fields, every race)
                                             data/people/words.js (the profiles' own words the grid's search reads, on a query; rule 94)
                                             data/people/*.js   (one state's whole records and races; rule 94)
                                             data/geo.js        (SVG path data for the map)
                                             data/odds.js       (market prices, polling averages)
                                             data/government.js (the guide's maps: kyc/government_maps.py)
                                             data/stategov.js   (governors, chamber control, trifectas)
                                             data/stategov/*.js (one state's part of it, for its own state page; rule 94)
                                             data/measures.js   (the statewide questions: kyc/ballot_measures.py)
                                             data/localmeasures/*.js (the counties covered, and one state's local questions: kyc/local_measures.py)
                                             data/search.js     (the search's places and bodies: kyc/search_index.py)
                                             data/legislature/*.js (one state legislature per state)
                                             data/local/*.js    (one state's counties and governments)
                                             data/courtcounties.js (each county's federal district court)
                                             data/districts/*.js (one district map per state)
                                             data/lookup/*.js   ("Find who represents you", one per state, and the index: kyc/lookup.py)
                                             states/*.html      (generated, one per state)
                                             districts/*.html   (generated, one per state)
                                             government/*.html  (generated: Know Your Government, kyc/government_text.py)
                                             legislature/index.html, counties/index.html (generated directories)
                                             legislature/*.html (generated, one per state)
                                             counties/*.html    (generated, one per state)
                                             federal/index.html (generated: the federal government)
                                             courts/*.html      (generated, one per federal court)
                                             data/federal.js    (the executive, the Supreme Court, the courts)
                                             data/judiciary/*.js (one federal court's judges, and the judges' search)
                                             data/votes/*.js    (each chamber's roll calls, loaded by the profile dialog on demand)
                                             about.html, 404.html (generated: the site's frame, kyc/pages.py)
                                             ballot.html        (generated: Your ballot, drawn by kyc-ballot.js)
                                             districts/index.html, courts/index.html (generated directories)
                                             p/*.html, r/*.html (generated share pages: one per profile and race, kyc/share.py)
                                             o/*.html           (generated share pages: one per federal official and judge, kyc/official_share.py,
                                                                 and per governor and candidate for governor, kyc/governor_share.py)
                                             photos/*.jpg       (smaller copies of heavy portraits, by hash: photocopies)
                                             site.webmanifest   (generated)
                                             sitemap.xml        (generated)
                                             ├──> index.html    (grid, races, profiles)
                                             └──> map.html      (partisan map)
                                             assets/kyc.css
                                             assets/kyc.js
                                             assets/kyc-odds.js
                                             assets/kyc-cards.js
                                             assets/kyc-profile.js
                                             assets/kyc-senate.js
                                             assets/kyc-search.js
                                             assets/kyc-directory.js
                                             assets/kyc-map.js
                                             assets/kyc-state.js
                                             assets/kyc-districts.js
                                             assets/kyc-usmap.js
                                             assets/kyc-regionmap.js
                                             assets/kyc-legislature.js
                                             assets/kyc-local.js
                                             assets/kyc-stategov.js
                                             assets/kyc-guide.js
                                             assets/kyc-official.js
                                             assets/kyc-federal.js
                                             assets/kyc-share.js
                                             assets/kyc-findrep.js
                                             assets/kyc-localmeasures.js
                                             assets/kyc-ballot.js
```

- The root CSVs are the editorial source of truth. The state atlas and
  `congress_snapshot.json` are vendored inputs: refreshed by a command, never
  hand-edited. So is `district_maps/`, written by `tools/fetch_district_maps.py`
  from Census boundaries and each redrawn state's own enacted-plan file.
- Everything in `data/` is **generated**. Never edit `people/*.js`, `geo.js`,
  `odds.js` or `districts/*.js` by hand. `portraits.json`, `finance.json`, `fec_field.json`,
  `disclosures.json`, `primary_results.json`, `committees.json`,
  `campaigns.json`, `enrichment.json`, `odds.json`,
  `census_governments.json`, `state_legislators.json`, `legislator_photos.json`, `executives.json`,
  `partisan_composition.json`, `statewide_officers.json`, `courts.json`, `voting_links.json`, `voting_dates.json`,
  `statewide_candidates.json`, `statewide_photos.json`, `guide_photos.json`, `ballot_measures.json`,
  `local_measures.json`,
  `federal_executive.json`, `judiciary.json`, `judicial_vacancies.json`,
  `judge_links.json`, `judge_disclosures.json`, `court_districts.json`,
  `political_history.json`, `oge_disclosures.json`, `tribal_leaders.json`, `local_sites.json`,
  `governor_results.json`,
  `seat_history.json`, `outside_spending.json`
  and `departed_members.json` are caches, but
  they *are* hand-editable. `stategov.js` is generated from `executives.json`,
  `partisan_composition.json`, `state_legislators.json`,
  `statewide_officers.json`, `courts.json`, `statewide_candidates.json`,
  `statewide_photos.json`, `guide_photos.json`, `photo_copies.json`,
  `political_history.json`, `governor_results.json` (rule 107) and
  `primary_results.json` (the day the results
  were read), with `kyc/ballot2026.py`: which state offices and legislative seats are on
  the 2026 ballot, a curated table citing each state's own record.
  `members.json` (`members`, rule 86) is a hand-editable cache too, and so
  is `guide_sources.json` (`guidesources`, rule 48), which no page reads:
  only the build's warnings.
  `roll_calls.json`, written by `votes`, is a cache too; `data/votes/*.js`
  is generated from it alone.
- `index.html` / `map.html` are **hand-maintained templates**. The build reads
  them to check they load the right scripts in the right order, and rewrites
  nothing in them but the version stamps on their asset URLs (rule 76); they
  must carry the frame `kyc/pages.py` writes (navigation, footer line,
  sidebar freshness line, the home page's structured data: `emit.check_nav`).
  `states/*.html`, `districts/*.html`, `government/*.html`, `about.html`,
  `404.html` and `sitemap.xml` are the opposite: generated from `kyc/pages.py` (the
  guide's words from `kyc/government_text.py`) on every build, never
  edited by hand, and `verify` fails when one on disk is not what the
  template would write.
- Shared page behaviour belongs in `assets/`, not in a page. Neither page
  contains an inline `<script>` block of code. The one inline block allowed
  is structured data (`<script type="application/ld+json">`, written by
  `pages.jsonld`), and `emit.inline_script_problems` fails any other, or one
  that does not parse as JSON.

## Commands

```bash
python build_profile_site.py                  # build (offline)
python build_profile_site.py build --check    # validate only
python build_profile_site.py verify           # committed data matches sources
python build_profile_site.py congress --check # roster vs Congress (offline)
python build_profile_site.py congress --apply # write the drift in: new members, new terms, departures
python build_profile_site.py congress --apply --snapshot FILE  # the same from a file (a rehearsal)
python build_profile_site.py geo              # regenerate map geometry only (both maps)
python build_profile_site.py congress         # refresh membership, and who has left this Congress (network)
python build_profile_site.py field --check    # who is running, from the FEC
python build_profile_site.py disclosures      # House and Senate disclosure links
python build_profile_site.py results          # who is still in, from Wikipedia (Louisiana's qualified list and its own House results; the states' certified ballots)
python build_profile_site.py governors        # who was elected governor (each race's article; the CNMI Commission's page); rule 107
                                              # --max-minutes N: no race begun after N minutes; the rest keep their last read
gh workflow run refresh.yml -f results_only=true  # the field and the results alone, about 45 minutes to the page: read them often after an election
python build_profile_site.py record           # the frozen 2026 race record (--freeze writes it; refuses to overwrite)
python build_profile_site.py campaigns        # campaign websites from FEC committees
python build_profile_site.py enrich           # fill gaps; check every campaign site
python build_profile_site.py odds             # market prices and polling averages (writes odds.js)
python build_profile_site.py census           # local governments by state (Census of Governments)
python build_profile_site.py statelegs        # every state legislator (Open States), matched to districts
python build_profile_site.py legphotos       # their portraits Open States lacks, from each legislature's own records
python build_profile_site.py localgov         # every local government (Census listing), checked
python build_profile_site.py localgov --check-sites  # open every listed local website; resumes (rule 78)
python build_profile_site.py guidesources     # open every source the guide, its maps and the ballot table cite (rule 48)
                                              # --max-minutes N: nothing new opened after N minutes; the rest keep their last read
python build_profile_site.py executives       # every governor (NGA), and NCSL's party counts
python build_profile_site.py officers         # lieutenant governors (NLGA), secretaries of state (NASS), attorneys general
python build_profile_site.py courts           # each state's highest court, from the court's own roster, and its justices' photographs
python build_profile_site.py ballotphotos     # the statewide candidates' photographs (official guides, members, the race's Wikipedia article)
                                              # --max-minutes N: no race begun after N minutes; the rest keep their last read
python build_profile_site.py guidephotos      # the election offices' guides' photographs (WA voters' guide, AK and OR pamphlets), hosted here
python build_profile_site.py voting           # each state's official voting pages (NASS Can I Vote)
python build_profile_site.py federal          # the President, VP and Cabinet (White House, office pages, Senate roll calls)
python build_profile_site.py judiciary        # every sitting federal judge (FJC) and the Supreme Court as the Court lists it;
                                              # the territorial courts' judges from their own sites; judges' Wikidata links
python build_profile_site.py judiciary --links-only  # only the judges' articles and portraits (rule 82), for the committed directory
python build_profile_site.py judiciary --chiefs-only  # only a court's own word on its chief, where the directory's record cannot say (rule 82)
python build_profile_site.py judiciary --disclosures-only  # only the judges' financial disclosures as CourtListener holds them (rule 82)
python build_profile_site.py vacancies        # vacancies in the federal courts, as uscourts.gov lists them
python build_profile_site.py history          # public offices each person has held (congress-legislators, Wikidata, Wikipedia)
python build_profile_site.py oge              # the executive's financial reports (Office of Government Ethics), by office
python build_profile_site.py members          # members' education and careers (Congressional Directory), platform (official site), offices
python build_profile_site.py tribes           # every tribal government and its leader (BIA Tribal Leaders Directory)
python build_profile_site.py votes            # every roll call of the Congress (House Clerk, Senate LIS); resumes (rule 89)
python build_profile_site.py seats            # each seat's last election (the Clerk's statistics; checked against MIT or Wikipedia)
python build_profile_site.py outside          # outside spending for and against each candidate (FEC Schedule E, by candidate id)
python build_profile_site.py photocopies      # weigh every portrait shown outside Wikimedia; copy the heavy ones in headless Chrome (rule 101)
python tools/fetch_legislative_maps.py        # state senate and house boundaries (Census, network)
python tools/fetch_local_maps.py              # every incorporated place and county subdivision, for the county pages (Census, network)
python tools/fetch_lookup_maps.py             # ZIP code areas and finer lines, for "Find who represents you" (Census, network)
python tools/fetch_court_districts.py         # which federal district court covers each county (28 U.S.C. 81-131, govinfo, network)
python tools/rehearse_changeover.py --out DIR # December's specials and January 3, on a copy outside the repo (CI runs it)
python -m unittest discover tests             # 3866 tests, no dependencies
npm install && npm test                       # 5446 real-DOM checks (needs jsdom)
```

Only `fetch`, `portraits`, `finance`, `field`, `disclosures`, `results`,
`campaigns`, `enrich`, `odds`, `census`, `statelegs`, `legphotos`, `localgov`, `guidesources`, `executives`,
`officers`, `courts`, `ballotphotos`, `guidephotos`, `governors`, `voting`, `federal`, `judiciary`, `vacancies`, `history`, `oge`, `tribes`, `members`, `votes`, `seats`, `outside`, `photocopies` and `congress` touch the network, as do the four `tools/fetch_*_maps.py` scripts and `tools/fetch_court_districts.py`. Run the
unit tests and `build --check` after touching the pipeline; run `npm test`
after touching a page or anything in `assets/`. Run `verify` before committing
generated data.

## Rules that exist because of real bugs

Each of these was a shipped defect found by measurement. Do not undo them.

1. **Derive election flags in Python, not in the page.** `isCandidate`,
   `seatUp2026`, `seekingReelection2026`, `raceId` and the 2026 Senate seat
   table live in `kyc/`. They were previously duplicated byte-for-byte in both
   HTML files — two places to fix, two places to drift.

2. **All 435 House seats are up every cycle.** House terms are two years, so
   `seatUp2026` is true for every House member. It previously read true *only*
   for retiring members — exactly the people not on the ballot.

3. **Key people on (name, state), never on name alone.** Rep. Mike Rogers
   (AL-3) and 2026 Senate candidate Mike Rogers (MI) are different people. A
   name-keyed photo override put one man's face on the other's profile, and a
   name-keyed dedup silently deleted six candidate records.

4. **Normalise districts in the pipeline, not in template strings.** Member
   CSVs say `"District 3"`, candidate CSVs say `"TX-32"`. Rendering these raw
   produced `House • AL-District 3` and `House • TX-TX-32`. The page renders
   `item.officeLabel` and never rebuilds it; three separate copies of that
   rebuild have been deleted.

5. **Match longer state names first.** `"VIRGINIA" in "WEST VIRGINIA"` is true.
   Also: only read bare two-letter codes from the *original* casing, or
   uppercased prose turns "in", "or" and "me" into Indiana, Oregon and Maine.
   The grid's search matched words as substrings, so "Kansas" returned
   Arkansans first and "TX-3" all of TX-30 to TX-39 (audit 2026-10-17,
   GRID-03/04). A search word matches where a word starts, and a query that
   is a state's whole name or code, or a district however written, is that
   place (`KYC.queryScore`), never text. The grid did not read the casing:
   it lowercased its query before anything read it, so `KYC.parsePlace`
   took any code before any words as the place - "as delegate" was American
   Samoa's Delegate, "as delegation" its members and "in congress" Indiana's
   members of Congress - while the answers above the cards, reading the
   query as typed, called the same words words. A first fix asked
   `parsePlace` for capitals and lost "AL at large", typed in capitals, to
   the lowercasing. The grid keeps the query as typed, in its state and its
   address (`#/?q=` keeps its capitals), and a state page's own search
   reads it as typed too; every reader folds it itself, and a change of
   capitals alone is a new query. The codes that are also words or names are one table in
   kyc.js (`KYC.codeIsWord`), which the answers read too (rule 12): such a
   code beside words that name no district is a place only typed in
   capitals ("AS delegate", "IN congress") or as its AP abbreviation with
   the period ("Pa. senate", "Va. house", "La.", "Mo."; never "W.Va."'s
   "Va.", and not "Ms.", "Mt." or "Co."); alone, or before a district ("al
   3", "al at large", "me 2"), it is the place however typed; a code that
   is no word ("tx") and a state's name are places in any case
   (`testCodeWords` asks every code). Its review found the cost: a reader
   on a phone types in lower case, and "pa senate", Pennsylvania's two
   senators before, became 120 profiles led by Padilla with no word of
   why. Read as words, such a query's results line says what the capitals
   would name and offers that search ("For Pennsylvania’s Senate seats,
   type the code in capitals: Search “PA senate”", `KYC.queryHint`); it
   never reads the query as the place itself. Its second read found three
   more, each now held by a check. A state page has no results line to
   say so, and "oh delegation" hid all 33 of Ohio's cards: on a state's own
   page its own code, in any case, is that state, the page holding no one
   else, while another state's code that is a word stays a word. The hint
   offered "American Samoa’s Senate seats", which do not exist: a place
   the build counts no senator for has none to name, and the line says
   "American Samoa has no seat in the U.S. Senate", typed in capitals or
   not. And it was offered where the reader's own filters or view (the
   House chip, the Senate view for a delegate, the races view) leave the
   capitals form nobody: it is offered only where that search, under them,
   shows someone, and its button keeps them.

6. **A filed `$0` is not missing data.** `fmt_curr(0)` returns `"$0.00"`.

7. **Write output atomically.** `emit.py` writes to a temp file and renames.
   The previous in-place HTML surgery could truncate a 900 KB page to one
   character if its end-marker search failed.

8. **Never discard on an inconclusive network check.** `portraits.check_image`
   is deliberately tristate. Treating HTTP 429 as "broken" silently threw away
   ~160 working portraits. Nor let one source stop the others: a refresh step
   whose source cannot be read keeps its committed cache and the run goes on
   (`continue-on-error`). On 2026-10-19 one association's roster that did not
   resolve in DNS failed the whole daily refresh, money and results with it,
   because four state-government commands ran as one step. And a kept cache
   is not a fix: from at least 2026-10-23 every refresh kept Alaska's
   certified list of 2026-10-17, its guide's photographs and its voting
   links, because `www.elections.alaska.gov` sends the wrong intermediate
   certificate and Python, unlike a browser, does not fetch the right one
   from the certificate's Authority Information Access. A server that sends
   the wrong intermediate is completed from its own certificate's issuer,
   never trusted less: the intermediate is vendored under `kyc/certs/`
   with its source, fingerprints and checks, and `kyc/tls.context()` adds
   it to the default roots, verification on and partial chains off, for
   every reader that fetches Alaska's site.

9. **Never add a topical hint to a Wikipedia search.** `Dan Osborn NE politician`
   pushes his own article out of the results; `Dan Osborn` returns it first.

10. **A placeholder sentence is not data.** `"N/A (No net worth disclosure
    provided in sources)"` was rendered to users verbatim as if it were a
    finding. Everything surfaced on a profile goes through
    `normalize.classify()` in the pipeline and `KYC.renderField` on the page,
    and absences are excluded from search. `map.html` kept its own copy of the
    profile dialog that used `textContent` directly, so it shipped this exact
    bug months after the grid stopped — hence rule 12.

11. **Validate the field, not just its presence.** `"2026 Primary"` sat in a
    Birthdate column and passed a "contains four digits" check. Use
    `looks_like_date()`.

12. **One implementation, not one per page.** The profile dialog builds its own
    DOM in `assets/kyc-profile.js` rather than being pasted into both pages,
    which is what makes a second copy impossible. When both pages need
    something, it goes in `assets/`.

13. **Escape everything, and use delegated listeners.** Card and row markup
    interpolated `item.name`, `item.party` and the office label straight into
    `innerHTML`, and every card carried an `onclick` with a profile id
    interpolated into it. Use `KYC.escapeHtml` / `KYC.escapeAttr` and a
    `data-id` attribute read by one delegated listener. CI greps for
    `onclick=`.

14. **Never load a page's own module before its data.** Each generated file
    assigns a global that the page modules read as they initialise, so the
    wrong `<script>` order renders an empty site with no error anywhere.
    `emit.check_pages` asserts the order.

15. **Do not block pinch-zoom.** `user-scalable=no, maximum-scale=1` was in
    both viewport tags. It fails WCAG 1.4.4.

16. **A roster cannot notice that Congress changed.** The CSVs are accurate -
    checked field by field against `congress-legislators` they disagree about
    nobody - but two representatives seated in September 2026 were absent from
    the site and nothing said so. `congress_snapshot.json` is the
    authoritative membership; `validate.check_snapshot` makes any drift a
    build error. Never "fix" a drift finding by deleting the check.

17. **Match people on ids, never on surnames.** `SENATE_SEATS_UP_2026` said
    `"SC": "Graham"` for Lindsey Graham; that seat is now Darline Graham
    Nordone's, and the entry kept matching only because she shares the
    surname. The 2026 Senate class is derived from real term dates and matched
    on bioguide id. The same rule sends FEC lookups through the authoritative
    candidate id rather than a name search - the FEC files people under their
    legal name, and a loose match puts someone else's money on a profile.
    Nor is the FEC's incumbent flag (`incumbent_challenge` "I") a record of
    who sits: on 2026-11-12 it began to mark November's winners, weeks before
    they are seated, and `candidates` set every flagged filing aside as "the
    sitting member's" - so Mike McGuire, called for CA-1, lost his profile,
    his race read "Won by" over nobody, and that day's refresh failed its
    page checks. A flagged filing is a member's own only by a record
    (`candidates.to_profiles`): an id on a member's profile, the seat's
    sitting member's exact names, or the seat and both names of a member who
    left this Congress (`departed_member`, from `data/departed_members.json`:
    six former members' filings stay flagged). Any other is a filer, named
    by the build (`filer-flagged-incumbent`), and a called winner past the
    threshold with no profile is a build error (`winner-without-profile`).

18. **Do not answer "is this in sync?" by diffing whole files.** CI used to
    rebuild and `git diff --exit-code`, which conflates sync with build time.
    A rebuild always restamps the timestamp, so keeping the diff quiet meant
    committing the fixed `SOURCE_DATE_EPOCH` date - which the page footer
    shows to readers as the freshness stamp. Generated files carry a content
    signature and `verify` compares that.

19. **Distinguish "we did not look" from "we looked and it is not there".**
    `normalize.NO_FILING` exists because "No data" is a claim about us. The
    FEC is queried for every profile, and 17 sitting members have no filing
    this cycle because they are running for a different seat - which is
    information, not an absence of it. Never fill that gap with the previous
    cycle's figures; 2024 receipts on a 2026 page read as current money.
    The same goes for a share: "Funding sources" is of total receipts,
    loans and transfers included, and a candidate's own loan is their own
    money. Read from four contribution types, Jefferson Shreve, whose
    $2,000,000 loan was 79% of what his campaign received, read "PACs 70%".
    Where an adjustment the FEC deducts leaves a category negative, the
    shares are of the positive parts, and the profile says that sum
    (`fundingBase`) beside the receipts: Shri Thanedar's add up to
    $3,968,600 against $3,194,222 raised. And a challenger's split is read
    from their own filing (`fec.resolve_field`, the endpoint the
    incumbent's comes from), or every challenger beside a member's
    breakdown read "No data"; the daily refresh re-reads the oldest of
    them, a batch a day, and a stopped finance run warns and lets the
    refresh go on to the results.

20. **Check attribution, do not trust it.** An FEC candidate id encodes its
    own office and state, so `validate.check_finance` compares every figure
    against the profile it is about to appear on. Money shown against the
    wrong person looks entirely normal on the page.

21. **The public hostname has one source of truth.** `CNAME` is what GitHub
    Pages serves from; the canonical links, `og:url`, `robots.txt` and
    `sitemap.xml` must agree, and `verify` fails when they do not. A
    half-finished rename looks completely normal locally. Never put a hostname
    in a new file without adding it to `emit._HOST_REFERENCES`. Every own
    address on the home page is checked, its structured data's too, and the
    share card's source (`tools/social-card.html`), whose PNG prints the
    host: after a rename, regenerate it. No image carries the Congress's
    number; the card read "The 119th Congress" until 2026-10 (rule 68).

22. **A roster of challengers is not the field.** 57 curated challengers made
    the site report 436 of 474 races as having no declared challenger when
    only four of them did. The field comes from the FEC. `filedCount` on each
    race counts *everyone* who has filed, at any funding level, so a seat is
    never called uncontested because the people running are under a threshold.

23. **The candidate threshold is statutory, not editorial.** The receipts
    distribution has no natural cliff, so `candidates.STATUTORY_THRESHOLD` is
    the $5,000 at which 52 U.S.C. 30101(2) makes someone a candidate. If it
    ever needs to move, move it to another legal definition, not to a number
    that makes the page look tidy.

24. **Do not guess anyone's portrait.** The bioguide -> Wikipedia mapping
    cannot pick the wrong person; a title guess or a name search can, and
    "Michael Smith" resolves to a stranger. A portrait reaches a profile by
    an id - the Clerk's, congress.gov's and the Biographical Directory's
    photographs by bioguide id, the article the bioguide mapping names -
    through the article the person's ballot page links (rule 33), from the
    campaign site their own committee filed (rule 38), or as an evidenced
    `CANDIDATE_PHOTOS` entry naming a served file, and by no other route,
    for members and curated rows as much as filed candidates. An entry is
    keyed on the profile's id, never a name, and names the page that names
    the person beside the file, its words, why that person is this
    profile's, what a person saw (the person alone) and the day; it stands
    ahead of the automatic routes as the portrait cache's `curated` route:
    Ken Paxton, left a silhouette when the background-people sweep refused
    his Commons photograph, shows his office's portrait this way. The
    photo sweep of 2026-11-17 (the owner's request of 2026-11-15, "lets try
    and fill those photos and any other missing from non eliminated
    canidates") added 43 such entries for members-elect, nominees and
    Louisiana's qualified candidates: 42 every route had left a silhouette,
    and Tom Sell, whose article's lead was a crop of a group tribute nobody
    had looked at (his campaign's photograph of him alone stands ahead of
    it, as a curated entry does): each file found by one reader on a page tied to the person (the campaign site
    their committee filed, or one whose disclaimer names that committee
    exactly; their legislature's page; the article their ballot page links
    and its Commons files), re-opened and confirmed by a second who fetched
    it again as this project (the same bytes, pixel size and sha256) and
    measured the face on the card, and looked at again on a contact sheet.
    A chosen file over the caps is shown smaller from the same file through
    its host's resizer or Photon, weighed and the same shape, the entry's
    file kept as its `original`, else as it is, and said either way
    (`heavy`, `portraits.lighten_curated`, rule 87; twelve were, Charlie
    Hatcher's a 4.4 MB PNG). A frame wider than tall is asked first for the
    width that leaves the 4:5 card's crop 500 pixels of height
    (`photos.card_tall_forms`, never over 1,200 wide; at 500 wide a 3:2
    file left the card 266x333 pixels, soft on a phone), else at 500, and a
    Wix rendition is drawn smaller by Wix's own service, its `/v1/fill/`
    width and height in proportion, before Photon (`photos.host_resized`:
    Patrick Forbes's). A chosen file is weighed as a page is
    served it (`portraits.weigh_as_shown`): Wix sent Elizabeth Fitzgibbon's
    24 KB AVIF as a 379 KB PNG to a request that accepted nothing in
    particular. An entry names one file: a Commons address and a
    description page naming two are refused (the statewide reader showed
    the page's while its record said the address's), and so is an entry
    whose words, tie, seen or credit quote an email address, a street
    address or a phone number (`photos.contact_details`): the first
    Wyoming entry quoted the home address the legislature's record and the
    Secretary of State's list both print, to be committed and published in
    the cache's evidence (rule 64 keeps no contact details either). A ballot link
    withheld as leading elsewhere is withheld before any portrait is taken
    from it (`enrich.withhold_links`).
    `title_is_about` rejects a resolved title that does not contain the
    person's surname - which is how a photograph of an Iran war protest ended
    up on Brian McGinnis's profile via a redirect. The guess came back
    through every other door: on 2026-10-17 the New Jersey and Oregon
    Republican Senate nominees showed a rugby league player and an Olympic
    kayaker from `Special:FilePath/<Name>.jpg`, every member's fallback chain
    ended in the same guesses ("Al_Green.jpg" is the singer), Kansas's
    nominee carried a 1930s photograph found by guessing "Adam Hamilton
    (politician)", and 24 of the 25 "hand-chosen" `CANDIDATE_PHOTOS` URLs
    named files that did not exist. So `photos.py` builds no URL from a
    name, `portraits.route_ok` refuses a cached portrait that did not come
    by one of these routes (it is applied after the results, which carry
    the ballot link), and `validate` fails on any `Special:FilePath` or
    `Special:Redirect` URL in any profile's chain. On 2026-10-19, 417 of
    the 585 people on the November ballot for Congress showed the
    silhouette, so two more routes reach them (`kyc/nominee_photos.py`),
    each taught to `route_ok` by name, so a cached portrait from any other
    route is still refused:
    - a Wikidata item carrying the person's own FEC candidate id (P1839)
      and an image (P18), asked by every id the profile holds: a human,
      the only item any of the person's ids is on, its label ending in
      their surname and carrying one of their given names as the profile
      or the filing writes it (`given_fits`: no nickname table, no prefix;
      "Drew Williams" is not "WILLIAMS, JOHN ANDREW" but through an
      evidenced `overrides.PORTRAIT_NAME_FORMS` entry), and a second tie of
      the item's own - a year of birth the profile's agrees with, else a
      2026 candidacy in their state (P3602), an office held for it (P39,
      or its electoral district, P768), each a label of a whole shape with
      the state in its slot, never the state's name found in it ("Mayor of
      Kansas City, Missouri" is not an office for Kansas, "Ambassador to
      Georgia" is the country's: rule 5), an official website (P856) that
      is their campaign's, or an English article that is the one their
      ballot page links. An id is not proof on its own (rule 82): the
      first version took the surname alone - "John Andrews" passed for
      John Andrew Williams, as "andrew" is in it - and none of the three
      nominees it pictured had a birth date to compare, so a namesake's
      item carrying a bot-added id would have passed. The file is resolved
      on Commons (never `Special:FilePath`) and credited from its own page
      (rule 87);
    - for a nominee who sits in their state's legislature, the photograph
      this site's legislature page shows on that member's card
      (`legislature.card_photo`, one implementation, rule 12): only on the
      legislature's own host and credited to it, or on their own party's
      caucus's host in that chamber (`legislature.CAUCUS_SITES`) and
      credited to the caucus - the owner's decision of 2026-10-25, "we can
      credit caucus": Sean McCann's is the Michigan Senate Democrats' file,
      tied to him by his page on its site - never a file Open States gives
      two members, and never an
      "oversized" legphotos entry, whose file was offered before the
      checks a seat-keyed file needs (it waits for those, which legphotos
      now makes before it takes a heavy file, rule 100, not for its
      weight). The first version read the member's
      page again by rules of its own, which skipped legphotos' safeguards.
      That member is found by the chamber their own article's corroborated
      record of offices gives (rule 69) and the same first and last name
      in it, nobody else's, and the photograph is withheld once the roster
      seats someone else or the card shows another file: "Sen22.jpg" shows
      whoever holds the seat.
    Either route refuses a frame wider than tall unless its file is named
    a headshot or portrait (rule 38), and any file in
    `overrides.NOT_A_PORTRAIT` or `PORTRAIT_LICENCE_DOUBTS`: the first
    version gave a person no way to withdraw one. So does every other
    route, at build time (`photos.refused`): a member's article portrait
    (`portraits.held_back`) as much as a nominee's, an officer's roster
    card, a curated association card, a legislator's card. A photograph over the
    caps is shown smaller from the same file where a resizer serves it,
    else as it is, and said (rule 87), and as rule 101's smaller copy once
    one is made. The election offices that print candidates' photographs
    (Washington's voters' guide, Alaska's, Oregon's and Utah's pamphlets)
    serve them only base64 inside JSON or inside PDFs, with no file to
    link; by the owner's decision of 2026-10-25 they are a route of their
    own, kept here as copies (`kyc/guide_photos.py`, rule 101) and shown
    only where every other route leaves the silhouette. Arizona's Clean
    Elections Commission's candidate list, its voter education guide, is
    the same route for the House, but its pictures have addresses of their
    own, so they are linked there, never hosted (`method` "linked"). The
    guide's own page must name the person beside the photograph, for that
    office: the statement record (Washington), the statement's heading
    under the candidate list's link beside the name (Alaska), the column
    under the office's heading with the name beside the photograph
    (Oregon), the page headed "Congressional District N" and the name
    (Utah: one page per candidate, its photographs tagged with an sRGB ICC
    profile, which a browser draws as the PDF does, `icc_is_srgb`), the
    entry holding the picture and the name in bold under the district's
    heading (Arizona). A refusal of Utah's is keyed on the hosted file, not
    the page number of a pamphlet the office may reissue. The name joins in the words of the
    filing, the profile or the office's list, in any order - never a
    surname alone, a short form or an initial only through an evidenced
    `overrides.GUIDE_NAME_FORMS` entry (Oregon's "David Russ" is the filing
    "RUSS, DAVID HONORABLE" through the campaign site both name) - and only
    where it fits one person in the race and the person one of the guide's
    names: Alaska's Senate statements of Dan S. Sullivan and Daniel J.
    Sullivan Jr. are told apart by the initial and the suffix alone. A PDF
    page that draws two images or none, an image no browser draws as the
    guide prints it (Bill Hill's statement holds a CMYK JPEG with an Adobe
    marker, drawn inverted; Oregon's colour ones), and anything the
    likeness test refuses (a frame wider than tall, `photos.refused`) give
    none. A person's refusal is keyed on an address that names one
    candidate - the hosted file, Washington's candidate page, Alaska's
    statement PDF - never one the race shares (Washington's
    `candidate.ashx`, an Oregon page of two columns or its county book),
    which would withdraw the other column's photograph
    (`guide_photos.own_addresses`). A guide that answers in a shape it no
    longer reads - an index with none of the races, a list with no row or
    statement link for an office, a statement record with no photograph
    field, a statement PDF the reader cannot parse - concludes nothing
    (rules 8 and 36): the review of PR #138 found that one changed heading
    tag would have sent thirteen people back to the silhouette and deleted
    their files. Every record keeps the page,
    the words naming the person, the day read and its bytes and size, and
    `validate` fails a shown one without them (`photo-unevidenced`), read
    from the build's own caches. The words are the page's: two runs of
    type that abut are one word (`pdfread.page_text`, by the font's
    widths), or Kreiss-Tomkins's heading was cached as "Registered Demo
    crat".

25. **Report look-alike people; never merge them.** Alaska's Senate race holds
    both Dan Sullivan and a different Daniel J Sullivan.
    `validate.check_duplicate_people` warns and stops there. Only exact
    signals deduplicate automatically: a shared FEC candidate id; an exact
    first-and-last-name match against the sitting member of that same seat;
    and one committee's money reported under two registrations of the same
    name (`candidates.same_committee`: identical receipts, disbursements and
    coverage end). A shared name alone merged two Michael Thompsons in
    Florida and erased the FL-22 one from his race. Anything weaker is a
    curated, evidenced entry in `overrides.SAME_PERSON_FILINGS`. The merged
    ids stay on the profile as `otherFecIds`, so old links still open it.

26. **Net worth is not derived from a disclosure.** The forms report assets in
    bands; one figure from them is an estimate dressed as a fact.
    `disclosures.py` links the filing instead and never writes `net_worth`.

27. **A challenger is not a member, and the page must let a reader say so.**
    The FEC field made 79% of profiles people who do not hold the seat. The
    grid has a `role` filter and the map's delegation panel leads with who is
    seated. Any new view that lists people needs the same distinction, or it
    answers "who is running" when the reader asked "who represents me".
    The grid's search finds officials who are not candidates (the Cabinet,
    judges, governors) and members who left this Congress
    (`data/departed_members.json`); they are listed apart as links, never as
    profiles, so no count of who sits or runs can include them.

28. **Only write fields the source actually knows.** `congress --apply` fills
    name, party, state, district, term and birthday. Education, net worth,
    committees and platform stay empty, because the provenance layer reporting
    "No data" is true and a plausible invention is not.

29. **The FEC says who filed; it does not say who lost.** By September of an
    election year the register listed 858 people as running who had already
    been eliminated. `results.py` reads the state results pages behind a
    calendar gate, takes winners only from the `winning candidate` template,
    treats a table with no marked winner as undecided, and strikes an unnamed
    filer out only once the page has decided *their* contest. Eliminated
    people are hidden behind a toggle; nothing is deleted.

30. **The seat a person is contesting comes from their filing, and whether
    they are on the ballot comes from the results page.** The roster seats a
    member where they sit. After the 2025 redistricting thirteen members run
    in a different district number, seven House members run for the Senate,
    and thirty-nine more retired without the roster noticing; every one read
    as "seeking re-election" to a seat they are not contesting, and TX-35
    reported two Democratic nominees. `contestRaceId` and the absence rule in
    `results.apply_cache` derive both; `validate` lists every inference so a
    matching failure is seen. Nobody whose name fitted two filings is ever
    inferred absent.

31. **Split template parameters on the pipes that separate them.** A
    line-based field regex read Michigan's one-line rows as a candidate named
    `"Haley Stevens|party=Democratic Party |votes=731,160"`, and every result
    in that state went unread while nothing failed. `template_fields` walks
    the text and splits only at depth zero, so piped links and nested
    templates inside a value survive.

32. **Build every outbound link from an id the source holds, never from a
    name.** Members link to GovTrack, OpenSecrets, Vote Smart and
    Ballotpedia through the ids in `congress-legislators`; everyone links to
    the FEC through their candidate id; a campaign site comes from the
    committee's own Form 1. A Ballotpedia URL guessed from "Mike Rogers" is
    the wrong Mike Rogers half the time and looks entirely normal.

33. **A ballot page's link is an authority; a search is not.** Rule 24 stands
    - the field's portraits are never guessed - but a filing the state's
    election page links to an article carries that title (`wikipediaVia:
    "election-page"`), resolved through the title alone and still checked
    against the surname after redirects. That is how 201 challengers got a
    portrait without a single guess, and how Brian McGinnis's protest photo
    was rejected a second time. The link itself is checked the same way:
    `enrich` follows every ballot link's redirects, and one that lands on a
    section of another article, a list, an election or a party article is
    withheld (`wikipediaWithheld`) - "Brian McGinnis" leads to the protest,
    "Elijah Manley" to a party's 2016 primaries, and one candidate's link
    was the Cascade Party of Washington's own article. A title without the
    surname is withheld too, even a living person's article (a spouse or a
    namesake is one), unless `overrides.ARTICLE_UNDER_ANOTHER_NAME` records
    it with evidence ("Luther Campbell" is "Uncle Luke"); the link, the
    portrait, the infobox and the offices held all ask
    `portraits.article_is_theirs`, so none of them disagrees.

34. **Fifty-seven near-identical pages are generated, not maintained.** The
    state pages come from one template, with the state's code and its names
    written in as plain lists from the same build (rule 96);
    `assets/kyc-state.js` draws over them from the same build's people files as the
    grid. A hand-edited copy per state would drift the first time one was
    touched, and a state page that disagreed with the grid about who holds
    a district would look entirely normal.

35. **A registered campaign site is not a working one.** The FEC keeps the
    website a committee filed, sometimes cycles ago, and lapsed campaign
    domains get bought. On 2026-10-01 seven sites linked from this page,
    five of them sitting members', served gambling spam under the
    candidate's name, and 13 more did not exist in DNS. Such hosts go in
    `overrides.BLOCKED_CAMPAIGN_HOSTS` with the date and what was seen. A
    block is no wider than the evidence: a dead `www.` host does not block
    its bare domain. Never treat a single failed lookup as dead (rule 8);
    confirm it at a second resolver first.

36. **Page on a unique key, and count what came back.** OpenFEC pages with
    LIMIT/OFFSET. The field was sorted on "-receipts", where 1,386 filers
    share $0, so tied rows shuffled between page requests: each refresh
    returned about one filing in seven twice and silently skipped as many,
    a different set every time - 638 people, a sitting member's filing with
    them, and Rhode Island's Senate primary from the unsorted calendar.
    `fec.fetch_pages` takes a sort that ends in a unique key; the field
    must arrive with every (candidate_id, cycle) exactly once or it is
    refetched and then refused.

37. **Pace to the limit the key reports, not the one the docs promise.** The
    FEC key answers `X-RateLimit-Limit: 60` - a minute, not 1,000 an hour.
    Runs from home stayed under it by accident of latency; the first refresh
    on a GitHub runner sent 61 requests in under a minute, got 429, and
    failed. `fec._get` spaces every request from that header (never faster
    than one a second) and waits out `Retry-After` or the whole window on a
    429. A failed refresh opens a "Weekly refresh failed" issue and the next
    good one closes it. A refresh pull request still open after a day opens
    a "Refresh waiting for review" issue (`refresh-waiting.yml`). A good
    refresh nobody merges is as stale as a failed one.

38. **Fill a gap only from a source tied to the person, in its own words,
    and say which.** A filed candidate arrives with a name, a party and
    money. `enrich.py` reads only the article their ballot page links
    (rule 33) and the campaign site their committee filed (rule 32) or the
    race page lists - never a search. What reaches the page is quoted, not
    paraphrased: an infobox date, the campaign's own description of itself,
    the headings of its issues page. All of it goes through
    `normalize.fill_field`, which never overwrites a value and records the
    source in `fieldSources` for the page to badge. A site must name the
    candidate in its text before anything is taken from it, and an image
    must carry their surname in its file name or alt text *and* be taller
    than it is wide, unless its own name says headshot, portrait or
    profile. Look at what passes: the first full run's 79 "portraits"
    included a T-shirt, a clipboard icon, four logos and eight group or
    family photographs, every one carrying the right name. What passes
    every rule and is still not a likeness goes in
    `overrides.NOT_A_PORTRAIT`, because the weekly re-read undoes an edit
    to the cache. Where the home page has none, the campaign's About or
    Meet page on its own host is read by the same rules, and must itself
    name the candidate (four of thirty nominees' sites without one had it
    there); a site that draws its images with JavaScript, or answers a
    script with a bot wall (Mary Silva's 403, Jena Nelson's 202), is drawn
    in the courts' headless Chrome (`render_portraits`, forty a run, a
    dozen to a browser run) and read by them again, never across a
    redirect to another host - but a site the static read followed to a new
    host that still names the candidate, whose portrait the static read
    takes from that host, is drawn at that host (`enrich.drawn_address`):
    drawn at the filed address, seventeen of the November ballot's sites
    were refused at the redirect and never drawn (2026-11-01). The image is the one the campaign's own page
    draws, wherever it is hosted (a site builder's CDN serves the site's
    files), and the cache keeps that page, the words that named them
    (`portraitEvidence`: an alt text naming them, else the file name) and
    the day. A heavy one is taken in a rendition the page itself lists
    (its `srcset`), else its host's resizer's or Photon's, else at full
    size (rule 87). What a person looks at is judged by one test: a
    photograph of the candidate alone - nobody else in the frame, even in
    the background or in part (an arm, a shoulder, a child's face, a
    hearing's audience; the owner, 2026-10-25: "probably better to leave
    out background people") - whose face, brow to chin, is at
    least a tenth of the height of the 4:5 card that crops it from the top
    (6.5px of the state pages' 65px phone card, where eyes and a mouth can
    be made out) is a likeness and is shown; anything else goes in
    `NOT_A_PORTRAIT` with what was seen and measured. A picture of a
    person is not a person in the frame (decided for the owner the same
    day, in his rule's words "background people"): a framed photograph,
    a poster or a book jacket behind them refuses nothing, a real person,
    even in part, does - so John Giles's guide photograph and Dave
    Sunday's office photograph (framed photographs on the shelves) and
    Adam Hamawy's (one on the wall) are shown again, as Alex Vindman's (a
    book jacket) always was. A face on a screen behind them is refused
    like a person in the frame (the owner's decision of 2026-11-01): at a
    rally it is usually a live feed of someone there, so Donna Miller's
    May Day file stays refused (her profile shows the county's portrait
    either way). The background-people rule
    is for candidates' and officials' photographs: asked about the
    federal judges' Senate Judiciary hearing stills, about 40% of the
    1,012 portraits the judges' item route shows, the owner said "keep"
    (2026-10-25) - the judge is plainly the subject. So an entry whose only
    finding is other people in the frame is marked
    `overrides.OTHERS_IN_FRAME` and withholds no judge's portrait, a
    federal judge's or a state justice's from the court's roster, a judge
    too (`photos.applies`); every other entry and check still does. The
    first version
    let Jamie Davis by a tractor and Brian Bengs speaking in a park stand
    while refusing like scenes; measured, Bengs's face is a seventh and a
    half of the card and stays, Davis's an eleventh and Lauren Jewett's
    beside a seal a fifteenth, and both are refused, as are a family
    photograph, a page of biography text, a halftone street scene, and
    a festival stall and a rally with other people in the frame. On
    2026-10-25 the photographs shown by the routes the owner's brief named
    were looked at - 701: 53 campaign sites', 391 profiles' Commons files
    (the article's or Wikidata's), 122 statewide candidates' (Commons, the
    guides and commissions, the holder's office card), 46 attorneys
    general's (their offices' pages and NAAG's cards) and 89 judges' (the
    crop, article and agreeing-article routes) - and those with anyone
    else visible refused, by route: 1 campaign's, 33 profiles' Commons
    files, 4 statewide candidates' (Arizona's Clean Elections photograph of
    Duwayne Collier is cropped from a family snapshot: a child's face and
    another person's arm); the 48 judges' hearing stills refused that day
    are shown again by the owner's "keep". The 267 legislator cards newly
    credited to a caucus were looked at as cards, and 2 refused; the live
    check after found more at full size, so each of Connecticut's House
    Democrats' 65 files was opened at full size - their chamber and
    atrium shots - and 8 show someone else (Henry Genga, Gregg Haddad,
    Minnie Gonzalez, Manny Sanchez, Amy Morrin Bello, Jane Garibay, Josh
    Elliott, Joe Gresko); the blurred shapes at the chamber's desks behind
    three others are its flags and microphones, and the white shape behind
    the upper balcony's balusters in Jill Barry's atrium shot, with nothing
    above the handrail, is no person that can be made out, so hers stays. Its review found a hand
    at JoCasta Zamarripa's edge (and two more judges' hearing stills,
    shown again with the rest) and a refusal's worst case: it
    promoted James Talarico's campaign photograph of him helping a child in
    a classroom, which nobody had seen, and then his Wikidata item's uncut
    file of the refused crop. A photograph that comes forward when a
    person refuses the one before it, from a route that can take a picture
    not made in a studio, is now a build warning
    (`portrait-fallback-unseen`) until it is in
    `overrides.SEEN_AFTER_A_REFUSAL` or `NOT_A_PORTRAIT`, and the nominee
    routes keep what a record stands in for (`replaces`); a refused
    portrait is no portrait, so those routes are asked for its person
    (Talarico, Jeremy Moss, La Shawn Ford and Adrian Boafo now show their
    legislature's or caucus's photograph). The judges' `item` route (a
    Wikidata item's own image, 1,012 portraits) was not looked at for
    people behind the judge, and by the owner's "keep" need not be.
    One test asks the list wherever a
    page is read (`photos.not_a_portrait`, rule 12: the campaign sites'
    reader, a court's, an attorney general's office's, a statewide
    candidate's guide or article, a judge's), and records what it refused
    in that route's cache (`notPortraits`) for `validate`'s staleness
    check, under whose it is, and a read that concludes nothing keeps the
    refusals its last good read recorded (the refresh of 2026-10-27 called
    three entries stale, `photos.keep_refusals`). A curated row takes its campaign's
    portrait as a filer does: Brian Bengs's sat in the cache while his
    profile showed the silhouette. A sitting member never does: their
    portrait comes by their bioguide id. One narrow route takes a first
    name instead of the surname (the owner's decision of 2026-11-01 on the
    photo research's proposal, "with a look at each before it shows"):
    on the candidate's own campaign site, read as above, an image whose
    file name or alt text carries their first name - as the profile or
    their filing writes it, never a middle name or a nickname, a short form
    only through an evidenced `overrides.PORTRAIT_NAME_FORMS` entry
    (`first`) - and "headshot", "portrait" or "profile" in that same file
    name or alt text ("Teresa-headshot-square-new.jpg", "Jerrad-Headshot2.png";
    `enrich.first_name_portraits`). "Cropped" is not such a word: on the
    248 sites read that day it named "Cropped+Family.png", "Family Leg
    Up_cropped.jpg" and five logos. A first name alone ties less than a
    surname - a campaign pictures the candidate's family under first names
    ("colby and fam no background.png") - so the route is asked only where
    no image named by the surname is found, home page and About page and
    drawn page alike, every other test still applies (the words a logo, a
    crowd or someone else's presence gives, the shape, `NOT_A_PORTRAIT`,
    `PORTRAIT_LICENCE_DOUBTS`, the weight rules and credits), the record
    says `portraitRoute` "first-name" and its evidence 'first name and
    "headshot" in file name ...', and the portrait is withheld, and named
    by validate (`portrait-first-name-unseen`), until a person has looked
    at the file and recorded it in `overrides.SEEN_FIRST_NAME_PORTRAITS`
    (the day, the candidate alone and the face measured on the card, the
    page, and the bytes and pixel size of the file the card shows: a look
    is at a picture, not an address, and another photograph saved over
    "alexander-headshot.jpg" goes back behind the gate) or refused it in
    `NOT_A_PORTRAIT`; an entry no cached record offers is
    `stale-first-name-portrait`. The review of PR #186 found the gate
    resting on one field of a hand-editable cache: a record that lost
    `portraitRoute` would have shown unlooked. The route is known by its
    evidence's words too (`enrich.first_name_route`), and one shown without
    its look fails the build (`photo-unevidenced`). On the 289 people for Congress
    without a photograph swept on 2026-11-01 it found images for nine; two
    are landscape frames the shape test refuses (Jenny Rae le Roux's, Bob
    Chew's), and of the seven the pipeline's reader took, six show the
    candidate alone and are recorded, and Bethany Mann's selfie, with two
    people behind her, is refused. Five November nominees who showed the
    silhouette gain a photograph (Alexander Cooke, Colby Watson, Brinker
    Harding, Teresa Benitez-Thompson, Jerrad Christian), and Bernadette
    Greene-Placentia's campaign headshot stands ahead of the Clean
    Elections Commission's guide photograph. Issue headings come from one heading level of a page
    that is not a ballot-question page ("Tyler votes NO" under a measure is
    not his platform), and never a line naming anyone else in the race -
    "Rob Wittman has allowed healthcare prices to skyrocket" is an attack
    line, not a platform.

39. **Read every linked campaign site, and know a compromised site from a
    hijacked one.** Rule 35's blocklist was a one-off sweep; domains keep
    lapsing. `enrich` reads every committee site linked for anyone still
    in a race, members' too. Visible gambling spam or a parking page is
    withdrawn from the profile automatically and reported for a person to
    record in `BLOCKED_CAMPAIGN_HOSTS` - that is how `joshweil.us` (a 301
    chain to a slot site) and two parked domains were found on 2026-10-02,
    one of them only after redirects were followed with cookies and a
    page's `window.location = "/lander"` was read as the parking script it
    is. Spam *hidden* in the campaign's own page (`display:none`,
    off-screen) is a compromised site, not a lapsed one: Ron Johnson's
    stays linked and is reported. A bot wall, a JavaScript-only page or a
    timeout concludes nothing (rule 8).

40. **A market belongs to the state its own question and rules name, and
    its price is quoted, never blended.** Kalshi's series ticker
    `SENATELA` holds *Kentucky's* race - "Will Republicans win the Senate
    race in Kentucky?", resolving on "a Senator of Kentucky" - while
    Louisiana's sits under `KXSENATELA`, and Alabama's series is titled
    just "Alabama". `odds.py` uses tickers and titles only to find
    candidates; a market is attributed to a state when its question and its
    resolution rules both name it, and a Polymarket event when its title and
    description agree. An outcome label that names nobody in the race is
    shown as the party the market resolves on and reported (rule 20). Each
    source's price, and each aggregator's polling average as the race's
    Wikipedia page lists it, is shown as published, dated, linked and
    labelled as not a poll and not this site's forecast; a poll table is
    used only when every candidate column names someone in the race, which
    is how the primary's "Cornyn / Hunt / Paxton" table stayed off the
    November race. House markets are placed the same way, by the district
    code both the question ("the House race for CA-3") and the rules
    ("sworn in for CA-03") carry. A label naming someone other than this
    site's candidate of that party is a conflict and a warning; one naming a
    nominee too small to have a profile here is counted, not warned about.
    The races for governor are read the same way under ids of their own,
    `G-<ST>-2026` (`odds.governor_ids`, from the ballot table), beside
    Congress's: a Kalshi market whose question names the state's
    governorship and whose rules inaugurate that state's governor, a
    Polymarket event whose title and description name the same state's
    governorship, the race's own article's averages. A question that
    speaks of a governorship and a seat in Congress, or of "both", and
    rules that resolve on a senator and a governor both, place nowhere
    whichever pattern matched first (`odds._combination`: the Senate
    pattern once placed "...the Senate race in Georgia and the
    governorship?" on Georgia's Senate race), a series title speaking of
    a governor is read only as one state's governor series, and "Georgia
    Lieutenant Governor Election Winner" is another office's (the first
    read took "Georgia Lieutenant" for the state, 2026-11-03). A
    Polymarket description's "the nominee of the party" is how each one
    says whom a party outcome stands for, not a primary: asked of it, all
    37 events were refused. The labels and poll columns are matched
    against the election office's list of candidates for the office
    (`data/statewide_candidates.json`, `odds.governor_races`), never a
    profile, as rule 62 matches a name (`odds.named_on_list`): the list's
    own words in any order, a given name and the surname it prints and no
    word it does not, a bare surname only where it fits one person on the
    list's nominees (Nevada's two Fords name neither; Ohio's "Turner" is
    Renea Turner's ticket, her running mate Jalen Turner's surname counting
    for nothing), a running mate's whole name for the ticket, even where
    the list prints their party beside it ("Zac Johnson (Nonpartisan)"),
    but never their surname alone (the Virgin Islands' two Potters, both
    running mates, name nobody), and a short form only through an evidenced
    `overrides.STATEWIDE_NAME_FORMS` entry ("Joe Lombardo"). A namesake
    ("John Jackson" beside the list's Rick Jackson) names nobody and is
    reported. The party a label without one takes is its person's, keyed
    as the list means its words (`odds.list_party_key`: Alaska's
    "Registered Republican" is a Republican, which the profiles' test
    read as an independent and drew in amber); a label naming nobody
    shows its own "(R)" before "Other", and one naming someone of a party
    the list holds (Dunleavy, for Alaska) is a conflict `validate`
    reports. The page draws them by one module (`KYC.stategov.raceOdds`
    through `KYC.odds.render`, the list's parties beside the race for the
    party-only note, rule 79), and a race the cache holds nothing for
    says so of the cache (rule 19).
    The race's own article is asked for by one name, whoever asks
    (`results.title_name`, rule 12): the polls' reader built "2026 Virgin
    Islands gubernatorial election" from the roster's name while the
    photographs' reader (rule 91) asked, by a special case of its own, for
    "2026 United States Virgin Islands gubernatorial election", the title
    the article has and `data/statewide_photos.json` records. The House
    races' titles take the same helper, and
    `TestOneTitleForAGovernorsRace` holds the two readers to each other and
    to the article the photographs' reader read. A race for governor's title
    may give the place another form than its other articles do: Wikipedia
    titles Guam's "Guamanian" and moved the 2026 article so on 2026-11-29,
    and the refresh of the day after failed on that test, the photographs'
    reader having recorded where the old title's redirect ended. Both
    readers ask through one helper (`results.governor_title_name`,
    `GOVERNOR_TITLE_NAMES`), and Guam's House race keeps "in Guam". Only
    the network reader asks for a title, so no odds file changes with it
    (rule 41).

41. **A file that publishes on its own may change only itself.**
    `.github/workflows/odds.yml` commits to `main` every twelve hours
    without a review, so `data/odds.js` is a pure function of
    `data/odds.json` - labels are checked when prices are read and stored
    in the cache, never against the race list at build time - the build
    rewrites it only when its signature changes, and the workflow refuses
    to commit if any other file would change. Anything that would make the
    roster build touch the odds files, or the odds job touch anything else,
    breaks the property that keeps an unreviewed commit safe. The job stops
    refreshing at the first poll closing (23:00 UTC on Election Day), and
    from that day the page labels the prices final and not results. Prices
    that move on early returns would read as results.

42. **A srcset lists sizes of one photograph.** congress.gov's member
    portraits are 175px wide, soft on a 2x screen. The first-choice Wikimedia
    images were 960px thumbnails, or originals up to 2,364px wide, drawn in
    38px circles. The larger official copies are other photographs: for
    seven of ten members sampled on 2026-10-03, the House Clerk's was newer
    and the unitedstates project's a Congress or two older. A srcset mixing
    them would let screen density choose which photograph a reader sees. So
    a House member's portrait is the Clerk's, a single URL. A senator's is
    the article's, through the bioguide mapping. `photoSet` holds only
    Wikimedia's standard sizes of that one file, since any other width is
    refused with HTTP 400. The sizes are built from the measured original.
    `portraits` fetches only the smallest, slowly: the first run fetched
    every size, and a burst gets 429 for everything from that address. The
    page falls back to the plain URL when a size fails, and
    `validate.check_photo_sets` fails a set that names another file. A
    smaller copy this site made of a heavy original (rule 101) is one size
    and stands alone, never in a srcset beside the original's sizes. The
    project's old image host,
    theunitedstates.io, lapsed into a parking network; nothing links it now
    (rule 35).

43. **Size map text for the width the map is drawn at.** The district
    maps' numbers were sized for a 620px map and scaled down with it, so a
    phone drew them 4px tall; the partisan map's codes were 3.8px, at weight
    800 on a halo - a glow, not a letter. Both pages measure the width they
    draw at and write text 11px on screen, where the build's measured room
    (`room`, `labelRoom`) says it fits; the rest is numbered in an inset or a
    callout, never dropped. `test_every_district_is_numbered_at_every_width`
    checks every district at every width from `PHONE_PX` up. A label point
    is the pole of what the page draws: a new map's district is labelled on
    its land (`geo.polylabel(..., within=)`). The grid search it replaced
    ignored its own bounding box and numbered FL-19 and OH-14 on their own
    borders. No word may sit on another: at 320-390px the partisan map put
    West Virginia's code on Vermont's callout ("WV T") and Mississippi's on
    Alabama's, and two picked district numbers on Texas's map covered each
    other. Clearing an overlap must not move a word off its own land: the
    first fix sent Kentucky's, Indiana's and West Virginia's codes to the
    Atlantic column on lines up to 170px long, and stepped Texas's "37"
    onto district 11. `kyc-usmap.js` moves a colliding code only within
    the box the build measured clear of its state's edges (`labelRoom`),
    then makes it a callout beside its own state; only the small coastal
    states (`SMALL_ROOM`) join the column. A picked district's number
    moves to another point inside its district, or becomes a callout with
    a line to its own label point (`pick-leader`), clear of the numbers
    already drawn. `testMapOnAPhone` and `testDistrictsOnAPhone` check
    both.

44. **On a phone, the page scrolls.** A fixed body with a scrolling box
    inside kept Safari's toolbars on screen, broke tap-to-top, and pinned the
    grid's filters over half the screen while results scrolled under them.
    Below 1000px the document scrolls under a sticky header, and what must
    stay in reach (the dialog's close button) is sticky inside what scrolls.
    Every field and menu is 16px there, or iOS zooms the page when one is
    tapped and leaves it zoomed.
    A word wider than a phone wraps inside its line. A badge is one line
    unless a rule says otherwise, and one that names another office ("Was
    the Democratic nominee for Governor of the U.S. Virgin Islands") ran
    415px across a 320px screen in a race's "Held by" line and was cut at
    both ends in the profile dialog's centred status line; a leadership
    post's ("Senate Democratic Steering Committee Chair") ran 40px past the
    dialog's edge. In a card, a race's "Held by" line, a dialog's status
    line and the leadership posts a badge wraps, no wider than its line
    (`testLongBadgesWrap` reads the stylesheet for every place the page
    code draws one, a candidate for governor's too: "Was on the Nov 3, 2026
    ballot" was 193px in a 167px column of a 280px phone, and the map's
    governor's-race panel scrolled sideways; measured in headless Chrome at 320, 360 and 390px on
    both clocks, with no badge changed at 1280px). So does a folded race
    row's (rule 99), in a text column the row's own width: from Election
    Day "No challenger was on the ballot · 2 out" on one line widened the
    row's implicit grid column, and Florida's, Massachusetts', New York's
    and Wisconsin's whole pages scrolled sideways on a 320px phone (seven
    more at 280px; measured on all 56 state pages at 280, 320, 360 and
    390px, none does now).

45. **Time it on a throttled phone, not on this machine.** A mid-range
    Android phone runs a page about 4x slower than a desktop. Texas's
    district page froze such a phone for 11-12 seconds: the new map was
    clipped to a `<clipPath>` of 38 `<use>` elements, and Blink took 2
    seconds just to resolve it even on a desktop. One path of the same
    rings draws the same pixels in 0.5 seconds. Measured the same way:
    - The label search compared every sample with every other.
    - Each district page drew three times on load.
    - Closing a profile redrew the grid from its first card, losing the
      reader's place.
    Before shipping anything that draws, time it under CDP
    `Emulation.setCPUThrottlingRate` 4 and 6, as well as looking at it.
    Keep a clip, mask or filter to one child.

46. **Words on a map are page text, not SVG text.** Samsung Internet's
    dark mode is on whenever the phone is dark. By default it repaints
    every page and ignores `color-scheme`, `only light` and
    `prefers-color-scheme` alike. Inside an SVG it lightens anything dark
    and keeps anything light. A district number's dark text and its light
    halo both came out light, and every label on both maps bloomed into a
    smear: the "too bold", then "blurry", text reported from a Galaxy.
    No halo colour survives that. Page text on a page background does:
    every forced dark mode darkens the backing and lightens the text. So
    labels are spans on a small backing, placed by percentage over the map
    (`kyc-districts.js` `text()`, `kyc-map.js` `drawMap`), and the tests
    fail if either map draws an SVG `<text>`. The page still declares the
    scheme it shows with `only` (`syncColorScheme`), which Chromium honours.

47. **Check every page, not only the pages at the root.** CI's link check
    globbed `candidate_profiles_site/*.html`, so every one of the 56
    district pages linked "States & territories" to a `districts/index.html`
    that never existed, and nothing failed. CI and
    `test_guide.TestEveryLocalLinkResolves` walk every folder now.

48. **The guide is checked text, and names no one.** `government/` explains
    institutions in static prose, so each section cites the primary
    sources it was checked against, and `validate.check_guide` fails on a
    link to a page, section or state that does not exist, or a section
    with no source. The owner's source report said 574 tribes (575 since
    the Lumbee were recognized in December 2025), treated FTC removal
    protection as settled (*Trump v. Slaughter*, June 2026, struck it
    down), and called the federal executive "unitary", a contested
    theory's label. Every claim was researched and then attacked by a
    second agent before it was written. When the text is revised, re-check
    what can change (counts, decisions, agency names) and move `REVIEWED`;
    a page checked on another day carries its own `"reviewed"` date.
    A source is the law's own publication, never a compiled copy of it: the
    guide's and its maps' checks refuse a host in
    `government_text.COMPILED_LAW` (Cornell's, Justia's, CourtListener's and
    the like; Cornell's stood behind 78 sources until 2026-11-14) and a
    source titled as a Code section or a Supreme Court case off its
    publisher's host (`OFFICIAL_HOSTS`), save New Hampshire's constitution,
    pending in `COMPILED_LAW_PENDING` because every state copy answered this
    project's reader "Access Denied", until a person reads and cites the
    State's own. The ballot table's sources carry no title for that pin: its
    check refuses `COMPILED_LAW`'s hosts and its own compiled tables by the
    address alone (`ballot2026._source_problems`). A claim no primary source
    in its section holds (NCSL's pages are an association's compilation; a
    lede's claim is under the section "lede") is listed by its words in
    `government_text.UNSOURCED` (README lists each, one item to an entry,
    and "none" over a list that holds one fails): a section's date says when
    its sources were read, never that they hold it, and only of those it
    opened. A source that day's read could not open (a challenge page or a
    refusal, which concludes nothing: rule 8) is in the section's
    `notOpened` with why, and the page lists it apart from the day
    (`government._sources_line`): the departments' and the state courts'
    sections said "checked on Nov. 14, 2026" over five pages that had
    answered this project's reader HTTP 403 that day. One address is one
    source key, and a page citing a president's instrument carries a
    revisit, dated by the next inauguration day, that names each
    (`government.presidential_revisit_problems`): deleting the executive
    page's failed nothing. An instrument is known by its title
    (`government.presidential_instrument`, as a title capitalises it): an
    executive order or a proclamation by its number, a National Security
    (Presidential) Memorandum or a presidential directive by its letters
    ("NSPM-1", "PPD-6", "HSPD-12"), and any other presidential memorandum
    by the date its title gives ("Memorandum of July 15, 2025"), else by its
    whole title; the first version knew orders and National Security
    memoranda alone.
    A source cited is a source that opens, and only a read says so: no gate
    opened an external link, and some eighty sources are the Law Revision
    Counsel's `uscode.house.gov/us/usc/tN/sM/` pages, on a site that says it
    runs in a "temporary format" and whose previous `view.xhtml` addresses
    already answer 404 (PR #255's review). `guidesources`
    (`kyc/guide_sources.py`) opens every address the guide's sections and
    their words, its maps, the 2026 ballot table and the page code's statute
    links cite - a GET as this project (rule 103; HEAD lies, rule 51), the
    first bytes only, one request at a time per host - and keeps each one's
    day and answer in `data/guide_sources.json`, saved at the end of a run;
    one that opened is opened again after six days, a missing or unread one
    on every run. Only
    404 or 410 on two reads on different days, or a host gone here and at
    both public resolvers (rule 35), is `gone`; a page that is not the source
    on two days (titled "Page Not Found", a deep link sent to its own site's
    front page or another's - asked of where the redirect really ended, so
    another host's "/index.php?section=5" is a page - a lapsed domain's
    marketplace, parking, "/lander", for-sale (a title "ncsl.org is for
    sale" too) or expired page read by localsites' own tests, rules 35 and
    39, gambling spam in its title or headings, on another host or in spam's
    own words throughout - never a betting word in a law's text, since a
    constitution on online casinos says "sportsbooks" as a slot site does -
    or a section's address - the U.S. Code's
    `uscode.house.gov/us/usc/tN/sM/`, the Code of Virginia's
    `.../section24.2-214/`, its ":1" sections apart - whose page's title
    names another section) is `elsewhere`. A 403, 429, 5xx, timeout, bot wall or challenge concludes
    nothing (rule 8): constitution.congress.gov answers the reader with
    Cloudflare's "Just a moment...", and eCFR sends it to the Federal
    Register's "Request Access" page, never its front page. Nor does a 200
    that is not a page of words: a server's error or maintenance page - the
    first cache called Illinois's CandidatesFiled.aspx, the ballot table's
    source for its attorney general and secretary of state, "ok" over "Error
    Display: An error has occurred", and Louisiana's Law.aspx answers a bad
    id under its usual title, the error read in its headings or its
    `<main>` however long the navigation around it - a sign-in page, a web server's placeholder, an answer whose first
    bytes are not the file its address or Content-Type names (a "Request
    Rejected" page served as a PDF, rule 52), and a page with almost no
    text (`officers.says_nothing`) where no deep link was sent to a front
    page: served the script shell uscode.house.gov has served before, the
    first reader would have called all eighty-one Code sources `elsewhere`.
    "404" in a title is "not found" only at its start, never as a number
    there ("404.020 Definitions"), or beside "error" or "not found" ("RCW
    29A.04.404: Definitions" is a statute). The build warns on each gone or
    elsewhere source by its address, names and every section that cites it,
    on one never opened, on one not looked at in 30 days, and on one "not
    confirmed since" a verdict 30 days old while every read since concluded
    nothing - a source confirmed once and turned away ever after, which read
    "ok" for good (`validate.check_guide_sources`): warnings, never errors,
    since a refresh must not fail on someone else's site. A source no read
    has opened is counted by host on an info line, its cache claiming
    nothing.
    Who holds an office is never typed in: the Congress page renders
    committee leads from the rosters, and a committee's minority lead is
    found by the seat's `side`, not its title. The 2026-10-17 audit found
    the same rosters titling the narcotics caucus's minority lead
    "Chairman", two chairmen of one panel: a minority seat with a chair's
    title is a build warning until the body's own style is recorded, with
    evidence, in `overrides.COMMITTEE_TITLES`. The Speaker and the party
    leaders come from congress-legislators' `leadership_roles`, tribal
    leaders from the BIA's directory. A count the text states that a table
    determines is written `{{key}}` and filled from that table: the text
    said "about 26" lieutenant governors preside over the map's 24. A page
    has one name (`government.name`) wherever it is named (rule 75), a
    state's fact on a map cites the general sources and its own (`scoped`),
    never another state's, and a figure is page text, never SVG (rule 46).

49. **A map of every state is a claim about every state.** The guide's maps
    (`kyc/government_maps.py`) must give each of the fifty a sourced value,
    and `check()` fails otherwise. A fact known for three states is a list
    in the text, not a map: "councils that check the governor" was dropped as
    a map because Iowa's Executive Council and other boards of elected
    officials would have been coloured as having none. Draw categories in
    `--cat-*` and `--scale-*`, never party colours, and keep a state that has
    none of a thing ("X" in the Census table) apart from a count of zero.

50. **A compiled table is a lead, not a source.** The Book of the States
    2022 gives New Jersey's Supreme Court five justices; it has seven. Its
    tables also predate Utah's 2026 enlargement and Maryland's 2022 rename.
    Read a compiled table from its raw HTML or file, not through a
    summarizer, and check it against each state's own record and for
    changes since it was published before a map shows it.

51. **A member who cannot be placed is listed, never guessed.** Open States
    names districts as each legislature does ("10th Bristol", "Belknap 1",
    "10A"); the Census names them its own way. `statelegs.norm` reduces both
    alike and anything left over is reported and shown under "Not on the
    map" - New Hampshire's floterial seats, Maine's tribal representatives,
    each card naming the district it holds. A nearest-name match would put
    someone on the wrong district, and a map makes that look entirely
    normal. A seat with nobody listed is "nobody listed", never "vacant"
    (rule 19): its own legend entry and an outlined square in the seat
    strip, never folded in with Nebraska's nonpartisan seats. The cards
    printed every page Open States read - up to eighteen raw URLs, past
    sessions' pages, PDFs - and among them Rhode Island's roster links some
    twenty representatives to one colleague's page. A card links one
    `legislature.member_page`: a member's page on the legislature's own
    host, never a past numbered assembly's, or one whose address names
    another member and not them (rule 3), or another chamber or district.
    The first fix chose by host alone and linked 79 senators to their old
    House pages or another district's: Kentucky, Louisiana, Texas and
    Florida key a page by seat, so it shows whoever holds that seat now.
    Label the link as what it is - a bill list, a past session's page, a
    caucus's page, the chamber's list - and a district the 2026 record
    names for a special election is on the ballot, never "not up". A
    floterial seat is one RSA 662:5 makes floterial (`NH_FLOTERIAL`); any
    other unplaced name is unmatched. A portrait that is a search
    engine's thumbnail is not shown; one is dropped as missing only when a
    GET answers 404 or 410 (`statelegs.check_portrait`), and left off
    (`notImage`) when a 200's first bytes are a page or a one-pixel image
    (rule 52's reading: Connecticut's House Republicans answer every image
    address with a page, Michigan's House Democrats' files are 1x1) - asked
    again on every run, and an empty body or a bot wall's "Request
    Rejected" or challenge page concludes nothing (rule 8). Texas's host
    refused one machine every connection (rule 8), and HEAD lies:
    Massachusetts answers it 404 for portraits GET serves, and the first
    run called 211 working portraits missing. An answer stands 8 to 14
    days, by the member's id (`statelegs.recheck_after`): standing 14 for
    everyone, one run's answers all fell due on one later day, and every
    fourteenth refresh asked about 6,700 portraits at once (68 minutes of
    the step on 2026-11-26 and again on the 29th).

52. **A rejection page is not a file.** The Census server answers a burst -
    and New Mexico's 2025 senate file, always - with "Request Rejected" and
    status 200. The downloader cached that page as the file, so every later
    run read HTML as a shapefile. `fetch_district_maps.get` refuses a zip URL
    whose body is not a zip and never caches it, and the legislative tool
    probes a file's first bytes before falling back to the 2024 release.

53. **Two sources of one count must agree, or neither is shown.** The
    county pages list 92,114 governments from the Census listing; the guide's
    local map counts them from the Census table. `localgov` refuses a listing
    whose count disagrees with the table for any state and type. Join a
    government to its county on the Census code, never the county's name,
    and show what the listing does not hold - who serves - as absent, not
    guessed.

54. **A majority of seats is not a majority that governs.** Counted by
    seats, as NCSL counts them, Alaska is a Republican trifecta; the
    Legislature's own roster lists a Republican as minority leader in both
    chambers, because coalitions of both parties run them. Control is
    counted from Open States and from NCSL separately and shown only where
    they agree; a seat with nobody listed counts for no one, so 67 of 134
    is not a majority. What the counts cannot show goes in
    `stategov.COALITIONS` with its evidence, and `build` warns once the
    seats stop fitting it - or once the members listed belong to a later
    legislature, read from the session in their own links. The NGA's roster
    page carries the NGA's own links and logo before its list: read only the
    list items, or Alabama's governor gets the leadership page and the logo.
    And the NGA's pages are themselves wrong about two governors' first day
    in office, so a date is shown only where Wikidata records the same one.
    Wikidata's governor is the term held on the day it is read
    (`executives.read_wikidata`): from November 2026 its editors entered the
    governors-elect with their January starts and no end, the latest open
    term put Jonathan Kreiss-Tomkins in Mike Dunleavy's place and Tommy
    Tuberville in Kay Ivey's, and the refresh of 2026-11-29 dropped
    seventeen governors' confirmed first days, dates of birth and offices
    held as "no Wikidata item". A term begun after the day, or ended by it,
    is nobody's that day, and a state the answer says nothing of keeps its
    last check for the same governor (rule 8). Nor is a bare id a name:
    Sarah Huckabee Sanders's item lost its English label in November 2026,
    the label service answered "Q27986907", and from November 5 the
    cross-check called her someone else; an item with no English label is
    named by its English Wikipedia article's title (`executives._name_of`).
    The legislature pages showed Alaska's seat counts and a red map with no
    word of its coalitions, and split New York's Senate into six "parties"
    by fusion line. They now carry the state page's count, majority and note
    (`legislature._count` fails the build if the two disagree), count
    "Democratic/Working Families" as Democratic with its line named apart,
    and draw one square per seat, since an area map gives a chamber of
    dense city districts to its rural party (Minnesota's tied House).
    NCSL re-dates its table after an election, and may then count the
    members elected that day rather than those who sit: compared with Open
    States' sitting members, every chamber that changed hands would read
    "The sources disagree" months before its new members sit (the
    incoming-states critique, M10). So `executives` keeps a table dated
    after the election, or undated, apart from a cached one dated before it
    (`postElection`, `stategov.hold_post_election`); the earlier table stays
    the one compared, and every build says so until a person adopts the
    later one by hand, once it is seen to count the members who sit.

55. **An association's roster is the authority on its members, and only
    on them.** NASS's member for Alaska, Hawaii and Utah is the lieutenant
    governor; NLGA's for Arizona, Oregon and Wyoming is the secretary of
    state. Where two rosters name one office's holder they must name the
    same person of the same party, or the page names both and shows neither
    (`officers.overlaps`), and "Acting" is the same office on either roster.
    An entry NASS marks "Currently Not a NASS Member" is not NASS speaking
    for its member: its Hawaii entry named a lieutenant governor NLGA's
    member had replaced. Compare
    names without honorifics ("Hon.", "High Chief"), strip invisible
    characters (one RAGA card carried a zero-width space, and two cards for
    one state then disagreed), and drop a card whose "name" is a state:
    RAGA prints "Maryland" and "Vermont" where it has no member. RAGA also
    lists a North Carolina attorney general who lost the 2024 election, so
    an attorney general's name needs the office's own confirmation.

56. **A name is confirmed where the office names it beside its title.**
    `officers.names_holder` takes the full name within 80 characters of the
    title, up to two middle words between first and last, or the title
    directly before the surname ("Attorney General Sunday"). It never takes a
    different first name: DAGA's "Tish James" is the office's "Letitia
    James" only through `NAME_FORMS`, an evidenced entry, because "Attorney
    General <anyone> Brown" on Utah's site could be Washington's Nick Brown.
    A site that refuses the request, or draws itself with JavaScript (fewer
    than 300 visible characters), concludes nothing (rule 8) and is tried
    again before the listing is shown as an association's, attributed, with
    the words that this site's automated check could not read the office's
    site - never that the site "refuses automated requests", since a
    refusal, a timeout and a page drawn by script look alike to the read
    (rule 19): ncdoj.gov, said to refuse them, had only timed out; the
    office's page read by hand (`overrides.OFFICERS_READ_BY_HAND`, rule 57's
    way) confirms the roster's holder where its quoted words pass this test.
    Text inside an HTML comment is not on the page: North Carolina's keeps a
    commented-out "Attorney General Josh Stein". And a name counts only
    directly beside its title - an 80-character window confirmed "former
    attorney general Treg Taylor" on Alaska's page, and a governor standing
    beside the attorney general. A confirmation is the office's word on the
    day its page was read (`confirmedOn`, with the listings it did not name,
    `alsoListed`), and a site that concludes nothing keeps it while the same
    association lists the same holder of the same party and no listing is
    new (`officers.kept_confirmation`): ncdoj.gov did not answer on
    2026-10-20, -21 and -22, and North Carolina's page read "The sources
    disagree: Dan Bishop (R); Jeff Jackson (D)" over the office that had
    named Jackson on every read. And a read is whole only when every page
    it set out to read answered (`officers.OfficeRead`): one whose linked
    attorney general's page (or that drew itself with JavaScript) did not
    answer confirms whom it names only where one association lists someone -
    with two, the unread page may name the other, which a whole read shows
    as a dispute - and otherwise concludes nothing, never "does not name
    them", nor drops a photograph. Past `KEPT_STALE_DAYS` a kept confirmation
    is a warning (`officer-confirmation-kept`) to read the page by hand.

57. **A court's members come from the court.** No national source lists
    sitting state justices, so `courts.COURTS` holds a recipe per court and
    `read_court` refuses a roster with more names than seats or two chiefs.
    Fewer names than seats is "nobody listed by the court", never
    "vacant" (rule 19). "Chief" is the chief: Arizona's Vice Chief Justice,
    Utah's and Washington's Associate Chief Justice and Kentucky's Deputy
    Chief Justice are not, and Utah's page, which names no chief since its
    chief justice retired, is shown as naming none. Recipes run
    case-insensitively, so a pattern that must see capitals scopes it
    (`(?-i:...)`): Montana's matched "is" and "was" as names.

    A page a plain request cannot read is not yet unreadable. Ten courts
    once showed nobody, among them New York's Court of Appeals. They are
    read now in four ways:
    - A page that draws itself with JavaScript, or answers only a
      browser, is read in a headless Chrome (`browser: True`,
      `tools/read_court_pages.mjs`). That Chrome uses its own headless user
      agent, and a page that answered with an error status is not read.
    - A PDF roster is read from its own text (`pdf_lines`), and the date it
      gives itself is shown. A move along a line joins text and adds no
      space: the first reader spelled "Keou gh" and "Taft -Carter".
    - A site that refuses every automated reader is read by hand from the
      court's page, in `overrides.COURT_ROSTERS`, with the day and the
      page's words quoted. It is checked like a read roster, and the page
      says "read by hand on" that day.
    - Only a court nobody can read stays in `UNREADABLE`, listed without
      members and never filled from Wikipedia or Ballotpedia.

    A run with no Chrome keeps each court's last good read (rule 8), and the
    build warns once a read, kept or by hand, is `courts.STALE_DAYS` old.
    Each read carries its own `read` day, kept with it: dated by the cache's
    `fetched`, which every run rewrites, a court that never read again
    would never have aged. A hand-read roster that does not fit its court
    stops the build (`curated_errors`), as a read one never reaches the
    page. A browser page is read only on the court's own host, a PDF line
    only as a name and nothing beside it, and any change in a court's
    members is reported (`changed`). Count what a new recipe reads against
    the page: Louisiana's first read five of seven, and Tennessee's missed
    a justice whose card linked his old court.

    The District's and the territories' own highest courts are read the
    same way (`courts.OWN_COURTS`): the owner asked why the Virgin Islands'
    judges were missing, and while the federal count was right, the page
    named no court of the territory's own. Each is shown under its own whole
    name at `#highest-court` ("District of Columbia Court of Appeals",
    "Tribunal Supremo de Puerto Rico"), as the place's own court and never a
    federal one, which are listed after it. Each member is under the title
    the court's own roster gives them ("Jueza Presidenta"), never a
    translation, and no photograph is read. Its seats are its own law's or
    the court's own words, quoted with their address and the day read (D.C.
    Code 11-702, 7 GCA 3103(a), the Puerto Rico court's own page, and the
    Virgin Islands judiciary's account of Act No. 7888 of 2016): a compiled
    copy's host is refused, and a court no source counts says how many it
    lists and no count - the Northern Mariana Islands' constitution sets
    "a chief justice and at least two associate justices" and lets the
    Legislature add more, a minimum, and shown "3 seats" its page gave a
    count the quote does not (its review). A recipe says which titles it
    knows, and a member under any other ("Acting Chief Justice") refuses the
    read; where its page allows, it guards every member's card (`every`),
    since a card in another shape dropped read "2 of 3 seats; 1 with nobody
    listed by the court". American Samoa's High Court publishes no roster of its own,
    and is unread with that reason. The notes say the place's courts other
    than its highest court are not covered, and the search names the court,
    links its block, and gives its chief in the court's own title.

58. **A shapefile says its own encoding.** `read_dbf` decoded every layer
    as Latin-1, dBase's default, and the Census writes UTF-8 and says so in
    the layer's `.cpg`: "DoÃ±a Ana County" and sixteen Puerto Rico
    municipios were on the district, legislature and county pages for weeks
    with nothing failing. `read_layer` honours the `.cpg`, and
    `test_no_vendored_or_generated_file_carries_mojibake` fails on "Ã" or
    "Â" followed by a character from U+0080-U+00BF in any map or data file.

59. **A city is joined to its government only one to one.** The Census
    listing's place codes are not its boundary file's (Texarkana, Texas:
    68810 against 72368), so `counties.match_cities` joins on the name -
    within the state, never across one - and only where one place and one
    government share it, or, for a name shared, where one government of it
    is filed in the county the place's point lies in. Passes go from
    strictest to loosest over what the last left: name and legal form (the
    city and the village of Pewaukee, Wisconsin share a name and a county);
    name; name without the forms after it ("Phenix City" is the listing's
    "CITY OF PHENIX"). A place left unjoined is drawn and says so, the
    government stays under its county, and the build reports both. Never
    fall back to a town or township of the same name: the Village of Rib
    Mountain was incorporated in 2023 from a Town of Rib Mountain the 2022
    listing still holds, and joining them would show a dissolved
    government as the village's.

60. **A town or township is placed by its Census code, never its name.**
    For the 16,214 town and township governments the listing's FIPS_PLACE
    is the county subdivision's own code (`localgov` keeps it as
    `cousub`), and 16,167 of them are on a subdivision of that code.
    `counties.build_towns` joins on the code; the name is a cross-check
    (`same_town`), and a code whose names disagree, or one two governments
    claim, is reported and not drawn. The other 47 changed after 2022 and
    stay under their county: Wisconsin's Town of Madison was dissolved,
    and looking it up by name would have put it on the City of Madison;
    the Town of Rib Mountain's name now belongs to the village that
    replaced it. A city's FIPS_PLACE is not its boundary-file code
    (Texarkana: 68810 against 72368), which is why cities are joined by
    name (rule 59) and towns are not. Draw what a reader must find among
    thousands at a size that leaves room: Minnesota's 1,774 township rings
    at the cities' dot size covered its cities on a phone. A code is not
    enough on its own: the subdivision must be one the Census says
    governs (status A, B, C, G or I in its Gazetteer) - Mitchell, South
    Dakota's township is unorganized territory in every Gazetteer since
    2015 - and a town listed under another county than its subdivision
    (the Town of Pomfret, Connecticut) is reported as such, not as missing.

61. **A figure needs a source the page can name, and a curated row is two
    ids and a seat.** The 2026-10-13 audit found:
    - Three governors who never filed (Kemp, Beshear, Chris Sununu)
      listed as Senate candidates with round-number totals ("Raised
      $22,000,000.00").
    - Curated birthdates that disagreed with the person's own article in
      17 of 20 checked.
    - "~92% Party Loyalty" on 536 profiles, independents' included. It
      was 80 + 30 x |DW-NOMINATE|: one number derived from another and
      shown as a measurement.
    - Unsourced net-worth figures beside a disclosure link, as though
      taken from it.

    A curated row now carries its profile id (`ID`, so deleting a row
    renumbers no one; odds.json and the enrichment cache key on these
    ids) and the person's own filing (`FEC Candidate ID`). `validate`
    fails a row without either, a filing for another seat, and any money
    whose `financeSource` is not the FEC. The rows hold nothing else: not
    biography, platform or committees. Biography comes from the
    ballot-linked article (rule 38), net worth from nowhere (rule 26), and
    a label speaks only of what its status knows. A member with no
    primary line for their seat is "Not running for re-election", never
    "Not on the ballot": Byron Donalds is on Florida's, for governor. It is
    the same words whether the results list a retiring member as withdrawn
    or not at all - the two read differently side by side in the Senate
    view - and only the hover, which cites its source, differs; an
    appointee, never elected to the seat, is "Not running in 2026". A
    future year speaks of the seat: a senator's card says "Seat up in
    2028", never "On the ballot in 2028", because the data knows when the
    term ends, not who will run.

62. **A refused name match is not an absence, and an unsettled person is
    never counted on the ballot.** The results page writes people as they
    campaign ("Max Ganorkar", "Buddy Carter", "Lisa Carlquist") and the FEC
    as they filed ("GANORKAR, MAHESH", "LISA, CARLQUIST"). 36 such filers,
    six of them November nominees, were told "Not on the 2026 primary
    ballot". `results.apply_cache` settles a page name only when it is the
    filing's words in any order (unique among every filer in the race) or
    an alias in `overrides.RESULT_NAMES` evidenced by the campaign's own
    FEC committee. Anyone else whose surname, or a near spelling of it, is
    among the page's unmatched names is never called unlisted:
    - if every such name lost or withdrew, they are off the ballot either
      way and read "Not on the November ballot" (`raceStatusUnconfirmed`);
    - otherwise they are undecided (`maybeNamed`) and counted once, as the
      page's name.

    The first fix left 29 of them with no status, so the races counted
    people who had withdrawn (J.D. Scholten) as challengers.
    A nominee whose filing is under $5,000 is on the ballot all the same.
    `races.build` names them from the filing (`belowThreshold`), never
    twice for one person.

63. **A November result is read like a primary result, and not before the
    day after.** `results.general_held` opens the November table on the day
    after Election Day; a single marked winner is `elected` and the rest of
    that ballot `defeated`, and no mark or two marks change nothing.
    One race is read by one function, `results.read_race`, from its section
    of the page, the race's people as its caller knows them (`RacePeople`:
    for Congress the FEC's filings, the roster's names and aliases, the
    state's certified or qualified list; it answers `same`, `on_a_list`,
    `vouched` and `untied`) and the law that elects the office (`RaceLaw`,
    `race_law`), and returns everything stored for the race; `build` calls
    it for every race, and nothing a race's reading depends on stays in its
    loop. Who is elected is one table keyed on the state and the office,
    never the state alone (`kyc/election_law.py`'s `ELECTION_LAWS`:
    plurality where no entry says otherwise, a majority or a runoff with its
    day, ranked choice, and the all-party primaries, each provision quoted):
    keyed on "ME", the ranked-choice gate Maine's races for Congress are held
    to would have held its governor, elected by plurality, for ever. Moved
    without a change (2026-11-17): replayed from the same starting caches
    over November's saved pages, eleven sets and clocks from the night of
    November 3 to December 13, every cache and every log line was main's.
    Georgia's general runoff (`election_law.general_runoff`) is a runoff table
    naming no party whose people were all on the November ballot - a June
    party runoff titled "Runoff results" holds a loser who never was. From
    the day after December 1 a runoff with no result read is in the past
    tense, as Louisiana's December round and a November nominee are
    (the owner's decision of 2026-11-01): "Awaiting the Dec 1 runoff
    result" on a card, "Ran in the December 1 general election runoff:
    awaiting result" in the dialog and on the share pages (`heldRunoff` in
    `KYC.raceStatus`'s words, `share._held_runoff`). The words take the
    race's own date, so the Delegates' runoff in Guam and the Virgin Islands
    (November 17, 48 U.S.C. 1712) reads the same a fortnight sooner, while
    Georgia's is still "In the runoff" and Louisiana's "In the Dec 12 general
    election"; the grid's key lists each day its races hold, and a member's
    run in a runoff that has been held is "ran for" (`contestLine`'s
    "awaiting" stage), on the card and the dialog's cross-link alike.
    Rehearsed on 2024's pages as they stood the morning after Election Day
    and once certified (2026-11-01), the reading called no race wrongly, but
    a table titled by its seat alone ("Florida's 1st congressional district,
    2024") was never read as the November one - 83 seats in eleven states;
    a ranked-choice count (`election_law.ranked_choice`: Maine's and
    Alaska's for Congress) elects only
    beside a majority in a table that marks the winner, since first choices
    are a lead (Poliquin led Maine's 2nd in 2018 and lost); and a certified
    list's other candidates, whom the page's November table leaves out, lost
    once the page marks its winner - left "nominee", they read "Awaiting
    result" under "Won by". Its review found three ways to a wrong
    "Elected" still open, each now refused: a majority taken of the named
    rows alone (Alaska's 2026 table named two of four and two "TBD"
    slots, and write-ins kept in a line of their own were dropped), so it
    is of every vote the table counts (`boxVotes`: its total, write-ins,
    withdrawn rows; a line with no count concludes nothing) and the
    November tables must name every nominee the infobox does, and in a
    ranked-choice state everyone the certified list prints; Georgia,
    which also elects by a majority, gated as they are; and a table titled
    with another year than the cycle's ("Texas's 28th congressional
    district, 2024" above an unmarked 2026 one) read as this November's -
    it is another election's (`_stage`), and a party's assembly is not
    read at all. And a mark needs a filing and a count behind it
    (`results.refuse_marks`, read on the night of 2026-11-04, when this read
    began to publish without a person): South Carolina's page named "Peter
    Griffin" for a minute at 03:33 UTC, Iowa's and Colorado's named a winner
    at 0 reporting and Massachusetts' at 15, and North Carolina's and South
    Carolina's November tables carried a mark over empty count columns. So a
    November mark is refused - it concludes nothing, the race reads as before
    the count and keeps the last read of it (`carry_refused`, rule 8), a line
    in the read's log says `[REFUSED]` and `validate` names the race
    (`result-mark-refused`) - where it is on a name no filing fits and no
    certified list prints, however the page spells it (rule 62's matching and
    `RESULT_NAMES` apply; the name then stands on no ballot, and the table
    with it, or a real nominee whose row a vandal took reads "withdrawn"), on
    someone its table's own counts do not lead, or one of two; where its table
    holds fewer than two counts above zero, it stands only on the same page's
    infobox - counts above zero, the marked person leading, not marked ongoing
    and at least `REPORTING_FLOOR` reporting where it says (North Carolina's
    2,431,822 to 1,624,770, South Carolina's 984,027 to 916,267 at 95) - or
    on nobody else being on the ballot, since an unopposed count may never
    come: the certified list prints them alone (and no write-in) and is the
    whole ballot (Florida's "unopposed"), or with no list the table and the
    infobox name nobody else and no primary on the page crowned anyone else,
    which the status table alone cannot say: a nominee a November table left
    off reads "withdrawn" to it. An open primary's two marks must be its table's two
    highest counts, and a December round's mark must lead its table. All this
    is beside the ranked-choice and majority gates and weakens neither. Its
    second reader found more that a vandal or a prepared table could reach, each
    now refused the same way: a mark on a filer a whole certified list does not
    print, or whom the page's own primary eliminated, on a row naming no other
    ballot line (`_eliminated_on_this_line`: a vandal who renames a row to a real
    filer's name passes the filing test; a list printing them, and another line,
    let them stand - a qualified list's name counts as a certified list's, rule
    64, or a true Louisiana call would have been held for ever); a name in
    Georgia's unpartisan runoff table with no filing, and any such table the
    November counts do not send the two to (`_runoff_stands`: the two highest,
    nobody at a majority), or an empty one an editor prepared settled the race.
    A person's count is their "Total" row where it is filled, else the sum of
    their lines (`_counted`: on New York's fusion tables a mark on a larger
    last line stood over more votes in all). "Alone" asks the primaries too:
    anyone in a table the marked person is not in may be on the ballot. After
    the count a name only the infobox gives, with no filing and no list, adds
    nobody (`refusedNames`, `result-name-refused`): the night's vandal, with no
    mark anywhere, would have stood "Also on the November ballot". The race is
    not held back for it. Its share reporting is its first number, whatever is
    around it ("15%<ref>", "under 15%"), and a field with none concludes nothing.
    Replayed offline over the pages of the two reads of that night, it made
    every call they had made (all 10 and all 3), with no other status changed,
    and refused none. A seat's own article ("2026 New York's 13th congressional
    district election", behind a section's `{{main}}`) is not followed: read on
    trial it marked the winner hours ahead of the state's page, but printed a
    filer's name as that page's "Manual "Jomo" Williams" and dropped the
    winner's Working Families line, so NY-13 waits for the state's page. And a
    decided race's words are in the render suite's own rewind (`rewindToCampaign`):
    an ordinary mark in California, Washington, American Samoa or Louisiana
    failed it, which would have held the refresh that brought the mark, so
    `allPartyPrimary` stays on a decided status (no word reads it there) and the
    rewind reads an open primary's people back to the qualified list. The
    check of the 63 calls the refresh of 2026-11-09 brought found two more
    ways to a wrong word, each now read right or refused. A November row
    renamed over its party's nominee made the nominee "withdrawn" (won the
    primary, and not on the ballot) and a person nobody filed as "defeated":
    Minnesota's 8th's DFL row read "Jeanne Hendricks", a name the page gives
    nowhere else, over the primary's winner and the infobox's nominee, Trina
    Swanson, on her very 168,350; its 5th's wrote "Joe Nagel" for the
    primary's and the infobox's John Nagel; Ohio's 11th's "Mike Krichner" for
    Mike Kirchner, two letters swapped, which no fold caught. A party's
    primary winner, or the infobox's nominee a filing holds, missing from the
    November table is never "withdrawn" on that alone when the table holds a
    row of that party under a name the page gives nowhere else but, at most,
    its infobox (`results._displaced`). Whose the row is is decided where the
    filings are known (`november_row_names`), in this order. A row whose
    name is the nominee's own filing, by the matcher or by an evidenced
    `overrides.RESULT_NAMES` entry on their FEC id, is theirs: Indiana's 6th
    has "Cinde Wirth" win the primary and writes "Cynthia Wirth" in its
    infobox and November table, the filing is "WIRTH, CYNTHIA (CINDE)", and
    with both names fitting it neither was matched - "withdrawn" under one,
    listed with no profile under the other. A row a filing or a state's list
    holds is a person, and a nominee a Withdrawn list names, the state's
    whole list for the race does not print (rule 77: the list is the
    ballot), or the section's own sentence says left the race
    (`_left_in_prose`), reads as the page says: a real replacement is not
    undone. Then the row is the nominee's where the infobox credits them
    with that row's very count, or where, unmarked, it shares their surname
    and no other filer in the race carries it: they take its result, the page's
    spelling is not shown, nobody is listed twice, the row carries none of
    its own link (rules 24 and 33), and the read's log, the cache's
    `renamedRows` and `validate` (`result-row-renamed`) say which and why,
    for a person to look at. Any other such row on a Democratic or
    Republican line is refused as a mark on such a name is (`refusedRows`,
    `[REFUSED]`, `result-row-refused`): the name stands on no ballot, in the
    infobox either, its count stays in the table for the winner's own mark
    to lead, and the nominee it stands in the place of reads as before the
    count ("Awaiting result"), keeping a loss the last read took while this
    read still names the winner (`carry_refused`). Where a majority elects
    (Maine, Alaska, Georgia) a refused row holds the winner's call too, by
    the gate that the November tables name every nominee, until a person
    settles it. A person settles a refusal with what the warning names: an
    evidenced `RESULT_NAMES` entry where the row is the nominee under a name
    their campaign uses; the state's certified list for the race in
    `overrides.CERTIFIED_BALLOTS` where it is a replacement the state
    certified, and the row then stands as the page has it; nothing where
    the name is a mistake, and the refusal stands until the page is
    corrected. On any other party's line the two folds still apply, and a
    row neither settles reads as the page has it, with a warning
    (`unsettledRows`, `result-row-unsettled`): a minor party substitutes its
    candidates, and theirs often have no filing. Its second reader found the
    first version taking the very count among the tables alone, before any
    filing was asked: a replacement who had filed lost her row, and an
    "elected", to the primary's winner who had withdrawn, wherever a stale
    infobox still credited that winner with the count; a primary's loser
    the infobox named with the count took the row; the renamed row's own
    link became the nominee's ballot article, ahead of her own, a
    stranger's article whose surname check passes by construction; and
    renaming the infobox's nominee with the row made the primary's winner
    "withdrawn" again, a name the infobox gave being "elsewhere on the
    page" - an infobox is one editor's word, and the same word in two
    places is no second source. A top-two primary's two (California,
    Washington) are their own parties' nominees for this, with an infobox
    or without, and "After Swan's death ... nominated in her place" and
    "succeeded Trina Swan as the nominee" are read as leaving. The reader of
    the merged version found the sentence test switching the whole
    protection off, without a word, on any sentence holding the nominee's
    surname and then a "left" word: of the 1,106 people standing on the
    November tables of the pages saved on 2026-11-09 it said nine had left,
    seven of them their primary's winner - Doug Ollivant ("Prior to the date
    of the forum, Ollivant withdrew"), Trever Nehls ("after Troy Nehls
    withdrew"), Patty García (Chuy García "withdrew his nomination"),
    Darline Graham (her brother "died") - and a renamed row would have made
    each "withdrawn" with nothing logged. A sentence counts only where it is
    plainly theirs - their surname bare or after their own given name, never
    after another's, never bare where the section, its captions and
    galleries included, names a namesake, never "Graham's" something else -
    and plainly about the race: a death; the race itself directly after the
    words ("from the race", "the nomination", "the ballot", "the general
    election", "the ticket", "her campaign", "as the nominee"); or the
    November row's own name ("replaced by Jeanne Hendry", "in favour of
    Hendry"). A forum, a debate, another office, another party's
    nomination, a relative's death and another candidate's bullet are not;
    "stepped aside in August" with no more said is not either. The reader
    honours only the departure sentences it honoured before, and never
    more: PR #241 widened it three times - an age, a party's bracket or
    title, "her re-election bid", "the race for health reasons", a month or
    a word that opens a sentence before the surname, captions left unread -
    and each time its readers found sentences of the new shapes about
    another race honoured, and a nominee the reader rightly read "defeated"
    made "withdrawn" ("Swan ended her re-election bid and ran for
    Congress", "Swan, the Republican nominee, withdrew from the race",
    "Swan, 81, died in 2019", "Swan withdrew" beside a gallery picturing a
    Jo Swan). Anything else that may be a departure is a doubt, and the row
    is refused for a person (`_departure`): a sentence in any of those
    shapes; one the reader would honour that is an image's caption, writes
    the surname in lower case ("a swan died"), names another year than the
    cycle's ("Swan withdrew from the race in 2018") or puts another party's
    title before the name ("Republican Swan withdrew", of a Democrat); and
    any departure that a sentence naming them, or the next sentence, may
    undo - a reinstatement, a re-entry, a reversal, a denial, a false
    report ("a court reversed Swan's removal from the ballot", "Stone
    denied any part in it"). A doubt takes the place of any departure
    honoured beside it. Neither the very count nor the surname then folds
    the row: it is refused on any party's line, the sentence and why quoted
    beside the remedy (`refusedRows`, `[REFUSED]`, `result-row-refused`),
    and the nominee reads as before the count - never "withdrawn" on a
    sentence the reader never honoured, never "defeated" on a count a
    sentence may say is someone else's. A marked row is refused beside a
    doubt as an unmarked one is, on any day: left to the mark's own refusal,
    which comes only after the count, it stood as the page has it until
    then - the nominee the very count had made "nominee" read "withdrawn"
    without a word - and after it wherever anything else vouched for the
    row's name. Refused, its mark elects nobody, and after the count the
    race keeps the last read of it, as under a refused mark (`carry_refused`,
    the row's `marked`): kept out of that, a race called the day before lost
    its call - winner and loser both "nominee" again - the day the winner's
    row was renamed beside "Stone withdrew from the race in 2018", where the
    mark's refusal had kept it (PR #241's fourth read). Any other
    sentence not honoured changes nothing: the row goes on to the folds and
    the refusal, which a person sees. One honoured is never silent: the
    race records the row with the sentence quoted (`unsettledRows`, a
    `[note]` in the log, `result-row-unsettled`), and so it does for a
    nominee the state's whole list leaves out. A marked row is never the
    nominee's by the surname alone - a relative named in the place of a
    nominee who died, with no filing, who won, made the dead nominee
    "elected" - and is left to the mark's own refusal, which says whose
    surname the row shares and names the `RESULT_NAMES` entry on the
    nominee's FEC id that would read it as theirs; the infobox's very count
    still folds one. Nor is an unmarked row the nominee's by the surname
    alone beside any sentence holding the nominee's surname and any word of
    leaving at all, however loosely (`_may_have_left`: the first version's
    test, bullets and captions included): PR #217's second reader found
    plain departures ("Swan withdrew from the race for health reasons",
    "Swan, 58, died") unhonoured, and the departed nominee taking the row of
    the relative named in her place, and its loss, with only a renamed
    row's warning. Such a row is refused instead, the sentence quoted beside
    both remedies - the alias, and the state's certified list, the only one
    for a nominee with no filing to key an alias on - on a minor party's
    line too: read there as the page has it,
    "Free withdrew from the October debate" made a minor party's filed
    nominee "withdrawn" (PR #241's second reader). "Left" is such a word
    only as the verb ("left the party", "left office", "left the stage
    early"), never the direction, the politics or an image's alignment
    ("left-wing", "the left", "her left", "from left to right", "left of
    centre", "|left|thumb|": of the 27 sentences holding the word on the
    pages saved on 2026-11-11, 22 are those). The state's whole list
    leaves a nominee out only where it prints no name, under their party,
    that no filing holds and that may be theirs (`certify_race`'s test):
    printing them under a legal name the matcher cannot tie to them, it
    read as their having left. Where it prints one, nothing can tell whether
    it is them or someone named in their place - the list's "Hollis Swan"
    over a row "Butch Swan", by the surname fold, made the nominee
    "defeated" against the list beside Hollis Swan "defeated" too - so
    neither fold is taken, and the row is refused, on any party's line, with
    the list's name and the remedy. A rename that changes the row's party
    too is held: where one nominee alone is missing, the table holds no row
    of their party, and one row alone is under such a name on a line whose
    own nominee is already in the table, it is that row (California's
    Republican finisher beside a second "Democrat" nobody filed as), and a
    top-two finisher with no party preference is that line's. A line's own
    nominee is anyone on it the page names elsewhere or a filing holds, a
    primary's winner or not: a party unopposed in its primary often has no
    table on the page, and asked of the primaries alone the rename was
    silent. But a row taken for the nominee only so - not on a line whose
    nominee a primary or the infobox names - takes no fold (`held`): the
    nominee read "withdrawn" there before, and the very count made them
    "defeated" on the row's count alone, so the row is refused for a person -
    whatever ties it: its count, its surname, or the matcher's word that its
    name fits a filing of theirs. Only a person's record reads a held row as
    theirs (the `RESULT_NAMES` entry the refusal names, the curated
    roster's name). And the wider test adds a row and takes none away: the
    one row on a line a primary or the infobox names is read as it always
    was, unheld. Asked of the wider test alone, a second line standing by a
    filing, with a row of its own no filing holds, made two rows of the one,
    and the nominee the very count made "defeated" read "withdrawn" with
    nothing said (PR #241's third read).
    A rename onto a line no party nominates one person for (an
    independent's, a write-in's), or onto a minor party's only row, is not
    held: its person may simply have no filing, so the row reads as the
    page has it, the nominee the table leaves out reads "withdrawn" as any
    nominee a November table leaves off does, and nothing warns of it. And
    a `RESULT_NAMES` alias that neither its race's page, as read, nor the
    state's list gives any more, letter for letter, is recorded by the
    read (`staleAliases`) and warned (`stale-result-name`), only of a page
    that was read (rule 8). Letter for letter is how an alias is applied,
    and nowhere otherwise: PR #241 called one "given" where a page's name
    only folded to it or fitted it (accents, capitals, spacing, a given
    name that fits), so the entry "Kit Swan" beside the page's "Kit Swán",
    "Kit R. Swan" or "Kitty Swan", or a refusal's remedy typed a letter off
    the row's spelling, settled nobody and was no longer reported (its
    fourth read). Replayed over that evening's pages, this reader
    changed no status, name or unmatched entry and wrote no note, and no
    alias was stale; with the second reader's six follow-ups, replayed over
    the two sets of pages saved on 2026-11-10 and 11, it changed nothing at
    all, and of the 1,146 people on their November tables it still said
    none had left, and doubted the surname of 51; with PR #241's readers'
    follow-ups too, it changes nothing on either set, says none of the
    1,146 left, doubts none of their departures and 45 of their surnames
    (51 before "left" was read only as a verb),
    and the reader that honours gives the sentence it gave before to each
    of the 18,560 questions (a person a section names, a November row)
    asked of every race section of both sets, and to each of 450,000
    made-up sections of every shape tried. What it answered for 389 of
    those, the readers' own sentences among them, is pinned
    (`tests/fixtures/results/departure_sentences.json`): a test fails the
    day it honours another, and no reader's sentence makes a nominee
    "withdrawn" who was "defeated". And a mark inside
    recount range is an editor's call, not a count's: Minnesota's 1st was
    marked for Jake
    Johnson on 163,055 to 162,733 (322 votes, 0.10 points) with the infobox
    declaring him on November 6, and by November 8 its `after_election` and
    `ongoing = no` were blanked while the table kept its mark. A mark whose
    lead is under `results.CLOSE_MARGIN` - half a point of every vote the
    table counts, the margin at which Florida and Arizona recount without
    being asked - stands only while the same page's infobox declares that
    person (`after_election` naming them, not marked ongoing); otherwise it
    concludes nothing, as any refused mark (`result-mark-refused`), and the
    race keeps the last read of it. The infobox declares by the first line of
    `after_election` (the party is often written under the name, and run
    together the two named nobody), and the share is of every vote once
    (`boxOnce`): a New York fusion table's "Total" rows doubled the count, so
    its threshold was a point and the share printed to a person half the
    true one. Replayed offline over the 92 pages of that evening, the fixed
    reader changed seven races and nothing else: Swanson and Nagel lost,
    Kirchner and Wirth are nominees again under one name each, none of the
    four other names is shown, MN-1 awaits its result, and two write-ins
    (rule 77) are no longer read as on the ballot. Who
    lost in November is not off the ballot and stays in view. A nominee
    with no result after Election Day reads "Awaiting result" as of the day
    the results were last read, never "On the November ballot" as though
    nothing had happened. The status words live in one table,
    `KYC.raceStatus`; five views each kept their own and every new status
    had to be taught to each. The 2026-10-17 audit found the same split
    again: a filer the results do not settle was "Ballot status not known"
    on a card, nothing in the dialog and "Challenger" on the map, and a
    member's run elsewhere read "Running for" after a loss. Every view now
    reads a person through `KYC.standing` (the table, plus an unsettled
    filer) and a member's other run through `KYC.contestLine`; a race's
    people come in one order, the pipeline's (`races.order_people`: the
    holder, then by surname), said under the race - the holder clause only
    when the list shown opens with one (`KYC.raceOrderNote`): under the
    Senate view's "Running for this seat" it named Barry Moore as
    Alabama's holder. A curated "another office's nominee"
    (`overrides.OTHER_OFFICE_NOMINEES`) is in the past tense from the day
    after Election Day (`KYC.otherOffice`), since this site does not read
    that race's result - but a race for governor's, as far as this site has
    checked it (rule 107). The render suite builds pages on a frozen
    campaign-season clock (`CAMPAIGN_NOW`) and reads the data back as it
    stood then (`rewindToCampaign`), or every check that looks for a
    nominee would fail on the first called race and hold each refresh. And
    a row is read whole: the row pattern once ended at a nested template
    followed by a newline (`{{nowrap|N/A}}`), so the 2022 Georgia Senate
    page lost both runoff candidates' November rows and Warnock read as
    "withdrawn" - and five New Jersey nominees were missing in 2026. Within
    one race's page a misspelling a letter apart that never shares a table
    with its correct form is the same person (NM-1's "Okapareke" made the
    primary winner "withdrawn"), and a person is matched by any spelling
    the page gives them (ID-1's "Sarah Zabel Peterson" and "Sarah Zabel").

64. **An open primary's ballot is the state's list, and a list is not a
    result.** Louisiana's House seats vote first on November 3, so until the
    count the site showed every FEC filer: LA-2 read "3 filed, none past
    $5k" over a ballot of five. `results` reads the Secretary of State's
    qualified list (`kyc/qualified.py`) for such a seat. Its people are
    `qualified`, never "nominee", and a filer it does not name is not on the
    ballot. The export carries addresses, phones and emails; only the name,
    party, date and a withdrawal are kept. Its Outcome column has never held
    a result, so any other value is refused, not guessed at. A failed read
    keeps the last list read (rule 8), and a page that fails after the count
    never takes the list away. A status read from it credits the Secretary
    of State, never "the published results". After the count the results
    page decides, as everywhere else - and twelve days after the 2026 count
    it had decided none of the six: its infobox declared four majority
    winners over tables with no counts, its prose named a runoff no table
    marked, and LA-6 had nothing. So the office's own results decide them
    first (`kyc/la_results.py`): the JSON its results page reads
    (`ElectionDates.htm`, then the round's `RacesCandidates_Multiparish.htm`
    and `Votes_Multiparish.htm`), the election found by the seat's round's
    date (`OPEN_PRIMARY_SEATS`, December's as November's), never a typed id,
    and a race by "U. S. Representative" and its title's district number
    alone. A seat's result is the office's only where every gate passes
    (`la_results.judge`), each concluding nothing where it fails (rule 8):
    every precinct and absentee batch in; one to elect; every `Outcome` one
    whose meaning is known ("Elected", "Defeated", "Runoff"; the office's
    script also knows "Advances" and "Approved", which this reader does
    not take); every name the list for that seat holds, as the list writes
    names with the party code taken off ('"Clay" Higgins (REP)' is
    "Clay Higgins", "Troy A. Carter, Sr." is "Troy A. Carter Sr."), of the
    party the list gives (`PARTY_CODES`, each code read beside the list's
    word for the same candidates), and every name on the list in the
    results; the outcomes the counts' own result - one elected with a
    majority of every vote the race counts, or in a first round the two
    highest in the runoff with nobody at a majority, everyone else
    defeated; the December round between the first round's two alone. The
    office's own page draws no outcome until it marks the election's
    results official (its script shows `Outcome` only where
    `ResultsOfficial`; "Unofficial Results" before), so a result read before
    then is the counts' own, and a deciding margin under `CLOSE_MARGIN` -
    the winner's share over half, the leader's short of it, the second
    runoff place's over the third's - waits for the official flag: read on
    2026-11-15, LA-1 to LA-4 were elected and LA-5's two went to December
    12, while LA-6's second place was 956 votes, 0.36 points, ahead of the
    third and waits. Names reach filings as the list's do (`match_names`,
    the roster's aliases, `RESULT_NAMES` through `_claim_unmatched`), and a
    withdrawal or a filer the list does not name is still the list's word.
    A status read from it credits "the Louisiana Secretary of State's
    election results, unofficial until its canvass" (`raceStatusSource`
    "office", `raceStatusSourceName`; "official" once flagged) on the card,
    the dialog, the race head - its "Won by" and its December round's badge,
    which said "per the published results", a certified count's words, over
    LA-5's unofficial one (its review) - the map's sources, the share
    pages (`share._race_source`, the status table's credits) and the
    footers, never Wikipedia. A read that fails, a gate that holds, or a run
    with no qualified list to check the names against keeps the last office
    result read for the seat, else what it had. So does a round whose files
    are older than the last read's (`la_results.older`): a races file's
    `WriteTime` or a votes file's `VersionDateTime` before the one the last
    read relied on, or missing where it had one. The three files are fetched
    one by one and the votes file's time reads 1900-01-01, so a cached copy
    of one beside a fresh `ElectionDates.htm` would have paired old counts
    with a new official flag and released LA-6 as "official" from counts
    before the canvass (its review); the newer read stays the baseline, and
    the older stamp is recorded beside it (`staleRead`). So, where the last
    read had December's result for a seat, does a read whose
    `ElectionDates.htm` lists no December election or whose December file
    holds no race for the seat: its second reader built both and saw LA-5's
    winner read "runoff" again with nothing held or said, so December
    concludes nothing, the last read's record and its election's stand
    (`unlistedOn`), and the seat is held (`office-result-held`); a first
    round a later dates file drops is held the same way, "where its last read
    had them", never "yet", and a December file back to partial counts, or an
    older one, beside a December result the last read had - shown, or set
    aside beside a page that named someone else - leaves the last read
    standing and the record it was decided on, this read's counts beside it
    (`heldRead`): such a file made a call the office's December count had
    contradicted a runoff that call merely waited on. So does a first-round
    file back to partial counts (or held by any other gate) where the last
    read's first round had a verdict: its full record stays, this read's
    counts beside it as `heldRead`, and a hold that stood on it stands -
    asked of the partial counts, a page call the full count had contradicted
    went live wherever they led it. A round a read writes
    no record of for a seat (no list, an older first round, a first round
    the dates file dropped, no race for its district, a December the read
    never reached behind a first round a gate held) keeps the last read's,
    said to be kept and from which read (`keptFrom`): dropped, the next read
    said "the office has posted no December count for the seat yet" of a
    seat whose page its own December count had contradicted (the reader of
    the fix that keeps a hold, below). Where the
    page also decides the seat and names someone else, neither is shown and
    the seat reads from the list (`office-result-disagrees`) - a page name
    that fits no filing but is the office's list name for one, as a page
    writes it ('Patricia "Bubba" Moore' as "Bubba Moore", `_one_person`), is
    that filing's person, not someone else. That holds where a gate holds
    the office's round too, its files read whole: the counts still rank the
    seat (`la_results.ranking`), and a page whose winner they do not lead,
    or whose runoff is not their two highest, disagrees with them
    (`_against_ranking`) - a page marking Lauren Jewett beside the office's
    50.4% for Scalise, or beside 100 of 522 precincts that he led, was shown,
    credited to Wikipedia - and a page's call of a seat the office holds for
    its close margin alone waits, agreeing or not, until the office marks
    its results official (`pageHeld`, the held line saying so): half a point
    is the canvass's to settle. Once December 12 is held, a page that marks
    one of the office's two the winner before the office's December count is
    posted or passes its gates waits as well, and the office's runoff stands
    (`_december_call_waits`): called against it, LA-5 went back to the list,
    its eight first-round losers "qualified" again; a page winner the
    December counts do not lead still disagrees. Nor, once the office's
    December count decides the seat, is a page that still marks only the
    first round's runoff, of exactly the office's two, with or without an
    unmarked December box an editor prepared, a disagreement: it marks no
    December result (no mark is no call, whatever an unmarked table counts),
    the office's result is shown as beside a silent page, and
    the page is noted (`pageBehind`, `office-result-page-behind`, an info
    line) - read against the office, a refresh on the night of December 12,
    between the office's count and an editor's mark, sent LA-5 back to the
    list the same way (its verifier); a runoff pair that is not the office's
    two still disagrees. A read that concludes
    nothing for a seat the last read set the page's call aside for - the
    office unread or none made, a round's file older than the last read's,
    no qualified list, a December round held - keeps it set aside as that
    read did (`_keep_last_hold`: the race and call popped, the `disagree` or
    `pageHeld` entry kept with the day of the read it is kept from,
    `keptFrom`, and validate naming it again); a read that itself decides
    resets both. So does a run whose page makes no call (an editor blanked
    the table, or its fetch failed with the office's): nothing is set aside
    that run, but the hold is carried, from the read that found it, marked
    `pageSilentOn`, and said apart as what it is (`office-result-set-aside`,
    an info line), never as a live disagreement - dropped, a page silent for
    one run and calling again on a run whose read concluded nothing let the
    contradicted call go live with no warning, and with no list read, with
    no line at all. A hold clears only on a read that decides the seat.
    `keptFrom` is the day of the read that found it, through
    any number of reads that conclude nothing, never the day of the last of
    those. A first round a gate holds says nothing of December: a hold that
    stood on December's verdict stands beside it, never asked of the first
    round's counts, which led the page's December winner over the December
    count that had contradicted the call. And with no read made, a held
    line's clause about a page's call that waits is said only while the page
    still makes the call (the `pageHeld` record keeps the seat's line apart,
    `why`): kept whole, it spoke of a call the page had stopped making. A
    kept `pageHeld` seat's line keeps the seat's own reason - the close
    margin, as the read that held the call found it (`seatWhy`) - beside this
    read's, which alone had dropped it; and a kept disagreement the page has
    come to agree with says so (`pageAgrees`), its call still set aside until
    a read concludes. PR #265's last verifier
    made LA-1's page mark Lauren Jewett over the office's count for Scalise,
    and the next read, ElectionDates.htm answering 403, showed her "elected",
    credited to Wikipedia, with no warning. A failed page never takes
    an office result away, nor does a refused page mark: `carry_refused` leaves alone a race
    this read took from the office's results, or a vandal's "Peter Griffin"
    on the page would have put LA-1 back on the list and a December winner
    back in the runoff. And the checks the refresh runs on the cache it has
    just read hold an office-decided seat to what `resolve_race` holds it to,
    settled once its first round is past (`open_seat`): reading it against
    the December 12 runoff date, the unit step would have failed the first
    refresh after the office's results were read. They are asked of a cache
    the tests make with the office's November and December results
    (`RealCacheChecks`, `RealBuildChecks`), not only of the committed one,
    which holds none. What each read relied on - the election's date,
    id, official flag and write time, the addresses, each seat's names and
    codes as printed, counts, outcomes, reporting and verdict or why it
    held - is in the cache's `officeResults`, and `validate` names every
    held seat (`office-result-held`) and a failed read
    (`office-results-unread`).

65. **A cycle's races are frozen, not re-derived from whoever sits.** A
    Senate seat was "up" because its senator's term ends at the election,
    so the Florida and Ohio special elections' winners, seated in December
    with terms to 2029, would have taken both races - and their results -
    off the site, and January 3 would have taken all of them. The race set
    is frozen once from the 119th Congress (`record --freeze`,
    `data/record_2026.json`, signature pinned in `cycle.RECORD_SIGNATURES`
    so a change is a reviewed code change); its incumbents are bioguide ids
    with every FEC id the source lists (`fecAll`, both chambers) and whether
    they were appointed. The surname table `SENATE_SEATS_UP_2026` is gone.
    The cycle is set by hand in `kyc/cycle.py` and nowhere else; the sitting
    Congress is the snapshot's, and the record phase begins only once it is
    the Congress the cycle elects and was read after noon on January 3.

66. **A departure is decided by id, from a record of it.** January 3 takes
    about a hundred members out of the snapshot at once, and the
    `departed-member` error would have failed every refresh from then on.
    The way out was `overrides.EXCLUDED_MEMBERS`, a list of names (rules 3
    and 17) whose three entries had already left the roster. Now
    `congress --apply` archives a member to `Former_Members.csv` only when
    `legislators-historical` lists their bioguide with a term ended by the
    day the snapshot was read (`legislators.departures`), on the day it
    gives. A term that has ended is not evidence on its own: on January 3
    every House term has, so a current file that dropped someone would
    archive them. Anyone else absent stays in the roster and fails the
    build (rule 16), and a failed download archives nobody. A new term
    rewrites the row's seat and dates (`reseated`) but never its party, and
    the term on a profile is the snapshot's, except Puerto Rico's:
    congress-legislators lists its four-year term one Congress at a time.
    Members are
    deduplicated on bioguide, not seat: a stale district and a newcomer
    seated at that number shared a key, and one vanished. Three days into a
    new Congress, a snapshot of the old one fails every build
    (`snapshot-behind`); the refresh runs daily from January 3 to 14 so
    that takes two missed runs, not one missed Monday. The archived row
    keeps the name block of the record that says they left (`Record Name`,
    from the `legislators-historical` entry, `legislators.former_name_record`),
    and a former member is named from it as a sitting member is named from
    theirs (`display_name`, `aliases`, the roster spelling and
    `SEARCH_ALIASES` still searchable), and from nothing else: the new
    snapshot no longer holds them, and on the first January rehearsal Buddy
    Carter, Burgess Owens, Greg Casar, Jim Moylan and Zach Nunn read "Earl
    Carter", "Clarence Owens", "Gregorio Casar", "James (Jim) Moylan" and
    "Zachary (Zach) Nunn" on their profiles, races, share pages and state
    pages, and the search found none of them by the name they go by. The
    row keeps the entry's article title too (`Record Wikipedia`, its
    `id.wikipedia`; `legislators.former_record` gives both): a sitting
    member's aliases read it, and the first fix, keeping the name block
    alone, lost "Dick Durbin", "Mike Lawler", "Rob Wittman" and five more
    from the search on January 3. A row
    with no block keeps the roster spelling and is a warning
    (`former-name-unrecorded`), never a guess. Once the new Congress sits a
    member who did not run is in the past tense, "Did not run for
    re-election in 2026" and "Left the seat" (an appointee's "Did not run in
    2026"), one table on both sides (`KYC`'s `LEFT`, `share._LEFT`, the
    fixture's `record` rows): on January 10 they read "Leaving seat". A
    former member is in it from the day after Election Day whatever the
    phase (`KYC.pastTense`, `share.past_tense`, the fixture's `former`
    rows): one archived in December - a resignation, an appointee whose
    successor was seated early - would have read "Leaving seat" until
    January 3; a sitting member keeps the campaign's words until then.

67. **Who held a seat is the record's word; who sits now is `seated`.**
    Archived by rule 66, Florida's appointee would have vanished from the
    race she held: her member profile gone, her own filing excluded as an
    incumbent's, "35 Senate seats up" reading 34 - and the refresh failing
    every December day. A record incumbent who has left is a profile with
    the same bioguide id and `formerMember` (from `Former_Members.csv`), so
    every cache keyed on them still finds them; the term ends the day they
    left, and the archived status and committee seats are not shown. Every
    "who represents me" view counts with `record.seated` / `KYC.seated`,
    never `not isCandidate`, or a former member reads as someone's
    senator (rule 27). A race's `incumbentIds` and `incumbent` come from the
    record, and every record race exists whoever points at it. A member
    seated since Election Day for the term a race decided, in a seat they
    did not hold, is its winner (`raceRole`), never an incumbent, never
    "re-elected" - nor is an appointee; anyone else seated there since (a
    special for the rest of the old term, an appointment) is a successor,
    never the 2026 winner: TX-18's special and regular races had different
    winners in 2024. A record incumbent who won another seat keeps the one
    they held (`heldRaceId`), which is what the seats-up counts read.
    A successor whose own filing is in the race ran in it, and is among its
    people as a winner is (`record.seated_since_election`, `KYC.seatedSince`):
    what was read under the filing folded into their profile is theirs, the
    sidebar counts them seated (`winnersSeated`), the Senate view puts them
    in that race's seat and no other, the grid's Senate chip and the map's
    race panel list them among its people (whatever their own seat's flags
    say: a newcomer held no seat on the ballot), "Not seeking re-election"
    never lists them for the seat they ran for, a filing of theirs for
    another seat is one they left, as a winner's is (rule 74), and whether
    they won is their own result's word (`share.won_elsewhere`,
    `KYC.wonElsewhere`), never the record's: the Senate view's "won it in
    2026" waits for it. Kevin Hern won Oklahoma's Senate race and its special election
    for the rest of the old term and was sworn in on 2026-11-30, and Mark
    Tedford took OK-1 the same day: OK-1's race said Hern "ran for" the
    Senate seat he had won and its open-seat note that he was "not seeking
    re-election", Tedford's profile read "Raised No data" for a campaign
    that had raised $2.5 million, and "Seat up in 2026" after that election,
    the grid's Senate chip left Hern out of his own race and "Not seeking
    re-election" listed him, the Senate view counted him as a 34th seat up
    in 2026 beside the race it listed him as running in, the map's panel
    put him under "Seat held by" and not among the people on its ballot,
    the Challengers chip's note counted neither, and every daily refresh
    from December 2 to 6 failed on a test that took a senator seated since
    Election Day to be up in 2028. The January rehearsal's fiction did not
    know them either. Its first refresh with both seated (2026-12-07, #297)
    failed: their filings were members' now and among no race's filers, and
    neither was his seat's record incumbent, so the fiction gave Hern's
    Senate seat to the best-funded filer left, one the primary had
    eliminated, and archived Hern as OK-1's holder who had won nothing, and
    the grid showed the eliminated filer as a senator. A member seated since
    Election Day in the seat of a race the results make them win keeps it
    there (`rehearse_changeover.january`, step 0), and one who lost it
    leaves on January 3, a senator as much as a representative.
    A nominee the record seats for the term their race decided, where the
    results read marked no winner, is "Seated for the new term" ("Seated
    for the 2027–2029 term", credited to Congress's record:
    `KYC.seatedTerm`, `share.seated_term`), never "Awaiting result": the
    January rehearsal of 2026-11-11 printed "Awaiting result" under "Term
    Jan. 3, 2027 - Jan. 3, 2029" for 46 members, and Greg Casar's TX-37 card
    said it beside TX-35's "was re-elected in TX-37". The others on that
    ballot "Was on the November ballot", the title naming whom the record
    seats and crediting it, never "Awaiting result" and never a loss no
    result marked (LA-4 read "Awaiting result" four times under "Seated:
    Mike Johnson"). One reading names who sits (`KYC.seatedIn`,
    `share.seated_in`: in that very seat, on a term begun after Election
    Day) for the race head's "Seated:" badge and the others' words; the
    first head counted anyone whose status read "Seated for", so TX-35's
    fell back to "Awaiting result" over Greg Casar, who sits for TX-37.

68. **A new Congress is the data's word, about everything that changes
    with it.** Rehearsed on a fictional January 4 membership, the site
    would have gone on calling itself the "119th Congress" (typed into the
    templates), listed every re-elected member on their old committees
    (the roster's hand-typed column, and congress-legislators' rosters for
    the two weeks before it publishes the new ones), kept 2026 status notes
    on members past that race, and shown a new senator's House money as
    Senate money (`legislators._fec_ids` fell back to the other chamber's
    ids; Ashley Hinson's Senate filing is missing upstream). So: the
    Congress number is `cycle.snapshot_congress`, printed by the pages from
    `kycBuildMeta.congress` into `[data-congress]`; committee rosters are
    shown only while their members sit (`committees_current`) and the
    curated column only while the 119th does, otherwise
    `committeesPending` says the new rosters are not published yet;
    leadership posts count only when their record began in the sitting
    Congress (`legislators.held_posts`, checked at build time), because
    congress-legislators leaves the old Congress's Speaker and leaders
    open-ended and a re-elected Speaker passes every "seated" test; a
    status note stops at a new term; a member has only their own chamber's
    FEC ids, with any upstream lacks in `overrides.MEMBER_FEC_IDS`, and
    `member-candidacy-id-missing` lists the next one. Tests that describe
    the campaign say so and skip after it; the rehearsal is the scratch
    generator plus `congress --apply --snapshot`, never committed. Their filing is folded in only by the FEC id Congress's
    record lists for them, a curated row's id kept as `otherIds`; without
    that id both profiles stay and `seated-unlinked` says so (rule 25).
    The federal page's line of succession meets the leadership posts' test:
    congress-legislators records a Speaker's and a President pro tempore's role with no end
    date, so on January 3 the 119th Congress's would have stayed second and
    third in line until the file caught up. A role that began before the
    snapshot's Congress did names nobody, and the build says so
    (`federal_build.congressional_officers`, `succession-unnamed`).
    Linking is not folding: a sitting member's filing for the other chamber
    is found by any id Congress's record lists for them (the roster's
    "Garland Barr" never met Andy Barr's Senate filing), and the member's
    profile then says "No House filing" and shows that campaign's totals
    under its own office and FEC id, linked to its profile - never "No
    filing this cycle" for someone who raised millions for another seat.
    The rehearsal reads each step's output in the encoding the step writes
    it in (`rehearse_changeover.step_io`): on Windows under `python -X
    utf8` it read as UTF-8 what its steps wrote in the console's code page,
    the reader died on the first accented name ("can't decode byte 0xf3")
    and the run stopped on `None + str` before any step was judged. A step
    is handed the parent's choice (`PYTHONUTF8`), a byte that will not
    decode is replaced, and Linux and CI read as they did.

69. **An office held is shown where two sources agree on it.** Wikidata's
    "position held" is the only free record of state and local offices,
    and on a first read it put Ben McAdams in the mayoralty of Salt Lake
    City (he was the county's mayor), Steven Horsford in the Nevada
    Assembly (the Senate) and Darin LaHood in the office of U.S. Attorney
    (he was an assistant). `kyc/history.py` shows an office only where the
    person's own article - the item's sitelink, never a search - gives the
    *same office* the same years; the first version compared years alone,
    and a U.S. Senate term "confirmed" Jeanne Shaheen's state senate seat.
    The article's infobox is read block by block: a long career keeps its
    earlier offices in embedded `{{Infobox officeholder|embed=yes}}`
    sections that number their fields afresh, so merged into one they
    paired one block's office with another's years. What disagrees is
    withheld and reported (`history-withheld`), never chosen between.
    Congress comes from congress-legislators alone. A challenger's item is
    the one their election page's article belongs to (rule 33), and the
    offices attach only while the profile still links that article
    (`history-stale`). A record that cannot be read is "No linked record",
    never "none" (rule 19). The review of the first build found more an
    agreement on office and years does not catch, each now refused:
    Wikidata puts the Jefferson County Judge/Executive in Oklahoma, so
    Mitch McConnell's Kentucky office read as Oklahoma's (a place below a
    state is shown only in a state the person is tied to,
    `history-place`); a span across a redistricting kept its first
    district (it names none now); a position's article can be a list
    ("List of governors of Colorado"); "Nebraska Legislature" stood for
    any chamber, so a House abolished in 1937 was "corroborated"; and
    "since 2013" was frozen at the read, so a senator who left on January
    3 would have stayed current. Whether a seat in Congress is current is
    the membership snapshot's to say, by the person's bioguide id, at
    build time (`history-behind`). An office whose first year is after the
    read's is not shown: Wikidata and the article agreeing on "Governor of
    Iowa, 2027-" made Rob Sand's and Phil Weiser's November overlays name
    them governors, a state winner this site does not name (rule 91;
    `history.for_page`'s *read*). The sitting governors are read by the
    Wikidata item the NGA roster's cross-check holds for them
    (`executives.wikidata`, under `gov-<ST>`), with the item's date of
    birth kept for the build to compare with the NGA's; the candidates for
    governor by the article their race's own article links for them
    (`stategov.governor_candidate_articles`, rule 33's check), under the
    overlay's id, as `ballotphotos` records that link whatever route
    pictures them (`statewide_photos.read_articles`, the cache's
    `articles`; `--articles-only` reads them alone): recorded only with a
    Wikipedia photograph, 40 of 173 printed candidates had an article and
    the overlay told the rest the race's article "links none", members of
    Congress among them; read on its own (2026-11-03), 73 have one, 67 are
    matched to no link, 2 are not confirmed as theirs, and the rest, in
    races with no article, read "not recorded here". "Matched to no link"
    is the reader's finding, never the article's: its review found
    Bronson's, Taylor's and Kreiss-Tomkins's articles in Alaska's race
    infobox (`candidateN`), Bextel's under a sub-heading of "Declared", and
    Lombardo's as "Joe Lombardo", none of which the reader matched, so the
    overlay says "this site's reader found no link ... it could match to
    the list's name" (rule 62), and an evidenced
    `STATEWIDE_NAME_FORMS` entry is a name the link may give
    (`statewide_photos.name_forms`). `stategov.attach_history` attaches a record only while
    it is that item's or that article's (`asked`); a moved item or a
    changed link is reported, never shown.

70. **A disclosure belongs to an office, and the report must name its
    filer.** The Office of Government Ethics files people under their
    legal names ("Turner, Eric Scott" is Scott Turner), so `kyc/oge.py`
    attributes a row by the office - OGE's agency and position for it,
    in `oge.OFFICES`, compared without case and past OGE's record number
    ("Director 2") - with the holder's surname as a cross-check; two OGE
    names of that surname on one office are refused (rule 25). The
    holder's other rows in the same agency under the very same OGE name
    are theirs (Todd Blanche's annual report is filed as Deputy Attorney
    General). Only a file OGE serves is linked, never the request form.
    Each report OGE generates names its filer under "Filer's
    Information", and is opened: on the first read Robert F. Kennedy
    Jr.'s transaction report wrote "Kennedy Jr, Robert F" against the
    index's "Kennedy, Robert F", and the check refused his own report
    until a suffix stopped counting as a surname. A report that names
    someone else is not linked; a scan (the President's and the Vice
    President's reports are) concludes nothing (rule 8) and is linked and
    marked "not checked". A holder with no row reads "OGE's index lists
    no report", never "not filed" (rule 19). A report's "Present" is the
    day it was filed, not today's (rule 69's "since 2013"): the page dates
    it, and a post that is the office the person now holds ("Acting
    Attorney General" for the Attorney General) is not "another post".

71. **A map that draws a county the counts say has no government says
    why.** The counties directory and the guide's map read "none" for
    Rhode Island's county governments while its own page drew five
    counties and listed governments in each, with no word on why; New
    York's page read "0 local governments" for the Bronx, Brooklyn,
    Queens and Staten Island, whose governments the Census files under
    Manhattan. 112 county areas have no county government of their own.
    `kyc/county_areas.AREAS` holds each by its Census code, from Appendix
    A of the Census Bureau's 2022 Individual State Descriptions, with the
    government that does its work as the listing names it. The build fails
    on an area with no county government that the table does not explain,
    and on an entry whose area has one, is renamed or gone, or whose
    government the listing does not hold (rule 53). The county page, the
    directory's numbered notes and the guide's map all take their words
    from that one table, and a state's page calls its areas what the
    state does: parishes, boroughs and census areas, planning regions.

72. **One campaign is one person, whatever names it filed under.** Six
    candidates registered twice for one committee under two name forms
    ("Dan" and "Daniel Miressi"); the name-keyed fold never met them, so
    each appeared twice in their race and was counted twice as on the
    ballot. `candidates.registrations` also joins filings whose Form 1
    names the same committee (`committeeOf`, from the campaigns cache)
    when the money is the same to the cent; equal money alone never
    joins anyone. One committee and the very same filed name, letter for
    letter, join whatever the money: Arthur Grahame Purves registered three
    times for PURVES FOR CONGRESS as "PURVES, ARTHUR GRAHAME MR.", one
    registration's totals also counted a second committee, and VA-11 listed
    him as two Republican nominees. Filers off every ballot have no
    committee in the campaigns cache, so a pair like Broden's in FL-1 is an
    evidenced `SAME_PERSON_FILINGS` entry, and `validate` warns on two
    profiles under one name in one race (`same-name-in-race`). A race's
    "filed in total" counts the person once too (`filing_counts` folds the
    same registrations), or VA-11 read 22 filed with Purves three times. A
    results-page name that was ambiguous only between one person's
    registrations is theirs (`results._claim_unmatched`). A second
    registration with no money and no committee joins nothing automatically
    (equal money alone never joins anyone, and it has no committee), so on
    results night 2026-11-04 KY-4 read "Jeremy Ryan Todd (Libertarian): Lost
    the November election" beside "Also on the November ballot ... with no FEC
    filing over $5,000 and so no profile here: Jeremy Todd (Libertarian)": the
    page's one name fitted both ids, and the $0 one was named from the page.
    There is no new automatic test: each such pair - the very same filed name,
    party and seat, one holding a campaign's money - is an evidenced
    `SAME_PERSON_FILINGS` entry, and `validate` warns on the next
    (`second-registration`: a name a race lists with no profile whose filing
    is letter for letter a profile's filed name there).

73. **A count is one formula, wherever it is shown.** The sidebar read
    587 challengers on the ballot, a state's strip 16 over race headers
    summing 58: the headers counted the people the results name with no
    profile, the rest did not. Every "on the ballot" figure is now the
    races' own sum (`summary.by_state`), and a figure that reads as what
    it is not carries its note from one table (`government_maps.COUNT_NOTES`).
    Say what a second source checks: "checked against NCSL" was read as
    covering the seat counts, when only control was compared. A race's
    people include its holder: the map's first race-first panel listed
    only filers under "Still in the race", so 25 renominated senators -
    Susan Collins, Jon Ossoff - were missing from the list and its count,
    and named only under "Seat held by", below the markets. Whether a
    race's people are candidates or challengers is one field
    (`races.noHolder`: an open seat, or no record incumbent), which the
    head, the strip, the sidebar and the share pages read: FL-20, vacant
    at the election, read "3 candidates" in its head while the summary
    counted them as challengers. Once the new Congress sits, the winners it
    seated are members, not filings, and the Challengers chip's note counts
    them apart (`election.winnersSeated`), or its terms summed to 476 under
    the sidebar's 602; so is a special election's winner seated in December
    ("now sit in Congress", 602 under 603 before). How many members of a
    redrawn state ran under a new number is the data's
    (`pages.district_moves`): Utah's hand-typed "Every member ran" stood
    over Burgess Owens, who withdrew.

74. **A status word must describe the race it badges, and what that race
    decided.** California's and Washington's top two and Alaska's top
    four advance whatever the party (`election_law.all_party_primary`), so
    no one there "won the primary" or was "renominated". A member running
    under a new district number is not leaving (`renumbered`, and the
    seat they hold says `holderMoved`); one who ran there and lost is.
    A race-mate's status is about the race it came from: Kevin Kiley was
    "On the ballot" in CA-3, which he holds and is not running for. A filer
    the results do not name after the primary is `ballotUnknown`, never
    "the primary has not been held yet", and is not counted as on it.
    Once the new Congress sits a filter speaks of what was: the grid's
    "Not seeking re-election" is "Not on the ballot for their seat", former
    members only and never hidden as out of the race, and "2026 Senate
    races" takes each race's seated winner (`raceRole`), newcomer or House
    member who moved; on the January rehearsal of 2026-11-11 the first
    listed six senators who had just won under "not running again for the
    seat they hold" and the second left out 17 of the 35 winners
    (`recordChipWords`, one table for a chip's label, hover and results
    line). The words are true of everyone listed: "Did not run for
    re-election" stood over fourteen cards reading "Lost primary".
    A member's run for another seat is one badge, its result inside it: on
    November 13, 2026 Andy Barr's card and the map's row for KY-6 read
    "Elected to Senate KY" beside a bare "Elected", under "House • KY-6", as
    though he had won the seat he holds - and every House member who ran
    for the Senate read so ("Ran for Senate IA" beside "Lost in November",
    "Ran for Senate IL" beside "Lost primary"), and in January a former
    member's "Former member" beside "Lost in November". The card says
    "Elected to Senate KY", "Ran for Senate IA · Lost in November",
    "Running for Senate KY · On the ballot" (`KYC.cards.statusBadge`; the
    map's row "Ran for Senate · Lost"), as the dialog's race rows already
    did; its hover is the run's sentence (`KYC.contestLine`) followed by
    the result's own title, which names its source where the status table's
    does ("per Wikipedia's results page"). One badge is true wherever the card
    is drawn, in the race run for as under the seat held. The first fix
    took the result off the card's face (a runoff ahead with it) and its
    source out of the hover, and kept the bare status only on a card drawn
    in the race run for, which three district-page lists never said they
    were; its review found all three. A member running again under a new
    number is running for re-election and keeps the result beside the seat
    ("Re-elected in CA-40 (redrawn)", "Elected"). `testOtherSeatWords` asks
    it of everyone with a `contestLabel` and of a made-up member in ten
    statuses (Louisiana's list, a primary runoff and a general runoff among
    them) and with a ballot line, sitting or former, renumbered or not, on
    each clock the data reaches; a second reader drew the December rounds
    and the all-party "Advanced" by hand.

75. **Write a place's own words.** A territory or D.C. is never "the
    state"; a legislature carries the name its constitution gives it
    (General Assembly, General Court); a judge's name is shown without the
    directory's brackets. A section's name comes from one helper shared by
    its heading and its jump chip, and a page has one name in the
    navigation, its title and the links to it. The tag beside the site's
    name is the section's (`pages.brand_sub`, from the navigation's labels):
    "U.S. Congress" stood over 219 pages about counties, courts and the
    guide, and only a page that loads the build's figures names the Congress.
    The Virgin Islands are "U.S. Virgin Islands" wherever a page names them,
    "the U.S. Virgin Islands" in a sentence (the owner's decision of
    2026-11-13): the title, navigation and links said "Virgin Islands" while
    the sentences said the other. One table gives the name a page shows
    (`normalize.DISPLAY_NAMES`, through `pages.state_name`), and another
    function the name sources write (`pages.short_name`), for matching a
    place in their text, building their addresses and naming another body
    as it names itself ("District Court of the Virgin Islands"); a place in
    a sentence is `KYC.placeWords`' on the page, the one table, of which
    three modules kept copies. And a sentence takes the place as a sentence
    names it, wherever the words are built: read on the branch's own built
    pages, every territory's governor's share page said "Open their record
    on Northern Mariana Islands’s page", the races' heading "2026 races for
    Congress in District of Columbia", the guide's map "also hears appeals
    from New Jersey, Pennsylvania and Virgin Islands", and some thirty of the
    page code's sentences (the search's answers, the grid's filter line, a
    card's hover) put the page's name after "in", "for" or "about" and "’s"
    after "Islands". The words are `pages.sentence_place` and
    `KYC.placeWords` (`placeStart` where they open a sentence), and a
    possessive is `pages._possessive` or `KYC.possessive`, which take the
    sentence's own apostrophe and give "Islands" no second s. A title a
    source gives in quotation marks is the source's. Its second read found
    the sweep unfinished and unheld: five of the search's answers, a race's
    loading line, a link's title, a map's hover and three of the lookup's
    sentences still said "Islands’s" or the bare name ("The federal court of
    appeals for U.S. Virgin Islands", "District of Columbia has no district
    of that name"); thirteen more could go back with every check passing,
    since the suite asked nine queries and read no title or label; and two
    more copies of the article's table and two of the possessive's rule
    stood beside the ones named here. There is one of each now
    (`voting_dates.PLACES` through `sentence_place`, `PLACE_WORDS` in
    kyc.js), and the checks ask every such place of the data, in every
    answer, hover and label (`testPlaceSentences`). "The state legislature’s
    chamber" is said only where this site holds the legislature. A word
    typed in the search is matched against the name sources write
    (`KYC.matchName`): in a profile's text the page's "U.S." folds to the
    words "u" and "s", and put every Virgin Islands profile in the first
    tier for "U.S. House" (rule 5). The page's name typed among other words
    is read as that name, in the grid and the Governors view alike
    (`KYC.matchWords`): left as typed, "U.S. Virgin Islands democrat" found
    two of the territory's four Democrats, by a "u" and an "s" elsewhere in
    their words, and "U.S. Virgin Islands governor" no governor (found in
    the fix's own check, before it merged). And a reader of sources never asks for
    the page's name: each of the six call sites could go back to it with
    both suites passing (`TestSourcesAreReadByTheNameSourcesWrite`). Where a city's name join
    cannot work, a place is joined to a government only through the
    listing's own id (`overrides.PLACE_GOVERNMENTS`, with its evidence) or
    the government `county_areas` names, never to a town it replaced.
    One body has one name wherever this site names it: the Virgin Islands'
    election office was the "Election System of the Virgin Islands" under
    its voting links (`voting.TERRITORY_SOURCES`) and the "Elections System
    of the Virgin Islands" over its ballot questions and its candidates,
    on one page. The office writes "Elections" ("may register in person at
    the Elections System offices", quoted in `data/voting_dates.json`), and
    `TestOneNameForAnElectionOffice` holds every territory's name under its
    voting links to the records' `by`. What the search says of a territory
    or the District is under rule 97.

76. **A page and the code it runs are one version.** GitHub Pages serves
    every file for ten minutes, and a reload refetches the page but keeps
    scripts still in cache: minutes after a deploy, the new index.html ran
    the previous kyc-directory.js, which threw looking for the sort's old
    `<select>`, so the new sort menu did nothing and the grid sat on
    "Loading profiles..." until a chip was clicked. Every local script and
    stylesheet URL carries `?v=` and its file's content hash
    (`kyc/assets.py`, line endings folded): generated pages are stamped as
    they render, the build restamps the templates, and `verify` fails on a
    stale stamp. The data files the code reads are stamped too, by their
    content signature (so a rebuild of the same data restamps nothing,
    rule 18) - all but `data/odds.js`, which the odds job may change alone
    (rule 41). And no one part of a page's start may stop the rest: the
    grid's start-up runs each step and its first draw on their own, draws
    what it can, and says on the page that something failed.

77. **Once a state certifies its November candidates, its list is the
    ballot.** A results page says who won a primary, not who is printed in
    November. Audited on 2026-10-17, Alaska's at-large seat showed two
    people on the ballot over a certified four, and called the two it left
    out "withdrawn": four other top-four finishers had withdrawn and
    promoted them. Alaska's certified Daniel J. Sullivan Jr. read "Not on
    the 2026 primary ballot", thirteen qualified Florida candidates and
    every Colorado minor-party and unaffiliated candidate were missing, and
    American Samoa, which holds no primary, read "0 challengers on the
    ballot" over six certified names. `kyc/certified.py` reads each list a
    script can (Alaska, Florida, Colorado, American Samoa, Texas); a PDF
    list is transcribed in `overrides.CERTIFIED_BALLOTS` with its document
    and the day it was read. A party's list of its own nominees is not a
    ballot: the state may refuse them. `results.certify_race` lays a list
    over the page: whom it prints is on the ballot whatever the page said
    ("On the November ballot", never "Renominated": a list is not a
    primary); where it is the whole ballot, a filer it does not name is not
    on it, unless a name it prints, or names unprinted (a write-in,
    Florida's unopposed), that matched no filing may be theirs. Names are
    matched as a results page's are (rule 62), with an apostrophe inside a
    surname kept ("D'Arrigo") and a surname written with a space or a
    hyphen one spelling ("Kim Varet", "Kim-Varet"), or one person's two
    spellings on a page fit one filing twice and it reads "ambiguous" -
    as New Jersey's "Natalie Rivera" and "Natalie Lynn Rivera" did, under
    two headings' Withdrawn lists that the parser had gathered into one
    "table" (it splits them back now). The name shown is chosen by its
    source: an exact or evidenced match, a list's name for anyone it holds,
    printed or not (Florida's "Yen Bailey" lost the primary; never a name
    in capitals), and a page's only for a hyphen or a short form of the
    filed first name. A person's article is the one a piped link names
    over a bare link's redirect (NM-3's "Martin R. Zamora"). And a county
    convention awards a ballot line, not a nomination: losing one never
    outranks a Withdrawn list - six New Jersey filers who withdrew before
    the primary read "Lost the primary". When the matcher began
    settling names that used to be claimed, the Florida Senate nominee lost
    "Gillespie" to the FEC's misspelling, and a page's "Matthew" replaced a
    campaign's "Matt". A list's name keeps what it prints: Florida's
    "Arias, V. Michael" has a first initial, not a suffix ("Michael Arias
    V." was shown), and a suffix is no surname to the look-alike check of
    rule 25, which lost Alaska's two Sullivans when one became "Daniel J.
    Sullivan Jr.". A certified write-in is not printed, and is not read
    as on the ballot or as left off it. Rule 64's limits hold: only the
    name, party, office and what the list says of the person are kept, and
    a failed read keeps the
    last list. Short of a list, a minor-party or unaffiliated filer missing
    from a page's November table is "ballot status not known", never off
    the ballot: those tables are copied from the major parties' primaries.
    And a primary winner missing from the November table beside a name a
    letter from theirs ("Gegen", "Gegan") is undecided, never "withdrawn";
    a seat whose primary was not its state's (Alabama's four August
    districts) carries its own date in `overrides.SEAT_PRIMARY_DATES`. Nor is
    a primary winner "withdrawn" beside a name on their party's November line
    that no filing and no state's list holds and no Withdrawn list or
    sentence of the page explains: the row is theirs, or on a major party's
    line its name is refused, and on a minor party's it is a warning (rule
    63, `results.november_row_names`). And a write-in a page's November table
    lists is read as a certified one is: North Carolina's 2nd listed
    "Brian McGinnis (Write-in)" with no count, and he read "Lost the November
    election"; Florida's 6th's stood "Also on the November ballot". A row
    the table calls a write-in, in the candidate's cell or as its line, gives
    its person no status unless the table marks them the winner
    (`results._names_nobody`); its count stays in the table.

78. **A public body's website is checked before it is linked, and a
    move is kept only where the new page names the body.** The county
    pages linked the 39,452 websites in the Census's 2022 listing
    unchecked: Clinton, Connecticut's opened a slot-machine demo,
    Vermilion Parish's SBOBET88, Bismarck's a parked page, Switzerland
    County's a GoDaddy for-sale page - under each government's name.
    `localgov --check-sites` (`kyc/localsites.py`) opens every address,
    one request at a time per host and redirects followed by hand with
    cookies (a `window.location = "/lander"` page is parking, rule 39),
    and writes `data/local_sites.json` with the day and the evidence. The
    build withdraws gambling, parked, for-sale and expired pages, a page
    gone twice (404, 410), a host NXDOMAIN or without an address here and
    at both dns.google and Cloudflare (rule 35), and a cross-host redirect
    to a page whose title and address carry no word of the body's name, or
    to a business's page (a chamber of commerce, an estate agent, a funeral
    home); the line says why and when,
    and every other link says it is the Census's 2022 address and when it
    was checked. A 403, 429, 5xx, timeout, sign-in or bot wall, a server's
    placeholder page and a SERVFAIL (a lame delegation) conclude nothing
    (rule 8). "Names the body" is its distinctive words *and* a word for
    its kind in the title ("Pettisville Schools"), its whole name as a
    phrase, or a `.gov` host: the first full run withdrew 115 moves as
    "elsewhere", most of them school districts and authorities on new
    domains, because it asked a title for the listing's full name - and
    for the listing's abbreviations ("Ind", "Sch") as if they were words of
    it. A place's name alone is not enough: Alma's address opens its
    chamber of commerce, Haverhill's an estate agent's listings. The
    second run went too far the other way: the page said "now leads to a
    site that does not name it" of Las Virgenes Municipal Water District's
    own lvmwd.gov, because the listing misspells it "Muncipal", and of the
    Bartlett Fire District, the DesPlaines Valley mosquito district and
    the Hoosic Valley schools. A word one slip from the listing's spelling,
    or two words run together, now count; a page that names any part of
    the body is not confirmed (`unread`), never claimed not to be it. And
    48
    checks at once dropped about 4,700 lookups at this machine's resolver
    that dns.google answered: a local failure is looked up again before
    it is believed. Gambling seen plainly (a title, a redirect target,
    a page full of it) is never cleared by a later run; one match in a
    page's text is withdrawn and waits for a person, because "Schedule your
    slot online" on the Keansburg schools' blood-drive notice and "Secure
    your 15-minute slot online" on the Landfill of North Iowa's were
    shipped as gambling sites, for good. A person's finding goes in
    `overrides.BLOCKED_LOCAL_HOSTS`, with the day and what was seen; a
    lapsed domain's own host serving someone else's site is "unrelated",
    a kind only a look gives, since the check reads the domain's own words
    as the body's: the Town of Roseland, Indiana's `www.roselandgov.org` was
    "ok" on 2026-11-14 over "Roselandgov - All About Everything", a blog of
    film and national news (read that day by this project's reader, an
    agent). A bot check is no finding (`townofwashingtonpark.com`'s "Bot
    Verification", rule 8). A look that concludes nothing never
    undoes a withdrawal (`merge`). Domains keep lapsing (rule 39): the
    weekly refresh looks at 6,000 addresses a run, oldest first, inside a
    time budget that ends the run cleanly well before its step's limit
    (`--max-minutes`): killed at the limit, its threads saved the cache
    after the next step had read it, and verify failed the refresh of
    2026-10-19. Every time-limited step of the refresh runs Python as the
    step's own process (`exec`), so ending the step ends the read: the
    statewide photographs' read did the same thing on 2026-11-09 (rule
    91). The build warns about any address not looked at in 60 days. As of 2026-10-18, 7,366
    of 39,447 governments' links are withdrawn: 5,090 dead, 1,179 gone,
    351 for sale, 255 gambling, 254 parked, 208 elsewhere, 20 expired and
    9 a business's; 5,269 could not be confirmed and stay linked, marked
    so. Where a redirect ended is its host and path, never its query: a
    sign-in page's, a bot wall's or a forwarder's query names the address
    the visitor came from (Google's "continue=", Radware's), and read as
    the address it made 41 listed websites "ok" over the page they ended on:
    30 deleted or private Google Sites at Google's sign-in, Geisinger's at
    Radware's validate.perfdrive.com, and others, each looked at again on
    2026-11-14.
    A redirect to a bot wall's host (`agent.WALL_HOSTS`) concludes nothing
    whatever it answers, and the cache keeps no query of any address a
    redirect ended at (`localsites.off_site`): Radware writes the reader's
    own IP address, base64-encoded, into its query ("ssr=", cut off by the
    cache's 300 characters in the one such address committed), and a
    "Bot Verification" page on a lapsed town domain (recaptcha.cloud) wrote
    it plain ("ip="): the first full run, from the owner's machine on
    2026-10-17, committed that address, and it stood in the public cache
    until 2026-11-14. Its history is the owner's to decide; no cache a
    reader writes may hold an address in a query, or a parameter made to
    carry one (`test_no_committed_cache_carries_a_readers_address`).

79. **A mark about an office sits on the office, and "not running" is a
    source's word.** "On the Nov 3, 2026 ballot" sat under Brian Kemp,
    Gavin Newsom, Tim Walz and every officer whose office is elected, in the
    style the race badges use for people; it read as a fact about each, and
    none of them is on that ballot. The mark says "This office is on the
    Nov 3, 2026 ballot" and sits on the office's label line, never in the
    holder's block; its hover gives the term, and after the election "On the
    Nov 3, 2026 ballot", never "Last elected" (this site reads no state's
    result, and Guam's, the Virgin Islands' and Georgia's runoffs decide
    some). Who is not running is said only where a cited source
    says so: the election office's list of candidates for that office
    (rule 91), with the constitution's term limit (`ballot2026.OPEN_SEATS`,
    read with the NGA's count of the governor's terms) as the reason beside
    it - never news, and never a term limit for anyone else, since a
    term-limited officer may be on the ballot for another office. `stategov`
    withholds an entry whose holder has changed. Any other office on the
    ballot says by name that this was not checked (`holderStatus`
    "unchecked"): silence beside Georgia's governor, with "Open seat" beside
    Alaska's, read as "Brian Kemp is running" (rule 19).
    A voting link is credited to its own source, link by link - "the first
    four from NASS" credited NASS with eleven curated sample-ballot pages -
    and "each link opened" is said only of links found live. A link a person
    opened by hand where the weekly check could not
    (`overrides.VOTING_LINKS_BY_HAND`) counts as opened on its own day, for
    `voting.BY_HAND_DAYS` on the reader's calendar, and is never folded into
    "each link opened" on the check's day (Rhode Island's four lookups read
    so), and one whose portal asks
    for proof of being a person says so, never "could not be confirmed".
    A link a person finds broken is replaced, a curated page's as NASS's,
    by an evidenced `overrides.VOTING_LINKS` entry naming the address it
    replaces: Oklahoma's results answered readers "403 - Forbidden" and
    New Hampshire's "Forbidden" (2026-10-26). A page that did not load in
    a person's browser either (Alabama's results) is not recorded as
    opened (rule 8). The replacement is a page the office's site links,
    not where an old address redirects: Oklahoma's first one was, while the
    page said "as its site links it". Those words stand only for an address
    the record shows the site linking (`voting.site_linked`, `_siteLinked`).
    A next election year is a statute's or the state's record's
    (`ballot2026.NEXT`), never a term length's: Virginia's governor was
    elected in 2025 and is next elected in 2029, its legislature in 2027.
    And a term the table states is a source's that says it: South Dakota's
    "all (2-year terms)" and "4-year term; last elected 2022" cited the
    Secretary of State's candidate list, which names neither, and the
    legislature panel said "Members serve 2-year terms, as the state's
    record says" beside it. The term is the provision's that says it
    (`ballot2026.TERMS`: S.D. Const. art. III, s. 6 and art. IV, ss. 2 and
    7; Vermont's governor, lieutenant governor and chambers, Vt. Const.
    ch. II, ss. 46 and 49, and its attorney general, 3 V.S.A. s. 151),
    named on the ballot marks, every office's and chamber's through one
    helper (`citeTerm` in kyc-stategov.js: the chambers' marks hovered "all
    (2-year terms)" uncited beside offices that named the constitution),
    on the legislature panel's term line, and on the governor overlay's
    and the governor share pages' "Term" line, which said "Term 4 years"
    beside a mark naming the constitution: "Term 4 years (if elected; S.D.
    Const. art. IV, s. 2)", "Term 4 years (S.D. Const. art. IV, s. 2)"
    from the day after Election Day, linked, the marks and the term lines
    in one form (`withTermCite` in kyc-stategov.js, `with_term_cite` in
    ballot2026.py, held together by the governors' words table on each of
    its three clocks, January's too), and nothing more where an entry
    cites none. The overlay's line is drawn and its link read on both
    sides of Election Day, and the link goes in by a function: a string
    replacement reads "$&" and "$'" as patterns, so an address holding one
    was drawn with the provision spliced into its href while the share
    page linked it whole (its review). Vermont's
    secretary of state has none: the constitution elects the secretary
    "biennially" (ch. II, s. 43), which is how often and not how long, and
    no statute read gives a term. A source read and found to name no term
    (`NO_TERM_STATED`) holds every entry citing it to such a provision and
    to no last-elected year (read 2026-11-14), and a provision counts only
    where its words give a term of office's length ("for a term of four
    years"), never how often the office is elected ("every four years
    thereafter").
    The same goes for a market: a party-only market over a ballot of two
    Democrats, or last prices that add up to 128%, is quoted with a note
    saying what it cannot tell, read page-side so `data/odds.js` stays the
    cache's (rule 41).

82. **Who sits on a court is two sources' word, said side by side, and what
    has not happened is in the future tense.** The 2026-10-17 audit found
    the Eastern District of Tennessee counting Judge Varlan active - the
    FJC's directory had not recorded the senior status uscourts.gov's
    vacancy list dated 2026-10-05 - so five active judges and a vacancy
    filled a five-seat court. A judge the courts' list has on senior status
    by a date on or before its own as-of date is counted senior, and the row,
    the dialog and the hub say which source says what
    (`vacancies.listed_senior`); neither is picked silently. The announced
    list is the future: "Will take senior status", "Nominated to the Fifth
    Circuit" - never "Took senior status" or "Appointed to another court"
    for three district judges who were only nominees. A confirmed judge
    with no commission is listed apart and counted nowhere on that court;
    one confirmed from another court they still sit on is that court's
    judge until the new commission (Anna St. John, confirmed to the Fifth
    Circuit from the Eastern District of Louisiana in November 2026: a
    check that asked for her name nowhere in the judges' search held every
    refresh from 2026-11-18 to 24). A judge's
    portrait and article come only through the FJC's own canonical slug
    for their `nid` and the Wikidata item carrying it (P2736), the item's
    label and the article's title checked for the surname and its year of
    birth for the directory's (`kyc/judge_links.py`); never a name search.
    An id is not proof on its own: Wikidata carried Judge Robert H.
    Whaley's FJC id on the basketball player Robert Whaley, born 1982, and
    the surname check passed his photograph and article; fourteen more
    items' years disagreed with the directory's on the first full read.
    What disagrees, or cannot be checked, gives nothing; a size Commons
    did not answer for keeps the last portrait read of the same file
    (rule 8). 482 of 1,463 judges had no portrait on 2026-10-19, and the
    research found why. The FJC writes an accented judge's slug
    percent-encoded (`p%C3%A9rez-myrna`), and the reader took only plain
    letters, so ten judges' pages were "unread" on every run. A judge no
    item carries is found by the one article whose `{{FJC Bio}}` names
    their nid, a search on the id; the dialog then says the links came
    that way (`linkVia`), not through an item carrying the id, and a
    search that fails keeps the judge's last entry (rule 8). An item with
    no year of birth is checked by its article's year, and the two must
    agree where both give one. Where the item has no single portrait,
    only these routes take one:
    - two images: the one the item's own article shows;
    - a wide hearing still: a Commons crop `{{Extracted from}}` that file
      and depicting the item alone (P180); Don Willett's depicts a
      microphone and shows a rally's banner;
    - no image: the article's infobox image, if its lead image is the
      same file; an article with no lead image gives nothing.
    A licence doubt is one test for every portrait: Commons' tag stands
    unless the file points to an author who is neither its uploader nor
    a government office (a studio's code, a university's credit, a
    private site's photograph guessed official) or names no author. The
    first list withheld two D.C. court photographs while 491 court
    photographs under the same tag were shown. What fails waits in
    `overrides.PORTRAIT_LICENCE_DOUBTS` for a person, and a portrait kept
    from an earlier read is asked of it again. A judge is not refused for
    the people behind them: of the Senate Judiciary hearing stills, some
    40% of the item route's portraits, the owner said "keep" on
    2026-10-25, the judge plainly the subject, so a `NOT_A_PORTRAIT` entry
    whose only finding is other people in the frame (`OTHERS_IN_FRAME`,
    `photos.applies`) withholds no judge's portrait - a state justice's
    from the court's roster (rule 57) included - and the 50 refused that
    morning are shown again; one finding another subject, no likeness or
    a drawing still withholds it. A photograph
    is shown only at Wikimedia's own sizes up to the 250px a page draws,
    its largest weighed and within 300 KB and 1,200px. A file offered
    only over that is left out and counted (`judge-portraits-oversized`),
    never resized or copied here. Each portrait records its route, the
    evidence naming the judge, the day read and its weight, and the
    build fails one without them. A judge's financial disclosures are
    linked the same way (`kyc/judge_disclosures.py`, FEDERAL-05): the
    CourtListener record carrying the FJC's judge id (`jid`), from its
    public bulk files (its API needs an account), refused where its surname
    or year of birth disagrees with the directory's (Chatigny's 1952, Owen
    for Richman), or, with no year to compare, its first given name. A
    judge's link says the years it holds, since most end in 2020. Where the
    joined record holds none, the dialog says exactly that of the record
    carrying the FJC id and links it, never "CourtListener lists no reports
    for this judge": its review found Judge Graber's fifteen reports, and
    Judge Willett's three, filed under duplicate records carrying no FJC id,
    which are never joined by name. And where the directory lists a court's
    chief on senior status too, the court's own site's word is read by a
    recipe (`kyc/court_chiefs.py`, FEDERAL-17: one chief at most, one named
    in two headings being one, a judge the directory lists there by surname
    and given name, dated, warned stale; a page in a shape the recipe does
    not know keeps the last read, as does a bot wall's page, rule 103's
    `agent.walled`; both readers send `agent.USER_AGENT`) and shown beside
    the directory's record,
    attributed, never in its place - on the hub, the court's page and the
    judge's own dialog. A justice's portrait is the Court's
    official one as Commons holds it, credited to its photographer
    (`overrides.JUSTICE_PORTRAITS`, the owner's decision of 2026-10-20):
    the Court's photographs page asks for approval before publication, and
    the site loaded all nine from supremecourt.gov. The table names the
    file and the author it was checked against, since a Wikidata item's
    image need not be the Court's: Sotomayor's is a 2009 White House
    photograph and Kagan's a CC BY-SA upload, so the table names the
    public-domain copy of each one's official portrait (read 2026-10-25).
    Commons holds the Court's official portraits, not always the ones the
    Court shows now: Roberts's is of 2005, Alito's 2006, Thomas's 2007,
    Sotomayor's 2009 (the Court shows one of 2025) and Kagan's 2010. The
    Court's own stands for a justice the table does not name, and for one
    whose named file the read did not take as recorded - another author,
    an unread size, weight or credit, a licence doubt
    (`justice-portrait-unread`) - and the page then says this site's read
    did not confirm it (`portraitUnconfirmed`), never that Commons does
    not hold it. A credit drops a link whose words name no one ("source"),
    never a link to a user's page: Sotomayor's read "Steve Petteway
    source". A file Commons credits to anyone else is not the Court's. A
    vacancy's judge is found on its court by surname *and* first given name (`vacancies.judge_of`): two of the list's departing
    judges are not in the directory, and a surname alone would have moved
    a colleague of that name to senior status. The
    territorial courts'
    judges, whom the directory does not hold, come from each court's own
    site through a recipe that refuses more names than seats or two chiefs
    (`kyc/territorial_courts.py`, rule 57). And a count of judges by
    appointing President is a count of Presidents, in `--cat-*` colours,
    never a party's.
    A court the directory does not hold has no count of the directory's to
    give: its record carries `active: 0`, which says the directory was not
    the place to look, never that nobody sits (rule 19). The search printed
    it - "District Court of the Virgin Islands — 0 active judges", over a
    court whose own page lists two, and the same of Guam's and the Northern
    Mariana Islands'. The search's row and the federal page's table say one
    sentence from one helper (`KYC.unlistedJudges`, rule 12): "2 of 2
    Article IV judgeships filled, by the court’s list", or "Article IV
    judges: not in the directory" where no list of the court's own was
    read; no other page prints a count for such a court.

84. **A date a reader acts on is the office's own, and is said passed on
    the reader's day.** Seventeen days before the election every state page
    offered "Register to vote" - Georgia's twelve days after its deadline -
    and gave no early-voting or mail-ballot date, because typing dates in
    was refused as drift. Each jurisdiction's dates are now a hand-edited
    cache, `data/voting_dates.json`, read from the election office's own
    pages, calendars and statutes and re-opened by a second reader. Every
    value the page shows carries its page's address and words
    (`voting_dates.SHOWN`; a time of day may stand on its date's source,
    but "postmarked" or "received" only on a quote that says it), on the
    jurisdiction's own domains (`JURISDICTION_DOMAINS`) or an evidenced
    entry in `OFFICIAL_ELSEWHERE`: being on .gov is not enough, since
    another state's office, a county and a federal guide all are. A
    compiled table is refused wherever it appears (rule 50), vote.gov,
    fvap.gov and usa.gov included, and vote.gov's deadlines page is not
    shown beside the state's own dates (rule 53). Where a reader can
    register and vote at once, a deadline before Election Day is the
    regular one, never "the last day" or "open until": the first page told
    Illinois readers on October 18 that it was the last day to register,
    with grace-period registration open to November 3. Where the record
    does not say whether there is same-day registration, the page gives
    the deadline and claims nothing more. Where same-day registration
    happens is the office's words, quoted and checked against a cited
    quote; the researchers' summary had been shown. A date the office
    gives as a rule ("15 days before the election", Guam's runoff on "the
    fourteenth day" after it) is that rule counted on the calendar, and the
    page says so; a counted date that lands where the office cannot act
    (D.C.'s in-person deadline, a Sunday) is not shown. A December date the
    results reader also holds must be the same date in both. The pipeline
    writes the words; the page only decides, on the reader's own calendar
    day, which have passed: "Register to vote" then says when it closed,
    and from the day after the election only a ballot still arriving and a
    runoff stay, the runoff in the past tense once gone (rule 63). A null
    is a gap and says nothing; a researcher's note is never shown. A
    runoff says what it decides (`RUNOFF_WORDS`): Arkansas's December 1 is
    not a runoff for Congress. A runoff counted from a certification no one
    can date ahead (the Northern Mariana Islands', fourteen days after its
    Commission certifies, 1 CMC 6509) stays null until the office
    publishes its date: the Commission's runoff calendar gave November 20
    (read 2026-11-11). Its words name the offices 1 CMC 6509 holds a
    majority runoff for (6524(b) adds a tie in any office), never which
    race went to one or who is in it, which no Commission
    page says (rule 91). A window held only in an office's regular hours
    (Arkansas's December 1 runoff, "during your county clerk’s regular
    office hours") quotes those words and is "Under way, during those
    hours", never "Under way" alone, and a day it is not held names no day
    it resumes (`hours`), since the next day not excluded may be one a
    clerk's office keeps no hours on: the page would have called it "Under
    way" on every day from November 24 to 30. That is on Thanksgiving; on
    Saturday, November 28, which the State Board of Election Commissioners'
    2026 Election Coordinator Manual closes ("Runoff & Special Election
    early hours are County Clerk office working hours, no Saturday", in its
    calendar, and of "minor elections (such as school, runoffs, and special
    elections)", "County Clerk regular office hours, which in most cases
    will be 8 a.m. to 4:30 p.m. Tuesday through Friday and Monday before
    Election Day and, no Saturday hours"); and on Sunday, November 29, which
    no official words close, so it stays "Under way, during those hours". A
    weekday after "no" ("no Saturday", "no Saturday hours") closes that
    weekday as a class, as "Excluding Sundays" does (`CLOSED_CLASS`), and
    every such day of the window must be listed. A run of them closes each
    one it names, in every form ("no Saturday or Sunday voting", "Excluding
    Saturdays and Sundays", "Saturdays and Sundays excepted"): read one
    weekday at a time, each form closed only the first, and a window quoting
    one would have needed no Sunday listed. The words between a run and what
    closes it never cross a comma, or Tennessee's "open Saturdays in the
    period, closed on holidays" closed its Saturdays. A state holiday is closed
    only by two of the offices' own quotes together, one closing state
    holidays and one naming the day one (`closes_as_holiday`: the Board's
    CBEC Procedures Manual and Act 92 of 2023, and the Secretary of State's
    calendar's starred "November 26, 2026 – Thursday*"), never from a general
    calendar. The block's own days are in words, as every sentence's is
    (rule 96): "read on Oct. 17, 2026", "Each link opened Nov. 13, 2026",
    "opened by hand Oct. 26, 2026" and an archived page's "(archived Sept.
    29, 2026)" stood as ISO days beside the profiles' words, and a check
    draws every place's block and refuses one. The cycle's dates are reread each cycle, and `check` refuses a
    date outside it.

85. **A ZIP code is not a place, and a location is placed on lines fine
    enough to place it.** "Who represents me" had no answer outside a
    district page's GPS button, and that button read the 1:5,000,000 maps
    the page draws with a 3 km margin: in Manhattan none of 25 points got
    one district, a 30 m fix in Brooklyn was told it was "approximate (to
    within about 0 km)", and in Athens, Ohio the old map's card showed OH-2
    and David Taylor, not OH-12 and the reader's own member, because one
    list of numbers picked both maps. Now `kyc-findrep.js` answers a ZIP code
    or a location at every level from `data/lookup/<st>.js` and the
    legislature file, on the device, and the district page places a point on
    the same lines: the Census Bureau's 1:500,000 boundaries and each
    redrawn state's own plan, near a line within 400 m plus the browser's
    stated accuracy, each map's own district in the address (`d=`, `was=`).
    The state legislature's districts are not on those lines but on the
    legislature page's, simplified at 120-300 m and rounded to 0.1 map unit,
    so a reader 500 m from a Texas house line was named one legislator with
    no caveat: each legislature file says how far its lines may stray
    (`lineErrorKm`, `legislature.line_error_km`, from the tool's own
    `statelegs.map_tolerance_m`), the margin there is wider by it, and the
    answer gives both margins. The panel is on pages without people files
    too, where it read "OH Senate" and sent "How to vote" to a `#voting`
    the page did not have, which its router read as clearing the reader's
    selection: a state's name, district map and own lookup come from the
    lookup index (`lookup.place_info`), and `#voting` is used only where
    the page holds that block. A note names the kind of line that is near
    (a district line, a county line, the state line or the shore); a ZIP
    code across a state line says so first; and a file that failed to load
    is never answered with a neighbour's edge. A place is in its own words
    there too (rule 75): "the District of Columbia" in a sentence
    (`place`), and no "if you live across the state line" by Puerto Rico's
    shore, or Hawaii's (`alone`: no state meets it across a land line).
    A ZIP area's share of a district is a share of its land, from the
    Census relationship files of the vintage the pages draw (the 2024
    legislative districts; counties by the 2020 file except where they
    changed, `fetch_lookup_maps.COUNTIES_CHANGED`); a 2026 plan's shares are
    measured, and the same measurement of the 119th map is compared with the
    Bureau's file and kept in the file. Only `lookup.WHOLE` (99%) of a ZIP
    area's land names one district; anything less lists every district with
    its share and offers the location, and a ZIP code with no ZIP area (post
    office boxes) says so. `lookup.build` refuses a ZIP code naming a
    district, county or legislative district the pages do not draw. Never
    send what a reader typed: the Census geocoder takes addresses, but only
    through a remote script, and it would send them away.

86. **A member's biography is a source's words, and says which.** The
    rosters' Education, Previous Professions and "Policy Focus & Platforms"
    columns were typed with no source and reached 537 member profiles
    unbadged, in uneven words: "Anti-abortion legislation" for one member,
    "Pro-life advocacy" for four others (TRUST-05). `profiles` never reads
    them, and `validate` fails any education, careers or platform without a
    source the page badges (`bio-unsourced`). `kyc/members.py` fills them by
    id: education and careers from the Congressional Directory, joined on
    the office web address congress-legislators lists for the bioguide id
    and cross-checked against the printed surname (the Biographical
    Directory answers a script 403 and headless Chrome a Cloudflare
    challenge); education or an occupation from the infobox of the article
    the id maps to where the Directory has none; the platform from the
    official site's own issues list, one level, in its words, never a line
    naming the member or anyone else ("Trump's One Big Beautiful Betrayal"
    is a banner under Van Hollen's issues path). An "On The Issues" link
    can lead to a page whose children are a voting record (Matsui's
    /legislative-work), so pages filed under an issues path win. A link
    is labelled by its first block of words: Cruz's issues are cards, and
    read whole "Tax Reform Promote jobs, growth, and opportunity" passed as
    an issue while the cards with longer blurbs were dropped, a partial list
    that looked whole. The House template's furniture filed under Issues
    (Community Project Funding, Legislative Process, Bill Search) is not an
    issue. A site read that lists none is "Not listed on their official
    site", never "No data" and never the typed text; a refusal concludes
    nothing until headless Chrome has tried (rule 8). A contact page is
    linked only once a fetch shows a form to write with, or the House's
    shared form framed on the member's page: a soft 200 is not one. A
    challenger's dialog leads with the race, then the money, the platform
    and the biography, and its absences are said once (PROFILES-18).
    The review of the first build found more, each now refused or said:
    the House template's stock categories ("Congress; Economy; Education;
    Energy; Health; Veterans", each "news and information related to")
    were eighteen members' platforms while Figures's identical page read
    "Not listed", so a list of nothing but those links the page, for
    everyone (`stock_list`), and "Congress" is never an issue - a page
    listing them among the member's own is quoted whole, since Schrier's
    gives both the same card and blurb and nothing tells a default kept
    from one chosen; a home page is never called "their issues page"
    (Stansbury's was), and too few issue pages linked from it read "On
    their official website" (`see_home`); a heading
    broken by `</br>` was cut to "Sponsored &", and a line ending in "&" or
    a comma is not taken; one issue spelled twice is listed once; a home
    page's own issue links were shown as the list when Hoyer's unlinked
    /issues held nine to its five, so `/issues` is tried first and a home
    page's links are said to be what it "features" (`platformFeatured`); a
    newsletter form (Aguilar's, Mfume's) is not a way to write, and a
    name and an email alone never make one; the Directory printed no ";"
    before Graves's and McConnell's "election history", which ran into
    their careers; an address it prints that leads to the member's listed
    site (dingell.house.gov) joins, and members it does not hold are
    reported (`members-directory-unjoined`), never left silently blank.
    A member who has left, or moved to the other chamber, keeps the
    Directory's words where its entry prints the site this cache read for
    them (the 118 former members of the January rehearsal read "Education
    No data"); a former member's platform says it is not shown after they
    left office (`not_kept`), never "No data"; and district offices read
    from another chamber's site are not shown (`districtOfficesPending`:
    Andy Barr's Lexington office stood under a senator's "State offices").
    A winner seated since Election Day keeps the article's facts and the
    offices held read under the filing folded into their profile, while
    the profile links that article (`enrich.apply_to_winners`,
    `history.folded`), after the Directory, which wins - but an office open
    at that read is not current (`openWhenRead`: the dialog says it was held
    when read as a candidate, the card says nothing of it), or Mike
    McGuire's January card read "Member of the State Senate of California"
    beside no seat in Congress - and the 2026 campaign's money read under
    that filing's FEC id until the finance step reads them as a member
    ("Raised No data" stood over millions).

87. **A photograph says whose it is, read from its source, and weighs
    what a card needs.** 153 of 394 Wikimedia portraits were CC BY or
    CC BY-SA, whose terms require the author, the licence and a link, and
    none was credited; the footer gave every portrait to Congress.gov,
    though the House's are the Clerk's and two dozen came from campaign
    sites. `portraits` reads each Commons file's author and licence from
    its own description page (`extmetadata`), never typed in; a non-free
    file is not shown. Both dialogs print the credit under the name, a
    government photograph names its host, a campaign's its website, an
    election office's guide's where it was found ("Photo: from the
    Washington Secretary of State's voters' guide", linked to the
    candidate's page in it, though the file is hosted here:
    `kyc/guide_photos.py`; the candidates submit these photographs, and
    "Photo: Washington Secretary of State" read as the office's own), a
    file this site decoded says so ("converted by this site to PNG from the
    pamphlet's JPEG 2000 image, pixel for pixel", `credit.converted`), and a
    fallback that loads instead is credited by its own host.
    `validate` fails a shown photograph with no credit and a Commons one
    with no recorded licence, a judge's (`judge_links`, read with the
    file's size) included. A credit is the file page's words with what
    Commons hides or says of no one taken out (`portraits.author_of`): a
    hidden duplicate span printed "Unknown author Unknown author" under
    ten photographs, an uploader's sentence about not knowing the
    photographer ran to four lines on a phone, a file name stood as an
    author and "PDM-owner" as a licence. Where the licence asks for an
    author the page does not name, the line says "author not recorded on
    Commons" and links the file. A new Commons portrait whose credit
    could not be read waits off the page for the next run (rule 8) rather
    than fail the build. A portrait not on Wikimedia is weighed when
    found: one campaign's was a 5 MB PNG for a 165px card, and 27 of the
    NGA's governors' headshots weighed 320 KB to 7.6 MB for a 40px circle.
    Over 300 KB or 1,200px it is shown smaller from the same file - a
    rendition its page's srcset or a `<picture>`'s `<source>` lists,
    Wikimedia's standard widths, its host's own resizer, or WordPress.com's
    Photon, which fetches that very address and scales it (rule 42) - once
    the smaller copy is weighed and found the same shape
    (`photos.lighter_rendition`; `lighter_form` where no page offers
    renditions), by every route alike: a campaign's, a legislature's, a
    Wikidata item's, an attorney general's, a justice's and a statewide
    candidate's (`kyc/official_photos.py` `choose`, `officers.ag_photo`).
    Where none serves it, it is shown all the same and said
    (`portraitHeavy`, with the heavy file's address, which rule 101's copies
    key on; `kept`, or `heavy` in the portrait cache; the build prints how
    many), as the smaller copy this site made of it where its host is one
    rule 101 copies from, and a heavy record that does not say so fails the
    build. Weight is never a reason to leave a photograph out. A brief of 2026-10-19
    ("official small renditions only") ruled the resizers out: the first
    version of PR #134, built under it, left six nominees main showed out
    again (Michael J. Quirk's PNG was 6 KB over), with Nevada's headshot of
    Carrie Buck; withholding them left eleven November nominees with the
    silhouette beside an opponent's photograph; and under it 27 justices the
    court's own page tied to them - all nine of Texas's Court of Criminal
    Appeals - drew empty circles for their weight alone. The owner's
    decision of 2026-10-25 ("more content is better than strict rules")
    relaxed it for nominees, attorneys general, justices and statewide
    candidates alike: a weight cap and a resizer cost or save only page
    weight and guard no fact about a person. What it never relaxes is a
    route tied to the person (rule 24), the words naming them, the shape
    test, a person's look and the licence doubts (`NOT_A_PORTRAIT`,
    `PORTRAIT_LICENCE_DOUBTS`), and the credits. The House
    Clerk's are only weighed; every one is within the caps. A server that
    gzips an image is read through it (Missouri's attorney general's
    headshot read as "not an image"). No srcset offers a size wider than
    a 2x screen needs, the officials' dialog's included. A state officer's photograph
    comes only from their office or their association's roster, matched by
    state, never a search. No attorney general had one (STATEGOV-13): a
    party association's photograph is the party's. So
    `officers.add_ag_photos` reads the office's own pages - those that
    confirmed the name (rule 56), the attorney general's page they link,
    and where the front page links none the office's own page about its
    attorney general (`officers.BIO_PAGES`, an address typed in, the image
    on it tested like any other) - and takes only an image carrying the surname as a word, or in
    run-together words of the holder's name and title
    ("AgLizMurrillHeadshot"), with no other first name before it, whose
    words say it is a likeness ("headshot", "photo of") or are nothing but
    the name and title. A substring test would take "Carrie-Smith-Headshot"
    for Chris Carr and "Solicitor General Jessica Ford headshot" for Aaron
    Ford, and every photograph added, changed or dropped is reported for a
    person to look at. Arkansas's "AG-Griffin-Logo.png" is alt-texted "Tim Griffin
    Attorney General of Arkansas", Arizona's "AG Mayes talking to a
    townhall crowd": a logo, a banner or a scene is refused by its words,
    a landscape frame by its shape. A NASS card filed under the state's
    code ("AZ.jpg") cannot carry a surname; it is shown only through an
    evidenced `overrides.OFFICER_PHOTOS` entry, which names the holder it
    was checked for and is withheld, and said, once the roster names
    someone else. Every build lists the confirmed officers still shown
    without one.

    Nine attorneys general's offices offer theirs only above the caps
    (California's is a 6 MB original).
    Their association's card is the lighter of two photographs tied to the
    person and goes first there (`stategov.officer_photos`): NAAG's "Find
    my AG" roster names each attorney general and the state beside the
    photograph at WordPress's own 225x300. naag.org answers a script and
    a headless browser with a Cloudflare challenge, so a person reads it
    in a windowed Chrome (`tools/read_naag_cards.mjs`) and records each
    card in `OFFICER_PHOTOS` on its state and name, never its file's:
    West Virginia's is "ag-WA-McCusker". A holder whose name the office
    has not confirmed gets none. An office's biography page typed into
    `officers.BIO_PAGES` carries the day and the holder it was found for,
    and the build says when the holder has changed or the page gave them
    nothing. A state justice's photograph comes from the roster the
    court's recipe reads (rule 57) or the one page the roster links from
    that justice's own name or row - never an address built from a name -
    and only where every word the page gives the image (its alt text,
    title, caption and file name) is theirs and none says a scene
    (`court_photos.judge`). Two Connecticut justices' own pages carry a
    former justice's alt text, "Justice Christine E. Keller"; Oklahoma's
    Edmondson page shows him "pinned by his brother". A surname that is
    also a word the test passes over (Iowa's Justice May) counts only
    beside a given name, an initial or a title: "IMG_May_2024" is a date.
    An official portrait those words refuse is an evidenced
    `overrides.JUSTICE_PHOTOS` entry. The state page credits each to the
    court, linked to the page it was read on (`KYC.photoCreditHtml`, as
    every credit is). Every photograph on these routes is cached with that
    page, the words naming the person beside it, the day read, its bytes
    and pixel size; `official_photos.record_problems` fails one without
    them, read or curated, and the build stops on it rather than drop it
    from the page without a word. Every record, read now or kept from an
    earlier read (rule 8), is asked of the lists a person keeps -
    `NOT_A_PORTRAIT` and `PORTRAIT_LICENCE_DOUBTS`, one of each for every
    route, a nominee's, an official's, a judge's and a campaign's
    (`photos.refused`, one test that `nominee_photos`,
    `official_photos.held_back`, `judge_links.held_back`,
    `portraits.held_back`, `enrich.campaign_portrait`, the officers'
    roster cards and the legislator cards all ask) - and a file in either
    never reaches a page, save that an entry whose only finding is other
    people in the frame (`OTHERS_IN_FRAME`) withholds no judge's portrait,
    federal or a state justice's: the owner's background-people rule is
    for candidates and officials, and of the judges' hearing stills he
    said "keep" (2026-10-25; rule 82). A page read asks `NOT_A_PORTRAIT` through one
    helper beside it (`photos.not_a_portrait`), which records what it
    passed over for the staleness check (rule 12).

    A party caucus's photograph of its own member is that caucus's word
    about its member, and is shown credited to the caucus by the name its
    own site gives itself (the owner, 2026-10-25: "we can credit caucus"):
    only a host `legislature.CAUCUS_SITES` lists for that state and
    chamber, with its own page title and the day read as evidence, whose
    party is the member's (an independent on the House Republicans' host
    is not credited to them), for a file Open States gives that member
    alone and whose name does not call it a group's, a leader's or a
    banner (`legislature.caucus_photo`). One test says what host is a
    caucus's, for its files and its member pages alike
    (`legislature.on_caucus_host`: the entry or any subdomain of it): the
    first matched "www.misenategop.com" for a file and not for a page, so
    18 cards were credited to the Michigan Senate Republicans without a
    link to their page there. Any other host still reads
    "Photo: from <host>, as listed by Open States", and New Hampshire's
    nhhousedems.org is not a caucus: its title is "New Hampshire House
    Dems Victory Committee", a campaign committee's.

    A Commons photograph's credit says the year its file's own page gives
    it (`portraits.year_of`, read with the author and licence:
    `CREDIT_FORM` 4), every route alike - a profile's, a statewide
    candidate's, a judge's - through the one helper
    (`KYC.photoCreditHtml`: "Photo (1981): ..."; a justice's official
    portrait keeps "Official portrait, 2005"), and nothing where the page
    gives no single four-digit year, never a guessed or an upload year:
    Tad Jude's (MN) black-and-white legislature portrait is from 1981 and
    read as current (the owner's brief of 2026-10-25). Its review found
    the first reading took any single year: "13 October 2020 (upload
    date)" and "(original upload date)" printed as the year Amanda Edwards's
    and four judges' photographs were taken, "circa 1993", "c. 2000" and
    "circa 2025-26" as exact years, and a date that is the very day the
    file was uploaded (the upload form's default) as evidence. Now a date
    that says upload, is qualified (circa, before, "or", a "?", an
    `{{other date}}` carrying P1480), is a span, or is the upload day
    gives none. The year is said as "Photo (1981)", not "Photograph,
    1981.", which was false under a judge's oil portrait.

88. **A colour that carries meaning is checked as a colour-blind reader
    sees it, and is never the only cue.** The 2026-10-17 audit ran the
    Machado matrices over the legends: to a deuteranope the split lilac was
    the Democratic blue (0.8 apart in OKLab x100), so 21 divided
    governments read as Democratic trifectas; the light theme's Republican
    red and independent amber were one olive (2.3); the guide's teal and
    magenta 3.7 apart erased the judges map's main distinction. So:
    - `render_test.js` (`testColourVision`) runs protanopia, deuteranopia
      and tritanopia over every legend's fills, in all three themes, from
      the tokens. Two fills a reader must tell apart by colour alone are 10
      apart (7 under tritanopia).
    - Split, divided and "none" are hatched as well as coloured
      (`KYC.svgFill`, one pattern fill per shape, rule 45), and that pair
      needs 5. A pattern means one thing on a screen: the balance bar over
      the map marks the seats on the ballot with dots, never the map's
      hatch, which there means "no race".
    - Grey means "none" and nothing else: no category is grey
      (`--none-fill`, the Eleventh Circuit was).
    - A fill is never also a text colour that needs 4.5:1. Light
      `--party-i` is text; `--party-i-fill` fills, in every chart as on
      every map (the balance bar and the House squares came in with the
      text amber, and `testColourVision` now reads their rules). A callout
      writes on a fill in the ink `KYC.fillInk` names for it.
    - No status or money colour is a party's: "Lost primary" was the
      Republican red, "Open seat" the independents' amber, a Democrat's
      "Spent" red.
    - A scale that is not about party (the ideology score) is drawn in
      neutral ink.
    - A distinction drawn only in a hover title does not exist for a
      touch reader: an open Senate seat is its party's tint, a special
      election is outlined, each with a legend key. A key is drawn as
      the map draws it: a 2px dashed border on a 10px square drew solid,
      the look of a picked state's outline, so the special-election key
      is the map's own dash on an SVG wide enough to show it, and a
      picked state's line is solid and thicker.

89. **A vote is a member's by the record's id, inside a term they served,
    and an absence from the record is not a missed vote.** "How did my
    representative vote" had no answer but a DW-NOMINATE score
    (PERSONA-15). `kyc/rollcalls.py` reads every roll call from the House
    Clerk's XML (bioguide ids) and the Senate's LIS XML (LIS ids, mapped
    through congress-legislators), and gives a vote to a member only by
    that id and only on a day congress-legislators has them serving in that
    chamber: the first House roll call of 2025 lists Matt Gaetz, who never
    took his seat (`overrides.ROLL_CALL_NON_MEMBERS`), and a member seated
    in a special election is listed in nothing before it. The record's
    words for each id are checked against the member - its state, and its
    surname among their name's words, never a first name (the Senate
    writes "John Reed" for Jack Reed) - and an id that disagrees gives
    nobody anything (`votes-unattributed`). The Clerk writes a delegate's
    state "XX" in the Committee of the Whole's roll calls; that passes only
    for a member who sits for D.C. or a territory. Read on 2026-10-18, the
    Clerk listed the Speaker in 522 of the 676 roll calls held: one he does
    not vote in names him nowhere. Counted as missed, he would have read as
    absent from 154 of the House's votes, so only a record's "Not Voting"
    is missed, the rest is said apart with the House's own rule quoted
    (Rule I, clause 7; Rule III, clause 3(a)). A "Not Voting" dated after a
    member left (David Scott, listed the day after) is nobody's. A roll
    call on the day a member took their seat, before the first that lists
    them, or on the day they left, after the last, was not held while they
    served: congress-legislators dates a term by the day, and six members
    seated mid-Congress were told the record had left them out of one
    (Walkinshaw, House roll call 244 of 2025, on his first day). One LIS id
    under two members gives its votes to neither. A record's placeholder
    is not a title (rule 10): the Senate's "No short title on file" stood
    in a bill's place on 169 votes, and a roll call with no title takes the
    one its measure's other roll calls give. The Clerk's "H R 9497" is
    written "H.R. 9497", as the Senate's record and the bills write it, and
    its "QUORUM" and "ADJOURN" are not measures. A word is searched from
    its start: "ICE" found 37 votes on "justice", "service" and "police".
    The Clerk answers a roll call it
    has not posted with HTTP 200 and an "Error sanitizing file" note: not
    a file (rule 52), and it ends the run there without concluding
    anything (rule 8). Nothing is chosen: no "key votes", which would be an
    editorial list. The votes are in `data/votes/<chamber>.js`, loaded on
    demand from the stamped URLs every profile page names in its
    `onDemandData` template (rule 76), never in the people files.

90. **A past result belongs to the lines it was fought on, is read from
    the official count, and is checked before it is shown; money is
    attributed by id and shown as filed.** The 2026-10-17 audit found no
    past result, no outside spending and no money beside a race anywhere
    (RACES-15, PERSONA-11/12, VISUALS-20/33). `kyc/seat_history.py`
    reads the Clerk of the House's "Statistics of the Presidential and
    Congressional Election" (2024 for the House; 2020, 2022 and 2024 for
    the Senate, the latest election to a term ending when the seat's
    does: Oklahoma's class II seat was last elected in 2022's special,
    not 2020) from its PDF. Each file numbers its accented letters
    afresh (0x83 is "é" in 2020 and "í" in 2024), so the decoder reads
    the file's own /Differences and fails on any byte it does not name.
    A block whose names and counts do not pair is an error, never
    guessed: the page number follows a page's last count, a fusion line
    names a party and no one ("Conservative, Common Sense"), a runoff's
    counts are footnoted (Georgia's January 5, 2021 runoff) and shown as
    the runoff's, Maine's final ranked-choice round and Alaska's first
    choices say which they are, and an unopposed name has no count and a
    footnote saying why. A result is shown only where a second
    compilation names the same winner and runner-up, in that order, with
    counts within 1% (MIT's Senate returns; for the House, whose MIT file
    sits behind a form asking for a name and an email, each state's 2024
    Wikipedia page) - a lead, rule 50 - and the page says what was
    checked; the cache keeps every difference. The page quotes that
    article by its own title, the one its redirects end at
    (`results.fetch_wikitext_titled`, `seat_history._page`): it quoted the
    title the reader asked for, and 21 of the cache's 223 were redirects
    (read 2026-11-14) - "... election in District of Columbia" for "...
    in the District of Columbia", "2018 ... election in American Samoa" for
    "2018 American Samoan general election", "2020 United States Senate
    election in Georgia" for "2020–21 ..." (rule 75). A district in
    `districts.REDRAWN` shows no 2024 figure, and says only what is true of
    every redrawn district - the result was counted on the old lines - and
    links where its area came from: "fought by other voters" was false of
    FL-1, 99.8% of whose old area it keeps. A result is "the last election
    before the 2026 election", never "the last election": five House seats
    (VA-11, AZ-7, NJ-11, GA-13, GA-14) were filled by special elections
    after 2024, and the page named Gerald Connolly as VA-11's last winner
    beside the member who won it after his death. Who took a seat after its
    counted election comes from the frozen record and the snapshot
    (`seat_history.seated_since`, `seatedSince`): the fold then says the
    last *regular* election and who took the seat, by special election or
    appointment, on what day. From the day after Election Day the fold is
    "Before 2026", not "Last time" (rule 63), and a ranked-choice count's
    first choices are a lead, never a win.
    The same fold draws the seat's strip, every election from 2018 to 2024
    (`seat_history.seat_strip`, VISUALS-33), each year's count read and
    checked as the last one is, and who served the term it chose from
    congress-legislators' terms by bioguide id. A House district's years
    are grouped by the lines they were fought on and break at each change:
    the census maps from 2022 (not in a state elected at large throughout),
    each mid-decade map (`districts.REDRAWN_BEFORE`, from the state's own
    enacting record, checked against the Census Bureau's list for each
    Congress: North Carolina's for 2020; Alabama's, Georgia's,
    Louisiana's, New York's and North Carolina's for 2024) and 2026's
    (`REDRAWN`). Years on other lines than the race's sit under a line
    saying they are the district that had its number on that map, which is
    not the map the race is fought on, in dashed cells; a redrawn
    district's own "last election" shows no 2024 figure as its own, in
    words true beside the strip that gives it as the old map's district of
    the number ("does not carry over" was false there). The reader
    found more in the earlier files, each now read, never guessed: a
    footnote marker before a count inside a district's run (Louisiana's
    5th, 2020, whose runoff counts sit among the open primary's), a later
    ranked-choice round's counts footnoted beside first choices (Maine's
    2nd, 2022: the final round between the two), one runoff footnote per
    candidate (Mississippi's 2018 special, refused unless they name one
    day), and a district listed with no count (North Carolina's 9th,
    2018, `no-result`, never "withheld"). The first full read put counts
    beside the wrong names, each now refused: a party printed alone is a
    fusion line only in New York and Connecticut (`FUSION_STATES`) -
    anywhere else it is a candidate the Clerk did not name, nobody's
    (Virginia's 2nd in 2020 gave Scott Taylor David Foster's 9,170 votes) -
    and New Hampshire's "Scatter", Nevada's "None of These Candidates",
    Maine's "Exhausted Ballot" and Puerto Rico's "Unadjudicated" had been
    added to the candidate above them; a line naming no one and no party
    the file prints after a name is an error. The check read less than it
    could: a House runoff is checked against the runoff's table, never the
    open primary's; "Election box  winning" with two spaces, a footnote in
    a name's field and a box ending "{{end}}" are read; a title leading to
    the national article is not a state's page. Two names with no footnote
    in a ranked-choice state (Maine's 2nd, 2018) are the final round only
    where the second compilation's final round has those counts and its
    first round does not, and the cell says whose reading that is. What
    the sources disagree on stays withheld: Wikipedia's 99,655 for Ohio's
    4th runner-up in 2018 (the Clerk's 89,412 adds up), the Clerk's 63,606
    for Texas's 14th in 2022 (the percentages say 68,606). A name the Clerk
    prints otherwise than the second compilation joins it only through an
    evidenced `overrides.SEAT_HISTORY_NAMES` entry quoting the state's own
    returns, and only a row that is that whole name, the counts still
    checked: Pennsylvania's returns and the Clerk print "Madeleine Dean
    Cunnane" (PA-4, 2020), Texas's canvass "Monica De La Cruz-Hernandez"
    (TX-15, 2020) and California's Statement of Vote 'G "Maebe A. Girl"
    Pudlo' (CA-30, 2022), and the surname match withheld all three. Counts
    the Clerk prints without saying they are a later round's are that round
    only on the jurisdiction's own official results
    (`overrides.SEAT_HISTORY_ROUNDS`, applied only where the file prints
    exactly those names and counts, else an error), and the cell names and
    links that document: Guam's 2020 delegate counts are the November 17
    runoff's in the Guam Election Commission's official report (against
    the November table they "disagreed"), and Maine's 2nd in 2018 is round
    2 of the Secretary of State's certified tabulation, no longer
    Wikipedia's reading alone. An entry the cache does not bear out is a
    warning (`seat-history-override-stale`). The strip is the
    state's file's, not the index's (`emit.RACE_INDEX_LEAVES_OUT`, rule
    94), and its classes are its own: drawn as `seat-strip`, the
    legislature's seat squares, it set each word on a line of its own. The
    fold draws the last election, an index field, at once, and loads the
    strip into a slot of its own whose words are about the seat's
    elections (`stripSlot`): waiting whole, the 2024 result waited on the
    state's file, vanished if it failed, and said "Loading California's
    campaigns". The review of PR #187 found more in who served, each now
    refused: congress-legislators ends an appointee's term on the special
    election's day (Ashley Moody's and Jon Husted's, November 3, 2026),
    which is no day they left - they serve until its winner is seated
    (`untilSeated`, `_scheduled_end`) - and the page says an "until" only
    once the reader's day has reached it; a special's term is served from
    the day its winner took the seat (`_special_start`), so James Inhofe
    was not among those who served the term Oklahoma's 2022 special chose;
    one person's terms one after the other are one line (Pete Ricketts,
    "appointed, then elected"); a majority of every first choice counted
    is a first-round win (Chellie Pingree), less a lead; an unopposed name
    with no count is not "the Clerk's count" unconfirmed; the Clerk's grave
    accent inside a word is the ʻokina (`okina`: "Kaialiʻi", never a
    grave accent in his name); and Alabama's court-drawn 2024 lines cite the Census
    Bureau's list named as that list (`lead`), never as the map, until a
    person reads the court's order. The strip stops at 2024, and from the
    day after Election Day its heading says it is "Before 2026", as the
    fold's line does: "Elections to this seat since 2018" under "Won by
    Kevin Hern" read as though it reached him (rule 63).
    `kyc/outside.py` reads independent expenditures from the FEC's
    by-candidate totals for the 2025-26 cycle (an election-period read gave
    Jon Ossoff the January 2021 runoff's spending), by the profile's own
    candidate ids at the key's pace (rule 37), one side at a time where
    one candidate's rows run past a page (sorted on committee and side
    together, the API repeated 12 of 101 rows). A row counts only where its
    id's office and state are the profile's (`outside-attribution` is an
    error), never by name; each side is its own total, never a net, and
    says the FEC's processed filings trail the 24- and 48-hour reports.
    One committee under two of a person's ids is one group (`merged`). A
    member running for the other chamber keeps what was filed under their
    own id, labelled as that candidacy's, and the campaign they are running
    shows it on a line of its own (`outsideSpendingOther`), never summed:
    Andy Barr's $7.2 million under his House id read as spending on a House
    race he is not in. A comparison's platform says where each came from,
    in the words the dialog uses (`KYC.platformItems`, one reading): a
    sitting member's is their official website's issue list (rule 86),
    never the campaign's words, and is split on its semicolons as a
    campaign's headings are - read as comma-split roster text, it was
    called "this site's roster summary". A party-only market over one party's ballot is never ranked by
    closeness (rule 79).
    A race's money is its campaigns' own totals as bars in neutral ink on
    one scale, the party only in the name chip, each row with its own
    through-date, on every race block, in the profile dialog and in the
    map's panel: the panel drew none (VISUALS-20's remainder) and now draws
    the race block's own fold for each of the picked state's 2026 races,
    closed, from the state's file when opened (rule 94), kept out of the
    panel's live region so a screen reader does not read a race's figures
    aloud as it fills. A decided race's fold says after the count what it
    said before it, word for word, its loser's campaign and a runoff's two
    with the rest: they are receipts, not a result (rule 63). Your ballot
    draws none. Closest races are ordered by one market's prices, the
    gap between its two highest, never a blend (rule 40). In the grid's
    races view every new fold is drawn when opened (GRID-14's budget).

91. **A ballot's candidates are the election office's list, read for
    whoever holds the office today.** The state pages marked 36
    governorships and some 90 other statewide offices "This office is on
    the Nov 3, 2026 ballot" and named no one running for any of them; a
    reader asked "who is on my ballot" and got the holder, who in half the
    states is not (audit 2026-10-17, FRESHNESS-05, STATEGOV-14,
    PERSONA-08, RACES-16). The candidates are a hand-edited cache,
    `data/statewide_candidates.json` (`kyc/statewide.py`), each list the
    jurisdiction's own election office's - a county's only where the state
    publishes none that can be read, by an evidenced
    `overrides.STATEWIDE_LISTS_ELSEWHERE` entry - quoted and dated, and
    exactly the offices `kyc/ballot2026.py` puts on the ballot. A list the
    office serves only to a person's browser is read by hand from the
    office's own page, quoted and dated, as rule 57 reads a court's, and a
    county's never stands in for it while a person can read the office's
    own: Nevada's four offices cited Clark County's notice for a week
    because nvsos.gov answers every script with a bot check, until the
    Secretary of State's certified list was read that way (2026-10-25);
    Arizona's stood on its Clean Elections Commission's voter guide until
    its Secretary of State's candidate listing, behind a Cloudflare
    challenge, was read the same way (2026-10-26). A list is named as the document it is ("the Pulaski County
    Board of Election Commissioners’ notice of election"), never
    "Certified by" a body: the first
    page credited a county's sample ballot and a commission's voter guide
    as certified by them. "Certified" is said only where the document's
    own words say so (`certifiedQuote`) and the state's own office
    published it; a county's or commission's list says why the state's
    was not used (`notStateList`). Names are the list's, written first
    name first, in ordinary capitals and without a ballot title (rule 77:
    "Lombardo, Joseph", "JOSH SHAPIRO", "Governor Sarah Huckabee
    Sanders"), the list's form kept beside them; a party the list
    abbreviates is spelled out from its key or statute
    (`statewide.PARTY_CODES`), and an unexplained code fails the build
    (Arizona's listing prints REP, DEM, GRN, NOL and PND with no key: the
    office's own party-preference key spells them, and its PND is "Party
    Not Designated", which it keeps apart from "Independent");
    a major party's full name is the one word the holder line beside it
    uses ("Democratic Party" is "Democratic", as on the race cards).
    Write-ins apart, listed by surname and said to be; no money or
    platform, never a profile (rule 27), never joined to one by a name
    (rule 25). A photograph since the owner's decision of 2026-10-19, by
    these routes in this order and no other (`kyc/statewide_photos.py`,
    `ballotphotos`), credited beside the name: the office photograph the
    card already shows, for the one candidate the holder line settles as
    its holder; a member of Congress's own, by bioguide id, through an
    evidenced `OTHER_OFFICE_NOMINEES` entry; an official guide's (Arizona's
    Clean Elections Commission's list, California's voter guide, each
    pairing the picture with the name - by block and alt text, never by
    nearness: California's image precedes its heading, and a reader that
    took the next image gave Rob Bonta Michael Gates's face); and
    the race's own Wikipedia article, its title built from the race, its
    link matched on given name and surname within that race (Danielle
    Ford is not Aaron Ford, whose article the same page links) and never
    on a one-word name, then checked as rule 33's are, the race's infobox
    image beside the nominee before the article's lead. Where the reader
    refuses the infobox's image for what it is (its name, its licence, its
    shape), the article's lead is tried in its place - Ned Lamont's record
    was dropped on 2026-11-09 when the race's infobox took up a bridge
    visit with someone else, his official portrait leading his own article
    all the while - but nobody has seen a lead that comes forward so, and
    the refresh publishes without a person: it says what it stands in
    place of (`inPlaceOf`) and waits off the page, named by the build,
    until a look at that very file is recorded in
    `overrides.SEEN_ARTICLE_LEADS` (the candidate alone, the face
    measured, the file's pixel size) or it is refused in `NOT_A_PORTRAIT`
    (the PR #213 review: Wes Moore's and Bruce Blakeman's would have been
    shown unlooked). A file a person's list withholds gives way to
    nothing, and the lists are asked before the file's name, in both
    forms of its address: checked against the API's percent-encoded form
    alone, five listed files were cached every Monday and dropped every
    Tuesday. A size Wikimedia does not answer for keeps the last record
    of the same file, never another width of it (eleven records moved
    between 250px and 330px on a morning of 429s). The read is the
    longest of the refresh (about 58 minutes against a 50-minute step:
    ended there, Python went on under the step's shell and saved the
    cache while later steps ran), so it runs inside a budget
    (`--max-minutes`, rule 78's way), oldest race first, and what it does
    not reach keeps its last read (rule 8). The guides whose
    photographs have no address of their own - Alaska's statements (PDFs,
    none of them encrypted, whatever this rule once said) and Oregon's
    pamphlet (JPEG 2000 inside PDFs) - picture a candidate none of those
    routes reaches, kept here as copies by the owner's decision of
    2026-10-25 (`kyc/guide_photos.py`, rules 24 and 101), joined on the
    list's own words for that office. A fifth route stands behind all of
    them (the owner's request of 2026-11-15, as rule 24's curated route is
    for profiles): a photograph a person chose, by an evidenced
    `overrides.STATEWIDE_PHOTOS` entry keyed on the cache's own key for the
    candidate (`ST|office|<the list's name>`, `statewide_photos.key`), with
    the fields and checks of a `CANDIDATE_PHOTOS` entry - the file, the page
    naming them beside it, its words, whose it is, why that page is theirs,
    what a person saw and measured, the day, and a seat-keyed file's seat,
    withheld once the roster seats someone else
    (`statewide_photos.curated_problems`). `ballotphotos` reads it as route
    `curated` (`--curated-only` alone), weighed and shaped as every route's,
    a Commons file credited from its own page and held to the licence test
    but not the file-name test (a person looked at the picture, not its
    name); `NOT_A_PORTRAIT` and `PORTRAIT_LICENCE_DOUBTS` withhold it, and so
    does an entry that no longer names the cached file. It is shown only
    where every route leaves the candidate none, the guide's hosted
    photograph and the holder's office photograph included
    (`statewide_photos.attach`, which names an entry they stand ahead of to
    the build); `validate` fails an entry without its fields or naming a
    refused file (`statewide-photo-curated-unevidenced`) and warns of one
    that stands for nothing: a name no list prints, a candidate another
    route pictures, an entry the cache has not read
    (`stale-statewide-photo-override`). The sweep of 2026-11-17 gave it its
    first eleven, candidates for governor every route had left a
    silhouette, found, confirmed and looked at as rule 24's 43 were, held
    to its one Commons file and its words free of contact details. A heavy photograph is shown and said, as rule 87 says. A Commons
    file is held to rule 82's one licence test, at the read and again at
    every build (`statewide_photos.licence_doubt`): one whose page names no
    author, public domain on an uploader's word alone ("PD-author", or no
    PD category), or an uploader's own declaration (CC0, "Copyrighted free
    use", "Attribution") on a file calling itself official by an author
    who is no government office - Kris Kobach's "official portrait, 2024",
    CC0 by a user account - is withheld and said, and what a person doubts
    is in `PORTRAIT_LICENCE_DOUBTS`; the first review found CC0 taken on
    the same word that refused "PD-author". A scene or an event ("Aaron
    Ford addresses the United Nations Human Rights Committee") is refused
    by the file's name, and what a person looked at and found no likeness
    in is in `NOT_A_PORTRAIT`, keyed on the Commons upload. A running
    mate is matched only beside their own ticket's nominee
    (`running_mateN` beside `nomineeN`). A sitting member a list names is a
    build warning (`statewide-member-unnoted`) until an evidenced
    `OTHER_OFFICE_NOMINEES` entry says so on their profile - Amy
    Klobuchar was on Minnesota's governor ballot while hers said nothing.
    The holder line is read from the list for the roster's holder at build
    time, never copied from the research: "not among the candidates for
    this office" where no one on it carries their surname (a hyphen and a
    space one spelling), "among the candidates" (never "running for
    re-election") only where the list's marked holder carries their
    surname and given name, each naming the list. A namesake settles nothing: the first
    read called Governor Bill Lee absent from a list printing "Eddie Lee
    Murphy" only because a person had looked, so a namesake is recorded
    with why (`namesakes`), and a short form the list does not print
    ("Joe" for "Lombardo, Joseph") is an evidenced
    `overrides.STATEWIDE_NAME_FORMS` entry, or the line says "not
    checked". After Election Day the block is in the past tense and links
    the state's results; the race for governor says its result as far as
    this site has checked it (rule 107), and no other office's winner is
    named.
    The governor and the people on the ballot for governor are cards (the
    owner's request of 2026-11-02, "lets add cards for governors"), drawn by
    one module (`KYC.stategov.governorCard`, `governorRace`, rule 12): the
    sitting governor's in a state page's State government section
    (`#governor`), the map's state panel and the grid's Governors chip
    (`#/?chamber=governors`, which loads `data/stategov.js` on demand,
    rule 94); the race's in its own state page section (`#governor-race`,
    a row of its own where the races fold, rule 99), the map's panel and
    the grid's Governors chip grouped by race. A governor's card is a card,
    never a profile (rule 27): no dialog, no `#/profile/` link, no
    `data-id`, and it is in no count of who sits in or runs for Congress -
    not the sidebar's, the grid's results line, "Open all N races" or a
    race's (rule 73). A candidate's card holds the list's words alone, in
    the order and with the notes the list block gives (`listParts`, one
    source of them), and its photograph's copy is made for the card's 72px
    circle (`photocopies.BOXES` "governor-candidate", rule 101). A card's
    photograph, the map panel's and the overlay's header's included, that
    fails takes its credit with it through the one helper the officers'
    list of sources uses (`KYC.stategov.dropPhotoCredit`, rule 87): a copy
    first gives way to its original, which keeps the credit (rule 101),
    and only the original failing takes it, and every other credit naming
    that file once nothing on the page still shows it. Its
    review found a count no second source checks: the NGA lists one
    unbroken span for a re-elected governor, so Bill Lee and Tate Reeves,
    in their second terms, read "First term" - the card counts no terms.
    The Governors view reads a query as the grid does (rule 5: "Kansas" is
    not Arkansas's governor), presses none of Congress's filters (a pressed
    "Not seeking re-election" over every governor was a claim about each),
    and asks once for a file that failed; a candidate's party words are
    ink, since a fusion line is several parties (rule 88). Every governor
    card opens an overlay in the profile dialog's shape (the owner's
    request of 2026-11-02; `assets/kyc-governor.js`, built like the
    officials' dialog on `KYC.createModal`, at `#/official/gov-<ST>` and
    `#/official/gov-<ST>-<name>`, ids the pipeline writes:
    `statewide.governor_id`, `candidate_id`), by its chevron, a click or
    Enter, through one delegated listener (rule 13), never a `data-id`
    (rule 27). Its biography holds only what a source says: a governor's
    date of birth where the NGA's page and the Wikidata item give the same
    day (`stategov.agreed_birth`; Delaware's disagree by eight days and
    show nothing), in office since in the card's words, the office's site
    and contact, the NGA biography; a candidate's party and running mate
    from the list, a Wikipedia badge only where the race's article links
    theirs; the offices held through rule 69's corroboration, else "No
    linked record". Money and platform are said "not looked at" (rule 19):
    this site reads federal campaign filings only. A date not shown says
    why in rule 19's words, as the pipeline records it (`sinceWhy`,
    `bornWhy`): "do not agree" only where both dates exist and differ
    (Ivey, Reynolds; Delaware's birth date), "no Wikidata item ... to check
    the NGA's date against" where the roster holds none (Pritzker, Abbott,
    Kotek, the territories) - the first overlay told all ten the dates
    disagreed. A candidate's article line is the pipeline's finding: their
    article, "links none" only where the race's article was read and links
    none, else "not recorded here". A candidate an evidenced
    `OTHER_OFFICE_NOMINEES` entry ties to a member of Congress (the ballot
    photographs' member route) links that member's profile, the only
    profile link an overlay holds, and the sitting governor on the list
    links their governor's record. The header's "Term" is the ballot
    note's leading term length alone, as a length ("Term 4 years", "if
    elected" beside it; "Term 4-year term" repeated the label): the rest of a note is why the office is on the ballot, and printed
    whole it read "Term Elected with the lieutenant governor ... (if
    elected)" under Guam's candidates; with the provision that states it
    where the entry's own source does not (rule 79). No rule number is printed to a
    reader. The race panel lists the list's other candidates with the
    cards' badge (`KYC.stategov.candidateBadge`, one for the rows and the
    map's cards), write-ins in a fold, the list cited, and the markets and
    averages (rule 40). The map's 2026 governor's races view is the race's
    panel in the Senate panel's shape (`KYC.stategov.racePanel`): one head
    with the list's count, never an "out" (a list says who is on the
    ballot, not who left it), the holder line once, the cards with their
    badges, write-ins folded so the markets follow the printed candidates,
    then the sitting governor's card.

92. **"Who is on my ballot" is its own question, answered from the views
    that already answer its parts, and an address keeps a ZIP code, never
    a location.** A reader asked who was on her ballot and the site had
    only "who represents me": a state page listing the races for Congress
    and saying the governor was elected without naming anyone running,
    and no link from the lookup's answer to any of it (audit 2026-10-17,
    VISUALS-26, RACES-16, PERSONA-08). `ballot.html` (`kyc-ballot.js`)
    lists every contest the site can name for one ZIP code or location:
    the Senate races, the House race on the 2026 map (a ZIP area across
    district lines gives one card per district with its share, and offers
    the location, rule 85), the statewide offices on the ballot with the
    election office's list (rule 91), and whether the reader's legislative
    seats are up. Nothing in it is drawn twice: a race's people are split,
    ordered, badged and counted by `KYC.cards` as on the state page
    (`racePeople`, rules 12 and 73), an office by `KYC.stategov`, a seat by
    the words the legislature page says it in, and the state page's voting
    block and its key dates live in the same module. It never names who
    holds a seat (rule 27) beyond a race's own words, and what it does not
    hold - legislative candidates, local questions and contests - is
    "not listed here", with the state's own sample ballot where one is
    linked; a seat whose district the record cannot name is said to be
    unknown, never "not up" (rule 19). A place with no election that day
    (Puerto Rico's record says so) is told that, not "may also hold". The
    address is `#/?zip=`, so a copied link shows the same list, and a
    location is never put in it: a shared link would carry the reader's
    whereabouts. From the day after the election it says the election was
    held and links the state's results, and names no state winner but the
    governor's, as far as this site has checked it (rule 107). It
    prints in the light theme's colours whatever the reader chose: printed
    from the dark theme, its light text came out white on white paper.
    Its review found the shared split was not enough. "On your ballot"
    lists only whom the lookup's answer lists (`KYC.stillRunning`): IL-4's
    card counted five on the ballot over seven names, two of them filers
    the results do not settle (rule 74), who are now named apart; a holder
    off the ballot is named with their own status (rule 61), never among
    those who "lost the primary, withdrew, or were not on the primary
    ballot". A statewide holder line says who the holder is, since no
    holder block stands above it. "Not known" is this site's gap, not the
    state's: North Dakota's House and West Virginia's Senate records name
    their districts (`legislature.seats_up`), and a district's seats take
    the words their count gives (`districtSeats`: Arizona's House elects
    two a district, never "this seat").

94. **A page loads the people it shows, and one build of them.** Every
    grid, map, state and district page loaded all of `profiles.js` - 6.7 MB,
    874 KB gzipped - to show one state: Wyoming's page carried 2,589
    profiles to draw 15, and a throttled phone waited 6.5 to 7 seconds for
    the first card (TECH-02, RACES-25). The build now writes
    `data/people/meta.js` (the build's figures, `kycBuildMeta`),
    `data/people/index.js` (everyone's card and search fields, every race)
    for the grid, the map and the directory of states, and
    `data/people/<st>.js` (a state's whole records and its races) for its own
    state and district pages. What the index leaves out is a list,
    `emit.INDEX_LEAVES_OUT`: fields only the dialog or a race's money and
    comparison folds show, and fields no page reads; a new field is in the
    index until it is named there. `testPeopleSplit` draws a sample of the
    grid's, the map's and the state pages' views from the index and from
    everyone's whole records and fails where they differ, and
    `TestTheIndexDrawsNothingItLeavesOut` reads every module those pages
    load and fails on a read of a left-out field, or of a kyc.js helper that
    reads one, outside the folds that wait for the state's file. A card's
    one-line office (`politicalHistory`) is a card field, and so is its way
    to a sitting member's office (`contactForm`, `phone`): landed beside the
    split, the "Contact office" action read four fields the index left out
    and would have vanished from every card on the grid and the map with
    nothing failing. A member's district offices stay the dialog's but on
    the record of one whose card calls a district office, which carries them
    whole (`emit.INDEX_KEEPS_FOR_THE_CARD`). A card's record is
    never shown as a person's whole record: the dialog, a race's money and
    its comparison load the state's file first (`KYC.loadPeople`, one
    promise per file, named stamped in `onDemandData`), say so while they
    load and say so when it fails, because a field missing from a card reads
    as "No data" about a real person. A ZIP code or a link to someone of
    another state loads that state's file, or the index to find them. Your
    ballot (`ballot.html`, rule 92) loads the build's figures and no one's
    records: each answer loads the files of the states it is in before it
    is drawn (`KYC.findRep.peopleFor`), and one that did not load is named,
    never drawn as a ballot with nobody on it. A
    file is taken in as it is assigned (`kycPeopleFile`, kyc.js), filling
    the index's record, never replacing it, and refused when it names
    another build than the page's figures, which the page then says (rule
    34): a tab opened before a deploy reads that the site was updated since
    it was opened, not that it was loading. A link to an id nobody here
    has says so in the dialog, on every page alike. A state's file must hold everyone its races and people point at,
    or the build stops (`emit.split_problems`). A figure about the whole
    chamber is the build's, not a page's sum: the dialog's left-right ticks
    are `chamberScores`, counted from every profile, since a state page
    holding one delegation drew a senator among their own state's members
    as though it were the Senate. The guide's Congress page names its
    members from the build (`pages.committees_html`, `leaders_html`) and
    loads no profile data.
    The index still held 45% of its gzipped weight in words no card draws -
    careers, schools, platforms, committees, funding, the voting record,
    the campaign's quote - which only the grid's free-text search reads, so
    every reader of the grid and the map waited for them before the first
    card or shape. They are `emit.INDEX_WORDS`, left out of the index and
    written to `data/people/words.js`, which the grid loads the first time a
    query is typed (`KYC.loadWords`; a link arriving with `?q=` asks for it
    as `meta.js` arrives) and takes into the index's records as a state's
    file does, filling and never replacing them. While it loads the results
    line says the search is still reading the profiles' own words and anyone
    they match is added in a moment; where it fails, that the search looked
    at names, places and offices only - never "no profiles" (rule 19). The
    Governors view searches its own cards and never asks for it. A field a
    card, a filter, a sort or a race list reads stays in the index;
    `TestTheIndexDrawsNothingItLeavesOut` holds the words to the same test as
    `INDEX_LEAVES_OUT`, and `testPeopleSplit` asks real queries for the same
    people, scores and snippets from the index and its words as from the
    whole records. A state page holds only its own state's government
    (`data/stategov/<st>.js`, that state's entry, the sources and `governed`,
    the places whose entry holds a governor), so a link there to another
    state's governor says so and links that state's page, its Copy link
    shares the record's address there, and a place with no governor is not
    sent to one; the map, the directory, the
    legislatures' directory, the search and Your ballot keep the whole
    `stategov.js`. A state page loads `data/odds.js` and `data/measures.js`
    once it has drawn, and a district page `data/odds.js` when a profile
    shows prices (`emit.PAGE_ON_DEMAND`, `STATE_PAGE_ON_DEMAND`,
    `DISTRICT_PAGE_ON_DEMAND`, held by `check_pages`): each race draws a slot
    `KYC.odds.render` fills when the file is in, or says did not load, and
    the questions stand as the plain list rule 96 writes until they are
    drawn over it. Anything new that draws prices or questions on those
    pages goes through `KYC.odds.render` and `KYC.ballot`; a block that
    tests `window.kycOdds` itself shows nothing there.

95. **A ballot question is the election office's words, and "none" is a
    document's.** Every state page said the ballot also held "ballot
    measures, which this site does not list", and a reader asking what was
    on her ballot got no question at all (audit 2026-10-17, RACES-16,
    STATEGOV-14, PERSONA-08). The questions are a hand-edited cache,
    `data/ballot_measures.json` (`kyc/ballot_measures.py`), researched from
    each election office's own list and re-opened by a second reader, and
    written to `data/measures.js` for the state pages' "Statewide
    questions" section and Your ballot's last card, one implementation
    (`KYC.ballot`, rule 12). Each measure is its designation, its title
    where the state prints one, its official text quoted, its kind and who
    put it on the ballot, its source's address and words and the day read;
    a measure or list on any host but the jurisdiction's own official
    domains or an evidenced `overrides.MEASURE_SOURCES_ELSEWHERE` entry
    fails the build (rule 50). A quoted text is said to be what it is:
    California's are the voter guide's summaries, not the ballot label
    (`textNote`), and one the source cuts is marked cut. The page never
    says what a yes or a no vote does in its own words, and no colour
    suggests a side; a record field the cache does not define (a "yes
    means" of the site's own) is refused. "None" is said only with what
    shows it, quoted: the office's sentence (Illinois, Oregon), an office's
    list of its ballots' questions, or the official ballots, which print
    every statewide question (`noneFrom`), named as the ballot read - often
    one county's - never "the official sample ballots" as though every one
    had been. A proclamation calling the election for offices is no basis:
    Texas's first "none" rested on one, which would not name an amendment
    election that its own resolution sets. A shown title is the document's
    own name: the researchers' "linked from https://..." asides were link
    text on the page, and a title carrying an address or a note is refused.
    A question on every ballot that each town or city decides for itself
    (New Hampshire's HB 1300 question, with "[name of municipality]" in its
    text) is `local`, listed apart and never counted as statewide.
    Where no official source says either way (American Samoa, Maine,
    Pennsylvania, Puerto Rico), the page says this site has not found an
    official list and links the election office, never "none" (rule 19):
    Maine's first record said "none" on a town's sample ballot, and a
    second reader set it back. A measure decided at an earlier 2026
    election, or taken off by a court, is not listed. "Statewide" is a
    state's word (rule 75): the District's are District-wide, a
    territory's Territory-wide, and neither is told of a county's questions.
    The word is one table for the pages and the search
    (`KYC.questionScope`, rule 12): the search's answers said "No statewide
    question is on the Nov 3, 2026 ballot" of the U.S. Virgin Islands and
    "1 statewide question" of the District, beside pages that said
    territory-wide and District-wide. A sentence about every list read
    says each scope among them ("No statewide, district-wide or
    territory-wide question on a Nov 3, 2026 ballot is called ..."), and a
    question links to "its state’s, its territory’s or the District’s
    page", never the District's to "its state’s page".
    From the day after Election Day the heading and lead are in the past
    tense beside the state's results page - "that were on the ballot" only
    over a list, never over "none" or "not found" - and this site reads no
    result of a ballot question.

96. **A person or a race shared is its own page, and a page says its facts
    without scripts.** A profile and a race live behind a fragment
    (`#/profile/<id>`) that every crawler drops, so each shared person
    unfurled as the home page's card - whose image said "who is running in
    2026" and named three sources, false of a court page and after the
    election - and "Copy link" did nothing where the clipboard refused
    (TECH-09). And with scripts off, or to a crawler's first pass, a state
    page read "Loading..." for ever (TECH-10). So the build writes a share
    page per profile (`p/<id>.html`) and per race (`r/<raceId>.html`,
    `kyc/share.py`): its own title, description, canonical address and
    image, the facts in plain text, and a link to the view, which
    `assets/kyc-share.js` follows at once for a reader with scripts. Not a
    meta refresh: that would send a reader without scripts, and some
    unfurlers, to a view that needs them. The image is a photograph only
    by a sourced route (rule 24): the article's own `photoSet`, the Clerk's
    portrait, or a credited campaign portrait; anything else is the card.
    A state page is written with its `<h1>`, delegation and races as plain
    lists from the build's profiles and races (`pages.state_static`), and
    its statewide questions (rule 95) from the record `data/measures.js`
    is written from (`pages.measures_static`, each designation and title
    linked to its source, in `KYC.ballot`'s words); its script draws over
    them, and a failed load keeps them: a failed `data/measures.js` keeps
    the plain questions under a line saying so, and Your ballot's last card
    says the list did not load (`KYC.ballot.measuresMissing`); drawn from
    nothing, they vanished without a word (PR #123 review). Where someone
    stands is said in the profile dialog's words: `share.status_words`
    reads `KYC.standing` the way kyc.js does, on the day the results were
    read (`share.post_election`), and `testSharePages` compares the two for
    every profile, every race's lists and every state page's. That covers
    only the statuses today's data holds: "elected", "defeated", "runoff"
    and every post-election word would first have met the page code on the
    night a November result was read, and a word changed in kyc.js alone
    would have held that refresh (PR #121 review). So every case of the
    table - each status, member or not, appointed, unconfirmed, minor-party,
    all-party, certified or qualified, before and after Election Day, and
    each filer the results do not settle - is written by `share.status_table`
    to `tests/fixtures/share_status_words.json`, which `test_share` checks is
    current and the render suite asks `KYC.raceStatus` about row by row: a
    word changed on one side fails the day it changes (rule 63). Each status
    carries the source the dialog's badge credits (`share.status_source`):
    the card the pages unfurl with said "every fact names its source" over
    pages that named none. The seat is in words in a description ("member
    of the U.S. House for AL-4"; a card's bullet read as a glitch in an
    unfurl), and so is the seat a member ran for where a sentence says
    the run, on a page or shared: "Held by Andy Barr, who was elected to
    Senate KY in November" stood over KY-6's race, the card's label with its
    bullet taken out (rule 4), and the same clause in every stage ("is
    running for Senate KY", "ran for Senate IA and lost in November") on its
    share page, its description, the run's hovers, an open seat's hover,
    the profile dialog's line about that campaign's money ("elected to
    Senate • KY. That campaign raised ...") and the state pages' plain
    lists. A Senate seat is "the U.S. Senate in Kentucky", a district its
    code ("ran for TX-33", "was re-elected in TX-37 under the state’s new
    district map", an at-large one "WY-AL" as the badges write it), from one
    helper a side (`share.seat_in_words`, `KYC.seatInWords`), held together
    for every state by the status table's `seatWords` and `contestSeats`
    rows; a badge keeps its label ("Elected to Senate KY"). The first
    version left the seat a member holds or held a label in those hovers
    ("; holds House • CA-3 until 2027-01-03", "; not seeking re-election to
    House • IA-2, whose term ends 2027-01-03"), and the seat run for a label
    in the dialog's status line ("Elected in November for Senate • KY") and
    its cross-link ("Elected in 2026 to Senate • KY; holds House • KY-6",
    "Held until 2027-01-03 House • CA-3"), as on the share pages' status
    lines and the state pages' plain lists, which say the dialog's words.
    The seat run for is now `seatInWords` there too ("Elected in November
    for the U.S. Senate in Kentucky", "Lost the 2026 primary for TX-18"),
    and the seat held has words of its own, from one helper a side
    (`KYC.heldSeatInWords`, `share.held_seat_in_words`), since "holds the
    U.S. Senate in Kentucky" is false: a district its code ("holds KY-6",
    "WY-AL"), a Senate seat one of the state's two ("a U.S. Senate seat from
    Kentucky"), and the one House seat of the District or a territory in the
    place's own words (rule 75: "the District of Columbia’s seat in the U.S.
    House", "the U.S. Virgin Islands’ seat in the U.S. House"), held
    together by the status table's `heldSeatWords` rows - in the hovers, the
    cross-link ("Currently holds GA-10", "Held GA-10 until Jan. 3, 2027" on
    the January rehearsal) and a filing's record line ("as the member for
    KY-6"). The seat run for takes the same place's words for that one seat
    (`houseSeatWords` / `_house_seat_words`): the first version wrote it
    "PR-AL" beside the seat held in words, one seat in two forms, and its
    review found it. An unfurl's description keeps "the U.S. House in
    CA-40", as it stands alone. A day in those
    sentences is `KYC.dateWords`' ("whose term ends Jan. 3, 2027"), and so
    is every day the same check found in a profile's words: a former
    member's "Left office Dec. 8, 2026" and "Represented (until ...)", an
    appointee's term line ("until the winner of the Nov. 3, 2026 special
    election is sworn in"), the other office's "(read Oct. 17, 2026)" (on
    its share page too), and "the results this site last read, on Nov. 13,
    2026," in every awaited result's hover, a person's and a race head's
    (`KYC.resultsReadOn`). `testHeldSeatWords` (`node tests/render_test.js
    heldseat` runs it with the other checks of these words) asks it of
    every profile's card, hovers and status words, every race head's
    hovers, the dialogs that name a seat or a day, every share page and
    plain list, and of made-up members
    of every kind (a House member running for the Senate, a senator running
    for the House or for governor, a renumbered member, the District's
    delegate, an appointee) in every status, sitting and former, on each
    clock the data reaches; a label standing alone - a card's office line,
    the dialog's region line, a badge's own words - stays a label. The longer clause leaves less
    of a race description's length for its list: KY-6's now names its
    winner and "and 2 more". A race's description credits its source before its list and
    stops at `share.DESCRIPTION_MAX` characters with how many more (an
    unfurler's cut took 62 races' later candidates and every credit), the
    holder of a race's seat is marked while seated (rule 67),
    and a member leaving says where they are going (`otherOffice`) or when
    their seat is next up, as the dialog does. Nothing in them is dated or
    carries the build's time, and an unchanged share page is not rewritten:
    a refresh that moves nobody touches none of 3,000 files. They are in
    the sitemap, and `verify` regenerates them with the state pages,
    reporting one stale, missing, or left for a profile or race the data no
    longer holds (the build removes those) - except a page at an id the
    profile still answers to (`share.aliases`: a folded filing, a filer
    since seated), which is rewritten as that profile's, its canonical
    address the profile's own page, so a link once shared never becomes a
    404. A crawler that runs scripts may fold a share page into the view it
    is sent to, and so into the home page; the unfurlers this is for run
    none. Every generated page and both templates carry a `<noscript>` line
    saying what needs JavaScript, and a page that lists nothing without it
    (a legislature's, a county page) says so rather than promising plain
    text. "Copy link" is `KYC.shareLink`: a phone's share sheet (the main
    pointer coarse: desktop browsers have one too, and the button says
    "Copy"), else the clipboard, else a selected read-only field saying to
    copy it. A shared race opens its state page at the race and holds it
    there while the page above it draws (`kyc-state.js` `holdPlace`, until
    the reader moves): it once landed 3,000px short on a phone.
    Officials and judges open in `KYC.official` behind `#/official/<id>`
    and unfurled as the home page too, so each has `o/<id>.html`
    (`kyc/official_share.py`): everyone the dialog answers to, a judge on
    the page of the court whose file holds them, the justices, the
    Cabinet and who left it this term on the federal page's. Its words are
    the dialog's head, from one table (`shareWords`, `SOURCES`), compared
    for every official on both clocks and over every case of
    `tests/fixtures/official_share_words.json`: a judge's service with
    both sources where they differ (rule 82), the appointing President,
    never a party but the President's and Vice President's, a nomination
    in the future tense without the list's as-of day, and a departure the
    courts' announced list has for the judge ("Will take senior status",
    `vacancies.announced_departures`, on the dialog too): Leslie
    Southwick's first page unfurled as "Active service" alone. Its
    description is the name and those words and nothing of its own - a
    former officer's leads with "Former, this term", since "Pam Bondi:
    Attorney General", cut short, read as still in office - and the
    render suite takes each word out of it and finds only the joins.
    Where it sends a reader without scripts, it says what that page's
    plain text holds: the federal page's lists no one who left the
    Cabinet and no retired justice. Its image is the
    dialog's by the dialog's route, credited as the dialog credits it: the
    White House's sizes of its one file or the copy made here on the
    site's host (rules 42, 101), a judge's Commons portrait with its
    licence recorded (rules 82, 87); the Court's own, without one, is the
    card. A folder whose pages were not rendered (no federal build) is
    never swept as orphans. The dialog's "Copy link" shares the page, and
    an id nobody answers to shares the view. The governor overlays (rule
    91) have theirs beside them, `o/gov-<ST>.html` and
    `o/gov-<ST>-<name>.html` (`kyc/governor_share.py`): the overlay's head
    from one table (`KYC.governor.shareWords`, compared for every governor
    and candidate and over `tests/fixtures/governor_share_words.json` on
    both clocks), the photograph only as the card shows it, the list cited
    and dated, after Election Day the past tense, the state's results and
    the race's result as far as this site has checked it (rule 107), the
    view the state page's overlay; each family in
    `o/` is swept only when its own source was read. Its review found
    every write-in's page cited to the printed list, which does not hold
    their name: a write-in is cited to the office's list of write-ins
    where it keeps one apart (`listFor`, `governor_share.list_for`).
    Built first on results-day data, a sitting governor's unfurl read
    "This office was on the Nov 3, 2026 ballot." and stopped, while the
    page and every candidate's unfurl said what this site said of the
    result: the governor's description carries those words too.

97. **The search answers what a reader types about government, from the
    data the page about it shows, and never guesses.** "governor", "Texas
    AG", "Secretary of Labor", "Travis County", "Texas House", "Fifth
    Circuit" and "Missouri Amendment 3" found nobody, or a challenger whose
    text held the word (GRID-07; the owner's request of 2026-10-19).
    `assets/kyc-search.js` reads such a query and answers above the cards,
    grouped by kind (offices, places and bodies, courts, ballot questions),
    each answer a link to the page about it: the state page's government
    section, an official's dialog, a court's page, a county by its Census
    code, a legislature's chamber, a committee's row in the Congress guide
    (`#committee-<code>`), a question on its state page
    (`#measure-<ST>-<n>`). Its data is what those pages read
    (`stategov.js`, `federal.js`, `measures.js`, the profiles' leadership
    posts, rule 68) and `data/search.js` (`kyc/search_index.py`) for what
    none of them holds: the legislatures by their own names
    (`government_maps.legislature_title`, the legislature page's title),
    the county maps' names, the guide's committees with their leads by
    `pages.committee_leads`, the tribal directory's governments. It is
    generated, signed, stamped and compared by `verify` (rules 18, 76), and
    loaded only when a query is typed; `measures.js` only when one names a
    question. An office says who holds it only where the state's page names
    them (`KYC.answers.namedHolder`, one test for the answers and the
    "Other officials" block), and its 2026 race only as the election
    office's list, labelled as such, with what a cited source says of the
    holder (rule 79) until the election, as the state page says it: after
    it, "Kay Ivey is not among the candidates for this office" spoke of a
    ballot already voted on. Nobody outside Congress becomes a profile
    (rule 27).
    A word is matched whole: "Proposition 50" is not Proposition 5, and
    "3.5%" in North Carolina's question title is not "Amendment 3". A short
    form readers write is read ("Calif.", "S.D.N.Y.", "Lt. Gov.", "CNMI"), but in
    the answers and the grid alike a two-letter code that is a word ("oh",
    "in", "va": `KYC.codeIsWord`, one table) beside another word is a state
    only typed in capitals or as its AP abbreviation ("Pa. governor", rule
    5), and changing only the capitals redraws
    them; the grid still reads a code typed alone, or before a district, as
    the place.
    "DNC" is not North Carolina's courts, "Doe" is not the
    Department of Energy (only "DOE" is), and "Mich" alone is a name being
    typed, not Michigan. No fuzzy match: "Govenor of Ohio" names nobody,
    since a near spelling can put one person's office on another (rule 3).
    A word too broad ("judge": 1,461 judges) suggests narrower searches; a
    local office ("mayor") says this site names no local officials and links
    the county pages, which hold a website only where the Census listing
    gives one and its check did not withdraw it (rule 78); "Texas county
    judge" is Texas's local offices, never Texas County, Missouri. A state
    legislature's leader ("Texas House speaker") is the chamber's page and
    the words that this site names no legislature's leaders. "Texas House"
    is the state's chamber and its U.S. House seats both: the answer says
    the cards are the latter. A seat's title before a name ("Senator
    Warren", "Rep. Crockett") is read off the query and ranks that
    chamber's sitting members by the name; it is never added to a profile's
    text, where "Con" typed on the way to a name matched every member. "Ohio
    delegation" and "Ohio congressman" ask who represents the state, so
    they list its sitting members alone (rule 27).

    The review of the first version found the answers saying what the site
    never read, each now refused and tested over every case in the data:
    Alabama's Supreme Court, whose site could not be read, was "0 members
    listed by the court" and its page "names no chief justice" (rules 19,
    57: it says why, as the state page does); Maine's and Pennsylvania's
    ballots, for which no official list was found, held "no statewide
    question called Question 1" (only a list read answers a question); the
    every-state list named Hawaii's acting lieutenant governor as its
    holder (the title the page gives is shown); Arizona's new lieutenant
    governor, on the ballot for the first time, was "no such office", and
    "33 on the ballot" sat beside "34 elect it" (one test, `onBallot`, for
    every count: rule 73); "DC governor" and "Puerto Rico attorney general"
    were titled as offices the page holds (rule 75); and a court the
    answers named was offered again as a judge sharing its name ("Court"),
    since a query the answers read drops surname-only namesakes. Notes that
    count the ballot are in the past tense from the day after the election.
    Measured on a 4x and 6x throttled phone, a keystroke costs what it did
    before (rule 45).

    The readers of PR #246 found more on main beside it, each asked now of
    every place the data holds and of a state the check makes
    (`testTerritoryFollowups`). A territorial court was answered with the
    directory's zeros (rule 82), and the District's and the territories'
    questions were "statewide" (rule 95). A territory was told of "A
    state’s own circuit courts" under its court of appeals, and that its
    "own highest court is on its state page", over a page that names no
    court: that is said only where the page holds one, and otherwise "This
    site names no members of Guam’s own highest court". "Virgin Islands
    counties" was answered "each state’s counties"; it says this site has
    no county page for the place. "Virgin Islands tribes" and "Ohio tribes"
    were offered "Tribal governments listed in" a place the BIA's directory
    lists none in, "each with its leader": the answer says the directory
    lists no tribal government with its office there, and only where the
    index holds the directory at all (rule 19). And "Guam delegate",
    "Virgin Islands delegate" and "Puerto Rico resident commissioner" found
    nobody, while "delegate" alone listed all six: a place whose one seat
    in the House has a title of its own (`delegateTitle`), beside that
    title's word or "delegate", is its sitting member alone
    (`SEAT_OWN_TITLE` in kyc.js; rule 27), and the line says whose seat in
    the place's own word, "Puerto Rico’s Resident Commissioner in the U.S.
    House". "Virginia delegate", "Maryland delegates" and "West Virginia
    delegate" are still those states' Houses of Delegates, "delegate" alone
    the answers' list, "Delegate Plaskett" a name, and "Guam resident
    commissioner" nobody's seat. Left as written, being true of every
    place: "Each state’s highest court is on its state’s page", "Each state
    elects two U.S. senators", "Each state’s House members are elected by
    district", "Every state legislature", the tribal page's "by state", and
    "Each state’s county page", which no place without one is sent to.

99. **On a phone a big state's races are rows, and a row says what its race
    says.** California's page was 92 screens once drawn, its district
    squares 13,900px down, every race's head repeating "Primary held June 2"
    and "Top-two primary" (VISUALS-15, measured at 390px, CPU 4x). Below
    1000px a state with more than four races opens with "Find your race"
    and folds each race to an `<h3><button aria-expanded>` row
    (`KYC.cards.raceRow`) over its section, which stays in the page as
    `hidden="until-found"` so find-in-page and the page's search reach it;
    the stylesheet's `[hidden]` rule exempts it, since `display: none` would
    hide it from find. A row's words come from the race's own helpers only:
    the holder clause its "Held by" line uses (`heldByWhat`), the open seat's
    badge (`openSeatWhy`), the vacancy record, each person's card words
    (`KYC.standing`), the results' unprofiled names, and the head's own count
    badge (rule 73); the unsettled are listed apart (rule 62).
    `rowProblems` in the render suite holds every row to its section on ten
    states, on the campaign clock and after Election Day. Every way to a race
    (a link, a square, the select, the lookup's answer) opens it; a turned
    tablet moves the borrowed parts, never redraws them. 1000px and wider,
    the page is as it was. The review found three things the rows made
    visible. The select named each district's holder from the frozen
    record, so on the January rehearsal it put Barry Moore on AL-1 after he
    went to the Senate; it now names whoever sits for that district, as the
    delegation does (rules 27, 67). The open seat's hover said "Byron
    Donalds is not on the November ballot", which rule 61 forbids; a
    holder out of the race now reads in their card's words, with the
    other office they are running for. And a smooth scroll past the
    delegation's cards (content-visibility) stopped every jump 500-950px
    short of its race, so every jump on the page now scrolls at once.
    The second phase (after Election Day) adds three things, each tested on
    the campaign clock and after Election Day. Once "Find your race" has
    scrolled away a bar under the header holds the same select (a copy of
    the block's, one list) and a way back; it is fixed, so showing it moves
    nothing, it grows the page's scroll-padding by its height so a jump
    lands below it, and it is not shown on a screen under 500px tall. The
    padding is set before a jump scrolls, by where the jump will leave the
    block (`barForJump`), never only once the observer sees the block go:
    its review found every jump made from the block or by a link (the
    select, a square, the lookup's answer, a `#race-` address) landing at
    the header's padding, and the bar shown a moment later over the top of
    the race; a jump back to the block takes the padding off first.
    Chips over the rows pick out open seats and races with no challenger
    on the ballot, in the race heads' own words on both clocks
    (`KYC.cards.raceFilterWords`: "Uncontested" over heads saying "No
    challenger on the ballot" was two names for one thing), and in their
    tense: from the day after Election Day the heads read "No challenger was
    on the ballot" (rule 63), and so does the chip - merged with the
    results-day heads, a chip in the present tense named a filter no head
    used over decided races. They are counted by the
    heads' own tests (`KYC.cards.raceFilters`, which the grid's chip uses
    too), with a live "Showing N of M races for Congress" line, and the button below it
    opens and counts the races shown ("Open these 4 races", never "Open all
    52" under "Showing 4 of 52"); the
    filter is in the address (`#/?races=open`), a jump to a race it leaves
    out shows every race again, and a search never brings one back. The
    race for governor (rule 91) is no race for Congress: the bar's select
    offers it where the block's does, its row opens it as a race's row
    does, and no chip counts or hides it (rules 27, 73; `filterPasses`
    leaves it alone). Merged with the governor cards, a chip hid it, and a
    jump to it under a chip put every race back. And a
    redrawn state's district page shows one plan at a time below 1000px,
    the 2026 plan first, drawing the other only when it is first switched
    to and keeping its markup while nothing it shows has changed (still
    one remeasure at most): Texas's 2026 map began 5,459px down and now
    begins about 550px down, with Find my district and the picker above
    it, the key and the zoom chips under it, and the moves folded below
    under a summary that is their heading's words in its tense ("Ran in a
    different district" from the day after Election Day).
    `testDistrictsPhonePlans` numbers every district of each plan, shown in
    turn, at 280px, on every redrawn state the district files hold (rule
    43). On a folded page the House delegation's cards
    fold behind its heading's balance and a "Show all" button, hidden until
    found, the senators open and every race row leading with its holder; a
    search naming a member, find-in-page and printing open them; the
    governor's card stays open under State government, never folded in
    with Congress's delegation. Whether
    rule 27 allows this was put to the owner, who approved it; it was the
    branch's last code commit, so a revert of it alone, and a rebuild,
    removes it.
100. **A legislator's portrait is the legislature's, named beside them,
    and a seat's file is dated before it is believed.** 1,022 of 7,323
    state legislators had no portrait (audit 2026-10-17, STATEGOV-13;
    the photo research of 2026-10-19): Open States stored none, a search
    thumbnail, or an address the legislature had since moved. Most
    legislatures publish one all the same. `kyc/legphotos.py` reads it
    only from a page or record the legislature serves for that member,
    reached by its own key for them or by chamber and district with the
    surname agreeing, and only where the legislature names them beside the
    image - the record naming the file (Montana's roster, New Jersey's
    `PictureText`, Indiana's lpid), the alt text with their given name,
    the file name with their surname, or the member's own key from the
    page's address (the file's own name, never a folder's: Florida keeps
    member-uploaded event photographs under a folder named by the member's
    id). A templated alt naming only a surname is no evidence: the Florida
    House alt-texts one album photograph with each page's member, so
    nothing is taken from an album or a gallery, and one file offered on
    two members' pages is neither's. The page is the member's own, for
    their chamber: New Mexico's sponsor code opens with it ("HFIGU",
    "SFIGU"), and five senators were read from their House pages, headed
    "Former Representative", until `legislature.chamber_of` read it. The
    words are kept as `evidence`, and `build` fails a shown
    entry without them, whose evidence does not carry the member's
    surname, off the legislature's host, or over the caps. A file keyed by
    the seat (Louisiana's `rep<n>.jpg`, Connecticut's `legpics/<code>`,
    California's `assembly_member_02.jpg`, Nebraska's `dist01.jpg`, and
    Missouri's Senate `Mosley13.jpg`, surname and seat together, which a
    successor of the same surname would inherit) can still be the predecessor's:
    it is shown only when the server dates it on or after the member's
    arrival less `SEAT_MARGIN_DAYS` (members-elect are photographed), and
    never while the file is unchanged since it showed someone else
    (`seatFiles`). Connecticut's Melissa Osborne is withheld that way: the
    file is from 2023 and her record from 2025. Only a rendition the source
    itself offers is taken - no image service (owner, 2026-10-19) - the
    lightest within 300 KB and 1,200 px where there is one. Where the
    legislature offers only heavier files (17 of Indiana's 30, most of
    Vermont's), they were left out until 2026-10-25; the first `legphotos`
    stopped its checks (a landscape frame, a seat file's date) at the
    weight, so they had never been checked as theirs. Now the lightest
    offered is taken, marked `heavy`, after every check any file gets (a
    seat file told apart by its first bytes and length, since its whole
    hash is not read), and shown as a smaller copy made here: 36 more
    legislators with a portrait (rule 101: the owner relaxed "no
    resizing"). A portrait the card shows, its or Open States's, that is
    over the caps is shown as that copy; a landscape frame is
    not a portrait (rule 38). `legphotos` reads no party caucus's pages
    (Michigan's only portraits are theirs), but a caucus's file Open
    States lists for its own member is shown credited to the caucus (rule
    87, the owner's decision of 2026-10-25), and no archived copy of a
    file the legislature stopped serving:
    Kansas's pages name a file that answers 404, and are read again each
    run so a restored file is shown. A host that answers nothing three
    times running (Maine's) is not asked again that run, and pages drawn by
    script (Georgia, South Dakota, Utah) are listed by the command as
    unread, never as unpictured (rule 8). Each card credits
    `Photo: <legislature>`, linked to the page, and so does an Open
    States portrait the legislature's own host serves: in Vermont's
    two-seat districts one card was credited and its neighbour, from the
    same folder, was not. The review of the first build found more:
    - A date is only a file's when the server keeps one. California's
      Assembly answers every `assembly_member_NN.jpg` with one deploy's
      Last-Modified (`UNDATED_SEAT_HOSTS`), and Louisiana's House rewrote
      some fifty seat files within twenty seconds on 2024-05-15, for
      members seated since 2016. Seat files a host wrote together
      (`batches`) date a file only when the copy fell near the member's
      arrival, and a shown seat file must carry the full stamp.
    - Kentucky keys its files by seat too (`house12.jpg`, Senate
      `senate137.jpg` for seat 37), and `seat_key` missed them; a chamber's
      word before the number is a seat now. A seat file is shown only for
      the chamber and district it was read for.
    - The legislature saying a member has left is not a photo problem:
      New Mexico's page for Andi Reeb is headed "Former Representative",
      Ohio's directory lists D.J. Swearingen's seat as vacant, and Open
      States seats both. Such a page gives no photograph, and `build`
      warns `legislator-not-seated` so the roster is checked (rules 16,
      51).
    - One file shown for two members fails the build, across runs and
      recipes, and an initial counts only when written as one: "A photo of
      Representative Smith" names no Andy.
    - The same holds of Open States's own files, which the credit above
      made the legislature's word: it gave Arkansas's Ashley Hudson the
      file the Arkansas General Assembly serves for Andrew Collins, and her
      card showed his face over "Photo: Arkansas General Assembly". A file
      it gives two members of one legislature is shown for neither
      (`statelegs.mark_shared_images`, in memory, never written to the
      cache), `build` warns `legislator-openstates-photo-shared`, and
      `legphotos` reads each one's own (PR #133 review). The credit names
      the hosts the legislature's pages name for its files
      (`EXTRA_PHOTO_HOSTS`: New Jersey's pub.njleg.gov, Ohio's
      legislature.ohio.gov), or a district's two cards disagree again.

101. **A heavy portrait is shown as a smaller copy made here, of exactly
    the photograph the page already shows.** The legislature pages drew
    every portrait straight from its host in a 56x70 box: the Oklahoma
    Senate's run 9 to 12.5 MB each (one chamber's list was some 300 MB on
    a phone), Connecticut's House Democrats' 4 to 8 MB, the White House's
    up to 3.5 MB (measured 2026-10-25). The owner's decision that day,
    "more content is better than strict rules", relaxes only what cost
    weight or coverage - rule 87's "shown all the same" and rule 100's "no
    resizing" - and nothing that guards whose photograph it is. So
    `photocopies` (`kyc/photocopies.py`) copies only an address a record
    already shows by a route the rules allow (a legislator's `image`, the
    White House's `photo`, an NGA headshot, an officer's `photo`, a
    justice's from the court's pages, a statewide candidate's, a profile's
    first portrait), never a Wikimedia file (rule 42): no new route, no
    search, no address built from a name. Hosting a copy is another act
    than linking a file, and the decision was for official photographs: a
    legislator's is copied only from the legislature's own host or a
    government's (`.gov`, `.mil`, `state.XX.us`; `photocopies.may_copy`)
    or the member's own party caucus's in `legislature.CAUCUS_SITES`
    where the card credits the caucus (`photocopies.caucus_own`, rule
    87), a profile's portrait (kind "person") the same way - a
    government's host, the legislature's, the caucus's, or an office's
    own - and a justice's or a statewide candidate's only from a
    government's host or the court's own (its roster's host) - a
    candidate shown the holder's office photograph as the holder's card
    is - never a news organisation's, a party's or a campaign's file.
    The first version copied four campaigns' portraits (Mary Silva's,
    Michael J. Quirk's, Mark Nair's, Jonny Larsen's) though this rule
    said it would not; they are drawn from their own host again, in a
    rendition it offers or at full size and said (`portraitHeavy`), and
    their copies were removed (2026-10-25). One walk of what
    `stategov.js` shows (`photocopies.stategov_photos`) serves the build,
    the checks and the weighing. Open States also lists news sites',
    campaigns', party sites' and image CDNs' photographs - the Chicago
    Tribune's, Gannett's, NPR's, Squarespace's - and the first version
    hosted 148 copies of them; those stay drawn from their own host, as
    before, and the build counts them. It weighs each with a
    ranged GET (HEAD lies, rule 51), one request a second to each host,
    and copies those over 300 KB or 1,200 px: the downloaded file drawn
    once in headless Chrome (`tools/make_photo_copies.mjs`, served to it
    from 127.0.0.1) with the browser's decoder and EXIF orientation, white
    under transparency, smoothing "high", scaled down - never up - to just
    cover three times the largest CSS box a page draws that kind in
    (`BOXES`, read back from `kyc.css` by the tests; phones are DPR 3), a
    JPEG at 0.86. Nothing is cropped, retouched or sharpened. A copy
    lives under `photos/` named by its own hash and is listed in
    `data/photo_copies.json` (hand-editable) with its original's bytes,
    pixels, sha256, ETag, Last-Modified and day read, and how it was made.
    It is never made again while the original's sha256 is unchanged:
    Chrome versions encode differently and the build must stay
    reproducible from committed files (rule 18). An original that changes
    is read again, and its old copy is withdrawn at once, before the new
    one is made and even when the file cannot then be downloaded (the
    first version kept it until a download succeeded), so no copy of a
    predecessor's photograph outlives its file (rule 100's seat files);
    the copy comes back only on the very same hash, as when a server's
    machines give one file two ETags. A copy is tied to the people it was
    made for, not only to its address (`copy.for`, a person's key: a
    legislator's id, a governor or officer by name, never a seat): a seat's
    file that passes to a successor kept showing the predecessor's copy
    under the successor's name until the address happened to be read again,
    up to two weeks, and January seats new members. A record not in `for`
    is shown the original, and its address is read again at once, whatever
    its age, whole and never on its validators; the copy becomes theirs
    only on the very same hash. A legislature's own photograph (rule 100)
    is copied only where this cache read the file `legphotos` weighed, the
    same length and day of Last-Modified (`photocopies.expected`), and
    `legphotos` tells a heavy seat file apart by its first bytes and its
    length, so one unchanged since it showed someone else is withheld
    (tested). One answering 404 or 410 twice is gone
    and its copy with it; a refusal, a reset, a truncated file Chrome
    cannot decode (two of Georgia's stop at exactly 1 MB) concludes
    nothing (rule 8), and Maine's host, which refuses this machine's TLS,
    is listed as unweighed, never as light. A run is a batch, oldest
    first, inside a time budget (rule 78) that counts Chrome's time too:
    the weighing stops early enough to leave the copy maker its share, is
    saved before Chrome starts, and the maker starts no job past the
    deadline. The refresh runs one after every step that sets a portrait;
    the people it reads are the last build's, so a campaign portrait first
    set in the same refresh is weighed by the next one. The record keeps
    its original and gains `photoCopy: {src, of, ofBytes}`; every page
    draws it through one helper (`KYC.photoSrc` / `photoAttrs` /
    `portraitSrc` / `copyOf`, from `KYC.siteRoot()` at any depth, stamped
    `?v=` with the copy's hash, rule 76), and a copy that fails to load
    gives way to its original (`KYC.retryOriginal`, one listener's word for
    every module's) - a White House photograph to the White House's own
    smallest rendition of it, never the heavy file - and every note on
    the page calling it a copy goes with it. The credit stays the
    original's, adding "a smaller copy made by this site of the original
    file (12.4 MB)", linked to it with its weight (`KYC.copyCredit`). An
    Open States portrait off the legislature's host credits no one: "Photo:
    from" a host, "as listed by Open States", copied or not - the first
    version printed "Photo:" and the bare host on its copies, read as whose
    photograph a CDN's or a newspaper's file was. A share page unfurls
    with the copy at its absolute address on the one hostname (rule 21).
    `verify`, `build` and `build --check` fail a file under `photos/` the
    manifest does not list, a listed copy missing or not its hash, one
    that does not record whom it was made for, one not its original's
    shape or not the pixels the manifest gives, a copy larger than its box
    or than its original, of a light or a Wikimedia file or a legislator's
    off a government's host, shown for another address or person than its
    own or without a credit; they count the originals still over the caps
    with no copy, and those not yet weighed, by kind. The first runs made
    1,557 copies; after the review's scope, 1,409 copies (1,383
    legislators', 15 of the White House's, 11 of campaigns') stand for
    originals that weigh some 2.4 GB, in 14.0 MB. 36 of them are
    legislators `legphotos` used to leave out as offered only over the
    caps, now checked as theirs and shown (rule 100). Merged with the
    nominees' portraits (PR #134) and the justices', attorneys general's
    and statewide candidates' photographs (PR #135), 1,402 copies stand
    (1,383 legislators', 15 of the White House's, 4 of campaigns'): ten
    campaign copies went, their profiles now showing a rendition the
    campaign's page lists, and no justice's or statewide candidate's
    photograph on a host this site copies from was over the caps; 35
    justices' (Photon's, a CloudFront's, Illinois's Azure storage) are
    drawn from their own host. The same day's photo
    research found five of the justices' official portraits on Commons
    older than the Court's current ones; the credit says the year
    Commons' `DateTimeOriginal` gives ("Official portrait, 2005"), read
    with the author and licence, and nothing where Commons names no single
    year (`portraits.year_of`, `judge_links.dated`); every other Commons
    photograph's credit now says its year the same way (rule 87). With
    the campaigns' four copies removed, the two Connecticut photographs
    refused (rule 38) gone with them, and eleven more legislators' made
    where the card now credits their caucus, 1,407 copies stand (1,392
    legislators', 15 of the White House's), for originals of some 2.4 GB,
    in 13.4 MB.
    An election office's guide that prints a candidate's photograph with
    no address of its own - Washington's voters' guide (base64 inside its
    JSON), Alaska's statement PDFs, Oregon's pamphlet (JPEG 2000 inside
    county PDFs), Utah's Voter Information Pamphlet (one PDF, a page per
    candidate for Congress) - is shown from a file hosted here, by the owner's same
    decision (official guides' photographs with no address of their own,
    hosted as unmodified copies, credited and sourced). `guidephotos`
    (`kyc/guide_photos.py`) writes it under `photos/`, named by its own
    hash, and lists it in the manifest's `hosted` table with how it was
    taken (`method`: "unmodified", the very bytes the JSON or PDF holds; or
    "decoded", for Oregon's, whose JPEG 2000 no browser draws: the
    reversible 5/3 coding decoded losslessly by `kyc/jpx.py`, standard
    library only, and written as a PNG with the codestream's hash and the
    decoder named - its pixels matched Chrome's own PDF renderer, PDFium,
    one for one on every photograph shown, 2026-10-25, and a test decodes
    one pamphlet codestream, kept in `tests/fixtures`, to the very pixels
    hosted for him), the guide's page
    and the JSON or PDF address, sha256, bytes, pixel size, the day read
    and whom it shows (`for`). The checks run both ways: a file under
    `photos/` the manifest does not list, a listed file missing or not the
    bytes or pixels it gives, an entry that does not say how, from where,
    when or for whom, a record showing a hosted file the manifest does not
    hold for it, or showing it with no credit, fails `verify`, `build` and
    `build --check`. Every page addresses it from the site's root at any
    depth (`KYC.photoHref`). Three over the caps (John Duresky's 4.2 MB;
    Dave Bronson's and Candi English's, over 1,200px) are shown as smaller
    copies made from that file the way every copy is made, at once by
    `guidephotos` rather than at the next refresh, and a copy that fails
    gives way to the hosted file; with them, 1,410 copies stand (13.5 MB),
    beside the 18 files hosted here. A decoded file's credit says this site
    converted it, as a copy's says it is one (rule 87). Of the 20 nominees and
    statewide candidates in the three states who showed no photograph on
    2026-10-25, 18 have one: Bill Hill's statement holds a CMYK JPEG no
    browser draws as printed (rule 24), and the pamphlet pictures no Jason
    Faler.

102. **A local question is the county's or the city's own words, and the
    page says which counties it speaks for.** Two days before the election
    every county page and Your ballot said local questions were "not listed
    here", over ballots that held ten City of Austin propositions, seven City
    of Los Angeles charter amendments and New York City's five questions. By
    the owner's decision of 2026-11-01 ("largest places first") they are
    listed for the 50 most populous counties, by the Census Bureau's Vintage
    2024 estimates: each county's own questions, those of districts that
    cover the whole county, and those of its cities of 250,000 people or
    more. They are a hand-edited cache, `data/local_measures.json`
    (`kyc/local_measures.py`), researched county by county from the county
    election office's or the city clerk's own sample ballot or list of
    measures, or the state election office's list of local questions - never
    Ballotpedia, news or another compilation, which were leads (rule 50) -
    and drawn by one implementation on the county pages and Your ballot
    (`KYC.localMeasures`, rule 12) from one file per state, loaded only where
    a county's questions are shown (rule 94). Being on .gov is not enough
    (rule 84): every source is on a host `overrides.LOCAL_MEASURE_SOURCES`
    names for that county, with its evidence (the .gov registry's row, the
    Census listing's address, the page that links it), or the state
    election office's own domain; a host stands for its own county alone,
    and for another only through an entry keyed on the one document's
    address its evidence names (the five Bay Area registrars' joint notice
    for Contra Costa and Santa Clara, Collin's ballot for Garland's
    precincts): keyed on the host, any Alameda page would have passed for
    Santa Clara. A question its own source marks withdrawn is not on the
    ballot: Sacramento's list printed "WITHDRAWN -- Measure F: City of
    Sacramento" over a question the first cache listed, its quote cut after
    the prefix, and the page told Sacramento's readers Measure F was on
    their ballot; `problems` refuses a question whose source's words say
    withdrawn or removed, and the city is `unlisted` on that page's words.
    A title is the question's as printed: Houston's "Houston Freedom Act"
    named the charter article the question adds, and Fresno's titles came
    from the same unchecked scans as their withheld texts, so each is null.
    "None" needs a document's own words (rule 19): a
    statement or a count of the questions (Clark County's "Number of Ballot
    Questions: 4 (2 state questions and 2 Boulder City questions)"), a ballot
    or list that says it holds every contest (Orange County, Florida's "shows
    ALL contests"), every ballot style read whole, or no county government
    (Middlesex) - which speaks of the county alone: the first page said no
    question "of Middlesex County or of a district covering the whole
    county" was on the ballot over a basis saying districts were not looked
    for, so the page says the county has no government to put one and that
    districts were not looked for. Words quoted as saying a list is whole
    are more than its name: Tarrant's "Districts in Election" was the PDF's
    title. A list that merely holds none - Los Angeles County's
    measures list for Long Beach, the NYC Board's for each borough's own - is
    `unlisted`: the page says what it lists and that this site does not say
    there is none; the first research read called four such lists "none" and
    five others not, on the same kind of document. A county whose office's
    site no script could read (Broward, Duval, Hillsborough, Maricopa's own,
    Chicago's Board) is "not found", with why, never "none" and never the
    news's list. A question whose text is a scan no text could be read from
    (Oakland's Measures EE and FF), or whose transcription no second reader
    has checked (Fresno's A, S and D, transcribed from scans; Mesa's four,
    read through a bot wall in parts), is listed with its title and says why
    its text is not shown, the transcription waiting in the record's notes;
    a text holding a symbol the file's text layer does not map (Riverside's
    and San Bernardino's "½¢") says so under it.
    A summary is said to be the office's printed summary. A city most of
    which lies in another covered county is drawn from that county's record
    (`elsewhere`): Dallas's Proposition A under Collin and Denton, New York
    City's questions under Queens, Manhattan and the Bronx. The page says
    where they are recorded, never why: "most of the city is in Kings
    County" was false of New York City. A ZIP code across two such counties
    draws a city once (75252 drew Dallas's and Garland's twice). A question of a
    district that does not cover the county (LAUSD's Measure SC, which
    amends the City Charter) is not listed, and every county's block says
    what is covered, beside the state's own sample ballot for the rest
    (`KYC.sampleBallotLine`, one sentence for Your ballot and the county
    pages, which take the link from the index); a state page's "not listed
    here" says where the most populous counties' are. The
    page never says what a yes or a no vote does, and is in the past tense
    from the day after the election, reading no result.

103. **A request says who sends it.** Nine readers and one tool (`courts`,
    `enrich`, `federal`, `judiciary`, `officers`, `official_photos`,
    `territorial_courts`, `vacancies`, `voting`,
    `tools/fetch_court_districts.py`) sent a desktop Chrome's User-Agent
    string, and two more sent one when a server refused the honest one:
    `legphotos` asked Indiana's IGA as a browser, and `photocopies` asked
    again as one after a 401, 403 or 406. A script
    dressed as a person's browser to be let in where scripts were not
    wanted is not this project's to send. By the owner's decision of
    2026-11-01 ("now") every one of them sends `kyc/agent.py`'s
    `USER_AGENT` - the project's name and its public repository, never a
    person's name or address, and no browser's product token (rule 12: one
    constant; `rollcalls` shares it) - and both fallbacks are gone. A
    refusal concludes nothing (rule 8): the reader keeps its last good read
    and says so, and a page that refuses every script is read by hand where
    a reader needs it (rule 57's way). Rehearsed the evening it changed,
    asked as this project: Indiana's IGA answered all 59 requests (28
    portraits, as before); 30 campaign sites of 30 read as before; the
    FJC, the Court and the territorial courts answered every request;
    state.gov, war.gov, usda.gov, commerce.gov, hhs.gov, transportation.gov
    and ed.gov refused (six of them had refused the browser's string too),
    while dol.gov, dhs.gov and odni.gov, unread as a browser, now confirm
    their heads; senate.gov's roll-call XML refuses this machine whatever
    the string; and vote.gov refused all 56 of its pages, as it had
    refused the browser's string the same morning. The rehearsal
    found where a refusal still read as a finding, each now refused and
    tested:
    - `federal` overwrote an office page's confirmation with "could not be
      read" (state.gov named Marco Rubio that morning): a confirmation now
      stands, dated (`read`) and marked `kept`, while the page cannot be
      read and the holder is the same, and ages into
      `federal-confirmation-kept` after `officers.KEPT_STALE_DAYS`.
    - `voting` called a 202, an empty body or a bot wall's page "live", and
      a name this machine's resolver could not find "dead": Montana's
      three links (every mt.gov name failed here; dns.google answered)
      would have left its page. A success that says nothing is "unknown"
      (`agent.walled`), and a name is gone only where dns.google and
      Cloudflare say so too (`voting.gone_everywhere`, rule 35).
    - `judiciary` checked the justices' portraits with HEAD, and a
      challenge's 200 of HTML would have withdrawn all nine: it reads the
      file's first bytes, and a refusal, a 202 or a wall's page concludes
      nothing; a portraits page that says nothing keeps the last.
    - a territorial court's challenge page read as a court naming no
      judge; it keeps the last roster.
    - `enrich` and `localsites` took a firewall's 406 or a geographic
      block's 451, a 404 at a bot wall's host after a redirect, or a wall's
      page as a verdict on a campaign's or a government's site; each is
      inconclusive now, after the spam and parking tests (a parking chain's
      "Security Check" is still parking). `official_photos` and
      `photocopies` read a 404 at a bot wall's host the same way. Only a
      wall's own host (`agent.WALL_HOSTS`: Radware's perfdrive.com,
      DataDome's captcha-delivery.com): the first fix excused a 404 from
      any other host, so a lapsed campaign domain sent to a registrar's
      "not found" page would have stayed linked as safe (PR #185 review).
    - A wall's page is known by the document's own first title, never an
      inline SVG's, and a phrase an ordinary page might open with ("One
      more step", "Not allowed", "Security Check", "Access Denied") only
      as the whole title or beside a wall vendor's name: "One more step to
      register to vote" would have made a state's lookup "could not be
      confirmed".
    - `legphotos` counted the members of a state whose read failed as
      nobody asked; they are counted as kept, and Indiana's read that
      concludes nothing raises `Unread` and says the last entries stand.
    One test says what a wall's page is (`agent.walled`, beside
    `officers.says_nothing`). `tests/test_agent.py` fails on a browser's
    product token in any User-Agent string in `kyc/`, `tools/` or
    `.github/`, on a module constant that would send one, and on a headless
    Chrome told to pose as another (`setUserAgent`, `--user-agent`), as CI
    greps for `onclick=`. The headless Chrome readers (`courts`' browser
    recipes, `enrich.render_portraits`, `members`) send
    Chrome's own headless string and pose as nothing else. The readers that
    already said who they were keep their strings; "Mozilla/5.0 (compatible; ...)" is the crawlers'
    convention and names no browser.

104. **The Congress an election chooses is counted as far as it has been
    called, never projected, and is never shown as who represents anyone.**
    From November 4 a reader asked how many seats each party had won in the
    120th Congress, and the site counted only who sits (the owner's request
    of 2026-11-15: "we should find a way to represent incoming
    congress/electected on main site map also", "same for projectected 120th
    congress count"; he took the recommendation to count the seats elected
    so far, never a projection, rule 40). `kyc/incoming.py`
    writes `kycBuildMeta.incoming`: the Congress it is
    (`cycle.electing_congress`, never typed), the results' as-of day, and
    for each chamber and each state the called winners by party - only a
    person the results mark `elected` for that race (`raceStatusRace`, rule
    63) or a winner the page names with no profile, by the party it gives
    (`otherElected`, `otherParties`; one with no party, or two winners in
    one race, stops the build) - the Senate's seats not on the 2026 ballot
    by the party of the senator who holds each now (`record.seated`, by
    state and class; a seat nobody holds is vacant), and the rest "not yet
    called as of" the day the results were last read, a claim about this
    site (rule 19), those the results send to a December round said apart
    with its day (`rounds`: Louisiana's open primary's is its general
    election, Georgia's a runoff). It is a count and not a forecast (rule
    40): a projection would guess the races nobody has called. The DFL's
    winners are Democrats; an independent is never folded into a party; the
    delegates are apart from the House's 435 voting seats, and Puerto
    Rico's Resident Commissioner, not up in 2026, is a seat not on the
    ballot. A state has two Senate seats (three races for them stop the
    build) and no more senators than its seats not on the ballot; the seats
    not on the ballot and the Senate's races must be 100, which only a race
    counted in no state's two can break (a place outside the fifty); the
    House's races its 435 voting seats, and the House's squares the 2026
    map's districts (`tile_problems`), or the build stops - in `build
    --check` too (`incoming-count`). Each state's step in the elected view
    (all R, a D majority, split) is worked out in the pipeline over every
    way its uncalled seats could be decided (`decided_step`): Texas with
    five uncalled is a Republican majority whatever they decide, and
    Georgia with twelve, like any Senate state with a race not yet called,
    is "not settled in the results this site read" - its key and hover say
    the seats not yet called as of the read's day could change it, never
    that the election is undecided (rule 19). A Senate state with a seat
    vacant is "one seat or both vacant": one Republican beside an empty seat
    was keyed "Both Republican" (PR review), and so is the Now view's: a
    state's two seats, one nobody sits in vacant, are stepped by the same
    helper (`summary.by_state`'s `senateStep`, by `incoming.senate_step`,
    rule 12), with the same key - the Now view drew one senator beside an
    empty seat as both of that senator's party. It is shown from the day
    after Election Day on the reader's calendar until the Congress it counts sits (the record phase,
    when the build sends none and the page shows none, `KYC.incoming`);
    from then the normal view is that Congress. One count, one bar
    (`KYC.balanceBar` with `basis: "elected"`, rules 12 and 73): the
    sidebar's U.S. Congress block draws it under today's bars on every page
    that carries one, with when the members-elect take office and that the
    counts above are who sits; the map's Senate and House views - the map
    and the House's squares - switch between "Now" and "The 120th
    Congress, as called" at their own address (`congress=elected`,
    `KYC.router`), and the 2026 races view stays as it is. The count is
    titled for what it is, "The 120th Congress, as called so far" (the
    sidebar's heading, `KYC.incomingWords.title`, and in short forms of it
    the map's panel and hovers, and its bar, "Senate, as called so far",
    beside the switch that names the Congress), never "Elected to the 120th
    Congress so far": most of the Senate's count
    is senators in seats not on the 2026 ballot, which the Senate bar's note
    and spoken count say apart. A seat not yet called is a grid of
    its own (`--pending-fill`, `--pending-grid`; `bb-pending`, `ht-pending`
    and the map's `pending` pattern), never the dots of a seat on the
    ballot, the diagonal hatch of split and none, or vacant's outline (rule
    88, `testColourVision` in all three themes), and a state with seats not
    yet called has a dotted outline (`is-pending`), never the special
    election's dashes; words give every count. Both marks, and a picked
    state's solid line, are drawn in screen pixels (`vector-effect:
    non-scaling-stroke`, their width and dash in px), and each key draws the
    mark's own width and dash on a 1:1 SVG: in map units the 975-wide map
    drawn 344px wide on a phone made the dotted outline 0.7px, a hairline
    beside the state's border, and the picked line thinner than a special's
    dash (rule 88). On a laptop every line above the map comes out of its
    height (PR #111), and the elected view's switch, its three lines of key
    and the bar's long title beside the switch drew Texas 36px tall at
    1280x800 and 1366x768, its labels heaped into callouts and the bar a
    stub: the keys are short ("A race not yet called as of Nov. 14,
    2026", "Seats not yet called as of ... could change it", "Dotted: some
    seats not yet called"; the day stays in the bar's note), the bar's
    title names the chamber, and the map page keeps the map at 300px and
    lets its column scroll (`.map-body .map-stage`, `.map-body >
    .app-main`; Texas 87px at 1280x800, the Now view's 89px). Measured over
    CDP with a real wait: a virtual-time screenshot catches the map
    mid-layout, unfilled and heaped, on main as much as here. A square's
    title names its winner, its December round or the day the results were
    read. The
    state's panel leads with when its members-elect take office and that
    until then the Now view shows who represents it (rule 27; its button is
    the way back) - never that they "are not who represents" it now, which
    was false over Jon Ossoff, Georgia's one senator-elect, re-elected, and
    over 61 state-chamber panels holding a sitting member among the
    members-elect (PR review) - and where none of its seats on the ballot is
    called yet, that none is as of the read's day, with no members-elect
    sentence over nobody (`electedLead`: Louisiana's House); then its
    members-elect, its senators whose seats were not up, and its races not yet called with their people split as every race
    view splits them (`KYC.cards.racePeople`, then `KYC.stillRunning`, as
    Your ballot does, rules 12 and 73: a second split of its own listed
    Mike Collins, who ran for the Senate, under GA-10's uncalled race) in
    their status words (`KYC.standing`). A part with no seat on the 2026
    ballot has no members-elect, and its holders do represent it now: the
    panel and hover say its seats were not on the ballot and are counted by
    who holds them ("Puerto Rico’s seat in the U.S. House was not on the
    2026 ballot"), never "not who represents Puerto Rico now" over its
    Resident Commissioner. From January 3 on the reader's calendar, while
    this build still counts the Congress that sat (rule 66), the words are
    the past tense and say this site has not yet read the new Congress's
    membership, never "until then" (`KYC.incomingWords.until`). The seats
    state by state are the map's alone, so they come with the index the map
    loads (`incomingStates`, rule 94), and the build's figures every
    sidebar loads keep the chamber totals. The figures' unit tests make every
    case (a runoff, an uncalled race, a winner with no profile, the DFL, an
    independent, a vacant seat not up, a special election, the territories,
    a step the uncalled seats cannot change and one they can), and the
    render suite asks the page on the post-election clock, the campaign
    clock (none of it, and an address asking for it shows who sits) and the
    record phase (`testIncoming`).

105. **A person on two cards says so on both, and only an id says it is one
    person.** Amy Klobuchar's profile said nothing of her card on
    Minnesota's list for governor; Janet Mills's card as Maine's governor
    nothing of her profile as a candidate for the Senate; J.D. Vance's row
    among the members who left this Congress nothing of his dialog as Vice
    President; Peggy Flanagan's line as Minnesota's lieutenant governor
    nothing of her profile as its Senate nominee; Gina Hinojosa's card for
    Texas's governorship nothing of her seat on the legislature page. Each
    card was drawn from its own source and a reader on one did not learn of
    the rest (the owner's request of 2026-11-15, "overlap cards for people
    who have both congress and governor, cabinet, judge, info"). So
    `kyc/identity.py` makes every card a node - a profile, a departed
    member's row, the President, the Vice President, a Cabinet officer or
    one who left this term, a federal judge (by the Wikidata item carrying
    their FJC id, rule 82), a governor, a candidate on the election office's
    list for governor, a lieutenant governor, attorney general or secretary
    of state, a state legislator - and joins two only by:
    - an id both records hold: a bioguide id (a member's profile, a departed
      row, a candidate's `member` from an evidenced `OTHER_OFFICE_NOMINEES`
      entry, the history cache's `bioguide`, which congress-legislators
      gives for the record's own Wikidata item), a Wikidata item (the item a
      record's corroborated offices were read from, a governor's NGA
      cross-check, a departed member's from legislators-historical, which
      `departed.build` now keeps) or an FEC candidate id - and only where the
      two names agree (`names_agree`: a surname in common and the first given
      name of one among the given names of the other, in any form the
      records' own sources write - a member's aliases, the FEC's filed name,
      the list's printed form and an evidenced `STATEWIDE_NAME_FORMS`
      entry; initials run together are a name, "J.D." is "JD", a lone
      initial is not). An id whose records name two people is withheld and
      warned (`identity-names-disagree`), never shown, and so is one id on
      two states' cards for governor or their offices
      (`identity-states-disagree`);
    - for an office no id ties, two sources: the state officer's card names
      the person by rule 56's test (`officers.names_holder`) and the
      person's corroborated record of offices (rule 69) holds that very
      office open in that state (`office_in_state`: its `where` the state,
      or with none the label naming the state in the office's slot; never a
      deputy's, an assistant's, an acting or the U.S. office);
    - for a legislator, rule 24's legislature join
      (`nominee_photos.legislator_for`), the one test (rule 12).
    A name alone joins nobody (rules 3, 17, 25): two cards of one name in
    one state that nothing ties are a warning (`identity-look-alike`) - on
    2026-11-15 Jocelyn Benson, Christi Jacobsen and Marty Jackley, whose
    records do not hold the office their officer card names (a person's
    entries settle them now) - and link nothing; so is everyone who looks
    like a member of their own state's legislature that rule 24's join does
    not tie, in one line (`identity-legislator-look-alike`: 54 that day, the
    Speaker and Louisiana's Representative Mike Johnson among them, and
    Shevrin "Shev" Jones, whose record holds the Florida Senate seat the
    roster gives "Shev Jones"). A person settles a pair either way in
    `overrides.IDENTITY_JOINS`, keyed on both cards' keys as the warnings
    name them, with the evidence and the day: one person joins, a namesake
    is silenced; an entry with neither is an error, and one naming a card
    the build no longer makes, one the records now join themselves, or a
    namesake an id joins is a warning (`stale-identity-join`,
    `identity-join-contradicted`). A governor's own entry on their office's list is the same card
    (rule 91), and a member's candidacy profile cross-links itself (rule
    30): neither names the other twice. Each record gets `also`: the other
    roles in their own cards' words, written here and never on the page
    (rules 1, 12) - a profile's seat in words and where they stand
    (`share`'s mirror of `KYC.standing`, rule 96), a governor's office and
    since when, a candidate for governor's "On the Nov 3, 2026 ballot for
    Governor of Minnesota" and from the day after Election Day "Was on ...",
    or the race's result where this site has checked it and it names them
    ("Elected Governor of Minnesota on Nov 3, 2026", rule 107), an officer's title and place in its own
    words (rule 75), a departed member's own row's "Former U.S. Senator from
    Ohio; congress-legislators ends the term on Jan. 9, 2025" (that day is
    the source's, said as its: "Left the U.S. Senate on Jan. 9, 2025"
    stated it as the day he left), a judge's latest seat on the court whose
    file is read and their service in the dialog's words (rule 82) - each
    with the address
    that opens that card from the site's root, the view that opens it in
    place on a page that draws it, and its share page. `KYC.alsoHtml` draws
    the line on the profile card (outside its button, as the contact link
    is) and dialog, the governor's card, race and overlay (the state page,
    the map's panel, the Governors view), the officers' rows, the federal
    page's cards and the officials' dialog, a legislator's card, and the
    search's rows and answers, choosing the tense on the reader's day; the
    share pages say it in plain text (`identity.share_html`). A profile
    link is the only one a governor's card holds, and only in this line
    (rule 27): the card is still no profile and is counted nowhere (rule
    73). A profile's dialog closed because its line opened a governor's
    overlay leaves that address standing (`KYC.router.clearProfile("profile")`):
    clearing any dialog's address, it took the reader Back to the profile.
    An official's or a governor's service in Congress that no card here
    holds (Sean Duffy, Kelly Ayotte) links its Biographical Directory page
    by the bioguide id congress-legislators gives for the record's own item
    (`congressBio`), never a name. Each card keeps its own sources, words
    and photograph: none is borrowed, and the build's info line
    `identity-photo-differs` lists the joined people pictured on one card
    and not another, for a decision. State justices and the candidates for
    the other statewide offices are names in a list with no record of their
    own, and are joined to nobody until they have one.
    Its review found more, each now refused or said, each with a check made
    by undoing it. The history cache's bioguide joined whatever item its
    entry was read from: a stale entry (rule 69's `history-stale`) would
    have tied a challenger named Scott Turner to the Secretary of Housing,
    so it counts only where the entry's item is the record's own and, for a
    profile, was read from the article it links (`identity-history-stale`
    otherwise). A surname and an initial joined "John James" and "Jane
    James" on one item. A row with no `where` was read as the card's own
    state, so "Oklahoma Attorney General" was Texas's. And a governor's or
    an officer's role did not end on its card's clock: in January Ken
    Paxton's dialog said "Attorney General of Texas" beside the officers'
    row saying the term the 2026 election chose had begun. Where that term
    has a day the state's law gives and the roster's holder was not on the
    ballot for it (`termBegins`, `outgoing`, rule 84's January sweep), the
    role carries the day (`ends`, `endsRead`) and its past-tense words
    (`ended`: "Was Attorney General of Texas, until the term the 2026
    election chose began on Jan. 1, 2027"), read on the reader's day by
    `KYC.alsoHtml` and on the share pages' day as the governor's share page
    reads its own. The map is held to the same rule. An office whose new term
    has begun on the reader's day while the roster still names the holder
    who was not on the ballot for it is drawn "not stated" in the vacant grey
    in the Governors and the officers' views. Its hover is that view's words
    and `pastTermText`'s sentence, its badge is the legislatures' short words,
    and a key row explains it (`KYC.stategov.look`, `rosterBehind`); it is
    never drawn in the outgoing holder's party. On 2026-12-07 Alaska's
    governorship passed to the governor the 2026 election chose, and the
    Governors view, reading the National Governors Association's roster of
    that day, still drew it Republican under "Gov. Mike Dunleavy". So no
    party's hold on both branches is stated from such a governor either
    (`trifectaWithheld`): the Trifectas view draws the state in the same grey,
    its hover saying whether one party holds the governorship and the
    legislature is not stated here, with `pastTermText`'s sentence; the state
    page's paragraph and its glance box say it in words, and the glance box's
    governor line carries `pastTermBrief`, never the roster's name alone as
    who governs. A chamber's own lag is said first (rule 106), and the key's
    one grey row names whichever roster may be behind, or both.
    Its re-read found more, each now refused or said, each with a check made
    by undoing it. In the record phase a candidate's open offices are said
    to have been open when the record was read (`openWhenRead`, rule 69),
    no longer `current`, and on the January rehearsal Phil Weiser's, Aaron
    D. Ford's, Alan Wilson's, Juliana Stratton's and Chuck Gray's lines
    vanished on January 3, each pair reported as a look-alike the build had
    settled the day before: a row open when read for that very office joins
    while the officer card, read every day, still names them, the role
    keeping its `ends`, and such a pair is never a look-alike. A curated
    row's id (`otherIds`) is one of the filings folded into a seated
    winner's profile (`record.filing_ids`), or Juliana Stratton, Illinois's
    Senate winner from the curated row CAND_33, lost her record of offices
    on January 3 and her line with it; and the history cache's bioguide is
    read under those filings too, or Colin Allred's TX-33 profile and his
    Senate filing, sharing only an item, became a pair to warn. An officer
    card names a person by any form of the name their record's sources
    write (rule 56's test of each), and a record holding the office beside
    a card of that surname under another given name is warned
    (`identity-names-disagree`): the rehearsal's "Margaret Flanagan",
    Minnesota's Senate winner, beside the card's "Peggy Flanagan" was
    silent, neither joined nor said. A winner
    seated since Election Day whom the roster still lists in the seat rule
    24 tied them to as a candidate is the roster's lag (rules 16, 51, 100),
    said apart and linked to nothing (`identity-legislator-roster-behind`),
    and so is a pair an evidenced entry says is one person whose
    legislature now seats someone else (`behind`, in the legislature's
    words). A Wikidata item alone joined two profiles: a challenger's item
    is their ballot page's article's (rule 33), which a namesake's can be,
    and the namesake took on every role of the member's item. Two profiles
    are joined by an item only where they share a bioguide or an FEC id as
    well; otherwise the pair is warned (`identity-item-shared`: Randall
    Terry's NJ-7 and VA-7 filings) and the item joins neither to anything
    until an entry says they are one person, and then they name each other:
    "one card, no line" is only for the two profiles the dialog cross-links
    itself (`cross_linked`: `alsoRunningId`, `incumbentId`). An id shared by
    a state's card and a card of another state, a profile's or a departed
    row's, is refused whatever the id (`identity-states-disagree`). Each
    holder of an id was compared only with the first, so a first holder
    whose name disagreed kept two true holders apart; every pair is asked.
    A legislator's role names the chamber as it names itself where its own
    site gives another name than the state's and the chamber's
    (`legislature.CHAMBER_NAMES`, the page, its title's words and the day:
    "New York State Assembly", "California State Assembly"; the legislature
    page's panel reads the same name, `chamber_head`), an at-large seat is
    rule 96's seat words ("the U.S. House in WY-AL", never "in Wyoming (at
    large)"), and a legislator's share link opens their district. The map's
    Senate and House panels draw the line under a member's own row, outside
    its button (Klobuchar's row said nothing of Minnesota's list). On
    2026-11-15 this project's reader (the owner's agents, kyc/agent.py's
    `USER_AGENT`) researched eight pairs, and on 2026-11-17 opened every
    source again and settled them in `IDENTITY_JOINS` - an agent's reading on
    its day, quoted, which no person has yet looked at; an entry is "a
    person's word" only where a person read it, and says so: Jocelyn Benson (her card's own
    item and its article give the office the item labels "Michigan
    Department of State"), Christi Jacobsen (the state's candidate list
    prints the site her FEC committee pays for; her record came to hold the
    office, the records joined her themselves, and the entry went on
    2026-12-08 when the build called it stale), Marty Jackley and Mike
    Simmons (the sites their committees filed, and the office's or the
    General Assembly's own page) are one person each; Shevrin Jones and
    Angie Nixon are, but Florida's Senate and House now seat Ashley Gantt
    and Audrey Gibson (`behind`); the Speaker and Louisiana's Representative
    Michael T. Johnson, and Rep. Robert Garcia and Assemblymember Robert
    Garcia, are two people each. An entry copies no telephone number or
    mailing address (a test holds every one to that); the 49 legislator
    look-alikes the build reports that day wait for a person.
    Its third reading found more, each now refused or said, each with a
    check made by undoing it. From January 3 Marty Jackley, seated for
    SD-AL, read "Also on this site: Attorney General of South Dakota" with
    no end, by his entry, and Juliana Stratton's and Chuck Gray's lines
    named offices whose terms end on January 11 and 4, after their seats in
    Congress began, while a seated winner's legislator card was the
    roster's lag: a member of Congress sitting now (`record.seated`) whom
    a state officer's card still names, its role carrying no end or one
    after the day their term began (`term_start`), is the officer roster's
    lag in the same way, said apart (`identity-officer-roster-behind`) and
    linked to nothing, whether the join was the record's or a person's
    entry. A seated winner Congress's record names otherwise ("Christopher
    M. Rabb", "Joshua Turek", where the roster writes "Chris Rabb" and "Josh
    Turek") was in neither report: the seat they held as candidates is
    asked under every form of the name their record's sources write and the
    title of the article it links, and that very seat is the roster's lag
    whatever the names say; a seated winner no such seat ties is a
    look-alike for that reason, never "not a candidate". And a court's page
    is known by its container (`#federalContent`'s `data-court`, as the
    officials' dialog reads it), never the body, which carries none: read
    off the body, a court's page counted as the federal page, so an
    official or a justice opened in place there and the court's own judges
    never did.
    Its final review found more, each now refused or said, each with a
    check made by undoing it. The seated test was asked of the pair a join
    made, not of the person, and three paths went past it: an evidenced
    entry joining a seated winner to a legislator's card, a governor's card
    joined by an item to a seated member (a governor's role has no `ends`
    where `terms_begin` keeps a gap), and an officer joined by its record
    to a candidate for governor whom an entry then joined to a seated
    member. So after every join one pass asks each person holding a seat
    in Congress now (`record.seated`): every governor's, officer's and
    legislator's card of theirs whose role carries no end, or one after the
    day their term began, is withheld - its joins undone, the person's other
    joins kept - and said in `identity-officer-roster-behind` (a
    governor's or an officer's) or `identity-legislator-roster-behind` (a
    legislator's), with the joins that made it, never also a look-alike. A
    legislator's role had no end at all, since this site recorded no
    legislature's day its new term begins: Mike McGuire's California Senate
    seat (its district on the 2026 ballot; he won CA-1) would have read
    "Member of the California State Senate, district 2" after December 7,
    when California's new term begins, and Jasmeet Bains, who lost her race
    for CA-22, "Member of the California State Assembly" for as long as
    Open States lists her - the legislature page's own lag, copied onto
    profiles, governor cards and share pages. Rule 106's table now gives it
    one (`identity.legislator_term_end`): where the member's district was on
    the 2026 ballot (`districts[d].up`), the chamber has a day
    (`termBegins`) and no person has recorded its roster caught up
    (`rosterBehind`), the role carries `ends` (the term's first certain
    day), `endsRead` (the roster's read) and `ended`, "Was a member of the
    California State Senate, district 2, for the term that ended when the
    new term began on Dec. 7, 2026 ...; the seat was on the Nov. 3, 2026
    ballot", read on the reader's day as a governor's is: it says the term
    the roster's listing was for, never that a re-elected member left or
    who won. Where the chamber's day is a gap the limit is said: each joined
    legislator whose district is on that ballot while another of their
    cards shows a 2026 run for another office, a filing for Congress or the
    list for governor, is a warning (`identity-legislator-term-unknown`,
    with the chamber and district; it replaced
    `identity-legislator-term-ending`, which named every chamber's), for a
    person to read the state's law into the table. A district of more seats
    than one up (West Virginia's Senate) may not be theirs.
    Janet Mills's governor role keeps its gap: Maine's day is a
    `terms_begin` GAP (maine.gov answered this project's reader CloudFront's
    "Request blocked"), so her profile's "Governor of Maine" carries no end
    and would stand after Maine's inauguration until the NGA's roster
    changes, as her governor card does - unless she is seated in Congress,
    when the pass above withholds it; a person reading Me. Const. art. V,
    pt. 1, s. 2 into `terms_begin` gives it `ends`. And Back from a profile
    a governor's overlay's line opened left both dialogs open on the grid
    and the map (main's too): the overlay's own route handler, and theirs,
    close an open profile first (`KYC.profile.close({ routed: true })`),
    leaving the history as it stands and the overlay's scroll lock held.

106. **A legislature's new term begins on its state's day, and a roster
    that has not caught up is said to be behind, never shown as who sits.**
    The legislators this site shows - the legislature pages, the state
    pages' chamber counts and control (rule 54), Your ballot's seats, Find
    who represents you, the search - are Open States' (`statelegs`), which
    seats members-elect only when it next updates, often weeks late, and
    nothing on the site knew when any chamber's new term began. On
    2026-11-15 the Florida Senate listed "Senator Ashley Viola Gantt" in
    District 34 and the Florida House's 2026-2028 list held Audrey Gibson in
    District 13, while this site, its roster read 2026-11-17, still showed
    Shevrin Jones and Angie Nixon there as sitting: Florida's members "take
    office upon election" (Fla. Const. art. III, s.15(d)). Alabama's,
    Delaware's and Nevada's begin the day after the election, South
    Carolina's House the Monday after it, Idaho's, North Dakota's and
    Pennsylvania's on December 1, California's on the first Monday in
    December (art. IV, s.2(a)(3)), Alaska's on the third Tuesday in January
    (AS 24.05.080, the law the constitution's "unless otherwise provided by
    law" leaves room for), most in January. `kyc/legislative_terms.py` is
    `kyc/terms_begin.py`'s table for every chamber `ballot2026` puts on the
    ballot, in its shape: the provision quoted from the state's own
    publication (never Cornell, Justia or a compilation, rules 48 and 50),
    read as this project (rule 103) on its day, the rule counted on the
    calendar and counted again by `check` (`("election", 0)`, the election
    day itself, begun for certain only from the next day as a noon term is;
    `("election", 1)`, the day after), "on" or "by" (Colorado's term begins
    with a session that meets "no later than the second Wednesday of
    January"); a hold-over clause gives no day; a staggered chamber's record
    is of the seats on that ballot. The build fails on an entry without its
    words, address or day, words that are not a quote's, a day the rule does
    not count, a compiled host, and a chamber on the ballot with neither a
    day nor a gap (`stategov.build`). Read 2026-11-25, and every quote found
    again on its page by a second read that day (the PDFs through their own
    text): 57 chambers dated (55 on a day, 2 by a day) and 31 gaps, each
    with why and the address a person should read - refusals and pages
    drawn by script (Georgia's Cloudflare challenge, Indiana's, Maine's,
    New Hampshire's, Oklahoma's Sucuri check, Tennessee's, West Virginia's
    timeout, Arkansas's missing official copy) and provisions that name no
    day (Arizona, Illinois, Missouri, Nebraska, South Dakota, Vermont,
    Wisconsin, Wyoming). California's leginfo answered one read and a
    Cloudflare challenge the next. A gap is no day, and no claim either way:
    from the day after the election its chamber says only that this site
    has not read the day, so it cannot say whether the roster still lists
    members whose terms have ended (`termUnknown`,
    `KYC.legislatureTermUnknownText`, linked to the provision to read where
    the gap names one), and its majority stands, since nothing shows the
    roster behind. Nothing in Open States' records dates a member's
    term (its people carry no dates), so a later read is no proof of a
    caught-up one: a chamber's roster is behind (`rosterBehind`) until a
    person records that the roster read on or after the term's day lists
    the new term's members (`overrides.LEGISLATURE_ROSTERS_CURRENT`, with
    what they saw, the chamber's own roster and the day; `current_problems`
    refuses one without them or of an earlier read). From the term's first
    certain day on the reader's calendar (rule 84), every page that shows
    the chamber says, beside its counts and members, that members elected on
    Nov. 3, 2026 took office then, citing the law, and that the roster this
    site reads (Open States, read on its day) may still list members whose
    terms ended then, and how many of its seats were on that ballot
    (`KYC.legislatureLagText`, one implementation for the state page, the
    legislature page, Your ballot and Find who represents you); each member
    of a seat on that ballot is marked as listed from before the new term
    (`KYC.legislatureSeatLag`, badged by `legislatureSeatLagBadge`; "may
    have been on", and its new term begun "if it was", where the record
    names no district: Montana's Senate told every seat its term had begun),
    never as who sits now; and no majority, trifecta, coalition note or map
    colour is stated from it (`legislatureControlWithheld`, and one wording,
    `withheld()` in kyc-stategov.js, for the map's hover and badge, the
    state page's paragraph, its glance box and the directory of
    legislatures: the branch's review found the glance box saying
    "Republican trifecta" and the directory "Republican majority in both
    chambers." under rows that stated none; the map's Legislatures and
    Trifectas views draw it "not stated" in the vacant grey, with a legend
    key). A seat on that ballot in a special election for the rest of a term
    has no new term, and the law does not say when its winner took office:
    the chamber counts such seats apart (`specialSeats`, from
    `legislature.special_numbers`, the clauses the map's district marks
    read), its sentence calls the others regular, and the district says a
    special election was on that ballot and names no day ("May be listed
    from before the special election"); Hawaii's Senate read "13 of its 25
    seats" beside district 19's special. Nothing names a winner: this site reads
    no state legislative result. `validate` warns of each chamber past its
    day with its roster behind (`legislature-roster-behind`, eleven on
    2026-11-25) and of every gap (`legislature-term-unknown`), never an
    error (rule 8). The overlap cards' "Also on this site" lines (rule 105)
    take the same day: a legislator's role whose seat was on that ballot
    ends on it (`identity.legislator_term_end`, its words in the past tense
    from then on the reader's day, naming no winner), and a joined
    legislator in a chamber whose day is a gap is
    `identity-legislator-term-unknown`. Tests make the chambers they
    test - a term the day after the election, one in December, a "by" day
    in January, a gap, a roster behind and one recorded caught up - on four
    clocks (`testLegislativeTerms`), and each check was undone in turn and
    failed.

107. **Who was elected governor is read as Congress's results are, against
    the election office's list, under the office's own law, and a call not
    checked against the jurisdiction's own count waits.** From the day after
    Election Day every surface said "this site names no state winner" over
    39 races whose results were published, and the owner asked for the
    governors-elect on the map. Phase 1a reads them, and phase 1b (below)
    shows them: `kyc/governor_results.py` writes `data/governor_results.json`
    (each race's article, its revision and timestamp, the rows read, the call
    and its route or why the race was held, refused marks and rows, the
    Commission's read for the Northern Mariana Islands, the day read), and
    phase 1b's pages, cards, overlays, share pages and map are to read that
    cache alone. It is an adapter onto `results.read_race`, never a second
    reader (rule 12): every gate of rule 63 stands as it is. What a
    governor's race needs first:
    - **The office's law, keyed on (state, "G")** (`kyc/election_law.py`),
      each provision quoted as read: Guam (48 U.S.C. 1422) and the Virgin
      Islands (48 U.S.C. 1591), by a majority or a runoff on November 17,
      read on uscode.house.gov on 2026-11-29; the Northern Mariana Islands
      (1 CMC 6509, the Commission's November 20), read on cnmilaw.gov that
      day; Georgia by the general election statute Congress's entries quote
      (O.C.G.A. 21-2-501, December 1), its constitution's paragraph for the
      governor unopened (Cloudflare's challenge), each runoff day held to
      `data/voting_dates.json` (rule 84); Vermont by a majority or else the
      General Assembly (Vt. Const. ch. II, s. 47); Alaska by ranked choice
      (AS 15.15.350), a first-choice majority of every vote counted being a
      first-round win; Maine's governor by plurality - its ranked choice is
      Congress's and its primaries' - Me. Const. art. V, pt. 1, s. 3
      unopened (its hosts refused the TLS handshake) and so unquoted.
      Congress's views by state and `runoff_days` stay Congress's: the share
      pages' status table asks them.
    - **The people are the list** (`odds.governor_races`, rule 91), one id
      per ticket (`G-<ST>-2026:<n>`), its running mate apart from its name
      forms (`runningMate`). Nineteen tables write a ticket `{{ubl|...}}`,
      which the Congress reader read as nobody, and three `[[A]]<br>[[B]]`,
      read as one run-together name: `ticket_parts` splits `{{ubl}}`,
      `{{unbulleted list}}`, `{{plainlist}}` and `<br>` at depth zero. A row
      is a ticket only where its nominee fits that ticket's nominee and its
      running mate that ticket's running mate (`match_ticket`, by `fits`,
      whose given name never fits a word of another surname: the Congress
      reader's own test tied Camacho's running mate "Edith DeLeon Guerrero"
      to Ralph Deleon Guerrero Torres, the critique's H3); a running mate
      alone names nobody, another ticket's running mate holds the race, a
      fit only loose (a letter apart) stands only for a row that leads
      nothing and whose running mate is that ticket's ("Gustav Jame" beside
      "Randolph Bennett", the Virgin Islands' table of 2026-11-27), and a
      list whose own names fit each other holds its race (`list_problems`).
      Each row the list fits is written back under the list's name before
      the Congress reader reads it; a stranger's under its own, so a
      vandal's mark is refused as rule 63 refuses one.
    - **What concludes nothing** (rule 8; the race keeps its last read's
      call, said kept and from which day, only while that call is still
      checked): a table read in part (rows with a count outnumber the rows
      read, M9); printed shares that disagree with the counts over every
      vote the table counts by more than 0.1 points (New Hampshire's
      revision of 2026-11-16 put 632,398, the named rows' sum, on its
      write-in line and halved every share); a table titled as another race
      (Alaska's article held its at-large House table on election night);
      under a majority law, a call on an infobox alone (H1: the Virgin
      Islands' article of 2026-11-06 had no table), a majority by less than
      `CLOSE_MARGIN` of every vote, a runoff whose leader is within it of
      half (M6), and a mark or a declaration short of a majority, said with
      its share; a refused mark or a refused marked row; an article that
      cannot be read (`unread`: Guam's was moved to "2026 Guamanian
      gubernatorial election" on 2026-11-29 and its old title, the one
      `odds.governor_page_title` then built, left a redirect to itself that
      day; the title is now the race's own, `results.governor_title_name`,
      rule 40). A
      runoff is a runoff table the counts send the two to, never inferred
      from a first round on the page.
    - **The Northern Mariana Islands are the Commission's page's alone**
      (H2): a round it calls unofficial, or still being counted, concludes
      nothing, and the Wikipedia table is never taken. On 2026-11-29 it read
      "UNOFFICIAL RUN-OFF ELECTION RESULTS ... Awaiting ABS ballots due by
      December 4", and the race is held.
    - **A call is written only once checked against the jurisdiction's own
      results**: `overrides.GOVERNOR_CALLS_CHECKED` names, for each race, the
      list's name as called, the route, the day, who checked (an agent's
      check says so, rule 105) and each report beside it, of its kind, in
      its own words. Only an `office` report - the election office's results
      page, count or certification, opened as this project - checks a call
      (`governor_results.unchecked_why`): MultiState's state-by-state table
      is a compilation (rule 50) and a news report a news report (rule 102),
      each a lead kept beside the check. A call the table does not hold, of
      another person or by another route, or beside leads alone, is held
      "not checked". The first draft checked 36 calls against MultiState
      alone, and Kansas's against a web search's summary of a news report it
      never opened. On 2026-11-29 the reader called 37 races: 13 are
      checked against the office's own count (Alaska's official summary,
      California's returns, Hawaii's summary file, Massachusetts' PD43+,
      Maryland's, Nebraska's, New Mexico's, Oregon's and South Dakota's
      results pages, South Carolina's results file and certification,
      Vermont's canvass, Wyoming's official summary, the Virgin Islands'
      certification) and written; 24 rest on MultiState alone (Kansas also
      on NPR's report) and are held "not checked", their offices' pages
      refusing a script, drawn by one, or not yet found; Guam's official
      summary is recorded for the day its article is read again. On
      2026-12-07 twelve more were checked against their offices' own
      results, read as this project, many from the data file the office's
      own results app loads (Arkansas's, Colorado's, Connecticut's,
      Florida's, Georgia's, Iowa's, Idaho's, Illinois's, Kansas's,
      Pennsylvania's, Rhode Island's and Texas's; Idaho's, Pennsylvania's -
      in-person ballots only - and Texas's still marked unofficial, which
      their words say), and a read under them confirmed all twelve: 26
      called, 13 held. Alabama's statewide figures were a reader's own sums
      of the county files (its certification is a scan with no text) and
      are no check; Minnesota's office answered with a bot wall, and
      Arizona's, Maine's, Michigan's, New Hampshire's, Nevada's, New York's,
      Ohio's, Oklahoma's, Tennessee's and Wisconsin's refuse this project's
      reader outright: those wait for a person.
    - **The check is the verdict, and the page confirms it**
      (`governor_results.conclude`, `present`). What is shown is the verdict
      the check records (`entry_verdict`: the entry's person - in the
      December round where it names the runoff that round was between, else
      November's - or the two its `runoff` names where it names no winner),
      found on today's list by its names. Of the page, a record keeps two
      facts and nothing else of an earlier read's: `decided`, its latest
      word - whatever a read decided, by rule 63's gates or by its statuses
      alone where the reader's own gates held, in the list's names that day
      - and `confirmed`, the latest read that decided exactly the check's
      verdict by those gates and a route the check lists, with its counts
      and day. A read that decides nothing leaves both, and so does one only
      behind the check (the runoff a checked December winner was between,
      `pageBehind`) or ahead of it (a checked runoff's December winner): read
      as the latest word, a page fallen behind released a December call set
      aside for another winner. Every run presents every race from those two
      facts and the check as it stands (`present`; `represent` for a race the
      run did not read), so an edited check is never shown on an older
      page's word, read or not (its seventh review: a check changed while
      the page was unread, changed and changed back, or mistyped, showed a
      verdict a later read had contradicted). The verdict is shown where the
      latest word does not decide otherwise and a read confirms the check as
      it stands (`_confirms`: the same person or two, round and pair, by a
      route the check lists now - asked only as a read was made, a check
      that dropped a route went on showing the verdict that route had read):
      the latest word itself, where a person has since corrected the check
      to it (the race weighed afresh), else the confirmation kept, said kept
      and from which day (rule 8). A latest word that decides anything else
      - another winner, another round, a December winner over another pair,
      a runoff beside a call, an outright November win beside a runoff -
      sets the race aside (`contradicts`, rule 64's way) from that word's
      day until the latest word is the check's verdict again and a read
      confirms it (`released`); a set-aside is of the check as it stands, so
      a person changing the check weighs the race afresh. A name the entry
      gives that the list does not give once - the winner's or either of the
      runoff's two - holds the race (`listChanged` where a record of the race
      held the name; where none did, the entry misspells it or names someone
      the list never printed: `entryUnlisted`, `governor-check-unlisted`, the
      entry to fix); a read made meanwhile is the page's word all the same
      (passed over, a contradiction read during such a hold was lost), and a
      word read under names the list no longer gives waits for a read
      (`awaitingPage`; weighed by today's names, a list renaming the checked
      winner read the page's own winner as someone else, its sixth review).
      A check no read confirms holds the race and gives the one reason each
      read falls short - its own gates held, a route the check does not
      list, no pair said for a December round, another verdict
      (`awaitingPage`, `governor-check-unconfirmed`; the first line offered
      three at once, none of them true of a read made before the check was
      recorded). With no check, or one withdrawn or resting on leads,
      nothing is shown, the confirmation is dropped and the page's word read
      or carried meanwhile confirms nothing (`noCheck`): a check recorded or
      restored waits for a read made under it, and its line says from what
      day no check stood (its fifth review); validate names any record shown
      with no check behind it (`governor-shown-unchecked`). A verdict is
      never rebuilt from names an earlier record stored. Its fourth review
      found why: a December winner whose name a person corrected in the list
      and the entry was replaced by the runoff with no word, the stored call
      no longer matching the entry; three rounds before it had patched the
      verdict kept from record to record, each read finding another way
      round it, and its fifth to seventh each found another way round the
      state kept beside it, until a record kept only the page's two facts.
    - **What its reviews found, each now refused or said** (2026-11-29 and
      30, each check made by undoing it). Under a majority law "every vote"
      took the table's named rows: a page the review made from Vermont's -
      Phil Scott's count lowered to 146,000, three printed candidates' rows
      and the write-in and total lines taken out, made-up figures and no
      real count - was called for him at 50.76% of what was left, short of
      half of every vote on that made ballot, where the General Assembly
      would elect. So a November call or runoff there needs a November table
      that counts every vote (`_every_vote_table`) - a row tied to everyone
      the list prints, and a write-in line, a write-in row ("Write-ins",
      party "Write-in", "(write-in)" in the cell, the list's own declared
      write-in) or a Total above the named rows, each with a count (a blank
      or "TBD" Total counts nothing; a Total that is the named rows' sum
      counts every vote only where the list declares no write-in - Vermont's,
      the Virgin Islands' and Guam's this year, an undeclared write-in a
      table leaves out being the office's count's to show, which the check
      is made against - and Georgia's 2026 list declares seven, so its
      tables are held without a write-in line) - and its share is that
      table's alone: taken from whichever table came first, a partial one
      put the share on its own count. A December round's winner stands on
      the runoff's own table. Two November tables that give one person two
      counts conclude nothing (Alaska's final-round table before its first
      choices). A hold names a printed candidate's row the reader could not
      tie, and the untied rows. A general runoff's table titled by itself
      ("Runoff results") is read where no governor-titled runoff table is on
      the page and every row it holds is a ticket on the list or a write-in
      line (a table declined is said in the record's `notes`) - Wikipedia
      titles a party's June primary runoff the same way, and read as the
      general one it lost Georgia's November runoff and its December winner -
      and another office's table never ("2026 Vermont lieutenant
      gubernatorial election" read as a second mark). A runoff
      was written on the page's word alone: it is a verdict as a call is,
      checked only beside an office report (`unchecked_runoff_why`), and no
      verdict of its own once the entry names the December round's winner;
      a runoff whose day has passed with no checked result is a warning
      (`governor-runoff-past`, naming a December winner read but not
      checked). What a read decides is its statuses alone (`_named`): a
      mark the gates refused decides nothing, in the table as in the
      infobox (rule 64's "nor does a refused page mark"). Twenty-four held
      records committed a `status` naming the unchecked winner "elected", a
      field every Congress view reads: a record's `status` now says only
      what its result does (`status_of`: a call's winner elected and every
      other printed candidate defeated, a runoff's two in it, a write-in
      nothing unless elected), held and uncalled records carry none, a
      kept verdict's Commission read carries no call, and a row's page mark
      is `marked`, never `won`. A list's ids are its order
      (`G-<ST>-2026:<n>`): a name added second made "Jane Doe" elected under
      Katie Hobbs's call, so ids are today's list's for the check's names,
      and `listNames` keeps the list's names beside the ids a record used,
      which validate checks against the list (`governor-list-changed`). The
      Northern Mariana Islands' Commission is read whatever the article does
      (missing, unread, or a shape that stops the reader: `pageUnread`),
      nothing of the page reaches its record, and its page unread is said
      unread, never "decides nothing". And `asOf` is the last day a race was
      read, never the day of a run that read none; a race is stale by its
      own day; a run that did not try a race keeps its unread line; one page
      that surprises the reader makes that race unread and stops no other;
      validate lists each held race once, in the kind it is held for, and
      reads a hand-edited record's null fields as missing, never a crash
      that stops the build (rule 8).
    - **What its eighth review found** (2026-12-01; each check made by
      undoing it). A December winner over another pair read as "ahead" of a
      checked runoff, and left it shown: ahead is of the checked two alone,
      and such a read over those very two is the page's latest word -
      dropped, the check brought up to that winner said no read had decided
      it - while one that names no two is not, or it would release a
      set-aside over another pair. A race this run did not read lost its
      read's own reason and became "uncalled", the 24 unchecked calls of the
      cache then committed with them: a record keeps the read's own reason
      apart (`readHeld`), and a race not read keeps it and whether the check
      as it stands covers its read's call (`_kept_held`). An
      unchecked call with no check is said "not checked" on every day, as a
      read of it says, never left among the holds; a race not read keeps
      its rows in today's list's numbering (`_rows_today`: one id was two
      people in one record); the Commission's page unread is the race
      unread, its last read standing (`OfficeUnread`: recorded as read that
      day, it moved `asOf` and was never stale); a hold of an earlier shape
      gives no latest word; a record that is no record is read as none. And
      on the page: a December round's winner stands on the runoff's own
      table, never on November's share; a line with no count is said so -
      it was an infobox alone, or "the leader's 100.00% of every vote" - and
      a table holding one counts no every vote; a fusion table's people are
      counted once (`results._counted`), or its Total read as less than its
      rows; a share of a table's rows is never called every vote's, and the
      printed candidates it leaves out are named; a row that fits a ticket
      only loosely is no stranger, and holds the race where a self-titled
      table would have been declined with its hold dropped; and a
      self-titled table declined beside a governor-titled runoff is said in
      the notes.
    - **What its ninth review found** (2026-12-01; each check made by
      undoing it). No cache of an earlier shape is committed or read: the
      one this branch first committed, an agent's local read of 2026-11-29
      written before records kept the page's decisions, made a held call
      "uncalled" on a day its page was silent, and said no read had decided
      a call its own read had made once an office report was recorded; each
      patch for it found another such path. The first refresh's read writes
      the cache whole, and until then `governor-results-unread` says it is
      missing. A race not read keeps its decision, its confirmation and the
      Commission's tickets in today's list's numbering, as its rows
      (`_today_ids`: one id named two people); a set-aside keeps the day it
      began through every read that decides it again (it moved to each);
      with no check, a read its own gates hold keeps the unchecked call
      beside its reason, and the race stays among the unchecked calls; a
      runoff past its day names the December winner the page last named,
      whatever words the record's line uses on a later day; a row with no
      count, a withdrawn candidate's too, is a line not yet counted, as rule
      63's majority reads it (`results._majority`: a table holding one passed
      as every vote's, and "52.43% of every vote" stood beside a hold); and a
      record no reader can take - a hand edit - stops no other race: it is
      read as none, its race's unread line says so, and validate can read
      what the run writes.
    Its own command (`governors`) and refresh step - after Congress's
    results step, `continue-on-error`, Python as the step's own process, a
    budget, in a results-only run too (the critique's M8, rule 78) - never
    touch `primary_results.json`. `validate` warns of held races, unchecked
    calls and runoffs, contradicted calls, past runoffs, changed lists,
    refused marks, unread and stale reads and a check no cached call or
    runoff names, and says each kept verdict, never an error. The tests read saved revisions of real races
    (`tests/fixtures/governors/`, each naming its revision) and make the rest
    from them; each safeguard was undone in turn and a test failed.
    - **Phase 1b: the pages say it, from the cache alone.**
      `stategov.governor_result` writes each race's `result` into
      `stategov.js` - "called" (the winner, the round, a December round's
      two), "runoff" (the two, the law's day), "none" (held, uncalled, set
      aside: nothing shown) or "unread" (no record) - and marks each list row
      it names (`result`: elected, defeated, runoff), joined by the list's
      own name for each id the record used (`listNames`), never by position:
      an id another name now holds, a name the page's list gives twice, a
      call with no article or Commission page behind it, and a call resting
      on no election office's own results show nothing, and the build says
      so. One set of words says it on every surface, the race's list and
      cards, the overlay, the static state page, the share pages (rule 96,
      the words table's results cases on its three clocks), Your ballot, the
      search's rows, a member's note (`otherOffice.result`, the eight members
      who ran, by the list row's `member` id; the critique's M7: the build's
      `other-office-after-election` warning, asked once the results are
      joined, lists only a member whose note has none,
      `validate.check_other_office_after`) and the
      "Also on this site" line (rule 105): `KYC.stategov.resultSentence`
      ("Elected: Name (Party), as called on Wikipedia's page for the race
      (read Dec. 7, 2026) and checked against the results published by the
      Alaska Division of Elections", each source linked; "This site has not
      confirmed a result for this race ..." and "... has not read ..." in
      rule 19's terms) and a badge in the status table's own card words
      (`KYC.raceStatus`: "Elected", "Re-elected" for the sitting governor,
      "Lost in November", "Won Dec 1 runoff", "In the runoff"; the critique's
      M12), its hover the result's clause and credit
      (`resultBadgeSpec`, `governor_share.result_what`). No possessive of
      an office's name ("the Alaska Division of Elections's" read wrong).
      Never before Election Day, never on the page's word alone, never a
      projection (rule 40). The map's 2026 governor's races view, from the
      day after the election, draws each race by that result: a confirmed
      call in the governor-elect's party (`partyKey`, the list's words keyed
      as the markets key them), anything else - a runoff, a race not
      confirmed or not read - rule 104's not-yet-called grid, never a party's
      colour, a key for each fill drawn (`electedLegend`) and the panel's head
      naming the governor-elect; the Governors view keeps who governs now,
      and its "as called" switch is the next phase.

## District maps

`kyc/districts.REDRAWN` lists the states whose 2026 House map differs from
2024's. It is an editorial judgement checked against primary sources, not
something the data can show: Missouri passed a map and is not on it, because
a referendum petition suspended the map and the courts kept the old one.
Before adding a state, confirm the enacting record and that the plan is in
effect, and point `shapefile` at the state's own file. `tools/fetch_district_maps.py`
refuses a projection it cannot undo, and a file with any point outside the
state.

## Curated data

`kyc/overrides.py` holds every editorial judgement. Keep the CSVs authoritative
wherever they are correct and keep this file small.

`validate.py` reports overrides that no longer match anything. Take those
warnings seriously — a stale override is invisible in the UI but quietly wrong.
That check found a retirement note keyed `"Dick Durbin"` when the roster says
`"Richard Durbin"`, so his retirement never displayed.

## Front-end conventions

- One stylesheet (`assets/kyc.css`) and one behaviour module per concern in
  `assets/`. Nothing duplicated between the two pages; neither page has an
  inline `<script>` but structured data (`application/ld+json`).
- Colours come from CSS custom properties (`--party-d`, `--money-in`, …), never
  hex literals, so all three themes stay consistent. The map's continuous
  House scale uses `color-mix()` against those same properties, which is why
  changing theme recolours it with no repaint.
- Class names describe the thing (`.card`, `.chip`, `.field`), not its
  appearance. Sizes come from the `--s-*` and `--t-*` scales.
- Anything user-visible from the data goes through `KYC.renderField` or
  `KYC.escapeHtml`.
- Icons come from the sprite in `kyc.js` via `KYC.icon(name)` or
  `<use href="#i-name">`.
- Every view needs a URL. Use `KYC.router`.
- A chart is boxes and page text (rule 46), never a third-party script, and
  its colours are tokens: a party's colour only for a person's or a seat's
  party (a holder, a candidate in the markets and polls), `--cat-*` for kinds that are not parties, one neutral ink for judges, races
  and navigation. A layout the page cannot work out cheaply (the House tiles)
  is computed in the pipeline (`kyc/tiles.py`), and anything that draws is
  timed throttled (rule 45). README's "Charts" lists them.
- New dialogs use `KYC.createModal` so they get the focus trap for free; new
  menus use `KYC.createMenu` so they are keyboard-operable.
- Headline figures come from `window.kycBuildMeta`, never typed into a page.
- A federal official is never a profile. They open in `KYC.official`
  (`kyc-official.js`) at `#/official/<id>`, with ids `x-<name>` and
  `fjc-<nid>`, and nobody there counts as a member of Congress. A judge or a
  Cabinet officer is shown without a party; a judge with the President who
  appointed them.
- A page's own code goes in `data-state` only when it is a state:
  `kyc.js` remembers it as the reader's state. A court page carries its id
  on its container (`data-court`).

## Conventions

- Standard library only in `kyc/`.
- Normalisation helpers are total: they accept `None`, `"nan"`, `""` and always
  return something display-ready.
- Add a regression test for any data bug fixed — `tests/test_pipeline.py` for
  core parsing, `tests/test_enrichment.py` for provenance/portraits/FEC/races,
  `tests/test_geo.py` for map geometry, `tests/test_districts.py` for the
  before-and-after district maps, `tests/test_frame.py` for the site's frame (about, 404, footers, header tags), `tests/test_site.py` for summary
  figures, emitted files and page wiring, `tests/render_test.js` for anything
  visible on a page.
- A check tests the rule, not the day's data: it makes the state it tests
  (a link the check missed, an office read by hand, a court unread, a
  photograph copied) and asks the real record for whichever is true, since a
  refresh changes which links answer and which offices can be read. On
  2026-10-26 seven checks written against the day before failed the daily
  refresh, which had found three links live and read an office itself.
- When changing profile fields, update the field tables in `README.md`.
- Builds must stay reproducible under `SOURCE_DATE_EPOCH`, for `geo.js` as
  well as the people files.
- Do not hard-code a total that the data determines. A test asserting `472`
  races carried a comment reading "435 + 6 + 35", which is 476; nobody had
  reconciled the two, and the number moved the moment a vacant seat was
  filled. Assert the structure and account for the difference.
