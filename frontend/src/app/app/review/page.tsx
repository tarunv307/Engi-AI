"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  Flag,
  HelpCircle,
  FileText,
  ArrowRight,
  Pencil,
  ExternalLink,
  Layers,
  AlertTriangle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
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

interface ProjectExtraction {
  id: number;
  document_id: number;
  document_filename: string;
  document_category: string;
  parameter_key: string;
  parameter_name: string;
  value: string;
  numeric_value?: number | null;
  original_unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  notes?: string | null;
  extraction_method: string;
  confidence_score: number;
  validation_status: string;
  review_status: string;
  evidence: {
    page_number: number;
    sheet_name?: string | null;
    section_name?: string | null;
    cell_reference?: string | null;
    snippet?: string | null;
  };
}

interface CompletenessSummary {
  total_expected: number;
  present_count: number;
  missing_count: number;
  conflicting_count: number;
  approved_count: number;
  completeness_pct: number;
  missing_fields: Array<{ key: string; label: string }>;
  conflicting_fields: Array<{ key: string; label: string }>;
}

interface PageData {
  page_number: number;
  sheet_name?: string | null;
  raw_text?: string | null;
}

export default function UnifiedEngineeringReviewPage() {
  const projectId = useProjectId();
  const router = useRouter();
  const [rows, setRows] = useState<ProjectExtraction[]>([]);
  const [completeness, setCompleteness] = useState<CompletenessSummary | null>(null);
  const [selected, setSelected] = useState<ProjectExtraction | null>(null);
  const [pageText, setPageText] = useState<string>("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editVal, setEditVal] = useState("");
  const [groupByParam, setGroupByParam] = useState(false);
  const [preparing, setPreparing] = useState(false);

  const refreshData = useCallback(async () => {
    try {
      const [list, comp] = await Promise.all([
        apiFetch<ProjectExtraction[]>(`/projects/${projectId}/extractions`),
        apiFetch<CompletenessSummary>(`/projects/${projectId}/completeness`),
      ]);
      setRows(list);
      setCompleteness(comp);
    } catch {
      // ignore
    }
  }, [projectId]);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<ProjectExtraction[]>(`/projects/${projectId}/extractions`),
      apiFetch<CompletenessSummary>(`/projects/${projectId}/completeness`),
    ])
      .then(([list, comp]) => {
        if (!active) return;
        setRows(list);
        setCompleteness(comp);
        if (list.length > 0) {
          setSelected((prev) => prev || list[0]);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId]);

  useEffect(() => {
    if (!selected) return;
    apiFetch<PageData[]>(`/documents/${selected.document_id}/pages`)
      .then((pages) => {
        const match = pages.find(
          (p) => p.page_number === (selected.evidence.page_number || 1)
        );
        setPageText(match?.raw_text || pages[0]?.raw_text || "");
      })
      .catch(() => setPageText(""));
  }, [selected]);

  const updateRowStatus = async (id: number, review_status: string, value?: string) => {
    await apiFetch(`/extractions/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status, ...(value !== undefined ? { value } : {}) }),
    });
    setEditingId(null);
    await refreshData();
  };

  const handlePrepareMDS = async () => {
    setPreparing(true);
    try {
      await apiFetch(`/mds/${projectId}/generate`, { method: "POST" });
      router.push("/app/mds");
    } finally {
      setPreparing(false);
    }
  };

  const displayedRows = useMemo(() => {
    if (!groupByParam) return rows;
    return [...rows].sort((a, b) => a.parameter_key.localeCompare(b.parameter_key));
  }, [rows, groupByParam]);

  // Highlight ONLY the exact supporting line/tokens inside the page text
  const renderHighlightedPage = () => {
    if (!pageText) return "Loading source page...";
    const lines = pageText.split("\n");
    const snippetTokens = (selected?.evidence.snippet || "")
      .split("|")
      .map((s) => s.trim().toLowerCase())
      .filter((s) => s.length >= 2);
    const valLower = (selected?.value || "").toLowerCase();
    const nameLower = (selected?.parameter_name || "").toLowerCase();

    return lines.map((line, idx) => {
      const lLow = line.toLowerCase();
      const matchesLine =
        (nameLower && lLow.includes(nameLower)) ||
        (snippetTokens.length >= 2 &&
          snippetTokens.some((t) => lLow.includes(t)) &&
          valLower &&
          lLow.includes(valLower));

      if (matchesLine) {
        return (
          <mark
            key={idx}
            className="block bg-[#E9F3FF] text-[#142B49] border-l-4 border-[#2478D4] px-2 py-0.5 rounded-r font-semibold my-0.5"
          >
            {line}
          </mark>
        );
      }
      return (
        <span key={idx} className="block text-[#4B607F]">
          {line}
        </span>
      );
    });
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Unified Engineering Review
          </h1>
          <p className="text-sm text-[#4B607F]">
            Verify AI-extracted values, units, and notes against exact source evidence before preparing the MDS.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            onClick={() => setGroupByParam((v) => !v)}
            className={groupByParam ? "border-[#2478D4] text-[#2478D4] bg-[#E9F3FF]" : ""}
          >
            <Layers className="w-4 h-4 mr-1.5" />
            {groupByParam ? "Grouped by Parameter" : "Group by Parameter"}
          </Button>
          <Button
            onClick={handlePrepareMDS}
            disabled={preparing || rows.length === 0}
            className="bg-[#21865B] hover:bg-[#196A48] text-white"
          >
            {preparing ? "Preparing MDS..." : "Prepare MDS"}
            <ArrowRight className="w-4 h-4 ml-1.5" />
          </Button>
        </div>
      </div>

      {/* Document Completeness Summary */}
      {completeness && (
        <Card className="bg-white border-[#DCE4EE]">
          <CardContent className="p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="flex flex-wrap items-center gap-6 text-xs">
              <div>
                <span className="text-[#4B607F] block">PDS Completeness</span>
                <span className="text-lg font-bold text-[#142B49]">
                  {completeness.present_count}/{completeness.total_expected} fields ({completeness.completeness_pct}%)
                </span>
              </div>
              <div>
                <span className="text-[#4B607F] block">Engineer Approved</span>
                <span className="text-lg font-bold text-[#21865B]">
                  {completeness.approved_count}
                </span>
              </div>
              <div>
                <span className="text-[#4B607F] block">Missing Expected</span>
                <span className="text-lg font-bold text-[#C47B20]">
                  {completeness.missing_count}
                </span>
              </div>
              <div>
                <span className="text-[#4B607F] block">Unresolved Conflicts</span>
                <span className="text-lg font-bold text-[#D64545]">
                  {completeness.conflicting_count}
                </span>
              </div>
            </div>

            {completeness.missing_fields.length > 0 && (
              <div className="flex items-start gap-2 text-xs text-[#C47B20] max-w-md">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  <strong>Missing:</strong>{" "}
                  {completeness.missing_fields.map((f) => f.label).join(", ")}
                </span>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Extracted Parameter Table */}
        <Card className="lg:col-span-8 bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Extracted Parameters ({displayedRows.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {displayedRows.length === 0 ? (
              <p className="text-sm text-[#4B607F] py-8 text-center">
                No extracted parameters found yet. Go to Document Center and click &ldquo;Process All Documents&rdquo;.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Parameter</TableHead>
                    <TableHead>Value &amp; Unit</TableHead>
                    <TableHead>Source &amp; Section</TableHead>
                    <TableHead>Confidence</TableHead>
                    <TableHead>Validation</TableHead>
                    <TableHead>Review Status</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {displayedRows.map((r) => {
                    const confPct = Math.round(r.confidence_score * 100);
                    const isSelected = selected?.id === r.id;
                    return (
                      <TableRow
                        key={r.id}
                        onClick={() => setSelected(r)}
                        className={`cursor-pointer ${
                          isSelected ? "bg-[#E9F3FF]/70" : "hover:bg-[#F7F9FC]"
                        }`}
                      >
                        <TableCell className="font-medium text-xs text-[#142B49]">
                          {r.parameter_name}
                          <span className="block text-[10px] font-mono text-[#4B607F]">
                            {r.parameter_key}
                          </span>
                        </TableCell>
                        <TableCell onClick={(e) => e.stopPropagation()}>
                          {editingId === r.id ? (
                            <div className="flex items-center gap-1">
                              <Input
                                value={editVal}
                                onChange={(e) => setEditVal(e.target.value)}
                                className="h-7 text-xs w-24"
                              />
                              <Button
                                size="sm"
                                className="h-7 px-2 bg-[#21865B] text-white text-xs"
                                onClick={() => updateRowStatus(r.id, "Approved", editVal)}
                              >
                                Save
                              </Button>
                            </div>
                          ) : (
                            <div>
                              <span className="text-xs font-semibold text-[#142B49]">
                                {r.value} {r.original_unit || ""}
                              </span>
                              {r.notes && (
                                <span className="block text-[10px] text-[#4B607F]">
                                  Note: {r.notes}
                                </span>
                              )}
                            </div>
                          )}
                        </TableCell>
                        <TableCell className="text-[11px] text-[#4B607F]">
                          <span className="font-medium text-[#142B49] block truncate max-w-[140px]">
                            {r.document_filename}
                          </span>
                          p.{r.evidence.page_number}
                          {r.evidence.cell_reference ? ` • ${r.evidence.cell_reference}` : ""}
                        </TableCell>
                        <TableCell>
                          <span
                            className={`text-xs font-semibold ${
                              confPct >= 80 ? "text-[#21865B]" : "text-[#D64545]"
                            }`}
                          >
                            {confPct}%
                          </span>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant="outline"
                            className={`text-[10px] ${
                              r.validation_status === "Conflict"
                                ? "border-[#D64545] text-[#D64545]"
                                : "border-[#DCE4EE] text-[#4B607F]"
                            }`}
                          >
                            {r.validation_status === "Conflict" ? "Conflicting" : r.validation_status}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Badge
                            className={`text-[10px] ${
                              r.review_status === "Approved" || r.review_status === "Engineer Verified"
                                ? "bg-[#21865B]/15 text-[#21865B]"
                                : r.review_status === "Needs Review"
                                ? "bg-[#C47B20]/15 text-[#C47B20]"
                                : r.review_status === "Missing"
                                ? "bg-[#D64545]/15 text-[#D64545]"
                                : "bg-[#E9F3FF] text-[#2478D4]"
                            }`}
                          >
                            {r.review_status}
                          </Badge>
                        </TableCell>
                        <TableCell
                          className="text-right whitespace-nowrap space-x-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Approve Value"
                            onClick={() => updateRowStatus(r.id, "Approved")}
                            className="h-7 px-1.5 text-[#21865B]"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Edit Value"
                            onClick={() => {
                              setEditingId(r.id);
                              setEditVal(r.value);
                            }}
                            className="h-7 px-1.5 text-[#2478D4]"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Flag Needs Review"
                            onClick={() => updateRowStatus(r.id, "Needs Review")}
                            className="h-7 px-1.5 text-[#C47B20]"
                          >
                            <Flag className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Mark Missing"
                            onClick={() => updateRowStatus(r.id, "Missing")}
                            className="h-7 px-1.5 text-[#D64545]"
                          >
                            <HelpCircle className="w-3.5 h-3.5" />
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        {/* Exact Source Evidence Panel */}
        <Card className="lg:col-span-4 bg-white border-[#DCE4EE]">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-2">
              <FileText className="w-4 h-4 text-[#2478D4]" />
              Exact Source Evidence
            </CardTitle>
            {selected && (
              <a
                href={`${API_V1_URL}/documents/${selected.document_id}/file`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#2478D4] hover:underline"
              >
                Open File <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            {selected ? (
              <>
                <div className="text-xs space-y-1 p-2.5 rounded bg-[#F7F9FC] border border-[#DCE4EE]">
                  <p className="font-semibold text-[#142B49]">
                    {selected.document_filename}
                  </p>
                  <p className="text-[#4B607F]">
                    {selected.document_category} • Page {selected.evidence.page_number}
                    {selected.evidence.section_name ? ` • ${selected.evidence.section_name}` : ""}
                  </p>
                  {selected.evidence.cell_reference && (
                    <p className="text-[11px] font-mono text-[#2478D4]">
                      Ref: {selected.evidence.cell_reference}
                    </p>
                  )}
                </div>

                <div className="p-3 rounded-md border border-[#DCE4EE] bg-white font-mono text-[11px] max-h-[460px] overflow-y-auto leading-relaxed">
                  {renderHighlightedPage()}
                </div>
              </>
            ) : (
              <p className="text-xs text-[#4B607F] py-8 text-center">
                Select any extracted parameter to highlight its exact supporting text.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
