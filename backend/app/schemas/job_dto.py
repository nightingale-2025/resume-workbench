"""M7/M8 岗位雷达、预设筛选、方向趋势与脱敏 AI 差距分析 DTO 契约。"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

JobStatus = Literal["inbox", "shortlisted", "tailored", "archived"]
JobAdapterType = Literal["mcp_jobs", "offline_demo"]
DiagnosticStatus = Literal[
    "ok",
    "cached",
    "stale",
    "rate_limited",
    "login_required",
    "unavailable",
    "error",
]


def _clean_string_list(values: list[str]) -> list[str]:
    """清洗并去重字符串列表（忽略纯空白项）。"""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in values:
        text = item.strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


def _validate_optional_http_url(value: str) -> str:
    """校验可选 URL：允许为空，非空时仅放行 http:// 或 https://。"""
    cleaned = value.strip()
    if cleaned and not cleaned.startswith(("http://", "https://")):
        raise ValueError("链接必须以 http:// 或 https:// 开头")
    return cleaned


class JobFilterPresetCreate(BaseModel):
    """创建或更新岗位筛选预设限制入参 DTO。"""

    name: str = Field(min_length=1, max_length=80)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    bonus_keywords: list[str] = Field(default_factory=list, max_length=20)
    exclude_keywords: list[str] = Field(default_factory=list, max_length=20)
    cities: list[str] = Field(default_factory=list, max_length=15)
    min_salary_k: int | None = Field(default=None, ge=0, le=500)
    max_work_years: int | None = Field(default=None, ge=0, le=30)
    education_levels: list[str] = Field(default_factory=list, max_length=10)
    job_types: list[str] = Field(default_factory=list, max_length=10)
    is_default: bool = False

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("筛选预设名称不能为空白字符")
        return cleaned

    @field_validator(
        "keywords",
        "bonus_keywords",
        "exclude_keywords",
        "cities",
        "education_levels",
        "job_types",
    )
    @classmethod
    def normalize_lists(cls, value: list[str]) -> list[str]:
        return _clean_string_list(value)


class JobFilterPresetOut(JobFilterPresetCreate):
    """岗位筛选预设出参 DTO。"""

    id: int


class RawJobCandidate(BaseModel):
    """采集/导入阶段的候选岗位结构（归一化前兼容外部 JSON）。"""

    source_platform: str = Field(default="manual", max_length=32)
    external_id: str = Field(default="", max_length=128)
    title: str = Field(min_length=1, max_length=120)
    company: str = Field(default="", max_length=120)
    city: str = Field(default="", max_length=64)
    salary_text: str = Field(default="", max_length=64)
    work_year: str = Field(default="", max_length=32)
    education: str = Field(default="", max_length=32)
    job_type: str = Field(default="", max_length=32)
    job_category: str = Field(default="", max_length=64)
    source_url: str = Field(default="", max_length=500)
    jd_text: str = Field(default="", max_length=15000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    coverage: str = Field(default="manual_paste", max_length=32)
    fetched_at: str = Field(default="", max_length=32)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("岗位名称不能为空白字符")
        return cleaned

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        return _validate_optional_http_url(value)


class JobCollectRequest(BaseModel):
    """主动拉取招聘源（真实 mcp-jobs / 离线源）入参 DTO，支持多关键词拉取。"""

    adapter: JobAdapterType = "mcp_jobs"
    keyword: str = Field(default="", max_length=100)
    keywords: list[str] = Field(default_factory=list, max_length=10)
    city: str = Field(default="", max_length=64)
    salary: str = Field(default="", max_length=32)
    work_year: str = Field(default="", max_length=32)
    education: str = Field(default="", max_length=32)
    job_type: str = Field(default="", max_length=32)
    max_pages: int = Field(default=1, ge=1, le=5)
    preset_id: int | None = Field(default=None, gt=0)
    inline_preset: JobFilterPresetCreate | None = None
    force_refresh: bool = False
    match_any_keyword: bool = True

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, value: list[str]) -> list[str]:
        return _clean_string_list(value)


class JobIngestRequest(BaseModel):
    """手动粘贴 JD 文本或外部 JSON 批量推送入参 DTO。"""

    raw_text: str | None = Field(default=None, max_length=30000)
    jobs: list[RawJobCandidate] | None = Field(default=None, max_length=100)
    source_platform: str = Field(default="manual", max_length=32)
    source_url: str = Field(default="", max_length=500)
    preset_id: int | None = Field(default=None, gt=0)
    inline_preset: JobFilterPresetCreate | None = None
    apply_filter: bool = True

    @field_validator("source_url")
    @classmethod
    def validate_ingest_url(cls, value: str) -> str:
        return _validate_optional_http_url(value)

    @model_validator(mode="after")
    def validate_payload_present(self) -> "JobIngestRequest":
        has_text = bool(self.raw_text and self.raw_text.strip())
        has_jobs = bool(self.jobs and len(self.jobs) > 0)
        if not has_text and not has_jobs:
            raise ValueError("请提供粘贴的 JD 文本或非空的 jobs 岗位列表")
        return self


