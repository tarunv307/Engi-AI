import { MarketingDetail } from "@/components/MarketingDetail";

export default function VendorEvalCapabilityPage() {
  return (
    <MarketingDetail
      badge="04 • Vendor Intelligence"
      title="Explainable Technical Bid Evaluation (TBE)"
      subtitle="Compare multiple vendor technical offers against approved MDS requirements with strict 4-status classification."
      highlights={[
        { heading: "Four Explicit Statuses", body: "Classify every requirement strictly as Compliant, Deviating, Unclear, or Missing—never mark unknowns compliant." },
        { heading: "Weighted Technical Scoring", body: "Configurable weights for Mandatory, Desired, and Optional criteria with hard-fail support." },
        { heading: "Clarification Question Generator", body: "Auto-suggest vendor clarification questions for missing or deviating items, subject to engineer approval." },
        { heading: "Human-Controlled Award", body: "AI supports engineering analysis and ranking; final vendor selection always remains with the engineer." },
      ]}
    />
  );
}
