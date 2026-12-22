"use client";

import React, { useEffect, useState } from "react";
import { Download, FileText, Plus } from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { API_BASE, apiFetch, formatCurrency, getToken } from "@/lib/api";

export default function ReportsPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [reports, setReports] = useState<any[]>([]);
  const [selected, setSelected] = useState<any | null>(null);
  const [generating, setGenerating] = useState(false);

  const loadReports = async () => {
    if (!activeWorkspace) return;
    const res = await apiFetch(`/reports?workspace_id=${activeWorkspace.id}`);
    setReports(res.reports || []);
    if (!selected && res.reports?.length > 0) setSelected(res.reports[0]);
  };

  useEffect(() => {
    loadReports();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace]);

  const handleGenerate = async () => {
    if (!activeWorkspace || !activeDataset) return;
    setGenerating(true);
    try {
      const rep = await apiFetch("/reports/generate", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          dataset_id: activeDataset.id,
          run_ai: true,
        }),
      });
      await loadReports();
      setSelected(rep);
    } finally {
      setGenerating(false);
    }
  };

  const handleExport = async (reportId: string, format: "pdf" | "csv") => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/reports/${reportId}/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `adwise_report_${reportId.slice(0, 8)}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">Executive Marketing Reports</h1>
              <p className="text-sm text-muted-foreground">
                Generate multi-agent intelligence reports, review past snapshots, and export PDF or CSV.
              </p>
            </div>
            <button
              onClick={handleGenerate}
              disabled={generating || !activeDataset}
              className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium flex items-center gap-2 disabled:opacity-50"
            >
              <Plus className="w-4 h-4" />
              {generating ? "Generating Report..." : "Generate Executive Report"}
            </button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-card border border-border rounded-xl p-4 space-y-2">
              <h2 className="text-xs font-semibold uppercase text-muted-foreground">Saved Reports</h2>
              {reports.length === 0 ? (
                <p className="text-sm text-muted-foreground py-4">No reports generated yet.</p>
              ) : (
                reports.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => setSelected(r)}
                    className={`w-full text-left p-3 rounded-lg border transition-colors ${
                      selected?.id === r.id
                        ? "border-primary bg-primary/5"
                        : "border-border hover:bg-muted/50"
                    }`}
                  >
                    <div className="font-medium text-sm flex items-center gap-2">
                      <FileText className="w-4 h-4 text-primary shrink-0" />
                      <span className="truncate">{r.title}</span>
                    </div>
                    <div className="text-xs text-muted-foreground mt-1">
                      {r.period_start} → {r.period_end}
                    </div>
                  </button>
                ))
              )}
            </div>

            <div className="lg:col-span-2 bg-card border border-border rounded-xl p-6 space-y-5">
              {!selected ? (
                <div className="py-12 text-center text-sm text-muted-foreground">
                  Select a report or click <strong>Generate Executive Report</strong>.
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                    <div>
                      <h2 className="text-xl font-bold">{selected.title}</h2>
                      <p className="text-xs text-muted-foreground">
                        Period: {selected.period_start} to {selected.period_end}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={() => handleExport(selected.id, "pdf")}
                        className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium flex items-center gap-1.5 hover:bg-muted"
                      >
                        <Download className="w-3.5 h-3.5" /> Export PDF
                      </button>
                      <button
                        onClick={() => handleExport(selected.id, "csv")}
                        className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium flex items-center gap-1.5 hover:bg-muted"
                      >
                        <Download className="w-3.5 h-3.5" /> Export CSV
                      </button>
                    </div>
                  </div>

                  <div>
                    <h3 className="text-xs font-semibold uppercase text-muted-foreground mb-1">
                      Executive Summary
                    </h3>
                    <p className="text-sm leading-relaxed">{selected.executive_summary}</p>
                  </div>

                  {selected.content?.overview?.metrics && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                      <div className="p-3 rounded-lg bg-muted/40">
                        <div className="text-xs text-muted-foreground">Spend</div>
                        <div className="font-semibold">
                          {formatCurrency(selected.content.overview.metrics.total_spend, selected.content.currency)}
                        </div>
                      </div>
                      <div className="p-3 rounded-lg bg-muted/40">
                        <div className="text-xs text-muted-foreground">Revenue</div>
                        <div className="font-semibold">
                          {formatCurrency(selected.content.overview.metrics.total_revenue, selected.content.currency)}
                        </div>
                      </div>
                      <div className="p-3 rounded-lg bg-muted/40">
                        <div className="text-xs text-muted-foreground">CAC</div>
                        <div className="font-semibold">
                          {formatCurrency(selected.content.overview.metrics.cac, selected.content.currency)}
                        </div>
                      </div>
                      <div className="p-3 rounded-lg bg-muted/40">
                        <div className="text-xs text-muted-foreground">ROAS</div>
                        <div className="font-semibold">
                          {selected.content.overview.metrics.roas?.toFixed(2)}x
                        </div>
                      </div>
                    </div>
                  )}

                  {selected.content?.recommendations?.length > 0 && (
                    <div className="space-y-2">
                      <h3 className="text-xs font-semibold uppercase text-muted-foreground">
                        Prioritized Recommendations
                      </h3>
                      {selected.content.recommendations.map((rec: any) => (
                        <div key={rec.priority} className="p-3 rounded-lg border border-border bg-muted/20 text-sm">
                          <div className="font-semibold">
                            #{rec.priority} {rec.title}{" "}
                            <span className="text-xs font-normal text-muted-foreground">({rec.category})</span>
                          </div>
                          <p className="text-xs text-muted-foreground mt-1">{rec.action}</p>
                          <p className="text-xs text-primary mt-1">Impact: {rec.expected_impact}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      </AppShell>
    </AuthGate>
  );
}
