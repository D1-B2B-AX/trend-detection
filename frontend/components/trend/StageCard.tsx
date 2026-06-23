"use client";

import { useEffect, useRef } from "react";

import type { Stage } from "@/lib/trend";

const STAGE_ORDER: Stage[] = ["fetch", "parse", "extract", "discover"];
const STAGE_TITLES: Record<Stage, string> = {
  fetch: "모듈 1 · 수집",
  parse: "모듈 2 · 정제",
  extract: "모듈 3 · 신호 추출",
  discover: "모듈 4 · 탐색 확장",
};

export type StageState = {
  status: "idle" | "running" | "done" | "error";
  logs: string[];
  summary?: Record<string, any>;
  payload?: Record<string, any>;
};

export function StageRail({ stages }: { stages: Record<Stage, StageState> }) {
  return (
    <div className="grid grid-cols-4 gap-3">
      {STAGE_ORDER.map((s, i) => {
        const st = stages[s];
        return (
          <div
            key={s}
            className={
              "rounded-lg border p-3 bg-white transition " +
              (st.status === "running"
                ? "border-accent ring-2 ring-accent/20"
                : st.status === "done"
                ? "border-ok/60"
                : st.status === "error"
                ? "border-bad/60"
                : "border-line")
            }
          >
            <div className="flex items-center justify-between">
              <div className="text-xs text-mute">모듈 {i + 1}</div>
              <StatusDot status={st.status} />
            </div>
            <div className="font-semibold mt-1 text-sm">{STAGE_TITLES[s]}</div>
            <div className="mt-2 text-xs text-mute">{summarize(s, st.summary)}</div>
          </div>
        );
      })}
    </div>
  );
}

function StatusDot({ status }: { status: StageState["status"] }) {
  const color =
    status === "running" ? "bg-accent animate-pulse"
    : status === "done" ? "bg-ok"
    : status === "error" ? "bg-bad"
    : "bg-line";
  return <span className={"inline-block w-2.5 h-2.5 rounded-full " + color} />;
}

function summarize(stage: Stage, s: Record<string, any> | undefined): string {
  if (!s) return "대기 중";
  switch (stage) {
    case "fetch":
      return `채널 ${s.selected_channels ?? "-"} · 문서 ${s.raw_docs ?? "-"}`;
    case "parse":
      return `통과 ${s.parsed ?? "-"} · 제외 ${s.dropped ?? "-"}`;
    case "extract":
      return `주제 ${s.topics ?? "-"}${s.top_topic ? ` · ${s.top_topic}` : ""}`;
    case "discover":
      return `신규 채널 ${s.new_channels ?? "-"}`;
  }
}

export function LogPanel({
  logs,
  active,
}: {
  logs: { stage: Stage; message: string; ts: string }[];
  active: Stage | null;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [logs.length]);

  return (
    <div
      ref={ref}
      className="rounded-lg border border-line bg-ink/95 text-soft p-3 font-mono text-xs h-72 overflow-auto scroll-thin"
    >
      {logs.length === 0 ? (
        <div className="text-mute">파이프라인 로그가 여기 표시됩니다.</div>
      ) : (
        logs.map((l, i) => (
          <div key={i} className="flex gap-2 mb-0.5">
            <span className="text-mute shrink-0">{l.ts.split("T")[1]}</span>
            <span className={"shrink-0 " + stageColor(l.stage)}>[{l.stage}]</span>
            <span className={active === l.stage ? "text-white" : "text-soft"}>{l.message}</span>
          </div>
        ))
      )}
    </div>
  );
}

function stageColor(s: Stage) {
  return s === "fetch"
    ? "text-zinc-200"
    : s === "parse"
    ? "text-zinc-400"
    : s === "extract"
    ? "text-zinc-300"
    : "text-zinc-300";
}
