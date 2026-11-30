"""核心 RESTful API 路由层（对应实验 4 REST 接口契约）。"""

from collections.abc import Generator
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.schemas.dto import (
    CustomRedactionRuleDTO,
    ExperienceCategory,
    ExperienceCreate,
    ExperienceOut,
    ExperienceUpdate,
    LinkItem,
    ProfileDTO,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeItemUpsert,
    ResumeRenderDTO,
)
from app.services.experience_service import ExperienceService
from app.services.profile_service import ProfileService
from app.services.redaction_rule_service import (
    RedactionRuleOut,
    RedactionRuleService,
    RulePackImportResult,
)
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/api", tags=["resume-workbench"])


def get_db(request: Request) -> Generator[Session, None, None]:
    """从 FastAPI 应用状态获取每请求独立的 SQLAlchemy 会话。"""
    session_factory = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


class ResumeUpdatePayload(BaseModel):
    """更新简历元数据入参 DTO。"""

    title: str | None = Field(default=None, min_length=1, max_length=100)
    job_category: str | None = Field(default=None, min_length=1, max_length=64)
    template_id: str | None = Field(default=None, min_length=1, max_length=32)
    theme_config: dict | None = None


class ResumeDuplicatePayload(BaseModel):
    """克隆简历版本可选入参 DTO。"""

    title: str | None = Field(default=None, min_length=1, max_length=100)
    job_category: str | None = Field(default=None, min_length=1, max_length=64)


@router.get("/health")
def health_check() -> dict[str, str]:
    """API-01：服务健康检查接口。"""
    return {"status": "ok", "version": "1.0.0"}


@router.get("/profile", response_model=ProfileDTO)
def get_profile(db: Session = Depends(get_db)) -> ProfileDTO:
    """API-02：获取个人基础信息。"""
    return ProfileService(db).get_profile()


@router.put("/profile", response_model=ProfileDTO)
def update_profile(payload: ProfileDTO, db: Session = Depends(get_db)) -> ProfileDTO:
    """API-03：更新个人基础信息（含手机/邮箱格式校验）。"""
    return ProfileService(db).update_profile(payload)


@router.get("/experiences", response_model=list[ExperienceOut])
def list_experiences(
    category: ExperienceCategory | None = None,
    sort: Literal["date_desc", "date_asc"] = "date_desc",
    q: str | None = None,
    tag: str | None = None,
    db: Session = Depends(get_db),
) -> list[ExperienceOut]:
    """API-04：按种类、排序、关键词或标签查询经历母库。"""
    return ExperienceService(db).list_experiences(category=category, sort=sort, query=q, tag=tag)


@router.post("/experiences", response_model=ExperienceOut, status_code=status.HTTP_201_CREATED)
def create_experience(
    payload: ExperienceCreate, db: Session = Depends(get_db)
) -> ExperienceOut:
    """API-05：新增母库经历。"""
    return ExperienceService(db).create_experience(payload)


@router.put("/experiences/{experience_id}", response_model=ExperienceOut)
def update_experience(
    experience_id: int, payload: ExperienceUpdate, db: Session = Depends(get_db)
) -> ExperienceOut:
    """API-06：编辑指定母库经历。"""
    return ExperienceService(db).update_experience(experience_id, payload)


@router.get("/experiences/{experience_id}/references")
def get_experience_references(experience_id: int, db: Session = Depends(get_db)) -> dict[str, int]:
    """API-07：删除前查询指定经历被多少份简历引用。"""
    count = ExperienceService(db).count_resume_references(experience_id)
    return {"experience_id": experience_id, "referenced_resume_count": count}


