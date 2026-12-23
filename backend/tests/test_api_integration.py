"""实验 9：前后端 RESTful API 接口集成测试套件。

使用 FastAPI TestClient（底层基于 httpx2）对完整请求链路
（HTTP -> Router -> Pydantic -> Service -> SQLAlchemy ORM -> SQLite）进行集成验证。
"""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.dto import CustomRedactionRuleDTO, ResumeRenderDTO
from app.services.redaction_engine import LocalRedactionPipeline


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """为每个集成用例提供独立的临时文件 SQLite 数据库与 FastAPI TestClient。"""
    db_file = tmp_path / "integration_test.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}")
    with TestClient(app) as client:
        yield client
    app.state.engine.dispose()


def test_it01_health_openapi_and_profile_endpoints(api_client: TestClient) -> None:
    """IT-01：健康检查、Swagger 文档接口及个人基础信息读写与校验集成测试。"""
    assert api_client.get("/api/health").json() == {"status": "ok", "version": "1.2.0"}
    assert api_client.get("/docs").status_code == 200
    assert "/api/resumes/{resume_id}/items" in api_client.get("/openapi.json").json()["paths"]

    r_get = api_client.get("/api/profile")
    assert r_get.status_code == 200
    assert r_get.json()["name"] == ""

    r_put = api_client.put(
        "/api/profile",
        json={
            "name": "林清风",
            "phone": "13800138000",
            "email": "linqf@jnu.edu.cn",
            "location": "广州",
            "links": [{"label": "GitHub", "url": "https://github.com/linqf-demo"}],
            "summary": "暨南大学网络空间安全专业学生",
        },
    )
    assert r_put.status_code == 200
    assert r_put.json()["name"] == "林清风"

    # 非法手机号应由领域异常处理器映射为 HTTP 422
    r_bad = api_client.put("/api/profile", json={"phone": "12345"})
    assert r_bad.status_code == 422


def test_it02_experience_crud_filter_and_cascade_delete_flow(api_client: TestClient) -> None:
    """IT-02：经历母库全生命周期、按种类/日期筛选及删除时跨模块级联清理集成测试。"""
    e1 = api_client.post(
        "/api/experiences",
        json={
            "category": "project",
            "title": "早期工具项目",
            "start_date": "2024-03",
            "end_date": "2024-06",
            "tags": ["Python"],
        },
    )
    e2 = api_client.post(
        "/api/experiences",
        json={
            "category": "project",
            "title": "简历工作台",
            "organization": "暨南大学",
            "start_date": "2026-09",
            "is_current": True,
            "content_md": "- FastAPI 后端与本地隐私脱敏",
            "tags": ["FastAPI", "Security"],
        },
    )
    assert e1.status_code == 201 and e2.status_code == 201
    exp2_id = e2.json()["id"]

    # 筛选与排序验证
    listed = api_client.get("/api/experiences", params={"category": "project", "sort": "date_desc"})
    assert [row["start_date"] for row in listed.json()] == ["2026-09", "2024-03"]

    searched = api_client.get("/api/experiences", params={"q": "fastapi", "tag": "security"})
    assert len(searched.json()) == 1

    # 关联至简历后检查引用计数，再删除经历验证级联清理
    res = api_client.post("/api/resumes", json={"title": "秋招后端", "job_category": "后端开发"})
    resume_id = res.json()["resume_id"]
    save_r = api_client.put(
        f"/api/resumes/{resume_id}/items",
        json={"items": [{"experience_id": exp2_id, "sort_order": 0}]},
    )
    assert save_r.status_code == 200

    refs = api_client.get(f"/api/experiences/{exp2_id}/references")
    assert refs.json()["referenced_resume_count"] == 1

    del_r = api_client.delete(f"/api/experiences/{exp2_id}")
    assert del_r.status_code == 204
    detail_after = api_client.get(f"/api/resumes/{resume_id}").json()
    assert detail_after["sections"]["project"] == []


