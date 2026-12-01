"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Play, ShieldAlert, CheckCircle2 } from "lucide-react";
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
import { apiFetch } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface ValidationIssue {
  id: number;
  rule_id: string;
  parameter_key: string;
  severity: string;
  input_values: string;
  expected_criteria: string;
  explanation: string;
  overridden: boolean;
  override_reason?: string | null;
}

export default function ValidationPage() {
  const projectId = useProjectId();
  const [issues, setIssues] = useState<ValidationIssue[]>([]);
  const [stats, setStats] = useState<{ total_checks?: number; passed_checks?: number }>({});
  const [running, setRunning] = useState(false);

  const load = useCallback(() => {
    apiFetch<{ total_checks?: number; passed_checks?: number; issues: ValidationIssue[] }>(
      `/projects/${projectId}/validations`
    )
      .then((res) => {
        setIssues(res.issues || []);
        setStats({ total_checks: res.total_checks, passed_checks: res.passed_checks });
      })
      .catch(() => {});
  }, [projectId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    try {
      await apiFetch(`/validations/run/${projectId}`, { method: "POST" });
      load();
    } finally {
      setRunning(false);
    }
  };

  const handleOverride = async (issueId: number) => {
    const reason = window.prompt("Enter engineering justification for overriding this finding:");
    if (!reason) return;
    await apiFetch(`/validations/issues/${issueId}/override`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#142B49]">
            Deterministic Engineering Validation
          </h1>
          <p className="text-sm text-[#4B607F]">
            Rule-based verification for required fields, SI unit compatibility, ranges, and cross-document conflicts.
          </p>
        </div>
        <Button
          onClick={handleRun}
          disabled={running}
          className="bg-[#2478D4] hover:bg-[#1C62B0] text-white"
        >
          <Play className="w-4 h-4 mr-1.5" />
          {running ? "Validating..." : "Run Validation Engine"}
        </Button>
      </div>

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#C47B20]" />
            Validation Findings ({issues.length})
          </CardTitle>
          {stats.total_checks !== undefined && (
            <span className="text-xs text-[#4B607F]">
              {stats.passed_checks}/{stats.total_checks} checks passed
            </span>
          )}
        </CardHeader>
        <CardContent>
          {issues.length === 0 ? (
            <div className="py-8 text-center text-sm text-[#21865B] flex items-center justify-center gap-2">
              <CheckCircle2 className="w-4 h-4" /> No active validation issues.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Rule ID</TableHead>
                  <TableHead>Parameter</TableHead>
                  <TableHead>Severity</TableHead>
                  <TableHead>Inputs</TableHead>
                  <TableHead>Explanation</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {issues.map((iss) => (
                  <TableRow key={iss.id}>
                    <TableCell className="font-mono text-xs text-[#2478D4]">
                      {iss.rule_id}
                    </TableCell>
                    <TableCell className="font-medium">{iss.parameter_key}</TableCell>
                    <TableCell>
                      <Badge
                        className={
                          iss.severity === "Conflict"
                            ? "bg-[#C47B20]/15 text-[#C47B20]"
                            : "bg-[#D64545]/15 text-[#D64545]"
                        }
                      >
                        {iss.severity}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-[#4B607F]">{iss.input_values}</TableCell>
                    <TableCell className="text-xs text-[#142B49] max-w-xs">
                      {iss.explanation}
                      {iss.overridden && (
                        <span className="block text-[#21865B] font-medium mt-1">
                          Overridden: {iss.override_reason}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-right">
                      {!iss.overridden && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleOverride(iss.id)}
                          className="text-xs"
                        >
                          Override
                        </Button>
                      )}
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
