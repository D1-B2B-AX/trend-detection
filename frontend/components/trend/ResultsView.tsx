"use client";

import { useState } from "react";
import type { Aggregate, Channel, Trend } from "@/lib/trend";

export function ResultsView({
  trends,
  newChannels,
  agg,
  dev = false,
}: {
  trends: Trend[];
  newChannels: Channel[];
  agg?: Aggregate;
  dev?: boolean;
}) {
  if (!trends.length && !newChannels.length) return null;
  return (
    <div className="space-y-6">
      <AggregateProcess agg={agg} />
      <TrendsTable trends={trends} dev={dev} />
      <DiscoveredChannels channels={newChannels} />
    </div>
  );
}

// 결과가 '어떻게 산출됐는지' — 추출된 모든 후보 주제가 점수화돼 게이트를 통과/탈락하는 과정.
// 2단계 결과처럼 펼쳐서 본다(기본 접힘).
function AggregateProcess({ agg }: { agg?: Aggregate }) {
  if (!agg?.topics?.length) return null;
  const passed = agg.topics.filter((t) => t.passed).length;
  return (
    <details open className="rounded-lg border border-line bg-white">
      <summary className="px-4 py-3 cursor-pointer select-none text-sm font-medium hover:bg-soft rounded-lg">
        🧮 결과 산출 과정 — 후보 {agg.topics.length}개 중 <b className="text-accent">{passed}개</b> 통과
        <span className="text-xs text-mute font-normal"> (게이트: 확산 ≥ {agg.min_spread} &amp; 우선순위 ≥ {agg.min_priority})</span>
      </summary>
      <div className="px-4 pb-4">
        <p className="text-xs text-mute mb-2">
          문서별 추출 토픽을 병합해 <b>빈도</b>(Σ 채널가중치×최신성), <b>확산</b>(언급 채널 수), <b>우선순위</b>(빈도×ln(1+확산))로
          점수화하고, 게이트를 통과한 토픽이 최종 관심분야 셋이 됩니다.
        </p>
        <table className="w-full text-xs">
          <thead className="text-mute border-b border-line">
            <tr>
              <th className="text-left font-medium py-1.5">주제</th>
              <th className="text-right font-medium py-1.5">빈도</th>
              <th className="text-right font-medium py-1.5">확산</th>
              <th className="text-right font-medium py-1.5">우선순위</th>
              <th className="text-right font-medium py-1.5">근거</th>
              <th className="text-right font-medium py-1.5">게이트</th>
            </tr>
          </thead>
          <tbody>
            {agg.topics.map((t, i) => (
              <tr key={i} className={"border-b border-line/50 last:border-0 " + (t.passed ? "" : "opacity-60")}>
                <td className="py-1.5 truncate max-w-[14rem]">{t.topic}</td>
                <td className="py-1.5 text-right tabular-nums">{t.frequency_score.toFixed(2)}</td>
                <td className="py-1.5 text-right tabular-nums">{t.spread_score}</td>
                <td className="py-1.5 text-right tabular-nums font-medium">{t.priority.toFixed(2)}</td>
                <td className="py-1.5 text-right tabular-nums text-mute">{t.evidence_count}</td>
                <td className="py-1.5 text-right">
                  {t.passed ? <span className="text-ok">✓ 통과</span> : <span className="text-bad">✗ 탈락</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function TrendsTable({ trends, dev }: { trends: Trend[]; dev: boolean }) {
  const [open, setOpen] = useState<string | null>(trends[0]?.topic ?? null);
  const maxP = Math.max(1, ...trends.map((t) => t.priority));
  return (
    <section>
      <h2 className="text-lg font-semibold mb-2">관심분야 셋 — 콘텐츠 생성 입력</h2>
      {!trends.length && <div className="text-sm text-mute">아직 결과 없음</div>}
      <div className="rounded-lg border border-line bg-white divide-y divide-line">
        {trends.map((t, idx) => {
          const isOpen = open === t.topic;
          return (
            <div key={t.topic}>
              <button
                onClick={() => setOpen(isOpen ? null : t.topic)}
                className="w-full px-4 py-3 flex items-center gap-4 text-left hover:bg-soft transition"
              >
                <span className="text-mute text-xs w-6">#{idx + 1}</span>
                <span className="font-medium flex-1">{t.topic}</span>
                <ScoreCell label="빈도" value={t.frequency_score.toFixed(2)} />
                <ScoreCell label="확산" value={String(t.spread_score)} />
                <div className="w-32 flex items-center gap-2">
                  <div className="flex-1 h-1.5 bg-line rounded-full overflow-hidden">
                    <div
                      className="h-full bg-accent"
                      style={{ width: `${Math.round((t.priority / maxP) * 100)}%` }}
                    />
                  </div>
                  <span className="text-xs tabular-nums">{t.priority.toFixed(2)}</span>
                </div>
                <span className="text-mute text-xs w-4 text-right">{isOpen ? "−" : "+"}</span>
              </button>
              {isOpen && (
                <div className="px-4 pb-4 pt-1 bg-soft/40">
                  {t.keywords.length > 0 && (
                    <div className="text-xs text-mute mb-2">
                      키워드:{" "}
                      {t.keywords.map((k) => (
                        <span key={k} className="inline-block bg-white border border-line rounded px-1.5 py-0.5 mr-1 mb-1">
                          {k}
                        </span>
                      ))}
                    </div>
                  )}
                  <div className="text-xs text-mute mb-1">근거 문서 ({t.evidence.length}건)</div>
                  <ul className="text-sm space-y-1">
                    {t.evidence.slice(0, 6).map((e) => (
                      <li key={e.doc_id} className="flex items-start gap-2">
                        <span className="text-mute shrink-0 w-28 truncate">{e.channel_name}</span>
                        <a
                          href={e.url || "#"}
                          target="_blank"
                          rel="noreferrer"
                          className="flex-1 hover:underline truncate"
                        >
                          {e.title}
                        </a>
                        <span className="text-[10px] text-mute tabular-nums shrink-0">
                          ch w {e.channel_weight.toFixed(2)} · rec {e.recency_weight.toFixed(2)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  {dev && <ScoringBreakdown trend={t} />}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

// 개발자 모드 — 이 주제의 우선순위 점수가 어떻게 계산됐는지(빈도·확산·우선순위) 분해해 보여준다.
function ScoringBreakdown({ trend: t }: { trend: Trend }) {
  const priorityCalc = t.frequency_score * Math.log1p(t.spread_score);
  return (
    <div className="mt-3 rounded-lg border border-dashed border-line bg-white p-3 text-xs space-y-2">
      <div className="text-[11px] uppercase tracking-wider text-mute font-semibold">DEV · 우선순위 산출 과정</div>
      <div className="font-mono text-[11px] text-ink/90 bg-soft rounded p-2 leading-relaxed">
        frequency = Σ(channel_weight × recency_weight) = <b>{t.frequency_score.toFixed(3)}</b>
        <br />
        spread = 언급한 서로 다른 채널 수 = <b>{t.spread_score}</b>
        <br />
        priority = frequency × ln(1 + spread) = {t.frequency_score.toFixed(3)} × {Math.log1p(t.spread_score).toFixed(3)} ={" "}
        <b>{priorityCalc.toFixed(3)}</b> ≈ <b className="text-accent">{t.priority.toFixed(2)}</b>
      </div>
      <div className="text-mute">근거별 기여 (channel_weight × recency_weight):</div>
      <table className="w-full">
        <thead className="text-mute border-b border-line">
          <tr>
            <th className="text-left font-medium py-1">채널</th>
            <th className="text-right font-medium py-1">ch_w</th>
            <th className="text-right font-medium py-1">rec_w</th>
            <th className="text-right font-medium py-1">기여</th>
          </tr>
        </thead>
        <tbody>
          {t.evidence.map((e) => (
            <tr key={e.doc_id} className="border-b border-line/50 last:border-0">
              <td className="py-1 truncate max-w-[12rem]">{e.channel_name}</td>
              <td className="py-1 text-right tabular-nums text-mute">{e.channel_weight.toFixed(2)}</td>
              <td className="py-1 text-right tabular-nums text-mute">{e.recency_weight.toFixed(2)}</td>
              <td className="py-1 text-right tabular-nums font-medium">{(e.channel_weight * e.recency_weight).toFixed(3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="text-[11px] text-mute">
        ※ spread(확산)가 클수록 ln(1+spread)로 가중 — 단일 채널 메아리에 패널티. 통과 게이트: spread ≥ 1 & priority ≥ 0.4
      </div>
    </div>
  );
}

function ScoreCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-xs tabular-nums w-16 text-right">
      <div className="text-mute text-[10px]">{label}</div>
      <div className="font-medium">{value}</div>
    </div>
  );
}

function DiscoveredChannels({ channels }: { channels: Channel[] }) {
  if (!channels.length) return null;
  return (
    <section>
      <h2 className="text-lg font-semibold mb-2">신규 발굴 채널 — 모듈 4 자율 탐색 결과</h2>
      <div className="rounded-lg border border-line bg-white divide-y divide-line">
        {channels.map((c) => (
          <div key={c.channel_id} className="px-4 py-3 flex items-center gap-4">
            <div className="flex-1 min-w-0">
              <div className="font-medium truncate">{c.name}</div>
              <div className="text-xs text-mute truncate">{c.url}</div>
              {c.rationale && (
                <div className="text-xs text-mute mt-1">근거: {c.rationale}</div>
              )}
            </div>
            <div className="text-xs tabular-nums text-right">
              <div className="text-mute text-[10px]">관련성</div>
              <div className="font-medium">{(c.relevance_score ?? 0).toFixed(2)}</div>
            </div>
            <div className="text-xs tabular-nums text-right w-20">
              <div className="text-mute text-[10px]">초기 가중치</div>
              <div className="font-medium">{c.weight.toFixed(2)}</div>
            </div>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-ink text-white">discovered</span>
          </div>
        ))}
      </div>
    </section>
  );
}
