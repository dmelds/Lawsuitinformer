#!/usr/bin/env python3
"""
Put the "Send them this page" button on Informer pages, and take it off pages no longer listed.

The button is one line: a short question and one button. On a phone it opens the phone's own
share menu (Messages, WhatsApp, email). On a computer it copies the page's link and says so.
It loads nothing from another site and sets no cookie.

Why it exists: readers of these pages rarely post them in public, and a link sent by text or
email arrives in GA4 as Direct, so no report could see it. The link this button hands over is
the page's canonical address with its own tags,

    ?utm_source=share&utm_medium=referral&utm_campaign=reader_share&utm_content=<slot>

so a visit that came from a forwarded link shows under source "share". A press of the button
is GA4 event "share" (the recommended event) with method "native" or "copy", content_type
"page", item_id the page slug, and slot.

PAGES is the whole control: add a line and run to put the button on a page, delete a line and
run to take it off. Each entry names the page, where the button goes, its slot, and its wording:

  h2:<id>      in front of that <h2>, which on an update page is the heading right after the
               status section. When the Ask a question box already sits there, the button goes
               in front of the box.
  before:<text> in front of the first line that contains <text>. House v. NCAA has no status
               heading, so its button goes in front of the folded notice. fold_update_tops.py
               moves that fold to the end of the stretch above the first <h2>, so a block
               placed after the fold would be reordered on the next fold run.
  ol:<id>      after the first </ol> inside the element with that id (the hub's steps), and the
               link opens at that id
  board        the status board, on the line after its THIS WEEK band (the board has had no
               hero strip since 12/15/26). generate_status_board.py
               rewrites the board's <main>, so it calls board_block() here and writes the same
               block in the same place. The two never disagree.

Placement keeps to the top half of the page. CTA clicks on this site fall to nothing below the
middle, so do not move the button under the dated list.

The button sits between <!-- LI-SHARE:BEGIN --> and <!-- LI-SHARE:END -->. A later run replaces
it in place, wherever it now sits, so a hand move survives. The button is navigation, so it
never moves a page's dateModified or visible stamp; the workflow commits with [skip lastmod].
A page is written only when its block changed. The visible text is under 20 words a page, so
the edit ledger in network-ops files the sweep as markup, not as a test edit.

Left off on purpose: the single-case AI pages (a send button beside the account of a death reads
wrong), the guides, and the asbestos pages.

    python3 add_share_button.py            # write the pages that changed
    python3 add_share_button.py --dry-run  # list what would change, write nothing
    python3 add_share_button.py --check    # exit 1 when a listed page lacks the current block
    python3 add_share_button.py --list     # print the page files that carry the button
"""

from __future__ import annotations

import argparse
import glob
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
BEGIN, END = "<!-- LI-SHARE:BEGIN -->", "<!-- LI-SHARE:END -->"
BLOCK = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
PLACED = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n\n?", re.S)
ASK_BEGIN, ASK_END = "<!-- LI-ASK:BEGIN -->", "<!-- LI-ASK:END -->"
BOARD = "current-mass-tort-cases"

# kind -> (question, button label)
WORDS = {
    "update": ("Know someone who needs these updates?", "Send them this page"),
    "page": ("Know someone this affects?", "Send them this page"),   # a news explainer: promises no updates
    "steps": ("Is someone else in your family handling the next steps?", "Send them these steps"),
    "board": ("Know someone who follows one of these cases?", "Send them this page"),
}
COPIED = "Link copied. Paste it into a text or an email."

