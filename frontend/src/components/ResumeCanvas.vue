<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  GripVertical,
  Pencil,
  RotateCcw,
  Trash2,
} from 'lucide-vue-next'
import {
  CATEGORY_META,
  type ExperienceCategory,
  type MergedResumeItem,
  type ResumeDetail,
} from '../types/resume'

const props = defineProps<{
  resume: ResumeDetail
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

// 96dpi 下 A4 高度 297mm ≈ 1122.5px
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

const fontScaleClass = computed(() => {
  const scale = props.resume.theme_config?.fontSizeScale || 'normal'
  if (scale === 'compact') return 'text-[12px] leading-[1.45]'
  if (scale === 'relaxed') return 'text-[14px] leading-[1.68]'
  return 'text-[13px] leading-[1.55]'
})

const primaryColor = computed(() => props.resume.theme_config?.primaryColor || '#1d4ed8')

const marginStyle = computed(() => {
  const mm = props.resume.theme_config?.pageMarginMm ?? 14
  return { padding: `${mm}mm` }
})

const activeSections = computed(() =>
  props.resume.section_order.filter((cat) => (props.resume.sections[cat] || []).length > 0)
)

const totalSelectedCount = computed(() =>
  props.resume.section_order.reduce((acc, cat) => acc + (props.resume.sections[cat]?.length || 0), 0)
)

function formatDuration(item: MergedResumeItem): string {
  const end = item.is_current ? '至今' : item.end_date || ''
  return end ? `${item.start_date} ~ ${end}` : item.start_date
}

function parseBulletLines(md: string): Array<{ isBullet: boolean; segments: Array<{ text: string; bold: boolean }> }> {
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
    if (!Number.isNaN(expId)) {
      emit('drop-experience', expId)
    }
  }
}

function onItemDragStart(e: DragEvent, category: ExperienceCategory, index: number) {
  draggingItem.value = { category, index }
  e.dataTransfer?.setData('text/plain', `${category}:${index}`)
}

