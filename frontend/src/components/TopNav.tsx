"use client";

import React from "react";
import {
  Briefcase,
  Cpu,
  History,
  Layers,
  LogIn,
  LogOut,
  RefreshCw,
  RotateCcw,
  Save,
  Settings,
  Sparkles,
  UserCheck,
} from "lucide-react";
import type { ActiveTab, ClientAISettings } from "@/types/tailorcv";

interface TopNavProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  roleTitle?: string;
  companyName?: string;
  aiSettings: ClientAISettings;
  onOpenSettings: () => void;
  onReset: () => void;
  onRegenerate: () => void;
  onSaveVersion: () => void;
  canRegenerate: boolean;
  canSave: boolean;
  isBusy: boolean;
  isSaving: boolean;
  supabaseAuthEnabled: boolean;
  userEmail: string | null;
  onOpenAuth: () => void;
  onSignOut: () => void;
}

const PROVIDER_BADGE_LABELS: Record<ClientAISettings["provider"], string> = {
  gemini: "Gemini",
  groq: "Groq",
  openrouter: "OpenRouter",
  ollama: "Ollama Local",
};

export function TopNav({
  activeTab,
  onTabChange,
  roleTitle,
  companyName,
  aiSettings,
  onOpenSettings,
  onReset,
  onRegenerate,
  onSaveVersion,
  canRegenerate,
  canSave,
  isBusy,
  isSaving,
  supabaseAuthEnabled,
  userEmail,
  onOpenAuth,
  onSignOut,
}: TopNavProps) {
  const navItems: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    { id: "studio", label: "Studio", icon: <Sparkles className="h-4 w-4" /> },
    { id: "profile", label: "Master Profile", icon: <Layers className="h-4 w-4" /> },
    { id: "history", label: "History", icon: <History className="h-4 w-4" /> },
  ];

  const activeModel = aiSettings.models[aiSettings.provider] || "";

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1920px] items-center justify-between gap-3 px-4 lg:px-6">
        {/* Left: Logo + Active Role/Company Pill */}
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => onTabChange("studio")}
            className="flex items-center gap-2.5 text-left focus:outline-none"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <path d="m9 15 2 2 4-4" />
              </svg>
            </div>
            <div className="leading-tight">
              <div className="flex items-center gap-1.5">
                <span className="text-sm font-bold tracking-tight text-slate-900">
                  TailorCV
                </span>
                <span className="hidden rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide text-indigo-700 sm:inline-block">
                  Studio
                </span>
              </div>
              <p className="hidden text-[11px] text-slate-500 xl:block">
                Anti-Hallucination Resume Workbench
              </p>
            </div>
          </button>

          {(roleTitle || companyName) && (
            <div className="hidden max-w-[260px] items-center gap-1.5 truncate rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 md:flex">
              <Briefcase className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
              <span className="truncate">
                {roleTitle || "Target Role"}
                {companyName ? ` @ ${companyName}` : ""}
              </span>
            </div>
          )}
        </div>

        {/* Center: Primary Navigation */}
        <nav
          aria-label="Primary Navigation"
          className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100/80 p-1"
        >
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onTabChange(item.id)}
                className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-all sm:px-3 ${
                  active
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {item.icon}
                <span className="hidden sm:inline">{item.label}</span>
              </button>
            );
          })}
          <button
            type="button"
            onClick={onOpenSettings}
            className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-slate-600 transition-all hover:text-slate-900 sm:px-3"
          >
            <Settings className="h-4 w-4" />
            <span className="hidden sm:inline">Settings</span>
          </button>
        </nav>

        {/* Right: Provider Badge + Actions + Optional Auth */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenSettings}
            title="Switch LLM provider or embedding engine"
            className="hidden items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50/70 px-2.5 py-1 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100 lg:flex"
          >
            <Cpu className="h-3.5 w-3.5" />
            <span>{PROVIDER_BADGE_LABELS[aiSettings.provider]}</span>
            {activeModel && (
              <span className="max-w-[125px] truncate font-mono text-[10px] text-indigo-500">
                · {activeModel}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={onReset}
            disabled={isBusy}
            title="Reset workspace session"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-45"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span className="hidden xl:inline">Reset</span>
          </button>

          <button
            type="button"
            onClick={onRegenerate}
            disabled={!canRegenerate || isBusy}
            title="Regenerate tailored rewrites"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-45"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isBusy ? "animate-spin" : ""}`} />
            <span className="hidden xl:inline">Regenerate</span>
          </button>

          <button
            type="button"
            onClick={onSaveVersion}
            disabled={!canSave || isBusy || isSaving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
          >
            <Save className="h-3.5 w-3.5" />
            <span>{isSaving ? "Saving..." : "Save Version"}</span>
          </button>

          {supabaseAuthEnabled ? (
            userEmail ? (
              <button
                type="button"
                onClick={onSignOut}
                title={`Signed in as ${userEmail} — Click to sign out`}
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-700 transition hover:bg-emerald-100"
              >
                <UserCheck className="h-3.5 w-3.5" />
                <span className="hidden max-w-[100px] truncate 2xl:inline">{userEmail}</span>
                <LogOut className="h-3 w-3 opacity-75" />
              </button>
            ) : (
              <button
                type="button"
                onClick={onOpenAuth}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span>Sign In</span>
              </button>
            )
          ) : null}
        </div>
      </div>
    </header>
  );
}
