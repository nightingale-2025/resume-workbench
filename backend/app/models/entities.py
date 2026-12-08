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
