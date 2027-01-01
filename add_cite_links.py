#!/usr/bin/env python3
"""
Two things that make a page easier to cite, and nothing else.

1. "Cite this case" on the single-case pages. A small box with the case's citation on a line
   of its own (name, case number, court, filing date) and a link to each filing the site
   hosts. A writer selects the line and pastes it. Lawsuit Center's case pages carry the same
   line; these pages had none.

2. "Copy link" on every dated entry. Each entry in a dated list already has its own address
   (<li id="dev-2026-12-01-count">), but nothing on the page showed it, so a writer quoting
   one entry could only link the whole page. On a computer, pointing at an entry (or tabbing
   to it) shows a small Copy link button that copies the page's canonical address plus that
   entry's #id. A reader who arrives on such a link sees the entry outlined. On a phone the
   button is not drawn; the outline still is.

   The button is drawn by the script when the page loads. The entries themselves are not
   touched, so generate_status_board.py, the weekly email and the date checker read the same
   list they read before, and an entry added tomorrow gets its button with no second run.
   A press is GA4 event "entry_link" with item_id (page slug), entry_id and entry_kind.

CASES is the whole control for the boxes: add a line and run to put the box on a page, delete
a line and run to take it off. Each line gives

  page slug, where the box goes, case name, case number, court and date, filings

  where "embed"    in front of the embedded complaint (<div class="pdf-embed">)
        "sources"  right under the "Sources and further reading" heading

Every part of a citation comes from the hosted complaint's first page, the page's own case
details, the OpenAI hub table or the JCCP 5431 case list. Two parts do not: the Garcia case
number and filing date are from the federal docket, and
Florida v. OpenAI has no case number because the hosted complaint was filed with the number
blank. Names follow the caption's first party on each side, without "et al." (the Sources
lists on these pages already cite that way).

The pages with dated entries are found, not listed: any root page that carries a dev-list
with <li id="dev-..."> entries gets the Copy link block before </body>. A page that loses
its entries loses the block on the next run.

The box sits between <!-- LI-CITE:BEGIN --> and <!-- LI-CITE:END -->, the Copy link block
between <!-- LI-ENTRY-LINK:BEGIN --> and <!-- LI-ENTRY-LINK:END -->. A later run replaces
each in place, wherever it now sits, so a hand move survives. Page handovers must keep both
pairs of markers.

Changed 12/19/26 (David: "yes", after the citation links on record showed writers lift a status
line, a count or the document, and no anchor read like a pasted case citation):

- The citation line ends with ", available at lawsuitinformer.com/<page>", the page's own
  canonical address as a working link. A writer who copies the line as plain text still carries
  the address; one who pastes it formatted carries the link. "Available at" is how a legal
  citation names where a document can be found.
- Each filing link says how long the document is: "Complaint (PDF, 39 pages)". The count is
  read from the PDF in case-filings/ with pikepdf, so nothing is typed by hand. When the count
  cannot be read the label stays as it was and the run says so.
- A copy of any text inside the box, or a click on one of its links, is GA4 event "cite_copy"
  or "cite_click" with item_id (page slug) and cite_part ("citation", "filing" or "page").
  Until then nothing measured whether anyone used the box.

Neither changes a fact on the page, so the workflow commits with [skip lastmod]: no
dateModified, Last updated stamp or sitemap <lastmod> moves. The box has no heading (case
page headings are reader questions) and adds under 20 words a page that the page did not
already have on eight or more pages at once, so the edit ledger in network-ops files the
sweep as markup, not as a news edit. Keep a new CASES line inside that: name, number, court,
date, and filing labels of two to four words.

    python3 add_cite_links.py            # write the pages that changed
    python3 add_cite_links.py --dry-run  # list what would change, write nothing
    python3 add_cite_links.py --check    # exit 1 when a page lacks the current block
    python3 add_cite_links.py --list     # print the page files each block goes on
"""

from __future__ import annotations

import argparse
import glob
import functools
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FILINGS = "case-filings"

CITE_BEGIN, CITE_END = "<!-- LI-CITE:BEGIN -->", "<!-- LI-CITE:END -->"
LINK_BEGIN, LINK_END = "<!-- LI-ENTRY-LINK:BEGIN -->", "<!-- LI-ENTRY-LINK:END -->"

