<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  CopyPlus,
  Download,
  FilePlus2,
  GripVertical,
  Pencil,
  Plus,
  Printer,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  User,
  ZoomIn,
  ZoomOut,
} from 'lucide-vue-next'
import { api } from './api/client'
import ExperienceModal from './components/ExperienceModal.vue'
import ProfileModal from './components/ProfileModal.vue'
import RedactionModal from './components/RedactionModal.vue'
import ResumeCanvas from './components/ResumeCanvas.vue'
import {
  ALL_CATEGORIES,
  CATEGORY_META,
  RESUME_TEMPLATES,
  type Experience,
  type ExperienceCategory,
  type ExperiencePayload,
  type MergedResumeItem,
  type RedactionRule,
  type RedactionRulePayload,
  type ResumeDetail,
  type ResumeSummary,
  type TemplatePresetMeta,
  type UserProfile,
} from './types/resume'

const loading = ref(true)
const toast = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const profile = ref<UserProfile>({
  name: '',
  phone: '',
  email: '',
  location: '',
  links: [],
  summary: '',
})
const experiences = ref<Experience[]>([])
const resumes = ref<ResumeSummary[]>([])
const selectedResumeId = ref<number | null>(null)
const currentResume = ref<ResumeDetail | null>(null)
const detailError = ref('')
let detailRequest = 0
let listRequest = 0
const redactionRules = ref<RedactionRule[]>([])

// 左侧经历母库筛选状态
const filterCategory = ref<ExperienceCategory | ''>('')
const filterSort = ref<'date_desc' | 'date_asc'>('date_desc')
const filterQuery = ref('')

// 顶部多岗位筛选
const filterJobCategory = ref('')

// 弹窗状态
const showProfileModal = ref(false)
const showExpModal = ref(false)
const editingExp = ref<Experience | null>(null)
const showRedactionModal = ref(false)

// 新建简历迷你弹窗
const showNewResumeModal = ref(false)
const newResumeForm = reactive({
  title: '',
  job_category: '后端开发',
  template_id: 'modern',
})

// 重命名/修改岗位弹窗
const showEditResumeModal = ref(false)
const editResumeForm = reactive({
  title: '',
  job_category: '',
})

// 整库 JSON 备份导入文件选择
const backupFileInputRef = ref<HTMLInputElement | null>(null)

// 画布预览缩放比例（适配不同分辨率屏幕与教室投影仪）
const canvasZoom = ref(0.95)
const ZOOM_STEPS = [0.75, 0.85, 0.95, 1.0, 1.1]

// 单条经历局部覆写编辑弹窗
const overrideTarget = ref<MergedResumeItem | null>(null)
const overrideForm = reactive({
  title: '',
  content_md: '',
})

const PRESET_COLORS = [
  { label: '雾霾蓝灰', value: '#546e8f' },
  { label: '墨青商务', value: '#3a5d6c' },
  { label: '学院深蓝', value: '#1e3a5f' },
  { label: '商务亮蓝', value: '#2563eb' },
  { label: '网安青绿', value: '#0f766e' },
  { label: '经典炭黑', value: '#1e293b' },
]

const TEMPLATES = RESUME_TEMPLATES

function notify(text: string, type: 'ok' | 'err' = 'ok') {
  toast.value = { type, text }
  setTimeout(() => {
    if (toast.value?.text === text) toast.value = null
  }, 3000)
}

const selectedExpIds = computed(() => {
  const ids = new Set<number>()
  if (!currentResume.value) return ids
  for (const cat of currentResume.value.section_order) {
    for (const item of currentResume.value.sections[cat] || []) {
      ids.add(item.experience_id)
    }
  }
  return ids
})

const jobCategories = computed(() => {
  const set = new Set(resumes.value.map((r) => r.job_category))
  if (filterJobCategory.value) set.add(filterJobCategory.value)
  return Array.from(set)
})

const filteredResumes = computed(() =>
  filterJobCategory.value
    ? resumes.value.filter((r) => r.job_category === filterJobCategory.value)
    : resumes.value
)

async function refreshExperiences() {
  experiences.value = await api.listExperiences({
    category: filterCategory.value,
    sort: filterSort.value,
    q: filterQuery.value,
  })
}

function applyCurrentDetail(detail: ResumeDetail) {
  if (selectedResumeId.value === detail.resume_id) {
    detailRequest++
    detailError.value = ''
    currentResume.value = detail
  }
}

async function selectResume(preferredId = selectedResumeId.value) {
  const visible = filteredResumes.value
  const target = visible.find((r) => r.id === preferredId) ?? visible[0]
  const nextId = target?.id ?? null
  const request = ++detailRequest
  detailError.value = ''
  if (nextId !== selectedResumeId.value) {
    selectedResumeId.value = nextId
    currentResume.value = null
    showEditResumeModal.value = false
    showRedactionModal.value = false
    overrideTarget.value = null
  }
  if (nextId === null) return
  try {
    const detail = await api.getResume(nextId)
    if (request === detailRequest) currentResume.value = detail
  } catch (err) {
    if (request === detailRequest) {
      detailError.value = err instanceof Error ? err.message : '读取岗位简历失败'
      notify(detailError.value, 'err')
    }
  }
}

