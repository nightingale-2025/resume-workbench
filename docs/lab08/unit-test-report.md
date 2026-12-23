# 实验 8：单元测试、白盒路径复杂度、黑盒设计与 TDD 实验报告

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**测试框架**：后端 Pytest 9.2.0 + pytest-cov 7.1.0（启用 `--cov-branch` 分支覆盖）；前端 Vitest 3.2.7  
**被测范围**：后端全部领域服务、外观服务与校验契约（`app.services.*`、`app.schemas.dto`）及前端本地脱敏策略引擎（`frontend/src/utils/redactionEngine.ts`）

---

## 1. 单元测试用例总览（v1.2.0：65 条单元测试 = 后端 48 条 + 前端 17 条；含集成测试共 79 条全绿）

| 测试文件 | 测试用例函数 | 覆盖模块 | 优先级 | 场景类型 | 验证要点 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `test_experience_service.py` | `test_create_and_get_experience_success` | M2 经历母库 | P0 | 正常 | 录入经历去首尾空格并准确查询 |
| `test_experience_service.py` | `test_list_experiences_filter_sort_and_search` | M2 经历母库 | P0 | 正常 | 按种类筛选、日期升/降序、关键词/标签大小写不敏感检索 |
| `test_experience_service.py` | `test_update_and_delete_experience_with_cascade_cleanup` | M2 + M3 | P0 | 正常 | 编辑同步、删除前引用统计及外键 `ON DELETE CASCADE` 清理 |
| `test_experience_service.py` | `test_experience_date_validation_errors` | M2 Schema | P0 | 异常 | 非法日期格式 `2026/09` 与结束日期早于开始日期拦截 |
| `test_experience_service.py` | `test_experience_rejects_whitespace_only_title` | M2 Schema | P0 | **边界/缺陷** | 拒绝纯空白字符串 `"   "` 绕过 `min_length=1` |
| `test_experience_service.py` | `test_experience_not_found_errors` | M2 经历母库 | P1 | 异常 | 不存在 ID 查询/编辑/引用统计/删除均抛 `EntityNotFoundError` |
| `test_resume_service.py` | `test_resume_crud_duplicate_and_override_isolation` | M3 简历版本 | P0 | 正常 | 多岗位克隆隔离、局部覆写生效、删简历不删母库 |
| `test_resume_service.py` | `test_replace_items_atomic_rejects_duplicates_and_missing_experience` | M3 简历版本 | P0 | 异常 | 同一简历重复关联抛 `DuplicateItemError`、引用无效经历抛 404 |
| `test_resume_service.py` | `test_tdd_reset_item_override_restores_master_experience` | M3 简历版本 | P0 | **TDD 先行** | 清空单版本局部覆写并恢复继承母库最新内容（FR-12） |
| `test_resume_service.py` | `test_resume_rejects_whitespace_only_title_and_missing_ids` | M3 Schema/服务 | P0 | **边界/缺陷** | 拒绝纯空白简历名称及不存在简历 ID 异常处理 |
| `test_redaction_engine.py` | `test_full_three_stage_redaction_and_prompt_attachment` | M6 脱敏引擎 | P0 | 正常 | 显式 PII + 内置正则 + 自定义精确/正则协同替换与 Prompt 拼接 |
| `test_redaction_engine.py` | `test_url_redaction_preserves_trailing_chinese_punctuation_and_text` | M6 脱敏引擎 | P0 | **边界/缺陷** | 中文语境下 URL 紧跟中文逗号/句号与中文文本时不得吞并正文 |
| `test_redaction_engine.py` | `test_tdd_redaction_result_has_unredacted_pii_audit` | M6 输出审计 | P0 | **TDD 先行** | 脱敏后残留敏感信息审计方法 `has_unredacted_pii()` |
| `test_redaction_engine.py` | `test_invalid_regex_and_unsupported_builtin_type` | M6 Schema/引擎 | P1 | 异常 | 非法正则语法与未知内置规则类型拦截 |
| `test_redaction_engine.py` | `test_audit_detects_known_name_without_any_builtin_pattern` | M6 输出审计 | P0 | 边界 | 仅残留已知姓名（不含手机/邮箱）时仍能触发残留告警 |
| `test_profile_and_rules.py` | `test_profile_update_and_contact_validation` | M1 基础信息 | P0 | 正常 + 异常 | 资料读写及手机号/邮箱/URL 格式校验 |
| `test_profile_and_rules.py` | `test_redaction_rule_crud_and_community_pack_import` | M6-S 规则词典 | P0 | 正常 + 异常 | 自定义词典 CRUD、启用过滤、社区规则包幂等批量导入 |
| `test_backup_service.py` | `test_backup_export_and_atomic_roundtrip` | F1 备份外观 | P0 | 正常 | 整库导出再原子恢复后，资料、母库、覆写与词典 100% 一致 |
| `test_backup_service.py` | `test_backup_bundle_rejects_invalid_snapshots_and_version` | F1 备份校验 | P0 | **无效等价类** | 拦截重复经历 ID、悬空外键引用、简历内重复引用及非法 `schema_version` |
| `redactionEngine.test.ts` (前端) | 5 条 Vitest 用例 | M6 前端策略链 | P0 | 正常/边界/性能 | 完整三阶段替换、10 类内置 PII 严边界防误吞、关闭正则残留检出、姓名残留审计、非法正则隔离+长词重叠优先、5,000 字脱敏耗时 ≤ 50ms 基准 |
| `test_job_service.py` (v1.2) | 11 条后端单测 | M7 岗位雷达 | P0 | 正常/异常/降级 | 预设 CRUD、多关键词联合检索（`match_any_keyword`）、TTL 缓存命中与冷却 `stale` 降级、排除词/年限淘汰审计、`mcp_job_detail` 完整 JD 补全与招聘邮箱脱敏、BOSS `credential_present` 登录态解析、方向趋势统计 |
| `test_gap_analysis_service.py` (v1.2) | 7 条后端单测 | M8 双门禁诊断 | P0 | 正常/安全/降级 | 后端 422 明文 PII 拦截（手机号/邮箱/姓名/自定义词）、`local_rules` 降级与 `llm_enhanced` 增强、完全匹配 vs 部分命中拆分、P0/P1 真缺口优先级、API Key 零落库、零主观客观画像 `readiness` |
| `test_resume_intake_service.py` (v1.2) | 11 条后端单测 | M8-Intake 解析 | P0 | 正常/安全/边界 | PDF/DOCX/MD/TXT Base64 内存提取纯文本、非法格式拦截、二次 PII 422 拦截（含导师/项目编号/战队 7 组参数化敏感上下文及防误吞回归）、本地规则与 AI 增强结构化经历+求职关键词解析 |
| `gapRedaction.test.ts` (前端 v1.2) | 6 条 Vitest 用例 | M6/M8 前端门禁 | P0 | 安全/边界 | 差距诊断与简历上传前端门禁脱敏、残留 PII 阻断、`team_name`/`project_id` 严边界防误吞与占位符校验 |
| `jobFilters.test.ts` (前端 v1.2) | 2 条 Vitest 用例 | M7 前端筛选 | P0 | 正常/边界 | 多关键词切分、城市/薪资/年限/状态本地过滤与排序 |
| `workspace.test.ts` (前端 v1.2) | 4 条 Vitest 用例 | M4 7 视图导航 | P0 | 正常/边界 | 7 视图哈希路由解析、快捷搜索索引匹配与状态映射 |

