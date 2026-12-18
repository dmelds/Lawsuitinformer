#!/usr/bin/env python3
"""Check that consumer-facing AI pages read for a consumer.

Companion to check_date_consistency.py. That script catches pages that lie
about when they were updated. This one catches pages written for the wrong
reader: trade vocabulary, run-on enumerations, FAQ markup that disagrees
with the page, and copy that tells a visitor whether they have a claim.

Every rule here exists because the defect was found by hand on a live page,
not because it seemed like a good idea.

Scope
-----
Two tiers.

SITEWIDE, every page: the reader-adjudicating rule, the FAQ-schema rule,
the paragraph-length rule, the CTA rules (CTA_EXEMPT aside) and the safety
lines rule. The first two are universal by nature. Copy that tells a visitor
whether they have a claim is wrong on any page the site publishes, and FAQ markup that disagrees
with the page is broken markup wherever it sits. Scoping them to one cluster
was an accident of how this script grew: on 2026-09-05 a sitewide run found
169 drifted FAQ questions across 47 pages, 31 of which were declaring
questions to Google that appeared nowhere on the page.

PAGES below, the AI-litigation cluster: everything else. The jargon
blocklist, sentence length, ellipses and the title/description conventions
are calibrated for that cluster's reader and would be noise elsewhere. The
grade ceiling applies to CASE_PAGES only, since card text on hubs skews the
score.

Rules
-----
ERROR  Reader-adjudicating language. Copy that tells a visitor they do or do
       not have a claim. The site is operated by a licensed attorney and
       cannot make that call about a reader it knows nothing about. This is
       the only rule that is always an error regardless of page.
ERROR  FAQ schema that does not match the visible FAQ. Either a question in
       the markup has no visible answer on the page, or a visible answer has
       drifted from the one in the markup. Google expects FAQ content to be
       visible, and drifted answers go stale invisibly.
ERROR  Grade level above GRADE_MAX on a case page. These pages are read by
       families, often in the worst week of their lives.
ERROR  Doubled sentence punctuation, sitewide: a period after a period
       ("company..") or after a question mark ("area?."), in visible copy
       or in JSON-LD. Added 2026-10-05 after an upload on 2026-09-04 put 66
       of them on five pages (states-suing-ai-companies, minecraft-lawsuit,
       take-it-down-act, pfas-water-contamination-lawsuits, start-here),
       FAQ schema included, and nothing caught them for a month. A real
       ellipsis is three dots and is left to the ellipsis rule below.
ERROR  Link to a law firm's or legal nonprofit's own site, sitewide, in a
       link or in JSON-LD. The hosts are listed in data/firm_hosts.txt.
       Added 2026-11-12 after a count found 13 pages citing a firm's client
       alert, press release or case page as a source (nine defense firms,
       two legal nonprofits that bring cases), and one update page linking
       the plaintiffs' co-lead firm. Cite the filing, the court record, the
       legislature's bill record or a news report instead.
WARN   Link to a host that reads like a law firm's (law, legal, attorney,
       lawyer or injury in its name) and is on neither list in
       data/firm_hosts.txt. Add the host there, blocked or marked ok.
WARN   Jargon term from BLOCKLIST. Each has a plain equivalent. Some survive
       review (a docket number, a statute a page is genuinely about), so
       this warns rather than blocks.
WARN   Sentence at or above SENTENCE_MAX words. Usually an enumeration that
       wants to be a list.
WARN   Prose block (<p>, <li>, <blockquote>, <dd>, <td>) at or above
       PARAGRAPH_MAX words, sitewide. Added 2026-09-25
       after a 171-word, eight-sentence paragraph on meta-lawsuit.html that
       carried a case's filing, verdict, penalty and the company's response
       as one block. A reader on a phone sees a wall. Split at the change of
       subject: what happened, what the jury found, what comes next. When
       the rule was added, 120 words flagged 34 paragraphs on 19 pages.
       Widened the same day to list items and other prose blocks after a
       199-word <li> on openai-lawsuits.html passed unflagged.
WARN   Prose block at or above UPDATE_PARAGRAPH_MAX words on an update page
       (a page with a ul.dev-list, plus UPDATE_PAGES_EXTRA). Added 2026-11-10
       after a news edit added one sentence to a FAQ answer on
       hernia-mesh-lawsuit.html and took it from 86 words to 98: under the
       sitewide 120, over the 90 the house rule sets for every draft. Update
       pages are edited several times a week, one sentence at a time, which
       is how a block creeps. When the rule was added it flagged one block
       on main: a 95-word dated entry on hair-relaxer-lawsuit-updates.html.
       A FAQ answer has to stay one <p> to match
       its FAQPage JSON-LD, so tighten it instead of splitting it.
WARN   Ellipses, or a title over 60 / description outside 110-160. House
       conventions, checked here because nothing else checks them.
WARN   Byline, sitewide outside BYLINE_EXEMPT. Added 2026-10-14 after two
       rewrite batches shipped 31 pages with the tail of the byline dropped
       (11 with "California-licensed attorney" alone, 20 with the bare name).
       The house byline is BYLINE; the four bio pages carry the Bar number
       and are exempt.
WARN   CTA set, sitewide outside CTA_EXEMPT. Added 2026-10-02 after a
       rewrite of peritoneal-mesothelioma.html shipped with only the two
       closing boxes it inherited, both reporting under one utm_content
       slot, while the strongest asbestos pages carry a top strip and
       mid-page CTAs. A CTA here is an <a> to lawsuit.center outside header,
       nav and footer, matching what the cta_click listener counts. The page
       is flagged when it has fewer than CTA_MIN of them, none before the
       second <h2> (the reader's first screen or two), two that share a
       utm_content slot, or one with no utm_content at all. A shared or
       missing slot means GA4 cannot say which placement earned the click.
       When the rule was added it flagged 212 of the 245 pages it covers:
       160 with fewer than CTA_MIN, 85 of those with none at all, 122 with
       nothing before the second <h2>, 6 sharing a slot and 4 with untagged
       links. mesothelioma-lawsuit.html and who-qualifies-for-an-asbestos-
       lawsuit.html were among the 85: their CTA boxes link to other
       Informer pages, never to Center.

WARN   Safety lines, sitewide outside SAFETY_EXEMPT. Added 2026-12-18. A
       page that talks about suicide or self-harm SAFETY_MIN times or more
       with no 988 line, or about the sexual exploitation of children
       SAFETY_MIN times or more with no NCMEC CyberTipline or Take It Down
       line. Every page in CASE_PAGES must carry a 988 line whatever its
       count, because the house way to write a case page says "died" and
       keeps the word suicide rare: Lacey, Shamblin, Garcia and Carrier
       each use it three times or fewer, so a new page written like them
       would slip under SAFETY_MIN. Adding a new case page to CASE_PAGES is
       what puts it under this leg. The words inside a crisis box are not
       counted, so the box cannot vouch for itself. Informer does not age-gate these pages,
       because some of their readers are the teenagers the cases are about;
       the crisis and reporting lines are what a reader gets instead, and
       add_content_note.py puts them on. A page already listed in that
       script and waiting on its hold date is not reported: the script's
       daily run writes it. At 5 the rule flagged three pages on 2026-12-18
       (roblox-lawsuit, snapchat-lawsuit, ai-lawsuits); at 3 it also caught
       pages that only mention the subject, like the NCAA update and the
       state laws listing, so 3 is too low. A count cannot tell one person's
       story from a summary, which is why this warns and never errors, and
       why it does not check the one-line content note: whether a page needs
       the note is a call about the page, made when it is added to the
       script.

NEW TEXT, with --base. Added 2026-11-17. Every rule above reads a whole page,
and only the AI cluster gets the jargon and sentence rules. The 20 update
pages are edited several times a week and got neither: on 2026-11-17 two
drafts passed this script with 0 warnings while carrying a court order's own
wording ("show a good-faith basis", "stays on the docket", "lists the
plaintiffs it covers in an appendix"), and
the same day main's update pages held 50 sentences of 30 words or more that
no rule reads. Turning the cluster rules on for whole update pages would
report all of that old text on every run. --base REF reads only what an edit
changed: each prose block on the page that the same page on REF does not
have, on any page, with the Sources list left out because a citation names
an order by its title. On that text:
WARN   Sentence at or above NEW_SENTENCE_MAX words (the house rule for a
       draft; the cluster's SENTENCE_MAX is for old text).
WARN   Block at or above UPDATE_PARAGRAPH_MAX words, on a page the
       update-page rule does not already cover.
WARN   Court wording from COURT_WORDING, with the plain words to use.
WARN   Sentence that starts with "And".
WARN   Reading grade above GRADE_MAX, when the new text runs to
       NEW_GRADE_MIN_WORDS words or more (the score swings on less).
The grade of the new text prints with each page that has any. Without --base
nothing here runs and the report is unchanged.

Setup
-----
textstat scores grade level with NLTK's CMU pronouncing dictionary, which it
downloads on first use. Where that download is refused (a sandbox whose proxy
NLTK's SSRF guard rejects, or a host that cannot reach
raw.githubusercontent.com), fetch the same file with git instead:

    git clone --depth 1 --filter=blob:none --sparse \
        https://github.com/nltk/nltk_data.git /tmp/nltk_data_src
    git -C /tmp/nltk_data_src sparse-checkout set packages/corpora
    mkdir -p ~/nltk_data/corpora
    cp /tmp/nltk_data_src/packages/corpora/cmudict.zip ~/nltk_data/corpora/
    cd ~/nltk_data/corpora && unzip -o cmudict.zip

Only the grade rule needs it, and only CASE_PAGES are graded, so a --page
run on any other page works without it. Do not substitute a homemade
syllable count: on 2026-10-02 one read 10.3 on a page textstat scored 9.8.

Usage
-----
    python3 check_consumer_readability.py              # report, exit 0
    python3 check_consumer_readability.py --strict     # exit 1 on any ERROR
    python3 check_consumer_readability.py --page X.html
    python3 check_consumer_readability.py --page X.html --base HEAD
                                         # also read the text the edit
                                         # changed, against X.html on HEAD
"""
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import textstat
except ImportError:
    sys.exit("needs textstat:  pip install textstat --break-system-packages")

