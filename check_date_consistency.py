#!/usr/bin/env python3
"""Check that every Month YYYY freshness stamp on a page agrees with the page itself.

Replaces check_title_freshness.py, which only looked at <title>. Looking at the
title alone produced the failure mode this script exists to catch: the title got
bumped to the new month to clear the gate while the meta description, og/twitter
tags, JSON-LD headline, H1, and dateModified all stayed behind. Search results
show the description, so the bump bought nothing and the page ended up claiming
two different months at once.

Rules
-----
ERROR  A stamp is NEWER than the month in JSON-LD dateModified. A page cannot
       claim a currency month it was never edited in. This is the false-freshness
       case and it blocks the merge under --strict.
ERROR  The <title> stamp disagrees with the <h1> stamp or the og:title stamp.
WARN   The <title> or <h1> stamp is OLDER than the dateModified month. The page
       was edited but the stamp did not move. Warn only: the stamp may be
       referring to an event rather than to currency.
ERROR  The byline stamp is not in the "Last updated: <date>" form. Added
       2026-10-24 after 22 pages were found carrying "Published June 11, 2026 ·
       Updated October 4, 2026" in plain text. Two things went wrong at once:
       Bing and Yahoo print the first date they find, so a status page updated
       in October showed a June date in the result; and BYLINE below only
       matched "Last updated:", so on those 22 pages the byline check matched
       nothing and the page passed with its stamp never read. The 22 were
       converted the same day, and the rule then found two more ("Published:
       April 28, 2026" on the Law360 page, "Updated July 13, 2026" on
       where-does-my-lawsuit-stand), converted with them. This rule stops the
       form coming back. Accepts "Last updated" with a qualifier and the
       Spanish "Última actualización:". Not time-dependent, so it runs
       under --strict.
ERROR  The two visible "Last Updated" stamps disagree with each other. A page
       carries one under the byline and a second in the article-meta footer,
       and nothing tied them together, so editing one and not the other left
       the page showing a reader two different dates.
ERROR  A visible stamp is NEWER than dateModified. Same false-freshness case as
       above, in the one place a reader actually looks.
WARN   A visible stamp is OLDER than dateModified. The page was edited and that
       stamp did not move.
ERROR  The body describes an event, in past tense, dated AFTER dateModified.
       The page reports a ruling it claims to predate: it was edited after that
       ruling and the stamp was not rolled (house-ncaa-settlement-update,
       10/4/26: three October docket events under a September 16 stamp, every
       stamp on the page agreeing with every other). Not time-dependent, so it
       runs under --strict.
WARN   The body cites a scheduled date (set for, due, runs to) that is AFTER
       dateModified and has now passed. The page was right when written and the
       calendar moved past it; nothing on the page says what happened.
       Time-dependent like the calendar rule, so off under --strict.
       "Passed" means the whole day is over on the editor's clock
       (America/Bogota). Fixed 2026-11-02: the rule used the runner's UTC date
       and counted the day itself as passed, so at 10pm Bogota on November 2 it
       reported a November 3 reply deadline as already past. A date warns from
       the day after it, local time.
WARN   The <title> stamp is OLDER than the month the check is running in, even
       though the page is internally consistent. This is the case the
       dateModified comparison cannot see: a page edited in July and stamped
       July agrees with itself forever, and silently keeps claiming July in
       August. Searchers type the month ("bard hernia mesh lawsuit update july
       2026"), so a title promising a month that has passed reads as abandoned.
       Warn only, and never on a PR: the stamp goes stale by the calendar
       turning over, not by anything the commit did.

ERROR  (pull requests only, with --base <ref>) The page's body text changed
       against the base branch and dateModified did not move. Added 2026-10-05
       after a day of readability and CTA edits shipped across 24 pages with
       every stamp left where it was; nothing here caught it, because every
       other rule compares a page against itself and a page edited without a
       bump still agrees with itself. Body text is what body_text() returns:
       prose inside <main>, with scripts, nav, footer and the stamp lines
       removed, so a sitewide script or footer change does not trip it. A
       template change inside <main> that must not count as an edit goes in a
       PR titled with [skip lastmod], which the workflow honours by leaving
       --base off.
       A link put around words already on the page is not a change of text.

       Same-day exception, added 2026-11-02 after a second PFAS edit on the
       day it was already stamped failed the gate: when the unchanged
       dateModified is today's date, the page cannot be dated any later, so the
       rule prints a NOTE and passes instead of erroring. "Today" is checked in
       both UTC (the runner's clock) and America/Bogota (the editor's clock),
       so an evening edit stamped with the local date still counts. A stamp
       from any earlier day still errors.

Update pages (added 2026-11-09)
-------------------------------
A page is an update page when it carries a dev-list (the dated-entries block the
status board, the homepage strip and the weekly email read) or an li:status meta.
These rules keep that block readable by the generators and keep the page in one
layout as news keeps arriving: "Where it stands now" rewritten in place, the
dated entries, standing explainer sections, what to watch. News goes in as an
entry plus a status rewrite, never as a new H2.

ERROR  A dev-list entry has no <time datetime="YYYY-MM-DD">, two entries share
       an id, the entries are not newest first, or an entry's data-kind is not
       one of KINDS. The status board and the weekly email sort and label by
       these fields.
WARN   An entry's id date and its <time> date disagree. Warn only: the id is a
       public anchor, so the fix is usually the <time>, not the id.
ERROR  A dev-list entry is dated after dateModified. The page reports an event
       it claims to predate.
ERROR  An in-page link (href="#...") inside <main> points at an id the page
       does not have. Catches a "More" link left behind when a detail box is
       cut.
ERROR  li:next is present but not in the "YYYY-MM-DD|what" form.
WARN   The <title> carries a month stamp and no dev-list entry is dated in that
       month. The convention is that a month stamp means the docket moved; an
       edit with no court news (a CTA rewrite, a Congress section) moves
       dateModified but is not a reason to claim the month. Either add the
       entry the edit was about or de-stamp. Warn only until month_roll.py's
       stamp/restamp key on the same test (MONTH_NEEDS_ENTRY below).
WARN   li:next is missing on a page whose status is not closed, or its date is
       before dateModified (the page was edited after that date and "next"
       was not moved). With the calendar rule on, also when the date has
       passed on the editor's clock.
WARN   The page has li:status but no dev-list.
WARN   The section holding the dev-list (its H2 to the next H2) runs over
       DEV_SECTION_MAX words. The weekly email signup box (LI-SIGNUP, written
       by add_signup_boxes.py) is left out of the count, changed 2026-12-07:
       it sits inside that section on 21 pages and added 130 to 136 words of
       form text to each count. The talc updates page read 1,094 words with
       it and 963 without, so the warning asked for entries to be cut when
       only the box had pushed the section over.
WARN   Detail boxes (id="dev-...-detail") for entries more than DETAIL_DAYS
       days older than dateModified. Keep the one-line entry and its id; cut
       the box and its "More" link.
WARN   An H2 is named for a single event ("Latest: ...", "X Sues Y",
       "What Happened in August 2026"). That news belongs in an entry and in
       the status section.
WARN   A second chronology: an H2 named "Timeline" on a page with a dev-list.
WARN   More than one "Where ... Stand(s)/Sits" status H2. One status section,
       rewritten in place, with H3s for separate tracks if needed.
WARN   A Key Takeaways box with more than TAKEAWAYS_MAX bullets. The box sits
       above the status section, so every extra bullet pushes "where it
       stands" further down a phone screen, and the same facts are already
       in the sections below. Keep the status, the next date and who it
       covers.
WARN   More than STRIP_MAX words stand between the <h1> and the hero action
       strip (the case review buttons). Added 2026-11-25. News goes in above
       the buttons one paragraph at a time and nothing counted it: the hair
       relaxer page had 188 words above them on October 25 and 361 a month
       later, when the AFFF, Ozempic and talc update pages had 175, 117 and
       97. Over the 28 days to November 24, 3.6% of sessions on the hair
       relaxer page clicked through to a form, against 7.6%, 8.2% and 4.8%
       on those three. The fix is in the text above the buttons: rewrite
       the opening in place, merge paragraphs, or move one below the strip.
       The strip itself (buttons, links, slots, note) is never edited to
       clear this warning. Pages in STRIP_EXEMPT are the four case guides
       fold_update_tops.py leaves with their boxes open.

WARN   No heading or FAQ question answers one of the three things readers
       search by name: what a case could pay, who can still file, and the
       deadline to file (READER_QUESTIONS below). Added 2026-12-03. An
       update page reports the court and can go months without saying any
       of the three. The Suboxone update page did for eight weeks: Yahoo's
       related searches on its update query were payout per person,
       deadline and who can still join, the page had no heading for any of
       them, and Bing showed it 26 times in 28 days while the other update
       pages averaged over a thousand. The fix is a short section per
       missing question, sourced from the case's main page FAQ. Only
       headings and FAQ questions count, since a search engine and an AI
       answer both read those first.

LAYOUT_EXEMPT pages get the entry and link rules only, as warnings
(openai-lawsuits is a hub whose Recent Developments list doubles as the AI
litigation's dev-list, with month-only entries the board skips on purpose).

Historical references are safe by construction. "the May 2025 ruling" in a page
modified in 2026 is older than dateModified, so it never errors.

Fields scanned: <title>, og:title, twitter:title, meta description,
og:description, twitter:description, first <h1>, both visible "Last Updated"
byline stamps, and the headline/description
of any JSON-LD node that carries its own dateModified. Headlines inside an
ItemList on a listing page are ignored, since they date other articles.

Usage
-----
    python3 check_date_consistency.py            # report, exit 0
    python3 check_date_consistency.py --strict   # exit 1 on any ERROR
    python3 check_date_consistency.py --strict --base origin/main
                                                 # also fail a changed page whose
                                                 # dateModified did not move
    python3 check_date_consistency.py --path .   # scan root (default .)
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

MONTHS = {m: i + 1 for i, m in enumerate([
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
])}
NAMES = {v: k for k, v in MONTHS.items()}
STAMP = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(20\d{2})\b")

TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)
META = re.compile(r"<meta\b[^>]*>", re.S | re.I)
ATTR = re.compile(r'(\w[\w:-]*)\s*=\s*"([^"]*)"', re.S)
LD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
TAGS = re.compile(r"<[^>]+>")

# Visible "Last Updated" stamps. These use "Month D, YYYY" rather than the bare
# "Month YYYY" the STAMP pattern looks for, so STAMP cannot see them at all.
#
# Both patterns tolerate markup between the label and the date. Six pages wrap
# the stamp in a <time> element (afff, depo-provera, ozempic, roundup, talcum and
# tylenol updates pages). The old BYLINE capture was [^<]+?, which stops at the
# "<" of <time>, and the old FOOTER required the date to follow </strong> with
# nothing in between. On those six pages BOTH visible checks silently matched
# nothing, so the page reported clean without either stamp ever being read.
# WRAP allows any run of tags before the date while still anchoring on a real
# date, so a missing stamp stays a miss rather than a runaway capture.
FULLDATE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s*(20\d{2})\b")
WRAP = r'(?:<[^>]+>\s*)*'
DATETEXT = r'([A-Za-z]+\s+\d{1,2},\s*20\d{2})'
BYLINE = re.compile(
    r'<p class="article-date">\s*Last updated:\s*' + WRAP + DATETEXT,
    re.S | re.I)
FOOTER = re.compile(
    r'<strong>\s*Last Updated:\s*</strong>\s*' + WRAP + DATETEXT,
    re.S | re.I)


# Body dates. Everything above reads the stamps and the metadata. None of it
# reads the prose, so a page can narrate an October ruling under September
# stamps and pass clean. The body scan takes <main>, drops script/style/nav/
# footer blocks and the two visible stamps, then reads the sentence around each
# "Month D, YYYY" date that falls after dateModified.
#
# Which tier a hit lands in depends on the words in that sentence. Scheduling
# language wins over past tense when both appear, because "trial now begins
# October 26" is a schedule even though "reset" sits earlier in the paragraph.
# A sentence with neither is reported as a WARN so a reader can decide; the
# scan classifies, it does not adjudicate.
MAIN = re.compile(r"<main\b.*?</main>", re.S | re.I)
DROP = re.compile(r"<(script|style|nav|footer|noscript)\b.*?</\1>", re.S | re.I)
ARTICLE_DATE = re.compile(r'<p class="article-date">.*?</p>', re.S | re.I)
# Labels the form rule accepts without reading a date: the English label with a
# qualifier ("Last updated and medically reviewed:") and the Spanish pages'
# label, whose "13 de agosto de 2026" DATETEXT cannot parse. Those pages are
# in the right form; this script just does not read their dates yet.
ACCEPTED_LABEL = re.compile(
    r'<p class="article-date">\s*(?:Last updated[^:<]*:|Última actualización:)', re.S | re.I)
# The old byline form. Read only so the comparisons below still run on a page
# that carries it; the page is reported as an error for carrying it at all.
OLD_BYLINE = re.compile(
    r'<p class="article-date">\s*Published:?\s*' + WRAP + DATETEXT +
    r'(?:.*?(?:Last\s+)?[Uu]pdated:?\s*' + WRAP + DATETEXT + r')?\s*(?:<[^>]+>\s*)*</p>',
    re.S)
SCHED = re.compile(
    r"\b(set for|is set|was set|were set|are set|set to|scheduled|expected|"
    r"runs? to|due|deadline|will|would|tentatively|through|until|by|"
    r"starts?|begins?|closes?|opens?|hears?|takes? up)\b", re.I)
PAST = re.compile(
    r"\b(filed|ruled|denied|granted|ordered|held|overruled|signed|issued|"
    r"entered|reset|dismissed|withdrew|withdrawn|served|sued|announced|argued|"
    r"refused|rejected|affirmed|reversed|vacated|approved|adopted|certified|"
    r"settled|paid|reported|released|published|appealed|asked|sought|barred|"
    r"blocked|found|came|went|ended|opposed|tied|cut|turned down|stepped in)\b",
    re.I)
# Prose states a year once and drops it: "On September 16, 2026, Judge Boyle
# reset them. Mousser now begins October 26." A yearless date is read in the
# dateModified year. If that lands more than YEARLESS_WINDOW days after the
# stamp it is taken as last year's date and ignored: an unstamped edit is
# weeks behind its stamp, not most of a year, and a January page saying
# "October 2" means the October before. Carrying the year forward from the
# previous full date was tried and rejected: one "September 7, 2027" trial
# date pulled every later yearless date on the page into 2027.
# Capitalised month only, so "may 30 days" is not a date.
YEARLESS_WINDOW = 120
MONTHDAY = re.compile(
    r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b(?!,?\s*20\d{2})(?!\d)")
# A document dated after the stamp is the same failure as an event dated after
# it: nobody cites an October 2 status report in a September 16 edit. The date
# sits directly in front of the document noun ("October 2, 2026 joint status
# report"), so CITES is matched against the text right after the date, not the
# whole sentence. "The order puts the records in their hands on October 30" is
# a schedule and must not land here.
CITES = re.compile(
    r"^\s*,?\s*(?:joint\s+)?(?:status\s+|case\s+management\s+|minute\s+)?"
    r"(report|order|ruling|opinion|filing|letter|notice|entry|transcript|"
    r"complaint|motion|brief|decision)\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def text(raw):
    return " ".join(TAGS.sub(" ", raw or "").split())


def body_text(html):
    """Prose a reader sees, with the stamps and non-content blocks removed."""
    m = MAIN.search(html)
    raw = m.group(0) if m else html
    raw = DROP.sub(" ", raw)
    raw = ARTICLE_DATE.sub(" ", raw)
    raw = FOOTER.sub(" ", raw)
    # A link around words already there is not new text. Every other tag becomes a space, so a
    # link before a comma or period used to read as a change (12/23/26, the internal links batch).
    raw = re.sub(r"</?a\b[^>]*>", "", raw, flags=re.I)
    return text(raw)


def body_dates(html, dm_full, today_ymd):
    """Classify body dates after dateModified. Returns (errors, warnings)."""
    errors, warnings = [], []
    if not dm_full:
        return errors, warnings
    prose = body_text(html)
    sentences = SENTENCE.split(prose)
    seen = set()
    dm_dt = datetime(*dm_full)
    for sent in sentences:
        found = []
        for m in FULLDATE.finditer(sent):
            found.append((m.start(), int(m.group(3)), MONTHS[m.group(1)],
                          int(m.group(2)), m.group(0)))
        for m in MONTHDAY.finditer(sent):
            found.append((m.start(), None, MONTHS[m.group(1)],
                          int(m.group(2)), m.group(0)))
        for start, y, mo, d, raw in sorted(found):
            after = sent[start + len(raw):]
            yearless = y is None
            if yearless:
                y = dm_full[0]
            ymd = (y, mo, d)
            try:
                dt = datetime(*ymd)
            except ValueError:
                continue
            if ymd <= dm_full:
                continue
            if yearless and (dt - dm_dt).days > YEARLESS_WINDOW:
                continue
            if ymd in seen:
                continue
            seen.add(ymd)
            dm_raw = "%04d-%02d-%02d" % dm_full
            if SCHED.search(sent):
                if today_ymd and ymd < today_ymd:
                    warnings.append(
                        f"body says something was scheduled for {raw}; that date "
                        f"has passed and the page has not been updated since "
                        f"{dm_raw}")
            elif PAST.search(sent) or CITES.search(after):
                errors.append(
                    f"body describes an event or document dated {raw} but "
                    f"dateModified is {dm_raw} — the page was edited after that "
                    f"date and the stamp was not rolled")
            elif today_ymd and ymd < today_ymd:
                warnings.append(
                    f"body cites {raw}, after dateModified {dm_raw} — check "
                    f"whether this is a past event or a schedule")
    return errors, warnings


def stamps(value):
    """Return list of (year, month) found in a string."""
    return [(int(y), MONTHS[m]) for m, y in STAMP.findall(value or "")]


def label(ym):
    return f"{NAMES[ym[1]]} {ym[0]}"


def metas(html):
    """Map of meta name/property -> content."""
    out = {}
    for tag in META.findall(html):
        attrs = dict(ATTR.findall(tag))
        key = attrs.get("name") or attrs.get("property")
        if key and "content" in attrs:
            out.setdefault(key.lower(), attrs["content"])
    return out


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def jsonld(html):
    """Return (date_modified, [(field, value), ...]) from JSON-LD blocks."""
    modified = None
    fields = []
    for block in LD.findall(html):
        try:
            data = json.loads(block)
        except (ValueError, TypeError):
            continue
        for node in walk(data):
            if not isinstance(node, dict):
                continue
            dm = node.get("dateModified")
            if isinstance(dm, str) and not modified:
                modified = dm
            # Only read headline/description off the node that actually dates
            # itself. Listing pages carry an ItemList of other articles, and
            # those headlines describe their own months, not this page's.
            if not isinstance(dm, str):
                continue
            for key in ("headline", "description"):
                val = node.get(key)
                if isinstance(val, str):
                    fields.append((f"ld:{key}", val))
    return modified, fields


def full_date(value):
    """Return (year, month, day) from a 'Month D, YYYY' string, or None."""
    m = FULLDATE.search(value or "")
    if not m:
        return None
    return (int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))


def modified_ymd(value):
    """Return (year, month, day) from an ISO dateModified, or None."""
    if not value:
        return None
    m = re.match(r"(20\d{2})-(\d{2})-(\d{2})", value)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def modified_ym(value):
    if not value:
        return None
    m = re.match(r"(20\d{2})-(\d{2})", value)
    return (int(m.group(1)), int(m.group(2))) if m else None


def scan(path, now_ym=None, today_ymd=None):
    html = path.read_text(encoding="utf-8", errors="ignore")
    m = TITLE.search(html)
    if not m:
        return [], []
    title = text(m.group(1))
    h1m = H1.search(html)
    h1 = text(h1m.group(1)) if h1m else ""
    mt = metas(html)
    dm_raw, ld_fields = jsonld(html)
    dm = modified_ym(dm_raw)
    dm_full = modified_ymd(dm_raw)

    fields = [("title", title), ("h1", h1)]
    for key in ("description", "og:title", "og:description",
                "twitter:title", "twitter:description"):
        if key in mt:
            fields.append((key, mt[key]))
    fields.extend(ld_fields)

    errors, warnings = [], []

    if dm:
        for name, value in fields:
            for ym in stamps(value):
                if ym > dm:
                    errors.append(
                        f"{name} claims {label(ym)} but dateModified is "
                        f"{dm_raw} ({label(dm)})"
                    )

    t_stamps = stamps(title)
    if t_stamps:
        newest = max(t_stamps)
        for name, value in (("h1", h1), ("og:title", mt.get("og:title", ""))):
            other = stamps(value)
            if other and max(other) != newest:
                errors.append(
                    f"title says {label(newest)} but {name} says "
                    f"{label(max(other))}"
                )
        if dm and newest < dm:
            warnings.append(
                f"title stamp {label(newest)} is older than dateModified "
                f"{dm_raw} — page was edited, stamp was not"
            )
        if now_ym and newest < now_ym:
            months = (now_ym[0] - newest[0]) * 12 + (now_ym[1] - newest[1])
            warnings.append(
                f"title stamp {label(newest)} is {months} month"
                f"{'s' if months != 1 else ''} behind the current month "
                f"({label(now_ym)}) — the page still reads as current to the "
                f"checker but not to a searcher"
            )
    # Visible byline stamps. These are the only dates a reader actually sees,
    # and they sit outside every field above: one under the byline, a second in
    # the article-meta footer. Nothing tied the two to each other or to
    # dateModified, so a page could be genuinely updated, have its byline moved,
    # and keep telling readers a date months behind in the footer.
    visible = []
    for name, rx in (("byline", BYLINE), ("footer", FOOTER)):
        vm = rx.search(html)
        if not vm:
            continue
        raw = text(vm.group(1))
        ymd = full_date(raw)
        if ymd:
            visible.append((name, ymd, raw))

    # The byline stamp must be the "Last updated:" form. A page with an
    # article-date paragraph that BYLINE could not read is carrying some other
    # form, and the first date in it is what search engines print.
    if ARTICLE_DATE.search(html) and not BYLINE.search(html) \
            and not ACCEPTED_LABEL.search(html):
        om = OLD_BYLINE.search(html)
        shown = text(ARTICLE_DATE.search(html).group(0))
        errors.append(
            f"byline stamp is not in the 'Last updated: <date>' form "
            f"(page shows \"{shown}\") — search results print the first date "
            f"they find, and this check cannot read the update date from it"
        )
        if om and om.group(2):
            raw = text(om.group(2))
            ymd = full_date(raw)
            if ymd:
                visible.insert(0, ("byline", ymd, raw))

    if len(visible) == 2 and visible[0][1] != visible[1][1]:
        errors.append(
            f"byline says {visible[0][2]} but footer says {visible[1][2]} — "
            f"two different visible Last Updated dates on one page"
        )

    if dm_full:
        for name, ymd, raw in visible:
            if ymd > dm_full:
                errors.append(
                    f"{name} stamp {raw} is newer than dateModified {dm_raw} — "
                    f"the page shows a date it was never edited on"
                )
            elif ymd < dm_full:
                warnings.append(
                    f"{name} stamp {raw} is older than dateModified {dm_raw} — "
                    f"page was edited, stamp was not"
                )

    h_stamps = stamps(h1)
    if h_stamps and dm and max(h_stamps) < dm and not t_stamps:
        warnings.append(
            f"h1 stamp {label(max(h_stamps))} is older than dateModified {dm_raw}"
        )

    b_err, b_warn = body_dates(html, dm_full, today_ymd)
    errors.extend(b_err)
    warnings.extend(b_warn)

    u_err, u_warn = update_page(path, html, title, dm_raw, mt, today_ymd)
    errors.extend(u_err)
    warnings.extend(u_warn)

    return errors, warnings


# ---------------------------------------------------------------- update pages
KINDS = {"order", "ruling", "settlement", "filing", "trial", "verdict", "count",
         "deadline", "hearing", "congress", "other"}
DEV_SECTION_MAX = 1000
# Generated signup box, left out of the dev-list section count (see the docstring).
SIGNUP_BLOCK = re.compile(r"<!--\s*LI-SIGNUP:BEGIN\s*-->.*?<!--\s*LI-SIGNUP:END\s*-->", re.S)
DETAIL_DAYS = 90
TAKEAWAYS_MAX = 4
# "warn" today. Set to "error" once month_roll.py stamp/restamp require an
# entry in the month, so the gate and the stamper agree.
MONTH_NEEDS_ENTRY = "warn"
LAYOUT_EXEMPT = {"openai-lawsuits"}
# Words allowed between the <h1> and the hero action strip on an update page.
STRIP_MAX = 200
# The case guides on the status board keep their reference boxes open above the
# strip (SKIP in fold_update_tops.py), so their count is not news creep.
STRIP_EXEMPT = {"character-ai-lawsuit", "roblox-lawsuit",
                "camp-lejeune-water-contamination-lawsuit", "baby-food-lawsuit-settlement"}
STRIP_DIV = re.compile(r'<div\b[^>]*class="[^"]*\bhero-action-strip\b', re.I)
# What a reader asks an update page by name. A heading (h2, h3, summary) or a FAQPage
# question has to match each one.
READER_QUESTIONS = (
    ("what a case could pay", re.compile(r"how much|pay ?outs?\b|per person|\bpays?\b|\bpaid\b|worth|compensation", re.I)),
    ("who can still file", re.compile(r"qualif|who can|who may|still file|too late|eligib|"
                                      r"can (?:you|i) (?:still )?(?:file|sue|join)", re.I)),
    ("the deadline to file", re.compile(r"deadline|time limit|statute of limitations|how long do", re.I)),
)
QUESTION_HEAD = re.compile(r"<(h2|h3|summary)\b[^>]*>(.*?)</\1\s*>", re.S | re.I)
QUESTION_FAQ = re.compile(r'"@type"\s*:\s*"Question"\s*,\s*"name"\s*:\s*"([^"]+)"')

DEV_UL = re.compile(r'<ul\b[^>]*class="[^"]*\bdev-list\b[^"]*"[^>]*>(.*?)</ul>', re.S | re.I)
DEV_LI = re.compile(r"<li\b([^>]*)>(.*?)(?=<li\b|$)", re.S | re.I)
H2_ALL = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.S | re.I)
EVENT_H2 = re.compile(
    r"^(latest\b|what happened in\b|"
    r"[A-Z][\w.&'’ -]{1,40}? (sues|settles|settle|wins|loses|files|drops)\b)",
    re.I)
STATUS_H2 = re.compile(r"^where\b.*\b(stands?|sits?)\b", re.I)
TAKEAWAYS = re.compile(
    r'<div\b[^>]*class="[^"]*\binfo-box\b[^"]*"[^>]*>\s*<(strong|h[2-4])\b[^>]*>\s*'
    r"Key Takeaways:?\s*</\1>", re.I)


def _iso(value):
    m = re.match(r"(20\d{2})-(\d{2})-(\d{2})$", value or "")
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _words(raw):
    return len(text(DROP.sub(" ", raw)).split())


def update_page(path, html, title, dm_raw, mt, today_ymd=None):
    """Rules for update pages. Returns (errors, warnings); ([], []) elsewhere."""
    ul = DEV_UL.search(html)
    status = mt.get("li:status")
    if not ul and status is None:
        return [], []
    errors, warnings = [], []
    slug = path.stem
    layout = slug not in LAYOUT_EXEMPT
    dm = _iso((dm_raw or "")[:10])

    entries = []
    if ul:
        seen = set()
        for attrs, body in DEV_LI.findall(ul.group(1)):
            i = re.search(r'\bid="([^"]+)"', attrs)
            eid = i.group(1) if i else "(no id)"
            if i and eid in seen:
                errors.append(f"dev-list entry id {eid} is used twice")
            seen.add(eid)
            t = re.search(r'<time\b[^>]*datetime="([^"]+)"', body)
            when = _iso(t.group(1)[:10]) if t else None
            if not when:
                errors.append(f"dev-list entry {eid}: no <time datetime=\"YYYY-MM-DD\">")
                continue
            iso = when.strftime("%Y-%m-%d")
            idd = re.match(r"dev-(\d{4}-\d{2}-\d{2})", eid)
            if not idd:
                errors.append(f"dev-list entry {eid}: id is not dev-YYYY-MM-DD-slug")
            elif idd.group(1) != iso:
                # Warn, not error: the id is a public anchor (board, homepage strip,
                # weekly email link to it), so renaming it breaks links. Check which
                # date is right; fix the <time> if the id is the true one.
                warnings.append(f"dev-list entry {eid}: id date {idd.group(1)} but <time> says {iso}")
            k = re.search(r'data-kind="([^"]*)"', attrs)
            if not k or k.group(1) not in KINDS:
                errors.append(f"dev-list entry {eid}: data-kind "
                              f"{k.group(1)!r} is not one of {', '.join(sorted(KINDS))}"
                              if k else f"dev-list entry {eid}: no data-kind")
            if dm and when > dm:
                errors.append(f"dev-list entry {eid} is dated {iso}, after dateModified {dm_raw}")
            entries.append((iso, eid))
        dates = [e[0] for e in entries]
        if dates != sorted(dates, reverse=True):
            errors.append("dev-list entries are not newest first")

    main = MAIN.search(html)
    main_html = main.group(0) if main else html
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    for target in sorted(set(re.findall(r'href="#([^"]+)"', main_html))):
        if target not in ids:
            errors.append(f"link to #{target} has no target on the page")

    nxt = mt.get("li:next")
    if nxt is not None and nxt.strip():
        nd = _iso(nxt.split("|", 1)[0].strip())
        if "|" not in nxt or not nd or not nxt.split("|", 1)[1].strip():
            errors.append(f"li:next {nxt!r} is not in the YYYY-MM-DD|what form")
        elif layout:
            if dm and nd < dm:
                warnings.append(f"li:next date {nd:%Y-%m-%d} is before dateModified "
                                f"{dm_raw}: the page was edited and \"next\" was not moved")
            elif today_ymd and nd.timetuple()[:3] < tuple(today_ymd):
                warnings.append(f"li:next date {nd:%Y-%m-%d} has passed")
    elif layout and not re.search(r"\b(closed|wound down|concluded)\b", status or "", re.I):
        warnings.append("no li:next: the status board shows nothing coming up for this page")

    if not layout:
        # Exempt pages report the structural rules as warnings: the hub's list is
        # hand-built and carries month-only entries the board skips on purpose.
        return [], [f"{e} (exempt page, warning only)" for e in errors] + warnings

    if status is not None and not ul:
        warnings.append("li:status but no dev-list: news on this page never reaches the board as dated entries")

    t_stamps = stamps(title)
    if t_stamps and ul:
        y, mo = max(t_stamps)
        if not any(e[0].startswith(f"{y:04d}-{mo:02d}") for e in entries):
            msg = (f"title says {label((y, mo))} and no dev-list entry is dated in "
                   f"{label((y, mo))} (newest: {entries[0][0] if entries else 'none'}): "
                   f"add the entry the edit was about, or de-stamp")
            (errors if MONTH_NEEDS_ENTRY == "error" else warnings).append(msg)

    heads = [(m.start(), text(m.group(1))) for m in H2_ALL.finditer(main_html)]
    if ul:
        pos = ul.start() - (main.start() if main else 0)
        before = [h for h in heads if h[0] < pos]
        after = [h for h in heads if h[0] > pos]
        start = before[-1][0] if before else 0
        end = after[0][0] if after else len(main_html)
        n = _words(SIGNUP_BLOCK.sub(" ", main_html[start:end]))
        if n > DEV_SECTION_MAX:
            name = before[-1][1] if before else "(dev-list section)"
            warnings.append(f"\"{name}\" runs {n} words (over {DEV_SECTION_MAX})")

    if dm:
        old, old_words = 0, 0
        for m in re.finditer(r'<(div|section|aside)\b[^>]*\bid="dev-(\d{4}-\d{2}-\d{2})[^"]*-detail"[^>]*>',
                             main_html, re.I):
            d = _iso(m.group(2))
            if not d or (dm - d).days <= DETAIL_DAYS:
                continue
            # Walk to the matching close tag; detail boxes nest <div>s, so a lazy
            # match would stop at the first inner </div> and undercount.
            tag, depth, i = m.group(1).lower(), 1, m.end()
            tok = re.compile(r"<(/?)" + tag + r"\b[^>]*>", re.I)
            while depth:
                t = tok.search(main_html, i)
                if not t:
                    break
                depth += -1 if t.group(1) else 1
                i = t.end()
            old += 1
            old_words += _words(main_html[m.end():i])
        if old:
            warnings.append(f"{old} detail box(es), {old_words} words, for entries more than "
                            f"{DETAIL_DAYS} days before dateModified: keep the one-line entry, "
                            f"cut the box and its More link")

    statuses = []
    for _, h in heads:
        if EVENT_H2.search(h):
            warnings.append(f"H2 \"{h}\" is named for one event: make it a dated entry "
                            f"and fold it into the status section")
        if ul and re.search(r"\btimeline\b", h, re.I):
            warnings.append(f"H2 \"{h}\" is a second chronology beside the dev-list")
        if STATUS_H2.search(h):
            statuses.append(h)
    if len(statuses) > 1:
        warnings.append("status told in " + str(len(statuses)) + " H2s ("
                        + "; ".join(f"\"{h}\"" for h in statuses)
                        + "): keep one, rewritten in place, with H3s per track")

    for m in TAKEAWAYS.finditer(main_html):
        # Walk to the box's own closing </div>, so a nested <div> cannot end the count early.
        depth, i = 1, m.end()
        tok = re.compile(r"<(/?)div\b[^>]*>", re.I)
        while depth:
            t = tok.search(main_html, i)
            if not t:
                break
            depth += -1 if t.group(1) else 1
            i = t.end()
        n = len(re.findall(r"<li\b", main_html[m.end():i], re.I))
        if n > TAKEAWAYS_MAX:
            warnings.append(f"Key Takeaways box has {n} bullets (over {TAKEAWAYS_MAX}): keep the status, "
                            f"the next date and who it covers; the rest is already further down the page")

    h1_end = re.search(r"</h1>", main_html, re.I)
    strip = STRIP_DIV.search(main_html)
    if h1_end and strip and strip.start() > h1_end.end() and slug not in STRIP_EXEMPT:
        n = _words(main_html[h1_end.end():strip.start()])
        if n > STRIP_MAX:
            warnings.append(f"{n} words stand between the h1 and the case review buttons (over {STRIP_MAX}): "
                            f"rewrite the opening in place, merge paragraphs or move one below the buttons; "
                            f"leave the buttons themselves as they are")

    heads = " | ".join(text(m.group(2)) for m in QUESTION_HEAD.finditer(main_html))
    heads += " | " + " | ".join(QUESTION_FAQ.findall(html))
    missing = [name for name, rx in READER_QUESTIONS if not rx.search(heads)]
    if missing:
        warnings.append("no heading or FAQ question answers " + ", ".join(missing)
                        + ": add a short section for each, sourced from the case's main page FAQ")

    return errors, warnings


def git(*args):
    import subprocess
    return subprocess.run(["git", *args], capture_output=True, text=True)


def editor_today():
    """Today's (year, month, day) on the editor's clock (America/Bogota)."""
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        local = now.astimezone(ZoneInfo("America/Bogota"))
    except Exception:
        local = now - timedelta(hours=5)  # Bogota is UTC-5 year round
    return (local.year, local.month, local.day)


def today_dates():
    """Today's (year, month, day) in UTC and in the editor's zone."""
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    days = {(now.year, now.month, now.day)}
    try:
        from zoneinfo import ZoneInfo
        local = now.astimezone(ZoneInfo("America/Bogota"))
    except Exception:
        local = now - timedelta(hours=5)  # Bogota is UTC-5 year round
    days.add((local.year, local.month, local.day))
    return days


def stale_against(base, root, notes=None):
    """Pages whose body text differs from `base` while dateModified is unchanged.

    Returns {path: message}. Added files have no base version and are skipped;
    their stamps are checked by the self-consistency rules like any other page.
    A page whose unchanged dateModified is already today's date goes into
    `notes` instead, since no later stamp is possible.
    """
    out = {}
    same_day = today_dates()
    res = git("diff", "--name-only", "--diff-filter=M", base, "--", "*.html")
    if res.returncode != 0:
        print(f"note: could not diff against {base}: {res.stderr.strip()}")
        return out
    for rel in res.stdout.split():
        path = root / rel
        if not path.exists():
            continue
        old = git("show", f"{base}:{rel}")
        if old.returncode != 0:
            continue
        new_html = path.read_text(encoding="utf-8", errors="ignore")
        if body_text(old.stdout) == body_text(new_html):
            continue
        old_dm, _ = jsonld(old.stdout)
        new_dm, _ = jsonld(new_html)
        if old_dm and new_dm and old_dm == new_dm:
            if modified_ymd(new_dm) in same_day:
                if notes is not None:
                    notes[str(path)] = (
                        f"body text changed again on the day it was already "
                        f"stamped ({new_dm}); passes, no later date is possible"
                    )
                continue
            out[str(path)] = (
                f"body text changed against {base} but dateModified is still "
                f"{new_dm}; move dateModified and the visible Last Updated stamp "
                f"with the edit, or title the PR [skip lastmod] if this is "
                f"template work"
            )
    return out


def main():
    strict = "--strict" in sys.argv
    base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else None
    # The calendar rule is time-dependent, not commit-dependent: the same tree
    # passes in July and warns in August. Keep it off the PR gate so a merge
    # never fails for a reason the branch did not cause.
    calendar = "--no-calendar" not in sys.argv and not strict
    root = Path(".")
    if "--path" in sys.argv:
        root = Path(sys.argv[sys.argv.index("--path") + 1])

    today = datetime.now(timezone.utc)
    now_ym = (today.year, today.month) if calendar else None
    # The passed-schedule rule needs today's date, which makes it time-dependent
    # in exactly the way the calendar rule is. Same gate. It reads the editor's
    # clock (Bogota), not the runner's UTC clock, which runs five hours ahead
    # and turns over to tomorrow at 7pm local.
    today_ymd = editor_today() if calendar else None

    bad, warned, scanned = {}, {}, 0
    for path in sorted(root.rglob("*.html")):
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        scanned += 1
        errors, warnings = scan(path, now_ym, today_ymd)
        if errors:
            bad[str(path)] = errors
        if warnings:
            warned[str(path)] = warnings

    same_day_notes = {}
    if base:
        for path, msg in stale_against(base, root, same_day_notes).items():
            bad.setdefault(path, []).append(msg)

    print(
        f"Date consistency check — {scanned} pages scanned "
        f"(build month: {today.strftime('%B %Y')}"
        f"{'' if calendar else '; calendar rule off'}"
        f"{f'; stale-stamp rule against {base}' if base else ''})"
    )

    if bad:
        print(f"\nERRORS ({len(bad)} pages)")
        for path in sorted(bad):
            print(f"  {path}")
            for line in bad[path]:
                print(f"      {line}")
    if warned:
        print(f"\nWARNINGS ({len(warned)} pages)")
        for path in sorted(warned):
            print(f"  {path}")
            for line in warned[path]:
                print(f"      {line}")
    if same_day_notes:
        print(f"\nNOTES ({len(same_day_notes)} pages)")
        for path in sorted(same_day_notes):
            print(f"  {path}")
            print(f"      {same_day_notes[path]}")
    if not bad and not warned:
        print("\nAll date signals consistent.")

    return 1 if (bad and strict) else 0


if __name__ == "__main__":
    sys.exit(main())
