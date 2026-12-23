"""M8 核心服务：双门禁隐私保护 AI 岗位差距诊断与客观画像评估。

架构约束：
- M8 位于上层编排位置：M8 -> {M6, M7, M3, M2, M1, S1}，底层绝不反向依赖 M8；
- 纵深防御隐私门禁：前端须先通过 M6 完成本地脱敏，后端外发前再做二次 PII 复核拦截；
- 客观画像严格零主观打分，全部指标可回溯至数据库真实记录。
"""

import json
import os
import re
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError, ValidationDomainError
from app.core.pii import BUILTIN_REGEX_SPECS, PII_AUDIT_PATTERNS
from app.models.entities import GapAnalysis, JobPosting
from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    MergedResumeItemOut,
    ProfileDTO,
    ResumeRenderDTO,
)
from app.schemas.job_dto import (
    ActionPlanStepOut,
    GapAnalysisOut,
    GapAnalysisRequest,
    LlmClientConfig,
    MatchedRequirementOut,
    ObjectiveMetricOut,
    OverrideSuggestionOut,
    PoolMissingItemOut,
    ProfileReadinessOut,
    ReadinessActionOut,
    TrueGapItemOut,
)
from app.services.experience_service import ExperienceService
from app.services.job_normalizer import contains_term, extract_skills
from app.services.job_service import JobService
from app.services.llm_client import OpenAICompatibleClient, is_local_llm_endpoint
from app.services.profile_service import ProfileService
from app.services.redaction_engine import (
    BuiltinRegexRule,
    CustomDictRule,
    ProfilePiiRule,
    _merge_non_overlapping_matches,
    render_resume_markdown,
)
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService

GAP_SYSTEM_PROMPT = (
    "你是严谨的技术招聘面试官与求职顾问。输入仅包含已完成隐私脱敏的个人简历与公开目标岗位 JD。"
    "严禁虚构任何经历或指标，所有缺口分析必须直接引用目标岗位原话。"
    "请严格只输出 JSON 对象，包含字段："
    "summary (string), "
    "matched_requirements ([{requirement, evidence, status: 'matched'|'partial'}]), "
    "复合要求按技能拆分，证据只支持一部分时标记 partial，缺失技能单独列入 true_gaps。"
    "override_suggestions ([{experience_id, current_title, jd_quote, reason, "
    "suggested_content_md}]), "
    "true_gaps ([{priority: 'P0'|'P1', skill_or_requirement, jd_quote, "
    "status: 'missing'|'partial', estimated_duration, action_advice}]), "
    "action_plan ([{step, priority: 'P0'|'P1', title, estimated_duration, deliverable}])."
)

PREFERRED_HINT_RE = re.compile(r"(优先|加分|了解|熟悉.*加分|bonus|plus)", flags=re.IGNORECASE)
QUANTIFIED_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|倍|ms|s|QPS|万|千|条|项|套|个)")

SKILL_STUDY_PLANS: dict[str, tuple[str, str]] = {
    "Docker": (
        "1-2周",
        "编写 Dockerfile + docker-compose 一键编排前后端与数据库，补充镜像安全实践。",
    ),
    "Kubernetes": (
        "2-4周",
        "搭建本地 Kind/Minikube 集群，完成 Deployment、Ingress 与 RBAC 策略实验。",
    ),
    "Redis": (
        "1-2周",
        "在 FastAPI 项目中实践缓存击穿防护、滑动窗口限流与分布式锁并补充压测数据。",
    ),
    "Kafka": ("2-3周", "构建本地日志异步消费流水线，验证削峰填谷与消费幂等处理。"),
    "PostgreSQL": (
        "1周",
        "将现有 SQLite Schema 迁移演练至 PostgreSQL，补充索引 EXPLAIN 调优记录。",
    ),
    "Go": ("3-4周", "用 Go 重写一个轻量级 HTTP 并发探针或日志微服务，沉淀开源仓库。"),
    "Rust": (
        "3-5周",
        "用 Rust 编写命令行安全审计/正则脱敏工具，对比 Python 实现的内存与耗时。",
    ),
    "渗透测试": (
        "2-3周",
        "在合法靶场（DVWA/Juice Shop）完成常见漏洞复现并输出规范代码修复报告。",
    ),
    "代码审计": ("2周", "针对开源 Web 项目开展 SAST + 人工路由权限审计并沉淀清单。"),
    "RAG": ("1-2周", "搭建文档分块检索与召回率评估基准实验，记录真实命中率提升。"),
    "LangGraph": ("1-2周", "使用状态图重构多步 Agent 编排流程，补充失败回退与确认节点。"),
    "CI/CD": ("1周", "完善 GitHub Actions 安全扫描与自动化覆盖率门禁流水线。"),
    "Linux": ("1-2周", "整理常用 Linux 网络排错、systemd 托管与进程资源监控笔记。"),
}

TOOL_LIMITATIONS: list[str] = [
    (
        "【样本与渠道偏差】岗位数据来自本机 mcp-jobs 公开页、手动粘贴或离线样本；"
        "部分平台高级筛选与内推岗未覆盖，样本量低于 15 条时趋势统计易失真。"
    ),
    (
        "【时效性边界】招聘要求与薪资随春招/秋招快速变动，请核对「数据截止日期」，"
        "超过 30 天的历史快照不应作为唯一决策依据。"
    ),
    (
        "【规则与 AI 误判边界】本地规则按关键词匹配可能低估同义表达；大模型深度诊断"
        "可能泛化，所有覆写建议均须人工核对真实经历，严禁虚构指标。"
    ),
    (
        "【隐私脱敏边界】系统对基础信息、内置正则与自定义词典执行双门禁拦截，"
        "请确保将特殊院校/实验室/内部代号录入脱敏词典后再调用外部云端模型。"
    ),
]


