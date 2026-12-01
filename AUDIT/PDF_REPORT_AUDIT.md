# EngiAI 3.0 — PDF & Report Generation Audit

**Scope:** `app/services/pdf_reports.py`, `app/api/v1/procurement.py`, `frontend/src/app/app/reports/page.tsx`

## 1. Report Types Supported (8)
Defined in `REPORT_TITLES` (`pdf_reports.py:47-56`):
1. `mds` — Mechanical Data Sheet (MDS)
2. `extracted_data` — Engineering Document Extraction Report
3. `validation` — Engineering Validation Report
4. `vendor_comparison` — Vendor Technical Comparison Report
5. `tbe` — Vendor Technical Bid Evaluation (TBE) Report
6. `deviations` — Vendor Deviation Register
7. `clarifications` — Vendor Clarification Questions Report
8. `complete` — Complete Project Engineering & Procurement Report

## 2. PDF Layout & Features
- Built with ReportLab (`SimpleDocTemplate`, `NumberedCanvas` at `pdf_reports.py:59-100`).
- Includes `Page X of Y` footers, header rule on content pages, styled tables (`_styled_table`), and landscape layout support for wide TBE tables (`pdf_reports.py:420-442`).
- Verified in `tests/test_engiai3.py::test_auto_classification_process_all_and_reports` (generates valid PDF bytes starting with `%PDF`).

## 3. Observed Report Issues

| Severity | File / Line | Finding |
|---|---|---|
| **Critical** | `app/api/v1/procurement.py:482-488` | `GET /api/v1/projects/{project_id}/reports/{report_type}/pdf` has no authentication dependency (`deps=['get_db']`), exposing all project engineering & vendor TBE PDFs without a JWT token. |
| **Medium** | `frontend/src/app/app/reports/page.tsx:166` | Frontend displays `ENGIAI-PRJ${projectId}-${rt.id.toUpperCase()}-001` in the catalog table, which mismatches the backend PDF header document number (`ENGIAI-${project.code}-${report_type.upper()}-001`). |
| **Medium** | `frontend/src/app/app/reports/page.tsx:40` | When `selectedType === "complete"`, the JSON preview table fetches `tbe` instead of a unified `complete` JSON summary. |
| **Low** | `app/services/pdf_reports.py` | No visual charts (e.g., vendor score bar chart) or digital signature block image support in generated PDFs; tables only. |
