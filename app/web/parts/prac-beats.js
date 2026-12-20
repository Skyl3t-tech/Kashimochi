// Practice on the song's beats (V, 19 Dec): parts that start and end on a bar line, one bar of metronome clicks
// between passes of a loop, and a metronome that clicks along while practising (the first beat of a bar louder).
// The beats come from the song itself (song_beats: Beat This!, its model downloaded the first time), else from the
// tempo found when the song was analysed. Part of the window's scripts (index.html loads them in order; they share
// one global scope).
const PB = { cache: {}, ctx: null, next: 0, lastT: -1, timer: null };

// {beats, downbeats, bpm} for the song shown, asked once per song (callers at the same time share the one ask); null
// when they can't be found. A failure isn't kept, so the next try asks again; PB.err holds its reason.
function pracBeats() {
  const id = S.song?.song?.id; if (!id) return Promise.resolve(null);
  if (PB.cache[id]) return Promise.resolve(PB.cache[id]);
  if (PB.asks?.[id]) return PB.asks[id];
  const song = S.song.song;
  const ask = (async () => {
    let b = null; PB.err = '';
    try { b = await api('song_beats', { id }); } catch (e) { b = null; PB.err = e?.message || ''; }
    if (!b || !(b.beats || []).length) {  // the tempo found at analysis: a steady grid, 4 beats a bar
      const bpm = +song.bpm || 0;
      if (bpm > 0) {
        const step = 60 / bpm, end = song.duration || player().duration || 300, beats = [];
        for (let t = +song.beat0 || 0; t < end; t += step) beats.push(t);
        b = { beats, downbeats: beats.filter((_, i) => i % 4 === 0), bpm };
      } else b = null;
    }
    if (b) PB.cache[id] = b;
    delete PB.asks[id];
    return b;
  })();
  (PB.asks ||= {})[id] = ask;
  return ask;
}
const pbKnown = () => PB.cache[S.song?.song?.id] || null;
// the beat length and beats per bar around a time (from the beats themselves, so tempo changes count)
function pbBar(t) {
  const b = pbKnown(); if (!b) return null;
  const f = b.beats.findIndex(x => x >= t), i = Math.max(1, f < 0 ? b.beats.length - 1 : f);  // (after the last beat: the last bars)
  const near = b.beats.slice(Math.max(0, i - 4), i + 4), gaps = near.slice(1).map((x, k) => x - near[k]).sort((x, y) => x - y);
  const beat = gaps.length ? gaps[gaps.length >> 1] : 60 / (b.bpm || 120);
  const d = b.downbeats || [], j = d.findIndex(x => x > t);
  const bar = j > 0 ? d[j] - d[j - 1] : beat * 4;
  return { beat, n: Math.max(2, Math.min(7, Math.round(bar / beat))) };
}
// a part moved onto bar lines: it starts on the bar line at or just before its first line, ends on the next one
function pbSnap(part) {
  const d = pbKnown()?.downbeats || [];
  if (d.length < 2) return part;
  const from = [...d].reverse().find(x => x <= part.from + 0.15) ?? part.from;
  const to = d.find(x => x >= part.to - 0.15) ?? part.to;
  return to - from > 0.5 && part.from - from < 8 ? { ...part, from, to } : part;
}
function pbCtx() {
  if (!PB.ctx || PB.ctx.state === 'closed') PB.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
  if (PB.ctx.state === 'suspended') PB.ctx.resume().catch(() => { });
  return PB.ctx;
}
function pbClick(at, accent) {
  const c = pbCtx(), o = c.createOscillator(), g = c.createGain();
  o.frequency.value = accent ? 1600 : 1050;
  g.gain.setValueAtTime(0.0001, at); g.gain.exponentialRampToValueAtTime(accent ? 0.5 : 0.3, at + 0.002); g.gain.exponentialRampToValueAtTime(0.0001, at + 0.05);
  o.connect(g).connect(c.destination); o.start(at); o.stop(at + 0.06);
}
// one bar of clicks, then the part again from its start, on the beat
function pracGap(p, startAt) {
  const pr = S.prac, sync = S.song.song.sync || 0, rate = p.playbackRate || 1;
  const bar = pbBar(pr.from) || { beat: 0.5, n: 4 }, beat = bar.beat / rate;
  p.pause(); p.currentTime = Math.max(0, startAt + sync); pr.seekAt = p.currentTime; pr.gap = true;
  const c = pbCtx(), t0 = c.currentTime + 0.08;
  for (let k = 0; k < bar.n; k++) pbClick(t0 + k * beat, k === 0);
  clearTimeout(PB.timer);
  // play/pause pressed during the count-in (the player shows paused, so the press plays): that press means pause,
  // and the count-in is dropped (review, 20 Dec)
  const pressed = () => { if (S.prac === pr && pr.on && pr.gap) { pr.gap = false; clearTimeout(PB.timer); p.pause(); } };
  p.addEventListener('play', pressed, { once: true });
  PB.timer = setTimeout(() => {
    p.removeEventListener('play', pressed);
    if (S.prac !== pr || !pr.gap) return;
    pr.gap = false; p.play().catch(() => { });
  }, (0.08 + bar.n * beat) * 1000 - 30);  // (play() takes a moment to start)
}
// the metronome while practising: clicks scheduled a little ahead from the player's clock
function pbTick() {
  const p = player(), pr = S.prac;
  if (!pr?.on || !S.boot.settings.prac_click || p.paused || pr.gap) { PB.lastT = -1; return; }
  const b = pbKnown(); if (!b) return;
  const rate = p.playbackRate || 1, t = p.currentTime - (S.song.song.sync || 0), ahead = 0.15 * rate;
  if (PB.lastT < 0 || t < PB.lastT - 0.05 || t > PB.lastT + 1) PB.next = b.beats.findIndex(x => x >= t - 0.01);  // started or jumped
  PB.lastT = t;
  if (PB.next < 0) return;
  const c = pbCtx(), down = b.downSet ||= new Set((b.downbeats || []).map(x => x.toFixed(2)));  // (made once per song)
  while (PB.next < b.beats.length && b.beats[PB.next] < t + ahead) {
    const x = b.beats[PB.next++];
    if (x >= t - 0.01) pbClick(c.currentTime + (x - t) / rate, down.has(x.toFixed(2)));
  }
}
setInterval(pbTick, 40);
