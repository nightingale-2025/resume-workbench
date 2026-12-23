# 实验 9：接口集成测试、缺陷生命周期闭环与系统测试报告

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**测试工具**：FastAPI `TestClient`（基于 `httpx2`，0 废弃警告）+ Pytest 9.2.0 (`--cov-branch`) + FastAPI Swagger UI（`/docs`）+ `scripts/benchmark_perf.py` + GitHub Actions CI  
**测试对象**：完整 RESTful API 请求链路（HTTP → CORS → Router → Pydantic → Service/Facade → SQLAlchemy ORM → 真实文件 SQLite 数据库）及系统级安全、性能与兼容性质量属性。

---

## 1. 集成测试策略与驱动/桩设计（对标第 11 讲 P8–20）

本项目采用**“自底向上 + 三明治式”渐增集成策略**，避免爆炸式一次性集成难以定位缺陷的问题：
1. **底层渐增验证**：先对 ORM 模型（`entities.py`）、Pydantic 校验契约（`dto.py`）和各独立领域服务（M1/M2/M3/M6-S）完成单元测试；
2. **中间层与外观层集成**：将 `BackupService`、`SeedService` 与 FastAPI `routers/api.py` 集成，利用独立临时文件 SQLite 验证跨模块事务与外键级联；
3. **端到端联动**：将前后端 API 契约与本地脱敏引擎联调，并通过 GitHub Actions CI 区分**冒烟测试（BVT：`test_it01`）**与**全量回归测试（62 条后端 + 17 条前端）**。

| 测试角色 | 本项目对应实现 | 职责说明 |
| :--- | :--- | :--- |
| **驱动模块（Driver）** | Pytest Runner + FastAPI `TestClient(app)` | 模拟客户端构造 HTTP 请求、Header（如 `Origin`）与 JSON Payload，并断言状态码与响应体 |
| **测试替身 / 隔离桩（Stub/Fixture）** | `api_client(tmp_path)` 临时 SQLite 夹具 + `create_app(database_url)` 应用工厂 | 为每条集成用例提供干净隔离的物理 SQLite 文件库，测试完毕 `engine.dispose()` 自动清理，杜绝用例间脏数据污染 |

---

## 2. 接口集成测试用例清单（v1.2.0：14 条后端集成用例，全部 PASS）

