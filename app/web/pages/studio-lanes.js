// Studio: the preview, lanes, drawing the timeline. Part of the window's scripts (index.html loads them in order; they share one global scope).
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
// full screen: the app's window fills the screen (the window engine ignores a page's own full-screen request);
// leaving the Studio leaves it too
function studioFull(on = !ST.full) {
  ST.full = on;
  api('window_fullscreen', { on }).catch(() => { });
  const b = $('#st-fs'); if (b) { b.innerHTML = icon(on ? 'shrink' : 'expand', 20); b.title = on ? tr('Leave full screen (F or Esc)') : tr('Full screen (F)'); }
}
window.addEventListener('lyricards:page', () => { if (S.page !== 'studio') { if (ST.full) studioFull(false); document.body.classList.remove('studio-full'); $('#st-pv')?.remove(); if (ST.playing) studioPause(); } });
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
  if (ST.loop?.on && (!ST.rec || ST.rec.loop) && t >= ST.loop.b && ST.start.t < ST.loop.b) {  // the loop: back to its start
    const lead = loopLead();
    studioPlay(ST.loop.a - lead, ST.loop.a - lead < 0 || (ST.rec && ST.countin) ? lead : 0);  // the run-up: the bars before the loop, with clicks when counting in (or before the song)
    if (ST.rec?.loop) { ST.rec.loop.passes.push(ST.start.ctx + (ST.loop.a - ST.start.t)); recPassNote(); }  // loop recording: another time round
    return;
  }
  if (ST.rec?.stopAt != null && t >= ST.rec.stopAt) studioRecStop();
  if (ST.rec?.startAt != null && !ST.rec.started && t >= ST.rec.startAt) ST.rec.begin();
  ST.t = Math.max(0, t); drawHead(); followHead(); drawMeter();
  if (ST.playing) requestAnimationFrame(studioTick);
}
// changing a volume, pan, mute, solo or effect while playing: heard at once (by playing again from here)
function studioRefresh() { saveProject(); if (ST.playing && !ST.rec) studioPlay(studioNow()); }
let projT;
function saveProject() { clearTimeout(projT); projT = setTimeout(() => api('studio_save', { id: ST.id, project: ST.proj }).catch(() => { }), 500); tuneCheck(); }

