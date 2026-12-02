import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.models import (
    ApprovalRecord,
    ClarificationQuestion,
    ComparisonRun,
    ComplianceResult,
    DeviationRegister,
    Document,
    ExtractedParameter,
    MDSItem,
    MDSVersion,
    ParameterEvidence,
    Project,
    ValidationIssue,
    ValidationRun,
)
from app.services.units import normalize_unit

NAVY = colors.HexColor("#142B49")
BLUE = colors.HexColor("#2478D4")
LIGHT_BLUE = colors.HexColor("#E9F3FF")
ROW_ALT = colors.HexColor("#F7F9FC")
BORDER = colors.HexColor("#DCE4EE")
MUTED = colors.HexColor("#4B607F")
SUCCESS = colors.HexColor("#21865B")
WARNING = colors.HexColor("#C47B20")
DANGER = colors.HexColor("#D64545")

REPORT_TITLES = {
    "mds": "Mechanical Data Sheet (MDS)",
    "extracted_data": "Engineering Document Extraction Report",
    "validation": "Engineering Validation Report",
    "vendor_comparison": "Vendor Technical Comparison Report",
    "tbe": "Vendor Technical Bid Evaluation (TBE) Report",
    "deviations": "Vendor Deviation Register",
    "clarifications": "Vendor Clarification Questions Report",
    "complete": "Complete Project Engineering & Procurement Report",
}


class NumberedCanvas(canvas.Canvas):
    """Canvas that renders Project ID, Doc No., Timestamp, and Page X of Y in footers."""

    def __init__(self, *args, footer_meta: Optional[Dict[str, str]] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._footer_meta = footer_meta or {}

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(num_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_count: int):
        page_num = self._pageNumber
        width, height = self._pagesize
        self.saveState()
        # Top thin accent line on content pages
        if page_num > 1:
            self.setStrokeColor(BORDER)
            self.setLineWidth(0.6)
            self.line(15 * mm, height - 14 * mm, width - 15 * mm, height - 14 * mm)
            self.setFont("Helvetica-Bold", 8)
            self.setFillColor(NAVY)
            self.drawString(15 * mm, height - 11.5 * mm, f"EngiAI — {self._footer_meta.get('title', 'Engineering Report')}")
            self.setFont("Helvetica", 8)
            self.setFillColor(MUTED)
            self.drawRightString(width - 15 * mm, height - 11.5 * mm, self._footer_meta.get("doc_no", ""))

        # Footer line & text
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.6)
        self.line(15 * mm, 13 * mm, width - 15 * mm, 13 * mm)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(MUTED)
        left_txt = (
            f"Project: {self._footer_meta.get('project_code', '')}  |  "
            f"Doc No: {self._footer_meta.get('doc_no', '')}  |  "
            f"Generated: {self._footer_meta.get('timestamp', '')}"
        )
        self.drawString(15 * mm, 8.5 * mm, left_txt)
        self.drawRightString(width - 15 * mm, 8.5 * mm, f"Page {page_num} of {page_count}")
        self.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle("brand", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=BLUE),
        "cover_title": ParagraphStyle("cover_title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=NAVY, alignment=0),
        "cover_sub": ParagraphStyle("cover_sub", parent=base["Normal"], fontName="Helvetica", fontSize=10.5, leading=14, textColor=MUTED),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=6),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=10.5, textColor=NAVY),
        "cell_bold": ParagraphStyle("cell_bold", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10.5, textColor=NAVY),
        "cell_hdr": ParagraphStyle("cell_hdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white),
        "body": ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=NAVY),
    }


