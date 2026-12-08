"""M1 核心模块：个人基础信息管理服务（UserProfile）。

职责：
1. 读取或自动初始化单用户默认基础信息；
2. 校验手机号、电子邮箱及个人链接格式合法性（FR-01、FR-02）；
3. 持久化更新基础信息，供简历预览与本地脱敏引擎消费。
"""

import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.models.entities import UserProfile
from app.schemas.dto import LinkItem, ProfileDTO

PHONE_PATTERN = re.compile(r"^(?:\+?86[- ]?)?1[3-9]\d{9}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def to_profile_dto(entity: UserProfile) -> ProfileDTO:
    """将 UserProfile ORM 实体转换为标准 ProfileDTO（供多服务复用，消除重复转换）。"""
    raw_links = json.loads(entity.links_json or "[]")
    return ProfileDTO(
        name=entity.name,
        phone=entity.phone,
        email=entity.email,
        location=entity.location,
        links=[LinkItem(**item) for item in raw_links],
        summary=entity.summary,
        avatar_data_url=entity.avatar_data_url or "",
    )


class ProfileService:
    """个人基础信息领域服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_or_create_entity(self) -> UserProfile:
        """获取默认基础信息实体，不存在时自动创建一条空白记录。"""
        entity = self._db.scalars(select(UserProfile).limit(1)).first()
        if entity is not None:
            return entity

        entity = UserProfile(name="")
        self._db.add(entity)
        self._db.commit()
        self._db.refresh(entity)
        return entity

    def get_profile(self) -> ProfileDTO:
        """返回当前个人基础信息 DTO。"""
        return to_profile_dto(self.get_or_create_entity())

    def update_profile(self, payload: ProfileDTO) -> ProfileDTO:
        """校验并更新个人基础信息。

        Raises:
            ValidationDomainError: 当手机号或电子邮箱非空且格式非法时抛出。
        """
        phone = payload.phone.strip()
        email = payload.email.strip()

        if phone and not PHONE_PATTERN.match(phone):
            raise ValidationDomainError("手机号格式不合法，请输入 11 位中国大陆手机号")
        if email and not EMAIL_PATTERN.match(email):
            raise ValidationDomainError("电子邮箱格式不合法，请检查后重试")

        entity = self.get_or_create_entity()
        entity.name = payload.name.strip()
        entity.phone = phone
        entity.email = email
        entity.location = payload.location.strip()
        entity.links_json = json.dumps(
            [link.model_dump() for link in payload.links], ensure_ascii=False
        )
        entity.summary = payload.summary
        entity.avatar_data_url = payload.avatar_data_url

        self._db.commit()
        self._db.refresh(entity)
        return to_profile_dto(entity)
