"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import Link from "next/link";

import { type ContentGenEmail } from "@/lib/content-gen";
import { getProfile } from "@/lib/auth";
import { hydrateContentgen, startContentGen, useRunStore } from "@/lib/runStore";

const INDUSTRY_LABEL: Record<string, string> = {
  "it-telecom": "IT/정보통신업",
  "manufacturing-construction": "제조생산/건설업",
  service: "서비스업",
  "distribution-supply": "유통/공급업",
  "finance-insurance": "금융/보험업",
  etc: "기타",
};
const DISCIPLINE_LABEL: Record<string, string> = {
  hrd: "HRD",
  hr: "HR",
  "strategy-mgmt": "전략경영",
  "it-dx": "IT·DX",
  etc: "기타",
};
const ANGLE_LABEL: Record<string, string> = {
  trend: "트렌드",
  reference: "레퍼런스",
  fail: "이탈 재연결",
  material: "자료제공",
};
const FLAG_LABEL: Record<string, string> = {
  has_fail_history: "이탈이력",
  seminar_attendee: "세미나참석",
  ax_subscriber: "AX레터",
  hrd_subscriber: "HRD레터",
  cold: "신규",
};

type Carry = { discipline: string[]; industry: string[]; interests: { topic: string }[]; ts?: string };

