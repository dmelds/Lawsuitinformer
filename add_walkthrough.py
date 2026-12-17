#!/usr/bin/env python3
"""
Put the "Walk me through it" story on Informer update pages.

An update page lists what happened, one dated entry at a time. The walk-through tells the same
events as a story: the editor's photo, one step on screen at a time, a plain sentence on what
each step means, and a small picture where a number carries the point. A reader opens it with one
button. A page with two groups of cases (talc: the settlement and the mesothelioma trials) asks
the reader which one to follow first.

Each page's story is one file, data/walkthrough/<page-slug>.json. That folder is the whole
control: add a file and run to put the walk-through on a page, delete the file and run to take it
off. The story file holds:

  after      where the block goes: the name of a generated block whose END marker it follows,
             e.g. "LI-RAIL" puts it right under the status rail (on phones, the three-line
             "where it stands" card near the top of the page). Use this or "before".
  before     or: id of the <h2> the block goes in front of, e.g. "recent-developments"
  through    date of the newest dated entry the story covers, YYYY-MM-DD
  narrator   name, role, photo
  invite     title, text and button of the closed block
  ask        the question shown when the page has more than one story
  note       the general-information line under the open walk-through
  cta_note   the disclaimer under the closing step's buttons (hero strip rule wording)
  follow     label of the closing step's link to the page's weekly-email box
  terms      plain-word meanings; mark a term in a step as [[term]]
  stories    each with id, name, sub, steps and optionally cta; a step has date, title, say,
             and optionally entries (ids of the dated entries it draws on) and visual
  cta        the closing step of a story: title, say, and optionally ask and options (a page with
             no case review, such as House v. NCAA, closes on the weekly-email link alone). Each option has a
             label, a "like" (the utm_content of a hero button already on the page) and its
             own slot. The run copies the hero button's link, Center path, campaign and
             situation= prefill included, and swaps in the option's slot, so a walk-through
             button lands on the same form, prefilled the same way, and counts on its own.

  visual kinds   tiles   items: [[big text, label], ...]          optional note
                 bars    items: [[label, number], ...]            optional note
                 tally   groups: [[label, [line, ...]], ...]
                 list    items: [line, ...]

Where the CTA goes. A story with a cta block ends on a closing step: the narrator's last line,
the hero strip's prompt, one button per situation, the cta_note, and a link that scrolls to the
page's weekly-email box (shown only when the page has one). CTAs sit only there, at the end of a
story, never inside the explanation. The buttons are ordinary links to lawsuit.center, so the
sitewide cta_click listener (add_cta_events.py, v5) counts them with their slot and stamps slot=
on click, with no change to that script.

The run refuses a story file that breaks the page's own copy rules (listed in check_story):
a cta option whose "like" names no hero button on the page, a cta slot already used on the page
or used twice, a slot that is not lowercase letters, digits and underscores,
a step that names a dated entry the page does not carry, a [[term]] with no meaning, a sentence
of 30 or more words, a step of 90 or more words, a sentence that starts with "And", an ellipsis,
or wording that tells a reader they have a claim or qualify. It warns, and still writes, when the
page's dated list has entries newer than the story's "through" date. The walk-through itself
tells the reader the same thing: "Told through December 8, 2026. The list below has 2 newer
updates."

The story text sits in the page as data and is drawn only when a reader opens the walk-through,
so the page's own text, word counts and dated list are unchanged. A reader without JavaScript
sees no block. The block sits between <!-- LI-WALK:BEGIN --> and <!-- LI-WALK:END -->, which
page handovers must keep. Every run takes the block out and puts it back at the story file's
"after" or "before" spot, so changing that field moves the block on the next run. It never moves
a page's dateModified or visible stamp; the workflow commits with [skip lastmod].

GA4 events (sent only when gtag is on the page): walk_open, walk_story (story), walk_step
(story, step, step_title), walk_term (term), walk_follow (story), walk_close (story, step).
Each carries page. A button click on the closing step is a cta_click, from add_cta_events.py.

    python3 add_walkthrough.py            # dry run: check every story, list what would change
    python3 add_walkthrough.py --apply    # write the pages that changed
    python3 add_walkthrough.py --refresh  # write only pages that already carry the walk-through
    python3 add_walkthrough.py --apply --page house-ncaa-settlement-update
                                          # place or update one page only; every other page,
                                          # with or without a story file, is left alone
    python3 add_walkthrough.py --remove   # take the walk-through off every page
"""

