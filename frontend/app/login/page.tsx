"use client";

// 데모용 회원가입/로그인 — 이메일·성함·직급·SMTP 앱 비밀번호를 입력해 프로필로 저장한다.
// 저장된 프로필은 콜드메일 서명(성함·직급), 발송 SMTP 자격, 주간 리포트 수신자로 쓰인다.
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import { clearProfile, getProfile, saveProfile } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [form, setForm] = useState({ email: "", name: "", title: "", smtpAppPassword: "" });
  const [saved, setSaved] = useState(false);
  const [existing, setExisting] = useState(false);

  useEffect(() => {
    const p = getProfile();
    if (p) {
      setForm({ email: p.email, name: p.name, title: p.title, smtpAppPassword: p.smtpAppPassword });
      setExisting(true);
    }
  }, []);

  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const canSave = form.email.trim() && form.name.trim();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave) return;
    saveProfile({
      email: form.email.trim(),
      name: form.name.trim(),
      title: form.title.trim() || "Day1 Company · B2B 교육 컨설턴트",
      smtpAppPassword: form.smtpAppPassword.replace(/\s/g, ""),
    });
    setSaved(true);
    setTimeout(() => router.push("/"), 600);
  }

  return (
    <main className="max-w-md mx-auto p-6 md:p-10">
      <header className="mb-6">
        <div className="text-xs text-mute">Day1 Company · 담당자 프로필</div>
        <h1 className="text-2xl font-bold tracking-tight">{existing ? "프로필 수정" : "회원가입 / 로그인"}</h1>
        <p className="text-sm text-mute mt-1">
          입력하신 성함·직급은 <b>콜드메일 서명</b>에, 이메일·SMTP 앱 비밀번호는 <b>발송과 주간 리포트 수신</b>에 사용됩니다. (데모 — 로컬에만 저장)
        </p>
      </header>

      <form onSubmit={submit} className="space-y-3 rounded-xl border border-line bg-white p-5">
        <Field label="이메일 (발송 계정 · 리포트 수신)">
          <input className="w-full text-sm border border-line rounded px-3 py-2" type="email" autoComplete="email" placeholder="you@gmail.com" value={form.email} onChange={(e) => set("email", e.target.value)} />
        </Field>
        <Field label="성함 (콜드메일 서명 · ~~ 드림)">
          <input className="w-full text-sm border border-line rounded px-3 py-2" autoComplete="name" placeholder="홍길동" value={form.name} onChange={(e) => set("name", e.target.value)} />
        </Field>
        <Field label="직급/직함 (서명 윗줄)">
          <input className="w-full text-sm border border-line rounded px-3 py-2" placeholder="Day1 Company · B2B 교육 컨설턴트" value={form.title} onChange={(e) => set("title", e.target.value)} />
        </Field>
        <Field label="SMTP 앱 비밀번호 (Gmail 앱 비밀번호 16자리)">
          <input className="w-full text-sm border border-line rounded px-3 py-2" type="password" autoComplete="off" placeholder="실발송 시에만 필요 (비우면 DRY-RUN)" value={form.smtpAppPassword} onChange={(e) => set("smtpAppPassword", e.target.value)} />
        </Field>

        <button type="submit" disabled={!canSave} className={"w-full text-sm px-4 py-2 rounded-md font-medium " + (canSave ? "bg-ink text-white hover:opacity-90" : "bg-line text-mute cursor-not-allowed")}>
          {saved ? "저장됨 ✓ 이동 중…" : existing ? "프로필 저장" : "가입하고 시작"}
        </button>
        {existing && (
          <button type="button" onClick={() => { clearProfile(); setForm({ email: "", name: "", title: "", smtpAppPassword: "" }); setExisting(false); }} className="w-full text-xs text-mute hover:text-bad">
            로그아웃 (프로필 삭제)
          </button>
        )}
      </form>

      <div className="mt-4 text-xs text-mute text-center">
        <Link href="/" className="text-accent underline">건너뛰고 둘러보기 →</Link>
      </div>
    </main>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="text-xs text-mute">{label}</label>
      <div className="mt-0.5">{children}</div>
    </div>
  );
}