GRADE_MAX = 10.5
SENTENCE_MAX = 45
PARAGRAPH_MAX = 120
UPDATE_PARAGRAPH_MAX = 90
# --base rules, read on the text an edit changed (see NEW TEXT above).
NEW_SENTENCE_MAX = 30
NEW_GRADE_MIN_WORDS = 60
# Update pages with no ul.dev-list. hernia-mesh-lawsuit owns status for its
# cluster and keeps the dated entries on recent-developments.
UPDATE_PAGES_EXTRA = {"hernia-mesh-lawsuit.html"}
UPDATE_LIST_RE = re.compile(r'<ul[^>]*class="[^"]*\bdev-list\b', re.I)
CTA_MIN = 3

# House byline, as it appears on the page. The &middot; spelling renders the
# same and is accepted. Pages that carry the Bar number instead are exempt.
BYLINE = 'By <a href="david-meldofsky">David Meldofsky</a>, California-licensed attorney'
BYLINE_TAILS = (" · Founder, Lawsuit Informer", " &middot; Founder, Lawsuit Informer")
BYLINE_EXEMPT = {"about.html", "david-meldofsky.html", "editorial-policy.html", "start-here.html"}
BYLINE_RE = re.compile(r'By <a href="david-meldofsky">David Meldofsky</a>[^\n<]*')


