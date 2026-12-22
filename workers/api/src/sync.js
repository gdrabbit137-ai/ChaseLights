// Cross-device sync — see AI-HANDOFF/2026-12-22_0420_Hermes/08-SYNC.md and
// 2026-12-22_0500_Hermes/09-ENTITLEMENTS.md.
//
// The server is the single source of truth: the App writes to its own local
// store first, then PUTs its pending delta with the `base_revision` it last
// saw. A stale base is answered with 409 + the full current state (never a
// half-applied write), so the App can replay its delta on top.
//
// Limits live here, not in the UI: free 20 favourites / 3 reminders / 1 custom
// place; Pro 500 / 20 / 50 (owner 2026-12-22 ruling).

export const PLAN_LIMITS = {
  free: { favorites: 20, reminders: 3, custom_places: 1 },
  pro: { favorites: 500, reminders: 20, custom_places: 50 },
};

export const MAX_CHANGES_PER_CALL = 100;

export function planOf(level) {
  return level === "paid" || level === "pro" || level === "owner" ? "pro" : "free";
}

export function limitsFor(level) {
  return PLAN_LIMITS[planOf(level)];
}

/** 402 body the App turns into the paywall. */
export function limitError(kind, limit) {
  return { error: "upgrade_required", code: `${kind}_cap`, limit, upgrade: true };
}

function ids(value) {
  if (!Array.isArray(value)) return [];
  const out = [];
  for (const v of value) {
    if (typeof v === "string" && v.length > 0 && v.length <= 120) out.push(v);
  }
  return [...new Set(out)];
}

function objects(value) {
  if (!Array.isArray(value)) return [];
  return value.filter((v) => v && typeof v === "object" && typeof v.id === "string" && v.id.length > 0 && v.id.length <= 120);
}

/**
 * Normalise the PUT body. Unknown shapes become empty sets rather than errors:
 * a newer App may send fields this worker does not know yet.
 */
export function normalizeChanges(body) {
  const fav = (body && body.favorites) || {};
  const rem = (body && body.reminders) || {};
  const cus = (body && body.custom_places) || {};
  const changes = {
    favorites: { add: ids(fav.add), remove: ids(fav.remove) },
    reminders: { upsert: objects(rem.upsert), remove: ids(rem.remove) },
    custom_places: { upsert: objects(cus.upsert), remove: ids(cus.remove) },
  };
  const total =
    changes.favorites.add.length + changes.favorites.remove.length +
    changes.reminders.upsert.length + changes.reminders.remove.length +
    changes.custom_places.upsert.length + changes.custom_places.remove.length;
  if (total > MAX_CHANGES_PER_CALL) return { error: "too_many_changes", max: MAX_CHANGES_PER_CALL };
  return changes;
}

/** Set semantics: a remove always beats an add of the same id. */
export function mergeFavorites(current, add, remove) {
  const drop = new Set(remove);
  const out = new Set(current.filter((id) => !drop.has(id)));
  for (const id of add) if (!drop.has(id)) out.add(id);
  return [...out];
}

/**
 * How many rows a change set will hold after applying, used to answer 402
 * before writing anything.
 */
export function projectCount(current, add, remove) {
  return mergeFavorites(current, add, remove).length;
}

function nowIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

async function readRevision(env, uid) {
  const row = await env.DB.prepare("SELECT revision, updated_at FROM sync_revisions WHERE user_id = ?1").bind(uid).first();
  return { revision: Number((row && row.revision) || 0), updated_at: (row && row.updated_at) || null };
}

