"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { PLAY_AGAIN, STEPS, type Step } from "@/lib/demo-steps";
import { useDemoStep } from "@/lib/useDemoStep";
import { DemoLink } from "./DemoLink";

/** The guided demo: a bar that stays put while the real pages move behind it. */
export function Demo() {
  const n = useDemoStep();
  return n === null ? null : <Guide n={n} step={STEPS[n - 1]!} />;
}

function Guide({ n, step }: { n: number; step: Step }) {
  const path = usePathname();
  const bar = useRef<HTMLElement>(null);
  const back = useRef<HTMLAnchorElement>(null);
  const next = useRef<HTMLAnchorElement>(null);
  const last = n === STEPS.length;

  // The page leaves room for the bar, so nothing is ever stuck behind it.
  useEffect(() => {
    const root = document.documentElement;
    const watch = new ResizeObserver(() => root.style.setProperty("--demo-bar", `${bar.current?.offsetHeight ?? 0}px`));
    if (bar.current) watch.observe(bar.current);
    return () => {
      watch.disconnect();
      root.style.removeProperty("--demo-bar");
    };
  }, []);

  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (e.target instanceof Element && e.target.closest("input, textarea, select")) return;
      if (e.key === "ArrowRight") next.current?.click();
      else if (e.key === "ArrowLeft") back.current?.click();
      else if (e.key === "Escape") window.history.pushState(null, "", window.location.pathname);
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);

  return (
    <>
      <Spotlight key={path} target={step.target} step={n} bar={bar} />
      <section className="demo" ref={bar} aria-label="Guided demo">
        <div className="wrap">
          <Descent n={n} />
          <div className="demo-text" aria-live="polite">
            <h2>{step.title}</h2>
            <p>{step.text}</p>
          </div>
          <div className="demo-acts">
            {n > 1 && <DemoLink ref={back} step={n - 1} className="btn">Back</DemoLink>}
            {last ? (
              <Link href="/#flights" className="btn main">Explore flights</Link>
            ) : (
              <DemoLink ref={next} step={n + 1} className="btn main">Next</DemoLink>
            )}
            <p className="small">
              <span className="soft num" style={{ whiteSpace: "nowrap" }}>Step {n} of {STEPS.length}</span>
              {step.clip && step.clip[1] > step.clip[0] && (
                <button type="button" className="plain" onClick={() => window.dispatchEvent(new Event(PLAY_AGAIN))}>
                  Watch again
                </button>
              )}
              {!last && (
                <button type="button" className="plain" onClick={() => window.history.pushState(null, "", path)}>
                  Leave demo
                </button>
              )}
            </p>
          </div>
        </div>
      </section>
    </>
  );
}

/** Progress, drawn as a plane coming down to the runway. */
function Descent({ n }: { n: number }) {
  const done = (n - 1) / (STEPS.length - 1);
  const x = 10 + done * 130, y = 12 + done * 48;
  return (
    <svg className="descent" viewBox="0 0 176 72" aria-hidden>
      <path d="M10 12 140 60" stroke="var(--ink-soft)" strokeWidth="1.5" strokeDasharray="1 5" strokeLinecap="round" />
      <path d="M126 65H174" stroke="var(--ink)" strokeWidth="4" />
      <path className="flown" d="M10 12 140 60" pathLength={1} stroke="var(--route)" strokeWidth="2.5" strokeDasharray="1 1" strokeDashoffset={1 - done} />
      <g className="plane" style={{ transform: `translate(${x}px, ${y}px)` }}>
        <circle r="5.5" fill="var(--route)" stroke="var(--sheet)" strokeWidth="2" />
      </g>
    </svg>
  );
}

interface Box { top: number; left: number; width: number; height: number }

const GAP = 12;

/** Brings one part of the page into view and dims the rest. */
function Spotlight({ target, step, bar }: {
  target: string | undefined; step: number; bar: React.RefObject<HTMLElement | null>;
}) {
  const [box, setBox] = useState<Box | null>(null);

  useEffect(() => {
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const scroll = (top: number) => window.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
    if (!target) {
      if (step === 1) scroll(0);
      return;
    }
    let el: Element | null = null;
    const place = () => {
      if (!el?.isConnected) return;
      const r = el.getBoundingClientRect();
      setBox({
        top: r.top + window.scrollY - GAP, left: r.left + window.scrollX - GAP,
        width: r.width + 2 * GAP, height: r.height + 2 * GAP,
      });
    };
    const resized = new ResizeObserver(place);
    const find = () => {
      const small = window.matchMedia("(max-width: 60rem)").matches;
      el = (small && document.querySelector(`[data-demo="${target}-small"]`)) || document.querySelector(`[data-demo="${target}"]`);
      if (!el) return false;
      resized.observe(el);
      resized.observe(document.body); // anything above it can grow and push it down
      const r = el.getBoundingClientRect();
      const room = window.innerHeight - (bar.current?.offsetHeight ?? 0);
      scroll(r.top + window.scrollY - Math.max(2 * GAP, (room - r.height) / 2));
      return true;
    };
    // The replay appears once its data has loaded.
    const added = new MutationObserver(() => { if (find()) added.disconnect(); });
    if (!find()) added.observe(document.body, { childList: true, subtree: true });
    return () => {
      added.disconnect();
      resized.disconnect();
    };
  }, [target, step, bar]);

  return <div className="spotlight" data-on={(target && box) ? "" : undefined} style={box ?? undefined} aria-hidden />;
}