---

## 2. 测试驱动开发（TDD）红-绿演进过程

严格遵循 **Red（先写失败测试）→ Green（补全实现与修复缺陷）→ Refactor（代码重构）→ Verify（分支覆盖率与静态检查）**：

1. **RED 阶段（提交 `554eb5e`）**：在未修改业务代码前运行 `pytest -v`，精准捕获 **5 项失败（11 passed, 5 failed）**：
   - 2 项 TDD 预期失败（`AttributeError`）：`ResumeService.reset_item_override` 与 `RedactionResultOut.has_unredacted_pii` 尚未实现；
   - 3 项真实边界缺陷暴露：URL 脱敏吞并中文标点与文字（1 项）、纯空白标题绕过校验（2 项）。
2. **GREEN 阶段（提交 `876295d`）**：补齐 2 项 TDD 方法并修复 2 类真实 Bug 后，初始 16 项全部通过。
3. **v1.1 → v1.2 扩充与重构回归阶段**：v1.1 补齐 `test_backup_service.py` 与前端 Vitest；v1.2 进一步新增 `test_job_service.py`、`test_gap_analysis_service.py`、`test_resume_intake_service.py` 与前端 3 个 Vitest 套件（`gapRedaction` / `jobFilters` / `workspace`）以及 `team_name`/`project_id` 防误吞回归测试，全栈 **79 条自动化测试（62 条后端 + 17 条前端）100% 通过，0 警告**。

