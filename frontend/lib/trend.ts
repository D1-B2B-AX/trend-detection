export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000";

export type TagDef = { id: string; label: string; description: string };
export type Tags = { discipline: TagDef[]; industry: TagDef[] };

export type Channel = {
  channel_id: string;
  name: string;
  url: string;
  weight: number;
  origin: "seed" | "discovered";
  fetch_method: "rss" | "api" | "crawl" | "search" | "sitemap" | "naver_news" | "naver_blog" | "linkedin" | "google_news";
  tags: { discipline: string[]; industry: string[] };
  rss_url?: string | null;
  purpose?: string;
  category?: "common";
  last_fetched_at?: string | null;
  relevance_score?: number;
  rationale?: string;
};

export type Evidence = {
  doc_id: string;
  title: string;
  url?: string;
  channel_id: string;
  channel_name?: string;
  channel_weight: number;
  recency_weight: number;
  published_at?: string;
};

export type Trend = {
  topic: string;
  frequency_score: number;
  spread_score: number;
  priority: number;
  keywords: string[];
  evidence: Evidence[];
};

// step3 결과 산출 과정 — 추출된 모든 후보 주제(탈락 포함)의 점수·게이트 통과여부
export type AggTopic = {
  topic: string;
  frequency_score: number;
  spread_score: number;
  priority: number;
  evidence_count: number;
  passed: boolean;
};
export type Aggregate = { topics: AggTopic[]; min_spread: number; min_priority: number };

export type PerChannelCount = {
  channel_id: string;
  name: string;
  weight: number;
  count: number;
};

export type RawDocFull = {
  raw_id: string;
  title: string;
  source_channel_id: string;
  channel_name?: string;
  url?: string | null;
  published_at?: string | null;
  body_preview?: string;
};

export type ParsedDocFull = {
  doc_id: string;
  title: string;
  source_channel_id: string;
  channel_name?: string;
  published_at?: string | null;
  url?: string | null;
  body_preview?: string;
};

export type DroppedDoc = {
  doc_id: string;
  title: string;
  source_channel_id: string;
  reason?: string;
};

export type DocTag = {
  doc_id: string;
  title: string;
  source_channel_id?: string;
  channel_name?: string;
  url?: string | null;
  published_at?: string | null;
  topics: { topic: string; keywords: string[] }[];
};

export type PipelineEvent =
  | { type: "meta"; ts: string; llm_mode: string; data_source: string; target_tags: any; total_channels: number; max_fetch_per_cycle: number; max_cycles?: number }
  | { type: "stage_start"; ts: string; stage: Stage; title: string }
  | { type: "log"; ts: string; stage: Stage; message: string }
  | { type: "stage_done"; ts: string; stage: Stage; summary: Record<string, any>; payload: Record<string, any> }
  | { type: "cycle_done"; ts: string; trends: Trend[]; new_channels: Channel[]; stats: Record<string, number>; cycle_index?: number; total_cycles?: number }
  | { type: "error"; ts: string; message: string };

export type Stage = "fetch" | "parse" | "extract" | "discover";

export async function getTags(): Promise<Tags> {
  const r = await fetch(`${API_BASE}/api/tags`);
  return r.json();
}

export async function getChannels(): Promise<Channel[]> {
  const r = await fetch(`${API_BASE}/api/channels`);
  return r.json();
}

export async function resetChannels(): Promise<void> {
  await fetch(`${API_BASE}/api/channels/reset`, { method: "POST" });
}

export async function getHealth(): Promise<{
  ok: boolean;
  llm_mode: string;
  tag_model?: string;
  gate_model?: string;
  gen_model?: string;
}> {
  const r = await fetch(`${API_BASE}/api/health`);
  return r.json();
}

export type LinkedInStatus = {
  ok: boolean;
  exists: boolean;
  count: number;
  source?: string;
  collected_at?: string;
  disciplines?: Record<string, number>;
  industries?: Record<string, number>;
  error?: string;
};

export async function getLinkedInStatus(): Promise<LinkedInStatus> {
  const r = await fetch(`${API_BASE}/api/linkedin/status`);
  return r.json();
}

export type LinkedInCrawlEvent =
  | { type: "log"; line: string }
  | { type: "done"; code: number; status: LinkedInStatus };

/** Run the LinkedIn crawler (collect_to_cache.py) and stream NDJSON progress. */
export async function* runLinkedInCrawl(
  body: {
    mock: boolean;
    headless: boolean;
    per_tag: number;
    disciplines?: string[];
    industries?: string[];
  },
  signal?: AbortSignal,
): AsyncGenerator<LinkedInCrawlEvent> {
  const r = await fetch(`${API_BASE}/api/linkedin/crawl/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);

  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n")) !== -1) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (!line) continue;
      try {
        yield JSON.parse(line) as LinkedInCrawlEvent;
      } catch {
        // ignore malformed line
      }
    }
  }
}

/** Stream pipeline events. Uses fetch + readable stream (SSE format). */
export async function* runPipeline(
  body: {
    discipline: string[];
    industry: string[];
    data_source: "mock" | "rss";
    persist: boolean;
    demo_mode?: boolean;
  },
  signal?: AbortSignal,
): AsyncGenerator<PipelineEvent> {
  const r = await fetch(`${API_BASE}/api/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);

  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    // sse-starlette uses CRLF line terminators; normalise to LF so the same
    // splitter handles both spec variants.
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const dataLine = chunk
        .split("\n")
        .find((l) => l.startsWith("data:"));
      if (!dataLine) continue;
      const json = dataLine.slice(5).trim();
      if (!json) continue;
      try {
        yield JSON.parse(json) as PipelineEvent;
      } catch {
        // ignore malformed chunks
      }
    }
  }
}
