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
// the voice and the video keep up with the music
function followSound() {
  requestAnimationFrame(followSound);
  if (typeof S === 'undefined' || !S.boot) return;
  const p = player(), vo = voiceEl();
  const now = performance.now();
  S.frames = (S.frames || 0) + 1;
  if (vo.getAttribute('src')) {  // (never on an iPhone: there the voice is mixed into #player)
    // started at most once a second (a refused start, on an iPhone before any tap, isn't asked again every frame)
    if (p.paused && !vo.paused) vo.pause();
    else if (!p.paused && vo.paused && now - (vo._tryAt || 0) > 1000) {
      vo._tryAt = now;
      vo.play().catch(e => { if (!vo._told) { vo._told = true; phoneLog('singer voice refused: ' + e.name); } });
    }
    if (Math.abs(vo.playbackRate - p.playbackRate) > 0.001) vo.playbackRate = p.playbackRate;
    if (!p.seeking && !vo.seeking && Math.abs(vo.currentTime - p.currentTime) > (p.paused ? 0.02 : 0.08) && now - (vo._seekAt || 0) > 300) {
      vo._seekAt = now; vo.currentTime = p.currentTime;
    }
  }
  const vv = $('#vv');
  if (vv && playingPage() && S.song && !isClip(S.song) && p.dataset.song === S.song.song.id) {
    vv.muted = true;
    if (p.paused && !vv.paused) vv.pause();
    if (!IOS && !p.paused && vv.paused && vv.readyState >= 2 && now - (vv._tryAt || 0) > 500) { vv._tryAt = now; vv.play().catch(() => { }); }
    const want = videoAt(p.currentTime), dt = vv.currentTime - want;
    // in step with the music: a little faster or slower (at most 5 %) for small gaps, a jump only for big ones and
    // at most every 1.5 s; each jump makes a phone decode from the last whole picture, so jumping often made it stutter
    if (IOS) return iosVideo(vv, p, want, dt, now);
    let rate = p.playbackRate;
    if (want < 0) { if (!vv.paused) vv.pause(); if (vv.currentTime > 0.01) vv.currentTime = 0; }  // the song starts before the video
    else if (p.paused) { if (!vv.seeking && Math.abs(dt) > 0.04) vv.currentTime = want; }
    else if (!vv.seeking && Math.abs(dt) > 1.0 && now - (vv._seekAt || 0) > 1500) {
      vv._seekAt = now; vv.currentTime = want; S.vidJumps = (S.vidJumps || 0) + 1;
    } else if (Math.abs(dt) > 0.04) rate = p.playbackRate * (1 - Math.max(-0.05, Math.min(0.05, dt * 0.5)));
    if (Math.abs(vv.playbackRate - rate) > 0.002) vv.playbackRate = rate;
  }
}
requestAnimationFrame(followSound);
// an iPhone's video: Safari stalls the picture when its speed changes often, and each time the video starts or lands
// after a jump it stays still for a moment (0.5–1 s) while it decodes. Jumping to catch up therefore made it fall behind
// again, over and over. So: small gaps are only closed by playing the video a little faster or slower (changed at most
// once a second); a real skip (over 1.5 s) is jumped while paused, a little ahead of the music, and the video starts
// again that long before the music gets there (vv._lag, learnt from each start).
function iosVideo(vv, p, want, dt, now) {
  if (want < 0) { vv._hold = null; if (!vv.paused) vv.pause(); if (vv.currentTime > 0.01) vv.currentTime = 0; return; }
  if (vv.seeking) return;
  if (p.paused) { vv._hold = null; vv._start = null; if (!vv.paused) vv.pause(); if (Math.abs(dt) > 0.04) vv.currentTime = want; return; }
  if (vv._hold != null) {  // waiting ahead of the music
    if (want > vv._hold + 0.15) { vv._lead = Math.min(4, (vv._lead || 1) * 1.5); return iosJump(vv, want, now); }  // the music got there first
    if (want >= vv._hold - (vv._lag ?? 0.5)) { vv._hold = null; iosStart(vv, now); }
    return;
  }
  if (vv.paused) { if (now - (vv._tryAt || 0) > 500) { vv._tryAt = now; iosStart(vv, now); } return; }
  if (vv._start != null) {  // started: once it moves, how early it should have been started
    if (vv.currentTime <= vv._start.at + 0.01) return;
    if (now - vv._start.t < 3000) vv._lag = Math.max(0, Math.min(1.5, (vv._lag ?? 0.5) - dt * 0.8));
    vv._start = null;
  }
  if (Math.abs(dt) > 1.5 && now - (vv._seekAt || 0) > 2000) return iosJump(vv, want, now);
  if (now - (vv._rateAt || 0) < 1000) return;
  const step = Math.abs(dt) < 0.06 ? 0 : Math.abs(dt) < 0.25 ? 0.02 : 0.08;
  const rate = p.playbackRate * (1 - Math.sign(dt) * step);
  if (Math.abs(vv.playbackRate - rate) > 0.001) { vv._rateAt = now; vv.playbackRate = rate; }
}
function iosStart(vv, now) {
  vv._start = { at: vv.currentTime, t: now };
  vv.play().catch(e => phoneLog(`video start refused: ${e.name}`));
}
function iosJump(vv, want, now) {
  const lead = Math.max(vv._lead || 1, (vv._lag ?? 0.5) + 0.6);  // ahead by more than it takes to start
  vv.pause(); vv._start = null; vv._hold = want + lead; vv.currentTime = vv._hold; vv._seekAt = now;
  S.vidJumps = (S.vidJumps || 0) + 1;
  if ((S.vidLands = (S.vidLands || 0) + 1) <= 6) phoneLog(`video jump ${(lead * 1000).toFixed(0)} ms ahead, starting ${((vv._lag ?? 0.5) * 1000).toFixed(0)} ms early`);
  vidTrace(vv, player());
}
// the first jumps on an iPhone: every second for 8 s, what the video is doing (playing, waiting for data, how much is
// loaded ahead), into the computer's log
function vidTrace(vv, p) {
  if ((S.vidTraces = (S.vidTraces || 0) + 1) > 3) return;
  let n = 0, last = vv.currentTime;
  const iv = setInterval(() => {
    const want = videoAt(p.currentTime), b = vv.buffered;
    let ahead = 0; for (let i = 0; i < b.length; i++) if (b.start(i) <= vv.currentTime + 0.1 && b.end(i) > vv.currentTime) ahead = b.end(i) - vv.currentTime;
    phoneLog(`video +${n + 1}s: moved ${(vv.currentTime - last).toFixed(2)} s, ${(vv.currentTime - want).toFixed(2)} s off, ${vv.paused ? 'paused' : 'playing'}${vv.seeking ? ' seeking' : ''}, ready ${vv.readyState}, network ${vv.networkState}, ${ahead.toFixed(1)} s loaded ahead, speed ${vv.playbackRate.toFixed(3)}, music ${p.paused ? 'paused' : 'playing'}`);
    last = vv.currentTime;
    if (++n >= 8) clearInterval(iv);
  }, 1000);
}
// on a phone, once a minute while a video plays, into the computer's log: the page, frames drawn per second, the video's
// dropped pictures and how often it had to jump to keep up
let vidStat = { at: performance.now(), frames: 0, drop: 0, total: 0 };
setInterval(() => {
  const vv = $('#vv'), q = vv?.getVideoPlaybackQuality?.(), now = performance.now();
  const fps = ((S?.frames || 0) - vidStat.frames) / ((now - vidStat.at) / 1000);
  const drop = (q?.droppedVideoFrames || 0) - vidStat.drop, total = (q?.totalVideoFrames || 0) - vidStat.total;
  if (vv && !vv.paused && total > 0) phoneLog(`${S.page}: ${fps.toFixed(0)} fps, video dropped ${Math.max(0, drop)} of ${total} pictures, jumped ${S.vidJumps || 0} times (${vv.videoWidth}p wide)`);
  S.vidJumps = 0;
  vidStat = { at: now, frames: S?.frames || 0, drop: q?.droppedVideoFrames || 0, total: q?.totalVideoFrames || 0 };
}, 60000);
