from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import employees as employee_crud
from app.crud import refresh_tokens as refresh_token_crud
from app.crud import technologies as technology_crud
from app.db.database import get_db
from app.models.employees import Employee
from app.schemas.auth import (
    ChangePasswordRequest,
    CurrentEmployeeResponse,
    EmployeeResponse,
    LoginRequest,
    RefreshRequest,
    RegisterEmployeeRequest,
    TokenResponse,
)
from app.services.auth import (
    IssuedTokens,
    decode_token,
    hash_password,
    hash_refresh_token,
    issue_tokens,
    verify_password,
)


router = APIRouter(prefix="/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)
WORKER_ROLES = frozenset({"DEVELOPER", "ANALYST", "TESTER"})


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _token_response(tokens: IssuedTokens) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


async def get_current_employee(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> Employee:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        claims = decode_token(credentials.credentials)
    except jwt.PyJWTError as error:
        raise _unauthorized() from error

    if claims.get("token_type") != "access":
        raise _unauthorized()
    try:
        employee_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError) as error:
        raise _unauthorized() from error

    family_id = claims.get("family_id")
    if not isinstance(family_id, str) or not family_id:
        raise _unauthorized()

    employee = await employee_crud.get_employee_by_id(session, employee_id)
    if (
        employee is None
        or not employee.is_active
        or claims.get("auth_version", 0) != employee.auth_version
    ):
        raise _unauthorized()
    if not await refresh_token_crud.has_active_refresh_token_family(
        session,
        family_id,
        datetime.now(timezone.utc),
    ):
        raise _unauthorized()
    return employee


async def require_admin(
    employee: Employee = Depends(get_current_employee),
) -> Employee:
    if employee.system_role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required",
        )
    return employee


async def require_admin_or_pm(
    employee: Employee = Depends(get_current_employee),
) -> Employee:
    if employee.system_role not in {"ADMIN", "PM"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator or project manager privileges are required",
        )
    return employee


async def require_admin_pm_or_analyst(
    employee: Employee = Depends(get_current_employee),
) -> Employee:
    if employee.system_role not in {"ADMIN", "PM", "ANALYST"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator, project manager, or analyst privileges are required",
        )
    return employee


async def require_admin_pm_analyst_or_developer(
    employee: Employee = Depends(get_current_employee),
) -> Employee:
    if employee.system_role not in {"ADMIN", "PM", "ANALYST", "DEVELOPER"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator, project manager, analyst, or developer privileges are required",
        )
    return employee


async def require_worker(
    employee: Employee = Depends(get_current_employee),
) -> Employee:
    if employee.system_role not in WORKER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee privileges are required",
        )
    return employee


