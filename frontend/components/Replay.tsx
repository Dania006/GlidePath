"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { PLAY_AGAIN, STEPS } from "@/lib/demo-steps";
import { between, toTouchdown } from "@/lib/format";
import type { Flight, FlightEvent, Rule, Series } from "@/lib/types";
import { useDemoStep } from "@/lib/useDemoStep";
import { Finding } from "./Finding";
import { Instruments } from "./Instruments";
import { ReplayChart, Tick, type Line } from "./ReplayChart";
import { RouteMap } from "./RouteMap";

const SPEEDS = [1, 5, 20];
const DEMO_SPEED = 8;
const BLUE = "var(--chart)", ROUTE = "var(--route)";

export function Replay({ flight, rules }: { flight: Flight; rules: Rule[] }) {
  const [series, setSeries] = useState<Series | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const stop = new AbortController();
    fetch(`/api/flights/${flight.id}/series`, { signal: stop.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(setSeries)
      .catch(() => !stop.signal.aborted && setFailed(true));
    return () => stop.abort();
  }, [flight.id]);

  if (failed) return <p className="sheet">The replay data did not load. Reload the page to try again.</p>;
  if (!series) return <p className="sheet" aria-busy>Loading the replay</p>;
  return <Player flight={flight} rules={rules} series={series} />;
}

