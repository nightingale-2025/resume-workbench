# 实验 5：系统详细设计说明书

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**文档版本**：v1.2（对齐 v1.2.0 实现代码与第 6–7 讲 UML/OOAD 规范）  
**编写日期**：2026-11-03（2026-12-23 同步修订）  
**前置基线**：[实验 4 系统概要设计说明书（v1.2）](../lab04/high-level-design.md)

---

## 1. 核心模块面向对象类设计

### 1.1 类图与设计模式说明
- **Draw.io 专业源文件**：[class-diagram.drawio](class-diagram.drawio)（严格遵循第 6 讲 P3 领域模型规范：不将外键画作属性，而以带两端多重性与角色名的关联表达；统一使用标准构造型 `<<use>>` / `<<create>>`）
- **概念领域模型与代码分层实现映射说明**：本类图在分析/设计视图中采用充血领域模型清晰表达实体职责；在 Python/SQLAlchemy 工程落地时，数据实体层（`app/models/entities.py`）承载纯持久化状态，对应业务操作分别收敛于领域服务类（`ProfileService` / `ExperienceService` / `ResumeService`）与纯策略管道（前后端 `LocalRedactionPipeline` + `scan()` 接口），以兼顾 ORM 序列化简洁性与单测解耦。
- 本类图覆盖系统两大最核心业务域，完整运用了 UML 的**继承（Inheritance）、聚合（Aggregation）、组合（Composition）、关联（Association）与依赖（Dependency）**五类关系：
  1. **组合（`Resume ◆── ResumeItem`）**：`ResumeItem` 的生命周期完全依附于所属 `Resume`，删除简历时关联明细随之销毁；
  2. **关联（`ResumeItem ──> Experience`、`UserProfile ── Resume`）**：`ResumeItem` 仅持有对母库 `Experience` 的引用，并通过 `resolveTitle()` / `resolveContent()` 实现“覆写优先、默认继承母库”的动态合并；
  3. **聚合（`LocalRedactionPipeline ◇── RedactionRuleStrategy`）**：脱敏管道动态聚合多个独立脱敏策略对象，策略可由版本更新内置提供或由用户导入社区规则包注册；
  4. **继承（`ProfilePiiRule` / `BuiltinRegexRule` / `CustomDictRule` ──▷ `RedactionRuleStrategy`，以及 v1.2 `McpJobsAdapter` / `OfflineDemoAdapter` ──▷ `JobSourceAdapter`）**：统一抽象 `scan(text)` 与 `searchJobs()` 策略契约，新增脱敏规则或招聘数据源均无需修改主流程（符合开闭原则 OCP）；
  5. **v1.2 新增组合与依赖（`JobPosting ◆── GapAnalysis`、`GapAnalysis ···> OpenAICompatibleClient`、`ResumeIntakeService ···> OpenAICompatibleClient`）**：诊断报告与目标岗位生命周期绑定（`ON DELETE CASCADE`），模型网关通过 `X-LLM-API-Key` 按次透传密钥且绝不落库。

