"use client";

// 라우트 이동/언마운트와 무관하게 살아남는 모듈 레벨 실행 스토어.
// 파이프라인 SSE 루프가 여기서 돌고, 페이지는 useSyncExternalStore로 구독만 한다.
// → 페이지를 떠나도 실행이 계속되고, 다시 와도 진행상황이 그대로 보인다.
// → 참조 데이터(tags/channels 등)는 한 번만 로드·캐시해서 재진입 시 재요청(로딩 멈춤) 방지.

import { useSyncExternalStore } from "react";

import {
  type Channel,
  type Stage,
  type Tags,
  type Trend,
  getChannels,
  getHealth,
  getTags,
  runPipeline,
} from "@/lib/trend";
import {
  type ContentGenEmail,
  type ContentGenResult,
  type Sender,
  getContentGenResult,
  streamContentGen,
} from "@/lib/content-gen";

export type StageState = {
  status: "idle" | "running" | "done" | "error";
  logs: string[];
  summary?: Record<string, any>;
  payload?: Record<string, any>;
};

const TREND_STAGES: Stage[] = ["fetch", "parse", "extract", "discover"];

function emptyStages<T extends string>(keys: T[]): Record<T, StageState> {
  const out = {} as Record<T, StageState>;
  for (const k of keys) out[k] = { status: "idle", logs: [] };
  return out;
}

type TrendLog = { stage: Stage; message: string; ts: string };

export type RunState = {
  ref: {
    loaded: boolean;
    loading: boolean;
    tags: Tags | null;
    channels: Channel[];
    llmMode: string;
    models: { tag?: string; gate?: string };
    error: string | null;
  };
  trend: {
    running: boolean;
    stages: Record<Stage, StageState>;
    activeStage: Stage | null;
    logs: TrendLog[];
    trends: Trend[];
    newChannels: Channel[];
    error: string | null;
    hasRun: boolean;
  };
  // 3단계 콘텐츠 생성 — 모듈 레벨에서 돌아 페이지를 떠나도 계속 실행된다(2단계와 동일).
  contentgen: {
    running: boolean;
    logs: string[];
    liveEmails: ContentGenEmail[];
    result: ContentGenResult | null;
    error: string | null;
  };
};

let state: RunState = {
  ref: { loaded: false, loading: false, tags: null, channels: [], llmMode: "...", models: {}, error: null },
  trend: { running: false, stages: emptyStages(TREND_STAGES), activeStage: null, logs: [], trends: [], newChannels: [], error: null, hasRun: false },
  contentgen: { running: false, logs: [], liveEmails: [], result: null, error: null },
};

const listeners = new Set<() => void>();
function set(updater: (s: RunState) => RunState) {
  state = updater(state);
  listeners.forEach((l) => l());
}
function subscribe(l: () => void) {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
}
const getSnapshot = () => state;

export function useRunStore(): RunState {
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}

// 실행 취소용 AbortController
let trendAbort: AbortController | null = null;
export function cancelTrendRun() {
  trendAbort?.abort();
}

function isAbort(e: any) {
  return e?.name === "AbortError";
}
function cancelLog(ts: string) {
  return { message: "⏹ 실행이 취소되었습니다.", ts };
}

// ---- reference data (once) -------------------------------------------------
export async function ensureRefData() {
  if (state.ref.loaded || state.ref.loading) return;
  set((s) => ({ ...s, ref: { ...s.ref, loading: true, error: null } }));
  try {
    const [t, c, h] = await Promise.all([getTags(), getChannels(), getHealth()]);
    set((s) => ({
      ...s,
      ref: {
        ...s.ref,
        loaded: true,
        loading: false,
        tags: t,
        channels: c,
        llmMode: h.llm_mode,
        models: { tag: h.tag_model, gate: h.gate_model },
      },
    }));
  } catch (e: any) {
    set((s) => ({ ...s, ref: { ...s.ref, loading: false, error: `백엔드 연결 실패: ${e.message}` } }));
  }
}

export async function refreshChannels() {
  try {
    const c = await getChannels();
    set((s) => ({ ...s, ref: { ...s.ref, channels: c } }));
  } catch {
    /* ignore */
  }
}

