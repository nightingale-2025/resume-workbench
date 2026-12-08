# 实验 6：编码规范、代码审查、重构日志与设计模式报告

**适用范围**：`resume-workbench` 仓库后端（Python 3.12 / FastAPI）与前端（TypeScript / Vue 3）全栈代码（对照第 8 讲 SOLID 原则与第 9 讲代码重构与设计模式）。

---

## 1. 编码规范体系（Python 后端 + TypeScript/Vue 3 前端）

### 1.1 Python 后端编码规范（PEP 8 + Ruff）
| 语法元素 | 命名风格 | 正确示例 | 反面示例 |
| :--- | :--- | :--- | :--- |
| 模块 / 包名 | 全小写下划线 `snake_case` | `experience_service.py`、`seed_service.py` | `ExperienceService.py` |
| 类名 / 异常名 | 大驼峰 `PascalCase` | `LocalRedactionPipeline`、`EntityNotFoundError` | `local_redaction_pipeline` |
| 函数 / 方法 / 变量 | 全小写下划线 `snake_case` | `replace_items_atomic`、`to_profile_dto` | `replaceItemsAtomic` |
| 全局常量 / 枚举成员 | 全大写下划线 `UPPER_SNAKE_CASE` | `ALLOWED_CORS_ORIGINS`、`DEFAULT_TEMPLATE_ID` | `defaultTemplateId` |
| 内部私有方法 / 属性 | 单下划线前缀 `_name` | `_clear_all_tables`、`_merge_non_overlapping_matches` | `clearTablesInternal` |

- 4 空格缩进，单行上限 **100 字符**（`backend/pyproject.toml`）；导入按标准库 → 第三方库 → 本地模块分组排序；所有公共函数/方法必须声明完整类型注解与 Google 风格 Docstring；行内注释只解释“为什么”。提交前必须通过 `ruff check .`（**0 错误、0 警告**）。

### 1.2 TypeScript & Vue 3 前端编码规范
- **组件与文件命名**：Vue 单文件组件采用大驼峰 `PascalCase.vue`（如 `ResumeCanvas.vue`、`ResumeSectionHeader.vue`、`ThemePanel.vue`），工具与类型模块采用小驼峰 `camelCase.ts`（如 `redactionEngine.ts`、`client.ts`）。
- **严格类型与组合式 API**：统一使用 `<script setup lang="ts">`，通过 `defineProps<...>()` / `defineEmits<...>()` 显式声明组件契约，禁止隐式 `any`；提交前必须通过 `vue-tsc --noEmit` 零报错。
- **安全渲染红线**：严禁在模板中使用 `v-html` 或 `innerHTML` 渲染用户输入正文，天然防范 XSS；本地脱敏引擎仅接收只读数据快照，严禁发起任何网络请求。

### 1.3 Git 提交信息规范（Conventional Commits）
格式：`<type>(<scope>): <清晰意图摘要>`，支持 `feat` / `fix` / `docs` / `refactor` / `test` / `chore` / `merge`。

---

## 2. 代码审查（Code Review）缺陷检查表与自查结果（对标第 9 讲 P10–12）

| 检查维度 | 检查要点 | 本项目审查发现与整改结论 | 状态 |
| :--- | :--- | :--- | :---: |
| **编码规范与类型** | Ruff 静态检查、TypeScript 严格类型、注释清晰 | 前后端静态检查零错误；注释聚焦业务意图与安全边界 | 通过 |
| **OO 与 SRP/OCP** | 是否存在上帝组件、超长函数、重复分支 | 检出 `App.vue`（1311 行）、`ResumeCanvas.vue`（835 行，3 处重复 6 模板标题）、`api.py` 内 166 行 `seed_demo_data` → 已在 v1.1 专项重构 | 已整改 |
| **性能与数据库** | 是否存在 N+1 查询、连接泄漏、缺少事务 | 检出 `resume_service.py` 循环逐条 `db.get(Experience)` 的 N+1 查询 → 改用 `joinedload(ResumeItem.experience)`；所有写库均纳入单事务并配 `finally: session.close()` | 已整改 |
| **安全与配置** | SQL 注入、XSS、CORS 通配符、恶意正则 | 检出 `main.py` 同时开启 `allow_origins=["*"]` 与 `allow_credentials=True` → 收敛为本地白名单 `127.0.0.1:5173` / `localhost:5173`；全前端零 `v-html` | 已整改 |
| **方法校验与异常** | 空白字符串、边界值、异常隔离 | 补充 `_ensure_non_blank`、日期合法性、头像协议白名单、前端脱敏单条非法正则 `try/catch` 隔离 | 通过 |

---

## 3. 代码坏味道诊断与真实重构前后对比日志（对标第 9 讲 P20–41）

