# 实验 7：版本控制、团队协作规范与软件配置管理（SCM）

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**协作模式**：单人项目采用**多特性分支并行模拟团队协作流程**（角色 A 负责领域服务层、角色 B 负责 API 路由层），在真实 GitHub 仓库中完整实践 `main / dev / feature/*` 分支策略、非快进合并（`--no-ff`）、真实代码冲突解决、软件配置项（SCI）受控基线与持续集成（CI）。

---

## 1. 分支管理策略（Git Flow 轻量版）

| 分支名称 | 类型 | 生命周期 | 职责与保护要求 |
| :--- | :--- | :--- | :--- |
| **`main`** | 主发布分支 | 永久 | 始终保持可编译、可运行、已验证的稳定发布状态；常规功能开发**禁止直接提交至 `main`**，统一经由 `dev` 集成验收后通过 `--no-ff` 合入，并打 Annotated Tag 锁定基线。 |
| **`dev`** | 集成开发分支 | 永久 | 团队日常集成主干，所有新特性分支均从 `dev` 切出并合并回 `dev` 进行联调与 CI 自动化检查；若出现紧急文档/线上 hotfix 直接更新 `main`，须立即同步回合 `dev` 防止主干分叉。 |
| **`feature/<module>`** | 特性开发分支 | 临时/归档 | 按模块或迭代目标隔离开发（如 `feature/profile-and-rules-service`、`feature/fastapi-api-routers`、`feature/v1.1-polish-enhancements`、`feature/v1.1-course-audit-hardening`、`feature/v1.2-job-radar-and-gap-analysis`），自测与 CI 通过后合入 `dev`。 |
| **`fix/<issue-id>`** | 缺陷修复分支 | 临时 | 针对测试阶段在 GitHub Issues 中登记的缺陷切出修复并关联 Issue 编号闭环。 |

```mermaid
gitGraph
    commit id: "bea260d (lab06)"
    branch dev
    checkout dev
    branch feature/profile-and-rules-service
    checkout feature/profile-and-rules-service
    commit id: "1e85b77 (Profile/RuleService)"
    checkout dev
    branch feature/fastapi-api-routers
    checkout feature/fastapi-api-routers
    commit id: "f0424b9 (FastAPI Routers)"
    checkout dev
    merge feature/profile-and-rules-service id: "98c448c (merge F1)"
    merge feature/fastapi-api-routers id: "cba3e55 (resolve conflict)"
    checkout main
    merge dev id: "0340e41 (lab07)" tag: "v0.7-lab07-gitflow"
    checkout dev
    commit id: "lab08/09 TDD & Issues #1/#2"
    checkout main
    merge dev id: "304ea02 (lab10)" tag: "v1.0.0"
    checkout dev
    branch feature/v1.1-course-audit-hardening
    checkout feature/v1.1-course-audit-hardening
    commit id: "v1.1 refactor/CI/docs"
    checkout dev
    merge feature/v1.1-course-audit-hardening id: "merge v1.1 hardening"
    checkout main
    merge dev id: "release v1.1.0" tag: "v1.1.0"
    checkout dev
    branch feature/v1.2-job-radar-and-gap-analysis
    checkout feature/v1.2-job-radar-and-gap-analysis
    commit id: "v1.2 MCP radar/intake/gap/7-view"
    commit id: "v1.2 UML/SRS/Lab2-10 docs"
    checkout dev
    merge feature/v1.2-job-radar-and-gap-analysis id: "merge v1.2 feature"
    checkout main
    merge dev id: "release v1.2.0" tag: "v1.2.0"
```

---

## 2. 团队协作与代码审查规范

### 2.1 提交频率与 Commit 规范
1. **小步高频原子提交**：每完成一个独立子功能、重构手法或缺陷修复即提交一次；每日开发结束前推送至远端备份。
2. **统一 Conventional Commits 格式**：`<type>(<scope>): <清晰意图摘要>`（`feat` / `fix` / `docs` / `refactor` / `test` / `chore` / `merge`）。
3. **保留清晰合并拓扑**：向 `dev` 或 `main` 合并特性分支时使用 `git merge --no-ff`，确保分支开发与评审边界在 GitHub Network Graph 中完整可追溯。

### 2.2 代码审查（Code Review）门禁清单
任何分支合入 `dev` 或 `main` 前，均须通过以下检查（同步由 `.github/workflows/ci.yml` 自动守护）：
- [ ] **后端静态规范**：`ruff check .` 达到 0 错误、0 警告；
- [ ] **后端自动化测试与分支覆盖**：`pytest --cov=app --cov-branch --cov-fail-under=85` 全部通过且 0 告警；
- [ ] **前端单测与类型构建**：`npm run test`（Vitest）与 `npm run build`（`vue-tsc --noEmit && vite build`）零错误；
- [ ] **架构与安全红线**：无循环依赖、无服务层逆向导入路由层、CORS 白名单受控、前端零 `v-html`、脱敏纯本地执行；
- [ ] **仓库清洁**：`.venv/`、`*.db`、`node_modules/`、`dist/` 等运行产物绝不误提交。

---

## 3. 并行开发与真实代码冲突解决实录

### 3.1 并行分支开发
1. 基于 `main`（`bea260d`）创建并推送 `dev` 集成分支；
2. **分支 1（`feature/profile-and-rules-service`，`1e85b77`）**：实现 `ProfileService` 与 `RedactionRuleService`，并在 `backend/app/services/redaction_engine.py` 的 `AI_PROMPT_PRESETS` 字典末尾新增 `"security_audit"` 预设；
3. **分支 2（`feature/fastapi-api-routers`，`f0424b9`）**：基于同一 `dev` 基线并行开发 FastAPI 应用入口与路由层，同时在 `AI_PROMPT_PRESETS` 同一位置新增 `"concise_one_page"` 预设。

