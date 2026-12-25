// Studio: takes under a track, and cutting one performance together from them (comping). Part of the window's scripts (index.html loads them in order; they share one global scope).
// A track's takes are kept in ST.proj.comps, one entry per track: {id, lane, open, hide: [take names not wanted here],
// takes: [{id, n (its number), take, voice, off, lo, hi}]}. off: the take's file time at the song's start (file time =
// song time + off); lo and hi: the stretch of the song it covers. A loop recording gives one take per time round, all
// in the same file. What's heard is always the track's clips (ST.proj.layers): using part of a take cuts the clips
// under that stretch and puts a clip of the take there (takeUse), with a short crossfade at each cut. So a clip that
// was moved, trimmed, tuned or made louder stays as it was everywhere else. Under the track each take has a row with
// its waveform, the parts in use lit up: click a part to use the take there, drag across it for just that stretch.
const XF = 0.015;  // seconds each side of a cut that both clips play: one fades out over it all while the other fades in
const compsOf = key => (ST.proj.comps || []).filter(c => c.lane === key);
const takesOf = key => compsOf(key)[0] || null;
const takeInfo = name => ST.d.takes.find(t => t.name === name);
const isSung = l => !l.stereo;  // recorded takes only: an audio file brought in stays as it is
const clipEnd = l => l.at + (l.trim_end ?? ST.bufs[l.voice]?.duration ?? takeInfo(l.take)?.duration ?? 0) - (l.trim_start || 0);
const clipOff = l => (l.trim_start || 0) - l.at;
const takeName = tk => takeInfo(tk.take)?.label || `${tr('Take')} ${tk.n}`;
// which take a clip on the track is, when it has several
const clipTake = l => { const c = takesOf(l.lane), tk = c?.takes.length > 1 && c.takes.find(t => t.id === l.tk); return tk ? ' · ' + esc(takeName(tk)) : ''; };
const newId = () => Math.random().toString(36).slice(2, 10);

