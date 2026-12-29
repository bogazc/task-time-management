from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.crud import technologies as technology_crud
from app.db.database import get_db
from app.models.employees import Employee, EmployeeSkill
from app.models.projects import ProjectTechRecommendation
from app.models.tasks import Task
from app.routers.auth import get_current_employee, require_admin_or_pm
from app.schemas.auth import (
    TechnologyCreateRequest,
    TechnologyResponse,
    TechnologyUpdateRequest,
)


router = APIRouter(tags=["technologies"])


@router.get("/technologies", response_model=list[TechnologyResponse])
async def get_technologies(
    _: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[TechnologyResponse]:
    return [
        TechnologyResponse.model_validate(technology)
        for technology in await technology_crud.list_technologies(session)
    ]


@router.post(
    "/technologies",
    response_model=TechnologyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_technology(
    payload: TechnologyCreateRequest,
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TechnologyResponse:
    technology = technology_crud.create_technology(
        session,
        name=payload.name,
        category=payload.category,
        recommendation_guidelines=payload.recommendation_guidelines,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A technology with this name already exists",
        ) from error

    return TechnologyResponse.model_validate(technology)


@router.patch(
    "/technologies/{technology_id}",
    response_model=TechnologyResponse,
)
async def update_technology(
    payload: TechnologyUpdateRequest,
    technology_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TechnologyResponse:
    technology = await technology_crud.get_technology(session, technology_id)
    if technology is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Technology not found",
        )

    technology_crud.update_technology(
        technology,
        payload.model_dump(exclude_unset=True),
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A technology with this name already exists",
        ) from error

    return TechnologyResponse.model_validate(technology)


@router.delete(
    "/technologies/{technology_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_technology(
    technology_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    technology = await technology_crud.get_technology(session, technology_id)
    if technology is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Technology not found",
        )

    in_use = (
        await session.scalar(
            select(EmployeeSkill.technology_id)
            .where(EmployeeSkill.technology_id == technology_id)
            .limit(1)
        )
        is not None
        or await session.scalar(
            select(ProjectTechRecommendation.technology_id)
            .where(ProjectTechRecommendation.technology_id == technology_id)
            .limit(1)
        )
        is not None
        or await session.scalar(
            select(Task.task_id)
            .where(Task.required_technology_id == technology_id)
            .limit(1)
        )
        is not None
    )
    if in_use:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Technology cannot be deleted while it is in use",
        )

    await session.delete(technology)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Technology cannot be deleted while it is in use",
        ) from error
