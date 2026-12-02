from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import analyses, auth, documents, engineering, procurement, projects, temporary
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, check_database_health, engine
from app.core.security import hash_password
from app.models import EngineeringRule, MDSTemplate, Organization, Project, Role, User

settings = get_settings()
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="EngiAI 3.0 API",
    description="Enterprise AI-Powered Engineering Data Assistant for Centrifugal Pump Procurement & TBE",
    version="3.0.0",
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(projects.router, prefix=settings.API_V1_PREFIX)
app.include_router(documents.router, prefix=settings.API_V1_PREFIX)
app.include_router(engineering.router, prefix=settings.API_V1_PREFIX)
app.include_router(procurement.router, prefix=settings.API_V1_PREFIX)
app.include_router(temporary.router, prefix=settings.API_V1_PREFIX)
app.include_router(analyses.router, prefix=settings.API_V1_PREFIX)


def seed_initial_data():
    db = SessionLocal()
    try:
        for rname in ["Administrator", "Lead Engineer", "Mechanical Engineer", "Reviewer", "Procurement Officer", "Viewer"]:
            if not db.query(Role).filter(Role.name == rname).first():
                db.add(Role(name=rname, description=f"{rname} role"))

        org = db.query(Organization).filter(Organization.slug == "engiai-demo").first()
        if not org:
            org = Organization(name="EngiAI Demo Engineering", slug="engiai-demo")
            db.add(org)
            db.flush()

        if not db.query(User).filter(User.email == "lead@engiai.io").first():
            db.add(
                User(
                    organization_id=org.id,
                    email="lead@engiai.io",
                    full_name="Alex Mercer (Lead Engineer)",
                    hashed_password=hash_password("EngiAI@2026"),
                    role_name="Lead Engineer",
                    is_active=True,
                )
            )

        if not db.query(Project).filter(Project.code == "PRJ-P101").first():
            db.add(
                Project(
                    organization_id=org.id,
                    code="PRJ-P101",
                    name="Crude Charge Centrifugal Pump Package (P-101A/B)",
                    description="Centrifugal pump procurement package with PDS-to-MDS validation and multi-vendor TBE.",
                    equipment_type="Centrifugal Pump",
                    applicable_code="API 610 (Configurable)",
                )
            )

        if not db.query(EngineeringRule).filter(EngineeringRule.rule_code == "RULE_FLOW_POS").first():
            db.add(
                EngineeringRule(
                    rule_code="RULE_FLOW_POS",
                    parameter_key="flow_rate",
                    rule_type="range",
                    min_value=0.1,
                    max_value=50000.0,
                    expected_unit="L/s",
                    rule_version="1.0",
                )
            )

        if not db.query(MDSTemplate).filter(MDSTemplate.name == "Centrifugal Pump Standard MDS").first():
            db.add(
                MDSTemplate(
                    name="Centrifugal Pump Standard MDS",
                    equipment_type="Centrifugal Pump",
                    fields_json=[
                        {"group": "Operating Conditions", "key": "flow_rate", "name": "Flow Rate (Rated)"},
                        {"group": "Operating Conditions", "key": "differential_head", "name": "Differential Head"},
                        {"group": "Operating Conditions", "key": "discharge_pressure", "name": "Discharge Pressure"},
                        {"group": "Materials & Construction", "key": "casing_material", "name": "Casing Material"},
                        {"group": "Materials & Construction", "key": "impeller_material", "name": "Impeller Material"},
                    ],
                )
            )
        db.commit()
    finally:
        db.close()


if settings.ENABLE_DEMO_SEED:
    seed_initial_data()


@app.get("/health")
def health():
    db_health = check_database_health()
    api_key = (settings.OPENAI_API_KEY or "").strip()
    openai_configured = bool(api_key and not api_key.startswith("sk-your-"))
    return {
        "status": "ok" if db_health["status"] == "ok" else "degraded",
        "service": "EngiAI 3.0",
        "environment": settings.ENVIRONMENT,
        "database": db_health,
        "openai_configured": openai_configured,
        "openai_model": settings.OPENAI_MODEL,
    }
