"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Waiting } from "./Waiting";

const pages = [
  { href: "/", name: "Flights" },
  { href: "/model", name: "Model" },
  { href: "/limits", name: "Limits" },
];

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Main">
      {pages.map((p) => {
        const here = p.href === "/" ? path === "/" || path.startsWith("/flights") : path === p.href;
        return (
          <Link key={p.href} href={p.href} aria-current={here ? "page" : undefined}>
            {p.name}
            <Waiting />
          </Link>
        );
      })}
    </nav>
  );
}
