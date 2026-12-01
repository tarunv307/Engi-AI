import { MarketingDetail } from "@/components/MarketingDetail";

export default function MDSCapabilityPage() {
  return (
    <MarketingDetail
      badge="03 • MDS Management"
      title="Controlled Mechanical Data Sheet Generation"
      subtitle="Build, review, version, and lock Mechanical Data Sheets with field-level source references before issuing RFQs."
      highlights={[
        { heading: "Parameter Groups & Templates", body: "Organize Operating Conditions, Materials, and Driver data using configurable MDS templates." },
        { heading: "Field-Level Approval & Locking", body: "Lock approved MDS revisions so vendor evaluations always reference a controlled baseline." },
        { heading: "Revision Comparison", body: "Every post-approval edit creates an auditable new MDS version." },
        { heading: "Excel & PDF Exports", body: "Export clean MDS packages ready for vendor RFQs and engineering sign-off." },
      ]}
    />
  );
}