function takesFor(key) {  // the track's takes entry, made when it has none
  const c = takesOf(key); if (c) return c;
  const n = { id: 'C' + newId(), lane: key, takes: [] };
  (ST.proj.comps ||= []).push(n);
  return n;
}
function takeAdd(c, x) {
  const tk = { id: 'T' + newId(), n: 1 + Math.max(0, ...c.takes.map(t => t.n)), ...x };
  c.takes.push(tk);
  return tk;
}
// a recorded take as it was sung: where it starts in the song and in its file
function takeRow(c, t) {
  const o = Math.min(1, +t.offset || 0), at = t.start || 0;
  return takeAdd(c, { take: t.name, voice: t.voice, off: o - at, lo: at, hi: at + Math.max(0.1, (t.duration || 0) - o) });
}
// every recorded clip of the track belongs to one of its takes (clips from before, pasted or moved ones: a take of their own)
function takesTidy(key) {
  const clips = laneOf(key).filter(isSung); if (!clips.length && !takesOf(key)) return null;
  const c = takesFor(key);
  for (const l of clips) {
    if (c.takes.some(t => t.id === l.tk && t.take === l.take)) continue;
    const off = clipOff(l), same = c.takes.find(t => t.take === l.take && Math.abs(t.off - off) < 0.002 && t.lo < clipEnd(l) && t.hi > l.at);
    const d = takeInfo(l.take)?.duration || clipEnd(l) + off;
    l.tk = (same || takeAdd(c, { take: l.take, voice: l.voice, off, lo: Math.max(0, -off), hi: Math.max(clipEnd(l), d - off) })).id;
  }
  for (const t of c.takes) {  // a take whose clips were all moved together: its row moves with them
    const offs = clips.filter(l => l.tk === t.id).map(clipOff);
    if (offs.length && Math.abs(offs[0] - t.off) > 0.002 && offs.every(o => Math.abs(o - offs[0]) < 0.002)) { const d = t.off - offs[0]; t.lo += d; t.hi += d; t.off = offs[0]; }
  }
  return c;
}
// projects kept the takes of a loop recording as passes of one file, and rebuilt the clips from picks: turned into takes
function takesUpgrade() {
  const old = (ST.proj.comps || []).filter(c => c.passes);
  ST.proj.comps = (ST.proj.comps || []).filter(c => !c.passes && laneObj(c.lane));
  for (const o of old) {
    if (!laneObj(o.lane)) continue;
    const c = takesFor(o.lane), ids = o.passes.map(f => takeAdd(c, { take: o.take, voice: o.voice, off: f - o.a, lo: o.a, hi: o.b }).id);
    ST.proj.layers.filter(l => l.group === o.id).forEach(l => { l.tk = ids[l.pass ?? 0]; });
  }
  ST.proj.layers.forEach(l => { delete l.group; delete l.pass; });
  const have = new Set(ST.d.takes.map(t => t.name));  // takes deleted since
  ST.proj.comps.forEach(c => { c.takes = c.takes.filter(t => have.has(t.take)); });
}
// opening the Studio: the song's other recordings (karaoke player, earlier sessions) wait under the main voice's track
function takesOpen() {
  takesUpgrade();
  ST.proj.lanes.filter(ln => !ln.inst).forEach(ln => takesTidy(ln.key));
  const main = ST.proj.lanes.find(ln => !ln.inst && laneOf(ln.key).some(isSung)); if (!main) return;
  const c = takesFor(main.key), used = new Set([...ST.proj.layers.map(l => l.take), ...ST.proj.comps.flatMap(x => x.takes.map(t => t.take)), ...(c.hide || [])]);
  const first = c.takes.length < 2;
  takesFree(used).filter(t => (t.key || 0) === (ST.proj.key || 0)).forEach(t => takeRow(c, t));
  if (first) c.takes.sort((a, b) => (takeInfo(a.take)?.created || 0) - (takeInfo(b.take)?.created || 0)).forEach((t, i) => { t.n = i + 1; });  // Take 1: the first recorded
}
const takesFree = used => ST.d.takes.filter(t => !used.has(t.name) && t.kind !== 'import').sort((a, b) => a.created - b.created);
// "Add a take under this track…": the recordings that aren't under it yet
function takeMenu(key, anchor) {
  const free = takesFree(new Set((takesOf(key)?.takes || []).map(t => t.take)));
  if (!free.length) return toast(tr('Every recording of this song is already under this track.'));
  menu(anchor, free.map(t => ({ icon: 'record', label: `${esc(t.label || new Date(t.created * 1000).toLocaleString(uiLocale()))} · ${fmtTime(t.duration || 0)}`, run: async () => {
    snapshot();
    const c = takesFor(key); takeRow(c, t); c.open = true;
    if (c.hide) c.hide = c.hide.filter(n => n !== t.name);
    drawStudio(); saveProject(); await loadBuffers(); compScore(key);
  } })));
}

