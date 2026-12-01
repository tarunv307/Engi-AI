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
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Enter a valid email"),
  password: z.string().min(6, "Minimum 6 characters"),
  role_name: z.string(),
});

type RegisterForm = z.infer<typeof schema>;

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(schema),
    defaultValues: { role_name: "Lead Engineer" },
  });

  const onSubmit = async (values: RegisterForm) => {
    setError(null);
    try {
      const res = await apiFetch<{
        access_token: string;
        refresh_token: string;
        user: AuthUser;
      }>("/auth/register", {
        method: "POST",
        body: JSON.stringify(values),
      });
      setAuthSession(res.access_token, res.refresh_token, res.user);
      router.push("/app");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F9FC]">
      <PublicNav />
      <main className="flex-1 flex items-center justify-center p-6">
        <Card className="w-full max-w-md bg-white border-[#DCE4EE] shadow-sm">
          <CardHeader>
            <CardTitle className="text-xl font-bold text-[#142B49]">
              Create EngiAI 3.0 Account
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {error && (
              <div className="flex items-center gap-2 p-3 rounded-md bg-[#D64545]/10 border border-[#D64545]/30 text-[#D64545] text-xs">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
              <div className="space-y-1">
                <Label htmlFor="full_name">Full Name</Label>
                <Input id="full_name" {...register("full_name")} />
                {errors.full_name && <p className="text-xs text-[#D64545]">{errors.full_name.message}</p>}
              </div>
              <div className="space-y-1">
                <Label htmlFor="email">Email</Label>
                <Input id="email" type="email" {...register("email")} />
                {errors.email && <p className="text-xs text-[#D64545]">{errors.email.message}</p>}
              </div>
              <div className="space-y-1">
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" {...register("password")} />
                {errors.password && <p className="text-xs text-[#D64545]">{errors.password.message}</p>}
              </div>
              <div className="space-y-1">
                <Label htmlFor="role_name">Engineering Role</Label>
                <select
                  id="role_name"
                  {...register("role_name")}
                  className="w-full h-9 rounded-md border border-[#DCE4EE] px-3 text-sm bg-white"
                >
                  <option value="Lead Engineer">Lead Engineer</option>
                  <option value="Mechanical Engineer">Mechanical Engineer</option>
                  <option value="Reviewer">Reviewer</option>
                  <option value="Procurement Officer">Procurement Officer</option>
                  <option value="Viewer">Viewer</option>
                </select>
              </div>
              <Button
                type="submit"
                disabled={isSubmitting}
                className="w-full bg-[#2478D4] hover:bg-[#1C62B0] text-white"
              >
                {isSubmitting ? "Creating account..." : "Register"}
              </Button>
            </form>
            <p className="text-xs text-center text-[#4B607F]">
              Already registered?{" "}
              <Link href="/login" className="text-[#2478D4] font-semibold hover:underline">
                Sign in
              </Link>
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
