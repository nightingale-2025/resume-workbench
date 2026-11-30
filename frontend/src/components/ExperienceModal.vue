<script setup lang="ts">
import { reactive, watch } from 'vue'
import { X } from 'lucide-vue-next'
import {
  ALL_CATEGORIES,
  CATEGORY_META,
  type Experience,
  type ExperiencePayload,
} from '../types/resume'

const props = defineProps<{
  open: boolean
  editing: Experience | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'save', payload: ExperiencePayload, editId?: number): void
}>()

const form = reactive({
  category: 'project' as ExperiencePayload['category'],
  title: '',
  organization: '',
  role: '',
  start_date: '2026-09',
  end_date: '',
  is_current: false,
  content_md: '',
  tagsText: '',
})

watch(
  () => [props.open, props.editing],
  () => {
    if (!props.open) return
    if (props.editing) {
      form.category = props.editing.category
      form.title = props.editing.title
      form.organization = props.editing.organization
      form.role = props.editing.role
      form.start_date = props.editing.start_date
      form.end_date = props.editing.end_date || ''
      form.is_current = props.editing.is_current
      form.content_md = props.editing.content_md
      form.tagsText = props.editing.tags.join(', ')
    } else {
      form.category = 'project'
      form.title = ''
      form.organization = ''
      form.role = ''
      form.start_date = '2026-09'
      form.end_date = ''
      form.is_current = false
      form.content_md = '- '
      form.tagsText = ''
    }
  },
  { immediate: true }
)

function handleSubmit() {
  const tags = form.tagsText
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean)

  emit(
    'save',
    {
      category: form.category,
      title: form.title,
      organization: form.organization,
      role: form.role,
      start_date: form.start_date,
      end_date: form.is_current ? null : form.end_date || null,
      is_current: form.is_current,
      content_md: form.content_md,
      tags,
    },
    props.editing?.id
  )
}
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
    <div class="w-full max-w-lg rounded-xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
      <div class="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
        <h3 class="font-semibold text-slate-900">
          {{ editing ? '编辑母库经历' : '录入新经历至素材母库' }}
        </h3>
        <button type="button" class="text-slate-400 hover:text-slate-700" @click="emit('close')">
          <X class="h-5 w-5" />
        </button>
      </div>

      <form class="p-5 space-y-3.5 text-sm" @submit.prevent="handleSubmit">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">经历种类 *</label>
            <select
              v-model="form.category"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            >
              <option v-for="cat in ALL_CATEGORIES" :key="cat" :value="cat">
                {{ CATEGORY_META[cat].label }}
              </option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">标题 / 项目名称 *</label>
            <input
              v-model="form.title"
              required
              placeholder="如：Resume Workbench 工作台"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">学校 / 公司 / 组织</label>
            <input
              v-model="form.organization"
              placeholder="如：暨南大学"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">担任角色 / 成绩</label>
            <input
              v-model="form.role"
              placeholder="如：核心开发 / GPA 3.88"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        <div class="grid grid-cols-3 gap-3 items-end">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">开始年月 (YYYY-MM) *</label>
            <input
              v-model="form.start_date"
              required
              pattern="\d{4}-(0[1-9]|1[0-2])"
              placeholder="2026-09"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">结束年月 (YYYY-MM)</label>
            <input
              v-model="form.end_date"
              :disabled="form.is_current"
              pattern="\d{4}-(0[1-9]|1[0-2])"
              placeholder="2026-12"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono disabled:bg-slate-100 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <label class="flex items-center gap-2 pb-2 text-xs text-slate-700 cursor-pointer">
            <input v-model="form.is_current" type="checkbox" class="rounded border-slate-300" />
            至今（进行中）
          </label>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">
            详情描述（支持 `- ` 要点列表与 `**加粗**`）
          </label>
          <textarea
            v-model="form.content_md"
            rows="4"
            placeholder="- 使用 STAR 法则描述核心成果与量化指标..."
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">标签（逗号分隔）</label>
          <input
            v-model="form.tagsText"
            placeholder="FastAPI, Vue3, 隐私脱敏"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div class="flex justify-end gap-2 pt-2 border-t border-slate-100">
          <button
            type="button"
            class="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            @click="emit('close')"
          >
            取消
          </button>
          <button
            type="submit"
            class="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
          >
            保存到经历母库
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
