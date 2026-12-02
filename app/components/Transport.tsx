"use client";
// The replay bar: a stepped track of what happened when, lit up to the playhead. The Mayday stretch is red.
import { useMemo } from "react";
import { clock } from "@/lib/events";
import { DURATION, EVENTS, replay, useReplay } from "@/lib/replay";
import { Icon } from "./ui";

const CELL = 2; // seconds per cell
const SPEEDS = [1, 2, 4];

export default function Transport() {
  const { t, playing, speed } = useReplay();
  const cells = useMemo(() => {
    const n = Math.ceil(DURATION / CELL);
    const count = new Array(n).fill(0);
    let m0 = Infinity;
    let m1 = -Infinity;
    for (const e of EVENTS) {
      if (e.kind === "mayday") {
        if (e.data.state === "open") m0 = e.t;
        else m1 = e.t;
      }
      if (e.kind === "tag.position") continue;
      count[Math.min(n - 1, Math.floor(e.t / CELL))]++;
    }
    const max = Math.max(...count, 1);
    return count.map((c, i) => ({
      h: 0.28 + 0.72 * Math.sqrt(c / max),
      red: (i + 1) * CELL > m0 && i * CELL < m1,
    }));
  }, []);
  const head = t / DURATION;

  return (
    <div className="glass pointer-events-auto flex items-center gap-4 !rounded-full py-2.5 pl-2.5 pr-6">
      <button type="button" className="icon-btn solid" aria-label={playing ? "Pause the replay" : "Play the replay"} onClick={() => replay.toggle()}>
        {playing ? <Icon.pause /> : <Icon.play />}
      </button>
      <span className="mono w-[52px] text-[17px]">{clock(t)}</span>
      <div
        className="relative h-9 w-[min(38vw,560px)] cursor-pointer"
        role="slider"
        tabIndex={0}
        aria-label="Replay position"
        aria-valuemin={0}
        aria-valuemax={DURATION}
        aria-valuenow={Math.round(t)}
        aria-valuetext={clock(t)}
        onPointerDown={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const go = (x: number) => replay.seek(((x - r.left) / r.width) * DURATION);
          go(e.clientX);
          const move = (m: PointerEvent) => go(m.clientX);
          const up = () => {
            window.removeEventListener("pointermove", move);
            window.removeEventListener("pointerup", up);
          };
          window.addEventListener("pointermove", move);
          window.addEventListener("pointerup", up);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") replay.seek(t + 5);
          if (e.key === "ArrowLeft") replay.seek(t - 5);
        }}
      >
        <div className="absolute inset-0 flex items-center gap-[2px]">
          {cells.map((c, i) => {
            const done = (i + 1) / cells.length <= head + 0.0001;
            const near = Math.max(0, 1 - (head - (i + 0.5) / cells.length) * 5);
            const bg = c.red
              ? done
                ? `rgba(255,45,45,${0.5 + 0.5 * near})`
                : "rgba(255,45,45,0.3)"
              : done
                ? `rgba(244,244,242,${0.28 + 0.72 * near})`
                : "rgba(255,255,255,0.1)";
            return <span key={i} className="grow rounded-[3px]" style={{ height: `${Math.round(c.h * 100)}%`, background: bg }} />;
          })}
        </div>
        <span className="absolute -bottom-1 -top-1 w-px bg-white" style={{ left: `${head * 100}%` }} />
      </div>
      <span className="mono hidden text-[15px] text-ink2 sm:inline">{clock(DURATION)}</span>
      <button
        type="button"
        className="display rounded-full bg-white/10 px-3 py-1.5 text-[14px] hover:bg-white/20"
        aria-label={`Speed ${speed} times`}
        onClick={() => replay.setSpeed(SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length])}
      >
        {speed}×
      </button>
      <button type="button" className="hidden text-ink2 hover:text-ink sm:block" aria-label="Start the replay again" onClick={() => replay.restart()}>
        <Icon.restart />
      </button>
    </div>
  );
}
