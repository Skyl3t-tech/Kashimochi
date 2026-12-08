// Studio: loop recording and comping. Part of the window's scripts (index.html loads them in order; they share one global scope).
// With the loop on, recording goes round and round the loop until it's stopped; every complete time round is kept as
// a take. The takes of one loop recording are a comp (ST.proj.comps): {id, lane, take, a, b, passes: [file time of
// the loop's start in each time round], cuts: [song times], pick: [a take per part between the cuts]}. The comp's
// clips on the track are made from it (compBuild; each carries group: the comp's id, as "comp" is the compressor): each part from the take picked for it, with a short crossfade
// at each cut. Under the track (the ≡ button in its head) each take has a row: click a part of a take to use it
// there, or drag across a take to use it for just that stretch.
const XF = 0.02;  // seconds of crossfade at a cut
const compsOf = key => (ST.proj.comps || []).filter(c => c.lane === key);

// after a loop recording: its time rounds as a comp on the track it went into (the last round is used throughout)
async function compFromTake(t, r, laneKey) {
  const { a, b, passes } = r.loop, L = b - a;
  const tmpl = await api('studio_layer', { id: ST.id, take: t.name, name: tr('Take') });
  const f0 = a - tmpl.at + (tmpl.trim_start || 0);  // the take's file time where the loop starts, first time round
  const fs = passes.map(p => f0 + (p - passes[0])).filter(f => f >= 0 && f + L <= (t.duration || 1e9) + 0.05);
  if (!fs.length) return false;
  snapshot();
  const ln = (laneKey && laneObj(laneKey)) || newLane(tr('Takes'));
  const c = { id: 'C' + Date.now().toString(36), lane: ln.key, take: t.name, voice: tmpl.voice, a, b, passes: fs, cuts: [], pick: [fs.length - 1] };
  (ST.proj.comps ||= []).push(c);
  ST.compOpen = new Set([...(ST.compOpen || []), ln.key]);
  compBuild(c);
  drawStudio(); saveProject();
  await loadBuffers();
  compScore(ln.key);
  toast(tr('{n} takes kept. Under the track, click a part of a take to use it there.').replace('{n}', fs.length));
  return true;
}
// the comp's clips, made again from its takes, cuts and picks (keeping the clip volume and tuning they had)
function compBuild(c) {
  const old = ST.proj.layers.filter(l => l.group === c.id), ln = laneObj(c.lane);
  const tune = old.find(l => l.tune)?.tune, cgain = old[0]?.cgain;
  ST.proj.layers = ST.proj.layers.filter(l => l.group !== c.id);
  const ends = [c.a, ...c.cuts, c.b];
  for (let i = 0; i < c.pick.length; i++) {
    const k = c.pick[i], s0 = ends[i], s1 = ends[i + 1], first = i === 0, last = i === c.pick.length - 1;
    const x0 = first ? 0 : XF, x1 = last ? 0 : XF, f = c.passes[k] + (s0 - c.a) - x0;
    const l = { id: Math.random().toString(36).slice(2, 10), take: c.take, voice: c.voice, name: ln?.name || tr('Takes'), pass: k, group: c.id, lane: c.lane,
      at: s0 - x0, trim_start: Math.max(0, f), trim_end: f + (s1 - s0) + x0 + x1, fade_in: x0, fade_out: x1 };
    if (cgain) l.cgain = cgain;
    if (tune) l.tune = { amt: tune.amt, speed: tune.speed };
    for (const key of LANE_KEYS) l[key] = ln?.[key];
    ST.proj.layers.push(l);
  }
}
const compPickAt = (c, t) => c.pick[[c.a, ...c.cuts, c.b].findIndex((x, i, e) => i < e.length - 1 && t < e[i + 1])] ?? c.pick[c.pick.length - 1];
// take k from t1 to t2 (the whole part under t1 when t2 is null); parts next to each other with the same take merge
function compUse(c, k, t1, t2) {
  let cuts = c.cuts;
  const at = m => compPickAt(c, m);
  if (t2 == null) { const e = [c.a, ...c.cuts, c.b], i = Math.max(0, e.findIndex((x, j) => j < e.length - 1 && t1 < e[j + 1])); t1 = e[i]; t2 = e[i + 1]; }
  [t1, t2] = [Math.max(c.a, Math.min(t1, t2)), Math.min(c.b, Math.max(t1, t2))];
  if (t2 - t1 < 0.05) return;
  cuts = [...new Set([...cuts.filter(x => x < t1 - 1e-3 || x > t2 + 1e-3), t1, t2])].filter(x => x > c.a + 0.05 && x < c.b - 0.05).sort((x, y) => x - y);
  const e = [c.a, ...cuts, c.b], pick = [];
  for (let i = 0; i < e.length - 1; i++) { const m = (e[i] + e[i + 1]) / 2; pick.push(m >= t1 && m <= t2 ? k : at(m)); }
  const nc = [], np = [pick[0]];
  for (let i = 1; i < pick.length; i++) if (pick[i] !== np[np.length - 1]) { nc.push(cuts[i - 1]); np.push(pick[i]); }
  snapshot(); c.cuts = nc; c.pick = np;
  compBuild(c); drawStudio(); studioRefresh();
}
function compDropTake(c, k) {
  if (c.passes.length < 2) return;
  snapshot();
  const keep = k === c.passes.length - 1 ? k - 1 : c.passes.length - 1;  // its parts go to the last take left
  c.passes.splice(k, 1);
  c.pick = c.pick.map(p => (p === k ? keep : p) - ((p === k ? keep : p) > k ? 1 : 0));
  const e = [c.a, ...c.cuts, c.b], nc = [], np = [c.pick[0]];
  for (let i = 1; i < c.pick.length; i++) if (c.pick[i] !== np[np.length - 1]) { nc.push(e[i]); np.push(c.pick[i]); }
  c.cuts = nc; c.pick = np;
  compBuild(c); drawStudio(); studioRefresh();
}

