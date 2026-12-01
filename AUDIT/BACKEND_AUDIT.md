# EngiAI 3.0 — Backend Audit

**Framework:** FastAPI (`app.main:app`, version `3.0.0`)  
**Total Endpoints:** **44** (1 `/health` + 43 `/api/v1/*` routes across 5 routers)

## 1. Router & Endpoint Inventory
- **`auth.py` (5 routes):** `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`, `GET /auth/users`
- **`projects.py` (5 routes):** `GET /dashboard/metrics`, `GET /projects`, `POST /projects`, `POST /projects/{project_id}/equipment`, `GET /audit-events`
- **`documents.py` (13 routes):** `POST /documents/upload`, `PATCH /documents/{document_id}/category`, `DELETE /documents/{document_id}`, `POST /projects/{project_id}/process-all`, `POST /documents/{document_id}/process`, `GET /jobs/{job_id}`, `GET /projects/{project_id}/documents`, `GET /projects/{project_id}/extractions`, `GET /projects/{project_id}/completeness`, `GET /documents/{document_id}/file`, `GET /documents/{document_id}/pages`, `GET /documents/{document_id}/extractions`, `PATCH /extractions/{parameter_id}`
- **`engineering.py` (9 routes):** `POST /validations/run/{project_id}`, `GET /projects/{project_id}/validations`, `POST /validations/issues/{issue_id}/override`, `GET /mds/{project_id}/readiness`, `POST /mds/{project_id}/generate`, `GET /mds/{project_id}`, `PUT /mds/{project_id}/items`, `GET /mds/{project_id}/export/csv`, `POST /mds/{project_id}/approve`
- **`procurement.py` (11 routes):** `GET /projects/{project_id}/vendors`, `POST /vendors`, `PATCH /vendors/{vendor_id}`, `DELETE /vendors/{vendor_id}`, `POST /comparisons/run/{project_id}`, `GET /comparisons/{project_id}/latest`, `GET /projects/{project_id}/clarifications`, `PATCH /clarifications/{question_id}`, `POST /assistant/query`, `GET /projects/{project_id}/reports/{report_type}`, `GET /projects/{project_id}/reports/{report_type}/pdf`

## 2. Observed Backend Issues

| Severity | File / Symbol | Finding |
|---|---|---|
| **Critical** | `app/api/v1/auth.py:46-52` (`register`) | Public `/auth/register` endpoint accepts `role_name` from the client payload and permits self-registration as `"Administrator"` or `"Lead Engineer"` without admin approval. |
| **Critical** | `app/api/v1/documents.py` (`download_original_document`), `app/api/v1/procurement.py:482` (`download_project_report_pdf`) | Both endpoints lack `Depends(get_current_user)` (`deps=['get_db']` only), allowing unauthenticated access to uploaded project documents and generated PDF reports by guessing integer IDs. |
| **High** | `app/api/v1/projects.py` & project-scoped routes | Multi-tenant organization isolation (`organization_id`) is not enforced on `GET /dashboard/metrics`, `GET /projects`, or `/projects/{project_id}/*` endpoints; any authenticated user can query any project ID. |
| **High** | `app/api/v1/procurement.py:312-324` (`query_engineering_assistant`) | AI Assistant context retrieval only inspects `params[:6]`, `issues[:5]`, and `deviating[:5]` via naive keyword matching rather than searching all extracted parameters or using semantic/BM25 retrieval. Silently swallows OpenAI exceptions (`except Exception: pass` at line 346). |
| **Medium** | `app/api/v1/auth.py` | Missing `/auth/logout` (token revocation/blocklist) and password reset endpoints. |
| **Medium** | `app/workers/celery_app.py` | Celery worker is defined (`process_document_task`), but `documents.py` processing endpoints should be verified under Redis-absent fallback vs async worker deployment; no worker health check exists in `/health`. |
| **Low** | `app/core/config.py:10,28` | `CORS_ORIGINS` defaults only to `http://localhost:3000`; `DATABASE_URL` defaults to local SQLite `sqlite:///./engiai3.db`. |
