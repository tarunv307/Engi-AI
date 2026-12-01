import { MarketingDetail } from "@/components/MarketingDetail";

export default function SecurityPage() {
  return (
    <MarketingDetail
      badge="Security & Governance"
      title="Enterprise Access Control & Auditability"
      subtitle="Built with JWT authentication, role-based access control, private document storage, and immutable-style audit logs."
      highlights={[
        { heading: "Role-Based Access Control", body: "Six distinct roles: Administrator, Lead Engineer, Mechanical Engineer, Reviewer, Procurement Officer, and Viewer." },
        { heading: "OWASP File Upload Security", body: "Extension allowlists, 25 MB size limits, generated storage filenames, and SHA-256 deduplication." },
        { heading: "Complete Audit Trail", body: "Every login, upload, extraction review, validation override, MDS approval, and TBE run is recorded." },
        { heading: "PostgreSQL & Private Storage", body: "Structured records in PostgreSQL with project-level isolation and private file storage." },
      ]}
    />
  );
}
