// ================================================================ STUDIO
// A song's takes as clips over the music: main vocal, ad-libs, harmonies. Clips sit on lanes; each lane has its
// volume, pan, mute, solo, echo and reverb. Clips can be moved, trimmed, split and faded; new ones are recorded
// over the others, with a click and a count-in. The timeline also holds the song's sections, outro, lyric lines,
// the words' timing and the melody (editable, with a piano and a MIDI keyboard).
// Everything plays in the window (Web Audio); the final mix is made by the app as one file, with the same effects.
const ST = { pps: 40, grid: true };  // pixels per second on the timeline
// row heights, each one resizable by its handle (kept on this computer): sections, lyrics, words, notes (or the piano
// roll's row height), and every track
const ROW_DEF = { sec: 30, lyr: 34, word: 30, note: 120, row: 12, lane: 76 };
const hRow = k => ((ST.hs ||= stPref('heights') || {})[k] ?? ROW_DEF[k]);
const laneH = key => { const hs = (ST.hs ||= stPref('heights') || {}); return hs['lane:' + key] ?? ROW_DEF.lane; };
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
    sel: null, selPitch: null, scores: {}, selClip: null, selNotes: new Set(), undo: [], redo: [], melEdit: false, midiRec: null,
    click: !!stPref('click'), preview: !!stPref('preview'), countin: stPref('countin') ?? true, hearMel: !!stPref('hearMel') });
  let secs = []; try { secs = JSON.parse(song.song.sections || '[]'); } catch (e) { }
  const js = (v, d) => { try { return JSON.parse(v || '') ?? d; } catch (e) { return d; } };
  ST.meta = { bpm: song.song.bpm || 0, beat0: song.song.beat0 || 0, key: song.song.song_key || '', outro: song.song.outro ?? null, sections: secs,
    meter: song.song.meter || '4/4', division: song.song.grid_div || '1/16', swing: song.song.swing || 0, tempos: js(song.song.tempos, []),
    tidy: { strength: 1, words: true, key: true, flow: true, ...js(song.song.tidy, {}) } };
  ST.ruler = stPref('ruler') || 'time';
  buildBeats();
  ST.proj.layers.forEach((l, i) => { if (l.name === 'Main vocal') l.name = tr('Main vocal'); if (!l.lane) l.lane = 'L' + i + '-' + Math.random().toString(36).slice(2, 6); });
  syncLanes();
  ST.proj.singer ||= { vol: 1, pan: 0, mute: true, solo: false };
  ST.proj.master ||= { vol: 1, limiter: true };
  document.body.classList.add('studio-full');
  const s = song.song;
  $('#main').innerHTML = `<div class="page studio" style="max-width:1500px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 class="notr" style="font-size:26px">${nmH(s)}</h1><div class="artist">Studio${ST.proj.key ? ` · ${tr('Key')} ${keyText(ST.proj.key)}` : ''}</div></div>
      <div class="row" style="gap:8px"><button class="icon-btn" id="st-fs" title="${tr('Full screen')} (F)">${icon('expand', 20)}</button><button class="btn tonal" id="st-add">${icon('plus', 18)} ${tr('Add a track')}</button>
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
      <span class="st-sep"></span>
      <button class="st-tog ${ST.preview ? 'on' : ''}" id="st-prev" title="${tr('Watch the video with the lyrics, to check their timing (V)')}">${icon('film', 16)} ${tr('Preview')}</button>
      <span class="spacer"></span>
      <span class="faint">Zoom</span><input type="range" id="st-zoom" min="10" max="400" step="5" value="${ST.pps}" style="width:110px">
      <span class="st-sep"></span>
      <div class="st-master" title="${tr('Master: the whole mix, as heard and as exported')}"><b>${tr('Master')}</b>
        <input type="range" id="st-mvol" min="0" max="150" step="5" value="${Math.round(ST.proj.master.vol * 100)}" style="width:100px">
        <canvas id="st-meter" width="90" height="22"></canvas>
        <button class="st-tog small ${ST.proj.master.limiter ? 'on' : ''}" id="st-limit" title="${tr('Limiter: keeps the mix from clipping')}">${tr('Limiter')}</button></div>
    </div>
    <div class="st-tools card">
      <label class="row" style="gap:6px"><span class="faint">${tr('Tempo')}</span><input class="input st-num" type="number" id="st-bpm" min="40" max="240" step="0.1" value="${ST.meta.bpm ? Math.round(ST.meta.bpm * 10) / 10 : ''}" placeholder="—"><span class="faint">BPM</span></label>
      <button class="btn small" id="st-tap" title="${tr('Tap along with the beat to set the tempo')}">${tr('Tap')}</button>
      <select class="input st-sel" id="st-meter" title="${tr('Time signature')}">${METERS.map(m => `<option ${m.n === ST.meta.meter ? 'selected' : ''}>${m.n}</option>`).join('')}</select>
      <select class="input st-sel" id="st-div" title="${tr('Grid: what notes, clips and lines snap to')}">${DIVS.map(d => `<option value="${d.n}" ${d.n === ST.meta.division ? 'selected' : ''}>${d.label}</option>`).join('')}</select>
      <label class="row" style="gap:4px" title="${tr('Swing: every second step of the grid comes a little later')}"><span class="faint">${tr('Swing')}</span><input type="range" id="st-swing" min="0" max="100" step="5" value="${Math.round(ST.meta.swing * 100)}" style="width:70px"></label>
      <button class="btn small" id="st-bar1" title="${tr('Bar 1 starts at the playhead (on the nearest beat)')}">${tr('Bar 1 here')}</button>
      <button class="btn small" id="st-tchange" title="${tr('The tempo changes at the playhead')}">${tr('Tempo change')}</button>
      <span class="faint">${tr('Key')}</span><b class="notr" id="st-keyname">${esc(ST.meta.key || '—')}</b>
      <button class="btn small" id="st-detect" title="${tr('Work out the tempo, the beats and the key again')}">${icon('sparkle', 15)} ${tr('Detect')}</button>
      <label class="row" style="gap:6px" title="${tr('Beats and bars on the timeline; moving things snaps to them')}"><span class="faint">${tr('Grid')}</span><label class="switch"><input type="checkbox" id="st-grid" ${ST.grid ? 'checked' : ''}><span></span></label></label>
      <span class="mono faint" id="st-bar"></span>
      <button class="st-tog small ${ST.ruler === 'bars' ? 'on' : ''}" id="st-ruler-mode" title="${tr('The ruler in bars or in minutes and seconds')}">${tr('Bars')}</button>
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
  $('#back').onclick = () => go('kstudio');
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
  $('#st-prev').onclick = () => previewToggle();
  if (ST.preview) previewOpen();
  $('#st-add').onclick = e => {
    const used = new Set(ST.proj.layers.map(l => l.take));
    const free = ST.d.takes.filter(t => !used.has(t.name));
    menu(e.currentTarget, [
      { icon: 'plus', label: tr('Empty track (to record into)'), run: () => { snapshot(); const ln = newLane(); ST.arm = ln.key; drawStudio(); saveProject(); } },
      { icon: 'download', label: tr('Import an audio file…'), run: () => importAudio(null) },
      ...(free.length ? ['-', ...free.map(t => ({ icon: t.kind === 'import' ? 'music' : 'record', label: `${t.label || new Date(t.created * 1000).toLocaleString()} · ${fmtTime(t.duration)}`, run: () => addLayer(t.name) }))] : [])]);
  };
  $('#st-fs').onclick = () => { if (document.fullscreenElement) document.exitFullscreen?.(); else document.documentElement.requestFullscreen?.().catch(() => { }); };
  fillRange($('#st-mvol'));
  $('#st-mvol').addEventListener('pointerdown', snapshot);
  $('#st-mvol').oninput = e => { fillRange(e.target); ST.proj.master.vol = +e.target.value / 100; if (ST.bus) ST.bus.gain.value = ST.proj.master.vol; saveProject(); };
  $('#st-limit').onclick = () => { snapshot(); ST.proj.master.limiter = !ST.proj.master.limiter; $('#st-limit').classList.toggle('on', ST.proj.master.limiter); masterWire(); saveProject(); };
  $('#st-export').onclick = async () => {
    const b = $('#st-export'); b.disabled = true; const old = b.innerHTML; b.textContent = tr('Making the mix…');
    try {
      const r = await api('studio_export', { id, project: { ...ST.proj, bpm: ST.meta.bpm } });
      toast('The mix is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) });
    } catch (e) { toast(e.message, 'bad'); }
    b.disabled = false; b.innerHTML = old;
  };
  $('#st-bpm').onchange = e => { ST.meta.bpm = Math.max(0, +e.target.value || 0); saveMeta({ bpm: ST.meta.bpm }); gridChanged(); };
  $('#st-meter').onchange = e => { ST.meta.meter = e.target.value; saveMeta({ meter: ST.meta.meter }); gridChanged(); };
  $('#st-div').onchange = e => { ST.meta.division = e.target.value; saveMeta({ division: ST.meta.division }); gridChanged(); };
  fillRange($('#st-swing'));
  $('#st-swing').oninput = e => { fillRange(e.target); ST.meta.swing = +e.target.value / 100; saveMeta({ swing: ST.meta.swing }); gridChanged(); };
  $('#st-bar1').onclick = () => {
    if (!ST.meta.bpm) return toast(tr('Set the tempo first.'));
    const near = nearestBeat(ST.t); ST.meta.beat0 = Math.abs(near - ST.t) < 0.1 ? near : ST.t;
    ST.meta.tempos = ST.meta.tempos.filter(x => x.t > ST.meta.beat0 + 0.05);
    saveMeta({ beat0: ST.meta.beat0, tempos: ST.meta.tempos }); gridChanged(); toast(tr('Bar 1 starts here.'));
  };
  $('#st-tchange').onclick = async () => {
    if (!ST.meta.bpm) return toast(tr('Set the tempo first.'));
    const t = nearestBeat(ST.t), cur = bpmAt(t);
    const v = await askText(tr('Tempo from here (BPM)'), String(Math.round(cur * 10) / 10)); if (!v || !(+v > 20)) return;
    snapshot(); ST.meta.tempos = ST.meta.tempos.filter(x => Math.abs(x.t - t) > 0.05).concat({ t, bpm: +v }).sort((a, b) => a.t - b.t);
    saveMeta({ tempos: ST.meta.tempos }); gridChanged();
  };
  $('#st-ruler-mode').onclick = () => { ST.ruler = ST.ruler === 'bars' ? 'time' : 'bars'; stPref('ruler', ST.ruler); $('#st-ruler-mode').classList.toggle('on', ST.ruler === 'bars'); drawStudio(); };
  $('#st-tap').onclick = tapTempo;
  $('#st-detect').onclick = () => detectGrid(true);
  $('#st-grid').onchange = e => { ST.grid = e.target.checked; drawStudio(); };
  $('#st-sec-add').onclick = e => menu(e.currentTarget, SECTION_NAMES.map(n => ({ label: tr(n), run: () => { snapshot(); addSection(tr(n)); } }))
    .concat(['-', { label: tr('Other name…'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ''); if (n) { snapshot(); addSection(n); } } }]));
  $('#st-outro').onclick = () => { snapshot(); ST.meta.outro = snapBeat(ST.t); saveMeta({ outro: ST.meta.outro }); drawStudio(); toast(tr('The outro starts here.')); };
  $('#st-scroll').addEventListener('scroll', () => { if (ST.waveT) return; ST.waveT = requestAnimationFrame(() => { ST.waveT = null; refreshWaves(); }); });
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
  try { const r = await api('notes_of', { id: ST.id }); ST.rawNotes = r.detected || []; ST.notes = r.notes || []; ST.notesEdited = !!r.edited; } catch (e) { ST.notes = []; ST.rawNotes = []; }
  retidy();
  if (S.page === 'studio') drawStudio();
}

// ---------- undo / redo: the clips and lanes, sections and outro, and the melody ----------
// the lyric lines as undo sees them: their text, times, and words timed by hand
const linesNow = () => ST.song.lines.map(l => ({ idx: l.idx, text: l.text, start: l.start, end: l.end, words: l.kt_hand ? wordSpans(l) : null }));
function stateNow() { return JSON.stringify({ proj: ST.proj, sections: ST.meta.sections, outro: ST.meta.outro, notes: ST.notes, tempos: ST.meta.tempos, beat0: ST.meta.beat0, lines: linesNow() }); }
function snapshot() { ST.undo.push(stateNow()); if (ST.undo.length > 60) ST.undo.shift(); ST.redo = []; undoButtons(); }
function undoButtons() { const u = $('#st-undo'), r = $('#st-redo'); if (u) u.disabled = !ST.undo?.length; if (r) r.disabled = !ST.redo?.length; }
function restore(json) {
  const x = JSON.parse(json), notesBefore = JSON.stringify(ST.notes);
  ST.proj = x.proj; ST.meta.sections = x.sections; ST.meta.outro = x.outro; ST.notes = x.notes;
  if (x.tempos) { ST.meta.tempos = x.tempos; ST.meta.beat0 = x.beat0; buildBeats(); }
  saveMeta({ sections: ST.meta.sections, outro: ST.meta.outro, tempos: ST.meta.tempos, beat0: ST.meta.beat0 });
  if (JSON.stringify(ST.notes) !== notesBefore) saveNotes();
  ST.selClip = null; ST.selNotes = new Set();
  if (x.lines) restoreLines(x.lines);
  drawStudio(); studioRefresh(); loadBuffers();
}
// lines whose words, times or hand-timed words differ from the saved state are put back as they were
async function restoreLines(saved) {
  const now = new Map(linesNow().map(l => [l.idx, l])), times = [], texts = [], words = [];
  for (const w of saved) {
    const c = now.get(w.idx); if (!c) continue;
    if (c.text !== w.text) texts.push(w);
    if (w.start != null && (c.start !== w.start || c.end !== w.end)) times.push({ idx: w.idx, start: w.start, end: w.end });
    if (JSON.stringify(c.words) !== JSON.stringify(w.words)) words.push(w);
  }
  if (!times.length && !texts.length && !words.length) return;
  try {  // the words first (they can reset the timing), then the times, then the words timed by hand
    for (const w of texts) await api('edit_line', { id: ST.id, idx: w.idx, text: w.text });
    if (times.length) await api('set_line_times', { id: ST.id, changes: times });
    for (const w of words) await api('set_word_times', { id: ST.id, idx: w.idx, words: w.words });
  } catch (e) { toast(e.message, 'bad'); }
  refreshLines();
}
function stUndo() { if (!ST.undo.length) return; ST.redo.push(stateNow()); restore(ST.undo.pop()); undoButtons(); }
function stRedo() { if (!ST.redo.length) return; ST.undo.push(stateNow()); restore(ST.redo.pop()); undoButtons(); }

// ---------- grid: tempo, beats, key ----------
// The beats are laid out from bar 1 (beat0) at the song's tempo, with its tempo changes [{t, bpm}] (each on a beat);
// the time signature says how many beats make a bar and how long a beat is (in quarter notes); the grid divides
// the beats into the chosen notes (1/16, triplets…), swing delaying every second step.
const METERS = [{ n: '4/4', bpb: 4, q: 1 }, { n: '3/4', bpb: 3, q: 1 }, { n: '2/4', bpb: 2, q: 1 }, { n: '5/4', bpb: 5, q: 1 },
  { n: '6/8', bpb: 2, q: 1.5 }, { n: '12/8', bpb: 4, q: 1.5 }, { n: '7/8', bpb: 7, q: 0.5 }];
const DIVS = [{ n: '1/4', q: 1, label: '1/4' }, { n: '1/8', q: 0.5, label: '1/8' }, { n: '1/16', q: 0.25, label: '1/16' }, { n: '1/32', q: 0.125, label: '1/32' },
  { n: '1/8T', q: 1 / 3, label: '1/8 T' }, { n: '1/16T', q: 1 / 6, label: '1/16 T' }];
const meter = () => METERS.find(m => m.n === ST.meta.meter) || METERS[0];
const division = () => DIVS.find(d => d.n === ST.meta.division) || DIVS[2];
function buildBeats() {
  ST.beats = null; ST.beat0i = 0;
  if (!(ST.meta.bpm > 0)) return;
  const m = meter(), out = [], b0 = 60 / ST.meta.bpm, end = (ST.dur || 600) + 8;
  for (let x = ST.meta.beat0 - b0; x > -m.bpb * b0 * 2 - 1e-6; x -= b0) out.unshift(x);  // before bar 1, for count-ins
  ST.beat0i = out.length;
  const ch = ST.meta.tempos.filter(x => x.t > ST.meta.beat0 + 0.05).sort((a, b) => a.t - b.t);
  let t = ST.meta.beat0, cur = ST.meta.bpm, ci = 0;
  while (t < end && out.length < 20000) {
    while (ci < ch.length && ch[ci].t <= t + 0.03) cur = ch[ci++].bpm;
    out.push(t);
    let nx = t + 60 / cur;
    if (ci < ch.length && ch[ci].t < nx - 0.03) nx = ch[ci].t;  // a change falls inside this beat: it starts a new one
    t = nx;
  }
  ST.beats = out;
}
function beatIndex(t) {  // the beat at or before t
  const b = ST.beats; if (!b || !b.length) return -1;
  let lo = 0, hi = b.length - 1;
  if (t < b[0]) return 0;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (b[mid] <= t) lo = mid; else hi = mid - 1; }
  return lo;
}
const beatLen = (t = ST.t) => { const b = ST.beats; if (!b) return 0; const i = Math.min(beatIndex(t), b.length - 2); return i >= 0 ? b[i + 1] - b[i] : 0; };
const bpmAt = t => { const l = beatLen(t); return l ? 60 / l : ST.meta.bpm; };
const isDownbeat = i => (((i - ST.beat0i) % meter().bpb) + meter().bpb) % meter().bpb === 0;
function nearestBeat(t) { const i = beatIndex(t); if (i < 0) return t; const b = ST.beats; return (i + 1 < b.length && b[i + 1] - t < t - b[i]) ? b[i + 1] : b[i]; }
const snapBeat = t => (ST.grid && ST.beats) ? Math.max(0, nearestBeat(t)) : Math.max(0, t);
function stepsIn(i) {  // the grid's points inside beat i (with swing)
  const b = ST.beats, a = b[i], len = b[i + 1] - a, per = Math.max(1, Math.round(meter().q / division().q));
  const sw = ST.meta.swing || 0, out = [];
  for (let k = 0; k < per; k++) out.push(a + len * (k + (k % 2 && per % 2 === 0 ? sw / 3 : 0)) / per);
  return out;
}
const gridStep = (t = ST.t) => beatLen(t) / Math.max(1, Math.round(meter().q / division().q));
function snap(t, _div, free = false) {  // to the nearest step of the grid, when the grid is on (Alt: free)
  if (free || !ST.grid || !ST.beats) return Math.max(0, t);
  const i = Math.max(0, Math.min(beatIndex(t), ST.beats.length - 2));
  let best = t, d = Infinity;
  for (const j of [i - 1, i, i + 1]) {
    if (j < 0 || j > ST.beats.length - 2) continue;
    for (const p of stepsIn(j).concat(ST.beats[j + 1])) if (Math.abs(p - t) < d) { d = Math.abs(p - t); best = p; }
  }
  return Math.max(0, best);
}
function gridChanged() { buildBeats(); retidy(); drawStudio(); }
async function detectGrid(force) {
  const b = $('#st-detect'); if (b) b.disabled = true;
  try {
    const r = await api('analyze_song', { id: ST.id, force });
    Object.assign(ST.meta, { bpm: r.bpm || 0, beat0: r.beat0 || 0, key: r.key || '', tempos: r.tempos || [] });
    if (S.page === 'studio') { $('#st-bpm').value = ST.meta.bpm ? Math.round(ST.meta.bpm * 10) / 10 : ''; $('#st-keyname').textContent = ST.meta.key || '—'; gridChanged(); }
    if (force) toast(r.bpm ? tr('Tempo {x} BPM').replace('{x}', Math.round(r.bpm)) + (r.key ? ' · ' + r.key : '') + (r.tempos?.length ? ' · ' + tr('{n} tempo changes').replace('{n}', r.tempos.length) : '') : tr('No clear beat found. Type the tempo, or tap it.'));
  } catch (e) { if (force) toast(e.message, 'bad'); }
  if (b) b.disabled = false;
}
function tapTempo() {
  const now = performance.now(); ST.taps = (ST.taps || []).filter(x => now - x < 3000); ST.taps.push(now);
  if (ST.taps.length >= 4) {
    const d = (ST.taps[ST.taps.length - 1] - ST.taps[0]) / (ST.taps.length - 1);
    ST.meta.bpm = Math.round(60000 / d * 10) / 10;
    ST.meta.beat0 = ST.playing ? (studioNow() % (d / 1000)) : ST.meta.beat0;
    $('#st-bpm').value = ST.meta.bpm; saveMeta({ bpm: ST.meta.bpm, beat0: ST.meta.beat0 }); gridChanged();
  }
}
let metaT;
function saveMeta(v) { clearTimeout(metaT); Object.assign(ST.pendingMeta ||= {}, v); metaT = setTimeout(() => { const x = ST.pendingMeta; ST.pendingMeta = null; api('song_meta', { id: ST.id, values: x }).catch(e => toast(e.message, 'bad')); }, 300); }
function addSection(name) {
  ST.meta.sections.push({ t: snapBeat(ST.t), name }); ST.meta.sections.sort((a, b) => a.t - b.t);
  saveMeta({ sections: ST.meta.sections }); drawStudio();
}
function barText(t) {
  if (!ST.beats) return '';
  const n = beatIndex(t) - ST.beat0i, bpb = meter().bpb;
  return n < 0 ? '' : `${tr('Bar')} ${Math.floor(n / bpb) + 1} · ${(n % bpb) + 1}  ·  ${Math.round(bpmAt(t))} BPM`;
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
  const jobs = [['music', ST.d.music_url], ...(ST.d.singer_url ? [['singer', ST.d.singer_url]] : []), ...ST.proj.layers.map(l => [l.voice, `/media/takes/${l.voice}`])];
  await Promise.all(jobs.map(async ([k, url]) => {
    if (ST.bufs[k]) return;
    try { ST.bufs[k] = await decode(url); ST.peaks[k] = peaksOf(ST.bufs[k], PEAK); }
    catch (e) { console.log('decode', k, e); }
    if (k === 'music' && ST.bufs.music) { ST.dur = ST.bufs.music.duration; buildBeats(); }
    if (S.page === 'studio') drawStudio();
  }));
}
function peaksOf(buf, per = 0.02) {
  const ch = buf.getChannelData(0), step = Math.max(1, Math.round(buf.sampleRate * per)), out = new Float32Array(Math.ceil(ch.length / step));
  for (let i = 0; i < out.length; i++) { let m = 0; const e = Math.min(ch.length, (i + 1) * step); for (let j = i * step; j < e; j++) { const v = Math.abs(ch[j]); if (v > m) m = v; } out[i] = m; }
  return out;
}
const heardTracks = () => {
  const solo = ST.proj.music.solo || ST.proj.singer?.solo || ST.proj.layers.some(l => l.solo);
  return x => !x.mute && (!solo || x.solo);
};
// the master: every track goes through it (volume, then a limiter), with a level meter on the way out
function masterIn() {
  const ctx = studioCtx();
  if (ST.busCtx !== ctx) {
    ST.busCtx = ctx;
    ST.bus = ctx.createGain(); ST.bus.gain.value = ST.proj.master?.vol ?? 1;
    ST.lim = ctx.createDynamicsCompressor();
    Object.assign(ST.lim, {}); ST.lim.threshold.value = -1.5; ST.lim.knee.value = 0; ST.lim.ratio.value = 20; ST.lim.attack.value = 0.002; ST.lim.release.value = 0.12;
    ST.split = ctx.createChannelSplitter(2);
    ST.meters = [ctx.createAnalyser(), ctx.createAnalyser()]; ST.meters.forEach(a => { a.fftSize = 1024; });
    ST.split.connect(ST.meters[0], 0); ST.split.connect(ST.meters[1], 1);
    ST.out = ctx.createGain(); ST.out.connect(ctx.destination); ST.out.connect(ST.split);
    masterWire();
  }
  return ST.bus;
}
function masterWire() {
  if (!ST.bus) return;
  try { ST.bus.disconnect(); ST.lim.disconnect(); } catch (e) { }
  if (ST.proj.master?.limiter !== false) { ST.bus.connect(ST.lim); ST.lim.connect(ST.out); } else ST.bus.connect(ST.out);
}
function drawMeter() {
  const cv = $('#st-meter'); if (!cv || !ST.meters) return;
  const c = cv.getContext('2d'), W = cv.width, H = cv.height, buf = ST.mbuf ||= new Float32Array(1024);
  c.clearRect(0, 0, W, H);
  ST.meters.forEach((a, k) => {
    a.getFloatTimeDomainData(buf);
    let pk = 0; for (let i = 0; i < buf.length; i++) { const v = Math.abs(buf[i]); if (v > pk) pk = v; }
    const hold = ST.peaks2 ||= [0, 0]; hold[k] = Math.max(pk, hold[k] * 0.94);
    const db = 20 * Math.log10(Math.max(1e-5, hold[k])), f = Math.max(0, Math.min(1, (db + 48) / 48));
    c.fillStyle = 'color-mix(in srgb, currentColor 12%, transparent)'; c.fillStyle = 'rgba(127,127,127,.18)'; c.fillRect(0, k * 12, W, 9);
    c.fillStyle = db > -1 ? '#e5484d' : db > -9 ? '#f5a524' : '#3ddc84'; c.fillRect(0, k * 12, W * f, 9);
  });
}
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
function studioPlay(from = ST.t, countIn = 0) {  // countIn: seconds of clicks from `from` (a count-in)
  const ctx = studioCtx(); ctx.resume();
  studioStopSources();
  const heard = heardTracks(), t0 = ctx.currentTime + 0.05;
  ST.srcs = [];
  const m = ST.proj.music;
  if (heard(m) && ST.bufs.music && from < ST.bufs.music.duration) {
    const src = ctx.createBufferSource(); src.buffer = ST.bufs.music;
    const g = ctx.createGain(); g.gain.value = m.vol; src.connect(g); g.connect(masterIn());
    src.start(t0 + Math.max(0, -from), Math.max(0, from)); ST.srcs.push({ src });
  }
  // the singer's own voice (taken out of the song), with its pan and effects
  const sg = ST.proj.singer;
  if (sg && heard(sg) && ST.bufs.singer && from < ST.bufs.singer.duration) {
    const src = ctx.createBufferSource(); src.buffer = ST.bufs.singer;
    const g = ctx.createGain(); g.gain.value = sg.vol; src.connect(g);
    const out = ctx.createStereoPanner(); out.pan.value = sg.pan || 0; g.connect(out); out.connect(masterIn());
    fxTaps(ctx, g, out, sg);
    src.start(t0 + Math.max(0, -from), Math.max(0, from)); ST.srcs.push({ src });
  }
  for (const l of ST.proj.layers) {
    const b = ST.bufs[l.voice]; if (!b || !heard(l)) continue;
    const ts = l.trim_start || 0, te = l.trim_end ?? b.duration, len = te - ts;
    const late = Math.max(0, from - l.at); if (late >= len) continue;
    const when = t0 + Math.max(0, l.at - from), v = l.vol * (l.stereo ? 1 : 1.6);
    const src = ctx.createBufferSource(); src.buffer = b;
    const g = ctx.createGain();
    if (!l.stereo) { g.channelCount = 1; g.channelCountMode = 'explicit'; g.channelInterpretation = 'speakers'; }
    // fades: the gain's shape over the clip, from where it starts playing
    const fi = Math.min(len, l.fade_in || 0), fo = Math.min(len, l.fade_out || 0);
    const at = x => when + Math.max(0, x - late), val = x => v * Math.min(fi > 0.01 && x < fi ? x / fi : 1, fo > 0.01 && x > len - fo ? Math.max(0, (len - x) / fo) : 1);
    g.gain.setValueAtTime(val(late), when);
    if (fi > 0.01 && late < fi) g.gain.linearRampToValueAtTime(val(fi), at(fi));
    if (fo > 0.01) { const s = Math.max(late, len - fo); g.gain.setValueAtTime(val(s), at(s)); g.gain.linearRampToValueAtTime(0, at(len)); }
    src.connect(g);
    const out = ctx.createStereoPanner ? ctx.createStereoPanner() : ctx.createGain();
    if (out.pan) out.pan.value = l.pan || 0;
    g.connect(out); out.connect(masterIn());
    fxTaps(ctx, g, out, l);
    src.start(when, ts + late, len - late);
    ST.srcs.push({ src });
  }
  // the click: every beat from here (and the bar before, for a count-in)
  if (ST.beats && (ST.click || countIn)) {
    const until = ST.click ? ST.dur : from + (countIn || 0) - 1e-3;
    for (let i = Math.max(0, beatIndex(from - 1e-3)); i < ST.beats.length; i++) {
      const t = ST.beats[i]; if (t < from - 1e-3) continue; if (t > until) break;
      ST.srcs.push({ src: clickAt(t0 + (t - from), isDownbeat(i)) });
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
function fxTaps(ctx, from, to, l) {  // echo and reverb: delayed copies, as in the exported mix
  const taps = [];
  if (l.echo > 0.01) { const d = ST.meta.bpm > 0 ? 60 / ST.meta.bpm : 0.375; taps.push([d, 0.5 * l.echo], [2 * d, 0.25 * l.echo]); }
  if (l.reverb > 0.01) REVERB_TAPS.forEach(([t, k]) => taps.push([t, k * l.reverb]));
  for (const [t, k] of taps) { const dl = ctx.createDelay(1.5); dl.delayTime.value = t; const tg = ctx.createGain(); tg.gain.value = k; from.connect(dl); dl.connect(tg); tg.connect(to); }
}
function studioStopSources() { (ST.srcs || []).forEach(x => { try { x.src.stop(); } catch (e) { } }); ST.srcs = []; }
// ---------- preview: the video (or the cover) with the karaoke lyrics, following the Studio's playhead ----------
function previewToggle() { ST.preview = !ST.preview; stPref('preview', ST.preview); $('#st-prev')?.classList.toggle('on', ST.preview); if (ST.preview) previewOpen(); else $('#st-pv')?.remove(); }
function previewOpen() {
  $('#st-pv')?.remove();
  const s = ST.song, box = document.createElement('div'); box.id = 'st-pv'; box.className = 'st-pv';
  const pos = stPref('pvpos') || {};
  box.innerHTML = `<div class="st-pv-bar"><b>${tr('Preview')}</b><span class="faint" id="st-pv-t"></span><span class="spacer"></span><button class="icon-btn" title="${tr('Close')}">${icon('close', 15)}</button></div>
    <div class="st-pv-stage">${s.video ? `<video muted playsinline preload="auto" src="${media(s.video)}"></video>` : `<div class="st-pv-cover" style="${s.song.cover ? `background-image:url('${media(s.song.cover)}')` : ''}"></div>`}
      <div class="st-pv-lyr" lang="${s.song.lang}"><div class="l1"></div><div class="l2"></div></div></div>`;
  Object.assign(box.style, { left: (pos.x ?? innerWidth - 500) + 'px', top: (pos.y ?? innerHeight - 330) + 'px', width: (pos.w ?? 460) + 'px' });
  document.body.appendChild(box);
  $('.st-pv-bar .icon-btn', box).onclick = previewToggle;
  // drag by its bar; its size is kept
  const bar = $('.st-pv-bar', box);
  bar.onpointerdown = e => {
    if (e.target.closest('button')) return;
    const r = box.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    bar.setPointerCapture(e.pointerId);
    bar.onpointermove = ev => { box.style.left = Math.max(0, Math.min(innerWidth - 120, ev.clientX - dx)) + 'px'; box.style.top = Math.max(0, Math.min(innerHeight - 60, ev.clientY - dy)) + 'px'; };
    bar.onpointerup = () => { bar.onpointermove = bar.onpointerup = null; previewKeep(); };
  };
  new ResizeObserver(() => previewKeep()).observe(box);
  ST.pvLine = null;
  previewSync(true);
}
function previewKeep() { const b = $('#st-pv'); if (b) stPref('pvpos', { x: b.offsetLeft, y: b.offsetTop, w: b.offsetWidth }); }
function pvLineHtml(l) {
  if (!l) return '';
  return (l.segs || []).map((sg, si) => {
    const k = l.kt?.[si] || []; let ci = 0;
    return [...sg.t].map(ch => { const c = /[\p{L}\p{N}]/u.test(ch) ? k[ci++] : null; return c ? `<span class="pk" data-a="${c[0]}" data-b="${c[1]}" data-c="${esc(ch)}">${esc(ch)}</span>` : `<span>${esc(ch)}</span>`; }).join('');
  }).join('') || esc(l.text);
}
function previewSync(force) {
  const box = $('#st-pv'); if (!box || S.page !== 'studio') return;
  const t = ST.t, sync = ST.song.song.sync || 0, lt = t - sync, v = $('video', box);
  if (v && v.readyState >= 1) {
    if (ST.playing) { if (v.paused) v.play().catch(() => { }); if (Math.abs(v.currentTime - t) > 0.25) v.currentTime = t; }
    else { if (!v.paused) v.pause(); if (force || Math.abs(v.currentTime - t) > 0.04) v.currentTime = t; }
  }
  const tt = $('#st-pv-t', box); if (tt) tt.textContent = fmtTime(t);
  // the line being sung (or the next, shortly before it), and the one after
  const lines = ST.song.lines.filter(l => l.start != null);
  let i = lines.findIndex(l => lt >= l.start - 0.6 && lt < l.end + 0.3);
  if (i < 0) i = lines.findIndex(l => l.start > lt && l.start - lt < 2.5);
  const cur = lines[i], nxt = i >= 0 ? lines[i + 1] : null, key = cur ? cur.idx + ':' + JSON.stringify(cur.kt?.[0]?.[0]) + ':' + cur.start : '';
  if (key !== ST.pvLine) {
    ST.pvLine = key;
    $('.l1', box).innerHTML = pvLineHtml(cur); $('.l2', box).innerHTML = nxt && nxt.start - (cur?.end ?? 0) < 4 ? pvLineHtml(nxt) : '';
  }
  $$('.l1 .pk', box).forEach(el => { const a = +el.dataset.a, b = +el.dataset.b, p = Math.max(0, Math.min(1, (lt - a) / Math.max(0.01, b - a))); el.style.setProperty('--p', (p * 100).toFixed(1) + '%'); });
}
function studioPause() {
  if (ST.rec) studioRecStop();
  if (ST.playing) ST.t = Math.max(0, studioNow());
  studioStopSources(); ST.playing = false;
  if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26);
}
function studioStop() { studioStopSources(); ST.playing = false; if (ST.rec) studioRecStop(); }
window.addEventListener('lyricards:page', () => { if (S.page !== 'studio') { document.body.classList.remove('studio-full'); $('#st-pv')?.remove(); if (ST.playing) studioPause(); } });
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
  ST.t = Math.max(0, t); drawHead(); followHead(); drawMeter();
  if (ST.playing) requestAnimationFrame(studioTick);
}
// changing a volume, pan, mute, solo or effect while playing: heard at once (by playing again from here)
function studioRefresh() { saveProject(); if (ST.playing && !ST.rec) studioPlay(studioNow()); }
let projT;
function saveProject() { clearTimeout(projT); projT = setTimeout(() => api('studio_save', { id: ST.id, project: ST.proj }).catch(() => { }), 500); }

// ---------- lanes: the clips of one lane share its name and mixer ----------
// The project's lanes (tracks) in order: {key, name, color, vol, pan, mute, solo, echo, reverb}; a lane can be empty.
// The clips (layers) carry their lane's settings too: the exported mix reads them there.
const LANE_COLORS = ['#e4587a', '#f08c3a', '#d6a700', '#4cae5b', '#22a6a0', '#3d8bdb', '#8a63d2', '#c95bb5'];
const LANE_KEYS = ['name', 'color', 'vol', 'pan', 'mute', 'solo', 'echo', 'reverb'];
function syncLanes() {
  ST.proj.lanes ||= [];
  for (const l of ST.proj.layers) {
    let ln = ST.proj.lanes.find(x => x.key === l.lane);
    if (!ln) ST.proj.lanes.push(ln = { key: l.lane, name: l.name, color: LANE_COLORS[ST.proj.lanes.length % LANE_COLORS.length], vol: l.vol ?? 1, pan: l.pan || 0, mute: !!l.mute, solo: !!l.solo, echo: l.echo || 0, reverb: l.reverb || 0 });
    for (const k of LANE_KEYS) l[k] = ln[k];
  }
}
function newLane(name) {
  const ln = { key: 'L' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), name: name || tr('Track') + ' ' + (ST.proj.lanes.length + 1),
    color: LANE_COLORS[ST.proj.lanes.length % LANE_COLORS.length], vol: 1, pan: 0, mute: false, solo: false, echo: 0, reverb: 0 };
  ST.proj.lanes.push(ln); return ln;
}
function lanes() {
  syncLanes();
  return ST.proj.lanes.map(ln => ({ key: ln.key, lane: ln, clips: ST.proj.layers.map((l, i) => l.lane === ln.key ? i : -1).filter(i => i >= 0) }));
}
const laneOf = key => ST.proj.layers.filter(l => l.lane === key);
const laneObj = key => ST.proj.lanes.find(x => x.key === key);
function setLane(key, v) { Object.assign(laneObj(key) || {}, v); laneOf(key).forEach(l => Object.assign(l, v)); }
// bring an audio file in: onto a lane (or a new one), at the playhead
function importAudio(key) {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = 'audio/*,.mp3,.wav,.m4a,.flac,.ogg,.aac';
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    toast(tr('Bringing the file in…'));
    try {
      const token = await upload(f);
      const t = await api('import_take', { id: ST.id, token, start: ST.t, name: f.name.replace(/\.[^.]+$/, '') });
      ST.d.takes.unshift(t);
      await addLayer(t.name, t.label, () => ({ at: ST.t, trim_start: 0, stereo: true }), key);
    } catch (e) { toast(e.message, 'bad'); }
  };
  inp.click();
}

// ---------- drawing ----------
function trackHead(x, i, ln) {
  const fixed = i < 0 && !ln, sc = ln && ST.scores[ln.key], isSinger = x === ST.proj.singer;
  const color = ln ? ln.lane.color : isSinger ? '#9a7bd1' : null;
  const name = ln ? ln.lane.name : isSinger ? tr('Singer') : tr('Music');
  const rk = 'lane:' + (ln ? ln.key : isSinger ? 'singer' : 'music');
  return `<div class="st-head ${ln && ST.arm === ln.key ? 'armed' : ''}" data-i="${i}" ${ln ? `data-lane="${esc(ln.key)}"` : ''} ${isSinger ? 'data-singer' : ''} data-row="${esc(rk)}" style="height:${laneH(rk.slice(5))}px;${color ? `--c:${color}` : ''}">
    <div class="row" style="gap:5px">${color ? `<button class="st-color" data-col title="${tr('Colour')}"></button>` : ''}${ln ? `<input class="st-name" value="${esc(name)}" spellcheck="false">` : `<b class="st-fixed">${esc(name)}</b>`}
      <span class="spacer"></span>
      ${fixed && !isSinger ? '' : `<button class="st-btn fx ${x.echo > 0.01 || x.reverb > 0.01 ? 'on' : ''}" data-fx title="${tr('Echo and reverb')}">FX</button>`}
      <button class="st-btn ${x.mute ? 'on' : ''}" data-m title="Mute">M</button><button class="st-btn solo ${x.solo ? 'on' : ''}" data-s title="Solo">S</button>
      ${ln ? `<button class="st-btn arm ${ST.arm === ln.key ? 'on' : ''}" data-arm title="${tr('Record into this track')}">●</button><button class="st-btn score ${ST.sel === ln.key ? 'on' : ''}" data-sc title="${tr('Score this layer: your voice over the melody')}">${sc != null && sc !== false ? sc + '%' : '♪'}</button><button class="icon-btn" data-more title="${tr('More')}" style="width:24px;height:24px">${icon('more', 15)}</button>` : ''}</div>
    <div class="row st-knobs"><span class="faint">${icon('speaker', 13)}</span><input type="range" data-v min="0" max="150" step="5" value="${Math.round(x.vol * 100)}">
      ${fixed && !isSinger ? '' : `<span class="faint" title="Left / right">L</span><input type="range" data-p min="-100" max="100" step="10" value="${Math.round((x.pan || 0) * 100)}" class="pan"><span class="faint">R</span>`}</div>
    <i class="st-rs" data-rs="${esc(rk)}" title="${tr('Drag to resize; double-click for the usual size')}"></i>
  </div>`;
}
function melRange() {
  if (ST.melEdit && ST.mr) return ST.mr;
  const ms = ST.notes.map(x => x[2]);
  const lo = ms.length ? Math.max(24, Math.min(...ms) - 3) : 55, hi = ms.length ? Math.min(108, Math.max(...ms) + 3) : 79;
  return { lo, hi: Math.max(hi, lo + 12) };
}
const noteH = () => ST.melEdit ? (melRange().hi - melRange().lo + 1) * hRow('row') + 8 : hRow('note');
function notesHead() {
  const sc = ST.sel != null ? ST.scores[ST.sel] : null, H = noteH();
  const info = sc != null ? `<div class="st-score"><b>${sc}%</b> ${tr('of the notes hit')}</div><div class="faint" style="font-size:11px">${esc(laneOf(ST.sel)[0]?.name || '')}</div>`
    : `<div class="faint" style="font-size:11px">${ST.melEdit ? tr('Drag across the roll to pick notes (Shift adds). Drag picked notes to move or re-pitch them all, a right edge to lengthen them all; double-click adds one. Delete, arrows, Ctrl+A, Ctrl+D (copy).') : tr('The melody to sing. Score a layer to see your voice over it.')}</div>`;
  const tools = `<div class="row st-mel-tools">
      <button class="st-tog small ${ST.melEdit ? 'on' : ''}" id="st-mel-edit" title="${tr('Fix the melody: a piano roll, with a MIDI keyboard if one is plugged in')}">${icon('piano', 15)} ${tr('Edit')}</button>
      <button class="st-tog small" id="st-mel-tidy" title="${tr('Tidy the melody: on the grid, a note per syllable, in the key')}">${icon('sparkle', 14)} ${tr('Tidy')}</button>
      <button class="st-tog small ${ST.hearMel ? 'on' : ''}" id="st-mel-hear" title="${tr('Hear the melody on a piano while it plays')}">${icon('speaker', 14)} ${tr('Hear')}</button>
      <button class="st-tog small" id="st-mel-redo" title="${tr('Detect the melody again from the singer\'s voice')}">${icon('sync', 14)}</button>
      ${ST.notesEdited ? `<button class="st-tog small" id="st-mel-reset" title="${tr('Go back to the melody worked out from the singer')}">${icon('undo', 14)}</button>` : ''}</div>
    ${ST.melEdit ? `<div class="row st-mel-tools"><button class="st-tog small ${ST.midiRec ? 'rec' : ''}" id="st-midi-rec" title="${tr('Play notes on a MIDI keyboard while the song plays: they are added to the melody')}">${icon('record', 14)} ${tr('MIDI notes')}</button><span class="faint" id="st-midi-name" style="font-size:11px">${esc(ST.midiName || '')}</span></div>` : ''}`;
  let keys = '';
  if (ST.melEdit) {
    const { lo, hi } = melRange();
    for (let m = hi; m >= lo; m--) keys += `<div class="pk ${isBlack(m) ? 'b' : 'w'}" data-k="${m}" style="height:${hRow('row')}px">${m % 12 === 0 ? noteName(m) : ''}</div>`;
  }
  return `<div class="st-lyr-h st-notes-h" data-row="note" style="height:${H}px"><i class="st-rs" data-rs="note" title="${tr('Drag to resize; double-click for the usual size')}"></i><div style="flex:1;min-width:0">${tools}<div style="margin-top:6px">${tr('Notes')} ${info}</div></div>${ST.melEdit ? `<div class="st-piano">${keys}</div>` : ''}</div>`;
}
function drawStudio() {
  if (!$('#st-canvas')) return;
  const W = Math.ceil(ST.dur * ST.pps) + 200, lines = ST.song.lines.filter(l => l.start != null);
  const LN = lanes();
  const rs = k => `<i class="st-rs" data-rs="${k}" title="${tr('Drag to resize; double-click for the usual size')}"></i>`;
  $('#st-heads').innerHTML = `<div class="st-ruler-h"></div><div class="st-lyr-h faint" data-row="sec" style="height:${hRow('sec')}px">${tr('Sections')}${rs('sec')}</div>
    <div class="st-lyr-h faint" data-row="lyr" style="height:${hRow('lyr')}px">${tr('Lyrics')}${rs('lyr')}</div>
    <div class="st-lyr-h faint" data-row="word" style="height:${hRow('word')}px">${tr('Words')}${rs('word')}</div>
    ${notesHead()}`
    + trackHead(ST.proj.music, -1) + (ST.d.singer_url ? trackHead(ST.proj.singer, -2) : '') + LN.map(ln => trackHead(ln.lane, ln.clips[0] ?? -3, ln)).join('');
  $('#st-canvas').style.width = W + 'px';
  $('#st-canvas').innerHTML = `<div class="st-ruler" id="st-ruler">${rulerHtml()}</div>
    ${gridHtml(W)}
    <div class="st-secs" data-row="sec" style="height:${hRow('sec')}px">${ST.meta.sections.map((x, i) => `<div class="st-sec" data-i="${i}" style="left:${x.t * ST.pps}px">${esc(x.name)}</div>`).join('')}${ST.meta.outro != null ? `<div class="st-sec outro" style="left:${ST.meta.outro * ST.pps}px">${tr('Outro')}</div>` : ''}${ST.meta.tempos.map((x, i) => `<div class="st-tempo" data-i="${i}" style="left:${x.t * ST.pps}px" title="${tr('Tempo change')}">♩ ${Math.round(x.bpm * 10) / 10}</div>`).join('')}</div>
    <div class="st-lyr" data-row="lyr" style="height:${hRow('lyr')}px">${lines.map(l => `<div class="st-line" data-idx="${l.idx}" style="left:${l.start * ST.pps}px;width:${Math.max(8, (l.end - l.start) * ST.pps)}px" title="${esc(l.text)}"><span lang="${ST.song.song.lang}">${esc(l.text)}</span><i class="edge l"></i><i class="edge r"></i></div>`).join('')}</div>
    <div class="st-words" data-row="word" style="height:${hRow('word')}px">${wordsHtml(lines)}</div>
    <div class="st-noteslane ${ST.melEdit ? 'edit' : ''}" data-row="note" style="height:${noteH()}px">${notesSvg(W)}</div>
    <div class="st-lane" data-row="lane:music" style="height:${laneH('music')}px"><div class="st-clip music" style="left:0;width:${ST.dur * ST.pps}px"><canvas data-k="music"></canvas></div></div>
    ${ST.d.singer_url ? `<div class="st-lane" data-row="lane:singer" style="height:${laneH('singer')}px"><div class="st-clip music singer ${ST.proj.singer.mute ? 'muted' : ''}" style="left:0;width:${(ST.bufs.singer?.duration || ST.dur) * ST.pps}px"><canvas data-k="singer"></canvas></div></div>` : ''}
    ${LN.map(ln => `<div class="st-lane ${ST.arm === ln.key ? 'armed' : ''}" data-lane="${esc(ln.key)}" data-row="lane:${esc(ln.key)}" style="height:${laneH(ln.key)}px;--c:${ln.lane.color}">${ln.clips.length ? '' : `<span class="st-empty-lane faint">${ST.arm === ln.key ? tr('Recording goes here: press R') : tr('Empty track: record into it (●) or import a file (⋯)')}</span>`}${ln.clips.map(i => {
      const l = ST.proj.layers[i], b = ST.bufs[l.voice], full = b ? b.duration : 0, te = l.trim_end ?? full, len = Math.max(0.2, te - (l.trim_start || 0));
      return `<div class="st-clip ${l.mute ? 'muted' : ''} ${ST.selClip === i ? 'sel' : ''}" data-i="${i}" style="left:${l.at * ST.pps}px;width:${len * ST.pps}px;--c:${l.color || 'var(--accent)'}">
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
// bars (strong), beats, and the grid's steps when there's room to see them
function gridHtml(W) {
  if (!ST.grid || !ST.beats) return '';
  const b = ST.beats, bp = (b[ST.beat0i + 1] - b[ST.beat0i]) * ST.pps;
  if (bp < 3) return '';
  const showSteps = gridStep(b[ST.beat0i]) * ST.pps >= 7;
  let bars = '', beats = '', steps = '';
  for (let i = 0; i < b.length - 1; i++) {
    const x = b[i] * ST.pps; if (x < 0) continue; if (x > W) break;
    if (isDownbeat(i) && i >= ST.beat0i) bars += `M${x.toFixed(1)} 0V1`; else beats += `M${x.toFixed(1)} 0V1`;
    if (showSteps) stepsIn(i).slice(1).forEach(p => { steps += `M${(p * ST.pps).toFixed(1)} 0V1`; });
  }
  return `<svg class="st-grid" style="top:26px" width="${W}" height="100%" viewBox="0 0 ${W} 1" preserveAspectRatio="none">
    <path class="g-step" d="${steps}"/><path class="g-beat" d="${beats}"/><path class="g-bar" d="${bars}"/></svg>`;
}
function rulerHtml() {
  if (ST.ruler === 'bars' && ST.beats) {
    const b = ST.beats, bpb = meter().bpb, barPx = (b[ST.beat0i + 1] - b[ST.beat0i]) * bpb * ST.pps;
    const every = [1, 2, 4, 8, 16, 32].find(k => k * barPx >= 34) || 64;
    let out = '';
    for (let i = ST.beat0i, n = 1; i < b.length; i += bpb, n++) {
      if (b[i] > ST.dur) break;
      if ((n - 1) % every === 0) out += `<span class="bar" style="left:${b[i] * ST.pps}px">${n}</span>`;
    }
    return out;
  }
  const tick = ST.pps >= 120 ? 0.5 : ST.pps >= 60 ? 1 : ST.pps >= 25 ? 5 : 10;
  let ruler = '';
  for (let t = 0; t <= ST.dur; t += tick) ruler += `<span style="left:${t * ST.pps}px">${tick < 1 && t % 1 ? '' : fmtTime(t)}</span>`;
  return ruler;
}
function notesSvg(W) {
  const n = ST.notes;
  if (!n.length && !ST.melEdit) return `<div class="faint st-empty-lane">${ST.song.song.kara ? tr('Working out the melody…') : tr('The melody shows once the song has a karaoke version.')}</div>`;
  const { lo, hi } = melRange(), H = noteH() - 8;
  let y, rh, out = '';
  if (ST.melEdit) {
    y = m => 4 + (hi - m) * hRow('row') + hRow('row') / 2; rh = hRow('row') - 2;
    for (let m = hi; m >= lo; m--) if (isBlack(m) || m % 12 === 0) out += `<rect class="${isBlack(m) ? 'row-b' : 'row-c'}" x="0" y="${4 + (hi - m) * hRow('row')}" width="${W}" height="${hRow('row')}"/>`;
  } else {
    y = m => 4 + (hi - m) / (hi - lo) * H; rh = Math.max(3, H / (hi - lo) * 0.8);
  }
  out += n.map((x, i) => `<rect class="nt ${ST.selNotes?.has(x) ? 'sel' : ''}" data-n="${i}" x="${(x[0] * ST.pps).toFixed(1)}" y="${(y(x[2]) - rh / 2).toFixed(1)}" width="${Math.max(3, (x[1] - x[0]) * ST.pps).toFixed(1)}" height="${rh.toFixed(1)}" rx="${Math.min(4, rh / 2).toFixed(1)}"><title>${noteName(x[2])}</title></rect>`).join('');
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
// The wave is drawn in tiles of at most 4000 pixels: one canvas as wide as a long clip zoomed in would be past what
// a browser can draw (it would come out blank)
const PEAK = 0.005, TILE = 4000;
// Only the tiles near what's on screen are drawn (more are added as the timeline scrolls, far ones dropped): a long
// song zoomed in would otherwise make dozens of large images for every track, every time something changes.
function drawWave(cv, keep) {
  const k = cv.dataset.k, pk = ST.peaks[k]; if (!pk) return;
  const i = cv.dataset.i != null ? +cv.dataset.i : null, l = i != null ? ST.proj.layers[i] : null;
  const ts = l ? (l.trim_start || 0) : 0, te = l ? (l.trim_end ?? ST.bufs[k].duration) : ST.bufs[k].duration;
  const lk = k === 'music' || k === 'singer' ? k : l?.lane;
  const w = Math.max(1, Math.round((te - ts) * ST.pps)), h = Math.max(10, laneH(lk) - 12), dpr = window.devicePixelRatio || 1;
  const box = cv.parentElement, sc = $('#st-scroll');
  cv.width = 1; cv.height = 1; cv.style.display = 'none';
  const sig = [w, h, ts, ST.pps, l?.fade_in, l?.fade_out, dpr].join('|');
  if (!keep || box.dataset.sig !== sig) { $$('canvas.wt', box).forEach(x => x.remove()); box.dataset.sig = sig; }
  const left = box.offsetLeft, view0 = (sc ? sc.scrollLeft : 0) - left, view1 = view0 + (sc ? sc.clientWidth : 1600);
  const near0 = view0 - TILE, near1 = view1 + TILE;
  $$('canvas.wt', box).forEach(x => { const x0 = +x.dataset.x0; if (x0 + TILE < near0 - 2 * TILE || x0 > near1 + 2 * TILE) x.remove(); });
  const have = new Set($$('canvas.wt', box).map(x => +x.dataset.x0));
  const color = getComputedStyle(box).color, len = te - ts;
  const fi = l ? Math.min(len, l.fade_in || 0) : 0, fo = l ? Math.min(len, l.fade_out || 0) : 0;
  for (let x0 = Math.max(0, Math.floor(near0 / TILE) * TILE); x0 < Math.min(w, near1); x0 += TILE) {
    if (have.has(x0)) continue;
    const tw = Math.min(TILE, w - x0), t = document.createElement('canvas');
    t.className = 'wt'; t.dataset.x0 = x0; t.width = tw * dpr; t.height = h * dpr;
    Object.assign(t.style, { left: x0 + 'px', width: tw + 'px', height: h + 'px' });
    box.insertBefore(t, cv);
    const c = t.getContext('2d'); c.scale(dpr, dpr); c.fillStyle = color;
    for (let x = 0; x < tw; x++) {
      const X = x0 + x, a = Math.floor((ts + X / ST.pps) / PEAK), b = Math.max(a + 1, Math.floor((ts + (X + 1) / ST.pps) / PEAK));
      let m = 0; for (let j = a; j < b && j < pk.length; j++) if (pk[j] > m) m = pk[j];
      const sec = X / ST.pps, f = Math.min(fi > 0.01 && sec < fi ? sec / fi : 1, fo > 0.01 && sec > len - fo ? (len - sec) / fo : 1);
      const y = Math.max(1, Math.sqrt(m) * h * 0.95 * f);
      c.fillRect(x, (h - y) / 2, 1, y);
    }
    if (fi > 0.01 || fo > 0.01) {  // the fade's line
      c.strokeStyle = color; c.globalAlpha = 0.7; c.lineWidth = 1.2; c.beginPath();
      if (fi > 0.01) { c.moveTo(-x0, h); c.lineTo(fi * ST.pps - x0, 0); }
      if (fo > 0.01) { c.moveTo(w - fo * ST.pps - x0, 0); c.lineTo(w - x0, h); }
      c.stroke();
    }
  }
}
function refreshWaves() { $$('#st-canvas canvas[data-k]').forEach(cv => drawWave(cv, true)); }
// only the melody's row, after a change to the notes (not the whole timeline)
function drawMelody() {
  const lane = $('#st-canvas .st-noteslane'), head = $('#st-heads .st-notes-h');
  if (!lane || !head || Math.round(parseFloat(lane.style.height)) !== Math.round(noteH())) return drawStudio();
  lane.innerHTML = notesSvg(Math.ceil(ST.dur * ST.pps) + 200);
  head.outerHTML = notesHead();
  bindNotes(); bindRowResize();
}
function drawHead() {
  const h = $('#st-head'); if (!h) return;
  h.style.left = (ST.t * ST.pps) + 'px';
  const t = ST.t, el = $('#st-time'); if (el) el.textContent = `${fmtTime(t)}.${Math.floor((t % 1) * 10)}`;
  const bt = $('#st-bar'); if (bt) bt.textContent = barText(t);
  previewSync();
}
function followHead(center) {
  const sc = $('#st-scroll'); if (!sc) return;
  const x = ST.t * ST.pps;
  if (center || x > sc.scrollLeft + sc.clientWidth - 60 || x < sc.scrollLeft) sc.scrollLeft = Math.max(0, x - (center ? sc.clientWidth / 3 : 60));
}
function bindRowResize() {
  $$('#st-heads .st-rs').forEach(hd => {
    const k = hd.dataset.rs, isLane = k.startsWith('lane:');
    hd.ondblclick = e => { e.stopPropagation(); delete ST.hs[k === 'note' && ST.melEdit ? 'row' : k]; stPref('heights', ST.hs); drawStudio(); };
    hd.onpointerdown = e => {
      e.preventDefault(); e.stopPropagation();
      const row = hd.parentElement, y0 = e.clientY, h0 = row.offsetHeight;
      hd.setPointerCapture(e.pointerId);
      const set = ev => {
        const h = Math.max(isLane ? 36 : k === 'note' ? 60 : 22, Math.min(600, h0 + ev.clientY - y0));
        if (k === 'note' && ST.melEdit) { const { lo, hi } = melRange(); ST.hs.row = Math.max(6, Math.min(32, Math.round((h - 8) / (hi - lo + 1)))); }
        else ST.hs[k] = Math.round(h);
        $$(`[data-row="${CSS.escape(k)}"]`).forEach(el => { el.style.height = h + 'px'; });
      };
      hd.onpointermove = set;
      hd.onpointerup = () => { hd.onpointermove = hd.onpointerup = null; stPref('heights', ST.hs); drawStudio(); };
    };
  });
}
function bindStudio() {
  bindRowResize();
  // lane controls (they apply to every clip of the lane)
  $$('#st-heads .st-head').forEach(h => {
    const i = +h.dataset.i, key = h.dataset.lane, x = key ? laneObj(key) : h.hasAttribute('data-singer') ? ST.proj.singer : ST.proj.music;
    const set = v => { if (key) setLane(key, v); else Object.assign(x, v); };
    if ($('[data-col]', h)) $('[data-col]', h).onclick = e => { e.stopPropagation(); colorPick(e.currentTarget, key, x); };
    if ($('[data-arm]', h)) $('[data-arm]', h).onclick = () => { ST.arm = ST.arm === key ? null : key; drawStudio(); };
    if ($('[data-more]', h)) $('[data-more]', h).onclick = e => menu(e.currentTarget, [
      { icon: 'record', label: ST.arm === key ? tr('Stop recording into this track') : tr('Record into this track'), run: () => { ST.arm = ST.arm === key ? null : key; drawStudio(); } },
      { icon: 'download', label: tr('Import an audio file here…'), run: () => importAudio(key) },
      { icon: 'edit', label: tr('Rename'), run: () => $('.st-name', h).select() },
      { icon: 'trash', label: tr('Delete this track'), danger: true, run: () => { snapshot(); ST.proj.layers = ST.proj.layers.filter(l => l.lane !== key); ST.proj.lanes = ST.proj.lanes.filter(l => l.key !== key); if (ST.arm === key) ST.arm = null; delete ST.scores[key]; if (ST.sel === key) { ST.sel = null; ST.selPitch = null; } ST.selClip = null; drawStudio(); studioRefresh(); } }]);
    $('[data-m]', h).onclick = () => { snapshot(); set({ mute: !x.mute }); drawStudio(); studioRefresh(); };
    $('[data-s]', h).onclick = () => { snapshot(); set({ solo: !x.solo }); drawStudio(); studioRefresh(); };
    $$('input[type=range]', h).forEach(r => { fillRange(r); r.addEventListener('pointerdown', snapshot); });
    $('[data-v]', h).oninput = e => { set({ vol: +e.target.value / 100 }); fillRange(e.target); liveGain(); saveProject(); };
    $('[data-v]', h).onchange = () => studioRefresh();
    if ($('[data-p]', h)) { $('[data-p]', h).oninput = e => { set({ pan: +e.target.value / 100 }); fillRange(e.target); saveProject(); }; $('[data-p]', h).onchange = () => studioRefresh(); }
    if ($('.st-name', h)) $('.st-name', h).onchange = e => { snapshot(); set({ name: e.target.value.trim() || x.name }); drawStudio(); saveProject(); };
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
function colorPick(anchor, key, x) {
  const pick = c => { snapshot(); if (key) setLane(key, { color: c }); else x.color = c; drawStudio(); saveProject(); };
  menu(anchor, LANE_COLORS.map((c, k) => ({ label: `<span class="st-swatch" style="background:${c}"></span>${[tr('Pink'), tr('Orange'), tr('Yellow'), tr('Green'), tr('Teal'), tr('Blue'), tr('Purple'), tr('Magenta')][k]}`, html: true, run: () => pick(c) })));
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
async function addLayer(take, name, place, laneKey) {
  const l = await api('studio_layer', { id: ST.id, take, name: name || tr('Layer') + ' ' + (ST.proj.lanes.length + 1) });
  if (ST.d.takes.find(t => t.name === take)?.kind === 'import') l.stereo = true;
  if (place) Object.assign(l, place(l));
  snapshot();
  const ln = (laneKey && laneObj(laneKey)) || newLane(name || l.name);
  l.lane = ln.key;
  for (const k of LANE_KEYS) l[k] = ln[k];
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
  const from = opts.from ?? ST.t, b = beatLen(from), pre = ST.countin && b ? meter().bpb * b : 0;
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
    if (playFrom >= 0) { await rec.begin(recFrom); if (!ST.rec) return; studioPlay(playFrom, pre); }
    else { rec.startAt = 0; studioPlay(playFrom, pre); }
    markOn();
    return;
  }
  const m = S.mic, mr = new MediaRecorder(m.rec.stream), chunks = [];
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  Object.assign(rec, { rec: mr, chunks });
  const lat = () => (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (ST.ctx?.baseLatency || 0) + (ST.ctx?.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
  if (playFrom >= 0) {
    mr.onstart = () => { rec.started = true; rec.t0 = performance.now(); rec.offset = lat(); studioPlay(playFrom, pre); };
    mr.start(1000);
  } else {  // the count-in comes before the song: start writing when the song starts
    rec.startAt = 0;
    rec.begin = () => { rec.started = true; mr.onstart = () => { rec.t0 = performance.now(); rec.recFrom = Math.max(0, studioNow()); rec.offset = lat(); }; mr.start(1000); };
    studioPlay(playFrom, pre);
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
  const name = tr('Layer') + ' ' + (ST.proj.lanes.length + 1), into = ST.arm && laneObj(ST.arm) ? ST.arm : null;
  if (r.native) {
    if (dur < 1.5) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop'); if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn();
      ST.d.takes.unshift(t);
      await addLayer(t.name, name, place, into);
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
    await addLayer(t.name, name, place, into);
    toast('New layer added.');
  } catch (e) { toast(e.message, 'bad'); }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'studio' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
  if (notesKey(e)) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  if (e.code === 'Space') { e.preventDefault(); $('#st-pp').click(); }
  else if (mod && k === 'z') { e.preventDefault(); e.shiftKey ? stRedo() : stUndo(); }
  else if (mod && k === 'y') { e.preventDefault(); stRedo(); }
  else if (mod) return;
  else if (k === 'r') $('#s-rec').click();
  else if (k === 'm') $('#s-mic').click();
  else if (k === 'k') $('#st-click').click();
  else if (k === 'f') $('#st-fs').click();
  else if (k === 'v') previewToggle();
  else if (k === 's') splitAt(ST.t);
  else if (e.key === 'Delete' || e.key === 'Backspace') {
    if (ST.selClip != null) deleteClip(ST.selClip);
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
        const t = ev.altKey ? t0 + (ev.clientX - x0) / ST.pps : snapBeat(t0 + (ev.clientX - x0) / ST.pps); el.style.left = t * ST.pps + 'px';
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
  $$('#st-canvas .st-tempo').forEach(el => el.onclick = e => {
    e.stopPropagation(); const i = +el.dataset.i, x = ST.meta.tempos[i];
    menu({ x: e.clientX, y: e.clientY }, [
      { label: tr('Jump here'), icon: 'play', run: () => studioSeek(x.t, true) },
      { label: tr('Change the tempo…'), icon: 'edit', run: async () => { const v = await askText(tr('Tempo from here (BPM)'), String(x.bpm)); if (v && +v > 20) { snapshot(); x.bpm = +v; saveMeta({ tempos: ST.meta.tempos }); gridChanged(); } } },
      { label: tr('Delete'), icon: 'trash', danger: true, run: () => { snapshot(); ST.meta.tempos.splice(i, 1); saveMeta({ tempos: ST.meta.tempos }); gridChanged(); } }]);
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
        const dt = (ev.clientX - o.x) / ST.pps; if (!moved && Math.abs(ev.clientX - o.x) > 3) { moved = true; snapshot(); } if (!moved) return;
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
      snapshot();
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
    ...(l.kt_hand ? [{ label: tr('Words back to automatic timing'), icon: 'undo', run: async () => { snapshot(); await api('set_word_times', { id: ST.id, idx: l.idx, words: null }); refreshLines(); } }] : [])]);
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
        const dt = (ev.clientX - o.x) / ST.pps; if (!moved && Math.abs(ev.clientX - o.x) > 2) { moved = true; snapshot(); } if (!moved) return;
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

// ---------- tidying the detected melody: whole notes in time with the song ----------
// From the notes heard in the singer's voice: whole semitones (in the song's key if asked), no blips, the same note
// held across a tiny gap made one, a note per sung syllable (split where a syllable starts inside it, its start
// pulled onto the syllable), then starts and ends moved onto the grid (all the way at 100%), with no overlaps.
const KEY_NAMES = ['C', 'C♯', 'D', 'E♭', 'E', 'F', 'F♯', 'G', 'A♭', 'A', 'B♭', 'B'];
function scaleOf(key) {
  const m = /^(\S+)\s+(major|minor)/.exec(key || ''); if (!m) return null;
  const tonic = KEY_NAMES.indexOf(m[1]); if (tonic < 0) return null;
  return (m[2] === 'major' ? [0, 2, 4, 5, 7, 9, 11] : [0, 2, 3, 5, 7, 8, 10]).map(d => (d + tonic) % 12);
}
function syllableStarts() {
  const out = [];
  // a syllable per character (Korean, Japanese, Chinese); in the alphabet, where each syllable starts (l.syl)
  for (const l of ST.song.lines) (l.kt || []).forEach((seg, si) => (seg || []).forEach((c, ci) => {
    if (c && c[0] != null && (!l.syl || (l.syl[si] || []).includes(ci))) out.push(c[0]);
  }));
  return out.sort((a, b) => a - b);
}
// the tidied melody of any song (the singing screen's pitch lane and score use it), with that song's grid
function melodyFor(song, raw) {
  const keep = { meta: ST.meta, beats: ST.beats, beat0i: ST.beat0i, grid: ST.grid, dur: ST.dur, song: ST.song };
  try {
    const s = song.song, js = (v, d) => { try { return JSON.parse(v || '') ?? d; } catch (e) { return d; } };
    ST.meta = { bpm: s.bpm || 0, beat0: s.beat0 || 0, key: s.song_key || '', meter: s.meter || '4/4', division: s.grid_div || '1/16', swing: s.swing || 0,
      tempos: js(s.tempos, []), tidy: { strength: 1, words: true, key: true, flow: true, ...js(s.tidy, {}) }, sections: [], outro: null };
    ST.grid = true; ST.dur = s.duration || 600; ST.song = song;
    buildBeats();
    return tidyNotes(raw);
  } finally { Object.assign(ST, keep); }
}
function retidy() { if (!ST.notesEdited && ST.rawNotes) ST.notes = tidyNotes(ST.rawNotes); }
function tidyNotes(src, o = ST.meta.tidy) {
  const step = t => gridStep(t) || 0.125, beat = t => beatLen(t) || 0.5;
  const scale = o.key !== false ? scaleOf(ST.meta.key) : null, flow = o.flow !== false;
  // 1. the notes as heard (pitch kept exact for now), blips out, the same note across a tiny gap made one
  let n = src.filter(x => x[1] > x[0]).map(x => [x[0], x[1], +x[2]]).sort((a, b) => a[0] - b[0]);
  n = n.filter(x => x[1] - x[0] >= Math.min(0.08, step(x[0]) * 0.4));
  // a short note alone in a rest (a breath, a click, a consonant): not singing
  n = n.filter((x, i) => !(x[1] - x[0] < 0.12 && (i === 0 || x[0] - n[i - 1][1] > 0.15) && (i === n.length - 1 || n[i + 1][0] - x[1] > 0.15)));
  const syl = o.words ? syllableStarts() : [];
  const sylIn = (a, b) => syl.some(s => s > a && s < b);
  const isSyl = t => syl.some(s => Math.abs(s - t) < 0.04);
  const merged = [];
  for (const x of n) {
    const last = merged[merged.length - 1];
    if (last && Math.abs(last[2] - x[2]) < 0.6 && x[0] - last[1] < step(x[0]) * 0.6 && !sylIn(last[1] - 0.03, x[0] + 0.03)) {
      const la = last[1] - last[0], lb = x[1] - x[0];
      last[2] = (last[2] * la + x[2] * lb) / (la + lb); last[1] = Math.max(last[1], x[1]);
    } else merged.push(x);
  }
  n = merged;
  // 2. a note per sung syllable
  if (o.words && syl.length) {
    const out = [];
    for (const x of n) {
      const cuts = syl.filter(s => s > x[0] + 0.1 && s < x[1] - 0.1);
      let a = x[0];
      for (const c of cuts) { out.push([a, c, x[2]]); a = c; }
      out.push([a, x[1], x[2]]);
    }
    n = out;
    for (const s of syl) {
      const k = n.findIndex(x => Math.abs(x[0] - s) < 0.15); if (k < 0) continue;
      n[k][0] = s; if (k > 0 && n[k - 1][1] > s) n[k - 1][1] = s;
    }
  }
  // 3. the melody's flow: notes that don't belong to the line around them come back into it
  if (flow && n.length > 2) flowPitches(n, beat);
  // 4. whole notes, in the key: an out-of-key note goes to the key's note on the side the melody is heading
  for (let i = 0; i < n.length; i++) n[i][2] = inKey(n[i][2], scale, n[i - 1]?.[2], n[i + 1]?.[2]);
  if (flow && n.length > 2) {
    flowPitches(n, beat, true);  // once more, with whole notes: lone spikes left by the rounding
    // a note brought back into the line that now repeats its neighbour, joined to it, is the same note held
    const out = [];
    for (const x of n) {
      const last = out[out.length - 1];
      if (last && (x[3] || last[3]) && last[2] === x[2] && x[0] - last[1] < step(x[0]) && !isSyl(x[0])) { last[1] = Math.max(last[1], x[1]); last[3] = true; }
      else out.push(x);
    }
    n = out;
  }
  // 5. on the grid
  n.forEach(x => { x.rl = x[1] - x[0]; x.rs = x[0]; });  // as sung, for the rhythm's checks
  const str = Math.max(0, Math.min(1, o.strength ?? 1));
  if (ST.grid && ST.beats && str > 0) {
    for (const x of n) {
      const a = snap(x[0]), b = snap(x[1]);
      let s = x[0] + (a - x[0]) * str, e = x[1] + (b - x[1]) * str;
      if (e - s < step(s) * str) e = s + Math.max(step(s) * str, (x[1] - x[0]) * (1 - str));
      x[0] = s; x[1] = e;
    }
  }
  n.sort((a, b) => a[0] - b[0]);
  // 6. the rhythm's flow: a short note on a weak step (not where a syllable starts) is an ornament of the one before,
  // or belongs on the nearest stronger beat; small gaps between sung notes are closed (the voice holds the note)
  if (flow && ST.grid && ST.beats && str >= 0.5) n = flowRhythm(n, step, beat, isSyl);
  for (let i = 0; i < n.length - 1; i++) if (n[i][1] > n[i + 1][0]) n[i][1] = n[i + 1][0];
  return n.filter(x => x[1] - x[0] > 0.03).map(x => [Math.round(x[0] * 1000) / 1000, Math.round(x[1] * 1000) / 1000, Math.round(x[2])]);
}
function inKey(m, scale, prev, next) {
  const r = Math.round(m);
  if (!scale) return r;
  const ok = c => scale.includes(((c % 12) + 12) % 12);
  if (ok(r) && Math.abs(r - m) < 0.6) return r;
  let lo = Math.floor(m), hi = Math.ceil(m);
  while (!ok(lo)) lo--; while (!ok(hi)) hi++;
  if (lo === hi) return lo;
  const dLo = m - lo, dHi = hi - m;
  if (Math.abs(dLo - dHi) > 0.35) return dLo < dHi ? lo : hi;
  const toward = next ?? prev;  // about halfway: the side the melody goes
  return toward == null ? (dLo <= dHi ? lo : hi) : (toward >= m ? hi : lo);
}
// pitches that jump out of the line: an octave slip (far from the notes around, by about 12), a short spike away
// from two neighbours that agree, a short dip-and-back; each goes back into the line
function flowPitches(n, beat, whole = false) {
  const len = x => x[1] - x[0];
  const near = (i, k) => { const out = []; for (let j = Math.max(0, i - k); j <= Math.min(n.length - 1, i + k); j++) if (j !== i) out.push(j); return out; };
  const median = idx => { const v = idx.flatMap(j => Array(Math.max(1, Math.round(len(n[j]) / 0.1))).fill(n[j][2])).sort((a, b) => a - b); return v[v.length >> 1]; };
  // octaves first: compared with the weighted median of the notes around
  for (let i = 0; i < n.length; i++) {
    const med = median(near(i, 4)), d = n[i][2] - med;
    if (Math.abs(d) > 8) { n[i][2] -= 12 * Math.round(d / 12); n[i][3] = true; }
  }
  // spikes: a note at least 4 semitones from both neighbours, which are within 2 of each other, held less than a beat
  // and joined to them (no rest): sung as a slide or a crack, not as a note of the melody
  for (let i = 1; i < n.length - 1; i++) {
    const p = n[i - 1], x = n[i], q = n[i + 1], b = beat(x[0]);
    const joined = x[0] - p[1] < b * 0.75 && q[0] - x[1] < b * 0.75;
    if (!joined || len(x) >= b) continue;
    if (Math.abs(x[2] - p[2]) >= 4 && Math.abs(x[2] - q[2]) >= 4 && Math.abs(p[2] - q[2]) <= 2) { x[2] = len(p) >= len(q) ? p[2] : q[2]; x[3] = true; }
  }
  // a big leap that comes straight back (up-down or down-up over 7+ semitones) on a short note
  for (let i = 1; i < n.length - 1; i++) {
    const p = n[i - 1], x = n[i], q = n[i + 1];
    if (len(x) >= beat(x[0]) * 0.75) continue;
    const a = x[2] - p[2], c = q[2] - x[2];
    if (Math.abs(a) >= 7 && Math.abs(c) >= 7 && Math.sign(a) !== Math.sign(c)) { x[2] = p[2] + (q[2] - p[2]) / 2; x[3] = true; }
  }
  if (whole) for (const x of n) x[2] = Math.round(x[2]);
}
// metrical weight of a time: 4 bar, 3 beat, 2 half beat, 1 quarter of a beat, 0 anything finer
function weightOf(t) {
  const b = ST.beats, i = Math.max(0, Math.min(beatIndex(t + 0.02), b.length - 2)), a = b[i], L = b[i + 1] - a, f = (t - a) / L;
  const at = (x, tol = 0.06) => Math.abs(f - x) * L < Math.max(0.02, L * tol);
  if (at(0) || at(1)) { const j = at(1) ? i + 1 : i; return isDownbeat(j) ? 4 : 3; }
  if (at(0.5)) return 2;
  if (at(0.25) || at(0.75) || at(1 / 3) || at(2 / 3)) return 1;
  return 0;
}
function flowRhythm(n, step, beat, isSyl) {
  const out = [];
  for (const x of n) {
    const prev = out[out.length - 1], len = x[1] - x[0], w = weightOf(x[0]), st = step(x[0]);
    if (w <= 1 && !isSyl(x[0])) {
      // an ornament: short, right after a note it barely moves from → part of that note
      // (a grace note: very short as sung, and sung right after the other one)
      if (prev && len <= st * 1.5 && x.rl < 0.15 && x.rs - (prev.rs + prev.rl) < 0.1 && Math.abs(x[2] - prev[2]) <= 2) { prev[1] = Math.max(prev[1], x[1]); continue; }
      // otherwise its start goes to the nearest half beat or stronger, when that's within a step and stays after the last note
      const b = beat(x[0]), cand = [snapTo(x[0], b / 2, -1), snapTo(x[0], b / 2, 1)].filter(t => Math.abs(t - x[0]) <= st * 1.01 && (!prev || t >= prev[0] + st * 0.9) && t < x[1] - st * 0.5);
      if (cand.length) { const t = cand.sort((a, c) => Math.abs(a - x[0]) - Math.abs(c - x[0]))[0]; if (prev && prev[1] > t) prev[1] = t; x[0] = t; }
    }
    // a lone tiny note in a rest: a breath or a click, not singing
    if (len <= st * 1.01 && (!prev || x[0] - prev[1] >= beat(x[0]) / 2) && !isSyl(x[0])) { x.lone = true; }

    out.push(x);
  }
  // a tiny note with rests on both sides isn't part of the melody
  const kept = out.filter((x, i) => !(x.lone && (i === out.length - 1 || out[i + 1][0] - x[1] >= beat(x[1]) / 2)));
  for (let i = 0; i < kept.length - 1; i++) { const gap = kept[i + 1][0] - kept[i][1]; if (gap > 0 && gap < beat(kept[i][1]) / 2) kept[i][1] = kept[i + 1][0]; }
  return kept;
}
// the nearest point of a 'size' grid laid on the beats, before (-1) or after (1) t
function snapTo(t, size, dir) {
  const b = ST.beats, i = Math.max(0, Math.min(beatIndex(t), b.length - 2)), a = b[i], L = b[i + 1] - a, per = Math.max(1, Math.round(L / size));
  const k = (t - a) / (L / per);
  return a + (dir < 0 ? Math.floor(k + 1e-6) : Math.ceil(k - 1e-6)) * (L / per);
}
function tidyPop(anchor) {
  $$('.vlook-pop').forEach(x => x.remove());
  const o = ST.meta.tidy, pop = document.createElement('div'); pop.className = 'vlook-pop st-fx-pop';
  pop.innerHTML = `<div class="t">${tr('Tidy the melody')}</div>
    <div class="faint" style="margin:2px 0 10px">${tr('The notes heard in the voice, put in time with the song: whole notes, no blips, on the grid.')}</div>
    <div class="t">${tr('On the grid')} <span class="mono faint" id="td-sv">${Math.round((o.strength ?? 1) * 100)}%</span></div><input type="range" id="td-s" min="0" max="100" step="10" value="${Math.round((o.strength ?? 1) * 100)}">
    <div class="faint" style="margin:2px 0 8px">${tr('100%: right on the grid. Less: only partway, more like it was sung.')}</div>
    <label class="row rp-row" style="padding:6px 2px"><span style="flex:1">${tr('A note per syllable')}<div class="faint" style="font-size:12px">${tr('Notes start where the words are sung')}</div></span><label class="switch"><input type="checkbox" id="td-w" ${o.words ? 'checked' : ''}><span></span></label></label>
    <label class="row rp-row" style="padding:6px 2px"><span style="flex:1">${tr('Follow the melody')}<div class="faint" style="font-size:12px">${tr('No sudden spikes, octave slips or stray off-beat notes: each note fits the line around it')}</div></span><label class="switch"><input type="checkbox" id="td-f" ${o.flow !== false ? 'checked' : ''}><span></span></label></label>
    <label class="row rp-row" style="padding:6px 2px"><span style="flex:1">${tr('Keep in the key')}${ST.meta.key ? ` <span class="faint">(${esc(ST.meta.key)})</span>` : ''}<div class="faint" style="font-size:12px">${tr('Notes outside it go to the nearest one in it')}</div></span><label class="switch"><input type="checkbox" id="td-k" ${o.key !== false ? 'checked' : ''} ${ST.meta.key ? '' : 'disabled'}><span></span></label></label>
    ${ST.notesEdited ? `<div class="faint" style="margin:8px 0">${tr('Your melody was changed by hand, so these settings don\'t change it on their own.')}</div><button class="btn tonal small" id="td-apply">${tr('Tidy my melody now')}</button>` : ''}`;
  document.body.appendChild(pop);
  const r = anchor.getBoundingClientRect();
  Object.assign(pop.style, { position: 'fixed', left: Math.min(innerWidth - 330, r.left) + 'px', top: (r.bottom + 6) + 'px', bottom: 'auto', transform: 'none', width: '310px', zIndex: 60 });
  $$('input[type=range]', pop).forEach(fillRange);
  const save = () => { saveMeta({ tidy: ST.meta.tidy }); retidy(); drawMelody(); };
  $('#td-s', pop).oninput = e => { fillRange(e.target); $('#td-sv', pop).textContent = e.target.value + '%'; o.strength = +e.target.value / 100; clearTimeout(ST.tdT); ST.tdT = setTimeout(save, 120); };
  $('#td-w', pop).onchange = e => { o.words = e.target.checked; save(); };
  $('#td-k', pop).onchange = e => { o.key = e.target.checked; save(); };
  $('#td-f', pop).onchange = e => { o.flow = e.target.checked; save(); };
  if ($('#td-apply', pop)) $('#td-apply', pop).onclick = () => { snapshot(); ST.notes = tidyNotes(ST.notes); saveNotes(); drawMelody(); pop.remove(); };
  pop.onclick = e => e.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}

// ---------- the melody: a piano roll ----------
let notesT;
function saveNotes() { clearTimeout(notesT); notesT = setTimeout(async () => { try { const r = await api('notes_save', { id: ST.id, notes: ST.notes }); ST.notesEdited = r.edited; } catch (e) { toast(e.message, 'bad'); } }, 400); }
function bindNotes() {
  $('#st-mel-edit') && ($('#st-mel-edit').onclick = () => { ST.melEdit = !ST.melEdit; ST.mr = null; ST.mr = ST.melEdit ? melRange() : null; ST.selNotes = new Set(); if (ST.melEdit) midiOn(); drawStudio(); });
  $('#st-mel-tidy') && ($('#st-mel-tidy').onclick = e => { e.stopPropagation(); tidyPop(e.currentTarget); });
  $('#st-mel-hear') && ($('#st-mel-hear').onclick = () => { ST.hearMel = !ST.hearMel; stPref('hearMel', ST.hearMel); drawStudio(); if (ST.playing && !ST.rec) studioPlay(studioNow()); });
  $('#st-mel-redo') && ($('#st-mel-redo').onclick = async () => {
    if (ST.notesEdited && !(await confirmSheet(tr('Detect the melody again?'), tr('Your changes to the notes are replaced by what is heard in the voice. Undo brings them back.'), tr('Detect again')))) return;
    const b = $('#st-mel-redo'); b.disabled = true; b.innerHTML = '…';
    try {
      snapshot();
      const r = await api('redetect_melody', { id: ST.id });
      ST.rawNotes = r.detected || []; ST.notesEdited = false;
      if (r.key) { ST.meta.key = r.key; const k = $('#st-keyname'); if (k) k.textContent = r.key; }
      retidy(); drawStudio();
      toast(tr('Melody detected again: {n} notes.').replace('{n}', ST.notes.length) + (r.key ? ' · ' + r.key : ''));
    } catch (e) { toast(e.message, 'bad'); drawStudio(); }
  });
  $('#st-mel-reset') && ($('#st-mel-reset').onclick = async () => {
    if (!(await confirmSheet(tr('Go back to the detected melody?'), tr('Your changes to the notes are removed.'), tr('Go back'), true))) return;
    snapshot(); const r = await api('notes_save', { id: ST.id, notes: null }); ST.rawNotes = r.detected || r.notes; ST.notesEdited = false; retidy(); drawMelody();
  });
  $('#st-midi-rec') && ($('#st-midi-rec').onclick = () => { ST.midiRec = ST.midiRec ? null : {}; drawStudio(); if (ST.midiRec && !ST.midi) toast(tr('No MIDI keyboard found. Plug one in, then turn Edit off and on.')); });
  $$('.st-piano .pk').forEach(k => k.onpointerdown = e => { e.preventDefault(); const v = synthNote(+k.dataset.k); k.classList.add('down'); const up = () => { v.stop(); k.classList.remove('down'); removeEventListener('pointerup', up); }; addEventListener('pointerup', up); });
  const lane = $('.st-noteslane.edit'); if (!lane) return;
  const { hi } = melRange();
  const svg = $('svg', lane);
  ST.selNotes ||= new Set();
  const pos = e => { const r = svg.getBoundingClientRect(); return { t: (e.clientX - r.left) / ST.pps, m: Math.round(hi - (e.clientY - r.top - 4 - hRow('row') / 2) / hRow('row')), x: e.clientX - r.left, y: e.clientY - r.top }; };
  svg.ondblclick = e => {
    if (e.target.classList.contains('nt')) return;
    const p = pos(e), st = gridStep(p.t), len = st ? Math.max(st, 0.12) : 0.3, s = snap(p.t, 4, e.altKey);
    snapshot(); const n = [s, s + len, p.m]; ST.notes.push(n); ST.notes.sort((a, c) => a[0] - c[0]);
    ST.selNotes = new Set([n]); synthNote(p.m, null, 0.3);
    saveNotes(); drawMelody();
  };
  // the pointer shows what a press would do: lengthen (a note's right edge), move (a note), pick or add (the empty roll)
  const cursorAt = e => {
    const r = e.target.closest?.('rect.nt');
    if (!r) return 'crosshair';
    const bx = r.getBoundingClientRect();
    return e.clientX > bx.right - 6 ? 'ew-resize' : 'grab';
  };
  svg.addEventListener('pointermove', e => { if (!svg.dragging) svg.style.cursor = cursorAt(e); });
  svg.onpointerdown = e => {
    if (e.button !== 0) return;
    const r = e.target.closest('rect.nt'), p0 = pos(e);
    svg.dragging = true;
    const cur = cursorAt(e); svg.style.cursor = cur === 'grab' ? 'grabbing' : cur;
    const done = () => { svg.dragging = false; svg.removeEventListener('pointerup', done); };
    svg.addEventListener('pointerup', done);
    svg.setPointerCapture(e.pointerId);
    if (!r) {  // a box drawn on the empty roll selects the notes it touches (Shift: add to them)
      const box = document.createElement('div'); box.className = 'st-marquee'; lane.appendChild(box);
      const was = e.shiftKey ? new Set(ST.selNotes) : new Set();
      let moved = false;
      svg.onpointermove = ev => {
        const p = pos(ev); if (!moved && Math.hypot(p.x - p0.x, p.y - p0.y) > 4) moved = true; if (!moved) return;
        const x0 = Math.min(p0.x, p.x), x1 = Math.max(p0.x, p.x), y0 = Math.min(p0.y, p.y), y1 = Math.max(p0.y, p.y);
        Object.assign(box.style, { left: x0 + 'px', top: y0 + 'px', width: (x1 - x0) + 'px', height: (y1 - y0) + 'px' });
        const t0 = x0 / ST.pps, t1 = x1 / ST.pps, mTop = hi - (y0 - 4) / hRow('row'), mBot = hi - (y1 - 4) / hRow('row');
        ST.selNotes = new Set(was);
        for (const n of ST.notes) if (n[1] > t0 && n[0] < t1 && n[2] + 0.5 > mBot && n[2] - 0.5 < mTop) ST.selNotes.add(n);
        $$('rect.nt', svg).forEach(el => el.classList.toggle('sel', ST.selNotes.has(ST.notes[+el.dataset.n])));
      };
      svg.onpointerup = () => { svg.onpointermove = svg.onpointerup = null; box.remove(); if (!moved && !e.shiftKey) { ST.selNotes = new Set(); $$('rect.nt.sel', svg).forEach(el => el.classList.remove('sel')); } };
      return;
    }
    // a note: picks it (Shift: adds or removes it); dragging moves every picked note, its right edge lengthens them all
    const n = ST.notes[+r.dataset.n];
    if (e.shiftKey) { if (ST.selNotes.has(n)) ST.selNotes.delete(n); else ST.selNotes.add(n); }
    else if (!ST.selNotes.has(n)) ST.selNotes = new Set([n]);
    $$('rect.nt', svg).forEach(el => el.classList.toggle('sel', ST.selNotes.has(ST.notes[+el.dataset.n])));
    if (!ST.selNotes.has(n)) { svg.onpointerup = () => { svg.onpointerup = null; }; return; }
    const bx = r.getBoundingClientRect(), mode = e.clientX > bx.right - 6 ? 'len' : 'move';
    const orig = new Map([...ST.selNotes].map(x => [x, [...x]])), o = orig.get(n);
    const rectOf = new Map($$('rect.nt', svg).map(el => [ST.notes[+el.dataset.n], el]));
    let moved = false, lastDm = 0;
    synthNote(n[2], null, 0.25);
    svg.onpointermove = ev => {
      const p = pos(ev);
      if (!moved && (Math.abs(p.x - p0.x) > 2 || p.m !== p0.m)) { moved = true; snapshot(); }
      if (!moved) return;
      const { lo: L, hi: Hh } = melRange();
      if (mode === 'len') {
        const dl = Math.max(0.05 - (o[1] - o[0]), snap(o[1] + (p.t - p0.t), 4, ev.altKey) - o[1]);
        for (const [x, ox] of orig) x[1] = Math.max(ox[0] + 0.05, ox[1] + dl);
      } else {
        const dt = snap(o[0] + (p.t - p0.t), 4, ev.altKey) - o[0], dm = p.m - p0.m;
        for (const [x, ox] of orig) { x[0] = Math.max(0, ox[0] + dt); x[1] = x[0] + (ox[1] - ox[0]); x[2] = Math.max(21, Math.min(108, ox[2] + dm)); }
        if (dm !== lastDm) { lastDm = dm; synthNote(n[2], null, 0.2); }
      }
      for (const x of orig.keys()) {
        const el = rectOf.get(x); if (!el) continue;
        el.setAttribute('x', (x[0] * ST.pps).toFixed(1)); el.setAttribute('width', Math.max(3, (x[1] - x[0]) * ST.pps).toFixed(1));
        el.setAttribute('y', (4 + (Hh - Math.max(L, Math.min(Hh, x[2]))) * hRow('row') + 1).toFixed(1));
      }
    };
    svg.onpointerup = () => { svg.onpointermove = svg.onpointerup = null; if (moved) { ST.notes.sort((a, c) => a[0] - c[0]); saveNotes(); drawMelody(); } };
  };
}
// the picked notes, from the keyboard: Delete, arrows (up/down a semitone, Shift an octave; left/right a grid step),
// Ctrl+A picks them all, Ctrl+D copies them right after themselves
function notesKey(e) {
  if (!ST.melEdit) return false;
  const k = e.key, mod = e.ctrlKey || e.metaKey, sel = ST.selNotes || new Set();
  if (mod && k.toLowerCase() === 'a') { ST.selNotes = new Set(ST.notes); drawMelody(); return true; }
  if (!sel.size) return false;
  if (k === 'Delete' || k === 'Backspace') { snapshot(); ST.notes = ST.notes.filter(n => !sel.has(n)); ST.selNotes = new Set(); saveNotes(); drawMelody(); return true; }
  if (k === 'ArrowUp' || k === 'ArrowDown') { snapshot(); const d = (k === 'ArrowUp' ? 1 : -1) * (e.shiftKey ? 12 : 1); sel.forEach(n => { n[2] = Math.max(21, Math.min(108, n[2] + d)); }); synthNote([...sel][0][2], null, 0.2); saveNotes(); drawMelody(); return true; }
  if (k === 'ArrowLeft' || k === 'ArrowRight') {
    snapshot(); const d = (k === 'ArrowRight' ? 1 : -1) * (gridStep() || 0.125);
    sel.forEach(n => { const l = n[1] - n[0]; n[0] = Math.max(0, n[0] + d); n[1] = n[0] + l; }); ST.notes.sort((a, c) => a[0] - c[0]); saveNotes(); drawMelody(); return true;
  }
  if (mod && k.toLowerCase() === 'd') {
    snapshot(); const a = Math.min(...[...sel].map(n => n[0])), b = Math.max(...[...sel].map(n => n[1]));
    const copies = [...sel].map(n => [n[0] + (b - a), n[1] + (b - a), n[2]]); ST.notes.push(...copies); ST.notes.sort((x, y) => x[0] - y[0]);
    ST.selNotes = new Set(copies); saveNotes(); drawMelody(); return true;
  }
  return false;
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
            clearTimeout(ST.midiDraw); ST.midiDraw = setTimeout(drawMelody, 150);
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
