import io
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient
from app.main import app
from app.services.units import normalize_unit

client = TestClient(app)


def _auth_headers(email: str, password: str = "TestPass@123", role: str = "Lead Engineer"):
    if role == "Lead Engineer":
        login = client.post("/api/v1/auth/login", json={"email": "lead@engiai.io", "password": os.environ.get("ENGIAI_DEMO_PASS", "EngiAI@2026")})
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Test Engineer",
            "password": password,
            "role_name": role,
            "organization_name": "EngiAI Demo Engineering",
        },
    )
    if reg.status_code == 201:
        return {"Authorization": f"Bearer {reg.json()['access_token']}"}
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_unit_conversions():
    assert normalize_unit("10", "bar", parameter_key="discharge_pressure") == (1000.0, "kPa")
    assert normalize_unit("12", "bar(g)", parameter_key="discharge_pressure") == (1200.0, "kPa(g)")
    assert normalize_unit("12", "bar(a)", parameter_key="discharge_pressure") == (1200.0, "kPa(a)")
    assert normalize_unit("1.2", "bar(g)", parameter_key="suction_pressure") == (120.0, "kPa(g)")
    assert normalize_unit("150", "m³/h", parameter_key="flow_rate") == (41.6667, "L/s")
    assert normalize_unit("125", "m", parameter_key="differential_head") == (125.0, "m")
    assert normalize_unit("80", "°C", parameter_key="operating_temperature") == (353.15, "K")
    assert normalize_unit("0.95", None, parameter_key="specific_gravity") == (0.95, "dimensionless")
    assert normalize_unit("75", "%", parameter_key="minimum_efficiency") == (75.0, "%")
    assert normalize_unit("100", "hp", parameter_key="driver_power") == (74.57, "kW")

    # Categorical / identifier / material / quantity fields must NEVER be converted to numbers
    assert normalize_unit("P-101A", None, parameter_key="equipment_tag") == (None, None)
    assert normalize_unit("ENGIAI-DEMO-001", None, parameter_key="project") == (None, None)
    assert normalize_unit("PDS-P-101A-001", None, parameter_key="document_no") == (None, None)
    assert normalize_unit("ASTM A216 WCB", None, parameter_key="casing_material") == (None, None)
    assert normalize_unit("SS316", None, parameter_key="impeller_material") == (None, None)
    assert normalize_unit("1 operating + 1 standby", None, parameter_key="quantity") == (None, None)


def test_rbac_and_full_pds_to_tbe_workflow():
    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    viewer_headers = _auth_headers("viewer_test@engiai.io", role="Viewer")

    # 1. Create Project
    proj = client.post(
        "/api/v1/projects",
        headers=lead_headers,
        json={"code": f"PRJ-{int(time.time()*1000)}", "name": "API 610 Pump Test"},
    )
    assert proj.status_code == 200
    pid = proj.json()["id"]

    # Viewer cannot create project
    forbidden = client.post(
        "/api/v1/projects",
        headers=viewer_headers,
        json={"code": "PRJ-NO", "name": "Blocked"},
    )
    assert forbidden.status_code == 403

    # 2. Upload PDS (missing operating_temperature on purpose to test Missing rule)
    pds_bytes = (
        b"Flow Rate: 180 m3/hr\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 16 bar\n"
        b"Casing Material: Carbon Steel\n"
        b"Impeller Material: Stainless Steel 316\n"
    )
    up = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Process Data Sheet"},
        files={"file": ("pds.txt", io.BytesIO(pds_bytes), "text/plain")},
    )
    assert up.status_code == 200
    doc_id = up.json()["document_id"]
    assert up.json()["deduplicated"] is False

    # SHA-256 deduplication check
    dup = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Process Data Sheet"},
        files={"file": ("pds_copy.txt", io.BytesIO(pds_bytes), "text/plain")},
    )
    assert dup.status_code == 200
    assert dup.json()["deduplicated"] is True

    # 3. Trigger async processing (HTTP 202 + job_id)
    proc = client.post(f"/api/v1/documents/{doc_id}/process", headers=lead_headers)
    assert proc.status_code == 202
    assert "job_id" in proc.json()

    # Wait briefly for BackgroundTasks to finish in TestClient
    ext = client.get(f"/api/v1/documents/{doc_id}/extractions", headers=lead_headers)
    assert ext.status_code == 200
    assert len(ext.json()) >= 4

    # 4. Upload conflicting Spec (Discharge Pressure = 20 bar vs 16 bar)
    spec_bytes = b"Discharge Pressure: 20 bar\nOperating Temperature: 85 C\n"
    spec_up = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Project Specification"},
        files={"file": ("spec.txt", io.BytesIO(spec_bytes), "text/plain")},
    )
    assert spec_up.status_code == 200
    client.post(f"/api/v1/documents/{spec_up.json()['document_id']}/process", headers=lead_headers)

    val_res = client.get(f"/api/v1/projects/{pid}/validations", headers=lead_headers)
    assert val_res.status_code == 200
    severities = [i["severity"] for i in val_res.json()["issues"]]
    assert "Conflict" in severities

    # 5. Generate & Approve MDS
    gen = client.post(f"/api/v1/mds/{pid}/generate", headers=lead_headers)
    assert gen.status_code == 200
    app_mds = client.post(f"/api/v1/mds/{pid}/approve", headers=lead_headers)
    assert app_mds.status_code == 200
    assert app_mds.json()["status"] == "Locked"

    # 6. Register Vendor A (compliant) & Vendor B (deviating + missing)
    va = client.post("/api/v1/vendors", headers=lead_headers, json={"project_id": pid, "name": "Vendor A"}).json()
    vb = client.post("/api/v1/vendors", headers=lead_headers, json={"project_id": pid, "name": "Vendor B"}).json()

    va_offer = (
        b"Flow Rate: 50 L/s\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 1600 kPa\n"
        b"Casing Material: Carbon Steel\n"
        b"Impeller Material: SS316\n"
        b"Operating Temperature: 85 C\n"
    )
    vb_offer = (
        b"Flow Rate: 150 m3/hr\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 12 bar\n"
    )
    va_doc = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Vendor Technical Offer", "vendor_id": str(va["id"])},
        files={"file": ("va.txt", io.BytesIO(va_offer), "text/plain")},
    ).json()
    client.post(f"/api/v1/documents/{va_doc['document_id']}/process", headers=lead_headers)

    vb_doc = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Vendor Technical Offer", "vendor_id": str(vb["id"])},
        files={"file": ("vb.txt", io.BytesIO(vb_offer), "text/plain")},
    ).json()
    client.post(f"/api/v1/documents/{vb_doc['document_id']}/process", headers=lead_headers)

    # 7. Run TBE Comparison
    comp = client.post(f"/api/v1/comparisons/run/{pid}", headers=lead_headers)
    assert comp.status_code == 200
    data = comp.json()
    assert len(data["ranking"]) == 2
    assert data["ranking"][0]["vendor_name"] == "Vendor A"
    assert len(data["deviations"]) > 0

    # 8. Clarifications auto-generated & Assistant query
    clars = client.get(f"/api/v1/projects/{pid}/clarifications", headers=lead_headers)
    assert clars.status_code == 200
    assert len(clars.json()) > 0

    ai_res = client.post(
        "/api/v1/assistant/query",
        headers=lead_headers,
        json={"project_id": pid, "question": "Show discharge pressure evidence"},
    )
    assert ai_res.status_code == 200
    assert "retrieved_evidence" in ai_res.json()
    assert "deterministic_validation" in ai_res.json()