def byline_problems(html):
    """One finding when the page has a byline and it is not the house byline."""
    m = BYLINE_RE.search(html)
    if not m:
        return []
    found = m.group(0).rstrip()
    if any(found == BYLINE + t for t in BYLINE_TAILS):
        return []
    return [f"byline is {found[3:60]!r}...; want {BYLINE[3:]!r} + ' · Founder, Lawsuit Informer'"]

# Safety lines (added 2026-12-18; see the rule above). SAFETY_MIN mentions of
# suicide or self-harm need a 988 line; SAFETY_MIN mentions of child sexual
# exploitation need a CyberTipline or Take It Down line. Add a page to
# SAFETY_EXEMPT only with a reason beside it.
SAFETY_MIN = 5
SAFETY_EXEMPT = set()
SUICIDE_WORDS = re.compile(
    r"suicid|took (?:his|her|their) own life|self-harm", re.I)
EXPLOIT_WORDS = re.compile(
    r"sexual(?:ly)? (?:abuse|assault|exploit)|groom|predator|sextortion"
    r"|child sexual abuse material", re.I)
CRISIS_BOX = re.compile(
    r'<div class="[^"]*\bcrisis-resource-box\b[^"]*">.*?</div>', re.S | re.I)
MAIN_RE = re.compile(r"<main\b.*?</main>", re.S | re.I)
LINE_988 = re.compile(r"\b988\b")
REPORT_LINE = re.compile(r"cybertip|takeitdown", re.I)


