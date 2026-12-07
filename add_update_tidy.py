#!/usr/bin/env python3
"""
Make the update pages shorter to scroll and easier to scan, without changing a word on them.

Three changes, all made in the reader's browser by one small script:

  1. The dated list ("What has happened recently") shows its 8 newest entries. The rest
     fold behind one button, "See N earlier developments". The OpenAI hub has had this
     fold since November (its own LI-DEV-FOLD block, left as it is).
  2. Each dated entry gets a small header line: what kind of event it was (Ruling, Order,
     Filing, Settlement, Verdict, Trial, Hearing, Case count, Court deadline, Congress),
     then the date. The kind comes from the entry's own data-kind. The sentence under it
     then starts with a capital letter. Rulings, verdicts, settlements and trials get an
     amber bar beside them, so the court results stand out from the filings and counts.
  3. The Sources list shows its first 3 sources. The rest fold behind "See N more sources".

Why (12/7/26). On a phone the dated list ran about 4 screens on the busiest pages (7 to 34
entries) and every entry looked the same. The Sources list ran 2.8 screens on talc and 3.8
on Roundup, and it sits above the closing case-review box. About 5% of sessions reach the
bottom of an update page.

What stays the same. The HTML of the page does not change: every entry, every source and
every word stays in the file, so the status board, the homepage strip, the weekly email,
the checkers and search engines read the page exactly as before. With scripts off nothing
is hidden. A link to a folded entry or source (from the status board, the weekly email, the
rail, or a link on the page itself) opens the fold first, then lands on it. Printing shows
everything.

Which pages: the same pages as the status rail (add_status_rail.py, which this script reads
for its SKIP and HOLD), so a page under a test read gets neither change until its date.
Pages with no Sources heading get changes 1 and 2 only.

Where it sits. The styles go in the page's <head> between <!-- LI-TIDY-CSS:BEGIN --> and END,
so the list is laid out right from the first paint. The script goes just before </body>
between <!-- LI-TIDY:BEGIN --> and END. A later run replaces both in place. A page handover
must keep both blocks and never edit them: the next run overwrites them.

The blocks hold no visible text in the page source, so the edit ledger in network-ops files
them as markup and opens no test window, and they never move a page's dateModified or
visible stamp. The workflow commits with [skip lastmod].

    python3 add_update_tidy.py            # write the pages that changed
    python3 add_update_tidy.py --dry-run  # list what would change, write nothing
    python3 add_update_tidy.py --check    # exit 1 when a listed page lacks the current blocks
    python3 add_update_tidy.py --today 2026-12-10   # run as if it were that day (for testing)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import os
import re
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))

BEGIN, END = "<!-- LI-TIDY:BEGIN -->", "<!-- LI-TIDY:END -->"
CBEGIN, CEND = "<!-- LI-TIDY-CSS:BEGIN -->", "<!-- LI-TIDY-CSS:END -->"

CSS = """<style id="li-tidy-css">
html .content-page ul.dev-list.is-tidy{list-style:none;padding-left:0}
html .content-page ul.dev-list.is-tidy>li{margin:0 0 20px;padding:0 0 0 14px;border-left:2px solid var(--rule)}
html .content-page ul.dev-list.is-tidy>li.dev-key{border-left-color:var(--amber)}
.dev-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 10px;margin:0 0 3px;font-family:var(--sans);font-size:12px;line-height:1.5;font-weight:500;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-muted)}
.dev-head .dev-kind{font-weight:700;color:var(--ink-strong)}
.li-folded{display:none!important}
.li-more{display:block;margin:4px auto 28px;padding:11px 22px;min-height:44px;border:1px solid var(--border-strong);border-radius:999px;background:transparent;color:var(--link);font-family:var(--sans);font-size:15px;font-weight:600;line-height:1.3;cursor:pointer}
.content-page>.li-more,.content-page .container>.li-more{max-width:680px}
.li-more:hover{background:var(--bg-alt)}
.li-more:focus-visible{outline:2px solid var(--link);outline-offset:2px}
@media print{.li-folded{display:list-item!important}.li-more{display:none}}
</style>"""

JS = """<script>
/* Update page tidy (add_update_tidy.py). Folds the dated list after its 8 newest entries and
   the Sources list after its first 3, and gives each dated entry a kind-and-date header.
   Nothing is removed from the page: with scripts off everything shows, and a link to a
   folded item opens its fold first. */
