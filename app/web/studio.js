// ================================================================ STUDIO
// A song's takes as layers over the music: main vocal, ad-libs, harmonies. Each layer has its volume, pan,
// mute and solo, can be moved in time and trimmed, and a new layer can be recorded while hearing the others.
// Everything plays in the window (Web Audio); the final mix is made by the app as one file.
const ST = { pps: 40, grid: true };  // pixels per second on the timeline
const LANE_H = 76, SEC_H = 30, LYR_H = 34, NOTE_H = 120;
const SECTION_NAMES = ['Intro', 'Verse 1', 'Pre-chorus', 'Chorus', 'Verse 2', 'Bridge', 'Chorus 2', 'Final chorus', 'Interlude', 'Rap', 'Post-chorus'];

async function pageStudio({ id }) {
  const navAt = S.nav;
  let d, song;
  try { [d, song] = await Promise.all([api('studio', { id }), api('song', { id })]); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  player().pause();
  studioStop();
  S.song = song;
  Object.assign(ST, { id, d, song, proj: d.project, bufs: {}, peaks: {}, t: 0, playing: false, dur: song.song.duration || 60, notes: [], sel: null, selPitch: null, scores: {} });
  let secs = []; try { secs = JSON.parse(song.song.sections || '[]'); } catch (e) { }
  ST.meta = { bpm: song.song.bpm || 0, beat0: song.song.beat0 || 0, key: song.song.song_key || '', outro: song.song.outro ?? null, sections: secs };
  ST.proj.layers.forEach(l => { if (l.name === 'Main vocal') l.name = tr('Main vocal'); });
  const s = song.song;
  $('#main').innerHTML = `<div class="page studio" style="max-width:1500px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 class="notr" style="font-size:26px">${nmH(s)}</h1><div class="artist">Studio${ST.proj.key ? ` · ${tr('Key')} ${keyText(ST.proj.key)}` : ''}</div></div>
      <div class="row" style="gap:8px"><button class="btn tonal" id="st-add">${icon('plus', 18)} Add a take</button>
        <button class="btn primary" id="st-export">${icon('download', 18)} Export the mix</button></div>
    </div>
    <div class="st-transport card">
      <button class="icon-btn filled" id="st-pp">${icon('play', 26)}</button>
      <button class="icon-btn" id="st-home" title="To the start">${icon('prev')}</button>
      <span class="mono" id="st-time">0:00.0</span>
      <span class="mic-ctl ${S.mic ? 'on' : ''}"><button class="icon-btn" id="s-mic" title="Microphone on or off (M)">${icon('mic')}</button><span class="mic-meter"><i id="s-level"></i></span>
        <span class="vlook-wrap mic-wrap"><button class="icon-btn" id="s-micset" title="Hear yourself, echo, which microphone">${icon('headphones')}</button></span>
        <button class="icon-btn rec" id="s-rec" title="Record a new layer from here (R)">${icon('record')}</button></span>
      <span class="spacer"></span>
      <span class="faint">Zoom</span><input type="range" id="st-zoom" min="10" max="160" step="5" value="${ST.pps}" style="width:140px">
    </div>
    <div class="st-tools card">
      <label class="row" style="gap:6px"><span class="faint">${tr('Tempo')}</span><input class="input st-num" type="number" id="st-bpm" min="40" max="240" step="0.1" value="${ST.meta.bpm ? Math.round(ST.meta.bpm * 10) / 10 : ''}" placeholder="—"><span class="faint">BPM</span></label>
      <button class="btn small" id="st-tap" title="${tr('Tap along with the beat to set the tempo')}">${tr('Tap')}</button>
      <span class="faint">${tr('Key')}</span><b class="notr" id="st-keyname">${esc(ST.meta.key || '—')}</b>
      <button class="btn small" id="st-detect" title="${tr('Work out the tempo, the beats and the key again')}">${icon('sparkle', 15)} ${tr('Detect')}</button>
      <label class="row" style="gap:6px" title="${tr('Beats and bars on the timeline; moving things snaps to them')}"><span class="faint">${tr('Grid')}</span><label class="switch"><input type="checkbox" id="st-grid" ${ST.grid ? 'checked' : ''}><span></span></label></label>
      <span class="mono faint" id="st-bar"></span>
      <span class="spacer"></span>
      <button class="btn small tonal" id="st-sec-add">${icon('plus', 15)} ${tr('Section')}</button>
      <button class="btn small" id="st-outro" title="${tr('Where the song ends: the lyrics fade and the next song is announced from there')}">${tr('Outro here')}</button>
    </div>
    <div class="st-body card">
      <div class="st-heads" id="st-heads"></div>
      <div class="st-scroll" id="st-scroll"><div class="st-canvas" id="st-canvas"></div></div>
    </div>
    <div class="faint" style="margin-top:10px;font-size:13px">Drag a layer or a lyric line to move it, drag its edges to trim or re-time it; double-click a line to change its words. Click the ruler to jump there. Space plays, R records a new layer from where you are.</div>
  </div>`;
  $('#back').onclick = () => go('sing', { id });
  $('#st-pp').onclick = () => ST.playing ? studioPause() : studioPlay();
  $('#st-home').onclick = () => studioSeek(0);
  $('#st-zoom').oninput = e => { const c = ST.t; ST.pps = +e.target.value; fillRange(e.target); drawStudio(); studioSeek(c, true); };
  fillRange($('#st-zoom'));
  $('#s-mic').onclick = () => S.mic ? micOff() : micOn();
  $('#s-micset').onclick = e => { e.stopPropagation(); micPop(); };
  $('#s-rec').onclick = () => ST.rec ? studioRecStop() : studioRecStart();
  $('#st-add').onclick = e => {
    const used = new Set(ST.proj.layers.map(l => l.take));
    const free = ST.d.takes.filter(t => !used.has(t.name));
    if (!free.length) return toast('Every take is already in. Record a new layer with the record button.');
    menu(e.currentTarget, free.map(t => ({ icon: 'record', label: `${new Date(t.created * 1000).toLocaleString()} · ${fmtTime(t.duration)}`, run: () => addLayer(t.name) })));
  };
  $('#st-export').onclick = async () => {
    const b = $('#st-export'); b.disabled = true; const old = b.innerHTML; b.textContent = tr('Making the mix…');
    try {
      const r = await api('studio_export', { id, project: ST.proj });
      toast('The mix is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) });
    } catch (e) { toast(e.message, 'bad'); }
    b.disabled = false; b.innerHTML = old;
  };
  $('#st-bpm').onchange = e => { ST.meta.bpm = Math.max(0, +e.target.value || 0); saveMeta({ bpm: ST.meta.bpm }); drawStudio(); };
  $('#st-tap').onclick = tapTempo;
  $('#st-detect').onclick = () => detectGrid(true);
  $('#st-grid').onchange = e => { ST.grid = e.target.checked; drawStudio(); };
  $('#st-sec-add').onclick = e => menu(e.currentTarget, SECTION_NAMES.map(n => ({ label: tr(n), run: () => addSection(tr(n)) }))
    .concat(['-', { label: tr('Other name…'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ''); if (n) addSection(n); } }]));
  $('#st-outro').onclick = () => { ST.meta.outro = snap(ST.t); saveMeta({ outro: ST.meta.outro }); drawStudio(); toast(tr('The outro starts here.')); };
  drawStudio();
  api('notes_of', { id }).then(n => { ST.notes = n || []; if (S.page === 'studio') drawStudio(); }).catch(() => { });
  if (!ST.meta.bpm) detectGrid(false);
  await loadBuffers();
}

// ---------- grid: tempo, beats, key ----------
const beatLen = () => ST.meta.bpm > 0 ? 60 / ST.meta.bpm : 0;
function snap(t) {  // to the nearest half beat, when the grid is on
  const b = beatLen(); if (!ST.grid || !b) return Math.max(0, t);
  const h = b / 2; return Math.max(0, ST.meta.beat0 + Math.round((t - ST.meta.beat0) / h) * h);
}
async function detectGrid(force) {
  const b = $('#st-detect'); if (b) b.disabled = true;
  try {
    const r = await api('analyze_song', { id: ST.id, force });
    Object.assign(ST.meta, { bpm: r.bpm || 0, beat0: r.beat0 || 0, key: r.key || '' });
    if (S.page === 'studio') { $('#st-bpm').value = ST.meta.bpm ? Math.round(ST.meta.bpm * 10) / 10 : ''; $('#st-keyname').textContent = ST.meta.key || '—'; drawStudio(); }
    if (force) toast(r.bpm ? tr('Tempo {x} BPM').replace('{x}', Math.round(r.bpm)) + (r.key ? ' · ' + r.key : '') : tr('No clear beat found. Type the tempo, or tap it.'));
  } catch (e) { if (force) toast(e.message, 'bad'); }
  if (b) b.disabled = false;
}
function tapTempo() {
  const now = performance.now(); ST.taps = (ST.taps || []).filter(x => now - x < 3000); ST.taps.push(now);
  if (ST.taps.length >= 4) {
    const d = (ST.taps[ST.taps.length - 1] - ST.taps[0]) / (ST.taps.length - 1);
    ST.meta.bpm = Math.round(60000 / d * 10) / 10;
    ST.meta.beat0 = ST.playing ? (studioNow() % (d / 1000)) : ST.meta.beat0;
    $('#st-bpm').value = ST.meta.bpm; saveMeta({ bpm: ST.meta.bpm, beat0: ST.meta.beat0 }); drawStudio();
  }
}
let metaT;
function saveMeta(v) { clearTimeout(metaT); Object.assign(ST.pendingMeta ||= {}, v); metaT = setTimeout(() => { const x = ST.pendingMeta; ST.pendingMeta = null; api('song_meta', { id: ST.id, values: x }).catch(e => toast(e.message, 'bad')); }, 300); }
function addSection(name) {
  ST.meta.sections.push({ t: snap(ST.t), name }); ST.meta.sections.sort((a, b) => a.t - b.t);
  saveMeta({ sections: ST.meta.sections }); drawStudio();
}
function barText(t) {
  const b = beatLen(); if (!b) return '';
  const n = Math.floor((t - ST.meta.beat0) / b + 1e-6);
  return n < 0 ? '' : `${tr('Bar')} ${Math.floor(n / 4) + 1} · ${(n % 4) + 1}`;
}

// ---------- sound ----------
function studioCtx() {
  if (!ST.ctx || ST.ctx.state === 'closed') ST.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
  return ST.ctx;
}
async function decode(url) {
  const r = await fetch(media(url));
  return await studioCtx().decodeAudioData(await r.arrayBuffer());
}
async function loadBuffers() {
  const jobs = [['music', ST.d.music_url], ...ST.proj.layers.map(l => [l.voice, `/media/takes/${l.voice}`])];
  await Promise.all(jobs.map(async ([k, url]) => {
    if (ST.bufs[k]) return;
    try { ST.bufs[k] = await decode(url); ST.peaks[k] = peaksOf(ST.bufs[k]); }
    catch (e) { console.log('decode', k, e); }
    if (k === 'music' && ST.bufs.music) ST.dur = ST.bufs.music.duration;
    if (S.page === 'studio') drawStudio();
  }));
}
function peaksOf(buf, per = 0.02) {
  const ch = buf.getChannelData(0), step = Math.max(1, Math.round(buf.sampleRate * per)), out = new Float32Array(Math.ceil(ch.length / step));
  for (let i = 0; i < out.length; i++) { let m = 0; const e = Math.min(ch.length, (i + 1) * step); for (let j = i * step; j < e; j++) { const v = Math.abs(ch[j]); if (v > m) m = v; } out[i] = m; }
  return out;
}
const heardTracks = () => {
  const solo = ST.proj.music.solo || ST.proj.layers.some(l => l.solo);
  return x => !x.mute && (!solo || x.solo);
};
function studioPlay(from = ST.t) {
  const ctx = studioCtx(); ctx.resume();
  studioStopSources();
  const heard = heardTracks(), t0 = ctx.currentTime + 0.05;
  ST.srcs = [];
  const add = (buf, gain, pan, when, offset, dur) => {
    if (!buf || dur <= 0) return;
    const src = ctx.createBufferSource(); src.buffer = buf;
    const g = ctx.createGain(); g.gain.value = gain;
    if (pan !== null) { g.channelCount = 1; g.channelCountMode = 'explicit'; g.channelInterpretation = 'speakers'; }  // a voice: one channel
    let node = src; node.connect(g); node = g;
    if (pan !== null && ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = pan; g.connect(p); node = p; }
    node.connect(ctx.destination);
    src.start(when, offset, dur);
    ST.srcs.push({ src, g, node });
  };
  const m = ST.proj.music;
  if (heard(m) && ST.bufs.music) add(ST.bufs.music, m.vol, null, t0, from, ST.bufs.music.duration - from);
  for (const l of ST.proj.layers) {
    const b = ST.bufs[l.voice]; if (!b || !heard(l)) continue;
    const ts = l.trim_start || 0, te = l.trim_end ?? b.duration, len = te - ts;
    const late = Math.max(0, from - l.at);
    add(b, l.vol * 1.6, l.pan || 0, t0 + Math.max(0, l.at - from), ts + late, len - late);
  }
  ST.playing = true; ST.start = { ctx: t0, t: from };
  $('#st-pp').innerHTML = icon('pause', 26);
  studioTick();
}
function studioStopSources() { (ST.srcs || []).forEach(x => { try { x.src.stop(); } catch (e) { } }); ST.srcs = []; }
function studioPause() {
  if (ST.rec) studioRecStop();
  if (ST.playing) ST.t = studioNow();
  studioStopSources(); ST.playing = false;
  if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26);
}
function studioStop() { studioStopSources(); ST.playing = false; if (ST.rec) studioRecStop(); }
const studioNow = () => ST.playing ? ST.start.t + (ST.ctx.currentTime - ST.start.ctx) : ST.t;
function studioSeek(t, keepScroll) {
  ST.t = Math.max(0, Math.min(ST.dur, t));
  if (ST.playing) studioPlay(ST.t); else drawHead();
  if (!keepScroll) followHead(true);
}
function studioTick() {
  if (!ST.playing || S.page !== 'studio') return;
  const t = studioNow();
  if (t >= ST.dur) { studioPause(); ST.t = 0; drawHead(); return; }
  ST.t = t; drawHead(); followHead();
  requestAnimationFrame(studioTick);
}
// changing a volume, pan, mute or solo while playing: heard at once (by playing again from here)
function studioRefresh() { saveProject(); if (ST.playing) studioPlay(studioNow()); }
let projT;
function saveProject() { clearTimeout(projT); projT = setTimeout(() => api('studio_save', { id: ST.id, project: ST.proj }).catch(() => { }), 500); }

