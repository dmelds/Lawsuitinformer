#!/usr/bin/env python3
"""
Put a one-line content note, a crisis box and the child-exploitation reporting lines on the
Informer pages that need them, and take them off pages no longer listed.

Why it exists: these pages are for families and for the people who were harmed, some of them
teenagers, so the site does not put an age gate in front of them. What a reader gets instead is
one plain sentence, at the head of the crisis box that already opens the page, saying what the
page describes, with the crisis lines right under it. A reader who would rather not read it
knows before the first paragraph, and nobody has to click through anything.

Six things, each one a config list below:

  NOTES   one sentence as the first line of the page's crisis box (the first
          <div class="info-box crisis-resource-box">). The sentence says what the page
          describes and nothing more. It never says how a person died unless the page's own
          copy says it: Lacey, Carrier, Parish and Garcia say "died", so their note does too.

  MOVES   pages whose crisis box sat below the case review buttons. The box moves to where the
          other case pages carry it: after the "Last updated" line, above the opening
          paragraph. The box's own wording is not touched. A page whose box already sits above
          the opening is left alone, so the move happens once.

  FIRST   pages whose crisis box comes right after the first opening paragraph, before the
          case review buttons. On a page about suicide, abuse or violence the help lines come
          before any button (David, Dec 31, 2026; rules/design-record.md in network-ops). The
          box's own wording is not touched. A page whose box already sits above the buttons is
          left alone, so the move happens once.

  BOXES   pages with no crisis box at all get the standard 988 box, right after the first
          opening paragraph and before the case review buttons, the same place as FIRST. This
          is for hubs and overviews. A page that tells one person's story belongs in NOTES
          instead, with its box above the opening.

  SAFE_FIRST  pages with a "Save the chat history first" line above the crisis box. The box
          moves above that line, and the line becomes "Once everyone is safe, save the chat
          history." A parent in an emergency calls for help before saving anything (David,
          Dec 31, 2026). A page already in that order is left alone.

  REPORT  where a page covers adults reaching children online, the reporting lines from the
          Grok page (NCMEC CyberTipline, local law enforcement, Take It Down):
            "li"   one more line in the page's existing crisis box
            "box"  a box of its own for a page with no crisis box, in the same place as FIRST:
                   after the first opening paragraph, before the case review buttons.

HOLDS keeps a page out of a run until its date (America/Bogota). A page waits when adding words
above its case review buttons, or a box beside them, would land inside a test window the edit
ledger or Conversion watch has open on that page. The workflow runs every day, so a held page
gets its block on the first run on or after its date with no one having to come back to it.
The same daily run puts a block back if a page handover dropped it.

The note sits between <!-- LI-NOTE:BEGIN --> and <!-- LI-NOTE:END -->, an added box between
<!-- LI-CRISIS:BEGIN --> and <!-- LI-CRISIS:END -->, the reporting lines between
<!-- LI-REPORT:BEGIN --> and <!-- LI-REPORT:END -->. Page handovers must keep all three.

check_consumer_readability.py warns on any page that talks about suicide or child sexual
exploitation often enough and carries no crisis or reporting line, and tells you to list it here.
It reads HOLDS and stays quiet about a page listed here that is waiting on its date.
A later run replaces a block in place and writes a page only when something changed.

These are safety lines, not case news, so no page's dateModified or visible stamp moves. The
workflow commits with [skip lastmod].

    python3 add_content_note.py              # write the pages that changed
    python3 add_content_note.py --dry-run    # list what would change, write nothing
    python3 add_content_note.py --check      # exit 1 when a due page lacks its current blocks
    python3 add_content_note.py --list       # print every listed page and its hold date, if any
    python3 add_content_note.py --today 2027-01-02   # run as if it were that day (testing)
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys

try:
    from zoneinfo import ZoneInfo
    BOGOTA = ZoneInfo("America/Bogota")
except Exception:  # pragma: no cover
    BOGOTA = dt.timezone(dt.timedelta(hours=-5))

ROOT = os.path.dirname(os.path.abspath(__file__))

NOTE_BEGIN, NOTE_END = "<!-- LI-NOTE:BEGIN -->", "<!-- LI-NOTE:END -->"
CRISIS_BEGIN, CRISIS_END = "<!-- LI-CRISIS:BEGIN -->", "<!-- LI-CRISIS:END -->"
REP_BEGIN, REP_END = "<!-- LI-REPORT:BEGIN -->", "<!-- LI-REPORT:END -->"

SUICIDE = "This page describes a death by suicide."
DEATH = "This page describes a death and talks about suicide and self-harm."
OVERDOSE = "This page describes a death by accidental overdose."
SHOOTING = "This page describes a mass shooting and the people killed in it."
ONLINE = "This page describes a lawsuit about adults who harm children online."

# page slug -> the sentence. Use SUICIDE only where the page's own copy says "died by suicide".
NOTES = {
    "raine-v-openai-lawsuit": SUICIDE,
    "shamblin-v-openai-lawsuit": SUICIDE,
    "lacey-v-openai-lawsuit": DEATH,
    "carrier-v-openai-lawsuit": DEATH,
    "parish-v-openai-lawsuit": DEATH,
    "garcia-v-character-ai-lawsuit": DEATH,
    "chatgpt-overdose-lawsuit-scott": OVERDOSE,
    "tumbler-ridge-openai-lawsuits": SHOOTING,
    "chatgpt-fsu-shooting-lawsuit": SHOOTING,
    "ftc-v-roblox-complaint": ONLINE,
}

# pages whose crisis box moves above the opening paragraph
MOVES = {
    "garcia-v-character-ai-lawsuit",
    "chatgpt-fsu-shooting-lawsuit",
}

# pages whose crisis box moves to right after the first opening paragraph, before the buttons
FIRST = {
    "facebook-lawsuit",
    "grok-lawsuits",
    "instagram-lawsuit",
    "meta-lawsuit",
    "meta-new-mexico-child-safety-verdict",
    "snapchat-lawsuit",
    "social-media-addiction-lawsuit",
    "social-media-addiction-lawsuit-update",
    "tiktok-lawsuit",
    "what-to-do-after-ai-chatbot-harm",
    "youtube-lawsuit",
}

# pages whose crisis box moves above the "save the chat history" line, which is reworded
SAFE_FIRST = {
    "openai-lawsuits",
    "jccp-5431-chatgpt-product-liability-cases",
}

# page slug -> where the standard box goes. "after-opening" is the only place so far.
BOXES = {
    "ai-lawsuits": "after-opening",
    "character-ai-lawsuit": "after-opening",
}

# page slug -> "li" (a line in the existing crisis box) or "box" (a box after the opening)
REPORT = {
    "snapchat-lawsuit": "li",
    "meta-new-mexico-child-safety-verdict": "li",
    "roblox-lawsuit": "box",
    "ftc-v-roblox-complaint": "li",
}

# page slug -> first day (America/Bogota) the page may be written. Delete a line to release it.
HOLDS = {
    # description test in the edit ledger, held through 12/18
    "snapchat-lawsuit": "2026-12-19",
    # title and description test in the edit ledger, held through 12/18
    "ai-lawsuits": "2026-12-19",
    # CTA test in the edit ledger, held through 12/21
    "roblox-lawsuit": "2026-12-22",
    # title and description test in the edit ledger, held through 12/25
    "raine-v-openai-lawsuit": "2026-12-26",
    # strip edits reached main 12/18; Conversion watch reads them 14 days later
    "garcia-v-character-ai-lawsuit": "2027-01-02",
    "tumbler-ridge-openai-lawsuits": "2027-01-02",
    "meta-lawsuit": "2027-01-02",
    # strip and copy test in the edit ledger, held through 1/6
    "jccp-5431-chatgpt-product-liability-cases": "2027-01-07",
    # title and description test in the edit ledger, held through 1/8
    "youtube-lawsuit": "2027-01-09",
}

CYBERTIP = ('<a href="https://report.cybertip.org/" target="_blank" rel="noopener">'
            'NCMEC CyberTipline</a>')
TAKEDOWN = ('<a href="https://takeitdown.ncmec.org/" target="_blank" rel="noopener">'
            'Take It Down</a>')

BOX_OPEN = re.compile(r'<div class="info-box crisis-resource-box">')
NOTE_BLOCK = re.compile(r"\n[ \t]*" + re.escape(NOTE_BEGIN) + r".*?" + re.escape(NOTE_END), re.S)
CRISIS_BLOCK = re.compile(r"\n[ \t]*" + re.escape(CRISIS_BEGIN) + r".*?" + re.escape(CRISIS_END), re.S)
STRIP_OPEN = re.compile(r'<div class="[^"]*\bhero-action-strip\b[^"]*">')
REP_BLOCK = re.compile(r"\n[ \t]*" + re.escape(REP_BEGIN) + r".*?" + re.escape(REP_END), re.S)
SAVE_LINE = re.compile(r'^[ \t]*<p class="start-here-inline">\s*<strong>(?:Save the chat history first\.'
                       r'|Once everyone is safe, save the chat history\.)</strong>', re.M)
SAVE_OLD = "<strong>Save the chat history first.</strong>"
SAVE_NEW = "<strong>Once everyone is safe, save the chat history.</strong>"
INTRO = re.compile(r'^[ \t]*<p class="article-intro"', re.M)


class Problem(Exception):
    pass


def box_span(text: str) -> tuple:
    """(start, end) of the page's first crisis box, opening tag through its </div>."""
    m = BOX_OPEN.search(text)
    if not m:
        raise Problem("no crisis box on the page")
    end = text.find("</div>", m.end())
    if end < 0:
        raise Problem("crisis box is not closed")
    if "<div" in text[m.end():end]:
        raise Problem("crisis box holds another <div>; this script does not handle that")
    return m.start(), end + len("</div>")


