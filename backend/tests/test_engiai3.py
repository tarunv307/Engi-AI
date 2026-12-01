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