PREFERRED_SECTION_HEADER_RE = re.compile(
    r"^(?:(?:[一二三四五六七八九十\d]+[、.．)\s]*)?)"
    r"(?:加分项|加分条件|优先条件|优先考虑|可选要求|nice\s*to\s*have|preferred|bonus|plus)"
    r"(?:[:：]\s*(.*))?$",
    flags=re.IGNORECASE,
)
REQUIRED_SECTION_HEADER_RE = re.compile(
    r"^(?:(?:[一二三四五六七八九十\d]+[、.．)\s]*)?)"
    r"(?:岗位职责|工作职责|职位描述|岗位要求|任职要求|任职资格|职位要求|必备条件|基本要求|"
    r"responsibilities|requirements|qualifications)"
    r"(?:[:：]\s*(.*))?$",
    flags=re.IGNORECASE,
)


def audit_outbound_redacted_text(
    text: str,
    profile: ProfileDTO,
    custom_rules: list[CustomRedactionRuleDTO] | None = None,
) -> list[str]:
    """后端第二道隐私审计门禁：同步检测显式个人信息、内置正则与启用中的自定义脱敏规则。"""
    residuals: set[str] = set()
    for hit in ProfilePiiRule(profile=profile).scan(text):
        residuals.add(hit.rule_name)

    for (label, _, _), pattern in zip(
        BUILTIN_REGEX_SPECS.values(), PII_AUDIT_PATTERNS, strict=True
    ):
        if pattern.search(text):
            residuals.add(label.removeprefix("内置-"))

    for rule in custom_rules or []:
        if not rule.enabled or not rule.pattern.strip():
            continue
        try:
            strategy = CustomDictRule(rule)
            # 若替换占位符自身会触发原规则，则跳过自匹配误报
            if strategy.scan(rule.replacement):
                continue
            if strategy.scan(text):
                residuals.add(f"自定义-{rule.name}")
        except re.error:
            continue

    return sorted(residuals)


def _scrub_text_for_outbound(
    text: str,
    profile: ProfileDTO,
    custom_rules: list[CustomRedactionRuleDTO] | None = None,
) -> str:
    """清洗拼入外发 Prompt 的公开文本（JD/企业名/条目标题），防止 HR 邮箱或电话外泄。"""
    if not text:
        return ""
    strategies = [
        ProfilePiiRule(profile=profile),
        *(BuiltinRegexRule(t) for t in BUILTIN_REGEX_SPECS),
        *(CustomDictRule(r) for r in (custom_rules or []) if r.enabled and r.pattern.strip()),
    ]
    raw_hits = []
    for strategy in strategies:
        if not strategy.is_enabled():
            continue
        try:
            raw_hits.extend(strategy.scan(text))
        except re.error:
            continue
    selected = _merge_non_overlapping_matches(raw_hits)
    if not selected:
        return text
    chunks: list[str] = []
    cursor = 0
    for hit in selected:
        chunks.append(text[cursor : hit.start])
        chunks.append(hit.replacement)
        cursor = hit.end
    chunks.append(text[cursor:])
    return "".join(chunks)


def _split_jd_requirements_with_section(jd_text: str) -> list[tuple[str, bool]]:
    """从岗位 JD 提取逐条要求原话并继承段落上下文（标记是否处于“加分项/优先条件”段）。"""
    entries: list[tuple[str, bool]] = []
    in_preferred = False
    for raw_line in (jd_text or "").splitlines():
        stripped = re.sub(r"^[#*\-•·\s【\[]+|[】\]]+$", "", raw_line).strip()
        if not stripped:
            continue
        pref_match = PREFERRED_SECTION_HEADER_RE.match(stripped)
        if pref_match:
            in_preferred = True
            inline_tail = (pref_match.group(1) or "").strip()
            if len(inline_tail) >= 4:
                entries.append((inline_tail, True))
            continue
        req_match = REQUIRED_SECTION_HEADER_RE.match(stripped)
        if req_match:
            in_preferred = False
            inline_tail = (req_match.group(1) or "").strip()
            if len(inline_tail) >= 4:
                entries.append((inline_tail, False))
            continue

        cleaned = re.sub(r"^[•·\-\*\d、.)\s]+", "", raw_line).strip()
        if len(cleaned) < 4:
            continue
        entries.append((cleaned, in_preferred))
    return entries[:24]


def _split_jd_requirements(jd_text: str) -> list[str]:
    """兼容旧接口：返回纯文本 JD 要求列表。"""
    return [line for line, _ in _split_jd_requirements_with_section(jd_text)]


def _find_best_jd_quote_with_section(
    skill: str,
    jd_entries: list[tuple[str, bool]],
    fallback_title: str,
) -> tuple[str, bool]:
    for line, is_pref in jd_entries:
        if contains_term(line, skill):
            return line[:180], is_pref
    return f"岗位《{fallback_title}》技能要求：{skill}", False


def _find_best_jd_quote(skill: str, jd_lines: list[str], fallback_title: str) -> str:
    for line in jd_lines:
        if contains_term(line, skill):
            return line[:180]
    return f"岗位《{fallback_title}》技能要求：{skill}"


