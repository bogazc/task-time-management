from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.technologies import list_technologies
from app.routers.auth import require_admin_or_pm
from app.db.database import get_db
from app.models.employees import Employee
from app.schemas.auth import TechnologyResponse


router = APIRouter(tags=["technologies"])


@router.get("/technologies", response_model=list[TechnologyResponse])
async def get_technologies(
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[TechnologyResponse]:
    return [
        TechnologyResponse.model_validate(technology)
        for technology in await list_technologies(session)
    ]
