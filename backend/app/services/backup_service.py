"""顶层外观协调服务（Facade）：整库 JSON 备份导出与原子恢复导入（FR-20 / API-20）。"""

import json

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.models.entities import (
    DEFAULT_SECTION_ORDER_JSON,
    DEFAULT_TEMPLATE_ID,
    DEFAULT_THEME_CONFIG_JSON,
    Experience,
    GapAnalysis,
    JobFetchCache,
    JobFilterPreset,
    JobPosting,
    RedactionRule,
    Resume,
    ResumeItem,
    UserProfile,
)
from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    ExperienceCreate,
    ExperienceOut,
    ProfileDTO,
    ResumeItemUpsert,
    ResumeRenderDTO,
)
from app.schemas.job_dto import JobFilterPresetCreate, JobStatus
from app.services.experience_service import ExperienceService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


class BackupResumeItem(ResumeItemUpsert):
    """备份包内的简历-经历关联项快照。"""

    sort_order: int = Field(default=0, ge=0)


class BackupResume(BaseModel):
    """备份包内的单个简历版本快照。"""

    id: int | None = None
    resume_title: str = Field(min_length=1, max_length=100)
    job_category: str = Field(default="通用", min_length=1, max_length=64)
    template_id: str = Field(default=DEFAULT_TEMPLATE_ID, min_length=1, max_length=32)
    theme_config: dict = Field(default_factory=dict)
    section_order: list[ExperienceCategory] = Field(default_factory=list)
    items: list[BackupResumeItem]


class BackupJobPreset(JobFilterPresetCreate):
    """备份包内的岗位筛选预设快照。"""

    id: int | None = None


class BackupJobPosting(BaseModel):
    """备份包内的工作台岗位快照。"""

    id: int | None = None
    source_platform: str = "manual"
    external_id: str = ""
    title: str = Field(min_length=1, max_length=120)
    company: str = ""
    city: str = ""
    salary_text: str = ""
    salary_min_k: int | None = None
    salary_max_k: int | None = None
    work_year: str = ""
    work_year_min: int | None = None
    education: str = ""
    job_type: str = "校招"
    job_category: str = "技术研发"
    source_url: str = ""
    jd_text: str = ""
    extracted_skills: list[str] = Field(default_factory=list)
    coverage: str = "manual_paste"
    cache_status: str = "manual"
    fetched_at: str = ""
    match_score: int = 0
    status: JobStatus = "inbox"
    filter_preset_id: int | None = None
    linked_resume_id: int | None = None
    notes: str = ""


class BackupGapAnalysis(BaseModel):
    """备份包内的非敏感差距分析报告快照（绝不含 API Key 或明文 PII）。"""

    job_id: int
    resume_id: int | None = None
    mode: str = "local_rules"
    llm_model: str = ""
    match_score: int = 0
    summary: str = ""
    matched_requirements: list[dict] = Field(default_factory=list)
    pool_missing_items: list[dict] = Field(default_factory=list)
    override_suggestions: list[dict] = Field(default_factory=list)
    true_gaps: list[dict] = Field(default_factory=list)
    action_plan: list[dict] = Field(default_factory=list)
    redacted_prompt_fallback: str = ""


class BackupBundle(BaseModel):
    """整库 JSON 备份契约（向后兼容 v1.0 快照并支持 v1.2 岗位与缺口快照）。"""

    schema_version: str = Field(default="1.2")
    profile: ProfileDTO
    experiences: list[ExperienceOut]
    resumes: list[BackupResume]
    redaction_rules: list[CustomRedactionRuleDTO]
    job_filter_presets: list[BackupJobPreset] = Field(default_factory=list)
    job_postings: list[BackupJobPosting] = Field(default_factory=list)
    gap_analyses: list[BackupGapAnalysis] = Field(default_factory=list)

    @field_validator("resumes", mode="before")
    @classmethod
    def read_legacy_sections(cls, value: object, info: ValidationInfo) -> object:
        """早期 v1.0 导出的是按板块分组的展示值，借助同一份母库还原差异。"""
        if not isinstance(value, list):
            return value
        pool = {exp.id: exp for exp in info.data.get("experiences", [])}
        resumes = []
        for raw in value:
            if not isinstance(raw, dict) or "items" in raw or "sections" not in raw:
                resumes.append(raw)
                continue
            legacy = ResumeRenderDTO.model_validate(raw)
            items = []
            for section in legacy.sections.values():
                for item in section:
                    exp = pool.get(item.experience_id)
                    if exp is None:
                        raise ValueError("旧版简历引用了备份中缺失的经历")
                    title_changed = item.is_overridden and item.display_title != exp.title
                    body_changed = item.is_overridden and item.display_content_md != exp.content_md
                    items.append(
                        BackupResumeItem(
                            experience_id=exp.id,
                            sort_order=item.sort_order,
                            override_title=item.display_title if title_changed else None,
                            override_content_md=item.display_content_md if body_changed else None,
                        )
                    )
            resumes.append({**raw, "items": items})
        return resumes

    @model_validator(mode="after")
    def validate_snapshot(self) -> "BackupBundle":
        """在写入数据库前校验整份快照，包括关联项的唯一性和外键。"""
        experience_ids = {exp.id for exp in self.experiences}
        if len(experience_ids) != len(self.experiences):
            raise ValueError("备份中存在重复的经历 ID")
        for exp in self.experiences:
            ExperienceCreate.model_validate(exp.model_dump())
        for resume in self.resumes:
            references = [item.experience_id for item in resume.items]
            if len(set(references)) != len(references):
                raise ValueError("同一份简历重复引用了同一条经历")
            if not experience_ids.issuperset(references):
                raise ValueError("简历引用了备份中缺失的经历")
        return self


