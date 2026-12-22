export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("adwise_token");
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem("adwise_token", token);
  else localStorage.removeItem("adwise_token");
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      if (typeof errData?.detail === "string") {
        message = errData.detail;
      } else if (errData?.detail?.message) {
        message = errData.detail.message;
      }
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  if (res.status === 204) return null as T;
  return res.json() as Promise<T>;
}

export function formatCurrency(
  value: number | null | undefined,
  currency: string = "USD"
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: Math.abs(value) >= 100 ? 0 : 2,
    }).format(value);
  } catch {
    return `${currency} ${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  }
}

export function formatNumber(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  return value.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface Workspace {
  id: string;
  name: string;
  description?: string | null;
  currency: string;
  owner_id: string;
  dataset_count: number;
}

export interface DatasetColumn {
  id: string;
  source_name: string;
  mapped_field: string | null;
  detected_type: string;
  null_count: number;
  unique_count: number;
  sample_values: any[] | null;
  confidence: number;
}

export interface Dataset {
  id: string;
  workspace_id: string;
  name: string;
  original_filename: string;
  row_count: number;
  processed_row_count: number;
  status: string;
  is_demo: boolean;
  column_mapping: Record<string, string> | null;
  validation_report: any;
  processing_metadata: any;
  date_start: string | null;
  date_end: string | null;
  columns: DatasetColumn[];
}
