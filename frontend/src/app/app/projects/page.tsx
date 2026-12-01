"use client";

import React, { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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

interface ProjectItem {
  id: number;
  code: string;
  name: string;
  equipment_type: string;
  applicable_code: string;
  status: string;
}

export default function ProjectsWorkspacePage() {
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [code, setCode] = useState("PRJ-P102");
  const [name, setName] = useState("");
  const [applicableCode, setApplicableCode] = useState("API 610 (Configurable)");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiFetch<ProjectItem[]>("/projects").then(setProjects).catch(() => {});
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiFetch<ProjectItem>("/projects", {
        method: "POST",
        body: JSON.stringify({
          code,
          name,
          equipment_type: "Centrifugal Pump",
          applicable_code: applicableCode,
        }),
      });
      setName("");
      window.localStorage.setItem("engiai3_project_id", String(created.id));
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#142B49]">Engineering Projects</h1>
        <p className="text-sm text-[#4B607F]">
          Create and manage centrifugal pump procurement packages.
        </p>
      </div>

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <Plus className="w-4 h-4 text-[#2478D4]" /> New Project Package
          </CardTitle>
        </CardHeader>
        <CardContent>
          {error && <p className="text-xs text-[#D64545] mb-3">{error}</p>}
          <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
            <div className="space-y-1">
              <Label>Project Code</Label>
              <Input value={code} onChange={(e) => setCode(e.target.value)} required />
            </div>
            <div className="space-y-1">
              <Label>Project Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Booster Pump Package" required />
            </div>
            <div className="space-y-1">
              <Label>Applicable Code</Label>
              <Input value={applicableCode} onChange={(e) => setApplicableCode(e.target.value)} />
            </div>
            <Button type="submit" className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
              Create Project
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card className="bg-white border-[#DCE4EE]">
        <CardHeader>
          <CardTitle className="text-base font-semibold">Project Directory</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Name</TableHead>
                <TableHead>Equipment</TableHead>
                <TableHead>Applicable Code</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {projects.map((p) => (
                <TableRow key={p.id}>
                  <TableCell className="font-semibold text-[#2478D4]">{p.code}</TableCell>
                  <TableCell className="font-medium text-[#142B49]">{p.name}</TableCell>
                  <TableCell className="text-xs text-[#4B607F]">{p.equipment_type}</TableCell>
                  <TableCell className="text-xs text-[#4B607F]">{p.applicable_code}</TableCell>
                  <TableCell>
                    <Badge className="bg-[#E9F3FF] text-[#2478D4]">{p.status}</Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
