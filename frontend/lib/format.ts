import type { Flight, FlightEvent, Rule, Severity } from "./types";

export const SEVERITY_RANK: Record<Severity, number> = { low: 1, medium: 2, high: 3 };

const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export const count = (n: number) => whole.format(n);

export const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export const percent = (part: number, all: number, digits = 0) =>
  all === 0 ? "0%" : `${((100 * part) / all).toFixed(digits)}%`;

/** Recording dates are anonymised but consistent, and always shown in UTC. */
export const date = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  });

export function clock(seconds: number): string {
  const sign = seconds < 0 ? "-" : "";
  const s = Math.abs(Math.round(seconds));
  const parts = [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60];
  const [, m, sec] = parts.map((p) => String(p).padStart(2, "0"));
  return parts[0] ? `${sign}${parts[0]}:${m}:${sec}` : `${sign}${m}:${sec}`;
}

/** The value at a moment that can fall between two recorded seconds. */
export function between(values: number[], at: number): number {
  const i = Math.floor(at);
  const a = values[i]!, b = values[i + 1] ?? a;
  return a + (b - a) * (at - i);
}

/** Time relative to touchdown, which is what matters on an approach. */
export function toTouchdown(at: number, touchdown: number): string {
  const s = Math.round(touchdown - at);
  if (s === 0) return "Touchdown";
  return s > 0 ? `${clock(s)} to go` : `${clock(-s)} after landing`;
}

export const route = (f: Pick<Flight, "origin" | "destination">) =>
  `${f.origin ?? "Unknown"} to ${f.destination ?? "unknown"}`;

/** Say what was measured, in the words an analyst would use. */
export function measured(e: FlightEvent, rule: Rule | undefined): string {
  const v = Math.abs(e.value) < 10 ? e.value.toFixed(1) : count(e.value);
  switch (e.rule) {
    case "unstable_approach":
      return `Below 500 ft: ${e.detail}`;
    case "go_around":
      return `Climbed away from ${count(e.value)} ft`;
    case "approach_glideslope":
      return `${v} dots ${e.detail} the path`;
    case "hard_landing":
      return `${e.value.toFixed(2)} g`;
    case "engine_shutdown":
      return `${e.detail[0]?.toUpperCase()}${e.detail.slice(1)}, core speed ${count(e.value)}%`;
    case "stick_shaker":
    case "windshear_warning":
      return `For ${v} seconds`;
    default:
      return `${v} ${rule?.unit ?? ""}`.trim();
  }
}

export function worst(events: FlightEvent[]): Severity | null {
  const live = events.filter((e) => e.review !== "dismissed");
  return live.reduce<Severity | null>(
    (w, e) => (w === null || SEVERITY_RANK[e.severity] > SEVERITY_RANK[w] ? e.severity : w),
    null,
  );
}

/** One sentence that tells the analyst how the landing went. */
export function verdict(f: Flight, rules: Map<string, Rule>): string {
  const unstable = f.events.find((e) => e.rule === "unstable_approach");
  const hard = f.events.find((e) => e.rule === "hard_landing");
  const others = f.events.filter((e) => e !== unstable && e !== hard);
  const landing = hard
    ? `touched down hard at ${hard.value.toFixed(2)} g`
    : f.touchdown_g === null
      ? "went on to land"
      : "landed normally";
  if (unstable) return `The approach was still unstable below 500 ft and the flight ${landing}.`;
  if (hard) return `The approach was stable, but the flight ${landing}.`;
  if (others.length === 0) return "Nothing on this flight went beyond the limits.";
  const top = [...others].sort((a, b) => SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity])[0]!;
  const title = rules.get(top.rule)?.title ?? top.rule;
  return `The approach was stable below 500 ft. Main finding: ${title.toLowerCase()}.`;
}
