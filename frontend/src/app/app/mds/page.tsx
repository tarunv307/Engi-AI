"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Lock, Plus, Printer, Download, ArrowRight } from "lucide-react";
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
import { API_V1_URL, apiFetch, getAuthToken, openAuthenticatedBlob } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface MDSItem {
  id?: number;
  parameter_group: string;
  parameter_key: string;
  parameter_name: string;
  required_value: string;
  unit?: string | null;
  normalized_value?: number | null;
  normalized_unit?: string | null;
  criticality: string;
  comparison_operator?: string;
  source_page?: number | null;
  approved?: boolean;
}

export default function MDSWorkspacePage() {
  const projectId = useProjectId();
  const [items, setItems] = useState<MDSItem[]>([]);
  const [versionInfo, setVersionInfo] = useState<{ version_number: number; status: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    apiFetch<{ active_version: { version_number: number; status: string } | null; items: MDSItem[] }>(
      `/mds/${projectId}`
    )
      .then((res) => {
        setVersionInfo(res.active_version);
        setItems(res.items || []);
      })
      .catch(() => {});
  }, [projectId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleGenerate = async () => {
    setMsg(null);
    await apiFetch(`/mds/${projectId}/generate`, { method: "POST" });
    setMsg("Generated new MDS Draft from extracted project parameters.");
    load();
  };

  const handleSave = async () => {
    setMsg(null);
    await apiFetch(`/mds/${projectId}/items`, {
      method: "PUT",
      body: JSON.stringify(items),
    });
    setMsg("Saved MDS Draft.");
    load();
  };

  const handleApprove = async () => {
    setMsg(null);
    await apiFetch(`/mds/${projectId}/items`, {
      method: "PUT",
      body: JSON.stringify(items),
    });
    await apiFetch(`/mds/${projectId}/approve`, { method: "POST" });
    setMsg("MDS approved and locked as controlled procurement baseline.");
    load();
  };

  const exportCSV = async () => {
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
  };

  const locked = versionInfo?.status === "Locked";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            MDS Engineering Workspace
          </h1>
          <p className="text-sm text-[#4B607F]">
            Review, configure criticality, and lock the Mechanical Data Sheet before issuing vendor RFQs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={handleGenerate}>
            <Plus className="w-4 h-4 mr-1.5" /> Generate from Extractions
          </Button>
          {!locked && items.length > 0 && (
            <>
              <Button variant="outline" onClick={handleSave}>
                Save Draft
              </Button>
              <Button onClick={handleApprove} className="bg-[#21865B] hover:bg-[#196A48] text-white">
                <CheckCircle2 className="w-4 h-4 mr-1.5" /> Approve &amp; Lock MDS
              </Button>
            </>
          )}
          <Button variant="outline" onClick={exportCSV} disabled={items.length === 0}>
            <Download className="w-4 h-4 mr-1.5" /> Excel/CSV
          </Button>
          <Button
            variant="outline"
            disabled={items.length === 0}
            onClick={() =>
              openAuthenticatedBlob(
                `/projects/${projectId}/reports/mds/pdf?download=true`,
                `engiai-mds-project-${projectId}.pdf`
              )
            }
          >
            <Printer className="w-4 h-4 mr-1.5" /> PDF
          </Button>
          {locked && (
            <Link href="/app/vendors">
              <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
                Compare Vendors <ArrowRight className="w-4 h-4 ml-1.5" />
              </Button>
            </Link>
          )}
        </div>
      </div>

      {msg && (
        <div className="p-3 rounded-md bg-[#21865B]/10 border border-[#21865B]/30 text-[#21865B] text-sm">
          {msg}
        </div>
      )}

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base font-semibold">
            Controlled Mechanical Data Sheet
          </CardTitle>
          {versionInfo && (
            <Badge className={locked ? "bg-[#21865B] text-white gap-1" : "bg-[#E9F3FF] text-[#2478D4]"}>
              {locked && <Lock className="w-3 h-3" />}
              v{versionInfo.version_number} • {versionInfo.status}
            </Badge>
          )}
        </CardHeader>
        <CardContent>
          {items.length === 0 ? (
            <p className="text-sm text-[#4B607F] py-8 text-center">
              Click &ldquo;Generate from Extractions&rdquo; after processing a PDS document.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Group</TableHead>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Required Value</TableHead>
                  <TableHead>Unit</TableHead>
                  <TableHead>SI Normalized</TableHead>
                  <TableHead>Criticality</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((item, idx) => (
                  <TableRow key={item.parameter_key + idx}>
                    <TableCell className="text-xs text-[#4B607F]">{item.parameter_group}</TableCell>
                    <TableCell className="font-medium text-[#142B49]">{item.parameter_name}</TableCell>
                    <TableCell>
                      <Input
                        value={item.required_value}
                        disabled={locked}
                        onChange={(e) => {
                          const next = [...items];
                          next[idx] = { ...next[idx], required_value: e.target.value };
                          setItems(next);
                        }}
                        className="h-8 text-xs w-36"
                      />
                    </TableCell>
                    <TableCell>
                      <Input
                        value={item.unit || ""}
                        disabled={locked}
                        onChange={(e) => {
                          const next = [...items];
                          next[idx] = { ...next[idx], unit: e.target.value };
                          setItems(next);
                        }}
                        className="h-8 text-xs w-24"
                      />
                    </TableCell>
                    <TableCell className="font-mono text-xs text-[#4B607F]">
                      {item.normalized_value !== null && item.normalized_value !== undefined
                        ? `${item.normalized_value} ${item.normalized_unit || ""}`
                        : "—"}
                    </TableCell>
                    <TableCell>
                      <select
                        value={item.criticality}
                        disabled={locked}
                        onChange={(e) => {
                          const next = [...items];
                          next[idx] = { ...next[idx], criticality: e.target.value };
                          setItems(next);
                        }}
                        className="h-8 text-xs border border-[#DCE4EE] rounded px-2 bg-white"
                      >
                        <option value="Mandatory">Mandatory</option>
                        <option value="Desired">Desired</option>
                        <option value="Optional">Optional</option>
                        <option value="Informational">Informational</option>
                        <option value="Illustrative">Illustrative</option>
                      </select>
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
