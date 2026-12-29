from decimal import Decimal
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Identity, Integer, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "start_date <= deadline",
            name="ck_projects_start_date_before_deadline",
        ),
        CheckConstraint(
            "complexity_level IN ('LOW','MEDIUM','HIGH','ENTERPRISE')",
            name="ck_projects_complexity_level",
        ),
        CheckConstraint(
            "estimated_hours >= 0",
            name="ck_projects_estimated_hours",
        ),
        CheckConstraint(
            "status IN ('PLANNING','IN_PROGRESS','ON_HOLD','COMPLETED')",
            name="ck_projects_status",
        ),
    )

    project_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"), nullable=False)
    manager_id: Mapped[int] = mapped_column(ForeignKey("employees.employee_id"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    complexity_level: Mapped[str] = mapped_column(String(20), nullable=False)
    estimated_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="PLANNING",
        server_default=text("'PLANNING'"),
    )


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (
        CheckConstraint(
            "project_role IN ('TECH_LEAD','BACKEND_DEV','FRONTEND_DEV','QA_TESTER','ANALYST')",
            name="ck_project_members_role",
        ),
        CheckConstraint(
            "allocation_percentage BETWEEN 1 AND 100",
            name="ck_project_members_allocation_percentage",
        ),
    )

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        primary_key=True,
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.employee_id", ondelete="CASCADE"),
        primary_key=True,
    )
    project_role: Mapped[str] = mapped_column(String(50), nullable=False)
    allocation_percentage: Mapped[int] = mapped_column(Integer, nullable=False)


class ProjectTechRecommendation(Base):
    __tablename__ = "project_tech_recommendations"

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        primary_key=True,
    )
    technology_id: Mapped[int] = mapped_column(
        ForeignKey("technologies.technology_id", ondelete="CASCADE"),
        primary_key=True,
    )
    architect_notes: Mapped[str | None] = mapped_column(Text)
    reference_url: Mapped[str | None] = mapped_column(String(500))
