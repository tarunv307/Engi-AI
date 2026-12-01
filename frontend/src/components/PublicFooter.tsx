import Link from "next/link";

export function PublicFooter() {
  return (
    <footer className="bg-white border-t border-[#DCE4EE] py-10 mt-16">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 md:grid-cols-4 gap-8 text-sm">
        <div className="space-y-2">
          <p className="font-bold text-[#142B49]">EngiAI 3.0</p>
          <p className="text-xs text-[#4B607F]">
            Engineering Intelligence. Procurement Confidence.
          </p>
        </div>
        <div className="space-y-1.5 text-xs text-[#4B607F]">
          <p className="font-semibold text-[#142B49] mb-2">Platform</p>
          <Link href="/product" className="block hover:text-[#2478D4]">Product Overview</Link>
          <Link href="/capabilities/document-intelligence" className="block hover:text-[#2478D4]">Document Intelligence</Link>
          <Link href="/capabilities/validation" className="block hover:text-[#2478D4]">Engineering Validation</Link>
        </div>
        <div className="space-y-1.5 text-xs text-[#4B607F]">
          <p className="font-semibold text-[#142B49] mb-2">Procurement</p>
          <Link href="/capabilities/mds" className="block hover:text-[#2478D4]">MDS Management</Link>
          <Link href="/capabilities/vendor-evaluation" className="block hover:text-[#2478D4]">Vendor Evaluation (TBE)</Link>
          <Link href="/security" className="block hover:text-[#2478D4]">Security &amp; Audit</Link>
        </div>
        <div className="space-y-1.5 text-xs text-[#4B607F]">
          <p className="font-semibold text-[#142B49] mb-2">Access</p>
          <Link href="/login" className="block hover:text-[#2478D4]">Engineer Login</Link>
          <Link href="/register" className="block hover:text-[#2478D4]">Create Account</Link>
          <Link href="/about" className="block hover:text-[#2478D4]">About TECHgium PID TG0910341</Link>
        </div>
      </div>
    </footer>
  );
}