function changeJobCategory(category: string) {
  filterJobCategory.value = category
  return selectResume()
}

async function refreshResumes(focus?: ResumeDetail) {
  const request = ++listRequest
  const selection = selectedResumeId.value
  const category = filterJobCategory.value
  const summaries = await api.listResumes()
  if (request !== listRequest) return
  resumes.value = summaries
  if (focus && selection === selectedResumeId.value && category === filterJobCategory.value) {
    if (category) filterJobCategory.value = focus.job_category
    await selectResume(focus.resume_id)
  } else {
    await selectResume()
  }
}

async function loadAll() {
  loading.value = true
  try {
    const [p, rules] = await Promise.all([api.getProfile(), api.listRedactionRules()])
    profile.value = p
    redactionRules.value = rules
    await Promise.all([refreshExperiences(), refreshResumes()])
  } catch (err) {
    notify(err instanceof Error ? err.message : '加载后端数据失败，请确认 FastAPI 服务已启动', 'err')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadAll()
})

async function handleSeedDemo() {
  try {
    await api.seedDemo()
    await loadAll()
    notify('已装载完整答辩演示数据（6 条经历 + 2 份多岗位简历 + 脱敏词典）')
  } catch (err) {
    notify(err instanceof Error ? err.message : '装载演示数据失败', 'err')
  }
}

async function handleExportBackup() {
  try {
    const data = await api.exportBackup()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `resume-workbench-backup-${new Date().toISOString().slice(0, 10)}.json`
    a.click()
    URL.revokeObjectURL(url)
    notify('整库 JSON 备份已导出')
  } catch (err) {
    notify(err instanceof Error ? err.message : '导出备份失败', 'err')
  }
}

async function handleImportBackupFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    const parsed = JSON.parse(await file.text())
    if (![parsed?.experiences, parsed?.resumes, parsed?.redaction_rules].every(Array.isArray)) {
      throw new Error('整库备份必须包含 experiences、resumes 和 redaction_rules 三个列表')
    }
    if (
      !window.confirm(
        `将用备份中的个人资料、${parsed.experiences.length} 条经历、${parsed.resumes.length} 份简历和 ${parsed.redaction_rules.length} 条规则替换当前数据。确认恢复吗？`
      )
    ) {
      return
    }
    const res = await api.importBackup(parsed)
    // 整库恢复会重新分配 ID，重新从恢复后的岗位列表选择简历。
    listRequest++
    resumes.value = []
    await selectResume(null)
    await loadAll()
    notify(
      `备份恢复成功：${res.experiences} 条经历、${res.resumes} 份简历、${res.redaction_rules} 条规则`
    )
  } catch (err) {
    notify(err instanceof Error ? err.message : '导入备份 JSON 失败，请检查文件格式', 'err')
  } finally {
    input.value = ''
  }
}

function openEditResumeModal() {
  if (!currentResume.value) return
  editResumeForm.title = currentResume.value.resume_title
  editResumeForm.job_category = currentResume.value.job_category
  showEditResumeModal.value = true
}

async function handleSaveResumeMeta() {
  if (!currentResume.value || !editResumeForm.title.trim() || !editResumeForm.job_category.trim()) {
    return
  }
  try {
    const updated = await api.updateResume(currentResume.value.resume_id, {
      title: editResumeForm.title.trim(),
      job_category: editResumeForm.job_category.trim(),
    })
    const stillSelected = selectedResumeId.value === updated.resume_id
    if (stillSelected) showEditResumeModal.value = false
    await refreshResumes(stillSelected ? updated : undefined)
    notify('简历名称与目标岗位已更新')
  } catch (err) {
    notify(err instanceof Error ? err.message : '更新简历信息失败', 'err')
  }
}

function stepZoom(delta: -1 | 1) {
  const idx = ZOOM_STEPS.findIndex((z) => Math.abs(z - canvasZoom.value) < 0.01)
  const nextIdx = Math.min(ZOOM_STEPS.length - 1, Math.max(0, (idx === -1 ? 2 : idx) + delta))
  canvasZoom.value = ZOOM_STEPS[nextIdx]
}

async function handleSaveProfile(payload: UserProfile) {
  try {
    profile.value = await api.updateProfile(payload)
    showProfileModal.value = false
    await selectResume()
    notify('个人基础信息已保存')
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存失败', 'err')
  }
}

function openCreateExp() {
  editingExp.value = null
  showExpModal.value = true
}

function openEditExp(exp: Experience) {
  editingExp.value = exp
  showExpModal.value = true
}

