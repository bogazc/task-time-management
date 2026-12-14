from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth_tokens import RefreshToken


def add_refresh_token(
    session: AsyncSession,
    *,
    token_hash: str,
    family_id: str,
    employee_id: int,
    expires_at: datetime,
) -> None:
    session.add(
        RefreshToken(
            token_hash=token_hash,
            family_id=family_id,
            employee_id=employee_id,
            expires_at=expires_at,
        )
    )


async def get_refresh_token_for_update(
    session: AsyncSession,
    token_hash: str,
) -> RefreshToken | None:
    return await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )


async def has_active_refresh_token_family(
    session: AsyncSession,
    family_id: str,
    now: datetime,
) -> bool:
    active_token_hash = await session.scalar(
        select(RefreshToken.token_hash)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .limit(1)
    )
    return active_token_hash is not None


async def revoke_refresh_token_family(
    session: AsyncSession,
    family_id: str,
    revoked_at: datetime,
) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )


async def revoke_employee_refresh_tokens(
    session: AsyncSession,
    employee_id: int,
    revoked_at: datetime,
) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.employee_id == employee_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )


def mark_refresh_token_revoked(
    token: RefreshToken,
    revoked_at: datetime,
) -> None:
    token.revoked_at = revoked_at