```mermaid
classDiagram
    class UserProfile["UserProfile（个人基础信息）"] {
        -int id "主键ID"
        -str name "姓名"
        -str phone "手机号"
        -str email "电子邮箱"
        -str avatarDataUrl "证件照Base64"
        +validateContacts() bool
        +getExplicitPiiValues() list
    }
    class Resume["Resume（多岗位简历版本）"] {
        -int id "简历ID"
        -str title "简历名称"
        -str jobCategory "岗位分类"
        -str templateId "6套模板ID"
        +duplicate(newTitle) Resume
        +replaceItemsAtomic(items) void
        +toRenderDTO() ResumeRenderDTO
    }
    class ResumeItem["ResumeItem（简历-经历关联项）"] {
        -int id "关联ID"
        -int sortOrder "拖拽排序号"
        -str overrideTitle "覆写标题"
        -str overrideContentMd "覆写正文"
        +resolveTitle(exp) str
        +resolveContent(exp) str
        +resetToMaster() void
    }
    class Experience["Experience（经历素材母库）"] {
        -int id "经历ID"
        -str category "经历种类"
        -str title "经历标题"
        -str startDate "开始年月"
        -str endDate "结束年月"
        -str contentMd "详情正文"
        +validateDateRange() bool
        +matchesQuery(q, cat) bool
    }
    class LocalRedactionPipeline["LocalRedactionPipeline（本地脱敏管道）"] {
        -list strategies "策略链"
        +registerStrategy(s) void
        +execute(dto, opts) RedactionResult
        +attachPrompt(md, presetId) str
    }
    class RedactionRuleStrategy["RedactionRuleStrategy（脱敏策略基类）"] {
        <<abstract>>
        #str ruleName "规则名称"
        #bool enabled "启用状态"
        +scan(text)* list
    }
    class ProfilePiiRule["ProfilePiiRule（个人信息规则）"] {
        +scan(text) list
    }
    class BuiltinRegexRule["BuiltinRegexRule（内置正则规则）"] {
        +scan(text) list
    }
    class CustomDictRule["CustomDictRule（自定义词典规则）"] {
        -str pattern "词条或正则"
        -str matchType "匹配模式"
        +scan(text) list
        +validateRegex() bool
    }
    class RedactionResult["RedactionResult（脱敏输出结果）"] {
        +str originalMarkdown "原始文本"
        +str redactedMarkdown "脱敏文本"
        +int totalHits "命中总数"
        +buildDiffSegments() list
    }

    UserProfile "1" -- "0..*" Resume : 拥有
    Resume "1" *-- "0..*" ResumeItem : 组合
    ResumeItem "0..*" --> "1" Experience : 引用
    LocalRedactionPipeline ..> Resume : <<use>>
    LocalRedactionPipeline ..> RedactionResult : <<create>>
    LocalRedactionPipeline "1" o-- "0..*" RedactionRuleStrategy : 聚合
    RedactionRuleStrategy <|-- ProfilePiiRule : 继承
    RedactionRuleStrategy <|-- BuiltinRegexRule : 继承
    RedactionRuleStrategy <|-- CustomDictRule : 继承
```

---

## 2. 关键业务时序设计

### 2.1 时序图 1：拖拽编排简历与原子事务保存
- **Draw.io 专业源文件**：[sequence-drag-save.drawio](sequence-drag-save.drawio)
- **完整流程覆盖**：左侧拖入经历 → `alt` 去重校验 → 本地状态重算与 A4 重绘 → 可选局部覆写 → `PUT /api/resumes/{id}/items` → SQLAlchemy 单事务更新 → `alt` 成功 `COMMIT` 或异常 `ROLLBACK` 并提示重试。

```mermaid
sequenceDiagram
    actor U as 求职/升学用户
    participant V as ResumeCanvas(Vue DnD)
    participant S as WorkbenchState(Vue 3)
    participant A as FastAPI ResumeService
    participant D as SQLite DB(事务)

    U->>+V: 1. 拖入经历卡片 (expId)
    V->>+S: 2. addOrReorderItem(expId)
    alt 经历已存在于当前简历
        S-->>V: 返回重复状态
        V-->>U: Toast 提示“已在当前简历中”
    else 未重复
        S-->>-V: 更新响应式状态并重绘 A4 预览
    end
    deactivate V
    U->>+V: 3. 局部覆写(可选)并触发保存
    V->>+S: 4. persistResumeItems(resumeId)
    S->>+A: 5. PUT /api/resumes/{id}/items
    A->>+D: 6. BEGIN TX (清理旧关联并批量写入)
    alt 校验通过
        D-->>A: COMMIT 成功
        A-->>S: HTTP 200 + ResumeRenderDTO
        S-->>V: 刷新画布数据
        V-->>U: 提示“编排已保存”
    else 参数非法或异常
        D-->>-A: ROLLBACK
        A-->>-S: HTTP 400 / 422
        S-->>-V: 触发错误与状态回滚
        V-->>-U: 提示失败并允许重试
    end
```