LABEL = "Cite this case"
SITE = "https://lawsuitinformer.com"
PDF = "Complaint (PDF)"
AMENDED = "Amended complaint (PDF)"
CA_SF = "Cal. Super. Ct., S.F. Cnty."
CA_LA = "Cal. Super. Ct., L.A. Cnty."

# (page slug, where, case name, case number, court and date, [(link label, file in case-filings/)])
CASES = [
    # Video game cases: each part is on the complaint's first page and in the page's case details.
    ("angelilli-v-activision-blizzard", "embed", "Angelilli v. Activision Blizzard, Inc.",
     "1:23-cv-16566", "N.D. Ill., filed Dec. 6, 2023",
     [(PDF, "angelilli-v-activision-blizzard-complaint.pdf")]),
    ("antonetti-v-activision-blizzard", "embed", "Antonetti v. Activision Blizzard, Inc.",
     "1:24-cv-02019-TWT", "N.D. Ga., filed May 8, 2024",
     [(PDF, "antonetti-v-activision-blizzard-complaint.pdf")]),
    ("baggaley-v-roblox", "embed", "Baggaley v. Roblox Corporation",
     "1:25-cv-17992", "D.N.J., filed Nov. 26, 2025",
     [(PDF, "baggaley-v-roblox-complaint.pdf")]),
    # The government's child safety suit (added 12/26/26). Number and date as the page header prints them.
    ("ftc-v-roblox-complaint", "embed", "Federal Trade Commission v. Roblox Corporation",
     "2:26-cv-01275", "D. Utah, filed Dec. 21, 2026",
     [("Complaint, redacted (PDF)", "ftc-v-roblox-complaint.pdf")]),
    # The hosted Dunn filing is the amended complaint; the page gives its date, not the first one.
    ("dunn-v-activision-blizzard", "embed", "Dunn v. Activision Blizzard, Inc.",
     "3:23-cv-00224-JM", "E.D. Ark., amended complaint filed Nov. 3, 2023",
     [(AMENDED, "dunn-v-activision-blizzard-complaint.pdf")]),
    ("johnson-v-activision-blizzard", "embed", "Johnson v. Activision Blizzard, Inc.",
     "3:24-cv-00026-JM", "E.D. Ark., filed in W.D. Ark. as No. 4:23-cv-04107-SOH, Nov. 8, 2023",
     [(PDF, "johnson-v-activision-blizzard-complaint.pdf")]),
    # AI cases. Case numbers: complaint stamp, the hub table, or the JCCP 5431 case list.
    # Apple AirTag MDL (added 12/18/26). The citation is the MDL itself; the hosted filing is one
    # member complaint, filed under a pseudonym (Jane A.C. Doe-11, 5:26-cv-13027-NW).
    ("apple-airtag-lawsuit", "sources", "In re Apple AirTag Marketing, Sales Practices, and Products Liability Litigation",
     "5:26-md-03199-NW", "N.D. Cal., MDL No. 3199, centralized Oct. 2, 2026",
     [("Member complaint (PDF)", "airtag-doe-11-v-apple-complaint.pdf")]),
    ("raine-v-openai-lawsuit", "sources", "Raine v. OpenAI, Inc.",
     "CGC-25-628528", CA_SF + ", filed Aug. 26, 2025",
     [(PDF, "raine-v-openai-complaint.pdf"),
      ("First amended complaint (PDF)", "raine-v-openai-first-amended-complaint.pdf")]),
    ("lacey-v-openai-lawsuit", "embed", "Lacey v. OpenAI, Inc.",
     "CGC-25-630808", CA_SF + ", filed Nov. 6, 2025",
     [(PDF, "lacey-v-openai-complaint.pdf")]),
    # Filed in Los Angeles; the hosted Shamblin filing is the amended complaint.
    ("shamblin-v-openai-lawsuit", "embed", "Shamblin v. OpenAI, Inc.",
     "25STCV32382", CA_LA + ", filed Nov. 6, 2025",
     [(AMENDED, "shamblin-v-openai-complaint.pdf")]),
    ("carrier-v-openai-lawsuit", "sources", "Carrier v. OpenAI Foundation",
     "CGC-26-637791", CA_SF + ", filed June 11, 2026",
     [(PDF, "carrier-v-openai-complaint.pdf")]),
    ("parish-v-openai-lawsuit", "sources", "Parish v. OpenAI, Inc.",
     "CGC-26-637986", CA_SF + ", filed June 15, 2026",
     [(PDF, "parish-v-openai-complaint.pdf")]),
    # The hosted complaint was filed with the case number blank and no page carries one.
    ("florida-v-openai-lawsuit", "sources", "Florida v. OpenAI Global, LLC",
     "", "Fla. Cir. Ct., 10th Jud. Cir., Highlands Cnty., filed June 1, 2026",
     [(PDF, "florida-ag-v-openai-complaint.pdf")]),
    # The hosted Garcia complaint is a redacted copy, linked in the page's own Sources list with
    # a privacy note, so the box links none. Number and date are from the M.D. Fla. docket.
    ("garcia-v-character-ai-lawsuit", "sources", "Garcia v. Character Technologies, Inc.",
     "6:24-cv-01903", "M.D. Fla., filed Oct. 22, 2024",
     []),
]

