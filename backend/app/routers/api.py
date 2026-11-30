"""核心 RESTful API 路由层（对应实验 4 REST 接口契约）。"""

from collections.abc import Generator
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.schemas.dto import (
    ExperienceCategory,
    ExperienceCreate,
    ExperienceOut,
    ExperienceUpdate,
    ResumeCreate,
    ResumeItemsSavePayload,
    ResumeRenderDTO,
)
from app.services.experience_service import ExperienceService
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
