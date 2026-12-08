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
    if (!p.paused && vv.paused && vv.readyState >= 2 && now - (vv._tryAt || 0) > 500) { vv._tryAt = now; vv.play().catch(() => { }); }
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
// an iPhone's video: Safari stalls the picture when its speed changes often, and lands a jump late (it decodes from the
// last whole picture while the music goes on). So the speed changes at most once a second, in two small steps, and a
// jump aims ahead by the time the last one took (vv._lead, learnt from each landing).
function iosVideo(vv, p, want, dt, now) {
  if (want < 0) { if (!vv.paused) vv.pause(); if (vv.currentTime > 0.01) vv.currentTime = 0; return; }
  if (vv.seeking) return;
  if (vv._jump && !vv._landed) {  // just landed: how far behind the music it is, for the next jump
    vv._landed = true;
    const late = want - vv.currentTime;
    vv._lead = Math.max(0, Math.min(3, (vv._lead ?? 0.4) + late * 0.8));
    if ((S.vidLands = (S.vidLands || 0) + 1) <= 5) phoneLog(`video jump landed ${(late * 1000).toFixed(0)} ms behind, aiming ${(vv._lead * 1000).toFixed(0)} ms ahead next`);
  }
  if (p.paused) { if (Math.abs(dt) > 0.04) { vv._jump = false; vv.currentTime = want; } return; }
  if (Math.abs(dt) > 0.6 && now - (vv._seekAt || 0) > 2000) {
    vv._seekAt = now; vv._jump = true; vv._landed = false; vv.currentTime = want + (vv._lead ?? 0.4);
    S.vidJumps = (S.vidJumps || 0) + 1; return;
  }
  if (now - (vv._rateAt || 0) < 1000) return;
  const step = Math.abs(dt) < 0.06 ? 0 : Math.abs(dt) < 0.25 ? 0.02 : 0.05;
  const rate = p.playbackRate * (1 - Math.sign(dt) * step);
  if (Math.abs(vv.playbackRate - rate) > 0.001) { vv._rateAt = now; vv.playbackRate = rate; }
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
