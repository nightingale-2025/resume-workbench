import type { JobPosting, JobStatus } from '../types/job'

export const statuses: Record<JobStatus, string> = {
  inbox: '待评估',
  shortlisted: '重点关注',
  tailored: '已定制',
  archived: '已归档',
}
export const platforms: Record<string, string> = {
  zhipin: 'BOSS 直聘',
  boss: 'BOSS 直聘',
  liepin: '猎聘',
  zhaopin: '智联招聘',
  '51job': '前程无忧',
  manual: '手动录入',
  offline_demo: '示例岗位',
}
export const palette = ['#4169f6', '#31c2ae', '#9275f7', '#ffae55', '#64c1f4', '#ef779c', '#64748b']
export type Dimension = 'job_category' | 'city' | 'source_platform' | 'salary' | 'skill'
const nonSkill =
  /^(?:学历不限|经验不限|不限|应届生?|实习生?|大专|本科|硕士|博士|中专|高中|研究生|专科|学士|MBA|\d+(?:[-~至]\d+)?(?:年|个月|天\/周)(?:以上|以内|以下)?|.*相关专业)$/
export function labels(j: JobPosting, by: Dimension): string[] {
  if (by === 'skill')
    return [...new Set(j.extracted_skills)].filter((tag) => !nonSkill.test(tag.trim()))
  if (by === 'salary') {
    const k = j.salary_min_k
    if (/天|日薪|小时|时薪/.test(j.salary_text)) return ['日薪 / 时薪']
    return [
      k == null
        ? '未注明'
        : k < 10
          ? '10K 以下'
          : k < 15
            ? '10–14K'
            : k < 20
              ? '15–19K'
              : k < 30
                ? '20–29K'
                : '30K 及以上',
    ]
  }
  return [
    by === 'source_platform' ? platforms[j.source_platform] || j.source_platform : j[by] || '未注明',
  ]
}
export function buckets(rows: JobPosting[], by: Dimension) {
  const counts = new Map<string, number>()
  for (const j of rows)
    for (const label of labels(j, by)) counts.set(label, (counts.get(label) || 0) + 1)
  return [...counts].map(([label, count]) => ({ label, count })).sort((a, b) => b.count - a.count)
}
export function matchesJob(j: JobPosting, q: string) {
  return [j.title, j.company, j.city, j.notes, ...j.extracted_skills]
    .join(' ')
    .toLowerCase()
    .includes(q.trim().toLowerCase())
}
export function pageNumbers(page: number, pages: number) {
  const start = Math.max(1, Math.min(page - 2, pages - 4))
  return Array.from({ length: Math.min(5, pages) }, (_, i) => i + start)
}
