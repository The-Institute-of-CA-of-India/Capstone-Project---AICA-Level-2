import type { MetadataRoute } from "next";

/**
 * Web app manifest (served at /manifest.webmanifest). With the service worker
 * in public/sw.js it makes InsureGuard installable as an app (PWA) from Chrome
 * or Edge on desktop and Android, and "Add to Home Screen" on iPhone.
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "InsureGuard - Insurance programme control tower",
    short_name: "InsureGuard",
    description: "Policies, renewals, premium, claims and AI policy analysis for a corporate risk cell. Synthetic data only.",
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#f8fafc",
    theme_color: "#0f9f8b",
    categories: ["finance", "business", "productivity"],
    lang: "en-IN",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Renewals", short_name: "Renewals", url: "/renewals", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Claims", short_name: "Claims", url: "/claims", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Assistant", short_name: "Assistant", url: "/assistant", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
