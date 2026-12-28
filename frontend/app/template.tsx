import type { ReactNode } from "react";

/** Made anew for each page, so every page fades in. */
export default function Template({ children }: { children: ReactNode }) {
  return <div className="page">{children}</div>;
}
