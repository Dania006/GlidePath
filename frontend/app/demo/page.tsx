import { redirect } from "next/navigation";
import { get } from "@/lib/api";
import { DEMO_FLIGHT, demoLink } from "@/lib/demo-steps";

export const dynamic = "force-dynamic";

/** A short address to share, which opens the guided demo. */
export default async function DemoPage() {
  await get(`/flights/${DEMO_FLIGHT}`); // shows the not-found page when the flight is not loaded
  redirect(demoLink(1));
}
