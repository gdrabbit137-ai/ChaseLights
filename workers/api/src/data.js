// PLAN-API-1 (owner 2026-12-20): the public Pages bundle carries today+tomorrow
// only; this module serves the deeper data to the App.
//
//   GET /evaluations?days=2|7      -> bundle trimmed to the caller's plan
//   GET /subject-cards?days=2|7    -> subject cards trimmed the same way
//   GET /weather-details?region=&place=  (Pro) -> the R2 shard, streamed
//
// Source of truth is KV (`v1:full:evaluations`, `v1:full:subject-cards`), written
// by .github/workflows/b169_kv_sync.yml from the REPO artifacts — never from the
// public Pages bundle, so the seven days survive the public trim.
//
// Rules: results only (the distill contract still holds for /v1/evals:*), no
// thresholds ever leave the worker, and a free caller asking for 7 days gets 2
// days plus `upgraded_hint` instead of an error (old App builds must not break).

const FREE_DAYS = 2;
const MAX_DAYS = 7;

function num(v, fallback) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

/** "free" | "paid" | "owner" — entitlement lands here when billing ships. */
export async function callerPlan(env, session) {
  if (!session || !session.sub) return "free";
  try {
    const row = await env.DB.prepare("SELECT level FROM users WHERE device_id = ?1").bind(session.sub).first();
    const level = (row && row.level) || session.level || "free";
    return level === "owner" ? "owner" : level === "paid" ? "paid" : "free";
  } catch {
    return session.level === "paid" ? "paid" : "free";
  }
}

export function effectiveDays(asked, plan) {
  const want = Math.min(Math.max(num(asked, FREE_DAYS), 1), MAX_DAYS);
  if (plan === "free") return Math.min(want, FREE_DAYS);
  return want;
}

function todayTaipei() {
  // en-CA formats as YYYY-MM-DD; the site's "today" is Asia/Taipei everywhere.
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei" }).format(new Date());
}

function keepDates(dates, days) {
  const ordered = [...new Set(dates.filter((d) => typeof d === "string" && d.length === 10))].sort();
  // Never serve yesterday as one of the two days: the bundle still carries the
  // previous local date early in the morning.
  const today = todayTaipei();
  const forward = ordered.filter((d) => d >= today);
  return new Set((forward.length ? forward : ordered.slice(-days)).slice(0, days));
}

export function trimEvaluations(doc, days) {
  const places = doc.places || [];
  const all = [];
  for (const p of places) for (const o of p.opportunities || []) for (const d of o.days || []) all.push(d.local_date);
  const keep = keepDates(all, days);
  const out = { ...doc, places: places.map((p) => ({ ...p, opportunities: (p.opportunities || []).map((o) => ({ ...o, days: (o.days || []).filter((d) => keep.has(d.local_date)) })) })) };
  out.window_days = days;
  out.window_dates = [...keep];
  return out;
}

export function trimSubjectCards(doc, days) {
  const places = doc.places || {};
  const all = [];
  for (const [pid, byDate] of Object.entries(places)) {
    if (pid === "spot_names" || !byDate || typeof byDate !== "object") continue;
    all.push(...Object.keys(byDate).filter((d) => d.length === 10));
  }
  const keep = keepDates(all, days);
  const out = { ...doc, places: {} };
  for (const [pid, byDate] of Object.entries(places)) {
    if (pid === "spot_names" || !byDate || typeof byDate !== "object") { out.places[pid] = byDate; continue; }
    const kept = {};
    for (const [d, v] of Object.entries(byDate)) if (keep.has(d)) kept[d] = v;
    out.places[pid] = kept;
  }
  out.window_days = days;
  out.window_dates = [...keep];
  return out;
}

async function readKVJson(env, key) {
  const raw = await env.EVALS.get(key);
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return null; }
}

/// Full bundles live in R2 (`api/full/…`) because KV charges a write for every
/// key and caps the free tier at 1,000/day. KV `v1:full:*` stays as a fallback
/// for the window between a KV-era deploy and the next R2 sync.
async function readFullJson(env, r2Key, kvKey) {
  if (env.DATA) {
    const obj = await env.DATA.get(r2Key);
    if (obj) {
      try { return JSON.parse(await obj.text()); } catch { /* fall through */ }
    }
  }
  return readKVJson(env, kvKey);
}

function cachedJson(request, body, maxAge) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": `public, max-age=${maxAge}`,
      "access-control-allow-origin": "*",
    },
  });
}

/** GET /evaluations?days=N */
export async function handleDataEvaluations(request, env, session, json) {
  const url = new URL(request.url);
  const plan = await callerPlan(env, session);
  const asked = num(url.searchParams.get("days"), FREE_DAYS);
  const days = effectiveDays(asked, plan);
  const full = await readFullJson(env, "api/full/evaluations.json", "v1:full:evaluations");
  if (!full) return json(request, 503, { error: "evaluations bundle not synced yet" });
  const body = trimEvaluations(full, days);
  body.plan = plan;
  if (days < asked) body.upgraded_hint = { requested_days: asked, served_days: days, reason: "pro_required" };
  return cachedJson(request, body, 60);
}

/** GET /subject-cards?days=N */
export async function handleDataSubjectCards(request, env, session, json) {
  const url = new URL(request.url);
  const plan = await callerPlan(env, session);
  const asked = num(url.searchParams.get("days"), FREE_DAYS);
  const days = effectiveDays(asked, plan);
  const full = await readFullJson(env, "api/full/subject-cards.json", "v1:full:subject-cards");
  if (!full) return json(request, 503, { error: "subject cards not synced yet" });
  const body = trimSubjectCards(full, days);
  body.plan = plan;
  if (days < asked) body.upgraded_hint = { requested_days: asked, served_days: days, reason: "pro_required" };
  return cachedJson(request, body, 60);
}

/** GET /weather-details?region=tw&place=tw-019 — Pro only, streamed from R2. */
export async function handleDataWeatherDetails(request, env, session, json) {
  const url = new URL(request.url);
  const region = (url.searchParams.get("region") || "").toLowerCase();
  const place = (url.searchParams.get("place") || "").toLowerCase();
  if (!/^[a-z]{2}$/.test(region) || !/^[a-z]{2}-[a-z0-9]{3,}$/.test(place)) {
    return json(request, 400, { error: "region/place malformed" });
  }
  if (place.split("-")[0] !== region) return json(request, 400, { error: "region does not match place id" });
  const plan = await callerPlan(env, session);
  if (plan === "free") return json(request, 402, { error: "upgrade_required", code: "weather_details_pro" });
  if (!env.DATA) return json(request, 503, { error: "R2 binding missing" });
  const obj = await env.DATA.get(`weather_details/${region}/${place}.json`);
  if (!obj) return json(request, 404, { error: "shard not found" });
  return new Response(obj.body, {
    status: 200,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "private, max-age=600",
    },
  });
}
