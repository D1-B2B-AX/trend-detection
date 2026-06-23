"use client";

// 데모용 간단 프로필(로그인) — 실제 인증/세션 없이 localStorage에 보관.
// 발송 SMTP 자격, 콜드메일 서명(성함·직급), 주간 리포트 수신자로 쓰인다.
import { useSyncExternalStore } from "react";

export type Profile = {
  email: string;
  name: string;
  title: string; // 직급/직함 — 콜드메일 서명에 사용
  smtpAppPassword: string; // Gmail 앱 비밀번호 (발송용)
};

const KEY = "auth.profile";
const listeners = new Set<() => void>();

function read(): Profile | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Profile) : null;
  } catch {
    return null;
  }
}

let cache: Profile | null = read();

export function getProfile(): Profile | null {
  return cache;
}

export function saveProfile(p: Profile): void {
  cache = p;
  if (typeof window !== "undefined") window.localStorage.setItem(KEY, JSON.stringify(p));
  listeners.forEach((l) => l());
}

export function clearProfile(): void {
  cache = null;
  if (typeof window !== "undefined") window.localStorage.removeItem(KEY);
  listeners.forEach((l) => l());
}

// React 구독 훅 — 로그인/로그아웃 시 컴포넌트 자동 갱신.
export function useProfile(): Profile | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => cache,
    () => null,
  );
}
