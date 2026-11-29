# 实验 5：系统详细设计说明书

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**文档版本**：v1.0  
**编写日期**：2026-11-03  
**前置基线**：[实验 4 系统概要设计说明书](../lab04/high-level-design.md)

---

## 1. 核心模块面向对象类设计

### 1.1 类图与设计模式说明
- **Draw.io 专业源文件**：[class-diagram.drawio](class-diagram.drawio)
- 本类图覆盖系统两大最核心业务域，完整运用了 UML 的**继承（Inheritance）、聚合（Aggregation）、组合（Composition）、关联（Association）与依赖（Dependency）**五类关系：
  1. **组合（`Resume ◆── ResumeItem`）**：`ResumeItem` 的生命周期完全依附于所属 `Resume`，删除简历时关联明细随之销毁；
  2. **关联（`ResumeItem ──> Experience`、`UserProfile ── Resume`）**：`ResumeItem` 仅持有对母库 `Experience` 的引用，并通过 `resolveTitle()` / `resolveContent()` 实现“覆写优先、默认继承母库”的动态合并；
  3. **聚合（`LocalRedactionPipeline ◇── RedactionRuleStrategy`）**：脱敏管道动态聚合多个独立脱敏策略对象，策略可由版本更新内置提供或由用户导入社区规则包注册；
  4. **继承（`ProfilePiiRule` / `BuiltinRegexRule` / `CustomDictRule` ──▷ `RedactionRuleStrategy`）**：采用策略模式统一抽象 `apply(text)` 契约，扩展新脱敏规则无需修改管道主流程（符合开闭原则 OCP）。

```mermaid
classDiagram
    class UserProfile["UserProfile（个人基础信息）"] {
        -int id "主键ID"
        -str name "姓名"
        -str phone "手机号"
        -str email "电子邮箱"
        +validateContacts() bool
        +getExplicitPiiValues() list
    }
    class Resume["Resume（多岗位简历版本）"] {
        -int id "简历ID"
        -int profileId "用户ID"
        -str title "简历名称"
        -str jobCategory "岗位分类"
        -str templateId "模板ID"
        +duplicate(newTitle) Resume
        +replaceItemsAtomic(items) void
        +toRenderDTO() ResumeRenderDTO
    }
    class ResumeItem["ResumeItem（简历-经历关联项）"] {
        -int id "关联ID"
        -int resumeId "所属简历ID"
        -int experienceId "引用经历ID"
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
        +apply(text)* list
    }
    class ProfilePiiRule["ProfilePiiRule（个人信息规则）"] {
        +apply(text) list
    }
    class BuiltinRegexRule["BuiltinRegexRule（内置正则规则）"] {
        +apply(text) list
    }
    class CustomDictRule["CustomDictRule（自定义词典规则）"] {
        -str pattern "词条或正则"
        -str matchType "匹配模式"
        +apply(text) list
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
    LocalRedactionPipeline ..> Resume : 只读依赖
    LocalRedactionPipeline ..> RedactionResult : 创建输出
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
    participant V as WorkbenchView
    participant S as ResumeStore(Pinia)
    participant A as FastAPI ResumeService
    participant D as SQLite DB(事务)

    U->>V: 1. 拖入经历卡片 (expId)
    V->>S: 2. addOrReorderItem(expId, idx)
    alt 经历已存在于当前简历
        S-->>U: 拦截并提示“已在当前简历中”
    else 未重复
        S-->>V: 更新顺序并重绘 A4 预览
    end
    U->>V: 3. 局部覆写(可选)并点击保存编排
    V->>S: 4. saveLayout(resumeId)
    S->>A: 5. PUT /api/resumes/{id}/items
    A->>D: 6. BEGIN TX (清理旧关联并批量写入)
    alt 校验通过
        D-->>A: COMMIT 成功
        A-->>S: HTTP 200 + ResumeDetailOut
        S-->>U: 提示“编排已保存”
    else 参数非法或异常
        D-->>A: ROLLBACK
        A-->>S: HTTP 400 / 422
        S-->>U: 提示失败并允许重试或回滚
    end
```

### 2.2 时序图 2：本地隐私脱敏对比预览与 AI 协作导出
- **Draw.io 专业源文件**：[sequence-local-redaction.drawio](sequence-local-redaction.drawio)
- **安全边界保障**：全流程在浏览器本地安全沙箱内完成，无任何外发网络请求；覆盖明文组装、三阶段脱敏策略链执行、命中位置统计与高亮对比、`opt` 拼接 AI 润色 Prompt 以及 `alt` 剪贴板写入与降级处理。

```mermaid
sequenceDiagram
    actor U as 求职/升学用户
    participant M as RedactionModal
    participant P as LocalRedactionPipeline
    participant R as RuleStrategies(本地)
    participant C as Clipboard API

    U->>M: 1. 点击“本地脱敏导出”
    M->>P: 2. execute(resumeDTO, enabledRules)
    P->>P: 3. 本地组装结构化明文 Markdown
    P->>R: 4. 依次执行 ProfilePII → 内置正则 → 自定义词典
    R-->>P: 5. 返回脱敏文本与 matches[]
    P-->>M: 6. 返回 RedactionResult(totalHits)
    M-->>U: 7. 渲染左右原文/脱敏高亮对比视图
    opt 用户勾选附加 AI 润色 Prompt
        M->>P: 8. attachPrompt(redactedMd, presetId)
    end
    U->>C: 9. 点击“一键复制” → writeText(exportPayload)
    alt 写入成功
        C-->>U: Toast 提示“复制成功，可粘贴至外部 AI”
    else 剪贴板权限受限
        C-->>U: 自动选中文本框，提示 Ctrl+C 手动复制
    end
```

