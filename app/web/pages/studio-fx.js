// Studio: a track's effects. Part of the window's scripts (index.html loads them in order; they share one global scope).
// Each track (and the singer) has a voice chain, heard in the window (Web Audio) and made the same way in the exported
// mix (features/studio/fx.py, studio_tone): a low cut (rumble and breath pops away), three tone bands (warmth, body,
// air), "Even out" (a compressor: quiet and loud parts closer together) — then echo and reverb.
const TONE_KEYS = ['lowcut', 'low', 'mid', 'high', 'comp'];
const TONE_BANDS = [['low', 'Warmth', 200], ['mid', 'Body', 1000], ['high', 'Air', 6000]];  // [key, name, Hz]
const TONE_PRESETS = [
  ['Natural', { lowcut: false, low: 0, mid: 0, high: 0, comp: 0 }],
  ['Clear voice', { lowcut: true, low: -1, mid: 1, high: 3, comp: 0.35 }],
  ['Warm', { lowcut: true, low: 3, mid: 0, high: -1, comp: 0.3 }],
  ['Bright', { lowcut: true, low: -2, mid: 1, high: 5, comp: 0.3 }],
  ['Radio', { lowcut: true, low: -6, mid: 5, high: 2, comp: 0.7 }],
];
const fxOn = x => x.echo > 0.01 || x.reverb > 0.01 || x.lowcut || TONE_BANDS.some(([k]) => Math.abs(x[k] || 0) > 0.05) || (x.comp || 0) > 0.01;
// the compressor's settings for an "Even out" amount (0-1): the same numbers as the exported mix
function compOf(a) {
  const threshold = -10 - 24 * a, ratio = 1.5 + 4.5 * a;
  return { threshold, ratio, makeup: -threshold * (1 - 1 / ratio) * 0.5 };  // dB; makeup brings the level back up
}
// the chain from `input`; returns its last node (pan and the echo/reverb taps go after it)
function toneChain(ctx, input, x) {
  let node = input;
  const add = n => { node.connect(n); node = n; };
  if (x.lowcut) { const f = ctx.createBiquadFilter(); f.type = 'highpass'; f.frequency.value = 90; f.Q.value = 0.707; add(f); }
  const types = { low: 'lowshelf', mid: 'peaking', high: 'highshelf' };
  for (const [k, , hz] of TONE_BANDS) {
    const g = x[k] || 0; if (Math.abs(g) < 0.05) continue;
    const f = ctx.createBiquadFilter(); f.type = types[k]; f.frequency.value = hz; f.gain.value = g; if (k === 'mid') f.Q.value = 0.9; add(f);
  }
  const a = x.comp || 0;
  if (a > 0.01) {
    const c = compOf(a), cp = ctx.createDynamicsCompressor();
    cp.threshold.value = c.threshold; cp.ratio.value = c.ratio; cp.knee.value = 6; cp.attack.value = 0.005; cp.release.value = 0.15;
    add(cp);
    const mk = ctx.createGain(); mk.gain.value = Math.pow(10, c.makeup / 20); add(mk);
  }
  return node;
}
// the FX popup of a track (x: the track's settings; set(v): changes them on the track and its clips)
function fxPop(anchor, x, set) {
  $$('.vlook-pop').forEach(p => p.remove());
  if (!anchor || !x) return;
  const pct = v => Math.round((v || 0) * 100), db = v => (v > 0 ? '+' : '') + (Math.round((v || 0) * 2) / 2) + ' dB';
  const pop = document.createElement('div'); pop.className = 'vlook-pop st-fx-pop';
  const draw = () => {
    pop.innerHTML = `<div class="t">${tr('Sound')}</div>
      <div class="seg long st-fx-presets" id="fx-pre">${TONE_PRESETS.map(([n, v]) => `<button class="${TONE_KEYS.every(k => (+(x[k] || 0)) === (+v[k] || 0)) ? 'on' : ''}" data-pre="${esc(n)}">${tr(n)}</button>`).join('')}</div>
      <label class="st-fx-row"><input type="checkbox" id="fx-lc" ${x.lowcut ? 'checked' : ''}><span>${tr('Low cut')}<span class="faint st-fx-sub">${tr('Rumble and breath pops away')}</span></span></label>
      ${TONE_BANDS.map(([k, n, hz]) => `<div class="t">${tr(n)} <span class="faint">${hz >= 1000 ? hz / 1000 + ' kHz' : hz + ' Hz'}</span> <span class="mono faint" data-lab="${k}">${db(x[k])}</span></div>
        <input type="range" data-band="${k}" min="-12" max="12" step="0.5" value="${x[k] || 0}">`).join('')}
      <div class="t">${tr('Even out')} <span class="mono faint" data-lab="comp">${pct(x.comp)}%</span></div><input type="range" data-pc="comp" min="0" max="100" step="5" value="${pct(x.comp)}">
      <div class="faint" style="margin:2px 0 10px">${tr('Quiet and loud parts closer together, so the voice sits steadily over the music')}</div>
      <div class="t">${tr('Echo')} <span class="mono faint" data-lab="echo">${pct(x.echo)}%</span></div><input type="range" data-pc="echo" min="0" max="100" step="5" value="${pct(x.echo)}">
      <div class="faint" style="margin:2px 0 10px">${tr('Two repeats, a beat apart')}</div>
      <div class="t">${tr('Reverb')} <span class="mono faint" data-lab="reverb">${pct(x.reverb)}%</span></div><input type="range" data-pc="reverb" min="0" max="100" step="5" value="${pct(x.reverb)}">
      <div class="seg long st-fx-presets" id="fx-room" style="margin-top:6px">${ROOMS.map(([k, n]) => `<button class="${(x.room || 'hall') === k ? 'on' : ''}" data-room="${k}">${tr(n)}</button>`).join('')}</div>
      <div class="faint" style="margin-top:2px">${tr('The room the voice is in: a small room, a concert hall, or a bright plate. The exported mix has the same effects.')}</div>`;
    $$('input[type=range]', pop).forEach(fillRange);
    bind();
  };
  let snapped = false;
  const snap = () => { if (!snapped) { snapshot(); snapped = true; } };
  const changed = v => { snap(); set(v); saveProject(); };
  const done = () => { studioRefresh(); $$(`#st-heads [data-fx]`).forEach(b => { const h = b.closest('.st-head'); const k = h?.dataset.lane, t = k ? laneObj(k) : h?.hasAttribute('data-singer') ? ST.proj.singer : ST.proj.music; if (t) b.classList.toggle('on', fxOn(t)); }); mixDraw(); };
  const bind = () => {
    $$('[data-pre]', pop).forEach(b => b.onclick = () => { const v = TONE_PRESETS.find(([n]) => n === b.dataset.pre)[1]; changed({ ...v }); draw(); done(); });
    $('#fx-lc', pop).onchange = e => { changed({ lowcut: e.target.checked }); draw(); done(); };
    $$('[data-room]', pop).forEach(b => b.onclick = () => { changed({ room: b.dataset.room }); draw(); done(); });
    $$('[data-band]', pop).forEach(r => {
      r.oninput = () => { const k = r.dataset.band; changed({ [k]: +r.value }); fillRange(r); $(`[data-lab="${k}"]`, pop).textContent = db(+r.value); };
      r.onchange = () => { draw(); done(); };
    });
    $$('[data-pc]', pop).forEach(r => {
      r.oninput = () => { const k = r.dataset.pc; changed({ [k]: +r.value / 100 }); fillRange(r); $(`[data-lab="${k}"]`, pop).textContent = r.value + '%'; };
      r.onchange = () => { draw(); done(); };
    });
  };
  draw();
  document.body.appendChild(pop);
  const r = anchor.getBoundingClientRect();
  Object.assign(pop.style, { position: 'fixed', left: Math.min(innerWidth - 320, r.left) + 'px', top: (r.bottom + 6) + 'px', bottom: 'auto', transform: 'none', width: '300px', zIndex: 60 });
  fitPop(pop);
  pop.onclick = e => e.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}