def test_it03_multi_role_resume_clone_atomic_save_and_override_reset(
    api_client: TestClient,
) -> None:
    """IT-03：多岗位简历拖拽原子保存、重复拦截 400、克隆隔离与恢复母库覆写接口集成测试。"""
    exp_id = api_client.post(
        "/api/experiences",
        json={
            "category": "project",
            "title": "母库项目标题",
            "start_date": "2026-01",
            "content_md": "- 母库原始内容",
        },
    ).json()["id"]

    r1_id = api_client.post(
        "/api/resumes", json={"title": "后端岗简历", "job_category": "后端开发"}
    ).json()["resume_id"]

    # 重复 experience_id 应触发 DuplicateItemError -> HTTP 400
    dup_resp = api_client.put(
        f"/api/resumes/{r1_id}/items",
        json={
            "items": [
                {"experience_id": exp_id, "sort_order": 0},
                {"experience_id": exp_id, "sort_order": 1},
            ]
        },
    )
    assert dup_resp.status_code == 400

    # 正常原子保存并带局部覆写
    ok_resp = api_client.put(
        f"/api/resumes/{r1_id}/items",
        json={
            "section_order": ["project", "education"],
            "items": [
                {
                    "experience_id": exp_id,
                    "sort_order": 0,
                    "override_title": "后端特化项目标题",
                    "override_content_md": "- 突出高并发与事务一致性",
                }
            ],
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["sections"]["project"][0]["is_overridden"] is True

    # 一键克隆并验证按岗位筛选
    cloned = api_client.post(
        f"/api/resumes/{r1_id}/duplicate",
        json={"title": "安全研发简历", "job_category": "安全研发"},
    )
    assert cloned.status_code == 201
    r2_id = cloned.json()["resume_id"]

    sec_list = api_client.get("/api/resumes", params={"job_category": "安全研发"}).json()
    assert len(sec_list) == 1 and sec_list[0]["id"] == r2_id

    # 恢复 r2 的单条覆写为母库内容，不影响 r1
    reset_resp = api_client.delete(f"/api/resumes/{r2_id}/items/{exp_id}/override")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["sections"]["project"][0]["display_title"] == "母库项目标题"
    assert reset_resp.json()["sections"]["project"][0]["is_overridden"] is False
    assert (
        api_client.get(f"/api/resumes/{r1_id}").json()["sections"]["project"][0]["display_title"]
        == "后端特化项目标题"
    )

    # 删除简历不影响母库
    assert api_client.delete(f"/api/resumes/{r1_id}").status_code == 204
    assert api_client.get(f"/api/resumes/{r1_id}").status_code == 404
    assert len(api_client.get("/api/experiences").json()) == 1


def test_it04_resume_theme_config_persistence_and_blank_title_guard(
    api_client: TestClient,
) -> None:
    """IT-04（关联 Issue #1）：更新 theme_config 后读取简历必须返回配置，且拒绝纯空白标题。"""
    resume_id = api_client.post(
        "/api/resumes", json={"title": "初始简历", "job_category": "通用"}
    ).json()["resume_id"]

    theme = {"primaryColor": "#0f766e", "fontSizeScale": "compact", "pageMarginMm": 12}
    put_resp = api_client.put(
        f"/api/resumes/{resume_id}",
        json={"template_id": "modern", "theme_config": theme},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["theme_config"] == theme

    get_resp = api_client.get(f"/api/resumes/{resume_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["theme_config"] == theme

    # 空白标题更新必须返回 HTTP 422，不得静默 200 吞掉
    bad_title_resp = api_client.put(f"/api/resumes/{resume_id}", json={"title": "   "})
    assert bad_title_resp.status_code == 422


def test_it05_redaction_rules_idempotent_pack_import_and_blank_guard(
    api_client: TestClient,
) -> None:
    """IT-05（关联 Issue #2）：社区规则包重复导入必须幂等去重，且禁止写入纯空白脱敏词条。"""
    # 纯空白 pattern 不得被接受（否则会误替换文本中的所有空格）
    bad_rule = api_client.post(
        "/api/redaction-rules",
        json={"name": "错误规则", "pattern": "   ", "replacement": "[X]", "match_type": "exact"},
    )
    assert bad_rule.status_code == 422

    pack_payload = {
        "rules": [
            {
                "name": "高校脱敏",
                "pattern": "暨南大学",
                "replacement": "[某双一流高校]",
                "match_type": "exact",
                "enabled": True,
            },
            {
                "name": "内部代号",
                "pattern": r"Orion-\d{4}",
                "replacement": "[项目代号]",
                "match_type": "regex",
                "enabled": True,
            },
        ]
    }
    first_import = api_client.post("/api/redaction-rules/import", json=pack_payload)
    assert first_import.status_code == 201
    assert first_import.json()["imported_count"] == 2
    assert first_import.json()["skipped_count"] == 0

    # 重复导入同一社区规则包：应幂等跳过重复规则，不产生重复脏数据
    second_import = api_client.post("/api/redaction-rules/import", json=pack_payload)
    assert second_import.status_code == 201
    assert second_import.json()["imported_count"] == 0
    assert second_import.json()["skipped_count"] == 2
    assert len(api_client.get("/api/redaction-rules").json()) == 2


def test_it06_end_to_end_api_to_local_redaction_pipeline(api_client: TestClient) -> None:
    """IT-06：完整跨模块端到端集成——通过 API 沉淀数据后交由本地脱敏引擎验证零 PII 残留。"""
    api_client.put(
        "/api/profile",
        json={
            "name": "张明",
            "phone": "13900001234",
            "email": "zm@jnu.edu.cn",
            "location": "广州",
            "links": [{"label": "GitHub", "url": "https://github.com/zm-sec"}],
        },
    )
    exp_id = api_client.post(
        "/api/experiences",
        json={
            "category": "project",
            "title": "网安态势感知平台",
            "organization": "暨南大学",
            "start_date": "2026-03",
            "is_current": True,
            "content_md": "- 负责 Orion-2026 核心模块，演示地址 https://demo.example.org，欢迎访问。",
        },
    ).json()["id"]
    resume_id = api_client.post(
        "/api/resumes", json={"title": "网安秋招", "job_category": "安全研发"}
    ).json()["resume_id"]
    api_client.put(
        f"/api/resumes/{resume_id}/items",
        json={"items": [{"experience_id": exp_id, "sort_order": 0}]},
    )
    api_client.post(
        "/api/redaction-rules/import",
        json={
            "rules": [
                {
                    "name": "院校",
                    "pattern": "暨南大学",
                    "replacement": "[某高校]",
                    "match_type": "exact",
                },
                {
                    "name": "代号",
                    "pattern": r"Orion-\d{4}",
                    "replacement": "[内部项目]",
                    "match_type": "regex",
                },
            ]
        },
    )

    resume_dto = ResumeRenderDTO(**api_client.get(f"/api/resumes/{resume_id}").json())
    rules_raw = api_client.get("/api/redaction-rules", params={"enabled_only": True}).json()
    custom_rules = [CustomRedactionRuleDTO(**r) for r in rules_raw]

    pipeline = LocalRedactionPipeline.build_default(
        profile=resume_dto.profile, custom_rules=custom_rules
    )
    result = pipeline.execute(resume_dto, prompt_preset_id="concise_one_page")

    assert result.has_unredacted_pii() is False
    assert "张明" not in result.redacted_markdown
    assert "暨南大学" not in result.redacted_markdown
    assert "Orion-2026" not in result.redacted_markdown
    assert "[个人链接]，欢迎访问。" in result.redacted_markdown
    assert "一页" in result.export_payload


def test_it07_seed_demo_idempotency_and_backup_export(api_client: TestClient) -> None:
    """IT-07：验证一键装载演示数据幂等性与整库 JSON 备份导出接口（FR-20）。"""
    first = api_client.post("/api/seed-demo")
    assert first.status_code == 201
    assert first.json() == {"experiences": 6, "resumes": 2}

    second = api_client.post("/api/seed-demo")
    assert second.status_code == 201
    assert second.json() == {"experiences": 6, "resumes": 2}

    backup = api_client.get("/api/backup/export")
    assert backup.status_code == 200
    payload = backup.json()
    assert payload["schema_version"] == "1.2"
    assert len(payload["experiences"]) == 6
    assert len(payload["resumes"]) == 2
    assert len(payload["redaction_rules"]) == 2
    assert len(payload["job_filter_presets"]) == 1


def test_it08_avatar_upload_and_backup_import_restore_roundtrip(api_client: TestClient) -> None:
    """IT-08：验证证件照安全校验与持久化，以及整库 JSON 备份导出/恢复导入事务闭环（FR-20）。"""
    api_client.post("/api/seed-demo")

    # 非法脚本协议头像应被拒绝
    bad_avatar = api_client.put(
        "/api/profile",
        json={"name": "林清风", "avatar_data_url": "javascript:alert(1)"},
    )
    assert bad_avatar.status_code == 422

    # 合法 Base64 PNG Data URL 应持久化并在简历接口返回
    tiny_png = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
    )
    ok_avatar = api_client.put(
        "/api/profile",
        json={"name": "林清风", "phone": "13800138000", "avatar_data_url": tiny_png},
    )
    assert ok_avatar.status_code == 200
    assert ok_avatar.json()["avatar_data_url"] == tiny_png

    # 导出整库快照
    exported = api_client.get("/api/backup/export").json()

    # 拒绝不支持版本的备份包且不破坏原数据
    bad_backup = api_client.post(
        "/api/backup/import", json={**exported, "schema_version": "9.9"}
    )
    assert bad_backup.status_code == 422
    assert len(api_client.get("/api/experiences").json()) == 6

    # 删除全部经历后再通过备份包完整恢复
    for exp in api_client.get("/api/experiences").json():
        api_client.delete(f"/api/experiences/{exp['id']}")
    assert len(api_client.get("/api/experiences").json()) == 0

    restored = api_client.post("/api/backup/import", json=exported)
    assert restored.status_code == 200
    assert restored.json() == {
        "experiences": 6,
        "resumes": 2,
        "redaction_rules": 2,
        "job_filter_presets": 1,
        "job_postings": 0,
        "gap_analyses": 0,
    }
    assert api_client.get("/api/profile").json()["avatar_data_url"] == tiny_png
    restored_resumes = api_client.get("/api/resumes").json()
    assert len(restored_resumes) == 2
    assert any(r["item_count"] == 6 for r in restored_resumes)


def test_incomplete_backup_is_rejected_before_replacing_data(api_client: TestClient) -> None:
    api_client.post("/api/seed-demo")
    before = api_client.get("/api/backup/export").json()
    for key in ("experiences", "resumes", "redaction_rules"):
        incomplete = {k: v for k, v in before.items() if k != key}
        assert api_client.post("/api/backup/import", json=incomplete).status_code == 422
    missing_items = api_client.get("/api/backup/export").json()
    del missing_items["resumes"][0]["items"]
    assert api_client.post("/api/backup/import", json=missing_items).status_code == 422
    broken = api_client.get("/api/backup/export").json()
    broken["resumes"][0]["items"][0]["experience_id"] = 9999
    assert api_client.post("/api/backup/import", json=broken).status_code == 422
    duplicate_exp = {**before, "experiences": [*before["experiences"], before["experiences"][0]]}
    assert api_client.post("/api/backup/import", json=duplicate_exp).status_code == 422
    duplicate_link = api_client.get("/api/backup/export").json()
    items = duplicate_link["resumes"][0]["items"]
    items.append(items[0])
    assert api_client.post("/api/backup/import", json=duplicate_link).status_code == 422
    assert api_client.get("/api/backup/export").json() == before

    empty = {
        **before,
        "experiences": [],
        "resumes": [],
        "redaction_rules": [],
        "job_filter_presets": [],
        "job_postings": [],
        "gap_analyses": [],
    }
    assert api_client.post("/api/backup/import", json=empty).status_code == 200
    assert api_client.get("/api/backup/export").json() == empty


@pytest.mark.parametrize("legacy_sections", [False, True], ids=["items", "v1-sections"])
def test_backup_preserves_field_level_inheritance(
    api_client: TestClient, legacy_sections: bool
) -> None:
    pool = []
    for title in ("项目甲", "项目乙"):
        exp = {
            "category": "project", "title": title, "start_date": "2026-09", "content_md": "原正文",
        }
        pool.append(api_client.post("/api/experiences", json=exp).json())
    resume = api_client.post("/api/resumes", json={"title": "岗位版本"}).json()
    items = [
        {"experience_id": pool[0]["id"], "sort_order": 0, "override_title": "岗位标题"},
        {"experience_id": pool[1]["id"], "sort_order": 1, "override_content_md": "岗位正文"},
    ]
    detail = api_client.put(f"/api/resumes/{resume['resume_id']}/items", json={"items": items})
    assert detail.status_code == 200
    snap = api_client.get("/api/backup/export").json()
    assert snap["resumes"][0]["items"] == [
        {**items[0], "override_content_md": None}, {**items[1], "override_title": None},
    ]
    if legacy_sections:
        legacy = detail.json()
        for item in legacy["sections"]["project"]:
            del item["override_title"], item["override_content_md"]
        snap["resumes"] = [legacy]

    assert api_client.post("/api/backup/import", json=snap).status_code == 200
    for exp in api_client.get("/api/experiences").json():
        change = {**exp, "title": exp["title"] + "新版", "content_md": "母库新正文"}
        assert api_client.put(f"/api/experiences/{exp['id']}", json=change).status_code == 200
    restored_id = api_client.get("/api/resumes").json()[0]["id"]
    cloned_id = api_client.post(f"/api/resumes/{restored_id}/duplicate").json()["resume_id"]
    for version_id in (restored_id, cloned_id):
        sections = api_client.get(f"/api/resumes/{version_id}").json()["sections"]
        displayed = [(i["display_title"], i["display_content_md"]) for i in sections["project"]]
        assert displayed == [("岗位标题", "母库新正文"), ("项目乙新版", "岗位正文")]


def test_backup_keeps_items_outside_a_partial_section_order(api_client: TestClient) -> None:
    api_client.post("/api/seed-demo")
    snapshot = api_client.get("/api/backup/export").json()
    source = snapshot["resumes"][0]
    source["section_order"] = ["education"]
    assert api_client.post("/api/backup/import", json=snapshot).status_code == 200

    exported = api_client.get("/api/backup/export").json()
    restored = next(r for r in exported["resumes"] if r["resume_title"] == source["resume_title"])
    assert restored["section_order"][0] == "education"
    assert len(restored["items"]) == len(source["items"]) > 1


def test_it09_cors_whitelist_security_and_boundary_guards(api_client: TestClient) -> None:
    """IT-09：安全与边界值集成测试（CORS 本地白名单、SQL 注入参数化防护、长度与日期上界）。"""
    # 1. CORS 白名单仅放行本地开发源，拒绝任意外部源
    ok_cors = api_client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert ok_cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    evil_cors = api_client.get("/api/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in evil_cors.headers

    # 2. 边界值：标题超长（101 字符 > max=100）与非法月份（2026-13）返回 HTTP 422
    assert (
        api_client.post(
            "/api/experiences",
            json={"category": "project", "title": "A" * 101, "start_date": "2026-01"},
        ).status_code
        == 422
    )
    assert (
        api_client.post(
            "/api/experiences",
            json={"category": "project", "title": "合法标题", "start_date": "2026-13"},
        ).status_code
        == 422
    )

    # 3. 边界值：空规则包（0 条 < min=1）返回 HTTP 422
    assert api_client.post("/api/redaction-rules/import", json={"rules": []}).status_code == 422

    # 4. SQL 注入字符串在 ORM 参数化查询下作为普通字面量安全处理
    api_client.post("/api/seed-demo")
    sqli = api_client.get("/api/experiences", params={"q": "' OR 1=1 --; DROP TABLE experiences;"})
    assert sqli.status_code == 200
    assert sqli.json() == []
    assert len(api_client.get("/api/experiences").json()) == 6


def test_it10_job_radar_filter_double_gate_gap_analysis_and_readiness(
    api_client: TestClient,
) -> None:
    """IT-10（v1.2.0 全链路）：适配器 -> 离线筛选 -> 趋势 -> 双门禁脱敏诊断 -> 画像与备份。"""
    api_client.post("/api/seed-demo")

    # 1. 探测适配器与预设
    adapters = api_client.get("/api/jobs/adapters")
    assert adapters.status_code == 200
    adapter_ids = {a["id"] for a in adapters.json()}
    assert {"mcp_jobs", "offline_demo", "manual_ingest"}.issubset(adapter_ids)

    presets = api_client.get("/api/job-presets").json()
    assert len(presets) == 1
    preset_id = presets[0]["id"]

    # 2. 按默认预设采集离线演示源（应过滤掉外包与 5 年以上噪声岗）
    collect = api_client.post(
        "/api/jobs/collect",
        json={"adapter": "offline_demo", "preset_id": preset_id},
    )
    assert collect.status_code == 200
    c_data = collect.json()
    assert c_data["passed_count"] >= 4
    assert c_data["filtered_out_count"] >= 3
    target_job_id = c_data["pushed_jobs"][0]["id"]

    # 3. 方向趋势看板
    trends = api_client.get("/api/jobs/trends")
    assert trends.status_code == 200
    assert trends.json()["total_jobs"] >= 4
    assert trends.json()["invalidation_conditions"]

    # 4. 后端第二道 PII 门禁拦截：传入未脱敏明文简历必须返回 422
    resumes = api_client.get("/api/resumes").json()
    backend_resume = next(r for r in resumes if r["job_category"] == "后端开发")
    blocked = api_client.post(
        f"/api/jobs/{target_job_id}/gap-analysis",
        json={
            "resume_id": backend_resume["id"],
            "redacted_resume_markdown": "# 林清风\n13800138000\nlinqf@jnu.edu.cn\nPython FastAPI",
            "use_llm": False,
        },
    )
    assert blocked.status_code == 422

    # 5. 先经本地脱敏管道再发起差距诊断 -> 201 且检测出母库漏选/真缺口
    resume_dto = ResumeRenderDTO(**api_client.get(f"/api/resumes/{backend_resume['id']}").json())
    rules = [CustomRedactionRuleDTO(**r) for r in api_client.get("/api/redaction-rules").json()]
    redacted = LocalRedactionPipeline.build_default(resume_dto.profile, rules).execute(resume_dto)
    assert redacted.has_unredacted_pii() is False

    gap = api_client.post(
        f"/api/jobs/{target_job_id}/gap-analysis",
        json={
            "resume_id": backend_resume["id"],
            "redacted_resume_markdown": redacted.redacted_markdown,
            "use_llm": False,
        },
    )
    assert gap.status_code == 201
    gap_data = gap.json()
    assert gap_data["mode"] == "local_rules"
    assert "林清风" not in gap_data["redacted_prompt_fallback"]

    # 6. 客观画像评估（4 项可核对指标 + 局限性说明）
    readiness = api_client.get(
        "/api/profile/readiness", params={"resume_id": backend_resume["id"]}
    )
    assert readiness.status_code == 200
    assert len(readiness.json()["metrics"]) == 4
    assert len(readiness.json()["limitations"]) >= 3

    # 7. v1.2 整库备份导出与原子恢复往返验证（含岗位、预设与差距报告）
    snap = api_client.get("/api/backup/export").json()
    assert len(snap["job_postings"]) >= 4
    assert len(snap["gap_analyses"]) == 1
    restore = api_client.post("/api/backup/import", json=snap)
    assert restore.status_code == 200
    assert restore.json()["job_postings"] == len(snap["job_postings"])
    assert restore.json()["gap_analyses"] == 1

    # 8. 补充覆盖筛选预设 CRUD、手动粘贴导入、岗位状态更新与历史诊断查询路由
    created_preset = api_client.post(
        "/api/job-presets",
        json={"name": "临时测试预设", "keywords": ["Python"], "exclude_keywords": ["销售"]},
    )
    assert created_preset.status_code == 201
    new_pid = created_preset.json()["id"]
    assert (
        api_client.put(
            f"/api/job-presets/{new_pid}",
            json={"name": "临时测试预设", "keywords": ["Python", "FastAPI"]},
        ).status_code
        == 200
    )
    assert api_client.delete(f"/api/job-presets/{new_pid}").status_code == 204

    ing = api_client.post(
        "/api/jobs/ingest",
        json={
            "raw_text": "岗位：Python后端校招\n公司：星云\n城市：广州\n熟悉 Python 与 FastAPI。",
            "apply_filter": False,
        },
    )
    assert ing.status_code == 200
    ing_id = ing.json()["pushed_jobs"][0]["id"]
    assert api_client.get("/api/jobs", params={"q": "星云"}).json()[0]["id"] == ing_id
    patch_resp = api_client.patch(
        f"/api/jobs/{ing_id}", json={"status": "shortlisted", "notes": "跟进"}
    )
    assert patch_resp.status_code == 200
    assert api_client.get(f"/api/jobs/{ing_id}/gap-analyses").status_code == 200
    assert api_client.delete(f"/api/jobs/{ing_id}").status_code == 204
