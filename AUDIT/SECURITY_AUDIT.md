# EngiAI 3.0 — Security Audit

**Note:** Per audit rules, secret values are never printed in this report; only file locations and secret types are noted.

## 1. Secrets & Configuration Hygiene
- `backend/.env` (gitignored): Contains local `OPENAI_API_KEY` and `DATABASE_URL`.
- `backend/app/core/config.py:15`: `JWT_SECRET_KEY` falls back to hardcoded string `"engiai-3-dev-secret-key-change-in-prod"` when unset in environment.
- `backend/app/main.py:48-58`: Seeds default demo credentials (`lead@engiai.io`) on startup.

## 2. Authentication, Authorization & Access Control Findings

| Severity | File / Line | Finding | Impact |
|---|---|---|---|
| **Critical** | `backend/app/api/v1/auth.py:46-68` | Public `POST /api/v1/auth/register` accepts client-supplied `role_name` from `VALID_ROLES`, allowing any anonymous user to register as `"Administrator"` or `"Lead Engineer"`. | Full RBAC bypass / privilege escalation. |
| **Critical** | `backend/app/api/v1/documents.py` (`download_original_document`), `backend/app/api/v1/procurement.py:482` (`download_project_report_pdf`) | Endpoints `/documents/{document_id}/file` and `/projects/{project_id}/reports/{report_type}/pdf` have no `get_current_user` dependency (`deps=['get_db']`). | Unauthenticated IDOR access to confidential PDS, specs, vendor bids, and TBE PDFs. |
| **High** | `backend/app/api/v1/projects.py`, `documents.py`, `engineering.py`, `procurement.py` | Missing tenant/organization (`organization_id`) and `ProjectMember` authorization checks on project-scoped endpoints. | Horizontal privilege escalation across organizations/projects. |
| **High** | `backend/app/core/config.py:15` | Hardcoded fallback `JWT_SECRET_KEY` allows token forgery if deployment omits `JWT_SECRET_KEY`. | Authentication bypass in misconfigured deployments. |
| **Medium** | `backend/app/api/v1/auth.py` | No token revocation/logout endpoint, no password complexity validation on registration, and no rate limiting on `/auth/login` or `/auth/register`. | Brute-force & stale-token risk. |
| **Medium** | `frontend/src/lib/api.ts:4-6` | Access and refresh JWTs are stored in `window.localStorage` (`engiai3_access_token`, `engiai3_refresh_token`). | Tokens are readable by any XSS payload; `HttpOnly` cookies are not used. |
| **Low** | `backend/app/core/config.py:28` | `CORS_ORIGINS` defaults to `http://localhost:3000`; `allow_methods=["*"]`, `allow_headers=["*"]` in `main.py:24-25`. | Needs strict origin allowlist in production. |
