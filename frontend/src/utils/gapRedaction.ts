import {
  ALL_CATEGORIES,
  type Experience,
  type ExperienceCategory,
  type MergedResumeItem,
  type RedactionRule,
  type ResumeDetail,
  type UserProfile,
} from '../types/resume'
import {
  auditUnredactedPii,
  contextRules,
  LocalRedactionPipeline,
  renderResumeToMarkdown,
  runLocalRedaction,
} from './redactionEngine'

export interface PreparedRedactedGapPayload {
  redactedResumeMarkdown: string
  redactedPoolSummary: string
  totalHits: number
  hasUnredactedPii: boolean
  residualPiiTypes: string[]
}

export interface RedactedPlainTextResult {
  redactedText: string
  totalHits: number
  hasUnredactedPii: boolean
  residualPiiTypes: string[]
}

const DEFAULT_REDACTION_SWITCHES = {
  enableProfilePii: true,
  enableBuiltinPhone: true,
  enableBuiltinEmail: true,
  enableBuiltinIdCard: true,
  enableBuiltinUrl: true,
}

/**
 * 纯浏览器本地明文脱敏（用于上传简历文本送往 AI 提取经历与关键词之前）。
 */
export function redactPlainTextLocally(
  rawText: string,
  profile: UserProfile,
  customRules: RedactionRule[]
): RedactedPlainTextResult {
  const res = LocalRedactionPipeline.buildDefault(profile, {
    ...DEFAULT_REDACTION_SWITCHES,
    customRules: [...customRules, ...contextRules(rawText)],
  }).executeText(rawText, profile)
  return {
    redactedText: res.redactedMarkdown.trim(),
    totalHits: res.totalHits,
    hasUnredactedPii: res.hasUnredactedPii,
    residualPiiTypes: res.residualPiiTypes,
  }
}

/**
 * 直接基于经历档案（无需手工拖拽简历版本）构建已完成本地脱敏的差距分析载荷。
 */
export function buildRedactedArchivePayload(
  profile: UserProfile,
  experiences: Experience[],
  customRules: RedactionRule[]
): PreparedRedactedGapPayload {
  const sections: Record<ExperienceCategory, MergedResumeItem[]> = {
    education: [],
    internship: [],
    project: [],
    research: [],
    award: [],
    skill: [],
  }
  experiences.forEach((exp, idx) => {
    const tagLine = exp.tags.length > 0 ? `\n- 技能标签：${exp.tags.join('、')}` : ''
    sections[exp.category].push({
      item_id: exp.id,
      experience_id: exp.id,
      category: exp.category,
      sort_order: idx,
      display_title: exp.title,
      display_content_md: `${exp.content_md || ''}${tagLine}`.trim(),
      override_title: null,
      override_content_md: null,
      organization: exp.organization,
      role: exp.role,
      start_date: exp.start_date,
      end_date: exp.end_date,
      is_current: exp.is_current,
      tags: exp.tags,
      is_overridden: false,
    })
  })

  const synthetic: ResumeDetail = {
    resume_id: 0,
    resume_title: '我的经历档案',
    job_category: '个人求职',
    template_id: 'capsule',
    theme_config: { primaryColor: '#2563eb', fontSizeScale: 'normal', pageMarginMm: 14 },
    profile,
    section_order: ALL_CATEGORIES,
    sections,
  }
  return buildRedactedGapPayload(synthetic, experiences, customRules)
}

/**
 * 第一道隐私门禁（纯浏览器本地执行）：
 * 在调用 M8 岗位差距诊断接口前，对当前简历与经历母库摘要执行完整 M6 三阶段脱敏与零残留审计。
 */
export function buildRedactedGapPayload(
  resume: ResumeDetail,
  experiences: Experience[],
  customRules: RedactionRule[]
): PreparedRedactedGapPayload {
  const rawPoolLines = experiences.map((exp) => {
    const tagsText = exp.tags.length > 0 ? ` [${exp.tags.join(', ')}]` : ''
    return `- (${exp.category}) ${exp.title}${tagsText}`
  })
  const rawPoolText = rawPoolLines.join('\n')

  const rawDocument = renderResumeToMarkdown(resume) + '\n' + rawPoolText
  const options = {
    ...DEFAULT_REDACTION_SWITCHES,
    customRules: [...customRules, ...contextRules(rawDocument)],
    promptPresetId: 'none',
  }
  const resumeResult = runLocalRedaction(resume, options)
  const poolResult = LocalRedactionPipeline.buildDefault(resume.profile, options).executeText(
    rawPoolText,
    resume.profile
  )

  const combinedText = `${resumeResult.redactedMarkdown}\n${poolResult.redactedMarkdown}`
  const residualTypes = new Set<string>([
    ...resumeResult.residualPiiTypes,
    ...poolResult.residualPiiTypes,
  ])
  const hasResidual =
    resumeResult.hasUnredactedPii ||
    poolResult.hasUnredactedPii ||
    auditUnredactedPii(combinedText, resume.profile, customRules)

  return {
    redactedResumeMarkdown: resumeResult.redactedMarkdown,
    redactedPoolSummary: rawPoolText ? poolResult.redactedMarkdown : '',
    totalHits: resumeResult.totalHits + poolResult.totalHits,
    hasUnredactedPii: hasResidual,
    residualPiiTypes: [...residualTypes],
  }
}
