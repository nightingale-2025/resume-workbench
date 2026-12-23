"""外观协调服务单元测试：BackupService（整库快照导出、原子恢复、边界校验与旧版兼容）。"""

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    ExperienceCreate,
    ProfileDTO,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeItemUpsert,
)
from app.services.backup_service import BackupBundle, BackupService
from app.services.experience_service import ExperienceService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


def test_backup_export_and_atomic_roundtrip(db_session: Session) -> None:
    """正常等价类：完整导出再恢复后，基础信息、母库、简历覆写与脱敏规则全部一致。"""
    ProfileService(db_session).update_profile(
        ProfileDTO(name="陈测试", phone="13900139000", email="chen@jnu.edu.cn")
    )
    exp = ExperienceService(db_session).create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="安全网关项目",
            start_date="2026-01",
            end_date="2026-06",
            content_md="- 母库正文",
        )
    )
    res_svc = ResumeService(db_session)
    res = res_svc.create_resume(ResumeCreate(title="安全岗", job_category="安全研发"))
    res_svc.replace_items_atomic(
        res.id,
        ResumeItemsSavePayload(
            items=[
                ResumeItemUpsert(
                    experience_id=exp.id,
                    sort_order=0,
                    override_title="定向覆写标题",
                )
            ]
        ),
    )
    RedactionRuleService(db_session).create_rule(
        CustomRedactionRuleDTO(name="高校", pattern="暨南大学", replacement="[某高校]")
    )

    backup_svc = BackupService(db_session)
    exported = backup_svc.export_bundle()
    assert exported["schema_version"] == "1.2"
    assert len(exported["experiences"]) == 1
    assert len(exported["resumes"]) == 1

    stats = backup_svc.import_bundle(BackupBundle.model_validate(exported))
    assert stats == {
        "experiences": 1,
        "resumes": 1,
        "redaction_rules": 1,
        "job_filter_presets": 0,
        "job_postings": 0,
        "gap_analyses": 0,
    }
    restored = res_svc.build_render_dto(res_svc.list_resumes()[0]["id"])
    item = restored.sections[ExperienceCategory.PROJECT][0]
    assert item.display_title == "定向覆写标题"
    assert item.display_content_md == "- 母库正文"

    # 验证旧版 v1.0 快照（不含岗位与缺口新字段）依然可以向后兼容无损恢复
    legacy_v1 = {
        "schema_version": "1.0",
        "profile": exported["profile"],
        "experiences": exported["experiences"],
        "resumes": exported["resumes"],
        "redaction_rules": exported["redaction_rules"],
    }
    legacy_stats = backup_svc.import_bundle(BackupBundle.model_validate(legacy_v1))
    assert legacy_stats["experiences"] == 1
    assert legacy_stats["resumes"] == 1


def test_backup_bundle_rejects_invalid_snapshots_and_version(db_session: Session) -> None:
    """无效等价类与边界：重复经历 ID、悬空外键、重复简历引用与未知 schema_version 均应拦截。"""
    base_exp = {
        "id": 1,
        "category": "project",
        "title": "项目A",
        "organization": "",
        "role": "",
        "start_date": "2026-01",
        "end_date": None,
        "is_current": True,
        "content_md": "",
        "tags": [],
    }
    # 1. 重复经历 ID
    with pytest.raises(ValidationError, match="重复的经历 ID"):
        BackupBundle.model_validate(
            {
                "profile": {"name": "A"},
                "experiences": [base_exp, base_exp],
                "resumes": [],
                "redaction_rules": [],
            }
        )

    # 2. 简历引用了缺失的经历 ID
    with pytest.raises(ValidationError, match="缺失的经历"):
        BackupBundle.model_validate(
            {
                "profile": {"name": "A"},
                "experiences": [base_exp],
                "resumes": [{"resume_title": "R1", "items": [{"experience_id": 999}]}],
                "redaction_rules": [],
            }
        )

    # 3. 同一份简历重复引用同一条经历
    with pytest.raises(ValidationError, match="重复引用"):
        BackupBundle.model_validate(
            {
                "profile": {"name": "A"},
                "experiences": [base_exp],
                "resumes": [
                    {
                        "resume_title": "R1",
                        "items": [{"experience_id": 1}, {"experience_id": 1}],
                    }
                ],
                "redaction_rules": [],
            }
        )

    # 4. 不支持的备份版本抛出领域校验异常
    bad_ver = BackupBundle.model_validate(
        {
            "schema_version": "2.9",
            "profile": {"name": "A"},
            "experiences": [],
            "resumes": [],
            "redaction_rules": [],
        }
    )
    with pytest.raises(ValidationDomainError, match="不支持的备份版本"):
        BackupService(db_session).import_bundle(bad_ver)
