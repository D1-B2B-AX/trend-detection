"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { type ContentGenEmail, getContentGenResult } from "@/lib/content-gen";
import { type SendItem, type TrackingSend, clearTrackingEvents, exportForSend, generateWeeklyReport, getTrackingEvents, sendNow, simulateEvent } from "@/lib/send-tracking";
import { getProfile } from "@/lib/auth";

// content-generation 제목 앵글 → 한국어 라벨
const ANGLE_LABEL: Record<string, string> = { trend: "트렌드", reference: "레퍼런스", fail: "이탈 재연결", material: "자료제공" };
// 데모 수신주소 — contact_id 기반(실제 발송은 아래 '수신 주소' 입력이 우선)
const demoEmail = (contactId: string) => `${contactId.replace(/-/g, "").toLowerCase()}@example.co.kr`;

export default function SendTrackingPage() {
  const [emails, setEmails] = useState<ContentGenEmail[]>([]);
  const generated = emails;

  const [approved, setApproved] = useState<Record<string, boolean>>({});
  const [exportMsg, setExportMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [simBusy, setSimBusy] = useState(false);
  // 발송 계정(SMTP)은 로그인 프로필에서 자동으로 채운다(아래 useEffect). 별도 발송설정 UI 없음.
  const [cfg, setCfg] = useState({ gmail_user: "", gmail_app_password: "", tracking_base_url: "", to_email: "" });
  const [events, setEvents] = useState<TrackingSend[]>([]);
  const [evErr, setEvErr] = useState<string | null>(null);
  const [loadingEv, setLoadingEv] = useState(false);

  // 검증 통과분을 기본 승인으로 — 사용자가 체크박스로 조정.
  const isApproved = (pid: string, passed: boolean) => approved[pid] ?? passed;

  // 승인 가능한(검증 통과) 대상에 한해 전체 승인/해제.
  const eligible = generated.filter((e) => e.validation.overall_pass);
  const approvedCount = eligible.filter((e) => isApproved(e.contact_id, true)).length;
  const allApproved = eligible.length > 0 && approvedCount === eligible.length;
  const someApproved = approvedCount > 0 && !allApproved;
  function setAllApproved(next: boolean) {
    setApproved((p) => {
      const copy = { ...p };
      for (const e of eligible) copy[e.contact_id] = next;
      return copy;
    });
  }

  async function loadEvents() {
    setLoadingEv(true);
    setEvErr(null);
    try {
      const d = await getTrackingEvents();
      setEvents(d.events || []);
      if (!d.ok) setEvErr(d.error || "추적 서버 연결 실패");
    } catch (e: any) {
      setEvErr(`백엔드 연결 실패: ${e.message}`);
    } finally {
      setLoadingEv(false);
    }
  }

  useEffect(() => {
    loadEvents();
    getContentGenResult()
      .then((r) => setEmails(r.emails || []))
      .catch(() => {});
    // 로그인 프로필의 이메일·SMTP 앱비번을 발송 계정으로 사용.
    const p = getProfile();
    if (p) {
      setCfg((c) => ({ ...c, gmail_user: p.email || "", gmail_app_password: p.smtpAppPassword || "" }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleClearEvents() {
    if (!confirm("행동 이력(발송·열람·클릭 기록)을 모두 삭제할까요?")) return;
    try {
      await clearTrackingEvents();
      await loadEvents();
    } catch (e: any) {
      setEvErr(`삭제 실패: ${e.message}`);
    }
  }

  async function handleExport() {
    setBusy(true);
    setExportMsg(null);
    try {
      const items = approvedItems();
      if (items.length === 0) {
        setExportMsg("내보낼 승인 항목이 없습니다.");
        return;
      }
      const res = await exportForSend(items);
      setExportMsg(
        `발송용 JSON ${res.count}건 생성 → backend/coldmail-send/content_out.json\n` +
          "다음(터미널): python adapter.py content_out.json --out send_in.json && python send.py send_in.json",
      );
    } catch (e: any) {
      setExportMsg(`내보내기 실패: ${e.message}`);
    } finally {
      setBusy(false);
    }
  }

  function approvedItems(): SendItem[] {
    return generated
      .filter((e) => isApproved(e.contact_id, e.validation.overall_pass) && e.validation.overall_pass)
      // 데모 3인은 to_email을 비워 보내 어댑터가 recipients.demo.json의 실제 수신주소로 매핑하게 함.
      // (그 외는 데모용 @example.co.kr — 실제 발송은 상단 '수신 주소' 오버라이드 사용)
      .map((e) => ({ person_id: e.contact_id, content: e, approved: true, to_email: e.is_demo ? null : demoEmail(e.contact_id) }));
  }

  async function handleSend() {
    setBusy(true);
    setExportMsg(null);
    try {
      const items = approvedItems();
      if (items.length === 0) {
        setExportMsg("발송할 승인 항목이 없습니다.");
        return;
      }
      const p = getProfile();
      const res = await sendNow(items, { ...cfg, sender_name: p?.name || undefined }); // 빈 값은 백엔드가 무시(.env/DRY-RUN)
      setExportMsg((res.dry_run ? "[DRY-RUN] 실제 발송 안 함 (추적 HTML 생성)\n" : "[발송 완료]\n") + res.send);
      await loadEvents();
    } catch (e: any) {
      setExportMsg(`발송 실패: ${e.message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleSimEvent(sendId: string, type: "open" | "click") {
    setSimBusy(true);
    try {
      const res = await simulateEvent(sendId, type);
      if (!res.ok) setEvErr(res.error || "시뮬레이션 실패");
      await loadEvents();
    } catch (e: any) {
      setEvErr(`시뮬레이션 실패: ${e.message}`);
    } finally {
      setSimBusy(false);
    }
  }

  const [reportMsg, setReportMsg] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

  async function handleWeeklyReport() {
    setReportBusy(true);
    setReportMsg(null);
    try {
      const p = getProfile();
      const res = await generateWeeklyReport({
        sender_name: p?.name || "",
        sender_email: cfg.gmail_user || p?.email || "",
        smtp_app_password: cfg.gmail_app_password || p?.smtpAppPassword || "",
      });
      if (!res.ok) {
        setReportMsg(res.error || "리포트 생성 실패");
      } else {
        const head = res.sent
          ? `주간 인사이트 리포트를 ${res.to} 로 발송했습니다`
          : `[DRY-RUN] 앱 비밀번호가 없어 발송 대신 PDF만 저장했습니다 → ${res.path}`;
        const eng = res.engine === "AI" ? "AI 분석(Gemini Pro)" : "규칙 기반";
        const ins = (res.insights ?? []).map((s) => `• ${s}`).join("\n");
        const act = (res.actions ?? []).map((s) => `→ ${s}`).join("\n");
        setReportMsg(`${head}\n\n[핵심 인사이트 · ${eng}]\n${ins}${act ? `\n\n[다음 주 액션]\n${act}` : ""}`);
      }
    } catch (e: any) {
      setReportMsg(`리포트 실패: ${e.message}`);
    } finally {
      setReportBusy(false);
    }
  }

  const evCount = (s: TrackingSend, t: string) => s.events.filter((e) => e.event_type === t).length;

  return (
    <main className="max-w-7xl mx-auto p-6 md:p-10 space-y-8">
      <header>
        <div className="text-xs text-mute">콜드메일 파이프라인</div>
        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">발송 · 행동 시그널 수집</h1>
        <p className="text-sm text-mute mt-1">
          생성된 콘텐츠를 <b>검수·발송 큐</b>로 내보내고, 발송 후 <b>열람·클릭·문의</b> 행동을 추적합니다.
        </p>
      </header>

      {/* 발송 큐 */}
      <section className="rounded-xl border border-line bg-white p-5 space-y-3">
        <div>
          <h2 className="text-lg font-semibold">발송 큐 (생성 결과 검수)</h2>
          <p className="text-xs text-mute mt-1">사전 점검(수신거부·미동의)을 통과한 항목만 승인·발송됩니다.</p>
        </div>

        {generated.length === 0 ? (
          <div className="text-sm text-mute py-4">
            생성된 콘텐츠가 없습니다.{" "}
            <Link href="/cold-email" className="text-accent underline">콘텐츠 생성</Link>에서 먼저 생성하세요.
          </div>
        ) : (
          <>
            <div className="overflow-hidden rounded-lg border border-line">
              <div className="grid grid-cols-[1fr_1.2fr_1.6fr_0.7fr_1fr_auto] gap-2 px-3 py-2 bg-soft text-xs text-mute font-medium">
                <div>이름</div>
                <div>회사</div>
                <div>제목</div>
                <div>앵글</div>
                <div>검증</div>
                <div className="text-right flex items-center justify-end gap-1.5">
                  <span>승인</span>
                  <input
                    type="checkbox"
                    ref={(el) => { if (el) el.indeterminate = someApproved; }}
                    checked={allApproved}
                    disabled={eligible.length === 0}
                    onChange={(ev) => setAllApproved(ev.target.checked)}
                    title="검증 통과분 전체 승인/해제"
                  />
                </div>
              </div>
              <div className="max-h-80 overflow-auto scroll-thin">
                {generated.map((e) => {
                  const pid = e.contact_id;
                  const passed = e.validation.overall_pass;
                  return (
                    <div key={pid} className="grid grid-cols-[1fr_1.2fr_1.6fr_0.7fr_1fr_auto] gap-2 px-3 py-2 items-center text-sm border-t border-line">
                      <div className="font-medium truncate flex items-center gap-1">
                        {e.name}
                        {e.is_demo && <span className="text-[9px] px-1 py-0.5 rounded bg-accent/15 text-accent border border-accent/30 shrink-0">실발송</span>}
                      </div>
                      <div className="truncate text-mute">{e.company}</div>
                      <div className="truncate">{e.subject}</div>
                      <div className="text-xs text-mute">{ANGLE_LABEL[e.subject_variant.lead_angle] ?? e.subject_variant.lead_angle}</div>
                      <div>
                        {passed ? (
                          <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-ok/10 text-ok border border-ok/30">통과</span>
                        ) : (
                          <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-bad/10 text-bad border border-bad/30">반려 · {e.validation.failed.join(", ")}</span>
                        )}
                      </div>
                      <div className="text-right">
                        <input
                          type="checkbox"
                          checked={isApproved(pid, passed) && passed}
                          disabled={!passed}
                          onChange={(ev) => setApproved((p) => ({ ...p, [pid]: ev.target.checked }))}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-lg border border-line bg-soft/40 p-3 text-xs text-mute">
              발송 계정: <b className="text-ink">{cfg.gmail_user || "미설정"}</b>
              <span className="text-[11px]"> (로그인 프로필)</span> · 앱 비밀번호{" "}
              {cfg.gmail_app_password ? <b className="text-ok">설정됨</b> : <b className="text-warn">없음 → DRY-RUN(실제 발송 X, 추적 HTML만)</b>}.
              {" "}데모 3인은 실제 수신주소로, 그 외는 데모 주소로 발송됩니다.{" "}
              {!cfg.gmail_user && <Link href="/login" className="text-accent underline">프로필 설정</Link>}
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-line gap-2 flex-wrap">
              <div className="flex items-center gap-2.5 flex-wrap text-xs text-mute">
                <span>승인 <b className="text-ink">{approvedCount}</b>/{eligible.length}건</span>
                <button
                  onClick={() => setAllApproved(true)}
                  disabled={eligible.length === 0 || allApproved}
                  className="px-2 py-1 rounded border border-line hover:bg-soft disabled:opacity-40"
                >
                  전체 승인
                </button>
                <button
                  onClick={() => setAllApproved(false)}
                  disabled={approvedCount === 0}
                  className="px-2 py-1 rounded border border-line hover:bg-soft disabled:opacity-40"
                >
                  전체 해제
                </button>
                <span className="text-[11px]">앱 비밀번호 없으면 DRY-RUN.</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={handleExport}
                  disabled={busy}
                  className="text-xs px-3 py-2 rounded-md border border-line hover:bg-soft disabled:opacity-50"
                >
                  JSON만 내보내기
                </button>
                <button
                  onClick={handleSend}
                  disabled={busy}
                  className={"px-4 py-2 rounded-md text-sm font-medium transition " + (busy ? "bg-accent/60 text-white" : "bg-accent text-white hover:bg-accent/90")}
                >
                  {busy ? "발송 중…" : "발송 실행"}
                </button>
              </div>
            </div>
            {exportMsg && (
              <pre className="text-xs whitespace-pre-wrap rounded-lg border border-line bg-soft/50 p-3 text-ink/80 font-mono">{exportMsg}</pre>
            )}
          </>
        )}
      </section>

      {/* 행동 이력 */}
      <section className="rounded-xl border border-line bg-white p-5 space-y-3">
        <div className="flex items-baseline justify-between">
          <div>
            <h2 className="text-lg font-semibold">행동 이력 (열람·클릭·문의)</h2>
            <p className="text-xs text-mute mt-1">추적 서버의 발송·행동 로그. 각 행의 <b>[열람]/[클릭]</b>으로 개별 행동을 발생시켜 데모할 수 있습니다.</p>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={handleWeeklyReport} disabled={reportBusy} className="text-xs px-3 py-1.5 rounded-md border border-accent/40 text-accent hover:bg-accent/5 disabled:opacity-50">
              {reportBusy ? "리포트 생성 중…" : "📄 주간 리포트 생성·발송"}
            </button>
            <button onClick={handleClearEvents} className="text-xs px-3 py-1.5 rounded-md border border-bad/40 text-bad hover:bg-bad/5">이력 삭제</button>
            <button onClick={loadEvents} disabled={loadingEv} className="text-xs px-3 py-1.5 rounded-md border border-line hover:bg-soft disabled:opacity-50">
              {loadingEv ? "불러오는 중…" : "새로고침"}
            </button>
          </div>
        </div>

        <div className="text-xs text-mute -mt-1">
          일 단위로 사이클을 돌리고, 일주일치 행동(열람·클릭·문의·챗봇)을 모아 PDF 리포트로 담당자({cfg.gmail_user || "로그인 이메일"})에게 보냅니다.
        </div>
        {reportMsg && <div className="rounded-lg bg-accent/5 border border-accent/30 text-ink/80 p-3 text-xs whitespace-pre-wrap">{reportMsg}</div>}

        {evErr && <div className="rounded-lg bg-warn/5 border border-warn/30 text-mute p-3 text-xs">{evErr}</div>}

        {events.length === 0 ? (
          <div className="text-sm text-mute py-2">발송·행동 기록이 없습니다. (발송 후 여기에 열람/클릭이 쌓입니다)</div>
        ) : (
          <div className="overflow-hidden rounded-lg border border-line">
            <div className="grid grid-cols-[1.2fr_0.9fr_1.5fr_0.5fr_1fr_auto] gap-2 px-3 py-2 bg-soft text-xs text-mute font-medium">
              <div>send_id</div>
              <div>people_id</div>
              <div>제목</div>
              <div>상태</div>
              <div>행동</div>
              <div className="text-right">시뮬레이션(데모)</div>
            </div>
            {events.map((s) => {
              const opens = evCount(s, "open");
              const clicks = evCount(s, "click");
              return (
                <div key={s.send_id} className="grid grid-cols-[1.2fr_0.9fr_1.5fr_0.5fr_1fr_auto] gap-2 px-3 py-2 items-center text-xs border-t border-line">
                  <div className="font-mono truncate">{s.send_id}</div>
                  <div className="truncate text-mute">{s.people_id}</div>
                  <div className="truncate">{s.subject}</div>
                  <div className={s.status === "sent" ? "text-ok" : "text-bad"}>{s.status}</div>
                  <div>
                    <span className={opens ? "text-accent font-medium" : "text-mute"}>열람 {opens}</span>
                    <span className="text-mute"> · </span>
                    <span className={clicks ? "text-accent font-medium" : "text-mute"}>클릭 {clicks}</span>
                    {evCount(s, "form_submit") ? <span className="text-accent"> · 문의 {evCount(s, "form_submit")}</span> : null}
                    {evCount(s, "chatbot_query") ? <span className="text-accent"> · 챗봇 {evCount(s, "chatbot_query")}</span> : null}
                  </div>
                  <div className="text-right whitespace-nowrap">
                    <button
                      onClick={() => handleSimEvent(s.send_id, "open")}
                      disabled={simBusy || s.status !== "sent"}
                      className="text-[11px] px-2 py-0.5 rounded border border-line hover:bg-soft disabled:opacity-40 mr-1"
                    >
                      열람
                    </button>
                    <button
                      onClick={() => handleSimEvent(s.send_id, "click")}
                      disabled={simBusy || s.status !== "sent"}
                      className="text-[11px] px-2 py-0.5 rounded border border-line hover:bg-soft disabled:opacity-40"
                    >
                      클릭
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <footer className="text-xs text-mute pt-4 border-t border-line">
        Day1 Company AI-Native 마케팅 파이프라인 · 발송·추적 (coldmail-send) 데모
      </footer>
    </main>
  );
}
