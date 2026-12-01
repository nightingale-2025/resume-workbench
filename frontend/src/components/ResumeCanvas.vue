<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Award,
  Briefcase,
  Globe,
  GraduationCap,
  GripVertical,
  Mail,
  MapPin,
  Pencil,
  Phone,
  RotateCcw,
  Trash2,
  UserRound,
} from 'lucide-vue-next'
import {
  CATEGORY_META,
  type ExperienceCategory,
  type MergedResumeItem,
  type ResumeDetail,
} from '../types/resume'

const props = defineProps<{
  resume: ResumeDetail
  zoom?: number
}>()

const emit = defineEmits<{
  (e: 'drop-experience', experienceId: number): void
  (e: 'remove-item', experienceId: number): void
  (e: 'reorder-item', category: ExperienceCategory, fromIdx: number, toIdx: number): void
  (e: 'move-section', category: ExperienceCategory, direction: -1 | 1): void
  (e: 'edit-override', item: MergedResumeItem): void
  (e: 'reset-override', experienceId: number): void
}>()

const sheetRef = ref<HTMLElement | null>(null)
const overflowMm = ref(0)
const isDragOverCanvas = ref(false)
const draggingItem = ref<{ category: ExperienceCategory; index: number } | null>(null)

let observer: ResizeObserver | null = null
const A4_HEIGHT_PX = 1122.5

function measureOverflow() {
  if (!sheetRef.value) return
  const h = sheetRef.value.scrollHeight
  if (h > A4_HEIGHT_PX + 6) {
    overflowMm.value = Math.round(((h - A4_HEIGHT_PX) / A4_HEIGHT_PX) * 297)
  } else {
    overflowMm.value = 0
  }
}

onMounted(() => {
  if (sheetRef.value && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => measureOverflow())
    observer.observe(sheetRef.value)
  }
  measureOverflow()
})

onBeforeUnmount(() => {
  observer?.disconnect()
})

const tpl = computed(() => props.resume.template_id || 'capsule')
const primaryColor = computed(() => props.resume.theme_config?.primaryColor || '#546e8f')
const showPhoto = computed(() => props.resume.theme_config?.showPhoto !== false)
const zoomScale = computed(() => props.zoom ?? 1)
const avatarUrl = computed(() => props.resume.profile.avatar_data_url || '')

const fontScaleClass = computed(() => {
  const scale = props.resume.theme_config?.fontSizeScale || 'normal'
  if (scale === 'compact') return 'text-[12px] leading-[1.48]'
  if (scale === 'relaxed') return 'text-[14px] leading-[1.68]'
  return 'text-[13px] leading-[1.56]'
})

const pagePaddingX = computed(() => `${props.resume.theme_config?.pageMarginMm ?? 14}mm`)

const activeSections = computed(() =>
  props.resume.section_order.filter((cat) => (props.resume.sections[cat] || []).length > 0)
)

const totalSelectedCount = computed(() =>
  props.resume.section_order.reduce((acc, cat) => acc + (props.resume.sections[cat]?.length || 0), 0)
)

// 决定条目行是否采用“时间在左 / 机构在中 / 职位或标题在右”的三列中式布局
const isDateLeftLayout = computed(() =>
  ['ribbon', 'classic', 'modern', 'sidebar', 'stripe'].includes(tpl.value)
)

function formatDuration(item: MergedResumeItem): string {
  const start = item.start_date.replace('-', '.')
  const end = item.is_current ? '至今' : item.end_date ? item.end_date.replace('-', '.') : ''
  return end ? `${start}-${end}` : start
}

function parseBulletLines(
  md: string
): Array<{ isBullet: boolean; segments: Array<{ text: string; bold: boolean }> }> {
  return (md || '')
    .split('\n')
    .map((raw) => raw.trim())
    .filter(Boolean)
    .map((line) => {
      const isBullet = line.startsWith('- ') || line.startsWith('* ')
      const clean = isBullet ? line.slice(2).trim() : line
      const parts = clean.split(/(\*\*[^*]+\*\*)/g).filter(Boolean)
      const segments = parts.map((p) =>
        p.startsWith('**') && p.endsWith('**')
          ? { text: p.slice(2, -2), bold: true }
          : { text: p, bold: false }
      )
      return { isBullet, segments }
    })
}

