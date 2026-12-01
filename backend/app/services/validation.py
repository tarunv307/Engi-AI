from typing import Dict, List
from sqlalchemy.orm import Session

from app.models import (
    EngineeringRule,
    ExtractedParameter,
    ParameterEvidence,
    ValidationIssue,
    ValidationRun,
)
from app.services.units import parse_numeric

DEFAULT_REQUIRED_KEYS = [
    ("flow_rate", "Flow Rate (Rated)"),
    ("differential_head", "Differential Head"),
    ("discharge_pressure", "Discharge Pressure"),
    ("operating_temperature", "Operating Temperature"),
    ("casing_material", "Casing Material"),
]


def run_deterministic_validation(
    db: Session, project_id: int, triggered_by_id: int | None = None
) -> ValidationRun:
    """
    Deterministic engineering validation engine (separate from AI):
    - Required field checks (Missing detection)
    - Numeric type & range validation
    - Cross-document conflict detection (PDS vs Spec)
    - Duplicate parameter detection
    """
    from app.models import Document

    source_doc_ids = [
        d.id
        for d in db.query(Document)
        .filter(
            Document.project_id == project_id,
            Document.category != "Vendor Technical Offer",
        )
        .all()
    ]
    params = (
        db.query(ExtractedParameter)
        .filter(
            ExtractedParameter.project_id == project_id,
            ExtractedParameter.document_id.in_(source_doc_ids) if source_doc_ids else ExtractedParameter.project_id == project_id,
        )
        .all()
    )
    rules = (
        db.query(EngineeringRule)
        .filter(
            (EngineeringRule.project_id == project_id) | (EngineeringRule.project_id.is_(None)),
            EngineeringRule.is_active.is_(True),
        )
        .all()
    )

    run = ValidationRun(project_id=project_id, triggered_by_id=triggered_by_id)
    db.add(run)
    db.flush()

    issues: List[ValidationIssue] = []
    checks = 0

    by_key: Dict[str, List[ExtractedParameter]] = {}
    for p in params:
        by_key.setdefault(p.parameter_key, []).append(p)

    # 1. Required field checks
    for req_key, req_name in DEFAULT_REQUIRED_KEYS:
        checks += 1
        if req_key not in by_key or len(by_key[req_key]) == 0:
            issues.append(
                ValidationIssue(
                    validation_run_id=run.id,
                    project_id=project_id,
                    rule_id="RULE_REQ_001",
                    rule_version="1.0",
                    parameter_key=req_key,
                    severity="Missing",
                    input_values="None",
                    expected_criteria=f"{req_name} must be present in project documents",
                    actual_result="Missing",
                    explanation=f"Required parameter '{req_name}' was not detected in any uploaded PDS or Specification.",
                    source_references=[],
                )
            )

    # 2. Cross-document conflict & duplicate detection
    for key, items in by_key.items():
        checks += 1
        if len(items) > 1:
            # Check if normalized values or text values disagree
            norm_vals = {
                (i.normalized_value, i.normalized_unit)
                for i in items
                if i.normalized_value is not None
            }
            text_vals = {i.value.strip().lower() for i in items}
            evidences = []
            for i in items:
                ev = (
                    db.query(ParameterEvidence)
                    .filter(ParameterEvidence.parameter_id == i.id)
                    .first()
                )
                evidences.append(
                    {
                        "parameter_id": i.id,
                        "document_id": i.document_id,
                        "page": ev.page_number if ev else 1,
                        "value": f"{i.original_value} {i.original_unit or ''}".strip(),
                    }
                )

            has_conflict = (len(norm_vals) > 1) or (len(norm_vals) == 0 and len(text_vals) > 1)
            if has_conflict:
                for i in items:
                    i.validation_status = "Conflict"
                issues.append(
                    ValidationIssue(
                        validation_run_id=run.id,
                        project_id=project_id,
                        rule_id="RULE_CONFLICT_001",
                        rule_version="1.0",
                        parameter_key=key,
                        severity="Conflict",
                        input_values=", ".join(e["value"] for e in evidences),
                        expected_criteria="All project documents must agree on parameter value after unit normalization",
                        actual_result="Conflicting values across documents",
                        explanation=f"Cross-document conflict detected for '{items[0].parameter_name}'. Engineer resolution required.",
                        source_references=evidences,
                    )
                )
            else:
                for i in items:
                    i.validation_status = "Valid"
        else:
            items[0].validation_status = "Valid"

    # 3. Configurable engineering rules (range / numeric checks)
    for rule in rules:
        matching = by_key.get(rule.parameter_key, [])
        for p in matching:
            checks += 1
            val = p.normalized_value if p.normalized_value is not None else parse_numeric(p.value)
            if rule.rule_type in ("numeric", "range") and val is None:
                p.validation_status = "TypeError"
                issues.append(
                    ValidationIssue(
                        validation_run_id=run.id,
                        project_id=project_id,
                        rule_id=rule.rule_code,
                        rule_version=rule.rule_version,
                        parameter_key=p.parameter_key,
                        severity="TypeError",
                        input_values=p.value,
                        expected_criteria="Numeric value required",
                        actual_result=f"Non-numeric '{p.value}'",
                        explanation=f"Expected numeric value for {p.parameter_name}, got '{p.value}'.",
                        source_references=[{"document_id": p.document_id}],
                    )
                )
            elif rule.rule_type == "range" and val is not None:
                if (rule.min_value is not None and val < rule.min_value) or (
                    rule.max_value is not None and val > rule.max_value
                ):
                    p.validation_status = "Range"
                    issues.append(
                        ValidationIssue(
                            validation_run_id=run.id,
                            project_id=project_id,
                            rule_id=rule.rule_code,
                            rule_version=rule.rule_version,
                            parameter_key=p.parameter_key,
                            severity="Range",
                            input_values=f"{val} {p.normalized_unit or ''}",
                            expected_criteria=f"[{rule.min_value}, {rule.max_value}]",
                            actual_result=str(val),
                            explanation=f"{p.parameter_name} ({val}) is outside configured project limits [{rule.min_value}, {rule.max_value}].",
                            source_references=[{"document_id": p.document_id}],
                        )
                    )

    for issue in issues:
        db.add(issue)

    run.total_checks = checks
    run.issue_count = len(issues)
    run.passed_checks = max(0, checks - len(issues))
    db.commit()
    db.refresh(run)
    return run
