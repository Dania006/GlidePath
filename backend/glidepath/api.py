from __future__ import annotations

import gzip
import logging
import secrets
import time
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from . import __version__, db
from .detection.rules import load_limits
from .pipeline import PROFILE_STEP_NM
from .settings import get_settings

log = logging.getLogger("glidepath.api")
app = FastAPI(
    title="Glidepath",
    version=__version__,
    description="Flight data monitoring for NASA flight recordings.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_methods=["GET", "PATCH"],
    allow_headers=["content-type", "x-review-key"],
)

REQUESTS = Counter("glidepath_requests_total", "Requests", ["route", "method", "status"])
LATENCY = Histogram("glidepath_request_seconds", "Request time", ["route"])
Db = Annotated[Session, Depends(db.get_session)]
Severity = Literal["low", "medium", "high"]
RANK = case({"high": 3, "medium": 2, "low": 1}, value=db.Event.severity, else_=0)


@app.middleware("http")
async def measure(request: Request, call_next):
    began = time.perf_counter()
    response = await call_next(request)
    route = getattr(request.scope.get("route"), "path", "unmatched")
    REQUESTS.labels(route, request.method, response.status_code).inc()
    LATENCY.labels(route).observe(time.perf_counter() - began)
    return response


@app.exception_handler(SQLAlchemyError)
async def database_down(_: Request, exc: SQLAlchemyError) -> JSONResponse:
    log.error("database error", exc_info=exc)
    return JSONResponse({"detail": "The database is not available. Try again shortly."}, 503)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EventOut(Out):
    id: int
    flight_id: str
    rule: str
    severity: Severity
    start_s: float
    end_s: float
    peak_s: float
    value: float
    limit: float | None
    height: float | None
    detail: str
    review: str
    review_note: str
    reviewed_at: datetime | None


class FlightOut(Out):
    id: str
    source: str
    tail: str
    recorded_at: datetime
    takeoff_s: float
    touchdown_s: float
    origin: str | None
    destination: str | None
    runway: str | None
    max_altitude: float | None
    touchdown_g: float | None
    nasa_label: str | None
    reference_speed: float
    stable: bool
    go_arounds: int
    anomaly_score: float | None
    anomaly_reasons: dict[str, Any] | None


class FlightRow(FlightOut):
    events: list[EventOut]


class FlightPage(BaseModel):
    total: int
    flights: list[FlightRow]


class Review(BaseModel):
    review: Literal["open", "confirmed", "dismissed"]
    note: str = Field("", max_length=1000)


