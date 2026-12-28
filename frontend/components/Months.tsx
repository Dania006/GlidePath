"use client";

import { scaleBand, scaleLinear } from "d3-scale";
import { useState } from "react";
import type { Overview } from "@/lib/types";

const W = 760, H = 190, L = 44, B = 24;

/** Share of unstable approaches each month. */
export function Months({ data }: { data: Overview["by_month"] }) {
  const [at, setAt] = useState<number | null>(null);
  const rate = data.map((m) => (100 * m.unstable) / m.flights);
  const x = scaleBand(data.map((m) => m.month), [L, W]).padding(0.25);
  const y = scaleLinear([0, Math.max(5, ...rate)], [H - B, 18]).nice(4);
  const name = (iso: string, long = false) =>
    new Date(iso).toLocaleDateString("en-GB", {
      month: "short", year: long ? "numeric" : data.length > 14 ? "2-digit" : undefined, timeZone: "UTC",
    });
  const every = Math.ceil(data.length / 10);
  const m = at === null ? null : data[at];
  return (
    <section className="months">
      <h2>Unstable approaches by month</h2>
      <p className="soft small num">
        {m
          ? `${name(m.month, true)}: ${m.unstable} of ${m.flights} flights`
          : "Share of each month's flights. Point at a month for the numbers."}
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Share of unstable approaches by month">
        {y.ticks(4).map((t) => (
          <g key={t}>
            <line x1={L} x2={W} y1={y(t)} y2={y(t)} stroke="var(--line)" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end" className="axis">{t}%</text>
          </g>
        ))}
        {data.map((d, i) => {
          const w = Math.min(x.bandwidth(), 36);
          const cx = (x(d.month) ?? 0) + x.bandwidth() / 2;
          return (
            <g key={d.month} onPointerEnter={() => setAt(i)} onPointerLeave={() => setAt(null)}>
              <rect x={x(d.month)} y={0} width={x.bandwidth()} height={H - B} fill="transparent" />
              <path
                d={`M${cx - w / 2} ${y(0)}V${Math.min(y(rate[i]!) + 4, y(0))}q0-4 4-4h${w - 8}q4 0 4 4V${y(0)}Z`}
                fill="var(--route)"
                opacity={at === null || at === i ? 1 : 0.4}
              />
              {i % every === 0 && (
                <text x={cx} y={H - 6} textAnchor="middle" className="axis">{name(d.month)}</text>
              )}
            </g>
          );
        })}
      </svg>
    </section>
  );
}
