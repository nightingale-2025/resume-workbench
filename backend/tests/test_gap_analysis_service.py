"""M8 单元测试：双门禁隐私审计拦截、本地三层缺口诊断、OpenAI 兼容增强与客观画像评估。"""

import json

import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    ExperienceCreate,
    LinkItem,
    ProfileDTO,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeItemUpsert,
)
from app.schemas.job_dto import (
    GapAnalysisRequest,
    JobIngestRequest,
    LlmClientConfig,
    RawJobCandidate,
)
from app.services.experience_service import ExperienceService
from app.services.gap_analysis_service import GapAnalysisService, audit_outbound_redacted_text
from app.services.job_service import JobService
from app.services.llm_client import OpenAICompatibleClient, extract_json_object
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


def _setup_workbench_fixture(db: Session) -> tuple[int, int, int, int]:
    """搭建测试用基础信息、2 条经历（仅 1 条进简历以验证母库漏选检测）与 1 条目标岗位。"""
    ProfileService(db).update_profile(
        ProfileDTO(
            name="林清风",
            phone="13800138000",
            email="linqf@jnu.edu.cn",
            location="广州",
            links=[LinkItem(label="GitHub", url="https://github.com/linqf-sec")],
        )
    )
    exp_svc = ExperienceService(db)
    e1 = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="简历工作台后端服务",
            organization="课程设计",
            role="后端开发",
            start_date="2026-09",
            is_current=True,
            content_md="- 使用 Python 与 FastAPI 开发接口服务。",
            tags=["Python", "FastAPI"],
        )
    )
    e2 = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.PROJECT,
            title="HTTP 异常流量检测引擎",
            organization="安全实验室",
            role="核心开发",
            start_date="2026-03",
            end_date="2026-06",
            content_md="- 基于正则识别 SQL注入 与 XSS 攻击流量，误报率低于 1.2%。",
            tags=["Web安全", "SQL注入", "XSS防护"],
        )
    )
    res_svc = ResumeService(db)
    resume = res_svc.create_resume(ResumeCreate(title="安全研发简历", job_category="安全研发"))
    res_svc.replace_items_atomic(
        resume.id,
        ResumeItemsSavePayload(items=[ResumeItemUpsert(experience_id=e1.id, sort_order=0)]),
    )
    report = JobService(db).ingest_jobs(
        JobIngestRequest(
            jobs=[
                RawJobCandidate(
                    source_platform="boss",
                    title="安全研发工程师",
                    company="云盾科技",
                    city="广州",
                    salary_text="18-25K",
                    work_year="应届生",
                    jd_text=(
                        "任职要求：\n"
                        "1. 熟悉 Python、FastAPI 与常见 Web安全（SQL注入 / XSS）。\n"
                        "2. 熟悉 Docker 与 Redis 缓存设计，了解 Kubernetes 加分。"
                    ),
                )
            ],
            apply_filter=False,
        )
    )
    return resume.id, e1.id, e2.id, report.pushed_jobs[0].id


def test_double_gate_backend_pii_audit_blocks_raw_pii(db_session: Session) -> None:
    """安全核心用例：前端未脱敏或绕过前端直接发送明文 PII 时，后端必须强硬拦截。"""
    resume_id, _, _, job_id = _setup_workbench_fixture(db_session)
    profile = ProfileService(db_session).get_profile()

    assert audit_outbound_redacted_text("姓名：林清风，手机 13800138000", profile)
    assert audit_outbound_redacted_text(
        "邮箱 linqf@jnu.edu.cn https://github.com/linqf-sec", profile
    )
    assert audit_outbound_redacted_text("候选人 [候选人姓名] 熟悉 Python 与 FastAPI", profile) == []

    svc = GapAnalysisService(db_session)
    with pytest.raises(ValidationDomainError, match="后端二次隐私审计拦截"):
        svc.run_gap_analysis(
            job_id,
            GapAnalysisRequest(
                resume_id=resume_id,
                redacted_resume_markdown="# 林清风\n13800138000\n使用 Python 与 FastAPI",
                use_llm=False,
            ),
        )


