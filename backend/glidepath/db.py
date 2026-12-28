from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    create_engine,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from .settings import get_settings

PROFILE_STEP_NM = 0.2


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSONB, datetime: DateTime(timezone=True)}


class Flight(Base):
    __tablename__ = "flights"
    __table_args__ = (
        CheckConstraint("source in ('nasa', 'simulated')", name="flight_source"),
        Index("ix_flights_recorded_at", "recorded_at"),
        Index("ix_flights_tail", "tail"),
        Index("ix_flights_anomaly_score", "anomaly_score"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    source: Mapped[str] = mapped_column(String(16))
    tail: Mapped[str] = mapped_column(String(8))
    recorded_at: Mapped[datetime]
    takeoff_s: Mapped[float]
    touchdown_s: Mapped[float]
    origin: Mapped[str | None] = mapped_column(String(4))
    destination: Mapped[str | None] = mapped_column(String(4))
    runway: Mapped[str | None] = mapped_column(String(4))
    # Not known when only the final approach was published.
    max_altitude: Mapped[float | None]
    touchdown_g: Mapped[float | None]
    # The class NASA gave this approach in its labelled set.
    nasa_label: Mapped[str | None] = mapped_column(String(16))
    reference_speed: Mapped[float]
    stable: Mapped[bool]
    go_arounds: Mapped[int] = mapped_column(default=0)
    # Share of nominal flights that look more normal than this one, 0 to 1.
    anomaly_score: Mapped[float | None]
    anomaly_reasons: Mapped[dict[str, Any] | None]
    # Height above the runway every PROFILE_STEP_NM before touchdown, nearest first.
    profile: Mapped[list[float]] = mapped_column(JSONB)
    ingested_at: Mapped[datetime] = mapped_column(default=now)
    events: Mapped[list[Event]] = relationship(
        back_populates="flight", cascade="all, delete-orphan", order_by="Event.start_s"
    )


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("severity in ('low', 'medium', 'high')", name="event_severity"),
        CheckConstraint("review in ('open', 'confirmed', 'dismissed')", name="event_review"),
        Index("ix_events_rule_severity", "rule", "severity"),
        Index("ix_events_flight_id", "flight_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[str] = mapped_column(ForeignKey("flights.id", ondelete="CASCADE"))
    rule: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(8))
    start_s: Mapped[float]
    end_s: Mapped[float]
    peak_s: Mapped[float]
    value: Mapped[float]
    limit: Mapped[float | None]
    height: Mapped[float | None]
    detail: Mapped[str] = mapped_column(String(200), default="")
    review: Mapped[str] = mapped_column(String(10), default="open")
    review_note: Mapped[str] = mapped_column(String(1000), default="")
    reviewed_at: Mapped[datetime | None]
    flight: Mapped[Flight] = relationship(back_populates="events")


class Series(Base):
    """Replay data at one row per second, stored as gzipped JSON and sent as is."""

    __tablename__ = "series"
    flight_id: Mapped[str] = mapped_column(
        ForeignKey("flights.id", ondelete="CASCADE"), primary_key=True
    )
    payload: Mapped[bytes] = mapped_column(LargeBinary)


class IngestFailure(Base):
    """Recordings that could not be used, and why."""

    __tablename__ = "ingest_failures"
    flight_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reason: Mapped[str] = mapped_column(String(500))
    failed_at: Mapped[datetime] = mapped_column(default=now)


class ModelReport(Base):
    __tablename__ = "model_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    trained_at: Mapped[datetime] = mapped_column(default=now)
    report: Mapped[dict[str, Any]]


@lru_cache
def get_engine() -> Engine:
    # pool_pre_ping: serverless Postgres closes idle connections.
    # prepare_threshold: a connection pooler such as PgBouncer can lose prepared statements.
    return create_engine(
        get_settings().sqlalchemy_url,
        pool_pre_ping=True,
        connect_args={"prepare_threshold": None},
    )


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