esc = lambda s: html.escape(s, quote=True)  # noqa: E731

# Colors are the site's own tokens, so the dark theme follows without a second rule set. The
# box keeps the page background: link color on var(--bg) measures 5.19:1 in the light theme
# and 7.2:1 in the dark one. The selectors carry the tag name so they outrank .content-page p.
CITE_CSS = """<style id="li-cite-css">
div.li-cite{margin:22px 0 26px;padding:14px 18px 16px;border:1px solid var(--border);border-left:3px solid var(--link);border-radius:var(--radius);font-family:var(--sans);text-align:left}
div.li-cite p.li-cite-label{margin:0 0 4px;font-family:var(--sans);font-size:12.5px;line-height:1.4;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-muted)}
div.li-cite p.li-cite-text{margin:0;font-family:var(--sans);font-size:15.5px;line-height:1.55;color:var(--ink-strong);overflow-wrap:anywhere}
div.li-cite p.li-cite-doc{display:inline-block;margin:8px 20px 0 0;font-family:var(--sans);font-size:14.5px;line-height:1.5}
</style>"""

# Measures use of the box: a copy of text inside it, or a click on one of its links. One
# listener for the page, so a second box (there is none today) would not double the events.
CITE_JS = r"""<script>
(function(){
  if (window.__liCite) return; window.__liCite = true;
  function send(name, part){
    if (typeof window.gtag !== 'function') return;
    var canon = document.querySelector('link[rel="canonical"]');
    var path = ((canon && canon.href) || location.pathname).split('#')[0].split('?')[0];
    window.gtag('event', name, {item_id: path.replace(/\/+$/, '').split('/').pop() || 'home', cite_part: part});
  }
  function boxOf(node){
    for (var n = node; n; n = n.parentNode) {
      if (n.nodeType === 1 && n.classList && n.classList.contains('li-cite')) return n;
    }
    return null;
  }
  function partOf(node){
    for (var n = node; n; n = n.parentNode) {
      if (n.nodeType !== 1 || !n.classList) continue;
      if (n.classList.contains('li-cite-doc')) return 'filing';
      if (n.tagName === 'A' && !/\.pdf($|[?#])/i.test(n.getAttribute('href') || '')) return 'page';
      if (n.classList.contains('li-cite-text')) return 'citation';
      if (n.classList.contains('li-cite')) return 'citation';
    }
    return 'citation';
  }
  document.addEventListener('copy', function(){
    var sel = window.getSelection && window.getSelection();
    if (!sel || sel.isCollapsed) return;
    var a = boxOf(sel.anchorNode), f = boxOf(sel.focusNode);
    if (a || f) send('cite_copy', partOf(a ? sel.anchorNode : sel.focusNode));
  });
  document.addEventListener('click', function(e){
    var t = e.target && e.target.closest ? e.target.closest('.li-cite a') : null;
    if (t) send('cite_click', partOf(t));
  });
})();
</script>"""

