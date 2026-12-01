"use client";

import React from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC] px-4">
      <div className="max-w-md w-full bg-white border border-[#DCE4EE] rounded-lg p-6 text-center space-y-4">
        <h2 className="text-lg font-bold text-[#142B49]">Something went wrong</h2>
        <p className="text-sm text-[#4B607F]">
          {error.message || "An unexpected application error occurred."}
        </p>
        <div className="flex justify-center gap-2">
          <Button onClick={reset} className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
            Try Again
          </Button>
          <Link href="/app">
            <Button variant="outline">Back to Workspace</Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
