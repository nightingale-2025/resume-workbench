"""M7/M8 岗位雷达、筛选预设、方向趋势与双门禁脱敏 AI 差距分析 RESTful API 路由层。"""

from typing import Literal

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.routers.api import get_db
from app.schemas.job_dto import (
    AdapterStatusOut,
    GapAnalysisOut,
    GapAnalysisRequest,
    JobCollectReportOut,
    JobCollectRequest,
    JobFilterPresetCreate,
    JobFilterPresetOut,
    JobIngestRequest,
    JobPostingOut,
    JobPostingUpdate,
    JobStatus,
    JobTrendsOut,
    McpPlatformLoginOut,
    McpPlatformLoginRequest,
    McpRuntimeStatusOut,
    ProfileReadinessOut,
    ResumeFileExtractOut,
    ResumeFileExtractRequest,
    ResumeParseOut,
    ResumeParseRequest,
)
from app.services.experience_service import ExperienceService
from app.services.gap_analysis_service import GapAnalysisService
from app.services.job_normalizer import extract_skills
from app.services.job_service import JobService
from app.services.resume_intake_service import (
    ResumeIntakeService,
    extract_text_from_base64_file,
)

job_router = APIRouter(prefix="/api", tags=["job-radar-and-gap-analysis"])


def _collect_reference_skills(db: Session) -> set[str]:
    """从经历母库只读汇总技能词，由路由层传入 M7，保持 M7 与 M2 零耦合。"""
    experiences = ExperienceService(db).list_experiences()
    skills: set[str] = set()
    for exp in experiences:
        for tag in exp.tags:
            if tag.strip():
                skills.add(tag.strip())
        for sk in extract_skills(f"{exp.title}\n{exp.content_md}"):
            skills.add(sk)
    return skills


# ------------------------------------------------------------------
# API-22 ~ API-25：岗位筛选预设 CRUD
# ------------------------------------------------------------------


@job_router.get("/job-presets", response_model=list[JobFilterPresetOut])
def list_job_presets(db: Session = Depends(get_db)) -> list[JobFilterPresetOut]:
    """API-22：获取岗位筛选预设限制列表。"""
    return JobService(db).list_presets()


@job_router.post(
    "/job-presets",
    response_model=JobFilterPresetOut,
    status_code=status.HTTP_201_CREATED,
)
def create_job_preset(
    payload: JobFilterPresetCreate, db: Session = Depends(get_db)
) -> JobFilterPresetOut:
    """API-23：新建岗位筛选预设限制。"""
    return JobService(db).create_preset(payload)


@job_router.put("/job-presets/{preset_id}", response_model=JobFilterPresetOut)
def update_job_preset(
    preset_id: int, payload: JobFilterPresetCreate, db: Session = Depends(get_db)
) -> JobFilterPresetOut:
    """API-24：更新指定岗位筛选预设。"""
    return JobService(db).update_preset(preset_id, payload)