@app.get("/api/flights")
def list_flights(
    s: Db,
    tail: str | None = None,
    rule: str | None = None,
    severity: Severity | None = None,
    stable: bool | None = None,
    sort: Literal["risk", "newest", "unusual"] = "risk",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FlightPage:
    q = select(db.Flight)
    if tail:
        q = q.where(db.Flight.tail == tail)
    if stable is not None:
        q = q.where(db.Flight.stable == stable)
    if rule or severity:
        match = select(db.Event.flight_id)
        if rule:
            match = match.where(db.Event.rule == rule)
        if severity:
            match = match.where(db.Event.severity == severity)
        q = q.where(db.Flight.id.in_(match))
    total = s.scalar(select(func.count()).select_from(q.subquery())) or 0
    if sort == "risk":
        risk = (
            select(db.Event.flight_id, func.max(RANK).label("worst"), func.sum(RANK).label("sum"))
            .where(db.Event.review != "dismissed")
            .group_by(db.Event.flight_id)
            .subquery()
        )
        q = q.outerjoin(risk, risk.c.flight_id == db.Flight.id).order_by(
            risk.c.worst.desc().nulls_last(), risk.c.sum.desc().nulls_last()
        )
    elif sort == "unusual":
        q = q.order_by(db.Flight.anomaly_score.desc().nulls_last())
    q = q.order_by(db.Flight.recorded_at.desc(), db.Flight.id)
    rows = s.scalars(q.options(selectinload(db.Flight.events)).limit(limit).offset(offset)).all()
    return FlightPage(total=total, flights=[FlightRow.model_validate(r) for r in rows])


@app.get("/api/flights/{flight_id}")
def get_flight(flight_id: str, s: Db) -> FlightRow:
    f = s.get(db.Flight, flight_id)
    if f is None:
        raise HTTPException(404, "No flight with this number.")
    return FlightRow.model_validate(f)


@app.get("/api/flights/{flight_id}/series")
def get_series(flight_id: str, s: Db, request: Request) -> Response:
    row = s.get(db.Series, flight_id)
    if row is None:
        raise HTTPException(404, "No replay data for this flight.")
    headers = {"cache-control": "public, max-age=3600", "vary": "accept-encoding"}
    if "gzip" in request.headers.get("accept-encoding", ""):
        headers["content-encoding"] = "gzip"
        return Response(row.payload, media_type="application/json", headers=headers)
    return Response(gzip.decompress(row.payload), media_type="application/json", headers=headers)


@app.get("/api/profiles")
def profiles(s: Db, limit: Annotated[int, Query(ge=1, le=1000)] = 400) -> dict[str, Any]:
    """Approach profiles for the overlay: a fair sample when there are too many to draw."""
    f = db.Flight
    rows = s.execute(
        select(f.id, f.tail, f.destination, f.stable, f.profile)
        # Hashing the number gives an even mix that stays the same between visits.
        .order_by(func.md5(f.id))
        .limit(limit)
    ).all()
    return {
        "step_nm": PROFILE_STEP_NM,
        "profiles": [
            {"id": i, "tail": t, "destination": d, "stable": ok, "heights": p}
            for i, t, d, ok, p in rows
        ],
    }


_overview: dict[str, Any] = {}


@app.get("/api/overview")
def overview(s: Db) -> dict[str, Any]:
    """Totals for the home page, kept for a minute because they read every flight."""
    if time.monotonic() > _overview.get("until", 0):
        _overview.update(body=build_overview(s), until=time.monotonic() + 60)
    return _overview["body"]


def build_overview(s: Session) -> dict[str, Any]:
    f, e = db.Flight, db.Event
    live = e.review != "dismissed"
    flights, aircraft, stable, first, last, simulated = s.execute(
        select(
            func.count(), func.count(f.tail.distinct()), func.count().filter(f.stable),
            func.min(f.recorded_at), func.max(f.recorded_at),
            func.count().filter(f.source == "simulated"),
        )
    ).one()  # fmt: skip
    rules = s.execute(
        select(e.rule, e.severity, func.count(e.flight_id.distinct()))
        .where(live)
        .group_by(e.rule, e.severity)
    ).all()
    month = func.date_trunc("month", f.recorded_at).label("month")
    monthly = s.execute(
        select(month, func.count(), func.count().filter(f.stable.is_(False)))
        .group_by(month)
        .order_by(month)
    ).all()
    severe = select(e.flight_id).where(live, e.severity == "high").distinct()
    unstable = func.count().filter(f.stable.is_(False))
    # A handful of landings says nothing about a runway, so small groups are left out.
    runways = s.execute(
        select(f.destination, f.runway, func.count(), unstable)
        .where(f.runway.is_not(None))
        .group_by(f.destination, f.runway)
        .having(func.count() >= max(20, (flights or 0) // 500))
        .order_by((unstable * 1.0 / func.count()).desc())
        .limit(8)
    ).all()
    return {
        "flights": flights,
        "aircraft": aircraft,
        "stable": stable,
        "simulated": simulated,
        "with_high_events": s.scalar(select(func.count()).select_from(severe.subquery())),
        "open_events": s.scalar(select(func.count()).where(e.review == "open")),
        "failures": s.scalar(select(func.count()).select_from(db.IngestFailure)),
        "first": first,
        "last": last,
        "by_rule": [{"rule": r, "severity": v, "flights": n} for r, v, n in rules],
        "by_month": [{"month": m, "flights": n, "unstable": u} for m, n, u in monthly],
        "by_runway": [
            {"airport": a, "runway": r, "flights": n, "unstable": u} for a, r, n, u in runways
        ],
    }


@app.patch("/api/events/{event_id}")
def review_event(
    event_id: int, body: Review, s: Db, x_review_key: Annotated[str, Header()] = ""
) -> EventOut:
    key = get_settings().review_key
    if not key:
        raise HTTPException(403, "Reviews are turned off on this server.")
    if not secrets.compare_digest(x_review_key.encode(), key.encode()):
        raise HTTPException(401, "That review key is not right.")
    event = s.get(db.Event, event_id)
    if event is None:
        raise HTTPException(404, "No event with this number.")
    event.review, event.review_note = body.review, body.note
    _overview.clear()
    event.reviewed_at = None if body.review == "open" else db.now()
    s.commit()
    return EventOut.model_validate(event)


@app.get("/api/rules")
def rules() -> list[dict[str, Any]]:
    return [
        {
            "key": x.key, "title": x.title, "why": x.why, "unit": x.unit, "limits": x.limits,
            "seconds": x.seconds, "descending": x.descending, "basis": x.basis,
        }
        for x in load_limits().values()
    ]  # fmt: skip


@app.get("/api/model")
def model(s: Db) -> dict[str, Any]:
    row = s.scalar(select(db.ModelReport).order_by(db.ModelReport.trained_at.desc()).limit(1))
    if row is None:
        raise HTTPException(404, "No model has been trained yet.")
    return {"trained_at": row.trained_at, **row.report}


@app.get("/api/health")
def health(s: Db) -> dict[str, str]:
    s.execute(text("select 1"))
    return {"status": "ok", "version": __version__}


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
