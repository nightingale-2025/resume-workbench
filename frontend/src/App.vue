<script setup lang="ts">
import {
  computed,
  onMounted,
  onUnmounted,
  reactive,
  ref,
  watch,
  nextTick,
  defineAsyncComponent,
} from 'vue'
import {
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  ChevronRight,
  CirclePlus,
  FileText,
  FolderOpen,
  LayoutDashboard,
  Loader2,
  MapPin,
  PanelLeft,
  Pencil,
  Plus,
  Radar,
  RefreshCw,
  Search,
  Settings,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
  ScanSearch,
  UserRound,
  FilePenLine,
} from 'lucide-vue-next'
import Distribution from './components/Distribution.vue'
import JobList from './components/JobList.vue'
import Pager from './components/Pager.vue'
import { labels, matchesJob, statuses, platforms, type Dimension } from './utils/workspace'
import type { JobStatus } from './types/job'
import { api } from './api/client'
import { optionalInteger } from './utils/jobFilters'
import ExperienceModal from './components/ExperienceModal.vue'
import JobDetailGapPanel from './components/JobDetailGapPanel.vue'
import ResumeUploadCard from './components/ResumeUploadCard.vue'
import SettingsDrawer, { type AiSettingsState } from './components/SettingsDrawer.vue'
import type {
  GapAnalysisReport,
  JobCollectReport,
  JobPosting,
  McpPlatformName,
  McpPlatformSession,
  McpRuntimeStatus,
  ParsedExperienceCandidate,
} from './types/job'
import {
  CATEGORY_META,
  type Experience,
  type ExperiencePayload,
  type RedactionRule,
  type RedactionRulePayload,
  type UserProfile,
} from './types/resume'

const AI_META_STORAGE = 'rw_ai_settings_meta_v1'
const AI_KEY_SESSION = 'rw_session_llm_api_key'
const KEYWORDS_STORAGE = 'rw_search_keywords_v1'

function loadSavedAiSettings(): AiSettingsState {
  const defaults: AiSettingsState = {
    useLlm: false,
    providerId: 'ollama',
    baseUrl: 'http://127.0.0.1:11434/v1',
    model: 'qwen2.5:7b',
    apiKey: typeof window !== 'undefined' ? window.sessionStorage.getItem(AI_KEY_SESSION) || '' : '',
  }
  if (typeof window === 'undefined') return defaults
  try {
    const raw = window.localStorage.getItem(AI_META_STORAGE)
    if (!raw) return defaults
    const parsed = JSON.parse(raw)
    return { ...defaults, ...parsed, apiKey: defaults.apiKey }
  } catch {
    return defaults
  }
}

function loadSavedKeywords(): string[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(KEYWORDS_STORAGE)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === 'string' && x.trim()) : []
  } catch {
    return []
  }
}

const toast = ref<{ type: 'ok' | 'err'; text: string } | null>(null)
const showSettings = ref(false)
const showExpModal = ref(false)
const editingExp = ref<Experience | null>(null)

const aiSettings = ref<AiSettingsState>(loadSavedAiSettings())
const profile = ref<UserProfile>({
  name: '',
  phone: '',
  email: '',
  location: '',
  links: [],
  summary: '',
})
const experiences = ref<Experience[]>([])
const redactionRules = ref<RedactionRule[]>([])

// 从简历/经历提取出的求职关键词池（支持多选，点击直连 MCP 批量检索）
const keywords = ref<string[]>(loadSavedKeywords())
const selectedKeywords = ref<string[]>([])
const newKeywordInput = ref('')

// MCP 实时状态与岗位列表
const mcpStatus = ref<McpRuntimeStatus | null>(null)
const loadingMcpStatus = ref(false)
const jobs = ref<JobPosting[]>([])
const selectedJobId = ref<number | null>(null)
const latestGapReport = ref<GapAnalysisReport | null>(null)

const collecting = ref(false)
const analyzing = ref(false)
const enriching = ref(false)
const lastCollectReport = ref<JobCollectReport | null>(null)

const showAdvancedFilter = ref(false)
const showManualJdBox = ref(false)
const manualJdText = ref('')
const manualJdUrl = ref('')

const searchForm = reactive({
  keyword: '',
  city: '',
  excludeText: '外包, 销售, 驻场',
  minSalaryK: '' as string | number,
  maxWorkYears: '' as string | number,
  matchAnyKeyword: true,
  forceRefresh: false,
})

const listFilter = reactive({
  q: '',
  sort: 'match_desc' as 'match_desc' | 'date_desc',
})

const selectedJob = computed(() => jobs.value.find((j) => j.id === selectedJobId.value) ?? null)

function notify(text: string, type: 'ok' | 'err' = 'ok') {
  toast.value = { type, text }
  setTimeout(() => {
    if (toast.value?.text === text) toast.value = null
  }, 3200)
}

function syncSearchInputFromSelection() {
  searchForm.keyword = selectedKeywords.value.join('、')
}

function parseKeywordsFromInput(text: string): string[] {
  return Array.from(
    new Set(
      text
        .split(/[,，、;；\n]/)
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ).slice(0, 5)
}

function persistKeywords(list: string[]) {
  const unique = Array.from(new Set(list.map((s) => s.trim()).filter(Boolean))).slice(0, 18)
  keywords.value = unique
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(KEYWORDS_STORAGE, JSON.stringify(unique))
  }
  selectedKeywords.value = selectedKeywords.value.filter((kw) => unique.includes(kw))
  if (selectedKeywords.value.length === 0 && !searchForm.keyword.trim() && unique.length > 0) {
    selectedKeywords.value = [unique[0]]
    syncSearchInputFromSelection()
  }
}

function updateAiSettings(next: AiSettingsState) {
  aiSettings.value = next
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(
      AI_META_STORAGE,
      JSON.stringify({
        useLlm: next.useLlm,
        providerId: next.providerId,
        baseUrl: next.baseUrl,
        model: next.model,
      }),
    )
    if (next.apiKey.trim()) window.sessionStorage.setItem(AI_KEY_SESSION, next.apiKey.trim())
    else window.sessionStorage.removeItem(AI_KEY_SESSION)
  }
}

