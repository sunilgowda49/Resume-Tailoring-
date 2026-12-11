"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, AlertTriangle, LogIn, ShieldCheck, X } from "lucide-react";
import { ApiError } from "@/lib/api";
import { TopNav } from "@/components/TopNav";
import { JDInputAndScorePanel } from "@/components/JDInputAndScorePanel";
import { DiffViewerPanel } from "@/components/DiffViewerPanel";
import { LiveResumePreview } from "@/components/LiveResumePreview";
import { MasterProfileView } from "@/components/MasterProfileView";
import { HistoryView } from "@/components/HistoryView";
import { SettingsDrawer } from "@/components/SettingsDrawer";
import { AuthModal } from "@/components/AuthModal";
import {
  deleteProfile,
  deleteVersion,
  exportResumeFile,
  fetchRuntimeSettings,
  getVersion,
  listProfiles,
  listVersions,
  rescoreTailoredEdits,
  saveVersion,
  streamTailorResume,
  updateProfile,
  uploadAndParseResume,
} from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import {
  formatSkillsText,
  mergeSkillsIntoCategories,
  parseSkillsText,
} from "@/lib/skills";
import type {
  ATSScoreBreakdown,
  ActiveTab,
  ClientAISettings,
  DiffCard,
  JDAnalysis,
  LayoutBudget,
  MasterProfile,
  PipelineStep,
  ResumeSchema,
  RuntimeSettings,
  TailoredVersionSummary,
} from "@/types/tailorcv";

const STORAGE_KEY = "tailorcv_ai_settings_v1";

const DEFAULT_AI_SETTINGS: ClientAISettings = {
  provider: "gemini",
  models: {
    gemini: "gemini-3.5-flash-lite",
    groq: "openai/gpt-oss-120b",
    openrouter: "google/gemma-4-31b-it:free",
    ollama: "llama3.2",
  },
  apiKeys: {},
  ollamaBaseUrl: "http://localhost:11434",
  embeddingProvider: "local",
  pdfEngine: "auto",
};

const INITIAL_PIPELINE_STEPS: PipelineStep[] = [
  { id: "jd_extract", title: "Extracting JD requirements & skills", status: "pending" },
  { id: "baseline_score", title: "Computing baseline ATS match score", status: "pending" },
  { id: "smart_select", title: "Selecting highest-impact 1-page content", status: "pending" },
  { id: "rewrite", title: "Tailoring summary & bullets to JD", status: "pending" },
  { id: "audit", title: "Running programmatic hallucination audit", status: "pending" },
  { id: "rescore", title: "Re-scoring tailored ATS alignment", status: "pending" },
];

function buildResumeFromCards(baseResume: ResumeSchema, cards: DiffCard[]): ResumeSchema {
  const next = structuredClone(baseResume);
  const expMap = new Map(next.experience.map((e) => [e.id, e]));
  const projMap = new Map(next.projects.map((p) => [p.id, p]));

  for (const card of cards) {
    const useTailored = card.status === "accepted";
    const text = useTailored
      ? card.edited_text && card.edited_text.trim().length > 0
        ? card.edited_text
        : card.tailored_text
      : card.original_text;

    if (card.section === "summary") {
      next.summary = text;
    } else if (card.section === "skills") {
      next.skills = parseSkillsText(text);
    } else if (card.section === "experience") {
      const exp = expMap.get(card.item_id);
      if (exp && card.bullet_index >= 0 && card.bullet_index < exp.bullets.length) {
        exp.bullets[card.bullet_index] = text;
      }
    } else if (card.section === "project") {
      const proj = projMap.get(card.item_id);
      if (proj && card.bullet_index >= 0 && card.bullet_index < proj.bullets.length) {
        proj.bullets[card.bullet_index] = text;
      }
    }
  }
  return next;
}

function triggerFileDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function TailorCVStudioPage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("studio");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);

  const [runtimeSettings, setRuntimeSettings] = useState<RuntimeSettings | null>(null);
  const [aiSettings, setAiSettings] = useState<ClientAISettings>(DEFAULT_AI_SETTINGS);

  // Auth state (active only when Supabase env vars are configured)
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);

  // Master profile & history state
  const [profiles, setProfiles] = useState<MasterProfile[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<string | null>(null);
  const [versions, setVersions] = useState<TailoredVersionSummary[]>([]);

  // Studio source resume state
  const [sourceResume, setSourceResume] = useState<ResumeSchema | null>(null);
  const [rawResumeText, setRawResumeText] = useState<string>("");
  const [resumeSourceLabel, setResumeSourceLabel] = useState<string | null>(null);
  const [extractionEngine, setExtractionEngine] = useState<string | null>(null);

  // JD & tailoring state
  const [jobDescription, setJobDescription] = useState<string>("");
  const [companyOverride, setCompanyOverride] = useState<string>("");
  const [roleOverride, setRoleOverride] = useState<string>("");

  const [jdAnalysis, setJdAnalysis] = useState<JDAnalysis | null>(null);
  const [selectedResume, setSelectedResume] = useState<ResumeSchema | null>(null);
  const [diffCards, setDiffCards] = useState<DiffCard[]>([]);
  const [beforeScore, setBeforeScore] = useState<ATSScoreBreakdown | null>(null);
  const [afterScore, setAfterScore] = useState<ATSScoreBreakdown | null>(null);
  const [currentScore, setCurrentScore] = useState<ATSScoreBreakdown | null>(null);
  const [layoutBudget, setLayoutBudget] = useState<LayoutBudget | null>(null);
  const [lastRunMeta, setLastRunMeta] = useState<{
    provider: string;
    model: string;
    embeddingProvider: string;
  } | null>(null);

  // UI operation states
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isTailoring, setIsTailoring] = useState(false);
  const [tailorError, setTailorError] = useState<string | null>(null);
  const [pipelineSteps, setPipelineSteps] = useState<PipelineStep[]>([]);
  const [isRescoring, setIsRescoring] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<"pdf" | "docx" | null>(null);
  const [selectedSkillFilter, setSelectedSkillFilter] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const rescoreSeqRef = useRef(0);

  const showToast = useCallback((type: "success" | "error", message: string) => {
    setToast({ type, message });
    setTimeout(() => {
      setToast((prev) => (prev?.message === message ? null : prev));
    }, 4500);
  }, []);

  // Load saved AI settings from localStorage (migrating retired default model IDs)
  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<ClientAISettings>;
        const models = { ...DEFAULT_AI_SETTINGS.models, ...(parsed.models || {}) };
        if (models.gemini === "gemini-2.5-flash") models.gemini = "gemini-3.5-flash-lite";
        if (models.groq === "llama-3.3-70b-versatile") models.groq = "openai/gpt-oss-120b";
        if (models.openrouter === "meta-llama/llama-3.3-70b-instruct:free") {
          models.openrouter = "google/gemma-4-31b-it:free";
        }
        setAiSettings((prev) => ({
          ...prev,
          ...parsed,
          models,
          apiKeys: { ...prev.apiKeys, ...(parsed.apiKeys || {}) },
        }));
      }
    } catch {
      // Ignore malformed localStorage state
    }
  }, []);

  const updateAISettings = useCallback((next: ClientAISettings) => {
    setAiSettings(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  }, []);

  const reloadRuntimeAndWorkspace = useCallback(async () => {
    try {
      const rt = await fetchRuntimeSettings();
      setRuntimeSettings(rt);
      if (!localStorage.getItem(STORAGE_KEY)) {
        setAiSettings((prev) => ({
          ...prev,
          provider: rt.default_provider,
          embeddingProvider: rt.default_embedding_provider,
          pdfEngine: rt.default_pdf_engine,
          models: {
            ...prev.models,
            ...Object.fromEntries(rt.providers.map((p) => [p.id, p.default_model])),
          },
        }));
      }
    } catch {
      // Backend might be waking up or configured in Settings
    }
  }, []);

  // Fetch backend runtime capabilities on mount
  useEffect(() => {
    void reloadRuntimeAndWorkspace();
  }, [reloadRuntimeAndWorkspace]);

  // Supabase Auth session hook (if enabled)
  const supabase = useMemo(
    () =>
      getSupabaseClient(
        runtimeSettings?.supabase_url,
        runtimeSettings?.supabase_anon_key
      ),
    [runtimeSettings?.supabase_url, runtimeSettings?.supabase_anon_key]
  );

  useEffect(() => {
    if (!supabase) return;
    void supabase.auth.getSession().then(({ data }) => {
      setAccessToken(data.session?.access_token ?? null);
      setUserEmail(data.session?.user?.email ?? null);
    });
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      setAccessToken(session?.access_token ?? null);
      setUserEmail(session?.user?.email ?? null);
    });
    return () => subscription.unsubscribe();
  }, [supabase]);

  // Load Master Profiles & Version History
  const refreshWorkspaceData = useCallback(async () => {
    if (runtimeSettings?.supabase_auth_enabled && !accessToken) {
      return;
    }
    try {
      const [profList, verList] = await Promise.all([
        listProfiles(accessToken),
        listVersions(accessToken),
      ]);
      setProfiles(profList);
      setVersions(verList);

      // Load default profile into studio if none loaded yet
      if (profList.length > 0 && !sourceResume) {
        const def = profList.find((p) => p.is_default) || profList[0];
        if (def) {
          setActiveProfileId(def.id);
          setSourceResume(def.parsed_json);
          setRawResumeText(def.raw_text);
          setResumeSourceLabel(def.source_filename || def.title);
          setExtractionEngine(def.file_type || "profile");
        }
      }
    } catch {
      // Auth modal or startup transient handled gracefully
    }
  }, [accessToken, runtimeSettings?.supabase_auth_enabled, sourceResume]);

  useEffect(() => {
    if (runtimeSettings !== null) {
      void refreshWorkspaceData();
    }
  }, [runtimeSettings, accessToken, refreshWorkspaceData]);

  // Live preview derived from selectedResume + diffCards (or sourceResume before tailoring)
  const livePreviewResume = useMemo(() => {
    if (selectedResume && diffCards.length > 0) {
      return buildResumeFromCards(selectedResume, diffCards);
    }
    return selectedResume || sourceResume;
  }, [selectedResume, diffCards, sourceResume]);

  const handleSelectProfile = useCallback((profile: MasterProfile) => {
    setActiveProfileId(profile.id);
    setSourceResume(profile.parsed_json);
    setRawResumeText(profile.raw_text);
    setResumeSourceLabel(profile.source_filename || profile.title);
    setExtractionEngine(profile.file_type || "profile");
    setSelectedResume(null);
    setDiffCards([]);
    setJdAnalysis(null);
    setBeforeScore(null);
    setAfterScore(null);
    setCurrentScore(null);
    setLayoutBudget(null);
    setPipelineSteps([]);
  }, []);

  const handleUploadFile = async (file: File) => {
    setIsUploading(true);
    setUploadError(null);
    try {
      const parsed = await uploadAndParseResume(file, {
        saveAsMaster: true,
        aiSettings,
        accessToken,
      });
      setSourceResume(parsed.resume);
      setRawResumeText(parsed.raw_text);
      setResumeSourceLabel(file.name);
      setExtractionEngine(parsed.extraction_engine);
      if (parsed.profile_id) {
        setActiveProfileId(parsed.profile_id);
      }
      // Reset tailoring artifacts when loading a new source resume
      setSelectedResume(null);
      setDiffCards([]);
      setJdAnalysis(null);
      setBeforeScore(null);
      setAfterScore(null);
      setCurrentScore(null);
      setLayoutBudget(null);
      setPipelineSteps([]);
      await refreshWorkspaceData();
      showToast("success", `Parsed ${file.name} (${parsed.extraction_engine})`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && runtimeSettings?.supabase_auth_enabled) {
        setAuthModalOpen(true);
      }
      const msg = err instanceof Error ? err.message : "Failed to parse resume.";
      setUploadError(msg);
      showToast("error", msg);
    } finally {
      setIsUploading(false);
    }
  };

  const handleAnalyzeAndTailor = async () => {
    if (!sourceResume || jobDescription.trim().length < 30) return;

    setIsTailoring(true);
    setTailorError(null);
    setSelectedSkillFilter(null);
    setPipelineSteps(INITIAL_PIPELINE_STEPS.map((s) => ({ ...s, status: "pending" })));

    try {
      const result = await streamTailorResume(
        {
          resume: sourceResume,
          raw_resume_text: rawResumeText,
          job_description: jobDescription,
          company_name: companyOverride.trim() || undefined,
          role_title: roleOverride.trim() || undefined,
          master_profile_id: activeProfileId,
          embedding_provider: aiSettings.embeddingProvider,
        },
        {
          aiSettings,
          accessToken,
          onStep: (incoming) => {
            setPipelineSteps((prev) =>
              prev.map((step) =>
                step.id === incoming.id
                  ? { ...step, status: incoming.status, detail: incoming.detail }
                  : step
              )
            );
          },
        }
      );

      setJdAnalysis(result.jd_analysis);
      setSelectedResume(result.selected_resume);
      setDiffCards(result.diff_cards);
      setBeforeScore(result.before_score);
      setAfterScore(result.after_score);
      setCurrentScore(result.before_score);
      setLayoutBudget(result.layout_budget);
      setLastRunMeta({
        provider: result.llm_provider,
        model: result.llm_model,
        embeddingProvider: result.embedding_provider,
      });
      showToast(
        "success",
        `Tailoring complete: ${result.before_score.overall_score}% → ${result.after_score.overall_score}% potential`
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && runtimeSettings?.supabase_auth_enabled) {
        setAuthModalOpen(true);
      }
      const msg = err instanceof Error ? err.message : "Tailoring pipeline failed.";
      setTailorError(msg);
      setPipelineSteps((prev) =>
        prev.map((s) => (s.status === "in_progress" ? { ...s, status: "error" } : s))
      );
      showToast("error", msg);
    } finally {
      setIsTailoring(false);
    }
  };

  const syncCardsAndRescore = useCallback(
    async (nextCards: DiffCard[]) => {
      setDiffCards(nextCards);
      if (!sourceResume || !jdAnalysis || !selectedResume) return;

      const seq = ++rescoreSeqRef.current;
      setIsRescoring(true);
      try {
        const res = await rescoreTailoredEdits(
          {
            original_resume: sourceResume,
            raw_resume_text: rawResumeText,
            jd_analysis: jdAnalysis,
            job_description: jobDescription,
            selected_resume: selectedResume,
            diff_cards: nextCards,
            embedding_provider: aiSettings.embeddingProvider,
          },
          { aiSettings, accessToken }
        );
        if (seq === rescoreSeqRef.current) {
          setDiffCards(res.diff_cards);
          setCurrentScore(res.current_score);
          setLayoutBudget(res.layout_budget);
        }
      } catch (err) {
        showToast(
          "error",
          err instanceof Error ? err.message : "Live score recalculation failed."
        );
      } finally {
        if (seq === rescoreSeqRef.current) {
          setIsRescoring(false);
        }
      }
    },
    [
      sourceResume,
      rawResumeText,
      jdAnalysis,
      jobDescription,
      selectedResume,
      aiSettings,
      accessToken,
      showToast,
    ]
  );

  const handleAcceptCard = (cardId: string) => {
    const next = diffCards.map((c) =>
      c.id === cardId ? { ...c, status: "accepted" as const } : c
    );
    void syncCardsAndRescore(next);
  };

  const handleRejectCard = (cardId: string) => {
    const next = diffCards.map((c) =>
      c.id === cardId ? { ...c, status: "rejected" as const } : c
    );
    void syncCardsAndRescore(next);
  };

  const handleResetCard = (cardId: string) => {
    const next = diffCards.map((c) =>
      c.id === cardId ? { ...c, status: "pending" as const } : c
    );
    void syncCardsAndRescore(next);
  };

  const handleSaveEditCard = (cardId: string, editedText: string) => {
    const next = diffCards.map((c) =>
      c.id === cardId
        ? { ...c, edited_text: editedText, status: "accepted" as const }
        : c
    );
    void syncCardsAndRescore(next);
  };

  const handleAcceptAll = () => {
    const next = diffCards.map((c) => ({ ...c, status: "accepted" as const }));
    void syncCardsAndRescore(next);
  };

  const handleRejectAll = () => {
    const next = diffCards.map((c) => ({ ...c, status: "rejected" as const }));
    void syncCardsAndRescore(next);
  };

  const handleAddMissingSkills = (skillsToAdd: string[]) => {
    if (!selectedResume || !jdAnalysis) return;
    const cleaned = Array.from(
      new Set(skillsToAdd.map((s) => s.trim()).filter(Boolean))
    );
    if (cleaned.length === 0) return;

    const existingCardIdx = diffCards.findIndex((c) => c.id === "skills:skills:0");
    const existingCard = existingCardIdx >= 0 ? diffCards[existingCardIdx] : undefined;

    const baseSkills =
      existingCard && existingCard.status !== "rejected"
        ? parseSkillsText(
            existingCard.edited_text?.trim() || existingCard.tailored_text
          )
        : selectedResume.skills;

    const merged = mergeSkillsIntoCategories(baseSkills, cleaned);
    const originalSkillsText = formatSkillsText(selectedResume.skills);
    const mergedText = formatSkillsText(merged);

    const nextSkillsCard: DiffCard = {
      id: "skills:skills:0",
      section: "skills",
      item_id: "skills",
      bullet_index: 0,
      parent_title: "Technical Skills (JD Skill Additions)",
      parent_subtitle: "Categorized from Missing JD Skills",
      original_text: originalSkillsText,
      tailored_text: mergedText,
      edited_text: null,
      status: "accepted",
      audit_status: "warning",
      flagged_terms: cleaned,
      audit_reason: `User-added JD skills (verify you possess these before exporting): ${cleaned.join(", ")}`,
      relevance_score: 1.0,
      matched_jd_keywords: cleaned.slice(0, 8),
    };

    let nextCards: DiffCard[];
    if (existingCardIdx >= 0) {
      nextCards = diffCards.map((c, idx) =>
        idx === existingCardIdx ? nextSkillsCard : c
      );
    } else {
      const summaryIdx = diffCards.findIndex((c) => c.section === "summary");
      const insertAt = summaryIdx >= 0 ? summaryIdx + 1 : 0;
      nextCards = [
        ...diffCards.slice(0, insertAt),
        nextSkillsCard,
        ...diffCards.slice(insertAt),
      ];
    }

    void syncCardsAndRescore(nextCards);
    showToast(
      "success",
      `Added ${cleaned.length} skill${cleaned.length === 1 ? "" : "s"} to Technical Skills`
    );
  };

  const handleResetWorkspace = () => {
    setJobDescription("");
    setCompanyOverride("");
    setRoleOverride("");
    setJdAnalysis(null);
    setSelectedResume(null);
    setDiffCards([]);
    setBeforeScore(null);
    setAfterScore(null);
    setCurrentScore(null);
    setLayoutBudget(null);
    setPipelineSteps([]);
    setTailorError(null);
    setSelectedSkillFilter(null);
  };

  const handleSaveVersion = async () => {
    if (!livePreviewResume || !jdAnalysis || !beforeScore || !currentScore) return;
    setIsSaving(true);
    try {
      await saveVersion(
        {
          master_profile_id: activeProfileId,
          company_name: jdAnalysis.company_name || "Target Company",
          role_title: jdAnalysis.role_title || "Target Role",
          job_description: jobDescription,
          jd_analysis: jdAnalysis,
          before_score: beforeScore,
          after_score: currentScore,
          tailored_resume: livePreviewResume,
          diff_cards: diffCards,
          llm_provider: lastRunMeta?.provider || aiSettings.provider,
          llm_model: lastRunMeta?.model || aiSettings.models[aiSettings.provider],
          embedding_provider: lastRunMeta?.embeddingProvider || aiSettings.embeddingProvider,
        },
        accessToken
      );
      await refreshWorkspaceData();
      showToast(
        "success",
        `Saved "${jdAnalysis.role_title} @ ${jdAnalysis.company_name}" to History`
      );
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Failed to save version.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDownloadExport = async (
    resumeToExport: ResumeSchema | null,
    format: "pdf" | "docx",
    filenamePrefix?: string
  ) => {
    if (!resumeToExport) return;
    setExportingFormat(format);
    try {
      const prefix =
        filenamePrefix ||
        [
          resumeToExport.contact.full_name || "TailorCV",
          jdAnalysis?.company_name,
          jdAnalysis?.role_title,
        ]
          .filter(Boolean)
          .join("_");

      const { blob, filename, engine } = await exportResumeFile(
        {
          resume: resumeToExport,
          format,
          engine: aiSettings.pdfEngine,
          filename_prefix: prefix,
        },
        accessToken
      );
      triggerFileDownload(blob, filename);
      showToast("success", `Exported ${filename} via ${engine}`);
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : `Failed to export ${format.toUpperCase()}.`);
    } finally {
      setExportingFormat(null);
    }
  };

  const handleLoadVersion = async (versionId: string) => {
    try {
      const ver = await getVersion(versionId, accessToken);
      setJobDescription(ver.job_description);
      setJdAnalysis(ver.jd_analysis);
      setCompanyOverride(ver.company_name);
      setRoleOverride(ver.role_title);
      setBeforeScore(ver.before_score_breakdown);
      setCurrentScore(ver.after_score_breakdown);
      setAfterScore(ver.after_score_breakdown);
      setSelectedResume(ver.tailored_resume);
      setDiffCards(ver.diff_cards);
      setPipelineSteps([]);
      setActiveTab("studio");
      showToast("success", `Loaded "${ver.role_title} @ ${ver.company_name}"`);
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Failed to load version.");
    }
  };

  const handleDeleteVersion = async (versionId: string) => {
    try {
      await deleteVersion(versionId, accessToken);
      setVersions((prev) => prev.filter((v) => v.id !== versionId));
      showToast("success", "Deleted saved version.");
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Failed to delete version.");
    }
  };

  const handleSaveMasterProfile = async (
    profileId: string,
    title: string,
    resume: ResumeSchema
  ) => {
    const updated = await updateProfile(
      profileId,
      { title, parsed_json: resume },
      accessToken
    );
    setProfiles((prev) => prev.map((p) => (p.id === profileId ? updated : p)));
    if (activeProfileId === profileId) {
      setSourceResume(updated.parsed_json);
    }
  };

  const handleDeleteMasterProfile = async (profileId: string) => {
    await deleteProfile(profileId, accessToken);
    const remaining = profiles.filter((p) => p.id !== profileId);
    setProfiles(remaining);
    if (activeProfileId === profileId) {
      if (remaining[0]) {
        handleSelectProfile(remaining[0]);
      } else {
        setActiveProfileId(null);
        setSourceResume(null);
        setRawResumeText("");
      }
    }
    showToast("success", "Master profile deleted.");
  };

  const handleSignOut = async () => {
    await supabase?.auth.signOut();
    setAccessToken(null);
    setUserEmail(null);
    setProfiles([]);
    setActiveProfileId(null);
    setVersions([]);
    setSourceResume(null);
    setRawResumeText("");
    setResumeSourceLabel(null);
    setExtractionEngine(null);
    handleResetWorkspace();
    showToast("success", "Signed out cleanly.");
  };

  const authEnabled = Boolean(runtimeSettings?.supabase_auth_enabled ?? supabase);

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <TopNav
        activeTab={activeTab}
        onTabChange={setActiveTab}
        roleTitle={jdAnalysis?.role_title || roleOverride || undefined}
        companyName={jdAnalysis?.company_name || companyOverride || undefined}
        aiSettings={aiSettings}
        onOpenSettings={() => setSettingsOpen(true)}
        onReset={handleResetWorkspace}
        onRegenerate={() => void handleAnalyzeAndTailor()}
        onSaveVersion={() => void handleSaveVersion()}
        canRegenerate={Boolean(sourceResume) && jobDescription.trim().length >= 30}
        canSave={Boolean(livePreviewResume && jdAnalysis && beforeScore && currentScore)}
        isBusy={isTailoring || isUploading}
        isSaving={isSaving}
        supabaseAuthEnabled={authEnabled}
        userEmail={userEmail}
        onOpenAuth={() => setAuthModalOpen(true)}
        onSignOut={() => void handleSignOut()}
      />

      {authEnabled && !accessToken && (
        <div className="border-b border-indigo-200 bg-indigo-50/90 px-4 py-2 text-xs text-indigo-900">
          <div className="mx-auto flex max-w-[1920px] flex-wrap items-center justify-between gap-2 lg:px-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-indigo-600" />
              <span>
                <strong>Supabase Auth is active.</strong> Sign in or create an account to upload resumes, tailor applications, and persist your history.
              </span>
            </div>
            <button
              type="button"
              onClick={() => setAuthModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign In / Sign Up
            </button>
          </div>
        </div>
      )}

      {/* Toast Notification */}
      {toast && (
        <div className="fixed bottom-4 right-4 z-50 flex max-w-md items-center gap-2.5 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs font-medium text-slate-900 shadow-lg">
          {toast.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600" />
          )}
          <span className="flex-1">{toast.message}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="text-slate-400 hover:text-slate-600"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1">
        {activeTab === "studio" && (
          <div className="mx-auto grid max-w-[1920px] grid-cols-1 gap-4 p-4 lg:h-[calc(100vh-3.5rem)] lg:grid-cols-12 lg:p-5">
            {/* Left Column: JD Input & ATS Analytics */}
            <div className="lg:col-span-3 lg:h-full lg:overflow-hidden">
              <JDInputAndScorePanel
                resume={sourceResume}
                resumeSourceLabel={resumeSourceLabel}
                extractionEngine={extractionEngine}
                profiles={profiles}
                activeProfileId={activeProfileId}
                onSelectProfile={handleSelectProfile}
                onUploadFile={handleUploadFile}
                isUploading={isUploading}
                uploadError={uploadError}
                jobDescription={jobDescription}
                onJobDescriptionChange={setJobDescription}
                companyOverride={companyOverride}
                onCompanyOverrideChange={setCompanyOverride}
                roleOverride={roleOverride}
                onRoleOverrideChange={setRoleOverride}
                onAnalyzeAndTailor={() => void handleAnalyzeAndTailor()}
                isTailoring={isTailoring}
                pipelineSteps={pipelineSteps}
                tailorError={tailorError}
                currentScore={currentScore}
                beforeScore={beforeScore}
                afterScore={afterScore}
                selectedSkillFilter={selectedSkillFilter}
                onToggleSkillFilter={(skill) =>
                  setSelectedSkillFilter((prev) =>
                    prev?.toLowerCase() === skill.toLowerCase() ? null : skill
                  )
                }
                onAddMissingSkills={handleAddMissingSkills}
                isUpdatingSkills={isRescoring || isTailoring}
                activeProvider={aiSettings.provider}
                onQuickSwitchProvider={(provider) => {
                  updateAISettings({ ...aiSettings, provider });
                  setUploadError(null);
                  setTailorError(null);
                  showToast("success", `Switched active provider to ${provider.toUpperCase()}`);
                }}
                onOpenSettings={() => setSettingsOpen(true)}
              />
            </div>

            {/* Center Column: AI Diff Viewer & Guardrails */}
            <div className="lg:col-span-5 lg:h-full lg:overflow-hidden">
              <DiffViewerPanel
                diffCards={diffCards}
                onAcceptCard={handleAcceptCard}
                onRejectCard={handleRejectCard}
                onResetCard={handleResetCard}
                onSaveEditCard={handleSaveEditCard}
                onAcceptAll={handleAcceptAll}
                onRejectAll={handleRejectAll}
                selectedSkillFilter={selectedSkillFilter}
                onClearSkillFilter={() => setSelectedSkillFilter(null)}
                isRescoring={isRescoring}
                isTailoring={isTailoring}
              />
            </div>

            {/* Right Column: Live ATS Resume Preview & Export */}
            <div className="lg:col-span-4 lg:h-full lg:overflow-hidden">
              <LiveResumePreview
                resume={livePreviewResume}
                layoutBudget={layoutBudget}
                onDownloadPDF={() => handleDownloadExport(livePreviewResume, "pdf")}
                onDownloadDOCX={() => handleDownloadExport(livePreviewResume, "docx")}
                exportingFormat={exportingFormat}
              />
            </div>
          </div>
        )}

        {activeTab === "profile" && (
          <MasterProfileView
            profiles={profiles}
            activeProfileId={activeProfileId}
            onSelectProfile={handleSelectProfile}
            onUploadFile={handleUploadFile}
            onSaveProfile={handleSaveMasterProfile}
            onDeleteProfile={handleDeleteMasterProfile}
            onLoadIntoStudio={(p) => {
              handleSelectProfile(p);
              setActiveTab("studio");
            }}
            isUploading={isUploading}
          />
        )}

        {activeTab === "history" && (
          <HistoryView
            versions={versions}
            onLoadVersion={handleLoadVersion}
            onDeleteVersion={handleDeleteVersion}
            onExportVersion={async (versionId, format) => {
              const ver = await getVersion(versionId, accessToken);
              await handleDownloadExport(
                ver.tailored_resume,
                format,
                `${ver.company_name}_${ver.role_title}`
              );
            }}
          />
        )}
      </main>

      <SettingsDrawer
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        aiSettings={aiSettings}
        onChange={updateAISettings}
        runtimeSettings={runtimeSettings}
        onApiBaseChanged={() => {
          void reloadRuntimeAndWorkspace();
          void refreshWorkspaceData();
        }}
      />

      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        supabase={supabase}
        onAuthenticated={() => void refreshWorkspaceData()}
      />
    </div>
  );
}
