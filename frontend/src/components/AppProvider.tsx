"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, Dataset, getToken, setToken, User, Workspace } from "@/lib/api";

interface AppContextValue {
  user: User | null;
  loadingAuth: boolean;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  datasets: Dataset[];
  activeDataset: Dataset | null;
  theme: "light" | "dark";
  toggleTheme: () => void;
  loginWithToken: (token: string, user: User) => Promise<void>;
  logout: () => void;
  selectWorkspace: (id: string) => void;
  selectDataset: (id: string) => void;
  refreshWorkspaces: () => Promise<void>;
  refreshDatasets: (wsId?: string) => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [activeDatasetId, setActiveDatasetId] = useState<string | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    const saved = localStorage.getItem("adwise_theme");
    if (saved === "dark") {
      setTheme("dark");
      document.documentElement.classList.add("dark");
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "light" ? "dark" : "light";
      localStorage.setItem("adwise_theme", next);
      if (next === "dark") document.documentElement.classList.add("dark");
      else document.documentElement.classList.remove("dark");
      return next;
    });
  }, []);

  const refreshDatasets = useCallback(async (wsId?: string) => {
    const targetWs = wsId || activeWorkspaceId;
    if (!targetWs) {
      setDatasets([]);
      setActiveDatasetId(null);
      return;
    }
    try {
      const list = await apiFetch<Dataset[]>(`/datasets?workspace_id=${targetWs}`);
      setDatasets(list);
      const processed = list.find((d) => d.status === "processed");
      setActiveDatasetId((prev) =>
        prev && list.some((d) => d.id === prev) ? prev : processed?.id || list[0]?.id || null
      );
    } catch {
      setDatasets([]);
    }
  }, [activeWorkspaceId]);

  const refreshWorkspaces = useCallback(async () => {
    if (!getToken()) return;
    const list = await apiFetch<Workspace[]>("/workspaces");
    setWorkspaces(list);
    const savedWs = localStorage.getItem("adwise_workspace_id");
    const chosen =
      list.find((w) => w.id === activeWorkspaceId)?.id ||
      list.find((w) => w.id === savedWs)?.id ||
      list[0]?.id ||
      null;
    setActiveWorkspaceId(chosen);
    if (chosen) {
      localStorage.setItem("adwise_workspace_id", chosen);
      await refreshDatasets(chosen);
    }
  }, [activeWorkspaceId, refreshDatasets]);

  useEffect(() => {
    const bootstrap = async () => {
      const token = getToken();
      if (!token) {
        setLoadingAuth(false);
        return;
      }
      try {
        const me = await apiFetch<User>("/auth/me");
        setUser(me);
        await refreshWorkspaces();
      } catch {
        setToken(null);
        setUser(null);
      } finally {
        setLoadingAuth(false);
      }
    };
    bootstrap();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loginWithToken = async (token: string, u: User) => {
    setToken(token);
    setUser(u);
    await refreshWorkspaces();
  };

  const logout = () => {
    setToken(null);
    localStorage.removeItem("adwise_workspace_id");
    setUser(null);
    setWorkspaces([]);
    setDatasets([]);
    setActiveWorkspaceId(null);
    setActiveDatasetId(null);
  };

  const selectWorkspace = (id: string) => {
    setActiveWorkspaceId(id);
    localStorage.setItem("adwise_workspace_id", id);
    setActiveDatasetId(null);
    refreshDatasets(id);
  };

  const selectDataset = (id: string) => {
    setActiveDatasetId(id);
  };

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) || null;
  const activeDataset = datasets.find((d) => d.id === activeDatasetId) || null;

  return (
    <AppContext.Provider
      value={{
        user,
        loadingAuth,
        workspaces,
        activeWorkspace,
        datasets,
        activeDataset,
        theme,
        toggleTheme,
        loginWithToken,
        logout,
        selectWorkspace,
        selectDataset,
        refreshWorkspaces,
        refreshDatasets,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
