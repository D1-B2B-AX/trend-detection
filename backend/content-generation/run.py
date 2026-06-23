"""진입점 (명세서 §9).

  python run.py            # 실제 모드 (GEMINI_API_KEY 있으면 Gemini, 없으면 자동 mock)
  python run.py --mock     # mock 모드 (키 불필요)
  python run.py --limit 20 # 상위 N명만 (테스트)
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.dirname(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pipeline import run_pipeline  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="개인화 이메일 콘텐츠 generation 파이프라인")
    ap.add_argument("--mock", action="store_true", help="mock 모드 (API 키 불필요)")
    ap.add_argument("--limit", type=int, default=None, help="상위 N명만 생성 (테스트)")
    ap.add_argument("--targets", type=str, default=None, help="쉼표구분 contact_id 명단 — 이들 + 데모만 생성 (2단계 샘플링 결과)")
    ap.add_argument("--exact", action="store_true", help="데모 자동 포함 없이 --targets 명단만 생성 (시연 모드)")
    args = ap.parse_args()

    target_ids = [t.strip() for t in args.targets.split(",") if t.strip()] if args.targets else None
    payload = run_pipeline(mock=args.mock, limit=args.limit, target_ids=target_ids, exact=args.exact)
    s = payload["summary"]
    print("\n===== 요약 =====")
    print(f"mode               : {payload['mode']}")
    print(f"대상(후보)         : {s['total_candidates']}")
    print(f"생성 완료          : {s['generated']}")
    print(f"검증 통과          : {s['validation_passed']} (재생성 {s['regenerations']}회)")
    print(f"flag 분포          : {s['flag_distribution']}")
    print(f"제목 앵글 분포      : {s['subject_angle_distribution']}")
    print(f"reference 매칭      : {s['reference_matched']}")
    print(f"에러               : {s['errors']}")


if __name__ == "__main__":
    main()
