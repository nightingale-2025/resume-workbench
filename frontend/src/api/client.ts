import type {
  AdapterStatus,
  GapAnalysisReport,
  JobAdapterType,
  JobCollectReport,
  JobFilterPreset,
  JobFilterPresetPayload,
  JobPosting,
  JobStatus,
  JobTrends,
  LlmClientConfig,
  McpPlatformLoginResult,
  McpPlatformName,
  McpRuntimeStatus,
  ProfileReadiness,
  ResumeFileExtractResult,
  ResumeParseResult,
} from '../types/job'
import type {
  Experience,
  ExperienceCategory,
  ExperiencePayload,
  RedactionRule,
  RedactionRulePayload,
  ResumeDetail,
  ResumeSummary,
  ThemeConfig,
  UserProfile,
} from '../types/resume'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const { headers, ...rest } = init || {}
  const res = await fetch(path, {
    ...rest,
    headers: { 'Content-Type': 'application/json', ...(headers || {}) },
  })
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    try {
      const data = await res.json()
      if (typeof data?.detail === 'string') {
        msg = data.detail
      } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
        msg = data.detail[0].msg
      }
    } catch {
      // 忽略非 JSON 错误体
    }
    throw new Error(msg)
  }
  if (res.status === 204) {
    return undefined as T
  }
  return (await res.json()) as T
}

