"use client";
// The Command tablet: the building fills the screen, glass panels float over it.
import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import { floorName } from "@/lib/building";
import { clock, flatLine, per, type Crew, type Flat, type Hazard, type Incident, type Order } from "@/lib/events";
import type { ModelStatus } from "@/lib/live";
import { replay, useReplay } from "@/lib/replay";
import CallDrawer from "./CallDrawer";
import Chrome from "./Chrome";
import MaydayView from "./MaydayView";
import Transport from "./Transport";
import { Badge, Group, Icon } from "./ui";

const Building3D = dynamic(() => import("./Building3D"), { ssr: false });

const ago = (now: number, t: number) => {
  const s = Math.max(0, Math.round(now - t));
  return s < 60 ? `${s} s ago` : `${Math.floor(s / 60)} min ago`;
};

function FlatRow({ f, now, onOpen }: { f: Flat; now: number; onOpen: () => void }) {
  const hot = f.status === "inside";
  const tone =
    f.status === "inside"
      ? "tint-orange !rounded-[20px]"
      : f.status === "calling"
        ? "rounded-[20px] border border-orange/60"
        : f.status === "no_answer"
          ? "rounded-[20px] border border-white/45 bg-white/[0.06]"
          : "row";
  const quiet = f.status === "out" || f.status === "not_home" || f.status === "searched_empty" || f.status === "unknown";
  const sub = f.status === "calling" ? "Ringing" : f.per && f.t != null ? `${per(f.per)} · ${ago(now, f.t)}` : "";
  return (
    <button type="button" onClick={onOpen} className={`${tone} flex w-full items-center gap-3 px-4 py-2.5 text-left transition-colors hover:brightness-125`}>
      <span className={`mono w-9 text-[15px] ${hot || f.status === "calling" ? "text-orange" : quiet ? "text-ink2" : "text-ink"}`}>{f.id}</span>
      <span className="flex grow flex-col">
        <span className={`text-[15px] ${quiet ? "text-ink2" : "text-ink"}`}>{flatLine(f)}</span>
        {sub ? <span className="text-[13px] text-ink2">{sub}</span> : null}
      </span>
      {f.status === "calling" ? <span className="dot" /> : null}
    </button>
  );
}

function crewWhere(c: Crew) {
  if (c.inside) return floorName(c.level);
  if (c.leftAt != null) return "Out";
  return c.level > 0 ? `Ladder · floor ${c.level}` : "Outside";
}

function CrewRow({ c, now }: { c: Crew; now: number }) {
  return (
    <div className={`flex items-center gap-3 px-4 py-3 ${c.mayday ? "tint-red !rounded-[20px]" : "row"}`}>
      <span className={`dot ${c.mayday ? "dot-red" : c.inside ? "" : "dot-off"}`} />
      <span className="flex grow flex-col">
        <span className="text-[15px]">{c.unit}</span>
        <span className="text-[13.5px] text-ink2">{c.mayday ? "Mayday · " : ""}{crewWhere(c)}</span>
      </span>
      {c.inside && c.enteredAt != null ? <span className="mono text-[15px]">{clock(now - c.enteredAt)}</span> : null}
    </div>
  );
}

function OrderCard({ o, n, now }: { o: Order; n: number; now: number }) {
  if (o.status !== "pending") {
    return (
      <div className="row flex items-center gap-3 px-4 py-3">
        <span className={o.status === "confirmed" ? "text-ink" : "text-ink2"}>{o.status === "confirmed" ? <Icon.check size={18} /> : <Icon.x size={18} />}</span>
        <span className={`grow text-[15px] ${o.status === "confirmed" ? "" : "text-ink2 line-through"}`}>{o.text}</span>
        <span className="mono text-[13px] text-ink2">{clock(o.decidedAt ?? 0)}</span>
      </div>
    );
  }
  return (
    <div className={`${o.mayday ? "tint-red" : "tint-orange"} rise flex flex-col gap-4 p-5`}>
      <div className="flex items-start gap-3">
        <Badge n={n} tone={o.mayday ? "red" : "orange"} />
        <div className="flex grow flex-col gap-1">
          <span className="display text-[19px] font-light leading-snug">{o.text}</span>
          <span className="text-[13.5px] text-ink2">{ago(now, o.proposedAt)}</span>
        </div>
      </div>
      <div className="flex gap-3 pl-9">
        <span className="rule" />
        <div className="flex flex-col">
          <span className="text-[15px]">{o.reason}</span>
          <span className="text-[13.5px] text-ink2">{per(o.reasonSource)}</span>
        </div>
      </div>
      <div className="flex items-center gap-3 pl-9 text-[15px]">
        <Icon.sparkle size={18} />
        <div className="flex flex-col">
          <span>Seraph proposes</span>
          <span className="text-[13.5px] text-ink2">Nothing goes on the radio until Command confirms</span>
        </div>
      </div>
      <div className="flex gap-2.5">
        <button type="button" className="btn btn-primary grow" onClick={() => replay.decide(o.id, "confirmed")}>
          Confirm
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => replay.decide(o.id, "rejected")}>
          Reject
        </button>
      </div>
    </div>
  );
}

