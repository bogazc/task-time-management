from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Identity, Integer, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('BACKLOG','TODO','IN_PROGRESS','REVIEW','DONE')",
            name="ck_tasks_status",
        ),
        CheckConstraint("estimated_hours >= 0", name="ck_tasks_estimated_hours"),
        CheckConstraint(
            "parent_task_id IS NULL OR parent_task_id <> task_id",
            name="ck_tasks_parent_not_self",
        ),
    )

    task_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.task_id", ondelete="CASCADE"),
    )
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.employee_id"))
    required_technology_id: Mapped[int | None] = mapped_column(
        ForeignKey("technologies.technology_id"),
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="BACKLOG",
        server_default=text("'BACKLOG'"),
    )
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)


class TimeLog(Base):
    __tablename__ = "time_logs"
    __table_args__ = (
        CheckConstraint(
            "hours_spent > 0 AND hours_spent <= 24",
            name="ck_time_logs_hours_spent",
        ),
    )

    time_log_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.task_id", ondelete="CASCADE"),
        nullable=False,
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.employee_id"),
        nullable=False,
    )
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    hours_spent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    work_description: Mapped[str] = mapped_column(Text, nullable=False)
