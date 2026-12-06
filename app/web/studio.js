// ================================================================ STUDIO
// A song's takes as clips over the music: main vocal, ad-libs, harmonies. Clips sit on lanes; each lane has its
// volume, pan, mute, solo, echo and reverb. Clips can be moved, trimmed, split and faded; new ones are recorded
// over the others, with a click and a count-in. The timeline also holds the song's sections, outro, lyric lines,
// the words' timing and the melody (editable, with a piano and a MIDI keyboard).
// Everything plays in the window (Web Audio); the final mix is made by the app as one file, with the same effects.
const ST = { pps: 40, grid: true };  // pixels per second on the timeline
const LANE_H = 76, SEC_H = 30, LYR_H = 34, WORD_H = 30, NOTE_H = 120, ROW_H = 12;
const SECTION_NAMES = ['Intro', 'Verse 1', 'Pre-chorus', 'Chorus', 'Verse 2', 'Bridge', 'Chorus 2', 'Final chorus', 'Interlude', 'Rap', 'Post-chorus'];
const NOTE_NAMES = ['C', 'C♯', 'D', 'D♯', 'E', 'F', 'F♯', 'G', 'G♯', 'A', 'A♯', 'B'];
const noteName = m => NOTE_NAMES[((m % 12) + 12) % 12] + (Math.floor(m / 12) - 1);
const isBlack = m => [1, 3, 6, 8, 10].includes(((m % 12) + 12) % 12);
// the same room and echo as the exported mix (server.py: REVERB_TAPS, studio_fx)
const REVERB_TAPS = [[0.023, 0.50], [0.037, 0.44], [0.051, 0.40], [0.067, 0.35], [0.083, 0.31], [0.101, 0.27],
  [0.127, 0.23], [0.151, 0.19], [0.179, 0.16], [0.211, 0.13], [0.251, 0.10], [0.293, 0.08]];
const stPref = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('lyricards.st.' + k)); localStorage.setItem('lyricards.st.' + k, JSON.stringify(v)); } catch (e) { return null; } };

