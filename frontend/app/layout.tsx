import "@fontsource/b612/400.css";
import "@fontsource/b612/700.css";
import "./globals.css";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { Demo } from "@/components/Demo";
import { Nav } from "@/components/Nav";

export const metadata: Metadata = {
  title: { default: "Glidepath", template: "%s | Glidepath" },
  description: "Finds risky moments in NASA flight recordings and replays them.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <div className="wrap">
            <Link href="/" className="brand">
              <svg width="30" height="20" viewBox="0 0 30 20" aria-hidden>
                <path d="M1 3 L25 17" stroke="var(--route)" strokeWidth="2.5" fill="none" />
                <path d="M18 17.5 H30" stroke="currentColor" strokeWidth="3" />
              </svg>
              Glidepath
            </Link>
            <Nav />
          </div>
        </header>
        <main className="wrap">{children}</main>
        <Suspense>
          <Demo />
        </Suspense>
      </body>
    </html>
  );
}
