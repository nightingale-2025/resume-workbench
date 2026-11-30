# Resume Workbench — 面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台

本项目为暨南大学网络空间安全学院《软件工程实验》课程设计项目。

## 1. 项目简介

针对求职/实习/保研过程中“多岗位简历版本难以同步维护”以及“将简历提交给外部 AI 润色存在个人隐私泄露风险”两大痛点，设计并实现一款前后端分离的可交互式个人简历工作台。

## 2. 核心功能规划

1. **经历素材母库**：统一录入与管理教育、实习、项目、科研、获奖等经历，支持按日期排序、按种类与标签筛选检索。
2. **结构化简历模板**：提供多套可切换的结构化简历排版模板（数据与样式解耦），支持 A4 标准打印与 PDF 导出。
3. **拖拽式简历编排**：支持从经历母库拖拽条目至当前简历画布，并在画布内自由拖拽调整板块与条目顺序。
4. **多岗位版本管理**：支持按不同求职岗位分类保存与克隆多份简历，在引用经历母库的同时支持单版本局部微调。
5. **本地隐私脱敏导出**：在本地基于内置正则规则与自定义敏感词词典对简历执行脱敏，提供原文/脱敏对比视图，一键导出可安全提交给 AI 辅助润色的 Markdown 文本。

## 3. 技术栈

- **前端**：Vue 3 + TypeScript + Vite + Tailwind CSS + Pinia + vuedraggable
- **后端**：Python + FastAPI + SQLAlchemy + SQLite
- **测试与工程化**：Vitest、Pytest、Git / GitHub、GitHub Actions

## 4. 目录结构

```text
resume-workbench/
├── README.md                     # 项目说明文档
├── .gitignore                    # Git 忽略规则
├── hello_world.py                # 实验 1：Python 环境验证程序
├── hello_world.js                # 实验 1：Node.js 环境验证程序
├── backend/                      # 后端模块化代码（Python / FastAPI / SQLAlchemy）
│   ├── pyproject.toml            # PEP 8 / Ruff 代码规范与 Pytest 配置
│   ├── requirements.txt          # 后端依赖清单
│   ├── demo_lab06.py             # 实验 6：核心模块跨接口联调演示脚本
│   ├── tests/                    # 实验 8：Pytest 单元测试与 TDD 用例集（97% 覆盖率）
│   └── app/
│       ├── main.py               # FastAPI 应用入口与全局领域异常映射
│       ├── core/                 # 数据库引擎工厂与领域异常定义
│       ├── models/               # SQLAlchemy ORM 实体（满足 3NF）
│       ├── routers/              # RESTful API 路由层（/api/profile /experiences /resumes /redaction-rules）
│       ├── schemas/              # Pydantic v2 DTO 与参数校验契约
│       └── services/             # 核心业务模块（M1/M2/M3/M6/M6-S）
└── docs/
    ├── lab01-plan.md             # 实验 1：初步课程设计与实验计划
    ├── lab02/                    # 实验 2：需求分析文档集
    │   ├── requirement-survey.md # 模拟需求调研报告（问卷 + 访谈）
    │   ├── requirements-list.md  # 功能性与非功能性需求清单（无歧义、可验证）
    │   └── SRS.md                # 需求规格说明书（SRS v1.0）
    ├── lab03/                    # 实验 3：UML 建模文档与图表
    │   ├── use-case-1-experience-and-workbench.drawio  # 用例图 1（Draw.io 源文件）
    │   ├── use-case-2-template-and-redaction.drawio    # 用例图 2（Draw.io 源文件）
    │   └── use-case-descriptions.md                    # UML 建模说明与 4 份详细用例规约
    ├── lab04/                    # 实验 4：系统概要设计文档与图表
    │   ├── system-architecture.drawio                  # 系统架构与结构图（Draw.io 源文件）
    │   ├── module-dependency.drawio                    # 模块依赖图（严格无环 DAG）
    │   └── high-level-design.md                        # 系统概要设计说明书（架构/模块/接口）
    ├── lab05/                    # 实验 5：系统详细设计文档与图表
    │   ├── class-diagram.drawio                        # 核心模块 UML 类图（中英双语注释版）
    │   ├── sequence-drag-save.drawio                   # 时序图 1：拖拽编排与原子事务保存
    │   ├── sequence-local-redaction.drawio             # 时序图 2：本地隐私脱敏与 AI 协作导出
    │   ├── er-diagram.drawio                           # 数据库物理 E-R 图（严格满足 3NF）
    │   └── detailed-design.md                          # 系统详细设计说明书（含 3NF 证明、DDL 与流程图）
    └── lab06/                    # 实验 6：编码规范与模块化编程文档
        └── coding-standards.md   # PEP 8 / Ruff 编码规范与模块解耦约定
    └── lab07/                    # 实验 7（指导书标实验 8）：版本控制与团队协作
        └── git-workflow-and-collaboration.md  # 分支策略、PR 审查规范与冲突解决实录
    └── lab08/                    # 实验 8（指导书标实验 9）：单元测试与 TDD
        └── unit-test-report.md   # 用例矩阵、TDD 红绿演进、真实 Bug 修复与 97% 覆盖率报告
    └── lab09/                    # 实验 9（指导书标实验 10）：集成测试与缺陷跟踪
        └── integration-test-report.md  # API 集成测试用例、GitHub Issues 缺陷闭环与全量覆盖率报告
```

## 5. 快速验证与运行

```bash
# 1. 实验 1：环境验证（Hello World）
python hello_world.py
node hello_world.js

# 2. 实验 6：编码规范检查（Ruff PEP 8）与核心模块跨接口联调演示
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe demo_lab06.py

# 3. 实验 8 & 9：运行全部单元测试 + API 接口集成测试并生成 HTML 覆盖率报告
.\.venv\Scripts\pytest.exe --cov=app --cov-report=term-missing --cov-report=html

# 4. 启动 FastAPI 本地后端服务与 Swagger 在线接口调试页面（http://127.0.0.1:8000/docs）
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```
