import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  devIndicators: false,
  distDir: process.env.NEXT_DIST_DIR || ".next",
  async rewrites() {
    const backend = (process.env.API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    return [{source:"/api/:path*", destination:`${backend}/api/:path*`}];
  },
  turbopack: {rules:{"*.css":{loaders:["@tailwindcss/turbopack"], as:"*.css"}}},
};
export default nextConfig;