function onItemDrop(e: DragEvent, category: ExperienceCategory, targetIndex: number) {
  const incomingExpId = e.dataTransfer?.getData('application/x-experience-id')
  if (incomingExpId) {
    return
  }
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
        内容已超出标准 A4 单页约 <strong>{{ overflowMm }} mm</strong>，建议在右侧切换“紧凑字号”或精简部分经历条目以保持一页纸效果。
      </span>
    </div>

    <!-- A4 简历画布 -->
    <div
      ref="sheetRef"
      class="a4-sheet relative w-[210mm] min-h-[297mm] bg-white shadow-lg border transition-all"
      :class="[
        fontScaleClass,
        isDragOverCanvas ? 'border-blue-500 ring-4 ring-blue-100' : 'border-slate-200',
      ]"
      @dragover="onCanvasDragOver"
      @dragleave="onCanvasDragLeave"
      @drop="onCanvasDrop"
    >
      <!-- 模板 3：侧边双栏（sidebar） -->
      <div v-if="resume.template_id === 'sidebar'" class="grid grid-cols-[64mm_1fr] min-h-[297mm]">
        <aside
          class="text-white p-6 flex flex-col gap-5"
          :style="{ backgroundColor: primaryColor }"
        >
          <div>
            <h1 class="text-2xl font-bold tracking-wide">
              {{ resume.profile.name || '未填写姓名' }}
            </h1>
            <p class="mt-1 text-xs opacity-90">求职方向：{{ resume.job_category }}</p>
          </div>
          <div class="space-y-1.5 text-xs opacity-95 border-t border-white/25 pt-4">
            <div v-if="resume.profile.phone">电话：{{ resume.profile.phone }}</div>
            <div v-if="resume.profile.email" class="break-all">邮箱：{{ resume.profile.email }}</div>
            <div v-if="resume.profile.location">城市：{{ resume.profile.location }}</div>
            <div v-for="link in resume.profile.links" :key="link.url" class="break-all">
              {{ link.label }}：{{ link.url }}
            </div>
          </div>
          <div v-if="resume.profile.summary" class="border-t border-white/25 pt-4">
            <h2 class="text-xs font-semibold uppercase tracking-wider opacity-85 mb-1.5">个人简介</h2>
            <p class="text-xs leading-relaxed opacity-95">{{ resume.profile.summary }}</p>
          </div>
        </aside>

        <main class="p-6 space-y-5">
          <div
            v-if="totalSelectedCount === 0"
            class="no-print h-64 rounded-xl border-2 border-dashed border-slate-300 flex flex-col items-center justify-center text-slate-400 text-sm"
          >
            <p>将左侧经历素材卡片拖拽到此处，或点击卡片“加入”</p>
          </div>

          <section v-for="(cat, sIdx) in activeSections" :key="cat" class="space-y-2.5">
            <div
              class="flex items-center justify-between border-b-2 pb-1"
              :style="{ borderColor: primaryColor }"
            >
              <h2 class="font-bold text-[15px]" :style="{ color: primaryColor }">
                {{ CATEGORY_META[cat].label }}
              </h2>
              <div class="no-print flex items-center gap-1">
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

            <div
              v-for="(item, idx) in resume.sections[cat]"
              :key="item.experience_id"
              draggable="true"
              class="group relative rounded-md p-1.5 -mx-1.5 hover:bg-slate-50 transition-colors"
              @dragstart="onItemDragStart($event, cat, idx)"
              @dragover.prevent
              @drop="onItemDrop($event, cat, idx)"
              @dragend="onItemDragEnd"
            >
              <div class="flex items-baseline justify-between gap-2">
                <div class="flex items-center gap-1.5 flex-wrap">
                  <GripVertical class="no-print h-3.5 w-3.5 text-slate-300 group-hover:text-slate-500 cursor-grab shrink-0" />
                  <span class="font-semibold text-slate-900">{{ item.display_title }}</span>
                  <span v-if="item.organization" class="text-slate-600">· {{ item.organization }}</span>
                  <span v-if="item.role" class="text-slate-500 text-xs">({{ item.role }})</span>
                  <span
                    v-if="item.is_overridden"
                    class="no-print rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                  >
                    已局部覆写
                  </span>
                </div>
                <span class="text-xs text-slate-500 shrink-0">{{ formatDuration(item) }}</span>
              </div>
              <div class="mt-1 space-y-0.5 pl-4 text-slate-700">
                <div v-for="(line, lIdx) in parseBulletLines(item.display_content_md)" :key="lIdx" class="flex gap-1.5">
                  <span v-if="line.isBullet" class="text-slate-400">•</span>
                  <p>
                    <template v-for="(seg, segIdx) in line.segments" :key="segIdx">
                      <strong v-if="seg.bold" class="font-semibold text-slate-900">{{ seg.text }}</strong>
                      <span v-else>{{ seg.text }}</span>
                    </template>
                  </p>
                </div>
              </div>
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
          </section>
        </main>
      </div>

      <!-- 模板 1 & 2：经典单栏（classic） / 技术极简风（modern） -->
      <div v-else :style="marginStyle" class="space-y-4">
        <!-- 头部个人信息 -->
        <header
          :class="
            resume.template_id === 'classic'
              ? 'text-center border-b-2 pb-3'
              : 'border-l-4 pl-4 pb-2'
          "
          :style="{ borderColor: primaryColor }"
        >
          <div
            class="flex items-baseline gap-3"
            :class="resume.template_id === 'classic' ? 'justify-center' : 'justify-between'"
          >
            <h1 class="text-2xl font-bold text-slate-900 tracking-tight">
              {{ resume.profile.name || '未填写姓名' }}
            </h1>
            <span class="text-xs font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-700">
              求职意向：{{ resume.job_category }}
            </span>
          </div>
          <div
            class="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600"
            :class="resume.template_id === 'classic' ? 'justify-center' : 'justify-start'"
          >
            <span v-if="resume.profile.phone">{{ resume.profile.phone }}</span>
            <span v-if="resume.profile.email">{{ resume.profile.email }}</span>
            <span v-if="resume.profile.location">{{ resume.profile.location }}</span>
            <span v-for="link in resume.profile.links" :key="link.url">
              {{ link.label }}: {{ link.url }}
            </span>
          </div>
          <p v-if="resume.profile.summary" class="mt-2 text-xs text-slate-600">
            {{ resume.profile.summary }}
          </p>
        </header>

        <!-- 空状态拖放引导 -->
        <div
          v-if="totalSelectedCount === 0"
          class="no-print h-64 rounded-xl border-2 border-dashed border-slate-300 flex flex-col items-center justify-center text-slate-400 text-sm"
        >
          <p>将左侧经历素材卡片拖拽到此处，或点击卡片“+ 加入”</p>
        </div>

        <!-- 简历各板块 -->
        <section v-for="(cat, sIdx) in activeSections" :key="cat" class="space-y-2">
          <div
            class="flex items-center justify-between pb-1"
            :class="resume.template_id === 'classic' ? 'border-b border-slate-300' : 'border-b-2'"
            :style="resume.template_id === 'modern' ? { borderColor: primaryColor } : {}"
          >
            <h2
              class="font-bold text-[15px] tracking-wide flex items-center gap-2"
              :style="{ color: primaryColor }"
            >
              <span
                v-if="resume.template_id === 'modern'"
                class="inline-block w-1.5 h-4 rounded-xs"
                :style="{ backgroundColor: primaryColor }"
              />
              {{ CATEGORY_META[cat].label }}
            </h2>
            <div class="no-print flex items-center gap-1">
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

          <div
            v-for="(item, idx) in resume.sections[cat]"
            :key="item.experience_id"
            draggable="true"
            class="group relative rounded-md p-1.5 -mx-1.5 hover:bg-slate-50 transition-colors"
            @dragstart="onItemDragStart($event, cat, idx)"
            @dragover.prevent
            @drop="onItemDrop($event, cat, idx)"
            @dragend="onItemDragEnd"
          >
            <div class="flex items-baseline justify-between gap-2">
              <div class="flex items-center gap-1.5 flex-wrap">
                <GripVertical class="no-print h-3.5 w-3.5 text-slate-300 group-hover:text-slate-500 cursor-grab shrink-0" />
                <span class="font-semibold text-slate-900">{{ item.display_title }}</span>
                <span v-if="item.organization" class="text-slate-600">· {{ item.organization }}</span>
                <span v-if="item.role" class="text-slate-500 text-xs">（{{ item.role }}）</span>
                <span
                  v-if="item.is_overridden"
                  class="no-print rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                >
                  已局部覆写
                </span>
              </div>
              <span class="text-xs text-slate-500 shrink-0 font-mono">
                {{ formatDuration(item) }}
              </span>
            </div>

            <div class="mt-1 space-y-0.5 pl-4 text-slate-700">
              <div v-for="(line, lIdx) in parseBulletLines(item.display_content_md)" :key="lIdx" class="flex gap-1.5">
                <span v-if="line.isBullet" class="text-slate-400">•</span>
                <p>
                  <template v-for="(seg, segIdx) in line.segments" :key="segIdx">
                    <strong v-if="seg.bold" class="font-semibold text-slate-900">{{ seg.text }}</strong>
                    <span v-else>{{ seg.text }}</span>
                  </template>
                </p>
              </div>
            </div>

            <div
              v-if="resume.template_id === 'modern' && item.tags.length > 0"
              class="mt-1.5 pl-4 flex flex-wrap gap-1"
            >
              <span
                v-for="tag in item.tags"
                :key="tag"
                class="rounded px-1.5 py-0.2 text-[10px] bg-slate-100 text-slate-600"
              >
                #{{ tag }}
              </span>
            </div>

            <!-- 悬浮快捷操作条 -->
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
        </section>
      </div>
    </div>
  </div>
</template>