def test_layer1_deterministic_gap_discovers_pool_missing_overrides_and_true_gaps(
    db_session: Session,
) -> None:
    """Layer 1 本地诊断：精准识别已命中项、母库漏选经历（e2）、覆写建议与 P0/P1 真缺口。"""
    resume_id, e1_id, e2_id, job_id = _setup_workbench_fixture(db_session)
    svc = GapAnalysisService(db_session)

    out = svc.run_gap_analysis(
        job_id,
        GapAnalysisRequest(
            resume_id=resume_id,
            redacted_resume_markdown=(
                "# [候选人姓名]（安全研发）\n\n## 项目经历\n### 简历工作台后端服务\n"
                "- 使用 Python 与 FastAPI 开发接口服务。\n"
            ),
            use_llm=False,
        ),
    )

    assert out.mode == "local_rules"
    assert any("Python" in m.requirement for m in out.matched_requirements)
    # e2 在母库里且覆盖 Web安全/SQL注入/XSS，但未选进简历 -> 必须出现在 pool_missing_items！
    assert any(item.experience_id == e2_id for item in out.pool_missing_items)
    # e1 缺少量化指标 -> 产出覆写建议
    assert any(sug.experience_id == e1_id for sug in out.override_suggestions)
    # Docker / Redis / Kubernetes 既不在简历也不在母库 -> 必须进入 true_gaps（且含原话引用）
    gap_skills = {g.skill_or_requirement: g for g in out.true_gaps}
    assert "Docker" in gap_skills and "Redis" in gap_skills
    assert gap_skills["Kubernetes"].priority == "P1"  # JD 原话含“加分”
    assert "林清风" not in out.redacted_prompt_fallback
    assert "13800138000" not in out.redacted_prompt_fallback

    # 历史诊断记录查询
    history = svc.list_gap_analyses(job_id)
    assert len(history) == 1 and history[0].id == out.id

    # 客观画像指标评估（零主观打分 + 局限性说明）
    readiness = svc.compute_profile_readiness(resume_id=resume_id)
    assert len(readiness.metrics) == 4
    assert all(m.data_source for m in readiness.metrics)
    assert len(readiness.next_actions) >= 1
    assert len(readiness.limitations) >= 3

    # 支持不建手工简历版本（resume_id=None），直接基于全部经历档案分析差距
    pool_direct = svc.run_gap_analysis(
        job_id,
        GapAnalysisRequest(
            resume_id=None,
            redacted_resume_markdown=(
                "# [候选人姓名]\n- 使用 Python FastAPI 与 Web安全 SQL注入 防护开发系统。"
            ),
            use_llm=False,
        ),
    )
    assert pool_direct.resume_id is None
    assert pool_direct.mode == "local_rules"
    assert any("Web安全" in m.requirement for m in pool_direct.matched_requirements)


