"use client";
// The front door: the building itself, the line, and two ways in.
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { building } from "@/lib/building";
import { reduce } from "@/lib/events";
import { EVENTS, replay } from "@/lib/replay";
import { CALL_NUMBER, prettyNumber } from "@/lib/site";
import { Brand } from "./Chrome";
import { Exercise, Icon } from "./ui";

const Building3D = dynamic(() => import("./Building3D"), { ssr: false });

export default function Front() {
  const router = useRouter();
  const scene = useMemo(() => reduce(EVENTS, 58), []);
  const flats = building.flats.length;

  return (
    <main className="relative h-dvh min-h-[680px] overflow-hidden bg-ground">
      <div className="absolute inset-0">
        <Building3D incident={scene} quiet shift={-0.2} distance={84} />
      </div>
      <div className="pointer-events-none absolute inset-0 flex flex-col">
        <header className="pointer-events-auto flex flex-wrap items-center gap-2.5 px-5 pt-5">
          <div className="glass-thin flex h-[52px] items-center rounded-full px-6">
            <Brand />
          </div>
          <div className="grow" />
          <Link href="/how" className="glass-thin btn btn-ghost">
            How it works
          </Link>
          <Link href="/bench" className="glass-thin btn btn-ghost">
            Fireground Bench
          </Link>
          <div className="glass-thin flex h-[52px] items-center rounded-full px-4">
            <Exercise />
          </div>
        </header>

        <div className="flex grow flex-col justify-end gap-10 px-8 pb-10 md:px-14 md:pb-14">
          <h1 className="display max-w-[11ch] text-[clamp(60px,9vw,136px)] font-light leading-[0.92] tracking-[-0.055em]">Who&apos;s inside, and where.</h1>
          <div className="pointer-events-auto flex flex-wrap items-center gap-3">
            <button
              type="button"
              className="btn btn-primary btn-lg"
              onClick={() => {
                replay.restart();
                router.push("/board");
              }}
            >
              <Icon.play size={20} />
              Replay the fire
            </button>
            {CALL_NUMBER ? (
              <a href={`tel:${CALL_NUMBER}`} className="glass flex h-16 items-center gap-3 !rounded-full pl-6 pr-7 hover:brightness-125" aria-label={`Call Mayday on ${prettyNumber(CALL_NUMBER)}`}>
                <Icon.phone size={20} />
                <span className="display text-[20px] font-medium">Call</span>
                <span className="mono text-[19px]">{prettyNumber(CALL_NUMBER)}</span>
              </a>
            ) : null}
          </div>
        </div>

        <div className="hud pointer-events-auto absolute bottom-10 right-8 hidden w-[230px] px-4 py-3 lg:block">
          <div className="mono flex justify-between text-[11px] text-ink2">
            <span>Building package</span>
            <span>IFC</span>
          </div>
          <div className="hud-line mt-2 flex items-baseline justify-between pt-1.5">
            <span className="mono text-[11px] text-ink2">Floors</span>
            <span className="num text-[34px] leading-none">{building.stats.levels}</span>
          </div>
          <div className="hud-line mt-1.5 flex items-baseline justify-between pt-1.5">
            <span className="mono text-[11px] text-ink2">Flats</span>
            <span className="num text-[34px] leading-none">{flats}</span>
          </div>
          <div className="hud-line mt-1.5 flex items-baseline justify-between pt-1.5">
            <span className="mono text-[11px] text-ink2">Doors</span>
            <span className="num text-[34px] leading-none">{building.stats.doors}</span>
          </div>
          <div className="hud-line mono mt-1.5 pt-2 text-[11px] leading-snug text-ink2">{building.credit}</div>
        </div>
      </div>
    </main>
  );
}
