// Vue 数字框有值时返回 number，清空后返回空字符串。0 代表应届，不能按假值丢弃。
export function optionalInteger(value: string | number, label: string, max: number): number | null {
  if (typeof value === 'string' && !value.trim()) return null
  const number = Number(value)
  if (!Number.isInteger(number) || number < 0 || number > max) {
    throw new Error(`${label}请输入 0 到 ${max} 的整数`)
  }
  return number
}
