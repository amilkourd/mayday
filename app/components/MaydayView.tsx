"use client";
// The Mayday takeover: LUNAR in huge type, the tag on its floor, the way out, and the orders that wait for Command.
import { PX_PER_M, TRUCK } from "@/lib/building";
import { cap, clock, type Incident, type Order } from "@/lib/events";
import { replay } from "@/lib/replay";
import FloorPlan from "./FloorPlan";
import { Badge, Exercise, Icon } from "./ui";

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[52px_minmax(0,1fr)] items-center gap-x-4 border-b border-white/10 py-3 last:border-0">
      <span className="mono text-[34px] leading-none text-red">{k}</span>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">{children}</div>
    </div>
  );
}

function MaydayOrder({ o, n }: { o: Order; n: number }) {
  return (
    <div className="tint-red flex flex-wrap items-center gap-x-5 gap-y-3 p-5">
      <Badge n={n} tone="red" />
      <div className="flex min-w-[220px] grow flex-col gap-1">
        <span className="text-[13.5px] text-orange">Seraph proposes</span>
        <span className="display text-[24px] font-light leading-tight">{o.text}</span>
        {o.route ? <span className="text-[15px] text-ink2">{o.reason}</span> : null}
      </div>
      {o.status === "pending" ? (
        <div className="flex gap-2.5">
          <button type="button" className="btn btn-primary" onClick={() => replay.decide(o.id, "confirmed")}>
            Confirm
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => replay.decide(o.id, "rejected")}>
            Reject
          </button>
        </div>
      ) : (
        <span className="flex items-center gap-2.5 text-[17px]">
          {o.status === "confirmed" ? <Icon.check /> : <Icon.x />}
          {o.status === "confirmed" ? "Confirmed · on the radio" : "Rejected"}
          <span className="mono text-[14px] text-ink2">{clock(o.decidedAt ?? 0)}</span>
        </span>
      )}
    </div>
  );
}

