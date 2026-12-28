import type { Metadata } from "next";
import { getOrNull } from "@/lib/api";
import { count, sentence } from "@/lib/format";
import type { ModelReport } from "@/lib/types";

export const metadata: Metadata = { title: "Model" };
export const dynamic = "force-dynamic";

const pct = (n: number | undefined) => (n === undefined ? "" : `${(100 * n).toFixed(1)}%`);

/** A bar with its value beside it. The table around it is the accessible version. */
function Share({ value }: { value: number }) {
  return (
    <span style={{ display: "grid", gridTemplateColumns: "1fr 4rem", gap: "0.75rem", alignItems: "center" }}>
      <span aria-hidden style={{ height: 10 }}>
        <span style={{ display: "block", height: "100%", width: `${100 * value}%`, background: "var(--chart)", borderRadius: "0 4px 4px 0" }} />
      </span>
      <span className="num" style={{ textAlign: "right" }}>{pct(value)}</span>
    </span>
  );
}

export default async function Model() {
  const m = await getOrNull<ModelReport>("/model");
  if (!m)
    return (
      <>
        <h1>No model has been trained yet</h1>
        <p className="lead">Run <code>glidepath train</code> on NASA&apos;s labelled approaches.</p>
      </>
    );
  const used = m.models.find((x) => x.name === m.deployed)!;
  const others = m.models.filter((x) => x !== used);
  const classes = Object.keys(used.found_by_class);
  return (
    <>
      <h1>
        The model catches {pct(used.found)} of the problem approaches NASA labelled, with a{" "}
        {pct(used.false_alarms)} false alarm rate
      </h1>
      <p className="lead">
        It learned from normal approaches only and was never told what a problem looks like. It was
        measured on {count(m.dataset.test)} approaches by {m.dataset.test_aircraft.length} aircraft
        it had not seen.
      </p>
      <div className="two" data-demo="model">
        <section>
          <h2>Found by the model</h2>
          <p className="soft small">Share of each NASA class above the alarm level.</p>
          <table>
            <tbody>
              {classes.map((c) => (
                <tr key={c}>
                  <th scope="row" style={{ width: "9rem" }}>{sentence(c)}</th>
                  <td><Share value={used.found_by_class[c]!} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        {m.rules && (
          <section>
            <h2>Found by the matching rule</h2>
            <p className="soft small">Share of each class that the written limits catch, over all approaches.</p>
            <table>
              <tbody>
                {classes.map((c) => (
                  <tr key={c}>
                    <th scope="row" style={{ width: "9rem" }}>{sentence(c)}</th>
                    <td><Share value={m.rules![c]!.found} /></td>
                    <td className="small soft num" style={{ width: "9rem" }}>
                      and {pct(m.rules![c]!.nominal_flagged)} of nominal
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
      <section className="prose" style={{ marginTop: "2.5rem" }}>
        <h2>What this says</h2>
        <p>
          Limits and a learned model do different jobs. Limits catch what someone thought to write
          down, and explain themselves. The model ranks approaches by how unusual they are across
          all parameters at once, so it can point to flights that break no single limit.
        </p>
        <p>
          The model is weakest on fast approaches. Extra speed at 1,000 feet is common in everyday
          flying, so it does not look unusual, and a plain speed limit does better.
        </p>
      </section>
      <section style={{ marginTop: "2.5rem" }}>
        <h2>All the models compared</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Model</th><th>Learned from</th><th className="r">Ranking quality (AUC)</th>
                <th className="r">Average precision</th><th className="r">Found</th><th className="r">False alarms</th>
              </tr>
            </thead>
            <tbody>
              {[used, ...others].map((x) => (
                <tr key={x.name}>
                  <td><b>{sentence(x.name)}</b>{x === used && ", used here"}</td>
                  <td>Normal approaches</td>
                  <td className="r num">{x.auc.toFixed(3)}</td>
                  <td className="r num">{x.average_precision.toFixed(3)}</td>
                  <td className="r num">{pct(x.found)}</td>
                  <td className="r num">{pct(x.false_alarms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="soft small" style={{ marginTop: "0.75rem" }}>
          Picking approaches at random would give an average precision of {m.chance_precision.toFixed(3)}.
        </p>
      </section>
      <section style={{ marginTop: "2.5rem" }}>
        <h2>With labels to learn from</h2>
        <p className="soft small lead">
          {sentence(m.supervised.name)} trained on NASA&apos;s labels does far better, but it can only find the
          problems someone has already labelled.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>Class</th><th className="r">Approaches</th><th className="r">Found</th><th className="r">Correct when flagged</th></tr>
            </thead>
            <tbody>
              {classes.map((c) => (
                <tr key={c}>
                  <td>{sentence(c)}</td>
                  <td className="r num">{count(m.dataset.classes[c]!)}</td>
                  <td className="r num">{pct(m.supervised.recall[c])}</td>
                  <td className="r num">{pct(m.supervised.precision[c])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
