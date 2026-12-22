"use client";

import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Sparkles } from "lucide-react";
import { useApp } from "@/components/AppProvider";
import { apiFetch, User } from "@/lib/api";

const authSchema = z.object({
  email: z.string().email("Valid email is required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  full_name: z.string().optional(),
});

type AuthForm = z.infer<typeof authSchema>;

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, loadingAuth, loginWithToken } = useApp();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AuthForm>({ resolver: zodResolver(authSchema) });

  if (loadingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-muted-foreground text-sm">
        Loading AdWise...
      </div>
    );
  }

  if (user) return <>{children}</>;

  const onSubmit = async (data: AuthForm) => {
    setServerError(null);
    try {
      const endpoint = mode === "login" ? "/auth/login" : "/auth/register";
      const payload =
        mode === "login"
          ? { email: data.email, password: data.password }
          : {
              email: data.email,
              password: data.password,
              full_name: data.full_name?.trim() || data.email.split("@")[0],
            };
      const res = await apiFetch<{ access_token: string; user: User }>(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await loginWithToken(res.access_token, res.user);
    } catch (err: any) {
      setServerError(err.message || "Authentication failed");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <div className="w-full max-w-md bg-card border border-border rounded-2xl p-8 shadow-lg space-y-6">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-primary text-primary-foreground flex items-center justify-center">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight">AdWise</h1>
            <p className="text-xs text-muted-foreground">
              AI-Powered Marketing Intelligence & Customer Acquisition
            </p>
          </div>
        </div>

        <div className="flex rounded-lg bg-muted p-1 text-sm">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setServerError(null);
            }}
            className={`flex-1 py-1.5 rounded-md font-medium transition-colors ${
              mode === "login" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setServerError(null);
            }}
            className={`flex-1 py-1.5 rounded-md font-medium transition-colors ${
              mode === "register" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
            }`}
          >
            Create Account
          </button>
        </div>

        {serverError && (
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-600 dark:text-red-400 text-xs">
            {serverError}
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="block text-sm font-medium mb-1">Full Name</label>
              <input
                {...register("full_name")}
                placeholder="Alex Morgan"
                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
              />
            </div>
          )}

          <div>
            <label className="block text-sm font-medium mb-1">Work Email</label>
            <input
              type="email"
              {...register("email")}
              placeholder="alex@company.com"
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            />
            {errors.email && <p className="text-xs text-red-500 mt-1">{errors.email.message}</p>}
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Password</label>
            <input
              type="password"
              {...register("password")}
              placeholder="Minimum 8 characters"
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            />
            {errors.password && (
              <p className="text-xs text-red-500 mt-1">{errors.password.message}</p>
            )}
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full py-2.5 rounded-lg bg-primary text-primary-foreground font-medium text-sm hover:opacity-90 disabled:opacity-50"
          >
            {isSubmitting
              ? "Please wait..."
              : mode === "login"
              ? "Sign In to AdWise"
              : "Create Workspace Account"}
          </button>
        </form>
      </div>
    </div>
  );
}
