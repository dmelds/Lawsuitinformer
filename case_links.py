#!/usr/bin/env python3
"""
case_links.py — the one small line of board links on a case page.

Three generators each own one link on a case page:

  generate_status_board.py     "One of 26 lawsuit groups"   -> current-mass-tort-cases
  generate_congress_board.py   "2 bills in Congress"        -> mass-tort-bills-in-congress#<case>
  generate_state_board.py      "3 state laws"               -> state-laws-on-mass-tort-cases#<case>

Until 12/1/26 each one wrote its own full-size line under the page's Last
updated stamp. On a phone that stacked up to three two-line rust links
between the date and the intro, ahead of the case-review strip, so the first
thing a reader could tap was a link away from the page.

Now the three links share one small grey line, and that line sits below the
case-review strip (.hero-action-strip). A page with no strip keeps the line
under the stamp. Each generator still owns only its own link, between its own
markers, and calls set_link() here to put it in place:

  <!-- LI-CASE-LINKS:BEGIN -->
  <p class="case-also" style="...">
    <!-- LI-BOARD-LINK:BEGIN -->
    <a href="current-mass-tort-cases" ...>One of 26 lawsuit groups</a>
    <!-- LI-BOARD-LINK:END -->
    <!-- LI-CONGRESS-LINK:BEGIN -->
    <a href="mass-tort-bills-in-congress#talcum-powder" ...>2 bills in Congress</a>
    <!-- LI-CONGRESS-LINK:END -->
  </p>
  <!-- LI-CASE-LINKS:END -->

set_link() rebuilds the whole line every time, so it also:
  - converts a page still carrying the old full-size lines (first run after
    this file lands, or a page uploaded later from an old copy),
  - drops doubled blocks,
  - moves the line back below the strip if a page edit left it elsewhere.
A page handover must keep the LI-CASE-LINKS markers and everything inside.

The styles are inline on purpose. style.css loads after first paint, so a
class-only line would draw at body size and then shrink. The colors are the
site's own tokens, so dark mode follows without its own rule.

Run by hand to see or apply the conversion without waiting for the boards:

  python case_links.py --dry-run     list the pages that would change
  python case_links.py               convert every page that carries a line
"""
from __future__ import annotations

import argparse
import os
import re
import sys

WRAP_BEGIN, WRAP_END = "<!-- LI-CASE-LINKS:BEGIN -->", "<!-- LI-CASE-LINKS:END -->"
MARKS = {
    "board": ("<!-- LI-BOARD-LINK:BEGIN -->", "<!-- LI-BOARD-LINK:END -->"),
    "congress": ("<!-- LI-CONGRESS-LINK:BEGIN -->", "<!-- LI-CONGRESS-LINK:END -->"),
    "state": ("<!-- LI-STATE-LINK:BEGIN -->", "<!-- LI-STATE-LINK:END -->"),
}
ORDER = ("board", "congress", "state")

BOARD_SLUG = "current-mass-tort-cases"

# 14px at 1.7 gives each link a 24px-tall row, so two wrapped rows on a phone
# are still separate tap targets.
P_STYLE = ("display:flex;flex-wrap:wrap;gap:4px 22px;margin:{margin};"
           "font-family:var(--sans);font-size:14px;line-height:1.7;color:var(--ink-muted)")
# Side margins are auto, not 0 (changed 12/7/26). style.css centers the 680px text
# column on a wide screen with auto side margins, and an inline "0" overrode them:
# the line sat 180px left of the column on every desktop page that carries it.
# On a phone the line fills the width, so auto changes nothing there.
MARGIN_AFTER_STRIP = "0 auto 28px"      # the strip's own 28px bottom margin sits above it
MARGIN_UNDER_STAMP = "-12px auto 24px"  # pulled up to read as part of the stamp block
A_STYLE = "color:inherit;border-bottom-color:var(--border-strong)"

STAMP = re.compile(r'<p class="article-date">.*?</p>', re.S)
STRIP = re.compile(r'<div\b[^>]*class="[^"]*\bhero-action-strip\b[^"]*"[^>]*>', re.I)
DIV = re.compile(r"<div\b|</div\s*>", re.I)
ANCHOR = re.compile(r"<a\b[^>]*>.*?</a>", re.S | re.I)
HREF = re.compile(r'href="([^"]*)"', re.I)


# ---------------------------------------------------------------- the three links

def _a(href: str, label: str) -> str:
    return f'<a href="{href}" style="{A_STYLE}">{label}</a>'


def board_link(count: int, hub: bool = False) -> str:
    """hub: a page that covers many suits (the OpenAI hub) is not "one of" the groups."""
    label = (f"All {count} lawsuit groups we follow" if hub
             else f"One of {count} lawsuit groups")
    return _a(BOARD_SLUG, label)


def congress_link(n: int, href: str) -> str:
    return _a(href, "1 bill in Congress" if n == 1 else f"{n} bills in Congress")


