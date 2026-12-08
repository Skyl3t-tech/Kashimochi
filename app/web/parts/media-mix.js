// Sound on iPhones and iPads (Safari): a page can't set a sound's volume there (it's always full), and a sound only
// starts after a tap on it. So there the song's music and the singer's voice go through Web Audio, where the volume
// can be set (mediaVolume), and the singer's voice, started by the page rather than by a tap, is started once
// (silently) at the first tap. Elsewhere it's the elements' own volume. phoneLog: notes for the computer's log.
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const MIX = { ctx: null, gains: new Map(), ready: new WeakSet() };

function mixGain(el) {
  if (!IOS || !el) return null;
  try {
    if (!MIX.ctx) MIX.ctx = new AudioContext();
    let g = MIX.gains.get(el);
    if (!g) {
      g = MIX.ctx.createGain();
      MIX.ctx.createMediaElementSource(el).connect(g).connect(MIX.ctx.destination);
      MIX.gains.set(el, g);
    }
    return g;
  } catch (e) { phoneLog('sound mix: ' + e.message); return null; }
}
function mediaVolume(el, v) {
  if (!el) return;
  const g = mixGain(el);
  if (g) { el._vol = v; g.gain.value = el.id === 'voice' && player()?.paused ? 0 : v; } else el.volume = v;
}
// iOS: at the first taps, the Web Audio clock is let run and the singer's voice is started once, silent, so the page
// may start it later in step with the music
function mixUnlock() {
  if (MIX.ctx && MIX.ctx.state !== 'running') MIX.ctx.resume().catch(() => { });
  const vo = $('#voice');
  if (!vo || !vo.getAttribute('src')) return;
  if (MIX.ready.has(vo)) {  // iOS stopped it anyway (a seek, a call…): a tap starts it again
    if (vo.paused) vo.play().then(() => phoneLog('singer voice: started again at a tap')).catch(() => { });
    return;
  }
  const g = mixGain(vo), keep = g ? g.gain.value : 1;
  if (g) g.gain.value = 0;
  vo.play().then(() => {
    MIX.ready.add(vo);  // it keeps playing from now on (silent while the music is paused: parts/follow-sound.js)
    if (g) g.gain.value = player()?.paused ? 0 : (vo._vol ?? keep);
    phoneLog('singer voice: ready');
  }).catch(e => { if (g) g.gain.value = keep; phoneLog('singer voice: not started (' + e.name + ')'); });
}
if (IOS) ['touchend', 'click'].forEach(t => document.addEventListener(t, mixUnlock, true));

// notes from a phone's browser, sent to the computer's log every few seconds (support.client_log)
const PLOG = [];
function phoneLog(msg) {
  if (typeof REMOTE === 'undefined' || !REMOTE) return;
  if (PLOG.length < 50) PLOG.push(`${new Date().toISOString().slice(11, 19)} ${IOS ? 'iOS' : ''} ${msg}`);
}
setInterval(() => { if (PLOG.length && typeof api === 'function' && typeof TOKEN !== 'undefined') api('client_log', { lines: PLOG.splice(0) }).catch(() => { }); }, 5000);
