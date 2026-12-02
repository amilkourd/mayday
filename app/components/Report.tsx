"use client";
// The after-action report, drafted from the log. Every sentence carries the log lines it comes from.
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { cap, clock, flatLine, per, sourceWord, type Ev, type Incident } from "@/lib/events";
import { DURATION, EVENTS, useFinal } from "@/lib/replay";
import Chrome from "./Chrome";
import { tagMoments } from "./Timeline";
import { Dashes, Exercise, Icon } from "./ui";

const PRINT = `
.rp .print-only { display: none; }
@media print {
  @page { margin: 16mm; }
  html, body { background: #fff !important; color: #000 !important; }
  .rp, .rp * {
    color: #000 !important;
    background: transparent !important;
    box-shadow: none !important;
    -webkit-backdrop-filter: none !important;
    backdrop-filter: none !important;
    animation: none !important;
  }
  .rp { min-height: 0 !important; padding: 0 !important; }
  .rp .no-print { display: none !important; }
  .rp .print-only { display: inline-flex !important; }
  .rp .sheet { padding: 0 !important; }
  .rp .card, .rp .tint-red, .rp .row { border-color: transparent !important; border-radius: 0 !important; padding: 0 !important; }
  .rp .tile { border: 1px solid #b5b5b5 !important; border-radius: 8px !important; padding: 12px !important; }
  .rp .entry, .rp .sign { border-color: #cfcfcf !important; }
  .rp .dot { background: #000 !important; }
  .rp .chip { border: 1px solid #b5b5b5; padding: 2px 5px !important; font-size: 9pt !important; }
  .rp .exercise { border-color: #000 !important; }
  .rp .sigline { background: #000 !important; }
  .rp a { text-decoration: none !important; }
  .rp .entry, .rp .tile { break-inside: avoid; }
}
`;

const word = (e: Ev) => sourceWord(e).split(" ")[0].toLowerCase();

/** A link to one log line: "call 00:32". */
function Ref({ e }: { e: Ev }) {
  return (
    <Link href={`/timeline?e=${e.id}`} className="chip mx-0.5 align-middle transition-colors hover:bg-white/20" title={e.text || undefined}>
      {word(e)} {clock(e.t)}
    </Link>
  );
}

/** One sentence and the log lines it comes from. */
function S({ children, refs }: { children: ReactNode; refs: (Ev | null | undefined)[] }) {
  const seen = new Set<string>();
  const list = refs.filter((e): e is Ev => !!e && !seen.has(e.id) && !!seen.add(e.id));
  return (
    <span>
      {children}{" "}
      {list.map((e) => (
        <Ref key={e.id} e={e} />
      ))}{" "}
    </span>
  );
}

function Section({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1">
      <h2 className="display text-[26px] font-light">
        {title}
        {count != null ? <span className="text-ink2"> ({count})</span> : null}
      </h2>
      <div className="flex flex-col">{children}</div>
    </section>
  );
}

function Entry({ k, head, children }: { k: ReactNode; head?: ReactNode; children?: ReactNode }) {
  return (
    <div className="entry grid grid-cols-1 gap-x-6 gap-y-1 border-b border-white/[0.09] py-4 last:border-0 sm:grid-cols-[132px_minmax(0,1fr)]">
      <div className="display text-[17px] leading-[30px]">{k}</div>
      <div className="flex min-w-0 flex-col">
        {head ? <span className="display text-[17px] leading-[30px]">{head}</span> : null}
        {children ? <p className="text-[15px] leading-[30px]">{children}</p> : null}
      </div>
    </div>
  );
}

function Tile({ label, value, red }: { label: string; value: string; red?: boolean }) {
  return (
    <div className={`tile flex flex-col justify-between gap-7 p-5 ${red ? "tint-red !rounded-[20px]" : "row"}`}>
      <span className="text-[14px] leading-snug text-ink2">{label}</span>
      <span className={`num text-[clamp(40px,6vw,62px)] leading-none ${red ? "text-red" : ""}`}>{value}</span>
    </div>
  );
}

interface Known {
  status: string;
  people: number;
  cannotWalk: number;
  smoke: string | null;
}

function stepText(cur: Known, prev: Known | null, source: string): string | null {
  const p = per(source);
  switch (cur.status) {
    case "inside": {
      const again = prev?.status === "inside";
      const bits: string[] = [];
      if (!again || prev?.people !== cur.people) bits.push(`${cur.people} inside`);
      if (cur.cannotWalk && (!again || prev?.cannotWalk !== cur.cannotWalk)) bits.push(`${cur.cannotWalk} can't walk`);
      if (cur.smoke && prev?.smoke !== cur.smoke) bits.push(cur.smoke === "door" ? "smoke at the front door" : `smoke: ${cur.smoke}`);
      return bits.length ? `${cap(bits.join(", "))}, ${p}.` : null;
    }
    case "out":
      return `${cur.people} out, ${p}.`;
    case "not_home":
      return `Not home, ${p}.`;
    case "no_answer":
      return "No answer on the phone.";
    case "searched_empty":
      return `Searched, empty, ${p}.`;
    default:
      return null;
  }
}

