<script setup lang="ts">
import type { TemplatePresetMeta } from '../types/resume'

defineProps<{
  open: boolean
  mode: 'create' | 'edit'
  title: string
  jobCategory: string
  templateId?: string
  templates?: TemplatePresetMeta[]
}>()

const emit = defineEmits<{
  (e: 'update:title', value: string): void
  (e: 'update:jobCategory', value: string): void
  (e: 'update:templateId', value: string): void
  (e: 'close'): void
  (e: 'submit'): void
}>()
</script>

<template>
  <div
    v-if="open"
    class="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
  >
    <div class="w-full max-w-md rounded-xl bg-white p-5 shadow-2xl space-y-4">
      <h3 class="font-semibold text-slate-900">
        {{ mode === 'create' ? '创建新岗位简历版本' : '编辑简历名称与目标岗位' }}
      </h3>
      <form class="space-y-3 text-sm" @submit.prevent="emit('submit')">
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">简历版本名称 *</label>
          <input
            :value="title"
            required
            :placeholder="mode === 'create' ? '如：2026秋招-安全研发' : undefined"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            @input="emit('update:title', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">目标岗位分类 *</label>
          <input
            :value="jobCategory"
            required
            :placeholder="mode === 'create' ? '后端开发 / 安全研发 / 保研科研' : undefined"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            @input="emit('update:jobCategory', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div v-if="mode === 'create' && templates">
          <label class="block text-xs font-medium text-slate-600 mb-1">初始排版模板</label>
          <select
            :value="templateId"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            @change="emit('update:templateId', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="t in templates" :key="t.id" :value="t.id">{{ t.name }}</option>
          </select>
        </div>
        <div class="flex justify-end gap-2 pt-2">
          <button
            type="button"
            class="rounded-lg border border-slate-300 px-4 py-2 text-xs"
            @click="emit('close')"
          >
            取消
          </button>
          <button
            type="submit"
            class="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
          >
            {{ mode === 'create' ? '创建' : '保存修改' }}
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
