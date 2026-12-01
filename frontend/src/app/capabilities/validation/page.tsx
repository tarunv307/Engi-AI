import { MarketingDetail } from "@/components/MarketingDetail";

export default function ValidationCapabilityPage() {
  return (
    <MarketingDetail
      badge="02 • Engineering Validation"
      title="Deterministic Rules & Unit Normalization"
      subtitle="Verify required fields, numeric types, project acceptance ranges, and cross-document conflicts with full rule-version traceability."
      highlights={[
        { heading: "SI Unit Normalization", body: "Automatically convert bar↔kPa, m³/hr↔L/s, °F↔°C, and hp↔kW while preserving original values." },
        { heading: "Cross-Document Conflict Detection", body: "Detect discrepancies between Process Data Sheets and Project Specifications." },
        { heading: "Configurable Acceptance Limits", body: "API 610 and project-specific rules are confirmed by authorized engineers, never hardcoded." },
        { heading: "Audited Manual Overrides", body: "Authorized engineers can override validation findings only with a documented engineering justification." },
      ]}
    />
  );
}
