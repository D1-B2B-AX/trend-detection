"use client";

import type { Channel } from "@/lib/trend";

export function ChannelList({ channels }: { channels: Channel[] }) {
  if (!channels.length) return null;
  return (
    <div className="rounded-lg border border-line bg-white">
      <div className="px-3 py-2 border-b border-line text-xs text-mute">
        선택된 태그에 매칭된 시드 채널 — {channels.length}개 (가중치 순)
      </div>
      <ul className="divide-y divide-line max-h-56 overflow-auto scroll-thin">
        {channels.map((c) => (
          <li key={c.channel_id} className="px-3 py-1.5 flex items-center gap-3 text-sm">
            <WeightBar weight={c.weight} />
            <div className="flex-1 min-w-0">
              <div className="truncate font-medium">{c.name}</div>
            </div>
            <span
              className={
                "text-[10px] px-1.5 py-0.5 rounded " +
                (c.origin === "discovered" ? "bg-ink text-white" : "bg-soft text-mute")
              }
            >
              {c.origin}
            </span>
            <span className="text-[10px] text-mute uppercase">{c.fetch_method}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function WeightBar({ weight }: { weight: number }) {
  return (
    <div className="w-14 h-1.5 bg-line rounded-full overflow-hidden shrink-0" title={`weight ${weight.toFixed(2)}`}>
      <div
        className="h-full bg-accent"
        style={{ width: `${Math.round(Math.min(1, Math.max(0, weight)) * 100)}%` }}
      />
    </div>
  );
}
