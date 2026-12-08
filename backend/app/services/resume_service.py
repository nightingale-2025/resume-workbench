"""M3 核心模块：多岗位简历版本与局部覆写合并服务（ResumeVersion）。

职责：
1. 管理按岗位分类的多份简历版本与一键深拷贝克隆；
2. 通过单数据库事务原子保存拖拽编排结果（板块顺序、条目顺序、局部覆写）；
3. 合并经历母库与单版本局部覆写，输出标准化只读 ResumeRenderDTO 供下游渲染与脱敏。
"""

import json

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateItemError, EntityNotFoundError, ValidationDomainError
from app.models.entities import (
    DEFAULT_SECTION_ORDER_JSON,
    DEFAULT_THEME_CONFIG_JSON,
    Experience,
    Resume,
    ResumeItem,
    UserProfile,
)
from app.schemas.dto import (
    ExperienceCategory,
    LinkItem,
    MergedResumeItemOut,
    ProfileDTO,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeRenderDTO,
)


def resolve_merged_item(item: ResumeItem, exp: Experience) -> MergedResumeItemOut:
    """合并单条简历关联项与母库经历，实现“局部覆写优先、默认继承母库”。

    Args:
        item: 简历-经历关联记录（可能携带局部覆写标题或正文）。
        exp: 母库中的原始经历记录。

    Returns:
        合并后的标准只读简历条目 DTO。
    """
    override_title = (item.override_title or "").strip() or None
    override_content = item.override_content_md
    if not (override_content or "").strip():
        override_content = None

    return MergedResumeItemOut(
        item_id=item.id,
        experience_id=exp.id,
        category=ExperienceCategory(exp.category),
        sort_order=item.sort_order,
        display_title=override_title or exp.title,
        display_content_md=override_content or exp.content_md,
        override_title=override_title,
        override_content_md=override_content,
        organization=exp.organization,
        role=exp.role,
        start_date=exp.start_date,
        end_date=exp.end_date,
        is_current=exp.is_current,
        tags=json.loads(exp.tags_json or "[]"),
        is_overridden=override_title is not None or override_content is not None,
    )


