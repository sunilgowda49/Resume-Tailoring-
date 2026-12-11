"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Plus,
  Sparkles,
} from "lucide-react";
import type { ATSScoreBreakdown } from "@/types/tailorcv";

interface ScoreGaugeProps {
  currentScore: ATSScoreBreakdown;
  beforeScore: ATSScoreBreakdown | null;
  afterScore: ATSScoreBreakdown | null;
  selectedSkillFilter: string | null;
  onToggleSkillFilter: (skill: string) => void;
  onAddMissingSkills?: (skills: string[]) => void;
  isUpdatingSkills?: boolean;
}

export function ScoreGauge({
  currentScore,
  beforeScore,
  afterScore,
  selectedSkillFilter,
  onToggleSkillFilter,
  onAddMissingSkills,
  isUpdatingSkills = false,
}: ScoreGaugeProps) {
  const [selectedMissing, setSelectedMissing] = useState<string[]>([]);

  useEffect(() => {
    const missingSet = new Set(currentScore.missing_skills.map((s) => s.toLowerCase()));
    setSelectedMissing((prev) => prev.filter((s) => missingSet.has(s.toLowerCase())));
  }, [currentScore.missing_skills]);

  const toggleMissingSelect = (skill: string) => {
    setSelectedMissing((prev) => {
      const exists = prev.some((s) => s.toLowerCase() === skill.toLowerCase());
      if (exists) {
        return prev.filter((s) => s.toLowerCase() !== skill.toLowerCase());
      }
      return [...prev, skill];
    });
  };
  const score = Math.max(0, Math.min(100, currentScore.overall_score));
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (score / 100) * circumference;

  const ringColor =
    score >= 80 ? "#059669" : score >= 60 ? "#4f46e5" : "#d97706";
  const badgeColor =
    score >= 80
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : score >= 60
      ? "bg-indigo-50 text-indigo-700 border-indigo-200"
      : "bg-amber-50 text-amber-700 border-amber-200";

  const delta =
    beforeScore !== null
      ? Math.round((score - beforeScore.overall_score) * 10) / 10
      : 0;

  const activeSkillItem = selectedSkillFilter
    ? currentScore.skill_details.find(
        (s) => s.skill.toLowerCase() === selectedSkillFilter.toLowerCase()
      )
    : null;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            ATS Match Score
          </h3>
          <p className="mt-0.5 text-[11px] text-slate-500">
            50% Keyword · 50% Semantic ({currentScore.embedding_provider})
          </p>
        </div>

        {beforeScore && (
          <div className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[11px] font-semibold tabular-nums ${badgeColor}`}>
            <span>{Math.round(beforeScore.overall_score)}%</span>
            <span>→</span>
            <span>{Math.round(score)}%</span>
            {delta > 0 && (
              <span className="ml-0.5 inline-flex items-center text-emerald-700">
                <ArrowUpRight className="h-3 w-3" />+{delta}%
              </span>
            )}
          </div>
        )}
      </div>

      {/* Gauge + Breakdown Bars */}
      <div className="mt-3 flex items-center gap-4">
        <div className="relative flex h-28 w-28 shrink-0 items-center justify-center">
          <svg className="h-28 w-28 -rotate-90" viewBox="0 0 108 108">
            <circle
              cx="54"
              cy="54"
              r={radius}
              fill="none"
              stroke="#e2e8f0"
              strokeWidth="9"
            />
            <circle
              cx="54"
              cy="54"
              r={radius}
              fill="none"
              stroke={ringColor}
              strokeWidth="9"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              className="transition-all duration-700 ease-out"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="font-mono text-2xl font-bold tabular-nums text-slate-900">
              {Math.round(score)}%
            </span>
            <span className="text-[10px] font-medium text-slate-500">
              {currentScore.keyword_coverage_count}/{currentScore.total_jd_skills} skills
            </span>
          </div>
        </div>

        <div className="min-w-0 flex-1 space-y-2.5">
          <div>
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">Keyword Match</span>
              <span className="font-mono font-semibold tabular-nums text-slate-900">
                {currentScore.keyword_score}%
              </span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all duration-500"
                style={{ width: `${currentScore.keyword_score}%` }}
              />
            </div>
          </div>

          <div>
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">Semantic Fit</span>
              <span className="font-mono font-semibold tabular-nums text-slate-900">
                {currentScore.semantic_score}%
              </span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-500"
                style={{ width: `${currentScore.semantic_score}%` }}
              />
            </div>
          </div>

          {afterScore && afterScore.overall_score > score && (
            <div className="flex items-center gap-1 rounded-md bg-indigo-50/70 px-2 py-1 text-[11px] text-indigo-700">
              <Sparkles className="h-3 w-3 shrink-0" />
              <span>
                Potential with all edits:{" "}
                <strong className="font-mono tabular-nums">
                  {Math.round(afterScore.overall_score)}%
                </strong>
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Selected skill chip detail */}
      {activeSkillItem && (
        <div className="mt-3 flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px]">
          <div className="text-slate-700">
            <span className="font-semibold">{activeSkillItem.skill}</span>{" "}
            <span className="text-slate-500">
              ({activeSkillItem.category === "must_have" ? "Must-have" : "Nice-to-have"})
            </span>
            {activeSkillItem.matched ? (
              <span className="ml-1 text-emerald-700">
                · Found in {activeSkillItem.matched_in.join(", ")}
              </span>
            ) : (
              <span className="ml-1 text-amber-700">
                · Not found in resume (anti-hallucination guardrail prevents inventing it)
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={() => onToggleSkillFilter(activeSkillItem.skill)}
            className="ml-2 shrink-0 text-xs font-medium text-indigo-600 hover:underline"
          >
            Clear
          </button>
        </div>
      )}

      {/* Clickable Matched vs Missing Skill Chips */}
      <div className="mt-3.5 space-y-2.5">
        {currentScore.matched_skills.length > 0 && (
          <div>
            <div className="mb-1.5 flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Matched Skills ({currentScore.matched_skills.length})</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {currentScore.matched_skills.map((skill) => {
                const isSelected =
                  selectedSkillFilter?.toLowerCase() === skill.toLowerCase();
                return (
                  <button
                    key={skill}
                    type="button"
                    onClick={() => onToggleSkillFilter(skill)}
                    className={`rounded-md border px-2 py-0.5 text-[11px] font-medium transition ${
                      isSelected
                        ? "border-emerald-600 bg-emerald-600 text-white shadow-sm"
                        : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                    }`}
                  >
                    {skill}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {currentScore.missing_skills.length > 0 && (
          <div>
            <div className="mb-1.5 flex flex-wrap items-center justify-between gap-1.5">
              <div className="flex items-center gap-1 text-[11px] font-semibold text-amber-700">
                <AlertCircle className="h-3.5 w-3.5" />
                <span>Missing JD Skills ({currentScore.missing_skills.length})</span>
              </div>

              {onAddMissingSkills && (
                <div className="flex items-center gap-1.5">
                  {selectedMissing.length > 0 && (
                    <button
                      type="button"
                      disabled={isUpdatingSkills}
                      onClick={() => {
                        onAddMissingSkills(selectedMissing);
                        setSelectedMissing([]);
                      }}
                      className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2 py-0.5 text-[10px] font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
                    >
                      <Plus className="h-3 w-3" />
                      Add Selected ({selectedMissing.length})
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={isUpdatingSkills}
                    onClick={() => {
                      onAddMissingSkills(currentScore.missing_skills);
                      setSelectedMissing([]);
                    }}
                    className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 transition hover:bg-amber-100 disabled:opacity-50"
                  >
                    <Plus className="h-3 w-3" />
                    Add All ({currentScore.missing_skills.length})
                  </button>
                </div>
              )}
            </div>

            {onAddMissingSkills && (
              <p className="mb-1.5 text-[10px] text-slate-500">
                Click a pill to select multiple, or click <span className="font-semibold text-amber-800">+</span> to add directly into Technical Skills.
              </p>
            )}

            <div className="flex flex-wrap gap-1.5">
              {currentScore.missing_skills.map((skill) => {
                const isPicked = selectedMissing.some(
                  (s) => s.toLowerCase() === skill.toLowerCase()
                );
                return (
                  <div
                    key={skill}
                    className={`inline-flex items-center overflow-hidden rounded-md border text-[11px] font-medium transition ${
                      isPicked
                        ? "border-indigo-500 bg-indigo-50 text-indigo-800 ring-1 ring-indigo-300"
                        : "border-amber-200 bg-amber-50 text-amber-900 hover:border-amber-300"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() =>
                        onAddMissingSkills
                          ? toggleMissingSelect(skill)
                          : onToggleSkillFilter(skill)
                      }
                      title={
                        onAddMissingSkills
                          ? `Select ${skill} for batch add`
                          : skill
                      }
                      className="inline-flex items-center gap-1 px-2 py-0.5 text-left transition hover:bg-amber-100/60"
                    >
                      {isPicked && <Check className="h-3 w-3 text-indigo-600" />}
                      <span>{skill}</span>
                    </button>

                    {onAddMissingSkills && (
                      <button
                        type="button"
                        disabled={isUpdatingSkills}
                        onClick={() => onAddMissingSkills([skill])}
                        title={`Add ${skill} to Technical Skills`}
                        aria-label={`Add ${skill} to Technical Skills`}
                        className="border-l border-amber-200/80 bg-amber-100/70 px-1.5 py-0.5 text-amber-900 transition hover:bg-indigo-600 hover:text-white disabled:opacity-50"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
