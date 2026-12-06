from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.auth_tokens import RefreshToken
from app.models.employees import Employee
from app.schemas.auth import (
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


def _store_refresh_token(
    session: AsyncSession,
    employee_id: int,
    tokens: IssuedTokens,
) -> None:
    session.add(
        RefreshToken(
            token_hash=tokens.refresh_token_hash,
            family_id=tokens.family_id,
            employee_id=employee_id,
            expires_at=tokens.refresh_expires_at,
        )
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

    employee = await session.get(Employee, employee_id)
    if employee is None:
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


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    employee = await session.scalar(
        select(Employee).where(Employee.email == str(payload.email))
    )
    if employee is None:
        raise _unauthorized()

    password_valid, replacement_hash = verify_password(
        payload.password.get_secret_value(),
        employee.password_hash,
    )
    if not password_valid:
        raise _unauthorized()
    if replacement_hash is not None:
        employee.password_hash = replacement_hash

    tokens = issue_tokens(employee.employee_id)
    _store_refresh_token(session, employee.employee_id, tokens)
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

    token_record = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update()
    )
    if (
        token_record is None
        or token_record.employee_id != employee_id
        or token_record.family_id != family_id
    ):
        raise _unauthorized()

    now = datetime.now(timezone.utc)
    if token_record.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == token_record.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await session.commit()
        raise _unauthorized()

    if token_record.expires_at <= now:
        token_record.revoked_at = now
        await session.commit()
        raise _unauthorized()

    employee = await session.get(Employee, employee_id)
    if employee is None:
        token_record.revoked_at = now
        await session.commit()
        raise _unauthorized()

    token_record.revoked_at = now
    tokens = issue_tokens(employee_id, family_id=token_record.family_id)
    _store_refresh_token(session, employee_id, tokens)
    await session.commit()
    return _token_response(tokens)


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
    employee = Employee(
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=str(payload.email),
        password_hash=hash_password(payload.password.get_secret_value()),
        system_role=payload.system_role,
        hourly_rate=payload.hourly_rate,
    )
    session.add(employee)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists or the data violates a database constraint",
        ) from error

    return EmployeeResponse.model_validate(employee)
