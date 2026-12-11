"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  Cpu,
  Database,
  Eye,
  EyeOff,
  FileText,
  Globe,
  KeyRound,
  Loader2,
  Server,
  Shield,
  X,
} from "lucide-react";
import { checkBackendHealth, getApiBase, getStoredApiBase, setStoredApiBase } from "@/lib/api";
import type {
  ClientAISettings,
  EmbeddingProviderId,
  LLMProviderId,
  PDFEnginePreference,
  RuntimeSettings,
} from "@/types/tailorcv";

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  aiSettings: ClientAISettings;
  onChange: (next: ClientAISettings) => void;
  runtimeSettings: RuntimeSettings | null;
  onApiBaseChanged?: () => void;
}

export function SettingsDrawer({
  open,
  onClose,
  aiSettings,
  onChange,
  runtimeSettings,
  onApiBaseChanged,
}: SettingsDrawerProps) {
  const [showKey, setShowKey] = useState(false);
  const [apiUrlDraft, setApiUrlDraft] = useState("");
  const [testingConn, setTestingConn] = useState(false);
  const [connStatus, setConnStatus] = useState<{ ok: boolean; msg: string } | null>(null);

  useEffect(() => {
    if (open) {
      setApiUrlDraft(getStoredApiBase() || getApiBase());
      setConnStatus(null);
    }
  }, [open]);

  if (!open) return null;

  const handleApplyApiUrl = async (urlToTest: string) => {
    const clean = urlToTest.trim().replace(/\/+$/, "");
    setStoredApiBase(clean);
    setApiUrlDraft(clean || getApiBase());
    setTestingConn(true);
    setConnStatus(null);
    try {
      const health = await checkBackendHealth(clean || undefined);
      setConnStatus({
        ok: true,
        msg: `Connected (${health.database}${health.supabase_auth_enabled ? " • Supabase Auth" : ""})`,
      });
      onApiBaseChanged?.();
    } catch (err) {
      setConnStatus({
        ok: false,
        msg: err instanceof Error ? err.message : "Could not reach backend API.",
      });
    } finally {
      setTestingConn(false);
    }
  };

  const providers = runtimeSettings?.providers ?? [
    {
      id: "gemini" as const,
      label: "Google Gemini (Free Tier)",
      default_model: "gemini-3.5-flash-lite",
      suggested_models: ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash"],
      configured_in_env: false,
      requires_api_key: true,
    },
    {
      id: "groq" as const,
      label: "Groq (Ultra-Fast Free Tier)",
      default_model: "openai/gpt-oss-120b",
      suggested_models: ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
      configured_in_env: false,
      requires_api_key: true,
    },
    {
      id: "openrouter" as const,
      label: "OpenRouter (Free Models)",
      default_model: "google/gemma-4-31b-it:free",
      suggested_models: [
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
      ],
      configured_in_env: false,
      requires_api_key: true,
    },
    {
      id: "ollama" as const,
      label: "Ollama (100% Local)",
      default_model: "llama3.2",
      suggested_models: ["llama3.2", "qwen2.5:7b", "mistral"],
      configured_in_env: true,
      requires_api_key: false,
      base_url: "http://localhost:11434",
    },
  ];

  const activeProviderMeta = providers.find((p) => p.id === aiSettings.provider);
  const currentModel =
    aiSettings.models[aiSettings.provider] || activeProviderMeta?.default_model || "";

  const selectProvider = (id: LLMProviderId) => {
    onChange({
      ...aiSettings,
      provider: id,
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-600" />
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                Engine & Provider Settings
              </h2>
              <p className="text-xs text-slate-500">
                100% free-tier pluggable LLM, embeddings, and PDF renderer
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="studio-scroll flex-1 space-y-6 overflow-y-auto p-5">
          {/* LLM Provider Selection */}
          <section>
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              LLM Provider
            </label>
            <div className="mt-2 grid grid-cols-1 gap-2">
              {providers.map((provider) => {
                const selected = aiSettings.provider === provider.id;
                const hasLocalKey = Boolean(aiSettings.apiKeys[provider.id]?.trim());
                const ready =
                  !provider.requires_api_key || provider.configured_in_env || hasLocalKey;

                return (
                  <button
                    key={provider.id}
                    type="button"
                    onClick={() => selectProvider(provider.id)}
                    className={`flex items-center justify-between rounded-xl border p-3 text-left transition ${
                      selected
                        ? "border-indigo-600 bg-indigo-50/50 ring-1 ring-indigo-600"
                        : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-slate-900">
                          {provider.label}
                        </span>
                        {selected && (
                          <span className="rounded bg-indigo-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                            Active
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                        {aiSettings.models[provider.id] || provider.default_model}
                      </p>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        ready
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {ready ? (
                        <>
                          <Check className="h-3 w-3" />
                          Ready
                        </>
                      ) : (
                        "Key needed"
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Model Selection */}
          <section className="space-y-2">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
              Model ID ({aiSettings.provider})
            </label>
            <input
              type="text"
              value={currentModel}
              onChange={(e) =>
                onChange({
                  ...aiSettings,
                  models: {
                    ...aiSettings.models,
                    [aiSettings.provider]: e.target.value,
                  },
                })
              }
              placeholder={activeProviderMeta?.default_model}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
            />
            {activeProviderMeta?.suggested_models && (
              <div className="flex flex-wrap gap-1.5">
                {activeProviderMeta.suggested_models.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() =>
                      onChange({
                        ...aiSettings,
                        models: {
                          ...aiSettings.models,
                          [aiSettings.provider]: m,
                        },
                      })
                    }
                    className={`rounded-md border px-2 py-0.5 font-mono text-[10px] transition ${
                      currentModel === m
                        ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                        : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* API Key or Ollama URL */}
          {aiSettings.provider === "ollama" ? (
            <section className="space-y-1.5">
              <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <Server className="h-3.5 w-3.5" />
                Ollama Base URL
              </label>
              <input
                type="url"
                value={aiSettings.ollamaBaseUrl}
                onChange={(e) =>
                  onChange({ ...aiSettings, ollamaBaseUrl: e.target.value })
                }
                placeholder="http://localhost:11434"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
              <p className="text-[11px] text-slate-500">
                Requires Ollama installed and running locally (<code className="font-mono">ollama serve</code>). For cloud free tier without local setup, select Gemini, Groq, or OpenRouter above.
              </p>
            </section>
          ) : (
            <section className="space-y-1.5">
              <label className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-500">
                <span className="flex items-center gap-1.5">
                  <KeyRound className="h-3.5 w-3.5" />
                  API Key Override (Optional)
                </span>
                {activeProviderMeta?.configured_in_env && (
                  <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium normal-case text-emerald-700">
                    Server .env key active
                  </span>
                )}
              </label>
              <div className="relative flex items-center gap-1.5">
                <div className="relative flex-1">
                  <input
                    type={showKey ? "text" : "password"}
                    value={aiSettings.apiKeys[aiSettings.provider] || ""}
                    onChange={(e) =>
                      onChange({
                        ...aiSettings,
                        apiKeys: {
                          ...aiSettings.apiKeys,
                          [aiSettings.provider]: e.target.value,
                        },
                      })
                    }
                    placeholder={
                      activeProviderMeta?.configured_in_env
                        ? "Using server .env key (enter to override)"
                        : `Paste your ${aiSettings.provider} API key`
                    }
                    className="w-full rounded-lg border border-slate-300 py-2 pl-3 pr-8 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowKey((v) => !v)}
                    aria-label={showKey ? "Hide API key" : "Show API key"}
                    className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
                  >
                    {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {aiSettings.apiKeys[aiSettings.provider] && (
                  <button
                    type="button"
                    onClick={() =>
                      onChange({
                        ...aiSettings,
                        apiKeys: {
                          ...aiSettings.apiKeys,
                          [aiSettings.provider]: "",
                        },
                      })
                    }
                    className="rounded-lg border border-slate-200 px-2.5 py-2 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
                  >
                    Clear
                  </button>
                )}
              </div>
              <p className="text-[11px] text-slate-500">
                Stored only in your browser localStorage and forwarded securely per request.
              </p>
            </section>
          )}

          {/* Embedding Engine */}
          <section className="space-y-2">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
              Semantic Embedding Engine
            </label>
            <div className="grid grid-cols-2 gap-2">
              {(
                [
                  {
                    id: "local",
                    title: "Local MiniLM",
                    desc: "all-MiniLM-L6-v2 (offline)",
                  },
                  {
                    id: "gemini",
                    title: "Gemini Embeddings",
                    desc: "text-embedding-004 (low RAM)",
                  },
                ] as { id: EmbeddingProviderId; title: string; desc: string }[]
              ).map((opt) => {
                const active = aiSettings.embeddingProvider === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() =>
                      onChange({ ...aiSettings, embeddingProvider: opt.id })
                    }
                    className={`rounded-lg border p-2.5 text-left transition ${
                      active
                        ? "border-indigo-600 bg-indigo-50/50"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="text-xs font-semibold text-slate-900">
                      {opt.title}
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-500">
                      {opt.desc}
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* PDF Renderer */}
          <section className="space-y-2">
            <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <FileText className="h-3.5 w-3.5" />
              PDF Export Engine
            </label>
            <select
              value={aiSettings.pdfEngine}
              onChange={(e) =>
                onChange({
                  ...aiSettings,
                  pdfEngine: e.target.value as PDFEnginePreference,
                })
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
            >
              <option value="auto">
                Auto (Typst if installed → WeasyPrint → Fallback)
              </option>
              <option value="typst" disabled={runtimeSettings ? !runtimeSettings.typst_available : false}>
                Typst CLI {runtimeSettings?.typst_available ? "(Available)" : "(Not installed)"}
              </option>
              <option value="weasyprint">WeasyPrint (HTML/CSS ATS Template)</option>
            </select>
          </section>

          {/* Backend API Endpoint (helpful for Android APK / Remote Hosts) */}
          <section className="space-y-2">
            <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <Globe className="h-3.5 w-3.5" />
              Backend API Endpoint
            </label>
            <div className="flex gap-1.5">
              <input
                type="url"
                value={apiUrlDraft}
                onChange={(e) => setApiUrlDraft(e.target.value)}
                placeholder="http://localhost:8000"
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                disabled={testingConn}
                onClick={() => void handleApplyApiUrl(apiUrlDraft)}
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {testingConn && <Loader2 className="h-3 w-3 animate-spin" />}
                <span>Test &amp; Save</span>
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => void handleApplyApiUrl("")}
                className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-slate-600 hover:bg-slate-100"
              >
                Default ({process.env.NEXT_PUBLIC_API_URL || "localhost:8000"})
              </button>
              <button
                type="button"
                onClick={() => void handleApplyApiUrl("http://10.0.2.2:8000")}
                className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-slate-600 hover:bg-slate-100"
              >
                Android Emulator (10.0.2.2:8000)
              </button>
            </div>
            {connStatus && (
              <p
                className={`text-[11px] font-medium ${
                  connStatus.ok ? "text-emerald-700" : "text-rose-700"
                }`}
              >
                {connStatus.msg}
              </p>
            )}
          </section>

          {/* Runtime Stack Status */}
          {runtimeSettings && (
            <section className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
              <div className="mb-2 flex items-center gap-1.5 font-semibold text-slate-700">
                <Database className="h-3.5 w-3.5 text-slate-500" />
                Backend Runtime Diagnostics
              </div>
              <dl className="space-y-1 text-[11px]">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Database</dt>
                  <dd className="font-mono font-medium text-slate-800">
                    {runtimeSettings.database_backend}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Auth Mode</dt>
                  <dd className="flex items-center gap-1 font-mono font-medium text-slate-800">
                    <Shield className="h-3 w-3 text-emerald-600" />
                    {runtimeSettings.supabase_auth_enabled ? "Supabase JWT" : "Local Mode"}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Typst CLI</dt>
                  <dd className="font-mono text-slate-800">
                    {runtimeSettings.typst_available ? "Detected" : "Not detected"}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">WeasyPrint</dt>
                  <dd className="font-mono text-slate-800">
                    {runtimeSettings.weasyprint_available ? "Available" : "Unavailable"}
                  </dd>
                </div>
              </dl>
            </section>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-5 py-3">
          {runtimeSettings && (
            <button
              type="button"
              onClick={() =>
                onChange({
                  ...aiSettings,
                  provider: runtimeSettings.default_provider,
                  embeddingProvider: runtimeSettings.default_embedding_provider,
                  pdfEngine: runtimeSettings.default_pdf_engine,
                  models: {
                    ...aiSettings.models,
                    ...(Object.fromEntries(
                      runtimeSettings.providers.map((p) => [p.id, p.default_model])
                    ) as ClientAISettings["models"]),
                  },
                })
              }
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Use Server Defaults
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="ml-auto rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