async function handleSaveExperience(payload: ExperiencePayload, editId?: number) {
  try {
    if (editId) {
      await api.updateExperience(editId, payload)
      notify('母库经历已更新，继承该字段的简历已同步')
    } else {
      await api.createExperience(payload)
      notify('新经历已录入素材母库')
    }
    showExpModal.value = false
    await refreshExperiences()
    await selectResume()
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存经历失败', 'err')
  }
}

async function handleDeleteExperience(exp: Experience) {
  try {
    const { referenced_resume_count } = await api.getExperienceReferences(exp.id)
    const hint =
      referenced_resume_count > 0
        ? `该经历当前正被 ${referenced_resume_count} 份简历引用，删除后将自动从这些简历中移除。确认删除吗？`
        : `确认永久删除母库经历「${exp.title}」吗？`
    if (!window.confirm(hint)) return
    await api.deleteExperience(exp.id)
    await refreshExperiences()
    await refreshResumes()
    notify('经历已删除并完成级联清理')
  } catch (err) {
    notify(err instanceof Error ? err.message : '删除失败', 'err')
  }
}

function onPoolCardDragStart(e: DragEvent, expId: number) {
  e.dataTransfer?.setData('application/x-experience-id', String(expId))
}

function flattenCurrentItems(resume: ResumeDetail) {
  const flat: Array<{
    experience_id: number
    sort_order: number
    override_title: string | null
    override_content_md: string | null
  }> = []
  let idx = 0
  for (const cat of resume.section_order) {
    for (const item of resume.sections[cat] || []) {
      flat.push({
        experience_id: item.experience_id,
        sort_order: idx++,
        override_title: item.override_title,
        override_content_md: item.override_content_md,
      })
    }
  }
  return flat
}

async function addExperienceToResume(experienceId: number) {
  if (!currentResume.value) {
    notify('请先在顶部创建或选择一份岗位简历', 'err')
    return
  }
  if (selectedExpIds.value.has(experienceId)) {
    notify('该经历已在当前简历中，已拦截重复添加', 'err')
    return
  }
  const items = flattenCurrentItems(currentResume.value)
  items.push({
    experience_id: experienceId,
    sort_order: items.length,
    override_title: null,
    override_content_md: null,
  })
  try {
    await api.saveResumeItems(currentResume.value.resume_id, {
      section_order: currentResume.value.section_order,
      items,
    })
    await refreshResumes()
    notify('已加入当前简历并原子保存')
  } catch (err) {
    notify(err instanceof Error ? err.message : '加入简历失败', 'err')
  }
}

async function removeExperienceFromResume(experienceId: number) {
  if (!currentResume.value) return
  const items = flattenCurrentItems(currentResume.value)
    .filter((i) => i.experience_id !== experienceId)
    .map((item, idx) => ({ ...item, sort_order: idx }))
  try {
    await api.saveResumeItems(currentResume.value.resume_id, {
      section_order: currentResume.value.section_order,
      items,
    })
    await refreshResumes()
    notify('已从当前简历移出（母库原经历保留）')
  } catch (err) {
    notify(err instanceof Error ? err.message : '移出失败', 'err')
  }
}

async function reorderItemInSection(
  category: ExperienceCategory,
  fromIdx: number,
  toIdx: number
) {
  if (!currentResume.value) return
  const cloneSections = { ...currentResume.value.sections }
  const list = [...(cloneSections[category] || [])]
  const [moved] = list.splice(fromIdx, 1)
  if (!moved) return
  list.splice(toIdx, 0, moved)
  cloneSections[category] = list

  const updatedResume: ResumeDetail = { ...currentResume.value, sections: cloneSections }
  const items = flattenCurrentItems(updatedResume)
  try {
    const updated = await api.saveResumeItems(currentResume.value.resume_id, {
      section_order: currentResume.value.section_order,
      items,
    })
    applyCurrentDetail(updated)
    notify('条目拖拽排序已保存')
  } catch (err) {
    notify(err instanceof Error ? err.message : '排序保存失败', 'err')
  }
}

async function moveSectionOrder(category: ExperienceCategory, direction: -1 | 1) {
  if (!currentResume.value) return
  const active = currentResume.value.section_order.filter(
    (c) => (currentResume.value?.sections[c] || []).length > 0
  )
  const pos = active.indexOf(category)
  const swapWith = active[pos + direction]
  if (pos < 0 || !swapWith) return

  const order = [...currentResume.value.section_order]
  const iA = order.indexOf(category)
  const iB = order.indexOf(swapWith)
  ;[order[iA], order[iB]] = [order[iB], order[iA]]

  try {
    const updated = await api.saveResumeItems(currentResume.value.resume_id, {
      section_order: order,
      items: flattenCurrentItems(currentResume.value),
    })
    applyCurrentDetail(updated)
    notify('板块展示顺序已更新')
  } catch (err) {
    notify(err instanceof Error ? err.message : '调整板块顺序失败', 'err')
  }
}

