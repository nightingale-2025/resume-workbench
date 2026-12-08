export type ExperienceCategory =
  | 'education'
  | 'internship'
  | 'project'
  | 'research'
  | 'award'
  | 'skill'

export const CATEGORY_META: Record<
  ExperienceCategory,
  { label: string; enLabel: string; color: string; badgeClass: string }
> = {
  education: {
    label: '教育背景',
    enLabel: 'Education',
    color: '#2563eb',
    badgeClass: 'bg-blue-50 text-blue-700 border-blue-200',
  },
  internship: {
    label: '实习经历',
    enLabel: 'Internship',
    color: '#059669',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  project: {
    label: '项目经历',
    enLabel: 'Projects',
    color: '#d97706',
    badgeClass: 'bg-amber-50 text-amber-700 border-amber-200',
  },
  research: {
    label: '科研与论文',
    enLabel: 'Research',
    color: '#7c3aed',
    badgeClass: 'bg-violet-50 text-violet-700 border-violet-200',
  },
  award: {
    label: '荣誉奖项',
    enLabel: 'Honors & Awards',
    color: '#e11d48',
    badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
  },
  skill: {
    label: '专业技能',
    enLabel: 'Skills',
    color: '#0284c7',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
  },
}

export const ALL_CATEGORIES: ExperienceCategory[] = [
  'education',
  'internship',
  'project',
  'research',
  'award',
  'skill',
]

export type TemplateId = 'capsule' | 'ribbon' | 'classic' | 'modern' | 'sidebar' | 'stripe'

export interface TemplatePresetMeta {
  id: TemplateId
  name: string
  desc: string
  defaultColor: string
  accentColor?: string
  badge: string
}

export const RESUME_TEMPLATES: TemplatePresetMeta[] = [
  {
    id: 'capsule',
    name: '胶囊蓝灰经典',
    desc: '左上大圆角求职横幅 + 左侧引导线 + 胶囊板块标签',
    defaultColor: '#546e8f',
    badge: '通用稳妥',
  },
  {
    id: 'ribbon',
    name: '折角蓝金商务',
    desc: '蓝金双色斜切顶栏 + 折角梯形板块条，层次感强',
    defaultColor: '#3a5d6c',
    accentColor: '#b78f56',
    badge: '商务干练',
  },
  {
    id: 'classic',
    name: '极简学院线条',
    desc: '深色顶底通栏 + <<< 符号标题，端庄清晰适合保研',
    defaultColor: '#1e3a5f',
    badge: '学术保研',
  },
  {
    id: 'modern',
    name: '深栏中英商务',
    desc: '深灰联系通栏 + 中英双语板块标题 + 主题色三列头',
    defaultColor: '#2563eb',
    badge: '技术热门',
  },
  {
    id: 'sidebar',
    name: '左竖条名片风',
    desc: '通高左侧主题色竖条 + 圆角姓名横幅 + 环形图标',
    defaultColor: '#4a6894',
    badge: '现代清爽',
  },
  {
    id: 'stripe',
    name: '双竖杠灰底条',
    desc: '顶栏双竖杠徽章 + 灰底通栏板块条，条理分明',
    defaultColor: '#1e3a5f',
    badge: '清爽规整',
  },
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
  avatar_data_url?: string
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
  showPhoto?: boolean
}

export interface MergedResumeItem {
  item_id: number
  experience_id: number
  category: ExperienceCategory
  sort_order: number
  display_title: string
  display_content_md: string
  override_title: string | null
  override_content_md: string | null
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
  template_id: TemplateId | string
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
