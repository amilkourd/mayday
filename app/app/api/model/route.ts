// The one door to the models. The browser sends a job and its input; the keys stay here.
// Order of answers: our Seraph model on our GPUs, then the untrained Nemotron on Nebius Token Factory, then nothing
// (the caller falls back to the recording and says so on screen). Every answer names who gave it.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import models from "@/data/models.json";

export const maxDuration = 30;

type Task = keyof typeof models.prompts;
const FLASH_JOBS: Task[] = ["FLASH_CALL", "RADIO_LISTEN", "RADIO_SPEAK"];
const MAX_INPUT = 8000;

let fileEnv: Record<string, string> | null = null;
/** A key from the environment; on a developer's machine, from the repository's .env one folder up. */
function env(name: string): string {
  if (process.env[name]) return process.env[name] as string;
  if (fileEnv === null) {
    fileEnv = {};
    try {
      for (const line of readFileSync(join(process.cwd(), "..", ".env"), "utf8").split("\n")) {
        const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);
        if (m) fileEnv[m[1]] = m[2].replace(/\s+#.*$/, "").trim().replace(/^["']|["']$/g, "");
      }
    } catch {
      // no .env here: only the environment counts
    }
  }
  return fileEnv[name] ?? "";
}

let localEndpoints: Record<string, { base_url?: string; model?: string }> | null = null;
/** Where our own Seraph endpoints are. Their addresses are not in the repository: on the host they are the
 *  environment variables SERAPH_FLASH_URL and SERAPH_120B_URL (ending in /v1); on a developer's machine they are
 *  read from serve/endpoints.json. */
function own(name: "seraph-flash" | "seraph-120b"): { base: string; model: string } {
  const fromEnv = env(name === "seraph-flash" ? "SERAPH_FLASH_URL" : "SERAPH_120B_URL");
  if (fromEnv) return { base: fromEnv.replace(/\/$/, ""), model: name };
  if (localEndpoints === null) {
    try {
      localEndpoints = JSON.parse(readFileSync(join(process.cwd(), "..", "serve", "endpoints.json"), "utf8")).endpoints ?? {};
    } catch {
      localEndpoints = {};
    }
  }
  const e = localEndpoints?.[name];
  return { base: e?.base_url ?? "", model: e?.model ?? name };
}

interface Backend {
  id: string;
  label: string;
  base: string;
  model: string;
  key: string;
  timeout: number;
  extra?: Record<string, unknown>;
}

function chain(task: Task): Backend[] {
  const flash = FLASH_JOBS.includes(task);
  const ours = own(flash ? "seraph-flash" : "seraph-120b");
  const tf = models.token_factory;
  return [
    {
      id: flash ? "seraph-flash" : "seraph-120b",
      label: flash ? "Seraph Flash" : "Seraph 120B",
      base: ours.base,
      model: ours.model,
      key: env("MAYDAY_SERVE_TOKEN"),
      timeout: flash ? 4000 : 5000, // the bench p95: Flash 1.0 s, 120B 4.3 s
    },
    {
      id: flash ? "nemotron-3.5-lightning" : "nemotron-3.5-super-vl",
      label: flash ? "Nemotron 3.5 Lightning on Token Factory" : "Nemotron 3.5 Super VL on Token Factory",
      base: tf.base_url,
      model: flash ? tf.lightning : tf.super_vl,
      key: env("NEBIUS_API_KEY"),
      timeout: 7000,
      extra: { chat_template_kwargs: { enable_thinking: false } },
    },
  ];
}

/** One JSON object out of the reply. An untrained model may wrap it in a code fence; ours never does. */
function parse(text: string): Record<string, unknown> {
  const a = text.indexOf("{");
  const b = text.lastIndexOf("}");
  if (a < 0 || b <= a) throw new Error("no JSON object in the reply");
  const v = JSON.parse(text.slice(a, b + 1));
  if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("the reply is not a JSON object");
  return v;
}

async function ask(b: Backend, system: string, user: string) {
  if (!b.base) throw new Error("no address for this model on this server");
  if (!b.key) throw new Error("no key on this server");
  const t0 = Date.now();
  const r = await fetch(`${b.base}/chat/completions`, {
    method: "POST",
    headers: { Authorization: `Bearer ${b.key}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: b.model,
      temperature: 0,
      max_tokens: 300,
      messages: [
        { role: "system", content: system },
        { role: "user", content: user },
      ],
      ...b.extra,
    }),
    signal: AbortSignal.timeout(b.timeout),
    cache: "no-store",
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const j = await r.json();
  const output = parse(String(j?.choices?.[0]?.message?.content ?? ""));
  return { output, ms: Date.now() - t0 };
}

// A model that gave no answer is left alone for a short while, so the next calls go straight to the one that
// does answer instead of each waiting out the same silence.
const quietUntil = new Map<string, number>();
const QUIET_MS = 30_000;

export async function POST(request: Request) {
  let body: { task?: string; user?: string };
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "bad request" }, { status: 400 });
  }
  const task = body.task as Task;
  const user = body.user;
  if (!task || !(task in models.prompts) || typeof user !== "string" || !user.trim() || user.length > MAX_INPUT) {
    return Response.json({ ok: false, error: "bad request" }, { status: 400 });
  }
  const tried: { id: string; error: string }[] = [];
  for (const b of chain(task)) {
    if ((quietUntil.get(b.id) ?? 0) > Date.now()) {
      tried.push({ id: b.id, error: "gave no answer a moment ago" });
      continue;
    }
    try {
      const { output, ms } = await ask(b, models.prompts[task], user);
      return Response.json({ ok: true, task, output, by: { id: b.id, label: b.label }, ms, tried });
    } catch (e) {
      const err = e as Error;
      const silent = err.name === "TimeoutError";
      if (silent) quietUntil.set(b.id, Date.now() + QUIET_MS);
      tried.push({ id: b.id, error: silent ? `no answer in ${b.timeout / 1000} s` : err.message.slice(0, 120) });
    }
  }
  return Response.json({ ok: false, task, tried });
}
