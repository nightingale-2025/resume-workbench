import { describe, expect, it } from 'vitest'
import type { Experience, RedactionRule, ResumeDetail } from '../types/resume'
import {
  buildRedactedArchivePayload,
  buildRedactedGapPayload,
  redactPlainTextLocally,
} from './gapRedaction'

const sampleResume: ResumeDetail = {
  resume_id: 1,
  resume_title: '安全研发简历',
  job_category: '安全研发',
  template_id: 'modern',
  theme_config: { primaryColor: '#2563eb', fontSizeScale: 'normal', pageMarginMm: 14 },
  profile: {
    name: '林清风',
    phone: '13800138000',
    email: 'linqf@jnu.edu.cn',
    location: '广州',
    links: [{ label: 'GitHub', url: 'https://github.com/linqf-sec' }],
    summary: '暨南大学网安学生',
  },
  section_order: ['project'],
  sections: {
    education: [],
    internship: [],
    project: [
      {
        item_id: 1,
        experience_id: 10,
        category: 'project',
        sort_order: 0,
        display_title: 'Orion-2026 隐私网关',
        display_content_md: '- 联系 linqf@jnu.edu.cn 或查看 https://demo.example.org',
        override_title: null,
        override_content_md: null,
        organization: '暨南大学',
        role: '后端',
        start_date: '2026-09',
        end_date: null,
        is_current: true,
        tags: ['Python', 'FastAPI'],
        is_overridden: false,
      },
    ],
    research: [],
    award: [],
    skill: [],
  },
}

const sampleExperiences: Experience[] = [
  {
    id: 10,
    category: 'project',
    title: 'Orion-2026 隐私网关',
    organization: '暨南大学',
    role: '后端',
    start_date: '2026-09',
    end_date: null,
    is_current: true,
    content_md: '- FastAPI 服务',
    tags: ['Python', 'FastAPI'],
  },
  {
    id: 11,
    category: 'project',
    title: '林清风的流量分析器 https://secret.example.com',
    organization: '暨南大学',
    role: '开发',
    start_date: '2026-03',
    end_date: '2026-06',
    is_current: false,
    content_md: '- SQL注入检测',
    tags: ['Web安全', 'SQL注入'],
  },
]

const customRules: RedactionRule[] = [
  {
    id: 1,
    name: '高校脱敏',
    pattern: '暨南大学',
    replacement: '[某高校]',
    match_type: 'exact',
    enabled: true,
  },
  {
    id: 2,
    name: '代号脱敏',
    pattern: 'Orion-\\d{4}',
    replacement: '[内部项目]',
    match_type: 'regex',
    enabled: true,
  },
]