// ---------- using part of a take ----------
// take tk from t1 to t2 on its track: the recorded clips there are cut around it. The caller takes the undo snapshot.
function takePlace(key, tk, t1, t2) {
  t1 = Math.max(t1, tk.lo); t2 = Math.min(t2, tk.hi);
  if (t2 - t1 < 0.05) return false;
  const near = 0.05, out = [], ln = laneObj(key);  // near: what's left of a clip is kept from this length on
  const own = laneOf(key).find(l => l.tk === tk.id);
  let tune = own?.tune, L = null, R = null;
  for (const l of ST.proj.layers) {
    const a = l.at, b = clipEnd(l);
    if (l.lane !== key || !isSung(l) || b < t1 - 0.005 || a > t2 + 0.005) { out.push(l); continue; }
    tune ||= l.tune && { amt: l.tune.amt, speed: l.tune.speed };
    const off = clipOff(l), left = a < t1 - near, right = b > t2 + near;
    if (left) {
      const p = right ? { ...l, id: newId() } : l;
      Object.assign(p, { trim_end: t1 + off, fade_out: XF }); out.push(p); L = p;
    }
    if (right) { Object.assign(l, { at: t2, trim_start: t2 + off, fade_in: XF }); out.push(l); R = l; }
  }
  const base = own || {};
  const n = { id: newId(), take: tk.take, voice: tk.voice, tk: tk.id, name: ln?.name || tr('Takes'), lane: key, at: t1, trim_start: t1 + tk.off, trim_end: t2 + tk.off, fade_in: XF, fade_out: XF };
  if (base.cgain) n.cgain = base.cgain;
  if (tune) n.tune = { ...tune };
  for (const k of LANE_KEYS) n[k] = ln?.[k];
  // the same take right before or after: one clip again
  const same = l => l && l.tk === tk.id && Math.abs(clipOff(l) - tk.off) < 0.002 && (l.cgain || 0) === (n.cgain || 0);
  const drop = new Set();
  if (same(L)) { Object.assign(n, { at: L.at, trim_start: L.trim_start, fade_in: L.fade_in || 0 }); drop.add(L); L = null; } else if (L) xfade(L, n, t1);
  if (same(R)) { Object.assign(n, { trim_end: R.trim_end ?? clipEnd(R) + tk.off, fade_out: R.fade_out || 0 }); drop.add(R); R = null; } else if (R) xfade(n, R, t2);
  ST.proj.layers = [...out.filter(l => !drop.has(l)), n];
  ST.selClip = null;
  return true;
}
// clips a and b meet at song time t: each plays a little past it, one fading out as the other fades in
function xfade(a, b, t) {
  const fa = ST.bufs[a.voice]?.duration ?? takeInfo(a.take)?.duration ?? 1e9, x = Math.max(0, Math.min(XF, fa - (t + clipOff(a)))), y = Math.max(0, Math.min(XF, t + clipOff(b), t));
  const oa = clipOff(a), ob = clipOff(b);
  a.trim_end = t + x + oa; a.fade_out = x + y;
  b.at = t - y; b.trim_start = t - y + ob; b.fade_in = x + y;
}
// a cut goes to the quietest moment near where it was asked for (a breath, a gap between two words), judged on both takes
function quietNear(key, tk, t) {
  const pks = [[ST.peaks[tk.voice], tk.off], ...laneOf(key).filter(l => isSung(l) && l.at < t && clipEnd(l) > t && l.tk !== tk.id).map(l => [ST.peaks[l.voice], clipOff(l)])].filter(([p]) => p);
  let best = t, low = Infinity;
  for (let d = -0.08; d <= 0.0801; d += PEAK) {
    let v = Math.abs(d) * 0.02;  // equally quiet: the nearest
    for (const [p, off] of pks) for (let k = -2; k <= 2; k++) v += p[Math.round((t + d + off) / PEAK) + k] || 0;
    if (v < low) { low = v; best = t + d; }
  }
  return Math.max(tk.lo, Math.min(tk.hi, best));
}
// the stretch of the track under song time t that one clip fills (or the silence between two)
function partAt(key, t) {
  let lo = 0, hi = 1e9;
  const cs = laneOf(key).filter(isSung).map(l => [l.at + (l.fade_in <= 2 * XF + 1e-3 ? (l.fade_in || 0) / 2 : 0), clipEnd(l) - (l.fade_out <= 2 * XF + 1e-3 ? (l.fade_out || 0) / 2 : 0)]);
  const on = cs.filter(([a, b]) => a <= t && t < b).pop(); if (on) return on;
  for (const [a, b] of cs) { if (b <= t) lo = Math.max(lo, b); if (a > t) hi = Math.min(hi, a); }
  return [lo, hi];
}
async function takeUse(key, tk, t1, t2) {
  t1 = Math.max(t1, tk.lo); t2 = Math.min(t2, tk.hi);
  if (t2 - t1 < 0.05 || laneOf(key).some(l => l.tk === tk.id && Math.abs(clipOff(l) - tk.off) < 0.002 && l.at <= t1 + 0.05 && clipEnd(l) >= t2 - 0.05)) return;  // it's the one in use there
  snapshot();
  takePlace(key, tk, t1, t2);
  drawStudio(); studioRefresh();
  if (!ST.bufs[tk.voice]) { await loadBuffers(); studioRefresh(); }  // a take whose sound wasn't kept in memory
}
// a take taken off the track: where it was in use, the latest other take that covers the place fills in
function takeDrop(key, tk) {
  const c = takesOf(key); if (!c || c.takes.length < 2) return;
  snapshot();
  const spans = laneOf(key).filter(l => l.tk === tk.id).map(l => [l.at, clipEnd(l)]), rest = c.takes.filter(t => t !== tk).reverse();
  for (const [a, b] of spans) {
    const f = rest.find(t => t.lo <= a + 0.05 && t.hi >= b - 0.05) || rest.find(t => Math.min(t.hi, b) - Math.max(t.lo, a) > 0.3);
    if (f) takePlace(key, f, a, b);
  }
  ST.proj.layers = ST.proj.layers.filter(l => !(l.lane === key && l.tk === tk.id));
  c.takes = c.takes.filter(t => t !== tk);
  if (!c.takes.some(t => t.take === tk.take)) (c.hide ||= []).push(tk.take);
  ST.selClip = null;
  drawStudio(); studioRefresh();
}

