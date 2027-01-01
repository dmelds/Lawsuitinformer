#!/usr/bin/env python3
"""
Generate current-mass-tort-cases.html, the status board, from the update pages.

The board is one row per litigation the site keeps an update page for, newest
change first. Everything on it is read from the update pages themselves, so
the board can never say something the page it links to does not say:

  dateModified          the page's JSON-LD date; decides which band the row sits in
  <meta name="li:status">   the row's status label ("Trial set", "Sign-up deadline")
  <meta name="li:next">     "YYYY-MM-DD|what happens" — the next court date; a date
                            that has passed is dropped, so the board never shows a
                            stale "next hearing"
  <ul class="dev-list">     the dated entries: each <li> with a <time datetime>, a
                            data-kind and a bold lead sentence. The first two are
                            shown, the rest sit behind a <details>. A list item with
                            no <time> is skipped. Pages with no list get one line,
                            the page's meta description.
  data-mdl / MDLS           the federal docket, for the pending count

Pending counts come from data/mdl_counts.json, written by whoever loads the
JPML report (see network-ops jpml_to_bq). Shape:

  {"report_date": "2026-10-01",
   "mdls": {"3060": {"pending": 12381, "prior": 12129}, ...}}

Missing file, missing MDL: the row shows no count. Never an error.

Row buttons. A row links to its own Center intake in two cases, and never both at once:

  red, dated     the row has an open reader deadline (see URGENT_WORDS) and an intake in
                 PAGES: "Ask about a Depo-Provera claim before November 30, 2026".
                 Slot status_<name>_row.
  plain          the row is in ASK and has an intake in PAGES: "Ask about a hernia mesh
                 claim". No date and no red, because red on this page means a reader
                 deadline and nothing else. Slot status_<name>_ask, so a click on a plain
                 button never mixes with a click on a deadline button.

A row with no intake of its own (baby food) points at a shared Center form and sends
situation= so the form opens on the right answer.

A row goes in ASK only while a participating firm is taking that case's leads on the Lead
Desk. A button on a row no firm takes sends the reader to a form nobody answers.

The page shell (head, header, footer, dark mode, scripts) is the existing
current-mass-tort-cases.html on disk. Only the <main> block, the <title>, the
descriptions and the JSON-LD dates are rewritten, so the perf, dark-mode and
CTA sweeps keep working on this file like any other.

The file is written only when the rows changed. A day with no change leaves
the file untouched and the workflow commits nothing, so the sitemap lastmod,
the feed and the Last updated stamp move only when a reader would see
something new. When the rows change, dateModified and both visible stamps move
to today.

The homepage carries a short strip of the same rows, the three most recently
changed open cases, between <!-- LI-BOARD:BEGIN --> and <!-- LI-BOARD:END --> in
index.html. The markers sit in the hero's right-hand column (under the search box
on a phone) and the block is replaced in place, so the page decides where it goes.
With no markers, the block is inserted after the credibility strip. index.html is written only when the strip
changed, on the same rule as the board.

The homepage's coverage line ("We cover N lawsuit groups, N federal MDL dockets and N single
lawsuits") is written by the same run, between <!-- LI-COVERAGE:BEGIN --> and
<!-- LI-COVERAGE:END -->. coverage() counts all three from the files in the repo.

The homepage's "Find Your Case" list is written by the same run, between
<!-- LI-CASES:BEGIN --> and <!-- LI-CASES:END -->: one row per page in PAGES,
A to Z, with the guide link, the row's li:status under the name and the link
to the update page. A row with an open reader deadline shows the red DEADLINE
line (the date and what closes) in place of the status. The first run replaces the hand-written
<ul class="hp-cases">; later runs replace the block in place. The guide page
and the name each row carries are in DIRECTORY.

Each update page in PAGES carries one small link to the board, "One of N lawsuit
groups", between <!-- LI-BOARD-LINK:BEGIN --> and <!-- LI-BOARD-LINK:END -->.
It shares one small line with the Congress and state board links, below the
page's case-review strip (under the "Last updated" stamp on a page with no
strip). case_links.py owns that line's shape and place; this script hands it
the link. An update page added to PAGES picks the link up on its next run and
a change to the wording reaches every page at once. A page is written only
when its line changed. The line is navigation, not content, so it never moves
the page's dateModified or stamp; the workflow commits these pages separately
with [skip lastmod].

The board has no case-review strip at the top (taken off 12/15/26). Its two buttons went to
the general form and named no case, and no reader clicked either one in the 28 days to
12/2/26 or in the 28 days to 12/15/26. The rows carry the buttons: a red dated one while a reader deadline is open, and the
plain "Ask about ..." one on the rows in ASK. The Congress and state boards read the same
ASK list for their own strips, through ask_buttons() below.

The board's "Send them this page" button sits on the line after the THIS WEEK band. Its markup
belongs to add_share_button.py; this script calls board_block() there and writes the same block
in the same place, so a board rebuild keeps the button and the two scripts never disagree. If
that script is missing the board is written without the button.

    python3 generate_status_board.py            # writes the page if it changed
    python3 generate_status_board.py --dry-run  # prints what would change
    python3 generate_status_board.py --force    # writes even if unchanged
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html
import json
import os
import re
import sys
from urllib.parse import quote

# case_links.py sits beside this file. network-ops informer_digest.py loads this module
# from a clone with importlib, where the clone is not on sys.path, so add this folder first.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import case_links  # noqa: E402

SITE = "https://lawsuitinformer.com"
OUT = "current-mass-tort-cases.html"
HOME = "index.html"
HOME_ROWS = 3
HOME_BEGIN = "<!-- LI-BOARD:BEGIN -->"
HOME_END = "<!-- LI-BOARD:END -->"
HOME_ANCHOR = "<!-- ===================== END CREDIBILITY STRIP ===================== -->"
LINK_BEGIN, LINK_END = case_links.MARKS["board"]
COUNTS = os.path.join("data", "mdl_counts.json")
SHOW = 2            # entries shown before the "show more" fold
WEEK = 7            # days: the "changed in the last 7 days" band

# slug -> (name, docket label, federal MDL number or "", Center intake for the row's button or "")
# The intake alone gives the row a red dated button while a reader deadline is open. A line in
# ASK, below, gives it the plain button the rest of the time.
PAGES = [
    ("pfas-water-contamination-lawsuit-update", "PFAS Water Contamination", "MDL 2873 · D.S.C.", "2873", ""),
    ("afff-lawsuit-updates", "AFFF Firefighting Foam", "MDL 2873 · D.S.C.", "2873", ""),
    ("depo-provera-lawsuit-updates", "Depo-Provera", "MDL 3140 · N.D. Fla.", "3140", "depo-provera-case-review"),
    ("roundup-lawsuit-updates", "Roundup", "MDL 2741 · N.D. Cal.", "2741", ""),
    ("paraquat-lawsuit-updates", "Paraquat", "MDL 3004 · S.D. Ill.", "3004", ""),
    ("tylenol-lawsuit-updates", "Tylenol and Autism", "MDL 3043 · S.D.N.Y.", "3043", ""),
    ("asbestos-lawsuit-updates", "Mesothelioma and Asbestos", "State courts and trusts", "", "asbestos-case-review"),
    ("talcum-powder-lawsuit-updates", "Talcum Powder", "MDL 2738 · D.N.J.", "2738", "talcum-powder-case-review"),
    ("ozempic-lawsuit-updates", "Ozempic and GLP-1 Drugs", "MDL 3094 · E.D. Pa.", "3094", "ozempic-case-review"),
    ("hair-relaxer-lawsuit-updates", "Hair Relaxer", "MDL 3060 · N.D. Ill.", "3060", "hair-relaxer-case-review"),
    ("suboxone-lawsuit-updates", "Suboxone Tooth Decay", "MDL 3092 · N.D. Ohio", "3092", "suboxone-case-review"),
    ("social-media-addiction-lawsuit-update", "Social Media Addiction", "MDL 3047 · N.D. Cal.", "3047", "social-media-case-review"),
    ("house-ncaa-settlement-update", "House v. NCAA Settlement", "N.D. Cal. · 9th Cir. appeal", "", ""),
    ("video-game-addiction-lawsuit-update", "Video Games and Roblox", "JCCP 5363 · MDL 3166", "3166", ""),
    ("transvaginal-mesh-litigation-update", "Transvaginal Mesh", "State courts", "", ""),
    # Four case guide pages that carry a dated list of their own (added 11/18/26). Their file
    # names do not end in update(s), so status-board.yml and signup-boxes.yml name each one.
    # Roblox has no MDL number here: roblox-lawsuit reports no pending count, and the MDL 3166
    # count stays on the Video Games and Roblox row. Baby food reads MDL 3101 from its data-mdl.
    ("character-ai-lawsuit", "AI Chatbots and Kids", "Bankr. D. Del. · State courts", "", "ai-case-review"),
    ("roblox-lawsuit", "Roblox", "MDL 3166 · N.D. Cal.", "", "roblox-case-review"),
    ("camp-lejeune-water-contamination-lawsuit", "Camp Lejeune Water", "E.D.N.C.", "", "camp-lejeune-case-review"),
    ("baby-food-lawsuit-settlement", "Baby Food Heavy Metals", "MDL 3101 · N.D. Cal.", "3101", "consumer-product-case-review"),
    # Hernia mesh keeps two pages (set 11/6/26): hernia-mesh-lawsuit owns status and every count,
    # and the recent-developments page carries the dated history, so it is the board row. Its
    # dev-list has no data-mdl (a data-mdl would draw Panel count entries onto a page that never
    # carries a count); the row's pending count comes from MDL 3029, Covidien, the group with
    # trials on the calendar.
    ("recent-developments-hernia-mesh-litigation", "Hernia Mesh", "MDL 3029 · D. Mass. · MDL 2846 · S.D. Ohio", "3029", "hernia-mesh-case-review"),
    # The OpenAI hub doubles as the AI litigation's update page: its Recent Developments list is
    # a dev-list and it carries li:status / li:next like the update pages.
    ("openai-lawsuits", "ChatGPT and OpenAI", "JCCP 5431 · N.D. Cal. · N.D. Fla.", "", "openai-case-review"),
    # Apple AirTag stalking (added 12/18/26): a case guide page with its own dated list, like the
    # four above. Its file name does not end in update(s), so the workflows name it. It is not in
    # ASK until a participating firm takes airtag-case-review leads on the Lead Desk.
    ("apple-airtag-lawsuit", "Apple AirTag Stalking", "MDL 3199 · N.D. Cal.", "3199", "airtag-case-review"),
    # Spinal cord stimulators (added 12/21/26): a case guide page with its own dated list. Three
    # federal groups, one per maker, so the label names all three and the row's pending count
    # comes from MDL 3181, Boston Scientific, the largest and furthest along (the hernia mesh row
    # does the same). It is not in ASK until a participating firm takes these leads on the desk.
    ("spinal-cord-stimulator-lawsuit", "Spinal Cord Stimulators", "MDL 3181 · C.D. Cal. · MDL 3194 · N.D. Ill. · MDL 3195 · N.D. Cal.", "3181", "spinal-cord-stimulator-case-review"),
    # NEC baby formula (added 12/22/26): a case guide page with its own dated list. It is not in
    # ASK until a participating firm is confirmed taking baby-formula-nec-case-review on the desk.
    ("nec-baby-formula-lawsuit", "NEC Baby Formula", "MDL 3026 · N.D. Ill.", "3026", "baby-formula-nec-case-review"),
    # Dupixent (added 12/24/26): a case guide page with its own dated list. It is not in ASK until
    # a participating firm is confirmed taking dupixent-case-review leads on the desk.
    ("dupixent-lymphoma-lawsuit", "Dupixent and Lymphoma", "MDL 3180 · D.N.J.", "3180", "dupixent-case-review"),
    # Olympus scope infections (added 1/1/27 on David's yes): a case guide page with its own dated
    # list. No MDL, so no pending count. It is not in ASK: the board's buttons stay as they are
    # while they are being read, through 1/29/27.
    ("olympus-scope-infection-lawsuit", "Olympus Scope Infections", "Federal and state courts", "", "olympus-scope-case-review"),
]

# Rows that carry the plain "Ask about ..." button whenever no reader deadline is open.
# slug -> (short name for the slot, the claim as the button words it, article included,
#          and for a row with no intake of its own, the answer to preselect on the shared form).
# The eight rows here are the ones whose leads a participating firm was taking on the Lead Desk
# on 11/25/26: talc and asbestos (Gori), hair relaxer, social media, hernia mesh, the GLP-1
# drugs, Suboxone and baby food (Levin). The button is written out for each row because the
# row names do not read as a claim ("a Ozempic and GLP-1 Drugs claim"), and the slot is written
# out because the first word of the slug does not always name the case (hernia mesh's is
# "recent").
# Baby food has no intake of its own on Center. Its button goes to the shared consumer product
# form and sends situation=, so the form opens on the baby product answer, the same value the
# baby food page's own hero button sends. check_situation_params.py reports an error if that
# value ever stops matching an option on the Center form.
# To add a row: give it an intake in PAGES, confirm a firm takes that form on the desk, then
# add its line here. To pull a button, delete the line; the row keeps its deadline button.
# The Congress and state boards show the same button in their top strips for each case here
# that they list (ask_buttons), so a line added or cut reaches them on their next run.
ASK = {
    "talcum-powder-lawsuit-updates": ("talc", "a talcum powder claim"),
    "hair-relaxer-lawsuit-updates": ("hair", "a hair relaxer claim"),
    "social-media-addiction-lawsuit-update": ("social", "a social media addiction claim"),
    "recent-developments-hernia-mesh-litigation": ("hernia", "a hernia mesh claim"),
    "ozempic-lawsuit-updates": ("ozempic", "an Ozempic or GLP-1 claim"),
    "asbestos-lawsuit-updates": ("asbestos", "a mesothelioma or asbestos claim"),
    "suboxone-lawsuit-updates": ("suboxone", "a Suboxone claim"),
    "baby-food-lawsuit-settlement": ("babyfood", "a baby food claim", "Baby / Children's Product"),
}

# The homepage "Find Your Case" list. Update-page slug -> (guide page, name shown in the list,
# link to the updates if it is not the update page itself). The name says the product and,
# where the cases turn on one injury, the injury, because a reader arrives knowing what
# happened to them and not what the litigation is called. Every slug in PAGES needs a line
# here; a missing one is a warning and the row is left out of the list.
DIRECTORY = {
    "afff-lawsuit-updates": ("afff-firefighting-foam-lawsuits", "AFFF Foam and Cancer", ""),
    "apple-airtag-lawsuit": ("apple-airtag-lawsuit", "Apple AirTag Stalking", "apple-airtag-lawsuit#recent-developments"),
    "character-ai-lawsuit": ("character-ai-lawsuit", "AI Chatbots and Kids", "character-ai-lawsuit#recent-developments"),
    "baby-food-lawsuit-settlement": ("heavy-metals-baby-food-lawsuit", "Baby Food Heavy Metals", ""),
    "camp-lejeune-water-contamination-lawsuit": ("camp-lejeune-water-contamination-lawsuit", "Camp Lejeune Water", "camp-lejeune-water-contamination-lawsuit#recent-developments"),
    "openai-lawsuits": ("openai-lawsuits", "ChatGPT and OpenAI", "openai-lawsuits#recent-developments"),
    "depo-provera-lawsuit-updates": ("depo-provera-lawsuits", "Depo-Provera and Brain Tumors", ""),
    "dupixent-lymphoma-lawsuit": ("dupixent-lymphoma-lawsuit", "Dupixent and Lymphoma", "dupixent-lymphoma-lawsuit#recent-developments"),
    "hair-relaxer-lawsuit-updates": ("hair-relaxer-cancer-lawsuit", "Hair Relaxer and Cancer", ""),
    "recent-developments-hernia-mesh-litigation": ("hernia-mesh-lawsuit", "Hernia Mesh", ""),
    "house-ncaa-settlement-update": ("house-ncaa-settlement-explained", "House v. NCAA Settlement", ""),
    "asbestos-lawsuit-updates": ("asbestos-exposure-lawsuits", "Mesothelioma and Asbestos", ""),
    "nec-baby-formula-lawsuit": ("nec-baby-formula-lawsuit", "NEC Baby Formula", "nec-baby-formula-lawsuit#recent-developments"),
    "olympus-scope-infection-lawsuit": ("olympus-scope-infection-lawsuit", "Olympus Scope Infections", "olympus-scope-infection-lawsuit#recent-developments"),
    "ozempic-lawsuit-updates": ("ozempic-lawsuits", "Ozempic and GLP-1 Drugs", ""),
    "paraquat-lawsuit-updates": ("paraquat-parkinsons-lawsuits", "Paraquat and Parkinson\u2019s", ""),
    "pfas-water-contamination-lawsuit-update": ("pfas-water-contamination-lawsuits", "PFAS Water Contamination", ""),
    "roblox-lawsuit": ("roblox-lawsuit", "Roblox", "roblox-lawsuit#recent-developments"),
    "roundup-lawsuit-updates": ("roundup-cancer-lawsuits", "Roundup and Lymphoma", ""),
    "social-media-addiction-lawsuit-update": ("social-media-addiction-lawsuit", "Social Media Addiction", ""),
    "spinal-cord-stimulator-lawsuit": ("spinal-cord-stimulator-lawsuit", "Spinal Cord Stimulators", "spinal-cord-stimulator-lawsuit#recent-developments"),
    "suboxone-lawsuit-updates": ("suboxone-lawsuit", "Suboxone Tooth Decay", ""),
    "talcum-powder-lawsuit-updates": ("talcum-powder-ovarian-cancer-lawsuit", "Talcum Powder and Cancer", ""),
    "transvaginal-mesh-litigation-update": ("transvaginal-mesh-lawsuits", "Transvaginal Mesh", ""),
    "tylenol-lawsuit-updates": ("tylenol-autism-lawsuits", "Tylenol and Autism", ""),
    "video-game-addiction-lawsuit-update": ("video-game-addiction-lawsuit", "Video Game Addiction", ""),
}
CASES_BEGIN = "<!-- LI-CASES:BEGIN -->"
CASES_END = "<!-- LI-CASES:END -->"
CASES_SEED = re.compile(r'<ul class="hp-cases">.*?</ul>', re.S)

# Status labels that put a row in the closed band at the foot of the board.
CLOSED_WORDS = re.compile(r"\b(closed|wound down|concluded)\b", re.I)
# A deadline the READER has to act on: settlement sign-ups, claim filing, opt-outs, registration.
# Red on the board and in the weekly email means this and nothing else, and every red date
# carries the word DEADLINE so the color never has to explain itself. Court-schedule dates
# ("expert discovery closes", "deadline for Kenvue to ask the Supreme Court") are deliberately
# left out: they are the court's dates, not the reader's. To mark a reader deadline, word the
# page's li:next with one of these terms (e.g. "Settlement sign-ups close").
URGENT_WORDS = re.compile(
    r"\b(sign-?ups?|sign up|claims? (?:deadline|due|close|closes|window)|claim forms?|"
    r"opt-?outs?|opting out|registration|enrollment)\b", re.I)
LIVE_WORDS = re.compile(r"\b(trial|verdict|hearing)\b", re.I)

CAMPAIGN = "status_board"
# The mid-page and closing CTAs point at Center's general /case-review form, whose select has no
# "Not Sure" value, so no button here sends situation= (check_situation_params fails a value
# the target form cannot take). Row buttons, red or plain, name a dedicated intake and send
# nothing either. The one exception is a row whose ASK line names an answer (baby food).


def cta(path: str, slot: str, extra: str = "") -> str:
    return (f"https://lawsuit.center/{path}?utm_source=lawsuitinformer&amp;utm_medium=referral"
            f"&amp;utm_campaign={CAMPAIGN}&amp;utm_content={slot}{extra}")


# ---------------------------------------------------------------- reading the pages


def text(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", s)).split())


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def meta(page: str, name: str) -> str:
    m = re.search(r'<meta\s+name="%s"\s+content="([^"]*)"' % re.escape(name), page)
    return html.unescape(m.group(1)).strip() if m else ""


def date_modified(page: str) -> str:
    m = re.search(r'"dateModified":\s*"(\d{4}-\d{2}-\d{2})', page)
    return m.group(1) if m else ""


def description(page: str) -> str:
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', page, re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def dev_entries(page: str, slug: str) -> list:
    """[(iso, kind, lead, anchor)] from the page's dev-list, newest first."""
    m = re.search(r'<ul[^>]*class="[^"]*\bdev-list\b[^"]*"[^>]*>(.*?)</ul>', page, re.S)
    if m:
        block = m.group(1)
    else:
        # Pages not yet converted: every list between the recent-developments heading and
        # the next <h2>, read for <time> inside the bold lead. Items with no <time> are skipped.
        sec = re.search(r'<h2[^>]*id="recent-developments"[^>]*>.*?</h2>(.*?)(?=<h2\b|</main>)', page, re.S)
        if not sec:
            return []
        block = "".join(re.findall(r"<ul[^>]*>(.*?)</ul>", sec.group(1), re.S))
    out = []
    for attrs, body in re.findall(r"<li([^>]*)>(.*?)</li>", block, re.S):
        t = re.search(r'<time[^>]*datetime="(\d{4}-\d{2}-\d{2})', body)
        if not t:
            continue
        iso = t.group(1)
        k = re.search(r'data-kind="([a-z]+)"', attrs)
        kind = k.group(1) if k else "other"
        i = re.search(r'id="([^"]+)"', attrs)
        anchor = f"/{slug}#{i.group(1)}" if i else f"/{slug}#recent-developments"
        s = re.search(r"<strong>(.*?)</strong>", body, re.S)
        lead = text(s.group(1)) if s else text(body)
        # "October 22, 2026, the judge ..." -> "The judge ..."
        lead = re.sub(r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s*\d{4},?\s*", "", lead)
        # Headline-style leads ("Texas sues OpenAI and Sam Altman:") drop the colon that
        # introduces the body on the page.
        lead = lead.rstrip().rstrip(":").rstrip()
        lead = lead[:1].upper() + lead[1:] if lead else lead
        out.append((iso, kind, lead, anchor))
    out.sort(key=lambda e: e[0], reverse=True)
    return out


def load_counts() -> dict:
    try:
        with open(COUNTS, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def read_rows(today: _dt.date) -> list:
    counts = load_counts().get("mdls", {})
    rows = []
    for slug, name, dock, mdl, intake in PAGES:
        path = slug + ".html"
        if not os.path.exists(path):
            print(f"::warning::{path} missing, row skipped")
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        mod = date_modified(page)
        if not mod:
            print(f"::warning::{path} has no dateModified, row skipped")
            continue
        status = meta(page, "li:status") or "Claims open"
        nxt = meta(page, "li:next")
        next_date, next_what = "", ""
        if "|" in nxt:
            d, w = nxt.split("|", 1)
            try:
                if _dt.date.fromisoformat(d.strip()) >= today:
                    next_date, next_what = d.strip(), w.strip()
            except ValueError:
                print(f"::warning::{path} li:next has a bad date: {nxt!r}")
        page_mdl = re.search(r'data-mdl="(\d+)"', page)
        mdl = (page_mdl.group(1) if page_mdl else mdl) or ""
        c = counts.get(mdl, {}) if mdl else {}
        rows.append({
            "slug": slug, "name": name, "dock": dock, "mod": mod, "status": status,
            "next_date": next_date, "next_what": next_what,
            "pending": c.get("pending"), "prior": c.get("prior"),
            "entries": dev_entries(page, slug), "line": description(page),
            "intake": intake,
            # (slot name, claim wording) for the plain button, or None. In the row so the
            # digest moves, and the board is rewritten, when a line is added to or cut from ASK.
            "ask": ASK.get(slug),
            "closed": bool(CLOSED_WORDS.search(status)),
            "deadline": bool(next_date and URGENT_WORDS.search(next_what)),
            # Pinned: a row with an open reader deadline sits in its own band at the top of the
            # board until the date passes (li:next drops the row's next_date the day after).
            "pinned": bool(next_date and URGENT_WORDS.search(next_what)),
        })
    rows.sort(key=lambda r: r["mod"], reverse=True)
    return rows


# ---------------------------------------------------------------- rendering


def short(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return d.strftime("%b").upper() + " " + str(d.day)


def long_(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return d.strftime("%B") + f" {d.day}, {d.year}"


def tone(row: dict) -> str:
    if (row["next_date"] and URGENT_WORDS.search(row["next_what"] or "")) or URGENT_WORDS.search(row["status"]):
        return "urgent"
    if LIVE_WORDS.search(row["status"]):
        return "live"
    if row["closed"]:
        return "quiet"
    return "watch"


# On the homepage strip green means money is settled: a deal approved or claims already paid
# out. "Settlement pending" and "Settlement stalled" stay amber, and so does a trial date.
SETTLED_WORDS = re.compile(r"\bsettled\b|\bsettlement approved\b", re.I)
NOT_SETTLED = re.compile(r"\b(no|not|never)\b", re.I)


def home_tone(row: dict) -> str:
    """The strip's tag color. A reader deadline is still red and a closed case still grey."""
    t = tone(row)
    if t in ("urgent", "quiet"):
        return t
    s = row["status"]
    return "live" if SETTLED_WORDS.search(s) and not NOT_SETTLED.search(s) else "watch"


def render_row(row: dict, today: _dt.date) -> str:
    age = (today - _dt.date.fromisoformat(row["mod"])).days
    t = tone(row)
    h = [f'<article class="sb-row" id="{row["slug"]}">']
    h.append(f'<div class="sb-head"><h3 class="sb-name"><a href="/{row["slug"]}">{esc(row["name"])}</a></h3>'
             f'<span class="sb-pill sb-{t}">{esc(row["status"].upper())}</span>')
    if age <= WEEK:
        h.append('<span class="sb-new">NEW</span>')
    h.append(f'<span class="sb-dock">{esc(row["dock"])}</span></div>')
    sub = [f"<span>UPDATED {short(row['mod'])}</span>"]
    if row["pending"] is not None:
        delta = ""
        if row["prior"] is not None and row["prior"] != row["pending"]:
            d = row["pending"] - row["prior"]
            delta = f" ({'+' if d > 0 else ''}{d:,})"
        sub.append(f"<span>{row['pending']:,} FEDERAL CASES PENDING{delta}</span>")
    if row["next_date"]:
        if row["deadline"]:
            sub.append(f'<span class="sb-ev sb-ev-dl">DEADLINE {short(row["next_date"])} · {esc(row["next_what"].upper())}</span>')
        else:
            sub.append(f'<span class="sb-ev">NEXT {short(row["next_date"])} · {esc(row["next_what"].upper())}</span>')
    h.append('<div class="sb-sub">' + "".join(sub) + "</div>")
    entries = row["entries"]
    if entries:
        def li(e):
            iso, kind, lead, anchor = e
            hot = " sb-k-hot" if kind in ("order", "ruling", "settlement", "verdict", "deadline") else ""
            return (f'<li><time class="sb-when" datetime="{iso}">{short(iso)}</time><span class="sb-it">'
                    f'<span class="sb-kind{hot}">{kind.upper()}</span>'
                    f'<a class="sb-ititle" href="{anchor}">{esc(lead)}</a></span></li>')
        h.append('<ul class="sb-items">' + "".join(li(e) for e in entries[:SHOW]) + "</ul>")
        if len(entries) > SHOW:
            n = len(entries) - SHOW
            h.append(f'<details class="sb-more"><summary><span class="sb-caret" aria-hidden="true">&#9656;</span>'
                     f'SHOW {n} MORE ON {esc(row["name"].upper())}</summary><ul class="sb-items">'
                     + "".join(li(e) for e in entries[SHOW:]) + "</ul></details>")
    else:
        h.append(f'<p class="sb-line">{esc(row["line"])}</p>')
    foot = [f'<a href="/{row["slug"]}">Read the full {esc(row["name"])} update</a>']
    ask = row.get("ask")
    stem = ask[0] if ask else row["slug"].split("-")[0]
    claim = ask[1] if ask else f'a {row["name"]} claim'
    # The shared-form answer, percent-encoded the way the update pages write it.
    pick = "&amp;situation=" + quote(ask[2], safe="") if ask and len(ask) > 2 else ""
    if row["intake"] and row["next_date"] and t == "urgent":
        # Red and dated: an open reader deadline. The only red button on the board.
        foot.append(f'<a class="sb-cta" href="{cta(row["intake"], "status_" + stem + "_row", pick)}" rel="noopener">'
                    f'Ask about {esc(claim)} before {esc(long_(row["next_date"]))}</a>')
    elif row["intake"] and ask and not row["closed"]:
        # Plain: no deadline to name, so no date and no red. Its own slot, _ask.
        foot.append(f'<a class="sb-ask" href="{cta(row["intake"], "status_" + stem + "_ask", pick)}" rel="noopener">'
                    f'Ask about {esc(claim)}</a>')
    h.append('<div class="sb-foot">' + "".join(foot) + "</div></article>")
    return "\n".join(h)


def ask_buttons(slugs: list) -> list:
    """The plain Ask button for each page in slugs whose board row carries one.

    One (slot name, claim wording, Center intake, situation= text) per page, in the order
    given. A page gets a button when it has a line in ASK and an intake in PAGES and its
    li:status does not read as closed, the same test render_row makes. The Congress and
    state boards call this for their top strips, so those pages never offer a review for a
    case the board itself does not.
    """
    intake = {p[0]: p[4] for p in PAGES}
    out, seen = [], set()
    for slug in slugs:
        ask = ASK.get(slug)
        path = slug + ".html"
        if not ask or not intake.get(slug) or slug in seen or not os.path.exists(path):
            continue
        seen.add(slug)
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        if CLOSED_WORDS.search(meta(page, "li:status") or "Claims open"):
            continue
        pick = "&amp;situation=" + quote(ask[2], safe="") if len(ask) > 2 else ""
        out.append((ask[0], ask[1], intake[slug], pick))
    return out


def render_upcoming(rows: list) -> str:
    items = sorted([(r["next_date"], r["name"], r["next_what"], r["slug"]) for r in rows if r["next_date"]])
    if not items:
        return ""
    h, month = [], None
    for iso, name, what, slug in items:
        m = _dt.date.fromisoformat(iso).strftime("%B %Y").upper()
        if m != month:
            if month:
                h.append("</ol>")
            h.append(f'<h3 class="sb-month">{m}</h3><ol class="sb-up">')
            month = m
        dl = bool(URGENT_WORDS.search(what))
        urgent = ' class="sb-up-urgent"' if dl else ""
        tag = '<span class="sb-dl">DEADLINE</span>' if dl else ""
        h.append(f'<li{urgent}><time datetime="{iso}">{short(iso)}</time><span>{tag}<a href="/{slug}">{esc(name)}</a>'
                 f'<span class="sb-upwhat">{esc(what)}</span></span></li>')
    h.append("</ol>")
    return "".join(h)


CSS = r"""
<style id="li-status-board">
/* Status board. One ruled column of rows, newest change first. Scoped under #main so the
   site's content-page rules keep their reading column. */
:root{--mono:ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace;--sb-urgent:#a2412a;--sb-urgent-bg:#f6e3dc;--sb-live:#3e6b4f;--sb-watch:#9a6d1f;--sb-quiet:#6e6a5e;--sb-panel:#f4f1e8;--sb-mark:#f1ddb4;}
:root[data-theme="dark"]{--sb-urgent:#e07a5f;--sb-urgent-bg:#3a2119;--sb-live:#7db38e;--sb-watch:#d4a04a;--sb-quiet:#9a968a;--sb-panel:#1d1a15;--sb-mark:#4a3b1d;}
#main>.sb-band,#main>.sb-section,#main>.sb-row,#main>.sb-closed,#main>.sb-coming,#main>.sb-powered{max-width:var(--reading);margin-inline:auto;}
#main .sb-band{border:1px solid var(--rule);border-top:3px solid var(--sb-urgent);background:var(--sb-panel);padding:12px 18px;margin-block:28px 8px;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;font-family:var(--sans);}
#main .sb-band.quiet{border-top-color:var(--sb-live);}
#main .sb-band-title{font-family:var(--mono);font-size:11px;letter-spacing:.15em;color:var(--ink-strong);}
#main .sb-band-sum{font-size:15px;color:var(--ink-muted);min-width:0;flex:1 1 280px;}
#main .sb-band-sum b{color:var(--ink-strong);font-weight:600;}
#main .sb-band-when{font-family:var(--mono);font-size:10.5px;letter-spacing:.06em;color:var(--ink-soft);}
#main .sb-section{font-family:var(--mono);font-size:11px;letter-spacing:.15em;color:var(--ink-soft);margin-block:40px 0;padding-top:0;padding-bottom:8px;border-top:0;border-bottom:1px solid var(--rule);font-weight:500;}
#main .sb-row{padding:18px 0;border-bottom:1px solid var(--rule);font-family:var(--sans);}
#main .sb-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 10px;}
#main .sb-name{font-family:var(--display);font-size:22px;line-height:1.25;margin:0;font-weight:600;min-width:0;}
#main .sb-name a{color:var(--ink-strong);border-bottom:0;}
#main .sb-name a:hover{color:var(--link);}
#main .sb-pill{font-family:var(--mono);font-size:10px;letter-spacing:.11em;padding:2px 7px;border:1px solid currentColor;line-height:1.5;white-space:nowrap;}
#main .sb-urgent{color:var(--sb-urgent);background:var(--sb-urgent-bg);}
#main .sb-live{color:var(--sb-live);}
#main .sb-watch{color:var(--sb-watch);}
#main .sb-quiet{color:var(--sb-quiet);}
#main .sb-new{font-family:var(--mono);font-size:10px;letter-spacing:.11em;padding:2px 7px;background:var(--sb-mark);color:var(--ink-strong);line-height:1.5;}
#main .sb-dock{font-family:var(--mono);font-size:11px;color:var(--ink-soft);margin-left:auto;white-space:nowrap;}
#main .sb-sub{font-family:var(--mono);font-size:11px;letter-spacing:.04em;color:var(--ink-soft);margin-top:6px;display:flex;flex-wrap:wrap;gap:3px 16px;font-variant-numeric:tabular-nums;}
#main .sb-sub .sb-ev{color:var(--ink-strong);}
#main .sb-sub .sb-ev-dl{color:var(--sb-urgent);font-weight:700;}
#main .sb-line{font-family:var(--serif);font-size:17px;line-height:1.55;color:var(--ink);margin:10px 0 0;max-width:68ch;}
#main .sb-items{list-style:none;margin:12px 0 0;padding:0;display:flex;flex-direction:column;gap:10px;}
#main .sb-items li{display:grid;grid-template-columns:62px minmax(0,1fr);gap:12px;margin:0;}
#main .sb-when{font-family:var(--mono);font-size:11px;color:var(--ink-soft);padding-top:3px;font-variant-numeric:tabular-nums;}
#main .sb-it{min-width:0;font-family:var(--serif);font-size:16.5px;line-height:1.5;}
#main .sb-kind{font-family:var(--mono);font-size:9.5px;letter-spacing:.1em;color:var(--ink-soft);border:1px solid var(--rule);padding:1px 5px;margin-right:8px;vertical-align:2px;white-space:nowrap;}
#main .sb-kind.sb-k-hot{color:var(--sb-urgent);border-color:var(--sb-urgent);}
#main .sb-ititle{color:var(--ink);border-bottom:1px solid var(--rule);}
#main .sb-ititle:hover{color:var(--link);border-bottom-color:var(--link);}
#main .sb-more{margin-top:10px;}
#main .sb-more>summary{list-style:none;cursor:pointer;display:inline-block;font-family:var(--mono);font-size:10.5px;letter-spacing:.1em;color:var(--ink);border:1px solid var(--rule);padding:4px 9px;}
#main .sb-more>summary::-webkit-details-marker{display:none;}
#main .sb-more>summary:hover{border-color:var(--ink);background:var(--sb-mark);}
#main .sb-more>summary:focus-visible{outline:2px solid var(--link);outline-offset:2px;}
#main .sb-caret{display:inline-block;margin-right:6px;transition:transform .15s;}
#main .sb-more[open]>summary .sb-caret{transform:rotate(90deg);}
#main .sb-foot{margin-top:12px;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:14.5px;}
#main .sb-cta{background:var(--sb-urgent);color:#fff !important;border:0;padding:7px 14px;font-weight:600;font-size:14px;}
#main .sb-ask{background:transparent;color:var(--ink-strong) !important;border:1px solid var(--ink-strong);padding:6px 13px;font-weight:600;font-size:14px;}
#main .sb-ask:hover{background:var(--sb-mark);}
#main .sb-ask:focus-visible,#main .sb-cta:focus-visible{outline:2px solid var(--link);outline-offset:2px;}
#main .sb-closed{padding:16px 0 4px;font-family:var(--sans);font-size:15px;color:var(--ink-muted);}
#main .sb-closed .names{font-family:var(--mono);font-size:11px;letter-spacing:.06em;margin-top:4px;}
#main .sb-coming{margin-top:12px;}
#main .sb-month{font-family:var(--mono);font-size:11px;letter-spacing:.15em;color:var(--ink-soft);margin:22px 0 6px;font-weight:500;}
#main .sb-up{list-style:none;padding:0;margin:0;border-top:1px solid var(--rule);}
#main .sb-up li{display:grid;grid-template-columns:62px minmax(0,1fr);gap:12px;padding:9px 0;margin:0;border-bottom:1px solid var(--rule);font-family:var(--sans);font-size:15.5px;}
#main .sb-up time{font-family:var(--mono);font-size:11px;color:var(--ink-soft);padding-top:3px;font-variant-numeric:tabular-nums;}
#main .sb-up a{color:var(--ink-strong);font-weight:600;border-bottom:0;margin-right:8px;}
#main .sb-up a:hover{color:var(--link);}
#main .sb-upwhat{color:var(--ink-muted);}
#main .sb-up li.sb-up-urgent time,#main .sb-up li.sb-up-urgent .sb-upwhat{color:var(--sb-urgent);}
#main .sb-up .sb-dl{display:inline-block;font-family:var(--mono);font-size:10px;font-weight:700;letter-spacing:.1em;color:var(--sb-urgent);border:1px solid var(--sb-urgent);padding:1px 5px;margin-right:8px;vertical-align:1px;}
#main .sb-powered{font-family:var(--sans);font-size:14px;color:var(--ink-soft);margin-block:18px 0;}
@media (max-width:600px){#main .sb-dock{margin-left:0;width:100%;white-space:normal;}#main .sb-pill{white-space:normal;}#main .sb-name{font-size:20px;}#main .sb-items li,#main .sb-up li{grid-template-columns:52px minmax(0,1fr);gap:10px;}}
@media (prefers-reduced-motion:reduce){#main .sb-caret{transition:none;}}
</style>
"""


def share_block() -> str:
    """The Send them this page block from add_share_button.py, or "" when that script is absent."""
    try:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "add_share_button.py")
        spec = importlib.util.spec_from_file_location("add_share_button", path)
        mod = importlib.util.module_from_spec(spec)
        keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no __pycache__ in the repo
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = keep
        return mod.board_block()
    except Exception as err:  # the board must still build without the button
        print(f"::warning::Send this page button left off the board: {err}")
        return ""


def render_main(rows: list, today: _dt.date, stamp: str) -> str:
    open_rows = [r for r in rows if not r["closed"]]
    closed = [r for r in rows if r["closed"]]
    pinned = sorted([r for r in open_rows if r["pinned"]], key=lambda r: r["next_date"])
    week = [r for r in open_rows if (today - _dt.date.fromisoformat(r["mod"])).days <= WEEK]
    earlier = [r for r in open_rows if r not in week and r not in pinned]
    upcoming = sorted([(r["next_date"], r["name"], r["next_what"]) for r in rows if r["next_date"]])
    nxt = upcoming[0] if upcoming else None
    total = len(rows)

    band_sum = (f"<b>{len(week)}</b> of {total} lawsuit groups changed in the last {WEEK} days."
                if week else f"No case changed in the last {WEEK} days.")
    if nxt:
        band_sum += f" Next court date: <b>{esc(long_(nxt[0]))}</b>, {esc(nxt[2][:1].lower() + nxt[2][1:])} in the {esc(nxt[1])} cases."

    h = [CSS,
         '<nav class="breadcrumbs" aria-label="Breadcrumb"><a href="/">Home</a> <span class="breadcrumb-separator">&rsaquo;</span> '
         '<a href="browse-lawsuits">Browse Lawsuits</a> <span class="breadcrumb-separator">&rsaquo;</span> '
         '<span aria-current="page">Current Mass Tort Cases</span></nav>',
         "<h1>Current Mass Tort Cases: Where Each One Stands</h1>",
         '<p class="article-byline">By <a href="david-meldofsky">David Meldofsky</a>, California-licensed attorney &middot; Founder, Lawsuit Informer</p>',
         f'<p class="article-date">Last updated: <time datetime="{stamp}">{long_(stamp)}</time></p>',
         "<p>This page lists every case we track, with the newest changes first. Each row shows what happened, when, and the next date the court has set. Each one links to the full update page for that case.</p>",
         '<p>Congress is also weighing bills that could change some of these cases. <a href="mass-tort-bills-in-congress">See where each bill stands</a>. Several states have passed laws on the products in these cases. <a href="state-laws-on-mass-tort-cases">See what each state law does</a>.</p>',
         f'<div class="sb-band{"" if week else " quiet"}" role="status"><span class="sb-band-title">THIS WEEK</span>'
         f'<span class="sb-band-sum">{band_sum}</span>'
         f'<span class="sb-band-when">BUILT {short(stamp)}, {_dt.date.fromisoformat(stamp).year} FROM {total} UPDATE PAGES</span></div>']
    # No case-review strip here: the rows carry the buttons (see the note at the top of this
    # file). An open reader deadline is the first band below, OPEN DEADLINES, with its red button.
    share = share_block()
    if share:
        h.append(share)
    if pinned:
        h.append('<h2 class="sb-section" id="open-deadlines">OPEN DEADLINES</h2>')
        h += [render_row(r, today) for r in pinned]
    week_rows = [r for r in week if r not in pinned]
    if week_rows:
        h.append(f'<h2 class="sb-section" id="this-week">CHANGED IN THE LAST {WEEK} DAYS</h2>')
        h += [render_row(r, today) for r in week_rows]
    if earlier:
        h.append('<h2 class="sb-section" id="earlier">EARLIER</h2>')
        h += [render_row(r, today) for r in earlier]
    h.append('<div class="inline-cta"><p><strong>Every case on this page has its own filing deadline, set by your state.</strong> '
             "A free review checks your dates against the deadline that applies to you.</p>"
             f'<a class="btn btn-primary" href="{cta("case-review", "status_inline_cta")}" rel="noopener">Check My Filing Deadline</a>'
             '<p class="cta-note">Free and no obligation. Submitting a request does not create an attorney-client relationship.</p></div>')
    if closed:
        names = " &middot; ".join(f'<a href="/{r["slug"]}">{esc(r["name"].upper())}</a> (updated {short(r["mod"])})' for r in closed)
        h.append(f'<div class="sb-closed">Cases that have wound down. These pages explain what happened and what to check now.<div class="names">{names}</div></div>')
    up = render_upcoming(rows)
    if up:
        h.append('<h2 class="sb-section" id="coming-up">COMING UP</h2>')
        h.append(f'<div class="sb-coming">{up}</div>')
    h.append('<div class="cta-box"><h2>Find Out If You May Have a Case</h2>'
             "<p>If a product on this page hurt you or someone in your family, a free case review can look at your records and your diagnosis date. It can tell you which deadlines apply to you.</p>"
             f'<div class="cta-buttons"><a class="btn btn-primary" href="{cta("case-review", "status_ctabox")}" rel="noopener">Get a Free Case Review</a>'
             '<a class="btn btn-secondary" href="browse-lawsuits">Browse All Lawsuits</a></div>'
             '<p class="cta-note">Free and no obligation. Submitting a request does not create an attorney-client relationship.</p></div>')
    return "\n".join(h)


def rows_digest(rows: list, today: _dt.date) -> str:
    """What a reader would see, minus the build date. Equal digests mean nothing changed."""
    sig = json.dumps([{k: v for k, v in r.items()} for r in rows], sort_keys=True, default=str)
    return hashlib.sha1(sig.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- writing the page


def set_head(shell: str, stamp: str, desc: str) -> str:
    title = f"Current Mass Tort Cases {_dt.date.fromisoformat(stamp).strftime('%B %Y')}: Where Each One Stands"
    shell = re.sub(r"<title>.*?</title>", f"<title>{esc(title)}</title>", shell, count=1, flags=re.S)
    for pat in (r'(<meta\s+name="description"\s+content=")[^"]*(")',
                r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
                r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")'):
        shell = re.sub(pat, lambda m: m.group(1) + esc(desc) + m.group(2), shell, count=1)
    for pat in (r'(<meta\s+property="og:title"\s+content=")[^"]*(")',
                r'(<meta\s+name="twitter:title"\s+content=")[^"]*(")'):
        shell = re.sub(pat, lambda m: m.group(1) + esc(title) + m.group(2), shell, count=1)
    # CollectionPage JSON-LD: name, description and the dates the checkers anchor the stamp to.
    def fix_ld(m):
        block = m.group(0)
        block = re.sub(r'"name":\s*"[^"]*"', '"name": ' + json.dumps(title), block, count=1)
        block = re.sub(r'"description":\s*"[^"]*"', '"description": ' + json.dumps(desc), block, count=1)
        if '"dateModified"' in block:
            block = re.sub(r'"dateModified":\s*"[^"]*"', f'"dateModified": "{stamp}"', block, count=1)
        else:
            block = block.replace('"url":', f'"dateModified": "{stamp}",\n  "url":', 1)
        if '"datePublished"' not in block:
            block = block.replace('"dateModified":', '"datePublished": "2026-06-10",\n  "dateModified":', 1)
        return block
    shell = re.sub(r'<script type="application/ld\+json">\s*\{\s*"@context": "https://schema.org",\s*"@type": "CollectionPage".*?</script>',
                   fix_ld, shell, count=1, flags=re.S)
    shell = re.sub(r'("name":\s*)"Current Mass Tort Cases in 2026"(,\s*"item":\s*"https://lawsuitinformer.com/current-mass-tort-cases")',
                   lambda m: m.group(1) + json.dumps(title) + m.group(2), shell)
    return shell


HOME_CSS = """<style id="li-board-strip">
.hb{padding:28px 0 8px;}
.hb .hb-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 16px;margin-bottom:10px;}
.hb .hb-head h2{margin:0;font-size:1.35rem;}
.hb .hb-when{font-family:ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace;font-size:10.5px;letter-spacing:.08em;color:var(--ink-soft);}
.hb .hb-all{margin-left:auto;font-family:var(--sans);font-size:14px;font-weight:600;}
.hb ul{list-style:none;margin:0;padding:0;border-top:1px solid var(--rule);}
.hb li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 16px;padding:11px 0;border-bottom:1px solid var(--rule);align-items:baseline;}
.hb .hb-name{font-family:var(--display);font-weight:600;font-size:17px;color:var(--ink-strong);border-bottom:0;}
.hb .hb-name:hover{color:var(--link);}
.hb .hb-pill{font-family:ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace;font-size:9.5px;letter-spacing:.1em;padding:1px 6px;border:1px solid currentColor;margin-left:8px;white-space:nowrap;vertical-align:2px;}
.hb .hb-urgent{color:#a2412a;}.hb .hb-live{color:#3e6b4f;}.hb .hb-watch{color:#9a6d1f;}.hb .hb-quiet{color:#6e6a5e;}
:root[data-theme="dark"] .hb .hb-urgent{color:#e07a5f;}:root[data-theme="dark"] .hb .hb-live{color:#7db38e;}:root[data-theme="dark"] .hb .hb-watch{color:#d4a04a;}:root[data-theme="dark"] .hb .hb-quiet{color:#9a968a;}
.hb .hb-lead{grid-column:1 / -1;font-family:var(--serif);font-size:15.5px;line-height:1.5;color:var(--ink);margin:0;}
.hb .hb-meta{font-family:ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace;font-size:10.5px;letter-spacing:.05em;color:var(--ink-soft);white-space:nowrap;}
.hb .hb-meta .hb-dl{color:#a2412a;font-weight:700;}:root[data-theme="dark"] .hb .hb-meta .hb-dl{color:#e07a5f;}
@media (max-width:600px){.hb li{grid-template-columns:minmax(0,1fr);}.hb li>span:first-child{min-width:0;overflow-wrap:anywhere;}.hb .hb-meta{white-space:normal;}.hb .hb-all{margin-left:0;}}
</style>"""


def render_home(rows: list, today: _dt.date, stamp: str) -> str:
    """The homepage strip: pinned rows (an open reader deadline) first, soonest date first,
    then the most recently changed open cases, HOME_ROWS in all."""
    open_rows = [r for r in rows if not r["closed"]]
    pinned = sorted([r for r in open_rows if r["pinned"]], key=lambda r: r["next_date"])
    picks = (pinned + [r for r in open_rows if r not in pinned])[:HOME_ROWS]
    items = []
    for r in picks:
        lead = r["entries"][0][2] if r["entries"] else r["line"]
        meta_bits = [f"UPDATED {short(r['mod'])}"]
        if r["next_date"]:
            if r["deadline"]:
                meta_bits.append(f'<span class="hb-next hb-dl">DEADLINE {short(r["next_date"])}</span>')
            else:
                meta_bits.append(f'<span class="hb-next">NEXT {short(r["next_date"])}</span>')
        items.append(
            f'<li><span><a class="hb-name" href="{r["slug"]}">{esc(r["name"])}</a>'
            f'<span class="hb-pill hb-{home_tone(r)}">{esc(r["status"].upper())}</span></span>'
            f'<span class="hb-meta">{" &middot; ".join(meta_bits)}</span>'
            f'<p class="hb-lead">{esc(lead)}</p></li>')
    return (f"{HOME_BEGIN}\n{HOME_CSS}\n"
            '<section class="section hb"><div class="container narrow">'
            f'<div class="hb-head"><h2>Latest in Court</h2>'
            f'<a class="hb-all" href="current-mass-tort-cases">All {len(rows)} lawsuit groups &rarr;</a></div>'
            "<ul>" + "".join(items) + "</ul></div></section>\n" + HOME_END)


# The list's whole ruleset travels with the block, so the markup and its styling cannot drift.
# Each row is two lines: the name, then the status with "Updates" at the right. Two tap targets
# cover the row with no dead space: the right-hand strip (the Updates link, stretched to the
# row's height) opens the update page, and everything else opens the guide. On wide screens the
# list runs in two columns, then three. Night values: --ink-muted and --link come from the theme; the
# deadline red is the board's (#e07a5f on #161411).
CASES_CSS = """<style id="li-cases">
.hp-cases{list-style:none;margin:0;padding:0;border-top:1px solid var(--rule);}
.hp-cases li{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:baseline;align-content:start;gap:3px 12px;padding:10px 0 11px;border-bottom:1px solid var(--rule);}
.hp-cases a{border-bottom:0;}
.hp-cases .hp-case{grid-column:1 / -1;font-family:var(--display);font-weight:600;font-size:17px;line-height:1.25;color:var(--ink-strong);}
.hp-cases .hp-case::after{content:"";position:absolute;top:0;right:0;bottom:0;left:0;}
.hp-cases .hp-case:hover{color:var(--link);}
.hp-cases .hp-st{font-family:var(--sans);font-size:13px;line-height:1.35;color:var(--ink-muted);}
.hp-cases .hp-st-dl{color:#a2412a;font-weight:600;}
.hp-cases .hp-st-what{display:inline-block;}
.hp-cases .hp-upd{font-family:var(--sans);font-size:13.5px;font-weight:600;line-height:1.3;white-space:nowrap;}
.hp-cases .hp-upd::after{content:"";position:absolute;z-index:1;top:0;right:0;bottom:0;width:80px;}
@media (min-width:701px){.hp-cases{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:36px;}}
@media (min-width:960px){.hp-cases{grid-template-columns:repeat(3,minmax(0,1fr));}}
:root[data-theme="dark"] .hp-cases .hp-case:hover{color:#eea985;}
:root[data-theme="dark"] .hp-cases .hp-st-dl{color:#e07a5f;}
</style>"""


def mon_day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return d.strftime("%b") + f" {d.day}"


def render_cases(rows: list) -> str:
    """The homepage "Find Your Case" list: every row in PAGES, A to Z by the name in DIRECTORY."""
    items = []
    for r in rows:
        if r["slug"] not in DIRECTORY:
            print(f"::warning::{r['slug']} has no DIRECTORY line, left out of the homepage case list")
            continue
        guide, name, upd = DIRECTORY[r["slug"]]
        if r["deadline"]:
            status = (f'<span class="hp-st hp-st-dl">DEADLINE {mon_day(r["next_date"])}: '
                      f'<span class="hp-st-what">{esc(r["next_what"])}</span></span>')
        else:
            status = f'<span class="hp-st">{esc(r["status"])}</span>'
        items.append((name.lower(),
                      f'<li><a class="hp-case" href="{guide}">{esc(name)}</a>{status}'
                      f'<a class="hp-upd" href="{upd or r["slug"]}" aria-label="{esc(name)} updates">Updates &rarr;</a></li>'))
    items.sort(key=lambda it: it[0])
    return (f"{CASES_BEGIN}\n{CASES_CSS}\n"
            '<ul class="hp-cases">\n' + "\n".join(it[1] for it in items) + "\n</ul>\n" + CASES_END)


COVER_BEGIN = "<!-- LI-COVERAGE:BEGIN -->"
COVER_END = "<!-- LI-COVERAGE:END -->"
# Pages about one lawsuit whose file name has no "-v-". A "-v-" page counts by itself.
SINGLE_SUIT_PAGES = {"chatgpt-overdose-lawsuit-scott", "chatgpt-fsu-shooting-lawsuit",
                     "hugging-face-hack-openai-liability", "meta-new-mexico-child-safety-verdict"}


def coverage(rows: list) -> str:
    """The homepage line on what the site covers, counted from the files on every run.
    lawsuit groups: the board's rows. dockets: each MDL in data/mdl_counts.json that a page names.
    single lawsuits: the -v- pages and SINGLE_SUIT_PAGES."""
    pages = {f[:-5]: open(f, encoding="utf-8").read() for f in os.listdir(".") if f.endswith(".html")}
    named = {n for p in pages.values() for n in re.findall(r"\bMDL (?:No\. ?)?(\d{4})\b", p)}
    dockets = len(named & set(load_counts().get("mdls", {})))
    suits = sum(1 for slug in pages if "-v-" in slug or slug in SINGLE_SUIT_PAGES)
    return (f"{COVER_BEGIN}We cover {len(rows)} lawsuit groups, {dockets} federal MDL dockets "
            f"and {suits} single lawsuits.{COVER_END}")


def write_home(rows: list, today: _dt.date, stamp: str, dry_run: bool) -> bool:
    """Put the strip and the case list into index.html. Returns True when the file was written."""
    if not os.path.exists(HOME):
        print(f"::warning::{HOME} not found, homepage strip and case list skipped")
        return False
    with open(HOME, encoding="utf-8") as fh:
        home = fh.read()
    new = home
    block = render_home(rows, today, stamp)
    if HOME_BEGIN in new and HOME_END in new:
        start, end = new.index(HOME_BEGIN), new.index(HOME_END) + len(HOME_END)
        new = new[:start] + block + new[end:]
    elif HOME_ANCHOR in new:
        new = new.replace(HOME_ANCHOR, HOME_ANCHOR + "\n\n" + block + "\n", 1)
    else:
        print(f"::warning::{HOME} has neither the LI-BOARD markers nor the credibility-strip anchor, strip skipped")
    strip_changed = new != home

    before = new
    cases = render_cases(rows)
    if CASES_BEGIN in new and CASES_END in new:
        start, end = new.index(CASES_BEGIN), new.index(CASES_END) + len(CASES_END)
        new = new[:start] + cases + new[end:]
    elif CASES_SEED.search(new):
        new = CASES_SEED.sub(lambda _: cases, new, count=1)
    else:
        print(f"::warning::{HOME} has neither the LI-CASES markers nor a <ul class=\"hp-cases\">, case list skipped")
    if COVER_BEGIN in new and COVER_END in new:
        start, end = new.index(COVER_BEGIN), new.index(COVER_END) + len(COVER_END)
        new = new[:start] + coverage(rows) + new[end:]
    cases_changed = new != before

    if not strip_changed:
        print("homepage strip unchanged")
    if not cases_changed:
        print("homepage case list unchanged")
    if new == home:
        return False
    what = " and ".join(w for w, c in (("strip", strip_changed), ("case list", cases_changed)) if c)
    if dry_run:
        print(f"homepage {what} would change")
        return False
    with open(HOME, "w", encoding="utf-8") as fh:
        fh.write(new)
    print(f"wrote {HOME} (homepage {what})")
    return True


# The board link reads "One of N lawsuit groups"; a page that covers many suits reads "All N".
LINK_HUBS = {"openai-lawsuits"}


def write_page_links(count: int, dry_run: bool) -> list:
    """Put the board link on every update page. Returns the files written (or that would be)."""
    written = []
    for slug, *_ in PAGES:
        path = f"{slug}.html"
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        # case_links rebuilds the page's whole link line: one block per board, below the
        # case-review strip. A page uploaded from an old copy is converted on the way.
        new = case_links.set_link(page, "board", case_links.board_link(count, hub=slug in LINK_HUBS))
        if new is None:
            print(f"::warning::{path} has no case-review strip and no <p class=\"article-date\">, board link skipped")
            continue
        if new == page:
            continue
        written.append(path)
        if not dry_run:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)
    verb = "would get" if dry_run else "got"
    print(f"board link: {len(written)} update page(s) {verb} it" + (": " + ", ".join(written) if written else ""))
    return written


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="write even when the rows did not change")
    ap.add_argument("--today", default="", help="YYYY-MM-DD, for tests")
    args = ap.parse_args()
    today = _dt.date.fromisoformat(args.today) if args.today else _dt.date.today()

    if not os.path.exists(OUT):
        sys.exit(f"{OUT} not found; the generator rewrites the existing page's <main>")
    with open(OUT, encoding="utf-8") as fh:
        shell = fh.read()
    m = re.search(r"<!-- board:rows:([0-9a-f]{16}):(\d{4}-\d{2}-\d{2}) -->", shell)
    old_digest, old_stamp = (m.group(1), m.group(2)) if m else ("", "")

    rows = read_rows(today)
    if not rows:
        sys.exit("no rows read; nothing written")
    digest = rows_digest(rows, today)
    changed = digest != old_digest
    stamp = today.isoformat() if (changed or not old_stamp) else old_stamp

    week = sum(1 for r in rows if not r["closed"] and (today - _dt.date.fromisoformat(r["mod"])).days <= WEEK)
    desc = (f"Where every mass tort we track stands as of {long_(stamp)}: {week} changed this week, "
            f"with the latest court dates, case counts and deadlines on one page.")
    main_html = f'<main id="main" class="content-page">\n<!-- board:rows:{digest}:{stamp} -->\n' + render_main(rows, today, stamp) + "\n</main>"
    out = re.sub(r'<main id="main" class="content-page">.*?</main>', lambda _: main_html, shell, count=1, flags=re.S)
    out = set_head(out, stamp, desc)
    out = re.sub(r"(<strong>Last Updated:</strong>\s*)(?:<time[^>]*>[^<]*</time>|[A-Z][a-z]+ \d{1,2}, \d{4})",
                 lambda mm: mm.group(1) + f'<time datetime="{stamp}">{long_(stamp)}</time>', out, count=1)

    print(f"{len(rows)} rows, {week} changed in the last {WEEK} days, rows digest {digest}"
          + (" (changed)" if changed else " (unchanged)"))
    if args.dry_run:
        for r in rows:
            print(f"  {r['mod']}  {r['name']:<28} {r['status']:<22} entries {len(r['entries']):>2}  next {r['next_date'] or '-'}")
        write_home(rows, today, stamp, dry_run=True)
        write_page_links(len(rows), dry_run=True)
        return 0
    if not changed and not args.force:
        print("rows unchanged; file left alone")
    else:
        with open(OUT, "w", encoding="utf-8") as fh:
            fh.write(out)
        print(f"wrote {OUT}, stamp {stamp}")
    # The strip follows the board's stamp, so the two never disagree about the date.
    write_home(rows, today, stamp, dry_run=False)
    write_page_links(len(rows), dry_run=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
