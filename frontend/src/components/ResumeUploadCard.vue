<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  FileText,
  FileUp,
  Loader2,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-vue-next'
import { api } from '../api/client'
import type { ParsedExperienceCandidate, ResumeParseResult } from '../types/job'
import { CATEGORY_META, type RedactionRule, type UserProfile } from '../types/resume'
import { redactPlainTextLocally } from '../utils/gapRedaction'
import type { AiSettingsState } from './SettingsDrawer.vue'

const props = defineProps<{
  profile: UserProfile
  redactionRules: RedactionRule[]
  aiSettings: AiSettingsState
}>()

const emit = defineEmits<{
  (e: 'imported', experiences: ParsedExperienceCandidate[], keywords: string[]): void
  (e: 'notify', text: string, type?: 'ok' | 'err'): void
  (e: 'open-settings'): void
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
const dragging = ref(false)
const processing = ref(false)
const showPasteBox = ref(false)
const pastedText = ref('')

// 解析前本地脱敏预览态（确保外发 AI 前可见、可快速补遮姓名/学校等敏感词）
const stagedRawText = ref('')
const stagedSourceLabel = ref('')
const quickMaskInput = ref('')
const showStagedText = ref(true)
const showModalRedactedText = ref(false)
const lastSentRedactedText = ref('')

const previewResult = ref<ResumeParseResult | null>(null)
const redactionHits = ref(0)
const selectedExpIndices = ref<Set<number>>(new Set())
const selectedKeywords = ref<Set<string>>(new Set())

const effectiveRules = computed<RedactionRule[]>(() => {
  const extras = quickMaskInput.value
    .split(/[,，、;\s]+/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 2)
    .map<RedactionRule>((word, idx) => ({
      id: -1000 - idx,
      name: `临时遮蔽-${idx + 1}`,
      pattern: word,
      replacement: '[已遮蔽敏感词]',
      match_type: 'exact',
      enabled: true,
    }))
  return [...props.redactionRules, ...extras]
})

const stagedRedacted = computed(() => {
  if (!stagedRawText.value.trim()) return null
  return redactPlainTextLocally(stagedRawText.value, props.profile, effectiveRules.value)
})

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer)
  let binary = ''
  const chunkSize = 0x8000
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize))
  }
  return btoa(binary)
}

function stagePlainTextForPreview(rawText: string, sourceLabel: string) {
  stagedRawText.value = rawText
  stagedSourceLabel.value = sourceLabel
  showStagedText.value = true
  showPasteBox.value = false
  pastedText.value = ''
}

function clearStaged() {
  stagedRawText.value = ''
  stagedSourceLabel.value = ''
  quickMaskInput.value = ''
}

async function confirmParseStaged() {
  if (!stagedRedacted.value) return
  if (stagedRedacted.value.hasUnredactedPii) {
    emit(
      'notify',
      `本地脱敏检测到残留敏感信息（${stagedRedacted.value.residualPiiTypes.join('、')}），请先在设置中完善脱敏规则`,
      'err'
    )
    return
  }
  processing.value = true
  try {
    redactionHits.value = stagedRedacted.value.totalHits
    lastSentRedactedText.value = stagedRedacted.value.redactedText

    const parsed = await api.parseRedactedResume(
      {
        redacted_resume_text: stagedRedacted.value.redactedText,
        use_llm: props.aiSettings.useLlm,
        llm_config: props.aiSettings.useLlm
          ? {
              base_url: props.aiSettings.baseUrl.trim(),
              model: props.aiSettings.model.trim(),
              temperature: 0.2,
              timeout_sec: 35,
            }
          : undefined,
      },
      props.aiSettings.useLlm ? props.aiSettings.apiKey : ''
    )

    previewResult.value = parsed
    selectedExpIndices.value = new Set(parsed.experiences.map((_, idx) => idx))
    selectedKeywords.value = new Set(parsed.extracted_keywords)
    showModalRedactedText.value = false
    clearStaged()
  } catch (err) {
    emit('notify', err instanceof Error ? err.message : '简历解析失败', 'err')
  } finally {
    processing.value = false
  }
}