严格遵循“**先锁定自动化测试网 → 小步实施结构重构（不改变外部行为）→ 回归测试验证**”的重构纪律，在 v1.1 迭代中系统清理了 7 处真实代码坏味道：

| 重构编号 | 识别出的代码坏味道 | 采用的重构手法 | 重构前状态 | 重构后状态（实测） | 收益说明 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-01** | **重复的代码 + Switch 语句**（`ResumeCanvas.vue`） | 提炼子组件（Extract Component） | 835 行；6 模板板块标题 DOM 在基本信息/自我评价/经历板块重复写 3 遍 | **709 行（-126 行）** + 新增 `ResumeSectionHeader.vue`（78 行） | 消除 3 处重复分支，修改任一模板样式仅改 1 处 |
| **RF-02** | **过大的类 / 发散式变化**（`App.vue`） | 提炼类/组件（Extract Component） | 1,311 行，混杂右栏主题面板与 3 个内联表单弹窗 | **1,093 行（-218 行）** + 抽离 `ThemePanel.vue`、`ResumeMetaModal.vue`、`OverrideModal.vue` | 践行 SRP 单一职责原则，弹窗逻辑可独立复用 |
| **RF-03** | **过长函数 + 重复调用**（`redactionEngine.ts`） | 提炼策略类（Replace Conditional with Polymorphism） | 134 行过程式大函数 `runLocalRedaction`，4 段重复内置正则调用 | 拆分为 `RedactionRuleStrategy` 接口 + 3 个具体策略类 + `LocalRedactionPipeline.buildDefault` | 前后端脱敏架构与实验 5 类图 100% 统一，5,000 字脱敏耗时实测 < 13ms |
| **RF-04** | **路由层承担业务编排 / 过长函数**（`api.py`） | 提炼类（Extract Class） | `api.py` 435 行，其中 `seed_demo_data` 占 166 行 | `api.py` **271 行（-164 行）** + 独立 `SeedService`（185 行，4 个短小私有方法） | 恢复 Router 仅作 HTTP 薄层的架构规范 |
| **RF-05** | **过长函数**（`backup_service.py`） | 提炼方法（Extract Method） | `import_bundle` 单函数 101 行 | 拆分为 16 行主事务编排 + 5 个单一职责子方法（`_clear_all_tables` 等） | 事务主干一目了然，语句+分支覆盖率 96% |
| **RF-06** | **重复代码 + N+1 查询**（`resume_service.py`） | 复用公共函数 + 预加载关联 | 重复手写 `ProfileDTO` 转换；循环内 `db.get(Experience)` 产生 N+1 SQL | 复用 `ProfileService.to_profile_dto`；改用 `joinedload(ResumeItem.experience)` | 减少 19 行重复代码，加载多条目简历仅需 1 条 JOIN 查询 |
| **RF-07** | **不安全配置**（`main.py`） | 配置白名单收敛 | `allow_origins=["*"]` + `allow_credentials=True` | 收敛为常量 `ALLOWED_CORS_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]` | 消除 CORS 凭证泄露风险并由 `IT-09` 自动化锁定 |

---

## 4. SOLID 原则与 GoF 设计模式落地映射表（对标第 8–9 讲）

| 设计原则 / 模式 | 落地位置（仓库源码路径） | 工程设计意图与价值 |
| :--- | :--- | :--- |
| **策略模式（Strategy）** | `backend/app/services/redaction_engine.py`、`frontend/src/utils/redactionEngine.ts` | 统一抽象 `RedactionRuleStrategy.scan(text)`，将显式 PII、内置正则、自定义词典三类规则解耦，践行 **OCP 开放封闭原则** |
| **工厂方法（Factory Method）** | `LocalRedactionPipeline.build_default()` / `buildDefault()`、`main.py:create_app()` | 分离对象装配逻辑与运行时逻辑（第 9 讲 P17），支持测试环境无缝注入内存/临时 SQLite 数据库 |
| **外观模式（Facade）** | `backend/app/services/backup_service.py`、`seed_service.py` | 作为顶层外观协调 M1/M2/M3/M6-S 四个领域服务，对外仅暴露单一 `export_bundle`/`import_bundle`/`seed_demo_data` 入口 |
| **单一职责（SRP）** | `ResumeSectionHeader.vue`、`ThemePanel.vue`、`ResumeMetaModal.vue`、`OverrideModal.vue` | 每个组件/服务仅有一个引起变化的原因，避免“改样式动状态、改弹窗动主控” |
| **依赖倒置与务实折中（DIP）** | `backend/app/routers/api.py:Depends(get_db)` + `app/core/exceptions.py` | 服务层依赖 SQLAlchemy `Session` 抽象与领域异常，彻底脱离 FastAPI 框架；同时遵循第 8 讲 P78“拒绝过度抽象”原则，未为单人 SQLite 应用强加空壳 Repository 包装 |
