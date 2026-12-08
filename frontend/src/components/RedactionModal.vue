<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { Check, Copy, Download, FileUp, Plus, ShieldCheck, ShieldAlert, Trash2, X } from 'lucide-vue-next'
import type { RedactionRule, RedactionRulePayload, ResumeDetail } from '../types/resume'
import { AI_PROMPT_PRESETS, runLocalRedaction } from '../utils/redactionEngine'

const props = defineProps<{
  open: boolean
  resume: ResumeDetail | null
  rules: RedactionRule[]
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'create-rule', payload: RedactionRulePayload): void
  (e: 'toggle-rule', rule: RedactionRule): void
  (e: 'delete-rule', id: number): void
  (e: 'import-community-pack', rules: RedactionRulePayload[]): void
}>()

const toggles = reactive({
  enableProfilePii: true,
  enableBuiltinPhone: true,
  enableBuiltinEmail: true,
  enableBuiltinIdCard: true,
  enableBuiltinUrl: true,
  promptPresetId: 'star_polish',
})

const newRule = reactive<RedactionRulePayload>({
  name: '',
  pattern: '',
  replacement: '',
  match_type: 'exact',
  enabled: true,
})

const copied = ref(false)
const copyFallbackRef = ref<HTMLTextAreaElement | null>(null)
const packInputRef = ref<HTMLInputElement | null>(null)
const packMessage = ref('')

const result = computed(() => {
  if (!props.resume) return null
  return runLocalRedaction(props.resume, {
    ...toggles,
    customRules: props.rules,
  })
})

function handleAddRule() {
  if (!newRule.name.trim() || !newRule.pattern.trim() || !newRule.replacement.trim()) return
  emit('create-rule', { ...newRule })
  newRule.name = ''
  newRule.pattern = ''
  newRule.replacement = ''
  newRule.match_type = 'exact'
}

function handleImportSampleCommunityPack() {
  packMessage.value = ''
  emit('import-community-pack', [
    {
      name: '高校实验室房间号',
      pattern: '番禺校区\\s*[A-Z]\\d{3}',
      replacement: '[某高校实验室]',
      match_type: 'regex',
      enabled: true,
    },
    {
      name: '常见学号(10位)',
      pattern: '(?<!\\d)202\\d{7}(?!\\d)',
      replacement: '[学号]',
      match_type: 'regex',
      enabled: true,
    },
  ])
}

function handleExportRulePack() {
  const payload = {
    pack_name: 'resume-workbench-community-rules',
    schema_version: '1.0',
    rules: props.rules.map(({ name, pattern, replacement, match_type, enabled }) => ({
      name,
      pattern,
      replacement,
      match_type,
      enabled,
    })),
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `redaction-rule-pack-${new Date().toISOString().slice(0, 10)}.json`
  a.click()
  URL.revokeObjectURL(url)
}

async function handleRulePackFileChange(e: Event) {
  packMessage.value = ''
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    const parsed = JSON.parse(await file.text())
    const list = Array.isArray(parsed) ? parsed : parsed?.rules
    if (!Array.isArray(list) || list.length === 0) {
      packMessage.value = '规则包 JSON 须包含非空的 rules 数组'
      return
    }
    emit('import-community-pack', list as RedactionRulePayload[])
  } catch {
    packMessage.value = '无法解析该 JSON 文件，请确认格式正确'
  } finally {
    input.value = ''
  }
}

async function copyExportPayload() {
  const preview = result.value
  if (!preview) return
  if (preview.hasUnredactedPii && !window.confirm(
    `待复制文本可能仍含${preview.residualPiiTypes.join('、')}。继续复制当前文本吗？`
  )) return
  try {
    await navigator.clipboard.writeText(preview.exportPayload)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
    copyFallbackRef.value?.focus()
    copyFallbackRef.value?.select()
  }
}
</script>