@job_router.delete("/job-presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job_preset(preset_id: int, db: Session = Depends(get_db)) -> Response:
    """API-25：删除指定岗位筛选预设。"""
    JobService(db).delete_preset(preset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------
# API-26 ~ API-32：数据源探测、采集治理、粘贴/JSON 推送、岗位池与趋势
# ------------------------------------------------------------------


@job_router.get("/jobs/adapters", response_model=list[AdapterStatusOut])
def list_job_adapters(db: Session = Depends(get_db)) -> list[AdapterStatusOut]:
    """API-26：探测可用招聘数据源适配器、mcp-jobs 工具及各平台冷却状态。"""
    return JobService(db).list_adapters()


@job_router.post("/jobs/collect", response_model=JobCollectReportOut)
def collect_jobs(
    payload: JobCollectRequest, db: Session = Depends(get_db)
) -> JobCollectReportOut:
    """API-27：调用 mcp-jobs 或离线演示源拉取岗位，经缓存/冷却/预设筛选后推送工作台。"""
    ref_skills = _collect_reference_skills(db)
    return JobService(db).collect_jobs(payload, reference_skills=ref_skills)


@job_router.post("/jobs/ingest", response_model=JobCollectReportOut)
def ingest_jobs(
    payload: JobIngestRequest, db: Session = Depends(get_db)
) -> JobCollectReportOut:
    """API-28：解析粘贴 JD 文本或外部 JSON 岗位数组，经预设筛选后推送工作台。"""
    ref_skills = _collect_reference_skills(db)
    return JobService(db).ingest_jobs(payload, reference_skills=ref_skills)


@job_router.get("/jobs/trends", response_model=JobTrendsOut)
def get_job_trends(db: Session = Depends(get_db)) -> JobTrendsOut:
    """API-32：生成基于岗位池真实样本的方向判断趋势统计与失效条件。"""
    return JobService(db).compute_trends()


@job_router.get("/jobs", response_model=list[JobPostingOut])
def list_jobs(
    status_filter: JobStatus | None = None,
    platform: str | None = None,
    job_category: str | None = None,
    q: str | None = None,
    sort: Literal["match_desc", "date_desc"] = "match_desc",
    db: Session = Depends(get_db),
) -> list[JobPostingOut]:
    """API-29：按状态、平台、职类与关键词检索工作台岗位池。"""
    return JobService(db).list_jobs(
        status=status_filter,
        platform=platform,
        job_category=job_category,
        q=q,
        sort=sort,
    )


@job_router.patch("/jobs/{job_id}", response_model=JobPostingOut)
def update_job(
    job_id: int, payload: JobPostingUpdate, db: Session = Depends(get_db)
) -> JobPostingOut:
    """API-30：更新岗位流转状态、绑定简历版本或备注。"""
    return JobService(db).update_job(job_id, payload)


@job_router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, db: Session = Depends(get_db)) -> Response:
    """API-31：删除工作台岗位记录（级联清理关联差距报告）。"""
    JobService(db).delete_job(job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------
# API-33 ~ API-34：双门禁脱敏 AI 差距诊断与客观画像评估
# ------------------------------------------------------------------


@job_router.post(
    "/jobs/{job_id}/gap-analysis",
    response_model=GapAnalysisOut,
    status_code=status.HTTP_201_CREATED,
)
def run_job_gap_analysis(
    job_id: int,
    payload: GapAnalysisRequest,
    x_llm_api_key: str = Header(default="", alias="X-LLM-API-Key"),
    db: Session = Depends(get_db),
) -> GapAnalysisOut:
    """API-33a：执行双门禁隐私脱敏岗位差距诊断（API Key 仅按次透传，绝不落库）。"""
    return GapAnalysisService(db).run_gap_analysis(
        job_id=job_id, req=payload, api_key=x_llm_api_key
    )


@job_router.get("/jobs/{job_id}/gap-analyses", response_model=list[GapAnalysisOut])
def list_job_gap_analyses(
    job_id: int, db: Session = Depends(get_db)
) -> list[GapAnalysisOut]:
    """API-33b：查询指定岗位的历史差距诊断报告列表。"""
    return GapAnalysisService(db).list_gap_analyses(job_id)


@job_router.get("/mcp/status", response_model=McpRuntimeStatusOut)
def get_mcp_runtime_status(db: Session = Depends(get_db)) -> McpRuntimeStatusOut:
    """API-26b：实时探测本机 mcp-jobs 服务版本、可用工具及四大平台会话状态。"""
    return JobService(db).get_mcp_runtime_status()


@job_router.post(
    "/mcp/platform-login",
    response_model=McpPlatformLoginOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_mcp_platform_login(
    payload: McpPlatformLoginRequest, db: Session = Depends(get_db)
) -> McpPlatformLoginOut:
    """API-26c：调用 mcp_platform_login 拉起本机官方浏览器登录窗口（由用户本人扫码登录）。"""
    return JobService(db).trigger_mcp_platform_login(
        platform=payload.platform, wait_seconds=payload.wait_seconds
    )


@job_router.post("/jobs/{job_id}/enrich-detail", response_model=JobPostingOut)
def enrich_job_detail(job_id: int, db: Session = Depends(get_db)) -> JobPostingOut:
    """API-30b：通过 mcp_job_detail 补齐单条缓存岗位的完整官方 JD 文本。"""
    return JobService(db).enrich_job_detail(job_id)


@job_router.post("/resume-intake/extract-text", response_model=ResumeFileExtractOut)
def extract_resume_file_text(payload: ResumeFileExtractRequest) -> ResumeFileExtractOut:
    """API-35a：本地解析 PDF / DOCX / MD / TXT 简历纯文本（不落盘、不出网，返回浏览器本地脱敏）。"""
    return extract_text_from_base64_file(payload)


@job_router.post("/resume-intake/parse", response_model=ResumeParseOut)
def parse_redacted_resume(
    payload: ResumeParseRequest,
    x_llm_api_key: str = Header(default="", alias="X-LLM-API-Key"),
    db: Session = Depends(get_db),
) -> ResumeParseOut:
    """API-35b：双门禁脱敏简历解析——提取结构化经历与推荐 MCP 求职关键词。"""
    return ResumeIntakeService(db).parse_redacted_resume(payload, api_key=x_llm_api_key)


@job_router.get("/profile/readiness", response_model=ProfileReadinessOut)
def get_profile_readiness(
    resume_id: int | None = None, db: Session = Depends(get_db)
) -> ProfileReadinessOut:
    """API-34：计算基于数据库真实记录的零主观打分客观画像指标与局限性说明。"""
    return GapAnalysisService(db).compute_profile_readiness(resume_id=resume_id)
