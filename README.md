# Resume Workbench — 面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台

本项目为暨南大学网络空间安全学院《软件工程实验》完整课程设计交付项目（覆盖实验 1 ~ 实验 10 全生命周期）。

## 1. 项目简介

针对求职/实习/保研过程中“多岗位简历版本难以同步维护”以及“将简历提交给外部 AI 润色存在个人隐私泄露风险”两大痛点，设计并实现一款前后端分离、本地优先的可交互式个人简历工作台。

## 2. 核心功能

1. **经历素材母库（SSOT）**：统一录入与管理教育、实习、项目、科研、获奖、技能六大类经历，支持按日期正/倒序、按种类筛选、关键词检索及删除前引用数预警与外键级联清理。
2. **结构化简历模板与 A4 PDF 导出**：内置 3 套风格鲜明的结构化模板（经典单栏 / 技术极简风 / 侧边双栏），数据与排版彻底解耦；支持主题色/字号/页边距微调、A4 单页溢出自动预警与 `@media print` 高清文字可选中 PDF 导出。
3. **拖拽式简历工作台与局部覆写**：左库右画布拖拽加入（防重复拦截）、画布内拖拽重排条目、调整板块顺序、支持单岗位简历局部覆写（Override）及一键恢复同步母库。
4. **多岗位版本管理**：支持按求职岗位分类创建、筛选、一键克隆与独立删除多份简历（绝不误删母库原经历）。
5. **本地隐私脱敏与 AI 协作导出**支持在浏览器内生成脱敏稿，并排高亮个人资料、内置正则和自定义词典匹配的内容。复制前会检查待复制文本中的已知姓名、联系方式和常见敏感模式，有命中时提示对应字段。可附带 4 套 AI 润色 Prompt。

## 3. 技术栈

- **前端**：Vue 3 + TypeScript + Vite + Tailwind CSS + Lucide Icons + Vitest
- **后端**：Python + FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite 3 + Pytest + Ruff
- **工程与建模**：Draw.io（UML 用例图/中英双语类图/时序图/架构与无环模块依赖图/3NF E-R 图）、Git Flow（`main/dev/feature/*`）与 GitHub Issues 缺陷跟踪

## 4. 项目目录结构

```text
resume-workbench/
├── README.md                     # 项目说明文档
├── .gitignore                    # Git 忽略规则
├── start.ps1                     # 一键启动脚本（同时拉起后端 FastAPI 与前端 Vite）
├── hello_world.py                # 实验 1：Python 环境验证程序
├── hello_world.js                # 实验 1：Node.js 环境验证程序
├── backend/                      # 后端模块化代码（Python / FastAPI / SQLAlchemy / SQLite）
│   ├── pyproject.toml            # PEP 8 / Ruff 代码规范与 Pytest 配置
│   ├── requirements.txt          # 后端依赖清单
│   ├── demo_lab06.py             # 实验 6：核心模块跨接口联调演示脚本
│   ├── tests/                    # 实验 8 & 9：Pytest 单元测试 + FastAPI 接口集成测试
│   └── app/
│       ├── main.py               # FastAPI 应用入口与全局领域异常映射
│       ├── core/                 # 数据库引擎工厂与领域异常定义
│       ├── models/               # SQLAlchemy ORM 实体（满足 3NF）
│       ├── routers/              # RESTful API 路由层（含演示数据装载与 JSON 备份导出）
│       ├── schemas/              # Pydantic v2 DTO 与参数校验契约
│       └── services/             # 核心业务模块（M1/M2/M3/M6/M6-S）
├── frontend/                     # 实验 10：Vue 3 + TypeScript + Tailwind CSS 交互式前端
│   ├── package.json              # 前端依赖与构建/测试脚本
│   ├── vite.config.ts            # Vite 构建与 /api 反向代理配置
│   └── src/
│       ├── App.vue               # 三栏式可交互简历工作台主界面
│       ├── api/client.ts         # 强类型 REST API 客户端
│       ├── components/           # A4 拖拽画布（3 套模板）、经历/资料弹窗、本地脱敏对比弹窗
│       ├── types/resume.ts       # 前端领域类型契约
│       └── utils/                # 纯浏览器本地隐私脱敏管道与 Vitest 单元测试
└── docs/
    ├── lab01-plan.md             # 实验 1：初步课程设计与实验计划
    ├── lab02/                    # 实验 2：需求调研、可验证需求清单与 SRS v1.0
    ├── lab03/                    # 实验 3：2 张 Draw.io UML 用例图与详细用例规约
    ├── lab04/                    # 实验 4：系统架构图、无环模块依赖图与概要设计说明书
    ├── lab05/                    # 实验 5：双语类图、2 张时序图、3NF E-R 图、DDL 与流程图
    ├── lab06/                    # 实验 6：PEP 8 / Ruff 编码规范说明书
    ├── lab07/                    # 实验 7：Git 分支协作规范与真实冲突解决实录
    ├── lab08/                    # 实验 8：单元测试、TDD 红绿演进与 Bug 修复报告
    ├── lab09/                    # 实验 9：API 集成测试与 GitHub Issues 闭环报告
    └── lab10/                    # 实验 10：综合项目交付清单、3 分钟答辩演示脚本与 Q&A
```

## 5. 从空目录启动（Windows）

准备 Git、Python 3.10 或更高版本（含 `venv` 和 `pip`），以及带 npm 的 Node.js 20.x 或 22 及以上版本。首次安装依赖需要联网。打开 PowerShell，在用于存放作业的空目录运行以下命令。

```powershell
git clone https://github.com/nightingale-2025/resume-workbench.git
cd resume-workbench
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

如果已下载并解压源码，在包含 `start.ps1` 的目录直接执行最后一行即可。`-ExecutionPolicy Bypass` 仅对本次 PowerShell 进程生效。

脚本会创建 `backend/.venv`，安装 `backend/requirements.txt` 指定版本的后端依赖，再按 `frontend/package-lock.json` 执行 `npm ci`。再次启动会复用已安装的依赖。看到“工作台已就绪”后，打开[简历工作台](http://127.0.0.1:5173)，点击“加载演示数据”即可体验两份岗位简历。也可以查看 [API 文档](http://127.0.0.1:8000/docs)。

演示期间保持终端打开，按 **Ctrl+C** 停止前后端。若提示端口被占用，先关闭占用 8000 或 5173 的服务再重试。个人数据保存在 `backend/resume_workbench.db`。

## 6. 运行自动化检查

首次启动完成后，在仓库根目录另开 PowerShell。

```powershell
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe --cov=app --cov-report=term-missing --cov-report=html

cd ..\frontend
npm.cmd test
npm.cmd run build
```
