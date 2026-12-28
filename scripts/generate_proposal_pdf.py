"""Generate the exact 1-page CohortGuard_Solution_Proposal.pdf using ReportLab."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

TEAL = colors.HexColor("#0F766E")
SLATE = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")


def build_proposal(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        leftMargin=0.48 * inch,
        rightMargin=0.48 * inch,
        topMargin=0.42 * inch,
        bottomMargin=0.38 * inch,
    )
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("CGTitle", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=15, textColor=SLATE, leading=18)
    sub_st = ParagraphStyle("CGSub", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, textColor=TEAL, leading=11)
    h_st = ParagraphStyle("CGH", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9.2, textColor=TEAL, spaceBefore=5, spaceAfter=2, leading=11)
    body_st = ParagraphStyle("CGBody", parent=styles["Normal"], fontName="Helvetica", fontSize=8.0, textColor=SLATE, leading=10.2, spaceAfter=3)
    small_st = ParagraphStyle("CGSmall", parent=styles["Normal"], fontName="Helvetica", fontSize=7.6, textColor=MUTED, leading=9.5)

    story = [
        Paragraph("CohortGuard: Privacy-First Mini Clinical Data Platform", title_st),
        Paragraph(
            'Aditya Srivastava (IIIT Nagpur) · Dumroo.ai Hackathon 2026 (Problem 3)<br/>'
            'Live: <a href="https://cohortguard.vercel.app"><u>https://cohortguard.vercel.app</u></a> · '
            'Repo: <a href="https://github.com/adisri19/cohortguard"><u>https://github.com/adisri19/cohortguard</u></a> · '
            'Video: <a href="https://drive.google.com/file/d/1_o3ThIB6oZMQjhO1wOncu53s4IOCx2Oi/view?usp=sharing"><u>Demo Video (Drive)</u></a>',
            sub_st,
        ),
        Spacer(1, 4),
        HRFlowable(width="100%", thickness=1.2, color=TEAL, spaceAfter=5),
        Paragraph("1. Problem & Solution Architecture", h_st),
        Paragraph(
            "<b>Problem:</b> Ingest four synthetic clinical CSVs (1,891,032 rows), audit every dropped record, normalize dates/drugs/units, "
            "pseudonymize identifiers, answer the Type 2 Diabetes + Metformin + HbA1c &gt; 5.7% cohort question, and serve an aggregate-only "
            "API suppressing cohorts &lt; 10. <b>Architecture:</b> A local-first modular monolith: streaming Python 3.12 normalization &rarr; "
            "ephemeral 0700 staging &rarr; atomic DuckDB 2.0 store (<i>curated.duckdb</i>) &rarr; FastAPI aggregate API (<i>extra='forbid'</i>, "
            "security headers, rate limit) &rarr; offline-ready HTML/JS dashboard.",
            body_st,
        ),
        Paragraph("2. Data Correctness & Normalization Methodology", h_st),
        Paragraph(
            "<b>Calendar & Age:</b> Strict ISO parser preserves <i>as-written</i> calendar dates without UTC offset conversion; age uses exact "
            "completed calendar years at earliest valid metformin <i>START</i> (Feb 29 clamped to Feb 28). <b>Drugs & Labs:</b> Whole-word "
            "generic ingredient extraction (<i>\\bmetformin\\b</i> rejects substrings like <i>metforminx</i>); one canonical unit per numeric "
            "LOINC code (4548-4 &rarr; %, exact <i>DECIMAL(18,6)</i> &gt; 5.7; incompatible units rejected as <i>WRONG_UNIT</i>). "
            "<b>Row Conservation:</b> Every source logical row receives one exclusive outcome (<i>ACCEPTED</i>, <i>REJECTED</i>, "
            "<i>REMOVED_DUPLICATE</i>) in a redacted JSONL ledger. Conflicting patient birthdates are quarantined.",
            body_st,
        ),
        Paragraph("3. Privacy Architecture & Differencing Analysis", h_st),
        Paragraph(
            "<b>Pseudonymization:</b> Domain-separated <i>HMAC-SHA256(key, 'patient\\0' + id)[:32]</i> using a local 0600 key; all direct "
            "identifiers (names, addresses, SSNs, raw UUIDs) are dropped before DuckDB write. <b>Suppression:</b> Every count endpoint "
            "enforces <i>count &ge; 10</i>, returning HTTP 403 <i>COHORT_TOO_SMALL</i> otherwise without echoing small counts or raw inputs. "
            "<b>Differencing Risk:</b> Static thresholding does not block sequential differencing (e.g., Cohort A=11 minus Subset B=10 reveals "
            "1 patient); production mitigation requires authenticated query history, canonical overlap auditing, and differential privacy.",
            body_st,
        ),
        Paragraph("4. Verified Evidence & Original Contributions", h_st),
    ]

    tbl_data = [
        ["Metric / Gate", "Observed Result (Local Official Dataset & Automated Suite)"],
        ["Full-Dataset Run", "12.18 s wall time · 1,891,032 source rows · 100% conserved across all 4 tables"],
        ["Data Quality Caught", "Meds: 70 STOP_BEFORE_START, 94 dups · Obs: 14,650 WRONG_UNIT, 1,271 dups"],
        ["Research & Oracle", "66 distinct patients · SQL (18.62 ms) & pure-Python oracle (38.84 ms) exact set equality"],
        ["Original Feature", "Research Proof Card (proof_card.json + /api/proof-card) + 5-scenario Bad-Input Lab"],
        ["Automated Tests", "38 passed in 0.97s (pytest -v) · 0 lint errors (ruff check) · Public synthetic demo mode"],
    ]
    tbl = Table(tbl_data, colWidths=[1.45 * inch, 6.05 * inch])
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), TEAL),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.6),
            ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, 1), (-1, -1), LIGHT_BG),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.extend([
        tbl,
        Paragraph("5. Limitations, Omissions & Honest AI Usage Log", h_st),
        Paragraph(
            "<b>Limitations & Omissions:</b> Single-user local prototype (not HIPAA/GDPR certified). Optional <i>date shifting</i> was "
            "intentionally omitted so constant day shifts cannot perturb 18th-birthday boundaries. <b>AI Usage (Antigravity / Gemini Hydrogen "
            "Medium):</b> Used for scaffolding pipeline, DuckDB SQL, Python oracle, FastAPI/UI, and 38 tests. <b>Errors Caught & Fixed:</b> "
            "(1) DuckDB <i>executemany</i>/<i>read_csv</i> failed on 0-row filtered tables (fixed with empty-table guards); (2) <i>DrugFilter</i> "
            "originally used <i>LIKE %...%</i> (replaced with exact <i>list_contains(string_split(...))</i>); (3) inline <i>style</i> blocked "
            "by strict CSP (replaced with CSS <i>.hidden</i> class). All outputs and tests were executed and verified locally.",
            small_st,
        ),
    ])
    doc.build(story)


if __name__ == "__main__":
    build_proposal(Path(__file__).resolve().parent.parent / "CohortGuard_Solution_Proposal.pdf")
