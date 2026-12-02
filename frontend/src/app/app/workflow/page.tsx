"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Upload,
  AlertTriangle,
  Lock,
  Save,
  Download,
  Scale,
  FileText,
  ShieldCheck,
  Clock,
  ChevronRight,
  Pencil,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { API_V1_URL, apiFetch, getAuthToken, getStoredUser } from "@/lib/api";

interface TempDoc {
  filename: string;
  category: string;
  vendor_name?: string | null;
  mime_type?: string;
  file_size: number;
  page_count: number;
  status: string;
  error?: string | null;
  pages?: Array<Record<string, unknown>>;
  content_b64?: string;
}

interface TempParam {
  temp_id: string;
  document_filename: string;
  document_category: string;
  parameter_key: string;
  parameter_name: string;
  value: string;
  original_value: string;
  original_unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  notes?: string | null;
  extraction_method: string;
  confidence_score: number;
  flag_reason?: string | null;
  validation_status: string;
  review_status: string;
  page_number: number;
  section_name?: string | null;
  snippet?: string | null;
  engineer_comment?: string | null;
}

interface TempValIssue {
  rule_id: string;
  parameter_key: string;
  severity: string;
  input_values?: string;
  expected_criteria?: string;
  explanation: string;
}

interface TempMDSItem {
  parameter_group: string;
  parameter_key: string;
  parameter_name: string;
  required_value: string;
  unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  criticality: string;
  comparison_operator?: string;
  source_document?: string | null;
  source_page?: number | null;
  source_section?: string | null;
  confidence_score?: number;
  review_status?: string;
  approved?: boolean;
}

interface TBEResult {
  ranking: Array<{
    vendor_name: string;
    score_pct: number;
    awarded: number;
    max_score: number;
    hard_failed: boolean;
    evaluation_status: string;
    counts: Record<string, number>;
    scoring_formula?: string;
  }>;
  results: Array<{
    vendor_name: string;
    parameter_key: string;
    parameter_name: string;
    required_value: string;
    offered_value?: string | null;
    criticality: string;
    category: string;
    status: string;
    deviation_type?: string | null;
    source_reference?: string | null;
    explanation?: string | null;
  }>;
  deviations: Array<{
    vendor_name: string;
    parameter_name: string;
    severity: string;
    description: string;
  }>;
  clarifications: Array<{
    vendor_name: string;
    parameter_name: string;
    original_requirement: string;
    submitted_value?: string | null;
    suggested_question: string;
    review_status: string;
  }>;
}

const STEPS = [
  "1. Upload Documents",
  "2. Review Extracted Data",
  "3. Draft MDS",
  "4. Engineer Approval",
  "5. Vendor Offer Analysis",
  "6. Reports",
];