// ---------- drawing ----------
function trackHead(x, i) {
  const isMusic = i < 0;
  return `<div class="st-head" data-i="${i}" style="height:${LANE_H}px">
    <div class="row" style="gap:6px">${isMusic ? `<b>${tr('Music')}</b>` : `<input class="st-name" value="${esc(x.name)}" spellcheck="false">`}
      <span class="spacer"></span>
      <button class="st-btn ${x.mute ? 'on' : ''}" data-m title="Mute">M</button><button class="st-btn solo ${x.solo ? 'on' : ''}" data-s title="Solo">S</button>
      ${isMusic ? '' : `<button class="st-btn score ${ST.sel === i ? 'on' : ''}" data-sc title="${tr('Score this layer: your voice over the melody')}">${ST.scores[i] != null ? ST.scores[i] + '%' : '♪'}</button><button class="icon-btn" data-del title="Remove this layer (the take stays)" style="width:26px;height:26px">${icon('close', 14)}</button>`}</div>
    <div class="row st-knobs"><span class="faint">${icon('speaker', 13)}</span><input type="range" data-v min="0" max="150" step="5" value="${Math.round(x.vol * 100)}">
      ${isMusic ? '' : `<span class="faint" title="Left / right">L</span><input type="range" data-p min="-100" max="100" step="10" value="${Math.round((x.pan || 0) * 100)}" class="pan"><span class="faint">R</span>`}</div>
  </div>`;
}
function drawStudio() {
  if (!$('#st-canvas')) return;
  const W = Math.ceil(ST.dur * ST.pps) + 200, lines = ST.song.lines.filter(l => l.start != null);
  const sc = ST.sel != null ? ST.scores[ST.sel] : null;
  $('#st-heads').innerHTML = `<div class="st-ruler-h"></div><div class="st-lyr-h faint" style="height:${SEC_H}px">${tr('Sections')}</div>
    <div class="st-lyr-h faint" style="height:${LYR_H}px">${tr('Lyrics')}</div>
    <div class="st-lyr-h st-notes-h" style="height:${NOTE_H}px"><div><div class="faint">${tr('Notes')}</div>${sc != null ? `<div class="st-score"><b>${sc}%</b> ${tr('of the notes hit')}</div><div class="faint" style="font-size:11px">${esc(ST.proj.layers[ST.sel]?.name || '')}</div>` : `<div class="faint" style="font-size:11px">${tr('The melody to sing. Score a layer to see your voice over it.')}</div>`}</div></div>`
    + trackHead(ST.proj.music, -1) + ST.proj.layers.map(trackHead).join('');
  const tick = ST.pps >= 60 ? 1 : ST.pps >= 25 ? 5 : 10;
  let ruler = '';
  for (let t = 0; t <= ST.dur; t += tick) ruler += `<span style="left:${t * ST.pps}px">${fmtTime(t)}</span>`;
  $('#st-canvas').style.width = W + 'px';
  $('#st-canvas').innerHTML = `<div class="st-ruler" id="st-ruler">${ruler}</div>
    ${gridHtml(W)}
    <div class="st-secs" style="height:${SEC_H}px">${ST.meta.sections.map((x, i) => `<div class="st-sec" data-i="${i}" style="left:${x.t * ST.pps}px">${esc(x.name)}</div>`).join('')}${ST.meta.outro != null ? `<div class="st-sec outro" style="left:${ST.meta.outro * ST.pps}px">${tr('Outro')}</div>` : ''}</div>
    <div class="st-lyr" style="height:${LYR_H}px">${lines.map(l => `<div class="st-line" data-idx="${l.idx}" style="left:${l.start * ST.pps}px;width:${Math.max(8, (l.end - l.start) * ST.pps)}px" title="${esc(l.text)}"><span lang="${ST.song.song.lang}">${esc(l.text)}</span><i class="edge l"></i><i class="edge r"></i></div>`).join('')}</div>
    <div class="st-noteslane" style="height:${NOTE_H}px">${notesSvg(W)}</div>
    <div class="st-lane" style="height:${LANE_H}px"><div class="st-clip music" style="left:0;width:${ST.dur * ST.pps}px"><canvas data-k="music"></canvas></div></div>
    ${ST.proj.layers.map((l, i) => {
      const b = ST.bufs[l.voice], full = b ? b.duration : 0, te = l.trim_end ?? full, len = Math.max(0.2, te - (l.trim_start || 0));
      return `<div class="st-lane" style="height:${LANE_H}px"><div class="st-clip ${l.mute ? 'muted' : ''}" data-i="${i}" style="left:${l.at * ST.pps}px;width:${len * ST.pps}px">
        <span class="st-cname">${esc(l.name)}</span><canvas data-k="${esc(l.voice)}" data-i="${i}"></canvas><i class="edge l"></i><i class="edge r"></i></div></div>`;
    }).join('')}
    <div class="st-head-line" id="st-head"></div>`;
  $$('#st-canvas canvas').forEach(drawWave);
  bindStudio();
  bindTimeline();
  drawHead();
}
function gridHtml(W) {
  const b = beatLen(); if (!ST.grid || !b) return '';
  const bp = b * ST.pps, off = ((ST.meta.beat0 % b) + b) % b * ST.pps, top = 26;
  if (bp < 4) return '';
  return `<div class="st-grid" style="top:${top}px;width:${W}px;background-size:${bp * 4}px 100%, ${bp}px 100%;background-position-x:${(ST.meta.beat0 * ST.pps) % (bp * 4)}px, ${off}px"></div>`;
}
function notesSvg(W) {
  const n = ST.notes; if (!n.length) return `<div class="faint st-empty-lane">${ST.song.song.kara ? tr('Working out the melody…') : tr('The melody shows once the song has a karaoke version.')}</div>`;
  const lo = Math.min(...n.map(x => x[2])) - 2, hi = Math.max(...n.map(x => x[2])) + 2, H = NOTE_H - 8;
  const y = m => 4 + (hi - m) / (hi - lo) * H, rh = Math.max(3, H / (hi - lo) * 0.8);
  let out = n.map(x => `<rect x="${(x[0] * ST.pps).toFixed(1)}" y="${(y(x[2]) - rh / 2).toFixed(1)}" width="${Math.max(2, (x[1] - x[0]) * ST.pps).toFixed(1)}" height="${rh.toFixed(1)}" rx="${(rh / 2).toFixed(1)}"/>`).join('');
  if (ST.selPitch) {  // your voice, moved to the octave of the melody where it is
    const pts = [];
    let seg = [];
    for (const [t, m] of ST.selPitch) {
      if (!m) { if (seg.length > 1) pts.push(seg); seg = []; continue; }
      const g = n.find(x => x[0] - 0.3 <= t && t <= x[1] + 0.3), ref = g ? g[2] : (lo + hi) / 2;
      const mm = m + 12 * Math.round((ref - m) / 12);
      seg.push(`${(t * ST.pps).toFixed(1)},${y(Math.max(lo, Math.min(hi, mm))).toFixed(1)}`);
    }
    if (seg.length > 1) pts.push(seg);
    out += pts.map(p => `<polyline class="you" points="${p.join(' ')}"/>`).join('');
  }
  return `<svg width="${W}" height="${NOTE_H}" class="st-notes">${out}</svg>`;
}
function drawWave(cv) {
  const k = cv.dataset.k, pk = ST.peaks[k]; if (!pk) return;
  const i = cv.dataset.i != null ? +cv.dataset.i : null, l = i != null ? ST.proj.layers[i] : null;
  const ts = l ? (l.trim_start || 0) : 0, te = l ? (l.trim_end ?? ST.bufs[k].duration) : ST.bufs[k].duration;
  const w = Math.max(1, Math.round((te - ts) * ST.pps)), h = LANE_H - 12, dpr = window.devicePixelRatio || 1;
  cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + 'px'; cv.style.height = h + 'px';
  const c = cv.getContext('2d'); c.scale(dpr, dpr);
  c.fillStyle = getComputedStyle(cv.parentElement).color;
  const per = 0.02;
  for (let x = 0; x < w; x++) {
    const a = Math.floor((ts + x / ST.pps) / per), b = Math.max(a + 1, Math.floor((ts + (x + 1) / ST.pps) / per));
    let m = 0; for (let j = a; j < b && j < pk.length; j++) if (pk[j] > m) m = pk[j];
    const y = Math.max(1, Math.sqrt(m) * h * 0.95);
    c.fillRect(x, (h - y) / 2, 1, y);
  }
}
function drawHead() {
  const h = $('#st-head'); if (!h) return;
  h.style.left = (ST.t * ST.pps) + 'px';
  const t = ST.t, el = $('#st-time'); if (el) el.textContent = `${fmtTime(t)}.${Math.floor((t % 1) * 10)}`;
  const bt = $('#st-bar'); if (bt) bt.textContent = barText(t);
}
function followHead(center) {
  const sc = $('#st-scroll'); if (!sc) return;
  const x = ST.t * ST.pps;
  if (center || x > sc.scrollLeft + sc.clientWidth - 60 || x < sc.scrollLeft) sc.scrollLeft = Math.max(0, x - (center ? sc.clientWidth / 3 : 60));
}
function bindStudio() {
  // track controls
  $$('#st-heads .st-head').forEach(h => {
    const i = +h.dataset.i, x = i < 0 ? ST.proj.music : ST.proj.layers[i];
    $('[data-m]', h).onclick = () => { x.mute = !x.mute; drawStudio(); studioRefresh(); };
    $('[data-s]', h).onclick = () => { x.solo = !x.solo; drawStudio(); studioRefresh(); };
    $$('input[type=range]', h).forEach(fillRange);
    $('[data-v]', h).oninput = e => { x.vol = +e.target.value / 100; fillRange(e.target); liveGain(); saveProject(); };
    $('[data-v]', h).onchange = () => studioRefresh();
    if ($('[data-p]', h)) { $('[data-p]', h).oninput = e => { x.pan = +e.target.value / 100; fillRange(e.target); saveProject(); }; $('[data-p]', h).onchange = () => studioRefresh(); }
    if ($('.st-name', h)) $('.st-name', h).onchange = e => { x.name = e.target.value.trim() || x.name; drawStudio(); saveProject(); };
    if ($('[data-del]', h)) $('[data-del]', h).onclick = () => { ST.proj.layers.splice(i, 1); ST.scores = {}; ST.sel = null; ST.selPitch = null; drawStudio(); studioRefresh(); };
    if ($('[data-sc]', h)) $('[data-sc]', h).onclick = () => scoreLayer(i);
  });
  // the ruler and the lyrics: jump there
  const seekAt = e => { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); };
  $('#st-ruler').onclick = seekAt;
  $('.st-lyr').onclick = seekAt;
  // layers: drag to move, drag an edge to trim
  $$('#st-canvas .st-clip[data-i]').forEach(cl => {
    cl.onpointerdown = e => {
      if (e.button !== 0) return;
      const l = ST.proj.layers[+cl.dataset.i], b = ST.bufs[l.voice]; if (!b) return;
      const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const o = { x: e.clientX, at: l.at, ts: l.trim_start || 0, te: l.trim_end ?? b.duration, moved: false };
      cl.setPointerCapture(e.pointerId);
      cl.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (Math.abs(ev.clientX - o.x) > 2) o.moved = true;
        if (mode === 'move') l.at = Math.max(0, o.at + dt);
        else if (mode === 'l') { const ts = Math.max(0, Math.min(o.te - 0.2, o.ts + dt)); l.at = o.at + (ts - o.ts); l.trim_start = ts; }
        else l.trim_end = Math.min(b.duration, Math.max(o.ts + 0.2, o.te + dt));
        cl.style.left = (l.at * ST.pps) + 'px';
        cl.style.width = (((l.trim_end ?? b.duration) - (l.trim_start || 0)) * ST.pps) + 'px';
        if (mode !== 'move') drawWave($('canvas', cl));
      };
      cl.onpointerup = () => { cl.onpointermove = null; if (o.moved) studioRefresh(); };
    };
  });
}
function liveGain() {  // a volume heard at once, without starting over
  if (!ST.playing) return;
  // simplest reliable way: play again from here (sources keep their own gains)
  clearTimeout(ST.gT); ST.gT = setTimeout(() => studioPlay(studioNow()), 120);
}
async function addLayer(take, name) {
  const l = await api('studio_layer', { id: ST.id, take, name: name || tr('Layer') + ' ' + (ST.proj.layers.length + 1) });
  ST.proj.layers.push(l);
  drawStudio(); saveProject();
  await loadBuffers();
}

