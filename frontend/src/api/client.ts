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
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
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
    request<{ experiences: number; resumes: number; redaction_rules: number }>('/api/backup/import', {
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
}
