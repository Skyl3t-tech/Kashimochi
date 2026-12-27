// Mochi, the app's companion (first version). Part of the window's scripts (index.html loads them in order).
// - mochiNews(): after an update, short cards about what's new (one idea each, closable). Also from Settings › About.
// - mochiCheer(): a short encouraging message in a corner when the app opens (Settings › About: every time,
//   sometimes, never). It goes away by itself, or on a click.
// - mochiHelp(): when something fails, Mochi says what happened in plain words, with a button to what fixes it (the
//   Settings section the message names, a problem report) and the technical details folded away.

// what's new, per version (the newest first); shown once after updating to that version or later
const MOCHI_NEWS = [
  { v: '1.10.0', cards: [
    { icon: 'link', title: "かしもち on your phone", text: "Settings › Your phone: scan the QR code and your phone opens かしもち from this computer, on the same Wi-Fi. Nothing goes through the internet." },
    { icon: 'sparkle', title: "Karaoke party", text: "Karaoke › Queue › Party: friends join from their phones with a QR code, add songs to the queue, and can even find new ones on YouTube." },
    { icon: 'redo', title: "Back and forward", text: "By the play button while singing: a tap jumps 10 seconds, a long press picks how far." },
    { icon: 'headphones', title: "Hear yourself sooner", text: "Much less delay with USB microphones. Pick where you hear yourself, and measure the delay, in Settings › Karaoke and microphone." },
    { icon: 'sliders', title: "A voice chain on each track", text: "In the Studio, under FX: presets like Clear voice or Warm, three tone bands, and a real reverb (Small room, Hall, Plate)." },
    { icon: 'loop', title: "Loop recording", text: "In the Studio, with the Loop on, recording goes round and round: every full time round is kept as a take to pick from." },
    { icon: 'piano', title: "Instrument tracks", text: "Add a track › Instrument track plays the melody on piano, strings, synth or bass. The melody can be saved as a MIDI file too." },
    { icon: 'sync', title: "Anki, even when closed", text: "Anki sync works with Anki closed: かしもち writes to your collection directly, and keeps a copy first." },
  ] },
  { v: '1.9.0', cards: [
    { icon: 'practice', title: 'Practice has its own tab', text: 'Open a song from Karaoke › Practice: the practice tools are on its singing screen. "What can you do here?" lists them all.' },
    { icon: 'next', title: 'Line drill', text: 'Each line plays a few times (2, 3 or 5), then the next one.' },
    { icon: 'speaker', title: 'Fade the singer out', text: 'The singer gets quieter each time round, until you sing alone.' },
    { icon: 'replay', title: 'Start slow, speed up', text: 'From 70% speed, 10% faster each time round, up to normal speed. The pitch stays the same.' },
    { icon: 'loop', title: 'A–B loop', text: 'Press A–B where a part starts, again where it ends: it plays again and again. On the song page too.' },
    { icon: 'link', title: 'Spotify playlists', text: 'Paste a Spotify playlist, album or song link: each song is found on YouTube and added, with its Spotify title and artist.' },
    { icon: 'film', title: 'The music video', text: 'Right-click a song › Find the music video: its video plays under the song, lined up with the music.' },
    { icon: 'globe', title: 'More languages to sing', text: "Spanish, Portuguese, French and more: set a song's language in its details. Lyrics and karaoke for now." },
  ] },
];
// cheering messages at start (small bubbles in a corner), one list for studying and one for singing: about 10 more
// every 2 or 3 releases, spread over both
const MOCHI_CHEERS = {
  // 1.9.0
  study: [
    "Welcome back! Ready to learn a few words?",
    "Every word you learn makes the next song easier.",
    "A few minutes a day adds up to a lot.",
    "Little by little, the lyrics will start to make sense.",
    "New words are waiting in your songs.",
    "Every expert was once a beginner.",
    "Today is a good day to learn one more word.",
    "Your favourite song is also a great teacher.",
    "Mistakes are just practice in disguise.",
    "Take it slow. You're getting there.",
    "Your review cards are happy to see you.",
    "A short review now keeps the words for a long time.",
    "One song, a handful of new words: that's real progress.",
    "Reading the lyrics out loud helps them stick.",
    "Words you understand make every song feel closer.",
    "Proud of you for showing up today!",
    "Curious about a word? Tap it and find out.",
    "You remember more than you think.",
    "Learning with songs you love is learning that lasts.",
    "You're doing great. Keep it going!",
  ],
  sing: [
    "Welcome back! Ready for a song?",
    "Your voice is worth hearing. Sing it out!",
    "Singing along counts as practice too.",
    "Hum it, sing it, learn it.",
    "Let's make some music together.",
    "One chorus at a time.",
    "Pick a song you love today.",
    "You've got this!",
    "Hi again! I missed you.",
    "Warm up your voice, the stage is yours.",
    "Every time you sing it, it gets easier.",
    "No one is judging: sing like nobody's listening.",
    "Your next favourite take might be today's.",
    "Feel the rhythm, the words will follow.",
    "A deep breath, and off you go!",
    "Singing in another language is brave. Well done!",
    "Try a new song today, or your old favourite.",
    "Your voice grows a little every time you sing.",
    "The chorus is waiting for you.",
    "Have fun: that's the whole point!",
  ],
};

