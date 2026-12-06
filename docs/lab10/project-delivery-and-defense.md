# 实验 10（指导书标实验 11）：综合项目实战交付与答辩指南

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**架构形态**：前后端分离（Vue 3 + TypeScript + Vite + Tailwind CSS ↔ FastAPI + SQLAlchemy + SQLite 3）  
**仓库地址**：https://github.com/nightingale-2025/resume-workbench

---

## 1. 全生命周期交付物验收清单（实验 1 ~ 实验 10 闭环）

| 阶段 | 实验主题 | 仓库交付路径 | 验收状态 |
| :--- | :--- | :--- | :---: |
| 实验 1 | 环境搭建、选题与实验计划 | `hello_world.py`、`hello_world.js`、`docs/lab01-plan.md` | 已验收 |
| 实验 2 | 需求调研、需求清单与 SRS | `docs/lab02/requirement-survey.md`、`requirements-list.md`、`SRS.md` | 已验收 |
| 实验 3 | UML 用例建模（2 张用例图 + 规约） | `docs/lab03/*.drawio`、`use-case-descriptions.md` | 已验收 |
| 实验 4 | 系统概要设计（架构/DAG 依赖/接口） | `docs/lab04/system-architecture.drawio`、`module-dependency.drawio`、`high-level-design.md` | 已验收 |
| 实验 5 | 系统详细设计（双语类图/时序/3NF E-R/流程图） | `docs/lab05/*.drawio`、`detailed-design.md` | 已验收 |
| 实验 6 | 编码规范与模块化编程 | `docs/lab06/coding-standards.md`、`backend/app/`、`backend/demo_lab06.py` | 已验收 |
| 实验 7 | Git 分支策略、协作规范与冲突解决 | `docs/lab07/git-workflow-and-collaboration.md`（`main/dev/feature/*` + 真实冲突解决 `cba3e55`） | 已验收 |
| 实验 8 | 单元测试、TDD 与 Bug 修复 | `backend/tests/test_*.py`、`docs/lab08/unit-test-report.md`（TDD 红绿提交 + 2 个真实 Bug 修复） | 已验收 |
| 实验 9 | API 集成测试与 GitHub Issues 闭环 | `backend/tests/test_api_integration.py`、`docs/lab09/integration-test-report.md`（Issues `#1`、`#2` 自动闭环） | 已验收 |
| 实验 10 | 前后端完整系统落地与课堂答辩 | `frontend/`、`backend/`、`start.ps1`、`docs/lab10/project-delivery-and-defense.md` | **已验收** |

---

## 2. 课堂答辩 3 分钟流畅演示脚本

1. **一键启动**（演示前运行根目录 `.\start.ps1`，打开 http://127.0.0.1:5173 与 http://127.0.0.1:8000/docs ）；
2. **数据初始化与经历母库（30 秒）**：
   - 若为空库，点击顶部 **“加载演示数据”** 一键填充 6 条多类别经历与 2 份岗位简历；
   - 在左侧演示按**种类筛选**（项目/实习/教育）、**按日期正序/倒序**、**关键词检索**，并点击“录入经历”展示表单校验。
3. **多岗位切换、拖拽编排与局部覆写（50 秒）**：
   - 在顶部切换 `2026秋招-安全研发` 与 `2026秋招-后端开发`，说明同一经历在“安全研发”中带有橙色 `已局部覆写` 徽章，互不污染母库；
   - 从左侧拖一条未选用经历卡片直接放入中间 A4 画布（展示防重复拦截与原子保存），在画布内拖动调整条目顺序或上/下移板块。
4. **模板解耦、溢出预警与 PDF 导出（30 秒）**：
   - 在右侧依次点击 **`经典单栏` / `技术极简风` / `侧边双栏`**，展示数据与排版零耦合切换；调大字号演示顶部 **A4 单页溢出预警**；点 **“导出 PDF”** 展示纯净 `@media print` 排版。
5. **压轴亮点：纯本地隐私脱敏与 AI 协作导出（50 秒）**：
   - 点击顶部绿色 **“本地脱敏给 AI”** 打开并排高亮对比弹窗（可顺手按 `F12` 展示 Network 面板**零外部请求**）；
   - 勾选/取消规则、点击 **“导入示例社区规则包（幂等）”** 演示去管理员化扩展机制；
   - 默认规则下查看 **“当前检测规则未发现残留”** 提示。关闭“基础信息显式 PII”，观察姓名残留提示。重新开启后选择 AI 润色 Prompt 并点击 **“一键复制”**。

---

## 3. 评委高频提问应答要点（Q&A 备忘）

- **Q1：直接把简历丢给 ChatGPT 就能改，为什么还要做这个工作台？**
  - **答**：纯聊天窗口无法解决“多岗位简历版本与经历母库同步维护”“标准化 A4 排版与单页溢出控制”以及“直接粘贴敏感个人信息泄露”三大工程痛点；本系统定位不是 AI 套壳，而是通过**母库 + 覆写视图 + 纯前端本地脱敏沙箱**安全桥接任意外部大模型。
- **Q2：为什么系统不设后台管理员角色？模板和正则规则怎么更新？**
  - **答**：本项目定位为面向个人的本地优先生产力工具（参考 Obsidian / VS Code），不需要人工运维后台；内置模板和基础脱敏正则随软件版本更新下发，同时通过标准化接口支持用户自主安装社区模板扩展与 JSON 正则规则包（且导入具备幂等去重校验）。
- **Q3：同一段经历被多份简历引用，怎么兼顾“统一修改”和“岗位差异化描述”？**
  - **答**：数据库严格满足 3NF，通过关联表 `resume_items` 仅存储 `experience_id` 外键及可空的 `override_title / override_content_md` 差量字段；默认继承母库最新内容，需要差异化时局部覆写且支持随时一键恢复同步，同时外键 `ON DELETE CASCADE` 消除模块间循环依赖。
- **Q4：你们如何保证“本地脱敏”真的没有把原文发给后端或第三方？**
  - **答**：脱敏管道（`frontend/src/utils/redactionEngine.ts`）完全以纯 TypeScript 函数在浏览器本地运行，不发起任何外部请求，且内置 `auditUnredactedPii()` 残留检测和 Vitest / Pytest 双端自动化测试覆盖（后端 `app/` 总体语句覆盖率达 **97%**）。
