# 实验 9（指导书标实验 10）：集成测试与 GitHub Issues 缺陷跟踪报告素材

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**接口测试工具**：FastAPI `TestClient`（底层 `httpx`）+ Pytest 9.2.0 + FastAPI 内置 Swagger UI（`/docs`）  
**测试对象**：前后端分离完整 RESTful API 请求链路（HTTP → Router → Pydantic → Service → SQLAlchemy ORM → 真实文件 SQLite 数据库）

---

## 1. 集成测试用例设计（6 大端到端接口交互场景）

| 用例编号 | 测试函数 | 覆盖接口与跨模块交互链路 | 预期结果 | 最终结果 |
| :--- | :--- | :--- | :--- | :---: |
| **IT-01** | `test_it01_health_openapi_and_profile_endpoints` | `GET /api/health`、`/docs`、`/openapi.json`、`GET/PUT /api/profile`（含全局异常映射） | 健康检查 200；Swagger 正常渲染；合法资料持久化；非法手机号经领域异常处理器返回 HTTP 422 | PASS |
| **IT-02** | `test_it02_experience_crud_filter_and_cascade_delete_flow` | `POST/GET/DELETE /api/experiences` ↔ `GET /references` ↔ `PUT /api/resumes/{id}/items` | 按种类筛选与日期倒序准确；关联简历后引用数为 1；删除母库经历后简历内关联项自动级联清理 | PASS |
| **IT-03** | `test_it03_multi_role_resume_clone_atomic_save_and_override_reset` | `POST /api/resumes`、`PUT /items`、`POST /duplicate`、`DELETE /items/{exp_id}/override`、`DELETE /resumes/{id}` | 重复关联拦截 HTTP 400；克隆隔离；单条覆写重置接口恢复母库内容且不污染原简历；删简历不删母库 | PASS |
| **IT-04** | `test_it04_resume_theme_config_persistence_and_blank_title_guard` | `PUT /api/resumes/{id}` ↔ `GET /api/resumes/{id}`（关联 **GitHub Issue #1**） | 主题配置（主色/字号/页边距）更新后重新查询完整返回；纯空白标题更新拦截并返回 HTTP 422 | PASS（修复后） |
| **IT-05** | `test_it05_redaction_rules_idempotent_pack_import_and_blank_guard` | `POST/GET /api/redaction-rules`、`POST /api/redaction-rules/import`（关联 **GitHub Issue #2**） | 纯空白词条返回 HTTP 422；重复导入同一社区规则包幂等跳过重复项（`skipped_count=2`） | PASS（修复后） |
| **IT-06** | `test_it06_end_to_end_api_to_local_redaction_pipeline` | 全量 API（M1 + M2 + M3 + M6-S）→ 聚合 DTO → 本地脱敏管道 M6 | 经 API 读取简历与启用规则执行本地脱敏后，姓名/手机/邮箱/院校/代号/URL 全部脱敏且 `has_unredacted_pii() == False` | PASS |

---

## 2. GitHub Issues 真实缺陷登记与闭环修复记录

集成测试首次执行（提交 `6a60472`）共发现 3 项集成问题（`3 passed, 3 failed`）：除补齐 `DELETE /api/resumes/{resume_id}/items/{experience_id}/override` 路由对接外，在 GitHub Issues 正式登记并闭环修复了 **2 个真实接口缺陷**：

| Issue 编号 | 缺陷标题 | 标签 | 根因分析与修复方案 | 闭环状态 |
| :--- | :--- | :---: | :--- | :---: |
| **[#1](https://github.com/nightingale-2025/resume-workbench/issues/1)** | `[Bug] GET/PUT /api/resumes/{id} 响应缺失 theme_config 且未拦截空白标题更新` | `bug` | `ResumeRenderDTO` 遗漏反序列化 `resumes.theme_config_json`，导致前端刷新丢主题；`update_resume_meta` 静默忽略空白字符串。修复：补全 `theme_config` 字段并在服务层对空白标题抛出 `ValidationDomainError`（HTTP 422）。 | 已修复并自动关闭（`Fixes #1`） |
| **[#2](https://github.com/nightingale-2025/resume-workbench/issues/2)** | `[Bug] 脱敏规则接口允许写入纯空白词条且重复导入社区规则包未去重` | `bug` | `CustomRedactionRuleDTO` 未拦截纯空白 `pattern`（会破坏全文空格）；`import_rule_pack` 未查重。修复：补充 `_ensure_non_blank` 校验器，并在批量导入中按 `(pattern, match_type)` 实现幂等去重与 `skipped_count` 统计。 | 已修复并自动关闭（`Fixes #2`） |

---

## 3. 集成测试执行结果与全项目覆盖率汇总

执行命令：`.\.venv\Scripts\pytest.exe --cov=app --cov-report=term-missing --cov-report=html`

- **用例执行结果**：全部 **22 条测试（16 条单元测试 + 6 条端到端接口集成测试）100% 通过（`22 passed`）**，耗时 6.35s；
- **全应用语句覆盖率（`app/` 全部模块，共 846 行语句）**：达到 **97%**（仅 27 行未覆盖）：
  - `app/routers/api.py`（REST 接口路由层）：**95%**
  - `app/models/entities.py`（3NF ORM 实体层）：**100%**
  - `app/schemas/dto.py`（Pydantic 校验契约层）：**99%**
  - `app/services/*`（M1 / M2 / M3 / M6 / M6-S 核心服务层）：**91% ~ 100%**
- **代码规范检查**：`ruff check .` 输出 `All checks passed!`。