// Export the mix: the format, the loudness, and the whole mix or each track as its own file (choices kept in the project)
function exportSheet(id) {
  const ex = ST.proj.master.export ||= { fmt: 'm4a', loud: '', stems: false };
  const seg = (k, opts) => `<div class="seg" data-k="${k}">${opts.map(([v, l]) => `<button data-v="${v}" class="${String(ex[k]) === String(v) ? 'on' : ''}">${tr(l)}</button>`).join('')}</div>`;
  const sh = sheet(`<h2>${tr('Export the mix')}</h2>
    <div class="stack" style="margin-top:14px">
      <div class="field"><label>${tr('What')}</label>${seg('stems', [[false, 'The mix'], [true, 'Each track as its own file']])}
        <div class="faint" style="font-size:13px;margin-top:4px">${tr('Each track: one file per track, all the same length and starting together, to carry on in another music app.')}</div></div>
      <div class="field"><label>${tr('Format')}</label>${seg('fmt', [['m4a', 'M4A (small)'], ['mp3', 'MP3'], ['wav', 'WAV (lossless)']])}</div>
      <div class="field" id="ex-loud"><label>${tr('Loudness')}</label>${seg('loud', [['', 'As mixed'], ['stream', 'Streaming level'], ['loud', 'Louder']])}
        <div class="faint" style="font-size:13px;margin-top:4px">${tr('Streaming level is how loud music services play songs (-14 LUFS); the whole mix is measured and set to it, its peaks kept safe.')}</div></div>
    </div>
    <div class="actions"><span class="faint" id="ex-note" style="margin-right:auto;align-self:center"></span><button class="btn" data-close>${tr('Cancel')}</button><button class="tu-progress" id="ex-go" type="button" data-tu="progress" data-busy="${tr('Exporting')}" data-done="${tr('Saved')}" data-failed="${tr('Try again')}">${icon('download', 18)} ${tr('Export')}</button></div>`);
  const loudShown = () => { $('#ex-loud', sh.el).hidden = !!ex.stems; };
  $$('.seg', sh.el).forEach(g => $$('button', g).forEach(b => b.onclick = () => {
    const k = g.dataset.k; ex[k] = k === 'stems' ? b.dataset.v === 'true' : b.dataset.v;
    $$('button', g).forEach(x => x.classList.toggle('on', x === b)); loudShown(); saveProject();
  }));
  loudShown();
  $('#ex-go', sh.el).onclick = async () => {
    const b = TobiUI.progress($('#ex-go', sh.el)), note = $('#ex-note', sh.el);
    b.start(); note.innerHTML = busy(ex.stems ? 'Making the tracks…' : 'Making the mix…');
    try {
      const renders = await instRenders(heardTracks());  // instrument tracks, played into files first
      const r = await api('studio_export', { id, project: { ...ST.proj, bpm: ST.meta.bpm, renders }, fmt: ex.fmt, loudness: ex.stems ? '' : ex.loud, stems: !!ex.stems });
      b.done({ keep: true }); note.textContent = ''; setTimeout(sh.close, 1100);
      savedFile(ex.stems ? tr('{n} tracks saved.').replace('{n}', r.stems) : tr('The mix is saved.'), r.path);
    } catch (e) { toast(e.message, 'bad'); note.textContent = ''; b.fail(); }
  };
}

