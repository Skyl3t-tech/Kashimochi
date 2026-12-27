// The singer's voice (#voice) and the video (#vv) kept in step with the song's sound (#player), every frame. Part of
// the window's scripts (index.html loads them in order).
// a music video found for the song runs ahead of (or behind) the song's sound: video time = song time + offset, with
// a new offset from each point where the video adds a scene or a pause (song.video_map: [[song time, offset], ...])
function videoAt(t) {
  const s = S.song?.song; if (!s?.video_map) return t;
  let map = s._vmap; if (!map) try { map = s._vmap = JSON.parse(s.video_map) || []; } catch (e) { map = s._vmap = []; }
  let off = 0; for (const [t0, o] of map) { if (t0 <= t) off = o; else break; }
  return t + off;
}
// On an Android phone a jump while playing lands late by the time the jump itself takes, under the 0.08 s allowed below:
// the guide vocal stayed that much behind the music after being turned up (V, 23 Dec). There the voice waits, paused, a
// little ahead of the music and starts when the music gets there; what's left (over 0.012 s) goes with a slightly faster
// or slower voice, as the video does.
const VOICE_CUED = /Android/.test(navigator.userAgent);
const VOICE_AHEAD = 0.4;
function voiceCue(vo, p, now) {
  if (vo.ended || p.ended || p.currentTime + VOICE_AHEAD > (vo.duration || Infinity)) return;
  vo._cue = { at: p.currentTime + VOICE_AHEAD * p.playbackRate, t: now };
  vo.pause(); vo.currentTime = vo._cue.at;
}
function voiceKeep(vo, p, now) {
  const c = vo._cue;
  if (p.paused || p.seeking) {  // (the music stopped or jumped meanwhile: start again from where it is)
    vo._cue = null; vo._on = 0;
    if (!vo.paused) vo.pause();
    if (p.paused && !p.seeking && !vo.seeking && Math.abs(vo.currentTime - p.currentTime) > 0.02 && now - (vo._seekAt || 0) > 300) {
      vo._seekAt = now; vo.currentTime = p.currentTime;
    }
    return;
  }
  const start = () => { vo._tryAt = vo._on = now; vo._cue = null; vo.play().catch(() => { }); };
  if (c) {
    const left = (c.at - p.currentTime) / p.playbackRate;
    if (left < -0.25 || now - c.t > 3000) voiceCue(vo, p, now);  // not ready in time: a new meeting point
    else if (!vo.seeking && vo.readyState >= 3 && left <= (vo._lead ?? 0.03)) start();
    return;
  }
  if (vo.seeking) return;
  const dt = vo.currentTime - p.currentTime;
  if (vo.paused) {
    if (now - (vo._tryAt || 0) < 1000) return;
    if (Math.abs(dt) <= 0.03) start(); else voiceCue(vo, p, now);
    return;
  }
  if (now - (vo._on || 0) < 250) return;  // its clock settles
  if (vo._on) { vo._lead = Math.max(0, Math.min(0.25, (vo._lead ?? 0.03) - dt / p.playbackRate)); vo._on = 0; }  // (started late: sooner next time)
  if (Math.abs(dt) > 0.15) { voiceCue(vo, p, now); return; }
  const trim = Math.abs(dt) > 0.012 || (vo._trim && Math.abs(dt) > 0.004);
  vo._trim = trim;
  const rate = p.playbackRate * (trim ? 1 - Math.max(-0.03, Math.min(0.03, dt)) : 1);
  if (Math.abs(vo.playbackRate - rate) > 0.004 || (!trim && vo.playbackRate !== rate)) vo.playbackRate = rate;
}
// On a Mac (WebKit) the picture starts up to 0.3 s ahead of the sound, and every change of a video's speed makes it stop
// for up to 0.4 s, so the small changes used elsewhere never got it in step (measured on GitHub's Macs, 27 Dec,
// build/mac_playback_test.py). There it jumps once, to a little ahead of the sound (what the jump itself takes, learned
// from the last one), and then runs on alone. A Mac too slow for that is asked less and less often.
function macPicture(vv, want, dt, now) {
  if (vv.paused || vv.seeking) return;
  if (now - (vv._tryAt || 0) < 1200) return;  // (just started: the sound's clock settles)
  const fresh = !vv._seekAt || vv._seekAt < (vv._tryAt || 0);  // no jump yet since it started
  if (!fresh && now - vv._seekAt < (vv._wait || 1000)) return;
  if (!fresh && vv._learn) {  // where the last jump landed: the next one aims better
    vv._learn = false;
    if (Math.abs(dt) < 1) vv._lead = Math.max(0, Math.min(0.6, (vv._lead ?? 0.1) - dt));
  }
  if (Math.abs(dt) <= 0.08) return;
  vv._wait = fresh ? 1000 : Math.min(20000, vv._wait * 2);
  vv._seekAt = now; vv._learn = true;
  vv.currentTime = want + (vv._lead ?? 0.1);
}
// the voice and the video keep up with the music
function followSound() {
  requestAnimationFrame(followSound);
  if (typeof S === 'undefined' || !S.boot) return;
  const p = player(), vo = voiceEl();
  const now = performance.now();
  if (VOICE_CUED && vo.getAttribute('src')) voiceKeep(vo, p, now);
  else if (vo.getAttribute('src')) {  // (never on an iPhone: there the voice is in #player's file)
    // started at most once a second (a refused start, on an iPhone before any tap, isn't asked again every frame)
    if (p.paused && !vo.paused) vo.pause();
    else if (!p.paused && vo.paused && now - (vo._tryAt || 0) > 1000) {
      vo._tryAt = now;
      vo.play().catch(() => { });
    }
    if (Math.abs(vo.playbackRate - p.playbackRate) > 0.001) vo.playbackRate = p.playbackRate;
    if (!p.seeking && !vo.seeking && Math.abs(vo.currentTime - p.currentTime) > (p.paused ? 0.02 : 0.08) && now - (vo._seekAt || 0) > 300) {
      vo._seekAt = now; vo.currentTime = p.currentTime;
    }
  }
  const vv = $('#vv');
  // (on an iPhone the video is #player itself, one file: nothing to follow)
  if (vv && vv !== p && playingPage() && S.song && !isClip(S.song) && p.dataset.song === S.song.song.id) {
    vv.muted = true;
    if (p.paused && !vv.paused) vv.pause();
    if (!p.paused && vv.paused && vv.readyState >= 2 && now - (vv._tryAt || 0) > 500) { vv._tryAt = now; vv.play().catch(() => { }); }
    const want = videoAt(p.currentTime), dt = vv.currentTime - want;
    // in step with the music: a little faster or slower (at most 5 %) for small gaps, a jump only for big ones and
    // at most every 1.5 s; each jump makes a phone decode from the last whole picture, so jumping often made it stutter
    let rate = p.playbackRate;
    if (want < 0) { if (!vv.paused) vv.pause(); if (vv.currentTime > 0.01) vv.currentTime = 0; }  // the song starts before the video
    else if (p.paused) { if (!vv.seeking && Math.abs(dt) > 0.04) vv.currentTime = want; }
    else if (ONE_SOUND) macPicture(vv, want, dt, now);
    else if (!vv.seeking && Math.abs(dt) > 1.0 && now - (vv._seekAt || 0) > 1500) {
      vv._seekAt = now; vv.currentTime = want;
    } else if (Math.abs(dt) > 0.04) rate = p.playbackRate * (1 - Math.max(-0.05, Math.min(0.05, dt * 0.5)));
    if (Math.abs(vv.playbackRate - rate) > 0.002) vv.playbackRate = rate;
  }
}
requestAnimationFrame(followSound);
