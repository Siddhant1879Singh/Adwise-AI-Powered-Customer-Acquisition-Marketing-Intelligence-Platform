"use client";

import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Upload, X } from "lucide-react";
import { apiFetch, Dataset } from "@/lib/api";

const STANDARD_FIELDS = [
  { value: "", label: "-- Ignore Column --" },
  { value: "date", label: "Date (Required)" },
  { value: "campaign_name", label: "Campaign Name (Required)" },
  { value: "channel", label: "Channel (Required)" },
  { value: "spend", label: "Advertising Spend (Required)" },
  { value: "revenue", label: "Revenue" },
  { value: "customers_acquired", label: "Customers Acquired" },
  { value: "impressions", label: "Impressions" },
  { value: "clicks", label: "Clicks" },
  { value: "leads", label: "Leads" },
  { value: "conversions", label: "Conversions" },
  { value: "average_order_value", label: "Average Order Value" },
  { value: "campaign_objective", label: "Campaign Objective" },
  { value: "cogs", label: "Cost of Goods Sold (COGS)" },
];

export function CsvUploadModal({
  workspaceId,
  onClose,
  onProcessed,
}: {
  workspaceId: string;
  onClose: () => void;
  onProcessed: () => Promise<void>;
}) {
  const [step, setStep] = useState<"upload" | "map" | "done">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dropDuplicates, setDropDuplicates] = useState(true);
  const [dropNegatives, setDropNegatives] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("workspace_id", workspaceId);
      if (datasetName.trim()) form.append("name", datasetName.trim());
      form.append("file", file);

      const ds = await apiFetch<Dataset>("/datasets/upload", {
        method: "POST",
        body: form,
      });
      setDataset(ds);
      setMapping(ds.column_mapping || {});
      setStep("map");
    } catch (err: any) {
      setError(err.message || "Failed to upload CSV");
    } finally {
      setBusy(false);
    }
  };

  const handleValidate = async () => {
    if (!dataset) return;
    setBusy(true);
    setError(null);
    try {
      const ds = await apiFetch<Dataset>(`/datasets/${dataset.id}/validate`, {
        method: "POST",
        body: JSON.stringify({ column_mapping: mapping }),
      });
      setDataset(ds);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleProcess = async () => {
    if (!dataset) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch<Dataset>(`/datasets/${dataset.id}/process`, {
        method: "POST",
        body: JSON.stringify({
          column_mapping: mapping,
          drop_duplicates: dropDuplicates,
          drop_negative_rows: dropNegatives,
        }),
      });
      setStep("done");
      await onProcessed();
    } catch (err: any) {
      setError(err.message || "Processing failed");
    } finally {
      setBusy(false);
    }
  };

  const vr = dataset?.validation_report;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-card border border-border rounded-xl max-w-3xl w-full p-6 space-y-5 shadow-2xl my-8">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2.5">
            <FileSpreadsheet className="w-5 h-5 text-primary" />
            <h3 className="text-lg font-semibold">
              {step === "upload" ? "Upload Campaign CSV" : "Schema Mapping & Data Validation"}
            </h3>
          </div>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X className="w-5 h-5" />
          </button>
        </div>

        {error && (
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-600 dark:text-red-400 text-sm">
            {error}
          </div>
        )}

        {step === "upload" && (
          <form onSubmit={handleUpload} className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Dataset Name (optional)</label>
              <input
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                placeholder="e.g., H1 2026 Paid Acquisition"
                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
              />
            </div>

            <label className="border-2 border-dashed border-border hover:border-primary/60 rounded-xl p-8 flex flex-col items-center justify-center cursor-pointer transition-colors bg-muted/30">
              <Upload className="w-8 h-8 text-primary mb-2" />
              <span className="text-sm font-medium">
                {file ? file.name : "Click to select a .csv file (up to 25 MB)"}
              </span>
              <span className="text-xs text-muted-foreground mt-1">
                Flexible headers supported — automatic schema detection + manual mapping
              </span>
              <input
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>

            <div className="flex justify-end gap-2">
              <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-border text-sm">
                Cancel
              </button>
              <button
                type="submit"
                disabled={!file || busy}
                className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50"
              >
                {busy ? "Uploading & Inspecting..." : "Upload & Detect Schema"}
              </button>
            </div>
          </form>
        )}

        {step === "map" && dataset && (
          <div className="space-y-4">
            {/* Validation Summary */}
            {vr && (
              <div className="p-4 rounded-lg border border-border bg-muted/30 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    {vr.is_valid ? (
                      <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                    ) : (
                      <AlertTriangle className="w-5 h-5 text-amber-500" />
                    )}
                    <span className="font-medium text-sm">
                      {vr.is_valid ? "Schema Valid — Ready to Process" : "Action Needed: Map Required Columns"}
                    </span>
                  </div>
                  <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-primary/10 text-primary">
                    Quality Score: {vr.quality_score}/100 ({vr.row_count} rows)
                  </span>
                </div>

                {vr.errors?.map((e: any, i: number) => (
                  <p key={i} className="text-xs text-red-600 dark:text-red-400">
                    • {e.message}
                  </p>
                ))}
                {vr.warnings?.slice(0, 5).map((w: any, i: number) => (
                  <p key={i} className="text-xs text-amber-600 dark:text-amber-400">
                    • {w.message}
                  </p>
                ))}
              </div>
            )}

            {/* Column Mapping Table */}
            <div className="max-h-72 overflow-y-auto border border-border rounded-lg">
              <table className="w-full text-sm">
                <thead className="bg-muted/60 text-left text-xs uppercase text-muted-foreground sticky top-0">
                  <tr>
                    <th className="p-2.5">CSV Column</th>
                    <th className="p-2.5">Type / Nulls</th>
                    <th className="p-2.5">Sample</th>
                    <th className="p-2.5">Map To AdWise Field</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {dataset.columns.map((col) => (
                    <tr key={col.id}>
                      <td className="p-2.5 font-medium">{col.source_name}</td>
                      <td className="p-2.5 text-xs text-muted-foreground">
                        {col.detected_type} · {col.null_count} nulls
                      </td>
                      <td className="p-2.5 text-xs text-muted-foreground max-w-[160px] truncate">
                        {(col.sample_values || []).join(", ")}
                      </td>
                      <td className="p-2.5">
                        <select
                          value={mapping[col.source_name] || ""}
                          onChange={(e) => {
                            const val = e.target.value;
                            setMapping((prev) => {
                              const next = { ...prev };
                              if (!val) delete next[col.source_name];
                              else next[col.source_name] = val;
                              return next;
                            });
                          }}
                          className="w-full rounded-md border border-input bg-background px-2 py-1 text-xs"
                        >
                          {STANDARD_FIELDS.map((f) => (
                            <option key={f.value} value={f.value}>
                              {f.label}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={dropDuplicates}
                  onChange={(e) => setDropDuplicates(e.target.checked)}
                />
                Remove duplicate rows
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={dropNegatives}
                  onChange={(e) => setDropNegatives(e.target.checked)}
                />
                Exclude rows with negative spend/revenue
              </label>
            </div>

            <div className="flex justify-between items-center pt-2">
              <button
                type="button"
                onClick={handleValidate}
                disabled={busy}
                className="px-3 py-2 rounded-lg border border-border text-sm hover:bg-muted"
              >
                Re-Validate Mapping
              </button>
              <div className="flex gap-2">
                <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-border text-sm">
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleProcess}
                  disabled={busy || !vr?.is_valid}
                  className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50"
                >
                  {busy ? "Processing..." : "Process & Analyze Dataset"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
