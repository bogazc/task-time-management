from decimal import Decimal

from sqlalchemy import (
    Boolean,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(
            "system_role IN ('ADMIN','PM','DEVELOPER','ANALYST','TESTER')",
            name="ck_employees_system_role",
        ),
        CheckConstraint("hourly_rate >= 0", name="ck_employees_hourly_rate"),
    )

    employee_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50), nullable=False)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False)
    email: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    system_role: Mapped[str] = mapped_column(String(30), nullable=False)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    auth_version: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    skills: Mapped[list["EmployeeSkill"]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )


class Technology(Base):
    __tablename__ = "technologies"
    __table_args__ = (
        CheckConstraint(
            "category IN ('BACKEND','FRONTEND','DATABASE','DEVOPS','TESTING','COMMUNICATION')",
            name="ck_technologies_category",
        ),
    )

    technology_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    recommendation_guidelines: Mapped[str | None] = mapped_column(Text)
    employee_skills: Mapped[list["EmployeeSkill"]] = relationship(
        back_populates="technology",
    )


class EmployeeSkill(Base):
    __tablename__ = "employee_skills"
    __table_args__ = (
        CheckConstraint(
            "proficiency_level BETWEEN 1 AND 5",
            name="ck_employee_skills_proficiency_level",
        ),
    )

    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.employee_id", ondelete="CASCADE"),
        primary_key=True,
    )
    technology_id: Mapped[int] = mapped_column(
        ForeignKey("technologies.technology_id", ondelete="CASCADE"),
        primary_key=True,
    )
    proficiency_level: Mapped[int] = mapped_column(Integer, nullable=False)
    employee: Mapped["Employee"] = relationship(back_populates="skills")
    technology: Mapped["Technology"] = relationship(back_populates="employee_skills")