// ---- trend pipeline --------------------------------------------------------
export async function startTrendRun(body: {
  discipline: string[];
  industry: string[];
  dataSource: "mock" | "rss";
  demoMode: boolean;
}) {
  if (state.trend.running) return;
  trendAbort = new AbortController();
  set((s) => ({
    ...s,
    trend: { running: true, stages: emptyStages(TREND_STAGES), activeStage: null, logs: [], trends: [], newChannels: [], error: null, hasRun: true },
  }));
  try {
    for await (const ev of runPipeline(
      {
        discipline: body.discipline,
        industry: body.industry,
        data_source: body.dataSource,
        persist: true,
        demo_mode: body.demoMode,
      },
      trendAbort.signal,
    )) {
      if (ev.type === "stage_start") {
        set((s) => ({ ...s, trend: { ...s.trend, activeStage: ev.stage, stages: { ...s.trend.stages, [ev.stage]: { ...s.trend.stages[ev.stage], status: "running" } } } }));
      } else if (ev.type === "log") {
        set((s) => ({
          ...s,
          trend: { ...s.trend, logs: [...s.trend.logs, { stage: ev.stage, message: ev.message, ts: ev.ts }], stages: { ...s.trend.stages, [ev.stage]: { ...s.trend.stages[ev.stage], logs: [...s.trend.stages[ev.stage].logs, ev.message] } } },
        }));
      } else if (ev.type === "stage_done") {
        set((s) => ({ ...s, trend: { ...s.trend, stages: { ...s.trend.stages, [ev.stage]: { ...s.trend.stages[ev.stage], status: "done", summary: ev.summary, payload: ev.payload } } } }));
      } else if (ev.type === "cycle_done") {
        const isFinal = typeof ev.total_cycles === "number" && typeof ev.cycle_index === "number" ? ev.cycle_index >= ev.total_cycles : true;
        if (!isFinal) continue;
        set((s) => ({ ...s, trend: { ...s.trend, trends: ev.trends, newChannels: ev.new_channels } }));
        if (typeof window !== "undefined") {
          window.localStorage.setItem("coldEmail.carry", JSON.stringify({ discipline: body.discipline, industry: body.industry, interests: ev.trends, ts: new Date().toISOString() }));
        }
      } else if (ev.type === "error") {
        set((s) => ({ ...s, trend: { ...s.trend, error: ev.message } }));
      }
    }
    await refreshChannels();
  } catch (e: any) {
    if (isAbort(e)) {
      set((s) => ({ ...s, trend: { ...s.trend, logs: [...s.trend.logs, { stage: s.trend.activeStage ?? "fetch", ...cancelLog(new Date().toISOString()) }] } }));
    } else {
      set((s) => ({ ...s, trend: { ...s.trend, error: `파이프라인 실패: ${e.message}` } }));
    }
  } finally {
    trendAbort = null;
    set((s) => ({ ...s, trend: { ...s.trend, running: false, activeStage: null } }));
  }
}

// ---- content generation (3단계) -------------------------------------------
// 모듈 레벨에서 스트리밍을 돌리므로 페이지를 떠나도 생성이 계속된다(컴포넌트 언마운트와 무관).
export async function startContentGen(opts: {
  trends?: { topic: string }[];
  target_tags?: { discipline: string[]; industry: string[] };
  target_ids?: string[];
  exact?: boolean;
  sender?: Sender;
  limit?: number;
}) {
  if (state.contentgen.running) return;
  set((s) => ({ ...s, contentgen: { running: true, logs: [], liveEmails: [], result: null, error: null } }));
  try {
    await streamContentGen(opts, (m) => {
      if (m.type === "log") {
        set((s) => ({ ...s, contentgen: { ...s.contentgen, logs: [...s.contentgen.logs, m.line] } }));
      } else if (m.type === "email") {
        set((s) => ({ ...s, contentgen: { ...s.contentgen, liveEmails: [...s.contentgen.liveEmails, m.email] } }));
      } else if (m.type === "done") {
        set((s) => ({ ...s, contentgen: { ...s.contentgen, result: m.result } }));
      }
    });
  } catch (e: any) {
    set((s) => ({ ...s, contentgen: { ...s.contentgen, error: `생성 실패: ${e.message}` } }));
  } finally {
    set((s) => ({ ...s, contentgen: { ...s.contentgen, running: false } }));
  }
}

// 마지막 생성 결과를 한 번 로드(스토어에 결과가 없고 실행 중도 아닐 때) — 재진입 시 결과 유지.
export async function hydrateContentgen() {
  if (state.contentgen.running || state.contentgen.result) return;
  try {
    const r = await getContentGenResult();
    if (r?.emails?.length) set((s) => ({ ...s, contentgen: { ...s.contentgen, result: r } }));
  } catch {
    /* ignore */
  }
}
