"""M6 核心模块：本地隐私脱敏策略管道（策略模式 + 责任链）。

严格对齐实验 5 UML 类图实现：
- 抽象基类 RedactionRuleStrategy；
- 三个继承子类：ProfilePiiRule、BuiltinRegexRule、CustomDictRule；
- 聚合管道类 LocalRedactionPipeline（区间合并去重，防嵌套二次替换，支持 AI Prompt 拼接）。
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.dto import (
    CATEGORY_DISPLAY_NAMES,
    CustomRedactionRuleDTO,
    ProfileDTO,
    RedactionMatchOut,
    RedactionResultOut,
    ResumeRenderDTO,
)

AI_PROMPT_PRESETS: dict[str, str] = {
    "star_polish": (
        "你是一位资深技术面试官。以下是一份已完成隐私脱敏的个人简历，请在不杜撰指标的前提下，"
        "基于 STAR 法则指出表述薄弱的经历条目，并给出更聚焦量化成果与技术深度的改写建议：\n\n"
    ),
    "jd_match": (
        "你是一位职业规划顾问。以下是一份已完成隐私脱敏的目标岗位简历，请评估其与目标岗位"
        "的核心能力匹配度，列出最值得强化的 3 个亮点与 3 处待补齐短板：\n\n"
    ),
    "security_audit": (
        "你是一位网络安全技术专家。请审阅以下脱敏简历，评估其中安全项目描述的专业深度、"
        "攻防/架构细节表达是否清晰，并给出针对网安研发岗位的优化建议：\n\n"
    ),
    "concise_one_page": (
        "你是一位简历排版与表达精简专家。以下脱敏简历略超出 A4 单页篇幅，请在保留核心量化数据"
        "的前提下，指出可压缩或合并的冗余表述，帮助将整体篇幅控制在标准一页内：\n\n"
    ),
}

BUILTIN_REGEX_SPECS: dict[str, tuple[str, str, str]] = {
    "phone": ("内置-手机号", r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)", "[手机号]"),
    "email": (
        "内置-电子邮箱",
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "[电子邮箱]",
    ),
    "id_card": (
        "内置-身份证号",
        r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)",
        "[身份证号]",
    ),
    "url": (
        "内置-个人链接",
        r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+(?<![.,;:!?)])",
        "[个人链接]",
    ),
}


@dataclass(frozen=True)
class RawSpanMatch:
    """脱敏扫描阶段的原始命中区间。"""

    rule_name: str
    original: str
    replacement: str
    start: int
    end: int
    priority: int


class RedactionRuleStrategy(ABC):
    """脱敏规则抽象策略基类（对应实验 5 <<abstract>> RedactionRuleStrategy）。"""

    def __init__(self, rule_name: str, enabled: bool = True, priority: int = 100) -> None:
        self.rule_name = rule_name
        self.enabled = enabled
        self.priority = priority

    def is_enabled(self) -> bool:
        """返回当前规则是否启用。"""
        return self.enabled

    @abstractmethod
    def scan(self, text: str) -> list[RawSpanMatch]:
        """扫描输入文本并返回所有命中的敏感区间。"""


class ProfilePiiRule(RedactionRuleStrategy):
    """显式个人信息脱敏策略（自动替换基础信息中的姓名、手机号、邮箱与个人链接）。"""

    def __init__(self, profile: ProfileDTO, enabled: bool = True) -> None:
        super().__init__(rule_name="基础信息显式PII", enabled=enabled, priority=10)
        self._pairs: list[tuple[str, str, str]] = []
        if profile.name.strip():
            self._pairs.append(("基础信息-姓名", profile.name.strip(), "[候选人姓名]"))
        if profile.phone.strip():
            self._pairs.append(("基础信息-手机号", profile.phone.strip(), "[手机号]"))
        if profile.email.strip():
            self._pairs.append(("基础信息-邮箱", profile.email.strip(), "[电子邮箱]"))
        for link in profile.links:
            if link.url.strip():
                self._pairs.append(("基础信息-主页链接", link.url.strip(), "[个人链接]"))

        # 按原词长度降序排列，避免短词抢先截断长词
        self._pairs.sort(key=lambda item: len(item[1]), reverse=True)

    def scan(self, text: str) -> list[RawSpanMatch]:
        """按字面量转义后全局扫描显式个人信息。"""
        matches: list[RawSpanMatch] = []
        for sub_name, literal, placeholder in self._pairs:
            pattern = re.compile(re.escape(literal))
            for hit in pattern.finditer(text):
                matches.append(
                    RawSpanMatch(
                        rule_name=sub_name,
                        original=hit.group(0),
                        replacement=placeholder,
                        start=hit.start(),
                        end=hit.end(),
                        priority=self.priority,
                    )
                )
        return matches


class BuiltinRegexRule(RedactionRuleStrategy):
    """内置正则脱敏策略（手机号、邮箱、身份证号、URL）。"""

    def __init__(self, regex_type: str, enabled: bool = True) -> None:
        if regex_type not in BUILTIN_REGEX_SPECS:
            raise ValueError(f"不支持的内置脱敏规则类型：{regex_type}")
        display_name, raw_pattern, placeholder = BUILTIN_REGEX_SPECS[regex_type]
        super().__init__(rule_name=display_name, enabled=enabled, priority=20)
        self._compiled = re.compile(raw_pattern)
        self._placeholder = placeholder

    def scan(self, text: str) -> list[RawSpanMatch]:
        """执行内置正则表达式全局扫描。"""
        return [
            RawSpanMatch(
                rule_name=self.rule_name,
                original=hit.group(0),
                replacement=self._placeholder,
                start=hit.start(),
                end=hit.end(),
                priority=self.priority,
            )
            for hit in self._compiled.finditer(text)
        ]


class CustomDictRule(RedactionRuleStrategy):
    """用户自定义词典与社区正则包策略（支持精确匹配与正则匹配）。"""

    def __init__(self, rule: CustomRedactionRuleDTO) -> None:
        # 精确词典优先级略高于通用正则，且按词长优先
        priority = 30 if rule.match_type == "exact" else 40
        super().__init__(rule_name=f"自定义-{rule.name}", enabled=rule.enabled, priority=priority)
        self._rule = rule
        raw = re.escape(rule.pattern) if rule.match_type == "exact" else rule.pattern
        self._compiled = re.compile(raw)

    def scan(self, text: str) -> list[RawSpanMatch]:
        """执行自定义规则扫描，忽略零宽匹配防止死循环。"""
        hits: list[RawSpanMatch] = []
        for hit in self._compiled.finditer(text):
            if hit.start() == hit.end():
                continue
            hits.append(
                RawSpanMatch(
                    rule_name=self.rule_name,
                    original=hit.group(0),
                    replacement=self._rule.replacement,
                    start=hit.start(),
                    end=hit.end(),
                    priority=self.priority,
                )
            )
        return hits


def render_resume_markdown(dto: ResumeRenderDTO) -> str:
    """将标准化 ResumeRenderDTO 组装为结构化明文 Markdown。"""
    lines: list[str] = [
        f"# {dto.profile.name or '个人简历'}（{dto.job_category}）",
        "",
    ]

    contact_parts = [
        part
        for part in [dto.profile.phone, dto.profile.email, dto.profile.location]
        if part.strip()
    ]
    for link in dto.profile.links:
        contact_parts.append(f"{link.label}: {link.url}")
    if contact_parts:
        lines.append(" | ".join(contact_parts))
        lines.append("")

    if dto.profile.summary.strip():
        lines.extend(["## 个人简介", dto.profile.summary.strip(), ""])

    for category in dto.section_order:
        items = dto.sections.get(category, [])
        if not items:
            continue
        lines.append(f"## {CATEGORY_DISPLAY_NAMES.get(category, category.value)}")
        lines.append("")
        for item in items:
            end_text = "至今" if item.is_current else (item.end_date or "")
            duration = f"{item.start_date} ~ {end_text}" if end_text else item.start_date
            header_parts = [item.display_title]
            if item.organization:
                header_parts.append(item.organization)
            if item.role:
                header_parts.append(item.role)
            lines.append(f"### {' · '.join(header_parts)}（{duration}）")
            if item.display_content_md.strip():
                lines.append(item.display_content_md.strip())
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def _merge_non_overlapping_matches(candidates: list[RawSpanMatch]) -> list[RawSpanMatch]:
    """按起始位置升序、优先级升序、区间长度降序消解重叠命中，避免嵌套二次替换。"""
    sorted_candidates = sorted(
        candidates,
        key=lambda m: (m.start, m.priority, -(m.end - m.start)),
    )
    accepted: list[RawSpanMatch] = []
    last_end = -1
    for candidate in sorted_candidates:
        if candidate.start >= last_end:
            accepted.append(candidate)
            last_end = candidate.end
    return accepted


class LocalRedactionPipeline:
    """隐私脱敏策略聚合管道（对应实验 5 LocalRedactionPipeline）。"""

    def __init__(self) -> None:
        self._strategies: list[RedactionRuleStrategy] = []

    def register_strategy(self, strategy: RedactionRuleStrategy) -> None:
        """向管道动态注册一条脱敏规则策略。"""
        self._strategies.append(strategy)

    @classmethod
    def build_default(
        cls,
        profile: ProfileDTO,
        custom_rules: list[CustomRedactionRuleDTO] | None = None,
    ) -> "LocalRedactionPipeline":
        """工厂方法：组装默认三阶段脱敏策略链（显式 PII → 内置正则 → 自定义词典）。"""
        pipeline = cls()
        pipeline.register_strategy(ProfilePiiRule(profile=profile))
        for regex_type in ("phone", "email", "id_card", "url"):
            pipeline.register_strategy(BuiltinRegexRule(regex_type=regex_type))
        for rule in custom_rules or []:
            pipeline.register_strategy(CustomDictRule(rule=rule))
        return pipeline

    def execute(
        self, dto: ResumeRenderDTO, prompt_preset_id: str | None = None
    ) -> RedactionResultOut:
        """执行完整脱敏流程，返回原文、脱敏稿、命中明细及可选 AI Prompt 载荷。"""
        original_md = render_resume_markdown(dto)
        raw_hits: list[RawSpanMatch] = []

        for strategy in self._strategies:
            if not strategy.is_enabled():
                continue
            try:
                raw_hits.extend(strategy.scan(original_md))
            except re.error:
                # 单条策略异常容错隔离，防止破坏整体脱敏流程
                continue

        selected = _merge_non_overlapping_matches(raw_hits)

        chunks: list[str] = []
        cursor = 0
        match_outs: list[RedactionMatchOut] = []
        for hit in selected:
            chunks.append(original_md[cursor : hit.start])
            chunks.append(hit.replacement)
            cursor = hit.end
            match_outs.append(
                RedactionMatchOut(
                    rule_name=hit.rule_name,
                    original=hit.original,
                    replacement=hit.replacement,
                    start_index=hit.start,
                    end_index=hit.end,
                )
            )
        chunks.append(original_md[cursor:])
        redacted_md = "".join(chunks)

        prefix = AI_PROMPT_PRESETS.get(prompt_preset_id or "", "")
        export_payload = f"{prefix}{redacted_md}"

        return RedactionResultOut(
            original_markdown=original_md,
            redacted_markdown=redacted_md,
            export_payload=export_payload,
            total_hits=len(match_outs),
            matches=match_outs,
            residual_profile_fields=sorted({
                hit.rule_name for hit in ProfilePiiRule(dto.profile).scan(export_payload)
            }),
        )
