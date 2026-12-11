"use client";

import React, { useRef, useState } from "react";
import {
  CheckCircle2,
  Circle,
  FileUp,
  Layers,
  Loader2,
  Sparkles,
  UploadCloud,
  AlertTriangle,
} from "lucide-react";
import type {
  ATSScoreBreakdown,
  LLMProviderId,
  MasterProfile,
  PipelineStep,
  ResumeSchema,
} from "@/types/tailorcv";
import { ScoreGauge } from "@/components/ScoreGauge";

interface JDInputAndScorePanelProps {
  resume: ResumeSchema | null;
  resumeSourceLabel: string | null;
  extractionEngine: string | null;
  profiles: MasterProfile[];
  activeProfileId: string | null;
  onSelectProfile: (profile: MasterProfile) => void;
  onUploadFile: (file: File) => Promise<void>;
  isUploading: boolean;
  uploadError: string | null;
  jobDescription: string;
  onJobDescriptionChange: (value: string) => void;
  companyOverride: string;
  onCompanyOverrideChange: (value: string) => void;
  roleOverride: string;
  onRoleOverrideChange: (value: string) => void;
  onAnalyzeAndTailor: () => void;
  isTailoring: boolean;
  pipelineSteps: PipelineStep[];
  tailorError: string | null;
  currentScore: ATSScoreBreakdown | null;
  beforeScore: ATSScoreBreakdown | null;
  afterScore: ATSScoreBreakdown | null;
  selectedSkillFilter: string | null;
  onToggleSkillFilter: (skill: string) => void;
  onAddMissingSkills: (skills: string[]) => void;
  isUpdatingSkills: boolean;
  activeProvider: LLMProviderId;
  onQuickSwitchProvider: (provider: LLMProviderId) => void;
  onOpenSettings: () => void;
}

