"""M3 核心模块单元测试：ResumeService（多岗位版本、原子编排、克隆与 TDD 局部覆写重置）。"""

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateItemError, EntityNotFoundError
from app.schemas.dto import (
    ExperienceCategory,
    ExperienceCreate,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeItemUpsert,
)
from app.services.experience_service import ExperienceService
from app.services.resume_service import ResumeService


def test_resume_crud_duplicate_and_override_isolation(db_session: Session) -> None:
    """正常场景：克隆多岗位简历、局部覆写互不污染，删除简历不删母库经历。"""
    exp_svc = ExperienceService(db_session)
    res_svc = ResumeService(db_session)

    exp = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="原始母库标题",
            start_date="2026-01",
            content_md="- 母库原始描述",
        )
    )
    r1 = res_svc.create_resume(ResumeCreate(title="后端简历", job_category="后端开发"))
    dto1 = res_svc.replace_items_atomic(
        r1.id,
        ResumeItemsSavePayload(
            section_order=[ExperienceCategory.PROJECT, ExperienceCategory.EDUCATION],
            items=[
                ResumeItemUpsert(
                    experience_id=exp.id,
                    sort_order=0,
                    override_title="后端特化标题",
                    override_content_md="- 强调并发与数据库索引",
                )
            ],
        ),
    )
    assert dto1.sections[ExperienceCategory.PROJECT][0].display_title == "后端特化标题"
    assert dto1.sections[ExperienceCategory.PROJECT][0].is_overridden is True

    # 一键克隆后修改新版本元数据不影响原版本
    r2 = res_svc.duplicate_resume(r1.id, new_title="安全简历", job_category="安全研发")
    res_svc.update_resume_meta(r2.id, template_id="sidebar", theme_config={"primaryColor": "#000"})
    summaries = res_svc.list_resumes(job_category="安全研发")
    assert len(summaries) == 1
    assert summaries[0]["template_id"] == "sidebar"
    assert summaries[0]["item_count"] == 1

    # 删除简历 r1 不影响母库经历
    res_svc.delete_resume(r1.id)
    assert exp_svc.get_experience(exp.id).title == "原始母库标题"


def test_replace_items_atomic_rejects_duplicates_and_missing_experience(
    db_session: Session,
) -> None:
    """异常场景：同一简历重复关联同一经历抛出 DuplicateItemError，引用不存在经历抛出 404 领域异常。"""
    exp_svc = ExperienceService(db_session)
    res_svc = ResumeService(db_session)
    exp = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.AWARD,
            title="全国网安竞赛一等奖",
            start_date="2025-11",
        )
    )
    resume = res_svc.create_resume(ResumeCreate(title="保研简历", job_category="保研"))

    with pytest.raises(DuplicateItemError):
        res_svc.replace_items_atomic(
            resume.id,
            ResumeItemsSavePayload(
                items=[
                    ResumeItemUpsert(experience_id=exp.id, sort_order=0),
                    ResumeItemUpsert(experience_id=exp.id, sort_order=1),
                ]
            ),
        )

    with pytest.raises(EntityNotFoundError):
        res_svc.replace_items_atomic(
            resume.id,
            ResumeItemsSavePayload(items=[ResumeItemUpsert(experience_id=8888, sort_order=0)]),
        )


def test_tdd_reset_item_override_restores_master_experience(db_session: Session) -> None:
    """TDD 用例（FR-12）：调用 reset_item_override 后应清空覆写字段并恢复继承母库最新内容。"""
    exp_svc = ExperienceService(db_session)
    res_svc = ResumeService(db_session)
    exp = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="母库标准标题",
            start_date="2026-02",
            content_md="- 母库标准正文",
        )
    )
    resume = res_svc.create_resume(ResumeCreate(title="全栈简历", job_category="全栈"))
    res_svc.replace_items_atomic(
        resume.id,
        ResumeItemsSavePayload(
            items=[
                ResumeItemUpsert(
                    experience_id=exp.id,
                    sort_order=0,
                    override_title="临时覆写标题",
                    override_content_md="- 临时覆写正文",
                )
            ]
        ),
    )

    restored_dto = res_svc.reset_item_override(resume.id, exp.id)
    item = restored_dto.sections[ExperienceCategory.PROJECT][0]
    assert item.display_title == "母库标准标题"
    assert item.display_content_md == "- 母库标准正文"
    assert item.is_overridden is False

    with pytest.raises(EntityNotFoundError):
        res_svc.reset_item_override(resume.id, 99999)


def test_resume_rejects_whitespace_only_title_and_missing_ids(db_session: Session) -> None:
    """异常边界：拒绝空白简历名称，操作不存在简历 ID 抛出 EntityNotFoundError。"""
    with pytest.raises(ValidationError):
        ResumeCreate(title="   ", job_category="后端开发")

    res_svc = ResumeService(db_session)
    with pytest.raises(EntityNotFoundError):
        res_svc.build_render_dto(4040)
    with pytest.raises(EntityNotFoundError):
        res_svc.duplicate_resume(4040)
    with pytest.raises(EntityNotFoundError):
        res_svc.update_resume_meta(4040, title="x")
    with pytest.raises(EntityNotFoundError):
        res_svc.delete_resume(4040)
