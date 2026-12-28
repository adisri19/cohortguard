"""Generate exact 1-page A4 CohortGuard_Solution_Proposal in PDF and DOCX (Times New Roman, black on white)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

TITLE = "CohortGuard: A Privacy-Preserving Clinical Data Platform"
AUTHOR = "Aditya Srivastava | IIIT Nagpur"
REPO_URL = "https://github.com/adisri19/cohortguard"
DEMO_URL = "https://cohortguard.vercel.app"
VIDEO_URL = "https://drive.google.com/file/d/1_o3ThIB6oZMQjhO1wOncu53s4IOCx2Oi/view?usp=sharing"

SECTIONS: list[tuple[str, str]] = [
    (
        "1. Problem and Solution Design",
        "CohortGuard addresses Dumroo Problem 3 by ingesting four synthetic clinical CSVs (patients, conditions, "
        "medications, observations), normalizing heterogeneous schemas into an atomic DuckDB 2.0.1 store, auditing "
        "every dropped row in a redacted JSONL ledger, pseudonymizing identifiers, and serving an aggregate-only "
        "FastAPI + offline HTML/JS interface. Streaming Python 3.12 normalization preserves as-written calendar dates "
        "(no UTC shift), rejects impossible dates and STOP < START intervals, quarantines conflicting birthdates, "
        "matches metformin on whole-word boundaries (\\bmetformin\\b), enforces one canonical unit per numeric LOINC "
        "(4548-4 -> %, rejecting incompatible units as WRONG_UNIT), and computes exact completed calendar years at "
        "earliest metformin START (Feb 29 clamped to Feb 28). Direct identifiers drop before storage; patient IDs map "
        "via domain-separated HMAC-SHA256(key, 'patient\\0' + id)[:32] with a local 0600 key. Every count endpoint "
        "enforces >= 10 distinct patients (HTTP 403 COHORT_TOO_SMALL below 10).",
    ),
    (
        "2. Implementation and Verification",
        "On the 1,891,032-row local dataset, end-to-end execution completed in 12.18 s with 100% row conservation "
        "across all four tables (medications: 70 STOP_BEFORE_START, 94 duplicates; observations: 14,650 WRONG_UNIT, "
        "1,271 duplicates). Parameterized DuckDB SQL (18.62 ms) and an independent pure-Python oracle (38.84 ms) "
        "achieved exact patient_key set equality at 66 distinct eligible patients. All 38 pytest tests (covering "
        "leap-year age, Decimal > 5.7, substring drug attacks, crash recovery, and API suppression) and ruff lint "
        "checks (0 errors) pass. Five isolated bad-input scenarios (wrong_unit, impossible_date, orphan_patient, "
        "small_cohort, sql_injection) execute via /api/demo/bad-input.",
    ),
    (
        "3. Original Contributions",
        "CohortGuard introduces an evidence-backed Research Proof Card (proof_card.json and /api/proof-card) binding "
        "snapshot metadata, 4-table row conservation, SQL-vs-oracle set equality, and reproduction command, alongside "
        "an interactive 5-scenario Bad-Input Lab and a public 35-patient synthetic demonstration mode.",
    ),
    (
        "4. Limitations and Omissions",
        "CohortGuard is a single-user local prototype, not HIPAA/GDPR certified software. Static thresholding (>= 10) "
        "does not prevent sequential differencing attacks (e.g., Cohort A=11 minus Subset B=10 reveals 1 individual); "
        "multi-user production requires authenticated query histories and differential privacy. Optional date shifting "
        "was intentionally omitted so constant day offsets cannot perturb 18th-birthday classification boundaries.",
    ),
    (
        "5. AI Usage Log",
        "Antigravity (Gemini Hydrogen Medium) was used to scaffold Python modules, DuckDB SQL, the Python oracle, "
        "FastAPI endpoints, the dashboard, and 38 tests. Defects caught and corrected during local verification "
        "included: (1) DuckDB executemany/read_csv failing on 0-row filtered tables (fixed with empty-table guards); "
        "(2) DrugFilter initially using LIKE %...% (replaced with exact list_contains(string_split(...))); and "
        "(3) inline style attributes blocked by strict CSP (replaced with CSS .hidden classes).",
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


def build_docx(path: Path) -> None:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Inches(0.65)
    sec.bottom_margin = Inches(0.6)
    sec.left_margin = Inches(0.75)
    sec.right_margin = Inches(0.75)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor(0, 0, 0)

    p_t = doc.add_paragraph()
    p_t.paragraph_format.space_after = Pt(2)
    rt = p_t.add_run(TITLE)
    rt.bold = True
    rt.font.name = "Times New Roman"
    rt.font.size = Pt(14)

    p_a = doc.add_paragraph()
    p_a.paragraph_format.space_after = Pt(6)
    ra = p_a.add_run(AUTHOR)
    ra.font.name = "Times New Roman"
    ra.font.size = Pt(10)

    for heading, body in SECTIONS:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(5)
        h.paragraph_format.space_after = Pt(2)
        rh = h.add_run(heading)
        rh.bold = True
        rh.font.name = "Times New Roman"
        rh.font.size = Pt(10.5)

        p = doc.add_paragraph(body)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.08

    h6 = doc.add_paragraph()
    h6.paragraph_format.space_before = Pt(5)
    h6.paragraph_format.space_after = Pt(2)
    r6 = h6.add_run("6. Project Links")
    r6.bold = True
    r6.font.name = "Times New Roman"
    r6.font.size = Pt(10.5)

    p_links = doc.add_paragraph()
    for label, url, disp in (
        ("GitHub Repository: ", REPO_URL, REPO_URL),
        ("\nLive Deployment (Synthetic Demo): ", DEMO_URL, DEMO_URL),
        ("\nDemo Video (Google Drive): ", VIDEO_URL, VIDEO_URL),
    ):
        rl = p_links.add_run(label)
        rl.font.name = "Times New Roman"
        rl.font.size = Pt(9.5)
        _add_hyperlink(p_links, url, disp)

    doc.save(str(path))


def build_pdf(path: Path) -> None:
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.5 * inch,
    )
    t_st = ParagraphStyle("T", fontName="Times-Bold", fontSize=14, leading=17, textColor=colors.black, spaceAfter=2)
    a_st = ParagraphStyle("A", fontName="Times-Roman", fontSize=10, leading=13, textColor=colors.black, spaceAfter=8)
    h_st = ParagraphStyle("H", fontName="Times-Bold", fontSize=10.5, leading=13, textColor=colors.black, spaceBefore=6, spaceAfter=2)
    b_st = ParagraphStyle("B", fontName="Times-Roman", fontSize=9.3, leading=11.8, textColor=colors.black, spaceAfter=4, alignment=4)

    story = [
        Paragraph(TITLE, t_st),
        Paragraph(AUTHOR, a_st),
    ]
    for heading, body in SECTIONS:
        story.append(Paragraph(heading, h_st))
        safe = body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        story.append(Paragraph(safe, b_st))

    tbl = Table(
        [
            ["Source File", "Logical Rows", "Accepted", "Rejected", "Duplicates", "Conserved"],
            ["patients.csv", "3,539", "3,539", "0", "0", "Yes"],
            ["conditions.csv", "35,874", "35,874", "0", "0", "Yes"],
            ["medications.csv", "371,210", "371,046", "70 (STOP<START)", "94", "Yes"],
            ["observations.csv", "1,480,409", "1,464,488", "14,650 (WRONG_UNIT)", "1,271", "Yes"],
        ],
        colWidths=[1.15 * inch, 0.9 * inch, 0.85 * inch, 1.45 * inch, 0.85 * inch, 0.8 * inch],
    )
    tbl.setStyle(
        TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.2),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ])
    )
    story.append(tbl)
    story.append(Paragraph("6. Project Links", h_st))
    story.append(
        Paragraph(
            f'<b>GitHub Repository:</b> <a href="{REPO_URL}"><u>{REPO_URL}</u></a><br/>'
            f'<b>Live Deployment (Synthetic Demo):</b> <a href="{DEMO_URL}"><u>{DEMO_URL}</u></a><br/>'
            f'<b>Demo Video (Google Drive):</b> <a href="{VIDEO_URL}"><u>{VIDEO_URL}</u></a>',
            b_st,
        )
    )
    doc.build(story)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build_pdf(root / "CohortGuard_Solution_Proposal.pdf")
    build_docx(root / "CohortGuard_Solution_Proposal.docx")
