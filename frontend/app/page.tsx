"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { useProfile } from "@/lib/auth";
import { getHealth, getLinkedInStatus, runLinkedInCrawl, type LinkedInStatus } from "@/lib/trend";
import { getContentGenResult } from "@/lib/content-gen";
import { getReportSummary, type ReportSummary } from "@/lib/send-tracking";

const STAGES = [
  { title: "트렌드 동향 파악", desc: "채널 수집·정제·주제 추출로 관심분야 셋 + 발송일 기준 타깃 20명 샘플", href: "/trend-detection" },
  { title: "콜드메일 작성", desc: "관심분야×고객 DB로 사람마다 개인화 메일을 병렬 에이전트가 생성", href: "/cold-email" },
  { title: "발송·행동 추적", desc: "발송 후 열람·클릭·문의·챗봇 행동을 수집하고 주간 인사이트 리포트", href: "/send-tracking" },
];

const DIFFERENTIATORS = [
  { title: "모델 용도별 분리", desc: "판별·분류·검증은 Flash(속도), 본문·제목·분석 리포트는 Pro(품질)로 라우팅." },
  { title: "병렬 에이전트 생성", desc: "사람마다 에이전트가 동시에 분류→매칭→제목·본문→검증을 돌려 개인화 메일을 생성." },
  { title: "행동 피드백 루프", desc: "열람·클릭·문의·챗봇을 funnel 단계로 학습해 다음 사이클의 제목·CTA·타깃을 개선." },
];

