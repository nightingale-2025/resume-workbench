"""M8-Intake：本地简历文件文本提取（PDF/DOCX/MD/TXT）与双门禁脱敏 AI 经历/关键词提取服务。

隐私边界：
1. extract_text_from_base64_file 仅在本地回环提取纯文本并返回浏览器，不落库、不出网；
2. 浏览器先经 M6 本地脱敏沙箱去除 PII，再调用 parse_redacted_resume；
3. parse_redacted_resume 再次运行后端二次 PII 审计（残留明文直接 422 拒发），
   再执行确定性规则提取 + 可选 OpenAI 兼容模型/本地 Ollama 深度提炼。
"""

import base64
import io
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.schemas.job_dto import (
    LlmClientConfig,
    ParsedExperienceCandidate,
    ResumeFileExtractOut,
    ResumeFileExtractRequest,
    ResumeParseOut,
    ResumeParseRequest,
)
from app.services.gap_analysis_service import audit_outbound_redacted_text
from app.services.job_normalizer import extract_skills
from app.services.llm_client import OpenAICompatibleClient, is_local_llm_endpoint
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService

MAX_DECODED_BYTES = 8 * 1024 * 1024  # 8 MB 上限防超大文件拖垮内存

SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "education",
        re.compile(r"^(?:教育背景|教育经历|学历背景|基本情况|教育与背景|education)", re.IGNORECASE),
    ),
    (
        "internship",
        re.compile(
            r"^(?:实习经历|工作经历|实习与工作|工作与实习|职业经历|work|internship|employment)",
            re.IGNORECASE,
        ),
    ),
    (
        "project",
        re.compile(
            r"^(?:项目经历|项目经验|核心项目|安全实践|漏洞挖掘经历|实践经历|工程实践|"
            r"实战经历|项目与科研|校园实践|projects?)",
            re.IGNORECASE,
        ),
    ),
    (
        "research",
        re.compile(r"^(?:科研经历|学术科研|论文与科研|研究经历|科研成果|research)", re.IGNORECASE),
    ),
    (
        "award",
        re.compile(
            r"^(?:荣誉奖项|获奖情况|竞赛获奖|奖项与荣誉|证书与荣誉|awards?|honors?)",
            re.IGNORECASE,
        ),
    ),
    (
        "skill",
        re.compile(
            r"^(?:专业技能|技术栈|技能特长|兴趣技能|技能与证书|个人技能|核心能力|技术能力|skills?)",
            re.IGNORECASE,
        ),
    ),
    (
        "_meta_ignore",
        re.compile(r"^(?:加入动机|个人态度|自我评价|个人总结|求职意向)", re.IGNORECASE),
    ),
]

METADATA_LINE_RE = re.compile(
    r"^(?:开源地址|项目地址|代码仓库|仓库地址|技术栈|背景|背景与闭环|职责|成果|"
    r"实战成果|能力拓展|指导教师|核心技术|项目描述|链接|GitHub|主页|手机|邮箱|学号|"
    r"主方向|副方向|编程与安全工具|证书与英语能力|兴趣爱好|加入动机|个人态度)\s*[:：]",
    flags=re.IGNORECASE,
)

DATE_RANGE_RE = re.compile(
    r"((?:19|20)\d{2})\s*[.\-/年]\s*(\d{1,2})\s*月?\s*(?:[-~至—–]+\s*"
    r"(至今|现在|present|now|(?:19|20)\d{2}\s*[.\-/年]\s*\d{1,2}\s*月?))?",
    flags=re.IGNORECASE,
)

