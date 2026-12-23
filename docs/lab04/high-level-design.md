# 实验 4：系统概要设计说明书

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**文档版本**：v1.2（对齐 v1.2.0 实现代码与第 8 讲软件设计标准）  
**编写日期**：2026-10-27（2026-12-23 同步修订）  
**前置基线**：[实验 2 SRS v1.2](../lab02/SRS.md)、[实验 3 UML 用例规约](../lab03/use-case-descriptions.md)

---

## 1. 系统架构设计

结合实验 2 的需求约束（单角色个人本地优先工作台、前后端分离、隐私脱敏纯本地执行、支持社区模板与规则扩展），本系统采用 **“前后端分离 + 后端三层分层架构（Controller / Service / Repository）+ 前端本地计算沙箱”** 的混合架构模式：

1. **展示与交互层（Vue 3 + TypeScript + Tailwind CSS v4）**：负责三栏工作台、HTML5 原生拖拽交互、表单校验提示、A4 实时缩放预览、打印输出及脱敏对比弹窗渲染，不承载持久化细节。
2. **前端状态与本地计算引擎层（Vue 3 Composition API + Local Engines）**：
   - 使用 Vue 3 响应式 `ref` / `reactive` / `computed` 轻量维护工作台聚合视图状态（避免为单用户单页工具引入冗余状态框架）；
   - **6 套预设模板渲染器**（`ResumeCanvas` + `ResumeSectionHeader` + `ThemePanel`）仅消费标准只读 `ResumeRenderDTO`，与后端持久化层零耦合（预留社区模板 JSON 扩展点至 v2.0）；
   - **本地隐私脱敏管道引擎**（`LocalRedactionPipeline` 三阶段策略链）纯前端运行，确保原始敏感文本不上传任何外部 AI 或第三方服务器（满足 `NFR-02`）。
3. **后端应用服务层（FastAPI Controller + Service + Facade）**：
   - **Controller（Router）层**：仅处理 HTTP 请求解析、Pydantic v2 参数校验、状态码封装与 OpenAPI 文档生成；
   - **Service 业务逻辑层**：封装核心业务规则（日期合法性检查、版本克隆深拷贝、拖拽编排原子事务、自定义正则预编译校验）；
   - **顶层外观协调层（Facade）**：`BackupService` 与 `SeedService` 位于业务服务之上，统一协调多个域服务完成整库备份恢复与幂等演示初始化，避免底层基础设施反向依赖业务层。
4. **数据访问与持久化层（SQLAlchemy 2.x ORM + SQLite 3）**：通过 ORM 参数化查询防范 SQL 注入，利用数据库事务、联合唯一约束与外键级联保障数据一致性（满足 `NFR-03`）。

---

## 2. 核心模块划分与高内聚低耦合设计

系统按业务边界划分为 **9 个业务与交互功能模块**（`M1`~`M5`、前端脱敏引擎 `M6`、后端规则词典 `M6-S`、v1.2 新增岗位雷达与采集治理 `M7` 及双门禁 AI 差距诊断与简历解析 `M8`）、**1 个顶层外观协调模块 `F1`** 以及 **1 个底层公共基础设施层 `S1`**，共 **11 个节点**严格构成无环 DAG（已通过 Python AST 静态扫描验证 13 个后端服务 0 环路）：

