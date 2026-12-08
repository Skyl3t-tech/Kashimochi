// iPhones and iPads (Safari) play one file well, not two kept in step: a second sound or a muted video beside the
// music started late, jumped late and stalled. So an iPhone plays a song as one file with everything in it: #player is
// a <video> there, and on a page showing the song's video it takes the place of the page's #vv (iosMount), so the
// picture and the sound are one file Safari keeps together itself. The computer makes those files (features/karaoke
// _ios_video): the video with the song (Study), or with the karaoke music, the singer's voice on or off (Karaoke has
// two modes on an iPhone: guide vocal on, guide vocal off). Without a video: the music, or the music with the voice.
// phoneLog: notes from a phone, for the computer's log.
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
// #player: a <video> on an iPhone (hidden until a page shows it), the plain <audio> elsewhere
const PLAYER = (() => {
  const a = document.getElementById('player'); if (!IOS || !a) return a;
  const v = document.createElement('video');
  v.id = 'player'; v.preload = 'auto'; v.playsInline = true; v.setAttribute('playsinline', ''); v.setAttribute('webkit-playsinline', '');
  a.replaceWith(v); return v;
})();
const PLAYER_HOME = PLAYER && { parent: PLAYER.parentNode, next: PLAYER.nextSibling };
// a song's video page on an iPhone: #player takes the place (and the id) of the page's #vv
function iosMount() {
  if (!IOS || !S.song || isClip(S.song)) return;
  const vv = document.getElementById('vv'); if (!vv || vv === PLAYER) return;
  PLAYER.className = vv.className; vv.replaceWith(PLAYER); PLAYER.id = 'vv';
}
// …and goes back home before the page is drawn again (Safari pauses a video taken out of the page)
function iosUnmount() {
  if (!PLAYER || PLAYER.id !== 'vv') return;
  PLAYER.id = 'player'; PLAYER.className = ''; PLAYER.onclick = PLAYER.ondblclick = null; PLAYER.style.filter = '';
  PLAYER_HOME.parent.insertBefore(PLAYER, PLAYER_HOME.next);
}
if (IOS) {
  const main = document.getElementById('main'), html = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
  if (main) Object.defineProperty(main, 'innerHTML', { get() { return html.get.call(this); }, set(v) { iosUnmount(); html.set.call(this, v); } });
}
// the guide vocal control on an iPhone: a switch, on or off (Karaoke there has those two modes)
const guideSwitch = (on, id = '') => `<label class="switch guide-sw-wrap"><input type="checkbox" class="guide-sw" ${id ? `id="${id}"` : ''} ${on ? 'checked' : ''}><span></span></label>`;
function mediaVolume(el, v) { if (el) el.volume = v; }  // (an iPhone ignores it)

// notes from a phone's browser, sent to the computer's log every few seconds (support.client_log)
const PLOG = [];
function phoneLog(msg) {
  if (typeof REMOTE === 'undefined' || !REMOTE) return;
  if (PLOG.length < 50) PLOG.push(`${new Date().toISOString().slice(11, 19)} ${IOS ? 'iOS' : ''} ${msg}`);
}
setInterval(() => { if (PLOG.length && typeof api === 'function' && typeof TOKEN !== 'undefined') api('client_log', { lines: PLOG.splice(0) }).catch(() => { }); }, 5000);
// TEMPORARY (iPhone not playing, 2026-12-08): what #player does, into the computer's log; remove once fixed
if (IOS && PLAYER) {
  let n = 0;
  const note = m => { if (n++ < 60) phoneLog(`player: ${m} · t ${PLAYER.currentTime.toFixed(2)} ready ${PLAYER.readyState} net ${PLAYER.networkState} rate ${PLAYER.playbackRate} ${PLAYER.paused ? 'paused' : 'playing'} ${(PLAYER.getAttribute('src') || '').replace(/\?.*/, '').split('/').pop()}`); };
  ['loadedmetadata', 'canplay', 'play', 'playing', 'pause', 'waiting', 'stalled', 'seeking', 'seeked', 'ended', 'emptied', 'abort'].forEach(ev => PLAYER.addEventListener(ev, () => note(ev)));
  PLAYER.addEventListener('error', () => note(`error ${PLAYER.error?.code} ${PLAYER.error?.message || ''}`));
  const play = PLAYER.play.bind(PLAYER);
  PLAYER.play = () => { note('play() asked'); const r = play(); r?.catch?.(e => note(`play() refused: ${e.name} ${e.message}`)); return r; };
}
