"""M7 多源岗位采集适配器层（策略 + 适配器模式）。

内置两类可插拔适配器：
1. McpJobsAdapter：通过标准交互式 MCP stdio (JSON-RPC 2.0) 调用本机 mergedao/mcp-jobs，
   支持 mcp_search_job / mcp_profile_status / mcp_platform_login / mcp_job_detail；
   遇登录墙或验证码时遵循 Human-in-the-Loop，拉起官方页面由用户本人完成认证，绝不绕过风控；
2. OfflineDemoAdapter：自动化测试专用离线数据源（前端默认不展示任何演示数据按钮）。
"""

import json
import os
import queue
import shutil
import socket
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.schemas.job_dto import (
    AdapterStatusOut,
    JobCollectRequest,
    McpPlatformLoginOut,
    McpPlatformName,
    McpPlatformSessionOut,
    McpRuntimeStatusOut,
    PlatformDiagnosticOut,
    RawJobCandidate,
)

PLATFORM_LABELS: dict[str, str] = {
    "zhipin": "BOSS直聘",
    "boss": "BOSS直聘",
    "liepin": "猎聘",
    "zhaopin": "智联招聘",
    "51job": "前程无忧",
}

# BOSS 直聘 / 常见招聘平台数字城市编码映射表（防止 city 字段落入数字码如 101280100）
NUMERIC_CITY_CODE_MAP: dict[str, str] = {
    "101010100": "北京",
    "101020100": "上海",
    "101030100": "天津",
    "101040100": "重庆",
    "101050100": "哈尔滨",
    "101070100": "沈阳",
    "101070200": "大连",
    "101110100": "西安",
    "101120100": "济南",
    "101120200": "青岛",
    "101180100": "郑州",
    "101190100": "苏州",
    "101190200": "无锡",
    "101190400": "南京",
    "101200100": "武汉",
    "101210100": "杭州",
    "101210400": "宁波",
    "101220100": "合肥",
    "101230100": "福州",
    "101230200": "厦门",
    "101250100": "长沙",
    "101270100": "成都",
    "101280100": "广州",
    "101280600": "深圳",
    "101280700": "珠海",
    "101280800": "佛山",
    "101281600": "东莞",
    "101290100": "昆明",
}

VALID_DIAG_STATUSES = {
    "ok",
    "cached",
    "stale",
    "rate_limited",
    "login_required",
    "unavailable",
    "error",
}


@dataclass
class AdapterFetchResult:
    """单次数据源拉取的标准内部结果契约。"""

    candidates: list[RawJobCandidate] = field(default_factory=list)
    partial: bool = False
    coverage: str = "public_page"
    diagnostics: list[PlatformDiagnosticOut] = field(default_factory=list)
    failed: bool = False


class JobSourceAdapter(ABC):
    """岗位数据源策略抽象基类。"""

    adapter_id: str
    display_name: str
    description: str

    @abstractmethod
    def check_status(self, cooldowns: dict[str, int]) -> AdapterStatusOut:
        """返回该适配器的可用性、发现工具列表与平台冷却状态。"""

    @abstractmethod
    def fetch(self, req: JobCollectRequest) -> AdapterFetchResult:
        """按检索参数执行一次实时拉取并返回归一化前候选岗位。"""