const vnum = v => (v || '0').split('.').map(n => parseInt(n, 10) || 0);
const vcmp = (a, b) => { const x = vnum(a), y = vnum(b); for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0); return 0; };
const mochiSave = v => api('settings_update', { values: v }).then(x => S.boot.settings = x).catch(() => { });

// what's new: the cards of every version newer than the last one seen (all = the latest version's, from Settings)
function mochiNews(all = false) {
  const seen = S.boot.settings.news_seen || '1.8.1';  // the last version before Mochi
  const news = all ? MOCHI_NEWS.slice(0, 1) : MOCHI_NEWS.filter(n => vcmp(n.v, seen) > 0 && vcmp(n.v, S.boot.version) <= 0);
  mochiSave({ news_seen: S.boot.version });
  const cards = news.flatMap(n => n.cards);
  if (!cards.length) { if (all) toast(tr('Nothing new to show.')); return; }
  let i = 0;
  const sh = sheet('<div class="mochi-news"></div>');
  const draw = () => {
    const c = cards[i], box = $('.mochi-news', sh.el);
    box.innerHTML = `<div class="mochi-news-head">${mochiFigure('cheer').replace('class="mochi-fig', 'class="mochi-face mochi-fig')}<div><div class="faint">${tr("What's new")}${news.length === 1 ? ' · ' + esc(news[0].v) : ''}</div>
      <h2>${icon(c.icon, 22)} ${tr(c.title)}</h2></div></div><p>${tr(c.text)}</p>
      <div class="mochi-dots">${cards.map((_, k) => `<i class="${k === i ? 'on' : ''}"></i>`).join('')}</div>
      <div class="actions">${i ? `<button class="btn" data-m="back">${tr('Back')}</button>` : `<button class="btn" data-m="close">${tr('Close')}</button>`}
        <button class="btn primary" data-m="next">${tr(i < cards.length - 1 ? 'Next' : 'Got it')}</button></div>`;
  };
  sh.el.onclick = e => {
    const m = e.target.closest('[data-m]')?.dataset.m; if (!m) return;
    if (m === 'close' || (m === 'next' && i === cards.length - 1)) return sh.close();
    i += m === 'next' ? 1 : -1; draw();
  };
  draw();
}

// at start, for people who already set the app up: what's new after an update. Who had the app before Mochi gets
// the news, not the tour (it's in Settings › About); a new install gets the tour after its setup (askSection)
function mochiStart() {
  const st = S.boot.settings;
  if (vcmp(st.news_seen || '1.8.1', S.boot.version) < 0) setTimeout(mochiNews, 800);
  else setTimeout(mochiCheer, 1800);  // after the first screen, and never on top of the news
}
// after the setup and the first choice (Study or Karaoke): nothing counts as new yet (the Welcome tour is the setup
// itself, in Settings › About; Mochi's own tour was dropped, V 2026-12-10)
function mochiFirstRun() {
  mochiSave({ news_seen: S.boot.version });
}

