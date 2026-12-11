import type {
  ATSScoreBreakdown,
  ClientAISettings,
  DiffCard,
  JDAnalysis,
  MasterProfile,
  ParsedResumeResponse,
  PDFEnginePreference,
  PipelineStep,
  RescoreResponse,
  ResumeSchema,
  RuntimeSettings,
  TailorResponse,
  TailoredVersion,
  TailoredVersionSummary,
} from "@/types/tailorcv";

const API_BASE_OVERRIDE_KEY = "tailorcv_api_base_url_v1";

export function getStoredApiBase(): string {
  if (typeof window === "undefined") return "";
  try {
    return (localStorage.getItem(API_BASE_OVERRIDE_KEY) || "").trim().replace(/\/+$/, "");
  } catch {
    return "";
  }
}

export function setStoredApiBase(url: string): void {
  if (typeof window === "undefined") return;
  try {
    const clean = url.trim().replace(/\/+$/, "");
    if (clean) {
      localStorage.setItem(API_BASE_OVERRIDE_KEY, clean);
    } else {
      localStorage.removeItem(API_BASE_OVERRIDE_KEY);
    }
  } catch {
    // Ignore storage quota errors
  }
}

export function getApiBase(): string {
  const override = getStoredApiBase();
  if (override) {
    return override;
  }
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim().replace(/\/+$/, "");
  if (configured) {
    return configured;
  }
  if (typeof window !== "undefined") {
    const host = window.location.hostname || "127.0.0.1";
    return `http://${host}:8000`;
  }
  return "http://127.0.0.1:8000";
}

export async function checkBackendHealth(baseUrlOverride?: string): Promise<{ status: string; database: string; supabase_auth_enabled: boolean }> {
  const target = (baseUrlOverride || getApiBase()).trim().replace(/\/+$/, "");
  const res = await fetch(`${target}/api/health`, { cache: "no-store" });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status = 500, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function buildHeaders(
  aiSettings?: ClientAISettings,
  accessToken?: string | null,
  isJson = true
): Record<string, string> {
  const headers: Record<string, string> = {};
  if (isJson) {
    headers["Content-Type"] = "application/json";
  }
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }
  if (aiSettings) {
    headers["X-LLM-Provider"] = aiSettings.provider;
    const model = aiSettings.models[aiSettings.provider];
    if (model) {
      headers["X-LLM-Model"] = model;
    }
    const key = aiSettings.apiKeys[aiSettings.provider];
    if (key && key.trim()) {
      headers["X-LLM-API-Key"] = key.trim();
    }
    if (aiSettings.apiKeys.gemini?.trim()) {
      headers["X-Gemini-API-Key"] = aiSettings.apiKeys.gemini.trim();
    }
    if (aiSettings.ollamaBaseUrl.trim()) {
      headers["X-Ollama-Base-Url"] = aiSettings.ollamaBaseUrl.trim();
    }
    headers["X-Embedding-Provider"] = aiSettings.embeddingProvider;
  }
  return headers;
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const err = body?.error;
    if (err?.message) {
      return new ApiError(String(err.message), res.status, String(err.code || "api_error"));
    }
    if (body?.detail) {
      return new ApiError(String(body.detail), res.status, "http_error");
    }
  } catch {
    // Fallback to HTTP status text
  }
  return new ApiError(`Request failed (${res.status} ${res.statusText})`, res.status);
}