### 3.2 冲突触发与合理解决
在 `dev` 先合并分支 1（`98c448c`），再执行 `git merge --no-ff feature/fastapi-api-routers` 时触发真实内容冲突：
```text
Auto-merging backend/app/services/redaction_engine.py
CONFLICT (content): Merge conflict in backend/app/services/redaction_engine.py
Automatic merge failed; fix conflicts and then commit the result.
```
```python
<<<<<<< HEAD
    "security_audit": (
        "你是一位网络安全技术专家。请审阅以下脱敏简历，评估其中安全项目描述的专业深度、"
        "攻防/架构细节表达是否清晰，并给出针对网安研发岗位的优化建议：\n\n"
=======
    "concise_one_page": (
        "你是一位简历排版与表达精简专家。以下脱敏简历略超出 A4 单页篇幅，请在保留核心量化数据"
        "的前提下，指出可压缩或合并的冗余表述，帮助将整体篇幅控制在标准一页内：\n\n"
>>>>>>> feature/fastapi-api-routers
    ),
```
**解决策略**：两项新增 Prompt 分别服务于“网安岗位深度优化”与“A4 一页纸压缩”，在业务上完全互补；移除冲突标记后**完整保留双方预设**，通过 Ruff 校验后提交合并节点（`cba3e55`），最终合入 `main`。

---

## 4. 软件配置管理（SCM）：配置项清单与基线控制（对标第 3 讲 P4–15）

### 4.1 受控软件配置项（SCI）清单表

| SCI 标识符 | 配置项名称 | 存储路径 | 当前版本 | 配置状态 | 变更控制方式 |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `SCI-DOC-SPMP` | 项目管理计划与敏捷回顾 | `docs/lab01-plan.md` | `v1.1` | `Released` | 迭代评审更新 |
| `SCI-DOC-SRS` | 软件需求规格说明书（含 DFD/9表字典/RTM） | `docs/lab02/SRS.md` | `v1.2` | `Released` | CCB 变更单受控 |
| `SCI-MOD-UML` | UML 用例(3)/架构/11节点DAG/类/时序(3)/9表ER 模型 | `docs/lab03~05/*.drawio`（10 份） | `v1.2` | `Released` | XML 校验 + 评审 |
| `SCI-SRC-BE` | FastAPI 后端服务源代码（13 服务 / 43 操作） | `backend/app/**/*.py` | `v1.2.0` | `Released` | Git Flow + CI 门禁 |
| `SCI-SRC-FE` | Vue 3 前端 7 视图工作台与异步编辑器源码 | `frontend/src/**/*` | `v1.2.0` | `Released` | Git Flow + CI 门禁 |
| `SCI-TST-ALL` | 自动化单元/集成/性能测试套件（62 后端 + 17 前端） | `backend/tests/*`, `backend/scripts/*`, `frontend/src/utils/*.test.ts` | `v1.2.0` | `Released` | CI 强制全绿 |
| `SCI-OPS-CI` | 一键启动脚本与持续集成配置 | `start.ps1`, `.github/workflows/ci.yml` | `v1.2.0` | `Released` | 发布前实测验证 |

### 4.2 正式配置基线与 Git Tag 里程碑表

| 基线 Tag | 关联阶段 | 对应提交锚点 | 基线冻结内容说明 |
| :--- | :--- | :--- | :--- |
| `v0.1-lab02-srs` | 实验 2 需求基线 | `dd2f9fa` | 冻结去管理员化单用户 SRS、问卷访谈与 FR-01~20 / NFR-01~08 |
| `v0.5-lab05-design` | 实验 5 设计基线 | `6896438` | 冻结 8 份 UML/架构/3NF E-R 图纸与数据库物理 DDL |
| `v0.7-lab07-gitflow` | 实验 7 协作基线 | `0340e41` | 完成后端全量服务路由组装、并行开发冲突合并与 Git 协作规范 |
| `v1.0.0` | 实验 10 首次全栈交付 | `304ea02` | 完成 Vue 3 + FastAPI 全栈工作台、3 套模板与纯本地脱敏闭环 |
| `v1.1.0` | v1.1 完善与全 12 讲加固发布 | `0aebe0c` | 升级 6 套中式模板、证件照、原子备份恢复、代码重构、CORS 加固、CI 流水线与全套文档同步 |
| `v1.2.0` | v1.2 岗位雷达与双门禁 AI 差距诊断发布 | `main` 最新合并节点 | 新增 M7 MCP 岗位雷达与筛选治理、M8 双门禁 AI 差距诊断与简历上传解析、10 类内置 PII 规则、商业级 7 视图工作台与 10 份 UML/ER 图纸全量同步 |

---

## 5. 持续集成（CI）自动化门禁（对标第 4 讲 P71 & 第 11 讲 P16–18）

仓库根目录配置了 GitHub Actions 流水线 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)，在每次向 `main`、`dev` 或 `feature/**` 推送及发起 Pull Request 时自动执行双作业流水线：
1. **后端作业（`backend-quality-and-tests`）**：`ruff check .` 静态规范 → 冒烟测试（BVT：`test_it01`）→ 全量单元与集成回归测试（`pytest --cov=app --cov-branch --cov-fail-under=85`）；
2. **前端作业（`frontend-tests-and-build`）**：`npm ci` → Vitest 脱敏与性能测试（`npm run test`）→ TypeScript 严格校验与生产构建（`npm run build`）。