// ---------- recording ----------
// a new take into a track: its place in the song from `from` on is heard, the takes before it wait underneath
async function takeRecorded(t, from, laneKey) {
  const c = takesTidy(laneKey) || takesFor(laneKey);
  snapshot();
  const tk = takeRow(c, t); tk.lo = Math.max(tk.lo, from); c.open = true;
  takePlace(laneKey, tk, tk.lo, tk.hi);
  drawStudio(); saveProject();
  await loadBuffers(); compScore(laneKey);
  toast(c.takes.length > 1 ? tr('The new take is used. The others are under the track: click a part of one to use it there.') : tr('Take added.'));
}
// after a loop recording: each time round as a take of the track it went into (the last round is used)
async function compFromTake(t, r, laneKey) {
  const { a, b, passes } = r.loop, L = b - a, o = Math.min(1, +t.offset || 0);
  const f0 = a - (t.start || 0) + o;  // the take's file time where the loop starts, first time round
  const fs = passes.map(p => f0 + (p - passes[0])).filter(f => f >= 0 && f + L <= (t.duration || 1e9) + 0.05);
  if (!fs.length) return false;
  snapshot();
  const ln = (laneKey && laneObj(laneKey)) || newLane(tr('Takes')), c = takesTidy(ln.key) || takesFor(ln.key);
  const tks = fs.map(f => takeAdd(c, { take: t.name, voice: t.voice, off: f - a, lo: a, hi: b }));
  c.open = true;
  takePlace(ln.key, tks[tks.length - 1], a, b);
  drawStudio(); saveProject();
  await loadBuffers();
  compScore(ln.key);
  toast(tr('{n} takes kept. Under the track, click a part of a take to use it there.').replace('{n}', fs.length));
  return true;
}