### 2.2 时序图 2：本地隐私脱敏对比预览与 AI 协作导出
- **Draw.io 专业源文件**：[sequence-local-redaction.drawio](sequence-local-redaction.drawio)
- **安全边界保障**：全流程在浏览器本地安全沙箱内完成，无任何外发网络请求；严格逐层交互（经由 `RedactionModal` 调用 `Clipboard API`），以 `loop` 片段遍历三阶段策略链。

```mermaid
sequenceDiagram
    actor U as 求职/升学用户
    participant M as RedactionModal
    participant P as LocalRedactionPipeline
    participant R as RedactionRuleStrategy
    participant C as Clipboard API

    U->>+M: 1. 点击“本地脱敏给 AI”
    M->>+P: 2. execute(resumeDTO, promptPresetId)
    P->>P: 3. renderResumeToMarkdown(resumeDTO)
    loop 遍历已启用策略链(ProfilePII→内置正则→自定义词典)
        P->>+R: 4. strategy.scan(originalMd)
        R-->>-P: 5. 返回候选命中 RawMatch[]
    end
    P-->>-M: 6. 返回 RedactionResult(含零残留审计)
    M-->>-U: 7. 渲染左右原文/脱敏高亮对比视图
    opt 用户勾选附加 AI 润色 Prompt
        M->>P: 8. 拼接所选 Prompt 前缀生成 exportPayload
    end
    U->>+M: 9a. 点击“一键复制”
    M->>+C: 9b. navigator.clipboard.writeText(exportPayload)
    alt 写入成功
        C-->>M: Promise resolved
        M-->>U: Toast 提示“复制成功，可粘贴至外部 AI”
    else 剪贴板权限受限
        C-->>-M: Promise rejected
        M-->>-U: 自动选中文本框，提示 Ctrl+C 手动复制
    end
```

### 2.3 时序图 3：MCP 跨平台岗位采集筛选与双门禁脱敏 AI 差距诊断（v1.2 新增）
- **Draw.io 专业源文件**：[sequence-job-radar-and-gap-analysis.drawio](sequence-job-radar-and-gap-analysis.drawio)
- **双门禁与治理保障**：采集侧内置 10 分钟热缓存 / 2 分钟空缓存 / 24 小时过期兜底与局部成功降级；AI 诊断侧强制先经浏览器 M6 本地脱敏并审计零残留，再由后端 `core/pii.py` 二次复核（残留明文 PII 直接返回 HTTP 422 拒发），无 Key 或超时时优雅降级 `local_rules`。

```mermaid
sequenceDiagram
    actor U as 求职/升学用户
    participant W as Vue 工作台(Radar/GapPanel)
    participant M6 as M6 LocalRedaction(浏览器沙箱)
    participant BE as FastAPI(Job/GapService)
    participant MCP as McpJobsAdapter(stdio)
    participant LLM as OpenAICompatibleClient

    U->>+W: 1. 多选关键词点击“拉取岗位”
    W->>+BE: 2. POST /api/jobs/collect
    alt 命中热缓存或冷却降级
        BE-->>W: 返回 cached/stale 岗位与诊断
    else 实时采集
        BE->>+MCP: mcp_search_jobs(keywords, city)
        MCP-->>-BE: 返回原始岗位与平台诊断
        BE-->>-W: 清洗/脱敏JD邮箱/预设过滤入库并返回审计回执
    end
    W-->>-U: 展示入库岗位与淘汰原因
    U->>+W: 3. 选中目标岗位点击“AI 分析差距”
    W->>+M6: 4. 第一门禁：本地三阶段脱敏 + 残留审计
    M6-->>-W: 5. 返回零 PII 脱敏简历 Markdown
    W->>+BE: 6. POST /api/jobs/{id}/gap-analysis (仅脱敏稿 + Header Key)
    alt 后端第二门禁检出明文 PII
        BE-->>W: HTTP 422 直接拦截（绝不触达外部模型）
    else 零 PII 通过
        alt 已配置 Endpoint/Key
            BE->>+LLM: 发送零 PII 脱敏稿（按次透传 Key 不落库）
            LLM-->>-BE: 返回结构化三层缺口 JSON
        else 无 Key 或超时
            BE->>BE: 优雅降级 local_rules 规则引擎
        end
        BE-->>-W: 落库 gap_analyses (零Key) 并返回 HTTP 201
    end
    W-->>-U: 展示匹配/漏选/覆写建议/P0-P1计划（支持一键写回简历）
```