from __future__ import annotations

import argparse
import copy
import glob
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join("data", "walkthrough")
BEGIN, END = "<!-- LI-WALK:BEGIN -->", "<!-- LI-WALK:END -->"
BLOCK = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
PLACED = re.compile(r"[ \t]*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n\n", re.S)

SENTENCE_MAX = 30   # a sentence must stay under this many words
STEP_MAX = 90       # a step's spoken text must stay under this many words
VISUALS = {"tiles", "bars", "tally", "list"}
ADVICE = re.compile(
    r"\byou (?:may |might |likely |probably |do |don't |do not )?(?:have a (?:claim|case)|qualify|are eligible)\b"
    r"|\byour (?:claim|case) is\b|\byou should (?:file|sue|sign|opt)\b", re.I)

esc = lambda s: html.escape(s, quote=True)  # noqa: E731

CSS = """<style id="li-walk-css">
.li-walk{margin:8px 0 32px;background:var(--bg-alt);border:1px solid var(--border);border-left:3px solid var(--amber);border-radius:var(--radius);font-family:var(--sans);text-align:left}
.li-walk[hidden],.li-walk [hidden]{display:none}
.li-walk-invite,.li-walk-row{display:flex;gap:14px;align-items:flex-start}
.li-walk-invite{padding:18px 24px}
.li-walk-panel{padding:16px 24px 20px}
.li-walk-photo{width:44px;height:44px;border-radius:50%;object-fit:cover;flex:none;margin:2px 0 0}
.li-walk-main{flex:1;min-width:0}
.li-walk .li-walk-title{font-family:var(--display);font-weight:600;font-size:1.2rem;line-height:1.3;letter-spacing:-.01em;color:var(--ink-strong);margin:0 0 4px}
.li-walk .li-walk-text{font-family:var(--serif);font-size:1rem;line-height:1.6;color:var(--ink);margin:0 0 12px}
.li-walk button{font-family:var(--sans);cursor:pointer}
.li-walk button:focus-visible{outline:2px solid var(--ink-strong);outline-offset:2px}
.li-walk [tabindex="-1"]:focus{outline:none}
.li-walk .li-walk-go{min-height:44px;padding:11px 22px;border:0;border-radius:999px;background:var(--link);color:var(--bg);font-size:14.5px;font-weight:600;line-height:1.3;text-align:left}
.li-walk .li-walk-go:hover{background:var(--link-hover)}
.li-walk .li-walk-quiet{min-height:44px;padding:0 4px;border:0;background:none;color:var(--ink-muted);font-size:14px;text-decoration:underline}
.li-walk .li-walk-top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:0 0 10px}
.li-walk .li-walk-where{margin:0;font-size:13px;font-weight:600;color:var(--ink-muted)}
.li-walk .li-walk-dots{display:inline-flex;gap:5px;margin-left:10px;vertical-align:middle}
.li-walk .li-walk-dots i{width:8px;height:8px;border-radius:50%;background:var(--border-strong)}
.li-walk .li-walk-dots i.is-on{background:var(--link)}
.li-walk .li-walk-date{margin:0 0 2px;font-size:13px;color:var(--ink-muted)}
.li-walk .li-walk-say{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-lg);padding:12px 16px;margin:0;font-family:var(--serif);font-size:1.02rem;line-height:1.65;color:var(--ink)}
.li-walk .li-walk-term{display:inline;padding:0;border:0;border-bottom:1px dotted var(--ink-muted);background:none;color:inherit;font:inherit}
.li-walk .li-walk-def{margin:8px 0 0;font-size:14px;line-height:1.5;color:var(--ink-muted)}
.li-walk .li-walk-def:empty{display:none}
.li-walk .li-walk-pick{display:block;width:100%;min-height:44px;margin:10px 0 0;padding:12px 16px;border:1px solid var(--border-strong);border-radius:var(--radius);background:var(--surface);color:var(--ink-strong);font-size:15px;font-weight:600;line-height:1.4;text-align:left}
.li-walk .li-walk-pick:hover{border-color:var(--link)}
.li-walk .li-walk-pick span{display:block;font-size:13.5px;font-weight:400;color:var(--ink-muted)}
.li-walk .li-walk-vis{margin:14px 0 0}
.li-walk .li-walk-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.li-walk .li-walk-tile{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px;font-size:13.5px;line-height:1.45;color:var(--ink-muted)}
.li-walk .li-walk-tile strong{display:block;font-family:var(--display);font-size:1.35rem;font-weight:600;line-height:1.2;color:var(--ink-strong);margin:0 0 2px}
.li-walk .li-walk-tile p{margin:6px 0 0;font-family:var(--sans);font-size:13.5px;line-height:1.45;color:var(--ink)}
.li-walk .li-walk-bar{display:flex;align-items:center;gap:10px;margin:0 0 8px;font-size:13.5px;color:var(--ink-muted)}
.li-walk .li-walk-bar span:first-child{flex:0 0 96px}
.li-walk .li-walk-bar b{flex:1;min-width:0}
.li-walk .li-walk-bar i{display:block;height:14px;border-radius:3px;background:var(--link)}
.li-walk .li-walk-open-list{margin:0;padding:0 0 0 20px;font-family:var(--serif);font-size:1rem;line-height:1.55;color:var(--ink)}
.li-walk .li-walk-open-list li{margin:0 0 8px}
.li-walk .li-walk-visnote{margin:8px 0 0;font-size:13.5px;line-height:1.5;color:var(--ink-muted)}
.li-walk .li-walk-cta-ask{margin:14px 0 0;font-size:14.5px;line-height:1.5;color:var(--ink)}
.li-walk .li-walk-ctas{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;margin:10px 0 0}
.li-walk .li-walk-cta{display:flex;align-items:center;justify-content:center;min-height:44px;padding:11px 16px;background:var(--amber);color:#1a1306;border:1px solid var(--amber);border-radius:999px;font-size:14px;font-weight:600;line-height:1.3;text-align:center;text-decoration:none}
.li-walk .li-walk-cta:hover{filter:brightness(.95);color:#1a1306}
.li-walk .li-walk-cta:focus-visible{outline:2px solid var(--ink-strong);outline-offset:2px}
.li-walk .li-walk-cta-note{margin:10px 0 0;font-size:12.5px;line-height:1.5;color:var(--ink-muted)}
.li-walk .li-walk-follow{margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--border);font-size:14px;color:var(--ink)}
.li-walk .li-walk-follow button{min-height:44px;padding:0;border:0;background:none;color:var(--link);font-size:14px;font-weight:600;text-align:left;text-decoration:underline}
.li-walk .li-walk-nav{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:18px 0 0}
.li-walk .li-walk-foot{margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--border);font-size:12.5px;line-height:1.5;color:var(--ink-muted)}
@media (max-width:600px){.li-walk-invite{padding:16px 18px}.li-walk-panel{padding:14px 18px 18px}.li-walk .li-walk-photo{width:36px;height:36px}.li-walk .li-walk-nav{flex-direction:column-reverse;align-items:stretch}.li-walk .li-walk-go{width:100%}.li-walk .li-walk-bar span:first-child{flex-basis:84px}}
</style>"""

