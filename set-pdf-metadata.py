#!/usr/bin/env python3
"""
Normalize document metadata on the court filings in /case-filings.

Search engines use a PDF's embedded /Title as the result title. Filings
arrive from PACER, from other firms, and out of word processors carrying
whatever the drafter left behind: "Microsoft Word - Complaint (FINAL)(to
be filed)", another firm's branding, a keyword-stuffed /Keywords field,
or nothing at all.

This sets /Title, strips /Author, /Subject, /Keywords and /Creator, and
removes any XMP metadata stream so the DocInfo title is the one search
engines see. Page content is never touched. The filing itself is
unchanged, and the page count is asserted before and after as a guard.

pikepdf (qpdf) rather than pypdf, because pypdf re-serializes object
streams and inflates several of these files by 50 to 70 percent.

Dispatch from .github/workflows/pdf-metadata.yml. Idempotent: files that
already carry the target metadata are skipped, so a second run commits
nothing.
"""
import os
import sys

import pikepdf

ROOT = os.path.dirname(os.path.abspath(__file__))
FILINGS = os.path.join(ROOT, "case-filings")

# filename -> /Title. Add a line here whenever a filing is added.
TITLES = {
    "afff-mdl-2873-case-management-order-39.pdf":
        "AFFF MDL 2873 Case Management Order No. 39 (3M Settlement Identification Order)",
    "afff-mdl-2873-case-management-order-40.pdf":
        "AFFF MDL 2873 Case Management Order No. 40 (Claims Against 3M)",
    "bard-hernia-mesh-mdl-2846-case-management-order-55.pdf":
        "Bard Hernia Mesh MDL 2846 Case Management Order No. 55",
    "angelilli-v-activision-blizzard-complaint.pdf":
        "Angelilli v. Activision Blizzard Complaint",
    "antonetti-v-activision-blizzard-complaint.pdf":
        "Antonetti v. Activision Blizzard Complaint",
    "arizona-v-loreal-hair-relaxer-complaint.pdf":
        "Arizona v. L'Oréal Hair Relaxer Complaint",
    "arizona-v-openai-complaint.pdf":
        "Arizona v. OpenAI Complaint",
    "arkansas-v-openai-complaint.pdf":
        "Arkansas v. OpenAI Complaint",
    "baggaley-v-roblox-complaint.pdf":
        "Baggaley v. Roblox Complaint",
    "british-columbia-v-altman-complaint.pdf":
        "British Columbia v. Altman Complaint",
    "california-v-openai-complaint.pdf":
        "California v. OpenAI Complaint (Hugging Face Hack)",
    "carrier-v-openai-complaint.pdf":
        "Carrier v. OpenAI Complaint",
    "dean-v-google-complaint.pdf":
        "Dean v. Google Complaint",
    "dunn-v-activision-blizzard-complaint.pdf":
        "Dunn v. Activision Blizzard Complaint",
    "doe-v-openai-foundation-complaint.pdf":
        "Doe v. OpenAI Foundation Class Action Complaint",
    "emma-doe-v-google-complaint.pdf":
        "Emma Doe v. Google Complaint",
    "ftc-v-roblox-complaint.pdf":
        "FTC v. Roblox Complaint",
    "florida-ag-v-openai-complaint.pdf":
        "Florida v. OpenAI Complaint",
    "four-states-v-ai-companies-complaint.pdf":
        "Four States v. OpenAI, Meta, Anthropic, Google and SpaceX High-Risk AI Complaint",
    "hoge-v-monsanto-summary-judgment-order.pdf":
        "Hoge v. Monsanto Summary Judgment Order (D. Idaho, Oct. 1, 2026)",
    "idaho-v-openai-complaint.pdf":
        "Idaho v. OpenAI Complaint",
    "iowa-v-openai-complaint.pdf":
        "Iowa v. OpenAI Petition",
    "johnson-v-activision-blizzard-complaint.pdf":
        "Johnson v. Activision Blizzard Complaint",
    "idaho-v-tiktok-complaint.pdf":
        "Idaho v. TikTok Complaint",
    "joshi-v-openai-complaint.pdf":
        "Joshi v. OpenAI Foundation Complaint",
    "joshi-v-openai-plaintiffs-joint-response.pdf":
        "Joshi v. OpenAI Foundation Plaintiffs' Joint Response to Motion to Dismiss (FSU Shooting Cases)",
    "kansas-v-openai-complaint.pdf":
        "Kansas v. OpenAI Petition",
    "lacey-v-openai-complaint.pdf":
        "Lacey v. OpenAI Complaint",
    "lasst-v-openai-complaint.pdf":
        "LASST v. OpenAI Group PBC Complaint",
    "mdl-3109-order-denying-transfer.pdf":
        "In re Video Game Addiction MDL No. 3109 Order Denying Transfer",
    "michigan-v-tiktok-complaint.pdf":
        "Michigan v. TikTok Complaint",
    "missouri-v-tiktok-complaint.pdf":
        "Missouri v. TikTok Complaint",
    "montana-v-openai-complaint.pdf":
        "Montana v. OpenAI Complaint",
    "nebraska-v-openai-complaint.pdf":
        "Nebraska v. OpenAI Complaint",
    "new-mexico-v-musk-grok-complaint.pdf":
        "New Mexico v. Musk Grok Complaint",
    "new-york-v-3m-pfas-complaint.pdf":
        "New York v. 3M PFAS Complaint",
    "oregon-v-openai-complaint.pdf":
        "Oregon v. OpenAI Complaint",
    "oregon-v-spacex-grok-complaint.pdf":
        "Oregon v. SpaceX Grok Complaint",
    "parish-v-openai-complaint.pdf":
        "Parish v. OpenAI Complaint",
    "prairie-island-v-3m-pfas-complaint.pdf":
        "Prairie Island Indian Community v. 3M PFAS Complaint",
    "utah-v-3m-pfas-complaint.pdf":
        "Utah v. 3M PFAS Complaint",
    "ingram-v-olympus-complaint.pdf":
        "Ingram v. Olympus Complaint",
    "passero-v-olympus-complaint.pdf":
        "Passero v. Olympus Complaint",
    "robinson-v-olympus-complaint.pdf":
        "Robinson v. Olympus Complaint",
    "thompson-v-olympus-complaint.pdf":
        "Thompson v. Olympus Complaint",
    "raine-v-openai-complaint.pdf":
        "Raine v. OpenAI Complaint",
    "raine-v-openai-first-amended-complaint.pdf":
        "Raine v. OpenAI First Amended Complaint",
    "rutledge-v-walgreen-rehearing-petition.pdf":
        "Rutledge v. Walgreen Petition for Rehearing and Rehearing En Banc",
    "shamblin-v-openai-complaint.pdf":
        "Shamblin v. OpenAI Amended Complaint",
    "airtag-doe-11-v-apple-complaint.pdf":
        "Jane A.C. Doe-11 v. Apple AirTag Complaint (MDL 3199)",
    "social-media-mdl-3047-school-trial-order-2026-12-21.pdf":
        "Social Media MDL 3047 Order, December 21, 2026",
    "suboxone-mdl-3092-schedule-a-complaint.pdf":
        "In re Suboxone Film MDL 3092 Schedule A Complaint",
    "texas-v-openai-complaint.pdf":
        "Texas v. OpenAI Original Petition",
    "turner-scott-v-openai-complaint.pdf":
        "Turner-Scott v. OpenAI Complaint",
    "virginia-v-spacex-grok-complaint.pdf":
        "Virginia v. SpaceX Grok Complaint",
    "vm-v-google-complaint.pdf":
        "V.M. v. Google Complaint",
    "wan-v-openai-complaint.pdf":
        "Wan v. OpenAI Complaint",
    "west-virginia-v-openai-complaint.pdf":
        "West Virginia v. OpenAI Complaint",
    "webb-v-xai-grok-complaint.pdf":
        "Crum v. xAI Complaint (Webb Grok Wrongful Death)",
    "west-virginia-v-snap-complaint.pdf":
        "West Virginia v. Snap Complaint",
    "witkowski-v-openai-complaint.pdf":
        "Witkowski v. OpenAI Complaint",
    "zoroya-v-988-lifeline-complaint.pdf":
        "Zoroya v. 988 Suicide and Crisis Lifeline Complaint",
}

