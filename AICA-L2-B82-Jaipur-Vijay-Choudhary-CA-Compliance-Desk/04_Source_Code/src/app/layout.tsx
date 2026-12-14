import type { Metadata, Viewport } from "next";
import { ServiceWorker } from "@/components/service-worker";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "CA Compliance Desk", template: "%s · CA Compliance Desk" },
  description: "Compliance due dates and reminders for Vijay Choudhary & Associates",
  appleWebApp: { capable: true, title: "Compliance" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/icon-192.png" },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#0f766e",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en-IN"
      style={{ "--host-badge-gap": process.env.NEXT_PUBLIC_HOST_BADGE_GAP || "0px" } as React.CSSProperties}
    >
      <body>
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}
