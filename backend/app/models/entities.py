"""数据库 ORM 实体定义（严格对齐实验 5 满足第三范式的物理 E-R 图）。"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

DEFAULT_TEMPLATE_ID = "capsule"
DEFAULT_SECTION_ORDER_JSON = '["education","internship","project","research","award","skill"]'
DEFAULT_THEME_CONFIG_JSON = (
    '{"primaryColor":"#546e8f","fontSizeScale":"normal","pageMarginMm":14,"showPhoto":true}'
)


def _utc_now() -> datetime:
    """返回当前 UTC 时间戳。"""
    return datetime.now(timezone.utc)


class UserProfile(Base):
    """个人基础信息实体（对应表 user_profile）。"""

    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    links_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    avatar_data_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    resumes: Mapped[list["Resume"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    redaction_rules: Mapped[list["RedactionRule"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class Experience(Base):
    """经历素材母库实体（单一事实源 SSOT，对应表 experiences）。"""

    __tablename__ = "experiences"
    __table_args__ = (
        CheckConstraint(
            "category IN ('education','internship','project','research','award','skill')",
            name="ck_experience_category",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    organization: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    start_date: Mapped[str] = mapped_column(String(7), nullable=False)
    end_date: Mapped[str | None] = mapped_column(String(7), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    content_md: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class Resume(Base):
    """多岗位简历版本实体（对应表 resumes）。"""

    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    job_category: Mapped[str] = mapped_column(String(64), nullable=False, default="通用")
    template_id: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DEFAULT_TEMPLATE_ID
    )
    section_order_json: Mapped[str] = mapped_column(
        Text, nullable=False, default=DEFAULT_SECTION_ORDER_JSON
    )
    theme_config_json: Mapped[str] = mapped_column(
        Text, nullable=False, default=DEFAULT_THEME_CONFIG_JSON
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    profile: Mapped["UserProfile"] = relationship(back_populates="resumes")
    items: Mapped[list["ResumeItem"]] = relationship(
        back_populates="resume",
        cascade="all, delete-orphan",
        order_by="ResumeItem.sort_order",
    )


class ResumeItem(Base):
    """简历-经历关联与局部覆写实体（对应表 resume_items）。"""

    __tablename__ = "resume_items"
    __table_args__ = (
        UniqueConstraint("resume_id", "experience_id", name="uq_resume_exp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    experience_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("experiences.id", ondelete="CASCADE"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    override_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    override_content_md: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    resume: Mapped["Resume"] = relationship(back_populates="items")
    experience: Mapped["Experience"] = relationship()


class RedactionRule(Base):
    """自定义脱敏词典规则实体（对应表 redaction_rules）。"""

    __tablename__ = "redaction_rules"
    __table_args__ = (
        CheckConstraint("match_type IN ('exact','regex')", name="ck_redaction_match_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    pattern: Mapped[str] = mapped_column(String(255), nullable=False)
    replacement: Mapped[str] = mapped_column(String(100), nullable=False)
    match_type: Mapped[str] = mapped_column(String(16), nullable=False, default="exact")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    profile: Mapped["UserProfile"] = relationship(back_populates="redaction_rules")


class JobFilterPreset(Base):
    """岗位筛选预设限制实体（对应表 job_filter_presets，M7 模块）。"""

    __tablename__ = "job_filter_presets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    bonus_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    exclude_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    cities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    min_salary_k: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_work_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    education_levels_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    job_types_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class JobPosting(Base):
    """筛选推送至工作台的目标岗位实体（对应表 job_postings，M7 模块）。"""

    __tablename__ = "job_postings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('inbox','shortlisted','tailored','archived')",
            name="ck_job_posting_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_platform: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    company: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    salary_text: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    salary_min_k: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max_k: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_year: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    work_year_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    education: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    job_type: Mapped[str] = mapped_column(String(32), nullable=False, default="校招")
    job_category: Mapped[str] = mapped_column(String(64), nullable=False, default="技术研发")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    jd_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extracted_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    coverage: Mapped[str] = mapped_column(String(32), nullable=False, default="manual_paste")
    cache_status: Mapped[str] = mapped_column(String(24), nullable=False, default="manual")
    fetched_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="inbox")
    filter_preset_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_filter_presets.id", ondelete="SET NULL"), nullable=True
    )
    linked_resume_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class JobFetchCache(Base):
    """招聘采集 TTL 缓存与过期兜底实体（对应表 job_fetch_cache，参考 mcp-jobs 治理机制）。"""

    __tablename__ = "job_fetch_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    source_platform: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_empty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stale_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GapAnalysis(Base):
    """脱敏后 AI 岗位差距诊断报告实体（对应表 gap_analyses，M8 模块）。"""

    __tablename__ = "gap_analyses"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('local_rules','llm_enhanced')",
            name="ck_gap_analysis_mode",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False
    )
    resume_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default="local_rules")
    llm_model: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    matched_requirements_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    pool_missing_items_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    override_suggestions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    true_gaps_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    action_plan_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    redacted_prompt_fallback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
