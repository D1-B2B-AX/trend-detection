"use client";

import { useState } from "react";

import type { Stage } from "@/lib/trend";
import type { StageState } from "@/components/trend/StageCard";

type Props = {
  stages: Record<Stage, StageState>;
};

export function DevPanel({ stages }: Props) {
  return (
    <div className="rounded-xl border border-dashed border-line bg-soft p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-[11px] uppercase tracking-wider text-mute font-semibold">DEV</div>
          <h3 className="text-sm font-semibold text-ink">개발자 모드 — 원본 데이터 인스펙터</h3>
          <p className="text-[11px] text-mute mt-0.5">
            각 모듈의 stage_done 페이로드를 펼쳐 보여줍니다. 채널별 수집 개수, 정제 통과 문서, 문서별 추출 토픽·키워드, 모듈4 신규 채널 편입.
            (우선순위 점수 산출 과정은 아래 주제 추출 결과의 각 주제를 펼치면 표시됩니다.)
          </p>
        </div>
      </div>

      <FetchSection state={stages.fetch} />
      <ParseSection state={stages.parse} />
      <ExtractSection state={stages.extract} />
      <DiscoverSection state={stages.discover} />
    </div>
  );
}

function SectionShell({
  title,
  status,
  defaultOpen = true,
  children,
}: {
  title: string;
  status: StageState["status"];
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-lg border border-line bg-white">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between px-3 py-2 text-left text-sm font-medium hover:bg-soft"
      >
        <span className="flex items-center gap-2">
          <span className="text-mute">{open ? "▾" : "▸"}</span>
          {title}
          <StatusBadge status={status} />
        </span>
      </button>
      {open && <div className="border-t border-line p-3">{children}</div>}
    </div>
  );
}

function StatusBadge({ status }: { status: StageState["status"] }) {
  const label =
    status === "running" ? "수집 중" : status === "done" ? "완료" : status === "error" ? "오류" : "대기";
  const tone =
    status === "done"
      ? "bg-ok/15 text-ok border-ok/30"
      : status === "running"
      ? "bg-accent/15 text-accent border-accent/30"
      : status === "error"
      ? "bg-bad/15 text-bad border-bad/30"
      : "bg-line/40 text-mute border-line";
  return <span className={`text-[10px] px-1.5 py-0.5 rounded border ${tone}`}>{label}</span>;
}

