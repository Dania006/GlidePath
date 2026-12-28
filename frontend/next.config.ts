import type { NextConfig } from "next";

const api = process.env.API_URL ?? "http://localhost:8000";

// On Vercel, vercel.json sends /api to the backend and the build needs no server of its own.
const config: NextConfig = process.env.VERCEL ? {} : {
  output: "standalone",
  // The browser talks to this site only, so the API needs no public CORS setup.
  rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
};

export default config;
