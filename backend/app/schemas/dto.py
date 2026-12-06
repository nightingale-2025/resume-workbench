"""模块间数据传输对象（DTO）与 Pydantic v2 参数校验契约。"""

import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

YEAR_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PII_AUDIT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(
        r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)"
    ),
    re.compile(r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+"),
)


def _ensure_non_blank(value: str, field_label: str) -> str:
    """去除首尾空白并拒绝纯空白字符串。"""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label}不能为空白字符")
    return cleaned


class ExperienceCategory(str, Enum):
    """经历素材分类枚举。"""

    EDUCATION = "education"
    INTERNSHIP = "internship"
    PROJECT = "project"
    RESEARCH = "research"
    AWARD = "award"
    SKILL = "skill"


CATEGORY_DISPLAY_NAMES: dict[ExperienceCategory, str] = {
    ExperienceCategory.EDUCATION: "教育背景",
    ExperienceCategory.INTERNSHIP: "实习经历",
    ExperienceCategory.PROJECT: "项目经历",
    ExperienceCategory.RESEARCH: "科研与论文",
    ExperienceCategory.AWARD: "荣誉奖项",
    ExperienceCategory.SKILL: "专业技能",
}


class LinkItem(BaseModel):
    """个人主页/代码仓库链接项。"""

    label: str = Field(min_length=1, max_length=32)
    url: str = Field(min_length=1, max_length=255)

    @field_validator("url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        """校验链接必须以 http:// 或 https:// 开头。"""
        if not value.startswith(("http://", "https://")):
            raise ValueError("链接必须以 http:// 或 https:// 开头")
        return value


class ProfileDTO(BaseModel):
    """个人基础信息读写 DTO。"""

    name: str = Field(default="", max_length=64)
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=128)
    location: str = Field(default="", max_length=64)
    links: list[LinkItem] = Field(default_factory=list, max_length=5)
    summary: str = Field(default="", max_length=1000)
    avatar_data_url: str = Field(default="", max_length=500000)

    @field_validator("avatar_data_url")
    @classmethod
    def validate_avatar_data_url(cls, value: str) -> str:
        """校验头像仅允许为空或安全的 Base64 图片 Data URL（防脚本注入）。"""
        cleaned = value.strip()
        if not cleaned:
            return ""
        allowed_prefixes = (
            "data:image/jpeg;base64,",
            "data:image/png;base64,",
            "data:image/webp;base64,",
        )
        if not cleaned.startswith(allowed_prefixes):
            raise ValueError("证件照仅支持 JPEG / PNG / WebP 图片格式")
        return cleaned


class ExperienceCreate(BaseModel):
    """新增经历母库入参校验 DTO。"""

    category: ExperienceCategory
    title: str = Field(min_length=1, max_length=100)
    organization: str = Field(default="", max_length=100)
    role: str = Field(default="", max_length=80)
    start_date: str
    end_date: str | None = None
    is_current: bool = False
    content_md: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("title")
    @classmethod
    def validate_title_non_blank(cls, value: str) -> str:
        """校验经历标题不得为纯空白字符。"""
        return _ensure_non_blank(value, "经历标题")

    @field_validator("start_date")
    @classmethod
    def validate_start_date(cls, value: str) -> str:
        """校验开始年月格式为 YYYY-MM。"""
        if not YEAR_MONTH_PATTERN.match(value):
            raise ValueError("开始日期必须符合 YYYY-MM 格式")
        return value

    @field_validator("end_date")
    @classmethod
    def validate_end_date(cls, value: str | None) -> str | None:
        """校验结束年月格式（可空）。"""
        if value is not None and value != "" and not YEAR_MONTH_PATTERN.match(value):
            raise ValueError("结束日期必须符合 YYYY-MM 格式")
        return value or None

    @model_validator(mode="after")
    def validate_date_order(self) -> "ExperienceCreate":
        """校验非“至今”状态下结束日期不得早于开始日期。"""
        if self.is_current:
            self.end_date = None
        elif self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        return self


class ExperienceUpdate(ExperienceCreate):
    """编辑经历入参 DTO（沿用完整字段校验）。"""


class ExperienceOut(BaseModel):
    """经历素材出参 DTO。"""

    id: int
    category: ExperienceCategory
    title: str
    organization: str
    role: str
    start_date: str
    end_date: str | None
    is_current: bool
    content_md: str
    tags: list[str]


