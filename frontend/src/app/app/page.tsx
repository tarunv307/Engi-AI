"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { ArrowRight, AlertCircle } from "lucide-react";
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

interface DashboardResponse {
  metrics: {
    active_projects: number;
    uploaded_documents: number;
    processing_jobs: number;
    failed_jobs: number;
    extracted_parameters: number;
    missing_parameters: number;
    conflicting_parameters: number;
    pending_reviews: number;
    approved_mds: number;
    active_comparisons: number;
    deviations: number;
    pending_clarifications: number;
  };
  validation_distribution: Array<{ name: string; value: number }>;
  recent_activity: Array<{
    id: number;
    action: string;
    actor_email: string;
    actor_role: string;
    details: string;
    created_at: string;
  }>;
}

const CHART_COLORS = ["#21865B", "#C47B20", "#D64545", "#2478D4"];

export default function WorkspaceDashboardPage() {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DashboardResponse>("/dashboard/metrics")
      .then(setData)
      .catch((err) => setError(err.message));
  }, []);

  const m = data?.metrics;

  const kpis = [
    { label: "Active Projects", value: m?.active_projects ?? 0 },
    { label: "Uploaded Documents", value: m?.uploaded_documents ?? 0 },
    { label: "Extracted Parameters", value: m?.extracted_parameters ?? 0 },
    { label: "Pending Engineer Reviews", value: m?.pending_reviews ?? 0 },
    { label: "Missing / Conflicting", value: (m?.missing_parameters ?? 0) + (m?.conflicting_parameters ?? 0) },
    { label: "Approved MDS", value: m?.approved_mds ?? 0 },
    { label: "TBE Comparisons", value: m?.active_comparisons ?? 0 },
    { label: "Pending Clarifications", value: m?.pending_clarifications ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Engineering Operations Overview
          </h1>
          <p className="text-sm text-[#4B607F]">
            Live metrics queried directly from PostgreSQL/SQLAlchemy records.
          </p>
        </div>
        <Link href="/app/documents">
          <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
            Open Document Review <ArrowRight className="w-4 h-4 ml-1.5" />
          </Button>
        </Link>
      </div>

      {error && (
        <div className="flex items-center gap-2 p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-[#D64545] text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi) => (
          <Card key={kpi.label} className="bg-white border-[#DCE4EE]">
            <CardContent className="p-4">
              <p className="text-xs font-medium text-[#4B607F]">{kpi.label}</p>
              <p className="text-2xl font-bold text-[#142B49] mt-1">{kpi.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-[#142B49]">
              Validation &amp; Review Distribution
            </CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.validation_distribution ?? []}>
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#4B607F" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#4B607F" }} />
                <RechartsTooltip />
                <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                  {(data?.validation_distribution ?? []).map((_, index) => (
                    <Cell key={index} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="bg-white border-[#DCE4EE]">
          <CardHeader>
            <CardTitle className="text-base font-semibold text-[#142B49]">
              Recent Engineering Activity
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Action</TableHead>
                  <TableHead>Actor</TableHead>
                  <TableHead>Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(data?.recent_activity ?? []).slice(0, 6).map((e) => (
                  <TableRow key={e.id}>
                    <TableCell className="text-xs font-semibold text-[#2478D4]">
                      {e.action}
                    </TableCell>
                    <TableCell className="text-xs text-[#4B607F]">
                      {e.actor_role}
                    </TableCell>
                    <TableCell className="text-xs text-[#142B49] max-w-[220px] truncate">
                      {e.details}
                    </TableCell>
                  </TableRow>
                ))}
                {(data?.recent_activity ?? []).length === 0 && (
                  <TableRow>
                    <TableCell colSpan={3} className="text-center text-xs text-[#4B607F] py-6">
                      No audit events recorded yet.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