| 用例编号 | 测试函数 | 覆盖接口与跨模块交互链路 | 验证要点 | 结果 |
| :--- | :--- | :--- | :--- | :---: |
| **IT-01** | `test_it01_health_openapi_and_profile_endpoints` | `GET /api/health` (`1.2.0`)、`/docs`、`/openapi.json`、`GET/PUT /api/profile` | 健康检查与 Swagger 正常（32 路径 / 43 操作）；合法资料持久化；非法手机号映射 HTTP 422 | PASS |
| **IT-02** | `test_it02_experience_crud_filter_and_cascade_delete_flow` | `POST/GET/DELETE /api/experiences` ↔ `GET /references` ↔ `PUT /items` | 种类筛选、日期倒序、引用计数与 `ON DELETE CASCADE` 自动清理 | PASS |
| **IT-03** | `test_it03_multi_role_resume_clone_atomic_save_and_override_reset` | `POST /resumes`、`PUT /items`、`POST /duplicate`、`DELETE /override`、`DELETE /resumes` | 重复关联 400、克隆隔离、覆写一键重置恢复母库、删简历不删母库 | PASS |
| **IT-04** | `test_it04_resume_theme_config_persistence_and_blank_title_guard` | `PUT /api/resumes/{id}` ↔ `GET /api/resumes/{id}`（**Issue #1**） | 主题配置持久化返回；纯空白标题更新返回 HTTP 422 | PASS |
| **IT-05** | `test_it05_redaction_rules_idempotent_pack_import_and_blank_guard` | `POST/GET /api/redaction-rules`、`POST /import`（**Issue #2**） | 空白模式返回 HTTP 422；重复导入规则包幂等跳过（`skipped_count=2`） | PASS |
| **IT-06** | `test_it06_end_to_end_api_to_local_redaction_pipeline` | 全量 API（M1+M2+M3+M6-S）→ 聚合 DTO → 本地脱敏管道 M6 | 端到端脱敏后 `has_unredacted_pii() == False` | PASS |
| **IT-07** | `test_it07_seed_demo_idempotency_and_backup_export` | `POST /api/seed-demo`、`GET /api/backup/export` | 演示数据幂等填充（6 经历 2 简历）与整库快照导出 | PASS |
| **IT-08** | `test_it08_avatar_upload_and_backup_import_restore_roundtrip` | `PUT /profile`（证件照校验）+ `POST /backup/import` 原子恢复 | 拒绝非法图片协议；导出→修改→恢复后证件照与数据完整还原 | PASS |
| **IT-08b~e** | 4 条备份完整性与 v1.0 兼容回归用例（含参数化 `[items\|v1-sections]`） | `POST /api/backup/import` ↔ `BackupBundle` | 拦截不完整备份不破坏原库；v1.0 旧快照字段级覆写/继承保留；保留部分 `section_order` 外的条目 | PASS |
| **IT-09** | `test_it09_cors_whitelist_security_and_boundary_guards` | CORS 中间件 + 经历/规则边界校验 + ORM 参数化查询 | 放行本地源拒绝恶意源；拦截 101 字符标题、非法月份 `2026-13`、空规则包 `[]`；SQL 注入串安全无害 | PASS |
| **IT-10** | `test_it10_job_radar_filter_gap_analysis_and_readiness_flow` (v1.2) | `POST /job-presets`、`POST /jobs/collect`、`POST /jobs/{id}/gap-analysis`、`GET /profile/readiness`、`GET /backup/export` | 端到端验证预设淘汰过滤、后端 422 明文 PII 拦截、脱敏后三层缺口诊断（`201 Created`）、客观画像更新与 v1.2 整库导出零密钥 | PASS |

---

## 3. 软件缺陷全生命周期管理与 GitHub Issues 闭环（对标第 11 讲 P67–76）

缺陷生命周期严格执行状态流转：`NEW → ASSIGNED → RESOLVED (FIXED) → VERIFIED → CLOSED`，统一按课程标准分级（严重性 `1 致命 / 2 严重 / 3 一般 / 4 微小`；优先级 `P1 立即 / P2 高 / P3 正常 / P4 低`）：