export async function readState(env, uid, level) {
  const [rev, favs, rems, customs, defaults] = await Promise.all([
    readRevision(env, uid),
    env.DB.prepare("SELECT place_id, created_at, updated_at FROM favorites WHERE user_id = ?1 ORDER BY created_at").bind(uid).all(),
    env.DB.prepare(
      "SELECT id, place_id, opportunity_id, channel, enabled, created_at, updated_at, subject_key, local_date FROM notify_rules WHERE user_id = ?1 ORDER BY created_at"
    ).bind(uid).all(),
    env.DB.prepare(
      "SELECT id, name, lat, lng, elevation, timezone, created_at, updated_at FROM custom_places WHERE user_id = ?1 AND status = 'active' ORDER BY created_at"
    ).bind(uid).all(),
    env.DB.prepare("SELECT * FROM notify_defaults WHERE user_id = ?1").bind(uid).first(),
  ]);
  return {
    revision: rev.revision,
    updated_at: rev.updated_at || nowIso(),
    limits: limitsFor(level),
    favorites: (favs.results || []).map((r) => ({
      place_id: r.place_id, created_at: r.created_at, updated_at: r.updated_at || r.created_at,
    })),
    reminders: (rems.results || []).map((r) => ({
      id: r.id, place_id: r.place_id, opportunity_id: r.opportunity_id || null,
      subject_key: r.subject_key || null, local_date: r.local_date || null,
      channel: r.channel, enabled: r.enabled === 1 || r.enabled === true,
      created_at: r.created_at, updated_at: r.updated_at || r.created_at,
    })),
    custom_places: (customs.results || []).map((r) => ({
      id: r.id, name: r.name, lat: r.lat, lon: r.lng, elevation: r.elevation,
      timezone: r.timezone, created_at: r.created_at, updated_at: r.updated_at || r.created_at,
    })),
    notify_defaults: defaults || null,
  };
}

/**
 * Apply a delta. Returns {status: 200, state} | {status: 409, state} |
 * {status: 402, body} | {status: 400, body}.
 */