def test_auto_classification_process_all_and_reports():
    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    proj = client.post(
        "/api/v1/projects",
        headers=lead_headers,
        json={"code": f"PRJ-AUTO-{int(time.time()*1000)}", "name": "Unified Flow Test"},
    ).json()
    pid = proj["id"]

    # Upload PDS with category="Auto" (no pre-selection!)
    pds_bytes = b"Process Data Sheet\nFlow Rate: 120 m3/hr\nDischarge Pressure: 12 bar\n"
    up_pds = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Auto"},
        files={"file": ("pump_pds.txt", io.BytesIO(pds_bytes), "text/plain")},
    )
    assert up_pds.status_code == 200
    assert up_pds.json()["category"] == "Process Data Sheet"

    # Upload Vendor Offer with category="Auto"
    vo_bytes = b"Vendor Technical Offer - KSB\nFlow Rate: 120 m3/hr\nDischarge Pressure: 1200 kPa\n"
    up_vo = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Auto"},
        files={"file": ("ksb_quote.txt", io.BytesIO(vo_bytes), "text/plain")},
    )
    assert up_vo.status_code == 200
    assert up_vo.json()["category"] == "Vendor Technical Offer"

    # One-click Process All Documents
    proc_all = client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers)
    assert proc_all.status_code == 200
    assert all(p["extracted_count"] > 0 for p in proc_all.json()["processed"])

    # Project-wide extractions for Unified Engineering Review
    proj_ext = client.get(f"/api/v1/projects/{pid}/extractions", headers=lead_headers)
    assert proj_ext.status_code == 200
    assert len(proj_ext.json()) >= 4

    # Reports Center endpoint
    rep = client.get(f"/api/v1/projects/{pid}/reports/extracted_data", headers=lead_headers)
    assert rep.status_code == 200
    assert len(rep.json()["rows"]) >= 4


