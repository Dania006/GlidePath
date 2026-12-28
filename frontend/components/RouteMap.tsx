"use client";

import { geoMercator, geoPath } from "d3-geo";
import { useEffect, useMemo, useState } from "react";
import { mesh } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import { between } from "@/lib/format";

const W = 380, H = 230;

export function RouteMap(p: {
  lat: number[]; lon: number[]; at: number; from: number; to: number;
  origin: string | null; destination: string | null; heading: number;
}) {
  const [states, setStates] = useState<GeoJSON.MultiLineString | null>(null);
  useEffect(() => {
    let live = true;
    import("us-atlas/states-10m.json").then((m) => {
      const topo = (m.default ?? m) as unknown as Topology<{ states: GeometryCollection }>;
      if (live) setStates(mesh(topo, topo.objects.states));
    });
    return () => { live = false; };
  }, []);

  const { project, track, borders } = useMemo(() => {
    const line = (a: number, b: number): GeoJSON.LineString => {
      const step = Math.max(1, Math.floor((b - a) / 500));
      const coordinates = [];
      for (let i = a; i < b; i += step) coordinates.push([p.lon[i]!, p.lat[i]!]);
      coordinates.push([p.lon[b - 1]!, p.lat[b - 1]!]);
      return { type: "LineString", coordinates };
    };
    const part = line(p.from, p.to);
    const project = geoMercator().fitExtent([[36, 30], [W - 36, H - 30]], part);
    const path = geoPath(project);
    return {
      project,
      track: path(line(0, p.lat.length)) ?? "",
      borders: states ? (path.pointRadius(1)(states) ?? "") : "",
    };
  }, [p.lat, p.lon, p.from, p.to, states]);

  const place = (i: number) => project([between(p.lon, i), between(p.lat, i)]) ?? [0, 0];
  const [ax, ay] = place(p.at);
  const ends = [
    { name: p.origin, xy: place(0) },
    { name: p.destination, xy: place(p.lat.length - 1) },
  ];
  return (
    <div className="map">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Ground track from ${p.origin ?? "unknown"} to ${p.destination ?? "unknown"}, north up`}>
        <path d={borders} fill="none" stroke="var(--line)" />
        <path d={track} fill="none" stroke="var(--route)" strokeWidth="2.5" strokeLinejoin="round" />
        {ends.map((e, i) => (
          <g key={i} transform={`translate(${e.xy})`}>
            <circle r="4.5" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="2" />
            <text y={-10} textAnchor="middle" fill="var(--ink)" fontSize="13">{e.name}</text>
          </g>
        ))}
        <path
          transform={`translate(${ax} ${ay}) rotate(${p.heading})`}
          d="M0-11 2-4 10 3V5L2 2 1.5 7 4 9v1.5L0 9.500-4 10.500V9L-1.500 7-2 2-10 5V3L-2-4Z"
          fill="var(--ink)" stroke="var(--sheet)" strokeWidth="1.5" paintOrder="stroke"
        />
      </svg>
    </div>
  );
}
