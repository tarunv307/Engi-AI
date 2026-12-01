import type { Metadata } from "next";
import { Inter, Manrope } from "next/font/google";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const manrope = Manrope({ subsets: ["latin"], variable: "--font-manrope" });

export const metadata: Metadata = {
  title: "EngiAI — Engineering Intelligence. Procurement Confidence.",
  description:
    "AI-Powered Engineering Data Assistant for Centrifugal Pump PDS-to-MDS conversion, deterministic validation, and explainable Technical Bid Evaluation (TBE).",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${manrope.variable}`}>
      <body className="font-sans antialiased bg-[#F7F9FC] text-[#142B49]">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
