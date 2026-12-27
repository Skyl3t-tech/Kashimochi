// Studio: the page, undo and redo, the grid, sound. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ STUDIO
// A song's takes as clips over the music: main vocal, ad-libs, harmonies. Clips sit on lanes; each lane has its
// volume, pan, mute, solo, echo and reverb. Clips can be moved, trimmed, split and faded; new ones are recorded
// over the others, with a click and a count-in. The timeline also holds the song's sections, outro, lyric lines,
// the words' timing and the melody (editable, with a piano and a MIDI keyboard).
// Everything plays in the window (Web Audio); the final mix is made by the app as one file, with the same effects.
const ST = { pps: 40, grid: true };  // pixels per second on the timeline
// row heights, each one resizable by its handle (kept on this computer): sections, lyrics, words, notes (or the piano
// roll's row height), and every track
const ROW_DEF = { sec: 30, lyr: 34, word: 30, note: 120, row: 12, lane: 76, roll: 300 };
const hRow = k => ((ST.hs ||= stPref('heights') || {})[k] ?? ROW_DEF[k]);
const laneH = key => { const hs = (ST.hs ||= stPref('heights') || {}); return rollOpen(key) ? hRow('roll') : hs['lane:' + key] ?? ROW_DEF.lane; };
const SECTION_NAMES = ['Intro', 'Verse 1', 'Pre-chorus', 'Chorus', 'Verse 2', 'Bridge', 'Chorus 2', 'Final chorus', 'Interlude', 'Rap', 'Post-chorus'];
const NOTE_NAMES = ['C', 'C♯', 'D', 'D♯', 'E', 'F', 'F♯', 'G', 'G♯', 'A', 'A♯', 'B'];
const noteName = m => NOTE_NAMES[((m % 12) + 12) % 12] + (Math.floor(m / 12) - 1);
const isBlack = m => [1, 3, 6, 8, 10].includes(((m % 12) + 12) % 12);
// the rooms for reverb, the same files and numbers as the exported mix (features/studio/fx.py: ROOM_GAIN, ROOM_WET)
const ROOMS = [['room', 'Small room'], ['hall', 'Hall'], ['plate', 'Plate']];
const ROOM_GAIN = { room: 0.0811, hall: 0.0503, plate: 0.0513 }, ROOM_WET = 0.6;
const stPref = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('lyricards.st.' + k)); localStorage.setItem('lyricards.st.' + k, JSON.stringify(v)); } catch (e) { return null; } };

