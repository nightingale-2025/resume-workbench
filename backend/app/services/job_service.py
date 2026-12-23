"""M7 核心服务：岗位采集治理（缓存/冷却/降级）、预设筛选推送、岗位池 CRUD 与方向趋势统计。

架构约束：M7 仅单向依赖底层 S1（ORM / Schema / Exceptions），绝不反向依赖 M2 或 M3。
"""

import hashlib
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateItemError, EntityNotFoundError, ValidationDomainError
from app.models.entities import JobFetchCache, JobFilterPreset, JobPosting, Resume
from app.schemas.job_dto import (
    AdapterStatusOut,
    FilteredOutJobOut,
    JobCollectReportOut,
    JobCollectRequest,
    JobFilterPresetCreate,
    JobFilterPresetOut,
    JobIngestRequest,
    JobPostingOut,
    JobPostingUpdate,
    JobTrendsOut,
    McpPlatformLoginOut,
    McpPlatformName,
    McpRuntimeStatusOut,
    PlatformDiagnosticOut,
    RawJobCandidate,
    TrendCountBucket,
    TrendDateBucket,
)
from app.services.job_adapters import (
    AdapterFetchResult,
    JobSourceAdapter,
    McpJobsAdapter,
    OfflineDemoAdapter,
    resolve_query_keywords,
)
from app.services.job_normalizer import (
    NormalizedJobData,
    clean_plain_text,
    evaluate_job_with_preset,
    extract_skills,
    normalize_candidate,
    parse_raw_jd_text,
)

