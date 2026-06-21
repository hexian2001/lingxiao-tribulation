/** @type {import('next').NextConfig} */
const BACKEND = process.env.LX_BACKEND_URL || "http://127.0.0.1:8077";

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND}/api/:path*` },
      { source: "/health", destination: `${BACKEND}/health` },
    ];
  },
  // ws 代理由浏览器直连 backend，不在 next 层处理
  env: {
    NEXT_PUBLIC_BACKEND_HTTP: BACKEND,
    NEXT_PUBLIC_BACKEND_WS: BACKEND.replace(/^http/, "ws"),
  },
};

export default nextConfig;
