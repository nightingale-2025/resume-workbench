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

export interface RawMatch {
  ruleName: string
  original: string
  replacement: string
  start: number
  end: number
  priority: number
}

export type BuiltinPiiType =
  | 'phone'
  | 'email'
  | 'idCard'
  | 'url'
  | 'bareUrl'
  | 'studentId'
  | 'supervisor'
  | 'projectId'
  | 'teamName'
  | 'labeledName'

const BUILTIN_PATTERNS: Record<
  BuiltinPiiType,
  { label: string; name: string; regex: RegExp; replacement: string }
> = {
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
  bareUrl: {
    label: '无协议链接',
    name: '内置-无协议链接',
    regex:
      /(?<![A-Za-z0-9@/_.-])(?:(?:[A-Za-z0-9-]+\.)+(?:com|cn|net|org|io|me|dev|site)\/[A-Za-z0-9._~:/?#[\]@!$&'()*+,;=%-]+(?<![.,;:!?)])|www\.(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:\/[A-Za-z0-9._~:/?#[\]@!$&'()*+,;=%-]+)?(?<![.,;:!?)]))/g,
    replacement: '[个人链接]',
  },
  studentId: {
    label: '学号/工号',
    name: '内置-学号工号',
    regex: /(?:学号|工号|考号|准考证号)\s*[:：]\s*[A-Za-z0-9_-]{4,24}/g,
    replacement: '[学号]',
  },
  supervisor: {
    label: '指导教师或联系人',
    name: '内置-指导教师或联系人',
    regex: /(?:指导教师|指导老师|导师|联系人)(?:姓名)?[ \t]*[:：][ \t]*([\u4e00-\u9fff·]{2,12}|[A-Za-z][A-Za-z. -]{1,60})/g,
    replacement: '[联系人]',
  },
  projectId: {
    label: '项目编号',
    name: '内置-项目编号',
    regex:
      /(?:(?:(?:项目|课题|立项)编号|项目代码|项目号)[ \t]*[:：]?[ \t]*([A-Za-z0-9][A-Za-z0-9_-]{2,63})|(?<![\u4e00-\u9fff])编号[ \t]*[:：]?[ \t]*([A-Za-z][A-Za-z0-9_-]{2,63}))/g,
    replacement: '[项目编号]',
  },
  teamName: {
    label: '战队名称',
    name: '内置-战队名称',
    regex:
      /(?:战队(?:名称|名)?[ \t]*[:：][ \t]*([A-Za-z0-9_.\-\u4e00-\u9fff]{2,32})|(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{1,31})[ \t]*战队|(?:^|(?<=[^\u4e00-\u9fff])|(?<=[原的后入于]))(?!安全|网络|攻防|核心|技术|红蓝|专业|团队|个人|高校|学校|校园|比赛|竞赛|官方|平台|成员|队友)((?:(?![的和与及或在是了为把被对从将向于某])[\u4e00-\u9fff]){2,4})[ \t]*战队)/g,
    replacement: '[战队]',
  },
  labeledName: {
    label: '显式姓名标签',
    name: '内置-显式姓名标签',
    regex: /(?:姓名|真实姓名)\s*[:：]\s*[\u4e00-\u9fa5·]{2,6}/g,
    replacement: '[候选人姓名]',
  },
}

// 从带标签的原文提取本次文档的临时词，覆盖标题、技能标签等位置的同名裸词。
export function contextRules(text: string): RedactionRule[] {
  const entries = new Map<string, RedactionRule>()
  for (const type of ['supervisor', 'projectId', 'teamName'] as const) {
    const { regex, label, replacement } = BUILTIN_PATTERNS[type]
    for (const hit of text.matchAll(regex)) {
      const pattern = hit.slice(1).find(Boolean)?.trim()
      if (!pattern || replacement.includes(pattern)) continue
      entries.set(pattern, {
        id: -entries.size - 1, name: label, pattern, replacement, match_type: 'exact', enabled: true,
      })
    }
  }
  return [...entries.values()]
}

function escapeRegExp(literal: string): string {
  return literal.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function scanRegex(
  text: string,
  regex: RegExp,
  ruleName: string,
  replacement: string,
  priority: number
): RawMatch[] {
  const hits: RawMatch[] = []
  const cloned = new RegExp(
    regex.source,
    regex.flags.includes('g') ? regex.flags : `${regex.flags}g`
  )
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
      label: '主页链接',
      literal: url.trim(),
      replacement: '[个人链接]',
    })),
  ]
    .filter((field) => field.literal)
    .sort((a, b) => b.literal.length - a.literal.length)
}

