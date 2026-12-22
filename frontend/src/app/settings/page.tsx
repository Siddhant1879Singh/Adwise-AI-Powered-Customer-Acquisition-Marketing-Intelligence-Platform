"use client";

import React from "react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";

export default function SettingsPage() {
  const { user, activeWorkspace, activeDataset, theme, toggleTheme } = useApp();

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6 max-w-3xl">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Settings & Data Lineage</h1>
            <p className="text-sm text-muted-foreground">
              Workspace configuration, appearance, and active dataset processing metadata.
            </p>
          </div>

          <div className="bg-card border border-border rounded-xl p-5 space-y-3 text-sm">
            <h2 className="font-semibold">Account & Workspace</h2>
            <div className="grid grid-cols-2 gap-2">
              <span className="text-muted-foreground">Signed in as</span>
              <span>{user?.full_name} ({user?.email})</span>
              <span className="text-muted-foreground">Active Workspace</span>
              <span>{activeWorkspace ? `${activeWorkspace.name} (${activeWorkspace.currency})` : "None"}</span>
              <span className="text-muted-foreground">Appearance</span>
              <div>
                <button onClick={toggleTheme} className="px-3 py-1 rounded-md border border-border text-xs">
                  Current: {theme} (Switch)
                </button>
              </div>
            </div>
          </div>

          {activeDataset && (
            <div className="bg-card border border-border rounded-xl p-5 space-y-3 text-sm">
              <h2 className="font-semibold">Active Dataset Traceability</h2>
              <div className="grid grid-cols-2 gap-2">
                <span className="text-muted-foreground">Dataset Name</span>
                <span>{activeDataset.name}</span>
                <span className="text-muted-foreground">Original File</span>
                <span>{activeDataset.original_filename}</span>
                <span className="text-muted-foreground">Status</span>
                <span className="capitalize">{activeDataset.status}</span>
                <span className="text-muted-foreground">Rows (Raw → Processed)</span>
                <span>{activeDataset.row_count} → {activeDataset.processed_row_count}</span>
                <span className="text-muted-foreground">Date Span</span>
                <span>{activeDataset.date_start} to {activeDataset.date_end}</span>
                <span className="text-muted-foreground">Quality Score</span>
                <span>{activeDataset.validation_report?.quality_score ?? "N/A"} / 100</span>
              </div>
            </div>
          )}
        </div>
      </AppShell>
    </AuthGate>
  );
}
