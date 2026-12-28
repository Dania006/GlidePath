import { describe, expect, it } from "vitest";
import { STEPS, demoLink, stepAt } from "./demo-steps";

describe("demo", () => {
  it("finds every step again from its own link", () => {
    STEPS.forEach((_, i) => {
      const url = new URL(demoLink(i + 1), "http://localhost");
      expect(stepAt(url.pathname, url.searchParams.get("demo"))).toBe(i + 1);
    });
  });
  it("stays closed on other pages and for numbers that are not steps", () => {
    expect(stepAt("/limits", "1")).toBeNull();
    for (const bad of [null, "", "0", "-1", "1.5", "99", "x"]) expect(stepAt("/", bad)).toBeNull();
  });
  it("plays the replay without gaps", () => {
    const clips = STEPS.flatMap((s) => (s.clip ? [s.clip] : []));
    clips.slice(1).forEach((c, i) => expect(c[0]).toBe(clips[i]![1]));
  });
});