class OfflineDemoAdapter(JobSourceAdapter):
    """自动化测试与离线回归基准源（前端商用界面默认空白，不暴露演示按钮）。"""

    adapter_id = "offline_demo"
    display_name = "离线基准测试源"
    description = "内置跨日期、多职类离线样本，专供无外网自动化单测与回归验证。"

    def check_status(self, cooldowns: dict[str, int]) -> AdapterStatusOut:
        return AdapterStatusOut(
            id=self.adapter_id,
            name=self.display_name,
            available=True,
            description=self.description,
            discovered_tools=["offline_demo_search"],
            cooldowns={},
        )

    def fetch(self, req: JobCollectRequest) -> AdapterFetchResult:
        all_samples = self._build_demo_samples()
        kws = [k.lower() for k in resolve_query_keywords(req, fallback_empty=True)]
        city_q = req.city.strip()

        matched: list[RawJobCandidate] = []
        for item in all_samples:
            haystack = (
                f"{item.title} {item.company} {item.job_category} "
                f"{item.jd_text} {' '.join(item.skills)}"
            ).lower()
            if kws and not any(kw in haystack for kw in kws):
                continue
            if city_q and city_q not in item.city:
                continue
            matched.append(item)

        candidates = matched if matched or not kws else all_samples
        return AdapterFetchResult(
            candidates=candidates,
            partial=False,
            coverage="offline_demo",
            diagnostics=[
                PlatformDiagnosticOut(
                    platform="offline_demo",
                    status="ok",
                    message=f"已载入 {len(candidates)} 条离线基准样本",
                )
            ],
            failed=False,
        )

    @staticmethod
    def _build_demo_samples() -> list[RawJobCandidate]:
        return [
            RawJobCandidate(
                source_platform="boss",
                external_id="demo-boss-001",
                title="安全研发工程师（校招/实习）",
                company="云盾安全实验室",
                city="广州",
                salary_text="18-26K·15薪",
                work_year="在校/应届",
                education="本科",
                job_type="校招",
                job_category="安全研发",
                source_url="https://www.zhipin.com/job_detail/demo-boss-001.html",
                fetched_at="2026-12-20",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 负责企业级 API 网关数据安全与敏感信息隐私脱敏组件开发与性能优化。\n"
                    "2. 基于 Python (FastAPI) 与 SQLAlchemy 设计安全审计日志采集与分析服务。\n"
                    "3. 参与 Docker / Kubernetes 云原生安全部署及自动化回归测试（Pytest）。\n"
                    "任职要求：\n"
                    "1. 计算机或网络空间安全相关专业本科及以上，2026/2027届优先。\n"
                    "2. 熟悉 Python、FastAPI、Linux、Git、RESTful API 与常见 Web安全"
                    "（OWASP / SQL注入 / XSS）。\n"
                    "3. 熟悉 Docker、Redis 及 CI/CD 流水线者优先。"
                ),
            ),
            RawJobCandidate(
                source_platform="liepin",
                external_id="demo-liepin-002",
                title="后端开发工程师（Python/FastAPI）",
                company="星海智联科技",
                city="深圳",
                salary_text="16-24K·14薪",
                work_year="应届生",
                education="本科",
                job_type="校招",
                job_category="后端开发",
                source_url="https://www.liepin.com/job/demo-liepin-002.shtml",
                fetched_at="2026-12-19",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 参与微服务平台后端接口开发与数据库建模优化（PostgreSQL / Redis）。\n"
                    "2. 负责自动化测试体系建设与高并发接口性能调优。\n"
                    "任职要求：\n"
                    "1. 熟练掌握 Python、FastAPI 或 Django，熟悉 SQL、Git 与 Linux。\n"
                    "2. 了解消息队列 Kafka、Redis 缓存击穿与分布式锁方案。"
                ),
            ),
            RawJobCandidate(
                source_platform="zhaopin",
                external_id="demo-zhaopin-003",
                title="AI Agent 应用开发实习生",
                company="数智工坊",
                city="广州",
                salary_text="250-350元/天",
                work_year="在校生",
                education="本科",
                job_type="实习",
                job_category="AI 应用开发",
                source_url="https://jobs.zhaopin.com/demo-zhaopin-003.htm",
                fetched_at="2026-12-18",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 基于大模型 LLM、MCP 协议与 Prompt 工程开发垂直场景 AI Agent 工作台。\n"
                    "2. 使用 Vue 3 + TypeScript + FastAPI 构建可交互前端与后端工具编排接口。\n"
                    "任职要求：\n"
                    "1. 熟悉 Python、TypeScript、Vue 3、RESTful API，对 Agent / MCP / RAG 有实践。"
                ),
            ),
            RawJobCandidate(
                source_platform="boss",
                external_id="demo-boss-004",
                title="数据安全与隐私计算研发实习生",
                company="南粤数安研究院",
                city="广州",
                salary_text="300-400元/天",
                work_year="实习",
                education="本科",
                job_type="实习",
                job_category="安全研发",
                source_url="https://www.zhipin.com/job_detail/demo-boss-004.html",
                fetched_at="2026-12-16",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 研发企业数据分类分级、敏感字段正则识别与动态隐私脱敏引擎。\n"
                    "任职要求：\n"
                    "1. 网络空间安全相关专业，掌握 Python、数据安全、隐私脱敏与 Linux。"
                ),
            ),
            RawJobCandidate(
                source_platform="51job",
                external_id="demo-51job-005",
                title="全栈安全平台研发工程师（校招）",
                company="极光网安",
                city="深圳",
                salary_text="17-25K",
                work_year="0-1年",
                education="本科",
                job_type="校招",
                job_category="安全研发",
                source_url="https://jobs.51job.com/demo-51job-005.html",
                fetched_at="2026-12-15",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 负责安全运营平台的前后端功能开发（Vue 3 + TypeScript + FastAPI）。\n"
                    "任职要求：\n"
                    "1. 熟悉 Vue 3、TypeScript、Python、SQLite/MySQL 与 Web安全防护。"
                ),
            ),
            RawJobCandidate(
                source_platform="liepin",
                external_id="demo-liepin-006",
                title="网络安全工程师（渗透测试/代码审计）",
                company="护网盾科技",
                city="杭州",
                salary_text="15-22K",
                work_year="应届生",
                education="本科",
                job_type="校招",
                job_category="网络安全",
                source_url="https://www.liepin.com/job/demo-liepin-006.shtml",
                fetched_at="2026-12-14",
                coverage="offline_demo",
                jd_text=(
                    "岗位职责：\n"
                    "1. 承担 Web 应用渗透测试、代码审计与应急响应支持。\n"
                    "任职要求：\n"
                    "1. 熟悉 OWASP Top 10、SQL注入、XSS，熟悉 Python、Linux 与计算机网络。"
                ),
            ),
            RawJobCandidate(
                source_platform="boss",
                external_id="demo-boss-007",
                title="云原生安全开发工程师（Go/K8s）",
                company="澄云安全",
                city="上海",
                salary_text="20-30K",
                work_year="1-3年",
                education="本科",
                job_type="社招",
                job_category="安全研发",
                source_url="https://www.zhipin.com/job_detail/demo-boss-007.html",
                fetched_at="2026-12-12",
                coverage="offline_demo",
                jd_text="熟练掌握 Go、Docker、Kubernetes、Linux 与 Python CI/CD。",
            ),
            RawJobCandidate(
                source_platform="51job",
                external_id="demo-51job-008",
                title="【外包】驻场安全运维工程师",
                company="某人力外包服务公司",
                city="广州",
                salary_text="7-9K",
                work_year="1-3年",
                education="大专",
                job_type="社招",
                job_category="网络安全",
                source_url="https://jobs.51job.com/demo-51job-008.html",
                fetched_at="2026-12-11",
                coverage="offline_demo",
                jd_text="负责甲方现场驻场值守与外包运维巡检，需接受三班倒排班。",
            ),
            RawJobCandidate(
                source_platform="zhaopin",
                external_id="demo-zhaopin-009",
                title="资深安全架构师（5年以上）",
                company="巨擘金融科技",
                city="北京",
                salary_text="40-60K",
                work_year="5-10年",
                education="硕士",
                job_type="社招",
                job_category="安全研发",
                source_url="https://jobs.zhaopin.com/demo-zhaopin-009.htm",
                fetched_at="2026-12-10",
                coverage="offline_demo",
                jd_text="负责集团级零信任安全架构规划，需 5 年以上大型金融安全架构经验。",
            ),
            RawJobCandidate(
                source_platform="boss",
                external_id="demo-boss-010",
                title="后端研发实习生（Python/数据治理）",
                company="粤港澳数据创新中心",
                city="广州",
                salary_text="240-320元/天",
                work_year="在校生",
                education="本科",
                job_type="实习",
                job_category="后端开发",
                source_url="https://www.zhipin.com/job_detail/demo-boss-010.html",
                fetched_at="2026-12-21",
                coverage="offline_demo",
                jd_text="负责 FastAPI 后端服务、SQL、Git 与 Docker 开发，熟悉 Python 与数据安全。",
            ),
        ]