# (page slug, where the button goes, utm_content slot, wording)
PAGES = [
    ("afff-lawsuit-updates", "h2:recent-developments", "afffupd_share", "update"),
    ("asbestos-lawsuit-updates", "h2:recent", "asbupd_share", "update"),
    ("depo-provera-lawsuit-updates", "h2:who-is-left-out", "depoupd_share", "update"),
    ("hair-relaxer-lawsuit-updates", "h2:recent-developments", "hrupd_share", "update"),
    ("house-ncaa-settlement-update", "before:<!-- LI-FOLD:BEGIN -->", "ncaa_share", "update"),
    ("ozempic-lawsuit-updates", "h2:recent-developments", "ozupd_share", "update"),
    ("paraquat-lawsuit-updates", "h2:recent-developments", "pqupd_share", "update"),
    ("pfas-water-contamination-lawsuit-update", "h2:recent-developments", "pfasupd_share", "update"),
    ("roundup-lawsuit-updates", "h2:recent-developments", "rupd_share", "update"),
    ("social-media-addiction-lawsuit-update", "h2:recent-developments", "smupd_share", "update"),
    ("suboxone-lawsuit-updates", "h2:recent-developments", "subupd_share", "update"),
    ("talcum-powder-lawsuit-updates", "h2:settlement", "talcupd_share", "update"),
    ("transvaginal-mesh-litigation-update", "h2:recent", "tvmupd_share", "update"),
    ("tylenol-lawsuit-updates", "h2:recent-developments", "tylupd_share", "update"),
    ("video-game-addiction-lawsuit-update", "h2:recent-developments", "vg_share", "update"),
    # Apple AirTag case guide (added 12/18/26): before the dated list, where the Ask box sits.
    ("apple-airtag-lawsuit", "h2:recent-developments", "airtag_share", "update"),
    # Spinal cord stimulator case guide (added 12/21/26): same place.
    ("spinal-cord-stimulator-lawsuit", "h2:recent-developments", "scs_share", "update"),
    # Olympus scope case guide (added 12/22/26): same place.
    ("olympus-scope-infection-lawsuit", "h2:recent-developments", "oly_share", "update"),
    # NEC baby formula case guide (added 12/22/26): same place.
    ("nec-baby-formula-lawsuit", "h2:recent-developments", "necf_share", "update"),
    # Dupixent lymphoma case guide (added 12/24/26): same place.
    ("dupixent-lymphoma-lawsuit", "h2:recent-developments", "dupx_share", "update"),
    # Engineered stone silicosis case guide (added 12/26/26): same place.
    ("engineered-stone-silicosis-lawsuit", "h2:recent-developments", "slc_share", "page"),
    # Cyclosporiasis case guide (added 12/26/26): same place.
    ("cyclosporiasis-lawsuit", "h2:recent-developments", "cyc_share", "page"),
    # Hernia mesh keeps status on hernia-mesh-lawsuit (set 11/6/26), so that page is the
    # cluster's update page here; the button goes right after its update section.
    ("hernia-mesh-lawsuit", "h2:what-is-hernia-mesh", "hml_share", "update"),
    # The AI hub: under the steps for a family, where a relative is the likely sender.
    ("openai-lawsuits", "ol:what-to-do", "hub_steps_share", "steps"),
    (BOARD, "board", "status_share", "board"),
]

esc = lambda s: html.escape(s, quote=True)  # noqa: E731

# Colors are the site's own tokens, so the dark theme follows without a second rule set. The
# button sits on var(--bg), not on the box's var(--bg-alt): the link color on --bg-alt measures
# 4.89:1 in the light theme, under the site's 5:1 line, and 5.19:1 on --bg.
CSS = """<style id="li-share-css">
.li-share{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:28px 0;padding:14px 18px;background:var(--bg-alt);border:1px solid var(--border);border-radius:var(--radius);font-family:var(--sans);text-align:left}
.li-share[hidden]{display:none}
.content-box .li-share{margin:20px 0 4px}
.li-share .li-share-text{margin:0;font-family:var(--sans);font-size:15px;line-height:1.4;font-weight:600;color:var(--ink-strong)}
.li-share .li-share-btn{min-height:44px;padding:10px 20px;border:1px solid var(--link);border-radius:999px;background:var(--bg);color:var(--link);font-family:var(--sans);font-size:14.5px;font-weight:600;line-height:1.3;cursor:pointer}
.li-share .li-share-btn:hover{background:var(--link);color:var(--bg)}
.li-share .li-share-btn:focus-visible{outline:2px solid var(--ink-strong);outline-offset:2px}
.li-share .li-share-status{flex-basis:100%;margin:0;font-family:var(--sans);font-size:14px;line-height:1.5;color:var(--ink-strong);overflow-wrap:anywhere}
.li-share .li-share-status:empty{display:none}
@media (max-width:600px){.li-share{padding:14px 16px}.li-share .li-share-btn{width:100%}}
</style>"""

