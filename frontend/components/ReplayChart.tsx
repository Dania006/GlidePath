"use client";

import { extent } from "d3-array";
import { scaleLinear } from "d3-scale";
import { useMemo } from "react";
import { SeverityMark } from "./Severity";
import { between } from "@/lib/format";
import type { FlightEvent } from "@/lib/types";
import { useWidth } from "@/lib/useWidth";

const L = 52, R = 12, T = 8, B = 6;

export interface Line { name: string; values: number[]; color: string; dash?: string }
export interface Guide { value: number; label: string }

export function ReplayChart(p: {
  title: string; unit: string; digits?: number; lines: Line[]; guides?: Guide[];
  events: FlightEvent[]; offset: number; from: number; to: number; at: number;
  include?: number[]; height?: number; onSeek: (i: number) => void;
}) {
  const H = p.height ?? 120;
  const [box, W] = useWidth<HTMLDivElement>(800);
  const { x, y, paths } = useMemo(() => {
    const step = Math.max(1, Math.floor((p.to - p.from) / 800));
    const all = p.lines.flatMap((l) => l.values.slice(p.from, p.to));
    const [lo = 0, hi = 1] = extent([...all, ...(p.include ?? [])]);
    const pad = (hi - lo || 1) * 0.06;
    const x = scaleLinear([p.from, p.to - 1], [L, W - R]);
    const y = scaleLinear([lo - pad, hi + pad], [H - B, T]);
    const paths = p.lines.map((l) => {
      let d = "";
      for (let i = p.from; i < p.to; i += step) {
        d += `${d ? "L" : "M"}${x(i).toFixed(1)} ${y(l.values[i]!).toFixed(1)}`;
      }
      return d;
    });
    return { x, y, paths };
  }, [p.lines, p.from, p.to, p.include, H, W]);

  const seek = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.type === "pointermove" && e.buttons === 0) return;
    const area = e.currentTarget.getBoundingClientRect();
    const i = Math.round(x.invert(((e.clientX - area.left) / area.width) * W));
    p.onSeek(Math.max(p.from, Math.min(p.to - 1, i)));
  };
  const digits = p.digits ?? 0;
  const cx = x(p.at);
  return (
    <div className="chart" ref={box}>
      <header>
        <span>{p.title}</span>
        <span>
          {p.lines.map((l) => (
            <span key={l.name} style={{ marginLeft: "1rem" }}>
              {p.lines.length > 1 && <><i className="dot" style={{ background: l.color }} />{l.name} </>}
              <b>{between(l.values, p.at).toFixed(digits)}</b> {p.unit}
            </span>
          ))}
        </span>
      </header>
      <svg viewBox={`0 0 ${W} ${H}`} height={H} onPointerDown={seek} onPointerMove={seek} role="img" aria-label={`${p.title} over time, in ${p.unit}`}>
        {y.ticks(3).map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeWidth="0.75" />
            <text x={L - 7} y={y(t) + 4} textAnchor="end" className="axis">{t.toLocaleString("en-US")}</text>
          </g>
        ))}
        {p.events.map((e) => {
          const a = Math.max(L, x(e.start_s - p.offset)), b = Math.min(W - R, x(e.end_s - p.offset));
          if (b < L || a > W - R) return null;
          return (
            <g key={e.id} className={`sev-${e.severity}`}>
              <rect x={a} y={T} width={Math.max(3, b - a)} height={H - T - B} fill="currentColor" opacity="0.2" />
            </g>
          );
        })}
        {p.guides?.map((g) => {
          const gy = y(g.value);
          if (gy < T || gy > H - B) return null;
          return (
            <g key={g.label}>
              <line x1={L} x2={W - R} y1={gy} y2={gy} stroke="var(--ink-soft)" strokeDasharray="5 4" />
              <text x={W - R - 2} y={gy - 4} textAnchor="end" className="axis">{g.label}</text>
            </g>
          );
        })}
        {p.lines.map((l, i) => (
          <path key={l.name} d={paths[i]} fill="none" stroke={l.color} strokeWidth="2" strokeDasharray={l.dash} strokeLinejoin="round" />
        ))}
        {p.at >= p.from && p.at < p.to && (
          <>
            <line x1={cx} x2={cx} y1={0} y2={H} stroke="var(--ink)" />
            {p.lines.map((l) => (
              <circle key={l.name} cx={cx} cy={y(between(l.values, p.at))} r="4.5" fill={l.color} stroke="var(--sheet)" strokeWidth="2" />
            ))}
          </>
        )}
      </svg>
    </div>
  );
}

export function Tick({ event, left, label, onClick }: {
  event: FlightEvent; left: number; label: string; onClick: () => void;
}) {
  return (
    <button type="button" style={{ left: `${left}%` }} title={label} aria-label={`Go to ${label}`} onClick={onClick}>
      <SeverityMark level={event.severity} />
    </button>
  );
}
