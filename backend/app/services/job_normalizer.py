"""M7 岗位文本清洗、字段归一化与预设硬限制筛选引擎（纯函数模块，零外部依赖）。"""

import re
from dataclasses import dataclass
from datetime import date

from app.schemas.job_dto import JobFilterPresetCreate, RawJobCandidate

# 标准技术与网络安全技能词库（键为小写匹配词，值为规范展示名称）
SKILL_VOCABULARY: dict[str, str] = {
    "python": "Python",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "golang": "Go",
    "go": "Go",
    "go语言": "Go",
    "java": "Java",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "c++": "C++",
    "c语言": "C语言",
    "c 语言": "C语言",
    "rust": "Rust",
    "vue": "Vue 3",
    "vue3": "Vue 3",
    "vue 3": "Vue 3",
    "react": "React",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "sql": "SQL",
    "sqlite": "SQLite",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "redis": "Redis",
    "kafka": "Kafka",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "linux": "Linux",
    "nginx": "Nginx",
    "git": "Git",
    "ci/cd": "CI/CD",
    "pytest": "Pytest",
    "vitest": "Vitest",
    "graphql": "GraphQL",
    "restful": "RESTful API",
    "rest api": "RESTful API",
    "微服务": "微服务",
    "高并发": "高并发",
    "分布式": "分布式",
    "web安全": "Web安全",
    "web 安全": "Web安全",
    "渗透测试": "渗透测试",
    "漏洞挖掘": "漏洞挖掘",
    "owasp": "OWASP",
    "sql注入": "SQL注入",
    "xss": "XSS防护",
    "ssrf": "SSRF",
    "burp suite": "Burp Suite",
    "nmap": "Nmap",
    "chrome插件": "Chrome扩展",
    "chrome扩展": "Chrome扩展",
    "密码学": "密码学",
    "隐私脱敏": "隐私脱敏",
    "数据脱敏": "隐私脱敏",
    "数据安全": "数据安全",
    "隐私计算": "隐私计算",
    "零信任": "零信任",
    "安全审计": "安全审计",
    "日志分析": "日志分析",
    "流量分析": "流量分析",
    "应急响应": "应急响应",
    "云安全": "云安全",
    "devsecops": "DevSecOps",
    "逆向分析": "逆向分析",
    "代码审计": "代码审计",
    "mcp": "MCP",
    "agent": "AI Agent",
    "llm": "LLM",
    "大模型": "LLM",
    "rag": "RAG",
    "prompt": "Prompt工程",
    "langgraph": "LangGraph",
    "软件工程": "软件工程",
    "计算机网络": "计算机网络",
    "操作系统": "操作系统",
}

EDUCATION_RANK: dict[str, int] = {
    "不限": 0,
    "大专": 1,
    "本科": 2,
    "硕士": 3,
    "研究生": 3,
    "博士": 4,
}

SALARY_K_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~至]\s*(\d+(?:\.\d+)?)\s*[kK千]")
SALARY_K_SINGLE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[kK千]")
SALARY_DAILY_RE = re.compile(r"(\d+)\s*[-~至]\s*(\d+)\s*元?\s*/\s*天")
SALARY_WAN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~至]\s*(\d+(?:\.\d+)?)\s*万")
YEAR_RANGE_RE = re.compile(r"(\d+)\s*[-~至]\s*(\d+)\s*年")
YEAR_SINGLE_RE = re.compile(r"(\d+)\s*年")
HTML_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class NormalizedJobData:
    """清洗归一化后的岗位中间结构。"""

    source_platform: str
    external_id: str
    title: str
    company: str
    city: str
    salary_text: str
    salary_min_k: int | None
    salary_max_k: int | None
    work_year: str
    work_year_min: int | None
    education: str
    job_type: str
    job_category: str
    source_url: str
    jd_text: str
    extracted_skills: list[str]
    coverage: str
    fetched_at: str