class BackupService:
    """整库备份导出与事务恢复服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    def export_bundle(self) -> dict:
        """导出包含基础信息、经历母库、简历版本明细与脱敏规则的完整 JSON 快照。"""
        profile = ProfileService(self._db).get_profile().model_dump()
        experiences = [item.model_dump() for item in ExperienceService(self._db).list_experiences()]
        resume_svc = ResumeService(self._db)
        resumes: list[dict] = []

        for summary in resume_svc.list_resumes():
            detail = resume_svc.build_render_dto(summary["id"])
            raw_items = [
                {
                    "experience_id": item.experience_id,
                    "sort_order": item.sort_order,
                    "override_title": item.override_title,
                    "override_content_md": item.override_content_md,
                }
                for cat in detail.section_order
                for item in detail.sections.get(cat, [])
            ]
            resumes.append(
                {
                    "id": detail.resume_id,
                    "resume_title": detail.resume_title,
                    "job_category": detail.job_category,
                    "template_id": detail.template_id,
                    "theme_config": detail.theme_config,
                    "section_order": [c.value for c in detail.section_order],
                    "items": raw_items,
                }
            )

        rules = [
            {
                "name": r.name,
                "pattern": r.pattern,
                "replacement": r.replacement,
                "match_type": r.match_type,
                "enabled": r.enabled,
            }
            for r in RedactionRuleService(self._db).list_rules()
        ]

        presets = [
            {
                "id": p.id,
                "name": p.name,
                "keywords": json.loads(p.keywords_json),
                "bonus_keywords": json.loads(p.bonus_keywords_json),
                "exclude_keywords": json.loads(p.exclude_keywords_json),
                "cities": json.loads(p.cities_json),
                "min_salary_k": p.min_salary_k,
                "max_work_years": p.max_work_years,
                "education_levels": json.loads(p.education_levels_json),
                "job_types": json.loads(p.job_types_json),
                "is_default": p.is_default,
            }
            for p in self._db.scalars(select(JobFilterPreset).order_by(JobFilterPreset.id)).all()
        ]

        jobs = [
            {
                "id": j.id,
                "source_platform": j.source_platform,
                "external_id": j.external_id,
                "title": j.title,
                "company": j.company,
                "city": j.city,
                "salary_text": j.salary_text,
                "salary_min_k": j.salary_min_k,
                "salary_max_k": j.salary_max_k,
                "work_year": j.work_year,
                "work_year_min": j.work_year_min,
                "education": j.education,
                "job_type": j.job_type,
                "job_category": j.job_category,
                "source_url": j.source_url,
                "jd_text": j.jd_text,
                "extracted_skills": json.loads(j.extracted_skills_json),
                "coverage": j.coverage,
                "cache_status": j.cache_status,
                "fetched_at": j.fetched_at,
                "match_score": j.match_score,
                "status": j.status,
                "filter_preset_id": j.filter_preset_id,
                "linked_resume_id": j.linked_resume_id,
                "notes": j.notes,
            }
            for j in self._db.scalars(select(JobPosting).order_by(JobPosting.id)).all()
        ]

        gap_reports = [
            {
                "job_id": g.job_id,
                "resume_id": g.resume_id,
                "mode": g.mode,
                "llm_model": g.llm_model,
                "match_score": g.match_score,
                "summary": g.summary,
                "matched_requirements": json.loads(g.matched_requirements_json),
                "pool_missing_items": json.loads(g.pool_missing_items_json),
                "override_suggestions": json.loads(g.override_suggestions_json),
                "true_gaps": json.loads(g.true_gaps_json),
                "action_plan": json.loads(g.action_plan_json),
                "redacted_prompt_fallback": g.redacted_prompt_fallback,
            }
            for g in self._db.scalars(select(GapAnalysis).order_by(GapAnalysis.id)).all()
        ]

        return {
            "schema_version": "1.2",
            "profile": profile,
            "experiences": experiences,
            "resumes": resumes,
            "redaction_rules": rules,
            "job_filter_presets": presets,
            "job_postings": jobs,
            "gap_analyses": gap_reports,
        }

    def import_bundle(self, bundle: BackupBundle) -> dict[str, int]:
        """在单个数据库事务中校验并全量恢复备份包，失败整体回滚不破坏原数据。"""
        if bundle.schema_version not in {"1.0", "1.2"}:
            raise ValidationDomainError(f"不支持的备份版本：{bundle.schema_version}")

        try:
            self._clear_all_tables()
            profile = self._insert_profile(bundle.profile)
            exp_id_map = self._insert_experiences(bundle.experiences)
            resume_id_map = self._insert_resumes(profile.id, bundle.resumes, exp_id_map)
            self._insert_redaction_rules(profile.id, bundle.redaction_rules)
            preset_id_map = self._insert_job_presets(bundle.job_filter_presets)
            job_id_map = self._insert_job_postings(
                bundle.job_postings, preset_id_map, resume_id_map
            )
            self._insert_gap_analyses(bundle.gap_analyses, job_id_map, resume_id_map)
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        return {
            "experiences": len(bundle.experiences),
            "resumes": len(bundle.resumes),
            "redaction_rules": len(bundle.redaction_rules),
            "job_filter_presets": len(bundle.job_filter_presets),
            "job_postings": len(bundle.job_postings),
            "gap_analyses": len(bundle.gap_analyses),
        }

    def _clear_all_tables(self) -> None:
        """按外键依赖逆序清空全部业务表。"""
        self._db.execute(delete(GapAnalysis))
        self._db.execute(delete(JobPosting))
        self._db.execute(delete(JobFilterPreset))
        self._db.execute(delete(JobFetchCache))
        self._db.execute(delete(ResumeItem))
        self._db.execute(delete(Resume))
        self._db.execute(delete(RedactionRule))
        self._db.execute(delete(Experience))
        self._db.execute(delete(UserProfile))
        self._db.flush()

    def _insert_profile(self, profile_dto: ProfileDTO) -> UserProfile:
        """写入用户基础信息并返回持久化实体。"""
        profile = UserProfile(
            name=profile_dto.name.strip(),
            phone=profile_dto.phone.strip(),
            email=profile_dto.email.strip(),
            location=profile_dto.location.strip(),
            links_json=json.dumps(
                [link.model_dump() for link in profile_dto.links], ensure_ascii=False
            ),
            summary=profile_dto.summary,
            avatar_data_url=profile_dto.avatar_data_url,
        )
        self._db.add(profile)
        self._db.flush()
        return profile

    def _insert_experiences(self, experiences: list[ExperienceOut]) -> dict[int, int]:
        """写入经历素材母库并返回旧 ID 到新主键 ID 的映射表。"""
        exp_id_map: dict[int, int] = {}
        for exp in experiences:
            entity = Experience(
                category=exp.category.value,
                title=exp.title.strip(),
                organization=exp.organization.strip(),
                role=exp.role.strip(),
                start_date=exp.start_date,
                end_date=exp.end_date,
                is_current=exp.is_current,
                content_md=exp.content_md,
                tags_json=json.dumps(exp.tags, ensure_ascii=False),
            )
            self._db.add(entity)
            self._db.flush()
            exp_id_map[exp.id] = entity.id
        return exp_id_map

    def _insert_resumes(
        self,
        profile_id: int,
        resumes: list[BackupResume],
        exp_id_map: dict[int, int],
    ) -> dict[int, int]:
        """写入多岗位简历版本及其关联条目与局部覆写，返回旧 ID 到新 ID 映射。"""
        default_order = json.loads(DEFAULT_SECTION_ORDER_JSON)
        default_theme = json.loads(DEFAULT_THEME_CONFIG_JSON)
        resume_id_map: dict[int, int] = {}
        for res in resumes:
            r_entity = Resume(
                profile_id=profile_id,
                title=res.resume_title.strip(),
                job_category=res.job_category.strip(),
                template_id=res.template_id.strip(),
                section_order_json=json.dumps(
                    [c.value for c in res.section_order] or default_order,
                    ensure_ascii=False,
                ),
                theme_config_json=json.dumps(
                    res.theme_config or default_theme,
                    ensure_ascii=False,
                ),
            )
            self._db.add(r_entity)
            self._db.flush()
            if res.id is not None:
                resume_id_map[res.id] = r_entity.id

            for item in res.items:
                self._db.add(
                    ResumeItem(
                        resume_id=r_entity.id,
                        experience_id=exp_id_map[item.experience_id],
                        sort_order=item.sort_order,
                        override_title=item.override_title,
                        override_content_md=item.override_content_md,
                    )
                )
        return resume_id_map

    def _insert_redaction_rules(
        self, profile_id: int, rules: list[CustomRedactionRuleDTO]
    ) -> None:
        """写入自定义脱敏规则词典。"""
        for rule in rules:
            self._db.add(
                RedactionRule(
                    profile_id=profile_id,
                    name=rule.name.strip(),
                    pattern=rule.pattern,
                    replacement=rule.replacement,
                    match_type=rule.match_type,
                    enabled=rule.enabled,
                )
            )

    def _insert_job_presets(self, presets: list[BackupJobPreset]) -> dict[int, int]:
        """写入岗位筛选预设并返回旧 ID 映射表。"""
        preset_id_map: dict[int, int] = {}
        for preset in presets:
            entity = JobFilterPreset(
                name=preset.name.strip(),
                keywords_json=json.dumps(preset.keywords, ensure_ascii=False),
                bonus_keywords_json=json.dumps(preset.bonus_keywords, ensure_ascii=False),
                exclude_keywords_json=json.dumps(preset.exclude_keywords, ensure_ascii=False),
                cities_json=json.dumps(preset.cities, ensure_ascii=False),
                min_salary_k=preset.min_salary_k,
                max_work_years=preset.max_work_years,
                education_levels_json=json.dumps(preset.education_levels, ensure_ascii=False),
                job_types_json=json.dumps(preset.job_types, ensure_ascii=False),
                is_default=preset.is_default,
            )
            self._db.add(entity)
            self._db.flush()
            if preset.id is not None:
                preset_id_map[preset.id] = entity.id
        return preset_id_map

    def _insert_job_postings(
        self,
        jobs: list[BackupJobPosting],
        preset_id_map: dict[int, int],
        resume_id_map: dict[int, int],
    ) -> dict[int, int]:
        """写入岗位池快照并返回旧岗位 ID 到新 ID 映射。"""
        job_id_map: dict[int, int] = {}
        for job in jobs:
            entity = JobPosting(
                source_platform=job.source_platform,
                external_id=job.external_id,
                title=job.title.strip(),
                company=job.company.strip(),
                city=job.city.strip(),
                salary_text=job.salary_text.strip(),
                salary_min_k=job.salary_min_k,
                salary_max_k=job.salary_max_k,
                work_year=job.work_year.strip(),
                work_year_min=job.work_year_min,
                education=job.education.strip(),
                job_type=job.job_type.strip() or "校招",
                job_category=job.job_category.strip() or "技术研发",
                source_url=job.source_url.strip(),
                jd_text=job.jd_text,
                extracted_skills_json=json.dumps(job.extracted_skills, ensure_ascii=False),
                coverage=job.coverage,
                cache_status=job.cache_status,
                fetched_at=job.fetched_at,
                match_score=job.match_score,
                status=job.status,
                filter_preset_id=(
                    preset_id_map.get(job.filter_preset_id)
                    if job.filter_preset_id is not None
                    else None
                ),
                linked_resume_id=(
                    resume_id_map.get(job.linked_resume_id)
                    if job.linked_resume_id is not None
                    else None
                ),
                notes=job.notes,
            )
            self._db.add(entity)
            self._db.flush()
            if job.id is not None:
                job_id_map[job.id] = entity.id
        return job_id_map

    def _insert_gap_analyses(
        self,
        reports: list[BackupGapAnalysis],
        job_id_map: dict[int, int],
        resume_id_map: dict[int, int],
    ) -> None:
        """写入历史差距分析报告（跳过已不存在对应岗位的孤儿项）。"""
        for report in reports:
            mapped_job_id = job_id_map.get(report.job_id)
            if mapped_job_id is None:
                continue
            self._db.add(
                GapAnalysis(
                    job_id=mapped_job_id,
                    resume_id=(
                        resume_id_map.get(report.resume_id)
                        if report.resume_id is not None
                        else None
                    ),
                    mode=(
                        report.mode
                        if report.mode in {"local_rules", "llm_enhanced"}
                        else "local_rules"
                    ),
                    llm_model=report.llm_model,
                    match_score=report.match_score,
                    summary=report.summary,
                    matched_requirements_json=json.dumps(
                        report.matched_requirements, ensure_ascii=False
                    ),
                    pool_missing_items_json=json.dumps(
                        report.pool_missing_items, ensure_ascii=False
                    ),
                    override_suggestions_json=json.dumps(
                        report.override_suggestions, ensure_ascii=False
                    ),
                    true_gaps_json=json.dumps(report.true_gaps, ensure_ascii=False),
                    action_plan_json=json.dumps(report.action_plan, ensure_ascii=False),
                    redacted_prompt_fallback=report.redacted_prompt_fallback,
                )
            )
