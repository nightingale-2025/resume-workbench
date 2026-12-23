<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  FileSearch,
  Loader2,
  Sparkles,
} from 'lucide-vue-next'
import { platforms } from '../utils/workspace'
import type { GapAnalysisReport, JobPosting } from '../types/job'
import type { Experience, RedactionRule, UserProfile } from '../types/resume'
import { buildRedactedArchivePayload, redactPlainTextLocally } from '../utils/gapRedaction'
import type { AiSettingsState } from './SettingsDrawer.vue'

const props = defineProps<{
  job: JobPosting | null
  profile: UserProfile
  experiences: Experience[]
  redactionRules: RedactionRule[]
  aiSettings: AiSettingsState
  report: GapAnalysisReport | null
  analyzing: boolean
  enriching: boolean
}>()

const emit = defineEmits<{
  (e: 'run-analysis', payload: { redactedResumeMarkdown: string; redactedPoolSummary: string }): void
  (e: 'enrich-detail', jobId: number): void
  (e: 'open-settings'): void
}>()

const section = ref<'gaps' | 'strengths' | 'plan'>('gaps')
const showFullJd = ref(false)
const copiedPrompt = ref(false)
const copyError = ref('')
const safePrompt = computed(() => {
  const text = props.report?.redacted_prompt_fallback
  if (!text) return null
  return redactPlainTextLocally(text, props.profile, props.redactionRules)
})
const strengths = computed(
  () => props.report?.matched_requirements.filter((m) => m.status !== 'partial') ?? [],
)
const partial = computed(
  () => props.report?.matched_requirements.filter((m) => m.status === 'partial') ?? [],
)
watch(
  () => props.report,
  () => {
    section.value = 'gaps'
    copiedPrompt.value = false
    copyError.value = ''
  },
)

const prepared = computed(() => {
  if (props.experiences.length === 0) return null
  return buildRedactedArchivePayload(props.profile, props.experiences, props.redactionRules)
})

function triggerAnalysis() {
  if (!props.job || !prepared.value || prepared.value.hasUnredactedPii) return
  emit('run-analysis', {
    redactedResumeMarkdown: prepared.value.redactedResumeMarkdown,
    redactedPoolSummary: prepared.value.redactedPoolSummary,
  })
}

async function copyPrompt() {
  const prompt = safePrompt.value
  if (!prompt?.redactedText || prompt.hasUnredactedPii) return
  copyError.value = ''
  try {
    await navigator.clipboard.writeText(prompt.redactedText)
    copiedPrompt.value = true
    setTimeout(() => {
      copiedPrompt.value = false
    }, 2000)
  } catch {
    copyError.value = '复制失败，请检查浏览器剪贴板权限。'
    copiedPrompt.value = false
  }
}
</script>