def _queued_in_content_notes(name):
    """True when add_content_note.py lists the page and its hold date has not
    come yet, so its daily run will write the lines. A listed page that is due
    and still lacks them is reported: the run failed or has not happened."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import add_content_note as acn
    except Exception:
        return False
    slug = name[:-5] if name.endswith(".html") else name
    if slug not in acn.listed():
        return False
    hold = acn.HOLDS.get(slug)
    if not hold:
        return False
    import datetime as _dt
    today = _dt.datetime.now(acn.BOGOTA).date()
    return today < _dt.date.fromisoformat(hold)


def safety_problems(html, name):
    """Findings for a page that talks about suicide or child sexual exploitation
    and carries no crisis or reporting line. Counts read <main> with crisis
    boxes taken out."""
    m = MAIN_RE.search(html)
    body = m.group(0) if m else html
    body = STRIP.sub(" ", body)
    without_box = CRISIS_BOX.sub(" ", body)
    text = " ".join(re.sub(r"<[^>]+>", " ", without_box).split())
    page_text = " ".join(re.sub(r"<[^>]+>", " ", body).split())
    out = []
    n_sui = len(SUICIDE_WORDS.findall(text))
    if name in CASE_PAGES and not LINE_988.search(page_text):
        out.append("case page with no 988 line: add the page to "
                   "add_content_note.py NOTES (or BOXES)")
    elif n_sui >= SAFETY_MIN and not LINE_988.search(page_text):
        out.append(f"talks about suicide or self-harm {n_sui} times and has no "
                   f"988 line: add the page to add_content_note.py")
    n_exp = len(EXPLOIT_WORDS.findall(text))
    if n_exp >= SAFETY_MIN and not REPORT_LINE.search(html):
        out.append(f"talks about child sexual exploitation {n_exp} times and "
                   f"has no CyberTipline or Take It Down line: add the page "
                   f"to add_content_note.py REPORT")
    if out and _queued_in_content_notes(name):
        return []
    return out

# Pages with no intake job: legal notices, people pages, the form's own
# confirmation page. Add to this set rather than loosening a CTA rule.
CTA_EXEMPT = {
    "404.html", "thank-you.html", "privacy-policy.html", "disclaimer.html",
    "sms-terms.html", "about.html", "contact.html", "editorial-policy.html",
    "david-meldofsky.html", "dr-thomas-hatzilabrou.html",
    # Added 2026-10-05. Lawsuit Center has no intake for the House v. NCAA
    # settlement, and both pages tell athletes the claims process is free and
    # to start at the official settlement site; a case-review CTA there would
    # contradict the page. The rest are editorial and index pages whose job is
    # to send readers to other Informer pages, not to Center.
    "house-ncaa-settlement-update.html", "house-ncaa-settlement-explained.html",
    "news-and-analysis.html", "legal-terms-glossary.html",
    "contributor-guidelines.html", "community-education.html",
    "professor-perspective.html", "browse-lawsuits.html",
    # Added 2026-10-06. Its readers are people who have been sued, mostly
    # over debts. Every Lawsuit Center intake is for people bringing an
    # injury claim, so a case-review CTA would send a defendant to the
    # wrong desk.
    "what-happens-if-you-ignore-a-lawsuit.html",
}
CTA_LINK = re.compile(
    r'<a\b[^>]*\bhref="(https?://(?:www\.)?lawsuit\.center[^"]*)"', re.I)

# Case pages held to GRADE_MAX. Hubs and listing pages are scanned for
# everything else but not graded, since card text skews the score.
CASE_PAGES = [
    "raine-v-openai-lawsuit.html",
    "parish-v-openai-lawsuit.html",
    "lacey-v-openai-lawsuit.html",
    "shamblin-v-openai-lawsuit.html",
    "carrier-v-openai-lawsuit.html",
    "chatgpt-overdose-lawsuit-scott.html",
    "chatgpt-fsu-shooting-lawsuit.html",
    "tumbler-ridge-openai-lawsuits.html",
    "garcia-v-character-ai-lawsuit.html",
    "openai-school-shooting-lawsuits-ai-product-liability.html",
]
OTHER_PAGES = [
    "ai-injury-lawsuits.html",
    "openai-lawsuits.html",
    # State enforcement action. No claimant pool, so it is not a page a family
    # lands on to find out whether they have a claim, and the case-page grade
    # ceiling does not fit it. Excluded from the CTA sweep for the same reason.
    "florida-v-openai-lawsuit.html",
    "jccp-5431-chatgpt-product-liability-cases.html",
    "ai-output-product-or-content.html",
    "ai-lawsuits.html",
    "character-ai-lawsuit.html",
    "news-and-analysis.html",
    "browse-lawsuits.html",
]
PAGES = CASE_PAGES + OTHER_PAGES

# Trade vocabulary with a plain equivalent. Value is the suggestion shown.
BLOCKLIST = {
    r"\bdoctrinal(ly)?\b": "say what the question is",
    r"\bcauses? of action\b": "claims",
    r"\bpleads?\b|\bpleaded\b|\bpleading\b": "says / argues",
    r"\bdispositive\b": "rulings that end the case",
    r"\bpretrial\b": "before trial",
    r"\bcognizable\b": "drop it",
    r"\bpreclusive\b": "drop it",
    r"\bthreshold (question|dispute)\b": "the question that comes first",
    r"\bsafer alternative design\b": "a safer version was possible",
    r"\bstrict products? liability\b": "treating it like a defective product",
    r"\bproximate cause\b": "whether it actually caused the harm",
    r"\bbattleground\b": "combat metaphor",
    r"\bplaybook\b": "trade framing",
    r"\bpotential value\b": "never describe a death case's value",
    r"\bdocket\b": "cases / the courts",
    r"\bpatterned? (its|their) theories\b": "borrowed from",
    r"\bmoving papers\b|\bmotion practice\b": "arguments before the judge",
}

# A court order's own wording, with the plain words a reader needs. Read only
# on new text (--base). The first five were found in drafts on 2026-11-17; the
# rest are the same family. "Does not reach" was found the same day and is
# left off: five of its seven uses on main were plain English.
COURT_WORDING = {
    r"\bgood[- ]faith basis\b": "an honest reason to believe",
    r"\bshow(?:ing)? cause\b": "explain why",
    r"\bwith prejudice\b": "and cannot be filed again",
    r"\bwithout prejudice\b": "and can be filed again",
    r"\bon the docket\b": "open / in the court file",
    # Not the bare word: an appendix is also an organ on the medical pages.
    r"\bappendix [A-Z]\b|\b(?:in|as) an appendix\b|\bappendix to\b": "a list that comes with the order",
    r"\bpursuant to\b": "under",
    r"\bstipulat(?:ion|ions|ed|e|es)\b": "both sides agreed",
    # A court staying a case, not the plain verb: on 2026-11-17 main used
    # "stayed" 15 times and 13 were "stayed on the market", "stayed healthy".
    r"\bstay(?:ed)? pending\b|\b(?:was|were|is|are|been|be|remains?) stayed\b"
    r"|\bstayed (?:the |all |those |these |its |their )?(?:cases?|claims?|actions?"
    r"|proceedings?|litigation|deadlines?|discovery)\b"
    r"|\b(?:cases?|claims?|proceedings?|deadlines?|discovery) stayed\b"
    r"|\bstayed [A-Z]\w+ v\.|\b(?:court|judge) stayed\b": "paused until",
    r"\bremand(?:ed|s)?\b": "sent back",
    r"\bvacat(?:ed|es|ur)\b": "canceled / threw out",
    r"\bsua sponte\b": "on her own",
    r"\binterlocutory\b": "before the case ends",
}
# The Sources list: from its heading to the next h2. A citation names an order
# by its title ("order to show cause"), so the new-text rules skip it. The
# heading reads "Sources" on 59 Informer pages and "Sources and further
# reading" or "Sources and background reading" on 20 more; until 2026-11-18
# only the first was matched, so a citation on raine-v-openai-lawsuit.html
# was read as a 37-word sentence of body copy.
SOURCES_SECTION = re.compile(
    r"<h2\b[^>]*>\s*Sources(?:\s+and\s+(?:further|background)\s+reading)?\s*</h2>"
    r".*?(?=<h2\b|</main>|</article>|\Z)",
    re.S | re.I)

ADJUDICATING = [
    r"would not cover you",
    r"you do not have a (claim|case)",
    r"you have no (claim|case)",
    r"does not apply to you",
    r"for most people reading this,? no",
    r"you (cannot|can't) sue",
    r"this will not affect you",
    r"you are not eligible",
]

# Forms are controls, not prose: the weekly-email signup box (add_signup_boxes.py) lists every
# case as a checkbox label, and read as text those labels ran together into one long "sentence".
STRIP = re.compile(
    r"<script.*?</script>|<style.*?</style>|<header.*?</header>"
    r"|<footer.*?</footer>|<nav.*?</nav>|<form\b.*?</form>", re.S | re.I)
DOUBLE_STOP = re.compile(r'(?:[A-Za-z0-9)%]\.|\?)\.(?=[\s<"]|$)', re.M)
NON_LD_SCRIPT = re.compile(
    r"<script(?![^>]*application/ld\+json)[^>]*>.*?</script>|<style.*?</style>",
    re.S | re.I)
LD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)


# Block ends a reader sees as a break. A title, heading, table-of-contents
# item or related-pages link closes its thought without a period, so splitting
# visible_text() on punctuation alone glued them into the next sentence: on
# 2026-11-02 every long-sentence warning on ai-lawsuits, character-ai-lawsuit
# and chatgpt-fsu-shooting-lawsuit was the <title>, skip link, H1, byline and
# "On This Page" list read as one 45-77 word "sentence".
HEAD = re.compile(r"<head\b.*?</head>", re.S | re.I)
BLOCK_END = re.compile(
    r"</(?:h[1-6]|p|li|td|th|dt|dd|div|section|caption|figcaption|blockquote"
    r"|button|label)>|<br\s*/?>", re.I)


def sentences(html):
    """Visible sentences, split at sentence punctuation and at every block
    end, with <head> left out. Used by the sentence-length rule and the grade
    score, which both depend on where one sentence stops."""
    body = HEAD.sub(" ", html)
    body = STRIP.sub(" ", body)
    body = BLOCK_END.sub(" \x01 ", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = (body.replace("&mdash;", "-").replace("&rsquo;", "'")
                .replace("&amp;", "&").replace("&nbsp;", " "))
    out = []
    for chunk in body.split("\x01"):
        chunk = " ".join(chunk.split())
        if chunk:
            out.extend(s for s in re.split(r"(?<=[.!?])\s+", chunk) if s)
    return out


def visible_text(html):
    body = STRIP.sub(" ", html)
    body = re.sub(r"<[^>]+>", " ", body)
    body = (body.replace("&mdash;", "-").replace("&rsquo;", "'")
                .replace("&amp;", "&").replace("&nbsp;", " "))
    return " ".join(body.split())


# Every element a reader sees as one block of prose. A <li> in a dated
# "Recent Developments" list reads exactly like a paragraph, and one ran to
# 199 words on openai-lawsuits.html before this counted it (2026-09-25).
BLOCKS = ("p", "li", "blockquote", "dd", "td")


def paragraphs(html):
    """Word count and opening words of every prose block (<p>, <li>,
    <blockquote>, <dd>, <td>) outside header, nav and footer. A block that
    contains another block (a <li> holding a nested list, a <blockquote>
    holding <p>s) is skipped so the inner blocks are counted once each."""
    body = STRIP.sub(" ", html)
    out = []
    for tag in BLOCKS:
        pat = rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>"
        for m in re.finditer(pat, body, re.S | re.I):
            inner = m.group(1)
            if re.search(r"<(?:p|li|ul|ol|blockquote|dd|table)[\s>]", inner, re.I):
                continue
            t = norm(re.sub(r"<[^>]+>", " ", inner))
            if t:
                out.append((len(t.split()), t))
    return out


DICT_HELP = (
    "textstat needs NLTK's cmudict and could not load it. See Setup in this "
    "file's docstring for the git-based install.")


def grade_level(text):
    """Flesch-Kincaid grade, or a clean exit with the install steps when the
    dictionary is missing, instead of a two-screen NLTK traceback."""
    try:
        return textstat.flesch_kincaid_grade(text)
    except LookupError:
        sys.exit(DICT_HELP)


def cta_problems(html):
    """CTA-set findings for one page. Counts the same links the cta_click
    listener counts: lawsuit.center anchors outside header, nav and footer.
    HTML comments are stripped first, since a commented-out CTA is not one."""
    body = re.sub(r"<!--.*?-->", " ", html, flags=re.S)
    body = STRIP.sub(" ", body)
    links = [(m.start(), m.group(1).replace("&amp;", "&"))
             for m in CTA_LINK.finditer(body)]
    out = []
    if len(links) < CTA_MIN:
        out.append(f"{len(links)} CTA(s) to lawsuit.center; want at least "
                   f"{CTA_MIN} (top strip, mid-page inline-cta, closing box)")
    if not links:
        return out
    h2 = [m.start() for m in re.finditer(r"<h2[\s>]", body, re.I)]
    cut = h2[1] if len(h2) > 1 else len(body)
    if not any(pos < cut for pos, _ in links):
        out.append("no CTA before the second <h2>; the first one sits below "
                   "the reader's first screen or two")
    slots = []
    for _, href in links:
        m = re.search(r"[?&]utm_content=([^&#]+)", href)
        slots.append(m.group(1) if m else None)
    untagged = slots.count(None)
    if untagged:
        out.append(f"{untagged} CTA(s) with no utm_content; GA4 records "
                   f"them as slot 'unknown'")
    seen = {}
    for sl in slots:
        if sl:
            seen[sl] = seen.get(sl, 0) + 1
    for sl, n in seen.items():
        if n > 1:
            out.append(f"utm_content={sl} used by {n} CTAs; each placement "
                       f"needs its own slot")
    return out


def visible_faq(html):
    """Question -> answer for the on-page FAQ, if there is one.

    Anchor on the heading element, never on bare text. Pages carry a
    table-of-contents link with the same wording, and matching that instead
    of the real heading yields an empty section and a page-full of phantom
    "not visible" errors.
    """
    m = re.search(r'<h2[^>]*\bid="faq"', html)
    if not m:
        m = re.search(r"<h2[^>]*>[^<]*(?:Common [Qq]uestions|Frequently [Aa]sked)", html)
    if not m:
        return {}
    start = m.start()
    stops = [html.find("<h2", start + 10)]
    for tag in ("<footer", "</main>", "</article>"):
        k = html.find(tag, start + 10)
        if k > 0:
            stops.append(k)
    stops = [k for k in stops if k > 0]
    end = min(stops) if stops else len(html)
    chunk = html[start:end]
    out = {}
    for m in re.finditer(r"<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>", chunk, re.S):
        q = " ".join(re.sub(r"<[^>]+>", "", m.group(1)).split())
        a = " ".join(re.sub(r"<[^>]+>", "", m.group(2)).split())
        out[norm(q)] = norm(a)
    return out


def schema_faq(html):
    out = {}
    for block in LD.findall(html):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if data.get("@type") != "FAQPage":
            continue
        for q in data.get("mainEntity", []):
            name = q.get("name", "")
            ans = q.get("acceptedAnswer", {}).get("text", "")
            out[norm(name)] = norm(ans)
    return out


def norm(s):
    s = (s.replace("&rsquo;", "'").replace("&amp;", "&")
          .replace("&mdash;", "-").replace("\u2019", "'"))
    return " ".join(s.split())


FIRM_HOSTS_FILE = Path("data/firm_hosts.txt")
OWN_HOSTS = ("lawsuitinformer.com", "lawsuit.center", "lawsuitintelligencer.com",
             "davidmeldofsky.com", "masstortwire.com")
HOST_RE = re.compile(r'https?://([A-Za-z0-9.-]+)')
FIRM_LIKE = re.compile(r'law|legal|attorney|injury', re.I)


def firm_hosts():
    """(blocked hosts, hosts marked ok) from data/firm_hosts.txt.

    One host per line. A bare host is blocked; "ok <host>" clears a host that
    only reads like a firm's (law360.com). Text after # is a comment.
    """
    blocked, ok = set(), set()
    if FIRM_HOSTS_FILE.exists():
        for line in FIRM_HOSTS_FILE.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip().lower()
            if not line:
                continue
            if line.startswith("ok "):
                ok.add(line[3:].strip())
            else:
                blocked.add(line)
    return blocked, ok


FIRM_BLOCKED, FIRM_OK = firm_hosts()


def on_list(host, hosts):
    return any(host == h or host.endswith("." + h) for h in hosts)


def firm_link_problems(html):
    """(errors, warnings) for links to law firm and legal nonprofit sites."""
    errors, warnings = [], []
    seen = set()
    for host in HOST_RE.findall(html):
        host = host.lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        if host in seen:
            continue
        seen.add(host)
        if on_list(host, OWN_HOSTS) or host.endswith(".gov"):
            continue
        if on_list(host, FIRM_BLOCKED):
            errors.append(f"links a law firm's or legal nonprofit's site ({host}): "
                          f"cite the filing, the court record or a news report")
        elif FIRM_LIKE.search(host) and not on_list(host, FIRM_OK):
            warnings.append(f"{host} reads like a law firm's site: add it to "
                            f"data/firm_hosts.txt, blocked or marked ok")
    return errors, warnings


def base_html(name, ref):
    """The page as it stands on `ref`, or '' when it is not there (a new page,
    where every block is new text)."""
    r = subprocess.run(["git", "show", f"{ref}:{name}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else ""


def new_text_problems(html, old_html, update_page):
    """Findings on the prose blocks this page has and `old_html` does not,
    Sources list left out. Returns (warnings, grade or None, words)."""
    old = {t for _, t in paragraphs(SOURCES_SECTION.sub(" ", old_html))}
    blocks = [(n, t) for n, t in paragraphs(SOURCES_SECTION.sub(" ", html))
              if t not in old]
    if not blocks:
        return [], None, 0
    out = []
    for n, t in blocks:
        if UPDATE_PARAGRAPH_MAX <= n < PARAGRAPH_MAX and not update_page:
            out.append(f"new text: {n}-word block "
                       f"(max {UPDATE_PARAGRAPH_MAX - 1}): {t[:90]}...")
        for s in re.split(r"(?<=[.!?])\s+", t):
            k = len(s.split())
            if k >= NEW_SENTENCE_MAX:
                out.append(f"new text: {k}-word sentence "
                           f"(max {NEW_SENTENCE_MAX - 1}): {s[:90]}...")
            if re.match(r"And\b", s):
                out.append(f"new text: sentence starts with \"And\": {s[:70]}...")
        for pat, hint in COURT_WORDING.items():
            for m in re.finditer(pat, t, re.I):
                ctx = t[max(0, m.start() - 40):m.end() + 30]
                out.append(f"new text: court wording \"{m.group(0)}\"  ->  "
                           f"{hint}: ...{ctx}...")
    words = sum(n for n, _ in blocks)
    grade = None
    if words >= NEW_GRADE_MIN_WORDS:
        try:
            grade = textstat.flesch_kincaid_grade(" ".join(
                t if t[-1] in ".!?" else t + "." for _, t in blocks))
        except LookupError:
            out.append("new text: grade not scored, " + DICT_HELP)
        else:
            if grade > GRADE_MAX:
                out.append(f"new text: reading grade {grade:.1f} is above "
                           f"{GRADE_MAX}")
    return out, grade, words


# page -> (words of new text, its grade or None), filled by check() under --base.
NEW_TEXT_NOTES = {}


def check(path, in_cluster, base=None):
    html = path.read_text(encoding="utf-8")
    name = path.name
    text = visible_text(html)
    errors, warnings = [], []

    for pat in ADJUDICATING:
        for m in re.finditer(pat, text, re.I):
            errors.append(f"tells the reader whether they have a claim: "
                          f"...{text[max(0, m.start()-60):m.end()+60]}...")

    vis, sch = visible_faq(html), schema_faq(html)
    if sch:
        for q, a in sch.items():
            if q not in vis:
                errors.append(f"FAQ schema question is not visible on the page: {q!r}")
            elif vis[q] != a:
                errors.append(f"FAQ answer differs between page and schema: {q!r}")

    prose = NON_LD_SCRIPT.sub(" ", html)
    for m in DOUBLE_STOP.finditer(prose):
        ctx = " ".join(prose[max(0, m.start()-50):m.end()+2].split())
        errors.append(f"doubled punctuation: ...{ctx}")

    update_page = name in UPDATE_PAGES_EXTRA or bool(UPDATE_LIST_RE.search(html))
    for n, t in paragraphs(html):
        if n >= PARAGRAPH_MAX:
            warnings.append(f"{n}-word paragraph: {t[:90]}...")
        elif update_page and n >= UPDATE_PARAGRAPH_MAX:
            warnings.append(f"{n}-word block on an update page "
                            f"(max {UPDATE_PARAGRAPH_MAX - 1}): {t[:90]}...")

    if base is not None:
        found, grade, words = new_text_problems(
            html, base_html(name, base), update_page)
        warnings.extend(found)
        if words:
            NEW_TEXT_NOTES[name] = (words, grade)

    if name not in CTA_EXEMPT:
        warnings.extend(cta_problems(html))

    if name not in BYLINE_EXEMPT:
        warnings.extend(byline_problems(html))

    if name not in SAFETY_EXEMPT:
        warnings.extend(safety_problems(html, name))

    firm_errors, firm_warnings = firm_link_problems(html)
    errors.extend(firm_errors)
    warnings.extend(firm_warnings)

    if not in_cluster:
        # Sitewide tier stops here: adjudicating language, FAQ drift,
        # doubled punctuation, paragraph length and the CTA set only.
        return errors, warnings

    if name in CASE_PAGES:
        grade = grade_level(" ".join(
            s if s[-1] in ".!?" else s + "." for s in sentences(html)))
        if grade > GRADE_MAX:
            errors.append(f"reading grade {grade:.1f} is above {GRADE_MAX} "
                          f"for a case page read by families")

    for pat, hint in BLOCKLIST.items():
        hits = re.findall(pat, text, re.I)
        if hits:
            warnings.append(f"{len(hits)}x {pat.strip(chr(92)+'b')}  ->  {hint}")

    for s in sentences(html):
        n = len(s.split())
        if n >= SENTENCE_MAX:
            warnings.append(f"{n}-word sentence: {s[:90]}...")

    if "..." in html or "\u2026" in html:
        warnings.append("ellipses present (house style: none)")

    t = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    if t and len(norm(t.group(1))) > 60:
        warnings.append(f"title {len(norm(t.group(1)))} chars (max 60)")
    d = re.search(r'name="description"\s*\n?\s*content="([^"]+)"', html)
    if d and not (110 <= len(d.group(1)) <= 160):
        warnings.append(f"meta description {len(d.group(1))} chars (want 110-160)")

    return errors, warnings


def main():
    strict = "--strict" in sys.argv
    root = Path(".")
    only = None
    if "--page" in sys.argv:
        only = sys.argv[sys.argv.index("--page") + 1]
    base = None
    if "--base" in sys.argv:
        base = sys.argv[sys.argv.index("--base") + 1]
        ok = subprocess.run(["git", "rev-parse", "--verify", "--quiet",
                             base + "^{commit}"], capture_output=True)
        if ok.returncode != 0:
            print(f"--base {base}: git cannot find that commit here; "
                  f"nothing checked")
            return 2

    if only:
        targets = [root / only] if (root / only).exists() else []
    else:
        targets = sorted(root.glob("*.html"))
    if not targets:
        print("no pages found; run from the repo root")
        return 1

    cluster = set(PAGES)
    n_err = n_warn = 0
    n_cluster = sum(1 for p in targets if p.name in cluster)
    print(f"Consumer readability check - {len(targets)} pages scanned "
          f"({n_cluster} in the AI cluster, held to grade max {GRADE_MAX} "
          f"and sentence max {SENTENCE_MAX}; every page checked for "
          f"reader-adjudicating language, FAQ drift, doubled punctuation, "
          f"paragraphs of "
          f"{PARAGRAPH_MAX}+ words, the CTA set, the byline, links to "
          f"law firm sites and the safety lines)\n")
    if base is not None:
        print(f"New text read against {base}: sentences of {NEW_SENTENCE_MAX}+ "
              f"words, blocks of {UPDATE_PARAGRAPH_MAX}+ words, court wording, "
              f"sentences starting with \"And\", and its reading grade. "
              f"Sources lists left out.\n")
    for path in targets:
        errors, warnings = check(path, path.name in cluster, base)
        note = NEW_TEXT_NOTES.get(path.name)
        if not errors and not warnings and not note:
            continue
        print(path.name)
        if note:
            words, grade = note
            print(f"    new text: {words} words"
                  + (f", grade {grade:.1f}" if grade is not None
                     else f", too short to grade (under {NEW_GRADE_MIN_WORDS})"))
        for e in errors:
            n_err += 1
            print(f"    ERROR  {e}")
        for w in warnings:
            n_warn += 1
            print(f"    warn   {w}")
        print()

    print(f"{n_err} errors, {n_warn} warnings across {len(targets)} pages.")
    if strict and n_err:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
