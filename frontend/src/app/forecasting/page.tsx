"use client";

import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play, AlertTriangle } from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/api";

export default function ForecastingPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [forecasts, setForecasts] = useState<any>(null);
  const [currency, setCurrency] = useState("USD");
  const [horizon, setHorizon] = useState(30);
  const [training, setTraining] = useState(false);

  const loadExisting = async () => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") return;
    try {
      const res = await apiFetch(
        `/forecast/results?workspace_id=${activeWorkspace.id}&dataset_id=${activeDataset.id}`
      );
      setForecasts(res.forecasts);
      setCurrency(res.currency || activeWorkspace.currency);
    } catch {
      setForecasts(null);
    }
  };

  useEffect(() => {
    loadExisting();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace, activeDataset]);

  const handleTrain = async () => {
    if (!activeWorkspace || !activeDataset) return;
    setTraining(true);
    try {
      const res = await apiFetch("/forecast/train", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          dataset_id: activeDataset.id,
          horizon_days: horizon,
        }),
      });
      setForecasts(res.forecasts);
      setCurrency(res.currency || activeWorkspace.currency);
    } finally {
      setTraining(false);
    }
  };

  const renderModelBlock = (title: string, fc: any, isCurrency: boolean) => {
    if (!fc) return null;
    const fmt = (v: number | null | undefined) =>
      isCurrency ? formatCurrency(v, currency) : formatNumber(v, 1);

    return (
      <div className="bg-card border border-border rounded-xl p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold">{title}</h2>
            <p className="text-xs text-muted-foreground">
              Model: <strong>{fc.model_name}</strong> (v{fc.model_version}) · Status: {fc.status} · Samples:{" "}
              {fc.sample_count}
            </p>
          </div>
          {fc.summary?.total_predicted !== null && (
            <div className="text-right">
              <div className="text-xs text-muted-foreground">
                {fc.summary.horizon_days}-Day Projected Total
              </div>
              <div className="text-xl font-bold text-primary">{fmt(fc.summary.total_predicted)}</div>
              <div className="text-xs text-muted-foreground">
                95% Interval: {fmt(fc.summary.total_lower)} – {fmt(fc.summary.total_upper)}
              </div>
            </div>
          )}
        </div>

        {fc.limitations?.length > 0 && (
          <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs space-y-1">
            <div className="font-medium flex items-center gap-1.5 text-amber-600 dark:text-amber-400">
              <AlertTriangle className="w-4 h-4" /> Model Assumptions & Limitations
            </div>
            {fc.limitations.map((lim: string, i: number) => (
              <p key={i} className="text-muted-foreground">
                • {lim}
              </p>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div>
            <h3 className="text-xs font-semibold uppercase text-muted-foreground mb-2">
              Forward Forecast ({fc.summary?.horizon_days} Days) with 95% Interval
            </h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={fc.forecast_points}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="upper_bound" name="Upper 95%" stroke="#93c5fd" fill="#93c5fd" fillOpacity={0.2} />
                  <Area type="monotone" dataKey="predicted" name="Predicted" stroke="#2563eb" fill="#2563eb" fillOpacity={0.25} />
                  <Line type="monotone" dataKey="lower_bound" name="Lower 95%" stroke="#64748b" dot={false} strokeDasharray="3 3" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase text-muted-foreground mb-2">
              Actual vs. Predicted (Chronological Holdout)
            </h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={fc.actual_vs_predicted}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="actual" name="Actual" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="predicted" name="Predicted" stroke="#f59e0b" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Evaluation Metrics & Model Comparison */}
        {fc.model_comparison?.length > 0 && (
          <div>
            <h3 className="text-xs font-semibold uppercase text-muted-foreground mb-2">
              Chronological Test Set Comparison (Train: {fc.train_start} → {fc.train_end} | Test: {fc.test_start} →{" "}
              {fc.test_end})
            </h3>
            <div className="overflow-x-auto border border-border rounded-lg">
              <table className="w-full text-xs">
                <thead className="bg-muted/50 text-left text-muted-foreground">
                  <tr>
                    <th className="p-2.5">Model</th>
                    <th className="p-2.5 text-right">MAE</th>
                    <th className="p-2.5 text-right">RMSE</th>
                    <th className="p-2.5 text-right">MAPE</th>
                    <th className="p-2.5">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {fc.model_comparison.map((row: any) => (
                    <tr key={row.model_name} className={row.model_name === fc.model_name ? "bg-primary/5 font-medium" : ""}>
                      <td className="p-2.5">{row.model_name}</td>
                      <td className="p-2.5 text-right">{row.mae}</td>
                      <td className="p-2.5 text-right">{row.rmse}</td>
                      <td className="p-2.5 text-right">{row.mape !== null ? `${row.mape}%` : "N/A"}</td>
                      <td className="p-2.5 text-muted-foreground">{row.mape_note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">ML Forecasting</h1>
              <p className="text-sm text-muted-foreground">
                Chronological train/test evaluation comparing Ridge baseline, Random Forest, Gradient Boosting, and XGBoost.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={horizon}
                onChange={(e) => setHorizon(Number(e.target.value))}
                className="rounded-lg border border-input bg-background px-3 py-2 text-sm"
              >
                <option value={14}>14-Day Horizon</option>
                <option value={30}>30-Day Horizon</option>
                <option value={60}>60-Day Horizon</option>
                <option value={90}>90-Day Horizon</option>
              </select>
              <button
                onClick={handleTrain}
                disabled={training || !activeDataset}
                className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium flex items-center gap-2 disabled:opacity-50"
              >
                <Play className="w-4 h-4" />
                {training ? "Training Models..." : "Train & Forecast"}
              </button>
            </div>
          </div>

          {!forecasts || (!forecasts.revenue && !forecasts.customers_acquired) ? (
            <div className="bg-card border border-border rounded-xl p-10 text-center text-sm text-muted-foreground">
              Click <strong>Train & Forecast</strong> to run the chronological ML pipeline on your active dataset.
            </div>
          ) : (
            <div className="space-y-6">
              {renderModelBlock("Revenue Forecast", forecasts.revenue, true)}
              {renderModelBlock("Customer Acquisition Forecast", forecasts.customers_acquired, false)}
            </div>
          )}
        </div>
      </AppShell>
    </AuthGate>
  );
}
