"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle } from "lucide-react";
import { PublicNav } from "@/components/PublicNav";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiFetch, AuthUser, setAuthSession } from "@/lib/api";

const schema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

type LoginForm = z.infer<typeof schema>;

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: LoginForm) => {
    setError(null);
    try {
      const res = await apiFetch<{
        access_token: string;
        refresh_token: string;
        user: AuthUser;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify(values),
      });
      setAuthSession(res.access_token, res.refresh_token, res.user);
      router.push("/app");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F9FC]">
      <PublicNav />
      <main className="flex-1 flex items-center justify-center p-6">
        <Card className="w-full max-w-md bg-white border-[#DCE4EE] shadow-sm">
          <CardHeader>
            <CardTitle className="text-xl font-bold text-[#142B49]">
              Sign in to EngiAI 3.0
            </CardTitle>
            <p className="text-xs text-[#4B607F]">
              Access your engineering projects, MDS workspace, and TBE reports.
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            {error && (
              <div className="flex items-center gap-2 p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-[#D64545] text-xs">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="email">Work Email</Label>
                <Input id="email" type="email" {...register("email")} />
                {errors.email && (
                  <p className="text-xs text-[#D64545]">{errors.email.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" {...register("password")} />
                {errors.password && (
                  <p className="text-xs text-[#D64545]">{errors.password.message}</p>
                )}
              </div>

              <Button
                type="submit"
                disabled={isSubmitting}
                className="w-full bg-[#2478D4] hover:bg-[#1C62B0] text-white"
              >
                {isSubmitting ? "Signing in..." : "Sign In"}
              </Button>
            </form>

            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setValue("email", "lead@engiai.io");
                setValue("password", "EngiAI@2026");
              }}
              className="w-full border-[#DCE4EE] text-xs text-[#4B607F]"
            >
              Fill Demo Lead Engineer Credentials
            </Button>

            <p className="text-xs text-center text-[#4B607F]">
              New to EngiAI?{" "}
              <Link href="/register" className="text-[#2478D4] font-semibold hover:underline">
                Create an account
              </Link>
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
