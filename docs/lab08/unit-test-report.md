# 实验 8（指导书标实验 9）：单元测试与 TDD 实验报告素材

**项目名称**：面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台（Resume Workbench）  
**测试框架**：Pytest 9.2.0 + pytest-cov 7.1.0（内存 SQLite 隔离夹具）  
**被测范围**：实验 6 与实验 7 实现的全部核心业务模块与校验契约（`app.services.*`、`app.schemas.dto`）

---

## 1. 单元测试用例设计总览（16 条用例，覆盖正常 + 异常 + 边界 + TDD）

| 测试文件 | 测试用例函数 | 覆盖模块 | 场景类型 | 验证要点 |
| :--- | :--- | :--- | :--- | :--- |
| `test_experience_service.py` | `test_create_and_get_experience_success` | M2 经历母库 | 正常 | 录入经历去首尾空格并准确查询 |
| `test_experience_service.py` | `test_list_experiences_filter_sort_and_search` | M2 经历母库 | 正常 | 按种类筛选、日期升/降序、关键词/标签大小写不敏感检索 |
| `test_experience_service.py` | `test_update_and_delete_experience_with_cascade_cleanup` | M2 + M3 | 正常 | 编辑同步、删除前引用统计及外键 `ON DELETE CASCADE` 清理 |
| `test_experience_service.py` | `test_experience_date_validation_errors` | M2 Schema | 异常 | 非法日期格式 `2026/09` 与结束日期早于开始日期拦截 |
| `test_experience_service.py` | `test_experience_rejects_whitespace_only_title` | M2 Schema | **边界/缺陷** | 拒绝纯空白字符串 `"   "` 绕过 `min_length=1` |
| `test_experience_service.py` | `test_experience_not_found_errors` | M2 经历母库 | 异常 | 不存在 ID 查询/编辑/引用统计/删除均抛 `EntityNotFoundError` |
| `test_resume_service.py` | `test_resume_crud_duplicate_and_override_isolation` | M3 简历版本 | 正常 | 多岗位克隆隔离、局部覆写生效、删简历不删母库 |
| `test_resume_service.py` | `test_replace_items_atomic_rejects_duplicates_and_missing_experience` | M3 简历版本 | 异常 | 同一简历重复关联抛 `DuplicateItemError`、引用无效经历抛 404 异常 |
| `test_resume_service.py` | `test_tdd_reset_item_override_restores_master_experience` | M3 简历版本 | **TDD 先行** | 清空单版本局部覆写并恢复继承母库最新内容（FR-12） |
| `test_resume_service.py` | `test_resume_rejects_whitespace_only_title_and_missing_ids` | M3 Schema/服务 | **边界/缺陷** | 拒绝纯空白简历名称及不存在简历 ID 异常处理 |
| `test_redaction_engine.py` | `test_full_three_stage_redaction_and_prompt_attachment` | M6 脱敏引擎 | 正常 | 显式 PII + 内置正则 + 自定义精确/正则协同替换与 Prompt 拼接 |
| `test_redaction_engine.py` | `test_url_redaction_preserves_trailing_chinese_punctuation_and_text` | M6 脱敏引擎 | **边界/缺陷** | 中文语境下 URL 紧跟中文逗号/句号与中文文本时不得吞并正文 |
| `test_redaction_engine.py` | `test_tdd_redaction_result_has_unredacted_pii_audit` | M6 输出审计 | **TDD 先行** | 脱敏后残留敏感信息审计方法 `has_unredacted_pii()` |
| `test_redaction_engine.py` | `test_invalid_regex_and_unsupported_builtin_type` | M6 Schema/引擎 | 异常 | 非法正则语法与未知内置规则类型拦截 |
| `test_profile_and_rules.py` | `test_profile_update_and_contact_validation` | M1 基础信息 | 正常 + 异常 | 资料读写及手机号/邮箱/URL 格式校验 |
| `test_profile_and_rules.py` | `test_redaction_rule_crud_and_community_pack_import` | M6-S 规则词典 | 正常 + 异常 | 自定义词典 CRUD、启用过滤、社区规则包批量导入与不存在 ID 拦截 |