McpRpcRunner = Callable[[list[str], list[dict[str, Any]], int], list[dict[str, Any]]]

# 跟踪后台正在进行的本机官方浏览器登录任务，避免重复拉起
_ACTIVE_LOGINS: dict[str, dict[str, Any]] = {}
_LOGIN_LOCK = threading.Lock()


def _detect_chrome_binary() -> str | None:
    """优先探测本机 Google Chrome 可执行文件，避免 mcp-jobs 回退拉起 Edge。"""
    for env_key in ("MCP_JOBS_CHROME_PATH", "BOSS_CHROME_PATH"):
        explicit = os.environ.get(env_key, "").strip()
        if explicit and os.path.exists(explicit):
            return explicit

    candidates = [
        os.path.join(
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            "Google",
            "Chrome",
            "Application",
            "chrome.exe",
        ),
        os.path.join(
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            "Google",
            "Chrome",
            "Application",
            "chrome.exe",
        ),
        os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Google",
            "Chrome",
            "Application",
            "chrome.exe",
        ),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def _build_mcp_subprocess_env() -> dict[str, str]:
    """为 mcp-jobs 子进程注入环境：优先锁定本机 Google Chrome 并开启当前浏览器 CDP 探测。"""
    env = os.environ.copy()
    chrome = _detect_chrome_binary()
    if chrome and not env.get("MCP_JOBS_CHROME_PATH"):
        env["MCP_JOBS_CHROME_PATH"] = chrome
    env.setdefault("MCP_JOBS_PROBE_USER_CDP", "1")
    return env


def _is_managed_cdp_alive() -> bool:
    """检查 mcp-jobs 托管浏览器 CDP 端口（默认 9223）是否存活。"""
    raw_port = os.environ.get("MCP_JOBS_CDP_PORT", "9223").strip()
    try:
        port = int(raw_port)
    except ValueError:
        return False
    if port <= 0:
        return False
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.6):
            return True
    except OSError:
        return False


def _mcp_profile_dir() -> str:
    """与 mergedao/mcp-jobs 保持一致的托管 Chrome Profile 持久化目录。"""
    explicit = os.environ.get("MCP_JOBS_PROFILE_DIR", "").strip()
    if explicit:
        return explicit
    return os.path.join(os.path.expanduser("~"), ".mcp-jobs", "profile")


def _ensure_chrome_session_persistence(profile_dir: str) -> None:
    """合并 Chrome Preferences 以保留登录态 Cookie（仅在 Chrome 未运行时执行）。"""
    try:
        default_dir = os.path.join(profile_dir, "Default")
        os.makedirs(default_dir, exist_ok=True)
        pref_file = os.path.join(default_dir, "Preferences")
        prefs: dict[str, Any] = {}
        if os.path.exists(pref_file):
            with open(pref_file, encoding="utf-8") as fh:
                parsed = json.load(fh)
            if isinstance(parsed, dict):
                prefs = parsed
        session_cfg = prefs.get("session")
        profile_cfg = prefs.get("profile")
        if (
            isinstance(session_cfg, dict)
            and session_cfg.get("restore_on_startup") == 1
            and isinstance(profile_cfg, dict)
            and profile_cfg.get("exit_type") == "Normal"
        ):
            return
        prefs["session"] = {
            **(session_cfg if isinstance(session_cfg, dict) else {}),
            "restore_on_startup": 1,
        }
        prefs["profile"] = {
            **(profile_cfg if isinstance(profile_cfg, dict) else {}),
            "exit_type": "Normal",
            "exited_cleanly": True,
        }
        with open(pref_file, "w", encoding="utf-8") as fh:
            json.dump(prefs, fh)
    except OSError:
        pass
    except json.JSONDecodeError:
        pass


def _ensure_managed_chrome_running(timeout_sec: float = 8.0) -> bool:
    """当托管 Chrome 未运行时，沿用持久化 profile 自动唤醒以便 BOSS/51job CDP 正常取数。"""
    raw_port = os.environ.get("MCP_JOBS_CDP_PORT", "9223").strip()
    if raw_port == "0":
        return False
    if _is_managed_cdp_alive():
        return True

    chrome = _detect_chrome_binary()
    if not chrome:
        return False
    try:
        port = int(raw_port)
    except ValueError:
        port = 9223
    if port <= 0:
        return False

    profile_dir = _mcp_profile_dir()
    os.makedirs(profile_dir, exist_ok=True)
    _ensure_chrome_session_persistence(profile_dir)

    args = [
        chrome,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
        "about:blank",
    ]
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    try:
        subprocess.Popen(args, **popen_kwargs)
    except OSError:
        return False

    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if _is_managed_cdp_alive():
            # 留出短暂缓冲让已保存的 Cookie 与扩展完成初始化
            time.sleep(0.8)
            return True
        time.sleep(0.35)
    return False


