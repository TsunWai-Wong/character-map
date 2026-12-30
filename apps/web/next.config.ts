import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  // Plain files in out/, which the API serves in the Mac app.
  output: "export",
  images: { unoptimized: true },
  transpilePackages: ["@workspace/ui"],
  // The floating panels fill every corner; errors still surface without the badge.
  devIndicators: false,
}

export default nextConfig