export default function ColdEmailPage() {
  // 생성 상태는 runStore에 있어 페이지를 떠나도 계속 실행된다(2단계와 동일).
  const cg = useRunStore().contentgen;
  const { running, logs, error } = cg;
  const [carry, setCarry] = useState<Carry | null>(null);
  const [devMode, setDevMode] = useState(false);
  const [targetIds, setTargetIds] = useState<string[]>([]);
  const [demoFast, setDemoFast] = useState(false);
  const logRef = useRef<HTMLDivElement | null>(null);

  function toggleDevMode() {
    setDevMode((v) => {
      const next = !v;
      if (typeof window !== "undefined") window.localStorage.setItem("contentGen.devMode", next ? "1" : "0");
      return next;
    });
  }

  useEffect(() => {
    if (typeof window !== "undefined") {
      setDevMode(window.localStorage.getItem("contentGen.devMode") === "1");
      setDemoFast(window.localStorage.getItem("demo.fast") === "1");
      try {
        const raw = window.localStorage.getItem("coldEmail.carry");
        if (raw) setCarry(JSON.parse(raw));
        const traw = window.localStorage.getItem("coldEmail.targets");
        if (traw) setTargetIds((JSON.parse(traw).ids as string[]) || []);
      } catch {
        /* ignore */
      }
    }
    // 마지막 생성 결과를 스토어에 한 번 로드(재진입 시 결과 유지).
    hydrateContentgen();
  }, []);

  // 로그가 쌓이면 콘솔 자동 스크롤.
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs.length]);

  function run() {
    if (running) return;
    const profile = getProfile();
    // fire-and-forget — 실행은 runStore에서 진행되어 페이지를 떠나도 계속된다.
    // 시연 모드: 이서진(PERSON_DEMO_0) 1명만 생성(exact) → 빠름.
    void startContentGen({
      trends: carry?.interests as { topic: string }[] | undefined,
      target_tags: carry ? { discipline: carry.discipline, industry: carry.industry } : undefined,
      target_ids: demoFast ? ["PERSON_DEMO_0"] : targetIds.length ? targetIds : undefined,
      exact: demoFast,
      sender: profile ? { name: profile.name, email: profile.email, title: profile.title } : undefined,
      limit: demoFast ? 1 : 20,
    });
  }

  const summary = cg.result?.summary;
  // 데모 3인은 3단계 화면에선 숨기고 4단계 발송에서만 노출(시연 모드는 이서진을 생성하므로 표시).
  // 최종 result 우선, 없으면 스트림으로 흘러온 liveEmails로 폴백(done 누락 시에도 결과 표시).
  const emails = (cg.result?.emails?.length ? cg.result.emails : cg.liveEmails).filter((e) => demoFast || !e.is_demo);
  const liveCount = cg.liveEmails.filter((e) => !e.is_demo).length;

  return (
    <main className="max-w-7xl mx-auto p-6 md:p-10 space-y-8">
      <header className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <div className="text-xs text-mute">콜드메일 파이프라인</div>
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight">콘텐츠 자동 생성 (content-generation)</h1>
          <p className="text-sm text-mute mt-1">
            트렌드 결과 + 자사 고객 DB를 결합해 <b>대상자 추출 → 분류 → 제목·본문 생성 → 검증</b>까지 개인화 이메일을 자동 생성합니다.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          {cg.result?.mode && (
            <span className="px-2 py-1 rounded bg-soft border border-line">
              LLM: <b className={cg.result.mode === "mock" ? "text-warn" : "text-accent"}>{cg.result.mode}</b>
            </span>
          )}
          <button
            onClick={toggleDevMode}
            className={"px-2 py-1 rounded border " + (devMode ? "border-ink bg-ink text-white" : "border-line bg-soft hover:bg-line/40 text-mute")}
            title="사람별 파이프라인 내부(선정 점수·분류·reference 매칭·제목 variant·프롬프트·검증)를 표시"
          >
            개발자 모드 {devMode ? "ON" : "OFF"}
          </button>
        </div>
      </header>

      {/* 트렌드 결과 이월 배너 */}
      {carry ? (
        <div className="rounded-xl border border-accent/30 bg-accent/5 p-4 text-sm">
          <div className="font-medium text-accent mb-1">트렌드 동향 파악에서 이어받음 (트렌드 결과 → 입력)</div>
          <div className="text-mute text-xs flex flex-wrap gap-x-4 gap-y-1">
            <span>담당업무: {carry.discipline.map((d) => DISCIPLINE_LABEL[d] ?? d).join(", ") || "—"}</span>
            <span>산업군: {carry.industry.map((i) => INDUSTRY_LABEL[i] ?? i).join(", ") || "—"}</span>
            <span>트렌드: {carry.interests?.length ?? 0}건</span>
            {targetIds.length > 0 && <span>지정 타깃: <b className="text-accent">{targetIds.length}명</b> (발송일 기준 샘플)</span>}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-warn/30 bg-warn/5 p-4 text-sm text-mute">
          트렌드 동향 파악 결과가 없습니다. <Link href="/trend-detection" className="text-accent underline">트렌드 동향 파악</Link>을 먼저 실행하면 결과가 이어집니다. (지금은 기본 trend 시드로 진행)
        </div>
      )}

      {/* 실행 */}
      <section className="rounded-xl border border-line bg-white p-5 flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <h2 className="text-lg font-semibold">개인화 이메일 생성</h2>
          {demoFast && <span className="text-[11px] px-1.5 py-0.5 rounded-full bg-accent/10 text-accent border border-accent/30">시연 모드 · 이서진 1명만</span>}
        </div>
        <button
          onClick={run}
          disabled={running}
          className={
            "text-sm px-4 py-2 rounded-md border font-medium transition " +
            (running ? "border-line text-mute cursor-not-allowed" : "border-ink bg-ink text-white hover:opacity-90")
          }
        >
          {running ? "생성 중…" : "생성 실행"}
        </button>
      </section>

      {error && <div className="rounded-lg bg-warn/10 border border-warn/30 text-mute p-3 text-sm">{error}</div>}

      {/* 진행 — 사람별 에이전트 병렬 로그 (트렌드 라이브 콘솔과 동일) */}
      {(running || logs.length > 0) && (
        <section className="rounded-xl border border-line bg-white p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              {running && <span className="inline-block w-3 h-3 rounded-full border-2 border-accent/40 border-t-accent animate-spin" />}
              {running ? "에이전트 병렬 생성 — 실시간 로그" : "진행 로그"}
            </h2>
            {running && <span className="text-xs text-mute">{liveCount}명 생성 완료…</span>}
          </div>
          <div
            ref={logRef}
            className="rounded-lg border border-line bg-ink/95 text-soft p-3 font-mono text-[11px] leading-relaxed h-72 overflow-auto scroll-thin"
          >
            {logs.length === 0 ? (
              <div className="text-mute">생성 로그가 여기 표시됩니다…</div>
            ) : (
              logs.map((l, i) => (
                <div
                  key={i}
                  className={
                    "mb-0.5 whitespace-pre-wrap " +
                    (l.includes("▶") ? "text-sky-300"
                    : l.includes("✓") ? "text-emerald-300"
                    : l.includes("✗") ? "text-rose-300"
                    : l.includes("↻") ? "text-amber-300"
                    : "text-soft")
                  }
                >
                  {l}
                </div>
              ))
            )}
          </div>
        </section>
      )}

      {/* 요약 */}
      {summary && (
        <section className="rounded-xl border border-line bg-white p-5 space-y-2">
          <h2 className="text-lg font-semibold">생성 요약</h2>
          <div className="text-sm text-mute flex flex-wrap gap-x-6 gap-y-1">
            <span>생성 <b className="text-ink">{summary.generated}</b> / 후보 {summary.total_candidates}</span>
            <span>검증통과 <b className="text-ink">{summary.validation_passed}</b> (재생성 {summary.regenerations})</span>
            <span>reference 매칭 {summary.reference_matched}</span>
            <span>에러 {summary.errors}</span>
          </div>
          <div className="text-xs text-mute flex flex-wrap gap-x-4 gap-y-1">
            <span>제목 앵글: {Object.entries(summary.subject_angle_distribution).map(([k, v]) => `${ANGLE_LABEL[k] ?? k} ${v}`).join(" · ")}</span>
          </div>
        </section>
      )}

      {/* 이메일 목록 — 생성 완료 후 표시(진행 중에는 위 로그만) */}
      {!running && emails.length ? (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold">생성 결과 ({emails.length}건)</h2>
          {emails.map((e) => (
            <EmailCard key={e.contact_id} e={e} dev={devMode} />
          ))}
        </section>
      ) : null}

      <footer className="text-xs text-mute pt-4 border-t border-line">
        Day1 Company AI-Native 마케팅 파이프라인 · content-generation 모듈
      </footer>
    </main>
  );
}

