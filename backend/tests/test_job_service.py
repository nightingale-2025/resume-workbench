"""M7 岗位雷达单元测试：清洗归一化、预设筛选、MCP stdio 适配器、TTL 缓存冷却与方向趋势。"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateItemError, EntityNotFoundError, ValidationDomainError
from app.schemas.dto import ResumeCreate
from app.schemas.job_dto import (
    JobCollectRequest,
    JobFilterPresetCreate,
    JobIngestRequest,
    JobPostingUpdate,
    PlatformDiagnosticOut,
    RawJobCandidate,
)
from app.services.job_adapters import AdapterFetchResult, JobSourceAdapter, McpJobsAdapter
from app.services.job_normalizer import (
    evaluate_job_with_preset,
    extract_skills,
    infer_job_category,
    normalize_candidate,
    normalize_city,
    parse_raw_jd_text,
    parse_salary_k,
    parse_work_year_min,
)
from app.services.job_service import JobService
from app.services.resume_service import ResumeService


class _StubAdapter(JobSourceAdapter):
    adapter_id = "mcp_jobs"
    display_name = "测试桩适配器"
    description = "单元测试专用"

    def __init__(self, responses: list[AdapterFetchResult]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def check_status(self, cooldowns: dict[str, int]):
        from app.schemas.job_dto import AdapterStatusOut

        return AdapterStatusOut(
            id=self.adapter_id,
            name=self.display_name,
            available=True,
            description=self.description,
            discovered_tools=["mcp_search_job"],
            cooldowns=cooldowns,
        )

    def fetch(self, req: JobCollectRequest) -> AdapterFetchResult:
        self.calls += 1
        return self._responses.pop(0)


def test_normalizer_city_salary_years_skills_and_jd_parser() -> None:
    """等价类与边界：城市归一化、多种薪资格式、年限解析、技能抽取与多段 JD 文本解析。"""
    assert normalize_city("广东省广州市-天河区") == "广州"
    assert normalize_city("深圳市·南山") == "深圳"
    assert normalize_city("") == ""

    assert parse_salary_k("15-25K·14薪") == (15, 25)
    assert parse_salary_k("1.5-2.5万") == (15, 25)
    assert parse_salary_k("250-350元/天") == (6, 8)
    assert parse_salary_k("20K以上") == (20, 20)
    assert parse_salary_k("薪资面议") == (None, None)

    assert parse_work_year_min("在校/应届") == 0
    assert parse_work_year_min("1-3年") == 1
    assert parse_work_year_min("5年以上") == 5
    assert parse_work_year_min("", title="后端实习生") == 0
    assert parse_work_year_min("") is None

    assert infer_job_category("AI Agent 研发工程师", "LLM MCP RAG") == "AI 应用开发"
    assert infer_job_category("渗透测试工程师", "OWASP 漏洞") == "网络安全"
    assert infer_job_category("前端工程师", "Vue 3 TypeScript") == "前端开发"

    skills = extract_skills("熟悉 Python, FastAPI, Go, SQL注入, Docker 与 MCP 协议")
    assert {"Python", "FastAPI", "Go", "SQL注入", "Docker", "MCP"}.issubset(set(skills))

    raw_text = (
        "岗位：安全研发实习生\n"
        "公司：星盾安全\n"
        "城市：广州市\n"
        "薪资：300-400元/天\n"
        "经验：在校生\n"
        "学历：本科\n"
        "链接：https://example.com/jobs/1\n"
        "要求熟悉 Python、FastAPI 与隐私脱敏。\n"
        "---\n"
        "后端开发工程师\n"
        "深圳 18-24K 本科 熟练使用 Python、Redis、Docker。"
    )
    parsed = parse_raw_jd_text(raw_text)
    assert len(parsed) == 2
    assert parsed[0].title == "安全研发实习生"
    assert parsed[0].source_url == "https://example.com/jobs/1"
    assert parsed[1].city == "深圳"
    assert parsed[1].salary_text == "18-24K"


def test_filter_engine_all_rejection_reasons_and_pass() -> None:
    """判定表覆盖：排除词、必含词、城市、薪资下限、经验年限、岗位性质与学历门槛。"""
    preset = JobFilterPresetCreate(
        name="严格校招网安",
        keywords=["Python", "安全"],
        bonus_keywords=["FastAPI", "Docker"],
        exclude_keywords=["外包"],
        cities=["广州", "深圳"],
        min_salary_k=12,
        max_work_years=1,
        education_levels=["本科"],
        job_types=["校招", "实习"],
    )

    good = normalize_candidate(
        RawJobCandidate(
            title="安全研发校招工程师",
            company="好公司",
            city="广州市",
            salary_text="18-24K",
            work_year="应届生",
            education="本科",
            jd_text="使用 Python、FastAPI 与 Docker 开发安全网关",
        )
    )
    passed, reasons, score = evaluate_job_with_preset(good, preset, reference_skills={"Python"})
    assert passed is True
    assert reasons == []
    assert score >= 75

    bad = normalize_candidate(
        RawJobCandidate(
            title="外包高级架构师",
            company="某外包",
            city="北京",
            salary_text="8-10K",
            work_year="5年以上",
            education="硕士",
            job_type="社招",
            jd_text="外包驻场项目，不需要编写代码。",
        )
    )
    passed_b, reasons_b, _ = evaluate_job_with_preset(bad, preset)
    assert passed_b is False
    joined = " | ".join(reasons_b)
    assert "命中排除词" in joined
    assert "缺少必含关键词" in joined
    assert "城市不符" in joined
    assert "薪资低于下限" in joined
    assert "经验年限超限" in joined
    assert "岗位性质不符" in joined
    assert "学历门槛高于预设" in joined


def test_mcp_jobs_adapter_parsing_partial_handoff_and_errors() -> None:
    """MCP stdio 适配器测试：正常多平台返回、登录墙人机交接、错误响应与不可用降级。"""

    def ok_runner(cmd, requests, timeout):
        assert requests[0]["method"] == "initialize"
        assert requests[2]["params"]["name"] == "mcp_search_job"
        payload = {
            "coverage": "public_page",
            "partial": True,
            "jobs": [
                {
                    "platform": "boss",
                    "id": "b-101",
                    "title": "安全研发工程师",
                    "company": "示例科技",
                    "city": "广州",
                    "salary": "20-28K",
                    "workYear": "应届",
                    "education": "本科",
                    "url": "https://www.zhipin.com/job_detail/b-101.html",
                    "description": "熟悉 Python FastAPI 与隐私脱敏",
                }
            ],
            "platformStatus": [
                {"platform": "boss", "status": "ok", "message": "公开页采集成功"},
                {
                    "platform": "liepin",
                    "status": "login_required",
                    "message": "需要登录查看完整结果，请前往原站完成",
                    "handoffUrl": "https://www.liepin.com/",
                },
            ],
        }
        return [
            {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05"}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "result": {
                    "content": [{"type": "text", "text": __import__("json").dumps(payload)}]
                },
            },
        ]

    adapter = McpJobsAdapter(command=["npx", "-y", "mcp-jobs"], runner=ok_runner)
    status_out = adapter.check_status({"boss": 0})
    assert status_out.available is True
    assert "mcp_search_job" in status_out.discovered_tools

    res = adapter.fetch(JobCollectRequest(adapter="mcp_jobs", keyword="安全", city="广州"))
    assert res.failed is False
    assert res.partial is True
    assert len(res.candidates) == 1
    assert res.candidates[0].title == "安全研发工程师"
    assert any(d.status == "login_required" and d.handoff_url for d in res.diagnostics)

    # JSON-RPC 报错分支
    err_adapter = McpJobsAdapter(
        command=["npx"],
        runner=lambda c, r, t: [{"jsonrpc": "2.0", "id": 2, "error": {"message": "tool crashed"}}],
    )
    err_res = err_adapter.fetch(JobCollectRequest(adapter="mcp_jobs", keyword="安全"))
    assert err_res.failed is True
    assert "tool crashed" in err_res.diagnostics[0].message

    # 超时异常分支
    def timeout_runner(c, r, t):
        raise TimeoutError("timed out")

    t_adapter = McpJobsAdapter(command=["npx"], runner=timeout_runner)
    assert t_adapter.fetch(JobCollectRequest(adapter="mcp_jobs", keyword="安全")).failed is True

    # 缺失响应分支
    empty_adapter = McpJobsAdapter(command=["npx"], runner=lambda c, r, t: [])
    assert empty_adapter.fetch(JobCollectRequest(adapter="mcp_jobs", keyword="安全")).failed is True

    # 本机不存在可执行文件分支
    missing_adapter = McpJobsAdapter(command=["__nonexistent_mcp_jobs_bin__"])
    assert missing_adapter.check_status({}).available is False
    missing_res = missing_adapter.fetch(JobCollectRequest(adapter="mcp_jobs"))
    assert missing_res.diagnostics[0].status == "unavailable"
    assert missing_adapter.get_runtime_status().available is False
    assert missing_adapter.trigger_platform_login("zhipin").state == "unavailable"

    # 真实 mcp-jobs@2.0.0 metadata.sources 与 get_runtime_status / fetch_job_detail 解析测试
    def v2_runner(cmd, requests, timeout):
        method_by_id = {r["id"]: r for r in requests if "id" in r}
        out_msgs = []
        for req_id, req_msg in method_by_id.items():
            method = req_msg["method"]
            if method == "initialize":
                out_msgs.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"serverInfo": {"name": "mcp-jobs", "version": "2.0.0"}},
                    }
                )
            elif method == "tools/list":
                out_msgs.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"tools": [{"name": "mcp_search_job"}]},
                    }
                )
            elif method == "tools/call":
                tname = req_msg["params"]["name"]
                if tname == "mcp_profile_status":
                    body = {
                        "managedChromeRunning": True,
                        "hasSavedProfile": True,
                        "platforms": [
                            {
                                "platform": "zhipin",
                                "loggedIn": "true",
                                "sessionEvidence": "cookie",
                                "note": "已登录",
                            }
                        ],
                    }
                elif tname == "mcp_job_detail":
                    body = {"description": "完整 JD：熟悉 Python FastAPI Docker"}
                else:
                    body = {
                        "jobs": [],
                        "metadata": {
                            "sources": [
                                {
                                    "source": "zhipin",
                                    "status": "login_required",
                                    "browserUrl": "https://www.zhipin.com/",
                                    "action": "需登录",
                                },
                                {
                                    "source": "51job",
                                    "status": "empty",
                                    "scanned": 10,
                                    "publicPageUrl": "https://m.51job.com/",
                                },
                            ]
                        },
                    }
                out_msgs.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {"type": "text", "text": __import__("json").dumps(body)}
                            ]
                        },
                    }
                )
        return out_msgs

    v2_adapter = McpJobsAdapter(command=["npx.cmd"], runner=v2_runner)
    rt = v2_adapter.get_runtime_status()
    assert rt.available is True
    assert rt.server_version == "2.0.0"
    assert rt.platforms[0].label == "BOSS直聘"
    v2_fetch = v2_adapter.fetch(JobCollectRequest(adapter="mcp_jobs", keyword="Python"))
    assert v2_fetch.failed is False
    assert v2_fetch.partial is True
    assert any(
        d.platform == "zhipin" and d.status == "login_required" for d in v2_fetch.diagnostics
    )
    detail = v2_adapter.fetch_job_detail("https://www.zhipin.com/job_detail/1.html")
    assert "FastAPI" in detail["description"]

    # 验证 Chrome 路径探测与子进程环境注入，以及重新点击平台可中止旧登录会话
    from app.services.job_adapters import _ACTIVE_LOGINS, _build_mcp_subprocess_env

    env = _build_mcp_subprocess_env()
    assert env.get("MCP_JOBS_PROBE_USER_CDP") == "1"

    _ACTIVE_LOGINS["zhipin"] = {"started_at": 0.0, "cancel_event": None, "proc": None}
    reopen = v2_adapter.trigger_platform_login("zhipin", wait_seconds=60)
    assert reopen.state == "waiting_for_login"

    # 多关键词合并去重检索：一次 MCP stdio 会话逐词发起 tools/call 并合并结果
    seen_keywords: list[str] = []

    def multi_kw_runner(cmd, requests, timeout):
        resps = []
        for req_msg in requests:
            if "id" not in req_msg:
                continue
            if req_msg["method"] == "initialize":
                resps.append({"jsonrpc": "2.0", "id": req_msg["id"], "result": {}})
            elif req_msg["method"] == "tools/call":
                kw = req_msg["params"]["arguments"]["keyword"]
                seen_keywords.append(kw)
                body = {
                    "jobs": [
                        {
                            "source": "zhipin",
                            "id": f"job-{kw}",
                            "title": f"{kw} 工程师",
                            "company": "星辰安全",
                            "city": "广州",
                        },
                        {
                            "source": "zhipin",
                            "id": "job-shared",
                            "title": "安全研发工程师",
                            "company": "星辰安全",
                            "city": "广州",
                        },
                    ],
                    "metadata": {"sources": [{"source": "zhipin", "status": "ok"}]},
                }
                resps.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_msg["id"],
                        "result": {
                            "content": [
                                {"type": "text", "text": __import__("json").dumps(body)}
                            ]
                        },
                    }
                )
        return resps

    multi_adapter = McpJobsAdapter(command=["npx.cmd"], runner=multi_kw_runner)
    multi_res = multi_adapter.fetch(
        JobCollectRequest(adapter="mcp_jobs", keywords=["Python", "漏洞挖掘", "零信任"])
    )
    assert seen_keywords == ["Python", "漏洞挖掘", "零信任"]
    # 3 个词各返回 1 个独有岗 + 1 个共享岗 -> 去重后恰好 4 条
    assert len(multi_res.candidates) == 4


def test_job_service_presets_collect_cache_cooldown_stale_and_trends(db_session: Session) -> None:
    """服务层综合测试：预设 CRUD、TTL 热缓存、冷却限流、失败 24h Stale 兜底、岗位 CRUD 与趋势。"""
    svc = JobService(db_session)

    # 空库趋势应返回明确样本不足失效条件
    empty_trends = svc.compute_trends()
    assert empty_trends.total_jobs == 0
    assert empty_trends.invalidation_conditions

    # 1. 预设 CRUD + 重名拦截
    preset = svc.create_preset(
        JobFilterPresetCreate(
            name="网安校招默认",
            keywords=["Python"],
            exclude_keywords=["外包"],
            cities=["广州", "深圳", "杭州"],
            max_work_years=1,
            is_default=True,
        )
    )
    with pytest.raises(DuplicateItemError):
        svc.create_preset(JobFilterPresetCreate(name="网安校招默认"))

    updated = svc.update_preset(
        preset.id,
        JobFilterPresetCreate(
            name="网安校招默认",
            keywords=["Python"],
            exclude_keywords=["外包"],
            cities=["广州", "深圳", "杭州"],
            max_work_years=1,
            is_default=True,
        ),
    )
    assert updated.id == preset.id

    # 2. 使用离线演示源采集 + 预设筛选 + 重复幂等更新
    report = svc.collect_jobs(
        JobCollectRequest(adapter="offline_demo", preset_id=preset.id),
        reference_skills={"Python", "FastAPI", "隐私脱敏"},
    )
    assert report.collected_total == 10
    assert report.passed_count >= 4
    assert report.filtered_out_count >= 3
    assert any("外包" in " ".join(s.reasons) for s in report.filtered_out_samples)

    # 二次采集命中 10 分钟热缓存
    cached_report = svc.collect_jobs(JobCollectRequest(adapter="offline_demo", preset_id=preset.id))
    assert cached_report.cache_status == "cached"
    assert cached_report.dedup_updated_count == cached_report.passed_count

    # 3. 岗位列表筛选、更新关联简历、解绑与趋势统计
    jobs = svc.list_jobs(q="安全", sort="date_desc")
    assert len(jobs) >= 1
    resume = ResumeService(db_session).create_resume(
        ResumeCreate(title="安全简历", job_category="安全研发")
    )
    patched = svc.update_job(
        jobs[0].id,
        JobPostingUpdate(status="shortlisted", linked_resume_id=resume.id, notes="重点冲刺"),
    )
    assert patched.status == "shortlisted"
    assert patched.linked_resume_id == resume.id

    with pytest.raises(EntityNotFoundError):
        svc.update_job(jobs[0].id, JobPostingUpdate(linked_resume_id=99999))

    trends = svc.compute_trends()
    assert trends.total_jobs >= 4
    assert len(trends.top_skills) >= 3
    assert len(trends.invalidation_conditions) >= 2

    # 4. 冷却期与失败 24h Stale 兜底测试（注入可控时钟与桩适配器）
    clock = [datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)]
    sample_cand = RawJobCandidate(
        source_platform="boss",
        external_id="stub-1",
        title="Python 安全工程师",
        company="可信云",
        city="广州",
        salary_text="18-22K",
        work_year="应届",
        jd_text="Python 安全 FastAPI",
    )
    stub = _StubAdapter(
        [
            AdapterFetchResult(
                candidates=[sample_cand],
                diagnostics=[PlatformDiagnosticOut(platform="boss", status="ok", message="ok")],
            ),
            AdapterFetchResult(
                candidates=[],
                failed=True,
                diagnostics=[
                    PlatformDiagnosticOut(platform="boss", status="error", message="down")
                ],
            ),
        ]
    )
    governed = JobService(db_session, adapters={"mcp_jobs": stub}, now_fn=lambda: clock[0])
    r1 = governed.collect_jobs(
        JobCollectRequest(adapter="mcp_jobs", keyword="安全", preset_id=preset.id)
    )
    assert r1.cache_status == "live"
    assert stub.calls == 1

    # 2 秒后 force_refresh 仍在 6s 冷却期内 -> 应自动回退旧缓存 stale，不打上游
    clock[0] += timedelta(seconds=2)
    r2 = governed.collect_jobs(
        JobCollectRequest(
            adapter="mcp_jobs", keyword="安全", preset_id=preset.id, force_refresh=True
        )
    )
    assert r2.cache_status == "stale"
    assert stub.calls == 1

    # 3 秒后查询全新关键词仍在冷却期内且无旧缓存 -> 返回 rate_limited
    clock[0] += timedelta(seconds=1)
    r3 = governed.collect_jobs(
        JobCollectRequest(adapter="mcp_jobs", keyword="全新关键词", preset_id=preset.id)
    )
    assert r3.cache_status == "rate_limited"
    assert r3.platform_diagnostics[0].status == "rate_limited"

    # 15 分钟后缓存与冷却均已过期，但上游失败 -> 自动触发 24h Stale 兜底
    clock[0] += timedelta(minutes=15)
    r4 = governed.collect_jobs(
        JobCollectRequest(adapter="mcp_jobs", keyword="安全", preset_id=preset.id)
    )
    assert r4.cache_status == "stale"
    assert r4.passed_count == 1
    assert stub.calls == 2

    # 5. 手动粘贴文本导入与删除
    ingested = svc.ingest_jobs(
        JobIngestRequest(
            raw_text=(
                "岗位：Python安全开发实习\n公司：广安科\n城市：广州\n"
                "薪资：300-350元/天\n经验：实习\n熟悉 Python 与安全审计。"
            ),
            apply_filter=True,
            preset_id=preset.id,
        )
    )
    assert ingested.passed_count == 1
    assert ingested.newly_inserted_count == 1
    svc.delete_job(ingested.pushed_jobs[0].id)
    svc.delete_preset(preset.id)
    with pytest.raises(ValidationDomainError):
        svc.collect_jobs(JobCollectRequest.model_construct(adapter="unknown"))  # type: ignore[arg-type]


def test_mcp_session_evidence_harvest_mapping_dedup_and_enrich_regression(
    db_session: Session,
) -> None:
    """回归覆盖：mcp-jobs sessionEvidence 状态映射、harvest 字段/数字城市码、去重与补全详情校验。"""
    import json

    def status_and_harvest_runner(cmd, requests, timeout):
        out = []
        for req_msg in requests:
            if "id" not in req_msg:
                continue
            method = req_msg["method"]
            if method == "initialize":
                out.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_msg["id"],
                        "result": {"serverInfo": {"name": "mcp-jobs", "version": "2.0.0"}},
                    }
                )
            elif method == "tools/list":
                out.append({"jsonrpc": "2.0", "id": req_msg["id"], "result": {"tools": []}})
            elif method == "tools/call":
                name = req_msg["params"]["name"]
                if name == "mcp_profile_status":
                    body = {
                        "managedChromeRunning": True,
                        "hasSavedProfile": True,
                        "browserClosedWithSavedProfile": False,
                        "platforms": [
                            {
                                "platform": "zhipin",
                                "loggedIn": "unknown",
                                "sessionEvidence": "credential_present",
                                "lastLoginAt": "2026-12-21T13:31:03Z",
                            },
                            {
                                "platform": "51job",
                                "loggedIn": "unknown",
                                "sessionEvidence": "credential_missing",
                            },
                        ],
                    }
                elif name == "mcp_search_job":
                    body = {
                        "jobs": [
                            {
                                "source": "zhipin",
                                "encryptJobId": "abc123XYZ",
                                "jobName": "安全开发工程师",
                                "brandName": "星盾安全",
                                "city": 101280100,
                                "salaryDesc": "20-30K",
                                "jobExperience": "应届生",
                                "jobDegree": "本科",
                                "jobDetail": "https://www.zhipin.com/job_detail/abc123XYZ.html",
                            },
                            {
                                "source": "liepin",
                                "title": "渗透测试工程师",
                                "comp": {"compName": "蓝鲸网安"},
                                "dq": "999999999",
                                "jobDetail": "https://www.liepin.com/job/lp1.shtml",
                            },
                            {
                                "source": "liepin",
                                "title": "渗透测试工程师",
                                "jobDetail": "https://www.liepin.com/job/lp2.shtml",
                            },
                        ],
                        "metadata": {"sources": [{"source": "zhipin", "status": "ok"}]},
                    }
                elif name == "mcp_job_detail":
                    url = req_msg["params"]["arguments"]["url"]
                    if "abc123XYZ" in url:
                        body = {
                            "status": "ok",
                            "detail": {
                                "jobDescription": "岗位职责：熟悉 Python、FastAPI 与 Docker。"
                            },
                        }
                    else:
                        body = {"status": "login_required", "detail": None}
                else:
                    body = {}
                out.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_msg["id"],
                        "result": {"content": [{"type": "text", "text": json.dumps(body)}]},
                    }
                )
        return out

    adapter = McpJobsAdapter(command=["npx.cmd"], runner=status_and_harvest_runner)
    rt = adapter.get_runtime_status()
    by_plat = {p.platform: p for p in rt.platforms}
    assert by_plat["zhipin"].logged_in == "logged_in"
    assert by_plat["51job"].logged_in == "ready"

    # 模拟浏览器关闭但有已保存会话
    def closed_runner(cmd, requests, timeout):
        out = []
        for req_msg in requests:
            if "id" not in req_msg:
                continue
            if req_msg["method"] == "initialize":
                out.append({"jsonrpc": "2.0", "id": req_msg["id"], "result": {}})
            elif req_msg["method"] == "tools/list":
                out.append({"jsonrpc": "2.0", "id": req_msg["id"], "result": {"tools": []}})
            else:
                body = {
                    "managedChromeRunning": False,
                    "hasSavedProfile": True,
                    "browserClosedWithSavedProfile": True,
                    "platforms": [
                        {
                            "platform": "zhipin",
                            "loggedIn": "unknown",
                            "sessionEvidence": "unavailable",
                            "lastLoginAt": "2026-12-21T13:31:03Z",
                        }
                    ],
                }
                out.append(
                    {
                        "jsonrpc": "2.0",
                        "id": req_msg["id"],
                        "result": {"content": [{"type": "text", "text": json.dumps(body)}]},
                    }
                )
        return out

    closed_rt = McpJobsAdapter(command=["npx.cmd"], runner=closed_runner).get_runtime_status()
    assert closed_rt.browser_closed_with_saved_profile is True
    assert closed_rt.platforms[0].logged_in == "saved_session"

    # 测试采集、字段转译、URL 去重防误合并、以及 newly_inserted_count 区分
    svc = JobService(db_session, adapters={"mcp_jobs": adapter})
    first = svc.collect_jobs(JobCollectRequest(adapter="mcp_jobs", keyword="工程师"))
    assert first.collected_total == 3
    assert first.passed_count == 3
    assert first.newly_inserted_count == 3
    assert first.dedup_updated_count == 0

    boss_job = next(j for j in first.pushed_jobs if j.source_platform == "zhipin")
    assert boss_job.city == "广州"
    assert boss_job.company == "星盾安全"
    assert boss_job.source_url == "https://www.zhipin.com/job_detail/abc123XYZ.html"

    liepin_jobs = [j for j in first.pushed_jobs if j.source_platform == "liepin"]
    assert len(liepin_jobs) == 2
    assert any(j.company == "蓝鲸网安" and j.city == "" for j in liepin_jobs)

    # 缓存命中二次采集：newly_inserted_count 应为 0，dedup_updated_count 为 3
    second = svc.collect_jobs(JobCollectRequest(adapter="mcp_jobs", keyword="工程师"))
    assert second.cache_status == "cached"
    assert second.newly_inserted_count == 0
    assert second.dedup_updated_count == 3

    # enrich_job_detail 成功读取嵌套 detail.jobDescription；未登录空正文返回 422
    enriched = svc.enrich_job_detail(boss_job.id)
    assert "Docker" in enriched.jd_text
    assert "Docker" in enriched.extracted_skills

    with pytest.raises(ValidationDomainError, match="需要登录"):
        svc.enrich_job_detail(liepin_jobs[0].id)

    assert normalize_city("101280100") == "广州"
    assert normalize_city("999999999") == ""


def test_chrome_session_persistence_and_enrich_error_branches(
    db_session: Session, tmp_path
) -> None:
    """补充覆盖 Chrome 会话持久化写入、无 URL 补全报错及受限/缺浏览器错误分支。"""
    import json

    from app.services.job_adapters import (
        _ensure_chrome_session_persistence,
        _extract_source_url_from_entry,
    )

    profile_dir = tmp_path / "chrome_profile"
    _ensure_chrome_session_persistence(str(profile_dir))
    pref_path = profile_dir / "Default" / "Preferences"
    prefs = json.loads(pref_path.read_text(encoding="utf-8"))
    assert prefs["session"]["restore_on_startup"] == 1
    assert prefs["profile"]["exit_type"] == "Normal"
    # 幂等二次调用不破坏已写入内容
    _ensure_chrome_session_persistence(str(profile_dir))

    assert (
        _extract_source_url_from_entry({}, "zhipin", "xyz999")
        == "https://www.zhipin.com/job_detail/xyz999.html"
    )

    # 无 source_url 补全报错
    svc = JobService(db_session)
    no_url_job = svc.ingest_jobs(
        JobIngestRequest(
            jobs=[RawJobCandidate(source_platform="manual", title="无链接岗位")],
            apply_filter=False,
        )
    ).pushed_jobs[0]
    with pytest.raises(ValidationDomainError, match="缺少官方原站链接"):
        svc.enrich_job_detail(no_url_job.id)

    # access_restricted / browser_required 错误文案分支
    for status_code, expected_msg in (
        ("access_restricted", "安全验证"),
        ("browser_required", "未检测到托管 Chrome"),
    ):
        def _err_runner(cmd, requests, timeout, _code=status_code):
            return [
                {"jsonrpc": "2.0", "id": 1, "result": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {
                        "content": [
                            {"type": "text", "text": json.dumps({"status": _code, "detail": None})}
                        ]
                    },
                },
            ]

        svc_err = JobService(
            db_session,
            adapters={"mcp_jobs": McpJobsAdapter(command=["npx.cmd"], runner=_err_runner)},
        )
        url_job = svc_err.ingest_jobs(
            JobIngestRequest(
                jobs=[
                    RawJobCandidate(
                        source_platform="zhipin",
                        title=f"测试-{status_code}",
                        source_url=f"https://www.zhipin.com/job_detail/{status_code}.html",
                    )
                ],
                apply_filter=False,
            )
        ).pushed_jobs[0]
        with pytest.raises(ValidationDomainError, match=expected_msg):
            svc_err.enrich_job_detail(url_job.id)


@pytest.mark.parametrize(
    "payload",
    [
        {"jobDetail": {"jobDescription": "熟练使用 Python 和 Docker。"}},
        {"jobDetail": None, "detail": {"description": "熟练使用 Python 和 Docker。"}},
        {"jobDetail": "https://example.org/job", "jd": "熟练使用 Python 和 Docker。"},
        {"jobDetail": {"jobDescription": "<div> </div>"}, "jobDesc": "熟练使用 Python 和 Docker。"},
    ],
)
def test_enrich_job_detail_compatible_shapes(db_session: Session, monkeypatch, payload):
    adapter = McpJobsAdapter(command=["mock"])
    monkeypatch.setattr(adapter, "fetch_job_detail", lambda url: payload)
    svc = JobService(db_session, adapters={"mcp_jobs": adapter})
    job = svc.ingest_jobs(
        JobIngestRequest(
            jobs=[RawJobCandidate(title="开发实习", source_url="https://example.org/job")],
            apply_filter=False,
        )
    ).pushed_jobs[0]
    result = svc.enrich_job_detail(job.id)
    assert result.jd_text == "熟练使用 Python 和 Docker。"
    assert "Docker" in result.extracted_skills
    monkeypatch.setattr(adapter, "fetch_job_detail", lambda url: {"jobDetail": {}})
    with pytest.raises(ValidationDomainError, match="未能补全"):
        svc.enrich_job_detail(job.id)
    assert svc.get_job(job.id).jd_text == result.jd_text


def test_match_any_keyword_in_live_cached_and_stale_results(db_session: Session):
    rows = [
        RawJobCandidate(title="高级安全研发工程师", city="广州"),
        RawJobCandidate(title="开发实习", skills=["Python"], city="广州"),
        RawJobCandidate(title="工程助理", jd_text="熟悉 python 和 SQL", city="广州"),
        RawJobCandidate(title="财务专员", company="Python 科技", city="广州"),
        RawJobCandidate(title="客服经理", city="广州"),
        RawJobCandidate(title="Python 外包开发", city="广州"),
        RawJobCandidate(title="Python 开发", city="深圳"),
        RawJobCandidate(title="安全研发主管", city="广州", work_year="10年以上"),
        RawJobCandidate(title="Python 实习生", city="广州", salary_text="3-4K"),
    ]
    stub = _StubAdapter([AdapterFetchResult(candidates=rows, diagnostics=[])])
    svc = JobService(db_session, adapters={"mcp_jobs": stub})
    req = JobCollectRequest(
        keywords=["安全研发", "Python"],
        inline_preset=JobFilterPresetCreate(
            name="本次筛选", cities=["广州"], exclude_keywords=["外包"],
            min_salary_k=5, max_work_years=0,
        ),
    )
    for status in ("live", "cached", "stale"):
        req.force_refresh = status == "stale"
        result = svc.collect_jobs(req)
        assert result.cache_status == status
        assert result.collected_total == 9
        assert result.filtered_out_count == 6
        assert {j.title for j in result.pushed_jobs} == {
            "高级安全研发工程师", "开发实习", "工程助理"
        }
        assert any("未命中" in r for sample in result.filtered_out_samples for r in sample.reasons)
    req.match_any_keyword = False
    req.force_refresh = False
    assert svc.collect_jobs(req).passed_count == 5
    assert stub.calls == 1
    assert parse_work_year_min("0年") == 0
    assert parse_work_year_min("10年以上") == 10
