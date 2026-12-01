"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  FileUp,
  Play,
  Trash2,
  AlertTriangle,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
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

interface DocItem {
  id: number;
  filename: string;
  category: string;
  vendor_name?: string | null;
  file_size: number;
  processing_status: string;
  extracted_count: number;
  error_message?: string | null;
  page_count: number;
}

const CATEGORIES = [
  "Process Data Sheet",
  "Project Specification",
  "MDS Template",
  "Vendor Technical Offer",
  "Supporting Document",
];

const REQUIRED_TYPES = [
  "Process Data Sheet",
  "Project Specification",
  "Vendor Technical Offer",
];

const PIPELINE_STAGES = [
  "1. Uploading documents",
  "2. Reading documents",
  "3. Identifying document types",
  "4. Extracting engineering parameters",
  "5. Validating extracted data",
  "6. Preparing review workspace",
];

function formatBytes(bytes: number): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function UnifiedDocumentCenter() {
  const projectId = useProjectId();
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [stageIdx, setStageIdx] = useState<number>(-1);
  const [duplicateWarn, setDuplicateWarn] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadDocs = useCallback(async () => {
    try {
      const list = await apiFetch<DocItem[]>(`/projects/${projectId}/documents`);
      setDocs(list);
    } catch {
      // ignore
    }
  }, [projectId]);

  useEffect(() => {
    let active = true;
    apiFetch<DocItem[]>(`/projects/${projectId}/documents`)
      .then((list) => {
        if (active) setDocs(list);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId]);

  const handleFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;
    setError(null);
    setDuplicateWarn(null);
    setSuccessMsg(null);
    setUploading(true);
    setStageIdx(0);

    const dups: string[] = [];
    try {
      for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("project_id", String(projectId));
        fd.append("category", "Auto");
        const res = await apiFetch<{
          filename: string;
          category: string;
          deduplicated: boolean;
        }>("/documents/upload", {
          method: "POST",
          body: fd,
        });
        if (res.deduplicated) {
          dups.push(res.filename);
        }
      }
      setStageIdx(2);
      if (dups.length > 0) {
        setDuplicateWarn(
          `Duplicate file(s) detected via SHA-256 and skipped re-upload: ${dups.join(", ")}`
        );
      }
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      setStageIdx(-1);
    }
  };

  const handleCategoryChange = async (docId: number, newCategory: string) => {
    await apiFetch(`/documents/${docId}/category`, {
      method: "PATCH",
      body: JSON.stringify({ category: newCategory }),
    });
    await loadDocs();
  };

  const handleDelete = async (docId: number) => {
    await apiFetch(`/documents/${docId}`, { method: "DELETE" });
    await loadDocs();
  };

  const handleProcessAll = async () => {
    setError(null);
    setSuccessMsg(null);
    setProcessing(true);
    setStageIdx(1);
    try {
      setStageIdx(3);
      const res = await apiFetch<{
        processed: Array<{
          filename: string;
          status: string;
          extracted_count: number;
          error?: string;
        }>;
      }>(`/projects/${projectId}/process-all`, { method: "POST" });

      setStageIdx(4);
      await loadDocs();
      setStageIdx(5);

      const failed = res.processed.filter((p) => p.status === "Failed");
      const totalParams = res.processed.reduce(
        (acc, p) => acc + (p.extracted_count || 0),
        0
      );
      if (failed.length > 0) {
        setError(
          `Processed with ${failed.length} error(s): ${failed
            .map((f) => `${f.filename} (${f.error || "Extraction failed"})`)
            .join("; ")}`
        );
      } else {
        setSuccessMsg(
          `Successfully processed ${res.processed.length} document(s) and persisted ${totalParams} extracted parameters.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Processing failed");
    } finally {
      setProcessing(false);
    }
  };

  const presentCategories = new Set(docs.map((d) => d.category));
  const missingRequired = REQUIRED_TYPES.filter((t) => !presentCategories.has(t));
  const totalExtracted = docs.reduce((acc, d) => acc + (d.extracted_count || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">Unified Document Center</h1>
          <p className="text-sm text-[#4B607F]">
            Drop all PDS, Specifications, MDS Templates, and Vendor Offers together — EngiAI identifies document types automatically.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            onClick={handleProcessAll}
            disabled={processing || docs.length === 0}
            className="bg-[#2478D4] hover:bg-[#1C62B0] text-white"
          >
            <Play className="w-4 h-4 mr-1.5" />
            {processing ? "Processing All..." : "Process All Documents"}
          </Button>
          {totalExtracted > 0 && (
            <Link href="/app/review">
              <Button className="bg-[#21865B] hover:bg-[#196A48] text-white">
                Engineering Review <ArrowRight className="w-4 h-4 ml-1.5" />
              </Button>
            </Link>
          )}
        </div>
      </div>

      {/* Multi-file Drag and Drop */}
      <Card className="bg-white border-[#DCE4EE]">
        <CardContent className="p-6 space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              if (e.dataTransfer.files) void handleFiles(e.dataTransfer.files);
            }}
            className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors ${
              dragging
                ? "border-[#2478D4] bg-[#E9F3FF]"
                : "border-[#DCE4EE] bg-[#F7F9FC] hover:border-[#2478D4]/60"
            }`}
          >
            <FileUp className="w-8 h-8 text-[#2478D4] mx-auto mb-2" />
            <p className="text-sm font-semibold text-[#142B49]">
              Drag &amp; drop multiple engineering files here (PDF, XLSX, XLS, DOCX, DOC)
            </p>
            <p className="text-xs text-[#4B607F] mt-1">
              Upload PDS, Specifications, MDS Templates, and Vendor Offers in one batch.
            </p>
            <label className="inline-block mt-3">
              <input
                type="file"
                multiple
                accept=".pdf,.xlsx,.xls,.docx,.doc,.csv,.txt"
                onChange={(e) => {
                  if (e.target.files) void handleFiles(e.target.files);
                }}
                className="hidden"
              />
              <span className="cursor-pointer inline-flex items-center px-4 py-2 rounded-md text-xs font-semibold bg-[#2478D4] text-white hover:bg-[#1C62B0]">
                {uploading ? "Uploading..." : "Select Files"}
              </span>
            </label>
          </div>

          {/* 6-Stage Meaningful Progress */}
          {stageIdx >= 0 && (
            <div className="p-3 rounded-md bg-[#E9F3FF] border border-[#2478D4]/30 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-[#142B49]">
                <span>{PIPELINE_STAGES[stageIdx]}</span>
                <span>{Math.round(((stageIdx + 1) / PIPELINE_STAGES.length) * 100)}%</span>
              </div>
              <Progress
                value={((stageIdx + 1) / PIPELINE_STAGES.length) * 100}
                className="h-2"
              />
            </div>
          )}

          {duplicateWarn && (
            <div className="flex items-center gap-2 p-3 rounded-md bg-[#C47B20]/10 border border-[#C47B20]/30 text-[#C47B20] text-xs">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{duplicateWarn}</span>
            </div>
          )}

          {error && (
            <div className="flex items-center justify-between gap-2 p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-[#D64545] text-xs">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
              <Button size="sm" variant="outline" onClick={handleProcessAll} className="h-7 text-xs">
                <RefreshCw className="w-3 h-3 mr-1" /> Retry
              </Button>
            </div>
          )}

          {successMsg && (
            <div className="flex items-center gap-2 p-3 rounded-md bg-[#21865B]/10 border border-[#21865B]/30 text-[#21865B] text-xs font-medium">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Missing Required Document Types Warning */}
      {missingRequired.length > 0 && (
        <div className="flex items-center gap-2 p-3 rounded-md bg-[#C47B20]/10 border border-[#C47B20]/30 text-xs text-[#142B49]">
          <AlertTriangle className="w-4 h-4 text-[#C47B20] shrink-0" />
          <span>
            <strong>Recommended documents not yet uploaded:</strong>{" "}
            {missingRequired.join(", ")}
          </span>
        </div>
      )}

      {/* Uploaded Documents Table */}
      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold">
            Project Documents ({docs.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {docs.length === 0 ? (
            <p className="text-sm text-[#4B607F] py-8 text-center">
              No documents uploaded yet. Drag and drop your PDS, Specification, or Vendor Offer files above.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>File Name</TableHead>
                  <TableHead>Size</TableHead>
                  <TableHead>Detected Document Type (Editable)</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Extracted</TableHead>
                  <TableHead className="text-right">Remove</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {docs.map((d) => (
                  <TableRow key={d.id}>
                    <TableCell className="font-medium text-[#142B49]">
                      {d.filename}
                      {d.vendor_name && (
                        <span className="block text-[11px] text-[#2478D4]">
                          Vendor: {d.vendor_name}
                        </span>
                      )}
                      {d.error_message && (
                        <span className="block text-[11px] text-[#D64545]">
                          {d.error_message}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-[#4B607F]">
                      {formatBytes(d.file_size)}
                    </TableCell>
                    <TableCell>
                      <select
                        value={d.category}
                        onChange={(e) => handleCategoryChange(d.id, e.target.value)}
                        className="text-xs border border-[#DCE4EE] rounded px-2 py-1 bg-white text-[#142B49]"
                      >
                        {CATEGORIES.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </TableCell>
                    <TableCell>
                      <Badge
                        className={
                          d.processing_status === "Completed"
                            ? "bg-[#21865B]/15 text-[#21865B]"
                            : d.processing_status === "Failed"
                            ? "bg-[#D64545]/15 text-[#D64545]"
                            : "bg-[#E9F3FF] text-[#2478D4]"
                        }
                      >
                        {d.processing_status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs font-semibold text-[#142B49]">
                      {d.extracted_count} fields
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleDelete(d.id)}
                        className="text-[#4B607F] hover:text-[#D64545]"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