// ---------- lanes: the clips of one lane share its name and mixer ----------
// The project's lanes (tracks) in order: {key, name, color, vol, pan, mute, solo, echo, reverb}; a lane can be empty.
// The clips (layers) carry their lane's settings too: the exported mix reads them there.
const LANE_COLORS = ['#e4587a', '#f08c3a', '#d6a700', '#4cae5b', '#22a6a0', '#3d8bdb', '#8a63d2', '#c95bb5'];
const LANE_KEYS = ['name', 'color', 'vol', 'pan', 'mute', 'solo', 'echo', 'reverb', 'auto', ...TONE_KEYS];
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
  const open = ln && rollOpen(ln.key), rk = open ? 'roll' : 'lane:' + (ln ? ln.key : isSinger ? 'singer' : 'music');
  return `<div class="st-head ${ln && ST.arm === ln.key ? 'armed' : ''} ${open ? 'roll' : ''}" data-i="${i}" ${ln ? `data-lane="${esc(ln.key)}"` : ''} ${isSinger ? 'data-singer' : ''} data-row="${esc(rk)}" style="height:${open ? hRow('roll') : laneH(rk.slice(5))}px;${color ? `--c:${color}` : ''}">
    <div class="row" style="gap:5px">${color ? `<button class="st-color" data-col title="${tr('Colour')}"></button>` : ''}${ln ? `<input class="st-name" value="${esc(name)}" spellcheck="false">` : `<b class="st-fixed">${esc(name)}</b>`}
      <span class="spacer"></span>
      ${fixed && !isSinger ? '' : `<button class="st-btn fx ${fxOn(x) ? 'on' : ''}" data-fx title="${tr('Effects: tone, evening out, echo and reverb')}">FX</button>`}
      <button class="st-btn auto ${ST.autoOn?.has(autoKeyOf(x)) ? 'on' : ''} ${x.auto?.length ? 'has' : ''}" data-autob title="${tr('Volume line: draw how loud this track is over time')}">${icon('chart', 13)}</button>
      <button class="st-btn ${x.mute ? 'on' : ''}" data-m title="Mute">M</button><button class="st-btn solo ${x.solo ? 'on' : ''}" data-s title="Solo">S</button>
      ${ln?.lane.inst ? instHead(ln.lane) + `<button class="icon-btn" data-more title="${tr('More')}" style="width:24px;height:24px">${icon('more', 15)}</button>` : ''}${ln && !ln.lane.inst ? `<button class="st-btn arm ${ST.arm === ln.key ? 'on' : ''}" data-arm title="${tr('Record into this track')}">●</button><button class="st-btn score ${ST.sel === ln.key ? 'on' : ''}" data-sc title="${tr('Score this layer: your voice over the melody')}">${sc != null && sc !== false ? sc + '%' : '♪'}</button>${compsOf(ln.key).length ? `<button class="st-btn ${ST.compOpen?.has(ln.key) ? 'on' : ''}" data-takes title="${tr('Takes: pick the best parts of each time round')}">≡</button>` : ''}<button class="icon-btn" data-more title="${tr('More')}" style="width:24px;height:24px">${icon('more', 15)}</button>` : ''}</div>
    <div class="row st-knobs">${ln?.lane.inst ? instKnobs(ln.lane) : ''}<span class="faint">${icon('speaker', 13)}</span><input type="range" data-v min="0" max="150" step="5" value="${Math.round(x.vol * 100)}">
      ${fixed && !isSinger ? '' : `<span class="faint" title="Left / right">L</span><input type="range" data-p min="-100" max="100" step="10" value="${Math.round((x.pan || 0) * 100)}" class="pan"><span class="faint">R</span>`}</div>
    ${open ? rollTools() + keysHtml() : ''}
    <i class="st-rs" data-rs="${esc(rk)}" title="${tr('Drag to resize; double-click for the usual size')}"></i>
  </div>`;
}
// the piano roll: every key of a piano (A0 to C8), in a box of its own height that scrolls up and down; the keys'
// height (hRow('row')) is zoomed with − and + in the head. It opens in the track being edited: the melody's row, or
// an instrument track (ST.noteTarget); one at a time.
const KEY_LO = 21, KEY_HI = 108;
const keyH = () => hRow('row');
const rollOpen = key => !!ST.melEdit && (key === 'melody' ? !ST.noteTarget : ST.noteTarget === key);
const rollFullH = () => (KEY_HI - KEY_LO + 1) * keyH() + 8;
function keysHtml() {
  let keys = '';
  for (let m = KEY_HI; m >= KEY_LO; m--) keys += `<div class="pk ${isBlack(m) ? 'b' : 'w'}" data-k="${m}" style="height:${keyH()}px">${m % 12 === 0 ? noteName(m) : ''}</div>`;
  return `<div class="st-piano-wrap"><div class="st-piano">${keys}</div></div>`;
}
const rollTools = () => `<div class="row st-mel-tools"><button class="st-tog small ${ST.midiRec ? 'rec' : ''}" id="st-midi-rec" title="${tr('Play notes on a MIDI keyboard while the song plays: they are added here')}">${icon('record', 14)} ${tr('MIDI notes')}</button>
  <button class="st-tog small" data-kz="-1" title="${tr('Smaller keys')}">−</button><button class="st-tog small" data-kz="1" title="${tr('Bigger keys')}">+</button>
  <span class="faint" id="st-midi-name" style="font-size:11px">${esc(ST.midiName || '')}</span></div>`;