def state_link(laws: int, bills: int, href: str) -> str:
    parts = []
    if laws:
        parts.append(f"{laws} state law{'s' if laws != 1 else ''}")
    if bills:
        parts.append(f"{bills} state bill{'s' if bills != 1 else ''}")
    return _a(href, " and ".join(parts))


# ---------------------------------------------------------------- reading a page

def _from_old_line(key: str, inner: str) -> str:
    """The new link for one of the old full-size lines, read from its own words."""
    text = re.sub(r"<[^>]+>", " ", inner)
    href = HREF.search(inner)
    href = href.group(1) if href else ""
    if key == "board":
        m = re.search(r"one of (\d+) we track", text)
        if not m:
            return ""
        return board_link(int(m.group(1)), hub="This case is" not in text)
    if key == "congress":
        m = re.search(r"weighing (\d+) bills", text)
        n = int(m.group(1)) if m else (1 if "weighing a bill" in text else 0)
        return congress_link(n, href) if n and href else ""
    laws = re.search(r"(\d+) state laws?", text)
    bills = re.search(r"(\d+) state bills?", text)
    laws, bills = (int(laws.group(1)) if laws else 0), (int(bills.group(1)) if bills else 0)
    return state_link(laws, bills, href) if (laws or bills) and href else ""


def read_links(page: str) -> dict:
    """key -> the <a> each generator last wrote on this page, old line or new."""
    out = {}
    for key, (begin, end) in MARKS.items():
        i = page.find(begin)
        j = page.find(end, i) if i != -1 else -1
        if j == -1:
            continue
        inner = page[i + len(begin):j]
        if "board-link" in inner:                      # the old full-size <p>
            link = _from_old_line(key, inner)
        else:
            m = ANCHOR.search(inner)
            link = m.group(0) if m else ""
        if link:
            out[key] = link
    return out


def _strip_blocks(page: str) -> str:
    """The page with the line and every loose link block taken out."""
    lead = r"\n*[ \t]*"
    page = re.sub(lead + re.escape(WRAP_BEGIN) + r".*?" + re.escape(WRAP_END), "", page, flags=re.S)
    for begin, end in MARKS.values():
        page = re.sub(lead + re.escape(begin) + r".*?" + re.escape(end), "", page, flags=re.S)
    return page


def _strip_end(page: str) -> int:
    """Index just past the closing </div> of the first case-review strip, or -1."""
    m = STRIP.search(page)
    if not m:
        return -1
    depth = 1
    for d in DIV.finditer(page, m.end()):
        depth += 1 if d.group(0)[1] != "/" else -1
        if depth == 0:
            return d.end()
    return -1


def render(links: dict, under_stamp: bool) -> str:
    margin = MARGIN_UNDER_STAMP if under_stamp else MARGIN_AFTER_STRIP
    rows = []
    for key in ORDER:
        if key in links:
            begin, end = MARKS[key]
            rows.append(f"    {begin}\n    {links[key]}\n    {end}")
    return (f"{WRAP_BEGIN}\n"
            f'  <p class="case-also" style="{P_STYLE.format(margin=margin)}">\n'
            + "\n".join(rows) + "\n"
            f"  </p>\n"
            f"  {WRAP_END}")


# ---------------------------------------------------------------- the one entry point

def set_link(page: str, key: str, link: str) -> str | None:
    """The page with `key`'s link set to `link` ("" takes it off) and the line rebuilt in
    place. None when the page has neither a case-review strip nor a Last updated stamp to
    hang the line on."""
    links = read_links(page)
    if link:
        links[key] = link
    else:
        links.pop(key, None)
    bare = _strip_blocks(page)
    if not links:
        return bare
    at = _strip_end(bare)
    under_stamp = at == -1
    if under_stamp:
        m = STAMP.search(bare)
        if not m:
            return None
        at = m.end()
    return bare[:at] + "\n\n  " + render(links, under_stamp) + bare[at:]


def refresh(page: str) -> str | None:
    """The page with its line rebuilt from the links already on it."""
    links = read_links(page)
    if not links:
        return page
    key = next(k for k in ORDER if k in links)
    return set_link(page, key, links[key])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    changed = []
    for f in sorted(os.listdir(".")):
        if not f.endswith(".html"):
            continue
        with open(f, encoding="utf-8") as fh:
            page = fh.read()
        if not any(begin in page for begin, _ in MARKS.values()):
            continue
        new = refresh(page)
        if new is None:
            print(f"::warning::{f} has no case-review strip and no Last updated stamp; left as is")
            continue
        if new == page:
            continue
        changed.append(f)
        if not args.dry_run:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(new)
    verb = "would change" if args.dry_run else "changed"
    print(f"case links: {len(changed)} page(s) {verb}" + (": " + ", ".join(changed) if changed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
