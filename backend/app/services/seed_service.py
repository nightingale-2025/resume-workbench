"""演示数据初始化协调服务（Facade）：从 API 路由层解耦，保持 Router 薄层原则。"""

from sqlalchemy.orm import Session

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
from app.schemas.job_dto import JobFilterPresetCreate
from app.services.experience_service import ExperienceService
from app.services.job_service import JobService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import RedactionRuleService
from app.services.resume_service import ResumeService


class SeedService:
    """幂等装载课程演示数据的协调服务类。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    def seed_demo_data(self) -> dict[str, int]:
        """幂等装载演示用基础信息、6 条经历、2 份多岗位简历与 2 条脱敏规则。"""
        exp_svc = ExperienceService(self._db)
        res_svc = ResumeService(self._db)
        existing_exps = exp_svc.list_experiences()
        if existing_exps:
            return {
                "experiences": len(existing_exps),
                "resumes": len(res_svc.list_resumes()),
            }

        self._seed_profile()
        ids = self._seed_experiences(exp_svc)
        self._seed_resumes(res_svc, ids)
        self._seed_redaction_rules()
        self._seed_default_job_preset()
        return {"experiences": 6, "resumes": 2}

    def _seed_profile(self) -> None:
        ProfileService(self._db).update_profile(
            ProfileDTO(
                name="林清风",
                phone="13800138000",
                email="linqf@jnu.edu.cn",
                location="广州 · 番禺",
                links=[
                    LinkItem(label="GitHub", url="https://github.com/linqf-sec"),
                    LinkItem(label="技术博客", url="https://blog.linqf-demo.org"),
                ],
                summary="暨南大学网络空间安全专业本科生，擅长后端工程与数据隐私安全架构设计。",
            )
        )

    def _seed_experiences(self, exp_svc: ExperienceService) -> dict[str, int]:
        e_edu = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.EDUCATION,
                title="网络空间安全（本科）",
                organization="暨南大学",
                role="GPA 3.88 / 4.0（前 10%）",
                start_date="2024-09",
                is_current=True,
                content_md=(
                    "- 主修课程：软件工程、密码学原理、操作系统、计算机网络、Web 安全。\n"
                    "- 连续两年获得校级一等奖学金及优秀学生干部称号。"
                ),
                tags=["网安", "软件工程", "奖学金"],
            )
        )
        e_intern = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.INTERNSHIP,
                title="安全研发实习生",
                organization="某头部云计算安全实验室",
                role="后端与隐私计算方向",
                start_date="2026-06",
                end_date="2026-08",
                content_md=(
                    "- 参与内部代号 Orion-2026 的 API 网关审计日志脱敏组件研发，吞吐量提升 38%。\n"
                    "- 编写 40+ Pytest 自动化边界测试，核心模块语句覆盖率达 96%。"
                ),
                tags=["FastAPI", "隐私脱敏", "Pytest"],
            )
        )
        e_proj1 = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.PROJECT,
                title="Resume Workbench 交互式简历工作台",
                organization="软件工程课程设计",
                role="独立全栈开发",
                start_date="2026-09",
                end_date="2026-12",
                content_md=(
                    "- 基于 Vue 3 + FastAPI + SQLite 实现“经历母库 + 多岗位视图”三范式解耦架构。\n"
                    "- 设计纯浏览器本地三阶段 PII 脱敏管道，演示：https://demo.linqf-sec.org，欢迎体验。"
                ),
                tags=["Vue3", "TypeScript", "FastAPI", "SQLite"],
            )
        )
        e_proj2 = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.PROJECT,
                title="轻量级 HTTP 异常访问检测引擎",
                organization="学院创新实践项目",
                role="核心开发者",
                start_date="2025-10",
                end_date="2026-04",
                content_md=(
                    "- 基于滑动窗口与正则特征提取识别高频爆破与 SQL 注入流量，误报率低于 1.2%。\n"
                    "- 使用异步日志管道处理单机 5,000 QPS 模拟访问日志。"
                ),
                tags=["Python", "Web安全", "日志分析"],
            )
        )
        e_award = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.AWARD,
                title="全国大学生信息安全竞赛作品赛二等奖",
                organization="教育部高等学校网络空间安全专业教指委",
                role="队长",
                start_date="2026-07",
                content_md="- 主导系统架构设计与现场答辩，作品隐私脱敏模块获评委高度认可。",
                tags=["竞赛", "国奖"],
            )
        )
        e_skill = exp_svc.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.SKILL,
                title="核心技术栈与工程能力",
                start_date="2026-09",
                is_current=True,
                content_md=(
                    "- **后端开发**：Python (FastAPI/SQLAlchemy/Pytest)、RESTful API、SQLite。\n"
                    "- **前端开发**：Vue 3、TypeScript、Tailwind CSS、Vite、Vitest。\n"
                    "- **安全与工程**：Web 安全防护、正则脱敏管道、Git Flow 分支协作与 CI/CD。"
                ),
                tags=["Python", "TypeScript", "Git"],
            )
        )
        return {
            "edu": e_edu.id,
            "intern": e_intern.id,
            "proj1": e_proj1.id,
            "proj2": e_proj2.id,
            "award": e_award.id,
            "skill": e_skill.id,
        }

    def _seed_resumes(self, res_svc: ResumeService, ids: dict[str, int]) -> None:
        r_sec = res_svc.create_resume(
            ResumeCreate(title="2026秋招-安全研发", job_category="安全研发", template_id="modern")
        )
        res_svc.replace_items_atomic(
            r_sec.id,
            ResumeItemsSavePayload(
                items=[
                    ResumeItemUpsert(experience_id=ids["edu"], sort_order=0),
                    ResumeItemUpsert(experience_id=ids["intern"], sort_order=1),
                    ResumeItemUpsert(
                        experience_id=ids["proj1"],
                        sort_order=2,
                        override_title="Resume Workbench（聚焦纯本地零外发 PII 脱敏沙箱）",
                        override_content_md=(
                            "- 设计纯前端三阶段隐私脱敏管道与零残留审计算法，"
                            "杜绝向外部 AI 泄露隐私。\n"
                            "- 支持用户自装社区脱敏正则包，去管理员化架构满足本地优先安全原则。"
                        ),
                    ),
                    ResumeItemUpsert(experience_id=ids["proj2"], sort_order=3),
                    ResumeItemUpsert(experience_id=ids["award"], sort_order=4),
                    ResumeItemUpsert(experience_id=ids["skill"], sort_order=5),
                ]
            ),
        )

        r_be = res_svc.create_resume(
            ResumeCreate(title="2026秋招-后端开发", job_category="后端开发", template_id="capsule")
        )
        res_svc.replace_items_atomic(
            r_be.id,
            ResumeItemsSavePayload(
                items=[
                    ResumeItemUpsert(experience_id=ids["edu"], sort_order=0),
                    ResumeItemUpsert(experience_id=ids["intern"], sort_order=1),
                    ResumeItemUpsert(experience_id=ids["proj1"], sort_order=2),
                    ResumeItemUpsert(experience_id=ids["skill"], sort_order=3),
                ]
            ),
        )

    def _seed_redaction_rules(self) -> None:
        RedactionRuleService(self._db).import_rule_pack(
            [
                CustomRedactionRuleDTO(
                    name="高校名称脱敏",
                    pattern="暨南大学",
                    replacement="[某双一流高校]",
                    match_type="exact",
                ),
                CustomRedactionRuleDTO(
                    name="内部项目代号",
                    pattern=r"Orion-\d{4}",
                    replacement="[内部项目代号]",
                    match_type="regex",
                ),
            ]
        )

    def _seed_default_job_preset(self) -> None:
        job_svc = JobService(self._db)
        if job_svc.list_presets():
            return
        job_svc.create_preset(
            JobFilterPresetCreate(
                name="网安与后端校招/实习精选",
                keywords=["Python"],
                bonus_keywords=["FastAPI", "隐私脱敏", "Web安全", "Docker", "MCP", "Vue 3"],
                exclude_keywords=["外包", "驻场", "三班倒", "销售"],
                cities=["广州", "深圳", "杭州"],
                min_salary_k=5,
                max_work_years=1,
                education_levels=["本科"],
                job_types=["校招", "实习"],
                is_default=True,
            )
        )
