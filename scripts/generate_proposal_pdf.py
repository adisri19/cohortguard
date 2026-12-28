"""Generate the exact 1-page CohortGuard_Solution_Proposal.pdf in IEEE two-column monochrome format."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    FrameBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

REPO_URL = "https://github.com/adisri19/cohortguard"
DEMO_URL = "https://cohortguard.vercel.app"
VIDEO_URL = "https://drive.google.com/file/d/1_o3ThIB6oZMQjhO1wOncu53s4IOCx2Oi/view?usp=sharing"


def build_proposal(out_path: Path) -> None:
    doc = BaseDocTemplate(str(out_path), pagesize=LETTER)
    margin = 0.55 * inch
    col_gap = 0.22 * inch
    usable_w = LETTER[0] - 2 * margin
    col_w = (usable_w - col_gap) / 2
    usable_h = LETTER[1] - 2 * margin

    header_h = 1.45 * inch
    body_h = usable_h - header_h - 0.08 * inch
    frames = [
        Frame(margin, margin + body_h + 0.08 * inch, usable_w, header_h, id="head", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
        Frame(margin, margin, col_w, body_h, id="c1", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
        Frame(margin + col_w + col_gap, margin, col_w, body_h, id="c2", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
    ]
    doc.addPageTemplates([PageTemplate(id="IEEE1Page", frames=frames)])

    t_st = ParagraphStyle("T", fontName="Times-Bold", fontSize=12.5, leading=14.5, alignment=1, textColor=colors.black, spaceAfter=3)
    a_st = ParagraphStyle("A", fontName="Times-Roman", fontSize=8.3, leading=10.5, alignment=1, textColor=colors.black, spaceAfter=4)
    abs_st = ParagraphStyle("Abs", fontName="Times-Roman", fontSize=8.0, leading=9.8, textColor=colors.black, spaceAfter=3, alignment=4)
    h_st = ParagraphStyle("H", fontName="Times-Bold", fontSize=9.6, leading=12, textColor=colors.black, spaceBefore=6, spaceAfter=2.5, keepWithNext=True)
    b_st = ParagraphStyle("B", fontName="Times-Roman", fontSize=9.1, leading=11.4, textColor=colors.black, spaceAfter=4.5, alignment=4)
    cap_st = ParagraphStyle("Cap", fontName="Times-Bold", fontSize=8.0, leading=9.8, textColor=colors.black, spaceBefore=4, spaceAfter=2.5, alignment=1)

    links_html = (
        f'Repo: <a href="{REPO_URL}"><u>{REPO_URL}</u></a> | '
        f'Live: <a href="{DEMO_URL}"><u>{DEMO_URL}</u></a> | '
        f'Video: <a href="{VIDEO_URL}"><u>Demo Video (Drive)</u></a>'
    )

    tbl = Table(
        [
            ["Gate / Table", "Observed Verified Result"],
            ["patients / cond", "3,539 / 35,874 accepted (100% conserved)"],
            ["medications.csv", "371,046 acc · 70 STOP<START · 94 dups"],
            ["observations.csv", "1,464,488 acc · 14,650 WRONG_UNIT · 1,271 dups"],
            ["Research / Oracle", "66 pts (local) · 22 pts (public demo)"],
            ["Tests / Lint", "38 passed (pytest) · 0 errors (ruff)"],
        ],
        colWidths=[1.15 * inch, 2.35 * inch],
    )
    tbl.setStyle(
        TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )

    story = [
        Paragraph("CohortGuard: A Privacy-Preserving Clinical Data Platform for Reproducible Cohort Analysis", t_st),
        Paragraph(f"Aditya Srivastava — Indian Institute of Information Technology, Nagpur (Dumroo.ai Hackathon 2026)<br/>{links_html}", a_st),
        Paragraph(
            "<b>Abstract—</b>CohortGuard ingests four synthetic clinical CSV extracts (1,891,032 source rows), normalizes "
            "dates, generic medications, and laboratory units into an atomic DuckDB 2.0.1 store, records every dropped row "
            "in a redacted JSONL ledger with 100% row conservation, pseudonymizes identifiers via domain-separated "
            "HMAC-SHA256, and serves an aggregate-only FastAPI interface enforcing minimum cohort suppression (&lt;10).",
            abs_st,
        ),
        FrameBreak(),
        Paragraph("I. SYSTEM ARCHITECTURE &amp; DESIGN", h_st),
        Paragraph(
            "CohortGuard is a local-first modular monolith in Python 3.12, DuckDB 2.0.1, FastAPI 0.169, and offline "
            "HTML/CSS/JS. Four trust boundaries isolate raw CSVs, ephemeral 0700 staging, atomic candidate DuckDB "
            "publication (<i>os.replace</i> after FK and conservation checks), and a read-only API enforcing Pydantic "
            "<i>extra='forbid'</i>, CSP (<i>default-src 'self'</i>), 16 KB POST caps, and 120 req/min rate limiting.",
            b_st,
        ),
        Paragraph("II. DATA CORRECTNESS &amp; NORMALIZATION", h_st),
        Paragraph(
            "<b>Dates &amp; Age:</b> Strict ISO parser rejects impossible dates (<i>2019-02-29</i>, <i>T25:00:00Z</i>) and "
            "preserves <i>as-written</i> calendar dates without UTC conversion; <i>STOP &lt; START</i> rejects (70 med rows). "
            "Exact age at earliest valid metformin <i>START</i> clamps Feb 29 to Feb 28 in non-leap years. "
            "<b>Drugs &amp; Labs:</b> Whole-word <i>\\bmetformin\\b</i> matching rejects substrings (<i>metforminx</i>). "
            "Numeric LOINC <i>4548-4</i> requires unit <i>%</i> and exact <i>Decimal &gt; 5.7</i>; incompatible units reject "
            "as <i>WRONG_UNIT</i> (14,650 obs rows). Conflicting birthdates quarantine; exact duplicates hash via 16B blake2b.",
            b_st,
        ),
        Paragraph("III. PRIVACY &amp; DIFFERENCING ANALYSIS", h_st),
        Paragraph(
            "Direct identifiers (names, SSNs, addresses, raw IDs) drop before DB load; patient IDs map via "
            "<i>HMAC-SHA256(key, 'patient\\0' + id)[:32]</i> (local 0600 key). Every count endpoint enforces "
            "<i>|E| &ge; 10</i> (HTTP 403 <i>COHORT_TOO_SMALL</i> below 10 without echoing small counts). Non-metformin "
            "drug filters use exact token matching (<i>list_contains(string_split(...))</i>). Static thresholding does "
            "not block sequential differencing (e.g., A=11 minus B=10 reveals 1 person); production requires "
            "authenticated query history, overlap auditing, and differential privacy.",
            b_st,
        ),
        Paragraph("IV. VERIFIED EVIDENCE &amp; ORIGINALITY", h_st),
        Paragraph(
            "<b>Originality:</b> Research Proof Card (<i>proof_card.json</i> + <i>/api/proof-card</i>) and 5-scenario "
            "Bad-Input Lab. <b>Public Demo:</b> 35-patient synthetic fixture at <i>cohortguard.vercel.app</i> (22 eligible, "
            "0 organizer data). <b>Local Run:</b> 12.18 s on 1,891,032 rows; SQL (18.62 ms) and Python oracle (38.84 ms) "
            "match on <b>66 distinct patients</b>.",
            b_st,
        ),
        Paragraph("TABLE I. VERIFIED METRICS &amp; CONSERVATION", cap_st),
        tbl,
        Spacer(1, 3),
        Paragraph("V. LIMITATIONS, OMISSIONS &amp; AI LOG", h_st),
        Paragraph(
            "<b>Omissions:</b> Single-user prototype (not HIPAA/GDPR certified). Optional <i>date shifting</i> omitted so "
            "constant day shifts cannot perturb 18th-birthday boundaries. <b>AI Usage (Antigravity / Gemini Hydrogen "
            "Medium):</b> Used for scaffolding code, SQL, tests, and UI. Defects caught and fixed locally: DuckDB "
            "0-row <i>read_csv</i> errors, <i>DrugFilter</i> <i>LIKE</i> over-matching, and inline <i>style</i> CSP blocks.",
            b_st,
        ),
    ]
    doc.build(story)


if __name__ == "__main__":
    build_proposal(Path(__file__).resolve().parent.parent / "CohortGuard_Solution_Proposal.pdf")
