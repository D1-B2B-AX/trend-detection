"use client";

// CTA 클릭 시 열리는 랜딩 — 왼쪽: cta_type별 웹폼(자료신청/스킬진단/데모계정) / 오른쪽: 상담 챗봇.
// PDF 미리보기 없이 폼이 바로 뜬다. 컨텍스트는 sessionStorage "landing.ctx" (cold-email 페이지가 주입).
import { useEffect, useRef, useState } from "react";

import { askChatbot } from "@/lib/content-gen";

type CtaType = "material" | "diagnosis" | "demo";
type Ctx = {
  name?: string;
  company?: string;
  email?: string;
  cta?: string;
  cta_type?: CtaType;
  product?: string;
  topic?: string;
  qa_context?: string;
};
type Msg = { role: "user" | "bot"; text: string };
type Field = { key: string; label: string; placeholder?: string; type?: "text" | "date" | "select"; options?: string[] };

const FORM_BY_TYPE: Record<CtaType, { title: string; desc: string; submit: string; done: string; extra: Field[] }> = {
  material: {
    title: "자료 신청",
    desc: "신청해 주시면 맞춤 자료를 영업일 1일 내 이메일로 보내드립니다.",
    submit: "자료 받기",
    done: "신청이 접수되었습니다. 자료를 곧 이메일로 보내드리겠습니다 🙌",
    extra: [],
  },
  diagnosis: {
    title: "AI 스킬 진단 신청",
    desc: "조직의 현재 AI 활용 수준을 진단해 드립니다. 영업일 1일 내 진단 링크를 보내드립니다.",
    submit: "진단 신청",
    done: "진단 신청이 접수되었습니다. 곧 진단 링크를 보내드리겠습니다 🙌",
    extra: [
      { key: "headcount", label: "진단 대상 인원", placeholder: "예: 30명" },
      { key: "job", label: "대상 직무", placeholder: "예: 마케팅·기획·영업" },
      { key: "level", label: "현재 AI 활용 수준", type: "select", options: ["거의 없음", "일부 도입", "적극 활용"] },
    ],
  },
  demo: {
    title: "체험형 데모 계정 신청",
    desc: "데모 계정으로 커리큘럼을 직접 체험해 보세요. 영업일 1일 내 계정을 보내드립니다.",
    submit: "데모 계정 신청",
    done: "데모 계정 신청이 접수되었습니다. 곧 계정 정보를 보내드리겠습니다 🙌",
    extra: [
      { key: "headcount", label: "사용 인원", placeholder: "예: 10명" },
      { key: "startDate", label: "희망 시작일", type: "date" },
    ],
  },
};