# The block ships hidden and the script shows it, so a reader without JavaScript never sees a
# button that does nothing. A phone (coarse pointer) with a share menu gets the menu; closing
# the menu without sending is not an error and says nothing. Everything else copies the link:
# the clipboard API first, the older copy command second, and if both are refused the link is
# written out under the button for the reader to copy by hand.
JS = """<script>
(function(){
  if (window.__liShare) return; window.__liShare = true;
  var COPIED = '""" + COPIED + """';
  function ga(p){ if (typeof window.gtag === 'function') window.gtag('event', 'share', p); }
  function boot(){
    var boxes = document.querySelectorAll('.li-share');
    Array.prototype.forEach.call(boxes, function(box){
      var btn = box.querySelector('.li-share-btn');
      var st = box.querySelector('.li-share-status');
      if (!btn || !st) return;
      var page = box.getAttribute('data-page') || '';
      var slot = box.getAttribute('data-slot') || 'share';
      var hash = box.getAttribute('data-hash') || '';
      var canon = document.querySelector('link[rel="canonical"]');
      var base = ((canon && canon.href) || (location.origin + location.pathname)).split('#')[0].split('?')[0];
      var url = base + '?utm_source=share&utm_medium=referral&utm_campaign=reader_share&utm_content=' +
                encodeURIComponent(slot) + (hash ? '#' + hash : '');
      var h1 = document.querySelector('h1');
      var title = (h1 && h1.textContent.replace(/\\s+/g, ' ').trim()) || document.title;
      var touch = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
      function say(t){ st.textContent = t; }
      function byHand(){ say('Copy this link: ' + url); }
      function oldCopy(){
        var ok = false, ta = document.createElement('textarea');
        ta.value = url; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true');
        ta.style.position = 'fixed'; ta.style.top = '-1000px';
        document.body.appendChild(ta); ta.select();
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
        document.body.removeChild(ta); btn.focus();
        return ok;
      }
      function copy(){
        function done(){ say(COPIED); }
        function fallback(){ if (oldCopy()) done(); else byHand(); }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          try { navigator.clipboard.writeText(url).then(done, fallback); } catch (e) { fallback(); }
        } else { fallback(); }
      }
      btn.addEventListener('click', function(){
        var native = touch && typeof navigator.share === 'function';
        ga({method: native ? 'native' : 'copy', content_type: 'page', item_id: page, slot: slot});
        if (!native) { copy(); return; }
        try {
          navigator.share({title: title, url: url}).catch(function(err){
            if (!err || err.name !== 'AbortError') copy();
          });
        } catch (e) { copy(); }
      });
      box.hidden = false;
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
</script>"""


def block(slug: str, slot: str, kind: str, hash_id: str = "") -> str:
    ask, label = WORDS[kind]
    extra = f' data-hash="{esc(hash_id)}"' if hash_id else ""
    return f"""{BEGIN}
{CSS}
<div class="li-share" role="group" aria-label="{esc(label)}" data-page="{esc(slug)}" data-slot="{esc(slot)}"{extra} hidden>
  <p class="li-share-text">{esc(ask)}</p>
  <button type="button" class="li-share-btn">{esc(label)}</button>
  <p class="li-share-status" role="status" aria-live="polite"></p>
</div>
{JS}
{END}"""


def block_for(slug: str) -> str:
    """The block for a listed page, or "" when the page is not listed."""
    for s, where, slot, kind in PAGES:
        if s == slug:
            return block(s, slot, kind, where[3:] if where.startswith("ol:") else "")
    return ""


