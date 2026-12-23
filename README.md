# Resume Workbench — 面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台

本项目为暨南大学网络空间安全学院《软件工程实验》完整课程设计交付项目（当前版本 **v1.2.0**，在完整覆盖实验 1 ~ 实验 10 软工全生命周期的基础上，新增多源岗位雷达、预设规则过滤、方向趋势统计、双门禁隐私脱敏 AI 差距诊断与客观画像系统）。

## 1. 项目简介

针对高校学生在实习申请、秋招求职及保研升学过程中“多岗位简历版本难以同步维护”“将简历提交给外部 AI 润色存在个人隐私泄露风险”以及“海量招聘信息筛选低效、难以算清与目标岗位的真实差距”三大痛点，设计并实现一款前后端分离、本地优先（Local-First）、去管理员化的可交互式个人简历与求职工作台。

## 2. 核心功能（v1.2.0）

1. **经历素材母库（SSOT）**：统一录入与管理教育、实习、项目、科研、获奖、技能六大类经历，支持按日期正/倒序、按单一经历种类筛选、关键词/标签实时检索，以及删除前引用数预警与外键级联清理。
2. **6 套结构化简历模板与 A4 PDF 导出**：内置 6 套中式结构化预设模板（`capsule` 胶囊蓝灰经典 / `ribbon` 折角蓝金商务 / `classic` 极简学院线条 / `modern` 深栏中英商务 / `sidebar` 左竖条名片风 / `stripe` 双竖杠灰底条），数据与排版解耦；支持 6 色主题、字号、页边距、证件照压缩上传与显示开关、`75%–110%` 画布缩放、A4 单页溢出自动预警与 `@media print` 高清文字可选中 PDF 导出。
3. **拖拽式简历工作台与局部覆写**：左库右画布 HTML5 原生拖拽加入（防重复拦截）、画布内拖拽重排条目、调整板块顺序、支持单岗位简历局部覆写（Override）及一键恢复同步母库。
4. **多岗位版本管理**：支持按求职岗位分类创建、筛选、重命名、一键深拷贝克隆与独立删除多份简历（绝不误删母库原经历）。
5. **本地隐私脱敏与 AI 协作导出**：支持在浏览器本地通过三阶段策略管道（显式个人信息 → 内置正则 → 自定义敏感词典/社区规则包 JSON）生成脱敏稿，并排高亮对比差异与命中计数；复制前执行零敏感残留审计（`has_unredacted_pii`），支持附带 4 套 AI 润色 Prompt 一键复制。
6. **整库 JSON 备份与原子恢复**：支持一键导出整库 JSON 快照（含岗位池、筛选预设与历史差距报告，绝不含任何 API Key），在单个数据库事务内校验与原子全量恢复（100% 向后兼容 v1.0/v1.1 快照）。
7. **上传简历本地脱敏解析与真实 MCP 岗位雷达（M7 / M8-Intake，v1.2 新增）**：
   - 支持直接上传 **PDF / DOCX / Markdown / TXT 简历**（或手动录入经历），先经浏览器本地三阶段隐私脱敏，再由 AI / 本地规则提取结构化经历与求职关键词；
   - 通过交互式 **MCP stdio (JSON-RPC 2.0)** 真实对接本机 `mergedao/mcp-jobs@2.0.0`，支持优先拉起本机 **Google Chrome** 完成四大招聘平台扫码登录（关闭未登录窗口自动回收状态，支持再次点击重开）、**多关键词合并去重检索**与补全完整 JD（`mcp_job_detail`），并将合格岗位缓存至本地 SQLite 列表；
   - 内置参考 `mcp-jobs` 的 **10 分钟热缓存 / 2 分钟空缓存 / 24 小时 Stale 过期兜底**、分平台冷却限流与局部成功降级（`partial`）。
8. **双门禁脱敏 AI 差距诊断（M8，v1.2 新增）**：
   - **纵深防御双门禁**：前端先通过 `M6` 浏览器本地沙箱脱敏并按已知规则检查残留，后端转发前再执行二次 PII 审计（检出明文 PII 直接 `HTTP 422` 熔断拒发）；
   - **直接基于经历档案算清差距**：在「匹配分析」中选定岗位即可对照岗位原话产出已有优势、P0/P1 缺失项与补齐路线图；
   - **无锁定 AI 接入与降级**：支持 OpenAI 兼容协议（本地 Ollama 零出网 / DeepSeek / 通义千问 / 智谱），API Key 仅暂存 `sessionStorage` 按次透传绝不落库；无 Key 时自动降级为纯本地规则引擎 + 一键复制脱敏 Gap Prompt。

### 工作台导航

- **求职概览** 汇总岗位状态、岗位方向和技能。点击数字或图例查看对应岗位，点击书签关注岗位。推荐列表只显示待评估和重点关注的岗位。
- **岗位雷达** 支持多关键词搜索、平台登录、条件筛选和手动粘贴 JD。平台入口在侧栏。点击本次采集回执可看各平台反馈和过滤原因。
- **岗位库** 支持按状态、来源、关键词筛选和翻页。打开岗位后可记录跟进备注，修改后点击“保存备注”。状态和备注保存在岗位记录中。
- **岗位洞察** 按已收录岗位汇总方向、薪资下限、平台、城市和技能。技能按包含该标签的岗位数排序，日薪与时薪单列。
- **匹配分析** 可切换岗位和历史记录，在“能力缺口”“匹配证据”“行动计划”中查看结果。
- **经历档案** 支持上传、粘贴、分类检索和管理求职关键词。**简历编辑器** 单独提供版本、模板、排版和 PDF 导出，点“工作台”返回。
- 除独立编辑器外，可用 **Ctrl + K** 搜索岗位、公司、备注或经历。点击侧栏底部的设置按钮配置模型、遮盖规则和备份。