async function pageStudio({ id }) {
  const navAt = S.nav;
  let d, song;
  let vers;
  try { [d, song, vers] = await Promise.all([api('studio', { id }), api('song', { id }), api('studio_versions', { id })]); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  player().pause();
  studioStop();
  S.song = song;
  Object.assign(ST, { id, d, song, proj: d.project, versions: vers, bufs: {}, peaks: {}, t: 0, playing: false, dur: song.song.duration || 60, notes: [], notesEdited: false,
    sel: null, selPitch: null, scores: {}, selClip: null, selNotes: new Set(), undo: [], redo: [], melEdit: false, midiRec: null,
    click: !!stPref('click'), preview: !!stPref('preview'), countin: stPref('countin') ?? true });
  let secs = []; try { secs = JSON.parse(song.song.sections || '[]'); } catch (e) { }
  const js = (v, d) => { try { return JSON.parse(v || '') ?? d; } catch (e) { return d; } };
  ST.meta = { bpm: song.song.bpm || 0, beat0: song.song.beat0 || 0, key: song.song.song_key || '', outro: song.song.outro ?? null, sections: secs,
    meter: song.song.meter || '4/4', division: song.song.grid_div || '1/16', swing: song.song.swing || 0, tempos: js(song.song.tempos, []),
    tidy: { strength: 1, words: true, key: true, flow: true, ...js(song.song.tidy, {}) } };
  ST.ruler = stPref('ruler') || 'time';
  buildBeats();
  ST.proj.layers.forEach((l, i) => { if (l.name === 'Main vocal') l.name = tr('Main vocal'); if (!l.lane) l.lane = 'L' + i + '-' + Math.random().toString(36).slice(2, 6); });
  syncLanes();
  ensureMelodyLane();
  ST.proj.singer ||= { vol: 1, pan: 0, mute: true, solo: false };
  ST.proj.master ||= { vol: 1, limiter: true };
  ST.mixer = !!stPref('mixer'); ST.mixLufs = null; ST.strips = {};
  takesOpen();
  document.body.classList.add('studio-full');
  const s = song.song;
  $('#main').innerHTML = `<div class="page studio" style="max-width:1500px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" title="Back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 class="notr" style="font-size:26px">${nmH(s)}</h1><div class="artist">Studio${ST.proj.key ? ` · ${tr('Key')} ${keyText(ST.proj.key)}` : ''}${ST.versions?.current ? `<span class="st-vername"> · ${esc(ST.versions.current)}</span>` : ''}</div></div>
      <div class="row" style="gap:8px"><button class="icon-btn" id="st-fs" title="${ST.full ? tr('Leave full screen (F or Esc)') : tr('Full screen (F)')}">${icon(ST.full ? 'shrink' : 'expand', 20)}</button><button class="btn tonal" id="st-vers" title="${tr('Versions: named copies of this project, to switch between')}">${icon('copy', 18)} ${tr('Versions')}</button><button class="btn tonal" id="st-takes" title="${tr('Everything recorded for this song: add, lock or delete takes')}">${icon('record', 18)} ${tr('Takes')}</button><button class="btn tonal" id="st-add">${icon('plus', 18)} ${tr('Add a track')}</button>
        <button class="btn primary" id="st-export">${icon('download', 18)} Export the mix</button></div>
    </div>
    <div class="st-transport card">
      <button class="icon-btn filled" id="st-pp" title="Play or pause">${icon('play', 26)}</button>
      <button class="icon-btn" id="st-home" title="To the start">${icon('prev')}</button>
      <span class="mono" id="st-time">0:00.0</span>
      <span class="mic-ctl ${S.mic ? 'on' : ''}"><button class="icon-btn" id="s-mic" title="Microphone on or off (M)">${icon('mic')}</button><span class="mic-meter"><i id="s-level"></i></span>
        <span class="vlook-wrap mic-wrap"><button class="icon-btn" id="s-micset" title="Hear yourself, echo, which microphone">${icon('headphones')}</button></span>
        <button class="icon-btn rec" id="s-rec" title="Record a new layer from here (R)">${icon('record')}</button></span>
      <button class="st-tog ${ST.click ? 'on' : ''}" id="st-click" title="${tr('A click on every beat (K)')}">${icon('metronome', 17)} ${tr('Click')}</button>
      <button class="st-tog ${ST.loop?.on ? 'on' : ''}" id="st-loop" title="${tr('Play a part again and again (L). Shift-drag on the ruler to set it, or right-click a section or a clip. Right-click here: the run-up before each time round')}">${icon('loop', 17)} ${tr('Loop')}</button>
      <button class="st-tog ${ST.countin ? 'on' : ''}" id="st-countin" title="${tr('One bar of clicks before recording starts')}">${tr('Count-in')}</button>
      <span class="st-sep"></span>
      <button class="icon-btn" id="st-undo" title="${tr('Undo')} (Ctrl+Z)">${icon('undo', 20)}</button>
      <button class="icon-btn" id="st-redo" title="${tr('Redo')} (Ctrl+Shift+Z)">${icon('redo', 20)}</button>
      <button class="icon-btn" id="st-split" title="${tr('Split the clip at the playhead')} (S)">${icon('scissors', 20)}</button>
      <span class="st-sep"></span>
      <button class="st-tog ${ST.preview ? 'on' : ''}" id="st-prev" title="${tr('Watch the video with the lyrics, to check their timing (V)')}">${icon('film', 16)} ${tr('Preview')}</button>
      <button class="st-tog ${ST.mixer ? 'on' : ''}" id="st-mixer" title="${tr('Mixing table: the volume, balance and tone of every source side by side')}">${icon('sliders', 16)} ${tr('Mixer')}</button>
      <span class="spacer"></span>
      <label style="display:inline-flex;align-items:center;gap:var(--sp-2);white-space:nowrap"><span class="faint">Zoom</span><input type="range" id="st-zoom" min="10" max="400" step="5" value="${ST.pps}" style="width:110px"></label>
      <span class="st-sep"></span>
      <div class="st-master" title="${tr('Master: the whole mix, as heard and as exported')}"><b>${tr('Master')}</b>
        <input type="range" id="st-mvol" aria-label="Volume" min="0" max="150" step="5" value="${Math.round(ST.proj.master.vol * 100)}" style="width:100px">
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
    <div class="st-mix card" id="st-mix" hidden></div>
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
      { icon: 'download', label: tr('Import an audio file'), run: () => importAudio(null) },
      { icon: 'piano', label: tr('Instrument track: the melody on piano'), run: () => instNew(true) },
      { icon: 'piano', label: tr('Empty instrument track (draw notes or play a MIDI keyboard)'), run: () => instNew(false) },
      ...(free.length ? ['-', ...free.map(t => ({ icon: t.kind === 'import' ? 'music' : 'record', label: `${t.label || new Date(t.created * 1000).toLocaleString(uiLocale())} · ${fmtTime(t.duration)}`, run: () => addLayer(t.name) }))] : [])]);
  };
  $('#st-fs').onclick = () => studioFull();
  $('#st-mixer').onclick = mixToggle;
  $('#st-takes').onclick = studioTakesSheet;
  $('#st-vers').onclick = versionsSheet;
  fillRange($('#st-mvol'));
  $('#st-mvol').addEventListener('pointerdown', snapshot);
  $('#st-mvol').oninput = e => { fillRange(e.target); ST.proj.master.vol = +e.target.value / 100; if (ST.bus) ST.bus.gain.value = ST.proj.master.vol; mixDraw(); saveProject(); };
  $('#st-limit').onclick = () => { snapshot(); ST.proj.master.limiter = !ST.proj.master.limiter; $('#st-limit').classList.toggle('on', ST.proj.master.limiter); masterWire(); mixDraw(); saveProject(); };
  $('#st-export').onclick = () => exportSheet(id);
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
  $('#st-loop').onclick = loopToggle;
  $('#st-loop').oncontextmenu = loopMenu;
  $('#st-ruler-mode').onclick = () => { ST.ruler = ST.ruler === 'bars' ? 'time' : 'bars'; stPref('ruler', ST.ruler); $('#st-ruler-mode').classList.toggle('on', ST.ruler === 'bars'); drawStudio(); };
  $('#st-tap').onclick = tapTempo;
  $('#st-detect').onclick = () => detectGrid(true);
  $('#st-grid').onchange = e => { ST.grid = e.target.checked; drawStudio(); };
  $('#st-sec-add').onclick = e => menu(e.currentTarget, SECTION_NAMES.map(n => ({ label: tr(n), run: () => { snapshot(); addSection(tr(n)); } }))
    .concat(['-', { label: tr('Other name'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ''); if (n) { snapshot(); addSection(n); } } }]));
  $('#st-outro').onclick = () => { snapshot(); ST.meta.outro = snapBeat(ST.t); saveMeta({ outro: ST.meta.outro }); drawStudio(); toast(tr('The outro starts here.')); };
  $('#st-scroll').addEventListener('scroll', () => { if (ST.waveT) return; ST.waveT = requestAnimationFrame(() => { ST.waveT = null; refreshWaves(); }); });
  $('#st-scroll').addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    const sc = $('#st-scroll'), r = sc.getBoundingClientRect(), at = (sc.scrollLeft + e.clientX - r.left) / ST.pps;
    if (e.target.closest('.st-roll')) rollZoomY(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientY);  // over a piano roll: the keys too
    zoomTo(ST.pps * (e.deltaY < 0 ? 1.2 : 1 / 1.2), at, e.clientX - r.left);
  }, { passive: false });
  undoButtons();
  drawStudio();
  loadNotes();
  if (!ST.meta.bpm) detectGrid(false);
  await loadBuffers();
  for (const c of ST.proj.comps) await compScore(c.lane);
}
function zoomTo(pps, at = ST.t, px = null) {
  ST.pps = Math.max(10, Math.min(400, Math.round(pps)));
  const z = $('#st-zoom'); if (z) { z.value = ST.pps; fillRange(z); }
  drawStudio();
  const sc = $('#st-scroll'); if (sc) sc.scrollLeft = Math.max(0, at * ST.pps - (px ?? sc.clientWidth / 3));
}
async function loadNotes() {
  ST.noteTarget = null; ST.melodyNotes = null;
  try { const r = await api('notes_of', { id: ST.id }); ST.rawNotes = r.detected || []; ST.notes = r.notes || []; ST.notesEdited = !!r.edited; } catch (e) { ST.notes = []; ST.rawNotes = []; }
  retidy();
  if (S.page === 'studio') drawStudio();
}

// ---------- undo / redo: the clips and lanes, sections and outro, and the melody ----------
// the lyric lines as undo sees them: their text, times, and words timed by hand
const linesNow = () => ST.song.lines.map(l => ({ idx: l.idx, text: l.text, start: l.start, end: l.end, words: l.kt_hand ? wordSpans(l) : null }));
function stateNow() { return JSON.stringify({ proj: ST.proj, sections: ST.meta.sections, outro: ST.meta.outro, notes: melodyNotes(), tempos: ST.meta.tempos, beat0: ST.meta.beat0, lines: linesNow() }); }
function snapshot() { ST.undo.push(stateNow()); if (ST.undo.length > 60) ST.undo.shift(); ST.redo = []; undoButtons(); }
function undoButtons() { const u = $('#st-undo'), r = $('#st-redo'); if (u) u.disabled = !ST.undo?.length; if (r) r.disabled = !ST.redo?.length; }
function restore(json) {
  const x = JSON.parse(json), notesBefore = JSON.stringify(melodyNotes());
  ST.proj = x.proj; ST.meta.sections = x.sections; ST.meta.outro = x.outro;
  if (ST.noteTarget) {  // a track's notes are being edited: they come back with its lane; the melody waits aside
    ST.melodyNotes = x.notes; const ln = laneObj(ST.noteTarget);
    if (ln) ST.notes = ln.notes ||= []; else { ST.notes = x.notes; ST.noteTarget = null; ST.melEdit = false; }
  } else ST.notes = x.notes;
  if (x.tempos) { ST.meta.tempos = x.tempos; ST.meta.beat0 = x.beat0; buildBeats(); }
  saveMeta({ sections: ST.meta.sections, outro: ST.meta.outro, tempos: ST.meta.tempos, beat0: ST.meta.beat0 });
  if (JSON.stringify(melodyNotes()) !== notesBefore) saveMelody();
  ST.selClip = null; ST.selNotes = new Set();
  if (x.lines) restoreLines(x.lines);
  masterShow(); masterWire();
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
  if (!ST.irs || ST.irsRate !== studioCtx().sampleRate) {  // the reverb rooms (made once for this audio clock's rate)
    ST.irs = {}; ST.irsRate = studioCtx().sampleRate;
    ROOMS.forEach(async ([k]) => { try { ST.irs[k] = await decode(`/ir/${k}.wav`); } catch (e) { console.warn('room', k, e); } });
  }
  const jobs = [['music', ST.d.music_url], ...(ST.d.singer_url ? [['singer', ST.d.singer_url]] : []), ...ST.proj.layers.map(l => [l.voice, `/media/takes/${l.voice}`]),
    ...ST.proj.layers.filter(l => l.tune?.file).map(l => [l.tune.file, `/media/takes/${l.tune.file}`])];
  const id = ST.id, bufs = ST.bufs, peaks = ST.peaks;
  await Promise.all([...new Map(jobs)].map(async ([k, url]) => {
    if (bufs[k]) return;
    try { const b = await decode(url); peaks[k] = peaksOf(b, PEAK); bufs[k] = b; }
    catch (e) { console.log('decode', k, e); }
    if (ST.id !== id) return;
    if (k === 'music' && ST.bufs.music) { ST.dur = ST.bufs.music.duration; buildBeats(); }
    if (S.page === 'studio') drawStudio();
  }));
  tuneCheck();
  // the takes waiting under the tracks: one at a time, their waveform kept; their sound too (so a switch is instant),
  // up to TAKES_KEPT seconds in all: past that it's read again when the take is used
  let kept = 0;
  for (const v of new Set((ST.proj.comps || []).flatMap(c => c.takes.map(t => t.voice)))) {
    if (bufs[v]) { kept += bufs[v].duration; continue; }
    if (peaks[v] && kept > TAKES_KEPT) continue;
    try {
      const b = await decode(`/media/takes/${v}`);
      if (ST.id !== id || ST.bufs !== bufs) return;
      peaks[v] = peaksOf(b, PEAK);
      if (kept + b.duration <= TAKES_KEPT) { bufs[v] = b; kept += b.duration; }
    } catch (e) { console.log('decode', v, e); }
    $$('#st-canvas .st-take-row').forEach(r => compWave(r));
  }
}
const TAKES_KEPT = 1200;
function peaksOf(buf, per = 0.02) {
  const ch = buf.getChannelData(0), step = Math.max(1, Math.round(buf.sampleRate * per)), out = new Float32Array(Math.ceil(ch.length / step));
  for (let i = 0; i < out.length; i++) { let m = 0; const e = Math.min(ch.length, (i + 1) * step); for (let j = i * step; j < e; j++) { const v = Math.abs(ch[j]); if (v > m) m = v; } out[i] = m; }
  return out;
}
const heardTracks = () => {
  const solo = ST.proj.music.solo || ST.proj.singer?.solo || ST.proj.layers.some(l => l.solo) || (ST.proj.lanes || []).some(l => l.inst && l.solo);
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
const STUDIO_LEAD = 0.05;  // playback is scheduled this far ahead (takes recorded from a stop count it in their delay)
// at: an audio clock time to start at instead of now, the sounds playing until then stopping exactly there (the loop
// going round without a gap)
function studioPlay(from = ST.t, countIn = 0, at = null) {  // countIn: seconds of clicks from `from` (a count-in)
  const ctx = studioCtx(); ctx.resume();
  if (at == null) studioStopSources();
  else { (ST.oldSrcs || []).forEach(x => { try { x.src.stop(); } catch (e) { } }); ST.oldSrcs = ST.srcs || []; ST.oldSrcs.forEach(x => { try { x.src.stop(at); } catch (e) { } }); }
  const heard = heardTracks(), t0 = at ?? ctx.currentTime + STUDIO_LEAD;
  ST.srcs = [];
  if (at == null) stripsFresh();
  // the music, and the singer's own voice (taken out of the song): the song's own files, with their volume, pan and effects
  for (const [k, x] of [['music', ST.proj.music], ['singer', ST.proj.singer]]) {
    if (!x || !heard(x) || !ST.bufs[k] || from >= ST.bufs[k].duration) continue;
    const src = ctx.createBufferSource(); src.buffer = ST.bufs[k];
    const g = stripVol(ctx, k, x.vol); src.connect(g);
    trackOut(ctx, g, x, k, from, t0);
    src.start(t0 + Math.max(0, -from), Math.max(0, from)); ST.srcs.push({ src });
  }
  for (const l of ST.proj.layers) {
    if (!heard(l)) continue;
    const g = stripVol(ctx, l.lane, l.vol), src = clipPlay(ctx, l, from, t0, g); if (!src) continue;
    trackOut(ctx, g, l, l.lane, from, t0);
    ST.srcs.push({ src });
  }
  // instrument tracks: their notes on their sound, through the track's volume, line, effects and pan
  for (const ln of ST.proj.lanes || []) {
    if (!ln.inst || !laneNotes(ln).length || !heard(ln)) continue;
    const g = stripVol(ctx, ln.key, ln.vol ?? 1);
    trackOut(ctx, g, ln, ln.key, from, t0);
    instPlay(ctx, ln, g, from, t0).forEach(o => ST.srcs.push({ src: o }));
  }
  // the click: every beat from here (and the bar before, for a count-in)
  if (ST.beats && (ST.click || countIn)) {
    const until = ST.click ? ST.dur : from + (countIn || 0) - 1e-3;
    for (let i = Math.max(0, beatIndex(from - 1e-3)); i < ST.beats.length; i++) {
      const t = ST.beats[i]; if (t < from - 1e-3) continue; if (t > until) break;
      ST.srcs.push({ src: clickAt(t0 + (t - from), isDownbeat(i)) });
    }
  }
  if (at != null) { ST.next = { ctx: t0, t: from }; return; }  // the clock moves over to it when it starts (studioNow)
  ST.playing = true; ST.start = { ctx: t0, t: from }; ST.next = null;
  $('#st-pp').innerHTML = icon('pause', 26);
  studioTick();
}
// a clip's sound into `to`, with its own volume and fades, from song time `from` heard at audio time t0
function clipPlay(ctx, l, from, t0, to) {
  const b = ST.bufs[voiceOf(l)]; if (!b) return null;
  const ts = l.trim_start || 0, te = l.trim_end ?? b.duration, len = te - ts;
  const late = Math.max(0, from - l.at); if (late >= len) return null;
  const when = t0 + Math.max(0, l.at - from), v = (l.stereo ? 1 : 1.6) * Math.pow(10, (l.cgain || 0) / 20);
  const src = ctx.createBufferSource(); src.buffer = b;
  const g = ctx.createGain();
  if (!l.stereo) { g.channelCount = 1; g.channelCountMode = 'explicit'; g.channelInterpretation = 'speakers'; }
  // fades: the gain's shape over the clip, from where it starts playing
  const fi = Math.min(len, l.fade_in || 0), fo = Math.min(len, l.fade_out || 0);
  const at = x => when + Math.max(0, x - late), val = x => v * Math.min(fi > 0.01 && x < fi ? x / fi : 1, fo > 0.01 && x > len - fo ? Math.max(0, (len - x) / fo) : 1);
  g.gain.setValueAtTime(val(late), when);
  if (fi > 0.01 && late < fi) g.gain.linearRampToValueAtTime(val(fi), at(fi));
  if (fo > 0.01) { const s = Math.max(late, len - fo); g.gain.setValueAtTime(val(s), at(s)); g.gain.linearRampToValueAtTime(0, at(len)); }
  src.connect(g); g.connect(to);
  src.start(when, ts + late, len - late);
  return src;
}
// from a track's volume on: its volume line, tone, pan, echo and reverb, into its strip
function trackOut(ctx, g, x, key, from, t0) {
  const ag = autoNode(ctx, x, from, t0); g.connect(ag);
  const out = stripPan(ctx, key, x.pan), ch = toneChain(ctx, ag, x);
  ch.connect(out); out.connect(stripIn(key));
  fxTaps(ctx, ch, out, x, stripIn(key));
}
// echo (delayed copies, from the voice chain into the track's output) and reverb (the output, panned, played in its room)
function fxTaps(ctx, from, to, l, end) {
  const taps = [];
  if (l.echo > 0.01) { const d = ST.meta.bpm > 0 ? 60 / ST.meta.bpm : 0.375; taps.push([d, 0.5 * l.echo], [2 * d, 0.25 * l.echo]); }
  for (const [t, k] of taps) { const dl = ctx.createDelay(1.5); dl.delayTime.value = t; const tg = ctx.createGain(); tg.gain.value = k; from.connect(dl); dl.connect(tg); tg.connect(to); }
  const room = ROOM_GAIN[l.room] ? l.room : 'hall', ir = ST.irs?.[room];
  if (l.reverb > 0.01 && ir && ir.sampleRate === ctx.sampleRate) {
    const cv = ctx.createConvolver(); cv.normalize = false; cv.buffer = ir;
    const g = ctx.createGain(); g.gain.value = l.reverb * ROOM_WET * ROOM_GAIN[room];
    to.connect(cv); cv.connect(g); g.connect(end);
  }
}
function studioStopSources() { [...(ST.srcs || []), ...(ST.oldSrcs || [])].forEach(x => { try { x.src.stop(); } catch (e) { } }); ST.srcs = []; ST.oldSrcs = []; ST.next = null; }
