import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings


password_hasher = PasswordHash((Argon2Hasher(), BcryptHasher()))


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    refresh_token_hash: str
    family_id: str
    refresh_expires_at: datetime
    expires_in: int


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    return password_hasher.verify_and_update(password, password_hash)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        settings.jwt_signing_key,
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
        options={
            "require": ["exp", "iat", "iss", "sub", "jti", "token_type"],
        },
    )


def issue_tokens(
    employee_id: int,
    family_id: str | None = None,
    auth_version: int = 0,
) -> IssuedTokens:
    now = datetime.now(timezone.utc)
    access_expires_at = now + timedelta(minutes=settings.access_token_minutes)
    refresh_expires_at = now + timedelta(days=settings.refresh_token_days)
    refresh_family_id = family_id or uuid4().hex

    access_token = jwt.encode(
        {
            "sub": str(employee_id),
            "token_type": "access",
            "jti": token_urlsafe(32),
            "family_id": refresh_family_id,
            "auth_version": auth_version,
            "iat": now,
            "exp": access_expires_at,
            "iss": settings.jwt_issuer,
        },
        settings.jwt_signing_key,
        algorithm=settings.jwt_algorithm,
    )
    refresh_token = jwt.encode(
        {
            "sub": str(employee_id),
            "token_type": "refresh",
            "jti": token_urlsafe(32),
            "family_id": refresh_family_id,
            "auth_version": auth_version,
            "iat": now,
            "exp": refresh_expires_at,
            "iss": settings.jwt_issuer,
        },
        settings.jwt_signing_key,
        algorithm=settings.jwt_algorithm,
    )

    return IssuedTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        refresh_token_hash=hash_refresh_token(refresh_token),
        family_id=refresh_family_id,
        refresh_expires_at=refresh_expires_at,
        expires_in=int((access_expires_at - now).total_seconds()),
    )