describe('buildRedactedGapPayload (前端第一道隐私门禁)', () => {
  it('发送至差距诊断前彻底脱敏简历与母库摘要且零 PII 残留', () => {
    const out = buildRedactedGapPayload(sampleResume, sampleExperiences, customRules)
    expect(out.hasUnredactedPii).toBe(false)
    expect(out.residualPiiTypes).toEqual([])
    expect(out.totalHits).toBeGreaterThan(5)

    for (const sensitive of [
      '林清风',
      '13800138000',
      'linqf@jnu.edu.cn',
      'https://github.com/linqf-sec',
      'https://demo.example.org',
      'https://secret.example.com',
      '暨南大学',
      'Orion-2026',
    ]) {
      expect(out.redactedResumeMarkdown).not.toContain(sensitive)
      expect(out.redactedPoolSummary).not.toContain(sensitive)
    }

    expect(out.redactedPoolSummary).toContain('Web安全')
    expect(out.redactedPoolSummary).toContain('SQL注入')
  })

  it('上传简历纯文本本地脱敏与直接基于经历档案脱敏均零 PII 残留', () => {
    const rawUploaded =
      '姓名：林清风\n手机：13800138000\n邮箱：linqf@jnu.edu.cn\n' +
      '学校：暨南大学\n项目：Orion-2026 后端服务 https://github.com/linqf-sec\n技术：Python FastAPI'
    const safePlain = redactPlainTextLocally(rawUploaded, sampleResume.profile, customRules)
    expect(safePlain.hasUnredactedPii).toBe(false)
    expect(safePlain.redactedText).not.toContain('林清风')
    expect(safePlain.redactedText).not.toContain('13800138000')
    expect(safePlain.redactedText).not.toContain('linqf@jnu.edu.cn')
    expect(safePlain.redactedText).not.toContain('暨南大学')
    expect(safePlain.redactedText).toContain('FastAPI')

    const archive = buildRedactedArchivePayload(
      sampleResume.profile,
      sampleExperiences,
      customRules
    )
    expect(archive.hasUnredactedPii).toBe(false)
    expect(archive.redactedResumeMarkdown).not.toContain('林清风')
    expect(archive.redactedResumeMarkdown).toContain('Web安全')
  })

  it('内置脱敏自动识别无协议个人主页链接与学号标签，且不误伤 Node.js / v1.2.0 等技术名词', () => {
    const emptyProfile = {
      name: '',
      phone: '',
      email: '',
      location: '',
      links: [],
      summary: '',
    }
    const rawText = [
      '姓名：林清风',
      '学号：2024102080',
      'GitHub：github.com/nightingale-2025/dsh-butian-plugin',
      '补天主页：butian.net/WhiteHat/d/123456',
      '技术栈：Node.js、Vue.js、FastAPI v1.2.0、Python',
    ].join('\n')

    const res = redactPlainTextLocally(rawText, emptyProfile, [])
    expect(res.hasUnredactedPii).toBe(false)
    expect(res.redactedText).not.toContain('2024102080')
    expect(res.redactedText).not.toContain('github.com/nightingale-2025')
    expect(res.redactedText).not.toContain('butian.net/WhiteHat')
    expect(res.redactedText).not.toContain('林清风')
    expect(res.redactedText).toContain('Node.js')
    expect(res.redactedText).toContain('Vue.js')
    expect(res.redactedText).toContain('v1.2.0')
  })
})

describe('上传、经历和历史提示词脱敏', () => {
  it('遮盖教师、项目编号、战队及在技能标签中重复的裸词，保留正常技术名词', () => {
    const raw = '指导教师：王小明，项目负责人，编号 AB98765，原 Atlas42 战队，项目使用 Python 和 Node.js'
    const data = [{ ...sampleExperiences[0], organization: raw, tags: ['Atlas42', 'AB98765', '王小明'] }]
    const archive = buildRedactedArchivePayload(sampleResume.profile, data, [])
    const repeated = raw + '\n标签：Atlas42、AB98765、王小明'
    const copy = redactPlainTextLocally(repeated, sampleResume.profile, [])
    expect(copy.hasUnredactedPii).toBe(false)
    expect(archive.hasUnredactedPii).toBe(false)
    for (const text of [archive.redactedResumeMarkdown, archive.redactedPoolSummary, copy.redactedText]) {
      expect(text).not.toMatch(/王小明|AB98765|Atlas42/)
    }
    expect(copy.redactedText).toContain('Python 和 Node.js')
    expect(redactPlainTextLocally(copy.redactedText, sampleResume.profile, []).redactedText)
      .toBe(copy.redactedText)
  })

  it('允许既有自定义占位符，保留没有敏感内容的原文', () => {
    const safe = '原 [某安全战队]，参与 Python 后端开发，导师制培养'
    expect(redactPlainTextLocally(safe, sampleResume.profile, []).redactedText).toBe(safe)
  })

  it('精确遮盖中文队名且不吞噬前置句子，不误伤普通错误编号与团队协作描述', () => {
    const emptyProfile = {
      name: '',
      phone: '',
      email: '',
      location: '',
      links: [],
      summary: '',
    }
    const text = '原 C1pherX 战队成员，希望在合并后的暨安战队平台上学习；处理错误编号 404 与团队和战队合作'
    const res = redactPlainTextLocally(text, emptyProfile, [])
    expect(res.hasUnredactedPii).toBe(false)
    expect(res.redactedText).not.toContain('C1pherX')
    expect(res.redactedText).not.toContain('暨安')
    expect(res.redactedText).toContain('希望在合并后的[战队]平台上学习')
    expect(res.redactedText).toContain('错误编号 404')
    expect(res.redactedText).toContain('团队和战队合作')
  })
})