function isPlatformConnected(p: McpPlatformSession): boolean {
  return (
    p.logged_in === 'logged_in' ||
    p.logged_in === 'true' ||
    p.logged_in === 'ready' ||
    p.session_evidence === 'credential_present'
  )
}

function isPlatformSaved(p: McpPlatformSession): boolean {
  return p.logged_in === 'saved_session'
}

let loginPollTimer: ReturnType<typeof setInterval> | null = null
let selectJobSeq = 0
let gapAnalysisSeq = 0

function syncLoginPolling() {
  const hasActiveLogin = Boolean(mcpStatus.value?.platforms.some((p) => p.login_in_progress))
  if (hasActiveLogin && !loginPollTimer) {
    loginPollTimer = setInterval(() => {
      refreshMcpStatus()
    }, 3500)
  } else if (!hasActiveLogin && loginPollTimer) {
    clearInterval(loginPollTimer)
    loginPollTimer = null
  }
}

onUnmounted(() => {
  if (loginPollTimer) {
    clearInterval(loginPollTimer)
    loginPollTimer = null
  }
})

async function refreshMcpStatus() {
  loadingMcpStatus.value = true
  try {
    mcpStatus.value = await api.getMcpStatus()
    syncLoginPolling()
  } catch {
    mcpStatus.value = null
  } finally {
    loadingMcpStatus.value = false
  }
}

let jobListSeq = 0
async function refreshJobs() {
  const seq = ++jobListSeq
  const rows = await api.listJobs()
  if (seq !== jobListSeq) return
  jobs.value = rows
  if (jobs.value.length > 0 && !jobs.value.some((j) => j.id === selectedJobId.value)) {
    const requested = page.value === 'analysis' ? Number(location.hash.split('/')[2]) : null
    await selectJob(jobs.value.find((j) => j.id === requested)?.id ?? jobs.value[0].id)
  } else if (jobs.value.length === 0) {
    selectedJobId.value = null
    latestGapReport.value = null
  }
}

async function loadAll() {
  loading.value = true
  failed.value = false
  try {
    const [p, exps, rules] = await Promise.all([
      api.getProfile(),
      api.listExperiences({ sort: 'date_desc' }),
      api.listRedactionRules(),
    ])
    profile.value = p
    experiences.value = exps
    redactionRules.value = rules

    if (keywords.value.length === 0 && exps.length > 0) {
      const fromTags = exps.flatMap((e) => e.tags)
      if (fromTags.length > 0) persistKeywords(fromTags)
    }

    await refreshJobs()
    refreshMcpStatus()
  } catch (err) {
    failed.value = true
    notify(err instanceof Error ? err.message : '连接本地后端失败，请确认服务已启动', 'err')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (page.value !== 'editor') loadAll()
})

// ---------------- 经历与简历导入 ----------------

async function handleImportedResume(
  candidates: ParsedExperienceCandidate[],
  extractedKeywords: string[],
) {
  try {
    for (const item of candidates) {
      await api.createExperience({
        category: item.category,
        title: item.title,
        organization: item.organization,
        role: item.role,
        start_date: item.start_date,
        end_date: item.end_date,
        is_current: item.is_current,
        content_md: item.content_md,
        tags: item.tags,
      })
    }
    expCategory.value = ''
    expQuery.value = ''
    expPage.value = 1
    if (extractedKeywords.length > 0) {
      persistKeywords([...extractedKeywords, ...keywords.value])
      selectedKeywords.value = extractedKeywords.slice(0, 3)
      syncSearchInputFromSelection()
    }
    experiences.value = await api.listExperiences({ sort: 'date_desc' })
    notify(`已导入 ${candidates.length} 条经历并同步 ${extractedKeywords.length} 个求职关键词`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '导入经历失败', 'err')
  }
}

async function handleSaveExperience(payload: ExperiencePayload, editId?: number) {
  try {
    if (editId) {
      await api.updateExperience(editId, payload)
      notify('经历已更新')
    } else {
      await api.createExperience(payload)
      if (payload.tags.length > 0) {
        persistKeywords([...keywords.value, ...payload.tags])
      }
      notify('已添加新经历')
    }
    showExpModal.value = false
    experiences.value = await api.listExperiences({ sort: 'date_desc' })
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存经历失败', 'err')
  }
}

async function handleDeleteExperience(exp: Experience) {
  try {
    const { referenced_resume_count: count } = await api.getExperienceReferences(exp.id)
    if (
      !confirm(
        '删除「' + exp.title + '」？' + (count ? '同时从 ' + count + ' 份简历移除这条经历。' : ''),
      )
    )
      return
    await api.deleteExperience(exp.id)
    experiences.value = await api.listExperiences({ sort: 'date_desc' })
    notify('经历已删除')
  } catch (err) {
    notify(err instanceof Error ? err.message : '删除经历失败', 'err')
  }
}

function addKeywordChip() {
  const added = parseKeywordsFromInput(newKeywordInput.value)
  if (added.length === 0) return
  persistKeywords([...added, ...keywords.value])
  selectedKeywords.value = Array.from(new Set([...selectedKeywords.value, ...added])).slice(0, 5)
  syncSearchInputFromSelection()
  newKeywordInput.value = ''
}

function removeKeywordChip(kw: string) {
  selectedKeywords.value = selectedKeywords.value.filter((item) => item !== kw)
  persistKeywords(keywords.value.filter((item) => item !== kw))
  syncSearchInputFromSelection()
}

function toggleKeywordForSearch(kw: string) {
  if (selectedKeywords.value.includes(kw)) {
    selectedKeywords.value = selectedKeywords.value.filter((item) => item !== kw)
  } else {
    if (selectedKeywords.value.length >= 5) {
      notify('一次最多搜索 5 个关键词', 'err')
      return
    }
    selectedKeywords.value = [...selectedKeywords.value, kw]
  }
  syncSearchInputFromSelection()
}

function clearSelectedKeywords() {
  selectedKeywords.value = []
  searchForm.keyword = ''
}

// ---------------- 真实 MCP 平台登录与岗位拉取 ----------------

async function handlePlatformLogin(platform: McpPlatformName) {
  try {
    const res = await api.triggerMcpLogin(platform, 180)
    notify(res.message)
    await refreshMcpStatus()
  } catch (err) {
    notify(err instanceof Error ? err.message : '拉起平台登录窗口失败', 'err')
  }
}

