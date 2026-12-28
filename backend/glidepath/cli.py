"""Command line: `glidepath ingest`, `glidepath simulate` and `glidepath train`."""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np


def ingest(a: argparse.Namespace) -> None:
    from . import pipeline

    paths = sorted(
        p for given in a.paths for p in (given.rglob("*.mat") if given.is_dir() else [given])
    )
    began, good, bad = time.perf_counter(), 0, 0
    for r in pipeline.run(paths, a.source, a.model, a.workers):
        if r.error:
            bad += 1
            print(f"skipped {r.flight_id}: {r.error}")
        else:
            good += 1
        if (good + bad) % 100 == 0:
            print(f"{good + bad} of {len(paths)} done")
    took = time.perf_counter() - began
    print(f"{good} flights stored, {bad} skipped, {took:.0f} s")


def approaches(a: argparse.Namespace) -> None:
    from . import pipeline

    began, done = time.perf_counter(), 0
    for done in pipeline.run_approaches(a.dataset, a.meta, a.model, a.every, a.workers):  # noqa: B007
        print(f"\r{done} approaches stored", end="", flush=True)
    print(f"\n{done} new approaches in {time.perf_counter() - began:.0f} s")


def compare(a: argparse.Namespace) -> None:
    """Check the rules against the classes NASA gave the same approaches."""
    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from . import db

    matching = {
        "speed high": ("approach_fast",),
        "path high": ("approach_glideslope", "approach_sink_rate"),
        "flaps late": ("late_flaps",),
    }
    f, e, table = db.Flight, db.Event, {}
    with Session(db.get_engine()) as s:
        total = dict(
            s.execute(
                select(f.nasa_label, func.count())
                .where(f.nasa_label.is_not(None))
                .group_by(f.nasa_label)
            ).all()
        )
        for label, rules in matching.items():
            hits = dict(
                s.execute(
                    select(f.nasa_label, func.count(f.id.distinct()))
                    .join(e, e.flight_id == f.id)
                    .where(e.rule.in_(rules), f.nasa_label.is_not(None))
                    .group_by(f.nasa_label)
                ).all()
            )
            table[label] = {
                "rules": rules,
                "approaches": total[label],
                "found": round(hits.get(label, 0) / total[label], 3),
                "nominal_flagged": round(hits.get("nominal", 0) / total["nominal"], 3),
            }
        print(json.dumps(table, indent=2))
        latest = s.scalar(select(db.ModelReport).order_by(db.ModelReport.trained_at.desc()))
        if a.save and latest:
            latest.report = {**latest.report, "rules": table}
            s.commit()


def simulate(a: argparse.Namespace) -> None:
    from .ingest.simulate import Plan
    from .ingest.simulate import simulate as write

    a.folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    for i in range(a.count):
        chance = rng.random(8)
        plan = Plan(
            touchdown_g=float(np.clip(rng.gumbel(1.25, 0.1), 1.05, 2.4)),
            speed_excess=float(rng.uniform(10, 25)) if chance[0] < 0.1 else 0,
            glideslope_dots=float(rng.uniform(1, 2.5)) if chance[1] < 0.08 else 0,
            bank=float(rng.uniform(7, 18)) if chance[2] < 0.06 else 0,
            sink_extra=float(rng.uniform(300, 1000)) if chance[3] < 0.08 else 0,
            flaps_at=float(rng.uniform(450, 950)) if chance[4] < 0.1 else 1500,
            flare_seconds=float(np.clip(rng.normal(6, 1.8), 4, 14)),
            go_around=bool(chance[5] < 0.04),
            engine_out=int(rng.integers(1, 5)) if chance[6] < 0.01 else 0,
            seed=i,
        )
        stamp = datetime(2004, 1, 1, 6) + timedelta(hours=float(i * 4320 / a.count))
        write(a.folder / f"{rng.integers(901, 907)}{stamp:%Y%m%d%H%M}.mat", plan)


def train(a: argparse.Namespace) -> None:
    from .anomaly.train import train as run

    report = run(a.dataset, a.out, a.meta)
    print(json.dumps(report, indent=2))
    if a.save:
        from sqlalchemy.orm import Session

        from . import db

        with Session(db.get_engine()) as s:
            s.add(db.ModelReport(report=report))
            s.commit()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="glidepath")
    sub = p.add_subparsers(required=True)

    c = sub.add_parser("ingest", help="process recordings and store the results")
    c.add_argument("paths", nargs="+", type=Path, help=".mat files, or folders of them")
    c.add_argument("--source", choices=("nasa", "simulated"), default="nasa")
    c.add_argument("--model", type=Path, help="trained model, to add anomaly scores")
    c.add_argument("--workers", type=int)
    c.set_defaults(run=ingest)

    c = sub.add_parser("approaches", help="load NASA's labelled approaches")
    c.add_argument("dataset", type=Path, help="NASA's labelled approaches, .npz")
    c.add_argument("meta", type=Path, help="NASA's metadata file, .csv")
    c.add_argument("--model", type=Path, help="trained model, to add anomaly scores")
    c.add_argument("--every", type=int, default=1, help="load one in every N approaches")
    c.add_argument("--workers", type=int)
    c.set_defaults(run=approaches)

    c = sub.add_parser("compare", help="check the rules against NASA's classes")
    c.add_argument("--save", action="store_true", help="add the result to the latest report")
    c.set_defaults(run=compare)

    c = sub.add_parser("simulate", help="write simulated recordings for testing")
    c.add_argument("folder", type=Path)
    c.add_argument("--count", type=int, default=50)
    c.add_argument("--seed", type=int, default=0)
    c.set_defaults(run=simulate)

    c = sub.add_parser("train", help="train and measure the anomaly model")
    c.add_argument("dataset", type=Path, help="NASA's labelled approaches, .npz")
    c.add_argument("--out", type=Path, default=Path("model.joblib"))
    c.add_argument("meta", type=Path, help="NASA's metadata file, to split by aircraft")
    c.add_argument("--save", action="store_true", help="store the report for the dashboard")
    c.set_defaults(run=train)

    args = p.parse_args()
    args.run(args)