| 模块编号 | 模块名称 | 所在端 | 核心职责 | 对应需求 | 高内聚 / 低耦合设计要点 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M1** | 个人基础信息模块（Profile） | 前后端 | 读写个人身份、联系方式、证件照 Data URL 及格式校验 | FR-01 ~ FR-02 | 单实体独立管理；对外导出 `to_profile_dto` 供 M3 复用，并向 M6 提供只读显式 PII 源 |
| **M2** | 经历素材母库模块（ExperiencePool） | 前后端 | 经历 CRUD、按种类/日期/标签筛选排序 | FR-03 ~ FR-06 | 作为**单一事实源（SSOT）**位于领域底层，**绝不反向依赖 M3/M7/M8**，通过外键级联清理避免循环依赖 |
| **M3** | 多岗位简历版本模块（ResumeVersion） | 前后端 | 按岗位分类管理多份简历、克隆版本、局部覆写合并与重置、关联事务保存 | FR-12 ~ FR-15 | 单向依赖 M1 与 M2，使用 `joinedload` 消除 N+1 查询，集中处理覆写合并逻辑 |
| **M4** | 商业级 7 视图工作台与简历编排模块 | 前端 | 7 个哈希视图导航（`#/overview`~`#/editor`）、`Ctrl+K` 快捷检索、HTML5 拖拽与设置抽屉 | FR-10 ~ FR-11, FR-28 | 按需异步懒加载 `ResumeEditor.vue` 降低首屏体积；组件遵循 SRP 拆分（`JobList`/`Distribution`/`Pager`/`SettingsDrawer`） |
| **M5** | 简历模板与排版渲染模块（TemplateRenderer） | 前端 | 6 套中式预设模板、主题/照片框微调、单页溢出检测、PDF 打印 | FR-07 ~ FR-09 | 抽离 `ResumeSectionHeader` 消除重复分支；仅接收只读 `ResumeRenderDTO`，与后端 `S1` **零耦合** |
| **M6 / M6-S** | 本地隐私脱敏与规则词典模块 | M6 前端 / M6-S 后端 | M6 本地三阶段策略链（10 类内置 PII + 跨字段裸词 + 词典）、双栏对比与残留审计；M6-S 负责词典 CRUD 与社区规则包 JSON | FR-16 ~ FR-19 | **策略 + 管道模式**：前后端共享统一内置规则集（`core/pii.py` ↔ `redactionEngine.ts`），零外发修改 |
| **M7** | 岗位雷达采集与筛选治理模块（v1.2 新增） | 后端 + 前端面板 | `JobService`、`McpJobsAdapter`、`JobNormalizer`：多关键词拉岗、Chrome 扫码登录、TTL 缓存冷却、预设硬过滤、完整 JD 补全与方向趋势 | FR-21 ~ FR-23, FR-27 | **策略适配器模式**：仅单向依赖 `S1`，参考技能由路由层只读传入，与 `M2`/`M3` 零直接依赖 |
| **M8** | 双门禁 AI 差距诊断与简历解析模块（v1.2 新增） | 后端 + 前端面板 | `GapAnalysisService`、`ResumeIntakeService`、`OpenAICompatibleClient`：本地文件纯文本提取、双门禁 PII 拦截、三层缺口诊断与零主观画像 | FR-24 ~ FR-26 | **双门禁 + 降级模式**：前端 M6 脱敏 + 后端 422 二次 PII 复核；API Key 仅请求头按次透传绝不落库；无 Key 自动降级本地规则引擎 |
| **F1** | 整库备份与演示外观协调模块（Facade） | 后端 | `BackupService`（整库 9 表 JSON 导出/原子恢复，兼容 v1.0，零密钥导出）与 `SeedService`（幂等演示数据装载） | FR-20 | **外观模式（Facade）**：处于顶层单向编排核心服务，严守分层原则绝不放在底层 `S1` |
| **S1** | 公共基础设施层 | 后端 | Pydantic v2 Schema、`core/pii.py` 统一内置 PII 规则、SQLAlchemy 9 表 ORM 事务与外键级联、增量列迁移 | NFR-02 ~ NFR-03 | 沉淀横切关注点，位于最底层仅被上层服务单向依赖（高扇入、零扇出） |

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
    subgraph L2["前端状态与本地计算引擎层 - Vue 3 Composition API + Local Engines"]
        CL1["Vue 3 响应式状态层"]
        CL2["HTML5 原生拖拽编排控制器"]
        CL3["6 套预设模板渲染与主题配置"]
        CL4["本地隐私脱敏策略管道引擎"]
    end
    subgraph L3["后端应用服务层 - FastAPI"]
        RT["RESTful API 路由与 Pydantic 校验层"]
        S_P["ProfileService"]
        S_E["ExperienceService"]
        S_R["ResumeService"]
        S_D["RedactionRuleService"]
        S_B["BackupService / SeedService (Facade)"]
        RT --> S_P & S_E & S_R & S_D & S_B
    end
    subgraph L4["数据访问与持久化层"]
        ORM["SQLAlchemy ORM"]
        DB[("SQLite 3 数据库")]
        ORM <--> DB
    end
    EXT1(["浏览器打印引擎"])
    EXT2(["外部 AI 助手 - 仅脱敏文本"])
    EXT3(["社区规则包 / 整库备份 JSON"])

    L1 <--> L2
    L2 <-->|"REST JSON API"| L3
    L3 <--> L4
    UI5 --> EXT1
    UI4 -.->|"人工复制"| EXT2
    EXT3 -.->|"用户导入/导出"| L2