---

## 3. 数据库 E-R 图设计与第三范式（3NF）证明

### 3.1 物理 E-R 图
- **Draw.io 专业源文件**：[er-diagram.drawio](er-diagram.drawio)

```mermaid
erDiagram
    user_profile ||--o{ resumes : "拥有 (1:N)"
    user_profile ||--o{ redaction_rules : "配置 (1:N)"
    resumes ||--o{ resume_items : "包含 (1:N CASCADE)"
    experiences ||--o{ resume_items : "被引用 (1:N CASCADE)"

    user_profile {
        INTEGER id PK
        VARCHAR name
        VARCHAR phone
        VARCHAR email
        VARCHAR location
        TEXT links_json
        TEXT summary
        DATETIME updated_at
    }
    experiences {
        INTEGER id PK
        VARCHAR category
        VARCHAR title
        VARCHAR organization
        VARCHAR role
        VARCHAR start_date
        VARCHAR end_date
        BOOLEAN is_current
        TEXT content_md
        TEXT tags_json
    }
    resumes {
        INTEGER id PK
        INTEGER profile_id FK
        VARCHAR title
        VARCHAR job_category
        VARCHAR template_id
        TEXT section_order_json
        TEXT theme_config_json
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
        VARCHAR name
        VARCHAR pattern
        VARCHAR replacement
        VARCHAR match_type
        BOOLEAN enabled
    }
```

### 3.2 第三范式（3NF）合规性逐级证明
1. **满足第一范式（1NF）**：5 张表均定义了唯一自增整型代理主键 `id`，核心关系字段（如 `category`、`start_date`、`sort_order`、`match_type`）均为原子不可分标量；多对多关系未用逗号拼接 ID 存储在 `resumes` 表中，而是拆分为独立的 `resume_items` 关联表。
2. **满足第二范式（2NF）**：所有表均使用单列主键 `id`，且在关联表 `resume_items` 中对业务自然键 `(resume_id, experience_id)` 建立联合唯一约束 `uq_resume_exp`；非主属性 `sort_order`、`override_title`、`override_content_md` 均完全依赖于 `(resume_id, experience_id)` 整体（某经历在某简历中的顺序与局部覆写），不存在部分函数依赖。
3. **满足第三范式（3NF）**：
   - `resume_items` 不冗余存储 `experiences` 中的 `organization`、`start_date`、`category` 等属性，彻底消除非主属性对 `experience_id` 的传递依赖；
   - `resumes` 仅通过外键 `profile_id` 关联 `user_profile`，不重复保存用户姓名、手机、邮箱，避免更新异常；
   - 外键约束全部显式声明 `ON DELETE CASCADE`，防止删除经历或简历产生孤儿记录。

### 3.3 物理建表 SQL（SQLite 3 DDL）
```sql
PRAGMA foreign_keys = ON;

CREATE TABLE user_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(64) NOT NULL DEFAULT '',
    phone VARCHAR(32) NOT NULL DEFAULT '',
    email VARCHAR(128) NOT NULL DEFAULT '',
    location VARCHAR(64) NOT NULL DEFAULT '',
    links_json TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE experiences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category VARCHAR(24) NOT NULL CHECK (
        category IN ('education', 'internship', 'project', 'research', 'award', 'skill')
    ),
    title VARCHAR(100) NOT NULL,
    organization VARCHAR(100) NOT NULL DEFAULT '',
    role VARCHAR(80) NOT NULL DEFAULT '',
    start_date VARCHAR(7) NOT NULL,
    end_date VARCHAR(7) NULL,
    is_current BOOLEAN NOT NULL DEFAULT 0,
    content_md TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    title VARCHAR(100) NOT NULL,
    job_category VARCHAR(64) NOT NULL DEFAULT '通用',
    template_id VARCHAR(32) NOT NULL DEFAULT 'classic',
    section_order_json TEXT NOT NULL DEFAULT '["education","internship","project","research","award","skill"]',
    theme_config_json TEXT NOT NULL DEFAULT '{"primaryColor":"#1d4ed8","fontSizeScale":"normal","pageMarginMm":14}',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_id) REFERENCES user_profile(id) ON DELETE CASCADE
);

CREATE TABLE resume_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resume_id INTEGER NOT NULL,
    experience_id INTEGER NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    override_title VARCHAR(100) NULL,
    override_content_md TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_resume_exp UNIQUE (resume_id, experience_id),
    FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE CASCADE,
    FOREIGN KEY (experience_id) REFERENCES experiences(id) ON DELETE CASCADE
);

CREATE TABLE redaction_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    name VARCHAR(64) NOT NULL,
    pattern VARCHAR(255) NOT NULL,
    replacement VARCHAR(100) NOT NULL,
    match_type VARCHAR(16) NOT NULL CHECK (match_type IN ('exact', 'regex')),
    enabled BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_id) REFERENCES user_profile(id) ON DELETE CASCADE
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