export function JDInputAndScorePanel({
  resume,
  resumeSourceLabel,
  extractionEngine,
  profiles,
  activeProfileId,
  onSelectProfile,
  onUploadFile,
  isUploading,
  uploadError,
  jobDescription,
  onJobDescriptionChange,
  companyOverride,
  onCompanyOverrideChange,
  roleOverride,
  onRoleOverrideChange,
  onAnalyzeAndTailor,
  isTailoring,
  pipelineSteps,
  tailorError,
  currentScore,
  beforeScore,
  afterScore,
  selectedSkillFilter,
  onToggleSkillFilter,
  onAddMissingSkills,
  isUpdatingSkills,
  activeProvider,
  onQuickSwitchProvider,
  onOpenSettings,
}: JDInputAndScorePanelProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    await onUploadFile(file);
  };

  const canRun = Boolean(resume) && jobDescription.trim().length >= 30 && !isTailoring && !isUploading;

  return (
    <aside className="studio-scroll flex h-full flex-col gap-4 overflow-y-auto pr-0.5">
      {/* Resume Uploader Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            1. Source Resume
          </h2>
          {extractionEngine && (
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-medium text-slate-600">
              {extractionEngine}
            </span>
          )}
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              fileInputRef.current?.click();
            }
          }}
          className={`mt-2.5 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-5 text-center transition ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70"
              : resume
              ? "border-emerald-300 bg-emerald-50/30 hover:border-emerald-400"
              : "border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            className="hidden"
            onChange={(e) => {
              void handleFiles(e.target.files);
              e.target.value = "";
            }}
          />

          {isUploading ? (
            <>
              <Loader2 className="h-6 w-6 animate-spin text-indigo-600" />
              <p className="mt-2 text-xs font-semibold text-slate-800">
                Extracting & parsing resume...
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Running PyMuPDF / pdfplumber / python-docx
              </p>
            </>
          ) : resume ? (
            <>
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                <FileUp className="h-4 w-4" />
              </div>
              <p className="mt-2 text-xs font-semibold text-slate-900">
                {resume.contact.full_name || resumeSourceLabel || "Parsed Resume Ready"}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                {resume.experience.length} roles · {resume.projects.length} projects ·{" "}
                {resume.skills.reduce((acc, s) => acc + s.items.length, 0)} skills
              </p>
              <span className="mt-1.5 text-[11px] font-medium text-indigo-600 hover:underline">
                Drop or click to upload a new PDF/DOCX
              </span>
            </>
          ) : (
            <>
              <UploadCloud className="h-6 w-6 text-slate-400" />
              <p className="mt-2 text-xs font-semibold text-slate-800">
                Drop your resume PDF or DOCX
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Real text extraction + Master Profile storage
              </p>
            </>
          )}
        </div>

        {profiles.length > 0 && (
          <div className="mt-3">
            <label className="mb-1 flex items-center gap-1 text-[11px] font-medium text-slate-600">
              <Layers className="h-3 w-3" />
              Saved Master Profiles
            </label>
            <select
              value={activeProfileId || ""}
              onChange={(e) => {
                const match = profiles.find((p) => p.id === e.target.value);
                if (match) onSelectProfile(match);
              }}
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            >
              <option value="" disabled>
                Select saved profile...
              </option>
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          </div>
        )}

        {uploadError && (
          <div className="mt-2.5 space-y-2 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{uploadError}</span>
            </div>
            <div className="flex flex-wrap gap-1.5 pl-5">
              {activeProvider !== "groq" && (
                <button
                  type="button"
                  onClick={() => onQuickSwitchProvider("groq")}
                  className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-rose-800 hover:bg-rose-100"
                >
                  Switch to Groq (Fast)
                </button>
              )}
              {activeProvider !== "gemini" && (
                <button
                  type="button"
                  onClick={() => onQuickSwitchProvider("gemini")}
                  className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-rose-800 hover:bg-rose-100"
                >
                  Switch to Gemini
                </button>
              )}
              <button
                type="button"
                onClick={onOpenSettings}
                className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
              >
                Settings
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Job Description Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            2. Target Job Description
          </h2>
          <span className="font-mono text-[10px] text-slate-400">
            {jobDescription.trim().length} chars
          </span>
        </div>

        <div className="mt-2.5 grid grid-cols-2 gap-2">
          <input
            type="text"
            value={roleOverride}
            onChange={(e) => onRoleOverrideChange(e.target.value)}
            placeholder="Role (auto-detected)"
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
          <input
            type="text"
            value={companyOverride}
            onChange={(e) => onCompanyOverrideChange(e.target.value)}
            placeholder="Company (auto-detected)"
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <textarea
          value={jobDescription}
          onChange={(e) => onJobDescriptionChange(e.target.value)}
          rows={7}
          placeholder="Paste the full target Job Description here (requirements, responsibilities, tech stack)..."
          className="studio-scroll mt-2.5 w-full resize-y rounded-lg border border-slate-200 p-2.5 text-xs leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
        />

        <button
          type="button"
          onClick={onAnalyzeAndTailor}
          disabled={!canRun}
          className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {isTailoring ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Running Multi-Agent Pipeline...
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              Analyze &amp; Tailor
            </>
          )}
        </button>

        {!resume && (
          <p className="mt-1.5 text-center text-[11px] text-slate-400">
            Upload a resume or choose a Master Profile first
          </p>
        )}

        {tailorError && (
          <div className="mt-2.5 space-y-2 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{tailorError}</span>
            </div>
            <div className="flex flex-wrap gap-1.5 pl-5">
              {activeProvider !== "groq" && (
                <button
                  type="button"
                  onClick={() => onQuickSwitchProvider("groq")}
                  className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-rose-800 hover:bg-rose-100"
                >
                  Switch to Groq (Fast)
                </button>
              )}
              {activeProvider !== "gemini" && (
                <button
                  type="button"
                  onClick={() => onQuickSwitchProvider("gemini")}
                  className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-rose-800 hover:bg-rose-100"
                >
                  Switch to Gemini
                </button>
              )}
              <button
                type="button"
                onClick={onOpenSettings}
                className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
              >
                Settings
              </button>
            </div>
          </div>
        )}

        {/* Step-by-step Pipeline Progress Indicator */}
        {pipelineSteps.length > 0 && (
          <div className="mt-3.5 space-y-1.5 rounded-lg border border-slate-200 bg-slate-50/80 p-3">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Pipeline Progress
            </p>
            {pipelineSteps.map((step) => (
              <div key={step.id} className="flex items-start gap-2 text-xs">
                {step.status === "done" ? (
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                ) : step.status === "in_progress" ? (
                  <Loader2 className="mt-0.5 h-3.5 w-3.5 shrink-0 animate-spin text-indigo-600" />
                ) : step.status === "error" ? (
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
                ) : (
                  <Circle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-300" />
                )}
                <div className="min-w-0 flex-1">
                  <div
                    className={`font-medium ${
                      step.status === "in_progress"
                        ? "text-indigo-700"
                        : step.status === "done"
                        ? "text-slate-800"
                        : "text-slate-500"
                    }`}
                  >
                    {step.title}
                  </div>
                  {step.detail && (
                    <div className="truncate text-[10px] text-slate-500">
                      {step.detail}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ATS Match Score Gauge */}
      {currentScore && (
        <ScoreGauge
          currentScore={currentScore}
          beforeScore={beforeScore}
          afterScore={afterScore}
          selectedSkillFilter={selectedSkillFilter}
          onToggleSkillFilter={onToggleSkillFilter}
          onAddMissingSkills={onAddMissingSkills}
          isUpdatingSkills={isUpdatingSkills}
        />
      )}
    </aside>
  );
}