def _styled_table(data: List[List[Any]], col_widths: List[float], repeat_rows: int = 1) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=repeat_rows, splitByRow=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT]),
            ("GRID", (0, 0), (-1, -1), 0.45, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ])
    )
    return tbl


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    safe = str(text if text is not None else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(safe, style)


def generate_engineering_pdf(db: Session, project_id: int, report_type: str) -> bytes:
    if report_type not in REPORT_TITLES:
        raise ValueError(f"Unsupported report type '{report_type}'")

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ValueError("Project not found")

    is_landscape = report_type in ("tbe", "vendor_comparison", "complete")
    pagesize = landscape(A4) if is_landscape else A4
    page_w, _ = pagesize
    usable_w = page_w - 30 * mm

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    title = REPORT_TITLES[report_type]
    mds_ver = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    approval_rec = (
        db.query(ApprovalRecord)
        .filter(ApprovalRecord.project_id == project_id)
        .order_by(ApprovalRecord.created_at.desc())
        .first()
    )

    doc_no = f"ENGIAI-{project.code}-{report_type.upper()}-001"
    rev_str = f"Rev {mds_ver.version_number}" if mds_ver else "Rev 0"

    docs = db.query(Document).filter(Document.project_id == project_id).all()
    docs_map = {d.id: d.filename for d in docs}
    ext_params = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).all()
    ext_by_key = {p.parameter_key: p for p in ext_params}

    missing_cnt = sum(1 for p in ext_params if p.review_status == "Missing")
    verified_cnt = sum(1 for p in ext_params if p.review_status in ("Approved", "Engineer Verified"))
    pending_cnt = sum(1 for p in ext_params if p.review_status in ("AI Extracted", "Needs Review", "Pending"))

    # Genuine approval check: never show Approved if pending reviews remain or no ApprovalRecord exists
    is_genuinely_approved = (
        mds_ver is not None
        and mds_ver.status == "Locked"
        and approval_rec is not None
        and approval_rec.decision == "Approved"
        and pending_cnt == 0
    )
    approval_status = (
        "Approved"
        if is_genuinely_approved
        else "PENDING ENGINEERING APPROVAL"
    )

    val_run = (
        db.query(ValidationRun)
        .filter(ValidationRun.project_id == project_id)
        .order_by(ValidationRun.created_at.desc())
        .first()
    )
    val_issues = (
        db.query(ValidationIssue).filter(ValidationIssue.validation_run_id == val_run.id).all()
        if val_run
        else []
    )
    comp_run = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.project_id == project_id)
        .order_by(ComparisonRun.created_at.desc())
        .first()
    )
    comp_results = (
        db.query(ComplianceResult).filter(ComplianceResult.comparison_run_id == comp_run.id).all()
        if comp_run
        else []
    )
    deviations = (
        db.query(DeviationRegister).filter(DeviationRegister.comparison_run_id == comp_run.id).all()
        if comp_run
        else []
    )
    clarifications = (
        db.query(ClarificationQuestion).filter(ClarificationQuestion.project_id == project_id).all()
    )

    eq_tag = ext_by_key["equipment_tag"].value if "equipment_tag" in ext_by_key else "P-101A"
    st = _styles()
    story: List[Any] = []

    # --- COVER PAGE ---
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("ENGIAI 3.0  |  ENGINEERING PROCUREMENT PLATFORM", st["brand"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(title, st["cover_title"]))
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            f"Project: {project.name} ({project.code})  •  Equipment: {project.equipment_type} ({eq_tag})",
            st["cover_sub"],
        )
    )
    story.append(Spacer(1, 8 * mm))

    ctrl_rows = [
        [_p("Document Control Field", st["cell_hdr"]), _p("Record Value", st["cell_hdr"])],
        [_p("Project Name & Code", st["cell_bold"]), _p(f"{project.name} ({project.code})", st["cell"])],
        [_p("Equipment Tag & Type", st["cell_bold"]), _p(f"{eq_tag} — {project.equipment_type}", st["cell"])],
        [_p("Applicable Code Basis", st["cell_bold"]), _p(project.applicable_code, st["cell"])],
        [_p("Document Number", st["cell_bold"]), _p(doc_no, st["cell"])],
        [_p("Revision", st["cell_bold"]), _p(rev_str, st["cell"])],
        [_p("Approval Status", st["cell_bold"]), _p(approval_status, st["cell"])],
        [_p("Generated Date", st["cell_bold"]), _p(now_str, st["cell"])],
        [_p("Prepared By", st["cell_bold"]), _p("EngiAI System (Draft Generation)", st["cell"])],
        [
            _p("Reviewed / Approved By", st["cell_bold"]),
            _p(
                f"{approval_rec.approver_name} ({approval_rec.approver_role})"
                if is_genuinely_approved and approval_rec
                else "PENDING ENGINEERING APPROVAL",
                st["cell"],
            ),
        ],
    ]
    story.append(_styled_table(ctrl_rows, [usable_w * 0.32, usable_w * 0.68]))
    story.append(Spacer(1, 6 * mm))

    # --- EXECUTIVE SUMMARY ---
    story.append(Paragraph("Executive Summary", st["h2"]))
    val_missing_cnt = sum(1 for i in val_issues if i.severity == "Missing" and not i.overridden)
    conflict_cnt = sum(1 for i in val_issues if i.severity == "Conflict" and not i.overridden)

    exec_rows = [
        [_p("Metric", st["cell_hdr"]), _p("Count", st["cell_hdr"]), _p("Metric", st["cell_hdr"]), _p("Count", st["cell_hdr"])],
        [_p("Documents Processed", st["cell_bold"]), _p(len(docs), st["cell"]), _p("Extracted Parameters", st["cell_bold"]), _p(len(ext_params), st["cell"])],
        [_p("Engineer-Verified Fields", st["cell_bold"]), _p(verified_cnt, st["cell"]), _p("Pending Reviews", st["cell_bold"]), _p(pending_cnt, st["cell"])],
        [_p("Missing Parameters", st["cell_bold"]), _p(missing_cnt + val_missing_cnt, st["cell"]), _p("Conflicting Parameters", st["cell_bold"]), _p(conflict_cnt, st["cell"])],
    ]
    story.append(_styled_table(exec_rows, [usable_w * 0.30, usable_w * 0.20, usable_w * 0.30, usable_w * 0.20]))
    story.append(PageBreak())

    # Helper sections
    def add_mds_section():
        story.append(Paragraph("Mechanical Data Sheet (MDS)", st["h2"]))
        items = db.query(MDSItem).filter(MDSItem.mds_version_id == mds_ver.id).all() if mds_ver else []
        if not items:
            story.append(Paragraph("No MDS items have been generated for this project yet.", st["body"]))
            return
        rows = [[
            _p("Section", st["cell_hdr"]),
            _p("Parameter", st["cell_hdr"]),
            _p("Required Value", st["cell_hdr"]),
            _p("Unit", st["cell_hdr"]),
            _p("Normalized", st["cell_hdr"]),
            _p("Source Doc", st["cell_hdr"]),
            _p("Page", st["cell_hdr"]),
            _p("Status", st["cell_hdr"]),
            _p("Remarks", st["cell_hdr"]),
        ]]
        for item in items:
            ep = ext_by_key.get(item.parameter_key)
            norm_v, norm_u = normalize_unit(item.required_value, item.unit, parameter_key=item.parameter_key)
            norm_str = f"{norm_v} {norm_u or ''}".strip() if norm_v is not None else "—"
            rows.append([
                _p(item.parameter_group, st["cell"]),
                _p(item.parameter_name, st["cell_bold"]),
                _p(item.required_value, st["cell"]),
                _p(item.unit or "—", st["cell"]),
                _p(norm_str, st["cell"]),
                _p(docs_map.get(item.source_document_id, "—") if item.source_document_id else "—", st["cell"]),
                _p(f"p.{item.source_page}" if item.source_page else "—", st["cell"]),
                _p("Approved" if item.approved else (ep.review_status if ep else "Draft"), st["cell"]),
                _p(item.engineer_comment or (ep.notes if ep and ep.notes else "—"), st["cell"]),
            ])
        widths = [usable_w * w for w in (0.12, 0.14, 0.12, 0.07, 0.10, 0.13, 0.05, 0.09, 0.18)]
        story.append(_styled_table(rows, widths))

    def add_extraction_section():
        story.append(Paragraph("Extracted Engineering Parameters & Source Traceability", st["h2"]))
        if not ext_params:
            story.append(Paragraph("No extracted parameters recorded.", st["body"]))
            return
        rows = [[
            _p("Parameter", st["cell_hdr"]),
            _p("Value", st["cell_hdr"]),
            _p("Unit", st["cell_hdr"]),
            _p("Normalized", st["cell_hdr"]),
            _p("Source Document", st["cell_hdr"]),
            _p("Page / Section", st["cell_hdr"]),
            _p("Conf.", st["cell_hdr"]),
            _p("Review Status", st["cell_hdr"]),
        ]]
        for p in ext_params:
            ev = db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id == p.id).first()
            norm_str = f"{p.normalized_value} {p.normalized_unit or ''}".strip() if p.normalized_value is not None else "—"
            loc = f"p.{ev.page_number}" if ev else "p.1"
            if ev and ev.section_name:
                loc += f" ({ev.section_name})"
            rows.append([
                _p(p.parameter_name, st["cell_bold"]),
                _p(p.value, st["cell"]),
                _p(p.original_unit or "—", st["cell"]),
                _p(norm_str, st["cell"]),
                _p(docs_map.get(p.document_id, f"Doc #{p.document_id}"), st["cell"]),
                _p(loc, st["cell"]),
                _p(f"{int(p.confidence_score * 100)}%", st["cell"]),
                _p(p.review_status, st["cell"]),
            ])
        widths = [usable_w * w for w in (0.16, 0.13, 0.07, 0.11, 0.16, 0.18, 0.07, 0.12)]
        story.append(_styled_table(rows, widths))

    def add_validation_section():
        story.append(Paragraph("Engineering Validation Findings", st["h2"]))
        if not val_issues:
            story.append(Paragraph("No validation issues found.", st["body"]))
            return
        rows = [[
            _p("Rule ID", st["cell_hdr"]),
            _p("Parameter", st["cell_hdr"]),
            _p("Severity", st["cell_hdr"]),
            _p("Inputs", st["cell_hdr"]),
            _p("Expected Criteria", st["cell_hdr"]),
            _p("Explanation", st["cell_hdr"]),
            _p("Override", st["cell_hdr"]),
        ]]
        for i in val_issues:
            rows.append([
                _p(i.rule_id, st["cell"]),
                _p(i.parameter_key, st["cell_bold"]),
                _p(i.severity, st["cell"]),
                _p(i.input_values or "—", st["cell"]),
                _p(i.expected_criteria or "—", st["cell"]),
                _p(i.explanation, st["cell"]),
                _p(i.override_reason if i.overridden else "No", st["cell"]),
            ])
        widths = [usable_w * w for w in (0.11, 0.13, 0.09, 0.14, 0.18, 0.25, 0.10)]
        story.append(_styled_table(rows, widths))

    def add_tbe_section():
        story.append(Paragraph("Vendor Technical Bid Evaluation (TBE) Matrix", st["h2"]))
        if not comp_results:
            story.append(Paragraph("No TBE comparison has been executed yet.", st["body"]))
            return
        ranking = (comp_run.summary_json or {}).get("ranking", []) if comp_run else []
        if ranking:
            r_rows = [[
                _p("Rank", st["cell_hdr"]),
                _p("Vendor", st["cell_hdr"]),
                _p("Score %", st["cell_hdr"]),
                _p("Mandatory Hard-Fail", st["cell_hdr"]),
                _p("Compliant", st["cell_hdr"]),
                _p("Deviating", st["cell_hdr"]),
                _p("Missing", st["cell_hdr"]),
                _p("Doc Warnings", st["cell_hdr"]),
            ]]
            for idx, rk in enumerate(ranking, start=1):
                cnts = rk.get("counts", {})
                r_rows.append([
                    _p(f"#{idx}", st["cell_bold"]),
                    _p(rk.get("vendor_name"), st["cell_bold"]),
                    _p(f"{rk.get('score_pct')}% ({rk.get('awarded')}/{rk.get('max_score')})", st["cell"]),
                    _p("Yes" if rk.get("hard_failed") else "No", st["cell"]),
                    _p(cnts.get("Compliant", 0), st["cell"]),
                    _p(cnts.get("Deviating", 0), st["cell"]),
                    _p(cnts.get("Missing", 0), st["cell"]),
                    _p(rk.get("doc_control_warnings", 0), st["cell"]),
                ])
            story.append(_styled_table(r_rows, [usable_w * w for w in (0.07, 0.20, 0.17, 0.14, 0.10, 0.10, 0.10, 0.12)]))
            if ranking[0].get("scoring_formula"):
                story.append(Spacer(1, 2 * mm))
                story.append(Paragraph(f"Scoring Methodology: {ranking[0]['scoring_formula']}", st["cell"]))
            story.append(Spacer(1, 6 * mm))

        c_rows = [[
            _p("Vendor", st["cell_hdr"]),
            _p("Parameter", st["cell_hdr"]),
            _p("Criticality", st["cell_hdr"]),
            _p("MDS Required", st["cell_hdr"]),
            _p("Vendor Offered", st["cell_hdr"]),
            _p("Classification", st["cell_hdr"]),
            _p("Deviation Type", st["cell_hdr"]),
            _p("Engineering Explanation", st["cell_hdr"]),
        ]]
        for c in comp_results:
            c_rows.append([
                _p(c.vendor_name, st["cell_bold"]),
                _p(c.parameter_name, st["cell_bold"]),
                _p(c.criticality, st["cell"]),
                _p(c.required_value, st["cell"]),
                _p(c.offered_value or "Not Specified", st["cell"]),
                _p(c.status, st["cell"]),
                _p(c.deviation_type or "—", st["cell"]),
                _p(c.explanation or "—", st["cell"]),
            ])
        widths = [usable_w * w for w in (0.11, 0.13, 0.09, 0.12, 0.12, 0.10, 0.09, 0.24)]
        story.append(_styled_table(c_rows, widths))

    def add_deviations_section():
        story.append(Paragraph("Vendor Deviation Register", st["h2"]))
        if not deviations:
            story.append(Paragraph("No vendor deviations recorded.", st["body"]))
            return
        rows = [[
            _p("Vendor", st["cell_hdr"]),
            _p("Parameter", st["cell_hdr"]),
            _p("Severity", st["cell_hdr"]),
            _p("Description", st["cell_hdr"]),
        ]]
        for d in deviations:
            rows.append([
                _p(d.vendor_name, st["cell_bold"]),
                _p(d.parameter_name, st["cell_bold"]),
                _p(d.severity, st["cell"]),
                _p(d.description, st["cell"]),
            ])
        story.append(_styled_table(rows, [usable_w * w for w in (0.16, 0.20, 0.12, 0.52)]))

    def add_clarifications_section():
        story.append(Paragraph("Vendor Clarification Questions", st["h2"]))
        if not clarifications:
            story.append(Paragraph("No clarification questions generated.", st["body"]))
            return
        rows = [[
            _p("Vendor", st["cell_hdr"]),
            _p("Parameter", st["cell_hdr"]),
            _p("Requirement", st["cell_hdr"]),
            _p("Submitted", st["cell_hdr"]),
            _p("Suggested Question", st["cell_hdr"]),
            _p("Status", st["cell_hdr"]),
        ]]
        for q in clarifications:
            rows.append([
                _p(q.vendor_name, st["cell_bold"]),
                _p(q.parameter_name, st["cell_bold"]),
                _p(q.original_requirement, st["cell"]),
                _p(q.submitted_value or "Not Submitted", st["cell"]),
                _p(q.suggested_question, st["cell"]),
                _p(q.review_status, st["cell"]),
            ])
        story.append(_styled_table(rows, [usable_w * w for w in (0.12, 0.14, 0.14, 0.14, 0.36, 0.10)]))

    if report_type == "mds":
        add_mds_section()
    elif report_type == "extracted_data":
        add_extraction_section()
    elif report_type == "validation":
        add_validation_section()
    elif report_type in ("tbe", "vendor_comparison"):
        add_mds_section()
        story.append(PageBreak())
        add_tbe_section()
        story.append(PageBreak())
        add_deviations_section()
        story.append(Spacer(1, 6 * mm))
        add_clarifications_section()
    elif report_type == "deviations":
        add_deviations_section()
    elif report_type == "clarifications":
        add_clarifications_section()
    elif report_type == "complete":
        add_mds_section()
        story.append(PageBreak())
        add_extraction_section()
        story.append(PageBreak())
        add_validation_section()
        story.append(PageBreak())
        add_tbe_section()
        story.append(PageBreak())
        add_deviations_section()
        story.append(Spacer(1, 6 * mm))
        add_clarifications_section()

    # --- APPROVAL & SIGNATURE BLOCK ---
    story.append(PageBreak())
    story.append(Paragraph("Engineering Review & Approval Sign-Off", st["h2"]))
    if not is_genuinely_approved:
        story.append(
            Paragraph(
                "STATUS: PENDING ENGINEERING APPROVAL — This report has not yet been formally approved by an authorized engineer.",
                st["cell_bold"],
            )
        )
        story.append(Spacer(1, 4 * mm))

    sig_rows = [
        [_p("Role", st["cell_hdr"]), _p("Name", st["cell_hdr"]), _p("Designation", st["cell_hdr"]), _p("Date", st["cell_hdr"]), _p("Signature / Status", st["cell_hdr"])],
        [_p("Prepared By", st["cell_bold"]), _p("Pending", st["cell"]), _p("Mechanical Engineer", st["cell"]), _p("Pending", st["cell"]), _p("Pending", st["cell"])],
        [_p("Reviewed By", st["cell_bold"]), _p("Pending", st["cell"]), _p("Lead Mechanical Engineer", st["cell"]), _p("Pending", st["cell"]), _p("Pending", st["cell"])],
        [
            _p("Approved By", st["cell_bold"]),
            _p(approval_rec.approver_name if is_genuinely_approved and approval_rec else "Pending", st["cell"]),
            _p(approval_rec.approver_role if is_genuinely_approved and approval_rec else "Approving Authority", st["cell"]),
            _p(approval_rec.created_at.strftime("%Y-%m-%d") if is_genuinely_approved and approval_rec else "Pending", st["cell"]),
            _p("Approved & Locked" if is_genuinely_approved else "PENDING ENGINEERING APPROVAL", st["cell"]),
        ],
    ]
    story.append(_styled_table(sig_rows, [usable_w * w for w in (0.16, 0.22, 0.24, 0.16, 0.22)]))

    buf = io.BytesIO()
    pdf_doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="EngiAI 3.0",
    )
    footer_meta = {
        "title": title,
        "project_code": project.code,
        "doc_no": doc_no,
        "timestamp": now_str,
    }
    pdf_doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, footer_meta=footer_meta, **kwargs),
    )
    return buf.getvalue()


