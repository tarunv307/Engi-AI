"use client";

import React, { useState } from "react";
import { Bot, Send } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";
import { useProjectId } from "@/lib/useProjectId";

interface AssistantResponse {
  question: string;
  retrieved_evidence: string[];
  deterministic_validation: string[];
  ai_interpretation: string;
}

export default function AssistantPage() {
  const projectId = useProjectId();
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState<AssistantResponse | null>(null);

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    try {
      const res = await apiFetch<AssistantResponse>("/assistant/query", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId, question: question.trim() }),
      });
      setAnswer(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#142B49]">
          Engineering Document AI Assistant
        </h1>
        <p className="text-sm text-[#4B607F]">
          Ask project-aware questions. Responses strictly separate retrieved evidence, deterministic rules, and AI interpretation.
        </p>
      </div>

      <Card className="bg-white border-[#DCE4EE]">
        <CardContent className="p-5">
          <form onSubmit={handleAsk} className="flex items-center gap-3">
            <Input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Show discharge pressure evidence and explain vendor deviations"
            />
            <Button type="submit" disabled={loading} className="bg-[#2478D4] hover:bg-[#1C62B0] text-white">
              <Send className="w-4 h-4 mr-1.5" /> {loading ? "Querying..." : "Ask"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {answer && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card className="bg-white border-[#DCE4EE]">
            <CardHeader>
              <CardTitle className="text-sm font-semibold text-[#2478D4]">
                1. Retrieved Document Evidence
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-[#142B49]">
              {answer.retrieved_evidence.map((e, idx) => (
                <div key={idx} className="p-2 rounded bg-[#F7F9FC] border border-[#DCE4EE]">
                  {e}
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="bg-white border-[#DCE4EE]">
            <CardHeader>
              <CardTitle className="text-sm font-semibold text-[#C47B20]">
                2. Deterministic Validation
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-[#142B49]">
              {answer.deterministic_validation.map((v, idx) => (
                <div key={idx} className="p-2 rounded bg-[#F7F9FC] border border-[#DCE4EE]">
                  {v}
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="bg-white border-[#DCE4EE]">
            <CardHeader>
              <CardTitle className="text-sm font-semibold text-[#21865B] flex items-center gap-1.5">
                <Bot className="w-4 h-4" /> 3. AI Interpretation
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-[#4B607F] leading-relaxed">
              {answer.ai_interpretation}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