def test_layer2_llm_client_enhancement_and_graceful_fallbacks(db_session: Session) -> None:
    """Layer 2 LLM：JSON 解析、合法覆写合并、缺失云 Key 降级、本地 Ollama 与异常降级。"""
    assert extract_json_object('```json\n{"summary": "ok"}\n```') == {"summary": "ok"}
    with pytest.raises(ValueError):
        extract_json_object("纯文本无JSON")

    resume_id, e1_id, _, job_id = _setup_workbench_fixture(db_session)
    safe_md = "# [候选人姓名]\n- 使用 Python 与 FastAPI 开发后端服务。"

    # 1. 云端端点未传 Key -> 优雅降级为 local_rules 并带提示
    svc_no_key = GapAnalysisService(db_session)
    fb = svc_no_key.run_gap_analysis(
        job_id,
        GapAnalysisRequest(
            resume_id=resume_id,
            redacted_resume_markdown=safe_md,
            use_llm=True,
            llm_config=LlmClientConfig(
                base_url="https://api.deepseek.com/v1", model="deepseek-chat"
            ),
        ),
        api_key="",
    )
    assert fb.mode == "local_rules"
    assert "API Key" in fb.llm_fallback_notice

    # 2. Mocked LLM 正常返回增强诊断（并自动过滤非法 experience_id）
    captured_headers: dict[str, str] = {}

    def fake_post(url, headers, payload, timeout):
        captured_headers.update(headers)
        assert "林清风" not in json.dumps(payload, ensure_ascii=False)
        llm_json = {
            "summary": "大模型深度诊断：后端框架契合，需补齐容器与缓存实战。",
            "matched_requirements": [{"requirement": "Python/FastAPI", "evidence": "项目已覆盖"}],
            "override_suggestions": [
                {
                    "experience_id": e1_id,
                    "current_title": "简历工作台后端服务",
                    "jd_quote": "熟悉 Python、FastAPI",
                    "reason": "补充吞吐与测试覆盖率指标",
                    "suggested_content_md": "- 基于 FastAPI 构建 30+ REST 接口，分支覆盖率达 92%。",
                },
                {
                    "experience_id": 999999,
                    "current_title": "幻觉条目",
                    "jd_quote": "无",
                    "reason": "应被过滤",
                    "suggested_content_md": "不应入库",
                },
            ],
            "true_gaps": [
                {
                    "priority": "P0",
                    "skill_or_requirement": "Docker 容器化部署",
                    "jd_quote": "熟悉 Docker 与 Redis 缓存设计",
                    "status": "missing",
                    "estimated_duration": "1周",
                    "action_advice": "编写多阶段 Dockerfile 并补充镜像安全扫描。",
                }
            ],
            "action_plan": [
                {
                    "step": 1,
                    "priority": "P0",
                    "title": "完成 Docker 化改造",
                    "estimated_duration": "1周",
                    "deliverable": "仓库新增 docker-compose.yml",
                }
            ],
        }
        return {"choices": [{"message": {"content": f"```json\n{json.dumps(llm_json)}\n```"}}]}

    svc_llm = GapAnalysisService(db_session, llm_client=OpenAICompatibleClient(post_fn=fake_post))
    enhanced = svc_llm.run_gap_analysis(
        job_id,
        GapAnalysisRequest(
            resume_id=resume_id,
            redacted_resume_markdown=safe_md,
            use_llm=True,
            llm_config=LlmClientConfig(
                base_url="http://127.0.0.1:11434/v1", model="qwen2.5:7b"
            ),
        ),
        api_key="",
    )
    assert enhanced.mode == "llm_enhanced"
    assert enhanced.llm_model == "qwen2.5:7b"
    assert len(enhanced.override_suggestions) == 1
    assert enhanced.override_suggestions[0].experience_id == e1_id

    # 3. LLM 调用抛异常 -> 优雅降级不崩溃
    def failing_post(url, headers, payload, timeout):
        raise RuntimeError("connection refused")

    svc_err = GapAnalysisService(
        db_session, llm_client=OpenAICompatibleClient(post_fn=failing_post)
    )
    degraded = svc_err.run_gap_analysis(
        job_id,
        GapAnalysisRequest(
            resume_id=resume_id,
            redacted_resume_markdown=safe_md,
            use_llm=True,
            llm_config=LlmClientConfig(
                base_url="https://api.example.com/v1", model="test-model"
            ),
        ),
        api_key="sk-test-never-saved",
    )
    assert degraded.mode == "local_rules"
    assert "connection refused" in degraded.llm_fallback_notice
    assert "sk-test-never-saved" not in degraded.redacted_prompt_fallback


