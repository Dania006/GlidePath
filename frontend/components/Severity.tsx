import type { Severity as Level } from "@/lib/types";

const label = { low: "Low", medium: "Medium", high: "High" };

/** One, two or three filled steps, so the level reads without colour. */
export function SeverityMark({ level, size = 14 }: { level: Level; size?: number }) {
  const n = { low: 1, medium: 2, high: 3 }[level];
  return (
    <svg width={size} height={size} viewBox="0 0 14 14" aria-hidden className={`sev-${level}`}>
      {[0, 1, 2].map((i) => (
        <rect
          key={i}
          x={i * 5}
          y={9 - i * 4}
          width={4}
          height={5 + i * 4}
          fill={i < n ? "currentColor" : "none"}
          stroke="currentColor"
          strokeWidth={i < n ? 0 : 1}
          opacity={i < n ? 1 : 0.45}
        />
      ))}
    </svg>
  );
}

export function Severity({ level }: { level: Level }) {
  return (
    <span className={`sev sev-${level}`}>
      <SeverityMark level={level} />
      <span>{label[level]}</span>
    </span>
  );
}
