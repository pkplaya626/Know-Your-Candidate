/* Know Your Candidate - who runs each state: its governor, and which party
 * holds each chamber of its legislature.
 *
 * Everything comes from window.kycStateGov, built by kyc/stategov.py: the
 * governor from the National Governors Association's roster, the lieutenant
 * governor and secretary of state from their associations' own rosters
 * (NLGA, NASS), the seats from the legislators Open States lists, checked
 * against NCSL's own count. One module draws it for the map's state views
 * and for every state page, so the two can never disagree (rule 12).
 *
 * A party "holds" a chamber when it has more than half of all its seats. A
 * seat with nobody listed counts for no one and is never called vacant.
 */
(function (global) {
  "use strict";

  var KYC = global.KYC;
  /* Read when asked, not when this module loads: the grid loads
   * data/stategov.js only when its governors are first shown (rule 94's
   * on-demand pattern, KYC.loadData), after this module has started. */
  var EMPTY = { states: {}, sources: {} };
  function gd() { return global.kycStateGov || EMPTY; }
  var PARTY = { D: "Democratic", R: "Republican" };

  function state(code) {
    return gd().states[code] || null;
  }

  var FILL = {
    R: "var(--party-r)",
    D: "var(--party-d)",
    I: "var(--party-i-fill)",
    split: "var(--split)",
    /* A grey of its own (kyc.css): the faint mix it was sat 1.9 apart from
     * the vacant grey to every reader in the light theme. */
    nonpartisan: "var(--nonpartisan-fill)",
    /* An office that does not exist is the faintest grey; a vacancy is the
     * House view's vacant grey; sources that disagree are drawn in the text
     * colour itself, the strongest contrast any theme has, so the three
     * cannot be confused (the muted and faint greys were 1.27:1 in the
     * light theme). */
    disputed: "var(--text)",
    vacant: "var(--vacant-fill)",
    none: "var(--none-fill)",
    /* A result not yet shown (rule 107): rule 104's grid of its own, never
     * a party's colour, hatched by KYC.svgFill. */
    pending: "var(--pending-fill)",
  };
  /* An office the state does not have is drawn like a nonpartisan body: in
   * neither party's colour, and apart from "not covered". */
  FILL.absent = FILL.nonpartisan;

  /* The statewide offices other than governor, as the data keys them. */
  var OFFICES = {
    lt: { title: "Lieutenant governor", word: "lieutenant governor" },
    ag: { title: "Attorney general", word: "attorney general" },
    sos: { title: "Secretary of state", word: "secretary of state" },
  };

  var LEGENDS = {
    governor: [
      [FILL.R, "Republican governor"],
      [FILL.D, "Democratic governor"],
      [FILL.I, "Another party"],
    ],
    lt: [
      [FILL.R, "Republican"],
      [FILL.D, "Democratic"],
      [FILL.absent, "No lieutenant governor"],
    ],
    sos: [
      [FILL.R, "Republican"],
      [FILL.D, "Democratic"],
      [FILL.absent, "No secretary of state"],
    ],
    ag: [
      [FILL.R, "Republican"],
      [FILL.D, "Democratic"],
    ],
    legislature: [
      [FILL.R, "Republican majority in both chambers"],
      [FILL.D, "Democratic majority in both chambers"],
      [FILL.split, "Split, tied or run by a coalition"],
      [FILL.nonpartisan, "Nonpartisan"],
    ],
    trifecta: [
      [FILL.R, "Republican trifecta"],
      [FILL.D, "Democratic trifecta"],
      [FILL.split, "Divided government"],
      [FILL.nonpartisan, "Nonpartisan legislature"],
    ],
    governor2026: [
      // The year is part of the date: these pages are read long after it.
      // The colour is the sitting governor's party, who may not be running:
      // the legend says whose party it is, not who is on the ballot.
      [FILL.R, "Governor's election Nov 3, 2026 (current governor: Republican)"],
      [FILL.D, "Governor's election Nov 3, 2026 (current governor: Democratic)"],
      [FILL.none, "No governor's election in 2026"],
      // D.C. elects a mayor, not a governor: never the grey above, which
      // would say it holds no election at all.
      [FILL.nonpartisan, "D.C.: a mayor, not a governor"],
    ],
  };

  var TITLES = {
    governor: "Governor",
    lt: "Lieutenant governor",
    ag: "Attorney general",
    sos: "Secretary of state",
    legislature: "State legislature",
    trifecta: "Governor and legislature",
    governor2026: "2026 governor's races",
  };

  /* ------------------------------------------------------ the 2026 ballot */

  /* Which of a state's offices and legislative seats are elected on
   * November 3, from kyc/ballot2026.py, where each value cites the state's
   * own constitution, statute or election pages; and, for each office on
   * that ballot, the candidates its election office lists
   * (kyc/statewide.py, rule 91). */
  var BALLOT_WORD = { governor: "governor", lt: "lieutenant governor",
    ag: "attorney general", sos: "secretary of state" };

  /* The District of Columbia's own record (stategov.build's `district`): it
   * elects a mayor, not a governor, so it has no entry among the states,
   * every one of which holds a governor; but its own law elects one of the
   * four offices, its attorney general, whose candidates the Board of
   * Elections lists (ballot2026.DISTRICT). */
  function district(code) {
    return (gd().district || {})[code] || null;
  }

  function ballot(code) {
    var s = state(code) || district(code);
    return s && s.ballot2026 && s.ballot2026.offices ? s.ballot2026 : null;
  }

  function seatsUp(c) {
    var name = c.name === "Legislature" ? "Legislature" : c.name;
    return c.up === c.seats ? "all " + c.seats + " " + name + " seats"
      : c.up + " of the " + c.seats + " " + name + " seats";
    // Regular elections: a special election for an unexpired term is not
    // counted, and the sentence that uses this says so.
  }

  function andList(list) {
    return list.length < 2 ? list.join("")
      : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
  }

  /** What the state's November 3 ballot elects among its governor,
   *  statewide officers and legislature, in words: "the governor,
   *  lieutenant governor and attorney general; all 56 Senate seats and all
   *  180 House of Representatives seats". "" when it elects none of them,
   *  null when the state is not covered. */
  function ballotList(code) {
    var b = ballot(code);
    if (!b) return null;
    var chambers = ["upper", "lower"].map(function (w) { return b.chambers[w]; })
      .filter(function (c) { return c && c.up; }).map(seatsUp);
    return [ballotOffices(code), andList(chambers)].filter(Boolean).join("; ");
  }

  /** The statewide offices alone, in the same words: "the governor,
   *  lieutenant governor and attorney general"; "" when none is elected,
   *  null when the state is not covered. A state page's "Statewide on the
   *  Nov 3, 2026 ballot" line names them (kyc-state.js). */
  function ballotOffices(code) {
    var b = ballot(code);
    if (!b) return null;
    var offices = ["governor", "lt", "ag", "sos"].filter(function (k) {
      return b.offices[k] && b.offices[k].up;
    }).map(function (k) { return BALLOT_WORD[k]; });
    return offices.length ? "the " + andList(offices) : "";
  }

  /** A mark beside an office or chamber: on the November 3 ballot or not,
   *  linked to the state's own record that says so. */
  function ballotMark(item, text, more) {
    if (!item) return "";
    return '<a class="gov-ballot-mark' + (item.up ? " up" : "") + '" href="' +
      KYC.escapeAttr(item.source) + '" target="_blank" rel="noopener noreferrer" title="' +
      KYC.escapeAttr((item.up && item.note ? upWords(item) : citeTerm(item.note || item.basis || "", item)) +
        (more || "")) + '">' + KYC.escapeHtml(text) + "</a>";
  }

  /** *text*'s term length with the provision that states it, where the
   *  mark's own link is a list that does not (ballot2026.TERMS, the item's
   *  termSource): "4-year term (S.D. Const. art. IV, s. 2)", "all (2-year
   *  terms; S.D. Const. art. III, s. 6)". One reading for an office's hover
   *  (upWords) and a chamber's (rule 12): South Dakota's and Vermont's
   *  chambers hovered "all (2-year terms)" beside a candidate list that
   *  names no term, while their offices named the constitution. */
  function citeTerm(text, item) {
    if (!(item && item.termSource && item.termSource.cite)) return text;
    return String(text).replace(/\b\d+-year(?:\s+[a-z]+)?\s+terms?\b\)?/g, function (words) {
      return withTermCite(words, item);
    });
  }

  /** *words* that state *item*'s term, with the provision that states it
   *  (its termSource's cite) at their end: inside the parenthesis they
   *  close with ("all (2-year terms)" -> "all (2-year terms; S.D. Const.
   *  art. III, s. 6)", "4 years (if elected)" -> "4 years (if elected;
   *  S.D. Const. art. IV, s. 2)"), else in one of its own ("4-year term
   *  (S.D. Const. art. IV, s. 2)"); unchanged where the item cites none.
   *  The one form a term's provision takes (rule 12): the ballot marks'
   *  hovers (citeTerm), the governor overlay's "Term" (kyc-governor.js
   *  shareWords) and, word for word, the governor share pages'
   *  (kyc/ballot2026.py with_term_cite). The overlay said "Term 4 years"
   *  with no provision beside a mark that named the constitution. */
  function withTermCite(words, item) {
    var cite = item && item.termSource && item.termSource.cite;
    words = String(words);
    if (!cite) return words;
    return /\)$/.test(words) ? words.slice(0, -1) + "; " + cite + ")" : words + " (" + cite + ")";
  }

  /* An office on the ballot's hover: the term's length its note opens
   * with, and from the day after the election that it was on that ballot.
   * The rest of a note is the researchers' shorthand ("last elected 2022",
   * "on 2026 sample ballot", "'Governor/Lt. Governor' one row"), which
   * stood under the mark on some 66 offices and from November 4 said
   * "last elected 2022" beside "This office was on the Nov 3, 2026 ballot".
   * Never "elected": the mark is the office's, who was elected is the
   * race's result, said under the race as far as this site has checked it
   * (rule 107), and a runoff decides some (Guam's and the Virgin Islands'
   * November 17, Georgia's December 1), so "Last elected Nov 3, 2026" was
   * an outcome the mark does not read (the review of PR #227). */
  function upWords(item) {
    var years = termYears(item);
    var parts = [];
    if (after()) parts.push("On the Nov 3, 2026 ballot");
    // The provision that says the term, where the mark's own link is a list
    // that does not (ballot2026.TERMS: South Dakota's candidate list).
    if (years) parts.push(citeTerm(years + "-year term", item));
    return parts.join("; ");
  }

  /** The term's length in years that an office on the ballot's note opens
   *  with ("4-year term; ..." -> "4"), else "". One parse for the hover
   *  above and the governor overlay's "Term" (kyc-governor.js termOf). */
  function termYears(item) {
    var m = item && /^(\d+)-year term(?=[;,.]|$)/.exec(String(item.note || ""));
    return m ? m[1] : "";
  }

  function ballotItem(code, key) {
    var b = ballot(code);
    return (b && b.offices[key]) || null;
  }

  /* The mark is the office's, never the holder's: "On the Nov 3, 2026
   * ballot" printed under Brian Kemp, Gavin Newsom and Tim Walz read as a
   * fact about each of them, and none of them is on it (audit 2026-10-17,
   * STATEGOV-01). So it says "This office", and it sits on the office's own
   * label line, above whoever holds it (rule 79). */
  function after() {
    return KYC.electionStatus(2026).phase === "post-election";
  }

  /** "<Place> does not elect its governor in 2026.", in the past tense from
   *  the day after Election Day, as the state page's lead says it: the map's
   *  panel and the overlay said "does not elect" beside "did not elect"
   *  (the review of PR #229). One sentence for both (rule 12). */
  function noGovernorRace(code) {
    return KYC.placeStart(code) + (after() ? " did not elect" : " does not elect") +
      " its governor in 2026.";
  }

  /** When an office or chamber not on this ballot is next elected, linked
   *  to the record that gives the year (ballot2026.NEXT): never worked out
   *  here from a term length. "" when the table has no year for it. */
  function nextMark(item) {
    if (!item || !item.next) return "";
    // A month other than November is Louisiana's October first round, which
    // a runoff may follow: "Next election", not "Next elected".
    return ' <a class="gov-next" href="' + KYC.escapeAttr(item.next.source) +
      '" target="_blank" rel="noopener noreferrer">' +
      (item.next.month ? "Next election: " + KYC.escapeHtml(item.next.month) : "Next elected: November") +
      " " + KYC.escapeHtml(String(item.next.year)) + "</a>";
  }

  function officeMark(code, key) {
    var b = ballot(code);
    var item = b && b.offices[key];
    if (!item) return "";
    if (item.up) {
      return ballotMark(item, "This office " + (after() ? "was" : "is") + " on the Nov 3, 2026 ballot");
    }
    var elected = item.selection === "elected" || item.selection === "elected-jointly-with-governor";
    return ballotMark(item, elected ? "Not elected in 2026"
      : item.selection === "appointed" ? "Appointed, not elected"
      : item.selection === "chosen-by-legislature" ? "Chosen by the legislature, not elected"
      : "No such office") + (elected ? nextMark(item) : "");
  }

  /** Whether the holder of an office on the ballot is on it
   *  (stategov.holder_line): "Open seat" where a cited source - the
   *  election office's list of candidates, or the constitution's term
   *  limit with the list beside it - says they are not, the list's word
   *  where it names them ("on the certified list", never "running for
   *  re-election"), and, for any other office on the ballot, that this was
   *  not checked. One office silent beside another that said "Open seat"
   *  read as "the holder is running" (PR #94 review, rule 19). Said only
   *  until the election: after it, the office has a winner.
   *
   *  *opts.role*: the line stands where no holder block is above it (the
   *  Your ballot page), so it says who the holder is - "the holder, Katie
   *  Hobbs, is among the candidates" - or one candidate stood above the
   *  list, singled out for no stated reason (PR #115 review). */
  function openSeat(code, key, opts) {
    var b = ballot(code);
    var item = b && b.offices[key];
    var status = item && item.up && item.holderStatus;
    if (!status || after()) return "";
    var text = status.text;
    var at = status.holder ? text.indexOf(status.holder) : -1;
    var opens = status.why === "listed" || status.why === "unchecked";
    if (opts && opts.role && at !== -1) {
      // A sentence's first word in capitals; after "Open seat:", not.
      var the = at === 0 && opens ? "The holder, " : "the holder, ";
      text = text.slice(0, at) + the + status.holder + "," + text.slice(at + status.holder.length);
    }
    if (status.why === "unchecked") {
      return '<p class="gov-holder-status gov-holder-unchecked">' + KYC.escapeHtml(text) +
        ".</p>";
    }
    return '<p class="gov-holder-status' + (status.why === "listed" ? "" : " gov-open-seat") + '">' +
      (status.why === "listed" ? "" : "Open seat: ") + KYC.escapeHtml(text) + " (" +
      link(status.source, status.cite) + ")" +
      (status.then ? " and " + KYC.escapeHtml(status.then.text) + " (" +
        link(status.then.source, status.then.cite) + ")" : "") + ".</p>";
  }

  /* ------------------------------------------------ the new term begun */

  /** The record of the day the term the November 3, 2026 election chose
   *  for *key* begins (kyc/terms_begin.py, read from the state's own law),
   *  once it has begun on the reader's own day (rule 84: `from`, the first
   *  day it has certainly begun), else null: before that day, and for an
   *  office no provision was read for (a gap, never a guess). *now*, a
   *  Date, for tests. */
  function termBegun(code, key, now) {
    var b = ballot(code);
    var item = b && b.offices[key];
    var term = item && item.up && item.termBegins;
    if (!term || KYC.localDay(now || new Date()) < term.from) return null;
    return term;
  }

  /** "began on Jan. 4, 2027, counted from “...”": the law's day in words,
   *  said to be counted where the law gives a rule, not a date (rule 84).
   *  kyc/terms_begin.py began_words, word for word. */
  function beganWords(term) {
    return (term.kind === "by" ? "began no later than " : "began on ") + KYC.dateWords(term.day) +
      (term.counted ? ", counted from “" + term.words + "”" : "");
  }

  // The office in a sentence (kyc/ballot2026.py TITLES, lower case).
  var TERM_WORDS = { governor: "governor", lt: "lieutenant governor", ag: "attorney general",
                     sos: "secretary of state" };

  var LEAVING_WORDS = { "not-listed": "who was not among the candidates for this office",
                        "term-limit": "who was term-limited" };

  /** The sentence that stands in place of a holder's "In office since" once
   *  the term the 2026 election chose has begun and the roster this site
   *  reads still names a holder who was not on the ballot for it (the
   *  pipeline's `outgoing`): what the roster says and when it was read,
   *  and the law's day (rule 19). "" otherwise. One implementation for the
   *  governor's card, the overlay, the share page (kyc/terms_begin.py
   *  past_term_text, word for word) and the officers' rows (rule 12). */
  function pastTermText(code, key, now) {
    var b = ballot(code);
    var item = b && b.offices[key];
    var term = termBegun(code, key, now);
    var gone = item && item.outgoing;
    if (!term || !gone) return "";
    // "The term the 2026 election chose": a territory's organic act holds a
    // runoff where no ticket has a majority, and this site reads no result.
    // "Still" only of a read on or after the day the term had certainly
    // begun (`from`: after a noon start or a day to qualify by).
    return "The term the 2026 election chose for the " + TERM_WORDS[key] + " " +
      beganWords(term) + " (" + term.cite + "). " + gone.roster + ", read " +
      KYC.dateWords(gone.read) + ", " + (gone.read >= term.from ? "still lists " : "lists ") +
      gone.holder + ", " + LEAVING_WORDS[gone.why] + ".";
  }

  /** The same finding in a clause, for a list that names each state's
   *  holder in a line (the search's every-state answer): "the National
   *  Governors Association’s roster, read Jan. 8, 2027, still lists them,
   *  though the term the 2026 election chose began on Jan. 1, 2027"; "" where
   *  pastTermText says nothing (the review of PR #230: that list kept naming
   *  the roster's holder plainly). */
  function pastTermBrief(code, key, now) {
    if (!pastTermText(code, key, now)) return "";
    var term = termBegun(code, key, now);
    var gone = ballot(code).offices[key].outgoing;
    return gone.roster.charAt(0).toLowerCase() + gone.roster.slice(1) + ", read " +
      KYC.dateWords(gone.read) + ", " + (gone.read >= term.from ? "still lists" : "lists") +
      " them, though the term the 2026 election chose " +
      (term.kind === "by" ? "began no later than " : "began on ") + KYC.dateWords(term.day);
  }

  /** The same sentence as a paragraph, the law cited and linked. */
  function pastTermNote(code, key, now) {
    var text = pastTermText(code, key, now);
    if (!text) return "";
    var term = termBegun(code, key, now);
    var cite = "(" + term.cite + ")";
    var at = text.indexOf(cite);
    return '<p class="gov-past-term">' + KYC.escapeHtml(text.slice(0, at)) + "(" +
      link(term.source, term.cite) + ")" + KYC.escapeHtml(text.slice(at + cite.length)) + "</p>";
  }

  /** An office no one has held before that is on the November ballot
   *  (Arizona's lieutenant governor, Proposition 131 of 2022): before its
   *  first term begins on the reader's day, "No one holds this office yet"
   *  and who succeeds the governor until then; after it, that the term has
   *  begun and the roster, read on its day, lists no one yet - never "no
   *  one holds this office" of an office already filled (the January
   *  sweep). One implementation for the officers' row, the map's panel and
   *  the search's answers (rule 12): `{begun, text, successor}`, plain
   *  text; *item* the office's ballot record, *off* the officer's. */
  function newOfficeWords(code, key, item, off, now) {
    var term = termBegun(code, key, now);
    if (term) {
      var nlga = ((global.kycStateGov || {}).sources || {}).nlga || [];
      return { begun: true, successor: "",
        text: "The term of " + KYC.possessive(KYC.placeWords(code), "’") + " first " + TERM_WORDS[key] +
          ", elected on Nov. 3, 2026, " + beganWords(term) + " (" + term.cite + "). The " +
          "National Lieutenant Governors Association’s roster" +
          (nlga[2] ? ", read " + KYC.dateWords(nlga[2]) + "," : "") + " does not list one yet." };
    }
    return { begun: false,
      text: "No one holds this office yet" + (item && item.note ? ": " + item.note : "") + ".",
      successor: off && off.successor && off.successor.name
        ? "First in line to succeed the governor until then: " + off.successor.title + " " +
          off.successor.name : "" };
  }

  /* ------------------------------------------- the candidates on the ballot */

  /* One candidate as the pipeline writes them (statewide.for_page): the
   * name first name first and in ordinary capitals, with the list's own
   * form on hover (`printed`); the party in words, never the list's code;
   * a write-in's "party" that says only that it is a write-in dropped. A
   * candidate with a record of their own (Pennsylvania's lieutenant
   * governors) is linked to it. A photograph, where one reached the
   * candidate by a route tied to them (kyc/statewide_photos.py), sits
   * beside the name with whose it is under it (rule 87); in a list where
   * any candidate has one, the rest keep its column, an empty circle. */
  function candidateRow(person, key, pictured) {
    // A joint ticket: the governor's list names the running mate for
    // lieutenant governor, and the lieutenant governor's the governor.
    var mate = !person.runningMate ? ""
      : key === "lt" ? ", running with " + KYC.escapeHtml(person.runningMate) + " for governor"
      : ", with " + KYC.escapeHtml(person.runningMate) + " for lieutenant governor";
    var name = person.record ? link(person.record, person.name) : KYC.escapeHtml(person.name);
    // The smaller copy this site made of a heavy one, credited as the
    // original with the copy said (rule 101: KYC.photoAttrs, KYC.copyCredit).
    var credit = person.photo
      ? KYC.photoCreditHtml(KYC.copyCredit(person.photoCredit, person.photo, person.photoCopy)) : "";
    var photo = !pictured ? ""
      : person.photo && credit
        ? '<img class="gov-photo gov-candidate-photo" ' +
          KYC.photoAttrs(person.photo, person.photoCopy) +
          ' alt="" width="32" height="32" loading="lazy" decoding="async">'
        : NO_SMALL_PHOTO;
    return '<li class="gov-candidate' + (pictured ? " gov-pictured" : "") + '">' + photo +
      '<span class="gov-candidate-text"><span class="gov-candidate-name"' +
      (person.printed ? ' title="' + KYC.escapeAttr("The list prints: " + person.printed) + '"' : "") +
      ">" + name + "</span>" +
      (person.surnameOnly ? ' <span class="faint">(the list gives a surname only)</span>' : "") +
      (person.party ? ' <span class="gov-candidate-party">(' + KYC.escapeHtml(person.party) + ")</span>" : "") +
      mate +
      (person.ballotName ? '<span class="faint">; printed on the ballot as “' +
        KYC.escapeHtml(person.ballotName) + "”</span>" : "") +
      (photo && credit ? '<span class="gov-photo-credit"' + creditsAttr(person.photo) + ">" + credit + "</span>" : "") +
      "</span></li>";
  }

  /** Where the state's own returns are, after the election: this site does
   *  not read the results of the statewide offices but the governor's, so
   *  it names no winner of theirs (voting.RESULTS). The governor's list
   *  says the race's result as this site has checked it (resultLine, rule
   *  107). */
  function resultsLine(code, key) {
    if (key === "governor") return " " + resultLine(code);
    var voting = (KYC.meta && KYC.meta().voting) || {};
    var url = (voting[code] || {}).results;
    // "The election's", never "the state's": a territory is never a state (rule 75).
    return " This site does not read the election’s results and names no winner" +
      (url ? ": " + link(url, "the official results") : "") + ".";
  }

  /* ---------------------------------------- who was elected governor */

  /* Who was elected governor, as far as this site has checked it (rule 107,
   * phase 1b): the record kyc/stategov.py governor_result writes from
   * data/governor_results.json alone - a call or a runoff shown only once
   * it has been checked against the election office's own results and a
   * read of the race's page confirms it, credited to both and dated; any
   * other record shows nothing, and says that this site has not confirmed a
   * result (rule 19: a claim about this site, never the race). Never the
   * page's word alone, and never a projection (rule 40). The words are one
   * set for every surface - the race's list, its cards' badges, the overlay
   * and the share pages (kyc/governor_share.py result_words says them) - and
   * a badge's label is the status table's own (KYC.raceStatus, rule 63's
   * one name for one thing). */
  function resultOf(code) {
    var item = ballotItem(code, "governor");
    return (item && item.up && item.candidates && item.result) || null;
  }

  var ROUND_DAYS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
    "Nov", "Dec"];

  /** "Dec 1" for "2026-12-01", as the runoffs' badges write a day. */
  function shortDay(iso) {
    var m = /^\d{4}-(\d{2})-(\d{2})$/.exec(String(iso || ""));
    return m ? ROUND_DAYS[+m[1] - 1] + " " + (+m[2]) : "";
  }

  /** The list's row of id *id* in *code*'s race for governor, or null. */
  function listRow(code, id) {
    var item = ballotItem(code, "governor");
    var rows = (item && item.candidates && item.candidates.candidates) || [];
    return rows.filter(function (p) { return p.id === id; })[0] || null;
  }

  /** "Name (Party)" for a row, as the list writes them. */
  function named(row, html) {
    if (!row) return "";
    var party = row.party ? " (" + row.party + ")" : "";
    return html ? "<strong>" + KYC.escapeHtml(row.name) + "</strong>" + KYC.escapeHtml(party)
      : row.name + party;
  }

  /** The source a shown result rests on, in words: as called on the
   *  race's page (or the Commission's own, the Northern Mariana Islands')
   *  on the day of the read that confirms it, checked against each election
   *  office's own results it was checked against. *html* links each. */
  function credit(result, html) {
    var a = function (url, words) { return html ? link(url, words) : words; };
    // No possessive of an office's name: "the Alaska Division of
    // Elections’s" read wrong, and rule 75's helper keeps the s.
    var where = result.source === "office"
      ? a(result.url, "the results page of the " + (result.by || "election office"))
      : a(result.url, "Wikipedia’s page for the race");
    var checked = (result.checked || []).filter(function (c) { return c.url !== result.url; });
    var read = KYC.dateWords(result.read);
    return "as called on " + where + " (read " + (html ? KYC.escapeHtml(read) : read) + ")" +
      (checked.length ? " and checked against " + checked.map(function (c) {
        return a(c.url, "the results published by the " + c.office);
      }).join(" and ") : "");
  }

  /** The race's result in one sentence (no full stop), the result's own
   *  words, or "" before Election Day: *html* links the sources. */
  function resultSentence(code, html) {
    if (!after()) return "";
    var item = ballotItem(code, "governor");
    if (!item || !item.up) return "";
    // No list read, no result: a result is read against the list (rule 107).
    var result = (item.candidates && item.result) || { kind: "unread" };
    var esc = function (t) { return html ? KYC.escapeHtml(t) : t; };
    if (result.kind === "called") {
      return esc(result.round === "runoff"
        ? "Elected in the " + shortDay(result.day) + " runoff: " : "Elected: ") +
        named(listRow(code, result.winner), html) + ", " + credit(result, html);
    }
    if (result.kind === "runoff") {
      var two = (result.pair || []).map(function (id) { return named(listRow(code, id), html); });
      var held = result.day && result.day < localDay();
      return esc("No candidate won a majority on Nov 3: ") + two.join(esc(" and ")) +
        esc(held ? " went to the " + shortDay(result.day) + " runoff, "
          : " go to the " + shortDay(result.day) + " runoff, ") + credit(result, html) +
        esc(held ? "; this site has not confirmed the runoff’s result" : "");
    }
    if (result.kind === "none") {
      return esc("This site has not confirmed a result for this race (it last read the " +
        "results on " + KYC.dateWords(result.read) + "): it names a winner only once a call " +
        "is checked against the election office’s own count");
    }
    return esc("This site has not read this race’s result");
  }

  /** The reader's calendar day as "YYYY-MM-DD", as the cards read a
   *  runoff's day (rule 84). */
  function localDay() {
    var d = new Date();
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  /** The race's result, after the election, with the state's own results
   *  linked: "Elected: ..., as called on ... . See the official results." */
  function resultLine(code) {
    var said = resultSentence(code, true);
    if (!said) return "";
    var voting = (KYC.meta && KYC.meta().voting) || {};
    var url = (voting[code] || {}).results;
    return '<span class="gov-result">' + said + "." +
      (url ? " " + link(url, "See the official results") + "." : "") + "</span>";
  }

  /** A candidate's status in the race's result: the status table's badge
   *  words (KYC.raceStatus) - "Elected", "Re-elected" for the sitting
   *  governor, "Lost in November", the December round's own words - with a
   *  title saying what this site checked. Null where no result names them. */
  function resultBadgeSpec(person, code) {
    if (!after() || !person || !person.result) return null;
    var result = resultOf(code);
    if (!result || (result.kind !== "called" && result.kind !== "runoff")) return null;
    var inPair = (result.pair || []).indexOf(person.id) !== -1;
    var december = result.round === "runoff" && result.day &&
      (person.result === "elected" || (person.result === "defeated" && inPair));
    var opts = { own: !!person.holder, record: false };
    if (december) opts.decided = { date: result.day, open: false };
    if (person.result === "runoff" && result.day) opts.runoffDay = result.day;
    var spec = KYC.raceStatus(person.result, "card", opts);
    if (!spec) return null;
    return { cls: spec.cls, label: spec.label,
      title: resultWhat(person, code) + ", " + credit(result, false) + "." };
  }

  /** What the race's result says of *person*, before its credit:
   *  "Elected Governor of Alaska on Nov 3, 2026", "Lost the Nov 3, 2026
   *  election for Governor of Alaska", "In the Dec 1 runoff for ...", or ""
   *  where it names them nowhere (kyc/governor_share.py result_what). */
  function resultWhat(person, code) {
    if (!after() || !person || !person.result) return "";
    var result = resultOf(code);
    if (!result || (result.kind !== "called" && result.kind !== "runoff")) return "";
    var inPair = (result.pair || []).indexOf(person.id) !== -1;
    var december = result.round === "runoff" && result.day &&
      (person.result === "elected" || (person.result === "defeated" && inPair));
    var office = governorOf(code);
    var day = shortDay(result.day);
    var held = person.result === "runoff" && result.day && result.day < localDay();
    return person.result === "elected"
      ? (person.holder ? "Re-elected " : "Elected ") + office +
        (december ? " in the " + day + " runoff" : " on Nov 3, 2026")
      : person.result === "defeated"
        ? (december ? "Lost the " + day + " runoff for " : "Lost the Nov 3, 2026 election for ") + office
        : person.result !== "runoff" ? ""
          : held ? "Ran in the " + day + " runoff for " + office + "; this site has not confirmed its result"
            : "In the " + day + " runoff for " + office + ": no candidate won a majority on Nov 3";
  }

  /** What every view of an office's candidates says around the names, in
   *  one place (rule 12): the list's heads, the line that says the list was
   *  not read, the note on a list that is not the state's own, and the
   *  source line - "In surname order, not ballot order", the document named
   *  as what it is and the day it was read, and after the election where
   *  the state's results are. null where the office is not on the ballot. */
  function listParts(code, key) {
    var item = ballotItem(code, key);
    if (!item || !item.up) return null;
    var past = after();
    var list = item.candidates;
    var out = { past: past, list: list, item: item };
    if (!list) {
      // An office on the ballot whose list has not been read is said so,
      // not left blank beside offices that list their candidates.
      out.none = '<p class="gov-candidates-none">' +
        (past ? "Who was on the Nov 3, 2026 ballot for this office is not listed here"
          : "The candidates for this office are not listed here") +
        ": no election office's list of them has been read." + (past ? resultsLine(code, key) : "") + "</p>";
      return out;
    }
    out.printed = list.candidates.filter(function (p) { return !p.writeIn; });
    out.writeIns = list.candidates.filter(function (p) { return p.writeIn; });
    out.head = past ? "Candidates who were on the Nov 3, 2026 ballot" : "Candidates on the Nov 3, 2026 ballot";
    out.writeInHead = "Write-in candidates (" + (past ? "their names were" : "names") +
      " not printed on the ballot)";
    out.uncertified = list.notStateList ? '<p class="gov-candidates-uncertified">Not the state’s own list. ' +
      KYC.escapeHtml(list.notStateList) + ".</p>" : "";
    // The document is named as what it is - "the Florida Division of
    // Elections’ candidate listing", "Clark County Registrar of Voters’
    // notice of general election" - and called certified only where its
    // own words say so (statewide.source_words; PR #109 review).
    var credit = "Source: " + link(list.url, list.source) +
      " (read " + KYC.escapeHtml(KYC.dateWords(list.read)) + ")" +
      (list.writeIns && list.writeIns.url !== list.url
        ? "; write-in candidates: " + link(list.writeIns.url, list.writeIns.source) +
          " (read " + KYC.escapeHtml(KYC.dateWords(list.writeIns.read)) + ")"
        : "") + ".";
    var recased = list.candidates.some(function (p) { return p.printed; });
    out.source = '<p class="faint gov-candidates-source">In surname order, not ballot order. ' +
      (recased ? "Names are written first name first, in ordinary capitals and without a " +
        "title the ballot prints; the list writes them its own way. " : "") + credit +
      (past ? resultsLine(code, key) : "") + "</p>";
    return out;
  }

  /** The candidates the election office lists for an office on the
   *  November 3 ballot, under the office (rule 91): each name and party as
   *  the list prints them, the running mate on a joint ticket, write-in
   *  candidates apart, credited to the list and the day it was read. No
   *  money or platform, and no link to a profile: nothing on the list says
   *  a candidate is the person of the same name elsewhere on this site
   *  (rule 25). A photograph only by the routes rule 91 names, with whose
   *  it is beside it. After the election it is in the past tense and
   *  points to the state's results. The governor's are cards
   *  (governorRace), in the same words. */
  function candidatesBlock(code, key) {
    var parts = listParts(code, key);
    if (!parts) return "";
    if (parts.none) return '<div class="gov-candidates">' + parts.none + "</div>";
    var list = parts.list;
    var pictured = list.candidates.some(function (p) { return p.photo && p.photoCredit; });
    var row = function (p) { return candidateRow(p, key, pictured && !p.writeIn); };
    return '<div class="gov-candidates">' +
      '<p class="gov-candidates-head">' + parts.head + "</p>" + parts.uncertified +
      '<ul class="gov-candidate-list">' + parts.printed.map(row).join("") + "</ul>" +
      (parts.writeIns.length
        ? '<p class="gov-candidates-head gov-writein-head">' + parts.writeInHead + "</p>" +
          '<ul class="gov-candidate-list gov-writein-list">' + parts.writeIns.map(row).join("") + "</ul>"
        : "") + parts.source + "</div>";
  }

  /* ------------------------------------------------------- governor cards */

  /* The governor and the people on the ballot for governor, as cards: the
   * sitting governor's in the state government section, the map's panel
   * and the grid's Governors view; the candidates' in the state page's race
   * for governor, the map's panel and the grid's races. One implementation
   * for every page (rule 12). A governor card is a card, never a profile
   * (rule 27): no #/profile/ link, no data-id, never in a count of who sits
   * in or runs for Congress. A candidate's card holds what the election
   * office's list says - name, party, running mate - and a photograph only
   * by the routes rule 91 names; never money, a platform or a filing, and
   * never joined to a profile by a name (rule 25). */

  /** "Governor of Georgia", "Governor of the U.S. Virgin Islands": the
   *  place in its own words (rule 75), from the lookup index every page
   *  that draws a governor loads (lookup.place_info). */
  function governorOf(code) {
    var i = global.kycLookupIndex;
    var place = i && i.states && i.states[code] && i.states[code].place;
    return "Governor of " + (place || KYC.stateName(code));
  }

  /** The attribute naming the photograph a credit is for: the address its
   *  <img> loads the original from (KYC.photoHref), which is where a copy
   *  falls back to (KYC.retryOriginal), so a photograph that fails for good
   *  takes every credit naming it with it (dropPhotoCredit, rule 87). */
  function creditsAttr(url) {
    return ' data-credits="' + KYC.escapeAttr(KYC.photoHref(url)) + '"';
  }

  /* The empty circle a card keeps where it has no photograph, or where its
   * photograph failed to load: never a broken image. */
  var NO_PORTRAIT = '<span class="gov-portrait-none" aria-hidden="true"></span>';

  /** A card's photograph and the line saying whose it is (rule 87), the
   *  smaller copy this site made of a heavy one drawn as the original's
   *  (rule 101). The empty circle where there is none, or no credit. */
  function cardPhoto(url, copy, credit) {
    var line = url && credit ? KYC.photoCreditHtml(KYC.copyCredit(credit, url, copy)) : "";
    if (!url || !line) return { img: NO_PORTRAIT, credit: "" };
    return {
      img: '<img class="gov-portrait" ' + KYC.photoAttrs(url, copy) +
        ' alt="" width="72" height="72" loading="lazy" decoding="async">',
      credit: '<p class="gov-photo-credit gcard-credit"' + creditsAttr(url) + ">" + line + "</p>",
    };
  }

  /** The address of the state page's governor section, or race, from any
   *  other page; "" on the state page itself, which is where they are. */
  function governorHref(code, part, here) {
    return here ? "" : KYC.stateUrl(code) + "#" + part;
  }

  /** The sitting governor's card. *opts.here*: drawn on the state's own
   *  page, where the card carries the section's anchor; elsewhere the name
   *  links to it. The ballot mark sits on the office's line, above the
   *  holder, and the holder line under it (rule 79). *opts.brief* leaves
   *  out the office's phone and address (the grid's cards). */
  /** The control that opens a card's overlay (kyc-governor.js, rule 91): a
   *  chevron button carrying the person's id in a data attribute, read by
   *  one delegated listener (rule 13), never a profile's data-id (rule 27).
   *  The card itself opens too, by click or Enter (`data-governor` on the
   *  card). "" where the record has no id (a build before the overlay). */
  function openControl(id, name) {
    if (!id) return "";
    return '<button type="button" class="gcard-open" data-governor="' + KYC.escapeAttr(id) +
      '" aria-label="' + KYC.escapeAttr("Open " + name) + '">' + KYC.icon("chevron") + "</button>";
  }

  function openAttrs(id) {
    return id ? ' data-governor="' + KYC.escapeAttr(id) + '" tabindex="0"' : "";
  }

  /** The odds race id of a state's race for governor, as kyc/odds.py
   *  writes it (G-GA-2026): never one of Congress's. */
  function raceId(code) {
    return "G-" + code + "-2026";
  }

  /** What the prediction markets and polling averages say about the race
   *  for governor, drawn by the Senate races' implementation (KYC.odds,
   *  rule 40: each price quoted, dated, linked, labelled not a poll and not
   *  this site's forecast), or the line that says this site's cache holds
   *  none (rule 19: about the cache, never the race). "" where the page
   *  does not load data/odds.js. A page that loads it once drawn (a
   *  state's, named on demand) gets kyc-odds.js's slot, filled with the
   *  same block, or the same "holds none" line (*none*), when it is in. */
  var ODDS_NONE = '<p class="faint gov-odds-none">This site’s cache of prediction markets and polling ' +
    "averages holds none for this race.</p>";

  function raceOdds(code, opts) {
    if (!KYC.odds || !(global.kycOdds || (KYC.odds.later && KYC.odds.later()))) return "";
    // The parties the list prints beside its candidates, write-ins apart:
    // what kyc-odds.js reads to say a party-only market over a ballot of
    // one party cannot tell its candidates apart (rule 79).
    var parts = listParts(code, "governor");
    var parties = parts && parts.printed ? parts.printed.map(function (p) { return p.party || ""; }) : null;
    var html = KYC.odds.render({ id: raceId(code), label: raceHeading(code), listParties: parties,
      none: ODDS_NONE }, opts || { compact: true });
    return html || ODDS_NONE;
  }

  function governorCard(code, opts) {
    opts = opts || {};
    var s = state(code);
    if (!s || !s.governor) return "";
    var gov = s.governor;
    var title = governorOf(code);
    var photo = cardPhoto(gov.headshot, gov.photoCopy,
      gov.headshotBy ? { by: gov.headshotBy, page: gov.headshotPage } : null);
    var href = governorHref(code, "governor", opts.here);
    var name = href ? '<a class="gcard-link" href="' + KYC.escapeAttr(href) + '">' +
      KYC.escapeHtml(gov.name) + "</a>" : KYC.escapeHtml(gov.name);
    // *opts.seatLine* false leaves out the holder line where the race above
    // the card has said it (the map's panel: said once, PR #195 review).
    var seatLine = opts.seatLine === false ? "" : openSeat(code, "governor");
    // Since when, only where Wikidata agrees with the NGA (stategov, rule
    // 54). No count of terms: the NGA lists one unbroken span for a
    // re-elected governor, so a count read from it said "First term" of
    // Bill Lee and Tate Reeves in their second (PR #191 review), and no
    // second source checks it.
    // Once the term the 2026 election chose has begun (on the reader's
    // day) and the roster still names a governor who was not on the ballot
    // for it, no "In office since": the roster's word and the law's day in
    // its place (pastTermNote; the January sweep).
    var past = pastTermNote(code, "governor");
    var held = gov.since && !past ? "In office since " + gov.since : "";
    var contact = [gov.phone, gov.address].filter(Boolean).map(KYC.escapeHtml).join(" · ");
    return '<article class="gov-card gcard"' + (opts.here ? ' id="governor"' : "") +
      ' data-gov-state="' + KYC.escapeAttr(code) + '" aria-label="' + KYC.escapeAttr(title) + '"' +
      openAttrs(gov.id) + ">" +
      officeLine("gov-role", title, officeMark(code, "governor")) + seatLine +
      '<div class="gcard-holder">' + photo.img + '<div class="gov-who">' +
      '<p class="gov-name">' + name + openControl(gov.id, gov.name) + "</p>" +
      '<p class="gov-party party-' + KYC.escapeAttr(String(gov.partyKey || "i").toLowerCase()) + '">' +
      KYC.escapeHtml(gov.party) + "</p>" +
      (held ? '<p class="faint">' + KYC.escapeHtml(held) + "</p>" : "") + past +
      '<p class="gov-links">' + (gov.website ? link(gov.website, "Governor's office") + " · " : "") +
      link(gov.profile, "NGA biography") + "</p>" +
      (contact && !opts.brief ? '<p class="faint gov-contact">' + contact + "</p>" : "") +
      // The governor's other roles on this site, and their earlier service
      // in Congress where it has no card here (rule 105).
      KYC.alsoHtml(gov, { cls: "gcard-also" }) + KYC.congressBioHtml(gov) +
      photo.credit + "</div></div></article>";
  }

  /** One candidate on the election office's list for governor, as a card,
   *  in the list's words (candidateRow's, rule 91): the name first name
   *  first with the list's own form on hover, the party in words, the
   *  running mate beside the nominee, the name printed on the ballot, and a
   *  write-in said to be one. */
  /** A candidate's status in the cards' words, as a badge: on the list for
   *  the November 3 ballot, or a write-in; after Election Day in the past
   *  tense, and where the race's result names them (*code*'s, rule 107)
   *  its words: "Elected", "Lost in November", "In the runoff". One
   *  implementation for the overlay's rows and the cards (rule 12). */
  function candidateBadge(person, code) {
    var spec = resultBadgeSpec(person, code);
    if (spec) {
      return '<span class="badge ' + spec.cls + '" title="' + KYC.escapeAttr(spec.title) + '">' +
        KYC.escapeHtml(spec.label) + "</span>";
    }
    var past = after();
    var text = person.writeIn
      ? (past ? "Was a write-in candidate" : "Write-in candidate")
      : (past ? "Was on the Nov 3, 2026 ballot" : "On the Nov 3, 2026 ballot");
    var title = person.writeIn
      ? "The election office's list of write-in candidates names them; the name is not printed on the ballot."
      : "The election office's list of candidates for governor names them.";
    return '<span class="badge badge-neutral" title="' + KYC.escapeAttr(title) + '">' +
      KYC.escapeHtml(text) + "</span>";
  }

  function candidateCard(person, code, opts) {
    opts = opts || {};
    var photo = person.writeIn ? { img: "", credit: "" }
      : cardPhoto(person.photo, person.photoCopy, person.photoCredit);
    var name = person.record ? link(person.record, person.name) : KYC.escapeHtml(person.name);
    return '<article class="gcard gcard-candidate' + (person.writeIn ? " gcard-writein" : "") + '"' +
      openAttrs(person.id) + ">" +
      // The office sought, as a Congress card's "Senate • MN" line.
      '<p class="gov-office gcard-office"><span class="gov-role">Governor • ' + KYC.escapeHtml(code) +
      "</span></p>" +
      '<div class="gcard-holder">' + photo.img + '<div class="gov-who">' +
      '<p class="gov-name"' +
      (person.printed ? ' title="' + KYC.escapeAttr("The list prints: " + person.printed) + '"' : "") +
      ">" + name + openControl(person.id, person.name) + "</p>" +
      (person.surnameOnly ? '<p class="faint">The list gives a surname only.</p>' : "") +
      // The list's party words in ink, as its rows have them: a fusion
      // line ("Republican; Conservative") is several parties, and a second
      // bucketing beside KYC.partyKey disagreed with it (rules 12, 88; PR
      // #191 review). Only the sitting governor's card carries a colour.
      (person.party ? '<p class="gov-party gcard-party-words">' +
        KYC.escapeHtml(person.party) + "</p>" : "") +
      // The status badge where the caller asks for it (the map's panel, as
      // a Senate panel's cards carry theirs), and on every card the race's
      // result names (rule 107); it says a write-in is one.
      (opts.badge || resultBadgeSpec(person, code)
        ? '<p class="gcard-status">' + candidateBadge(person, code) + "</p>"
        : person.writeIn ? '<p class="faint">Write-in candidate</p>' : "") +
      (person.runningMate ? '<p class="gcard-mate">With ' + KYC.escapeHtml(person.runningMate) +
        " for lieutenant governor</p>" : "") +
      (person.ballotName ? '<p class="faint">Printed on the ballot as “' +
        KYC.escapeHtml(person.ballotName) + "”</p>" : "") +
      // Their other roles on this site, each linked to its card (rule 105).
      KYC.alsoHtml(person, { cls: "gcard-also" }) + KYC.congressBioHtml(person) +
      photo.credit + "</div></div></article>";
  }

  /** The race's name, for its heading, its jump and its row: "2026 race
   *  for governor of Georgia". */
  function raceHeading(code) {
    return "2026 race for " + governorOf(code).replace(/^Governor/, "governor");
  }

  /** Whether the state's governor is elected on November 3. */
  function governorUp(code) {
    var item = ballotItem(code, "governor");
    return !!(item && item.up);
  }

  /** The race for governor as cards: one per candidate on the election
   *  office's list, write-in candidates apart, the list cited with its day
   *  and called certified only where its own words say so (listParts), and
   *  after the election in the past tense beside the state's results, never
   *  a winner (rule 91). *opts.status*: false leaves out the holder line
   *  where the governor's card right above it says it; *opts.role* names
   *  the holder in it, where no card is near. "" where the governor is not
   *  on this ballot. */
  function governorRace(code, opts) {
    opts = opts || {};
    var parts = listParts(code, "governor");
    if (!parts) return "";
    var status = opts.status === false ? "" : openSeat(code, "governor", opts.role ? { role: true } : null);
    if (parts.none) {
      return '<div class="gov-race">' + status + '<div class="gov-candidates">' + parts.none + "</div></div>";
    }
    // *opts.panel*: the map's panel, whose own head counts the list - no
    // second heading, each card with its badge, and the write-ins folded so
    // the markets follow the printed candidates, as the overlay folds them.
    var panelled = !!opts.panel;
    var card = function (p) { return candidateCard(p, code, { badge: panelled }); };
    var writeIns = "";
    if (parts.writeIns.length && panelled) {
      writeIns = '<details class="race-out gov-writeins"><summary>' + parts.writeIns.length +
        " write-in candidate" + (parts.writeIns.length === 1 ? "" : "s") + " (" +
        (parts.past ? "their names were" : "names") + " not printed on the ballot)</summary>" +
        '<div class="gcard-grid gcard-writeins">' + parts.writeIns.map(card).join("") + "</div></details>";
    } else if (parts.writeIns.length) {
      writeIns = '<p class="gov-candidates-head gov-writein-head">' + parts.writeInHead + "</p>" +
        '<div class="gcard-grid gcard-writeins">' + parts.writeIns.map(card).join("") + "</div>";
    }
    return '<div class="gov-race" data-gov-race="' + KYC.escapeAttr(code) + '">' + status +
      (panelled ? "" : '<p class="gov-candidates-head">' + parts.head + "</p>") + parts.uncertified +
      '<div class="gcard-grid">' + parts.printed.map(card).join("") + "</div>" +
      writeIns + parts.source +
      // The markets and averages after the list, as a Senate race's block
      // follows its cards (rule 40); left out where the caller draws them
      // itself (*opts.odds* false).
      (opts.odds === false ? "" : raceOdds(code)) + "</div>";
  }

  /** The map's panel for the 2026 governor's race, in the Senate panel's
   *  shape: the count of candidates on the election office's list (never
   *  "out": a list says who is on the ballot, not who left it, rule 91),
   *  the cards with a chevron into the overlay, the list's line, the
   *  markets block, then the sitting governor's card. Where the governor is
   *  not on this ballot, that, with the next election, and the card. */
  function racePanel(code) {
    var s = state(code);
    if (!s || !s.governor) return "";
    var parts = listParts(code, "governor");
    if (!parts) {
      return '<p class="gov-race-none">' + KYC.escapeHtml(noGovernorRace(code)) +
        nextMark(ballotItem(code, "governor")) + "</p>" +
        governorCard(code);
    }
    var head = "";
    if (!parts.none) {
      head = '<p class="panel-subhead race-people">' +
        (parts.past ? "Were on the Nov 3, 2026 ballot" : "On the Nov 3, 2026 ballot") +
        " <span>" + parts.printed.length + "</span>" +
        (parts.writeIns.length ? '<span class="race-out-note">' + parts.writeIns.length +
          " write-in</span>" : "") + "</p>";
    }
    // The holder line once, in the race above the card (PR #195 review).
    return '<div class="gov-race-panel">' + head + governorRace(code, { panel: !parts.none }) + "</div>" +
      '<p class="panel-subhead">Seat held by</p>' + governorCard(code, { seatLine: false });
  }

  function textOf(html) {
    var d = global.document.createElement("div");
    d.innerHTML = html;
    return d.textContent.replace(/\s+/g, " ").trim();
  }

  /** The race for governor in a folded row's words (KYC.cards.raceRow's
   *  form, rule 99), each from the race's own helpers: the holder line, the
   *  list's own head over its names with their parties, write-ins apart, or
   *  the line saying no list was read. Text only: a row is a button. null
   *  where the governor is not on this ballot. */
  function governorRowWords(code) {
    var parts = listParts(code, "governor");
    if (!parts) return null;
    var named = function (p) { return p.name + (p.party ? " (" + p.party + ")" : ""); };
    return {
      held: textOf(openSeat(code, "governor")),
      ballot: parts.none ? [] : [[parts.head, parts.printed.map(named)]]
        .concat([[parts.writeIns.length > 1 ? "Write-in candidates" : "Write-in candidate",
          parts.writeIns.map(named)]])
        .filter(function (g) { return g[1].length; }),
      none: parts.none ? textOf(parts.none) : "",
    };
  }

  /** The office's label with its ballot mark beside it. */
  function officeLine(cls, label, mark) {
    return '<p class="gov-office"><span class="' + cls + '">' + KYC.escapeHtml(label) + "</span>" +
      (mark ? " " + mark : "") + "</p>";
  }

  function chamberMark(code, which) {
    var b = ballot(code);
    var c = b && b.chambers[which];
    if (!c) return "";
    return ballotMark(c, !c.up ? "No regular elections in 2026"
      : (c.up === c.seats ? "All " + c.seats : c.up + " of " + c.seats) + " seats on the Nov 3, 2026 ballot",
      " Regular elections only: a special election to fill an unexpired term is not counted.") +
      (!c.up ? nextMark(c) : "");
  }

  function any(test) {
    return Object.keys(gd().states).some(function (c) { return test(gd().states[c]); });
  }

  /** The legend for one of the map's state views: [[fill, label]]. "Vacant"
   * and "Sources disagree" appear only when some state is. */
  function legend(mode) {
    if (mode === "governor2026" && after()) return electedLegend();
    var rows = (LEGENDS[mode] || []).slice();
    if (OFFICES[mode]) {
      if (any(function (s) {
        var key = s[mode] && s[mode].partyKey;
        return key && key !== "D" && key !== "R";
      })) {
        rows.push([FILL.I, "Another party"]);
      }
      if (any(function (s) { return !s[mode]; })) rows.push([FILL.none, "Not listed"]);
      if (any(function (s) { return s[mode] && s[mode].vacant; })) rows.push([FILL.vacant, "Vacant"]);
      if (any(function (s) { return s[mode] && s[mode].disputed; })) {
        rows.push([FILL.disputed, "Sources disagree"]);
      }
      // NASS's listing of a non-member is drawn in the same grey (look()).
      if (any(function (s) {
        return s[mode] && (s[mode].unconfirmed || s[mode].unlisted || s[mode].notMember);
      })) {
        rows.push([FILL.vacant, "Not confirmed by the office"]);
      }
    } else if (mode !== "governor" && any(function (s) { return s.legislature === "disputed"; })) {
      rows.push([FILL.disputed, "Sources disagree"]);
    }
    var chamberLag = (mode === "legislature" || mode === "trifecta") &&
      any(function (s) { return lagging(s); });
    var governorLag = mode === "trifecta" && anyBehind("governor");
    if (chamberLag || governorLag) {
      rows.push([FILL.vacant, chamberLag && governorLag
        ? "Not stated: a new term has begun and a roster may be behind it"
        : chamberLag ? "Not stated: a chamber's new term has begun and the roster may be behind it"
        : "Not stated: the governor's new term has begun and the roster may be behind it"]);
    }
    if ((mode === "governor" || OFFICES[mode]) && anyBehind(mode)) {
      rows.push([FILL.vacant, "Not stated: the office's new term has begun and the roster may be behind it"]);
    }
    return rows;
  }

  /** The 2026 governor's races view's key after the election (rule 107):
   *  a key for each fill a state is drawn in, and none for one no state
   *  takes. */
  function electedLegend() {
    var rows = [];
    var fills = {};
    gd().states && Object.keys(gd().states).forEach(function (code) {
      if (ballot(code)) fills[look(code, "governor2026").fill] = true;
    });
    [[FILL.R, "Elected: Republican"], [FILL.D, "Elected: Democratic"],
     [FILL.I, "Elected: another party"],
     [FILL.pending, "No result confirmed here yet, or a runoff"],
     [FILL.none, "No governor's election in 2026"]].forEach(function (row) {
      if (fills[row[0]]) rows.push(row);
    });
    rows.push([FILL.nonpartisan, "D.C.: a mayor, not a governor"]);
    return rows;
  }

  /** Whether *key*'s new term has begun on the reader's day while the
   *  roster this site reads still names the holder who was not on the
   *  ballot for it (pastTermText's finding, rule 105): the map draws such
   *  an office as not stated, never in the outgoing holder's party. On
   *  2026-12-07 Alaska's governorship passed to the governor the 2026
   *  election chose, and the map's Governors view, reading the National
   *  Governors Association's roster of that day, still drew it Republican
   *  under "Gov. Mike Dunleavy". */
  function rosterBehind(code, key, now) {
    return !!pastTermText(code, key, now);
  }

  /** The map's hover for such an office: that the view does not say who
   *  holds it, then pastTermText's sentence (rule 12). */
  function behindText(code, key, now) {
    return KYC.stateName(code) + ": " + (key === "governor" ? "who governs"
      : "the " + OFFICES[key].word) + " is not stated here. " + pastTermText(code, key, now);
  }

  /** Whether any place's *key* is drawn so (the legend's row). */
  function anyBehind(key) {
    return Object.keys(gd().states).some(function (c) { return rosterBehind(c, key); });
  }

  /** Whether any chamber of a state's legislature has begun its new term
   *  on the reader's day while the roster may be behind it (rule 106). */
  function lagging(s, now) {
    return !!(s && (KYC.legislatureTermBegun(s.upper, now) || KYC.legislatureTermBegun(s.lower, now)));
  }

  /** What a view says in place of a party's control once a chamber's new
   *  term has begun and the roster may be behind it (rule 106), in one
   *  wording for every view (rule 12): the map's hover and badge, the state
   *  page's paragraph, its glance box and the directory of legislatures.
   *  *mode*: "legislature" or "trifecta"; *short*: a badge's label. The
   *  branch's review found the glance box still saying "Republican
   *  trifecta" and the directory "Republican majority in both chambers"
   *  under rows that said no majority was stated (2026-11-27). */
  function withheld(mode, short) {
    if (short) return "Not stated: a new term has begun";
    return (mode === "legislature" ? "which party holds the legislature"
      : "whether one party holds the governorship and the legislature") +
      " is not stated here: the roster may still list members whose terms ended when a chamber's " +
      "new term began";
  }

  /** The same in place of the trifecta once a governor's new term has
   *  begun and the governors' roster still names the holder who was not on
   *  the ballot for it (rule 105): the governorship's party is then the
   *  roster's, which may be the outgoing governor's (Alaska's on
   *  2026-12-07). A chamber's lag is said first, in its own words (rule
   *  106); "" where neither is behind. One wording for the map's hover and
   *  badge, the state page's paragraph and its glance box (rule 12). */
  function trifectaWithheld(code, s, short, now) {
    if (lagging(s, now)) return withheld("trifecta", short);
    if (!rosterBehind(code, "governor", now)) return "";
    if (short) return withheld("trifecta", true);
    return "whether one party holds the governorship and the legislature is not stated here: " +
      "the governor's new term has begun and the roster this site reads may still list the " +
      "governor whose term ended";
  }

  function upperFirst(text) {
    return text.replace(/^./, function (c) { return c.toUpperCase(); });
  }

  function rosterRead() {
    return (gd().sources.openstates || [])[2] || "";
  }

  function partyName(letter) {
    return PARTY[letter] || letter;
  }

  function seatWord(n) { return n + " seat" + (n === 1 ? "" : "s"); }

  function control(key) {
    return key === "nonpartisan" ? "elected without party labels"
      : key === "coalition" ? "run by a coalition across parties"
      : key === "disputed" ? "the sources disagree"
      : key === "split" ? "split: no party holds both chambers"
      : PARTY[key] ? PARTY[key] + " majority in both chambers" : "";
  }

  function trifectaText(key) {
    return key === "R" || key === "D"
      ? PARTY[key] + " trifecta: one party holds the governorship and a majority of the seats in both chambers"
      : key === "nonpartisan" ? "No trifecta is possible: the Legislature is elected without party labels"
      : key === "disputed" ? "The sources disagree about which party holds a chamber"
      : "Divided government: no one party holds the governorship and both chambers";
  }

  /** Fill and hover text for one state in one of the map's state views. */
  function look(code, mode) {
    var s = state(code);
    var name = KYC.stateName(code);
    // The District's record holds no governor (its attorney general alone).
    if (mode === "governor2026" && (!s || !ballot(code))) {
      return { fill: FILL.nonpartisan, text: code === "DC"
        ? "D.C. elects a mayor, not a governor" : name + ": not covered here" };
    }
    if (!s) {
      return { fill: FILL.none, text: code === "DC"
        ? "D.C. has an elected mayor and council, not a governor"
        : name + ": no governor listed" };
    }
    var gov = s.governor;
    if (mode === "governor") {
      if (rosterBehind(code, "governor")) return { fill: FILL.vacant, text: behindText(code, "governor") };
      return { fill: FILL[gov.partyKey] || FILL.I,
               text: name + ": Gov. " + gov.name + " (" + gov.party + ")" };
    }
    if (mode === "governor2026" && after() && ballot(code).offices.governor.up) {
      // After the election, the race by its result as far as this site has
      // checked it (rule 107): a confirmed call in the governor-elect's
      // party, anything else - a runoff, a race not confirmed or not read -
      // the not-yet-called grid, never a party's colour (rule 40).
      var result = resultOf(code) || { kind: "unread" };
      var winner = result.kind === "called" ? listRow(code, result.winner) : null;
      if (winner) {
        return { fill: FILL[result.partyKey] || FILL.I,
                 text: name + ": elected " + winner.name + (winner.party ? " (" + winner.party + ")" : "") +
                   ", as this site has checked it" };
      }
      return { fill: FILL.pending, text: name + ": " + (result.kind === "runoff" && result.day
        ? "in the " + shortDay(result.day) + " runoff" : "no result confirmed here yet") };
    }
    if (mode === "governor2026") {
      // An open seat, where the election office's list leaves the governor
      // off (rule 91): said in words; the colour stays the sitting
      // governor's party, as the legend says.
      var hs = ballot(code).offices.governor.holderStatus;
      var said = hs && (hs.why === "not-listed" ? hs : hs.why === "term-limit" ? hs.then : null);
      // The list is named, as every other such claim on the site names it.
      var open = !after() && hs && hs.holder === gov.name && said
        ? "; open seat: " + gov.name + " is not among the candidates on " + said.cite : "";
      return ballot(code).offices.governor.up
        ? { fill: FILL[gov.partyKey] || FILL.I,
            text: name + ": the governor " +
              (KYC.electionStatus(2026).phase === "post-election" ? "was" : "is") +
              " elected on Nov 3, 2026 (current governor: " + gov.name + ", " + gov.party + ")" + open }
        : { fill: FILL.none, text: name + ": no governor's election in 2026" };
    }
    if (OFFICES[mode]) {
      var off = s[mode];
      var word = OFFICES[mode].word;
      if (!off) return { fill: FILL.none, text: name + ": no " + word + " listed" };
      if (off.disputed) return { fill: FILL.disputed, text: name + ": the sources disagree about the " + word };
      if (off.unconfirmed || off.unlisted) {
        return { fill: FILL.vacant, text: name + ": the " + word + " could not be confirmed with the office" };
      }
      if (off.vacant) return { fill: FILL.vacant, text: name + ": the office of " + word + " is vacant" };
      if (rosterBehind(code, mode)) return { fill: FILL.vacant, text: behindText(code, mode) };
      if (off.notMember) {
        return { fill: FILL.vacant, text: name + ": the " + word + " is not confirmed (NASS's listing only)" };
      }
      // A sentence, where its neighbours are labels (rule 75).
      if (off.none) return { fill: FILL.absent, text: KYC.placeStart(code) + " has no " + word };
      return { fill: FILL[off.partyKey] || FILL.I,
               text: name + ": " + off.title + " " + off.name + " (" + partyName(off.party) + ")" };
    }
    if (!s.legislature) {
      return { fill: FILL.none, text: name + ": its legislature is not covered here" };
    }
    if (lagging(s)) return { fill: FILL.vacant, text: name + ": " + withheld(mode) };
    if (mode === "trifecta" && rosterBehind(code, "governor")) {
      return { fill: FILL.vacant, text: name + ": whether one party holds the governorship and " +
        "the legislature is not stated here. " + pastTermText(code, "governor") };
    }
    if (mode === "legislature") {
      var key = s.legislature === "coalition" ? "split" : s.legislature;
      return { fill: FILL[key] || FILL.split, text: name + " legislature: " + control(s.legislature) };
    }
    var t = s.trifecta === "divided" ? "split" : s.trifecta;
    return { fill: FILL[t] || FILL.split, text: name + ": " + trifectaText(s.trifecta).split(":")[0] };
  }

  /** The panel's badge: the party pills that say it at a glance. A
   * territory's governor is never shown as its legislature's party. */
  function badge(code, mode) {
    var s = state(code);
    if (!s) return '<span class="faint">No governor</span>';
    if (mode === "governor") {
      if (rosterBehind(code, "governor")) return withheld(mode, true);
      return '<span class="party-' + KYC.escapeAttr(s.governor.partyKey.toLowerCase()) + '">' +
        KYC.escapeHtml(s.governor.party) + "</span>";
    }
    if (mode === "governor2026" && after() && ballot(code) && ballot(code).offices.governor.up) {
      // After the election, the race's result as far as this site has
      // checked it (rule 107), in the head of its panel.
      var result = resultOf(code) || { kind: "unread" };
      var winner = result.kind === "called" ? listRow(code, result.winner) : null;
      return winner ? '<span class="party-' + KYC.escapeAttr(String(result.partyKey || "i").toLowerCase()) +
          '">Elected: ' + KYC.escapeHtml(winner.name) + "</span>"
        : result.kind === "runoff" && result.day ? "In the " + KYC.escapeHtml(shortDay(result.day)) + " runoff"
        : '<span class="faint">No result confirmed here yet</span>';
    }
    if (mode === "governor2026") {
      var b = ballot(code);
      return !b ? '<span class="faint">' + (code === "DC" ? "A mayor, not a governor" : "Not covered") + "</span>"
        : b.offices.governor.up ? "Governor's election Nov 3"
        : "No governor's election in 2026" + (b.offices.governor.next
          ? "; next " + KYC.escapeHtml(String(b.offices.governor.next.year)) : "");
    }
    if (OFFICES[mode]) {
      var off = s[mode];
      if (!off) return '<span class="faint">Not listed</span>';
      if (off.disputed) return "Sources disagree";
      if (off.unconfirmed || off.unlisted) return "Not confirmed";
      if (off.vacant) return "Vacant";
      if (rosterBehind(code, mode)) return withheld(mode, true);
      if (off.notMember) return "Not confirmed";
      if (off.none) return "No " + KYC.escapeHtml(OFFICES[mode].word);
      return '<span class="party-' + KYC.escapeAttr(off.partyKey.toLowerCase()) + '">' +
        KYC.escapeHtml(partyName(off.party)) + "</span>";
    }
    if (!s.legislature) return '<span class="faint">Legislature not covered</span>';
    if (lagging(s)) return withheld(mode, true);
    if (mode === "trifecta" && rosterBehind(code, "governor")) return withheld(mode, true);
    if (mode === "trifecta") {
      return KYC.escapeHtml(s.trifecta === "R" || s.trifecta === "D" ? PARTY[s.trifecta] + " trifecta"
        : s.trifecta === "nonpartisan" ? "Nonpartisan legislature"
        : s.trifecta === "disputed" ? "Sources disagree" : "Divided government");
    }
    return KYC.escapeHtml(control(s.legislature).split(":")[0].replace(/^./, function (c) {
      return c.toUpperCase();
    }));
  }

  /* --------------------------------------------------------------- panel */

  function pills(c) {
    return [["R", "r"], ["D", "d"], ["I", "i"], ["N", "i"]].filter(function (p) {
      return c[p[0]];
    }).map(function (p) {
      return '<span class="party-' + p[1] + '">' + c[p[0]] + " " +
        (p[0] === "N" ? "nonpartisan" : p[0]) + "</span>";
    }).join('<span class="sep">/</span>');
  }

  function chamberRow(c, code, mark) {
    var unlisted = c.seats - c.listed;
    var withheld = KYC.legislatureControlWithheld(c);
    var holds = code === "NE" ? "Elected without party labels"
      : withheld ? withheld
      : c.majority ? PARTY[c.majority] + " majority of the seats"
      : "No party holds a majority of the seats";
    return '<li class="gov-chamber">' +
      '<span class="gov-chamber-name">' + KYC.escapeHtml(c.title) + "</span>" +
      '<span class="gov-chamber-seats">' + pills(c) + ' <span class="faint">of ' + seatWord(c.seats) +
      (unlisted > 0 ? "; " + unlisted + " with nobody listed" : "") + "</span></span>" +
      // One square per seat, as on the legislature page (KYC.seatStrip).
      (KYC.seatStrip ? KYC.seatStrip(c) : "") +
      '<span class="gov-chamber-holds">' + KYC.escapeHtml(holds) +
      (c.ncsl && !withheld ? ' <span class="badge badge-warn">NCSL: ' +
        KYC.escapeHtml(c.ncsl === "none" ? "no majority" : PARTY[c.ncsl] + " majority") + "</span>" : "") +
      "</span>" + (mark ? '<span class="gov-chamber-ballot">' + mark + "</span>" : "") +
      KYC.legislatureLagNote(c, rosterRead()) + "</li>";
  }

  function source(key) {
    var s = gd().sources[key];
    if (!s) return "";
    return '<a href="' + KYC.escapeAttr(s[1]) + '" target="_blank" rel="noopener noreferrer">' +
      KYC.escapeHtml(s[0]) + "</a>" + (s[2] ? " (" + KYC.escapeHtml(KYC.dateWords(s[2])) + ")" : "");
  }

  function link(href, text) {
    return '<a href="' + KYC.escapeAttr(href) + '" target="_blank" rel="noopener noreferrer">' +
      KYC.escapeHtml(text) + "</a>";
  }

  function who(person) {
    return KYC.escapeHtml(person.name) + ' <span class="party-' +
      KYC.escapeAttr(person.partyKey.toLowerCase()) + '">(' + KYC.escapeHtml(partyName(person.party)) +
      ")</span>";
  }

  /** The sentence that says this site has not confirmed a listing on the
   *  office's own site, and why, with that site linked in its words:
   *  *why* is "unreadable" (this site's automated read of it concluded
   *  nothing: a refusal, a timeout, a page drawn by script, or the
   *  attorney general's own page behind it not answering; the cache does
   *  not record which, so the sentence names none and never says the site
   *  refuses scripts, rule 19), "not-named" (it was read and does not name them as *word*),
   *  or unknown. */
  function notConfirmed(url, why, word) {
    if (!url) return "This site has not confirmed it with the office.";
    var site = link(url, "the office's own site");
    return why === "unreadable"
      ? "This site has not confirmed it: this site's automated check could not read " + site + "."
      : why === "not-named"
        ? "This site has not confirmed it: " + site + " does not name them as " +
          KYC.escapeHtml(word) + "."
        : "This site has not confirmed it on " + site + ".";
  }

  /** One statewide officer's row: the holder, or why there is none. */
  function officerRow(kind, off, mark, item, place, open, running, code) {
    var label = OFFICES[kind].title;
    place = place || "The state";
    // No roster lists a holder: the office on the ballot still lists who
    // is running for it.
    if (!off) {
      return running ? '<li class="gov-officer gov-officer-text">' +
        officeLine("gov-officer-role", label, mark) + running + "</li>" : "";
    }
    // An office the roster lists as missing that is elected on Nov 3 is a
    // new one (Arizona's lieutenant governor, Proposition 131 of 2022).
    var fresh = off.none && item && item.up ? item : null;
    var body;
    if (off.disputed && kind === "ag") {
      body = '<p class="gov-officer-note">The sources disagree: ' +
        off.disputed.map(KYC.escapeHtml).join("; ") + ". Neither is shown as the holder.</p>";
    } else if (off.disputed) {
      body = '<p class="gov-officer-note">The sources disagree: NASS lists ' +
        KYC.escapeHtml(off.disputed[0]) + "; NLGA lists " + KYC.escapeHtml(off.disputed[1]) +
        ". Neither is shown as the holder.</p>";
    } else if (off.unlisted) {
      // Whole sentences, the office's site linked in its words (never a
      // dangling "The office's site.").
      body = '<p class="gov-officer-note">Neither party\'s association of attorneys general lists ' +
        "one for this state, so this site names no holder." +
        (off.office ? " You can look on " + link(off.office, "the office's own site") + "." : "") + "</p>";
    } else if (off.unconfirmed) {
      // Why it is not confirmed is the pipeline's to say: a site this site's
      // read could not read, or a page that was read and does not name them.
      body = '<p class="gov-officer-note">The ' + KYC.escapeHtml(off.listedBy) + " lists " + who(off) +
        " as its member here. " + notConfirmed(off.office, off.unreadable ? "unreadable" : "not-named",
          "attorney general") + "</p>";
    } else if (off.vacant) {
      body = '<p class="gov-officer-note">Vacant, as the National Lieutenant Governors Association lists it.</p>';
    } else if (off.none && kind === "lt" && fresh) {
      // Before its first term begins, no one holds it; after, the term has
      // begun and the roster lists no one yet (newOfficeWords).
      var words = newOfficeWords(code, kind, fresh, off);
      body = '<p class="gov-officer-note">' + KYC.escapeHtml(words.text) +
        (words.successor ? " First in line to succeed the governor until then: " +
          KYC.escapeHtml(off.successor.title) + " " + who(off.successor) + "." : "") + "</p>";
    } else if (off.none && kind === "lt") {
      body = '<p class="gov-officer-note">' + place + " has no lieutenant governor." +
        (off.successor ? " First in line to succeed the governor: " +
          KYC.escapeHtml(off.successor.title) + " " + who(off.successor) + "." : "") + "</p>";
    } else if (off.none) {
      body = '<p class="gov-officer-note">' + place + " has no secretary of state" +
        (off.electionChief ? "; the lieutenant governor's office runs its elections." : ".") + "</p>";
    } else if (off.notMember) {
      // NASS does not speak for an office that is not its member (rule 55);
      // why the office's own site did not confirm them is the pipeline's.
      body = '<p class="gov-officer-note">The National Association of Secretaries of State lists ' +
        who(off) + " as " + KYC.escapeHtml(off.title.toLowerCase()) + ", but the office is not " +
        "currently a member, so that listing does not speak for it. " +
        notConfirmed(off.website, off.officeRead, off.title.toLowerCase()) + "</p>";
    } else {
      var facts = [off.selection, off.electionChief ? "Chief election official" : "",
        off.listedBy ? "Party: a member of the " + off.listedBy : "",
        // A holder confirmed by hand where the association does not speak
        // for the office: the party is still only the association's listing.
        off.partyFrom ? "Party as the " + off.partyFrom + " lists it" : ""].filter(Boolean);
      var links = [off.website ? link(off.website, "Office") : "", off.office ? link(off.office, "Office") : "",
        off.bio ? link(off.bio, "Biography") : ""].filter(Boolean);
      var contact = [off.phone, off.email, off.address].filter(Boolean).map(KYC.escapeHtml);
      // A holder without a photograph keeps the photograph's column, an
      // empty circle, so the names line up down the card (STATEGOV-13).
      // The smaller copy this site made of a heavy one, or the photograph
      // itself (rule 101: KYC.photoAttrs).
      body = (off.photo ? '<img class="gov-officer-photo" ' + KYC.photoAttrs(off.photo, off.photoCopy) +
          ' alt="" width="40" height="40" loading="lazy" decoding="async">' : NO_PHOTO) +
        '<p class="gov-officer-name">' + who(off) + "</p>" +
        (off.title.toLowerCase() !== label.toLowerCase()
          ? '<p class="faint">' + KYC.escapeHtml(off.title) + "</p>" : "") +
        (facts.length ? '<p class="faint">' + KYC.escapeHtml(facts.join(" · ")) + "</p>" : "") +
        (links.length ? '<p class="gov-links">' + links.join(" · ") + "</p>" : "") +
        // The term the 2026 election chose has begun and the roster still
        // names a holder who was not on the ballot for it (the January sweep).
        (code ? pastTermNote(code, kind) : "") +
        // Confirmed from the office's own page, read by hand in a person's
        // browser because this site's automated read concluded nothing (each
        // entry says what its reader saw: overrides.OFFICERS_READ_BY_HAND),
        // or because the association does not speak for it (rule 57's words).
        (off.readByHand ? '<p class="faint gov-by-hand">' + link(off.readByHand.url, "The office's own page") +
          " names them, read by hand on " + KYC.escapeHtml(KYC.dayMonthYear(off.readByHand.read)) +
          ".</p>" : "") +
        (contact.length ? '<p class="faint gov-contact">' + contact.join(" · ") + "</p>" : "") +
        // The holder's other roles on this site (rule 105): Peggy Flanagan's
        // profile as Minnesota's Senate nominee.
        KYC.alsoHtml(off, { cls: "gov-officer-also" });
    }
    var pictured = body.indexOf("gov-officer-photo") !== -1;
    // The office's label carries the ballot mark, above the holder (rule 79).
    return '<li class="gov-officer' + (pictured ? "" : " gov-officer-text") + '">' +
      officeLine("gov-officer-role", label, mark) + (open || "") + body + (running || "") + "</li>";
  }

  /** The federal courts for a state: its district courts and the court of
   *  appeals, each linked to its page; with several districts, where to find
   *  which covers a county (the county pages, 28 U.S.C. 81-131). */
  function federalCourtsBlock(list, code) {
    if (!list || !list.length) return "";
    var districts = list.filter(function (c) { return !/Court of Appeals/.test(c[1]); });
    var appeals = list.filter(function (c) { return /Court of Appeals/.test(c[1]); });
    var a = function (c) {
      return '<a href="' + KYC.escapeAttr(KYC.siteRoot() + "courts/" + c[0] + ".html") + '">' +
        KYC.escapeHtml(c[1].replace(/^U\.S\. (District Court for the |Court of Appeals for the )/, "")) + "</a>";
    };
    return '<p class="panel-subhead">Federal courts</p>' +
      '<p class="gov-federal-courts">' + (districts.length > 1 ? "District courts: " : "District court: ") +
      districts.map(a).join(", ") + (appeals.length ? "; appeals go to the " + appeals.map(a).join(", ") : "") +
      ".</p>" + (districts.length > 1
        ? '<p class="faint">Which district covers a county is on <a href="' +
          KYC.escapeAttr(KYC.siteRoot() + "counties/" + code.toLowerCase() + ".html") +
          '">the county pages</a>, from 28 U.S.C. 81-131.</p>' : "");
  }

  /** A state's court of last resort: who sits on it, as the court lists
   * them, or why its roster could not be read. No party: a justice is not
   * a party's officeholder.
   *
   * The District's or a territory's own highest court (*court.own*,
   * courts.OWN_COURTS, rule 57) is headed by its own whole name, at
   * #highest-court, and said to be the place's own, in the place's own
   * words (rule 75) - never a federal court, which are listed after it.
   * Each member is shown under the title the court's own roster gives them
   * ("Jueza Presidenta"), never this site's translation, and its seats are
   * quoted from the words that give them, linked (rules 48 and 50). A
   * court no source gives a count of seats says how many the court lists,
   * and no count. *hasFederal*: the place's federal courts follow. */
  function courtBlock(court, code, hasFederal) {
    if (!court) return "";
    var own = !!court.own;
    var chiefTitle = own && court.chiefTitle ? court.chiefTitle : court.word === "judges"
      ? (/Criminal/.test(court.name) ? "Presiding Judge" : "Chief Judge") : "Chief Justice";
    var titles = (own && court.titles) || {};
    // The title shown beside a member: the court's own word for each where
    // its roster gives one; else the chief's alone.
    var titleOf = function (name) {
      if (own && titles[name]) return titles[name];
      return name === court.chief ? chiefTitle : "";
    };
    var about = court.chosen
      ? '<p class="faint">' + KYC.escapeHtml(court.word.charAt(0).toUpperCase() + court.word.slice(1)) +
        " are " + KYC.escapeHtml(court.chosen) + ". Term: " + KYC.escapeHtml(court.term) + ".</p>" : "";
    var body;
    if (court.unreadable) {
      body = '<p class="gov-officer-note">' + KYC.escapeHtml(court.unreadable) +
        ", so its members are not listed here." +
        (court.url ? " You can try " + link(court.url, "the court's own page") + " yourself." : "") + "</p>";
    } else {
      var members = court.members.slice().sort(function (a, b) {
        return (b === court.chief) - (a === court.chief);
      });
      var short = (court.seats || 0) - members.length;
      // A justice's photograph from the court's own pages (court_photos),
      // credited to the court and linked to the page it was read on.
      var photos = court.photos || {};
      var pictured = members.some(function (name) { return photos[name]; });
      // The court by its whole name: "Supreme Court" alone reads as the
      // nation's.
      var whose = court.name + (code ? " of " + KYC.stateName(code) : "");
      body = '<ul class="gov-court' + (pictured ? " gov-court-pictured" : "") + '">' +
        members.map(function (name) {
          var shot = photos[name];
          return '<li class="gov-court-member' + (pictured ? " gov-pictured" : "") + '">' +
            (!pictured ? ""
              : shot ? '<img class="gov-photo gov-court-photo" ' +
                KYC.photoAttrs(shot.photo, shot.photoCopy) +
                ' alt="" width="32" height="32" loading="lazy" decoding="async">'
              : NO_SMALL_PHOTO) +
            '<span class="gov-court-text"><span class="gov-court-name">' + KYC.escapeHtml(name) +
            (titleOf(name) ? ' <span class="faint">' + KYC.escapeHtml(titleOf(name)) + "</span>" : "") +
            "</span>" +
            (shot ? '<span class="gov-photo-credit"' + creditsAttr(shot.photo) + ">" +
              KYC.photoCreditHtml(KYC.copyCredit({ by: whose, page: shot.page }, shot.photo,
                shot.photoCopy)) + "</span>" : "") +
            "</span></li>";
        }).join("") + "</ul>" +
        '<p class="faint">' + (court.seats
          ? members.length + " of " + court.seats + " seats" +
            (short > 0 ? "; " + short + " with nobody listed by the court" : "")
          : members.length + " listed by the court") +
        (court.chief ? "" : "; the court lists no " + chiefTitle.toLowerCase()) + ". " +
        // A roster file says so before a tap starts a download.
        "From " + link(court.url, /\.pdf(?:[?#]|$)/i.test(court.url) ? "the court's roster (PDF)" : "the court's roster") +
        // Where the list came from, when it is not this week's read of the
        // page: a roster file's own date, or a page read by hand because
        // the site refuses automated reading (rule 57).
        (court.revised ? ", dated " + KYC.escapeHtml(KYC.dayMonthYear(court.revised)) : "") +
        (court.readOn ? ", read by hand on " + KYC.escapeHtml(KYC.dayMonthYear(court.readOn)) +
          ": the court's site refuses automated reading" : "") + ".</p>";
    }
    if (!own) {
      return '<p class="panel-subhead">' + KYC.escapeHtml(court.name) + "</p>" + about + body +
        (court.note ? '<p class="faint">' + KYC.escapeHtml(court.note) + "</p>" : "");
    }
    var seats = court.seats && court.seatsFrom
      ? '<p class="faint gov-court-seats">' + court.seats + " seats, by " +
        link(court.seatsFrom.url, court.seatsFrom.by) + ": “" + KYC.escapeHtml(court.seatsFrom.quote) + "”" +
        (court.seatsFrom.read ? " (read " + KYC.escapeHtml(KYC.dateWords(court.seatsFrom.read)) + ")" : "") +
        ".</p>" : "";
    return '<p class="panel-subhead" id="highest-court">' + KYC.escapeHtml(court.name) + "</p>" +
      '<p class="gov-court-own">' + KYC.escapeHtml(KYC.possessive(KYC.placeStart(code), "’")) +
      " own highest court" + (hasFederal ? ": it is not one of the federal courts listed below." : ".") +
      "</p>" + body + seats +
      (court.note ? '<p class="faint">' + KYC.escapeHtml(court.note) + "</p>" : "");
  }

  /** Where the race for governor's cards are, in a sentence: the state
   *  page's own section (*here*), or from any other page the state page's.
   *  "" where the governor is not on this ballot. */
  function racePointer(code, here) {
    if (!governorUp(code)) return "";
    return '<p class="gov-race-pointer">' + (after() ? "The candidates who were" : "The candidates") +
      " on the Nov 3, 2026 ballot for governor are under " +
      '<a class="state-jump" href="' + KYC.escapeAttr((here ? "" : KYC.stateUrl(code)) + "#governor-race") +
      '">' + KYC.escapeHtml(raceHeading(code)) + (here ? "" : " ›") + "</a>.</p>";
  }

  /** The District of Columbia: a mayor and a council, not a governor and a
   *  legislature, and of the four offices this site follows the one its own
   *  law elects, its attorney general, with the candidates the Board of
   *  Elections lists (ballot2026.DISTRICT), drawn by the rows a state's
   *  officers are (officerRow, rule 12). No roster read here names its
   *  holder, and the note says what is not covered, in the District's own
   *  words (rule 75): every page named the office among "the District's own
   *  contests ... which this site does not list". */
  function districtRender(code) {
    var d = district(code) || {};
    var html = '<p class="faint">The District of Columbia has an elected mayor and a council of 13, ' +
      "not a governor and legislature.</p>";
    var listed = ["lt", "ag", "sos"].filter(function (k) {
      var item = ballotItem(code, k);
      return !!(item && item.up && item.candidates);
    });
    // Its own highest court, the District of Columbia Court of Appeals
    // (courts.OWN_COURTS, rule 57), drawn as a state's is (courtBlock, rule
    // 12), and the federal courts for the District after it: the U.S. Court
    // of Appeals for the D.C. Circuit is another court.
    var court = d.court && d.court.own ? d.court : null;
    if (!listed.length && !court) return html;
    if (listed.length) {
      html += '<p class="panel-subhead">District officers</p><ul class="gov-officers">' +
        listed.map(function (k) {
          return officerRow(k, null, officeMark(code, k), ballotItem(code, k), "The District",
            openSeat(code, k), candidatesBlock(code, k), code);
        }).join("") + "</ul>";
    }
    html += '<p class="gov-note">' + (court
      ? (listed.length
        ? "The District of Columbia’s mayor and council, its courts other than its highest court, and " +
          "the holder of its office of attorney general, are not covered here: this site lists, for " +
          "the attorney general, the candidates on the Board of Elections’ list, and its highest " +
          "court, below."
        : "The District of Columbia’s mayor and council, and its courts other than its highest court, " +
          "are not covered here: this site lists its highest court, below.")
      : "The District of Columbia’s mayor, council and courts, and the holder of " +
        "its office of attorney general, are not covered here: this site lists, for the attorney " +
        "general, the candidates on the Board of Elections’ list.") + "</p>";
    var hasFederal = !!(d.federalCourts && d.federalCourts.length);
    if (court) html += courtBlock(court, code, hasFederal) + federalCourtsBlock(d.federalCourts, code);
    var sources = (listed.length ? "What is on the Nov 3 ballot: the Board of Elections, linked " +
      "from the mark. The candidates for the office on it: the Board’s list, named under the " +
      "office as the document it is." : "") + courtSource(court);
    return html + (sources ? '<p class="gov-sources faint">' + sources.replace(/^ /, "") + "</p>" : "");
  }

  /** Everything known about who runs one state, as HTML. *opts.links* adds
   * the links to its legislature and county pages. */
  function render(code, opts) {
    var s = state(code);
    if (!s && district(code)) return districtRender(code);
    if (!s) {
      return '<p class="faint">' + (code === "DC"
        ? "The District of Columbia has an elected mayor and a council of 13, not a governor and legislature."
        : "No governor is listed for " + KYC.escapeHtml(KYC.placeWords(code)) + ".") + "</p>";
    }
    // The governor's card, and the race for governor as cards under it; on
    // the state page the race has a section of its own among the 2026
    // races (*opts.raceApart*), and this says where it is. The map's panel
    // for another office (*opts.raceLink*) points to the state page's race
    // rather than pushing the office the reader chose a screen down (PR
    // #191 review).
    var html = governorCard(code, { here: !!(opts && opts.here) }) +
      (opts && opts.raceApart ? racePointer(code, true)
        : opts && opts.raceLink ? racePointer(code, false)
        : governorRace(code, { status: false }));
    var place = s.territory ? "The territory" : "The state";
    // An office on the ballot that no roster read here names a holder for
    // still lists who is running for it (officerRow): the Northern Mariana
    // Islands' attorney general, elected under its own constitution.
    var listedOnly = ["lt", "ag", "sos"].filter(function (k) {
      var item = ballotItem(code, k);
      return !s[k] && !!(item && item.up && item.candidates);
    });
    if (s.lt || s.ag || s.sos || listedOnly.length) {
      html += '<p class="panel-subhead">' + (s.territory ? "Territorial" : "Statewide") +
        ' officers</p><ul class="gov-officers">' +
        ["lt", "ag", "sos"].map(function (k) {
          return officerRow(k, s[k], officeMark(code, k), ballotItem(code, k), place, openSeat(code, k),
            candidatesBlock(code, k), code);
        }).join("") + "</ul>";
    }
    if (s.territory) {
      // Said, not left out without a word: a territory's legislature, its
      // attorney general and its courts are in none of the sources read here
      // - save an attorney general its own law elects (the Northern Mariana
      // Islands'), whose candidates the election office's list gives and
      // whose holder no roster read here names (kyc/ballot2026.py). The
      // place in its own words (rule 75): "The Northern Mariana Islands'".
      // Its own highest court, where the record holds one (courts.OWN_COURTS,
      // rule 57), is said apart from its other courts, which are not covered.
      var whose = KYC.possessive(KYC.placeWords(code));
      whose = whose.charAt(0).toUpperCase() + whose.slice(1);
      var ownCourt = !!(s.court && s.court.own);
      html += '<p class="gov-note">' + KYC.escapeHtml(whose) + (listedOnly.indexOf("ag") !== -1
        ? (ownCourt
          ? " legislature, its courts other than its highest court, and the holder of its office of " +
            "attorney general, are not covered here: this site lists the governor, the officers the " +
            "national associations of lieutenant governors and secretaries of state list, for the " +
            "attorney general, the candidates on the election office's list, and its highest court, below.</p>"
          : " legislature and courts, and the holder of its office of attorney general, are not covered " +
            "here: this site lists the governor, the officers the national associations of lieutenant " +
            "governors and secretaries of state list, and, for the attorney general, the candidates on " +
            "the election office's list.</p>")
        : (ownCourt
          ? " legislature, attorney general and courts other than its highest court are not covered " +
            "here: this site lists the governor, the officers the national associations of lieutenant " +
            "governors and secretaries of state list, and its highest court, below.</p>"
          : " legislature, attorney general and courts are not covered here: this site lists the " +
            "governor and the officers the national associations of lieutenant governors and " +
            "secretaries of state list.</p>"));
    }
    if (s.upper) {
      html += '<p class="panel-subhead">Legislature</p><ul class="gov-chambers">' +
        chamberRow(s.upper, code, chamberMark(code, "upper")) +
        (s.lower ? chamberRow(s.lower, code, chamberMark(code, "lower")) : "") + "</ul>" +
        (KYC.seatKey ? KYC.seatKey([s.upper, s.lower]) : "");
      // A coalition note is about the legislature its roster lists, and a
      // count is not stated from a roster known to be behind a new term
      // (rule 106).
      if (s.note && !lagging(s)) {
        html += '<p class="gov-note">' + KYC.escapeHtml(s.note) + " " +
          link(s.noteSource, "Legislature's roster") + "</p>";
      }
      var held = trifectaWithheld(code, s);
      html += '<p class="gov-trifecta">' + KYC.escapeHtml(held ? upperFirst(held)
        : trifectaText(s.trifecta)) + ".</p>";
    }
    var hasFederal = !!(s.federalCourts && s.federalCourts.length);
    html += courtBlock(s.court, code, hasFederal) + courtBlock(s.criminalCourt, code, hasFederal) +
      federalCourtsBlock(s.federalCourts, code);
    if (opts && opts.links && s.upper) {
      var lower = code.toLowerCase();
      html += '<p class="gov-pages">' +
        '<a class="sidebar-link" href="' + KYC.escapeAttr(KYC.siteRoot() + "legislature/" + lower + ".html") +
        '">Every district and member ›</a> ' +
        '<a class="sidebar-link" href="' + KYC.escapeAttr(KYC.siteRoot() + "counties/" + lower + ".html") +
        '">Counties and local governments ›</a></p>';
    }
    var ncsl = gd().sources.ncsl && gd().sources.ncsl[2];
    html += '<p class="gov-sources faint">Governor: ' + source("nga") + ". " +
      (s.lt ? "Lieutenant governor: " + source("nlga") + ". " : "") +
      (s.ag ? "Attorney general: the office's own site, with party from " + source("raga") +
        " or " + source("daga") + ". " : "") +
      (s.sos ? "Secretary of state: " + source("nass") + ". " : "") +
      (ballot(code) ? "What is on the Nov 3 ballot: each state's constitution, statutes and " +
        "election office, linked from each mark (checked " +
        KYC.escapeHtml(KYC.dateWords((gd().sources.ballot2026 || [])[2] || "")) + "). " +
        (["governor", "lt", "ag", "sos"].some(function (k) { return (ballotItem(code, k) || {}).candidates; })
          ? "The candidates for each office on it: an election office's list, named under the " +
            "office as the document it is. " : "") : "") +
      // Only which party holds each chamber is compared with NCSL; the seat
      // counts are Open States' own (stategov.filled_where_vacant reports
      // where the two counts part).
      (s.upper ? "Seats: " + source("openstates") + "." + (ncsl ? " Which party holds each chamber " +
        "is checked against " + source("ncsl") + "." : "") : "") +
      courtSource(s.court) + courtSource(s.criminalCourt) + photoSources(s) + "</p>";
    return html;
  }

  /** Whose each photograph on the card is (rule 87): the roster's
   *  association, or the office whose page it was taken from. The
   *  governor's card says whose its photograph is under it (governorCard). */
  function photoSources(s) {
    var rows = [];
    [["lieutenant governor", s.lt], ["attorney general", s.ag], ["secretary of state", s.sos]]
      .forEach(function (pair) {
        var off = pair[1] || {};
        // Only a row that draws its holder's photograph (officerRow's last
        // branch) credits one.
        var drawn = off.photo && !(off.disputed || off.unlisted || off.unconfirmed ||
          off.vacant || off.none || off.notMember);
        rows.push([pair[0], drawn && off.photoBy, off.photoPage,
          drawn && KYC.copyOf(off.photo, off.photoCopy), off.photo]);
      });
    // A smaller copy this site made of a heavy one says so, and links the
    // original (rule 101), as the credit line under a portrait does; the
    // note goes if the copy fails and the original is drawn
    // (KYC.retryOriginal removes every note naming that original).
    // Each clause names the photograph it credits, by the address its <img>
    // falls back to (KYC.photoHref of the original), so a photograph that
    // fails for good takes its credit with it (dropPhotoCredit, rule 87).
    var said = rows.filter(function (row) { return row[1]; }).map(function (row) {
      var copy = row[3];
      return '<span class="gov-photo-source"' + creditsAttr(row[4]) + ">" + KYC.escapeHtml(row[0].toLowerCase()) + ", " +
        (row[2] ? link(row[2], row[1]) : KYC.escapeHtml(row[1])) +
        (copy ? '<span class="photo-copy-note" data-copy-of="' + KYC.escapeAttr(copy.of) +
          '"> (a smaller copy made by this site of ' +
          link(copy.of, "the original file" +
            (copy.ofBytes ? " (" + KYC.weightWords(copy.ofBytes) + ")" : "")) + ")</span>"
          : "") + "</span>";
    });
    return said.length ? '<span class="gov-photo-sources">' + PHOTOGRAPHS + said.join("; ") + ".</span>" : "";
  }

  /* The words that open the list of photographs' credits. */
  var PHOTOGRAPHS = " Photographs: ";

  /** Does an <img> on the page still show the photograph at *address*,
   *  loaded or yet to load (as its original, or as a copy that falls back
   *  to it)? One that fails takes its own credit when it does. */
  function stillShown(address) {
    return Array.prototype.some.call(global.document.querySelectorAll("img"), function (img) {
      return img.getAttribute("src") === address || img.getAttribute("data-photo-original") === address;
    });
  }

  /** A photograph at *address* (as its <img> loads it, its original's
   *  address once a copy has given way, KYC.retryOriginal) that failed for
   *  good takes its credit with it (rule 87): *own*, the credit under the
   *  <img> that failed (a card's line, a candidate's or a justice's row,
   *  the overlay's header), always; and, once no other <img> on the page
   *  shows that photograph, every credit naming it wherever the page
   *  prints it (data-credits): any other credit line, and its clause in
   *  every list of sources, the clauses left keeping their "; " and the
   *  final ".", and a list with none left going, "Photographs:" with it.
   *  One helper for the governor's card, each candidate's card, the map
   *  panel's cards, the governor overlay's header (kyc-governor.js), every
   *  officer's photograph and every candidate's and justice's row (rule
   *  12); the caller has replaced or emptied the failed <img> first. */
  function dropPhotoCredit(address, own) {
    // A credit line goes; a slot that stays in the page to be filled again
    // (the overlay's, data-credit-slot) is hidden once it is empty.
    var drop = function (said) {
      var slot = said.parentNode;
      said.remove();
      if (slot && slot.hasAttribute && slot.hasAttribute("data-credit-slot") && !slot.textContent.trim()) {
        slot.hidden = true;
      }
    };
    if (own && own.parentNode) drop(own);
    if (!address || stillShown(address)) return;
    Array.prototype.forEach.call(global.document.querySelectorAll("[data-credits]"), function (said) {
      if (said.getAttribute("data-credits") === address && !said.classList.contains("gov-photo-source")) drop(said);
    });
    Array.prototype.forEach.call(global.document.querySelectorAll(".gov-photo-sources"), function (list) {
      var clauses = Array.prototype.slice.call(list.querySelectorAll(".gov-photo-source"));
      var left = clauses.filter(function (c) { return c.getAttribute("data-credits") !== address; });
      if (left.length === clauses.length) return;
      if (!left.length) {
        list.remove();
        return;
      }
      while (list.firstChild) list.removeChild(list.firstChild);
      list.appendChild(global.document.createTextNode(PHOTOGRAPHS));
      left.forEach(function (clause, i) {
        if (i) list.appendChild(global.document.createTextNode("; "));
        list.appendChild(clause);
      });
      list.appendChild(global.document.createTextNode("."));
    });
  }

  /** A court's line in the list of sources: whose roster, and the day it
   * was read - by the refresh, or by hand. */
  function courtSource(court) {
    var day = court && (court.readOn || court.read);
    if (!day || !court.members) return "";
    return " " + KYC.escapeHtml(court.name) + ": the court's own roster (" +
      (court.readOn ? "read by hand, " : "") + KYC.escapeHtml(KYC.dateWords(day)) + ").";
  }

  /* The empty circle a named officer's row shows without a photograph. */
  var NO_PHOTO = '<span class="gov-officer-photo gov-officer-nophoto" aria-hidden="true"></span>';
  /* The same, for a candidate or a justice in a list where others have one. */
  var NO_SMALL_PHOTO = '<span class="gov-photo gov-photo-none" aria-hidden="true"></span>';

  /* A photograph that fails to load (an NGA headshot, a candidate's, an
   * officer's, a justice's) leaves its card or row without one, not a
   * broken image, and its credit goes with it (dropPhotoCredit). Error
   * events do not bubble, so this listens on capture. */
  global.document.addEventListener("error", function (event) {
    var img = event.target;
    // A copy that fails falls back to its original first (rule 101).
    if (img && img.tagName === "IMG" && KYC.retryOriginal(img, event)) return;
    // Only the original has failed now: the address every credit of it
    // names (data-credits), whichever <img> on the page failed.
    var address = img && img.getAttribute && img.getAttribute("src");
    if (img && img.classList && img.classList.contains("gov-officer-photo")) {
      // The row keeps its column, as a holder never pictured does, and the
      // list of sources stops crediting a photograph not shown (rule 87).
      var holder = global.document.createElement("span");
      holder.className = "gov-officer-photo gov-officer-nophoto";
      holder.setAttribute("aria-hidden", "true");
      img.replaceWith(holder);
      dropPhotoCredit(address);
    } else if (img && img.classList && img.classList.contains("gov-photo")) {
      // A candidate's or a justice's: the circle stays, and so does no credit
      // for a photograph not shown.
      var none = global.document.createElement("span");
      none.className = "gov-photo gov-photo-none";
      none.setAttribute("aria-hidden", "true");
      var credit = img.parentNode && img.parentNode.querySelector(".gov-photo-credit");
      img.replaceWith(none);
      dropPhotoCredit(address, credit);
    } else if (img && img.classList && img.classList.contains("gov-portrait")) {
      // A governor's or a candidate's card (on a state page, the grid's
      // Governors view or the map's panel) keeps its empty circle, and no
      // credit for a photograph it does not show; an overlay's race-mate
      // thumbnail credits none of its own.
      var card = img.closest && img.closest(".gcard");
      var said = card && card.querySelector(".gcard-credit");
      var circle = global.document.createElement("span");
      circle.setAttribute("aria-hidden", "true");
      if (card) {
        circle.className = "gov-portrait-none";
        img.replaceWith(circle);
      } else if (img.classList.contains("race-mate-thumb")) {
        // The overlay's race-mate row keeps its column, as a candidate
        // never pictured does (kyc-governor.js mateRow).
        circle.className = "thumb-monogram";
        img.replaceWith(circle);
      } else {
        img.remove();
      }
      dropPhotoCredit(address, said);
    }
  }, true);

  /* The directory of legislatures (legislature/index.html): each listed
   * state's chambers, in the words of its state page. The list is plain
   * links without this. */
  function directory() {
    var drawn = [];
    Array.prototype.forEach.call(global.document.querySelectorAll("[data-facts]"), function (cell) {
      var s = state(cell.getAttribute("data-facts"));
      if (!s) return;
      var code = cell.getAttribute("data-facts");
      var chambers = [s.upper, s.lower].filter(Boolean);
      drawn = drawn.concat(chambers);
      cell.innerHTML = '<ul class="gov-chambers">' + chambers.map(function (c) {
        return chamberRow(c, code, "");
      }).join("") + "</ul>" +
        (s.legislature && code !== "NE"
          ? '<p class="faint">' + KYC.escapeHtml(upperFirst(lagging(s) ? withheld("legislature")
            : control(s.legislature))) + ".</p>" : "");
    });
    // One key for every strip in the list, above it.
    var list = global.document.querySelector("#legislatureDirectory .directory-list");
    if (list && drawn.length && KYC.seatKey) list.insertAdjacentHTML("beforebegin", KYC.seatKey(drawn));
  }

  KYC.ready(function () {
    if (global.document.getElementById("legislatureDirectory")) directory();
  });

  /** The offices on the state's ballot whose candidates its page lists, in
   *  words ("the attorney general and secretary of state"), or "". The
   *  sentence that says so named "the governor" in states that elect none
   *  (PR #109 review). */
  function listsCandidates(code, opts) {
    var offices = ["governor", "lt", "ag", "sos"].filter(function (k) {
      if (k === "governor" && opts && opts.governor === false) return false;
      var item = ballotItem(code, k);
      return !!(item && item.up && item.candidates);
    }).map(function (k) { return BALLOT_WORD[k]; });
    return offices.length ? "the " + andList(offices) : "";
  }

  /** Whether the election office's list of candidates for governor was
   *  read: the state page's race for governor lists them. */
  function governorListed(code) {
    var item = ballotItem(code, "governor");
    return !!(item && item.up && item.candidates);
  }

  /* ----------------------------------------------------------- at a glance */

  /** One chamber's seats as one bar: Republicans from the left, Democrats
   *  from the right, others between and a seat with nobody listed outlined
   *  (never "vacant", rule 51), a tick at half where parties hold seats. */
  function chamberBar(c) {
    var unlisted = Math.max(0, c.seats - (c.listed || 0));
    var parts = [["r", c.R], ["i", c.I], ["n", c.N], ["vacant", unlisted], ["d", c.D]]
      .filter(function (p) { return p[1] > 0; });
    var said = [["R", "Republican"], ["D", "Democratic"], ["I", "independent or third-party"],
      ["N", "nonpartisan"]].filter(function (p) { return c[p[0]]; })
      .map(function (p) { return c[p[0]] + " " + p[1]; });
    if (unlisted) said.push(unlisted + " with nobody listed");
    var partisan = !!(c.R || c.D || c.I);
    var label = c.title + ": " + c.seats + " seats, " + said.join(", ") + ".";
    return '<div class="bb-track glance-bar" role="img" aria-label="' + KYC.escapeAttr(label) +
      '" title="' + KYC.escapeAttr(label) + '">' + parts.map(function (p) {
        return '<span class="bb-seg bb-' + p[0] + '" style="width:' + (100 * p[1] / c.seats).toFixed(3) +
          '%"></span>';
      }).join("") + (partisan ? '<span class="bb-half" aria-hidden="true"></span>' : "") + "</div>";
  }

  function glanceChamber(c, code, which) {
    var b = ballot(code);
    var up = b && b.chambers[which];
    return '<li class="glance-chamber"><span class="glance-label">' + KYC.escapeHtml(c.title) + "</span>" +
      chamberBar(c) + '<span class="glance-facts">' + pills(c) +
      (c.seats - c.listed > 0 ? ' <span class="faint">· ' + (c.seats - c.listed) + " nobody listed</span>" : "") +
      (up && up.up ? ' <span class="faint">· ' + (up.up === up.seats ? "all" : up.up + " of " + up.seats) +
        " regular-election seats on the Nov 3, 2026 ballot</span>" : "") + "</span></li>";
  }

  function glanceCourt(court) {
    if (!court) return "";
    var word = court.word || "justices";
    return '<li><span class="glance-label">' + KYC.escapeHtml(court.name) + "</span>" +
      '<span class="glance-facts">' + (court.seats ? court.seats + " " + KYC.escapeHtml(word) : "") +
      (court.chosen ? (court.seats ? ", " : "") + KYC.escapeHtml(court.chosen) : "") +
      (court.term ? "; term: " + KYC.escapeHtml(court.term) : "") + "</span></li>";
  }

  /** The state's government at a glance (VISUALS-28): who holds the
   *  governorship, how each chamber's seats divide and whether one party
   *  holds all three, and the high court's size and how it is chosen,
   *  without a party (a justice is not a party's officeholder). The ballot
   *  mark is the office's, as everywhere (rule 79). Every detail is in the
   *  section under it, with its sources. "" for D.C. and anywhere not
   *  covered. */
  function glance(code) {
    var s = state(code);
    if (!s || !s.governor) return "";
    var gov = s.governor;
    var govUp = ballotItem(code, "governor");
    var exec = '<div class="glance-box"><p class="glance-kind">Executive</p>' +
      '<p class="glance-label">Governor' + (govUp && govUp.up
        ? ' <span class="glance-mark">This office ' + (after() ? "was" : "is") +
          " on the Nov 3, 2026 ballot</span>" : "") + "</p>" +
      // Whether the holder is running, in the section's own words (rule
      // 79): the mark above a governor's name with nothing beside it read
      // as "Brian Kemp is running" (PR #111 review).
      openSeat(code, "governor") +
      '<p class="glance-who">' + KYC.escapeHtml(gov.name) + ' <span class="party-' +
      KYC.escapeAttr(String(gov.partyKey || "i").toLowerCase()) + '">(' + KYC.escapeHtml(gov.party) +
      ")</span></p>" +
      // Once the governor's new term has begun, the roster's name is not
      // shown as who governs without the card's finding beside it (rule 105).
      (rosterBehind(code, "governor") ? '<p class="faint">' +
        KYC.escapeHtml(upperFirst(pastTermBrief(code, "governor"))) + ".</p>" : "") +
      (s.lt || s.ag || s.sos ? '<p class="faint">' + (s.territory ? "Territorial" : "Statewide") +
        " officers below.</p>" : "") + "</div>";
    var leg = '<div class="glance-box"><p class="glance-kind">Legislature</p>' + (s.upper
      ? '<ul class="glance-list">' + glanceChamber(s.upper, code, "upper") +
        (s.lower ? glanceChamber(s.lower, code, "lower") : "") + "</ul>" +
        // Neither the trifecta nor a coalition note is stated from a roster
        // that may be behind a new term (rule 106).
        (lagging(s) ? '<p class="glance-control">' + KYC.escapeHtml(withheld("trifecta", true)) + "</p>"
          : '<p class="glance-control">' + KYC.escapeHtml(trifectaWithheld(code, s, true) ||
              trifectaText(s.trifecta).split(":")[0]) + "</p>" +
            (s.legislature === "coalition" && s.note ? '<p class="faint">' + KYC.escapeHtml(s.note) + "</p>" : ""))
      : '<p class="faint">' + (s.territory ? "The territory’s legislature is not covered here."
        : "Not covered here.") + "</p>") + "</div>";
    var courts = s.court || s.criminalCourt
      ? '<ul class="glance-list">' + glanceCourt(s.court) + glanceCourt(s.criminalCourt) + "</ul>"
      : '<p class="faint">Not covered here.</p>';
    var bench = '<div class="glance-box"><p class="glance-kind">' +
      (s.criminalCourt ? "Highest courts" : "Highest court") + "</p>" + courts + "</div>";
    return '<div class="state-glance" role="group" aria-label="' +
      KYC.escapeAttr(KYC.possessive(KYC.stateName(code), "’") + " government at a glance") + '">' +
        exec + leg + bench + "</div>";
  }

  KYC.stategov = {
    modes: ["governor", "lt", "ag", "sos", "legislature", "trifecta", "governor2026"],
    ballotList: ballotList,
    ballotOffices: ballotOffices,
    listsCandidates: listsCandidates,
    // The office's ballot mark, holder line and candidates, as the state
    // page shows them, for the Your ballot page too (kyc-ballot.js, rule 12).
    ballotOf: ballot,
    termYears: termYears,
    withTermCite: withTermCite,
    officeMark: officeMark,
    openSeat: openSeat,
    termBegun: termBegun,
    beganWords: beganWords,
    pastTermText: pastTermText,
    pastTermBrief: pastTermBrief,
    pastTermNote: pastTermNote,
    newOfficeWords: newOfficeWords,
    candidatesBlock: candidatesBlock,
    // The governor's card and the race for governor as cards (rule 12):
    // the state pages, the map's panel and the grid's Governors view.
    governorCard: governorCard,
    governorRace: governorRace,
    governorRowWords: governorRowWords,
    // The overlay's parts (kyc-governor.js, rule 12): the list's heads and
    // source line, the race's odds id and block, the map's race panel.
    listParts: listParts,
    raceId: raceId,
    raceOdds: raceOdds,
    racePanel: racePanel,
    noGovernorRace: noGovernorRace,
    candidateBadge: candidateBadge,
    // Who was elected governor, as far as this site has checked it (rule
    // 107): the race's record, its sentence (text, or *html* with its
    // sources linked), the line with the official results, and a person's
    // badge in it - one set of words for every surface (rule 12).
    resultOf: resultOf,
    resultSentence: resultSentence,
    resultLine: resultLine,
    resultBadgeSpec: resultBadgeSpec,
    resultWhat: resultWhat,
    cardPhoto: cardPhoto,
    // One way a photograph that failed takes its credit with it (rule 87),
    // for the overlay's header as for the cards (kyc-governor.js).
    dropPhotoCredit: dropPhotoCredit,
    governorUp: governorUp,
    governorListed: governorListed,
    governorOf: governorOf,
    raceHeading: raceHeading,
    racePointer: racePointer,
    loaded: function () { return !!global.kycStateGov; },
    codes: function () { return Object.keys(gd().states); },
    titles: TITLES,
    state: state,
    // The District's own record, its attorney general on the 2026 ballot
    // (the search's answers and the grid's index, kyc-search.js,
    // kyc-directory.js): never a state's, which holds a governor.
    district: district,
    look: look,
    legend: legend,
    badge: badge,
    render: render,
    glance: glance,
  };
})(window);
