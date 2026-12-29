from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


client_interaction_clients = Table(
    "client_interaction_clients",
    Base.metadata,
    Column(
        "interaction_id",
        ForeignKey("client_interactions.interaction_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "client_id",
        ForeignKey("clients.client_id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

client_interaction_participants = Table(
    "client_interaction_participants",
    Base.metadata,
    Column(
        "interaction_id",
        ForeignKey("client_interactions.interaction_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "employee_id",
        ForeignKey("employees.employee_id"),
        primary_key=True,
    ),
)


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = (
        CheckConstraint(
            "status IN ('LEAD','ACTIVE','INACTIVE')",
            name="ck_clients_status",
        ),
    )

    client_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    company_name: Mapped[str] = mapped_column(String(150), nullable=False)
    contact_person: Mapped[str] = mapped_column(String(100), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="LEAD",
        server_default=text("'LEAD'"),
    )
    interactions: Mapped[list["ClientInteraction"]] = relationship(
        secondary=client_interaction_clients,
        back_populates="clients",
    )


class ClientInteraction(Base):
    __tablename__ = "client_interactions"
    __table_args__ = (
        CheckConstraint(
            "interaction_type IN ('MEETING','EMAIL','PHONE','CHANGE_REQUEST')",
            name="ck_client_interactions_type",
        ),
    )

    interaction_id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    created_by_employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.employee_id"),
        nullable=False,
    )
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.project_id", ondelete="SET NULL"),
        nullable=True,
    )
    interaction_type: Mapped[str] = mapped_column(String(30), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    interaction_date: Mapped[datetime] = mapped_column(
        DateTime(),
        nullable=False,
        server_default=func.now(),
    )
    created_by: Mapped["Employee"] = relationship(
        foreign_keys=[created_by_employee_id],
    )
    clients: Mapped[list[Client]] = relationship(
        secondary=client_interaction_clients,
        back_populates="interactions",
    )
    participants: Mapped[list["Employee"]] = relationship(
        secondary=client_interaction_participants,
    )
