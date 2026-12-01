"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Printer, FileBarChart2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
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

const REPORT_TYPES = [
  { id: "extracted_data", label: "Extracted Engineering Data" },
  { id: "validation", label: "Validation Report" },
  { id: "mds", label: "Mechanical Data Sheet (MDS)" },
  { id: "vendor_comparison", label: "Vendor Comparison Report" },
  { id: "tbe", label: "Technical Bid Evaluation (TBE)" },
  { id: "deviations", label: "Deviation Register" },
  { id: "clarifications", label: "Vendor Clarification Questions" },
];

export default function ReportsCenterPage() {
  const projectId = useProjectId();
  const [selectedType, setSelectedType] = useState("tbe");
  const [report, setReport] = useState<{
    title: string;
    rows: Array<Record<string, string>>;
  } | null>(null);

  const loadReport = useCallback(async () => {
    try {
      const res = await apiFetch<{ title: string; rows: Array<Record<string, string>> }>(
        `/projects/${projectId}/reports/${selectedType}`
      );
      setReport(res);
    } catch {
      setReport(null);
    }
  }, [projectId, selectedType]);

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
  }, [projectId, selectedType]);

  const downloadCSV = () => {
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
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">Reports Center</h1>
          <p className="text-sm text-[#4B607F]">
            Generate, preview, and export all engineering &amp; procurement reports in one place.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            onClick={downloadCSV}
            disabled={!report || report.rows.length === 0}
          >
            <Download className="w-4 h-4 mr-1.5" /> Excel / CSV
          </Button>
          <Button
            variant="outline"
            onClick={downloadJSON}
            disabled={!report}
          >
            <Download className="w-4 h-4 mr-1.5" /> JSON
          </Button>
          <Button
            onClick={() => window.print()}
            disabled={!report || report.rows.length === 0}
            className="bg-[#2478D4] hover:bg-[#1C62B0] text-white"
          >
            <Printer className="w-4 h-4 mr-1.5" /> Print / PDF
          </Button>
        </div>
      </div>

      {/* Report Selector Pills */}
      <div className="flex flex-wrap gap-2 print:hidden">
        {REPORT_TYPES.map((rt) => (
          <button
            key={rt.id}
            type="button"
            onClick={() => setSelectedType(rt.id)}
            className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
              selectedType === rt.id
                ? "bg-[#2478D4] text-white border-[#2478D4]"
                : "bg-white text-[#4B607F] border-[#DCE4EE] hover:text-[#142B49]"
            }`}
          >
            {rt.label}
          </button>
        ))}
      </div>

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <FileBarChart2 className="w-4 h-4 text-[#2478D4]" />
            {report?.title || "Report Preview"}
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