// What the last opening was mostly about: the time spent in each section (Study, Karaoke) is counted while the app
// is open; the next start reads the last one's
const FOCUS_KEY = 'lyricards.focus';
let mochiLastFocus = null;
(() => {
  try {
    const f = JSON.parse(localStorage.getItem(FOCUS_KEY) || 'null'), total = f ? f.study + f.karaoke : 0;
    if (total >= 3) mochiLastFocus = f.study >= total * 0.75 ? 'study' : f.karaoke >= total * 0.75 ? 'sing' : null;
  } catch (e) { }
  const now = { study: 0, karaoke: 0 };
  setInterval(() => { now[S.sec === 'karaoke' ? 'karaoke' : 'study']++; try { localStorage.setItem(FOCUS_KEY, JSON.stringify(now)); } catch (e) { } }, 20000);
})();
// two kind messages, one after the other, in the bottom-left corner, over the side bar's empty part: one about studying and one about
// singing, or (half the time) both about the one the last opening was mostly about. Never the last ones again.
function mochiCheer(force = false) {
  const mode = S.boot.settings.mochi_cheer || 'always';
  if (!force && (mode === 'off' || (mode === 'random' && Math.random() < 0.5))) return;
  if (!force && $('.scrim')) return;
  // on a phone the screen is too small for him to stand in a corner without covering a card: only when asked
  // (Settings › About), not at every start
  if (!force && matchMedia('(max-width: 760px), (pointer: coarse) and (max-width: 1100px)').matches) return;
  // a window too low for his balloon to stand under the menu: he goes straight to his spot at the top left
  const menuEnd = Math.max(0, ...$$('#rail .nav:not([data-page="settings"])').map(n => n.getBoundingClientRect().bottom));
  if (!force && menuEnd > innerHeight - 290) return mochiSettle();
  let last = []; try { last = JSON.parse(localStorage.getItem('lyricards.cheer') || '[]'); } catch (e) { }
  const pick = (kind, not) => { const pool = MOCHI_CHEERS[kind].filter(m => !last.includes(m) && m !== not); return pool[Math.floor(Math.random() * pool.length)]; };
  const kinds = mochiLastFocus && Math.random() < 0.5 ? [mochiLastFocus, mochiLastFocus] : Math.random() < 0.5 ? ['study', 'sing'] : ['sing', 'study'];
  const a = pick(kinds[0]), msgs = [a, pick(kinds[1], a)];
  try { localStorage.setItem('lyricards.cheer', JSON.stringify(msgs)); } catch (e) { }
  $('.mochi-cheer')?.remove(); mochiAway();
  const el = document.createElement('div');
  el.className = 'mochi-cheer'; el.title = tr('Next');
  el.innerHTML = `<div class="mochi-stage"><div class="m-sign"><div class="m-board"><span class="m-txt"></span></div></div>${mochiFigure('idle')}</div>
    <div class="m-say-wrap"><div class="m-say"><span class="m-txt"></span></div></div>`;
  document.body.appendChild(el);
  const fig = $('.mochi-fig', el), sayTxt = $('.m-say .m-txt', el), signTxt = $('.m-sign .m-txt', el);
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const swapText = async (txt, text, then) => { txt.classList.add('swap'); await wait(375); txt.textContent = text; then?.(); txt.classList.remove('swap'); };
  // each message with a mood: bouncing, surprised, clapping, or holding it up on a sign. Mochi stays on screen between
  // two messages: same kind, only the words change; to the sign, he moves back and lifts it; from it, he lowers it and
  // moves under the balloon.
  let signing = null;
  const show = async (m, first) => {
    const mood = first || mochiPickMood(), sign = mood === 'sign', text = tr(m);
    if (first) {  // he's already in place (see below): the sign goes up, or the balloon opens
      await wait(1000); el.classList.remove('look-r'); await wait(375);
      (sign ? signTxt : sayTxt).textContent = text; mochiMood(fig, mood);
      el.classList.add(sign ? 'signing' : 'saying');
    } else if (sign && signing) await swapText(signTxt, text);
    else if (!sign && !signing) await swapText(sayTxt, text, () => mochiMood(fig, mood));
    else if (sign) {
      el.classList.remove('saying'); mochiMood(fig, 'idle'); await wait(310);
      el.classList.add('look-l'); el.classList.remove('at-say'); await wait(690); el.classList.remove('look-l');
      signTxt.textContent = text; mochiMood(fig, 'sign'); el.classList.add('signing');
    } else {
      el.classList.remove('signing'); mochiMood(fig, 'idle'); await wait(500);
      el.classList.add('look-r', 'at-say'); await wait(690); el.classList.remove('look-r');
      sayTxt.textContent = text; mochiMood(fig, mood); el.classList.add('saying');
    }
    signing = sign;
  };
  // he slides in from the left first, already where his first message needs him, then starts talking a moment later
  let i = 0, t = null, busy = true;
  const firstMood = mochiPickMood();
  el.classList.toggle('at-say', firstMood !== 'sign');
  el.classList.add('look-r'); el.getBoundingClientRect(); el.classList.add('in');  // (the layout first, so the slide runs)
  show(msgs[0], firstMood).then(() => { busy = false; t = setTimeout(next, 5000); });
  // one message, then the other; a click moves on to the next one; then he puts the sign down and hops off to his spot
  const bye = async () => {
    el.onclick = null;
    if (signing) { el.classList.remove('signing'); mochiMood(fig, 'idle'); await wait(500); }
    else { el.classList.remove('saying'); mochiMood(fig, 'idle'); await wait(440); }
    el.classList.add('look-l', 'leave');
    setTimeout(() => { el.remove(); mochiSettle(); }, 880);
  };
  const next = async () => {
    if (busy) return;
    clearTimeout(t);
    if (++i >= msgs.length) return bye();
    busy = true; await show(msgs[i]); busy = false;
    t = setTimeout(next, 5000);
  };
  el.onclick = next;
}