function HazardCard({ h }: { h: Hazard }) {
  return (
    <div className="row flex flex-col gap-3 p-5">
      <div className="flex flex-col gap-1">
        <span className="display text-[19px] font-light">{h.what} in the {h.where.toLowerCase()}</span>
        <span className="text-[13.5px] text-ink2">
          {per(h.per)}
          {h.flat ? ` · flat ${h.flat}` : ""} · {h.confirmed ? "confirmed by a crew" : "not confirmed by a crew"}
        </span>
      </div>
      {h.lookup ? (
        <div className="flex gap-3">
          <span className="rule" />
          <div className="flex flex-col gap-2">
            <span className="text-[15px] leading-snug">{h.lookup.line}</span>
            <span className="flex flex-wrap gap-2">
              <span className="chip">{h.lookup.source}</span>
              <span className="chip">Command only</span>
            </span>
          </div>
        </div>
      ) : h.noLookup ? null : (
        <span className="text-[13.5px] text-ink2">Looking it up in official guides…</span>
      )}
    </div>
  );
}

/** Speak on the radio as a crew: the line goes to Seraph Flash like any transmission. */
function RadioBox() {
  const [line, setLine] = useState("");
  return (
    <form
      className="row flex items-center gap-2 py-1.5 pl-4 pr-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        if (!line.trim()) return;
        replay.say(line);
        setLine("");
      }}
    >
      <input
        value={line}
        onChange={(e) => setLine(e.target.value)}
        maxLength={300}
        placeholder="Engine 5, flat 1.1 primary search negative"
        aria-label="Say something on the radio as a crew"
        className="min-w-0 grow bg-transparent text-[15px] outline-none placeholder:text-ink2"
      />
      <button type="submit" className="btn btn-primary !h-10 !px-4">
        Transmit
      </button>
    </form>
  );
}

function ModelPill({ m }: { m: ModelStatus }) {
  const text = m.last ? `${m.last.model} · ${(m.last.ms / 1000).toFixed(1)} s` : m.recorded ? "Recorded answers" : "Models standing by";
  return (
    <div className="glass pointer-events-auto hidden items-center gap-3 !rounded-full px-5 py-3.5 lg:flex">
      <span className={`dot ${m.pending ? "" : m.last ? "" : "dot-off"}`} />
      <span className="display text-[15px]">{text}</span>
      {m.recorded ? <span className="mono text-[13px] text-ink2">{m.recorded} recorded</span> : null}
    </div>
  );
}

function Command({ s, onMayday }: { s: Incident; onMayday: () => void }) {
  const pending = s.orders.filter((o) => o.status === "pending" && !(s.mayday?.open && o.mayday));
  const decided = s.orders.filter((o) => o.status !== "pending").slice(-3).reverse();
  const radio = s.radio.slice(-4).reverse();
  return (
    <aside className="glass scroll pointer-events-auto flex w-full flex-col gap-6 p-6 lg:max-h-full lg:w-[420px] lg:overflow-y-auto">
      <h2 className="display flex items-center justify-between text-[26px] font-light">
        Command
        <Icon.up className="text-ink2" />
      </h2>
      {s.mayday?.open ? (
        <button type="button" onClick={onMayday} className="tint-red flex items-center gap-3 p-5 text-left">
          <span className="dot dot-red" />
          <span className="flex grow flex-col">
            <span className="display text-[19px] font-light">Mayday · {s.mayday.unit}</span>
            <span className="text-[13.5px] text-ink2">Open for {clock(s.t - s.mayday.t)}</span>
          </span>
          <Icon.arrowRight />
        </button>
      ) : null}
      <Group icon={<Icon.sparkle size={19} />} title="Orders" count={pending.length ? `${pending.length} waiting` : "none waiting"}>
        {pending.map((o, i) => (
          <OrderCard key={o.id} o={o} n={i + 1} now={s.t} />
        ))}
        {decided.map((o) => (
          <OrderCard key={o.id} o={o} n={0} now={s.t} />
        ))}
        {!pending.length && !decided.length ? <p className="px-1 text-[15px] text-ink2">Seraph is listening to the radio and the calls.</p> : null}
      </Group>
      {s.hazards.length ? (
        <Group icon={<Icon.warn size={19} />} title="Hazards" count={String(s.hazards.length)}>
          {s.hazards.map((h) => (
            <HazardCard key={h.id} h={h} />
          ))}
        </Group>
      ) : null}
      {
        <Group icon={<Icon.radio size={19} />} title="Radio">
          <RadioBox />
          {radio.map((r) => (
            <div key={r.id} className={`flex gap-3 px-4 py-3 ${r.mayday ? "tint-red !rounded-[20px]" : "row"}`}>
              <span className={`mono w-8 pt-0.5 text-[12.5px] ${r.dir === "out" ? "text-orange" : "text-ink2"}`}>{r.dir === "out" ? "Out" : "In"}</span>
              <span className="grow text-[15px] leading-snug">{r.text}</span>
              <span className="mono pt-0.5 text-[12.5px] text-ink2">{clock(r.t)}</span>
            </div>
          ))}
        </Group>
      }
    </aside>
  );
}

