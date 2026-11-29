/* CL-UI-58: card "加入提醒" button + notify_rules client for the V1 shell.
   Mirrors the favorites-client.js precedent (CL-UI-55): self-contained,
   ships its own trilingual copy, never edits the heavily test-pinned
   assets/app.js beyond the single button template inside the best-subject
   summary line. Buttons are re-enhanced via a MutationObserver so card
   re-renders (day tab / language / region switches) restyle themselves.

   Backend contract (workers/api/src/index.js + notify.js, CL-API-03/58;
   CL-UI-61: the real worker route is /notify/rules under the /api/v1 base —
   the earlier /notify_rules spelling was a 404):
   - GET    /api/v1/notify/rules        -> { userId, level, rules:[{id, place_id, opportunity_id, channel, min_advance_hours, enabled, created_at}] } (JWT only)
   - POST   /api/v1/notify/rules        { placeId, opportunityId?, channel:'push', minAdvanceHours:24 } -> { ok, rule, count, limit } (402 = free-tier cap)
   - PATCH  /api/v1/notify/rules/<id>   { enabled: boolean } -> { ok, rule } (CL-UI-58 added the toggle)
   - DELETE /api/v1/notify/rules/<id>   -> { ok, deleted }
   Sessions ride HttpOnly cookies (CL-UI-53) — same-origin fetches carry them;
   notify rules have NO anonymous fallback, so 401 always means "log in first".

   CL-UI-61 login gate: boot resolves the session via /api/v1/auth/me first
   (throttled to one call per window) and only fetches rules while signed in;
   signed-out visitors get the login toast, never a sync error.

   Failure posture: a network error never blocks the card — the button keeps
   its previous state and a trilingual toast explains the retry. */
