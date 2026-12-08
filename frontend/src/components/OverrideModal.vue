<script setup lang="ts">
defineProps<{
  open: boolean
  resumeTitle?: string
  title: string
  contentMd: string
}>()

const emit = defineEmits<{
  (e: 'update:title', value: string): void
  (e: 'update:contentMd', value: string): void
  (e: 'close'): void
  (e: 'submit'): void
}>()
</script>

<template>
  <div
    v-if="open"
    class="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
  >
    <div class="w-full max-w-lg rounded-xl bg-white p-5 shadow-2xl space-y-4">
      <div>
        <h3 class="font-semibold text-slate-900">局部覆写本简历条目（不影响经历母库）</h3>
        <p class="text-xs text-slate-500 mt-0.5">
          只修改需要为「{{ resumeTitle }}」定制的字段。清空某一项即可恢复该项与母库同步。
        </p>
      </div>
      <form class="space-y-3 text-sm" @submit.prevent="emit('submit')">
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">本版本展示标题</label>
          <input
            :value="title"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            @input="emit('update:title', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">本版本展示正文（Markdown）</label>
          <textarea
            :value="contentMd"
            rows="5"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            @input="emit('update:contentMd', ($event.target as HTMLTextAreaElement).value)"
          />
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
            class="rounded-lg bg-amber-600 px-4 py-2 text-xs font-medium text-white hover:bg-amber-700"
          >
            保存局部覆写
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
