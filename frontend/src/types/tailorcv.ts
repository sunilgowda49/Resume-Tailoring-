export type LLMProviderId = "gemini" | "groq" | "openrouter" | "ollama";
export type EmbeddingProviderId = "local" | "gemini";
export type PDFEnginePreference = "auto" | "typst" | "weasyprint";

export interface ContactInfo {
  full_name: string;
  email: string;
  phone: string;
  location: string;
  linkedin: string;
  github: string;
  portfolio: string;
  other_links: string[];
}

export interface SkillCategory {
  category: string;
  items: string[];
}

export interface ExperienceItem {
  id: string;
  company: string;
  role: string;
  location: string;
  start_date: string;
  end_date: string;
  bullets: string[];
}

export interface ProjectItem {
  id: string;
  name: string;
  role_or_tech: string;
  tech_stack: string[];
  url: string;
  start_date: string;
  end_date: string;
  bullets: string[];
}

export interface EducationItem {
  id: string;
  institution: string;
  degree: string;
  field_of_study: string;
  location: string;
  graduation_date: string;
  gpa: string;
  honors: string[];
}

export interface CertificationItem {
  id: string;
  name: string;
  issuer: string;
  date: string;
  credential_id: string;
}

export interface ResumeSchema {
  contact: ContactInfo;
  summary: string;
  skills: SkillCategory[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  education: EducationItem[];
  certifications: CertificationItem[];
}

export interface ParsedResumeResponse {
  resume: ResumeSchema;
  raw_text: string;
  extraction_engine: string;
  page_count: number;
  warnings: string[];
  profile_id: string | null;
}

export interface JDAnalysis {
  role_title: string;
  company_name: string;
  seniority_level: string;
  must_have_skills: string[];
  nice_to_have_skills: string[];
  key_responsibilities: string[];
  domain_keywords: string[];
}

export interface SkillMatchItem {
  skill: string;
  canonical: string;
  category: "must_have" | "nice_to_have";
  matched: boolean;
  matched_in: string[];
}

export interface ATSScoreBreakdown {
  overall_score: number;
  keyword_score: number;
  semantic_score: number;
  matched_skills: string[];
  missing_skills: string[];
  matched_must_have: string[];
  missing_must_have: string[];
  matched_nice_to_have: string[];
  missing_nice_to_have: string[];
  skill_details: SkillMatchItem[];
  keyword_coverage_count: number;
  total_jd_skills: number;
  embedding_provider: string;
}

export type AuditStatus = "verified" | "warning";
export type DiffCardStatus = "pending" | "accepted" | "rejected";
export type DiffSection = "summary" | "experience" | "project" | "skills";

export interface DiffCard {
  id: string;
  section: DiffSection;
  item_id: string;
  bullet_index: number;
  parent_title: string;
  parent_subtitle: string;
  original_text: string;
  tailored_text: string;
  edited_text: string | null;
  status: DiffCardStatus;
  audit_status: AuditStatus;
  flagged_terms: string[];
  audit_reason: string;
  relevance_score: number;
  matched_jd_keywords: string[];
}

export interface LayoutBudget {
  estimated_lines: number;
  max_one_page_lines: number;
  estimated_pages: number;
  fits_one_page: boolean;
  selected_experience_ids: string[];
  selected_project_ids: string[];
  dropped_items_count: number;
}

export interface PipelineStep {
  id: string;
  title: string;
  status: "pending" | "in_progress" | "done" | "error";
  detail?: string;
}

export interface TailorResponse {
  jd_analysis: JDAnalysis;
  before_score: ATSScoreBreakdown;
  after_score: ATSScoreBreakdown;
  selected_resume: ResumeSchema;
  tailored_resume: ResumeSchema;
  diff_cards: DiffCard[];
  layout_budget: LayoutBudget;
  llm_provider: string;
  llm_model: string;
  embedding_provider: string;
  pipeline_steps: PipelineStep[];
}

export interface RescoreResponse {
  current_resume: ResumeSchema;
  current_score: ATSScoreBreakdown;
  diff_cards: DiffCard[];
  layout_budget: LayoutBudget;
}

export interface MasterProfile {
  id: string;
  user_id: string;
  title: string;
  source_filename: string | null;
  file_type: string | null;
  raw_text: string;
  parsed_json: ResumeSchema;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface TailoredVersionSummary {
  id: string;
  company_name: string;
  role_title: string;
  before_score: number;
  after_score: number;
  llm_provider: string;
  llm_model: string;
  created_at: string;
  updated_at: string;
}

export interface TailoredVersion {
  id: string;
  user_id: string;
  master_profile_id: string | null;
  company_name: string;
  role_title: string;
  job_description: string;
  jd_analysis: JDAnalysis;
  before_score: number;
  after_score: number;
  before_score_breakdown: ATSScoreBreakdown;
  after_score_breakdown: ATSScoreBreakdown;
  tailored_resume: ResumeSchema;
  diff_cards: DiffCard[];
  llm_provider: string;
  llm_model: string;
  embedding_provider: string;
  created_at: string;
  updated_at: string;
}

export interface ProviderOption {
  id: LLMProviderId;
  label: string;
  default_model: string;
  suggested_models: string[];
  configured_in_env: boolean;
  requires_api_key: boolean;
  base_url?: string | null;
}

export interface RuntimeSettings {
  default_provider: LLMProviderId;
  default_embedding_provider: EmbeddingProviderId;
  default_pdf_engine: PDFEnginePreference;
  typst_available: boolean;
  weasyprint_available: boolean;
  supabase_auth_enabled: boolean;
  supabase_url: string | null;
  supabase_anon_key: string | null;
  database_backend: string;
  providers: ProviderOption[];
}

export interface ClientAISettings {
  provider: LLMProviderId;
  models: Record<LLMProviderId, string>;
  apiKeys: Partial<Record<LLMProviderId, string>>;
  ollamaBaseUrl: string;
  embeddingProvider: EmbeddingProviderId;
  pdfEngine: PDFEnginePreference;
}

export type ActiveTab = "studio" | "profile" | "history";
