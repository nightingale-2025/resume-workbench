"""M2 核心模块：经历素材母库服务（ExperiencePool）。

职责：
1. 管理用户全部经历的单一事实源（SSOT）CRUD；
2. 提供按种类过滤、关键词/标签检索及按开始日期稳定排序能力；
3. 删除前统计被简历引用的数量，删除时依靠数据库级联外键清理关联项（零循环依赖）。
"""

import json
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError
from app.models.entities import Experience, ResumeItem
from app.schemas.dto import (
    ExperienceCategory,
    ExperienceCreate,
    ExperienceOut,
    ExperienceUpdate,
)


def _to_experience_out(entity: Experience) -> ExperienceOut:
    """将 ORM 实体转换为对外输出 DTO。"""
    return ExperienceOut(
        id=entity.id,
        category=ExperienceCategory(entity.category),
        title=entity.title,
        organization=entity.organization,
        role=entity.role,
        start_date=entity.start_date,
        end_date=entity.end_date,
        is_current=entity.is_current,
        content_md=entity.content_md,
        tags=json.loads(entity.tags_json or "[]"),
    )


class ExperienceService:
    """经历素材母库领域服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_experience(self, payload: ExperienceCreate) -> ExperienceOut:
        """向经历母库新增一条结构化经历。

        Args:
            payload: 经 Pydantic 校验后的经历入参。

        Returns:
            持久化后的经历出参 DTO。
        """
        entity = Experience(
            category=payload.category.value,
            title=payload.title.strip(),
            organization=payload.organization.strip(),
            role=payload.role.strip(),
            start_date=payload.start_date,
            end_date=payload.end_date,
            is_current=payload.is_current,
            content_md=payload.content_md,
            tags_json=json.dumps(payload.tags, ensure_ascii=False),
        )
        self._db.add(entity)
        self._db.commit()
        self._db.refresh(entity)
        return _to_experience_out(entity)

    def get_experience(self, experience_id: int) -> ExperienceOut:
        """按主键查询单条经历，不存在时抛出 EntityNotFoundError。"""
        entity = self._db.get(Experience, experience_id)
        if entity is None:
            raise EntityNotFoundError(f"经历 ID={experience_id} 不存在")
        return _to_experience_out(entity)

    def list_experiences(
        self,
        category: ExperienceCategory | None = None,
        sort: Literal["date_desc", "date_asc"] = "date_desc",
        query: str | None = None,
        tag: str | None = None,
    ) -> list[ExperienceOut]:
        """按种类、关键词、标签筛选并按开始日期排序查询经历列表。

        Args:
            category: 可选经历分类枚举。
            sort: 排序方式，支持 date_desc（最新优先）与 date_asc。
            query: 可选搜索关键词（大小写不敏感匹配标题/组织/正文/标签）。
            tag: 可选精确标签过滤（大小写不敏感）。

        Returns:
            满足全部过滤条件且排序稳定的经历列表。
        """
        stmt = select(Experience)
        if category is not None:
            stmt = stmt.where(Experience.category == category.value)

        if sort == "date_asc":
            stmt = stmt.order_by(Experience.start_date.asc(), Experience.id.asc())
        else:
            stmt = stmt.order_by(Experience.start_date.desc(), Experience.id.desc())

        rows = self._db.scalars(stmt).all()
        results = [_to_experience_out(row) for row in rows]

        if query and query.strip():
            needle = query.strip().lower()
            results = [
                item
                for item in results
                if needle in item.title.lower()
                or needle in item.organization.lower()
                or needle in item.role.lower()
                or needle in item.content_md.lower()
                or any(needle in t.lower() for t in item.tags)
            ]

        if tag and tag.strip():
            target_tag = tag.strip().lower()
            results = [
                item for item in results if any(t.lower() == target_tag for t in item.tags)
            ]

        return results

    def update_experience(self, experience_id: int, payload: ExperienceUpdate) -> ExperienceOut:
        """更新母库中指定经历的字段。"""
        entity = self._db.get(Experience, experience_id)
        if entity is None:
            raise EntityNotFoundError(f"经历 ID={experience_id} 不存在")

        entity.category = payload.category.value
        entity.title = payload.title.strip()
        entity.organization = payload.organization.strip()
        entity.role = payload.role.strip()
        entity.start_date = payload.start_date
        entity.end_date = payload.end_date
        entity.is_current = payload.is_current
        entity.content_md = payload.content_md
        entity.tags_json = json.dumps(payload.tags, ensure_ascii=False)

        self._db.commit()
        self._db.refresh(entity)
        return _to_experience_out(entity)

    def count_resume_references(self, experience_id: int) -> int:
        """统计指定经历当前被多少份简历引用，供前端删除前弹窗提示。"""
        if self._db.get(Experience, experience_id) is None:
            raise EntityNotFoundError(f"经历 ID={experience_id} 不存在")

        stmt = select(func.count(ResumeItem.id)).where(ResumeItem.experience_id == experience_id)
        return int(self._db.scalar(stmt) or 0)

    def delete_experience(self, experience_id: int) -> None:
        """删除母库经历，数据库外键 ON DELETE CASCADE 自动级联清理 resume_items。"""
        entity = self._db.get(Experience, experience_id)
        if entity is None:
            raise EntityNotFoundError(f"经历 ID={experience_id} 不存在")

        self._db.delete(entity)
        self._db.commit()
