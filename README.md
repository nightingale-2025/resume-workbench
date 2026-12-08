# Resume Workbench — 面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台

本项目为暨南大学网络空间安全学院《软件工程实验》完整课程设计交付项目（**v1.1.0**，完整覆盖实验 1 ~ 实验 10 软件工程全生命周期与 12 讲核心工程方法论）。

## 1. 项目简介

针对高校学生在实习申请、秋招求职及保研升学过程中“多岗位简历版本难以同步维护”以及“将简历提交给外部 AI 润色存在个人隐私泄露风险”两大痛点，设计并实现一款前后端分离、本地优先（Local-First）、去管理员化的可交互式个人简历工作台。

## 2. 核心功能（v1.1.0）

1. **经历素材母库（SSOT）**：统一录入与管理教育、实习、项目、科研、获奖、技能六大类经历，支持按日期正/倒序、按单一经历种类筛选、关键词/标签实时检索，以及删除前引用数预警与外键级联清理。
2. **6 套结构化简历模板与 A4 PDF 导出**：内置 6 套中式结构化预设模板（`capsule` 胶囊蓝灰经典 / `ribbon` 折角蓝金商务 / `classic` 极简学院线条 / `modern` 深栏中英商务 / `sidebar` 左竖条名片风 / `stripe` 双竖杠灰底条），数据与排版解耦；支持 6 色主题、字号、页边距、证件照压缩上传与显示开关、`75%–110%` 画布缩放、A4 单页溢出自动预警与 `@media print` 高清文字可选中 PDF 导出。
3. **拖拽式简历工作台与局部覆写**：左库右画布 HTML5 原生拖拽加入（防重复拦截）、画布内拖拽重排条目、调整板块顺序、支持单岗位简历局部覆写（Override）及一键恢复同步母库。
4. **多岗位版本管理**：支持按求职岗位分类创建、筛选、重命名、一键深拷贝克隆与独立删除多份简历（绝不误删母库原经历）。
5. **本地隐私脱敏与 AI 协作导出**：支持在浏览器本地通过三阶段策略管道（显式个人信息 → 内置正则 → 自定义敏感词典/社区规则包 JSON）生成脱敏稿，并排高亮对比差异与命中计数；复制前执行零敏感残留审计（`has_unredacted_pii`），支持附带 4 套 AI 润色 Prompt 一键复制。
6. **整库 JSON 备份与原子恢复**：支持一键导出整库 JSON 快照并在单个数据库事务内校验与原子全量恢复（兼容 v1.0 旧版快照）。

## 3. 技术栈与质量指标

- **前端**：Vue 3 + TypeScript + Vite + Tailwind CSS v4 + Lucide Icons + Vitest（**5 条自动化单测，含 5,000 字脱敏性能基准**）
- **后端**：Python 3.12 + FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite 3 + Pytest (`--cov-branch`) + Ruff（**32 条单元与集成测试，语句+分支综合覆盖率 95%，0 告警**）
- **工程与建模**：Draw.io（UML 用例图 / 中英双语类图 / 带激活条时序图 / 系统架构与 9 模块无环 DAG 依赖图 / 3NF E-R 图）、Git Flow（`main/dev/feature/*` + Annotated Tags 配置基线）、GitHub Issues 缺陷闭环与 GitHub Actions CI（`.github/workflows/ci.yml`）

## 4. 项目目录结构