function buildInlineFilterPreset(activeKeywords: string[]) {
  const excludes = searchForm.excludeText
    .split(/[,，、]/)
    .map((s) => s.trim())
    .filter(Boolean)
  const cities = searchForm.city.trim() ? [searchForm.city.trim()] : []
  const minSalary = optionalInteger(searchForm.minSalaryK, '最低月薪', 500)
  const maxYears = optionalInteger(searchForm.maxWorkYears, '年限上限', 30)
  if (!excludes.length && !cities.length && minSalary == null && maxYears == null) {
    return null
  }
  return {
    name: '实时检索限制',
    keywords: [],
    bonus_keywords: Array.from(new Set([...activeKeywords, ...keywords.value])).slice(0, 10),
    exclude_keywords: excludes,
    cities,
    min_salary_k: minSalary,
    max_work_years: maxYears,
    education_levels: [],
    job_types: [],
    is_default: false,
  }
}

async function handleMcpCollect() {
  const activeKeywords = parseKeywordsFromInput(searchForm.keyword)
  if (activeKeywords.length === 0) {
    notify('输入岗位名称或选择关键词', 'err')
    return
  }
  selectedKeywords.value = activeKeywords
  searchForm.keyword = activeKeywords.join('、')
  collecting.value = true
  try {
    const report = await api.collectJobs({
      adapter: 'mcp_jobs',
      keyword: activeKeywords[0],
      keywords: activeKeywords,
      city: searchForm.city.trim(),
      max_pages: 1,
      inline_preset: buildInlineFilterPreset(activeKeywords),
      force_refresh: searchForm.forceRefresh,
      match_any_keyword: searchForm.matchAnyKeyword,
    })
    lastCollectReport.value = report
    radarLatest.value = true
    clearFilters()
    await refreshJobs()

    const needLogin = report.platform_diagnostics.filter((d) => d.status === 'login_required')
    const newlyInserted =
      report.newly_inserted_count ?? Math.max(0, report.passed_count - report.dedup_updated_count)
    if (report.passed_count > 0) {
      notify(
        `筛选通过 ${report.passed_count} 条（新增 ${newlyInserted} / 更新 ${report.dedup_updated_count} / 过滤 ${report.filtered_out_count}）`,
      )
    } else if (needLogin.length > 0) {
      notify('请在招聘平台列表中登录后重试', 'err')
    } else {
      notify(`未找到匹配「${activeKeywords.join(' / ')}」的新岗位，可尝试调整关键词或放宽条件`)
    }
    refreshMcpStatus()
  } catch (err) {
    notify(err instanceof Error ? err.message : 'MCP 拉取失败', 'err')
  } finally {
    collecting.value = false
  }
}

async function handleIngestManualJd() {
  if (!manualJdText.value.trim()) return
  collecting.value = true
  try {
    const report = await api.ingestJobs({
      raw_text: manualJdText.value,
      source_platform: 'manual',
      source_url: manualJdUrl.value.trim() || undefined,
      apply_filter: false,
    })
    manualJdText.value = ''
    manualJdUrl.value = ''
    showManualJdBox.value = false
    clearFilters()
    await refreshJobs()
    if (report.pushed_jobs[0]) openJob(report.pushed_jobs[0].id)
    notify(`已解析并缓存 ${report.passed_count} 条岗位至本地列表`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '解析岗位失败', 'err')
  } finally {
    collecting.value = false
  }
}

async function selectJob(jobId: number) {
  const reqSeq = ++selectJobSeq
  selectedJobId.value = jobId
  reports.value = []
  historyError.value = false
  // 切换岗位时立即清空旧报告，避免并发返回时将旧岗位结果串写到当前岗位
  latestGapReport.value = null
  try {
    const history = await api.listJobGapAnalyses(jobId)
    if (reqSeq === selectJobSeq && selectedJobId.value === jobId) {
      reports.value = history
      latestGapReport.value = history[0] ?? null
    }
  } catch {
    if (reqSeq === selectJobSeq && selectedJobId.value === jobId) {
      historyError.value = true
      latestGapReport.value = null
    }
  }
}

async function handleEnrichJobDetail(jobId: number) {
  enriching.value = true
  try {
    const updated = await api.enrichJobDetail(jobId)
    await refreshJobs()
    notify(`已补全完整 JD（${updated.jd_text.length} 字）`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '补全岗位详情失败', 'err')
  } finally {
    enriching.value = false
  }
}

async function handleDeleteJob(job: JobPosting) {
  if (!window.confirm(`确认移除岗位「${job.title}」吗？`)) return
  try {
    await api.deleteJob(job.id)
    delete drafts[job.id]
    await refreshJobs()
    notify('岗位已移除')
  } catch (err) {
    notify(err instanceof Error ? err.message : '移除岗位失败', 'err')
  }
}

async function handleRunGapAnalysis(payload: {
  redactedResumeMarkdown: string
  redactedPoolSummary: string
}) {
  if (!selectedJob.value) return
  const targetJobId = selectedJob.value.id
  const reqSeq = ++gapAnalysisSeq
  analyzing.value = true
  try {
    const rep = await api.runJobGapAnalysis(
      targetJobId,
      {
        resume_id: null,
        redacted_resume_markdown: payload.redactedResumeMarkdown,
        redacted_pool_summary: payload.redactedPoolSummary,
        use_llm: aiSettings.value.useLlm,
        llm_config: aiSettings.value.useLlm
          ? {
              base_url: aiSettings.value.baseUrl.trim(),
              model: aiSettings.value.model.trim(),
              temperature: 0.2,
              timeout_sec: 35,
            }
          : undefined,
      },
      aiSettings.value.useLlm ? aiSettings.value.apiKey : '',
    )
    if (reqSeq === gapAnalysisSeq && selectedJobId.value === targetJobId) {
      ++selectJobSeq
      reports.value = [rep, ...reports.value]
      latestGapReport.value = rep
    }
    await refreshJobs()
    notify(`岗位差距诊断完成：综合匹配度 ${rep.match_score}%`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '差距诊断失败', 'err')
  } finally {
    if (reqSeq === gapAnalysisSeq) {
      analyzing.value = false
    }
  }
}

