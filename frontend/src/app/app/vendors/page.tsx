"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  FileUp,
  Play,
  Printer,
  Download,
  Plus,
  Check,
  X,
  AlertCircle,
  ArrowRight,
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
import { API_V1_URL, apiFetch } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface VendorItem {
  id: number;
  name: string;
}

interface RankingItem {
  vendor_id: number;
  vendor_name: string;
  score_pct: number;
  awarded: number;
  max_score: number;
  hard_failed: boolean;
  counts: Record<string, number>;
}

interface ComplianceItem {
  id: number;
  vendor_name: string;
  parameter_key: string;
  parameter_name: string;
  required_value: string;
  offered_value?: string | null;
  criticality: string;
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
  suggested_question: string;
  review_status: string;
}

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
    await apiFetch("/vendors", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, name: newVendor.trim() }),
    });
    setNewVendor("");
    await loadAll();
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

  const handleClarificationDecision = async (id: number, status: "Approved" | "Rejected") => {
    await apiFetch(`/clarifications/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: status }),
    });
    await loadAll();
  };

  const paramRows = useMemo(() => {
    const map: Record<string, { name: string; req: string; crit: string; byVendor: Record<string, ComplianceItem> }> = {};
    for (const r of results) {
      if (!map[r.parameter_key]) {
        map[r.parameter_key] = { name: r.parameter_name, req: r.required_value, crit: r.criticality, byVendor: {} };
      }
      map[r.parameter_key].byVendor[r.vendor_name] = r;
    }
    return Object.entries(map);
  }, [results]);

  const exportCSV = () => {
    const header = "Vendor,Parameter,Criticality,Required,Offered,Status,DeviationType,Explanation\n";
    const rows = results
      .map(
        (r) =>
          `"${r.vendor_name}","${r.parameter_name}","${r.criticality}","${r.required_value}","${r.offered_value ?? ""}","${r.status}","${r.deviation_type ?? ""}","${(r.explanation ?? "").replace(/"/g, '""')}"`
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
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Vendor Intelligence &amp; Technical Bid Evaluation
          </h1>
          <p className="text-sm text-[#4B607F]">
            Weighted technical scoring, 4-status compliance matrix, and clarification generator.
          </p>
        </div>

        <div className="flex items-center gap-2">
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
          <a
            href={`${API_V1_URL}/projects/${projectId}/reports/tbe/pdf?download=true`}
          >
            <Button variant="outline" disabled={results.length === 0}>
              <Printer className="w-4 h-4 mr-1.5" /> PDF Report
            </Button>
          </a>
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

      {/* Vendor Registration & Offer Upload */}
      <Card className="bg-white border-[#DCE4EE] print:hidden">
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base font-semibold">Registered Vendors &amp; Offers</CardTitle>
          <form onSubmit={handleAddVendor} className="flex items-center gap-2">
            <Input
              value={newVendor}
              onChange={(e) => setNewVendor(e.target.value)}
              placeholder="Add vendor (e.g. Sulzer / KSB)"
              className="h-8 text-xs w-52"
            />
            <Button type="submit" size="sm" variant="outline" className="h-8 text-xs">
              <Plus className="w-3.5 h-3.5 mr-1" /> Add Vendor
            </Button>
          </form>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {vendors.map((v) => (
            <div key={v.id} className="p-3 rounded-lg border border-[#DCE4EE] flex items-center justify-between">
              <span className="text-sm font-semibold text-[#142B49]">{v.name}</span>
              <label className="cursor-pointer inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#E9F3FF] text-[#2478D4] text-xs font-semibold hover:bg-[#D4E7FF]">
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

      {/* Weighted Scoring Ranking */}
      {ranking.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {ranking.map((r, idx) => (
            <Card key={r.vendor_id} className="bg-white border-[#DCE4EE]">
              <CardContent className="p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#2478D4]">Rank #{idx + 1}</span>
                  {r.hard_failed && (
                    <Badge className="bg-[#D64545]/15 text-[#D64545]">Mandatory Hard-Fail</Badge>
                  )}
                </div>
                <p className="text-lg font-bold text-[#142B49]">{r.vendor_name}</p>
                <p className="text-2xl font-bold text-[#21865B]">{r.score_pct}%</p>
                <p className="text-xs text-[#4B607F]">
                  Score: {r.awarded}/{r.max_score} pts • Compliant: {r.counts.Compliant ?? 0} • Deviating: {r.counts.Deviating ?? 0} • Missing: {r.counts.Missing ?? 0}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Compliance Matrix */}
      {paramRows.length > 0 && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">Side-by-Side Compliance Matrix</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Criticality</TableHead>
                  <TableHead>MDS Requirement</TableHead>
                  {ranking.map((r) => (
                    <TableHead key={r.vendor_name}>{r.vendor_name}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {paramRows.map(([key, row]) => (
                  <TableRow key={key}>
                    <TableCell className="font-medium text-[#142B49]">{row.name}</TableCell>
                    <TableCell className="text-xs text-[#4B607F]">{row.crit}</TableCell>
                    <TableCell className="text-xs font-semibold">{row.req}</TableCell>
                    {ranking.map((r) => {
                      const item = row.byVendor[r.vendor_name];
                      return (
                        <TableCell key={r.vendor_name} className="space-y-1">
                          <div className="text-xs text-[#142B49]">
                            {item?.offered_value || "—"}
                          </div>
                          {item && <StatusPill status={item.status} devType={item.deviation_type} />}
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
                  <TableHead>Parameter</TableHead>
                  <TableHead>Suggested Question</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right print:hidden">Review</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {clarifications.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="font-medium text-xs">{c.vendor_name}</TableCell>
                    <TableCell className="text-xs">{c.parameter_name}</TableCell>
                    <TableCell className="text-xs text-[#4B607F] max-w-md">
                      {c.suggested_question}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-[10px]">
                        {c.review_status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right space-x-1 print:hidden">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleClarificationDecision(c.id, "Approved")}
                        className="h-6 px-2 text-[#21865B]"
                      >
                        <Check className="w-3 h-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleClarificationDecision(c.id, "Rejected")}
                        className="h-6 px-2 text-[#D64545]"
                      >
                        <X className="w-3 h-3" />
                      </Button>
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