def test_regression_custom_rules_audit_jd_scrub_and_preferred_section_p1(
    db_session: Session,
) -> None:
    """回归覆盖 QA #1/#2/#8：后端强制自定义规则、JD 联系方式脱敏、加分项整段继承 P1。"""
    resume_id, _, _, _ = _setup_workbench_fixture(db_session)
    RedactionRuleService(db_session).create_rule(
        CustomRedactionRuleDTO(
            name="高校词典",
            pattern="暨南大学",
            replacement="[某双一流高校]",
            match_type="exact",
            enabled=True,
        )
    )
    RedactionRuleService(db_session).create_rule(
        CustomRedactionRuleDTO(
            name="已禁用规则",
            pattern="FastAPI",
            replacement="[框架]",
            match_type="exact",
            enabled=False,
        )
    )

    # 构造含 HR 邮箱/电话 与 独立“加分项：”段落的目标岗位
    job = JobService(db_session).ingest_jobs(
        JobIngestRequest(
            jobs=[
                RawJobCandidate(
                    source_platform="boss",
                    title="安全平台研发工程师",
                    company="云盾科技",
                    city="广州",
                    jd_text=(
                        "任职要求：\n"
                        "1. 熟悉 Python、FastAPI 与 Docker 容器化。\n"
                        "加分项：\n"
                        "1. 熟悉 Go 与 Rust 语言。\n"
                        "2. 了解 Kafka 消息队列。\n"
                        "简历投递：hr-sec@yundun-corp.cn，联系电话 13911223344。"
                    ),
                )
            ],
            apply_filter=False,
        )
    ).pushed_jobs[0]

    svc = GapAnalysisService(db_session)

    # QA #1：未脱敏的自定义词 / 无协议 URL / 学号 必须被后端二次门禁拦截
    for bad_text in (
        "就读于暨南大学，熟悉 Python 与 FastAPI。",
        "开源主页 github.com/demo-user/repo，熟悉 Python。",
        "学号：2024102080，熟悉 Python 与 FastAPI。",
    ):
        with pytest.raises(ValidationDomainError, match="后端二次隐私审计拦截"):
            svc.run_gap_analysis(
                job.id,
                GapAnalysisRequest(
                    resume_id=resume_id,
                    redacted_resume_markdown=bad_text,
                    use_llm=False,
                ),
            )

    # QA #2 & #8：脱敏后合法输入 -> JD 中 HR 邮箱/电话必须被清洗，加分项整段标为 P1
    out = svc.run_gap_analysis(
        job.id,
        GapAnalysisRequest(
            resume_id=resume_id,
            redacted_resume_markdown="# [候选人姓名]\n- 熟悉 Python 与 FastAPI 后端服务开发。",
            use_llm=False,
        ),
    )
    assert "hr-sec@yundun-corp.cn" not in out.redacted_prompt_fallback
    assert "13911223344" not in out.redacted_prompt_fallback
    assert "[电子邮箱]" in out.redacted_prompt_fallback
    assert "[手机号]" in out.redacted_prompt_fallback

    gaps_by_skill = {g.skill_or_requirement: g for g in out.true_gaps}
    assert gaps_by_skill["Docker"].priority == "P0"
    assert gaps_by_skill["Go"].priority == "P1"
    assert gaps_by_skill["Rust"].priority == "P1"
    assert gaps_by_skill["Kafka"].priority == "P1"