// ---------- drawing: a row per take under the track, when they're open ----------
const TAKE_H = 38;
const takesShown = key => { const c = takesOf(key); return c && c.takes.length > 1 && c.open !== false ? c.takes : []; };
function compHeads(key) {
  return takesShown(key).map(tk => {
    const sc = ST.compScores?.[tk.id], on = laneOf(key).some(l => l.tk === tk.id);
    return `<div class="st-take-h ${on ? 'on' : ''}" data-lane="${esc(key)}" data-tk="${tk.id}" style="height:${TAKE_H}px;--c:${laneObj(key)?.color}">
      <span class="st-take-n" title="${esc(takeName(tk))}">${esc(takeName(tk))}</span>${sc != null ? `<span class="faint mono" title="${tr('Notes of the melody hit')}">${sc}%</span>` : ''}
      <span class="spacer"></span>
      <button class="st-btn wide" data-use title="${tr('Use this take everywhere it was sung')}">${tr('All')}</button>
      <button class="st-btn" data-drop title="${tr('Remove this take')}">✕</button></div>`;
  }).join('');
}
function compRows(key) {
  const clips = laneOf(key).filter(isSung);
  return takesShown(key).map(tk => {
    const x = t => (t * ST.pps).toFixed(1), cut = (a, b) => [Math.max(a, tk.lo), Math.min(b, tk.hi)];
    const on = clips.filter(l => l.tk === tk.id).map(l => cut(l.at, clipEnd(l))).filter(([a, b]) => b > a);
    const cuts = clips.map(l => l.at + (l.fade_in <= 2 * XF + 1e-3 ? (l.fade_in || 0) / 2 : 0)).filter(t => t > tk.lo + 0.05 && t < tk.hi - 0.05);
    return `<div class="st-take-row" data-lane="${esc(key)}" data-tk="${tk.id}" style="height:${TAKE_H}px;--c:${laneObj(key)?.color}">
      <div class="st-take" style="left:${x(tk.lo)}px;width:${x(tk.hi - tk.lo)}px" title="${tr('Click a part to use this take there; drag across for just that stretch')}"><canvas></canvas>
        ${on.map(([a, b]) => `<i class="st-take-on" style="left:${x(a - tk.lo)}px;width:${x(b - a)}px"></i>`).join('')}
        ${cuts.map(t => `<i class="st-take-cut" style="left:${x(t - tk.lo)}px"></i>`).join('')}</div></div>`;
  }).join('');
}
// the part of a take's waveform around what's on screen (a whole song zoomed in is wider than a canvas can be)
function compWave(row, keep) {
  const tk = takesOf(row.dataset.lane)?.takes.find(t => t.id === row.dataset.tk), pk = ST.peaks[tk?.voice], cv = $('canvas', row), sc = $('#st-scroll');
  if (!tk || !pk || !cv || !sc) return;
  const full = (tk.hi - tk.lo) * ST.pps, v0 = sc.scrollLeft - tk.lo * ST.pps, vw = sc.clientWidth || 1200;
  if (keep && +cv.dataset.x0 <= Math.max(0, v0) && +cv.dataset.x1 >= Math.min(full, v0 + vw)) return;
  const x0 = Math.max(0, Math.floor(v0 - vw / 2)), x1 = Math.min(full, x0 + 2 * vw), w = Math.max(1, Math.round(x1 - x0)), h = TAKE_H - 10, dpr = window.devicePixelRatio || 1;
  if (x1 <= x0) return;
  Object.assign(cv.dataset, { x0, x1 });
  cv.width = w * dpr; cv.height = h * dpr; Object.assign(cv.style, { left: x0 + 'px', width: w + 'px', height: h + 'px' });
  const g = cv.getContext('2d'); g.scale(dpr, dpr); g.fillStyle = getComputedStyle(row).color;
  const f0 = tk.lo + tk.off;
  for (let X = 0; X < w; X++) {
    const s = Math.floor((f0 + (x0 + X) / ST.pps) / PEAK), z = Math.max(s + 1, Math.floor((f0 + (x0 + X + 1) / ST.pps) / PEAK));
    let m = 0; for (let j = Math.max(0, s); j < z && j < pk.length; j++) if (pk[j] > m) m = pk[j];
    const y = Math.max(1, Math.sqrt(m) * h * 0.95); g.fillRect(X, (h - y) / 2, 1, y);
  }
}
function compWaves() { $$('#st-canvas .st-take-row').forEach(r => compWave(r, true)); }
function compBind() {
  $$('#st-canvas .st-take-row').forEach(r => compWave(r));
  const tkOf = el => takesOf(el.dataset.lane)?.takes.find(t => t.id === el.dataset.tk);
  $$('#st-heads .st-take-h').forEach(h => {
    const tk = tkOf(h), key = h.dataset.lane;
    $('[data-use]', h).onclick = () => takeUse(key, tk, tk.lo, tk.hi);
    $('[data-drop]', h).onclick = () => takeDrop(key, tk);
  });
  $$('#st-heads [data-takes]').forEach(b => b.onclick = () => {
    const key = b.closest('.st-head').dataset.lane, c = takesOf(key);
    c.open = c.open === false; drawStudio(); saveProject();
    if (c.open) compScore(key);
  });
  $$('#st-canvas .st-take').forEach(el => el.onpointerdown = e => {
    if (e.button !== 0 || ST.rec) return;
    e.stopPropagation(); e.preventDefault();
    const row = el.closest('.st-take-row'), key = row.dataset.lane, tk = tkOf(row), box = $('#st-canvas').getBoundingClientRect();
    const tAt = ev => (ev.clientX - box.left) / ST.pps, t1 = tAt(e);
    let band = null;
    const mv = ev => {
      const t2 = tAt(ev); if (!band && Math.abs(t2 - t1) * ST.pps < 5) return;
      band ||= el.appendChild(Object.assign(document.createElement('i'), { className: 'st-take-sw' }));
      const s0 = Math.max(tk.lo, Math.min(t1, t2)), s1 = Math.min(tk.hi, Math.max(t1, t2));
      Object.assign(band.style, { left: (s0 - tk.lo) * ST.pps + 'px', width: Math.max(0, s1 - s0) * ST.pps + 'px' });
    };
    const up = ev => {
      removeEventListener('pointermove', mv); removeEventListener('pointerup', up); removeEventListener('pointercancel', off);
      const t2 = tAt(ev);
      if (Math.abs(t2 - t1) * ST.pps < 5) return takeUse(key, tk, ...partAt(key, t1));  // a click: this take for the part under it
      const at = t => ev.altKey ? t : quietNear(key, tk, t);  // Alt: cut exactly there
      takeUse(key, tk, at(Math.min(t1, t2)), at(Math.max(t1, t2)));
    };
    const off = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); removeEventListener('pointercancel', off); if (band) band.hidden = true; };
    addEventListener('pointermove', mv); addEventListener('pointerup', up); addEventListener('pointercancel', off);
  });
}
// how much of the melody each take hits, shown in its row
async function compScore(key) {
  if (!melodyNotes().length) return;
  for (const tk of [...takesShown(key)]) {
    if (ST.compScores?.[tk.id] !== undefined) continue;
    const id = ST.id;
    try {
      const p = await api('take_pitch', { id, take: tk.take });
      if (S.page !== 'studio' || ST.id !== id) return;
      let want = 0, hit = 0;
      for (const n of melodyNotes()) {
        for (let t = Math.max(n[0], tk.lo); t <= Math.min(n[1], tk.hi); t += p.hop) {
          want++;
          const m = (p.frames[Math.round((t + tk.off) / p.hop)] || 0) / 10;
          if (m && Math.abs(((m - n[2]) % 12 + 18) % 12 - 6) <= 1) hit++;
        }
      }
      (ST.compScores ||= {})[tk.id] = want ? Math.round(hit / want * 100) : null;
      const h = $(`#st-heads .st-take-h[data-tk="${tk.id}"] .st-take-n`);
      if (h && want && !h.nextElementSibling?.classList.contains('mono')) h.insertAdjacentHTML('afterend', `<span class="faint mono" title="${tr('Notes of the melody hit')}">${ST.compScores[tk.id]}%</span>`);
    } catch (e) { console.log('comp score', e); }
  }
}