| 缺陷编号 / 链接 | 所属模块 | 严重性 | 优先级 | 缺陷摘要与根因 | 解决结果与状态流转 |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **Lab8-Bug#1** | M6 脱敏引擎 | 2 级（严重） | P1（立即） | URL 正则过贪婪吞噬后续中文标点与正文 | 收敛为 RFC 3986 ASCII 字符集；`NEW→ASSIGNED→FIXED→VERIFIED→CLOSED`（`876295d`） |
| **Lab8-Bug#2** | M2/M3 Schema | 3 级（一般） | P2（高） | 纯空白字符串绕过 `min_length=1` 落库为空标题 | 增加 `_ensure_non_blank` 校验；`FIXED→VERIFIED→CLOSED`（`876295d`） |
| **[Issue #1](https://github.com/nightingale-2025/resume-workbench/issues/1)** | M3 简历接口 | 2 级（严重） | P1（立即） | `GET/PUT /resumes/{id}` 缺失 `theme_config` 且未拦截空白标题更新 | 补全 `ResumeRenderDTO.theme_config` 并抛 422；`Fixes #1` 自动 `CLOSED`（`02e62ed`） |
| **[Issue #2](https://github.com/nightingale-2025/resume-workbench/issues/2)** | M6-S 规则接口 | 2 级（严重） | P2（高） | 脱敏规则接口允许纯空白 `pattern` 且批量导入未去重 | 校验非空并按 `(pattern, match_type)` 幂等去重；`Fixes #2` 自动 `CLOSED`（`02e62ed`） |
| **v1.1-Bug#3** | 前端部署 | 2 级（严重） | P1（立即） | Windows 下 Vite 默认绑定 IPv6 `::1` 致 `127.0.0.1:5173` 拒绝连接 | `vite.config.ts` 显式绑定 `host: '127.0.0.1'`；`FIXED→VERIFIED→CLOSED`（`041cea6`） |
| **v1.1-Sec#4** | 后端安全配置 | 2 级（严重） | P1（立即） | `main.py` 同时开启 `allow_origins=["*"]` 与 `allow_credentials=True` | 收敛为本地白名单并由 `IT-09` 回归锁定；`FIXED→VERIFIED→CLOSED` |
| **v1.2-Bug#5** | M7 MCP 会话 | 2 级（严重） | P1（立即） | BOSS 直聘登录完成后 `sessionEvidence === 'credential_present'` 仍被误判为未登录；51job 公开页未自动唤醒托管 Chrome | 补齐 `credential_present` 登录态判定、官方 Chrome 优先查找及 51job 自动唤醒，修复登录关闭锁死；`FIXED→VERIFIED→CLOSED` |
| **v1.2-Bug#6** | M6/M8 PII 规则 | 2 级（严重） | P1（立即） | `team_name` 贪婪中文正则误吞 9 字长句；`project_id` 误伤 `错误编号 404`；拉取 JD 时未自动脱敏招聘方邮箱 | 收敛 `core/pii.py` 与 `redactionEngine.ts` 精确前瞻/后顾边界并补齐 JD 邮箱清洗与多组双端回归单测；`FIXED→VERIFIED→CLOSED` |
| **v1.2-UI#7** | M4 7 视图工作台 | 3 级（一般） | P2（高） | `#/analysis` 下拉框换行、`#/radar` 筛选框裁切、`#/archive` 悬空破折号及 150% DPI 视口 `#/editor` 竖排堆叠 | 修复 CSS/模板条件并对齐 900px 三栏断点，实机浏览器全 7 视图验证 0 报错通过；`FIXED→VERIFIED→CLOSED` |

---

## 4. 系统测试专项验证（安全、性能基准与正交兼容性，对标第 11 讲 P29–64）

### 4.1 安全性测试用例矩阵（对标 SRS `NFR-02`）

| 安全维度 | 测试方法与攻击载荷 | 预期安全行为 | 实测结果 |
| :--- | :--- | :--- | :---: |
| **SQL 注入防护** | `GET /api/experiences?q=' OR 1=1 --; DROP TABLE experiences;` | SQLAlchemy 参数化查询视为字面量，返回 `[]` 且表数据完好 | PASS（`IT-09`） |
| **XSS 跨站脚本防护** | 静态扫描全部 `.vue` 源码并输入 `<script>alert(1)</script>` 作为经历内容 | 全前端零 `v-html`/`innerHTML`，Vue 插值自动转义为纯文本 | PASS |
| **CORS 跨域白名单** | 发送 `Origin: https://evil.example.com` vs `http://127.0.0.1:5173` | 仅本地白名单返回放行头，恶意外部源拒绝放行 | PASS（`IT-09`） |
| **文件/协议白名单** | `PUT /api/profile` 上传 `data:text/html;base64,...` 伪造证件照 | 后端正则校验拦截并返回 HTTP 422 | PASS（`IT-08`） |
| **本地隐私零外发** | 清空浏览器 Network 面板，切换脱敏规则、对比预览与复制 | 全流程 0 个外发网络请求，且脱敏稿不含证件照 | PASS |
| **非法正则容错** | 在前端脱敏引擎注入非法正则 `[unclosed(` | 单条策略 `try/catch` 隔离跳过，不中断其余脱敏流程 | PASS（Vitest） |

### 4.2 SRS 4.2 自动化性能与峰值基准实测（`backend/scripts/benchmark_perf.py` & Vitest）

测试环境：Windows 桌面本机，Python 3.12.14 / SQLite 3 / Node.js，在 **SRS 峰值工况（200 条经历 + 20 份简历 + 100 条脱敏规则）** 下实测：

| 性能测试项 | 测试工况 | SRS 4.2 目标值 | 实测结果 | 达标判定 |
| :--- | :--- | :---: | :---: | :---: |
| **写入接口延迟** | `POST /api/experiences` 连续 200 次 | P95 ≤ `200 ms` | **P95 = `23.35 ms`** | 达标（8.5× 裕量） |
| **复杂检索查询延迟** | 200 条经历库执行 `GET /api/experiences?q=FastAPI`（40 次） | P95 ≤ `200 ms` | **P95 = `45.08 ms`** | 达标（4.4× 裕量） |
| **峰值整库导出耗时** | 200 经历 / 20 简历 / 100 规则 `GET /api/backup/export` | ≤ `1,000 ms` | **`289.83 ms`** | 达标 |
| **峰值原子恢复耗时** | 200 经历 / 20 简历 / 100 规则 `POST /api/backup/import` | ≤ `1,000 ms` | **`531.65 ms`** | 达标 |
| **5,000 字前端本地脱敏** | 5,000+ 字简历 + 10 类内置/自定义规则（Vitest） | ≤ `50 ms` | **< `20 ms`**（17 条前端单测全量秒过） | 达标 |
| **服务端堆内存占用** | 峰值压测全过程 `tracemalloc` 采样 | ≤ `400 MB` | 峰值仅 **`8.83 MB`** | 达标 |

> **并发瓶颈分析（诚实工程复盘）**：在 20 线程并发压测 `GET /api/resumes`（40 次请求，每线程独立新建 `TestClient` 门户）中，测得吞吐量为 `9.9 req/s`（含每次重建 ASGI lifespan 门户开销与 SQLite 文件锁序列化）。对于单用户本地工作台完全满足流畅交互需求；若未来面向多用户部署，可按 SRS 4.3.4 经 SQLAlchemy 无缝切换至 PostgreSQL / MySQL 消除文件锁瓶颈。

### 4.3 正交试验法 UI 排版与浏览器兼容性矩阵（对标第 10 讲 P110–129）

针对 `6 套模板 × 3 档字号 × 2 态照片框 × 3 种视口/浏览器`（全组合 `108` 种），采用正交表压缩为 **9 组代表性组合（$L_9$）** 完成高效覆盖：

| 组合号 | 模板 ID | 字号档位 | 证件照框 | 视口/浏览器环境 | 预览与 `@media print` 实测结果 |
| :---: | :--- | :---: | :---: | :--- | :---: |
| 1 | `capsule`（胶囊蓝灰） | 紧凑 | 开启 | Chrome 1920×1080 | 版式规整、引导线对齐、PDF 文字可选中 |
| 2 | `ribbon`（折角蓝金） | 标准 | 关闭 | Edge 1920×1080 | 斜切横幅与梯形条无错位、隐藏照片后布局自适应 |
| 3 | `classic`（极简学院） | 宽松 | 开启 | Chrome 1280×720 | 缩放 85% 完整可见、超出 297mm 准确触发溢出预警 |
| 4 | `modern`（深栏中英） | 紧凑 | 关闭 | Edge 1280×720 | 深灰联系通栏与双语标题清晰、打印隐藏控件 |
| 5 | `sidebar`（左竖条名片） | 标准 | 开启 | Chrome 1920×1080 | 通高左竖条与圆角姓名横幅对齐、证件照比例正常 |
| 6 | `stripe`（双竖杠灰底） | 宽松 | 关闭 | Firefox 1920×1080 | 双竖杠徽章与灰底条渲染准确、无分页截断 |
| 7 | `capsule` | 标准 | 关闭 | Firefox 1280×720 | 拖拽重排与局部覆写徽章显示正常 |
| 8 | `modern` | 宽松 | 开启 | Chrome 1920×1080 | 切换主题色后 6 色即时生效、打印自动归位 100% |
| 9 | `sidebar` | 紧凑 | 关闭 | Edge 1920×1080 | 切换模板零数据丢失、刷新后 `theme_config` 完整保留 |