class ResumeService:
    """多岗位简历版本领域服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    def ensure_default_profile(self, default_profile: ProfileDTO | None = None) -> UserProfile:
        """确保单用户工作台存在唯一默认基础信息记录。"""
        profile = self._db.scalars(select(UserProfile).limit(1)).first()
        if profile is not None:
            return profile

        init_data = default_profile or ProfileDTO(name="未命名用户")
        profile = UserProfile(
            name=init_data.name,
            phone=init_data.phone,
            email=init_data.email,
            location=init_data.location,
            links_json=json.dumps(
                [link.model_dump() for link in init_data.links], ensure_ascii=False
            ),
            summary=init_data.summary,
        )
        self._db.add(profile)
        self._db.commit()
        self._db.refresh(profile)
        return profile

    def create_resume(self, payload: ResumeCreate, profile_id: int | None = None) -> Resume:
        """创建新的岗位简历版本。"""
        owner_id = profile_id if profile_id is not None else self.ensure_default_profile().id
        resume = Resume(
            profile_id=owner_id,
            title=payload.title.strip(),
            job_category=payload.job_category.strip(),
            template_id=payload.template_id.strip(),
        )
        self._db.add(resume)
        self._db.commit()
        self._db.refresh(resume)
        return resume

    def list_resumes(self, job_category: str | None = None) -> list[dict]:
        """列出所有简历版本摘要（支持按岗位分类筛选）。"""
        stmt = select(Resume).order_by(Resume.updated_at.desc(), Resume.id.desc())
        if job_category and job_category.strip():
            stmt = stmt.where(Resume.job_category == job_category.strip())
        resumes = self._db.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "title": r.title,
                "job_category": r.job_category,
                "template_id": r.template_id,
                "item_count": len(r.items),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in resumes
        ]

    def update_resume_meta(
        self,
        resume_id: int,
        title: str | None = None,
        job_category: str | None = None,
        template_id: str | None = None,
        theme_config: dict | None = None,
    ) -> ResumeRenderDTO:
        """更新简历标题、岗位分类、所选模板或主题配置。"""
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise EntityNotFoundError(f"简历 ID={resume_id} 不存在")

        if title is not None:
            if not title.strip():
                raise ValidationDomainError("简历名称不能为空白字符")
            resume.title = title.strip()
        if job_category is not None:
            if not job_category.strip():
                raise ValidationDomainError("岗位分类不能为空白字符")
            resume.job_category = job_category.strip()
        if template_id is not None:
            if not template_id.strip():
                raise ValidationDomainError("模板标识不能为空白字符")
            resume.template_id = template_id.strip()
        if theme_config is not None:
            resume.theme_config_json = json.dumps(theme_config, ensure_ascii=False)

        self._db.commit()
        return self.build_render_dto(resume_id)

    def delete_resume(self, resume_id: int) -> None:
        """删除简历版本（仅清理关联项，不影响母库经历）。"""
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise EntityNotFoundError(f"简历 ID={resume_id} 不存在")

        self._db.delete(resume)
        self._db.commit()

    def replace_items_atomic(
        self, resume_id: int, payload: ResumeItemsSavePayload
    ) -> ResumeRenderDTO:
        """在单个数据库事务中原子保存拖拽后的板块顺序、经历列表及局部覆写。

        Raises:
            EntityNotFoundError: 当简历或任意引用的经历 ID 不存在时抛出。
            DuplicateItemError: 当提交列表中出现重复的 experience_id 时抛出。
        """
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise EntityNotFoundError(f"简历 ID={resume_id} 不存在")

        seen_exp_ids: set[int] = set()
        for entry in payload.items:
            if entry.experience_id in seen_exp_ids:
                raise DuplicateItemError(f"经历 ID={entry.experience_id} 在同一简历中重复出现")
            seen_exp_ids.add(entry.experience_id)

            if self._db.get(Experience, entry.experience_id) is None:
                raise EntityNotFoundError(f"引用的母库经历 ID={entry.experience_id} 不存在")

        try:
            if payload.section_order is not None:
                resume.section_order_json = json.dumps(
                    [cat.value for cat in payload.section_order], ensure_ascii=False
                )

            self._db.execute(delete(ResumeItem).where(ResumeItem.resume_id == resume_id))
            self._db.flush()

            for entry in payload.items:
                self._db.add(
                    ResumeItem(
                        resume_id=resume_id,
                        experience_id=entry.experience_id,
                        sort_order=entry.sort_order,
                        override_title=entry.override_title,
                        override_content_md=entry.override_content_md,
                    )
                )

            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        return self.build_render_dto(resume_id)

    def reset_item_override(self, resume_id: int, experience_id: int) -> ResumeRenderDTO:
        """清空指定简历条目的局部覆写字段，使其重新继承母库最新标题与正文（FR-12）。

        Raises:
            EntityNotFoundError: 当目标简历中不存在该经历关联项时抛出。
        """
        stmt = select(ResumeItem).where(
            ResumeItem.resume_id == resume_id,
            ResumeItem.experience_id == experience_id,
        )
        item = self._db.scalars(stmt).first()
        if item is None:
            raise EntityNotFoundError(
                f"简历 ID={resume_id} 中未找到经历 ID={experience_id} 的关联项"
            )

        item.override_title = None
        item.override_content_md = None
        self._db.commit()
        return self.build_render_dto(resume_id)

    def duplicate_resume(
        self,
        resume_id: int,
        new_title: str | None = None,
        job_category: str | None = None,
    ) -> Resume:
        """一键深拷贝克隆指定简历版本（含模板配置、板块顺序及全部局部覆写）。"""
        source = self._db.get(Resume, resume_id)
        if source is None:
            raise EntityNotFoundError(f"待克隆的简历 ID={resume_id} 不存在")

        cloned = Resume(
            profile_id=source.profile_id,
            title=new_title.strip() if new_title else f"{source.title}（副本）",
            job_category=job_category.strip() if job_category else source.job_category,
            template_id=source.template_id,
            section_order_json=source.section_order_json,
            theme_config_json=source.theme_config_json,
        )
        self._db.add(cloned)
        self._db.flush()

        for item in source.items:
            self._db.add(
                ResumeItem(
                    resume_id=cloned.id,
                    experience_id=item.experience_id,
                    sort_order=item.sort_order,
                    override_title=item.override_title,
                    override_content_md=item.override_content_md,
                )
            )

        self._db.commit()
        self._db.refresh(cloned)
        return cloned

    def build_render_dto(self, resume_id: int) -> ResumeRenderDTO:
        """聚合用户基础信息与合并后的有序经历，构造标准跨模块 ResumeRenderDTO。"""
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise EntityNotFoundError(f"简历 ID={resume_id} 不存在")

        profile_entity = self._db.get(UserProfile, resume.profile_id)
        if profile_entity is None:
            raise EntityNotFoundError(f"基础信息 ID={resume.profile_id} 不存在")

        raw_links = json.loads(profile_entity.links_json or "[]")
        profile_dto = ProfileDTO(
            name=profile_entity.name,
            phone=profile_entity.phone,
            email=profile_entity.email,
            location=profile_entity.location,
            links=[LinkItem(**item) for item in raw_links],
            summary=profile_entity.summary,
            avatar_data_url=profile_entity.avatar_data_url or "",
        )

        raw_order = json.loads(resume.section_order_json or DEFAULT_SECTION_ORDER_JSON)
        section_order = [ExperienceCategory(cat) for cat in raw_order]
        sections: dict[ExperienceCategory, list[MergedResumeItemOut]] = {
            cat: [] for cat in section_order
        }

        ordered_items = self._db.scalars(
            select(ResumeItem)
            .where(ResumeItem.resume_id == resume_id)
            .order_by(ResumeItem.sort_order.asc(), ResumeItem.id.asc())
        ).all()

        for item in ordered_items:
            exp = self._db.get(Experience, item.experience_id)
            if exp is None:
                continue
            merged = resolve_merged_item(item, exp)
            sections.setdefault(merged.category, []).append(merged)

        theme_config = json.loads(resume.theme_config_json or DEFAULT_THEME_CONFIG_JSON)

        return ResumeRenderDTO(
            resume_id=resume.id,
            resume_title=resume.title,
            job_category=resume.job_category,
            template_id=resume.template_id,
            theme_config=theme_config,
            profile=profile_dto,
            # 旧数据的板块顺序可能只列出部分分类。所有已关联经历都应能渲染和备份。
            section_order=list(sections),
            sections=sections,
        )