def test_real_uploaded_demo_pdfs_accuracy():
    storage_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage")
    pds_path = os.path.join(storage_dir, "8_b08f1d9c1aac4f54a3fa33f0b2849da4.pdf")
    spec_path = os.path.join(storage_dir, "8_fc35e7314c90414392c52844b261ea26.pdf")
    va_path = os.path.join(storage_dir, "8_6cb75a320f7c474881ac7a4add2e7f57.pdf")
    vb_path = os.path.join(storage_dir, "8_ce8fe6aded9c4e3f8c0c3841886f202a.pdf")

    if not all(os.path.exists(p) for p in (pds_path, spec_path, va_path, vb_path)):
        return

    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    proj = client.post(
        "/api/v1/projects",
        headers=lead_headers,
        json={"code": f"PRJ-PDF-{int(time.time()*1000)}", "name": "Real 4 PDF Accuracy Test"},
    ).json()
    pid = proj["id"]

    for fname, path in [
        ("PDS.pdf", pds_path),
        ("Spec.pdf", spec_path),
        ("Vendor_A.pdf", va_path),
        ("Vendor_B.pdf", vb_path),
    ]:
        with open(path, "rb") as f:
            up = client.post(
                "/api/v1/documents/upload",
                headers=lead_headers,
                data={"project_id": str(pid), "category": "Auto"},
                files={"file": (fname, f, "application/pdf")},
            )
            assert up.status_code == 200

    proc = client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers)
    assert proc.status_code == 200

    exts = client.get(f"/api/v1/projects/{pid}/extractions", headers=lead_headers).json()
    pds_rows = {r["parameter_key"]: r for r in exts if r["document_category"] == "Process Data Sheet"}

    assert pds_rows["flow_rate"]["numeric_value"] == 150.0
    assert pds_rows["flow_rate"]["original_unit"] == "m³/h"
    assert pds_rows["differential_head"]["numeric_value"] == 125.0
    assert pds_rows["differential_head"]["original_unit"] == "m"
    assert pds_rows["discharge_pressure"]["numeric_value"] == 12.0
    assert pds_rows["discharge_pressure"]["original_unit"] == "bar(g)"
    assert pds_rows["operating_temperature"]["numeric_value"] == 80.0
    assert pds_rows["operating_temperature"]["original_unit"] == "°C"
    assert pds_rows["specific_gravity"]["numeric_value"] == 0.95
    assert pds_rows["specific_gravity"]["notes"] == "At operating temperature"
    assert pds_rows["minimum_efficiency"]["numeric_value"] == 75.0
    assert pds_rows["minimum_efficiency"]["original_unit"] == "%"
    assert pds_rows["npsh_available"]["numeric_value"] == 5.5
    assert pds_rows["npsh_available"]["original_unit"] == "m"

    # Service and Liquid mapped separately without trailing dashes
    assert pds_rows["service"]["value"] == "Cooling water transfer"
    assert pds_rows["liquid"]["value"] == "Cooling water mixture"
    assert pds_rows["casing_material"]["value"] == "ASTM A216 WCB"
    assert pds_rows["impeller_material"]["value"] == "SS316"

    # Confidence scores vary naturally across numeric vs qualitative vs missing fields
    all_confs = {r["confidence_score"] for r in exts}
    assert len(all_confs) >= 2

    # Every extracted field has valid source reference
    for r in exts:
        assert r["evidence"]["page_number"] >= 1
        assert r["evidence"]["snippet"]

    # Completeness summary covers all 20 expected PDS fields
    comp = client.get(f"/api/v1/projects/{pid}/completeness", headers=lead_headers).json()
    assert comp["present_count"] == 20
    assert comp["completeness_pct"] == 100.0

    # Generate MDS and verify 13-column CSV export has no bogus numbers on categorical fields
    gen = client.post(f"/api/v1/mds/{pid}/generate", headers=lead_headers)
    assert gen.status_code == 200
    csv_res = client.get(f"/api/v1/mds/{pid}/export/csv", headers=lead_headers)
    assert csv_res.status_code == 200
    csv_text = csv_res.text
    assert "Group,Parameter,Required Value,Unit,Normalized Value,Normalized Unit,Source Document" in csv_text
    assert "P-101A,,," in csv_text
    assert "ASTM A216 WCB,,," in csv_text
    assert "41.6667,L/s" in csv_text

    # Generate and verify PDFs open cleanly with pymupdf
    import pymupdf
    for rtype in ("mds", "extracted_data", "validation", "complete"):
        pdf_res = client.get(f"/api/v1/projects/{pid}/reports/{rtype}/pdf", headers=lead_headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF-")
        pdf_doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
        assert len(pdf_doc) >= 2
        assert "Page 1 of" in pdf_doc[0].get_text()
        pdf_doc.close()

    # Approve MDS and run TBE against real Vendor A & Vendor B PDFs
    app_res = client.post(f"/api/v1/mds/{pid}/approve", headers=lead_headers)
    assert app_res.status_code == 200

    # Create a placeholder "Vendor OFFER" with no bid -> must NOT be ranked
    client.post("/api/v1/vendors", headers=lead_headers, json={"project_id": pid, "name": "Vendor OFFER"})

    tbe = client.post(f"/api/v1/comparisons/run/{pid}", headers=lead_headers)
    assert tbe.status_code == 200
    tbe_data = tbe.json()

    ranked_names = [r["vendor_name"] for r in tbe_data["ranking"]]
    assert "Vendor OFFER" not in ranked_names
    assert ranked_names == ["Vendor A", "Vendor B"]

    va_map = {r["parameter_key"]: r for r in tbe_data["results"] if r["vendor_name"] == "Vendor A"}
    vb_map = {r["parameter_key"]: r for r in tbe_data["results"] if r["vendor_name"] == "Vendor B"}

    # Vendor A checks
    assert va_map["operating_temperature"]["status"] == "Compliant"
    assert va_map["minimum_efficiency"]["status"] == "Compliant"  # 78% >= 75%
    assert va_map["discharge_pressure"]["status"] == "Compliant"  # 12.0 bar(g) == 12.0 bar(g)
    assert va_map["casing_material"]["status"] == "Compliant"
    assert va_map["impeller_material"]["status"] == "Compliant"
    assert va_map["npsh_available"]["status"] == "Compliant"  # NPSHa 5.5 - NPSHr 3.8 = 1.7m

    # Vendor B checks
    assert vb_map["operating_temperature"]["status"] == "Compliant"
    assert vb_map["flow_rate"]["status"] == "Deviating"  # 145 vs 150
    assert vb_map["differential_head"]["status"] == "Deviating"  # 120 vs 125
    assert vb_map["minimum_efficiency"]["status"] == "Deviating"  # 72% < 75%
    assert vb_map["npsh_available"]["status"] == "Missing"  # NPSHr Not stated

    # Re-run TBE and confirm no duplicate clarifications & no clarifications for Compliant items
    client.post(f"/api/v1/comparisons/run/{pid}", headers=lead_headers)
    clars = client.get(f"/api/v1/projects/{pid}/clarifications", headers=lead_headers).json()
    pairs = [(c["vendor_name"], c["parameter_name"]) for c in clars]
    assert len(pairs) == len(set(pairs))
    assert not any(c["vendor_name"] == "Vendor A" and c["parameter_name"] == "Minimum Efficiency" for c in clars)

    # TBE PDF opens cleanly and shows PENDING ENGINEERING APPROVAL while pending reviews exist
    tbe_pdf = client.get(f"/api/v1/projects/{pid}/reports/tbe/pdf", headers=lead_headers)
    assert tbe_pdf.status_code == 200
    assert tbe_pdf.content.startswith(b"%PDF-")
    tbe_doc = pymupdf.open(stream=tbe_pdf.content, filetype="pdf")
    assert len(tbe_doc) >= 4
    first_page_txt = tbe_doc[0].get_text()
    assert "PENDING ENGINEERING APPROVAL" in first_page_txt
    tbe_doc.close()

    # Every evaluation result links to source_reference
    for r in tbe_data["results"]:
        assert r["source_reference"]


def test_pressure_basis_not_silently_mixed():
    from app.models import MDSItem, VendorParameter
    from app.services.tbe import evaluate_vendor_parameter

    mds = MDSItem(
        parameter_key="discharge_pressure",
        parameter_name="Discharge Pressure",
        required_value="12.0",
        unit="bar(g)",
        normalized_value=1200.0,
        normalized_unit="kPa(g)",
        criticality="Mandatory",
    )
    vp_abs = VendorParameter(
        parameter_key="discharge_pressure",
        parameter_name="Discharge Pressure",
        offered_value="12.0",
        unit="bar(a)",
        normalized_value=1200.0,
        normalized_unit="kPa(a)",
        confidence_score=0.95,
    )
    status, _, _, explanation = evaluate_vendor_parameter(mds, vp_abs)
    assert status == "Deviating"
    assert "basis mismatch" in explanation.lower()


def test_security_hardening_and_health():
    # 1. Health endpoint includes database status
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"]["status"] == "ok"

    # 2. Privileged self-registration is blocked
    for bad_role in ("Administrator", "Lead Engineer"):
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"sec_{bad_role.lower().replace(' ', '_')}_{int(time.time()*1000)}@engiai.io",
                "full_name": "Blocked User",
                "password": "StrongPass@123",
                "role_name": bad_role,
            },
        )
        assert res.status_code == 403

    # 3. Unauthenticated file and PDF endpoints are blocked
    assert client.get("/api/v1/documents/1/file").status_code == 401
    assert client.get("/api/v1/projects/1/reports/mds/pdf").status_code == 401

    # 4. Cross-organization project access is blocked
    other_org_headers = _auth_headers(
        f"other_org_{int(time.time()*1000)}@other.io",
        role="Mechanical Engineer",
    )
    # Register explicitly in another org
    other_reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"isolated_{int(time.time()*1000)}@other.io",
            "full_name": "Other Org Engineer",
            "password": "StrongPass@123",
            "role_name": "Mechanical Engineer",
            "organization_name": f"Isolated Org {int(time.time()*1000)}",
        },
    )
    assert other_reg.status_code == 201
    isolated_headers = {"Authorization": f"Bearer {other_reg.json()['access_token']}"}
    assert client.get("/api/v1/projects/1/vendors", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/projects/1/documents", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/mds/1", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/mds/1/export/csv", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/comparisons/1/latest", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/projects/1/clarifications", headers=isolated_headers).status_code == 403
    assert client.get("/api/v1/projects/1/reports/mds/pdf", headers=isolated_headers).status_code == 403

    # 5. Logout works and records audit event
    assert client.post("/api/v1/auth/logout", headers=isolated_headers).status_code == 200

    # 6. Production startup fails without secure JWT_SECRET_KEY
    import subprocess
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.core.config import get_settings; get_settings.cache_clear(); get_settings()",
        ],
        env={**os.environ, "ENVIRONMENT": "production", "JWT_SECRET_KEY": ""},
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "JWT_SECRET_KEY" in (proc.stderr + proc.stdout)
    assert other_org_headers is not None


