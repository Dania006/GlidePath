"use client";

import { scaleLinear } from "d3-scale";
import { line } from "d3-shape";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import type { Profiles } from "@/lib/types";
import { useWidth } from "@/lib/useWidth";

const H = 430, FLOOR = 385;

/** Every approach drawn on the same runway, seen from the side. */
export function ApproachOverlay({ data }: { data: Profiles }) {
  const router = useRouter();
  const [box, W] = useWidth<HTMLDivElement>(1200);
  // Small screens show fewer miles, so the approach keeps its shape.
  const MILES = W < 600 ? 4 : 7;
  const RUNWAY = W - (W < 600 ? 44 : 110);
  const [hover, setHover] = useState<string | null>(null);
  const x = useMemo(() => scaleLinear([0, MILES], [RUNWAY, 0]), [RUNWAY, MILES]);
  const y = useMemo(() => scaleLinear([0, 2600], [FLOOR, 14]), []);
  const paths = useMemo(() => {
    const draw = line<number>()
      .x((_, i) => x(i * data.step_nm))
      .y((h) => y(h));
    return data.profiles
      .map((p) => ({
        ...p,
        d: draw(p.heights.slice(0, Math.round(MILES / data.step_nm) + 1)) ?? "",
      }))
      .reverse(); // unstable approaches are first in the data, so draw them last, on top
  }, [data, x, y, MILES]);
  const active = paths.find((p) => p.id === hover);

  function nearest(e: React.PointerEvent<SVGSVGElement>) {
    const area = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - area.left) / area.width) * W;
    const py = ((e.clientY - area.top) / area.height) * H;
    const i = Math.round(x.invert(px) / data.step_nm);
    let best: string | null = null, gap = 24;
    for (const p of paths) {
      const h = p.heights[i];
      if (h === undefined) continue;
      const d = Math.abs(y(h) - py) + (p.stable ? 2 : 0);
      if (d < gap) [best, gap] = [p.id, d];
    }
    setHover(best);
  }

  // A three degree path loses 318 feet every nautical mile.
  const ideal = (nm: number) => 50 + nm * 318;
  return (
    <div className="overlay sheet" ref={box} data-demo="overlay">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        height={H}
        role="img"
        aria-label={`Side view of ${paths.length} approaches. ${paths.filter((p) => !p.stable).length} were unstable below 500 feet. The table below lists every flight.`}
        onPointerMove={nearest}
        onPointerLeave={() => setHover(null)}
        onClick={() => hover && router.push(`/flights/${hover}`)}
        style={{ cursor: hover ? "pointer" : "default" }}
      >
        {[1000, 500].map((h) => (
          <g key={h}>
            <line x1={0} x2={W} y1={y(h)} y2={y(h)} stroke="var(--line)" strokeDasharray="6 5" />
            <text x={16} y={y(h) - 7} className="axis" style={{ fontSize: 14 }}>
              {h.toLocaleString("en-US")} ft{h === 500 && ", must be stable from here"}
            </text>
          </g>
        ))}
        {paths.map((p) => (
          <path
            key={p.id}
            d={p.d}
            fill="none"
            stroke={p.stable ? "var(--chart)" : "var(--route)"}
            strokeWidth={p.stable ? 1 : 1.5}
            opacity={active ? 0.12 : p.stable ? 0.28 : 0.6}
          />
        ))}
        {active && (
          <path
            d={active.d}
            fill="none"
            stroke={active.stable ? "var(--chart)" : "var(--route)"}
            strokeWidth={3.5}
          />
        )}
        <line
          x1={x(MILES)} y1={y(ideal(MILES))} x2={x(0)} y2={y(50)}
          stroke="var(--ink)" strokeWidth={1.5} strokeDasharray="2 6"
        />
        <line x1={RUNWAY - 40} x2={W} y1={FLOOR + 3} y2={FLOOR + 3} stroke="var(--ink)" strokeWidth={6} />
        {(MILES < 5 ? [1, 2, 3] : [2, 4, 6]).map((nm) => (
          <text key={nm} x={x(nm)} y={FLOOR + 28} textAnchor="middle" className="axis" style={{ fontSize: 14 }}>
            {nm} nm{MILES > 5 && " to go"}
          </text>
        ))}
        <text x={W - 12} y={FLOOR + 28} textAnchor="end" className="axis" style={{ fontSize: 14 }}>
          Touchdown
        </text>
        {active && (
          <text x={W - 16} y={34} textAnchor="end" fill="var(--ink)" fontSize={17}>
            Aircraft {active.tail}
            {active.destination && ` into ${active.destination}`}, {active.stable ? "stable" : "unstable"}. Click to replay.
          </text>
        )}
      </svg>
    </div>
  );
}
