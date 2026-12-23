"""FastAPI 应用入口与全局异常映射模块。"""

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.database import create_db_engine, create_session_factory, init_db
from app.core.exceptions import DuplicateItemError, EntityNotFoundError, ValidationDomainError
from app.routers.api import router as api_router
from app.routers.job_api import job_router

ALLOWED_CORS_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


def create_app(database_url: str | None = None) -> FastAPI:
    """应用工厂函数：支持按环境或集成测试注入不同数据库连接串。"""
    app = FastAPI(
        title="Resume Workbench API",
        description="面向多岗位定制与本地隐私脱敏的可交互式个人简历工作台后端服务",
        version="1.2.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    engine = create_db_engine(database_url)
    init_db(engine)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    @app.exception_handler(EntityNotFoundError)
    async def handle_not_found(_request: Request, exc: EntityNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(DuplicateItemError)
    async def handle_duplicate(_request: Request, exc: DuplicateItemError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ValidationDomainError)
    async def handle_validation(_request: Request, exc: ValidationDomainError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc)},
        )

    app.include_router(api_router)
    app.include_router(job_router)
    return app


app = create_app()
