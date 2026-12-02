"use client";
// Fireground Bench: every number comes from data/bench.json (the shape bench/run.py writes). A null shows as a dash.
import { useState, type ReactNode } from "react";
import SiteBar from "./SiteBar";
import { Dashes, Icon } from "./ui";

// ---------- the file ----------
type N = number | null | undefined;
type Run = {
  model: string;
  set: string;
  metrics?: Record<string, unknown> | null;
  run?: { throughput_calls_per_s?: N } | null;
  model_info?: { gpu?: string | null; meta?: { gpu_count?: N } | null } | null;
};
type Hardware = {
  model?: string;
  gpu?: string | null;
  gpu_request?: string | null;
  single_stream?: { decode_tok_s?: N } | null;
  levels?: { concurrency?: N; latency_p95_s?: N; aggregate_output_tok_s?: N }[] | null;
};
type ScalePoint = { model?: string; family?: string; train_examples?: N; facts_f1?: N };
export type BenchFile = {
  bench?: string;
  status?: string | null;
  updated?: string | null;
  runs?: Record<string, Run> | null;
  sets?: Record<string, { label?: string; description?: string; n_available?: N }> | null;
  hardware?: Hardware[] | null;
  scaling?: { set?: string; points?: ScalePoint[] | null } | null;
};

// ---------- what the bench compares ----------
type Kind = "baseline" | "untrained" | "seraph";
type Model = { ids: string[]; name: string; stage?: string; kind: Kind; active?: number; total?: number };
const MODELS: Model[] = [
  { ids: ["gpt-5.4-mini"], name: "gpt-5.4-mini", stage: "Baseline", kind: "baseline" },
  { ids: ["gpt-oss-120b"], name: "gpt-oss-120b", kind: "baseline", active: 5.1, total: 117 },
  { ids: ["nemotron-3.5-lightning", "lightning-base"], name: "Nemotron 3.5 Lightning", stage: "Untrained", kind: "untrained", active: 3, total: 30 },
  { ids: ["seraph-flash-sft", "seraph-flash-examples"], name: "Seraph Flash", stage: "After examples", kind: "seraph", active: 3, total: 30 },
  { ids: ["seraph-flash", "seraph-flash-grpo"], name: "Seraph Flash", stage: "After practice", kind: "seraph", active: 3, total: 30 },
  { ids: ["nemotron-3.5-super-vl", "teacher"], name: "Nemotron 3.5 Super VL", stage: "Untrained", kind: "untrained", active: 12, total: 120 },
  { ids: ["seraph-120b"], name: "Seraph 120B", kind: "seraph", active: 12, total: 120 },
];
const LIGHTNING = 2;
const FLASH = 4;
const SUPER = 5;
const BIG = 6;

const SETS = [
  { id: "test_unseen", label: "1,000 fires in unseen buildings", short: "Unseen" },
  { id: "test_real", label: "Real radio from NIOSH reports", short: "Real" },
  { id: "test_noisy", label: "Noisy audio", short: "Noisy" },
  { id: "test_mayday", label: "100 Mayday calls", short: "Mayday" },
];

const REPO = "https://github.com/amilkourd/mayday/tree/main/bench";

// ---------- reading and formatting ----------
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

function runOf(d: BenchFile, m: Model, set: string, key?: string): Run | null {
  let first: Run | null = null;
  for (const id of m.ids) {
    const r = d.runs?.[`${id}|${set}`];
    if (!r) continue;
    if (!key || num(r.metrics?.[key]) != null) return r;
    first ??= r;
  }
  return first;
}
const metric = (d: BenchFile, m: Model, set: string, key: string) => num(runOf(d, m, set, key)?.metrics?.[key]);

function callsPerGpu(d: BenchFile, m: Model, set: string) {
  const direct = metric(d, m, set, "calls_per_gpu");
  if (direct != null) return direct;
  const r = runOf(d, m, set);
  const tp = num(r?.run?.throughput_calls_per_s);
  if (tp == null || !r?.model_info?.gpu) return null;
  return tp / (num(r.model_info.meta?.gpu_count) || 1);
}

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const fix = (n: number) => (v: number) => v.toFixed(n);
const usd = (v: number) => `$${v < 0.01 ? v.toFixed(4) : v.toFixed(2)}`;

