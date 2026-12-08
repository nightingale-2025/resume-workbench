import { describe, expect, it } from 'vitest'
import { runLocalRedaction } from './redactionEngine'
import type { ResumeDetail } from '../types/resume'

function makeSampleResume(contentMd: string): ResumeDetail {
  return {
    resume_id: 1,
    resume_title: '2026秋招-安全研发',
    job_category: '安全研发',
    template_id: 'modern',
    theme_config: { primaryColor: '#1d4ed8', fontSizeScale: 'normal', pageMarginMm: 14 },
    profile: {
      name: '林清风',
      phone: '13800138000',
      email: 'linqf@jnu.edu.cn',
      location: '广州',
      links: [{ label: 'GitHub', url: 'https://github.com/linqf-sec' }],
      summary: '暨南大学学生，身份证号 44010620040512341X。',
    },
    section_order: ['project'],
    sections: {
      education: [],
      internship: [],
      research: [],
      award: [],
      skill: [],
      project: [
        {
          item_id: 1,
          experience_id: 1,
          category: 'project',
          sort_order: 0,
          display_title: 'Resume Workbench',
          display_content_md: contentMd,
          override_title: null,
          override_content_md: null,
          organization: '暨南大学',
          role: '全栈开发',
          start_date: '2026-09',
          end_date: '2026-12',
          is_current: false,
          tags: ['Vue3', 'FastAPI'],
          is_overridden: false,
        },
      ],
    },
  }
}

describe('前端本地隐私脱敏管道 (redactionEngine)', () => {
  it('替换演示数据中的已知个人信息、内置模式和词典匹配项', () => {
    const resume = makeSampleResume('- 负责 Orion-2026 引擎，仓库地址：https://demo.org/app，欢迎访问。')
    const result = runLocalRedaction(resume, {
      enableProfilePii: true,
      enableBuiltinPhone: true,
      enableBuiltinEmail: true,
      enableBuiltinIdCard: true,
      enableBuiltinUrl: true,
      customRules: [
        {
          id: 1,
          name: '高校',
          pattern: '暨南大学',
          replacement: '[某双一流高校]',
          match_type: 'exact',
          enabled: true,
        },
        {
          id: 2,
          name: '代号',
          pattern: 'Orion-\\d{4}',
          replacement: '[内部项目代号]',
          match_type: 'regex',
          enabled: true,
        },
      ],
      promptPresetId: 'security_audit',
    })

    expect(result.hasUnredactedPii).toBe(false)
    expect(result.residualPiiTypes).toEqual([])
    expect(result.redactedMarkdown).not.toContain('林清风')
    expect(result.redactedMarkdown).not.toContain('13800138000')
    expect(result.redactedMarkdown).not.toContain('暨南大学')
    expect(result.redactedMarkdown).not.toContain('Orion-2026')
    expect(result.redactedMarkdown).toContain('[个人链接]，欢迎访问。')
    expect(result.exportPayload).toContain('网络安全技术专家')
    expect(result.totalHits).toBeGreaterThanOrEqual(8)
  })

  it('关闭内置正则时可正确检出残留敏感信息', () => {
    const resume = makeSampleResume('- 备用电话 13911112222')
    const result = runLocalRedaction(resume, {
      enableProfilePii: false,
      enableBuiltinPhone: false,
      enableBuiltinEmail: false,
      enableBuiltinIdCard: false,
      enableBuiltinUrl: false,
      customRules: [],
    })

    expect(result.totalHits).toBe(0)
    expect(result.hasUnredactedPii).toBe(true)
  })

  it('关闭显式替换后，复制检查仍报告姓名及内置正则未覆盖的个人电话', () => {
    const resume = makeSampleResume('一段公开项目描述')
    resume.profile.phone = '+1 202 555 0100'
    const result = runLocalRedaction(resume, {
      enableProfilePii: false, enableBuiltinPhone: true, enableBuiltinEmail: true,
      enableBuiltinIdCard: true, enableBuiltinUrl: true, customRules: [],
    })
    expect(result.exportPayload).toContain(resume.profile.name)
    expect(result.hasUnredactedPii).toBe(true)
    expect(result.residualPiiTypes.sort()).toEqual(['姓名', '手机号'])
  })
})