<template>
  <div v-if="open && resume && result" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
    <div class="w-full max-w-6xl max-h-[92vh] flex flex-col rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
      <!-- 顶部栏 -->
      <div class="flex items-center justify-between border-b border-slate-200 px-6 py-4 bg-slate-50">
        <div class="flex items-center gap-3">
          <div class="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-100 text-emerald-700">
            <ShieldCheck class="h-5 w-5" />
          </div>
          <div>
            <h3 class="font-semibold text-slate-900">本地隐私脱敏与 AI 协作导出</h3>
            <p class="text-xs text-emerald-700">
              纯浏览器本地安全沙箱执行 · 零外部网络请求 · 已命中替换
              <strong>{{ result.totalHits }}</strong> 处敏感信息
            </p>
          </div>
        </div>
        <div class="flex items-center gap-3">
          <span
            v-if="!result.hasUnredactedPii"
            class="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-medium text-emerald-800"
          >
            <ShieldCheck class="h-3.5 w-3.5" /> 当前检测规则未发现残留
          </span>
          <span
            v-else
            class="inline-flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-800"
          >
            <ShieldAlert class="h-3.5 w-3.5" /> 可能仍含{{ result.residualPiiTypes.join('、') }}
          </span>
          <button type="button" class="text-slate-400 hover:text-slate-700" @click="emit('close')">
            <X class="h-5 w-5" />
          </button>
        </div>
      </div>

      <!-- 主体区域 -->
      <div class="flex-1 overflow-y-auto p-6 space-y-5">
        <!-- 规则开关 & 自定义词典 -->
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div class="lg:col-span-5 rounded-xl border border-slate-200 p-4 space-y-3 bg-slate-50/70">
            <h4 class="text-xs font-semibold text-slate-700 uppercase tracking-wider">内置本地脱敏规则开关</h4>
            <div class="grid grid-cols-2 gap-2 text-xs text-slate-700">
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="toggles.enableProfilePii" type="checkbox" class="rounded" />
                基础信息显式 PII
              </label>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="toggles.enableBuiltinPhone" type="checkbox" class="rounded" />
                内置-手机号正则
              </label>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="toggles.enableBuiltinEmail" type="checkbox" class="rounded" />
                内置-电子邮箱正则
              </label>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="toggles.enableBuiltinIdCard" type="checkbox" class="rounded" />
                内置-身份证号正则
              </label>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="toggles.enableBuiltinUrl" type="checkbox" class="rounded" />
                内置-个人链接 URL
              </label>
            </div>

            <div class="pt-2 border-t border-slate-200">
              <label class="block text-xs font-semibold text-slate-700 mb-1.5">
                附加 AI 审阅 Prompt 模板
              </label>
              <select
                v-model="toggles.promptPresetId"
                class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option v-for="p in AI_PROMPT_PRESETS" :key="p.id" :value="p.id">
                  {{ p.label }}
                </option>
              </select>
            </div>
          </div>

          <div class="lg:col-span-7 rounded-xl border border-slate-200 p-4 space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h4 class="text-xs font-semibold text-slate-700 uppercase tracking-wider">
                自定义敏感词典与社区规则包（{{ rules.length }} 条）
              </h4>
              <div class="flex items-center gap-1.5">
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                  title="从本地导入社区分享的 JSON 脱敏规则包"
                  @click="packInputRef?.click()"
                >
                  <FileUp class="h-3.5 w-3.5" /> 导入 JSON 包
                </button>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                  title="导出当前词典为可分享社区规则包 JSON"
                  @click="handleExportRulePack"
                >
                  <Download class="h-3.5 w-3.5" /> 导出规则包
                </button>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded-md border border-emerald-300 bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-100"
                  @click="handleImportSampleCommunityPack"
                >
                  示例包
                </button>
              </div>
              <input
                ref="packInputRef"
                type="file"
                accept="application/json,.json"
                class="hidden"
                @change="handleRulePackFileChange"
              />
            </div>
            <p v-if="packMessage" class="text-[11px] text-rose-600">{{ packMessage }}</p>

            <div class="flex flex-wrap gap-1.5 max-h-20 overflow-y-auto">
              <div
                v-for="rule in rules"
                :key="rule.id"
                class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs"
                :class="
                  rule.enabled
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-slate-200 bg-slate-100 text-slate-400 line-through'
                "
              >
                <input
                  type="checkbox"
                  :checked="rule.enabled"
                  class="rounded"
                  @change="emit('toggle-rule', rule)"
                />
                <span class="font-medium">{{ rule.name }}</span>
                <span class="font-mono text-[11px]">{{ rule.pattern }} → {{ rule.replacement }}</span>
                <button
                  type="button"
                  class="text-slate-400 hover:text-rose-600"
                  @click="emit('delete-rule', rule.id)"
                >
                  <Trash2 class="h-3 w-3" />
                </button>
              </div>
            </div>

            <form class="grid grid-cols-12 gap-2 pt-1" @submit.prevent="handleAddRule">
              <input
                v-model="newRule.name"
                placeholder="规则名"
                class="col-span-2 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              />
              <input
                v-model="newRule.pattern"
                placeholder="原词或正则"
                class="col-span-4 rounded-lg border border-slate-300 px-2 py-1.5 text-xs font-mono"
              />
              <input
                v-model="newRule.replacement"
                placeholder="占位符如 [某高校]"
                class="col-span-3 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              />
              <select
                v-model="newRule.match_type"
                class="col-span-2 rounded-lg border border-slate-300 px-1.5 py-1.5 text-xs"
              >
                <option value="exact">精确</option>
                <option value="regex">正则</option>
              </select>
              <button
                type="submit"
                class="col-span-1 inline-flex items-center justify-center rounded-lg bg-slate-800 text-white hover:bg-slate-900"
                title="新增自定义脱敏规则"
              >
                <Plus class="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>

        <!-- 原文 vs 脱敏稿并排高亮对比（FR-18） -->
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="rounded-xl border border-slate-200 overflow-hidden">
            <div class="bg-rose-50 border-b border-rose-100 px-4 py-2 text-xs font-semibold text-rose-800">
              原始简历 Markdown（红色高亮为识别出的敏感信息）
            </div>
            <pre class="p-4 text-xs leading-relaxed font-mono whitespace-pre-wrap break-words max-h-80 overflow-y-auto bg-white text-slate-700"><template v-for="(seg, idx) in result.originalSegments" :key="idx"><mark v-if="seg.highlighted" class="rounded bg-rose-100 px-1 text-rose-800 font-semibold" :title="seg.ruleName">{{ seg.text }}</mark><span v-else>{{ seg.text }}</span></template></pre>
          </div>

          <div class="rounded-xl border border-slate-200 overflow-hidden">
            <div class="bg-emerald-50 border-b border-emerald-100 px-4 py-2 text-xs font-semibold text-emerald-800">
              脱敏后的 Markdown（绿色高亮为替换内容）
            </div>
            <pre class="p-4 text-xs leading-relaxed font-mono whitespace-pre-wrap break-words max-h-80 overflow-y-auto bg-white text-slate-700"><template v-for="(seg, idx) in result.redactedSegments" :key="idx"><mark v-if="seg.highlighted" class="rounded bg-emerald-100 px-1 text-emerald-800 font-semibold" :title="seg.ruleName">{{ seg.text }}</mark><span v-else>{{ seg.text }}</span></template></pre>
          </div>
        </div>

        <textarea
          ref="copyFallbackRef"
          :value="result.exportPayload"
          readonly
          class="sr-only"
        />
      </div>

      <!-- 底部操作栏 -->
      <div class="flex items-center justify-between border-t border-slate-200 px-6 py-3.5 bg-slate-50">
        <span class="text-xs text-slate-500">
          复制前请核对右侧文本，尤其是学校、单位和项目名称。
        </span>
        <div class="flex items-center gap-2">
          <button
            type="button"
            class="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="emit('close')"
          >
            关闭
          </button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
            @click="copyExportPayload"
          >
            <Check v-if="copied" class="h-4 w-4" />
            <Copy v-else class="h-4 w-4" />
            {{ copied ? '已复制当前文本' : '一键复制脱敏 Markdown + Prompt' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
