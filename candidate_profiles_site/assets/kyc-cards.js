/* Know Your Candidate - profile cards and race sections.
 *
 * Shared by the grid (index.html) and every state page. The card and the
 * race header used to live inside the directory module; the state pages
 * need the same markup, and a second copy is how the map came to render a
 * placeholder sentence months after the grid had stopped (rule 12). One
 * implementation, loaded after the data and before the page module.
 */
(function (global) {
  "use strict";

  var KYC = global.KYC;

  /* Primary results settle who is still running. Someone the results say
   * lost, withdrew, or was never on the primary ballot is not "in the race",
   * and showing them as though they were is the opposite mistake from the
   * one the FEC field fixed. They stay in the data - nothing is deleted -
   * behind a toggle. The statuses and their words are KYC.raceStatus's. */
  function offBallot(item) {
    return KYC.offBallot(item.raceStatus);
  }

  function raceBadge(item) {
    var spec = raceSpec(item, "card");
    return spec ? '<span class="badge ' + spec.cls + '" title="' + KYC.escapeAttr(spec.title) +
      '">' + KYC.escapeHtml(spec.label) + spec.suffix + "</span>" : "";
  }

  /* Where *item* stands in their race, as a card's badge says it: {cls,
   * label, suffix (HTML: the ballot line), title}, in the status table's
   * *form*; null where it says nothing. */
  function raceSpec(item, form) {
    // "Renominated" is about the seat a member holds; a member on another
    // seat's ballot is simply on it. A filer the results do not settle
    // reads as the dialog and the map read them (KYC.standing).
    var spec = KYC.standing(item, form);
    if (!spec) return null;
    // A nominee on another line than their party's says so, or a primary
    // loser on a minor-party line reads as a second Democratic nominee.
    var line = KYC.ballotLine(item);
    // Not "won the primary": Jose Vega (NY-15) lost it and is on the ballot.
    // Before the count a nominee's own hover ("won the primary") is wrong for
    // a line like that; after it, "awaiting result" still needs its date.
    var campaign = KYC.contestStatus(item) === "nominee" &&
      KYC.electionStatus().phase !== "post-election";
    // Credited to the source the person's status is (rule 64: Louisiana's
    // list, or its election office's own results), else the page.
    var per = item.raceStatusSource === "qualified" ? "per the Secretary of State's list of qualified candidates"
      : item.raceStatusSource === "office" && item.raceStatusSourceName ? "per " + item.raceStatusSourceName
      : "per Wikipedia's results page";
    var title = line ? "On the general election ballot on the " + line +
      " line, " + per + "." + (campaign ? "" : " " + spec.title) : spec.title;
    return { cls: spec.cls, label: spec.label, suffix: KYC.ballotLineSuffix(item), title: title };
  }

  /* The badges a card shows about a seat rather than a race, in one table
   * with the words the key on the grid gives them (legend, GRID-19). */
  var SEAT_BADGES = {
    former: { cls: "badge-neutral", label: "Former member",
      title: "Held this seat in the 2026 race and has since left Congress." },
    leaving: { cls: "badge-danger", label: "Leaving in ’26",
      title: "The member’s status line says they are retiring or not running for this seat " +
        "again." },
    challenger: { cls: "badge-money", label: "2026 challenger",
      title: "Filed with the FEC; the primary has not been held yet." },
    vacant: { cls: "badge-neutral", label: "Vacant seat", title: "Nobody holds this seat now." },
    up: { cls: "badge-warn", label: "Seat up in 2026",
      title: "This Senate seat’s term ends in January 2027, so the seat is on the 2026 ballot." },
    later: { cls: "badge-neutral", label: "Seat up in 2028 or 2030",
      title: "The year this Senate seat is next on the ballot. It says when the term ends, not " +
        "whether the senator will run." },
    running: { cls: "badge-warn", label: "Running for …",
      title: "A sitting member running for another seat in 2026; the badge names it." },
    redrawn: { cls: "badge-neutral", label: "Running in … (redrawn)",
      title: "A sitting member running for re-election under the state’s new district map, " +
        "for the district the badge names." },
    ran: { cls: "badge-neutral", label: "Ran for …",
      title: "A sitting member who ran for another seat in 2026 and lost it or was not on its " +
        "November ballot, or whose result is awaited." },
    elected: { cls: "badge-money", label: "Elected to …",
      title: "A sitting member elected to another seat in 2026, who holds this one until the " +
        "new term begins." },
  };

  /* The same badges from the day after Election Day (KYC.electionStatus),
   * as a card can then show them: "the primary has not been held yet" and
   * "running for another seat" stood in the key over an election that had
   * been held. A badge no card can show then ("Running for …") is not in
   * it; "Running in … (redrawn)" is "Ran in" or "Re-elected in", as
   * KYC.contestLine words it. */
  var SEAT_BADGES_AFTER = {
    // Never "retired": from the day after Election Day to January 3 they
    // still hold the seat (the review of PR #229).
    leaving: { title: "The member’s status line says they did not run for this seat again in " +
      "2026." },
    challenger: { title: "Filed with the FEC for 2026; no result this site read says where they " +
      "stood." },
    up: { title: "This Senate seat’s term ends in January 2027, so the seat was on the 2026 " +
      "ballot." },
    running: null,
    redrawn: { label: "Ran in … (redrawn)",
      title: "A sitting member who ran for re-election under the state’s new district map, in " +
        "the district the badge names, and lost or whose result is awaited." },
    reelected: { cls: "badge-money", label: "Re-elected in … (redrawn)",
      title: "A sitting member re-elected under the state’s new district map, in the district " +
        "the badge names." },
  };

  /** The seat badges' words for the reader's day, in the table's order. */
  function seatSpecs() {
    var after = KYC.electionStatus().phase === "post-election";
    var out = {};
    Object.keys(SEAT_BADGES).concat(after ? ["reelected"] : []).forEach(function (key) {
      var spec = SEAT_BADGES[key] || {};
      var later = after ? SEAT_BADGES_AFTER[key] : undefined;
      if (later === null) return;
      out[key] = { cls: (later && later.cls) || spec.cls, label: (later && later.label) || spec.label,
        title: (later && later.title) || spec.title };
    });
    return out;
  }

  function seatBadge(key, label, title) {
    var spec = seatSpecs()[key] || SEAT_BADGES[key];
    return '<span class="badge ' + spec.cls + '" title="' + KYC.escapeAttr(title || spec.title) +
      '">' + KYC.escapeHtml(label || spec.label) + "</span>";
  }

  /* A member's run for another seat, on their card (statusBadge). Rule 74:
   * a status word describes the race it badges. The card is the member's,
   * its office line the seat they hold or held ("House • KY-6"), and a bare
   * "Elected" beside "Elected to Senate KY" read as though Andy Barr had won
   * KY-6, as in January "Former member" beside "Lost in November" read as
   * though Mike Collins had lost GA-10. So the run is one badge, its result
   * inside it, as the dialog's race rows say it (kyc-profile.js): "Ran for
   * Senate IA · Lost in November", "Running for Senate KY · On the ballot",
   * and "Elected to Senate KY" alone, the verb saying it. Its hover is the
   * run's sentence (KYC.contestLine) and the result's, which names its
   * source. One badge is true wherever the card is drawn, in the race run
   * for as under the seat held. A member running again under a new
   * district number (renumbered) is running for re-election, and keeps the
   * result beside "Re-elected in CA-40 (redrawn)". */
  function otherRun(item) {
    var line = KYC.contestLine(item);
    if (line.renumbered) {
      var how = raceBadge(item);
      return lineBadge(line) + (how ? " " + how : "");
    }
    var spec = raceSpec(item, "mate");
    return '<span class="badge ' + line.cls + '" title="' +
      KYC.escapeAttr(line.title + (spec ? " " + spec.title : "")) + '">' +
      KYC.escapeHtml(line.label) +
      (spec && line.stage !== "won" ? " &middot; " + KYC.escapeHtml(spec.label) + spec.suffix : "") +
      "</span>";
  }

  function lineBadge(line) {
    return '<span class="badge ' + line.cls + '" title="' + KYC.escapeAttr(line.title) + '">' +
      KYC.escapeHtml(line.label) + "</span>";
  }

  function statusBadge(item) {
    var status = String(item.status || "").toLowerCase();
    var elsewhere = !item.isCandidate && !!item.contestLabel;

    /* A 2026 incumbent who has left Congress: that first, then how their
     * race went. Never "seat up", never a sitting member's badge. A former
     * member renumbered says how the race went, as before; one who ran for
     * another seat says where, its result in it (otherRun). */
    if (item.formerMember) {
      var how = elsewhere && !KYC.contestLine(item).renumbered ? otherRun(item) : raceBadge(item);
      // A 2026 winner who has since left (raceRole, no seat held on the
      // ballot) won the seat in that race; they did not hold it in it.
      var won = item.raceRole === "winner" && !item.heldRaceId;
      // One who held a seat on the ballot and won another has a card in
      // both races, and this badge is drawn for the person, not the race:
      // it says both, true on either card (PR #226 review).
      var both = item.raceRole === "winner" && item.heldRaceId && item.heldRaceId !== item.raceId;
      return seatBadge("former", null, KYC.formerText(item) +
        (won ? "; won this seat in the 2026 race."
          : both ? "; held one seat in the 2026 races and won another."
          : "; held this seat in the 2026 race.")) +
        (how ? " " + how : "");
    }

    /* A member contesting another seat - the other chamber, or a redrawn
     * district - is leaving this one, and the reader should see where they
     * went before anything else. */
    if (elsewhere) return otherRun(item);
    /* A sitting member the primary eliminated is leaving too, and a reader
     * should see that before "seat up" - and where they are going, when a
     * results page has made them another office's nominee. */
    if (!item.isCandidate && KYC.offBallot(item.raceStatus)) {
      return raceBadge(item) + KYC.otherOfficeBadge(item, " ");
    }
    if (/retiring|not running|defeated|ineligible|resigned/.test(status)) {
      return seatBadge("leaving") + KYC.otherOfficeBadge(item, " ");
    }
    if (item.isCandidate) {
      /* The primary has been held and the published results do not name
       * them (an independent, a minor party's filer): not "the primary has
       * not been held yet", and not counted as on the ballot. raceBadge
       * says so, as KYC.standing words it for every view. */
      return raceBadge(item) || seatBadge("challenger");
    }
    /* Won (or is in the runoff for) the primary for the seat they hold:
     * "Renominated" says more than "seat up", and "Re-elected" or "Lost
     * re-election" more again. Before any result, the seat badge below
     * still shows. */
    if (!item.isCandidate && (KYC.onNovemberBallot(item.raceStatus) ||
        item.raceStatus === "advanced")) {
      var renominated = raceBadge(item);
      if (renominated) return renominated;
    }
    if (KYC.partyKey(item) === "vacant") {
      return seatBadge("vacant");
    }
    /* The badge speaks of the seat, never the person: the data knows when
     * the term ends (electionYear is its last year, less one), not whether
     * the senator will run. "On the ballot in 2028" claimed the second. The
     * year in full: "Up in ’28" was shorthand a reader had to decode
     * (TRUST-17). */
    if (item.chamber.indexOf("Senate") !== -1 && item.seatUp2026) {
      return seatBadge("up");
    }
    if (item.chamber.indexOf("Senate") !== -1 && item.electionYear) {
      return seatBadge("later", "Seat up in " + item.electionYear,
                       "The year this Senate seat is next on the ballot.");
    }
    return "";
  }

  /** The key to every status word a card shows: where someone stands in
   *  their race (KYC.raceStatusLegend, from the table that words the
   *  badges), then what the seat badges mean. Collapsed until asked for. */
  function legend() {
    var row = function (spec) {
      return '<div class="legend-row"><dt><span class="badge ' + KYC.escapeAttr(spec.cls) + '">' +
        KYC.escapeHtml(spec.label) + "</span></dt><dd>" + KYC.escapeHtml(spec.title) + "</dd></div>";
    };
    var specs = seatSpecs();
    var seats = Object.keys(specs).map(function (k) { return specs[k]; });
    return '<details class="status-legend"><summary>What the labels on the cards mean</summary>' +
      '<h3 class="legend-heading">Where someone stands in their 2026 race</h3>' +
      '<dl class="legend-list">' + KYC.raceStatusLegend().map(row).join("") + "</dl>" +
      '<h3 class="legend-heading">About the seat</h3>' +
      '<dl class="legend-list">' + seats.map(row).join("") + "</dl>" +
      '<p class="legend-note">A card’s own badge names the source its status was read ' +
      "from: Wikipedia’s results page for the state, the state’s list of " +
      "candidates, or its election office’s own results.</p></details>";
  }

  /* The latest public office beyond the seat the card is about: "Fmr.
   * Governor of Florida" on Rick Scott's, a state senator's own seat on a
   * challenger's, "U.S. Representative" on a representative's card for a
   * Senate race. A seat in the card's own chamber is the card's subject,
   * whichever district it was: a member whose district was renumbered is
   * not a former representative. The years are in the title and the
   * dialog. */
  function heldLine(item) {
    var senate = String(item.chamber || "").toLowerCase().indexOf("senate") !== -1;
    // An office a seated winner held when their record was read as a
    // candidate (openWhenRead) is neither current nor former as far as this
    // site has read: the card says nothing of it, and the dialog says when.
    var row = ((item.politicalHistory || {}).rows || []).filter(function (r) {
      return !(r.congress && (r.office === "U.S. Senator") === senate) && !r.openWhenRead;
    })[0];
    if (!row) return "";
    return '<span class="card-held truncate" title="' + KYC.escapeAttr(KYC.heldText(row)) + '">' +
      KYC.escapeHtml((row.current ? "" : "Former ") + row.office) + "</span>";
  }

  /** How to reach a sitting member's office, or null (GRID-16): the
   *  contact form their record or their official website gives (the
   *  dialog's "Contact form", checked as kyc/members.py reads it), else the
   *  Washington office's phone, else a district or state office's. Only a
   *  member who sits now (KYC.seated): a challenger's campaign form is not
   *  "contact your representative" (rule 27), and a former member's office
   *  is closed. Never a campaign site. */
  function contactOf(item) {
    if (!item || !KYC.seated(item)) return null;
    var who = item.name + "’s office";
    if (item.contactForm && /^https?:\/\//i.test(item.contactForm)) {
      return { href: item.contactForm, external: true, label: "Contact office",
        title: "Write to " + who + ": " + (item.contactFormVia === "official-site"
          ? "the contact page their official website links" +
            (item.contactFormChecked ? ", checked on " + KYC.dateWords(item.contactFormChecked) : "")
          : "the contact form congress-legislators records for them") };
    }
    var tel = function (phone, where) {
      return { href: "tel:" + String(phone).replace(/[^\d+]/g, ""), label: "Call office",
        title: "Call " + who + " in " + where + ": " + phone };
    };
    if (item.phone) return tel(item.phone, "Washington");
    var home = (item.districtOffices || []).filter(function (o) { return o && o.phone; })[0];
    return home ? tel(home.phone, home.city || "the " +
      (/Senate/.test(item.chamber) ? "state" : "district")) : null;
  }

  /** The contact link itself, beside a card or in a line of a race. */
  function contactLink(item, cls) {
    var c = contactOf(item);
    if (!c) return "";
    return '<a class="' + (cls || "card-contact") + '" href="' + KYC.escapeAttr(c.href) + '"' +
      (c.external ? ' target="_blank" rel="noopener noreferrer"' : "") +
      ' title="' + KYC.escapeAttr(c.title) + '" aria-label="' +
      KYC.escapeAttr(c.label.replace(/ office$/, "") + " " + item.name + "’s office") + '">' +
      // One look for both forms of the action, and not the dialog's
      // "Copy link" arrow: an envelope for a form, a handset for a call.
      KYC.icon(c.external ? "mail" : "phone", "icon-sm") + KYC.escapeHtml(c.label) + "</a>";
  }

  /* Every interpolation is escaped. The previous version put item.name,
   * item.party and the office label straight into innerHTML and carried an
   * onclick with the id interpolated into it; one delegated listener reads
   * data-id instead. */
  /* *opts.note* is a line the view adds under the card's facts: an age
   * under an age sort, where a search matched (kyc-directory.js). A sitting
   * member's card carries a way to reach their office beside it, outside
   * the button: a link cannot sit inside one. */
  function card(item, opts) {
    var note = opts && typeof opts === "object" ? opts.note : "";
    var contact = contactLink(item);
    // The person's other roles on this site, each linked to its card (rule
    // 105), outside the button as the contact link is: a link cannot sit
    // inside one.
    var also = KYC.alsoHtml ? KYC.alsoHtml(item, { cls: "card-also" }) : "";
    var html = cardButton(item, note);
    return contact || also ? '<div class="card-cell">' + html + contact + also + "</div>" : html;
  }

  function cardButton(item, note) {
    // No portrait (rule 24 guesses none): a disc with the person's
    // initials, not a 150x190 grey silhouette (VISUALS-16).
    var photo = KYC.hasPortrait(item)
      ? ['<span class="card-photo">',
        // Cards measured 146-171px wide from a phone to a 2,000px screen.
        '<img ', KYC.portraitAttrs(item, "165px"),
        ' alt="" loading="lazy" decoding="async" data-photo-idx="0" data-profile="',
        KYC.escapeAttr(item.id), '">', "</span>"].join("")
      : '<span class="card-photo card-monogram" aria-hidden="true">' +
        KYC.escapeHtml(KYC.monogram(item.name)) + "</span>";
    return [
      '<button type="button" class="card', KYC.hasPortrait(item) ? "" : " card-no-photo",
      '" data-id="', KYC.escapeAttr(item.id), '">',
      photo,
      '<span class="card-body">',
      '<span class="card-name clamp-2">', KYC.escapeHtml(item.name), "</span>",
      '<span class="card-office truncate">', KYC.escapeHtml(item.officeLabel), "</span>",
      heldLine(item),
      '<span class="card-party ', KYC.partyClass(item), '">',
      KYC.escapeHtml(item.party), "</span>",
      statusBadge(item),
      note ? '<span class="card-note clamp-2">' + KYC.escapeHtml(note) + "</span>" : "",
      "</span></button>",
    ].join("");
  }

  /** Who is in *race* with *status*, by name: the people with a profile
   *  whose contest it is, and the names the results page gives with no
   *  profile here (res.otherElected, res.otherRunoff). */
  function namesWith(race, status, unprofiled) {
    var seen = {};
    var names = race.incumbentIds.concat(race.candidateIds).map(KYC.byId)
      .filter(function (p) {
        if (!p || seen[p.id]) return false;
        seen[p.id] = true;
        var contest = p.isCandidate ? p.raceId : (p.contestRaceId || p.raceId);
        return contest === race.id && KYC.contestStatus(p) === status;
      })
      .map(function (p) { return p.name; });
    (unprofiled || []).forEach(function (name) {
      if (names.indexOf(name) === -1) names.push(name);
    });
    return names;
  }

  /** After Election Day: who won the race, who is in its runoff, or that
   *  the results this site last read had not said - never a guess. */
  function outcomeBadge(race) {
    if (KYC.electionStatus().phase !== "post-election" || !race.settled) return "";
    var res = race.results || {};
    var won = namesWith(race, "elected", res.otherElected);
    if (won.length === 1) {
      // Credited to whoever said so: the state election office's own
      // results, read as they are published (rule 64), else the page.
      return '<span class="badge badge-money" title="' + KYC.escapeAttr(res.fromOfficeResults &&
        !res.fromQualifiedList ? "The winner, " + KYC.ballotSource(race) + "."
        : "Marked as the winner on Wikipedia's election results page.") +
        '">Won by ' + KYC.escapeHtml(won[0]) + "</span>";
    }
    var runoff = namesWith(race, "runoff", res.otherRunoff);
    if (runoff.length) {
      // Its December round in its own words: an open primary's is its
      // general election (KYC.runoffWords, the people's table).
      var words = KYC.runoffWords(race);
      // Credited to the state election office's own results where they
      // decided it (rule 64), unofficial until its canvass where they say
      // so: "the published results" reads as a certified count. Split and
      // joined, never String.replace, which reads "$&" in its words.
      var raceTitle = res.fromOfficeResults && !res.fromQualifiedList
        ? words.raceTitle.split("per the published results").join(KYC.ballotSource(race))
        : words.raceTitle;
      return '<span class="badge ' + words.cls + '" title="' + KYC.escapeAttr(
        raceTitle + runoff.join(", ") + ".") + '">' + KYC.escapeHtml(words.race) + "</span>";
    }
    // Once the new Congress sits, the one its record seats for the term this
    // race decided (KYC.seatedIn, which the others' words ask too), in
    // KYC's seatedWords: "Awaiting result" over a seated member read as
    // though nobody held the seat. Only someone who sits in this very seat:
    // the first version took anyone whose own status read "Seated for",
    // so TX-35 counted Greg Casar, who sits for TX-37 (the review of #227).
    var seat = KYC.recordPhase() ? KYC.seatedIn(race) : null;
    if (seat) {
      return '<span class="badge badge-neutral" title="' + KYC.escapeAttr(seat.name + ": " +
        KYC.seatedWords(KYC.newTerm(seat)).title) + '">Seated: ' + KYC.escapeHtml(seat.name) +
        "</span>";
    }
    // The day the results were read in words, as a person's hover says it
    // (KYC.resultsReadOn): ", on 2026-11-05," stood over the race.
    return '<span class="badge badge-neutral" title="' + KYC.escapeAttr(
      "The results this site last read" + KYC.resultsReadOn() +
      " had not marked a winner.") + '">Awaiting result</span>';
  }

  /** The badges that summarise a race: its November result, open seat,
   *  primary date, how many are on the ballot, how many filed. */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  /** "2026-12-01" -> "Dec 1". */
  function shortDate(iso) {
    var m = /^\d{4}-(\d{2})-(\d{2})$/.exec(String(iso || ""));
    return m ? MONTHS[+m[1] - 1] + " " + (+m[2]) : "";
  }

  /* How the race's ballot is decided, visibly and linked to the guide that
   * explains it: a top-two ballot of two Democrats read like a misprint
   * with the rule only in a hover title (audit 2026-10-17, RACES-11), and
   * Georgia's and Louisiana's December rounds were on no state page
   * (PERSONA-06). The pipeline says which (races.ballot_kind, from tables
   * citing each statute); nothing here knows a state. */
  var KIND = {
    "top-two": ["Top-two primary", "primaries",
      "Every candidate ran on one primary ballot, and the two with the most votes go to November " +
      "whatever their party."],
    "top-four": ["Top-four primary", "primaries",
      "Every candidate ran on one primary ballot, and the four with the most votes go to November " +
      "whatever their party; November is decided by ranked-choice voting."],
    "open": ["Open primary Nov 3", "primaries",
      "Every candidate runs on one ballot on November 3; a candidate with a majority of the votes " +
      "is elected."],
  };

  /* One badge of a race's head, as data: *key* names the fact it states,
   * so the state page can say once the ones every race shares and a folded
   * race's row can repeat the ones that tell races apart (headBadgeHtml
   * draws it; *html*, where given, is drawn as it is). */
  function headBadge(key, cls, text, title, href) {
    return { key: key, cls: cls, text: text, title: title || "", href: href || "" };
  }

  /* The badge as the race's head draws it; *shared* marks one that every
   * race on the page shares, which a phone says once above the races, and
   * *inRow* one a folded race's row repeats, which the opened race's head
   * then leaves to the row above it (two "1 challenger on the ballot", one
   * under the other, on CA-2). */
  function headBadgeHtml(b, shared, inRow) {
    if (b.html) return inRow ? b.html.replace(/class="badge /, 'class="badge badge-in-row ') : b.html;
    var cls = "badge " + b.cls + (shared ? " badge-shared" : "") + (inRow ? " badge-in-row" : "");
    var title = b.title ? ' title="' + KYC.escapeAttr(b.title) + '"' : "";
    return b.href
      ? '<a class="' + cls + '" href="' + KYC.escapeAttr(b.href) + '"' + title + ">" +
        KYC.escapeHtml(b.text) + "</a>"
      : '<span class="' + cls + '"' + title + ">" + KYC.escapeHtml(b.text) + "</span>";
  }

  function guideLink(section, cls, title, text) {
    return headBadge(section === "runoffs" ? "runoff" : "kind", cls, text, title,
      KYC.siteRoot() + "government/elections.html#" + section);
  }

  function todayIso() {
    var now = new Date();
    return now.getFullYear() + "-" + ("0" + (now.getMonth() + 1)).slice(-2) + "-" +
      ("0" + now.getDate()).slice(-2);
  }

  /** Whether the race's primary has been held, and the words that say so.
   *  A ballot read from a qualified list is not a held primary until its
   *  date has passed. */
  function primaryState(race) {
    var listed = !!(race.results && race.results.fromQualifiedList);
    // A result the state election office's own results gave (rule 64).
    var office = !listed && !!(race.results && race.results.fromOfficeResults);
    var held = race.settled && (!listed || race.primaryDate < todayIso());
    return {
      held: held,
      title: held && office
        ? "Primary held " + KYC.dateWords(race.primaryDate) +
          (race.runoffDate ? "; runoff " + KYC.dateWords(race.runoffDate) : "") +
          ". Results " + KYC.ballotSource(race) + "."
        : held && listed
        ? "Primary held " + KYC.dateWords(race.primaryDate) +
          (race.runoffDate ? "; runoff " + KYC.dateWords(race.runoffDate) : "") +
          ". Its ballot was the Secretary of State's list of qualified candidates; no result " +
          "has been read yet."
        : held
        ? "Primary held " + KYC.dateWords(race.primaryDate) +
          (race.runoffDate ? "; runoff " + KYC.dateWords(race.runoffDate) : "") +
          ". Results from the state's Wikipedia election page."
        : "Primary scheduled for " + KYC.dateWords(race.primaryDate) + "." + (listed
          ? " Who is on its ballot: the Secretary of State's list of qualified candidates."
          : ""),
    };
  }

  /* The badges follow the race through the election (rule 63): "Runoff
   * Dec 1 if no majority" stayed on a race decided on November 3, and read
   * in the future tense after December 1 (PR #94 review). A race with one
   * marked winner has no December round; one the results send to a runoff
   * says so without the "if"; a date that has passed is "held". And an
   * open primary's date is said once, on its own badge: Louisiana's House
   * heads read "Primary 2026-11-03" beside "Open primary Nov 3". */
  function ballotKindItems(race) {
    var out = [];
    var today = todayIso();
    var kind = KIND[race.primaryKind];
    if (kind) {
      var title = kind[2];
      var text = kind[0];
      if (race.primaryKind === "open" && race.primaryDate) {
        // The primary's own badge, folded in: one date, once.
        var primary = primaryState(race);
        text = (primary.held ? "Open primary held " : "Open primary ") + shortDate(race.primaryDate);
        title = primary.title + " " + title;
      }
      out.push(guideLink(kind[1], "badge-neutral badge-link", title, text));
    }
    if (race.generalRunoff) {
      var after = KYC.electionStatus().phase === "post-election" && race.settled;
      var res = race.results || {};
      if (after && namesWith(race, "elected", res.otherElected).length === 1) return out;
      var going = after && namesWith(race, "runoff", res.otherRunoff).length > 0;
      var when = shortDate(race.generalRunoff);
      var held = race.generalRunoff < today;
      var round = race.primaryKind === "open" ? "General " : "Runoff ";
      out.push(guideLink("runoffs", "badge-neutral badge-link",
        held
          ? "The date set for a " + (race.primaryKind === "open" ? "general election" : "runoff") +
            " if no candidate won a majority on November 3: " + when + "."
          : going
          ? "No candidate won a majority on November 3; the top two meet on " + when + "."
          : race.primaryKind === "open"
          ? "If no candidate wins a majority on November 3, the top two, of any party, meet on " +
            when + "."
          : "If no candidate wins a majority on November 3, the top two meet in a runoff on " +
            when + ".",
        round + (held ? (going ? "held " + when : when + ", if one was needed")
          : going ? when : when + " if no majority")));
    }
    return out;
  }

  /* Why a race is an open seat, in the words its badge's hover gives and a
   * folded race's row shows (raceRow): one sentence, from the record. */
  var NO_MEMBER = "No sitting member: the seat is vacant.";

  /* Once the new Congress sits, the seat's winner may sit in it: FL-20,
   * vacant at the election, read "No sitting member: the seat is vacant"
   * over Debbie Wasserman Schultz on the January rehearsal of 2026-11-10. */
  function noMember() {
    return KYC.recordPhase() ? "No member held this seat in the 2026 race: it was vacant." : NO_MEMBER;
  }

  /* A holder the primary settled out of their seat's race, as their card
   * gives it: its status words, and the other office they are on the
   * ballot for (KYC.otherOffice, past tense after Election Day). */
  function holderOut(holder) {
    var spec = KYC.standing(holder, "card");
    var other = KYC.otherOffice(holder);
    return holder.name + ": " + (spec ? spec.label : KYC.pastTense(holder)
      ? "Did not run for re-election" : "Not running for re-election") +
      (other ? " · " + other.text : "") + ".";
  }

  /* A holder running under a new district number, as a clause about the
   * seat they hold: in the words of KYC.contestLine, whatever has come of
   * the run. *race.holderMoved* names them and where they went. */
  function movedWords(race) {
    var holder = movedHolder(race);
    if (!holder) {
      return race.holderMoved.name + ", who holds this seat, is running for " +
        KYC.seatInWords(race.holderMoved.to) + " under the state’s new district map";
    }
    // "who held this seat" once they no longer sit in it (KYC.sitsIn): Kevin
    // Kiley, who left on January 3, read "who holds this seat, ran in CA-6"
    // on the January rehearsal of 2026-11-10 (rule 67).
    return holder.name + (KYC.sitsIn(race, holder) ? ", who holds this seat, " : ", who held this seat, ") +
      KYC.movedLine(race, holder).clause;
  }

  /* The holder *race.holderMoved* names, as the race's record holds them.
   * Once the new Congress sits a member seated for the seat they won under
   * the new map has no other run on their profile, so their run is the
   * record's (KYC.movedLine): on the January rehearsal of 2026-11-10 Utah's
   * three such members would have read "who holds this seat, is running for
   * House UT-2". */
  function movedHolder(race) {
    return race.incumbentIds.map(KYC.byId).filter(function (p) {
      return p && p.name === race.holderMoved.name && KYC.movedFrom(race, p);
    })[0] || null;
  }

  /* The head badge's words for that holder: "Holder running in CA-41",
   * "Holder re-elected in CA-41", "Holder ran in CA-41". */
  function movedBadge(race) {
    var holder = movedHolder(race);
    var line = holder ? KYC.movedLine(race, holder) : null;
    var verb = line ? line.verb.charAt(0).toLowerCase() + line.verb.slice(1) : "running in";
    return "Holder " + verb + " " + race.holderMoved.to.replace(/^House • /, "");
  }

  function openSeatWhy(race) {
    var holder = race.incumbentIds.map(KYC.byId).filter(Boolean)[0];
    // The record names who held the seat even when they have no profile.
    var named = race.incumbent && race.incumbent.name;
    if (race.holderMoved) {
      return movedWords(race) + "; no sitting member " +
        (KYC.electionStatus().phase === "post-election" ? "was" : "is") +
        " on this seat's ballot.";
    }
    // A mid-decade map keeps every district number, so a seat nobody
    // holds is vacant, not new: FL-20 and TX-23 read "newly drawn".
    return !holder ? (named ? named + " no longer holds the seat." : noMember()) :
      // Seated since in the seat they won elsewhere (KYC.wonElsewhere): its
      // winner, or Kevin Hern, seated in the Senate on 2026-11-30 for the
      // rest of the old term and elected for the new one, whom OK-1's hover
      // called "not seeking re-election".
      KYC.wonElsewhere(race, holder)
        ? holder.name + " won the race for " + KYC.seatInWords(holder.officeLabel) + "." :
      // Their other run, in the one set of words (KYC.contestLine).
      holder.contestLabel ? holder.name + " " + heldByWhat(holder, race) + "." :
      holder.alsoRunningSeat ? holder.name + " is running for " + KYC.seatInWords(holder.alsoRunningSeat) + "." :
      // Out of this seat's race, in their own card's words: never "not on
      // the November ballot", which Byron Donalds is, for governor, and a
      // retiring member's card says "Not running for re-election" (rule 61).
      KYC.offBallot(holder.raceStatus) ? holderOut(holder) :
      // An appointee was never elected to the seat, so is not "not seeking
      // re-election" (rule 61): the words their own card gives.
      holder.appointed ? holder.name + " was appointed to the seat and is not running in 2026." :
      holder.name + " is not seeking re-election.";
  }

  /* Which races a reader can pick out, by the tests the race's own head
   * badges use, so a filter's count and the badges never disagree (rules
   * 12, 73): an open seat is the head's "Open seat", and a race with no
   * challenger is the head's "No challenger on the ballot" - its primary
   * settled, and nobody but the holder on its November ballot, profile or
   * not. The grid's chip and the state page's filter count with these. */
  var RACE_FILTERS = {
    open: function (race) { return !!race.openSeat; },
    unchallenged: function (race) { return !!(race.settled && !race.contested && race.results); },
  };

  /* The head badge's words for a race nobody challenges: "No challenger
   * on the ballot" before the count, "No challenger was on the ballot"
   * from the day after Election Day (rule 63), the heads' and the chip's
   * alike. The state page's chip read "Uncontested" from that day over
   * heads that said otherwise, two names for one thing (rule 12; PR #176
   * review), and after the count a chip in the present tense would name a
   * filter the heads no longer use. */
  function noChallenger() {
    return KYC.electionStatus().phase === "post-election" ?
      "No challenger was on the ballot" : "No challenger on the ballot";
  }

  /** A filter's words on a chip: the head badges' own, for the races it
   *  keeps. */
  function raceFilterWords(key) {
    if (key === "open") return "Open seats" + (KYC.recordPhase() ? " in 2026" : "");
    if (key === "unchallenged") return noChallenger();
    return "All";
  }

  /** How many of *list* each filter keeps, and "all". */
  function raceFilterCounts(list) {
    var out = { all: list.length };
    Object.keys(RACE_FILTERS).forEach(function (key) {
      out[key] = list.filter(RACE_FILTERS[key]).length;
    });
    return out;
  }

  /** The badges that summarise a race, as data (headBadge), in the order
   *  its head shows them. */
  function raceBadgeItems(race) {
    var badges = [];
    var outcome = outcomeBadge(race);
    if (outcome) badges.push({ key: "outcome", html: outcome, text: outcome.replace(/<[^>]*>/g, "") });
    if (RACE_FILTERS.open(race)) {
      badges.push(headBadge("open", "badge-warn", "Open seat", openSeatWhy(race)));
    } else if (race.holderMoved) {
      // Not open - a member is running here under the new number - but its
      // holder is on another seat's ballot, and the reader should see where.
      badges.push(headBadge("moved", "badge-neutral", movedBadge(race),
        movedWords(race) + "."));
    }
    // An open primary's date is on its own badge (ballotKindItems).
    if (race.primaryDate && race.primaryKind !== "open") {
      var primary = primaryState(race);
      badges.push(headBadge("primary", "badge-neutral",
        (primary.held ? "Primary held " : "Primary ") + KYC.dateWords(race.primaryDate), primary.title));
    }
    badges = badges.concat(ballotKindItems(race));

    /* "No declared challenger" was a claim about our roster dressed up as
     * a fact about the race, and it was wrong for 372 of them. filedCount
     * is how many people have actually filed with the FEC for the seat. */
    var res = race.results || null;
    // Nominees the results page names with no profile here: a filing under
    // $5,000, or none. They are on the ballot, so they count (rule 22).
    var unprofiled = res && res.otherNominees ? res.otherNominees.length : 0;
    var noProfile = unprofiledNames(race).none;
    var voted = KYC.electionStatus().phase === "post-election";
    if (race.contested && !(race.candidateCount + unprofiled) && race.ballotUnknown) {
      // Nobody known to be on the ballot, and someone who may be: never
      // "No challenger on the ballot", never "0 challengers".
      badges.push(headBadge("count", "badge-neutral", race.ballotUnknown +
        " filed, ballot status not known",
        "Filed with the FEC; Wikipedia's results page does not name them, so whether they are on " +
        "the November ballot is not known here."));
    } else if (race.contested) {
      var running = race.candidateCount + unprofiled;
      // With nobody holding the seat on the ballot, nobody is challenging:
      // an open seat, or one nobody held when the race was set (FL-20).
      // The pipeline's one test (races.py noHolder), which the strip and
      // the sidebar count by (rule 73).
      var word = race.noHolder ? "candidate" : "challenger";
      // From the day after Election Day, who was on it (rule 63).
      badges.push(headBadge("count", "badge-money", running + " " + word + (running === 1 ? "" : "s") +
        (race.settled ? (voted ? (running === 1 ? " was" : " were") : "") + " on the ballot" : "")));
    } else if (RACE_FILTERS.unchallenged(race)) {
      var gone = res.eliminated + res.withdrawn + res.unlisted;
      badges.push(headBadge("count", "badge-neutral",
        noChallenger() + (gone ? " · " + gone + " out" : ""),
        "The primary has been held. Of those who filed with the FEC, " +
        res.eliminated + " lost, " + res.withdrawn + " withdrew and " +
        res.unlisted + " were not on the primary ballot."));
    } else if (race.filedCount) {
      badges.push(headBadge("count", "badge-neutral", race.filedCount + " filed, none past $5k",
        race.filedCount + " people have filed with the FEC for this seat, " +
        "but none has yet reported raising $5,000 - the point at which " +
        "federal law treats someone as a candidate."));
    } else {
      badges.push(headBadge("count", "badge-neutral", "Nobody has filed"));
    }

    /* People the results page puts on the ballot but the FEC has no
     * filing for. Leaving them off would make the header lie. */
    if (noProfile.length) {
      badges.push(headBadge("noprofile", "badge-warn", noProfile.length + " with no profile here",
        "On the November ballot " + KYC.ballotSource(race) + ", with no FEC filing " +
        "over $5,000 - the point at which federal law treats someone as a " +
        "candidate - so no profile here: " + noProfile.join(", ")));
    }

    if (race.contested && race.filedCount) {
      badges.push(headBadge("registered", "badge-neutral", race.filedCount + " registered with the FEC",
        "Everyone registered with the FEC for this seat, including the sitting " +
        "member and everyone below the $5,000 threshold."));
    }
    // Where the statuses above were read, linked (TRUST-06).
    var source = KYC.resultsSourceHtml(race);
    if (source) badges.push({ key: "source", html: source, text: "" });
    return badges;
  }

  /** The race's head badges; *opts.shared* (sharedBadges) marks the ones
   *  every race on the page shares. */
  function raceBadges(race, opts) {
    var shared = (opts && opts.shared) || {};
    var inRow = !!(opts && opts.inRow);
    return raceBadgeItems(race).map(function (b) {
      var same = sameBadge(shared[b.key], b);
      return headBadgeHtml(b, same, inRow && !same && !!ROW_BADGES[b.key]);
    }).join("");
  }

  function sameBadge(a, b) {
    return !!a && !!b && !a.html && !b.html && a.text === b.text && a.title === b.title && a.href === b.href;
  }

  /* The facts a page of races may share: when its primary was, what kind
   * of primary, when a runoff would be. */
  var SHAREABLE = ["primary", "kind", "runoff"];

  /** The head badges every one of *races* carries in the same words, by
   *  key: California's 52 heads each said "Primary held June 2, 2026" and
   *  "Top-two primary" (VISUALS-15). {} for fewer than two races. */
  function sharedBadges(races) {
    var shared = {};
    if (!races || races.length < 2) return shared;
    var lists = races.map(raceBadgeItems);
    SHAREABLE.forEach(function (key) {
      var first = null;
      var same = lists.every(function (items) {
        var b = items.filter(function (x) { return x.key === key; })[0];
        if (!b) return false;
        if (!first) first = b;
        return sameBadge(first, b);
      });
      if (same && first) shared[key] = first;
    });
    return shared;
  }

  /** One race: its header, the people still in it, and the people the
   *  primary removed folded underneath. *people* is the already-filtered
   *  list of profiles to show; *opts.title* overrides the heading. */
  /* A seat's holder who is running for another seat is not one of the
   * people running for this one: CA-3's grid opened with "Kevin Kiley -
   * Running for House CA-6; On the November ballot", and a reader skimming
   * it saw three people on CA-3's ballot (RACES-18). They are one line
   * above it, which says where they are running. Once the new Congress
   * sits, one seated for the seat they won is apart the same way
   * (KYC.movedFrom): CA-41 read "Elected: Ken Calvert (R), Linda Sánchez
   * (D)" on the January rehearsal of 2026-11-10. */
  function elsewhere(race, p) {
    return KYC.movedFrom(race, p);
  }

  /* What a seat's holder running elsewhere is doing, after "who": the one
   * clause the race's "Held by" line and its folded row both say. */
  function heldByWhat(p, race) {
    return KYC.movedLine(race, p).clause;
  }

  /* The moved holder above the race: "Held by X, who ..." while they sit in
   * the seat, with how to reach their office as their card would (GRID-16);
   * "X, who held this seat, ..." once they do not (KYC.movedSentence). */
  function heldByLine(p, race) {
    var name = '<button type="button" class="link-button" data-id="' +
      KYC.escapeAttr(p.id) + '">' + KYC.escapeHtml(p.name) + "</button>";
    if (!(race ? KYC.sitsIn(race, p) : KYC.seated(p))) {
      return '<p class="race-held">' + name + ", who held this seat, " +
        KYC.escapeHtml(heldByWhat(p, race)) + ".</p>";
    }
    var contact = contactLink(p, "card-contact race-held-contact");
    return '<p class="race-held">Held by ' + name + ", who " +
      KYC.escapeHtml(heldByWhat(p, race)) + "." + (contact ? " " + contact : "") + "</p>";
  }

  /** Who holds the seat, in sentences, for a folded race's row: the holder
   *  running elsewhere in the words of the race's own "Held by" line; an
   *  open seat in its badge's words (openSeatWhy); an empty seat by its
   *  vacancy record; else the holder on this race's ballot. A member who
   *  has left since (rule 67) is never "held by". *split* is racePeople's. */
  function holderWords(race, split) {
    var out = [];
    var holders = split.people.filter(function (p) {
      return (race.incumbentIds || []).indexOf(p.id) !== -1;
    });
    var vacancy = !holders.length && !split.moved.length && race.chamber === "House" && KYC.vacancyOf
      ? KYC.vacancyOf(race.state, race.district || 0) : null;
    if (race.openSeat && !vacancy) out.push("Open seat.");
    if (split.moved.length) {
      split.moved.forEach(function (p) { out.push(KYC.movedSentence(race, p)); });
    } else if (vacancy) {
      out.push(KYC.vacancyNote(vacancy));
    } else if (race.openSeat) {
      out.push(openSeatWhy(race));
    } else if (!holders.length) {
      out.push(noMember());
    } else {
      holders.forEach(function (p) {
        // A holder out of the race (a lost primary) says so in their card's
        // words: the ballot below does not name them.
        var spec = offBallot(p) ? KYC.standing(p, "card") : null;
        // One who has left since says until when, as the Senate view's
        // "Held the seat until" does, never "Held by" (rule 67), with their
        // card's status as the section's line gives it (rule 99): TX-37's row
        // read "Held by Lloyd Doggett until Jan. 3, 2027." in January, without
        // the "Did not run for re-election" its section gave him.
        out.push(KYC.sitsIn(race, p) ? "Held by " + p.name + (spec ? " (" + spec.label + ")" : "") + "."
          : p.formerMember ? p.name + ", who held this seat until " + KYC.dateWords(p.formerMember.left) +
            (spec ? " (" + spec.label + ")" : "") + "."
          : p.name + " held this seat in the 2026 race.");
      });
    }
    return out.join(" ");
  }

  /* A person in a row: their name, party and any ballot line not their
   * party's, as their card gives them. Under a group label that already
   * says write-in, a party filed as "Write-in" is not said again (Texas's
   * Senate row read "Write-in candidate: Bradford Winston Hall (Write-in)"). */
  function rowName(p, label) {
    var abbr = KYC.partyAbbr(p);
    if (/^write-?in$/i.test(abbr) && /write-?in/i.test(label || "")) abbr = "";
    var line = KYC.ballotLine(p);
    return p.name + (abbr ? " (" + abbr + ")" : "") + (line ? " – " + line + " line" : "");
  }

  /** Who a folded race's row names, from the helpers its section uses:
   *  `ballot`, everyone on the November ballot grouped by the status words
   *  their cards carry (KYC.standing), with the results' names that have no
   *  profile here; `unsettled`, the filers the results do not settle,
   *  never counted as on it (rule 62), grouped the same way. Each group is
   *  [label, [names]]. A holder with no status yet is named by the line
   *  above, and a filer before any primary carries the card's own word. */
  function rowPeople(race, split) {
    var ballot = [];
    var unsettled = [];
    var add = function (list, label, name) {
      var group = list.filter(function (g) { return g[0] === label; })[0];
      if (!group) list.push(group = [label, []]);
      group[1].push(name);
    };
    split.running.forEach(function (p) {
      var spec = KYC.standing(p, "card");
      if (spec && spec.unknown) return add(unsettled, spec.label, rowName(p, spec.label));
      // A member seated since in the seat this race decided (rule 67), with
      // no result read for them yet, in the Senate view's words for them.
      var label = spec ? spec.label : p.isCandidate ? SEAT_BADGES.challenger.label
        : p.raceRole === "winner" && KYC.sitsIn(race, p) && race.year ? "Holds the seat (won it in " + race.year + ")"
        : "";
      if (label) add(ballot, label, rowName(p, label));
    });
    var u = unprofiledNames(race);
    var parties = ((race.results || {}).otherParties) || {};
    // Credited as the section's own note credits them (rules 64, 77), and
    // in the qualified list's words on an open primary's seat.
    var noProfileLabel = ((race.results || {}).fromQualifiedList ||
        (race.results || {}).fromOfficeResults ? "Also on the Nov 3 ballot "
      : "Also on the November ballot ") + KYC.ballotSource(race) + ", no profile here";
    u.none.forEach(function (n) {
      var abbr = parties[n] ? KYC.partyAbbr({ party: parties[n] }) : "";
      add(ballot, noProfileLabel, n + (abbr ? " (" + abbr + ")" : ""));
    });
    u.maybe.forEach(function (m) {
      add(ballot, "Also named " + KYC.ballotSource(race) + ", may be a profile here under another spelling",
        m.name);
    });
    return { ballot: ballot, unsettled: unsettled };
  }

  /* The head badges a row repeats: the outcome, the count of who is on the
   * ballot (the head's own figure, rule 73), and the ballot's dates and
   * kind where they differ from the page's other races. */
  var ROW_BADGES = { outcome: true, count: true, primary: true, kind: true, runoff: true };

  /* A group's label over more than one name: a label that names one
   * person ("Write-in candidate", "2026 challenger") is made plural; the
   * status words ("Lost primary", "On the November ballot") need nothing. */
  function groupLabel(label, count) {
    return count > 1 && /(candidate|challenger)$/.test(label) ? label + "s" : label;
  }

  function groupsHtml(cls, groups) {
    return groups.map(function (g) {
      return '<span class="' + cls + '"><span class="race-row-label">' +
        KYC.escapeHtml(groupLabel(g[0], g[1].length)) +
        ":</span> " + g[1].map(function (name) {
          return '<span class="race-row-name">' + KYC.escapeHtml(name) + "</span>";
        }).join(", ") + ".</span> ";
    }).join("");
  }

  /** A race folded to one row (VISUALS-15): a heading whose button opens
   *  the race's section below it. *fold*: {short, label, shared}: the
   *  district's number or "Senate", the race's name, and the badges the
   *  page says once (sharedBadges). Drawn hidden; the page shows it where
   *  it folds. */
  function raceRow(race, split, fold) {
    var who = rowPeople(race, split);
    // An outcome the people's own label already gives ("Awaiting result:
    // ...") is not said a second time, nor "Seated: X" where X is listed
    // under "Seated for the new term" (TX-37's row said Greg Casar twice).
    var seat = KYC.recordPhase() ? KYC.seatedIn(race) : null;
    var said = function (b) {
      if (b.key !== "outcome") return false;
      if (who.ballot.some(function (g) { return g[0] === b.text; })) return true;
      // b.text is the badge's markup without its tags: escaped.
      return !!seat && b.text === "Seated: " + KYC.escapeHtml(seat.name) && who.ballot.some(function (g) {
        return /^Seated for /.test(g[0]) && g[1].some(function (n) {
          return n === seat.name || n.indexOf(seat.name + " ") === 0;
        });
      });
    };
    var badges = raceBadgeItems(race).filter(function (b) {
      return ROW_BADGES[b.key] && !sameBadge((fold.shared || {})[b.key], b) && !said(b);
    }).map(function (b) {
      // Inside a button: the words, never a link.
      return b.html || '<span class="badge ' + KYC.escapeAttr(b.cls.replace(/ ?badge-link/, "")) + '">' +
        KYC.escapeHtml(b.text) + "</span>";
    }).join(" ");
    var held = holderWords(race, split);
    return '<h3 class="race-row-title" hidden><button type="button" class="race-row" aria-expanded="true" ' +
      'aria-controls="' + KYC.escapeAttr("race-body-" + race.id) + '" data-race-toggle="' +
      KYC.escapeAttr(race.id) + '">' +
      '<span class="race-row-num' + (/^\d+$/.test(fold.short) ? "" : " is-word") + '" aria-hidden="true">' +
      KYC.escapeHtml(fold.short) + "</span>" +
      '<span class="race-row-main"><span class="sr-only">' + KYC.escapeHtml(fold.label) + ". </span>" +
      (held ? '<span class="race-row-held">' + KYC.escapeHtml(held) + "</span> " : "") +
      groupsHtml("race-row-ballot", who.ballot) + groupsHtml("race-row-unsettled", who.unsettled) +
      (badges ? '<span class="race-row-badges">' + badges + "</span>" : "") + "</span>" +
      KYC.icon("chevron", "race-row-chevron") + "</button></h3>";
  }

  /* The people the primary removed, folded under the race. With
   * *opts.lazyOut* their cards are drawn only when the list is opened
   * (fillOut): the grid's race view built 2,515 cards, 3.3 MB of markup,
   * most of them folded away (GRID-14). */
  var lazyPeople = {};

  function fillOut(details) {
    var key = details.getAttribute("data-out-race");
    var people = lazyPeople[key];
    var grid = details.querySelector(".card-grid");
    if (!people || !grid || grid.childElementCount) return;
    grid.innerHTML = people.map(function (p) { return card(p); }).join("");
  }

  /** A race's people as every view that lists the race splits them: the
   *  seat's holder running elsewhere (*moved*, one line above the race),
   *  the seat's holder off its ballot (*holders*, one line above it, in their
   *  own status: Thom Tillis did not run, and is nobody who "lost the primary,
   *  withdrew, or were not on the primary ballot", rule 92), the people still
   *  in it (*running*) and those no longer in it (*out*), each in the
   *  pipeline's order; *people* is everyone but the moved. The race sections
   *  and the Your ballot page split them here, so the two list the same
   *  people (rules 12 and 73). */
  function racePeople(race, people) {
    var moved = people.filter(function (p) { return elsewhere(race, p); });
    people = people.filter(function (p) { return moved.indexOf(p) === -1; });
    var held = function (p) {
      return !p.isCandidate && (race.incumbentIds || []).indexOf(p.id) !== -1;
    };
    return { moved: moved, people: people,
             holders: people.filter(function (p) { return offBallot(p) && held(p); }),
             running: people.filter(function (p) { return !offBallot(p); }),
             out: people.filter(function (p) { return offBallot(p) && !held(p); }) };
  }

  /* The seat's holder off its ballot, above the race: their name and their
   * card's status, and a member who has left since held it in the record's
   * words, never "Held by" (rule 67). */
  function holderLine(p, cls, race) {
    var name = '<button type="button" class="link-button" data-id="' + KYC.escapeAttr(p.id) + '">' +
      KYC.escapeHtml(p.name) + "</button>";
    var sits = race ? KYC.sitsIn(race, p) : KYC.seated(p);
    return '<p class="race-held race-held-off' + (cls ? " " + cls : "") + '">' +
      (sits ? "Held by " + name : name + " held this seat in the 2026 race") + " " +
      statusBadge(p) + "</p>";
  }

  function raceSection(race, people, opts) {
    opts = opts || {};
    var split = racePeople(race, people);
    var moved = split.moved, running = split.running, out = split.out;
    people = split.people;
    var body = moved.map(function (p) { return heldByLine(p, race); }).join("") +
      split.holders.map(function (p) { return holderLine(p, "", race); }).join("") +
      '<div class="card-grid">' + running.map(function (p) { return card(p); }).join("") + "</div>" +
      unprofiledNote(race) + orderNote(running.length ? running : people, race, people.length);
    if (out.length) {
      if (opts.lazyOut) lazyPeople[race.id] = out;
      body +=
        '<details class="race-out"' + (opts.lazyOut ? ' data-out-race="' +
          KYC.escapeAttr(race.id) + '"' : "") + "><summary>" + out.length +
        " no longer in this race &mdash; lost the primary, withdrew, or were " +
        "not on the primary ballot</summary>" +
        '<div class="card-grid">' + (opts.lazyOut ? "" : out.map(function (p) { return card(p); })
          .join("")) + "</div></details>";
    }
    var title = opts.title || race.label;
    var link = opts.stateLink === false ? "" :
      ' <a class="race-state-link" href="' + KYC.escapeAttr(KYC.stateUrl(race.state)) +
      '" title="' + KYC.escapeAttr("Everything about " + KYC.placeWords(race.state)) + '">' +
      KYC.escapeHtml(KYC.stateName(race.state)) + " &rsaquo;</a>";
    // The people first, then the markets: a reader came for who is running,
    // and 61% of House market blocks only show a 95-99% favourite. Beside
    // the people the markets are closed until opened, at every width and in
    // every view (TRUST-14): open on a desktop state page and in the map's
    // panel, closed on a phone and on a profile, the same prices read as a
    // verdict in some places and not others.
    var odds = KYC.odds ? KYC.odds.render(race, { compact: !opts.fullOdds,
                                                  collapsed: opts.collapsedOdds !== false }) : "";
    // Then what the race is fought with and over: each campaign's money,
    // the seat's last result, and the ballot side by side.
    var extra = moneyBlock(race, people, { open: opts.moneyOpen, lazy: !!opts.lazyOut,
                                          scope: opts.scope }) +
      lastTimeBlock(race, { lazy: !!opts.lazyOut, scope: opts.scope }) +
      compareBlock(race, people, { scope: opts.scope });
    var inner = [
      '<div class="race-head"><h3 class="race-title">',
      KYC.escapeHtml(title), link, "</h3>", raceBadges(race, { shared: (opts.fold || {}).shared, inRow: !!opts.fold }),
      '<button type="button" class="btn race-share" data-share-race="' + KYC.escapeAttr(race.id) +
        '" aria-label="' + KYC.escapeAttr("Copy link to " + race.label) + '">' +
        KYC.icon("share") + " Copy link</button>",
      "</div>",
      opts.lead ? '<p class="race-order race-lead">' + opts.lead + "</p>" : "",
      body,
      extra ? '<div class="race-extra">' + extra + "</div>" : "",
      odds,
    ].join("");
    if (!opts.fold) {
      return '<section class="race" id="' + KYC.escapeAttr("race-" + race.id) + '">' + inner + "</section>";
    }
    /* *opts.fold*: the race can fold to one row (raceRow) over today's
     * section, which stays in the page below it - hidden until found, so
     * the browser's find and the page's search still reach it. Drawn
     * open, the row hidden: the page folds it where it should. */
    var fold = opts.fold;
    return '<section class="race race-foldable" id="' + KYC.escapeAttr("race-" + race.id) +
      '" data-race="' + KYC.escapeAttr(race.id) + '">' + raceRow(race, split, fold) +
      '<div class="race-body" id="' + KYC.escapeAttr("race-body-" + race.id) + '">' + inner +
      '<p class="race-close-row" hidden><button type="button" class="btn race-close" data-race-close="' +
      KYC.escapeAttr(race.id) + '">' + KYC.icon("chevron", "race-close-icon") + " Close " +
      KYC.escapeHtml(fold.label) + "</button></p></div></section>";
  }

  /* How the people of a race are listed, under them, where there are two
   * or more to order (TRUST-15). The order is the pipeline's
   * (races.order_people); the sentence names the holder only when *people*
   * opens with one (KYC.raceOrderNote). *count*, when given, is how many
   * the whole list holds. */
  function orderNote(people, race, count) {
    var n = count === undefined ? people.length : count;
    return n > 1
      ? '<p class="race-order">' + KYC.escapeHtml(KYC.raceOrderNote(people, race)) + "</p>"
      : "";
  }

  /* The people the published results put on the November ballot whom no
   * profile here matches, split into those with no profile at all and
   * those whose name may be a profile's under another spelling. */
  function unprofiledNames(race) {
    var res = (race && race.results) || {};
    var maybe = res.maybeProfiled || {};
    var names = res.otherNominees || [];
    return {
      none: names.filter(function (n) { return !maybe[n]; }),
      maybe: names.filter(function (n) { return maybe[n]; })
        .map(function (n) { return { name: n, id: maybe[n] }; }),
    };
  }

  /* One visible line for them, in every view that lists a race: the race
   * sections, the profile's race panel, the district pages, the Senate view
   * and the map's state panel. Left out, a member with a named November
   * opponent read as unopposed, and Tennessee's Senate seat listed two
   * people running over a ballot of nine. */
  function unprofiledNote(race, cls) {
    var u = unprofiledNames(race);
    var parties = ((race && race.results) || {}).otherParties || {};
    var parts = [];
    if (u.none.length) {
      // Each with their party, as the ballot or the results give it: a
      // bare name beside a market line for "Republican party" left the
      // reader to guess which of two names it was.
      parts.push("Also on the November ballot, " + KYC.escapeHtml(KYC.ballotSource(race)) +
        ", with no FEC filing over $5,000 and so no profile here: " +
        u.none.map(function (n) {
          return KYC.escapeHtml(n) + (parties[n] ? " (" + KYC.escapeHtml(parties[n]) + ")" : "");
        }).join(", ") + ".");
    }
    u.maybe.forEach(function (m) {
      var who = KYC.byId(m.id);
      // Credited to whoever named them: Florida's certified list, not "the
      // results", named FL-13's Tony D'Arrigo.
      parts.push("Also named, " + KYC.escapeHtml(KYC.ballotSource(race)) + ": " +
        KYC.escapeHtml(m.name) + ", who may be " +
        KYC.escapeHtml(who ? who.name : "a candidate with a profile here") +
        " under another spelling; this site has not confirmed it.");
    });
    return parts.length ? '<p class="' + (cls || "race-note") + '">' + parts.join(" ") + "</p>" : "";
  }

  /* ------------------------------------------------- money in the race */

  /* Raised, spent and cash on hand for each person on the ballot, as bars
   * on one scale (VISUALS-20, PERSONA-11). The bars are neutral ink: the
   * party is in the name chip only, so the length reads as money and not as
   * a side. Each row carries its own through-date, because campaigns file
   * on different days (NC's Senate nominees: Jun 30 and Sep 30), and the
   * labels are rounded; the exact figure is the profile's. */
  var MONEY = [
    ["receipts", "Raised", "Raised, including loans and transfers (FEC)"],
    ["disbursements", "Spent", "Spent (FEC)"],
    ["cashOnHand", "Cash", "Cash on hand at the end of the period (FEC)"],
  ];

  /* A person in a race block, opening their profile; in their own dialog
   * (*self*: their ids, a member's filing for this seat among them) their
   * name alone, so no one is listed as a link to themselves (PROFILES-02). */
  function personButton(p, attr, self) {
    if (self && self[p.id]) return '<span class="money-self">' + KYC.escapeHtml(p.name) + "</span>";
    return '<button type="button" class="link-button" ' + (attr || "data-id") + '="' +
      KYC.escapeAttr(p.id) + '">' + KYC.escapeHtml(p.name) + "</button>";
  }

  function partyChip(p) {
    return '<span class="party-chip ' + KYC.partyClass(p) + '">' +
      KYC.escapeHtml(p.party) + "</span>";
  }

  /* What outside groups reported spending for and against a person, as
   * filed: each side's own total, never a net (kyc/outside.py). */
  var OUTSIDE_NOTE = "Independent expenditures: money spent by groups that are not the " +
    "campaign (super PACs, party committees, other PACs) to support or oppose this candidate, " +
    "as the FEC totals them by candidate. The FEC processes filings days to weeks after they " +
    "are made, sometimes longer, so the latest spending, reported in 24- and 48-hour reports, " +
    "is often not yet in these totals, and in a race spent on heavily near the election the " +
    "totals can be well below what has been spent. Each side is shown as filed; nothing is netted.";
  /* The words every view says outside spending in: one implementation
   * (rule 12) for the race's money row, its comparison and the dialog. */
  function outsideTotals(o) {
    // A side whose total is below zero is shown as filed and said to be
    // one: "spent -$28K supporting" read as nothing a reader could parse
    // (Jimmy Gomez, the January sweep of 2026-11-11).
    var side = function (total, n, word) {
      var notes = [];
      if (n) notes.push(n + (n === 1 ? " group" : " groups"));
      if (total < 0) notes.push("as filed: a refund or correction the FEC counts against earlier spending");
      return total ? KYC.moneyShort(total) + " " + word +
        (notes.length ? " (" + notes.join("; ") + ")" : "") : "";
    };
    return [side(o.support, o.supportCommittees, "supporting"),
            side(o.oppose, o.opposeCommittees, "opposing")].filter(Boolean).join(" and ");
  }

  /** " in 2025–26": the two-year cycle the FEC totals it for. */
  function outsideCycle(o) {
    var year = parseInt(o.cycle, 10);
    return year ? " in " + (year - 1) + "–" + String(year).slice(2) : "";
  }

  /** "[lead]Outside groups spent $2.4M supporting (4 groups) and ... in
   *  2025–26", escaped. */
  function outsideSentence(o, lead) {
    return KYC.keepRanges(KYC.escapeHtml((lead || "") + (lead ? "outside" : "Outside") +
      " groups spent " + outsideTotals(o) + outsideCycle(o)));
  }

  function fecLink(o, label) {
    return '<a href="' + KYC.escapeAttr(o.url) + '" target="_blank" rel="noopener noreferrer">' +
      KYC.escapeHtml(label || "FEC") + "</a>";
  }

  function outsideSpan(o, lead, opts) {
    return '<span class="money-outside' + (opts && opts.block ? " block" : "") + '" title="' +
      KYC.escapeAttr(OUTSIDE_NOTE) + '">' + outsideSentence(o, lead) +
      ", in the filings the FEC had processed when read on " +
      KYC.escapeHtml(KYC.dateWords(o.asOf)) +
      // Said on the line, where a phone reader sees it (wave 2d review: a
      // title alone let the totals read as the race's whole scale).
      "; the latest spending may not be in them yet" +
      " &middot; " + fecLink(o) + "</span>";
  }

  function chamberWord(p) {
    return /Senate/.test((p && p.chamber) || "") ? "Senate" : "House";
  }

  /* A member running for the other chamber has two candidacies, and the
   * FEC totals outside spending under each id apart (kyc/outside.py
   * elsewhere): on the member's own line it says whose candidacy it is, and
   * the campaign they are running carries it on a line of its own, never
   * added to its own figures. Andy Barr's $7.2 million under his House id
   * read as his Senate race's under a House candidacy he is not running. */
  function outsideLead(p) {
    var o = p.outsideSpending;
    if (!o.runningElsewhere) return "";
    var running = KYC.byId(o.runningElsewhere);
    var line = KYC.contestLine(p);
    return "Filed under their " + (o.candidacy || chamberWord(p)) + " candidacy, not the " +
      (running ? chamberWord(running) : "other") + " campaign they " +
      (line && line.past ? "ran" : "are running") + ": ";
  }

  function outsideOtherLead(o) {
    return "Filed separately under their " + (o.candidacy || "other") +
      " candidacy, and not added in here: ";
  }

  function outsideLine(p, opts) {
    var o = p && p.outsideSpending;
    if (!o) return "";
    return outsideSpan(o, outsideLead(p), opts);
  }

  function outsideOtherLine(p, opts) {
    var o = p && p.outsideSpendingOther;
    if (!o) return "";
    return outsideSpan(o, outsideOtherLead(o), opts);
  }

  /* One side's committees, each with its amount in a column, as the FEC
   * files their names (an acronym's capitals are its own: LCV, AFSCME). */
  function outsideSide(word, total, n, top) {
    if (!total) return "";
    top = top || [];
    var row = function (name, amount, cls) {
      return '<li class="outside-row' + (cls ? " " + cls : "") + '"><span class="outside-name">' +
        KYC.escapeHtml(name) + '</span> <span class="outside-amount">' +
        KYC.escapeHtml(KYC.moneyShort(amount)) + "</span></li>";
    };
    var more = n - top.length;
    return '<div class="outside-side"><ul class="outside-list">' +
      row(word, total, "outside-side-head") +
      top.map(function (c) { return row(c.committee, c.total); }).join("") +
      (more > 0 ? '<li class="outside-more">and ' + more + (more === 1 ? " more group" :
        " more groups") + "</li>" : "") + "</ul></div>";
  }

  /* The dialog's outside spending (PERSONA-12): a short line of each side's
   * total and its number of groups, each side's committees with their
   * amounts in a column, and at the foot what the totals are and are not,
   * the day they were read and the FEC's page. Two sides, never a net. */
  function outsideDetail(p) {
    var o = p && p.outsideSpending;
    var other = p && p.outsideSpendingOther;
    if (!o && !other) return "";
    var html = '<span class="field-label outside-head">Outside spending</span>';
    var reads = [];
    if (o) {
      html += '<p class="outside-summary">' + outsideSentence(o, outsideLead(p)) + ".</p>" +
        '<div class="outside-sides">' +
        outsideSide("Supporting", o.support, o.supportCommittees, o.supportTop) +
        outsideSide("Opposing", o.oppose, o.opposeCommittees, o.opposeTop) + "</div>";
      reads.push(o);
    }
    if (other) {
      html += '<p class="outside-summary outside-other">' +
        outsideSentence(other, outsideOtherLead(other)) + ".</p>";
      reads.push(other);
    }
    // The day each was read and its FEC page; one day said once.
    var label = function (r) {
      return reads.length > 1 ? "FEC, " + (r.candidacy || "other") + " candidacy" : "FEC";
    };
    var oneDay = reads.every(function (r) { return r.asOf === reads[0].asOf; });
    var foot = oneDay
      ? "Read on " + KYC.escapeHtml(KYC.dateWords(reads[0].asOf)) + ": " +
        reads.map(function (r) { return fecLink(r, label(r)); }).join(" &middot; ") + "."
      : reads.map(function (r) {
          return "Read on " + KYC.escapeHtml(KYC.dateWords(r.asOf)) + ": " + fecLink(r, label(r)) + ".";
        }).join(" ");
    return html + '<p class="outside-note">' + KYC.escapeHtml(OUTSIDE_NOTE) + " " + foot + "</p>";
  }

  function moneyRow(p, max, attr, self) {
    var bars = "";
    var any = false;
    MONEY.forEach(function (spec) {
      var value = KYC.moneyAmount(p, spec[0]);
      if (value === null) return;
      any = true;
      var width = max > 0 ? Math.max(0, Math.min(100, 100 * value / max)) : 0;
      bars += '<span class="money-bar" title="' + KYC.escapeAttr(spec[2] + ": " + p[spec[0]]) + '">' +
        '<span class="money-label">' + KYC.escapeHtml(spec[1]) + "</span>" +
        '<span class="money-track" aria-hidden="true"><span class="money-fill" style="width:' +
        width.toFixed(1) + '%"></span></span>' +
        '<span class="money-value">' + KYC.escapeHtml(KYC.moneyShort(value)) + "</span></span>";
    });
    var through = p.financeAsOf ? "through " + KYC.dateWords(p.financeAsOf) : "";
    // The totals' own source, linked to the filing they are from: the only
    // "FEC" link in the row was the outside-spending one's.
    var fec = p.fecCandidateId
      ? '<a href="' + KYC.escapeAttr("https://www.fec.gov/data/candidate/" +
          encodeURIComponent(p.fecCandidateId) + "/") + '" target="_blank" ' +
        'rel="noopener noreferrer" title="' + KYC.escapeAttr("Candidate " + p.fecCandidateId +
          "'s filings at the Federal Election Commission") + '">FEC</a>'
      : "FEC";
    var body = any
      ? '<span class="money-bars">' + bars + "</span>" +
        '<span class="money-asof">' + fec + KYC.escapeHtml(through ? ", " + through : "") +
        "</span>"
      // No figure: the absence in its own words (rule 19), never a $0 bar.
      : '<span class="money-none">' + KYC.renderField(p, "receipts") + "</span>";
    return '<li class="money-row"><span class="money-who">' + personButton(p, attr, self) + " " +
      partyChip(p) + "</span>" + body + outsideLine(p) + outsideOtherLine(p) + "</li>";
  }

  /* The people a race's money block and comparison list: those on its
   * ballot, in the race's own order. */
  function ballotPeople(race, people) {
    return people.filter(function (p) { return !offBallot(p) && !elsewhere(race, p); });
  }

  /* *opts.summary* names the race where a view lists several: the map's
   * panel holds a state's House races side by side (VISUALS-20). */
  function moneyBlock(race, people, opts) {
    opts = opts || {};
    var shown = ballotPeople(race, people);
    if (!shown.length) return "";
    return fold("race-money", opts.summary || "Money in the race", opts, (opts.scope || "race") + ":money:" + race.id,
      race.state, function () {
        var max = 0;
        shown.forEach(function (p) {
          MONEY.forEach(function (spec) {
            var v = KYC.moneyAmount(p, spec[0]);
            if (v !== null && v > max) max = v;
          });
        });
        var below = (((race.results || {}).belowThreshold) || []).map(function (b) {
          return KYC.escapeHtml(b.name);
        });
        return '<p class="race-note">Each campaign’s own totals as filed with the FEC, on one ' +
          "scale. Raised includes loans and transfers. Campaigns report through different " +
          "days; each row says which. Exact figures are on each profile.</p>" +
          '<ul class="money-rows">' + shown.map(function (p) {
            return moneyRow(p, max, opts.attr, opts.self);
          }).join("") + "</ul>" +
          (below.length ? '<p class="race-note">On the ballot with no FEC filing over $5,000: ' +
            below.join(", ") + ".</p>" : "");
      });
  }

  /* A race's fold: drawn now when it opens on arrival, else when the reader
   * opens it (fillFold). The grid's races view holds 475 races, and drawn
   * at once their money and last results nearly doubled its markup, which
   * GRID-14 had cut to 2.5 MB.
   *
   * A fold about the race's people (*state*, the race's) needs their whole
   * records: the grid and the map hold everyone's card only, and the money
   * and the ballot side by side are in the state's own file (rule 94),
   * loaded when the fold opens. Never drawn from the cards, where every
   * figure would read "No data". */
  var lazyFolds = {};

  function fold(cls, summary, opts, key, state, body) {
    var ready = !state || KYC.peopleFull(state);
    var eager = ready && (opts.open || !opts.lazy);
    if (!eager) lazyFolds[key] = { body: body, state: ready ? null : state };
    return '<details class="' + cls + '"' + (eager && opts.open ? " open" : "") +
      (eager ? "" : ' data-fold="' + KYC.escapeAttr(key) + '"') + "><summary>" +
      KYC.escapeHtml(summary) + '</summary><div class="fold-body">' + (eager ? body() : "") +
      "</div></details>";
  }

  function fillFold(details) {
    var entry = lazyFolds[details.getAttribute("data-fold")];
    var target = details.querySelector(".fold-body");
    if (!entry || !target || target.childElementCount) return;
    if (!entry.state || KYC.peopleFull(entry.state)) {
      target.innerHTML = entry.body();
      return;
    }
    target.innerHTML = '<p class="race-note" role="status">Loading ' +
      KYC.escapeHtml(KYC.possessive(KYC.placeWords(entry.state), "’")) + " campaigns&hellip;</p>";
    KYC.loadPeople(entry.state).then(function (ok) {
      if (ok) {
        target.innerHTML = entry.body();
        return;
      }
      // Said, and asked again the next time the fold opens.
      target.innerHTML = '<p class="race-note kyc-absent" role="status">' +
        KYC.escapeHtml(KYC.peopleProblem() || "The campaigns\u2019 figures did not load. " +
          "Close this and open it again to retry.") + "</p>";
      var again = function () {
        if (details.open) return;
        details.removeEventListener("toggle", again);
        target.innerHTML = "";
      };
      details.addEventListener("toggle", again);
    });
  }

  /* ------------------------------------------------ compare the ballot */

  /* The people on a race's ballot side by side (GRID-17): party and
   * ballot line, offices held, money with its date, the campaign's own
   * platform headings with where they came from, and its site. No net
   * worth (rule 26); money only as filed (rule 61). */

  /* What was looked at, under a platform the comparison cannot show: a
   * member's official website is not a campaign's site (wave 2d review:
   * Ossoff's "Not listed on their official site" beside Collins's "No
   * data" read as Ossoff having no platform). */
  var MEMBER_SITE_ABSENCES = { not_listed: 1, see_site: 1, see_home: 1 };
  function platformLooked(p) {
    var q = (p.quality || {}).platforms;
    return MEMBER_SITE_ABSENCES[q]
      ? "This site read their official website, not a campaign site"
      : "Nothing recorded from a campaign site or article";
  }

  function compareCell(p, what) {
    if (what === "party") {
      // The FEC files a write-in's party as "Write-in": a way of running,
      // not a party, said as a status (wave 2d review).
      if (/^write-?in$/i.test(String(p.party || "").trim())) {
        return '<span class="faint">Write-in candidate; no party on file</span>';
      }
      // ballotLineSuffix is markup already escaped: " – Working Families line".
      var line = KYC.ballotLineSuffix(p);
      return partyChip(p) + (line
        ? ' <span class="faint">' + line.replace(/^ – /, "") + "</span>" : "");
    }
    if (what === "held") return KYC.officesHeldShort(p.politicalHistory, 4);
    if (what === "money") {
      var lines = MONEY.map(function (spec) {
        var v = KYC.moneyAmount(p, spec[0]);
        return v === null ? "" : "<li>" + KYC.escapeHtml(spec[1]) + " " +
          KYC.escapeHtml(KYC.moneyShort(v)) + "</li>";
      }).filter(Boolean);
      if (!lines.length) return KYC.renderField(p, "receipts");
      return '<ul class="compare-list">' + lines.join("") + "</ul>" +
        '<span class="faint">' + KYC.escapeHtml("FEC" + (p.financeAsOf ? ", through " +
          KYC.dateWords(p.financeAsOf) : "")) + "</span>" + outsideLine(p, { block: true }) +
        outsideOtherLine(p, { block: true });
    }
    if (what === "platform") {
      var plat = KYC.platformItems(p);
      if (!plat) {
        return KYC.renderField(p, "platforms") + '<span class="faint compare-source">' +
          KYC.escapeHtml(platformLooked(p)) + "</span>";
      }
      return '<ul class="compare-list">' + plat.items.slice(0, 8).map(function (x) {
        return "<li>" + KYC.escapeHtml(x) + "</li>";
      }).join("") + (plat.items.length > 8 ? '<li class="faint">and ' + (plat.items.length - 8) +
        " more</li>" : "") + "</ul>" + '<span class="faint compare-source">' +
        KYC.escapeHtml(platformFrom(p)) +
        "</span>";
    }
    if (what === "site") {
      return p.campaignSite
        ? '<a href="' + KYC.escapeAttr(p.campaignSite) + '" target="_blank" ' +
          'rel="noopener noreferrer">' + KYC.escapeHtml(String(p.campaignSite)
            .replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")) + "</a>"
        : '<span class="kyc-absent">None linked</span>';
    }
    return "";
  }

  /* Where each cell's platform came from, in words under it. The row was
   * headed "in the campaign's words" over sitting members' platforms that
   * are this site's own roster summaries (rules 38, 61); a badge reading
   * "Campaign site" also sat right above the row of that name. */
  var PLATFORM_FROM = {
    "campaign-site": "Headings from the campaign’s own site",
    // A member's, from their official website (kyc/members.py, rule 86):
    // the office's site, not the campaign's, and said as the dialog says
    // it - a home page's featured issues may not be every issue.
    "official-site": "The issues their official website lists",
    "official-featured": "The issues their official website’s home page features",
    "wikipedia": "From the candidate’s Wikipedia article",
    "election-page": "From Wikipedia’s 2026 election page",
    roster: "This site’s roster summary, not the campaign’s words",
  };

  function platformFrom(p) {
    var source = (p.fieldSources || {}).platforms;
    if (source === "official-site" && p.platformFeatured) return PLATFORM_FROM["official-featured"];
    return PLATFORM_FROM[source] || PLATFORM_FROM.roster;
  }

  var COMPARE_ROWS = [
    ["party", "Party"],
    ["held", "Public offices held"],
    ["money", "Campaign money"],
    ["platform", "Platform"],
    ["site", "Campaign site"],
  ];

  /* A table side by side where there is room; on a phone a card per
   * person, the same cells in the same order (wave 2d review: a five-way
   * race showed 1.3 columns per screen, rows tall with blank cells, the
   * two nominees behind two write-ins). CSS shows one of the two. */
  function compareTable(race, people, attr, self) {
    var shown = ballotPeople(race, people);
    var cells = shown.map(function (p) {
      return COMPARE_ROWS.map(function (row) { return compareCell(p, row[0]); });
    });
    return '<div class="compare-scroll"><table class="compare-table"><thead><tr>' +
      '<th scope="col"><span class="sr-only">Compared</span></th>' +
      shown.map(function (p) {
        return '<th scope="col">' + personButton(p, attr, self) + "</th>";
      }).join("") + "</tr></thead><tbody>" +
      COMPARE_ROWS.map(function (row, j) {
        return '<tr><th scope="row">' + KYC.escapeHtml(row[1]) + "</th>" +
          shown.map(function (p, i) { return "<td>" + cells[i][j] + "</td>"; }).join("") +
          "</tr>";
      }).join("") + "</tbody></table></div>" +
      '<ul class="compare-cards">' + shown.map(function (p, i) {
        return '<li class="compare-card"><p class="compare-card-name">' + personButton(p, attr, self) +
          '</p><dl class="compare-card-rows">' + COMPARE_ROWS.map(function (row, j) {
            return "<dt>" + KYC.escapeHtml(row[1]) + "</dt><dd>" + cells[i][j] + "</dd>";
          }).join("") + "</dl></li>";
      }).join("") + "</ul>" +
      '<p class="race-note">Offices: only those two sources agree on. Platform: each says ' +
      "where it came from. A sitting member’s is the list of issues their official website " +
      "gives, a challenger’s the headings of their campaign’s site: not the same kind of page, " +
      "and a member’s campaign site is not read for it. No net worth: a disclosure reports " +
      "assets in bands, not a figure.</p>";
  }

  function compareBlock(race, people, opts) {
    opts = opts || {};
    if (ballotPeople(race, people).length < 2) return "";
    // Always drawn when opened: a table per race is markup no one asked for.
    return fold("race-compare", "Compare the ballot", { lazy: true },
      (opts.scope || "race") + ":compare:" + race.id, race.state,
      function () { return compareTable(race, people, opts.attr, opts.self); });
  }

  // One listener for every page that draws a race: a details element's
  // toggle does not bubble, so it is caught on the way down.
  if (global.document && global.document.addEventListener) {
    global.document.addEventListener("toggle", function (event) {
      var t = event.target;
      if (t && t.matches && t.matches("details[data-fold]") && t.open) fillFold(t);
      // A seat's strip that failed to load is asked for again on opening.
      if (t && t.open && t.matches && t.matches("details.race-last")) fillStrips(t, true);
    }, true);
    // A race's "Copy link": its share page (rule 96), delegated (rule 13).
    global.document.addEventListener("click", function (event) {
      var button = event.target && event.target.closest && event.target.closest("[data-share-race]");
      if (!button) return;
      var id = button.getAttribute("data-share-race");
      var race = KYC.races().filter(function (r) { return r.id === id; })[0];
      KYC.shareLink(button, KYC.shareUrl("race", id), race ? race.label : "");
    });
  }

  /* ---------------------------------------------------------- last time */

  /* The seat's last election before 2026's (kyc/seat_history.py): who
   * won, with what share and margin, from the Clerk of the House's official
   * statistics, checked against a second compilation. A district redrawn
   * for 2026 says so and shows no 2024 figure (rule 90). A seat filled
   * since by a special election says its figure is the last *regular*
   * election's and who took the seat after it: "the last election to this
   * district" over Gerald Connolly's 2024 result sat beside the member who
   * won VA-11's 2025 special. From the day after Election Day the fold is
   * "Before 2026", not "Last time", which would then be 2026's own (rule
   * 63). *now* is for tests. */
  function pct(v) {
    return (Math.round(v * 10) / 10).toFixed(1) + "%";
  }

  function lastTimeLabel(last, now) {
    var past = KYC.electionStatus(undefined, now).phase === "post-election";
    var special = last.seatedSince && last.seatedSince.how !== "appointment";
    if (special) return past ? "Before 2026, the last regular election" : "Last regular election";
    return past ? "Before 2026" : "Last time";
  }

  function lastTimeSummary(race, last, now) {
    var label = lastTimeLabel(last, now);
    if (last.redrawn) return label + ": not shown (district redrawn for 2026)";
    if (last.withheld) return label + ": not shown";
    var won = last.candidates[0];
    label += " (" + last.year + "): ";
    if (last.kind === "unopposed") return label + won.name + ", unopposed";
    if (!last.candidates[1]) return label + won.name + " won";
    // A ranked-choice count's first choices are not its result: Nick
    // Begich "won by 2.0 points" was his lead in first choices.
    return label + won.name + (last.rankedChoice === "first-choices"
      ? " led first choices by " : " won by ") + last.margin.toFixed(1) + " points";
  }

  /* Who took the seat after the counted election, in words that stay true
   * on any day: "took the seat on", never "holds". */
  function seatedSinceWords(last) {
    var s = last.seatedSince;
    if (!s) return "";
    return " " + s.name + " took the seat on " + KYC.dateWords(s.since) +
      (s.how === "appointment" ? ", by appointment."
        : ", after a special election whose result this site does not show.");
  }

  function lastTimeBody(race, last) {
    var where = race.chamber === "Senate" ? "this seat" : "this district";
    if (last.redrawn) {
      var plan = (KYC.meta().districtMaps || {})[race.state];
      var link = plan ? ' <a href="' + KYC.escapeAttr(KYC.siteRoot() + plan.page + "#/?d=" +
        (race.district || 0)) + '">See where its area came from &rsaquo;</a>' : "";
      // Said of every redrawn district alike: many of Florida's and North
      // Carolina's new districts are nearly the old ones, so "fought by
      // other voters" was not true of them. And true beside the strip,
      // which gives that result as the old map's district of this number
      // (PR #187 review): "does not carry over" was false there.
      return '<p class="race-note">' + KYC.escapeHtml(KYC.stateName(race.state)) +
        " redrew its House districts for 2026. The " + last.year + " result was counted on " +
        "the old lines, so this site does not give it as this district’s own." + link + "</p>";
    }
    if (last.withheld) {
      return '<p class="race-note">The ' + last.year + " result is not shown: " +
        (last.withheld === "disagree"
          ? "the Clerk of the House’s statistics and the compilation this site checks them " +
            "against disagree about it."
          : "the compilation this site checks the Clerk of the House’s statistics against " +
            "does not confirm it.") + "</p>";
    }
    var day = KYC.dateWords(last.date);
    var lead;
    if (last.kind === "runoff") {
      lead = "Decided in the runoff on " + day + ", between the two the November vote left.";
    } else if (last.kind === "rcv-final") {
      lead = "The final round of the ranked-choice count, " + day + ".";
    } else if (last.kind === "unopposed") {
      lead = "Election of " + day + ".";
    } else {
      lead = "Election of " + day + (race.chamber === "Senate" && last.term === "unexpired"
        ? ", a special election for the rest of the term" : "") + ".";
    }
    var rows;
    if (last.kind === "unopposed") {
      rows = '<p class="race-note">' + KYC.escapeHtml(last.candidates[0].name + " (" +
        last.candidates[0].party + ") was unopposed. " + (last.note || "")) + "</p>";
    } else {
      // First choices are a lead (rule 90): the top row is "Won" only beside
      // more than half of every vote counted, a first-round win. Nick Begich
      // led Alaska's 2024 first choices with 48.4% and was badged "Won".
      var outright = last.rankedChoice !== "first-choices" ||
        2 * last.candidates[0].votes > last.total;
      var topBadge = ' <span class="badge badge-neutral">' + (outright ? "Won" : "Led first choices") +
        "</span>";
      rows = '<table class="last-table"><tbody>' + last.candidates.map(function (c, i) {
        return "<tr><th scope=\"row\">" + KYC.escapeHtml(c.name) + ' <span class="faint">' +
          KYC.escapeHtml(c.party) + "</span>" + (i === 0 ? topBadge : "") +
          "</th><td>" + pct(c.share) + "</td><td class=\"faint\">" +
          c.votes.toLocaleString("en-US") + " votes</td></tr>";
      }).join("") + (last.others ? '<tr><th scope="row">Everyone else</th><td>' +
        pct(last.othersShare) + '</td><td class="faint">' + last.others.toLocaleString("en-US") +
        " votes</td></tr>" : "") + "</tbody></table>" +
        '<p class="race-note">' + (last.candidates[1]
          ? "Margin: " + last.margin.toFixed(1) + " points. "
          : "No other candidate was named on the ballot. ") +
        "Shares are of the " + last.total.toLocaleString("en-US") +
        " votes cast for a candidate; blank and spoiled ballots are not counted." +
        (last.rankedChoice === "first-choices" ? " " + KYC.stateName(race.state) +
          " counts ranked choices: these are first choices, as the Clerk lists them." : "") +
        "</p>";
    }
    // The sources, once for the page (kycBuildMeta.lastElectionSources).
    var sources = KYC.meta().lastElectionSources || {};
    var source = sources[String(last.year)] || {};
    var by = last.checkedBy === "mit" ? sources.mit
      : last.checkedBy ? { title: "Wikipedia’s “" + last.checkedBy + "”",
                           url: "https://en.wikipedia.org/wiki/" +
                             encodeURIComponent(last.checkedBy.replace(/ /g, "_")) }
      : null;
    var checked = by && by.url
      ? " The winner and runner-up checked against " + '<a href="' +
        KYC.escapeAttr(by.url) + '" target="_blank" rel="noopener noreferrer">' +
        KYC.escapeHtml(by.title) + "</a>."
      : "";
    var special = last.seatedSince && last.seatedSince.how !== "appointment";
    return '<p class="race-note">' + KYC.escapeHtml(lead) + " " +
      KYC.escapeHtml("The last " + (special ? "regular " : "") + "election to " + where +
        " before the 2026 election." + seatedSinceWords(last)) + "</p>" + rows +
      '<p class="race-note race-results">Counts: <a href="' + KYC.escapeAttr(source.url || "") +
      '" target="_blank" rel="noopener noreferrer">' + KYC.escapeHtml(source.title || "") +
      "</a>, compiled from each state’s certified results." + checked + "</p>";
  }

  /* ------------------------------------------------- the seat's strip */

  /* The seat's elections from 2018 to 2024 (VISUALS-33,
   * kyc/seat_history.py seat_strip), in the seat fold under its last
   * election: who won each, by what margin, and who served the term it
   * chose, from the Clerk's statistics checked as the last election is and
   * congress-legislators' terms by bioguide id. A House district's years
   * are grouped by the lines they were fought on, and a group on other
   * lines than this race's says so and gives the number the district had
   * on that map: a result on other lines is never set beside this
   * district as its own (rule 90). Bars are neutral ink, the party only a
   * chip (rule 88); everything is page text and boxes (rule 46). The strip
   * is the state's file's, not the index's (emit.RACE_INDEX_LEAVES_OUT),
   * so the fold waits for it (rule 94). *now* is for tests. */
  function stripChip(party) {
    var abbr = KYC.partyAbbr({ party: party });
    return abbr ? ' <span class="party-chip ' + KYC.partyClass({ party: party }) + '">' +
      KYC.escapeHtml(abbr) + "</span>" : "";
  }

  function stripWhat(result) {
    var won = result.candidates[0];
    var name = KYC.escapeHtml(won.name) + stripChip(won.party);
    var pts = result.margin != null ? result.margin.toFixed(1) + " points" : "";
    if (result.kind === "unopposed") return name + ", unopposed";
    if (!result.candidates[1]) return name + ", the only candidate named";
    // More than half of every vote counted for a candidate is a first-round
    // win (Chellie Pingree's each year); anything less is a lead.
    if (result.rankedChoice === "first-choices") {
      return result.firstChoiceMajority
        ? name + " won a majority of first choices, " + pct(won.share)
        : name + " led first choices by " + pts;
    }
    if (result.kind === "runoff") return name + " won the runoff by " + pts + roundWhose(result);
    if (result.kind === "rcv-final") return name + " won the final round by " + pts + roundWhose(result);
    return name + " won by " + pts;
  }

  /* Whose word a round is that the Clerk prints without naming it. The
   * jurisdiction's own official results, named and linked, through an
   * evidenced overrides.SEAT_HISTORY_ROUNDS entry (roundFrom "official":
   * Guam's November 17, 2020 runoff, Maine's certified 2018 tabulation of
   * its 2nd district); else the second compilation's reading
   * (seat_history.final_round_check, "second-compilation"). A round the
   * Clerk footnotes itself says nothing more. */
  function roundWhose(result) {
    var runoff = result.kind === "runoff";
    var src = result.roundSource;
    if (result.roundFrom === "official" && src && src.title) {
      var title = src.url
        ? '<a href="' + KYC.escapeAttr(src.url) + '" target="_blank" rel="noopener noreferrer">' +
          KYC.escapeHtml(src.title) + "</a>"
        : KYC.escapeHtml(src.title);
      return '<span class="strip-held"> The Clerk prints these counts without naming the ' +
        (runoff ? "runoff" : "round") + "; " + title + " gives them as the " +
        (runoff ? "runoff" : "final round") + "&rsquo;s.</span>";
    }
    if (result.roundFrom === "second-compilation" && !runoff) {
      return '<span class="strip-held"> The Clerk prints these counts without naming the ' +
        "round; Wikipedia&rsquo;s page gives them as the final round&rsquo;s.</span>";
    }
    return "";
  }

  /* An "until" is said only once it has come, on the reader's day: a date
   * still ahead is a term's scheduled end, not a day someone left. An
   * appointee whose term congress-legislators ends on the special
   * election's day is serving until its winner takes the seat
   * (untilSeated, seat_history._scheduled_end): Ashley Moody "until Nov.
   * 3, 2026" read as past on November 1, and false after it (PR #187
   * review). */
  function stripHolders(cell, now) {
    var holders = cell.holders || [];
    if (!holders.length) {
      return cell.result ? '<span class="strip-held">congress-legislators lists no one ' +
        "serving this seat in the term it chose</span>" : "";
    }
    if (holders.every(function (h) { return h.winner; })) return "";
    var today = KYC.localDay(now || new Date());
    return '<span class="strip-held">Served: ' + holders.map(function (h) {
      var dates = [];
      if (h.from) dates.push("from " + KYC.dateWords(h.from));
      if (h.until && h.until <= today) dates.push("until " + KYC.dateWords(h.until));
      // An appointee who has left since the special's winner was seated:
      // the day they left, as the row above and the dialog give it (rule 12),
      // never "until the winner takes the seat" once one has.
      var left = h.untilSeated && h.id && KYC.byId(h.id) && KYC.byId(h.id).formerMember;
      if (h.how === "appointment") {
        dates.push(h.elected ? "appointed, then elected " + KYC.dateWords(h.elected)
          : left && left.left <= today ? "appointed; served until " + KYC.dateWords(left.left)
          : h.untilSeated ? "appointed until the special election’s winner takes the seat"
          : "appointed");
      } else if (h.elected) {
        dates.push("elected " + KYC.dateWords(h.elected));
      }
      return KYC.escapeHtml(h.name) + stripChip(h.party) +
        (dates.length ? " " + KYC.escapeHtml("(" + dates.join(", ") + ")") : "");
    }).join("; ") + "</span>";
  }

  function stripCell(race, cell, scale, now) {
    var head = '<span class="strip-year">' + cell.year +
      (race.chamber === "Senate" && cell.result && cell.result.term === "unexpired"
        ? " special" : "") + "</span>";
    var body;
    if (cell.result) {
      var r = cell.result;
      var bar = r.margin != null && r.candidates[1]
        ? '<span class="strip-track" aria-hidden="true"><span class="strip-fill" style="width:' +
          Math.max(2, Math.min(100, Math.round(100 * r.margin / scale))) + '%"></span></span>'
        : "";
      body = '<span class="strip-who">' + stripWhat(r) + "</span>" + bar;
    } else if (cell.withheld) {
      // An unopposed name the Clerk printed with no count (Oklahoma's 3rd,
      // 2024) has no count to be unconfirmed.
      body = '<span class="strip-none">Not shown: ' + (cell.withheld === "disagree"
        ? "the Clerk&rsquo;s count and the compilation it is checked against disagree"
        : cell.withheldUnopposed
          ? "the Clerk lists one candidate, unopposed and with no count, and no second " +
            "compilation confirms it"
          : "no second compilation confirms the Clerk&rsquo;s count") + "</span>";
    } else if (cell.none === "no-election") {
      body = '<span class="strip-none">No election to this seat that year: its term is four years</span>';
    } else if (cell.none === "no-district") {
      body = '<span class="strip-none">No district numbered ' + (race.district || 0) +
        " on that map</span>";
    } else {
      body = '<span class="strip-none">The Clerk&rsquo;s statistics list no result for this ' +
        "district</span>";
    }
    return '<li class="strip-cell">' + head + body + stripHolders(cell, now) + "</li>";
  }

  function stripYears(era) {
    return era.from === era.to ? "the " + era.from + " election"
      : "the elections of " + era.from + " to " + era.to;
  }

  function stripChange(race, change) {
    var plan = (KYC.meta().districtMaps || {})[race.state];
    var by = change.drawnBy ? ", drawn by " + KYC.escapeHtml(change.drawnBy) : "";
    if (change.kind === "census") {
      return "New lines from " + change.year + ": the map drawn after the 2020 census.";
    }
    // A compiled list cited until the map's own record is read (Alabama's
    // court-drawn map for 2024: districts.REDRAWN_BEFORE): the link is
    // named as the list, never as the map (rule 50).
    if (change.lead) {
      return "New lines from " + change.year + by + ". Source: " + (change.url
        ? '<a href="' + KYC.escapeAttr(change.url) + '" target="_blank" rel="noopener noreferrer">' +
          KYC.escapeHtml(change.title) + "</a>" : KYC.escapeHtml(change.title)) +
        "; this site has not read the map’s own record.";
    }
    var title = change.url
      ? '<a href="' + KYC.escapeAttr(change.url) + '" target="_blank" rel="noopener noreferrer">' +
        KYC.escapeHtml(change.title) + "</a>"
      : KYC.escapeHtml(change.title);
    var link = change.kind === "redrawn" && plan ? ' <a href="' + KYC.escapeAttr(KYC.siteRoot() +
      plan.page + "#/?d=" + (race.district || 0)) + '">See where its area came from &rsaquo;</a>' : "";
    return (change.kind === "redrawn" ? "New lines for " : "New lines from ") + change.year +
      ": " + title + by + "." + link;
  }

  /* *again*: an earlier era on other lines has said what that means, so
   * this one names its district's number and no more (North Carolina's 1st
   * repeated the whole sentence four times on a phone). */
  function stripEraHead(race, strip, era, cells, now, again) {
    if (race.chamber === "Senate") return "";
    var past = KYC.electionStatus(undefined, now).phase === "post-election";
    var numbered = cells.some(function (c) { return c.district != null && !c.atLarge; });
    var atLarge = cells.some(function (c) { return c.atLarge; });
    if (era.same) {
      return '<p class="strip-era">' + KYC.escapeHtml((strip.eras.length > 1 ? "On " : "All on ") +
        "the lines this district " + (past ? "was" : "is") + " elected on in 2026 (" +
        stripYears(era) + ")") + "</p>";
    }
    if (again && numbered && !atLarge) {
      return '<p class="strip-era strip-other">' + KYC.escapeHtml("On other lines than this " +
        "race’s: " + stripYears(era) + ", the district numbered " + (race.district || 0) +
        " on that map.") + "</p>";
    }
    return '<p class="strip-era strip-other">' + KYC.escapeHtml("On other lines than this " +
      "race’s: " + stripYears(era) + "." + (numbered ? " The results are those of the " +
      "district numbered " + (race.district || 0) + " on that map, which is not the map this " +
      "race " + (past ? "was" : "is") + " fought on." : "") + (atLarge ? " " +
      KYC.stateName(race.state) + " elected one member at large then: the results are the " +
      "whole state’s." : "")) + "</p>";
  }

  function seatStrip(race, now) {
    var strip = race.seatHistory;
    if (!strip || !strip.cells || !strip.cells.length) return "";
    var scale = 20;
    strip.cells.forEach(function (c) {
      if (c.result && c.result.margin != null && c.result.margin > scale) scale = c.result.margin;
    });
    var breaks = {};
    (strip.breaks || []).forEach(function (b) { breaks[b.year] = b; });
    var parts = [];
    var said = false;
    strip.eras.forEach(function (era, i) {
      if (i > 0 && breaks[era.from]) {
        parts.push('<p class="strip-break">' + stripChange(race, breaks[era.from]) + "</p>");
      }
      var cells = strip.cells.filter(function (c) { return c.era === i; });
      if (!cells.length) return;
      parts.push(stripEraHead(race, strip, era, cells, now, said) + '<ol class="strip-cells">' +
        cells.map(function (c) { return stripCell(race, c, scale, now); }).join("") + "</ol>");
      said = said || (!era.same && cells.some(function (c) { return c.district != null && !c.atLarge; }));
    });
    if (breaks[2026]) parts.push('<p class="strip-break">' + stripChange(race, breaks[2026]) + "</p>");
    var sources = KYC.meta().lastElectionSources || {};
    var years = strip.cells.map(function (c) { return c.year; }).filter(function (y, i, all) {
      return all.indexOf(y) === i && sources[String(y)];
    });
    var counts = years.map(function (y) {
      return '<a href="' + KYC.escapeAttr(sources[String(y)].url) +
        '" target="_blank" rel="noopener noreferrer">' + y + "</a>";
    }).join(", ");
    // A number, never "this district": on other lines it was another one.
    var heading = race.chamber === "Senate" ? "lections to this seat since 2018"
      : "lections for " + KYC.escapeHtml(race.state + "-" + (race.district || "AL")) +
        " since 2018";
    // The strip stops at 2024. From the day after Election Day it is said
    // to be before the race its block has just decided, as the fold's own
    // line says: "Elections to this seat since 2018" under "Won by Kevin
    // Hern" read as though it reached him (rule 63).
    heading = (KYC.electionStatus(undefined, now).phase === "post-election"
      ? "Before 2026: e" : "E") + heading;
    return '<section class="seat-history"><h4 class="strip-title">' + heading + "</h4>" +
      parts.join("") +
      '<p class="race-note race-results">Counts: the Clerk of the House&rsquo;s statistics (' +
      counts + "), each shown where a second compilation (" +
      (race.chamber === "Senate" ? "MIT&rsquo;s Senate returns, else " : "") +
      "Wikipedia&rsquo;s page for that election) names the same winner and runner-up. Margins " +
      "are of the votes cast for a candidate. Who served: congress-legislators&rsquo; terms, " +
      "by member.</p></section>";
  }

  /* The strip is the state's file's (rule 94); the last election is the
   * index's. So the fold draws the last election at once, as it always
   * did, and a race the index holds gets a slot that loads the state's
   * file and draws the strip into it: waiting for the whole fold made the
   * 2024 result, which the index holds, wait on 84 KB, and vanish if the
   * file failed (PR #187 review). The slot speaks of the seat's elections,
   * never of campaigns' figures. */
  var stripWaiting = {};
  var stripTimer = null;

  function stripSlot(race, now) {
    if (race.seatHistory || !race.state || KYC.peopleFull(race.state)) return seatStrip(race, now);
    stripWaiting[race.id] = { race: race, now: now };
    if (!stripTimer && global.setTimeout) {
      // A fold drawn open on arrival is put in the page by its caller,
      // after this returns.
      stripTimer = global.setTimeout(function () {
        stripTimer = null;
        fillStrips(global.document);
      }, 0);
    }
    return '<div class="seat-history-wait" data-strip-race="' + KYC.escapeAttr(race.id) +
      '"><p class="race-note" role="status">Loading this seat’s elections since 2018&hellip;</p></div>';
  }

  /* Each strip slot in *root* not yet asked for: its state's file, then
   * the strip; a failure is said, and asked again (*again*) when its fold
   * is next opened. */
  function fillStrips(root, again) {
    if (!root || !root.querySelectorAll) return;
    var which = "[data-strip-race]:not([data-strip-asked])" +
      (again ? ", [data-strip-race][data-strip-failed]" : "");
    Array.prototype.forEach.call(root.querySelectorAll(which),
      function (slot) {
        var entry = stripWaiting[slot.getAttribute("data-strip-race")];
        if (!entry) return;
        slot.setAttribute("data-strip-asked", "");
        slot.removeAttribute("data-strip-failed");
        slot.innerHTML = '<p class="race-note" role="status">Loading this seat’s elections ' +
          "since 2018&hellip;</p>";
        KYC.loadPeople(entry.race.state).then(function (ok) {
          if (!slot.parentNode) return;
          if (ok) {
            var strip = seatStrip(entry.race, entry.now);
            var box = slot.ownerDocument.createElement("div");
            box.innerHTML = strip;
            if (box.firstChild) slot.parentNode.replaceChild(box.firstChild, slot);
            else slot.parentNode.removeChild(slot);
            return;
          }
          slot.setAttribute("data-strip-failed", "");
          slot.innerHTML = '<p class="race-note kyc-absent" role="status">' +
            KYC.escapeHtml(KYC.peopleProblem() || "This seat’s elections since 2018 did " +
              "not load. Close this and open it again to retry.") + "</p>";
        });
      });
  }

  function lastTimeBlock(race, opts) {
    opts = opts || {};
    var last = race && race.lastElection;
    if (!last) return "";
    return fold("race-last", lastTimeSummary(race, last, opts.now), opts,
      (opts.scope || "race") + ":last:" + race.id, null,
      function () { return lastTimeBody(race, last) + stripSlot(race, opts.now); });
  }

  KYC.cards = {
    moneyBlock: moneyBlock,
    compareBlock: compareBlock,
    fillFold: fillFold,
    lastTimeBlock: lastTimeBlock,
    outsideLine: outsideLine,
    outsideOtherLine: outsideOtherLine,
    outsideDetail: outsideDetail,
    outsideNote: OUTSIDE_NOTE,
    unprofiledNames: unprofiledNames,
    unprofiledNote: unprofiledNote,
    orderNote: orderNote,
    offBallot: offBallot,
    raceBadge: raceBadge,
    statusBadge: statusBadge,
    card: card,
    contactOf: contactOf,
    raceBadges: raceBadges,
    raceFilters: RACE_FILTERS,
    raceFilterWords: raceFilterWords,
    raceFilterCounts: raceFilterCounts,
    raceBadgeItems: raceBadgeItems,
    headBadgeHtml: headBadgeHtml,
    sharedBadges: sharedBadges,
    holderWords: holderWords,
    rowPeople: rowPeople,
    raceRow: raceRow,
    raceSection: raceSection,
    racePeople: racePeople,
    heldByLine: heldByLine,
    outsideLead: outsideLead,
    holderLine: holderLine,
    fillOut: fillOut,
    legend: legend,
  };
})(window);
