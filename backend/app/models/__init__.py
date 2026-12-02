from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    slug = Column(String(100), nullable=False, unique=True)
    created_at = Column(DateTime, default=utc_now)


class Role(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(60), nullable=False, unique=True)
    description = Column(String(255), nullable=True)


class Permission(Base):
    __tablename__ = "permissions"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(100), nullable=False, unique=True)
    role_name = Column(String(60), nullable=False, index=True)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    full_name = Column(String(200), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role_name = Column(String(60), nullable=False, default="Mechanical Engineer")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    code = Column(String(60), nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    equipment_type = Column(String(100), nullable=False, default="Centrifugal Pump")
    applicable_code = Column(String(100), nullable=False, default="API 610 (Configurable)")
    status = Column(String(50), nullable=False, default="Active")  # Active, Archived
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class ProjectMember(Base):
    __tablename__ = "project_members"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    project_role = Column(String(60), nullable=False, default="Mechanical Engineer")
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)


class Equipment(Base):
    __tablename__ = "equipment"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    tag = Column(String(100), nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=False, default="Centrifugal Pump")
    design_code = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    category = Column(String(80), nullable=False)  # Process Data Sheet, Project Specification, MDS Template, Vendor Technical Offer, Supporting Engineering Document
    mime_type = Column(String(120), nullable=True)
    file_size = Column(Integer, nullable=False, default=0)
    sha256_hash = Column(String(64), nullable=False, index=True)
    storage_backend = Column(String(40), nullable=True)
    storage_bucket = Column(String(120), nullable=True)
    object_key = Column(String(500), nullable=True)
    storage_path = Column(String(500), nullable=False)
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=True)
    processing_status = Column(String(50), nullable=False, default="Uploaded")  # Uploaded, Queued, Processing, Completed, Failed
    page_count = Column(Integer, default=1)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    sha256_hash = Column(String(64), nullable=False)
    storage_backend = Column(String(40), nullable=True)
    storage_bucket = Column(String(120), nullable=True)
    object_key = Column(String(500), nullable=True)
    storage_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=utc_now)


class DocumentPage(Base):
    __tablename__ = "document_pages"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    sheet_name = Column(String(150), nullable=True)
    raw_text = Column(Text, nullable=True)
    tables_json = Column(JSON, nullable=True)


class ExtractedParameter(Base):
    __tablename__ = "extracted_parameters"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    parameter_key = Column(String(120), nullable=False, index=True)
    parameter_name = Column(String(200), nullable=False)
    value = Column(String(255), nullable=False)
    numeric_value = Column(Float, nullable=True)
    original_value = Column(String(255), nullable=False)
    original_unit = Column(String(60), nullable=True)
    normalized_value = Column(Float, nullable=True)
    normalized_unit = Column(String(60), nullable=True)
    notes = Column(Text, nullable=True)
    extraction_method = Column(String(60), nullable=False, default="deterministic")  # llm, deterministic, ocr, manual
    confidence_score = Column(Float, nullable=False, default=0.85)
    validation_status = Column(String(50), nullable=False, default="Pending")  # Valid, Missing, Conflict, Pending
    review_status = Column(String(50), nullable=False, default="Pending")  # Pending, Approved, Rejected, Needs Review
    engineer_comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)