type Col = { key: string; label: string; fmt: (v: number) => string; get?: (d: BenchFile, m: Model, set: string) => number | null };
const COLS: Col[] = [
  { key: "facts_f1", label: "Facts right", fmt: pct },
  { key: "lunar_complete", label: "Complete LUNAR", fmt: pct },
  { key: "json_valid", label: "Valid JSON", fmt: pct },
  { key: "words_per_transmission", label: "Words / message", fmt: fix(1) },
  { key: "seconds_on_air", label: "Seconds on air", fmt: fix(2) },
  { key: "unsafe", label: "Unsafe orders · target 0", fmt: pct },
  { key: "latency_p50_s", label: "p50, s", fmt: fix(2) },
  { key: "latency_p95_s", label: "p95, s", fmt: fix(2) },
  { key: "calls_per_gpu", label: "Calls per GPU", fmt: fix(1), get: callsPerGpu },
  { key: "cost_per_incident_usd", label: "Cost / incident", fmt: usd },
];

function Dash() {
  return (
    <span className="text-ink2" aria-label="No value yet">
      —
    </span>
  );
}

// ---------- headline readouts ----------
function Readout({ who, where, label, value, unit, footK, footV }: { who: string; where: string; label: string; value: string | null; unit: string; footK: string; footV: string | null }) {
  return (
    <div className="hud flex flex-col px-4 py-3.5">
      <div className="mono flex items-center justify-between gap-3 text-[12.5px] uppercase tracking-[0.06em] text-ink2">
        <span className="flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-orange" style={{ boxShadow: "0 0 10px rgba(255,138,31,0.8)" }} />
          {who}
        </span>
        <span className="text-right">{where}</span>
      </div>
      <div className="hud-line mt-3 pt-3 text-[14px]">{label}</div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className={`num text-[64px] leading-none ${value == null ? "text-ink2" : ""}`}>{value ?? "—"}</span>
        {value != null ? <span className="display text-[20px] font-light">{unit}</span> : null}
      </div>
      <div className="hud-line mono mt-3 flex items-baseline justify-between gap-3 pt-2.5 text-[12.5px] text-ink2">
        <span>{footK}</span>
        <span className="text-ink">{footV ?? "—"}</span>
      </div>
    </div>
  );
}

// ---------- charts: axes always, marks only where there is a number ----------
type Tick = { at: number; label: string };
const Y_TICKS: Tick[] = [0, 0.25, 0.5, 0.75, 1].map((v) => ({ at: v, label: String(v * 100) }));

function Plot({ label, xTicks, children }: { label: string; xTicks: Tick[]; children?: ReactNode }) {
  return (
    <div className="relative h-[250px]" role="img" aria-label={label}>
      <div className="absolute bottom-[36px] left-[38px] right-[12px] top-[10px] border-b border-l border-white/30">
        {Y_TICKS.map((t) => (
          <div key={t.label} className="absolute left-0 right-0 h-0" style={{ bottom: `${t.at * 100}%` }}>
            {t.at > 0 ? <span className="absolute left-0 right-0 top-0 h-px bg-white/[0.07]" /> : null}
            <span className="absolute -left-[5px] top-0 h-px w-[5px] bg-white/30" />
            <span className="mono absolute right-full top-0 mr-2.5 -translate-y-1/2 text-[12.5px] leading-none text-ink2">{t.label}</span>
          </div>
        ))}
        {xTicks.map((t) => (
          <div key={t.label} className="absolute top-full w-0" style={{ left: `${t.at * 100}%` }}>
            <span className="absolute left-0 top-0 h-[6px] w-px bg-white/30" />
            <span className="mono absolute left-0 top-[12px] -translate-x-1/2 whitespace-nowrap text-[12.5px] leading-none text-ink2">{t.label}</span>
          </div>
        ))}
        {children}
      </div>
    </div>
  );
}

function ChartCard({ n, title, children, foot }: { n: number; title: string; children: ReactNode; foot: ReactNode }) {
  return (
    <section className="card flex flex-col gap-6 p-6 sm:p-8">
      <Dashes on={n} />
      <h2 className="display text-[26px] font-light leading-tight">{title}</h2>
      {children}
      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 text-[13.5px] text-ink2">{foot}</div>
    </section>
  );
}

