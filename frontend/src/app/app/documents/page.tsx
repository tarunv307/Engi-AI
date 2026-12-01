"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  FileUp,
  Check,
  X,
  RefreshCw,
  ZoomIn,
  ZoomOut,
  FileText,
  AlertTriangle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface DocItem {
  id: number;
  filename: string;
  category: string;
  processing_status: string;
  page_count: number;
}

interface PageItem {
  page_number: number;
  sheet_name?: string | null;
  raw_text?: string | null;
}

interface ExtractionItem {
  id: number;
  parameter_key: string;
  parameter_name: string;
  value: string;
  original_value: string;
  original_unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  confidence_score: number;
  validation_status: string;
  review_status: string;
  engineer_comment?: string | null;
  evidence: {
    page_number: number;
    sheet_name?: string | null;
    snippet?: string | null;
  };
}

export default function DocumentReviewWorkspace() {
  const projectId = useProjectId();
  const [category, setCategory] = useState("Process Data Sheet");
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [pages, setPages] = useState<PageItem[]>([]);
  const [activePage, setActivePage] = useState(1);
  const [extractions, setExtractions] = useState<ExtractionItem[]>([]);
  const [activeSnippet, setActiveSnippet] = useState<string | null>(null);
  const [zoom, setZoom] = useState(100);
  const [uploading, setUploading] = useState(false);
  const [filterLowConf, setFilterLowConf] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editValue, setEditValue] = useState("");

  const loadDocs = useCallback(async () => {
    try {
      const list = await apiFetch<DocItem[]>(`/projects/${projectId}/documents`);
      setDocs(list);
      if (list.length > 0 && !selectedDocId) {
        setSelectedDocId(list[0].id);
      }
    } catch {
      // ignore
    }
  }, [projectId, selectedDocId]);

  const loadDocDetails = useCallback(async (docId: number) => {
    try {
      const [p, ext] = await Promise.all([
        apiFetch<PageItem[]>(`/documents/${docId}/pages`),
        apiFetch<ExtractionItem[]>(`/documents/${docId}/extractions`),
      ]);
      setPages(p);
      setExtractions(ext);
      setActivePage(1);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    let active = true;
    apiFetch<DocItem[]>(`/projects/${projectId}/documents`)
      .then((list) => {
        if (!active) return;
        setDocs(list);
        if (list.length > 0 && !selectedDocId) {
          setSelectedDocId(list[0].id);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId, selectedDocId]);

  useEffect(() => {
    if (!selectedDocId) return;
    let active = true;
    Promise.all([
      apiFetch<PageItem[]>(`/documents/${selectedDocId}/pages`),
      apiFetch<ExtractionItem[]>(`/documents/${selectedDocId}/extractions`),
    ])
      .then(([p, ext]) => {
        if (!active) return;
        setPages(p);
        setExtractions(ext);
        setActivePage(1);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [selectedDocId]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("project_id", String(projectId));
        fd.append("category", category);
        const up = await apiFetch<{ document_id: number }>("/documents/upload", {
          method: "POST",
          body: fd,
        });
        await apiFetch(`/documents/${up.document_id}/process`, {
          method: "POST",
        });
        setSelectedDocId(up.document_id);
      }
      await loadDocs();
      if (selectedDocId) await loadDocDetails(selectedDocId);
    } finally {
      setUploading(false);
    }
  };

  const handleDecision = async (paramId: number, status: string) => {
    await apiFetch(`/extractions/${paramId}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: status }),
    });
    if (selectedDocId) await loadDocDetails(selectedDocId);
  };

  const handleSaveEdit = async (paramId: number) => {
    await apiFetch(`/extractions/${paramId}`, {
      method: "PATCH",
      body: JSON.stringify({ value: editValue, review_status: "Approved" }),
    });
    setEditingId(null);
    if (selectedDocId) await loadDocDetails(selectedDocId);
  };

  const currentPageObj = pages.find((p) => p.page_number === activePage) || pages[0];
  const visibleExtractions = filterLowConf
    ? extractions.filter((e) => e.confidence_score < 0.8)
    : extractions;

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Three-Panel Document Review Workspace
          </h1>
          <p className="text-xs text-[#4B607F]">
            Click any extracted parameter to highlight its original source evidence.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="text-xs border border-[#DCE4EE] rounded-md px-2.5 py-2 bg-white text-[#142B49]"
          >
            <option value="Process Data Sheet">Process Data Sheet</option>
            <option value="Project Specification">Project Specification</option>
            <option value="MDS Template">MDS Template</option>
            <option value="Supporting Engineering Document">Supporting Document</option>
          </select>

          <label className="cursor-pointer inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold bg-[#2478D4] text-white hover:bg-[#1C62B0]">
            <input
              type="file"
              multiple
              accept=".pdf,.xlsx,.xls,.docx,.doc,.csv,.txt"
              onChange={handleUpload}
              className="hidden"
            />
            <FileUp className="w-4 h-4" />
            {uploading ? "Uploading..." : "Upload & Process"}
          </label>
        </div>
      </div>

      {/* 3-Panel Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[600px]">
        {/* Left Panel: Files & Pages */}
        <Card className="lg:col-span-3 bg-white border-[#DCE4EE]">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-[#142B49]">
              Project Files ({docs.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {docs.length === 0 ? (
              <p className="text-xs text-[#4B607F] py-6 text-center">
                No documents uploaded yet.
              </p>
            ) : (
              docs.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => setSelectedDocId(d.id)}
                  className={`w-full text-left p-2.5 rounded-md border text-xs transition-colors ${
                    selectedDocId === d.id
                      ? "bg-[#E9F3FF] border-[#2478D4] text-[#142B49]"
                      : "bg-white border-[#DCE4EE] hover:bg-[#F7F9FC]"
                  }`}
                >
                  <div className="flex items-center gap-1.5 font-semibold truncate">
                    <FileText className="w-3.5 h-3.5 text-[#2478D4] shrink-0" />
                    <span className="truncate">{d.filename}</span>
                  </div>
                  <div className="flex items-center justify-between mt-1 text-[11px] text-[#4B607F]">
                    <span>{d.category}</span>
                    <Badge variant="outline" className="text-[10px]">
                      {d.processing_status}
                    </Badge>
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        {/* Center Panel: Source Viewer */}
        <Card className="lg:col-span-5 bg-white border-[#DCE4EE] flex flex-col">
          <CardHeader className="pb-2 flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-semibold text-[#142B49]">
              Source Evidence Viewer
            </CardTitle>
            <div className="flex items-center gap-1.5">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setZoom((z) => Math.max(75, z - 10))}
                className="h-7 px-2"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </Button>
              <span className="text-xs text-[#4B607F] w-10 text-center">{zoom}%</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setZoom((z) => Math.min(140, z + 10))}
                className="h-7 px-2"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col gap-3">
            {pages.length > 1 && (
              <div className="flex items-center gap-1.5 flex-wrap">
                {pages.map((p) => (
                  <button
                    key={p.page_number}
                    type="button"
                    onClick={() => setActivePage(p.page_number)}
                    className={`px-2 py-1 rounded text-xs font-medium border ${
                      activePage === p.page_number
                        ? "bg-[#2478D4] text-white border-[#2478D4]"
                        : "bg-white text-[#4B607F] border-[#DCE4EE]"
                    }`}
                  >
                    {p.sheet_name || `Page ${p.page_number}`}
                  </button>
                ))}
              </div>
            )}

            <div
              className="flex-1 rounded-lg border border-[#DCE4EE] bg-[#F7F9FC] p-4 overflow-y-auto font-mono whitespace-pre-wrap leading-relaxed text-[#142B49]"
              style={{ fontSize: `${Math.round(12 * (zoom / 100))}px` }}
            >
              {activeSnippet && (
                <div className="mb-3 p-2.5 rounded border-2 border-[#2478D4] bg-[#E9F3FF] text-[#142B49]">
                  <p className="text-[10px] font-bold uppercase text-[#2478D4] mb-1">
                    Highlighted Source Evidence
                  </p>
                  {activeSnippet}
                </div>
              )}
              {currentPageObj?.raw_text ||
                "Select a processed document on the left to inspect its pages or Excel sheets."}
            </div>
          </CardContent>
        </Card>

        {/* Right Panel: Extracted Data */}
        <Card className="lg:col-span-4 bg-white border-[#DCE4EE] flex flex-col">
          <CardHeader className="pb-2 flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-semibold text-[#142B49]">
              Extracted Parameters ({visibleExtractions.length})
            </CardTitle>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setFilterLowConf((v) => !v)}
                className={`px-2 py-1 rounded text-[11px] font-medium border flex items-center gap-1 ${
                  filterLowConf
                    ? "bg-[#C47B20]/15 text-[#C47B20] border-[#C47B20]"
                    : "bg-white text-[#4B607F] border-[#DCE4EE]"
                }`}
              >
                <AlertTriangle className="w-3 h-3" /> &lt;80%
              </button>
              {selectedDocId && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    apiFetch(`/documents/${selectedDocId}/process`, { method: "POST" }).then(() =>
                      loadDocDetails(selectedDocId)
                    )
                  }
                  className="h-7 px-2 text-xs"
                >
                  <RefreshCw className="w-3 h-3" />
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent className="flex-1 overflow-y-auto space-y-2.5">
            {visibleExtractions.map((item) => {
              const pct = Math.round(item.confidence_score * 100);
              const lowConf = pct < 80;
              return (
                <div
                  key={item.id}
                  onClick={() => {
                    setActivePage(item.evidence.page_number || 1);
                    setActiveSnippet(item.evidence.snippet || item.value);
                  }}
                  className="p-3 rounded-lg border border-[#DCE4EE] hover:border-[#2478D4] cursor-pointer space-y-2 bg-white"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold text-[#142B49]">
                        {item.parameter_name}
                      </p>
                      <p className="text-[11px] text-[#4B607F]">
                        p.{item.evidence.page_number} •{" "}
                        {item.normalized_value !== null && item.normalized_value !== undefined
                          ? `SI: ${item.normalized_value} ${item.normalized_unit || ""}`
                          : "Qualitative"}
                      </p>
                    </div>
                    <Badge
                      className={`text-[10px] ${
                        item.review_status === "Approved"
                          ? "bg-[#21865B]/15 text-[#21865B]"
                          : item.review_status === "Rejected"
                          ? "bg-[#D64545]/15 text-[#D64545]"
                          : lowConf
                          ? "bg-[#C47B20]/15 text-[#C47B20]"
                          : "bg-[#E9F3FF] text-[#2478D4]"
                      }`}
                    >
                      {item.review_status}
                    </Badge>
                  </div>

                  {editingId === item.id ? (
                    <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                      <Input
                        value={editValue}
                        onChange={(e) => setEditValue(e.target.value)}
                        className="h-7 text-xs"
                      />
                      <Button size="sm" className="h-7 px-2 bg-[#21865B] text-white" onClick={() => handleSaveEdit(item.id)}>
                        Save
                      </Button>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between">
                      <span
                        onDoubleClick={(e) => {
                          e.stopPropagation();
                          setEditingId(item.id);
                          setEditValue(item.value);
                        }}
                        className="text-sm font-semibold text-[#142B49]"
                        title="Double-click to edit"
                      >
                        {item.value} {item.original_unit || ""}
                      </span>
                      <span
                        className={`text-xs font-semibold ${
                          lowConf ? "text-[#D64545]" : "text-[#21865B]"
                        }`}
                      >
                        {pct}% conf
                      </span>
                    </div>
                  )}

                  <div className="flex items-center gap-1.5 pt-1" onClick={(e) => e.stopPropagation()}>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleDecision(item.id, "Approved")}
                      className="h-6 px-2 text-[11px] text-[#21865B] border-[#21865B]/30"
                    >
                      <Check className="w-3 h-3 mr-1" /> Approve
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleDecision(item.id, "Rejected")}
                      className="h-6 px-2 text-[11px] text-[#D64545] border-[#D64545]/30"
                    >
                      <X className="w-3 h-3 mr-1" /> Reject
                    </Button>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
