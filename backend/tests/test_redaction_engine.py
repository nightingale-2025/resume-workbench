"""M6 核心模块单元测试：LocalRedactionPipeline（脱敏策略链、缺陷回归与 TDD 残留审计）。"""

import pytest
from pydantic import ValidationError

from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    LinkItem,
    MergedResumeItemOut,
    ProfileDTO,
    ResumeRenderDTO,
)
from app.services.redaction_engine import (
    BuiltinRegexRule,
    LocalRedactionPipeline,
)


def _sample_render_dto(content_md: str) -> ResumeRenderDTO:
    """构造供脱敏测试使用的标准 ResumeRenderDTO 夹具。"""
    profile = ProfileDTO(
        name="林清风",
        phone="13800138000",
        email="linqf@jnu.edu.cn",
        location="广州",
        links=[LinkItem(label="GitHub", url="https://github.com/linqf-demo")],
        summary="暨南大学学生，身份证号 44010620040512341X。",
    )
    item = MergedResumeItemOut(
        item_id=1,
        experience_id=1,
        category=ExperienceCategory.PROJECT,
        sort_order=0,
        display_title="个人简历工作台",
        display_content_md=content_md,
        organization="暨南大学",
        role="开发者",
        start_date="2026-09",
        end_date="2026-12",
        is_current=False,
        tags=["FastAPI"],
        is_overridden=False,
    )
    return ResumeRenderDTO(
        resume_id=1,
        resume_title="安全研发简历",
        job_category="安全研发",
        template_id="classic",
        profile=profile,
        section_order=[ExperienceCategory.PROJECT],
        sections={ExperienceCategory.PROJECT: [item]},
    )


def test_full_three_stage_redaction_and_prompt_attachment() -> None:
    """正常场景：验证显式 PII、内置正则、自定义精确词与正则规则协同脱敏及 Prompt 拼接。"""
    dto = _sample_render_dto("- 内部项目代号 Orion-2026，联系 13912345678 或 hr@corp.io。")
    rules = [
        CustomRedactionRuleDTO(
            name="高校词典", pattern="暨南大学", replacement="[某双一流高校]", match_type="exact"
        ),
        CustomRedactionRuleDTO(
            name="代号正则", pattern=r"Orion-\d{4}", replacement="[项目代号]", match_type="regex"
        ),
        CustomRedactionRuleDTO(
            name="已禁用规则", pattern="开发者", replacement="[角色]", enabled=False
        ),
    ]
    pipeline = LocalRedactionPipeline.build_default(profile=dto.profile, custom_rules=rules)
    res = pipeline.execute(dto, prompt_preset_id="security_audit")

    assert "林清风" not in res.redacted_markdown
    assert "13800138000" not in res.redacted_markdown
    assert "13912345678" not in res.redacted_markdown
    assert "linqf@jnu.edu.cn" not in res.redacted_markdown
    assert "hr@corp.io" not in res.redacted_markdown
    assert "44010620040512341X" not in res.redacted_markdown
    assert "暨南大学" not in res.redacted_markdown
    assert "Orion-2026" not in res.redacted_markdown
    assert "开发者" in res.redacted_markdown  # 禁用规则不应生效
    assert res.total_hits == len(res.matches) >= 9
    assert "网络安全技术专家" in res.export_payload


def test_url_redaction_preserves_trailing_chinese_punctuation_and_text() -> None:
    """边界缺陷回归（Bug #1）：正文 URL 紧跟中文逗号/句号与中文文本时，不得吞并后续中文内容。"""
    dto = _sample_render_dto("开源仓库：https://example.org/repo，欢迎 Star 并提出建议。")
    pipeline = LocalRedactionPipeline.build_default(profile=dto.profile)
    res = pipeline.execute(dto)

    assert "https://example.org/repo" not in res.redacted_markdown
    assert "[个人链接]，欢迎 Star 并提出建议。" in res.redacted_markdown


def test_tdd_redaction_result_has_unredacted_pii_audit() -> None:
    """TDD 用例（实验 5 类图方法）：验证脱敏后残留敏感词审计方法 has_unredacted_pii()。"""
    dto = _sample_render_dto("- 备用联系方式：13700001111，邮箱 sec@demo.org。")

    # 仅启用显式个人信息规则（故意不启用内置正则），应检测出正文仍残留手机号与邮箱
    partial_pipeline = LocalRedactionPipeline()
    partial_res = partial_pipeline.execute(dto)
    assert partial_res.has_unredacted_pii() is True

    # 使用默认全套三阶段脱敏后，不应再残留任何内置模式敏感信息
    full_pipeline = LocalRedactionPipeline.build_default(profile=dto.profile)
    full_res = full_pipeline.execute(dto)
    assert full_res.has_unredacted_pii() is False


def test_invalid_regex_and_unsupported_builtin_type() -> None:
    """异常场景：非法自定义正则与不支持的内置规则类型均应抛出明确异常。"""
    with pytest.raises(ValidationError):
        CustomRedactionRuleDTO(
            name="非法正则", pattern="[unclosed(", replacement="[X]", match_type="regex"
        )

    with pytest.raises(ValueError, match="不支持的内置脱敏规则类型"):
        BuiltinRegexRule("unknown_type")


def test_audit_detects_known_name_without_any_builtin_pattern() -> None:
    dto = _sample_render_dto("只包含公开项目描述")
    dto.profile = ProfileDTO(name="示例姓名")
    result = LocalRedactionPipeline().execute(dto)
    assert result.has_unredacted_pii()
    assert result.residual_profile_fields == ["基础信息-姓名"]