(function () {
  'use strict';

  var RULES_ENDPOINT = '/api/v1/notify/rules';
  var ME_ENDPOINT = '/api/v1/auth/me';

  var I18N = {
    'zh-TW': {
      rem_add: '🔔 加入提醒',
      rem_added: '🔔 已設定提醒 · 點擊移除',
      rem_add_aria: '為這個題材加入拍攝提醒',
      rem_added_aria: '已設定提醒，點擊移除',
      rem_login: '請先登入後再設定提醒',
      rem_saved: '已加入提醒，條件符合時將透過 APP 推播通知。',
      rem_removed: '已移除提醒。',
      rem_err: '提醒暫時無法同步，請稍後再試。',
      rem_limit: '提醒數量已達方案上限，請先移除部分提醒。',
      // CL-UX-01 Part B: one-tap bell → default rule + dismissible bottom bar
      rem_bar_applied: '已套用預設提醒規則',
      rem_edit_rule: '修改此點規則',
      rem_bar_ok: '知道了',
      // CL-UX-04: legacy place-level rule (opportunity_id null) found on a spot
      // that HAS subject rows — surface it, never delete it client-side.
      rem_legacy_rule: '偵測到舊版「整個景點」提醒規則，可能誤亮多個題材。如需清除，請執行 ops/notify_rules_repair.py --legacy-place-level --apply。'
    },
    'en': {
      rem_add: '🔔 Add reminder',
      rem_added: '🔔 Reminder set · tap to remove',
      rem_add_aria: 'Add a shooting reminder for this subject',
      rem_added_aria: 'Reminder set, tap to remove',
      rem_login: 'Please sign in before setting reminders',
      rem_saved: 'Reminder added — you will be notified via app push when conditions qualify.',
      rem_removed: 'Reminder removed.',
      rem_err: 'Reminders could not be synced right now; please try again later.',
      rem_limit: 'Reminder limit reached for your plan — remove some reminders first.',
      // CL-UX-01 Part B: one-tap bell → default rule + dismissible bottom bar
      rem_bar_applied: 'Default reminder rule applied',
      rem_edit_rule: 'Edit this rule',
      rem_bar_ok: 'Got it',
      // CL-UX-04: legacy place-level rule surfaced, never deleted client-side.
      rem_legacy_rule: 'A legacy whole-spot reminder rule was found and may light several subjects. Purge it with ops/notify_rules_repair.py --legacy-place-level --apply.'
    },
    'ja': {
      rem_add: '🔔 リマインダー追加',
      rem_added: '🔔 リマインダー設定済み · タップで削除',
      rem_add_aria: 'この題材の撮影リマインダーを追加',
      rem_added_aria: 'リマインダー設定済み、タップで削除',
      rem_login: 'リマインダーを使うには先にログインしてください',
      rem_saved: 'リマインダーを追加しました。条件が揃うとアプリのプッシュ通知でお知らせします。',
      rem_removed: 'リマインダーを削除しました。',
      rem_err: 'リマインダーを同期できませんでした。しばらくしてから再試行してください。',
      rem_limit: 'リマインダー数がプランの上限に達しました。先に一部を削除してください。',
      // CL-UX-01 Part B: one-tap bell → default rule + dismissible bottom bar
      rem_bar_applied: '既定のリマインダールールを適用しました',
      rem_edit_rule: 'このルールを変更',
      rem_bar_ok: '了解',
      // CL-UX-04: legacy place-level rule surfaced, never deleted client-side.
      rem_legacy_rule: '旧バージョンの「スポット全体」リマインダーが見つかりました（複数の題材が点灯する場合があります）。ops/notify_rules_repair.py --legacy-place-level --apply で削除できます。'
    }
  };

  function lang() {
    var sel = document.getElementById('lang-select');
    var v = (sel && typeof sel.value === 'string' && sel.value) ||
            (function () { try { return localStorage.getItem('chaselights_lang'); } catch (e) { return null; } }()) || 'zh-TW';
    return I18N[v] ? v : 'zh-TW';
  }
  function t(key) { var p = I18N[lang()]; return (p && p[key]) || I18N['zh-TW'][key] || ''; }

  // ---- toast (favorites-client.js precedent) ----
  var notice = null, noticeTimer = null;
  function showNotice(key) {
    try {
      if (!notice) {
        notice = document.createElement('p');
        notice.className = 'rem-notice';
        notice.setAttribute('role', 'status');
        notice.style.cssText = 'position:fixed;bottom:12px;left:12px;right:12px;margin:0 auto;max-width:420px;padding:8px 12px;border:1px solid #475569;background:#111827;color:#e2e8f0;font-size:13px;border-radius:8px;z-index:10001;text-align:center';
        document.body.appendChild(notice);
      }
      notice.textContent = t(key);
      notice.hidden = false;
      if (noticeTimer) clearTimeout(noticeTimer);
      noticeTimer = setTimeout(function () { if (notice) notice.hidden = true; }, 6000);
    } catch (e) { /* no body yet — notices are best-effort */ }
  }

  // ---- CL-UX-01 Part B: tz + the post-add bottom bar ----
  // send_time on the server is 'HH:MM' in the USER's own timezone, so every
  // rule write carries the browser's IANA zone. The bell POST sends NO
  // schedule fields — the rule inherits the user's default server-side.
  function browserTz() {
    try {
      var tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      return tz || 'UTC';
    } catch (e) { return 'UTC'; }
  }
  function escHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // Lightweight dismissible bottom bar (index.html has no CSS hook for this
  // module, so the bar styles itself inline like .rem-notice above).
  var bar = null;
  function hideRuleBar() { if (bar) { bar.style.display = 'none'; bar.hidden = true; } }
  function showRuleBar(ruleId) {
    try {
      if (!bar) {
        bar = document.createElement('div');
        bar.className = 'rem-bar';
        bar.setAttribute('role', 'status');
        bar.style.cssText = 'position:fixed;bottom:64px;left:12px;right:12px;margin:0 auto;max-width:420px;' +
          'display:flex;align-items:center;gap:8px;padding:8px 12px;border:1px solid #475569;' +
          'background:#111827;color:#e2e8f0;font-size:13px;border-radius:8px;z-index:10002';
        document.body.appendChild(bar);
      }
      var href = './reminders.html' + (ruleId ? '?focus=' + encodeURIComponent(String(ruleId)) : '');
      bar.innerHTML =
        '<span class="rem-bar-text" style="flex:1;min-width:0">' + escHtml(t('rem_bar_applied')) + '</span>' +
        '<a class="rem-bar-edit" href="' + escHtml(href) + '" style="flex:none;color:#7dd3fc;text-decoration:none;' +
          'border:1px solid #475569;border-radius:6px;padding:4px 8px;font-size:12px">' + escHtml(t('rem_edit_rule')) + '</a>' +
        '<button type="button" class="rem-bar-ok" style="flex:none;background:transparent;border:1px solid #475569;' +
          'border-radius:6px;padding:4px 8px;color:#e2e8f0;font-size:12px;cursor:pointer">' + escHtml(t('rem_bar_ok')) + '</button>';
      bar.style.display = 'flex';
      bar.hidden = false;
    } catch (e) { /* no body yet — the bar is best-effort */ }
  }
  document.addEventListener('click', function (e) {
    var okBtn = e.target && e.target.closest ? e.target.closest('.rem-bar-ok') : null;
    if (okBtn) { e.preventDefault(); hideRuleBar(); }
  });

  // ---- state ----
  // rulesByKey: "placeId|oppId" -> rule object (oppId '' = a place-level
  // any-subject rule). CL-UX-03: the key is EXACT. A subject rule is never
  // aliased onto its place's any-subject key (that aliasing is what lit every
  // subject row of a spot from one subject rule), and a rule with no place id
  // is never indexed at all — it used to collide on the shared '|' key.
  var state = { rules: {}, ccRules: [], orphans: [], loaded: false, signedIn: null, busy: {} };

  function ruleKey(placeId, oppId) { return String(placeId || '') + '|' + String(oppId || ''); }

  // Exact-key lookup. placeId is mandatory: a mount with no place id, or a rule
  // stored without one, resolves to null instead of matching a shared key.
  function ruleFor(map, placeId, oppId) {
    var place = placeId == null ? '' : String(placeId);
    if (!place) return null;
    return (map || {})[ruleKey(place, oppId || '')] || null;
  }

  // CL-UX-03: custom-conditions rules (private points) carry opportunity_id
  // NULL by contract, so they must never share the place-level key — they are
  // matched by their own serialized conditions instead.
  function ccSig(cc) { try { return JSON.stringify(cc || null); } catch (e) { return null; } }

  function reindex(rules) {
    var map = {};
    state.ccRules = [];
    state.orphans = [];
    (rules || []).forEach(function (r) {
      if (!r || !r.id) return;
      var place = r.place_id == null ? '' : String(r.place_id);
      // A rule that addresses no place can light nothing; it is parked for the
      // ops repair (ops/notify_rules_repair.py) instead of being rendered.
      if (!place) { state.orphans.push(r); return; }
      if (r.custom_conditions) { state.ccRules.push(r); return; }
      var k = ruleKey(place, r.opportunity_id || '');
      if (!map[k]) map[k] = r; // GET is created_at DESC — newest rule wins
    });
    return map;
  }

  // CL-API-07: a 429/5xx on the rules endpoint is transient — the current
  // rules stay rendered and a backoff retry re-pulls later; only 401 clears
  // the signed-in state.
  var rulesRetryTimer = null, rulesRetryAttempt = 0;
  function scheduleRulesRetry() {
    if (rulesRetryAttempt >= 3) return;
    var delay = 1000 * Math.pow(2, rulesRetryAttempt++);
    if (rulesRetryTimer) clearTimeout(rulesRetryTimer);
    rulesRetryTimer = setTimeout(function () { rulesRetryAttempt = 0; refresh(false); }, delay);
  }
  function fetchRules() {
    return fetch(RULES_ENDPOINT, { headers: { Accept: 'application/json' } }).then(function (r) {
      if (r.status === 401) { state.signedIn = false; state.rules = {}; state.loaded = true; return null; }
      if (r.status === 429 || r.status >= 500) { scheduleRulesRetry(); return state.rules; }
      if (!r.ok) throw new Error('HTTP ' + r.status);
      state.signedIn = true;
      rulesRetryAttempt = 0;
      return r.json();
    }).then(function (body) {
      if (body) { state.rules = reindex(body.rules); state.loaded = true; legacyChecked = false; }
      return state.rules;
    });
  }

  // CL-UI-61: the session check is throttled — one /auth/me call per window
  // (boot, card clicks, tab returns reuse the same in-flight/cached answer
  // instead of hammering the endpoint). force=true bypasses the window
  // (e.g. the chaselights:auth event after a login in another surface).
  var ME_THROTTLE_MS = 30000;
  var mePromise = null, meAt = 0;
  function checkSignedIn(force) {
    var now = Date.now();
    if (!force && mePromise && now - meAt < ME_THROTTLE_MS) return mePromise;
    meAt = now;
    mePromise = fetch(ME_ENDPOINT, { headers: { Accept: 'application/json' } }).then(function (r) {
      // CL-API-07: 429/5xx/network failure is transient — keep the current
      // signedIn state (never flip to signed-out); only 401 decides it.
      if (r.status === 401) state.signedIn = false;
      else if (r.ok) state.signedIn = true;
      return state.signedIn;
    }).catch(function () {
      return state.signedIn === true;
    });
    return mePromise;
  }

  // ---- custom-conditions mode (CL-APP-09 patch-4): a bell that carries a
  // data-rem-cc payload (private-point subject rows ride it) creates a
  // CUSTOM-mode rule — the worker's cron judges the rule's own conditions
  // against the place's stored hourly grid (v1:evals:custom:<id>), so a
  // private-point reminder is REAL, never a dead rule. Mutually exclusive
  // with the subject mode (opportunityId), same as the worker validates.
  function ccOf(btn) {
    var raw = btn.getAttribute('data-rem-cc');
    if (!raw) return null;
    try { var v = JSON.parse(decodeURIComponent(raw)); return (v && typeof v === 'object' && !Array.isArray(v)) ? v : null; }
    catch (e) { return null; }
  }

  function createRule(placeId, oppId, cc) {
    // tz rides along so the server resolves the inherited send_time against
    // the user's own timezone; no schedule fields here (inherit the default).
    var body = cc
      ? { placeId: placeId, channel: 'push', minAdvanceHours: 24, tz: browserTz(), customConditions: cc }
      : { placeId: placeId, opportunityId: oppId || undefined, channel: 'push', minAdvanceHours: 24, tz: browserTz() };
    return fetch(RULES_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }); });
  }

  function deleteRule(ruleId) {
    return fetch(RULES_ENDPOINT + '/' + encodeURIComponent(ruleId), { method: 'DELETE' })
      .then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }); });
  }

  // CL-UI-61 login gate: rules are fetched only after /auth/me says signed-in.
  // Signed-out visitors never hit the rules endpoint (their buttons keep the
  // plain label; the click guard shows the login toast).
  function refresh(force) {
    return checkSignedIn(force).then(function (signed) {
      if (!signed) { state.rules = {}; state.loaded = true; enhance(); return state.rules; }
      return fetchRules().then(enhance).catch(function () { enhance(); });
    });
  }

  // ---- DOM ----
  function placeOf(btn) { return btn.getAttribute('data-rem-place') || ''; }
  function oppOf(btn) { return btn.getAttribute('data-rem-opp') || ''; }
  function isBulk(btn) { return btn.getAttribute('data-rem-bulk') === '1'; }

  // Every subject mount of ONE place. 「全部題材」 is "on" only when every one of
  // these has its own rule — it never has a rule of its own, so it can only
  // auto-light from the individual subscriptions (owner ruling).
  function subjectMountsOf(place) {
    var out = [], seen = {};
    if (!place) return out;
    var btns = document.querySelectorAll('.cl-rem-btn[data-rem-opp]');
    for (var i = 0; i < btns.length; i++) {
      if (placeOf(btns[i]) !== place) continue;
      var opp = oppOf(btns[i]);
      if (opp && !seen[opp]) { seen[opp] = 1; out.push(opp); }
    }
    return out;
  }

  // 'off' | 'partial' | 'on' | 'none' (no subject mounts on this spot's card).
  // CL-UX-04: a place-level rule (opportunity_id null) covers EVERY subject of
  // the spot by construction, so it counts as all-subjects — 全部題材 reads on.
  // It never lights a subject ROW (those match their own key only); it is only
  // the bulk aggregate that has to account for it.
  function bulkState(place) {
    var subs = subjectMountsOf(place), on = 0;
    if (!subs.length) return 'none';
    if (state.rules[ruleKey(place, '')]) return 'on';
    for (var i = 0; i < subs.length; i++) if (state.rules[ruleKey(place, subs[i])]) on++;
    return on === 0 ? 'off' : (on === subs.length ? 'on' : 'partial');
  }

  // CL-UX-04: legacy place-level rules (created before CL-UX-03 on a spot that
  // HAS subject rows) are the pollution the owner keeps hitting. They are NOT
  // deleted here — the account owns that data — but they are surfaced once,
  // with the ops repair path, so the owner can purge them deliberately.
  var legacyNoticed = false;
  function legacyPlaceRules() {
    var out = [];
    for (var k in state.rules) {
      if (!Object.prototype.hasOwnProperty.call(state.rules, k)) continue;
      var bar = k.indexOf('|');
      if (bar < 0) continue;
      var place = k.slice(0, bar);
      if (k.slice(bar + 1)) continue;            // a subject rule — legitimate
      if (!place) continue;                      // orphan, parked by reindex()
      if (!subjectMountsOf(place).length) continue; // a real spot-wide card
      out.push(state.rules[k]);
    }
    return out;
  }
  function flagLegacyPlaceRules() {
    var bad = legacyPlaceRules();
    if (!bad.length) return bad;
    var ids = bad.map(function (r) { return r && r.id; }).join(',');
    try {
      console.warn('[chaselights] legacy place-level notify rule(s) on spots with subject rows: ' + ids +
        ' — they can only light the spot bell now; purge with: python ops/notify_rules_repair.py --base <site> --cookie "cl_at=<session>" --legacy-place-level --apply');
    } catch (e) { /* console unavailable — the notice below still fires */ }
    if (!legacyNoticed) { legacyNoticed = true; showNotice('rem_legacy_rule'); }
    return bad;
  }

  // The rule that owns ONE button. Per-subject rows match their own
  // opportunity_id ONLY (a place-level rule never covers a subject row); a
  // genuinely place-level mount (no data-rem-opp, not bulk) matches the
  // any-subject rule; custom-conditions mounts match by their own conditions.
  function ruleForButton(btn) {
    var place = placeOf(btn), opp = oppOf(btn);
    if (!place) return null;         // unaddressable mount — never lit
    if (isBulk(btn)) return null;    // bulk = the N subject rules, nothing else
    var cc = ccOf(btn);
    if (cc) {
      var sig = ccSig(cc);
      for (var i = 0; i < state.ccRules.length; i++) {
        var r = state.ccRules[i];
        if (String(r.place_id) === place && ccSig(r.custom_conditions) === sig) return r;
      }
      return null;
    }
    if (opp) return ruleFor(state.rules, place, opp);
    return ruleFor(state.rules, place, '');
  }

  function countForPlace(place) {
    var n = 0;
    for (var k in state.rules) if (Object.prototype.hasOwnProperty.call(state.rules, k) && k.indexOf(place + '|') === 0) n++;
    for (var i = 0; i < state.ccRules.length; i++) if (String(state.ccRules[i].place_id) === place) n++;
    return n;
  }

  function applyToButton(btn) {
    var place = placeOf(btn), opp = oppOf(btn);
    var added = false;
    if (place) {
      if (isBulk(btn)) {
        var st = bulkState(place);
        added = st === 'on';
        btn.setAttribute('data-rem-bulk-state', st);
      } else {
        added = !!ruleForButton(btn);
      }
    }
    // CL-UI-69 compact mode: per-subject-row bells render the icon only
    // (owner ruling — 🔔 toggle, ★ stays favorites-only; the app.css
    // .cl-rem-compact rules make hollow=off, filled/highlight=on).
    var compact = btn.getAttribute('data-rem-compact') === '1';
    btn.classList.toggle('cl-rem-on', added);
    btn.textContent = compact ? '🔔' : (added ? t('rem_added') : t('rem_add'));
    btn.setAttribute('aria-label', added ? t('rem_added_aria') : t('rem_add_aria'));
    btn.setAttribute('aria-pressed', added ? 'true' : 'false');
    var busyKey = isBulk(btn) ? ruleKey(place, '*') : ruleKey(place, opp);
    if (state.busy[busyKey]) btn.setAttribute('data-rem-busy', '1');
    else btn.removeAttribute('data-rem-busy');
  }

  // CL-UX-03: the spot-level bell on a card used to look identical (bright
  // yellow) whether or not the spot had a reminder, so one subscription read as
  // "every place is set". The trigger now carries ITS OWN spot's state, derived
  // from that spot's rules only — a rule for another place can never light it.
  function syncTriggers() {
    var wraps = document.querySelectorAll('.cl-bell-wrap');
    for (var i = 0; i < wraps.length; i++) {
      var trig = wraps[i].querySelector('[data-rem-menu-trigger]');
      if (!trig) continue;
      var mounts = wraps[i].querySelectorAll('.cl-rem-btn[data-rem-place]');
      var place = mounts.length ? placeOf(mounts[0]) : '';
      var any = false;
      if (place) {
        for (var j = 0; j < mounts.length && !any; j++) if (ruleForButton(mounts[j])) any = true;
        if (!any) any = !!state.rules[ruleKey(place, '')];
      }
      trig.classList.toggle('cl-bell-on', any);
      trig.setAttribute('aria-pressed', any ? 'true' : 'false');
      trig.setAttribute('data-rem-count', String(place ? countForPlace(place) : 0));
    }
  }

  function enhance() {
    var btns = document.querySelectorAll('.cl-rem-btn');
    for (var i = 0; i < btns.length; i++) applyToButton(btns[i]);
    syncTriggers();
    checkLegacy();
  }

  // CL-UX-04: the legacy-rule scan needs BOTH the rule payload and the rendered
  // mounts; whichever arrives last triggers it (re-armed on every rules load).
  var legacyChecked = false;
  function checkLegacy() {
    if (legacyChecked || !state.loaded) return;
    // The unit harnesses stub `document` minimally — never let the scan throw
    // (a stray rejection would take the whole shared suite down with it).
    var hasMounts = false;
    try {
      hasMounts = typeof document.querySelector === 'function' &&
        !!document.querySelector('.cl-rem-btn[data-rem-opp]');
    } catch (e) { hasMounts = false; }
    if (!hasMounts) return;
    legacyChecked = true;
    try { flagLegacyPlaceRules(); } catch (e) { /* surfacing is best-effort */ }
  }

  // CL-UX-03: 「全部題材」 — the ONLY bulk control: every subject of THIS spot on,
  // or all of them off. It writes/removes the individual opportunity rules (no
  // place-level rule is ever created from a card).
  function toggleBulk(place, btn) {
    var subs = subjectMountsOf(place);
    var busyKey = ruleKey(place, '*');
    if (!place || !subs.length || state.busy[busyKey]) return;
    if (state.signedIn === false) { showNotice('rem_login'); return; }
    var st = bulkState(place);
    state.busy[busyKey] = true;
    if (btn) btn.setAttribute('data-rem-busy', '1');
    var work;
    if (st === 'on') {
      var doomed = [];
      subs.forEach(function (o) { var r = state.rules[ruleKey(place, o)]; if (r) doomed.push(r); });
      // CL-UX-04: a legacy place-level rule makes 全部題材 read "on", so turning
      // bulk off has to remove it too or the spot would stay subscribed. This is
      // the user's own toggle, never a silent purge of their data.
      var legacy = state.rules[ruleKey(place, '')];
      if (legacy) doomed.push(legacy);
      work = doomed.reduce(function (p, r) {
        return p.then(function (out) {
          if (out && out.status >= 400) return out;
          return deleteRule(r.id);
        });
      }, Promise.resolve(null));
    } else {
      var missing = subs.filter(function (o) { return !state.rules[ruleKey(place, o)]; });
      work = missing.reduce(function (p, o) {
        return p.then(function (out) {
          // 401 = signed out, 402/403 = plan limit: stop instead of a half add.
          if (out && (out.status === 401 || out.status === 402 || out.status === 403)) return out;
          return createRule(place, o, null);
        });
      }, Promise.resolve(null));
    }
    work.then(function (res) {
      if (res && res.status === 401) { state.signedIn = false; showNotice('rem_login'); return; }
      if (res && (res.status === 402 || res.status === 403)) { showNotice('rem_limit'); return; }
      if (res && (!res.body || res.body.ok !== true)) { showNotice('rem_err'); return; }
      showNotice(st === 'on' ? 'rem_removed' : 'rem_saved');
      return refresh();
    }).catch(function () {
      showNotice('rem_err');
    }).then(function () {
      delete state.busy[busyKey];
      enhance();
    });
  }

  function onCardClick(placeId, oppId, btn) {
    // Login guard first: a signed-out visitor never writes (and a null button —
    // the programmatic/test path — is still handled).
    if (state.signedIn === false) { showNotice('rem_login'); return; }
    var place = btn ? placeOf(btn) : String(placeId || '');
    var opp = btn ? oppOf(btn) : String(oppId || '');
    // CL-UX-03: a mount with no place id would post an unaddressable rule —
    // refuse instead of writing one that can never be matched back.
    if (!place) { showNotice('rem_err'); return; }
    if (btn && isBulk(btn)) { toggleBulk(place, btn); return; }
    var key = ruleKey(place, opp);
    if (state.busy[key]) return;
    var rule = btn ? ruleForButton(btn) : ruleFor(state.rules, place, opp);
    state.busy[key] = true;
    if (btn) btn.setAttribute('data-rem-busy', '1');
    var work = rule ? deleteRule(rule.id) : createRule(place, opp, btn ? ccOf(btn) : null);
    work.then(function (res) {
      if (res && res.status === 401) { state.signedIn = false; showNotice('rem_login'); return; }
      if (res && (res.status === 402 || res.status === 403)) { showNotice('rem_limit'); return; }
      if (!res || !res.body || res.body.ok !== true) { showNotice('rem_err'); return; }
      showNotice(rule ? 'rem_removed' : 'rem_saved');
      if (rule) {
        hideRuleBar();
      } else {
        // One-tap add: the rule now runs on the user's default schedule, so
        // offer the shortcut into its per-rule override panel.
        var created = res.body && res.body.rule;
        showRuleBar(created ? created.id : null);
      }
      return refresh();
    }).catch(function () {
      showNotice('rem_err');
    }).then(function () {
      delete state.busy[key];
      enhance();
    });
  }

  document.addEventListener('click', function (e) {
    var btn = e.target && e.target.closest ? e.target.closest('.cl-rem-btn') : null;
    if (!btn) return;
    e.preventDefault();
    // Signed-in state may be stale (login/logout in another tab) — the API is
    // the authority; an optimistic stale state still resolves via 401/refresh.
    if (state.signedIn === null) {
      checkSignedIn().then(function () { onCardClick(placeOf(btn), oppOf(btn), btn); });
    } else {
      onCardClick(placeOf(btn), oppOf(btn), btn);
    }
  });

  // Re-enhance buttons after every card re-render (day tabs / language / region).
  var enhanceTimer = null;
  if (typeof MutationObserver === 'function') {
    new MutationObserver(function () {
      if (enhanceTimer) clearTimeout(enhanceTimer);
      enhanceTimer = setTimeout(enhance, 50);
    }).observe(document.documentElement, { childList: true, subtree: true });
  }
  // The auth event fires after a login/logout in another surface — the cached
  // signed-in answer is stale, so force a fresh /auth/me.
  document.addEventListener('chaselights:auth', function () { refresh(true); });
  window.addEventListener('pageshow', function () { refresh(); });

  function boot() {
    refresh();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  // Exposed for reminders-page.js and tests.
  window.ChaseLightsReminders = {
    enhance: enhance,
    refresh: refresh,
    state: state,
    ruleKey: ruleKey,
    ruleFor: ruleFor,
    ruleForButton: ruleForButton,
    reindex: reindex,
    subjectMountsOf: subjectMountsOf,
    bulkState: bulkState,
    legacyPlaceRules: legacyPlaceRules,
    flagLegacyPlaceRules: flagLegacyPlaceRules,
    toggleBulk: toggleBulk,
    syncTriggers: syncTriggers,
    t: t,
    lang: lang,
    showRuleBar: showRuleBar,
    hideRuleBar: hideRuleBar,
    browserTz: browserTz,
    _internals: { fetchRules: fetchRules, checkSignedIn: checkSignedIn, createRule: createRule, deleteRule: deleteRule, onCardClick: onCardClick }
  };
})();
