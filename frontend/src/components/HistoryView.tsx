"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowUpRight,
  Clock,
  Cpu,
  Download,
  ExternalLink,
  History,
  Search,
  Trash2,
} from "lucide-react";
import type { TailoredVersionSummary } from "@/types/tailorcv";

interface HistoryViewProps {
  versions: TailoredVersionSummary[];
  onLoadVersion: (versionId: string) => Promise<void>;
  onDeleteVersion: (versionId: string) => Promise<void>;
  onExportVersion: (versionId: string, format: "pdf" | "docx") => Promise<void>;
}

export function HistoryView({
  versions,
  onLoadVersion,
  onDeleteVersion,
  onExportVersion,
}: HistoryViewProps) {
  const [query, setQuery] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return versions;
    return versions.filter(
      (v) =>
        v.company_name.toLowerCase().includes(q) ||
        v.role_title.toLowerCase().includes(q) ||
        v.llm_provider.toLowerCase().includes(q)
    );
  }, [versions, query]);

  return (
    <div className="mx-auto max-w-5xl space-y-5 p-4 lg:p-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-lg font-bold text-slate-900">
            Tailored Version History
          </h1>
          <p className="mt-0.5 text-xs text-slate-500">
            Every saved company-specific resume version with before/after ATS scores, diff decisions, and instant PDF/DOCX export.
          </p>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by company or role..."
            className="w-full rounded-lg border border-slate-200 py-2 pl-8 pr-3 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <History className="h-10 w-10 text-slate-300" />
          <h2 className="mt-3 text-sm font-bold text-slate-900">
            {versions.length === 0 ? "No Saved Versions Yet" : "No Matching Versions"}
          </h2>
          <p className="mt-1 max-w-md text-xs text-slate-500">
            Tailor your resume in the Studio and click{" "}
            <strong className="text-slate-700">Save Version</strong> to archive role-specific resumes here.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((v) => {
            const delta = Math.round((v.after_score - v.before_score) * 10) / 10;
            const isBusy = busyId === v.id;
            return (
              <div
                key={v.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-slate-300"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold text-slate-900">
                      {v.role_title}
                    </h3>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {v.company_name}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums text-emerald-700">
                      {Math.round(v.before_score)}% → {Math.round(v.after_score)}%
                      {delta > 0 && (
                        <span className="inline-flex items-center">
                          <ArrowUpRight className="h-3 w-3" />+{delta}%
                        </span>
                      )}
                    </span>
                  </div>

                  <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <Cpu className="h-3 w-3" />
                      {v.llm_provider} · {v.llm_model}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {new Date(v.updated_at).toLocaleString()}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={async () => {
                      setBusyId(v.id);
                      try {
                        await onExportVersion(v.id, "pdf");
                      } finally {
                        setBusyId(null);
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    PDF
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={async () => {
                      setBusyId(v.id);
                      try {
                        await onExportVersion(v.id, "docx");
                      } finally {
                        setBusyId(null);
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    DOCX
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={async () => {
                      setBusyId(v.id);
                      try {
                        await onLoadVersion(v.id);
                      } finally {
                        setBusyId(null);
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open in Studio
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void onDeleteVersion(v.id)}
                    title="Delete version"
                    className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
