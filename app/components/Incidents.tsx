"use client";
// Headquarters: every incident on file. Today there is one, the recorded exercise.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { clock } from "@/lib/events";
import { DURATION, EVENTS, replay, useFinal } from "@/lib/replay";
import SiteBar from "./SiteBar";
import { Badge, Dashes, Icon } from "./ui";

const COLS = ["Date", "Place", "Length", "Residents", "Mayday", "Report", "Training"];

export default function Incidents() {
  const final = useFinal();
  const router = useRouter();
  const [q, setQ] = useState("");

  const rows = useMemo(() => {
    const known = final.flats.reduce((n, f) => n + f.people, 0);
    return [
      {
        id: "exercise",
        date: "2 Dec 2026",
        place: final.address,
        title: final.title,
        length: clock(DURATION),
        residents: `${final.tally.out}/${known}`,
        maydays: EVENTS.filter((e) => e.kind === "mayday" && e.data.state === "open").length,
        report: "Draft",
        training: "Not yet reviewed",
      },
    ];
  }, [final]);

  const needle = q.trim().toLowerCase();
  const shown = rows.filter((r) => !needle || [r.date, r.place, r.title, r.report, r.training, "exercise", "mayday"].join(" ").toLowerCase().includes(needle));

  return (
    <main className="relative min-h-dvh overflow-x-clip bg-ground pb-16">
      <SiteBar>
        <form className="glass-thin flex h-[52px] w-[240px] max-w-full items-center gap-2 rounded-full pl-5 pr-4" role="search" onSubmit={(e) => e.preventDefault()}>
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search incidents"
            aria-label="Search incidents"
            className="display min-w-0 grow bg-transparent text-[15px] outline-none"
          />
          <Icon.search className="flex-none text-ink" />
        </form>
      </SiteBar>

      <div className="mx-auto flex w-full max-w-[1240px] flex-col gap-6 px-5 pt-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-4">
            <Dashes on={0} />
            <h1 className="display text-[40px] font-light leading-none">Incidents</h1>
          </div>
          <span className="text-[15px] text-ink2">
            {shown.length} of {rows.length}
          </span>
        </div>

        <section className="card overflow-hidden" aria-label="Incidents">
          <div className="scroll overflow-x-auto">
            <table className="w-full min-w-[1040px] border-collapse text-left">
              <thead>
                <tr className="border-b border-white/[0.09]">
                  {COLS.map((c) => (
                    <th key={c} scope="col" className="px-6 py-5 text-[13.5px] font-normal text-ink2">
                      {c}
                    </th>
                  ))}
                  <th scope="col" className="px-6 py-5">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.id} className="border-b border-white/[0.09] last:border-0">
                    <td className="mono whitespace-nowrap px-6 py-6 text-[15px]">{r.date}</td>
                    <td className="px-6 py-6">
                      <span className="flex flex-col gap-1">
                        <span className="display text-[19px] font-light leading-tight">{r.place}</span>
                        <span className="text-[13.5px] text-ink2">{r.title}</span>
                      </span>
                    </td>
                    <td className="num px-6 py-6 text-[30px] leading-none">{r.length}</td>
                    <td className="num px-6 py-6 text-[30px] leading-none">{r.residents}</td>
                    <td className="px-6 py-6">{r.maydays > 0 ? <Badge n={r.maydays} tone="red" /> : <span className="text-[15px] text-ink2">0</span>}</td>
                    <td className="px-6 py-6">
                      <span className="chip">{r.report}</span>
                    </td>
                    <td className="whitespace-nowrap px-6 py-6 text-[15px] text-ink2">{r.training}</td>
                    <td className="px-6 py-6">
                      <span className="flex justify-end gap-2.5">
                        <Link href="/report" className="btn btn-ghost btn-sm">
                          Report
                        </Link>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => {
                            replay.restart();
                            router.push("/board");
                          }}
                        >
                          <Icon.play size={16} />
                          Replay
                        </button>
                      </span>
                    </td>
                  </tr>
                ))}
                {!shown.length ? (
                  <tr>
                    <td colSpan={COLS.length + 1} className="px-6 py-8 text-[15px] text-ink2">
                      No incident matches “{q.trim()}”.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </section>

        <p className="px-1 text-[15px] text-ink2">Signed reports appear here.</p>
      </div>
    </main>
  );
}