RESUME_PARSE_SYSTEM_PROMPT = (
    "你是资深技术招聘与简历结构化专家。输入是一份已完成本地隐私脱敏的个人简历文本。"
    "请提取其中真实存在的经历条目，并提炼最适合去招聘平台检索匹配岗位的 5~10 个核心关键词"
    "（例如：安全研发、后端开发、Python、FastAPI、Vue 3、Docker 等）。"
    "严禁虚构简历中未出现的经历或指标。请严格只输出 JSON 对象，包含字段："
    "summary (string), inferred_direction (string), extracted_keywords (string[]), "
    "experiences ([{category: 'education'|'internship'|'project'|'research'|'award'|'skill', "
    "title, organization, role, start_date: 'YYYY-MM', end_date: 'YYYY-MM'|null, "
    "is_current: bool, content_md, tags: string[]}])."
)

DIRECTION_RULES: list[tuple[str, set[str]]] = [
    (
        "安全研发",
        {
            "Web安全",
            "渗透测试",
            "漏洞挖掘",
            "XSS防护",
            "SSRF",
            "零信任",
            "Burp Suite",
            "Nmap",
            "隐私脱敏",
            "数据安全",
            "密码学",
            "安全审计",
            "SQL注入",
        },
    ),
    ("AI 应用开发", {"LLM", "AI Agent", "MCP", "RAG", "Prompt工程", "LangGraph"}),
    (
        "后端开发",
        {"Python", "FastAPI", "Django", "Go", "Java", "Spring Boot", "Redis", "PostgreSQL"},
    ),
    ("前端开发", {"Vue 3", "React", "TypeScript", "JavaScript"}),
]