class JobPostingOut(BaseModel):
    """工作台岗位池标准出参 DTO。"""

    id: int
    source_platform: str
    external_id: str
    title: str
    company: str
    city: str
    salary_text: str
    salary_min_k: int | None
    salary_max_k: int | None
    work_year: str
    work_year_min: int | None
    education: str
    job_type: str
    job_category: str
    source_url: str
    jd_text: str
    extracted_skills: list[str]
    coverage: str
    cache_status: str
    fetched_at: str
    match_score: int
    status: JobStatus
    filter_preset_id: int | None
    linked_resume_id: int | None
    notes: str
    updated_at: str


class JobPostingUpdate(BaseModel):
    """更新工作台岗位状态、绑定简历或备注 DTO。"""

    status: JobStatus | None = None
    linked_resume_id: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class FilteredOutJobOut(BaseModel):
    """被预设筛选条件淘汰的候选岗位审计条目。"""

    title: str
    company: str
    city: str
    source_platform: str
    source_url: str = ""
    reasons: list[str]


class PlatformDiagnosticOut(BaseModel):
    """单平台采集治理诊断信息（缓存、限流、登录墙交接）。"""

    platform: str
    status: DiagnosticStatus
    message: str
    handoff_url: str = ""
    cooldown_remaining_sec: int = 0


class JobCollectReportOut(BaseModel):
    """采集/推送 + 预设筛选的完整可解释报告。"""

    adapter: str
    collected_total: int
    passed_count: int
    newly_inserted_count: int = 0
    filtered_out_count: int
    dedup_updated_count: int
    partial: bool
    cache_status: str
    fetched_at: str
    platform_diagnostics: list[PlatformDiagnosticOut]
    filtered_out_samples: list[FilteredOutJobOut]
    pushed_jobs: list[JobPostingOut]


class AdapterStatusOut(BaseModel):
    """数据源适配器探测与冷却状态 DTO。"""

    id: str
    name: str
    available: bool
    description: str
    discovered_tools: list[str] = Field(default_factory=list)
    cooldowns: dict[str, int] = Field(default_factory=dict)


class TrendDateBucket(BaseModel):
    date: str
    count: int


class TrendCountBucket(BaseModel):
    label: str
    count: int


class JobTrendsOut(BaseModel):
    """方向判断数据看板统计出参 DTO（任务二）。"""

    total_jobs: int
    date_range: str
    by_date: list[TrendDateBucket]
    by_category: list[TrendCountBucket]
    top_skills: list[TrendCountBucket]
    salary_bands: list[TrendCountBucket]
    recommended_direction: str
    evidence_points: list[str]
    invalidation_conditions: list[str]


class LlmClientConfig(BaseModel):
    """OpenAI 兼容大模型端点配置（绝不含 API Key，密钥仅经请求头透传）。"""

    base_url: str = Field(default="http://127.0.0.1:11434/v1", min_length=1, max_length=255)
    model: str = Field(default="qwen2.5:7b", min_length=1, max_length=100)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    timeout_sec: int = Field(default=30, ge=5, le=120)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("模型接口地址必须以 http:// 或 https:// 开头")
        return cleaned


class GapAnalysisRequest(BaseModel):
    """双门禁脱敏 AI 岗位差距诊断入参 DTO（支持直接基于经历库或指定简历分析）。"""

    resume_id: int | None = Field(default=None, gt=0)
    redacted_resume_markdown: str = Field(min_length=10, max_length=40000)
    redacted_pool_summary: str = Field(default="", max_length=20000)
    use_llm: bool = False
    llm_config: LlmClientConfig | None = None


class MatchedRequirementOut(BaseModel):
    requirement: str
    evidence: str
    status: Literal["matched", "partial"] = "matched"


class PoolMissingItemOut(BaseModel):
    experience_id: int
    title: str
    category: str
    matched_skills: list[str]
    reason: str


class OverrideSuggestionOut(BaseModel):
    experience_id: int
    current_title: str
    jd_quote: str
    reason: str
    suggested_content_md: str