const rollHtml = W => `<div class="st-roll"><div class="st-noteslane edit" style="height:${rollFullH()}px">${notesSvg(W, true)}</div></div>`;
function rollBind() {
  const r = $('#st-canvas .st-roll'), keys = $('#st-heads .st-piano-wrap'); if (!r) return;
  const kh = keyH();
  if (ST.rollTop == null) {  // first opened: the middle of its notes in the middle (or middle C)
    const ms = ST.notes.map(n => n[2]).sort((a, b) => a - b), mid = ms.length ? ms[ms.length >> 1] : 60;
    ST.rollTop = 4 + (KEY_HI - mid) * kh - r.clientHeight / 2;
  }
  r.scrollTop = ST.rollTop; if (keys) keys.scrollTop = r.scrollTop;
  r.onscroll = () => { ST.rollTop = r.scrollTop; if (keys) keys.scrollTop = r.scrollTop; };
  if (keys) keys.onwheel = e => { e.preventDefault(); if (e.ctrlKey || e.metaKey) { rollZoomY(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientY); drawStudio(); } else r.scrollTop += e.deltaY; };
  $$('#st-heads [data-kz]').forEach(b => b.onclick = () => {
    const mid = (r.scrollTop + r.clientHeight / 2 - 4) / kh;
    ST.hs.row = Math.max(6, Math.min(32, kh + 2 * +b.dataset.kz)); stPref('heights', ST.hs);
    ST.rollTop = mid * ST.hs.row + 4 - r.clientHeight / 2; drawStudio();
  });
}
// the keys bigger or smaller (Ctrl+wheel over the roll), the note under the pointer staying under it; drawn by the caller
function rollZoomY(f, clientY) {
  const r = $('#st-canvas .st-roll'); if (!r) return;
  const kh = keyH(), nk = Math.max(6, Math.min(32, Math.round(kh * f) === kh ? kh + Math.sign(f - 1) : Math.round(kh * f)));
  const py = clientY - r.getBoundingClientRect().top, at = (r.scrollTop + py - 4) / kh;
  ST.hs.row = nk; stPref('heights', ST.hs);
  ST.rollTop = at * nk + 4 - py;
}
function melRange(edit = ST.melEdit, ns = ST.notes) {
  if (edit) return { lo: KEY_LO, hi: KEY_HI };
  const ms = ns.map(x => x[2]);
  const lo = ms.length ? Math.max(24, Math.min(...ms) - 3) : 55, hi = ms.length ? Math.min(108, Math.max(...ms) + 3) : 79;
  return { lo, hi: Math.max(hi, lo + 12) };
}
const noteH = () => rollOpen('melody') ? hRow('roll') : hRow('note');
function notesHead() {  // the melody's track: its tools, and the piano keys when its roll is open
  const sc = ST.sel != null ? ST.scores[ST.sel] : null, H = noteH(), open = rollOpen('melody');
  const info = sc != null ? `<div class="st-score"><b>${sc}%</b> ${tr('of the notes hit')}</div><div class="faint" style="font-size:11px">${esc(laneOf(ST.sel)[0]?.name || '')}</div>`
    : `<div class="faint" style="font-size:11px">${open ? tr('Drag across the roll to pick notes (Shift adds). Drag picked notes to move or re-pitch them all, a right edge to lengthen them all; double-click adds one. Delete, arrows, Ctrl+A, Ctrl+D (copy).') : tr('The melody to sing. Score a layer to see your voice over it.')}</div>`;
  const tools = `<div class="row st-mel-tools">
      <button class="st-tog small ${open ? 'on' : ''}" id="st-mel-edit" title="${tr('Fix the melody: a piano roll, with a MIDI keyboard if one is plugged in')}">${icon('piano', 15)} ${tr('Edit')}</button>
      <button class="st-tog small" id="st-mel-tidy" title="${tr('Tidy the melody: on the grid, a note per syllable, in the key')}">${icon('sparkle', 14)} ${tr('Tidy')}</button>
      <button class="st-tog small ${ST.hearMel ? 'on' : ''}" id="st-mel-hear" title="${tr('Hear the melody on a piano while it plays')}">${icon('speaker', 14)} ${tr('Hear')}</button>
      ${ST.noteTarget ? '' : `<button class="st-tog small" id="st-mel-redo" title="${tr('Detect the melody again from the singer\'s voice')}">${icon('sync', 14)}</button>`}
      <button class="st-tog small" id="st-mel-midi" title="${tr('Save the melody as a MIDI file, for another music app')}">${icon('download', 14)}</button>
      ${ST.notesEdited && !ST.noteTarget ? `<button class="st-tog small" id="st-mel-reset" title="${tr('Go back to the melody worked out from the singer')}">${icon('undo', 14)}</button>` : ''}</div>
    ${open ? rollTools() : ''}`;
  const rk = open ? 'roll' : 'note';
  return `<div class="st-lyr-h st-notes-h ${open ? 'roll' : ''}" data-row="${rk}" style="height:${H}px"><i class="st-rs" data-rs="${rk}" title="${tr('Drag to resize; double-click for the usual size')}"></i><div style="flex:1;min-width:0"><b class="st-mel-name">${tr('Melody')}</b>${tools}<div style="margin-top:6px">${info}</div></div>${open ? keysHtml() : ''}</div>`;
}
function drawStudio() {
  if (!$('#st-canvas')) return;
  const W = Math.ceil(ST.dur * ST.pps) + 200, lines = ST.song.lines.filter(l => l.start != null);
  const LN = lanes();
  const rs = k => `<i class="st-rs" data-rs="${k}" title="${tr('Drag to resize; double-click for the usual size')}"></i>`;
  $('#st-heads').innerHTML = `<div class="st-ruler-h"></div><div class="st-lyr-h faint" data-row="sec" style="height:${hRow('sec')}px">${tr('Sections')}${rs('sec')}</div>
    <div class="st-lyr-h faint" data-row="lyr" style="height:${hRow('lyr')}px">${tr('Lyrics')}${rs('lyr')}</div>
    <div class="st-lyr-h faint" data-row="word" style="height:${hRow('word')}px">${tr('Words')}${rs('word')}</div>`
    + trackHead(ST.proj.music, -1) + (ST.d.singer_url ? trackHead(ST.proj.singer, -2) : '') + notesHead() + LN.map(ln => trackHead(ln.lane, ln.clips[0] ?? -3, ln) + compHeads(ln.key)).join('');
  $('#st-canvas').style.width = W + 'px';
  $('#st-canvas').innerHTML = `<div class="st-ruler" id="st-ruler">${rulerHtml()}${loopBandHtml()}</div>
    ${gridHtml(W)}
    <div class="st-secs" data-row="sec" style="height:${hRow('sec')}px">${ST.meta.sections.map((x, i) => `<div class="st-sec" data-i="${i}" style="left:${x.t * ST.pps}px">${esc(x.name)}</div>`).join('')}${ST.meta.outro != null ? `<div class="st-sec outro" style="left:${ST.meta.outro * ST.pps}px">${tr('Outro')}</div>` : ''}${ST.meta.tempos.map((x, i) => `<div class="st-tempo" data-i="${i}" style="left:${x.t * ST.pps}px" title="${tr('Tempo change')}">♩ ${Math.round(x.bpm * 10) / 10}</div>`).join('')}</div>
    <div class="st-lyr" data-row="lyr" style="height:${hRow('lyr')}px">${lines.map(l => `<div class="st-line" data-idx="${l.idx}" style="left:${l.start * ST.pps}px;width:${Math.max(8, (l.end - l.start) * ST.pps)}px" title="${esc(l.text)}"><span lang="${ST.song.song.lang}">${esc(l.text)}</span><i class="edge l"></i><i class="edge r"></i></div>`).join('')}</div>
    <div class="st-words" data-row="word" style="height:${hRow('word')}px">${wordsHtml(lines)}</div>
    <div class="st-lane" data-row="lane:music" style="height:${laneH('music')}px"><div class="st-clip music" style="left:0;width:${ST.dur * ST.pps}px"><canvas data-k="music"></canvas></div>${autoSvg(ST.proj.music, 'music', W)}</div>
    ${ST.d.singer_url ? `<div class="st-lane" data-row="lane:singer" style="height:${laneH('singer')}px"><div class="st-clip music singer ${ST.proj.singer.mute ? 'muted' : ''}" style="left:0;width:${(ST.bufs.singer?.duration || ST.dur) * ST.pps}px"><canvas data-k="singer"></canvas></div>${autoSvg(ST.proj.singer, 'singer', W)}</div>` : ''}
    ${rollOpen('melody') ? `<div class="st-melrow st-rollrow" data-row="roll" style="height:${noteH()}px">${rollHtml(W)}</div>`
      : `<div class="st-noteslane st-melrow" data-row="note" style="height:${noteH()}px">${notesSvg(W, false, melodyNotes())}</div>`}
    ${LN.map(ln => `<div class="st-lane ${ST.arm === ln.key ? 'armed' : ''}" data-lane="${esc(ln.key)}" data-row="${rollOpen(ln.key) ? 'roll' : 'lane:' + esc(ln.key)}" style="height:${laneH(ln.key)}px;--c:${ln.lane.color}">${ln.lane.inst ? (rollOpen(ln.key) ? rollHtml(W) : instLaneHtml(ln.lane, W)) : ln.clips.length ? '' : `<span class="st-empty-lane faint">${ST.arm === ln.key ? tr('Recording goes here: press R') : tr('Empty track: record into it (●) or import a file (⋯)')}</span>`}${ln.clips.map(i => {
      const l = ST.proj.layers[i], b = ST.bufs[l.voice], full = b ? b.duration : 0, te = l.trim_end ?? full, len = Math.max(0.2, te - (l.trim_start || 0));
      return `<div class="st-clip ${l.mute ? 'muted' : ''} ${ST.selClip === i ? 'sel' : ''}" data-i="${i}" style="left:${l.at * ST.pps}px;width:${len * ST.pps}px;--c:${l.color || 'var(--accent)'}">
        <span class="st-cname">${esc(l.name)}${l.group ? ` · ${tr('Take')} ${(l.pass ?? 0) + 1}` : ''}${l.tune ? ` <span class="st-ctune" title="${tr('Tuned')}">♪ ${Math.round(l.tune.amt * 100)}%</span>` : ''}</span><canvas data-k="${esc(l.voice)}" data-i="${i}"></canvas><i class="edge l"></i><i class="edge r"></i>
        <i class="fh in" title="${tr('Fade in')}" style="left:${Math.min(len, l.fade_in || 0) * ST.pps}px"></i><i class="fh out" title="${tr('Fade out')}" style="right:${Math.min(len, l.fade_out || 0) * ST.pps}px"></i></div>`;
    }).join('')}${autoSvg(ln.lane, ln.key, W)}</div>${compRows(ln.key)}`).join('')}
    <div class="st-head-line" id="st-head"></div>`;
  $$('#st-canvas .st-lane canvas').forEach(drawWave);
  bindStudio();
  compBind();
  autoBind();
  instBind();
  rollBind();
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
// the notes: edit = the open piano roll (every key, rows to drop notes on), else the melody's row (its notes fitted
// to the row's height, and your voice over them once a layer is scored)
function notesSvg(W, edit = false, n = ST.notes) {
  if (!n.length && !edit) return `<div class="faint st-empty-lane">${ST.song.song.kara ? tr('Working out the melody…') : tr('The melody shows once the song has a karaoke version.')}</div>`;
  const { lo, hi } = melRange(edit, n), H = hRow('note') - 8;
  let y, rh, out = '';
  if (edit) {
    y = m => 4 + (hi - m) * hRow('row') + hRow('row') / 2; rh = hRow('row') - 2;
    for (let m = hi; m >= lo; m--) if (isBlack(m) || m % 12 === 0) out += `<rect class="${isBlack(m) ? 'row-b' : 'row-c'}" x="0" y="${4 + (hi - m) * hRow('row')}" width="${W}" height="${hRow('row')}"/>`;
  } else {
    y = m => 4 + (hi - m) / (hi - lo) * H; rh = Math.max(3, H / (hi - lo) * 0.8);
  }
  out += n.map((x, i) => `<rect class="nt ${ST.selNotes?.has(x) ? 'sel' : ''}" data-n="${i}" x="${(x[0] * ST.pps).toFixed(1)}" y="${(y(x[2]) - rh / 2).toFixed(1)}" width="${Math.max(3, (x[1] - x[0]) * ST.pps).toFixed(1)}" height="${rh.toFixed(1)}" rx="${Math.min(4, rh / 2).toFixed(1)}"><title>${noteName(x[2])}</title></rect>`).join('');
  if (ST.selPitch && !edit) {  // your voice, moved to the octave of the melody where it is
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
  return `<svg width="${W}" height="${edit ? rollFullH() : hRow('note')}" class="st-notes">${out}</svg>`;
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
  const cg = l ? Math.pow(10, (l.cgain || 0) / 20) : 1;  // the clip's own volume
  const sig = [w, h, ts, ST.pps, l?.fade_in, l?.fade_out, dpr, cg].join('|');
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
      const y = Math.max(1, Math.min(h, Math.sqrt(m * cg) * h * 0.95 * f));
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
function drawMelody() {  // the notes changed: the open roll (or the melody's row) drawn again, staying where it was scrolled
  const svg = $('#st-canvas .st-noteslane svg.st-notes'), W = Math.ceil(ST.dur * ST.pps) + 200;
  if (svg && ST.melEdit) { svg.outerHTML = notesSvg(W, true); bindNotes(); return; }
  drawStudio();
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
    hd.ondblclick = e => { e.stopPropagation(); delete ST.hs[k]; stPref('heights', ST.hs); drawStudio(); };
    hd.onpointerdown = e => {
      e.preventDefault(); e.stopPropagation();
      const row = hd.parentElement, y0 = e.clientY, h0 = row.offsetHeight;
      hd.setPointerCapture(e.pointerId);
      const set = ev => {
        const h = Math.max(isLane ? 36 : k === 'roll' ? 100 : k === 'note' ? 60 : 22, Math.min(k === 'roll' ? 900 : 600, h0 + ev.clientY - y0));
        ST.hs[k] = Math.round(h);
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
    if ($('[data-fx]', h)) $('[data-fx]', h).onclick = e => fxPop(e.currentTarget, x, set);
  });
  // the ruler and the lyrics: jump there
  const seekAt = e => { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); };
  $('#st-ruler').onclick = e => { if (!ST.loopDrag) seekAt(e); ST.loopDrag = false; };
  bindLoopDrag();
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
    { icon: 'speaker', label: tr('Clip volume…'), run: () => clipGainPop(i, e) },
    { icon: 'sparkle', label: tr('Even the clip\'s level (peak at −3 dB)'), run: () => clipNormalize(i) },
    ...(l.stereo ? [] : [{ icon: 'music', label: l.tune ? tr('Tuning: {x}').replace('{x}', Math.round(l.tune.amt * 100) + '%') + '…' : tr('Tune the pitch…'), run: () => tunePop(i, e) }]),
    { icon: 'copy', label: tr('Copy (Ctrl+C)'), run: () => clipCopy(i) },
    { icon: 'loop', label: tr('Loop over this clip'), run: () => { const b = ST.bufs[l.voice]; setLoop(l.at, l.at + (l.trim_end ?? b.duration) - (l.trim_start || 0)); } },
    { icon: 'sliders', label: tr('Effects…'), run: () => fxPop($(`#st-heads .st-head[data-lane="${CSS.escape(l.lane)}"] [data-fx]`), laneObj(l.lane), v => setLane(l.lane, v)) },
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