# The button is drawn only where there is a mouse or trackpad. It stays in the page's tab
# order while invisible and shows itself on focus, so a keyboard reader reaches it too.
LINK_CSS = """<style id="li-entry-link-css">
.dev-list>li:target{outline:2px solid var(--link);outline-offset:6px;border-radius:4px}
.li-entry-link{margin-left:6px;padding:1px 10px;border:1px solid var(--border);border-radius:999px;background:var(--bg);color:var(--link);font-family:var(--sans);font-size:12.5px;font-weight:600;line-height:1.5;white-space:nowrap;cursor:pointer;opacity:0}
.dev-list>li:hover>.li-entry-link,.li-entry-link:focus-visible,.li-entry-link.is-done{opacity:1}
.li-entry-link:hover{background:var(--link);color:var(--bg)}
.li-entry-link:focus-visible{outline:2px solid var(--ink-strong);outline-offset:2px}
.li-entry-status{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
@media print{.li-entry-link{display:none}}
</style>"""

# Copying goes clipboard API first, the older copy command second. If both are refused the
# entry's address is put in the address bar and the button says so. A linked entry that sits
# inside a folded section is unfolded before the browser scrolls to it.
LINK_JS = r"""<script>
(function(){
  if (window.__liEntryLink) return; window.__liEntryLink = true;
  var LABEL = 'Copy link', DONE = 'Link copied', BAR = 'Link is in the address bar';
  function base(){
    var canon = document.querySelector('link[rel="canonical"]');
    return ((canon && canon.href) || (location.origin + location.pathname)).split('#')[0].split('?')[0];
  }
  function reveal(){
    var id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch (e) {}
    if (id.indexOf('dev-') !== 0) return;
    var el = document.getElementById(id);
    if (!el) return;
    var opened = false;
    for (var p = el.parentNode; p && p.nodeType === 1; p = p.parentNode) {
      if (p.tagName === 'DETAILS' && !p.open) { p.open = true; opened = true; }
    }
    if (opened && el.scrollIntoView) el.scrollIntoView();
  }
  function boot(){
    reveal();
    window.addEventListener('hashchange', reveal);
    if (!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches)) return;
    var items = document.querySelectorAll('.dev-list > li[id^="dev-"]');
    if (!items.length) return;
    var page = base().replace(/\/+$/, '').split('/').pop() || 'home';
    var live = document.createElement('p');
    live.className = 'li-entry-status';
    live.setAttribute('role', 'status');
    live.setAttribute('aria-live', 'polite');
    document.body.appendChild(live);
    Array.prototype.forEach.call(items, function(li){
      if (li.querySelector('.li-entry-link')) return;
      var time = li.querySelector('time');
      var when = time ? time.textContent.replace(/\s+/g, ' ').trim() : '';
      var btn = document.createElement('button');
      var timer = null;
      btn.type = 'button';
      btn.className = 'li-entry-link';
      btn.textContent = LABEL;
      btn.setAttribute('aria-label', when ? 'Copy link to the ' + when + ' entry' : 'Copy link to this entry');
      function say(text){
        btn.textContent = text;
        btn.classList.add('is-done');
        live.textContent = text + '.';
        clearTimeout(timer);
        timer = setTimeout(function(){
          btn.textContent = LABEL; btn.classList.remove('is-done'); live.textContent = '';
        }, 2500);
      }
      function oldCopy(url){
        var ok = false, ta = document.createElement('textarea');
        ta.value = url; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true');
        ta.style.position = 'fixed'; ta.style.top = '-1000px';
        document.body.appendChild(ta); ta.select();
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
        document.body.removeChild(ta); btn.focus();
        return ok;
      }
      btn.addEventListener('click', function(){
        var url = base() + '#' + li.id;
        function done(){ say(DONE); }
        function inBar(){ location.hash = li.id; say(BAR); }
        function fallback(){ if (oldCopy(url)) done(); else inBar(); }
        if (typeof window.gtag === 'function') {
          window.gtag('event', 'entry_link', {item_id: page, entry_id: li.id, entry_kind: li.getAttribute('data-kind') || ''});
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          try { navigator.clipboard.writeText(url).then(done, fallback); } catch (e) { fallback(); }
        } else { fallback(); }
      });
      li.appendChild(document.createTextNode(' '));
      li.appendChild(btn);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
</script>"""

LINK_BLOCK = f"{LINK_BEGIN}\n{LINK_CSS}\n{LINK_JS}\n{LINK_END}"

ENTRY = re.compile(r'<li\b[^>]*\bid="dev-')
DEV_LIST = re.compile(r'<[uo]l\b[^>]*\bclass="[^"]*\bdev-list\b')
SOURCES = re.compile(r"<h2\b[^>]*>\s*Sources\b[^<]*</h2>")
EMBED = '<div class="pdf-embed">'