// ---------- a clip's own volume, copy and paste ----------
// cgain: the clip's volume in dB, on top of its track's (the waveform shows it; the exported mix has it too)
function clipGainPop(i, e) {
  $$('.vlook-pop').forEach(p => p.remove());
  const l = ST.proj.layers[i]; if (!l) return;
  const pop = document.createElement('div'); pop.className = 'vlook-pop st-fx-pop';
  const lab = v => (v > 0 ? '+' : '') + v + ' dB';
  pop.innerHTML = `<div class="t">${tr('Clip volume')} <span class="mono faint" id="cg-v">${lab(l.cgain || 0)}</span></div>
    <input type="range" id="cg" min="-24" max="12" step="0.5" value="${l.cgain || 0}">
    <div class="faint" style="margin-top:2px">${tr('Only this clip, on top of its track\'s volume')}</div>`;
  document.body.appendChild(pop);
  Object.assign(pop.style, { position: 'fixed', left: Math.min(innerWidth - 280, e.clientX) + 'px', top: (e.clientY + 8) + 'px', bottom: 'auto', transform: 'none', width: '260px', zIndex: 60 });
  fitPop(pop);
  const r = $('#cg', pop); fillRange(r);
  let snapped = false;
  r.oninput = () => { if (!snapped) { snapshot(); snapped = true; } l.cgain = +r.value; fillRange(r); $('#cg-v', pop).textContent = lab(l.cgain); refreshWaves(); saveProject(); };
  r.onchange = () => { drawStudio(); studioRefresh(); };
  pop.onclick = ev => ev.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(ev) { if (!pop.contains(ev.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
// the clip's loudest moment brought to -3 dB (its trimmed part only)
function clipNormalize(i) {
  const l = ST.proj.layers[i], b = ST.bufs[l?.voice]; if (!b) return;
  const a = Math.floor((l.trim_start || 0) * b.sampleRate), z = Math.min(b.length, Math.floor((l.trim_end ?? b.duration) * b.sampleRate));
  let pk = 0;
  for (let c = 0; c < b.numberOfChannels; c++) { const d = b.getChannelData(c); for (let j = a; j < z; j++) { const v = Math.abs(d[j]); if (v > pk) pk = v; } }
  if (pk < 1e-4) return toast(tr('This clip is silent.'));
  const gain = l.stereo ? 1 : 1.6, want = 20 * Math.log10(0.708 / (pk * gain * (l.vol || 1)));  // -3 dB after the track's volume
  snapshot(); l.cgain = Math.max(-24, Math.min(12, Math.round(want * 2) / 2));
  drawStudio(); studioRefresh();
  toast(tr('Clip volume: {v} dB').replace('{v}', (l.cgain > 0 ? '+' : '') + l.cgain));
}
function clipCopy(i, quiet) {
  const l = ST.proj.layers[i]; if (!l) return;
  ST.clipboard = JSON.parse(JSON.stringify(l));
  if (!quiet) toast(tr('Clip copied. Ctrl+V puts it at the playhead.'));
}
// pastes at the playhead, on the armed track or the clip's own (after: right after that clip instead)
function clipPaste(after) {
  const c = ST.clipboard; if (!c) return;
  const b = ST.bufs[c.voice], len = (c.trim_end ?? b?.duration ?? 0) - (c.trim_start || 0);
  const lane = (ST.arm && laneObj(ST.arm)) || laneObj(c.lane) || ST.proj.lanes[0];
  if (!lane) return;
  snapshot();
  const l = { ...JSON.parse(JSON.stringify(c)), at: after ? after.at + len : Math.max(0, ST.t), lane: lane.key };
  for (const k of LANE_KEYS) l[k] = lane[k];
  ST.proj.layers.push(l);
  ST.selClip = ST.proj.layers.length - 1;
  drawStudio(); studioRefresh();
}

// ---------- the loop: a part played again and again (ST.loop {a, b, on}, kept in the project) ----------
function loopBandHtml() {
  const lp = ST.loop = ST.loop || ST.proj.loop || null;
  return lp && lp.b > lp.a ? `<i class="st-loopband ${lp.on ? 'on' : ''}" style="left:${lp.a * ST.pps}px;width:${(lp.b - lp.a) * ST.pps}px" title="${tr('The loop: L turns it on or off')}"><b class="lh l" data-e="a" title="${tr('Drag to change where the loop starts')}"></b><b class="lh r" data-e="b" title="${tr('Drag to change where the loop ends')}"></b></i>` : '';
}
function setLoop(a, b, on = true) {
  if (!(b - a > 0.2)) return;
  ST.loop = ST.proj.loop = { a: Math.max(0, a), b: Math.min(ST.dur, b), on };
  drawStudio(); saveProject();
  $('#st-loop')?.classList.toggle('on', on);
  if (on && ST.playing && !ST.rec && (studioNow() < ST.loop.a || studioNow() > ST.loop.b)) studioPlay(ST.loop.a);
}
function loopToggle() {
  if (!ST.loop || !(ST.loop.b > ST.loop.a)) {  // no loop yet: the current section, or 4 bars from here
    const i = (ST.meta.sections || []).map((s, k) => s.t <= ST.t ? k : -1).filter(k => k >= 0).pop();
    if (i != null) return setLoop(ST.meta.sections[i].t, sectionEnd(i));
    const bar = ST.meta.bpm > 0 ? 60 / ST.meta.bpm * (meter().bpb || 4) : 2;
    return setLoop(snap(ST.t, 1), snap(ST.t, 1) + 4 * bar);
  }
  setLoop(ST.loop.a, ST.loop.b, !ST.loop.on);
}
// a run-up before each time round: the bars before the loop's start are played first (ST.proj.loopLead bars,
// 1 by default; 0 = straight back to the start), so there's time to breathe and come in
const loopLeadBars = () => ST.proj.loopLead ?? 1;
function loopLead() {
  const n = loopLeadBars(); if (!n || !ST.loop) return 0;
  const b = beatLen(Math.max(0, ST.loop.a - 0.01)) || beatLen(ST.loop.a);
  return n * (b ? b * (meter().bpb || 4) : 2);
}
function loopMenu(e) {
  e.preventDefault();
  const n = loopLeadBars(), item = (k, label) => ({ icon: n === k ? 'check' : null, label, run: () => { ST.proj.loopLead = k; saveProject(); } });
  menu({ x: e.clientX, y: e.clientY }, [item(0, tr('Straight back to the start')), item(1, tr('One bar before, each time round')), item(2, tr('Two bars before, each time round')), item(4, tr('Four bars before, each time round'))]);
}
// Shift-drag on the ruler: a new loop
function bindLoopDrag() {
  const r = $('#st-ruler'); if (!r) return;
  r.onpointerdown = e => {
    if (!e.shiftKey) return;
    e.preventDefault();
    const box = $('#st-canvas').getBoundingClientRect(), t0 = snap((e.clientX - box.left) / ST.pps, 1);
    const mv = ev => { ST.loopDrag = true; const t1 = snap((ev.clientX - box.left) / ST.pps, 1); const band = $('.st-loopband') || r.appendChild(Object.assign(document.createElement('i'), { className: 'st-loopband on' })); Object.assign(band.style, { left: Math.min(t0, t1) * ST.pps + 'px', width: Math.abs(t1 - t0) * ST.pps + 'px' }); };
    const up = ev => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); const t1 = snap((ev.clientX - box.left) / ST.pps, 1); if (ST.loopDrag) setLoop(Math.min(t0, t1), Math.max(t0, t1)); };
    addEventListener('pointermove', mv); addEventListener('pointerup', up);
  };
  // its edges: drag to make the loop shorter or longer (on the grid; Alt for free)
  $$('.st-loopband .lh', r).forEach(h => h.onpointerdown = e => {
    if (ST.rec || e.button !== 0) return;
    e.preventDefault(); e.stopPropagation();
    const box = $('#st-canvas').getBoundingClientRect(), band = h.parentElement, edge = h.dataset.e, lp = { ...ST.loop };
    const at = ev => { const t = snap((ev.clientX - box.left) / ST.pps, 1, ev.altKey); return edge === 'a' ? Math.max(0, Math.min(t, lp.b - 0.25)) : Math.min(ST.dur, Math.max(t, lp.a + 0.25)); };
    let moved = false;
    const mv = ev => { moved = true; lp[edge] = at(ev); Object.assign(band.style, { left: lp.a * ST.pps + 'px', width: (lp.b - lp.a) * ST.pps + 'px' }); };
    const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); ST.loopDrag = true; setTimeout(() => { ST.loopDrag = false; }, 60); if (moved) setLoop(lp.a, lp.b, ST.loop.on); };
    addEventListener('pointermove', mv); addEventListener('pointerup', up);
  });
}

