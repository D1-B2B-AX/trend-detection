"""제목(subject) agent — 본문과 분리. 학습 가능한 variant knob + 다수 후보 생성/선택.

knob 3종 (열람/클릭 데이터가 쌓이면 variant별 성과로 정책 학습):
  1. include_name : 이름/호칭(회사명)을 제목에 넣는지
  2. use_brackets : [주제] 대괄호 말머리를 다는지
  3. lead_angle   : 메인 앵글 (trend / reference / fail / material)

학습 전(config.SUBJECT_EXPLORE=True)에는 contact_id 해시로 variant를 탐색적으로 분산해
A/B 데이터를 모은다. 출력에 variant·candidates를 기록 → 추후 열람/클릭과 조인해 정책 학습.
학습 후에는 data/subject_policy.json(있으면)을 읽어 세그먼트별 최적 variant를 적용한다.
"""
import hashlib
import json
import os

import config
from llm import PRO_MODEL, call_json

_HERE = os.path.dirname(os.path.abspath(__file__))
_POLICY_PATH = os.path.join(_HERE, "data", "subject_policy.json")


def _h(s: str, mod: int) -> int:
    return int(hashlib.sha1(s.encode("utf-8")).hexdigest(), 16) % mod


def _available_angles(classification: dict, reference) -> list[str]:
    """앵글은 데이터가 있을 때만 후보가 된다(reference/fail은 조건부)."""
    angles = ["trend", "material"]
    if reference is not None:
        angles.append("reference")
    if "has_fail_history" in classification.get("segment_flags", []):
        angles.append("fail")
    return angles


def _load_policy():
    if os.path.exists(_POLICY_PATH):
        try:
            return json.load(open(_POLICY_PATH, encoding="utf-8"))
        except Exception:
            return None
    return None


def choose_variant(contact: dict, classification: dict, reference, cfg=config) -> dict:
    cid = contact["contact_id"]
    angles = _available_angles(classification, reference)
    policy = None if cfg.SUBJECT_EXPLORE else _load_policy()

    if policy:
        # 학습된 정책: 세그먼트 키(예: primary discipline)별 최적 variant. 없으면 탐색 폴백.
        seg = (contact.get("tags") or ["etc"])[0]
        v = policy.get(seg) or policy.get("_default")
        if v:
            la = v.get("lead_angle", "trend")
            return {
                "include_name": bool(v.get("include_name", True)),
                "use_brackets": bool(v.get("use_brackets", True)),
                "lead_angle": la if la in angles else angles[0],
            }
    # 탐색(분산): 결정적 해시로 knob을 흩뿌려 A/B 데이터 수집
    return {
        "include_name": _h(cid + "n", 2) == 0,
        "use_brackets": _h(cid + "b", 2) == 0,
        "lead_angle": angles[_h(cid + "a", len(angles))],
    }


def _angle_source(angle: str, trend: dict, reference, classification: dict) -> str:
    if angle == "reference" and reference:
        return f"동종업계 사례: {reference.get('company_label')} — {reference.get('summary')} (성과 {reference.get('outcome_metric')})"
    if angle == "fail":
        return f"지난 논의 이탈 맥락: {classification.get('flag_detail', {}).get('has_fail_history', '')}"
    if angle == "material":
        return f"자료/가이드 제공 강조 — 주제: {trend.get('keyword')}"
    return f"트렌드 키워드: {trend.get('keyword')} — {trend.get('summary')}"


def build_subject_prompt(contact, trend, reference, classification, variant, cfg=config) -> dict:
    angle = variant["lead_angle"]
    rules = [f"메인 앵글: {cfg.LEAD_ANGLE_LABEL.get(angle, angle)} 중심으로 잡는다."]
    if variant["include_name"]:
        rules.append("수신자 이름은 '{이름}님' 형태로 넣는다. '실무자' 같은 내부 직급 코드는 호칭으로 쓰지 않는다(팀장·임원 직함은 사용 가능).")
    else:
        rules.append("제목에 이름/회사명을 넣지 않는다.")
    if variant["use_brackets"]:
        rules.append("맨 앞에 [핵심키워드]처럼 대괄호 말머리를 단다.")
    else:
        rules.append("대괄호 말머리를 쓰지 않는다.")

    system = (
        "당신은 B2B 콜드메일 제목 카피라이터입니다. 열람률을 높이는, 사람의 이목을 끄는 한국어 제목을 만듭니다. "
        "과장·낚시성 스팸 표현은 피하고, 받은편지함에서 눈에 띄되 신뢰감 있는 톤을 유지합니다. "
        "출력은 반드시 JSON: {\"candidates\": [string, ...], \"chosen\": string}"
    )
    user = (
        f"[수신자] {contact.get('company')} / {contact.get('name')} / {contact.get('job_title')}\n"
        f"[소재] {_angle_source(angle, trend, reference, classification)}\n\n"
        f"규칙:\n- " + "\n- ".join(rules) + "\n\n"
        f"위 규칙을 지켜 서로 다른 매력적인 제목 {cfg.N_SUBJECT_CANDIDATES}개를 만들고, "
        f"그 중 열람률이 가장 높을 것 같은 1개를 chosen으로 고르세요. 제목은 각 35자 이내."
    )
    return {"system": system, "user": user,
            "_meta": {"angle": angle, "variant": variant, "contact": contact, "trend": trend, "reference": reference}}


def _mock_subject(contact, trend, reference, variant, cfg) -> dict:
    angle = variant["lead_angle"]
    core = {
        "trend": trend.get("keyword", "AI 교육 트렌드"),
        "reference": f"{(reference or {}).get('company_label', '동종업계')} 사례",
        "fail": "지난 논의, 이번엔 이어가요",
        "material": f"{trend.get('keyword', 'AI 교육')} 자료",
    }[angle]
    head = f"[{cfg.LEAD_ANGLE_LABEL.get(angle, '제안')}] " if variant["use_brackets"] else ""
    who = f"{contact['company']} {contact['name']}님, " if variant["include_name"] else ""
    chosen = f"{head}{who}{core}"
    candidates = [chosen, f"{who}{core} 안내드립니다", f"{core}, 지금 확인해 보세요"]
    return {"chosen": chosen, "candidates": candidates, "variant": variant}


def generate_subject(contact, trend, reference, classification, variant, mock=False, cfg=config) -> dict:
    # 프롬프트는 mock/real 둘 다 빌드해서 결과에 함께 싣는다(UI 투명성: '이 사람에게 들어간 지시').
    prompt = build_subject_prompt(contact, trend, reference, classification, variant, cfg)
    if mock:
        out = _mock_subject(contact, trend, reference, variant, cfg)
    else:
        res = call_json(prompt["user"], system=prompt["system"], model=PRO_MODEL, max_tokens=512, thinking_budget=0)
        candidates = [str(c).strip() for c in (res.get("candidates") or []) if str(c).strip()] if isinstance(res, dict) else []
        chosen = str((res or {}).get("chosen") or (candidates[0] if candidates else "")).strip()
        if not chosen:
            raise ValueError("제목 생성 실패(빈 결과)")
        if chosen not in candidates:
            candidates = [chosen] + candidates
        out = {"chosen": chosen, "candidates": candidates[: cfg.N_SUBJECT_CANDIDATES + 1], "variant": variant}
    out["prompt_system"] = prompt["system"]
    out["prompt_user"] = prompt["user"]
    return out