def pair(begin: str, end: str):
    """(the block, the block with the blank line the script puts after it)."""
    body = re.escape(begin) + r".*?" + re.escape(end)
    return re.compile(body, re.S), re.compile(r"[ \t]*" + body + r"\n\n?", re.S)


CITE_BLOCK, CITE_PLACED = pair(CITE_BEGIN, CITE_END)
LINK_RE, LINK_PLACED = pair(LINK_BEGIN, LINK_END)


def citation(name: str, number: str, court: str, url: str = "") -> str:
    """The citation line as HTML: the name in italics, then number, court and date, then where
    the case page can be found."""
    num = f", No. {esc(number)}" if number else ""
    where = ""
    if url:
        shown = re.sub(r"^https?://", "", url).rstrip("/")
        where = f', available at <a href="{esc(url)}">{esc(shown)}</a>'
    return f"<em>{esc(name)}</em>{num} ({esc(court)}){where}."


CANON = re.compile(r'<link\b[^>]*\brel="canonical"[^>]*\bhref="([^"]+)"|<link\b[^>]*\bhref="([^"]+)"[^>]*\brel="canonical"')


def page_url(text: str, slug: str) -> str:
    """The page's canonical address when it is on this site, else the site address plus slug."""
    m = CANON.search(text)
    url = (m.group(1) or m.group(2)) if m else ""
    return url if url.startswith(SITE + "/") else f"{SITE}/{slug}"


@functools.lru_cache(maxsize=None)
def page_count(pdf: str) -> int:
    """Pages in case-filings/<pdf>, or 0 when pikepdf is missing or the file cannot be read."""
    try:
        import pikepdf
        with pikepdf.open(os.path.join(ROOT, FILINGS, pdf)) as doc:
            return len(doc.pages)
    except Exception:  # noqa: BLE001 - a count we cannot read leaves the label as it was
        return 0


def doc_label(label: str, pdf: str) -> str:
    """'Complaint (PDF)' becomes 'Complaint (PDF, 39 pages)'."""
    n = page_count(pdf)
    if not n:
        return label
    pages = f"{n} page" + ("" if n == 1 else "s")
    if label.endswith("(PDF)"):
        return label[:-1] + f", {pages})"
    return f"{label} ({pages})"


def cite_block(name: str, number: str, court: str, filings: list, pad: str = "", url: str = "") -> str:
    lines = [
        CITE_BEGIN,
        CITE_CSS,
        f'<div class="li-cite" role="note" aria-label="{esc(LABEL)}">',
        f'  <p class="li-cite-label">{esc(LABEL)}</p>',
        f'  <p class="li-cite-text">{citation(name, number, court, url)}</p>',
    ]
    for label, pdf in filings:
        lines.append(f'  <p class="li-cite-doc"><a href="/{FILINGS}/{esc(pdf)}" target="_blank" '
                     f'rel="noopener">{esc(doc_label(label, pdf))}</a></p>')
    lines += ["</div>", CITE_JS, CITE_END]
    # The style and script blocks keep their own lines flush left; everything else takes the
    # page's indent.
    out, raw = [], False
    for line in "\n".join(lines).split("\n"):
        if line.startswith(("<style", "<script")):
            raw = True
        out.append(line if raw or line.startswith("div.") else pad + line)
        if line.startswith(("</style>", "</script>")):
            raw = False
    return "\n".join(out)


def line_start(text: str, at: int) -> int:
    return text.rfind("\n", 0, at) + 1


def line_end(text: str, at: int) -> int:
    nl = text.find("\n", at)
    return len(text) if nl == -1 else nl + 1


def indent_at(text: str, at: int) -> str:
    start = line_start(text, at)
    return text[start:at] if not text[start:at].strip() else ""


