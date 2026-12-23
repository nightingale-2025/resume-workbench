import { describe, expect, it } from 'vitest'
import { optionalInteger } from './jobFilters'

describe('薪资和年限输入', () => {
  it('数字、空值及应届选项分别处理', () => {
    expect(optionalInteger(5, '月薪', 500)).toBe(5)
    expect(optionalInteger(0, '年限', 30)).toBe(0)
    expect(optionalInteger('0', '年限', 30)).toBe(0)
    expect(optionalInteger('  ', '年限', 30)).toBeNull()
    expect(optionalInteger('', '月薪', 500)).toBeNull()
  })
  it('在发起采集前提示无效条件', () => {
    for (const value of [-1, 1.5, 31, '无效']) {
      expect(() => optionalInteger(value, '年限', 30)).toThrow('年限')
    }
  })
})