def test_final_prompt_and_legacy_copy_are_rescanned(db_session: Session):
    from app.models.entities import GapAnalysis

    resume_id, _, _, job_id = _setup_workbench_fixture(db_session)
    job = JobService(db_session).get_job(job_id)
    job.title = "研发（指导教师：王小明）"
    job.job_category = "项目编号：ZZ89012"
    job.company = "Atlas42"
    job.jd_text = "要求 Python，原 Atlas42 战队。联系人：赵同学"
    seen = []

    def fake_post(url, headers, payload, timeout):
        seen.append(payload["messages"][-1]["content"])
        data = {
            "matched_requirements": [
                {"requirement": "熟练掌握Go、Python", "evidence": "档案只有 Python"},
                {"requirement": "Python", "evidence": "开发接口"},
                {"requirement": "Django", "evidence": "个人项目"},
            ],
            "true_gaps": [
                {"priority": "P0", "skill_or_requirement": "Go语言",
                 "jd_quote": "熟练掌握Go、Python", "status": "missing",
                 "estimated_duration": "4周", "action_advice": "练习 Go"}
            ],
        }
        return {"choices": [{"message": {"content": json.dumps(data)}}]}

    svc = GapAnalysisService(db_session, llm_client=OpenAICompatibleClient(post_fn=fake_post))
    out = svc.run_gap_analysis(job_id, GapAnalysisRequest(
        resume_id=resume_id,
        redacted_resume_markdown="已完成 Python 项目，具备后端基础。",
        use_llm=True,
    ))
    assert out.mode == "llm_enhanced"
    assert [m.status for m in out.matched_requirements] == ["partial", "matched", "matched"]
    row = db_session.get(GapAnalysis, out.id)
    assert row is not None
    assert seen == [out.redacted_prompt_fallback] == [row.redacted_prompt_fallback]
    legacy = "指导教师：王小明，项目负责人，编号 ZZ89012，原 Atlas42 战队，联系人：赵同学"
    row.redacted_prompt_fallback = legacy + "\n标签：Atlas42、王小明、ZZ89012"
    old = json.loads(row.matched_requirements_json)
    for m in old:
        m.pop("status", None)
    row.matched_requirements_json = json.dumps(old)
    db_session.commit()
    history = svc.list_gap_analyses(job_id)[0]
    assert history.matched_requirements[0].status == "partial"
    assert row.redacted_prompt_fallback.startswith(legacy)
    for value in ("王小明", "赵同学", "ZZ89012", "Atlas42"):
        assert value not in seen[0]
        assert value not in history.redacted_prompt_fallback
    assert "Python" in seen[0]


def test_local_compound_requirements_do_not_claim_missing_skills(db_session: Session):
    resume_id, _, _, job_id = _setup_workbench_fixture(db_session)
    job = JobService(db_session).get_job(job_id)
    job.jd_text = "熟练掌握Go、Python"
    job.extracted_skills_json = json.dumps(["Go", "Python"])
    out = GapAnalysisService(db_session).run_gap_analysis(
        job_id, GapAnalysisRequest(
            resume_id=resume_id, redacted_resume_markdown="具备 Python、Django 应用经验"
        )
    )
    assert [m.requirement for m in out.matched_requirements] == ["Python"]
    assert any(g.skill_or_requirement == "Go" for g in out.true_gaps)


def test_context_protects_titles_reintroduced_by_item_index(db_session: Session):
    _, _, _, job_id = _setup_workbench_fixture(db_session)
    ExperienceService(db_session).create_experience(ExperienceCreate(
        category=ExperienceCategory.PROJECT,
        title="Atlas42 与王小明的课程设计",
        organization="指导教师：王小明",
        content_md="原 Atlas42 战队，负责 JavaScript 项目",
        start_date="2025-01",
        is_current=True,
    ))
    job = JobService(db_session).get_job(job_id)
    job.extracted_skills_json = json.dumps(["Java", "JavaScript"])
    job.jd_text = "要求 Java、JavaScript"
    service = GapAnalysisService(db_session)
    report = service.run_gap_analysis(job_id, GapAnalysisRequest(
        redacted_resume_markdown="熟练使用 JavaScript 参与课程设计。"
    ))
    for text in (report.redacted_prompt_fallback,
                 service.list_gap_analyses(job_id)[0].redacted_prompt_fallback):
        assert "课程设计" in text
        assert "Atlas42" not in text and "王小明" not in text
    assert [(m.requirement, m.status) for m in report.matched_requirements] == [
        ("JavaScript", "matched")
    ]
    assert any(g.skill_or_requirement == "Java" for g in report.true_gaps)