async function handleFile(file: File) {
  processing.value = true
  try {
    const lower = file.name.toLowerCase()
    let rawText = ''
    if (lower.endsWith('.txt') || lower.endsWith('.md')) {
      rawText = await file.text()
    } else if (lower.endsWith('.pdf') || lower.endsWith('.docx')) {
      const b64 = arrayBufferToBase64(await file.arrayBuffer())
      const extracted = await api.extractResumeFileText(file.name, b64)
      rawText = extracted.extracted_text
    } else {
      throw new Error('仅支持 PDF、DOCX、Markdown (.md) 或 TXT 简历文件')
    }
    stagePlainTextForPreview(rawText, file.name)
  } catch (err) {
    emit('notify', err instanceof Error ? err.message : '简历读取失败', 'err')
  } finally {
    processing.value = false
  }
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) handleFile(file)
  input.value = ''
}

function onDrop(e: DragEvent) {
  dragging.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) handleFile(file)
}

function handlePasteAnalyze() {
  if (!pastedText.value.trim()) return
  stagePlainTextForPreview(pastedText.value, '粘贴简历正文')
}

function toggleExp(idx: number) {
  const next = new Set(selectedExpIndices.value)
  if (next.has(idx)) next.delete(idx)
  else next.add(idx)
  selectedExpIndices.value = next
}

function toggleKeyword(kw: string) {
  const next = new Set(selectedKeywords.value)
  if (next.has(kw)) next.delete(kw)
  else next.add(kw)
  selectedKeywords.value = next
}

function confirmImport() {
  if (!previewResult.value) return
  const chosenExps = previewResult.value.experiences.filter((_, idx) =>
    selectedExpIndices.value.has(idx)
  )
  const chosenKws = previewResult.value.extracted_keywords.filter((kw) =>
    selectedKeywords.value.has(kw)
  )
  emit('imported', chosenExps, chosenKws)
  previewResult.value = null
}
</script>