```

### 3.2 模块依赖图（严格无环 DAG，11 节点拓扑已通过 AST 静态扫描验证）
- **Draw.io 专业源文件**：[module-dependency.drawio](module-dependency.drawio)
- **无冗余与无循环依赖说明**：
  - 拓扑层级严格单向：`{M4, F1, M8} → {M5, M3, M7, M6} → {M2, M1, M6-S} → {S1}`（Python AST 扫描 13 个后端服务 `Cycles: []`）；
  - 特别处理了“删除经历需清理简历引用”及“岗位关联简历”的潜在双向耦合：`resume_items` 采用 `ON DELETE CASCADE`、`job_postings.linked_resume_id` 与 `gap_analyses.resume_id` 采用 `ON DELETE SET NULL`，`M7` 仅单向依赖 `S1`，从而保证 **`M2` 绝不反向依赖 `M3`/`M7`/`M8`**；
  - `F1（BackupService / SeedService）` 位于顶层作为外观协调器向下调用核心域服务，彻底杜绝 `S1` 反向依赖业务层的分层倒置；
  - `M5（模板渲染）` 不依赖 `S1（持久化层）`，与后端彻底解耦。

```mermaid
flowchart TD
    M4["M4 商业级7视图工作台编排"]
    F1["F1 备份与演示外观协调 (Facade)"]
    M8["M8 双门禁AI差距诊断与简历解析"]
    M5["M5 6套模板与PDF渲染"]
    M3["M3 多岗位简历版本"]
    M7["M7 岗位雷达与采集治理"]
    M6["M6 本地隐私脱敏管道"]
    M2["M2 经历素材母库 SSOT"]
    M1["M1 个人基础信息"]
    M6S["M6-S 脱敏规则词典"]
    S1["S1 公共基础设施与持久化层 (9表3NF + core/pii.py)"]

    M4 -.->|"DTO 渲染"| M5
    M4 -.->|"编排/保存"| M3
    M4 -.->|"雷达/岗位库"| M7
    M4 -.->|"筛选拖出"| M2
    F1 -.->|"备份/初始化"| M3 & M7 & M1
    M8 -.->|"双门禁脱敏"| M6
    M8 -.->|"读取目标JD"| M7
    M8 -.->|"读取基准简历"| M3
    M6 -.->|"只读 PII 源"| M1
    M6 -.->|"加载词典"| M6S
    M6 -.->|"共享内置规则"| S1
    M3 -.->|"复用 ProfileDTO"| M1
    M3 -.->|"引用 experience_id"| M2
    M2 & M1 & M6S & M7 -.->|"ORM/事务"| S1
