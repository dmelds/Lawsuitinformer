#!/usr/bin/env python3
"""
Put the status rail on the update pages, and keep it current.

What it is. One small block per update page that says where the case stands: the status,
the next court date, and the newest dated entry. On a phone it is a short card under the
case-review buttons, so a reader sees where the case stands before the long sections. On a
wide screen (1180px and up) the same block moves into the empty space to the right of the
text and stays in view while the reader scrolls. There it also carries links to the page's
main sections and one case-review button.

Why it exists (12/7/26). Over the 28 days to 12/7/26, leaving Google out, desktop readers
made 1,471 of the 2,224 sessions on the update pages, and 3.7% of those sessions clicked a
case-review button. Phone readers clicked in 7.0% of theirs. On a 1366px screen the text
column is 680px wide with about 340px empty on each side, the page runs 23 to 24 screens,
and the case-review buttons leave the screen after the first one. Nothing stayed in view.
On a phone the status heading started 2.3 screens down on the Roundup page and 3.9 on talc.

Where the words come from. Nothing here is written by hand. Each line is read from the page
itself, the same way generate_status_board.py reads it for the board:

    Status    <meta name="li:status">
    Expected next   <meta name="li:next" content="YYYY-MM-DD|what">, shown only while the
              date has not passed (the daily run drops it the morning after)
    Latest    the newest entry of the page's dev-list, linked to that entry. A monthly
              Panel count entry is passed over when the page has any other entry
    Links     the status heading, the dated-entries heading and the what-to-watch heading,
              each only when the heading has an id
    Button    the Center form the page's own hero strip points to, with the strip's campaign
              and its own slot, <strip prefix>_rail (talcupd_hero_ovarian -> talcupd_rail).
              It carries no situation value: one button cannot know the reader's situation,
              and check_situation_params.py asks for one on hero buttons only. A page with
              no hero strip gets no button.

So a page edit that changes the status, the next date or the newest entry changes the rail
on the next run. The workflow runs on every push of an update page, and once a day.

Which pages: the status board's PAGES (generate_status_board.py), minus SKIP, minus any page
in HOLD whose date has not come. HOLD keeps the rail off a page while a test edit on it is
still being read, since a new case-review link would blur that read. The daily run puts the
rail on a held page the first morning after its date. A page that leaves the list loses its
rail on the next run.

The edit ledger in network-ops reads a new case-review link as a test edit. So the run that
first puts the rail on a page opens that page's usual 14-day test window. Later runs change
words only and open nothing.

The block sits between <!-- LI-RAIL:BEGIN --> and <!-- LI-RAIL:END -->, below the hero strip
and its small line of board links, above the folded boxes. A later run replaces it where it
sits. A page handover must keep the markers and everything inside them, and must never edit
the text between them: the next run overwrites it. Its styles ride in the page's <head>
between <!-- LI-RAIL-CSS:BEGIN --> and END, because style.css loads late.

The rail carries no date stamp of its own, so check_date_consistency.py has nothing new to
compare with dateModified. The rail is navigation: it never moves a page's dateModified or
visible stamp, and the workflow commits with [skip lastmod].

The rail's links point at ids on the page. A page edit that removes one of those ids fails
check_date_consistency.py ("link to #... has no target") until this script runs again, so
keep the status, dated-entries and what-to-watch headings' ids when rewriting a page.

    python3 add_status_rail.py            # write the pages that changed
    python3 add_status_rail.py --dry-run  # list what would change, write nothing
    python3 add_status_rail.py --check    # exit 1 when a listed page lacks the current rail
    python3 add_status_rail.py --list     # print the page files that carry the rail
    python3 add_status_rail.py --today 2026-12-10   # run as if it were that day (for testing)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import importlib.util
import os
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))

# The hub keeps its own layout (LAYOUT_EXEMPT in check_date_consistency.py) and carries
# several strips, so it has no single form for the button.
SKIP = {"openai-lawsuits"}
# Olympus (on the board 1/1/27) has no rail yet. The rail adds a case-review button, and David
# has not seen it on that page. Take the slug out once he says yes.
SKIP |= {"olympus-scope-infection-lawsuit"}

# slug -> first day the rail may go on. Each page here had a test edit still being read on
# 12/7/26 (wire.v_edit_scores, hold_until): the rail waits until the day after the read.
HOLD = {
    "afff-lawsuit-updates": "2026-12-10",
    "paraquat-lawsuit-updates": "2026-12-10",
    "talcum-powder-lawsuit-updates": "2026-12-10",
    "tylenol-lawsuit-updates": "2026-12-13",
    "depo-provera-lawsuit-updates": "2026-12-19",
    "suboxone-lawsuit-updates": "2026-12-19",
}

BEGIN, END = "<!-- LI-RAIL:BEGIN -->", "<!-- LI-RAIL:END -->"
CBEGIN, CEND = "<!-- LI-RAIL-CSS:BEGIN -->", "<!-- LI-RAIL-CSS:END -->"

BUTTON = "Ask for a free case review"
NOTE = "Free review. Submitting does not create an attorney-client relationship."
LEAD_MAX = 150          # characters of the newest entry's lead sentence
# The label of the next-date line has to hold the word "expected". check_date_consistency.py
# reads a date later than dateModified as an error when its sentence has a past-tense verb
# and none of its scheduling words ("expected", "set for", "due"). The line is its own
# sentence, ending in a period, and this label is what makes it read as a scheduled date
# whatever the words of li:next are. With the label "Next" and no periods, five pages failed
# the gate on 12/7/26 because the line ran into the verbs of the Latest line.
NEXT_LABEL = "Expected next"

# Below 1180px the block is a card in the text column. From 1180px the page is 1080px wide
# with a 680px column in the middle, and the rail takes 212px to the right of it, 24px from
# the column. The cutoff was 1280px with a 232px rail until 12/7/26, when a 1,204px Safari
# window on a laptop got the card instead of the rail. The
# rail is placed against <main>, not against its parent: the PFAS update page wraps its text
# in a div, and a child-only rule left the rail in the column there.
CSS = """<style id="li-rail-css">
.li-rail{margin:0 auto 28px;font-family:var(--sans);font-size:14px;line-height:1.5;color:var(--ink)}
.li-rail-in{padding:14px 16px;background:var(--bg-alt);border:1px solid var(--border);border-left:3px solid var(--amber);border-radius:var(--radius)}
.li-rail .li-rail-name{margin:0 0 8px;padding:0;font-family:var(--sans);font-size:11px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--ink-muted)}
.li-rail .li-rail-row{margin:0 0 6px;padding:0;font-family:var(--sans);font-size:14px;line-height:1.5;color:var(--ink)}
.li-rail .li-rail-row:last-of-type{margin-bottom:0}
.li-rail .li-rail-k{margin-right:6px;font-size:11px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-muted)}
.li-rail .li-rail-status{font-weight:600;color:var(--ink-strong)}
.li-rail a{color:var(--link);border-bottom:1px solid rgba(176,74,47,.3);text-decoration:none}
.li-rail a:hover{color:var(--link-hover);border-bottom-color:var(--link-hover)}
.li-rail a:focus-visible{outline:2px solid var(--link);outline-offset:2px}
.li-rail .li-rail-wide{display:none}
@media (min-width:1180px){
html main.content-page{position:relative}
html main.content-page aside.li-rail{position:absolute;top:0;bottom:0;left:calc(50% + 364px);width:212px;max-width:none;margin:0;padding-top:52px;box-sizing:border-box;pointer-events:none}
.li-rail-in{position:sticky;top:96px;max-height:calc(100vh - 120px);overflow:auto;padding:16px 16px 14px;pointer-events:auto}
.li-rail .li-rail-wide{display:block}
.li-rail .li-rail-row{margin-bottom:10px}
.li-rail .li-rail-k{display:block;margin:0 0 1px}
.content-page .li-rail ul.li-rail-jump{list-style:none;max-width:none;margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--border)}
.li-rail .li-rail-jump li{margin:0 0 6px;padding:0;font-family:var(--sans);font-size:13.5px;line-height:1.4}
.li-rail a.li-rail-btn{display:flex;align-items:center;justify-content:center;margin:14px 0 0;padding:11px 12px;min-height:44px;box-sizing:border-box;background:var(--amber);color:#1a1306;border:1px solid var(--amber);border-radius:999px;font-size:13.5px;font-weight:600;line-height:1.3;text-align:center}
.li-rail a.li-rail-btn:hover{background:var(--amber-bright);border-color:var(--amber-bright);color:#1a1306}
.li-rail p.li-rail-note{margin:8px 0 0;padding:0;font-family:var(--sans);font-size:11.5px;line-height:1.45;color:var(--ink-muted)}
}
@media print{.li-rail{display:none}}
</style>"""

STATUS_H2 = re.compile(r"^where\b.*\b(stands?|sits?)\b|current status|right now", re.I)
WATCH_H2 = re.compile(r"\bwhat to watch\b", re.I)
H2 = re.compile(r"<h2\b([^>]*)>(.*?)</h2>", re.S | re.I)
DEV_UL = re.compile(r'<ul\b[^>]*class="[^"]*\bdev-list\b[^"]*"', re.I)
STRIP = re.compile(r'<div\b[^>]*class="[^"]*\bhero-action-strip\b[^"]*"', re.I)
HERO_BTN = re.compile(r'<a\b[^>]*class="[^"]*\bhero-action-btn\b[^"]*"[^>]*href="([^"]+)"'
                      r'|<a\b[^>]*href="([^"]+)"[^>]*class="[^"]*\bhero-action-btn\b', re.I)
CASE_LINKS_END = "<!-- LI-CASE-LINKS:END -->"
FOLD_BEGIN = "<!-- LI-FOLD:BEGIN -->"


def load_board():
    spec = importlib.util.spec_from_file_location("board", os.path.join(ROOT, "generate_status_board.py"))
    mod = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, sys.argv[:1]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def text(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", s)).split())


def long_(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return d.strftime("%B") + f" {d.day}, {d.year}"


def month_day(iso: str, today: _dt.date) -> str:
    """'December 4' in the current year, 'December 4, 2025' otherwise."""
    d = _dt.date.fromisoformat(iso)
    return d.strftime("%B") + f" {d.day}" + ("" if d.year == today.year else f", {d.year}")


def clip(s: str, n: int) -> str:
    """The lead sentence, cut at a word when it runs long. No ellipsis: the link opens the entry."""
    s = s.rstrip(" .")
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(" ,;:")


def div_end(page: str, start: int) -> int:
    """Index just past the </div> that closes the <div> opening at start."""
    depth = 0
    for m in re.finditer(r"<div\b|</div>", page[start:]):
        depth += 1 if m.group(0) != "</div>" else -1
        if depth == 0:
            return start + m.end()
    return -1


def main_span(page: str) -> tuple:
    a = page.find("<main")
    b = page.find("</main>", a)
    return (a, b) if a != -1 and b != -1 else (-1, -1)


def heading_ids(page: str) -> dict:
    """{'status': id, 'recent': id, 'watch': id} for the headings that have an id."""
    a, b = main_span(page)
    main = page[a:b]
    heads = [(m.start(), re.search(r'\bid="([^"]+)"', m.group(1)), text(m.group(2))) for m in H2.finditer(main)]
    out = {}
    ul = DEV_UL.search(main)
    if ul:
        before = [h for h in heads if h[0] < ul.start()]
        if before and before[-1][1]:
            out["recent"] = before[-1][1].group(1)
    for _, hid, words in heads:
        if not hid:
            continue
        if "status" not in out and STATUS_H2.search(words) and hid.group(1) != out.get("recent"):
            out["status"] = hid.group(1)
        if "watch" not in out and WATCH_H2.search(words):
            out["watch"] = hid.group(1)
    return out


def rail_link(page: str, slug: str) -> str:
    """The case-review link for the rail, built from the page's first hero button. '' with no strip."""
    a, b = main_span(page)
    m = HERO_BTN.search(page, a, b)
    if not m:
        return ""
    href = html.unescape(m.group(1) or m.group(2))
    parts = urlsplit(href)
    if parts.netloc != "lawsuit.center":
        return ""
    q = dict(parse_qsl(parts.query, keep_blank_values=True))
    slot = q.get("utm_content", "")
    prefix = slot.split("_hero")[0] if "_hero" in slot else re.sub(r"[^a-z0-9]+", "_", slug.lower()).strip("_")
    keep = [("utm_source", q.get("utm_source", "lawsuitinformer")),
            ("utm_medium", q.get("utm_medium", "referral")),
            ("utm_campaign", q.get("utm_campaign", "status_rail")),
            ("utm_content", f"{prefix}_rail")]
    return f"https://lawsuit.center{parts.path}?" + "&amp;".join(f"{k}={esc(v)}" for k, v in keep)


def build(board, page: str, slug: str, name: str, today: _dt.date) -> str:
    """The rail block for one page, markers included."""
    status = board.meta(page, "li:status")
    rows = []
    if status:
        rows.append(f'<p class="li-rail-row"><span class="li-rail-k">Status</span> '
                    f'<span class="li-rail-status">{esc(status)}</span></p>')
    nxt = board.meta(page, "li:next")
    if "|" in nxt:
        d, what = (x.strip() for x in nxt.split("|", 1))
        try:
            if _dt.date.fromisoformat(d) >= today and what:
                rows.append(f'<p class="li-rail-row"><span class="li-rail-k">{NEXT_LABEL}</span> '
                            f'<time datetime="{d}">{month_day(d, today)}</time>: {esc(what.rstrip(" ."))}.</p>')
        except ValueError:
            print(f"::warning::{slug}.html li:next has a bad date: {nxt!r}")
    entries = board.dev_entries(page, slug)
    if entries:
        # A monthly Panel count entry is passed over when the page has any other entry:
        # the count is already in the status section, and a ruling tells the reader more.
        iso, _kind, lead, anchor = next((e for e in entries if e[1] != "count"), entries[0])
        target = anchor.split("#", 1)[1] if "#" in anchor else ""
        when = f'<time datetime="{iso}">{month_day(iso, today)}</time>'
        if target and f'id="{target}"' in page:
            when = f'<a href="#{esc(target)}">{when}</a>'
        rows.append(f'<p class="li-rail-row"><span class="li-rail-k">Latest</span> '
                    f'{when}: {esc(clip(lead, LEAD_MAX))}.</p>')
    if not rows:
        return ""
    ids = heading_ids(page)
    jump = [(ids.get("status"), "Where it stands"), (ids.get("recent"), "What happened recently"),
            (ids.get("watch"), "What to watch next")]
    jump = [(i, lab) for i, lab in jump if i]
    wide = []
    if jump:
        wide.append('      <ul class="li-rail-jump li-rail-wide">\n'
                    + "".join(f'        <li><a href="#{esc(i)}">{lab}</a></li>\n' for i, lab in jump)
                    + "      </ul>")
    link = rail_link(page, slug)
    if link:
        wide.append(f'      <a class="li-rail-btn li-rail-wide" href="{link}" rel="noopener">{BUTTON}</a>')
        wide.append(f'      <p class="li-rail-note li-rail-wide">{NOTE}</p>')
    body = "\n".join(["      " + r for r in rows] + wide)
    return (f"{BEGIN}\n"
            f'  <aside class="li-rail" aria-label="Case status">\n'
            f'    <div class="li-rail-in">\n'
            f'      <p class="li-rail-name">{esc(name)}</p>\n'
            f"{body}\n"
            f"    </div>\n"
            f"  </aside>\n"
            f"  {END}")


def strip_block(page: str) -> str:
    """The page without the rail block and its styles."""
    page = re.sub(r"[ \t]*" + re.escape(CBEGIN) + r".*?" + re.escape(CEND) + r"\n?", "", page, flags=re.S)
    # The block, its line break, and the blank line apply() added when the block went in
    # between a blank line and a line of markup.
    page = re.sub(r"(?P<pre>\n\n)?[ \t]*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?(?P<post>\n)?",
                  lambda m: (m.group("pre") or "") + ("" if m.group("pre") else (m.group("post") or "")),
                  page, flags=re.S)
    return page


def place(page: str) -> int:
    """Where a new rail goes: below the hero strip and its line of board links, else above the
    folded boxes, else above the first <h2> of <main>. -1 when the page has none of them."""
    a, b = main_span(page)
    if a == -1:
        return -1
    first_h2 = page.find("<h2", a, b)
    limit = first_h2 if first_h2 != -1 else b
    s = STRIP.search(page, a, limit)
    if s:
        end = div_end(page, s.start())
        if end != -1:
            links = page.find(CASE_LINKS_END, end, limit)
            if links != -1 and not re.sub(r"<!--.*?-->|<p class=\"case-also\".*?</p>", "", page[end:links], flags=re.S).strip():
                end = links + len(CASE_LINKS_END)
            nl = page.find("\n", end)
            return nl + 1 if nl != -1 else end
    fold = page.find(FOLD_BEGIN, a, limit)
    anchor = fold if fold != -1 else first_h2
    if anchor == -1:
        return -1
    return page.rfind("\n", 0, anchor) + 1


def apply(page: str, block: str) -> str:
    """The page with this rail block (and the styles) in place. '' block takes the rail off."""
    if not block:
        return strip_block(page)
    css = f"{CBEGIN}\n{CSS}\n{CEND}\n"
    if CBEGIN in page:
        page = re.sub(re.escape(CBEGIN) + r".*?" + re.escape(CEND) + r"\n?", lambda _m: css, page, count=1, flags=re.S)
    else:
        head = page.find("</head>")
        if head == -1:
            return ""
        page = page[:head] + css + page[head:]
    if BEGIN in page:
        return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _m: block, page, count=1, flags=re.S)
    at = place(page)
    if at == -1:
        return ""
    # The block takes the spacing of the spot it goes into. Where a blank line stood above
    # that spot and none below it, one is added below: fold_update_tops.py keeps a blank line
    # above its group and would rewrite the page to put it back. strip_block() undoes every
    # case, so putting the rail on a page and taking it off leaves the file as it was.
    gap = "\n\n" if page[at - 2:at] == "\n\n" and page[at:at + 1] != "\n" else "\n"
    return page[:at] + "  " + block + gap + page[at:]


