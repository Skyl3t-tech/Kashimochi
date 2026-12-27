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

// An iPhone's file of a song with a video is asked for first (iphone_prepare): a big video takes the computer minutes
// to make again. Meanwhile the player opens at once with a message over the stage (and the time left), then the
// video starts (or the song switches to it at the same moment, if something was already playing); if it can't be
// made, the sound alone, with a short message (features/karaoke/ios.py, F26).
// Provenance: tobi-engine 0.72.0, tobi_engine/web/parts/media-mix.js lines 12–95, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F26 "publish")
const iosFile = {};  // file name ('<id>[.k+N]~on|off|full.mp4') -> 'making' | 'ready' | 'failed'
// what #player plays on an iPhone; null: its file is being made (loadSong holds: iosHold)
function iosSource(d, music, voice) {
  const on = !!voice && iosGuideOn(d), withVideo = iosWithVideo(d);
  const m = /\/media\/karaoke\/([^/?]+)\.m4a(\?v=[^&]*)?/.exec(music || '');
  const full = !d.karaoke_view || !m;
  const sound = full ? d.audio || music : on ? `/media/mix/${m[1]}~100.m4a${m[2] || ''}` : music;
  if (!withVideo || (full && !d.audio)) return sound;
  const name = full ? `${d.song.id}~full.mp4` : `${m[1]}~${on ? 'on' : 'off'}.mp4`;
  if (iosFile[name] === 'failed') return sound;
  if (iosFile[name] === 'ready') return `/media/iosv/${name}${full ? '' : m[2] || ''}`;
  iosAsk(name);
  S.iosHold = name;
  return null;
}
function iosAsk(name) {
  if (iosFile[name]) return;
  iosFile[name] = 'making';
  if (!iosAsk.heard) {
    iosAsk.heard = true;
    (S.listeners['iphone.ready'] ||= []).push(m => iosDone(m.name, m.ok));
    (S.listeners['iphone.progress'] ||= []).push(m => { if (m.name === S.iosHold && iosFile[m.name] === 'making') iosNote('wait', m); });
  }
  api('iphone_prepare', { name }).then(r => {
    if (r.ready) iosDone(name, true);
    else if (r.error) iosDone(name, false);
    else if (name === S.iosHold) iosNote('wait', r);
  }).catch(() => iosDone(name, false));
}
// its file there (or not): the song loads again, playing on if it was (or if play was pressed while waiting)
function iosDone(name, ok) {
  if (iosFile[name] !== 'making') return;
  iosFile[name] = ok ? 'ready' : 'failed';
  if (name !== S.iosHold || !S.song || isClip(S.song)) return;
  S.iosHold = null;
  const p = player();
  // (V, 22 Dec) what played on while the file was made (the song's own sound, in the other element) stops here and
  // the new file takes over from the same moment: one sound at a time
  const other = [...document.querySelectorAll('audio, video')].find(m => m !== p && !m.paused && m.dataset.song === S.song.song.id);
  if (other) { p._want = { t: other.currentTime, playing: true }; other.pause(); }
  const want = !!other || !p.paused || p._iosWant;
  iosNote(ok ? null : 'failed');
  loadSong(S.song);
  if (!want) return;
  const q = player();
  q.play().catch(() => { });
  setTimeout(() => { if (q.paused && q === player()) iosNote('tap'); }, 1500);  // Safari wanted a tap to start
}
// the player holds while its file is made: what was already playing of this song goes on; else nothing yet
function iosHold(d) {
  const p = player();
  if (p.dataset.song === d.song.id && p.getAttribute('src') && p.dataset.key !== 'ios-wait') return;
  if (p.dataset.key !== 'ios-wait' || p.dataset.song !== d.song.id) {
    p.pause(); p.removeAttribute('src'); p.load();
    p.dataset.song = d.song.id; p.dataset.key = 'ios-wait'; p._iosWant = false;
  }
  if (!p._iosHeard) { p._iosHeard = true; p.addEventListener('play', () => { if (p.dataset.key === 'ios-wait') p._iosWant = true; }); }
  if (!document.querySelector('.ios-note')) iosNote('wait');
}
// the message over the stage (#vbox, else at the bottom of the window): 'wait' (with {progress, eta}), 'tap', 'failed', null
function iosNote(kind, r = {}) {
  let el = document.querySelector('.ios-note');
  if (!kind) { el?.remove(); return; }
  const host = document.getElementById('vbox') || document.body;
  if (!el || el.parentElement !== host) { el?.remove(); el = document.createElement('div'); el.className = 'ios-note'; host.appendChild(el); }
  el.classList.toggle('free', host === document.body);
  el.onclick = null;
  if (kind === 'wait') {
    const pr = r.progress != null ? Math.round(r.progress * 100) : null;
    el.innerHTML = `<span class="spin"></span><div><b>${esc(tr('Getting the video ready for iPhone…'))}</b>${pr != null ? `<div class="bar"><i style="width:${pr}%"></i></div>` : ''}${r.eta ? `<div class="faint">${esc(tr('{t} left').replace('{t}', fmtTime(r.eta)))}</div>` : ''}</div>`;
  } else if (kind === 'tap') {
    el.innerHTML = `<b>${icon('play', 20)} ${esc(tr('The video is ready: tap to play'))}</b>`;
    el.onclick = () => { iosNote(null); player().play().catch(() => { }); };
  } else {
    el.innerHTML = `<b>${esc(tr("Couldn't get the video ready for iPhone: playing the sound alone."))}</b>`;
    setTimeout(() => { if (el.isConnected && !el.onclick && !el.querySelector('.spin')) el.remove(); }, 4000);
  }
}
// an iPhone file that didn't come after all (deleted to keep within the size): asked for again
function iosLost(url) {
  const w = /\/media\/iosv\/([^/?]+)/.exec(url || '');
  if (!w) return false;
  delete iosFile[w[1]];
  return true;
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
if (IOS) {  // (V, 22 Dec) one sound at a time on an iPhone: whatever starts playing stops any other sound still going
  document.addEventListener('play', e => {
    const t = e.target;
    if (t.muted) return;
    document.querySelectorAll('audio, video').forEach(m => { if (m !== t && !m.paused && !m.muted) m.pause(); });
  }, true);
}
if (IOS) {  // before a page is drawn again: the video page's sound goes on in #player
  const main = document.getElementById('main'), html = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
  if (main) Object.defineProperty(main, 'innerHTML', { get() { return html.get.call(this); }, set(v) { iosRelease(); html.set.call(this, v); } });
}
// the guide vocal control on an iPhone: a switch, on or off (Karaoke there has those two modes)
const guideSwitch = (on, id = '') => `<label class="switch guide-sw-wrap"><input type="checkbox" class="guide-sw" ${id ? `id="${id}"` : ''} ${on ? 'checked' : ''}><span></span></label>`;
// The Mac's window is WebKit too, and can't keep two sounds in step: a jump lands 0.1 to 0.2 s late every time, so the
// voice was sent back three times a second and never heard (a user's report, 25 Dec; build/mac_playback_test.py). It
// plays one sound: the song as downloaded, or in Karaoke the music with the voice mixed in at the guide vocal's level
// (/media/mix, in tens). What's playing goes on while a mix is made. The video still follows (parts/follow-sound.js).
const ONE_SOUND = !IOS && /Macintosh.*AppleWebKit/.test(navigator.userAgent) && !/Chrom/.test(navigator.userAgent);
const GUIDE_STEP = ONE_SOUND ? 10 : 5;  // the slider moves in the steps that are played
const macMix = {};  // address -> 'making' | 'ready' | 'failed'
function macSource(d, music, voice) {
  if (!voice) return music;
  const m = /\/media\/karaoke\/([^/?]+)\.m4a(\?v=[^&]*)?/.exec(music);
  const g = d.karaoke_view ? Math.round(Math.max(0, Math.min(1, +(S.guideOverride ?? S.boot.settings.guide_vocal ?? 0))) * 10) * 10 : 100;
  if (!m || !g) return music;
  if (g === 100 && d.audio && m[1] === d.song.id && macMix[d.audio] !== 'failed') return d.audio;  // the whole voice, in the song's own key: nothing to mix
  const url = `/media/mix/${m[1]}~${g}.m4a${m[2] || ''}`;
  if (macMix[url] === 'ready') return url;
  if (!macMix[url]) {
    macMix[url] = 'making';
    fetch(media(url), { headers: { Range: 'bytes=0-1' } }).then(r => { macMix[url] = r.ok ? 'ready' : 'failed'; }, () => { delete macMix[url]; }).then(() => { if (macMix[url] === 'ready') applyMix(); else if (macMix[url]) macFailed(url); });
  }
  const [id, now] = (player().dataset.key || '').split('|');  // the same song in the same key, at another level
  return id === d.song.id && now?.startsWith(`/media/mix/${m[1]}~`) ? now : music;
}
// said at once, and tried again when asked, or by itself the next time this level is wanted after a while
function macFailed(url) {
  const again = () => { if (macMix[url] === 'failed') delete macMix[url]; };
  setTimeout(again, 30000);
  toast(tr('The guide vocal couldn’t be mixed in, so only the music plays.'), 'bad', { label: 'Try again', run: () => { again(); macApply(); } });
}
// a sound that didn't play: a mix let go to keep within the size is made again next time; the song's own file (a format
// this Mac can't read) gives way to the mix
function macLost(url) {
  if (url.startsWith('/media/mix/')) delete macMix[url];
  else { macMix[url] = 'failed'; applyMix(); }
}
let macT;
// the guide vocal or the view changed: the sound that goes with it, from the same moment (a slider being moved: once it rests)
function macApply() {
  clearTimeout(macT);
  const go = () => {
    const d = S.song; if (!d || isClip(d) || player().dataset.song !== d.song.id) return;
    const st = (d.karaoke_view && d.stems_key) || d.stems;
    if (st && player().dataset.key !== `${d.song.id}|${macSource(d, st.music, st.voice)}`) loadSong(d);
  };
  if (S.guideOverride != null) go(); else macT = setTimeout(go, 200);
}
function mediaVolume(el, v) { if (el) el.volume = v; }  // (an iPhone ignores it)

// a page's video that's gone from the window lets go of its file at once (it would go on loading until the browser tidies up)
if (!IOS) new MutationObserver(ms => {
  for (const m of ms) for (const n of m.removedNodes) if (n.nodeType === 1) for (const v of n.matches('video') ? [n] : n.querySelectorAll('video')) if (!v.isConnected) { v.pause(); v.removeAttribute('src'); v.load(); }
}).observe(document.body, { childList: true, subtree: true });
