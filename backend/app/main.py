from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.core.config import settings
from app.db.database import engine, init_db
from app.db.seeds.technologies import ensure_technology_catalog
from app.routers.auth import router as auth_router
from app.routers.clients import interactions_router, router as clients_router
from app.routers.employees import router as employees_router
from app.routers.meetings import router as meetings_router
from app.routers.projects import (
    me_projects_router,
    router as projects_router,
)
from app.routers.reports import router as reports_router
from app.routers.scheduling import router as scheduling_router
from app.routers.subtasks import router as subtasks_router
from app.routers.tasks import router as tasks_router
from app.routers.time_logs import router as time_logs_router
from app.routers.technologies import router as technologies_router
from app.services.bootstrap import ensure_bootstrap_admin


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        settings.jwt_signing_key
        await init_db()
        await ensure_technology_catalog()
        await ensure_bootstrap_admin()
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(clients_router)
app.include_router(interactions_router)
app.include_router(employees_router)
app.include_router(meetings_router)
app.include_router(projects_router)
app.include_router(me_projects_router)
app.include_router(reports_router)
app.include_router(scheduling_router)
app.include_router(tasks_router)
app.include_router(subtasks_router)
app.include_router(time_logs_router)
app.include_router(technologies_router)
