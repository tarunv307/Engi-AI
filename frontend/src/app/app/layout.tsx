"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  FolderKanban,
  FileUp,
  ClipboardCheck,
  Scale,
  FileBarChart2,
  Bot,
  ShieldAlert,
  History,
  Archive,
  Workflow,
  LogOut,
  Cpu,
  ChevronRight,
} from "lucide-react";
import { apiFetch, AuthUser, clearAuthSession, getAuthToken, getStoredUser } from "@/lib/api";

interface ProjectItem {
  id: number;
  code: string;
  name: string;
}

const PRIMARY_NAV = [
  { href: "/app", label: "Dashboard", icon: LayoutDashboard },
  { href: "/app/workflow", label: "Guided Workflow", icon: Workflow },
  { href: "/app/history", label: "My Analyses", icon: Archive },
  { href: "/app/projects", label: "Projects", icon: FolderKanban },
  { href: "/app/documents", label: "Document Center", icon: FileUp },
  { href: "/app/review", label: "Engineering Review", icon: ClipboardCheck },
  { href: "/app/vendors", label: "Vendor Comparison", icon: Scale },
  { href: "/app/reports", label: "Reports", icon: FileBarChart2 },
  { href: "/app/assistant", label: "AI Assistant", icon: Bot },
];

const ADMIN_NAV = [
  { href: "/app/validation", label: "Validation Rules", icon: ShieldAlert },
  { href: "/app/audit", label: "Audit Logs", icon: History },
];

const WORKFLOW_STEPS = [
  { label: "1. Upload", href: "/app/documents" },
  { label: "2. Identify", href: "/app/documents" },
  { label: "3. Process", href: "/app/documents" },
  { label: "4. Review", href: "/app/review" },
  { label: "5. Approve MDS", href: "/app/mds" },
  { label: "6. Compare", href: "/app/vendors" },
  { label: "7. Report", href: "/app/reports" },
];

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [activePid, setActivePid] = useState<string>("1");

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    const stored = getStoredUser();
    if (stored) {
      window.requestAnimationFrame(() => setUser(stored));
    }

    apiFetch<ProjectItem[]>("/projects")
      .then((list) => {
        setProjects(list);
        const saved = window.localStorage.getItem("engiai3_project_id");
        if (saved && list.some((p) => String(p.id) === saved)) {
          setActivePid(saved);
        } else if (list.length > 0) {
          const first = String(list[0].id);
          setActivePid(first);
          window.localStorage.setItem("engiai3_project_id", first);
        }
      })
      .catch(() => {});
  }, [router]);

  const handleProjectChange = (pid: string) => {
    setActivePid(pid);
    window.localStorage.setItem("engiai3_project_id", pid);
    window.dispatchEvent(new CustomEvent("engiai3-project-changed", { detail: pid }));
  };

  const handleLogout = () => {
    clearAuthSession();
    router.push("/login");
  };

  return (
    <div className="min-h-screen flex bg-[#F7F9FC] text-[#142B49]">
      <aside className="w-64 bg-white border-r border-[#DCE4EE] flex flex-col shrink-0 print:hidden">
        <div className="h-16 px-5 flex items-center gap-2.5 border-b border-[#DCE4EE]">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#142B49] flex items-center justify-center">
              <Cpu className="w-4 h-4 text-[#2478D4]" />
            </div>
            <div>
              <span className="font-bold text-base text-[#142B49]">EngiAI</span>
              <span className="ml-1 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-[#E9F3FF] text-[#2478D4]">
                3.0
              </span>
            </div>
          </Link>
        </div>

        <nav className="flex-1 p-3 space-y-6 overflow-y-auto">
          <div className="space-y-1">
            <p className="px-3 text-[10px] font-bold uppercase tracking-wider text-[#4B607F]">
              Engineering Workflow
            </p>
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/app"
                  ? pathname === "/app"
                  : pathname.startsWith(item.href) ||
                    (item.href === "/app/review" && pathname.startsWith("/app/mds"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-[#E9F3FF] text-[#2478D4] font-semibold"
                      : "text-[#4B607F] hover:bg-[#F7F9FC] hover:text-[#142B49]"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>

          <div className="space-y-1">
            <p className="px-3 text-[10px] font-bold uppercase tracking-wider text-[#4B607F]">
              Administration
            </p>
            {ADMIN_NAV.map((item) => {
              const Icon = item.icon;
              const isActive = pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-[#E9F3FF] text-[#2478D4] font-semibold"
                      : "text-[#4B607F] hover:bg-[#F7F9FC] hover:text-[#142B49]"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        </nav>

        <div className="p-4 border-t border-[#DCE4EE] space-y-2">
          {user && (
            <div className="text-xs">
              <p className="font-semibold text-[#142B49] truncate">{user.full_name}</p>
              <p className="text-[#2478D4] font-medium">{user.role_name}</p>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs font-medium text-[#4B607F] hover:bg-[#F7F9FC] hover:text-[#D64545]"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-[#DCE4EE] px-6 flex items-center justify-between shrink-0 print:hidden">
          <div className="hidden xl:flex items-center gap-1.5 text-xs">
            {WORKFLOW_STEPS.map((st, idx) => {
              const active = pathname === st.href;
              return (
                <React.Fragment key={st.label}>
                  <Link
                    href={st.href}
                    className={`px-2 py-1 rounded font-medium transition-colors ${
                      active
                        ? "bg-[#E9F3FF] text-[#2478D4] font-semibold"
                        : "text-[#4B607F] hover:text-[#142B49]"
                    }`}
                  >
                    {st.label}
                  </Link>
                  {idx < WORKFLOW_STEPS.length - 1 && (
                    <ChevronRight className="w-3 h-3 text-[#CBD5E1]" />
                  )}
                </React.Fragment>
              );
            })}
          </div>
          <p className="xl:hidden text-sm font-semibold text-[#142B49]">
            EngiAI Engineering Workspace
          </p>

          <div className="flex items-center gap-2">
            <span className="text-xs text-[#4B607F] font-medium">Project:</span>
            <select
              aria-label="Active Project"
              value={activePid}
              onChange={(e) => handleProjectChange(e.target.value)}
              className="text-xs font-medium border border-[#DCE4EE] rounded-md px-3 py-1.5 bg-white text-[#142B49]"
            >
              {projects.length === 0 ? (
                <option value="1">PRJ-P101 — Crude Charge Pump</option>
              ) : (
                projects.map((p) => (
                  <option key={p.id} value={String(p.id)}>
                    {p.code} — {p.name}
                  </option>
                ))
              )}
            </select>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
