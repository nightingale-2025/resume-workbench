export type JobStatus = 'inbox' | 'shortlisted' | 'tailored' | 'archived'
export type JobAdapterType = 'mcp_jobs' | 'offline_demo'

export interface JobFilterPreset {
  id: number
  name: string
  keywords: string[]
  bonus_keywords: string[]
  exclude_keywords: string[]
  cities: string[]
  min_salary_k: number | null
  max_work_years: number | null
  education_levels: string[]
  job_types: string[]
  is_default: boolean
}

export type JobFilterPresetPayload = Omit<JobFilterPreset, 'id'>

export interface JobPosting {
  id: number
  source_platform: string
  external_id: string
  title: string
  company: string
  city: string
  salary_text: string
  salary_min_k: number | null
  salary_max_k: number | null
  work_year: string
  work_year_min: number | null
  education: string
  job_type: string
  job_category: string
  source_url: string
  jd_text: string
  extracted_skills: string[]
  coverage: string
  cache_status: string
  fetched_at: string
  match_score: number
  status: JobStatus
  filter_preset_id: number | null
  linked_resume_id: number | null
  notes: string
  updated_at: string
}

export interface PlatformDiagnostic {
  platform: string
  status: 'ok' | 'cached' | 'stale' | 'rate_limited' | 'login_required' | 'unavailable' | 'error'
  message: string
  handoff_url: string
  cooldown_remaining_sec: number
}

export interface FilteredOutJob {
  title: string
  company: string
  city: string
  source_platform: string
  source_url: string
  reasons: string[]
}

export interface JobCollectReport {
  adapter: string
  collected_total: number
  passed_count: number
  newly_inserted_count?: number
  filtered_out_count: number
  dedup_updated_count: number
  partial: boolean
  cache_status: string
  fetched_at: string
  platform_diagnostics: PlatformDiagnostic[]
  filtered_out_samples: FilteredOutJob[]
  pushed_jobs: JobPosting[]
}

export interface AdapterStatus {
  id: string
  name: string
  available: boolean
  description: string
  discovered_tools: string[]
  cooldowns: Record<string, number>
}

export interface TrendDateBucket {
  date: string
  count: number
}

export interface TrendCountBucket {
  label: string
  count: number
}

export interface JobTrends {
  total_jobs: number
  date_range: string
  by_date: TrendDateBucket[]
  by_category: TrendCountBucket[]
  top_skills: TrendCountBucket[]
  salary_bands: TrendCountBucket[]
  recommended_direction: string
  evidence_points: string[]
  invalidation_conditions: string[]
}

export interface LlmClientConfig {
  base_url: string
  model: string
  temperature: number
  timeout_sec: number
}

export interface MatchedRequirement {
  status: 'matched' | 'partial'
  requirement: string
  evidence: string
}

export interface PoolMissingItem {
  experience_id: number
  title: string
  category: string
  matched_skills: string[]
  reason: string
}

export interface OverrideSuggestion {
  experience_id: number
  current_title: string
  jd_quote: string
  reason: string
  suggested_content_md: string
}

export interface TrueGapItem {
  priority: 'P0' | 'P1'
  skill_or_requirement: string
  jd_quote: string
  status: 'missing' | 'partial'
  estimated_duration: string
  action_advice: string
}

export interface ActionPlanStep {
  step: number
  priority: 'P0' | 'P1'
  title: string
  estimated_duration: string
  deliverable: string
}

export interface GapAnalysisReport {
  id: number
  job_id: number
  resume_id: number | null
  mode: 'local_rules' | 'llm_enhanced'
  llm_model: string
  llm_fallback_notice: string
  match_score: number
  summary: string
  matched_requirements: MatchedRequirement[]
  pool_missing_items: PoolMissingItem[]
  override_suggestions: OverrideSuggestion[]
  true_gaps: TrueGapItem[]
  action_plan: ActionPlanStep[]
  redacted_prompt_fallback: string
  created_at: string
}

export interface ObjectiveMetric {
  id: string
  name: string
  value: number
  target: number
  unit: string
  ratio_percent: number
  data_source: string
  as_of_date: string
  detail: string
}

export interface ReadinessAction {
  priority: 'P0' | 'P1'
  title: string
  basis: string
}

export interface ProfileReadiness {
  as_of_date: string
  metrics: ObjectiveMetric[]
  next_actions: ReadinessAction[]
  limitations: string[]
}

export type McpPlatformName = 'zhipin' | 'liepin' | 'zhaopin' | '51job'

export interface McpPlatformSession {
  platform: McpPlatformName | string
  label: string
  logged_in: string
  session_evidence: string
  note: string
  login_in_progress: boolean
  last_login_at?: string
  last_verified_at?: string
}

export interface McpRuntimeStatus {
  available: boolean
  server_version: string
  managed_chrome_running: boolean
  has_saved_profile: boolean
  browser_closed_with_saved_profile?: boolean
  discovered_tools: string[]
  platforms: McpPlatformSession[]
  message: string
}

export interface McpPlatformLoginResult {
  platform: McpPlatformName
  state: 'waiting_for_login' | 'already_running' | 'unavailable'
  message: string
}

export interface ResumeFileExtractResult {
  filename: string
  file_type: string
  extracted_text: string
  char_count: number
}

export interface ParsedExperienceCandidate {
  category: 'education' | 'internship' | 'project' | 'research' | 'award' | 'skill'
  title: string
  organization: string
  role: string
  start_date: string
  end_date: string | null
  is_current: boolean
  date_inferred?: boolean
  content_md: string
  tags: string[]
}

export interface ResumeParseResult {
  mode: 'local_rules' | 'llm_enhanced'
  llm_model: string
  fallback_notice: string
  summary: string
  inferred_direction: string
  extracted_keywords: string[]
  experiences: ParsedExperienceCandidate[]
}

export const JOB_STATUS_META: Record<JobStatus, { label: string; badgeClass: string }> = {
  inbox: { label: '待评估', badgeClass: 'bg-slate-100 text-slate-700 border-slate-200' },
  shortlisted: { label: '重点关注', badgeClass: 'bg-blue-50 text-blue-700 border-blue-200' },
  tailored: { label: '已定制简历', badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  archived: { label: '已归档', badgeClass: 'bg-slate-50 text-slate-400 border-slate-200' },
}

export const LLM_PROVIDER_PRESETS: Array<{
  id: string
  label: string
  baseUrl: string
  model: string
  needsKey: boolean
}> = [
  {
    id: 'ollama',
    label: 'Ollama',
    baseUrl: 'http://127.0.0.1:11434/v1',
    model: 'qwen2.5:7b',
    needsKey: false,
  },
  {
    id: 'deepseek',
    label: 'DeepSeek',
    baseUrl: 'https://api.deepseek.com/v1',
    model: 'deepseek-chat',
    needsKey: true,
  },
  {
    id: 'qwen',
    label: '通义千问',
    baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    model: 'qwen-plus',
    needsKey: true,
  },
  {
    id: 'zhipu',
    label: '智谱 GLM',
    baseUrl: 'https://open.bigmodel.cn/api/paas/v4',
    model: 'glm-4-flash',
    needsKey: true,
  },
]
