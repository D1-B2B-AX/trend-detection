"""Pipeline orchestrator. Yields SSE-friendly event dicts for the dashboard."""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import queue
from typing import AsyncIterator

from llm import llm_mode, models_in_use
from trend.modules import discover as discover_mod
from trend.modules import extract as extract_mod
from trend.modules import fetch as fetch_mod
from trend.modules import parse as parse_mod
from trend.storage import load_channels, save_channels


# Pacing for the SSE stream. Real Claude calls already take seconds per request,
# so the dashboard can keep up naturally. In mock mode each module finishes in
# microseconds, which means the entire process flashes by before a viewer can
# read it — we add small delays so each event is visible.
_PACE_LOG_S = 0.08 if llm_mode() == "mock" else 0.0
_PACE_STAGE_S = 0.35 if llm_mode() == "mock" else 0.1


def _event(type_: str, **data) -> dict:
    return {"type": type_, "ts": dt.datetime.now().isoformat(timespec="seconds"), **data}


async def run_cycle(
    target_tags: dict[str, list[str]],
    *,
    data_source: str = "mock",
    persist: bool = True,
    demo_mode: bool = False,
) -> AsyncIterator[dict]:
    """Execute one cycle and stream events.

    Events emitted:
      meta            — initial pipeline metadata
      stage_start     — a module is starting
      log             — free-form log line within a module
      stage_done      — module completed; carries the module's primary output
      cycle_done      — entire cycle finished; carries the final trend set
      error           — terminal error
    """
    max_fetch = int(os.getenv("MAX_FETCH_PER_CYCLE", "40"))
    max_cycles = max(1, int(os.getenv("MAX_CYCLES", "1")))
    effective_data_source = data_source
    stage_gap_s = float(os.getenv("STAGE_GAP_SECONDS", str(_PACE_STAGE_S)))
    if demo_mode:
        max_fetch = int(os.getenv("DEMO_MAX_FETCH_PER_CYCLE", "20"))
        max_cycles = 1
        effective_data_source = "mock"
        stage_gap_s = float(os.getenv("DEMO_STAGE_GAP_SECONDS", "5"))
    channels = load_channels()

    yield _event(
        "meta",
        llm_mode=llm_mode(),
        models=models_in_use(),
        data_source=effective_data_source,
        target_tags=target_tags,
        total_channels=len(channels),
        max_fetch_per_cycle=max_fetch,
        max_cycles=max_cycles,
        demo_mode=demo_mode,
    )
    await asyncio.sleep(stage_gap_s)

    try:
        for cycle_idx in range(1, max_cycles + 1):
            # ---- Module 1: Fetch -----------------------------------------
            logs: list[str] = []

            def log(msg: str) -> None:
                logs.append(msg)

            yield _event("stage_start", stage="fetch", title="모듈 1 — 수집 (Fetch)")
            await asyncio.sleep(stage_gap_s)

            if demo_mode and data_source != "mock":
                log("시연 모드: 수집 소스를 mock으로 강제 전환")

            if effective_data_source == "rss":
                # 채널별 병렬 수집을 스레드에서 돌리고, 워커 로그를 큐로 실시간 스트리밍
                for line in logs:
                    yield _event("log", stage="fetch", message=line)
                    await asyncio.sleep(_PACE_LOG_S)
                logs.clear()
                log_q: queue.Queue = queue.Queue()
                fetch_fut = asyncio.ensure_future(
                    asyncio.to_thread(fetch_mod.fetch_rss, channels, target_tags, max_fetch, log_q.put)
                )
                while True:
                    try:
                        msg = log_q.get_nowait()
                    except queue.Empty:
                        if fetch_fut.done():
                            break
                        await asyncio.sleep(0.05)
                        continue
                    yield _event("log", stage="fetch", message=msg)
                raw_docs, selected_channels = await fetch_fut
            else:
                raw_docs, selected_channels = fetch_mod.fetch_mock(channels, target_tags, max_fetch, log)
                for line in logs:
                    yield _event("log", stage="fetch", message=line)
                    await asyncio.sleep(_PACE_LOG_S)
            ch_name_by_id = {c["channel_id"]: c["name"] for c in selected_channels}
            ch_weight_by_id = {c["channel_id"]: c.get("weight", 0.5) for c in selected_channels}
            per_channel_counts: dict[str, int] = {}
            for r in raw_docs:
                cid = r.get("source_channel_id") or "_unknown"
                per_channel_counts[cid] = per_channel_counts.get(cid, 0) + 1
            yield _event(
                "stage_done",
                stage="fetch",
                summary={
                    "selected_channels": len(selected_channels),
                    "raw_docs": len(raw_docs),
                },
                payload={
                    "channels": [
                        {"channel_id": c["channel_id"], "name": c["name"], "weight": c["weight"], "origin": c["origin"]}
                        for c in selected_channels
                    ],
                    "raw_docs_preview": [
                        {"raw_id": r["raw_id"], "title": r["title"], "source_channel_id": r["source_channel_id"]}
                        for r in raw_docs[:8]
                    ],
                    "per_channel_counts": [
                        {
                            "channel_id": cid,
                            "name": ch_name_by_id.get(cid, cid),
                            "weight": ch_weight_by_id.get(cid, 0.0),
                            "count": cnt,
                        }
                        for cid, cnt in sorted(per_channel_counts.items(), key=lambda kv: kv[1], reverse=True)
                    ],
                    "raw_docs": [
                        {
                            "raw_id": r["raw_id"],
                            "title": r["title"],
                            "source_channel_id": r["source_channel_id"],
                            "channel_name": ch_name_by_id.get(r["source_channel_id"], r["source_channel_id"]),
                            "url": r.get("url"),
                            "published_at": r.get("published_at"),
                            "body_preview": (r.get("body") or "")[:400],
                        }
                        for r in raw_docs
                    ],
                },
            )
            await asyncio.sleep(stage_gap_s)

            # ---- Module 2: Parse -----------------------------------------
            logs.clear()
            yield _event("stage_start", stage="parse", title="모듈 2 — 정제·구조화 (Parse)")
            await asyncio.sleep(stage_gap_s)
            parsed_docs, dropped = parse_mod.parse_documents(raw_docs, log)
            for line in logs:
                yield _event("log", stage="parse", message=line)
                await asyncio.sleep(_PACE_LOG_S)
            parse_ch_names = {c["channel_id"]: c["name"] for c in selected_channels}
            yield _event(
                "stage_done",
                stage="parse",
                summary={"parsed": len(parsed_docs), "dropped": len(dropped)},
                payload={
                    "parsed_preview": [
                        {
                            "doc_id": d["doc_id"],
                            "title": d["title"],
                            "source_channel_id": d["source_channel_id"],
                            "published_at": d["published_at"],
                        }
                        for d in parsed_docs[:8]
                    ],
                    "dropped": dropped[:5],
                    "parsed_docs": [
                        {
                            "doc_id": d["doc_id"],
                            "title": d["title"],
                            "source_channel_id": d["source_channel_id"],
                            "channel_name": parse_ch_names.get(d["source_channel_id"], d["source_channel_id"]),
                            "published_at": d["published_at"],
                            "url": d.get("url"),
                            "body_preview": (d.get("body") or "")[:400],
                        }
                        for d in parsed_docs
                    ],
                    "dropped_full": [
                        {
                            "doc_id": d["doc_id"],
                            "title": d["title"],
                            "source_channel_id": d["source_channel_id"],
                            "reason": d.get("reason"),
                        }
                        for d in dropped
                    ],
                },
            )
            await asyncio.sleep(stage_gap_s)

            # ---- Module 3: Extract ---------------------------------------
            logs.clear()
            yield _event("stage_start", stage="extract", title="모듈 3 — 신호 추출 (Extract)")
            await asyncio.sleep(stage_gap_s)
            if demo_mode:
                yield _event("log", stage="extract", message="시연 모드: 빠른 실행을 위해 주제 태깅을 mock로 처리")
            # 병렬 태깅을 스레드에서 돌리고, 문서별 완료 로그를 큐로 실시간 스트리밍
            tag_q: queue.Queue = queue.Queue()
            tag_fut = asyncio.ensure_future(
                asyncio.to_thread(
                    extract_mod.tag_documents,
                    parsed_docs,
                    tag_q.put,
                    force_mock=demo_mode,
                    max_llm_docs_override=(0 if demo_mode else None),
                )
            )
            while True:
                try:
                    msg = tag_q.get_nowait()
                except queue.Empty:
                    if tag_fut.done():
                        break
                    await asyncio.sleep(0.05)
                    continue
                yield _event("log", stage="extract", message=msg)
            tag_results = await tag_fut
            logs.clear()
            trends, agg = extract_mod.aggregate(parsed_docs, tag_results, channels, log, demo_mode=demo_mode)
            for line in logs:
                yield _event("log", stage="extract", message=line)
                await asyncio.sleep(_PACE_LOG_S)
            extract_doc_meta = {
                d["doc_id"]: {
                    "title": d["title"],
                    "source_channel_id": d["source_channel_id"],
                    "channel_name": parse_ch_names.get(d["source_channel_id"], d["source_channel_id"]),
                    "url": d.get("url"),
                    "published_at": d.get("published_at"),
                }
                for d in parsed_docs
            }
            doc_tags = []
            for tr in tag_results:
                meta = extract_doc_meta.get(tr["doc_id"], {})
                doc_tags.append(
                    {
                        "doc_id": tr["doc_id"],
                        "title": meta.get("title", ""),
                        "source_channel_id": meta.get("source_channel_id"),
                        "channel_name": meta.get("channel_name"),
                        "url": meta.get("url"),
                        "published_at": meta.get("published_at"),
                        "topics": tr.get("topics", []),
                    }
                )
            # 2차 수집 (Amplify) — Module 3 끝에 silent하게 끼움.
            # 별도 SSE stage 이벤트는 보내지 않음 (프론트엔드 stages 리스트에 amplify
            # 미정의 상태라 그쪽 건드리지 않기 위해). 로그는 extract stage 안에 흘림.
            if not demo_mode:
                logs.clear()
                trends = extract_mod.amplify_trends(trends, log)
                for line in logs:
                    yield _event("log", stage="extract", message=line)
                    await asyncio.sleep(_PACE_LOG_S)

            yield _event(
                "stage_done",
                stage="extract",
                summary={"topics": len(trends), "top_topic": trends[0]["topic"] if trends else None},
                payload={"trends": trends, "doc_tags": doc_tags, "aggregate": agg},
            )
            await asyncio.sleep(stage_gap_s)

            # ---- Module 4: Discover --------------------------------------
            logs.clear()
            yield _event("stage_start", stage="discover", title="모듈 4 — 탐색 확장 (Discover)")
            await asyncio.sleep(stage_gap_s)
            if demo_mode:
                log("시연 모드: 모듈 4 탐색 확장은 생략")
                new_channels = []
            else:
                new_channels = discover_mod.discover(trends, channels, target_tags, log)
            for line in logs:
                yield _event("log", stage="discover", message=line)
                await asyncio.sleep(_PACE_LOG_S)

            if new_channels:
                channels.extend(new_channels)
                if persist:
                    save_channels(channels)

            yield _event(
                "stage_done",
                stage="discover",
                summary={"new_channels": len(new_channels)},
                payload={"new_channels": new_channels},
            )
            await asyncio.sleep(stage_gap_s)

            # ---- Final -----------------------------------------------------
            yield _event(
                "cycle_done",
                cycle_index=cycle_idx,
                total_cycles=max_cycles,
                trends=trends,
                new_channels=new_channels,
                stats={
                    "raw_docs": len(raw_docs),
                    "parsed_docs": len(parsed_docs),
                    "dropped_docs": len(dropped),
                    "topics": len(trends),
                    "new_channels": len(new_channels),
                },
            )
    except Exception as e:  # any unhandled failure stops the stream
        yield _event("error", message=f"{type(e).__name__}: {e}")
        raise