def _build_redacted_gap_prompt(
    job: JobPosting,
    redacted_resume: str,
    redacted_pool_summary: str,
    local_summary: str,
    missing_skills: list[str],
    resume_items_brief: str,
    profile: ProfileDTO | None = None,
    custom_rules: list[CustomRedactionRuleDTO] | None = None,
) -> str:
    """组装仅包含已脱敏简历与已清洗 JD 的安全 AI Prompt（同时用作无 Key 降级复制文本）。"""
    effective_profile = profile or ProfileDTO()
    company = job.company or "未标明"
    jd = job.jd_text or "（无详细 JD，仅含标题与技能标签）"
    parts = [
        f"## 目标岗位（公开信息，数据日期：{job.fetched_at or date.today().isoformat()}）",
        f"- 岗位：{job.title} | 公司：{company} | "
        f"城市：{job.city or '未标明'} | 薪资：{job.salary_text or '面议'}",
        f"- 职类：{job.job_category} | 经验：{job.work_year or '不限'} | "
        f"学历：{job.education or '不限'}",
        f"- 岗位原话 JD（已清洗联系方式与敏感词）：\n{jd}",
        "",
        "## 候选人当前简历（已完成浏览器本地隐私脱敏 + 后端二次 PII 校验）",
        redacted_resume.strip(),
        "",
    ]
    if resume_items_brief.strip():
        parts.extend(
            [
                "## 当前简历条目 ID 索引（用于输出 override_suggestions）",
                resume_items_brief,
                "",
            ]
        )
    if redacted_pool_summary.strip():
        parts.extend(["## 候选人经历母库摘要（已脱敏）", redacted_pool_summary.strip(), ""])
    missing_label = ", ".join(missing_skills) if missing_skills else "无明显硬技能缺口"
    parts.extend(
        [
            "## 本地规则引擎初筛摘要",
            local_summary,
            f"- 初步识别缺失技能：{missing_label}",
            "",
            (
                "请严格基于上述脱敏文本和岗位原话，输出精准缺口诊断、"
                "针对已有条目的局部覆写建议及带周数估算的 P0/P1 补齐计划。"
            ),
        ]
    )
    # 岗位标题、职类和本地分析摘要等也可能携带敏感信息，检查最终拼接结果。
    prompt = _scrub_text_for_outbound("\n".join(parts), effective_profile, custom_rules)
    if audit_outbound_redacted_text(prompt, effective_profile, custom_rules):
        raise ValidationDomainError("最终诊断提示词仍含敏感信息，请检查脱敏词典后重试")
    return prompt


def _context_rules(resume: ResumeRenderDTO) -> list[CustomRedactionRuleDTO]:
    """从本地原文提取临时遮盖词，避免条目索引重新引入已经脱敏的姓名或标识。"""
    raw = render_resume_markdown(resume)
    rules: dict[str, CustomRedactionRuleDTO] = {}
    for name, pattern, placeholder in BUILTIN_REGEX_SPECS.values():
        regex = re.compile(pattern)
        if not regex.groups:
            continue
        for hit in regex.finditer(raw):
            for value in hit.groups():
                if value and value.strip() not in placeholder:
                    rules[value.strip()] = CustomRedactionRuleDTO(
                        name=name, pattern=value.strip(), replacement=placeholder
                    )
    return list(rules.values())


def _classify_matches(
    matches: list[MatchedRequirementOut], gaps: list[TrueGapItemOut]
) -> None:
    """统一处理本次与历史报告；本地旧格式 [技能] 引用整句，仅方括号内为命中项。"""
    missing = {gap.skill_or_requirement.strip() for gap in gaps}
    for gap in gaps:
        missing.update(extract_skills(gap.skill_or_requirement))
    for item in matches:
        legacy = re.fullmatch(r"\[([^\]]+)\]\s+(.+)", item.requirement, re.DOTALL)
        if legacy and ("已体现" in item.evidence or "已覆盖技能" in item.evidence):
            item.requirement = legacy.group(1)
            item.evidence += f"。岗位原话：{legacy.group(2)}"
        conflict = any(contains_term(item.requirement, skill) for skill in missing)
        if conflict or re.search(
            r"部分(?:匹配|符合|满足|覆盖)|未(?:体现|提及|在简历中出现)", item.evidence
        ):
            item.status = "partial"