// ---------- drawing: a row per take under the track, when it's open ----------
const TAKE_H = 38;
function compHeads(key) {
  if (!ST.compOpen?.has(key)) return '';
  return compsOf(key).map(c => c.passes.map((_, k) => {
    const sc = ST.compScores?.[c.id]?.[k];
    return `<div class="st-take-h" data-comp="${c.id}" data-k="${k}" style="height:${TAKE_H}px;--c:${laneObj(key)?.color}">
      <span class="st-take-n">${tr('Take')} ${k + 1}</span>${sc != null ? `<span class="faint mono" title="${tr('Notes of the melody hit')}">${sc}%</span>` : ''}
      <span class="spacer"></span>
      <button class="st-btn" data-use title="${tr('Use this take all through the loop')}">${tr('All')}</button>
      ${c.passes.length > 1 ? `<button class="st-btn" data-drop title="${tr('Remove this take')}">✕</button>` : ''}</div>`;
  }).join('')).join('');
}
function compRows(key) {
  if (!ST.compOpen?.has(key)) return '';
  return compsOf(key).map(c => {
    const e = [c.a, ...c.cuts, c.b], x = t => (t * ST.pps).toFixed(1);
    return c.passes.map((_, k) => `<div class="st-take-row" data-comp="${c.id}" data-k="${k}" style="height:${TAKE_H}px;--c:${laneObj(key)?.color}">
      <div class="st-take" style="left:${x(c.a)}px;width:${((c.b - c.a) * ST.pps).toFixed(1)}px"><canvas></canvas>
        ${c.pick.map((p, i) => p === k ? `<i class="st-take-on" style="left:${((e[i] - c.a) * ST.pps).toFixed(1)}px;width:${((e[i + 1] - e[i]) * ST.pps).toFixed(1)}px"></i>` : '').join('')}
        ${c.cuts.map(t => `<i class="st-take-cut" style="left:${((t - c.a) * ST.pps).toFixed(1)}px"></i>`).join('')}</div></div>`).join('');
  }).join('');
}
function compWave(row) {
  const c = (ST.proj.comps || []).find(x => x.id === row.dataset.comp), k = +row.dataset.k, pk = ST.peaks[c?.voice];
  const cv = $('canvas', row); if (!c || !pk || !cv) return;
  const w = Math.max(1, Math.min(4000, Math.round((c.b - c.a) * ST.pps))), h = TAKE_H - 10, dpr = window.devicePixelRatio || 1;
  cv.width = w * dpr; cv.height = h * dpr; Object.assign(cv.style, { width: (c.b - c.a) * ST.pps + 'px', height: h + 'px' });
  const g = cv.getContext('2d'); g.scale(dpr, dpr); g.fillStyle = getComputedStyle(row).color;
  const f0 = c.passes[k], per = (c.b - c.a) / w;
  for (let X = 0; X < w; X++) {
    const s = Math.floor((f0 + X * per) / PEAK), z = Math.max(s + 1, Math.floor((f0 + (X + 1) * per) / PEAK));
    let m = 0; for (let j = s; j < z && j < pk.length; j++) if (pk[j] > m) m = pk[j];
    const y = Math.max(1, Math.sqrt(m) * h * 0.95); g.fillRect(X, (h - y) / 2, 1, y);
  }
}
function compBind() {
  $$('#st-canvas .st-take-row').forEach(compWave);
  const compOf = el => (ST.proj.comps || []).find(x => x.id === el.dataset.comp);
  $$('#st-heads .st-take-h').forEach(h => {
    const c = compOf(h), k = +h.dataset.k;
    $('[data-use]', h).onclick = () => compUse(c, k, c.a, c.b);
    const d = $('[data-drop]', h); if (d) d.onclick = () => compDropTake(c, k);
  });
  $$('#st-heads [data-takes]').forEach(b => b.onclick = () => {
    const key = b.closest('.st-head').dataset.lane; ST.compOpen ||= new Set();
    ST.compOpen.has(key) ? ST.compOpen.delete(key) : ST.compOpen.add(key);
    drawStudio(); if (ST.compOpen.has(key)) compScore(key);
  });
  $$('#st-canvas .st-take').forEach(el => el.onpointerdown = e => {
    if (e.button !== 0) return;
    e.stopPropagation(); e.preventDefault();
    const row = el.closest('.st-take-row'), c = compOf(row), k = +row.dataset.k, box = $('#st-canvas').getBoundingClientRect();
    const tAt = ev => (ev.clientX - box.left) / ST.pps, t1 = tAt(e);
    let band = null;
    const mv = ev => {
      const t2 = tAt(ev); if (Math.abs(t2 - t1) * ST.pps < 5) return;
      band ||= el.appendChild(Object.assign(document.createElement('i'), { className: 'st-take-sw' }));
      const s0 = Math.max(c.a, Math.min(t1, t2)), s1 = Math.min(c.b, Math.max(t1, t2));
      Object.assign(band.style, { left: (s0 - c.a) * ST.pps + 'px', width: (s1 - s0) * ST.pps + 'px' });
    };
    const up = ev => {
      removeEventListener('pointermove', mv); removeEventListener('pointerup', up);
      const t2 = tAt(ev);
      if (Math.abs(t2 - t1) * ST.pps < 5) compUse(c, k, t1, null);  // a click: this take for the part under it
      else compUse(c, k, snap(Math.min(t1, t2), 4, ev.altKey), snap(Math.max(t1, t2), 4, ev.altKey));
    };
    addEventListener('pointermove', mv); addEventListener('pointerup', up);
  });
}
// how much of the melody each take hits, shown in its row
async function compScore(key) {
  if (!melodyNotes().length) return;
  for (const c of compsOf(key)) {
    if (ST.compScores?.[c.id]?.length === c.passes.length) continue;
    try {
      const p = await api('take_pitch', { id: ST.id, take: c.take });
      (ST.compScores ||= {})[c.id] = c.passes.map(f0 => {
        let want = 0, hit = 0;
        for (const n of melodyNotes()) {
          if (n[1] < c.a || n[0] > c.b) continue;
          for (let t = Math.max(n[0], c.a); t <= Math.min(n[1], c.b); t += p.hop) {
            want++;
            const m = (p.frames[Math.round((f0 + t - c.a) / p.hop)] || 0) / 10;
            if (m && Math.abs(((m - n[2]) % 12 + 18) % 12 - 6) <= 1) hit++;
          }
        }
        return want ? Math.round(hit / want * 100) : null;
      });
    } catch (e) { console.log('comp score', e); }
  }
  if (S.page === 'studio') drawStudio();
}