@router.delete("/experiences/{experience_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience(experience_id: int, db: Session = Depends(get_db)) -> Response:
    """API-08：删除经历并自动级联清理简历关联。"""
    ExperienceService(db).delete_experience(experience_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/resumes")
def list_resumes(
    job_category: str | None = None, db: Session = Depends(get_db)
) -> list[dict]:
    """API-09：获取多岗位简历版本列表。"""
    return ResumeService(db).list_resumes(job_category=job_category)


@router.post("/resumes", response_model=ResumeRenderDTO, status_code=status.HTTP_201_CREATED)
def create_resume(payload: ResumeCreate, db: Session = Depends(get_db)) -> ResumeRenderDTO:
    """API-10：创建新的岗位简历版本。"""
    service = ResumeService(db)
    resume = service.create_resume(payload)
    return service.build_render_dto(resume.id)


@router.get("/resumes/{resume_id}", response_model=ResumeRenderDTO)
def get_resume_detail(resume_id: int, db: Session = Depends(get_db)) -> ResumeRenderDTO:
    """API-11：获取指定简历详情（含局部覆写合并结果）。"""
    return ResumeService(db).build_render_dto(resume_id)


@router.put("/resumes/{resume_id}", response_model=ResumeRenderDTO)
def update_resume(
    resume_id: int, payload: ResumeUpdatePayload, db: Session = Depends(get_db)
) -> ResumeRenderDTO:
    """API-12：更新简历标题、岗位分类、模板或主题配置。"""
    return ResumeService(db).update_resume_meta(
        resume_id=resume_id,
        title=payload.title,
        job_category=payload.job_category,
        template_id=payload.template_id,
        theme_config=payload.theme_config,
    )


@router.post(
    "/resumes/{resume_id}/duplicate",
    response_model=ResumeRenderDTO,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_resume(
    resume_id: int,
    payload: ResumeDuplicatePayload | None = None,
    db: Session = Depends(get_db),
) -> ResumeRenderDTO:
    """API-13：一键深拷贝克隆简历版本。"""
    service = ResumeService(db)
    cloned = service.duplicate_resume(
        resume_id=resume_id,
        new_title=payload.title if payload else None,
        job_category=payload.job_category if payload else None,
    )
    return service.build_render_dto(cloned.id)


@router.delete("/resumes/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, db: Session = Depends(get_db)) -> Response:
    """API-14：删除简历版本（不影响经历母库）。"""
    ResumeService(db).delete_resume(resume_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/resumes/{resume_id}/items", response_model=ResumeRenderDTO)
def save_resume_items(
    resume_id: int, payload: ResumeItemsSavePayload, db: Session = Depends(get_db)
) -> ResumeRenderDTO:
    """API-15：原子事务保存拖拽后的板块顺序、条目顺序与局部覆写。"""
    return ResumeService(db).replace_items_atomic(resume_id, payload)


@router.delete(
    "/resumes/{resume_id}/items/{experience_id}/override",
    response_model=ResumeRenderDTO,
)
def reset_resume_item_override(
    resume_id: int, experience_id: int, db: Session = Depends(get_db)
) -> ResumeRenderDTO:
    """API-15b：清空单版本局部覆写并恢复继承母库内容（FR-12）。"""
    return ResumeService(db).reset_item_override(resume_id, experience_id)


class RulePackImportPayload(BaseModel):
    """社区正则规则包批量导入入参 DTO。"""

    rules: list[CustomRedactionRuleDTO] = Field(min_length=1, max_length=100)


@router.get("/redaction-rules", response_model=list[RedactionRuleOut])
def list_redaction_rules(
    enabled_only: bool = False, db: Session = Depends(get_db)
) -> list[RedactionRuleOut]:
    """API-16：获取自定义脱敏规则词典列表。"""
    return RedactionRuleService(db).list_rules(enabled_only=enabled_only)


@router.post(
    "/redaction-rules",
    response_model=RedactionRuleOut,
    status_code=status.HTTP_201_CREATED,
)
def create_redaction_rule(
    payload: CustomRedactionRuleDTO, db: Session = Depends(get_db)
) -> RedactionRuleOut:
    """API-17：新增单条自定义脱敏规则。"""
    return RedactionRuleService(db).create_rule(payload)


@router.post(
    "/redaction-rules/import",
    response_model=RulePackImportResult,
    status_code=status.HTTP_201_CREATED,
)
def import_redaction_rule_pack(
    payload: RulePackImportPayload, db: Session = Depends(get_db)
) -> RulePackImportResult:
    """API-18：批量导入社区共享正则规则包 JSON。"""
    return RedactionRuleService(db).import_rule_pack(payload.rules)


@router.put("/redaction-rules/{rule_id}", response_model=RedactionRuleOut)
def update_redaction_rule(
    rule_id: int, payload: CustomRedactionRuleDTO, db: Session = Depends(get_db)
) -> RedactionRuleOut:
    """API-19a：更新或启停指定脱敏规则。"""
    return RedactionRuleService(db).update_rule(rule_id, payload)


@router.delete("/redaction-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_redaction_rule(rule_id: int, db: Session = Depends(get_db)) -> Response:
    """API-19b：删除指定脱敏规则。"""
    RedactionRuleService(db).delete_rule(rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/backup/export")
def export_backup(db: Session = Depends(get_db)) -> dict:
    """API-20：导出整库 JSON 备份快照（基础信息、经历母库、简历版本与脱敏词典）。"""
    profile = ProfileService(db).get_profile().model_dump()
    experiences = [item.model_dump() for item in ExperienceService(db).list_experiences()]
    resume_svc = ResumeService(db)
    resumes = [
        resume_svc.build_render_dto(r["id"]).model_dump() for r in resume_svc.list_resumes()
    ]
    rules = [r.model_dump() for r in RedactionRuleService(db).list_rules()]
    return {
        "schema_version": "1.0",
        "profile": profile,
        "experiences": experiences,
        "resumes": resumes,
        "redaction_rules": rules,
    }


@router.post("/seed-demo", status_code=status.HTTP_201_CREATED)
def seed_demo_data(db: Session = Depends(get_db)) -> dict[str, int]:
    """一键装载答辩演示数据（幂等：若已有经历则仅返回现有统计）。"""
    exp_svc = ExperienceService(db)
    res_svc = ResumeService(db)
    if exp_svc.list_experiences():
        return {
            "experiences": len(exp_svc.list_experiences()),
            "resumes": len(res_svc.list_resumes()),
        }

    ProfileService(db).update_profile(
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

    e_edu = exp_svc.create_experience(
        ExperienceCreate(
            category=ExperienceCategory.EDUCATION,
            title="网络空间安全（本科）",
            organization="暨南大学",
            role="GPA 3.88 / 4.0（前 10%）",
            start_date="2024-09",
            is_current=True,
            content_md="- 主修课程：软件工程、密码学原理、操作系统、计算机网络、Web 安全。\n"
            "- 连续两年获得校级一等奖学金及优秀学生干部称号。",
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
                "- **后端开发**：Python (FastAPI / SQLAlchemy / Pytest)、RESTful API、SQLite。\n"
                "- **前端开发**：Vue 3、TypeScript、Tailwind CSS、Vite、Vitest。\n"
                "- **安全与工程**：Web 安全防护、正则脱敏管道、Git Flow 分支协作与 CI/CD。"
            ),
            tags=["Python", "TypeScript", "Git"],
        )
    )

    r_sec = res_svc.create_resume(
        ResumeCreate(title="2026秋招-安全研发", job_category="安全研发", template_id="modern")
    )
    res_svc.replace_items_atomic(
        r_sec.id,
        ResumeItemsSavePayload(
            items=[
                ResumeItemUpsert(experience_id=e_edu.id, sort_order=0),
                ResumeItemUpsert(experience_id=e_intern.id, sort_order=1),
                ResumeItemUpsert(
                    experience_id=e_proj1.id,
                    sort_order=2,
                    override_title="Resume Workbench（聚焦纯本地零外发 PII 脱敏沙箱）",
                    override_content_md=(
                        "- 设计纯前端三阶段隐私脱敏管道与零残留审计算法，杜绝向外部 AI 泄露隐私。\n"
                        "- 支持用户自装社区脱敏正则包，去管理员化架构满足本地优先安全原则。"
                    ),
                ),
                ResumeItemUpsert(experience_id=e_proj2.id, sort_order=3),
                ResumeItemUpsert(experience_id=e_award.id, sort_order=4),
                ResumeItemUpsert(experience_id=e_skill.id, sort_order=5),
            ]
        ),
    )

    r_be = res_svc.create_resume(
        ResumeCreate(title="2026秋招-后端开发", job_category="后端开发", template_id="classic")
    )
    res_svc.replace_items_atomic(
        r_be.id,
        ResumeItemsSavePayload(
            items=[
                ResumeItemUpsert(experience_id=e_edu.id, sort_order=0),
                ResumeItemUpsert(experience_id=e_intern.id, sort_order=1),
                ResumeItemUpsert(experience_id=e_proj1.id, sort_order=2),
                ResumeItemUpsert(experience_id=e_skill.id, sort_order=3),
            ]
        ),
    )

    RedactionRuleService(db).import_rule_pack(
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

    return {"experiences": 6, "resumes": 2}