```

---

## 4. 模块间接口定义

### 4.1 前后端模块间 RESTful 接口契约

| 接口编号 | 所属模块 | HTTP 方法与路径 | 功能描述 | 核心输入（请求参数 / Body） | 核心输出（成功响应） | 典型异常码 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **API-01** | S1 | `GET /api/health` | 服务健康检查 | 无 | `{ "status": "ok", "version": "1.2.0" }` | 500 |
| **API-02** | M1 | `GET /api/profile` | 获取个人基础信息与证件照 | 无 | `ProfileDTO`（姓名、手机、邮箱、城市、links、`avatar_data_url`） | 500 |
| **API-03** | M1 | `PUT /api/profile` | 更新个人基础信息与证件照 | `ProfileDTO`（含格式与图片协议白名单校验） | `200 OK` + 更新后 `ProfileDTO` | 422 |
| **API-04** | M2 | `GET /api/experiences` | 查询经历母库（筛选/排序/搜索） | Query: `category?`, `sort=date_desc\|date_asc`, `q?`, `tag?` | `ExperienceOut[]` 列表 | 422 |
| **API-05** | M2 | `POST /api/experiences` | 新增一条经历 | `ExperienceCreate`（种类、标题、起止日期、正文、标签） | `201 Created` + 新 `ExperienceOut` | 422 |
| **API-06** | M2 | `PUT /api/experiences/{id}` | 编辑指定经历 | Path `id` + `ExperienceUpdate` | `200 OK` + 更新后 `ExperienceOut` | 404, 422 |
| **API-07** | M2 | `GET /api/experiences/{id}/references` | 删除前查询被引用简历数 | Path `id` | `{ "experience_id": id, "referenced_resume_count": N }` | 404 |
| **API-08** | M2 | `DELETE /api/experiences/{id}` | 删除经历并级联清理引用 | Path `id` | `204 No Content` | 404 |
| **API-09** | M3 | `GET /api/resumes` | 获取简历版本列表 | Query: `job_category?` | `ResumeSummary[]`（含已选条目数与更新时间） | 422 |
| **API-10** | M3 | `POST /api/resumes` | 创建新岗位简历版本 | `ResumeCreate`（标题、岗位分类、模板 ID） | `201 Created` + `ResumeRenderDTO` | 422 |
| **API-11** | M3 | `GET /api/resumes/{id}` | 获取简历详情（含合并后经历明细） | Path `id` | `ResumeRenderDTO`（元数据 + 主题配置 + 分组有序明细） | 404 |
| **API-12** | M3 | `PUT /api/resumes/{id}` | 更新简历标题/分类/模板/主题配置 | Path `id` + `ResumeUpdatePayload` | `200 OK` + `ResumeRenderDTO` | 404, 422 |
| **API-13** | M3 | `POST /api/resumes/{id}/duplicate` | 一键克隆简历版本（深拷贝配置与明细） | Path `id` + 可选 `{ "title", "job_category" }` | `201 Created` + 克隆后的 `ResumeRenderDTO` | 404 |
| **API-14** | M3 | `DELETE /api/resumes/{id}` | 删除简历版本（不影响母库） | Path `id` | `204 No Content` | 404 |
| **API-15** | M3 / M4 | `PUT /api/resumes/{id}/items` | 原子保存拖拽后的经历顺序与局部覆写 | Path `id` + `{ "section_order"?, "items": ResumeItemUpsert[] }` | `200 OK` + 最新 `ResumeRenderDTO` | 400, 404, 422 |
| **API-15b** | M3 / M4 | `DELETE /api/resumes/{id}/items/{exp_id}/override` | 一键清空局部覆写恢复继承母库 | Path `id`, `exp_id` | `200 OK` + 还原后的 `ResumeRenderDTO` | 404 |
| **API-16** | M6-S | `GET /api/redaction-rules` | 获取自定义脱敏规则列表 | Query: `enabled_only?` | `RedactionRuleOut[]` | 500 |
| **API-17** | M6-S | `POST /api/redaction-rules` | 新增单条自定义脱敏规则 | `CustomRedactionRuleDTO`（`pattern`, `replacement`, `match_type`, `enabled`） | `201 Created` + `RedactionRuleOut` | 422 |
| **API-18** | M6-S | `POST /api/redaction-rules/import` | 幂等批量导入社区正则规则包 JSON | `{ "rules": CustomRedactionRuleDTO[] }`（1~100 条） | `201 Created` + `{ "imported_count", "skipped_count", "rules" }` | 422 |
| **API-19** | M6-S | `PUT / DELETE /api/redaction-rules/{id}` | 更新/启停或删除脱敏规则 | Path `id` + `CustomRedactionRuleDTO` | `200 OK` / `204 No Content` | 404, 422 |
| **API-20** | F1 | `GET /api/backup/export` & `POST /api/backup/import` | 整库 JSON 导出与原子事务恢复 | 导入时提交完整 `BackupBundle` JSON（兼容 v1.0） | 导出返回快照；导入返回恢复统计 | 422 |
| **API-21** | F1 | `POST /api/seed-demo` | 幂等装载答辩演示数据 | 无 | `201 Created` + `{ "experiences", "resumes" }` | 500 |
| **API-22~25** | M7 | `GET/POST/PUT/DELETE /api/job-presets[/{id}]` | 岗位筛选预设限制 CRUD | `JobFilterPresetCreate`（必含词/排除词/城市/薪资/年限/学历/性质） | `JobFilterPresetOut` / `204` | 400, 404, 422 |
| **API-26a/b/c** | M7 | `GET /api/jobs/adapters`、`GET /api/mcp/status`、`POST /api/mcp/platform-login` | 探测数据源、实时检测 MCP 四平台登录态并拉起官方 Chrome 扫码窗口 | `McpPlatformLoginRequest` | `AdapterStatusOut[]` / `McpRuntimeStatusOut` / `202 Accepted` | 422, 500 |
| **API-27** | M7 | `POST /api/jobs/collect` | 执行 `mcp_jobs` / `offline_demo` 多关键词采集（支持 `match_any_keyword`）、缓存冷却降级与预设筛选推送 | `JobCollectRequest` | `JobCollectReportOut`（含淘汰原因与平台诊断） | 404, 422 |
| **API-28** | M7 | `POST /api/jobs/ingest` | 解析粘贴 JD 文本或外部 JSON 岗位数组并筛选推送 | `JobIngestRequest` | `JobCollectReportOut` | 404, 422 |
| **API-29~31b** | M7 | `GET/PATCH/DELETE /api/jobs[/{id}]`、`POST /api/jobs/{id}/enrich-detail` | 岗位池检索、状态/绑定简历/备注更新、删除与 `mcp_job_detail` 完整 JD 补全（自动脱敏招聘邮箱） | Query / `JobPostingUpdate` | `JobPostingOut[]` / `JobPostingOut` / `204` | 404, 422 |
| **API-32** | M7 | `GET /api/jobs/trends` | 方向判断数据看板（时间趋势/职类/技能词频/薪资/失效条件） | 无 | `JobTrendsOut` | 500 |
| **API-33** | M8 | `POST / GET /api/jobs/{id}/gap-analysis[es]` | 双门禁隐私脱敏 AI 差距诊断（API Key 仅经 `X-LLM-API-Key` 透传） | `GapAnalysisRequest`（仅脱敏文本） | `201 Created` `GapAnalysisOut`（含三层缺口与零 PII Prompt） | 404, 422 |
| **API-34** | M8 | `GET /api/profile/readiness` | 零主观打分客观画像指标、下一步具体动作与局限性声明 | Query: `resume_id?` | `ProfileReadinessOut` | 500 |
| **API-35a/b** | M8-Intake | `POST /api/resume-intake/extract-text`、`POST /api/resume-intake/parse` | 内存提取 PDF/DOCX/MD/TXT 简历纯文本（不落盘）与双门禁脱敏简历经历/关键词解析 | `ResumeFileExtractRequest` / `ResumeParseRequest` | `ResumeFileExtractOut` / `ResumeParseOut` | 422 |

> **v1.2.0 DAG 增量演化说明**：在原有 9 节点无环拓扑基础上，新增 **`M7（岗位采集、治理与方向统计，仅依赖 S1）`** 与 **`M8（双门禁脱敏 AI 差距诊断与客观画像，单向依赖 M6/M7/M3/M2/M1/S1）`**，形成 **11 节点严格无环 DAG**：`{M4, F1, M8} → {M6, M7, M5, M3, M1, M6-S} → {M2} → {S1}`。`job_postings.linked_resume_id` 与 `gap_analyses.resume_id` 使用外键 `ON DELETE SET NULL`，保持 `M2`/`M3` 零反向依赖。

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
    showPhoto?: boolean;
  };
}

/** 6 套内置预设模板元数据契约（v2.0 预留社区模板扩展点） */
export interface TemplatePresetMeta {
  id: 'capsule' | 'ribbon' | 'classic' | 'modern' | 'sidebar' | 'stripe';
  name: string;
  desc: string;
  defaultColor: string;
  accentColor?: string;
  badge: string;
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
  hasUnredactedPii: boolean;   // 零敏感残留审计标志
  residualPiiTypes: string[];  // 残留敏感字段类型明细
}

/** M6 纯函数脱敏管道入口（内部委托 LocalRedactionPipeline 策略链，零网络请求） */
export type RunLocalRedaction = (
  resume: ResumeRenderDTO,
  options: RedactionOptions
) => RedactionResult;
```