export default function MaydayView({ incident: s, onClose }: { incident: Incident; onClose?: () => void }) {
  const m = s.mayday!;
  const L = m.lunar;
  const crew = s.crews.find((c) => c.unit === m.unit);
  const pos = crew ?? { x: L.location.x, y: L.location.y, level: L.location.level };
  // what the two truck anchors measure, and the position the formula gives back
  const [A, B] = TRUCK.anchors;
  const rA = Math.hypot(pos.x - A.x, pos.y - A.y) / PX_PER_M;
  const rB = Math.hypot(pos.x - B.x, pos.y - B.y) / PX_PER_M;
  const d = Math.hypot(A.x - B.x, A.y - B.y) / PX_PER_M;
  const along = (rB * rB - rA * rA + d * d) / (2 * d);
  const depth = Math.sqrt(Math.max(0, rB * rB - along * along));
  const orders = s.orders.filter((o) => o.mayday);
  const left = s.route?.words.includes("left");

  return (
    <div className="absolute inset-0 z-40 flex flex-col overflow-y-auto border-t-[5px] border-red" style={{ background: "rgba(34,7,8,0.72)", WebkitBackdropFilter: "blur(26px) saturate(140%)", backdropFilter: "blur(26px) saturate(140%)" }}>
      <header className="flex flex-wrap items-end justify-between gap-6 px-10 pb-2 pt-7">
        <h1 className="display text-[clamp(72px,9vw,132px)] font-light leading-[0.86] tracking-[-0.05em] text-red">Mayday</h1>
        <div className="flex items-end gap-6">
          <div className="mb-2 flex items-center gap-3">
            <Exercise />
            {onClose ? (
              <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
                Board
              </button>
            ) : null}
          </div>
          <div className="flex flex-col items-end">
            <span className="num text-[72px] leading-none">{clock(s.t - m.t)}</span>
            <span className="text-[14px] text-ink2">since the call</span>
          </div>
        </div>
      </header>

      <div className="flex grow flex-wrap items-start gap-8 px-10 pb-8 pt-4">
        <div className="flex min-w-0 flex-[1_1_560px] flex-col gap-5">
        <section aria-label="LUNAR" className="flex flex-col">
          <Row k="L">
            <span className="display text-[44px] font-light leading-none tracking-[-0.03em]">
              Floor {L.location.level} · {L.location.side} · {L.location.depth_m} m in
            </span>
            <span className="chip">per {L.location.source}</span>
          </Row>
          <Row k="U">
            <span className="display text-[44px] font-light leading-none tracking-[-0.03em]">{L.unit}</span>
          </Row>
          <Row k="N">
            <span className="display text-[44px] font-light leading-none tracking-[-0.03em]">{L.name}</span>
          </Row>
          <Row k="A">
            <span className="display text-[44px] font-light leading-none tracking-[-0.03em]">{cap(L.air.state)}</span>
            <span className="grid h-11 w-[230px] grid-cols-4 gap-1.5" aria-hidden="true">
              <span className="glow-red rounded-[16px] bg-red" />
              <span className="rounded-[16px] bg-white/10" />
              <span className="rounded-[16px] bg-white/10" />
              <span className="rounded-[16px] bg-white/10" />
            </span>
            <span className="chip">per {L.air.source}</span>
          </Row>
          <Row k="R">
            <span className="display text-[44px] font-light leading-none tracking-[-0.03em]">{L.resources}</span>
          </Row>
        </section>
          <div className="flex flex-col gap-3">
            {orders.map((o, i) => (
              <MaydayOrder key={o.id} o={o} n={i + 1} />
            ))}
          </div>
        </div>

        <section className="plate flex min-w-0 flex-[0_1_500px] flex-col gap-3 p-4">
          <div className="relative overflow-hidden rounded-[20px] bg-black/35">
            <FloorPlan level={pos.level} incident={s} className="block w-full" />
            <span className="absolute left-3 top-3 text-[12.5px] text-ink2">Rear</span>
            <span className="absolute bottom-3 left-3 text-[12.5px] text-ink2">Front</span>
            <div className="hud absolute left-3 top-9 w-[168px] px-3 py-2">
              <div className="mono flex justify-between text-[10.5px] text-ink2">
                <span>Tag · {m.unit}</span>
                <span>UWB</span>
              </div>
              <div className="hud-line mt-1.5 flex items-baseline justify-between pt-1">
                <span className="mono text-[10.5px] text-ink2">Anchor A</span>
                <span className="num text-[24px]">{rA.toFixed(1)}<span className="ml-1 text-[12px]">m</span></span>
              </div>
              <div className="hud-line flex items-baseline justify-between pt-1">
                <span className="mono text-[10.5px] text-ink2">Anchor B</span>
                <span className="num text-[24px]">{rB.toFixed(1)}<span className="ml-1 text-[12px]">m</span></span>
              </div>
              <div className="hud-line flex items-baseline justify-between pt-1">
                <span className="mono text-[10.5px] text-ink2">x · y</span>
                <span className="num text-[17px]">{depth.toFixed(1)} · {along.toFixed(1)}</span>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-4 px-1 pb-1">
            <span className="flex h-14 w-14 flex-none items-center justify-center rounded-[16px] bg-white/10 text-teal">{left ? <Icon.turnLeft size={28} /> : <Icon.turnRight size={28} />}</span>
            {s.route ? (
              <div className="flex grow flex-col">
                <span className="num text-[30px] leading-none">{s.route.lengthM} m</span>
                <span className="text-[14px] text-ink2">{cap(s.route.words)}</span>
              </div>
            ) : (
              <div className="flex grow flex-col">
                <span className="display text-[20px] font-light">Way out</span>
                <span className="text-[14px] text-ink2">The route finder is working on it</span>
              </div>
            )}
            <span className="floor-badge">{pos.level}</span>
          </div>
        </section>
      </div>

    </div>
  );
}
