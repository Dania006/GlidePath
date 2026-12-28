"use client";

import { useState } from "react";
import { count, measured, toTouchdown } from "@/lib/format";
import type { FlightEvent, ReviewState, Rule } from "@/lib/types";
import { Severity } from "./Severity";

const KEY = "glidepath-review-key";

export function Finding({ event, rule, touchdown, onShow, onChange }: {
  event: FlightEvent; rule: Rule | undefined; touchdown: number; onShow: () => void; onChange: (e: FlightEvent) => void;
}) {
  const [asking, setAsking] = useState<ReviewState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Not a form action: React clears those after they run, which would lose the note on an error.
  async function save(submit: React.FormEvent<HTMLFormElement>) {
    submit.preventDefault();
    const form = new FormData(submit.currentTarget);
    const key = String(form.get("key") ?? "");
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`/api/events/${event.id}`, {
        method: "PATCH",
        headers: { "content-type": "application/json", "x-review-key": key },
        body: JSON.stringify({ review: asking, note: String(form.get("note") ?? "") }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "The review was not saved.");
      sessionStorage.setItem(KEY, key);
      onChange(body);
      setAsking(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The review was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="finding" data-review={event.review}>
      <Severity level={event.severity} />
      <div>
        <h3>{rule?.title ?? event.rule}</h3>
        <p className="num">
          {measured(event, rule)}
          {event.height !== null && event.height > 0 && !["unstable_approach", "late_flaps", "go_around"].includes(event.rule) &&
            `, at ${count(event.height)} ft`}
        </p>
        <p className="soft small">{rule?.why}</p>
        {event.review !== "open" && (
          <p className="small">
            {event.review === "confirmed" ? "Confirmed" : "Dismissed"}
            {event.review_note && `: ${event.review_note}`}
          </p>
        )}
      </div>
      <div className="acts small">
        <button type="button" className="btn" onClick={onShow}>Show at {toTouchdown(event.peak_s, touchdown)}</button>
        {event.review === "open" ? (
          <>
            <button type="button" className="btn" onClick={() => setAsking("confirmed")}>Confirm</button>
            <button type="button" className="btn" onClick={() => setAsking("dismissed")}>Dismiss</button>
          </>
        ) : (
          <button type="button" className="btn" onClick={() => setAsking("open")}>Reopen</button>
        )}
      </div>
      {asking && (
        <form className="review" onSubmit={save}>
          {asking !== "open" && (
            <label>
              Note, optional
              <textarea name="note" rows={2} maxLength={1000} />
            </label>
          )}
          <label>
            Review key
            <input name="key" type="password" required autoComplete="off" defaultValue={sessionStorage.getItem(KEY) ?? ""} />
          </label>
          {error && <p className="error small" role="alert">{error}</p>}
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button className="btn main" disabled={busy}>
              {{ confirmed: "Confirm finding", dismissed: "Dismiss finding", open: "Reopen finding" }[asking]}
            </button>
            <button type="button" className="btn" onClick={() => setAsking(null)}>Cancel</button>
          </div>
        </form>
      )}
    </li>
  );
}