// ---------- recording a new layer ----------
// The mix plays from where you are while the microphone records; the new take becomes a layer at that place.
async function studioRecStart() {
  if (!S.mic && !(await micOn())) return;
  if (S.mic.native) {
    const from = ST.t;
    ST.rec = { native: true, t0: performance.now(), from };
    const ctx = studioCtx();
    try { await api('mic_record_start', { id: ST.id, start: from, out_latency: (ctx.baseLatency || 0) + (ctx.outputLatency || 0) }); }
    catch (e) { ST.rec = null; return toast(e.message, 'bad'); }
    studioPlay(from); $('#s-rec').classList.add('on');
    return;
  }
  const m = S.mic, rec = new MediaRecorder(m.rec.stream), chunks = [];
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  const from = ST.t;
  ST.rec = { rec, chunks, t0: performance.now(), from };
  rec.onstart = () => {
    ST.rec.offset = (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (ST.ctx?.baseLatency || 0) + (ST.ctx?.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
    studioPlay(from);
  };
  rec.start(1000);
  $('#s-rec').classList.add('on');
}
async function studioRecStop() {
  const r = ST.rec; if (!r) return;
  ST.rec = null;
  $('#s-rec')?.classList.remove('on');
  if (ST.playing) { ST.t = studioNow(); studioStopSources(); ST.playing = false; if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26); }
  const dur = (performance.now() - r.t0) / 1000;
  if (r.native) {
    if (dur < 1.5) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop'); if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn();
      ST.d.takes.unshift(t);
      await addLayer(t.name, tr('Layer') + ' ' + (ST.proj.layers.length + 1));
      toast('New layer added.');
    } catch (e) { toast(e.message, 'bad'); }
    return;
  }
  if (r.rec.state !== 'inactive') { const done = new Promise(x => r.rec.onstop = x); r.rec.stop(); await done; }
  if (dur < 1) return toast('Too short to keep.');
  const type = r.rec.mimeType || 'audio/webm', ext = type.includes('mp4') ? '.m4a' : type.includes('ogg') ? '.ogg' : '.webm';
  toast('Saving the take…');
  try {
    const token = await upload(new File([new Blob(r.chunks, { type })], 'layer' + ext, { type }));
    const t = await api('save_take', { id: ST.id, token, start: r.from, offset: r.offset, duration: dur });
    if (t.bleed > 0.25) bleedWarn();
    ST.d.takes.unshift(t);
    await addLayer(t.name, tr('Layer') + ' ' + (ST.proj.layers.length + 1));
    toast('New layer added.');
  } catch (e) { toast(e.message, 'bad'); }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'studio' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const k = e.key.toLowerCase();
  if (e.code === 'Space') { e.preventDefault(); $('#st-pp').click(); }
  else if (k === 'r') $('#s-rec').click();
  else if (k === 'm') $('#s-mic').click();
  else if (e.key === 'Home') studioSeek(0);
  else return;
  e.stopImmediatePropagation();
}, true);