async function pageStudio({ id }) {
  const navAt = S.nav;
  let d, song;
  try { [d, song] = await Promise.all([api('studio', { id }), api('song', { id })]); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  player().pause();
  studioStop();
  S.song = song;
  Object.assign(ST, { id, d, song, proj: d.project, bufs: {}, peaks: {}, t: 0, playing: false, dur: song.song.duration || 60, notes: [], notesEdited: false,
    sel: null, selPitch: null, scores: {}, selClip: null, selNote: null, undo: [], redo: [], melEdit: false, midiRec: null,
    click: !!stPref('click'), countin: stPref('countin') ?? true, hearMel: !!stPref('hearMel') });
  let secs = []; try { secs = JSON.parse(song.song.sections || '[]'); } catch (e) { }
  ST.meta = { bpm: song.song.bpm || 0, beat0: song.song.beat0 || 0, key: song.song.song_key || '', outro: song.song.outro ?? null, sections: secs };
  ST.proj.layers.forEach((l, i) => { if (l.name === 'Main vocal') l.name = tr('Main vocal'); if (!l.lane) l.lane = 'L' + i + '-' + Math.random().toString(36).slice(2, 6); });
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
      <button class="st-tog ${ST.click ? 'on' : ''}" id="st-click" title="${tr('A click on every beat (K)')}">${icon('metronome', 17)} ${tr('Click')}</button>
      <button class="st-tog ${ST.countin ? 'on' : ''}" id="st-countin" title="${tr('One bar of clicks before recording starts')}">${tr('Count-in')}</button>
      <span class="st-sep"></span>
      <button class="icon-btn" id="st-undo" title="${tr('Undo')} (Ctrl+Z)">${icon('undo', 20)}</button>
      <button class="icon-btn" id="st-redo" title="${tr('Redo')} (Ctrl+Shift+Z)">${icon('redo', 20)}</button>
      <button class="icon-btn" id="st-split" title="${tr('Split the clip at the playhead')} (S)">${icon('scissors', 20)}</button>
      <span class="spacer"></span>
      <span class="faint">Zoom</span><input type="range" id="st-zoom" min="10" max="400" step="5" value="${ST.pps}" style="width:140px">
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
    <div class="faint" style="margin-top:10px;font-size:13px">${tr('Drag a clip, a lyric line or a word to move it, and its edges to trim or re-time it; the top corners of a clip fade it. Right-click for more. Space plays, R records from here, S splits, Ctrl+Z undoes, Ctrl+wheel zooms.')}</div>
  </div>`;
  $('#back').onclick = () => go('sing', { id });
  $('#st-pp').onclick = () => ST.playing ? studioPause() : studioPlay();
  $('#st-home').onclick = () => studioSeek(0);
  $('#st-zoom').oninput = e => zoomTo(+e.target.value);
  fillRange($('#st-zoom'));
  $('#s-mic').onclick = () => S.mic ? micOff() : micOn();
  $('#s-micset').onclick = e => { e.stopPropagation(); micPop(); };
  $('#s-rec').onclick = () => ST.rec ? studioRecStop() : studioRecStart();
  $('#st-click').onclick = () => { ST.click = !ST.click; stPref('click', ST.click); $('#st-click').classList.toggle('on', ST.click); if (ST.playing && !ST.rec) studioPlay(studioNow()); };
  $('#st-countin').onclick = () => { ST.countin = !ST.countin; stPref('countin', ST.countin); $('#st-countin').classList.toggle('on', ST.countin); };
  $('#st-undo').onclick = stUndo;
  $('#st-redo').onclick = stRedo;
  $('#st-split').onclick = () => splitAt(ST.t);
  $('#st-add').onclick = e => {
    const used = new Set(ST.proj.layers.map(l => l.take));
    const free = ST.d.takes.filter(t => !used.has(t.name));
    if (!free.length) return toast('Every take is already in. Record a new layer with the record button.');
    menu(e.currentTarget, free.map(t => ({ icon: 'record', label: `${new Date(t.created * 1000).toLocaleString()} · ${fmtTime(t.duration)}`, run: () => addLayer(t.name) })));
  };
  $('#st-export').onclick = async () => {
    const b = $('#st-export'); b.disabled = true; const old = b.innerHTML; b.textContent = tr('Making the mix…');
    try {
      const r = await api('studio_export', { id, project: { ...ST.proj, bpm: ST.meta.bpm } });
      toast('The mix is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) });
    } catch (e) { toast(e.message, 'bad'); }
    b.disabled = false; b.innerHTML = old;
  };
  $('#st-bpm').onchange = e => { ST.meta.bpm = Math.max(0, +e.target.value || 0); saveMeta({ bpm: ST.meta.bpm }); drawStudio(); };
  $('#st-tap').onclick = tapTempo;
  $('#st-detect').onclick = () => detectGrid(true);
  $('#st-grid').onchange = e => { ST.grid = e.target.checked; drawStudio(); };
  $('#st-sec-add').onclick = e => menu(e.currentTarget, SECTION_NAMES.map(n => ({ label: tr(n), run: () => { snapshot(); addSection(tr(n)); } }))
    .concat(['-', { label: tr('Other name…'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ''); if (n) { snapshot(); addSection(n); } } }]));
  $('#st-outro').onclick = () => { snapshot(); ST.meta.outro = snap(ST.t); saveMeta({ outro: ST.meta.outro }); drawStudio(); toast(tr('The outro starts here.')); };
  $('#st-scroll').addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    const sc = $('#st-scroll'), r = sc.getBoundingClientRect(), at = (sc.scrollLeft + e.clientX - r.left) / ST.pps;
    zoomTo(ST.pps * (e.deltaY < 0 ? 1.2 : 1 / 1.2), at, e.clientX - r.left);
  }, { passive: false });
  undoButtons();
  drawStudio();
  loadNotes();
  if (!ST.meta.bpm) detectGrid(false);
  await loadBuffers();
}
function zoomTo(pps, at = ST.t, px = null) {
  ST.pps = Math.max(10, Math.min(400, Math.round(pps)));
  const z = $('#st-zoom'); if (z) { z.value = ST.pps; fillRange(z); }
  drawStudio();
  const sc = $('#st-scroll'); if (sc) sc.scrollLeft = Math.max(0, at * ST.pps - (px ?? sc.clientWidth / 3));
}
async function loadNotes() {
  try { const r = await api('notes_of', { id: ST.id }); ST.notes = r.notes || []; ST.notesEdited = !!r.edited; } catch (e) { ST.notes = []; }
  if (S.page === 'studio') drawStudio();
}

// ---------- undo / redo: the clips and lanes, sections and outro, and the melody ----------
function stateNow() { return JSON.stringify({ proj: ST.proj, sections: ST.meta.sections, outro: ST.meta.outro, notes: ST.notes }); }
function snapshot() { ST.undo.push(stateNow()); if (ST.undo.length > 60) ST.undo.shift(); ST.redo = []; undoButtons(); }
function undoButtons() { const u = $('#st-undo'), r = $('#st-redo'); if (u) u.disabled = !ST.undo?.length; if (r) r.disabled = !ST.redo?.length; }
function restore(json) {
  const x = JSON.parse(json), notesBefore = JSON.stringify(ST.notes);
  ST.proj = x.proj; ST.meta.sections = x.sections; ST.meta.outro = x.outro; ST.notes = x.notes;
  saveMeta({ sections: ST.meta.sections, outro: ST.meta.outro });
  if (JSON.stringify(ST.notes) !== notesBefore) saveNotes();
  ST.selClip = null; ST.selNote = null;
  drawStudio(); studioRefresh(); loadBuffers();
}
function stUndo() { if (!ST.undo.length) return; ST.redo.push(stateNow()); restore(ST.undo.pop()); undoButtons(); }
function stRedo() { if (!ST.redo.length) return; ST.undo.push(stateNow()); restore(ST.redo.pop()); undoButtons(); }

// ---------- grid: tempo, beats, key ----------
const beatLen = () => ST.meta.bpm > 0 ? 60 / ST.meta.bpm : 0;
function snap(t, div = 2, free = false) {  // to the nearest half beat (div 2) or finer, when the grid is on
  const b = beatLen(); if (free || !ST.grid || !b) return Math.max(0, t);
  const h = b / div; return Math.max(0, ST.meta.beat0 + Math.round((t - ST.meta.beat0) / h) * h);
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
const sectionEnd = i => ST.meta.sections[i + 1]?.t ?? ST.meta.outro ?? ST.dur;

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
// a soft piano-like tone, for the melody, the keys and a MIDI keyboard; returns a stop(when) function
function synthNote(midi, when = null, dur = null, vol = 0.35) {
  const ctx = studioCtx(); ctx.resume();
  const t = when ?? ctx.currentTime, f = 440 * Math.pow(2, (midi - 69) / 12);
  const g = ctx.createGain(); g.gain.value = 0; g.connect(ctx.destination);
  const oscs = [['triangle', 1, 1], ['sine', 2, 0.25], ['sine', 3, 0.08]].map(([type, mul, amp]) => {
    const o = ctx.createOscillator(); o.type = type; o.frequency.value = f * mul;
    const a = ctx.createGain(); a.gain.value = amp; o.connect(a); a.connect(g); o.start(t); return o;
  });
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.008); g.gain.exponentialRampToValueAtTime(vol * 0.45, t + 0.35);
  const stop = (at = ctx.currentTime) => { g.gain.cancelScheduledValues(at); g.gain.setValueAtTime(g.gain.value || vol * 0.45, at); g.gain.exponentialRampToValueAtTime(0.0001, at + 0.18); oscs.forEach(o => { try { o.stop(at + 0.2); } catch (e) { } }); };
  if (dur != null) { g.gain.setTargetAtTime(vol * 0.3, t + 0.35, 0.4); g.gain.setValueAtTime(vol * 0.3, t + Math.max(0.05, dur)); g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.05, dur) + 0.15); oscs.forEach(o => o.stop(t + Math.max(0.05, dur) + 0.2)); }
  return { stop, oscs };
}
function clickAt(when, accent) {
  const ctx = studioCtx(), o = ctx.createOscillator(), g = ctx.createGain();
  o.frequency.value = accent ? 1600 : 1050; o.type = 'sine';
  g.gain.setValueAtTime(0, when); g.gain.linearRampToValueAtTime(accent ? 0.5 : 0.32, when + 0.002); g.gain.exponentialRampToValueAtTime(0.0001, when + 0.05);
  o.connect(g); g.connect(ctx.destination); o.start(when); o.stop(when + 0.06);
  return o;
}
// plays from song time `from` (below 0: the count-in before the song); clicks over the countIn bar when asked
function studioPlay(from = ST.t, countIn = false) {
  const ctx = studioCtx(); ctx.resume();
  studioStopSources();
  const heard = heardTracks(), t0 = ctx.currentTime + 0.05;
  ST.srcs = [];
  const m = ST.proj.music;
  if (heard(m) && ST.bufs.music && from < ST.bufs.music.duration) {
    const src = ctx.createBufferSource(); src.buffer = ST.bufs.music;
    const g = ctx.createGain(); g.gain.value = m.vol; src.connect(g); g.connect(ctx.destination);
    src.start(t0 + Math.max(0, -from), Math.max(0, from)); ST.srcs.push({ src });
  }
  for (const l of ST.proj.layers) {
    const b = ST.bufs[l.voice]; if (!b || !heard(l)) continue;
    const ts = l.trim_start || 0, te = l.trim_end ?? b.duration, len = te - ts;
    const late = Math.max(0, from - l.at); if (late >= len) continue;
    const when = t0 + Math.max(0, l.at - from), v = l.vol * 1.6;
    const src = ctx.createBufferSource(); src.buffer = b;
    const g = ctx.createGain(); g.channelCount = 1; g.channelCountMode = 'explicit'; g.channelInterpretation = 'speakers';
    // fades: the gain's shape over the clip, from where it starts playing
    const fi = Math.min(len, l.fade_in || 0), fo = Math.min(len, l.fade_out || 0);
    const at = x => when + Math.max(0, x - late), val = x => v * Math.min(fi > 0.01 && x < fi ? x / fi : 1, fo > 0.01 && x > len - fo ? Math.max(0, (len - x) / fo) : 1);
    g.gain.setValueAtTime(val(late), when);
    if (fi > 0.01 && late < fi) g.gain.linearRampToValueAtTime(val(fi), at(fi));
    if (fo > 0.01) { const s = Math.max(late, len - fo); g.gain.setValueAtTime(val(s), at(s)); g.gain.linearRampToValueAtTime(0, at(len)); }
    src.connect(g);
    const out = ctx.createStereoPanner ? ctx.createStereoPanner() : ctx.createGain();
    if (out.pan) out.pan.value = l.pan || 0;
    g.connect(out); out.connect(ctx.destination);
    const taps = [];
    if (l.echo > 0.01) { const d = beatLen() || 0.375; taps.push([d, 0.5 * l.echo], [2 * d, 0.25 * l.echo]); }
    if (l.reverb > 0.01) REVERB_TAPS.forEach(([t, k]) => taps.push([t, k * l.reverb]));
    for (const [t, k] of taps) { const dl = ctx.createDelay(1.5); dl.delayTime.value = t; const tg = ctx.createGain(); tg.gain.value = k; g.connect(dl); dl.connect(tg); tg.connect(out); }
    src.start(when, ts + late, len - late);
    ST.srcs.push({ src });
  }
  // the click: every beat from here (and the bar before, for a count-in)
  const b = beatLen();
  if (b && (ST.click || countIn)) {
    const end = ST.click ? ST.dur : Math.min(ST.dur, from + (countIn ? 4 * b : 0));
    const startK = Math.ceil((from - ST.meta.beat0) / b - 1e-6);
    for (let k = startK; ; k++) {
      const t = ST.meta.beat0 + k * b; if (t > end || k - startK > 2000) break;
      if (!ST.click && t >= from + 4 * b - 1e-3) break;
      ST.srcs.push({ src: clickAt(t0 + (t - from), ((k % 4) + 4) % 4 === 0) });
    }
  }
  // the melody, on the synth
  if (ST.hearMel && ST.notes.length) {
    for (const n of ST.notes) {
      if (n[1] <= from) continue;
      const st = Math.max(n[0], from);
      const v = synthNote(n[2], t0 + (st - from), n[1] - st, 0.22 * (ST.proj.melVol ?? 1));
      v.oscs.forEach(o => ST.srcs.push({ src: o }));
    }
  }
  ST.playing = true; ST.start = { ctx: t0, t: from };
  $('#st-pp').innerHTML = icon('pause', 26);
  studioTick();
}
function studioStopSources() { (ST.srcs || []).forEach(x => { try { x.src.stop(); } catch (e) { } }); ST.srcs = []; }
function studioPause() {
  if (ST.rec) studioRecStop();
  if (ST.playing) ST.t = Math.max(0, studioNow());
  studioStopSources(); ST.playing = false;
  if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26);
}
function studioStop() { studioStopSources(); ST.playing = false; if (ST.rec) studioRecStop(); }
const studioNow = () => ST.playing ? ST.start.t + (ST.ctx.currentTime - ST.start.ctx) : ST.t;
function studioSeek(t, keepScroll) {
  ST.t = Math.max(0, Math.min(ST.dur, t));
  if (ST.playing && !ST.rec) studioPlay(ST.t); else drawHead();
  if (!keepScroll) followHead(true);
}
function studioTick() {
  if (!ST.playing || S.page !== 'studio') return;
  const t = studioNow();
  if (t >= ST.dur) { studioPause(); ST.t = 0; drawHead(); return; }
  if (ST.rec?.stopAt != null && t >= ST.rec.stopAt) studioRecStop();
  if (ST.rec?.startAt != null && !ST.rec.started && t >= ST.rec.startAt) ST.rec.begin();
  ST.t = Math.max(0, t); drawHead(); followHead();
  if (ST.playing) requestAnimationFrame(studioTick);
}
// changing a volume, pan, mute, solo or effect while playing: heard at once (by playing again from here)
function studioRefresh() { saveProject(); if (ST.playing && !ST.rec) studioPlay(studioNow()); }
let projT;
function saveProject() { clearTimeout(projT); projT = setTimeout(() => api('studio_save', { id: ST.id, project: ST.proj }).catch(() => { }), 500); }

// ---------- lanes: the clips of one lane share its name and mixer ----------
function lanes() {
  const out = [];
  ST.proj.layers.forEach((l, i) => { let ln = out.find(x => x.key === l.lane); if (!ln) out.push(ln = { key: l.lane, clips: [] }); ln.clips.push(i); });
  return out;
}
const laneOf = key => ST.proj.layers.filter(l => l.lane === key);
function setLane(key, v) { laneOf(key).forEach(l => Object.assign(l, v)); }

// ---------- drawing ----------
function trackHead(x, i, ln) {
  const isMusic = i < 0, sc = !isMusic && ST.scores[ln.key];
  return `<div class="st-head" data-i="${i}" ${ln ? `data-lane="${esc(ln.key)}"` : ''} style="height:${LANE_H}px">
    <div class="row" style="gap:6px">${isMusic ? `<b>${tr('Music')}</b>` : `<input class="st-name" value="${esc(x.name)}" spellcheck="false">`}
      <span class="spacer"></span>
      ${isMusic ? '' : `<button class="st-btn fx ${x.echo > 0.01 || x.reverb > 0.01 ? 'on' : ''}" data-fx title="${tr('Echo and reverb')}">FX</button>`}
      <button class="st-btn ${x.mute ? 'on' : ''}" data-m title="Mute">M</button><button class="st-btn solo ${x.solo ? 'on' : ''}" data-s title="Solo">S</button>
      ${isMusic ? '' : `<button class="st-btn score ${ST.sel === ln.key ? 'on' : ''}" data-sc title="${tr('Score this layer: your voice over the melody')}">${sc != null && sc !== false ? sc + '%' : '♪'}</button><button class="icon-btn" data-del title="Remove this layer (the take stays)" style="width:26px;height:26px">${icon('close', 14)}</button>`}</div>
    <div class="row st-knobs"><span class="faint">${icon('speaker', 13)}</span><input type="range" data-v min="0" max="150" step="5" value="${Math.round(x.vol * 100)}">
      ${isMusic ? '' : `<span class="faint" title="Left / right">L</span><input type="range" data-p min="-100" max="100" step="10" value="${Math.round((x.pan || 0) * 100)}" class="pan"><span class="faint">R</span>`}</div>
  </div>`;
}
function melRange() {
  if (ST.melEdit && ST.mr) return ST.mr;
  const ms = ST.notes.map(x => x[2]);
  const lo = ms.length ? Math.max(24, Math.min(...ms) - 3) : 55, hi = ms.length ? Math.min(108, Math.max(...ms) + 3) : 79;
  return { lo, hi: Math.max(hi, lo + 12) };
}
const noteH = () => ST.melEdit ? (melRange().hi - melRange().lo + 1) * ROW_H + 8 : NOTE_H;
function notesHead() {
  const sc = ST.sel != null ? ST.scores[ST.sel] : null, H = noteH();
  const info = sc != null ? `<div class="st-score"><b>${sc}%</b> ${tr('of the notes hit')}</div><div class="faint" style="font-size:11px">${esc(laneOf(ST.sel)[0]?.name || '')}</div>`
    : `<div class="faint" style="font-size:11px">${ST.melEdit ? tr('Drag notes to move or re-pitch them, their right edge to lengthen; double-click to add one, Delete removes it.') : tr('The melody to sing. Score a layer to see your voice over it.')}</div>`;
  const tools = `<div class="row st-mel-tools">
      <button class="st-tog small ${ST.melEdit ? 'on' : ''}" id="st-mel-edit" title="${tr('Fix the melody: a piano roll, with a MIDI keyboard if one is plugged in')}">${icon('piano', 15)} ${tr('Edit')}</button>
      <button class="st-tog small ${ST.hearMel ? 'on' : ''}" id="st-mel-hear" title="${tr('Hear the melody on a piano while it plays')}">${icon('speaker', 14)} ${tr('Hear')}</button>
      ${ST.notesEdited ? `<button class="st-tog small" id="st-mel-reset" title="${tr('Go back to the melody worked out from the singer')}">${icon('undo', 14)}</button>` : ''}</div>
    ${ST.melEdit ? `<div class="row st-mel-tools"><button class="st-tog small ${ST.midiRec ? 'rec' : ''}" id="st-midi-rec" title="${tr('Play notes on a MIDI keyboard while the song plays: they are added to the melody')}">${icon('record', 14)} ${tr('MIDI notes')}</button><span class="faint" id="st-midi-name" style="font-size:11px">${esc(ST.midiName || '')}</span></div>` : ''}`;
  let keys = '';
  if (ST.melEdit) {
    const { lo, hi } = melRange();
    for (let m = hi; m >= lo; m--) keys += `<div class="pk ${isBlack(m) ? 'b' : 'w'}" data-k="${m}" style="height:${ROW_H}px">${m % 12 === 0 ? noteName(m) : ''}</div>`;
  }
  return `<div class="st-lyr-h st-notes-h" style="height:${H}px"><div style="flex:1;min-width:0">${tools}<div style="margin-top:6px">${tr('Notes')} ${info}</div></div>${ST.melEdit ? `<div class="st-piano">${keys}</div>` : ''}</div>`;
}
function drawStudio() {
  if (!$('#st-canvas')) return;
  const W = Math.ceil(ST.dur * ST.pps) + 200, lines = ST.song.lines.filter(l => l.start != null);
  const LN = lanes();
  $('#st-heads').innerHTML = `<div class="st-ruler-h"></div><div class="st-lyr-h faint" style="height:${SEC_H}px">${tr('Sections')}</div>
    <div class="st-lyr-h faint" style="height:${LYR_H}px">${tr('Lyrics')}</div>
    <div class="st-lyr-h faint" style="height:${WORD_H}px">${tr('Words')}</div>
    ${notesHead()}`
    + trackHead(ST.proj.music, -1) + LN.map(ln => trackHead(ST.proj.layers[ln.clips[0]], ln.clips[0], ln)).join('');
  const tick = ST.pps >= 120 ? 0.5 : ST.pps >= 60 ? 1 : ST.pps >= 25 ? 5 : 10;
  let ruler = '';
  for (let t = 0; t <= ST.dur; t += tick) ruler += `<span style="left:${t * ST.pps}px">${tick < 1 && t % 1 ? '' : fmtTime(t)}</span>`;
  $('#st-canvas').style.width = W + 'px';
  $('#st-canvas').innerHTML = `<div class="st-ruler" id="st-ruler">${ruler}</div>
    ${gridHtml(W)}
    <div class="st-secs" style="height:${SEC_H}px">${ST.meta.sections.map((x, i) => `<div class="st-sec" data-i="${i}" style="left:${x.t * ST.pps}px">${esc(x.name)}</div>`).join('')}${ST.meta.outro != null ? `<div class="st-sec outro" style="left:${ST.meta.outro * ST.pps}px">${tr('Outro')}</div>` : ''}</div>
    <div class="st-lyr" style="height:${LYR_H}px">${lines.map(l => `<div class="st-line" data-idx="${l.idx}" style="left:${l.start * ST.pps}px;width:${Math.max(8, (l.end - l.start) * ST.pps)}px" title="${esc(l.text)}"><span lang="${ST.song.song.lang}">${esc(l.text)}</span><i class="edge l"></i><i class="edge r"></i></div>`).join('')}</div>
    <div class="st-words" style="height:${WORD_H}px">${wordsHtml(lines)}</div>
    <div class="st-noteslane ${ST.melEdit ? 'edit' : ''}" style="height:${noteH()}px">${notesSvg(W)}</div>
    <div class="st-lane" style="height:${LANE_H}px"><div class="st-clip music" style="left:0;width:${ST.dur * ST.pps}px"><canvas data-k="music"></canvas></div></div>
    ${LN.map(ln => `<div class="st-lane" data-lane="${esc(ln.key)}" style="height:${LANE_H}px">${ln.clips.map(i => {
      const l = ST.proj.layers[i], b = ST.bufs[l.voice], full = b ? b.duration : 0, te = l.trim_end ?? full, len = Math.max(0.2, te - (l.trim_start || 0));
      return `<div class="st-clip ${l.mute ? 'muted' : ''} ${ST.selClip === i ? 'sel' : ''}" data-i="${i}" style="left:${l.at * ST.pps}px;width:${len * ST.pps}px">
        <span class="st-cname">${esc(l.name)}</span><canvas data-k="${esc(l.voice)}" data-i="${i}"></canvas><i class="edge l"></i><i class="edge r"></i>
        <i class="fh in" title="${tr('Fade in')}" style="left:${Math.min(len, l.fade_in || 0) * ST.pps}px"></i><i class="fh out" title="${tr('Fade out')}" style="right:${Math.min(len, l.fade_out || 0) * ST.pps}px"></i></div>`;
    }).join('')}</div>`).join('')}
    <div class="st-head-line" id="st-head"></div>`;
  $$('#st-canvas canvas').forEach(drawWave);
  bindStudio();
  bindTimeline();
  bindWords();
  bindNotes();
  drawHead();
}
function gridHtml(W) {
  const b = beatLen(); if (!ST.grid || !b) return '';
  const bp = b * ST.pps, off = ((ST.meta.beat0 % b) + b) % b * ST.pps, top = 26;
  if (bp < 4) return '';
  return `<div class="st-grid" style="top:${top}px;width:${W}px;background-size:${bp * 4}px 100%, ${bp}px 100%;background-position-x:${(ST.meta.beat0 * ST.pps) % (bp * 4)}px, ${off}px"></div>`;
}
function notesSvg(W) {
  const n = ST.notes;
  if (!n.length && !ST.melEdit) return `<div class="faint st-empty-lane">${ST.song.song.kara ? tr('Working out the melody…') : tr('The melody shows once the song has a karaoke version.')}</div>`;
  const { lo, hi } = melRange(), H = noteH() - 8;
  let y, rh, out = '';
  if (ST.melEdit) {
    y = m => 4 + (hi - m) * ROW_H + ROW_H / 2; rh = ROW_H - 2;
    for (let m = hi; m >= lo; m--) if (isBlack(m) || m % 12 === 0) out += `<rect class="${isBlack(m) ? 'row-b' : 'row-c'}" x="0" y="${4 + (hi - m) * ROW_H}" width="${W}" height="${ROW_H}"/>`;
  } else {
    y = m => 4 + (hi - m) / (hi - lo) * H; rh = Math.max(3, H / (hi - lo) * 0.8);
  }
  out += n.map((x, i) => `<rect class="nt ${ST.selNote === i ? 'sel' : ''}" data-n="${i}" x="${(x[0] * ST.pps).toFixed(1)}" y="${(y(x[2]) - rh / 2).toFixed(1)}" width="${Math.max(3, (x[1] - x[0]) * ST.pps).toFixed(1)}" height="${rh.toFixed(1)}" rx="${Math.min(4, rh / 2).toFixed(1)}"><title>${noteName(x[2])}</title></rect>`).join('');
  if (ST.selPitch && !ST.melEdit) {  // your voice, moved to the octave of the melody where it is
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
  return `<svg width="${W}" height="${noteH()}" class="st-notes">${out}</svg>`;
}
function drawWave(cv) {
  const k = cv.dataset.k, pk = ST.peaks[k]; if (!pk) return;
  const i = cv.dataset.i != null ? +cv.dataset.i : null, l = i != null ? ST.proj.layers[i] : null;
  const ts = l ? (l.trim_start || 0) : 0, te = l ? (l.trim_end ?? ST.bufs[k].duration) : ST.bufs[k].duration;
  const w = Math.max(1, Math.round((te - ts) * ST.pps)), h = LANE_H - 12, dpr = window.devicePixelRatio || 1;
  cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + 'px'; cv.style.height = h + 'px';
  const c = cv.getContext('2d'); c.scale(dpr, dpr);
  c.fillStyle = getComputedStyle(cv.parentElement).color;
  const per = 0.02, len = te - ts, fi = l ? Math.min(len, l.fade_in || 0) : 0, fo = l ? Math.min(len, l.fade_out || 0) : 0;
  for (let x = 0; x < w; x++) {
    const a = Math.floor((ts + x / ST.pps) / per), b = Math.max(a + 1, Math.floor((ts + (x + 1) / ST.pps) / per));
    let m = 0; for (let j = a; j < b && j < pk.length; j++) if (pk[j] > m) m = pk[j];
    const s = x / ST.pps, f = Math.min(fi > 0.01 && s < fi ? s / fi : 1, fo > 0.01 && s > len - fo ? (len - s) / fo : 1);
    const y = Math.max(1, Math.sqrt(m) * h * 0.95 * f);
    c.fillRect(x, (h - y) / 2, 1, y);
  }
  if (fi > 0.01 || fo > 0.01) {  // the fade's line
    c.strokeStyle = c.fillStyle; c.globalAlpha = 0.7; c.lineWidth = 1.2; c.beginPath();
    if (fi > 0.01) { c.moveTo(0, h); c.lineTo(fi * ST.pps, 0); }
    if (fo > 0.01) { c.moveTo(w - fo * ST.pps, 0); c.lineTo(w, h); }
    c.stroke();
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
  // lane controls (they apply to every clip of the lane)
  $$('#st-heads .st-head').forEach(h => {
    const i = +h.dataset.i, key = h.dataset.lane, x = i < 0 ? ST.proj.music : ST.proj.layers[i];
    const set = v => { if (key) setLane(key, v); else Object.assign(x, v); };
    $('[data-m]', h).onclick = () => { snapshot(); set({ mute: !x.mute }); drawStudio(); studioRefresh(); };
    $('[data-s]', h).onclick = () => { snapshot(); set({ solo: !x.solo }); drawStudio(); studioRefresh(); };
    $$('input[type=range]', h).forEach(r => { fillRange(r); r.addEventListener('pointerdown', snapshot); });
    $('[data-v]', h).oninput = e => { set({ vol: +e.target.value / 100 }); fillRange(e.target); liveGain(); saveProject(); };
    $('[data-v]', h).onchange = () => studioRefresh();
    if ($('[data-p]', h)) { $('[data-p]', h).oninput = e => { set({ pan: +e.target.value / 100 }); fillRange(e.target); saveProject(); }; $('[data-p]', h).onchange = () => studioRefresh(); }
    if ($('.st-name', h)) $('.st-name', h).onchange = e => { snapshot(); set({ name: e.target.value.trim() || x.name }); drawStudio(); saveProject(); };
    if ($('[data-del]', h)) $('[data-del]', h).onclick = () => { snapshot(); ST.proj.layers = ST.proj.layers.filter(l => l.lane !== key); delete ST.scores[key]; if (ST.sel === key) { ST.sel = null; ST.selPitch = null; } ST.selClip = null; drawStudio(); studioRefresh(); };
    if ($('[data-sc]', h)) $('[data-sc]', h).onclick = () => scoreLane(key);
    if ($('[data-fx]', h)) $('[data-fx]', h).onclick = e => fxPop(e.currentTarget, key);
  });
  // the ruler and the lyrics: jump there
  const seekAt = e => { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); };
  $('#st-ruler').onclick = seekAt;
  $('.st-lyr').onclick = seekAt;
  $$('#st-canvas .st-lane[data-lane]').forEach(ln => ln.onclick = e => { if (e.target === ln) { ST.selClip = null; $$('.st-clip.sel').forEach(c => c.classList.remove('sel')); seekAt(e); } });
  // clips: drag to move, an edge to trim, a top corner to fade; click selects; right-click for more
  $$('#st-canvas .st-clip[data-i]').forEach(cl => {
    cl.oncontextmenu = e => { e.preventDefault(); clipMenu(+cl.dataset.i, e); };
    cl.onpointerdown = e => {
      if (e.button !== 0) return;
      const i = +cl.dataset.i, l = ST.proj.layers[i], b = ST.bufs[l.voice]; if (!b) return;
      const c = e.target.classList, mode = c.contains('in') ? 'fi' : c.contains('out') ? 'fo' : c.contains('l') ? 'l' : c.contains('r') ? 'r' : 'move';
      const o = { x: e.clientX, at: l.at, ts: l.trim_start || 0, te: l.trim_end ?? b.duration, fi: l.fade_in || 0, fo: l.fade_out || 0, moved: false };
      const free = e.altKey;  // Alt: no snapping
      cl.setPointerCapture(e.pointerId);
      cl.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps;
        if (!o.moved && Math.abs(ev.clientX - o.x) > 2) { o.moved = true; snapshot(); }
        if (!o.moved) return;
        const len = o.te - o.ts;
        if (mode === 'move') l.at = snap(o.at + dt, 4, free);
        else if (mode === 'l') { const ts = Math.max(0, Math.min(o.te - 0.2, snap(o.at + dt, 4, free) - o.at + o.ts)); l.at = o.at + (ts - o.ts); l.trim_start = ts; }
        else if (mode === 'r') l.trim_end = Math.min(b.duration, Math.max(o.ts + 0.2, snap(o.at + (o.te - o.ts) + dt, 4, free) - o.at + o.ts));
        else if (mode === 'fi') l.fade_in = Math.max(0, Math.min(len - (l.fade_out || 0), o.fi + dt));
        else l.fade_out = Math.max(0, Math.min(len - (l.fade_in || 0), o.fo - dt));
        const nl = (l.trim_end ?? b.duration) - (l.trim_start || 0);
        cl.style.left = (l.at * ST.pps) + 'px';
        cl.style.width = (nl * ST.pps) + 'px';
        $('.fh.in', cl).style.left = Math.min(nl, l.fade_in || 0) * ST.pps + 'px';
        $('.fh.out', cl).style.right = Math.min(nl, l.fade_out || 0) * ST.pps + 'px';
        if (mode !== 'move') drawWave($('canvas', cl));
      };
      cl.onpointerup = () => {
        cl.onpointermove = null;
        if (o.moved) { studioRefresh(); return; }
        ST.selClip = i; $$('.st-clip.sel').forEach(c => c.classList.remove('sel')); cl.classList.add('sel');
      };
    };
  });
}
function clipMenu(i, e) {
  const l = ST.proj.layers[i]; ST.selClip = i;
  const r = $('#st-canvas').getBoundingClientRect(), at = (e.clientX - r.left) / ST.pps;
  menu({ x: e.clientX, y: e.clientY }, [
    { icon: 'scissors', label: tr('Split here'), run: () => splitClip(i, snap(at, 4, e.altKey)) },
    { icon: 'plus', label: tr('Duplicate after it'), run: () => { snapshot(); const b = ST.bufs[l.voice], len = (l.trim_end ?? b.duration) - (l.trim_start || 0); ST.proj.layers.push({ ...l, at: l.at + len }); drawStudio(); studioRefresh(); } },
    { icon: 'close', label: tr('No fades'), run: () => { snapshot(); l.fade_in = 0; l.fade_out = 0; drawStudio(); studioRefresh(); } },
    { icon: 'sliders', label: tr('Echo and reverb…'), run: () => fxPop($(`#st-heads .st-head[data-lane="${CSS.escape(l.lane)}"] [data-fx]`), l.lane) },
    '-',
    { icon: 'trash', label: tr('Delete this clip'), danger: true, run: () => deleteClip(i) }]);
}
function splitClip(i, t) {
  const l = ST.proj.layers[i], b = ST.bufs[l.voice]; if (!b) return false;
  const ts = l.trim_start || 0, te = l.trim_end ?? b.duration, cut = ts + (t - l.at);
  if (cut <= ts + 0.05 || cut >= te - 0.05) return false;
  snapshot();
  const right = { ...l, at: t, trim_start: cut, trim_end: te, fade_in: 0 };
  l.trim_end = cut; l.fade_out = 0;
  ST.proj.layers.splice(i + 1, 0, right);
  ST.selClip = i + 1;
  drawStudio(); studioRefresh();
  return true;
}
function splitAt(t) {
  const under = ST.proj.layers.map((l, i) => i).filter(i => { const l = ST.proj.layers[i], b = ST.bufs[l.voice]; if (!b) return false; const len = (l.trim_end ?? b.duration) - (l.trim_start || 0); return l.at < t && t < l.at + len; });
  const i = under.includes(ST.selClip) ? ST.selClip : under[under.length - 1];
  if (i == null || !splitClip(i, t)) toast(tr('Put the playhead over a clip to split it.'));
}
function deleteClip(i) {
  snapshot(); ST.proj.layers.splice(i, 1); ST.selClip = null; drawStudio(); studioRefresh();
}
function fxPop(anchor, key) {
  $$('.vlook-pop').forEach(x => x.remove());
  if (!anchor) return;
  const x = laneOf(key)[0]; if (!x) return;
  const pop = document.createElement('div'); pop.className = 'vlook-pop st-fx-pop';
  pop.innerHTML = `<div class="t">${tr('Echo')} <span class="mono faint" id="fx-ev">${Math.round((x.echo || 0) * 100)}%</span></div><input type="range" id="fx-e" min="0" max="100" step="5" value="${Math.round((x.echo || 0) * 100)}">
    <div class="faint" style="margin:2px 0 10px">${tr('Two repeats, a beat apart')}</div>
    <div class="t">${tr('Reverb')} <span class="mono faint" id="fx-rv">${Math.round((x.reverb || 0) * 100)}%</span></div><input type="range" id="fx-r" min="0" max="100" step="5" value="${Math.round((x.reverb || 0) * 100)}">
    <div class="faint" style="margin-top:2px">${tr('A room around the voice. The exported mix has the same.')}</div>`;
  document.body.appendChild(pop);
  const r = anchor.getBoundingClientRect();
  Object.assign(pop.style, { position: 'fixed', left: Math.min(innerWidth - 280, r.left) + 'px', top: (r.bottom + 6) + 'px', bottom: 'auto', transform: 'none', width: '260px', zIndex: 60 });
  $$('input[type=range]', pop).forEach(fillRange);
  let snapped = false;
  const ch = (k, el, lab) => { if (!snapped) { snapshot(); snapped = true; } setLane(key, { [k]: +el.value / 100 }); fillRange(el); $(lab, pop).textContent = el.value + '%'; saveProject(); };
  $('#fx-e', pop).oninput = e => ch('echo', e.target, '#fx-ev');
  $('#fx-r', pop).oninput = e => ch('reverb', e.target, '#fx-rv');
  $$('input', pop).forEach(el => el.onchange = () => { studioRefresh(); const b = $(`#st-heads .st-head[data-lane="${CSS.escape(key)}"] [data-fx]`); if (b) b.classList.toggle('on', x.echo > 0.01 || x.reverb > 0.01); });
  pop.onclick = e => e.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
function liveGain() {  // a volume heard at once, without starting over
  if (!ST.playing || ST.rec) return;
  clearTimeout(ST.gT); ST.gT = setTimeout(() => studioPlay(studioNow()), 120);
}
async function addLayer(take, name, place) {
  const l = await api('studio_layer', { id: ST.id, take, name: name || tr('Layer') + ' ' + (lanes().length + 1) });
  l.lane = 'L' + Date.now().toString(36);
  if (place) Object.assign(l, place(l));
  snapshot();
  ST.proj.layers.push(l);
  drawStudio(); saveProject();
  await loadBuffers();
  return l;
}

// ---------- recording a new layer ----------
// The mix plays from where you are (a bar earlier with a count-in) while the microphone records; the new take
// becomes a layer at that place. From a section's menu: that section only (it stops at the section's end).
async function studioRecStart(opts = {}) {
  if (!S.mic && !(await micOn())) return;
  if (ST.playing) studioPause();
  const from = opts.from ?? ST.t, b = beatLen(), pre = ST.countin && b ? 4 * b : 0;
  const recFrom = Math.max(0, from - pre);  // the take starts here (the count-in is trimmed off)
  const playFrom = from - pre;              // below 0: the count-in plays before the song
  const rec = ST.rec = { from, recFrom, stopAt: opts.to ?? null, t0: 0, started: false };
  const markOn = () => { $('#s-rec').classList.add('on'); };
  if (S.mic.native) {
    rec.native = true;
    rec.begin = async (start = Math.max(0, studioNow())) => {
      rec.started = true; rec.t0 = performance.now(); rec.recFrom = start;
      const ctx = studioCtx();
      try { await api('mic_record_start', { id: ST.id, start, out_latency: (ctx.baseLatency || 0) + (ctx.outputLatency || 0) }); }
      catch (e) { ST.rec = null; studioPause(); toast(e.message, 'bad'); }
    };
    if (playFrom >= 0) { await rec.begin(recFrom); if (!ST.rec) return; studioPlay(playFrom, pre > 0); }
    else { rec.startAt = 0; studioPlay(playFrom, true); }
    markOn();
    return;
  }
  const m = S.mic, mr = new MediaRecorder(m.rec.stream), chunks = [];
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  Object.assign(rec, { rec: mr, chunks });
  const lat = () => (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (ST.ctx?.baseLatency || 0) + (ST.ctx?.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
  if (playFrom >= 0) {
    mr.onstart = () => { rec.started = true; rec.t0 = performance.now(); rec.offset = lat(); studioPlay(playFrom, pre > 0); };
    mr.start(1000);
  } else {  // the count-in comes before the song: start writing when the song starts
    rec.startAt = 0;
    rec.begin = () => { rec.started = true; mr.onstart = () => { rec.t0 = performance.now(); rec.recFrom = Math.max(0, studioNow()); rec.offset = lat(); }; mr.start(1000); };
    studioPlay(playFrom, true);
  }
  markOn();
}
async function studioRecStop() {
  const r = ST.rec; if (!r) return;
  ST.rec = null;
  $('#s-rec')?.classList.remove('on');
  if (ST.playing) { ST.t = Math.max(0, studioNow()); studioStopSources(); ST.playing = false; if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26); }
  if (!r.started) return;
  const dur = (performance.now() - r.t0) / 1000;
  // the take starts at recFrom; what's before `from` (the count-in) is trimmed off
  const place = l => { const skip = Math.max(0, r.from - r.recFrom); return { at: r.from, trim_start: (l.trim_start || 0) + skip }; };
  const name = tr('Layer') + ' ' + (lanes().length + 1);
  if (r.native) {
    if (dur < 1.5) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop'); if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn();
      ST.d.takes.unshift(t);
      await addLayer(t.name, name, place);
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
    const t = await api('save_take', { id: ST.id, token, start: r.recFrom, offset: r.offset, duration: dur });
    if (t.bleed > 0.25) bleedWarn();
    ST.d.takes.unshift(t);
    await addLayer(t.name, name, place);
    toast('New layer added.');
  } catch (e) { toast(e.message, 'bad'); }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'studio' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
  if (e.code === 'Space') { e.preventDefault(); $('#st-pp').click(); }
  else if (mod && k === 'z') { e.preventDefault(); e.shiftKey ? stRedo() : stUndo(); }
  else if (mod && k === 'y') { e.preventDefault(); stRedo(); }
  else if (mod) return;
  else if (k === 'r') $('#s-rec').click();
  else if (k === 'm') $('#s-mic').click();
  else if (k === 'k') $('#st-click').click();
  else if (k === 's') splitAt(ST.t);
  else if (e.key === 'Delete' || e.key === 'Backspace') {
    if (ST.melEdit && ST.selNote != null) { snapshot(); ST.notes.splice(ST.selNote, 1); ST.selNote = null; saveNotes(); drawStudio(); }
    else if (ST.selClip != null) deleteClip(ST.selClip);
    else return;
  }
  else if (e.key === 'Home') studioSeek(0);
  else return;
  e.stopImmediatePropagation();
}, true);

// ---------- the timeline's own rows: sections, the outro, lyric lines ----------
function bindTimeline() {
  // sections: drag to move; click for jump / record / rename / delete
  $$('#st-canvas .st-sec').forEach(el => {
    const outro = el.classList.contains('outro'), i = +el.dataset.i;
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const x0 = e.clientX, t0 = outro ? ST.meta.outro : ST.meta.sections[i].t; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        if (!moved && Math.abs(ev.clientX - x0) > 3) { moved = true; snapshot(); } if (!moved) return;
        const t = snap(t0 + (ev.clientX - x0) / ST.pps); el.style.left = t * ST.pps + 'px';
        if (outro) ST.meta.outro = t; else ST.meta.sections[i].t = t;
      };
      el.onpointerup = ev => {
        el.onpointermove = el.onpointerup = null;
        if (moved) { if (!outro) ST.meta.sections.sort((a, b) => a.t - b.t); saveMeta(outro ? { outro: ST.meta.outro } : { sections: ST.meta.sections }); drawStudio(); return; }
        menu({ x: ev.clientX, y: ev.clientY }, outro ? [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.outro, true) }, { label: tr('No outro mark'), icon: 'close', danger: true, run: () => { snapshot(); ST.meta.outro = null; saveMeta({ outro: null }); drawStudio(); } }]
          : [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.sections[i].t, true) },
            { label: tr('Record this section'), icon: 'record', run: () => { ST.t = ST.meta.sections[i].t; studioRecStart({ from: ST.meta.sections[i].t, to: sectionEnd(i) }); } },
            { label: tr('Rename'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { snapshot(); ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } } },
            { label: tr('Delete'), icon: 'trash', danger: true, run: () => { snapshot(); ST.meta.sections.splice(i, 1); saveMeta({ sections: ST.meta.sections }); drawStudio(); } }]);
      };
    };
    el.ondblclick = async () => { if (outro) return; const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { snapshot(); ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } };
  });
  $('.st-secs').onclick = e => { if (e.target.classList.contains('st-secs')) { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); } };
  // lyric lines: drag to move, edges to re-time, double-click to change the words
  $$('#st-canvas .st-line').forEach(el => {
    const l = ST.song.lines.find(x => x.idx === +el.dataset.idx); if (!l) return;
    el.oncontextmenu = e => { e.preventDefault(); lineMenu(l, e); };
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const o = { x: e.clientX, s: l.start, e: l.end, kt: JSON.stringify(l.kt || []) }; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (Math.abs(ev.clientX - o.x) > 3) moved = true; if (!moved) return;
        if (mode === 'move') { const s2 = snap(o.s + dt, 2, ev.altKey); l.start = s2; l.end = s2 + (o.e - o.s); }
        else if (mode === 'l') l.start = Math.min(o.e - 0.2, snap(o.s + dt, 2, ev.altKey));
        else l.end = Math.max(o.s + 0.2, snap(o.e + dt, 2, ev.altKey));
        el.style.left = l.start * ST.pps + 'px'; el.style.width = Math.max(8, (l.end - l.start) * ST.pps) + 'px';
      };
      el.onpointerup = () => {
        el.onpointermove = el.onpointerup = null;
        if (!moved) { studioSeek(l.start, true); return; }
        // the words go with the line (moved: shifted; stretched: spread again by the app)
        if (mode === 'move') { const d = l.start - o.s; l.kt = JSON.parse(o.kt).map(seg => seg.map(([a, b]) => [a + d, b + d])); }
        api('set_line_times', { id: ST.id, changes: [{ idx: l.idx, start: l.start, end: l.end }] }).then(() => mode === 'move' ? drawStudio() : refreshLines()).catch(err => toast(err.message, 'bad'));
      };
    };
    el.ondblclick = async () => {
      const t = await askText(tr('The words of this line'), l.text); if (t == null || t === l.text) return;
      try { const r = await api('edit_line', { id: ST.id, idx: l.idx, text: t }); Object.assign(l, r); await refreshLines(); } catch (err) { toast(err.message, 'bad'); }
    };
  });
}
async function refreshLines() {
  try { const s = await api('song', { id: ST.id }); ST.song.lines = s.lines; S.song = s; ST.song = s; } catch (e) { }
  if (S.page === 'studio') drawStudio();
}
function lineMenu(l, e) {
  menu({ x: e.clientX, y: e.clientY }, [
    { label: tr('Jump here'), icon: 'play', run: () => studioSeek(l.start, true) },
    { label: tr('Change the words…'), icon: 'edit', run: () => $(`.st-line[data-idx="${l.idx}"]`)?.dispatchEvent(new MouseEvent('dblclick')) },
    ...(l.kt_hand ? [{ label: tr('Words back to automatic timing'), icon: 'undo', run: async () => { await api('set_word_times', { id: ST.id, idx: l.idx, words: null }); refreshLines(); } }] : [])]);
}