def indent_of(text: str, pos: int) -> str:
    line = text[text.rfind("\n", 0, pos) + 1:pos]
    return line if not line.strip() else ""


def note_block(sentence: str, pad: str) -> str:
    return (f"\n{pad}{NOTE_BEGIN}\n"
            f'{pad}<p style="margin:0 0 8px">{sentence}</p>\n'
            f"{pad}{NOTE_END}")


def crisis_box(pad: str) -> str:
    p2, p3 = pad + "  ", pad + "    "
    return (f"\n{pad}{CRISIS_BEGIN}\n"
            f'{pad}<div class="info-box crisis-resource-box">\n'
            f"{p2}<p><strong>If you or someone you know is struggling:</strong></p>\n"
            f"{p2}<ul>\n"
            f"{p3}<li><strong>988 Suicide and Crisis Lifeline:</strong> Call or text 988. "
            f"Available 24/7, free, confidential.</li>\n"
            f"{p3}<li><strong>Crisis Text Line:</strong> Text HOME to 741741 to connect with a "
            f"volunteer crisis counselor.</li>\n"
            f"{p2}</ul>\n"
            f"{pad}</div>\n"
            f"{pad}{CRISIS_END}")


def after_opening(text: str) -> tuple:
    """(index just past the first opening paragraph, its indent). Must sit above the buttons."""
    m = INTRO.search(text)
    if not m:
        raise Problem('no <p class="article-intro"> to put the crisis box after')
    at = text.find("</p>", m.end())
    if at < 0:
        raise Problem("opening paragraph is not closed")
    at += len("</p>")
    strip = STRIP_OPEN.search(text)
    if not strip:
        raise Problem("no hero action strip to put the crisis box before")
    if strip.start() < at:
        raise Problem("the case review buttons sit above the opening paragraph")
    return at, re.match(r"[ \t]*", text[m.start():]).group(0)