export default function Board() {
  const { incident: s, models } = useReplay();
  const [flat, setFlat] = useState<string | null>(null);
  const [maydayOpen, setMaydayOpen] = useState(true);
  const [q, setQ] = useState("");
  const mayday = !!s.mayday?.open;

  useEffect(() => {
    if (replay.now() === 0) replay.play();
  }, []);
  useEffect(() => {
    if (mayday) {
      setMaydayOpen(true);
      setFlat(null);
    }
  }, [mayday]);

  const waitingFlats = s.flats.filter((f) => f.status === "unknown" || f.status === "calling" || f.status === "no_answer").length;
  const order = ["inside", "no_answer", "calling", "unknown", "searched_empty", "not_home", "out"];
  const flats = [...s.flats].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status) || b.level - a.level || a.id.localeCompare(b.id));
  const crewsIn = s.crews.filter((c) => c.inside).length;

  return (
    <main className="relative min-h-dvh bg-ground lg:h-dvh lg:min-h-[720px] lg:overflow-hidden">
      <div className="pointer-events-none relative z-30 lg:absolute lg:inset-x-0 lg:top-0">
        <Chrome
          incident={s}
          onBell={() => mayday && setMaydayOpen(true)}
          search={
            <form
              className="glass-thin flex h-[52px] w-[170px] items-center gap-2 rounded-full pl-5 pr-4"
              onSubmit={(e) => {
                e.preventDefault();
                const m = q.match(/\d\.\d/);
                if (m && s.flats.some((f) => f.id === m[0])) setFlat(m[0]);
              }}
            >
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a flat" aria-label="Search a flat" className="display min-w-0 grow bg-transparent text-[15px] outline-none" />
              <Icon.search className="text-ink" />
            </form>
          }
        >
          <Link href="/report" className="glass-thin btn btn-ghost pointer-events-auto">
            End incident
          </Link>
        </Chrome>
      </div>

      <div className="relative mt-3 h-[52dvh] lg:absolute lg:inset-0 lg:mt-0 lg:h-auto">
        <Building3D incident={s} onPickFlat={setFlat} shift={0.015} />
      </div>

      <div className="pointer-events-none relative z-10 flex flex-col gap-4 px-4 pb-28 pt-2 lg:absolute lg:inset-x-0 lg:bottom-0 lg:top-[72px] lg:flex-row lg:items-start lg:justify-between lg:px-5 lg:pb-24 lg:pt-4">
          <aside className="scroll pointer-events-auto flex w-full flex-col gap-4 lg:max-h-full lg:w-[340px] lg:overflow-y-auto">
            <section className="glass flex flex-col gap-2 p-5">
              <div className="flex items-baseline justify-between px-1 pb-2">
                <h2 className="display text-[26px] font-light">Flats</h2>
                <span className="text-[14px] text-ink2">
                  {s.tally.inside} inside · {s.tally.out} out{waitingFlats ? ` · ${waitingFlats} open` : ""}
                </span>
              </div>
              {flats.map((f) => (
                <FlatRow key={f.id} f={f} now={s.t} onOpen={() => setFlat(f.id)} />
              ))}
            </section>
            {s.crews.length ? (
              <section className="glass rise flex flex-col gap-2 p-5">
                <div className="flex items-baseline justify-between px-1 pb-2">
                  <h2 className="display text-[26px] font-light">Crews</h2>
                  <span className="text-[14px] text-ink2">{crewsIn} inside</span>
                </div>
                {s.crews.map((c) => (
                  <CrewRow key={c.unit} c={c} now={s.t} />
                ))}
              </section>
            ) : null}
          </aside>

          {flat ? <CallDrawer flat={flat} incident={s} onClose={() => setFlat(null)} /> : <Command s={s} onMayday={() => setMaydayOpen(true)} />}
      </div>

      <div className="pointer-events-none fixed inset-x-0 bottom-3 z-20 flex items-center justify-center gap-3 px-3 lg:absolute lg:bottom-5 lg:px-5">
        <Transport />
        <ModelPill m={models} />
      </div>

      {mayday && maydayOpen ? <MaydayView incident={s} onClose={() => setMaydayOpen(false)} /> : null}
    </main>
  );
}
