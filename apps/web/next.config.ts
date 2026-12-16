import type { NextConfig } from "next";

const apiInternalUrl = (process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);
const tilerInternalUrl = (process.env.TILER_INTERNAL_URL ?? "http://127.0.0.1:8081").replace(
  /\/+$/,
  "",
);

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiInternalUrl}/api/:path*`,
      },
      {
        source: "/tiles/:path*",
        destination: `${tilerInternalUrl}/tiles/:path*`,
      },
    ];
  },
};

export default nextConfig;