---

## 3. 数据库 E-R 图设计与第三范式（3NF）证明（v1.2.0 · 9 张表）

### 3.1 物理 E-R 图
- **Draw.io 专业源文件**：[er-diagram.drawio](er-diagram.drawio)（已升级至全部 9 张 3NF 核心表）

```mermaid
erDiagram
    user_profile ||--o{ resumes : "拥有 (1:N CASCADE)"
    user_profile ||--o{ redaction_rules : "配置 (1:N CASCADE)"
    resumes ||--o{ resume_items : "包含 (1:N CASCADE)"
    experiences ||--o{ resume_items : "被引用 (1:N CASCADE)"
    job_filter_presets |o--o{ job_postings : "筛选命中 (SET NULL)"
    resumes |o--o{ job_postings : "定向绑定 (SET NULL)"
    job_postings ||--o{ gap_analyses : "生成诊断 (1:N CASCADE)"
    resumes |o--o{ gap_analyses : "比对基准 (SET NULL)"

    user_profile {
        INTEGER id PK
        VARCHAR name
        VARCHAR phone
        VARCHAR email
        TEXT avatar_data_url
    }
    experiences {
        INTEGER id PK
        VARCHAR category
        VARCHAR title
        VARCHAR start_date
        TEXT content_md
        TEXT tags_json
    }
    resumes {
        INTEGER id PK
        INTEGER profile_id FK
        VARCHAR title
        VARCHAR job_category
        VARCHAR template_id
    }
    resume_items {
        INTEGER id PK
        INTEGER resume_id FK
        INTEGER experience_id FK
        INTEGER sort_order
        VARCHAR override_title
        TEXT override_content_md
    }
    redaction_rules {
        INTEGER id PK
        INTEGER profile_id FK
        VARCHAR pattern
        VARCHAR replacement
        VARCHAR match_type
    }
    job_filter_presets {
        INTEGER id PK
        VARCHAR name UK
        TEXT keywords_json
        TEXT exclude_keywords_json
        INTEGER min_salary_k
        INTEGER max_work_years
    }
    job_postings {
        INTEGER id PK
        VARCHAR source_platform
        VARCHAR title
        VARCHAR company
        INTEGER salary_min_k
        VARCHAR status
        INTEGER filter_preset_id FK
        INTEGER linked_resume_id FK
    }
    job_fetch_cache {
        INTEGER id PK
        VARCHAR cache_key UK
        VARCHAR source_platform
        BOOLEAN is_empty
        DATETIME expires_at
        DATETIME stale_until
    }
    gap_analyses {
        INTEGER id PK
        INTEGER job_id FK
        INTEGER resume_id FK
        VARCHAR mode
        VARCHAR llm_model
        INTEGER match_score
        TEXT true_gaps_json
    }
```