function FetchSection({ state }: { state: StageState }) {
  const payload = state.payload || {};
  const perChannel: { channel_id: string; name: string; weight: number; count: number }[] =
    payload.per_channel_counts || [];
  const rawDocs: {
    raw_id: string;
    title: string;
    source_channel_id: string;
    channel_name?: string;
    url?: string | null;
    published_at?: string | null;
    body_preview?: string;
  }[] = payload.raw_docs || [];

  return (
    <SectionShell title="모듈 1 — 채널별 수집 현황" status={state.status}>
      {perChannel.length === 0 ? (
        <EmptyHint label="수집 결과가 아직 없습니다." />
      ) : (
        <div className="space-y-3">
          <table className="w-full text-xs">
            <thead className="text-mute border-b border-line">
              <tr>
                <th className="text-left font-medium py-1.5">채널</th>
                <th className="text-right font-medium py-1.5">가중치</th>
                <th className="text-right font-medium py-1.5">수집 문서</th>
              </tr>
            </thead>
            <tbody>
              {perChannel.map((c) => (
                <tr key={c.channel_id} className="border-b border-line/50 last:border-0">
                  <td className="py-1.5">{c.name}</td>
                  <td className="py-1.5 text-right tabular-nums text-mute">{c.weight.toFixed(2)}</td>
                  <td className="py-1.5 text-right tabular-nums font-medium">{c.count}</td>
                </tr>
              ))}
              <tr className="border-t border-line">
                <td className="py-1.5 font-medium">합계</td>
                <td></td>
                <td className="py-1.5 text-right font-bold tabular-nums">
                  {perChannel.reduce((a, b) => a + b.count, 0)}
                </td>
              </tr>
            </tbody>
          </table>

          <details className="text-xs">
            <summary className="cursor-pointer text-mute hover:text-ink">
              원본 문서 {rawDocs.length}개 펼쳐보기
            </summary>
            <ul className="mt-2 divide-y divide-line/60">
              {rawDocs.map((d, i) => (
                <li key={i} className="py-2">
                  <div className="flex items-baseline justify-between gap-2">
                    <a
                      href={d.url || "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium hover:underline text-ink truncate"
                      title={d.title}
                    >
                      {d.title || "(제목 없음)"}
                    </a>
                    <span className="text-[10px] text-mute shrink-0">{d.channel_name}</span>
                  </div>
                  {d.body_preview && (
                    <div className="text-mute mt-0.5 line-clamp-2">{d.body_preview}</div>
                  )}
                </li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </SectionShell>
  );
}

function ParseSection({ state }: { state: StageState }) {
  const payload = state.payload || {};
  const parsed: {
    doc_id: string;
    title: string;
    channel_name?: string;
    published_at?: string | null;
    body_preview?: string;
    url?: string | null;
  }[] = payload.parsed_docs || [];
  const dropped: { doc_id: string; title: string; reason?: string }[] = payload.dropped_full || [];

  return (
    <SectionShell title="모듈 2 — 정제 결과" status={state.status}>
      {parsed.length === 0 && dropped.length === 0 ? (
        <EmptyHint label="정제 결과가 아직 없습니다." />
      ) : (
        <div className="space-y-3 text-xs">
          <div className="text-mute">
            통과 <b className="text-ink">{parsed.length}</b> · 제외{" "}
            <b className="text-ink">{dropped.length}</b>
          </div>
          {dropped.length > 0 && (
            <div className="rounded border border-bad/30 bg-bad/5 p-2">
              <div className="text-[11px] font-medium text-bad mb-1">제외된 문서</div>
              <ul className="space-y-1">
                {dropped.map((d) => (
                  <li key={d.doc_id} className="flex justify-between gap-2">
                    <span className="truncate">{d.title || "(제목 없음)"}</span>
                    <span className="text-bad/80 shrink-0">{d.reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <details>
            <summary className="cursor-pointer text-mute hover:text-ink">
              통과 문서 {parsed.length}개 펼쳐보기
            </summary>
            <ul className="mt-2 divide-y divide-line/60">
              {parsed.map((d) => (
                <li key={d.doc_id} className="py-2">
                  <div className="flex items-baseline justify-between gap-2">
                    <a
                      href={d.url || "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium hover:underline text-ink truncate"
                    >
                      {d.title}
                    </a>
                    <span className="text-[10px] text-mute shrink-0">
                      {d.channel_name}
                      {d.published_at ? ` · ${d.published_at.slice(0, 10)}` : ""}
                    </span>
                  </div>
                  {d.body_preview && (
                    <div className="text-mute mt-0.5 line-clamp-2">{d.body_preview}</div>
                  )}
                </li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </SectionShell>
  );
}

function ExtractSection({ state }: { state: StageState }) {
  const payload = state.payload || {};
  const docTags: {
    doc_id: string;
    title: string;
    channel_name?: string;
    url?: string | null;
    topics: { topic: string; keywords: string[] }[];
  }[] = payload.doc_tags || [];

  const totalTopics = docTags.reduce((a, d) => a + d.topics.length, 0);

  return (
    <SectionShell title="모듈 3 — 문서별 추출 토픽·키워드" status={state.status}>
      {docTags.length === 0 ? (
        <EmptyHint label="추출 결과가 아직 없습니다." />
      ) : (
        <div className="space-y-2 text-xs">
          <div className="text-mute">
            문서 <b className="text-ink">{docTags.length}</b>개에서 토픽{" "}
            <b className="text-ink">{totalTopics}</b>개 추출
          </div>
          <ul className="divide-y divide-line/60">
            {docTags.map((d) => (
              <li key={d.doc_id} className="py-2">
                <div className="flex items-baseline justify-between gap-2">
                  <a
                    href={d.url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium hover:underline text-ink truncate"
                    title={d.title}
                  >
                    {d.title || "(제목 없음)"}
                  </a>
                  <span className="text-[10px] text-mute shrink-0">{d.channel_name}</span>
                </div>
                {d.topics.length === 0 ? (
                  <div className="text-mute italic mt-1">추출된 토픽 없음</div>
                ) : (
                  <ul className="mt-1.5 space-y-1">
                    {d.topics.map((t, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-accent shrink-0">→</span>
                        <div className="min-w-0">
                          <div className="font-medium text-ink">{t.topic}</div>
                          {t.keywords?.length > 0 && (
                            <div className="flex flex-wrap gap-1 mt-0.5">
                              {t.keywords.map((kw, j) => (
                                <span
                                  key={j}
                                  className="px-1.5 py-0.5 rounded bg-soft border border-line text-[10px] text-mute"
                                >
                                  {kw}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </SectionShell>
  );
}

function DiscoverSection({ state }: { state: StageState }) {
  const payload = state.payload || {};
  const newChannels: {
    channel_id: string;
    name: string;
    url?: string;
    weight: number;
    relevance_score?: number;
    rationale?: string;
  }[] = payload.new_channels || [];

  return (
    <SectionShell title="모듈 4 — 관련성 게이트 · 신규 채널 편입" status={state.status}>
      {newChannels.length === 0 ? (
        <EmptyHint label="이번 사이클에 편입된 신규 채널이 없습니다. (관련성 게이트 통과 후보 없음)" />
      ) : (
        <div className="space-y-2 text-xs">
          <div className="text-mute">
            관련성 게이트 통과 <b className="text-ink">{newChannels.length}</b>개 편입
          </div>
          <ul className="divide-y divide-line/60">
            {newChannels.map((c) => (
              <li key={c.channel_id} className="py-2">
                <div className="flex items-baseline justify-between gap-2">
                  <a href={c.url || "#"} target="_blank" rel="noreferrer" className="font-medium hover:underline text-ink truncate" title={c.name}>
                    {c.name}
                  </a>
                  <span className="text-[10px] text-mute tabular-nums shrink-0">
                    관련성 {(c.relevance_score ?? 0).toFixed(2)} · 가중치 {c.weight.toFixed(2)}
                  </span>
                </div>
                {c.rationale && <div className="text-mute mt-0.5">근거: {c.rationale}</div>}
              </li>
            ))}
          </ul>
          <div className="text-[11px] text-mute">
            ※ 약신호(확산 부족) 주제를 트리거로 후보 풀을 LLM 관련성 게이트로 평가 → 임계 통과분만 채널로 편입.
          </div>
        </div>
      )}
    </SectionShell>
  );
}

function EmptyHint({ label }: { label: string }) {
  return <div className="text-xs text-mute italic">{label}</div>;
}