<template>
  <div class="h-full flex flex-col">
    <!-- 未选中岗位时的干净空态 -->
    <div
      v-if="!job"
      class="flex-1 flex flex-col items-center justify-center p-8 text-center space-y-2.5"
    >
      <div class="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
        <Sparkles class="h-5 w-5" />
      </div>
      <div class="text-sm font-semibold text-slate-800">AI 岗位差距诊断</div>
      <p class="text-xs text-slate-500 max-w-64 leading-relaxed">请先从岗位库选择目标岗位。</p>
    </div>

    <!-- 选中岗位详情与差距诊断 -->
    <div v-else class="flex-1 overflow-y-auto p-4 space-y-4">
      <!-- 岗位抬头卡片 -->
      <div class="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <h3 class="text-sm font-bold text-slate-900 leading-snug">{{ job.title }}</h3>
            <p class="text-xs text-slate-500 mt-1">
              {{ job.company || '未标明企业' }} · {{ job.city || '未知城市' }} ·
              <span class="font-semibold text-emerald-700">{{ job.salary_text || '面议' }}</span>
            </p>
          </div>
          <a
            v-if="job.source_url"
            :href="job.source_url"
            target="_blank"
            rel="noopener noreferrer"
            class="shrink-0 inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
          >
            原站 <ExternalLink class="h-3 w-3" />
          </a>
        </div>

        <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span class="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600">{{
            platforms[job.source_platform] || job.source_platform
          }}</span>
          <span class="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600">{{ job.fetched_at }}</span>
          <button
            v-if="job.source_url"
            type="button"
            :disabled="enriching"
            class="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-slate-600 hover:border-blue-300 hover:text-blue-600 disabled:opacity-40"
            @click="emit('enrich-detail', job.id)"
          >
            <Loader2 v-if="enriching" class="h-3 w-3 animate-spin" />
            <FileSearch v-else class="h-3 w-3" />
            {{ enriching ? '拉取 JD 中...' : '补全完整 JD' }}
          </button>
          <button
            v-if="job.jd_text"
            type="button"
            class="ml-auto inline-flex items-center gap-0.5 text-slate-500 hover:text-slate-800"
            @click="showFullJd = !showFullJd"
          >
            {{ showFullJd ? '收起 JD' : '查看 JD 原文' }}
            <ChevronUp v-if="showFullJd" class="h-3 w-3" />
            <ChevronDown v-else class="h-3 w-3" />
          </button>
        </div>

        <pre
          v-if="showFullJd && job.jd_text"
          class="rounded-lg bg-slate-50 border border-slate-200 p-2.5 text-[11px] leading-relaxed text-slate-700 whitespace-pre-wrap max-h-48 overflow-y-auto font-sans"
          >{{ job.jd_text }}</pre>
      </div>

      <!-- 本地隐私门禁 + 一键分析按钮 -->
      <div class="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2.5">
        <div
          v-if="experiences.length === 0"
          class="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800"
        >
          分析前需要至少一条经历。
        </div>
        <div v-else-if="prepared" class="flex items-center gap-3 justify-between text-sm">
          <span :class="prepared.hasUnredactedPii ? 'text-rose-700' : 'text-slate-600'">
            {{
              prepared.hasUnredactedPii
                ? '请处理残留信息 · ' + prepared.residualPiiTypes.join('、')
                : '已选择全部 ' + experiences.length + ' 条经历'
            }}
          </span>
          <button class="text-blue-600" @click="emit('open-settings')">
            {{ aiSettings.useLlm ? aiSettings.model : '本地规则' }} · 设置
          </button>
        </div>
        <details v-if="prepared && aiSettings.useLlm" class="text-xs text-slate-600">
          <summary class="cursor-pointer text-blue-700">预览发送给模型的经历</summary>
          <p class="my-2">请检查人名、项目代号和战队名。需要遮盖时，可在设置中添加脱敏词。</p>
          <pre class="max-h-52 overflow-y-auto whitespace-pre-wrap break-words font-sans"
            >{{ prepared.redactedResumeMarkdown }}
{{ prepared.redactedPoolSummary }}</pre>
        </details>

        <button
          type="button"
          :disabled="experiences.length === 0 || analyzing || Boolean(prepared?.hasUnredactedPii)"
          class="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-40 transition"
          @click="triggerAnalysis"
        >
          <Loader2 v-if="analyzing" class="h-4 w-4 animate-spin" />
          <Sparkles v-else class="h-4 w-4" />
          {{ analyzing ? '正在分析…' : report ? '重新分析' : '开始匹配分析' }}
        </button>
      </div>

      <!-- 结构化差距诊断结果 -->
      <div v-if="report" class="space-y-3">
        <div class="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="text-lg font-extrabold text-blue-600">{{ report.match_score }}%</span>
              <span class="text-xs font-semibold text-slate-800">匹配度</span>
              <span class="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] text-slate-600">
                {{ report.mode === 'llm_enhanced' ? report.llm_model : '本地规则' }}
              </span>
            </div>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] text-slate-600 hover:bg-slate-50"
              :disabled="!safePrompt?.redactedText || safePrompt.hasUnredactedPii"
              @click="copyPrompt"
            >
              <Check v-if="copiedPrompt" class="h-3 w-3 text-emerald-600" />
              <Copy v-else class="h-3 w-3" />
              {{ copiedPrompt ? '已复制' : '复制脱敏 Prompt' }}
            </button>
          </div>
          <p
            v-if="!safePrompt?.redactedText || safePrompt.hasUnredactedPii"
            class="text-xs text-rose-700"
          >
            提示词为空或仍含敏感信息，已阻止复制。请检查脱敏词典并重新诊断。
          </p>
          <p v-else-if="copyError" class="text-xs text-rose-700">{{ copyError }}</p>
          <p class="text-xs text-slate-600 leading-relaxed">{{ report.summary }}</p>
          <div
            v-if="report.llm_fallback_notice"
            class="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1.5 text-[11px] text-amber-800"
          >
            {{ report.llm_fallback_notice }}
          </div>
        </div>

        <nav class="report-tabs">
          <button :aria-pressed="section === 'gaps'" @click="section = 'gaps'">
            能力缺口 {{ report.true_gaps.length }}
          </button>
          <button :aria-pressed="section === 'strengths'" @click="section = 'strengths'">
            匹配证据 {{ partial.length + strengths.length }}
          </button>
          <button :aria-pressed="section === 'plan'" @click="section = 'plan'">
            行动计划 {{ report.action_plan.length }}
          </button>
        </nav>
        <template v-if="section === 'gaps'">
          <!-- 真实缺口列表 -->
          <div class="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5">
            <h4 class="text-xs font-bold text-slate-900">
              缺失项清单（共 {{ report.true_gaps.length }} 项）
            </h4>
            <div
              v-if="report.true_gaps.length === 0"
              class="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-800 flex items-center gap-1.5"
            >
              <CheckCircle2 class="h-4 w-4 shrink-0" />
              {{ partial.length ? '有部分符合的要求，请查看匹配证据。' : '当前报告未列出缺口。' }}
            </div>
            <div
              v-for="gap in report.true_gaps"
              :key="gap.skill_or_requirement"
              class="gap-item p-3 space-y-1 text-xs"
            >
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-1.5">
                  <span
                    class="rounded px-1.5 py-0.5 text-[10px] font-bold"
                    :class="
                      gap.priority === 'P0' ? 'bg-rose-600 text-white' : 'bg-amber-100 text-amber-800'
                    "
                  >
                    {{ gap.priority }}
                  </span>
                  <span class="font-semibold text-slate-900">{{ gap.skill_or_requirement }}</span>
                </div>
                <span class="text-[11px] text-slate-500">{{ gap.estimated_duration }}</span>
              </div>
              <p class="text-[11px] text-slate-500">
                {{ gap.status === 'partial' ? '部分符合' : '未体现' }} · 原话：{{ gap.jd_quote }}
              </p>
              <p class="text-[11px] text-slate-800 leading-relaxed">{{ gap.action_advice }}</p>
            </div>
          </div>
        </template>
        <template v-else-if="section === 'strengths'">
          <div v-if="!partial.length && !strengths.length" class="panel nothing">
            这份报告没有列出匹配证据
          </div>
          <div
            v-if="partial.length"
            class="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-2"
          >
            <h4 class="text-xs font-bold text-amber-900">部分符合（{{ partial.length }} 项）</h4>
            <div v-for="m in partial" :key="m.requirement" class="text-xs text-amber-950">
              <p class="font-semibold">{{ m.requirement }}</p>
              <p class="mt-1 leading-relaxed">{{ m.evidence }}</p>
            </div>
          </div>
          <div
            v-if="strengths.length"
            class="rounded-xl border border-slate-200 bg-white p-4 space-y-2"
          >
            <h4 class="text-xs font-bold text-slate-900">已有优势（{{ strengths.length }} 项）</h4>
            <details
              v-for="m in strengths"
              :key="m.requirement"
              class="rounded-lg bg-emerald-50 border border-emerald-200 px-2 py-1 text-xs text-emerald-800"
            >
              <summary class="cursor-pointer">{{ m.requirement }}</summary>
              <p class="mt-1 leading-relaxed">{{ m.evidence }}</p>
            </details>
          </div>
        </template>
        <div v-else-if="!report.action_plan.length" class="panel nothing">这份报告没有行动计划</div>
        <!-- 补齐路线图 -->
        <div v-else class="rounded-xl border border-slate-200 bg-white p-4 space-y-2">
          <h4 class="text-xs font-bold text-slate-900">优先补齐计划</h4>
          <ol class="space-y-2 text-xs text-slate-700">
            <li v-for="step in report.action_plan" :key="step.step" class="flex items-start gap-2">
              <span
                class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-blue-50 text-[11px] font-bold text-blue-700"
              >
                {{ step.step }}
              </span>
              <div class="min-w-0">
                <div class="font-medium text-slate-900">
                  {{ step.title }}
                  <span class="text-[11px] text-slate-400 font-normal"
                    >· {{ step.estimated_duration }}</span
                  >
                </div>
                <p class="text-[11px] text-slate-500 mt-0.5">{{ step.deliverable }}</p>
              </div>
            </li>
          </ol>
        </div>
      </div>
    </div>
  </div>
</template>