# One script for every page. It reads the story from the block's own data element, so the page
# makes no extra request. Every control is a <button>, so Tab, Enter and Space work. After each
# step is drawn, focus moves to the step's heading so a screen reader starts at the new step.
JS = r"""<script>
(function(){
  if (window.__liWalk) return; window.__liWalk = true;
  function el(tag, cls, text){
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function boot(){
    var boxes = document.querySelectorAll('aside.li-walk');
    Array.prototype.forEach.call(boxes, function(box){
      var data;
      try { data = JSON.parse(box.querySelector('script.li-walk-data').textContent); }
      catch (err) { return; }
      if (!data || !data.stories || !data.stories.length) return;
      var page = box.getAttribute('data-page') || '';
      data.stories.forEach(function(s){
        if (s.cta && s.cta.title)
          s.steps.push({title: s.cta.title, date: s.cta.date || 'Today', say: s.cta.say, closing: s.cta});
      });
      var signup = document.querySelector('aside.li-signup');
      var invite = box.querySelector('.li-walk-invite');
      var panel = box.querySelector('.li-walk-panel');
      var openBtn = box.querySelector('.li-walk-open');
      var photo = (data.narrator && data.narrator.photo) || '';
      var who = data.narrator ? data.narrator.name + ', ' + data.narrator.role : '';
      var cur = -1, at = 0;
      function ga(name, extra){
        if (typeof window.gtag !== 'function') return;
        var p = {page: page}; for (var k in (extra || {})) p[k] = extra[k];
        window.gtag('event', name, p);
      }
      function newer(){
        var n = 0, times = document.querySelectorAll('main ul.dev-list > li[id^="dev-"] time[datetime]');
        Array.prototype.forEach.call(times, function(t){
          if ((t.getAttribute('datetime') || '') > (data.through || '')) n++;
        });
        return n;
      }
      function longDate(iso){
        var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
        if (!m) return '';
        var names = ['January','February','March','April','May','June','July','August','September','October','November','December'];
        return names[+m[2] - 1] + ' ' + (+m[3]) + ', ' + m[1];
      }
      function row(main){
        var r = el('div', 'li-walk-row');
        if (photo) {
          var img = el('img', 'li-walk-photo');
          img.src = photo; img.alt = ''; img.width = 44; img.height = 44;
          r.appendChild(img);
        }
        main.className = 'li-walk-main';
        r.appendChild(main);
        return r;
      }
      function top(label, dots, total){
        var t = el('div', 'li-walk-top'), w = el('p', 'li-walk-where', label);
        if (total) {
          var d = el('span', 'li-walk-dots'); d.setAttribute('aria-hidden', 'true');
          for (var i = 0; i < total; i++) d.appendChild(el('i', i <= dots ? 'is-on' : ''));
          w.appendChild(d);
        }
        var c = el('button', 'li-walk-quiet', 'Close'); c.type = 'button';
        c.addEventListener('click', close);
        t.appendChild(w); t.appendChild(c);
        return t;
      }
      function foot(){
        var f = el('p', 'li-walk-foot'), bits = [];
        if (data.note) bits.push(data.note);
        var told = longDate(data.through);
        if (told) bits.push('Told through ' + told + '.');
        var n = newer();
        if (n) bits.push('The list below has ' + n + ' newer update' + (n === 1 ? '' : 's') + '.');
        f.textContent = bits.join(' ');
        return f;
      }
      function draw(nodes, focus){
        while (panel.firstChild) panel.removeChild(panel.firstChild);
        nodes.forEach(function(n){ panel.appendChild(n); });
        panel.appendChild(foot());
        if (focus) { focus.setAttribute('tabindex', '-1'); focus.focus(); }
      }
      function ask(){
        cur = -1; at = 0;
        var main = el('div'), q = el('p', 'li-walk-say', data.ask || 'Which story should I walk you through?');
        if (who) main.appendChild(el('p', 'li-walk-date', who));
        main.appendChild(q);
        data.stories.forEach(function(s, i){
          var b = el('button', 'li-walk-pick', s.name); b.type = 'button';
          if (s.sub) b.appendChild(el('span', '', s.sub));
          b.addEventListener('click', function(){ start(i); });
          main.appendChild(b);
        });
        draw([top('Walk me through it', 0, 0), row(main)], q);
      }
      function start(i){
        cur = i; at = 0;
        ga('walk_story', {story: data.stories[i].id});
        step();
      }
      function visual(v){
        var box = el('div', 'li-walk-vis');
        if (v.kind === 'tiles') {
          var g = el('div', 'li-walk-tiles');
          v.items.forEach(function(x){
            var t = el('div', 'li-walk-tile'); t.appendChild(el('strong', '', x[0]));
            t.appendChild(document.createTextNode(x[1])); g.appendChild(t);
          });
          box.appendChild(g);
        }
        if (v.kind === 'bars') {
          var max = 1; v.items.forEach(function(x){ if (x[1] > max) max = x[1]; });
          v.items.forEach(function(x){
            var r = el('div', 'li-walk-bar'), track = el('b'), bar = el('i');
            bar.style.width = Math.max(2, Math.round(x[1] / max * 100)) + '%';
            track.appendChild(bar);
            r.appendChild(el('span', '', x[0])); r.appendChild(track); r.appendChild(el('span', '', '+' + x[1]));
            box.appendChild(r);
          });
        }
        if (v.kind === 'tally') {
          var tg = el('div', 'li-walk-tiles');
          v.groups.forEach(function(grp){
            var t = el('div', 'li-walk-tile'); t.appendChild(el('strong', '', String(grp[1].length)));
            t.appendChild(document.createTextNode(grp[0]));
            grp[1].forEach(function(line){ t.appendChild(el('p', '', line)); });
            tg.appendChild(t);
          });
          box.appendChild(tg);
        }
        if (v.kind === 'list') {
          var ol = el('ol', 'li-walk-open-list');
          v.items.forEach(function(line){ ol.appendChild(el('li', '', line)); });
          box.appendChild(ol);
        }
        if (v.note) box.appendChild(el('p', 'li-walk-visnote', v.note));
        return box;
      }
      function step(){
        var story = data.stories[cur], steps = story.steps, s = steps[at], last = at === steps.length - 1;
        var other = data.stories.length > 1 ? (cur + 1) % data.stories.length : -1;
        var main = el('div'), head = el('p', 'li-walk-title', s.title);
        var say = el('p', 'li-walk-say'), def = el('p', 'li-walk-def');
        def.setAttribute('role', 'status'); def.setAttribute('aria-live', 'polite');
        String(s.say).split(/\[\[(.+?)\]\]/).forEach(function(part, n){
          if (n % 2) {
            var t = el('button', 'li-walk-term', part); t.type = 'button';
            t.addEventListener('click', function(){
              def.textContent = (data.terms && data.terms[part]) || '';
              ga('walk_term', {term: part});
            });
            say.appendChild(t);
          } else say.appendChild(document.createTextNode(part));
        });
        main.appendChild(head);
        if (s.date) main.appendChild(el('p', 'li-walk-date', s.date));
        main.appendChild(say); main.appendChild(def);
        if (s.visual) main.appendChild(visual(s.visual));
        if (s.closing) {
          var opts = s.closing.options || [];
          if (opts.length) {
            if (s.closing.ask) main.appendChild(el('p', 'li-walk-cta-ask', s.closing.ask));
            var ctas = el('div', 'li-walk-ctas');
            opts.forEach(function(o){
              var a = el('a', 'li-walk-cta', o.label);
              a.href = o.href; a.rel = 'noopener';
              ctas.appendChild(a);
            });
            main.appendChild(ctas);
            if (data.cta_note) main.appendChild(el('p', 'li-walk-cta-note', data.cta_note));
          }
          if (signup && data.follow) {
            var f = el('p', 'li-walk-follow');
            if (opts.length) f.appendChild(document.createTextNode('Following the case instead? '));
            var fb = el('button', '', data.follow); fb.type = 'button';
            fb.addEventListener('click', function(){
              ga('walk_follow', {story: story.id});
              signup.scrollIntoView({behavior: 'smooth', block: 'center'});
              var input = signup.querySelector('input[type="email"]');
              if (input) input.focus({preventScroll: true});
            });
            f.appendChild(fb);
            main.appendChild(f);
          }
        }
        var nav = el('div', 'li-walk-nav');
        var back = el('button', 'li-walk-quiet', 'Back'); back.type = 'button';
        back.addEventListener('click', function(){
          if (at > 0) { at--; step(); }
          else if (data.stories.length > 1) ask();
          else close();
        });
        var label = !last ? 'Next: ' + steps[at + 1].title
          : other >= 0 ? 'Next: ' + data.stories[other].name + ' (' + data.stories[other].sub + ')'
          : 'Start over';
        var next = el('button', 'li-walk-go', label); next.type = 'button';
        next.addEventListener('click', function(){
          if (!last) { at++; step(); }
          else if (other >= 0) start(other);
          else { at = 0; step(); }
        });
        nav.appendChild(back); nav.appendChild(next);
        main.appendChild(nav);
        draw([top(story.name + ' \u00b7 step ' + (at + 1) + ' of ' + steps.length, at, steps.length), row(main)], head);
        ga('walk_step', {story: story.id, step: at + 1, step_title: s.title});
      }
      function open(){
        invite.hidden = true; panel.hidden = false;
        ga('walk_open');
        if (data.stories.length > 1) ask(); else start(0);
      }
      function close(){
        ga('walk_close', {story: cur >= 0 ? data.stories[cur].id : '', step: cur >= 0 ? at + 1 : 0});
        panel.hidden = true; invite.hidden = false;
        openBtn.focus();
      }
      openBtn.addEventListener('click', open);
      box.hidden = false;
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
</script>"""


