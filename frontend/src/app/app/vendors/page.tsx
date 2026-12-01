"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  FileUp,
  Play,
  Printer,
  Download,
  Plus,
  AlertCircle,
  ArrowRight,
  Trash2,
  Pencil,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { apiFetch, openAuthenticatedBlob } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface VendorItem {
  id: number;
  name: string;
  has_offer: boolean;
  upload_status: string;
  processing_status: string;
  parameter_count: number;
}

interface RankingItem {
  vendor_id: number;
  vendor_name: string;
  score_pct: number;
  awarded: number;
  max_score: number;
  hard_failed: boolean;
  counts: Record<string, number>;
  doc_control_warnings?: number;
  scoring_formula?: string;
}

interface ComplianceItem {
  id: number;
  vendor_name: string;
  parameter_key: string;
  parameter_name: string;
  required_value: string;
  offered_value?: string | null;
  criticality: string;
  category?: string;
  status: string;
  deviation_type?: string | null;
  explanation?: string | null;
}

interface ClarificationItem {
  id: number;
  vendor_name: string;
  parameter_name: string;
  original_requirement: string;
  submitted_value?: string | null;
  clarification_type?: string;
  suggested_question: string;
  review_status: string;
}

const CLARIFICATION_STATUSES = ["Draft", "Reviewed", "Sent", "Responded", "Resolved", "Not Applicable"];

function StatusPill({ status, devType }: { status: string; devType?: string | null }) {
  if (status === "Compliant") {
    return <Badge className="bg-[#21865B]/15 text-[#21865B]">Compliant</Badge>;
  }
  if (status === "Deviating") {
    return (
      <Badge className="bg-[#D64545]/15 text-[#D64545]">
        Deviating{devType ? ` (${devType})` : ""}
      </Badge>
    );
  }
  if (status === "Unclear") {
    return <Badge className="bg-[#C47B20]/15 text-[#C47B20]">Unclear</Badge>;
  }
  return <Badge className="bg-[#EEF2F7] text-[#4B607F]">Missing</Badge>;
}