export default function HubPage() {
  const profile = useProfile();
  const [llm, setLlm] = useState<{ mode?: string; flash?: string; pro?: string } | null>(null);
  const [gen, setGen] = useState<{ count: number; mode?: string } | null>(null);
  const [report, setReport] = useState<ReportSummary | null>(null);
  const [demoFast, setDemoFast] = useState(false);

  // LinkedIn 크롤러
  const [li, setLi] = useState<LinkedInStatus | null>(null);
  const [liMode, setLiMode] = useState<"mock" | "real">("mock");
  const [liPerTag, setLiPerTag] = useState(10);
  const [liHeadless, setLiHeadless] = useState(false);
  const [liRunning, setLiRunning] = useState(false);
  const [liLogs, setLiLogs] = useState<string[]>([]);
  const liAbort = useRef<AbortController | null>(null);
  const liLogEnd = useRef<HTMLDivElement | null>(null);

  function toggleDemo() {
    setDemoFast((v) => {
      const next = !v;
      if (typeof window !== "undefined") window.localStorage.setItem("demo.fast", next ? "1" : "0");
      return next;
    });
  }

  async function runCrawl() {
    if (liRunning) {
      liAbort.current?.abort();
      return;
    }
    setLiRunning(true);
    setLiLogs([]);
    const ctrl = new AbortController();
    liAbort.current = ctrl;
    try {
      for await (const ev of runLinkedInCrawl(
        { mock: liMode === "mock", headless: liHeadless, per_tag: liPerTag },
        ctrl.signal,
      )) {
        if (ev.type === "log") setLiLogs((prev) => [...prev.slice(-300), ev.line]);
        else if (ev.type === "done") setLi(ev.status);
      }
    } catch (e: any) {
      if (e?.name !== "AbortError") setLiLogs((prev) => [...prev, `오류: ${e?.message ?? e}`]);
    } finally {
      setLiRunning(false);
      liAbort.current = null;
    }
  }

  useEffect(() => {
    if (typeof window !== "undefined") setDemoFast(window.localStorage.getItem("demo.fast") === "1");
    getHealth()
      .then((h) => setLlm({ mode: h.llm_mode, flash: h.tag_model, pro: h.gen_model }))
      .catch(() => {});
    getContentGenResult()
      .then((r) => setGen({ count: r.emails?.length ?? 0, mode: r.mode }))
      .catch(() => {});
    getReportSummary()
      .then((r) => setReport(r.ok ? r : null))
      .catch(() => {});
    getLinkedInStatus()
      .then((s) => setLi(s))
      .catch(() => {});
  }, []);

  useEffect(() => {
    liLogEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [liLogs]);

  return (
    <main className="max-w-6xl mx-auto p-6 md:p-12 space-y-10">
      {/* 히어로 */}
      <header className="space-y-4">
        <div className="text-xs text-mute">Day1 Company · AI-Native 마케팅 파이프라인</div>
        <h1 className="text-3xl md:text-4xl font-bold tracking-tight leading-tight">
          트렌드를 읽고, 사람마다 다르게 쓰고,<br className="hidden md:block" /> 반응을 학습하는 <span className="text-accent">콜드메일 파이프라인</span>
        </h1>
        <p className="text-sm md:text-base text-mute max-w-2xl">
          외부 트렌드와 자사 고객 DB를 결합해 개인화 콜드메일을 자동 생성·발송하고, 행동 시그널을 학습해 다음 사이클을 개선합니다.
        </p>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {profile ? (
            <Link href="/trend-detection" className="px-4 py-2 rounded-md bg-accent text-white text-sm font-medium hover:bg-accent/90">
              {profile.name}님 — 트렌드 파악부터 시작 →
            </Link>
          ) : (
            <Link href="/login" className="px-4 py-2 rounded-md bg-accent text-white text-sm font-medium hover:bg-accent/90">
              프로필 설정하고 시작 →
            </Link>
          )}
          {/* 라이브 상태 칩 */}
          <span className="text-xs px-2 py-1 rounded border border-line bg-soft">
            LLM <b className={llm?.mode === "mock" ? "text-warn" : "text-accent"}>{llm?.mode ?? "…"}</b>
            {llm?.flash && <span className="text-mute"> · 판별 {shortModel(llm.flash)} / 생성 {shortModel(llm.pro)}</span>}
          </span>
          {gen && (
            <span className="text-xs px-2 py-1 rounded border border-line bg-soft text-mute">
              마지막 생성 <b className="text-ink">{gen.count}</b>건{gen.mode ? ` (${gen.mode})` : ""}
            </span>
          )}
          {/* 시연 모드 토글 — 켜면 2단계 빠른 수집 + 3단계 이서진 1명만 생성(빠른 시연) */}
          <button
            onClick={toggleDemo}
            className={
              "text-xs px-2.5 py-1 rounded-full border transition " +
              (demoFast ? "border-accent bg-accent text-white" : "border-line bg-soft text-mute hover:bg-line/40")
            }
            title="켜면 트렌드 빠른 수집 + 콜드메일은 이서진 1명만 생성. 끄면 실제 전체 동작."
          >
            시연 모드 {demoFast ? "ON" : "OFF"}
          </button>
        </div>
        {demoFast && (
          <p className="text-[11px] text-accent">시연 모드 ON — 트렌드 빠른 수집(20명 샘플 표시), 콜드메일은 이서진 1명만 생성. 끄면 실제 전체 파이프라인.</p>
        )}
      </header>

      {/* 순환 파이프라인 플로우 */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">파이프라인</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {STAGES.map((s, i) => (
            <Link key={s.title} href={s.href} className="block">
              <div className="relative h-full rounded-xl border border-line bg-white p-4 flex flex-col gap-1.5 transition hover:border-accent hover:shadow-sm">
                <h3 className="font-semibold">{s.title}</h3>
                <p className="text-xs text-mute leading-relaxed">{s.desc}</p>
                {i < STAGES.length - 1 && (
                  <span className="hidden md:block absolute -right-2.5 top-1/2 -translate-y-1/2 text-mute z-10">→</span>
                )}
              </div>
            </Link>
          ))}
        </div>
        <div className="rounded-lg border border-dashed border-accent/40 bg-accent/5 p-3 text-xs text-mute flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-accent font-medium">피드백 루프</span>
          <span>발송·추적의 행동 시그널(열람·클릭·문의·챗봇)을 학습해 트렌드·콜드메일의 타깃·콘텐츠를 개선합니다.</span>
          <span className="text-ink">하루 1사이클 · 일주일 후 주간 인사이트 리포트를 담당자에게 발송.</span>
        </div>
      </section>

      {/* LinkedIn 크롤러 — 트렌드 수집 캐시 갱신 */}
      <section className="space-y-3">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-semibold">LinkedIn 트렌드 수집</h2>
          <Link href="/trend-detection" className="text-xs text-accent underline">트렌드 파악으로 →</Link>
        </div>
        <div className="rounded-xl border border-line bg-white p-5 space-y-4">
          <p className="text-xs text-mute leading-relaxed">
            전 세그먼트(담당업무·산업)를 <b className="text-ink">교육 앵커</b>로 LinkedIn 포스트를 수집해 캐시를 갱신합니다.
            트렌드 파악 단계가 이 캐시를 읽어 LinkedIn 시그널을 반영합니다.
          </p>

          {/* 현재 캐시 상태 */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {li?.exists ? (
              <>
                <span className="px-2 py-1 rounded border border-line bg-soft">
                  캐시 <b className="text-ink">{li.count}</b>건
                  {li.source && <span className={li.source === "mock" ? "text-warn" : "text-accent"}> · {li.source === "mock" ? "데모(mock)" : "실수집"}</span>}
                </span>
                {li.collected_at && (
                  <span className="px-2 py-1 rounded border border-line bg-soft text-mute">수집 {fmtTime(li.collected_at)}</span>
                )}
              </>
            ) : (
              <span className="px-2 py-1 rounded border border-line bg-soft text-mute">캐시 없음 — 먼저 수집하세요.</span>
            )}
          </div>

          {/* 실행 옵션 */}
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="inline-flex rounded-md border border-line overflow-hidden">
              {(["mock", "real"] as const).map((m) => (
                <button
                  key={m}
                  disabled={liRunning}
                  onClick={() => setLiMode(m)}
                  className={"px-3 py-1.5 transition " + (liMode === m ? "bg-accent text-white" : "bg-white text-mute hover:bg-soft")}
                >
                  {m === "mock" ? "빠른 데모(mock)" : "실수집(로그인)"}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-1.5 text-mute">
              태그당
              <input
                type="number"
                min={1}
                max={50}
                value={liPerTag}
                disabled={liRunning}
                onChange={(e) => setLiPerTag(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                className="w-14 px-2 py-1 rounded border border-line bg-white text-ink tabular-nums"
              />
              건
            </label>
            {liMode === "real" && (
              <label className="flex items-center gap-1.5 text-mute select-none cursor-pointer">
                <input type="checkbox" checked={liHeadless} disabled={liRunning} onChange={(e) => setLiHeadless(e.target.checked)} />
                headless(저장 세션)
              </label>
            )}
            <button
              onClick={runCrawl}
              className={
                "px-4 py-1.5 rounded-md font-medium transition " +
                (liRunning ? "bg-warn/10 text-warn border border-warn/40 hover:bg-warn/20" : "bg-accent text-white hover:bg-accent/90")
              }
            >
              {liRunning ? "중단" : "수집 실행"}
            </button>
            {liMode === "real" && !liHeadless && (
              <span className="text-[11px] text-mute">실수집은 브라우저 창이 뜨고 LinkedIn 로그인이 필요할 수 있습니다.</span>
            )}
          </div>

          {/* 실행 로그 */}
          {(liRunning || liLogs.length > 0) && (
            <div className="rounded-lg border border-line bg-[#0b1020] text-[11px] leading-relaxed font-mono text-slate-200 p-3 max-h-56 overflow-auto">
              {liLogs.map((l, i) => (
                <div key={i} className="whitespace-pre-wrap break-words">{l}</div>
              ))}
              {liRunning && <div className="text-accent animate-pulse">수집 중…</div>}
              <div ref={liLogEnd} />
            </div>
          )}
        </div>
      </section>

      {/* 주간 리포트 미리보기 */}
      {report?.metrics && (
        <section className="space-y-3">
          <div className="flex items-baseline justify-between">
            <h2 className="text-lg font-semibold">주간 리포트 미리보기</h2>
            <Link href="/send-tracking" className="text-xs text-accent underline">전체 리포트 생성·발송 →</Link>
          </div>
          <div className="rounded-xl border border-line bg-white p-5 grid md:grid-cols-[auto_1fr] gap-6 items-center">
            <div className="text-center px-4">
              <div className="text-xs text-mute">종합 등급</div>
              <div className="text-5xl font-bold leading-none mt-1" style={{ color: gradeColor(report.grade) }}>{report.grade}</div>
              <div className="text-sm text-mute mt-1">종합 <b className="text-ink">{report.overall}</b>/100</div>
              {report.summary && (
                <div className="text-[11px] text-mute mt-2">발송 {report.summary.sends} · 열람 {report.summary.opens} · 클릭 {report.summary.clicks} · 문의 {report.summary.inquiries}</div>
              )}
            </div>
            <div className="space-y-2.5">
              {report.metrics.map((m) => {
                const v = verdict(m.score);
                return (
                  <div key={m.cat} className="flex items-center gap-3 text-xs">
                    <span className="w-16 shrink-0 text-mute">{m.cat}</span>
                    <div className="flex-1 relative h-2 rounded-full" style={{ background: "linear-gradient(to right,#ef4444,#f59e0b,#22c55e)" }}>
                      <div className="absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full bg-white border border-ink" style={{ left: `calc(${Math.round(m.score * 100)}% - 6px)` }} />
                    </div>
                    <span className="w-10 text-right tabular-nums">{m.value}%</span>
                    <span className="w-9 text-right font-medium" style={{ color: v.color }}>{v.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
          {report.insights && report.insights.length > 0 && (
            <ul className="text-xs text-mute space-y-1 pl-1">
              {report.insights.map((s, i) => <li key={i}>• {s}</li>)}
            </ul>
          )}
        </section>
      )}

      {/* 차별점 */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">무엇이 다른가</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {DIFFERENTIATORS.map((d) => (
            <div key={d.title} className="rounded-xl border border-line bg-white p-5 space-y-2">
              <h3 className="font-semibold">{d.title}</h3>
              <p className="text-sm text-mute leading-relaxed">{d.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="text-xs text-mute pt-4 border-t border-line">
        Day1 Company AI-Native 마케팅 파이프라인 데모 · 데모 대상 이서진·강민한·이연희는 발송·추적에서 실제 수신주소로 발송됩니다.
      </footer>
    </main>
  );
}

function shortModel(id?: string): string {
  if (!id) return "—";
  const m = id.match(/gemini-(\d+)\.(\d+)-(pro|flash)/i);
  return m ? `${m[3][0].toUpperCase()}${m[3].slice(1)} ${m[1]}.${m[2]}` : id;
}

function fmtTime(iso?: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString("ko-KR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function gradeColor(g?: string): string {
  return { A: "#16A34A", B: "#4F46E5", C: "#D97706", D: "#DC2626" }[g ?? ""] ?? "#4F46E5";
}

function verdict(score: number): { label: string; color: string } {
  return score >= 0.66 ? { label: "양호", color: "#16A34A" } : score >= 0.33 ? { label: "주의", color: "#D97706" } : { label: "미흡", color: "#DC2626" };
}
