// iPhones and iPads (Safari) play one file well, not two kept in step: a second sound or a muted video beside the
// music started late, jumped late and stalled. So an iPhone plays a song as one file with everything in it: on a page
// showing the song's video, the page's video plays it with its sound (iosAdopt), so the picture and the sound are one
// file Safari keeps together itself. The computer makes those files (features/karaoke
// _ios_video): the video with the song (Study), or with the karaoke music, the singer's voice on or off (Karaoke has
// two modes on an iPhone: guide vocal on, guide vocal off). Without a video: the music, or the music with the voice.
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const iosGuideOn = d => d.karaoke_view && +(S.guideOverride ?? S.boot.settings.guide_vocal ?? 0) > 0;
// the song's video is on the page (Sing, or Study with the Video or Karaoke view)
const iosWithVideo = d => !!d.video && !isClip(d) && (S.page === 'sing' || (d.song.view || 'video') !== 'audio');

// what #player plays on an iPhone
function iosSource(d, music, voice) {
  const on = !!voice && iosGuideOn(d), withVideo = iosWithVideo(d);
  const m = /\/media\/karaoke\/([^/?]+)\.m4a(\?v=[^&]*)?/.exec(music || '');
  if (!d.karaoke_view || !m) return withVideo && d.audio ? `/media/iosv/${d.song.id}~full.mp4` : d.audio || music;
  if (withVideo) return `/media/iosv/${m[1]}~${on ? 'on' : 'off'}.mp4${m[2] || ''}`;
  return on ? `/media/mix/${m[1]}~100.m4a${m[2] || ''}` : music;
}
// On a page showing the song's video, the page's own <video> (#vv) plays that file and is the song's clock (player()):
// a <video> made apart and moved into the page started but never moved on in Safari. Leaving the page, the sound goes
// on from the same moment in the hidden #player (Safari may want a tap to start it).
function iosAdopt() {
  if (!IOS || !S.song || isClip(S.song)) return;
  const vv = document.getElementById('vv'), home = document.getElementById('player');
  if (!vv || vv === S.iosVv) return;
  vv.muted = vv.defaultMuted = false; vv.removeAttribute('muted');
  if (home.dataset.song === S.song.song.id && home.getAttribute('src')) vv._carry = { t: home.currentTime, playing: !home.paused };
  home.pause();
  S.iosVv = vv;
}
function iosRelease(goOn = true) {
  const v = S.iosVv; if (!v) return;
  S.iosVv = null;
  const home = document.getElementById('player'), src = v.getAttribute('src');
  if (!src || !v.dataset.song) return;
  const t = v.currentTime, playing = goOn && !v.paused;
  v.pause();
  home.src = src; home.dataset.song = v.dataset.song; home.dataset.key = v.dataset.key; home.playbackRate = v.playbackRate;
  home.addEventListener('loadedmetadata', () => { home.currentTime = t; if (playing) home.play().catch(() => { }); }, { once: true });
}
if (IOS) {  // before a page is drawn again: the video page's sound goes on in #player
  const main = document.getElementById('main'), html = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
  if (main) Object.defineProperty(main, 'innerHTML', { get() { return html.get.call(this); }, set(v) { iosRelease(); html.set.call(this, v); } });
}
// the guide vocal control on an iPhone: a switch, on or off (Karaoke there has those two modes)
const guideSwitch = (on, id = '') => `<label class="switch guide-sw-wrap"><input type="checkbox" class="guide-sw" ${id ? `id="${id}"` : ''} ${on ? 'checked' : ''}><span></span></label>`;
function mediaVolume(el, v) { if (el) el.volume = v; }  // (an iPhone ignores it)
