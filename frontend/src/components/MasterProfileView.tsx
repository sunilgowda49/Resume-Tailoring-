"use client";

import React, { useRef, useState } from "react";
import {
  CheckCircle2,
  FolderPlus,
  Loader2,
  Plus,
  Save,
  Sparkles,
  Trash2,
  UploadCloud,
  AlertTriangle,
} from "lucide-react";
import type { MasterProfile, ResumeSchema } from "@/types/tailorcv";

interface MasterProfileViewProps {
  profiles: MasterProfile[];
  activeProfileId: string | null;
  onSelectProfile: (profile: MasterProfile) => void;
  onUploadFile: (file: File) => Promise<void>;
  onSaveProfile: (profileId: string, title: string, resume: ResumeSchema) => Promise<void>;
  onDeleteProfile: (profileId: string) => Promise<void>;
  onLoadIntoStudio: (profile: MasterProfile) => void;
  isUploading: boolean;
}

export function MasterProfileView({
  profiles,
  activeProfileId,
  onSelectProfile,
  onUploadFile,
  onSaveProfile,
  onDeleteProfile,
  onLoadIntoStudio,
  isUploading,
}: MasterProfileViewProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const selectedProfile =
    profiles.find((p) => p.id === activeProfileId) || profiles[0] || null;

  const [draftTitle, setDraftTitle] = useState<string>(selectedProfile?.title || "");
  const [draftResume, setDraftResume] = useState<ResumeSchema | null>(
    selectedProfile ? structuredClone(selectedProfile.parsed_json) : null
  );
  const [editingId, setEditingId] = useState<string | null>(selectedProfile?.id || null);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Sync draft when switching selected profile
  if (selectedProfile && selectedProfile.id !== editingId) {
    setEditingId(selectedProfile.id);
    setDraftTitle(selectedProfile.title);
    setDraftResume(structuredClone(selectedProfile.parsed_json));
    setStatusMsg(null);
    setErrorMsg(null);
  }

  const handleSave = async () => {
    if (!selectedProfile || !draftResume) return;
    setSaving(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await onSaveProfile(selectedProfile.id, draftTitle.trim() || selectedProfile.title, draftResume);
      setStatusMsg("Master Profile saved to database.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 lg:p-6">
      {/* Header + Upload */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Master Profile Vault</h1>
          <p className="mt-0.5 text-xs text-slate-500">
            Maintain your complete verified work history, projects, skills, and education. TailorCV selects the strongest 1-page subset per role without inventing claims.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void onUploadFile(f);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploading}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {isUploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <UploadCloud className="h-4 w-4" />
            )}
            <span>{isUploading ? "Parsing Resume..." : "Upload New PDF / DOCX"}</span>
          </button>
        </div>
      </div>

      {profiles.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <FolderPlus className="h-10 w-10 text-slate-300" />
          <h2 className="mt-3 text-sm font-bold text-slate-900">No Master Profiles Saved Yet</h2>
          <p className="mt-1 max-w-md text-xs text-slate-500">
            Upload your real PDF or DOCX resume to parse and store it as your persistent Master Profile.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Sidebar list of profiles */}
          <div className="space-y-2.5 lg:col-span-4">
            {profiles.map((p) => {
              const active = selectedProfile?.id === p.id;
              return (
                <div
                  key={p.id}
                  onClick={() => onSelectProfile(p)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") onSelectProfile(p);
                  }}
                  className={`cursor-pointer rounded-xl border p-3.5 transition ${
                    active
                      ? "border-indigo-600 bg-indigo-50/40 ring-1 ring-indigo-600"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-1.5">
                        <h3 className="text-xs font-bold text-slate-900">{p.title}</h3>
                        {p.is_default && (
                          <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                            Default
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {p.source_filename || "Uploaded resume"} ·{" "}
                        {p.parsed_json.experience.length} roles ·{" "}
                        {p.parsed_json.projects.length} projects
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void onDeleteProfile(p.id);
                      }}
                      title="Delete profile"
                      className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between text-[10px] text-slate-400">
                    <span>Updated {new Date(p.updated_at).toLocaleDateString()}</span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onLoadIntoStudio(p);
                      }}
                      className="inline-flex items-center gap-1 font-semibold text-indigo-600 hover:underline"
                    >
                      <Sparkles className="h-3 w-3" />
                      Use in Studio
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Structured Editor */}
          {selectedProfile && draftResume && (
            <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
                <div className="flex-1">
                  <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                    Profile Title
                  </label>
                  <input
                    type="text"
                    value={draftTitle}
                    onChange={(e) => setDraftTitle(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-900 focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleSave()}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {saving ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Save className="h-3.5 w-3.5" />
                  )}
                  <span>Save Changes</span>
                </button>
              </div>

              {statusMsg && (
                <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>{statusMsg}</span>
                </div>
              )}
              {errorMsg && (
                <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                  <AlertTriangle className="h-4 w-4" />
                  <span>{errorMsg}</span>
                </div>
              )}

              {/* Contact Info */}
              <section className="space-y-2.5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                  Contact Information
                </h3>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {(
                    [
                      ["full_name", "Full Name"],
                      ["email", "Email"],
                      ["phone", "Phone"],
                      ["location", "Location"],
                      ["linkedin", "LinkedIn"],
                      ["github", "GitHub"],
                      ["portfolio", "Portfolio"],
                    ] as const
                  ).map(([field, label]) => (
                    <div key={field}>
                      <label className="text-[11px] font-medium text-slate-500">
                        {label}
                      </label>
                      <input
                        type="text"
                        value={draftResume.contact[field]}
                        onChange={(e) =>
                          setDraftResume({
                            ...draftResume,
                            contact: { ...draftResume.contact, [field]: e.target.value },
                          })
                        }
                        className="mt-0.5 w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
                      />
                    </div>
                  ))}
                </div>
              </section>

              {/* Summary */}
              <section className="space-y-1.5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                  Summary
                </h3>
                <textarea
                  rows={3}
                  value={draftResume.summary}
                  onChange={(e) =>
                    setDraftResume({ ...draftResume, summary: e.target.value })
                  }
                  className="w-full rounded-lg border border-slate-200 p-2.5 text-xs leading-relaxed text-slate-900 focus:border-indigo-500 focus:outline-none"
                />
              </section>

              {/* Skills */}
              <section className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Skills
                  </h3>
                  <button
                    type="button"
                    onClick={() =>
                      setDraftResume({
                        ...draftResume,
                        skills: [
                          ...draftResume.skills,
                          { category: "Additional Skills", items: [] },
                        ],
                      })
                    }
                    className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Category
                  </button>
                </div>
                {draftResume.skills.map((cat, idx) => (
                  <div
                    key={idx}
                    className="grid grid-cols-1 gap-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3 sm:grid-cols-3"
                  >
                    <input
                      type="text"
                      value={cat.category}
                      onChange={(e) => {
                        const next = [...draftResume.skills];
                        next[idx] = { ...cat, category: e.target.value };
                        setDraftResume({ ...draftResume, skills: next });
                      }}
                      placeholder="Category"
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-900"
                    />
                    <input
                      type="text"
                      value={cat.items.join(", ")}
                      onChange={(e) => {
                        const next = [...draftResume.skills];
                        next[idx] = {
                          ...cat,
                          items: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        };
                        setDraftResume({ ...draftResume, skills: next });
                      }}
                      placeholder="Comma-separated skills"
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 sm:col-span-2"
                    />
                  </div>
                ))}
              </section>

              {/* Experience */}
              <section className="space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                  Experience ({draftResume.experience.length})
                </h3>
                {draftResume.experience.map((exp, idx) => (
                  <div
                    key={exp.id}
                    className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/60 p-3.5"
                  >
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <input
                        type="text"
                        value={exp.role}
                        onChange={(e) => {
                          const next = [...draftResume.experience];
                          next[idx] = { ...exp, role: e.target.value };
                          setDraftResume({ ...draftResume, experience: next });
                        }}
                        placeholder="Role"
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold"
                      />
                      <input
                        type="text"
                        value={exp.company}
                        onChange={(e) => {
                          const next = [...draftResume.experience];
                          next[idx] = { ...exp, company: e.target.value };
                          setDraftResume({ ...draftResume, experience: next });
                        }}
                        placeholder="Company"
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                      />
                      <input
                        type="text"
                        value={exp.start_date}
                        onChange={(e) => {
                          const next = [...draftResume.experience];
                          next[idx] = { ...exp, start_date: e.target.value };
                          setDraftResume({ ...draftResume, experience: next });
                        }}
                        placeholder="Start"
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                      />
                      <input
                        type="text"
                        value={exp.end_date}
                        onChange={(e) => {
                          const next = [...draftResume.experience];
                          next[idx] = { ...exp, end_date: e.target.value };
                          setDraftResume({ ...draftResume, experience: next });
                        }}
                        placeholder="End"
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                      />
                    </div>
                    <textarea
                      rows={Math.max(2, exp.bullets.length)}
                      value={exp.bullets.join("\n")}
                      onChange={(e) => {
                        const next = [...draftResume.experience];
                        next[idx] = {
                          ...exp,
                          bullets: e.target.value
                            .split("\n")
                            .map((b) => b.trim())
                            .filter(Boolean),
                        };
                        setDraftResume({ ...draftResume, experience: next });
                      }}
                      placeholder="One bullet per line"
                      className="w-full rounded-lg border border-slate-200 bg-white p-2 text-xs leading-relaxed"
                    />
                  </div>
                ))}
              </section>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