# Wiped on every filing. Third-party drafter names and inherited SEO
# keyword stuffing serve no purpose on a document we host but did not write.
CLEARED = ("/Author", "/Subject", "/Keywords", "/Creator")


def state(path: str):
    """Return (title, leftovers, has_xmp, pages) for a filing."""
    with pikepdf.open(path) as pdf:
        title = str(pdf.docinfo.get("/Title", ""))
        leftovers = [k for k in CLEARED if k in pdf.docinfo]
        has_xmp = "/Metadata" in pdf.Root
        return title, leftovers, has_xmp, len(pdf.pages)


def rewrite(path: str, title: str) -> tuple:
    before_size = os.path.getsize(path)
    _, _, _, before_pages = state(path)

    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        if "/Metadata" in pdf.Root:
            del pdf.Root["/Metadata"]
        for key in CLEARED:
            if key in pdf.docinfo:
                del pdf.docinfo[key]
        pdf.docinfo["/Title"] = title
        pdf.save(path, object_stream_mode=pikepdf.ObjectStreamMode.preserve)

    _, _, _, after_pages = state(path)
    if after_pages != before_pages:
        raise SystemExit(
            f"ABORT {os.path.basename(path)}: page count changed "
            f"{before_pages} -> {after_pages}"
        )
    return before_size, os.path.getsize(path), after_pages


def main() -> int:
    dry_run = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")

    if not os.path.isdir(FILINGS):
        print(f"No case-filings directory at {FILINGS}")
        return 1

    on_disk = {f for f in os.listdir(FILINGS) if f.lower().endswith(".pdf")}
    changed = 0

    for name in sorted(TITLES):
        if name not in on_disk:
            print(f"GONE  {name} (mapped but not on disk)")
            continue

        path = os.path.join(FILINGS, name)
        want = TITLES[name]
        try:
            title, leftovers, has_xmp, pages = state(path)
        except Exception as exc:
            print(f"ERROR {name}: {exc}")
            return 1

        if title == want and not leftovers and not has_xmp:
            print(f"ok    {name}")
            continue

        changed += 1
        if dry_run:
            was = title or "(no title)"
            extra = ", ".join(list(leftovers) + (["XMP"] if has_xmp else []))
            print(f"WOULD {name}")
            print(f"        was: {was}")
            print(f"        now: {want}")
            if extra:
                print(f"        clear: {extra}")
            continue

        b, a, pages = rewrite(path, want)
        print(f"WROTE {name} -> {want}  ({b:,} -> {a:,} bytes, {pages} pages)")

    for name in sorted(on_disk - set(TITLES)):
        print(f"SKIP  {name} (no title mapped, add it to TITLES)")

    verb = "would change" if dry_run else "changed"
    print(f"\n{verb} {changed} of {len(on_disk)} filings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
