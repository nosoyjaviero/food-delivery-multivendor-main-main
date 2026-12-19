/** @type {import('next').NextConfig} */
const allowedDevOrigins = (process.env.ENATEGA_NEXT_ALLOWED_DEV_ORIGINS || "")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const nextConfig = {
  experimental: {
    outputFileTracingIncludes: {
      "/api/maplibre-worker": ["./node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs"],
    },
  },
};
if (allowedDevOrigins.length) {
  nextConfig.allowedDevOrigins = allowedDevOrigins;
}

export default nextConfig;
