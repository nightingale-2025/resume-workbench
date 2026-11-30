# 实验 6：项目编码规范与模块化开发约定

**适用范围**：`resume-workbench` 仓库中后端（Python / FastAPI）与前端（TypeScript / Vue 3）代码。

---

## 1. Python 后端编码规范（基于 PEP 8 + Ruff）

### 1.1 命名规范
| 语法元素 | 命名风格 | 正确示例 | 反面示例 |
| :--- | :--- | :--- | :--- |
| 模块 / 包名 | 全小写下划线 `snake_case` | `experience_service.py`、`redaction_engine.py` | `ExperienceService.py` |
| 类名 / 异常名 | 大驼峰 `PascalCase` | `LocalRedactionPipeline`、`ExperienceNotFoundError` | `local_redaction_pipeline` |
| 函数 / 方法 / 变量 | 全小写下划线 `snake_case` | `replace_items_atomic`、`sort_order` | `replaceItemsAtomic` |
| 全局常量 / 枚举成员 | 全大写下划线 `UPPER_SNAKE_CASE` | `DEFAULT_SECTION_ORDER`、`BUILTIN_PATTERNS` | `defaultSectionOrder` |
| 内部私有方法 / 属性 | 单下划线前缀 `_name` | `_merge_non_overlapping_matches` | `mergeInternal` |

### 1.2 代码格式与静态检查
- 缩进统一使用 **4 个空格**，禁止 Tab 与空格混用；
- 单行最大长度限制为 **100 字符**（配置于 `backend/pyproject.toml`）；
- 导入语句按标准库 → 第三方库 → 本地项目模块三段分组，并按字母排序（由 `ruff` 规则 `I` 自动校验）；
- 所有公共函数与方法必须声明完整 **类型注解（Type Hints）**；
- 提交前必须执行 `ruff check .` 达到 **0 错误、0 警告**。

### 1.3 注释与文档字符串（Docstring）规范
- 模块顶部写明一句话模块职责；
- 公共类、服务方法与核心算法函数使用 **Google 风格 Docstring**，明确说明功能、参数（`Args`）、返回值（`Returns`）与可能抛出的异常（`Raises`）；
- 行内注释只解释**为什么这么做**（如事务边界、重叠匹配区间去重原因、级联外键约束），不复述显而易见的语法。

---

## 2. 模块化与低耦合设计原则

1. **严格分层**：`models`（ORM 持久化实体）→ `schemas`（Pydantic 校验契约 DTO）→ `services`（纯业务逻辑与领域策略）→ `routers`（HTTP 路由薄层），严禁跨层逆向导入。
2. **零循环依赖**：遵循实验 4 验证的 DAG 拓扑顺序，例如 `ResumeService` 依赖 `Experience` 实体引用，而 `ExperienceService` 不直接导入 `ResumeService`。
3. **显式领域异常**：服务层抛出语义化领域异常（如 `EntityNotFoundError`、`ValidationDomainError`），避免直接依赖 FastAPI 的 `HTTPException`，保证服务模块脱离 Web 框架也能独立运行与单元测试。

---

## 3. Git 提交信息规范（Conventional Commits）

格式：`<type>(<scope>): <简洁中文或英文摘要>`

- `feat`：新增功能或核心模块
- `fix`：修复缺陷
- `docs`：文档与建模图表更新
- `refactor`：代码重构（不改变外部行为）
- `test`：补充或完善单元测试/集成测试
- `chore`：工程配置、依赖与构建工具调整