def clean_plain_text(value: str) -> str:
    """移除 HTML 标签并规整空白字符。"""
    no_html = HTML_TAG_RE.sub(" ", value or "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in no_html.splitlines()]
    return "\n".join(line for line in lines if line).strip()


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


def normalize_city(raw_city: str) -> str:
    """将省市/区县/数字城市编码归一化为主城市名（如 广州市-天河区 / 101280100 -> 广州）。"""
    text = (raw_city or "").strip()
    if not text:
        return ""
    if text.isdigit():
        return NUMERIC_CITY_CODE_MAP.get(text, "")
    # 取首个分隔段（兼容 广州·番禺、广州-天河、广东省广州市）
    primary = re.split(r"[·\-/,\s，]+", text)[0]
    if primary.isdigit():
        return NUMERIC_CITY_CODE_MAP.get(primary, "")
    if "省" in primary:
        primary = primary.split("省", 1)[1]
    if primary.endswith("市") and len(primary) > 1:
        primary = primary[:-1]
    return primary.strip()


def parse_salary_k(salary_text: str) -> tuple[int | None, int | None]:
    """将中文薪资文案解析为可比较的月薪区间（单位：K/月）。"""
    text = (salary_text or "").strip()
    if not text or "面议" in text:
        return None, None

    match = SALARY_K_RANGE_RE.search(text)
    if match:
        low, high = round(float(match.group(1))), round(float(match.group(2)))
        return min(low, high), max(low, high)

    match = SALARY_WAN_RE.search(text)
    if match:
        low, high = round(float(match.group(1)) * 10), round(float(match.group(2)) * 10)
        return min(low, high), max(low, high)

    match = SALARY_DAILY_RE.search(text)
    if match:
        # 实习日薪按 22 个工作日折算为近似 K/月，便于统一门槛比较
        low = max(1, round(int(match.group(1)) * 22 / 1000))
        high = max(low, round(int(match.group(2)) * 22 / 1000))
        return low, high

    match = SALARY_K_SINGLE_RE.search(text)
    if match:
        val = round(float(match.group(1)))
        return val, val

    return None, None


def parse_work_year_min(work_year: str, title: str = "", jd_text: str = "") -> int | None:
    """解析岗位要求的最低工作年限（应届/在校/实习/不限记为 0）。"""
    source = (work_year or "").strip()
    if not source:
        combined = f"{title} {jd_text}"
        if any(k in combined for k in ("实习", "校招", "应届", "在校生")):
            return 0
        return None

    if any(k in source for k in ("应届", "在校", "实习", "不限", "无经验")):
        return 0

    match = YEAR_RANGE_RE.search(source)
    if match:
        return int(match.group(1))
    match = YEAR_SINGLE_RE.search(source)
    if match:
        return int(match.group(1))
    return None


def infer_job_type(title: str, work_year: str, explicit_type: str = "", jd_text: str = "") -> str:
    """识别岗位性质：实习 / 校招 / 社招。"""
    if explicit_type.strip() in {"实习", "校招", "社招"}:
        return explicit_type.strip()
    combined = f"{title} {work_year} {jd_text[:200]}"
    if "实习" in combined or "在校" in combined:
        return "实习"
    if any(k in combined for k in ("校招", "应届", "毕业生", "2026届", "2027届")):
        return "校招"
    return "社招"


def infer_job_category(title: str, jd_text: str, explicit_category: str = "") -> str:
    """依据岗位标题与 JD 内容归一化职类标签。"""
    if explicit_category.strip():
        return explicit_category.strip()
    text = f"{title} {jd_text[:300]}".lower()
    if any(
        k in text for k in ("安全研发", "安全开发", "devsecops", "隐私计算", "数据安全", "隐私")
    ):
        return "安全研发"
    if any(k in text for k in ("渗透", "网络安全", "信息安全", "漏洞", "安全运维", "安全工程师")):
        return "网络安全"
    if any(k in text for k in ("agent", "大模型", "llm", "ai应用", "rag", "mcp")):
        return "AI 应用开发"
    if any(k in text for k in ("全栈", "fullstack", "full-stack")):
        return "全栈开发"
    if any(k in text for k in ("前端", "vue", "react", "frontend")):
        return "前端开发"
    if any(k in text for k in ("后端", "python", "fastapi", "java", "golang", "服务端")):
        return "后端开发"
    return "技术研发"


def extract_skills(text: str, extra_skills: list[str] | None = None) -> list[str]:
    """从岗位标题与 JD 中抽取标准化技术与安全技能标签。"""
    lowered = (text or "").lower()
    found: list[str] = []
    seen: set[str] = set()

    def _add(label: str) -> None:
        cleaned = label.strip()
        if not cleaned:
            return
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            found.append(cleaned)

    for raw_extra in extra_skills or []:
        canonical = SKILL_VOCABULARY.get(raw_extra.strip().lower(), raw_extra.strip())
        _add(canonical)

    for token, canonical in SKILL_VOCABULARY.items():
        if contains_term(lowered, token):
            _add(canonical)

    return found[:25]


def normalize_candidate(raw: RawJobCandidate, default_date: str | None = None) -> NormalizedJobData:
    """将任意来源候选岗位清洗归一化为统一结构。"""
    title = clean_plain_text(raw.title)[:120]
    company = clean_plain_text(raw.company)[:120]
    city = normalize_city(raw.city)
    jd_text = clean_plain_text(raw.jd_text)
    salary_min_k, salary_max_k = parse_salary_k(raw.salary_text)
    work_year_min = parse_work_year_min(raw.work_year, title=title, jd_text=jd_text)
    job_type = infer_job_type(title, raw.work_year, raw.job_type, jd_text)
    job_category = infer_job_category(title, jd_text, raw.job_category)
    skills = extract_skills(f"{title}\n{jd_text}", extra_skills=raw.skills)
    fetched_at = raw.fetched_at.strip() or default_date or date.today().isoformat()

    return NormalizedJobData(
        source_platform=(raw.source_platform or "manual").strip().lower()[:32],
        external_id=raw.external_id.strip()[:128],
        title=title,
        company=company,
        city=city,
        salary_text=raw.salary_text.strip()[:64],
        salary_min_k=salary_min_k,
        salary_max_k=salary_max_k,
        work_year=raw.work_year.strip()[:32],
        work_year_min=work_year_min,
        education=raw.education.strip()[:32],
        job_type=job_type,
        job_category=job_category,
        source_url=raw.source_url.strip()[:500],
        jd_text=jd_text,
        extracted_skills=skills,
        coverage=raw.coverage.strip()[:32] or "manual_paste",
        fetched_at=fetched_at,
    )


def _extract_labeled_field(lines: list[str], labels: tuple[str, ...]) -> str:
    for line in lines:
        for label in labels:
            match = re.match(rf"^{label}\s*[:：]\s*(.+)$", line, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return ""


def parse_raw_jd_text(
    raw_text: str,
    source_platform: str = "manual",
    source_url: str = "",
) -> list[RawJobCandidate]:
    """将粘贴的自由文本 JD（支持用 --- 分隔多条）解析为候选岗位列表。"""
    blocks = [block.strip() for block in re.split(r"\n\s*---+\s*\n", raw_text) if block.strip()]
    candidates: list[RawJobCandidate] = []
    for idx, block in enumerate(blocks):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        title = _extract_labeled_field(lines, ("岗位", "职位", "岗位名称", "职位名称", "title"))
        company = _extract_labeled_field(lines, ("公司", "企业", "公司名称", "company"))
        city = _extract_labeled_field(lines, ("城市", "地点", "工作地点", "city"))
        salary = _extract_labeled_field(lines, ("薪资", "薪酬", "月薪", "日薪", "salary"))
        work_year = _extract_labeled_field(lines, ("经验", "年限", "工作经验", "work_year"))
        education = _extract_labeled_field(lines, ("学历", "education"))
        block_url = _extract_labeled_field(lines, ("链接", "官网", "投递链接", "url")) or (
            source_url if idx == 0 else ""
        )

        if not title:
            # 首行作为岗位标题启发式提取（剥离前缀符号与过长文本）
            first_line = re.sub(r"^[#*\-\d.\s]+", "", lines[0]).strip()
            title = first_line[:80] if first_line else f"未命名岗位 {idx + 1}"

        if not salary:
            sal_m = (
                SALARY_K_RANGE_RE.search(block)
                or SALARY_DAILY_RE.search(block)
                or SALARY_WAN_RE.search(block)
            )
            if sal_m:
                salary = sal_m.group(0)

        if not education:
            for edu in ("博士", "硕士", "本科", "大专"):
                if edu in block:
                    education = edu
                    break

        if not city:
            for known_city in (
                "广州",
                "深圳",
                "北京",
                "上海",
                "杭州",
                "成都",
                "南京",
                "武汉",
                "苏州",
            ):
                if known_city in block:
                    city = known_city
                    break

        safe_url = block_url if block_url.startswith(("http://", "https://")) else ""
        candidates.append(
            RawJobCandidate(
                source_platform=source_platform,
                title=title,
                company=company,
                city=city,
                salary_text=salary,
                work_year=work_year,
                education=education,
                source_url=safe_url,
                jd_text=block,
                coverage="manual_paste",
            )
        )
    return candidates


def contains_term(text: str, term: str) -> bool:
    """短英文技能按独立词匹配，避免 Go 命中 Django、BIGO 等。"""
    needle = term.strip().casefold()
    if not needle:
        return False
    if needle == "java":
        return bool(re.search(r"(?<![a-z])java(?![a-z])", text.casefold()))
    if needle.isascii() and needle.isalpha() and len(needle) <= 3:
        if needle == "go":
            return bool(re.search(r"(?<![a-z0-9])go(?:lang)?(?![a-z0-9])", text.casefold()))
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", text.casefold()))
    return needle in text.casefold()


def evaluate_job_with_preset(
    job: NormalizedJobData,
    preset: JobFilterPresetCreate | None,
    reference_skills: set[str] | None = None,
    query_terms: list[str] | None = None,
) -> tuple[bool, list[str], int]:
    """基于预设硬限制过滤岗位并计算可解释初筛匹配度（0~100）。

    Returns:
        (passed, rejection_reasons, match_score)
    """
    searchable = (
        f"{job.title} {job.company} {job.job_category} "
        f"{job.jd_text} {' '.join(job.extracted_skills)}"
    ).lower()
    reasons: list[str] = []

    # 平台会混入推荐职位，检索词按“任一命中”校验，预设必含词仍按“全部命中”。
    if query_terms:
        content = f"{job.title}\n{job.jd_text}\n{' '.join(job.extracted_skills)}"
        if not any(contains_term(content, word) for word in query_terms):
            reasons.append(f"标题、技能及正文均未命中检索词：{'、'.join(query_terms)}")

    if preset is not None:
        # 1. 排除关键词一票否决
        hit_excludes = [kw for kw in preset.exclude_keywords if contains_term(searchable, kw)]
        if hit_excludes:
            reasons.append(f"命中排除词：{', '.join(hit_excludes)}")

        # 2. 必含关键词（要求全部命中或至少命中其中核心词；采用全量命中保证严格筛选）
        missing_required = [kw for kw in preset.keywords if not contains_term(searchable, kw)]
        if missing_required:
            reasons.append(f"缺少必含关键词：{', '.join(missing_required)}")

        # 3. 城市硬限制
        if preset.cities:
            norm_targets = {normalize_city(c) for c in preset.cities if normalize_city(c)}
            if norm_targets and job.city and job.city not in norm_targets:
                target_label = "/".join(sorted(norm_targets))
                reasons.append(f"城市不符（要求 {target_label}，实际 {job.city}）")
            elif norm_targets and not job.city:
                reasons.append(f"岗位未标明城市（要求 {'/'.join(sorted(norm_targets))}）")

        # 4. 最低薪资限制（单位 K/月，仅当岗位给出了薪资上界时比对）
        if preset.min_salary_k is not None and job.salary_max_k is not None:
            if job.salary_max_k < preset.min_salary_k:
                reasons.append(
                    f"薪资低于下限（要求 >= {preset.min_salary_k}K，实际 {job.salary_text}）"
                )

        # 5. 最高工作年限上限限制
        if preset.max_work_years is not None and job.work_year_min is not None:
            if job.work_year_min > preset.max_work_years:
                actual_yr = job.work_year or f"{job.work_year_min}年"
                reasons.append(
                    f"经验年限超限（要求 <= {preset.max_work_years}年，实际 {actual_yr}）"
                )

        # 6. 岗位性质限制
        if preset.job_types and job.job_type not in preset.job_types:
            types_label = "/".join(preset.job_types)
            reasons.append(f"岗位性质不符（要求 {types_label}，实际 {job.job_type}）")

        # 7. 学历限制
        if preset.education_levels and job.education:
            allowed_edu = set(preset.education_levels)
            if job.education not in allowed_edu and "不限" not in job.education:
                # 若岗位要求高于用户设定集合中的最高学历则淘汰
                max_allowed = max(EDUCATION_RANK.get(e, 2) for e in allowed_edu)
                job_rank = EDUCATION_RANK.get(job.education, 2)
                if job_rank > max_allowed:
                    edu_label = "/".join(preset.education_levels)
                    reasons.append(
                        f"学历门槛高于预设（要求 {job.education}，预设 {edu_label}）"
                    )

    score = compute_initial_match_score(job, preset, reference_skills)
    return len(reasons) == 0, reasons, score


def compute_initial_match_score(
    job: NormalizedJobData,
    preset: JobFilterPresetCreate | None,
    reference_skills: set[str] | None = None,
) -> int:
    """结合技能词覆盖与加分词计算初筛匹配分（0~100）。"""
    searchable = f"{job.title} {job.jd_text} {' '.join(job.extracted_skills)}".lower()
    score = 45

    if preset:
        if preset.keywords:
            hit_req = sum(1 for kw in preset.keywords if contains_term(searchable, kw))
            score += round(20 * hit_req / len(preset.keywords))
        if preset.bonus_keywords:
            hit_bonus = sum(1 for kw in preset.bonus_keywords if contains_term(searchable, kw))
            score += round(15 * hit_bonus / len(preset.bonus_keywords))
    else:
        score += 10

    ref_lower = {s.lower() for s in (reference_skills or set()) if s.strip()}
    if ref_lower and job.extracted_skills:
        overlap = sum(1 for sk in job.extracted_skills if sk.lower() in ref_lower)
        score += round(25 * overlap / max(1, min(len(job.extracted_skills), 8)))
    elif job.extracted_skills:
        score += min(10, len(job.extracted_skills) * 2)

    return max(0, min(100, score))