def _decode_text_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_docx_text(raw: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml_bytes = zf.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValidationDomainError("DOCX 文件结构损坏或不是有效的 Word 文档") from exc

    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: list[str] = []
    for para in root.findall(".//w:p", ns):
        texts = [node.text for node in para.findall(".//w:t", ns) if node.text]
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


def _extract_pdf_text(raw: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:
        raise ValidationDomainError(f"PDF 文件无法解析：{exc}") from exc

    pages: list[str] = []
    for page in reader.pages[:15]:
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(text)
    return "\n\n".join(pages)


def extract_text_from_base64_file(req: ResumeFileExtractRequest) -> ResumeFileExtractOut:
    """在本地进程内解析上传的 PDF / DOCX / MD / TXT 文件为纯文本（不落盘、不出网）。"""
    ext = Path(req.filename).suffix.lower()
    if ext not in {".pdf", ".docx", ".md", ".txt"}:
        raise ValidationDomainError("仅支持上传 PDF、DOCX、Markdown (.md) 或纯文本 (.txt) 简历")

    raw_b64 = req.content_base64.split(",", 1)[-1].strip()
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception as exc:
        raise ValidationDomainError("文件内容 Base64 解码失败") from exc

    if len(raw_bytes) > MAX_DECODED_BYTES:
        raise ValidationDomainError("上传文件大小不能超过 8 MB")

    if ext == ".pdf":
        text = _extract_pdf_text(raw_bytes)
    elif ext == ".docx":
        text = _extract_docx_text(raw_bytes)
    else:
        text = _decode_text_bytes(raw_bytes)

    cleaned = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if len(cleaned) < 10:
        raise ValidationDomainError(
            "未能从文件中提取到有效文字（若为纯图片扫描件 PDF，建议导出文字版 PDF 或粘贴正文）"
        )

    return ResumeFileExtractOut(
        filename=req.filename,
        file_type=ext.lstrip("."),
        extracted_text=cleaned,
        char_count=len(cleaned),
    )


def _normalize_ym(year: str, month: str) -> str:
    m = max(1, min(12, int(month)))
    return f"{int(year):04d}-{m:02d}"


def _default_fallback_ym() -> str:
    return date.today().strftime("%Y-%m")


def _extract_dates_from_line(line: str) -> tuple[str, str | None, bool, str, bool]:
    """提取日期区间并返回 (start_ym, end_ym, is_current, cleaned_header, date_inferred)。"""
    match = DATE_RANGE_RE.search(line)
    if not match:
        return _default_fallback_ym(), None, False, line, True

    start_ym = _normalize_ym(match.group(1), match.group(2))
    end_raw = (match.group(3) or "").strip()
    is_current = False
    end_ym: str | None = None
    if end_raw:
        if end_raw.lower() in {"至今", "现在", "present", "now"}:
            is_current = True
        else:
            m2 = re.search(r"((?:19|20)\d{2})\s*[.\-/年]\s*(\d{1,2})", end_raw)
            if m2:
                candidate_end = _normalize_ym(m2.group(1), m2.group(2))
                if candidate_end >= start_ym:
                    end_ym = candidate_end

    cleaned_header = (line[: match.start()] + " " + line[match.end() :]).strip(" |｜·-—–")
    return start_ym, end_ym, is_current, cleaned_header, False


def _detect_section(line: str) -> str | None:
    stripped = re.sub(r"^[#*\-\s【\[]+|[】\]：\s:]+$", "", line).strip()
    if len(stripped) > 24:
        return None
    if METADATA_LINE_RE.match(stripped):
        return None
    for cat, pattern in SECTION_PATTERNS:
        if pattern.match(stripped):
            return cat
    return None


def _parse_resume_deterministic(
    text: str,
) -> tuple[list[ParsedExperienceCandidate], list[str], str]:
    """确定性规则解析器：按常见中英文简历板块切分经历、日期与求职检索关键词。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    current_cat: str | None = None
    buckets: list[tuple[str, list[str]]] = []

    for line in lines:
        detected = _detect_section(line)
        if detected:
            current_cat = detected
            if detected != "_meta_ignore":
                buckets.append((detected, []))
            continue
        if current_cat is not None and current_cat != "_meta_ignore" and buckets:
            buckets[-1][1].append(line)

    experiences: list[ParsedExperienceCandidate] = []
    for cat, sec_lines in buckets:
        if not sec_lines:
            continue
        if cat == "skill":
            body = "\n".join(
                ln if ln.startswith(("-", "•", "*")) else f"- {ln}" for ln in sec_lines
            )
            skills = extract_skills(body)
            experiences.append(
                ParsedExperienceCandidate(
                    category="skill",
                    title="核心技术栈与专业技能",
                    start_date=_default_fallback_ym(),
                    is_current=True,
                    date_inferred=True,
                    content_md=body[:4800],
                    tags=skills[:12],
                )
            )
            continue

        # 按“显式子标题行（含日期或 ### 或明确项目标题）”拆分为多条经历，
        # 排除元数据键值对行（如“开源地址：...｜技术栈：...”）与 PDF 软换行断句
        chunks: list[list[str]] = []
        for ln in sec_lines:
            is_bullet = bool(re.match(r"^(?:[-•*·●▪]|\d+[.、)])\s*", ln))
            is_meta_kv = bool(METADATA_LINE_RE.match(ln))
            has_date = bool(DATE_RANGE_RE.search(ln))
            ends_like_sentence = ln.endswith(("。", "；", ";", "，", ",", "、", "：", ":"))
            starts_continuation = bool(re.match(r"^[a-z0-9,.;:，。；：、）\)]", ln))
            looks_like_explicit_title = not is_meta_kv and (
                ln.startswith(("###", "【"))
                or ("|" in ln and len(ln) <= 60)
                or ("｜" in ln and len(ln) <= 60)
            )
            is_heading = (
                not is_bullet
                and not is_meta_kv
                and not ends_like_sentence
                and not starts_continuation
                and (has_date or looks_like_explicit_title)
            )
            if is_heading and (not chunks or len(chunks[-1]) >= 2 or has_date):
                chunks.append([ln])
            elif chunks:
                chunks[-1].append(ln)
            else:
                chunks.append([ln])

        for chunk in chunks[:8]:
            header_raw = re.sub(r"^#+\s*", "", chunk[0]).strip()
            start_d, end_d, is_cur, header_clean, date_inferred = _extract_dates_from_line(
                header_raw
            )
            body_lines = chunk[1:]
            # 若首行无日期但次行含纯日期/时间范围，则尝试从次行补提取
            if date_inferred and body_lines and DATE_RANGE_RE.search(body_lines[0]):
                s2, e2, cur2, _, inf2 = _extract_dates_from_line(body_lines[0])
                if not inf2:
                    start_d, end_d, is_cur, date_inferred = s2, e2, cur2, False

            parts = [p.strip() for p in re.split(r"[|｜·/—–]+", header_clean) if p.strip()]
            title = (parts[0] if parts else header_raw)[:96] or "未命名经历"
            org = parts[1][:96] if len(parts) >= 2 else ""
            role = parts[2][:76] if len(parts) >= 3 else ""
            content_md = "\n".join(
                ln if ln.startswith(("-", "•", "*")) else f"- {ln}" for ln in body_lines
            )
            tags = extract_skills(f"{title} {org} {role} {content_md}")[:10]
            experiences.append(
                ParsedExperienceCandidate(
                    category=cat,  # type: ignore[arg-type]
                    title=title,
                    organization=org,
                    role=role,
                    start_date=start_d,
                    end_date=end_d,
                    is_current=is_cur,
                    date_inferred=date_inferred,
                    content_md=content_md[:4800],
                    tags=tags,
                )
            )

    # 若简历不含显式板块标题，兜底提炼为 1 条综合经历 + 技能词
    all_skills = extract_skills(text)
    if not experiences:
        experiences.append(
            ParsedExperienceCandidate(
                category="project",
                title="上传简历综合经历摘要",
                start_date=_default_fallback_ym(),
                is_current=True,
                date_inferred=True,
                content_md=text[:4800],
                tags=all_skills[:12],
            )
        )

    # 推断求职主方向并生成最适合去 MCP 检索岗位的关键词
    skill_set = set(all_skills)
    dir_scores = Counter(
        {name: len(skill_set & anchors) for name, anchors in DIRECTION_RULES}
    )
    top_dir, top_hits = dir_scores.most_common(1)[0]
    inferred_direction = top_dir if top_hits > 0 else "软件研发"

    search_keywords: list[str] = [inferred_direction]
    for sk in all_skills:
        if sk not in search_keywords:
            search_keywords.append(sk)
        if len(search_keywords) >= 10:
            break

    return experiences, search_keywords, inferred_direction


class ResumeIntakeService:
    """双门禁脱敏简历解析服务（本地规则 + 可选 OpenAI 兼容模型/本地 Ollama）。"""

    def __init__(
        self,
        db: Session,
        llm_client: OpenAICompatibleClient | None = None,
    ) -> None:
        self._db = db
        self._llm = llm_client or OpenAICompatibleClient()

    def parse_redacted_resume(
        self,
        req: ResumeParseRequest,
        api_key: str = "",
    ) -> ResumeParseOut:
        """对已完成本地脱敏的简历文本执行二次 PII 审计，并提取结构化经历与求职关键词。"""
        profile = ProfileService(self._db).get_profile()
        enabled_rules = RedactionRuleService(self._db).list_rules(enabled_only=True)
        residuals = audit_outbound_redacted_text(
            req.redacted_resume_text, profile, custom_rules=enabled_rules
        )
        if residuals:
            raise ValidationDomainError(
                "后端二次隐私审计拦截：待解析简历仍含未脱敏敏感信息（"
                f"{'、'.join(residuals)}），请先完成本地脱敏后再提取"
            )

        experiences, keywords, direction = _parse_resume_deterministic(req.redacted_resume_text)
        summary = (
            f"已从脱敏简历中提取 {len(experiences)} 条结构化经历与 {len(keywords)} 个求职关键词，"
            f"推荐检索方向：{direction}。"
        )
        mode: str = "local_rules"
        llm_model = ""
        fallback_notice = ""

        if req.use_llm:
            config = req.llm_config or LlmClientConfig()
            effective_key = (api_key or os.environ.get("RW_LLM_API_KEY", "")).strip()
            if not effective_key and not is_local_llm_endpoint(config.base_url):
                fallback_notice = "未配置云端模型 API Key，已使用本地规则引擎完成经历与关键词提取。"
            else:
                try:
                    llm_raw = self._llm.complete_json(
                        config=config,
                        api_key=effective_key,
                        system_prompt=RESUME_PARSE_SYSTEM_PROMPT,
                        user_prompt=(
                            "以下是已完成本地隐私脱敏的个人简历文本，请提取结构化经历与求职关键词：\n\n"
                            f"{req.redacted_resume_text}"
                        ),
                    )
                    parsed = self._merge_llm_parse(
                        llm_raw, experiences, keywords, direction, summary
                    )
                    experiences = parsed["experiences"]
                    keywords = parsed["extracted_keywords"]
                    direction = parsed["inferred_direction"]
                    summary = parsed["summary"]
                    mode = "llm_enhanced"
                    llm_model = config.model
                except Exception as exc:
                    fallback_notice = (
                        f"AI 提取模型调用失败（{exc}），已自动回退为本地规则提取结果。"
                    )

        return ResumeParseOut(
            mode=mode,  # type: ignore[arg-type]
            llm_model=llm_model,
            fallback_notice=fallback_notice,
            summary=summary,
            inferred_direction=direction,
            extracted_keywords=keywords,
            experiences=experiences,
        )

    @staticmethod
    def _merge_llm_parse(
        llm_raw: dict[str, Any],
        fallback_exps: list[ParsedExperienceCandidate],
        fallback_keywords: list[str],
        fallback_dir: str,
        fallback_summary: str,
    ) -> dict[str, Any]:
        valid_cats = {"education", "internship", "project", "research", "award", "skill"}
        ym_re = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

        exps = fallback_exps
        raw_exps = llm_raw.get("experiences")
        if isinstance(raw_exps, list) and raw_exps:
            cleaned_exps: list[ParsedExperienceCandidate] = []
            for entry in raw_exps[:15]:
                if not isinstance(entry, dict) or not str(entry.get("title") or "").strip():
                    continue
                cat = str(entry.get("category") or "project")
                if cat not in valid_cats:
                    cat = "project"
                raw_start = str(entry.get("start_date") or "").strip()
                date_inferred = not bool(ym_re.match(raw_start))
                start_d = _default_fallback_ym() if date_inferred else raw_start
                end_raw = entry.get("end_date")
                end_d = str(end_raw) if isinstance(end_raw, str) and ym_re.match(end_raw) else None
                is_cur = bool(entry.get("is_current", False))
                if is_cur or (end_d and end_d < start_d):
                    end_d = None
                tags = (
                    [str(t).strip() for t in entry.get("tags", []) if str(t).strip()][:15]
                    if isinstance(entry.get("tags"), list)
                    else []
                )
                cleaned_exps.append(
                    ParsedExperienceCandidate(
                        category=cat,  # type: ignore[arg-type]
                        title=str(entry["title"]).strip()[:100],
                        organization=str(entry.get("organization") or "").strip()[:100],
                        role=str(entry.get("role") or "").strip()[:80],
                        start_date=start_d,
                        end_date=end_d,
                        is_current=is_cur,
                        date_inferred=date_inferred,
                        content_md=str(entry.get("content_md") or "").strip()[:5000],
                        tags=tags,
                    )
                )
            if cleaned_exps:
                exps = cleaned_exps

        raw_kws = llm_raw.get("extracted_keywords")
        keywords = fallback_keywords
        if isinstance(raw_kws, list) and raw_kws:
            klist = [str(k).strip() for k in raw_kws if str(k).strip()][:12]
            if klist:
                keywords = klist

        inferred_dir = str(llm_raw.get("inferred_direction") or "").strip() or fallback_dir
        summary = str(llm_raw.get("summary") or "").strip() or fallback_summary
        return {
            "experiences": exps,
            "extracted_keywords": keywords,
            "inferred_direction": inferred_dir,
            "summary": summary,
        }
