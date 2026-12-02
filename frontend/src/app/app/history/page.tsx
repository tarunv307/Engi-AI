"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Archive, Download, FolderOpen, Trash2, FileText, RefreshCw } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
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

interface SavedDoc {
  id: number;
  filename: string;
  category: string;
  processing_status: string;
  storage_backend: string;
  file_available: boolean;
}

interface SavedAnalysis {
  project_id: number;
  code: string;
  name: string;
  equipment_type: string;
  applicable_code: string;
  analysis_status: string;
  created_at: string;
  parameter_count: number;
  mds_version?: number | null;
  mds_status?: string | null;
  has_tbe: boolean;
  available_reports: string[];
  documents: SavedDoc[];
}

export default function MyAnalysesPage() {
  const router = useRouter();
  const [items, setItems] = useState<SavedAnalysis[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await apiFetch<SavedAnalysis[]>("/analyses");
      setItems(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load saved analyses");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    apiFetch<SavedAnalysis[]>("/analyses")
      .then((list) => {
        if (active) setItems(list);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load saved analyses");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleReopen = (projectId: number, destination: string) => {
    window.localStorage.setItem("engiai3_project_id", String(projectId));
    window.dispatchEvent(new CustomEvent("engiai3-project-changed", { detail: String(projectId) }));
    router.push(destination);
  };

  const handleDelete = async (item: SavedAnalysis) => {
    if (!window.confirm(`Delete saved analysis '${item.code} — ${item.name}' and all its stored files?`)) {
      return;
    }
    try {
      await apiFetch(`/analyses/${item.project_id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete analysis");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49] flex items-center gap-2">
            <Archive className="w-6 h-6 text-[#2478D4]" />
            My Analyses &amp; Project History
          </h1>
          <p className="text-sm text-[#4B607F]">
            Reopen saved engineering analyses without re-uploading documents, download original files or reports, or delete saved projects.
          </p>
        </div>
        <Button variant="outline" onClick={load} disabled={loading}>
          <RefreshCw className="w-4 h-4 mr-1.5" /> Refresh
        </Button>
      </div>

      {error && (
        <div className="p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-xs text-[#D64545]">
          {error}
        </div>
      )}

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold">Saved Engineering Analyses ({items.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-[#4B607F]">Loading saved analyses...</p>
          ) : items.length === 0 ? (
            <p className="text-sm text-[#4B607F]">
              No saved analyses found. Use Guided Workflow and click Save Analysis to persist an analysis.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Project / Code</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Upload Date</TableHead>
                  <TableHead>Documents &amp; Originals</TableHead>
                  <TableHead>Reports</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((item) => (
                  <TableRow key={item.project_id}>
                    <TableCell>
                      <p className="text-xs font-bold text-[#142B49]">{item.code}</p>
                      <p className="text-xs text-[#4B607F]">{item.name}</p>
                      <p className="text-[11px] text-[#4B607F]">{item.parameter_count} parameters</p>
                    </TableCell>
                    <TableCell>
                      <Badge className="bg-[#E9F3FF] text-[#2478D4]">{item.analysis_status}</Badge>
                      {item.mds_status && (
                        <p className="text-[11px] text-[#4B607F] mt-1">
                          MDS v{item.mds_version}: {item.mds_status}
                        </p>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-[#4B607F]">
                      {new Date(item.created_at).toLocaleDateString()}
                    </TableCell>
                    <TableCell className="space-y-1">
                      {item.documents.length === 0 ? (
                        <span className="text-xs text-[#4B607F]">—</span>
                      ) : (
                        item.documents.map((d) => (
                          <div key={d.id} className="flex items-center gap-1.5 text-xs">
                            <FileText className="w-3 h-3 text-[#4B607F] shrink-0" />
                            <span className="truncate max-w-[160px]" title={d.filename}>{d.filename}</span>
                            {d.file_available ? (
                              <button
                                type="button"
                                onClick={() => openAuthenticatedBlob(`/documents/${d.id}/file`, d.filename)}
                                className="text-[11px] text-[#2478D4] hover:underline font-semibold"
                              >
                                Download
                              </button>
                            ) : (
                              <span className="text-[10px] text-[#D64545]">(Missing)</span>
                            )}
                          </div>
                        ))
                      )}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {item.available_reports.map((rt) => (
                          <Button
                            key={rt}
                            size="sm"
                            variant="outline"
                            className="h-6 px-2 text-[10px]"
                            onClick={() =>
                              openAuthenticatedBlob(
                                `/projects/${item.project_id}/reports/${rt}/pdf?download=true`,
                                `engiai-${item.code}-${rt}.pdf`
                              )
                            }
                          >
                            <Download className="w-2.5 h-2.5 mr-1" />
                            {rt.toUpperCase()}
                          </Button>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell className="text-right space-x-1 whitespace-nowrap">
                      <Button
                        size="sm"
                        className="h-7 px-2.5 text-xs bg-[#2478D4] text-white"
                        onClick={() => handleReopen(item.project_id, "/app/review")}
                      >
                        <FolderOpen className="w-3.5 h-3.5 mr-1" /> Reopen
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-xs text-[#D64545] border-[#D64545]/30"
                        onClick={() => handleDelete(item)}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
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
