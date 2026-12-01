"use client";

import React from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Cpu } from "lucide-react";
import { Button } from "@/components/ui/button";

export function PublicNav() {
  return (
    <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-sm border-b border-[#DCE4EE]">
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <motion.div
            whileHover={{ rotate: 12 }}
            className="w-9 h-9 rounded-lg bg-[#142B49] flex items-center justify-center text-white"
          >
            <Cpu className="w-5 h-5 text-[#2478D4]" />
          </motion.div>
          <div>
            <span className="font-bold text-lg tracking-tight text-[#142B49]">
              EngiAI
            </span>
            <span className="ml-1.5 text-[11px] font-semibold px-1.5 py-0.5 rounded bg-[#E9F3FF] text-[#2478D4]">
              3.0
            </span>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-6 text-sm font-medium text-[#4B607F]">
          <Link href="/product" className="hover:text-[#142B49]">Product</Link>
          <Link href="/capabilities/document-intelligence" className="hover:text-[#142B49]">Document AI</Link>
          <Link href="/capabilities/validation" className="hover:text-[#142B49]">Validation</Link>
          <Link href="/capabilities/mds" className="hover:text-[#142B49]">MDS</Link>
          <Link href="/capabilities/vendor-evaluation" className="hover:text-[#142B49]">TBE</Link>
          <Link href="/security" className="hover:text-[#142B49]">Security</Link>
          <Link href="/about" className="hover:text-[#142B49]">About</Link>
        </nav>

        <div className="flex items-center gap-2.5">
          <Link href="/login">
            <Button variant="outline" className="border-[#DCE4EE] text-[#142B49]">
              Log In
            </Button>
          </Link>
          <Link href="/register">
            <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
              Get Started
            </Button>
          </Link>
        </div>
      </div>
    </header>
  );
}
