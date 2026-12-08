// iPhones and iPads (Safari) play one sound well, not two kept in step: they start a second sound only after a tap,
// jump in it late, and don't let a page set a volume. So there a karaoke song with its guide vocal is one sound: the
// computer mixes the music and the singer's voice at the chosen level (25, 50, 75 or 100 %; made once per song and
// level, a few seconds: features/karaoke _mix_file) and the iPhone plays that file in #player, #voice stays empty.
// Changing the guide vocal switches to the other file at the same moment. Study (the original song) plays the
// original download. The video still plays muted beside it. phoneLog: notes from a phone, for the computer's log.
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

// what #player plays on an iPhone: the music alone, the original song, or the music with the voice mixed in
function iosSource(d, music, voice) {
  if (!voice) return music;
  if (!d.karaoke_view && d.audio) return d.audio;  // the song as it was downloaded
  const st = S.boot.settings;
  const g = d.karaoke_view ? Math.max(0, Math.min(1, +(S.guideOverride ?? st.guide_vocal ?? 0))) : 1;
  const level = Math.round(g * 4) * 25;  // to the nearest quarter
  if (!level) return music;
  const m = /\/media\/karaoke\/([^/?]+)\.m4a(\?v=[^&]*)?/.exec(music);
  return m ? `/media/mix/${m[1]}~${level}.m4a${m[2] || ''}` : music;
}
function mediaVolume(el, v) { if (el) el.volume = v; }  // (an iPhone ignores it)

// notes from a phone's browser, sent to the computer's log every few seconds (support.client_log)
const PLOG = [];
function phoneLog(msg) {
  if (typeof REMOTE === 'undefined' || !REMOTE) return;
  if (PLOG.length < 50) PLOG.push(`${new Date().toISOString().slice(11, 19)} ${IOS ? 'iOS' : ''} ${msg}`);
}
setInterval(() => { if (PLOG.length && typeof api === 'function' && typeof TOKEN !== 'undefined') api('client_log', { lines: PLOG.splice(0) }).catch(() => { }); }, 5000);
