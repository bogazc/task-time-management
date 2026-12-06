from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.models.employees import Employee
from app.services.auth import hash_password


async def ensure_bootstrap_admin() -> None:
    async with AsyncSessionLocal() as session:
        existing_admin = await session.scalar(
            select(Employee.employee_id)
            .where(Employee.system_role == "ADMIN")
            .limit(1)
        )
        if existing_admin is not None:
            return

        email = settings.bootstrap_admin_email
        existing_employee = await session.scalar(
            select(Employee.employee_id).where(Employee.email == email)
        )
        if existing_employee is not None:
            raise RuntimeError(
                "The configured bootstrap admin email belongs to a non-admin employee"
            )

        password = settings.bootstrap_admin_password
        if not 12 <= len(password) <= 128:
            raise RuntimeError(
                "The bootstrap admin password must contain between 12 and 128 characters"
            )

        session.add(
            Employee(
                first_name="Admin",
                last_name="TaskTime",
                email=email,
                password_hash=hash_password(password),
                system_role="ADMIN",
                hourly_rate=Decimal("0.00"),
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing_admin = await session.scalar(
                select(Employee.employee_id)
                .where(Employee.system_role == "ADMIN")
                .limit(1)
            )
            if existing_admin is None:
                raise