def words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9$%&'’.,-]*[A-Za-z0-9][A-Za-z0-9$%&'’.,-]*", text))


def sentences(text: str) -> list:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def spoken(story: dict) -> list:
    """Every piece of reader-facing text in a story file, as (where, text)."""
    out = [("invite title", story["invite"]["title"]), ("invite text", story["invite"]["text"]),
           ("ask", story.get("ask", "")), ("note", story.get("note", ""))]
    for term, meaning in story.get("terms", {}).items():
        out.append((f'term "{term}"', meaning))
    out += [("cta_note", story.get("cta_note", "")), ("follow", story.get("follow", ""))]
    for s in story["stories"]:
        cta = s.get("cta") or {}
        for key in ("title", "say", "ask"):
            out.append((f'{s["id"]} closing step {key}', cta.get(key, "")))
        for opt in cta.get("options", []):
            out.append((f'{s["id"]} closing step button', opt.get("label", "")))
        for n, step in enumerate(s["steps"], 1):
            where = f'{s["id"]} step {n}'
            out.append((where + " title", step["title"]))
            out.append((where, step["say"].replace("[[", "").replace("]]", "")))
            v = step.get("visual") or {}
            for item in v.get("items", []):
                out.append((where + " visual", item if isinstance(item, str) else str(item[1])))
            for label, lines in v.get("groups", []):
                out.append((where + " visual", label))
            if v.get("note"):
                out.append((where + " visual note", v["note"]))
    return [(w, t) for w, t in out if t]