### 3.2 第三范式（3NF）合规性逐级证明（9 表全覆盖）
1. **满足第一范式（1NF）与 JSON 列的工程权衡说明（对标第 7 讲 P143–144）**：9 张表均定义了唯一自增整型代理主键 `id`，所有核心关系与筛选/统计字段（如 `category`、`start_date`、`sort_order`、`salary_min_k`、`work_year_min`、`status`、`mode`）均为原子不可分标量；多对多关系严格拆分为独立的 `resume_items` 关联表。对于 `links_json`、`tags_json`、`theme_config_json`、`keywords_json` 与 `true_gaps_json` 等低频整体读写的数组/结构化配置列，在单用户 SQLite 场景下属于**有意识的反范式时空权衡**，且从不对其内部子字段建立关系外键。
2. **满足第二范式（2NF）**：9 张表均使用单列代理主键 `id`，并在 `resume_items` 对 `(resume_id, experience_id)` 建立 `uq_resume_exp`、在 `job_filter_presets.name` 与 `job_fetch_cache.cache_key` 建立唯一约束；所有非主属性均完全函数依赖于主键整体，无部分函数依赖。
3. **满足第三范式（3NF）**：
   - `resume_items` 仅存局部覆写差量，不冗余存储 `experiences` 属性；`resumes` 仅通过 `profile_id` 关联 `user_profile`；
   - `job_postings` 通过外键 `filter_preset_id` 与 `linked_resume_id`（`ON DELETE SET NULL`）引用预设与简历，不冗余拷贝预设条件或简历标题；`gap_analyses` 通过 `job_id`（`ON DELETE CASCADE`）与 `resume_id`（`ON DELETE SET NULL`）引用岗位与简历，且不持久化任何模型 API Key；
   - `job_fetch_cache` 独立存储采集 TTL 缓存与过期兜底快照，避免污染岗位主表。

### 3.3 物理建表 SQL（SQLite 3 DDL，v1.2 新增 4 表）
```sql
-- 原有 5 张核心表（user_profile / experiences / resumes / resume_items / redaction_rules）保持向后兼容，
-- v1.2.0 经 init_db() 自动增量创建以下 4 张表：

CREATE TABLE job_filter_presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(80) NOT NULL UNIQUE,
    keywords_json TEXT NOT NULL DEFAULT '[]',
    bonus_keywords_json TEXT NOT NULL DEFAULT '[]',
    exclude_keywords_json TEXT NOT NULL DEFAULT '[]',
    cities_json TEXT NOT NULL DEFAULT '[]',
    min_salary_k INTEGER NULL,
    max_work_years INTEGER NULL,
    education_levels_json TEXT NOT NULL DEFAULT '[]',
    job_types_json TEXT NOT NULL DEFAULT '[]',
    is_default BOOLEAN NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE job_postings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_platform VARCHAR(32) NOT NULL DEFAULT 'manual',
    external_id VARCHAR(128) NOT NULL DEFAULT '',
    title VARCHAR(120) NOT NULL,
    company VARCHAR(120) NOT NULL DEFAULT '',
    city VARCHAR(64) NOT NULL DEFAULT '',
    salary_text VARCHAR(64) NOT NULL DEFAULT '',
    salary_min_k INTEGER NULL,
    salary_max_k INTEGER NULL,
    work_year VARCHAR(32) NOT NULL DEFAULT '',
    work_year_min INTEGER NULL,
    education VARCHAR(32) NOT NULL DEFAULT '',
    job_type VARCHAR(32) NOT NULL DEFAULT '校招',
    job_category VARCHAR(64) NOT NULL DEFAULT '技术研发',
    source_url VARCHAR(500) NOT NULL DEFAULT '',
    jd_text TEXT NOT NULL DEFAULT '',
    extracted_skills_json TEXT NOT NULL DEFAULT '[]',
    coverage VARCHAR(32) NOT NULL DEFAULT 'manual_paste',
    cache_status VARCHAR(24) NOT NULL DEFAULT 'manual',
    fetched_at VARCHAR(32) NOT NULL DEFAULT '',
    match_score INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'inbox' CHECK (status IN ('inbox','shortlisted','tailored','archived')),
    filter_preset_id INTEGER NULL REFERENCES job_filter_presets(id) ON DELETE SET NULL,
    linked_resume_id INTEGER NULL REFERENCES resumes(id) ON DELETE SET NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE job_fetch_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key VARCHAR(128) NOT NULL UNIQUE,
    source_platform VARCHAR(32) NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '[]',
    is_empty BOOLEAN NOT NULL DEFAULT 0,
    fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    stale_until DATETIME NOT NULL
);

CREATE TABLE gap_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES job_postings(id) ON DELETE CASCADE,
    resume_id INTEGER NULL REFERENCES resumes(id) ON DELETE SET NULL,
    mode VARCHAR(24) NOT NULL DEFAULT 'local_rules' CHECK (mode IN ('local_rules','llm_enhanced')),
    llm_model VARCHAR(80) NOT NULL DEFAULT '',
    match_score INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    matched_requirements_json TEXT NOT NULL DEFAULT '[]',
    pool_missing_items_json TEXT NOT NULL DEFAULT '[]',
    override_suggestions_json TEXT NOT NULL DEFAULT '[]',
    true_gaps_json TEXT NOT NULL DEFAULT '[]',
    action_plan_json TEXT NOT NULL DEFAULT '[]',
    redacted_prompt_fallback TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

---

## 4. 核心模块处理流程图

### 4.1 本地隐私脱敏管道执行流程图（含重叠词处理与异常隔离）

```mermaid
flowchart TD
    Start([开始：接收 ResumeRenderDTO 与 RedactionOptions]) --> A[组装结构化明文 Markdown]
    A --> B[初始化策略链：ProfilePII → 内置正则 → 自定义精确词/正则]
    B --> C{还有未执行的已启用策略?}
    C -->|是| D[按词长降序/优先级取出下一条策略]
    D --> E{正则或匹配执行是否异常?}
    E -->|是| F[记录告警日志并跳过该条规则，防崩溃]
    F --> C
    E -->|否| G[扫描全部命中区间并按区间合并去重，避免嵌套二次替换]
    G --> H[将命中原文替换为占位符并追加 RedactionMatch 明细]
    H --> C
    C -->|否| I[统计 totalHits 并生成原文/脱敏对比高亮片段]
    I --> J{是否勾选附加 AI 润色 Prompt?}
    J -->|是| K[拼接目标岗位 AI 审阅 Prompt 前缀]
    J -->|否| L[直接以脱敏 Markdown 作为 exportPayload]
    K --> End([结束：返回 RedactionResult])
    L --> End