---

## 5. 系统设计目标权衡、组件/部署视图与边界条件策略（对标第 8 讲）

### 5.1 系统设计目标与工程权衡（第 8 讲 P42–46）

| 设计目标 | 优先级 | 工程权衡决策与取舍理由 |
| :--- | :---: | :--- |
| **隐私安全与可靠性** | 最高 | 牺牲云端多端实时同步，换取纯本地运行与脱敏零外发；使用单事务写库保障一致性 |
| **可维护性与可测试性** | 高 | 引入应用工厂 `create_app(database_url)` 与策略模式，换取 95% 语句+分支自动化覆盖率；放弃对单人轻量应用过度引入重型状态库（Pinia）与多层抽象仓库 |
| **性能与轻量化** | 中高 | 使用 SQLite 单文件库与 `joinedload` 预加载消除 N+1，牺牲高并发多写扩展性（单用户无需分布式锁），换取 P95 < 60ms 与 5 分钟零配置启动 |
| **易用性** | 高 | 6 套预设模板 + 实时溢出检测 + 一键演示数据，牺牲自由拖拽绝对坐标排版（避免 Word 式错位） |

### 5.2 UML 组件图与物理部署图（对标第 6 讲 P20–22 & 第 8 讲 P9–10）

```mermaid
flowchart LR
    subgraph NODE_BROWSER["节点 1：本地桌面浏览器（Chrome / Edge / Firefox）"]
        C_UI["<<component>>\nWorkbench SPA\n(App / ResumeCanvas / Modals)"]
        C_RED["<<component>>\nLocalRedactionPipeline\n(纯前端策略沙箱)"]
        C_API_CLIENT["<<component>>\nTyped API Client\n(fetch /api)"]
        C_UI -->|"使用"| C_RED
        C_UI -->|"使用"| C_API_CLIENT
    end

    subgraph NODE_LOCAL["节点 2：本地主机回环服务（127.0.0.1）"]
        C_VITE["<<component>>\nVite Dev/Static Server\n(:5173, /api 反向代理)"]
        C_FASTAPI["<<component>>\nFastAPI Uvicorn Server\n(:8000, CORS 白名单)"]
        C_ORM["<<component>>\nSQLAlchemy 2.x ORM"]
        DB_FILE[("<<artifact>>\nbackend/resume_workbench.db\n(SQLite 3 本地文件)")]
        C_VITE -->|"HTTP JSON"| C_FASTAPI
        C_FASTAPI -->|"ORM Session"| C_ORM
        C_ORM -->|"SQL / 事务"| DB_FILE
    end

    C_API_CLIENT -->|"HTTP 127.0.0.1:5173/api"| C_VITE
```

### 5.3 全局控制流与边界条件策略（对标第 8 讲 P48–51）
1. **启动与增量初始化**：`start.ps1` 先检查 Python/Node 版本与 `8000/5173` 端口占用，再按依赖哈希按需安装；后端 `create_app()` 启动时自动执行 `init_db()` 建表并幂等检查补齐 `user_profile.avatar_data_url` 列；首次访问 `GET /api/profile` 自动创建默认单用户记录。
2. **关闭与资源清理**：终端按 `Ctrl+C` 时 `start.ps1` 的 `finally` 块统一回收前后端子进程，避免残留僵尸进程占用端口；每个请求通过 `Depends(get_db)` 的 `try ... finally: session.close()` 归还连接。
3. **全局异常处理与降级**：后端注册三大领域异常处理器（`EntityNotFoundError → 404`、`DuplicateItemError → 400`、`ValidationDomainError → 422`）；前端脱敏管道捕获非法正则异常单条跳过防崩溃，剪贴板写入权限受限时自动降级为选中文本框提示 `Ctrl+C`。
