import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  devIndicators: false,
  // Clip uploads go through the /api rewrite; this must stay above FastAPI's 300 MB limit.
  // proxyTimeout: the default 30 s can cut off a large clip upload (or its server-side probe) and
  // surface as "Backend not running".
  experimental: {proxyClientMaxBodySize:"310mb", proxyTimeout:10 * 60 * 1000},
  distDir: process.env.NEXT_DIST_DIR || ".next",
  async rewrites() {
    const backend = (process.env.API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    return [
      {source:"/api/auth/youtube/:path*", destination:`${backend}/auth/youtube/:path*`},
      {source:"/api/:path*", destination:`${backend}/api/:path*`},
    ];
  },
  turbopack: {rules:{"*.css":{loaders:["@tailwindcss/turbopack"], as:"*.css"}}},
};
export default nextConfig;