function openOverrideEditor(item: MergedResumeItem) {
  overrideTarget.value = item
  overrideForm.title = item.display_title
  overrideForm.content_md = item.display_content_md
}

function editedOverride(input: string, displayed: string, stored: string | null) {
  const value = input.trim()
  return value === displayed.trim() ? stored : value || null
}

async function saveItemOverride() {
  if (!currentResume.value || !overrideTarget.value) return
  const target = overrideTarget.value
  const items = flattenCurrentItems(currentResume.value).map((entry) =>
    entry.experience_id === target.experience_id
      ? {
          ...entry,
          override_title: editedOverride(overrideForm.title, target.display_title, target.override_title),
          override_content_md: editedOverride(
            overrideForm.content_md, target.display_content_md, target.override_content_md
          ),
        }
      : entry
  )
  try {
    const updated = await api.saveResumeItems(currentResume.value.resume_id, {
      section_order: currentResume.value.section_order,
      items,
    })
    applyCurrentDetail(updated)
    if (overrideTarget.value === target) overrideTarget.value = null
    notify('局部覆写已保存（不影响母库与其他岗位简历）')
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存覆写失败', 'err')
  }
}

async function handleResetOverride(experienceId: number) {
  if (!currentResume.value) return
  try {
    applyCurrentDetail(await api.resetItemOverride(currentResume.value.resume_id, experienceId))
    notify('已恢复同步母库最新内容')
  } catch (err) {
    notify(err instanceof Error ? err.message : '恢复同步失败', 'err')
  }
}

function openCreateResume() {
  if (filterJobCategory.value) newResumeForm.job_category = filterJobCategory.value
  showNewResumeModal.value = true
}

async function handleCreateResume() {
  if (!newResumeForm.title.trim()) return
  const selection = selectedResumeId.value
  try {
    const created = await api.createResume({ ...newResumeForm })
    showNewResumeModal.value = false
    newResumeForm.title = ''
    await refreshResumes(selectedResumeId.value === selection ? created : undefined)
    notify(`已创建岗位简历「${created.resume_title}」`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '创建简历失败', 'err')
  }
}

async function handleDuplicateResume() {
  if (!currentResume.value) return
  const sourceId = currentResume.value.resume_id
  const newTitle = window.prompt('输入克隆后的新简历名称：', `${currentResume.value.resume_title}（副本）`)
  if (!newTitle?.trim()) return
  const newCat =
    window.prompt('输入目标岗位分类：', currentResume.value.job_category) ||
    currentResume.value.job_category
  try {
    const cloned = await api.duplicateResume(currentResume.value.resume_id, {
      title: newTitle.trim(),
      job_category: newCat.trim(),
    })
    await refreshResumes(selectedResumeId.value === sourceId ? cloned : undefined)
    notify(`已一键克隆为「${cloned.resume_title}」`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '克隆失败', 'err')
  }
}

async function handleDeleteCurrentResume() {
  if (!currentResume.value) return
  if (!window.confirm(`确认删除简历「${currentResume.value.resume_title}」？（不会删除母库中的任何经历）`)) {
    return
  }
  try {
    await api.deleteResume(currentResume.value.resume_id)
    await refreshResumes()
    notify('简历版本已删除')
  } catch (err) {
    notify(err instanceof Error ? err.message : '删除失败', 'err')
  }
}

async function switchTemplate(tpl: TemplatePresetMeta) {
  if (!currentResume.value) return
  try {
    await api.updateResume(currentResume.value.resume_id, {
      template_id: tpl.id,
      theme_config: {
        ...currentResume.value.theme_config,
        primaryColor: tpl.defaultColor,
      },
    })
    await refreshResumes()
  } catch (err) {
    notify(err instanceof Error ? err.message : '切换模板失败', 'err')
  }
}

async function updateTheme(patch: Partial<ResumeDetail['theme_config']>) {
  if (!currentResume.value) return
  const nextTheme = { ...currentResume.value.theme_config, ...patch }
  try {
    applyCurrentDetail(await api.updateResume(currentResume.value.resume_id, { theme_config: nextTheme }))
  } catch (err) {
    notify(err instanceof Error ? err.message : '更新主题失败', 'err')
  }
}

async function handleCreateRule(payload: RedactionRulePayload) {
  try {
    await api.createRedactionRule(payload)
    redactionRules.value = await api.listRedactionRules()
    notify('自定义脱敏规则已保存')
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存规则失败', 'err')
  }
}

async function handleToggleRule(rule: RedactionRule) {
  try {
    await api.updateRedactionRule(rule.id, {
      name: rule.name,
      pattern: rule.pattern,
      replacement: rule.replacement,
      match_type: rule.match_type,
      enabled: !rule.enabled,
    })
    redactionRules.value = await api.listRedactionRules()
  } catch (err) {
    notify(err instanceof Error ? err.message : '更新规则状态失败', 'err')
  }
}