<template>
  <div class="space-y-2.5">
    <!-- 上传简历拖放区 -->
    <div
      class="rounded-xl border-2 border-dashed p-4 text-center transition cursor-pointer"
      :class="
        dragging
          ? 'border-blue-500 bg-blue-50/70'
          : 'border-slate-200 bg-slate-50/60 hover:border-blue-400 hover:bg-blue-50/30'
      "
      @click="fileInputRef?.click()"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <input
        ref="fileInputRef"
        type="file"
        accept=".pdf,.docx,.md,.txt"
        class="hidden"
        @change="onFileChange"
      />
      <div class="flex flex-col items-center gap-1.5">
        <div class="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-100 text-blue-600">
          <Loader2 v-if="processing" class="h-4 w-4 animate-spin" />
          <FileUp v-else class="h-4 w-4" />
        </div>
        <div class="text-xs font-semibold text-slate-900">
          {{ processing ? '本地脱敏并提取经历与关键词...' : '点击上传或拖入简历' }}
        </div>
        <p class="text-[11px] text-slate-500">
          PDF、DOCX、MD、TXT
        </p>
      </div>
    </div>

    <div class="flex items-center justify-between px-0.5 text-[11px]">
      <button
        type="button"
        class="inline-flex items-center gap-1 text-slate-500 hover:text-blue-600"
        @click="showPasteBox = !showPasteBox"
      >
        <FileText class="h-3 w-3" />
        {{ showPasteBox ? '收起文本粘贴' : '粘贴简历文本' }}
      </button>

    </div>

    <!-- 可选粘贴简历文本区 -->
    <div v-if="showPasteBox" class="rounded-xl border border-slate-200 bg-white p-3 space-y-2">
      <textarea
        v-model="pastedText"
        rows="4"
        placeholder="请粘贴至少 10 个字的简历正文"
        class="w-full rounded-lg border border-slate-200 p-2 text-xs focus:border-blue-500 focus:outline-none"
      />
      <button
        type="button"
        :disabled="processing || pastedText.trim().length < 10"
        class="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-40"
        @click="handlePasteAnalyze"
      >
        <Sparkles class="h-3.5 w-3.5" /> 预览文本
      </button>
    </div>

    <!-- 上传/粘贴后的脱敏正文预览确认卡（发往 AI 前可视化复核） -->
    <div
      v-if="stagedRedacted"
      class="rounded-xl border border-blue-200 bg-blue-50/40 p-3 space-y-2.5 text-xs"
    >
      <div class="flex items-start justify-between gap-2">
        <div class="min-w-0">
          <div class="font-semibold text-slate-900 truncate">
            {{ stagedSourceLabel }}（{{ stagedRawText.length }} 字）
          </div>
          <p
            class="text-[11px] mt-0.5"
            :class="stagedRedacted.hasUnredactedPii ? 'text-rose-700' : 'text-emerald-700'"
          >
            {{
              stagedRedacted.hasUnredactedPii
                ? `检测到残留：${stagedRedacted.residualPiiTypes.join('、')}`
                : `已遮盖 ${stagedRedacted.totalHits} 处`
            }}
          </p>
        </div>
        <button
          type="button"
          class="rounded p-0.5 text-slate-400 hover:text-slate-700"
          @click="clearStaged"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <div
        class="space-y-1.5 text-xs text-slate-600"
      >
        <div class="flex items-center justify-between gap-1">
          <span class="inline-flex items-center gap-1 font-medium">
            <AlertTriangle v-if="aiSettings.useLlm && !profile.name.trim()" class="h-3 w-3 shrink-0" /> {{aiSettings.useLlm && !profile.name.trim()?'如需隐藏姓名，请在下方输入':'本次额外遮盖'}}
          </span>
          <button
            type="button"
            class="underline text-blue-600 shrink-0"
            @click="emit('open-settings')"
          >
            设置
          </button>
        </div>
        <input
          v-model="quickMaskInput"
          placeholder="临时补充遮蔽词（如姓名、学校，逗号分隔）"
          class="w-full rounded border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-800 focus:border-blue-500 focus:outline-none"
        />
      </div>

      <div>
        <button
          type="button"
          class="inline-flex items-center gap-1 text-[11px] text-slate-600 hover:text-slate-900"
          @click="showStagedText = !showStagedText"
        >
          {{ showStagedText ? '收起脱敏后正文预览' : '展开脱敏后正文预览' }}
          <ChevronUp v-if="showStagedText" class="h-3 w-3" />
          <ChevronDown v-else class="h-3 w-3" />
        </button>
        <pre
          v-if="showStagedText"
          class="mt-1.5 max-h-32 overflow-y-auto rounded-lg border border-slate-200 bg-white p-2 text-[11px] leading-relaxed text-slate-700 whitespace-pre-wrap font-sans"
        >{{ stagedRedacted.redactedText }}</pre>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          class="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-[11px] text-slate-600 hover:bg-slate-50"
          @click="clearStaged"
        >
          取消
        </button>
        <button
          type="button"
          :disabled="processing || stagedRedacted.hasUnredactedPii"
          class="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-40"
          @click="confirmParseStaged"
        >
          <Loader2 v-if="processing" class="h-3.5 w-3.5 animate-spin" />
          <Sparkles v-else class="h-3.5 w-3.5" />
          {{
            processing
              ? '正在提取经历与关键词...'
              : aiSettings.useLlm
                ? '确认脱敏并 AI 提取'
                : '确认脱敏并提取经历'
          }}
        </button>
      </div>
    </div>

    <!-- 提取结果预览确认弹窗 -->
    <div
      v-if="previewResult"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[1px]"
    >
      <div class="w-full max-w-2xl max-h-[88vh] flex flex-col rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
        <div class="flex items-center justify-between px-5 py-4 border-b border-slate-200 bg-slate-50/70">
          <div>
            <h3 class="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <Sparkles class="h-4 w-4 text-blue-600" /> 简历解析确认
            </h3>
            <p class="text-[11px] text-emerald-700 mt-0.5">
              已遮盖 {{ redactionHits }} 处 · {{ previewResult.summary }}
            </p>
          </div>
          <button
            type="button"
            class="rounded-lg p-1 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700"
            @click="previewResult = null"
          >
            <X class="h-5 w-5" />
          </button>
        </div>

        <div class="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          <div
            v-if="previewResult.fallback_notice"
            class="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800"
          >
            {{ previewResult.fallback_notice }}
          </div>

          <div v-if="lastSentRedactedText" class="rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2">
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[11px] font-medium text-slate-600 hover:text-slate-900"
              @click="showModalRedactedText = !showModalRedactedText"
            >
              <ShieldCheck class="h-3.5 w-3.5 text-emerald-600" />
              {{ showModalRedactedText ? '收起本次脱敏输入正文' : '查看本次脱敏输入正文' }}
            </button>
            <pre
              v-if="showModalRedactedText"
              class="mt-2 max-h-36 overflow-y-auto rounded border border-slate-200 bg-white p-2 text-[11px] text-slate-700 whitespace-pre-wrap font-sans"
            >{{ lastSentRedactedText }}</pre>
          </div>

          <!-- 提取出的 MCP 求职关键词 -->
          <div class="space-y-2">
            <div class="font-semibold text-slate-800">
              选择求职关键词
            </div>
            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="kw in previewResult.extracted_keywords"
                :key="kw"
                type="button"
                class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] transition"
                :class="
                  selectedKeywords.has(kw)
                    ? 'border-blue-500 bg-blue-50 text-blue-700 font-medium'
                    : 'border-slate-200 bg-white text-slate-400 line-through'
                "
                @click="toggleKeyword(kw)"
              >
                <Check v-if="selectedKeywords.has(kw)" class="h-3 w-3" />
                {{ kw }}
              </button>
            </div>
          </div>

          <!-- 提取出的结构化经历 -->
          <div class="space-y-2">
            <div class="font-semibold text-slate-800">
              提取出的经历条目（已选 {{ selectedExpIndices.size }} / {{ previewResult.experiences.length }} 条）
            </div>
            <div class="space-y-2">
              <label
                v-for="(exp, idx) in previewResult.experiences"
                :key="idx"
                class="flex items-start gap-2.5 rounded-xl border p-3 cursor-pointer transition"
                :class="
                  selectedExpIndices.has(idx)
                    ? 'border-blue-300 bg-blue-50/30'
                    : 'border-slate-200 bg-slate-50/50 opacity-60'
                "
              >
                <input
                  type="checkbox"
                  :checked="selectedExpIndices.has(idx)"
                  class="mt-0.5 rounded accent-blue-600"
                  @change="toggleExp(idx)"
                />
                <div class="flex-1 min-w-0 space-y-1">
                  <div class="flex flex-wrap items-center gap-1.5">
                    <span
                      class="rounded px-1.5 py-0.5 text-[10px] font-medium border"
                      :class="CATEGORY_META[exp.category].badgeClass"
                    >
                      {{ CATEGORY_META[exp.category].label }}
                    </span>
                    <span class="font-semibold text-slate-900">{{ exp.title }}</span>
                    <template v-if="exp.date_inferred">
                      <span
                        class="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                        title="原文未标明日期，请核对或修改开始年月（YYYY-MM）"
                      >
                        未识别日期
                      </span>
                      <input
                        v-model="exp.start_date"
                        type="text"
                        maxlength="7"
                        placeholder="YYYY-MM"
                        class="w-20 rounded border border-amber-300 bg-white px-1.5 py-0.5 text-[11px] text-slate-700"
                        @click.stop
                      />
                    </template>
                    <span v-else class="text-[11px] text-slate-500">
                      {{ exp.start_date }}{{ exp.is_current ? ' ~ 至今' : exp.end_date ? ` ~ ${exp.end_date}` : '' }}
                    </span>
                  </div>
                  <p v-if="exp.organization || exp.role" class="text-[11px] text-slate-600">
                    {{ [exp.organization, exp.role].filter(Boolean).join(' · ') }}
                  </p>
                  <p v-if="exp.content_md" class="text-[11px] text-slate-600 line-clamp-2 whitespace-pre-line">
                    {{ exp.content_md }}
                  </p>
                </div>
              </label>
            </div>
          </div>
        </div>

        <div class="flex items-center justify-end gap-2 px-5 py-3.5 border-t border-slate-200 bg-slate-50">
          <button
            type="button"
            class="rounded-lg border border-slate-300 bg-white px-4 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="previewResult = null"
          >
            取消
          </button>
          <button
            type="button"
            :disabled="selectedExpIndices.size === 0 && selectedKeywords.size === 0"
            class="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-40"
            @click="confirmImport"
          >
            导入经历并同步关键词
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
