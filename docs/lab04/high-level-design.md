# 实验 4：系统概要设计说明书

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**文档版本**：v1.0  
**编写日期**：2026-10-27  
**前置基线**：[实验 2 SRS v1.0](../lab02/SRS.md)、[实验 3 UML 用例规约](../lab03/use-case-descriptions.md)

---

## 1. 系统架构设计

结合实验 2 的需求约束（单角色个人本地优先工作台、前后端分离、隐私脱敏纯本地执行、支持社区模板与规则扩展），本系统采用 **“前后端分离 + 后端三层分层架构（Controller / Service / Repository）+ 前端本地计算沙箱”** 的混合架构模式：

1. **展示与交互层（Vue 3 + TypeScript + Tailwind CSS）**：负责三栏工作台、拖拽交互、表单校验提示、A4 实时预览、打印输出及脱敏对比弹窗渲染，不承载持久化细节。
2. **前端状态与本地计算引擎层（Pinia + Local Engines）**：
   - `Pinia` 维护前端聚合视图状态；
   - **模板策略注册表**通过统一 `ResumeRenderDTO` 将简历数据与排版模板彻底解耦，天然支持版本下发及用户自装社区模板；
   - **本地隐私脱敏管道引擎**纯前端运行，确保原始敏感文本不上传任何外部 AI 或第三方服务器（满足 `NFR-02`）。
3. **后端应用服务层（FastAPI Controller + Service）**：
   - **Controller（Router）层**：仅处理 HTTP 请求解析、Pydantic 参数校验、状态码封装与 OpenAPI 文档生成；
   - **Service 业务逻辑层**：封装核心业务规则（日期合法性检查、版本克隆深拷贝、拖拽编排原子事务、自定义正则预编译校验）。
4. **数据访问与持久化层（SQLAlchemy ORM + SQLite 3）**：通过 ORM 参数化查询防范 SQL 注入，利用数据库事务与外键级联保障数据一致性（满足 `NFR-03`）。

---

## 2. 核心模块划分与高内聚低耦合设计

系统按业务边界划分为 **6 大核心功能模块**（其中脱敏模块按前后端职责拆分为前端脱敏引擎 `M6` 与后端规则词典存储 `M6-S`）及 **1 个公共基础设施层 `S1`**：

| 模块编号 | 模块名称 | 所在端 | 核心职责 | 对应需求 | 高内聚 / 低耦合设计要点 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M1** | 个人基础信息模块（Profile） | 前后端 | 读写个人身份与联系方式、格式校验 | FR-01 ~ FR-02 | 单实体独立管理；对外仅以只读方式向模板渲染与脱敏引擎提供显式 PII 源 |
| **M2** | 经历素材母库模块（ExperiencePool） | 前后端 | 经历 CRUD、按种类/日期/标签筛选排序 | FR-03 ~ FR-06 | 作为**单一事实源（SSOT）**位于领域底层，**不反向依赖 M3**，通过外键级联清理避免循环依赖 |
| **M3** | 多岗位简历版本模块（ResumeVersion） | 前后端 | 按岗位分类管理多份简历、克隆版本、局部覆写合并、关联事务保存 | FR-12 ~ FR-15 | 仅单向依赖 M2 的 `experience_id`，集中处理母库内容与单版本覆写的合并逻辑 |
| **M4** | 拖拽式工作台编排模块（WorkbenchComposer） | 前端 | 左库右画布拖拽加入/移出、板块与条目重排、调用保存接口 | FR-10 ~ FR-11 | 协调 M2、M3 与 M5 的交互编排层，自身不持久化数据、不耦合具体模板样式 |
| **M5** | 简历模板与排版渲染模块（TemplateRenderer） | 前端 | 内置 3 套模板与社区模板扩展渲染、主题微调、单页溢出检测、PDF 打印 | FR-07 ~ FR-09 | **策略模式**：只接收标准 `ResumeRenderDTO`，与后端接口和数据库**零耦合** |
| **M6 / M6-S** | 本地隐私脱敏与规则词典模块（LocalRedaction / RedactionRuleDict） | M6 前端 / M6-S 后端 | M6 本地执行正则+词典脱敏管道、差异高亮、AI Prompt 组装；M6-S 负责自定义词典与社区规则包 CRUD | FR-16 ~ FR-19 | **管道/责任链模式**：计算逻辑完全下沉至浏览器本地，仅通过只读快照消费简历文本，绝不修改原数据 |
| **S1** | 公共基础设施层（含整库 JSON 备份） | 后端 | Pydantic Schema 校验、ORM 事务管理、统一异常处理、整库 JSON 导入导出 | FR-20, NFR-02~03 | 沉淀横切关注点，避免业务模块重复编写校验与事务样板代码 |

---

## 3. 系统结构图与模块依赖图

### 3.1 系统架构与结构图
- **Draw.io 专业源文件**：[system-architecture.drawio](system-architecture.drawio)