async function handleDeleteRule(id: number) {
  try {
    await api.deleteRedactionRule(id)
    redactionRules.value = await api.listRedactionRules()
  } catch (err) {
    notify(err instanceof Error ? err.message : '删除规则失败', 'err')
  }
}

async function handleImportCommunityPack(rules: RedactionRulePayload[]) {
  try {
    const res = await api.importRedactionRulePack(rules)
    redactionRules.value = await api.listRedactionRules()
    notify(`社区规则包导入完成：新增 ${res.imported_count} 条，幂等跳过 ${res.skipped_count} 条`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '导入社区规则包失败', 'err')
  }
}

function handlePrintPdf() {
  window.print()
}
</script>

<template>
  <div class="min-h-screen flex flex-col">
    <!-- 顶部全局导航栏 -->
    <header class="no-print sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white font-bold text-sm">
          RW
        </div>
        <div>
          <h1 class="text-sm font-bold text-slate-900 leading-tight">Resume Workbench</h1>
          <p class="text-[11px] text-slate-500">多岗位简历定制 · 本地隐私脱敏工作台</p>
        </div>

        <!-- 多岗位简历版本切换区 -->
        <div class="ml-3 flex items-center gap-1.5 border-l border-slate-200 pl-3">
          <select
            :value="filterJobCategory"
            @change="changeJobCategory(($event.target as HTMLSelectElement).value)"
            class="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
            title="按岗位分类筛选"
          >
            <option value="">全部岗位</option>
            <option v-for="cat in jobCategories" :key="cat" :value="cat">{{ cat }}</option>
          </select>

          <select
            :value="selectedResumeId ?? ''"
            aria-label="简历版本"
            class="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 max-w-52"
            @change="selectResume(Number(($event.target as HTMLSelectElement).value))"
          >
            <option v-if="filteredResumes.length === 0" value="">暂无简历版本</option>
            <option v-for="r in filteredResumes" :key="r.id" :value="r.id">
              [{{ r.job_category }}] {{ r.title }} ({{ r.item_count }}条)
            </option>
          </select>

          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"
            title="新建岗位简历版本"
            @click="openCreateResume"
          >
            <FilePlus2 class="h-3.5 w-3.5" /> 新建
          </button>
          <button
            v-if="currentResume"
            type="button"
            class="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-blue-50"
            title="重命名简历或修改目标岗位"
            @click="openEditResumeModal"
          >
            <Pencil class="h-3.5 w-3.5" />
          </button>
          <button
            v-if="currentResume"
            type="button"
            class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"
            title="一键克隆当前简历"
            @click="handleDuplicateResume"
          >
            <CopyPlus class="h-3.5 w-3.5" /> 克隆
          </button>
          <button
            v-if="currentResume"
            type="button"
            class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
            title="删除当前简历版本"
            @click="handleDeleteCurrentResume"
          >
            <Trash2 class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <!-- 右侧核心操作按钮 -->
      <div class="flex items-center gap-2">
        <button
          v-if="experiences.length === 0"
          type="button"
          class="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-600"
          @click="handleSeedDemo"
        >
          <Sparkles class="h-3.5 w-3.5" /> 加载演示数据
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          @click="showProfileModal = true"
        >
          <User class="h-3.5 w-3.5" /> 基础信息
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          title="导出整库 JSON 备份"
          @click="handleExportBackup"
        >
          <Download class="h-3.5 w-3.5" /> 备份
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          title="从 JSON 备份文件全量恢复数据"
          @click="backupFileInputRef?.click()"
        >
          <Upload class="h-3.5 w-3.5" /> 恢复
        </button>
        <input
          ref="backupFileInputRef"
          type="file"
          accept="application/json,.json"
          class="hidden"
          @change="handleImportBackupFile"
        />
        <button
          type="button"
          :disabled="!currentResume"
          class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
          @click="showRedactionModal = true"
        >
          <ShieldCheck class="h-4 w-4" /> 本地脱敏给 AI
        </button>
        <button
          type="button"
          :disabled="!currentResume"
          class="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-40"
          @click="handlePrintPdf"
        >
          <Printer class="h-4 w-4" /> 导出 PDF
        </button>
      </div>
    </header>

    <!-- 全局 Toast 提示 -->
    <div
      v-if="toast"
      class="no-print fixed bottom-5 right-5 z-50 rounded-lg px-4 py-2.5 text-xs font-medium shadow-lg text-white"
      :class="toast.type === 'ok' ? 'bg-slate-900' : 'bg-rose-600'"
    >
      {{ toast.text }}
    </div>

    <!-- 三栏核心工作台 -->
    <div class="flex-1 grid grid-cols-1 lg:grid-cols-[330px_1fr_270px] overflow-hidden print-canvas-wrapper">
      <!-- 左栏：经历素材母库（SSOT） -->
      <aside class="no-print border-r border-slate-200 bg-white flex flex-col max-h-[calc(100vh-56px)]">
        <div class="p-3.5 border-b border-slate-200 space-y-2.5">
          <div class="flex items-center justify-between">
            <h2 class="text-xs font-bold text-slate-800 uppercase tracking-wider">
              经历素材母库（{{ experiences.length }}）
            </h2>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-md bg-blue-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-700"
              @click="openCreateExp"
            >
              <Plus class="h-3.5 w-3.5" /> 录入经历
            </button>
          </div>

          <div class="relative">
            <Search class="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              v-model="filterQuery"
              placeholder="搜索标题 / 组织 / 标签..."
              class="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              @input="refreshExperiences"
            />
          </div>

          <div class="flex gap-2">
            <select
              v-model="filterCategory"
              class="flex-1 rounded-lg border border-slate-300 px-2 py-1 text-xs"
              @change="refreshExperiences"
            >
              <option value="">全部种类</option>
              <option v-for="cat in ALL_CATEGORIES" :key="cat" :value="cat">
                {{ CATEGORY_META[cat].label }}
              </option>
            </select>
            <select
              v-model="filterSort"
              class="rounded-lg border border-slate-300 px-2 py-1 text-xs"
              @change="refreshExperiences"
            >
              <option value="date_desc">按日期倒序</option>
              <option value="date_asc">按日期正序</option>
            </select>
          </div>
        </div>

        <div class="flex-1 overflow-y-auto p-3 space-y-2.5 bg-slate-50/50">
          <div v-if="loading" class="text-center py-10 text-xs text-slate-400">加载中...</div>
          <div
            v-else-if="experiences.length === 0"
            class="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500 space-y-2"
          >
            <p>母库暂无经历素材</p>
            <button
              type="button"
              class="rounded-lg bg-amber-500 px-3 py-1.5 text-white font-medium hover:bg-amber-600"
              @click="handleSeedDemo"
            >
              一键加载演示数据
            </button>
          </div>

          <article
            v-for="exp in experiences"
            :key="exp.id"
            draggable="true"
            class="rounded-xl border bg-white p-3 shadow-xs hover:border-blue-400 transition-all cursor-grab active:cursor-grabbing"
            :class="selectedExpIds.has(exp.id) ? 'border-emerald-300 bg-emerald-50/20' : 'border-slate-200'"
            @dragstart="onPoolCardDragStart($event, exp.id)"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="flex items-center gap-1.5 flex-wrap">
                <GripVertical class="h-3.5 w-3.5 text-slate-300 shrink-0" />
                <span
                  class="rounded border px-1.5 py-0.5 text-[10px] font-medium"
                  :class="CATEGORY_META[exp.category].badgeClass"
                >
                  {{ CATEGORY_META[exp.category].label }}
                </span>
                <span class="text-[11px] font-mono text-slate-400">
                  {{ exp.start_date }}{{ exp.is_current ? '~至今' : exp.end_date ? `~${exp.end_date}` : '' }}
                </span>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  class="p-1 text-slate-400 hover:text-blue-600"
                  title="编辑母库经历"
                  @click="openEditExp(exp)"
                >
                  <Pencil class="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  class="p-1 text-slate-400 hover:text-rose-600"
                  title="删除母库经历"
                  @click="handleDeleteExperience(exp)"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <h3 class="mt-1.5 text-xs font-semibold text-slate-900">{{ exp.title }}</h3>
            <p v-if="exp.organization" class="text-[11px] text-slate-500 mt-0.5">
              {{ exp.organization }} {{ exp.role ? `· ${exp.role}` : '' }}
            </p>

            <div class="mt-2 flex items-center justify-between gap-2">
              <div class="flex flex-wrap gap-1">
                <span
                  v-for="t in exp.tags.slice(0, 3)"
                  :key="t"
                  class="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600"
                >
                  #{{ t }}
                </span>
              </div>
              <button
                v-if="!selectedExpIds.has(exp.id)"
                type="button"
                :disabled="!currentResume"
                class="shrink-0 rounded-md bg-blue-50 px-2 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-40"
                @click="addExperienceToResume(exp.id)"
              >
                + 加入简历
              </button>
              <span
                v-else
                class="shrink-0 rounded-md bg-emerald-100 px-2 py-0.5 text-[10px] font-medium text-emerald-700"
              >
                已选用
              </span>
            </div>
          </article>
        </div>
      </aside>

      <!-- 中栏：A4 实时交互简历画布 -->
      <main class="overflow-auto p-5 bg-slate-200/70 max-h-[calc(100vh-56px)] print-canvas-wrapper">
        <div v-if="currentResume" class="no-print mb-3 flex items-center justify-center gap-2">
          <div class="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-white/95 px-2.5 py-1 text-xs text-slate-700 shadow-xs">
            <button
              type="button"
              class="p-0.5 text-slate-500 hover:text-slate-900"
              title="缩小画布"
              @click="stepZoom(-1)"
            >
              <ZoomOut class="h-3.5 w-3.5" />
            </button>
            <span class="w-11 text-center font-mono text-[11px]">
              {{ Math.round(canvasZoom * 100) }}%
            </span>
            <button
              type="button"
              class="p-0.5 text-slate-500 hover:text-slate-900"
              title="放大画布"
              @click="stepZoom(1)"
            >
              <ZoomIn class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              class="ml-1 border-l border-slate-200 pl-2 text-[11px] text-blue-600 hover:text-blue-700"
              @click="canvasZoom = 1"
            >
              100%
            </button>
          </div>
        </div>
        <ResumeCanvas
          v-if="currentResume"
          :resume="currentResume"
          :zoom="canvasZoom"
          @drop-experience="addExperienceToResume"
          @remove-item="removeExperienceFromResume"
          @reorder-item="reorderItemInSection"
          @move-section="moveSectionOrder"
          @edit-override="openOverrideEditor"
          @reset-override="handleResetOverride"
        />
        <div
          v-else
          class="no-print h-full flex flex-col items-center justify-center text-slate-500 text-sm gap-3"
        >
          <p v-if="selectedResumeId !== null">{{ detailError || '正在读取所选简历…' }}</p>
          <p v-else-if="loading">正在加载工作台…</p>
          <p v-else-if="filterJobCategory">“{{ filterJobCategory }}”暂无简历，可以新建一份或切换到其他岗位。</p>
          <p v-else>请先新建一份岗位简历，或点击右上角“加载演示数据”快速体验</p>
          <button
            v-if="detailError"
            type="button"
            class="text-xs text-blue-700 underline"
            @click="selectResume()"
          >
            重新读取简历
          </button>
          <button
            v-else-if="!loading && selectedResumeId === null"
            type="button"
            class="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
            @click="openCreateResume"
          >
            新建岗位简历
          </button>
        </div>
      </main>

      <!-- 右栏：模板与排版样式配置 -->
      <aside class="no-print border-l border-slate-200 bg-white p-4 space-y-5 overflow-y-auto max-h-[calc(100vh-56px)]">
        <div>
          <h2 class="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2.5">
            预设简历模板（{{ TEMPLATES.length }} 套）
          </h2>
          <div class="space-y-2">
            <button
              v-for="tpl in TEMPLATES"
              :key="tpl.id"
              type="button"
              :disabled="!currentResume"
              class="w-full text-left rounded-xl border p-2.5 transition-all"
              :class="
                currentResume?.template_id === tpl.id
                  ? 'border-blue-600 bg-blue-50/60 ring-2 ring-blue-100'
                  : 'border-slate-200 hover:border-slate-300'
              "
              @click="switchTemplate(tpl)"
            >
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-1.5">
                  <span
                    class="inline-block h-3 w-3 rounded-xs shrink-0"
                    :style="{ backgroundColor: tpl.defaultColor }"
                  />
                  <span
                    v-if="tpl.accentColor"
                    class="inline-block h-3 w-1.5 rounded-xs shrink-0 -ml-1"
                    :style="{ backgroundColor: tpl.accentColor }"
                  />
                  <span class="text-xs font-semibold text-slate-900">{{ tpl.name }}</span>
                </div>
                <span class="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                  {{ tpl.badge }}
                </span>
              </div>
              <div class="text-[11px] text-slate-500 mt-1 leading-snug">{{ tpl.desc }}</div>
            </button>
          </div>
        </div>

        <div v-if="currentResume" class="space-y-4 border-t border-slate-200 pt-4">
          <h2 class="text-xs font-bold text-slate-800 uppercase tracking-wider">主题外观微调</h2>

          <label class="flex items-center justify-between text-xs text-slate-700 cursor-pointer">
            <span>显示证件照占位框</span>
            <input
              type="checkbox"
              :checked="currentResume.theme_config.showPhoto !== false"
              class="rounded border-slate-300"
              @change="updateTheme({ showPhoto: ($event.target as HTMLInputElement).checked })"
            />
          </label>

          <div>
            <label class="block text-xs text-slate-600 mb-1.5">主题主色调</label>
            <div class="flex items-center gap-2">
              <button
                v-for="c in PRESET_COLORS"
                :key="c.value"
                type="button"
                class="h-7 w-7 rounded-full border-2 transition-transform"
                :style="{ backgroundColor: c.value }"
                :class="
                  currentResume.theme_config.primaryColor === c.value
                    ? 'border-slate-900 scale-110'
                    : 'border-transparent'
                "
                :title="c.label"
                @click="updateTheme({ primaryColor: c.value })"
              />
            </div>
          </div>

          <div>
            <label class="block text-xs text-slate-600 mb-1.5">正文字号档位</label>
            <div class="grid grid-cols-3 gap-1.5 text-xs">
              <button
                v-for="scale in (['compact', 'normal', 'relaxed'] as const)"
                :key="scale"
                type="button"
                class="rounded-lg border py-1.5 font-medium"
                :class="
                  currentResume.theme_config.fontSizeScale === scale
                    ? 'border-blue-600 bg-blue-50 text-blue-700'
                    : 'border-slate-200 text-slate-600'
                "
                @click="updateTheme({ fontSizeScale: scale })"
              >
                {{ scale === 'compact' ? '紧凑' : scale === 'normal' ? '标准' : '宽松' }}
              </button>
            </div>
          </div>

          <div>
            <label class="block text-xs text-slate-600 mb-1">
              页边距：{{ currentResume.theme_config.pageMarginMm }} mm
            </label>
            <input
              type="range"
              min="8"
              max="22"
              :value="currentResume.theme_config.pageMarginMm"
              class="w-full"
              @change="updateTheme({ pageMarginMm: Number(($event.target as HTMLInputElement).value) })"
            />
          </div>
        </div>

        <div class="rounded-xl bg-slate-50 border border-slate-200 p-3 text-[11px] text-slate-600 space-y-1">
          <div class="font-semibold text-slate-800">交互使用提示</div>
          <p>1. 直接将左侧经历卡片拖入中间 A4 画布；</p>
          <p>2. 画布内可拖拽调整同板块经历排序，悬浮可局部覆写本岗位描述；</p>
          <p>3. 点击顶部“本地脱敏给 AI”可纯本地完成隐私脱敏与差异对比。</p>
        </div>
      </aside>
    </div>

    <!-- 弹窗组件群 -->
    <ExperienceModal
      :open="showExpModal"
      :editing="editingExp"
      @close="showExpModal = false"
      @save="handleSaveExperience"
    />

    <ProfileModal
      :open="showProfileModal"
      :profile="profile"
      @close="showProfileModal = false"
      @save="handleSaveProfile"
    />

    <RedactionModal
      :open="showRedactionModal"
      :resume="currentResume"
      :rules="redactionRules"
      @close="showRedactionModal = false"
      @create-rule="handleCreateRule"
      @toggle-rule="handleToggleRule"
      @delete-rule="handleDeleteRule"
      @import-community-pack="handleImportCommunityPack"
    />

    <!-- 新建简历弹窗 -->
    <div
      v-if="showNewResumeModal"
      class="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
    >
      <div class="w-full max-w-md rounded-xl bg-white p-5 shadow-2xl space-y-4">
        <h3 class="font-semibold text-slate-900">创建新岗位简历版本</h3>
        <form class="space-y-3 text-sm" @submit.prevent="handleCreateResume">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">简历版本名称 *</label>
            <input
              v-model="newResumeForm.title"
              required
              placeholder="如：2026秋招-安全研发"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">目标岗位分类 *</label>
            <input
              v-model="newResumeForm.job_category"
              required
              placeholder="后端开发 / 安全研发 / 保研科研"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">初始排版模板</label>
            <select
              v-model="newResumeForm.template_id"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option v-for="t in TEMPLATES" :key="t.id" :value="t.id">{{ t.name }}</option>
            </select>
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <button
              type="button"
              class="rounded-lg border border-slate-300 px-4 py-2 text-xs"
              @click="showNewResumeModal = false"
            >
              取消
            </button>
            <button
              type="submit"
              class="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              创建
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- 重命名 / 修改岗位分类弹窗 -->
    <div
      v-if="showEditResumeModal"
      class="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
    >
      <div class="w-full max-w-md rounded-xl bg-white p-5 shadow-2xl space-y-4">
        <h3 class="font-semibold text-slate-900">编辑简历名称与目标岗位</h3>
        <form class="space-y-3 text-sm" @submit.prevent="handleSaveResumeMeta">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">简历版本名称 *</label>
            <input
              v-model="editResumeForm.title"
              required
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">目标岗位分类 *</label>
            <input
              v-model="editResumeForm.job_category"
              required
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <button
              type="button"
              class="rounded-lg border border-slate-300 px-4 py-2 text-xs"
              @click="showEditResumeModal = false"
            >
              取消
            </button>
            <button
              type="submit"
              class="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              保存修改
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- 单条经历局部覆写弹窗（FR-12） -->
    <div
      v-if="overrideTarget"
      class="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
    >
      <div class="w-full max-w-lg rounded-xl bg-white p-5 shadow-2xl space-y-4">
        <div>
          <h3 class="font-semibold text-slate-900">局部覆写本简历条目（不影响经历母库）</h3>
          <p class="text-xs text-slate-500 mt-0.5">
            只修改需要为「{{ currentResume?.resume_title }}」定制的字段。清空某一项即可恢复该项与母库同步。
          </p>
        </div>
        <form class="space-y-3 text-sm" @submit.prevent="saveItemOverride">
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">本版本展示标题</label>
            <input
              v-model="overrideForm.title"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 mb-1">本版本展示正文（Markdown）</label>
            <textarea
              v-model="overrideForm.content_md"
              rows="5"
              class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <button
              type="button"
              class="rounded-lg border border-slate-300 px-4 py-2 text-xs"
              @click="overrideTarget = null"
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
  </div>
</template>
