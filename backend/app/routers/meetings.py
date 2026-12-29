from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.models.meetings import ScheduledMeeting
from app.routers.auth import require_admin_or_pm
from app.schemas.meetings import (
    ScheduledMeetingCreateRequest,
    ScheduledMeetingResponse,
    ScheduledMeetingUpdateRequest,
)
from app.services import meetings as meeting_service
from app.services.meetings import (
    MeetingConflictError,
    MeetingNotFoundError,
    MeetingServiceError,
    MeetingValidationError,
)


router = APIRouter(prefix="/meetings", tags=["meetings"])


def _to_http_error(error: MeetingServiceError) -> HTTPException:
    if isinstance(error, MeetingNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, MeetingValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    if isinstance(error, MeetingConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )
    raise error


def _response(
    meeting: ScheduledMeeting,
    employee_ids: list[int],
) -> ScheduledMeetingResponse:
    return ScheduledMeetingResponse(
        meeting_id=meeting.meeting_id,
        title=meeting.title,
        starts_at=meeting.starts_at,
        ends_at=meeting.ends_at,
        employee_ids=employee_ids,
    )


@router.get("", response_model=list[ScheduledMeetingResponse])
async def list_scheduled_meetings(
    period_start: AwareDatetime | None = Query(
        default=None,
        alias="from",
        description="Inclusive start of the ISO-8601 date-time range",
    ),
    period_end: AwareDatetime | None = Query(
        default=None,
        alias="to",
        description="Exclusive end of the ISO-8601 date-time range",
    ),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ScheduledMeetingResponse]:
    try:
        meetings = await meeting_service.list_scheduled_meetings(
            session,
            starts_at_from=period_start,
            starts_at_before=period_end,
            limit=limit,
            offset=offset,
        )
    except MeetingServiceError as error:
        raise _to_http_error(error) from error
    return [_response(meeting, employee_ids) for meeting, employee_ids in meetings]


@router.post(
    "",
    response_model=ScheduledMeetingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_scheduled_meeting(
    payload: ScheduledMeetingCreateRequest,
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ScheduledMeetingResponse:
    try:
        meeting, employee_ids = await meeting_service.create_scheduled_meeting(
            session,
            payload,
        )
    except MeetingServiceError as error:
        raise _to_http_error(error) from error
    return _response(meeting, employee_ids)


@router.get("/{meeting_id}", response_model=ScheduledMeetingResponse)
async def get_scheduled_meeting(
    meeting_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ScheduledMeetingResponse:
    try:
        meeting, employee_ids = await meeting_service.get_scheduled_meeting(
            session,
            meeting_id,
        )
    except MeetingServiceError as error:
        raise _to_http_error(error) from error
    return _response(meeting, employee_ids)


@router.patch("/{meeting_id}", response_model=ScheduledMeetingResponse)
async def update_scheduled_meeting(
    payload: ScheduledMeetingUpdateRequest,
    meeting_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ScheduledMeetingResponse:
    try:
        meeting, employee_ids = await meeting_service.update_scheduled_meeting(
            session,
            meeting_id,
            payload,
        )
    except MeetingServiceError as error:
        raise _to_http_error(error) from error
    return _response(meeting, employee_ids)


@router.delete(
    "/{meeting_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_scheduled_meeting(
    meeting_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    try:
        await meeting_service.delete_scheduled_meeting(session, meeting_id)
    except MeetingServiceError as error:
        raise _to_http_error(error) from error