// ---------- the words of each line: when each one is sung (the karaoke fill) ----------
function wordSpans(l) {  // per seg: [start, end] or null (punctuation, spaces)
  return (l.segs || []).map((sg, si) => { const k = l.kt?.[si]; return k && k.length ? [k[0][0], k[k.length - 1][1]] : null; });
}
function wordsHtml(lines) {
  if (ST.pps < 25) return `<div class="faint st-empty-lane" style="padding:7px 12px">${tr('Zoom in to time the words.')}</div>`;
  return lines.map(l => wordSpans(l).map((w, si) => w ? `<div class="st-word ${l.kt_hand ? 'hand' : ''}" data-idx="${l.idx}" data-si="${si}" style="left:${w[0] * ST.pps}px;width:${Math.max(4, (w[1] - w[0]) * ST.pps)}px" title="${esc(l.segs[si].t)}"><span lang="${ST.song.song.lang}">${esc(l.segs[si].t)}</span><i class="edge l"></i><i class="edge r"></i></div>` : '').join('')).join('');
}
function bindWords() {
  $$('#st-canvas .st-word').forEach(el => {
    const l = ST.song.lines.find(x => x.idx === +el.dataset.idx), si = +el.dataset.si; if (!l) return;
    el.oncontextmenu = e => { e.preventDefault(); lineMenu(l, e); };
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const spans = wordSpans(l), w = spans[si], mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const prev = spans.slice(0, si).reverse().find(Boolean), next = spans.slice(si + 1).find(Boolean);
      const lo = prev ? prev[0] + 0.03 : l.start - 2, hi = next ? next[1] - 0.03 : l.end + 2;
      const o = { x: e.clientX, a: w[0], b: w[1] }; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (Math.abs(ev.clientX - o.x) > 2) moved = true; if (!moved) return;
        if (mode === 'move') { const d = Math.max(lo - o.a, Math.min(hi - o.b, dt)); w[0] = o.a + d; w[1] = o.b + d; }
        else if (mode === 'l') w[0] = Math.max(lo, Math.min(o.b - 0.03, o.a + dt));
        else w[1] = Math.min(hi, Math.max(o.a + 0.03, o.b + dt));
        // the neighbours give way: a word can't overlap the next one
        if (prev && prev[1] > w[0]) prev[1] = w[0];
        if (next && next[0] < w[1]) next[0] = w[1];
        el.style.left = w[0] * ST.pps + 'px'; el.style.width = Math.max(4, (w[1] - w[0]) * ST.pps) + 'px';
      };
      el.onpointerup = () => {
        el.onpointermove = el.onpointerup = null;
        if (!moved) { studioSeek(w[0], true); return; }
        const words = spans.map(x => x ? [Math.round(x[0] * 1000) / 1000, Math.round(x[1] * 1000) / 1000] : null);
        // the same even spread over each word's characters as the app, so the karaoke shows it right away
        l.kt = (l.segs || []).map((sg, k) => { const x = words[k], n = l.kt?.[k]?.length || 0; return x && n ? Array.from({ length: n }, (_, j) => [x[0] + (x[1] - x[0]) * j / n, x[0] + (x[1] - x[0]) * (j + 1) / n]) : (l.kt?.[k] || []); });
        l.kt_hand = true;
        api('set_word_times', { id: ST.id, idx: l.idx, words }).catch(err => toast(err.message, 'bad'));
        drawStudio();
      };
    };
  });
}