def generate_temporary_engineering_pdf(payload: Dict[str, Any], report_type: str) -> bytes:
    """
    Generate a ReportLab engineering PDF directly from in-memory Temporary Analysis data
    without persisting anything to the database or filesystem.
    """
    if report_type not in REPORT_TITLES:
        raise ValueError(f"Unsupported report type '{report_type}'")

    project_code = str(payload.get("project_code") or "TEMP-SESSION")
    project_name = str(payload.get("project_name") or "Temporary Centrifugal Pump Analysis")
    equipment_type = str(payload.get("equipment_type") or "Centrifugal Pump")
    applicable_code = str(payload.get("applicable_code") or "API 610 (Configurable)")
    approver_name = payload.get("approver_name")
    approver_role = payload.get("approver_role")
    is_approved = bool(payload.get("mds_approved"))

    extracted = payload.get("extracted") or []
    val_issues = payload.get("validation_issues") or []
    mds_items = payload.get("mds_items") or []
    tbe = payload.get("tbe") or {}
    ranking = tbe.get("ranking") or []
    comp_results = tbe.get("results") or []
    deviations = tbe.get("deviations") or []
    clarifications = tbe.get("clarifications") or []

    is_landscape = report_type in ("tbe", "vendor_comparison", "complete")
    pagesize = landscape(A4) if is_landscape else A4
    page_w, _ = pagesize
    usable_w = page_w - 30 * mm
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    title = REPORT_TITLES[report_type]
    doc_no = f"ENGIAI-{project_code}-{report_type.upper()}-001"
    approval_status = "Approved" if is_approved else "PENDING ENGINEERING APPROVAL"

    st = _styles()
    story: List[Any] = []
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("ENGIAI 3.0  |  TEMPORARY SESSION REPORT (NOT PERSISTED)", st["brand"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(title, st["cover_title"]))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(f"Project: {project_name} ({project_code})  •  Equipment: {equipment_type}", st["cover_sub"]))
    story.append(Spacer(1, 8 * mm))

    ctrl_rows = [
        [_p("Document Control Field", st["cell_hdr"]), _p("Record Value", st["cell_hdr"])],
        [_p("Analysis Mode", st["cell_bold"]), _p("Temporary Analysis (Not retained in persistent storage)", st["cell"])],
        [_p("Project Name & Code", st["cell_bold"]), _p(f"{project_name} ({project_code})", st["cell"])],
        [_p("Applicable Code", st["cell_bold"]), _p(applicable_code, st["cell"])],
        [_p("Document Number", st["cell_bold"]), _p(doc_no, st["cell"])],
        [_p("Approval Status", st["cell_bold"]), _p(approval_status, st["cell"])],
        [_p("Generated Date", st["cell_bold"]), _p(now_str, st["cell"])],
        [_p("Approved By", st["cell_bold"]), _p(f"{approver_name} ({approver_role})" if is_approved and approver_name else "PENDING ENGINEERING APPROVAL", st["cell"])],
    ]
    story.append(_styled_table(ctrl_rows, [usable_w * 0.32, usable_w * 0.68]))
    story.append(PageBreak())

    def _add_mds():
        story.append(Paragraph("Mechanical Data Sheet (MDS)", st["h2"]))
        if not mds_items:
            story.append(Paragraph("No MDS items drafted.", st["body"]))
            return
        rows = [[
            _p("Group", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Required", st["cell_hdr"]),
            _p("Unit", st["cell_hdr"]), _p("SI Normalized", st["cell_hdr"]), _p("Criticality", st["cell_hdr"]),
            _p("Source", st["cell_hdr"]), _p("Status", st["cell_hdr"]),
        ]]
        for i in mds_items:
            nv, nu = normalize_unit(str(i.get("required_value", "")), i.get("unit"), parameter_key=i.get("parameter_key"))
            rows.append([
                _p(i.get("parameter_group"), st["cell"]),
                _p(i.get("parameter_name"), st["cell_bold"]),
                _p(i.get("required_value"), st["cell"]),
                _p(i.get("unit") or "—", st["cell"]),
                _p(f"{nv} {nu or ''}".strip() if nv is not None else "—", st["cell"]),
                _p(i.get("criticality"), st["cell"]),
                _p(f"{i.get('source_document') or '—'} p.{i.get('source_page') or '—'}", st["cell"]),
                _p("Approved" if (is_approved or i.get("approved")) else "Draft", st["cell"]),
            ])
        story.append(_styled_table(rows, [usable_w * w for w in (0.14, 0.16, 0.14, 0.08, 0.13, 0.10, 0.16, 0.09)]))

    def _add_ext():
        story.append(Paragraph("Extracted Engineering Parameters & Source Evidence", st["h2"]))
        if not extracted:
            story.append(Paragraph("No extracted parameters.", st["body"]))
            return
        rows = [[
            _p("Document", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Value", st["cell_hdr"]),
            _p("Unit", st["cell_hdr"]), _p("SI Value", st["cell_hdr"]), _p("Confidence", st["cell_hdr"]),
            _p("Review Status", st["cell_hdr"]), _p("Source Evidence", st["cell_hdr"]),
        ]]
        for p in extracted:
            nv = p.get("normalized_value")
            nu = p.get("normalized_unit") or ""
            rows.append([
                _p(p.get("document_filename"), st["cell"]),
                _p(p.get("parameter_name"), st["cell_bold"]),
                _p(p.get("original_value") or p.get("value"), st["cell"]),
                _p(p.get("original_unit") or "—", st["cell"]),
                _p(f"{nv} {nu}".strip() if nv is not None else "—", st["cell"]),
                _p(f"{int(float(p.get('confidence_score', 0)) * 100)}%", st["cell"]),
                _p(p.get("review_status"), st["cell"]),
                _p(f"p.{p.get('page_number', 1)} | {(p.get('snippet') or '')[:90]}", st["cell"]),
            ])
        story.append(_styled_table(rows, [usable_w * w for w in (0.14, 0.14, 0.11, 0.07, 0.11, 0.08, 0.11, 0.24)]))

    def _add_val():
        story.append(Paragraph("Deterministic Engineering Validation", st["h2"]))
        if not val_issues:
            story.append(Paragraph("All deterministic engineering checks passed.", st["body"]))
            return
        rows = [[_p("Rule ID", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Severity", st["cell_hdr"]), _p("Inputs", st["cell_hdr"]), _p("Explanation", st["cell_hdr"])]]
        for v in val_issues:
            rows.append([
                _p(v.get("rule_id"), st["cell_bold"]),
                _p(v.get("parameter_key"), st["cell"]),
                _p(v.get("severity"), st["cell"]),
                _p(v.get("input_values") or "—", st["cell"]),
                _p(v.get("explanation"), st["cell"]),
            ])
        story.append(_styled_table(rows, [usable_w * w for w in (0.14, 0.18, 0.12, 0.22, 0.34)]))

    def _add_tbe():
        story.append(Paragraph("Vendor Technical Bid Evaluation (TBE)", st["h2"]))
        if not comp_results:
            story.append(Paragraph("No vendor comparison executed yet.", st["body"]))
            return
        if ranking:
            r_rows = [[_p("Rank", st["cell_hdr"]), _p("Vendor", st["cell_hdr"]), _p("Weighted Score", st["cell_hdr"]), _p("Hard Fail", st["cell_hdr"]), _p("Compliant", st["cell_hdr"]), _p("Deviating", st["cell_hdr"]), _p("Missing", st["cell_hdr"])]]
            for idx, rk in enumerate(ranking, start=1):
                cnts = rk.get("counts", {})
                r_rows.append([
                    _p(f"#{idx}", st["cell_bold"]), _p(rk.get("vendor_name"), st["cell_bold"]),
                    _p(f"{rk.get('score_pct')}% ({rk.get('awarded')}/{rk.get('max_score')})", st["cell"]),
                    _p("Yes" if rk.get("hard_failed") else "No", st["cell"]),
                    _p(cnts.get("Compliant", 0), st["cell"]), _p(cnts.get("Deviating", 0), st["cell"]), _p(cnts.get("Missing", 0), st["cell"]),
                ])
            story.append(_styled_table(r_rows, [usable_w * w for w in (0.08, 0.24, 0.20, 0.12, 0.12, 0.12, 0.12)]))
            story.append(Spacer(1, 5 * mm))
        c_rows = [[_p("Vendor", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Required", st["cell_hdr"]), _p("Offered", st["cell_hdr"]), _p("Status", st["cell_hdr"]), _p("Deviation", st["cell_hdr"]), _p("Explanation", st["cell_hdr"])]]
        for c in comp_results:
            c_rows.append([
                _p(c.get("vendor_name"), st["cell_bold"]), _p(c.get("parameter_name"), st["cell_bold"]),
                _p(c.get("required_value"), st["cell"]), _p(c.get("offered_value") or "Not Specified", st["cell"]),
                _p(c.get("status"), st["cell"]), _p(c.get("deviation_type") or "—", st["cell"]), _p(c.get("explanation") or "—", st["cell"]),
            ])
        story.append(_styled_table(c_rows, [usable_w * w for w in (0.12, 0.14, 0.13, 0.13, 0.11, 0.10, 0.27)]))

    def _add_devs():
        story.append(Paragraph("Vendor Deviation Register", st["h2"]))
        if not deviations:
            story.append(Paragraph("No deviations recorded.", st["body"]))
            return
        rows = [[_p("Vendor", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Severity", st["cell_hdr"]), _p("Description", st["cell_hdr"])]]
        for d in deviations:
            rows.append([_p(d.get("vendor_name"), st["cell_bold"]), _p(d.get("parameter_name"), st["cell_bold"]), _p(d.get("severity"), st["cell"]), _p(d.get("description"), st["cell"])])
        story.append(_styled_table(rows, [usable_w * w for w in (0.18, 0.20, 0.14, 0.48)]))

    def _add_clars():
        story.append(Paragraph("Vendor Clarification Questions", st["h2"]))
        if not clarifications:
            story.append(Paragraph("No clarification questions generated.", st["body"]))
            return
        rows = [[_p("Vendor", st["cell_hdr"]), _p("Parameter", st["cell_hdr"]), _p("Requirement", st["cell_hdr"]), _p("Submitted", st["cell_hdr"]), _p("Question", st["cell_hdr"]), _p("Status", st["cell_hdr"])]]
        for q in clarifications:
            rows.append([_p(q.get("vendor_name"), st["cell_bold"]), _p(q.get("parameter_name"), st["cell_bold"]), _p(q.get("original_requirement"), st["cell"]), _p(q.get("submitted_value") or "Not Submitted", st["cell"]), _p(q.get("suggested_question"), st["cell"]), _p(q.get("review_status") or "Draft", st["cell"])])
        story.append(_styled_table(rows, [usable_w * w for w in (0.12, 0.14, 0.14, 0.14, 0.36, 0.10)]))

    if report_type == "mds":
        _add_mds()
    elif report_type == "extracted_data":
        _add_ext()
    elif report_type == "validation":
        _add_val()
    elif report_type in ("tbe", "vendor_comparison"):
        _add_mds()
        story.append(PageBreak())
        _add_tbe()
        story.append(PageBreak())
        _add_devs()
        story.append(Spacer(1, 5 * mm))
        _add_clars()
    elif report_type == "deviations":
        _add_devs()
    elif report_type == "clarifications":
        _add_clars()
    elif report_type == "complete":
        _add_mds()
        story.append(PageBreak())
        _add_ext()
        story.append(PageBreak())
        _add_val()
        story.append(PageBreak())
        _add_tbe()
        story.append(PageBreak())
        _add_devs()
        story.append(Spacer(1, 5 * mm))
        _add_clars()

    buf = io.BytesIO()
    pdf_doc = SimpleDocTemplate(
        buf, pagesize=pagesize, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=title, author="EngiAI 3.0",
    )
    footer_meta = {"title": title, "project_code": project_code, "doc_no": doc_no, "timestamp": now_str}
    pdf_doc.build(story, canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, footer_meta=footer_meta, **kwargs))
    return buf.getvalue()
