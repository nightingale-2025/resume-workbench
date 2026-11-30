"""M1 & M6-S 核心模块单元测试：ProfileService 与 RedactionRuleService。"""

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError, ValidationDomainError
from app.schemas.dto import CustomRedactionRuleDTO, LinkItem, ProfileDTO
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService


def test_profile_update_and_contact_validation(db_session: Session) -> None:
    """正常与异常场景：基础信息保存成功；非法手机号、邮箱、URL 均被拦截。"""
    svc = ProfileService(db_session)
    initial = svc.get_profile()
    assert initial.name == ""

    saved = svc.update_profile(
        ProfileDTO(
            name="  陈明  ",
            phone="13800138000",
            email="chen@jnu.edu.cn",
            location="广州",
            links=[LinkItem(label="Blog", url="https://blog.example.com")],
        )
    )
    assert saved.name == "陈明"
    assert saved.email == "chen@jnu.edu.cn"

    with pytest.raises(ValidationDomainError, match="手机号"):
        svc.update_profile(ProfileDTO(phone="12345"))

    with pytest.raises(ValidationDomainError, match="电子邮箱"):
        svc.update_profile(ProfileDTO(email="invalid-email@"))

    with pytest.raises(ValidationError):
        LinkItem(label="Bad", url="ftp://not-http.com")


def test_redaction_rule_crud_and_community_pack_import(db_session: Session) -> None:
    """正常与异常场景：自定义词典 CRUD、启用过滤、社区规则包批量导入与不存在 ID 异常处理。"""
    svc = RedactionRuleService(db_session)
    r1 = svc.create_rule(
        CustomRedactionRuleDTO(
            name="学校", pattern="暨南大学", replacement="[某高校]", match_type="exact"
        )
    )
    pack = svc.import_rule_pack(
        [
            CustomRedactionRuleDTO(
                name="实验室", pattern="N515", replacement="[实验室]", enabled=True
            ),
            CustomRedactionRuleDTO(
                name="停用词", pattern="测试", replacement="[X]", enabled=False
            ),
        ]
    )
    assert pack.imported_count == 2
    assert len(svc.list_rules()) == 3
    assert len(svc.list_rules(enabled_only=True)) == 2

    updated = svc.update_rule(
        r1.id,
        CustomRedactionRuleDTO(
            name="学校-更新", pattern="暨南大学", replacement="[某双一流高校]", enabled=False
        ),
    )
    assert updated.enabled is False
    assert updated.replacement == "[某双一流高校]"

    svc.delete_rule(r1.id)
    assert len(svc.list_rules()) == 2

    with pytest.raises(EntityNotFoundError):
        svc.update_rule(9999, CustomRedactionRuleDTO(name="x", pattern="a", replacement="b"))
    with pytest.raises(EntityNotFoundError):
        svc.delete_rule(9999)
