"use client";

import React, { useEffect, useState } from "react";
import { Download, Eye, FileBarChart2, RefreshCw } from "lucide-react";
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
import { API_V1_URL, apiFetch, getAuthToken, openAuthenticatedBlob } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

const REPORT_TYPES = [
  { id: "mds", label: "Mechanical Data Sheet (MDS)", orientation: "Portrait" },
  { id: "extracted_data", label: "Engineering Document Extraction Report", orientation: "Portrait" },
  { id: "validation", label: "Engineering Validation Report", orientation: "Portrait" },
  { id: "tbe", label: "Vendor Technical Bid Evaluation (TBE)", orientation: "Landscape" },
  { id: "deviations", label: "Vendor Deviation Register", orientation: "Portrait" },
  { id: "clarifications", label: "Vendor Clarification Report", orientation: "Portrait" },
  { id: "complete", label: "Complete Project Engineering Report", orientation: "Landscape" },
];

export default function ReportsCenterPage() {
  const projectId = useProjectId();
  const [selectedType, setSelectedType] = useState("mds");
  const [report, setReport] = useState<{
    title: string;
    rows: Array<Record<string, string>>;
  } | null>(null);
  const [reloadTick, setReloadTick] = useState(0);
  const [projectCode, setProjectCode] = useState<string>(`PRJ${projectId}`);

  useEffect(() => {
    apiFetch<Array<{ id: number; code: string }>>("/projects")
      .then((list) => {
        const match = list.find((p) => String(p.id) === String(projectId));
        if (match?.code) setProjectCode(match.code);
      })
      .catch(() => {});
  }, [projectId]);

  useEffect(() => {
    let active = true;
    apiFetch<{ title: string; rows: Array<Record<string, string>> }>(
      `/projects/${projectId}/reports/${selectedType}`
    )
      .then((res) => {
        if (active) setReport(res);
      })
      .catch(() => {
        if (active) setReport(null);
      });
    return () => {
      active = false;
    };
  }, [projectId, selectedType, reloadTick]);

  const downloadCSV = async () => {
    if (selectedType === "mds") {
      const token = getAuthToken();
      const res = await fetch(`${API_V1_URL}/mds/${projectId}/export/csv`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `engiai-mds-project-${projectId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      return;
    }
    if (!report || report.rows.length === 0) return;
    const cols = Object.keys(report.rows[0]);
    const header = cols.map((c) => `"${c}"`).join(",") + "\n";
    const body = report.rows
      .map((r) => cols.map((c) => `"${String(r[c] ?? "").replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([header + body], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `engiai-${selectedType}-project-${projectId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadJSON = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `engiai-${selectedType}-project-${projectId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const columns = report && report.rows.length > 0 ? Object.keys(report.rows[0]) : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Engineering Reports Center
          </h1>
          <p className="text-sm text-[#4B607F]">
            Generate, preview, and download formal engineering PDF reports with cover pages, document control, and full traceability.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={() => setReloadTick((t) => t + 1)}>
            <RefreshCw className="w-4 h-4 mr-1.5" /> Regenerate
          </Button>
          <Button variant="outline" onClick={downloadCSV}>
            <Download className="w-4 h-4 mr-1.5" /> CSV / Excel
          </Button>
          <Button variant="outline" onClick={downloadJSON} disabled={!report}>
            <Download className="w-4 h-4 mr-1.5" /> JSON
          </Button>
          <Button
            variant="outline"
            onClick={() => openAuthenticatedBlob(`/projects/${projectId}/reports/${selectedType}/pdf`)}
          >
            <Eye className="w-4 h-4 mr-1.5" /> Preview PDF
          </Button>
          <Button
            className="bg-[#2478D4] hover:bg-[#1C62B0] text-white"
            onClick={() =>
              openAuthenticatedBlob(
                `/projects/${projectId}/reports/${selectedType}/pdf?download=true`,
                `engiai-${selectedType}-project-${projectId}.pdf`
              )
            }
          >
            <Download className="w-4 h-4 mr-1.5" /> Download PDF
          </Button>
        </div>
      </div>

      {/* Report Catalog */}
      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold">Available Engineering Reports</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Report Name</TableHead>
                <TableHead>Document No.</TableHead>
                <TableHead>Layout</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {REPORT_TYPES.map((rt) => (
                <TableRow
                  key={rt.id}
                  onClick={() => setSelectedType(rt.id)}
                  className={`cursor-pointer ${
                    selectedType === rt.id ? "bg-[#E9F3FF]/70" : "hover:bg-[#F7F9FC]"
                  }`}
                >
                  <TableCell className="font-medium text-xs text-[#142B49]">
                    {rt.label}
                  </TableCell>
                  <TableCell className="font-mono text-xs text-[#4B607F]">
                    ENGIAI-{projectCode}-{rt.id.toUpperCase()}-001
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline" className="text-[10px]">
                      {rt.orientation}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right space-x-2" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => openAuthenticatedBlob(`/projects/${projectId}/reports/${rt.id}/pdf`)}
                      className="text-xs font-semibold text-[#2478D4] hover:underline"
                    >
                      Preview PDF
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        openAuthenticatedBlob(
                          `/projects/${projectId}/reports/${rt.id}/pdf?download=true`,
                          `engiai-${rt.id}-project-${projectId}.pdf`
                        )
                      }
                      className="text-xs font-semibold text-[#21865B] hover:underline"
                    >
                      Download
                    </button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Live Data Preview */}
      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <FileBarChart2 className="w-4 h-4 text-[#2478D4]" />
            {report?.title || "Report Data Preview"}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!report || report.rows.length === 0 ? (
            <p className="text-sm text-[#4B607F] py-8 text-center">
              No records available for this report yet. Complete the earlier workflow steps first.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  {columns.map((c) => (
                    <TableHead key={c}>{c}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {report.rows.map((r, idx) => (
                  <TableRow key={idx}>
                    {columns.map((c) => (
                      <TableCell key={c} className="text-xs text-[#142B49]">
                        {r[c]}
                      </TableCell>
                    ))}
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
