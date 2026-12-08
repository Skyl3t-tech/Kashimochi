// Studio: instrument tracks, notes played on a built-in sound. Part of the window's scripts (index.html loads them in order; they share one global scope).
// An instrument track is a lane with inst = {sound, oct} and notes [[start, end, midi]] (song time, in the song's own
// key: the project's key moves them with the music). Its notes are drawn and edited in the Notes row's piano roll
// (Edit notes on the track: the roll then edits that track instead of the melody, MIDI keyboard included). The
// sounds are made by the window (Web Audio); for the exported mix each instrument track is played into a file first
// (OfflineAudioContext) and sent with the export, so it sounds the same.
const INST_SOUNDS = [['piano', 'Piano'], ['strings', 'Strings'], ['synth', 'Synth'], ['bass', 'Bass']];
const melodyNotes = () => ST.noteTarget ? ST.melodyNotes : ST.notes;  // the song's melody, even while a track's notes are edited
// The melody is an instrument track too (key 'melody', melody: true), first among the tracks, muted to begin with: its
// notes are the song's melody (saved with the song, used by tuning and scoring), not kept in the project.
const laneNotes = ln => ln.melody ? melodyNotes() : (ln.notes || []);
function ensureMelodyLane() {
  ST.proj.lanes ||= [];
  if (ST.proj.lanes.some(l => l.melody)) return;
  ST.proj.lanes.unshift({ key: 'melody', name: tr('Melody'), melody: true, inst: { sound: 'piano', oct: 0 }, color: LANE_COLORS[6],
    vol: ST.proj.melVol ?? 1, pan: 0, mute: !stPref('hearMel'), solo: false, echo: 0, reverb: 0 });
}
// one note on a sound, into dest; returns its oscillators (to stop them)
function instVoice(ctx, dest, sound, midi, t, dur, vel = 0.8) {
  const f = 440 * Math.pow(2, (midi - 69) / 12), end = t + Math.max(0.06, dur), v = 0.22 * vel;
  const env = ctx.createGain(); env.gain.value = 0; env.connect(dest);
  let into = env, rel = 0.1;
  const filt = (hz, q = 0.7) => { const b = ctx.createBiquadFilter(); b.type = 'lowpass'; b.frequency.value = hz; b.Q.value = q; b.connect(env); into = b; };
  const oscs = [];
  const osc = (type, mul, amp, det = 0) => { const o = ctx.createOscillator(); o.type = type; o.frequency.value = f * mul; o.detune.value = det; const a = ctx.createGain(); a.gain.value = amp; o.connect(a); a.connect(into); oscs.push(o); };
  const g = env.gain;
  if (sound === 'strings') {
    filt(Math.min(6000, f * 6)); rel = 0.35;
    osc('sawtooth', 1, 0.33, -7); osc('sawtooth', 1, 0.33, 7); osc('sine', 0.5, 0.15);
    g.setValueAtTime(0, t); g.linearRampToValueAtTime(v * 0.9, t + Math.min(0.25, dur * 0.5));
  } else if (sound === 'synth') {
    filt(Math.min(8000, f * 8), 3); rel = 0.12;
    osc('square', 1, 0.25); osc('sawtooth', 1, 0.3, 6);
    g.setValueAtTime(0, t); g.linearRampToValueAtTime(v, t + 0.01); g.setTargetAtTime(v * 0.7, t + 0.01, 0.15);
  } else if (sound === 'bass') {
    filt(700, 1); rel = 0.08;
    osc('sine', 1, 0.9); osc('sawtooth', 1, 0.25);
    g.setValueAtTime(0, t); g.linearRampToValueAtTime(v * 1.2, t + 0.008); g.setTargetAtTime(v * 0.7, t + 0.01, 0.2);
  } else {  // piano: bright attack that fades while held
    rel = 0.12;
    osc('triangle', 1, 1); osc('sine', 2, 0.3); osc('sine', 3, 0.1); osc('sine', 4, 0.05);
    g.setValueAtTime(0, t); g.linearRampToValueAtTime(v, t + 0.005); g.setTargetAtTime(v * 0.12, t + 0.01, 0.7);
  }
  g.cancelScheduledValues(end); g.setTargetAtTime(0, end, rel / 3);
  oscs.forEach(o => { o.start(t); o.stop(end + rel * 2); });
  return oscs;
}
const instMidi = (ln, m) => m + 12 * (ln.inst.oct || 0) + (ST.proj.key || 0);
// the track's notes from song time `from` (heard at audio time t0), into dest
function instPlay(ctx, ln, dest, from, t0) {
  const out = [];
  for (const n of laneNotes(ln)) {
    if (n[1] <= from) continue;
    const s = Math.max(n[0], from);
    out.push(...instVoice(ctx, dest, ln.inst.sound, instMidi(ln, n[2]), t0 + (s - from), n[1] - s));
  }
  return out;
}
// ---------- the track: made, drawn, its head ----------
function instNew(fromMelody) {
  snapshot();
  const ln = newLane(fromMelody ? tr('Melody') : tr('Instrument'));
  ln.inst = { sound: 'piano', oct: 0 }; ln.notes = fromMelody ? melodyNotes().map(n => n.slice(0, 3)) : [];
  drawStudio(); saveProject();
  if (!fromMelody) instEdit(ln.key);
}
function instLaneHtml(ln, W) {  // its notes fitted to the track's height (the melody's: with your voice over them once a track is scored)
  const empty = ln.melody ? (ST.song.song.kara ? tr('Working out the melody…') : tr('The melody shows once the song has a karaoke version.'))
    : tr('No notes yet: the piano button lets you draw them, or play them on a MIDI keyboard.');
  return notesSvg(W, false, laneNotes(ln), laneH(ln.key), !!ln.melody, empty);
}
function instHead(ln) {  // in the head's first row: its notes menu, and edit its notes
  return `<button class="st-btn" data-inotes title="${tr('Notes: tidy, from the singer, save as MIDI…')}">${icon('sparkle', 13)}</button><button class="st-btn ${ST.noteTarget === ln.key ? 'on' : ''}" data-iedit title="${tr('Edit this track\'s notes in the piano roll (a MIDI keyboard adds notes too)')}">${icon('piano', 13)}</button>`;
}
function instKnobs(ln) {  // in its second row: the sound and octave
  return `<select class="st-inst-sel" data-isound title="${tr('Sound')}">${INST_SOUNDS.map(([k, n]) => `<option value="${k}" ${ln.inst.sound === k ? 'selected' : ''}>${tr(n)}</option>`).join('')}</select>
    <select class="st-inst-sel" data-ioct title="${tr('Octave')}">${[-2, -1, 0, 1, 2].map(o => `<option value="${o}" ${(ln.inst.oct || 0) === o ? 'selected' : ''}>${o > 0 ? '+' + o : o} ${tr('oct.')}</option>`).join('')}</select>`;
}
function instBind() {
  $$('#st-heads .st-head[data-lane]').forEach(h => {
    const ln = laneObj(h.dataset.lane); if (!ln?.inst) return;
    const s = $('[data-isound]', h), o = $('[data-ioct]', h), e = $('[data-iedit]', h);
    if (s) s.onchange = () => { snapshot(); ln.inst = { ...ln.inst, sound: s.value }; studioRefresh(); if (!ST.playing) instVoice(studioCtx(), masterIn(), s.value, instMidi(ln, 60), studioCtx().currentTime + 0.02, 0.5); };
    if (o) o.onchange = () => { snapshot(); ln.inst = { ...ln.inst, oct: +o.value }; studioRefresh(); };
    if (e) e.onclick = () => instEdit(ln.key);
    const nb = $('[data-inotes]', h); if (nb) nb.onclick = ev => notesMenu(ev.currentTarget, ln);
  });
}
// the piano roll on a track's notes (again: back to the melody)
function notesMenu(anchor, ln) {
  const items = [{ icon: 'sparkle', label: tr('Tidy…'), run: () => tidyPop(anchor, ln) }];
  if (ln.melody) {
    items.push({ icon: 'sync', label: tr('Detect the melody again from the singer\'s voice'), run: melRedetect });
    if (ST.notesEdited) items.push({ icon: 'undo', label: tr('Go back to the detected melody'), run: melReset });
  } else {
    items.push({ icon: 'copy', label: tr('Use the melody\'s notes'), run: () => { snapshot(); ln.notes = melodyNotes().map(n => n.slice(0, 3)); if (ST.noteTarget === ln.key) ST.notes = ln.notes; saveProject(); drawStudio(); studioRefresh(); } });
    if (ln.notes?.length) items.push({ icon: 'close', label: tr('Clear the notes'), run: () => { snapshot(); ln.notes = []; if (ST.noteTarget === ln.key) ST.notes = ln.notes; saveProject(); drawStudio(); studioRefresh(); } });
  }
  items.push({ icon: 'download', label: tr('Save as a MIDI file'), run: () => notesMidi(ln) });
  menu(anchor, items);
}
function instEdit(key) {
  if (key === 'melody') {  // the melody's notes are the piano roll's own
    if (rollOpen('melody')) ST.melEdit = false;
    else { if (ST.noteTarget) instEditEnd(true); ST.melEdit = true; ST.selNotes = new Set(); ST.rollTop = null; midiOn(); }
    return drawStudio();
  }
  if (ST.noteTarget === key) return instEditEnd();
  if (ST.noteTarget) instEditEnd(true);
  else if (ST.melEdit) ST.melEdit = false;  // the melody's roll closes
  const ln = laneObj(key); if (!ln) return;
  ST.melodyNotes = ST.notes; ST.noteTarget = key; ST.notes = ln.notes ||= [];
  ST.melEdit = true; ST.selNotes = new Set(); ST.rollTop = null; midiOn();
  drawStudio();
}
function instEditEnd(quiet) {
  if (!ST.noteTarget) return;
  const ln = laneObj(ST.noteTarget); if (ln) ln.notes = ST.notes;
  ST.notes = ST.melodyNotes || []; ST.noteTarget = null; ST.melodyNotes = null;
  ST.melEdit = false; ST.selNotes = new Set();
  saveProject();
  if (!quiet) drawStudio();
}
// ---------- for the export: each heard instrument track played into a WAV, sent along ----------
async function instRenders(heard) {
  const out = {}, sr = 44100, len = Math.ceil((ST.dur + 3) * sr);
  for (const ln of ST.proj.lanes || []) {
    if (!ln.inst || !laneNotes(ln).length || !heard(ln)) continue;
    const octx = new OfflineAudioContext(2, len, sr);
    instPlay(octx, ln, octx.destination, 0, 0);
    const buf = await octx.startRendering();
    out[ln.key] = await upload(new File([wavOf(buf)], `${ln.key}.wav`, { type: 'audio/wav' }));
  }
  return out;
}
function wavOf(buf) {
  const ch = buf.numberOfChannels, n = buf.length, data = new DataView(new ArrayBuffer(44 + n * ch * 2));
  const str = (o, s) => [...s].forEach((c, i) => data.setUint8(o + i, c.charCodeAt(0)));
  str(0, 'RIFF'); data.setUint32(4, 36 + n * ch * 2, true); str(8, 'WAVEfmt '); data.setUint32(16, 16, true); data.setUint16(20, 1, true);
  data.setUint16(22, ch, true); data.setUint32(24, buf.sampleRate, true); data.setUint32(28, buf.sampleRate * ch * 2, true); data.setUint16(32, ch * 2, true);
  data.setUint16(34, 16, true); str(36, 'data'); data.setUint32(40, n * ch * 2, true);
  const cs = [...Array(ch)].map((_, c) => buf.getChannelData(c));
  for (let i = 0, o = 44; i < n; i++) for (let c = 0; c < ch; c++, o += 2) data.setInt16(o, Math.max(-1, Math.min(1, cs[c][i])) * 32767, true);
  return data.buffer;
}
