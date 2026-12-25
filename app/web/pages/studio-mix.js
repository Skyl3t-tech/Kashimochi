// Studio: the mixing table. Part of the window's scripts (index.html loads them in order; they share one global scope).
// A row for every source in the project (the music, the singer, each track) and the master under them: its level as it
// plays, volume, left/right, tone (Warmth, Body, Air), Even out, mute, solo and effects, all in one place to balance
// them. The same settings as in the tracks' heads and their FX. "Suggest levels" measures how loud each source is
// (as broadcasters do, ITU-R BS.1770) and sets the volumes to a starting point.

// ---------- a source's way to the master: everything it plays goes through its strip, where its level is read ----------
function stripIn(key) {
  const ctx = studioCtx();
  if (ST.stripCtx !== ctx) { ST.stripCtx = ctx; ST.strips = {}; }
  const s = ST.strips[key] ||= { in: ctx.createGain(), an: ctx.createAnalyser(), hold: 0, live: [] };
  if (!s.wired) { s.an.fftSize = 1024; s.in.connect(s.an); s.wired = true; }
  if (s.bus !== masterIn()) { s.in.connect(masterIn()); s.bus = masterIn(); }
  return s.in;
}
// a volume and a pan that follow their sliders while the sound plays
function stripVol(ctx, key, vol) {
  stripIn(key);
  const g = ctx.createGain(); g.gain.value = vol; ST.strips[key].live.push({ g }); return g;
}
function stripPan(ctx, key, pan) {
  stripIn(key);
  const p = ctx.createStereoPanner(); p.pan.value = pan || 0; ST.strips[key].live.push({ p }); return p;
}
function stripsFresh() { Object.values(ST.strips || {}).forEach(s => { s.live = []; }); }
function stripLive(key, x) {
  const s = ST.strips?.[key]; if (!s || !ST.playing) return;
  const t = ST.stripCtx.currentTime;
  for (const n of s.live) { n.g?.gain.setTargetAtTime(x.vol ?? 1, t, 0.015); n.p?.pan.setTargetAtTime(x.pan || 0, t, 0.015); }
}

// ---------- the sources ----------
function mixSources() {
  const out = [{ key: 'music', x: ST.proj.music, name: tr('Music'), color: '' }];
  if (ST.d.singer_url) out.push({ key: 'singer', x: ST.proj.singer, name: tr('Singer'), color: SINGER_COLOR });
  for (const ln of ST.proj.lanes) if (ln.inst ? laneNotes(ln).length : laneOf(ln.key).length) out.push({ key: ln.key, x: ln, name: ln.name, color: ln.color, lane: true });
  return out;
}
const mixSet = (s, v) => { if (ST.mixLufs) delete ST.mixLufs[s.key]; if (s.lane) setLane(s.key, v); else Object.assign(s.x, v); };
const dbText = v => v <= 0.001 ? '−∞' : (v > 1.004 ? '+' : v < 0.996 ? '−' : '') + Math.abs(20 * Math.log10(v)).toFixed(1);

function mixToggle() {
  ST.mixer = !ST.mixer; stPref('mixer', ST.mixer);
  $('#st-mixer').classList.toggle('on', ST.mixer);
  mixDraw();
  if (ST.mixer) $('#st-mix').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}
