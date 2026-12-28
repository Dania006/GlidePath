export type Severity = "low" | "medium" | "high";
export type ReviewState = "open" | "confirmed" | "dismissed";

export interface FlightEvent {
  id: number;
  flight_id: string;
  rule: string;
  severity: Severity;
  start_s: number;
  end_s: number;
  peak_s: number;
  value: number;
  limit: number | null;
  height: number | null;
  detail: string;
  review: ReviewState;
  review_note: string;
}

export interface Flight {
  id: string;
  source: "nasa" | "simulated";
  tail: string;
  recorded_at: string;
  takeoff_s: number;
  touchdown_s: number;
  origin: string | null;
  destination: string | null;
  runway: string | null;
  /** Null when only the final approach was published. */
  max_altitude: number | null;
  touchdown_g: number | null;
  nasa_label: string | null;
  reference_speed: number;
  stable: boolean;
  go_arounds: number;
  anomaly_score: number | null;
  anomaly_reasons: { top: { parameter: string; share: number }[] } | null;
  events: FlightEvent[];
}

export interface Rule {
  key: string;
  title: string;
  why: string;
  unit: string;
  limits: number[];
  seconds: number;
  descending: boolean;
  basis: "airbus" | "easa" | "us" | "project";
}

export interface Overview {
  flights: number;
  aircraft: number;
  stable: number;
  simulated: number;
  with_high_events: number;
  open_events: number;
  failures: number;
  first: string | null;
  last: string | null;
  by_rule: { rule: string; severity: Severity; flights: number }[];
  by_month: { month: string; flights: number; unstable: number }[];
  by_runway: { airport: string; runway: string; flights: number; unstable: number }[];
}

export interface Profiles {
  step_nm: number;
  profiles: {
    id: string;
    tail: string;
    destination: string | null;
    stable: boolean;
    heights: number[];
  }[];
}

export interface ModelReport {
  trained_at: string;
  dataset: {
    approaches: number;
    aircraft: number;
    classes: Record<string, number>;
    train: number;
    choose: number;
    test: number;
    test_aircraft: string[];
  };
  deployed: string;
  chance_precision: number;
  models: {
    name: string;
    auc: number;
    average_precision: number;
    false_alarms: number;
    found: number;
    found_by_class: Record<string, number>;
  }[];
  supervised: { name: string; recall: Record<string, number>; precision: Record<string, number> };
  rules?: Record<
    string,
    { rules: string[]; approaches: number; found: number; nominal_flagged: number }
  >;
}

export interface Series {
  start: number;
  channels: Record<string, number[]>;
}
