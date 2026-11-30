"""实验 6：核心模块独立运行与跨模块接口调用演示脚本。

演示内容：
1. M2 (ExperienceService)：录入经历母库、按种类筛选与日期排序、关键词检索；
2. M3 (ResumeService)：创建多岗位简历、原子事务保存编排、单版本局部覆写与一键克隆；
3. M6 (LocalRedactionPipeline)：消费 M3 产出的标准 ResumeRenderDTO 执行三阶段隐私脱敏并输出结果。
"""

from app.core.database import create_db_engine, create_session_factory, init_db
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
from app.services.experience_service import ExperienceService
from app.services.redaction_engine import LocalRedactionPipeline
from app.services.resume_service import ResumeService


def main() -> None:
    """使用内存 SQLite 数据库端到端演示核心模块间接口协作。"""
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as db:
        exp_service = ExperienceService(db)
        resume_service = ResumeService(db)

        # 1. 初始化个人基础信息（含敏感 PII 示例数据）
        profile = resume_service.ensure_default_profile(
            ProfileDTO(
                name="林清风",
                phone="13800138000",
                email="linqf@jnu.edu.cn",
                location="广州",
                links=[LinkItem(label="GitHub", url="https://github.com/linqf-demo")],
                summary="暨南大学网络空间安全专业本科生，关注 Web 安全与后端工程。",
            )
        )

        # 2. 调用 M2：录入多条经历素材并验证筛选与排序接口
        exp_edu = exp_service.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.EDUCATION,
                title="网络空间安全（本科）",
                organization="暨南大学",
                role="主修学生",
                start_date="2024-09",
                is_current=True,
                content_md="- GPA 3.85/4.0，核心课程：软件工程、密码学、操作系统。",
                tags=["网安", "软件工程"],
            )
        )
        exp_proj = exp_service.create_experience(
            ExperienceCreate(
                category=ExperienceCategory.PROJECT,
                title="Resume Workbench 个人简历工作台",
                organization="软件工程课程设计",
                role="全栈开发",
                start_date="2026-09",
                end_date="2026-12",
                content_md=(
                    "- 基于 Vue 3 + FastAPI 实现前后端分离架构，联系邮箱 linqf@jnu.edu.cn。\n"
                    "- 在暨南大学番禺校区 N515 实验室完成压力测试与本地脱敏验证。"
                ),
                tags=["FastAPI", "Vue3", "隐私脱敏"],
            )
        )

        projects = exp_service.list_experiences(
            category=ExperienceCategory.PROJECT, sort="date_desc", query="fastapi"
        )
        print(f"[M2 经历母库] 筛选出匹配 FastAPI 的项目经历数：{len(projects)}")

        # 3. 调用 M3：创建“后端开发”简历，编排经历并演示“安全研发”克隆 + 局部覆写
        backend_resume = resume_service.create_resume(
            ResumeCreate(title="2026秋招-后端开发", job_category="后端开发", template_id="modern"),
            profile_id=profile.id,
        )
        resume_service.replace_items_atomic(
            backend_resume.id,
            ResumeItemsSavePayload(
                items=[
                    ResumeItemUpsert(experience_id=exp_edu.id, sort_order=0),
                    ResumeItemUpsert(experience_id=exp_proj.id, sort_order=1),
                ]
            ),
        )

        sec_resume = resume_service.duplicate_resume(
            backend_resume.id,
            new_title="2026秋招-安全研发",
            job_category="安全研发",
        )
        sec_dto = resume_service.replace_items_atomic(
            sec_resume.id,
            ResumeItemsSavePayload(
                items=[
                    ResumeItemUpsert(experience_id=exp_edu.id, sort_order=0),
                    ResumeItemUpsert(
                        experience_id=exp_proj.id,
                        sort_order=1,
                        override_title="Resume Workbench（聚焦本地隐私脱敏沙箱）",
                        override_content_md=(
                            "- 设计纯前端三阶段 PII 脱敏管道，杜绝暨南大学学生敏感信息外泄。\n"
                            "- 内部项目代号：Orion-2026，测试联系 13800138000。"
                        ),
                    ),
                ]
            ),
        )
        ref_count = exp_service.count_resume_references(exp_proj.id)
        print(
            f"[M3 多岗位版本] 已创建 2 份简历，母库项目 ID={exp_proj.id} 被引用次数：{ref_count}"
        )

        # 4. 调用 M6：将 M3 产出的 ResumeRenderDTO 输入本地脱敏策略管道
        custom_rules = [
            CustomRedactionRuleDTO(
                name="院校脱敏",
                pattern="暨南大学",
                replacement="[某双一流高校]",
                match_type="exact",
            ),
            CustomRedactionRuleDTO(
                name="项目代号脱敏",
                pattern=r"Orion-\d{4}",
                replacement="[内部项目代号]",
                match_type="regex",
            ),
        ]
        pipeline = LocalRedactionPipeline.build_default(
            profile=sec_dto.profile, custom_rules=custom_rules
        )
        redaction_res = pipeline.execute(sec_dto, prompt_preset_id="star_polish")

        print(f"[M6 脱敏引擎] 本地脱敏完成，共命中并替换 {redaction_res.total_hits} 处敏感信息：")
        for hit in redaction_res.matches:
            print(f"  - [{hit.rule_name}] {hit.original}  ==>  {hit.replacement}")

        print("\n=== 脱敏后可直接提交给 AI 的 Markdown 输出 ===")
        print(redaction_res.redacted_markdown)


if __name__ == "__main__":
    main()
