import { MarketingDetail } from "@/components/MarketingDetail";

export default function AboutPage() {
  return (
    <MarketingDetail
      badge="About EngiAI 3.0"
      title="TECHgium 10th Edition — PID TG0910341"
      subtitle="EngiAI 3.0 transforms centrifugal pump engineering procurement from manual spreadsheet transcription into a traceable, validated, and auditable digital workflow."
      highlights={[
        { heading: "Core Differentiator", body: "Traceable AI assistance combined with deterministic engineering rules and mandatory human approval." },
        { heading: "Focused Initial Scope", body: "Engineered specifically for Centrifugal Pumps (PDS → MDS → TBE) with an extensible data model." },
        { heading: "Transparent Reporting", body: "Generate Compliance Matrices, Deviation Registers, Clarification Logs, and TBE Reports in PDF, XLSX, CSV, and JSON." },
        { heading: "Production Architecture", body: "Next.js, React Three Fiber, FastAPI, PostgreSQL + pgvector, Redis + Celery, and Docker Compose." },
      ]}
    />
  );
}
