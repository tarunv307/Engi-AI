# EngiAI 3.0 — File & Directory Inventory

**Audit Date:** 2026-12-01  
**Project Root:** `/Users/tarun.v/Engi AI/EngiAI-3.0`  
**Git HEAD:** `993cad9`

## 1. Summary Counts
- **Total tracked/source files inventoried (excluding `node_modules`, `.next`, `venv`, `__pycache__`, `.pytest_cache`, `storage`, `.git`):** **83 files**
- **Directory disk usage:**
  - `frontend/node_modules`: `837M`
  - `frontend/.next`: `574M`
  - `backend/venv`: `653M`
  - `backend/storage`: `1.5M`

## 2. Root Files (4)
- `.env.example`
- `.gitignore`
- `README.md`
- `docker-compose.yml`

## 3. Backend Files (25)
- `.env` *(local environment file; gitignored; contains API keys & DB URI)*
- `Dockerfile`
- `requirements.txt`
- `engiai3.db` *(local SQLite database)*
- `tests/test_engiai3.py`
- `app/__init__.py`
- `app/main.py`
- `app/core/config.py`
- `app/core/database.py`
- `app/core/security.py`
- `app/models/__init__.py`
- `app/api/v1/auth.py`
- `app/api/v1/documents.py`
- `app/api/v1/engineering.py`
- `app/api/v1/procurement.py`
- `app/api/v1/projects.py`
- `app/services/extraction.py`
- `app/services/pdf_reports.py`
- `app/services/pipeline.py`
- `app/services/tbe.py`
- `app/services/units.py`
- `app/services/validation.py`
- `app/workers/celery_app.py`

## 4. Frontend Files (54)
- **Config & Docs (7):** `.gitignore`, `AGENTS.md`, `Dockerfile`, `README.md`, `components.json`, `eslint.config.mjs`, `next-env.d.ts`, `next.config.ts`, `package-lock.json`, `package.json`, `postcss.config.mjs`, `tsconfig.json`, `tsconfig.tsbuildinfo` *(13 files)*
- **Public Assets (7):** `public/favicon.ico`, `public/file.svg`, `public/globe.svg`, `public/next.svg`, `public/vercel.svg`, `public/window.svg`, `public/models/centrifugal-pump/pump-assembly.glb`
- **Lib & Components (18):**
  - `src/lib/api.ts`, `src/lib/useProjectId.ts`, `src/lib/utils.ts`
  - `src/components/MarketingDetail.tsx`, `src/components/PublicFooter.tsx`, `src/components/PublicNav.tsx`, `src/components/PumpExperience3D.tsx`
  - `src/components/ui/{alert,badge,button,card,dialog,input,label,progress,select,separator,table,tabs,tooltip}.tsx` *(13 UI primitives; check exact count — 13 shadcn/ui files)*
- **App Router Pages & Layouts (22):**
  - Root & Public: `src/app/{globals.css,layout.tsx,page.tsx}`, `src/app/about/page.tsx`, `src/app/login/page.tsx`, `src/app/product/page.tsx`, `src/app/register/page.tsx`, `src/app/security/page.tsx`
  - Capabilities: `src/app/capabilities/{document-intelligence,mds,validation,vendor-evaluation}/page.tsx`
  - Authenticated Workspace (`/app`): `src/app/app/{layout.tsx,page.tsx,assistant/page.tsx,audit/page.tsx,documents/page.tsx,mds/page.tsx,projects/page.tsx,reports/page.tsx,review/page.tsx,validation/page.tsx,vendors/page.tsx}`

## 5. Missing Expected Infrastructure / Files
- **Database Migrations:** No `alembic.ini` or `backend/alembic/` directory; schema creation relies solely on `Base.metadata.create_all(bind=engine)` in `backend/app/main.py:11`.
- **CI/CD:** No `.github/workflows/` pipeline definitions.
- **Next.js App Router Conventions:** No custom `not-found.tsx`, `error.tsx`, `loading.tsx`, `robots.ts`, or `sitemap.ts` in `frontend/src/app/`.
- **Frontend Test Suite:** No Playwright/Cypress/Vitest/Jest test files or test scripts in `frontend/package.json`.
- **User Account / Settings Pages:** No `/app/settings` or `/app/profile` page exists.
