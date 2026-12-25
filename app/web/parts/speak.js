// Hear a word or a line (report C item 1): the device's own voices, offline. The window's own voices first
// (speechSynthesis: OneCore voices in Windows' WebView2, the Mac's voices in WebKit, a phone's own in its browser),
// only voices on the device (localService), never an online one. With none for the language, the computer says it
// (/api/speak: Windows SAPI, macOS say); with none there either, Mochi says where to add a voice.
const SPEAK_TAGS = { ja: 'ja-JP', ko: 'ko-KR', zh: 'zh-CN', en: 'en-US', fr: 'fr-FR', es: 'es-ES' };
function speakVoice(lang) {
  const all = (window.speechSynthesis && speechSynthesis.getVoices()) || [];
  const mine = all.filter(v => v.localService), tag = (SPEAK_TAGS[lang] || lang).toLowerCase(), base = String(lang).slice(0, 2);
  const norm = v => String(v.lang || '').replace('_', '-').toLowerCase();
  return mine.find(v => norm(v) === tag) || mine.find(v => norm(v).startsWith(base));
}
if (window.speechSynthesis) speechSynthesis.getVoices();  // (the list fills in a moment after the first ask)
async function say(text, lang) {
  text = String(text || '').replace(/\s+/g, ' ').trim().slice(0, 500);
  if (!text) return;
  const rate = +(S.boot?.settings?.speak_rate) || 0.9;
  if (window.AndroidShell?.speak) {  // the Android app: the phone's voices (its web view has none; V, 23 Dec)
    const tag = SPEAK_TAGS[lang] || lang;
    let r = window.AndroidShell.speak(text, tag, rate);
    for (let i = 0; r === 'wait' && i < 10; i++) { await new Promise(ok => setTimeout(ok, 300)); r = window.AndroidShell.speak(text, tag, rate); }
    if (r !== 'ok') toast(tr('This phone has no voice for this language yet. Add it in Android’s text-to-speech settings.'), '', { label: tr('Open Settings'), run: () => window.AndroidShell.voiceSettings() }, 8000);
    return;
  }
  const v = speakVoice(lang);
  if (v) {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = v; u.lang = v.lang; u.rate = rate;
    speechSynthesis.speak(u);
    return;
  }
  if (typeof REMOTE !== 'undefined' && REMOTE) return toast(tr('There’s no voice for this language on this device.'));
  try { await call('speak', { text, lang }); } catch (e) { /* Mochi says where to add a voice */ }
}
// Japanese: what is said is the kana the song shows (its furigana, yours included), so 他 read ほか isn't said た.
// segs: the line's words [{t, rb: [[base, reading]], w: [{k: lemma}]}]; lemma: one word of it, else the whole line.
function jaSpoken(segs, lemma) {
  const kana = g => (g.rb && g.rb.some(([, r]) => r)) ? g.rb.map(([b, r]) => r || b).join('') : g.t || '';
  if (!segs || !segs.length) return '';
  if (lemma == null) return segs.map(kana).join('');
  const g = segs.find(x => (x.w || []).some(w => w.k === lemma));
  return g ? kana(g) : '';
}
// a small speaker button: <button … data-say="text" data-say-lang="ja">
function sayButton(text, lang, size = 18) {
  return `<button class="icon-btn say-btn" data-say="${esc(text)}" data-say-lang="${esc(lang)}" title="${esc(tr('Hear it'))}" aria-label="${esc(tr('Hear it'))}">${icon('speaker', size)}</button>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('[data-say]');
  if (!b) return;
  e.preventDefault(); e.stopPropagation();
  say(b.dataset.say, b.dataset.sayLang);
});
