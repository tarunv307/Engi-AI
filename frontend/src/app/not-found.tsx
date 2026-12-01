import React from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC] px-4">
      <div className="max-w-md w-full bg-white border border-[#DCE4EE] rounded-lg p-6 text-center space-y-4">
        <h1 className="text-2xl font-bold text-[#142B49]">404 — Page Not Found</h1>
        <p className="text-sm text-[#4B607F]">
          The requested engineering workspace or document route does not exist.
        </p>
        <div className="flex justify-center gap-2">
          <Link href="/app">
            <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">Go to Workspace</Button>
          </Link>
          <Link href="/">
            <Button variant="outline">Home</Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
