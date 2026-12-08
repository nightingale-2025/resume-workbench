"""SRS 4.2 自动化性能与峰值基准测试脚本（对标第 11 讲性能测试）。

实测指标：
1. 常规 CRUD 查询与写入 API 的 P50 / P95 / Max 响应时间（目标 P95 <= 200ms）；
2. 20 线程并发访问 `/api/health` 与 `/api/experiences` 的吞吐量与 P95；
3. SRS 4.2 峰值工况（200 条母库经历 + 20 份简历版本 + 100 条脱敏规则）下的整库导出与原子恢复耗时；
4. Python 进程峰值堆内存增量（tracemalloc）。
"""

from __future__ import annotations

import statistics
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def run_benchmark() -> None:
    tracemalloc.start()
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "perf_bench.db"
        app = create_app(database_url=f"sqlite:///{db_file.as_posix()}")

        with TestClient(app) as client:
            # 1. 构建峰值数据集：200 条经历 + 20 份简历 + 100 条脱敏规则
            t_seed_start = time.perf_counter()
            exp_ids: list[int] = []
            categories = ["education", "internship", "project", "research", "award", "skill"]
            create_latencies_ms: list[float] = []
            for i in range(200):
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/experiences",
                    json={
                        "category": categories[i % len(categories)],
                        "title": f"性能基准经历-{i:03d}",
                        "organization": "暨南大学网络空间安全学院",
                        "role": "核心开发",
                        "start_date": f"202{(i % 6)}-{(i % 12) + 1:02d}",
                        "is_current": True,
                        "content_md": (
                            f"- 第 {i} 条经历描述，包含测试邮箱 perf{i}@jnu.edu.cn 与量化指标。"
                        ),
                        "tags": ["Python", "FastAPI", f"Tag{i % 10}"],
                    },
                )
                assert resp.status_code == 201
                create_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                exp_ids.append(resp.json()["id"])

            for r in range(20):
                res = client.post(
                    "/api/resumes",
                    json={
                        "title": f"压测简历-{r:02d}",
                        "job_category": "安全研发" if r % 2 == 0 else "后端开发",
                        "template_id": "capsule",
                    },
                )
                assert res.status_code == 201
                rid = res.json()["resume_id"]
                items = [
                    {"experience_id": exp_ids[(r * 5 + j) % 200], "sort_order": j}
                    for j in range(6)
                ]
                save_resp = client.put(f"/api/resumes/{rid}/items", json={"items": items})
                assert save_resp.status_code == 200

            rules_payload = [
                {
                    "name": f"压测规则-{k:03d}",
                    "pattern": f"SecretToken{k:03d}",
                    "replacement": f"[密文{k:03d}]",
                    "match_type": "exact",
                    "enabled": True,
                }
                for k in range(100)
            ]
            imp_rules = client.post("/api/redaction-rules/import", json={"rules": rules_payload})
            assert imp_rules.status_code == 201
            seed_elapsed_ms = (time.perf_counter() - t_seed_start) * 1000.0

            # 2. 常规读接口 P50 / P95（40 次）
            read_latencies_ms: list[float] = []
            for _ in range(40):
                t0 = time.perf_counter()
                r = client.get("/api/experiences?sort=date_desc&q=FastAPI")
                assert r.status_code == 200
                read_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

            # 3. 20 线程并发查询吞吐与延迟
            def _worker(_: int) -> float:
                with TestClient(app) as c:
                    t0 = time.perf_counter()
                    resp = c.get("/api/resumes")
                    assert resp.status_code == 200
                    return (time.perf_counter() - t0) * 1000.0

            t_conc_start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=20) as pool:
                conc_latencies = list(pool.map(_worker, range(40)))
            conc_total_s = time.perf_counter() - t_conc_start
            conc_qps = 40.0 / conc_total_s

            # 4. 峰值整库导出与原子恢复耗时
            t0 = time.perf_counter()
            exported = client.get("/api/backup/export").json()
            export_ms = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            restored = client.post("/api/backup/import", json=exported)
            assert restored.status_code == 200
            import_ms = (time.perf_counter() - t0) * 1000.0

        app.state.engine.dispose()

    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print("=== Resume Workbench SRS 4.2 Performance Benchmark ===")
    print(f"Peak dataset build (200 exp / 20 resumes / 100 rules): {seed_elapsed_ms:.1f} ms")
    print(
        f"POST /api/experiences (n=200): P50={statistics.median(create_latencies_ms):.2f} ms, "
        f"P95={_percentile(create_latencies_ms, 95):.2f} ms, Max={max(create_latencies_ms):.2f} ms"
    )
    print(
        f"GET /api/experiences?q=FastAPI (n=40): "
        f"P50={statistics.median(read_latencies_ms):.2f} ms, "
        f"P95={_percentile(read_latencies_ms, 95):.2f} ms, Max={max(read_latencies_ms):.2f} ms"
    )
    print(
        f"20-thread concurrent GET /api/resumes (40 reqs): "
        f"P95={_percentile(conc_latencies, 95):.2f} ms, Throughput={conc_qps:.1f} req/s"
    )
    print(f"Peak GET /api/backup/export: {export_ms:.2f} ms")
    print(f"Peak POST /api/backup/import (atomic tx): {import_ms:.2f} ms")
    print(f"Python tracemalloc: current={current_mem / 1e6:.2f} MB, peak={peak_mem / 1e6:.2f} MB")


if __name__ == "__main__":
    run_benchmark()
