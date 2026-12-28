import { usePathname, useSearchParams } from "next/navigation";
import { stepAt } from "./demo-steps";

/** The open step of the guided demo, or null when it is closed. */
export function useDemoStep(): number | null {
  return stepAt(usePathname(), useSearchParams().get("demo"));
}
