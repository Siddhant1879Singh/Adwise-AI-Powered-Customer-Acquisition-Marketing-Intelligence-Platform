"use client";

import React, { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/api";

export default function CampaignsPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [currency, setCurrency] = useState("USD");
  const [search, setSearch] = useState("");
  const [channel, setChannel] = useState("");
  const [dateStart, setDateStart] = useState("");
  const [dateEnd, setDateEnd] = useState("");
  const [sortBy, setSortBy] = useState("roas");
  const [sortDir, setSortDir] = useState("desc");
  const [selected, setSelected] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") return;
    const params = new URLSearchParams({
      workspace_id: activeWorkspace.id,
      dataset_id: activeDataset.id,
      sort_by: sortBy,
      sort_dir: sortDir,
    });
    if (search) params.set("search", search);
    if (channel) params.set("channel", channel);
    if (dateStart) params.set("date_start", dateStart);
    if (dateEnd) params.set("date_end", dateEnd);

    setLoading(true);
    apiFetch(`/analytics/campaigns?${params.toString()}`)
      .then((res) => {
        setCampaigns(res.items || []);
        setCurrency(res.currency || activeWorkspace.currency);
      })
      .finally(() => setLoading(false));
  }, [activeWorkspace, activeDataset, search, channel, dateStart, dateEnd, sortBy, sortDir]);

  const uniqueChannels = Array.from(new Set(campaigns.map((c) => c.channel)));

  const statusBadge = (status: string) => {
    const map: Record<string, string> = {
      top_performer: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
      healthy: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
      underperforming: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
      losing_money: "bg-red-500/15 text-red-600 dark:text-red-400",
      insufficient_data: "bg-muted text-muted-foreground",
    };
    return (
      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${map[status] || map.insufficient_data}`}>
        {status.replace("_", " ")}
      </span>
    );
  };

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Campaign Analytics</h1>
            <p className="text-sm text-muted-foreground">
              Filter, sort, and inspect campaign-level efficiency, acquisition cost, and ROAS trends.
            </p>
          </div>

          <div className="bg-card border border-border rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="relative">
              <Search className="w-4 h-4 absolute left-3 top-2.5 text-muted-foreground" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search campaigns..."
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-input bg-background text-sm"
              />
            </div>
            <select
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
              className="rounded-lg border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="">All Channels</option>
              {uniqueChannels.map((ch) => (
                <option key={ch} value={ch}>
                  {ch}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={dateStart}
              onChange={(e) => setDateStart(e.target.value)}
              className="rounded-lg border border-input bg-background px-3 py-2 text-sm"
            />
            <input
              type="date"
              value={dateEnd}
              onChange={(e) => setDateEnd(e.target.value)}
              className="rounded-lg border border-input bg-background px-3 py-2 text-sm"
            />
            <div className="flex gap-2">
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="flex-1 rounded-lg border border-input bg-background px-2.5 py-2 text-sm"
              >
                <option value="roas">Sort: ROAS</option>
                <option value="cac">Sort: CAC</option>
                <option value="total_revenue">Sort: Revenue</option>
                <option value="total_spend">Sort: Spend</option>
                <option value="total_conversions">Sort: Conversions</option>
              </select>
              <button
                onClick={() => setSortDir((d) => (d === "desc" ? "asc" : "desc"))}
                className="px-3 py-2 rounded-lg border border-border text-xs font-medium hover:bg-muted"
              >
                {sortDir.toUpperCase()}
              </button>
            </div>
          </div>

          <div className="bg-card border border-border rounded-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50 text-xs uppercase text-muted-foreground text-left border-b border-border">
                  <tr>
                    <th className="p-3">Campaign</th>
                    <th className="p-3">Channel</th>
                    <th className="p-3">Status</th>
                    <th className="p-3 text-right">Spend</th>
                    <th className="p-3 text-right">Revenue</th>
                    <th className="p-3 text-right">Customers</th>
                    <th className="p-3 text-right">CAC</th>
                    <th className="p-3 text-right">ROAS</th>
                    <th className="p-3 text-right">Conv. Rate</th>
                    <th className="p-3 text-right">Trend</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {loading ? (
                    <tr>
                      <td colSpan={10} className="p-8 text-center text-muted-foreground">
                        Loading campaigns...
                      </td>
                    </tr>
                  ) : campaigns.length === 0 ? (
                    <tr>
                      <td colSpan={10} className="p-8 text-center text-muted-foreground">
                        No campaigns found. Upload or load demo data first.
                      </td>
                    </tr>
                  ) : (
                    campaigns.map((c) => (
                      <tr
                        key={`${c.campaign_name}-${c.channel}`}
                        onClick={() => setSelected(c)}
                        className="hover:bg-muted/40 cursor-pointer transition-colors"
                      >
                        <td className="p-3 font-medium">{c.campaign_name}</td>
                        <td className="p-3 text-muted-foreground">{c.channel}</td>
                        <td className="p-3">{statusBadge(c.status)}</td>
                        <td className="p-3 text-right">{formatCurrency(c.total_spend, currency)}</td>
                        <td className="p-3 text-right">{formatCurrency(c.total_revenue, currency)}</td>
                        <td className="p-3 text-right">{formatNumber(c.total_customers)}</td>
                        <td className="p-3 text-right">{formatCurrency(c.cac, currency)}</td>
                        <td className="p-3 text-right font-semibold">
                          {c.roas !== null ? `${c.roas.toFixed(2)}x` : "N/A"}
                        </td>
                        <td className="p-3 text-right">
                          {c.conversion_rate !== null ? `${c.conversion_rate.toFixed(2)}%` : "N/A"}
                        </td>
                        <td className="p-3 text-right">
                          {c.roas_trend_pct !== null ? (
                            <span className={c.roas_trend_pct >= 0 ? "text-emerald-600" : "text-red-500"}>
                              {c.roas_trend_pct >= 0 ? "+" : ""}
                              {c.roas_trend_pct}%
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Campaign Detail Modal */}
          {selected && (
            <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
              <div className="bg-card border border-border rounded-xl max-w-lg w-full p-6 space-y-4 shadow-xl">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-lg font-semibold">{selected.campaign_name}</h3>
                    <p className="text-xs text-muted-foreground">
                      {selected.channel} · {selected.date_start} to {selected.date_end} ({selected.days_active} days)
                    </p>
                  </div>
                  <button onClick={() => setSelected(null)} className="text-muted-foreground hover:text-foreground">
                    <X className="w-5 h-5" />
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">Spend</div>
                    <div className="font-semibold">{formatCurrency(selected.total_spend, currency)}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">Revenue</div>
                    <div className="font-semibold">{formatCurrency(selected.total_revenue, currency)}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">CAC</div>
                    <div className="font-semibold">{formatCurrency(selected.cac, currency)}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">ROAS</div>
                    <div className="font-semibold">{selected.roas !== null ? `${selected.roas.toFixed(2)}x` : "N/A"}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">CPC / CPL</div>
                    <div className="font-semibold">
                      {formatCurrency(selected.cpc, currency)} / {formatCurrency(selected.cpl, currency)}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/40">
                    <div className="text-xs text-muted-foreground">CTR / Conv Rate</div>
                    <div className="font-semibold">
                      {selected.ctr !== null ? `${selected.ctr.toFixed(2)}%` : "N/A"} /{" "}
                      {selected.conversion_rate !== null ? `${selected.conversion_rate.toFixed(2)}%` : "N/A"}
                    </div>
                  </div>
                </div>
                <div className="text-xs text-muted-foreground">
                  {selected.profit_label}: <strong>{formatCurrency(selected.profit_value, currency)}</strong>
                </div>
              </div>
            </div>
          )}
        </div>
      </AppShell>
    </AuthGate>
  );
}
