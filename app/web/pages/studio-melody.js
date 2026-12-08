// Studio: the melody (tidying it, the piano roll) and scoring a lane. Part of the window's scripts (index.html loads them in order; they share one global scope).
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
function retidy() { if (!ST.notesEdited && ST.rawNotes) { if (ST.noteTarget) ST.melodyNotes = tidyNotes(ST.rawNotes); else ST.notes = tidyNotes(ST.rawNotes); } }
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
// the notes in the piano roll changed: the melody's are saved with the song; an instrument track's with the project
function saveNotes() {
  if (ST.noteTarget) { const ln = laneObj(ST.noteTarget); if (ln) ln.notes = ST.notes; clearTimeout(notesT); notesT = setTimeout(() => { saveProject(); if (!ST.dragging) drawStudio(); }, 300); return; }
  saveMelody();
}
function saveMelody() { tuneCheck(); clearTimeout(notesT); notesT = setTimeout(async () => { try { const r = await api('notes_save', { id: ST.id, notes: melodyNotes() }); ST.notesEdited = r.edited; } catch (e) { toast(e.message, 'bad'); } }, 400); }
function bindNotes() {
  $('#st-mel-edit') && ($('#st-mel-edit').onclick = () => {  // the melody's piano roll (from a track's: straight over to the melody's)
    if (ST.noteTarget) { instEditEnd(true); ST.melEdit = true; } else ST.melEdit = !ST.melEdit;
    ST.selNotes = new Set(); ST.rollTop = null; if (ST.melEdit) midiOn(); drawStudio();
  });
  $('#st-mel-tidy') && ($('#st-mel-tidy').onclick = e => { e.stopPropagation(); tidyPop(e.currentTarget); });
  $('#st-mel-midi') && ($('#st-mel-midi').onclick = async () => {
    try {
      const r = await api('studio_midi', { id: ST.id, notes: ST.notes, bpm: ST.meta.bpm, beat0: ST.meta.beat0 || 0, meter: ST.meta.meter || '4/4' });
      toast(tr('The melody is saved as MIDI.') + (r.pad ? ' ' + tr('Bar 1 is the song\'s first downbeat; {n} bar(s) before it hold the pickup.').replace('{n}', r.pad) : ''), '', { label: tr('Show'), run: () => api('show_in_folder', { path: r.path }) });
    } catch (e) { toast(e.message, 'bad'); }
  });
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
