// 발송·추적(4단계) 백엔드(/api/send) 클라이언트.
// content-generation 결과(ContentGenEmail)를 발송 큐로 내보내고, 추적 서버 행동 로그를 중계한다.
import { API_BASE } from "@/lib/trend";
import type { ContentGenEmail } from "@/lib/content-gen";

// 발송 큐 항목 — content-generation 이메일 1건 + 수신주소/승인 여부.
export type SendItem = {
  person_id: string;
  content: ContentGenEmail;
  approved: boolean;
  to_email?: string | null;
};

export type TrackingSend = {
  send_id: string;
  people_id: string | null;
  archetype: string | null;
  subject: string | null;
  status: string;
  events: { event_type: string; event_detail: string; occurred_at: string }[];
};

export async function exportForSend(
  items: SendItem[],
): Promise<{ ok: boolean; count: number; path: string }> {
  const r = await fetch(`${API_BASE}/api/send/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export type SendConfig = {
  gmail_user?: string;
  gmail_app_password?: string;
  tracking_base_url?: string;
  to_email?: string;
  sender_name?: string;
};

export async function sendNow(
  items: SendItem[],
  config: SendConfig = {},
): Promise<{ ok: boolean; dry_run: boolean; adapter: string; send: string }> {
  const r = await fetch(`${API_BASE}/api/send/send`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items, ...config }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function simulateEvent(
  sendId: string,
  eventType: "open" | "click",
): Promise<{ ok: boolean; error?: string }> {
  const r = await fetch(`${API_BASE}/api/send/simulate-event`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ send_id: sendId, event_type: eventType }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function simulateBehavior(): Promise<{ ok: boolean; fired?: number; error?: string }> {
  const r = await fetch(`${API_BASE}/api/send/simulate`, { method: "POST" });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

// 시연 모드(허브 토글)면 백엔드가 항상 동일한 in-memory 데모 이력을 반환하게 demo 플래그 부착.
function demoOn(): boolean {
  return typeof window !== "undefined" && window.localStorage.getItem("demo.fast") === "1";
}
function demoQuery(): string {
  return demoOn() ? "?demo=1" : "";
}

export async function getTrackingEvents(): Promise<{ ok: boolean; events: TrackingSend[]; error?: string }> {
  const r = await fetch(`${API_BASE}/api/send/events${demoQuery()}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function getTunnelUrl(): Promise<string> {
  try {
    const r = await fetch(`${API_BASE}/api/send/tunnel`);
    if (!r.ok) return "";
    return (await r.json()).url || "";
  } catch {
    return "";
  }
}

export async function clearTrackingEvents(): Promise<{ ok: boolean; deleted: number }> {
  const r = await fetch(`${API_BASE}/api/send/clear-events`, { method: "POST" });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export type WeeklyReportResult = {
  ok: boolean;
  sent?: boolean;
  dry_run?: boolean;
  path?: string;
  to?: string;
  error?: string;
  summary?: Record<string, number>;
  insights?: string[];
  actions?: string[];
  engine?: string; // "AI" | "rule"
};

export type ReportMetric = { cat: string; name: string; value: number; score: number };
export type ReportSummary = {
  ok: boolean;
  error?: string;
  grade?: string;
  overall?: number;
  summary?: Record<string, number>;
  metrics?: ReportMetric[];
  insights?: string[];
};

/** 허브 미리보기용 경량 리포트 데이터(등급·게이지·규칙 인사이트). PDF/메일/Pro 없음. */
export async function getReportSummary(): Promise<ReportSummary> {
  const r = await fetch(`${API_BASE}/api/send/report-summary${demoQuery()}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

/** 주간 리포트 — 추적 피드백 집계 → PDF → 담당자 메일(앱비번 없으면 DRY-RUN 파일 저장). */
export async function generateWeeklyReport(sender: {
  sender_name: string;
  sender_email: string;
  smtp_app_password: string;
}): Promise<WeeklyReportResult> {
  const r = await fetch(`${API_BASE}/api/send/weekly-report`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...sender, days: 7, demo: demoOn() }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

/** 랜딩 챗봇 질의를 행동 시그널로 기록(추적 서버 프록시). best-effort. */
export async function logChatbotQuery(peopleId: string, question: string, answer = ""): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/send/chatbot-event`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ people_id: peopleId, question, answer }),
    });
  } catch {
    /* best-effort */
  }
}