```text
resume-workbench/
├── README.md                     # 项目说明文档（v1.1.0）
├── .github/workflows/ci.yml      # GitHub Actions 持续集成流水线（Ruff + Pytest分支覆盖 + Vitest + Build）
├── .gitignore                    # Git 忽略规则
├── start.ps1                     # Windows 一键启动脚本（自动环境/端口检查并拉起前后端）
├── hello_world.py / .js          # 实验 1：Python 与 Node.js 环境验证程序
├── backend/                      # 后端模块化代码（Python / FastAPI / SQLAlchemy / SQLite）
│   ├── pyproject.toml            # PEP 8 / Ruff 代码规范与 Pytest 配置（v1.1.0）
│   ├── requirements.txt          # 后端精确依赖清单（含 httpx2 零警告测试客户端）
│   ├── demo_lab06.py             # 实验 6：核心模块跨接口联调演示脚本
│   ├── scripts/benchmark_perf.py # SRS 4.2 自动化性能与峰值压测基准脚本
│   ├── tests/                    # 实验 8 & 9：Pytest 单元测试（19 条）+ API 集成测试（13 条）
│   └── app/
│       ├── main.py               # FastAPI 应用工厂（v1.1.0）、本地 CORS 白名单与全局异常映射
│       ├── core/                 # 数据库引擎工厂、增量列迁移与领域异常定义
│       ├── models/               # SQLAlchemy ORM 实体（满足 3NF，5 张核心表）
│       ├── routers/              # 薄层 RESTful API 路由（22 个端点）
│       ├── schemas/              # Pydantic v2 DTO 与参数校验契约
│       └── services/             # 领域服务（M1/M2/M3/M6/M6-S）与顶层外观服务（BackupService/SeedService）
├── frontend/                     # 实验 10 & v1.1：Vue 3 + TypeScript + Tailwind CSS 交互式前端
│   ├── package.json              # 前端依赖与构建/测试脚本（v1.1.0）
│   ├── vite.config.ts            # Vite 构建（127.0.0.1 IPv4 绑定）与 /api 反向代理配置
│   └── src/
│       ├── App.vue               # 三栏式可交互简历工作台主界面
│       ├── api/client.ts         # 强类型 REST API 客户端
│       ├── components/           # A4 画布（6 套模板 + ResumeSectionHeader）、ThemePanel、各业务弹窗
│       ├── types/resume.ts       # 前端领域类型与 6 套预设模板元数据
│       └── utils/                # 纯浏览器三阶段策略模式脱敏管道与 Vitest 单元/性能测试
└── docs/
    ├── lab01-plan.md             # 实验 1：项目管理计划（SPMP / FP 估算 / WBS / 甘特图 / 风险 / 敏捷回顾）
    ├── lab02/                    # 实验 2：需求调研、可验证需求清单与标准格式 SRS v1.1（含 DFD / RTM / 变更单）
    ├── lab03/                    # 实验 3：2 张 Draw.io UML 用例图与详细用例规约
    ├── lab04/                    # 实验 4：系统架构图、9 模块无环 DAG 依赖图、组件/部署图与概要设计说明书
    ├── lab05/                    # 实验 5：双语类图、2 张时序图、3NF E-R 图、状态/泳道活动图与详细设计说明书
    ├── lab06/                    # 实验 6：编码规范、代码审查检查表、代码重构前后日志与设计模式映射报告
    ├── lab07/                    # 实验 7：Git Flow 分支协作规范、真实冲突解决实录与软件配置管理（SCI/基线）
    ├── lab08/                    # 实验 8：单元测试报告（语句+分支覆盖、McCabe 环路复杂度、黑盒等价类/边界值/决策表）
    ├── lab09/                    # 实验 9：API 集成测试、GitHub Issues 闭环、安全/性能基准与正交兼容性测试报告
    └── lab10/                    # 实验 10：综合项目交付（实施/培训/验收三支柱）、答辩演示脚本与软件维护演化规划
```

## 5. 从空目录启动（Windows）

准备 Git、Python 3.10 或更高版本（含 `venv` 和 `pip`），以及带 npm 的 Node.js 20.x 或 22 及以上版本。首次安装依赖需要联网。打开 PowerShell，在用于存放作业的空目录运行以下命令：

```powershell
git clone https://github.com/nightingale-2025/resume-workbench.git
cd resume-workbench
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

如果已下载并解压源码，在包含 `start.ps1` 的目录直接执行最后一行即可。`-ExecutionPolicy Bypass` 仅对本次 PowerShell 进程生效。

脚本会自动创建 `backend/.venv`，安装 `backend/requirements.txt` 指定版本的后端依赖，再按 `frontend/package-lock.json` 执行 `npm ci`。再次启动会复用已安装的依赖。看到“工作台已就绪”后，打开 [简历工作台](http://127.0.0.1:5173)，点击“加载演示数据”即可体验两份岗位简历，也可访问 [Swagger API 文档](http://127.0.0.1:8000/docs)。

演示期间保持终端打开，按 **Ctrl+C** 停止前后端。若提示端口被占用，先关闭占用 8000 或 5173 的服务再重试。个人数据保存在 `backend/resume_workbench.db`。

## 6. 运行自动化检查与性能基准

首次启动完成后，在仓库根目录另开 PowerShell：

```powershell
# 后端：静态检查 + 单元/集成测试（含分支覆盖率与 HTML 报告）+ 峰值性能压测
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe --cov=app --cov-branch --cov-report=term-missing --cov-report=html
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe scripts\benchmark_perf.py

# 前端：Vitest 本地脱敏与性能测试 + TypeScript 严格校验与生产构建
cd ..\frontend
npm.cmd test
npm.cmd run build
```