export default function VendorTBEPage() {
  const projectId = useProjectId();
  const [vendors, setVendors] = useState<VendorItem[]>([]);
  const [newVendor, setNewVendor] = useState("");
  const [ranking, setRanking] = useState<RankingItem[]>([]);
  const [results, setResults] = useState<ComplianceItem[]>([]);
  const [clarifications, setClarifications] = useState<ClarificationItem[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>("All");
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [vList, comp, clar] = await Promise.all([
        apiFetch<VendorItem[]>(`/projects/${projectId}/vendors`),
        apiFetch<{ ranking: RankingItem[]; results: ComplianceItem[] }>(
          `/comparisons/${projectId}/latest`
        ),
        apiFetch<ClarificationItem[]>(`/projects/${projectId}/clarifications`),
      ]);
      setVendors(vList);
      setRanking(comp.ranking || []);
      setResults(comp.results || []);
      setClarifications(clar || []);
    } catch {
      // ignore
    }
  }, [projectId]);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<VendorItem[]>(`/projects/${projectId}/vendors`),
      apiFetch<{ ranking: RankingItem[]; results: ComplianceItem[] }>(
        `/comparisons/${projectId}/latest`
      ),
      apiFetch<ClarificationItem[]>(`/projects/${projectId}/clarifications`),
    ])
      .then(([vList, comp, clar]) => {
        if (!active) return;
        setVendors(vList);
        setRanking(comp.ranking || []);
        setResults(comp.results || []);
        setClarifications(clar || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId]);

  const handleAddVendor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVendor.trim()) return;
    setError(null);
    try {
      await apiFetch("/vendors", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId, name: newVendor.trim() }),
      });
      setNewVendor("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add vendor");
    }
  };

  const handleRenameVendor = async (v: VendorItem) => {
    const nextName = window.prompt("Rename vendor:", v.name);
    if (!nextName || !nextName.trim()) return;
    await apiFetch(`/vendors/${v.id}`, {
      method: "PATCH",
      body: JSON.stringify({ name: nextName.trim() }),
    });
    await loadAll();
  };

  const handleDeleteVendor = async (v: VendorItem) => {
    setError(null);
    try {
      await apiFetch(`/vendors/${v.id}`, { method: "DELETE" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot remove vendor");
    }
  };

  const handleUploadOffer = async (vendorId: number, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("project_id", String(projectId));
    fd.append("category", "Vendor Technical Offer");
    fd.append("vendor_id", String(vendorId));
    const up = await apiFetch<{ document_id: number }>("/documents/upload", {
      method: "POST",
      body: fd,
    });
    await apiFetch(`/documents/${up.document_id}/process`, { method: "POST" });
    await loadAll();
  };

  const handleRunTBE = async () => {
    setError(null);
    setRunning(true);
    try {
      const res = await apiFetch<{ ranking: RankingItem[]; results: ComplianceItem[] }>(
        `/comparisons/run/${projectId}`,
        { method: "POST" }
      );
      setRanking(res.ranking || []);
      setResults(res.results || []);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "TBE failed");
    } finally {
      setRunning(false);
    }
  };

  const handleClarificationChange = async (
    id: number,
    review_status?: string,
    suggested_question?: string
  ) => {
    let not_applicable_reason: string | undefined;
    let resolution_explanation: string | undefined;
    if (review_status === "Not Applicable") {
      const reason = window.prompt("Provide engineering explanation for marking Not Applicable:");
      if (!reason) return;
      not_applicable_reason = reason;
    }
    if (review_status === "Resolved") {
      const reason = window.prompt("Provide explicit engineering resolution explanation:");
      if (!reason) return;
      resolution_explanation = reason;
    }
    await apiFetch(`/clarifications/${id}`, {
      method: "PATCH",
      body: JSON.stringify({
        review_status,
        suggested_question,
        not_applicable_reason,
        resolution_explanation,
      }),
    });
    await loadAll();
  };

  const paramRows = useMemo(() => {
    const map: Record<
      string,
      {
        name: string;
        req: string;
        crit: string;
        category: string;
        byVendor: Record<string, ComplianceItem>;
      }
    > = {};
    for (const r of results) {
      if (!map[r.parameter_key]) {
        map[r.parameter_key] = {
          name: r.parameter_name,
          req: r.required_value,
          crit: r.criticality,
          category: r.category || "Technical",
          byVendor: {},
        };
      }
      map[r.parameter_key].byVendor[r.vendor_name] = r;
    }
    return Object.entries(map).filter(([, row]) => {
      if (filterStatus === "All") return true;
      if (filterStatus === "Document-Control") return row.category === "Document-Control";
      if (filterStatus === "Mandatory Hard-Fail") {
        return (
          row.category === "Technical" &&
          row.crit === "Mandatory" &&
          Object.values(row.byVendor).some((v) => v.status === "Deviating")
        );
      }
      return Object.values(row.byVendor).some((v) => v.status === filterStatus);
    });
  }, [results, filterStatus]);

  const exportCSV = () => {
    const header =
      "Vendor,Category,Parameter,Criticality,Required,Offered,Classification,DeviationType,Explanation\n";
    const rows = results
      .map(
        (r) =>
          `"${r.vendor_name}","${r.category || "Technical"}","${r.parameter_name}","${r.criticality}","${r.required_value}","${r.offered_value ?? ""}","${r.status}","${r.deviation_type ?? ""}","${(r.explanation ?? "").replace(/"/g, '""')}"`
      )
      .join("\n");
    const blob = new Blob([header + rows], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `engiai3-tbe-${projectId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Vendor Intelligence &amp; Technical Bid Evaluation
          </h1>
          <p className="text-sm text-[#4B607F]">
            Parameter-aware TBE with NPSH margin, pressure-basis checks, weighted scoring, and deduplicated clarifications.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            onClick={handleRunTBE}
            disabled={running}
            className="bg-[#2478D4] hover:bg-[#1C62B0] text-white"
          >
            <Play className="w-4 h-4 mr-1.5" />
            {running ? "Evaluating..." : "Run Weighted TBE"}
          </Button>
          <Button variant="outline" onClick={exportCSV} disabled={results.length === 0}>
            <Download className="w-4 h-4 mr-1.5" /> CSV
          </Button>
          <Button
            variant="outline"
            disabled={results.length === 0}
            onClick={() =>
              openAuthenticatedBlob(
                `/projects/${projectId}/reports/tbe/pdf?download=true`,
                `engiai-tbe-project-${projectId}.pdf`
              )
            }
          >
            <Printer className="w-4 h-4 mr-1.5" /> PDF Report
          </Button>
          {results.length > 0 && (
            <Link href="/app/reports">
              <Button className="bg-[#21865B] hover:bg-[#196A48] text-white">
                Reports Center <ArrowRight className="w-4 h-4 ml-1.5" />
              </Button>
            </Link>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-[#D64545] text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Registered Vendors */}
      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base font-semibold">
            Registered Vendors ({vendors.length})
          </CardTitle>
          <form onSubmit={handleAddVendor} className="flex items-center gap-2">
            <Input
              value={newVendor}
              onChange={(e) => setNewVendor(e.target.value)}
              placeholder="Add vendor (e.g. KSB / Sulzer)"
              className="h-8 text-xs w-52"
            />
            <Button type="submit" size="sm" variant="outline" className="h-8 text-xs">
              <Plus className="w-3.5 h-3.5 mr-1" /> Add Vendor
            </Button>
          </form>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {vendors.map((v) => (
            <div
              key={v.id}
              className="p-3 rounded-lg border border-[#DCE4EE] space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-[#142B49]">{v.name}</span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => handleRenameVendor(v)}
                    title="Rename Vendor"
                    className="p-1 text-[#4B607F] hover:text-[#2478D4]"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                  {!v.has_offer && (
                    <button
                      type="button"
                      onClick={() => handleDeleteVendor(v)}
                      title="Remove Unused Vendor"
                      className="p-1 text-[#4B607F] hover:text-[#D64545]"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
              <div className="flex items-center justify-between text-[11px] text-[#4B607F]">
                <span>Upload: {v.upload_status}</span>
                <span>Processing: {v.processing_status}</span>
              </div>
              <label className="cursor-pointer w-full flex items-center justify-center gap-1 px-2.5 py-1.5 rounded bg-[#E9F3FF] text-[#2478D4] text-xs font-semibold hover:bg-[#D4E7FF]">
                <input
                  type="file"
                  accept=".pdf,.xlsx,.xls,.docx,.txt"
                  onChange={(e) => handleUploadOffer(v.id, e)}
                  className="hidden"
                />
                <FileUp className="w-3.5 h-3.5" /> Upload Bid
              </label>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Weighted Scoring Breakdown */}
      {ranking.length > 0 && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {ranking.map((r, idx) => (
              <Card key={r.vendor_id} className="bg-white border-[#DCE4EE]">
                <CardContent className="p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-[#2478D4]">
                      Technical Rank #{idx + 1}
                    </span>
                    {r.hard_failed && (
                      <Badge className="bg-[#D64545]/15 text-[#D64545]">
                        Mandatory Hard-Fail
                      </Badge>
                    )}
                  </div>
                  <p className="text-lg font-bold text-[#142B49]">{r.vendor_name}</p>
                  <p className="text-2xl font-bold text-[#21865B]">{r.score_pct}%</p>
                  <p className="text-xs text-[#4B607F]">
                    Earned: {r.awarded}/{r.max_score} pts • Compliant: {r.counts.Compliant ?? 0} • Deviating: {r.counts.Deviating ?? 0} • Missing: {r.counts.Missing ?? 0} • Unclear: {r.counts.Unclear ?? 0}
                  </p>
                  <p className="text-[11px] text-[#C47B20]">
                    Document-Control Warnings: {r.doc_control_warnings ?? 0}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
          {ranking[0]?.scoring_formula && (
            <p className="text-xs text-[#4B607F] bg-white border border-[#DCE4EE] rounded-md px-3 py-2">
              <strong>Formula:</strong> {ranking[0].scoring_formula} — <em>Final vendor selection always requires engineer approval.</em>
            </p>
          )}
        </div>
      )}

      {/* Compliance Matrix with Filters */}
      {results.length > 0 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <CardTitle className="text-base font-semibold">
              Side-by-Side Compliance Matrix ({paramRows.length})
            </CardTitle>
            <div className="flex flex-wrap gap-1.5">
              {["All", "Compliant", "Deviating", "Missing", "Unclear", "Mandatory Hard-Fail", "Document-Control"].map(
                (f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => setFilterStatus(f)}
                    className={`px-2.5 py-1 rounded text-xs font-medium border ${
                      filterStatus === f
                        ? "bg-[#2478D4] text-white border-[#2478D4]"
                        : "bg-white text-[#4B607F] border-[#DCE4EE]"
                    }`}
                  >
                    {f}
                  </button>
                )
              )}
            </div>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Category / Crit.</TableHead>
                  <TableHead>MDS Requirement</TableHead>
                  {ranking.map((r) => (
                    <TableHead key={r.vendor_name}>{r.vendor_name}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {paramRows.map(([key, row]) => (
                  <TableRow key={key}>
                    <TableCell className="font-medium text-[#142B49] text-xs">
                      {row.name}
                    </TableCell>
                    <TableCell className="text-[11px] text-[#4B607F]">
                      <span className="block">{row.category}</span>
                      <span>{row.crit}</span>
                    </TableCell>
                    <TableCell className="text-xs font-semibold">{row.req}</TableCell>
                    {ranking.map((r) => {
                      const item = row.byVendor[r.vendor_name];
                      return (
                        <TableCell key={r.vendor_name} className="space-y-1">
                          <div className="text-xs text-[#142B49]">
                            {item?.offered_value || "—"}
                          </div>
                          {item && (
                            <StatusPill
                              status={item.status}
                              devType={item.deviation_type}
                            />
                          )}
                          {item?.explanation && item.status !== "Compliant" && (
                            <p className="text-[10px] text-[#4B607F] max-w-[220px]">
                              {item.explanation}
                            </p>
                          )}
                        </TableCell>
                      );
                    })}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* Clarification Question Generator */}
      {clarifications.length > 0 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Vendor Clarification Questions ({clarifications.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Vendor</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Clarification Question</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {clarifications.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="font-medium text-xs">{c.vendor_name}</TableCell>
                    <TableCell className="text-[11px] text-[#4B607F]">
                      {c.clarification_type || "Technical"}
                    </TableCell>
                    <TableCell className="text-xs">{c.parameter_name}</TableCell>
                    <TableCell className="text-xs text-[#142B49] max-w-md">
                      {c.suggested_question}
                      <button
                        type="button"
                        onClick={() => {
                          const edited = window.prompt("Edit clarification question:", c.suggested_question);
                          if (edited) void handleClarificationChange(c.id, undefined, edited);
                        }}
                        className="ml-2 text-[11px] text-[#2478D4] hover:underline"
                      >
                        Edit
                      </button>
                    </TableCell>
                    <TableCell>
                      <select
                        value={c.review_status}
                        onChange={(e) => handleClarificationChange(c.id, e.target.value)}
                        className="text-xs border border-[#DCE4EE] rounded px-2 py-1 bg-white"
                      >
                        {CLARIFICATION_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
