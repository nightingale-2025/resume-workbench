<script setup lang="ts">
import { reactive, watch } from 'vue'
import { Plus, Trash2, X } from 'lucide-vue-next'
import type { UserProfile } from '../types/resume'

const props = defineProps<{
  open: boolean
  profile: UserProfile
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'save', payload: UserProfile): void
}>()

const form = reactive<UserProfile>({
  name: '',
  phone: '',
  email: '',
  location: '',
  links: [],
  summary: '',
})

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return
    form.name = props.profile.name
    form.phone = props.profile.phone
    form.email = props.profile.email
    form.location = props.profile.location
    form.summary = props.profile.summary
    form.links = props.profile.links.map((l) => ({ ...l }))
  },
  { immediate: true }
)

function addLink() {
  if (form.links.length >= 5) return
  form.links.push({ label: 'GitHub', url: 'https://' })
}

function removeLink(idx: number) {
  form.links.splice(idx, 1)
}

function handleSubmit() {
  emit('save', {
    name: form.name,
    phone: form.phone,
    email: form.email,
    location: form.location,
    summary: form.summary,
    links: form.links.filter((l) => l.label.trim() && l.url.trim()),
  })
}
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
    <div class="w-full max-w-lg rounded-xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
      <div class="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
        <h3 class="font-semibold text-slate-900">个人基础信息（自动纳入本地脱敏检测源）</h3>
        <button type="button" class="text-slate-400 hover:text-slate-700" @click="emit('close')">
          <X class="h-5 w-5" />
        </button>
      </div>

      <form class="p-5 space-y-3.5 text-sm" @submit.prevent="handleSubmit">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">姓名</label>
            <input
              v-model="form.name"
              placeholder="如：林清风"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">所在城市</label>
            <input
              v-model="form.location"
              placeholder="如：广州"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">手机号（11 位校验）</label>
            <input
              v-model="form.phone"
              placeholder="13800138000"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">电子邮箱</label>
            <input
              v-model="form.email"
              placeholder="name@jnu.edu.cn"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-xs font-medium text-slate-600">个人主页 / 仓库链接（最多 5 条）</label>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700"
              :disabled="form.links.length >= 5"
              @click="addLink"
            >
              <Plus class="h-3.5 w-3.5" /> 新增链接
            </button>
          </div>
          <div class="space-y-2">
            <div v-for="(link, idx) in form.links" :key="idx" class="flex gap-2">
              <input
                v-model="link.label"
                placeholder="标签"
                class="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                v-model="link.url"
                placeholder="https://github.com/..."
                class="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
              />
              <button
                type="button"
                class="p-1.5 text-slate-400 hover:text-rose-600"
                @click="removeLink(idx)"
              >
                <Trash2 class="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">个人简介</label>
          <textarea
            v-model="form.summary"
            rows="3"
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
            保存基础信息
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