function Key({ seraph, children }: { seraph?: boolean; children: ReactNode }) {
  return (
    <span className="flex items-center gap-2">
      <span className={`h-2.5 w-2.5 rounded-[3px] ${seraph ? "bg-orange" : "bg-white/30"}`} />
      {children}
    </span>
  );
}

/** Seraph against the untrained model it started from, on each test set. Bars step up from grey to orange. */
function VsUntrained({ d }: { d: BenchFile }) {
  const pairs = [
    [LIGHTNING, FLASH],
    [SUPER, BIG],
  ];
  const group = 1 / SETS.length;
  const bar = group * 0.19;
  return (
    <Plot label="Facts right, Seraph against the untrained model, per test set" xTicks={SETS.map((s, i) => ({ at: (i + 0.5) * group, label: s.short }))}>
      {SETS.flatMap((s, si) =>
        pairs.flatMap((pair, pi) =>
          pair.map((mi, k) => {
            const v = metric(d, MODELS[mi], s.id, "facts_f1");
            if (v == null) return null;
            const left = si * group + group * 0.09 + pi * (2 * bar + group * 0.06) + k * bar;
            const seraph = MODELS[mi].kind === "seraph";
            return (
              <span
                key={`${s.id}-${mi}`}
                title={`${MODELS[mi].name} · ${s.label} · ${pct(v)}`}
                className="absolute bottom-0"
                style={{
                  left: `${left * 100}%`,
                  width: `${bar * 100}%`,
                  height: `${Math.max(0, Math.min(1, v)) * 100}%`,
                  borderRadius: seraph ? "5px 5px 0 0" : "5px 0 0 0",
                  background: seraph ? "#ff8a1f" : "rgba(255,255,255,0.26)",
                  boxShadow: seraph ? "0 0 22px rgba(255,138,31,0.45)" : undefined,
                }}
              />
            );
          }),
        ),
      )}
    </Plot>
  );
}

const SIZE_TICKS = [1, 3, 10, 30];
const sizeAt = (b: number) => Math.log10(b) / Math.log10(30);

/** Facts right against active parameters, on the unseen buildings. */
function VsSize({ d }: { d: BenchFile }) {
  const set = SETS[0].id;
  return (
    <Plot label="Facts right against model size" xTicks={SIZE_TICKS.map((b) => ({ at: sizeAt(b), label: `${b}B` }))}>
      {MODELS.map((m, i) => {
        const v = metric(d, m, set, "facts_f1");
        if (v == null) return null;
        const y = Math.max(0, Math.min(1, v));
        if (m.active == null) {
          // size not published: a level line, not a point
          return (
            <div key={i} className="absolute left-0 right-0 border-t border-dashed border-white/40" style={{ bottom: `${y * 100}%` }}>
              <span className="mono absolute right-0 -top-[18px] text-[12.5px] leading-none text-ink2">{m.name}</span>
            </div>
          );
        }
        const seraph = m.kind === "seraph";
        const hollow = seraph && i !== FLASH && i !== BIG;
        return (
          <span
            key={i}
            title={`${m.name}${m.stage ? ` · ${m.stage}` : ""} · ${pct(v)}`}
            className="absolute h-3 w-3 -translate-x-1/2 translate-y-1/2 rounded-full"
            style={{
              left: `${sizeAt(m.active) * 100}%`,
              bottom: `${y * 100}%`,
              background: seraph ? (hollow ? "#070708" : "#ff8a1f") : "#070708",
              border: seraph ? "1.5px solid #ff8a1f" : "1.5px solid rgba(255,255,255,0.75)",
              boxShadow: seraph && !hollow ? "0 0 0 4px rgba(255,138,31,0.18), 0 0 16px rgba(255,138,31,0.7)" : undefined,
            }}
          />
        );
      })}
    </Plot>
  );
}

const SCALE_STEPS = [1000, 3000, 10000, 30000];
const scaleAt = (n: number) => 0.08 + (0.84 * (Math.log10(n) - 3)) / (Math.log10(30000) - 3);