### 岗位筛选与隐私复核

- “筛选”中最低月薪以千元计，可填 0–500 的整数。年限上限可填 0–30 的整数，0 表示应届，留空表示不限。平台缺少薪资或年限时无法核对该条件。
- 默认要求标题、技能或 JD 至少命中一个检索词。可取消此项以查看平台推荐。检索完成后先显示“本次结果”，可切换到“查看全部缓存”。冷却回退和热缓存也使用本次筛选条件。
- 发送前请检查预览，尤其留意导师姓名、项目编号和战队名。内置规则能识别常见标签及部分同名重复值。没有标签的人名、内部代号和可识别项目请加入自定义脱敏词典。旧报告的提示词在读取和复制时重新检查，不会改写历史库或已导出的备份。整库备份含个人信息，请勿公开分享。
- 报告将“部分符合”和“已有优势”分开。展开优势条目可查看证据，复合要求请逐项与岗位原文核对。

## 3. 技术栈与质量指标

- **前端**：Vue 3 + TypeScript + Vite + Tailwind CSS v4 + Lucide Icons + Vitest（含脱敏、上传简历、经历档案与数字筛选测试，全前端零 `v-html`）
- **后端**：Python 3.12 + FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite 3 + `pypdf` + Pytest (`--cov-branch`) + Ruff（测试和覆盖率以本地或 CI 最新运行结果为准）
- **工程与建模**：Draw.io（UML 用例图 / 类图 / 时序图 / 系统架构与无环 DAG 依赖图 / 3NF E-R 图）、Git Flow（`main/dev/feature/*` + Annotated Tags 配置基线）、GitHub Issues 缺陷闭环与 GitHub Actions CI（`.github/workflows/ci.yml`）

## 4. 项目目录结构

```text
resume-workbench/
├── README.md                     # 项目说明文档（v1.2.0）
├── .github/workflows/ci.yml      # GitHub Actions 持续集成流水线（Ruff + Pytest分支覆盖 + Vitest + Build）
├── .gitignore                    # Git 忽略规则
├── start.ps1                     # Windows 一键启动脚本（自动环境/端口检查并拉起前后端）
├── hello_world.py / .js          # 实验 1：Python 与 Node.js 环境验证程序
├── backend/                      # 后端模块化代码（Python / FastAPI / SQLAlchemy / SQLite）
│   ├── pyproject.toml            # PEP 8 / Ruff 代码规范与 Pytest 配置（v1.2.0）
│   ├── requirements.txt          # 后端精确依赖清单（含 pypdf 与 httpx2 零警告测试客户端）
│   ├── demo_lab06.py             # 实验 6：核心模块跨接口联调演示脚本
│   ├── scripts/benchmark_perf.py # SRS 4.2 自动化性能与峰值压测基准脚本
│   ├── tests/                    # 实验 8 & 9 & v1.2：Pytest 单元与 API 集成测试套件（60+ 条，分支覆盖 >=85%）
│   └── app/
│       ├── main.py               # FastAPI 应用工厂（v1.2.0）、本地 CORS 白名单与全局异常映射
│       ├── core/                 # 数据库引擎工厂、增量迁移、领域异常与统一内置 PII 规则（pii.py）
│       ├── models/               # SQLAlchemy ORM 实体（满足 3NF，9 张核心表）
│       ├── routers/              # 薄层 RESTful API 路由（api.py + job_api.py，共 32 路径 / 43 接口）
│       ├── schemas/              # Pydantic v2 DTO 与参数校验契约（dto.py + job_dto.py）
│       └── services/             # 领域服务（M1~M3/M6/M6-S/M7/M8/M8-Intake）与顶层外观服务（Backup/Seed）
├── frontend/                     # 实验 10 & v1.2：Vue 3 + TypeScript + Tailwind CSS 交互式前端
│   ├── package.json              # 前端依赖与构建/测试脚本（v1.2.0）
│   ├── vite.config.ts            # Vite 构建（127.0.0.1 IPv4 绑定）与 /api 反向代理配置
│   └── src/
│       ├── App.vue               # 求职工作台多视图导航（概览/雷达/岗位库/洞察/分析/档案）、Ctrl+K 搜索
│       ├── ResumeEditor.vue      # 异步分包独立简历编辑器（6 套模板、拖拽编排、局部覆写与 PDF 导出）
│       ├── api/client.ts         # 强类型 REST API 客户端
│       ├── components/           # 岗位分布图/列表/分页、差距诊断、简历上传、设置抽屉、A4 画布与弹窗群
│       ├── types/                # 前端领域类型（resume.ts / job.ts）与 6 套预设模板元数据
│       └── utils/                # 纯浏览器脱敏管道、岗位筛选与工作台统计工具（含 16+ 条 Vitest 单测）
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

脚本会自动创建 `backend/.venv`，安装 `backend/requirements.txt` 指定版本的后端依赖，再按 `frontend/package-lock.json` 执行 `npm ci`。再次启动会复用已安装的依赖。看到“工作台已就绪”后，打开 [简历工作台](http://127.0.0.1:5173)，在空经历库中进入“简历编辑器”，点击“加载示例”即可体验两份岗位简历，也可访问 [Swagger API 文档](http://127.0.0.1:8000/docs)。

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