export default function GuidedWorkflowPage() {
  const user = getStoredUser();
  const [step, setStep] = useState(0);
  const [mode, setMode] = useState<"temporary" | "saved">("temporary");
  const [projectCode, setProjectCode] = useState(`PUMP-${new Date().getFullYear()}`);
  const [projectName, setProjectName] = useState("Centrifugal Pump Package (Temporary Session)");

  const [docs, setDocs] = useState<TempDoc[]>([]);
  const [extracted, setExtracted] = useState<TempParam[]>([]);
  const [valIssues, setValIssues] = useState<TempValIssue[]>([]);
  const [templateFields, setTemplateFields] = useState<Array<{ group: string; key: string; name: string }>>([]);
  const [mdsItems, setMdsItems] = useState<TempMDSItem[]>([]);
  const [mdsApproved, setMdsApproved] = useState(false);

  const [vendorDocs, setVendorDocs] = useState<TempDoc[]>([]);
  const [tbe, setTbe] = useState<TBEResult | null>(null);
  const [scoring, setScoring] = useState({
    mandatory_weight: 3,
    desired_weight: 2,
    optional_weight: 1,
    numeric_tolerance_pct: 2,
    npsh_margin_min: 0.5,
  });

  const [editingIdx, setEditingIdx] = useState<number | null>(null);
  const [editValue, setEditValue] = useState("");
  const [editUnit, setEditUnit] = useState("");

  const [busy, setBusy] = useState(false);
  const [needsDraftSync, setNeedsDraftSync] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [savedProjectId, setSavedProjectId] = useState<number | null>(null);

  const needsReviewCount = useMemo(
    () => extracted.filter((e) => e.review_status === "Needs Review" || e.validation_status === "Conflict").length,
    [extracted]
  );

  const handleUploadExtract = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      const res = await apiFetch<{
        notice: string;
        documents: TempDoc[];
        extracted: TempParam[];
        validation_issues: TempValIssue[];
        template_fields: Array<{ group: string; key: string; name: string }>;
        mds_items: TempMDSItem[];
      }>("/temporary/extract", { method: "POST", body: fd });
      setDocs(res.documents);
      setExtracted(res.extracted);
      setValIssues(res.validation_issues);
      setTemplateFields(res.template_fields || []);
      setMdsItems(res.mds_items);
      setMdsApproved(false);
      setTbe(null);
      setVendorDocs([]);
      setSavedProjectId(null);
      setNotice(res.notice);
      setStep(1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed");
    } finally {
      setBusy(false);
    }
  };

  const approveParam = (idx: number) => {
    setExtracted((prev) =>
      prev.map((item, i) =>
        i === idx ? { ...item, review_status: "Engineer Verified", validation_status: "Valid", flag_reason: null } : item
      )
    );
    setNeedsDraftSync(true);
    setMdsApproved(false);
  };

  const saveParamEdit = (idx: number) => {
    setExtracted((prev) =>
      prev.map((item, i) =>
        i === idx
          ? {
              ...item,
              value: editValue,
              original_value: editValue,
              original_unit: editUnit || null,
              review_status: "Engineer Verified",
              validation_status: "Valid",
              flag_reason: null,
            }
          : item
      )
    );
    setEditingIdx(null);
    setNeedsDraftSync(true);
    setMdsApproved(false);
  };

  const rebuildDraftMDS = async (targetStep: number = 2) => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{
        extracted: TempParam[];
        validation_issues: TempValIssue[];
        mds_items: TempMDSItem[];
      }>("/temporary/mds-draft", {
        method: "POST",
        body: JSON.stringify({ extracted, template_fields: templateFields.length ? templateFields : null }),
      });
      setExtracted(res.extracted);
      setValIssues(res.validation_issues);
      setMdsItems(res.mds_items);
      setNeedsDraftSync(false);
      setMdsApproved(false);
      setStep(targetStep);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rebuild Draft MDS");
    } finally {
      setBusy(false);
    }
  };

  const goToStep = async (targetIdx: number) => {
    if ((targetIdx === 2 || targetIdx === 3) && needsDraftSync && extracted.length > 0) {
      await rebuildDraftMDS(targetIdx);
      return;
    }
    setStep(targetIdx);
  };

  const handleApproveMDS = () => {
    setError(null);
    if (needsReviewCount > 0) {
      setError(`Resolve or verify all ${needsReviewCount} flagged 'Needs Review' / 'Conflict' item(s) before approving MDS.`);
      return;
    }
    if (mdsItems.length === 0) {
      setError("Draft MDS is empty.");
      return;
    }
    setMdsItems((prev) => prev.map((m) => ({ ...m, approved: true })));
    setMdsApproved(true);
    setNotice(`MDS formally approved by ${user?.full_name || "Authorized Engineer"}. Vendor evaluation is now unlocked.`);
    setStep(4);
  };

  const handleEvaluateVendors = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setError(null);
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("mds_items_json", JSON.stringify(mdsItems));
      fd.append("mds_approved", String(mdsApproved));
      fd.append("scoring_config_json", JSON.stringify(scoring));
      Array.from(files).forEach((f) => fd.append("files", f));
      const res = await apiFetch<{ vendor_documents: TempDoc[]; tbe: TBEResult }>("/temporary/evaluate-vendors", {
        method: "POST",
        body: fd,
      });
      setVendorDocs(res.vendor_documents);
      setTbe(res.tbe);
      setStep(5);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Vendor evaluation failed");
    } finally {
      setBusy(false);
    }
  };

  const downloadTemporaryPDF = async (reportType: string) => {
    setError(null);
    const token = getAuthToken();
    const res = await fetch(`${API_V1_URL}/temporary/report/pdf`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        report_type: reportType,
        session: {
          project_code: projectCode,
          project_name: projectName,
          approver_name: user?.full_name,
          approver_role: user?.role_name,
          mds_approved: mdsApproved,
          extracted,
          validation_issues: valIssues,
          mds_items: mdsItems,
          tbe,
        },
      }),
    });
    if (!res.ok) {
      setError(`Failed to download PDF (${res.status})`);
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `engiai-${projectCode}-${reportType}.pdf`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const handleSaveAnalysis = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{ saved: boolean; project_id: number; code: string; name: string }>(
        "/temporary/save",
        {
          method: "POST",
          body: JSON.stringify({
            project_code: projectCode,
            project_name: projectName,
            documents: docs,
            vendor_documents: vendorDocs,
            extracted,
            validation_issues: valIssues,
            mds_items: mdsItems,
            mds_approved: mdsApproved,
            tbe,
            scoring_config: scoring,
          }),
        }
      );
      setMode("saved");
      setSavedProjectId(res.project_id);
      window.localStorage.setItem("engiai3_project_id", String(res.project_id));
      window.dispatchEvent(new CustomEvent("engiai3-project-changed", { detail: String(res.project_id) }));
      setNotice(`Analysis saved cleanly as Project ${res.code} (#${res.project_id}). Files & reports are now stored in My Analyses.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save analysis");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Guided Centrifugal Pump Workflow (PDS → MDS → TBE)
          </h1>
          <p className="text-sm text-[#4B607F]">
            Run an immediate non-retained Temporary Analysis, or explicitly Save Analysis to store files, MDS, and TBE reports in My Analyses.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-[#DCE4EE] bg-white p-1">
            <button
              type="button"
              onClick={() => setMode("temporary")}
              className={`px-3 py-1.5 text-xs font-semibold rounded ${
                mode === "temporary" ? "bg-[#142B49] text-white" : "text-[#4B607F]"
              }`}
            >
              <Clock className="w-3.5 h-3.5 inline mr-1" />
              Temporary Analysis
            </button>
            <button
              type="button"
              onClick={handleSaveAnalysis}
              disabled={busy || docs.length === 0}
              className={`px-3 py-1.5 text-xs font-semibold rounded ${
                mode === "saved" ? "bg-[#21865B] text-white" : "text-[#2478D4] hover:bg-[#E9F3FF]"
              } disabled:opacity-50`}
            >
              <Save className="w-3.5 h-3.5 inline mr-1" />
              {savedProjectId ? "Saved" : "Save Analysis"}
            </button>
          </div>
          {savedProjectId && (
            <Link href="/app/history">
              <Button variant="outline" size="sm">Open My Analyses</Button>
            </Link>
          )}
        </div>
      </div>

      {/* Retention Warning Banner */}
      {mode === "temporary" && (
        <div className="p-3.5 rounded-md bg-[#C47B20]/10 border border-[#C47B20]/40 text-xs text-[#142B49] flex items-start justify-between gap-3">
          <div>
            <span className="font-bold text-[#C47B20]">Temporary Mode Active (Not Retained): </span>
            Uploaded PDF/Excel/DOCX files and generated results are processed in temporary memory/directory and are <strong>NOT saved</strong> to PostgreSQL or cloud storage. Download your reports before ending your session, or click <strong>Save Analysis</strong> to retain them.
          </div>
          {docs.length > 0 && (
            <Button size="sm" onClick={handleSaveAnalysis} disabled={busy} className="bg-[#21865B] hover:bg-[#196A48] text-white shrink-0">
              <Save className="w-3.5 h-3.5 mr-1" /> Save Analysis
            </Button>
          )}
        </div>
      )}

      {notice && (
        <div className="p-3 rounded-md bg-[#21865B]/10 border border-[#21865B]/30 text-xs text-[#21865B] font-medium">
          {notice}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-xs text-[#D64545] font-medium">
          {error}
        </div>
      )}

      {/* Stepper */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        {STEPS.map((label, idx) => (
          <button
            key={label}
            type="button"
            onClick={() => goToStep(idx)}
            className={`px-3 py-2 rounded-md border text-left text-xs font-semibold transition-colors flex items-center justify-between ${
              step === idx
                ? "bg-[#2478D4] text-white border-[#2478D4]"
                : "bg-white text-[#142B49] border-[#DCE4EE] hover:bg-[#F7F9FC]"
            }`}
          >
            <span className="truncate">{label}</span>
            <ChevronRight className="w-3.5 h-3.5 shrink-0 opacity-70" />
          </button>
        ))}
      </div>

      {/* STEP 0: UPLOAD DOCUMENTS */}
      {step === 0 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Step 1 — Upload Centrifugal Pump PDS, Specifications &amp; Approved MDS Template
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <Label>Analysis / Project Code</Label>
                <Input value={projectCode} onChange={(e) => setProjectCode(e.target.value)} />
              </div>
              <div>
                <Label>Analysis Title</Label>
                <Input value={projectName} onChange={(e) => setProjectName(e.target.value)} />
              </div>
            </div>
            <label className="block border-2 border-dashed border-[#DCE4EE] rounded-lg p-8 text-center cursor-pointer hover:border-[#2478D4] bg-[#F7F9FC]">
              <Upload className="w-8 h-8 mx-auto text-[#2478D4] mb-2" />
              <p className="text-sm font-semibold text-[#142B49]">
                {busy ? "Parsing & extracting documents..." : "Select PDF, Excel (.xlsx/.xls), DOCX, CSV, or TXT files"}
              </p>
              <p className="text-xs text-[#4B607F] mt-1">
                Supported: Process Data Sheet (PDS), Project Specification, Approved MDS Template. OCR runs automatically on scanned PDFs where available.
              </p>
              <input
                type="file"
                multiple
                accept=".pdf,.xlsx,.xls,.docx,.doc,.csv,.txt"
                className="hidden"
                onChange={(e) => handleUploadExtract(e.target.files)}
              />
            </label>

            {docs.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Filename</TableHead>
                    <TableHead>Detected Category</TableHead>
                    <TableHead>Pages</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {docs.map((d) => (
                    <TableRow key={d.filename}>
                      <TableCell className="text-xs font-medium">{d.filename}</TableCell>
                      <TableCell><Badge variant="outline">{d.category}</Badge></TableCell>
                      <TableCell className="text-xs">{d.page_count}</TableCell>
                      <TableCell>
                        <Badge className={d.status === "Completed" ? "bg-[#21865B]/15 text-[#21865B]" : "bg-[#D64545]/15 text-[#D64545]"}>
                          {d.status}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      {/* STEP 1: REVIEW EXTRACTED DATA */}
      {step === 1 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">
                Step 2 — Review Extracted Parameters &amp; Validation Flags
              </CardTitle>
              <p className="text-xs text-[#4B607F]">
                Confidence reflects extraction certainty (never 100% by default). Items flagged &apos;Needs Review&apos; or &apos;Conflict&apos; require verification before MDS approval.
              </p>
            </div>
            <Button onClick={() => rebuildDraftMDS(2)} disabled={busy} className="bg-[#2478D4] text-white">
              Update &amp; View Draft MDS
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {valIssues.length > 0 && (
              <div className="p-3 rounded bg-[#D64545]/10 border border-[#D64545]/30 space-y-1">
                <p className="text-xs font-bold text-[#D64545] flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4" /> Deterministic Validation Findings ({valIssues.length})
                </p>
                {valIssues.map((v, idx) => (
                  <p key={idx} className="text-xs text-[#142B49]">
                    <strong>[{v.severity}] {v.parameter_key}:</strong> {v.explanation}
                  </p>
                ))}
              </div>
            )}

            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Extracted Value</TableHead>
                  <TableHead>SI Normalized</TableHead>
                  <TableHead>Confidence</TableHead>
                  <TableHead>Status &amp; Flag Explanation</TableHead>
                  <TableHead>Source Evidence</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {extracted.map((p, idx) => (
                  <TableRow key={p.temp_id || idx}>
                    <TableCell className="text-xs font-semibold">{p.parameter_name}</TableCell>
                    <TableCell className="text-xs">
                      {editingIdx === idx ? (
                        <div className="flex gap-1">
                          <Input value={editValue} onChange={(e) => setEditValue(e.target.value)} className="h-7 w-24 text-xs" />
                          <Input value={editUnit} onChange={(e) => setEditUnit(e.target.value)} placeholder="unit" className="h-7 w-16 text-xs" />
                          <Button size="sm" onClick={() => saveParamEdit(idx)} className="h-7 px-2 text-xs">Save</Button>
                        </div>
                      ) : (
                        `${p.original_value} ${p.original_unit || ""}`
                      )}
                    </TableCell>
                    <TableCell className="text-xs font-mono">
                      {p.normalized_value !== null && p.normalized_value !== undefined
                        ? `${p.normalized_value} ${p.normalized_unit || ""}`
                        : "—"}
                    </TableCell>
                    <TableCell className="text-xs">{Math.round(p.confidence_score * 100)}%</TableCell>
                    <TableCell className="text-xs">
                      <Badge
                        className={
                          p.review_status === "Engineer Verified"
                            ? "bg-[#21865B]/15 text-[#21865B]"
                            : p.review_status === "Needs Review" || p.review_status === "Missing"
                            ? "bg-[#C47B20]/15 text-[#C47B20]"
                            : "bg-[#E9F3FF] text-[#2478D4]"
                        }
                      >
                        {p.review_status}
                      </Badge>
                      {p.flag_reason && <p className="text-[11px] text-[#4B607F] mt-1">{p.flag_reason}</p>}
                    </TableCell>
                    <TableCell className="text-[11px] text-[#4B607F] max-w-xs">
                      {p.document_filename} (p.{p.page_number}{p.section_name ? ` | ${p.section_name}` : ""})
                    </TableCell>
                    <TableCell className="text-right space-x-1">
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-xs"
                        onClick={() => {
                          setEditingIdx(idx);
                          setEditValue(p.value);
                          setEditUnit(p.original_unit || "");
                        }}
                      >
                        <Pencil className="w-3 h-3" />
                      </Button>
                      <Button
                        size="sm"
                        className="h-7 px-2 text-xs bg-[#21865B] text-white"
                        onClick={() => approveParam(idx)}
                      >
                        Verify
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* STEP 2: DRAFT MDS */}
      {step === 2 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">
                Step 3 — Editable Draft Mechanical Data Sheet (MDS)
              </CardTitle>
              <p className="text-xs text-[#4B607F]">
                Populated from approved MDS template and verified project extractions with source traceability.
              </p>
            </div>
            <Button onClick={() => setStep(3)} className="bg-[#2478D4] text-white">
              Proceed to Engineer Approval
            </Button>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Group</TableHead>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Required Value</TableHead>
                  <TableHead>Unit</TableHead>
                  <TableHead>Criticality</TableHead>
                  <TableHead>Source Reference</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {mdsItems.map((m, idx) => (
                  <TableRow key={`${m.parameter_key}-${idx}`}>
                    <TableCell className="text-xs text-[#4B607F]">{m.parameter_group}</TableCell>
                    <TableCell className="text-xs font-semibold">{m.parameter_name}</TableCell>
                    <TableCell>
                      <Input
                        value={m.required_value}
                        disabled={mdsApproved}
                        onChange={(e) => {
                          const v = e.target.value;
                          setMdsItems((prev) => prev.map((it, i) => (i === idx ? { ...it, required_value: v } : it)));
                        }}
                        className="h-8 text-xs"
                      />
                    </TableCell>
                    <TableCell>
                      <Input
                        value={m.unit || ""}
                        disabled={mdsApproved}
                        onChange={(e) => {
                          const u = e.target.value;
                          setMdsItems((prev) => prev.map((it, i) => (i === idx ? { ...it, unit: u } : it)));
                        }}
                        className="h-8 w-20 text-xs"
                      />
                    </TableCell>
                    <TableCell><Badge variant="outline">{m.criticality}</Badge></TableCell>
                    <TableCell className="text-[11px] text-[#4B607F]">
                      {m.source_document ? `${m.source_document} p.${m.source_page || 1}` : "Template Default"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* STEP 3: ENGINEER APPROVAL */}
      {step === 3 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-[#21865B]" />
              Step 4 — Engineer Review Gate &amp; MDS Approval
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="p-4 rounded border border-[#DCE4EE] bg-[#F7F9FC]">
                <p className="text-xs text-[#4B607F]">Draft MDS Fields</p>
                <p className="text-xl font-bold text-[#142B49]">{mdsItems.length}</p>
              </div>
              <div className="p-4 rounded border border-[#DCE4EE] bg-[#F7F9FC]">
                <p className="text-xs text-[#4B607F]">Unresolved Flags (Needs Review / Conflict)</p>
                <p className={`text-xl font-bold ${needsReviewCount > 0 ? "text-[#D64545]" : "text-[#21865B]"}`}>
                  {needsReviewCount}
                </p>
              </div>
              <div className="p-4 rounded border border-[#DCE4EE] bg-[#F7F9FC]">
                <p className="text-xs text-[#4B607F]">Approval Status</p>
                <p className="text-xl font-bold text-[#142B49]">{mdsApproved ? "Approved & Locked" : "Pending Approval"}</p>
              </div>
            </div>

            {needsReviewCount > 0 && (
              <div className="p-3 rounded bg-[#C47B20]/10 border border-[#C47B20]/40 text-xs text-[#142B49]">
                {needsReviewCount} parameter(s) are still flagged <strong>Needs Review</strong> or <strong>Conflict</strong>. Return to Step 2 to verify or edit them before approving MDS.
              </div>
            )}

            <div className="flex gap-3">
              <Button variant="outline" onClick={() => setStep(1)}>Back to Review</Button>
              <Button
                onClick={handleApproveMDS}
                disabled={needsReviewCount > 0 || mdsItems.length === 0}
                className="bg-[#21865B] hover:bg-[#196A48] text-white"
              >
                <Lock className="w-4 h-4 mr-1.5" />
                {mdsApproved ? "MDS Approved & Locked" : "Approve & Lock MDS Baseline"}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* STEP 4: VENDOR OFFER ANALYSIS */}
      {step === 4 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold flex items-center gap-2">
              <Scale className="w-5 h-5 text-[#2478D4]" />
              Step 5 — Vendor Offer Upload &amp; Technical Bid Evaluation (TBE)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {!mdsApproved ? (
              <div className="p-4 rounded bg-[#D64545]/10 border border-[#D64545]/30 text-xs text-[#D64545] font-medium">
                Vendor evaluation is locked until the Draft MDS is reviewed and formally approved in Step 4.
              </div>
            ) : (
              <>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-3 p-3 rounded bg-[#F7F9FC] border border-[#DCE4EE]">
                  <div>
                    <Label className="text-[11px]">Mandatory Weight</Label>
                    <Input type="number" value={scoring.mandatory_weight} onChange={(e) => setScoring({ ...scoring, mandatory_weight: Number(e.target.value) })} className="h-8 text-xs" />
                  </div>
                  <div>
                    <Label className="text-[11px]">Desired Weight</Label>
                    <Input type="number" value={scoring.desired_weight} onChange={(e) => setScoring({ ...scoring, desired_weight: Number(e.target.value) })} className="h-8 text-xs" />
                  </div>
                  <div>
                    <Label className="text-[11px]">Optional Weight</Label>
                    <Input type="number" value={scoring.optional_weight} onChange={(e) => setScoring({ ...scoring, optional_weight: Number(e.target.value) })} className="h-8 text-xs" />
                  </div>
                  <div>
                    <Label className="text-[11px]">Tolerance (%)</Label>
                    <Input type="number" value={scoring.numeric_tolerance_pct} onChange={(e) => setScoring({ ...scoring, numeric_tolerance_pct: Number(e.target.value) })} className="h-8 text-xs" />
                  </div>
                  <div>
                    <Label className="text-[11px]">Min NPSH Margin (m)</Label>
                    <Input type="number" step="0.1" value={scoring.npsh_margin_min} onChange={(e) => setScoring({ ...scoring, npsh_margin_min: Number(e.target.value) })} className="h-8 text-xs" />
                  </div>
                </div>

                <label className="block border-2 border-dashed border-[#DCE4EE] rounded-lg p-6 text-center cursor-pointer hover:border-[#2478D4] bg-[#F7F9FC]">
                  <Upload className="w-7 h-7 mx-auto text-[#2478D4] mb-1.5" />
                  <p className="text-sm font-semibold text-[#142B49]">
                    {busy ? "Evaluating vendor offers..." : "Upload Vendor Technical Offers (PDF, Excel, DOCX, TXT)"}
                  </p>
                  <input
                    type="file"
                    multiple
                    accept=".pdf,.xlsx,.xls,.docx,.doc,.csv,.txt"
                    className="hidden"
                    onChange={(e) => handleEvaluateVendors(e.target.files)}
                  />
                </label>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* STEP 5: REPORTS & TBE RESULTS */}
      {step === 5 && (
        <div className="space-y-6">
          <Card className="bg-white border-[#DCE4EE]">
            <CardHeader className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <CardTitle className="text-base font-semibold flex items-center gap-2">
                  <FileText className="w-5 h-5 text-[#2478D4]" />
                  Step 6 — Download Engineering Reports &amp; Optional Save
                </CardTitle>
                <p className="text-xs text-[#4B607F]">
                  Download all generated PDF reports before closing this Temporary Session, or click Save Analysis to keep them in My Analyses.
                </p>
              </div>
              <Button onClick={handleSaveAnalysis} disabled={busy || docs.length === 0} className="bg-[#21865B] hover:bg-[#196A48] text-white">
                <Save className="w-4 h-4 mr-1.5" /> Save Analysis to History
              </Button>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {[
                { id: "complete", label: "Complete Engineering & TBE PDF" },
                { id: "mds", label: "MDS PDF" },
                { id: "extracted_data", label: "Extracted Parameters PDF" },
                { id: "validation", label: "Validation Report PDF" },
                { id: "tbe", label: "Vendor TBE PDF" },
                { id: "deviations", label: "Deviation Register PDF" },
                { id: "clarifications", label: "Clarification Questions PDF" },
              ].map((rep) => (
                <Button key={rep.id} variant="outline" size="sm" onClick={() => downloadTemporaryPDF(rep.id)}>
                  <Download className="w-3.5 h-3.5 mr-1.5" /> {rep.label}
                </Button>
              ))}
            </CardContent>
          </Card>

          {tbe && (
            <>
              <Card className="bg-white border-[#DCE4EE]">
                <CardHeader><CardTitle className="text-base font-semibold">Vendor TBE Ranking</CardTitle></CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Rank</TableHead>
                        <TableHead>Vendor</TableHead>
                        <TableHead>Score</TableHead>
                        <TableHead>Compliant</TableHead>
                        <TableHead>Deviating</TableHead>
                        <TableHead>Unclear</TableHead>
                        <TableHead>Missing</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {tbe.ranking.map((r, i) => (
                        <TableRow key={r.vendor_name}>
                          <TableCell className="font-bold">#{i + 1}</TableCell>
                          <TableCell className="font-semibold">{r.vendor_name}</TableCell>
                          <TableCell>{r.score_pct}% ({r.awarded}/{r.max_score})</TableCell>
                          <TableCell className="text-[#21865B] font-semibold">{r.counts.Compliant || 0}</TableCell>
                          <TableCell className="text-[#D64545] font-semibold">{r.counts.Deviating || 0}</TableCell>
                          <TableCell className="text-[#C47B20] font-semibold">{r.counts.Unclear || 0}</TableCell>
                          <TableCell>{r.counts.Missing || 0}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              <Card className="bg-white border-[#DCE4EE]">
                <CardHeader><CardTitle className="text-base font-semibold">Vendor Compliance Matrix</CardTitle></CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Vendor</TableHead>
                        <TableHead>Parameter</TableHead>
                        <TableHead>Required</TableHead>
                        <TableHead>Offered</TableHead>
                        <TableHead>Classification</TableHead>
                        <TableHead>Explanation &amp; Evidence</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {tbe.results.map((c, i) => (
                        <TableRow key={i}>
                          <TableCell className="text-xs font-semibold">{c.vendor_name}</TableCell>
                          <TableCell className="text-xs">{c.parameter_name}</TableCell>
                          <TableCell className="text-xs">{c.required_value}</TableCell>
                          <TableCell className="text-xs">{c.offered_value || "Not Specified"}</TableCell>
                          <TableCell>
                            <Badge
                              className={
                                c.status === "Compliant"
                                  ? "bg-[#21865B]/15 text-[#21865B]"
                                  : c.status === "Deviating"
                                  ? "bg-[#D64545]/15 text-[#D64545]"
                                  : c.status === "Unclear"
                                  ? "bg-[#C47B20]/15 text-[#C47B20]"
                                  : "bg-[#EEF2F7] text-[#4B607F]"
                              }
                            >
                              {c.status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-[11px] text-[#4B607F]">{c.explanation}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              <Card className="bg-white border-[#DCE4EE]">
                <CardHeader>
                  <CardTitle className="text-base font-semibold">
                    Draft Deviation Register ({tbe.deviations.length})
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {tbe.deviations.length === 0 ? (
                    <p className="text-xs text-[#4B607F]">No technical deviations recorded.</p>
                  ) : (
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Vendor</TableHead>
                          <TableHead>Parameter</TableHead>
                          <TableHead>Severity</TableHead>
                          <TableHead>Description</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {tbe.deviations.map((d, i) => (
                          <TableRow key={i}>
                            <TableCell className="text-xs font-semibold">{d.vendor_name}</TableCell>
                            <TableCell className="text-xs">{d.parameter_name}</TableCell>
                            <TableCell>
                              <Badge className="bg-[#D64545]/15 text-[#D64545]">{d.severity}</Badge>
                            </TableCell>
                            <TableCell className="text-xs text-[#4B607F]">{d.description}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  )}
                </CardContent>
              </Card>

              <Card className="bg-white border-[#DCE4EE]">
                <CardHeader>
                  <CardTitle className="text-base font-semibold">
                    Vendor Clarification Questions ({tbe.clarifications.length})
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {tbe.clarifications.length === 0 ? (
                    <p className="text-xs text-[#4B607F]">No clarification questions generated.</p>
                  ) : (
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Vendor</TableHead>
                          <TableHead>Parameter</TableHead>
                          <TableHead>Required vs Submitted</TableHead>
                          <TableHead>Suggested Clarification Question</TableHead>
                          <TableHead>Status</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {tbe.clarifications.map((q, i) => (
                          <TableRow key={i}>
                            <TableCell className="text-xs font-semibold">{q.vendor_name}</TableCell>
                            <TableCell className="text-xs">{q.parameter_name}</TableCell>
                            <TableCell className="text-xs text-[#4B607F]">
                              Req: {q.original_requirement} / Offered: {q.submitted_value || "Not Submitted"}
                            </TableCell>
                            <TableCell className="text-xs text-[#142B49]">{q.suggested_question}</TableCell>
                            <TableCell><Badge variant="outline">{q.review_status}</Badge></TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  )}
                </CardContent>
              </Card>
            </>
          )}
        </div>
      )}
    </div>
  );
}
