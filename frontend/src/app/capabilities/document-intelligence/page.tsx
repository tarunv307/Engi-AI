import { MarketingDetail } from "@/components/MarketingDetail";

export default function DocIntelPage() {
  return (
    <MarketingDetail
      badge="01 • Document Intelligence"
      title="Multi-Format Parsing with Page & Cell Traceability"
      subtitle="Process PDF, XLSX, XLS, DOCX, and scanned documents asynchronously via Celery workers with SHA-256 deduplication."
      highlights={[
        { heading: "Asynchronous Processing Pipeline", body: "HTTP 202 job queuing with live stage tracking from Parsing to AI Extraction and Validation." },
        { heading: "Source Evidence Provenance", body: "Every extracted parameter stores document ID, page number, sheet name, and bounding-box coordinates." },
        { heading: "Human-In-The-Loop Review", body: "Low-confidence extractions (<80%) are queued for engineer verification without treating confidence as compliance." },
        { heading: "Untrusted Input Isolation", body: "Document text is strictly isolated from system instructions to prevent prompt injection." },
      ]}
    />
  );
}