```

### 4.2 简历经历合并渲染与局部覆写回退流程图

```mermaid
flowchart TD
    S([开始：加载简历 resume_id]) --> Q1[查询 resumes 元数据与有序 resume_items]
    Q1 --> Q2[关联读取各 item 对应的母库 experiences 记录]
    Q2 --> Loop{遍历每条 resume_item}
    Loop -->|下一条| C1{override_title 非空?}
    C1 -->|是| T1[displayTitle = override_title]
    C1 -->|否| T2[displayTitle = experience.title]
    T1 & T2 --> C2{override_content_md 非空?}
    C2 -->|是| M1[displayContent = override_content_md, isOverridden = true]
    C2 -->|否| M2[displayContent = experience.content_md, isOverridden = false]
    M1 & M2 --> Loop
    Loop -->|遍历完毕| G[按 section_order_json 分组组装 ResumeRenderDTO]
    G --> E([结束：交付模板渲染层或本地脱敏管道])
```

---

## 5. UML 状态图、泳道活动图与核心类规约（对标第 6–7 讲）

### 5.1 简历条目覆写与岗位跟进状态图（第 6 讲 P22–25）

```mermaid
stateDiagram-v2
    [*] --> 未加入当前简历
    未加入当前简历 --> 继承母库态 : 拖入画布 / replace_items_atomic()
    继承母库态 --> 继承母库态 : 母库编辑自动同步 / 拖拽重排 sort_order
    继承母库态 --> 局部覆写态 : 编辑 override_title 或 override_content_md
    局部覆写态 --> 局部覆写态 : 再次微调覆写字段（母库不受影响）
    局部覆写态 --> 继承母库态 : 一键恢复母库 / reset_item_override()
    继承母库态 --> [*] : 移出画布或删除母库经历(CASCADE)
    局部覆写态 --> [*] : 移出画布或删除母库经历(CASCADE)
```

```mermaid
stateDiagram-v2
    [*] --> inbox : MCP采集 / 手动粘贴JD筛选入库
    inbox --> shortlisted : 标记重点关注
    shortlisted --> tailored : 完成双门禁差距诊断并绑定定向简历
    inbox --> tailored : 直接分析差距并定制简历
    inbox --> archived : 归档暂不投递
    shortlisted --> archived : 结束流程归档
    tailored --> archived : 投递完毕归档
    archived --> inbox : 重新激活跟进
