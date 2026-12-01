# EngiAI 3.0 — Database Audit

**ORM:** SQLAlchemy (`Base.metadata.tables`)  
**Total Models / Tables:** **31**  
**Active Local Database:** `backend/engiai3.db` (SQLite)

## 1. Schema Inventory (31 Tables)
- **Identity & Tenancy:** `organizations`, `roles`, `permissions`, `users`
- **Projects & Equipment:** `projects`, `project_members`, `equipment`
- **Documents & Extraction:** `documents`, `document_versions`, `document_pages`, `extracted_parameters`, `parameter_evidence`
- **Validation & MDS:** `engineering_rules`, `validation_runs`, `validation_issues`, `mds_templates`, `mds_versions`, `mds_items`, `approval_records`
- **Vendor TBE & Procurement:** `vendors`, `vendor_offers`, `vendor_parameters`, `scoring_profiles`, `comparison_runs`, `compliance_results`, `deviation_register`, `clarification_questions`, `tbe_reports`
- **Governance & Async:** `audit_events`, `notifications`, `processing_jobs`

## 2. Live Local Database Record Counts (Read-Only Inspection)
- `users`: 3
- `projects`: 4
- `documents`: 10
- `extracted_parameters`: 97
- `mds_versions`: 2
- `mds_items`: 35
- `vendors`: 6
- `vendor_offers`: 5
- `compliance_results`: 128
- `clarification_questions`: 48
- `audit_events`: 32

## 3. Observed Database Issues

| Severity | Area | Finding |
|---|---|---|
| **High** | Migrations | No Alembic configuration (`alembic.ini` / `alembic/`) exists. Schema evolution uses `Base.metadata.create_all(bind=engine)` (`app/main.py:11`), which cannot alter existing columns/constraints in production PostgreSQL without manual DDL or data loss. |
| **Medium** | Data Hygiene | Legacy placeholder vendor record `(id=6, project_id=4, name='Vendor OFFER')` still exists in `engiai3.db` `vendors` table (excluded at runtime by `tbe.py:216` `PLACEHOLDER_VENDOR_NAMES`, but still visible in DB). |
| **Medium** | Concurrency / Prod Readiness | Default `DATABASE_URL` is SQLite (`engiai3.db`), which has single-writer locking under concurrent Celery/FastAPI writes; PostgreSQL (`psycopg2`) is configured in `database.py` via env var, but no connection pool sizing (`pool_size`, `max_overflow`) is tuned for PostgreSQL. |
| **Low** | Seed Coupling | `seed_initial_data()` in `app/main.py:35` creates demo organization, demo user (`lead@engiai.io`), and demo project (`PRJ-P101`) on startup unless guarded by environment flags. |
