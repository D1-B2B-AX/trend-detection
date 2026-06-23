import "./globals.css";
import type { Metadata } from "next";
import { TopNav } from "@/components/shared/TopNav";

export const metadata: Metadata = {
  title: "콜드메일 파이프라인 — Day1 Company",
  description: "Day1 Company AI-Native 마케팅 파이프라인 데모",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className="min-h-screen font-sans antialiased">
        <TopNav />
        {children}
      </body>
    </html>
  );
}
