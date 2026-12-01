from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles, verify_project_access
from app.models import (
    AuditEvent,
    ClarificationQuestion,
    ComparisonRun,
    DeviationRegister,
    Document,
    Equipment,
    ExtractedParameter,
    MDSVersion,
    ProcessingJob,
    Project,
    User,
    ValidationIssue,
)

router = APIRouter(tags=["Projects & Dashboard"])


class ProjectCreate(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    equipment_type: str = "Centrifugal Pump"
    applicable_code: str = "API 610 (Configurable)"


class EquipmentCreate(BaseModel):
    tag: str
    name: str
    category: str = "Centrifugal Pump"
    design_code: Optional[str] = "API 610"


@router.get("/dashboard/metrics")
def get_dashboard_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_proj_q = db.query(Project.id)
    if current_user.organization_id is not None:
        org_proj_q = org_proj_q.filter(Project.organization_id == current_user.organization_id)
    org_project_ids = [r[0] for r in org_proj_q.all()] or [-1]

    active_projects = db.query(Project).filter(Project.id.in_(org_project_ids), Project.status == "Active").count()
    uploaded_documents = db.query(Document).filter(Document.project_id.in_(org_project_ids)).count()
    pending_jobs = db.query(ProcessingJob).filter(ProcessingJob.project_id.in_(org_project_ids), ProcessingJob.status.in_(["Queued", "Running"])).count()
    failed_jobs = db.query(ProcessingJob).filter(ProcessingJob.project_id.in_(org_project_ids), ProcessingJob.status == "Failed").count()
    extracted_parameters = db.query(ExtractedParameter).filter(ExtractedParameter.project_id.in_(org_project_ids)).count()
    missing_parameters = db.query(ValidationIssue).filter(ValidationIssue.project_id.in_(org_project_ids), ValidationIssue.severity == "Missing", ValidationIssue.overridden.is_(False)).count()
    conflicting_parameters = db.query(ValidationIssue).filter(ValidationIssue.project_id.in_(org_project_ids), ValidationIssue.severity == "Conflict", ValidationIssue.overridden.is_(False)).count()
    pending_reviews = db.query(ExtractedParameter).filter(ExtractedParameter.project_id.in_(org_project_ids), ExtractedParameter.review_status.in_(["Pending", "Needs Review"])).count()
    approved_mds = db.query(MDSVersion).filter(MDSVersion.project_id.in_(org_project_ids), MDSVersion.status.in_(["Approved", "Locked"])).count()
    active_comparisons = db.query(ComparisonRun).filter(ComparisonRun.project_id.in_(org_project_ids)).count()
    deviations = db.query(DeviationRegister).filter(DeviationRegister.project_id.in_(org_project_ids)).count()
    pending_clarifications = db.query(ClarificationQuestion).filter(ClarificationQuestion.project_id.in_(org_project_ids), ClarificationQuestion.review_status == "Pending").count()

    recent_events = (
        db.query(AuditEvent)
        .filter((AuditEvent.project_id.in_(org_project_ids)) | (AuditEvent.actor_id == current_user.id))
        .order_by(AuditEvent.created_at.desc())
        .limit(10)
        .all()
    )

    validation_distribution = [
        {"name": "Valid", "value": db.query(ExtractedParameter).filter(ExtractedParameter.project_id.in_(org_project_ids), ExtractedParameter.validation_status == "Valid").count()},
        {"name": "Conflict", "value": conflicting_parameters},
        {"name": "Missing", "value": missing_parameters},
        {"name": "Needs Review", "value": pending_reviews},
    ]

    return {
        "metrics": {
            "active_projects": active_projects,
            "uploaded_documents": uploaded_documents,
            "processing_jobs": pending_jobs,
            "failed_jobs": failed_jobs,
            "extracted_parameters": extracted_parameters,
            "missing_parameters": missing_parameters,
            "conflicting_parameters": conflicting_parameters,
            "pending_reviews": pending_reviews,
            "approved_mds": approved_mds,
            "active_comparisons": active_comparisons,
            "deviations": deviations,
            "pending_clarifications": pending_clarifications,
        },
        "validation_distribution": validation_distribution,
        "recent_activity": [
            {
                "id": e.id,
                "action": e.action,
                "actor_email": e.actor_email or "system",
                "actor_role": e.actor_role or "System",
                "details": e.details,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
    }


@router.get("/projects")
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Project)
    if current_user.organization_id is not None:
        q = q.filter(Project.organization_id == current_user.organization_id)
    projects = q.order_by(Project.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "description": p.description,
            "equipment_type": p.equipment_type,
            "applicable_code": p.applicable_code,
            "status": p.status,
            "created_at": p.created_at.isoformat(),
        }
        for p in projects
    ]


@router.post("/projects")
def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer"])),
    db: Session = Depends(get_db),
):
    if db.query(Project).filter(Project.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Project code already exists")
    proj = Project(
        organization_id=current_user.organization_id,
        code=payload.code,
        name=payload.name,
        description=payload.description,
        equipment_type=payload.equipment_type,
        applicable_code=payload.applicable_code,
        created_by_id=current_user.id,
    )
    db.add(proj)
    db.flush()
    db.add(
        AuditEvent(
            project_id=proj.id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="PROJECT_CREATED",
            entity_type="Project",
            entity_id=proj.id,
            details=f"Created project {proj.code}: {proj.name}",
        )
    )
    db.commit()
    db.refresh(proj)
    return proj


@router.post("/projects/{project_id}/equipment")
def add_equipment(
    project_id: int,
    payload: EquipmentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    eq = Equipment(
        project_id=project_id,
        tag=payload.tag,
        name=payload.name,
        category=payload.category,
        design_code=payload.design_code,
    )
    db.add(eq)
    db.commit()
    db.refresh(eq)
    return eq


@router.get("/audit-events")
def list_audit_events(
    project_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AuditEvent)
    if project_id:
        verify_project_access(db, project_id, current_user)
        q = q.filter(AuditEvent.project_id == project_id)
    elif current_user.organization_id is not None:
        org_pids = [r[0] for r in db.query(Project.id).filter(Project.organization_id == current_user.organization_id).all()] or [-1]
        q = q.filter((AuditEvent.project_id.in_(org_pids)) | (AuditEvent.actor_id == current_user.id))
    events = q.order_by(AuditEvent.created_at.desc()).limit(50).all()
    return [
        {
            "id": e.id,
            "project_id": e.project_id,
            "action": e.action,
            "actor_email": e.actor_email,
            "actor_role": e.actor_role,
            "details": e.details,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]
