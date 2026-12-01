"use client";

import React from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { motion } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  FileSearch,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
  ClipboardCheck,
} from "lucide-react";
import { PublicNav } from "@/components/PublicNav";
import { PublicFooter } from "@/components/PublicFooter";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

const PumpExperience3D = dynamic(
  () => import("@/components/PumpExperience3D").then((m) => m.PumpExperience3D),
  {
    ssr: false,
    loading: () => (
      <div className="w-full h-[380px] rounded-xl border border-[#DCE4EE] bg-white tech-grid-bg flex items-center justify-center text-xs text-[#4B607F]">
        Loading interactive 3D Centrifugal Pump...
      </div>
    ),
  }
);

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Document Intelligence",
    desc: "Parse PDS, specs, Excel, and Word offers with page & cell provenance.",
    icon: FileSearch,
  },
  {
    step: "02",
    title: "Engineering Validation",
    desc: "Deterministic unit normalization, missing-field checks, and conflict detection.",
    icon: SlidersHorizontal,
  },
  {
    step: "03",
    title: "Engineer-Approved MDS",
    desc: "Field-level traceability, version locking, and audit-logged sign-off.",
    icon: ClipboardCheck,
  },
  {
    step: "04",
    title: "Vendor Intelligence (TBE)",
    desc: "4-status compliance matrix, weighted scoring, and clarification generator.",
    icon: Scale,
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col bg-[#F7F9FC] text-[#142B49]">
      <PublicNav />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="bg-white border-b border-[#DCE4EE] tech-grid-bg">
          <div className="max-w-7xl mx-auto px-6 py-14 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
              className="lg:col-span-5 space-y-5"
            >
              <Badge className="bg-[#E9F3FF] text-[#2478D4] border border-[#2478D4]/30 font-semibold">
                Centrifugal Pump Procurement Platform
              </Badge>
              <h1 className="text-3xl sm:text-4xl lg:text-5xl font-bold tracking-tight text-[#142B49] leading-[1.15]">
                Engineering Intelligence. Procurement Confidence.
              </h1>
              <p className="text-base text-[#4B607F] leading-relaxed">
                Transform engineering documents into traceable, validated and
                engineer-approved procurement decisions.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Link href="/login">
                  <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white px-5 h-11">
                    Explore Platform <ArrowRight className="w-4 h-4 ml-1.5" />
                  </Button>
                </Link>
                <a href="#workflow">
                  <Button
                    variant="outline"
                    className="border-[#DCE4EE] text-[#142B49] h-11 px-5"
                  >
                    View Workflow
                  </Button>
                </a>
              </div>
              <div className="flex flex-wrap items-center gap-4 pt-2 text-xs text-[#4B607F]">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-[#21865B]" /> Field-Level Traceability
                </span>
                <span className="flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-[#2478D4]" /> Mandatory Human Approval
                </span>
              </div>
            </motion.div>

            <div className="lg:col-span-7">
              <PumpExperience3D />
            </div>
          </div>
        </section>

        {/* Animated PDS -> MDS -> TBE Workflow */}
        <section id="workflow" className="max-w-7xl mx-auto px-6 py-16 space-y-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold text-[#142B49]">
              End-to-End Engineering Workflow
            </h2>
            <p className="text-sm text-[#4B607F] mt-1">
              From unstructured Process Data Sheets to explainable Technical Bid Evaluation reports.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {WORKFLOW_STEPS.map((w, idx) => {
              const Icon = w.icon;
              return (
                <motion.div
                  key={w.step}
                  initial={{ opacity: 0, y: 12 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: idx * 0.08, duration: 0.25 }}
                >
                  <Card className="h-full bg-white border-[#DCE4EE] hover:border-[#2478D4] transition-colors">
                    <CardContent className="p-5 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-[#2478D4] bg-[#E9F3FF] px-2 py-0.5 rounded">
                          {w.step}
                        </span>
                        <Icon className="w-5 h-5 text-[#142B49]" />
                      </div>
                      <h3 className="font-semibold text-[#142B49]">{w.title}</h3>
                      <p className="text-xs text-[#4B607F] leading-relaxed">
                        {w.desc}
                      </p>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Security & Engineering Control */}
        <section className="bg-white border-y border-[#DCE4EE] py-14">
          <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="space-y-2">
              <p className="text-xs font-bold uppercase tracking-wider text-[#2478D4]">
                Deterministic Validation
              </p>
              <h3 className="text-lg font-bold text-[#142B49]">
                Separate Rules from AI
              </h3>
              <p className="text-sm text-[#4B607F]">
                Unit conversions, range checks, and cross-document conflicts run in a deterministic rule engine with full versioned explanations.
              </p>
            </div>
            <div className="space-y-2">
              <p className="text-xs font-bold uppercase tracking-wider text-[#21865B]">
                Human-In-The-Loop
              </p>
              <h3 className="text-lg font-bold text-[#142B49]">
                Engineer-Controlled Approval
              </h3>
              <p className="text-sm text-[#4B607F]">
                AI never approves MDS values or selects winning vendors autonomously. Every decision is signed and logged with RBAC.
              </p>
            </div>
            <div className="space-y-2">
              <p className="text-xs font-bold uppercase tracking-wider text-[#C47B20]">
                Enterprise Security
              </p>
              <h3 className="text-lg font-bold text-[#142B49]">
                SHA-256 &amp; Private Storage
              </h3>
              <p className="text-sm text-[#4B607F]">
                Strict MIME/size validation, SHA-256 deduplication, JWT authentication, and untrusted-document prompt isolation.
              </p>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
