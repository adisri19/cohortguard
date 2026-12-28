"""Generate a 2-3 page IEEE-inspired monochrome two-column research paper in DOCX and PDF."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    FrameBreak,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus import Image as RLImage

TITLE = "CohortGuard: A Privacy-Preserving Clinical Data Platform for Reproducible Cohort Analysis"
AUTHOR_LINE = "Aditya Srivastava — Indian Institute of Information Technology, Nagpur (Dumroo.ai Hackathon 2026)"
REPO_URL = "https://github.com/adisri19/cohortguard"
DEMO_URL = "https://cohortguard.vercel.app"
VIDEO_URL = "https://drive.google.com/file/d/1_o3ThIB6oZMQjhO1wOncu53s4IOCx2Oi/view?usp=sharing"
LINKS_HTML = (
    f'Repository: <a href="{REPO_URL}"><u>{REPO_URL}</u></a> | '
    f'Live Demo: <a href="{DEMO_URL}"><u>{DEMO_URL}</u></a> | '
    f'Demo Video: <a href="{VIDEO_URL}"><u>Google Drive Recording</u></a>'
)
ABSTRACT = (
    "Abstract—Clinical data pipelines ingesting multi-file electronic health record extracts must reconcile "
    "heterogeneous timestamps, mixed measurement units, unstandardized drug descriptions, duplicate records, "
    "and direct patient identifiers without leaking sensitive attributes. CohortGuard is a local-first clinical "
    "normalization and aggregate query platform built with Python 3.12, DuckDB 2.0.1, and FastAPI 0.169. Every "
    "source logical record receives an exclusive outcome (ACCEPTED, REJECTED, or REMOVED_DUPLICATE) in a "
    "redacted JSONL ledger, direct identifiers are dropped or replaced with domain-separated HMAC-SHA256 tokens, "
    "and every aggregate endpoint suppresses cohorts smaller than 10 distinct patients (HTTP 403). On the "
    "1,891,032-row organizer dataset, end-to-end ingestion and verification completed in 12.18 s with 100% "
    "row conservation, and parameterized DuckDB SQL (18.62 ms) achieved exact set equality with an independent "
    "pure-Python oracle (38.84 ms) at 66 distinct patients. A 35-patient synthetic demonstration mode is "
    "publicly deployed at https://cohortguard.vercel.app with 38/38 passing automated tests."
)
INDEX_TERMS = (
    "Index Terms—Clinical data normalization, DuckDB, HMAC-SHA256 pseudonymization, minimum cohort suppression, "
    "row conservation, independent oracle verification."
)

BODY_SECTIONS: list[tuple[str, list[str]]] = [
    (
        "I. INTRODUCTION",
        [
            "Healthcare cohort discovery requires joining longitudinal patient demographics, diagnoses, prescriptions, "
            "and laboratory observations while preserving strict data-lineage accounting and privacy guarantees. "
            "CohortGuard addresses Problem 3 of the Dumroo.ai Hackathon 2026 by transforming four raw CSV extracts "
            "(patients.csv, conditions.csv, medications.csv, and observations.csv) into a curated analytical store "
            "and answering the target research question: counting distinct patients aged 18 or over at their earliest "
            "metformin prescription, diagnosed with Type 2 Diabetes (SNOMED CT 44054006) on any date, and having at "
            "least one HbA1c measurement (LOINC 4548-4) strictly above 5.7% on a strictly later calendar day.",
            "The system accepts any directory matching the four-file schema via --data-dir without hardcoded patient "
            "identifiers, magic constants, or dataset-specific shortcuts.",
        ],
    ),
    (
        "II. SYSTEM ARCHITECTURE AND TRUST BOUNDARIES",
        [
            "CohortGuard separates execution across four trust boundaries: (1) read-only raw CSVs; (2) an ephemeral "
            "0700 staging directory for streaming normalization and HMAC-SHA256 pseudonymization; (3) an atomic "
            "candidate DuckDB 2.0.1 store validated for foreign-key integrity, schema version, and row conservation "
            "before os.replace publication into curated.duckdb; and (4) a read-only FastAPI boundary enforcing "
            "Pydantic extra='forbid' validation, Content-Security-Policy (default-src 'self'), 16 KB POST limits, "
            "sliding-window rate limiting (120 req/min/IP), and minimum cohort suppression.",
            "DuckDB was chosen for vectorized columnar scans over 1.48M observations, native DECIMAL(18,6) "
            "precision, and single-file atomic replacement without external database daemons.",
        ],
    ),
    (
        "III. INGESTION, NORMALIZATION, AND CONSERVATION",
        [
            "CSV records are streamed with UTF-8 BOM support (utf-8-sig), CRLF normalization, and RFC-4180 quoted "
            "newline handling. Each logical row receives one exclusive outcome, enforcing the conservation law: "
            "source_logical_rows = accepted_rows + rejected_rows + removed_duplicate_rows.",
            "Calendar dates are parsed by a strict ISO validator rejecting impossible dates (e.g., 2019-02-29, "
            "2020-04-30T25:00:00Z) and extracting the as-written YYYY-MM-DD calendar date without UTC conversion. "
            "Interval checks reject STOP < START (70 rows in medications.csv). Conflicting patient birthdates are "
            "quarantined (CONFLICTING_PATIENT_RECORD), causing dependent events to reject as ORPHAN_PATIENT. Exact "
            "semantic duplicates are detected via 16-byte blake2b digests.",
            "Medication normalization strips strength, salt, and dosage-form tokens to produce sorted canonical "
            "ingredients, matching metformin only on whole-word boundaries (\\bmetformin\\b, rejecting metforminx). "
            "Lab normalization enforces one canonical unit per numeric LOINC code (4548-4 pinned to %), rejecting "
            "incompatible units as WRONG_UNIT (14,650 rows in observations.csv) and non-finite numbers (NaN/Inf).",
        ],
    ),
    (
        "IV. MATHEMATICAL RESEARCH FORMULATION",
        [
            "Let P be accepted patients with birth date b(p), C be conditions, M be medications, and O be "
            "observations. For each patient p, let t_0(p) = min{start_date(m) : m in M(p), is_metformin(m) = true}. "
            "Exact 18th-birthday eligibility requires t_0(p) >= A_18(b(p)), where A_18 clamps Feb 29 to Feb 28 in "
            "non-leap years. Eligible cohort E consists of distinct p satisfying: (1) t_0(p) exists and t_0(p) >= "
            "A_18(b(p)); (2) exists c in C(p) with code(c) = '44054006'; and (3) exists o in O(p) with code(o) = "
            "'4548-4', obs_type = 'numeric', unit = '%', value(o) > 5.7 (exact Decimal), and observed_date(o) > t_0(p).",
            "To eliminate single-implementation bias, E is computed independently by parameterized DuckDB SQL "
            "(sql/research.sql) and a pure-Python oracle (cohortguard/oracle.py), asserting |E_sql XOR E_py| = 0.",
        ],
    ),
    (
        "V. PRIVACY ARCHITECTURE AND THREAT MITIGATIONS",
        [
            "Direct identifiers (FIRST, LAST, MAIDEN, SSN, DRIVERS, PASSPORT, ADDRESS, ZIP, LAT, LON, ENCOUNTER, "
            "PAYER) are dropped before database loading. Patient IDs are replaced via domain-separated "
            "HMAC-SHA256(key, 'patient\\0' + raw_id)[:32] using a local 0600 256-bit key. The rejection ledger stores "
            "only row indices and reason enums. Every count endpoint enforces |E| >= 10, returning HTTP 403 "
            "COHORT_TOO_SMALL otherwise without echoing small counts or raw inputs. Non-metformin drug filters use "
            "exact token matching (list_contains(string_split(generic_name, ' + '), ?)) instead of SQL LIKE.",
            "Differencing Threat: A static threshold of 10 does not prevent sequential differencing (e.g., Cohort A = 11 "
            "minus Subset B = 10 reveals 1 individual). Production multi-user deployment would require authenticated "
            "query histories, canonical overlap auditing, and formal differential privacy.",
        ],
    ),
    (
        "VI. EXPERIMENTAL RESULTS AND PUBLIC DEPLOYMENT",
        [
            "Tables I and II summarize observed results on the local 1,891,032-row official dataset (macOS arm64, "
            "Python 3.12.13, DuckDB 2.0.1) versus the public 35-patient synthetic demonstration deployed at "
            "https://cohortguard.vercel.app (zero organizer data uploaded). All 38 pytest tests and ruff lint checks "
            "pass, and the Research Proof Card (proof_card.json) binds conservation, oracle equality, and rules.",
        ],
    ),
    (
        "VII. LIMITATIONS, OMISSIONS, AND AI DISCLOSURE",
        [
            "CohortGuard is a single-user prototype, not HIPAA/GDPR certified software. Optional date shifting was "
            "omitted so constant day offsets cannot perturb 18th-birthday boundaries. AI assistance (Antigravity / "
            "Gemini Hydrogen Medium) scaffolded modules, SQL, tests, and UI; defects caught and fixed locally "
            "included DuckDB empty-table read_csv errors, DrugFilter LIKE wildcard over-matching, and CSP inline "
            "style blocks. All outputs and tests were executed and verified directly.",
        ],
    ),
    (
        "REFERENCES",
        [
            "[1] MITRE Corporation, 'Coherent Data Set (Synthea),' Registry of Open Data on AWS, CC BY 4.0.",
            "[2] SNOMED International, 'SNOMED CT 44054006: Diabetes mellitus type 2'; Regenstrief Institute, 'LOINC 4548-4: Hemoglobin A1c.'",
            "[3] H. Krawczyk, M. Bellare, and R. Canetti, 'HMAC: Keyed-Hashing for Message Authentication,' RFC 2104, 1997.",
            "[4] M. Raasveldt and H. Muhleisen, 'DuckDB: an Embeddable Analytical Database,' ACM SIGMOD, 2019.",
        ],
    ),
]


def _add_hyperlink(paragraph, url: str, text: str) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "19")
    rPr.extend([rFonts, u, sz])
    new_run.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _set_two_columns(section) -> None:
    sectPr = section._sectPr
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), "2")
    cols.set(qn("w:space"), "360")
    sectPr.append(cols)


def build_docx(path: Path) -> None:
    doc = Document()
    sec0 = doc.sections[0]
    for s in (sec0,):
        s.top_margin = Inches(0.75)
        s.bottom_margin = Inches(0.75)
        s.left_margin = Inches(0.75)
        s.right_margin = Inches(0.75)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor(0, 0, 0)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_title.add_run(TITLE)
    rt.bold = True
    rt.font.name = "Times New Roman"
    rt.font.size = Pt(14)

    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ra = p_auth.add_run(f"{AUTHOR_LINE}\n")
    ra.font.name = "Times New Roman"
    ra.font.size = Pt(9.5)
    for label, url in (("Repository: ", REPO_URL), (" | Live Demo: ", DEMO_URL), (" | Video: ", VIDEO_URL)):
        rl = p_auth.add_run(label)
        rl.font.name = "Times New Roman"
        rl.font.size = Pt(9.5)
        _add_hyperlink(p_auth, url, url if label != " | Video: " else "Demo Video (Google Drive)")

    p_abs = doc.add_paragraph(ABSTRACT)
    p_abs.paragraph_format.space_after = Pt(3)
    p_idx = doc.add_paragraph(INDEX_TERMS)
    p_idx.paragraph_format.space_after = Pt(6)

    sec1 = doc.add_section(WD_SECTION.CONTINUOUS)
    sec1.top_margin = Inches(0.75)
    sec1.bottom_margin = Inches(0.75)
    sec1.left_margin = Inches(0.75)
    sec1.right_margin = Inches(0.75)
    _set_two_columns(sec1)

    for heading, paras in BODY_SECTIONS:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(6)
        h.paragraph_format.space_after = Pt(2)
        rh = h.add_run(heading)
        rh.bold = True
        rh.font.name = "Times New Roman"
        rh.font.size = Pt(10)
        for text in paras:
            p = doc.add_paragraph(text)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.08

    snap = Path(__file__).resolve().parent.parent / "docs" / "assets" / "production_live.png"
    if snap.exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(str(snap), width=Inches(3.1))
        p_cap = doc.add_paragraph("Fig. 1. Live CohortGuard deployment in Synthetic Demo Mode (https://cohortguard.vercel.app).")
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.save(str(path))


def build_pdf(path: Path) -> None:
    doc = BaseDocTemplate(str(path), pagesize=LETTER)
    margin = 0.65 * inch
    col_gap = 0.25 * inch
    usable_w = LETTER[0] - 2 * margin
    col_w = (usable_w - col_gap) / 2
    usable_h = LETTER[1] - 2 * margin

    # Page 1: top 1-col header frame (2.55 in) + two bottom columns
    header_h = 2.55 * inch
    body1_h = usable_h - header_h - 0.1 * inch
    p1_frames = [
        Frame(margin, margin + body1_h + 0.1 * inch, usable_w, header_h, id="p1_head", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
        Frame(margin, margin, col_w, body1_h, id="p1_c1", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
        Frame(margin + col_w + col_gap, margin, col_w, body1_h, id="p1_c2", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
    ]
    # Subsequent pages: full-height two columns
    pn_frames = [
        Frame(margin, margin, col_w, usable_h, id="pn_c1", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
        Frame(margin + col_w + col_gap, margin, col_w, usable_h, id="pn_c2", topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0),
    ]
    doc.addPageTemplates([
        PageTemplate(id="FirstPage", frames=p1_frames),
        PageTemplate(id="LaterPages", frames=pn_frames),
    ])

    t_st = ParagraphStyle("T", fontName="Times-Bold", fontSize=13.5, leading=16, alignment=1, textColor=colors.black, spaceAfter=4)
    a_st = ParagraphStyle("A", fontName="Times-Roman", fontSize=9, leading=11.5, alignment=1, textColor=colors.black, spaceAfter=6)
    abs_st = ParagraphStyle("Abs", fontName="Times-Roman", fontSize=8.5, leading=10.8, textColor=colors.black, spaceAfter=4)
    h_st = ParagraphStyle("H", fontName="Times-Bold", fontSize=9.5, leading=12, textColor=colors.black, spaceBefore=6, spaceAfter=2, keepWithNext=True)
    b_st = ParagraphStyle("B", fontName="Times-Roman", fontSize=8.8, leading=11.0, textColor=colors.black, spaceAfter=4, alignment=4)
    cap_st = ParagraphStyle("Cap", fontName="Times-Bold", fontSize=8.2, leading=10, textColor=colors.black, spaceBefore=4, spaceAfter=2, alignment=1)

    story = [
        NextPageTemplate("LaterPages"),
        Paragraph(TITLE, t_st),
        Paragraph(f"{AUTHOR_LINE}<br/>{LINKS_HTML}", a_st),
        Paragraph(ABSTRACT, abs_st),
        Paragraph(INDEX_TERMS, abs_st),
        FrameBreak(),
    ]

    for heading, paras in BODY_SECTIONS:
        story.append(Paragraph(heading, h_st))
        for p_text in paras:
            safe = p_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(safe, b_st))
        if heading.startswith("VI."):
            story.append(Paragraph("TABLE I. LOCAL FULL-DATASET ROW CONSERVATION (1,891,032 ROWS)", cap_st))
            t1 = Table(
                [
                    ["File", "Source", "Accepted", "Rej.", "Dups", "OK"],
                    ["patients.csv", "3,539", "3,539", "0", "0", "Yes"],
                    ["conditions.csv", "35,874", "35,874", "0", "0", "Yes"],
                    ["medications.csv", "371,210", "371,046", "70", "94", "Yes"],
                    ["observations.csv", "1,480,409", "1,464,488", "14,650", "1,271", "Yes"],
                ],
                colWidths=[0.95 * inch, 0.58 * inch, 0.60 * inch, 0.42 * inch, 0.40 * inch, 0.35 * inch],
            )
            t1.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.2),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(t1)
            story.append(Spacer(1, 4))
            story.append(Paragraph("TABLE II. VERIFIED BENCHMARKS (LOCAL VS. PUBLIC DEMO)", cap_st))
            t2 = Table(
                [
                    ["Benchmark / Gate", "Observed Result"],
                    ["Local Pipeline (1.89M)", "12.18 s · 66 distinct patients"],
                    ["SQL vs. Python Oracle", "18.62 ms / 38.84 ms (exact match)"],
                    ["Public Vercel Demo", "22 synthetic pts · HTTP 200 / 403"],
                    ["Automated Suite", "38 passed (0.80 s) · ruff 0 errors"],
                ],
                colWidths=[1.35 * inch, 1.95 * inch],
            )
            t2.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.2),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(t2)
            snap = Path(__file__).resolve().parent.parent / "docs" / "assets" / "production_live.png"
            if snap.exists():
                story.append(Spacer(1, 4))
                story.append(RLImage(str(snap), width=3.15 * inch, height=3.15 * inch))
                story.append(Paragraph("Fig. 1. Live deployment at https://cohortguard.vercel.app (Synthetic Demo Mode).", cap_st))

    doc.build(story)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build_docx(root / "CohortGuard_Technical_Proposal.docx")
    build_pdf(root / "CohortGuard_Technical_Proposal.pdf")
