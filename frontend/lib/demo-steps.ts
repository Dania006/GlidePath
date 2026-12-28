/** A real approach that goes wrong in an easy way to follow. The backend always loads it. */
export const DEMO_FLIGHT = "652200204151446";

/** Sent by the demo to play the current part of the replay from its start. */
export const PLAY_AGAIN = "glidepath:play-again";

const FLIGHT = `/flights/${DEMO_FLIGHT}`;

export interface Step {
  path: string;
  title: string;
  text: string;
  /** The data-demo name of the part of the page this step is about. Small screens prefer "name-small". */
  target?: string;
  /** Seconds of the recording to play. */
  clip?: readonly [from: number, to: number];
}

export const STEPS: readonly Step[] = [
  {
    path: "/",
    title: "Every flight leaves a record",
    text: "Airliners record their speed, height and hundreds of other readings as they fly. Airlines search those recordings for risky moments, so they can fix a habit before it causes an accident. Glidepath does this with real recordings published by NASA.",
  },
  {
    path: "/",
    target: "overlay",
    title: "Hundreds of landings on one runway",
    text: "Each line is one plane coming down to land, seen from the side. The dotted line is the ideal slope. Blue planes had settled by 500 feet above the ground. Pink ones had not: they were still too fast, off the slope or sinking too quickly.",
  },
  {
    path: "/",
    target: "found",
    title: "What the checks found",
    text: "Every flight is checked against 19 safety limits. This list shows how many flights went past each one. Next, we'll open a single flight and watch it happen.",
  },
  {
    path: FLIGHT,
    target: "instruments",
    clip: [0, 0],
    title: "Meet one real flight",
    text: "This plane is flying from Gulfport to Memphis and is less than three minutes from landing. This is a simple version of what the pilots see: speed on the left, height on the right, and the horizon in the middle.",
  },
  {
    path: FLIGHT,
    target: "replay",
    clip: [0, 60],
    title: "It stays high for too long",
    text: "Watch the height line. The plane flies level at about 1,700 feet while the ideal slope drops away beneath it. By the time it starts down, it is well above where it should be.",
  },
  {
    path: FLIGHT,
    target: "replay",
    clip: [60, 105],
    title: "Now it has to dive",
    text: "To get back to the slope, it drops at about 1,800 feet a minute. The limit near the ground is 1,000. Diving also makes it hard to slow down, so it is too fast as well.",
  },
  {
    path: FLIGHT,
    target: "replay",
    clip: [105, 159],
    title: "500 feet is the deadline",
    text: "By now everything should be steady. If it isn't, the safe choice is to climb away and try again. This plane is still too fast and sinking too quickly, but it carries on. It settles in the last 300 feet and lands.",
  },
  {
    path: FLIGHT,
    target: "findings",
    title: "Glidepath caught all of it",
    text: "It raised four findings, each with the measurement and why it matters. At an airline, a safety analyst would replay the moment, then confirm or dismiss each one.",
  },
  {
    path: "/model",
    target: "model",
    title: "A second opinion from machine learning",
    text: "Limits only catch what someone thought to write down. So a model learned what normal landings look like, and points out the odd ones. It rated the flight you just watched more unusual than 99.9% of normal landings. It is good at spotting late flaps and weak on speed, where a simple limit does better.",
  },
  {
    path: "/model",
    title: "Now try it yourself",
    text: "Python reads and checks the recordings, PostgreSQL stores them, FastAPI serves them and Next.js draws what you see. Pick any flight and press Play to replay its landing.",
  },
];

export const demoLink = (n: number) => `${STEPS[n - 1]!.path}?demo=${n}`;

/** Read the step number from the address, so reload, Back and shared links all work. */
export function stepAt(path: string, demo: string | null): number | null {
  const n = Number(demo);
  return STEPS[n - 1]?.path === path ? n : null;
}
