import { describe, it, expect } from 'vitest'
import { pageNumbers, buckets, labels, matchesJob } from './workspace'
import type { JobPosting } from '../types/job'

const sample = {
  title: '研发岗',
  company: 'Example',
  notes: '周三面试',
  city: '广州',
  salary_text: '10-16K',
  salary_min_k: 10,
  extracted_skills: ['Python', '本科', '3-5年', '4天/周', 'Python', '云计算经验'],
} as JobPosting

describe('岗位库与概览', () => {
  it('分页窗口覆盖首尾和中间页', () => {
    expect(pageNumbers(1, 2)).toEqual([1, 2])
    expect(pageNumbers(5, 10)).toEqual([3, 4, 5, 6, 7])
    expect(pageNumbers(10, 10)).toEqual([6, 7, 8, 9, 10])
  })
  it('技能排行排除学历和工时，同一岗位相同标签只计一次', () => {
    const rows = [sample, { ...sample, extracted_skills: ['Python', '经验不限'] }]
    expect(buckets(rows, 'skill')).toEqual([
      { label: 'Python', count: 2 },
      { label: '云计算经验', count: 1 },
    ])
    for (const { label, count } of buckets(rows, 'skill')) {
      expect(rows.filter((j) => labels(j, 'skill').includes(label))).toHaveLength(count)
    }
  })
  it('月薪按下限分组，单独保留日薪和未知薪资', () => {
    expect(labels(sample, 'salary')).toEqual(['10–14K'])
    expect(labels({ ...sample, salary_text: '200元/天' }, 'salary')).toEqual(['日薪 / 时薪'])
    expect(labels({ ...sample, salary_min_k: null }, 'salary')).toEqual(['未注明'])
  })
  it('支持按备注、技能、公司和城市查找岗位', () => {
    for (const term of ['周三', 'python', ' EXAMPLE ', '广州'])
      expect(matchesJob(sample, term)).toBe(true)
    expect(matchesJob(sample, '不存在')).toBe(false)
  })
})
