# EngiAI 3.0 — Prioritized Fix Plan (Top 20 Actionable Fixes)

| Priority | Severity | Target | Fix Description |
|---|---|---|---|
| 1 | **Critical** | `backend/app/api/v1/auth.py` | Restrict `POST /auth/register` so self-registration defaults to `"Viewer"` or `"Mechanical Engineer"` and rejects `"Administrator"` / `"Lead Engineer"` without admin authorization. |
| 2 | **Critical** | `backend/app/api/v1/documents.py`, `procurement.py`, `frontend/src/app/app/` | Add `Depends(get_current_user)` to `GET /documents/{id}/file` and `GET /projects/{id}/reports/{type}/pdf`; update frontend to fetch blobs with `Authorization: Bearer` headers instead of raw `<a href>`. |
| 3 | **High** | `backend/app/api/v1/{projects,documents,engineering,procurement}.py` | Enforce `organization_id` / `ProjectMember` ownership checks on all `/projects/{project_id}/*` and `/dashboard/metrics` queries. |
| 4 | **High** | `backend/app/core/config.py` | Remove hardcoded fallback `JWT_SECRET_KEY` in non-dev environments and fail fast at startup if `JWT_SECRET_KEY` is unset in production. |
| 5 | **High** | `backend/` | Initialize Alembic (`alembic.ini` + `alembic/`) for versioned PostgreSQL/SQLite migrations instead of relying solely on `Base.metadata.create_all()`. |
| 6 | **High** | `backend/app/api/v1/procurement.py` | Replace `params[:6]` / `issues[:5]` truncation in `query_engineering_assistant` with full-project parameter/evidence retrieval and log/surface OpenAI API errors explicitly. |
| 7 | **Medium** | `frontend/src/app/app/reports/page.tsx` | Align catalog document numbers with backend `ENGIAI-${project.code}-${report_type.upper()}-001` and support unified `"complete"` report JSON preview. |
| 8 | **Medium** | `backend/engiai3.db` | Remove legacy placeholder vendor `(id=6, project_id=4, name='Vendor OFFER')` via safe cleanup script/endpoint. |
| 9 | **Medium** | `backend/app/api/v1/engineering.py` | Require explicit user confirmation or surface a warning flag when `generate_mds_from_extractions` falls back to unapproved parameters. |
| 10 | **Medium** | `backend/app/services/validation.py` | Expand `DEFAULT_REQUIRED_KEYS` to cover the full 20-field centrifugal pump PDS/MDS baseline. |
| 11 | **Medium** | `backend/app/services/tbe.py` | Reconcile or auto-mark prior `"Reviewed"`/`"Sent"` clarification questions as `"Resolved"` when a subsequent TBE run classifies the parameter as `"Compliant"`. |
| 12 | **Medium** | `backend/app/api/v1/auth.py` | Add `/auth/logout` (refresh token revocation), password strength validation, and login rate limiting. |
| 13 | **Medium** | `frontend/src/lib/api.ts` | Migrate JWT storage from `localStorage` to `HttpOnly; Secure; SameSite=Lax` cookies to mitigate XSS token theft. |
| 14 | **Medium** | `frontend/src/app/`, `src/lib/api.ts` | Add `error.tsx`, `loading.tsx`, custom `not-found.tsx`, `/app/settings` profile page, and replace `window.location.href = "/login"` with Next.js router navigation. |
| 15 | **Medium** | `backend/app/main.py`, `database.py` | Add `/health` DB + Redis/Celery readiness checks and tune SQLAlchemy connection pool settings for PostgreSQL. |
| 16 | **Low** | `frontend/` | Add Vitest unit tests and Playwright E2E smoke tests covering login, upload, review, MDS approval, TBE, and report download. |
| 17 | **Low** | `.github/workflows/` | Add CI workflow running `pytest`, `tsc --noEmit`, `eslint`, and `next build` on every PR. |
| 18 | **Low** | `frontend/src/app/` | Add `sitemap.ts` and `robots.ts` for public marketing routes. |
| 19 | **Low** | `backend/app/services/{units,tbe}.py` | Expose `tolerance_pct` and `npsh_margin_min` in `ScoringProfile` UI and expand `PHYSICAL_MEASUREMENT_KEYS` for additional process units. |
| 20 | **Low** | `backend/app/main.py`, `config.py` | Guard `seed_initial_data()` behind an explicit `ENABLE_DEMO_SEED` flag and restrict `CORS_ORIGINS`/methods/headers in production. |
