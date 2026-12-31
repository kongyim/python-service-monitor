from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from service_monitor.db.base import Base


class ServiceORM(Base):
    __tablename__ = "services"
    # Fetch generated timestamps with RETURNING on both INSERT and UPDATE.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
    )

    url: Mapped[str] = mapped_column(Text)

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=true(),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    check_results: Mapped[list["CheckResultORM"]] = relationship(
        back_populates="service",
    )


class CheckRunORM(Base):
    __tablename__ = "check_runs"

    id: Mapped[int] = mapped_column(primary_key=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
    )

    total: Mapped[int]
    up: Mapped[int]
    down: Mapped[int]

    results: Mapped[list["CheckResultORM"]] = relationship(
        back_populates="check_run",
    )

    __table_args__ = (
        CheckConstraint(
            "total >=0 AND up >=0 AND down >=0",
            name="ck_check_runs_non_negative_counts",
        ),
        CheckConstraint(
            "total = up + down",
            name="ck_check_runs_total_matches_counts",
        ),
        CheckConstraint(
            "completed_at >= started_at",
            name="ck_check_runs_valid_timestamps",
        ),
    )


class CheckResultORM(Base):
    __tablename__ = "check_results"

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id"),
    )
    check_run_id: Mapped[int] = mapped_column(
        ForeignKey("check_runs.id"),
    )
    status_code: Mapped[int | None]

    response_time: Mapped[float] = mapped_column(
        Float,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
    )

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    service: Mapped["ServiceORM"] = relationship(
        back_populates="check_results",
    )

    check_run: Mapped["CheckRunORM"] = relationship(
        back_populates="results",
    )

    __table_args__ = (
        CheckConstraint(
            "response_time >= 0",
            name="ck_check_results_response_time",
        ),
        CheckConstraint(
            "status_code IS NULL OR status_code BETWEEN 100 AND 599",
            name="ck_check_results_status_code",
        ),
        UniqueConstraint(
            "check_run_id",
            "service_id",
            name="uq_check_results_run_service",
        ),
        Index(
            "ix_check_results_service_checked_at",
            "service_id",
            "checked_at",
        ),
    )