function mixDraw() {
  const el = $('#st-mix'); if (!el) return;
  el.hidden = !ST.mixer;
  document.body.classList.toggle('st-mixing', !!ST.mixer);
  if (!ST.mixer || el.contains(document.activeElement) && ST.mixDrag) return;
  const src = mixSources(), m = ST.proj.master, pc = v => Math.round((v ?? 0) * 100);
  const sig = JSON.stringify([src.map(s => [s.key, s.name, s.color, s.x.vol, s.x.pan, s.x.mute, s.x.solo, fxOn(s.x), TONE_KEYS.map(k => s.x[k] || 0)]), m.vol, m.limiter, ST.mixLufs || 0]);
  if (el.dataset.sig === sig) return;
  el.dataset.sig = sig;
  const heard = heardTracks();
  const row = s => `<tr data-k="${esc(s.key)}" class="${heard(s.x) ? '' : 'off'}" style="--c:${s.color || 'var(--text-3)'}">
    <th scope="row"><i class="mx-dot"></i><span class="notr" title="${esc(s.name)}">${esc(s.name)}</span></th>
    <td class="mx-ms"><button class="st-btn ${s.x.mute ? 'on' : ''}" data-m title="${tr('Mute')}" aria-pressed="${!!s.x.mute}">M</button><button class="st-btn solo ${s.x.solo ? 'on' : ''}" data-s title="${tr('Solo: only this one is heard')}" aria-pressed="${!!s.x.solo}">S</button></td>
    <td><canvas class="mx-meter" width="180" height="16"></canvas></td>
    <td class="mx-vol"><input type="range" data-n="vol" min="0" max="150" step="1" value="${pc(s.x.vol ?? 1)}" aria-label="${tr('Volume')}"><span class="mono" data-l="vol">${dbText(s.x.vol ?? 1)}</span></td>
    <td><input type="range" data-n="pan" min="-100" max="100" step="5" value="${pc(s.x.pan)}" aria-label="${tr('Left / right')}" title="${tr('Double-click for the middle')}"></td>
    ${TONE_BANDS.map(([k, n]) => `<td><input type="range" data-n="${k}" min="-12" max="12" step="0.5" value="${s.x[k] || 0}" aria-label="${tr(n)}" title="${s.x[k] || 0} dB"></td>`).join('')}
    <td><input type="range" data-n="comp" min="0" max="100" step="5" value="${pc(s.x.comp)}" aria-label="${tr('Even out')}" title="${pc(s.x.comp)}%"></td>
    <td><button class="st-btn fx ${fxOn(s.x) ? 'on' : ''}" data-fx title="${tr('Effects: tone, evening out, echo and reverb')}">FX</button></td>
    <td class="mono faint mx-lu">${ST.mixLufs?.[s.key] != null ? ST.mixLufs[s.key].toFixed(1) : ''}</td></tr>`;
  el.innerHTML = `<div class="row mx-top"><b>${tr('Mixing table')}</b><span class="faint">${tr('Every source side by side, to balance the whole mix.')}</span><span class="spacer"></span>
      <button class="btn small tonal" id="mx-auto" title="${tr('Measures how loud each source is and sets the volumes to a starting point: voices level with the music, the other tracks under them')}">${icon('sparkle', 15)} ${tr('Suggest levels')}</button></div>
    <div class="mx-scroll"><table class="mx"><thead><tr><th></th><th></th><th>${tr('Level')}</th><th>${tr('Volume')} <span class="faint">dB</span></th><th>L – R</th>${TONE_BANDS.map(([, n]) => `<th>${tr(n)}</th>`).join('')}<th>${tr('Even out')}</th><th></th><th title="${tr('How loud it is over the whole song, once measured')}">${ST.mixLufs ? 'LUFS' : ''}</th></tr></thead>
      <tbody>${src.map(row).join('')}
      <tr class="mx-master"><th scope="row"><i class="mx-dot"></i>${tr('Master')}</th><td></td><td><canvas class="mx-meter" width="180" height="16"></canvas></td>
        <td class="mx-vol"><input type="range" id="mx-mvol" min="0" max="150" step="1" value="${pc(m.vol)}" aria-label="${tr('Volume')}"><span class="mono" data-l="vol">${dbText(m.vol)}</span></td>
        <td colspan="6"><button class="st-tog small ${m.limiter ? 'on' : ''}" id="mx-limit" title="${tr('Limiter: keeps the mix from clipping')}">${tr('Limiter')}</button></td><td></td></tr></tbody></table></div>`;
  $$('input[type=range]', el).forEach(fillRange);
  mixBind(el, src);
}
function mixBind(el, src) {
  $$('tbody tr[data-k]', el).forEach(r => {
    const s = src.find(x => x.key === r.dataset.k), flip = k => () => { snapshot(); mixSet(s, { [k]: !s.x[k] }); drawStudio(); studioRefresh(); };
    $('[data-m]', r).onclick = flip('mute'); $('[data-s]', r).onclick = flip('solo');
    $('[data-fx]', r).onclick = e => fxPop(e.currentTarget, s.x, v => mixSet(s, v));
    $$('input[data-n]', r).forEach(i => {
      const k = i.dataset.n, pct = k === 'vol' || k === 'pan' || k === 'comp';
      let snapped = false;
      const put = v => {
        if (!snapped) { snapshot(); snapped = true; }
        ST.mixDrag = true; mixSet(s, { [k]: pct ? v / 100 : v }); fillRange(i);
        if (k === 'vol') $('[data-l="vol"]', r).textContent = dbText(v / 100);
        else i.title = pct ? v + '%' : v + ' dB';
        if (k === 'vol' || k === 'pan') stripLive(s.key, s.x);
        saveProject();
      };
      const done = () => { ST.mixDrag = false; snapped = false; drawStudio(); if (k !== 'vol' && k !== 'pan') studioRefresh(); else if (k === 'vol' && (s.x.comp || 0) > 0.01) studioRefresh(); };
      i.oninput = () => put(+i.value); i.onchange = done;
      i.ondblclick = () => { i.value = k === 'vol' ? 100 : 0; put(+i.value); done(); };
    });
  });
  const mv = $('#mx-mvol', el); let snapped = false;
  mv.oninput = () => {
    if (!snapped) { snapshot(); snapped = true; }
    ST.mixDrag = true; ST.proj.master.vol = +mv.value / 100; fillRange(mv); mv.nextElementSibling.textContent = dbText(ST.proj.master.vol);
    masterShow(); saveProject();
  };
  mv.onchange = () => { ST.mixDrag = false; snapped = false; mixDraw(); };
  mv.ondblclick = () => { mv.value = 100; mv.oninput(); mv.onchange(); };
  $('#mx-limit', el).onclick = () => $('#st-limit').click();
  $('#mx-auto', el).onclick = mixSuggest;
}
// the master's volume and limiter, as set: on the bar at the top, and heard
function masterShow() {
  const m = ST.proj.master, v = $('#st-mvol');
  if (v) { v.value = Math.round(m.vol * 100); fillRange(v); }
  $('#st-limit')?.classList.toggle('on', !!m.limiter);
  if (ST.bus) ST.bus.gain.value = m.vol;
}
// the levels as they play: a bar per source with its peak held a moment
function mixMeters() {
  const el = $('#st-mix'); if (!el || el.hidden) return;
  const css = getComputedStyle(el), col = n => css.getPropertyValue(n).trim(), buf = ST.mbuf ||= new Float32Array(1024);
  $$('.mx-meter', el).forEach(cv => {
    const k = cv.closest('tr').dataset.k, s = k ? ST.strips?.[k] : (ST.mstrip ||= { hold: 0 }), ans = k ? (s ? [s.an] : []) : ST.meters || [];
    let pk = 0;
    if (ST.playing) for (const a of ans) { a.getFloatTimeDomainData(buf); for (let i = 0; i < buf.length; i++) { const v = Math.abs(buf[i]); if (v > pk) pk = v; } }
    const h = s ? s.hold = Math.max(pk, s.hold * 0.94) : 0, c = cv.getContext('2d'), W = cv.width, H = cv.height;
    const db = 20 * Math.log10(Math.max(1e-5, h)), f = Math.max(0, Math.min(1, (db + 48) / 54));  // −48 to +6 dB
    c.clearRect(0, 0, W, H);
    c.fillStyle = col(db > -1 ? '--bad' : db > -9 ? '--warn' : '--good') || css.color; c.fillRect(0, 0, W * f, H);
  });
}