def check_links(page: str, slug: str) -> list:
    """Problems with the finished page: a rail link with no target, or a slot used twice."""
    out = []
    m = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), page, re.S)
    if not m:
        return out
    ids = set(re.findall(r'\bid="([^"]+)"', page))
    for target in re.findall(r'href="#([^"]+)"', m.group(1)):
        if target not in ids:
            out.append(f"{slug}.html: the rail links to #{target}, which the page does not have")
    slots = re.findall(r"utm_content=([A-Za-z0-9_\-]+)", re.sub(r"<!--(?! LI-).*?-->", "", page, flags=re.S))
    rail_slots = re.findall(r"utm_content=([A-Za-z0-9_\-]+)", m.group(1))
    for sl in rail_slots:
        if slots.count(sl) > 1:
            out.append(f"{slug}.html: slot {sl} is used by {slots.count(sl)} links")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--today", help="YYYY-MM-DD, for testing")
    args = ap.parse_args()

    os.chdir(ROOT)
    today = (_dt.date.fromisoformat(args.today) if args.today
             else _dt.datetime.now(ZoneInfo("America/Bogota")).date())
    board = load_board()
    names = {row[0]: row[1] for row in board.PAGES}
    listed = [s for s in names if s not in SKIP]

    if args.list:
        for slug in listed:
            path = slug + ".html"
            if os.path.exists(path) and BEGIN in open(path, encoding="utf-8").read():
                print(path)
        return 0

    changed, held, problems, stale = [], [], [], []
    for slug in list(names):
        path = slug + ".html"
        if not os.path.exists(path):
            if slug in listed:
                problems.append(f"{path} is on the status board and missing from the repo")
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        wanted = slug in listed
        if wanted and slug in HOLD and today < _dt.date.fromisoformat(HOLD[slug]):
            held.append(f"{path} (from {HOLD[slug]})")
            wanted = False
        block = build(board, page, slug, names[slug], today) if wanted else ""
        if wanted and not block:
            problems.append(f"{path} has no li:status, no li:next and no dated entry to show")
            continue
        new = apply(page, block)
        if not new:
            problems.append(f"{path} has no </head> or no place for the rail")
            continue
        problems += check_links(new, slug)
        if new != page:
            (stale if args.check else changed).append(path)
            if not args.dry_run and not args.check:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)

    for p in problems:
        print(f"::error::{p}")
    if held:
        print("held, test still being read: " + ", ".join(held))
    if args.check:
        print("rail current on every listed page" if not stale else "rail missing or out of date: " + ", ".join(stale))
        return 1 if (stale or problems) else 0
    verb = "would change" if args.dry_run else "changed"
    print(f"status rail: {len(changed)} page(s) {verb}" + (": " + ", ".join(changed) if changed else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