// ---------- the melody: a piano roll ----------
let notesT;
function saveNotes() { clearTimeout(notesT); notesT = setTimeout(async () => { try { const r = await api('notes_save', { id: ST.id, notes: ST.notes }); ST.notesEdited = r.edited; } catch (e) { toast(e.message, 'bad'); } }, 400); }
function bindNotes() {
  $('#st-mel-edit') && ($('#st-mel-edit').onclick = () => { ST.melEdit = !ST.melEdit; ST.mr = null; ST.mr = ST.melEdit ? melRange() : null; ST.selNote = null; if (ST.melEdit) midiOn(); drawStudio(); });
  $('#st-mel-hear') && ($('#st-mel-hear').onclick = () => { ST.hearMel = !ST.hearMel; stPref('hearMel', ST.hearMel); drawStudio(); if (ST.playing && !ST.rec) studioPlay(studioNow()); });
  $('#st-mel-reset') && ($('#st-mel-reset').onclick = async () => {
    if (!(await confirmSheet(tr('Go back to the detected melody?'), tr('Your changes to the notes are removed.'), tr('Go back'), true))) return;
    snapshot(); const r = await api('notes_save', { id: ST.id, notes: null }); ST.notes = r.notes; ST.notesEdited = false; drawStudio();
  });
  $('#st-midi-rec') && ($('#st-midi-rec').onclick = () => { ST.midiRec = ST.midiRec ? null : {}; drawStudio(); if (ST.midiRec && !ST.midi) toast(tr('No MIDI keyboard found. Plug one in, then turn Edit off and on.')); });
  $$('.st-piano .pk').forEach(k => k.onpointerdown = e => { e.preventDefault(); const v = synthNote(+k.dataset.k); k.classList.add('down'); const up = () => { v.stop(); k.classList.remove('down'); removeEventListener('pointerup', up); }; addEventListener('pointerup', up); });
  const lane = $('.st-noteslane.edit'); if (!lane) return;
  const { hi } = melRange();
  const svg = $('svg', lane);
  const pos = e => { const r = svg.getBoundingClientRect(); return { t: (e.clientX - r.left) / ST.pps, m: Math.round(hi - (e.clientY - r.top - 4 - ROW_H / 2) / ROW_H) }; };
  svg.ondblclick = e => {
    if (e.target.classList.contains('nt')) return;
    const p = pos(e), b = beatLen(), len = b ? b / 2 : 0.3, s = snap(p.t, 4, e.altKey);
    snapshot(); ST.notes.push([s, s + len, p.m]); ST.notes.sort((a, c) => a[0] - c[0]);
    ST.selNote = ST.notes.findIndex(n => n[0] === s && n[2] === p.m); synthNote(p.m, null, 0.3);
    saveNotes(); drawStudio();
  };
  $$('rect.nt', svg).forEach(r => r.onpointerdown = e => {
    if (e.button !== 0) return;
    e.stopPropagation();
    const i = +r.dataset.n, n = ST.notes[i], p0 = pos(e), box = r.getBoundingClientRect();
    const mode = e.clientX > box.right - 6 ? 'len' : 'move', o = [...n];
    let moved = false, lastM = n[2];
    ST.selNote = i; $$('rect.nt.sel', svg).forEach(x => x.classList.remove('sel')); r.classList.add('sel');
    synthNote(n[2], null, 0.25);
    r.setPointerCapture(e.pointerId);
    r.onpointermove = ev => {
      const p = pos(ev);
      if (!moved && (Math.abs(p.t - p0.t) * ST.pps > 2 || p.m !== p0.m)) { moved = true; snapshot(); }
      if (!moved) return;
      if (mode === 'len') n[1] = Math.max(n[0] + 0.05, snap(o[1] + (p.t - p0.t), 4, ev.altKey));
      else { const s = snap(o[0] + (p.t - p0.t), 4, ev.altKey); n[0] = s; n[1] = s + (o[1] - o[0]); n[2] = Math.max(21, Math.min(108, o[2] + (p.m - p0.m))); }
      if (n[2] !== lastM) { lastM = n[2]; synthNote(n[2], null, 0.2); }
      const { lo: L, hi: Hh } = melRange();
      r.setAttribute('x', (n[0] * ST.pps).toFixed(1)); r.setAttribute('width', Math.max(3, (n[1] - n[0]) * ST.pps).toFixed(1));
      r.setAttribute('y', (4 + (Hh - Math.max(L, Math.min(Hh, n[2]))) * ROW_H + 1).toFixed(1));
    };
    r.onpointerup = () => { r.onpointermove = r.onpointerup = null; if (moved) { ST.notes.sort((a, c) => a[0] - c[0]); ST.selNote = ST.notes.indexOf(n); saveNotes(); drawStudio(); } };
  });
}
// a MIDI keyboard: its keys play the piano; with "MIDI notes" on while the song plays, they're added to the melody
async function midiOn() {
  if (ST.midi || !navigator.requestMIDIAccess) return;
  try {
    ST.midi = await navigator.requestMIDIAccess();
    const held = {};
    const hook = () => {
      const ins = [...ST.midi.inputs.values()];
      ST.midiName = ins.length ? 'MIDI: ' + ins.map(x => x.name).join(', ') : tr('No MIDI keyboard');
      const el = $('#st-midi-name'); if (el) el.textContent = ST.midiName;
      ins.forEach(inp => inp.onmidimessage = ev => {
        const [st, note, vel] = ev.data, cmd = st & 0xf0;
        if (cmd === 0x90 && vel > 0) {
          held[note] = { v: synthNote(note, null, null, 0.15 + vel / 127 * 0.3), t: studioNow() };
          $(`.st-piano .pk[data-k="${note}"]`)?.classList.add('down');
        } else if (cmd === 0x80 || (cmd === 0x90 && vel === 0)) {
          const h = held[note]; if (!h) return; delete held[note]; h.v.stop();
          $(`.st-piano .pk[data-k="${note}"]`)?.classList.remove('down');
          if (ST.midiRec && ST.playing && S.page === 'studio') {
            if (!ST.midiRec.snapped) { snapshot(); ST.midiRec.snapped = true; }
            const a = snap(h.t, 4), b = Math.max(a + 0.05, studioNow());
            ST.notes.push([a, b, note]); ST.notes.sort((x, y) => x[0] - y[0]); saveNotes();
            clearTimeout(ST.midiDraw); ST.midiDraw = setTimeout(drawStudio, 150);
          }
        }
      });
    };
    hook(); ST.midi.onstatechange = hook;
  } catch (e) { ST.midiName = tr('No MIDI keyboard'); }
}

