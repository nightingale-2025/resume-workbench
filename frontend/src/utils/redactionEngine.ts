import { CATEGORY_META, type RedactionRule, type ResumeDetail, type UserProfile } from '../types/resume'

export interface RedactionOptions {
  enableProfilePii: boolean
  enableBuiltinPhone: boolean
  enableBuiltinEmail: boolean
  enableBuiltinIdCard: boolean
  enableBuiltinUrl: boolean
  customRules: RedactionRule[]
  promptPresetId?: string
}

export interface RedactionMatch {
  ruleName: string
  original: string
  replacement: string
  startIndex: number
  endIndex: number
}

export interface DiffSegment {
  text: string
  highlighted: boolean
  ruleName?: string
}

export interface RedactionResult {
  originalMarkdown: string
  redactedMarkdown: string
  exportPayload: string
  totalHits: number
  matches: RedactionMatch[]
  originalSegments: DiffSegment[]
  redactedSegments: DiffSegment[]
  hasUnredactedPii: boolean
  residualPiiTypes: string[]
}

export const AI_PROMPT_PRESETS: Array<{ id: string; label: string; prefix: string }> = [
  { id: 'none', label: '仅导出纯净脱敏 Markdown', prefix: '' },
  {
    id: 'star_polish',
    label: 'STAR 法则量化润色（通用技术岗）',
    prefix:
      '你是一位资深技术面试官。以下是一份已完成本地隐私脱敏的个人简历，请在不杜撰数据的前提下，基于 STAR 法则指出表述薄弱之处并给出量化改写建议：\n\n',
  },
  {
    id: 'security_audit',
    label: '网络安全研发岗技术深度审阅',
    prefix:
      '你是一位网络安全技术专家。请审阅以下脱敏简历，评估其中安全项目描述的专业深度与架构清晰度，并给出面向网安研发岗位的优化建议：\n\n',
  },
  {
    id: 'jd_match',
    label: '目标岗位核心匹配度诊断',
    prefix:
      '你是一位职业规划顾问。请评估以下脱敏简历与目标岗位的匹配度，列出最突出的 3 个亮点与 3 处待强化短板：\n\n',
  },
  {
    id: 'concise_one_page',
    label: 'A4 一页纸篇幅精简压缩',
    prefix:
      '你是一位简历排版精简专家。以下脱敏简历略超出 A4 单页篇幅，请在保留核心量化成果的前提下给出可合并压缩的语句建议：\n\n',
  },
]

interface RawMatch {
  ruleName: string
  original: string
  replacement: string
  start: number
  end: number
  priority: number
}