// 본문의 **굵게** 마크다운을 <strong>으로 렌더(줄바꿈은 whitespace-pre-wrap가 처리).
function renderRich(text: string): ReactNode[] {
  return (text || "").split(/(\*\*[^*]+\*\*)/g).map((seg, i) =>
    seg.startsWith("**") && seg.endsWith("**") ? <strong key={i}>{seg.slice(2, -2)}</strong> : <span key={i}>{seg}</span>,
  );
}

function Chip({ children, tone = "soft" }: { children: ReactNode; tone?: "soft" | "accent" | "warn" | "ink" }) {
  const cls = {
    soft: "bg-soft border-line text-mute",
    accent: "bg-accent/10 border-accent/30 text-accent",
    warn: "bg-warn/10 border-warn/30 text-mute",
    ink: "bg-ink text-white border-ink",
  }[tone];
  return <span className={"text-[11px] px-1.5 py-0.5 rounded-full border " + cls}>{children}</span>;
}

function EmailCard({ e, dev }: { e: ContentGenEmail; dev: boolean }) {
  const v = e.subject_variant;
  const ctaType = e.cta_type ?? "material";
  return (
    <div className="rounded-xl border border-line bg-white overflow-hidden">
      {/* 상단 메타 */}
      <div className="flex items-center justify-between gap-2 flex-wrap px-5 py-3 bg-soft border-b border-line">
        <div className="flex items-center gap-2">
          <span className="font-semibold">{e.name}</span>
          {e.is_demo && <Chip tone="ink">실발송 데모</Chip>}
          <span className="text-xs text-mute">{e.company}</span>
        </div>
        <div className="flex items-center gap-1 flex-wrap">
          {e.segment_flags.map((f) => (
            <Chip key={f} tone={f === "cold" ? "soft" : "accent"}>{FLAG_LABEL[f] ?? f}</Chip>
          ))}
        </div>
      </div>

      <div className="px-5 py-4 space-y-3">
        {/* 이메일 형식 미리보기 + CTA (항상) */}
        <div className="rounded-lg border border-line">
          <div className="px-4 py-2 border-b border-line text-xs text-mute space-y-0.5">
            <div>보낸사람: <span className="text-ink">Day1 Company &lt;hello@day1company.co.kr&gt;</span></div>
            <div>받는사람: <span className="text-ink">{e.name} ({e.company})</span></div>
            <div>제목: <span className="text-ink font-medium">{e.subject}</span></div>
          </div>
          <div className="px-4 py-3 text-sm whitespace-pre-wrap leading-relaxed">{renderRich(e.body)}</div>
          <div className="px-4 pb-4">
            <button
              onClick={() => {
                const c = e.chatbot_ctx as Record<string, string> | undefined;
                try {
                  sessionStorage.setItem(
                    "landing.ctx",
                    JSON.stringify({
                      name: e.name,
                      company: e.company,
                      email: `${e.contact_id.replace(/-/g, "").toLowerCase()}@example.co.kr`, // 데모 이메일(자동완성용)
                      cta: e.cta,
                      cta_type: ctaType,
                      product: c?.product,
                      topic: c?.topic,
                      qa_context: c?.qa_context,
                    }),
                  );
                } catch {
                  /* ignore */
                }
                window.open("/landing", "_blank");
              }}
              className="inline-block text-sm px-4 py-2 rounded-md bg-ink text-white hover:opacity-90"
            >
              {e.cta} →
            </button>
            {e.closing && <div className="mt-3 text-sm text-mute whitespace-pre-line">{e.closing}</div>}
          </div>
        </div>

        {/* 검증·CTA 유형 요약 (항상) */}
        <div className="flex items-center justify-between gap-2 text-xs text-mute">
          <span>CTA 유형: <b className="text-ink">{ctaType}</b></span>
          <span className={e.validation.overall_pass ? "text-accent" : "text-warn"}>
            {e.validation.overall_pass ? "✓ 검증 통과" : `검증 반려: ${e.validation.failed.join(", ")}`}
            {e.attempts > 1 ? ` (재생성 ${e.attempts - 1})` : ""}
          </span>
        </div>

        {/* 개발자 모드 — 사람별 파이프라인 내부 */}
        {dev && (
          <div className="rounded-lg border border-dashed border-line bg-soft/60 p-3 space-y-3">
            <div className="text-[11px] uppercase tracking-wider text-mute font-semibold">DEV · 파이프라인 단계</div>
            <ol className="text-xs space-y-1.5 text-ink/90">
              <li>
                <b>1 선정</b> — 발송일 기준 샘플 대상 · 신호:{" "}
                {e.segment_flags.filter((f) => f !== "cold").map((f) => FLAG_LABEL[f] ?? f).join(" · ") || "신규(cold)"}
              </li>
              <li><b>2 분류</b> — segment_flags: {e.segment_flags.map((f) => FLAG_LABEL[f] ?? f).join(", ")}</li>
              <li>
                <b>2.5 reference 매칭</b> — {e.matched_reference ? `ref ${e.matched_reference}` : "매칭 없음"}
                {e.matched_trend ? ` · trend ${e.matched_trend}` : ""}
              </li>
              <li>
                <b>3 제목 variant</b> — 앵글 {ANGLE_LABEL[v.lead_angle] ?? v.lead_angle} ·{" "}
                {v.include_name ? "이름 포함" : "이름 없음"} · {v.use_brackets ? "[대괄호]" : "대괄호 없음"}
              </li>
              <li>
                <b>4 생성·검증</b> — {e.validation.overall_pass ? "통과" : `반려(${e.validation.failed.join(",")})`} ·
                시도 {e.attempts}회 · CTA 유형 {ctaType}
              </li>
            </ol>

            {/* 제목 생성 후보 */}
            <details className="rounded border border-line bg-white">
              <summary className="px-3 py-2 text-xs cursor-pointer select-none">
                🔎 제목 후보 {e.subject_candidates.length}개 중 선택
              </summary>
              <ul className="px-3 pb-3 space-y-1 text-xs">
                {e.subject_candidates.map((c, i) => (
                  <li key={i} className={"px-2 py-1 rounded " + (c === e.subject ? "bg-accent/10 text-accent font-medium" : "text-mute")}>
                    {c === e.subject ? "✓ " : "· "}{c}
                  </li>
                ))}
              </ul>
            </details>

            {/* 이 사람에게 들어간 프롬프트 */}
            {e.prompts && (
              <details className="rounded border border-line bg-white">
                <summary className="px-3 py-2 text-xs cursor-pointer select-none">📝 이 사람에게 들어간 프롬프트</summary>
                <div className="px-3 pb-3 space-y-2">
                  <div>
                    <div className="text-[11px] font-medium text-mute mb-1">제목 프롬프트</div>
                    <pre className="text-[11px] whitespace-pre-wrap bg-soft border border-line rounded p-2 max-h-48 overflow-auto">{e.prompts.subject_user}</pre>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-mute mb-1">본문 프롬프트</div>
                    <pre className="text-[11px] whitespace-pre-wrap bg-soft border border-line rounded p-2 max-h-64 overflow-auto">{e.prompts.body_user}</pre>
                  </div>
                </div>
              </details>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
