"""M2 核心模块单元测试：ExperienceService（经历素材母库）。"""

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError
from app.schemas.dto import (
    ExperienceCategory,
    ExperienceCreate,
    ExperienceUpdate,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeItemUpsert,
)
from app.services.experience_service import ExperienceService
from app.services.resume_service import ResumeService


def test_create_and_get_experience_success(db_session: Session) -> None:
    """正常场景：录入经历并按 ID 查询返回完整字段。"""
    svc = ExperienceService(db_session)
    created = svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="  Resume Workbench  ",
            organization="暨南大学",
            role="全栈开发",
            start_date="2026-09",
            end_date="2026-12",
            content_md="- 实现前后端分离与本地脱敏",
            tags=["FastAPI", "Vue3"],
        )
    )
    fetched = svc.get_experience(created.id)
    assert fetched.title == "Resume Workbench"
    assert fetched.tags == ["FastAPI", "Vue3"]
    assert fetched.is_current is False


def test_list_experiences_filter_sort_and_search(db_session: Session) -> None:
    """正常场景：验证按种类筛选、按开始日期升/降序排列、大小写不敏感关键词与标签过滤。"""
    svc = ExperienceService(db_session)
    svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="早期 Python 脚本工具",
            start_date="2024-03",
            end_date="2024-06",
            tags=["Python"],
        )
    )
    svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="FastAPI 安全网关",
            start_date="2026-05",
            is_current=True,
            tags=["FastAPI", "Security"],
        )
    )
    svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.EDUCATION,
            title="网络空间安全本科",
            organization="暨南大学",
            start_date="2024-09",
            is_current=True,
            tags=["网安"],
        )
    )

    desc_projects = svc.list_experiences(category=ExperienceCategory.PROJECT, sort="date_desc")
    assert [p.start_date for p in desc_projects] == ["2026-05", "2024-03"]

    asc_projects = svc.list_experiences(category=ExperienceCategory.PROJECT, sort="date_asc")
    assert [p.start_date for p in asc_projects] == ["2024-03", "2026-05"]

    keyword_hits = svc.list_experiences(query="fastapi")
    assert len(keyword_hits) == 1
    assert keyword_hits[0].title == "FastAPI 安全网关"

    tag_hits = svc.list_experiences(tag="security")
    assert len(tag_hits) == 1


def test_update_and_delete_experience_with_cascade_cleanup(db_session: Session) -> None:
    """正常场景：编辑经历同步生效，删除被引用经历时统计引用数并级联清理关联项。"""
    exp_svc = ExperienceService(db_session)
    res_svc = ResumeService(db_session)

    exp = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.INTERNSHIP,
            title="安全研发实习生",
            start_date="2026-06",
            end_date="2026-08",
        )
    )
    updated = exp_svc.update_experience(
        exp.id,
        ExperienceUpdate(
            category=ExperienceCategory.INTERNSHIP,
            title="高级安全研发实习生",
            start_date="2026-06",
            is_current=True,
            tags=["Go", "Sec"],
        ),
    )
    assert updated.title == "高级安全研发实习生"
    assert updated.end_date is None

    resume = res_svc.create_resume(ResumeCreate(title="秋招-安全", job_category="安全研发"))
    res_svc.replace_items_atomic(
        resume.id,
        ResumeItemsSavePayload(items=[ResumeItemUpsert(experience_id=exp.id, sort_order=0)]),
    )
    assert exp_svc.count_resume_references(exp.id) == 1

    exp_svc.delete_experience(exp.id)
    with pytest.raises(EntityNotFoundError):
        exp_svc.get_experience(exp.id)
    dto = res_svc.build_render_dto(resume.id)
    assert dto.sections[ExperienceCategory.INTERNSHIP] == []


def test_experience_date_validation_errors() -> None:
    """异常边界：日期格式非法或结束日期早于开始日期时应抛出 ValidationError。"""
    with pytest.raises(ValidationError):
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="非法日期格式",
            start_date="2026/09",
        )

    with pytest.raises(ValidationError):
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="日期倒挂项目",
            start_date="2026-10",
            end_date="2026-08",
        )


def test_experience_rejects_whitespace_only_title() -> None:
    """异常边界（缺陷回归）：纯空格标题不应绕过 min_length=1 校验写入空标题。"""
    with pytest.raises(ValidationError):
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="   ",
            start_date="2026-09",
        )


def test_experience_not_found_errors(db_session: Session) -> None:
    """异常场景：查询、编辑、统计引用与删除不存在的经历均抛出 EntityNotFoundError。"""
    svc = ExperienceService(db_session)
    with pytest.raises(EntityNotFoundError):
        svc.get_experience(9999)
    with pytest.raises(EntityNotFoundError):
        svc.count_resume_references(9999)
    with pytest.raises(EntityNotFoundError):
        svc.delete_experience(9999)
    with pytest.raises(EntityNotFoundError):
        svc.update_experience(
            9999,
            ExperienceUpdate(
                category=ExperienceCategory.AWARD,
                title="不存在",
                start_date="2026-01",
            ),
        )
