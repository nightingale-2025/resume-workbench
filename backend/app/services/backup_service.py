"""顶层外观协调服务（Facade）：整库 JSON 备份导出与原子恢复导入（FR-20 / API-20）。"""

import json

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.models.entities import (
    DEFAULT_SECTION_ORDER_JSON,
    DEFAULT_TEMPLATE_ID,
    DEFAULT_THEME_CONFIG_JSON,
    Experience,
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
from app.services.experience_service import ExperienceService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


class BackupResumeItem(ResumeItemUpsert):
    """备份包内的简历-经历关联项快照。"""

    sort_order: int = Field(default=0, ge=0)


class BackupResume(BaseModel):
    """备份包内的单个简历版本快照。"""

    resume_title: str = Field(min_length=1, max_length=100)
    job_category: str = Field(default="通用", min_length=1, max_length=64)
    template_id: str = Field(default=DEFAULT_TEMPLATE_ID, min_length=1, max_length=32)
    theme_config: dict = Field(default_factory=dict)
    section_order: list[ExperienceCategory] = Field(default_factory=list)
    items: list[BackupResumeItem]


class BackupBundle(BaseModel):
    """整库 JSON 备份契约（支持 v1.0 导出快照直接导入恢复）。"""

    schema_version: str = Field(default="1.0")
    profile: ProfileDTO
    experiences: list[ExperienceOut]
    resumes: list[BackupResume]
    redaction_rules: list[CustomRedactionRuleDTO]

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

        return {
            "schema_version": "1.0",
            "profile": profile,
            "experiences": experiences,
            "resumes": resumes,
            "redaction_rules": rules,
        }

    def import_bundle(self, bundle: BackupBundle) -> dict[str, int]:
        """在单个数据库事务中校验并全量恢复备份包，失败整体回滚不破坏原数据。"""
        if bundle.schema_version != "1.0":
            raise ValidationDomainError(f"不支持的备份版本：{bundle.schema_version}")

        try:
            self._clear_all_tables()
            profile = self._insert_profile(bundle.profile)
            exp_id_map = self._insert_experiences(bundle.experiences)
            self._insert_resumes(profile.id, bundle.resumes, exp_id_map)
            self._insert_redaction_rules(profile.id, bundle.redaction_rules)
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        return {
            "experiences": len(bundle.experiences),
            "resumes": len(bundle.resumes),
            "redaction_rules": len(bundle.redaction_rules),
        }

    def _clear_all_tables(self) -> None:
        """按外键依赖逆序清空全部业务表。"""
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
    ) -> None:
        """写入多岗位简历版本及其关联条目与局部覆写。"""
        default_order = json.loads(DEFAULT_SECTION_ORDER_JSON)
        default_theme = json.loads(DEFAULT_THEME_CONFIG_JSON)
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
