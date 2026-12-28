import type { Metadata } from "next";
import { get } from "@/lib/api";
import type { Rule } from "@/lib/types";

export const metadata: Metadata = { title: "Limits" };
export const dynamic = "force-dynamic";

const BASIS: Record<Rule["basis"], string> = {
  airbus: "Airbus briefing note on stabilised approaches",
  easa: "European FDM indicators, 2017",
  us: "US regulation 14 CFR 91.117",
  project: "Chosen for this project",
};

export default async function Limits() {
  const rules = await get<Rule[]>("/rules");
  const step = (r: Rule, i: number) => r.limits[i]?.toLocaleString("en-US") ?? "";
  return (
    <>
      <h1>What counts as a finding</h1>
      <p className="lead">
        A value has to pass its limit, and stay there for the time shown, before it is reported.
        Limits marked as chosen for this project are reasonable starting points. An airline would
        replace them with figures from its own manuals.
      </p>
      <div className="scroll" style={{ marginTop: "1.5rem" }}>
        <table>
          <thead>
            <tr>
              <th>Finding</th><th className="r">Low</th><th className="r">Medium</th>
              <th className="r">High</th><th>Measured in</th><th className="r">Lasting</th><th>Source</th>
            </tr>
          </thead>
          <tbody>
            {rules.map((r) => {
              const single = new Set(r.limits).size === 1;
              return (
                <tr key={r.key}>
                  <td style={{ minWidth: "16rem" }}><b>{r.title}</b><br /><span className="soft small">{r.why}</span></td>
                  <td className="r num">{single ? "" : step(r, 0)}</td>
                  <td className="r num">{single ? "" : step(r, 1)}</td>
                  <td className="r num">{step(r, 2)}</td>
                  <td>{r.unit}{r.descending ? ", or lower" : ""}</td>
                  <td className="r num">{r.seconds ? `${r.seconds} s` : ""}</td>
                  <td className="small">{BASIS[r.basis]}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