function Player({ flight, rules, series }: { flight: Flight; rules: Rule[]; series: Series }) {
  const c = series.channels;
  const size = c.alt!.length;
  const touchdown = Math.min(size - 1, Math.round(flight.touchdown_s) - series.start);
  const approach = useMemo(() => {
    let i = touchdown;
    while (i > 0 && c.height![i]! < 3000 && touchdown - i < 600) i--;
    return i;
  }, [c.height, touchdown]);

  // NASA published some flights as the final approach only.
  const short = flight.takeoff_s === 0;
  const byKey = useMemo(() => new Map(rules.map((r) => [r.key, r])), [rules]);
  const [events, setEvents] = useState(flight.events);
  const [whole, setWhole] = useState(false);
  const [from, to] = whole ? [0, size] : [approach, Math.min(size, touchdown + 40)];
  // Moves smoothly between the recorded seconds, so it is not always a whole number.
  const [at, setAt] = useState(approach);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(5);
  const top = useRef<HTMLDivElement>(null);
  const demo = useDemoStep();
  const clip = demo === null ? undefined : STEPS[demo - 1]!.clip;
  // Where the demo wants the replay to stop. Cleared as soon as the visitor takes over.
  const [stop, setStop] = useState<number | null>(null);
  const end = Math.min(stop ?? to - 1, to - 1);
  const rate = stop === null ? speed : DEMO_SPEED;

  const latest = useRef(at);
  useEffect(() => { latest.current = at; }, [at]);
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const next = Math.min(end, latest.current + (Math.max(0, now - last) / 1000) * rate);
      last = now;
      latest.current = next;
      setAt(next);
      if (next >= end) setPlaying(false);
      else frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, rate, end]);

  useEffect(() => {
    if (!clip) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let timer = 0;
    const play = (wait: number) => {
      setPlaying(false);
      setWhole(false);
      setStop(clip[1]);
      setAt(calm ? clip[1] : clip[0]);
      clearTimeout(timer);
      // Let the page finish scrolling first, so the start is not missed.
      if (!calm && clip[1] > clip[0]) timer = window.setTimeout(() => setPlaying(true), wait);
    };
    const again = () => play(200);
    timer = window.setTimeout(() => play(900));
    window.addEventListener(PLAY_AGAIN, again);
    return () => {
      clearTimeout(timer);
      window.removeEventListener(PLAY_AGAIN, again);
    };
  }, [clip]);

  const show = (e: FlightEvent) => {
    const i = Math.max(0, Math.min(size - 1, Math.round(e.peak_s) - series.start));
    if (i < from || i >= to) setWhole(true);
    setPlaying(false);
    setStop(null);
    setAt(i);
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    top.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth" });
  };
  const change = (wide: boolean) => {
    setWhole(wide);
    if (!wide) setAt((i) => Math.max(approach, Math.min(i, touchdown)));
  };
  const toggle = () => {
    setStop(null);
    if (!playing && at >= to - 1) setAt(from);
    setPlaying(!playing);
  };

  const lines = useMemo(() => {
    const one = (name: string, values: number[], color = BLUE): Line[] => [{ name, values, color }];
    return {
      height: one("Height", c.height!, ROUTE),
      speed: one("Airspeed", c.cas!),
      vs: one("Vertical speed", c.vs!),
      g: one("Load", c.g!),
      flap: c.flap ? one("Flaps", c.flap) : null,
      engines: ENGINES.flatMap((n) => {
        const own = c[`n2_${n}`];
        return own ? [{ name: `Engine ${n}`, lines: one(`Engine ${n}`, own) }] : [];
      }),
      // NASA's approach set only has the average of the four engines.
      average: c.n2 ? one("Average", c.n2) : null,
      ils: [
            ...(c.gls ? [{ name: "Glideslope", values: c.gls.map((v) => Math.max(-3, Math.min(3, v))), color: BLUE }] : []),
            ...(c.loc ? [{ name: "Centreline", values: c.loc.map((v) => Math.max(-3, Math.min(3, v))), color: ROUTE, dash: "7 4" }] : []),
          ],
    };
  }, [c]);
  const heading = c.heading?.[Math.round(at)] ?? 0; // not blended: it wraps at 360
  const on = (...keys: string[]) => events.filter((e) => keys.includes(e.rule) && e.review !== "dismissed");
  const shared = { offset: series.start, from, to, at, onSeek: setAt };
  const speedGuide = useMemo(
    () => (whole ? [] : [{ value: flight.reference_speed, label: `reference ${Math.round(flight.reference_speed)} kt` }]),
    [whole, flight.reference_speed],
  );

  return (
    <>
      <div className="replay" ref={top} data-demo="replay">
        <div className="stack">
          <div data-demo="instruments">
            <Instruments
              speed={between(c.cas!, at)} height={Math.max(0, between(c.height!, at))}
              pitch={between(c.pitch!, at)} roll={between(c.roll!, at)}
              heading={heading} vs={between(c.vs!, at)} reference={flight.reference_speed}
            />
          </div>
          {c.lat && c.lon && (
            <RouteMap
              lat={c.lat} lon={c.lon} at={at} from={from} to={to} heading={heading}
              origin={flight.origin} destination={flight.destination}
            />
          )}
          {(lines.flap || lines.engines.length > 0 || lines.average) && (
            <div className="sheet stack">
              {lines.flap && (
                <ReplayChart {...shared} title="Flaps" unit="% of landing setting" lines={lines.flap} include={FULL} height={90} events={on("late_flaps")} />
              )}
              {lines.engines.length > 0 ? (
                <section className="engines" aria-labelledby="engines">
                  <h3 id="engines">Engine core speed</h3>
                  {lines.engines.map((e) => (
                    <ReplayChart
                      {...shared} key={e.name} title={e.name} unit="%" lines={e.lines} include={FULL} height={50}
                      events={on("engine_shutdown").filter((f) => f.detail === e.name.toLowerCase())}
                    />
                  ))}
                </section>
              ) : lines.average && (
                <ReplayChart
                  {...shared} title="Average engine core speed" unit="%" lines={lines.average}
                  height={90} events={on("engine_shutdown")}
                />
              )}
            </div>
          )}
        </div>
        <div className="sheet stack" data-demo="replay-small">
          <ReplayChart
            {...shared} title="Height above the runway" unit="ft" lines={lines.height} height={180}
            guides={whole ? [] : GATES} events={on("unstable_approach", "go_around")}
          />
          <ReplayChart
            {...shared} title="Airspeed" unit="kt" lines={lines.speed} guides={speedGuide}
            events={on("approach_fast", "approach_slow", "speed_below_10000", "overspeed", "stick_shaker")}
          />
          <ReplayChart
            {...shared} title="Vertical speed" unit="ft/min" lines={lines.vs}
            guides={whole ? [] : SINK} events={on("approach_sink_rate", "descent_rate_low", "windshear_warning")}
          />
          {lines.ils.length > 0 && !whole && (
            <ReplayChart
              {...shared} title="Distance off the landing guidance" unit="dots" digits={1} lines={lines.ils}
              include={DOTS} events={on("approach_glideslope", "approach_localizer")}
            />
          )}
          <ReplayChart
            {...shared} title="Vertical load" unit="g" digits={2} lines={lines.g}
            guides={flight.touchdown_g === null ? undefined : LOAD}
            include={flight.touchdown_g === null ? undefined : G} events={on("hard_landing")}
          />
        </div>
      </div>

      <div className="player">
        <button type="button" className="btn main" onClick={toggle}>{playing ? "Pause" : "Play"}</button>
        <div className="track">
          <input
            type="range" min={from} max={to - 1} step="any" value={at} aria-label="Time in the flight"
            aria-valuetext={toTouchdown(at + series.start, flight.touchdown_s)}
            onChange={(e) => { setPlaying(false); setAt(Number(e.target.value)); }}
          />
          <div className="ticks">
            {events.filter((e) => e.review !== "dismissed").map((e) => {
              const left = (100 * (e.peak_s - series.start - from)) / (to - 1 - from);
              if (left < 0 || left > 100) return null;
              return <Tick key={e.id} event={e} left={left} label={byKey.get(e.rule)?.title ?? e.rule} onClick={() => show(e)} />;
            })}
          </div>
        </div>
        <span className="num" style={{ minWidth: "8rem" }}>{toTouchdown(at + series.start, flight.touchdown_s)}</span>
        <span role="group" aria-label="Playback speed" className="small">
          {SPEEDS.map((s) => (
            <button key={s} type="button" className="btn" aria-pressed={s === speed} onClick={() => setSpeed(s)}>{s}x</button>
          ))}
        </span>
        {!short && <span role="group" aria-label="Part of the flight" className="small">
          <button type="button" className="btn" aria-pressed={!whole} onClick={() => change(false)}>Approach</button>
          <button type="button" className="btn" aria-pressed={whole} onClick={() => change(true)}>Whole flight</button>
        </span>}
      </div>

      <section className="findings" data-demo="findings">
        <h2>Findings</h2>
        {events.length === 0 && <p className="soft">Nothing went beyond the limits on this flight.</p>}
        <ul style={{ listStyle: "none", padding: 0 }}>
          {events.map((e) => (
            <Finding
              key={e.id} event={e} rule={byKey.get(e.rule)} touchdown={flight.touchdown_s} onShow={() => show(e)}
              onChange={(n) => setEvents((all) => all.map((o) => (o.id === n.id ? n : o)))}
            />
          ))}
        </ul>
      </section>
    </>
  );
}

const GATES = [{ value: 1000, label: "1,000 ft" }, { value: 500, label: "500 ft, must be stable" }];
const SINK = [{ value: -1000, label: "1,000 ft/min limit" }];
const LOAD = [{ value: 1.6, label: "hard landing from 1.6 g" }];
const FULL = [0, 100];
const ENGINES = [1, 2, 3, 4];
const DOTS = [-1, 1];
const G = [0.8, 1.7];