// ---------- the timeline's own rows: sections, the outro, lyric lines ----------
function bindTimeline() {
  // sections: drag to move; click for rename / delete
  $$('#st-canvas .st-sec').forEach(el => {
    const outro = el.classList.contains('outro'), i = +el.dataset.i;
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const x0 = e.clientX, t0 = outro ? ST.meta.outro : ST.meta.sections[i].t; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        if (Math.abs(ev.clientX - x0) > 3) moved = true; if (!moved) return;
        const t = snap(t0 + (ev.clientX - x0) / ST.pps); el.style.left = t * ST.pps + 'px';
        if (outro) ST.meta.outro = t; else ST.meta.sections[i].t = t;
      };
      el.onpointerup = ev => {
        el.onpointermove = el.onpointerup = null;
        if (moved) { if (!outro) ST.meta.sections.sort((a, b) => a.t - b.t); saveMeta(outro ? { outro: ST.meta.outro } : { sections: ST.meta.sections }); drawStudio(); return; }
        menu({ x: ev.clientX, y: ev.clientY }, outro ? [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.outro, true) }, { label: tr('No outro mark'), icon: 'close', danger: true, run: () => { ST.meta.outro = null; saveMeta({ outro: null }); drawStudio(); } }]
          : [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.sections[i].t, true) },
            { label: tr('Rename'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } } },
            { label: tr('Delete'), icon: 'trash', danger: true, run: () => { ST.meta.sections.splice(i, 1); saveMeta({ sections: ST.meta.sections }); drawStudio(); } }]);
      };
    };
    el.ondblclick = async () => { if (outro) return; const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } };
  });
  $('.st-secs').onclick = e => { if (e.target.classList.contains('st-secs')) { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); } };
  // lyric lines: drag to move, edges to re-time, double-click to change the words
  $$('#st-canvas .st-line').forEach(el => {
    const l = ST.song.lines.find(x => x.idx === +el.dataset.idx); if (!l) return;
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const o = { x: e.clientX, s: l.start, e: l.end }; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (Math.abs(ev.clientX - o.x) > 3) moved = true; if (!moved) return;
        if (mode === 'move') { const s2 = snap(o.s + dt); l.start = s2; l.end = s2 + (o.e - o.s); }
        else if (mode === 'l') l.start = Math.min(o.e - 0.2, snap(o.s + dt));
        else l.end = Math.max(o.s + 0.2, snap(o.e + dt));
        el.style.left = l.start * ST.pps + 'px'; el.style.width = Math.max(8, (l.end - l.start) * ST.pps) + 'px';
      };
      el.onpointerup = () => {
        el.onpointermove = el.onpointerup = null;
        if (!moved) { studioSeek(l.start, true); return; }
        api('set_line_times', { id: ST.id, changes: [{ idx: l.idx, start: l.start, end: l.end }] }).catch(err => toast(err.message, 'bad'));
      };
    };
    el.ondblclick = async () => {
      const t = await askText(tr('The words of this line'), l.text); if (t == null || t === l.text) return;
      try { const r = await api('edit_line', { id: ST.id, idx: l.idx, text: t }); Object.assign(l, r); drawStudio(); } catch (err) { toast(err.message, 'bad'); }
    };
  });
}

