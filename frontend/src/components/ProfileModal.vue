<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { Plus, Trash2, Upload, UserRound, X } from 'lucide-vue-next'
import type { UserProfile } from '../types/resume'

const props = defineProps<{
  open: boolean
  profile: UserProfile
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'save', payload: UserProfile): void
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
const photoError = ref('')

const form = reactive<UserProfile>({
  name: '',
  phone: '',
  email: '',
  location: '',
  links: [],
  summary: '',
  avatar_data_url: '',
})

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) return
    photoError.value = ''
    form.name = props.profile.name
    form.phone = props.profile.phone
    form.email = props.profile.email
    form.location = props.profile.location
    form.summary = props.profile.summary
    form.avatar_data_url = props.profile.avatar_data_url || ''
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

function triggerPhotoPick() {
  fileInputRef.value?.click()
}

/**
 * 在浏览器本地将用户上传的证件照等比缩放为轻量 JPEG（最大 320x420），
 * 既保证 A4 清晰度又控制本地数据库体积。
 */
function handlePhotoFileChange(event: Event) {
  photoError.value = ''
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    photoError.value = '仅支持 JPG / PNG / WebP 格式图片'
    input.value = ''
    return
  }

  const reader = new FileReader()
  reader.onload = () => {
    const img = new Image()
    img.onload = () => {
      const maxW = 320
      const maxH = 420
      const ratio = Math.min(maxW / img.width, maxH / img.height, 1)
      const w = Math.max(1, Math.round(img.width * ratio))
      const h = Math.max(1, Math.round(img.height * ratio))

      const canvas = document.createElement('canvas')
      canvas.width = w
      canvas.height = h
      const ctx = canvas.getContext('2d')
      if (!ctx) {
        form.avatar_data_url = String(reader.result || '')
        return
      }
      ctx.fillStyle = '#ffffff'
      ctx.fillRect(0, 0, w, h)
      ctx.drawImage(img, 0, 0, w, h)
      form.avatar_data_url = canvas.toDataURL('image/jpeg', 0.88)
    }
    img.src = String(reader.result || '')
  }
  reader.readAsDataURL(file)
  input.value = ''
}

function clearPhoto() {
  form.avatar_data_url = ''
}

function handleSubmit() {
  emit('save', {
    name: form.name,
    phone: form.phone,
    email: form.email,
    location: form.location,
    summary: form.summary,
    avatar_data_url: form.avatar_data_url || '',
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

      <form class="p-5 space-y-3.5 text-sm max-h-[82vh] overflow-y-auto" @submit.prevent="handleSubmit">
        <!-- 证件照上传与预览 -->
        <div class="flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
          <div class="h-20 w-16 shrink-0 overflow-hidden rounded-md border border-slate-300 bg-white flex items-center justify-center text-slate-400">
            <img
              v-if="form.avatar_data_url"
              :src="form.avatar_data_url"
              alt="证件照预览"
              class="h-full w-full object-cover"
            />
            <UserRound v-else class="h-7 w-7 opacity-50" />
          </div>
          <div class="flex-1 space-y-1.5">
            <div class="text-xs font-semibold text-slate-800">个人证件照（仅本地存储，脱敏导出给 AI 时不包含照片）</div>
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                @click="triggerPhotoPick"
              >
                <Upload class="h-3.5 w-3.5" /> 上传本地照片
              </button>
              <button
                v-if="form.avatar_data_url"
                type="button"
                class="rounded-lg px-2 py-1 text-xs text-rose-600 hover:bg-rose-50"
                @click="clearPhoto"
              >
                清除照片
              </button>
            </div>
            <p v-if="photoError" class="text-[11px] text-rose-600">{{ photoError }}</p>
            <p v-else class="text-[11px] text-slate-500">支持 JPG/PNG/WebP，浏览器自动本地压缩，适配全部 6 套模板。</p>
          </div>
          <input
            ref="fileInputRef"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            class="hidden"
            @change="handlePhotoFileChange"
          />
        </div>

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
