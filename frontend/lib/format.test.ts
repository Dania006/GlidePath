import { describe, expect, it } from "vitest";
import { between, clock, measured, percent, toTouchdown, verdict, worst } from "./format";
import type { Flight, FlightEvent } from "./types";

const event = (over: Partial<FlightEvent>): FlightEvent => ({
  id: 1, flight_id: "a", rule: "hard_landing", severity: "low", start_s: 0, end_s: 1, peak_s: 0,
  value: 1.72, limit: 1.6, height: 0, detail: "", review: "open", review_note: "", ...over,
});
const flight = (events: FlightEvent[]) => ({ events }) as Flight;

describe("format", () => {
  it("shows hours only when needed", () => {
    expect(clock(65)).toBe("01:05");
    expect(clock(3725)).toBe("1:02:05");
    expect(clock(-5)).toBe("-00:05");
  });
  it("counts down to touchdown", () => {
    expect(toTouchdown(100, 165)).toBe("01:05 to go");
    expect(toTouchdown(165, 165)).toBe("Touchdown");
    expect(toTouchdown(170, 165)).toBe("00:05 after landing");
  });
  it("reads values between two recorded seconds", () => {
    expect(between([10, 20, 40], 1)).toBe(20);
    expect(between([10, 20, 40], 1.5)).toBe(30);
    expect(between([10, 20, 40], 2)).toBe(40);
  });
  it("does not divide by zero", () => expect(percent(0, 0)).toBe("0%"));
  it("describes a measurement with its unit", () => {
    expect(measured(event({}), undefined)).toBe("1.72 g");
    expect(measured(event({ rule: "engine_shutdown", detail: "engine 3", value: 10 }), undefined))
      .toBe("Engine 3, core speed 10%");
  });
  it("ignores dismissed events when ranking a flight", () => {
    const events = [event({ severity: "high", review: "dismissed" }), event({ severity: "low" })];
    expect(worst(events)).toBe("low");
    expect(worst([])).toBeNull();
  });
  it("sums up the landing", () => {
    expect(verdict(flight([]), new Map())).toMatch(/^Nothing/);
    const both = [event({}), event({ rule: "unstable_approach", detail: "bank" })];
    expect(verdict(flight(both), new Map())).toMatch(/unstable.*hard at 1\.72 g/);
  });
});