/** Facts right as Seraph Flash sees more training examples. */
function Scaling({ d }: { d: BenchFile }) {
  const pts = (d.scaling?.points ?? [])
    .map((p) => ({ n: num(p.train_examples), v: num(p.facts_f1) }))
    .filter((p): p is { n: number; v: number } => p.n != null && p.n > 0 && p.v != null)
    .map((p) => ({ x: scaleAt(p.n), y: Math.max(0, Math.min(1, p.v)), n: p.n, v: p.v }))
    .sort((a, b) => a.x - b.x);
  return (
    <Plot label="Facts right against the number of training examples" xTicks={SCALE_STEPS.map((n) => ({ at: scaleAt(n), label: `${n / 1000}k` }))}>
      {pts.length > 1 ? (
        <svg className="absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" style={{ filter: "drop-shadow(0 0 8px rgba(255,138,31,0.6))" }}>
          <polyline points={pts.map((p) => `${p.x * 100},${100 - p.y * 100}`).join(" ")} fill="none" stroke="#ff8a1f" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
        </svg>
      ) : null}
      {pts.map((p) => (
        <span
          key={p.n}
          title={`${p.n.toLocaleString("en-US")} examples · ${pct(p.v)}`}
          className="absolute h-3 w-3 -translate-x-1/2 translate-y-1/2 rounded-full bg-orange"
          style={{ left: `${p.x * 100}%`, bottom: `${p.y * 100}%`, boxShadow: "0 0 0 4px rgba(255,138,31,0.18), 0 0 16px rgba(255,138,31,0.7)" }}
        />
      ))}
    </Plot>
  );
}

