// Sound on iPhones and iPads (Safari). There a page can't set a sound's volume (it's always full), a sound only starts
// after a tap, and jumping in a second sound kept in step with the first lands late. So there:
// - the song's music (#player) goes through Web Audio, where its volume can be set (mediaVolume);
// - the singer's voice isn't a second <audio>: its file is fetched and decoded once, and played from memory by Web
//   Audio, started at the music's exact time, again after every pause, jump or change of speed (follow-sound.js).
//   At other speeds than normal it plays higher or lower (Web Audio can't keep the pitch); the music keeps its pitch.
// - the Web Audio clock is let run at the taps.
// Elsewhere it's the elements' own volume and #voice. phoneLog: notes from a phone, for the computer's log.
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const MIX = { ctx: null, gains: new Map() };
const VB = { key: null, buf: null, src: null, gain: null, at: 0, from: 0, rate: 1, vol: 1, tried: 0 };

function mixCtx() {
  if (!MIX.ctx) MIX.ctx = new AudioContext();
  return MIX.ctx;
}
function mixGain(el) {
  if (!IOS || !el) return null;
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
  if (g) g.gain.value = v; else el.volume = v;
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
    .then(buf => { if (VB.key === voice) { VB.buf = buf; phoneLog(`singer voice: ready (${buf.duration.toFixed(0)} s)`); } })
    .catch(e => phoneLog('singer voice: not loaded (' + (e.message || e.name) + ')'));
}
function voiceStop() {
  if (VB.src) { try { VB.src.stop(); } catch (e) { } VB.src.disconnect(); VB.src = null; }
}
function voiceNow() { return VB.src ? VB.from + (mixCtx().currentTime - VB.at) * VB.rate : null; }
function voiceStart(t, rate) {
  voiceStop();
  if (!VB.buf || t >= VB.buf.duration) return;
  const ctx = mixCtx();
  if (!VB.gain) { VB.gain = ctx.createGain(); VB.gain.connect(ctx.destination); }
  VB.gain.gain.value = VB.vol;
  const s = ctx.createBufferSource();
  s.buffer = VB.buf; s.playbackRate.value = rate; s.connect(VB.gain);
  s.start(0, Math.max(0, t));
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
  const v = voiceNow();
  // started again when it's off by more than 60 ms (both clocks run on their own) or the speed changed; at most every 0.8 s
  if (v == null || ((Math.abs(v - p.currentTime) > 0.06 || VB.rate !== p.playbackRate) && now - VB.tried > 800)) {
    VB.tried = now;
    voiceStart(p.currentTime, p.playbackRate);
  }
}

// notes from a phone's browser, sent to the computer's log every few seconds (support.client_log)
const PLOG = [];
function phoneLog(msg) {
  if (typeof REMOTE === 'undefined' || !REMOTE) return;
  if (PLOG.length < 50) PLOG.push(`${new Date().toISOString().slice(11, 19)} ${IOS ? 'iOS' : ''} ${msg}`);
}
setInterval(() => { if (PLOG.length && typeof api === 'function' && typeof TOKEN !== 'undefined') api('client_log', { lines: PLOG.splice(0) }).catch(() => { }); }, 5000);
