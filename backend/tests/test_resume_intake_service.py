"""M8-Intake 单元测试：本地简历文件文本提取（PDF/DOCX/MD/TXT）与双门禁 AI 经历/关键词提取。"""

import base64
import io
import json
import zipfile

import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.schemas.dto import CustomRedactionRuleDTO, ProfileDTO
from app.schemas.job_dto import (
    LlmClientConfig,
    ResumeFileExtractRequest,
    ResumeParseRequest,
)
from app.services.llm_client import OpenAICompatibleClient
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_intake_service import (
    ResumeIntakeService,
    extract_text_from_base64_file,
)


def _make_minimal_docx_bytes(paragraphs: list[str]) -> bytes:
    buf = io.BytesIO()
    body = "".join(
        f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_extract_text_supports_md_docx_and_rejects_invalid_files() -> None:
    """文件本地提取：支持 Markdown/TXT/DOCX，拒绝不支持后缀、损坏文件与过短文本。"""
    md_text = "# 个人简历\n## 项目经历\n### 安全网关 2026.01 - 2026.06\n- Python FastAPI"
    md_b64 = base64.b64encode(md_text.encode("utf-8")).decode("ascii")
    md_out = extract_text_from_base64_file(
        ResumeFileExtractRequest(filename="resume.md", content_base64=md_b64)
    )
    assert md_out.file_type == "md"
    assert "FastAPI" in md_out.extracted_text

    docx_bytes = _make_minimal_docx_bytes(
        ["教育背景", "某高校 网络空间安全 2024.09 - 至今", "项目经历", "Python 安全扫描器"]
    )
    docx_out = extract_text_from_base64_file(
        ResumeFileExtractRequest(
            filename="my_resume.docx",
            content_base64=base64.b64encode(docx_bytes).decode("ascii"),
        )
    )
    assert docx_out.file_type == "docx"
    assert "网络空间安全" in docx_out.extracted_text

    with pytest.raises(ValidationDomainError, match="仅支持上传"):
        extract_text_from_base64_file(
            ResumeFileExtractRequest(filename="evil.exe", content_base64=md_b64)
        )

    with pytest.raises(ValidationDomainError, match="DOCX 文件结构损坏"):
        extract_text_from_base64_file(
            ResumeFileExtractRequest(
                filename="broken.docx",
                content_base64=base64.b64encode(b"not-a-zip").decode("ascii"),
            )
        )

    with pytest.raises(ValidationDomainError, match="PDF 文件无法解析"):
        extract_text_from_base64_file(
            ResumeFileExtractRequest(
                filename="broken.pdf",
                content_base64=base64.b64encode(b"not-a-pdf").decode("ascii"),
            )
        )


def test_parse_redacted_resume_pii_gate_deterministic_and_llm_modes(
    db_session: Session,
) -> None:
    """双门禁脱敏简历解析：明文 PII 阻断、本地规则提取经历与关键词、AI 增强与异常降级。"""
    ProfileService(db_session).update_profile(
        ProfileDTO(name="林清风", phone="13800138000", email="linqf@jnu.edu.cn")
    )
    svc = ResumeIntakeService(db_session)

    # 1. 含未脱敏 PII 直接阻断
    with pytest.raises(ValidationDomainError, match="后端二次隐私审计拦截"):
        svc.parse_redacted_resume(
            ResumeParseRequest(
                redacted_resume_text="姓名：林清风 手机：13800138000 项目：Python FastAPI"
            )
        )

    # 2. 已脱敏简历走确定性规则提取
    safe_resume = (
        "## 教育背景\n"
        "网络空间安全 | [某高校] 2024.09 - 至今\n"
        "- GPA 3.88，主修软件工程、密码学与 Web安全。\n\n"
        "## 实习经历\n"
        "安全研发实习生 | 某云计算安全实验室 2026.06 - 2026.08\n"
        "- 使用 Python 与 FastAPI 开发日志隐私脱敏网关。\n\n"
        "## 项目经历\n"
        "交互式简历工作台 2026.09 - 2026.12\n"
        "- 基于 Vue 3、TypeScript、SQLite 与 Pytest 完成全栈工程交付。\n\n"
        "## 专业技能\n"
        "- Python、FastAPI、Vue 3、TypeScript、Web安全、Docker、Git"
    )
    out = svc.parse_redacted_resume(ResumeParseRequest(redacted_resume_text=safe_resume))
    assert out.mode == "local_rules"
    assert len(out.experiences) >= 4
    assert "安全研发" in out.extracted_keywords
    assert "Python" in out.extracted_keywords
    assert "FastAPI" in out.extracted_keywords

    # 3. 接入 Mocked LLM 深度提取
    def fake_post(url, headers, payload, timeout):
        assert "林清风" not in json.dumps(payload, ensure_ascii=False)
        body = {
            "summary": "AI 提炼：网安与全栈工程复合背景",
            "inferred_direction": "安全研发",
            "extracted_keywords": ["安全研发", "Python后端", "FastAPI", "隐私脱敏"],
            "experiences": [
                {
                    "category": "internship",
                    "title": "安全研发实习生",
                    "organization": "某云安全实验室",
                    "role": "后端安全开发",
                    "start_date": "2026-06",
                    "end_date": "2026-08",
                    "is_current": False,
                    "content_md": "- 负责 API 网关脱敏组件开发",
                    "tags": ["Python", "FastAPI"],
                }
            ],
        }
        return {"choices": [{"message": {"content": json.dumps(body, ensure_ascii=False)}}]}

    svc_llm = ResumeIntakeService(
        db_session, llm_client=OpenAICompatibleClient(post_fn=fake_post)
    )
    ai_out = svc_llm.parse_redacted_resume(
        ResumeParseRequest(
            redacted_resume_text=safe_resume,
            use_llm=True,
            llm_config=LlmClientConfig(
                base_url="http://127.0.0.1:11434/v1", model="qwen2.5:7b"
            ),
        )
    )
    assert ai_out.mode == "llm_enhanced"
    assert ai_out.extracted_keywords[0] == "安全研发"
    assert len(ai_out.experiences) == 1

    # 4. 缺失云端 Key 自动回退本地规则
    fb_out = svc.parse_redacted_resume(
        ResumeParseRequest(
            redacted_resume_text=safe_resume,
            use_llm=True,
            llm_config=LlmClientConfig(
                base_url="https://api.deepseek.com/v1", model="deepseek-chat"
            ),
        ),
        api_key="",
    )
    assert fb_out.mode == "local_rules"
    assert "API Key" in fb_out.fallback_notice


def test_regression_chinese_sections_custom_rule_gate_and_date_inferred(
    db_session: Session,
) -> None:
    """回归 QA #1/#7：中文复合标题提取、元数据行不误拆、缺日期标 date_inferred、自定义规则拦截。"""
    RedactionRuleService(db_session).create_rule(
        CustomRedactionRuleDTO(
            name="战队名",
            pattern="C1pherX",
            replacement="[某安全战队]",
            match_type="exact",
            enabled=True,
        )
    )
    svc = ResumeIntakeService(db_session)

    # 残留启用中的自定义脱敏词或无协议链接时拦截
    with pytest.raises(ValidationDomainError, match="后端二次隐私审计拦截"):
        svc.parse_redacted_resume(
            ResumeParseRequest(redacted_resume_text="原 C1pherX 成员，熟悉 Python 与漏洞挖掘。")
        )

    # 复合中文板块完整解析，缺日期条目标记 date_inferred=True，有日期条目标记 False
    real_like_resume = (
        "[候选人姓名]\n"
        "[某高校] · 2024 级本科 ｜ [学号]\n"
        "GitHub：[个人链接]\n"
        "教育背景与基本情况\n"
        "[某高校] ｜ 网络空间安全学院 · 网络空间安全专业（本科在读）\n"
        "主攻 Web 公益 SRC 漏洞挖掘与安全自动化工具开发。\n"
        "安全实践与漏洞挖掘经历\n"
        "补天校园 GROW 计划 & 公益 SRC 漏洞挖掘实践（原 [某安全战队]） 2025.09 – 2026.11\n"
        "实战成果：累计提交公益漏洞 42 个，涵盖 SSRF、XSS 与 Spring Boot Actuator。\n"
        "核心项目与科研实践\n"
        "DSH 补天自动化投稿插件（dsh-butian-plugin v1.2.0） 2026.11 – 2026.12\n"
        "开源地址：[个人链接] ｜ 技术栈：Node.js、React\n"
        "背景与闭环：实现 AI 辅助草稿生成与人工确认投稿。\n"
        "兴趣技能与证书\n"
        "编程与安全工具：熟悉 Python、C 语言、SQL、Burp Suite、Nmap。\n"
        "加入动机与个人态度\n"
        "加入动机：希望在团队平台系统补强安全工程能力。"
    )
    parsed = svc.parse_redacted_resume(ResumeParseRequest(redacted_resume_text=real_like_resume))
    cats = [e.category for e in parsed.experiences]
    assert "education" in cats
    assert "project" in cats
    assert "skill" in cats
    assert len(parsed.experiences) == 4
    assert parsed.inferred_direction == "安全研发"

    edu = next(e for e in parsed.experiences if e.category == "education")
    assert edu.date_inferred is True

    proj_titles = [e.title for e in parsed.experiences if e.category == "project"]
    assert any(t.endswith("）") and "GROW" in t for t in proj_titles)
    assert any(t.endswith("）") and "DSH" in t for t in proj_titles)
    assert all("开源地址" not in t for t in proj_titles)
    assert all(e.date_inferred is False for e in parsed.experiences if e.category == "project")


@pytest.mark.parametrize(
    "raw",
    ["指导教师：张三", "导师: 李四", "项目编号：XX56789", "编号 AB98765",
     "原 Atlas42 战队", "战队名：蓝鲸", "原蓝鲸战队"],
)
def test_sensitive_context_blocks_before_model(db_session: Session, raw: str):
    def no_network(*args, **kwargs):
        pytest.fail("审计拦截前不应调用模型")

    service = ResumeIntakeService(db_session, llm_client=OpenAICompatibleClient(post_fn=no_network))
    with pytest.raises(ValidationDomainError, match="隐私审计拦截"):
        service.parse_redacted_resume(
            ResumeParseRequest(redacted_resume_text=f"项目经历 Python 开发，{raw}", use_llm=True)
        )


def test_pii_team_name_and_project_id_do_not_swallow_prose_or_error_codes() -> None:
    """回归：战队名与项目编号规则不得吞噬前置中文长句或误伤错误编号/普通数字编号。"""
    from app.services.gap_analysis_service import (
        _scrub_text_for_outbound,
        audit_outbound_redacted_text,
    )

    prof = ProfileDTO()
    # 精准只替换队名本身，保留前置正常语句
    clause = "原 C1pherX 战队成员，希望在合并后的暨安战队平台上学习"
    scrubbed = _scrub_text_for_outbound(clause, prof)
    assert "希望在合并后的" in scrubbed
    assert "C1pherX" not in scrubbed
    assert "暨安" not in scrubbed
    assert audit_outbound_redacted_text(scrubbed, prof) == []

    # 普通中文语境与常见技术错误/用户数字编号不误报
    for benign in (
        "我们的核心团队和战队合作完成安全演练",
        "某安全战队成员参与红蓝对抗",
        "处理 HTTP/2 协议与错误编号 404 及用户编号 1001 异常",
    ):
        assert _scrub_text_for_outbound(benign, prof) == benign
        assert audit_outbound_redacted_text(benign, prof) == []
