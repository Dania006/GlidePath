"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode, Ref } from "react";
import { STEPS, demoLink } from "@/lib/demo-steps";
import { Waiting } from "./Waiting";

/** Goes to a step of the demo. The next page is loaded ahead, so opening it feels instant. */
export function DemoLink({ step, className, ref, children }: {
  step: number; className?: string; ref?: Ref<HTMLAnchorElement>; children: ReactNode;
}) {
  const here = usePathname() === STEPS[step - 1]!.path;
  return (
    <Link
      ref={ref}
      href={demoLink(step)}
      className={className}
      prefetch={!here}
      onNavigate={(e) => {
        if (!here) return;
        // Same page: change the address only, without asking the server for the page again.
        e.preventDefault();
        window.history.pushState(null, "", demoLink(step));
      }}
    >
      {children}
      <Waiting />
    </Link>
  );
}
