import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Ringtopia",
  description: "Slack 업무일지가 목표 건물로 자라는 나의 마을",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/ringtopia-icon-cream.svg", apple: "/ringtopia-icon-cream.svg" },
  appleWebApp: { capable: true, title: "Ringtopia", statusBarStyle: "default" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#D9EFFF",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