function residualPiiTypes(
  text: string,
  fields: ReturnType<typeof profilePiiFields>,
  customRules: RedactionRule[] = []
) {
  const labels = new Set<string>()
  for (const { label, literal } of fields) {
    if (text.includes(literal)) labels.add(label)
  }
  for (const { label, regex } of Object.values(BUILTIN_PATTERNS)) {
    if (new RegExp(regex.source).test(text)) labels.add(label)
  }
  for (const rule of customRules) {
    if (!rule.enabled || !rule.pattern.trim()) continue
    try {
      const regex =
        rule.match_type === 'exact'
          ? new RegExp(escapeRegExp(rule.pattern))
          : new RegExp(rule.pattern)
      if (regex.test(rule.replacement)) continue
      if (regex.test(text)) labels.add(`自定义-${rule.name}`)
    } catch {
      continue
    }
  }
  return [...labels]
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

/** 策略模式抽象接口（与实验 5 类图及后端 RedactionRuleStrategy 保持一致）。 */
export interface RedactionRuleStrategy {
  readonly ruleName: string
  readonly priority: number
  readonly enabled: boolean
  scan(text: string): RawMatch[]
}

/** 阶段 1 策略：个人基础信息显式 PII 替换（按词长降序优先）。 */
export class ProfilePiiRule implements RedactionRuleStrategy {
  readonly ruleName = '基础信息显式PII'
  readonly priority = 10
  readonly enabled: boolean
  private readonly fields: ReturnType<typeof profilePiiFields>

  constructor(profile: UserProfile, enabled = true) {
    this.fields = profilePiiFields(profile)
    this.enabled = enabled
  }

  scan(text: string): RawMatch[] {
    if (!this.enabled) return []
    const hits: RawMatch[] = []
    for (const pair of this.fields) {
      hits.push(
        ...scanRegex(
          text,
          new RegExp(escapeRegExp(pair.literal), 'g'),
          `基础信息-${pair.label}`,
          pair.replacement,
          this.priority
        )
      )
    }
    return hits
  }
}

/** 阶段 2 策略：内置常见 PII 正则规则。 */
export class BuiltinRegexRule implements RedactionRuleStrategy {
  readonly ruleName: string
  readonly priority = 20
  readonly enabled: boolean
  private readonly regex: RegExp
  private readonly replacement: string

  constructor(type: BuiltinPiiType, enabled = true) {
    const spec = BUILTIN_PATTERNS[type]
    this.ruleName = spec.name
    this.regex = spec.regex
    this.replacement = spec.replacement
    this.enabled = enabled
  }

  scan(text: string): RawMatch[] {
    if (!this.enabled) return []
    return scanRegex(text, this.regex, this.ruleName, this.replacement, this.priority)
  }
}

/** 阶段 3 策略：用户自定义敏感词典与社区规则包（单条异常隔离）。 */
export class CustomDictRule implements RedactionRuleStrategy {
  readonly ruleName: string
  readonly priority: number
  readonly enabled: boolean
  private readonly pattern: string
  private readonly replacement: string
  private readonly matchType: 'exact' | 'regex'

  constructor(rule: RedactionRule) {
    this.ruleName = `自定义-${rule.name}`
    this.pattern = rule.pattern
    this.replacement = rule.replacement
    this.matchType = rule.match_type
    this.priority = rule.match_type === 'exact' ? 30 : 40
    this.enabled = rule.enabled && Boolean(rule.pattern.trim())
  }

  scan(text: string): RawMatch[] {
    if (!this.enabled) return []
    try {
      const regex =
        this.matchType === 'exact'
          ? new RegExp(escapeRegExp(this.pattern), 'g')
          : new RegExp(this.pattern, 'g')
      return scanRegex(text, regex, this.ruleName, this.replacement, this.priority)
    } catch {
      return []
    }
  }
}

/** 纯浏览器本地三阶段脱敏管道（聚合策略链，工厂方法 buildDefault 装配）。 */
export class LocalRedactionPipeline {
  private readonly strategies: RedactionRuleStrategy[] = []
  private readonly auditCustomRules: RedactionRule[] = []

  registerStrategy(strategy: RedactionRuleStrategy): this {
    this.strategies.push(strategy)
    return this
  }

  static buildDefault(profile: UserProfile, options: RedactionOptions): LocalRedactionPipeline {
    const pipeline = new LocalRedactionPipeline()
    pipeline.registerStrategy(new ProfilePiiRule(profile, options.enableProfilePii))

    const builtinSwitches: Array<[BuiltinPiiType, boolean]> = [
      ['phone', options.enableBuiltinPhone],
      ['email', options.enableBuiltinEmail],
      ['idCard', options.enableBuiltinIdCard],
      ['studentId', options.enableBuiltinIdCard],
      ['supervisor', options.enableProfilePii],
      ['projectId', options.enableProfilePii],
      ['teamName', options.enableProfilePii],
      ['labeledName', options.enableProfilePii],
      ['url', options.enableBuiltinUrl],
      ['bareUrl', options.enableBuiltinUrl],
    ]
    for (const [type, enabled] of builtinSwitches) {
      pipeline.registerStrategy(new BuiltinRegexRule(type, enabled))
    }

    const sortedCustom = [...options.customRules].sort((a, b) => {
      if (a.match_type !== b.match_type) return a.match_type === 'exact' ? -1 : 1
      return b.pattern.length - a.pattern.length
    })
    for (const rule of sortedCustom) {
      pipeline.registerStrategy(new CustomDictRule(rule))
      pipeline.auditCustomRules.push(rule)
    }
    return pipeline
  }

  execute(resume: ResumeDetail, promptPresetId?: string): RedactionResult {
    return this.executeText(renderResumeToMarkdown(resume), resume.profile, promptPresetId)
  }

  executeText(originalMarkdown: string, profile: UserProfile, promptPresetId?: string): RedactionResult {
    const candidates: RawMatch[] = []
    for (const strategy of this.strategies) {
      if (strategy.enabled) {
        candidates.push(...strategy.scan(originalMarkdown))
      }
    }

    const accepted = mergeNonOverlapping(candidates)
    const { originalSegments, redactedSegments, matches } = buildDiffSegments(
      originalMarkdown,
      accepted
    )
    const redactedMarkdown = redactedSegments.map((s) => s.text).join('')
    const preset = AI_PROMPT_PRESETS.find((p) => p.id === promptPresetId)
    const exportPayload = `${preset?.prefix || ''}${redactedMarkdown}`
    const residualTypes = residualPiiTypes(
      exportPayload,
      profilePiiFields(profile),
      this.auditCustomRules
    )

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
}

function buildDiffSegments(originalMarkdown: string, accepted: RawMatch[]) {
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

  return { originalSegments, redactedSegments, matches }
}

export function auditUnredactedPii(
  text: string,
  profile?: UserProfile,
  customRules: RedactionRule[] = []
): boolean {
  return residualPiiTypes(text, profile ? profilePiiFields(profile) : [], customRules).length > 0
}

/**
 * 纯浏览器本地隐私脱敏管道入口（M6）——零外部网络传输。
 */
export function runLocalRedaction(
  resume: ResumeDetail,
  options: RedactionOptions
): RedactionResult {
  return LocalRedactionPipeline.buildDefault(resume.profile, options).execute(
    resume,
    options.promptPresetId
  )
}
