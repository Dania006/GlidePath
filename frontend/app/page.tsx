import Link from "next/link";
import { ApproachOverlay } from "@/components/ApproachOverlay";
import { DemoLink } from "@/components/DemoLink";
import { Months } from "@/components/Months";
import { Severity } from "@/components/Severity";
import { Waiting } from "@/components/Waiting";
import { get, getOrNull } from "@/lib/api";
import { DEMO_FLIGHT } from "@/lib/demo-steps";
import { SEVERITY_RANK, count, date, percent, route, sentence, worst } from "@/lib/format";
import type { Flight, Overview, Profiles, Rule, Severity as Level } from "@/lib/types";

export const dynamic = "force-dynamic";

const PAGE = 25;
const SORTS = [
  { key: "risk", name: "Most severe" },
  { key: "unusual", name: "Most unusual" },
  { key: "newest", name: "Newest" },
] as const;

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const q = await searchParams;
  const sort = SORTS.find((s) => s.key === q.sort)?.key ?? "risk";
  const page = Math.max(1, Number.parseInt(q.page ?? "1", 10) || 1);
  const rules = await get<Rule[]>("/rules");
  const rule = rules.find((r) => r.key === q.rule);
  const ask = new URLSearchParams({ sort, limit: `${PAGE}`, offset: `${(page - 1) * PAGE}` });
  if (rule) ask.set("rule", rule.key);
  const [o, profiles, list, demo] = await Promise.all([
    get<Overview>("/overview"),
    get<Profiles>("/profiles"),
    get<{ total: number; flights: Flight[] }>(`/flights?${ask}`),
    getOrNull<Flight>(`/flights/${DEMO_FLIGHT}`),
  ]);
  const title = new Map(rules.map((r) => [r.key, r.title]));
  const link = (change: Record<string, string | undefined>) => {
    const next = new URLSearchParams();
    for (const [k, v] of Object.entries({ rule: rule?.key, sort, ...change })) if (v) next.set(k, v);
    return `/?${next}#flights`;
  };

  if (o.flights === 0)
    return (
      <>
        <h1>No flights yet</h1>
        <p className="lead">
          Run <code>glidepath ingest</code> on a folder of NASA recordings, then reload this page.
        </p>
      </>
    );

  const found = [...new Set(o.by_rule.map((r) => r.rule))]
    .map((key) => {
      const parts = (["high", "medium", "low"] as Level[]).map((s) => ({
        s, n: o.by_rule.find((r) => r.rule === key && r.severity === s)?.flights ?? 0,
      }));
      return { key, parts, n: parts.reduce((a, p) => a + p.n, 0) };
    })
    .sort((a, b) => b.n - a.n);
  const most = found[0]?.n ?? 1;
  const unstable = o.flights - o.stable;

  return (
    <>
      {o.simulated > 0 && (
        <p className="notice">
          {o.simulated === o.flights ? "All of these flights are" : `${count(o.simulated)} of these flights are`}{" "}
          simulated, not real recordings.
        </p>
      )}
      <h1>
        {count(unstable)} of {count(o.flights)} flights were still unstable below 500 feet
      </h1>
      <p className="lead">
        Recordings from {o.aircraft} aircraft, {date(o.first!)} to {date(o.last!)}.{" "}
        {count(o.with_high_events)} flights ({percent(o.with_high_events, o.flights, 1)}) have at
        least one high severity finding.
      </p>
      {demo && (
        <p className="start">
          <DemoLink step={1} className="btn main">Take the guided demo</DemoLink>
          <span className="soft small">Two minutes, no aviation knowledge needed.</span>
        </p>
      )}
      <ApproachOverlay data={profiles} />
      <div className="key small">
        <span><i style={{ background: "var(--route)" }} />Unstable below 500 ft</span>
        <span><i style={{ background: "var(--chart)" }} />Stable</span>
        <span><i style={{ borderTop: "3px dotted var(--ink)", background: "none" }} />Standard three degree path</span>
        {profiles.profiles.length < o.flights && (
          <span className="soft">Showing a random {profiles.profiles.length} of {count(o.flights)}</span>
        )}
      </div>

      <div className="home" id="flights">
        <aside data-demo="found">
          <h2>What was found</h2>
          <p className="soft small">Flights with each finding. Choose one to filter the list.</p>
          <ul className="rules">
            {found.map((f) => (
              <li key={f.key}>
                <Link
                  href={link({ rule: f.key === rule?.key ? undefined : f.key })}
                  aria-current={f.key === rule?.key ? "true" : undefined}
                  scroll={false}
                >
                  <span>{title.get(f.key) ?? f.key}</span>
                  <span className="num">{count(f.n)}</span>
                  <span className="bar" aria-hidden>
                    {f.parts.filter((p) => p.n).map((p) => (
                      <i key={p.s} className={p.s} style={{ width: `${(100 * p.n) / most}%` }} />
                    ))}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="small" style={{ display: "flex", gap: "1rem", marginTop: "0.75rem" }}>
            <Severity level="high" /> <Severity level="medium" /> <Severity level="low" />
          </p>
        </aside>
        <section style={{ minWidth: 0 }}>
          <div className="queue-head">
            <div>
              <h2>{rule ? rule.title : "Flights to review"}</h2>
              <p className="soft small">
                {rule ? `${rule.why} ` : ""}
                {count(list.total)} {list.total === 1 ? "flight" : "flights"}.{" "}
                {rule && <Link href={link({ rule: undefined })} scroll={false}>Show all flights</Link>}
              </p>
            </div>
            <div className="sorts small">
              {SORTS.map((s) => (
                <Link key={s.key} href={link({ sort: s.key })} scroll={false} aria-current={s.key === sort ? "true" : undefined}>
                  {s.name}
                </Link>
              ))}
            </div>
          </div>
          <div className="scroll">
            <table className="queue">
              <thead>
                <tr>
                  <th>Flight</th>
                  <th>Severity</th>
                  <th>Findings</th>
                  <th className="hide">NASA&apos;s label</th>
                  <th className="hide r">Unusual</th>
                </tr>
              </thead>
              <tbody>
                {list.flights.map((f) => {
                  const level = worst(f.events);
                  const names = [
                    ...new Set(
                      [...f.events]
                        .sort((a, b) => SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity])
                        .map((e) => title.get(e.rule) ?? e.rule),
                    ),
                  ];
                  const more = names.length - 3;
                  return (
                    <tr key={f.id}>
                      <td>
                        <Link href={`/flights/${f.id}`} className="open">{route(f)}<Waiting /></Link>
                        <br />
                        <span className="soft small num">Aircraft {f.tail}, {date(f.recorded_at)}</span>
                      </td>
                      <td>{level ? <Severity level={level} /> : <span className="soft">None</span>}</td>
                      <td>{names.length ? names.slice(0, 3).join(", ") + (more > 0 ? `, and ${more} more` : "") : <span className="soft">Within all limits</span>}</td>
                      <td className="hide">{f.nasa_label ? sentence(f.nasa_label) : <span className="soft">None</span>}</td>
                      <td className="hide r num">
                        {f.anomaly_score === null ? <span className="soft" title="Not scored">-</span> : `${(100 * f.anomaly_score).toFixed(1)}%`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="pages">
            {page > 1 ? <Link className="btn" href={link({ page: `${page - 1}` })}>Previous</Link> : <span />}
            {page * PAGE < list.total && <Link className="btn" href={link({ page: `${page + 1}` })}>Next</Link>}
          </div>
          {o.by_month.length > 1 && <Months data={o.by_month} />}
          {o.by_runway.length > 0 && (
            <section className="months">
              <h2>Runways with the most unstable approaches</h2>
              <p className="soft small">Only runways with enough landings to compare. Aspen (ASE) ranks high partly because its published approach is unusually steep.</p>
              <table>
                <thead>
                  <tr><th>Runway</th><th className="r">Landings</th><th className="r">Unstable</th><th className="r">Share</th></tr>
                </thead>
                <tbody>
                  {o.by_runway.map((r) => (
                    <tr key={r.airport + r.runway}>
                      <td>{r.airport} {r.runway}</td>
                      <td className="r num">{count(r.flights)}</td>
                      <td className="r num">{count(r.unstable)}</td>
                      <td className="r num">{percent(r.unstable, r.flights, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </section>
      </div>
    </>
  );
}