```mermaid
flowchart TB
    subgraph L1[展示与交互层 - Vue 3 + Tailwind CSS]
        UI1[个人基础信息页]
        UI2[经历素材母库页]
        UI3[三栏拖拽工作台]
        UI4[本地脱敏对比弹窗]
        UI5[A4 预览与打印视图]
    end
    subgraph L2[前端状态与本地计算引擎层 - Pinia + Local Engines]
        CL1[Pinia 全局状态仓库]
        CL2[拖拽编排控制器]
        CL3[模板策略注册表]
        CL4[本地隐私脱敏管道引擎]
    end
    subgraph L3[后端应用服务层 - FastAPI]
        RT[RESTful API 路由与 Pydantic 校验层]
        S_P[ProfileService]
        S_E[ExperienceService]
        S_R[ResumeService]
        S_D[RedactionRuleService]
        S_B[BackupService]
        RT --> S_P & S_E & S_R & S_D & S_B
    end
    subgraph L4[数据访问与持久化层]
        ORM[SQLAlchemy ORM]
        DB[(SQLite 3 数据库)]
        ORM <--> DB
    end
    EXT1([浏览器打印引擎])
    EXT2([外部 AI 助手 - 仅脱敏文本])
    EXT3([社区模板/规则包 JSON])

    L1 <--> L2
    L2 <-->|REST JSON API| L3
    L3 <--> L4
    UI5 --> EXT1
    UI4 -.->|人工复制| EXT2
    EXT3 -.->|用户自装导入| L2
```

### 3.2 模块依赖图（严格无环 DAG）
- **Draw.io 专业源文件**：[module-dependency.drawio](module-dependency.drawio)
- **无冗余与无循环依赖说明**：
  - 拓扑层级严格单向：`{M4, M6} → {M5, M3, M1, M6-S} → {M2} → {S1}`；
  - 特别处理了“删除经历需清理简历引用”的潜在双向耦合：由数据库外键 `ON DELETE CASCADE` 自动清理 `resume_items`，并在删除前通过独立只读查询统计引用数，从而保证 **`M2` 绝不反向依赖 `M3`**；
  - `M5（模板渲染）` 不依赖 `S1（持久化层）`，新增或导入社区模板零后端侵入。

```mermaid
flowchart TD
    M4[M4 拖拽式工作台编排]
    M6[M6 本地隐私脱敏管道]
    M5[M5 模板策略与PDF渲染]
    M3[M3 多岗位简历版本]
    M1[M1 个人基础信息]
    M7[M6-S 脱敏规则词典]
    M2[M2 经历素材母库 SSOT]
    S1[S1 公共基础设施与持久化层]

    M4 -.->|DTO 渲染| M5
    M4 -.->|编排/保存| M3
    M4 -.->|筛选拖出| M2
    M6 -.->|只读聚合内容| M3
    M6 -.->|只读 PII 源| M1
    M6 -.->|加载规则词典| M7
    M3 -.->|引用 experience_id| M2
    M2 & M3 & M1 & M7 -.->|ORM/事务| S1
```

---

## 4. 模块间接口定义

### 4.1 前后端模块间 RESTful 接口契约