---

## 3. 测试发现的真实 Bug 分析与修复记录

### Bug #1：中文语境下内置 URL 脱敏正则过度贪婪，误吞后续中文内容（严重性：2 级严重 / 优先级：P1 立即）
- **复现输入**：`开源仓库：https://example.org/repo，欢迎 Star 并提出建议。`
- **缺陷现象**：原正则 `r"https?://[^\s)\]>\"']+"` 未排除非 ASCII 中文字符，将 `https://example.org/repo，欢迎` 整体替换，造成中文正文被误删。
- **修复方案**：收敛为严格 RFC 3986 ASCII 字符集并排除末尾英文句末标点：`r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+(?<![.,;:!?)])"`。
- **验证结果**：`test_url_redaction_preserves_trailing_chinese_punctuation_and_text` 与前端 Vitest 同类回归用例均通过。

### Bug #2：纯空白字符串绕过 Pydantic `min_length=1` 校验写入空标题（严重性：3 级一般 / 优先级：P2 高）
- **复现输入**：`ExperienceCreate(category="project", title="   ", start_date="2026-09")` 或 `ResumeCreate(title="   ")`。
- **修复方案**：在 `backend/app/schemas/dto.py` 新增 `_ensure_non_blank` 校验器，先 `.strip()` 再拦截空串。

---

## 4. 白盒测试深度分析：控制流图（CFG）与 McCabe 环路复杂度（对标第 10 讲 P46–64）

课件指出“**语句覆盖是最弱的逻辑覆盖准则**”，因此针对核心校验函数与脱敏区间合并算法，补充控制流图、McCabe 环路复杂度 $V(G) = E - N + 2 = P + 1$ 与基本独立路径集分析：

### 4.1 函数 1：`ExperienceCreate.validate_date_order()`（`app/schemas/dto.py`）

```mermaid
flowchart TD
    N1(("1. 入口")) --> N2{"2. is_current == True?"}
    N2 -->|"True"| N3["3. end_date = None"] --> N7(("7. 返回 self"))
    N2 -->|"False"| N4{"4. end_date is not None\n且 end_date < start_date?"}
    N4 -->|"True"| N5["5. raise ValueError"]
    N4 -->|"False"| N7
```

- **复杂度计算**：判定节点数 $P = 2$（或按复合条件拆分为 3 个原子判定），简化控制流图边数 $E = 6$、节点数 $N = 6$，环路复杂度 $V(G) = E - N + 2 = 2 + 1 = \mathbf{3}$（计入复合短路条件 `end_date is not None and end_date < start_date` 则需 **4 条基本分支路径**）：
  - 路径 1：`is_current=True` → 自动清空 `end_date` 返回（覆盖：`test_create_and_get_experience_success`）；
  - 路径 2：`is_current=False, end_date=None` → 合法放行（覆盖：`test_list_experiences_filter_sort_and_search`）；
  - 路径 3：`is_current=False, end_date >= start_date` → 合法放行（覆盖：`test_backup_export_and_atomic_roundtrip`）；
  - 路径 4：`is_current=False, end_date < start_date` → 抛出 `ValueError`（覆盖：`test_experience_date_validation_errors`）。

### 4.2 函数 2：`_merge_non_overlapping_matches()`（`app/services/redaction_engine.py`）

```mermaid
flowchart TD
    A(("1. 按 start/priority/长度排序")) --> B["2. accepted=[], last_end=-1"]
    B --> C{"3. 还有下一条 candidate?"}
    C -->|"False"| F(("6. 返回 accepted"))
    C -->|"True"| D{"4. start >= last_end?"}
    D -->|"True"| E["5. 加入 accepted, 更新 last_end"] --> C
    D -->|"False (重叠跳过)"| C
```

- **复杂度计算**：循环 + 内部判定节点 $P = 2$，环路复杂度 $V(G) = P + 1 = \mathbf{3}$；对应 3 条基本独立路径（0 次循环空输入、无重叠全接纳、高优先级/长词命中后跳过低优先级重叠区间）均已由前后端脱敏测试 100% 覆盖。

