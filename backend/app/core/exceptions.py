"""领域异常定义模块。

服务层统一抛出语义化领域异常，使业务逻辑脱离具体 Web 框架独立运行与测试。
"""


class DomainError(Exception):
    """领域层异常基类。"""


class EntityNotFoundError(DomainError):
    """请求的实体记录不存在时抛出。"""


class DuplicateItemError(DomainError):
    """违反唯一性约束（如同一简历重复关联同一经历）时抛出。"""


class ValidationDomainError(DomainError):
    """业务规则校验失败（如日期区间非法、正则语法错误）时抛出。"""