| 接口编号 | 所属模块 | HTTP 方法与路径 | 功能描述 | 核心输入（请求参数 / Body） | 核心输出（成功响应） | 典型异常码 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **API-01** | S1 | `GET /api/health` | 服务健康检查 | 无 | `{ "status": "ok", "version": "1.0.0" }` | 500 |
| **API-02** | M1 | `GET /api/profile` | 获取个人基础信息 | 无 | `ProfileOut`（姓名、手机、邮箱、城市、links 等） | 500 |
| **API-03** | M1 | `PUT /api/profile` | 更新个人基础信息 | `ProfileUpdate`（含格式校验） | `200 OK` + 更新后 `ProfileOut` | 422 |
| **API-04** | M2 | `GET /api/experiences` | 查询经历母库（筛选/排序/搜索） | Query: `category?`, `sort=date_desc\|date_asc`, `q?`, `tag?` | `ExperienceOut[]` 列表 | 422 |
| **API-05** | M2 | `POST /api/experiences` | 新增一条经历 | `ExperienceCreate`（种类、标题、起止日期、正文、标签） | `201 Created` + 新 `ExperienceOut` | 422 |
| **API-06** | M2 | `PUT /api/experiences/{id}` | 编辑指定经历 | Path `id` + `ExperienceUpdate` | `200 OK` + 更新后 `ExperienceOut` | 404, 422 |
| **API-07** | M2 | `GET /api/experiences/{id}/references` | 删除前查询被引用简历数 | Path `id` | `{ "experience_id": id, "referenced_resume_count": N }` | 404 |
| **API-08** | M2 | `DELETE /api/experiences/{id}` | 删除经历并级联清理引用 | Path `id` | `204 No Content` | 404 |
| **API-09** | M3 | `GET /api/resumes` | 获取简历版本列表 | Query: `job_category?` | `ResumeSummaryOut[]`（含已选条目数与更新时间） | 422 |
| **API-10** | M3 | `POST /api/resumes` | 创建新岗位简历版本 | `ResumeCreate`（标题、岗位分类、模板 ID） | `201 Created` + `ResumeDetailOut` | 422 |
| **API-11** | M3 | `GET /api/resumes/{id}` | 获取简历详情（含合并后经历明细） | Path `id` | `ResumeDetailOut`（元数据 + 有序 `ResumeItemMergedOut[]`） | 404 |
| **API-12** | M3 | `PUT /api/resumes/{id}` | 更新简历标题/分类/模板/主题/板块顺序 | Path `id` + `ResumeUpdate` | `200 OK` + `ResumeDetailOut` | 404, 422 |
| **API-13** | M3 | `POST /api/resumes/{id}/duplicate` | 一键克隆简历版本（深拷贝配置与明细） | Path `id` + 可选 `{ "title" }` | `201 Created` + 克隆后的 `ResumeDetailOut` | 404 |
| **API-14** | M3 | `DELETE /api/resumes/{id}` | 删除简历版本（不影响母库） | Path `id` | `204 No Content` | 404 |
| **API-15** | M3 / M4 | `PUT /api/resumes/{id}/items` | 原子保存拖拽后的经历顺序与局部覆写 | Path `id` + `{ "section_order": string[], "items": ResumeItemUpsert[] }` | `200 OK` + 最新 `ResumeDetailOut` | 400, 404, 422 |
| **API-16** | M6-S | `GET /api/redaction-rules` | 获取自定义脱敏规则列表 | Query: `enabled_only?` | `RedactionRuleOut[]` | 500 |
| **API-17** | M6-S | `POST /api/redaction-rules` | 新增单条自定义脱敏规则 | `RedactionRuleCreate`（`pattern`, `replacement`, `match_type`, `enabled`） | `201 Created` + `RedactionRuleOut` | 422 |
| **API-18** | M6-S | `POST /api/redaction-rules/import` | 批量导入社区正则规则包 JSON | `{ "rules": RedactionRuleCreate[] }` | `201 Created` + `{ "imported_count": N, "rules": [...] }` | 422 |
| **API-19** | M6-S | `PUT / DELETE /api/redaction-rules/{id}` | 更新/启停或删除脱敏规则 | Path `id` + `RedactionRuleUpdate` | `200 OK` / `204 No Content` | 404, 422 |
| **API-20** | S1 | `GET /api/backup/export` & `POST /api/backup/import` | 整库 JSON 导出与恢复导入 | 导入时提交完整 `BackupBundle` JSON | 导出返回 JSON 文件；导入返回恢复统计 | 422 |

### 4.2 前端核心模块内部接口定义（TypeScript 契约）

为保证前端各核心模块高内聚、易扩展且可独立单元测试，定义以下两个核心模块间接口：

#### 1. 模板渲染策略接口（`M4 → M5`）
```ts
/** M4 工作台传递给 M5 模板渲染层的标准只读 DTO */
export interface ResumeRenderDTO {
  profile: UserProfile;
  resumeTitle: string;
  jobCategory: string;
  sectionOrder: ExperienceCategory[];
  sections: Record<ExperienceCategory, MergedResumeItem[]>;
  themeConfig: {
    primaryColor: string;
    fontSizeScale: 'compact' | 'normal' | 'relaxed';
    pageMarginMm: number;
  };
}

/** 模板插件/内置模板统一注册契约（支持版本内置与社区扩展） */
export interface ResumeTemplateSpec {
  id: string;
  name: string;
  description: string;
  source: 'builtin' | 'community';
  component: Component; // 接收 props: { data: ResumeRenderDTO }
}
```

#### 2. 本地隐私脱敏管道接口（`M1 / M3 / M6-S → M6`）
```ts
export interface RedactionOptions {
  enableProfilePii: boolean;   // 自动脱敏基础信息姓名/手机/邮箱/链接
  enableBuiltinPhone: boolean; // 内置手机号正则
  enableBuiltinEmail: boolean; // 内置邮箱正则
  enableBuiltinIdCard: boolean;// 内置身份证正则
  enableBuiltinUrl: boolean;   // 内置 URL 正则
  customRules: RedactionRule[];// 来自 M6-S 的自定义与社区规则列表
  promptPresetId?: string;     // 可选 AI 润色 Prompt 模板
}

export interface RedactionMatch {
  ruleName: string;
  original: string;
  replacement: string;
  startIndex: number;
  endIndex: number;
}

export interface RedactionResult {
  originalMarkdown: string;
  redactedMarkdown: string;
  exportPayload: string;       // 拼接可选 AI Prompt 后的最终复制文本
  totalHits: number;
  matches: RedactionMatch[];   // 供对比视图高亮渲染
}

/** M6 纯函数脱敏管道入口（零网络请求、高可测性） */
export type RunLocalRedaction = (
  resume: ResumeRenderDTO,
  options: RedactionOptions
) => RedactionResult;
```
