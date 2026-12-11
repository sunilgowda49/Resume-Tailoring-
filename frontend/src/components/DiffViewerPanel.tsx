"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCheck,
  Edit3,
  Loader2,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { computeWordDiff } from "@/lib/diff";
import type { DiffCard } from "@/types/tailorcv";

interface DiffViewerPanelProps {
  diffCards: DiffCard[];
  onAcceptCard: (cardId: string) => void;
  onRejectCard: (cardId: string) => void;
  onResetCard: (cardId: string) => void;
  onSaveEditCard: (cardId: string, editedText: string) => void;
  onAcceptAll: () => void;
  onRejectAll: () => void;
  selectedSkillFilter: string | null;
  onClearSkillFilter: () => void;
  isRescoring: boolean;
  isTailoring: boolean;
}

type FilterTab = "all" | "pending" | "accepted" | "warnings";

function DiffCardRow({
  card,
  onAccept,
  onReject,
  onReset,
  onSaveEdit,
}: {
  card: DiffCard;
  onAccept: () => void;
  onReject: () => void;
  onReset: () => void;
  onSaveEdit: (text: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const effectiveTailored =
    card.edited_text && card.edited_text.trim().length > 0
      ? card.edited_text
      : card.tailored_text;
  const [draft, setDraft] = useState(effectiveTailored);

  const { originalTokens, tailoredTokens } = useMemo(
    () => computeWordDiff(card.original_text, effectiveTailored),
    [card.original_text, effectiveTailored]
  );

  const sectionLabel =
    card.section === "summary"
      ? "Summary"
      : card.section === "skills"
      ? "Skills"
      : card.section === "experience"
      ? "Experience"
      : "Project";

  const statusBorder =
    card.status === "accepted"
      ? "border-emerald-300 ring-1 ring-emerald-100"
      : card.status === "rejected"
      ? "border-slate-200 opacity-80"
      : "border-slate-200";

  return (
    <article
      className={`rounded-xl border bg-white p-3.5 shadow-sm transition ${statusBorder}`}
    >
      {/* Header Row */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                card.section === "skills"
                  ? "bg-indigo-100 text-indigo-800"
                  : "bg-slate-100 text-slate-700"
              }`}
            >
              {sectionLabel}
            </span>
            <h4 className="truncate text-xs font-semibold text-slate-900">
              {card.parent_title}
            </h4>
            {card.parent_subtitle && (
              <span className="text-[11px] text-slate-400">
                · {card.parent_subtitle}
              </span>
            )}
          </div>
        </div>

        {/* Anti-Hallucination Badge */}
        {card.audit_status === "verified" ? (
          <span
            title={card.audit_reason}
            className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700"
          >
            <ShieldCheck className="h-3 w-3" />
            Verified · Grounded in source
          </span>
        ) : (
          <span
            title={card.audit_reason}
            className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800"
          >
            <AlertTriangle className="h-3 w-3" />
            {card.section === "skills"
              ? "Added Skills · Verify before export"
              : "Warning · Check flagged terms"}
          </span>
        )}
      </div>

      {/* Warning flagged terms alert */}
      {card.audit_status === "warning" && card.flagged_terms.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50/70 px-2.5 py-1.5 text-[11px] text-amber-900">
          <span className="font-semibold">Flagged terms not in original:</span>
          {card.flagged_terms.map((term) => (
            <code
              key={term}
              className="rounded bg-amber-200/70 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-950"
            >
              {term}
            </code>
          ))}
        </div>
      )}

      {/* Diff / Inline Editor Body */}
      {editing ? (
        <div className="mt-2.5 space-y-2">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={card.section === "skills" ? 5 : 3}
            className="w-full rounded-lg border border-indigo-300 bg-white p-2.5 text-xs leading-relaxed text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setDraft(effectiveTailored);
                setEditing(false);
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                const cleaned = draft.trim();
                if (cleaned) {
                  onSaveEdit(cleaned);
                  setEditing(false);
                }
              }}
              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <Check className="h-3.5 w-3.5" />
              Save &amp; Re-Audit
            </button>
          </div>
        </div>
      ) : (
        <div className="mt-2.5 space-y-1.5">
          {/* Original (red-tinted) */}
          {card.original_text ? (
            <div className="whitespace-pre-line rounded-lg border border-rose-200/80 bg-rose-50/70 px-3 py-2 text-xs leading-relaxed text-slate-800">
              <span className="mr-1.5 inline-block rounded bg-rose-100 px-1 py-0.5 font-mono text-[9px] font-bold uppercase text-rose-700">
                Original
              </span>
              {originalTokens.map((tok, idx) =>
                tok.type === "removed" ? (
                  <span
                    key={idx}
                    className="rounded bg-rose-200/75 px-0.5 text-rose-950 line-through decoration-rose-500"
                  >
                    {tok.text}
                  </span>
                ) : (
                  <span key={idx}>{tok.text}</span>
                )
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] italic text-slate-500">
              {card.section === "skills"
                ? "No original skills section present — created from selected JD skills."
                : "No original summary present — generated strictly from existing profile skills & roles."}
            </div>
          )}

          {/* Tailored (green-tinted) */}
          <div className="whitespace-pre-line rounded-lg border border-emerald-200/90 bg-emerald-50/70 px-3 py-2 text-xs leading-relaxed text-slate-900">
            <span className="mr-1.5 inline-block rounded bg-emerald-100 px-1 py-0.5 font-mono text-[9px] font-bold uppercase text-emerald-800">
              {card.edited_text ? "Edited" : "Tailored"}
            </span>
            {tailoredTokens.map((tok, idx) =>
              tok.type === "added" ? (
                <span
                  key={idx}
                  className="rounded bg-emerald-200/75 px-0.5 font-medium text-emerald-950"
                >
                  {tok.text}
                </span>
              ) : (
                <span key={idx}>{tok.text}</span>
              )
            )}
          </div>
        </div>
      )}

      {/* Footer Controls */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1">
          {card.matched_jd_keywords.slice(0, 4).map((kw) => (
            <span
              key={kw}
              className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] text-indigo-700"
            >
              +{kw}
            </span>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setDraft(effectiveTailored);
              setEditing(true);
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:bg-slate-50"
          >
            <Edit3 className="h-3 w-3" />
            Edit
          </button>

          {card.status !== "pending" && (
            <button
              type="button"
              onClick={onReset}
              title="Reset card to pending"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-500 hover:bg-slate-50"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
          )}

          <button
            type="button"
            onClick={onReject}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
              card.status === "rejected"
                ? "border-rose-600 bg-rose-600 text-white"
                : "border-slate-200 bg-white text-slate-700 hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700"
            }`}
          >
            <X className="h-3 w-3" />
            Reject
          </button>

          <button
            type="button"
            onClick={onAccept}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
              card.status === "accepted"
                ? "border-emerald-600 bg-emerald-600 text-white shadow-sm"
                : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-600 hover:text-white"
            }`}
          >
            <Check className="h-3 w-3" />
            {card.status === "accepted" ? "Accepted" : "Accept"}
          </button>
        </div>
      </div>
    </article>
  );
}

export function DiffViewerPanel({
  diffCards,
  onAcceptCard,
  onRejectCard,
  onResetCard,
  onSaveEditCard,
  onAcceptAll,
  onRejectAll,
  selectedSkillFilter,
  onClearSkillFilter,
  isRescoring,
  isTailoring,
}: DiffViewerPanelProps) {
  const [filter, setFilter] = useState<FilterTab>("all");

  const counts = useMemo(() => {
    const pending = diffCards.filter((c) => c.status === "pending").length;
    const accepted = diffCards.filter((c) => c.status === "accepted").length;
    const warnings = diffCards.filter((c) => c.audit_status === "warning").length;
    return { total: diffCards.length, pending, accepted, warnings };
  }, [diffCards]);

  const visibleCards = useMemo(() => {
    return diffCards.filter((card) => {
      if (filter === "pending" && card.status !== "pending") return false;
      if (filter === "accepted" && card.status !== "accepted") return false;
      if (filter === "warnings" && card.audit_status !== "warning") return false;
      if (selectedSkillFilter) {
        const needle = selectedSkillFilter.toLowerCase();
        const hay = `${card.original_text} ${card.tailored_text} ${card.edited_text || ""} ${card.matched_jd_keywords.join(" ")}`.toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      return true;
    });
  }, [diffCards, filter, selectedSkillFilter]);

  if (diffCards.length === 0) {
    return (
      <section className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white/70 p-8 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
          <Sparkles className="h-6 w-6" />
        </div>
        <h3 className="mt-4 text-sm font-bold text-slate-900">
          AI Diff Viewer &amp; Anti-Hallucination Guardrails
        </h3>
        <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-500">
          Upload your PDF/DOCX resume and paste a target Job Description on the left, then click{" "}
          <strong className="text-slate-700">Analyze &amp; Tailor</strong>. Every rewritten bullet will appear here with word-level red/green diffs and programmatic source-grounding verification.
        </p>
      </section>
    );
  }

  return (
    <section className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-slate-50/50 shadow-sm">
      {/* Toolbar Header */}
      <div className="border-b border-slate-200 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              Diff Review ({counts.accepted}/{counts.total} Accepted)
            </h2>
            {isRescoring && (
              <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-medium text-indigo-700">
                <Loader2 className="h-3 w-3 animate-spin" />
                Rescoring...
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onRejectAll}
              disabled={isTailoring}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Revert All
            </button>
            <button
              type="button"
              onClick={onAcceptAll}
              disabled={isTailoring}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Accept All
            </button>
          </div>
        </div>

        {/* Filter Pills */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: "all", label: `All (${counts.total})` },
                { id: "pending", label: `Pending (${counts.pending})` },
                { id: "accepted", label: `Accepted (${counts.accepted})` },
                { id: "warnings", label: `Warnings (${counts.warnings})` },
              ] as { id: FilterTab; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                  filter === tab.id
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {selectedSkillFilter && (
            <button
              type="button"
              onClick={onClearSkillFilter}
              className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100"
            >
              <span>Skill: {selectedSkillFilter}</span>
              <X className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>

      {/* Cards Scroll List */}
      <div className="studio-scroll flex-1 space-y-3 overflow-y-auto p-3.5">
        {visibleCards.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-xs text-slate-500">
            No diff cards match the current filter.
          </div>
        ) : (
          visibleCards.map((card) => (
            <DiffCardRow
              key={card.id}
              card={card}
              onAccept={() => onAcceptCard(card.id)}
              onReject={() => onRejectCard(card.id)}
              onReset={() => onResetCard(card.id)}
              onSaveEdit={(text) => onSaveEditCard(card.id, text)}
            />
          ))
        )}
      </div>
    </section>
  );
}
