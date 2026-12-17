#!/usr/bin/env python3
"""Install the read depth GA4 listener on every page.

Until this script the property could say that a reader opened a page and how long the tab
stayed in front, and nothing about what they did on it. GA4's own scroll event fires once,
at 90 percent of the page, so a reader who left halfway looked the same as one who left at
the top. Over 12/10-12/16/26 that was 60 scroll events against 1,194 page views.

The listener sends five events. None of them changes the page, and no click is held.

  read_depth       The reader's screen reached 25, 50, 75 or 90 percent of <main>.
                   depth, secs, jumped.
  section_reached  An <h2 id="..."> inside <main> came onto the reader's screen. Once per
                   heading per page view. section, section_n, section_of, secs, jumped.
                   174 of 264 pages carried heading ids on 12/16/26, and each update page
                   carried 9 to 11, so no page markup changes for this.
  fold_open        The reader opened a folded box (On this page, Related pages, the
                   notice), the newsletter box's "Follow other cases too", a status board
                   row, or a "See N more" list. fold, fold_label, section. fold is the
                   box's data-fold value, else its class, else signup, else details; a
                   "See N more" list is more. A fold that a script opens for a linked
                   entry does not count, and the Ask a question box is left to its own
                   question_open event.
  jump_click       The reader used a same-page link. jump_to, link_area (rail, toc,
                   related, notice, body). This is the status rail's use count.
  page_link        The reader clicked through to another page on this site. link_path,
                   link_area, section. The send is not held, so a few are lost to the
                   navigation; the page_view order in GA4 stays the complete record of
                   where a reader went, and this event adds which link they used.

Clicks that leave the site are not touched. GA4's click event records those, and cta_click
(add_cta_events.py) records the lawsuit.center ones with their slot.

secs is how long the page had been in front of the reader, in seconds, when the event
fired. jumped is 1 when the page opened on a #fragment or the reader used a same-page link
before the event, so a view can keep a jump to the latest entry apart from reading down.

The GA4 tag is not in this repo, so the listener cannot assume gtag exists when it runs.
Events wait in a queue of at most 40 and go out when gtag appears. A reader who blocks GA4
sends nothing, and nothing else on the page depends on this block.

The block goes just before </body>, between <!-- LI-READ:BEGIN --> and END, on every page
with a <main> except 404 and thank-you. A page that already carries the current block is
left untouched, so the script is safe to rerun. A page carrying an older block has it
replaced in place. --remove takes the block off every page.

This is a script-block change with no content change. It never moves a page's
dateModified or visible stamp; the workflow commits with [skip lastmod] [skip actions].

Usage
-----
    python3 add_read_depth.py              dry run, writes nothing
    python3 add_read_depth.py --apply      write changes
    python3 add_read_depth.py --remove     take the block off every page

Options
-------
    --path DIR   directory to scan (default .)
"""
import argparse
import io
import re
import sys
from pathlib import Path

BEGIN, END = "<!-- LI-READ:BEGIN -->", "<!-- LI-READ:END -->"
GUARD = "read-depth v1"
SKIP = {"404.html", "thank-you.html"}