def check_story(slug: str, story: dict, page: str) -> tuple:
    """(errors, warnings) for one story file against its page."""
    errors, warnings = [], []
    for key in ("through", "narrator", "invite", "stories"):
        if key not in story:
            errors.append(f"{slug}: story file has no \"{key}\"")
    if bool(story.get("after")) == bool(story.get("before")):
        errors.append(f'{slug}: story file needs exactly one of "after" or "before"')
    if errors:
        return errors, warnings
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", story["through"]):
        errors.append(f'{slug}: "through" must be YYYY-MM-DD')
    if len(story["stories"]) > 1 and not story.get("ask"):
        errors.append(f'{slug}: more than one story and no "ask" question')
    photo = story["narrator"].get("photo")
    if photo and not os.path.exists(photo):
        errors.append(f"{slug}: narrator photo {photo} not found")

    on_page = set(re.findall(r'<li\b[^>]*\bid="(dev-[^"]+)"', page))
    dated = re.findall(r'<li\b[^>]*\bid="dev-[^"]+"[^>]*>\s*<time datetime="(\d{4}-\d{2}-\d{2})"', page)
    terms = story.get("terms", {})
    for s in story["stories"]:
        for key in ("id", "name", "sub", "steps"):
            if not s.get(key):
                errors.append(f'{slug}: a story has no "{key}"')
        for n, step in enumerate(s.get("steps", []), 1):
            where = f'{slug}: {s.get("id")} step {n}'
            for key in ("title", "say"):
                if not step.get(key):
                    errors.append(f'{where} has no "{key}"')
            for eid in step.get("entries", []):
                if eid not in on_page:
                    errors.append(f"{where} names entry {eid}, which is not in the page's dated list")
            for term in re.findall(r"\[\[(.+?)\]\]", step.get("say", "")):
                if term not in terms:
                    errors.append(f'{where} marks "[[{term}]]" and "terms" has no meaning for it')
            said = step.get("say", "").replace("[[", "").replace("]]", "")
            if words(said) >= STEP_MAX:
                errors.append(f"{where} runs {words(said)} words (keep a step under {STEP_MAX})")
            v = step.get("visual")
            if v and v.get("kind") not in VISUALS:
                errors.append(f'{where} visual kind "{v.get("kind")}" is not one of {sorted(VISUALS)}')

    body = BLOCK.sub("", page)  # the page as it would be without the walk-through
    hero = {}
    for href in re.findall(r'<a\b[^>]*\bhref="(https://lawsuit\.center/[^"]+)"', body):
        slot = re.search(r"[?&](?:amp;)?utm_content=([^&\"]+)", href)
        if slot:
            hero.setdefault(slot.group(1), html.unescape(href))
    seen = set()
    for s in story["stories"]:
        cta = s.get("cta")
        if not cta:
            continue
        where = f'{slug}: {s.get("id")} closing step'
        for key in ("title", "say"):
            if not cta.get(key):
                errors.append(f'{where} has no "{key}"')
        if cta.get("options"):
            if not cta.get("ask"):
                errors.append(f'{where} has buttons and no "ask"')
            if not story.get("cta_note"):
                errors.append(f'{slug}: a story has case-review buttons and the file has no "cta_note"')
        elif not story.get("follow"):
            errors.append(f'{where} has no buttons and the file has no "follow" link to close on')
        for opt in cta.get("options", []):
            slot, like = opt.get("slot", ""), opt.get("like", "")
            if not opt.get("label"):
                errors.append(f"{where}: a button has no label")
            if not re.fullmatch(r"[a-z0-9_]+", slot):
                errors.append(f'{where}: slot "{slot}" must be lowercase letters, digits and underscores')
            if like not in hero:
                errors.append(f'{where}: "like" {like} names no lawsuit.center button on the page')
            if slot in hero:
                errors.append(f"{where}: slot {slot} is already used on the page")
            if slot in seen:
                errors.append(f"{where}: slot {slot} is used twice in the story file")
            seen.add(slot)

    for where, text in spoken(story):
        if "..." in text or "…" in text:
            errors.append(f"{slug}: {where} has an ellipsis")
        if ADVICE.search(text):
            errors.append(f"{slug}: {where} tells the reader about their own claim: \"{ADVICE.search(text).group(0)}\"")
        for sent in sentences(text):
            if words(sent) >= SENTENCE_MAX:
                errors.append(f"{slug}: {where} has a {words(sent)}-word sentence (keep under {SENTENCE_MAX}): \"{sent[:70]}\"")
            if re.match(r"And\b", sent):
                errors.append(f"{slug}: {where} has a sentence that starts with \"And\"")

    newer = sorted(d for d in dated if d > story["through"])
    if newer:
        warnings.append(f'{slug}: {len(newer)} dated entr{"y is" if len(newer) == 1 else "ies are"} newer than '
                        f'"through" {story["through"]} (newest {newer[-1]}). Update the story file.')
    if dated and story["through"] > max(dated):
        errors.append(f'{slug}: "through" {story["through"]} is later than the newest dated entry {max(dated)}')
    return errors, warnings


