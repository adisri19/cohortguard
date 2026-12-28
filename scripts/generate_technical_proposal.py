"""Generate 2-3 page academic technical proposal in DOCX and PDF (Times New Roman, black on white)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SECTIONS: list[tuple[str, list[str]]] = [
    (
        "1. Problem Statement and Research Objectives",
        [
            "CohortGuard addresses Problem 3 (Mini Clinical Data Platform) of the Dumroo.ai Hackathon 2026. "
            "The system ingests four synthetic clinical CSV files (patients.csv, conditions.csv, medications.csv, "
            "and observations.csv totaling 1,891,032 source records), normalizes heterogeneous schemas into a single "
            "coherent analytical store, records every rejected or deduplicated row with an explicit reason in a "
            "redacted audit ledger, pseudonymizes all direct identifiers, and exposes an aggregate-only query "
            "interface that suppresses cohorts smaller than 10 distinct patients.",
            "The primary research question requires counting distinct patients who: (a) were at least 18 completed "
            "calendar years old on the earliest valid START calendar date of any metformin prescription; (b) carry "
            "a Type 2 Diabetes diagnosis (SNOMED CT code 44054006) on any valid calendar date; and (c) have at least "
            "one HbA1c observation (LOINC 4548-4) in canonical percent (%) units strictly greater than 5.7 on a "
            "strictly later calendar day than their first metformin prescription.",
        ],
    ),
    (
        "2. System Architecture and Technology Decisions",
        [
            "CohortGuard is implemented as a local-first modular monolith in Python 3.12 backed by DuckDB 2.0.1, "
            "FastAPI 0.169, Pydantic 2.14, and an offline-capable static HTML/CSS/JavaScript frontend. DuckDB was "
            "selected over row-oriented stores because analytical column scans over 1.48 million observations "
            "complete in under 20 milliseconds while supporting native DECIMAL(18,6) arithmetic and single-file "
            "atomic replacement.",
            "Ingestion and querying are separated across four trust boundaries: (1) read-only raw CSV files; "
            "(2) an ephemeral 0700 staging directory where streaming Python normalization and HMAC-SHA256 "
            "pseudonymization occur in memory before any database write; (3) an atomic candidate DuckDB build "
            "validated for foreign-key integrity and row conservation before os.replace publication; and "
            "(4) a read-only FastAPI boundary enforcing Pydantic extra='forbid' validation, rate limiting, "
            "security headers, and minimum cohort suppression.",
        ],
    ),
    (
        "3. Data Ingestion, Normalization, and Row Conservation",
        [
            "Every source logical record is parsed with UTF-8 BOM support (utf-8-sig), CRLF handling, and full "
            "quoted-field support. Each row receives exactly one exclusive outcome: ACCEPTED, REJECTED, or "
            "REMOVED_DUPLICATE. Across all four tables, CohortGuard enforces the conservation invariant: "
            "source_logical_rows = accepted_rows + rejected_rows + removed_duplicate_rows.",
            "Calendar dates and timestamps are validated by a strict regular-expression and calendar parser that "
            "rejects impossible dates (such as 2019-02-29 or 2020-04-30T25:00:00Z) and preserves the as-written "
            "local calendar date without converting timezone offsets to UTC. Interval validity requires STOP >= START. "
            "Exact age in completed calendar years is computed at the earliest valid metformin START date, with "
            "February 29 birthdays clamped to February 28 in non-leap years.",
            "Medication normalization strips strength, salt, and dosage-form tokens to extract sorted canonical "
            "generic ingredients. Metformin identification requires a case-insensitive whole-word boundary "
            "(\\bmetformin\\b), preventing false positives such as metforminx. Lab normalization assigns one "
            "canonical unit per numeric LOINC code (pinning 4548-4 to %), normalizes unambiguous aliases (percent, "
            "pct, [iU]/L), rejects incompatible units as WRONG_UNIT, and parses numeric values as exact Decimal "
            "instances while rejecting NaN and Infinity. Conflicting patient birthdates are quarantined, and all "
            "events referencing missing or quarantined patients are rejected as ORPHAN_PATIENT.",
        ],
    ),
    (
        "4. Privacy Architecture and Threat Mitigations",
        [
            "Direct identifiers (FIRST, LAST, MAIDEN, SSN, DRIVERS, PASSPORT, ADDRESS, CITY, STATE, COUNTY, ZIP, "
            "LAT, LON, ENCOUNTER, and PAYER) are dropped prior to database loading. Patient identifiers are replaced "
            "using domain-separated HMAC-SHA256(key, 'patient\\0' + raw_id)[:32] with a locally generated 256-bit "
            "key stored with 0600 permissions. The rejection ledger records only run_id, source_file, "
            "logical_row_number, outcome, and primary_reason, ensuring zero raw identifiers appear in logs, "
            "ledgers, or HTTP 422 validation responses.",
            "Every count endpoint invokes apply_disclosure_gate(count, min_cohort_size=10), returning HTTP 403 "
            "COHORT_TOO_SMALL for counts 0 through 9 without exposing the exact small count. Non-metformin drug "
            "filters use exact ingredient token matching (list_contains(string_split(generic_name, ' + '), ?)) "
            "rather than SQL LIKE wildcards. Because a static threshold of 10 does not prevent sequential "
            "differencing attacks (e.g., Cohort A = 11 minus Subset B = 10 reveals 1 individual), production "
            "deployment would require authenticated requester histories, set-overlap auditing, and formal "
            "differential privacy.",
        ],
    ),
    (
        "5. Independent Verification, Results, and Public Deployment",
        [
            "To eliminate single-implementation bias, CohortGuard computes the official research cohort using both "
            "parameterized DuckDB SQL (sql/research.sql) and an independent pure-Python verifier (cohortguard/oracle.py) "
            "and asserts exact patient_key set equality. On the full 1,891,032-row local dataset, end-to-end "
            "ingestion and verification completed in 12.18 seconds with 100% row conservation across all four "
            "tables (catching 70 STOP_BEFORE_START rows and 94 duplicates in medications.csv, plus 14,650 WRONG_UNIT "
            "rows and 1,271 duplicates in observations.csv). Both SQL (18.62 ms) and the Python oracle (38.84 ms) "
            "produced 66 distinct eligible patients.",
            "The automated pytest suite (38 tests) and ruff linter (0 errors) pass across boundary dates, drug "
            "word boundaries, unit rejections, crash recovery, and API suppression. For public evaluation without "
            "exposing organizer data, a deterministic 35-patient synthetic demonstration mode (demo_bootstrap.py) is "
            "deployed at https://cohortguard.vercel.app and verified in a fresh browser session.",
        ],
    ),
    (
        "6. Limitations, Omitted Features, and AI Usage Summary",
        [
            "Limitations: CohortGuard is a single-user local research prototype, not HIPAA- or GDPR-certified "
            "clinical software, and pseudonymization does not constitute formal anonymization. Optional date "
            "shifting was intentionally omitted so constant day offsets cannot perturb 18th-birthday classification "
            "boundaries. AI assistance (Antigravity / Gemini Hydrogen Medium) was used to scaffold modules, SQL, "
            "tests, and UI; defects caught during verification included DuckDB empty-table read_csv failures, "
            "DrugFilter LIKE wildcard over-matching, and inline style CSP violations, all of which were fixed and "
            "re-tested locally.",
        ],
    ),
]


def build_docx(path: Path) -> None:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor(0, 0, 0)

    title = doc.add_paragraph()
    r = title.add_run("CohortGuard: A Privacy-First Clinical Data Normalization and Aggregate Query Platform")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(14)
    r.font.color.rgb = RGBColor(0, 0, 0)

    meta = doc.add_paragraph()
    rm = meta.add_run(
        "Author: Aditya Srivastava (IIIT Nagpur) | Dumroo.ai Hackathon 2026 (Problem 3)\n"
        "Repository: https://github.com/adisri19/cohortguard | Live Demo: https://cohortguard.vercel.app"
    )
    rm.font.name = "Times New Roman"
    rm.font.size = Pt(10)
    rm.font.color.rgb = RGBColor(0, 0, 0)

    for heading, paras in SECTIONS:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(8)
        h.paragraph_format.space_after = Pt(3)
        rh = h.add_run(heading)
        rh.bold = True
        rh.font.name = "Times New Roman"
        rh.font.size = Pt(12)
        rh.font.color.rgb = RGBColor(0, 0, 0)

        for p_text in paras:
            p = doc.add_paragraph(p_text)
            p.paragraph_format.space_after = Pt(5)
            p.paragraph_format.line_spacing = 1.15

    doc.save(str(path))


def build_pdf(path: Path) -> None:
    doc = SimpleDocTemplate(
        str(path),
        pagesize=LETTER,
        leftMargin=1.0 * inch,
        rightMargin=1.0 * inch,
        topMargin=0.9 * inch,
        bottomMargin=0.9 * inch,
    )
    title_st = ParagraphStyle("T", fontName="Times-Bold", fontSize=14, leading=17, textColor=colors.black, spaceAfter=4)
    meta_st = ParagraphStyle("M", fontName="Times-Roman", fontSize=10, leading=13, textColor=colors.black, spaceAfter=10)
    h_st = ParagraphStyle("H", fontName="Times-Bold", fontSize=12, leading=15, textColor=colors.black, spaceBefore=8, spaceAfter=4)
    body_st = ParagraphStyle("B", fontName="Times-Roman", fontSize=10.5, leading=13.5, textColor=colors.black, spaceAfter=5)

    story = [
        Paragraph("CohortGuard: A Privacy-First Clinical Data Normalization and Aggregate Query Platform", title_st),
        Paragraph(
            "Author: Aditya Srivastava (IIIT Nagpur) | Dumroo.ai Hackathon 2026 (Problem 3)<br/>"
            "Repository: https://github.com/adisri19/cohortguard | Live Demo: https://cohortguard.vercel.app",
            meta_st,
        ),
    ]
    for heading, paras in SECTIONS:
        story.append(Paragraph(heading, h_st))
        for p_text in paras:
            story.append(Paragraph(p_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), body_st))

    story.append(Spacer(1, 6))
    tbl = Table(
        [
            ["Source File", "Logical Rows", "Accepted", "Rejected", "Duplicates", "Conserved"],
            ["patients.csv", "3,539", "3,539", "0", "0", "Yes"],
            ["conditions.csv", "35,874", "35,874", "0", "0", "Yes"],
            ["medications.csv", "371,210", "371,046", "70", "94", "Yes"],
            ["observations.csv", "1,480,409", "1,464,488", "14,650", "1,271", "Yes"],
        ],
        colWidths=[1.35 * inch, 1.05 * inch, 1.05 * inch, 0.95 * inch, 1.05 * inch, 0.95 * inch],
    )
    tbl.setStyle(
        TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ])
    )
    story.append(tbl)
    doc.build(story)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build_docx(root / "CohortGuard_Technical_Proposal.docx")
    build_pdf(root / "CohortGuard_Technical_Proposal.pdf")