const BUILTIN_PATTERNS = {
  phone: {
    label: '手机号',
    name: '内置-手机号',
    regex: /(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)/g,
    replacement: '[手机号]',
  },
  email: {
    label: '邮箱',
    name: '内置-电子邮箱',
    regex: /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g,
    replacement: '[电子邮箱]',
  },
  idCard: {
    label: '身份证号',
    name: '内置-身份证号',
    regex: /(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)/g,
    replacement: '[身份证号]',
  },
  url: {
    label: '主页链接',
    name: '内置-个人链接',
    regex: /https?:\/\/[A-Za-z0-9._~:/?#[\]@!$&'()*+,;=%-]+(?<![.,;:!?)])/g,
    replacement: '[个人链接]',
  },
}

function escapeRegExp(literal: string): string {
  return literal.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

export function renderResumeToMarkdown(resume: ResumeDetail): string {
  const lines: string[] = [
    `# ${resume.profile.name || '个人简历'}（${resume.job_category}）`,
    '',
  ]

  const contacts = [resume.profile.phone, resume.profile.email, resume.profile.location].filter(
    (x) => x && x.trim()
  )
  for (const link of resume.profile.links || []) {
    if (link.url.trim()) {
      contacts.push(`${link.label}: ${link.url}`)
    }
  }
  if (contacts.length > 0) {
    lines.push(contacts.join(' | '), '')
  }

  if (resume.profile.summary?.trim()) {
    lines.push('## 个人简介', resume.profile.summary.trim(), '')
  }

  for (const cat of resume.section_order) {
    const items = resume.sections[cat] || []
    if (items.length === 0) continue
    lines.push(`## ${CATEGORY_META[cat]?.label || cat}`, '')
    for (const item of items) {
      const endText = item.is_current ? '至今' : item.end_date || ''
      const duration = endText ? `${item.start_date} ~ ${endText}` : item.start_date
      const header = [item.display_title, item.organization, item.role].filter(Boolean).join(' · ')
      lines.push(`### ${header}（${duration}）`)
      if (item.display_content_md?.trim()) {
        lines.push(item.display_content_md.trim())
      }
      lines.push('')
    }
  }

  return `${lines.join('\n').trim()}\n`
}

function scanRegex(
  text: string,
  regex: RegExp,
  ruleName: string,
  replacement: string,
  priority: number
): RawMatch[] {
  const hits: RawMatch[] = []
  const cloned = new RegExp(regex.source, regex.flags.includes('g') ? regex.flags : `${regex.flags}g`)
  let match: RegExpExecArray | null
  while ((match = cloned.exec(text)) !== null) {
    if (match[0].length === 0) {
      cloned.lastIndex += 1
      continue
    }
    hits.push({
      ruleName,
      original: match[0],
      replacement,
      start: match.index,
      end: match.index + match[0].length,
      priority,
    })
  }
  return hits
}

function mergeNonOverlapping(candidates: RawMatch[]): RawMatch[] {
  const sorted = [...candidates].sort((a, b) => {
    if (a.start !== b.start) return a.start - b.start
    if (a.priority !== b.priority) return a.priority - b.priority
    return b.end - b.start - (a.end - a.start)
  })
  const accepted: RawMatch[] = []
  let lastEnd = -1
  for (const item of sorted) {
    if (item.start >= lastEnd) {
      accepted.push(item)
      lastEnd = item.end
    }
  }
  return accepted
}

function profilePiiFields(profile: UserProfile) {
  return [
    { label: '姓名', literal: profile.name.trim(), replacement: '[候选人姓名]' },
    { label: '手机号', literal: profile.phone.trim(), replacement: '[手机号]' },
    { label: '邮箱', literal: profile.email.trim(), replacement: '[电子邮箱]' },
    ...profile.links.map(({ url }) => ({
      label: '主页链接', literal: url.trim(), replacement: '[个人链接]',
    })),
  ].filter((field) => field.literal).sort((a, b) => b.literal.length - a.literal.length)
}

function residualPiiTypes(text: string, fields: ReturnType<typeof profilePiiFields>) {
  const labels = new Set<string>()
  for (const { label, literal } of fields) {
    if (text.includes(literal)) labels.add(label)
  }
  for (const { label, regex } of Object.values(BUILTIN_PATTERNS)) {
    if (new RegExp(regex.source).test(text)) labels.add(label)
  }
  return [...labels]
}

export function auditUnredactedPii(text: string, profile?: UserProfile): boolean {
  return residualPiiTypes(text, profile ? profilePiiFields(profile) : []).length > 0
}

/**
 * 纯浏览器本地隐私脱敏管道（M6）——零外部网络传输。
 */
export function runLocalRedaction(
  resume: ResumeDetail,
  options: RedactionOptions
): RedactionResult {
  const originalMarkdown = renderResumeToMarkdown(resume)
  const candidates: RawMatch[] = []
  const fields = profilePiiFields(resume.profile)

  // 阶段 1：基础信息显式 PII 源（按词长降序优先）
  if (options.enableProfilePii) {
    for (const pair of fields) {
      candidates.push(
        ...scanRegex(
          originalMarkdown,
          new RegExp(escapeRegExp(pair.literal), 'g'),
          `基础信息-${pair.label}`,
          pair.replacement,
          10
        )
      )
    }
  }

  // 阶段 2：内置正则脱敏规则
  if (options.enableBuiltinPhone) {
    candidates.push(
      ...scanRegex(
        originalMarkdown,
        BUILTIN_PATTERNS.phone.regex,
        BUILTIN_PATTERNS.phone.name,
        BUILTIN_PATTERNS.phone.replacement,
        20
      )
    )
  }
  if (options.enableBuiltinEmail) {
    candidates.push(
      ...scanRegex(
        originalMarkdown,
        BUILTIN_PATTERNS.email.regex,
        BUILTIN_PATTERNS.email.name,
        BUILTIN_PATTERNS.email.replacement,
        20
      )
    )
  }
  if (options.enableBuiltinIdCard) {
    candidates.push(
      ...scanRegex(
        originalMarkdown,
        BUILTIN_PATTERNS.idCard.regex,
        BUILTIN_PATTERNS.idCard.name,
        BUILTIN_PATTERNS.idCard.replacement,
        20
      )
    )
  }
  if (options.enableBuiltinUrl) {
    candidates.push(
      ...scanRegex(
        originalMarkdown,
        BUILTIN_PATTERNS.url.regex,
        BUILTIN_PATTERNS.url.name,
        BUILTIN_PATTERNS.url.replacement,
        20
      )
    )
  }

  // 阶段 3：用户自定义敏感词典与社区规则包（单条异常隔离）
  const activeCustom = options.customRules.filter((r) => r.enabled && r.pattern.trim())
  for (const rule of activeCustom) {
    try {
      const regex =
        rule.match_type === 'exact'
          ? new RegExp(escapeRegExp(rule.pattern), 'g')
          : new RegExp(rule.pattern, 'g')
      const priority = rule.match_type === 'exact' ? 30 : 40
      candidates.push(
        ...scanRegex(originalMarkdown, regex, `自定义-${rule.name}`, rule.replacement, priority)
      )
    } catch {
      // 忽略异常规则防止中断脱敏流程
    }
  }

  const accepted = mergeNonOverlapping(candidates)

  const originalSegments: DiffSegment[] = []
  const redactedSegments: DiffSegment[] = []
  const matches: RedactionMatch[] = []
  let cursor = 0

  for (const hit of accepted) {
    if (hit.start > cursor) {
      const plain = originalMarkdown.slice(cursor, hit.start)
      originalSegments.push({ text: plain, highlighted: false })
      redactedSegments.push({ text: plain, highlighted: false })
    }
    originalSegments.push({ text: hit.original, highlighted: true, ruleName: hit.ruleName })
    redactedSegments.push({ text: hit.replacement, highlighted: true, ruleName: hit.ruleName })
    matches.push({
      ruleName: hit.ruleName,
      original: hit.original,
      replacement: hit.replacement,
      startIndex: hit.start,
      endIndex: hit.end,
    })
    cursor = hit.end
  }

  if (cursor < originalMarkdown.length) {
    const tail = originalMarkdown.slice(cursor)
    originalSegments.push({ text: tail, highlighted: false })
    redactedSegments.push({ text: tail, highlighted: false })
  }

  const redactedMarkdown = redactedSegments.map((s) => s.text).join('')
  const preset = AI_PROMPT_PRESETS.find((p) => p.id === options.promptPresetId)
  const exportPayload = `${preset?.prefix || ''}${redactedMarkdown}`
  const residualTypes = residualPiiTypes(exportPayload, fields)

  return {
    originalMarkdown,
    redactedMarkdown,
    exportPayload,
    totalHits: matches.length,
    matches,
    originalSegments,
    redactedSegments,
    hasUnredactedPii: residualTypes.length > 0,
    residualPiiTypes: residualTypes,
  }
}