def place_cite(text: str, case: tuple) -> tuple:
    """(new_text, how). how is "" when the page has nowhere to put the box."""
    slug, where, name, number, court, filings = case
    url = page_url(text, slug)
    m = CITE_BLOCK.search(text)
    if m:
        blk = cite_block(name, number, court, filings, indent_at(text, m.start()), url)
        return text[:line_start(text, m.start())] + blk + text[m.end():], "replaced"
    if where == "embed":
        i = text.find(EMBED)
        if i == -1:
            return text, ""
        at = line_start(text, i)
        blk = cite_block(name, number, court, filings, indent_at(text, i), url)
        return text[:at] + blk + "\n\n" + text[at:], "before the embedded complaint"
    if where == "sources":
        m = SOURCES.search(text)
        if not m:
            return text, ""
        at = line_end(text, m.end())
        blk = cite_block(name, number, court, filings, indent_at(text, m.start()), url)
        return text[:at] + blk + "\n\n" + text[at:], "under the Sources heading"
    return text, ""


def remove(text: str, placed: re.Pattern, block: re.Pattern) -> str:
    new = placed.sub("", text, count=1)
    return new if new != text else block.sub("", text, count=1)


def has_entries(text: str) -> bool:
    return bool(DEV_LIST.search(text) and ENTRY.search(text))


def place_links(text: str) -> tuple:
    """(new_text, how) for a page with dated entries."""
    if LINK_BEGIN in text:
        return LINK_RE.sub(lambda _: LINK_BLOCK, text, count=1), "replaced"
    i = text.rfind("</body>")
    if i == -1:
        return text, ""
    at = line_start(text, i)
    return text[:at] + LINK_BLOCK + "\n" + text[at:], "before </body>"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)
    look_only = args.dry_run or args.check

    pages = {}
    for path in sorted(glob.glob("*.html")):
        with open(path, encoding="utf-8") as fh:
            pages[path] = fh.read()
    dated = [p for p, t in pages.items() if has_entries(t)]

    if args.list:
        print("cite: " + " ".join(c[0] + ".html" for c in CASES))
        print("entry links: " + " ".join(dated))
        return 0

    changed, problems = [], []
    new_text = dict(pages)

    slugs = [c[0] for c in CASES]
    for slug in sorted({s for s in slugs if slugs.count(s) > 1}):
        problems.append(f"{slug} is listed more than once in CASES")

    # 1. The Cite this case box.
    for case in CASES:
        slug, where, _name, _number, _court, filings = case
        path = slug + ".html"
        if path not in pages:
            problems.append(f"{path}: file not found")
            continue
        for _label, pdf in filings:
            if not os.path.exists(os.path.join(FILINGS, pdf)):
                problems.append(f"{path}: {FILINGS}/{pdf} is not in the repo")
            elif not page_count(pdf):
                print(f"::warning::{path}: could not count the pages of {FILINGS}/{pdf}; its link keeps its old label")
        new, how = place_cite(new_text[path], case)
        if not how:
            problems.append(f"{path}: nowhere to put the box ({where} not found)")
            continue
        if new.count(CITE_BEGIN) != 1 or new.count(CITE_END) != 1:
            problems.append(f"{path}: the LI-CITE markers are not a single pair")
            continue
        if new != new_text[path]:
            changed.append((path, "cite box " + how))
            new_text[path] = new
    listed = {s + ".html" for s in slugs}
    for path, text in pages.items():
        if path not in listed and CITE_BEGIN in text:
            new_text[path] = remove(new_text[path], CITE_PLACED, CITE_BLOCK)
            changed.append((path, "cite box removed (not in CASES)"))

    # 2. The Copy link block.
    for path in dated:
        new, how = place_links(new_text[path])
        if not how:
            problems.append(f"{path}: no </body> to put the Copy link block in front of")
            continue
        if new.count(LINK_BEGIN) != 1 or new.count(LINK_END) != 1:
            problems.append(f"{path}: the LI-ENTRY-LINK markers are not a single pair")
            continue
        if new != new_text[path]:
            changed.append((path, "copy link block " + how))
            new_text[path] = new
    for path, text in pages.items():
        if path not in dated and LINK_BEGIN in text:
            new_text[path] = remove(new_text[path], LINK_PLACED, LINK_RE)
            changed.append((path, "copy link block removed (no dated entries)"))

    if not look_only:
        for path in sorted({p for p, _ in changed}):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new_text[path])

    verb = "would change" if look_only else "changed"
    print(f"{verb} {len({p for p, _ in changed})} file(s)")
    for path, how in changed:
        print(f"  {path}: {how}")
    for p in problems:
        print(f"::error::{p}")
    if args.check and changed:
        print("::error::these pages do not carry the current blocks; run add_cite_links.py")
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
