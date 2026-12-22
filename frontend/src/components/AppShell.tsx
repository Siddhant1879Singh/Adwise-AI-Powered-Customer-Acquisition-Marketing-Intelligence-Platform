"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Bot,
  FileText,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Plus,
  Settings,
  Sliders,
  Sparkles,
  Sun,
  TrendingUp,
  Upload,
  X,
} from "lucide-react";
import { useApp } from "@/components/AppProvider";
import { apiFetch } from "@/lib/api";
import { CsvUploadModal } from "@/components/CsvUploadModal";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/campaigns", label: "Campaign Analytics", icon: BarChart3 },
  { href: "/channels", label: "Channel Performance", icon: Layers },
  { href: "/forecasting", label: "Forecasting", icon: TrendingUp },
  { href: "/optimizer", label: "Budget Optimizer", icon: Sliders },
  { href: "/assistant", label: "AI Marketing Assistant", icon: Bot },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {
    user,
    workspaces,
    activeWorkspace,
    datasets,
    activeDataset,
    theme,
    toggleTheme,
    selectWorkspace,
    selectDataset,
    refreshWorkspaces,
    refreshDatasets,
    logout,
  } = useApp();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [wsModalOpen, setWsModalOpen] = useState(false);
  const [wsName, setWsName] = useState("");
  const [wsCurrency, setWsCurrency] = useState("USD");
  const [loadingDemo, setLoadingDemo] = useState(false);

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsName.trim()) return;
    await apiFetch("/workspaces", {
      method: "POST",
      body: JSON.stringify({ name: wsName.trim(), currency: wsCurrency }),
    });
    setWsName("");
    setWsModalOpen(false);
    await refreshWorkspaces();
  };

  const handleLoadDemo = async () => {
    if (!activeWorkspace) return;
    setLoadingDemo(true);
    try {
      await apiFetch(`/datasets/demo?workspace_id=${activeWorkspace.id}`, {
        method: "POST",
      });
      await refreshDatasets(activeWorkspace.id);
    } finally {
      setLoadingDemo(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-card border-r border-border flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-border">
          <Link href="/" className="flex items-center gap-2.5 font-bold text-lg tracking-tight">
            <div className="w-8 h-8 rounded-lg bg-primary text-primary-foreground flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </div>
            <span>AdWise</span>
          </Link>
          <button onClick={() => setMobileOpen(false)} className="lg:hidden p-1 text-muted-foreground">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Workspace Switcher */}
        <div className="p-4 border-b border-border space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-muted-foreground uppercase tracking-wider">
            <span>Workspace</span>
            <button
              onClick={() => setWsModalOpen(true)}
              className="text-primary hover:underline flex items-center gap-0.5 normal-case font-medium"
            >
              <Plus className="w-3.5 h-3.5" /> New
            </button>
          </div>
          <select
            value={activeWorkspace?.id || ""}
            onChange={(e) => selectWorkspace(e.target.value)}
            className="w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {workspaces.length === 0 && <option value="">No workspace</option>}
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name} ({ws.currency})
              </option>
            ))}
          </select>

          {datasets.length > 0 && (
            <div className="pt-1">
              <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-1">
                Dataset
              </div>
              <select
                value={activeDataset?.id || ""}
                onChange={(e) => selectDataset(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-ring"
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} {d.is_demo ? "(Synthetic Demo)" : ""}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        {/* User Footer */}
        <div className="p-4 border-t border-border flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm font-medium truncate">{user?.full_name}</p>
            <p className="text-xs text-muted-foreground truncate">{user?.email}</p>
          </div>
          <button
            onClick={logout}
            title="Sign out"
            className="p-2 rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 border-b border-border bg-card/80 backdrop-blur px-4 lg:px-8 flex items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-md border border-border"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-sm text-muted-foreground">
              <span className="font-medium text-foreground">{activeWorkspace?.name || "Select Workspace"}</span>
              {activeDataset?.is_demo && (
                <span className="px-2 py-0.5 text-xs rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-400 font-medium">
                  Synthetic Demo Data
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {activeWorkspace && (
              <>
                <button
                  onClick={handleLoadDemo}
                  disabled={loadingDemo}
                  className="px-3 py-1.5 rounded-lg border border-border bg-background hover:bg-muted text-xs font-medium transition-colors disabled:opacity-50"
                >
                  {loadingDemo ? "Loading Demo..." : "Load Demo Data"}
                </button>
                <button
                  onClick={() => setUploadOpen(true)}
                  className="px-3 py-1.5 rounded-lg bg-primary text-primary-foreground hover:opacity-90 text-xs font-medium flex items-center gap-1.5 transition-opacity"
                >
                  <Upload className="w-3.5 h-3.5" />
                  Upload CSV
                </button>
              </>
            )}
            <button
              onClick={toggleTheme}
              title="Toggle theme"
              className="p-2 rounded-lg border border-border bg-background hover:bg-muted"
            >
              {theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>

      {/* Create Workspace Modal */}
      {wsModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-card border border-border rounded-xl max-w-md w-full p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold">Create Marketing Workspace</h3>
              <button onClick={() => setWsModalOpen(false)} className="text-muted-foreground hover:text-foreground">
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreateWorkspace} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Workspace Name</label>
                <input
                  required
                  value={wsName}
                  onChange={(e) => setWsName(e.target.value)}
                  placeholder="e.g., Q4 Growth Marketing"
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Currency</label>
                <select
                  value={wsCurrency}
                  onChange={(e) => setWsCurrency(e.target.value)}
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                >
                  <option value="USD">USD ($)</option>
                  <option value="INR">INR (₹)</option>
                  <option value="EUR">EUR (€)</option>
                  <option value="GBP">GBP (£)</option>
                </select>
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setWsModalOpen(false)}
                  className="px-4 py-2 rounded-lg border border-border text-sm"
                >
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium">
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CSV Upload & Schema Mapper Modal */}
      {uploadOpen && activeWorkspace && (
        <CsvUploadModal
          workspaceId={activeWorkspace.id}
          onClose={() => setUploadOpen(false)}
          onProcessed={async () => {
            setUploadOpen(false);
            await refreshDatasets(activeWorkspace.id);
          }}
        />
      )}
    </div>
  );
}