def test_clarification_lifecycle_preserves_history_across_tbe_reruns():
    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    proj = client.post(
        "/api/v1/projects",
        headers=lead_headers,
        json={"code": f"PRJ-CLR-{int(time.time()*1000)}", "name": "Clarification Lifecycle Test"},
    ).json()
    pid = proj["id"]

    # Create MDS with Flow Rate = 150 m3/h
    save = client.put(
        f"/api/v1/mds/{pid}/items",
        headers=lead_headers,
        json=[{
            "parameter_group": "Operating Conditions",
            "parameter_key": "flow_rate",
            "parameter_name": "Flow Rate (Rated)",
            "required_value": "150",
            "unit": "m³/h",
            "criticality": "Mandatory",
        }],
    )
    assert save.status_code == 200
    assert client.post(f"/api/v1/mds/{pid}/approve", headers=lead_headers).status_code == 200

    # Register vendor + upload deviating offer (140 m3/h)
    v = client.post("/api/v1/vendors", headers=lead_headers, json={"project_id": pid, "name": "Vendor Lifecycle"}).json()
    vid = v["id"]
    up1 = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Vendor Technical Offer", "vendor_id": str(vid)},
        files={"file": ("offer_r0.txt", io.BytesIO(b"Flow Rate: 140 m3/h\n"), "text/plain")},
    )
    assert up1.status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers).status_code == 200

    # Run TBE #1 -> Draft clarification created
    assert client.post(f"/api/v1/comparisons/run/{pid}", headers=lead_headers).status_code == 200
    clars = client.get(f"/api/v1/projects/{pid}/clarifications", headers=lead_headers).json()
    assert len(clars) == 1
    cid = clars[0]["id"]
    assert clars[0]["review_status"] == "Draft"
    assert clars[0]["latest_tbe_status"] == "Deviating"

    # Transition Draft -> Reviewed -> Sent -> Responded
    for st in ("Reviewed", "Sent", "Responded"):
        r = client.patch(f"/api/v1/clarifications/{cid}", headers=lead_headers, json={"review_status": st})
        assert r.status_code == 200
        assert r.json()["review_status"] == st

    # Upload revised compliant offer (150 m3/h) and re-run TBE #2
    up2 = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Vendor Technical Offer", "vendor_id": str(vid)},
        files={"file": ("offer_r1.txt", io.BytesIO(b"Flow Rate: 150 m3/h\n"), "text/plain")},
    )
    assert up2.status_code == 200
    assert client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers).status_code == 200
    assert client.post(f"/api/v1/comparisons/run/{pid}", headers=lead_headers).status_code == 200

    # Clarification must NOT be auto-resolved; review_status stays Responded while latest_tbe_status is Compliant
    clars2 = client.get(f"/api/v1/projects/{pid}/clarifications", headers=lead_headers).json()
    assert len(clars2) == 1
    assert clars2[0]["review_status"] == "Responded"
    assert clars2[0]["latest_tbe_status"] == "Compliant"

    # Resolving without explanation must fail (400)
    bad_res = client.patch(
        f"/api/v1/clarifications/{cid}",
        headers=lead_headers,
        json={"review_status": "Resolved"},
    )
    assert bad_res.status_code == 400

    # Resolving with explicit explanation succeeds and records identity, timestamp & audit event
    good_res = client.patch(
        f"/api/v1/clarifications/{cid}",
        headers=lead_headers,
        json={
            "review_status": "Resolved",
            "resolution_explanation": "Verified revised offer R1 confirms 150 m3/h rated flow.",
        },
    )
    assert good_res.status_code == 200
    body = good_res.json()
    assert body["review_status"] == "Resolved"
    assert body["resolved_by_email"] == "lead@engiai.io"
    assert body["resolved_at"] is not None
    assert "150 m3/h" in body["resolution_explanation"]

    events = client.get(f"/api/v1/audit-events?project_id={pid}", headers=lead_headers).json()
    assert any(e["action"] == "CLARIFICATION_RESOLVED" for e in events)