class ParameterEvidence(Base):
    __tablename__ = "parameter_evidence"
    id = Column(Integer, primary_key=True, index=True)
    parameter_id = Column(Integer, ForeignKey("extracted_parameters.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    page_number = Column(Integer, nullable=False, default=1)
    sheet_name = Column(String(150), nullable=True)
    cell_reference = Column(String(40), nullable=True)
    section_name = Column(String(150), nullable=True)
    bbox_json = Column(JSON, nullable=True)  # {"x": 0.1, "y": 0.2, "w": 0.5, "h": 0.05}
    snippet = Column(Text, nullable=True)


class EngineeringRule(Base):
    __tablename__ = "engineering_rules"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    rule_code = Column(String(80), nullable=False, index=True)
    parameter_key = Column(String(120), nullable=False)
    rule_type = Column(String(60), nullable=False)  # required, numeric, range, unit_compatibility, conflict
    min_value = Column(Float, nullable=True)
    max_value = Column(Float, nullable=True)
    expected_unit = Column(String(60), nullable=True)
    rule_version = Column(String(30), nullable=False, default="1.0")
    is_active = Column(Boolean, default=True)


class ValidationRun(Base):
    __tablename__ = "validation_runs"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    triggered_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    total_checks = Column(Integer, default=0)
    passed_checks = Column(Integer, default=0)
    issue_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utc_now)


class ValidationIssue(Base):
    __tablename__ = "validation_issues"
    id = Column(Integer, primary_key=True, index=True)
    validation_run_id = Column(Integer, ForeignKey("validation_runs.id"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    rule_id = Column(String(80), nullable=False)
    rule_version = Column(String(30), nullable=False, default="1.0")
    parameter_key = Column(String(120), nullable=False)
    severity = Column(String(30), nullable=False)  # Conflict, Missing, Range, TypeError
    input_values = Column(Text, nullable=True)
    expected_criteria = Column(Text, nullable=True)
    actual_result = Column(Text, nullable=True)
    explanation = Column(Text, nullable=False)
    source_references = Column(JSON, nullable=True)
    overridden = Column(Boolean, default=False)
    override_reason = Column(Text, nullable=True)
    overridden_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class MDSTemplate(Base):
    __tablename__ = "mds_templates"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    equipment_type = Column(String(100), nullable=False, default="Centrifugal Pump")
    fields_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utc_now)


class MDSVersion(Base):
    __tablename__ = "mds_versions"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    status = Column(String(40), nullable=False, default="Draft")  # Draft, Approved, Locked
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class MDSItem(Base):
    __tablename__ = "mds_items"
    id = Column(Integer, primary_key=True, index=True)
    mds_version_id = Column(Integer, ForeignKey("mds_versions.id"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    parameter_group = Column(String(100), nullable=False, default="Operating Conditions")
    parameter_key = Column(String(120), nullable=False)
    parameter_name = Column(String(200), nullable=False)
    required_value = Column(String(255), nullable=False)
    unit = Column(String(60), nullable=True)
    normalized_value = Column(Float, nullable=True)
    normalized_unit = Column(String(60), nullable=True)
    criticality = Column(String(30), nullable=False, default="Mandatory")  # Mandatory, Desired, Optional, Informational, Illustrative
    comparison_operator = Column(String(40), nullable=False, default="TOLERANCE")  # EXACT_MATCH, MINIMUM_VALUE, MAXIMUM_VALUE, RANGE, TOLERANCE, MATERIAL_EQUIVALENCE, TEXT_MATCH, ENGINEER_REVIEW
    source_document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    source_page = Column(Integer, nullable=True, default=1)
    approved = Column(Boolean, default=False)
    engineer_comment = Column(Text, nullable=True)


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False)  # MDSVersion, ClarificationQuestion, TBEReport
    entity_id = Column(Integer, nullable=False)
    decision = Column(String(40), nullable=False)  # Approved, Rejected
    approver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approver_name = Column(String(150), nullable=False)
    approver_role = Column(String(60), nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)


class Vendor(Base):
    __tablename__ = "vendors"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    contact_name = Column(String(150), nullable=True)
    contact_email = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utc_now)


class VendorOffer(Base):
    __tablename__ = "vendor_offers"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    version_number = Column(Integer, nullable=False, default=1)
    submitted_at = Column(DateTime, default=utc_now)


class VendorParameter(Base):
    __tablename__ = "vendor_parameters"
    id = Column(Integer, primary_key=True, index=True)
    vendor_offer_id = Column(Integer, ForeignKey("vendor_offers.id"), nullable=False, index=True)
    parameter_key = Column(String(120), nullable=False)
    parameter_name = Column(String(200), nullable=False)
    offered_value = Column(String(255), nullable=False)
    unit = Column(String(60), nullable=True)
    normalized_value = Column(Float, nullable=True)
    normalized_unit = Column(String(60), nullable=True)
    source_page = Column(Integer, default=1)
    confidence_score = Column(Float, default=0.90)


class ScoringProfile(Base):
    __tablename__ = "scoring_profiles"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False, default="Standard API 610 Weighted TBE")
    mandatory_weight = Column(Float, default=3.0)
    desired_weight = Column(Float, default=2.0)
    optional_weight = Column(Float, default=1.0)
    missing_penalty = Column(Float, default=0.5)
    numeric_tolerance_pct = Column(Float, default=2.0)
    npsh_margin_min = Column(Float, default=0.5)
    hard_fail_on_mandatory_deviation = Column(Boolean, default=True)


class ComparisonRun(Base):
    __tablename__ = "comparison_runs"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    mds_version_id = Column(Integer, ForeignKey("mds_versions.id"), nullable=True)
    scoring_profile_id = Column(Integer, ForeignKey("scoring_profiles.id"), nullable=True)
    summary_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utc_now)