def _pick_first_str(entry: dict[str, Any], keys: tuple[str, ...]) -> str:
    """按候选字段优先级提取首个非空字符串值（忽略 dict/list 避免误转 JSON 串）。"""
    for key in keys:
        val = entry.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, int) and not isinstance(val, bool):
            return str(val)
    return ""


def _extract_company_from_entry(entry: dict[str, Any]) -> str:
    """提取企业名称（兼容直出字段及猎聘/智联一层嵌套 comp/company 对象）。"""
    company_keys = (
        "company",
        "brandName",
        "compName",
        "companyName",
        "fullCompanyName",
        "brandComName",
        "companyFullName",
        "compTitle",
    )
    direct = _pick_first_str(entry, company_keys)
    if direct:
        return direct
    for nested_key in ("comp", "company", "companyInfo", "brandInfo"):
        nested = entry.get(nested_key)
        if isinstance(nested, dict):
            sub = _pick_first_str(nested, (*company_keys, "name", "title"))
            if sub:
                return sub
    return ""


def _extract_city_from_entry(entry: dict[str, Any]) -> str:
    """优先提取人类可读城市名，自动转译 BOSS 数字城市编码（如 101280100 -> 广州）。"""
    city_keys = (
        "cityName",
        "address",
        "jobAreaString",
        "workCity",
        "cityDistrict",
        "areaDistrict",
        "dq",
        "location",
        "area",
        "workLocationText",
        "city",
    )
    numeric_fallback = ""
    for key in city_keys:
        val = entry.get(key)
        if isinstance(val, (int, str)):
            text = str(val).strip()
            if not text:
                continue
            if text.isdigit():
                if not numeric_fallback:
                    numeric_fallback = text
                continue
            return text
    if numeric_fallback:
        return NUMERIC_CITY_CODE_MAP.get(numeric_fallback, "")
    return ""


def _extract_source_url_from_entry(entry: dict[str, Any], platform: str, ext_id: str) -> str:
    """提取岗位官方详情页 URL（兼容 harvest.js 的 jobDetail 及各平台原字段）。"""
    url_keys = (
        "jobDetail",
        "url",
        "source_url",
        "link",
        "jobHref",
        "jobHrefUrl",
        "positionURL",
        "positionUrl",
        "detailUrl",
        "jobUrl",
    )
    for key in url_keys:
        val = entry.get(key)
        if isinstance(val, str):
            cleaned = val.strip()
            if cleaned.startswith(("http://", "https://")):
                return cleaned
    if platform in {"zhipin", "boss"} and ext_id and ext_id.replace("_", "").isalnum():
        return f"https://www.zhipin.com/job_detail/{ext_id}.html"
    return ""


def resolve_query_keywords(
    req: JobCollectRequest, fallback_empty: bool = False
) -> list[str]:
    """解析单关键词或多关键词数组（支持逗号/顿号分隔，保留如 Spring Boot 等带空格词组）。"""
    raw_list: list[str] = []
    if req.keywords:
        raw_list.extend(req.keywords)
    elif req.keyword.strip():
        parts = [
            p.strip()
            for p in req.keyword.replace("，", ",").replace("、", ",").replace(";", ",").split(",")
            if p.strip()
        ]
        raw_list.extend(parts)

    seen: set[str] = set()
    unique: list[str] = []
    for item in raw_list:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    if not unique and not fallback_empty:
        return ["安全研发"]
    return unique[:5]


def _resolve_default_mcp_command() -> list[str]:
    """Windows 下优先解析 npx.cmd（避免 extensionless npx 壳脚本在 Popen 下挂起）。"""
    env_cmd = os.environ.get("RW_MCP_JOBS_CMD", "").strip()
    if env_cmd:
        return env_cmd.split()
    npx_bin = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
    return [npx_bin, "-y", "mcp-jobs"]


def _terminate_proc(proc: subprocess.Popen[str]) -> None:
    try:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
    except OSError:
        pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)


def _interactive_mcp_stdio_runner(
    command: list[str],
    requests: list[dict[str, Any]],
    timeout_sec: int,
) -> list[dict[str, Any]]:
    """交互式 MCP stdio (JSON-RPC 2.0) 客户端：逐条握手等待目标响应 ID 并严守超时。"""
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_build_mcp_subprocess_env(),
    )
    msg_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def _reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                stripped = line.strip()
                if not stripped.startswith("{"):
                    continue
                try:
                    parsed = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    msg_queue.put(parsed)
        finally:
            msg_queue.put(None)

    reader_thread = threading.Thread(target=_reader, daemon=True)
    reader_thread.start()

    deadline = time.monotonic() + timeout_sec
    responses: list[dict[str, Any]] = []

    def _wait_for_id(target_id: int) -> dict[str, Any]:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"MCP 服务调用超时（>{timeout_sec}s）")
            try:
                item = msg_queue.get(timeout=min(remaining, 0.5))
            except queue.Empty:
                continue
            if item is None:
                raise ValueError("MCP 服务意外提前退出，未返回预期响应")
            if item.get("id") == target_id:
                return item

    try:
        assert proc.stdin is not None
        for msg in requests:
            proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            if "id" in msg:
                resp = _wait_for_id(int(msg["id"]))
                responses.append(resp)
    finally:
        _terminate_proc(proc)

    return responses