def set_box(text: str, where: str | None) -> str:
    text = CRISIS_BLOCK.sub("", text)
    if not where:
        return text
    if where != "after-opening":
        raise Problem(f"unknown BOXES place {where!r}")
    at, pad = after_opening(text)
    return text[:at] + crisis_box(pad) + text[at:]


def report_li(pad: str) -> str:
    return (f"\n{pad}{REP_BEGIN}\n"
            f"{pad}<li><strong>If an adult is contacting or exploiting a child online:</strong> "
            f"report it to the {CYBERTIP} and local law enforcement. To get a sexual image of "
            f"someone under 18 taken down, use {TAKEDOWN}.</li>\n"
            f"{pad}{REP_END}")


def report_box(pad: str) -> str:
    p2, p3 = pad + "  ", pad + "    "
    return (f"\n{pad}{REP_BEGIN}\n"
            f'{pad}<div class="info-box crisis-resource-box">\n'
            f"{p2}<p><strong>If an adult is contacting or exploiting a child online right now:"
            f"</strong></p>\n"
            f"{p2}<ul>\n"
            f"{p3}<li><strong>Report it:</strong> use the {CYBERTIP} and tell local law "
            f"enforcement. If a child is in immediate danger, call 911.</li>\n"
            f"{p3}<li><strong>A sexual image of someone under 18 is being shared:</strong> "
            f"{TAKEDOWN} helps get it removed. Do not download, save, or forward the image. "
            f"Save links, usernames, and timestamps instead.</li>\n"
            f"{p3}<li><strong>In crisis:</strong> call or text 988, the Suicide and Crisis "
            f"Lifeline. It is free and open at any hour.</li>\n"
            f"{p2}</ul>\n"
            f"{pad}</div>\n"
            f"{pad}{REP_END}")


