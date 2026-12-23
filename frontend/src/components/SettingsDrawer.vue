<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import {
  Cpu,
  Download,
  Plus,
  Trash2,
  Upload,
  X,
} from 'lucide-vue-next'
import { LLM_PROVIDER_PRESETS } from '../types/job'
import type { RedactionRule, RedactionRulePayload, UserProfile } from '../types/resume'

export interface AiSettingsState {
  useLlm: boolean
  providerId: string
  baseUrl: string
  model: string
  apiKey: string
}

const props = defineProps<{
  open: boolean
  aiSettings: AiSettingsState
  profile: UserProfile
  rules: RedactionRule[]
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'update-ai', next: AiSettingsState): void
  (e: 'save-profile', payload: UserProfile): void
  (e: 'create-rule', payload: RedactionRulePayload): void
  (e: 'toggle-rule', rule: RedactionRule): void
  (e: 'delete-rule', id: number): void
  (e: 'export-backup'): void
  (e: 'import-backup', file: File): void
}>()

const activeTab = ref<'ai' | 'privacy' | 'backup'>('ai')
const backupInputRef = ref<HTMLInputElement | null>(null)

const profileDraft = reactive({
  name: props.profile.name,
  phone: props.profile.phone,
  email: props.profile.email,
  location: props.profile.location,
})

watch(
  () => [props.open, props.profile] as const,
  ([isOpen, prof]) => {
    if (!isOpen) return
    profileDraft.name = prof.name
    profileDraft.phone = prof.phone
    profileDraft.email = prof.email
    profileDraft.location = prof.location
  },
  { immediate: true, deep: true }
)

const newRule = reactive<RedactionRulePayload>({
  name: '',
  pattern: '',
  replacement: '',
  match_type: 'exact',
  enabled: true,
})

function patchAi(partial: Partial<AiSettingsState>) {
  emit('update-ai', { ...props.aiSettings, ...partial })
}

function selectProvider(providerId: string) {
  const preset = LLM_PROVIDER_PRESETS.find((p) => p.id === providerId)
  if (!preset) return
  patchAi({
    providerId: preset.id,
    baseUrl: preset.baseUrl,
    model: preset.model,
    useLlm: true,
  })
}

function submitProfile() {
  emit('save-profile', {
    ...props.profile,
    name: profileDraft.name.trim(),
    phone: profileDraft.phone.trim(),
    email: profileDraft.email.trim(),
    location: profileDraft.location.trim(),
  })
}

function submitRule() {
  if (!newRule.name.trim() || !newRule.pattern.trim() || !newRule.replacement.trim()) return
  emit('create-rule', { ...newRule })
  newRule.name = ''
  newRule.pattern = ''
  newRule.replacement = ''
  newRule.match_type = 'exact'
}

function onBackupFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('import-backup', file)
  input.value = ''
}
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
    <div class="w-full max-w-md bg-white h-full shadow-2xl border-l border-slate-200 flex flex-col">
      <!-- 顶栏 -->
      <div class="flex items-center justify-between px-5 py-4 border-b border-slate-200">
        <h3 class="text-sm font-bold text-slate-900">工作台设置</h3>
        <button
          type="button"
          aria-label="关闭设置"
          class="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          @click="emit('close')"
        >
          <X class="h-5 w-5" />
        </button>
      </div>

      <!-- 标签切换 -->
      <div class="grid grid-cols-3 gap-1 p-3 pb-0 text-xs">
        <button
          type="button"
          class="rounded-lg py-2 font-medium transition"
          :class="activeTab === 'ai' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'"
          @click="activeTab = 'ai'"
        >
          模型设置
        </button>
        <button
          type="button"
          class="rounded-lg py-2 font-medium transition"
          :class="activeTab === 'privacy' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'"
          @click="activeTab = 'privacy'"
        >
          信息遮盖
        </button>
        <button
          type="button"
          class="rounded-lg py-2 font-medium transition"
          :class="activeTab === 'backup' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'"
          @click="activeTab = 'backup'"
        >
          本地备份
        </button>
      </div>

      <!-- 内容区 -->
      <div class="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
        <!-- Tab 1: AI 模型配置 -->
        <template v-if="activeTab === 'ai'">
          <div class="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 space-y-3">
            <label class="flex items-center justify-between cursor-pointer">
              <span class="font-semibold text-slate-900 flex items-center gap-1.5">
                <Cpu class="h-4 w-4 text-blue-600" /> 模型辅助解析与分析
              </span>
              <input
                type="checkbox"
                :checked="aiSettings.useLlm"
                class="h-4 w-4 rounded accent-blue-600"
                @change="patchAi({ useLlm: ($event.target as HTMLInputElement).checked })"
              />
            </label>
            <p class="text-[11px] text-slate-500 leading-relaxed">
              关闭后使用本地规则。开启后，所选模型将接收处理过的文本。
            </p>
          </div>

          <div class="space-y-3">
            <div class="font-semibold text-slate-800">模型服务</div>
            <div class="grid grid-cols-2 gap-2">
              <button
                v-for="p in LLM_PROVIDER_PRESETS"
                :key="p.id"
                type="button"
                class="rounded-xl border px-3 py-2 text-left transition"
                :class="
                  aiSettings.providerId === p.id
                    ? 'border-blue-500 bg-blue-50/70 text-blue-800'
                    : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                "
                @click="selectProvider(p.id)"
              >
                <div class="font-semibold text-[11px]">{{ p.label }}</div>
                <div class="font-mono text-[10px] text-slate-400 truncate mt-0.5">{{ p.model }}</div>
              </button>
            </div>
          </div>

          <div class="space-y-3">
            <div>
              <label class="block font-medium text-slate-700 mb-1">接口地址（Base URL）</label>
              <input
                :value="aiSettings.baseUrl"
                placeholder="https://api.deepseek.com/v1"
                class="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-[11px]"
                @input="patchAi({ baseUrl: ($event.target as HTMLInputElement).value })"
              />
            </div>
            <div>
              <label class="block font-medium text-slate-700 mb-1">模型名称（Model）</label>
              <input
                :value="aiSettings.model"
                placeholder="deepseek-chat / qwen2.5:7b"
                class="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-[11px]"
                @input="patchAi({ model: ($event.target as HTMLInputElement).value })"
              />
            </div>
            <div>
              <label class="block font-medium text-slate-700 mb-1">API Key（本地 Ollama 可留空）</label>
              <input
                :value="aiSettings.apiKey"
                type="password"
                autocomplete="off"
                placeholder="sk-..."
                class="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-[11px]"
                @input="patchAi({ apiKey: ($event.target as HTMLInputElement).value })"
              />
              <p class="mt-1 text-[11px] text-slate-500">
                密钥仅在当前浏览器会话内有效。
              </p>
            </div>
          </div>
        </template>

        <!-- Tab 2: 信息遮盖保护 -->
        <template v-else-if="activeTab === 'privacy'">
          <form class="space-y-2.5 rounded-xl border border-slate-200 p-3.5" @submit.prevent="submitProfile">
            <div class="font-semibold text-slate-800">个人信息</div>
            <div class="grid grid-cols-2 gap-2">
              <input
                v-model="profileDraft.name"
                placeholder="真实姓名（可选）"
                class="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
              <input
                v-model="profileDraft.location"
                placeholder="常驻城市（可选）"
                class="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
              <input
                v-model="profileDraft.phone"
                placeholder="手机号（可选）"
                class="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
              <input
                v-model="profileDraft.email"
                placeholder="邮箱（可选）"
                class="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
            </div>
            <button
              type="submit"
              class="rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-medium text-white hover:bg-slate-800"
            >
              保存信息
            </button>
          </form>

          <div class="space-y-2.5 rounded-xl border border-slate-200 p-3.5">
            <div class="font-semibold text-slate-800">自定义敏感词典（{{ rules.length }} 条）</div>
            <div class="space-y-1.5 max-h-40 overflow-y-auto">
              <div
                v-for="rule in rules"
                :key="rule.id"
                class="flex items-center justify-between rounded-lg border border-slate-200 px-2.5 py-1.5"
              >
                <label class="flex items-center gap-2 cursor-pointer min-w-0">
                  <input
                    type="checkbox"
                    :checked="rule.enabled"
                    class="rounded"
                    @change="emit('toggle-rule', rule)"
                  />
                  <span class="font-medium text-slate-800 truncate">{{ rule.name }}</span>
                  <span class="font-mono text-[10px] text-slate-500 truncate">
                    {{ rule.pattern }} → {{ rule.replacement }}
                  </span>
                </label>
                <button
                  type="button"
                  class="text-slate-400 hover:text-rose-600 ml-2 shrink-0"
                  @click="emit('delete-rule', rule.id)"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <form class="space-y-2 pt-2 border-t border-slate-100" @submit.prevent="submitRule">
              <div class="grid grid-cols-2 gap-2">
                <input
                  v-model="newRule.name"
                  placeholder="规则名（如 高校）"
                  class="rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
                <select
                  v-model="newRule.match_type"
                  class="rounded-lg border border-slate-300 px-2 py-1.5"
                >
                  <option value="exact">精确匹配</option>
                  <option value="regex">正则表达式</option>
                </select>
              </div>
              <div class="grid grid-cols-2 gap-2">
                <input
                  v-model="newRule.pattern"
                  placeholder="原词或正则"
                  class="rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
                />
                <input
                  v-model="newRule.replacement"
                  placeholder="占位符如 [某高校]"
                  class="rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
              <button
                type="submit"
                class="w-full inline-flex items-center justify-center gap-1 rounded-lg border border-slate-300 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
              >
                <Plus class="h-3.5 w-3.5" /> 添加规则
              </button>
            </form>
          </div>
        </template>

        <!-- Tab 3: 数据备份 -->
        <template v-else>
          <div class="space-y-3">
            <p class="text-slate-600 leading-relaxed">
              备份包含个人资料、经历、简历、岗位和分析记录。恢复将替换现有数据。
            </p>
            <button
              type="button"
              class="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white py-2.5 font-semibold text-slate-800 hover:bg-slate-50"
              @click="emit('export-backup')"
            >
              <Download class="h-4 w-4 text-blue-600" /> 导出整库 JSON 备份
            </button>
            <button
              type="button"
              class="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white py-2.5 font-semibold text-slate-800 hover:bg-slate-50"
              @click="backupInputRef?.click()"
            >
              <Upload class="h-4 w-4 text-emerald-600" /> 从 JSON 备份文件恢复
            </button>
            <input
              ref="backupInputRef"
              type="file"
              accept="application/json,.json"
              class="hidden"
              @change="onBackupFile"
            />
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
