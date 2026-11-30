export type ExperienceCategory =
  | 'education'
  | 'internship'
  | 'project'
  | 'research'
  | 'award'
  | 'skill'

export const CATEGORY_META: Record<
  ExperienceCategory,
  { label: string; color: string; badgeClass: string }
> = {
  education: { label: '教育背景', color: '#2563eb', badgeClass: 'bg-blue-50 text-blue-700 border-blue-200' },
  internship: { label: '实习经历', color: '#059669', badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  project: { label: '项目经历', color: '#d97706', badgeClass: 'bg-amber-50 text-amber-700 border-amber-200' },
  research: { label: '科研与论文', color: '#7c3aed', badgeClass: 'bg-violet-50 text-violet-700 border-violet-200' },
  award: { label: '荣誉奖项', color: '#e11d48', badgeClass: 'bg-rose-50 text-rose-700 border-rose-200' },
  skill: { label: '专业技能', color: '#0284c7', badgeClass: 'bg-sky-50 text-sky-700 border-sky-200' },
}

export const ALL_CATEGORIES: ExperienceCategory[] = [
  'education',
  'internship',
  'project',
  'research',
  'award',
  'skill',
]

export interface LinkItem {
  label: string
  url: string
}

export interface UserProfile {
  name: string
  phone: string
  email: string
  location: string
  links: LinkItem[]
  summary: string
}

export interface Experience {
  id: number
  category: ExperienceCategory
  title: string
  organization: string
  role: string
  start_date: string
  end_date: string | null
  is_current: boolean
  content_md: string
  tags: string[]
}

export type ExperiencePayload = Omit<Experience, 'id'>

export interface ThemeConfig {
  primaryColor: string
  fontSizeScale: 'compact' | 'normal' | 'relaxed'
  pageMarginMm: number
}

export interface MergedResumeItem {
  item_id: number
  experience_id: number
  category: ExperienceCategory
  sort_order: number
  display_title: string
  display_content_md: string
  organization: string
  role: string
  start_date: string
  end_date: string | null
  is_current: boolean
  tags: string[]
  is_overridden: boolean
}

export interface ResumeDetail {
  resume_id: number
  resume_title: string
  job_category: string
  template_id: 'classic' | 'modern' | 'sidebar' | string
  theme_config: ThemeConfig
  profile: UserProfile
  section_order: ExperienceCategory[]
  sections: Record<ExperienceCategory, MergedResumeItem[]>
}

export interface ResumeSummary {
  id: number
  title: string
  job_category: string
  template_id: string
  item_count: number
  updated_at: string
}

export interface RedactionRule {
  id: number
  name: string
  pattern: string
  replacement: string
  match_type: 'exact' | 'regex'
  enabled: boolean
}

export type RedactionRulePayload = Omit<RedactionRule, 'id'>