// ---------- scoring a layer: how much of the melody it hits ----------
async function scoreLayer(i) {
  const l = ST.proj.layers[i]; if (!l) return;
  if (!ST.notes.length) return toast(tr('The melody shows once the song has a karaoke version.'));
  const b = $(`#st-heads .st-head[data-i="${i}"] [data-sc]`); if (b) b.textContent = '…';
  try {
    const p = await api('take_pitch', { id: ST.id, take: l.take });
    const ts = l.trim_start || 0, te = l.trim_end ?? (ST.bufs[l.voice]?.duration || 1e9);
    const pts = p.frames.map((f, k) => [k * p.hop, f / 10]).filter(([t]) => t >= ts && t <= te).map(([t, m]) => [l.at + t - ts, m]);
    let want = 0, hit = 0;
    for (const n of ST.notes) {
      if (n[1] < l.at || n[0] > l.at + (te - ts)) continue;  // only where the layer is
      for (const [t, m] of pts) {
        if (t < n[0] || t > n[1]) continue;
        want++;
        if (m) { const d = Math.abs(((m - n[2]) % 12 + 18) % 12 - 6); if (d <= 1) hit++; }
      }
    }
    ST.scores[i] = want ? Math.round(hit / want * 100) : 0; ST.sel = i; ST.selPitch = pts;
    drawStudio();
  } catch (e) { toast(e.message, 'bad'); drawStudio(); }
}
