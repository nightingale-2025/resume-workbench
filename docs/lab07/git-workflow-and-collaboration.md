# 实验 7（指导书标实验 8）：版本控制与团队协作规范

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**协作模式**：单人项目采用**多特性分支并行模拟团队协作流程**（角色 A 负责领域服务层、角色 B 负责 API 路由层），在真实 GitHub 仓库中完整实践 `main / dev / feature/*` 分支策略、非快进合并（`--no-ff`）与真实代码冲突解决。

---

## 1. 分支管理策略（Git Flow 轻量版）

| 分支名称 | 类型 | 生命周期 | 职责与保护要求 |
| :--- | :--- | :--- | :--- |
| **`main`** | 主发布分支 | 永久 | 始终保持可编译、可运行、已验证的稳定状态；**禁止直接在其上开发新功能**，仅接受来自 `dev`（或紧急 `hotfix/*`）的合并。 |
| **`dev`** | 集成开发分支 | 永久 | 团队日常集成主干，所有新特性分支均从 `dev` 切出并合并回 `dev` 进行联调与自动化检查。 |
| **`feature/<module>`** | 特性开发分支 | 临时/归档 | 按模块隔离开发（如 `feature/profile-and-rules-service`、`feature/fastapi-api-routers`），开发自测通过后经合并集成至 `dev`。 |
| **`fix/<issue-id>`** | 缺陷修复分支 | 临时 | 针对测试阶段（实验 8/9）在 GitHub Issues 中登记的缺陷，从 `dev` 切出并关联 Issue 编号闭环修复。 |

```mermaid
gitGraph
    commit id: "bea260d (lab06)"
    branch dev
    checkout dev
    branch feature/profile-and-rules-service
    checkout feature/profile-and-rules-service
    commit id: "1e85b77 (Profile/RuleService + security_audit)"
    checkout dev
    branch feature/fastapi-api-routers
    checkout feature/fastapi-api-routers
    commit id: "f0424b9 (FastAPI Routers + concise_one_page)"
    checkout dev
    merge feature/profile-and-rules-service id: "98c448c (merge F1)"
    merge feature/fastapi-api-routers id: "cba3e55 (resolve conflict)"
    commit id: "wire full API & lab07 docs"
    checkout main
    merge dev id: "release merge to main"
```

---

## 2. 团队协作与代码审查规范

### 2.1 提交频率与 Commit 规范
1. **小步高频提交**：每完成一个独立的子功能、接口或缺陷修复即提交一次（原子化 Commit），避免单次提交修改数十个无关文件；每日开发结束前推送至对应远端 `feature/*` 分支备份。
2. **统一 Conventional Commits 格式**：`<type>(<scope>): <清晰意图摘要>`（如 `feat(api): ...`、`fix(redaction): ...`、`merge: ...`、`docs(lab07): ...`）。
3. **保留清晰合并拓扑**：向 `dev` 或 `main` 合并特性分支时使用 `git merge --no-ff`，确保分支开发与评审边界在提交历史图中清晰可追溯。

### 2.2 代码审查（Code Review）要求
任何 `feature/*` 分支合并进 `dev`，以及 `dev` 合并进 `main` 前，均需通过以下审查清单（PR / 自审 Checklist）：
- [ ] **规范检查**：运行 `ruff check .` 达到 0 错误、0 警告（符合 PEP 8 与类型注解规范）；
- [ ] **模块边界**：确认无循环依赖、无服务层逆向导入路由层，且敏感脱敏边界未被破坏；
- [ ] **可运行验证**：核心演示脚本与 FastAPI 应用工厂导入启动正常，无语法或运行时异常；
- [ ] **无敏感文件泄漏**：确认 `.venv/`、`*.db`、`.env` 未被误纳入版本追踪。

---

## 3. 本次实验并行开发与代码冲突解决实录

### 3.1 并行分支开发
1. 基于 `main`（`bea260d`）创建并推送 `dev` 集成分支；
2. **分支 1（`feature/profile-and-rules-service`，提交 `1e85b77`）**：实现 `ProfileService` 与 `RedactionRuleService`，并在 `backend/app/services/redaction_engine.py` 的 `AI_PROMPT_PRESETS` 字典末尾新增 `"security_audit"` 预设；
3. **分支 2（`feature/fastapi-api-routers`，提交 `f0424b9`）**：基于同一 `dev` 基线并行开发 FastAPI 应用入口（`main.py`）与路由层（`routers/api.py`），同时在 `redaction_engine.py` 的 `AI_PROMPT_PRESETS` 同一位置新增 `"concise_one_page"` 预设。

### 3.2 冲突触发与合理解决
在 `dev` 先合并分支 1（`98c448c`），再执行 `git merge --no-ff feature/fastapi-api-routers` 时，Git 准确报出内容冲突：
```text
Auto-merging backend/app/services/redaction_engine.py
CONFLICT (content): Merge conflict in backend/app/services/redaction_engine.py
Automatic merge failed; fix conflicts and then commit the result.
```
冲突现场标记如下：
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
**解决策略**：两个新增 AI Prompt 预设分别服务于“网安岗位深度优化”与“A4 一页纸篇幅压缩”，在业务上完全互补且无键名冲突；因此移除冲突标记并**完整保留双方两个预设条目**，校验语法与 Ruff 规范通过后完成合并提交（`cba3e55`），随后在 `dev` 补齐全部路由对接与协作文档，最终稳定合入 `main`。
