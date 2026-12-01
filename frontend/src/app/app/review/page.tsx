"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  Flag,
  HelpCircle,
  FileText,
  ArrowRight,
  Pencil,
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
import { apiFetch } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface ProjectExtraction {
  id: number;
  document_id: number;
  document_filename: string;
  document_category: string;
  parameter_key: string;
  parameter_name: string;
  value: string;
  original_unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  extraction_method: string;
  confidence_score: number;
  validation_status: string;
  review_status: string;
  evidence: {
    page_number: number;
    sheet_name?: string | null;
    cell_reference?: string | null;
    snippet?: string | null;
  };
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
  const [selected, setSelected] = useState<ProjectExtraction | null>(null);
  const [pageText, setPageText] = useState<string>("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editVal, setEditVal] = useState("");
  const [preparing, setPreparing] = useState(false);

  const loadExtractions = useCallback(async () => {
    try {
      const list = await apiFetch<ProjectExtraction[]>(
        `/projects/${projectId}/extractions`
      );
      setRows(list);
      if (list.length > 0 && !selected) {
        setSelected(list[0]);
      }
    } catch {
      // ignore
    }
  }, [projectId, selected]);

  useEffect(() => {
    let active = true;
    apiFetch<ProjectExtraction[]>(`/projects/${projectId}/extractions`)
      .then((list) => {
        if (!active) return;
        setRows(list);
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
    await loadExtractions();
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

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Unified Engineering Review
          </h1>
          <p className="text-sm text-[#4B607F]">
            Verify AI-extracted values against original source evidence before preparing the Mechanical Data Sheet.
          </p>
        </div>

        <Button
          onClick={handlePrepareMDS}
          disabled={preparing || rows.length === 0}
          className="bg-[#21865B] hover:bg-[#196A48] text-white"
        >
          {preparing ? "Preparing MDS..." : "Prepare MDS"}
          <ArrowRight className="w-4 h-4 ml-1.5" />
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Extracted Parameter Table */}
        <Card className="lg:col-span-8 bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Extracted Parameters ({rows.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {rows.length === 0 ? (
              <p className="text-sm text-[#4B607F] py-8 text-center">
                No extracted parameters found yet. Go to Document Center and click &ldquo;Process All Documents&rdquo;.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Parameter</TableHead>
                    <TableHead>Value &amp; Unit</TableHead>
                    <TableHead>Source &amp; Ref</TableHead>
                    <TableHead>Confidence</TableHead>
                    <TableHead>Validation</TableHead>
                    <TableHead>Review Status</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((r) => {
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
                          <span className="block text-[10px] text-[#4B607F]">
                            {r.review_status === "Approved" ? "Engineer-Approved" : "AI-Extracted"}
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
                            <span className="text-xs font-semibold text-[#142B49]">
                              {r.value} {r.original_unit || ""}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-[11px] text-[#4B607F]">
                          <span className="font-medium text-[#142B49] block truncate max-w-[140px]">
                            {r.document_filename}
                          </span>
                          p.{r.evidence.page_number}
                          {r.evidence.cell_reference ? ` • Cell ${r.evidence.cell_reference}` : ""}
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
                                ? "border-[#C47B20] text-[#C47B20]"
                                : "border-[#DCE4EE] text-[#4B607F]"
                            }`}
                          >
                            {r.validation_status}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Badge
                            className={`text-[10px] ${
                              r.review_status === "Approved"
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
                            title="Confirm Value"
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
                            title="Flag Uncertain"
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

        {/* Source Evidence Panel */}
        <Card className="lg:col-span-4 bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-sm font-semibold flex items-center gap-2">
              <FileText className="w-4 h-4 text-[#2478D4]" />
              Original Source Evidence
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {selected ? (
              <>
                <div className="text-xs space-y-1">
                  <p className="font-semibold text-[#142B49]">
                    {selected.document_filename}
                  </p>
                  <p className="text-[#4B607F]">
                    {selected.document_category} • Page {selected.evidence.page_number}
                    {selected.evidence.sheet_name ? ` (${selected.evidence.sheet_name})` : ""}
                  </p>
                </div>

                {selected.evidence.snippet && (
                  <div className="p-2.5 rounded border-2 border-[#2478D4] bg-[#E9F3FF] text-xs font-mono text-[#142B49]">
                    {selected.evidence.snippet}
                  </div>
                )}

                <div className="p-3 rounded-md border border-[#DCE4EE] bg-[#F7F9FC] font-mono text-[11px] text-[#142B49] max-h-96 overflow-y-auto whitespace-pre-wrap leading-relaxed">
                  {pageText || "Loading source page..."}
                </div>
              </>
            ) : (
              <p className="text-xs text-[#4B607F] py-8 text-center">
                Select any extracted parameter to inspect its source document and evidence.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
