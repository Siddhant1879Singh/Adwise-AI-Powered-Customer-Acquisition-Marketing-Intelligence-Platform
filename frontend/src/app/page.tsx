"use client";

import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  DollarSign,
  Percent,
  Sparkles,
  TrendingUp,
  Users,
  Wallet,
} from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/api";

const COLORS = ["#2563eb", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4"];

function EmptyWorkspaceState() {
  const { activeWorkspace, refreshWorkspaces, refreshDatasets } = useApp();
  const [wsName, setWsName] = useState("Growth Marketing");
  const [busy, setBusy] = useState(false);

  const createDefaultWs = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: wsName, currency: "USD" }),
      });
      await refreshWorkspaces();
    } finally {
      setBusy(false);
    }
  };

  const loadDemo = async () => {
    if (!activeWorkspace) return;
    setBusy(true);
    try {
      await apiFetch(`/datasets/demo?workspace_id=${activeWorkspace.id}`, { method: "POST" });
      await refreshDatasets(activeWorkspace.id);
    } finally {
      setBusy(false);
    }
  };

  if (!activeWorkspace) {
    return (
      <div className="bg-card border border-border rounded-xl p-8 max-w-lg mx-auto mt-10 text-center space-y-4">
        <h2 className="text-xl font-semibold">Create Your First Marketing Workspace</h2>
        <p className="text-sm text-muted-foreground">
          Workspaces isolate your campaign datasets, ML forecasts, budget scenarios, and AI reports.
        </p>
        <form onSubmit={createDefaultWs} className="flex gap-2">
          <input
            value={wsName}
            onChange={(e) => setWsName(e.target.value)}
            className="flex-1 rounded-lg border border-input bg-background px-3 py-2 text-sm"
            required
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium"
          >
            {busy ? "Creating..." : "Create"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="bg-card border border-border rounded-xl p-10 max-w-xl mx-auto mt-10 text-center space-y-4">
      <h2 className="text-xl font-semibold">No Processed Dataset Yet</h2>
      <p className="text-sm text-muted-foreground">
        Upload your campaign performance CSV using the <strong>Upload CSV</strong> button above, or
        explore AdWise immediately with a 180-day synthetic marketing dataset.
      </p>
      <button
        onClick={loadDemo}
        disabled={busy}
        className="px-5 py-2.5 rounded-lg bg-primary text-primary-foreground text-sm font-medium"
      >
        {busy ? "Generating & Processing..." : "Load Synthetic Demo Data"}
      </button>
    </div>
  );
}

export default function OverviewPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [overview, setOverview] = useState<any>(null);
  const [aiReport, setAiReport] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [runningAi, setRunningAi] = useState(false);

  useEffect(() => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") {
      setOverview(null);
      return;
    }
    setLoading(true);
    apiFetch(
      `/analytics/overview?workspace_id=${activeWorkspace.id}&dataset_id=${activeDataset.id}&granularity=weekly`
    )
      .then(setOverview)
      .catch(() => setOverview(null))
      .finally(() => setLoading(false));
  }, [activeWorkspace, activeDataset]);

  const handleRunAgents = async () => {
    if (!activeWorkspace || !activeDataset) return;
    setRunningAi(true);
    try {
      const res = await apiFetch("/ai/analyze", {
        method: "POST",
        body: JSON.stringify({ workspace_id: activeWorkspace.id, dataset_id: activeDataset.id }),
      });
      setAiReport(res);
    } finally {
      setRunningAi(false);
    }
  };

  const cur = overview?.currency || activeWorkspace?.currency || "USD";
  const m = overview?.metrics;

  return (
    <AuthGate>
      <AppShell>
        {!activeWorkspace || !activeDataset || activeDataset.status !== "processed" ? (
          <EmptyWorkspaceState />
        ) : loading || !overview ? (
          <div className="py-20 text-center text-sm text-muted-foreground">
            Calculating analytics...
          </div>
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h1 className="text-2xl font-bold tracking-tight">Marketing Intelligence Overview</h1>
                <p className="text-sm text-muted-foreground">
                  {overview.date_start} to {overview.date_end} · {formatNumber(m.record_count)} processed records
                </p>
              </div>
              <button
                onClick={handleRunAgents}
                disabled={runningAi}
                className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium flex items-center gap-2 hover:opacity-90 disabled:opacity-50"
              >
                <Sparkles className="w-4 h-4" />
                {runningAi ? "Running LangGraph Agents..." : "Run Multi-Agent Analysis"}
              </button>
            </div>

            {/* KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
              {[
                { label: "Total Ad Spend", value: formatCurrency(m.total_spend, cur), icon: Wallet },
                { label: "Total Revenue", value: formatCurrency(m.total_revenue, cur), icon: DollarSign },
                { label: "Customers Acquired", value: formatNumber(m.total_customers), icon: Users },
                { label: "Average CAC", value: formatCurrency(m.cac, cur), icon: AlertCircle },
                { label: "Average ROAS", value: m.roas !== null ? `${m.roas.toFixed(2)}x` : "N/A", icon: TrendingUp },
                { label: "Conversion Rate", value: m.conversion_rate !== null ? `${m.conversion_rate.toFixed(2)}%` : "N/A", icon: Percent },
              ].map((kpi) => {
                const Icon = kpi.icon;
                return (
                  <div key={kpi.label} className="bg-card border border-border rounded-xl p-4 space-y-2">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>{kpi.label}</span>
                      <Icon className="w-4 h-4 text-primary" />
                    </div>
                    <div className="text-xl font-bold">{kpi.value}</div>
                  </div>
                );
              })}
            </div>

            {/* Spend vs Revenue & Customer Trend */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                <h2 className="font-semibold text-sm">Weekly Spend vs. Attributed Revenue</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={overview.trends}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#10b981" fill="#10b981" fillOpacity={0.18} />
                      <Area type="monotone" dataKey="spend" name="Spend" stroke="#2563eb" fill="#2563eb" fillOpacity={0.18} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                <h2 className="font-semibold text-sm">Customer Acquisition Trend</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={overview.trends}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="customers" name="Customers Acquired" stroke="#8b5cf6" strokeWidth={2.5} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Channel Comparison & Budget Distribution */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 bg-card border border-border rounded-xl p-5 space-y-3">
                <h2 className="font-semibold text-sm">Channel Performance Comparison (Spend vs Revenue)</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={overview.channels}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="channel" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="total_spend" name="Spend" fill="#2563eb" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total_revenue" name="Revenue" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                <h2 className="font-semibold text-sm">Budget Distribution</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={overview.channels}
                        dataKey="total_spend"
                        nameKey="channel"
                        cx="50%"
                        cy="50%"
                        outerRadius={90}
                        label={({ channel, spend_share_pct }) => `${channel} (${spend_share_pct}%)`}
                      >
                        {overview.channels.map((_: any, idx: number) => (
                          <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Deterministic Insights + AI Multi-Agent Output */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                <h2 className="font-semibold text-sm">Automated Analytics Highlights</h2>
                <ul className="space-y-2 text-sm">
                  {overview.insights.highlights.map((h: string, i: number) => (
                    <li key={i} className="p-2.5 rounded-lg bg-muted/50">
                      {h}
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground pt-1">
                  {m.profit_label}: <strong>{formatCurrency(m.profit_value, cur)}</strong>
                </p>
              </div>

              <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-sm">Multi-Agent Executive Recommendations</h2>
                  {aiReport && (
                    <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary">
                      {aiReport.mode === "llm" ? `LLM: ${aiReport.llm_model}` : "Deterministic Fallback"}
                    </span>
                  )}
                </div>
                {!aiReport ? (
                  <p className="text-sm text-muted-foreground">
                    Click <strong>Run Multi-Agent Analysis</strong> to execute the 6-agent LangGraph workflow
                    across your verified analytics, ML forecasts, and budget optimizer.
                  </p>
                ) : (
                  <div className="space-y-3 text-sm">
                    <p className="text-muted-foreground">{aiReport.final_report?.executive_summary}</p>
                    <div className="space-y-2">
                      {aiReport.final_report?.recommendations?.slice(0, 4).map((r: any) => (
                        <div key={r.priority} className="p-3 rounded-lg border border-border bg-muted/30">
                          <div className="font-medium">
                            #{r.priority} {r.title}
                          </div>
                          <div className="text-xs text-muted-foreground mt-0.5">{r.action}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Campaign Ranking Table */}
            <div className="bg-card border border-border rounded-xl p-5 space-y-3">
              <h2 className="font-semibold text-sm">Top & Bottom Campaigns by ROAS</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-xs uppercase text-muted-foreground border-b border-border text-left">
                    <tr>
                      <th className="py-2 pr-4">Campaign</th>
                      <th className="py-2 pr-4">Channel</th>
                      <th className="py-2 pr-4 text-right">Spend</th>
                      <th className="py-2 pr-4 text-right">Revenue</th>
                      <th className="py-2 pr-4 text-right">Customers</th>
                      <th className="py-2 pr-4 text-right">CAC</th>
                      <th className="py-2 text-right">ROAS</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {overview.campaigns.slice(0, 10).map((c: any) => (
                      <tr key={`${c.campaign_name}-${c.channel}`}>
                        <td className="py-2.5 pr-4 font-medium">{c.campaign_name}</td>
                        <td className="py-2.5 pr-4 text-muted-foreground">{c.channel}</td>
                        <td className="py-2.5 pr-4 text-right">{formatCurrency(c.total_spend, cur)}</td>
                        <td className="py-2.5 pr-4 text-right">{formatCurrency(c.total_revenue, cur)}</td>
                        <td className="py-2.5 pr-4 text-right">{formatNumber(c.total_customers)}</td>
                        <td className="py-2.5 pr-4 text-right">{formatCurrency(c.cac, cur)}</td>
                        <td className="py-2.5 text-right font-semibold">
                          {c.roas !== null ? `${c.roas.toFixed(2)}x` : "N/A"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </AppShell>
    </AuthGate>
  );
}