@router.get("/me", response_model=CurrentEmployeeResponse)
async def get_me(
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> CurrentEmployeeResponse:
    employee_with_skills = await employee_crud.get_employee_by_id_with_skills(
        session,
        employee.employee_id,
    )
    if employee_with_skills is None:
        raise _unauthorized()
    return CurrentEmployeeResponse.model_validate(employee_with_skills)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    employee = await employee_crud.get_employee_by_email(
        session,
        str(payload.email),
    )
    if employee is None:
        raise _unauthorized()

    password_valid, replacement_hash = verify_password(
        payload.password.get_secret_value(),
        employee.password_hash,
    )
    if not password_valid:
        raise _unauthorized()
    if not employee.is_active:
        raise _unauthorized()
    if replacement_hash is not None:
        employee_crud.update_employee_password_hash(employee, replacement_hash)

    tokens = issue_tokens(
        employee.employee_id,
        auth_version=employee.auth_version,
    )
    refresh_token_crud.add_refresh_token(
        session,
        token_hash=tokens.refresh_token_hash,
        family_id=tokens.family_id,
        employee_id=employee.employee_id,
        expires_at=tokens.refresh_expires_at,
    )
    await session.commit()
    return _token_response(tokens)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    raw_token = payload.refresh_token.get_secret_value()
    try:
        claims = decode_token(raw_token)
    except jwt.PyJWTError as error:
        raise _unauthorized() from error

    if claims.get("token_type") != "refresh":
        raise _unauthorized()
    try:
        employee_id = int(claims["sub"])
        family_id = str(claims["family_id"])
    except (KeyError, TypeError, ValueError) as error:
        raise _unauthorized() from error

    token_record = await refresh_token_crud.get_refresh_token_for_update(
        session,
        hash_refresh_token(raw_token),
    )
    if (
        token_record is None
        or token_record.employee_id != employee_id
        or token_record.family_id != family_id
    ):
        raise _unauthorized()

    now = datetime.now(timezone.utc)
    if token_record.revoked_at is not None:
        await refresh_token_crud.revoke_refresh_token_family(
            session,
            token_record.family_id,
            now,
        )
        await session.commit()
        raise _unauthorized()

    if token_record.expires_at <= now:
        refresh_token_crud.mark_refresh_token_revoked(token_record, now)
        await session.commit()
        raise _unauthorized()

    employee = await employee_crud.get_employee_by_id(session, employee_id)
    if (
        employee is None
        or not employee.is_active
        or claims.get("auth_version", 0) != employee.auth_version
    ):
        await refresh_token_crud.revoke_employee_refresh_tokens(
            session,
            employee_id,
            now,
        )
        await session.commit()
        raise _unauthorized()

    refresh_token_crud.mark_refresh_token_revoked(token_record, now)
    tokens = issue_tokens(
        employee_id,
        family_id=token_record.family_id,
        auth_version=employee.auth_version,
    )
    refresh_token_crud.add_refresh_token(
        session,
        token_hash=tokens.refresh_token_hash,
        family_id=tokens.family_id,
        employee_id=employee_id,
        expires_at=tokens.refresh_expires_at,
    )
    await session.commit()
    return _token_response(tokens)


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    payload: ChangePasswordRequest,
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    password_valid, _ = verify_password(
        payload.current_password.get_secret_value(),
        employee.password_hash,
    )
    if not password_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    now = datetime.now(timezone.utc)
    employee_crud.update_employee_password_hash(
        employee,
        hash_password(payload.new_password.get_secret_value()),
    )
    employee.auth_version += 1
    await refresh_token_crud.revoke_employee_refresh_tokens(
        session,
        employee.employee_id,
        now,
    )
    tokens = issue_tokens(
        employee.employee_id,
        auth_version=employee.auth_version,
    )
    refresh_token_crud.add_refresh_token(
        session,
        token_hash=tokens.refresh_token_hash,
        family_id=tokens.family_id,
        employee_id=employee.employee_id,
        expires_at=tokens.refresh_expires_at,
    )
    await session.commit()
    return _token_response(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> None:
    raw_token = payload.refresh_token.get_secret_value()
    try:
        claims = decode_token(raw_token)
    except jwt.PyJWTError as error:
        raise _unauthorized() from error

    if claims.get("token_type") != "refresh":
        raise _unauthorized()
    try:
        employee_id = int(claims["sub"])
        family_id = str(claims["family_id"])
    except (KeyError, TypeError, ValueError) as error:
        raise _unauthorized() from error

    token_record = await refresh_token_crud.get_refresh_token_for_update(
        session,
        hash_refresh_token(raw_token),
    )
    if (
        token_record is None
        or token_record.employee_id != employee_id
        or token_record.family_id != family_id
    ):
        raise _unauthorized()

    await refresh_token_crud.revoke_refresh_token_family(
        session,
        family_id,
        datetime.now(timezone.utc),
    )
    await session.commit()


@router.post(
    "/register",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_employee(
    payload: RegisterEmployeeRequest,
    _: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> EmployeeResponse:
    technology_ids = {skill.technology_id for skill in payload.skills}
    technologies = await technology_crud.get_technologies_by_ids(
        session,
        technology_ids,
    )
    technologies_by_id = {
        technology.technology_id: technology for technology in technologies
    }
    if len(technologies_by_id) != len(technology_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more technology IDs do not exist",
        )

    employee = employee_crud.create_employee(
        session,
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=str(payload.email),
        password_hash=hash_password(payload.password.get_secret_value()),
        system_role=payload.system_role,
        hourly_rate=payload.hourly_rate,
    )
    employee_crud.assign_employee_skills(
        employee,
        [
            (
                technologies_by_id[skill.technology_id],
                skill.proficiency_level,
            )
            for skill in payload.skills
        ],
    )

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists or the data violates a database constraint",
        ) from error

    employee_with_skills = await employee_crud.get_employee_by_id_with_skills(
        session,
        employee.employee_id,
    )
    if employee_with_skills is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The created employee could not be loaded",
        )
    return EmployeeResponse.model_validate(employee_with_skills)
