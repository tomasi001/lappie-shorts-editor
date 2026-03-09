import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Allow large video file uploads
  experimental: {
    serverActions: {
      bodySizeLimit: '5gb',
    },
  },
};

export default nextConfig;
