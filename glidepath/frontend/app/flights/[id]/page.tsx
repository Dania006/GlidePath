import type { Metadata } from "next";
import { Replay } from "@/components/Replay";
import { get } from "@/lib/api";
import { clock, count, date, route, sentence, verdict } from "@/lib/format";
import type { Flight, Rule } from "@/lib/types";

export const metadata: Metadata = { title: "Flight" };

export default async function FlightPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [f, rules] = await Promise.all([
    get<Flight>(`/flights/${encodeURIComponent(id)}`),
    get<Rule[]>("/rules"),
  ]);
  const reasons = f.anomaly_reasons?.top.map((r) => r.parameter).join(", ");
  return (
    <>
      {f.source === "simulated" && <p className="notice">This flight is simulated, not a real recording.</p>}
      <h1>{route(f)}</h1>
      <p className="lead">{verdict(f, new Map(rules.map((r) => [r.key, r])))}</p>
      <dl className="facts num">
        <div><dt>Aircraft</dt><dd>{f.tail}</dd></div>
        <div><dt>Date</dt><dd>{date(f.recorded_at)}</dd></div>
        {f.runway && <div><dt>Runway</dt><dd>{f.runway}</dd></div>}
        {f.takeoff_s > 0 && <div><dt>Time in the air</dt><dd>{clock(f.touchdown_s - f.takeoff_s)}</dd></div>}
        {f.max_altitude !== null && <div><dt>Highest altitude</dt><dd>{count(f.max_altitude)} ft</dd></div>}
        {f.touchdown_g !== null && <div><dt>Touchdown</dt><dd>{f.touchdown_g.toFixed(2)} g</dd></div>}
        {f.nasa_label && <div><dt>NASA&apos;s label</dt><dd>{sentence(f.nasa_label)}</dd></div>}
        {f.anomaly_score !== null && (
          <div>
            <dt>More unusual than</dt>
            <dd>{(100 * f.anomaly_score).toFixed(1)}% of normal approaches</dd>
          </div>
        )}
        {reasons && <div><dt>Unusual because of</dt><dd>{reasons}</dd></div>}
      </dl>
      <Replay flight={f} rules={rules} />
    </>
  );
}