class ResumeCreate(BaseModel):
    """创建多岗位简历版本入参 DTO。"""

    title: str = Field(min_length=1, max_length=100)
    job_category: str = Field(default="通用", min_length=1, max_length=64)
    template_id: str = Field(default="classic", min_length=1, max_length=32)

    @field_validator("title")
    @classmethod
    def validate_resume_title(cls, value: str) -> str:
        """校验简历名称不得为纯空白字符。"""
        return _ensure_non_blank(value, "简历名称")

    @field_validator("job_category")
    @classmethod
    def validate_job_category(cls, value: str) -> str:
        """校验岗位分类不得为纯空白字符。"""
        return _ensure_non_blank(value, "岗位分类")


class ResumeItemUpsert(BaseModel):
    """简历拖拽编排单条目入参 DTO。"""

    experience_id: int = Field(gt=0)
    sort_order: int = Field(ge=0)
    override_title: str | None = Field(default=None, max_length=100)
    override_content_md: str | None = Field(default=None, max_length=5000)


class ResumeItemsSavePayload(BaseModel):
    """原子保存简历板块顺序与关联明细入参 DTO。"""

    section_order: list[ExperienceCategory] | None = None
    items: list[ResumeItemUpsert] = Field(default_factory=list)


class MergedResumeItemOut(BaseModel):
    """合并母库与单版本局部覆写后的简历条目 DTO。"""

    item_id: int
    experience_id: int
    category: ExperienceCategory
    sort_order: int
    display_title: str
    display_content_md: str
    override_title: str | None = None
    override_content_md: str | None = None
    organization: str
    role: str
    start_date: str
    end_date: str | None
    is_current: bool
    tags: list[str]
    is_overridden: bool


class ResumeRenderDTO(BaseModel):
    """跨模块标准只读简历渲染契约（供模板渲染与脱敏管道消费）。"""

    resume_id: int
    resume_title: str
    job_category: str
    template_id: str
    theme_config: dict = Field(
        default_factory=lambda: {
            "primaryColor": "#1d4ed8",
            "fontSizeScale": "normal",
            "pageMarginMm": 14,
        }
    )
    profile: ProfileDTO
    section_order: list[ExperienceCategory]
    sections: dict[ExperienceCategory, list[MergedResumeItemOut]]


class CustomRedactionRuleDTO(BaseModel):
    """自定义敏感词/正则脱敏规则 DTO。"""

    name: str = Field(min_length=1, max_length=64)
    pattern: str = Field(min_length=1, max_length=255)
    replacement: str = Field(min_length=1, max_length=100)
    match_type: Literal["exact", "regex"] = "exact"
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def validate_rule_name(cls, value: str) -> str:
        """校验规则名称不得为纯空白字符。"""
        return _ensure_non_blank(value, "规则名称")

    @field_validator("pattern")
    @classmethod
    def validate_rule_pattern(cls, value: str) -> str:
        """校验脱敏匹配词条不得为纯空白字符。"""
        if not value.strip():
            raise ValueError("脱敏匹配词条不能为空白字符")
        return value

    @field_validator("replacement")
    @classmethod
    def validate_rule_replacement(cls, value: str) -> str:
        """校验替换占位符不得为纯空白字符。"""
        return _ensure_non_blank(value, "替换占位符")

    @model_validator(mode="after")
    def validate_regex_pattern(self) -> "CustomRedactionRuleDTO":
        """当匹配类型为 regex 时，预编译校验正则语法合法性。"""
        if self.match_type == "regex":
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError(f"非法正则表达式：{exc}") from exc
        return self


class RedactionMatchOut(BaseModel):
    """单次脱敏命中记录。"""

    rule_name: str
    original: str
    replacement: str
    start_index: int
    end_index: int


class RedactionResultOut(BaseModel):
    """脱敏管道标准输出结果 DTO。"""

    original_markdown: str
    redacted_markdown: str
    export_payload: str
    total_hits: int
    matches: list[RedactionMatchOut]
    residual_profile_fields: list[str] = Field(default_factory=list)

    def has_unredacted_pii(self) -> bool:
        """审计脱敏后文本是否仍残留手机号、邮箱、身份证号或个人链接等明文 PII。"""
        return bool(self.residual_profile_fields) or any(
            pattern.search(self.export_payload) for pattern in PII_AUDIT_PATTERNS
        )