def test_production_requires_persistent_storage(monkeypatch):
    from app.core.config import get_settings
    from app.services.storage import StorageError, active_storage_backend

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-secret-32-chars-minimum-ok")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    monkeypatch.setenv("SUPABASE_S3_ENDPOINT", "")
    monkeypatch.setenv("SUPABASE_S3_ACCESS_KEY_ID", "")
    monkeypatch.setenv("SUPABASE_S3_SECRET_ACCESS_KEY", "")
    get_settings.cache_clear()
    try:
        try:
            active_storage_backend()
            assert False, "Expected StorageError when Supabase Storage is unconfigured in production"
        except StorageError:
            pass
    finally:
        get_settings.cache_clear()


def test_supabase_storage_survives_ephemeral_disk_wipe(monkeypatch):
    import httpx
    from app.core.config import get_settings
    from app.core.database import SessionLocal
    from app.models import Document

    bucket_store = {}

    def fake_request(method, url, headers=None, content=None, timeout=30.0):
        key = url.split("/storage/v1/s3/")[-1]
        if method == "PUT":
            bucket_store[key] = bytes(content or b"")
            return httpx.Response(200, request=httpx.Request(method, url))
        if method == "GET":
            if key not in bucket_store:
                return httpx.Response(404, request=httpx.Request(method, url))
            return httpx.Response(200, content=bucket_store[key], request=httpx.Request(method, url))
        if method == "HEAD":
            code = 200 if key in bucket_store else 404
            return httpx.Response(code, request=httpx.Request(method, url))
        if method == "DELETE":
            bucket_store.pop(key, None)
            return httpx.Response(204, request=httpx.Request(method, url))
        return httpx.Response(405, request=httpx.Request(method, url))

    monkeypatch.setenv("SUPABASE_S3_ENDPOINT", "https://example.storage.supabase.co/storage/v1/s3")
    monkeypatch.setenv("SUPABASE_S3_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("SUPABASE_S3_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "test-bucket")
    monkeypatch.setattr(httpx, "request", fake_request)
    get_settings.cache_clear()

    try:
        lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
        proj = client.post(
            "/api/v1/projects",
            headers=lead_headers,
            json={"code": f"PRJ-STG-{int(time.time()*1000)}", "name": "Storage Persistence Test"},
        ).json()
        pid = proj["id"]

        payload_bytes = (
            b"Flow Rate: 160 m3/h\n"
            b"Differential Head: 110 m\n"
            b"Discharge Pressure: 14 bar(g)\n"
            b"Operating Temperature: 75 C\n"
            b"Casing Material: ASTM A216 WCB\n"
        )
        up = client.post(
            "/api/v1/documents/upload",
            headers=lead_headers,
            data={"project_id": str(pid), "category": "Process Data Sheet"},
            files={"file": ("remote_pds.txt", io.BytesIO(payload_bytes), "text/plain")},
        )
        assert up.status_code == 200
        doc_id = up.json()["document_id"]
        assert len(bucket_store) == 1

        # Confirm DB recorded supabase_s3 metadata and no local file exists
        db = SessionLocal()
        doc = db.query(Document).filter(Document.id == doc_id).first()
        assert doc.storage_backend == "supabase_s3"
        assert doc.storage_bucket == "test-bucket"
        assert doc.object_key.startswith(f"projects/{pid}/")
        assert not os.path.exists(doc.storage_path)
        db.close()

        # Processing works without any local disk file
        proc = client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers)
        assert proc.status_code == 200
        assert proc.json()["processed"][0]["status"] == "Completed"
        assert proc.json()["processed"][0]["extracted_count"] >= 5

        # Original download fetches bytes from remote store
        dl = client.get(f"/api/v1/documents/{doc_id}/file", headers=lead_headers)
        assert dl.status_code == 200
        assert dl.content == payload_bytes

        # Delete removes object from remote store too
        delete_res = client.delete(f"/api/v1/documents/{doc_id}", headers=lead_headers)
        assert delete_res.status_code == 200
        assert len(bucket_store) == 0
    finally:
        get_settings.cache_clear()


