"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { resetChannels } from "@/lib/trend";
import { sampleTargets, type TargetPreview } from "@/lib/content-gen";
import { cancelTrendRun, ensureRefData, refreshChannels, startTrendRun, useRunStore } from "@/lib/runStore";
import { TagSelector } from "@/components/trend/TagSelector";
import { ChannelList } from "@/components/trend/ChannelList";
import { LogPanel, StageRail } from "@/components/trend/StageCard";
import { ResultsView } from "@/components/trend/ResultsView";
import { DevPanel } from "@/components/trend/DevPanel";

function shortModel(id?: string): string {
  if (!id || id === "—") return "—";
  const gemini = id.match(/^gemini-(\d+)\.(\d+)-(pro|flash)(?:-(lite))?/i);
  if (gemini) {
    const variant = gemini[3][0].toUpperCase() + gemini[3].slice(1);
    return `${variant} ${gemini[1]}.${gemini[2]}${gemini[4] ? " Lite" : ""}`;
  }
  const claude = id.match(/^claude-(opus|sonnet|haiku)-(\d+)-(\d+)/i);
  if (claude) {
    const family = claude[1][0].toUpperCase() + claude[1].slice(1);
    return `${family} ${claude[2]}.${claude[3]}`;
  }
  return id;
}

export default function Page() {
  const store = useRunStore();
  const { tags, channels, llmMode, models } = store.ref;
  const { running, stages, activeStage, logs, trends, newChannels } = store.trend;
  const error = store.ref.error || store.trend.error;

  const [discipline, setDiscipline] = useState<string[]>([]);
  const [industry, setIndustry] = useState<string[]>([]);
  const [dataSource, setDataSource] = useState<"mock" | "rss">("rss");
  const [demoMode, setDemoMode] = useState(false);
  const [devMode, setDevMode] = useState(false);

  // 타깃 대상자 샘플(발송일 30일 기준 가중 랜덤 20) — 3단계 생성 대상으로 이월.
  const [targets, setTargets] = useState<TargetPreview[]>([]);
  const [targetPool, setTargetPool] = useState(0);
  const [sampling, setSampling] = useState(false);
  const [targetErr, setTargetErr] = useState<string | null>(null);

  const pipelineRef = useRef<HTMLElement | null>(null);
  const resultsRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    ensureRefData();
    if (typeof window !== "undefined") {
      setDevMode(window.localStorage.getItem("trend.devMode") === "1");
      setDemoMode(window.localStorage.getItem("demo.fast") === "1");
      try {
        const raw = window.localStorage.getItem("coldEmail.targets");
        if (raw) {
          const t = JSON.parse(raw);
          setTargets(t.preview || []);
          setTargetPool(t.pool || 0);
        }
      } catch {
        /* ignore */
      }
    }
  }, []);

  async function handleSampleTargets() {
    if (sampling || (!discipline.length && !industry.length)) return;
    setSampling(true);
    setTargetErr(null);
    try {
      const res = await sampleTargets({ discipline, industry, n: 20 });
      setTargets(res.targets);
      setTargetPool(res.pool);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(
          "coldEmail.targets",
          JSON.stringify({
            ids: res.targets.map((t) => t.contact_id),
            preview: res.targets,
            pool: res.pool,
            discipline,
            industry,
            ts: new Date().toISOString(),
          }),
        );
      }
    } catch (e: any) {
      setTargetErr(`샘플링 실패: ${e.message}`);
    } finally {
      setSampling(false);
    }
  }

  // 실행이 끝나 결과가 도착하면 결과 영역으로 스크롤
  useEffect(() => {
    if (!running && trends.length > 0) {
      const id = setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 200);
      return () => clearTimeout(id);
    }
  }, [running, trends.length]);

  function toggleDevMode() {
    setDevMode((v) => {
      const next = !v;
      if (typeof window !== "undefined") window.localStorage.setItem("trend.devMode", next ? "1" : "0");
      return next;
    });
  }

  const matchedChannels = useMemo(() => {
    if (!discipline.length && !industry.length) return [];
    return channels
      .filter((c) => {
        const isCommon = c.category === "common";
        const chDisc = c.tags.discipline || [];
        const chInd = c.tags.industry || [];

        // discipline 기준 — 백엔드 _filter_by_tags와 동일 로직
        let discKeep: boolean;
        if (discipline.length) {
          discKeep = isCommon || chDisc.some((d) => discipline.includes(d));
        } else if (industry.length) {
          // 산업군만 선택된 경우 — 공통 채널만
          discKeep = isCommon;
        } else {
          discKeep = true;
        }

        // industry 기준 — 채널 industry 빈 건 industry-agnostic으로 자동 통과
        const indKeep = industry.length
          ? chInd.some((i) => industry.includes(i)) || chInd.length === 0
          : true;

        return discKeep && indKeep;
      })
      .sort((a, b) => b.weight - a.weight);
  }, [channels, discipline, industry]);

  const toggle = (axis: "discipline" | "industry", id: string) => {
    const setter = axis === "discipline" ? setDiscipline : setIndustry;
    const current = axis === "discipline" ? discipline : industry;
    setter(current.includes(id) ? current.filter((x) => x !== id) : [...current, id]);
    // 태그가 바뀌면 기존 타깃 샘플은 무효 → 비워서 버튼을 '샘플링'으로 되돌림.
    setTargets([]);
    setTargetPool(0);
    if (typeof window !== "undefined") window.localStorage.removeItem("coldEmail.targets");
  };

  const canRun = !running && (discipline.length > 0 || industry.length > 0);

  function handleRun() {
    if (!canRun) return;
    requestAnimationFrame(() => pipelineRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    // fire-and-forget: 실행은 스토어에서 진행 → 페이지를 떠나도 계속됨
    void startTrendRun({ discipline, industry, dataSource, demoMode });
  }

  async function handleReset() {
    if (!confirm("발굴된 채널을 모두 제거하고 시드로 되돌립니다. 계속할까요?")) return;
    await resetChannels();
    await refreshChannels();
  }

  if (!tags) {
    return (
      <main className="max-w-6xl mx-auto p-10">
        {error ? <div className="text-bad">{error}</div> : <div className="text-mute">로딩 중…</div>}
      </main>
    );
  }

  return (
    <main className="max-w-7xl mx-auto p-6 md:p-10 space-y-8">
      <header className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <div className="text-xs text-mute">콜드메일 파이프라인</div>
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight">트렌드 동향 파악 모듈</h1>
          <p className="text-sm text-mute mt-1">
            담당업무·산업군 태그를 고르면 4개 서브모듈이 순차 실행되어 <b>관심분야 셋</b>이 산출됩니다.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="px-2 py-1 rounded bg-soft border border-line">
            LLM: <b className={llmMode === "mock" ? "text-warn" : "text-accent"}>{llmMode}</b>
          </span>
          {models.tag && (
            <span className="px-2 py-1 rounded bg-soft border border-line" title="모듈 3 주제 태깅 / 모듈 4 관련성 게이트">
              태깅 <b>{shortModel(models.tag)}</b> · 게이트 <b>{shortModel(models.gate)}</b>
            </span>
          )}
          <span className="px-2 py-1 rounded bg-soft border border-line">총 채널 {channels.length}개</span>
          <button
            onClick={toggleDevMode}
            className={"px-2 py-1 rounded border " + (devMode ? "border-ink bg-ink text-white" : "border-line bg-soft hover:bg-line/40 text-mute")}
            title="채널별 수집 개수, 문서별 추출 키워드 등 원본 데이터를 표시"
          >
            개발자 모드 {devMode ? "ON" : "OFF"}
          </button>
          <button onClick={handleReset} disabled={running} className="px-2 py-1 rounded border border-line hover:bg-soft disabled:opacity-40" title="시드 채널로 초기화">
            초기화
          </button>
        </div>
      </header>

      {/* Step 1 — Tag input */}
      <section className="rounded-xl border border-line bg-white p-5 space-y-5">
        <div className="flex items-baseline justify-between">
          <div>
            <h2 className="text-lg font-semibold">타깃 태그 선택</h2>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs text-mute">데이터 소스</label>
            <select
              value={dataSource}
              onChange={(e) => setDataSource(e.target.value as any)}
              disabled={running}
              className="text-sm border border-line rounded px-2 py-1 bg-white disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <option value="mock">샘플(mock)</option>
              <option value="rss">실시간 RSS</option>
            </select>
            <label className="text-xs text-mute inline-flex items-center gap-1 ml-2">
              <input
                type="checkbox"
                checked={demoMode}
                onChange={(e) => {
                  setDemoMode(e.target.checked);
                  if (typeof window !== "undefined") window.localStorage.setItem("demo.fast", e.target.checked ? "1" : "0");
                }}
                disabled={running}
              />
              시연 모드(빠름)
            </label>
          </div>
        </div>

        <TagSelector title="담당업무 (discipline)" axis="discipline" options={tags.discipline} selected={discipline} onToggle={(id) => toggle("discipline", id)} disabled={running} />
        <TagSelector title="산업군 (industry)" axis="industry" options={tags.industry} selected={industry} onToggle={(id) => toggle("industry", id)} disabled={running} />

        <ChannelList channels={matchedChannels} />

        {/* 타깃 대상자 샘플 — 발송일 30일 기준 가중 랜덤 20명 → 3단계로 이월 */}
        <div className="rounded-lg border border-line bg-soft/40 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div>
              <div className="text-sm font-medium">타깃 대상자 — 발송일 30일 기준 샘플 20명</div>
              <div className="text-xs text-mute mt-0.5">
                선택 태그에 맞는 사람 중 마지막 이메일 발송이 오래된 순(미발송 우선)으로 가중 랜덤 추출 → 콜드메일 작성 대상으로 이월됩니다.
              </div>
            </div>
            <button
              onClick={handleSampleTargets}
              disabled={sampling || (!discipline.length && !industry.length)}
              className={
                "text-sm px-3 py-2 rounded-md border font-medium transition whitespace-nowrap " +
                (sampling || (!discipline.length && !industry.length)
                  ? "border-line text-mute cursor-not-allowed"
                  : "border-ink bg-ink text-white hover:opacity-90")
              }
            >
              {sampling ? "샘플링 중…" : targets.length ? "다시 샘플링" : "타깃 20명 샘플링"}
            </button>
          </div>
          {targetErr && <div className="text-xs text-bad">{targetErr}</div>}
          {targets.length > 0 && (
            <>
              <div className="text-xs text-mute">
                풀 {targetPool}명 중 <b className="text-ink">{targets.length}명</b> 추출 — 데모 3인은 제외(발송·추적에서 등장)
              </div>
              <div className="max-h-56 overflow-auto rounded border border-line bg-white scroll-thin">
                <div className="grid grid-cols-[1fr_1.2fr_0.9fr_0.6fr] gap-2 px-3 py-1.5 bg-soft text-[11px] text-mute font-medium sticky top-0">
                  <div>이름</div>
                  <div>회사</div>
                  <div>마지막 발송</div>
                  <div className="text-right">경과(일)</div>
                </div>
                {targets.map((t) => (
                  <div key={t.contact_id} className="grid grid-cols-[1fr_1.2fr_0.9fr_0.6fr] gap-2 px-3 py-1.5 text-xs border-t border-line/60 items-center">
                    <div className="truncate font-medium">{t.name}</div>
                    <div className="truncate text-mute">{t.company}</div>
                    <div className="text-mute">{t.last_email_sent_at ?? "미발송"}</div>
                    <div className="text-right tabular-nums">{t.gap_days ?? "—"}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-line">
          <div className="text-xs text-mute">
            {matchedChannels.length === 0 ? "태그를 1개 이상 선택하세요." : `매칭 채널 ${matchedChannels.length}개로 사이클을 실행합니다.`}
          </div>
          <div className="flex items-center gap-2">
            {running && (
              <button
                onClick={() => cancelTrendRun()}
                className="px-3 py-2 rounded-md text-sm font-medium border border-bad/40 text-bad hover:bg-bad/5 transition"
              >
                취소
              </button>
            )}
            <button
              onClick={handleRun}
              disabled={!canRun}
              aria-busy={running}
              className={
                "px-4 py-2 rounded-md text-sm font-medium transition inline-flex items-center gap-2 " +
                (canRun ? "bg-accent text-white hover:bg-accent/90 shadow-sm" : running ? "bg-accent/60 text-white cursor-wait" : "bg-line text-mute cursor-not-allowed")
              }
            >
              {running && <span className="inline-block w-3 h-3 rounded-full border-2 border-white/40 border-t-white animate-spin" />}
              {running ? "실행 중…" : "사이클 실행"}
            </button>
          </div>
        </div>
      </section>

      {/* Step 2 — Live pipeline */}
      <section ref={pipelineRef} className="rounded-xl border border-line bg-white p-5 space-y-4 scroll-mt-4">
        <div>
          <h2 className="text-lg font-semibold">파이프라인 실행 — 4개 서브모듈</h2>
          <p className="text-xs text-mute mt-1">
            각 카드는 4개 모듈의 상태(대기·진행 중·완료)와 핵심 요약을 보여줍니다. 아래 콘솔에는 모듈의 내부 결정(채널 선정·가중치·LLM 태깅·관련성 게이트)이 라이브로 흐릅니다.
          </p>
        </div>
        <StageRail stages={stages} />
        <LogPanel logs={logs} active={activeStage} />
        {devMode && <DevPanel stages={stages} />}
      </section>

      {error && <div className="rounded-lg bg-bad/10 border border-bad/30 text-bad p-3 text-sm">{error}</div>}

      {/* Step 3 — Results */}
      {(trends.length > 0 || newChannels.length > 0) && (
        <section ref={resultsRef} className="space-y-4 scroll-mt-4">
          <div>
            <h2 className="text-lg font-semibold">결과 — 관심분야 셋 & 신규 채널</h2>
            <p className="text-xs text-mute mt-1">
              선택한 태그의 타깃이 <b>지금 무엇에 관심 있는지</b> — 모듈 3이 산출한 주제 셋(우선순위 내림차순)과, 모듈 4가 새로 편입한 채널입니다.
            </p>
          </div>
          <ResultsView trends={trends} newChannels={newChannels} agg={stages.extract?.payload?.aggregate} dev={devMode} />
        </section>
      )}

      <footer className="text-xs text-mute pt-4 border-t border-line">
        Day1 Company AI-Native 마케팅 파이프라인 · 트렌드 동향 파악 모듈 데모
      </footer>
    </main>
  );
}