---

## 5. 黑盒测试用例设计表（对标第 10 讲 P70–105）

### 5.1 等价类划分与边界值分析表

| 测试项 | 有效等价类 | 无效等价类 | 边界值测试点（min-/min/max/max+） | 对应自动化用例 |
| :--- | :--- | :--- | :--- | :--- |
| **经历标题 `title`** | 非空白字符串，长度 `1..100` | 空串 `""`、纯空白 `"   "`、超长 `>100` | `0`（拒绝）、`1`（通过）、`100`（通过）、`101`（HTTP 422） | `test_experience_rejects_whitespace_only_title`、`IT-09` |
| **年月日期 `start_date`** | `YYYY-MM`，月份 `01..12` | 斜杠格式 `2026/09`、月份 `00` 或 `13` | `2026-01`（通过）、`2026-12`（通过）、`2026-13`（HTTP 422） | `test_experience_date_validation_errors`、`IT-09` |
| **规则包批量导入 `rules`** | 合法规则数组，数量 `1..100` | 空数组 `[]`、超过 `100` 条、含非法正则 | `0`（HTTP 422）、`1`（通过）、`100`（峰值压测通过） | `IT-05`、`IT-09`、`benchmark_perf.py` |
| **证件照 `avatar_data_url`** | 空串或合法 `data:image/png\|jpeg\|webp;base64,`（≤500,000 字符） | `javascript:` / `data:text/html` 恶意协议 | 空串（通过）、合法 PNG Base64（通过）、`text/html`（HTTP 422） | `IT-08` |

### 5.2 决策表（本地脱敏开关 × 零敏感残留审计）

| 条件 / 动作 | 规则 1 | 规则 2 | 规则 3 | 规则 4 |
| :--- | :---: | :---: | :---: | :---: |
| **C1：启用显式 Profile PII 开关** | T | F | T | F |
| **C2：启用全部内置正则开关** | T | T | F | F |
| **C3：正文含自定义敏感词且规则启用** | T | F | F | F |
| **A1：替换个人姓名/联系信息** | √ | × | √ | × |
| **A2：替换正文手机/邮箱/身份证/URL** | √ | √ | × | × |
| **A3：残留审计 `hasUnredactedPii`** | `False`（安全通过） | `True`（告警：姓名残留） | `True`（告警：正则 PII 残留） | `True`（全部告警） |

---

## 6. 最新实测覆盖率报告（v1.2.0 语句 + 分支覆盖双指标）

执行命令：`.\.venv\Scripts\pytest.exe --cov=app --cov-branch --cov-fail-under=85 --cov-report=term-missing`

| 被测域 | 覆盖重点模块 | 测试用例数 | 门禁达标情况 |
| :--- | :--- | :---: | :---: |
| **v1.1 核心简历与脱敏域** | `profile_service`、`experience_service`、`resume_service`、`redaction_engine`、`redaction_rule_service`、`backup_service`、`seed_service`、`dto.py` | 19 单测 + 13 集成 | 全部 PASS，0 告警 |
| **v1.2 岗位雷达、解析与双门禁 AI 域** | `core/pii.py`、`job_service`、`job_adapters`、`job_normalizer`、`gap_analysis_service`、`resume_intake_service`、`llm_client`、`job_api.py`、`job_dto.py` | 29 单测 + 1 集成 (`IT-10`) | 全部 PASS，0 告警 |
| **后端全应用合计（TOTAL，62 条后端测试）** | **3,549 行语句 + 1,048 条分支** | **62 passed, 0 warnings** | 综合语句+分支覆盖率 **86.80%**（≥ 85% 门禁达标） |

- **前端 Vitest 实测**：`npm run test` → **4 test files / 17 passed (17)**（含 5,000 字简历脱敏压测远低于 50ms 阈值、`team_name`/`project_id` 严边界回归、前端门禁与 7 视图导航测试）。
- **达标结论**：在系统规模扩展至 13 个后端服务、32 路径 / 43 REST 操作、9 张 3NF 表后，启用更严格的**判定/分支覆盖（`--cov-branch --cov-fail-under=85`）**质量门禁，后端综合覆盖率依然稳定达 **86.80%** 且 **0 warnings**，前端 Vitest 与 `vue-tsc && vite build` 全绿 0 错误。