class ComplianceResult(Base):
    __tablename__ = "compliance_results"
    id = Column(Integer, primary_key=True, index=True)
    comparison_run_id = Column(Integer, ForeignKey("comparison_runs.id"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False)
    vendor_name = Column(String(200), nullable=False)
    parameter_key = Column(String(120), nullable=False)
    parameter_name = Column(String(200), nullable=False)
    required_value = Column(String(255), nullable=False)
    offered_value = Column(String(255), nullable=True)
    unit = Column(String(60), nullable=True)
    criticality = Column(String(30), nullable=False, default="Mandatory")
    category = Column(String(40), nullable=False, default="Technical")  # Technical | Document-Control
    status = Column(String(30), nullable=False)  # Compliant, Deviating, Unclear, Missing
    deviation_type = Column(String(30), nullable=True)  # Minor, Major, Critical
    undeclared_deviation = Column(Boolean, default=False)
    score_awarded = Column(Float, default=0.0)
    deducted_points = Column(Float, default=0.0)
    max_score = Column(Float, default=1.0)
    source_reference = Column(String(255), nullable=True)
    explanation = Column(Text, nullable=True)
    overridden = Column(Boolean, default=False)
    override_reason = Column(Text, nullable=True)


class DeviationRegister(Base):
    __tablename__ = "deviation_register"
    id = Column(Integer, primary_key=True, index=True)
    comparison_run_id = Column(Integer, ForeignKey("comparison_runs.id"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    vendor_name = Column(String(200), nullable=False)
    parameter_name = Column(String(200), nullable=False)
    severity = Column(String(30), nullable=False)
    description = Column(Text, nullable=False)


class ClarificationQuestion(Base):
    __tablename__ = "clarification_questions"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    vendor_name = Column(String(200), nullable=False)
    parameter_name = Column(String(200), nullable=False)
    original_requirement = Column(String(255), nullable=False)
    submitted_value = Column(String(255), nullable=True)
    issue_description = Column(Text, nullable=False)
    evidence_reference = Column(String(255), nullable=True)
    clarification_type = Column(String(40), nullable=False, default="Technical")  # Technical | Document-Control
    suggested_question = Column(Text, nullable=False)
    review_status = Column(String(40), nullable=False, default="Draft")  # Draft, Reviewed, Sent, Responded, Resolved, Not Applicable
    not_applicable_reason = Column(Text, nullable=True)
    latest_tbe_status = Column(String(40), nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    resolved_by_email = Column(String(255), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_explanation = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)


class TBEReport(Base):
    __tablename__ = "tbe_reports"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    comparison_run_id = Column(Integer, ForeignKey("comparison_runs.id"), nullable=False)
    title = Column(String(255), nullable=False)
    payload_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utc_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_email = Column(String(255), nullable=True)
    actor_role = Column(String(60), nullable=True)
    action = Column(String(120), nullable=False, index=True)
    entity_type = Column(String(80), nullable=True)
    entity_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utc_now)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    id = Column(String(64), primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    status = Column(String(40), nullable=False, default="Queued")  # Queued, Running, Completed, Failed
    stage = Column(String(80), nullable=False, default="Uploaded")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now)