// after his greeting, Mochi slides in from the left to where the logo is (top left) and idles there; a click makes him
// happy for a moment. mochiAway() takes him off. Only when he showed up (Settings › About › Mochi's messages).
function mochiSettle() {
  const logo = $('#rail .brand .logo'); if (!logo || $('.mochi-idle')) return;
  const el = document.createElement('div');
  el.className = 'mochi-idle'; el.title = 'Mochi';
  el.innerHTML = mochiFigure('idle');
  document.body.appendChild(el);
  // how far the Studio's header (no rail there) moves right to stay clear of him: set where he settles
  const clear = () => { const r = mochiSpot(logo); if (r.width) document.documentElement.style.setProperty('--mochi-clear', Math.ceil(r.left + r.width * 1.3 + 4) + 'px'); };
  const place = (from) => {
    const r = mochiSpot(logo), w = r.width * 1.3;
    if (!r.width) return;
    Object.assign(el.style, { width: w + 'px', top: r.top + r.height / 2 - w * 200 / 240 / 2 + 'px', left: (from ?? r.left + r.width / 2 - w / 2) + 'px' });
  };
  place(-80);
  clear();
  logo.classList.add('mochi-away');
  el.classList.add('look-r');
  requestAnimationFrame(() => requestAnimationFrame(() => place()));
  setTimeout(() => el.classList.remove('look-r'), 1100);
  addEventListener('resize', () => { if (el.isConnected) { place(); clear(); } });
  addEventListener('lyricards:page', () => { if (el.isConnected) requestAnimationFrame(() => { place(); clear(); }); });  // the rail may have come back
  const fig = $('.mochi-fig', el);
  el.onclick = () => { mochiMood(fig, 'joy'); clearTimeout(el.t); el.t = setTimeout(() => mochiMood(fig, 'idle'), 1800); };
}
// where the logo is, even while the rail is hidden (the Studio): measured with the rail laid out but not shown, so
// Mochi keeps his spot on every page
function mochiSpot(logo) {
  const rail = $('#rail');
  if (!rail || rail.offsetParent || getComputedStyle(rail).display !== 'none') return logo.getBoundingClientRect();
  const s = rail.style, d = s.display, v = s.visibility;
  s.display = 'flex'; s.visibility = 'hidden';
  const r = logo.getBoundingClientRect();
  s.display = d; s.visibility = v;
  return r;
}
// takes Mochi off his spot (the logo comes back)
function mochiAway() {
  $('.mochi-idle')?.remove();
  $('#rail .brand .logo')?.classList.remove('mochi-away');
}