class McpJobsAdapter(JobSourceAdapter):
    """通过标准交互式 MCP stdio 协议接入本机 mergedao/mcp-jobs 的实时适配器。"""

    adapter_id = "mcp_jobs"
    display_name = "真实 MCP 聚合（mergedao/mcp-jobs）"
    description = (
        "通过交互式 MCP stdio 协议调用本机 mcp-jobs（支持 BOSS直聘/猎聘/智联/51job）；"
        "支持拉起官方浏览器登录窗口并实时同步平台会话，绝不绕过验证码。"
    )

    def __init__(
        self,
        command: list[str] | None = None,
        runner: McpRpcRunner | None = None,
        timeout_sec: int = 35,
    ) -> None:
        self._command = command if command is not None else _resolve_default_mcp_command()
        self._runner = runner or _interactive_mcp_stdio_runner
        self._timeout_sec = timeout_sec

    def _binary_exists(self) -> bool:
        if not self._command:
            return False
        head = self._command[0]
        return os.path.exists(head) or shutil.which(head) is not None

    def _call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        timeout_sec: int | None = None,
    ) -> list[dict[str, Any]]:
        rpc_messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "resume-workbench", "version": "1.2.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
        ]
        return self._runner(self._command, rpc_messages, timeout_sec or self._timeout_sec)

    def check_status(self, cooldowns: dict[str, int]) -> AdapterStatusOut:
        available = self._runner is not _interactive_mcp_stdio_runner or self._binary_exists()
        discovered = (
            ["mcp_search_job", "mcp_job_detail", "mcp_platform_login", "mcp_profile_status"]
            if available
            else []
        )
        desc = (
            self.description
            if available
            else (
                "未在本机 PATH 检测到 npx.cmd / mcp-jobs；"
                "请先安装 Node.js 或配置 RW_MCP_JOBS_CMD。"
            )
        )
        return AdapterStatusOut(
            id=self.adapter_id,
            name=self.display_name,
            available=available,
            description=desc,
            discovered_tools=discovered,
            cooldowns=cooldowns,
        )

    def get_runtime_status(self) -> McpRuntimeStatusOut:
        """实时探测本机 mcp-jobs 版本、暴露工具与四大招聘平台登录状态。"""
        if self._runner is _interactive_mcp_stdio_runner and not self._binary_exists():
            return McpRuntimeStatusOut(
                available=False,
                message="本机未检测到 npx.cmd，请确认 Node.js 已安装并加入 PATH。",
            )

        rpc_messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "resume-workbench", "version": "1.2.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "mcp_profile_status", "arguments": {}},
            },
        ]
        try:
            responses = self._runner(self._command, rpc_messages, 20)
        except (OSError, TimeoutError, ValueError) as exc:
            return McpRuntimeStatusOut(
                available=False,
                message=f"探测本机 mcp-jobs 状态失败：{exc}",
            )

        init_resp = next((r for r in responses if r.get("id") == 1), {})
        tools_resp = next((r for r in responses if r.get("id") == 2), {})
        status_resp = next((r for r in responses if r.get("id") == 3), {})

        server_info = (init_resp.get("result") or {}).get("serverInfo") or {}
        server_version = str(server_info.get("version") or "unknown")
        raw_tools = (tools_resp.get("result") or {}).get("tools") or []
        discovered_tools = [
            str(t.get("name"))
            for t in raw_tools
            if isinstance(t, dict) and t.get("name")
        ]

        payload = self._extract_payload_from_mcp_result(status_resp.get("result") or {})
        raw_platforms = payload.get("platforms") or []
        managed_running = bool(payload.get("managedChromeRunning", False))
        has_saved = bool(payload.get("hasSavedProfile", False))
        browser_closed = bool(
            payload.get("browserClosedWithSavedProfile", (not managed_running) and has_saved)
        )
        platforms: list[McpPlatformSessionOut] = []
        with _LOGIN_LOCK:
            active_keys = set(_ACTIVE_LOGINS.keys())

        for item in raw_platforms:
            if not isinstance(item, dict):
                continue
            p_key = str(item.get("platform") or "")
            if not p_key:
                continue
            raw_logged_in = str(item.get("loggedIn") or "unknown")
            evidence = str(item.get("sessionEvidence") or "unavailable")
            last_login_at = str(item.get("lastLoginAt") or "")
            last_verified_at = str(item.get("lastVerifiedAt") or "")
            note = str(item.get("note") or "")

            # mcp-jobs 的 profileState.js 对 loggedIn 恒返回 'unknown'，
            # 需结合 sessionEvidence / managedChromeRunning / 历史登录时间戳给出准确状态
            if raw_logged_in in {"true", "logged_in"} or evidence == "credential_present":
                effective_status = "logged_in"
                note = "已检测到本机有效会话凭证，可直接拉取岗位（请保持托管 Chrome 窗口开启）"
            elif p_key == "51job" and managed_running:
                effective_status = "ready"
                note = "托管 Chrome 已就绪，支持前程无忧全量 PC 检索（免登录）"
            elif browser_closed and (last_login_at or last_verified_at):
                effective_status = "saved_session"
                note = "已保存历史登录会话，但托管 Chrome 已关闭；拉取岗位时将自动唤醒 Chrome 恢复"
            elif p_key == "51job" and not managed_running:
                effective_status = "unknown"
                note = "点击「MCP 拉取岗位」时将自动唤醒托管 Chrome 执行前程无忧全量检索"
            else:
                effective_status = raw_logged_in

            platforms.append(
                McpPlatformSessionOut(
                    platform=p_key,
                    label=PLATFORM_LABELS.get(p_key, p_key),
                    logged_in=effective_status,
                    session_evidence=evidence,
                    note=note,
                    login_in_progress=p_key in active_keys,
                    last_login_at=last_login_at,
                    last_verified_at=last_verified_at,
                )
            )

        return McpRuntimeStatusOut(
            available=True,
            server_version=server_version,
            managed_chrome_running=managed_running,
            has_saved_profile=has_saved,
            browser_closed_with_saved_profile=browser_closed,
            discovered_tools=discovered_tools,
            platforms=platforms,
            message="本机 mcp-jobs 服务已就绪",
        )

    def trigger_platform_login(
        self, platform: McpPlatformName, wait_seconds: int = 180
    ) -> McpPlatformLoginOut:
        """在后台拉起 Chrome 登录窗口；若用户关闭窗口或再次点击则自动回收并重新拉起。"""
        if self._runner is _interactive_mcp_stdio_runner and not self._binary_exists():
            return McpPlatformLoginOut(
                platform=platform,
                state="unavailable",
                message="本机未检测到 npx.cmd，无法拉起 mcp-jobs 登录窗口。",
            )

        label = PLATFORM_LABELS.get(platform, platform)
        now_mono = time.monotonic()

        with _LOGIN_LOCK:
            existing = _ACTIVE_LOGINS.get(platform)
            if existing is not None:
                if now_mono - float(existing.get("started_at", 0.0)) < 2.0:
                    return McpPlatformLoginOut(
                        platform=platform,
                        state="already_running",
                        message=f"正在拉起「{label}」Chrome 登录窗口，请稍候...",
                    )
                cancel_evt = existing.get("cancel_event")
                if isinstance(cancel_evt, threading.Event):
                    cancel_evt.set()
                old_proc = existing.get("proc")
                if isinstance(old_proc, subprocess.Popen):
                    _terminate_proc(old_proc)
                _ACTIVE_LOGINS.pop(platform, None)

            cancel_event = threading.Event()
            session_record: dict[str, Any] = {
                "started_at": now_mono,
                "cancel_event": cancel_event,
                "proc": None,
            }
            _ACTIVE_LOGINS[platform] = session_record

        def _worker() -> None:
            try:
                if self._runner is not _interactive_mcp_stdio_runner:
                    self._call_tool(
                        "mcp_platform_login",
                        {"platform": platform, "waitSeconds": wait_seconds},
                        timeout_sec=wait_seconds + 20,
                    )
                    return

                self._run_cancellable_login_process(
                    platform=platform,
                    wait_seconds=wait_seconds,
                    session_record=session_record,
                    cancel_event=cancel_event,
                )
            except Exception:
                pass
            finally:
                with _LOGIN_LOCK:
                    if _ACTIVE_LOGINS.get(platform) is session_record:
                        _ACTIVE_LOGINS.pop(platform, None)

        threading.Thread(target=_worker, daemon=True).start()
        return McpPlatformLoginOut(
            platform=platform,
            state="waiting_for_login",
            message=(
                f"已使用 Google Chrome 拉起「{label}」官方登录窗口，"
                "请扫码登录后点击刷新状态（若误关窗口可直接再次点击重开）。"
            ),
        )

    def _run_cancellable_login_process(
        self,
        platform: McpPlatformName,
        wait_seconds: int,
        session_record: dict[str, Any],
        cancel_event: threading.Event,
    ) -> None:
        """可感知“用户关闭登录窗口”并即时回收状态的 MCP 登录监听进程。"""
        proc = subprocess.Popen(
            self._command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_build_mcp_subprocess_env(),
        )
        session_record["proc"] = proc
        msg_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

        def _reader() -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    stripped = line.strip()
                    if not stripped.startswith("{"):
                        continue
                    try:
                        parsed = json.loads(stripped)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(parsed, dict):
                        msg_queue.put(parsed)
            finally:
                msg_queue.put(None)

        threading.Thread(target=_reader, daemon=True).start()

        try:
            assert proc.stdin is not None
            init_req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "resume-workbench", "version": "1.2.0"},
                },
            }
            proc.stdin.write(json.dumps(init_req, ensure_ascii=False) + "\n")
            proc.stdin.flush()

            init_deadline = time.monotonic() + 15
            while time.monotonic() < init_deadline and not cancel_event.is_set():
                try:
                    msg = msg_queue.get(timeout=0.4)
                except queue.Empty:
                    continue
                if msg is None:
                    return
                if msg.get("id") == 1:
                    break

            if cancel_event.is_set():
                return

            proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
            )
            call_req = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "mcp_platform_login",
                    "arguments": {"platform": platform, "waitSeconds": wait_seconds},
                },
            }
            proc.stdin.write(json.dumps(call_req, ensure_ascii=False) + "\n")
            proc.stdin.flush()

            deadline = time.monotonic() + wait_seconds + 15
            saw_cdp_alive = False
            consecutive_cdp_dead = 0
            last_probe = time.monotonic()

            while time.monotonic() < deadline and not cancel_event.is_set():
                try:
                    msg = msg_queue.get(timeout=0.5)
                except queue.Empty:
                    msg = None
                if msg is not None and msg.get("id") == 2:
                    return
                if proc.poll() is not None:
                    return

                # 每 1.5 秒检测托管 Chrome 是否已被用户手动关闭，关闭即立即结束阻塞态
                now_m = time.monotonic()
                if now_m - last_probe >= 1.5:
                    last_probe = now_m
                    if _is_managed_cdp_alive():
                        saw_cdp_alive = True
                        consecutive_cdp_dead = 0
                    elif saw_cdp_alive:
                        consecutive_cdp_dead += 1
                        if consecutive_cdp_dead >= 2:
                            return
        finally:
            _terminate_proc(proc)

    def fetch_job_detail(self, url: str) -> dict[str, Any]:
        """调用 mcp_job_detail 获取单条岗位的完整官方 JD 详情。"""
        if not url.startswith(("http://", "https://")):
            return {"status": "unsupported_source", "action": "岗位原站链接无效"}
        if self._runner is _interactive_mcp_stdio_runner:
            if not self._binary_exists():
                return {"status": "unavailable", "action": "本机未检测到 npx.cmd / mcp-jobs"}
            _ensure_managed_chrome_running()
        try:
            responses = self._call_tool("mcp_job_detail", {"url": url}, timeout_sec=30)
        except (OSError, TimeoutError, ValueError) as exc:
            return {"status": "error", "action": f"调用 mcp_job_detail 失败：{exc}"}
        tool_resp = next((r for r in responses if r.get("id") == 2), None)
        if not tool_resp or "error" in tool_resp:
            err_msg = (
                str(tool_resp["error"].get("message", tool_resp["error"]))
                if isinstance(tool_resp, dict) and "error" in tool_resp
                else "mcp_job_detail 未返回响应"
            )
            return {"status": "error", "action": err_msg}
        return self._extract_payload_from_mcp_result(tool_resp.get("result") or {})

    def fetch(self, req: JobCollectRequest) -> AdapterFetchResult:
        if self._runner is _interactive_mcp_stdio_runner:
            if not self._binary_exists():
                return AdapterFetchResult(
                    candidates=[],
                    partial=True,
                    coverage="public_page",
                    failed=True,
                    diagnostics=[
                        PlatformDiagnosticOut(
                            platform="mcp_jobs",
                            status="unavailable",
                            message="本机未检测到 npx.cmd / mcp-jobs，请先安装 Node.js。",
                        )
                    ],
                )
            # 若托管 Chrome 已关闭，自动沿用持久化 profile 唤醒以恢复 BOSS 会话与 51job PC 检索
            _ensure_managed_chrome_running()

        query_keywords = resolve_query_keywords(req)
        base_args: dict[str, Any] = {"maxPages": req.max_pages}
        if req.city.strip():
            base_args["city"] = req.city.strip()
        if req.salary.strip():
            base_args["salary"] = req.salary.strip()
        if req.work_year.strip():
            base_args["workYear"] = req.work_year.strip()
        if req.education.strip():
            base_args["education"] = req.education.strip()
        if req.job_type.strip():
            base_args["jobType"] = req.job_type.strip()

        rpc_messages: list[dict[str, Any]] = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "resume-workbench", "version": "1.2.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        ]
        for idx, kw in enumerate(query_keywords, start=2):
            rpc_messages.append(
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {
                        "name": "mcp_search_job",
                        "arguments": {**base_args, "keyword": kw},
                    },
                }
            )

        timeout_budget = max(self._timeout_sec, 25 + 15 * len(query_keywords))
        try:
            responses = self._runner(self._command, rpc_messages, timeout_budget)
        except (OSError, TimeoutError, ValueError) as exc:
            return AdapterFetchResult(
                candidates=[],
                partial=True,
                coverage="public_page",
                failed=True,
                diagnostics=[
                    PlatformDiagnosticOut(
                        platform="mcp_jobs",
                        status="error",
                        message=f"调用本机 mcp-jobs 失败：{exc}",
                    )
                ],
            )

        return self._parse_rpc_responses(responses)

    def _parse_rpc_responses(self, responses: list[dict[str, Any]]) -> AdapterFetchResult:
        tool_resps = [r for r in responses if isinstance(r.get("id"), int) and r["id"] >= 2]
        if not tool_resps:
            return AdapterFetchResult(
                candidates=[],
                partial=True,
                coverage="public_page",
                failed=True,
                diagnostics=[
                    PlatformDiagnosticOut(
                        platform="mcp_jobs",
                        status="error",
                        message="mcp-jobs 未返回 tools/call 响应，请检查本机服务或稍后重试。",
                    )
                ],
            )

        merged_candidates: list[RawJobCandidate] = []
        seen_keys: set[tuple[str, str]] = set()
        diag_by_platform: dict[str, PlatformDiagnosticOut] = {}
        any_partial = False
        all_failed = True
        coverage = "public_page"

        for tool_resp in tool_resps:
            if "error" in tool_resp:
                err_msg = str(tool_resp["error"].get("message", tool_resp["error"]))
                diag_by_platform["mcp_jobs"] = PlatformDiagnosticOut(
                    platform="mcp_jobs",
                    status="error",
                    message=f"mcp-jobs 工具返回错误：{err_msg}",
                )
                any_partial = True
                continue

            payload = self._extract_payload_from_mcp_result(tool_resp.get("result") or {})
            sub = self._build_fetch_result(payload)
            coverage = sub.coverage or coverage
            any_partial = any_partial or sub.partial
            if not sub.failed:
                all_failed = False

            for cand in sub.candidates:
                canonical_url = cand.source_url.strip().split("#", 1)[0].rstrip("/").lower()
                if cand.external_id.strip():
                    dedup_id = f"id:{cand.external_id.strip()}"
                elif canonical_url:
                    dedup_id = f"url:{canonical_url}"
                elif cand.company.strip() or cand.city.strip():
                    dedup_id = (
                        f"meta:{cand.title.lower()}|{cand.company.lower()}|{cand.city.lower()}"
                    )
                else:
                    dedup_id = f"anon:{cand.title.lower()}|{cand.jd_text[:80].lower()}"
                key = (cand.source_platform.lower(), dedup_id)
                if key not in seen_keys:
                    seen_keys.add(key)
                    merged_candidates.append(cand)

            for diag in sub.diagnostics:
                prev = diag_by_platform.get(diag.platform)
                # 若同一平台在某个关键词返回 ok，则保留更健康的状态
                if prev is None or (prev.status != "ok" and diag.status == "ok"):
                    diag_by_platform[diag.platform] = diag

        return AdapterFetchResult(
            candidates=merged_candidates,
            partial=any_partial,
            coverage=coverage,
            diagnostics=list(diag_by_platform.values()),
            failed=all_failed and len(merged_candidates) == 0,
        )

    @staticmethod
    def _extract_payload_from_mcp_result(result_obj: dict[str, Any]) -> dict[str, Any]:
        if isinstance(result_obj.get("structuredContent"), dict):
            return result_obj["structuredContent"]
        content_items = result_obj.get("content") or []
        for item in content_items:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                text = item["text"].strip()
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
                    if isinstance(parsed, list):
                        return {"jobs": parsed}
                except json.JSONDecodeError:
                    continue
        return {}

    @staticmethod
    def _build_fetch_result(payload: dict[str, Any]) -> AdapterFetchResult:
        raw_jobs = payload.get("jobs") or payload.get("items") or payload.get("data") or []
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        candidates: list[RawJobCandidate] = []

        for entry in raw_jobs:
            if not isinstance(entry, dict):
                continue
            title = _pick_first_str(entry, ("title", "jobName", "positionName", "name"))
            if not title:
                continue
            platform = _pick_first_str(entry, ("source", "platform")) or "mcp_jobs"
            ext_id = _pick_first_str(
                entry, ("encryptJobId", "jobId", "id", "number", "external_id")
            )
            safe_url = _extract_source_url_from_entry(entry, platform.lower(), ext_id)
            raw_tags = (
                entry.get("skills")
                or entry.get("tags")
                or entry.get("jobLabels")
                or entry.get("welfareList")
                or []
            )
            skills = (
                [str(s) for s in raw_tags if isinstance(s, (str, int))]
                if isinstance(raw_tags, list)
                else []
            )
            candidates.append(
                RawJobCandidate(
                    source_platform=platform,
                    external_id=ext_id,
                    title=title,
                    company=_extract_company_from_entry(entry),
                    city=_extract_city_from_entry(entry),
                    salary_text=_pick_first_str(
                        entry,
                        (
                            "salary",
                            "salaryDesc",
                            "provideSalaryString",
                            "salary60",
                            "salaryReal",
                            "salaryRange",
                            "salary_text",
                        ),
                    ),
                    work_year=_pick_first_str(
                        entry,
                        ("workYear", "jobExperience", "workYearString", "workingExp", "experience"),
                    ),
                    education=_pick_first_str(
                        entry, ("education", "jobDegree", "degreeString", "eduLevel")
                    ),
                    source_url=safe_url,
                    jd_text=_pick_first_str(
                        entry, ("description", "jobDescription", "jd", "jd_text", "summary")
                    ),
                    skills=skills,
                    coverage=str(
                        entry.get("coverage") or payload.get("coverage") or "public_page"
                    ),
                )
            )

        diagnostics: list[PlatformDiagnosticOut] = []
        raw_sources = (
            metadata.get("sources")
            or payload.get("platformStatus")
            or payload.get("diagnostics")
            or []
        )
        for diag in raw_sources:
            if not isinstance(diag, dict):
                continue
            plat = str(diag.get("source") or diag.get("platform") or "unknown")
            raw_status = str(diag.get("status") or "ok")
            if raw_status == "empty":
                mapped_status = "ok"
                scanned = diag.get("scanned")
                default_msg = (
                    f"已扫描公开页 {scanned} 条，暂无匹配该关键词的职位"
                    if scanned is not None
                    else "公开页暂无匹配职位"
                )
            elif raw_status in VALID_DIAG_STATUSES:
                mapped_status = raw_status
                default_msg = raw_status
            else:
                mapped_status = "error"
                default_msg = raw_status

            handoff = str(
                diag.get("browserUrl")
                or diag.get("publicPageUrl")
                or diag.get("handoffUrl")
                or diag.get("url")
                or ""
            )
            msg = str(diag.get("action") or diag.get("message") or default_msg)
            diagnostics.append(
                PlatformDiagnosticOut(
                    platform=plat,
                    status=mapped_status,  # type: ignore[arg-type]
                    message=msg,
                    handoff_url=handoff if handoff.startswith(("http://", "https://")) else "",
                )
            )

        if not diagnostics:
            diagnostics.append(
                PlatformDiagnosticOut(
                    platform="mcp_jobs",
                    status="ok" if candidates else "error",
                    message=f"mcp-jobs 返回 {len(candidates)} 条岗位",
                )
            )

        partial = bool(payload.get("partial", False)) or any(
            d.status in {"rate_limited", "login_required", "error"} for d in diagnostics
        )
        all_hard_error = len(candidates) == 0 and all(
            d.status in {"error", "unavailable"} for d in diagnostics
        )
        return AdapterFetchResult(
            candidates=candidates,
            partial=partial,
            coverage=str(payload.get("coverage") or "public_page"),
            diagnostics=diagnostics,
            failed=all_hard_error,
        )