JS = r"""<script>
/* Read depth (add_read_depth.py). read-depth v1. Tells GA4 how far down the article a
   reader got (read_depth, section_reached), what they opened (fold_open), and which
   same-site links they used (jump_click, page_link). Nothing on the page changes and no
   click is held. Events wait for gtag in a short queue and are dropped if it never loads. */
(function () {
  if (window.__liRead) return; window.__liRead = true;
  var main = document.querySelector('main');
  if (!main) return;

  var queue = [], timer = null, tries = 0;
  function flush() {
    timer = null;
    if (typeof window.gtag !== 'function') {
      if (queue.length && tries++ < 40) timer = setTimeout(flush, 500);
      return;
    }
    while (queue.length) { var ev = queue.shift(); window.gtag('event', ev[0], ev[1]); }
  }
  function send(name, p) {
    if (queue.length >= 40) return;
    p.transport_type = 'beacon';
    queue.push([name, p]);
    if (!timer) flush();
  }

  /* Seconds the page has been in front of the reader. */
  var shown = 0, since = document.hidden ? 0 : Date.now();
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) { if (since) shown += Date.now() - since; since = 0; }
    else if (!since) since = Date.now();
  });
  function secs() { return Math.round((shown + (since ? Date.now() - since : 0)) / 1000); }

  var jumped = location.hash.length > 1 ? 1 : 0;
  window.addEventListener('hashchange', function () { jumped = 1; });

  /* How far the bottom of the screen has got through <main>. */
  var MARKS = [25, 50, 75, 90], hit = {}, left = MARKS.length, waiting = false;
  function depth() {
    waiting = false;
    if (!left || document.hidden) return;
    var r = main.getBoundingClientRect();
    if (!(r.height > 0)) return;
    var vh = window.innerHeight || document.documentElement.clientHeight;
    var pct = (vh - r.top) / r.height * 100;
    for (var i = 0; i < MARKS.length; i++) {
      if (pct >= MARKS[i] && !hit[MARKS[i]]) {
        hit[MARKS[i]] = 1; left--;
        send('read_depth', {depth: MARKS[i], secs: secs(), jumped: jumped});
      }
    }
  }
  function onScroll() { if (waiting) return; waiting = true; setTimeout(depth, 200); }
  window.addEventListener('scroll', onScroll, {passive: true});
  window.addEventListener('resize', onScroll);
  setTimeout(depth, 3000);

  /* Each h2 with an id, the first time it is on screen. */
  var heads = Array.prototype.slice.call(main.querySelectorAll('h2[id]'), 0, 24);
  if (heads.length && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        var en = entries[i];
        if (!en.isIntersecting) continue;
        io.unobserve(en.target);
        send('section_reached', {section: en.target.id.slice(0, 60),
          section_n: heads.indexOf(en.target) + 1, section_of: heads.length,
          secs: secs(), jumped: jumped});
      }
    });
    for (var h = 0; h < heads.length; h++) io.observe(heads[h]);
  }

  function text(el) { return (el.textContent || '').replace(/\s+/g, ' ').replace(/^ | $/g, '').slice(0, 60); }
  function sectionOf(el) {
    var id = '';
    for (var i = 0; i < heads.length; i++) {
      if (heads[i].compareDocumentPosition(el) & 4) id = heads[i].id; else break;
    }
    return id.slice(0, 60);
  }
  function areaOf(el) {
    if (el.closest('.li-rail')) return 'rail';
    if (el.closest('.on-this-page, .toc-list')) return 'toc';
    var d = el.closest('details.page-disclosure');
    return d ? (d.getAttribute('data-fold') || 'fold') : 'body';
  }
  function pathOf(p) { return p.replace(/\.html$/, '').replace(/\/+$/, '') || '/'; }

  /* Capture phase, so the fold's state is read before the click changes it. */
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest || !main.contains(t)) return;
    var sum = t.closest('summary');
    if (sum && sum.parentNode && sum.parentNode.tagName === 'DETAILS') {
      /* The Ask a question box sends its own question_open. */
      var box = sum.parentNode;
      if (!box.open && !box.closest('.li-ask')) {
        var kind = box.getAttribute('data-fold') || (box.className || '').split(' ')[0] ||
          (box.closest('.li-signup') ? 'signup' : 'details');
        send('fold_open', {fold: kind.slice(0, 40), fold_label: text(sum), section: sectionOf(sum)});
      }
      return;
    }
    var more = t.closest('button.li-more');
    if (more) {
      send('fold_open', {fold: 'more', fold_label: text(more), section: sectionOf(more)});
      return;
    }
    var a = t.closest('a[href]');
    if (!a || a.closest('nav, header, footer')) return;
    var u;
    try { u = new URL(a.href, location.href); } catch (err) { return; }
    if (u.hostname !== location.hostname) return;
    if (/\.[a-z0-9]{2,5}$/i.test(u.pathname) && !/\.html$/i.test(u.pathname)) return;
    if (pathOf(u.pathname) === pathOf(location.pathname)) {
      if (u.hash.length > 1) send('jump_click', {jump_to: u.hash.slice(1, 81), link_area: areaOf(a)});
      return;
    }
    send('page_link', {link_path: pathOf(u.pathname).slice(0, 100), link_area: areaOf(a),
      section: sectionOf(a)});
  }, true);
})();
</script>"""

BLOCK = f"{BEGIN}\n{JS}\n{END}\n"
ANY_BLOCK = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", re.S)


def strip(page: str) -> str:
    return ANY_BLOCK.sub("", page, count=1)


def place(page: str) -> str:
    """The page with the current block in place. '' when there is no </body>."""
    if BEGIN in page:
        return ANY_BLOCK.sub(lambda _m: BLOCK, page, count=1)
    at = page.rfind("</body>")
    if at == -1:
        return ""
    return page[:at] + BLOCK + page[at:]


def scan(page: str):
    """Return (status, new_page) for one page."""
    if page.count(BEGIN) != page.count(END) or page.count(BEGIN) > 1:
        return "broken-markers", page
    if "<main" not in page:
        return "no-main", page
    out = place(page)
    if not out:
        return "no-body", page
    if out == page:
        return "present", page
    return ("upgrade" if BEGIN in page else "patch"), out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()
    if args.apply and args.remove:
        ap.error("use --apply or --remove, not both")

    root = Path(args.path)
    pages = []
    for path in sorted(root.rglob("*.html")):
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        if path.name in SKIP:
            continue
        pages.append(path)

    if args.remove:
        removed = 0
        for path in pages:
            page = io.open(path, encoding="utf-8", newline="").read()
            if BEGIN not in page:
                continue
            io.open(path, "w", encoding="utf-8", newline="").write(strip(page))
            removed += 1
        print(f"read depth sweep - REMOVED from {removed} files")
        return 0

    patched, present, skipped, problems = [], [], [], []
    for path in pages:
        page = io.open(path, encoding="utf-8", newline="").read()
        status, out = scan(page)
        if status == "present":
            present.append(str(path))
        elif status in ("patch", "upgrade"):
            patched.append((str(path), status))
            if args.apply:
                io.open(path, "w", encoding="utf-8", newline="").write(out)
        elif status == "no-main":
            skipped.append(str(path))
        else:
            problems.append((str(path), status))

    mode = "APPLIED" if args.apply else "DRY RUN (no files written)"
    print(f"read depth sweep - {mode}")
    print(f"  {len(patched)} files patched, {len(present)} already carried the listener")
    print(f"  {len(problems)} files could not be patched")
    upgrades = sum(1 for _p, s in patched if s == "upgrade")
    if upgrades:
        print(f"  of those, {upgrades} were upgraded from an earlier listener")
    if skipped:
        print(f"  {len(skipped)} files have no <main> and were left alone: " + ", ".join(skipped))

    for path, status in problems:
        print(f"\n  {path}  [SKIPPED - {status}]")

    if not args.apply:
        for path, status in patched:
            verb = "^ upgraded to " + GUARD if status == "upgrade" else "+ read depth listener"
            print(f"  {path}  {verb}")

    # A page with no </body> or with half a block is drift, not a routine skip. Fail so the
    # scheduled run notifies.
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
