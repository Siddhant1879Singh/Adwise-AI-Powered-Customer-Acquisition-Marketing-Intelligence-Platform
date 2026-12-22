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
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/api";

export default function ChannelsPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [channels, setChannels] = useState<any[]>([]);
  const [currency, setCurrency] = useState("USD");

  useEffect(() => {
    if (!activeWorkspace || !activeDataset || activeDataset.status !== "processed") return;
    apiFetch(`/analytics/channels?workspace_id=${activeWorkspace.id}&dataset_id=${activeDataset.id}`)
      .then((res) => {
        setChannels(res.channels || []);
        setCurrency(res.currency || activeWorkspace.currency);
      });
  }, [activeWorkspace, activeDataset]);

  return (
    <AuthGate>
      <AppShell>
        <div className="space-y-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Channel Performance</h1>
            <p className="text-sm text-muted-foreground">
              Compare spend distribution, revenue contribution, CAC, and ROAS across normalized marketing channels.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-card border border-border rounded-xl p-5 space-y-3">
              <h2 className="font-semibold text-sm">ROAS by Channel</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={channels}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="channel" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="roas" name="ROAS (x)" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-card border border-border rounded-xl p-5 space-y-3">
              <h2 className="font-semibold text-sm">Customer Acquisition Cost (CAC) by Channel</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={channels}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="channel" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="cac" name="CAC" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="bg-card border border-border rounded-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50 text-xs uppercase text-muted-foreground text-left border-b border-border">
                  <tr>
                    <th className="p-3">Channel</th>
                    <th className="p-3 text-right">Campaigns</th>
                    <th className="p-3 text-right">Spend</th>
                    <th className="p-3 text-right">Spend Share</th>
                    <th className="p-3 text-right">Revenue</th>
                    <th className="p-3 text-right">Rev Share</th>
                    <th className="p-3 text-right">Customers</th>
                    <th className="p-3 text-right">CAC</th>
                    <th className="p-3 text-right">ROAS</th>
                    <th className="p-3 text-right">CTR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {channels.map((ch) => (
                    <tr key={ch.channel}>
                      <td className="p-3 font-medium">{ch.channel}</td>
                      <td className="p-3 text-right">{ch.campaign_count}</td>
                      <td className="p-3 text-right">{formatCurrency(ch.total_spend, currency)}</td>
                      <td className="p-3 text-right">{ch.spend_share_pct?.toFixed(1)}%</td>
                      <td className="p-3 text-right">{formatCurrency(ch.total_revenue, currency)}</td>
                      <td className="p-3 text-right">{ch.revenue_share_pct?.toFixed(1)}%</td>
                      <td className="p-3 text-right">{formatNumber(ch.total_customers)}</td>
                      <td className="p-3 text-right">{formatCurrency(ch.cac, currency)}</td>
                      <td className="p-3 text-right font-semibold">
                        {ch.roas !== null ? `${ch.roas.toFixed(2)}x` : "N/A"}
                      </td>
                      <td className="p-3 text-right">{ch.ctr !== null ? `${ch.ctr.toFixed(2)}%` : "N/A"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </AppShell>
    </AuthGate>
  );
}