function onCanvasDragOver(e: DragEvent) {
  e.preventDefault()
  isDragOverCanvas.value = true
}

function onCanvasDragLeave() {
  isDragOverCanvas.value = false
}

function onCanvasDrop(e: DragEvent) {
  e.preventDefault()
  isDragOverCanvas.value = false
  const expIdStr = e.dataTransfer?.getData('application/x-experience-id')
  if (expIdStr) {
    const expId = Number(expIdStr)
    if (!Number.isNaN(expId)) emit('drop-experience', expId)
  }
}

function onItemDragStart(e: DragEvent, category: ExperienceCategory, index: number) {
  draggingItem.value = { category, index }
  e.dataTransfer?.setData('text/plain', `${category}:${index}`)
}

function onItemDrop(e: DragEvent, category: ExperienceCategory, targetIndex: number) {
  if (e.dataTransfer?.getData('application/x-experience-id')) return
  e.stopPropagation()
  e.preventDefault()
  if (
    draggingItem.value &&
    draggingItem.value.category === category &&
    draggingItem.value.index !== targetIndex
  ) {
    emit('reorder-item', category, draggingItem.value.index, targetIndex)
  }
  draggingItem.value = null
}

function onItemDragEnd() {
  draggingItem.value = null
}
</script>

<template>
  <div class="flex flex-col items-center gap-3 w-full">
    <!-- A4 单页溢出预警提示（FR-09） -->
    <div
      v-if="overflowMm > 0"
      class="no-print w-full max-w-[210mm] flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs text-amber-800 shadow-xs"
    >
      <AlertTriangle class="h-4 w-4 shrink-0 text-amber-600" />
      <span>
        内容已超出标准 A4 单页约 <strong>{{ overflowMm }} mm</strong>，建议切换“紧凑字号”或精简部分条目以保持标准一页纸效果。
      </span>
    </div>

    <!-- A4 简历画布（支持屏幕缩放，打印时自动还原 100% 标准 A4） -->
    <div
      ref="sheetRef"
      class="a4-sheet relative w-[210mm] min-h-[297mm] bg-white shadow-lg border transition-all overflow-hidden flex flex-col origin-top"
      :class="[
        fontScaleClass,
        isDragOverCanvas ? 'border-blue-500 ring-4 ring-blue-100' : 'border-slate-200',
      ]"
      :style="zoomScale !== 1 ? { transform: `scale(${zoomScale})` } : undefined"
      @dragover="onCanvasDragOver"
      @dragleave="onCanvasDragLeave"
      @drop="onCanvasDrop"
    >
      <!-- =================================================================== -->
      <!-- 模板 5（sidebar）：左侧通高主题色装饰竖条（参考图 5）                 -->
      <!-- =================================================================== -->
      <div
        v-if="tpl === 'sidebar'"
        class="absolute left-0 top-0 bottom-0 w-[10mm]"
        :style="{ backgroundColor: primaryColor }"
      />

      <!-- =================================================================== -->
      <!-- 模板 1（capsule）：胶囊蓝灰经典顶栏 + 左侧引导线（参考图 1）          -->
      <!-- =================================================================== -->
      <template v-if="tpl === 'capsule'">
        <div class="pt-5">
          <div
            class="w-[62%] rounded-r-full px-10 py-4 text-white flex items-center gap-4 shadow-xs"
            :style="{ backgroundColor: primaryColor }"
          >
            <span class="text-2xl font-bold tracking-[0.2em]">求职简历</span>
            <div class="border-l border-white/50 pl-3 leading-tight">
              <div class="text-xs font-semibold tracking-wider uppercase">PERSONAL RESUME</div>
              <div class="text-[10px] opacity-85 mt-0.5">{{ resume.job_category }} · 持续精进</div>
            </div>
          </div>
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 模板 2（ribbon）：折角蓝金双色商务顶栏（参考图 2）                    -->
      <!-- =================================================================== -->
      <template v-else-if="tpl === 'ribbon'">
        <div class="pt-6 pb-3" :style="{ paddingLeft: pagePaddingX, paddingRight: pagePaddingX }">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-3">
              <span class="text-3xl font-bold tracking-wider" :style="{ color: primaryColor }">
                个人简历
              </span>
              <div class="border-l-2 pl-3 leading-tight" :style="{ borderColor: primaryColor }">
                <div class="text-[11px] text-slate-500">细心从每一个小细节开始</div>
                <div class="text-base font-medium tracking-wide" :style="{ color: primaryColor }">
                  Personal resume
                </div>
              </div>
            </div>
            <div class="flex items-center gap-2">
              <span class="flex h-7 w-7 items-center justify-center rounded-full bg-[#b78f56] text-white">
                <GraduationCap class="h-4 w-4" />
              </span>
              <span class="flex h-7 w-7 items-center justify-center rounded-full bg-[#b78f56] text-white">
                <Briefcase class="h-4 w-4" />
              </span>
              <span class="flex h-7 w-7 items-center justify-center rounded-full bg-[#b78f56] text-white">
                <Award class="h-4 w-4" />
              </span>
            </div>
          </div>
        </div>
        <!-- 蓝金双色斜切彩条 -->
        <div class="flex h-3 w-full">
          <div
            class="w-[58%] h-full"
            :style="{
              backgroundColor: primaryColor,
              clipPath: 'polygon(0 0, 96% 0, 100% 100%, 0 100%)',
            }"
          />
          <div
            class="flex-1 h-full -ml-3 bg-[#b78f56]"
            style="clip-path: polygon(3% 0, 100% 0, 100% 100%, 0 100%)"
          />
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 模板 3（classic）：极简学院顶部深色通栏（参考图 3）                   -->
      <!-- =================================================================== -->
      <template v-else-if="tpl === 'classic'">
        <div class="flex h-6 w-full" :style="{ backgroundColor: primaryColor }">
          <div class="w-[11mm] h-full" />
          <div class="w-1.5 h-full bg-white" />
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 模板 4（modern）：深栏中英商务顶栏（参考图 4）                        -->
      <!-- =================================================================== -->
      <template v-else-if="tpl === 'modern'">
        <div class="relative pt-5">
          <div
            class="absolute right-8 top-4 px-3 py-1 text-[11px] font-semibold tracking-wider text-white uppercase"
            :style="{ backgroundColor: primaryColor }"
          >
            PERSONAL RESUME
          </div>

          <div
            class="flex items-end gap-6 pb-3"
            :style="{ paddingLeft: pagePaddingX, paddingRight: pagePaddingX }"
          >
            <div
              v-if="showPhoto"
              class="w-[24mm] h-[31mm] shrink-0 overflow-hidden rounded-xs border-2 border-white shadow-md bg-slate-100 flex flex-col items-center justify-center text-slate-400 z-10 -mb-8"
            >
              <img v-if="avatarUrl" :src="avatarUrl" alt="证件照" class="h-full w-full object-cover" />
              <template v-else>
                <UserRound class="h-8 w-8 opacity-50" />
                <span class="text-[10px] mt-1">证件照</span>
              </template>
            </div>
            <div class="pb-1">
              <h1 class="text-2xl font-bold tracking-wider" :style="{ color: primaryColor }">
                {{ resume.profile.name || '未填写姓名' }}
              </h1>
              <p class="text-xs text-slate-600 mt-0.5">求职意向：{{ resume.job_category }}</p>
              <div class="mt-2 h-0.5 w-40" :style="{ backgroundColor: primaryColor }" />
            </div>
          </div>

          <!-- 深灰联系方式通栏 -->
          <div
            class="bg-[#2f333a] text-white/95 py-2 text-xs flex flex-wrap items-center gap-x-6 gap-y-1"
            :style="{
              paddingLeft: showPhoto ? '46mm' : pagePaddingX,
              paddingRight: pagePaddingX,
            }"
          >
            <span v-if="resume.profile.phone" class="inline-flex items-center gap-1.5">
              <Phone class="h-3.5 w-3.5 opacity-80" /> 手机：{{ resume.profile.phone }}
            </span>
            <span v-if="resume.profile.email" class="inline-flex items-center gap-1.5">
              <Mail class="h-3.5 w-3.5 opacity-80" /> 邮箱：{{ resume.profile.email }}
            </span>
            <span v-if="resume.profile.location" class="inline-flex items-center gap-1.5">
              <MapPin class="h-3.5 w-3.5 opacity-80" /> 城市：{{ resume.profile.location }}
            </span>
            <span
              v-for="link in resume.profile.links.slice(0, 2)"
              :key="link.url"
              class="inline-flex items-center gap-1.5"
            >
              <Globe class="h-3.5 w-3.5 opacity-80" /> {{ link.label }}：{{ link.url }}
            </span>
          </div>
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 模板 5（sidebar）：左竖条名片风顶栏（参考图 5）                       -->
      <!-- =================================================================== -->
      <template v-else-if="tpl === 'sidebar'">
        <div
          class="pt-7 pb-3 flex items-center gap-6"
          :style="{ paddingLeft: '20mm', paddingRight: pagePaddingX }"
        >
          <div
            v-if="showPhoto"
            class="w-[24mm] h-[30mm] shrink-0 overflow-hidden border border-slate-200 bg-slate-50 flex flex-col items-center justify-center text-slate-400"
          >
            <img v-if="avatarUrl" :src="avatarUrl" alt="证件照" class="h-full w-full object-cover" />
            <template v-else>
              <UserRound class="h-8 w-8 opacity-50" />
              <span class="text-[10px] mt-1">证件照</span>
            </template>
          </div>
          <div class="flex-1 space-y-3">
            <div
              class="rounded-md px-5 py-2.5 text-white flex items-baseline justify-between"
              :style="{ backgroundColor: primaryColor }"
            >
              <h1 class="text-xl font-bold tracking-[0.2em]">
                {{ resume.profile.name || '未填写姓名' }}
              </h1>
              <span class="text-xs opacity-95">应聘岗位：{{ resume.job_category }}</span>
            </div>
            <div class="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs text-slate-700">
              <div v-if="resume.profile.phone" class="flex items-center gap-2">
                <span
                  class="flex h-5 w-5 items-center justify-center rounded-full border"
                  :style="{ borderColor: primaryColor, color: primaryColor }"
                >
                  <Phone class="h-3 w-3" />
                </span>
                <span>电话：{{ resume.profile.phone }}</span>
              </div>
              <div v-if="resume.profile.email" class="flex items-center gap-2">
                <span
                  class="flex h-5 w-5 items-center justify-center rounded-full border"
                  :style="{ borderColor: primaryColor, color: primaryColor }"
                >
                  <Mail class="h-3 w-3" />
                </span>
                <span class="truncate">邮箱：{{ resume.profile.email }}</span>
              </div>
              <div v-if="resume.profile.location" class="flex items-center gap-2">
                <span
                  class="flex h-5 w-5 items-center justify-center rounded-full border"
                  :style="{ borderColor: primaryColor, color: primaryColor }"
                >
                  <MapPin class="h-3 w-3" />
                </span>
                <span>住址：{{ resume.profile.location }}</span>
              </div>
              <div
                v-for="link in resume.profile.links.slice(0, 1)"
                :key="link.url"
                class="flex items-center gap-2"
              >
                <span
                  class="flex h-5 w-5 items-center justify-center rounded-full border"
                  :style="{ borderColor: primaryColor, color: primaryColor }"
                >
                  <Globe class="h-3 w-3" />
                </span>
                <span class="truncate">{{ link.label }}：{{ link.url }}</span>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 模板 6（stripe）：双竖杠灰底条纹顶栏（参考图 6）                      -->
      <!-- =================================================================== -->
      <template v-else-if="tpl === 'stripe'">
        <div class="pt-6 pb-3" :style="{ paddingLeft: pagePaddingX, paddingRight: pagePaddingX }">
          <div class="flex items-start gap-6">
            <div
              v-if="showPhoto"
              class="w-[23mm] h-[29mm] shrink-0 overflow-hidden border border-slate-200 bg-slate-50 flex flex-col items-center justify-center text-slate-400"
            >
              <img v-if="avatarUrl" :src="avatarUrl" alt="证件照" class="h-full w-full object-cover" />
              <template v-else>
                <UserRound class="h-7 w-7 opacity-50" />
                <span class="text-[10px] mt-1">证件照</span>
              </template>
            </div>
            <div class="flex-1 space-y-3">
              <div class="flex items-center justify-between">
                <div>
                  <h1 class="text-2xl font-bold text-slate-900 tracking-wider">
                    {{ resume.profile.name || '未填写姓名' }}
                  </h1>
                  <p class="text-xs text-slate-600 mt-0.5">求职意向：{{ resume.job_category }}</p>
                </div>
                <div class="flex items-center gap-1">
                  <span class="w-1.5 h-8" :style="{ backgroundColor: primaryColor }" />
                  <span
                    class="px-6 py-1.5 text-white text-sm font-semibold tracking-[0.2em]"
                    :style="{ backgroundColor: primaryColor }"
                  >
                    个人简历
                  </span>
                  <span class="w-1.5 h-8" :style="{ backgroundColor: primaryColor }" />
                </div>
              </div>
              <div class="grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-slate-700">
                <div v-if="resume.profile.location" class="flex items-center gap-1.5">
                  <MapPin class="h-3.5 w-3.5" :style="{ color: primaryColor }" />
                  住址：{{ resume.profile.location }}
                </div>
                <div v-if="resume.profile.phone" class="flex items-center gap-1.5">
                  <Phone class="h-3.5 w-3.5" :style="{ color: primaryColor }" />
                  电话：{{ resume.profile.phone }}
                </div>
                <div v-if="resume.profile.email" class="flex items-center gap-1.5">
                  <Mail class="h-3.5 w-3.5" :style="{ color: primaryColor }" />
                  邮箱：{{ resume.profile.email }}
                </div>
                <div
                  v-for="link in resume.profile.links.slice(0, 1)"
                  :key="link.url"
                  class="flex items-center gap-1.5 truncate"
                >
                  <Globe class="h-3.5 w-3.5 shrink-0" :style="{ color: primaryColor }" />
                  <span class="truncate">{{ link.label }}：{{ link.url }}</span>
                </div>
              </div>
            </div>
          </div>
          <!-- 双色分割横线 -->
          <div class="mt-4 flex items-center gap-1 h-1">
            <div class="w-1/2 h-full" :style="{ backgroundColor: primaryColor }" />
            <div class="w-1/2 h-full bg-slate-700" />
          </div>
        </div>
      </template>

      <!-- =================================================================== -->
      <!-- 公共主体内容区                                                      -->
      <!-- =================================================================== -->
      <div
        class="flex-1 py-4 space-y-4 relative"
        :style="{
          paddingLeft: tpl === 'sidebar' ? '20mm' : pagePaddingX,
          paddingRight: pagePaddingX,
        }"
      >
        <!-- 模板 1 & 2 的左侧细竖引导线 -->
        <div
          v-if="tpl === 'capsule' || tpl === 'ribbon'"
          class="pointer-events-none absolute top-0 bottom-5 w-px bg-slate-200"
          :style="{ left: `calc(${pagePaddingX} + 10px)` }"
        />

        <!-- 基本信息块（模板 1/2/3 需要独立基本信息板块，4/5/6 已整合在顶栏） -->
        <section v-if="tpl === 'capsule' || tpl === 'ribbon' || tpl === 'classic'" class="space-y-2.5">
          <!-- 板块标题按模板样式渲染 -->
          <div v-if="tpl === 'capsule'" class="flex items-center gap-2 relative">
            <span
              class="rounded-full px-4 py-0.5 text-xs font-semibold text-white tracking-wider shrink-0"
              :style="{ backgroundColor: primaryColor }"
            >
              基本信息
            </span>
            <div class="flex-1 h-px bg-slate-300" />
          </div>
          <div v-else-if="tpl === 'ribbon'" class="flex items-end relative">
            <span
              class="px-4 py-1 pr-7 text-xs font-semibold text-white tracking-wider shrink-0"
              :style="{
                backgroundColor: primaryColor,
                clipPath: 'polygon(0 0, 86% 0, 100% 100%, 0 100%)',
              }"
            >
              基本信息
            </span>
            <div class="flex-1 h-px bg-slate-400" />
          </div>
          <div v-else class="border-b pb-1" :style="{ borderColor: primaryColor }">
            <h2 class="text-sm font-bold tracking-wider" :style="{ color: primaryColor }">
              &lt;&lt;&lt;&nbsp; 个人信息
            </h2>
          </div>

          <div
            class="flex items-start justify-between gap-5"
            :class="tpl === 'capsule' || tpl === 'ribbon' ? 'pl-5' : 'pl-2'"
          >
            <div class="flex-1 grid grid-cols-2 gap-x-6 gap-y-1.5 text-slate-700">
              <div><span class="text-slate-500">姓&nbsp;&nbsp;&nbsp;&nbsp;名：</span>{{ resume.profile.name || '未填写' }}</div>
              <div><span class="text-slate-500">求职意向：</span>{{ resume.job_category }}</div>
              <div v-if="resume.profile.phone"><span class="text-slate-500">手&nbsp;&nbsp;&nbsp;&nbsp;机：</span>{{ resume.profile.phone }}</div>
              <div v-if="resume.profile.email"><span class="text-slate-500">邮&nbsp;&nbsp;&nbsp;&nbsp;箱：</span>{{ resume.profile.email }}</div>
              <div v-if="resume.profile.location"><span class="text-slate-500">地&nbsp;&nbsp;&nbsp;&nbsp;址：</span>{{ resume.profile.location }}</div>
              <div v-for="link in resume.profile.links.slice(0, 2)" :key="link.url" class="truncate">
                <span class="text-slate-500">{{ link.label }}：</span>{{ link.url }}
              </div>
            </div>
            <div
              v-if="showPhoto"
              class="w-[23mm] h-[29mm] shrink-0 overflow-hidden border border-slate-200 bg-slate-50 flex flex-col items-center justify-center text-slate-400"
            >
              <img v-if="avatarUrl" :src="avatarUrl" alt="证件照" class="h-full w-full object-cover" />
              <template v-else>
                <UserRound class="h-7 w-7 opacity-50" />
                <span class="text-[10px] mt-1">证件照</span>
              </template>
            </div>
          </div>
        </section>

        <!-- 个人简介 / 自我评价 -->
        <section v-if="resume.profile.summary?.trim()" class="space-y-1.5">
          <!-- 6 种模板板块头 -->
          <div v-if="tpl === 'capsule'" class="flex items-center gap-2 relative">
            <span
              class="rounded-full px-4 py-0.5 text-xs font-semibold text-white tracking-wider shrink-0"
              :style="{ backgroundColor: primaryColor }"
            >
              自我评价
            </span>
            <div class="flex-1 h-px bg-slate-300" />
          </div>
          <div v-else-if="tpl === 'ribbon'" class="flex items-end relative">
            <span
              class="px-4 py-1 pr-7 text-xs font-semibold text-white tracking-wider shrink-0"
              :style="{
                backgroundColor: primaryColor,
                clipPath: 'polygon(0 0, 86% 0, 100% 100%, 0 100%)',
              }"
            >
              自我评价
            </span>
            <div class="flex-1 h-px bg-slate-400" />
          </div>
          <div v-else-if="tpl === 'classic'" class="border-b pb-1" :style="{ borderColor: primaryColor }">
            <h2 class="text-sm font-bold tracking-wider" :style="{ color: primaryColor }">
              &lt;&lt;&lt;&nbsp; 自我评价
            </h2>
          </div>
          <div v-else-if="tpl === 'modern'" class="border-b border-slate-300 pb-1 flex items-baseline gap-2">
            <h2 class="text-[15px] font-bold" :style="{ color: primaryColor }">自我评价</h2>
            <span class="text-xs text-slate-400">/ Summary</span>
          </div>
          <div v-else-if="tpl === 'sidebar'" class="border-b border-slate-300 pb-1">
            <span
              class="inline-block rounded-xs px-3 py-0.5 text-xs font-semibold text-white tracking-wider"
              :style="{ backgroundColor: primaryColor }"
            >
              自我评价
            </span>
          </div>
          <div v-else class="flex items-center bg-slate-100">
            <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
            <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
            <span
              class="px-4 py-1 text-xs font-semibold text-white tracking-wider"
              :style="{ backgroundColor: primaryColor }"
            >
              自我评价
            </span>
          </div>

          <p
            class="text-slate-700"
            :class="tpl === 'capsule' || tpl === 'ribbon' ? 'pl-5' : 'pl-1'"
          >
            {{ resume.profile.summary }}
          </p>
        </section>

        <!-- 空状态拖放引导 -->
        <div
          v-if="totalSelectedCount === 0"
          class="no-print h-56 rounded-xl border-2 border-dashed border-slate-300 flex flex-col items-center justify-center text-slate-400 text-sm"
        >
          <p>将左侧经历素材卡片拖拽到此处，或点击卡片“+ 加入简历”</p>
        </div>

        <!-- 动态经历板块列表 -->
        <section v-for="(cat, sIdx) in activeSections" :key="cat" class="space-y-2">
          <!-- 板块标题头（按 6 套参考模板精确还原） -->
          <div class="flex items-center justify-between gap-2 relative">
            <!-- 1. capsule 胶囊蓝灰 -->
            <div v-if="tpl === 'capsule'" class="flex-1 flex items-center gap-2">
              <span
                class="rounded-full px-4 py-0.5 text-xs font-semibold text-white tracking-wider shrink-0"
                :style="{ backgroundColor: primaryColor }"
              >
                {{ CATEGORY_META[cat].label }}
              </span>
              <div class="flex-1 h-px bg-slate-300" />
            </div>

            <!-- 2. ribbon 折角蓝金 -->
            <div v-else-if="tpl === 'ribbon'" class="flex-1 flex items-end">
              <span
                class="px-4 py-1 pr-7 text-xs font-semibold text-white tracking-wider shrink-0"
                :style="{
                  backgroundColor: primaryColor,
                  clipPath: 'polygon(0 0, 86% 0, 100% 100%, 0 100%)',
                }"
              >
                {{ CATEGORY_META[cat].label }}
              </span>
              <div class="flex-1 h-px bg-slate-400" />
            </div>

            <!-- 3. classic 极简学院线条 <<< -->
            <div
              v-else-if="tpl === 'classic'"
              class="flex-1 border-b pb-1"
              :style="{ borderColor: primaryColor }"
            >
              <h2 class="text-sm font-bold tracking-wider" :style="{ color: primaryColor }">
                &lt;&lt;&lt;&nbsp; {{ CATEGORY_META[cat].label }}
              </h2>
            </div>

            <!-- 4. modern 深栏中英双语 -->
            <div
              v-else-if="tpl === 'modern'"
              class="flex-1 border-b border-slate-300 pb-1 flex items-baseline gap-2"
            >
              <h2 class="text-[15px] font-bold" :style="{ color: primaryColor }">
                {{ CATEGORY_META[cat].label }}
              </h2>
              <span class="text-xs text-slate-400">/ {{ CATEGORY_META[cat].enLabel }}</span>
            </div>

            <!-- 5. sidebar 左竖条圆角标签 -->
            <div v-else-if="tpl === 'sidebar'" class="flex-1 border-b border-slate-300 pb-1">
              <span
                class="inline-block rounded-xs px-3 py-0.5 text-xs font-semibold text-white tracking-wider"
                :style="{ backgroundColor: primaryColor }"
              >
                {{ CATEGORY_META[cat].label }}
              </span>
            </div>

            <!-- 6. stripe 双竖杠灰底条 -->
            <div v-else class="flex-1 flex items-center bg-slate-100">
              <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
              <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
              <span
                class="px-4 py-1 text-xs font-semibold text-white tracking-wider"
                :style="{ backgroundColor: primaryColor }"
              >
                {{ CATEGORY_META[cat].label }}
              </span>
            </div>

            <!-- 板块上/下移控制（打印隐藏） -->
            <div class="no-print flex items-center gap-0.5 shrink-0">
              <button
                type="button"
                class="p-0.5 text-slate-400 hover:text-slate-700 disabled:opacity-30"
                :disabled="sIdx === 0"
                title="板块上移"
                @click="emit('move-section', cat, -1)"
              >
                <ArrowUp class="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                class="p-0.5 text-slate-400 hover:text-slate-700 disabled:opacity-30"
                :disabled="sIdx === activeSections.length - 1"
                title="板块下移"
                @click="emit('move-section', cat, 1)"
              >
                <ArrowDown class="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <!-- 板块内各条经历（支持拖拽重排与悬浮操作） -->
          <div :class="tpl === 'capsule' || tpl === 'ribbon' ? 'pl-5' : 'pl-1'" class="space-y-2.5">
            <div
              v-for="(item, idx) in resume.sections[cat]"
              :key="item.experience_id"
              draggable="true"
              class="group relative rounded-md p-1.5 -mx-1.5 hover:bg-slate-50/90 transition-colors"
              @dragstart="onItemDragStart($event, cat, idx)"
              @dragover.prevent
              @drop="onItemDrop($event, cat, idx)"
              @dragend="onItemDragEnd"
            >
              <!-- 经典中式三列对齐标题行 -->
              <div
                v-if="isDateLeftLayout"
                class="grid grid-cols-[120px_1fr_auto] items-baseline gap-3 font-semibold"
                :style="tpl === 'modern' || tpl === 'sidebar' ? { color: primaryColor } : { color: '#1e293b' }"
              >
                <div class="flex items-center gap-1 font-mono text-xs shrink-0">
                  <GripVertical class="no-print h-3.5 w-3.5 text-slate-300 group-hover:text-slate-500 cursor-grab shrink-0" />
                  <span>{{ formatDuration(item) }}</span>
                </div>
                <div class="flex items-center gap-1.5 flex-wrap">
                  <span>{{ item.display_title }}</span>
                  <span v-if="item.organization" class="font-normal text-slate-600">
                    · {{ item.organization }}
                  </span>
                  <span
                    v-if="item.is_overridden"
                    class="no-print rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                  >
                    已局部覆写
                  </span>
                </div>
                <div class="text-xs text-right shrink-0">{{ item.role }}</div>
              </div>

              <!-- 胶囊风三列对齐（左标题 / 中机构 / 右时间） -->
              <div v-else class="flex items-baseline justify-between gap-3">
                <div class="flex items-center gap-1.5 flex-wrap">
                  <GripVertical class="no-print h-3.5 w-3.5 text-slate-300 group-hover:text-slate-500 cursor-grab shrink-0" />
                  <span class="font-semibold" :style="{ color: primaryColor }">
                    {{ item.display_title }}
                  </span>
                  <span v-if="item.organization" class="text-slate-600">· {{ item.organization }}</span>
                  <span v-if="item.role" class="text-slate-500 text-xs">（{{ item.role }}）</span>
                  <span
                    v-if="item.is_overridden"
                    class="no-print rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                  >
                    已局部覆写
                  </span>
                </div>
                <span class="text-xs font-mono shrink-0" :style="{ color: primaryColor }">
                  {{ formatDuration(item) }}
                </span>
              </div>

              <!-- Markdown 要点正文 -->
              <div class="mt-1 space-y-0.5 pl-4 text-slate-700">
                <div
                  v-for="(line, lIdx) in parseBulletLines(item.display_content_md)"
                  :key="lIdx"
                  class="flex gap-1.5"
                >
                  <span v-if="line.isBullet" class="text-slate-400">•</span>
                  <p>
                    <template v-for="(seg, segIdx) in line.segments" :key="segIdx">
                      <strong v-if="seg.bold" class="font-semibold text-slate-900">{{ seg.text }}</strong>
                      <span v-else>{{ seg.text }}</span>
                    </template>
                  </p>
                </div>
              </div>

              <!-- 悬浮快捷操作条（打印隐藏） -->
              <div class="no-print hidden group-hover:flex items-center gap-1 absolute right-1.5 top-1 bg-white/95 border border-slate-200 rounded px-1 py-0.5 shadow-xs">
                <button
                  type="button"
                  class="p-1 text-slate-500 hover:text-blue-600"
                  title="局部微调本简历描述"
                  @click="emit('edit-override', item)"
                >
                  <Pencil class="h-3.5 w-3.5" />
                </button>
                <button
                  v-if="item.is_overridden"
                  type="button"
                  class="p-1 text-amber-600 hover:text-amber-800"
                  title="恢复同步母库内容"
                  @click="emit('reset-override', item.experience_id)"
                >
                  <RotateCcw class="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  class="p-1 text-slate-400 hover:text-rose-600"
                  title="从当前简历移出（不删除母库）"
                  @click="emit('remove-item', item.experience_id)"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- 模板 3（classic）：底部深色通栏收尾（参考图 3） -->
      <div
        v-if="tpl === 'classic'"
        class="mx-8 mb-6 h-4"
        :style="{ backgroundColor: primaryColor }"
      />
    </div>
  </div>
</template>