# 参考 mergedao/mcp-jobs 的 TTL 缓存与平台冷却策略
NORMAL_CACHE_TTL = timedelta(minutes=10)
EMPTY_CACHE_TTL = timedelta(minutes=2)
STALE_FALLBACK_TTL = timedelta(hours=24)
PLATFORM_COOLDOWN_SECONDS: dict[str, int] = {
    "boss": 12,
    "zhaopin": 6,
    "liepin": 4,
    "51job": 4,
    "mcp_jobs": 6,
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class JobService:
    """M7 岗位雷达与筛选治理服务类。"""

    def __init__(
        self,
        db: Session,
        adapters: dict[str, JobSourceAdapter] | None = None,
        now_fn=None,
    ) -> None:
        self._db = db
        self._adapters: dict[str, JobSourceAdapter] = adapters or {
            "mcp_jobs": McpJobsAdapter(),
            "offline_demo": OfflineDemoAdapter(),
        }
        self._now = now_fn or _utc_now

    # ------------------------------------------------------------------
    # 1. 筛选预设（JobFilterPreset）CRUD
    # ------------------------------------------------------------------

    def list_presets(self) -> list[JobFilterPresetOut]:
        """查询所有岗位筛选预设（按默认优先、更新时间倒序）。"""
        rows = self._db.scalars(
            select(JobFilterPreset).order_by(
                desc(JobFilterPreset.is_default), desc(JobFilterPreset.id)
            )
        ).all()
        return [self._preset_to_dto(row) for row in rows]

    def get_preset(self, preset_id: int) -> JobFilterPreset:
        preset = self._db.get(JobFilterPreset, preset_id)
        if preset is None:
            raise EntityNotFoundError(f"岗位筛选预设 #{preset_id} 不存在")
        return preset

    def create_preset(self, payload: JobFilterPresetCreate) -> JobFilterPresetOut:
        """创建一条新的岗位筛选预设限制。"""
        exists = self._db.scalar(
            select(JobFilterPreset).where(JobFilterPreset.name == payload.name)
        )
        if exists is not None:
            raise DuplicateItemError(f"已存在同名筛选预设「{payload.name}」")

        if payload.is_default:
            self._clear_default_presets()

        entity = JobFilterPreset(
            name=payload.name,
            keywords_json=json.dumps(payload.keywords, ensure_ascii=False),
            bonus_keywords_json=json.dumps(payload.bonus_keywords, ensure_ascii=False),
            exclude_keywords_json=json.dumps(payload.exclude_keywords, ensure_ascii=False),
            cities_json=json.dumps(payload.cities, ensure_ascii=False),
            min_salary_k=payload.min_salary_k,
            max_work_years=payload.max_work_years,
            education_levels_json=json.dumps(payload.education_levels, ensure_ascii=False),
            job_types_json=json.dumps(payload.job_types, ensure_ascii=False),
            is_default=payload.is_default,
        )
        self._db.add(entity)
        self._db.commit()
        self._db.refresh(entity)
        return self._preset_to_dto(entity)

    def update_preset(self, preset_id: int, payload: JobFilterPresetCreate) -> JobFilterPresetOut:
        """更新已有筛选预设限制。"""
        entity = self.get_preset(preset_id)
        dup = self._db.scalar(
            select(JobFilterPreset).where(
                JobFilterPreset.name == payload.name, JobFilterPreset.id != preset_id
            )
        )
        if dup is not None:
            raise DuplicateItemError(f"已存在同名筛选预设「{payload.name}」")

        if payload.is_default:
            self._clear_default_presets(exclude_id=preset_id)

        entity.name = payload.name
        entity.keywords_json = json.dumps(payload.keywords, ensure_ascii=False)
        entity.bonus_keywords_json = json.dumps(payload.bonus_keywords, ensure_ascii=False)
        entity.exclude_keywords_json = json.dumps(payload.exclude_keywords, ensure_ascii=False)
        entity.cities_json = json.dumps(payload.cities, ensure_ascii=False)
        entity.min_salary_k = payload.min_salary_k
        entity.max_work_years = payload.max_work_years
        entity.education_levels_json = json.dumps(payload.education_levels, ensure_ascii=False)
        entity.job_types_json = json.dumps(payload.job_types, ensure_ascii=False)
        entity.is_default = payload.is_default
        self._db.commit()
        self._db.refresh(entity)
        return self._preset_to_dto(entity)

    def delete_preset(self, preset_id: int) -> None:
        entity = self.get_preset(preset_id)
        self._db.delete(entity)
        self._db.commit()

    def _clear_default_presets(self, exclude_id: int | None = None) -> None:
        rows = self._db.scalars(
            select(JobFilterPreset).where(JobFilterPreset.is_default.is_(True))
        ).all()
        for row in rows:
            if exclude_id is None or row.id != exclude_id:
                row.is_default = False

    # ------------------------------------------------------------------
    # 2. 数据源探测、缓存冷却治理、采集与推送筛选
    # ------------------------------------------------------------------

    def get_mcp_runtime_status(self) -> McpRuntimeStatusOut:
        """实时查询本机 mcp-jobs 服务状态、发现工具与四大平台登录状态。"""
        adapter = self._adapters.get("mcp_jobs")
        if isinstance(adapter, McpJobsAdapter):
            return adapter.get_runtime_status()
        return McpRuntimeStatusOut(available=False, message="未配置 mcp-jobs 适配器")

    def trigger_mcp_platform_login(
        self, platform: McpPlatformName, wait_seconds: int = 180
    ) -> McpPlatformLoginOut:
        """拉起 mcp-jobs 官方浏览器登录窗口，由用户本人完成扫码/登录。"""
        adapter = self._adapters.get("mcp_jobs")
        if isinstance(adapter, McpJobsAdapter):
            return adapter.trigger_platform_login(platform=platform, wait_seconds=wait_seconds)
        return McpPlatformLoginOut(
            platform=platform,
            state="unavailable",
            message="未配置 mcp-jobs 适配器",
        )

    def enrich_job_detail(self, job_id: int) -> JobPostingOut:
        """调用 mcp_job_detail 补齐单条缓存岗位的完整官方 JD 文本与技能标签。"""
        job = self.get_job(job_id)
        if not job.source_url:
            raise ValidationDomainError("该岗位缺少官方原站链接，无法通过 MCP 补全完整 JD")
        adapter = self._adapters.get("mcp_jobs")
        if not isinstance(adapter, McpJobsAdapter):
            raise ValidationDomainError("当前未配置 mcp-jobs 适配器，无法拉取岗位详情")

        payload = adapter.fetch_job_detail(job.source_url)
        cleaned_desc = ""
        for container in (payload.get("jobDetail"), payload.get("detail"), payload):
            if not isinstance(container, dict):
                continue
            for key in ("jobDescription", "description", "jobDesc", "jd"):
                val = container.get(key)
                if isinstance(val, str):
                    cleaned_desc = clean_plain_text(val)
                    if cleaned_desc:
                        break
            if cleaned_desc:
                break

        if not cleaned_desc:
            status = str(payload.get("status") or "")
            action = str(payload.get("action") or "").strip()
            if status == "login_required":
                raise ValidationDomainError(
                    "补全 JD 失败：目标招聘平台需要登录，请先点击上方平台胶囊在 Chrome 登录后重试"
                )
            if status == "access_restricted":
                raise ValidationDomainError(
                    "补全 JD 失败：目标页面触发安全验证，请点击「原站」在浏览器核验或手动粘贴 JD"
                )
            if status == "browser_required":
                raise ValidationDomainError(
                    "补全 JD 失败：未检测到托管 Chrome，请先点击上方平台胶囊打开浏览器或手动粘贴 JD"
                )
            detail_hint = action or "目标页面未解析出岗位 JD 正文，建议点击「原站」手动复制粘贴"
            raise ValidationDomainError(f"未能补全岗位详情：{detail_hint}")

        job.jd_text = cleaned_desc
        merged_skills = extract_skills(
            f"{job.title}\n{cleaned_desc}",
            extra_skills=json.loads(job.extracted_skills_json),
        )
        job.extracted_skills_json = json.dumps(merged_skills, ensure_ascii=False)
        self._db.commit()
        self._db.refresh(job)
        return self._job_to_dto(job)

    def list_adapters(self) -> list[AdapterStatusOut]:
        """返回全部可用数据源适配器及当前冷却秒数。"""
        cooldowns = self._get_active_cooldowns()
        statuses = [adapter.check_status(cooldowns) for adapter in self._adapters.values()]
        statuses.append(
            AdapterStatusOut(
                id="manual_ingest",
                name="JD 文本粘贴 / JSON 批量推送",
                available=True,
                description=(
                    "支持直接粘贴招聘网站 JD 文本，"
                    "或导入 mcp-jobs / WorkBuddy 导出的 JSON 岗位包。"
                ),
                discovered_tools=["ingest_jd_text", "ingest_jobs_json"],
                cooldowns={},
            )
        )
        return statuses

    def collect_jobs(
        self,
        req: JobCollectRequest,
        reference_skills: set[str] | None = None,
    ) -> JobCollectReportOut:
        """从指定适配器拉取岗位，经缓存/冷却/降级治理与预设筛选后推送至工作台。"""
        adapter = self._adapters.get(req.adapter)
        if adapter is None:
            raise ValidationDomainError(f"不支持的数据源适配器：{req.adapter}")

        preset_dto, preset_id = self._resolve_preset(req.preset_id, req.inline_preset)
        query_terms = (
            resolve_query_keywords(req, fallback_empty=True)
            if req.adapter == "mcp_jobs" and req.match_any_keyword
            else []
        )
        cache_key = self._build_cache_key(req)
        now = self._now()

        cache_entry = self._db.scalar(
            select(JobFetchCache).where(JobFetchCache.cache_key == cache_key)
        )

        # 1. 热缓存命中（参考 mcp-jobs：10 分钟正常缓存 / 2 分钟空结果缓存）
        if (
            not req.force_refresh
            and cache_entry is not None
            and _ensure_utc(cache_entry.expires_at) > now
        ):
            cached_candidates = self._deserialize_cached_candidates(cache_entry.payload_json)
            diag = PlatformDiagnosticOut(
                platform=req.adapter,
                status="cached",
                message=f"命中本地 TTL 缓存（{len(cached_candidates)} 条），跳过重复外发请求",
            )
            return self._filter_and_push(
                adapter_name=req.adapter,
                candidates=cached_candidates,
                preset=preset_dto,
                preset_id=preset_id,
                partial=False,
                cache_status="cached",
                diagnostics=[diag],
                reference_skills=reference_skills,
                query_terms=query_terms,
            )

        # 2. 分平台冷却检查（仅对实时外部采集生效，避免高频触发风控）
        cooldown_rem = self._cooldown_remaining(req.adapter, now)
        if req.adapter != "offline_demo" and cooldown_rem > 0:
            if cache_entry is not None and _ensure_utc(cache_entry.stale_until) > now:
                stale_candidates = self._deserialize_cached_candidates(cache_entry.payload_json)
                diag = PlatformDiagnosticOut(
                    platform=req.adapter,
                    status="stale",
                    message=f"平台冷却期（剩余 {cooldown_rem}s），已回退 24h 内旧缓存",
                    cooldown_remaining_sec=cooldown_rem,
                )
                return self._filter_and_push(
                    adapter_name=req.adapter,
                    candidates=stale_candidates,
                    preset=preset_dto,
                    preset_id=preset_id,
                    partial=True,
                    cache_status="stale",
                    diagnostics=[diag],
                    reference_skills=reference_skills,
                    query_terms=query_terms,
                )
            diag = PlatformDiagnosticOut(
                platform=req.adapter,
                status="rate_limited",
                message=f"平台处于请求冷却期（剩余 {cooldown_rem}s），且暂无可回退缓存",
                cooldown_remaining_sec=cooldown_rem,
            )
            return JobCollectReportOut(
                adapter=req.adapter,
                collected_total=0,
                passed_count=0,
                filtered_out_count=0,
                dedup_updated_count=0,
                partial=True,
                cache_status="rate_limited",
                fetched_at=now.date().isoformat(),
                platform_diagnostics=[diag],
                filtered_out_samples=[],
                pushed_jobs=[],
            )

        # 3. 执行适配器拉取
        result: AdapterFetchResult = adapter.fetch(req)

        # 4. 上游失败时尝试 24 小时 Stale 过期缓存兜底
        if (
            result.failed
            and cache_entry is not None
            and _ensure_utc(cache_entry.stale_until) > now
        ):
            stale_candidates = self._deserialize_cached_candidates(cache_entry.payload_json)
            diagnostics = [
                *result.diagnostics,
                PlatformDiagnosticOut(
                    platform=req.adapter,
                    status="stale",
                    message=(
                        f"实时拉取失败，已自动降级使用 24h 内旧缓存（{len(stale_candidates)} 条）"
                    ),
                ),
            ]
            return self._filter_and_push(
                adapter_name=req.adapter,
                candidates=stale_candidates,
                preset=preset_dto,
                preset_id=preset_id,
                partial=True,
                cache_status="stale",
                diagnostics=diagnostics,
                reference_skills=reference_skills,
                query_terms=query_terms,
            )

        # 5. 写入/刷新 TTL 缓存（若仅因未登录导致 0 条，不缓存空结果以免登录后无法立即重试）
        only_login_blocked = len(result.candidates) == 0 and any(
            d.status == "login_required" for d in result.diagnostics
        )
        if not only_login_blocked and (not result.failed or result.candidates):
            self._upsert_cache(cache_key, req.adapter, result.candidates, now)

        return self._filter_and_push(
            adapter_name=req.adapter,
            candidates=result.candidates,
            preset=preset_dto,
            preset_id=preset_id,
            partial=result.partial,
            cache_status="live",
            diagnostics=result.diagnostics,
            reference_skills=reference_skills,
            query_terms=query_terms,
        )

    def ingest_jobs(
        self,
        req: JobIngestRequest,
        reference_skills: set[str] | None = None,
    ) -> JobCollectReportOut:
        """接收粘贴的 JD 文本或外部 JSON 岗位数组，经清洗筛选后推送至工作台。"""
        candidates: list[RawJobCandidate] = []
        if req.raw_text and req.raw_text.strip():
            candidates.extend(
                parse_raw_jd_text(
                    req.raw_text,
                    source_platform=req.source_platform,
                    source_url=req.source_url,
                )
            )
        if req.jobs:
            candidates.extend(req.jobs)

        preset_dto: JobFilterPresetCreate | None = None
        preset_id: int | None = None
        if req.apply_filter:
            preset_dto, preset_id = self._resolve_preset(req.preset_id, req.inline_preset)

        diag = PlatformDiagnosticOut(
            platform=req.source_platform or "manual",
            status="ok",
            message=f"共解析接收 {len(candidates)} 条候选岗位",
        )
        return self._filter_and_push(
            adapter_name="manual_ingest",
            candidates=candidates,
            preset=preset_dto,
            preset_id=preset_id,
            partial=False,
            cache_status="manual",
            diagnostics=[diag],
            reference_skills=reference_skills,
        )

    # ------------------------------------------------------------------
    # 3. 工作台岗位池 CRUD
    # ------------------------------------------------------------------

    def list_jobs(
        self,
        status: str | None = None,
        platform: str | None = None,
        job_category: str | None = None,
        q: str | None = None,
        sort: str = "match_desc",
    ) -> list[JobPostingOut]:
        """按状态、平台、职类、关键词检索工作台岗位池。"""
        stmt = select(JobPosting)
        if status:
            stmt = stmt.where(JobPosting.status == status)
        if platform:
            stmt = stmt.where(JobPosting.source_platform == platform)
        if job_category:
            stmt = stmt.where(JobPosting.job_category == job_category)

        if sort == "date_desc":
            stmt = stmt.order_by(desc(JobPosting.fetched_at), desc(JobPosting.match_score))
        else:
            stmt = stmt.order_by(desc(JobPosting.match_score), desc(JobPosting.fetched_at))

        rows = self._db.scalars(stmt).all()
        if q and q.strip():
            kw = q.strip().lower()
            rows = [
                row
                for row in rows
                if kw
                in (
                    f"{row.title} {row.company} {row.city} {row.jd_text} "
                    f"{row.extracted_skills_json}"
                ).lower()
            ]
        return [self._job_to_dto(row) for row in rows]

    def get_job(self, job_id: int) -> JobPosting:
        job = self._db.get(JobPosting, job_id)
        if job is None:
            raise EntityNotFoundError(f"岗位 #{job_id} 不存在")
        return job

    def update_job(self, job_id: int, payload: JobPostingUpdate) -> JobPostingOut:
        """更新岗位状态、绑定的简历版本或个人备注。"""
        job = self.get_job(job_id)
        fields = payload.model_fields_set
        if "status" in fields and payload.status is not None:
            job.status = payload.status
        if "linked_resume_id" in fields:
            if payload.linked_resume_id is not None:
                if self._db.get(Resume, payload.linked_resume_id) is None:
                    raise EntityNotFoundError(f"关联的简历版本 #{payload.linked_resume_id} 不存在")
            job.linked_resume_id = payload.linked_resume_id
        if "notes" in fields and payload.notes is not None:
            job.notes = payload.notes

        self._db.commit()
        self._db.refresh(job)
        return self._job_to_dto(job)

    def delete_job(self, job_id: int) -> None:
        job = self.get_job(job_id)
        self._db.delete(job)
        self._db.commit()

    # ------------------------------------------------------------------
    # 4. 方向判断数据看板（任务二：完全数据驱动 + 显式失效条件）
    # ------------------------------------------------------------------

    def compute_trends(self) -> JobTrendsOut:
        """聚合工作台岗位库生成方向判断数据依据（时间趋势、职类分布、技能词频、薪资区间）。"""
        rows = self._db.scalars(select(JobPosting).order_by(JobPosting.fetched_at)).all()
        if not rows:
            return JobTrendsOut(
                total_jobs=0,
                date_range="暂无数据",
                by_date=[],
                by_category=[],
                top_skills=[],
                salary_bands=[],
                recommended_direction="请先通过左侧「岗位雷达」采集或导入至少 3 条岗位",
                evidence_points=["工作台岗位池为空，尚未形成可验证的统计样本。"],
                invalidation_conditions=[
                    (
                        "样本量不足（当前 0 条），任何方向判断均无效；"
                        "建议先按目标关键词收集并筛选 5~10 条以上岗位。"
                    )
                ],
            )

        date_counter = Counter(row.fetched_at[:10] for row in rows if row.fetched_at)
        cat_counter = Counter(row.job_category for row in rows)
        skill_counter: Counter[str] = Counter()
        salary_counter: Counter[str] = Counter()

        for row in rows:
            for sk in json.loads(row.extracted_skills_json):
                skill_counter[sk] += 1
            salary_counter[self._bucket_salary(row.salary_min_k, row.salary_max_k)] += 1

        sorted_dates = sorted(date_counter.keys())
        date_range = (
            f"{sorted_dates[0]} ~ {sorted_dates[-1]}"
            if len(sorted_dates) >= 2
            else (sorted_dates[0] if sorted_dates else date.today().isoformat())
        )
        top_cat, top_cat_count = cat_counter.most_common(1)[0]
        top_skills = [TrendCountBucket(label=k, count=v) for k, v in skill_counter.most_common(12)]
        top_skill_names = "、".join(item.label for item in top_skills[:5]) or "暂无"

        cat_share = round(100 * top_cat_count / len(rows))
        evidence = [
            f"职类分布（截至 {sorted_dates[-1] if sorted_dates else date.today().isoformat()}）："
            f"「{top_cat}」占比最高，共 {top_cat_count}/{len(rows)} 条（{cat_share}%）。",
            f"高频技能要求（统计区间 {date_range}）：出现最频繁的技能为 {top_skill_names}。",
        ]
        known_sal = [r for r in rows if r.salary_max_k is not None]
        if known_sal:
            avg_high = round(sum(r.salary_max_k or 0 for r in known_sal) / len(known_sal), 1)
            evidence.append(
                f"薪资提取依据（共 {len(known_sal)} 条含明示薪资岗位，日薪已按 22 天折算月薪）："
                f"平均薪资上界约 {avg_high}K/月。"
            )

        invalidation = [
            (
                f"样本规模局限：当前统计仅基于 {len(rows)} 条已入库样本，"
                "若少于 15 条或仅覆盖单一城市，分布结论可能失真。"
            ),
            (
                "筛选偏差（Survivorship Bias）：本统计基于预设关键词过滤后的岗位池，"
                "若预设词过窄或排除了相关方向，会导致职类占比偏斜。"
            ),
            (
                "时间窗口时效性：招聘需求随春招/秋招快速变化，"
                "若数据截止日期超过 30 天未更新，上述趋势与薪资结论将不再成立。"
            ),
        ]

        return JobTrendsOut(
            total_jobs=len(rows),
            date_range=date_range,
            by_date=[TrendDateBucket(date=d, count=date_counter[d]) for d in sorted_dates],
            by_category=[
                TrendCountBucket(label=k, count=v) for k, v in cat_counter.most_common()
            ],
            top_skills=top_skills,
            salary_bands=[
                TrendCountBucket(label=k, count=v) for k, v in salary_counter.most_common()
            ],
            recommended_direction=top_cat,
            evidence_points=evidence,
            invalidation_conditions=invalidation,
        )

    # ------------------------------------------------------------------
    # 内部辅助方法
    # ------------------------------------------------------------------

    def _resolve_preset(
        self,
        preset_id: int | None,
        inline_preset: JobFilterPresetCreate | None,
    ) -> tuple[JobFilterPresetCreate | None, int | None]:
        if inline_preset is not None:
            return inline_preset, preset_id
        if preset_id is not None:
            entity = self.get_preset(preset_id)
            return self._preset_to_create(entity), entity.id
        default_preset = self._db.scalar(
            select(JobFilterPreset).where(JobFilterPreset.is_default.is_(True))
        )
        if default_preset is not None:
            return self._preset_to_create(default_preset), default_preset.id
        return None, None

    def _filter_and_push(
        self,
        adapter_name: str,
        candidates: list[RawJobCandidate],
        preset: JobFilterPresetCreate | None,
        preset_id: int | None,
        partial: bool,
        cache_status: str,
        diagnostics: list[PlatformDiagnosticOut],
        reference_skills: set[str] | None,
        query_terms: list[str] | None = None,
    ) -> JobCollectReportOut:
        today_str = self._now().date().isoformat()
        filtered_out: list[FilteredOutJobOut] = []
        pushed: list[JobPostingOut] = []
        dedup_updated = 0

        for raw in candidates:
            norm = normalize_candidate(raw, default_date=today_str)
            passed, reasons, score = evaluate_job_with_preset(
                norm, preset, reference_skills=reference_skills, query_terms=query_terms
            )
            if not passed:
                filtered_out.append(
                    FilteredOutJobOut(
                        title=norm.title,
                        company=norm.company,
                        city=norm.city,
                        source_platform=norm.source_platform,
                        source_url=norm.source_url,
                        reasons=reasons,
                    )
                )
                continue

            entity, was_updated = self._upsert_job_posting(
                norm,
                match_score=score,
                cache_status=cache_status,
                filter_preset_id=preset_id,
            )
            if was_updated:
                dedup_updated += 1
            pushed.append(self._job_to_dto(entity))

        self._db.commit()
        pushed.sort(key=lambda item: item.match_score, reverse=True)
        newly_inserted = max(0, len(pushed) - dedup_updated)
        return JobCollectReportOut(
            adapter=adapter_name,
            collected_total=len(candidates),
            passed_count=len(pushed),
            newly_inserted_count=newly_inserted,
            filtered_out_count=len(filtered_out),
            dedup_updated_count=dedup_updated,
            partial=partial,
            cache_status=cache_status,
            fetched_at=today_str,
            platform_diagnostics=diagnostics,
            filtered_out_samples=filtered_out[:30],
            pushed_jobs=pushed,
        )

    def _upsert_job_posting(
        self,
        norm: NormalizedJobData,
        match_score: int,
        cache_status: str,
        filter_preset_id: int | None,
    ) -> tuple[JobPosting, bool]:
        """幂等入库：按 (platform, external_id) -> 归一化 URL -> (title, company, city) 去重。"""
        existing: JobPosting | None = None
        if norm.external_id:
            existing = self._db.scalar(
                select(JobPosting).where(
                    JobPosting.source_platform == norm.source_platform,
                    JobPosting.external_id == norm.external_id,
                )
            )
        canonical_url = norm.source_url.split("#", 1)[0].rstrip("/") if norm.source_url else ""
        if existing is None and canonical_url:
            candidates_by_plat = self._db.scalars(
                select(JobPosting).where(
                    JobPosting.source_platform == norm.source_platform,
                    JobPosting.source_url != "",
                )
            ).all()
            for row in candidates_by_plat:
                if row.source_url.split("#", 1)[0].rstrip("/") == canonical_url:
                    existing = row
                    break
        if existing is None and (norm.company or norm.city):
            candidate = self._db.scalar(
                select(JobPosting).where(
                    JobPosting.source_platform == norm.source_platform,
                    JobPosting.title == norm.title,
                    JobPosting.company == norm.company,
                    JobPosting.city == norm.city,
                )
            )
            # 若双方均有不同原站链接，则视为两条独立岗位避免误合并
            if candidate is not None:
                cand_url = (
                    candidate.source_url.split("#", 1)[0].rstrip("/")
                    if candidate.source_url
                    else ""
                )
                if not (canonical_url and cand_url and canonical_url != cand_url):
                    existing = candidate
        if (
            existing is None
            and not norm.external_id
            and not canonical_url
            and not norm.company
            and not norm.city
        ):
            # 缺省公司/城市/链接时仅在标题与正文均一致时判为重复，防止不同同名岗误合并
            existing = self._db.scalar(
                select(JobPosting).where(
                    JobPosting.source_platform == norm.source_platform,
                    JobPosting.title == norm.title,
                    JobPosting.company == "",
                    JobPosting.city == "",
                    JobPosting.source_url == "",
                    JobPosting.jd_text == norm.jd_text,
                )
            )

        if existing is not None:
            existing.salary_text = norm.salary_text or existing.salary_text
            existing.salary_min_k = norm.salary_min_k
            existing.salary_max_k = norm.salary_max_k
            existing.work_year = norm.work_year or existing.work_year
            existing.work_year_min = norm.work_year_min
            existing.education = norm.education or existing.education
            existing.job_type = norm.job_type
            existing.job_category = norm.job_category
            existing.source_url = norm.source_url or existing.source_url
            if norm.jd_text:
                existing.jd_text = norm.jd_text
            # 刷新摘要不能丢弃已从完整 JD 补出的技能。
            skills = extract_skills(existing.jd_text, extra_skills=norm.extracted_skills)
            existing.extracted_skills_json = json.dumps(skills, ensure_ascii=False)
            existing.coverage = norm.coverage
            existing.cache_status = cache_status
            existing.fetched_at = norm.fetched_at
            existing.match_score = match_score
            if filter_preset_id is not None:
                existing.filter_preset_id = filter_preset_id
            self._db.flush()
            return existing, True

        entity = JobPosting(
            source_platform=norm.source_platform,
            external_id=norm.external_id,
            title=norm.title,
            company=norm.company,
            city=norm.city,
            salary_text=norm.salary_text,
            salary_min_k=norm.salary_min_k,
            salary_max_k=norm.salary_max_k,
            work_year=norm.work_year,
            work_year_min=norm.work_year_min,
            education=norm.education,
            job_type=norm.job_type,
            job_category=norm.job_category,
            source_url=norm.source_url,
            jd_text=norm.jd_text,
            extracted_skills_json=json.dumps(norm.extracted_skills, ensure_ascii=False),
            coverage=norm.coverage,
            cache_status=cache_status,
            fetched_at=norm.fetched_at,
            match_score=match_score,
            status="inbox",
            filter_preset_id=filter_preset_id,
        )
        self._db.add(entity)
        self._db.flush()
        return entity, False

    def _build_cache_key(self, req: JobCollectRequest) -> str:
        raw = json.dumps(
            {
                "adapter": req.adapter,
                "keyword": req.keyword.strip().lower(),
                "keywords": [k.lower() for k in req.keywords],
                "city": req.city.strip(),
                "salary": req.salary.strip(),
                "work_year": req.work_year.strip(),
                "education": req.education.strip(),
                "job_type": req.job_type.strip(),
                "max_pages": req.max_pages,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]

    def _upsert_cache(
        self,
        cache_key: str,
        source_platform: str,
        candidates: list[RawJobCandidate],
        now: datetime,
    ) -> None:
        is_empty = len(candidates) == 0
        ttl = EMPTY_CACHE_TTL if is_empty else NORMAL_CACHE_TTL
        payload_json = json.dumps(
            [c.model_dump() for c in candidates],
            ensure_ascii=False,
        )
        entry = self._db.scalar(
            select(JobFetchCache).where(JobFetchCache.cache_key == cache_key)
        )
        if entry is None:
            entry = JobFetchCache(
                cache_key=cache_key,
                source_platform=source_platform,
                payload_json=payload_json,
                is_empty=is_empty,
                fetched_at=now,
                expires_at=now + ttl,
                stale_until=now + STALE_FALLBACK_TTL,
            )
            self._db.add(entry)
        else:
            entry.payload_json = payload_json
            entry.is_empty = is_empty
            entry.fetched_at = now
            entry.expires_at = now + ttl
            entry.stale_until = now + STALE_FALLBACK_TTL
        self._db.flush()

    def _cooldown_remaining(self, platform: str, now: datetime) -> int:
        cooldown_sec = PLATFORM_COOLDOWN_SECONDS.get(platform, 0)
        if cooldown_sec <= 0:
            return 0
        latest = self._db.scalar(
            select(JobFetchCache)
            .where(JobFetchCache.source_platform == platform)
            .order_by(desc(JobFetchCache.fetched_at))
            .limit(1)
        )
        if latest is None:
            return 0
        elapsed = (now - _ensure_utc(latest.fetched_at)).total_seconds()
        remaining = int(cooldown_sec - elapsed)
        return max(0, remaining)

    def _get_active_cooldowns(self) -> dict[str, int]:
        now = self._now()
        return {
            platform: self._cooldown_remaining(platform, now)
            for platform in PLATFORM_COOLDOWN_SECONDS
        }

    @staticmethod
    def _deserialize_cached_candidates(payload_json: str) -> list[RawJobCandidate]:
        raw_list = json.loads(payload_json or "[]")
        return [RawJobCandidate.model_validate(item) for item in raw_list]

    @staticmethod
    def _bucket_salary(min_k: int | None, max_k: int | None) -> str:
        ref = max_k if max_k is not None else min_k
        if ref is None:
            return "薪资面议/未明示"
        if ref < 10:
            return "10K以下（含实习折算）"
        if ref < 20:
            return "10K-20K"
        if ref < 30:
            return "20K-30K"
        return "30K以上"

    @staticmethod
    def _preset_to_dto(entity: JobFilterPreset) -> JobFilterPresetOut:
        return JobFilterPresetOut(
            id=entity.id,
            name=entity.name,
            keywords=json.loads(entity.keywords_json),
            bonus_keywords=json.loads(entity.bonus_keywords_json),
            exclude_keywords=json.loads(entity.exclude_keywords_json),
            cities=json.loads(entity.cities_json),
            min_salary_k=entity.min_salary_k,
            max_work_years=entity.max_work_years,
            education_levels=json.loads(entity.education_levels_json),
            job_types=json.loads(entity.job_types_json),
            is_default=entity.is_default,
        )

    @staticmethod
    def _preset_to_create(entity: JobFilterPreset) -> JobFilterPresetCreate:
        return JobFilterPresetCreate(
            name=entity.name,
            keywords=json.loads(entity.keywords_json),
            bonus_keywords=json.loads(entity.bonus_keywords_json),
            exclude_keywords=json.loads(entity.exclude_keywords_json),
            cities=json.loads(entity.cities_json),
            min_salary_k=entity.min_salary_k,
            max_work_years=entity.max_work_years,
            education_levels=json.loads(entity.education_levels_json),
            job_types=json.loads(entity.job_types_json),
            is_default=entity.is_default,
        )

    @staticmethod
    def _job_to_dto(entity: JobPosting) -> JobPostingOut:
        return JobPostingOut(
            id=entity.id,
            source_platform=entity.source_platform,
            external_id=entity.external_id,
            title=entity.title,
            company=entity.company,
            city=entity.city,
            salary_text=entity.salary_text,
            salary_min_k=entity.salary_min_k,
            salary_max_k=entity.salary_max_k,
            work_year=entity.work_year,
            work_year_min=entity.work_year_min,
            education=entity.education,
            job_type=entity.job_type,
            job_category=entity.job_category,
            source_url=entity.source_url,
            jd_text=entity.jd_text,
            extracted_skills=json.loads(entity.extracted_skills_json),
            coverage=entity.coverage,
            cache_status=entity.cache_status,
            fetched_at=entity.fetched_at,
            match_score=entity.match_score,
            status=entity.status,  # type: ignore[arg-type]
            filter_preset_id=entity.filter_preset_id,
            linked_resume_id=entity.linked_resume_id,
            notes=entity.notes,
            updated_at=entity.updated_at.isoformat() if entity.updated_at else "",
        )