// ---------- scoring a lane: how much of the melody its clips hit ----------
async function scoreLane(key) {
  const clips = laneOf(key); if (!clips.length) return;
  if (!ST.notes.length) return toast(tr('The melody shows once the song has a karaoke version.'));
  const b = $(`#st-heads .st-head[data-lane="${CSS.escape(key)}"] [data-sc]`); if (b) b.textContent = '…';
  try {
    let pts = [];
    for (const l of clips) {
      const p = await api('take_pitch', { id: ST.id, take: l.take });
      const ts = l.trim_start || 0, te = l.trim_end ?? (ST.bufs[l.voice]?.duration || 1e9);
      pts = pts.concat(p.frames.map((f, k) => [k * p.hop, f / 10]).filter(([t]) => t >= ts && t <= te).map(([t, m]) => [l.at + t - ts, m]));
    }
    pts.sort((a, c) => a[0] - c[0]);
    const spans = clips.map(l => [l.at, l.at + ((l.trim_end ?? (ST.bufs[l.voice]?.duration || 1e9)) - (l.trim_start || 0))]);
    let want = 0, hit = 0;
    for (const n of ST.notes) {
      if (!spans.some(([a, c]) => n[1] >= a && n[0] <= c)) continue;  // only where the lane has clips
      for (const [t, m] of pts) {
        if (t < n[0] || t > n[1]) continue;
        want++;
        if (m) { const d = Math.abs(((m - n[2]) % 12 + 18) % 12 - 6); if (d <= 1) hit++; }
      }
    }
    ST.scores[key] = want ? Math.round(hit / want * 100) : 0; ST.sel = key; ST.selPitch = pts;
    drawStudio();
  } catch (e) { toast(e.message, 'bad'); drawStudio(); }
}