// ---------- tuning a clip: its pitch pulled towards the melody (made by the app: core/tune.py) ----------
// l.tune = {amt, speed (0-1), file (the tuned copy of the take), basis (what it was tuned for)}. The tuned copy is
// played (and exported) only while the clip still sits where it was tuned, against the same melody and key; moving
// it, changing the melody or the key makes a new one a moment later (the take is heard as sung meanwhile).
const TUNE_PRESETS = [['Gentle', 0.5, 0.15], ['Natural', 0.8, 0.35], ['Tight', 1, 0.7], ['Robot', 1, 1]];
function tuneScale() { const s = scaleOf(ST.meta.key); return s ? s.map(p => (p + (ST.proj.key || 0) + 120) % 12) : null; }
function tuneNotes(l) {
  const off = l.at - (l.trim_start || 0), end = off + (ST.d.takes.find(t => t.name === l.take)?.duration || 1e6);  // as the app picks them
  return melodyNotes().filter(n => n[1] > off - 1 && n[0] < end + 1).map(n => n.slice(0, 3));
}
const tuneBasis = l => JSON.stringify([+(l.at - (l.trim_start || 0)).toFixed(2), ST.proj.key || 0, tuneScale(), l.tune.amt, l.tune.speed, tuneNotes(l)]);
const voiceOf = l => l.tune?.file && ST.bufs[l.tune.file] && l.tune.basis === tuneBasis(l) ? l.tune.file : l.voice;
async function retune(l) {
  const r = await api('studio_tune', { id: ST.id, take: l.take, offset: l.at - (l.trim_start || 0), notes: tuneNotes(l), key: ST.proj.key || 0,
    scale: tuneScale(), amount: l.tune.amt, speed: l.tune.speed });
  if (!ST.bufs[r.file]) ST.bufs[r.file] = await decode(`/media/takes/${r.file}`);
  return r.file;
}
let tuneT = null, tuneBusy = false;
function tuneCheck(now) {
  clearTimeout(tuneT);
  tuneT = setTimeout(async () => {
    if (tuneBusy) return tuneCheck();
    tuneBusy = true;
    try {
      for (const l of ST.proj?.layers || []) {
        if (!l.tune) continue;
        const b = tuneBasis(l); if (l.tune.basis === b && ST.bufs[l.tune.file]) continue;
        try {
          const f = await retune(l);
          if (l.tune && tuneBasis(l) === b) { l.tune = { ...l.tune, file: f, basis: b }; saveProject(); if (ST.playing) studioRefresh(); }
        } catch (e) { console.log('tune', e); }
      }
    } finally { tuneBusy = false; $$('.st-tune-st').forEach(x => x.textContent = ''); }
  }, now ? 0 : 900);
}
function tunePop(i, e) {
  $$('.vlook-pop').forEach(p => p.remove());
  const l = ST.proj.layers[i]; if (!l) return;
  const pop = document.createElement('div'); pop.className = 'vlook-pop st-fx-pop';
  const cur = () => l.tune || { amt: 0, speed: 0.35 };
  const draw = () => {
    const t = cur();
    pop.innerHTML = `<div class="t">${tr('Tune the pitch')}</div>
      <div class="faint" style="margin:2px 0 8px">${tr('Each sung note is pulled towards the melody (where there is none, towards the nearest note of the song\'s key). Only the pitch moves: the voice stays yours.')}</div>
      <div class="seg long st-fx-presets" id="fx-tune">${TUNE_PRESETS.map(([n, a, s]) => `<button class="${l.tune && t.amt === a && t.speed === s ? 'on' : ''}" data-pre="${n}">${tr(n)}</button>`).join('')}<button class="${l.tune ? '' : 'on'}" data-off>${tr('Off')}</button></div>
      <div class="t">${tr('Strength')} <span class="mono faint" id="tn-av">${Math.round(t.amt * 100)}%</span></div><input type="range" id="tn-a" min="0" max="100" step="5" value="${Math.round(t.amt * 100)}">
      <div class="t">${tr('Speed')} <span class="mono faint" id="tn-sv">${Math.round(t.speed * 100)}%</span></div><input type="range" id="tn-s" min="0" max="100" step="5" value="${Math.round(t.speed * 100)}">
      <div class="faint" style="margin-top:2px">${tr('Slow keeps your slides and vibrato; fast puts every moment right on the note (100 % sounds robotic).')}</div>
      <div class="faint st-tune-st" style="margin-top:8px;min-height:1.3em"></div>`;
    $$('input[type=range]', pop).forEach(fillRange);
    bind();
  };
  const apply = async (amt, speed) => {
    snapshot();
    l.tune = amt > 0 ? { amt, speed } : null; if (!l.tune) delete l.tune;
    draw(); drawStudio(); saveProject();
    if (!l.tune) { if (ST.playing) studioRefresh(); return; }
    const st = $('.st-tune-st', pop); if (st) st.innerHTML = busy('Tuning');
    tuneCheck(true);
  };
  const bind = () => {
    $$('[data-pre]', pop).forEach(b => b.onclick = () => { const p = TUNE_PRESETS.find(([n]) => n === b.dataset.pre); apply(p[1], p[2]); });
    $('[data-off]', pop).onclick = () => apply(0, 0);
    const a = $('#tn-a', pop), s = $('#tn-s', pop);
    a.oninput = () => { fillRange(a); $('#tn-av', pop).textContent = a.value + '%'; };
    s.oninput = () => { fillRange(s); $('#tn-sv', pop).textContent = s.value + '%'; };
    a.onchange = s.onchange = () => apply(+a.value / 100, +s.value / 100);
  };
  draw();
  document.body.appendChild(pop);
  Object.assign(pop.style, { position: 'fixed', left: Math.min(innerWidth - 300, e.clientX) + 'px', top: (e.clientY + 8) + 'px', bottom: 'auto', transform: 'none', width: '280px', zIndex: 60 });
  fitPop(pop);
  pop.onclick = ev => ev.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(ev) { if (!pop.contains(ev.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
