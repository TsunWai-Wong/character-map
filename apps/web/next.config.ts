import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  transpilePackages: ["@workspace/ui"],
  // The floating panels fill every corner; errors still surface without the badge.
  devIndicators: false,
}

export default nextConfig