function draft(final: Incident) {
  const dispatch = EVENTS.find((e) => e.kind === "dispatch") ?? null;
  const proposedOf = (id: string) => EVENTS.find((e) => e.kind === "order.proposed" && e.data.order === id) ?? null;
  const decidedOf = (id: string) => EVENTS.find((e) => (e.kind === "order.confirmed" || e.kind === "order.rejected") && e.data.order === id) ?? null;
  const radioOf = (id: string) => EVENTS.find((e) => e.kind === "radio.out" && e.data.order === id) ?? null;
  // the last thing a resident or a crew said about a flat, after `from` and up to `to`
  const said = (flat: string, from: number, to: number) => {
    let hit: Ev | null = null;
    for (const e of EVENTS) {
      if (e.t > to) break;
      if (e.t <= from || e.flat !== flat) continue;
      if ((e.kind === "call.turn" && e.data.speaker === "resident") || e.kind === "radio.in") hit = e;
    }
    return hit;
  };

  const flats = [...final.flats]
    .sort((a, b) => a.id.localeCompare(b.id))
    .map((f) => {
      const steps: { text: string; refs: Ev[] }[] = [];
      let prev: Known | null = null;
      let prevT = -1;
      for (const e of EVENTS) {
        if (e.kind !== "flat.updated" || e.flat !== f.id || e.data.status === "calling") continue;
        const cur: Known = {
          status: e.data.status,
          people: e.data.people ?? prev?.people ?? 0,
          cannotWalk: e.data.cannot_walk ?? prev?.cannotWalk ?? 0,
          smoke: e.data.smoke ?? prev?.smoke ?? null,
        };
        const text = stepText(cur, prev, e.unit ?? e.source);
        if (text) steps.push({ text, refs: [said(f.id, prevT, e.t) ?? e] });
        prev = cur;
        prevT = e.t;
      }
      return { f, steps };
    });

  const orders = final.orders.map((o) => ({ o, proposed: proposedOf(o.id), decided: decidedOf(o.id), radio: radioOf(o.id) }));

  const opens = EVENTS.filter((e) => e.kind === "mayday" && e.data.state === "open");
  const open = opens[0] ?? null;
  const closed = open ? (EVENTS.find((e) => e.kind === "mayday" && e.data.state === "closed" && e.t >= open.t) ?? null) : null;
  const call = open ? ([...EVENTS].reverse().find((e) => e.kind === "radio.in" && e.data.mayday && e.t <= open.t) ?? null) : null;
  const moments = tagMoments();
  const cameOut = open ? (moments.find((m) => m.unit === open.unit && m.kind === "out" && m.ev.t >= open.t) ?? null) : null;
  const routes = EVENTS.filter((e) => e.kind === "route");

  const units: string[] = [];
  for (const e of EVENTS) if (e.kind === "tag.position" && e.unit && !units.includes(e.unit)) units.push(e.unit);
  const crews = units.map((unit) => {
    const samples = EVENTS.filter((e) => e.kind === "tag.position" && e.unit === unit);
    const ms = moments.filter((m) => m.unit === unit);
    const enter = ms.find((m) => m.kind === "in")?.ev ?? null;
    const outs = ms.filter((m) => m.kind === "out");
    const lastIn = [...samples].reverse().find((e) => e.data.inside) ?? null;
    const lastOut = outs.length ? outs[outs.length - 1].ev : null;
    const end = lastOut && lastIn && lastOut.t >= lastIn.t ? lastOut : lastIn;
    const floors: number[] = [];
    for (const e of samples) if (e.data.inside && !floors.includes(e.data.level)) floors.push(e.data.level);
    const floorRefs = ms.filter((m) => m.kind !== "out").map((m) => m.ev);
    const high = samples.reduce<Ev | null>((m, e) => (!e.data.inside && e.data.level > 0 && (!m || e.data.level > m.data.level) ? e : m), null);
    return { unit, first: samples[0] ?? null, enter, end, floors, floorRefs, high };
  });

  const hazards = final.hazards.map((h) => ({
    h,
    reported: EVENTS.find((e) => e.kind === "hazard" && e.data.hazard === h.id && !e.data.lookup) ?? null,
    lookup: EVENTS.find((e) => e.kind === "hazard" && e.data.hazard === h.id && e.data.lookup) ?? null,
    heard: h.flat ? said(h.flat, -1, h.t) : null,
    order: orders.find((x) => x.o.hazard === h.id) ?? null,
  }));

  return {
    dispatch,
    flats,
    orders,
    maydays: opens.length,
    open,
    closed,
    call,
    cameOut,
    routes,
    crews,
    hazards,
    out: final.tally.out,
    known: final.flats.reduce((n, f) => n + f.people, 0),
    confirmed: final.orders.filter((o) => o.status === "confirmed").length,
  };
}