def board_block() -> str:
    """What generate_status_board.py writes on the line after the board's THIS WEEK band."""
    return block_for(BOARD)


def line_start(text: str, at: int) -> int:
    return text.rfind("\n", 0, at) + 1


def line_end(text: str, at: int) -> int:
    nl = text.find("\n", at)
    return len(text) if nl == -1 else nl + 1


def place(text: str, blk: str, where: str) -> tuple:
    """(new_text, how). how is "" when the page has nowhere to put the button."""
    if BEGIN in text:
        return BLOCK.sub(lambda _: blk, text, count=1), "replaced"
    if where.startswith("h2:"):
        m = re.search(r'<h2\b[^>]*\bid="' + re.escape(where[3:]) + r'"', text)
        if not m:
            return text, ""
        at = line_start(text, m.start())
        # The Ask a question box sits in front of the same heading on some pages. The button
        # is the smaller of the two, so it goes first.
        before = text[:at].rstrip()
        if before.endswith(ASK_END):
            ask = text.rfind(ASK_BEGIN, 0, at)
            if ask != -1:
                at = line_start(text, ask)
                return text[:at] + blk + "\n\n" + text[at:], f"before the question box at #{where[3:]}"
        return text[:at] + blk + "\n\n" + text[at:], f"before #{where[3:]}"
    if where.startswith("before:"):
        i = text.find(where[7:])
        if i == -1:
            return text, ""
        at = line_start(text, i)
        return text[:at] + blk + "\n\n" + text[at:], f"before {where[7:]}"
    if where.startswith("ol:"):
        m = re.search(r'\bid="' + re.escape(where[3:]) + r'"', text)
        end = text.find("</ol>", m.end()) if m else -1
        if end == -1:
            return text, ""
        at = line_end(text, end)
        return text[:at] + blk + "\n" + text[at:], f"after the steps in #{where[3:]}"
    if where == "board":
        main = text.find("<main")
        i = text.find('<div class="sb-band', main if main != -1 else 0)
        if i == -1:
            return text, ""
        at = line_end(text, i)
        return text[:at] + blk + "\n" + text[at:], "after the THIS WEEK band"
    return text, ""


def remove(text: str) -> str:
    """The page as it was before the button went on."""
    new = PLACED.sub("", text, count=1)
    return new if new != text else BLOCK.sub("", text, count=1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)

    if args.list:
        print(" ".join(slug + ".html" for slug, _, _, _ in PAGES))
        return 0

    changed, problems = [], []
    listed = {slug + ".html" for slug, _, _, _ in PAGES}
    slots = [slot for _, _, slot, _ in PAGES]
    for slot in sorted({s for s in slots if slots.count(s) > 1}):
        problems.append(f"slot {slot} is used on more than one page")

    for slug, where, _slot, _kind in PAGES:
        path = slug + ".html"
        if not os.path.exists(path):
            problems.append(f"{path}: file not found")
            continue
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        new, how = place(old, block_for(slug), where)
        if not how:
            problems.append(f"{path}: nowhere to put the button ({where} not found)")
            continue
        if new.count(BEGIN) != 1 or new.count(END) != 1:
            problems.append(f"{path}: the LI-SHARE markers are not a single pair")
            continue
        if new != old:
            changed.append((path, how))
            if not (args.dry_run or args.check):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)

    # A page that carries the button and is no longer listed loses it.
    for path in sorted(glob.glob("*.html")):
        if path in listed:
            continue
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        if BEGIN not in old:
            continue
        changed.append((path, "removed (not in PAGES)"))
        if not (args.dry_run or args.check):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(remove(old))

    verb = "would change" if (args.dry_run or args.check) else "changed"
    print(f"{verb} {len(changed)} file(s)")
    for path, how in changed:
        print(f"  {path}: {how}")
    for p in problems:
        print(f"::error::{p}")
    if args.check and changed:
        print("::error::these pages do not carry the current Send this page block; run add_share_button.py")
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