export const api = {
  seedDemo: () => request<{ experiences: number; resumes: number }>('/api/seed-demo', { method: 'POST' }),
  exportBackup: () => request<Record<string, unknown>>('/api/backup/export'),
  importBackup: (bundle: unknown) =>
    request<{
      experiences: number
      resumes: number
      redaction_rules: number
      job_filter_presets?: number
      job_postings?: number
      gap_analyses?: number
    }>('/api/backup/import', {
      method: 'POST',
      body: JSON.stringify(bundle),
    }),

  getProfile: () => request<UserProfile>('/api/profile'),
  updateProfile: (payload: UserProfile) =>
    request<UserProfile>('/api/profile', { method: 'PUT', body: JSON.stringify(payload) }),

  listExperiences: (params?: {
    category?: ExperienceCategory | ''
    sort?: 'date_desc' | 'date_asc'
    q?: string
  }) => {
    const qs = new URLSearchParams()
    if (params?.category) qs.set('category', params.category)
    if (params?.sort) qs.set('sort', params.sort)
    if (params?.q?.trim()) qs.set('q', params.q.trim())
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<Experience[]>(`/api/experiences${suffix}`)
  },
  createExperience: (payload: ExperiencePayload) =>
    request<Experience>('/api/experiences', { method: 'POST', body: JSON.stringify(payload) }),
  updateExperience: (id: number, payload: ExperiencePayload) =>
    request<Experience>(`/api/experiences/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  getExperienceReferences: (id: number) =>
    request<{ experience_id: number; referenced_resume_count: number }>(`/api/experiences/${id}/references`),
  deleteExperience: (id: number) =>
    request<void>(`/api/experiences/${id}`, { method: 'DELETE' }),

  listResumes: (jobCategory?: string) => {
    const suffix = jobCategory ? `?job_category=${encodeURIComponent(jobCategory)}` : ''
    return request<ResumeSummary[]>(`/api/resumes${suffix}`)
  },
  createResume: (payload: { title: string; job_category: string; template_id: string }) =>
    request<ResumeDetail>('/api/resumes', { method: 'POST', body: JSON.stringify(payload) }),
  getResume: (id: number) => request<ResumeDetail>(`/api/resumes/${id}`),
  updateResume: (
    id: number,
    payload: {
      title?: string
      job_category?: string
      template_id?: string
      theme_config?: ThemeConfig
    }
  ) => request<ResumeDetail>(`/api/resumes/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  duplicateResume: (id: number, payload?: { title?: string; job_category?: string }) =>
    request<ResumeDetail>(`/api/resumes/${id}/duplicate`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),
  deleteResume: (id: number) => request<void>(`/api/resumes/${id}`, { method: 'DELETE' }),

  saveResumeItems: (
    resumeId: number,
    payload: {
      section_order?: ExperienceCategory[]
      items: Array<{
        experience_id: number
        sort_order: number
        override_title?: string | null
        override_content_md?: string | null
      }>
    }
  ) =>
    request<ResumeDetail>(`/api/resumes/${resumeId}/items`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  resetItemOverride: (resumeId: number, experienceId: number) =>
    request<ResumeDetail>(`/api/resumes/${resumeId}/items/${experienceId}/override`, {
      method: 'DELETE',
    }),

  listRedactionRules: () => request<RedactionRule[]>('/api/redaction-rules'),
  createRedactionRule: (payload: RedactionRulePayload) =>
    request<RedactionRule>('/api/redaction-rules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateRedactionRule: (id: number, payload: RedactionRulePayload) =>
    request<RedactionRule>(`/api/redaction-rules/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteRedactionRule: (id: number) =>
    request<void>(`/api/redaction-rules/${id}`, { method: 'DELETE' }),
  importRedactionRulePack: (rules: RedactionRulePayload[]) =>
    request<{ imported_count: number; skipped_count: number; rules: RedactionRule[] }>(
      '/api/redaction-rules/import',
      { method: 'POST', body: JSON.stringify({ rules }) }
    ),

  // M7 岗位筛选预设
  listJobPresets: () => request<JobFilterPreset[]>('/api/job-presets'),
  createJobPreset: (payload: JobFilterPresetPayload) =>
    request<JobFilterPreset>('/api/job-presets', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateJobPreset: (id: number, payload: JobFilterPresetPayload) =>
    request<JobFilterPreset>(`/api/job-presets/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteJobPreset: (id: number) => request<void>(`/api/job-presets/${id}`, { method: 'DELETE' }),

  // M7 数据源探测、真实 MCP 会话控制、采集治理、粘贴/JSON 推送、岗位池与方向趋势
  listJobAdapters: () => request<AdapterStatus[]>('/api/jobs/adapters'),
  getMcpStatus: () => request<McpRuntimeStatus>('/api/mcp/status'),
  triggerMcpLogin: (platform: McpPlatformName, waitSeconds = 180) =>
    request<McpPlatformLoginResult>('/api/mcp/platform-login', {
      method: 'POST',
      body: JSON.stringify({ platform, wait_seconds: waitSeconds }),
    }),
  collectJobs: (payload: {
    adapter: JobAdapterType
    keyword?: string
    keywords?: string[]
    city?: string
    salary?: string
    work_year?: string
    education?: string
    job_type?: string
    max_pages?: number
    preset_id?: number | null
    inline_preset?: JobFilterPresetPayload | null
    force_refresh?: boolean
    match_any_keyword?: boolean
  }) =>
    request<JobCollectReport>('/api/jobs/collect', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  enrichJobDetail: (id: number) =>
    request<JobPosting>(`/api/jobs/${id}/enrich-detail`, { method: 'POST' }),

  // M8-Intake 简历文件本地文本提取与双门禁脱敏 AI 经历/关键词提取
  extractResumeFileText: (filename: string, contentBase64: string) =>
    request<ResumeFileExtractResult>('/api/resume-intake/extract-text', {
      method: 'POST',
      body: JSON.stringify({ filename, content_base64: contentBase64 }),
    }),
  parseRedactedResume: (
    payload: {
      redacted_resume_text: string
      use_llm?: boolean
      llm_config?: LlmClientConfig
    },
    apiKey = ''
  ) =>
    request<ResumeParseResult>('/api/resume-intake/parse', {
      method: 'POST',
      headers: apiKey.trim() ? { 'X-LLM-API-Key': apiKey.trim() } : {},
      body: JSON.stringify(payload),
    }),
  ingestJobs: (payload: {
    raw_text?: string
    jobs?: Array<Record<string, unknown>>
    source_platform?: string
    source_url?: string
    preset_id?: number | null
    apply_filter?: boolean
  }) =>
    request<JobCollectReport>('/api/jobs/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listJobs: (params?: {
    status_filter?: JobStatus | ''
    platform?: string
    job_category?: string
    q?: string
    sort?: 'match_desc' | 'date_desc'
  }) => {
    const qs = new URLSearchParams()
    if (params?.status_filter) qs.set('status_filter', params.status_filter)
    if (params?.platform) qs.set('platform', params.platform)
    if (params?.job_category) qs.set('job_category', params.job_category)
    if (params?.q?.trim()) qs.set('q', params.q.trim())
    if (params?.sort) qs.set('sort', params.sort)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<JobPosting[]>(`/api/jobs${suffix}`)
  },
  updateJob: (
    id: number,
    payload: { status?: JobStatus; linked_resume_id?: number | null; notes?: string }
  ) =>
    request<JobPosting>(`/api/jobs/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteJob: (id: number) => request<void>(`/api/jobs/${id}`, { method: 'DELETE' }),
  getJobTrends: () => request<JobTrends>('/api/jobs/trends'),

  // M8 双门禁脱敏 AI 差距诊断与客观画像评估
  runJobGapAnalysis: (
    jobId: number,
    payload: {
      resume_id?: number | null
      redacted_resume_markdown: string
      redacted_pool_summary?: string
      use_llm?: boolean
      llm_config?: LlmClientConfig
    },
    apiKey = ''
  ) =>
    request<GapAnalysisReport>(`/api/jobs/${jobId}/gap-analysis`, {
      method: 'POST',
      headers: apiKey.trim() ? { 'X-LLM-API-Key': apiKey.trim() } : {},
      body: JSON.stringify(payload),
    }),
  listJobGapAnalyses: (jobId: number) =>
    request<GapAnalysisReport[]>(`/api/jobs/${jobId}/gap-analyses`),
  getProfileReadiness: (resumeId?: number | null) => {
    const suffix = resumeId ? `?resume_id=${resumeId}` : ''
    return request<ProfileReadiness>(`/api/profile/readiness${suffix}`)
  },
}