def test_deduplication_repairs_legacy_missing_file():
    from app.core.database import SessionLocal
    from app.models import Document

    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    proj = client.post(
        "/api/v1/projects",
        headers=lead_headers,
        json={"code": f"PRJ-REP-{int(time.time()*1000)}", "name": "Legacy Repair Test"},
    ).json()
    pid = proj["id"]

    file_bytes = (
        b"Flow Rate: 155 m3/h\n"
        b"Differential Head: 120 m\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Operating Temperature: 80 C\n"
        b"Casing Material: SS316\n"
    )
    up1 = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Process Data Sheet"},
        files={"file": ("legacy_pds.txt", io.BytesIO(file_bytes), "text/plain")},
    )
    assert up1.status_code == 200
    doc_id = up1.json()["document_id"]

    # Simulate legacy ephemeral Render record whose /app/storage file is gone
    db = SessionLocal()
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if os.path.exists(doc.storage_path):
        os.remove(doc.storage_path)
    doc.storage_backend = None
    doc.storage_bucket = None
    doc.object_key = None
    doc.storage_path = "/app/storage/missing_legacy_file.txt"
    doc.processing_status = "Failed"
    db.commit()
    db.close()

    # Re-uploading identical bytes repairs the stale record instead of returning broken deduplicated=True
    up2 = client.post(
        "/api/v1/documents/upload",
        headers=lead_headers,
        data={"project_id": str(pid), "category": "Process Data Sheet"},
        files={"file": ("legacy_pds.txt", io.BytesIO(file_bytes), "text/plain")},
    )
    assert up2.status_code == 200
    body = up2.json()
    assert body["document_id"] == doc_id
    assert body["deduplicated"] is False
    assert body["repaired"] is True
    assert body["processing_status"] == "Uploaded"

    proc = client.post(f"/api/v1/projects/{pid}/process-all", headers=lead_headers)
    assert proc.status_code == 200
    assert proc.json()["processed"][0]["status"] == "Completed"
    dl = client.get(f"/api/v1/documents/{doc_id}/file", headers=lead_headers)
    assert dl.status_code == 200
    assert dl.content == file_bytes


