# EngiAI 3.0 — Frontend Audit

**Framework:** Next.js `16.4.6` (Webpack, App Router) + React + Tailwind CSS + shadcn/ui  
**Build & Static Checks:**
- `npx tsc --noEmit`: **0 errors**
- `npm run lint`: **0 errors, 1 warning** (`src/lib/api.ts:92` `@next/next/no-location-assign-relative-destination`)
- `npm run build`: **Succeeded** (23 static pages generated)

## 1. Route Coverage (20 User-Facing Routes)
### Public & Marketing Routes (10)
1. `/` (`src/app/page.tsx`) — Landing page with 3D pump showcase (`PumpExperience3D`)
2. `/product` (`src/app/product/page.tsx`)
3. `/capabilities/document-intelligence`
4. `/capabilities/validation`
5. `/capabilities/mds`
6. `/capabilities/vendor-evaluation`
7. `/security` (`src/app/security/page.tsx`)
8. `/about` (`src/app/about/page.tsx`)
9. `/login` (`src/app/login/page.tsx`)
10. `/register` (`src/app/register/page.tsx`)

### Authenticated Workspace Routes (10)
1. `/app` (`src/app/app/page.tsx`) — Dashboard
2. `/app/projects` (`src/app/app/projects/page.tsx`) — Project Management
3. `/app/documents` (`src/app/app/documents/page.tsx`) — Document Center
4. `/app/review` (`src/app/app/review/page.tsx`) — Unified Engineering Review
5. `/app/mds` (`src/app/app/mds/page.tsx`) — Mechanical Data Sheet Workspace
6. `/app/vendors` (`src/app/app/vendors/page.tsx`) — Vendor TBE & Clarifications
7. `/app/reports` (`src/app/app/reports/page.tsx`) — Engineering Reports Center
8. `/app/assistant` (`src/app/app/assistant/page.tsx`) — AI Assistant
9. `/app/validation` (`src/app/app/validation/page.tsx`) — Validation Rules
10. `/app/audit` (`src/app/app/audit/page.tsx`) — Audit Logs

## 2. Observed Frontend Issues

| Severity | Area | File / Line | Finding |
|---|---|---|---|
| **High** | Security / Auth | `src/app/app/review/page.tsx:447`, `src/app/app/mds/page.tsx:132`, `src/app/app/vendors/page.tsx:315`, `src/app/app/reports/page.tsx:122,130,175,183` | Raw `<a href="${API_V1_URL}/...">` links are used to open/download original documents and PDF reports without sending `Authorization: Bearer` headers. This forces the backend endpoints to remain unauthenticated. |
| **Medium** | Data Consistency | `src/app/app/reports/page.tsx:166` | Report catalog table renders `ENGIAI-PRJ${projectId}-${rt.id.toUpperCase()}-001`, whereas backend PDF generation (`pdf_reports.py`) uses `ENGIAI-${project.code}-${report_type.upper()}-001`. |
| **Medium** | UX / Lint | `src/lib/api.ts:92` | Uses `window.location.href = "/login"` on token refresh failure, triggering ESLint warning `@next/next/no-location-assign-relative-destination` and causing a full page reload. |
| **Medium** | Resilience | `frontend/src/app/` | Missing `error.tsx`, `loading.tsx`, and custom `not-found.tsx` boundaries. Unhandled runtime errors fall back to default Next.js error screens. |
| **Medium** | Feature Gap | `frontend/src/app/app/` | No User Profile / Settings page, no Forgot Password / Password Reset flow, and no client-side token expiry pre-check beyond reactive 401 refresh. |
| **Low** | SEO / Meta | `frontend/src/app/` | Missing `sitemap.ts` and `robots.ts` for public marketing pages. |
| **Low** | QA | `frontend/package.json` | No automated frontend unit, component, or E2E test suite (`playwright`/`vitest`). |