const floorList = (levels: number[]) => levels.map((l) => (l < 0 ? "basement" : String(l))).join(", ");

export default function Report() {
  const final = useFinal();
  const d = useMemo(() => draft(final), [final]);
  const [signed, setSigned] = useState(false);
  const L = d.open?.data.lunar;

  const exportPdf = () => {
    flushSync(() => setSigned(true));
    window.print();
  };

  return (
    <main className="rp relative min-h-dvh overflow-x-clip bg-ground pb-16">
      <style dangerouslySetInnerHTML={{ __html: PRINT }} />
      <div className="no-print">
        <Chrome incident={final} />
      </div>

      <div className="no-print mx-auto flex w-full max-w-[1040px] flex-wrap items-center gap-2.5 px-5 pt-8">
        <span className="chip !whitespace-normal !px-3.5 !py-2.5 !leading-snug">
          <Icon.sparkle size={15} className="flex-none text-orange" />
          {signed ? "Signed" : "Draft"} · written by Seraph 120B from the log
        </span>
        <div className="grow" />
        <Link href="/timeline" className="btn btn-ghost btn-sm">
          Open timeline
        </Link>
        <button type="button" className="btn btn-primary btn-sm" onClick={exportPdf}>
          <Icon.doc size={18} />
          Sign and export PDF
        </button>
      </div>

      <div className="sheet mx-auto w-full max-w-[1040px] px-5 pt-4">
        <article className="card flex flex-col gap-10 p-6 sm:p-10">
          <header className="flex flex-col gap-5">
            <div className="flex items-center justify-between gap-4">
              <Dashes on={2} />
              <span className="print-only">
                <Exercise />
              </span>
            </div>
            <div className="flex flex-col gap-2">
              <span className="display text-[17px] font-light text-ink2">After-action report</span>
              <h1 className="display text-[clamp(34px,5.4vw,54px)] font-light leading-[1.04]">{d.dispatch?.text ?? final.title}</h1>
              <p className="text-[15px] leading-[30px] text-ink2">
                2 Dec 2026 · [Exercise address] · Command: [Name] {d.dispatch ? <Ref e={d.dispatch} /> : null}
              </p>
            </div>
          </header>

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tile label="Exercise length" value={clock(DURATION)} />
            <Tile label="Residents accounted for" value={`${d.out}/${d.known}`} />
            <Tile label="Maydays" value={String(d.maydays)} red={d.maydays > 0} />
            <Tile label="Orders confirmed" value={String(d.confirmed)} />
          </div>

          <Section title="Who was inside">
            {d.flats.map(({ f, steps }) => (
              <Entry key={f.id} k={`Flat ${f.id}`} head={flatLine(f)}>
                {steps.length
                  ? steps.map((s, i) => (
                      <S key={i} refs={s.refs}>
                        {s.text}
                      </S>
                    ))
                  : null}
              </Entry>
            ))}
          </Section>

          {d.open && L ? (
            <section className="tint-red flex flex-col gap-3 p-5 sm:p-7">
              <h2 className="display flex items-center gap-3.5 text-[26px] font-light">
                <span className="dot dot-red" />
                Mayday
              </h2>
              <div className="flex flex-col text-[15px] leading-[30px]">
                {d.call ? (
                  <p>
                    <S refs={[d.call]}>
                      {d.call.unit} called Mayday on the radio at {clock(d.call.t)}: “{d.call.text}”
                    </S>
                  </p>
                ) : null}
                <p>
                  <S refs={[d.open]}>
                    Location: floor {L.location.level}, {L.location.side}, {L.location.depth_m} m in, flat {L.location.flat}, {per(L.location.source)}.
                  </S>
                  <S refs={[d.open, d.call]}>
                    {L.unit}, {L.name}. Air {L.air.state}, {per(L.air.source)}. {L.resources}.
                  </S>
                </p>
                {d.orders
                  .filter((x) => x.o.mayday)
                  .map(({ o, proposed, decided, radio }) => {
                    const route = o.route ? (d.routes.find((r) => r.data.route === o.route) ?? null) : null;
                    return (
                      <p key={o.id}>
                        {route ? (
                          <S refs={[route]}>
                            Way out for {route.unit}, {route.data.length_m} m: {route.data.words}, {per(route.source)}.
                          </S>
                        ) : null}
                        <S refs={[proposed]}>
                          Seraph proposed “{o.text}” at {clock(o.proposedAt)}.
                        </S>
                        {o.status === "pending" ? (
                          <S refs={[proposed]}>Command did not decide.</S>
                        ) : (
                          <S refs={[decided]}>
                            {o.status === "confirmed" ? "Confirmed" : "Rejected"} by {decided?.confirmed_by ?? "Command"} at {clock(o.decidedAt ?? 0)}.
                          </S>
                        )}
                        {radio ? <S refs={[radio]}>On the radio at {clock(radio.t)}.</S> : null}
                      </p>
                    );
                  })}
                {d.closed ? (
                  <p>
                    <S refs={[d.cameOut?.ev, d.closed]}>
                      {d.open.unit} out at {clock(d.closed.t)}, {per(d.closed.source)}.
                    </S>
                    <S refs={[d.open, d.closed]}>Mayday open for {clock(d.closed.t - d.open.t)}.</S>
                  </p>
                ) : (
                  <p>
                    <S refs={[d.open]}>Mayday still open at the end of the log.</S>
                  </p>
                )}
              </div>
            </section>
          ) : null}

          <Section title="Crews" count={d.crews.length}>
            {d.crews.map((c) => (
              <Entry key={c.unit} k={c.unit}>
                {c.enter && c.end ? (
                  <>
                    <S refs={[c.enter, c.end]}>
                      Inside for {clock(c.end.t - c.enter.t)}, from {clock(c.enter.t)} to {clock(c.end.t)}, per tag.
                    </S>
                    <S refs={c.floorRefs}>
                      {c.floors.length === 1 ? "Floor" : "Floors"} {floorList(c.floors)}, per tag.
                    </S>
                  </>
                ) : (
                  <>
                    <S refs={[c.first]}>Not inside, per tag.</S>
                    {c.high ? (
                      <S refs={[c.high]}>
                        Ladder at floor {c.high.data.level} from {clock(c.high.t)}, per tag.
                      </S>
                    ) : null}
                  </>
                )}
              </Entry>
            ))}
          </Section>

          <Section title="Orders" count={d.orders.length}>
            {d.orders.map(({ o, proposed, decided, radio }) => (
              <Entry key={o.id} k={<span className="mono text-[15px]">{clock(o.proposedAt)}</span>} head={o.text}>
                <S refs={[proposed]}>
                  Proposed by Seraph at {clock(o.proposedAt)}
                  {o.reason ? `: ${o.reason}${o.reasonSource ? `, ${per(o.reasonSource)}` : ""}` : ""}.
                </S>
                {o.status === "pending" ? (
                  <S refs={[proposed]}>Not decided.</S>
                ) : (
                  <S refs={[decided]}>
                    {o.status === "confirmed" ? "Confirmed" : "Rejected"} by {decided?.confirmed_by ?? "Command"} at {clock(o.decidedAt ?? 0)}.
                  </S>
                )}
                {radio ? <S refs={[radio]}>On the radio at {clock(radio.t)}.</S> : null}
              </Entry>
            ))}
          </Section>

          <Section title="Hazards" count={d.hazards.length}>
            {d.hazards.map(({ h, reported, lookup, heard, order }) => (
              <Entry key={h.id} k={h.where} head={h.what}>
                <S refs={[heard, reported]}>
                  {h.what} in the {h.where.toLowerCase()}, reported {h.per === "call" && h.flat ? `by the resident of flat ${h.flat} on the call` : per(h.per)}.
                </S>
                <S refs={[reported]}>{h.confirmed ? "Confirmed by a crew." : "Not confirmed by a crew."}</S>
                {h.lookup ? (
                  <span>
                    {h.lookup.line} <span className="chip mx-0.5 align-middle">{h.lookup.source}</span>
                    {lookup ? <Ref e={lookup} /> : null}{" "}
                  </span>
                ) : null}
                {order && order.o.status === "confirmed" ? (
                  <S refs={[order.decided, order.radio]}>
                    Read to all units{order.radio ? ` at ${clock(order.radio.t)}` : ""}, confirmed by {order.decided?.confirmed_by ?? "Command"}.
                  </S>
                ) : null}
              </Entry>
            ))}
          </Section>

          <footer className="sign flex flex-wrap items-end justify-between gap-6 border-t border-white/[0.09] pt-8">
            <div className="flex flex-col gap-2">
              <span className="display text-[19px] font-light">Signed by Command</span>
              <span className="sigline mt-9 block h-px w-[300px] max-w-full bg-white/45" />
              <span className="text-[14px] text-ink2">[Name] · 2 Dec 2026</span>
            </div>
            <button type="button" aria-pressed={signed} className={`btn btn-ghost btn-sm ${signed ? "" : "no-print"}`} onClick={() => setSigned((v) => !v)}>
              {signed ? (
                <>
                  <Icon.check size={18} />
                  Signed
                </>
              ) : (
                "Sign"
              )}
            </button>
          </footer>
        </article>
      </div>
    </main>
  );
}