class TrueGapItemOut(BaseModel):
    priority: Literal["P0", "P1"]
    skill_or_requirement: str
    jd_quote: str
    status: Literal["missing", "partial"] = "missing"
    estimated_duration: str
    action_advice: str


class ActionPlanStepOut(BaseModel):
    step: int
    priority: Literal["P0", "P1"]
    title: str
    estimated_duration: str
    deliverable: str


class GapAnalysisOut(BaseModel):
    """脱敏 AI 岗位差距诊断完整出参 DTO（任务三）。"""

    id: int
    job_id: int
    resume_id: int | None
    mode: Literal["local_rules", "llm_enhanced"]
    llm_model: str
    llm_fallback_notice: str = ""
    match_score: int
    summary: str
    matched_requirements: list[MatchedRequirementOut]
    pool_missing_items: list[PoolMissingItemOut]
    override_suggestions: list[OverrideSuggestionOut]
    true_gaps: list[TrueGapItemOut]
    action_plan: list[ActionPlanStepOut]
    redacted_prompt_fallback: str
    created_at: str


class ObjectiveMetricOut(BaseModel):
    """可核对、零主观打分的客观评估指标 DTO（任务四）。"""

    id: str
    name: str
    value: float
    target: float
    unit: str
    ratio_percent: int
    data_source: str
    as_of_date: str
    detail: str


class ReadinessActionOut(BaseModel):
    priority: Literal["P0", "P1"]
    title: str
    basis: str


class ProfileReadinessOut(BaseModel):
    """客观画像评估总览 DTO（任务四 + 任务五局限性说明）。"""

    as_of_date: str
    metrics: list[ObjectiveMetricOut]
    next_actions: list[ReadinessActionOut]
    limitations: list[str]


McpPlatformName = Literal["zhipin", "liepin", "zhaopin", "51job"]


class McpPlatformSessionOut(BaseModel):
    """单个招聘平台的本机 MCP 会话连接状态。"""

    platform: str
    label: str
    logged_in: str
    session_evidence: str
    note: str
    login_in_progress: bool = False
    last_login_at: str = ""
    last_verified_at: str = ""


class McpRuntimeStatusOut(BaseModel):
    """本机 mcp-jobs 运行态、工具列表与四大平台登录状态汇总。"""

    available: bool
    server_version: str = ""
    managed_chrome_running: bool = False
    has_saved_profile: bool = False
    browser_closed_with_saved_profile: bool = False
    discovered_tools: list[str] = Field(default_factory=list)
    platforms: list[McpPlatformSessionOut] = Field(default_factory=list)
    message: str = ""


class McpPlatformLoginRequest(BaseModel):
    """拉起本机官方浏览器窗口供用户自行扫码/登录的请求 DTO。"""

    platform: McpPlatformName
    wait_seconds: int = Field(default=180, ge=30, le=600)


class McpPlatformLoginOut(BaseModel):
    """平台登录窗口拉起状态回执 DTO。"""

    platform: McpPlatformName
    state: Literal["waiting_for_login", "already_running", "unavailable"]
    message: str


class ResumeFileExtractRequest(BaseModel):
    """本地文件（PDF / DOCX / MD / TXT）纯文本提取入参 DTO（仅本机回环处理）。"""

    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=12_000_000)


class ResumeFileExtractOut(BaseModel):
    """简历文件本地文本提取出参 DTO。"""

    filename: str
    file_type: str
    extracted_text: str
    char_count: int


class ResumeParseRequest(BaseModel):
    """双门禁脱敏简历解析入参 DTO（仅接收前端已完成本地脱敏的简历文本）。"""

    redacted_resume_text: str = Field(min_length=10, max_length=50000)
    use_llm: bool = False
    llm_config: LlmClientConfig | None = None


class ParsedExperienceCandidate(BaseModel):
    """从简历中自动提取的结构化经历候选条目。"""

    category: Literal["education", "internship", "project", "research", "award", "skill"]
    title: str = Field(min_length=1, max_length=100)
    organization: str = Field(default="", max_length=100)
    role: str = Field(default="", max_length=80)
    start_date: str = Field(default="2025-09", max_length=7)
    end_date: str | None = None
    is_current: bool = False
    date_inferred: bool = False
    content_md: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class ResumeParseOut(BaseModel):
    """简历 AI/规则自动提取结果（结构化经历 + 推荐求职关键词）。"""

    mode: Literal["local_rules", "llm_enhanced"]
    llm_model: str = ""
    fallback_notice: str = ""
    summary: str
    inferred_direction: str
    extracted_keywords: list[str]
    experiences: list[ParsedExperienceCandidate]
