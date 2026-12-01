"use client";

import React, { useEffect, useState } from "react";
import { History } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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

interface AuditItem {
  id: number;
  action: string;
  actor_email: string;
  actor_role: string;
  details: string;
  created_at: string;
}

export default function AuditLogsPage() {
  const projectId = useProjectId();
  const [events, setEvents] = useState<AuditItem[]>([]);

  useEffect(() => {
    apiFetch<AuditItem[]>(`/audit-events?project_id=${projectId}`)
      .then(setEvents)
      .catch(() => {});
  }, [projectId]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#142B49]">Audit Trail &amp; Governance</h1>
        <p className="text-sm text-[#4B607F]">
          Immutable-style activity log tracking authentication, uploads, overrides, and approvals.
        </p>
      </div>

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <History className="w-4 h-4 text-[#2478D4]" /> Project Audit Events
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Timestamp</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Actor</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Details</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {events.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="text-xs text-[#4B607F]">
                    {new Date(e.created_at).toLocaleString()}
                  </TableCell>
                  <TableCell className="font-mono text-xs font-semibold text-[#2478D4]">
                    {e.action}
                  </TableCell>
                  <TableCell className="text-xs">{e.actor_email || "system"}</TableCell>
                  <TableCell className="text-xs text-[#4B607F]">{e.actor_role}</TableCell>
                  <TableCell className="text-xs">{e.details}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
