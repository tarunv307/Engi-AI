import { MarketingDetail } from "@/components/MarketingDetail";

export default function ProductPage() {
  return (
    <MarketingDetail
      badge="Product Overview"
      title="Purpose-Built for Mechanical Equipment Procurement"
      subtitle="EngiAI 3.0 unifies PDS parsing, deterministic engineering validation, MDS version control, and Technical Bid Evaluation for centrifugal pumps."
      highlights={[
        { heading: "Three-Panel Document Review", body: "Inspect original PDFs, Excel sheets, and Word files alongside extracted values and confidence scores." },
        { heading: "Deterministic Validation Engine", body: "Unit normalization, range validation, and cross-document conflict detection separated from LLM inference." },
        { heading: "Engineer-Approved MDS", body: "Configurable templates, field-level approval, revision history, and Excel/PDF export." },
        { heading: "Explainable TBE & Clarifications", body: "4-status compliance matrix, weighted scoring, and auto-generated vendor clarification questions." },
      ]}
    />
  );
}
