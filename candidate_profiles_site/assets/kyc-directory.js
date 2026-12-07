/* The profile grid on index.html: filtering, sorting, races, deep links. */
(function (global) {
  "use strict";

  var doc = global.document;
  var KYC = global.KYC;

  var data = KYC.people();
  var races = KYC.races();

  var state = {
    q: "",
    chamber: "all",
    party: "all",
    role: "all",
    election: "all",
    eliminated: "hide",
    state: "all",
    sort: "region",
    view: "grid",
  };

  var visible = [];
  // How well each shown profile matched the query (KYC.queryScore).
  var scores = new Map();
  // How many the filters match that the "out of the race" toggle hides,
  // and how many of them are members who have left Congress (hiddenWords).
  var hiddenOut = 0;
  var hiddenLeft = 0;
  // The best score any profile the filters match had for the query.
  var bestProfile = Infinity;

  /* ------------------------------------------------------------ filtering */

  var PARTY_TEST = {
    Democrat: function (item) { return String(item.party).indexOf("Democrat") !== -1; },
    Republican: function (item) { return item.party === "Republican"; },
    Independent: function (item) { return KYC.partyKey(item) === "i"; },
  };

  /* Who is actually in Congress. Since the field came from the FEC, 79% of
   * profiles are people who do not hold the seat, so "show me my
   * representatives" needs to be one click rather than a search. A former
   * member - a 2026 incumbent who has left - is neither. */
  var ROLE_TEST = {
    member: function (item) { return KYC.seated(item); },
    candidate: function (item) { return !!item.isCandidate; },
  };

  var offBallot = KYC.cards.offBallot;

  var ELECTION_TEST = {
    // The 2026 Senate races: who held each seat on the ballot, by the seat
    // they held (heldRaceId, from the pipeline), and everyone running for
    // them. The chip showed only the holders - Tuberville, Ernst, Durbin
    // and the rest leaving - and none of the people on the ballot (GRID-10).
    // A member running for the Senate is there once, as their filing's
    // profile, which is the one the race lists, or as themselves when they
    // have none. The key stays, so links shared under it still work.
    senateUp26: function (item) {
      var senate = function (id) { return String(id || "").indexOf("S-") === 0; };
      if (item.heldRaceId && senate(item.heldRaceId)) return true;
      if (!item.heldRaceId && item.seatUp2026 && !item.isCandidate &&
          item.chamber.indexOf("Senate") !== -1) return true;
      // Once the new Congress sits, the race's winner is a member, never a
      // filing: a newcomer (no heldRaceId, next up in 2032) or a House
      // member who moved (heldRaceId their old House race). Left out, the
      // chip listed the former holders and the losers of 17 of the 35
      // races and none of the winners (January rehearsal of 2026-11-11).
      if (!item.isCandidate && item.raceRole === "winner" && senate(item.raceId)) return true;
      // So is one seated for the rest of the old term who ran in the race
      // (KYC.seatedSince): Kevin Hern, sworn in on 2026-11-30, was left out
      // of Oklahoma's, which he won.
      if (KYC.seatedSince(item) && senate(item.raceId)) return true;
      if (!item.isCandidate) return senate(item.contestRaceId) && !KYC.otherCampaign(item);
      return senate(item.raceId);
    },
    // Incumbents whose seat is up but who are not running again.
    // Not a member running again under a new district number (renumbered):
    // they are seeking re-election, for a seat with another number.
    // Once the new Congress sits it speaks of what was (RECORD_CHIPS): the
    // members who did not run again, all of whom have left, and nobody
    // seated - its campaign test matched six House members who had just
    // won the Senate seats they sit in, under "the seat they hold".
    notSeeking: function (item) {
      if (KYC.recordPhase()) {
        return !!item.formerMember && !KYC.seated(item) && !!item.seatUp2026 &&
          !item.seekingReelection2026 && !item.renumbered;
      }
      // Nor one seated since Election Day in the seat of a race they ran in
      // (KYC.seatedSince): Kevin Hern, sworn in to Oklahoma's Senate seat on
      // 2026-11-30, read as not running again for the seat he had just won.
      return item.seatUp2026 && !item.isCandidate && !item.seekingReelection2026 &&
        !item.renumbered && !KYC.seatedSince(item);
    },
    // Kept for links shared before the chip changed: 469 of 475 races had
    // someone besides the holder in them, so it barely narrowed the grid
    // and read as "competitive" (GRID-13).
    contested: function (item) {
      return !!item.raceId && contestedRaces.has(item.raceId);
    },
    // The races whose head reads "No challenger on the ballot": the
    // primary is settled and nobody but the holder is on its November
    // ballot, profile or not - the head's own test (KYC.cards.raceFilters),
    // so the chip and the races never disagree (rule 73).
    unchallenged: function (item) {
      var rid = item.isCandidate ? item.raceId : (item.heldRaceId || item.raceId);
      return !!rid && unchallengedRaces.has(rid);
    },
  };

  /* The election chips' words once the new Congress sits: one table for a
   * chip's label, its hover and its results line (rule 12). Their campaign
   * words, in index.html, speak of a race still to come; "Sitting members
   * not running again for the seat they hold" stood over six senators who
   * had just won their seats and, hidden, 81 people who had left. The words
   * are true of everyone the chip lists: "Did not run for re-election" stood
   * over fourteen members whose own cards read "Lost primary" (the review
   * of PR #227), so they speak of the November ballot, which none of them
   * was on for the seat they held. */
  function recordChipWords() {
    var before = (KYC.meta().congress || 0) - 1;
    var them = before > 0 ? "Members of the " + KYC.ordinal(before) + " Congress" : "Members";
    var ballot = "the November " + ((KYC.meta().election || {}).year || 2026) + " ballot";
    return {
      senateUp26: {
        title: "The Senate seats on the 2026 ballot: who held each, who won it, and everyone who ran for it",
      },
      notSeeking: {
        label: "Not on the ballot for their seat",
        title: them + " who were not on " + ballot + " for the seat they held: they retired, " +
          "ran for another office, withdrew or lost a primary. All have since left Congress.",
        results: "members who were not on " + ballot + " for the seat they held, " +
          "all of whom have since left Congress",
      },
      unchallenged: {
        label: KYC.cards.raceFilterWords("unchallenged"),
        title: "Races in which nobody was on " + ballot + " but the member who held the seat, " +
          "as each race's heading says",
      },
    };
  }

  /* The chips' hovers from the day after Election Day until the new
   * Congress sits (recordChipWords then): index.html's words speak of a
   * race still to come - "Only 2026 candidates who do not currently hold
   * the seat", "everyone running for it" - over an election that has been
   * held (rule 63). */
  function afterElectionWords() {
    return {
      senateUp26: {
        title: "The Senate seats on the 2026 ballot: the senator who holds each, and everyone who ran for it",
      },
      // Never "they retired": they hold the seat until January 3 (the
      // review of PR #229). The chip's label is the race heads' own, in
      // their tense (rule 99: KYC.cards.raceFilterWords).
      notSeeking: {
        title: "Members who were not on the November 2026 ballot for their seat: they are " +
          "retiring at the end of the term, ran for another office, withdrew or lost a primary. " +
          "A member who ran for the House again under a new district number is not among them.",
      },
      unchallenged: {
        label: KYC.cards.raceFilterWords("unchallenged"),
        title: "Races with nobody on the November ballot but the seat's holder, as each race's " +
          "heading says",
      },
    };
  }

  function initElectionWords() {
    if (!KYC.recordPhase() && KYC.electionStatus().phase !== "post-election") return;
    var role = doc.querySelector('[data-group="role"][data-value="candidate"]');
    if (role) role.setAttribute("title", "Only 2026 candidates who did not hold the seat");
    var words = KYC.recordPhase() ? recordChipWords() : afterElectionWords();
    Object.keys(words).forEach(function (value) {
      var chip = doc.querySelector('[data-group="election"][data-value="' + value + '"]');
      if (!chip) return;
      if (words[value].label) chip.textContent = words[value].label;
      chip.setAttribute("title", words[value].title);
    });
  }

  var contestedRaces = new Set(
    races.filter(function (r) { return r.contested; }).map(function (r) { return r.id; })
  );
  var unchallengedRaces = new Set(
    races.filter(KYC.cards.raceFilters.unchallenged)
      .map(function (r) { return r.id; })
  );

  function matchesFilters(item) {
    if (state.q && score(item) < 0) return false;

    if (state.chamber !== "all" && item.chamber.indexOf(state.chamber) === -1) {
      return false;
    }
    if (state.party !== "all" && !PARTY_TEST[state.party](item)) return false;
    if (state.role !== "all" && !ROLE_TEST[state.role](item)) return false;
    if (state.state !== "all" && item.state !== state.state) return false;
    if (state.election !== "all" && !ELECTION_TEST[state.election](item)) return false;
    return true;
  }

  function score(item) {
    if (!state.q) return 3;
    if (!scores.has(item)) scores.set(item, KYC.queryScore(item, state.q));
    return scores.get(item);
  }

  /* Only challengers, and members who have since left, are hidden. A
   * sitting member who lost their primary is still in Congress until
   * January and must stay under "Sitting members" - hiding John Cornyn
   * left the Senate one short. */
  function hideable(item) {
    // Everyone "Not on the ballot for their seat" names has left and is off the
    // ballot: hidden as "out of the race", the chip would read "Showing 0".
    if (state.election === "notSeeking" && KYC.recordPhase()) return false;
    return !KYC.seated(item) && offBallot(item);
  }

  function matches(item) {
    var ok = matchesFilters(item);
    // The best a profile matched the query by, hidden or not: a full name
    // that names a profile leaves the other officials' namesakes out.
    if (ok && state.q) bestProfile = Math.min(bestProfile, score(item));
    if (state.eliminated === "hide" && hideable(item)) {
      if (ok) {
        hiddenOut += 1;
        if (item.formerMember) hiddenLeft += 1;
      }
      return false;
    }
    return ok;
  }

  /* -------------------------------------------------------------- sorting */

  /* States by name: by postal code, Alaska came before Alabama and American
   * Samoa between Arkansas and Arizona (GRID-20). */
  function byState(a, b) {
    return KYC.stateName(a.state).localeCompare(KYC.stateName(b.state));
  }

  /* By the surname each person is listed under in their race (the
   * pipeline's `surname`, from Congress's record or the FEC filing), then
   * the whole name: "Name, A to Z" read Aaron Bean, Aaron Flint, Aaron Gies. */
  function bySurname(a, b) {
    return String(a.surname || a.name).localeCompare(String(b.surname || b.name)) ||
      a.name.localeCompare(b.name);
  }

  var SORTS = {
    name: bySurname,
    "age-desc": function (a, b) { return ageOrder(a, b, -1); },
    "age-asc": function (a, b) { return ageOrder(a, b, 1); },
    senate26: function (a, b) {
      var rank = function (x) {
        // A seated winner of a 2026 Senate race too, and one seated for the
        // rest of the old term who ran in it (KYC.seatedSince), as the chip
        // has them.
        return x.chamber.indexOf("Senate") !== -1 && (x.seatUp2026 || x.isCandidate) ||
          ((x.raceRole === "winner" || KYC.seatedSince(x)) &&
            String(x.raceId || "").indexOf("S-") === 0) ? 0 : 1;
      };
      return (
        rank(a) - rank(b) ||
        byState(a, b) ||
        (a.isCandidate ? 1 : 0) - (b.isCandidate ? 1 : 0) ||
        bySurname(a, b)
      );
    },
    // Within a seat by surname, as the race sections list them: by first
    // name, Amish Shah came before David Schweikert under "Listed by
    // surname." in the races.
    region: function (a, b) {
      var chamber = function (x) { return x.chamber.indexOf("Senate") !== -1 ? 0 : 1; };
      return (
        chamber(a) - chamber(b) ||
        byState(a, b) ||
        KYC.districtOrder(a) - KYC.districtOrder(b) ||
        bySurname(a, b)
      );
    },
  };

  /* Closest races first, by one market's prices (PERSONA-11): the gap
   * between the two highest prices one source quotes on the race
   * (KYC.odds.gap), never a blend of two sources (rule 40). A card sorts by
   * its race; a race no market of that source prices, or prices
   * incoherently, goes after every race it does. */
  var CLOSE = { "close-kalshi": "kalshi", "close-polymarket": "polymarket" };
  var raceById = {};
  races.forEach(function (r) { raceById[r.id] = r; });
  var gapMemo = {};

  function raceGap(race, source) {
    if (!race || !KYC.odds || !KYC.odds.gap) return null;
    var key = source + "|" + race.id;
    if (!(key in gapMemo)) {
      var g = KYC.odds.gap(race, source);
      gapMemo[key] = g ? g.gap : null;
    }
    return gapMemo[key];
  }

  function closeSource() {
    return CLOSE[state.sort] || null;
  }

  function byGap(source, x, y, then) {
    if (x === null || y === null) return (x === null ? 1 : 0) - (y === null ? 1 : 0) || then();
    return x - y || then();
  }

  Object.keys(CLOSE).forEach(function (key) {
    SORTS[key] = function (a, b) {
      var source = CLOSE[key];
      return byGap(source, raceGap(raceById[a.contestRaceId || a.raceId], source),
        raceGap(raceById[b.contestRaceId || b.raceId], source),
        function () { return SORTS.region(a, b); });
    };
  });

  /* A person with no birthdate on record goes after everyone with one,
   * under a divider that says how many (GRID-20): 79% of challengers have
   * none, and the age sorts put them last without a word. */
  function ageOrder(a, b, dir) {
    var x = KYC.ageOf(a);
    var y = KYC.ageOf(b);
    if (x === null || y === null) return (x === null ? 1 : 0) - (y === null ? 1 : 0) || bySurname(a, b);
    return dir * (x - y) || bySurname(a, b);
  }

  function ageSort() {
    return state.sort === "age-desc" || state.sort === "age-asc";
  }

  /* ------------------------------------------------------------ rendering */

  /** One card, with what this view says about it: the age under an age
   *  sort, and where a query matched when it was not the name, the office
   *  or the place (GRID-05). */
  function card(item) {
    var notes = [];
    if (ageSort() && KYC.ageOf(item) !== null) notes.push("Age " + KYC.ageOf(item));
    if (state.q && score(item) === 3) {
      var hit = KYC.searchSnippet(item, state.q);
      if (hit) notes.push(hit.label + ": " + hit.text);
    }
    return KYC.cards.card(item, notes.length ? { note: notes.join(" · ") } : null);
  }

  /* The races view: every race the shown people are in, by state name,
   * Senate before House, then by district (GRID-23, VISUALS-36). The races
   * come from the pipeline most contested first, and the view opened on
   * LA-5, LA-6, Montana's Senate seat and LA-4, with no state headings,
   * under a note saying it listed races seat by seat. */
  function raceOrder(a, b) {
    return KYC.stateName(a.state).localeCompare(KYC.stateName(b.state)) ||
      (a.chamber === "Senate" ? 0 : 1) - (b.chamber === "Senate" ? 0 : 1) ||
      (Number(a.district) || 0) - (Number(b.district) || 0) ||
      String(a.id).localeCompare(String(b.id));
  }

  function racesShown(items) {
    var shown = new Set(items.map(function (x) { return x.id; }));
    // In race context the people the primary removed are part of the story,
    // so they are folded under the race whatever the grid toggle says.
    data.forEach(function (item) {
      if (hideable(item) && matchesFilters(item)) shown.add(item.id);
    });
    var source = closeSource();
    var order = source ? function (a, b) {
      return byGap(source, raceGap(a, source), raceGap(b, source),
        function () { return raceOrder(a, b); });
    } : raceOrder;
    return races.slice().sort(order).map(function (race) {
      var people = race.incumbentIds
        .concat(race.candidateIds)
        .filter(function (id) { return shown.has(id); })
        .map(KYC.byId)
        .filter(Boolean);
      return { race: race, people: people };
    }).filter(function (r) { return r.people.length; });
  }

  function stateAnchor(code) {
    return "race-state-" + code;
  }

  /* A flat grid of 594 cards answers "who is in Congress". It does not answer
   * the question a voter actually has, which is "who is running for my seat". */
  /* What the closest-first order read from a race: one source's two
   * highest prices and the points between them, said as prices. */
  function gapLead(race, source) {
    var g = KYC.odds.gap(race, source);
    if (!g) return "";
    // Each price with the outcome it is on, as the market labels it: two
    // bare percentages left the reader to guess whose they were.
    var on = function (label, price) {
      return (label ? label + " " : "") + KYC.odds.percent(price);
    };
    return KYC.escapeHtml(KYC.odds.sourceName(source) + "’s two highest prices: " +
      on(g.topLabel, g.top) + " and " + on(g.secondLabel, g.second) + ", " +
      Math.round(g.gap * 100) + " points apart. A market price is what a trader pays for a " +
      "$1 contract, not a poll or this site’s forecast.");
  }

  function raceSections(list) {
    var out = [];
    var last = null;
    var states = [];
    var source = closeSource();
    if (source) {
      // Closest first: one list, each race named with its state, and the
      // races the source does not price after a heading that says so.
      var unpriced = false;
      list.forEach(function (entry) {
        if (!unpriced && raceGap(entry.race, source) === null) {
          unpriced = true;
          out.push('<h2 class="race-state-heading">No usable ' +
            KYC.escapeHtml(KYC.odds.sourceName(source)) + " market: these races, by state</h2>");
        }
        out.push(KYC.cards.raceSection(entry.race, entry.people, { lazyOut: true,
          title: entry.race.label, lead: gapLead(entry.race, source) }));
      });
      return out.join("");
    }
    list.forEach(function (entry) {
      var code = entry.race.state;
      if (code !== last) {
        last = code;
        states.push(code);
        out.push('<h2 class="race-state-heading" id="' + KYC.escapeAttr(stateAnchor(code)) +
          '" tabindex="-1">' + KYC.escapeHtml(KYC.stateName(code)) + "</h2>");
      }
      // The people the primary removed are drawn when their list is opened:
      // 2,515 cards at once was 3.3 MB of markup (GRID-14).
      out.push(KYC.cards.raceSection(entry.race, entry.people, { lazyOut: true }));
    });
    var jump = states.length > 1
      ? '<div class="race-jump"><label for="raceJump">Jump to a state</label> ' +
        '<select id="raceJump" class="select">' +
        '<option value="">Choose a state…</option>' + states.map(function (code) {
          return '<option value="' + KYC.escapeAttr(code) + '">' +
            KYC.escapeHtml(KYC.stateName(code)) + "</option>";
        }).join("") + "</select></div>"
      : "";
    return jump + out.join("");
  }

  /* The Senate by the year each seat is next decided (assets/kyc-senate.js).
   * The view is the Senate by definition, so the chamber filter does not
   * apply - a House member running for a Senate seat belongs under it.
   * Every other filter narrows what is shown. */
  function senateMatches(item) {
    var chamber = state.chamber;
    state.chamber = "all";
    try {
      return matchesFilters(item);
    } finally {
      state.chamber = chamber;
    }
  }

  /* No profile carries a ZIP code: "85004" in the search found nobody and
   * said to try a state code (GRID-06). A ZIP code is answered by "Find who
   * represents you" in the hero instead, once per ZIP code typed, whatever
   * the grid finds: a profile's text can hold the number too. ZIP+4 is
   * the panel's own form ("43215-1234"), asked by its first five digits. */
  var askedZip = "";
  function searchedZip() {
    var m = /^(\d{5})(?:-?\d{4})?$/.exec(String(state.q || "").trim());
    return m && KYC.findRep ? m[1] : "";
  }

  function askZip() {
    var zip = searchedZip();
    zipNote(zip);
    if (!zip) {
      // Typed again after a clear, the same ZIP code is asked again.
      askedZip = "";
      return;
    }
    if (zip === askedZip) return;
    askedZip = zip;
    KYC.findRep.ask(zip);
  }

  /* The empty grid says where the ZIP code was answered, with a way there:
   * on a wide screen the hero scrolls away with the results (PR #104
   * review). A button, not a "#findrep" link, which the router would read
   * as a view and clear the search. */
  function zipNote(zip) {
    var empty = doc.getElementById("noResults");
    if (!empty) return;
    var note = empty.querySelector(".empty-zip");
    if (!zip) {
      if (note) note.hidden = true;
      return;
    }
    if (!note) {
      note = doc.createElement("p");
      note.className = "empty-zip";
      empty.insertBefore(note, empty.querySelector("p"));
      empty.addEventListener("click", function (event) {
        if (event.target.closest && event.target.closest("[data-findrep-reveal]")) KYC.findRep.reveal();
      });
    }
    note.hidden = false;
    note.innerHTML = "No profile carries a ZIP code: " + KYC.escapeHtml(zip) + " is answered " +
      "above, under Find who represents you. " +
      '<button type="button" class="btn" data-findrep-reveal>See the answer</button>';
  }

  /* The results line's words for a ZIP code, said wherever the line is. */
  function zipWords() {
    return searchedZip() ? " The ZIP code is answered above, under Find who represents you." : "";
  }

  /* What was searched for, as the reader typed it. */
  function typed() {
    return ((doc.getElementById("searchInput") || {}).value || state.q).trim();
  }

  /* " matching “warren”", " for TX-35", " in Texas": what narrowed the
   * list, in words, so a reader who typed a name can tell a miss from a
   * filter they forgot was on - on a phone the filters are folded away
   * (GRID-22). */
  function narrowed() {
    var text = "";
    if (state.q) {
      var place = KYC.queryLabel(state.q);
      text += place ? " for “" + typed() + "” (" + place + ")"
        : " matching “" + typed() + "”";
    }
    if (state.state !== "all") text += " in " + KYC.placeWords(state.state);
    return text;
  }

  /* What the line says when no card is shown, as markup: why a seat named
   * does not exist; that the people found are out of the race, with the
   * switch that shows them - "No profiles matching “Gulrez Khan”" hid the
   * one person it had found; and that the officials found below are not
   * profiles. */
  function emptyLabel(officials, answers) {
    var note = state.q ? KYC.queryNote(state.q) : "";
    // Until the profiles' words are in, nothing found by name, place or
    // office is not "no profiles": their careers and platforms may hold it.
    var pending = wordsPending();
    var html = KYC.escapeHtml((pending ? "No profile found by name, place or office" +
        (narrowed() || " with these filters") : "No profiles" + (narrowed() || " match these filters")) +
      (narrowed() && activeFilters() ? " with these filters" : "") + (note ? ". " + note : ".")) +
      wordsNote();
    if (hiddenOut && state.eliminated === "hide" && state.view !== "senate") {
      html += " " + KYC.escapeHtml(hiddenWords() + " " + (hiddenOut === 1 ? "matches" : "match") +
        " and " + (hiddenOut === 1 ? "is" : "are") + " hidden.") + outToggle();
    }
    if (officials || answers) {
      html += " " + KYC.escapeHtml(officials && answers
        ? "The people, offices and places found below are each linked to the page about them."
        : officials ? "The people found below are listed elsewhere on the site, each linked to " +
          "the page about them."
        : "The offices, places and bodies found below are each linked to the page about them.");
    }
    return html + KYC.escapeHtml(zipWords());
  }

  function plural(n, one, many) {
    return n.toLocaleString() + " " + (n === 1 ? one : many);
  }

  /* -------------------------------------------------- the profiles' words */

  /* What the search reads and no card draws - careers, schools, platforms,
   * committees, funding, the campaign's words (emit.INDEX_WORDS) - is its
   * own file, loaded the first time a query is typed (KYC.loadWords), so a
   * reader who never searches never waits for it. Until it is in, the grid
   * lists who matches by name, place or office and says it is still
   * reading the rest; where it failed to load, it says the search looked
   * at names, places and offices only. Never "no profiles" for a person
   * whose words would have matched (rule 19). */
  var words = { loading: false, failed: false, failedFor: null };

  function wantWords() {
    if (!state.q || KYC.wordsHeld() || words.loading) return;
    // The Governors view reads its own cards' words (governorText), none
    // of the profiles': the file is asked for when Congress is shown again.
    if (governorsOn()) return;
    // A failed load is asked for again with the next query, not in a loop.
    if (words.failed && words.failedFor === state.q) return;
    words.loading = true;
    words.failed = false;
    KYC.loadWords().then(function (ok) {
      words.loading = false;
      words.failed = !ok;
      words.failedFor = ok ? null : state.q;
      if (listDrawn && state.q) apply({ keep: true });
    });
  }

  /* The words can arrive seconds after the first matches are drawn on a
   * slow phone, and by then a reader may have scrolled on (the grid
   * appending its next cards), opened a race's folds or be on a card.
   * Redrawn from the first card, all of that was lost, the defect rule 45
   * names ("closing a profile redrew the grid from its first card"; PR
   * #172 review). So a reader who has not moved since the draw sees it
   * drawn again as it would be now, the new matches in their places, and
   * one who has keeps their place: as many cards as were drawn, the folds
   * they opened, the card they were on, and the first thing in view where
   * it was on the screen. */
  var drawnTop = 0;
  var windowAtLeast = 0;

  function scroller(node) {
    for (var at = node && node.parentElement; at && at !== doc.body; at = at.parentElement) {
      var y = global.getComputedStyle ? global.getComputedStyle(at).overflowY : "";
      if ((y === "auto" || y === "scroll") && at.scrollHeight > at.clientHeight) return at;
    }
    return doc.scrollingElement || doc.documentElement;
  }

  /** Where *node* is: its race (or none) and its own key, a card's id or a
   *  fold's, so the same thing is found in the list drawn again. */
  function placeKey(node) {
    var race = node.closest("section[id]");
    var where = race && race !== node ? race.id + "|" : "|";
    if (node.matches("details")) {
      var key = node.getAttribute("data-out-race") || node.getAttribute("data-fold");
      if (key) return "fold" + where + key;
      var all = race ? race.querySelectorAll("details") : [];
      return "fold" + where + "#" + Array.prototype.indexOf.call(all, node);
    }
    if (node.matches("section[id]")) return "race|" + node.id;
    return "card" + where + (node.getAttribute("data-id") || "");
  }

  function findPlace(grid, key) {
    var found = null;
    Array.prototype.some.call(grid.querySelectorAll("details, section[id], [data-id]"), function (node) {
      if (placeKey(node) === key) { found = node; return true; }
      return false;
    });
    return found;
  }

  function keepPlace(draw) {
    var grid = doc.getElementById("results");
    var box = grid && scroller(grid);
    var opened = grid ? grid.querySelectorAll("details[open]") : [];
    var active = doc.activeElement;
    var on = grid && active && active !== grid && grid.contains(active) ? active : null;
    var drawn = grid && grid.classList.contains("card-grid") ? grid.querySelectorAll(".card[data-id]").length : 0;
    if (!grid || (Math.abs(box.scrollTop - drawnTop) < 2 && !opened.length && !on && drawn <= PAGE)) {
      draw();
      return;
    }
    var open = Array.prototype.map.call(opened, placeKey);
    var focus = on ? (on.matches("summary") && on.parentElement.matches("details")
      ? { key: placeKey(on.parentElement), summary: true }
      : on.closest("[data-id]") ? { key: placeKey(on.closest("[data-id]")) } : null) : null;
    var anchor = null;
    var top = 0;
    Array.prototype.some.call(grid.querySelectorAll("[data-id], section[id]"), function (node) {
      var r = node.getBoundingClientRect();
      if (r.bottom <= 0 || (!r.height && !r.width)) return false;
      anchor = placeKey(node);
      top = r.top;
      return true;
    });
    windowAtLeast = drawn;
    try {
      draw();
    } finally {
      windowAtLeast = 0;
    }
    open.forEach(function (key) {
      var fold = findPlace(grid, key);
      if (!fold || fold.open) return;
      fold.open = true;
      // A race's people out of the race are drawn now, not on the toggle
      // event the browser sends later, so the place below is found.
      if (fold.matches("[data-out-race]")) KYC.cards.fillOut(fold);
    });
    if (anchor) {
      var again = findPlace(grid, anchor);
      if (again) box.scrollTop += again.getBoundingClientRect().top - top;
    }
    drawnTop = box.scrollTop;
    if (focus) {
      var node = findPlace(grid, focus.key);
      if (node && focus.summary) node = node.querySelector("summary");
      if (node && node.focus) node.focus({ preventScroll: true });
    }
  }

  /** Whether a query's matches may still grow once the words are in. */
  function wordsPending() {
    return !!state.q && !KYC.wordsHeld();
  }

  /** The sentence the results line ends with while a query's words are
   *  not in, as markup; "" once they are. */
  function wordsNote() {
    if (!wordsPending()) return "";
    return ' <span class="search-words" role="status">' + KYC.escapeHtml(words.failed
      ? "The profiles’ own words (careers, schools, platforms, committees) did not load, so " +
        "this search looked at names, places and offices only. Search again, or reload the " +
        "page, to try again."
      : "Still reading the profiles’ own words (careers, schools, platforms, committees) for " +
        "this search: anyone they match is added in a moment.") + "</span>";
  }

  /* The results line says what is hidden, with the switch beside it:
   * "Showing 1,114 of 2,568" never said that 1,454 people out of the race
   * were left out (GRID-14). */
  function outToggle() {
    var show = state.eliminated === "show";
    return ' <button type="button" class="link-button" data-out-toggle aria-pressed="' +
      String(show) + '">' + (show ? "Hide them" : "Show them") + "</button>";
  }

  /* Who the "out of the race" switch hides, in words. A member who has
   * left Congress is not "out of the race" to a reader who asked for them:
   * on the January rehearsal "Vern Buchanan", who retired, was "1 person out
   * of the race (lost a primary, withdrew, or not on the ballot)". They are
   * counted apart, as the members they were. */
  function hiddenWords() {
    var out = hiddenOut - hiddenLeft;
    var parts = [];
    if (out) {
      parts.push(plural(out, "person", "people") +
        " out of the race (lost a primary, withdrew, or not on the ballot)");
    }
    if (hiddenLeft) {
      parts.push(plural(hiddenLeft, "member", "members") + " who " +
        (hiddenLeft === 1 ? "has" : "have") + " left Congress");
    }
    return parts.join(" and ");
  }

  function renderLabel(label, html) {
    label.innerHTML = html + capitalsNote();
  }

  /* A code that is a word, not typed in capitals, is read as words (rule
   * 5): "pa senate" matches words, not Pennsylvania's senators. The line
   * says what the code in capitals would name and offers that search. */
  function capitalsNote() {
    var hint = state.q ? KYC.queryHint(state.q) : null;
    if (!hint || !finds(hint.query)) return "";
    return '<span class="results-note"> ' + KYC.escapeHtml("For " + hint.label +
      ", type the code in capitals: ") + '<button type="button" class="link-button" data-capitals="' +
      KYC.escapeAttr(hint.query) + '">' + KYC.escapeHtml("Search “" + hint.query + "”") +
      "</button>.</span>";
  }

  /* Whether *query* would show anyone in this view under the reader's other
   * filters: offered under "House" only, or in the races view, the
   * capitals form of "pa senate" found nobody (the PR #252 second read). */
  function finds(query) {
    var kept = { q: state.q, scores: scores };
    state.q = query;
    scores = new Map();
    try {
      // The Senate view counts whom its seats show (a House delegate passes
      // its filter and sits under no seat).
      if (state.view === "senate" && KYC.senate) {
        return KYC.senate.render(data, races, { matches: senateMatches,
          showOut: state.eliminated === "show" }).people > 0;
      }
      var found = data.filter(matchesFilters);
      return state.view === "race" ? racesShown(found).length > 0 : found.length > 0;
    } finally {
      state.q = kept.q;
      scores = kept.scores;
    }
  }

  function gridLabel() {
    var n = visible.length;
    var html = "Showing " + KYC.escapeHtml(plural(n, "profile", "profiles") + narrowed());
    var out = visible.filter(hideable).length;
    if (state.eliminated === "show") {
      html += out ? KYC.escapeHtml(", " + out.toLocaleString() + " of them out of the race " +
        "(lost a primary, withdrew, or not on the ballot).") + outToggle() : ".";
    } else {
      // From the day after Election Day nobody is "still running": the
      // list holds who won and who lost (rule 63).
      var voted = KYC.electionStatus().phase === "post-election";
      // "Not on the ballot for their seat" once the new Congress sits lists
      // people neither in office nor on the ballot (recordChipWords).
      var leftWords = state.election === "notSeeking" && KYC.recordPhase();
      html += KYC.escapeHtml(": " + (leftWords
        ? recordChipWords().notSeeking.results
        : state.role === "candidate"
        ? (voted ? "candidates who were on the November ballot" : "candidates still running")
        : voted ? "people in office or who were on the November ballot"
        : "people in office or still running") + ".");
      if (hiddenOut) {
        html += " " + KYC.escapeHtml(hiddenWords() + " " +
          (hiddenOut === 1 ? "is" : "are") + " hidden.") + outToggle();
      }
    }
    // A closest-first order reorders the cards by market prices: said here
    // as the races view says it, or it reads as an order of the people.
    return html + challengerNote() + (closeSource() ? " " + KYC.escapeHtml(cardOrderWords()) : "") +
      KYC.escapeHtml(zipWords()) + wordsNote();
  }

  function cardOrderWords() {
    return "Cards ordered by their race, closest first by " +
      KYC.odds.sourceName(closeSource()) + "’s prices, the gap between its two highest; races " +
      "it does not price after them. Market prices are what traders pay, not polls or this " +
      "site’s forecast.";
  }

  /* The Challengers chip and the sidebar's "Challengers on the ballot"
   * count different people (GRID-12): the chip is the profiles, open-seat
   * candidates and those whose ballot status is not known among them; the
   * sidebar counts everyone on the ballot, profile or not. Said where the
   * chip's count is. */
  function challengerNote() {
    if (state.role !== "candidate") return "";
    var unknown = visible.filter(function (p) {
      var spec = KYC.standing(p, "card");
      return spec && spec.unknown;
    }).length;
    var election = (KYC.meta().election || {});
    var parts = [];
    if (unknown) {
      parts.push(plural(unknown, "of them has", "of them have") + " a ballot status this site " +
        "does not know, so the sidebar does not count them");
    }
    if (state.state === "all" && !state.q && election.renumbered) {
      // The sidebar's "with a profile here" counts them; this chip, which
      // is the filings, does not: they are under Sitting members. Once the
      // new Congress sits, only those who sit in it are (rule 67): on the
      // January rehearsal of 2026-11-10 Kevin Kiley, who lost and left, was
      // one of "11 ... who are under Sitting members here".
      var counted = plural(election.renumbered, "member", "members") + KYC.renumberedTail();
      var sitting = KYC.recordPhase() ? data.filter(function (p) {
        return p.renumbered && KYC.seated(p);
      }).length : election.renumbered;
      parts.push("the sidebar also counts " + counted + (sitting === election.renumbered
        ? (KYC.recordPhase() ? ", who sit in the new Congress, under Sitting members here"
          : ", who are under Sitting members here")
        : " (" + (sitting ? sitting + " of them sit in the new Congress, under Sitting members here"
          : "none of them sits in the new Congress") + ")"));
    }
    if (state.state === "all" && !state.q && election.winnersSeated) {
      // Once the new Congress sits, the winners it seated are members, not
      // filings: the sidebar's "with a profile here" counts them, this chip
      // does not (rule 73; summary.py winnersSeated, never a page's sum).
      // Before January, a special election's winner seated in December:
      // in Congress, not yet "the new Congress".
      parts.push("the sidebar also counts " + plural(election.winnersSeated, "person", "people") +
        " who won in 2026 and now sit in " + (KYC.recordPhase() ? "the new Congress" : "Congress") +
        ", under Sitting members here");
    }
    if (state.state === "all" && !state.q && election.challengersUnprofiled) {
      parts.push("the sidebar also counts " + election.challengersUnprofiled.toLocaleString() +
        " people on the ballot with no FEC filing over $5,000, and so no profile here");
    }
    return parts.length ? '<span class="results-note"> ' +
      KYC.escapeHtml(parts.join("; ").replace(/^./, function (c) { return c.toUpperCase(); }) +
        ".") + "</span>" : "";
  }

  function renderSenate(grid, empty, label, officials, answers) {
    var view = KYC.senate.render(data, races, {
      matches: senateMatches,
      showOut: state.eliminated === "show",
    });
    if (view.people) {
      // A sentence that ends: a screen reader heard the line and the note
      // after it as one (the PR #252 second read).
      renderLabel(label, KYC.escapeHtml("Showing " + plural(view.people, "profile", "profiles") +
        " across " + view.seats.toLocaleString() + " Senate seat" +
        (view.seats === 1 ? "" : "s") + narrowed() + "." + zipWords()) +
        wordsNote());
    } else {
      renderLabel(label, emptyLabel(officials, answers));
    }
    grid.className = "senate-view";
    grid.innerHTML = view.html;
    empty.hidden = view.people > 0 || officials || answers || wordsPending();
    showLegend(view.people > 0);
  }

  /* The key to the labels, only over cards it explains. */
  function showLegend(on) {
    var slot = doc.getElementById("statusLegend");
    if (slot) slot.hidden = !on;
  }

  function syncViewToggles() {
    syncFiltersCount();
    var race = doc.getElementById("raceViewToggle");
    var senate = doc.getElementById("senateViewToggle");
    if (race) race.setAttribute("aria-pressed", String(state.view === "race"));
    if (senate) senate.setAttribute("aria-pressed", String(state.view === "senate"));
  }

  /** The results drawn, and where the reader is when they are (keepPlace). */
  function render() {
    drawResults();
    var grid = doc.getElementById("results");
    if (grid) drawnTop = scroller(grid).scrollTop;
  }

  function drawResults() {
    var grid = doc.getElementById("results");
    var empty = doc.getElementById("noResults");
    var label = doc.getElementById("resultsLabel");
    renderActiveFilters();
    var officials = renderOfficials();
    var answers = renderAnswers();
    askZip();

    if (governorsOn()) {
      if (observer) { observer.disconnect(); observer = null; }
      renderGovernors(grid, empty, label);
      return;
    }

    if (state.view === "senate" && KYC.senate) {
      if (observer) { observer.disconnect(); observer = null; }
      renderSenate(grid, empty, label, officials, answers);
      return;
    }

    if (!visible.length) {
      renderLabel(label, emptyLabel(officials, answers));
      grid.innerHTML = "";
      // "Nothing matches" under the official who did (GRID-07), or the
      // office or place that did (rule 97), or over a match the
      // out-of-the-race switch hides: the line says which.
      // Nor while the profiles' words, which may match, are not in.
      empty.hidden = officials || answers || (hiddenOut > 0 && state.eliminated === "hide") ||
        wordsPending();
      showLegend(false);
      return;
    }
    empty.hidden = true;
    showLegend(true);

    if (state.view === "race") {
      if (observer) { observer.disconnect(); observer = null; }
      var list = racesShown(visible);
      var people = 0;
      var out = 0;
      list.forEach(function (entry) {
        entry.people.forEach(function (p) { if (offBallot(p)) out += 1; else people += 1; });
      });
      renderLabel(label, KYC.escapeHtml("Showing " + plural(list.length, "race", "races") +
        narrowed() + ": " + plural(people, "person", "people") + " on the ballot or holding " +
        "the seat" + (out ? ", and " + out.toLocaleString() + " out of the race folded under " +
        "each" : "") + ". " + raceOrderWords() + zipWords()) + wordsNote());
      grid.className = "";
      // The races, then which party the markets expect to hold each chamber.
      grid.innerHTML = raceSections(list) +
        (KYC.odds ? KYC.odds.control("senate") + KYC.odds.control("house") : "");
      return;
    }
    renderLabel(label, gridLabel());
    grid.className = "card-grid";
    renderWindow(grid, visible, 0, Math.max(PAGE, windowAtLeast));
  }

  /* The grid can hold 2,500 cards with every filter off. Building them all
   * at once made the first paint wait on 2,500 image elements; the page now
   * renders a screenful and appends the rest as the reader scrolls, the way
   * a feed does, with a button for anyone whose browser lacks the observer. */
  var PAGE = 120;
  var observer = null;

  /* Where the people with no birthdate start, under an age sort. */
  function firstUnknownAge(items) {
    if (!ageSort()) return -1;
    for (var i = 0; i < items.length; i++) if (KYC.ageOf(items[i]) === null) return i;
    return -1;
  }

  function renderWindow(grid, items, from, count) {
    // *count*: the first window may hold more than a page, as many cards as
    // the reader had appended when the list is drawn again (keepPlace).
    var size = count || PAGE;
    var slice = items.slice(from, from + size);
    var unknown = firstUnknownAge(items);
    var html = slice.map(function (item, i) {
      var divider = from + i === unknown
        ? '<p class="grid-divider" role="separator">No birthdate on record (' +
          (items.length - unknown).toLocaleString() + ")</p>"
        : "";
      return divider + card(item);
    }).join("");
    var more = from + size < items.length;
    if (from === 0) {
      grid.innerHTML = html;
    } else {
      var old = doc.getElementById("gridMore");
      if (old) old.remove();
      grid.insertAdjacentHTML("beforeend", html);
    }
    if (observer) { observer.disconnect(); observer = null; }
    if (!more) return;
    var remaining = items.length - from - size;
    grid.insertAdjacentHTML("beforeend",
      '<button type="button" class="btn grid-more" id="gridMore" data-from="' +
      (from + size) + '">Show ' + Math.min(PAGE, remaining) + " more of " +
      remaining.toLocaleString() + "</button>");
    var sentinel = doc.getElementById("gridMore");
    if (global.IntersectionObserver) {
      observer = new global.IntersectionObserver(function (entries) {
        if (entries.some(function (e) { return e.isIntersecting; })) {
          renderWindow(grid, items, from + size);
        }
      }, { rootMargin: "600px 0px" });
      observer.observe(sentinel);
    }
  }

  /* ------------------------------------------------------------ governors */

  /* The Governors chip shows every sitting governor's card and, grouped by
   * race, every race for governor on the Nov 3, 2026 ballot as the election
   * office's list - drawn by the state pages' and the map's own code
   * (KYC.stategov.governorCard, governorRace; rule 12). A governor is a
   * state official, never a profile (rule 27): no Congress profile is shown
   * beside them, and nothing here moves a count of Congress - the
   * sidebar's figures are the build's, and the results line counts
   * governors and races for governor in their own words. Their data,
   * data/stategov.js, is loaded the first time they are shown (rule 94's
   * on-demand pattern), never before the grid's first card. */
  var GOVERNORS = "governors";
  var govLoad = "";

  function governorsOn() {
    return state.chamber === GOVERNORS;
  }

  /* The filters only Congress's profiles answer: who sits or runs for it,
   * its 2026 election, its primaries' eliminated. With the governors on,
   * none is pressed - a pressed "Not seeking re-election" over every
   * governor read as a claim about each (PR #191 review) - and choosing
   * one shows Congress's profiles again (initChips). */
  var CONGRESS_ONLY = { role: true, election: true, eliminated: true };

  function governorsOnly() {
    if (!governorsOn()) return;
    state.role = "all";
    state.election = "all";
    state.eliminated = "hide";
    if (state.view === "senate") state.view = "grid";
  }

  /** True when the governors' data is in; otherwise asks for it once and
   *  draws again when it comes, or says it failed. A failed load is not
   *  asked for again until the reader chooses the governors anew
   *  (governorsRetry): asked on every draw, a refused file was asked for
   *  without end and the line never said it failed (PR #191 review). */
  function governorsReady() {
    if (!KYC.stategov) return false;
    if (KYC.stategov.loaded()) return true;
    if (govLoad === "loading" || govLoad === "failed") return false;
    govLoad = "loading";
    KYC.loadData("stategov.js", "kycStateGov", function (ok) {
      govLoad = ok && KYC.stategov.loaded() ? "" : "failed";
      if (governorsOn() && listDrawn) render();
    });
    return KYC.stategov.loaded();
  }

  /** The reader chose the governors again: a failed load may be tried once
   *  more. */
  function governorsRetry() {
    if (govLoad === "failed") govLoad = "";
  }

  var GOV_PARTY = {
    Democrat: function (g) { return g.partyKey === "D"; },
    Republican: function (g) { return g.partyKey === "R"; },
    Independent: function (g) { return g.partyKey !== "D" && g.partyKey !== "R"; },
  };

  /* The query read as the grid reads it (rule 5): a state's whole name or
   * code, or a place in it, is that state, never text - "Kansas" is not in
   * Arkansas, "va" not in Nevada; anything else matches where each of its
   * words starts. A query naming a district in no state names no governor. */
  function governorQuery() {
    if (!state.q) return null;
    var place = KYC.queryPlace(state.q);
    if (place) return { state: place.any ? "" : place.state || "" };
    // A place's page name among other words is read as the name the
    // cards' text holds, as the grid reads it (KYC.matchWords).
    var folded = KYC.matchWords(KYC.searchFold(state.q));
    return {
      terms: folded.split(" ").filter(Boolean).map(function (term) {
        return new RegExp("(?:^|[^a-z0-9])" + term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      }),
    };
  }

  /** Whether a governor's state, office and words, or its race's, answer
   *  the query. */
  function governorText(query, code, words) {
    if (!query) return true;
    if (query.terms === undefined) return query.state === code;
    var text = " " + KYC.searchFold([KYC.matchName(code), "governor"].concat(words).join(" · "));
    return query.terms.every(function (t) { return t.test(text); });
  }

  /* What narrowed the governors, in words: a place query is the state it
   * names ("in Kansas"), never a Congress seat's label. */
  function governorsNarrowed(query) {
    var text = "";
    if (query && query.terms !== undefined) text += " matching “" + typed() + "”";
    else if (query && !query.state) text += " for “" + typed() + "”";
    else if (query && query.state !== state.state) text += " in " + KYC.placeWords(query.state);
    if (state.state !== "all") text += " in " + KYC.placeWords(state.state);
    return text;
  }

  function candidateWords(sg, code) {
    var list = ((sg.ballotOf(code) || {}).offices.governor.candidates || {}).candidates || [];
    return list.map(function (p) { return [p.name, p.party, p.runningMate].filter(Boolean).join(" "); });
  }

  function renderGovernors(grid, empty, label) {
    showLegend(false);
    empty.hidden = true;
    var sg = KYC.stategov;
    if (!governorsReady()) {
      grid.className = "";
      grid.innerHTML = "";
      label.textContent = !sg || govLoad === "failed"
        ? "The governors’ data did not load, so they are not shown. Reloading the page usually fixes it."
        : "Loading the governors…";
      return;
    }
    var past = KYC.electionStatus(2026).phase === "post-election";
    var query = governorQuery();
    var codes = sg.codes().filter(function (code) {
      return state.state === "all" || state.state === code;
    }).sort(function (a, b) { return KYC.stateName(a).localeCompare(KYC.stateName(b)); });
    var raced = codes.filter(function (code) {
      return sg.governorUp(code) && governorText(query, code, candidateWords(sg, code));
    });
    // Grouped by race: the races for governor.
    if (state.view === "race") {
      label.innerHTML = KYC.escapeHtml("Showing " + plural(raced.length, "race", "races") + " for governor " +
        (past ? (raced.length === 1 ? "that was on" : "that were on") : "on") + " the Nov 3, 2026 ballot" +
        governorsNarrowed(query) + ": each the " +
        "election office’s list of candidates, in surname order. Governors and their candidates are " +
        "state officials and candidates, listed apart from the profiles of Congress and in none of " +
        "its counts." + (state.party !== "all" ? " Each race lists everyone on its ballot, whatever the " +
          "party filter." : "") + zipWords());
      grid.className = "gov-view";
      grid.innerHTML = raced.map(function (code) {
        return '<section class="gov-view-race" id="' + KYC.escapeAttr("governor-race-" + code) + '">' +
          '<h2 class="race-state-heading">' + KYC.escapeHtml(sg.raceHeading(code)) +
          ' <a class="race-state-link" href="' + KYC.escapeAttr(KYC.stateUrl(code) + "#governor-race") + '">' +
          KYC.escapeHtml(KYC.stateName(code)) + " &rsaquo;</a></h2>" +
          sg.governorRace(code, { role: true }) + "</section>";
      }).join("");
      if (!raced.length) {
        label.textContent = "No race for governor on the Nov 3, 2026 ballot" + governorsNarrowed(query) + "." +
          zipWords();
      }
      return;
    }
    var shown = codes.filter(function (code) {
      var g = (sg.state(code) || {}).governor;
      if (!g) return false;
      if (state.party !== "all" && GOV_PARTY[state.party] && !GOV_PARTY[state.party](g)) return false;
      return governorText(query, code, [g.name, g.party]);
    });
    label.innerHTML = KYC.escapeHtml("Showing " + plural(shown.length, "governor", "governors") +
      governorsNarrowed(query) +
      ": state officials, listed apart from the profiles of Congress and in none of its counts. " +
      "Each name leads to its state’s page. Group by race for the people on the " +
      "Nov 3, 2026 ballot for governor." + zipWords());
    grid.className = "gcard-grid gov-view";
    grid.innerHTML = shown.map(function (code) {
      return sg.governorCard(code, { brief: true });
    }).join("");
    if (!shown.length) {
      // A candidate's name finds their race, not a governor (PR #191
      // review: "Bottoms" read "No governor matches").
      var races = query && query.terms !== undefined ? raced.length : 0;
      label.innerHTML = KYC.escapeHtml("No governor" + (governorsNarrowed(query) || " matches these filters") +
        ".") + (races ? " " + KYC.escapeHtml(plural(races, "race", "races") + " for governor " +
          (races === 1 ? "lists" : "list") + " a candidate matching it: ") +
          '<button type="button" class="btn" data-gov-races>Group by race</button>' : "") +
        KYC.escapeHtml(zipWords());
    }
  }

  /* -------------------------------------------------- other officials */

  /* The header's search looks site-wide, and a reader types the names in
   * the news: "Hegseth", "Sotomayor", "Kristi Noem", a governor, a judge.
   * They are not candidates, so never profiles (rule 27): they are listed
   * apart, each linking to the page that is about them - the federal
   * page's dialog, a court's page, a state's page (GRID-07, FEDERAL-03).
   * So are members who left this Congress, with when and who holds the
   * seat now (GRID-08). Their data is fetched the first time a query is
   * typed (KYC.loadData). */
  var OFFICIAL_LIMIT = 8;
  var officialIndex = null;
  // The files asked for and not yet answered. One that fails to load is
  // asked for again with the next query (KYC.loadData allows it).
  var officialsPending = {};

  var OFFICIAL_FILES = [["federal.js", "kycFederal"], ["judiciary/index.js", "kycJudgesIndex"],
    ["stategov.js", "kycStateGov"]];

  function wantOfficials() {
    OFFICIAL_FILES.forEach(function (pair) {
      var file = pair[0];
      if (global[pair[1]] !== undefined || officialsPending[file]) return;
      officialsPending[file] = true;
      KYC.loadData(file, pair[1], function (ok) {
        officialsPending[file] = false;
        if (ok) officialsArrived();
      });
    });
  }

  /* A file that arrives after the list was drawn: the officials are
   * matched again, and an empty list's line and empty state with them. */
  function officialsArrived() {
    officialIndex = null;
    if (!listDrawn) return;
    if (!visible.length || state.view === "senate") render();
    else { renderOfficials(); renderAnswers(); }
  }

  var KIND_ORDER = { executive: 0, justice: 1, governor: 2, officer: 3, judge: 4, candidate: 5 };
  var STATE_OFFICES = [["governor", "Governor"], ["lt", "Lieutenant Governor"],
    ["ag", "Attorney General"], ["sos", "Secretary of State"]];

  /* An officer row is shown only where the state's page names them as the
   * holder (kyc-search.js, which answers "Ohio governor" by the same test). */
  var namedHolder = KYC.answers.namedHolder;

  /* A title before a name is how a reader writes it - "Judge Boasberg",
   * "Secretary Rubio", "Gov. DeWine" - and no official's name holds it
   * (rule 97). */
  var TITLE_BEFORE = /^(?:(?:the )?(?:chief )?(?:judge|justice|secretary|sec|governor|gov|lieutenant governor|lt gov|attorney general|ag|president|vice president|vp|director|administrator|ambassador|acting|senator|sen|representative|rep|congressman|congresswoman|delegate) )+(?=\S)/;

  function officialQuery(q) {
    var folded = KYC.searchFold(q);
    var bare = folded.replace(TITLE_BEFORE, "");
    return bare || folded;
  }

  function buildOfficialIndex() {
    var rows = [];
    var seen = {};
    var add = function (row) {
      var key = row.id || row.kind + ":" + row.state + ":" + KYC.searchFold(row.name);
      if (seen[key]) return;
      seen[key] = true;
      rows.push(row);
    };
    var federal = global.kycFederal;
    if (federal) {
      [federal.president, federal.vicePresident].forEach(function (p) {
        if (p && p.id && p.name) {
          add({ id: p.id, name: p.name, kind: "executive", role: p.office, also: p.also,
                href: "federal/index.html#/official/" + encodeURIComponent(p.id) });
        }
      });
      (federal.offices || []).forEach(function (office) {
        var h = office.holder;
        if (!h || !h.id || !h.name) return;
        var role = KYC.holderRole(office);
        add({ id: h.id, name: h.name, kind: "executive",
              role: (role.acting ? "Acting " : "") + (role.title || office.office), also: h.also,
              href: "federal/index.html#/official/" + encodeURIComponent(h.id) });
      });
      ((federal.supremeCourt || {}).members || []).forEach(function (j) {
        add({ id: j.id, name: j.name, kind: "justice",
              role: ((j.justice && j.justice.role) || "Justice") + ", Supreme Court",
              href: "federal/index.html#/official/" + encodeURIComponent(j.id) });
      });
    }
    var courts = {};
    ((federal || {}).courts || []).forEach(function (c) { courts[c.id] = c; });
    (global.kycJudgesIndex || []).forEach(function (row) {
      if (!row[2] || !row[2].length) return;
      // The states their courts sit for, so a state filter keeps them.
      var served = {};
      row[2].forEach(function (c) {
        ((courts[c] || {}).states || []).forEach(function (code) { served[code] = true; });
      });
      add({ id: row[0], name: row[1], alt: row[4], kind: "judge", states: served,
            role: "Judge, " + row[2].map(function (c) { return (courts[c] || {}).name || c; })
              .join("; ") + (row[3] === "senior" ? " (senior status)" : ""),
            href: "courts/" + row[2][0] + ".html#/official/" + encodeURIComponent(row[0]) });
    });
    var states = (global.kycStateGov || {}).states || {};
    Object.keys(states).forEach(function (code) {
      STATE_OFFICES.forEach(function (pair) {
        var off = states[code][pair[0]];
        if (!namedHolder(off)) return;
        add({ name: off.name, state: code, kind: pair[0] === "governor" ? "governor" : "officer",
              role: (off.title || pair[1]) + ", " + KYC.stateName(code), also: off.also,
              href: KYC.stateUrl(code) + "#state-government" });
      });
    });
    /* The candidates each election office lists for a statewide office on
     * the Nov 3 ballot (kyc/statewide.py, rule 91), as the list names them,
     * linked to the state page that lists them. Never to a profile card of
     * the same name: the list gives no id that says it is the same person
     * (rule 25). A holder the list names is already listed above, for the
     * office they hold. The name is the one the page shows; the list's own
     * form ("Lombardo, Joseph") still finds them. From the day after the
     * election it is in the past tense, as the state page's block is, and a
     * candidate for governor whom the race's result as this site has
     * checked it names says it, in the card's words (KYC.stategov.resultWhat,
     * rule 107); a new governor's row beside "Was a candidate" is two true
     * things, not one person counted twice. */
    var past = KYC.electionStatus(2026).phase === "post-election";
    // The District's own record too: its attorney general's candidates on
    // the Board of Elections' list (ballot2026.DISTRICT), though it holds no
    // governor's record among the states.
    var district = (global.kycStateGov || {}).district || {};
    Object.keys(states).concat(Object.keys(district).filter(function (code) {
      return !states[code];
    })).forEach(function (code) {
      var entry = states[code] || district[code];
      var offices = (entry.ballot2026 || {}).offices || {};
      STATE_OFFICES.forEach(function (pair) {
        var item = offices[pair[0]];
        if (!item || !item.up || !item.candidates) return;
        item.candidates.candidates.forEach(function (c) {
          if (c.holder && namedHolder(entry[pair[0]])) return;
          var what = (c.writeIn ? "write-in candidate for " : "candidate for ") + pair[1] + ", " +
            KYC.stateName(code);
          var result = pair[0] === "governor" && KYC.stategov.resultWhat
            ? KYC.stategov.resultWhat(c, code) : "";
          add({ name: c.name, alt: c.printed, state: code, kind: "candidate",
                role: result || (past ? "Was a " + what + ", on the Nov 3, 2026 ballot"
                  : what.charAt(0).toUpperCase() + what.slice(1) + " (Nov 3, 2026 ballot)"),
                also: c.also, href: KYC.stateUrl(code) + "#state-government" });
        });
      });
    });
    return rows;
  }

  /* Which of the officials' files the index was built from: one that
   * arrives later rebuilds it. */
  function officialsLoaded() {
    return OFFICIAL_FILES.map(function (pair) { return global[pair[1]] ? 1 : 0; }).join("");
  }
  var officialsBuiltFrom = "";

  /* `[{row, score}]` for the officials *state.q* names (KYC.nameScore; a
   * state's name lists its governor and officers, at 1). A state filter
   * keeps a state's own officers and the judges whose courts sit for it;
   * the federal executive and the justices serve every state. */
  function officialMatches() {
    if (!state.q) return [];
    if (!officialIndex || officialsBuiltFrom !== officialsLoaded()) {
      officialsBuiltFrom = officialsLoaded();
      officialIndex = buildOfficialIndex();
    }
    var place = KYC.queryPlace(state.q);
    var hits = [];
    officialIndex.forEach(function (row) {
      if (state.state !== "all") {
        if (row.state && row.state !== state.state) return;
        if (row.states && !row.states[state.state]) return;
      }
      var s;
      if (place) {
        // A state's officers answer the state's name, not its members of
        // Congress ("Ohio delegation").
        s = !place.chamber && !place.seated && place.district === undefined &&
          row.state === place.state ? 1 : -1;
      } else {
        s = KYC.nameScore(officialQuery(state.q), [row.name, row.alt]);
      }
      if (s >= 0) hits.push({ row: row, score: s });
    });
    return hits.sort(function (a, b) {
      return a.score - b.score || KIND_ORDER[a.row.kind] - KIND_ORDER[b.row.kind] ||
        a.row.name.localeCompare(b.row.name);
    });
  }

  function departedMatches() {
    var rows = KYC.meta().departed || [];
    if (!state.q) return [];
    var place = KYC.queryPlace(state.q);
    var hits = [];
    rows.forEach(function (row) {
      if (state.state !== "all" && row.state !== state.state) return;
      var s = 1;
      if (place) {
        if (row.state !== place.state && !place.any) return;
        if (place.chamber && row.chamber !== place.chamber) return;
        if (place.district !== undefined && row.district !== place.district &&
            !(place.district === 1 && row.district === 0)) return;
      } else {
        s = KYC.nameScore(officialQuery(state.q), [row.name].concat(row.aliases || []));
      }
      if (s >= 0) hits.push({ row: row, score: s });
    });
    return hits.sort(function (a, b) { return a.score - b.score; });
  }

  /* Only the best kind of match among the officials and the members who
   * left, and no surname-only namesake once a full name has named
   * someone: "Lindsey Graham" listed two judges named Graham above her,
   * and "Mark Kelly" a governor, a lieutenant governor and six judges
   * beside his card. A word found only in part ("Roberts" in "Robertson")
   * goes once one is found whole. */
  function bestHits(found, gone) {
    var best = Infinity;
    found.concat(gone).forEach(function (h) { best = Math.min(best, h.score); });
    var keep = function (h) {
      if (h.score === 2) return best === 2 && bestProfile > 1;
      if (h.score === 1.5) return best === 1.5;
      return true;
    };
    return { found: found.filter(keep), gone: gone.filter(keep) };
  }

  /* The seat in the words the place gives it (rule 75): Puerto Rico's
   * Resident Commissioner, a delegate, never a territory's "Representative". */
  function seatWords(row) {
    if (row.chamber === "Senate") return "U.S. Senator from " + KYC.stateName(row.state);
    var title = ((KYC.meta().states || {})[row.state] || {}).delegateTitle;
    // The place as a sentence names it: one table, kyc.js's (rule 12).
    if (title) return title + " from " + KYC.placeWords(row.state);
    return "U.S. Representative, " + row.state + "-" + (row.district ? row.district : "AL");
  }

  /* The day is congress-legislators' end of the term, said as theirs: it
   * can be a day from the chamber's own record (Doug LaMalfa's term ends
   * there on January 5, 2026; the House Clerk records his death on January
   * 6), and "Left Congress on" stated it as the fact. */
  function departedRow(row) {
    var holder = row.holder ? String(row.holder.name) : "";
    var now = row.holder
      ? "The seat is now held by " + '<a href="#/profile/' +
        KYC.escapeAttr(encodeURIComponent(row.holder.id)) + '">' + KYC.escapeHtml(holder) + "</a>" +
        (/\.$/.test(holder) ? "" : ".")
      : "Congress’s membership list seats nobody there now.";
    return '<li class="official-row"><span class="official-name">' + KYC.escapeHtml(row.name) +
      '</span> <span class="official-role">Former ' + KYC.escapeHtml(seatWords(row)) +
      ". Left during this Congress; congress-legislators ends the term on " +
      KYC.escapeHtml(KYC.dateWords(row.left)) + ". " + now + "</span>" +
      // The office they hold now on this site, by id (rule 105): J.D.
      // Vance's dialog as Vice President.
      KYC.alsoHtml(row, { tag: "span", cls: "official-also" }) + "</li>";
  }

  function officialRows(hits) {
    return '<ul class="official-list">' + hits.map(function (h) {
      var row = h.row;
      return '<li class="official-row"><a class="official-name" href="' +
        KYC.escapeAttr(row.href) + '">' + KYC.escapeHtml(row.name) + "</a> " +
        '<span class="official-role">' + KYC.escapeHtml(row.role) + "</span>" +
        // Their other roles on this site, joined by ids (rule 105).
        KYC.alsoHtml(row, { tag: "span", cls: "official-also" }) + "</li>";
    }).join("") + "</ul>";
  }

  /* Officials, then the statewide candidates under their own heading: a
   * candidate who holds no office is not an "official" (PR #109 review). */
  function officialList(found) {
    var shown = found.slice(0, OFFICIAL_LIMIT);
    var held = shown.filter(function (h) { return h.row.kind !== "candidate"; });
    var running = shown.filter(function (h) { return h.row.kind === "candidate"; });
    var past = KYC.electionStatus(2026).phase === "post-election";
    // The places among the candidates, in their own words (rule 75): a
    // territory's and the District's offices are never "statewide" (the
    // District's attorney general, ballot2026.DISTRICT; a territory's
    // governor or attorney general).
    var gov = global.kycStateGov || {};
    var meta = KYC.meta().states || {};
    var kinds = ["statewide", "territorial", "District"].filter(function (kind) {
      return running.some(function (h) {
        var code = h.row.state;
        var own = (gov.district || {})[code] && !(gov.states || {})[code] ? "District"
          : (meta[code] || {}).territory ? "territorial" : "statewide";
        return own === kind;
      });
    });
    var whose = kinds.length === 1 && kinds[0] === "statewide" ? "Statewide candidates "
      : "Candidates for " + (kinds.length < 3 ? kinds.join(" and ")
        : kinds.slice(0, -1).join(", ") + " and " + kinds[kinds.length - 1]) + " offices ";
    return (held.length
      ? '<h2 class="official-results-title">Other officials</h2>' +
        '<p class="official-results-note">Listed for the office they hold now, each linked to ' +
        "the page about it. Anyone also running for Congress has a profile card as well.</p>" +
        officialRows(held)
      : "") +
      (running.length
        ? '<h2 class="official-results-title official-candidates-title">' + KYC.escapeHtml(whose) +
          (past ? "who were " : "") + "on the Nov 3, 2026 ballot</h2>" +
          '<p class="official-results-note">As each election office’s list names them, each ' +
          "linked to the " + (kinds.length === 1 && kinds[0] === "statewide" ? "state " : "") +
          "page that lists them. A candidate here is not matched to a " +
          "profile card by name: the lists carry no id.</p>" + officialRows(running)
        : "") +
      (found.length > OFFICIAL_LIMIT
        ? '<p class="official-results-note">' + (found.length - OFFICIAL_LIMIT).toLocaleString() +
          ' more. The <a href="federal/index.html#courts">federal page</a> searches every judge, ' +
          'and <a href="states/index.html">each state’s page</a> lists its officers.</p>'
        : "");
  }

  function departedList(gone) {
    return '<h2 class="official-results-title">Former members of this Congress</h2>' +
      '<ul class="official-list">' + gone.map(function (h) { return departedRow(h.row); }).join("") +
      "</ul>" +
      '<p class="official-results-note">From the congress-legislators project’s record of past ' +
      "members. It gives the day it ends each term, which can differ by a day from the House " +
      "Clerk’s or the Senate’s record, and not why the member left.</p>";
  }

  /** Draws the officials and former members the query names; true when
   *  there are any. */
  function renderOfficials() {
    var box = doc.getElementById("officialResults");
    if (!box) return false;
    if (!state.q) { box.hidden = true; box.innerHTML = ""; return false; }
    wantOfficials();
    var hits = bestHits(officialMatches(), departedMatches());
    // A query the answers read as an office, a court or a place ("Ohio
    // Supreme Court") is not a surname: a judge named Court beside the
    // court asked for answered the same query twice, two ways.
    if (answersFor().count) {
      var whole = function (h) { return h.score < 2; };
      hits = { found: hits.found.filter(whole), gone: hits.gone.filter(whole) };
    }
    var found = hits.found;
    // The governors' own cards answer for them below: listed here too,
    // Brian Kemp was named twice, a link above his card (PR #191 review).
    if (governorsOn() && state.view !== "race") {
      found = found.filter(function (h) { return h.row.kind !== "governor"; });
    }
    var gone = hits.gone;
    if (!found.length && !gone.length) { box.hidden = true; box.innerHTML = ""; return false; }
    // The block with the better match first: a former member named in
    // full above a judge found by a word.
    var goneFirst = gone.length && (!found.length || gone[0].score < found[0].score);
    var parts = [found.length ? officialList(found) : "", gone.length ? departedList(gone) : ""];
    // Namesakes are listed as namesakes (bestHits keeps them only when
    // nobody answers to the whole name).
    var first = (goneFirst ? gone : found)[0];
    var namesakes = first.score === 2
      ? '<p class="official-results-note">Nobody below answers to “' + KYC.escapeHtml(typed()) +
        "”: each shares the surname alone.</p>"
      : "";
    box.innerHTML = namesakes + (goneFirst ? parts[1] + parts[0] : parts[0] + parts[1]);
    box.hidden = false;
    return true;
  }

  /* ------------------------------------------- offices, places, bodies */

  /* What the search names that is not a person: an office and who holds
   * it, a county, a legislature, a committee, a court, a ballot question
   * (kyc-search.js, rule 97). Its data is fetched when a query needs it;
   * what arrives later draws the answers again. */
  var answersPending = {};

  function wantAnswers(wants) {
    wants.forEach(function (pair) {
      var file = pair[0];
      if (global[pair[1]] !== undefined || answersPending[file]) return;
      answersPending[file] = true;
      KYC.loadData(file, pair[1], function (ok) {
        answersPending[file] = false;
        if (ok) answersArrived();
      });
    });
  }

  function answersArrived() {
    if (!listDrawn) return;
    if (!visible.length || state.view === "senate") render();
    else { renderOfficials(); renderAnswers(); }
  }

  /** The answers to what was typed (memoised in kyc-search.js). A bare
   *  word is tried as a county's or a tribe's name only when no profile
   *  answers it. */
  function answersFor() {
    if (!state.q || !KYC.answers) return { html: "", wants: [], count: 0 };
    return KYC.answers.answer(typed(), { alone: !visible.length });
  }

  /** Draws the answers the query names; true when there are any. */
  function renderAnswers() {
    var box = doc.getElementById("searchAnswers");
    if (!box || !KYC.answers) return false;
    if (!state.q) { box.hidden = true; box.innerHTML = ""; return false; }
    var found = answersFor();
    wantAnswers(found.wants);
    if (!found.html) { box.hidden = true; box.innerHTML = ""; return false; }
    if (box.innerHTML !== found.html) box.innerHTML = found.html;
    box.hidden = false;
    return true;
  }

  /* ----------------------------------------------------------- the list */

  /* The sidebar names the view: Congress for the sitting members,
   * Candidates otherwise (pages.nav_groups). Every redraw passes here, a
   * chip's as much as a link's. */
  function syncNav() {
    // The governors are neither Congress nor its candidates.
    var here = governorsOn() ? "" : state.role === "member" ? "congress" : "candidates";
    Array.prototype.forEach.call(doc.querySelectorAll('.site-nav [data-nav="candidates"], ' +
        '.site-nav [data-nav="congress"]'), function (link) {
      if (link.getAttribute("data-nav") === here) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  }

  /* `quiet` renders without writing the filters into the URL, for the grid
   * drawn underneath a profile someone landed on directly - writing it then
   * would replace the profile link they arrived on. */
  function apply(opts) {
    wantWords();
    syncStateLink();
    syncViewToggles();
    syncSort();
    syncNav();
    syncChips();
    scores = new Map();
    hiddenOut = 0;
    hiddenLeft = 0;
    bestProfile = Infinity;
    visible = data.filter(matches);
    var order = SORTS[state.sort] || SORTS.region;
    // Best match first, then the chosen order (GRID-05): "Mike Johnson" put
    // a challenger whose text mentions him ahead of the Speaker.
    visible.sort(state.q ? function (a, b) { return score(a) - score(b) || order(a, b); } : order);
    listDrawn = true;
    // The words arrived for the query drawn: the same view, found again,
    // where the reader left it (keepPlace).
    if (opts && opts.keep) {
      keepPlace(render);
      return;
    }
    if (opts && opts.quiet) {
      drawnFor = "{}";
      render();
      return;
    }
    KYC.router.writeFilters({
      q: state.q,
      chamber: state.chamber,
      party: state.party,
      role: state.role,
      state: state.state,
      election: state.election,
      eliminated: state.eliminated === "show" ? "show" : "",
      sort: state.sort === "region" ? "" : state.sort,
      view: state.view === "grid" ? "" : state.view,
    });
    drawnFor = JSON.stringify(KYC.router.read().params || {});
    render();
  }

  /* --------------------------------------------------------------- chrome */

  /** Chips within a group are mutually exclusive; clicking the active one in
   *  an optional group clears it. */
  function syncChips() {
    Array.prototype.forEach.call(
      doc.querySelectorAll("[data-group]"),
      function (chip) {
        var group = chip.getAttribute("data-group");
        var active = state[group] === chip.getAttribute("data-value");
        chip.setAttribute("aria-pressed", String(active));
      }
    );
    syncFiltersCount();
  }

  /* On a phone the chips fold behind one button, which says how many are on
   * so a filtered grid never looks like the whole field - the state among
   * them: #/?state=TX showed 86 people with nothing on screen saying Texas
   * (GRID-22). */
  function activeFilters() {
    return ["chamber", "role", "party", "election"].filter(function (group) {
      return state[group] && state[group] !== "all";
    }).length + (state.eliminated === "show" ? 1 : 0) + (state.view !== "grid" ? 1 : 0) +
      (state.state !== "all" ? 1 : 0);
  }

  function syncFiltersCount() {
    var count = doc.getElementById("filtersCount");
    if (!count) return;
    var n = activeFilters();
    count.textContent = n ? "(" + n + " on)" : "";
  }

  /* What is on, as chips that each take one thing off, and "Clear all"
   * (GRID-11, GRID-22): the toolbar's "All" reset the chamber only, beside
   * other filters still pressed, and on a phone the chips are folded away. */
  /* Values with no chip any more, kept so links shared under them work:
   * the bar read "On: contested ×". */
  var LEGACY_CHIPS = { "election:contested": "Races with someone besides the holder running" };

  function chipText(group, value) {
    var chip = doc.querySelector('[data-group="' + group + '"][data-value="' + value + '"]');
    return chip ? chip.textContent.replace(/\s+/g, " ").trim()
      : LEGACY_CHIPS[group + ":" + value] || value;
  }

  function onFilters() {
    var on = [];
    if (state.q) on.push(["q", "“" + typed() + "”"]);
    if (state.state !== "all") on.push(["state", KYC.stateName(state.state)]);
    ["chamber", "role", "party", "election"].forEach(function (group) {
      if (state[group] !== "all") on.push([group, chipText(group, state[group])]);
    });
    if (state.eliminated === "show") on.push(["eliminated", chipText("eliminated", "show")]);
    if (state.view === "race") on.push(["view", "Grouped by race"]);
    if (state.view === "senate") on.push(["view", "Senate seats by year"]);
    return on;
  }

  function renderActiveFilters() {
    var bar = doc.getElementById("activeFilters");
    if (!bar) return;
    var on = onFilters();
    if (!on.length) { bar.hidden = true; bar.innerHTML = ""; return; }
    bar.hidden = false;
    bar.innerHTML = '<span class="active-filters-label">On:</span> ' + on.map(function (pair) {
      return '<button type="button" class="chip chip-remove" data-clear="' + pair[0] +
        '" aria-label="' + KYC.escapeAttr("Remove " + pair[1]) + '">' + KYC.escapeHtml(pair[1]) +
        ' <span aria-hidden="true">×</span></button>';
    }).join(" ") + ' <button type="button" class="chip chip-clear" data-clear="all">Clear all</button>';
  }

  var RESET = { q: "", chamber: "all", role: "all", party: "all", election: "all",
                eliminated: "hide", state: "all", view: "grid" };

  function clearFilter(key) {
    var keys = key === "all" ? Object.keys(RESET) : [key];
    keys.forEach(function (k) { state[k] = RESET[k]; });
    if (keys.indexOf("q") !== -1) doc.getElementById("searchInput").value = "";
    if (keys.indexOf("state") !== -1) doc.getElementById("stateSelect").value = "all";
    apply();
  }

  function initActiveFilters() {
    var bar = doc.getElementById("activeFilters");
    if (!bar) return;
    bar.addEventListener("click", function (event) {
      var chip = event.target.closest("[data-clear]");
      if (!chip) return;
      clearFilter(chip.getAttribute("data-clear"));
      var next = bar.querySelector("[data-clear]");
      (next || doc.getElementById("searchInput")).focus();
    });
  }

  function initFiltersToggle() {
    var toggle = doc.getElementById("filtersToggle");
    if (!toggle) return;
    var bar = toggle.closest(".toolbar");
    toggle.addEventListener("click", function () {
      var open = bar.getAttribute("data-filters") !== "open";
      bar.setAttribute("data-filters", open ? "open" : "closed");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  function initChips() {
    doc.querySelector(".toolbar").addEventListener("click", function (event) {
      var chip = event.target.closest("[data-group]");
      if (!chip) return;

      var group = chip.getAttribute("data-group");
      var value = chip.getAttribute("data-value");
      var optional = chip.hasAttribute("data-optional");

      var cleared = group === "eliminated" ? "hide" : "all";
      // A filter only Congress's profiles answer, chosen over the
      // governors, shows Congress's (governorsOnly).
      if (governorsOn() && CONGRESS_ONLY[group]) state.chamber = "all";
      if (group === "chamber" && value === GOVERNORS) governorsRetry();
      state[group] = optional && state[group] === value ? cleared : value;
      governorsOnly();
      syncChips();
      apply();
    });

    var toggle = doc.getElementById("raceViewToggle");
    toggle.addEventListener("click", function () {
      state.view = state.view === "race" ? "grid" : "race";
      toggle.setAttribute("aria-pressed", String(state.view === "race"));
      apply();
    });

    var senate = doc.getElementById("senateViewToggle");
    if (senate) {
      senate.addEventListener("click", function () {
        state.view = state.view === "senate" ? "grid" : "senate";
        if (state.view === "senate" && governorsOn()) state.chamber = "all";
        apply();
      });
    }
  }

  /* The answers' buttons: "Find who represents you", and a ZIP code typed
   * with an office ("state senator 43215"), asked of the lookup in the
   * hero. Buttons, not "#findrep" links, which the router would read as a
   * view and clear the search. */
  function initAnswers() {
    var box = doc.getElementById("searchAnswers");
    if (!box) return;
    box.addEventListener("click", function (event) {
      var ask = event.target.closest("[data-findrep-zip]");
      if (ask && KYC.findRep) {
        KYC.findRep.ask(ask.getAttribute("data-findrep-zip"));
        KYC.findRep.reveal();
        return;
      }
      if (event.target.closest("[data-findrep-reveal]") && KYC.findRep) KYC.findRep.reveal();
    });
  }

  /* The results line's own switch for the people out of the race. */
  function initLabel() {
    var label = doc.getElementById("resultsLabel");
    label.addEventListener("click", function (event) {
      if (event.target.closest("[data-gov-races]")) {
        state.view = "race";
        apply();
        return;
      }
      var capitals = event.target.closest("[data-capitals]");
      if (capitals) {
        var input = doc.getElementById("searchInput");
        state.q = capitals.getAttribute("data-capitals");
        if (input) input.value = state.q;
        apply();
        // The button is gone with the line it was in: focus goes back to
        // the query, or on a touch screen, where that would open the
        // keyboard over the cards just drawn, to the line that now says
        // what they are.
        var touch = !!(global.matchMedia && global.matchMedia("(pointer: coarse)").matches);
        if (input && !touch) {
          input.focus({ preventScroll: true });
        } else {
          label.setAttribute("tabindex", "-1");
          label.focus({ preventScroll: true });
        }
        return;
      }
      if (!event.target.closest("[data-out-toggle]")) return;
      state.eliminated = state.eliminated === "show" ? "hide" : "show";
      apply();
      var again = label.querySelector("[data-out-toggle]");
      if (again) again.focus();
    });
  }

  function initStateFilter() {
    var select = doc.getElementById("stateSelect");
    var intro = doc.getElementById("introState");
    var seen = {};
    data.forEach(function (item) {
      if (item.state && item.state !== "N/A") seen[item.state] = true;
    });
    Object.keys(seen).sort(function (a, b) {
      return KYC.stateName(a).localeCompare(KYC.stateName(b));
    }).forEach(function (code) {
      [select, intro].forEach(function (list) {
        if (!list) return;
        var option = doc.createElement("option");
        option.value = code;
        option.textContent = KYC.stateName(code) + " (" + code + ")";
        list.appendChild(option);
      });
    });
    select.addEventListener("change", function () {
      state.state = select.value;
      apply();
    });
    // The intro's picker opens the state's own page - everything about one
    // state is there - but only when asked: navigating on "change" left the
    // page on the first arrow key or typed letter. A page restored from the
    // back cache starts blank again, or choosing the same state did nothing.
    var form = doc.getElementById("introForm");
    if (form && intro) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        if (!intro.value) { intro.focus(); return; }
        KYC.rememberState(intro.value);
        global.location.href = KYC.stateUrl(intro.value);
      });
      global.addEventListener("pageshow", function () { intro.value = ""; });
    }
  }

  /* A filtered state is one click from its own page. */
  function syncStateLink() {
    var link = doc.getElementById("stateSelectLink");
    if (!link) return;
    if (state.state && state.state !== "all") {
      link.hidden = false;
      link.href = KYC.stateUrl(state.state);
      link.textContent = "Open the " + KYC.stateName(state.state) + " page ›";
      KYC.rememberState(state.state);
      KYC.renderRememberedState();
    } else {
      link.hidden = true;
    }
  }

  function initSearch() {
    var input = doc.getElementById("searchInput");
    var run = function () {
      // The query as typed: its capitals tell "IN congress" (Indiana's)
      // from "in congress" (words), in the grid as in the answers (rule 5),
      // and a copied link keeps them. Every reader folds it itself
      // (KYC.searchFold). Lowercased here, "as delegate" was American
      // Samoa's Delegate. A change of capitals alone is a new query.
      var q = input.value.trim();
      if (q === state.q) return;
      state.q = q;
      apply();
      // Searching from 800px down the list left the reader among the
      // matches with the count off-screen - under the keyboard, on
      // Samsung Internet, where it shrinks the page.
      // A ZIP code is answered in the hero, and the panel brings itself
      // into view (KYC.findRep.ask): scrolling to the results line after
      // it left the reader below the answer (PR #104 review).
      var label = doc.getElementById("resultsLabel");
      if (label && !searchedZip() && label.getBoundingClientRect().top < 0) {
        label.scrollIntoView({ block: "start" });
      }
    };
    input.addEventListener("input", KYC.debounce(run, 140));
    // Escape and the field's own clear button empty the box without an
    // "input" event in some browsers, and the grid stayed filtered by the
    // old query with nothing on screen saying so (GRID-09).
    input.addEventListener("search", run);
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && input.value) {
        input.value = "";
        run();
      }
    });
  }

  /* The sort is a menu (KYC.createMenu), so it is drawn in the theme's own
   * colours and opens the same way on a phone, where it is an icon. It
   * orders the cards only: the races and Senate views list seats in their
   * own order, and the menu says so there. */
  function initSort() {
    KYC.createMenu(doc.getElementById("sortButton"), doc.getElementById("sortPanel"), {
      onSelect: function (item) {
        var key = item.getAttribute("data-sort");
        if (!SORTS[key]) return;
        state.sort = key;
        apply();
      },
    });
  }

  // What the sort does not order, in the view the reader is in.
  var SORT_NOTES = {
    race: "Sorting applies to the cards. The races view lists races by state, Senate before " +
      "House, then by district.",
    senate: "Sorting applies to the cards. The Senate view lists seats by the year each is " +
      "next on the ballot.",
  };

  /* The closest-first sorts order the races view too, so there the menu
   * says what they do instead. */
  function sortNote() {
    if (governorsOn()) {
      return "Sorting applies to the cards of Congress. Governors and their races are listed by state.";
    }
    var source = closeSource();
    if (source && state.view === "race") {
      return "The races view lists races closest first by " + KYC.odds.sourceName(source) +
        "’s prices: the gap between its two highest. Market prices, not polls or a forecast.";
    }
    return SORT_NOTES[state.view] || "";
  }

  function raceOrderWords() {
    var source = closeSource();
    return source
      ? "Races closest first by " + KYC.odds.sourceName(source) + "’s prices, the gap between " +
        "its two highest; races it does not price after them, by state. Market prices are what " +
        "traders pay, not polls or this site’s forecast."
      : "Races by state, Senate before House, then by district.";
  }

  function syncSort() {
    var current = "";
    Array.prototype.forEach.call(doc.querySelectorAll("#sortPanel [data-sort]"), function (item) {
      var on = item.getAttribute("data-sort") === state.sort;
      item.setAttribute("aria-checked", String(on));
      if (on) current = item.textContent.trim();
    });
    var label = doc.getElementById("sortLabel");
    var button = doc.getElementById("sortButton");
    var note = doc.getElementById("sortNote");
    if (!label || !button || !note) return;       // never stop the list being drawn
    label.textContent = current;
    button.setAttribute("aria-label", "Sort the cards: " + current);
    note.hidden = !sortNote();
    if (sortNote()) note.textContent = sortNote();
  }

  /* One delegated listener for the whole grid, rather than an inline onclick
   * with a profile id interpolated into every one of 594 cards. */
  function initCards() {
    var results = doc.getElementById("results");
    results.addEventListener("click", function (event) {
      var more = event.target.closest("#gridMore");
      if (more) {
        renderWindow(results, visible, parseInt(more.getAttribute("data-from"), 10) || 0);
        return;
      }
      var card = event.target.closest("[data-id]");
      if (card) KYC.profile.open(card.getAttribute("data-id"));
    });
    // A race's people out of the race are drawn when their list opens.
    results.addEventListener("toggle", function (event) {
      if (event.target.matches && event.target.matches("details[data-out-race]")) {
        KYC.cards.fillOut(event.target);
      }
    }, true);
    results.addEventListener("change", function (event) {
      if (event.target.id !== "raceJump" || !event.target.value) return;
      var heading = doc.getElementById(stateAnchor(event.target.value));
      if (heading) {
        heading.scrollIntoView({ block: "start" });
        heading.focus({ preventScroll: true });
      }
    });
  }

  /* The key to the status words on the cards, from the one table that
   * words them (KYC.raceStatusLegend, KYC.cards.legend): about seventeen
   * badges were explained only by hover titles (GRID-19). */
  function initLegend() {
    var slot = doc.getElementById("statusLegend");
    if (!slot || !KYC.cards.legend) return;
    slot.innerHTML = KYC.cards.legend();
  }

  /* -------------------------------------------------------------- routing */

  /* Landing on a shared #/profile/ link opened the dialog and returned before
   * the grid was ever drawn, so the page behind it read "Loading profiles..."
   * with no cards, and closing the dialog showed an empty site. The first
   * route draws the default list underneath whatever it opens. */
  var listDrawn = false;
  /* The filters the list on screen was drawn for. Closing a profile - by
   * its button or Android's back gesture - returns to the same list, and
   * redrawing it cut the grid back to its first 120 cards: a reader 300
   * cards down lost their place and the card they had opened. */
  var drawnFor = null;

  function applyRoute(route) {
    if (route.view === "profile" && KYC.profile.open(route.id, { fromRoute: true })) {
      if (!listDrawn) applyParams({}, { quiet: true });
      return;
    }
    // A governor's overlay (kyc-governor.js) opens over the list as it
    // stands: redrawing it here reset the Governors view under the dialog.
    // A profile opened from that overlay's "Also on this site" line closes
    // on Back to it, leaving the history as it is (rule 105).
    if (route.view === "official") {
      if (KYC.profile.isOpen()) KYC.profile.close({ routed: true });
      if (!listDrawn) applyParams({}, { quiet: true });
      return;
    }
    if (KYC.profile.isOpen()) KYC.profile.close();
    if (listDrawn && JSON.stringify(route.params || {}) === drawnFor) return;
    applyParams(route.params || {});
  }

  function applyParams(params, opts) {
    var input = doc.getElementById("searchInput");
    state.q = params.q || "";
    /* A query typed while the profiles were still loading - 3.5 seconds on
     * a throttled phone - was wiped when they arrived (TECH-03). The first
     * draw keeps it when the address names none. */
    var adopted = !listDrawn && !state.q && !!input.value.trim();
    if (adopted) state.q = input.value.trim();
    state.chamber = params.chamber || "all";
    state.party = params.party || "all";
    state.role = ROLE_TEST[params.role] ? params.role : "all";
    state.election = params.election || "all";
    state.eliminated = params.eliminated === "show" ? "show" : "hide";

    /* The challenger filter used to live in the election group. Links shared
     * before it moved still work. */
    if (params.election === "candidate") {
      state.role = "candidate";
      state.election = "all";
    }
    state.state = params.state || "all";
    state.sort = SORTS[params.sort] ? params.sort : "region";
    state.view = params.view === "race" ? "race" : "grid";
    if (params.view === "senate" && KYC.senate && !governorsOn()) state.view = "senate";
    governorsOnly();

    if (!adopted) input.value = state.q;
    doc.getElementById("stateSelect").value = state.state;
    doc.getElementById("raceViewToggle")
      .setAttribute("aria-pressed", String(state.view === "race"));
    syncChips();
    apply(opts);
  }

  /* ----------------------------------------------------------------- boot */

  KYC.ready(function () {
    if (!data.length) {
      // A file from another build is refused, and said (rule 94).
      doc.getElementById("resultsLabel").textContent = KYC.peopleProblem() ||
        "Profile data did not load. Run: python build_profile_site.py";
      return;
    }
    KYC.profile.ensure();
    /* Each part of the grid starts on its own. One that throws - a page and
     * a script of two versions, as a reload minutes after a deploy gave -
     * once stopped every part after it, and the grid sat on "Loading
     * profiles..." until a chip was clicked. The list is drawn regardless,
     * the page says something failed, and the error still reaches the
     * console. */
    var failed = [];
    [initElectionWords, initChips, initFiltersToggle, initActiveFilters, initLabel, initAnswers, initStateFilter,
     initSearch, initSort, initCards, initLegend]
      .forEach(function (step) {
        try { step(); } catch (err) { failed.push(err); }
      });
    KYC.router.onChange(function () { applyRoute(KYC.router.read()); });
    try {
      applyRoute(KYC.router.read());
    } catch (err) {
      // The draw itself failed: never "Loading profiles..." over nothing.
      failed.push(err);
      doc.getElementById("resultsLabel").textContent =
        "The profiles could not be drawn. Reloading the page usually fixes it.";
    }
    if (failed.length) {
      var note = doc.createElement("p");
      note.className = "state-note results-failed";
      note.setAttribute("role", "status");
      note.textContent = "Part of this page did not start, so some controls may not respond. " +
        "Reloading the page usually fixes it.";
      var results = doc.getElementById("results");
      results.parentNode.insertBefore(note, results);
      failed.forEach(function (err) { global.setTimeout(function () { throw err; }); });
    }
  });
})(window);
