"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useProfile } from "@/lib/auth";

const NAV = [
  { href: "/", label: "허브" },
  { href: "/trend-detection", label: "트렌드 동향 파악" },
  { href: "/cold-email", label: "콜드메일 작성" },
  { href: "/send-tracking", label: "발송·추적" },
];

export function TopNav() {
  const pathname = usePathname();
  const profile = useProfile();
  return (
    <nav className="border-b border-line bg-white">
      <div className="max-w-7xl mx-auto px-6 md:px-10 flex items-center gap-1 h-12">
        <span className="text-xs font-semibold text-accent mr-3 whitespace-nowrap">
          Day1 · 콜드메일 파이프라인
        </span>
        {NAV.map((item) => {
          const active =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={
                "text-sm px-3 py-1.5 rounded-md transition whitespace-nowrap " +
                (active ? "bg-accent text-white" : "text-mute hover:bg-soft")
              }
            >
              {item.label}
            </Link>
          );
        })}
        <Link
          href="/login"
          className={
            "ml-auto text-sm px-3 py-1.5 rounded-md transition whitespace-nowrap " +
            (pathname.startsWith("/login") ? "bg-accent text-white" : "text-mute hover:bg-soft")
          }
          title={profile ? "프로필 수정" : "회원가입 / 로그인"}
        >
          {profile ? `${profile.name}님` : "로그인"}
        </Link>
      </div>
    </nav>
  );
}