class GapAnalysisService:
    """M8 双门禁隐私脱敏 AI 岗位差距诊断与客观画像服务。"""

    def __init__(
        self,
        db: Session,
        llm_client: OpenAICompatibleClient | None = None,
    ) -> None:
        self._db = db
        self._llm = llm_client or OpenAICompatibleClient()

    def run_gap_analysis(
        self,
        job_id: int,
        req: GapAnalysisRequest,
        api_key: str = "",
    ) -> GapAnalysisOut:
        """执行双门禁脱敏岗位差距诊断（Layer 1 本地确定性 + 可选 Layer 2 OpenAI 兼容增强）。"""
        job = JobService(self._db).get_job(job_id)
        profile = ProfileService(self._db).get_profile()
        enabled_rules = RedactionRuleService(self._db).list_rules(enabled_only=True)
        all_experiences = ExperienceService(self._db).list_experiences()
        if req.resume_id is not None:
            resume_dto = ResumeService(self._db).build_render_dto(req.resume_id)
            linked_resume_id: int | None = resume_dto.resume_id
        else:
            resume_dto = self._build_synthetic_dto_from_pool(profile, all_experiences)
            linked_resume_id = None

        # 后端第二道 PII 审计门禁：显式 PII + 内置正则 + 启用中的自定义词典规则联合拦截
        combined_outbound = f"{req.redacted_resume_markdown}\n{req.redacted_pool_summary}"
        residuals = audit_outbound_redacted_text(
            combined_outbound, profile, custom_rules=enabled_rules
        )
        if residuals:
            raise ValidationDomainError(
                "后端二次隐私审计拦截：待分析文本仍含未脱敏敏感信息（"
                f"{'、'.join(residuals)}），请先完成本地脱敏并核查残留后再提交"
            )

        # Layer 1：确定性本地三层缺口引擎（已匹配 / 母库漏选 / 表达缺口 / 真实缺口）
        layer1 = self._run_deterministic_layer(
            job=job,
            resume_dto=resume_dto,
            redacted_resume=req.redacted_resume_markdown,
            all_experiences=all_experiences,
        )

        resume_items_brief = self._build_items_index(resume_dto)
        prompt_fallback = _build_redacted_gap_prompt(
            job=job,
            redacted_resume=req.redacted_resume_markdown,
            redacted_pool_summary=req.redacted_pool_summary,
            local_summary=layer1["summary"],
            missing_skills=[g.skill_or_requirement for g in layer1["true_gaps"]],
            resume_items_brief=resume_items_brief,
            profile=profile,
            custom_rules=[*enabled_rules, *_context_rules(resume_dto)],
        )

        # Layer 2：可选接入 OpenAI 兼容模型 / 本地 Ollama 深度增强（支持优雅降级）
        mode = "local_rules"
        llm_model = ""
        fallback_notice = ""
        matched_reqs: list[MatchedRequirementOut] = layer1["matched_requirements"]
        pool_missing: list[PoolMissingItemOut] = layer1["pool_missing_items"]
        override_sugs: list[OverrideSuggestionOut] = layer1["override_suggestions"]
        true_gaps: list[TrueGapItemOut] = layer1["true_gaps"]
        action_plan: list[ActionPlanStepOut] = layer1["action_plan"]
        summary: str = layer1["summary"]
        match_score: int = layer1["match_score"]

        if req.use_llm:
            config = req.llm_config or LlmClientConfig()
            effective_key = (api_key or os.environ.get("RW_LLM_API_KEY", "")).strip()
            if not effective_key and not is_local_llm_endpoint(config.base_url):
                fallback_notice = (
                    "未提供云端大模型 API Key，已自动降级为本地确定性规则引擎，"
                    "可复制下方已脱敏 Prompt 到外部 AI 使用。"
                )
            else:
                try:
                    llm_raw = self._llm.complete_json(
                        config=config,
                        api_key=effective_key,
                        system_prompt=GAP_SYSTEM_PROMPT,
                        user_prompt=prompt_fallback,
                    )
                    merged = self._merge_llm_output(
                        llm_raw=llm_raw,
                        resume_dto=resume_dto,
                        fallback_summary=summary,
                        fallback_matched=matched_reqs,
                        fallback_overrides=override_sugs,
                        fallback_gaps=true_gaps,
                        fallback_plan=action_plan,
                    )
                    mode = "llm_enhanced"
                    llm_model = config.model
                    summary = merged["summary"]
                    matched_reqs = merged["matched_requirements"]
                    override_sugs = merged["override_suggestions"]
                    true_gaps = merged["true_gaps"]
                    action_plan = merged["action_plan"]
                except Exception as exc:
                    fallback_notice = (
                        f"外部/本地模型调用失败（{exc}），已自动降级为本地规则诊断结果。"
                    )

        _classify_matches(matched_reqs, true_gaps)
        entity = GapAnalysis(
            job_id=job.id,
            resume_id=linked_resume_id,
            mode=mode,
            llm_model=llm_model,
            match_score=match_score,
            summary=summary,
            matched_requirements_json=json.dumps(
                [item.model_dump() for item in matched_reqs], ensure_ascii=False
            ),
            pool_missing_items_json=json.dumps(
                [item.model_dump() for item in pool_missing], ensure_ascii=False
            ),
            override_suggestions_json=json.dumps(
                [item.model_dump() for item in override_sugs], ensure_ascii=False
            ),
            true_gaps_json=json.dumps(
                [item.model_dump() for item in true_gaps], ensure_ascii=False
            ),
            action_plan_json=json.dumps(
                [item.model_dump() for item in action_plan], ensure_ascii=False
            ),
            redacted_prompt_fallback=prompt_fallback,
        )
        self._db.add(entity)
        # 同步回写岗位匹配度与默认绑定简历，形成闭环
        job.match_score = match_score
        if job.linked_resume_id is None and linked_resume_id is not None:
            job.linked_resume_id = linked_resume_id
        self._db.commit()
        self._db.refresh(entity)
        return self._to_dto(entity, fallback_notice=fallback_notice)

    def list_gap_analyses(self, job_id: int) -> list[GapAnalysisOut]:
        """按时间倒序返回某岗位的历史差距诊断报告。"""
        JobService(self._db).get_job(job_id)
        rows = self._db.scalars(
            select(GapAnalysis)
            .where(GapAnalysis.job_id == job_id)
            .order_by(desc(GapAnalysis.created_at), desc(GapAnalysis.id))
        ).all()
        profile = ProfileService(self._db).get_profile()
        rules = RedactionRuleService(self._db).list_rules(enabled_only=True)
        if not rows:
            return []
        pool = ExperienceService(self._db).list_experiences()
        rules = [*rules, *_context_rules(self._build_synthetic_dto_from_pool(profile, pool))]
        reports = [self._to_dto(row) for row in rows]
        # 旧报告只在读取时重新清洗，不覆盖历史原件。
        for report in reports:
            prompt = _scrub_text_for_outbound(report.redacted_prompt_fallback, profile, rules)
            report.redacted_prompt_fallback = (
                "" if audit_outbound_redacted_text(prompt, profile, rules) else prompt
            )
        return reports

    def compute_profile_readiness(self, resume_id: int | None = None) -> ProfileReadinessOut:
        """计算零主观打分、100% 可核对数据来源的客观画像指标（任务四 + 任务五局限性）。"""
        today_str = datetime.now(timezone.utc).date().isoformat()
        experiences = ExperienceService(self._db).list_experiences()
        jobs = self._db.scalars(select(JobPosting).order_by(desc(JobPosting.match_score))).all()
        latest_reports = self._latest_gap_report_per_job()

        # 汇总候选人真实技能集合（来自母库或指定简历）
        candidate_text_parts = [
            f"{e.title} {e.role} {e.content_md} {' '.join(e.tags)}" for e in experiences
        ]
        if resume_id is not None:
            try:
                rdto = ResumeService(self._db).build_render_dto(resume_id)
                for items in rdto.sections.values():
                    for item in items:
                        candidate_text_parts.append(
                            f"{item.display_title} {item.display_content_md} {' '.join(item.tags)}"
                        )
            except EntityNotFoundError:
                pass
        candidate_skills = {s.lower() for s in extract_skills("\n".join(candidate_text_parts))}
        for exp in experiences:
            for tag in exp.tags:
                candidate_skills.add(tag.strip().lower())

        # 指标 1：目标岗位技能关键词覆盖率
        jd_skill_set: set[str] = set()
        for job in jobs:
            for sk in json.loads(job.extracted_skills_json):
                jd_skill_set.add(sk)
        covered_skills = [sk for sk in jd_skill_set if sk.lower() in candidate_skills]
        skill_cov = round(100 * len(covered_skills) / len(jd_skill_set)) if jd_skill_set else 0

        # 指标 2：已诊断岗位核心要求具备占比
        total_req_hits = 0
        total_req_all = 0
        for rep in latest_reports.values():
            report = self._to_dto(rep)
            total_req_hits += sum(m.status == "matched" for m in report.matched_requirements)
            total_req_all += len(report.matched_requirements) + len(report.true_gaps)
        req_ratio = round(100 * total_req_hits / total_req_all) if total_req_all > 0 else 0

        # 指标 3：有效项目/实习/科研经历沉淀数量（近 12 个月 + 累计）
        substantive_cats = {"project", "internship", "research"}
        substantive_exps = [e for e in experiences if e.category.value in substantive_cats]
        recent_cutoff = f"{date.today().year - 1:04d}-{date.today().month:02d}"
        recent_count = sum(
            1 for e in substantive_exps if e.is_current or e.start_date >= recent_cutoff
        )
        exp_target = 6

        # 指标 4：岗位定向定制与诊断完成率
        active_jobs = [j for j in jobs if j.status != "archived"]
        tailored_count = sum(
            1
            for j in active_jobs
            if j.id in latest_reports and (j.linked_resume_id is not None or j.status == "tailored")
        )
        tailor_ratio = round(100 * tailored_count / len(active_jobs)) if active_jobs else 0

        metrics = [
            ObjectiveMetricOut(
                id="jd_skill_coverage",
                name="目标岗位技能关键词覆盖率",
                value=float(skill_cov),
                target=80.0,
                unit="%",
                ratio_percent=min(100, round(100 * skill_cov / 80)) if skill_cov else 0,
                data_source=(
                    f"SQLite job_postings ({len(jobs)} 条岗位抽取技能词) vs experiences 母库"
                ),
                as_of_date=today_str,
                detail=f"已覆盖 {len(covered_skills)} / {len(jd_skill_set)} 项去重岗位技能关键词",
            ),
            ObjectiveMetricOut(
                id="requirement_hit_ratio",
                name="岗位核心要求具备项占比",
                value=float(req_ratio),
                target=75.0,
                unit="%",
                ratio_percent=min(100, round(100 * req_ratio / 75)) if req_ratio else 0,
                data_source=f"SQLite gap_analyses（{len(latest_reports)} 份最新差距诊断原话核对）",
                as_of_date=today_str,
                detail=f"累计逐条命中 {total_req_hits} / {total_req_all} 项岗位要求",
            ),
            ObjectiveMetricOut(
                id="experience_output",
                name="有效项目/实习/科研沉淀数",
                value=float(len(substantive_exps)),
                target=float(exp_target),
                unit="项",
                ratio_percent=min(100, round(100 * len(substantive_exps) / exp_target)),
                data_source="SQLite experiences 表（project / internship / research 记录）",
                as_of_date=today_str,
                detail=(
                    f"累计 {len(substantive_exps)} 项有效实践，"
                    f"其中近 12 个月活跃 {recent_count} 项"
                ),
            ),
            ObjectiveMetricOut(
                id="job_tailoring_progress",
                name="目标岗位定向诊断就绪度",
                value=float(tailor_ratio),
                target=100.0,
                unit="%",
                ratio_percent=min(100, tailor_ratio),
                data_source=(
                    f"SQLite job_postings（{len(active_jobs)} 条活跃岗位绑定简历与诊断状态）"
                ),
                as_of_date=today_str,
                detail=f"已完成定向绑定与差距诊断 {tailored_count} / {len(active_jobs)} 条活跃岗位",
            ),
        ]

        next_actions = self._derive_concrete_actions(
            jobs=active_jobs,
            latest_reports=latest_reports,
            substantive_count=len(substantive_exps),
        )

        return ProfileReadinessOut(
            as_of_date=today_str,
            metrics=metrics,
            next_actions=next_actions,
            limitations=TOOL_LIMITATIONS,
        )

    # ------------------------------------------------------------------
    # 内部计算方法
    # ------------------------------------------------------------------

    def _run_deterministic_layer(
        self,
        job: JobPosting,
        resume_dto: ResumeRenderDTO,
        redacted_resume: str,
        all_experiences: list[Any],
    ) -> dict[str, Any]:
        jd_skills = json.loads(job.extracted_skills_json) or extract_skills(
            f"{job.title}\n{job.jd_text}"
        )
        jd_entries = _split_jd_requirements_with_section(job.jd_text)
        jd_lines = [line for line, _ in jd_entries]

        resume_items = [
            item
            for cat in resume_dto.section_order
            for item in resume_dto.sections.get(cat, [])
        ]
        selected_ids = {item.experience_id for item in resume_items}

        resume_corpus = redacted_resume.lower()
        for item in resume_items:
            resume_corpus += (
                f"\n{item.display_title} {item.display_content_md} {' '.join(item.tags)}".lower()
            )

        matched_requirements: list[MatchedRequirementOut] = []
        missing_in_resume: list[str] = []

        for skill in jd_skills:
            if contains_term(resume_corpus, skill):
                quote = _find_best_jd_quote(skill, jd_lines, job.title)
                evidence_titles = [
                    item.display_title
                    for item in resume_items
                    if contains_term(
                        f"{item.display_title} {item.display_content_md} {' '.join(item.tags)}",
                        skill,
                    )
                ]
                evidence = (
                    f"当前简历条目「{'、'.join(evidence_titles[:2])}」已体现 {skill}"
                    if evidence_titles
                    else f"当前脱敏简历正文已覆盖技能 {skill}"
                )
                matched_requirements.append(
                    MatchedRequirementOut(
                        requirement=skill, evidence=f"{evidence}。岗位原话：{quote}"
                    )
                )
            else:
                missing_in_resume.append(skill)

        # 1. 选材缺口（假缺口）：母库里有、但当前简历漏选的经历
        pool_missing_items: list[PoolMissingItemOut] = []
        skills_covered_by_pool: set[str] = set()
        for exp in all_experiences:
            if exp.id in selected_ids:
                continue
            exp_text = (
                f"{exp.title} {exp.organization} {exp.role} "
                f"{exp.content_md} {' '.join(exp.tags)}"
            ).lower()
            hits = [sk for sk in missing_in_resume if contains_term(exp_text, sk)]
            if hits:
                skills_covered_by_pool.update(h.lower() for h in hits)
                pool_missing_items.append(
                    PoolMissingItemOut(
                        experience_id=exp.id,
                        title=exp.title,
                        category=exp.category.value,
                        matched_skills=hits,
                        reason=(
                            f"母库该经历直接覆盖岗位要求 {', '.join(hits)}，"
                            "但未加入当前简历版本"
                        ),
                    )
                )

        # 2. 真实能力缺口（连母库也没有的技能/要求）
        true_gaps: list[TrueGapItemOut] = []
        for skill in missing_in_resume:
            if skill.lower() in skills_covered_by_pool:
                continue
            quote, in_preferred_section = _find_best_jd_quote_with_section(
                skill, jd_entries, job.title
            )
            is_preferred = in_preferred_section or bool(PREFERRED_HINT_RE.search(quote))
            priority = "P1" if is_preferred else "P0"
            duration, advice = SKILL_STUDY_PLANS.get(
                skill,
                (
                    "1-2周",
                    (
                        f"结合岗位原话完成包含 {skill} 的可验证微项目或实验报告，"
                        "沉淀量化指标后写入母库。"
                    ),
                ),
            )
            true_gaps.append(
                TrueGapItemOut(
                    priority=priority,  # type: ignore[arg-type]
                    skill_or_requirement=skill,
                    jd_quote=quote,
                    status="missing",
                    estimated_duration=duration,
                    action_advice=advice,
                )
            )

        # 按 P0 优先排序
        true_gaps.sort(key=lambda g: 0 if g.priority == "P0" else 1)

        # 3. 表达缺口（覆写建议）：找出当前简历中缺少量化指标或未紧扣岗位关键词的项目/实习条目
        override_suggestions: list[OverrideSuggestionOut] = []
        target_keywords = [sk for sk in jd_skills[:5]]
        for item in resume_items:
            if item.category.value not in {"project", "internship", "research"}:
                continue
            body = item.display_content_md.strip()
            has_metric = bool(QUANTIFIED_RE.search(body))
            hit_kw = [sk for sk in target_keywords if contains_term(body, sk)]
            if not has_metric or len(hit_kw) < 2:
                focus_kw = " / ".join(target_keywords[:3]) if target_keywords else job.job_category
                jd_quote = jd_lines[0][:160] if jd_lines else f"目标岗位：{job.title}"
                suggestion_lines = [line for line in body.splitlines() if line.strip()]
                suggestion_lines.append(
                    f"- [针对「{job.title}」定向强化] 补充你在该经历中涉及 {focus_kw} "
                    "的具体职责、技术选型理由与可量化结果（如吞吐/耗时/覆盖率）。"
                )
                override_suggestions.append(
                    OverrideSuggestionOut(
                        experience_id=item.experience_id,
                        current_title=item.display_title,
                        jd_quote=jd_quote,
                        reason=(
                            "正文缺少量化成果或对岗位核心词呼应不足，"
                            "建议通过单版本局部覆写对齐 JD 话术"
                        ),
                        suggested_content_md="\n".join(suggestion_lines),
                    )
                )
                if len(override_suggestions) >= 2:
                    break

        # 4. 补齐行动计划（P0 -> P1）
        action_plan: list[ActionPlanStepOut] = []
        step_idx = 1
        if pool_missing_items:
            action_plan.append(
                ActionPlanStepOut(
                    step=step_idx,
                    priority="P0",
                    title=f"从母库补选 {len(pool_missing_items)} 条高相关经历至当前简历",
                    estimated_duration="10分钟",
                    deliverable=f"将「{pool_missing_items[0].title}」等条目加入《{resume_dto.resume_title}》",
                )
            )
            step_idx += 1
        if override_suggestions:
            action_plan.append(
                ActionPlanStepOut(
                    step=step_idx,
                    priority="P0",
                    title="通过单版本局部覆写对齐岗位原话与量化指标",
                    estimated_duration="1-2小时",
                    deliverable=f"完成《{override_suggestions[0].current_title}》定向改写且不污染母库",
                )
            )
            step_idx += 1
        for gap in true_gaps[:4]:
            action_plan.append(
                ActionPlanStepOut(
                    step=step_idx,
                    priority=gap.priority,
                    title=f"补齐能力缺口：{gap.skill_or_requirement}",
                    estimated_duration=gap.estimated_duration,
                    deliverable=gap.action_advice,
                )
            )
            step_idx += 1

        total_skills = max(1, len(jd_skills))
        raw_ratio = len(matched_requirements) / total_skills
        pool_bonus = 0.1 * min(1.0, len(pool_missing_items) / total_skills)
        match_score = max(10, min(98, round(100 * (raw_ratio + pool_bonus))))

        p0_count = sum(1 for g in true_gaps if g.priority == "P0")
        summary = (
            f"对照《{job.title}》共抽取 {len(jd_skills)} 项核心技能："
            f"当前简历已命中 {len(matched_requirements)} 项，"
            f"母库漏选可立补 {len(pool_missing_items)} 条经历，"
            f"真实待补齐缺口 {len(true_gaps)} 项（其中 P0 必备 {p0_count} 项）。"
        )

        return {
            "match_score": match_score,
            "summary": summary,
            "matched_requirements": matched_requirements,
            "pool_missing_items": pool_missing_items,
            "override_suggestions": override_suggestions,
            "true_gaps": true_gaps,
            "action_plan": action_plan,
        }

    @staticmethod
    def _build_synthetic_dto_from_pool(
        profile: ProfileDTO, all_experiences: list[Any]
    ) -> ResumeRenderDTO:
        """无需手工拖拽简历版本时，直接基于全部经历档案构建只读视图用于差距诊断。"""
        order = list(ExperienceCategory)
        sections: dict[ExperienceCategory, list[MergedResumeItemOut]] = {cat: [] for cat in order}
        for idx, exp in enumerate(all_experiences):
            sections[exp.category].append(
                MergedResumeItemOut(
                    item_id=exp.id,
                    experience_id=exp.id,
                    category=exp.category,
                    sort_order=idx,
                    display_title=exp.title,
                    display_content_md=exp.content_md,
                    override_title=None,
                    override_content_md=None,
                    organization=exp.organization,
                    role=exp.role,
                    start_date=exp.start_date,
                    end_date=exp.end_date,
                    is_current=exp.is_current,
                    tags=exp.tags,
                    is_overridden=False,
                )
            )
        return ResumeRenderDTO(
            resume_id=0,
            resume_title="我的经历档案",
            job_category="个人求职",
            template_id="capsule",
            profile=profile,
            section_order=order,
            sections=sections,
        )

    @staticmethod
    def _build_items_index(resume_dto: ResumeRenderDTO) -> str:
        """保留条目上下文，在拼接最终提示词时跨字段统一脱敏。"""
        lines: list[str] = []
        for cat in resume_dto.section_order:
            for item in resume_dto.sections.get(cat, []):
                lines.append(
                    f"- experience_id={item.experience_id} | category={cat.value} | "
                    f"title={item.display_title}"
                )
        return "\n".join(lines)

    @staticmethod
    def _merge_llm_output(
        llm_raw: dict[str, Any],
        resume_dto: ResumeRenderDTO,
        fallback_summary: str,
        fallback_matched: list[MatchedRequirementOut],
        fallback_overrides: list[OverrideSuggestionOut],
        fallback_gaps: list[TrueGapItemOut],
        fallback_plan: list[ActionPlanStepOut],
    ) -> dict[str, Any]:
        valid_exp_ids = {
            item.experience_id
            for items in resume_dto.sections.values()
            for item in items
        }

        summary = str(llm_raw.get("summary") or "").strip() or fallback_summary

        matched = fallback_matched
        raw_matched = llm_raw.get("matched_requirements")
        if isinstance(raw_matched, list) and raw_matched:
            parsed_m = [
                MatchedRequirementOut.model_validate(item)
                for item in raw_matched
                if isinstance(item, dict) and item.get("requirement")
            ]
            if parsed_m:
                matched = parsed_m

        overrides = fallback_overrides
        raw_overrides = llm_raw.get("override_suggestions")
        if isinstance(raw_overrides, list) and raw_overrides:
            parsed_o = []
            for item in raw_overrides:
                if isinstance(item, dict) and item.get("experience_id") in valid_exp_ids:
                    parsed_o.append(OverrideSuggestionOut.model_validate(item))
            if parsed_o:
                overrides = parsed_o

        gaps = fallback_gaps
        if isinstance(llm_raw.get("true_gaps"), list) and llm_raw["true_gaps"]:
            parsed_g = [
                TrueGapItemOut.model_validate(item)
                for item in llm_raw["true_gaps"]
                if isinstance(item, dict) and item.get("skill_or_requirement")
            ]
            if parsed_g:
                gaps = parsed_g

        plan = fallback_plan
        if isinstance(llm_raw.get("action_plan"), list) and llm_raw["action_plan"]:
            parsed_p = [
                ActionPlanStepOut.model_validate(item)
                for item in llm_raw["action_plan"]
                if isinstance(item, dict) and item.get("title")
            ]
            if parsed_p:
                plan = parsed_p

        return {
            "summary": summary,
            "matched_requirements": matched,
            "override_suggestions": overrides,
            "true_gaps": gaps,
            "action_plan": plan,
        }

    def _latest_gap_report_per_job(self) -> dict[int, GapAnalysis]:
        rows = self._db.scalars(
            select(GapAnalysis).order_by(desc(GapAnalysis.created_at), desc(GapAnalysis.id))
        ).all()
        latest: dict[int, GapAnalysis] = {}
        for row in rows:
            if row.job_id not in latest:
                latest[row.job_id] = row
        return latest

    @staticmethod
    def _derive_concrete_actions(
        jobs: list[JobPosting],
        latest_reports: dict[int, GapAnalysis],
        substantive_count: int,
    ) -> list[ReadinessActionOut]:
        actions: list[ReadinessActionOut] = []
        if not jobs:
            actions.append(
                ReadinessActionOut(
                    priority="P0",
                    title="先采集或粘贴导入至少 3 条目标岗位 JD",
                    basis="当前岗位池为空，无法计算真实技能覆盖率与差距清单。",
                )
            )
            return actions

        unanalyzed = [j for j in jobs if j.id not in latest_reports]
        if unanalyzed:
            actions.append(
                ReadinessActionOut(
                    priority="P0",
                    title=f"对高匹配岗位《{unanalyzed[0].title}》运行一次本地脱敏差距诊断",
                    basis=f"当前仍有 {len(unanalyzed)} 条活跃岗位尚未形成逐条原话缺口核对记录。",
                )
            )

        for job in jobs:
            rep = latest_reports.get(job.id)
            if rep is None:
                continue
            pool_items = json.loads(rep.pool_missing_items_json)
            if pool_items:
                matched_str = ", ".join(pool_items[0].get("matched_skills", []))
                actions.append(
                    ReadinessActionOut(
                        priority="P0",
                        title=f"将母库经历「{pool_items[0]['title']}」加入《{job.title}》对应简历",
                        basis=f"该经历直接命中 {matched_str}，属于立即可补的选材缺口。",
                    )
                )
                break

        for job in jobs:
            rep = latest_reports.get(job.id)
            if rep is None:
                continue
            gaps = json.loads(rep.true_gaps_json)
            p0_gaps = [g for g in gaps if g.get("priority") == "P0"]
            if p0_gaps:
                first_gap = p0_gaps[0]
                dur = first_gap.get("estimated_duration", "1-2周")
                skill_name = first_gap["skill_or_requirement"]
                quote_snippet = first_gap.get("jd_quote", "")[:80]
                actions.append(
                    ReadinessActionOut(
                        priority="P0",
                        title=f"在 {dur} 内补齐 P0 技能：{skill_name}",
                        basis=f"源自岗位《{job.title}》原话要求：{quote_snippet}",
                    )
                )
                break

        if substantive_count < 4:
            actions.append(
                ReadinessActionOut(
                    priority="P1",
                    title="在经历母库中补充至少 1 条带量化指标的课程设计或开源项目",
                    basis=(
                        f"当前母库有效项目/实习/科研条数为 {substantive_count}，"
                        "建议达到 4~6 项以支撑多岗位定制。"
                    ),
                )
            )

        return actions[:4]

    @staticmethod
    def _to_dto(entity: GapAnalysis, fallback_notice: str = "") -> GapAnalysisOut:
        report = GapAnalysisOut(
            id=entity.id,
            job_id=entity.job_id,
            resume_id=entity.resume_id,
            mode=entity.mode,  # type: ignore[arg-type]
            llm_model=entity.llm_model,
            llm_fallback_notice=fallback_notice,
            match_score=entity.match_score,
            summary=entity.summary,
            matched_requirements=[
                MatchedRequirementOut.model_validate(item)
                for item in json.loads(entity.matched_requirements_json)
            ],
            pool_missing_items=[
                PoolMissingItemOut.model_validate(item)
                for item in json.loads(entity.pool_missing_items_json)
            ],
            override_suggestions=[
                OverrideSuggestionOut.model_validate(item)
                for item in json.loads(entity.override_suggestions_json)
            ],
            true_gaps=[
                TrueGapItemOut.model_validate(item)
                for item in json.loads(entity.true_gaps_json)
            ],
            action_plan=[
                ActionPlanStepOut.model_validate(item)
                for item in json.loads(entity.action_plan_json)
            ],
            redacted_prompt_fallback=entity.redacted_prompt_fallback,
            created_at=entity.created_at.isoformat() if entity.created_at else "",
        )
        _classify_matches(report.matched_requirements, report.true_gaps)
        return report
