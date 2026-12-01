"""S1 扩展服务：整库 JSON 备份导出与原子恢复导入（FR-20 / API-20）。"""

import json

from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.models.entities import Experience, RedactionRule, Resume, ResumeItem, UserProfile
from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    ExperienceCreate,
    ExperienceOut,
    ProfileDTO,
)
from app.services.experience_service import ExperienceService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


class BackupResumeItem(BaseModel):
    """备份包内的简历-经历关联项快照。"""

    experience_id: int
    sort_order: int = 0
    override_title: str | None = None
    override_content_md: str | None = None


class BackupResume(BaseModel):
    """备份包内的单个简历版本快照。"""

    resume_title: str = Field(min_length=1, max_length=100)
    job_category: str = Field(default="通用", min_length=1, max_length=64)
    template_id: str = Field(default="capsule", min_length=1, max_length=32)
    theme_config: dict = Field(default_factory=dict)
    section_order: list[ExperienceCategory] = Field(default_factory=list)
    items: list[BackupResumeItem] = Field(default_factory=list)


class BackupBundle(BaseModel):
    """整库 JSON 备份契约（支持 v1.0 导出快照直接导入恢复）。"""

    schema_version: str = Field(default="1.0")
    profile: ProfileDTO
    experiences: list[ExperienceOut] = Field(default_factory=list)
    resumes: list[BackupResume] = Field(default_factory=list)
    redaction_rules: list[CustomRedactionRuleDTO] = Field(default_factory=list)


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
                    "override_title": item.display_title if item.is_overridden else None,
                    "override_content_md": (
                        item.display_content_md if item.is_overridden else None
                    ),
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

        # 预先验证每条经历的日期与标题合法性（复用 ExperienceCreate 校验规则）
        for exp in bundle.experiences:
            ExperienceCreate(
                category=exp.category,
                title=exp.title,
                organization=exp.organization,
                role=exp.role,
                start_date=exp.start_date,
                end_date=exp.end_date,
                is_current=exp.is_current,
                content_md=exp.content_md,
                tags=exp.tags,
            )

        try:
            self._db.execute(delete(ResumeItem))
            self._db.execute(delete(Resume))
            self._db.execute(delete(RedactionRule))
            self._db.execute(delete(Experience))
            self._db.execute(delete(UserProfile))
            self._db.flush()

            profile = UserProfile(
                name=bundle.profile.name.strip(),
                phone=bundle.profile.phone.strip(),
                email=bundle.profile.email.strip(),
                location=bundle.profile.location.strip(),
                links_json=json.dumps(
                    [link.model_dump() for link in bundle.profile.links], ensure_ascii=False
                ),
                summary=bundle.profile.summary,
                avatar_data_url=bundle.profile.avatar_data_url,
            )
            self._db.add(profile)
            self._db.flush()

            exp_id_map: dict[int, int] = {}
            for exp in bundle.experiences:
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

            for res in bundle.resumes:
                r_entity = Resume(
                    profile_id=profile.id,
                    title=res.resume_title.strip(),
                    job_category=res.job_category.strip(),
                    template_id=res.template_id.strip(),
                    section_order_json=json.dumps(
                        [c.value for c in res.section_order]
                        or ["education", "internship", "project", "research", "award", "skill"],
                        ensure_ascii=False,
                    ),
                    theme_config_json=json.dumps(
                        res.theme_config
                        or {
                            "primaryColor": "#546e8f",
                            "fontSizeScale": "normal",
                            "pageMarginMm": 14,
                            "showPhoto": True,
                        },
                        ensure_ascii=False,
                    ),
                )
                self._db.add(r_entity)
                self._db.flush()

                seen_new_ids: set[int] = set()
                for item in res.items:
                    new_exp_id = exp_id_map.get(item.experience_id)
                    if new_exp_id is None or new_exp_id in seen_new_ids:
                        continue
                    seen_new_ids.add(new_exp_id)
                    self._db.add(
                        ResumeItem(
                            resume_id=r_entity.id,
                            experience_id=new_exp_id,
                            sort_order=item.sort_order,
                            override_title=item.override_title,
                            override_content_md=item.override_content_md,
                        )
                    )

            for rule in bundle.redaction_rules:
                self._db.add(
                    RedactionRule(
                        profile_id=profile.id,
                        name=rule.name.strip(),
                        pattern=rule.pattern,
                        replacement=rule.replacement,
                        match_type=rule.match_type,
                        enabled=rule.enabled,
                    )
                )

            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        return {
            "experiences": len(bundle.experiences),
            "resumes": len(bundle.resumes),
            "redaction_rules": len(bundle.redaction_rules),
        }