export async function fetchRuntimeSettings(): Promise<RuntimeSettings> {
  const res = await fetch(`${getApiBase()}/api/settings/providers`, { cache: "no-store" });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function uploadAndParseResume(
  file: File,
  options: {
    saveAsMaster?: boolean;
    profileTitle?: string;
    aiSettings: ClientAISettings;
    accessToken?: string | null;
  }
): Promise<ParsedResumeResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("save_as_master", String(options.saveAsMaster ?? true));
  if (options.profileTitle) {
    form.append("profile_title", options.profileTitle);
  }

  const res = await fetch(`${getApiBase()}/api/resumes/parse`, {
    method: "POST",
    headers: buildHeaders(options.aiSettings, options.accessToken, false),
    body: form,
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function streamTailorResume(
  payload: {
    resume: ResumeSchema;
    raw_resume_text: string;
    job_description: string;
    company_name?: string;
    role_title?: string;
    master_profile_id?: string | null;
    embedding_provider?: "local" | "gemini";
  },
  callbacks: {
    onStep: (step: PipelineStep) => void;
    aiSettings: ClientAISettings;
    accessToken?: string | null;
  }
): Promise<TailorResponse> {
  const res = await fetch(`${getApiBase()}/api/tailor/stream`, {
    method: "POST",
    headers: buildHeaders(callbacks.aiSettings, callbacks.accessToken, true),
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  if (!res.body) {
    throw new ApiError("Streaming response body is unavailable.", 502);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalResult: TailorResponse | null = null;

  const processBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const rawData = dataLines.join("\n");
    const parsed = JSON.parse(rawData);

    if (eventName === "step") {
      callbacks.onStep(parsed as PipelineStep);
    } else if (eventName === "result") {
      finalResult = parsed as TailorResponse;
    } else if (eventName === "error") {
      throw new ApiError(
        String(parsed.message || "Tailoring pipeline error"),
        Number(parsed.status_code || 500),
        String(parsed.code || "tailor_error")
      );
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      if (part.trim()) {
        processBlock(part);
      }
    }
  }

  if (buffer.trim()) {
    processBlock(buffer);
  }

  if (!finalResult) {
    throw new ApiError("Tailoring stream terminated before producing a result.", 502);
  }
  return finalResult;
}

export async function rescoreTailoredEdits(
  payload: {
    original_resume: ResumeSchema;
    raw_resume_text: string;
    jd_analysis: JDAnalysis;
    job_description: string;
    selected_resume: ResumeSchema;
    diff_cards: DiffCard[];
    embedding_provider?: "local" | "gemini";
  },
  options: { aiSettings: ClientAISettings; accessToken?: string | null }
): Promise<RescoreResponse> {
  const res = await fetch(`${getApiBase()}/api/tailor/rescore`, {
    method: "POST",
    headers: buildHeaders(options.aiSettings, options.accessToken, true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function exportResumeFile(
  payload: {
    resume: ResumeSchema;
    format: "pdf" | "docx";
    engine?: PDFEnginePreference;
    filename_prefix?: string;
  },
  accessToken?: string | null
): Promise<{ blob: Blob; filename: string; engine: string }> {
  const res = await fetch(`${getApiBase()}/api/exports`, {
    method: "POST",
    headers: buildHeaders(undefined, accessToken, true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);

  const blob = await res.blob();
  const engine = res.headers.get("X-Export-Engine") || payload.format;
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match?.[1] || `TailorCV_Resume.${payload.format}`;
  return { blob, filename, engine };
}

export async function listProfiles(accessToken?: string | null): Promise<MasterProfile[]> {
  const res = await fetch(`${getApiBase()}/api/profiles`, {
    headers: buildHeaders(undefined, accessToken, false),
    cache: "no-store",
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function getDefaultProfile(accessToken?: string | null): Promise<MasterProfile | null> {
  const res = await fetch(`${getApiBase()}/api/profiles/default`, {
    headers: buildHeaders(undefined, accessToken, false),
    cache: "no-store",
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function createProfile(
  payload: {
    title: string;
    source_filename?: string | null;
    file_type?: string | null;
    raw_text: string;
    parsed_json: ResumeSchema;
    is_default?: boolean;
  },
  accessToken?: string | null
): Promise<MasterProfile> {
  const res = await fetch(`${getApiBase()}/api/profiles`, {
    method: "POST",
    headers: buildHeaders(undefined, accessToken, true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function updateProfile(
  profileId: string,
  payload: {
    title?: string;
    parsed_json?: ResumeSchema;
    raw_text?: string;
    is_default?: boolean;
  },
  accessToken?: string | null
): Promise<MasterProfile> {
  const res = await fetch(`${getApiBase()}/api/profiles/${profileId}`, {
    method: "PUT",
    headers: buildHeaders(undefined, accessToken, true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function deleteProfile(profileId: string, accessToken?: string | null): Promise<void> {
  const res = await fetch(`${getApiBase()}/api/profiles/${profileId}`, {
    method: "DELETE",
    headers: buildHeaders(undefined, accessToken, false),
  });
  if (!res.ok) throw await parseErrorResponse(res);
}

export async function listVersions(accessToken?: string | null): Promise<TailoredVersionSummary[]> {
  const res = await fetch(`${getApiBase()}/api/versions`, {
    headers: buildHeaders(undefined, accessToken, false),
    cache: "no-store",
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function getVersion(versionId: string, accessToken?: string | null): Promise<TailoredVersion> {
  const res = await fetch(`${getApiBase()}/api/versions/${versionId}`, {
    headers: buildHeaders(undefined, accessToken, false),
    cache: "no-store",
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function saveVersion(
  payload: {
    master_profile_id?: string | null;
    company_name: string;
    role_title: string;
    job_description: string;
    jd_analysis: JDAnalysis;
    before_score: ATSScoreBreakdown;
    after_score: ATSScoreBreakdown;
    tailored_resume: ResumeSchema;
    diff_cards: DiffCard[];
    llm_provider: string;
    llm_model: string;
    embedding_provider: string;
  },
  accessToken?: string | null
): Promise<TailoredVersion> {
  const res = await fetch(`${getApiBase()}/api/versions`, {
    method: "POST",
    headers: buildHeaders(undefined, accessToken, true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.json();
}

export async function deleteVersion(versionId: string, accessToken?: string | null): Promise<void> {
  const res = await fetch(`${getApiBase()}/api/versions/${versionId}`, {
    method: "DELETE",
    headers: buildHeaders(undefined, accessToken, false),
  });
  if (!res.ok) throw await parseErrorResponse(res);
}
