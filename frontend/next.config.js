/** @type {import('next').NextConfig} */
const withBundleAnalyzer = require('@next/bundle-analyzer')({
  enabled: process.env.ANALYZE === 'true',
});

const nextConfig = {
  // Enable static exports for Hostinger deployment
  output: 'export',

  // Disable image optimization for static export
  images: {
    unoptimized: true,
  },

  // Environment variables (public)
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || 'https://api.strategy-investor.com',
    NEXT_PUBLIC_APP_NAME: 'Strategy Investor',
    NEXT_PUBLIC_APP_VERSION: '5.3.0',
  },

  // Trailing slashes for static hosting compatibility
  trailingSlash: true,

  // Strict mode for React
  reactStrictMode: true,

  // Compiler options
  compiler: {
    removeConsole: process.env.NODE_ENV === 'production'
      ? { exclude: ['error', 'warn'] }
      : false,
  },
};

module.exports = withBundleAnalyzer(nextConfig);