// ---------------- 设置与备份 ----------------

async function handleSaveProfile(payload: UserProfile) {
  try {
    profile.value = await api.updateProfile(payload)
    notify('个人信息已保存')
  } catch (err) {
    notify(err instanceof Error ? err.message : '保存失败', 'err')
  }
}

async function handleCreateRule(payload: RedactionRulePayload) {
  try {
    await api.createRedactionRule(payload)
    redactionRules.value = await api.listRedactionRules()
    notify('自定义脱敏规则已添加')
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
    notify(err instanceof Error ? err.message : '更新规则失败', 'err')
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

async function handleImportBackup(file: File) {
  try {
    const parsed = JSON.parse(await file.text())
    if (!confirm('恢复备份会替换当前经历、简历、岗位和分析报告。继续吗？')) return
    const res = await api.importBackup(parsed)
    lastCollectReport.value = null
    selectedJobId.value = null
    latestGapReport.value = null
    radarLatest.value = false
    Object.keys(drafts).forEach((id) => delete drafts[Number(id)])
    await loadAll()
    notify(`备份已恢复：${res.experiences} 条经历、${res.job_postings ?? 0} 条岗位`)
  } catch (err) {
    notify(err instanceof Error ? err.message : '导入备份失败，请确认 JSON 格式', 'err')
  }
}

const ResumeEditor = defineAsyncComponent(() => import('./ResumeEditor.vue'))
const nav = [
  { key: 'overview', label: '求职概览', icon: LayoutDashboard },
  { key: 'radar', label: '岗位雷达', icon: Radar },
  { key: 'jobs', label: '岗位库', icon: BriefcaseBusiness },
  { key: 'insights', label: '岗位洞察', icon: BarChart3 },
  { key: 'analysis', label: '匹配分析', icon: ScanSearch },
  { key: 'archive', label: '经历档案', icon: FolderOpen },
  { key: 'editor', label: '简历编辑器', icon: FilePenLine },
] as const
type Page = (typeof nav)[number]['key']
const platformMarks: Record<string, string> = {
  zhipin: 'B',
  liepin: '猎',
  zhaopin: '智',
  '51job': '51',
}
const groups = [
  { title: '工作空间', items: nav.slice(0, 3) },
  { title: '数据分析', items: nav.slice(3, 5) },
  { title: '简历管理', items: nav.slice(5) },
]
const page = ref<Page>('overview')
const active = computed(() => nav.find((n) => n.key === page.value)!)
const loading = ref(true)
const failed = ref(false)
const collapsed = ref(false)
const mobileMenu = ref(false)
const dateText = new Intl.DateTimeFormat('zh-CN', {
  month: 'long',
  day: 'numeric',
  weekday: 'short',
}).format(new Date())
const reports = ref<GapAnalysisReport[]>([])
const historyError = ref(false)
const busy = ref<number | null>(null)
const drafts = reactive<Record<number, string>>({})
const expCategory = ref('')
const expQuery = ref('')
const expPage = ref(1)
watch([expCategory, expQuery], () => (expPage.value = 1))
const filteredExps = computed(() =>
  experiences.value.filter(
    (e) =>
      (!expCategory.value || e.category === expCategory.value) &&
      [e.title, e.role, e.organization, e.content_md, ...e.tags]
        .join(' ')
        .toLowerCase()
        .includes(expQuery.value.trim().toLowerCase()),
  ),
)
const radarLatest = ref(false)
const status = ref<JobStatus | ''>('')
const facet = ref<{ key: Dimension; label: string } | null>(null)
const source = ref('')
const recent = ref(false)
const recommended = computed(() => {
  const rows = jobs.value.filter((j) => j.status === 'inbox' || j.status === 'shortlisted')
  return recent.value
    ? rows.sort((a, b) => b.fetched_at.localeCompare(a.fetched_at) || b.id - a.id)
    : rows
})
const results = computed(() => {
  const ids =
    page.value === 'radar' && radarLatest.value
      ? new Set(lastCollectReport.value?.pushed_jobs.map((j) => j.id))
      : null
  const rows = jobs.value.filter(
    (j) =>
      (!ids || ids.has(j.id)) &&
      matchesJob(j, listFilter.q) &&
      (!source.value || source.value === j.source_platform) &&
      (page.value === 'radar' ||
        ((!status.value || j.status === status.value) &&
          (!facet.value || labels(j, facet.value.key).includes(facet.value.label)))),
  )
  return listFilter.sort === 'date_desc'
    ? rows.sort((a, b) => b.fetched_at.localeCompare(a.fetched_at) || b.id - a.id)
    : rows
})
const searchOpen = ref(false)
const term = ref('')
const finder = ref<HTMLInputElement | null>(null)
const searchJobs = computed(() => jobs.value.filter((j) => matchesJob(j, term.value)).slice(0, 6))
const searchExps = computed(() =>
  experiences.value
    .filter((e) =>
      [e.title, e.organization, ...e.tags]
        .join(' ')
        .toLowerCase()
        .includes(term.value.trim().toLowerCase()),
    )
    .slice(0, 4),
)
function showFinder() {
  term.value = ''
  searchOpen.value = true
  nextTick(() => finder.value?.focus())
}
function handleNavigation(key: Page) {
  mobileMenu.value = false
  if (key === 'jobs') clearFilters()
}
function resetResults() {
  clearFilters()
  radarLatest.value = false
}
function clearFilters() {
  listFilter.q = ''
  source.value = ''
  status.value = ''
  facet.value = null
}
function navigate(to: Page, id?: number) {
  const hash = '#/' + to + (id ? '/' + id : '')
  if (location.hash === hash) syncPage()
  else location.hash = hash
}
function syncPage() {
  const [, name, id] = location.hash.split('/')
  const prev = page.value
  page.value = nav.find((n) => n.key === name)?.key || 'overview'
  mobileMenu.value = false
  searchOpen.value = false
  document.title = active.value.label + ' · Resume Workbench'
  if (prev !== page.value && (prev === 'radar' || page.value === 'radar')) {
    listFilter.q = ''
    source.value = ''
  }
  if (prev === 'editor' && page.value !== 'editor') {
    selectedJobId.value = null
    loadAll()
  }
  if (page.value === 'analysis' && jobs.value.some((j) => j.id === Number(id))) selectJob(Number(id))
  window.scrollTo(0, 0)
}
function browse(key?: Dimension, label?: string, state: JobStatus | '' = '') {
  clearFilters()
  status.value = state
  if (key && label) facet.value = { key, label }
  navigate('jobs')
}
function openJob(id: number) {
  navigate('analysis', id)
}
function editExp(e: Experience | null) {
  searchOpen.value = false
  editingExp.value = e
  showExpModal.value = true
}
function keyHandler(e: KeyboardEvent) {
  if (page.value === 'editor') return
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === 'k' &&
    !showSettings.value &&
    !showExpModal.value
  ) {
    e.preventDefault()
    showFinder()
  }
  if (e.key === 'Escape') {
    if (searchOpen.value) searchOpen.value = false
    else if (showSettings.value) showSettings.value = false
    else if (showManualJdBox.value) showManualJdBox.value = false
    else mobileMenu.value = false
  }
}
syncPage()
onMounted(() => {
  window.addEventListener('hashchange', syncPage)
  window.addEventListener('keydown', keyHandler)
})
onUnmounted(() => {
  window.removeEventListener('hashchange', syncPage)
  window.removeEventListener('keydown', keyHandler)
})
async function saveJob(job: JobPosting, patch: { status?: JobStatus; notes?: string }) {
  if (busy.value !== null) return
  busy.value = job.id
  try {
    const updated = await api.updateJob(job.id, patch)
    jobs.value = jobs.value.map((j) => (j.id === job.id ? updated : j))
    if (patch.notes !== undefined && drafts[job.id] === patch.notes) delete drafts[job.id]
    notify(patch.status ? '已移至「' + statuses[patch.status] + '」' : '备注已保存')
  } catch (error) {
    notify(error instanceof Error ? error.message : '保存失败', 'err')
    jobs.value = jobs.value.map((j) => (j.id === job.id ? { ...j } : j))
  } finally {
    busy.value = null
  }
}
function changeStatus(j: JobPosting, value: JobStatus) {
  saveJob(j, { status: value })
}
function toggleMenu() {
  if (window.matchMedia('(max-width: 900px)').matches) mobileMenu.value = !mobileMenu.value
  else collapsed.value = !collapsed.value
}
const sourceList = computed(() => [...new Set(jobs.value.map((j) => j.source_platform))])
const selectedNote = computed({
  get: () => (selectedJob.value ? (drafts[selectedJob.value.id] ?? selectedJob.value.notes) : ''),
  set: (text: string) => {
    if (selectedJob.value) drafts[selectedJob.value.id] = text
  },
})
const plots: { title: string; by: Dimension }[] = [
  { title: '岗位方向', by: 'job_category' },
  { title: '月薪下限', by: 'salary' },
  { title: '招聘平台', by: 'source_platform' },
  { title: '城市分布', by: 'city' },
]
</script>

<template>
  <ResumeEditor v-if="page === 'editor'" />
  <div v-else class="workspace" :class="{ collapsed, 'nav-open': mobileMenu }">
    <button v-if="mobileMenu" class="curtain" aria-label="关闭导航" @click="mobileMenu = false" />
    <aside class="rail">
      <a href="#/overview" class="brand"><img src="./mark.svg" alt="" />Resume Workbench</a>
      <div class="rail-scroll">
        <nav v-for="group in groups" :key="group.title" :aria-label="group.title">
          <div class="rail-label">{{ group.title }}</div>
          <a
            v-for="item in group.items"
            :key="item.key"
            :aria-label="item.label"
            :href="'#/' + item.key"
            :aria-current="page === item.key ? 'page' : undefined"
            @click="handleNavigation(item.key)"
          >
            <component :is="item.icon" />{{ item.label }}
            <small v-if="item.key === 'jobs'">{{ jobs.length }}</small>
            <ArrowUpRight v-if="item.key === 'editor'" class="jump" />
          </a>
        </nav>
        <div class="providers">
          <div class="rail-label">
            招聘平台<button
              class="ico"
              title="刷新平台状态"
              @click="refreshMcpStatus"
              :disabled="loadingMcpStatus"
            >
              <RefreshCw :class="{ 'animate-spin': loadingMcpStatus }" />
            </button>
          </div>
          <button
            v-for="p in mcpStatus?.platforms"
            :key="p.platform"
            :title="p.note || '打开平台登录窗口'"
            @click="handlePlatformLogin(p.platform as McpPlatformName)"
          >
            <i :class="p.platform">{{ platformMarks[p.platform] || p.label[0] }}</i>
            {{ platforms[p.platform] || p.label }}
            <small :class="{ on: isPlatformConnected(p) }">{{
              p.login_in_progress
                ? '登录中'
                : isPlatformConnected(p)
                  ? p.logged_in === 'ready'
                    ? '就绪'
                    : '已登录'
                  : isPlatformSaved(p)
                    ? '已保存'
                    : '登录'
            }}</small>
          </button>
          <button v-if="!mcpStatus?.platforms.length" @click="refreshMcpStatus">
            {{ loadingMcpStatus ? '正在检查连接…' : '重新检查连接' }}
          </button>
        </div>
      </div>
      <button class="account" @click="showSettings = true" title="工作台设置">
        <span class="user"
          ><UserRound v-if="!profile.name" /><template v-else>{{ profile.name[0] }}</template></span
        >
        <span
          >{{ profile.name || '个人工作区'
          }}<small>{{ aiSettings.useLlm ? aiSettings.model : '本地规则' }}</small></span
        ><Settings />
      </button>
    </aside>
    <div class="stage">
      <header class="top">
        <button class="ico" aria-label="切换导航" @click="toggleMenu"><PanelLeft /></button>
        <h1>{{ active.label }}</h1>
        <span class="date"><CalendarDays />{{ dateText }}</span>
        <button class="finder" @click="showFinder">
          <Search /><span>搜索岗位、公司、经历</span><kbd>Ctrl K</kbd>
        </button>
        <button class="rw-btn" v-if="page !== 'archive'" @click="navigate('archive')">
          <Upload />导入简历
        </button>
        <button v-else class="rw-btn primary" @click="editExp(null)"><Plus />添加经历</button>
      </header>
      <main class="desk">
        <div v-if="failed" class="panel nothing">
          无法读取工作台数据<button class="rw-btn" @click="loadAll">重新连接</button>
        </div>
        <div v-else-if="loading" class="nothing"><Loader2 class="animate-spin" />正在加载工作台</div>
        <template v-else>
          <div v-if="page === 'overview'" class="dashboard">
            <section class="summary-panel">
              <div class="summary-title"><BriefcaseBusiness />已收录岗位</div>
              <div class="stat">
                <button @click="browse()">{{ jobs.length }}</button
                ><button class="discover" @click="navigate('radar')">搜索岗位<ArrowRight /></button>
              </div>
              <div class="status-strip">
                <button
                  v-for="(label, key) in statuses"
                  :key="key"
                  @click="browse(undefined, undefined, key)"
                >
                  {{ label }}<b>{{ jobs.filter((j) => j.status === key).length }}</b>
                </button>
              </div>
            </section>
            <Distribution
              v-if="jobs.length"
              title="岗位方向"
              by="job_category"
              :jobs="jobs"
              ring
              more
              @filter="browse"
              @expand="navigate('insights')"
            />
            <section v-else class="panel shortcuts onboarding">
              <div class="panel-head"><h2>开始使用</h2></div>
              <button @click="navigate('archive')">
                <span><Upload /></span><b>导入简历<small>提取经历和求职关键词</small></b
                ><ChevronRight />
              </button>
              <button @click="showManualJdBox = true">
                <span><CirclePlus /></span><b>添加岗位<small>粘贴职位描述</small></b
                ><ChevronRight />
              </button>
            </section>
            <section class="panel recommendations">
              <div class="panel-head">
                <h2>推荐岗位</h2>
                <div class="toggle">
                  <button :class="{ chosen: !recent }" @click="recent = false">匹配度优先</button
                  ><button :class="{ chosen: recent }" @click="recent = true">最新收录</button>
                </div>
                <button class="sub-link" @click="browse()">岗位库<ChevronRight /></button>
              </div>
              <JobList
                :rows="recommended"
                compact
                :busy="busy"
                :reset="String(recent)"
                @open="openJob"
                @change="changeStatus"
              >
                {{ jobs.length ? '暂无待评估或关注的岗位' : '还没有收录岗位' }}
                <div class="actions">
                  <button class="rw-btn primary" @click="navigate('radar')">搜索岗位</button
                  ><button class="rw-btn" @click="showManualJdBox = true">手动添加</button>
                </div>
              </JobList>
            </section>
            <div class="side-stack">
              <Distribution
                v-if="jobs.length"
                title="热门技能"
                by="skill"
                :jobs="jobs"
                :limit="6"
                more
                @filter="browse"
                @expand="navigate('insights')"
              />
              <section class="panel shortcuts">
                <button @click="navigate('archive')">
                  <span><FolderOpen /></span
                  ><b
                    >经历档案<small
                      >{{ experiences.length }} 条经历 · {{ keywords.length }} 个关键词</small
                    ></b
                  ><ChevronRight />
                </button>
                <button @click="navigate('editor')">
                  <span><FilePenLine /></span><b>简历编辑器<small>版本管理与 PDF 导出</small></b
                  ><ChevronRight />
                </button>
              </section>
            </div>
          </div>

          <div v-if="page === 'insights'" class="plots">
            <Distribution
              v-for="plot in plots"
              :key="plot.by"
              :by="plot.by"
              :title="plot.title"
              :jobs="jobs"
              @filter="browse"
            />
            <Distribution by="skill" title="技能需求" :jobs="jobs" @filter="browse" />
          </div>

          <section v-if="page === 'radar'" class="panel search-box">
            <div class="panel-head">
              <h2><Radar />跨平台搜索</h2>
              <button class="sub-link" @click="showManualJdBox = true"><CirclePlus />手动添加</button>
            </div>
            <form class="fields" @submit.prevent="handleMcpCollect">
              <label class="input-icon grow"
                ><Search /><input
                  aria-label="搜索关键词"
                  placeholder="岗位名称或技能，用逗号分隔"
                  v-model="searchForm.keyword"
                  @input="selectedKeywords = parseKeywordsFromInput(searchForm.keyword)"
              /></label>
              <label class="input-icon city"
                ><MapPin /><input v-model="searchForm.city" aria-label="城市" placeholder="不限城市"
              /></label>
              <button
                type="button"
                class="rw-btn"
                :aria-expanded="showAdvancedFilter"
                @click="showAdvancedFilter = !showAdvancedFilter"
              >
                <SlidersHorizontal />筛选
              </button>
              <button class="rw-btn primary" :disabled="collecting">
                <Loader2 class="animate-spin" v-if="collecting" /><Search v-else />{{
                  collecting ? '搜索中' : '搜索岗位'
                }}
              </button>
            </form>
            <div v-if="keywords.length" class="chips">
              <button
                v-for="kw in keywords"
                :key="kw"
                :aria-pressed="selectedKeywords.includes(kw)"
                @click="toggleKeywordForSearch(kw)"
              >
                {{ kw }}
              </button>
              <button class="link" @click="clearSelectedKeywords" v-if="selectedKeywords.length">
                清空已选
              </button>
            </div>
            <div class="filters" v-if="showAdvancedFilter">
              <label>排除词<input v-model="searchForm.excludeText" placeholder="逗号分隔" /></label>
              <label
                >最低月薪（K）<input
                  type="number"
                  min="0"
                  max="500"
                  v-model="searchForm.minSalaryK"
                  placeholder="不限"
              /></label>
              <label
                >经验上限（年）<input
                  type="number"
                  min="0"
                  max="30"
                  v-model="searchForm.maxWorkYears"
                  placeholder="0 代表应届"
              /></label>
              <label
                ><input type="checkbox" v-model="searchForm.matchAnyKeyword" />至少命中一个检索词</label
              >
              <label><input type="checkbox" v-model="searchForm.forceRefresh" />跳过缓存</label>
            </div>
            <details v-if="lastCollectReport" class="receipt">
              <summary>
                采集 {{ lastCollectReport.collected_total }} · 通过
                {{ lastCollectReport.passed_count }} · 新增
                {{ lastCollectReport.newly_inserted_count ?? 0 }} · 更新
                {{ lastCollectReport.dedup_updated_count }} · 过滤
                {{ lastCollectReport.filtered_out_count }}
                {{ lastCollectReport.cache_status === 'live' ? '' : '（使用缓存）' }}
              </summary>
              <p v-for="d in lastCollectReport.platform_diagnostics" :key="d.platform">
                {{ platforms[d.platform] || d.platform }} · {{ d.message || d.status }}
              </p>
              <p v-for="(sample, i) in lastCollectReport.filtered_out_samples" :key="i">
                {{ sample.title }} · {{ sample.reasons.join('，') }}
              </p>
            </details>
            <p v-if="mcpStatus && !mcpStatus.available" class="warning">
              {{ mcpStatus.message || '招聘平台暂时不可用，可手动添加岗位。' }}
            </p>
          </section>
          <section class="panel library" v-if="page === 'radar' || page === 'jobs'">
            <div class="panel-head" v-if="page === 'jobs'">
              <div class="tabs">
                <button :class="{ current: status === '' }" @click="status = ''">全部岗位</button>
                <button
                  v-for="(label, key) in statuses"
                  :key="key"
                  :class="{ current: status === key }"
                  @click="status = key"
                >
                  {{ label }}
                </button>
              </div>
              <button class="rw-btn primary" @click="showManualJdBox = true"><Plus />添加岗位</button>
            </div>
            <div v-else class="panel-head">
              <h2>{{ radarLatest ? '本次结果' : '已收录岗位' }}</h2>
              <button class="sub-link" v-if="lastCollectReport" @click="radarLatest = !radarLatest">
                {{ radarLatest ? '查看全部缓存' : '只看本次结果' }}
              </button>
            </div>
            <div class="fields">
              <button v-if="facet && page === 'jobs'" class="rw-btn" @click="facet = null">
                {{ facet.label }} <X />
              </button>
              <label class="input-icon grow"
                ><Search /><input
                  type="search"
                  placeholder="筛选岗位、公司、城市或备注"
                  v-model="listFilter.q"
              /></label>
              <select v-model="source" aria-label="招聘平台">
                <option value="">全部平台</option>
                <option v-for="s in sourceList" :key="s" :value="s">{{ platforms[s] || s }}</option>
              </select>
              <select v-model="listFilter.sort" aria-label="排序">
                <option value="match_desc">匹配度优先</option>
                <option value="date_desc">最新收录</option>
              </select>
              <button
                class="ico"
                title="刷新列表"
                @click="refreshJobs().catch(() => notify('刷新失败', 'err'))"
              >
                <RefreshCw />
              </button>
            </div>
            <JobList
              :rows="results"
              :busy="busy"
              :reset="
                JSON.stringify([
                  page,
                  source,
                  status,
                  listFilter,
                  facet,
                  radarLatest,
                  lastCollectReport?.fetched_at,
                ])
              "
              @open="openJob"
              @change="changeStatus"
              @remove="handleDeleteJob"
            >
              {{ jobs.length ? '暂无符合条件的岗位' : '岗位库为空' }}
              <button
                class="rw-btn"
                v-if="jobs.length"
                @click="resetResults"
              >
                查看全部岗位
              </button>
              <button class="rw-btn" v-else-if="page === 'jobs'" @click="navigate('radar')">
                前往岗位雷达
              </button>
            </JobList>
          </section>

          <div v-show="page === 'archive'" class="archive-grid">
            <section class="panel archive">
              <div class="panel-head">
                <h2>
                  我的经历 <small>{{ experiences.length }}</small>
                </h2>
                <button class="sub-link" @click="navigate('editor')">编辑简历<ArrowUpRight /></button>
              </div>
              <div class="fields">
                <label class="input-icon grow"
                  ><Search /><input type="search" v-model="expQuery" placeholder="搜索经历、组织或标签"
                /></label>
                <select aria-label="经历分类" v-model="expCategory">
                  <option value="">全部经历</option>
                  <option v-for="(meta, key) in CATEGORY_META" :key="key" :value="key">
                    {{ meta.label }}
                  </option>
                </select>
              </div>
              <div v-if="!filteredExps.length" class="nothing">
                <FileText />{{ experiences.length ? '没有符合条件的经历' : '还没有经历'
                }}<button class="rw-btn" @click="editExp(null)">添加经历</button>
              </div>
              <article v-for="e in filteredExps.slice((expPage - 1) * 5, expPage * 5)" :key="e.id">
                <div class="actions">
                  <span :class="CATEGORY_META[e.category].badgeClass">{{
                    CATEGORY_META[e.category].label
                  }}</span>
                  <time>{{ e.start_date }}{{ e.is_current ? ' — 至今' : e.end_date ? ' — ' + e.end_date : '' }}</time>
                  <button class="ico" title="编辑经历" @click="editExp(e)"><Pencil /></button>
                  <button class="ico danger" title="删除经历" @click="handleDeleteExperience(e)">
                    <Trash2 />
                  </button>
                </div>
                <h3>{{ e.title }}</h3>
                <small>{{ [e.organization, e.role].filter(Boolean).join(' · ') }}</small>
                <p>{{ e.content_md }}</p>
                <div class="chips" v-if="e.tags.length">
                  <span v-for="t in e.tags" :key="t">{{ t }}</span>
                </div>
              </article>
              <Pager v-model="expPage" :total="filteredExps.length" :size="5" />
            </section>
            <div class="side-stack">
              <section class="panel import-box">
                <div class="panel-head"><h2>导入简历</h2></div>
                <ResumeUploadCard
                  :profile="profile"
                  :redaction-rules="redactionRules"
                  :ai-settings="aiSettings"
                  @imported="handleImportedResume"
                  @notify="notify"
                  @open-settings="showSettings = true"
                />
              </section>
              <section class="panel keywords">
                <div class="panel-head">
                  <h2>求职关键词</h2>
                  <button class="sub-link" @click="navigate('radar')">去搜索<ArrowRight /></button>
                </div>
                <div class="chips">
                  <div v-for="k in keywords" :key="k" :class="{ chosen: selectedKeywords.includes(k) }">
                    <button @click="toggleKeywordForSearch(k)">{{ k }}</button
                    ><button @click="removeKeywordChip(k)" :aria-label="'移除' + k"><X /></button>
                  </div>
                </div>
                <form class="fields" @submit.prevent="addKeywordChip">
                  <input class="grow" v-model="newKeywordInput" placeholder="新增关键词" /><button
                    class="rw-btn"
                    aria-label="添加关键词"
                  >
                    <Plus />
                  </button>
                </form>
              </section>
            </div>
          </div>

          <template v-if="page === 'analysis'">
            <div class="nothing panel" v-if="!selectedJob">
              <BriefcaseBusiness />添加岗位后即可分析匹配度<button
                class="rw-btn primary"
                @click="navigate('radar')"
              >
                搜索岗位
              </button>
            </div>
            <div v-else class="review">
              <div class="side-stack">
                <section class="panel target">
                  <h2>目标岗位</h2>
                  <select
                    aria-label="切换岗位"
                    :value="selectedJob.id"
                    @change="openJob(Number(($event.target as HTMLSelectElement).value))"
                  >
                    <option v-for="j in jobs" :key="j.id" :value="j.id">
                      {{ j.company ? j.title + ' · ' + j.company : j.title }}
                    </option>
                  </select>
                  <div class="chips">
                    <span v-for="tag in selectedJob.extracted_skills" :key="tag">{{ tag }}</span>
                  </div>
                  <label
                    >跟进状态<select
                      :value="selectedJob.status"
                      :disabled="busy !== null"
                      @change="
                        changeStatus(
                          selectedJob,
                          ($event.target as HTMLSelectElement).value as JobStatus,
                        )
                      "
                    >
                      <option v-for="(label, key) in statuses" :key="key" :value="key">
                        {{ label }}
                      </option>
                    </select></label
                  >
                  <textarea
                    v-model="selectedNote"
                    placeholder="记录投递时间、面试安排或其他备注"
                    rows="4"
                    maxlength="2000"
                  />
                  <button
                    class="rw-btn"
                    :disabled="busy !== null || selectedNote === selectedJob.notes"
                    @click="saveJob(selectedJob, { notes: selectedNote })"
                  >
                    保存备注
                  </button>
                </section>
                <section class="panel history">
                  <h2>分析记录</h2>
                  <button v-if="historyError" @click="selectJob(selectedJob.id)">
                    读取失败，点击重试
                  </button>
                  <small v-else-if="!reports.length">暂无分析记录</small>
                  <button
                    v-for="rep in reports"
                    :key="rep.id"
                    :class="{ chosen: rep.id === latestGapReport?.id }"
                    @click="latestGapReport = rep"
                  >
                    {{ rep.created_at.slice(0, 16).replace('T', ' ') }}<b>{{ rep.match_score }}%</b>
                  </button>
                </section>
              </div>
              <div class="gap-page">
                <JobDetailGapPanel
                  :key="selectedJob.id"
                  :job="selectedJob"
                  :profile="profile"
                  :experiences="experiences"
                  :redaction-rules="redactionRules"
                  :ai-settings="aiSettings"
                  :report="latestGapReport"
                  :analyzing="analyzing"
                  :enriching="enriching"
                  @run-analysis="handleRunGapAnalysis"
                  @enrich-detail="handleEnrichJobDetail"
                  @open-settings="showSettings = true"
                />
                <button v-if="!experiences.length" class="rw-btn primary" @click="navigate('archive')">
                  导入简历
                </button>
              </div>
            </div>
          </template>
        </template>
      </main>
    </div>
    <div class="overlay" v-if="showManualJdBox" @click.self="showManualJdBox = false">
      <form class="panel modal" @submit.prevent="handleIngestManualJd">
        <div class="panel-head">
          <h2>添加岗位</h2>
          <button class="ico" type="button" aria-label="关闭" @click="showManualJdBox = false">
            <X />
          </button>
        </div>
        <input v-model="manualJdUrl" type="url" placeholder="原站链接（选填）" />
        <textarea
          required
          v-model="manualJdText"
          rows="9"
          placeholder="第一行填写岗位名称，再粘贴职责、任职要求和薪资等信息"
        />
        <button class="rw-btn primary" :disabled="collecting || !manualJdText.trim()">
          解析并添加
        </button>
      </form>
    </div>
    <div class="overlay" v-if="searchOpen" @click.self="searchOpen = false">
      <section class="panel modal quick">
        <label class="input-icon"
          ><Search /><input
            ref="finder"
            v-model="term"
            placeholder="搜索岗位、公司、经历"
            @keydown.enter="
              searchJobs[0] ? openJob(searchJobs[0].id) : searchExps[0] && editExp(searchExps[0])
            "
        /></label>
        <small v-if="searchJobs.length">岗位</small>
        <button v-for="job in searchJobs" :key="job.id" @click="openJob(job.id)">
          <BriefcaseBusiness />{{ job.company ? job.title + ' · ' + job.company : job.title }}
        </button>
        <small v-if="searchExps.length">经历</small>
        <button v-for="exp in searchExps" :key="exp.id" @click="editExp(exp)">
          <FileText />{{ exp.title }}
        </button>
        <div class="nothing" v-if="!searchJobs.length && !searchExps.length">没有匹配结果</div>
      </section>
    </div>
    <div v-if="toast" role="status" class="toast" :class="{ error: toast.type === 'err' }">
      <Check v-if="toast.type === 'ok'" />{{ toast.text }}
    </div>
    <ExperienceModal
      :open="showExpModal"
      :editing="editingExp"
      @close="showExpModal = false"
      @save="handleSaveExperience"
    />
    <SettingsDrawer
      :open="showSettings"
      :ai-settings="aiSettings"
      :profile="profile"
      :rules="redactionRules"
      @close="showSettings = false"
      @update-ai="updateAiSettings"
      @save-profile="handleSaveProfile"
      @create-rule="handleCreateRule"
      @toggle-rule="handleToggleRule"
      @delete-rule="handleDeleteRule"
      @export-backup="handleExportBackup"
      @import-backup="handleImportBackup"
    />
  </div>
</template>
