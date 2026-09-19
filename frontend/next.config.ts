// Next.js configuration: same-origin API proxy, standalone output for the Docker
// image, allow-list of remote image hosts, and a conservative security-header set.
import type { NextConfig } from "next";

// Applied to every route. Deliberately no Content-Security-Policy: one would have to
// be audited against the MSE background player and the inline styles first.
const securityHeaders = [
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
    // Proxies "/api/v1/*" to the backend so the browser only ever talks to its own
    // origin. Next bakes rewrites into the build, so API_PROXY_TARGET must be set at
    // build time (or when running `next dev`), not when the server starts; this is
    // why the Dockerfile passes it as a build arg. Without it, production builds emit
    // no rewrite and the browser resolves the API URL itself (see src/lib/config.ts).
    async rewrites() {
        const proxyTarget =
            process.env.API_PROXY_TARGET ||
            (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : null);

        if (!proxyTarget) {
            return [];
        }

        return [
            {
                source: "/api/v1/:path*",
                destination: `${proxyTarget.replace(/\/+$/, "")}/api/v1/:path*`,
            },
        ];
    },

    async headers() {
        return [
            {
                source: "/:path*",
                headers: securityHeaders,
            },
        ];
    },

    output: "standalone",
    images: {
        remotePatterns: [
            {
                protocol: "http",
                hostname: "localhost",
                port: "54321",
                pathname: "/storage/v1/object/**",
            },
            {
                protocol: "http",
                hostname: "127.0.0.1",
                port: "54321",
                pathname: "/storage/v1/object/**",
            },
            {
                protocol: "https",
                hostname: "**.supabase.co",
                pathname: "/storage/v1/object/**",
            },
            {
                protocol: "https",
                hostname: "replicate.delivery",
                pathname: "/**",
            },
            {
                protocol: "https",
                hostname: "**.r2.dev",
                pathname: "/**",
            },
        ],
    },
};

export default nextConfig;