---

## 2. 测试驱动开发（TDD）红-绿演进过程

严格遵循 **Red（先写失败测试）→ Green（补全实现与修复缺陷）→ Verify（覆盖率与静态检查）** 闭环：

1. **RED 阶段（提交 `554eb5e`）**：在未修改业务代码前运行 `pytest -v`，结果精确捕获 **5 项失败（11 passed, 5 failed）**：
   - 2 项 TDD 预期失败（`AttributeError`）：`ResumeService.reset_item_override` 与 `RedactionResultOut.has_unredacted_pii` 尚未实现；
   - 3 项真实边界缺陷暴露：URL 脱敏吞并中文标点与文字（1 项）、纯空白标题绕过校验（2 项）。
2. **GREEN 阶段**：修复 2 类真实缺陷并补全 2 项 TDD 方法后重新运行 `pytest --cov`，**16 项全部通过（16 passed in 1.82s）**，且 `ruff check .` 达到 0 错误。

---

## 3. 测试发现的真实 Bug 分析与修复记录

### Bug #1：中文语境下内置 URL 脱敏正则过度贪婪，误吞后续中文内容
- **复现输入**：`开源仓库：https://example.org/repo，欢迎 Star 并提出建议。`
- **缺陷现象**：原正则 `r"https?://[^\s)\]>\"']+"` 未排除中文标点与非 ASCII 字符，实际将 `https://example.org/repo，欢迎` 整体匹配替换为 `[个人链接]`，导致结果变成 `开源仓库：[个人链接] Star 并提出建议。`（丢失“，欢迎”正文）。
- **修复方案**：在 `backend/app/services/redaction_engine.py` 中将 URL 正则收敛为严格 RFC 3986 ASCII 字符集并排除末尾英文句末标点：`r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+(?<![.,;:!?)])"`。
- **验证结果**：回归用例 `test_url_redaction_preserves_trailing_chinese_punctuation_and_text` 通过，输出精准为 `开源仓库：[个人链接]，欢迎 Star 并提出建议。`。

### Bug #2：纯空白字符串绕过 Pydantic `min_length=1` 校验写入空标题
- **复现输入**：`ExperienceCreate(category="project", title="   ", start_date="2026-09")` 或 `ResumeCreate(title="   ")`。
- **缺陷现象**：长度校验在 `.strip()` 之前执行，长度为 3 的空格串顺利通过校验，在服务层执行 `.strip()` 后落库为空字符串 `""`，破坏数据完整性。
- **修复方案**：在 `backend/app/schemas/dto.py` 新增公共校验器 `_ensure_non_blank`，在 `ExperienceCreate` 与 `ResumeCreate` 的 `title`/`job_category` 字段校验阶段先去空白并拒绝空串。
- **验证结果**：回归用例 `test_experience_rejects_whitespace_only_title` 与 `test_resume_rejects_whitespace_only_title_and_missing_ids` 均正确抛出 `ValidationError`。

---

## 4. 单元测试结果与语句覆盖率报告

执行命令：`.\.venv\Scripts\pytest.exe --cov=app.services --cov=app.schemas --cov-report=term-missing --cov-report=html`

| 被测模块 | 语句总数（Stmts） | 未覆盖（Miss） | 语句覆盖率（Cover） |
| :--- | :---: | :---: | :---: |
| `app/schemas/dto.py` | 150 | 1 | **99%** |
| `app/services/experience_service.py` | 66 | 0 | **100%** |
| `app/services/profile_service.py` | 43 | 0 | **100%** |
| `app/services/redaction_engine.py` | 144 | 4 | **97%** |
| `app/services/redaction_rule_service.py` | 65 | 3 | **95%** |
| `app/services/resume_service.py` | 120 | 9 | **92%** |
| **合计（TOTAL）** | **588** | **17** | **97%** |

- **达标结论**：16 条单元测试 100% 通过，核心业务逻辑与校验层总体语句覆盖率达到 **97%**，远超实验 2 SRS `NFR-06` 设定的 ≥ 80% 质量目标；未覆盖的少数分支主要为数据库异常回滚 `except` 兜底路径与极少数空数据防御分支。
