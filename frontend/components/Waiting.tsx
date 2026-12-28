"use client";

import { useLinkStatus } from "next/link";

/** A line under a link while its page loads. Place it inside the Link. */
export function Waiting() {
  const { pending } = useLinkStatus();
  return <i className="waiting" data-on={pending || undefined} aria-hidden />;
}
