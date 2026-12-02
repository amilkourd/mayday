"use client";
// One flat: the call as it happens, the facts it gave, the flat on its floor.
import { flatLine, per, clock, type Incident } from "@/lib/events";
import FloorPlan from "./FloorPlan";
import { Icon } from "./ui";

export default function CallDrawer({ flat, incident: s, onClose }: { flat: string; incident: Incident; onClose: () => void }) {
  const f = s.flats.find((x) => x.id === flat)!;
  const turns = s.calls[flat] ?? [];
  const started = turns[0]?.t;
  const live = turns.length > 0 && s.t - turns[turns.length - 1].t < 8;
  const facts: string[] = [];
  if (f.status === "inside") {
    facts.push(`Flat ${f.id}`, `${f.people} ${f.people === 1 ? "person" : "people"}`);
    if (f.cannotWalk) facts.push(`${f.cannotWalk} can't walk`);
    if (f.smoke === "door") facts.push("Smoke at the front door");
  } else if (f.status === "out") facts.push(`${f.people} out`);
  else if (f.status === "not_home") facts.push("Not home");
  else if (f.status === "searched_empty") facts.push("Searched, empty");

  return (
    <aside className="glass rise scroll pointer-events-auto order-first flex w-full flex-col gap-5 p-6 lg:order-none lg:max-h-full lg:w-[420px] lg:overflow-y-auto">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <h2 className="display text-[34px] font-light leading-none">Flat {f.id}</h2>
          <span className="flex items-center gap-2.5 text-[14px] text-ink2">
            {live ? <span className="dot" /> : null}
            {started != null ? `Call · ${clock(s.t - started)}${live ? " · live" : ""}` : flatLine(f)}
            {f.per && f.status !== "calling" && started == null ? ` · ${per(f.per)}` : ""}
          </span>
        </div>
        <button type="button" className="glass-thin icon-btn" aria-label="Close" onClick={onClose}>
          <Icon.x />
        </button>
      </div>

      {turns.length ? (
        <div className="flex flex-col gap-3">
          {turns.map((t) => (
            <div key={t.id} className={`rise flex max-w-[88%] flex-col gap-1.5 ${t.speaker === "seraph" ? "self-start" : "items-end self-end"}`}>
              <span className={`text-[12.5px] ${t.speaker === "seraph" ? "text-orange" : "text-ink2"}`}>{t.speaker === "seraph" ? "Seraph Flash" : "Resident"}</span>
              <span className={`rounded-[20px] px-4 py-3 text-[15px] leading-snug ${t.speaker === "seraph" ? "bg-white/[0.07]" : "bg-white/[0.16]"}`}>{t.text}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-[15px] text-ink2">{f.status === "calling" ? "Ringing…" : f.status === "no_answer" ? "No answer on the phone." : "No call for this flat."}</p>
      )}

      {facts.length ? (
        <div className="flex flex-wrap gap-2">
          {facts.map((x) => (
            <span key={x} className="rise flex items-center gap-2 rounded-full border border-orange/30 bg-orange/15 py-2 pl-3 pr-4 text-[14px]">
              <Icon.check size={15} className="text-orange" />
              {x}
            </span>
          ))}
          {f.per ? <span className="chip self-center">{per(f.per)}</span> : null}
        </div>
      ) : null}

      <div className="row p-3">
        <FloorPlan level={f.level} incident={s} focusFlat={f.id} className="w-full" />
      </div>

      <button type="button" className="btn btn-ghost w-full">
        <Icon.ear size={18} />
        Listen live
      </button>
    </aside>
  );
}