def test_temporary_mode_no_persistence_and_cleanup():
    import json
    import tempfile
    from app.core.config import get_settings
    from app.core.database import SessionLocal
    from app.models import Document, ExtractedParameter, Project

    settings = get_settings()
    db = SessionLocal()
    proj_before = db.query(Project).count()
    doc_before = db.query(Document).count()
    ext_before = db.query(ExtractedParameter).count()
    db.close()
    storage_before = set(os.listdir(settings.STORAGE_DIR))

    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    pds_bytes = (
        b"Flow Rate: 150 m3/h\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Operating Temperature: ~80 C\n"
        b"Casing Material: ASTM A216 WCB\n"
    )
    spec_bytes = (
        b"Project Specification\n"
        b"Differential Head: 140 m\n"
        b"Impeller Material: SS316\n"
    )
    tmpl_bytes = (
        b"Mechanical Data Sheet Template\n"
        b"Rated Flow Rate: Required\n"
        b"Differential Head: Required\n"
        b"Discharge Pressure: Required\n"
        b"Casing Material: Required\n"
    )

    ex_res = client.post(
        "/api/v1/temporary/extract",
        headers=lead_headers,
        files=[
            ("files", ("pds.txt", io.BytesIO(pds_bytes), "text/plain")),
            ("files", ("spec.txt", io.BytesIO(spec_bytes), "text/plain")),
            ("files", ("mds_template.txt", io.BytesIO(tmpl_bytes), "text/plain")),
        ],
    )
    assert ex_res.status_code == 200
    data = ex_res.json()
    assert data["mode"] == "temporary"
    assert data["retained"] is False
    assert "NOT saved" in data["notice"]

    # Confidence never defaults to 1.0, uncertain (~80) and conflicts are flagged Needs Review with explanation
    extracted = data["extracted"]
    assert all(p["confidence_score"] < 1.0 for p in extracted)
    flagged = [p for p in extracted if p["review_status"] == "Needs Review"]
    assert len(flagged) >= 2
    assert all(p["flag_reason"] for p in flagged)
    assert any(v["severity"] == "Conflict" and v["parameter_key"] == "differential_head" for v in data["validation_issues"])

    # Temporary directory cleaned up and ZERO DB/storage persistence occurred
    leftover_tmps = [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("engiai_")]
    assert leftover_tmps == []
    db = SessionLocal()
    assert db.query(Project).count() == proj_before
    assert db.query(Document).count() == doc_before
    assert db.query(ExtractedParameter).count() == ext_before
    db.close()
    assert set(os.listdir(settings.STORAGE_DIR)) == storage_before

    # Evaluating vendors before MDS approval must be blocked (400)
    vendor_bytes = b"Vendor Alpha Technical Offer\nFlow Rate: 150 m3/h\nDifferential Head: 125 m\n"
    blocked = client.post(
        "/api/v1/temporary/evaluate-vendors",
        headers=lead_headers,
        data={"mds_items_json": json.dumps(data["mds_items"]), "mds_approved": "false"},
        files=[("files", ("vendor_alpha.txt", io.BytesIO(vendor_bytes), "text/plain"))],
    )
    assert blocked.status_code == 400

    # Approve MDS and run deterministic vendor evaluation twice -> identical results
    eval1 = client.post(
        "/api/v1/temporary/evaluate-vendors",
        headers=lead_headers,
        data={"mds_items_json": json.dumps(data["mds_items"]), "mds_approved": "true"},
        files=[("files", ("vendor_alpha.txt", io.BytesIO(vendor_bytes), "text/plain"))],
    )
    eval2 = client.post(
        "/api/v1/temporary/evaluate-vendors",
        headers=lead_headers,
        data={"mds_items_json": json.dumps(data["mds_items"]), "mds_approved": "true"},
        files=[("files", ("vendor_alpha.txt", io.BytesIO(vendor_bytes), "text/plain"))],
    )
    assert eval1.status_code == 200 and eval2.status_code == 200
    assert eval1.json()["tbe"]["ranking"] == eval2.json()["tbe"]["ranking"]

    # Temporary PDF report generation returns %PDF without DB persistence
    pdf_res = client.post(
        "/api/v1/temporary/report/pdf",
        headers=lead_headers,
        json={
            "report_type": "complete",
            "session": {
                "project_code": "TEMP-001",
                "project_name": "Temp Pump Check",
                "mds_approved": True,
                "approver_name": "Lead Engineer",
                "approver_role": "Lead Engineer",
                "extracted": data["extracted"],
                "validation_issues": data["validation_issues"],
                "mds_items": data["mds_items"],
                "tbe": eval1.json()["tbe"],
            },
        },
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
    assert set(os.listdir(settings.STORAGE_DIR)) == storage_before


def test_save_analysis_reopen_and_delete_cleanup():
    import json

    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    pds_bytes = (
        b"Flow Rate: 150 m3/h\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Operating Temperature: 80 C\n"
        b"Casing Material: ASTM A216 WCB\n"
    )
    vendor_bytes = (
        b"Vendor Beta Technical Offer\n"
        b"Flow Rate: 150 m3/h\n"
        b"Differential Head: 125 m\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Operating Temperature: 80 C\n"
        b"Casing Material: Carbon Steel\n"
    )
    ex = client.post(
        "/api/v1/temporary/extract",
        headers=lead_headers,
        files=[("files", ("saved_pds.txt", io.BytesIO(pds_bytes), "text/plain"))],
    ).json()
    ev = client.post(
        "/api/v1/temporary/evaluate-vendors",
        headers=lead_headers,
        data={"mds_items_json": json.dumps(ex["mds_items"]), "mds_approved": "true"},
        files=[("files", ("vendor_beta.txt", io.BytesIO(vendor_bytes), "text/plain"))],
    ).json()

    code = f"SAV-{int(time.time()*1000)}"
    save_res = client.post(
        "/api/v1/temporary/save",
        headers=lead_headers,
        json={
            "project_code": code,
            "project_name": "Saved Centrifugal Pump Analysis",
            "documents": ex["documents"],
            "vendor_documents": ev["vendor_documents"],
            "extracted": ex["extracted"],
            "validation_issues": ex["validation_issues"],
            "mds_items": ex["mds_items"],
            "mds_approved": True,
            "tbe": ev["tbe"],
        },
    )
    assert save_res.status_code == 200
    pid = save_res.json()["project_id"]

    # Appears in My Analyses / Project History with documents & reports
    hist = client.get("/api/v1/analyses", headers=lead_headers).json()
    match = next(h for h in hist if h["project_id"] == pid)
    assert match["analysis_status"] == "TBE Evaluated"
    assert len(match["documents"]) == 2
    assert all(d["file_available"] for d in match["documents"])
    assert "complete" in match["available_reports"]

    # Reopen returns project + docs + MDS status without re-uploading
    reopened = client.get(f"/api/v1/analyses/{pid}", headers=lead_headers)
    assert reopened.status_code == 200
    assert reopened.json()["mds_status"] == "Locked"

    # Original file & PDF report download work on saved analysis
    doc_id = match["documents"][0]["id"]
    orig_dl = client.get(f"/api/v1/documents/{doc_id}/file", headers=lead_headers)
    assert orig_dl.status_code == 200
    assert orig_dl.content == pds_bytes
    rep_dl = client.get(f"/api/v1/projects/{pid}/reports/complete/pdf", headers=lead_headers)
    assert rep_dl.status_code == 200 and rep_dl.content.startswith(b"%PDF")

    # Delete removes project, DB rows, and stored files
    del_res = client.delete(f"/api/v1/analyses/{pid}", headers=lead_headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/analyses/{pid}", headers=lead_headers).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/file", headers=lead_headers).status_code == 404


def test_edited_mds_and_step2_rebuild_renormalizes():
    import json

    lead_headers = _auth_headers("lead_test@engiai.io", role="Lead Engineer")
    pds_bytes = (
        b"Flow Rate: 150 m3/h\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Differential Head: 125 m\n"
        b"Operating Temperature: 80 C\n"
        b"Casing Material: ASTM A216 WCB\n"
    )
    ex = client.post(
        "/api/v1/temporary/extract",
        headers=lead_headers,
        files=[("files", ("pds_norm.txt", io.BytesIO(pds_bytes), "text/plain"))],
    ).json()

    # Step 2 edit: change Flow Rate value to 360 m3/h without manually updating normalized_value
    for item in ex["extracted"]:
        if item["parameter_key"] == "flow_rate":
            item["value"] = "360"
            item["original_value"] = "360"
            item["original_unit"] = "m³/h"
            item["review_status"] = "Engineer Verified"

    rebuilt = client.post(
        "/api/v1/temporary/mds-draft",
        headers=lead_headers,
        json={"extracted": ex["extracted"], "template_fields": ex.get("template_fields") or None},
    )
    assert rebuilt.status_code == 200
    rebuilt_data = rebuilt.json()
    flow_mds = next(m for m in rebuilt_data["mds_items"] if m["parameter_key"] == "flow_rate")
    assert flow_mds["required_value"] == "360"
    assert flow_mds["normalized_value"] == 100.0
    assert flow_mds["normalized_unit"] == "L/s"

    # Step 3 direct edit: change Discharge Pressure to 1800 kPa(g) WITHOUT updating stale normalized_value (1200 kPa(g))
    for m in rebuilt_data["mds_items"]:
        if m["parameter_key"] == "discharge_pressure":
            m["required_value"] = "1800"
            m["unit"] = "kPa(g)"
            # Deliberately leave m["normalized_value"] stale to verify backend re-normalizes

    vendor_bytes = (
        b"Vendor Gamma Technical Offer\n"
        b"Flow Rate: 360 m3/h\n"
        b"Discharge Pressure: 12 bar(g)\n"
        b"Differential Head: 125 m\n"
        b"Operating Temperature: 80 C\n"
        b"Casing Material: ASTM A216 WCB\n"
    )
    ev = client.post(
        "/api/v1/temporary/evaluate-vendors",
        headers=lead_headers,
        data={"mds_items_json": json.dumps(rebuilt_data["mds_items"]), "mds_approved": "true"},
        files=[("files", ("vendor_gamma.txt", io.BytesIO(vendor_bytes), "text/plain"))],
    )
    assert ev.status_code == 200
    dp_res = next(r for r in ev.json()["tbe"]["results"] if r["parameter_key"] == "discharge_pressure")
    # 12 bar(g) = 1200 kPa(g) vs edited 1800 kPa(g) must be Deviating (not falsely Compliant against stale 1200)
    assert dp_res["status"] == "Deviating"


def test_scanned_pdf_ocr_and_unavailable_fallback(monkeypatch):
    import shutil
    import types
    import pymupdf
    from app.services.analysis_engine import parse_uploaded_document_in_memory

    pdf = pymupdf.open()
    pdf.new_page()
    blank_pdf_bytes = pdf.tobytes()
    pdf.close()

    # 1. When tesseract is unavailable, blank scanned PDF fails gracefully with clear message
    monkeypatch.setattr(shutil, "which", lambda cmd: None)
    no_ocr = parse_uploaded_document_in_memory("scanned_pds.pdf", blank_pdf_bytes)
    assert no_ocr["status"] == "Failed"
    assert no_ocr["extracted"] == []
    assert "No readable text extracted" in (no_ocr["error"] or "")

    # 2. When tesseract + pytesseract are available, OCR extracts text & flags low confidence
    fake_pytesseract = types.SimpleNamespace(image_to_string=lambda img: "Flow Rate: 150 m3/h\nDifferential Head: 125 m")
    monkeypatch.setitem(sys.modules, "pytesseract", fake_pytesseract)
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/tesseract" if cmd == "tesseract" else None)

    with_ocr = parse_uploaded_document_in_memory("scanned_pds.pdf", blank_pdf_bytes)
    assert with_ocr["status"] == "Completed"
    assert len(with_ocr["extracted"]) == 2
    flow_param = next(p for p in with_ocr["extracted"] if p["parameter_key"] == "flow_rate")
    assert flow_param["extraction_method"] == "ocr"
    assert flow_param["confidence_score"] < 0.80
    assert flow_param["review_status"] == "Needs Review"
    assert "OCR" in (flow_param["flag_reason"] or "")