// ---------- how loud a source is ----------
// its integrated loudness in LUFS (ITU-R BS.1770: K-weighted, in 400 ms blocks, the quiet ones left out), played
// through its own settings, from its clips' sound. null: silent.
async function loudnessOf(s) {
  const sr = 24000, ctx = new OfflineAudioContext(2, Math.ceil(ST.dur * sr), sr), from = 0, x = s.x;
  const pan = ctx.createStereoPanner(); pan.pan.value = x.pan || 0;
  const vol = ctx.createGain(); vol.gain.value = x.vol ?? 1;
  const ag = autoNode(ctx, x, from, 0); vol.connect(ag);
  toneChain(ctx, ag, x).connect(pan);
  if (s.lane && x.inst) instPlay(ctx, x, vol, 0, 0);
  else if (s.lane) for (const l of laneOf(s.key)) clipPlay(ctx, l, from, 0, vol);
  else if (ST.bufs[s.key]) { const b = ctx.createBufferSource(); b.buffer = ST.bufs[s.key]; b.connect(vol); b.start(0); }
  const shelf = ctx.createBiquadFilter(); shelf.type = 'highshelf'; shelf.frequency.value = 1500; shelf.gain.value = 4;
  const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 38; hp.Q.value = -6;  // Q in dB: 0.5
  pan.connect(shelf); shelf.connect(hp); hp.connect(ctx.destination);
  const out = await ctx.startRendering(), L = out.getChannelData(0), R = out.getChannelData(1), step = sr / 10, sums = [];
  for (let i = 0; i + step <= L.length; i += step) { let e = 0; for (let j = i; j < i + step; j++) e += L[j] * L[j] + R[j] * R[j]; sums.push(e / step); }
  const blocks = []; for (let i = 0; i + 4 <= sums.length; i++) blocks.push((sums[i] + sums[i + 1] + sums[i + 2] + sums[i + 3]) / 4);
  const lufs = v => -0.691 + 10 * Math.log10(v), mean = a => a.reduce((p, c) => p + c, 0) / a.length;
  let on = blocks.filter(v => v > 0 && lufs(v) > -70); if (!on.length) return null;
  const gate = lufs(mean(on)) - 10; on = on.filter(v => lufs(v) > gate);
  return on.length ? lufs(mean(on)) : null;
}
// a starting point: the first voice as loud as the music, the other tracks 6 dB under it, the whole kept from
// clipping by bringing everything down together when a track would need more than its slider has
async function mixSuggest() {
  const b = $('#mx-auto'); b.disabled = true; b.innerHTML = busy('Measuring…');
  try {
    await loadBuffers();
    const heard = heardTracks(), src = mixSources().filter(s => heard(s.x)), got = {};
    for (const s of src) got[s.key] = await loudnessOf(s);
    const mus = src.find(s => s.key === 'music' && got.music != null);
    const lead = src.find(s => s.lane && !s.x.inst && got[s.key] != null && laneOf(s.key).some(isSung)) || src.find(s => s.key === 'singer' && got.singer != null);
    const ref = mus ? got.music : lead ? got[lead.key] : null;
    const rest = src.filter(s => s !== mus && got[s.key] != null);
    if (ref == null || !rest.length) return toast(tr('There\'s nothing to balance yet: it takes the music and at least one other track that\'s heard.'));
    const want = new Map(rest.map(s => [s, (s.x.vol ?? 1) * Math.pow(10, ((s === lead ? ref : ref - 6) - got[s.key]) / 20)]));
    if (mus) want.set(mus, mus.x.vol ?? 1);
    const down = Math.min(1, 1.5 / Math.max(...want.values()));
    snapshot();
    want.forEach((v, s) => mixSet(s, { vol: Math.max(0.01, Math.round(v * down * 100) / 100) }));
    const again = {}; ST.mixLufs = again;
    for (const s of src) if (got[s.key] != null) again[s.key] = await loudnessOf(s);
    drawStudio(); studioRefresh();
    toast(tr('Levels set as a starting point. Listen, then move them to taste; Undo brings the old ones back.'));
  } catch (e) { toast(e.message, 'bad'); } finally { const el = $('#st-mix'); if (el) { delete el.dataset.sig; mixDraw(); } }
}