def lift_box(text: str) -> tuple:
    """(text without its first crisis box, the box, the box's indent)."""
    start, end = box_span(text)
    line_start = text.rfind("\n", 0, start) + 1
    pad = text[line_start:start]
    if pad.strip():
        raise Problem("crisis box does not start on its own line")
    box = text[start:end]
    tail = end
    if text[tail:tail + 1] == "\n":
        tail += 1
    if text[tail:tail + 1] == "\n":      # the blank line that followed the box goes with it
        tail += 1
    return text[:line_start] + text[tail:], box, pad


def reindent(box: str, pad: str, ipad: str) -> str:
    """The box at the opening paragraph's depth, keeping its inner steps."""
    return "\n".join((ipad + ln[len(pad):] if ln.startswith(pad) else ipad + ln.lstrip())
                     if i else ipad + ln for i, ln in enumerate(box.split("\n")))


def move_box(text: str) -> str:
    """Move the first crisis box above the opening paragraph. No change when it is already there."""
    intro = INTRO.search(text)
    if not intro:
        raise Problem('no <p class="article-intro"> to put the crisis box above')
    if box_span(text)[0] < intro.start():
        return text
    text, box, pad = lift_box(text)
    intro = INTRO.search(text)
    ipad = re.match(r"[ \t]*", text[intro.start():]).group(0)
    return text[:intro.start()] + reindent(box, pad, ipad) + "\n\n" + text[intro.start():]


def box_first(text: str) -> str:
    """Move the first crisis box to right after the opening paragraph, before the buttons. No
    change when it already sits above them."""
    after_opening(text)
    if box_span(text)[0] < STRIP_OPEN.search(text).start():
        return text
    text, box, pad = lift_box(text)
    at, ipad = after_opening(text)
    return text[:at] + "\n\n" + reindent(box, pad, ipad) + text[at:]


def safe_first(text: str) -> str:
    """Move the first crisis box above the "save the chat history" line and reword that line. No
    change when the page is already in that order."""
    line = SAVE_LINE.search(text)
    if not line:
        raise Problem('no "save the chat history" line to put the crisis box above')
    if box_span(text)[0] > line.start():
        text, box, pad = lift_box(text)
        line = SAVE_LINE.search(text)
        ipad = re.match(r"[ \t]*", text[line.start():]).group(0)
        text = text[:line.start()] + reindent(box, pad, ipad) + "\n\n" + text[line.start():]
    return text.replace(SAVE_OLD, SAVE_NEW, 1)