// ---------------------------------------------------------------- first-line help
// the Settings sections a message can send you to ("Settings › Translations"): the longest title that matches wins
const MOCHI_SECTIONS = { 'Look': 'look', 'Your languages': 'languages', 'Lyrics': 'lyrics', 'Lyrics look': 'lyricslook',
  'Transcription': 'transcription', 'Clean vocals': 'transcription', 'Video': 'video',
  'Karaoke and microphone': 'karaoke', 'Translations': 'translations', 'Stand-out words': 'standout', 'Review': 'review',
  'Anki': 'anki', 'Dictionaries': 'dicts', 'Storage': 'storage', 'Backup': 'backup', 'About': 'about' };
function mochiSection(msg) {
  const m = /Settings\s*[›→>]\s*([A-Z][\w -]*)/.exec(msg || ''); if (!m) return null;
  const name = Object.keys(MOCHI_SECTIONS).filter(k => m[1].startsWith(k)).sort((a, b) => b.length - a.length)[0];
  return name ? { name, sec: MOCHI_SECTIONS[name] } : null;
}
function mochiOpenSettings(sec) {
  $('.scrim')?.remove();
  go('settings', { sec });
  let n = 0;
  const find = () => {
    const el = $(`.section-title[data-sec="${sec}"]`);
    if (!el) { if (++n < 40) setTimeout(find, 50); return; }
    el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1600);
  };
  find();
}
async function mochiReport() {
  try {
    const r = await api('problem_report');
    try { await navigator.clipboard.writeText(r.text); toast('Report copied. Paste it into your bug report.'); }
    catch { sheet(`<h2>Problem report</h2><textarea class="input" style="min-height:360px" readonly>${esc(r.text)}</textarea><div class="actions"><button class="btn" data-close>Close</button></div>`, { wide: true }); }
  } catch (e) { console.warn('report', e); }
}
function mochiHelp(msg, { action = null, detail = '', ms = 4200, code = '' } = {}) {
  msg = String(msg || 'Something went wrong');
  const help = code && typeof errorHelp === 'function' ? errorHelp(code, msg) : null;  // explained by its code (F31)
  if (help) {
    if (help.msg !== msg && help.msg !== tr(msg)) detail = [msg, detail].filter(Boolean).join('\n');
    msg = help.msg; action = action || help.action;
  }
  const t = document.createElement('div');
  t.className = `toast ${code === 'SOON' ? '' : 'bad '}mochi-help`;  // (not there yet isn't a failure: no red)
  const sec = mochiSection(msg), report = /problem report/i.test(msg);
  t.innerHTML = `<div class="mh-fig">${mochiFigure('sorry')}</div>
    <div class="mh-body">${help?.title ? `<b class="mh-title">${esc(help.title)}</b>` : ''}<div class="mh-say">${esc(msg)}</div>
      <div class="mh-acts">${action ? `<button data-a="run">${esc(action.label)}</button>` : ''}${sec ? `<button data-a="set">${esc(tr('Open Settings'))} › ${esc(tr(sec.name))}</button>` : ''}${report && !(action && /problem report/i.test(action.label)) ? `<button data-a="rep">${esc(tr('Copy a problem report'))}</button>` : ''}${detail ? '<button data-a="det">Details</button>' : ''}</div>
      ${detail ? `<div class="mh-detail notr" hidden>${esc(detail)}</div>` : ''}</div>
    <button class="mh-x" data-a="x" title="Close">✕</button>`;
  let timer = null;
  const close = () => { clearTimeout(timer); t.remove(); };
  const arm = () => { clearTimeout(timer); timer = setTimeout(close, Math.max(ms * 2.4, 9000)); };
  t.onmouseenter = () => clearTimeout(timer);
  t.onmouseleave = arm;
  t.onclick = e => {
    const a = e.target.closest('[data-a]')?.dataset.a; if (!a) return;
    if (a === 'det') { const d = $('.mh-detail', t); d.hidden = !d.hidden; return; }
    if (a === 'run') action.run();
    if (a === 'set') mochiOpenSettings(sec.sec);
    if (a === 'rep') mochiReport();
    close();
  };
  const box = $('#toasts'); if (!box) return console.warn(msg);
  $$('.mochi-help', box).slice(0, -2).forEach(x => x.remove());  // no pile-up: the newest three at most
  box.appendChild(t);
  arm();
}