```

### 5.2 带泳道的多岗位定制与本地脱敏活动图（第 6 讲 P16–20）

```mermaid
flowchart TB
    subgraph SW_USER["泳道 1：求职/升学用户"]
        A1(["开始"]) --> A2["筛选经历母库并拖入 A4 画布"]
        A2 --> A3{"需定向微调本岗表述?"}
        A3 -->|"是"| A4["填写局部覆写标题/正文"]
        A3 -->|"否"| A5["点击保存编排"]
        A4 --> A5
        A8["核对双栏脱敏差异与零残留提示"] --> A9["一键复制粘贴至外部 AI / 导出 PDF"] --> A10(["结束"])
    end
    subgraph SW_BE["泳道 2：FastAPI 后端 + SQLite"]
        B1["校验经历 ID 与唯一性"] --> B2{"事务提交成功?"}
        B2 -->|"是"| B3["返回最新 ResumeRenderDTO"]
        B2 -->|"否"| B4["ROLLBACK 并返回 400/422"]
    end
    subgraph SW_SANDBOX["泳道 3：浏览器本地安全沙箱"]
        C1["组装明文 Markdown（不含证件照）"] --> C2["执行三阶段策略链与区间去重"]
        C2 --> C3["运行 has_unredacted_pii 残留审计"]
    end

    A5 --> B1
    B3 --> C1
    C3 --> A8
```

### 5.3 核心类与关键操作规约表（第 7 讲 P27–34）

| 类 / 服务 | 关键操作签名 | 前置条件（Pre-condition） | 后置条件（Post-condition） |
| :--- | :--- | :--- | :--- |
| `ExperienceService` | `create_experience(payload)` | `title` 非空白、`start_date` 符合 `YYYY-MM`、非至今时 `end_date >= start_date` | 数据库新增记录并返回带主键 `id` 的 `ExperienceOut` |
| `ResumeService` | `replace_items_atomic(resume_id, payload)` | 目标简历存在、无重复 `experience_id`、全部引用经历存在于母库 | 单事务替换关联明细与板块顺序，返回最新 `ResumeRenderDTO`；异常时全量回滚 |
| `ResumeService` | `reset_item_override(resume_id, exp_id)` | `(resume_id, exp_id)` 关联项存在于 `resume_items` | `override_title` 与 `override_content_md` 置 `None`，恢复继承母库最新值 |
| `LocalRedactionPipeline` | `execute(resume, promptPresetId)` | 输入为合法只读 `ResumeRenderDTO` | 零外发产出脱敏 Markdown、差异高亮片段、命中计数与残留审计结论 |
| `BackupService` | `import_bundle(bundle)` | `schema_version ∈ {"1.0", "1.2"}`、经历 ID 无重复、简历引用无悬空外键 | 单事务原子重建全部业务表（向后兼容 v1.0 快照，绝不包含 API Key）；失败零污染原库 |
| `JobService`（M7, v1.2） | `collect_jobs(req)` / `ingest_jobs(req)` | 适配器合法；预设规则有效；URL 仅允许 `http/https` | 执行 TTL 缓存/平台冷却/降级与预设硬限制筛选，幂等写入 `job_postings` 并输出淘汰审计回执 |
| `GapAnalysisService`（M8, v1.2） | `run_gap_analysis(job_id, req, api_key)` | `redacted_resume_markdown` 须通过前端 M6 脱敏与后端二次 PII 审计（残留 PII 返 422） | 输出已匹配/部分命中、母库漏选/覆写建议/P0-P1 真缺口与零 PII Prompt，API Key 仅按次透传不落库 |
| `ResumeIntakeService`（M8-Intake, v1.2） | `extract_text_from_base64_file` / `parse_redacted_resume` | 文件须为合法 PDF/DOCX/MD/TXT；解析输入须经前端脱敏且后端复核零 PII | 内存提取不落盘；解析产出结构化经历草稿与推荐 MCP 求职关键词 |
