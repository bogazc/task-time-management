from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint(
            "task_id",
            "project_id",
            name="uq_tasks_task_id_project_id",
        ),
        ForeignKeyConstraint(
            ["parent_task_id", "project_id"],
            ["tasks.task_id", "tasks.project_id"],
            ondelete="CASCADE",
            name="fk_tasks_parent_same_project",
        ),
        CheckConstraint(
            "status IN ('BACKLOG','TODO','IN_PROGRESS','REVIEW','DONE')",
            name="ck_tasks_status",
        ),
        CheckConstraint("estimated_hours >= 0", name="ck_tasks_estimated_hours"),
        CheckConstraint(
            "start_date <= deadline",
            name="ck_tasks_start_date_before_deadline",
        ),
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
    parent_task_id: Mapped[int | None] = mapped_column(Integer)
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
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)


class TaskAssignment(Base):
    __tablename__ = "task_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "project_id"],
            ["tasks.task_id", "tasks.project_id"],
            ondelete="CASCADE",
            name="fk_task_assignments_task_project",
        ),
        ForeignKeyConstraint(
            ["project_id", "employee_id"],
            ["project_members.project_id", "project_members.employee_id"],
            ondelete="CASCADE",
            name="fk_task_assignments_project_member",
        ),
    )

    task_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(Integer, primary_key=True)


class TaskScheduleBlock(Base):
    __tablename__ = "task_schedule_blocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "project_id", "employee_id"],
            [
                "task_assignments.task_id",
                "task_assignments.project_id",
                "task_assignments.employee_id",
            ],
            ondelete="CASCADE",
            name="fk_task_schedule_blocks_assignment",
        ),
        CheckConstraint(
            "starts_at < ends_at",
            name="ck_task_schedule_blocks_start_before_end",
        ),
    )

    schedule_block_id: Mapped[int] = mapped_column(
        Integer,
        Identity(always=True),
        primary_key=True,
    )
    task_id: Mapped[int] = mapped_column(Integer, nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    employee_id: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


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
