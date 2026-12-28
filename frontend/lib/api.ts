import { notFound } from "next/navigation";

const base = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** Read from the API on the server. A missing record shows the not-found page. */
export async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${base}/api${path}`, { cache: "no-store" });
  if (res.status === 404) notFound();
  if (!res.ok) throw new Error(`The API answered ${res.status} for ${path}`);
  return res.json() as Promise<T>;
}

/** Like get, but a missing record is an expected answer. */
export async function getOrNull<T>(path: string): Promise<T | null> {
  const res = await fetch(`${base}/api${path}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`The API answered ${res.status} for ${path}`);
  return res.json() as Promise<T>;
}
