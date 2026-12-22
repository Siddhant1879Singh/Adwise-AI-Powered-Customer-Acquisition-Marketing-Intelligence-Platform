"use client";

import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Save, Sliders } from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/api";

export default function OptimizerPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [totalBudget, setTotalBudget] = useState<number>(30000);
  const [objective, setObjective] = useState<"revenue" | "customers" | "conversions">("revenue");
  const [result, setResult] = useState<any>(null);
  const [manualSliders, setManualSliders] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const runOptimize = async (budgetVal: number, objVal: string, save = false) => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") return;
    setLoading(true);
    setSavedNotice(null);
    try {
      const res = await apiFetch("/optimizer/recommend", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          dataset_id: activeDataset.id,
          total_budget: budgetVal,
          objective: objVal,
          manual_allocations: Object.keys(manualSliders).length > 0 ? manualSliders : undefined,
          save_scenario: save,
        }),
      });
      setResult(res);
      if (Object.keys(manualSliders).length === 0 && res.channel_allocations) {
        const init: Record<string, number> = {};
        res.channel_allocations.forEach((a: any) => {
          init[a.channel] = a.recommended_spend;
        });
        setManualSliders(init);
      }
      if (save && res.saved_scenario_id) {
        setSavedNotice("Scenario saved to workspace.");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") return;
    apiFetch(`/analytics/channels?workspace_id=${activeWorkspace.id}&dataset_id=${activeDataset.id}`).then(
      (res) => {
        const sumSpend = (res.channels || []).reduce((acc: number, c: any) => acc + (c.total_spend || 0), 0);
        const estMonthly = Math.max(1000, Math.round(sumSpend / 6));
        setTotalBudget(estMonthly);
        runOptimize(estMonthly, objective, false);
      }
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace, activeDataset]);

  const cur = result?.currency || activeWorkspace?.currency || "USD";
  const cp = result?.current_plan;
  const rp = result?.recommended_plan;
  const mp = result?.manual_plan;

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">Budget Optimizer & What-If Simulator</h1>
              <p className="text-sm text-muted-foreground">
                Constrained nonlinear optimization with channel-specific diminishing-returns curves.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => runOptimize(totalBudget, objective, false)}
                disabled={loading}
                className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium flex items-center gap-2"
              >
                <Sliders className="w-4 h-4" />
                {loading ? "Optimizing..." : "Run Optimization"}
              </button>
              <button
                onClick={() => runOptimize(totalBudget, objective, true)}
                disabled={loading}
                className="px-3 py-2 rounded-lg border border-border text-sm font-medium flex items-center gap-1.5 hover:bg-muted"
              >
                <Save className="w-4 h-4" /> Save
              </button>
            </div>
          </div>

          {savedNotice && (
            <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-600 text-sm">
              {savedNotice}
            </div>
          )}

          {/* Controls */}
          <div className="bg-card border border-border rounded-xl p-5 grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label className="block text-sm font-medium mb-2">
                Total Monthly Advertising Budget: <strong>{formatCurrency(totalBudget, cur)}</strong>
              </label>
              <input
                type="number"
                min={100}
                step={500}
                value={totalBudget}
                onChange={(e) => setTotalBudget(Math.max(100, Number(e.target.value)))}
                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm mb-2"
              />
              <input
                type="range"
                min={1000}
                max={Math.max(100000, totalBudget * 2)}
                step={500}
                value={totalBudget}
                onChange={(e) => setTotalBudget(Number(e.target.value))}
                className="w-full accent-primary"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-2">Optimization Objective</label>
              <select
                value={objective}
                onChange={(e) => setObjective(e.target.value as any)}
                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="revenue">Maximize Expected Revenue</option>
                <option value="customers">Maximize Customers Acquired</option>
                <option value="conversions">Maximize Conversions</option>
              </select>
              <p className="text-xs text-muted-foreground mt-2">
                Models are estimates with uncertainty intervals, not guaranteed outcomes.
              </p>
            </div>
          </div>

          {result && cp && rp && (
            <>
              {/* Comparison Table */}
              <div className="bg-card border border-border rounded-xl overflow-hidden">
                <div className="p-4 border-b border-border font-semibold text-sm">
                  Current Plan vs. Recommended Plan {mp ? "vs. Manual Simulation" : ""}
                </div>
                <table className="w-full text-sm">
                  <thead className="bg-muted/50 text-xs uppercase text-muted-foreground text-left">
                    <tr>
                      <th className="p-3">Metric</th>
                      <th className="p-3 text-right">Current Plan</th>
                      <th className="p-3 text-right">Recommended Plan</th>
                      {mp && <th className="p-3 text-right">Manual Sliders</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    <tr>
                      <td className="p-3 font-medium">Total Monthly Spend</td>
                      <td className="p-3 text-right">{formatCurrency(cp.total_spend, cur)}</td>
                      <td className="p-3 text-right font-semibold">{formatCurrency(rp.total_spend, cur)}</td>
                      {mp && <td className="p-3 text-right">{formatCurrency(mp.total_spend, cur)}</td>}
                    </tr>
                    <tr>
                      <td className="p-3 font-medium">Expected Customers</td>
                      <td className="p-3 text-right">{formatNumber(cp.expected_customers, 0)}</td>
                      <td className="p-3 text-right font-semibold text-primary">
                        {formatNumber(rp.expected_customers, 0)}
                      </td>
                      {mp && <td className="p-3 text-right">{formatNumber(mp.expected_customers, 0)}</td>}
                    </tr>
                    <tr>
                      <td className="p-3 font-medium">Expected Revenue</td>
                      <td className="p-3 text-right">{formatCurrency(cp.expected_revenue, cur)}</td>
                      <td className="p-3 text-right font-semibold text-emerald-600 dark:text-emerald-400">
                        {formatCurrency(rp.expected_revenue, cur)}
                      </td>
                      {mp && <td className="p-3 text-right">{formatCurrency(mp.expected_revenue, cur)}</td>}
                    </tr>
                    <tr>
                      <td className="p-3 font-medium">Expected CAC</td>
                      <td className="p-3 text-right">{formatCurrency(cp.expected_cac, cur)}</td>
                      <td className="p-3 text-right font-semibold">{formatCurrency(rp.expected_cac, cur)}</td>
                      {mp && <td className="p-3 text-right">{formatCurrency(mp.expected_cac, cur)}</td>}
                    </tr>
                    <tr>
                      <td className="p-3 font-medium">Expected ROAS</td>
                      <td className="p-3 text-right">{cp.expected_roas ? `${cp.expected_roas.toFixed(2)}x` : "N/A"}</td>
                      <td className="p-3 text-right font-semibold">
                        {rp.expected_roas ? `${rp.expected_roas.toFixed(2)}x` : "N/A"}
                      </td>
                      {mp && (
                        <td className="p-3 text-right">{mp.expected_roas ? `${mp.expected_roas.toFixed(2)}x` : "N/A"}</td>
                      )}
                    </tr>
                  </tbody>
                </table>
              </div>

              {/* Chart + Sliders */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-card border border-border rounded-xl p-5 space-y-3">
                  <h2 className="font-semibold text-sm">Current vs. Recommended Channel Allocation</h2>
                  <div className="h-80">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.channel_allocations}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                        <XAxis dataKey="channel" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="current_spend" name="Current Spend" fill="#64748b" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="recommended_spend" name="Recommended Spend" fill="#2563eb" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="bg-card border border-border rounded-xl p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <h2 className="font-semibold text-sm">Interactive Channel Sliders</h2>
                    <button
                      onClick={() => runOptimize(totalBudget, objective, false)}
                      className="text-xs text-primary hover:underline font-medium"
                    >
                      Simulate Manual Mix
                    </button>
                  </div>
                  <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
                    {result.channel_allocations.map((row: any) => (
                      <div key={row.channel} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="font-medium">{row.channel}</span>
                          <span className="text-muted-foreground">
                            Slider: {formatCurrency(manualSliders[row.channel] ?? row.recommended_spend, cur)} (Rec:{" "}
                            {formatCurrency(row.recommended_spend, cur)})
                          </span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={Math.max(totalBudget * 0.7, row.max_spend)}
                          step={50}
                          value={manualSliders[row.channel] ?? row.recommended_spend}
                          onChange={(e) =>
                            setManualSliders((prev) => ({
                              ...prev,
                              [row.channel]: Number(e.target.value),
                            }))
                          }
                          className="w-full accent-primary"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </AppShell>
    </AuthGate>
  );
}