(function () {
  if (window.__liTidy) return; window.__liTidy = true;
  var KIND = {order: 'Order', ruling: 'Ruling', filing: 'Filing', count: 'Case count',
    settlement: 'Settlement', hearing: 'Hearing', verdict: 'Verdict', trial: 'Trial',
    deadline: 'Court deadline', congress: 'Congress'};
  var KEY = {ruling: 1, verdict: 1, settlement: 1, trial: 1};
  var folds = [];
  function target(id) {
    if (!id) return null;
    try { id = decodeURIComponent(id); } catch (e) {}
    return document.getElementById(id);
  }
  function heads(list) {
    var items = list.children;
    for (var i = 0; i < items.length; i++) {
      var li = items[i], t = li.firstElementChild;
      if (!t || t.tagName !== 'TIME') continue;
      var sep = t.nextSibling;
      if (!sep || sep.nodeType !== 3 || !/^\\s*,\\s*$/.test(sep.nodeValue)) continue;
      var lead = sep.nextSibling;
      if (!lead || lead.nodeType !== 1 || lead.tagName !== 'STRONG') continue;
      var head = document.createElement('span');
      head.className = 'dev-head';
      var k = li.getAttribute('data-kind');
      if (KIND[k]) {
        var kind = document.createElement('span');
        kind.className = 'dev-kind';
        kind.textContent = KIND[k];
        head.appendChild(kind);
        head.appendChild(document.createTextNode(' '));
      }
      if (KEY[k]) li.className = (li.className ? li.className + ' ' : '') + 'dev-key';
      li.insertBefore(head, t);
      head.appendChild(t);
      li.removeChild(sep);
      var walk = document.createTreeWalker(lead, NodeFilter.SHOW_TEXT, null), n = walk.nextNode();
      while (n && !/\\S/.test(n.nodeValue)) n = walk.nextNode();
      if (n) n.nodeValue = n.nodeValue.replace(/^(\\s*)([a-z])(?![A-Z])/, function (m, a, b) { return a + b.toUpperCase(); });
    }
    list.className += ' is-tidy';
  }
  function fold(list, show, label) {
    var items = list.children;
    if (items.length <= show + 1) return;
    var hidden = [];
    for (var i = show; i < items.length; i++) hidden.push(items[i]);
    function holds(el) {
      if (!el) return false;
      for (var j = 0; j < hidden.length; j++) { if (hidden[j] === el || hidden[j].contains(el)) return true; }
      return false;
    }
    var f = {holds: holds, open: null};
    folds.push(f);
    if (holds(target(location.hash.slice(1)))) return;
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'li-more';
    btn.setAttribute('aria-expanded', 'false');
    btn.textContent = label(hidden.length);
    for (var h = 0; h < hidden.length; h++) hidden[h].className = (hidden[h].className ? hidden[h].className + ' ' : '') + 'li-folded';
    f.open = function () {
      for (var o = 0; o < hidden.length; o++) hidden[o].className = hidden[o].className.replace(/(^|\\s)li-folded(?=\\s|$)/, '').replace(/^\\s+|\\s+$/g, '');
      if (btn.parentNode) btn.parentNode.removeChild(btn);
      f.open = null;
    };
    list.parentNode.insertBefore(btn, list.nextSibling);
    btn.addEventListener('click', function () {
      f.open();
      hidden[0].setAttribute('tabindex', '-1');
      hidden[0].focus();
    });
  }
  function openFor(el) {
    var opened = false;
    for (var i = 0; i < folds.length; i++) { if (folds[i].open && folds[i].holds(el)) { folds[i].open(); opened = true; } }
    return opened;
  }
  var dev = document.querySelector('main ul.dev-list');
  if (dev) {
    heads(dev);
    fold(dev, 8, function (n) { return 'See ' + n + ' earlier development' + (n === 1 ? '' : 's'); });
  }
  var hs = document.querySelectorAll('main h2'), src = null;
  for (var i = 0; i < hs.length; i++) {
    if (hs[i].id === 'sources' || /^\\s*sources\\b/i.test(hs[i].textContent)) { src = hs[i]; break; }
  }
  for (var el = src && src.nextElementSibling; el && el.tagName !== 'H2'; el = el.nextElementSibling) {
    if (el.tagName === 'UL' || el.tagName === 'OL') {
      fold(el, 3, function (n) { return 'See ' + n + ' more source' + (n === 1 ? '' : 's'); });
      break;
    }
  }
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href^="#"]') : null;
    if (a) openFor(target(a.getAttribute('href').slice(1)));
  }, true);
  window.addEventListener('hashchange', function () {
    var el = target(location.hash.slice(1));
    if (openFor(el) && el.scrollIntoView) el.scrollIntoView();
  });
})();
</script>"""


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, sys.argv[:1]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


def strip_blocks(page: str) -> str:
    for a, b in ((CBEGIN, CEND), (BEGIN, END)):
        page = re.sub(r"[ \t]*" + re.escape(a) + r".*?" + re.escape(b) + r"\n?", "", page, flags=re.S)
    return page


def apply(page: str, on: bool) -> str:
    """The page with both blocks in place (on) or taken off. '' when the page has no place for them."""
    if not on:
        return strip_blocks(page)
    css = f"{CBEGIN}\n{CSS}\n{CEND}\n"
    js = f"{BEGIN}\n{JS}\n{END}\n"
    for a, b, block, anchor in ((CBEGIN, CEND, css, "</head>"), (BEGIN, END, js, "</body>")):
        if a in page:
            page = re.sub(re.escape(a) + r".*?" + re.escape(b) + r"\n?", lambda _m, blk=block: blk, page, count=1, flags=re.S)
        else:
            at = page.rfind(anchor)
            if at == -1:
                return ""
            page = page[:at] + block + page[at:]
    return page


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--today", help="YYYY-MM-DD, for testing")
    args = ap.parse_args()

    os.chdir(ROOT)
    today = (_dt.date.fromisoformat(args.today) if args.today
             else _dt.datetime.now(ZoneInfo("America/Bogota")).date())
    rail = load("rail", "add_status_rail.py")
    board = load("board", "generate_status_board.py")
    slugs = [row[0] for row in board.PAGES]

    changed, held, problems, stale = [], [], [], []
    for slug in slugs:
        path = slug + ".html"
        if not os.path.exists(path):
            if slug not in rail.SKIP:
                problems.append(f"{path} is on the status board and missing from the repo")
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        on = slug not in rail.SKIP
        if on and slug in rail.HOLD and today < _dt.date.fromisoformat(rail.HOLD[slug]):
            held.append(f"{path} (from {rail.HOLD[slug]})")
            on = False
        if on and not re.search(r'<ul\b[^>]*class="[^"]*\bdev-list\b', page):
            problems.append(f"{path} has no dated list (ul.dev-list) to tidy")
            continue
        new = apply(page, on)
        if not new:
            problems.append(f"{path} has no </head> or no </body>")
            continue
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
        print("tidy blocks current on every listed page" if not stale else "tidy blocks missing or out of date: " + ", ".join(stale))
        return 1 if (stale or problems) else 0
    verb = "would change" if args.dry_run else "changed"
    print(f"update page tidy: {len(changed)} page(s) {verb}" + (": " + ", ".join(changed) if changed else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
