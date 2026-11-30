"""M6-S 核心模块：自定义脱敏词典与社区规则包管理服务（RedactionRuleDict）。

职责：
1. 管理用户自定义精确词/正则脱敏规则的 CRUD 与启停；
2. 支持以标准 JSON 规则包批量导入社区共享规则集（去管理员化扩展模式，FR-17）。
"""

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError
from app.models.entities import RedactionRule
from app.schemas.dto import CustomRedactionRuleDTO
from app.services.profile_service import ProfileService


class RedactionRuleOut(CustomRedactionRuleDTO):
    """带主键 ID 的脱敏规则出参 DTO。"""

    id: int


class RulePackImportResult(BaseModel):
    """社区规则包批量导入结果 DTO。"""

    imported_count: int
    skipped_count: int = 0
    rules: list[RedactionRuleOut]


def _to_rule_out(entity: RedactionRule) -> RedactionRuleOut:
    """将 ORM 实体转换为 RedactionRuleOut。"""
    return RedactionRuleOut(
        id=entity.id,
        name=entity.name,
        pattern=entity.pattern,
        replacement=entity.replacement,
        match_type=entity.match_type,  # type: ignore[arg-type]
        enabled=entity.enabled,
    )


class RedactionRuleService:
    """自定义脱敏词典领域服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._profile_service = ProfileService(db)

    def list_rules(self, enabled_only: bool = False) -> list[RedactionRuleOut]:
        """列出所有自定义脱敏规则，可选仅返回已启用规则。"""
        stmt = select(RedactionRule).order_by(RedactionRule.id.asc())
        if enabled_only:
            stmt = stmt.where(RedactionRule.enabled.is_(True))
        rows = self._db.scalars(stmt).all()
        return [_to_rule_out(row) for row in rows]

    def create_rule(self, payload: CustomRedactionRuleDTO) -> RedactionRuleOut:
        """新增单条自定义脱敏规则（正则语法已由 Pydantic 预编译校验）。"""
        owner = self._profile_service.get_or_create_entity()
        entity = RedactionRule(
            profile_id=owner.id,
            name=payload.name.strip(),
            pattern=payload.pattern,
            replacement=payload.replacement,
            match_type=payload.match_type,
            enabled=payload.enabled,
        )
        self._db.add(entity)
        self._db.commit()
        self._db.refresh(entity)
        return _to_rule_out(entity)

    def import_rule_pack(self, rules: list[CustomRedactionRuleDTO]) -> RulePackImportResult:
        """原子批量导入社区脱敏正则规则包 JSON，按 (pattern, match_type) 幂等去重。"""
        owner = self._profile_service.get_or_create_entity()
        existing_keys: set[tuple[str, str]] = {
            (row.pattern, row.match_type)
            for row in self._db.scalars(select(RedactionRule)).all()
        }
        created: list[RedactionRule] = []
        skipped = 0
        try:
            for item in rules:
                key = (item.pattern, item.match_type)
                if key in existing_keys:
                    skipped += 1
                    continue
                existing_keys.add(key)
                entity = RedactionRule(
                    profile_id=owner.id,
                    name=item.name.strip(),
                    pattern=item.pattern,
                    replacement=item.replacement,
                    match_type=item.match_type,
                    enabled=item.enabled,
                )
                self._db.add(entity)
                created.append(entity)
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

        for entity in created:
            self._db.refresh(entity)
        out_rules = [_to_rule_out(entity) for entity in created]
        return RulePackImportResult(
            imported_count=len(out_rules),
            skipped_count=skipped,
            rules=out_rules,
        )

    def update_rule(self, rule_id: int, payload: CustomRedactionRuleDTO) -> RedactionRuleOut:
        """更新或启停指定脱敏规则。"""
        entity = self._db.get(RedactionRule, rule_id)
        if entity is None:
            raise EntityNotFoundError(f"脱敏规则 ID={rule_id} 不存在")

        entity.name = payload.name.strip()
        entity.pattern = payload.pattern
        entity.replacement = payload.replacement
        entity.match_type = payload.match_type
        entity.enabled = payload.enabled

        self._db.commit()
        self._db.refresh(entity)
        return _to_rule_out(entity)

    def delete_rule(self, rule_id: int) -> None:
        """删除指定脱敏规则。"""
        entity = self._db.get(RedactionRule, rule_id)
        if entity is None:
            raise EntityNotFoundError(f"脱敏规则 ID={rule_id} 不存在")

        self._db.delete(entity)
        self._db.commit()