def cta_href(page: str, like: str, slot: str) -> str:
    """The hero button's own link with the option's slot swapped in."""
    body = BLOCK.sub("", page)
    for href in re.findall(r'<a\b[^>]*\bhref="(https://lawsuit\.center/[^"]+)"', body):
        href = html.unescape(href)
        if re.search(r"[?&]utm_content=" + re.escape(like) + r"(?:&|$)", href):
            return re.sub(r"([?&]utm_content=)" + re.escape(like) + r"(?=&|$)", r"\g<1>" + slot, href)
    raise ValueError(f"no lawsuit.center link with utm_content={like}")


def block(slug: str, story: dict, page: str) -> str:
    public = copy.deepcopy({k: story[k] for k in ("through", "narrator", "ask", "note", "cta_note", "follow",
                                                   "terms", "stories") if k in story})
    for s in public["stories"]:
        s["steps"] = [{k: v for k, v in step.items() if k != "entries"} for step in s["steps"]]
        if s.get("cta"):
            s["cta"]["options"] = [{"label": o["label"], "slot": o["slot"],
                                    "href": cta_href(page, o["like"], o["slot"])} for o in s["cta"].get("options", [])]
    data = json.dumps(public, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\!--")
    inv, photo = story["invite"], story["narrator"].get("photo")
    img = (f'\n    <img class="li-walk-photo" src="{esc(photo)}" alt="" width="44" height="44" loading="lazy">'
           if photo else "")
    return f"""{BEGIN}
{CSS}
<aside class="li-walk" id="walk-me-through" aria-label="A walk-through of the updates on this page" data-page="{esc(slug)}" hidden>
  <div class="li-walk-invite">{img}
    <div class="li-walk-main">
      <p class="li-walk-title">{esc(inv["title"])}</p>
      <p class="li-walk-text">{esc(inv["text"])}</p>
      <button type="button" class="li-walk-go li-walk-open">{esc(inv["button"])}</button>
    </div>
  </div>
  <div class="li-walk-panel" hidden></div>
  <script type="application/json" class="li-walk-data">{data}</script>
</aside>
{JS}
{END}"""


def place(text: str, new_block: str, story: dict) -> tuple:
    """Take any existing block out, then put the new one at the story file's spot."""
    had = BEGIN in text
    base = remove(text) if had else text
    if story.get("after"):
        marker = "<!-- " + story["after"] + ":END -->"
        i = base.find(marker)
        if i < 0:
            return text, ""
        nl = base.find("\n", i + len(marker))
        at = len(base) if nl < 0 else nl + 1  # start of the line after the marker
        where = f"after {story['after']}"
    else:
        m = re.search(r'<h2\b[^>]*\bid="' + re.escape(story["before"]) + r'"', base)
        if not m:
            return text, ""
        at = base.rfind("\n", 0, m.start()) + 1  # start of the heading's line, so indentation stays
        where = f"before #{story['before']}"
    new = base[:at] + new_block + "\n\n" + base[at:]
    if not had:
        return new, where
    return new, ("moved " + where if new.find(BEGIN) != text.find(BEGIN) else "replaced")


def remove(text: str) -> str:
    """The page as it was before the walk-through went on."""
    new = PLACED.sub("", text, count=1)
    return new if new != text else BLOCK.sub("", text, count=1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the pages that changed")
    ap.add_argument("--refresh", action="store_true",
                    help="write only pages that already carry the walk-through (a changed story file)")
    ap.add_argument("--remove", action="store_true", help="take the walk-through off every page")
    ap.add_argument("--page", default="", help="limit the run to this one page slug (no .html)")
    args = ap.parse_args()
    os.chdir(ROOT)
    write = args.apply or args.refresh or args.remove

    changed, problems, notes = [], [], []
    listed = set()
    only = args.page.strip().removesuffix(".html")
    if only and not os.path.exists(only + ".html"):
        print(f"::error::--page {only}: no page named {only}.html")
        return 1
    files = [] if args.remove else sorted(glob.glob(os.path.join(DATA, "*.json")))
    if only:
        files = [f for f in files if os.path.basename(f)[:-5] == only]
    for story_path in files:
        slug = os.path.basename(story_path)[:-5]
        path = slug + ".html"
        listed.add(path)
        try:
            with open(story_path, encoding="utf-8") as fh:
                story = json.load(fh)
        except ValueError as err:
            problems.append(f"{story_path}: not valid JSON ({err})")
            continue
        if not os.path.exists(path):
            problems.append(f"{story_path}: no page named {path}")
            continue
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        if args.refresh and BEGIN not in old:
            notes.append(f"{slug}: story file present and the page does not carry the walk-through yet. "
                         f"Run the workflow with apply = true and page = {slug} to place it.")
            continue
        errors, warnings = check_story(slug, story, old)
        notes += warnings
        if errors:
            problems += errors
            continue
        new, how = place(old, block(slug, story, old), story)
        if not how:
            spot = (f'no <!-- {story["after"]}:END --> marker to put the walk-through after' if story.get("after")
                    else f'no <h2 id="{story["before"]}"> to put the walk-through in front of')
            problems.append(f"{path}: {spot}")
            continue
        if new != old:
            changed.append((path, how))
            if write:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)

    # A page that carries the walk-through and has no story file loses it.
    for path in sorted(glob.glob("*.html")):
        if path in listed or (only and path != only + ".html"):
            continue
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        if BEGIN not in old:
            continue
        changed.append((path, "removed" if args.remove else "removed (no story file)"))
        if write:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(remove(old))

    print(f"  {len(changed)} files {'patched' if write else 'would change (dry run)'}")
    for path, how in changed:
        print(f"  {path}: {how}")
    for n in notes:
        print(f"::warning::{n}")
    for p in problems:
        print(f"::error::{p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