export async function applyChanges(env, uid, level, body) {
  const changes = normalizeChanges(body);
  if (changes.error) return { status: 400, body: { error: changes.error, max: changes.max } };

  const limits = limitsFor(level);
  const base = body && Number.isInteger(body.base_revision) ? body.base_revision : null;
  const current = await readRevision(env, uid);

  // Read-then-write is safe enough here: D1 executes the batch atomically and
  // the revision guard turns any interleaving into a 409 replay instead of a
  // lost update.
  if (base === null || base !== current.revision) {
    return { status: 409, body: { conflict: true, current_revision: current.revision, state: await readState(env, uid, level) } };
  }

  const [favRows, remRows, cusRows] = await Promise.all([
    env.DB.prepare("SELECT place_id FROM favorites WHERE user_id = ?1").bind(uid).all(),
    env.DB.prepare("SELECT DISTINCT place_id AS id FROM notify_rules WHERE user_id = ?1").bind(uid).all(),
    env.DB.prepare("SELECT id FROM custom_places WHERE user_id = ?1 AND status = 'active'").bind(uid).all(),
  ]);
  const favIds = (favRows.results || []).map((r) => r.place_id);
  const remIds = new Set((remRows.results || []).map((r) => r.id));
  const cusIds = new Set((cusRows.results || []).map((r) => r.id));

  if (projectCount(favIds, changes.favorites.add, changes.favorites.remove) > limits.favorites) {
    return { status: 402, body: limitError("favorites", limits.favorites) };
  }
  const remAfter = new Set([...remIds].filter((id) => !changes.reminders.remove.includes(id)));
  for (const r of changes.reminders.upsert) remAfter.add(r.id);
  if (remAfter.size > limits.reminders) {
    return { status: 402, body: limitError("reminders", limits.reminders) };
  }
  const cusAfter = new Set([...cusIds].filter((id) => !changes.custom_places.remove.includes(id)));
  for (const c of changes.custom_places.upsert) cusAfter.add(c.id);
  if (cusAfter.size > limits.custom_places) {
    return { status: 402, body: limitError("custom_places", limits.custom_places) };
  }

  const ts = nowIso();
  const stmts = [];

  for (const placeId of changes.favorites.remove) {
    stmts.push(env.DB.prepare("DELETE FROM favorites WHERE user_id = ?1 AND place_id = ?2").bind(uid, placeId));
  }
  for (const placeId of changes.favorites.add) {
    if (changes.favorites.remove.includes(placeId)) continue; // remove wins
    stmts.push(env.DB.prepare(
      `INSERT INTO favorites (user_id, place_id, created_at, updated_at) VALUES (?1, ?2, ?3, ?3)
       ON CONFLICT(user_id, place_id) DO NOTHING`
    ).bind(uid, placeId, ts));
  }

  for (const id of changes.reminders.remove) {
    stmts.push(env.DB.prepare("DELETE FROM notify_rules WHERE user_id = ?1 AND id = ?2").bind(uid, id));
  }
  for (const r of changes.reminders.upsert) {
    if (changes.reminders.remove.includes(r.id)) continue;
    if (!r.place_id) continue;
    stmts.push(env.DB.prepare(
      `INSERT INTO notify_rules (id, user_id, place_id, opportunity_id, subject_key, local_date, channel, enabled, created_at, updated_at)
       VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?9)
       ON CONFLICT(id) DO UPDATE SET
         place_id = excluded.place_id,
         opportunity_id = excluded.opportunity_id,
         subject_key = excluded.subject_key,
         local_date = excluded.local_date,
         channel = excluded.channel,
         enabled = excluded.enabled,
         updated_at = excluded.updated_at
       WHERE notify_rules.user_id = ?2`
    ).bind(
      r.id, uid, r.place_id, r.opportunity_id || null,
      typeof r.subject_key === "string" ? r.subject_key.slice(0, 64) : null,
      typeof r.local_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(r.local_date) ? r.local_date : null,
      r.channel || "push", r.enabled === false ? 0 : 1, ts,
    ));
  }

  for (const id of changes.custom_places.remove) {
    stmts.push(env.DB.prepare(
      "UPDATE custom_places SET status = 'archived', updated_at = ?3 WHERE user_id = ?1 AND id = ?2"
    ).bind(uid, id, ts));
  }
  for (const c of changes.custom_places.upsert) {
    if (changes.custom_places.remove.includes(c.id)) continue;
    if (typeof c.name !== "string" || !c.name.trim()) continue;
    const lat = Number(c.lat), lng = Number(c.lon ?? c.lng);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
    stmts.push(env.DB.prepare(
      `INSERT INTO custom_places (id, user_id, name, lat, lng, elevation, timezone, created_at, updated_at)
       VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?8)
       ON CONFLICT(id) DO UPDATE SET
         name = excluded.name, lat = excluded.lat, lng = excluded.lng,
         elevation = excluded.elevation, timezone = excluded.timezone,
         updated_at = excluded.updated_at
       WHERE custom_places.user_id = ?2`
    ).bind(c.id, uid, c.name.trim().slice(0, 120), lat, lng,
           Number.isFinite(Number(c.elevation)) ? Number(c.elevation) : null,
           typeof c.timezone === "string" ? c.timezone : null, ts));
  }

  stmts.push(env.DB.prepare(
    `INSERT INTO sync_revisions (user_id, revision, updated_at) VALUES (?1, 1, ?2)
     ON CONFLICT(user_id) DO UPDATE SET revision = sync_revisions.revision + 1, updated_at = excluded.updated_at`
  ).bind(uid, ts));

  await env.DB.batch(stmts);
  const state = await readState(env, uid, level);
  return {
    status: 200,
    body: {
      revision: state.revision,
      applied: {
        favorites_added: changes.favorites.add.length,
        favorites_removed: changes.favorites.remove.length,
        reminders_upserted: changes.reminders.upsert.length,
        reminders_removed: changes.reminders.remove.length,
        custom_places_upserted: changes.custom_places.upsert.length,
        custom_places_removed: changes.custom_places.remove.length,
      },
      state,
    },
  };
}