def set_note(text: str, sentence: str | None) -> str:
    text = NOTE_BLOCK.sub("", text)
    if not sentence:
        return text
    m = BOX_OPEN.search(text)
    if not m:
        raise Problem("no crisis box on the page for the note")
    box_pad = indent_of(text, m.start())
    return text[:m.end()] + note_block(sentence, box_pad + "  ") + text[m.end():]


def set_report(text: str, kind: str | None) -> str:
    text = REP_BLOCK.sub("", text)
    if not kind:
        return text
    if kind == "li":
        start, end = box_span(text)
        ul_end = text.rfind("</ul>", start, end)
        if ul_end < 0:
            raise Problem("crisis box has no list to add the reporting line to")
        line_start = text.rfind("\n", 0, ul_end)
        pad = text[line_start + 1:ul_end]
        if pad.strip():
            raise Problem("</ul> in the crisis box is not on its own line")
        return text[:line_start] + report_li(pad + "  ") + text[line_start:]
    if kind == "box":
        at, pad = after_opening(text)
        return text[:at] + report_box(pad) + text[at:]
    raise Problem(f"unknown REPORT kind {kind!r}")


def build(slug: str, text: str) -> str:
    if slug in MOVES:
        text = move_box(text)
    if slug in FIRST:
        text = box_first(text)
    if slug in SAFE_FIRST:
        text = safe_first(text)
    text = set_box(text, BOXES.get(slug))
    text = set_report(text, REPORT.get(slug))
    text = set_note(text, NOTES.get(slug))
    return text


def strip_blocks(text: str) -> str:
    return CRISIS_BLOCK.sub("", REP_BLOCK.sub("", NOTE_BLOCK.sub("", text)))


def listed() -> list:
    return sorted(set(NOTES) | set(MOVES) | set(FIRST) | set(SAFE_FIRST) | set(REPORT) | set(BOXES))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--today", help="YYYY-MM-DD, run as if it were that day")
    args = ap.parse_args()

    today = (dt.date.fromisoformat(args.today) if args.today
             else dt.datetime.now(BOGOTA).date())
    pages = listed()

    unknown = sorted(set(HOLDS) - set(pages))
    if unknown:
        print(f"ERROR: HOLDS names pages that are not listed: {', '.join(unknown)}")
        return 1

    if args.list:
        for slug in pages:
            hold = HOLDS.get(slug)
            state = f"held until {hold}" if hold and today < dt.date.fromisoformat(hold) else "due"
            print(f"{slug}.html  {state}")
        return 0

    changed, held, problems, stale = [], [], [], []
    for slug in pages:
        path = os.path.join(ROOT, slug + ".html")
        if not os.path.exists(path):
            problems.append(f"{slug}.html: file not found")
            continue
        hold = HOLDS.get(slug)
        if hold and today < dt.date.fromisoformat(hold):
            held.append(f"{slug}.html (from {hold})")
            continue
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        try:
            after = build(slug, before)
        except Problem as exc:
            problems.append(f"{slug}.html: {exc}")
            continue
        if after == before:
            continue
        stale.append(slug)
        if args.check or args.dry_run:
            changed.append(slug)
            continue
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(after)
        changed.append(slug)

    # a page that carries a block and is no longer listed loses it
    for name in sorted(os.listdir(ROOT)):
        if not name.endswith(".html") or name[:-5] in pages:
            continue
        path = os.path.join(ROOT, name)
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        if NOTE_BEGIN not in before and REP_BEGIN not in before and CRISIS_BEGIN not in before:
            continue
        after = strip_blocks(before)
        if after != before:
            stale.append(name[:-5])
            changed.append(name[:-5] + " (block removed)")
            if not (args.check or args.dry_run):
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(after)

    verb = "would change" if (args.dry_run or args.check) else "changed"
    print(f"Content notes, {today.isoformat()}: {len(changed)} page(s) {verb}, "
          f"{len(held)} held, {len(pages)} listed.")
    for slug in changed:
        print(f"  {verb}: {slug}")
    for line in held:
        print(f"  held: {line}")
    for line in problems:
        print(f"  ERROR: {line}")
    if problems:
        return 1
    if args.check and stale:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
