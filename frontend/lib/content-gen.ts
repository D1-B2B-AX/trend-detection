// content-generation 백엔드(/api/content-gen) 클라이언트.
// 2단계(트렌드) 결과(localStorage "coldEmail.carry".interests = trends)를 그대로 넘기면
// 백엔드가 trend_adapter로 trend_input에 매핑한 뒤 파이프라인을 실행한다.
import { API_BASE } from "@/lib/trend";

export type SubjectVariant = { include_name: boolean; use_brackets: boolean; lead_angle: string };

export type ContentGenEmail = {
  contact_id: string;
  name: string;
  company: string;
  is_demo?: boolean;
  segment_flags: string[];
  matched_trend: string | null;
  matched_reference: string | null;
  subject: string;
  subject_candidates: string[];
  subject_variant: SubjectVariant;
  prompts?: {
    subject_system: string;
    subject_user: string;
    body_system: string;
    body_user: string;
  };
  body: string;
  cta: string;
  cta_type?: "material" | "diagnosis" | "demo";
  closing?: string;
  chatbot_ctx?: Record<string, unknown>;
  validation: { overall_pass: boolean; failed: string[] };
  attempts: number;
};

export type ContentGenSummary = {
  total_candidates: number;
  generated: number;
  validation_passed: number;
  regenerations: number;
  flag_distribution: Record<string, number>;
  subject_angle_distribution: Record<string, number>;
  reference_matched: number;
  errors: number;
};

export type ContentGenResult = {
  ok?: boolean;
  log?: string;
  generated_at?: string;
  mode?: string;
  summary?: ContentGenSummary;
  emails: ContentGenEmail[];
  errors?: { contact_id: string; error: string }[];
};

export type TrendLite = { topic: string; keywords?: string[]; evidence?: unknown[]; priority?: number };

// 2단계 타깃 샘플 1명 미리보기 항목
export type TargetPreview = {
  contact_id: string;
  name: string;
  company: string;
  job_title?: string;
  tags: string[];
  last_email_sent_at: string | null;
  gap_days: number | null;
};

// 2단계 — 선택 태그에 맞는 사람 중 발송일 기준 가중 랜덤 N명 샘플링.
export async function sampleTargets(opts: {
  discipline: string[];
  industry: string[];
  n?: number;
}): Promise<{ ok: boolean; count: number; pool: number; min_gap_days: number; targets: TargetPreview[] }> {
  const r = await fetch(`${API_BASE}/api/content-gen/sample-targets`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ discipline: opts.discipline, industry: opts.industry, n: opts.n ?? 20 }),
  });
  if (!r.ok) throw new Error(`타깃 샘플링 실패: HTTP ${r.status}`);
  return r.json();
}

export type Sender = { name: string; email: string; title: string };

export async function runContentGen(opts: {
  trends?: TrendLite[];
  target_tags?: { discipline: string[]; industry: string[] };
  target_ids?: string[];
  sender?: Sender;
  mock?: boolean;
  limit?: number;
}): Promise<ContentGenResult> {
  const r = await fetch(`${API_BASE}/api/content-gen/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trends: opts.trends ?? null,
      target_tags: opts.target_tags ?? null,
      target_ids: opts.target_ids ?? null,
      sender: opts.sender ?? null,
      mock: opts.mock ?? false,
      limit: opts.limit ?? 20,
    }),
  });
  if (!r.ok) throw new Error(`content-gen 실행 실패: HTTP ${r.status}`);
  return r.json();
}

export type StreamMsg =
  | { type: "log"; line: string }
  | { type: "email"; email: ContentGenEmail }
  | { type: "done"; result: ContentGenResult };

// 라이브 스트리밍 — NDJSON을 한 줄씩 읽어 onMsg로 전달(사람별 생성 실시간).
export async function streamContentGen(
  opts: {
    trends?: TrendLite[];
    target_tags?: { discipline: string[]; industry: string[] };
    target_ids?: string[];
    exact?: boolean;
    sender?: Sender;
    mock?: boolean;
    limit?: number;
  },
  onMsg: (m: StreamMsg) => void,
): Promise<void> {
  const r = await fetch(`${API_BASE}/api/content-gen/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trends: opts.trends ?? null,
      target_tags: opts.target_tags ?? null,
      target_ids: opts.target_ids ?? null,
      exact: opts.exact ?? false,
      sender: opts.sender ?? null,
      mock: opts.mock ?? false,
      limit: opts.limit ?? 20,
    }),
  });
  if (!r.ok || !r.body) throw new Error(`스트리밍 실패: HTTP ${r.status}`);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let nl: number;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl);
      buf = buf.slice(nl + 1);
      if (line.trim()) {
        try {
          onMsg(JSON.parse(line) as StreamMsg);
        } catch {
          /* 부분 라인 무시 */
        }
      }
    }
  }
}

export async function getContentGenResult(): Promise<ContentGenResult> {
  const r = await fetch(`${API_BASE}/api/content-gen/result`);
  if (!r.ok) throw new Error(`결과 조회 실패: HTTP ${r.status}`);
  return r.json();
}

// ── 랜딩 상담 챗봇 ──────────────────────────────────────────────
// 답변 엔진은 content-generation/chatbot_qa.py (백엔드 /api/content-gen/chatbot-ask).
export type ChatbotAskResult = { answer: string; follow_ups: string[] };

export async function askChatbot(payload: {
  question: string;
  product?: string;
  curriculum?: string;
  topic?: string;
  cta?: string;
  qa_context?: string;
  history?: { role: string; text: string }[];
}): Promise<ChatbotAskResult> {
  try {
    const r = await fetch(`${API_BASE}/api/content-gen/chatbot-ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const d = await r.json();
    return { answer: d.answer || "", follow_ups: d.follow_ups || [] };
  } catch {
    return {
      answer: `${payload.product || "Day1 기업교육 솔루션"} 관련 자세한 내용은 담당자가 안내드리겠습니다. 아래 문의를 남겨주세요.`,
      follow_ups: ["도입 사례가 있나요?", payload.cta || "도입 상담 신청"],
    };
  }
}
