import Link from "next/link";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { PublicNav } from "@/components/PublicNav";
import { PublicFooter } from "@/components/PublicFooter";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function MarketingDetail({
  badge,
  title,
  subtitle,
  highlights,
}: {
  badge: string;
  title: string;
  subtitle: string;
  highlights: Array<{ heading: string; body: string }>;
}) {
  return (
    <div className="min-h-screen flex flex-col bg-[#F7F9FC] text-[#142B49]">
      <PublicNav />
      <main className="flex-1 max-w-5xl mx-auto w-full px-6 py-14 space-y-10">
        <div className="space-y-4">
          <span className="inline-block text-xs font-semibold px-2.5 py-1 rounded bg-[#E9F3FF] text-[#2478D4]">
            {badge}
          </span>
          <h1 className="text-3xl sm:text-4xl font-bold text-[#142B49]">
            {title}
          </h1>
          <p className="text-base text-[#4B607F] max-w-2xl leading-relaxed">
            {subtitle}
          </p>
          <div className="pt-2">
            <Link href="/login">
              <Button className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
                Open Workspace <ArrowRight className="w-4 h-4 ml-1.5" />
              </Button>
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {highlights.map((h) => (
            <Card key={h.heading} className="bg-white border-[#DCE4EE]">
              <CardContent className="p-6 space-y-2">
                <div className="flex items-center gap-2 font-semibold text-[#142B49]">
                  <CheckCircle2 className="w-4 h-4 text-[#21865B] shrink-0" />
                  <span>{h.heading}</span>
                </div>
                <p className="text-sm text-[#4B607F] leading-relaxed">{h.body}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