export default function LandingPage() {
  const [ctx, setCtx] = useState<Ctx>({});
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [followUps, setFollowUps] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({ name: "", company: "", email: "", message: "" });
  const [submitted, setSubmitted] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem("landing.ctx");
      const c: Ctx = raw ? JSON.parse(raw) : {};
      setCtx(c);
      setForm((f) => ({ ...f, name: c.name || "", company: c.company || "", email: c.email || "" }));
      const who = c.name ? `${c.name}님` : "고객님";
      setMessages([{ role: "bot", text: `안녕하세요, ${who}! ${c.topic || "AI 교육"} 관련 궁금한 점을 무엇이든 물어보세요.` }]);
      setFollowUps(["도입 사례가 있나요?", "교육 기간과 비용은?", c.cta || "상담 신청"]);
    } catch {
      setMessages([{ role: "bot", text: "안녕하세요! Day1 Company 상담 챗봇입니다. 무엇이 궁금하신가요?" }]);
    }
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send(q: string) {
    const question = q.trim();
    if (!question || busy) return;
    const history = messages.map((m) => ({ role: m.role === "user" ? "user" : "bot", text: m.text }));
    setMessages((m) => [...m, { role: "user", text: question }]);
    setInput("");
    setFollowUps([]);
    setBusy(true);
    try {
      const res = await askChatbot({ question, product: ctx.product, topic: ctx.topic, cta: ctx.cta, qa_context: ctx.qa_context, history });
      setMessages((m) => [...m, { role: "bot", text: res.answer }]);
      setFollowUps(res.follow_ups || []);
    } finally {
      setBusy(false);
    }
  }

  const kind: CtaType = ctx.cta_type && FORM_BY_TYPE[ctx.cta_type] ? ctx.cta_type : "material";
  const f = FORM_BY_TYPE[kind];
  const setField = (k: string, v: string) => setForm((cur) => ({ ...cur, [k]: v }));

  return (
    <main className="max-w-6xl mx-auto p-6 md:p-10">
      <header className="mb-6">
        <div className="text-xs text-mute">Day1 Company · 맞춤 제안</div>
        <h1 className="text-2xl font-bold tracking-tight">
          {ctx.company ? `${ctx.company}를 위한 ` : ""}{ctx.cta || f.title}
        </h1>
      </header>

      <div className="grid md:grid-cols-[1.4fr_1fr] gap-6 items-start">
        {/* 왼쪽: cta_type별 웹폼 — CTA 클릭 시 바로 표시 */}
        <section className="rounded-xl border border-line bg-white p-5">
          <div className="flex items-center gap-2 mb-1">
            <h2 className="font-semibold">{kind === "material" ? (ctx.cta || "맞춤 자료") : f.title}</h2>
            <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-accent/10 text-accent border border-accent/30">{kind}</span>
          </div>

          {kind === "material" ? (
            /* 자료제공 — 신청 폼이 아니라 자료를 바로 제공(열람 + PDF 저장) */
            <div className="space-y-3">
              <p className="text-xs text-mute">요청하신 자료입니다. 바로 확인하시고, 필요하면 PDF로 저장하세요. 추가 문의는 오른쪽 상담 챗봇을 이용하세요.</p>
              <article className="rounded-lg border border-line bg-soft/30 p-4 space-y-3 text-sm leading-relaxed">
                <div>
                  <div className="text-[11px] text-mute">DAY1 COMPANY · 맞춤 자료</div>
                  <div className="font-semibold mt-0.5">{ctx.topic || "AI 교육"} — {ctx.company ? `${ctx.company} 맞춤 제안` : "맞춤 제안"}</div>
                </div>
                <div>
                  <div className="font-medium mb-1">제안 개요</div>
                  <p className="text-mute">{ctx.product || "Day1 직무별 AI 교육 / 리더십·PBL·AX 진단"}을 중심으로 현업 적용형 커리큘럼을 제안드립니다.</p>
                </div>
                {ctx.qa_context && (
                  <div>
                    <div className="font-medium mb-1">핵심 내용</div>
                    <ul className="list-disc pl-5 text-mute space-y-0.5">
                      {ctx.qa_context.split("\n").map((l) => l.trim()).filter(Boolean).map((line, i) => <li key={i}>{line}</li>)}
                    </ul>
                  </div>
                )}
                <div className="text-[11px] text-bad">(데모 — 실제 자료/PDF 본문은 추후 제공)</div>
              </article>
              <button onClick={() => window.print()} className="text-sm px-4 py-2 rounded-md bg-ink text-white hover:opacity-90">PDF로 저장 / 인쇄</button>
            </div>
          ) : submitted ? (
            <div className="rounded-lg bg-accent/5 border border-accent/30 text-accent p-3 text-sm">{f.done}</div>
          ) : (
            <>
              <p className="text-xs text-mute mb-3">{f.desc}</p>
              <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); setSubmitted(true); }}>
                <input className="w-full text-sm border border-line rounded px-3 py-2" placeholder="이름" autoComplete="name" value={form.name} onChange={(e) => setField("name", e.target.value)} />
                <input className="w-full text-sm border border-line rounded px-3 py-2" placeholder="회사" autoComplete="organization" value={form.company} onChange={(e) => setField("company", e.target.value)} />
                <input className="w-full text-sm border border-line rounded px-3 py-2" type="email" placeholder="이메일" autoComplete="email" value={form.email} onChange={(e) => setField("email", e.target.value)} />
                {f.extra.map((fld) => (
                  <div key={fld.key}>
                    <label className="text-xs text-mute">{fld.label}</label>
                    {fld.type === "select" ? (
                      <select className="w-full text-sm border border-line rounded px-3 py-2 bg-white mt-0.5" value={form[fld.key] || ""} onChange={(e) => setField(fld.key, e.target.value)}>
                        <option value="">선택</option>
                        {fld.options!.map((o) => <option key={o} value={o}>{o}</option>)}
                      </select>
                    ) : (
                      <input className="w-full text-sm border border-line rounded px-3 py-2 mt-0.5" type={fld.type || "text"} placeholder={fld.placeholder} value={form[fld.key] || ""} onChange={(e) => setField(fld.key, e.target.value)} />
                    )}
                  </div>
                ))}
                <textarea className="w-full text-sm border border-line rounded px-3 py-2" rows={3} placeholder="추가 문의 (선택)" value={form.message} onChange={(e) => setField("message", e.target.value)} />
                <button type="submit" className="w-full text-sm px-4 py-2 rounded-md bg-ink text-white hover:opacity-90">{f.submit}</button>
              </form>
            </>
          )}
        </section>

        {/* 오른쪽: 상담 챗봇 (항상 표시) */}
        <section className="rounded-xl border border-line bg-white flex flex-col h-[34rem] sticky top-6">
          <div className="px-4 py-3 border-b border-line text-sm font-semibold">상담 챗봇</div>
          <div className="flex-1 overflow-auto p-4 space-y-3">
            {messages.map((m, i) => (
              <div key={i} className={m.role === "user" ? "text-right" : "text-left"}>
                <span className={"inline-block text-sm px-3 py-2 rounded-2xl max-w-[85%] whitespace-pre-wrap " + (m.role === "user" ? "bg-ink text-white" : "bg-soft text-ink")}>{m.text}</span>
              </div>
            ))}
            {busy && <div className="text-xs text-mute">답변 작성 중…</div>}
            <div ref={endRef} />
          </div>
          {followUps.length > 0 && (
            <div className="px-4 pb-2 flex flex-wrap gap-1">
              {followUps.map((q, i) => (
                <button key={i} onClick={() => send(q)} className="text-xs px-2 py-1 rounded-full border border-line text-mute hover:bg-soft">{q}</button>
              ))}
            </div>
          )}
          <form className="p-3 border-t border-line flex gap-2" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <input className="flex-1 text-sm border border-line rounded px-3 py-2" placeholder="궁금한 점을 입력하세요" value={input} onChange={(e) => setInput(e.target.value)} />
            <button type="submit" disabled={busy} className="text-sm px-4 py-2 rounded-md bg-ink text-white disabled:opacity-50">보내기</button>
          </form>
        </section>
      </div>
    </main>
  );
}
