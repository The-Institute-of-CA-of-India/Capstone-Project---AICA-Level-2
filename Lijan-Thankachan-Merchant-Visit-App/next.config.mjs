/** @type {import('next').NextConfig} */
const desktop = process.env.DESKTOP === "1";

const nextConfig = {
  reactStrictMode: true,
  images: { unoptimized: true },
  // Desktop build: plain static files that the Electron shell serves locally
  ...(desktop ? { output: "export", trailingSlash: true } : {
    async headers() {
      return [{ source: "/sw.js", headers: [
        { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
        { key: "Service-Worker-Allowed", value: "/" },
      ] }];
    },
  }),
};
export default nextConfig;