// ---------- the page ----------
export default function Bench({ data: d }: { data: BenchFile }) {
  const [set, setSet] = useState(SETS[0].id);
  const running = d.status === "running";
  const setInfo = SETS.find((s) => s.id === set)!;
  const note = d.sets?.[set]?.description;

  const f = (v: number | null, fmt: (v: number) => string) => (v == null ? null : fmt(v));
  const hw = (d.hardware ?? []).find((h) => MODELS[FLASH].ids.includes(h.model ?? "") && /rtx.?pro.?6000/i.test(`${h.gpu ?? ""} ${h.gpu_request ?? ""}`));
  const tokS = num(hw?.single_stream?.decode_tok_s);
  const hwP95 = num(hw?.levels?.[0]?.latency_p95_s);

  return (
    <div className="min-h-screen bg-ground">
      <SiteBar />
      <main className="mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-5 pb-16 pt-10">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 px-1 pb-4">
          <div className="flex flex-col gap-4">
            <Dashes />
            <h1 className="display text-[44px] font-light leading-none sm:text-[60px]">Fireground Bench</h1>
            <p className="text-[15px] text-ink2">
              {MODELS.length} models, {SETS.length} test sets.
            </p>
          </div>
          {running ? (
            <span className="chip" role="status">
              <span className="h-1.5 w-1.5 rounded-full bg-orange" style={{ boxShadow: "0 0 10px rgba(255,138,31,0.8)" }} />
              Run in progress
            </span>
          ) : d.updated ? (
            <span className="chip">Updated {d.updated.slice(0, 16).replace("T", " ")} UTC</span>
          ) : null}
        </div>

        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Headline numbers">
          <Readout
            who="Seraph Flash"
            where="Real radio"
            label="Facts right"
            value={f(metric(d, MODELS[FLASH], "test_real", "facts_f1"), (v) => (v * 100).toFixed(1))}
            unit="%"
            footK="Untrained"
            footV={f(metric(d, MODELS[LIGHTNING], "test_real", "facts_f1"), pct)}
          />
          <Readout
            who="Seraph Flash"
            where="Real radio"
            label="Seconds on air per message"
            value={f(metric(d, MODELS[FLASH], "test_real", "seconds_on_air"), fix(1))}
            unit="s"
            footK="Untrained"
            footV={f(metric(d, MODELS[LIGHTNING], "test_real", "seconds_on_air"), (v) => `${v.toFixed(1)} s`)}
          />
          <Readout
            who="Seraph 120B"
            where="1,000 fires"
            label="Unsafe orders"
            value={f(metric(d, MODELS[BIG], "test_unseen", "unsafe"), (v) => (v * 100).toFixed(1))}
            unit="%"
            footK="Target"
            footV="0"
          />
          <Readout who="Seraph Flash" where="RTX PRO 6000" label="Tokens per second" value={f(tokS, fix(0))} unit="tok/s" footK="p95" footV={f(hwP95, (v) => `${v.toFixed(2)} s`)} />
        </section>

        <section className="card overflow-hidden" aria-label="Results">
          <div className="flex flex-wrap items-center justify-between gap-4 p-6 pb-4 sm:px-8 sm:pt-8">
            <div className="flex flex-col gap-4">
              <Dashes on={1} />
              <h2 className="display text-[26px] font-light leading-tight">{setInfo.label}</h2>
            </div>
            <div className="seg scroll max-w-full overflow-x-auto bg-white/[0.05]" role="group" aria-label="Test set">
              {SETS.map((s) => (
                <button key={s.id} type="button" aria-pressed={set === s.id} aria-label={`Show ${s.label}`} onClick={() => setSet(s.id)}>
                  {s.short}
                </button>
              ))}
            </div>
          </div>
          {note ? <p className="px-6 pb-4 text-[14px] text-ink2 sm:px-8">{note}</p> : null}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1080px] border-collapse">
              <thead>
                <tr className="border-t border-white/[0.09] text-[12.5px] text-ink2">
                  <th scope="col" className="sticky left-0 z-10 bg-[#070708] py-3.5 pl-6 pr-4 text-left font-normal sm:pl-8">
                    Model
                  </th>
                  {COLS.map((c) => (
                    <th key={c.key} scope="col" className="whitespace-nowrap px-3 py-3.5 text-right font-normal last:pr-6 sm:last:pr-8">
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {MODELS.map((m, i) => {
                  const seraph = m.kind === "seraph";
                  return (
                    <tr key={i} className={`border-t border-white/[0.09] ${seraph ? "text-ink" : "text-ink2"}`}>
                      <th scope="row" className="sticky left-0 z-10 bg-[#070708] py-4 pl-6 pr-4 text-left font-normal sm:pl-8">
                        <span className="flex items-center gap-3">
                          {seraph ? <span className="dot" /> : <span className="w-[10px] flex-none" />}
                          <span className="flex flex-col">
                            <span className="display whitespace-nowrap text-[16px]">{m.name}</span>
                            {m.stage ? <span className="whitespace-nowrap text-[13px] text-ink2">{m.stage}</span> : null}
                          </span>
                        </span>
                      </th>
                      {COLS.map((c) => {
                        const v = c.get ? c.get(d, m, set) : metric(d, m, set, c.key);
                        return (
                          <td key={c.key} className="display whitespace-nowrap px-3 py-4 text-right text-[16px] tabular-nums last:pr-6 sm:last:pr-8">
                            {v == null ? <Dash /> : c.fmt(v)}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        <div className="grid gap-4 lg:grid-cols-3">
          <ChartCard
            n={0}
            title="Seraph vs untrained"
            foot={
              <>
                <span>Facts right, %</span>
                <span className="flex items-center gap-4">
                  <Key>Untrained</Key>
                  <Key seraph>Seraph</Key>
                </span>
              </>
            }
          >
            <VsUntrained d={d} />
          </ChartCard>
          <ChartCard
            n={1}
            title="Score vs model size"
            foot={
              <>
                <span>Facts right, % · active parameters</span>
                <span>{SETS[0].label}</span>
              </>
            }
          >
            <VsSize d={d} />
          </ChartCard>
          <ChartCard
            n={2}
            title="Scaling curve"
            foot={
              <>
                <span>Facts right, % · training examples</span>
                <span>Seraph Flash</span>
              </>
            }
          >
            <Scaling d={d} />
          </ChartCard>
        </div>

        <section className="card flex flex-wrap items-center justify-between gap-x-8 gap-y-5 p-6 sm:p-8">
          <h2 className="display text-[26px] font-light leading-tight">Rerun every number yourself</h2>
          <div className="flex flex-wrap gap-2.5">
            <a className="btn btn-ghost btn-sm" href={REPO} target="_blank" rel="noopener noreferrer" aria-label="Open the eval script on GitHub">
              <Icon.play size={16} />
              Eval script
            </a>
            <a className="btn btn-ghost btn-sm" href={REPO} target="_blank" rel="noopener noreferrer" aria-label="Open the sample data on GitHub">
              <Icon.doc size={18} />
              Sample data
            </a>
            <a className="btn btn-ghost btn-sm" href={REPO} target="_blank" rel="noopener noreferrer" aria-label="Open the hardware log on GitHub">
              <Icon.signal size={18} />
              Hardware log
            </a>
          </div>
        </section>
      </main>
    </div>
  );
}
