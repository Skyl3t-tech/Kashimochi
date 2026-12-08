// Sound on iPhones and iPads (Safari). There a page can't set a sound's volume (it's always full), a sound only starts
// after a tap, and jumping in a second sound kept in step with the first lands late. So there:
// - the song's music (#player) stays a plain <audio> (put through Web Audio, an iPhone played it unevenly and slowed
//   down): its volume is the phone's, the Music slider doesn't change it there;
// - the singer's voice isn't a second <audio>: its file is fetched and decoded once, and played from memory by Web
//   Audio, started at the music's exact time, again after every pause, jump or change of speed (follow-sound.js).
//   At other speeds than normal it plays higher or lower (Web Audio can't keep the pitch); the music keeps its pitch.
// - the Web Audio clock is let run at the taps.
// Elsewhere it's the elements' own volume and #voice. phoneLog: notes from a phone, for the computer's log.
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const MIX = { ctx: null, gains: new Map() };
const VB = { key: null, buf: null, src: null, gain: null, at: 0, from: 0, rate: 1, vol: 1, tried: 0, pad: 0, said: 0 };

function mixCtx() {
  if (!MIX.ctx) MIX.ctx = new AudioContext();
  return MIX.ctx;
}
function mixGain(el) {
  if (!IOS || !el || el.id === 'player') return null;  // the music stays out of Web Audio (see above)
  try {
    let g = MIX.gains.get(el);
    if (!g) {
      const ctx = mixCtx();
      g = ctx.createGain();
      ctx.createMediaElementSource(el).connect(g).connect(ctx.destination);
      MIX.gains.set(el, g);
    }
    return g;
  } catch (e) { phoneLog('sound mix: ' + e.message); return null; }
}
function mediaVolume(el, v) {
  if (!el) return;
  if (IOS && el.id === 'voice') { VB.vol = v; if (VB.gain) VB.gain.gain.value = v; return; }
  const g = mixGain(el);
  if (g) g.gain.value = v; else el.volume = v;  // (ignored by iPhones)
}
function mixUnlock() { if (MIX.ctx && MIX.ctx.state !== 'running') MIX.ctx.resume().catch(() => { }); }
if (IOS) ['touchend', 'click'].forEach(t => document.addEventListener(t, mixUnlock, true));

// the singer's voice: #voice's source, or on iOS the decoded sound in memory
function voiceSource(vo, voice) {
  vo.dataset.src = voice;
  if (!IOS) { vo.src = media(voice); return; }
  voiceStop();
  VB.key = voice; VB.buf = null;
  fetch(media(voice)).then(r => r.ok ? r.arrayBuffer() : Promise.reject(new Error('HTTP ' + r.status)))
    .then(ab => mixCtx().decodeAudioData(ab))
    .then(buf => {
      if (VB.key !== voice) return;
      VB.buf = buf;
      // decoded this way, the file keeps the silence its encoder puts at the start (the <audio> leaves it out): the
      // voice is started that much further in. Measured against the music's length (made from the same song).
      const d = player()?.duration, pad = d ? buf.duration - d : 0;
      VB.pad = pad > 0.005 && pad < 0.25 ? pad : 0;
      phoneLog(`singer voice: ready (${buf.duration.toFixed(2)} s, music ${d ? d.toFixed(2) : '?'} s, skip ${(VB.pad * 1000).toFixed(0)} ms; ${buf.sampleRate} Hz, clock ${mixCtx().sampleRate} Hz)`);
    })
    .catch(e => phoneLog('singer voice: not loaded (' + (e.message || e.name) + ')'));
}
function voiceStop() {
  if (VB.src) { try { VB.src.stop(); } catch (e) { } VB.src.disconnect(); VB.src = null; }
}
function voiceNow() { return VB.src ? VB.from + (mixCtx().currentTime - VB.at) * VB.rate : null; }  // in song time
function voiceStart(t, rate) {
  voiceStop();
  if (!VB.buf || t >= VB.buf.duration) return;
  const ctx = mixCtx();
  if (!VB.gain) { VB.gain = ctx.createGain(); VB.gain.connect(ctx.destination); }
  VB.gain.gain.value = VB.vol;
  const s = ctx.createBufferSource();
  s.buffer = VB.buf; s.playbackRate.value = rate; s.connect(VB.gain);
  s.start(0, Math.max(0, t + VB.pad));
  VB.src = s; VB.at = ctx.currentTime; VB.from = t; VB.rate = rate;
}
// every frame (follow-sound.js): the voice from memory at the music's time, or silent
function voiceFollow(p, now) {
  if (!VB.buf) return;
  if (p.paused || p.seeking || p.readyState < 3 || MIX.ctx?.state !== 'running') {
    if (VB.src) voiceStop();
    if (!p.paused && MIX.ctx && MIX.ctx.state !== 'running' && now - VB.tried > 3000) { VB.tried = now; phoneLog('sound clock: ' + MIX.ctx.state); MIX.ctx.resume().catch(() => { }); }
    return;
  }
  const v = voiceNow(), dt = v == null ? 0 : v - p.currentTime;
  // started again after a jump, a change of speed, or a gap over 120 ms (at most every 0.8 s); smaller gaps (the two
  // clocks drift apart slowly) are closed by playing it up to 0.4 % faster or slower, which can't be heard
  if (v == null || Math.abs(p.playbackRate - VB.base) > 1e-6 || (Math.abs(dt) > 0.12 && now - VB.tried > 800)) {
    VB.tried = now; VB.base = p.playbackRate;
    voiceStart(p.currentTime, p.playbackRate);
    return;
  }
  const r = VB.base * (1 - Math.max(-0.004, Math.min(0.004, dt * 0.05)));
  if (Math.abs(r - VB.rate) > 1e-5) {  // the time it's at is kept: from now on it advances at the new rate
    VB.from = voiceNow(); VB.at = mixCtx().currentTime; VB.rate = r; VB.src.playbackRate.value = r;
  }
  if (now - VB.said > 10000) { VB.said = now; phoneLog(`voice ${(dt * 1000).toFixed(0)} ms off, rate ${VB.rate.toFixed(4)}, output delay ${(((MIX.ctx.baseLatency || 0) + (MIX.ctx.outputLatency || 0)) * 1000).toFixed(0)} ms`); }
}

// notes from a phone's browser, sent to the computer's log every few seconds (support.client_log)
const PLOG = [];
function phoneLog(msg) {
  if (typeof REMOTE === 'undefined' || !REMOTE) return;
  if (PLOG.length < 50) PLOG.push(`${new Date().toISOString().slice(11, 19)} ${IOS ? 'iOS' : ''} ${msg}`);
}
setInterval(() => { if (PLOG.length && typeof api === 'function' && typeof TOKEN !== 'undefined') api('client_log', { lines: PLOG.splice(0) }).catch(() => { }); }, 5000);
