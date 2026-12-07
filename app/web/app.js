// Kashimochi window. Talks to server.py over /api, /upload and /events.
const TOKEN = new URLSearchParams(location.search).get('t') || '';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Song names: the title and artist in the alphabet (the main ones) and, if given, in the song's native script
// (kana and kanji, Chinese characters, hangul). Settings › Look › Song names picks which show: both (either first),
// or only one.
function nameParts(s, k) {
  const alpha = (s && s[k]) || (k === 'title' ? (s && s.url) || '' : ''), nat = (s && s[k + '_native']) || '';
  const m = (typeof S !== 'undefined' && S.boot?.settings?.song_names) || 'both';
  if (!nat || nat === alpha) return [alpha, ''];
  if (!alpha || m === 'native') return [nat, ''];
  if (m === 'latin') return [alpha, ''];
  return m === 'latin_first' ? [alpha, nat] : [nat, alpha];
}
const nm = (s, k = 'title') => nameParts(s, k)[0];
const nmH = (s, k = 'title') => { const [a, b] = nameParts(s, k); return esc(a) + (b ? ` <span class="nm-alt">${esc(b)}</span>` : ''); };
const nmAll = s => [s.title, s.title_native, s.artist, s.artist_native].filter(Boolean).join(' ');
const LANG_LABEL = { ko: '한국어', ja: '日本語', zh: '中文', en: 'English', auto: 'Auto' };
const LANG_NAME = { ko: 'Korean', ja: 'Japanese', zh: 'Chinese', en: 'English' };
// readings are set per language: ruby = furigana/pinyin above the words, ro = romanization under the line
// The lyrics' look, kept apart for Study and Karaoke (Settings › Lyrics look, or the lyrics button by the player):
// what's shown, karaoke style, sizes, position, background, colours. A look not set yet falls back on the shared settings.
const LOOK_KEYS = ['readings', 'sing_lyrics', 'sing_tr', 'show_translation', 'kara_style', 'kara_outline', 'kara_shadow', 'sub_scale', 'sub_rt',
  'sub_ro', 'sub_tr', 'sub_pos', 'sub_xy', 'sub_bg', 'video_dim', 'kara_fill', 'kara_rest', 'kara_edge', 'fonts'];
const lookMode = () => S.page === 'sing' ? 'karaoke' : 'study';
// Lyrics fonts: chosen per script (each language has its own list, S.boot.fonts), the computer's own or downloaded
// the first time they're picked. Study starts with the system font, Karaoke with its bold one.
function lyricFont(lang, mode = lookMode()) {
  const list = S.boot?.fonts?.[lang] || [], key = lk('fonts', mode)?.[lang] || (mode === 'karaoke' ? 'sysbold' : 'sys');
  return list.find(f => f.key === key) || list[0] || { key: 'sys', family: '', stack: 'sans-serif', weight: 400 };
}
function fontStack(lang, f) {
  const sys = (S.boot?.fonts?.[lang] || [])[0]?.stack || 'sans-serif';
  if (!f.family) return f.stack || sys;
  ensureFont(f);
  return `"${f.family}", ${sys}`;
}
const fontsReady = {};
function ensureFont(f) {
  if (!f.file || fontsReady[f.key]) return fontsReady[f.key] || Promise.resolve();
  fontsReady[f.key] = api('font_ensure', { key: f.key }).then(r => {
    const face = new FontFace(f.family, `url(${media(r.url)})`);
    return face.load().then(x => { document.fonts.add(x); });
  }).catch(e => { delete fontsReady[f.key]; toast(e.message || String(e), 'bad'); });
  return fontsReady[f.key];
}
function lk(k, mode = lookMode()) {
  const st = S.boot.settings, o = st['look_' + mode];
  if (o && o[k] !== undefined) return o[k];
  return st[k];
}
function lookOf(mode = lookMode()) { const o = {}; LOOK_KEYS.forEach(k => { const v = lk(k, mode); if (v !== undefined) o[k] = v; }); return JSON.parse(JSON.stringify(o)); }
// settings_update values for a change: look keys go into that mode's look, the rest stays shared
function lookValues(v, mode = lookMode()) {
  const out = {}, part = {};
  for (const [k, x] of Object.entries(v)) (LOOK_KEYS.includes(k) ? part : out)[k] = x;
  if (Object.keys(part).length) out['look_' + mode] = { ...lookOf(mode), ...part };
  return out;
}
// readings are set per language: ruby = furigana/pinyin above the words, ro = romanization under the line
function rdg(lang, k, mode = lookMode()) {
  if (k === 'ro' && !hasRo(lang)) return false;  // Chinese has pinyin; the alphabet needs none
  if (k === 'ruby' && !hasRuby(lang)) return false;
  const st = S.boot.settings, r = lk('readings', mode)?.[lang]; return r && r[k] != null ? !!r[k] : !!(k === 'ruby' ? st.show_readings : st.show_romanization); }
async function setRdg(lang, k, v, mode = lookMode()) { const all = JSON.parse(JSON.stringify(lk('readings', mode) || {})); all[lang] = { ...(all[lang] || {}), [k]: v }; S.boot.settings = await api('settings_update', { values: lookValues({ readings: all }, mode) }); }
const hasRuby = lang => lang === 'ja' || lang === 'zh';
const hasRo = lang => lang === 'ja' || lang === 'ko';
// where the readings go: Korean romanization above the words (like furigana); Japanese furigana above, or rōmaji
// above when it's on its own, and with both, rōmaji under the line; Chinese pinyin above
const roOnTop = (lang, mode) => lang === 'ko' ? rdg(lang, 'ro', mode) : lang === 'ja' && rdg(lang, 'ro', mode) && !rdg(lang, 'ruby', mode);
const roLineOn = (lang, mode) => lang === 'ja' && rdg(lang, 'ro', mode) && rdg(lang, 'ruby', mode);
const topOn = (lang, mode) => rdg(lang, 'ruby', mode) || roOnTop(lang, mode);
const topName = (lang, mode) => lang === 'zh' ? 'Pinyin' : lang === 'ja' ? (rdg(lang, 'ruby', mode) ? 'Furigana' : 'Rōmaji') : 'Romanization';
// the speed songs and clips of a language start at (Settings › Lyrics), to follow them more easily
const langSpeed = lang => +(S.boot?.settings.lang_speed?.[lang]) || 1;
const SPEEDS = [1, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7];
const rubyGlyph = lang => lang === 'zh' ? '<span style="font-weight:700;font-size:12px">pīn</span>' : '<span style="font-weight:700;font-size:13px" lang="ja">あ</span>';
function segsHtml(l, lang) {
  const kt = (S.boot.settings.karaoke || S.song?.karaoke_view) && l.kt;
  if (!kt) return l.segs.map(sg => segHtml(sg, lang)).join('');
  // each piece carries when each of its characters is sung ("start-end,start-end"); spaces and punctuation
  // fill together with what comes before them
  let last = l.start ?? 0;
  return l.segs.map((sg, i) => {
    const cs = kt[i] || [];
    if (cs.length) last = cs[cs.length - 1][1];
    const k = cs.length ? cs.map(c => c.join('-')).join(',') : `${last}-${last}`;
    return `<span class="ks" data-k="${k}">${segHtml(sg, lang)}</span>`;
  }).join('');
}
function roLine(l, lang) { return l.segs.map(sg => sg.ro || (sg.t.trim() ? sg.t : ' ')).join(lang === 'ko' ? '' : ' ').replace(/\s+/g, ' ').trim(); }
// word-by-word highlighting while a song plays
function karaokeLoop() {
  requestAnimationFrame(karaokeLoop);
  if (!(S.boot?.settings.karaoke || S.song?.karaoke_view) || !playingPage()) return;
  const m = songClock(); if (!m) return;
  const t = m.currentTime - (S.song?.song?.sync || 0);
  for (const k of document.querySelectorAll('.line.now .ks, .vline.now .ks, .vsub-line .ks')) ksFill(k, t);
  if (document.querySelector('[data-kstyle="dot"] #vsub.kara')) kdot(t);
}
// a karaoke word's fill at time t: each character fills over the time it's sung, so the fill follows the syllables
// and stops in pauses (--p); "sung" once it has started
function ksFill(k, t) {
  if (!k._k) k._k = k.dataset.k.split(',').map(x => x.split('-').map(Number));
  let p = 0;
  for (const [s, e] of k._k) p += e > s ? Math.max(0, Math.min(1, (t - s) / (e - s))) : t >= s ? 1 : 0;
  const v = (p / k._k.length * 100).toFixed(1) + '%';
  if (k.style.getPropertyValue('--p') !== v) k.style.setProperty('--p', v);
  if (k._s !== p > 0) { k._s = p > 0; k.classList.toggle('sung', k._s); }
}
// Bouncing dot: hops from syllable to syllable over the line being sung, waits on the next one in pauses
function kdot(t, line = document.querySelector('[data-kstyle="dot"] #vsub.kara .kara-row.cur .vsub-line')) {
  if (!line) return;
  let dot = line.querySelector('.kdot');
  if (!dot) { dot = document.createElement('i'); dot.className = 'kdot'; line.appendChild(dot); }
  const lr = line.getBoundingClientRect(), z = line.offsetWidth / (lr.width || 1);
  let x = null, hop = 0, kEl = null;
  for (const k of line.querySelectorAll('.ks')) {
    const cs = k._k; if (!cs || !cs.length) continue;
    const n = cs.length;
    for (let i = 0; i < n; i++) {
      const [s, e] = cs[i];
      if (t < s) { x = i / n; kEl = k; break; }
      if (t < e) { const f = (t - s) / (e - s); x = (i + f) / n; hop = Math.sin(Math.PI * f); kEl = k; break; }
    }
    if (kEl) break;
  }
  if (!kEl) { dot.style.opacity = 0; return; }
  const r = kEl.getBoundingClientRect();
  dot.style.opacity = 1;
  dot.style.left = ((r.left - lr.left + r.width * x) * z) + 'px';
  dot.style.top = ((r.top - lr.top) * z) + 'px';
  dot.style.setProperty('--hop', hop.toFixed(3));
}
requestAnimationFrame(karaokeLoop);
const S = { live: {}, boot: null, page: 'home', params: {}, songs: [], decks: [], song: null, review: null, listeners: {} };

async function api(name, args = {}) {
  const r = await fetch('/api/' + name, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN }, body: JSON.stringify(args) });
  const j = await r.json();
  if (!j.ok) throw new Error(j.error || 'Something went wrong');
  return j.result;
}
async function call(name, args, okMsg) {
  try { const r = await api(name, args); if (okMsg) toast(okMsg); return r; }
  catch (e) { toast(e.message, 'bad'); throw e; }
}
async function upload(file) {
  const r = await fetch('/upload', { method: 'POST', headers: { 'X-Token': TOKEN, 'X-Name': encodeURIComponent(file.name) }, body: file });
  return (await r.json()).token;
}
function media(url) { return url ? url + (url.includes('?') ? '&' : '?') + 't=' + TOKEN : ''; }

// ---------------------------------------------------------------- ui helpers
function toast(msg, kind = '', action = null, ms = 4200) {
  const t = document.createElement('div');
  t.className = 'toast ' + kind;
  t.innerHTML = `<span>${esc(msg)}</span>`;
  if (action) {
    const b = document.createElement('button'); b.textContent = action.label;
    b.onclick = () => { action.run(); t.remove(); }; t.appendChild(b);
  }
  $('#toasts').appendChild(t);
  setTimeout(() => t.remove(), action ? ms * 2 : ms);
}
function sheet(html, { wide = false, onClose } = {}) {
  const scrim = document.createElement('div');
  scrim.className = 'scrim';
  scrim.innerHTML = `<div class="sheet ${wide ? 'wide' : ''}">${html}</div>`;
  const close = () => { scrim.remove(); document.removeEventListener('keydown', onKey); onClose && onClose(); };
  const onKey = e => { if (e.key === 'Escape') close(); };
  scrim.addEventListener('mousedown', e => { if (e.target === scrim) close(); });
  document.addEventListener('keydown', onKey);
  $('#sheet-root').appendChild(scrim);
  const el = $('.sheet', scrim);
  $$('[data-close]', el).forEach(b => b.onclick = close);
  hydrate(el);
  return { el, close };
}
// a line of text to type (a name…): the text, or null if cancelled
function askText(title, value = '') {
  return new Promise(res => {
    let done = false;
    const sh = sheet(`<h2>${esc(title)}</h2><input class="input" id="at" value="${esc(value)}" style="margin-top:14px;width:100%">
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">OK</button></div>`, { onClose: () => { if (!done) res(null); } });
    const inp = $('#at', sh.el); inp.focus(); inp.select();
    const ok = () => { done = true; res(inp.value.trim()); sh.close(); };
    $('#ok', sh.el).onclick = ok; inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
  });
}
function confirmSheet(title, text, okLabel = 'OK', danger = false) {
  return new Promise(res => {
    const s = sheet(`<h2>${esc(title)}</h2><p class="muted">${esc(text)}</p>
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn ${danger ? 'danger' : 'primary'}" id="ok">${esc(okLabel)}</button></div>`,
      { onClose: () => res(false) });
    $('#ok', s.el).onclick = () => { res(true); s.close(); };
  });
}
function menu(anchor, items) {
  $$('.menu').forEach(m => m.remove());
  const m = document.createElement('div');
  m.className = 'menu';
  for (const it of items) {
    if (it === '-') { m.appendChild(document.createElement('hr')); continue; }
    const b = document.createElement('button');
    if (it.danger) b.className = 'danger';
    b.innerHTML = (it.icon ? icon(it.icon, 20) : '') + `<span>${it.html ? it.label : esc(it.label)}</span>`;
    b.onclick = () => { m.remove(); it.run(); };
    m.appendChild(b);
  }
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: anchor.x, right: anchor.x + (m.offsetWidth || 0), top: anchor.y, bottom: anchor.y }; // an element, or a point {x, y}
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(10, Math.min(r.right - w, innerWidth - w - 10)) + 'px';
  m.style.top = (r.bottom + 6 + h > innerHeight ? r.top - h - 6 : r.bottom + 6) + 'px';
  setTimeout(() => document.addEventListener('mousedown', function off(e) {
    if (!m.contains(e.target)) { m.remove(); document.removeEventListener('mousedown', off); }
  }), 0);
}
function hydrate(root = document) {
  $$('[data-icon]', root).forEach(i => { i.outerHTML = icon(i.dataset.icon, +(i.dataset.size || 22)); });
  $$('input[type=range]', root).forEach(fillRange);
}
function fillRange(r) {
  const p = ((r.value - (r.min || 0)) / ((r.max || 100) - (r.min || 0))) * 100;
  r.style.setProperty('--fill', p + '%');
}
document.addEventListener('input', e => { if (e.target.type === 'range') fillRange(e.target); });
const fmtTime = s => { s = Math.max(0, Math.floor(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const plural = (n, w, p) => `${n} ${n === 1 ? w : (p || w + 's')}`;
function greeting() { const h = new Date().getHours(); return h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'; }
// the languages being learnt (Settings › Your languages; none picked = all of them) and the one learnt from
const allLangs = () => S.boot.languages.map(l => l.code);
const learnLangs = () => { const l = (S.boot.settings.learn_langs || []).filter(c => allLangs().includes(c)); return l.length ? l : allLangs(); };
const learnsSome = () => learnLangs().length < allLangs().length;
const baseLang = () => { const b = S.boot.settings.base_lang || S.boot.settings.ui_lang || 'en'; return UI_LANGS.some(([c]) => c === b) ? b : 'en'; };
// a new song's language: the one being learnt when there's only one, otherwise found by listening
const newSongLang = () => learnLangs().length === 1 ? learnLangs()[0] : 'auto';
function langChips(selected, withAuto = true, cls = '') {
  const codes = (withAuto ? ['auto'] : []).concat(learnLangs(), allLangs().filter(c => !learnLangs().includes(c)));
  return `<div class="chips ${cls}">${codes.map(c => `<button class="chip ${c === selected ? 'on' : ''}" data-lang="${c}">${LANG_LABEL[c] || c}</button>`).join('')}</div>`;
}
function bindChips(root, sel, cb) {
  $$(sel, root).forEach(b => b.onclick = () => { $$(sel, root).forEach(x => x.classList.toggle('on', x === b)); cb(b); });
}

// ---------------------------------------------------------------- theme
// mochi flavours: [name, label, light colour, dark colour, colour of the mochi in the swatch]
const PALETTES = [['sakura', 'Sakura', '#e2587a', '#ff7d99', '#ffd3de'], ['matcha', 'Matcha', '#4e9a58', '#6cc27a', '#cfe8c6'],
  ['yuzu', 'Yuzu', '#e0a100', '#f5c033', '#ffe9a3'], ['ube', 'Ube', '#8a63d2', '#ac8cf2', '#e2d3fb'],
  ['sora', 'Sora', '#3a8ce0', '#64a9f5', '#cfe4fb'], ['kinako', 'Kinako', '#b3773b', '#d59a5c', '#ecd9bf']];
function applyTheme() {
  const st = S.boot.settings;
  const dark = st.theme === 'dark' || (st.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.dataset.palette = PALETTES.some(p => p[0] === st.palette) ? st.palette : 'sakura';
  if (st.accent_custom) { document.documentElement.dataset.custom = '1'; document.documentElement.style.setProperty('--custom', st.accent_custom); }
  else delete document.documentElement.dataset.custom;
  document.documentElement.style.setProperty('--round', st.roundness ?? 1.2);
  document.documentElement.style.setProperty('--scale', (st.font_size || 100) / 100);
  // the Study look's fonts, for the song page's lines too (one per script)
  for (const lang of Object.keys(S.boot.fonts || {})) {
    const f = lyricFont(lang, 'study');
    document.documentElement.style.setProperty('--lf-' + lang, fontStack(lang, f));
    document.documentElement.style.setProperty('--lfw-' + lang, f.weight || 400);
  }
  // the karaoke look's colours for everything outside the lyrics box (count-in dots, Studio preview); the lyrics box
  // itself carries its own look (style, font, colours), so Study and Karaoke can differ
  document.documentElement.style.setProperty('--k-fill', lk('kara_fill', 'karaoke') || '#ffd84d');
  document.documentElement.style.setProperty('--k-rest', lk('kara_rest', 'karaoke') || '#ffffff');
  document.documentElement.style.setProperty('--k-edge', lk('kara_edge', 'karaoke') || '#1b2a6b');
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => S.boot && applyTheme());

// ---------------------------------------------------------------- navigation
function go(page, params = {}) {
  if (S.vid?.full) videoFull(false);
  if (playingPage() && page !== 'song' && page !== 'sing') {
    // still playing: it goes on in the mini player (not into the Studio, which plays on its own)
    if (S.page === 'sing') takeStop();
    if (page !== 'studio' && !player().paused && S.song && !isClip(S.song)) miniOpen(); else stopPlayer();
  }
  // back to the song from the mini player: its page opens at once from what's already loaded
  S.backFrom = (page === 'song' || page === 'sing') && S.mini?.d?.song?.id === params.id ? S.mini.d : null;
  if (page === 'song' || page === 'sing') miniHide();
  if (page === 'studio') miniClose();
  if (S.page === 'studio' && page !== 'studio') studioStop();
  S.page = page; S.params = params; S.nav = (S.nav || 0) + 1;
  const sec = pageSection(page);
  showSection(sec); if (page !== 'settings') (S.lastPage ||= {})[sec] = { page, params };
  $$('.nav').forEach(n => n.classList.toggle('on', n.dataset.page === page || ((page === 'song' || page === 'sreview') && n.dataset.page === 'library') || (page === 'deck' && n.dataset.page === 'decks') || ((page === 'sing' && !params.practice) && n.dataset.page === 'karaoke') || ((page === 'studio' || page === 'ktakes') && n.dataset.page === 'kstudio') || (page === 'sing' && params.practice && n.dataset.page === 'kpractice') || (page === 'kplaylist' && n.dataset.page === 'kplaylists')));
  $('#main').scrollTop = 0;
  window.dispatchEvent(new Event('lyricards:page'));
  render();
}
function render() {
  const fn = { home: pageHome, library: pageLibrary, song: pageSong, sreview: pageSongReview, review: pageReview, decks: pageDecks, deck: pageDeck, stats: pageStats, settings: pageSettings, clipper: pageClipper, karaoke: pageKaraoke, sing: pageSing, studio: pageStudio, kqueue: pageQueue, ktakes: pageTakes, kstudio: pageStudioHome, kpractice: pagePractice, kplaylists: pagePlaylists, kplaylist: pagePlaylist }[S.page];
  fn(S.params);
}
$$('.nav').forEach(n => n.onclick = () => go(n.dataset.page));

async function refreshBadge() {
  try {
    const sum = await api('queue_counts');
    const n = sum.due + sum.new;
    const b = $('#badge-review'); b.textContent = n; b.classList.toggle('show', n > 0);
  } catch (e) { }
}

// ---------------------------------------------------------------- events from the engine
function connectEvents() {
  const es = new EventSource('/events?t=' + TOKEN);
  es.onmessage = e => {
    const m = JSON.parse(e.data);
    (S.listeners[m.type] || []).forEach(f => f(m));
    if (m.type === 'song') onSongEvent(m);
    if (m.type === 'songs' && S.page === 'library') loadSongs().then(drawSongGrid);
    if (m.type === 'songs' && S.page === 'home') pageHome();
    if (m.type === 'songs' && S.page === 'karaoke') loadSongs().then(() => S.kdraw && S.kdraw());
    if (m.type === 'decks') refreshBadge();
    if (m.type === 'lrclib' && S.song && S.song.song.id === m.id)
      toast('Synced lyrics for this song were found on LRCLIB.', '', { label: 'Have a look', run: () => lyricsSheet('lrclib') });
    if (m.type === 'dict') { const el = $('#dict-step-' + m.lang); if (el) el.textContent = m.step; if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); reloadBoot().then(() => S.page === 'settings' && pageSettings()); } }
    if (m.type === 'gpu') { const el = $('#gpu-step'); if (el) el.textContent = m.step; if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); reloadBoot().then(() => S.page === 'settings' && pageSettings()); } }
  };
  es.onerror = () => { es.close(); setTimeout(connectEvents, 2000); };
}
function onSongEvent(m) {
  if (m.status === 'working' && m.started) S.live[m.id] = m; else if (m.status !== 'working') delete S.live[m.id];
  const row = $(`.proc-row[data-id="${CSS.escape(m.id)}"]`);
  if (row) {
    const bar = $('.progress', row), step = $('.step', row);
    if (step && m.step) step.textContent = m.step;
    if (bar && m.progress != null) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    if (['ready', 'failed', 'stopped'].includes(m.status) && S.page === 'library') loadSongs().then(drawSongGrid);
  }
  const tile = $(`.song-tile[data-id="${CSS.escape(m.id)}"]`);
  if (tile) {
    const bar = $('.progress', tile), step = $('.step', tile);
    if (step && m.step) step.textContent = m.step;
    if (bar && m.progress != null) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    tickLive();
    if (['ready', 'failed', 'stopped'].includes(m.status)) loadSongs().then(() => { drawSongGrid(); if (S.page === 'karaoke' && S.kdraw) S.kdraw(); });
  }
  if (S.page === 'song' && S.params.id === m.id) {
    if (m.status === 'renamed' || m.status === 'duplicate') { go('song', { id: m.replaced_by }); return; }
    if (['ready', 'failed', 'stopped', 'translated'].includes(m.status)) { pageSong(S.params); return; }
    const st = $('#song-status');
    if (st) {
      if (m.step) $('.step', st).textContent = m.step;
      if (m.progress != null) { const bar = $('.progress', st); bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    }
  }
  if (S.page === 'song' && S.params.id && m.status === 'renamed' && S.params.id === m.id) go('song', { id: m.replaced_by });
}

// ================================================================ HOME
async function pageHome() {
  const navAt = S.nav;
  const [sum, songs] = await Promise.all([api('summary'), loadSongs()]);
  const ready = songs.filter(s => s.status === 'ready'), mine = ready.filter(s => learnLangs().includes(s.lang));
  const recent = (mine.length ? mine : ready).slice(0, 4);
  const working = songs.filter(s => ['working', 'queued'].includes(s.status));
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>${greeting()}</h1><div class="sub">${sum.streak ? `${icon('flame', 16).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-3px;color:var(--warn)"')} ${plural(sum.streak, 'day')} in a row. Keep it going!` : 'Learn a language one song at a time.'}</div></div></div>
    <div class="grid cols-2">
      <div class="add-card">
        <h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or video</div>
        <div class="muted" style="margin-top:8px">${ADD_DESC}</div>
        <div id="home-add">${addFormHtml()}</div>
        <div class="row" style="gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn tonal" id="add-batch">${icon('paste', 18)} Batch links</button><button class="btn primary" id="add-go">${icon('plus', 18)} Add</button></div>
      </div>
      <div class="card">
        <h2>Today's review</h2>
        <div class="kpis">
          <div><div class="stat-big">${sum.due}</div><div class="stat-label">cards due</div></div>
          <div><div class="stat-big">${sum.new}</div><div class="stat-label">new cards</div></div>
          <div><div class="stat-big">${sum.words}</div><div class="stat-label">words in decks</div></div>
        </div>
        <button class="btn primary big" id="start-review" ${sum.due + sum.new ? '' : 'disabled'}>${icon('cards', 20)} ${sum.due + sum.new ? 'Start review' : 'All done for today'}</button>
      </div>
    </div>
    ${working.length ? `<div class="section-title">Working on</div><div class="songs">${working.map(songTile).join('')}</div>` : ''}
    <div class="section-title">Continue</div>
    ${recent.length ? `<div class="songs">${recent.map(songTile).join('')}</div>` :
      `<div class="card empty"><div class="big">🎧</div>Your songs will show up here. Add one above to start.</div>`}
  </div>`;
  const af = bindAddForm($('#home-add'), $('#add-go'), { added: () => pageHome() });
  $('#add-batch').onclick = () => batchSheet(af.url.value, af.lang());
  $('#start-review').onclick = () => go('review');
  bindTiles();
  refreshBadge();
}

// ================================================================ LIBRARY
async function loadSongs() { S.songs = await api('songs'); S.songs.forEach(x => { if (x.live) S.live[x.id] = x.live; }); return S.songs; }
function songTile(s) {
  const busy = ['working', 'queued'].includes(s.status);
  const known = s.known != null ? Math.round(s.known * 100) : null;
  return `<div class="song-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      ${s.lang && LANG_LABEL[s.lang] && s.lang !== 'auto' ? `<span class="lang-pill" lang="${s.lang}">${LANG_LABEL[s.lang]}</span>` : ''}
      ${s.kind === 'video' ? `<span class="lang-pill" style="left:auto;right:12px">${icon('film', 13).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-2px"')} ${fmtTime(s.duration)}</span>` : ''}</div>
    <div class="meta">
      <div class="row" style="gap:6px;align-items:flex-start"><div style="flex:1;min-width:0"><div class="title notr">${nmH(s)}</div>
      <div class="artist notr">${nmH(s, 'artist')}</div></div><button class="icon-btn tile-more" data-more title="More">${icon('more', 20)}</button></div>
      ${busy ? `<div class="foot" style="flex-direction:column;align-items:stretch;gap:8px"><span class="step ellipsis">${esc(s.step || 'Waiting…')}</span>${progressBar(s)}<span class="live-time faint" data-live="${esc(s.id)}"></span></div>` :
      ['failed', 'stopped'].includes(s.status) ? `<div class="foot"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span class="ellipsis">${esc(s.error || '')}</span></div>` :
        `<div class="foot">${known != null ? `<div class="ring-wrap"><div class="ring" style="--p:${known}"></div><b>${known}</b></div><span>% of words known</span>` : ''}
         <span class="spacer"></span>${s.cards ? `<span class="tag accent">${plural(s.cards, 'card')}</span>` : ''}</div>`}
    </div></div>`;
}
function progressBar(s) {
  if (s.status === 'queued') return '<div class="progress"><div style="width:0"></div></div>';
  const l = S.live[s.id] || s.live;
  if (l && l.progress != null) return `<div class="progress"><div style="width:${l.progress * 100}%"></div></div>`;
  return '<div class="progress indet"><div></div></div>';
}
function etaWords(sec) {
  if (sec < 45) return 'less than a minute left';
  const m = Math.round(sec / 60);
  return m < 60 ? `about ${m} min left` : `about ${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min left`;
}
// elapsed time and time left, refreshed every second, so a slow step visibly keeps going
function tickLive() {
  const now = Date.now() / 1000;
  $$('[data-live]').forEach(el => {
    const l = S.live[el.dataset.live];
    if (!l || !l.started) { el.textContent = ''; return; }
    const parts = [`${fmtTime(now - l.started)} so far`];
    if (l.eta != null) parts.push(etaWords(Math.max(0, l.eta - (now - l.at))));
    else if (/Listening|Downloading/.test(l.step || '')) parts.push('working out the time left…');
    el.textContent = parts.join(' · ');
  });
}
setInterval(tickLive, 1000);
function bindTiles(root = document) {
  $$('.song-tile', root).forEach(t => {
    const song = () => S.songs.find(x => x.id === t.dataset.id) || { id: t.dataset.id };
    t.onclick = e => { if (e.target.closest('[data-more]')) { e.stopPropagation(); return tileMenu(e.target.closest('[data-more]'), song()); } go('song', { id: t.dataset.id }); };
    t.oncontextmenu = e => { e.preventDefault(); tileMenu({ x: e.clientX, y: e.clientY }, song()); };
  });
}
// the song's menu from the library: right-click a card, or its ⋯ button (the same choices as on the song's page)
function tileMenu(anchor, s) {
  const id = s.id, isSong = (s.kind || 'song') !== 'video', ready = s.status === 'ready', busy = ['working', 'queued'].includes(s.status);
  const refresh = () => loadSongs().then(drawSongGrid);
  menu(anchor, [
    { icon: 'play', label: 'Open', run: () => go('song', { id }) },
    ...(isSong && ready && s.audio ? [{ icon: 'mic', label: 'Sing it (Karaoke)', run: () => go('sing', { id }) }] : []),
    ...(!busy ? [{ icon: 'edit', label: isSong ? 'Edit title and artist' : 'Rename', run: () => editSongInfo(s, refresh) }] : []),
    ...(ready ? [{ icon: 'mic', label: isSong ? 'Transcribe again' : 'Write the subtitles from the sound again', run: () => retranscribeSheet(id) }] : []),
    ...(isSong && ready && !s.video && s.url ? [{ icon: 'film', label: 'Download the video', run: async () => { await call('add_video', { id }); toast('Downloading the video…', '', { label: 'Open', run: () => go('song', { id }) }); } }] : []),
    ...(isSong && s.url ? [{ icon: 'globe', label: 'Open the song page', run: () => api('open_url', { url: s.url }) }] : []),
    ...(isSong && s.url ? [{ icon: 'film', label: 'It\'s a video, not a song', run: () => notSongSheet(s) }] : []),
    ...(ready ? [{ icon: 'download', label: 'Copy lyrics (timed)', run: async () => { await navigator.clipboard.writeText(await api('lyrics_text', { id, timed: true })); toast('Lyrics copied.'); } }] : []),
    '-',
    ...(isSong && (s.url || s.status === 'ready') && !busy ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s, refresh) }] : []),
    { icon: 'edit', label: 'Tags…', run: () => tagsSheet(id) },
    { icon: 'trash', label: isSong ? 'Delete song' : 'Delete clip', danger: true, run: async () => {
      if (await confirmSheet(isSong ? 'Delete this song?' : 'Delete this clip?', 'Its audio and lyrics are removed. Cards you made from it stay in your decks.', 'Delete', true)) { releaseSong(id); await call('delete_song', { id }); refresh(); } } },
  ]);
}
async function pageLibrary() {
  const navAt = S.nav;
  const [, tags] = await Promise.all([loadSongs(), api('tags')]);
  S.tags = tags;
  S.libFilter = Object.assign({ lang: learnsSome() ? 'mine' : 'all', q: '', kind: 'all', tag: '', sort: 'recent', status: 'all' }, S.libFilter || {});
  if (S.libFilter.lang === 'mine' && !learnsSome()) S.libFilter.lang = 'all';
  if (S.libFilter.tag && !tags.some(t => t.name === S.libFilter.tag)) S.libFilter.tag = '';
  if (navAt !== S.nav) return;
  const f = S.libFilter;
  const attention = S.songs.filter(x => ['failed', 'stopped'].includes(x.status)).length;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Library</h1><div class="sub">${plural(S.songs.filter(x => x.kind !== 'video').length, 'song')} · ${plural(S.songs.filter(x => x.kind === 'video').length, 'clip')}</div></div>
      <div class="end"><button class="btn tonal" id="lib-clip">${icon('film', 18)} Make video clips</button><button class="btn tonal" id="lib-batch">${icon('paste', 18)} Batch links</button><button class="btn primary" id="lib-add">${icon('plus', 18)} ${addLabel()}</button></div></div>
    <div class="row wrap" style="margin:0 6px 14px">
      <div class="seg" id="lib-kind">${[['all', 'Everything'], ['song', 'Songs'], ['video', 'Videos']].map(([k, l]) => `<button data-k="${k}" class="${f.kind === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <div class="chips" id="lib-langs">${[...(learnsSome() ? ['mine'] : []), 'all', ...learnLangs(), ...allLangs().filter(c => !learnLangs().includes(c) && S.songs.some(x => x.lang === c))].map(c => `<button class="chip ${f.lang === c ? 'on' : ''} ${c !== 'mine' && c !== 'all' && !learnLangs().includes(c) ? 'faint' : ''}" data-lang="${c}">${c === 'all' ? tr('All') : c === 'mine' ? tr('My languages') : LANG_LABEL[c]}</button>`).join('')}</div>
      <div class="spacer"></div>
      <select class="input" id="lib-sort" style="width:auto">${[['recent', 'Recently opened'], ['added', 'Recently added'], ['title', 'Title'], ['artist', 'Artist'], ['known', 'Most words known'], ['unknown', 'Fewest words known']].map(([k, l]) => `<option value="${k}" ${f.sort === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <div style="width:280px;position:relative"><input class="input" id="lib-q" placeholder="Search titles, artists, tags" value="${esc(f.q)}" style="padding-left:46px">
        <span style="position:absolute;left:16px;top:13px;color:var(--text-3)">${icon('search', 20)}</span></div>
    </div>
    ${tags.length || attention ? `<div class="chips" id="lib-tags" style="margin:0 6px 20px">
      <button class="chip ${!f.tag && f.status === 'all' ? 'on' : ''}" data-tag="">All</button>
      ${attention ? `<button class="chip ${f.status === 'attention' ? 'on' : ''}" data-status="attention">${icon('ban', 14)} Needs attention (${attention})</button>` : ''}
      ${tags.map(t => `<button class="chip ${f.tag === t.name ? 'on' : ''}" data-tag="${esc(t.name)}" title="${t.playlist ? 'Playlist' : 'Tag'}">${t.playlist ? icon('folder', 14) : '#'} ${esc(t.name)} <span class="faint">${t.count}</span></button>`).join('')}
</div>` : ''}
    <div id="lib-proc"></div><div id="song-grid"></div></div>`;
  bindChips($('#main'), '#lib-langs .chip', b => { f.lang = b.dataset.lang; drawSongGrid(); });
  $('#lib-q').oninput = e => { f.q = e.target.value; drawSongGrid(); };
  $('#lib-sort').onchange = e => { f.sort = e.target.value; drawSongGrid(); };
  $$('#lib-tags .chip[data-tag], #lib-tags .chip[data-status]').forEach(b => b.onclick = () => {
    if (b.dataset.status) { f.status = f.status === 'attention' ? 'all' : 'attention'; f.tag = ''; }
    else { f.tag = f.tag === b.dataset.tag ? '' : b.dataset.tag; f.status = 'all'; }
    pageLibrary();
  });
  // right-click a tag: rename or remove it
  $$('#lib-tags .chip[data-tag]').forEach(b => { if (!b.dataset.tag) return; b.oncontextmenu = e => {
    e.preventDefault();
    const name = b.dataset.tag;
    menu({ x: e.clientX, y: e.clientY }, [
      { icon: 'edit', label: tr('Rename…'), run: () => renameTagSheet(name) },
      { icon: 'trash', label: tr('Remove the tag'), danger: true, run: async () => {
        if (!(await confirmSheet(tr('Remove “{n}”?').replace('{n}', name), tr('It only comes off the songs; the songs stay.'), tr('Remove'), true))) return;
        await call('rename_tag', { old: name, new: '' }); if (S.libFilter.tag === name) S.libFilter.tag = ''; pageLibrary(); } },
    ]);
  }; b.title = (b.title ? b.title + ' · ' : '') + tr('Right-click to rename or remove'); });
  $('#lib-add').onclick = addSongSheet;
  $('#lib-batch').onclick = () => batchSheet();
  $('#lib-clip').onclick = () => go('clipper');
  $$('#lib-kind button').forEach(b => b.onclick = () => { f.kind = b.dataset.k; $$('#lib-kind button').forEach(x => x.classList.toggle('on', x === b)); drawSongGrid(); });
  drawSongGrid();
}
// songs and clips being made, whatever the filters: one compact row each, with the step and its progress
function drawProcessing() {
  const box = $('#lib-proc'); if (!box) return;
  const work = S.songs.filter(s => ['working', 'queued'].includes(s.status));
  box.innerHTML = work.length ? `<div class="card proc-card"><div class="row">${icon('sync', 18)}<b>${tr('Processing')}</b><span class="faint">${work.length}</span></div>
    ${work.map(s => `<div class="proc-row" data-id="${esc(s.id)}">
      <div class="proc-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon(s.kind === 'video' ? 'film' : 'music', 18)}</div>
      <div style="flex:1;min-width:0"><div class="row" style="gap:8px"><b class="notr ellipsis">${nmH(s)}</b><span class="spacer"></span><span class="live-time faint" data-live="${esc(s.id)}"></span></div>
        <div class="faint step ellipsis">${esc(s.step || (s.status === 'queued' ? 'Waiting…' : ''))}</div>${progressBar(s)}</div>
      <button class="icon-btn" data-stop title="${tr('Stop')}">${icon('close', 18)}</button></div>`).join('')}</div>` : '';
  $$('.proc-row', box).forEach(r => r.onclick = async e => {
    if (e.target.closest('[data-stop]')) { e.stopPropagation(); await call('cancel', { id: r.dataset.id }); loadSongs().then(drawSongGrid); return; }
    go('song', { id: r.dataset.id });
  });
  tickLive();
}
function drawSongGrid() {
  drawProcessing();
  const g = $('#song-grid');
  if (!g) return;
  const f = S.libFilter || { lang: 'all', q: '' };
  const q = (f.q || '').toLowerCase();
  let list = S.songs.filter(s => (f.lang === 'all' || s.lang === f.lang || (f.lang === 'mine' && learnLangs().includes(s.lang))) && (!f.kind || f.kind === 'all' || (s.kind || 'song') === f.kind)
    && (!f.tag || (s.tags || []).includes(f.tag)) && (f.status !== 'attention' || ['failed', 'stopped'].includes(s.status))
    && (!q || [nmAll(s), s.source_title, ...(s.tags || [])].join(' ').toLowerCase().includes(q)));
  const by = { title: (a, b) => nm(a).localeCompare(nm(b)), artist: (a, b) => nm(a, 'artist').localeCompare(nm(b, 'artist')) || nm(a).localeCompare(nm(b)),
    added: (a, b) => (b.created || 0) - (a.created || 0), known: (a, b) => (b.known ?? -1) - (a.known ?? -1), unknown: (a, b) => (a.known ?? 2) - (b.known ?? 2) }[f.sort];
  if (by) list = [...list].sort(by);
  g.innerHTML = list.length ? `<div class="songs">${list.map(songTile).join('')}</div>` :
    `<div class="card empty"><div class="big">🎵</div>${S.songs.length ? 'No songs match.' : 'No songs yet. Add one with its link, or paste several with Batch links.'}</div>`;
  bindTiles(g);
}
// the "Add a song or video" form, shared by the Home card and the Library sheet
const ADD_DESC = 'Paste the link (YouTube, YouTube Music, SoundCloud, Bilibili, Niconico…). A playlist link opens Batch links.';
function addFormHtml() {
  return `<div class="stack af" style="margin-top:16px"><input class="input af-url" placeholder="https://…" autocomplete="off">
    <div class="field"><label>What is it?</label><div class="seg af-kind">${[['detect', 'Find out'], ['song', 'Song'], ['video', 'Video']].map(([k, l]) => `<button data-k="${k}">${l}</button>`).join('')}</div>
      <div class="faint af-d" style="font-size:13px;margin-top:6px"></div></div>
    <div class="field af-lang"><label>Language</label>${langChips(newSongLang(), true, 'sl')}</div>
    <div class="af-ask"></div></div>`;
}
// root: the element holding addFormHtml(); goBtn: the Add button; leave(): called before going elsewhere; added(r): after a song is added
function bindAddForm(root, goBtn, { leave = () => {}, added = () => {}, extra = {} } = {}) {
  let lang = newSongLang(), kind = 'detect';
  const q = sel => $(sel, root), url_ = q('.af-url');
  const desc = { detect: 'Checks the link first. If it looks like a regular video, you can choose what to do with it', song: 'Downloads it and writes down the lyrics', video: 'Opens Make video clips: you mark the parts you want, and each becomes a clip to study' };
  const setKind = k => { kind = k; $$('.af-kind button', root).forEach(x => x.classList.toggle('on', x.dataset.k === k)); q('.af-d').textContent = desc[k]; q('.af-lang').style.display = k === 'video' ? 'none' : ''; q('.af-ask').innerHTML = ''; };
  $$('.af-kind button', root).forEach(b => b.onclick = () => setKind(b.dataset.k));
  setKind(kind);
  bindChips(root, '.sl .chip', b => lang = b.dataset.lang);
  const asSong = async url => {
    const r = await call('add_song', { url, lang, ...extra }); if (!r) return;
    if (r.existing) toast('This song is already in your library.', '', { label: 'Open', run: () => go('song', { id: r.id }) });
    else toast('Added. It will be ready in a few minutes.', '', { label: 'Open', run: () => go('song', { id: r.id }) });
    url_.value = ''; q('.af-ask').innerHTML = '';
    added(r);
  };
  const run = async () => {
    const url = url_.value.trim(); if (!url) return url_.focus();
    if (/[?&]list=(?!RD|UL|LL|WL)/.test(url) || /\/(playlist|sets|album)\b/.test(url) || /\s/.test(url)) { url_.value = ''; leave(); return batchSheet(url, lang); }
    if (kind === 'video') { leave(); return openAsVideo(url); }
    if (kind === 'song') return asSong(url);
    const label = goBtn.innerHTML; goBtn.disabled = true; goBtn.textContent = 'Checking…';
    let it;
    try { it = (await api('check_links', { text: url })).items[0]; } catch (e) { it = { kind: 'error', error: e.message }; }
    goBtn.disabled = false; goBtn.innerHTML = label;
    if (it.kind === 'error') { q('.af-ask').innerHTML = `<div class="ask-box bad">${esc(it.error)}</div>`; return; }
    if (it.kind === 'playlist') { leave(); return batchSheet(url, lang); }
    if (it.in_library || it.music !== false) return asSong(url);
    q('.af-ask').innerHTML = `<div class="ask-box"><b>This looks like a regular video, not a song</b>${it.category ? ` <span class="faint">(${esc(it.category)})</span>` : ''}
      <div class="muted" style="margin:6px 0 12px">Videos become study clips: you mark the parts you want to keep.</div>
      <div class="row" style="gap:8px;justify-content:flex-end"><button class="btn af-song">It's a song</button><button class="btn primary af-video">${icon('film', 16)} Make clips</button></div></div>`;
    q('.af-song').onclick = () => asSong(url);
    q('.af-video').onclick = () => { leave(); openAsVideo(url); };
  };
  goBtn.onclick = run;
  url_.onkeydown = e => { if (e.key === 'Enter') run(); };
  return { url: url_, lang: () => lang };
}
function addSongSheet() {
  const s = sheet(`<h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or video</div><p class="muted" style="margin-top:8px">${ADD_DESC}</p>
    ${addFormHtml()}
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="go">Add</button></div>`);
  bindAddForm(s.el, $('#go', s.el), { leave: () => s.close(), added: () => { s.close(); loadSongs().then(drawSongGrid); } });
  $('.af-url', s.el).focus();
}
async function openAsVideo(url) {
  const r = await call('source_open', { kind: 'link', ref: url });
  if (r?.id) go('clipper', { source: r.id });
}
function notSongSheet(s) {
  const sh = sheet(`<h2>It's a video, not a song</h2><p class="muted">Opens it in Make video clips, where you mark the parts you want and each becomes a clip to study.</p>
    <label class="row" style="gap:8px;margin-top:12px"><input type="checkbox" id="ns-del" checked> Remove it from the songs in the library</label>
    <div class="faint" style="font-size:13px;margin-top:4px">Cards you made from it stay in your decks.</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ns-go">${icon('film', 16)} Make clips</button></div>`);
  $('#ns-go', sh.el).onclick = async () => {
    const del = $('#ns-del', sh.el).checked; sh.close();
    if (del) { releaseSong(s.id); await call('delete_song', { id: s.id }); }
    openAsVideo(s.url);
  };
}
function batchSheet(text = '', lang = 'auto') {
  const s = sheet(`<h2>Batch links</h2><p class="muted">Paste song or playlist links — one per line, or any text that has links in it. They're checked before anything is added.</p>
    <div class="stack" style="margin-top:16px"><textarea class="input" id="bt" style="min-height:180px" placeholder="https://youtu.be/…&#10;https://www.youtube.com/playlist?list=…">${esc(text)}</textarea>
    <div class="field"><label>Language</label>${langChips(lang, true, 'bl')}</div></div>
    <div id="bres"></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn tonal" id="bcheck">${icon('search', 18)} Check links</button><button class="btn primary" id="badd" disabled>Add</button></div>`, { wide: true });
  bindChips(s.el, '.bl .chip', b => lang = b.dataset.lang);
  let res = null;
  const picked = () => {
    const out = []; let col = null;
    (res?.items || []).forEach((it, i) => {
      if (it.kind === 'song') { if ($(`#bi-${i}`, s.el)?.classList.contains('on')) out.push({ url: it.url }); }
      else if (it.kind === 'playlist') {
        const mode = $(`#bm-${i} .on`, s.el)?.dataset.m || 'all';
        if (mode === 'one' && it.single) out.push({ url: it.single.url });
        else it.entries.forEach((e, k) => { if ($(`#be-${i}-${k}`, s.el)?.classList.contains('on')) out.push({ url: e.url, col: i }); else if (e.in_library && !e.unavailable) out.push({ url: e.url, col: i, have: true }); });
      }
    });
    return out;
  };
  const count = () => { const n = picked().filter(o => !o.have).length; const b = $('#badd', s.el); b.disabled = !n; b.textContent = n ? `Add ${plural(n, 'song')}` : 'Add'; };
  const row = (id, e, extra = '') => {
    const bad = e.unavailable || e.repeat, vid = e.music === false && !e.in_library;
    const state = e.unavailable ? '<span class="tag bad">Unavailable</span>' : e.in_library ? '<span class="tag good">In your library</span>' : e.repeat ? '<span class="tag">Listed twice</span>' : vid ? `<span class="tag" title="Looks like a regular video, not a song. Tick it to add it as a song anyway, or open it with Make video clips">${icon('film', 12)} Video</span>` : '';
    return `<div class="list-row ${bad ? '' : 'click'}" data-row="${id}"><span class="check ${!bad && !e.in_library && !vid ? 'on' : ''}" id="${id}" ${bad ? 'style="opacity:.3"' : ''}>${icon('check', 14)}</span>
      <div style="flex:1;min-width:0"><div class="ellipsis"><b>${esc(e.title || e.url)}</b></div><div class="faint ellipsis">${[esc(e.artist || ''), e.duration ? fmtTime(e.duration) : ''].filter(Boolean).join(' · ')}${extra}</div></div>${state}</div>`;
  };
  const draw = () => {
    const items = res.items;
    const songs = items.filter(x => x.kind === 'song').length, lists = items.filter(x => x.kind === 'playlist'), bad = items.filter(x => x.kind === 'error');
    $('#bres', s.el).innerHTML = `<div class="muted" style="margin:16px 4px 6px">${[songs && plural(songs, 'song'), lists.length && plural(lists.length, 'playlist'), bad.length && `${bad.length} not working`].filter(Boolean).join(' · ')}</div>
      ${items.some(x => x.kind === 'song' && x.music === false && !x.in_library) ? `<div class="faint" style="font-size:13px;margin:0 4px 8px">Links that look like regular videos are left unticked. Add those with Make video clips, or tick them to add them as songs.</div>` : ''}
      <div class="card" style="max-height:34vh;overflow:auto;padding:6px 14px">${items.map((it, i) => it.kind === 'error' ?
        `<div class="list-row"><span class="tag bad">Won't work</span><div style="flex:1;min-width:0"><div class="ellipsis">${esc(it.url)}</div><div class="faint">${esc(it.error)}</div></div></div>` :
        it.kind === 'song' ? row(`bi-${i}`, it) :
        `<div style="padding:12px 6px 4px"><div class="row">${icon('folder', 18)}<b class="ellipsis" style="flex:1">${esc(it.title)}</b><span class="faint">${plural(it.entries.length, 'song')}</span></div>
          ${it.single ? `<div class="seg" id="bm-${i}" style="margin:10px 0"><button data-m="one">Just this video</button><button data-m="all" class="on">Whole playlist</button></div>` : ''}
          <div class="row" style="margin:8px 0"><label class="row faint" style="gap:8px"><input type="checkbox" id="bc-${i}" checked> Keep together as a collection named</label>
            <input class="input" id="bn-${i}" value="${esc(it.title)}" style="flex:1;padding:8px 14px"></div>
          <div id="bl-${i}">${it.entries.map((e, k) => row(`be-${i}-${k}`, e)).join('')}</div></div>`).join('')}</div>`;
    $$('[data-row]', s.el).forEach(r => { if (r.classList.contains('click')) r.onclick = () => { $('#' + r.dataset.row, s.el).classList.toggle('on'); count(); }; });
    $$('[id^="bm-"] button', s.el).forEach(b => b.onclick = () => {
      $$('button', b.parentNode).forEach(x => x.classList.toggle('on', x === b));
      $('#bl-' + b.parentNode.id.slice(3), s.el).style.display = b.dataset.m === 'one' ? 'none' : ''; count();
    });
    count();
  };
  $('#bcheck', s.el).onclick = async () => {
    const t = $('#bt', s.el).value; if (!t.trim()) return;
    const b = $('#bcheck', s.el); b.disabled = true; b.innerHTML = `${icon('search', 18)} Checking…`;
    $('#bres', s.el).innerHTML = `<div class="muted" style="margin:16px 4px">Looking up the links — playlists can take a little while.</div>`;
    try { res = await api('check_links', { text: t }); draw(); } catch (e) { $('#bres', s.el).innerHTML = `<div class="muted" style="margin:16px 4px;color:var(--bad)">${esc(e.message)}</div>`; }
    b.disabled = false; b.innerHTML = `${icon('search', 18)} Check again`;
  };
  $('#badd', s.el).onclick = async () => {
    const out = picked(); if (!out.some(o => !o.have)) return;
    let added = 0, existing = 0;
    const groups = {};
    out.forEach(o => (groups[o.col ?? ''] = groups[o.col ?? ''] || []).push(o.url));
    for (const [col, urls] of Object.entries(groups)) {
      const it = col !== '' ? res.items[+col] : null;
      const named = it && $(`#bc-${col}`, s.el)?.checked ? $(`#bn-${col}`, s.el).value.trim() : '';
      const r = await call('add_batch', { urls, lang, collection: named, collection_url: it ? it.url : '' });
      if (!r) return;
      added += r.added; existing += r.existing;
    }
    s.close();
    toast(`${plural(added, 'song')} added to the queue${existing ? ` · ${existing} already in your library` : ''}.`);
    go('library');
  };
  if (text.trim()) $('#bcheck', s.el).click(); else $('#bt', s.el).focus();
}
function tagsSheet(id) {
  const song = S.songs.find(x => x.id === id) || S.song?.song || {};
  let tags = [...(song.tags || [])];
  const s = sheet(`<h2>Tags</h2><p class="muted">Group songs any way you like — an album, a drama, a playlist, "to study this week"…</p>
    <div class="chips" id="tg" style="margin:16px 0"></div>
    <div class="row"><input class="input" id="tn" placeholder="New tag" autocomplete="off">
    <button class="btn tonal" id="ta">${icon('plus', 18)} Add</button></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ts">Save</button></div>`);
  const draw = () => { $('#tg', s.el).innerHTML = tags.length ? tags.map((t, i) => `<button class="chip on" data-i="${i}">${esc(t)} ${icon('close', 12)}</button>`).join('') : '<span class="faint">No tags yet.</span>';
    $$('#tg .chip', s.el).forEach(b => b.onclick = () => { tags.splice(+b.dataset.i, 1); draw(); }); };
  const add = () => { const v = $('#tn', s.el).value.trim(); if (v && !tags.includes(v)) tags.push(v); $('#tn', s.el).value = ''; draw(); };
  $('#ta', s.el).onclick = add; $('#tn', s.el).onkeydown = e => { if (e.key === 'Enter' && !$('.tag-sug .on')) add(); };
  tagSuggest($('#tn', s.el), v => { $('#tn', s.el).value = v; add(); }, () => tags, gone => { tags = tags.filter(t => t !== gone); draw(); });
  $('#ts', s.el).onclick = async () => {
    add(); await call('set_tags', { id, tags }); s.close(); toast('Tags saved.');
    await loadSongs();
    if (S.page === 'library') pageLibrary();  // the tag chips and their counts at the top
    else if (S.page === 'karaoke' && S.kdraw) S.kdraw();
    if (S.song?.song?.id === id) S.song.song.tags = tags;
  };
  draw(); api('tags').then(t => S.tags = t);
}
function renameTagSheet(name) {
  const s = sheet(`<h2>Rename or remove "${esc(name)}"</h2><p class="muted">Removing it only takes the tag off the songs — the songs stay.</p>
    <input class="input" id="rn" value="${esc(name)}" style="margin-top:16px">
    <div class="actions"><button class="btn danger" id="rd">Remove tag</button><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="rs">Rename</button></div>`);
  $('#rs', s.el).onclick = async () => { const v = $('#rn', s.el).value.trim(); if (!v) return; await call('rename_tag', { old: name, new: v }); S.libFilter.tag = v; s.close(); pageLibrary(); };
  $('#rd', s.el).onclick = async () => { await call('rename_tag', { old: name, new: '' }); S.libFilter.tag = ''; s.close(); pageLibrary(); };
}

// ================================================================ SONG
const player = () => $('#player');
const voiceEl = () => $('#voice');
function stopPlayer() { const p = player(); p.pause(); S.loopLine = null; savePosition(true); }
// lets go of a song's files (Windows keeps a playing file locked): before it's deleted or started over
function releaseSong(id) {
  savePosition(true);
  const mine = !player().dataset.song || player().dataset.song === id;
  for (const el of [...(mine ? [player(), voiceEl()] : []), $('#vv')]) {
    if (!el) continue;
    el.pause(); el.removeAttribute('src'); el.load(); delete el.dataset.key; delete el.dataset.src; delete el.dataset.song;
  }
  if (mine) miniClose();
}
// ---------- the song's sound ----------
// A song plays from #player: its original sound, or once the karaoke version exists, the music without the voice,
// with the voice alone on #voice following it. The voice's volume makes it the original song (Video, Audio) or
// the karaoke (the guide vocal level), so switching between them never stops the song. A song's video plays muted
// and follows #player too.
const isClip = d => (d?.song?.kind || 'song') === 'video';
const songClock = () => (S.song && !isClip(S.song) && playingPage()) ? player() : ($('#vv') || player());
function loadSong(d, scrollFn) {
  const p = player(), vo = voiceEl();
  const st = (d.karaoke_view && d.stems_key) || d.stems;
  const music = st ? st.music : d.audio, voice = st ? st.voice : '';
  const key = `${d.song.id}|${music}`;
  if (p.dataset.key === key) {  // same music: only the voice may have changed (the natural one in another key)
    if (voice && vo.dataset.src !== voice) { vo.src = media(voice); vo.dataset.src = voice; }
    applyMix(); return false;
  }
  const same = p.dataset.song === d.song.id, w = same && p._want;  // _want: a reload still on its way
  const t = w ? w.t : same && !isNaN(p.currentTime) ? p.currentTime : null, playing = w ? w.playing : same && !p.paused;
  p.src = media(music); p.dataset.song = d.song.id; p.dataset.key = key;
  p._want = t == null ? null : { t, playing };
  if (voice) { vo.src = media(voice); vo.dataset.src = voice; } else { vo.pause(); vo.removeAttribute('src'); vo.load(); delete vo.dataset.src; }
  if (t == null) { p.playbackRate = langSpeed(d.song.lang); p.preservesPitch = true; S.player_speed = p.playbackRate; resumeAt(p, d, scrollFn); }
  else p.addEventListener('loadedmetadata', () => {
    if (p.dataset.key !== key) return;
    p._want = null; p.currentTime = t; if (playing) p.play().catch(() => { });
  }, { once: true });
  applyMix();
  return true;
}
// Karaoke: how much of the singer's voice to keep (0 = none), to help while learning a song
function guideCtl(d) {
  const g = Math.round((S.boot.settings.guide_vocal ?? 0) * 100);
  return `<span class="guide-ctl" ${d.karaoke_view ? '' : 'hidden'} title="How much of the singer's voice to keep in Karaoke">${icon('mic', 15)}<span class="faint">Guide vocal</span><input type="range" class="guide-range" min="0" max="100" step="5" value="${g}"><span class="mono faint guide-v">${g}%</span></span>`;
}
// Karaoke key: −6 to +6 semitones, each made once and kept
const keyText = k => k > 0 ? `+${k}` : `${k}`;
function keyCtl(d) {
  const k = d.karaoke?.key || 0;
  return `<span class="key-ctl" ${d.karaoke_view ? '' : 'hidden'} title="Sing higher or lower: changes the key of the music and the guide vocal"><span class="faint">Key</span><button class="icon-btn small key-dn" ${k <= -6 ? 'disabled' : ''}>−</button><span class="mono key-v">${keyText(k)}</span><button class="icon-btn small key-up" ${k >= 6 ? 'disabled' : ''}>+</button></span>`;
}
function showKey(k, busy) {
  $$('.key-v').forEach(x => { x.textContent = keyText(k); x.classList.toggle('busy', !!busy); });
  $$('.key-dn').forEach(x => x.disabled = k <= -6); $$('.key-up').forEach(x => x.disabled = k >= 6);
}
async function refreshStems(id) {
  if (S.song?.song?.id !== id) return;
  try {
    const d = await api('song', { id });
    if (S.song?.song?.id !== id) return;
    S.song.stems = d.stems; S.song.stems_key = d.stems_key; S.song.karaoke = d.karaoke;
    showKey(d.karaoke?.key || 0); loadSong(S.song);
  } catch (e) { toast(e.message, 'bad'); }
}
let keyT;
function bindKey() {
  const step = n => () => {
    const d = S.song, id = d.song.id, k = Math.max(-6, Math.min(6, (d.karaoke?.key || 0) + n));
    d.karaoke.key = k; showKey(k, true);
    clearTimeout(keyT); keyT = setTimeout(() => sendKey(id, k), 400);  // a few clicks in a row: only the last key is made
  };
  const sendKey = async (id, k) => {
    try {
      const r = await api('set_key', { id, semi: k });
      if (r.ready) refreshStems(id);
    } catch (e) { toast(e.message, 'bad'); showKey(k); }
  };
  $$('.key-dn').forEach(b => b.onclick = step(-1)); $$('.key-up').forEach(b => b.onclick = step(1));
}
S.listeners.key = [m => {
  if (m.error) toast(m.error, 'bad');
  if (S.song?.song?.id === m.id) refreshStems(m.id);
}];
let guideT;
function bindGuide() {
  $$('.guide-range').forEach(r => r.oninput = () => {
    S.boot.settings.guide_vocal = +r.value / 100; applyMix();
    $$('.guide-range').forEach(x => { x.value = r.value; fillRange(x); }); $$('.guide-v').forEach(x => x.textContent = r.value + '%');
    clearTimeout(guideT); guideT = setTimeout(() => api('settings_update', { values: { guide_vocal: S.boot.settings.guide_vocal } }), 400);
  });
}
function applyMix() {
  const vo = voiceEl(), st = S.boot.settings, kara = !!S.song?.karaoke_view;
  const music = kara ? Math.max(0, Math.min(1, +(st.music_vol ?? 1))) : 1;
  player().volume = music;
  // the guide vocal follows the music's volume, so the Music slider is the song's overall level
  vo.volume = kara ? Math.max(0, Math.min(1, +(S.guideOverride ?? st.guide_vocal ?? 0))) * music : 1;
}
// the voice and the video keep up with the music
function followSound() {
  requestAnimationFrame(followSound);
  if (typeof S === 'undefined' || !S.boot) return;
  const p = player(), vo = voiceEl();
  if (vo.getAttribute('src')) {
    if (p.paused !== vo.paused) p.paused ? vo.pause() : vo.play().catch(() => { });
    if (vo.playbackRate !== p.playbackRate) vo.playbackRate = p.playbackRate;
    if (!p.seeking && Math.abs(vo.currentTime - p.currentTime) > (p.paused ? 0.02 : 0.08)) vo.currentTime = p.currentTime;
  }
  const vv = $('#vv');
  if (vv && playingPage() && S.song && !isClip(S.song) && p.dataset.song === S.song.song.id) {
    vv.muted = true;
    if (vv.playbackRate !== p.playbackRate) vv.playbackRate = p.playbackRate;
    if (p.paused && !vv.paused) vv.pause();
    if (!p.paused && vv.paused && vv.readyState >= 2) vv.play().catch(() => { });
    const dt = vv.currentTime - p.currentTime;
    if (!vv.seeking && Math.abs(dt) > (p.paused ? 0.04 : 0.25)) vv.currentTime = p.currentTime;
  }
}
requestAnimationFrame(followSound);
// remembers where you were in a song or clip (saved every few seconds, on pause and when leaving)
function savePosition(now) {
  const vvClock = $('#vv') && S.song && isClip(S.song);
  const el = vvClock ? $('#vv') : (player().dataset.song && player());
  const id = vvClock ? S.song?.song.id : player().dataset.song;
  if (!el || !id || isNaN(el.currentTime)) return;
  const t = el.currentTime;
  if (!now && S.lastSaved && S.lastSaved.id === id && Math.abs(S.lastSaved.t - t) < 4) return;
  S.lastSaved = { id, t };
  api('save_position', { id, t }).catch(() => { });
  if (S.song && S.song.song.id === id) S.song.song.position = t;
}
// where to pick up: the saved spot, unless it's in the last few seconds (then from the start)
function resumeAt(el, d, scrollFn) {
  const pos = d.song.position;
  const apply = () => {
    const dur = el.duration || d.song.duration || 0;
    if (pos > 2 && (!dur || pos < dur - 3)) {
      el.currentTime = pos;
      scrollFn && setTimeout(scrollFn, 50);
      toast(`Picked up where you left off (${fmtTime(pos)}).`, '', { label: 'From the start', run: () => { el.currentTime = 0; scrollFn && scrollFn(); } });
    }
  };
  if (el.readyState >= 1) apply(); else el.addEventListener('loadedmetadata', apply, { once: true });
}
window.addEventListener('beforeunload', () => savePosition(true));
async function pageSong({ id, preload }) {
  const navAt = S.nav;
  let data = preload && preload.song?.id === id ? preload : S.backFrom?.song?.id === id ? S.backFrom : null;
  S.backFrom = null;
  if (!data) try { data = await api('song', { id }); } catch (e) { toast(e.message, 'bad'); return go('library'); }
  if (navAt !== S.nav) return;
  S.song = data;
  if (data.song.kind === 'video') return pageVideo(data);
  if (data.video && (data.karaoke_view || (data.song.view || S.boot.settings.song_view || 'video') === 'video')) return pageVideo(data);
  const s = data.song, st = S.boot.settings;
  const busy = ['working', 'queued'].includes(s.status);
  if (s.live) S.live[s.id] = s.live;
  const langKnown = !!LANG_NAME[s.lang];
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="song-head">
      <button class="icon-btn" id="back" style="align-self:flex-start;margin-top:-20px">${icon('back')}</button>
      <div class="art" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
      <div style="min-width:0;flex:1">
        <div class="row" style="margin-bottom:10px">
          <button class="chip" id="lang-btn" lang="${s.lang}">${langKnown ? LANG_LABEL[s.lang] : 'Pick the language'}</button>
          ${s.lyrics_source ? `<span class="tag">${esc(s.lyrics_source)}</span>` : ''}
          ${data.lines.length ? trChip(data) : ''}
          ${s.known != null ? `<span class="tag good">${Math.round(s.known * 100)}% of words known</span>` : ''}
        </div>
        <h1 id="song-title" class="notr">${nmH(s)}</h1>
        <div class="artist notr" id="song-artist">${nmH(s, 'artist')}</div>
      </div>
      <div class="stack" style="align-items:flex-end;gap:10px">
      <div id="vdl-box">${data.vdl ? vdlBar(data.vdl) : ''}</div>
      <div id="kara-box">${data.karaoke?.busy ? karaBar(data.karaoke.busy) : ''}</div>
      <div class="row">
        ${s.status === 'ready' && s.audio ? viewSwitch(data.karaoke_view ? 'karaoke' : 'audio', data) : ''}
        <button class="btn tonal" id="lyrics-btn" ${!s.audio && !data.lines.length ? 'disabled' : ''}>${icon('edit', 18)} Lyrics</button>
        <button class="icon-btn" id="song-more">${icon('more')}</button>
      </div></div>
    </div>
    ${busy ? `<div class="status-bar" id="song-status"><div class="row"><b class="step">${esc(s.step || 'Waiting…')}</b><span class="spacer"></span><span class="live-time muted" data-live="${esc(s.id)}"></span><button class="btn small" id="cancel">Stop</button></div><div style="margin-top:14px">${progressBar(s)}</div>
      <div class="hint" style="margin-top:16px">The first song takes longer: the speech model (about 1.6 GB) downloads once. You can keep using the app meanwhile.</div></div>` : ''}
    ${['failed', 'stopped'].includes(s.status) ? `<div class="status-bar"><div class="row"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span>${esc(s.error)}</span><span class="spacer"></span>
      <button class="btn small" id="retry">Try again</button><button class="btn small tonal" id="paste-instead">Paste lyrics</button></div></div>` : ''}
    ${data.lines.length ? `<div class="song-body">
      <div>
        <div class="card lyrics ${topOn(s.lang) ? '' : 'no-ruby'}" id="lyrics" lang="${s.lang}"></div>
        ${data.audio ? `<div class="player-wrap"><div class="kara-ctl-row" ${data.karaoke_view ? '' : 'hidden'}>${guideCtl(data)}${keyCtl(data)}</div><div class="player">
          <button class="icon-btn filled" id="pp">${icon('play', 26)}</button>
          <span class="time" id="ptime">0:00 / ${fmtTime(s.duration)}</span>
          <input type="range" id="seek" min="0" max="1000" value="0">
          <button class="chip speed" id="speed">1×</button>
          <button class="icon-btn" id="loop" title="Repeat the current line">${icon('loop')}</button>
          ${hasRuby(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ruby') ? 'on' : ''}" id="ruby" title="${s.lang === 'zh' ? 'Pinyin' : 'Furigana'} above the words">${rubyGlyph(s.lang)}</button>` : ''}
          ${syncCtl()}
          ${hasRo(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ro') ? 'on' : ''}" id="roman" title="${s.lang === 'ko' ? 'Romanization above the words' : 'Rōmaji'}"><span style="font-weight:700;font-size:13px">Aa</span></button>` : ''}
        </div></div>` : ''}
      </div>
      <div class="side"><div class="card" id="words-card"></div></div>
    </div>` : (!busy && !['failed', 'stopped'].includes(s.status) ? `<div class="card empty"><div class="big">📝</div>No lyrics yet.<div style="margin-top:16px"><button class="btn primary" id="add-lyrics">Add lyrics</button></div></div>` : '')}
  </div>`;
  $('#back').onclick = () => history.length && S.prevPage ? go(S.prevPage) : go('library');
  $('#lang-btn').onclick = e => menu(e.currentTarget, S.boot.languages.map(l => ({ label: `${l.native} — ${l.name}`, run: async () => { await call('set_language', { id, lang: l.code }); pageSong({ id }); } })));
  $('#lyrics-btn').onclick = () => lyricsSheet();
  bindVdl(); bindKara();
  $('#song-more').onclick = e => menu(e.currentTarget, [
    { icon: 'edit', label: 'Edit title and artist', run: editSongInfo },
    ...(LANG_NAME[s.lang] ? [{ icon: 'eye', label: 'Review the song: meaning, key lines and words', run: () => go('sreview', { id }) }] : []),
    { icon: 'sparkle', label: 'Analyze the words again', run: () => reanalyze(id) },
    { icon: 'mic', label: 'Transcribe again', run: () => retranscribeSheet(id) },
    ...(!data.video && s.url && s.status === 'ready' ? [{ icon: 'film', label: 'Download the video', run: async () => { await call('add_video', { id }); const b = $('#vdl-box'); if (b) { b.innerHTML = vdlBar({ progress: 0 }); bindVdl(); } } }] : []),
    ...(s.audio && s.status === 'ready' ? [{ icon: 'mic', label: 'Sing it (Karaoke)', run: () => go('sing', { id }) }] : []),
    { icon: 'globe', label: 'Open the song page', run: () => api('open_url', { url: s.url }) },
    ...(s.url ? [{ icon: 'film', label: 'It\'s a video, not a song', run: () => notSongSheet(s) }] : []),
    { icon: 'download', label: 'Copy lyrics (timed)', run: async () => { await navigator.clipboard.writeText(await api('lyrics_text', { id, timed: true })); toast('Lyrics copied.'); } },
    '-',
    ...(s.status === 'ready' ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s) }] : []),
    { icon: 'edit', label: 'Tags…', run: () => tagsSheet(id) },
    { icon: 'trash', label: 'Delete song', danger: true, run: async () => { if (await confirmSheet('Delete this song?', 'Its audio and lyrics are removed. Cards you made from it stay in your decks.', 'Delete', true)) { releaseSong(id); await call('delete_song', { id }); go('library'); } } },
  ]);
  if ($('#cancel')) $('#cancel').onclick = async () => { $('#cancel').disabled = true; $('#cancel').textContent = 'Stopping…'; await call('cancel', { id }); pageSong({ id }); };
  if ($('#retry')) $('#retry').onclick = () => { call('retry_song', { id }); pageSong({ id }); };
  if ($('#paste-instead')) $('#paste-instead').onclick = () => lyricsSheet('paste');
  if ($('#add-lyrics')) $('#add-lyrics').onclick = () => lyricsSheet('paste');
  bindTrChip(data);
  bindViewSwitch(id);
  if (!data.lines.length) return;
  drawLyrics();
  drawWords();
  if (data.audio) setupPlayer(data);
}
function wordClass(k) {
  const w = S.song.wordMap?.[k];
  if (!w) return '';
  return w.status === 'deck' ? 'deck' : w.picked ? 'pick' : w.status === 'new' ? 'new' : '';
}
function segHtml(sg, lang) {
  const text = roOnTop(lang) && sg.ro && sg.t.trim() ? `<ruby>${esc(sg.t)}<rt>${esc(sg.ro)}</rt></ruby>` : sg.rb ? `<ruby>${sg.rb.map(([t, r]) => r ? `${esc(t)}<rt>${esc(r)}</rt>` : `${esc(t)}<rt></rt>`).join('')}</ruby>` : esc(sg.t);
  if (!sg.w || !sg.w.length) return text;
  const k = sg.w[0].k;
  return `<span class="seg-w ${sg.w.map(w => wordClass(w.k)).join(' ')}" data-k="${esc(k)}" data-ks="${esc(JSON.stringify(sg.w.map(w => w.k)))}" data-rs="${esc(JSON.stringify(sg.w.map(w => w.r || '')))}">${text}</span>`;
}
function drawLyrics() {
  const d = S.song, el = $('#lyrics'), st = S.boot.settings;
  d.wordMap = Object.fromEntries(d.words.map(w => [w.lemma, w]));
  if (!el) return;
  el.innerHTML = d.lines.map(l => `<div class="line" data-idx="${l.idx}" data-start="${l.start ?? ''}" data-end="${l.end ?? ''}">${segsHtml(l, d.song.lang)}
    ${l.tr ? `<span class="ltr">${esc(l.tr)}</span>` : ''}
    ${l.tr2 ? `<span class="ltr tr2">${esc(l.tr2)}</span>` : ''}
    ${roLineOn(d.song.lang) ? `<span class="ro">${esc(roLine(l, d.song.lang))}</span>` : ''}</div>`).join('');
  $$('.line', el).forEach(line => {
    line.onclick = e => {
      const w = e.target.closest('.seg-w');
      if (w) { e.stopPropagation(); return wordSheet(JSON.parse(w.dataset.ks), +line.dataset.idx, JSON.parse(w.dataset.rs || '[]')); }
      const t = parseFloat(line.dataset.start);
      if (!isNaN(t) && player().src) { player().currentTime = t; player().play(); }
    };
    line.ondblclick = e => { if (!e.target.closest('.seg-w')) editLine(line); };
  });
}
function editLine(line) {
  const idx = +line.dataset.idx, l = S.song.lines.find(x => x.idx === idx);
  line.classList.add('editing');
  line.innerHTML = `<input class="input" value="${esc(l.text)}" style="font-size:inherit">`;
  const inp = $('input', line); inp.focus();
  const done = async save => {
    if (save && inp.value.trim() && inp.value !== l.text) {
      const stop = busyNote();
      try {
        const r = await call('edit_line', { id: S.song.song.id, idx, text: inp.value.trim() });
        Object.assign(l, r);
        const fresh = await api('song', { id: S.song.song.id }); S.song.words = fresh.words; drawWords();
      } finally { stop(); }
    }
    drawLyrics();
  };
  inp.onkeydown = e => { if (e.key === 'Enter') done(true); if (e.key === 'Escape') done(false); };
  inp.onblur = () => done(true);
}
async function drawWords() {
  const d = S.song, card = $('#words-card');
  const picked = d.words.filter(w => w.picked);
  const rest = d.words.filter(w => !w.picked && w.status === 'new' && !w.name);
  const tab = S.wordTab || 'picks';
  const list = tab === 'picks' ? picked.concat(rest) : tab === 'deck' ? d.words.filter(w => w.status === 'deck') : d.words.filter(w => ['known', 'ignored'].includes(w.status));
  S.selected = S.selected || new Set(picked.map(w => w.lemma));
  if (S.selectedSong !== d.song.id) { S.selected = new Set(picked.map(w => w.lemma)); S.selectedSong = d.song.id; }
  card.innerHTML = `<div class="row"><h2>Stand-out words</h2><span class="spacer"></span>
      <button class="icon-btn" id="lvl" title="Level">${icon('settings', 20)}</button></div>
    <div class="faint" style="font-size:13px">${esc(levelName(d.song.lang))} · tick the ones you want as cards</div>
    <div class="seg" style="margin-top:14px" id="wtabs">
      <button data-t="picks" class="${tab === 'picks' ? 'on' : ''}">New (${picked.length + rest.length})</button>
      <button data-t="deck" class="${tab === 'deck' ? 'on' : ''}">In decks (${d.words.filter(w => w.status === 'deck').length})</button>
      <button data-t="known" class="${tab === 'known' ? 'on' : ''}">Known (${d.words.filter(w => ['known', 'ignored'].includes(w.status)).length})</button></div>
    <div class="word-list">${list.length ? list.map((w, i) => `${tab === 'picks' && i === picked.length && rest.length ? '<div class="section-title" style="margin:14px 8px 4px">More words from the song</div>' : ''}
      <div class="word-row" data-k="${esc(w.lemma)}">
        ${tab === 'picks' ? `<button class="check ${S.selected.has(w.lemma) ? 'on' : ''}">${icon('check', 15)}</button>` : ''}
        <div style="min-width:0"><div class="w" lang="${d.song.lang}">${esc(w.form || w.lemma)}${w.form && w.form !== w.lemma ? ` <span class="w-dict">${esc(w.lemma)}</span>` : ''}${w.kind ? ` <span class="w-kind">${esc(POS_LABEL[posKind(w.kind)] || w.kind)}</span>` : ''}${w.parts ? ` <span class="w-dict">${esc(w.parts.split(' = ')[0])}</span>` : ''}</div><div class="g notr" data-g="${esc(w.lemma)}"></div></div>
        <span class="n">${w.count > 1 ? `×${w.count}` : ''} ${w.status === 'ignored' ? '<span class="tag">ignored</span>' : ''}</span></div>`).join('') :
      `<div class="empty" style="padding:30px 10px">${tab === 'picks' ? 'You know every word here! 🎉' : 'None yet.'}</div>`}</div>
    ${tab === 'picks' && list.length ? `<div class="side-actions">
      <button class="btn primary" id="add-sel" style="flex:1">${icon('plus', 18)} Add ${S.selected.size} to deck</button>
      <button class="btn" id="known-sel" title="Mark the ticked words as known">Known</button>
      <button class="icon-btn" id="sel-more">${icon('more')}</button></div>` : ''}`;
  hydrate(card);
  $$('#wtabs button', card).forEach(b => b.onclick = () => { S.wordTab = b.dataset.t; drawWords(); });
  $('#lvl', card).onclick = e => menu(e.currentTarget, S.boot.levels.map(([k, label]) => ({ label: (S.boot.settings.level[d.song.lang] === k ? '✓ ' : '') + label, run: async () => {
    const level = { ...S.boot.settings.level, [d.song.lang]: k }; S.boot.settings = await api('settings_update', { values: { level } });
    const fresh = await api('song', { id: d.song.id }); S.song.words = fresh.words; S.selectedSong = null; if (d.song.kind === 'video') { S.song.wordMap = Object.fromEntries(fresh.words.map(w => [w.lemma, w])); drawWords(); highlightVideoLine(true); } else { drawLyrics(); drawWords(); } } })));
  $$('.word-row', card).forEach(r => {
    const k = r.dataset.k;
    const chk = $('.check', r);
    if (chk) chk.onclick = e => { e.stopPropagation(); S.selected.has(k) ? S.selected.delete(k) : S.selected.add(k); chk.classList.toggle('on'); const b = $('#add-sel'); if (b) b.innerHTML = `${icon('plus', 18)} Add ${S.selected.size} to deck`; };
    // from the stand-out words: the sheet can step through the whole list (arrows, ← →), and moves on after I know it / Add card
    r.onclick = () => { const items = list.map(w => ({ lemma: w.lemma, line: w.lines?.[0], r: w.r || '' })); wordSheet(null, null, [], { items, pos: items.findIndex(x => x.lemma === k) }); };
  });
  if ($('#add-sel', card)) {
    $('#add-sel', card).onclick = () => addCardsSheet([...S.selected]);
    $('#known-sel', card).onclick = async () => { if (!S.selected.size) return; await call('set_word_status', { lang: d.song.lang, lemmas: [...S.selected], status: 'known' }, `${plural(S.selected.size, 'word')} marked as known.`); refreshWords(); };
    $('#sel-more', card).onclick = e => menu(e.currentTarget, [
      { label: 'Tick all', run: () => { list.forEach(w => S.selected.add(w.lemma)); drawWords(); } },
      { label: 'Untick all', run: () => { S.selected.clear(); drawWords(); } },
      { icon: 'ban', label: 'Ignore the ticked words', run: async () => { await call('set_word_status', { lang: d.song.lang, lemmas: [...S.selected], status: 'ignored' }, 'Ignored. They won\'t be suggested again.'); refreshWords(); } },
    ]);
  }
  // meanings load after the list shows
  const need = list.slice(0, 60);
  for (const w of need) {
    if (w._gloss === undefined) {
      api('word', { lang: d.song.lang, lemma: w.lemma, reading: w.r || null }).then(r => {
        w._gloss = r.entries[0] ? r.entries[0].glosses.slice(0, 2).join('; ') : '';
        w._reading = r.reading;
        const g = $(`.g[data-g="${CSS.escape(w.lemma)}"]`); if (g) g.textContent = (w._reading && d.song.lang !== 'ko' ? w._reading + ' · ' : '') + w._gloss;
      }).catch(() => { });
    } else {
      const g = $(`.g[data-g="${CSS.escape(w.lemma)}"]`); if (g) g.textContent = (w._reading && d.song.lang !== 'ko' ? w._reading + ' · ' : '') + w._gloss;
    }
  }
}
function levelName(lang) { const k = S.boot.settings.level?.[lang] || 'beginner'; return (S.boot.levels.find(l => l[0] === k) || ['', 'Beginner'])[1].split(' — ')[0]; }
async function refreshWords() {
  const fresh = await api('song', { id: S.song.song.id });
  const glosses = Object.fromEntries(S.song.words.map(w => [w.lemma, [w._gloss, w._reading]]));
  fresh.words.forEach(w => { if (glosses[w.lemma]) [w._gloss, w._reading] = glosses[w.lemma]; });
  S.song.words = fresh.words; S.song.song = fresh.song;
  S.selected = new Set([...(S.selected || [])].filter(k => fresh.words.find(w => w.lemma === k && w.status === 'new')));
  if (S.song.song.kind === 'video') { S.song.wordMap = Object.fromEntries(S.song.words.map(w => [w.lemma, w])); drawVideoPane(); highlightVideoLine(true); return; }
  drawLyrics(); drawWords(); highlightNow(true);
}
function setupPlayer(d) {
  const p = player(), seek = $('#seek');
  loadSong(d, () => { highlightNow(true); $('#lyrics .line.now')?.scrollIntoView({ block: 'center', behavior: 'smooth' }); });
  const lines = $$('#lyrics .line');
  const pp = $('#pp');
  const setIcon = () => pp.innerHTML = icon(p.paused ? 'play' : 'pause', 26);
  pp.onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  p.onplay = p.onpause = () => { setIcon(); $('#lyrics')?.classList.toggle('playing', !p.paused || p.currentTime > 0); if (p.paused) savePosition(true); };
  p.ontimeupdate = () => {
    const dur = p.duration || d.song.duration || 1;
    if (!seek.matches(':active')) { seek.value = (p.currentTime / dur) * 1000; fillRange(seek); }
    $('#ptime').textContent = `${fmtTime(p.currentTime)} / ${fmtTime(dur)}`;
    if (S.loopLine && p.currentTime >= S.loopLine.end) p.currentTime = S.loopLine.start;
    highlightNow();
    savePosition();
  };
  seek.oninput = () => { p.currentTime = (seek.value / 1000) * (p.duration || d.song.duration); };
  const speeds = [1, 0.85, 0.7];
  $('#speed').textContent = p.playbackRate + '×';
  $('#speed').onclick = () => { const i = (speeds.indexOf(p.playbackRate) + 1) % speeds.length; p.playbackRate = speeds[i]; p.preservesPitch = true; $('#speed').textContent = speeds[i] + '×'; };
  $('#loop').onclick = () => {
    if (S.loopLine) { S.loopLine = null; $('#loop').classList.remove('on'); return; }
    const now = $('#lyrics .line.now') || lines[0];
    const s = parseFloat(now.dataset.start), e = parseFloat(now.dataset.end);
    if (isNaN(s)) return toast('This line has no timing.');
    S.loopLine = { start: Math.max(0, s - 0.2), end: e + 0.3 }; $('#loop').classList.add('on');
    if (p.paused) { p.currentTime = S.loopLine.start; p.play(); }
  };
  const lang = d.song.lang;
  const toggle = async (k, btn) => { await setRdg(lang, k, !rdg(lang, k)); btn.classList.toggle('on', rdg(lang, k)); $('#lyrics').classList.toggle('no-ruby', !topOn(lang)); drawLyrics(); highlightNow(true); };
  if ($('#ruby')) $('#ruby').onclick = e => toggle('ruby', e.currentTarget);
  bindSync(); bindGuide(); bindKey();
  if ($('#roman')) $('#roman').onclick = e => toggle('ro', e.currentTarget);
  setIcon();
}
function highlightNow(force) {
  const p = player(), t = p.currentTime;
  const lines = $$('#lyrics .line');
  let cur = null;
  for (const l of lines) { const s = parseFloat(l.dataset.start); if (!isNaN(s) && s <= t + 0.15) cur = l; }
  if (cur && parseFloat(cur.dataset.end) + 1.2 < t) { const next = cur.nextElementSibling; if (!next || parseFloat(next.dataset.start) > t + 1.5) cur = cur; }
  const prev = $('#lyrics .line.now');
  if (prev !== cur || force) {
    prev?.classList.remove('now');
    if (cur) { cur.classList.add('now'); if (!p.paused) cur.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
  }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'song' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const p = player();
  if (e.code === 'Space' && p.src) { e.preventDefault(); p.paused ? p.play() : p.pause(); }
  if (e.key === 'ArrowLeft') p.currentTime -= 5;
  if (e.key === 'ArrowRight') p.currentTime += 5;
});
async function drawLlm() {
  const box = $('#llm-actions'); if (!box) return;
  const r = await api('llm_status');
  if (!box.isConnected) return;
  const model = S.boot.settings.llm_model || 'qwen3:8b';
  const size = isMac() ? '' : tr(', about 1.7 GB');
  if (r.busy) {
    $('#llm-state').textContent = tr('Setting up the local AI… It carries on if you leave this page.');
    box.innerHTML = '<span class="spin"></span>';
    return;
  }
  if (!r.running) {
    if (r.can_builtin) {
      $('#llm-state').textContent = r.builtin ? tr("The local AI is installed but didn't start.") + (r.error ? ' ' + r.error : '')
        : tr('Not set up yet. One button: Kashimochi downloads the local AI (Ollama{size}) and the translation model into its own folder. Nothing else to install.').replace('{size}', size);
      box.innerHTML = `<button class="btn primary" id="llm-install">${icon('download', 18)} ${tr(r.builtin ? 'Try again' : 'Set up the local AI')}</button>`;
      $('#llm-install').onclick = async () => { await call('llm_install'); if ($('#llm-step')) $('#llm-step').textContent = tr('Starting…'); drawLlm(); };
    } else {
      $('#llm-state').textContent = tr('Not running. Install Ollama (free), open it, then press Check again.');
      box.innerHTML = `<button class="btn tonal" id="llm-get">${icon('download', 18)} Get Ollama</button><button class="btn" id="llm-check">${tr('Check again')}</button>`;
      $('#llm-get').onclick = () => api('open_url', { url: 'https://ollama.com/download' });
      $('#llm-check').onclick = drawLlm;
    }
    return;
  }
  const where = r.builtin ? tr('Built in') : tr('Your Ollama');
  $('#llm-state').textContent = r.has_model ? tr('{w}, with {m} ready.').replace('{w}', where).replace('{m}', model) : tr("{w}. {m} isn't downloaded yet.").replace('{w}', where).replace('{m}', model);
  box.innerHTML = (r.has_model ? `<span class="tag good">${tr('Ready')}</span>` : `<button class="btn primary" id="llm-pull">${icon('download', 18)} ${tr('Download {m}').replace('{m}', esc(model))}</button>`) +
    (r.builtin ? `<button class="btn small" id="llm-rm" title="${tr('Removes the built-in local AI and its models')}">${icon('trash', 16)}</button>` : '');
  if ($('#llm-pull')) $('#llm-pull').onclick = async () => { await call(r.builtin ? 'llm_install' : 'llm_pull'); if ($('#llm-pull')) $('#llm-pull').disabled = true; if ($('#llm-step')) $('#llm-step').textContent = tr('Starting…'); };
  if ($('#llm-rm')) $('#llm-rm').onclick = async () => {
    if (!(await confirmSheet(tr('Remove the local AI?'), tr('Its engine and models are deleted from Kashimochi\'s folder. Translations with the local AI stop until you set it up again.'), tr('Remove'), true))) return;
    await call('llm_remove'); toast(tr('The local AI is removed.')); drawLlm();
  };
}
S.listeners.llm = [m => {
  const el = $('#llm-step'); if (!el) return;
  const left = m.eta != null && m.eta >= 0 ? ' · ' + etaWords(m.eta) : '';
  el.textContent = m.step + left;
  if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); drawLlm(); }
}];
// Translations: "Translate" makes them (one or several languages at once, with a service set up here);
// the chip next to it picks the ones shown under the lyrics, two at most
const trLangName = (d, id) => { const a = (d.tr_available || []).find(x => x.id === id); return !a ? '' : a.id === 'subs' ? tr('Subtitles') : (UI_LANGS.find(([c]) => c === a.lang) || [, a.lang])[1]; };
function trChip(data) {
  const shown = (data.tr_shown || []).map(c => trLangName(data, c)).filter(Boolean);
  return `<button class="chip" id="tr-btn">${icon('translate', 15)} ${tr('Translate')}</button>` +
    ((data.tr_available || []).length ? `<button class="chip ${shown.length ? 'on' : ''}" id="tr-show" title="${tr('Translations shown under the lyrics (two at most)')}">${icon('eye', 15)} <span class="notr">${esc(shown.join(' · ') || tr('Hidden'))}</span></button>` : '');
}
function bindTrChip(data) {
  const b = $('#tr-btn'); if (!b) return;
  b.onclick = () => translateSheet(data);
  const sh = $('#tr-show');
  if (sh) sh.onclick = e => {
    const cur = data.tr_shown || [];
    const set = async list => {
      const fresh = await call('set_shown', { id: data.song.id, choices: list });
      if (list.length && !lk('show_translation', 'study')) S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: true }, 'study') });
      pageSong({ id: fresh.song.id });
    };
    menu(e.currentTarget, [
      ...data.tr_available.map(a => ({ label: (cur.includes(a.id) ? '✓ ' : '') + `${trLangName(data, a.id)} (${a.id === 'subs' ? a.label : a.label.split(' → ')[0]})`,
        run: () => set(cur.includes(a.id) ? cur.filter(x => x !== a.id) : [...cur, a.id].slice(-2)) })),
      '-',
      { label: tr('Hide the translations'), run: () => set([]) },
    ]);
  };
}
function translateSheet(data) {
  const provs = data.tr_providers || [], have = new Set((data.tr_available || []).map(a => a.lang));
  const langs = data.tr_langs || [];
  const pick = new Set([langs.some(l => l.code === data.tr_base) ? data.tr_base : (langs[0] || {}).code].filter(Boolean));
  let prov = provs[0]?.id;
  const sh = sheet(`<h2>${tr('Translate')}</h2>
    ${provs.length ? `<p class="muted">${tr('Into the languages you pick: each line is translated once and kept.')}</p>
      ${provs.length > 1 ? `<div class="seg" id="tr-prov" style="margin-top:12px">${provs.map((p, i) => `<button data-p="${p.id}" class="${i ? '' : 'on'}">${tr(p.label)}</button>`).join('')}</div>` : `<div class="faint" style="margin-top:8px">${tr('With')} ${tr(provs[0].label)}</div>`}
      <div class="tr-langs" id="tr-langs">${langs.map(l => `<button class="tr-lang ${pick.has(l.code) ? 'on' : ''}" data-l="${l.code}"><span class="check">${icon('check', 14)}</span><span class="notr">${esc(l.native)}</span>${have.has(l.code) ? `<span class="tag good">${tr('Translated')}</span>` : ''}</button>`).join('')}</div>
      <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="tr-go">${icon('translate', 18)} ${tr('Translate')}</button></div>` :
      `<p class="muted">${tr('No translation service is set up yet: the local AI, DeepL or Microsoft.')}</p>
      <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="tr-set">${icon('settings', 18)} ${tr('Settings › Translations')}</button></div>`}`);
  $$('[data-close]', sh.el).forEach(x => x.onclick = sh.close);
  if (!provs.length) { $('#tr-set', sh.el).onclick = () => { sh.close(); go('settings'); }; return; }
  $$('#tr-prov button', sh.el).forEach(x => x.onclick = () => { prov = x.dataset.p; $$('#tr-prov button', sh.el).forEach(y => y.classList.toggle('on', y === x)); });
  $$('.tr-lang', sh.el).forEach(x => x.onclick = () => { const c = x.dataset.l; pick.has(c) ? pick.delete(c) : pick.add(c); x.classList.toggle('on', pick.has(c)); $('#tr-go', sh.el).disabled = !pick.size; });
  $('#tr-go', sh.el).onclick = async () => {
    const list = langs.map(l => l.code).filter(c => pick.has(c));
    sh.close();
    toast(prov === 'llm' ? tr('The local AI is translating. This can take a minute…') : tr('Translating…'), '', null, 9000);
    const fresh = await call('translate_song', { id: data.song.id, langs: list, provider: prov });
    if (!lk('show_translation', 'study')) S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: true }, 'study') });
    pageSong({ id: fresh.song.id });
  };
}
async function reanalyze(id) {
  toast('Analyzing the words again…');
  const fresh = await call('reanalyze', { id });
  S.song.lines = fresh.lines; S.song.words = fresh.words; S.song.song = fresh.song;
  S.selectedSong = null;
  if (S.song.song.kind === 'video') { pageVideo(fresh); } else { drawLyrics(); drawWords(); highlightNow(true); }
  toast(`Done: ${plural(fresh.words.filter(w => w.picked).length, 'word')} picked for ${levelName(fresh.song.lang)}.`);
}
function editSongInfo(song, after) {
  const s = song && song.id ? song : S.song.song;
  const native = ['ko', 'ja', 'zh'].includes(s.lang);
  const hasNative = t => /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]/.test(t || '');
  // a title still in the native script (as most sites give it) starts the native fields
  const tn = s.title_native || (hasNative(s.title) ? s.title : ''), an = s.artist_native || (hasNative(s.artist) ? s.artist : '');
  const sh = sheet(`<h2>Song details</h2><div class="stack" style="margin-top:14px">
    <div class="field"><label>${tr('Title')} <span class="faint">${tr('(alphabet)')}</span></label><input class="input notr" id="t" value="${esc(s.title)}"></div>
    <div class="field"><label>${tr('Artist')} <span class="faint">${tr('(alphabet)')}</span></label><input class="input notr" id="a" value="${esc(s.artist || '')}"></div>
    ${native ? `<div class="section-title" style="margin:6px 0 -4px">${tr('Native script (optional)')}</div>
    <div class="hint" style="margin:0 4px">${tr('As written in the song\'s language: kana and kanji, Chinese characters, hangul…')}</div>
    <div class="field"><label>Title</label><input class="input notr" id="tn" lang="${esc(s.lang)}" value="${esc(tn)}"></div>
    <div class="field"><label>Artist</label><div class="row" style="gap:8px"><input class="input notr" id="an" lang="${esc(s.lang)}" value="${esc(an)}" style="flex:1">
      <button class="btn tonal" id="nm-fill" title="${tr('Write the native names in the alphabet, in the fields above')}">${icon('sparkle', 16)} ${tr('Write in the alphabet')}</button></div></div>` : ''}
    <div class="field"><label>Tags</label><div class="chips" id="tg" style="margin:2px 0 8px"></div>
      <div class="row" style="gap:8px"><input class="input" id="tgn" placeholder="${tr('Add a tag: a genre, an album, a drama, a mood…')}" autocomplete="off" style="flex:1">
      <button class="btn tonal" id="g-find" title="${tr('Look up the genre and add it as a tag')}">${icon('search', 16)} ${tr('Genre')}</button></div></div></div>
    <div class="hint" style="margin-top:14px">The title and artist are used to find synced lyrics online. Tags group your songs: search and filter by them in the Library and in Karaoke. Which names show on the cards is set in Settings › Look.</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
  const fill = $('#nm-fill', sh.el);
  if (fill) fill.onclick = async () => {
    fill.disabled = true;
    try {
      const r = await api('romanize_names', { id: s.id, title: $('#tn', sh.el).value, artist: $('#an', sh.el).value });
      if (r.title) $('#t', sh.el).value = r.title;
      if (r.artist) $('#a', sh.el).value = r.artist;
      if (!r.title && !r.artist) toast("Nothing to write in the alphabet.");
    } catch (e) { toast(e.message, 'bad'); }
    fill.disabled = false;
  };
  let tags = (() => { const fromList = (S.songs || []).find(x => x.id === s.id)?.tags; let t = fromList || s.tags || [];
    if (typeof t === 'string') try { t = JSON.parse(t); } catch (e) { t = []; } return [...t]; })();
  const drawTags = () => {
    $('#tg', sh.el).innerHTML = tags.length ? tags.map((t, i) => `<button class="chip on" data-i="${i}" title="${tr('Remove')}">${esc(t)} ${icon('close', 12)}</button>`).join('') : `<span class="faint">${tr('No tags yet.')}</span>`;
    $$('#tg .chip', sh.el).forEach(b => b.onclick = () => { tags.splice(+b.dataset.i, 1); drawTags(); });
  };
  const addTag = v => { v = (v ?? $('#tgn', sh.el).value).trim(); if (v && !tags.includes(v)) tags.push(v); $('#tgn', sh.el).value = ''; drawTags(); };
  $('#tgn', sh.el).onkeydown = e => { if ((e.key === 'Enter' && !$('.tag-sug .on')) || e.key === ',') { e.preventDefault(); addTag(); } };
  tagSuggest($('#tgn', sh.el), v => addTag(v), () => tags, gone => { tags = tags.filter(t => t !== gone); drawTags(); });
  drawTags();
  $('#g-find', sh.el).onclick = async () => {
    const b = $('#g-find', sh.el); b.disabled = true;
    try { const g = await api('find_genre', { id: s.id, title: $('#t', sh.el).value, artist: $('#a', sh.el).value }); if (g) addTag(g); else toast("No genre found for this song. You can type one."); }
    catch (e) { toast(e.message, 'bad'); }
    b.disabled = false;
  };
  $('#ok', sh.el).onclick = async () => {
    if (!$('#t', sh.el).value.trim()) { toast(tr('A song needs a title.'), 'bad'); return; }
    addTag();
    await call('update_song', { id: s.id, title: $('#t', sh.el).value, artist: $('#a', sh.el).value,
      ...(native ? { title_native: $('#tn', sh.el).value, artist_native: $('#an', sh.el).value } : {}) });
    await call('set_tags', { id: s.id, tags });
    sh.close(); typeof after === 'function' ? after() : pageSong({ id: s.id });
  };
}
function retranscribeSheet(id) {
  const models = S.boot.models;
  const sh = sheet(`<h2>Transcribe again</h2><p class="muted">Writes the lyrics down again from the audio. Your cards stay as they are.</p>
    <div class="field" style="margin-top:14px"><label>Speech model</label><select class="input" id="m">${models.map(m => `<option value="${m.id}" ${m.id === S.boot.settings.model ? 'selected' : ''}>${modelLabel(m)}</option>`).join('')}</select></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Start</button></div>`);
  $('#ok', sh.el).onclick = async () => { await call('retranscribe', { id, model: $('#m', sh.el).value }); sh.close(); pageSong({ id }); };
}
function modelLabel(m) { return ({ turbo: 'Turbo — accurate and fast (recommended)', small: 'Small — quickest, less accurate', medium: 'Medium', 'large-v3': 'Large — most accurate, slowest' }[m.id] || m.id) + ` · ${m.size}`; }

// ---------- lyrics sources ----------
function lyricsSheet(tab = 'paste') {
  const s = S.song.song, id = s.id;
  const sh = sheet(`<h2>Lyrics</h2><p class="muted">If the transcription isn&#39;t right, search lyrics sites, use a page you found, synced lyrics from LRCLIB, or paste them. They're timed to the song automatically.</p>
    <div class="seg" style="margin-top:14px" id="ltabs">
      <button data-t="paste">${'Paste or edit'}</button><button data-t="sites">Lyrics sites</button><button data-t="page">From a lyrics page</button><button data-t="lrclib">LRCLIB</button>${s.video ? `<button data-t="video">${tr("From the video's text")}</button>` : ''}</div>
    <div id="lbody" style="margin-top:16px"></div>
    <div class="field" style="margin-top:16px"><label>Lyrics (one line per line; [mm:ss] time tags are kept)</label><textarea class="input" id="ltext" lang="${s.lang}" placeholder="Lyrics…"></textarea></div>
    <div class="actions"><span class="faint" id="lsrc" style="margin-right:auto;align-self:center;font-size:13px"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="lsave">Use these lyrics</button></div>`, { wide: true });
  let source = 'Pasted', page = '', retime = false;
  api('lyrics_text', { id }).then(t => { if (!$('#ltext', sh.el).value) $('#ltext', sh.el).value = t; });
  const showTab = t => {
    $$('#ltabs button', sh.el).forEach(b => b.classList.toggle('on', b.dataset.t === t));
    const body = $('#lbody', sh.el);
    if (t === 'paste') { body.innerHTML = `<div class="hint">Paste the lyrics, or fix the ones below. Lines without time tags get their timing from the transcription.</div>`; source = 'Pasted'; retime = false; }
    if (t === 'video') videoTextTab(body, sh, s, (src) => { source = src; page = ''; retime = true; });
    if (t === 'page') {
      body.innerHTML = `<div class="row"><input class="input" id="purl" placeholder="Link to the lyrics page you found (e.g. on Genius, Bugs, Uta-Net, Mojim…)" value="${esc(s.lyrics_page || '')}"><button class="btn tonal" id="pget">${icon('download', 18)} Get</button></div>
        <div class="faint" style="font-size:13px;margin:8px 6px 0">The lyrics block is found on the page and put below so you can check it.</div>`;
      $('#pget', sh.el).onclick = async () => {
        const url = $('#purl', sh.el).value.trim(); if (!url) return;
        $('#pget', sh.el).disabled = true; $('#pget', sh.el).textContent = 'Reading the page…';
        try { const r = await call('page_lyrics', { id, url }); $('#ltext', sh.el).value = r.text; source = 'Lyrics page'; page = url; $('#lsrc', sh.el).textContent = 'From ' + new URL(url).hostname; }
        finally { $('#pget', sh.el).disabled = false; $('#pget', sh.el).innerHTML = `${icon('download', 18)} Get`; }
      };
      $('#purl', sh.el).onkeydown = e => { if (e.key === 'Enter') $('#pget', sh.el).click(); };
    }
    if (t === 'sites') {
      body.innerHTML = `<div class="row"><input class="input" id="st" value="${esc(s.title_native || s.title)}" placeholder="Title"><input class="input" id="sa" value="${esc(s.artist_native || s.artist || '')}" placeholder="Artist"><button class="btn tonal" id="sgo">${icon('search', 18)} Search</button></div>
        <div class="faint" style="font-size:13px;margin:8px 6px 0">Searches the lyrics sites switched on for ${LANG_NAME[s.lang] || 'this language'} (Settings → Lyrics sites). The title in its original script finds more.</div><div id="sres" class="list" style="margin-top:10px"></div>`;
      const search = async () => {
        $('#sres', sh.el).innerHTML = '<div class="faint" style="padding:10px">Searching the sites…</div>';
        try {
          const res = await api('site_lyrics', { id, title: $('#st', sh.el).value, artist: $('#sa', sh.el).value });
          $('#sres', sh.el).innerHTML = res.map((r, i) => r.text ? `<div class="list-row click" data-i="${i}"><div style="min-width:0;flex:1"><div style="font-weight:600">${esc(r.site)} <span class="faint">· ${esc(r.found || '')}</span></div>
            <div class="faint ellipsis" style="font-size:13px" lang="${s.lang}">${esc(r.text.split('\n').slice(0, 2).join(' / '))}</div></div><span class="tag good">${plural(r.lines, 'line')}</span></div>` :
            `<div class="list-row"><div style="flex:1"><b>${esc(r.site)}</b> <span class="faint">· ${esc(r.error)}</span></div>${r.url ? `<button class="btn small" data-open="${esc(r.url)}">Use the page</button>` : ''}</div>`).join('');
          $$('#sres .list-row.click', sh.el).forEach(row => row.onclick = () => { const r = res[+row.dataset.i]; $('#ltext', sh.el).value = r.text; source = 'Lyrics site: ' + r.site; page = r.url; $('#lsrc', sh.el).textContent = `${r.site}: ${new URL(r.url).hostname}`; $$('#sres .list-row', sh.el).forEach(x => x.style.background = x === row ? 'var(--accent-2)' : ''); });
          $$('[data-open]', sh.el).forEach(b => b.onclick = () => { s.lyrics_page = b.dataset.open; showTab('page'); });
        } catch (e) { $('#sres', sh.el).innerHTML = `<div class="faint" style="padding:10px">${esc(e.message)}</div>`; }
      };
      $('#sgo', sh.el).onclick = search; search();
    }
    if (t === 'lrclib') {
      body.innerHTML = `<div class="row"><input class="input" id="lt" value="${esc(s.title_native || s.title)}" placeholder="Title"><input class="input" id="la" value="${esc(s.artist_native || s.artist || '')}" placeholder="Artist"><button class="btn tonal" id="lgo">${icon('search', 18)} Search</button></div><div id="lres" class="list" style="margin-top:10px"><div class="faint" style="padding:10px">Searching…</div></div>`;
      const search = async () => {
        $('#lres', sh.el).innerHTML = '<div class="faint" style="padding:10px">Searching…</div>';
        try {
          const res = await api('search_lrclib', { title: $('#lt', sh.el).value, artist: $('#la', sh.el).value, duration: s.duration });
          $('#lres', sh.el).innerHTML = res.length ? res.map((r, i) => `<div class="list-row click" data-i="${i}"><div style="min-width:0"><div style="font-weight:600">${esc(r.title)} <span class="faint">· ${esc(r.artist)}</span></div><div class="faint" style="font-size:13px">${esc(r.album || '')} ${r.duration ? '· ' + fmtTime(r.duration) : ''}</div></div><span class="spacer"></span>${r.synced ? '<span class="tag good">Synced</span>' : '<span class="tag">Plain</span>'}${s.duration && r.duration && Math.abs(r.duration - s.duration) > 8 ? '<span class="tag warn">Length differs</span>' : ''}</div>`).join('') : '<div class="faint" style="padding:10px">Nothing found. Try the title in its original script.</div>';
          $$('#lres .list-row', sh.el).forEach(row => row.onclick = () => { const r = res[+row.dataset.i]; $('#ltext', sh.el).value = r.text; source = 'LRCLIB' + (r.synced ? ' (synced)' : ''); page = ''; $('#lsrc', sh.el).textContent = `LRCLIB: ${r.title} · ${r.artist}`; $$('#lres .list-row', sh.el).forEach(x => x.style.background = x === row ? 'var(--accent-2)' : ''); });
        } catch (e) { $('#lres', sh.el).innerHTML = `<div class="faint" style="padding:10px">${esc(e.message)}</div>`; }
      };
      $('#lgo', sh.el).onclick = search; search();
    }
  };
  $$('#ltabs button', sh.el).forEach(b => b.onclick = () => showTab(b.dataset.t));
  showTab(tab);
  $('#lsave', sh.el).onclick = async () => {
    const text = $('#ltext', sh.el).value.trim(); if (!text) return;
    $('#lsave', sh.el).disabled = true; $('#lsave', sh.el).textContent = 'Analyzing…';
    const stop = busyNote();
    try {
      const fresh = await call('use_lyrics', { id, text, source, page, retime: retime && /^\[\d/.test(text) });
      if (!fresh) throw new Error('not saved');
      sh.close(); S.selectedSong = null; await pageSong({ id, preload: fresh }); toast('Lyrics updated.');
    } catch (e) { $('#lsave', sh.el).disabled = false; $('#lsave', sh.el).textContent = 'Use these lyrics'; }
    finally { stop(); }
  };
}

// lyrics burnt into the video's picture, read with text recognition
async function videoTextTab(body, sh, s, chosen) {
  const id = s.id;
  const ts = t => { const m = Math.floor(t / 60), x = t - m * 60; return `[${String(m).padStart(2, '0')}:${x.toFixed(2).padStart(5, '0')}]`; };
  const show = lines => {
    if (!lines.length) { body.querySelector('#vt-res').innerHTML = `<div class="faint" style="padding:10px">${tr("No lyrics found in the video's picture.")}</div>`; return; }
    body.querySelector('#vt-res').innerHTML = `<div class="row" style="gap:10px;align-items:center"><span class="tag good">${plural(lines.length, 'line')}</span><span class="faint" style="flex:1;font-size:13px">${tr('Check them below; the times are when each line shows, then fitted to the singing.')}</span><button class="btn tonal small" id="vt-use">${tr('Put them below')}</button></div>
      <div class="vt-list" lang="${s.lang}">${lines.slice(0, 6).map(l => `<div><span class="mono faint">${fmtTime(l.start)}</span> ${esc(l.text)}</div>`).join('')}${lines.length > 6 ? '<div class="faint">…</div>' : ''}</div>`;
    const put = () => { $('#ltext', sh.el).value = lines.map(l => ts(l.start) + l.text).join('\n'); chosen(tr("Video's text")); $('#lsrc', sh.el).textContent = tr("From the video's text"); };
    $('#vt-use', body).onclick = put;
    put();
  };
  body.innerHTML = `<div class="hint">${tr("Some videos show the lyrics on screen. Kashimochi can read them, in the song's own script, with the time each line appears.")}</div>
    <div class="row" style="margin-top:10px;gap:10px;align-items:center"><button class="btn tonal" id="vt-go">${icon('subtitles', 18)} ${tr('Read the video')}</button><span class="faint" id="vt-note" style="font-size:13px"></span></div>
    <div id="vt-res" style="margin-top:10px"></div>`;
  const st = await api('video_text_status', { id }).catch(() => ({}));
  if (!st.models) $('#vt-note', body).textContent = tr('The first time, the text reader is downloaded (about 30 MB).');
  const listen = m => {
    if (m.id !== id || !body.isConnected) return;
    const n = $('#vt-note', body);
    if (m.done || m.error) { $('#vt-go', body).disabled = false; n.textContent = tr(m.step).replace('{n}', (m.lines || []).length); if (m.lines) show(m.lines); }
    else n.textContent = `${Math.round((m.progress || 0) * 100)}% · ${tr(m.step)}`;
  };
  S.listeners.ocr = (S.listeners.ocr || []).filter(f => f.vt !== 1).concat(Object.assign(listen, { vt: 1 }));
  if (st.busy) { $('#vt-go', body).disabled = true; $('#vt-note', body).textContent = tr('Reading the video…'); }
  else if (st.lines) show(st.lines);
  $('#vt-go', body).onclick = async () => { $('#vt-go', body).disabled = true; $('#vt-note', body).textContent = tr('Reading the video…'); try { await call('read_video_text', { id }); } catch (e) { $('#vt-go', body).disabled = false; } };
}

// ---------- word sheet ----------
async function wordSheet(lemmas, lineIdx, readings = [], nav = null) {
  const lang = S.song?.song.lang || S.params.lang;
  if (nav) { const it = nav.items[nav.pos]; lemmas = [it.lemma]; lineIdx = it.line; readings = [it.r]; }
  let i = 0, leaving = false;
  const onKey = e => {
    if (!nav || e.target.closest('input,textarea,select')) return;
    if (e.key === 'ArrowRight') { e.preventDefault(); step(1); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
  };
  const sh = sheet('<div class="faint">Looking it up…</div>', { onClose: () => document.removeEventListener('keydown', onKey) });
  if (nav) document.addEventListener('keydown', onKey);
  // to another word of the list in the same window; past the last one, the window closes
  const step = d => {
    const p = nav.pos + d;
    if (p < 0) return;
    if (p >= nav.items.length) return sh.close();
    nav.pos = p; const it = nav.items[p]; lemmas = [it.lemma]; lineIdx = it.line; readings = [it.r]; i = 0; draw();
  };
  const draw = async () => {
    const k = lemmas[i], at = nav?.pos;
    const [r, f] = await Promise.all([api('word', { lang, lemma: k, reading: readings[i] || null }),
      S.song && lineIdx != null ? api('word_form', { song_id: S.song.song.id, line_idx: lineIdx, lemma: k }).catch(() => null) : null]);
    if (nav && at !== nav.pos) return; // moved on while this was loading
    const line = S.song?.lines.find(l => l.idx === lineIdx);
    sh.el.innerHTML = `
      ${nav ? `<div class="wnav"><button class="icon-btn" id="wn-prev" title="Previous word (←)" ${nav.pos ? '' : 'disabled'}>${icon('back', 20)}</button>
        <span class="faint mono">${nav.pos + 1} / ${nav.items.length}</span>
        <button class="icon-btn" id="wn-next" title="Next word (→)" ${nav.pos < nav.items.length - 1 ? '' : 'disabled'}>${icon('back', 20).replace('<svg', '<svg style="transform:scaleX(-1)"')}</button></div>` : ''}
      ${lemmas.length > 1 ? `<div class="chips" style="margin-bottom:14px">${lemmas.map((x, j) => `<button class="chip ${j === i ? 'on' : ''}" data-j="${j}" lang="${lang}">${esc(x)}</button>`).join('')}</div>` : ''}
      <div class="dict-head"><span class="w" lang="${lang}">${esc(f && f.form ? f.form : k)}</span>${f && f.form && f.form !== k ? '' : `<span class="r">${esc(r.reading || '')}</span>`}
        <span class="spacer"></span>${statusTag(r.status)}</div>
      ${f && (f.form !== k || f.pos || f.parts) ? `<div class="dict-sub">${f.form !== k ? `<span class="faint">Dictionary form</span> <b lang="${lang}">${esc(k)}</b> <span class="faint">${esc(r.reading || '')}</span>` : ''}${typeChips(f.pos, f.how)}</div>${contrLine(f.parts, lang)}` : ''}
      ${r.entries.length ? r.entries.map(e => `<div class="entry notr">${e.head !== k || e.reading ? `<div class="faint" lang="${lang}">${esc(e.head)}${e.reading && lang !== 'ko' ? ' · ' + esc(e.reading) : e.reading ? ' · ' + esc(e.reading) : ''}${e.pos ? ' · ' + esc(e.pos) : ''}</div>` : ''}
        <ol>${e.glosses.slice(0, 6).map(g => `<li>${esc(g)}</li>`).join('')}</ol>${e.src === 'mt' ? `<div class="faint tr-note">${tr('Translated from the English meanings')}</div>` : e.src === 'en' && baseLang() !== 'en' ? `<div class="faint tr-note">${tr('In English: no dictionary or translation service for {x} yet').replace('{x}', UI_LANGS.find(([c]) => c === baseLang())[1])}</div>` : ''}</div>`).join('') :
        `<div class="entry muted">Not in the dictionary. You can still add it and write the meaning yourself.</div>`}
      ${line ? `<div class="hint" style="margin-top:6px" lang="${lang}">${esc(line.text)}</div>` : ''}
      ${r.songs.length > 1 ? `<div class="section-title" style="margin-left:0">Also in</div><div class="faint">${r.songs.filter(x => x.id !== S.song?.song.id).slice(0, 4).map(x => esc(x.title)).join(' · ')}</div>` : ''}
      <div class="actions" style="flex-wrap:wrap">
        ${r.status !== 'known' ? `<button class="btn" id="w-known">${icon('check', 18)} I know it</button>` : `<button class="btn" id="w-unknown">Not known</button>`}
        ${r.status !== 'ignored' ? `<button class="btn" id="w-ignore">${icon('ban', 18)} Ignore</button>` : ''}
        ${r.status === 'deck' ? `<button class="btn tonal" data-close>In ${esc(r.notes[0]?.deck || 'a deck')}</button>` : `<button class="btn primary" id="w-add">${icon('plus', 18)} Add card</button>`}
      </div>`;
    hydrate(sh.el);
    $$('[data-j]', sh.el).forEach(b => b.onclick = () => { i = +b.dataset.j; draw(); });
    $$('[data-close]', sh.el).forEach(b => b.onclick = sh.close);
    const set = async st => { await call('set_word_status', { lang, lemmas: [k], status: st }); if (S.page === 'song') refreshWords(); nav && st !== 'new' ? step(1) : draw(); };
    $('#w-known', sh.el) && ($('#w-known', sh.el).onclick = () => set('known'));
    $('#w-unknown', sh.el) && ($('#w-unknown', sh.el).onclick = () => set('new'));
    $('#w-ignore', sh.el) && ($('#w-ignore', sh.el).onclick = () => set('ignored'));
    $('#w-add', sh.el) && ($('#w-add', sh.el).onclick = () => {
      sh.close();
      // from the list: after adding, the next word opens; on Cancel, this one comes back
      const back = nav && (added => wordSheet(null, null, [], { items: nav.items, pos: nav.pos + (added ? 1 : 0) }));
      if (nav && nav.pos + 1 >= nav.items.length) addCardsSheet([k], lineIdx, { [k]: readings[i] || '' }, { after: added => !added && back(false) });
      else addCardsSheet([k], lineIdx, { [k]: readings[i] || '' }, back ? { after: back } : {});
    });
    if (nav) { $('#wn-prev', sh.el).onclick = () => step(-1); $('#wn-next', sh.el).onclick = () => step(1); }
  };
  draw();
}
function statusTag(st) { return { known: '<span class="tag good">Known</span>', ignored: '<span class="tag">Ignored</span>', deck: '<span class="tag accent">In a deck</span>' }[st] || '<span class="tag warn">New</span>'; }

// ---------- add cards ----------
async function addCardsSheet(lemmas, lineIdx, hints = {}, { after } = {}) {
  let added = false;
  if (!lemmas.length) return toast('Tick some words first.');
  const d = S.song, lang = d.song.lang;
  const decks = (await api('decks')).filter(x => x.lang === lang);
  const rows = await Promise.all(lemmas.map(async k => {
    const w = d.words.find(x => x.lemma === k);
    const hint = hints[k] || w?.r || '';
    const r = await api('word', { lang, lemma: k, reading: hint || null });
    const li = lineIdx ?? w?.lines[0];
    const f = await api('word_form', { song_id: d.song.id, line_idx: li ?? null, lemma: k }).catch(() => ({}));
    return { lemma: k, hint, reading: r.reading, meaning: r.entries[0] ? r.entries[0].glosses.slice(0, 3).join('; ') : '', line_idx: li, pos: f.pos || w?.pos || '', form: f.form || k, how: f.how || '', parts: f.parts || '', options: r.entries.slice(0, 8), picked: r.entries.length ? [0] : [] };
  }));
  const sh = sheet(`<h2>Add ${plural(rows.length, 'card')}</h2><p class="muted">Check the meanings. Each word gets the lyric line and its audio as an example.</p>
    <div class="row" style="margin:16px 0 6px"><div class="field" style="flex:1"><label>Deck</label><select class="input" id="deck">
      ${decks.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}<option value="new">New deck…</option></select></div></div>
    <div class="list" style="max-height:46vh;overflow-y:auto">${rows.map((r, i) => `<div class="list-row" style="align-items:flex-start">
      <div style="width:170px;flex:none"><div style="font-size:20px;font-weight:600" lang="${lang}">${esc(r.form)}</div>${r.form !== r.lemma ? `<div class="faint" style="font-size:13px"><span lang="${lang}">${esc(r.lemma)}</span></div>` : ''}<div class="faint" style="font-size:13px">${esc(r.reading)}</div>${typeChips(r.pos, r.how)}${contrLine(r.parts, lang)}</div>
      <div style="flex:1" class="stack">
      ${r.options.length > 1 ? `<div class="faint" style="font-size:13px">${r.options.length} meanings — click to add or remove them:</div><div class="defs notr">${r.options.map((o, j) => `<button class="def ${r.picked.includes(j) ? 'on' : ''}" data-i="${i}" data-o="${j}"><span class="n">${j + 1}</span><span class="t">${esc(o.glosses.slice(0, 3).join('; '))}${o.pos ? ` <span class="faint">${esc(o.pos)}</span>` : ''}</span><span class="ck">${icon('check', 14)}</span></button>`).join('')}</div>` : ''}
      <textarea class="input notr" data-i="${i}" data-f="meaning" rows="${Math.max(1, r.picked.length)}" placeholder="Meaning" style="min-height:0;resize:vertical">${esc(r.meaning)}</textarea></div></div>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">${icon('plus', 18)} Add</button></div>`, { wide: true, onClose: () => after && after(added) });
  const last = (S.boot.settings.last_deck || {})[lang];
  if (!decks.length) $('#deck', sh.el).value = 'new';
  else if (decks.some(x => x.id === last)) $('#deck', sh.el).value = String(last);
  // several meanings can go on one card: picked ones are numbered in the order of the dictionary
  $$('[data-o]', sh.el).forEach(b => b.onclick = () => {
    const r = rows[+b.dataset.i], j = +b.dataset.o;
    r.picked = r.picked.includes(j) ? r.picked.filter(x => x !== j) : [...r.picked, j].sort((a, c) => a - c);
    b.classList.toggle('on', r.picked.includes(j));
    const g = o => o.glosses.slice(0, 3).join('; ');
    const ta = $(`textarea[data-i="${b.dataset.i}"]`, sh.el);
    ta.value = r.picked.length === 1 ? g(r.options[r.picked[0]]) : r.picked.map((x, n) => `${n + 1}. ${g(r.options[x])}`).join('\n');
    fit(ta);
  });
  const fit = ta => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 4 + 'px'; };
  $$('textarea[data-f]', sh.el).forEach(ta => { fit(ta); ta.oninput = () => fit(ta); });
  $('#ok', sh.el).onclick = async () => {
    let deck = $('#deck', sh.el).value;
    if (deck === 'new') {
      const name = prompt('Name of the new deck', `${LANG_NAME[lang]} lyrics`);
      if (!name) return;
      deck = (await call('create_deck', { name, lang })).id;
    }
    $$('[data-f]', sh.el).forEach(inp => rows[+inp.dataset.i].meaning = inp.value.trim());
    $('#ok', sh.el).disabled = true; $('#ok', sh.el).textContent = 'Adding…';
    try {
      const r = await call('add_cards', { song_id: d.song.id, items: rows.map(({ options, picked, ...x }) => x), deck_id: +deck });
      S.boot.settings.last_deck = { ...(S.boot.settings.last_deck || {}), [lang]: r.deck_id };
      added = true; sh.close();
      toast(`${plural(r.added, 'word')} added${r.skipped ? `, ${r.skipped} already in the deck` : ''}.`, '', { label: 'Review now', run: () => go('review') });
      refreshWords(); refreshBadge();
    } catch (e) { $('#ok', sh.el).disabled = false; $('#ok', sh.el).textContent = 'Add'; }
  };
}

// ================================================================ REVIEW
async function pageReview(params = {}) {
  const navAt = S.nav;
  const decks = await api('decks');
  S.review = { deck: params.deck ?? S.review?.deck ?? null, group: S.review?.group || null, lang: S.review?.lang || null, shown: false, history: [], start: 0 };
  const rlangs = allLangs().filter(c => decks.some(d => d.lang === c));
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Review</h1><div class="sub" id="rv-counts"></div></div>
    <div class="end"><button class="icon-btn" id="rv-undo" title="Undo (Ctrl+Z)" disabled>${icon('undo')}</button></div></div>
    <div class="review-wrap">
      ${rlangs.length > 1 ? `<div class="chips" style="margin-bottom:12px" id="rv-langs"><button class="chip ${!S.review.lang ? 'on' : ''}" data-l="">${tr('All languages')}</button>${rlangs.map(c => `<button class="chip ${S.review.lang === c ? 'on' : ''}" data-l="${c}">${LANG_LABEL[c]}</button>`).join('')}</div>` : ''}
      <div class="chips" style="margin-bottom:18px" id="rv-decks"><button class="chip ${!S.review.deck ? 'on' : ''}" data-d="">All decks</button>
        ${decks.map(d => `<button class="chip ${S.review.deck === d.id ? 'on' : ''}" data-d="${d.id}">${esc(d.name)} <span class="faint">${d.due + d.new || ''}</span></button>`).join('')}</div>
      <div class="chips" style="margin:-8px 0 18px" id="rv-groups">${REVIEW_GROUPS.map(([k, l]) => `<button class="chip small ${(S.review.group || '') === k ? 'on' : ''}" data-g="${k}">${l} <span class="faint" data-gc="${k}"></span></button>`).join('')}</div>
      <div id="fmt-banner"></div>
      <div id="rv-card"></div></div></div>`;
  bindChips($('#main'), '#rv-decks .chip', b => { S.review.deck = b.dataset.d ? +b.dataset.d : null; nextCard(); });
  bindChips($('#main'), '#rv-groups .chip', b => { S.review.group = b.dataset.g || null; nextCard(); });
  const deckShow = () => $$('#rv-decks .chip[data-d]').forEach(b => { const d = decks.find(x => x.id === +b.dataset.d); b.hidden = !!(d && S.review.lang && d.lang !== S.review.lang); });
  bindChips($('#main'), '#rv-langs .chip', b => {
    S.review.lang = b.dataset.l || null;
    const d = decks.find(x => x.id === S.review.deck);
    if (d && S.review.lang && d.lang !== S.review.lang) { S.review.deck = null; $$('#rv-decks .chip').forEach(x => x.classList.toggle('on', !x.dataset.d)); }
    deckShow(); nextCard();
  });
  deckShow();
  formatBanner($('#fmt-banner'));
  $('#rv-undo').onclick = undo;
  nextCard();
}
async function nextCard() {
  const r = await api('review_next', { deck_id: S.review.deck, group: S.review.group, lang: S.review.lang });
  api('review_groups', { deck_id: S.review.deck, lang: S.review.lang }).then(g => Object.entries(g).forEach(([k, n]) => { const el = $(`[data-gc="${k}"]`); if (el) el.textContent = n || ''; }));
  S.review.cur = r; S.review.shown = false; S.review.pick = null; S.review.start = Date.now();
  $('#rv-counts').innerHTML = `<span class="tag accent">${r.counts.new} new</span> <span class="tag good">${r.counts.due} to review</span>`;
  $('#rv-undo').disabled = !S.review.history.length;
  refreshBadge();
  if (!r.card) {
    $('#rv-card').innerHTML = `<div class="flash"><div style="font-size:54px">🎉</div><div class="big-word" style="font-size:30px">All done</div>
      <div class="muted">${r.counts.new_total > r.counts.new ? `You've seen today's new cards. ${plural(r.counts.new_total, 'new card')} wait for tomorrow.` : 'Add words from a song to get more cards.'}</div>
      <div class="row" style="margin-top:18px"><button class="btn tonal" onclick="go('library')">Go to the library</button></div></div>`;
    return;
  }
  drawCard();
}
function exampleHtml(note, blank) {
  const lang = note.lang, surf = note.surface || note.lemma;
  const segHit = (note.segs || []).some(sg => (sg.w || []).some(w => w.k === note.lemma));
  if (note.segs && note.segs.length && segHit) {
    return note.segs.map(sg => {
      const hit = (sg.w || []).some(w => w.k === note.lemma);
      if (hit && blank) return `<span class="blank">${'　'.repeat(Math.min(3, Math.max(1, sg.t.length)))}</span>`;
      const inner = segHtml({ ...sg, w: null }, lang);
      return hit ? `<span class="hl">${inner}</span>` : inner;
    }).join('');
  }
  const ex = esc(note.example || '');
  if (!surf || !ex.includes(esc(surf))) return ex;
  return ex.replace(esc(surf), blank ? '<span class="blank">　　</span>' : `<span class="hl">${esc(surf)}</span>`);
}
function drawCard() {
  const { card, note } = S.review.cur, shown = S.review.shown, lang = note.lang;
  const kind = card.kind;
  const kindLabel = S.boot.kinds[kind];
  const ruby = topOn(lang) ? '' : 'no-ruby';
  let front = '';
  const nf = newFmt(note);
  if (kind === 'recognition') front = nf ? `<div class="big-word" lang="${lang}">${esc(note.form)}</div>${typeChips(note.pos, note.form_how)}${contrLine(note.form_parts, lang)}` : `<div class="big-word" lang="${lang}">${esc(note.lemma)}</div>`;
  if (kind === 'production') front = `<div class="meaning notr">${esc(note.meaning)}</div>${nf ? typeChips(note.pos, note.form_how) : `<div class="faint">${esc(POS_LABEL[note.pos] || note.pos || '')}</div>`}`;
  if (kind === 'listening') front = `<button class="icon-btn filled" id="rv-play" style="width:84px;height:84px">${icon('speaker', 34)}</button><div class="muted" style="margin-top:12px">What word do you hear?</div>`;
  if (kind === 'cloze') {
    const ch = note.choices, pick = S.review.pick;
    front = `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, !shown)}</div><div class="muted" style="margin-top:8px">${esc(note.meaning)}</div>
      ${ch && ch.options.length > 1 ? `<div class="mcq">${ch.options.map((o, i) => {
        const st = pick == null && !shown ? '' : o === ch.answer ? 'right' : o === pick ? 'wrong' : 'dim';
        return `<button class="mcq-opt ${st}" data-opt="${i}" ${pick != null || shown ? 'disabled' : ''}><span class="kbd">${i + 1}</span><span lang="${lang}">${esc(o)}</span></button>`;
      }).join('')}</div>` : ''}`;
  }
  if (kind === 'sentence') front = `<div class="example ${ruby}" lang="${lang}" style="font-size:calc(30px * var(--scale))">${note.segs && note.segs.length ? note.segs.map(sg => segHtml({ ...sg, w: null }, lang)).join('') : esc(note.lemma)}</div>`;
  if (kind === 'scene') front = `${note.image_url ? `<img class="card-img" src="${media(note.image_url)}">` : ''}<button class="icon-btn filled" id="rv-play" style="width:64px;height:64px">${icon('speaker', 28)}</button><div class="muted" style="margin-top:10px">What's being said?</div>`;
  const back = note.kind === 'sentence' ? `<hr>${kind === 'scene' ? `<div class="example ${ruby}" lang="${lang}">${note.segs && note.segs.length ? note.segs.map(sg => segHtml({ ...sg, w: null }, lang)).join('') : esc(note.lemma)}</div>` : ''}
    <div class="example-ro">${esc(note.reading || '')}</div><div class="meaning notr">${esc(note.meaning || note.translation || '')}</div>
    ${kind === 'sentence' && note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:220px">` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:12px">${icon('speaker', 16)} Play the line</button>` : ''}` :
    nf ? `<hr>${kind === 'recognition' ? '' : `<div class="big-word" lang="${lang}" style="font-size:44px">${esc(note.form)}</div>${kind === 'production' ? '' : typeChips(note.pos, note.form_how) + contrLine(note.form_parts, lang)}`}${kind === 'production' ? contrLine(note.form_parts, lang) : ''}${dictLine(note) || `<div class="reading">${esc(note.reading || '')}</div>`}
    <div class="meaning notr">${esc(note.meaning)}</div>${note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:200px;margin-top:14px">` : ''}${note.translation && kind !== 'cloze' ? `<div class="tr notr">${esc(note.translation)}</div>` : ''}
    ${kind !== 'cloze' && note.example ? `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, false)}</div><div class="example-ro">${esc(note.example_reading || '')}</div>` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:12px">${icon('speaker', 16)} Play the line</button>` : ''}` :
    `<hr>${kind === 'recognition' ? '' : `<div class="big-word" lang="${lang}" style="font-size:44px">${esc(note.lemma)}</div>`}<div class="reading">${esc(note.reading || '')}</div>
    <div class="meaning notr">${esc(note.meaning)}</div>${note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:200px;margin-top:14px">` : ''}${note.translation && kind !== 'cloze' ? `<div class="tr notr">${esc(note.translation)}</div>` : ''}
    ${kind !== 'cloze' && note.example ? `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, false)}</div><div class="example-ro">${esc(note.example_reading || '')}</div>` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:12px">${icon('speaker', 16)} Play the line</button>` : ''}`;
  $('#rv-card').innerHTML = `<div class="flash">
      <span class="kind tag ${card.new ? 'accent' : ''}">${card.new ? 'New · ' : ''}${esc(kindLabel)}</span>
      ${front}${shown ? back : ''}
      ${note.song_title ? `<div class="song-ref">${icon('music', 14).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-2px"')} ${esc(note.song_title)}${note.song_artist ? ' · ' + esc(note.song_artist) : ''}</div>` : ''}
    </div>
    ${shown ? `<div class="answer-row">
      ${[[1, 'again', 'Again'], [2, 'hard', 'Hard'], [3, 'good', 'Good'], [4, 'easy', 'Easy']].map(([n, c, l]) => `<button class="btn ${c} ${S.review.pick != null && kind === 'cloze' && n === (S.review.pick === note.choices?.answer ? 3 : 1) ? 'suggest' : ''}" data-r="${n}"><span>${l}</span><small>${card.preview[n]}</small><span class="kbd">${n}</span></button>`).join('')}</div>`
      : `<div style="display:flex;justify-content:center;margin-top:18px"><button class="btn primary big" id="rv-show" style="min-width:280px">Show answer <span class="kbd" style="margin-left:6px">Space</span></button></div>`}`;
  const clip = $('#clip');
  if (note.audio_url) { clip.src = media(note.audio_url); }
  $('#rv-play') && ($('#rv-play').onclick = () => clip.play());
  $('#rv-clip') && ($('#rv-clip').onclick = () => { clip.currentTime = 0; clip.play(); });
  if ((kind === 'listening' || kind === 'scene') && !shown) setTimeout(() => clip.play().catch(() => { }), 150);
  if (shown && note.audio_url && kind !== 'listening' && kind !== 'scene') { clip.currentTime = 0; clip.play().catch(() => { }); }
  $('#rv-show') && ($('#rv-show').onclick = reveal);
  $$('[data-opt]').forEach(b => b.onclick = () => pickOption(+b.dataset.opt));
  $$('[data-r]').forEach(b => b.onclick = () => rate(+b.dataset.r));
}
function reveal() { S.review.shown = true; drawCard(); }
// fill-in cards: choosing one of the four words shows the answer (right in green, a wrong pick in red)
function pickOption(i) { const ch = S.review.cur?.note?.choices; if (!ch || S.review.pick != null || S.review.shown) return; S.review.pick = ch.options[i]; reveal(); }
async function rate(n) {
  const { card } = S.review.cur;
  const before = await api('card_state', { card_id: card.id });
  await api('answer', { card_id: card.id, rating: n, ms: Date.now() - S.review.start });
  S.review.history.push({ card_id: card.id, ...before });
  nextCard();
}
async function undo() {
  const h = S.review.history.pop(); if (!h) return;
  await api('undo_answer', { card_id: h.card_id, card_json: h.fsrs, due: h.due, state: h.state, reps: h.reps, first_review: h.first_review });
  toast('Answer undone.');
  nextCard();
}
document.addEventListener('keydown', e => {
  if (S.page !== 'review' || !S.review?.cur?.card || e.target.closest('input,textarea') || $('.scrim')) return;
  if (e.code === 'Space' || e.key === 'Enter') { e.preventDefault(); if (!S.review.shown) reveal(); else rate(3); }
  if (!S.review.shown && S.review.cur.card.kind === 'cloze' && S.review.cur.note.choices && ['1', '2', '3', '4'].includes(e.key)) return pickOption(+e.key - 1);
  if (S.review.shown && ['1', '2', '3', '4'].includes(e.key)) rate(+e.key);
  if (e.key === 'r') $('#clip').play();
  if (e.key === 'z' && (e.ctrlKey || e.metaKey)) undo();
});

// ================================================================ DECKS
async function pageDecks() {
  const navAt = S.nav;
  const decks = await api('decks');  // Anki's status comes after: reaching it can take a moment when it's closed
  S.decks = decks;
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Decks</h1><div class="sub">${plural(decks.length, 'deck')}</div></div>
    <div class="end"><button class="btn" id="imp">${icon('upload', 18)} Import .apkg</button><button class="btn primary" id="nd">${icon('plus', 18)} New deck</button></div></div>
    ${decks.length ? `<div class="grid cols-3">${decks.map(d => d.deleting != null ? `<div class="card deck-del" data-del="${d.id}">
      <div class="row"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang] || d.lang}</span></div>
      <h2 style="margin-top:14px">${esc(d.name)}</h2><div class="muted">${tr('Deleting…')} <span class="mono" data-delv>${Math.round(d.deleting * 100)}%</span></div>
      <div class="meter" style="margin-top:18px"><span data-delbar style="width:${d.deleting * 100}%"></span></div></div>` : `<div class="card" style="cursor:pointer" data-d="${d.id}">
      <div class="row"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang] || d.lang}</span><span class="spacer"></span>${d.anki_deck ? `<span class="tag accent">${icon('sync', 13)} Anki</span>` : ''}</div>
      <h2 style="margin-top:14px">${esc(d.name)}</h2><div class="muted">${plural(d.notes, 'word')}</div>
      <div class="row" style="margin-top:18px"><span class="tag accent">${d.new} new</span><span class="tag good">${d.due} due</span><span class="spacer"></span>
      <button class="btn small primary" data-review="${d.id}" ${d.new + d.due ? '' : 'disabled'}>Review</button></div></div>`).join('')}</div>` :
      `<div class="card empty"><div class="big">🗂️</div>No decks yet. Add words from a song, or import an Anki deck.</div>`}
    <div id="fmt-banner"></div>
    <div class="section-title">Anki</div>
    <div class="card" id="anki-card"><div class="row"><div><h2>${tr('Looking for Anki…')}</h2></div></div></div>
  </div>`;
  $$('[data-d]').forEach(c => c.onclick = e => { if (!e.target.closest('[data-review]')) go('deck', { id: +c.dataset.d }); });
  $$('[data-review]').forEach(b => b.onclick = () => go('review', { deck: +b.dataset.review }));
  $('#nd').onclick = newDeckSheet;
  $('#imp').onclick = importApkg;
  formatBanner($('#fmt-banner'));
  ankiCard();
}
async function ankiCard() {
  const card = $('#anki-card'); if (!card) return;
  const anki = await api('anki_status').catch(() => ({ ok: false }));
  if (!card.isConnected) return;
  card.innerHTML = `<div class="row"><div><h2>${anki.ok ? 'Connected to Anki' : 'Anki isn\'t connected'}</h2>
      <div class="muted">${anki.ok ? `AnkiConnect ${anki.version}. Open a deck to sync it, or bring words you already know from Anki.` : 'To sync, open Anki with the AnkiConnect add-on (code 2055492159). Export and import of .apkg files work without it.'}</div></div>
      <span class="spacer"></span>${anki.ok ? `<button class="btn tonal" id="from-anki">${icon('download', 18)} Bring words from Anki</button>` : `<button class="btn" id="anki-retry">${icon('sync', 18)} Check again</button>`}</div>`;
  hydrate(card);
  $('#anki-retry') && ($('#anki-retry').onclick = () => { card.innerHTML = `<div class="row"><div><h2>${tr('Looking for Anki…')}</h2></div></div>`; ankiCard(); });
  $('#from-anki') && ($('#from-anki').onclick = () => fromAnkiSheet(anki.decks));
}
function newDeckSheet() {
  let lang = S.boot.languages[0].code;
  const sh = sheet(`<h2>New deck</h2><div class="stack" style="margin-top:14px"><div class="field"><label>Name</label><input class="input" id="n" placeholder="e.g. K-pop words"></div>
    <div class="field"><label>Language</label>${langChips(lang, false, 'nl')}</div></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Create</button></div>`);
  bindChips(sh.el, '.nl .chip', b => lang = b.dataset.lang);
  $('#n', sh.el).focus();
  $('#ok', sh.el).onclick = async () => { const r = await call('create_deck', { name: $('#n', sh.el).value, lang }); sh.close(); go('deck', { id: r.id }); };
}
function mappingForm(model, root) {
  const roles = [['word', 'Word'], ['reading', 'Reading'], ['meaning', 'Meaning'], ['example', 'Example sentence']];
  root.innerHTML = `<div class="grid cols-2" style="margin-top:12px">${roles.map(([k, l]) => `<div class="field"><label>${l}</label><select class="input" data-role="${k}">
      <option value="">—</option>${model.fields.map((f, i) => `<option value="${i}" ${model.mapping[k] === i ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select></div>`).join('')}</div>
    <div class="hint" style="margin-top:12px">Example: ${model.sample[0] ? esc(model.sample[0].slice(0, 4).filter(Boolean).join('  ·  ')) : ''}</div>`;
  return () => Object.fromEntries($$('select[data-role]', root).map(s => [s.dataset.role, s.value === '' ? null : +s.value]));
}
function importApkg() {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = '.apkg,.colpkg';
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    toast('Reading the deck…');
    const tok = await upload(f);
    let p; try { p = await call('import_preview', { token: tok }); } catch (e) { return; }
    if (!p.models.length) return toast('This deck has no notes.', 'bad');
    let lang = p.lang || 'ko', model = p.models[0], getMap;
    const decks = await api('decks');
    const sh = sheet(`<h2>Import ${esc(p.name)}</h2><p class="muted">${plural(p.models.reduce((a, m) => a + m.count, 0), 'note')}. Pick which fields hold the word and its meaning.</p>
      ${p.models.length > 1 ? `<div class="field" style="margin-top:12px"><label>Note type</label><select class="input" id="mdl">${p.models.map((m, i) => `<option value="${i}">${esc(m.name)} (${m.count})</option>`).join('')}</select></div>` : ''}
      <div id="map"></div>
      <div class="grid cols-2" style="margin-top:14px"><div class="field"><label>Language</label>${langChips(lang, false, 'il')}</div>
      <div class="field"><label>Into</label><select class="input" id="tgt"><option value="">A new deck: ${esc(p.name.replace(/\.apkg$/i, ''))}</option>${decks.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select></div></div>
      <div class="setting" style="margin-top:6px"><div><div class="t">Mark these words as known</div><div class="d">They won't be suggested as stand-out words in songs.</div></div><div class="c"><label class="switch"><input type="checkbox" id="mk" checked><span></span></label></div></div>
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Import</button></div>`, { wide: true });
    bindChips(sh.el, '.il .chip', b => lang = b.dataset.lang);
    getMap = mappingForm(model, $('#map', sh.el));
    $('#mdl', sh.el) && ($('#mdl', sh.el).onchange = e => { model = p.models[+e.target.value]; getMap = mappingForm(model, $('#map', sh.el)); });
    $('#ok', sh.el).onclick = async () => {
      const tgt = $('#tgt', sh.el).value;
      const r = await call('import_commit', { token: tok, model_id: model.id, mapping: getMap(), lang, deck_id: tgt ? +tgt : null, deck_name: p.name.replace(/\.apkg$/i, ''), mark_known: $('#mk', sh.el).checked });
      sh.close(); toast(`${plural(r.added, 'word')} imported.`); go('deck', { id: r.deck_id });
    };
  };
  inp.click();
}
function fromAnkiSheet(ankiDecks) {
  let lang = 'ko', info = null, getMap, model;
  const sh = sheet(`<h2>Bring words from Anki</h2><p class="muted">Use a deck you already study in Anki, so the app knows which words you've learned.</p>
    <div class="field" style="margin-top:14px"><label>Anki deck</label><select class="input" id="ad"><option value="">Pick a deck…</option>${ankiDecks.map(d => `<option>${esc(d)}</option>`).join('')}</select></div>
    <div id="ab"></div>`, { wide: true });
  $('#ad', sh.el).onchange = async e => {
    const deck = e.target.value; if (!deck) return;
    $('#ab', sh.el).innerHTML = '<div class="faint" style="padding:14px">Reading the deck…</div>';
    info = await call('anki_deck_fields', { deck });
    if (!info.models.length) { $('#ab', sh.el).innerHTML = '<div class="faint" style="padding:14px">This deck is empty.</div>'; return; }
    lang = info.lang || 'ko'; model = info.models[0];
    $('#ab', sh.el).innerHTML = `${info.models.length > 1 ? `<div class="field" style="margin-top:12px"><label>Note type</label><select class="input" id="mdl">${info.models.map((m, i) => `<option value="${i}">${esc(m.name)} (${m.count})</option>`).join('')}</select></div>` : ''}
      <div id="map"></div><div class="field" style="margin-top:14px"><label>Language</label>${langChips(lang, false, 'al')}</div>
      <div class="field" style="margin-top:14px"><label>What to do</label><div class="seg" id="mode"><button data-m="cards">Copy into a deck here</button><button data-m="known">Mark as known only</button></div>
        <div class="d faint" id="mode-d" style="margin-top:6px">Choose one.</div></div>
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok" disabled>Go</button></div>`;
    hydrate($('#ab', sh.el));
    $$('[data-close]', sh.el).forEach(b => b.onclick = sh.close);
    bindChips(sh.el, '.al .chip', b => lang = b.dataset.lang);
    $$('#mode button', sh.el).forEach(b => b.onclick = () => {
      $$('#mode button', sh.el).forEach(x => x.classList.toggle('on', x === b));
      $('#mode-d', sh.el).textContent = tr(b.dataset.m === 'cards' ? 'Makes a deck here with these words (and marks nothing as known).' : 'Only marks these words as known here: no deck is made.');
      $('#ok', sh.el).disabled = false;
    });
    getMap = mappingForm(model, $('#map', sh.el));
    $('#mdl', sh.el) && ($('#mdl', sh.el).onchange = ev => { model = info.models[+ev.target.value]; getMap = mappingForm(model, $('#map', sh.el)); });
    $('#ok', sh.el).onclick = async () => {
      const mode = $('#mode .on', sh.el).dataset.m;
      const r = await call('anki_import', { deck, model: model.name, mapping: getMap(), lang, mode });
      sh.close(); toast(mode === 'known' ? `${plural(r.words, 'word')} marked as known.` : `${plural(r.added, 'word')} copied.`); pageDecks();
    };
  };
}

async function pageDeck({ id }) {
  const navAt = S.nav;
  const decks = await api('decks');
  const d = decks.find(x => x.id === id);
  if (!d) return go('decks');
  const notes = await api('deck_notes', { id });
  S.deckNotes = notes; S.deckQ = S.deckQ || '';
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero">
      <button class="icon-btn" onclick="go('decks')" style="align-self:center">${icon('back')}</button>
      <div><h1>${esc(d.name)}</h1><div class="sub"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang]}</span> ${plural(d.notes, 'word')} · ${d.new} new · ${d.due} due</div></div>
      <div class="end"><button class="btn" id="sync">${icon('sync', 18)} Sync with Anki</button><button class="btn" id="exp">${icon('download', 18)} Export .apkg</button>
      <button class="btn primary" id="rev" ${d.new + d.due ? '' : 'disabled'}>Review</button><button class="icon-btn" id="dmore">${icon('more')}</button></div></div>
    <div class="card"><div class="row wrap"><div><h2>Card types</h2><div class="muted">Which cards each word gets.</div></div><span class="spacer"></span>
      <div class="chips" id="kinds">${Object.entries(S.boot.kinds).filter(([k]) => S.boot.word_kinds.includes(k)).map(([k, l]) => `<button class="chip ${d.kinds.includes(k) ? 'on' : ''}" data-k="${k}">${esc(l)}</button>`).join('')}</div></div></div>
    <div class="card"><div class="row" style="margin-bottom:8px"><h2>Words</h2><span class="spacer"></span>
      <div style="width:280px;position:relative"><input class="input" id="dq" placeholder="Search" value="${esc(S.deckQ)}" style="padding-left:46px"><span style="position:absolute;left:16px;top:13px;color:var(--text-3)">${icon('search', 20)}</span></div></div>
      <div class="chips" id="dgroups" style="margin:4px 0 12px">${REVIEW_GROUPS.map(([k, l]) => `<button class="chip small ${(S.deckGroup || '') === k ? 'on' : ''}" data-g="${k}">${l}</button>`).join('')}</div>
      <div id="ntable"></div></div></div>`;
  $('#rev').onclick = () => go('review', { deck: id });
  $('#exp').onclick = async () => { const r = await call('export_deck', { id }); toast(`Saved ${plural(r.count, 'word')} to ${r.path}`, '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); };
  $('#sync').onclick = async () => {
    $('#sync').disabled = true; $('#sync').innerHTML = `${icon('sync', 18)} Syncing…`;
    try { const r = await call('anki_sync', { id }); toast(`Synced with "${r.deck}": ${r.sent} sent, ${r.updated} updated, ${r.pulled} brought back, ${r.known} known in Anki.`); pageDeck({ id }); }
    catch (e) { $('#sync').disabled = false; $('#sync').innerHTML = `${icon('sync', 18)} Sync with Anki`; }
  };
  $('#dmore').onclick = e => menu(e.currentTarget, [
    { icon: 'edit', label: 'Rename', run: async () => { const n = prompt('Deck name', d.name); if (n) { await call('update_deck', { id, name: n }); pageDeck({ id }); } } },
    '-', { icon: 'trash', label: 'Delete deck', danger: true, run: async () => { if (await confirmSheet('Delete this deck?', `${plural(d.notes, 'word')} and their review history are removed. This can't be undone.`, 'Delete', true)) { await call('delete_deck', { id }); toast(tr('Deleting the deck… You can keep using the app meanwhile.')); go('decks'); } } }]);
  $$('#kinds .chip').forEach(c => c.onclick = async () => {
    c.classList.toggle('on');
    const kinds = $$('#kinds .chip.on').map(x => x.dataset.k);
    if (!kinds.length) { c.classList.add('on'); return toast('Keep at least one card type.'); }
    await call('update_deck', { id, kinds });
  });
  $('#dq').oninput = e => { S.deckQ = e.target.value; drawNotes(d); };
  bindChips($('#main'), '#dgroups .chip', b => { S.deckGroup = b.dataset.g || null; drawNotes(d); });
  drawNotes(d);
}
function strength(cards) {
  const s = Math.max(0, ...cards.filter(c => c.reps).map(c => c.stability));
  const lv = s >= 90 ? 5 : s >= 21 ? 4 : s >= 7 ? 3 : s >= 2 ? 2 : cards.some(c => c.reps) ? 1 : 0;
  return `<span class="strength" title="${cards.some(c => c.reps) ? 'Remembered for about ' + Math.round(s) + ' days' : 'Not studied yet'}">${[1, 2, 3, 4, 5].map(i => `<i class="${i <= lv ? 'on' : ''}"></i>`).join('')}</span>`;
}
const noteGroup = n => n.kind === 'sentence' ? 'sentences' : ({ noun: 'nouns', pronoun: 'nouns', name: 'nouns', verb: 'verbs', auxiliary: 'verbs', adjective: 'adjectives', 'na-adjective': 'adjectives', adverb: 'adverbs' }[posKind(n.pos)] || 'other');
// older cards (dictionary form only) -> the new format, with a look first, and Keep / Revert after
async function formatBanner(box) {
  if (!box) return;
  const st = await api('format_status').catch(() => null);
  if (!st) return;
  if (st.pending) {
    box.innerHTML = `<div class="card fmt-banner"><div style="flex:1"><b>${plural(st.pending, 'card')} updated to the new format</b>
      <div class="muted">Each card now shows the word as it is in the lyrics, its dictionary form and its type. Keep it, or go back to how they were.</div></div>
      <button class="btn" id="fmt-revert">${icon('undo', 18)} Revert</button><button class="btn primary" id="fmt-keep">${icon('check', 18)} Save</button></div>`;
    $('#fmt-revert', box).onclick = async () => { await call('format_revert'); toast('Your cards are back to how they were.'); S.page === 'review' ? pageReview() : go(S.page, S.params); };
    $('#fmt-keep', box).onclick = async () => { await call('format_keep'); box.innerHTML = ''; toast('Saved.'); };
  } else if (st.old) {
    box.innerHTML = `<div class="card fmt-banner"><div style="flex:1"><b>Update ${plural(st.old, 'card')} to the new format?</b>
      <div class="muted">Cards made before now show only the dictionary form. You can revert it if you don't like it.</div></div>
      <button class="btn tonal" id="fmt-see">See the change</button></div>`;
    $('#fmt-see', box).onclick = () => formatSheet(box);
  } else box.innerHTML = '';
}
async function formatSheet(box) {
  const ex = await api('format_preview');
  const sh = sheet(`<h2>Update your cards to the new format?</h2><p class="muted">The word as it is in the lyrics comes first, with its dictionary form and its type (noun, verb, adjective…). The type also lets you review one kind of word at a time.</p>
    <table class="table fmt-prev"><thead><tr><th>Now</th><th>New format</th></tr></thead><tbody>${ex.map(n => `<tr>
      <td><div class="word" lang="${n.lang}">${esc(n.lemma)}</div><div class="faint notr" style="font-size:13px">${esc(n.meaning)}</div></td>
      <td><div class="word" lang="${n.lang}">${esc(n.form)}</div>${n.form !== n.lemma ? `<div class="faint" style="font-size:13px"><span>Dictionary form</span> <span lang="${n.lang}">${esc(n.lemma)}</span></div>` : ''}${typeChips(n.pos, n.how)}${contrLine(n.parts, n.lang)}</td></tr>`).join('')}</tbody></table>
    <div class="faint" style="font-size:13px;margin-top:10px">Your progress on each card stays the same. After updating, you can revert it if you don't like it.</div>
    <div class="actions"><button class="btn" data-close>Not now</button><button class="btn primary" id="fmt-go">Update my cards</button></div>`, { wide: true });
  $('#fmt-go', sh.el).onclick = async () => { const r = await call('format_update'); sh.close(); toast(`${plural(r.updated, 'card')} updated.`); formatBanner(box); };
}
function drawNotes(d) {
  const q = (S.deckQ || '').toLowerCase();
  const list = S.deckNotes.filter(n => (!S.deckGroup || noteGroup(n) === S.deckGroup) && (!q || (n.lemma + (n.form || '') + n.meaning + (n.reading || '')).toLowerCase().includes(q)));
  $('#ntable').innerHTML = list.length ? `<table class="table"><thead><tr><th>Word</th><th>Meaning</th><th>From</th><th>Strength</th><th></th></tr></thead><tbody>
    ${list.map(n => `<tr data-n="${n.id}"><td style="width:22%"><div class="word" lang="${d.lang}">${esc(newFmt(n) ? n.form : n.lemma)}</div>${newFmt(n) && n.form !== n.lemma ? `<div class="faint" style="font-size:13px" lang="${d.lang}">${esc(n.lemma)}</div>` : ''}<div class="faint" style="font-size:13px">${esc(n.reading || '')}</div>${n.kind !== 'sentence' ? typeChips(n.pos, newFmt(n) ? n.form_how : '') : ''}</td>
      <td><input class="cell-edit" data-f="meaning" value="${esc(n.meaning)}"></td>
      <td style="width:22%" class="faint ellipsis">${esc(n.song_title || '')}</td>
      <td style="width:90px">${strength(n.cards)}${n.cards.some(c => c.suspended === 1) ? ' <span class="tag">paused</span>' : ''}</td>
      <td style="width:50px"><button class="icon-btn" data-more="${n.id}">${icon('more', 20)}</button></td></tr>`).join('')}</tbody></table>` :
    `<div class="empty">${S.deckNotes.length ? 'No words match.' : 'No words yet. Open a song and add some.'}</div>`;
  $$('.cell-edit').forEach(inp => inp.onchange = async () => { const id = +inp.closest('tr').dataset.n; await call('update_note', { id, [inp.dataset.f]: inp.value }); toast('Saved.'); });
  $$('[data-more]').forEach(b => b.onclick = e => {
    const n = S.deckNotes.find(x => x.id === +b.dataset.more);
    const paused = n.cards.some(c => c.suspended === 1);
    menu(e.currentTarget, [
      { icon: 'edit', label: 'Edit', run: () => editNoteSheet(n, d) },
      { icon: paused ? 'play' : 'pause', label: paused ? 'Resume' : 'Pause (skip in reviews)', run: async () => { await call('suspend_cards', { ids: n.cards.filter(c => c.suspended !== 2).map(c => c.id), on: !paused }); pageDeck({ id: d.id }); } },
      { icon: 'undo', label: 'Start over (forget progress)', run: async () => { await call('reset_cards', { note_ids: [n.id] }); pageDeck({ id: d.id }); } },
      ...(n.song_id ? [{ icon: 'music', label: 'Open the song', run: () => go('song', { id: n.song_id }) }] : []),
      '-', { icon: 'trash', label: 'Delete', danger: true, run: async () => { await call('delete_notes', { ids: [n.id] }); pageDeck({ id: d.id }); } }]);
  });
}
function editNoteSheet(n, d) {
  const f = [['lemma', 'Word'], ['reading', 'Reading'], ['meaning', 'Meaning'], ['pos', 'Part of speech'], ['example', 'Example (lyric line)'], ['example_reading', 'Example reading']];
  const sh = sheet(`<h2>Edit word</h2><div class="stack" style="margin-top:14px">${f.map(([k, l]) => `<div class="field"><label>${l}</label><input class="input" data-f="${k}" value="${esc(n[k] || '')}" ${['lemma', 'example'].includes(k) ? `lang="${d.lang}"` : ''}></div>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
  $('#ok', sh.el).onclick = async () => { const v = Object.fromEntries($$('[data-f]', sh.el).map(i => [i.dataset.f, i.value])); await call('update_note', { id: n.id, ...v }); sh.close(); pageDeck({ id: d.id }); };
}

// ================================================================ STATS
async function pageStats() {
  const navAt = S.nav;
  const st = await api('stats');
  const max = Math.max(1, ...st.days.map(d => d.reviews));
  const fmax = Math.max(1, ...st.forecast.map(d => d.due));
  const hmax = Math.max(1, ...st.heat.map(d => d.n));
  const dayName = iso => new Date(iso + 'T12:00').toLocaleDateString(undefined, { weekday: 'short' });
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Progress</h1><div class="sub">Every word you learn from a song counts.</div></div></div>
    <div class="grid cols-3">
      <div class="card"><div class="stat-big">${st.streak}</div><div class="stat-label">${st.streak === 1 ? 'day' : 'days'} in a row · best ${st.best_streak}</div></div>
      <div class="card"><div class="stat-big">${st.today.reviews}</div><div class="stat-label">reviews today · ${st.today.minutes} min · ${st.reviews} in total</div></div>
      <div class="card"><div class="stat-big">${st.accuracy == null ? '—' : Math.round(st.accuracy * 100) + '%'}</div><div class="stat-label">answers remembered</div></div>
    </div>
    <div class="section-title">Languages</div>
    <div class="grid cols-3">${st.langs.map(l => `<div class="card"><div class="row"><h2 lang="${l.lang}">${LANG_LABEL[l.lang]}</h2><span class="faint">${LANG_NAME[l.lang]}</span><span class="spacer"></span>
      <button class="btn small" data-known="${l.lang}">Known words</button></div>
      <div class="kpis" style="gap:24px;margin-bottom:4px"><div><div class="stat-big" style="font-size:30px">${l.learning}</div><div class="stat-label">learning</div></div>
      <div><div class="stat-big" style="font-size:30px">${l.mature}</div><div class="stat-label">well learned</div></div>
      <div><div class="stat-big" style="font-size:30px">${l.known}</div><div class="stat-label">known</div></div>
      <div><div class="stat-big" style="font-size:30px">${l.songs}</div><div class="stat-label">songs</div></div></div></div>`).join('')}</div>
    <div class="grid cols-2" style="margin-top:14px">
      <div class="card"><h2>Last 30 days</h2><div class="muted">Reviews per day</div>
        <div class="bars">${st.days.map(d => `<div class="b ${d.reviews ? '' : 'zero'}" style="height:${(d.reviews / max) * 100}%" data-tip="${d.day}: ${d.reviews} reviews"></div>`).join('')}</div></div>
      <div class="card"><h2>Coming up</h2><div class="muted">Cards due in the next 2 weeks</div>
        <div class="bars">${st.forecast.map(d => `<div class="b ${d.due ? '' : 'zero'}" style="height:${(d.due / fmax) * 100}%" data-tip="${d.day}: ${d.due} due"></div>`).join('')}</div>
        <div class="row faint" style="font-size:12px;margin-top:6px">${st.forecast.map((d, i) => `<span style="flex:1;text-align:center">${i % 2 ? '' : dayName(d.day)}</span>`).join('')}</div></div>
    </div>
    <div class="card" style="margin-top:14px"><h2>Study calendar</h2><div class="muted">The last 20 weeks — darker days had more reviews</div>
      <div class="heat">${st.heat.map(d => `<i style="--a:${d.n ? Math.min(1, .25 + d.n / hmax * .75) : 0}" data-tip="${d.day}: ${d.n} reviews"></i>`).join('')}</div></div>
    <div class="grid cols-2" style="margin-top:14px">
      <div class="card"><h2>Words per song</h2><div class="muted">Saved words, and how many are well learned</div>
        ${st.songs.length ? st.songs.map(x => `<div class="list-row click" data-song="${esc(x.song_id)}"><div class="mini-cover" style="${x.cover ? `background-image:url('${media(x.cover)}')` : ''}"></div>
          <div style="flex:1;min-width:0"><div class="ellipsis"><b>${esc(x.title)}</b> <span class="faint">${esc(x.artist || '')}</span></div>
          <div class="meter"><span style="width:${x.words ? x.mature / x.words * 100 : 0}%"></span></div></div><span class="faint mono">${x.mature}/${x.words}</span></div>`).join('') : '<div class="faint" style="margin-top:12px">Words you save from songs show up here.</div>'}</div>
      <div class="card"><h2>Tricky words</h2><div class="muted">Forgotten most often in the last 2 months</div>
        ${st.hard.length ? st.hard.map(h => `<div class="list-row"><b lang="${h.lang}" style="font-size:18px">${esc(h.lemma)}</b><span class="faint">${esc(h.reading || '')}</span>
          <span class="ellipsis" style="flex:1">${esc(h.meaning || '')}</span><span class="tag warn">${plural(h.misses, 'miss', 'misses')}</span></div>`).join('') : '<div class="faint" style="margin-top:12px">Nothing yet — nice.</div>'}</div>
    </div></div>`;
  $$('[data-song]').forEach(r => r.onclick = () => go('song', { id: r.dataset.song }));
  $$('[data-known]').forEach(b => b.onclick = () => knownSheet(b.dataset.known));
}
async function knownSheet(lang) {
  let status = 'known';
  const sh = sheet(`<h2>${LANG_NAME[lang]} words</h2><div class="seg" style="margin:12px 0" id="ks"><button class="on" data-s="known">Known</button><button data-s="ignored">Ignored</button></div><div id="kl" class="list" style="max-height:55vh;overflow-y:auto"></div>
    <div class="actions"><button class="btn" data-close>Close</button></div>`);
  const draw = async () => {
    const rows = await api('known_words', { lang, status });
    $('#kl', sh.el).innerHTML = rows.length ? rows.map(r => `<div class="list-row"><span style="font-size:18px" lang="${lang}">${esc(r.lemma)}</span><span class="spacer"></span><button class="btn small" data-k="${esc(r.lemma)}">Unmark</button></div>`).join('') : '<div class="empty">None yet.</div>';
    $$('[data-k]', sh.el).forEach(b => b.onclick = async () => { await call('set_word_status', { lang, lemmas: [b.dataset.k], status: 'new' }); draw(); });
  };
  $$('#ks button', sh.el).forEach(b => b.onclick = () => { status = b.dataset.s; $$('#ks button', sh.el).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw();
}

// ================================================================ SETTINGS
async function reloadBoot() { S.boot = await api('boot'); applyTheme(); }
async function pageSettings() {
  const st = S.boot.settings, gpu = S.boot.gpu;
  const sw = (k, on) => `<label class="switch"><input type="checkbox" data-s="${k}" ${on ? 'checked' : ''}><span></span></label>`;
  $('#main').innerHTML = `<div class="page"><div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="set-back" title="Back">${icon('back')}</button><div><h1>Settings</h1></div></div>
    <div class="section-title" data-sec="look">Look</div>
    <div class="card">
      <div class="setting"><div><div class="t">App language</div><div class="d">Translations of the app's own words. Lyrics and dictionaries don't change.</div></div><div class="c"><select class="input notr" id="ui-lang" style="width:220px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${st.ui_lang === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Theme</div></div><div class="c"><div class="seg" id="theme">${['auto', 'light', 'dark'].map(t => `<button data-v="${t}" class="${st.theme === t ? 'on' : ''}">${{ auto: 'Follow Windows', light: 'Light', dark: 'Kurogoma (dark)' }[t]}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Flavour</div><div class="d">The app's colours, each like a kind of mochi</div></div><div class="c"><div class="pal-row" id="palette">${PALETTES.map(([k, l, c, , m]) => `<button class="pal ${(st.palette || 'sakura') === k && !st.accent_custom ? 'on' : ''}" data-v="${k}" title="${l}"><i style="background:linear-gradient(180deg, ${m} 0 62%, ${c} 62%)"></i>${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Your own colour</div><div class="d">Instead of the flavour's colour, for buttons and highlights</div></div><div class="c" style="gap:10px"><input type="color" id="acc-custom" value="${st.accent_custom || '#e2587a'}" style="width:46px;height:34px;border:0;background:none;cursor:pointer">${st.accent_custom ? `<button class="btn small" id="acc-reset">Use the flavour's colour</button>` : ''}</div></div>
      <div class="setting"><div><div class="t">Roundness</div><div class="d">How soft the corners are</div></div><div class="c" style="width:260px"><input type="range" min="0.6" max="1.6" step="0.1" value="${st.roundness ?? 1.2}" id="round"><span class="mono" id="roundv" style="width:46px">${Math.round((st.roundness ?? 1.2) * 100)}%</span></div></div>
      <div class="setting"><div><div class="t">Song names</div><div class="d">On the cards and song pages: in the native script (kana and kanji, Chinese characters, hangul), in the alphabet, or both. Set a song's names in its menu › Edit the details.</div></div>
        <div class="c"><select class="input" id="song-names" style="width:260px">${[['both', 'Both (native script first)'], ['latin_first', 'Both (alphabet first)'], ['native', 'Only the native script'], ['latin', 'Only the alphabet']].map(([k, l]) => `<option value="${k}" ${(st.song_names || 'both') === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Text size</div><div class="d">Lyrics and cards</div></div><div class="c" style="width:260px"><input type="range" min="80" max="140" step="5" value="${st.font_size}" id="fs"><span class="mono" id="fsv" style="width:46px">${st.font_size}%</span></div></div>
    </div>
    <div class="section-title" data-sec="languages">${tr('Your languages')}</div>
    <div class="card">
      <div class="setting"><div><div class="t">${tr('Learning from')}</div><div class="d">${tr('Meanings, translations and new cards are written in this language. It starts as the app language; changing it here leaves the app language as it is.')}</div><div class="d" id="mean-step"></div></div>
        <div class="c"><select class="input notr" id="base-lang" style="width:220px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${baseLang() === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">${tr("I'm learning")}</div><div class="d">${tr('Home, the Library and new songs start with these languages; the others stay one click away.')}</div></div>
        <div class="c"><div class="chips" id="learn-langs">${allLangs().map(c => `<button class="chip ${learnLangs().includes(c) ? 'on' : ''}" data-l="${c}">${LANG_LABEL[c]}</button>`).join('')}</div></div></div>
    </div>
    <div class="section-title" data-sec="lyrics">Lyrics</div>
    <div class="card">
      ${S.boot.languages.map(l => `<div class="setting"><div><div class="t">${LANG_LABEL[l.code]} ${(LANG_NAME[l.code] || l.name) !== LANG_LABEL[l.code] ? `<span class="faint">${LANG_NAME[l.code] || l.name}</span>` : ''}</div><div class="d">${tr('The speed its songs and clips start at, keeping the key. Readings and romanization are in the lyrics look below.')}</div></div>
        <div class="c"><label class="row faint" style="gap:8px;margin-left:14px" title="${tr('The speed its songs and clips start at')}">${tr('Speed')} <select class="input small" data-lspeed="${l.code}" style="width:84px">${SPEEDS.map(v => `<option value="${v}" ${langSpeed(l.code) === v ? 'selected' : ''}>${Math.round(v * 100)}%</option>`).join('')}</select></label></div></div>`).join('')}
      <div class="setting"><div><div class="t">Karaoke highlighting</div><div class="d">Light up each word as it's sung. Most precise on transcribed songs; on pasted lyrics and subtitles it's an estimate.</div></div><div class="c">${sw('karaoke', st.karaoke)}</div></div>
      <div class="setting"><div><div class="t">Look for synced lyrics on LRCLIB</div><div class="d">After a transcription, tell me when LRCLIB has the song's lyrics</div></div><div class="c">${sw('check_lrclib', st.check_lrclib)}</div></div>
    </div>
    <div class="section-title" data-sec="lyricslook">${tr('Lyrics look')}</div>
    <div class="card" id="look-set"></div>
    <div class="section-title" data-sec="sites">Lyrics sites</div>
    <div class="card"><div class="muted" style="margin:4px 4px 10px">Searched from a song's Lyrics → Lyrics sites. Sites change their pages and some turn away automatic visits, so switch off the ones that don't work for you, and add the ones you use.</div>
      <div id="sites"></div><div class="row" style="margin-top:12px"><button class="btn tonal" id="site-add">${icon('plus', 18)} Add a site</button><button class="btn" id="site-reset">Restore the suggestions</button></div></div>
    <div class="section-title" data-sec="transcription">Transcription</div>
    <div class="card">
      <div class="setting"><div><div class="t">Speech model</div><div class="d">Downloads once, the first time it's used</div></div><div class="c"><select class="input" id="model" style="width:390px">${S.boot.models.map(m => `<option value="${m.id}" ${m.id === st.model ? 'selected' : ''}>${modelLabel(m)}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Songs at a time</div><div class="d">One at a time finishes each song sooner; the rest wait in line (their audio still downloads meanwhile). Several at once share the processor, so each one takes longer.</div></div>
        <div class="c"><div class="seg" id="parallel">${[1, 2, 3].map(n => `<button data-v="${n}" class="${(+st.parallel || 1) === n ? 'on' : ''}">${n === 1 ? 'One at a time' : n + ' at once'}</button>`).join('')}</div></div></div>
      ${isMac() ? '' : `<div class="setting"><div><div class="t">Graphics card</div><div class="d">${gpu.ready ? 'NVIDIA support is installed. Transcriptions use the graphics card when it can.' : gpu.nvidia ? 'An NVIDIA card was found. Setting it up (about 1.5 GB) makes transcriptions and clean vocals several times faster.' : 'Transcription runs on the processor. NVIDIA cards can be set up for speed.'}</div><div class="d" id="gpu-step"></div></div>
        <div class="c">${gpu.ready ? `<div class="seg" id="gpu">${['auto', 'off'].map(v => `<button data-v="${v}" class="${(st.gpu || 'auto') === v ? 'on' : ''}">${v === 'auto' ? 'Use it' : 'Don\'t use it'}</button>`).join('')}</div>` : `<button class="btn tonal" id="gpu-install" ${gpu.busy ? 'disabled' : ''}>${icon('chip', 18)} Set up graphics card</button>`}</div></div>`}
      <div class="setting"><div><div class="t">${tr('Precise lyric timing')}</div><div class="d">${tr('Once a song has its karaoke version, each syllable of the lyrics is placed where it\'s sung in the singer\'s voice (a forced-alignment model, about 355 MB, downloaded the first time). Lines it isn\'t sure about keep their usual timing.')}</div><div class="d" id="align-step"></div></div><div class="c">${sw('precise_timing', st.precise_timing ?? true)}</div></div>
      <div class="setting"><div><div class="t">Clean vocals</div><div class="d">Separates the voice from the music before transcribing, in the background, for better lyrics and karaoke timing. ${isMac() ? 'On a Mac it runs on the processor: it works, but takes a while for each song.' : 'Needs a powerful graphics card to be fast (an NVIDIA card set up above); on the processor it works, but much more slowly.'}</div><div class="d" id="voc-step"></div></div>
        <div class="c" id="voc-c"></div></div>
    </div>
    <div class="section-title" data-sec="video">Video</div>
    <div class="card">
      <div class="setting"><div><div class="t">Download songs with their video</div><div class="d">Off: songs are downloaded as sound only (smaller)</div></div><div class="c">${sw('song_video', st.song_video)}</div></div>
      <div class="setting"><div><div class="t">Open songs in</div><div class="d">Each song can switch with its Video / Audio button</div></div><div class="c"><div class="seg" id="song-view">${[['video', 'Video'], ['audio', 'Audio']].map(([k, l]) => `<button data-v="${k}" class="${(st.song_view || 'video') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Video quality</div><div class="d">For songs and clips. Higher looks better and takes more space</div></div><div class="c"><div class="seg" id="vq">${[480, 720, 1080].map(q => `<button data-v="${q}" class="${+st.video_quality === q ? 'on' : ''}">${q}p</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Use people-made subtitles when a video has them</div><div class="d">More accurate than writing them down from the sound, and already timed</div></div><div class="c">${sw('prefer_subs', st.prefer_subs)}</div></div>
      <div class="setting"><div><div class="t">Pause after each line</div><div class="d">Also with P while watching</div></div><div class="c">${sw('auto_pause', st.auto_pause)}</div></div>
    </div>
    <div class="section-title" data-sec="karaoke">Karaoke and microphone</div>
    <div class="card" id="mic-set"></div>
    <div class="section-title" data-sec="translations">Translations</div>
    <div class="card">
      <div class="muted" style="font-size:13.5px;margin-bottom:6px">${TR_NOTE}</div>
      <div class="setting"><div><div class="t">Translate with</div><div class="d">The service used by default; each song can switch with its Translation button</div></div><div class="c"><div class="seg" id="tr-def">${[['deepl', 'DeepL'], ['ms', 'Microsoft'], ['llm', 'Local AI']].map(([k, l]) => `<button data-v="${k}" class="${(st.tr_default || 'deepl') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">${tr('Translate into')}</div><div class="d">${tr('The language you learn from (Settings › Your languages). Each song can also switch to English with its Translation button.')}</div></div><div class="c">${baseLang() === 'en' ? `<div class="seg" id="dl-target">${[['EN-US', 'English (US)'], ['EN-GB', 'English (UK)']].map(([k, l]) => `<button data-v="${k}" class="${(st.deepl_target === 'EN-GB' ? 'EN-GB' : 'EN-US') === k ? 'on' : ''}">${l}</button>`).join('')}</div>` : `<span class="notr">${UI_LANGS.find(([c]) => c === baseLang())[1]}</span>`}</div></div>
      <div class="setting"><div><div class="t">Translate new songs and clips automatically</div><div class="d">Off: translate a song when you pick a service on its Translation button</div></div><div class="c">${sw('deepl_auto', st.deepl_auto)}</div></div>
    </div>
    <div class="card">
      <h2>Local AI (Ollama)</h2><div class="muted" style="font-size:13.5px">${TR_INFO.llm.what}</div>${trInfoHtml('llm')}
      <div class="setting"><div><div class="t">Ollama</div><div class="d" id="llm-state">Checking…</div><div class="d" id="llm-step"></div></div><div class="c" id="llm-actions"></div></div>
      <div class="setting"><div><div class="t">Model</div><div class="d">${LLM_CHOICES.map(([id, l, d]) => `<b>${l}</b> <span>${d}</span>`).join('<br>')}</div></div>
        <div class="c"><input class="input" id="llm-model" value="${esc(st.llm_model || 'qwen3:8b')}" list="llm-models" style="width:200px"><datalist id="llm-models"><option value="qwen3:8b"><option value="qwen3:14b"><option value="qwen3:4b"></datalist></div></div>
    </div>
    <div class="card">
      <h2>Microsoft Translator</h2><div class="muted" style="font-size:13.5px">${TR_INFO.ms.what}</div>${trInfoHtml('ms')}
      <ol class="tr-steps"><li>Sign in to the Azure portal (or create a free Azure account).</li><li>Create a resource: search for Translator, and pick the Free F0 pricing tier.</li><li>Open the new resource › Keys and Endpoint, and copy KEY 1 and the Location/Region here.</li></ol>
      <div class="row" style="gap:8px;margin:2px 0 6px"><button class="btn small tonal" data-open="https://portal.azure.com/">${icon('globe', 15)} Azure portal</button><button class="btn small" data-open="https://azure.microsoft.com/pricing/details/translator/">Prices</button></div>
      <div class="setting"><div><div class="t">Key and region</div><div class="d" id="ms-state"></div></div>
        <div class="c"><input class="input" id="ms-key" type="password" value="${esc(st.ms_key)}" placeholder="Key" style="width:240px"><input class="input" id="ms-region" value="${esc(st.ms_region)}" placeholder="Region, e.g. westeurope" style="width:180px"><button class="btn" id="ms-test">Test</button></div></div>
    </div>
    <div class="card">
      <h2>DeepL</h2><div class="muted" style="font-size:13.5px">${TR_INFO.deepl.what}</div>${trInfoHtml('deepl')}
      <ol class="tr-steps"><li>On DeepL's API page, sign up for the free API plan (not the DeepL Translator app plans).</li><li>Open your account › API Keys and copy the key here.</li></ol>
      <div class="row" style="gap:8px;margin:2px 0 6px"><button class="btn small tonal" data-open="https://www.deepl.com/pro-api">${icon('globe', 15)} DeepL API</button><button class="btn small" data-open="https://support.deepl.com/hc/en-us/articles/360021200939">Plans and limits</button></div>
      <div class="setting"><div><div class="t">API key</div><div class="d" id="dl-usage"></div></div>
        <div class="c"><input class="input" id="dl-key" type="password" value="${esc(st.deepl_key)}" placeholder="xxxxxxxx-…:fx" style="width:300px"><button class="btn" id="dl-test">Test</button></div></div>
    </div>
    <div class="section-title" data-sec="standout">Stand-out words</div>
    <div class="card">
      ${S.boot.languages.map(l => `<div class="setting"><div><div class="t"><span lang="${l.code}">${l.native}</span> level</div></div><div class="c"><select class="input" data-level="${l.code}" style="width:330px">${S.boot.levels.map(([k, lab]) => `<option value="${k}" ${st.level[l.code] === k ? 'selected' : ''}>${esc(lab)}</option>`).join('')}</select></div></div>`).join('')}
      <div class="setting"><div><div class="t">Words to pick per song</div></div><div class="c" style="width:260px"><input type="range" min="4" max="30" value="${st.picks}" id="picks"><span class="mono" id="pv" style="width:30px">${st.picks}</span></div></div>
      <div class="setting"><div><div class="t">Suggest names</div><div class="d">People and places mentioned in songs</div></div><div class="c">${sw('include_names', st.include_names)}</div></div>
    </div>
    <div class="section-title" data-sec="review">Review</div>
    <div class="card">
      <div class="setting"><div><div class="t">New cards per day</div></div><div class="c" style="width:260px"><input type="range" min="0" max="100" step="5" value="${st.new_per_day}" id="npd"><span class="mono" id="npdv" style="width:30px">${st.new_per_day}</span></div></div>
      <div class="setting"><div><div class="t">Space out cards of the same word</div><div class="d">Once you've seen a word today, its other cards (other card types, other lyrics it was saved from) wait until tomorrow.</div></div><div class="c">${sw('bury_siblings', st.bury_siblings !== false)}</div></div>
      <div class="setting"><div><div class="t">How much to remember</div><div class="d">Higher means more reviews. 90% is a good balance.</div></div><div class="c" style="width:260px"><input type="range" min="80" max="97" value="${Math.round(st.retention * 100)}" id="ret"><span class="mono" id="retv" style="width:40px">${Math.round(st.retention * 100)}%</span></div></div>
      <div class="setting"><div><div class="t">Card types for new decks</div></div><div class="c"><div class="chips" id="defkinds">${Object.entries(S.boot.kinds).filter(([k]) => S.boot.word_kinds.includes(k)).map(([k, l]) => `<button class="chip ${st.kinds.includes(k) ? 'on' : ''}" data-k="${k}">${esc(l)}</button>`).join('')}</div></div></div>
    </div>
    <div class="section-title" data-sec="anki">Anki</div>
    <div class="card">
      <div class="setting"><div><div class="t">AnkiConnect address</div><div class="d">Anki needs to be open with the AnkiConnect add-on</div></div><div class="c"><input class="input" id="aurl" value="${esc(st.anki_url)}" style="width:260px"><button class="btn" id="atest">Test</button></div></div>
      <div class="setting"><div><div class="t">Count a word as known in Anki after</div><div class="d">Used when syncing and when bringing words from Anki</div></div><div class="c"><select class="input" id="akd" style="width:160px">${[7, 14, 21, 30, 60].map(n => `<option ${+st.anki_known_days === n ? 'selected' : ''} value="${n}">${n} days</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Save exported decks to</div><div class="d mono">${esc(st.export_folder || 'Downloads')}</div></div><div class="c"><button class="btn" id="expf">${icon('folder', 18)} Change</button></div></div>
    </div>
    <div class="section-title" data-sec="dicts">Dictionaries</div>
    <div class="card">
      ${Object.entries(S.boot.dicts).map(([c, d]) => `<div class="setting"><div style="min-width:0"><div class="t"><span lang="${c}">${LANG_LABEL[c]}</span> <span class="faint" style="font-weight:500">${LANG_NAME[c]}</span></div>
        <div class="d">Built in: ${d.installed ? `${esc(d.source)} · ${(d.entries || 0).toLocaleString()} entries` : 'missing'}</div>
        <div class="d">${d.extra ? `Looked up first: ${esc(d.extra.source)} · ${(d.extra.entries || 0).toLocaleString()} entries` : 'Add the Wiktionary dictionary for fuller meanings' + (c === 'ko' ? ' (recommended for Korean)' : '') + '.'}</div>
        <div class="d" id="dict-step-${c}"></div></div>
        <div class="c">${d.extra ? `<button class="btn small" data-dict-rm="${c}">Remove</button>` : `<button class="btn small tonal" data-dict-dl="${c}">${icon('download', 16)} Wiktionary</button>`}
          <button class="btn small" data-dict-imp="${c}" title="Import a Yomitan dictionary (.zip)">${icon('upload', 16)} Yomitan .zip</button></div></div>`).join('')}
    </div>
    <div class="section-title" data-sec="storage">Storage</div>
    <div class="card" id="storage-set"><div class="muted">Measuring…</div></div>
    <div class="section-title" data-sec="backup">Backup</div>
    <div class="card">
      <div class="setting"><div><div class="t">Make a backup</div><div class="d">One file with your songs list, lyrics, decks and cards, playlists, settings, covers and takes, saved in the export folder.</div>
        <label class="row" style="gap:8px;margin-top:8px;cursor:pointer"><input type="checkbox" id="bk-media"> <span class="d" style="margin:0">Include the songs' sound and videos (much larger; otherwise they download again after a restore)</span></label><div class="d" id="bk-step"></div></div>
        <div class="c"><button class="btn tonal" id="bk-make">${icon('download', 18)} Make a backup</button></div></div>
      <div class="setting"><div><div class="t">Restore a backup</div><div class="d">Replaces your library with the one in the backup, the next time Kashimochi starts. The library you have now is kept aside, in a folder next to it.</div></div>
        <div class="c"><button class="btn" id="bk-restore">${icon('upload', 18)} Restore…</button><input type="file" id="bk-file" accept=".zip" hidden></div></div>
    </div>
    <div class="section-title" data-sec="about">About</div>
    <div class="card">
      <div class="setting"><div class="row" style="gap:14px;align-items:center"><img src="logo.svg" alt="" style="width:52px;height:52px"><div><div class="t">Kashimochi ${S.boot.version}</div><div class="d">${tr('Lyrics that stick. Learn the words, sing the song.')}</div></div></div></div>
      <div class="setting"><div><div class="t">${tr('Updates')}</div><div class="d" id="upd-step">${S.boot.settings.update_check ? 'Checks for a new version once a day.' : 'Automatic update checks are off.'}</div></div><div class="c"><button class="btn small" id="upd">Check for updates</button>${sw('update_check', st.update_check)}</div></div>
      <div class="setting"><div><div class="t">Downloader (yt-dlp)</div><div class="d" id="ytv">Sites change often; if songs stop downloading, update it.</div></div><div class="c"><button class="btn small" id="ytu">${icon('download', 16)} Update</button></div></div>
      <div class="setting"><div><div class="t">Something not working?</div><div class="d">Copy a report (versions and the end of the log — no keys or personal paths) to paste into a bug report.</div></div><div class="c"><button class="btn small" id="rep">Copy a report</button><button class="btn small" id="logs">Open the log</button></div></div>
      <div class="setting"><div><div class="t">Free and open source</div><div class="d">Kashimochi is free software under the GNU GPL v3. Its code, releases and bug reports are on GitHub.</div></div><div class="c"><button class="btn small" id="gh">GitHub</button></div></div>
      <div class="setting"><div><div class="t">Credits and licenses</div><div class="d">The programs, packages and dictionaries Kashimochi is built on.</div></div><div class="c"><button class="btn small" id="credits">Show</button></div></div>
      <div class="setting"><div><div class="t">Welcome tour</div><div class="d">The first-run setup: languages, speech model, translations.</div></div><div class="c"><button class="btn small" id="tour">Run it again</button></div></div>
      <div class="faint" style="font-size:13px;margin-top:10px">Dictionaries: JMdict (EDRDG, CC BY-SA 4.0), CC-CEDICT (MDBG, CC BY-SA 4.0), Kengdic (MPL 2.0); Wiktionary data via kaikki.org and kaikki-to-yomitan (CC BY-SA).</div>
      <div class="faint" style="font-size:13px;margin-top:10px">Word frequencies from wordfreq (CC BY-SA 4.0). Transcription with Whisper (OpenAI) through faster-whisper. Downloads with yt-dlp.</div></div>
  </div>`;
  const save = async v => { S.boot.settings = await api('settings_update', { values: v }); applyTheme(); };
  drawMeanings();
  $('#base-lang').onchange = async e => { await save({ base_lang: e.target.value === S.boot.settings.ui_lang ? '' : e.target.value }); baseChanged(); };
  $$('#learn-langs .chip').forEach(b => b.onclick = async () => {
    const on = learnLangs().includes(b.dataset.l), next = on ? learnLangs().filter(c => c !== b.dataset.l) : [...learnLangs(), b.dataset.l];
    if (!next.length) return toast(tr('Keep at least one language.'));
    await save({ learn_langs: next.length === allLangs().length ? [] : allLangs().filter(c => next.includes(c)) });
    $$('#learn-langs .chip').forEach(x => x.classList.toggle('on', learnLangs().includes(x.dataset.l)));
    S.libFilter = null;
  });
  $$('#theme button').forEach(b => b.onclick = () => { $$('#theme button').forEach(x => x.classList.toggle('on', x === b)); save({ theme: b.dataset.v }); });
  $$('#palette .pal').forEach(b => b.onclick = async () => { await save({ palette: b.dataset.v, accent_custom: '' }); pageSettings(); });
  $('#acc-custom').onchange = async e => { await save({ accent_custom: e.target.value }); pageSettings(); };
  $('#acc-reset')?.addEventListener('click', async () => { await save({ accent_custom: '' }); pageSettings(); });
  $('#round').oninput = e => { document.documentElement.style.setProperty('--round', e.target.value); $('#roundv').textContent = Math.round(e.target.value * 100) + '%'; };
  $('#round').onchange = e => save({ roundness: +e.target.value });
  $$('[data-s]').forEach(i => i.onchange = () => save({ [i.dataset.s]: i.checked }));
  $('#ui-lang').onchange = async e => { await save({ ui_lang: e.target.value }); location.reload(); };
  drawSites();
  // the downloader: up to date, or a newer version to update to
  const ytShow = r => {
    if (!$('#ytv')) return;
    const b = $('#ytu');
    if (r.newer) { $('#ytv').textContent = tr('Version {v}. A newer version ({n}) is out: update it if songs stop downloading.').replace('{v}', r.version).replace('{n}', r.latest); b.style.display = ''; }
    else if (r.latest) { $('#ytv').innerHTML = `${esc(tr('Version {v}.').replace('{v}', r.version))} <span class="tag good">${icon('check', 13)} ${esc(tr('Up to date'))}</span>`; b.style.display = 'none'; }
    else { $('#ytv').textContent = tr('Version {v}. Sites change often; if songs stop downloading, update it.').replace('{v}', r.version || '?'); b.style.display = ''; }
  };
  api('ytdlp_check').then(ytShow).catch(() => { });
  $('#ytu').onclick = async () => { const b = $('#ytu'); b.disabled = true; b.textContent = tr('Updating…'); const r = await call('update_ytdlp'); b.disabled = false; b.innerHTML = `${icon('download', 16)} ${tr('Update')}`; if (r) { toast(r.message); api('ytdlp_check').then(ytShow).catch(() => { }); } };
  $('#upd').onclick = () => checkUpdate(true);
  $('#rep').onclick = async () => { const r = await api('problem_report'); try { await navigator.clipboard.writeText(r.text); toast('Report copied. Paste it into your bug report.'); } catch { sheet(`<h2>Problem report</h2><textarea class="input" style="min-height:360px" readonly>${esc(r.text)}</textarea><div class="actions"><button class="btn" data-close>Close</button></div>`, { wide: true }); } };
  $('#logs').onclick = () => api('open_logs');
  $('#tour').onclick = () => setupWizard();
  $('#gh').onclick = () => api('open_url', { url: 'https://github.com/Skyl3t-tech/Kashimochi' });
  $('#credits').onclick = async () => { const r = await api('notices'); sheet(`<div class="md notr">${mdLite(r.text) || 'THIRD_PARTY_NOTICES.md is missing.'}</div><div class="actions"><button class="btn" data-close>Close</button></div>`, { wide: true }); };
  $('#site-add').onclick = () => siteSheet();
  $('#site-reset').onclick = async () => { S.boot.settings = await api('settings_update', { values: { lyric_sites: null } }); drawSites(); };
  lookSettings($('#look-set'));
  $$('[data-lspeed]').forEach(i => i.onchange = async () => { S.boot.settings = await api('settings_update', { values: { lang_speed: { ...(S.boot.settings.lang_speed || {}), [i.dataset.lspeed]: +i.value } } }); });
  const slider = (id, out, key, f = x => +x, label = x => x) => { $(id).oninput = e => $(out).textContent = label(e.target.value); $(id).onchange = e => save({ [key]: f(e.target.value) }); };
  slider('#fs', '#fsv', 'font_size', x => +x, x => x + '%');
  slider('#picks', '#pv', 'picks');
  slider('#npd', '#npdv', 'new_per_day');
  slider('#ret', '#retv', 'retention', x => x / 100, x => x + '%');
  $('#model').onchange = e => save({ model: e.target.value });
  const showUsage = async () => { if (!S.boot.settings.deepl_key) return; const u = await api('deepl_usage'); $('#dl-usage').textContent = u.ok ? `Used so far: ${u.used.toLocaleString()} of ${u.limit.toLocaleString()} characters.` : u.error; };
  $$('[data-open]').forEach(b => b.onclick = () => api('open_url', { url: b.dataset.open }));
  $('#dl-key').onchange = async e => { await save({ deepl_key: e.target.value.trim() }); showUsage(); };
  $('#dl-test').onclick = async () => { await save({ deepl_key: $('#dl-key').value.trim() }); const u = await api('deepl_usage'); toast(u.ok ? 'DeepL is connected.' : u.error, u.ok ? '' : 'bad'); showUsage(); };
  $$('#dl-target button').forEach(b => b.onclick = () => { $$('#dl-target button').forEach(x => x.classList.toggle('on', x === b)); save({ deepl_target: b.dataset.v }); });
  showUsage();
  $$('#tr-def button').forEach(b => b.onclick = () => { $$('#tr-def button').forEach(x => x.classList.toggle('on', x === b)); save({ tr_default: b.dataset.v }); });
  $('#ms-test').onclick = async () => { await save({ ms_key: $('#ms-key').value.trim(), ms_region: $('#ms-region').value.trim() }); const r = await api('ms_test'); $('#ms-state').textContent = r.ok ? `Connected. 안녕하세요 → "${r.sample}"` : r.error; toast(r.ok ? 'Microsoft Translator is connected.' : r.error, r.ok ? '' : 'bad'); };
  $('#ms-key').onchange = e => save({ ms_key: e.target.value.trim() });
  $('#ms-region').onchange = e => save({ ms_region: e.target.value.trim() });
  $('#llm-model').onchange = async e => { await save({ llm_model: e.target.value.trim() || 'qwen3:8b' }); drawLlm(); };
  drawLlm();
  $('#song-names').onchange = e => save({ song_names: e.target.value });
  $$('#song-view button').forEach(b => b.onclick = () => { $$('#song-view button').forEach(x => x.classList.toggle('on', x === b)); save({ song_view: b.dataset.v }); });
  $$('#vq button').forEach(b => b.onclick = () => { $$('#vq button').forEach(x => x.classList.toggle('on', x === b)); save({ video_quality: +b.dataset.v }); });
  $$('#parallel button').forEach(b => b.onclick = () => { $$('#parallel button').forEach(x => x.classList.toggle('on', x === b)); save({ parallel: +b.dataset.v }); });
  $$('[data-level]').forEach(s => s.onchange = () => save({ level: { ...S.boot.settings.level, [s.dataset.level]: s.value } }));
  $$('#defkinds .chip').forEach(c => c.onclick = () => { c.classList.toggle('on'); save({ kinds: $$('#defkinds .chip.on').map(x => x.dataset.k) }); });
  drawVocals();
  $('#gpu-install') && ($('#gpu-install').onclick = async () => { await call('install_gpu'); $('#gpu-install').disabled = true; $('#gpu-step').textContent = 'Starting…'; });
  $$('#gpu button').forEach(b => b.onclick = () => { $$('#gpu button').forEach(x => x.classList.toggle('on', x === b)); save({ gpu: b.dataset.v }); });
  $('#aurl').onchange = e => save({ anki_url: e.target.value.trim() });
  $('#akd').onchange = e => save({ anki_known_days: +e.target.value });
  $('#atest').onclick = async () => { await save({ anki_url: $('#aurl').value.trim() }); const r = await api('anki_status'); toast(r.ok ? `Connected (AnkiConnect ${r.version}).` : r.error, r.ok ? '' : 'bad'); };
  $$('[data-dict-dl]').forEach(b => b.onclick = async () => { await call('dict_download', { lang: b.dataset.dictDl }); b.disabled = true; $('#dict-step-' + b.dataset.dictDl).textContent = 'Starting…'; });
  $$('[data-dict-rm]').forEach(b => b.onclick = async () => { await call('dict_remove', { lang: b.dataset.dictRm }); await reloadBoot(); pageSettings(); });
  $$('[data-dict-imp]').forEach(b => b.onclick = () => {
    const inp = document.createElement('input'); inp.type = 'file'; inp.accept = '.zip';
    inp.onchange = async () => { const f = inp.files[0]; if (!f) return; $('#dict-step-' + b.dataset.dictImp).textContent = 'Building the dictionary…';
      const tok = await upload(f); try { const r = await call('dict_import', { token: tok, lang: b.dataset.dictImp }); toast(`Dictionary added: ${r.entries.toLocaleString()} entries.`); await reloadBoot(); pageSettings(); } catch (e) { $('#dict-step-' + b.dataset.dictImp).textContent = ''; } };
    inp.click(); });
  $('#expf').onclick = async () => { const f = await api('pick_folder'); if (f) { await save({ export_folder: f }); pageSettings(); } };
  // back to where you were in the section you came from
  $('#set-back').onclick = () => { const l = (S.lastPage || {})[S.sec]; go(l ? l.page : (S.sec === 'karaoke' ? 'karaoke' : 'home'), l ? l.params : {}); };
  drawMicSettings();
  drawStorage();
  $('#bk-make').onclick = async () => { $('#bk-make').disabled = true; $('#bk-step').textContent = tr('Making the backup…'); try { await api('export_backup', { media: $('#bk-media').checked }); } catch (e) { toast(e.message, 'bad'); $('#bk-make').disabled = false; } };
  $('#bk-restore').onclick = () => $('#bk-file').click();
  $('#bk-file').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    toast('Checking the backup…');
    try {
      const r = await api('restore_backup', { token: await upload(f) });
      const sh = sheet(`<h2>Ready to restore</h2><p class="muted">${tr('Backup from {x}.').replace('{x}', new Date(r.created * 1000).toLocaleString())} ${tr('It replaces your library when Kashimochi starts again. The library you have now is kept aside.')}</p>
        <div class="actions"><button class="btn" id="rs-cancel">Cancel the restore</button><button class="btn primary" id="rs-quit">Close Kashimochi now</button></div>`);
      $('#rs-cancel', sh.el).onclick = async () => { await api('cancel_restore'); sh.close(); toast('Restore cancelled.'); };
      $('#rs-quit', sh.el).onclick = async () => { const ok = await api('quit_now'); if (!ok) toast('Close Kashimochi and open it again to finish.'); };
    } catch (err) { toast(err.message, 'bad'); }
    e.target.value = '';
  };
  settingsTabs();
}

// ================================================================ start
(async function start() {
  hydrate();
  try { await reloadBoot(); await loadI18n(S.boot.settings.ui_lang); translateTree(document.body); } catch (e) { document.body.innerHTML = `<div class="empty">Couldn't start: ${esc(e.message)}</div>`; return; }
  connectEvents();
  const origGo = go;
  window.go = (p, params) => { S.prevPage = !['song', 'sreview'].includes(S.page) ? S.page : S.prevPage; origGo(p, params); };  // a song's own pages don't count as where you came from
  go(S.boot.settings.section === 'karaoke' ? 'karaoke' : 'home');
  refreshBadge();
  if (!S.boot.settings.setup_done || sessionStorage.getItem('lyricards-wz') != null) setupWizard();
  else if (!S.boot.settings.section_asked) askSection();
  else if (S.boot.settings.update_check) checkUpdate(false);
})();

// Settings › Storage: what the app keeps, and ways to free space
const fmtBytes = b => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.round(b / 1e3) + ' KB';
async function drawStorage() {
  const box = $('#storage-set'); if (!box) return;
  let st; try { st = await api('storage'); } catch (e) { box.innerHTML = `<div class="muted">${esc(e.message)}</div>`; return; }
  const by = Object.fromEntries(st.map(x => [x.key, x])), folder = by.folder?.path;
  const label = { audio: ['Songs\' sound', ''], videos: ['Videos', ''], karaoke: ['Karaoke versions', 'The music without the singer, the separated voice, the melody'],
    keys: ['Prepared keys', 'Other keys of the karaoke versions, made ahead so changing key is instant'], vocals: ['Separated voices', 'Used to transcribe and time the lyrics; made again when needed'],
    takes: ['Takes and mixes', 'Your recordings'], models: ['Speech and voice models', ''], dicts: ['Dictionaries', ''] };
  const total = st.filter(x => x.bytes).reduce((a, x) => a + x.bytes, 0);
  box.innerHTML = `<div class="setting"><div><div class="t">${tr('In all: {x}').replace('{x}', fmtBytes(total))}</div><div class="d notr">${esc(folder || '')}</div></div>
      <div class="c"><button class="btn small" id="sto-open">${icon('folder', 15)} Open the folder</button></div></div>
    ${Object.keys(label).map(k => `<div class="setting"><div><div class="t">${tr(label[k][0])}</div>${label[k][1] ? `<div class="d">${tr(label[k][1])}</div>` : ''}</div>
      <div class="c"><span class="mono faint">${fmtBytes(by[k]?.bytes || 0)}</span>
        ${k === 'keys' && by.keys?.bytes ? `<button class="btn small" data-clean="keys">Remove</button>` : ''}
        ${k === 'vocals' && by.vocals?.bytes ? `<button class="btn small" data-clean="vocals">Remove</button>` : ''}
        ${k === 'karaoke' && by.karaoke?.bytes ? `<button class="btn small" data-clean="old" title="Karaoke versions of songs not sung in 60 days (made again when you sing them)">Remove unsung</button>` : ''}</div></div>`).join('')}
    <div class="d" style="margin-top:10px">To make one song again (its timing, melody, translation… or all of it), use Re-analyze song in its menu.</div>`;
  hydrate(box);
  $('#sto-open').onclick = () => folder && api('show_in_folder', { path: folder + (folder.includes('\\') ? '\\library.db' : '/library.db') });
  $$('[data-clean]', box).forEach(b => b.onclick = async () => {
    const what = b.dataset.clean;
    const msg = { keys: ['Remove the prepared keys?', 'Each song keeps the key you sing it in; the others are made again when you change key.'],
      vocals: ['Remove the separated voices?', 'They are made again when a song is transcribed or timed again.'],
      old: ['Remove the karaoke versions of songs not sung in 60 days?', 'They are made again when you sing those songs.'] }[what];
    if (!(await confirmSheet(msg[0], msg[1], 'Remove', true))) return;
    const r = await call('cleanup', { what });
    toast(tr('{x} freed.').replace('{x}', fmtBytes(r.freed)));
    drawStorage();
  });
}
S.listeners.backup = [m => {
  const el = $('#bk-step');
  if (m.done) { toast('The backup is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: m.path }) }); if (el) el.textContent = ''; $('#bk-make') && ($('#bk-make').disabled = false); }
  else if (m.error) { toast(m.error, 'bad'); if (el) el.textContent = ''; $('#bk-make') && ($('#bk-make').disabled = false); }
  else if (el) el.textContent = `${tr('Making the backup…')} ${Math.round((m.progress || 0) * 100)}%`;
}];
// Re-analyze song: choose what to make again; "Everything" is the former Start over
const REANALYZE = [
  ['timing', 'Lyric timing', 'Listens to the singing again and moves each line and word to where it\'s sung. Timings you set by hand and the sync are replaced.'],
  ['melody', 'Melody, tempo and key', 'Hears the melody again from the voice, with the tempo and key. Notes you edited are replaced.'],
  ['words', 'Words', 'Splits the lines into words again and picks the stand-out words.'],
  ['translation', 'Translation', 'Translates the lyrics again.'],
  ['karaoke', 'Karaoke version', 'Takes the voice out again; the melody and timing follow.'],
];
function resetSong(s, after) {
  const ready = s.status === 'ready';
  const row = (k, t, d, on, off) => `<label class="setting" style="cursor:pointer"><div><div class="t">${esc(tr(t))}</div><div class="d">${esc(tr(d))}</div></div>
    <div class="c"><label class="switch"><input type="checkbox" data-ra="${k}" ${on ? 'checked' : ''} ${off ? 'disabled' : ''}><span></span></label></div></label>`;
  const sh = sheet(`<h2>${esc(tr('Re-analyze song'))}</h2><p class="muted">${esc(tr('Choose what to make again. Your cards, takes and playlists stay.'))}</p>
    ${REANALYZE.map(([k, t, d]) => row(k, t, d, ready && k === 'timing', !ready || (k === 'melody' && !s.kara))).join('')}
    ${row('all', 'Everything (start over)', 'Downloads the song again and makes its sound, video, lyrics, timings, translations and karaoke version as if it had just been added. Lyrics you pasted or edited are replaced.', !ready, !s.url)}
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ra-go">${esc(tr('Re-analyze'))}</button></div>`);
  const boxes = $$('[data-ra]', sh.el), all = boxes.find(b => b.dataset.ra === 'all');
  const sync = () => {
    boxes.forEach(b => { if (b !== all) b.closest('.setting').style.opacity = all.checked ? .45 : ''; });
    $('#ra-go', sh.el).className = 'btn ' + (all.checked ? 'danger' : 'primary');
    $('#ra-go', sh.el).disabled = !boxes.some(b => b.checked && !b.disabled);
  };
  boxes.forEach(b => b.onchange = () => { if (b !== all && b.checked) all.checked = false; if (b === all && b.checked) boxes.forEach(x => x !== all && (x.checked = false)); sync(); });
  sync();
  $('#ra-go', sh.el).onclick = async () => {
    sh.close();
    if (all.checked) {
      releaseSong(s.id);
      await call('reset_song', { id: s.id });
      toast('Starting over…');
      return after ? after() : go(S.sec === 'karaoke' ? 'karaoke' : 'library');
    }
    const parts = boxes.filter(b => b.checked && b !== all).map(b => b.dataset.ra);
    const r = await call('reanalyze_song', { id: s.id, parts });
    if (!r) return;
    toast(parts.includes('words') && parts.length === 1 ? 'The words are split again.' : 'Analyzing it again…');
    if (parts.includes('words') && S.page === 'song' && S.song?.song?.id === s.id) go('song', { id: s.id });
  };
}
// a deck being deleted: its card on the Decks page fills up, then goes
S.listeners.deck_delete = [m => {
  if (m.error) return toast(m.error, 'bad');
  if (m.done) { toast(tr('“{n}” is deleted.').replace('{n}', m.name || '')); if (S.page === 'decks') pageDecks(); return; }
  const c = $(`[data-del="${m.id}"]`); if (!c) return;
  $('[data-delbar]', c).style.width = (m.progress * 100) + '%';
  $('[data-delv]', c).textContent = Math.round(m.progress * 100) + '%';
}];
S.listeners.natural = [m => {
  const el = $('#nk-step');
  if (el && m.step) el.textContent = m.done || m.error ? m.step : `${m.step} · ${Math.round((m.progress || 0) * 100)}%`;
  // a song's key being sung by the guide voice: said when it starts and when it's in
  if (m.id && S.song?.song?.id === m.id) {
    if (m.busy && !m.progress) toast(tr('The guide voice is singing it in this key. It takes a while; the usual voice plays meanwhile.'), '', null, 6000);
    if (m.done) toast(tr('The guide voice is ready in this key.'));
  }
}];
S.listeners.align = [m => {
  const el = $('#align-step');
  if (el) el.textContent = m.done ? m.step : `${m.step} · ${Math.round((m.progress || 0) * 100)}%`;
  if (m.done) toast(tr('The lyric timing model is ready.'));
}];
S.listeners.reanalyze = [m => {
  if (m.error) return toast(m.error, 'bad');
  const done = { timing: 'The lyric timing is done.', melody: 'The melody, tempo and key are done.', translation: 'The translation is done.' }[m.part];
  if (done) toast(done);
  if (m.part === 'translation' && S.page === 'song' && S.song?.song?.id === m.id) go('song', { id: m.id });
}];

// the settings as a side menu: one part at a time
// Settings: a few groups in the side menu, each opening into the sections it holds
// Settings › Your languages: where the word meanings in the language learnt from come from
async function drawMeanings() {
  const el = $('#mean-step'); if (!el) return;
  const m = await api('meanings_status').catch(() => null);
  if (!m || !m.pairs.length) { el.textContent = ''; return; }
  const name = UI_LANGS.find(([c]) => c === m.base)[1];
  const parts = m.pairs.map(p => `${LANG_LABEL[p.lang]}: ${p.busy ? tr('downloading…') : p.words ? tr('{n} words').replace('{n}', p.words.toLocaleString()) : tr('translated from English')}`);
  el.textContent = tr('Word meanings in {x}').replace('{x}', name) + ' — ' + parts.join(' · ');
}
S.listeners.meanings = [() => drawMeanings()];
// copies of decks with the meanings in the language learnt from; the decks themselves stay as they are
function copyDecksSheet(decks) {
  const name = UI_LANGS.find(([c]) => c === baseLang())[1];
  const sh = sheet(`<h2>${tr('Copy your decks into {x}?').replace('{x}', esc(name))}</h2>
    <p class="muted">${tr('Your decks stay as they are. Each copy is a new deck with the meanings in {x}, and its reviews start from the beginning.').replace('{x}', esc(name))}</p>
    <div class="stack" style="margin-top:12px">${decks.map(d => `<label class="setting" style="cursor:pointer"><div><div class="t notr">${esc(d.name)}</div></div><div class="c"><input type="checkbox" data-cd="${d.id}" checked></div></label>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>${tr('Not now')}</button><button class="btn primary" id="cd-go">${tr('Make copies')}</button></div>`);
  $$('[data-close]', sh.el).forEach(b => b.onclick = sh.close);
  $('#cd-go', sh.el).onclick = async () => {
    const ids = $$('[data-cd]', sh.el).filter(c => c.checked).map(c => +c.dataset.cd);
    if (!ids.length) return sh.close();
    try { await api('copy_decks_to_base', { ids }); toast(tr('Copying the decks… You can keep using the app meanwhile.')); sh.close(); } catch (e) { toast(e.message, 'bad'); }
  };
}
S.listeners.deck_copy = [m => {
  if (m.error) toast(m.error, 'bad');
  else if (m.done) { toast(tr('The copies of your decks are ready.')); if (S.page === 'decks') go('decks'); }
}];
// the language learnt from changed: new meanings, translations and cards follow it
async function baseChanged() {
  setTimeout(drawMeanings, 300);
  if (baseLang() === 'en') return;
  const decks = (await api('decks').catch(() => [])).filter(d => d.notes > 0);
  if (decks.length) copyDecksSheet(decks);
  const name = UI_LANGS.find(([c]) => c === baseLang())[1];
  toast(tr('From now on, meanings, translations and new cards are in {x}.').replace('{x}', name));
}
const SET_GROUPS = [
  ['appearance', 'Appearance', 'palette', ['look', 'lyricslook']],
  ['lyrics', 'Lyrics & languages', 'translate', ['languages', 'lyrics', 'sites', 'translations', 'standout', 'dicts']],
  ['media', 'Audio and video', 'mic', ['karaoke', 'video', 'transcription']],
  ['study', 'Study', 'decks', ['review', 'anki']],
  ['app', 'App', 'settings', ['storage', 'backup', 'about']],
];
function settingsTabs() {
  const page = $('#main .page'); if (!page) return;
  const kids = [...page.children], secs = {}, order = [];
  let cur = null;
  kids.slice(1).forEach(el => {
    if (el.classList.contains('section-title')) { cur = el.dataset.sec || ('s' + order.length); secs[cur] = { title: el, els: [] }; order.push(cur); }
    else if (cur) secs[cur].els.push(el);
  });
  // any section not in a group (added later) goes to the last group
  const groups = SET_GROUPS.map(([k, label, ic, list]) => ({ k, label, ic, list: list.filter(x => secs[x]) }));
  order.filter(x => !groups.some(g => g.list.includes(x))).forEach(x => groups[groups.length - 1].list.push(x));
  const lay = document.createElement('div'); lay.className = 'set-layout';
  lay.innerHTML = `<nav class="set-nav">${groups.filter(g => g.list.length).map(g => `<div class="set-grp" data-g="${g.k}">
      <button class="set-g" data-g="${g.k}">${icon(g.ic, 18)}<span>${tr(g.label)}</span>${icon('chevron', 16)}</button>
      <div class="set-subs">${g.list.map(x => `<button class="set-sub" data-s="${x}">${secs[x].title.innerHTML}</button>`).join('')}</div></div>`).join('')}</nav><div class="set-body"></div>`;
  const body = $('.set-body', lay);
  order.forEach(x => { const p = document.createElement('div'); p.className = 'set-panel'; p.dataset.s = x; p.append(secs[x].title, ...secs[x].els); body.append(p); });
  page.append(lay);
  const groupOf = x => groups.find(g => g.list.includes(x));
  const show = x => {
    if (!secs[x]) x = order[0];
    S.setTab = x;
    const g = groupOf(x);
    $$('.set-grp', lay).forEach(e => e.classList.toggle('open', e.dataset.g === g?.k));
    $$('.set-sub', lay).forEach(b => b.classList.toggle('on', b.dataset.s === x));
    $$('.set-panel', lay).forEach(p => p.hidden = p.dataset.s !== x);
  };
  $$('.set-g', lay).forEach(b => b.onclick = () => { const g = groups.find(y => y.k === b.dataset.g); show(g.list.includes(S.setTab) ? S.setTab : g.list[0]); $('#main').scrollTop = 0; });
  $$('.set-sub', lay).forEach(b => b.onclick = () => { show(b.dataset.s); $('#main').scrollTop = 0; });
  show(typeof S.setTab === 'string' ? S.setTab : order[0]);
}

// once: sing or study first? (the other is one click away, at the top of the side bar)
function askSection() {
  if (S.boot.settings.section_asked || $('.scrim')) return;
  api('settings_update', { values: { section_asked: true } }).then(x => S.boot.settings = x).catch(() => { });
  const sh = sheet(`<h2>What would you like to do first?</h2><p class="muted">You can switch any time with Study and Karaoke at the top of the side bar.</p>
    <div class="ask-sec"><button class="ask-card" data-s="karaoke"><span class="big">🎤</span><b>Sing</b><span class="faint">Karaoke: the singer's voice taken out, the lyrics lighting up, your takes and playlists</span></button>
      <button class="ask-card" data-s="study"><span class="big">📚</span><b>Study</b><span class="faint">Learn the language of your songs: the words, their meaning and review cards</span></button></div>`);
  $$('.ask-card', sh.el).forEach(b => b.onclick = () => { sh.close(); go(b.dataset.s === 'karaoke' ? 'karaoke' : 'home'); api('settings_update', { values: { section: b.dataset.s } }).catch(() => { }); });
}

async function checkUpdate(manual) {
  if (!manual) { const last = +localStorage.getItem('lyricards-upd') || 0; if (Date.now() - last < 86400000) return; localStorage.setItem('lyricards-upd', Date.now()); }
  try {
    const r = await api('check_update');
    if (r.newer && manual) updateSheet(r);
    else if (r.newer) toast(`Kashimochi ${r.latest} is available.`, '', { label: 'See what\'s new', run: () => updateSheet(r) }, 10000);
    else if (manual) { toast(r.url ? 'You have the latest version.' : 'Update checks start once the app is published.'); }
  } catch (e) { if (manual) toast(e.message, 'bad'); }
}
// a new version: what's in it, then download and install without leaving the app
function updateSheet(r) {
  const mb = r.file ? Math.round(r.file.size / 1e6) : 0;
  const how = isMac() ? 'Kashimochi closes, replaces itself with the new version and opens again. Your songs, decks and settings stay.'
    : 'Kashimochi closes, installs the new version and opens again. Your songs, decks and settings stay.';
  const sh = sheet(`<h2>Kashimochi ${esc(r.latest)} is available</h2><div class="muted">You have ${esc(r.current || S.boot.version)}.</div>
    ${r.notes ? `<div class="md upd-notes">${mdLite(r.notes)}</div>` : ''}
    <div id="upd-box" style="margin-top:14px">${r.can_install ? `<div class="faint" style="font-size:13px">${how}</div>` : `<div class="faint" style="font-size:13px">Download the new version from the release page and install it over this one. Your songs, decks and settings stay.</div>`}</div>
    <div class="actions"><button class="btn" data-close>Not now</button>${r.can_install
      ? `<button class="btn primary" id="upd-go">${icon('download', 18)} Download and install${mb ? ` (${mb} MB)` : ''}</button>`
      : `<button class="btn primary" id="upd-page">${icon('globe', 18)} Open the release page</button>`}</div>`, { wide: true });
  $('#upd-page', sh.el) && ($('#upd-page', sh.el).onclick = () => { api('open_url', { url: r.url }); sh.close(); });
  const go = $('#upd-go', sh.el);
  if (!go) return;
  const box = $('#upd-box', sh.el);
  const ready = () => {
    box.innerHTML = `<div class="ask-box"><b>Ready to install</b><div class="muted" style="margin-top:4px">${how}</div></div>`;
    go.disabled = false; go.innerHTML = `${icon('sync', 18)} Install and restart`;
    go.onclick = async () => { go.disabled = true; go.textContent = 'Closing…'; await call('install_update'); };
  };
  S.listeners.upd = [m => {
    if (!$('#upd-bar', sh.el)) return;
    if (m.error) { box.innerHTML = `<div class="ask-box bad">${esc(m.step)}</div>`; go.disabled = false; go.innerHTML = `${icon('download', 18)} Try again`; return; }
    if (m.done) return ready();
    $('#upd-bar div', sh.el).style.width = (m.progress * 100).toFixed(1) + '%';
    $('#upd-step', sh.el).textContent = m.step + (m.eta > 0 ? ' · ' + etaWords(m.eta) : '');
  }];
  go.onclick = async () => {
    go.disabled = true; go.textContent = 'Downloading…';
    box.innerHTML = `<div class="progress" id="upd-bar"><div style="width:0"></div></div><div class="faint" id="upd-step" style="font-size:13px;margin-top:8px">Starting…</div>`;
    if (!(await call('download_update'))) { go.disabled = false; go.innerHTML = `${icon('download', 18)} Download and install`; }
  };
}

// ---------- first run ----------
const isMac = () => S.boot?.platform === 'darwin';
// the three translation services, explained the same way in the tour and in Settings
const TR_INFO = {
  llm: { name: 'Local AI (Ollama)', what: 'An AI that runs on your computer.', cost: 'Free, no limit. No account or key.',
    good: 'Private and works offline. Understands lyrics well.', mind: 'A one-time download of 2.5 to 9 GB. Slower than the online services, faster with a good graphics card.' },
  deepl: { name: 'DeepL', what: 'An online translation service.', cost: 'Free: 1,000,000 characters in total for a new account (API Developer plan). Older API Free accounts: 500,000 a month. More needs the paid API Growth plan.',
    good: 'Very natural translations, fast.', mind: 'Needs a DeepL account and its API key. Sign-up may ask for a bank card.' },
  ms: { name: 'Microsoft Translator', what: 'An online translation service, part of Microsoft Azure.', cost: 'Free: 2 million characters every month (Free F0 tier). Only charged if you choose the paid S1 tier.',
    good: 'Fast, with the most free translation.', mind: 'Needs an Azure account and a Translator key. Azure sign-up asks for a bank card to check who you are.' },
};
const TR_NOTE = 'Each song is translated once and then kept, and a song is usually around 1,000 characters, so the free amounts last for hundreds of songs. When a free amount runs out, translations stop: nothing is charged unless you upgrade yourself.';
const trInfoHtml = k => { const i = TR_INFO[k]; return `<div class="tr-info"><div><b>Cost</b> ${i.cost}</div><div><b>Good at</b> ${i.good}</div><div><b>Keep in mind</b> ${i.mind}</div></div>`; };
// kinds of words: their names on cards, and the groups for focused review sessions
const POS_LABEL = { noun: 'Noun', verb: 'Verb', adjective: 'Adjective', 'na-adjective': 'Na-adjective', adverb: 'Adverb', pronoun: 'Pronoun',
  determiner: 'Determiner', name: 'Name', auxiliary: 'Auxiliary verb', root: 'Root', word: 'Word' };
const HOW_LABEL = { 'noun form': 'noun form', 'describing form': 'describing form', past: 'past', negative: 'negative', 'te-form': 'te-form', ongoing: '-ing (ongoing)', must: 'must (have to)' };
const REVIEW_GROUPS = [['', 'All kinds'], ['nouns', 'Nouns'], ['verbs', 'Verbs'], ['adjectives', 'Adjectives'], ['adverbs', 'Adverbs'], ['other', 'Other words'], ['sentences', 'Sentences']];
const newFmt = n => n && n.kind !== 'sentence' && n.fmt >= 2 && n.form;
// "Verb · past" chips for a word
const posKind = p => { p = (p || '').toLowerCase(); return ['na-adjective', 'pronoun', 'adverb', 'adjective', 'auxiliary', 'verb', 'noun', 'determiner', 'name'].find(k => p.includes(k)) || p.split(',')[0].trim(); };
const typeChips = (pos, how) => (pos = posKind(pos)) || how ? `<span class="wtype">${pos ? `<span class="tag">${esc(POS_LABEL[pos] || pos)}</span>` : ''}${how ? `<span class="tag soft">${esc(HOW_LABEL[how] || how)}</span>` : ''}</span>` : '';
// Korean words written together with their particle: 날 = 나 + 를
const contrLine = (parts, lang = 'ko') => parts ? `<div class="contr"><span class="tag soft">Contraction</span> <span lang="${lang}">${esc(parts)}</span></div>` : '';
// the dictionary form under a word, when it's written differently in the lyrics
const dictLine = n => n.form && n.form !== n.lemma ? `<div class="dict-form"><span class="faint">Dictionary form</span> <b lang="${n.lang}">${esc(n.lemma)}</b>${n.reading ? ` <span class="faint">${esc(n.reading)}</span>` : ''}</div>` : '';
const KARA_PRESETS = ['#ffd84d', '#ff6fae', '#5fd3ff', '#7dffa0', '#ff8a3d', '#ffffff'];
const LLM_CHOICES = [['qwen3:4b', 'Light', 'qwen3:4b, about 2.5 GB. For computers without a strong graphics card'], ['qwen3:8b', 'Recommended', 'qwen3:8b, about 5 GB'], ['qwen3:14b', 'Best', 'qwen3:14b, about 9 GB. Needs a strong graphics card']];
const UI_LANGS = [['en', 'English'], ['fr', 'Français'], ['ja', '日本語'], ['ko', '한국어'], ['zh-Hans', '简体中文'], ['zh-Hant', '繁體中文'], ['es', 'Español']];
async function setupWizard() {
  const st = S.boot.settings;
  // after the app language changes, the page reloads in the new language and the tour comes back at the same step
  let step = +(sessionStorage.getItem('lyricards-wz') || 0);
  sessionStorage.removeItem('lyricards-wz');
  const steps = ['welcome', 'levels', 'model', 'translate', 'ollama', 'done'];
  let olTimer = null, olReady = false;
  const save = v => api('settings_update', { values: v }).then(x => S.boot.settings = x);
  const sh = sheet('<div id="wz"></div>', { wide: true, onClose: () => { save({ setup_done: true }); if (!S.skipAsk) setTimeout(askSection, 350); } });
  const nav = (back = true, next = 'Next') => `<div class="actions">${back && step ? '<button class="btn" id="wb">Back</button>' : '<button class="btn" id="wskip">Skip setup</button>'}<button class="btn primary" id="wn">${next}</button></div>
    <div class="row" style="justify-content:center;gap:6px;margin-top:6px">${steps.map((_, i) => `<i style="width:8px;height:8px;border-radius:4px;background:${i === step ? 'var(--accent)' : 'var(--line)'}"></i>`).join('')}</div>`;
  const draw = async () => {
    const box = $('#wz', sh.el), k = steps[step];
    clearInterval(olTimer);
    if (k === 'welcome') box.innerHTML = `<img class="wz-logo" src="logo.svg" alt=""><h2 style="text-align:center">Welcome to Kashimochi</h2>
      <div class="tagline">${tr('Lyrics that stick. Learn the words, sing the song.')}</div>
      <p class="muted">Learn Korean, Japanese, Chinese and English from songs and videos you love: paste a link, read the lyrics as they play, and keep the words you want in review decks.</p>
      <div class="field" style="margin-top:18px"><label>App language</label><select class="input notr" id="wl" style="width:260px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${st.ui_lang === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div>${nav()}`;
    if (k === 'levels') {
      box.innerHTML = `<h2>${tr('Your languages')}</h2><p class="muted">${tr('Pick the languages you\'re learning and your level in each: stand-out words are picked for that level. You can change all of this any time in Settings.')}</p>
      <div class="setting" style="margin-top:14px"><div><div class="t">${tr('Learning from')}</div><div class="d">${tr('Meanings, translations and cards are written in this language.')}</div></div>
        <div class="c"><select class="input notr" id="wbase" style="width:220px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${baseLang() === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="stack" style="margin-top:6px">${S.boot.languages.map(l => `<div class="setting"><div class="row" style="gap:10px"><input type="checkbox" data-wl="${l.code}" ${learnsSome() && !learnLangs().includes(l.code) ? '' : 'checked'}><div class="t">${LANG_LABEL[l.code]} <span class="faint">${LANG_NAME[l.code]}</span></div></div>
        <div class="c"><div class="seg" data-lv="${l.code}">${S.boot.levels.map(([v, label]) => `<button data-v="${v}" class="${(st.level?.[l.code] || 'beginner') === v ? 'on' : ''}">${label.split(' — ')[0]}</button>`).join('')}</div></div></div>`).join('')}</div>${nav()}`;
      const learnSync = () => {
        const on = $$('[data-wl]', box).filter(c => c.checked).map(c => c.dataset.wl);
        $$('[data-wl]', box).forEach(c => { c.closest('.setting').querySelector('.seg').style.visibility = c.checked ? '' : 'hidden'; });
        if (on.length) save({ learn_langs: on.length === allLangs().length ? [] : on });
      };
      $$('[data-wl]', box).forEach(c => c.onchange = () => { if (!$$('[data-wl]', box).some(x => x.checked)) c.checked = true; learnSync(); });
      $('#wbase', box).onchange = e => save({ base_lang: e.target.value === st.ui_lang ? '' : e.target.value });
      learnSync();
    }
    if (k === 'model') {
      const ms = await api('model_status');
      box.innerHTML = `<h2>Speech model</h2><p class="muted">It writes down the lyrics of each song, on your computer. It downloads once; until then the first song takes longer.</p>
        <div class="stack" style="margin-top:14px">${S.boot.models.map(m => `<label class="setting" style="cursor:pointer"><div><div class="t">${modelLabel(m)}</div></div><div class="c">${ms.have.includes(m.id) ? '<span class="tag good">Downloaded</span>' : ''}<input type="radio" name="wm" value="${m.id}" ${st.model === m.id ? 'checked' : ''}></div></label>`).join('')}</div>
        <div class="row" style="margin-top:12px"><button class="btn tonal" id="wdl">${icon('download', 18)} Download it now</button><span class="faint" id="wdls">${ms.busy ? 'Downloading…' : ''}</span></div>
        ${S.boot.gpu.nvidia && !S.boot.gpu.ready ? '<div class="hint" style="margin-top:12px">You have an NVIDIA graphics card: Settings → Transcription can set it up to transcribe several times faster.</div>' : ''}
        <label class="setting" style="cursor:pointer;margin-top:14px"><div><div class="t">Clean vocals</div><div class="d">Separates the voice from the music before transcribing, in the background, for better lyrics and karaoke timing. Needs a powerful graphics card to be fast; on the processor it works, but much more slowly. You can change this later in Settings.</div><div class="d" id="wvoc-step"></div></div>
          <div class="c"><input type="checkbox" id="wvoc" ${st.clean_vocals ? 'checked' : ''}></div></label>${nav()}`;
      $('#wvoc', box).onchange = async e => { await save({ clean_vocals: e.target.checked }); if (e.target.checked) { const v = await api('vocals_status'); if (!v.have) { api('download_vocal_model'); $('#wvoc-step', box).textContent = tr('Starting…'); } } };
      $$('[name=wm]', box).forEach(r => r.onchange = () => save({ model: r.value }));
      $('#wdl', box).onclick = () => { api('download_model', { name: $('[name=wm]:checked', box).value }); $('#wdls', box).textContent = 'Starting…'; };
    }
    if (k === 'translate') {
      const llm = await api('llm_status').catch(() => ({}));
      box.innerHTML = `<h2>Translations</h2><p class="muted">Pick how lines are translated. You can change it any time in Settings, and each song can switch.</p>
        <div class="stack" style="margin-top:12px;gap:8px">${['llm', 'deepl', 'ms'].map(k => `<label class="setting tr-pick" style="cursor:pointer"><div style="flex:1;min-width:0"><div class="t">${TR_INFO[k].name}${k === 'llm' && llm.running ? ' <span class="tag good">Running on this computer</span>' : ''}</div><div class="d">${TR_INFO[k].what}</div>${trInfoHtml(k)}</div><div class="c"><input type="radio" name="wt" value="${k}" ${st.tr_default === k ? 'checked' : ''}></div></label>`).join('')}</div>
        <div class="faint" style="margin-top:10px;font-size:13px"><div>${TR_NOTE}</div><div style="margin-top:4px">Songs whose videos have English subtitles use those, whatever you pick here.</div></div>${nav()}`;
      $$('[name=wt]', box).forEach(r => r.onchange = () => save({ tr_default: r.value }));
    }
    if (k === 'ollama') {
      const llm = await api('llm_status').catch(() => ({}));
      const model = S.boot.settings.llm_model || 'qwen3:8b';
      olReady = !!(llm.running && llm.has_model);
      const own = llm.running && !llm.builtin;  // an Ollama installed separately: only the model to get
      const size = isMac() ? '' : tr(', about 1.7 GB');
      box.innerHTML = `<h2>${tr('Set up the local AI')}</h2><p class="muted">${tr('Kashimochi translates lyrics with an AI that runs on your computer, privately and without an account. One button: it downloads the AI engine (Ollama{size}) and a translation model into its own folder, then keeps them up and running by itself.').replace('{size}', size)}</p>
        <div class="wz-steps"><div class="wz-step ${olReady ? 'done' : 'cur'}"><span class="num">${olReady ? icon('check', 16) : '1'}</span><div style="flex:1;min-width:0">
          <div class="t">${tr(olReady ? 'The local AI is ready' : 'Choose a translation model')}</div>
          ${olReady ? `<div class="d">${esc(model)} ${tr('is ready. Translations work offline.')}</div>` : `
          <div class="stack" style="margin-top:8px;gap:6px">${LLM_CHOICES.map(([id, label, d]) => `<label class="wz-opt"><input type="radio" name="olm" value="${id}" ${model === id ? 'checked' : ''} ${llm.busy ? 'disabled' : ''}><div><b>${tr(label)}</b> <span class="faint">${tr(d)}</span></div></label>`).join('')}</div>
          <div class="row" style="margin-top:10px;gap:10px"><button class="btn primary" id="ol-go" ${llm.busy ? 'disabled' : ''}>${icon('download', 18)} ${tr(own ? 'Download the model' : 'Set up the local AI')}</button><span class="faint" id="ol-step">${llm.busy ? tr('Downloading…') : ''}</span></div>
          <div class="progress" id="ol-bar" style="margin-top:10px;${llm.busy ? '' : 'display:none'}"><div style="width:0"></div></div>
          <div class="faint" style="font-size:12.5px;margin-top:8px">${tr('It keeps downloading in the background: you can go on with the setup and use the app meanwhile.')}</div>`}</div></div></div>
        <div class="faint" style="font-size:13px;margin-top:12px">${tr('You can also do this later in Settings › Translations.')}</div>${nav(true, olReady ? 'Next' : llm.busy ? 'Next' : 'Skip for now')}`;
      $$('[name=olm]', box).forEach(r => r.onchange = () => save({ llm_model: r.value }));
      if ($('#ol-go', box)) $('#ol-go', box).onclick = async () => {
        await save({ llm_model: $('[name=olm]:checked', box)?.value || model });
        await call(own || !llm.can_builtin ? 'llm_pull' : 'llm_install');
        if ($('#ol-go', box)) { $('#ol-go', box).disabled = true; $('#ol-step', box).textContent = tr('Starting…'); $('#ol-bar', box).style.display = ''; }
      };
    }
    if (k === 'done') box.innerHTML = `<h2>All set</h2><p class="muted">Add a song with its link, or paste several links — or a whole playlist — with Batch links. The lyrics are written down, the stand-out words are underlined, and anything you click can become a card.</p>
      <div class="row" style="margin-top:18px"><button class="btn primary" id="wadd">${icon('plus', 18)} ${addLabel()}</button><button class="btn tonal" id="wbatch">${icon('paste', 18)} Batch links</button></div>
      <div class="actions"><button class="btn" id="wb">Back</button><button class="btn" id="wn">Close</button></div>`;
    $('#wb', box) && ($('#wb', box).onclick = () => { step--; if (steps[step] === 'ollama' && S.boot.settings.tr_default !== 'llm') step--; draw(); });
    $('#wskip', box) && ($('#wskip', box).onclick = () => { save({ setup_done: true }); sh.close(); });
    $('#wn', box).onclick = async () => {
      if (k === 'levels') { const lv = { ...(st.level || {}) }; $$('[data-lv]', box).forEach(g => lv[g.dataset.lv] = $('.on', g)?.dataset.v || 'beginner'); await save({ level: lv }); }
      if (k === 'done') { await save({ setup_done: true }); return sh.close(); }
      step++; if (steps[step] === 'ollama' && S.boot.settings.tr_default !== 'llm') step++;
      draw();
    };
    if ($('#wl', box)) $('#wl', box).onchange = async e => { await save({ ui_lang: e.target.value, ui_lang_set: true }); sessionStorage.setItem('lyricards-wz', step); location.reload(); };
    $$('[data-lv] button', box).forEach(b => b.onclick = () => $$('button', b.parentNode).forEach(x => x.classList.toggle('on', x === b)));
    if (k === 'done') { $('#wadd', box).onclick = () => { S.skipAsk = true; save({ setup_done: true, section_asked: true }); sh.close(); go('library'); addSongSheet(); }; $('#wbatch', box).onclick = () => { S.skipAsk = true; save({ setup_done: true, section_asked: true }); sh.close(); go('library'); batchSheet(); }; }
  };
  const olListen = Object.assign(m => {
    const el = $('#ol-step'); if (!el) return;
    const left = m.eta != null && m.eta >= 0 ? ' · ' + etaWords(m.eta) : '';
    el.textContent = m.step + left;
    if (m.progress != null && $('#ol-bar div')) $('#ol-bar div').style.width = m.progress * 100 + '%';
    if (m.done || m.error) draw();
  }, { wz: 1 });
  S.listeners.llm = (S.listeners.llm || []).filter(f => !f.wz).concat(olListen);
  S.listeners.model = [m => { const el = $('#wdls'); if (el) el.textContent = m.done || m.error ? m.step : `${Math.round((m.progress || 0) * 100)}% · ${m.step}`; if (m.done || m.error) toast(m.step, m.error ? 'bad' : ''); }];
  draw();
}

// ---------- lyrics sites (settings) ----------
async function drawSites() {
  const box = $('#sites'); if (!box) return;
  const sites = await api('lyric_sites');
  box.innerHTML = sites.map((x, i) => `<div class="setting"><div style="min-width:0"><div class="t">${esc(x.name)} <span class="faint">${x.langs.map(l => LANG_LABEL[l]).join(' · ')}</span></div><div class="d ellipsis">${esc(x.search)}</div></div>
    <div class="c"><button class="icon-btn" data-edit="${i}" title="Edit">${icon('edit', 18)}</button><button class="icon-btn" data-del="${i}" title="Remove">${icon('trash', 18)}</button><label class="switch"><input type="checkbox" data-on="${i}" ${x.on ? 'checked' : ''}><span></span></label></div></div>`).join('') || '<div class="faint">No sites.</div>';
  const save = async list => { await call('save_lyric_sites', { sites: list }); drawSites(); };
  $$('[data-on]', box).forEach(c => c.onchange = () => { sites[+c.dataset.on].on = c.checked; save(sites); });
  $$('[data-del]', box).forEach(b => b.onclick = () => { sites.splice(+b.dataset.del, 1); save(sites); });
  $$('[data-edit]', box).forEach(b => b.onclick = () => siteSheet(sites, +b.dataset.edit));
}
async function siteSheet(sites, i) {
  sites = sites || await api('lyric_sites');
  const x = i != null ? sites[i] : { name: '', langs: S.boot.languages.map(l => l.code), search: '', on: true };
  const sh = sheet(`<h2>${i != null ? 'Edit' : 'Add'} a lyrics site</h2>
    <p class="muted">On the site, search for any song. Copy the address of the results page, paste it here, and type the words you searched — the app works out the rest.</p>
    <div class="stack" style="margin-top:14px">
      <div class="row"><input class="input" id="ex" placeholder="Address of the results page"><input class="input" id="exw" placeholder="Words you searched" style="width:220px"><button class="btn tonal" id="exgo">Work it out</button></div>
      <div class="field"><label>Search address ({q} = title and artist, {title}, {artist})</label><input class="input" id="srch" value="${esc(x.search)}" placeholder="https://site/search?q={q}"></div>
      <div class="field"><label>Name</label><input class="input" id="nm" value="${esc(x.name)}"></div>
      <div class="field"><label>Languages</label><div class="chips" id="lg">${S.boot.languages.map(l => `<button class="chip ${x.langs.includes(l.code) ? 'on' : ''}" data-l="${l.code}">${LANG_LABEL[l.code]}</button>`).join('')}</div></div>
    </div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ssave">Save</button></div>`);
  $$('#lg .chip', sh.el).forEach(b => b.onclick = () => b.classList.toggle('on'));
  $('#exgo', sh.el).onclick = async () => { const r = await call('site_template', { url: $('#ex', sh.el).value, words: $('#exw', sh.el).value }); if (r) { $('#srch', sh.el).value = r.search; if (!$('#nm', sh.el).value) $('#nm', sh.el).value = r.name; } };
  $('#ssave', sh.el).onclick = async () => {
    const y = { name: $('#nm', sh.el).value.trim(), search: $('#srch', sh.el).value.trim(), langs: $$('#lg .chip.on', sh.el).map(b => b.dataset.l), on: x.on };
    const list = [...sites]; if (i != null) list[i] = y; else list.push(y);
    if (await call('save_lyric_sites', { sites: list })) { sh.close(); drawSites(); }
  };
}

// a small Markdown reader for the credits: headings, tables, links, paragraphs
function mdLite(src) {
  const inline = t => esc(t).replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, (_, a, u) => `<a href="#" data-url="${u}">${a}</a>`).replace(/`([^`]+)`/g, '<code>$1</code>');
  const out = []; let table = null;
  for (const line of (src || '').split('\n')) {
    if (/^\|/.test(line)) {
      const cells = line.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      if (cells.every(c => /^-+$/.test(c))) continue;
      if (!table) { table = []; out.push(table); }
      table.push(cells); continue;
    }
    table = null;
    const h = line.match(/^(#{1,3}) (.*)/);
    if (h) out.push(`<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`);
    else if (/^\s*[-*] /.test(line)) out.push(`<p class="md-li">• ${inline(line.replace(/^\s*[-*] /, '').replace(/\*\*/g, ''))}</p>`);
    else if (line.trim()) out.push(`<p>${inline(line.replace(/\*\*/g, ''))}</p>`);
  }
  const html = out.map(x => Array.isArray(x) ? `<table class="tbl">${x.map((r, i) => `<tr>${r.map(c => i ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join('')}</tr>`).join('')}</table>` : x).join('');
  setTimeout(() => $$('.md a[data-url]').forEach(a => a.onclick = e => { e.preventDefault(); api('open_url', { url: a.dataset.url }); }), 0);
  return html;
}

function addLabel() { return `<span class="two-line"><span>Add a song</span><small>or video</small></span>`; }

// karaoke sync: nudge one song's fill earlier or later
function syncCtl(short) {
  if (!S.boot.settings.karaoke && !S.song?.karaoke_view) return '';
  const v = S.song?.song?.sync || 0;
  return `<span class="sync-ctl" title="Karaoke timing: earlier or later for this song">${short ? '' : `<span class="faint" style="font-size:12px;padding-left:12px">Karaoke sync</span>`}<button class="icon-btn" data-sync="-0.1" title="Earlier">‹</button><span class="mono" id="sync-v">${v > 0 ? '+' : ''}${v.toFixed(1)}s</span><button class="icon-btn" data-sync="0.1" title="Later">›</button></span>`;
}
function bindSync() {
  $$('[data-sync]').forEach(b => b.onclick = async () => {
    const s = S.song.song; s.sync = await api('set_sync', { id: s.id, sync: (s.sync || 0) + +b.dataset.sync });
    $$('#sync-v').forEach(x => x.textContent = `${s.sync > 0 ? '+' : ''}${s.sync.toFixed(1)}s`);
    if (S.page === 'sing') { if (S.sing) S.sing.song = null; singLyrics(true); }
  });
}
S.listeners.timing = [m => { if (S.page === 'song' && S.song?.song?.id === m.id) api('song', { id: m.id }).then(d => { if (S.song?.song?.id !== m.id) return; d.lines.forEach((l, i) => { if (S.song.lines[i]) S.song.lines[i].kt = l.kt; }); (window.drawLyrics && $('#lyrics')) ? (drawLyrics(), highlightNow(true)) : (window.drawVideoPane && (drawVideoPane(), highlightVideoLine(true))); }); }];

// while an edit is being saved: says so, with a countdown based on how long the last one took
function busyNote() {
  const t0 = Date.now(), guess = Math.max(1500, +localStorage.getItem('lyricards-edit-ms') || 3000);
  const el = document.createElement('div');
  el.className = 'busy-note';
  document.body.appendChild(el);
  const draw = () => {
    const left = Math.ceil((guess - (Date.now() - t0)) / 1000);
    el.innerHTML = `<span class="spin"></span><span>${tr('Adding your edit. The song will be ready to play again')} <b class="mono">${left > 0 ? tr('in about {n} s').replace('{n}', left) : tr('in a moment…')}</b></span>`;
  };
  draw();
  const timer = setInterval(draw, 250);
  return () => { clearInterval(timer); el.remove(); try { localStorage.setItem('lyricards-edit-ms', Math.round(0.5 * guess + 0.5 * (Date.now() - t0))); } catch {} };
}

// ---------- clean vocals (settings and welcome tour) ----------
async function drawVocals() {
  const box = $('#voc-c'); if (!box) return;
  const v = await api('vocals_status'), mb = Math.round(v.size / 1048576);
  box.innerHTML = !v.have ? `<button class="btn tonal" id="voc-dl" ${v.busy ? 'disabled' : ''}>${icon('download', 18)} Download the model (${mb} MB)</button>`
    : `${S.boot.gpu.ready && !v.gpu ? `<button class="btn small" id="voc-gpu" title="Lets clean vocals use the graphics card">${icon('chip', 16)} Graphics card support</button>` : ''}<label class="switch"><input type="checkbox" id="voc-on" ${v.on ? 'checked' : ''}><span></span></label>`;
  if ($('#voc-dl')) $('#voc-dl').onclick = () => { api('download_vocal_model'); $('#voc-dl').disabled = true; $('#voc-step').textContent = tr('Starting…'); };
  if ($('#voc-on')) $('#voc-on').onchange = e => api('settings_update', { values: { clean_vocals: e.target.checked } }).then(x => S.boot.settings = x);
  if ($('#voc-gpu')) $('#voc-gpu').onclick = async () => { await call('install_gpu'); $('#voc-gpu').disabled = true; $('#gpu-step').textContent = tr('Starting…'); };
}
S.listeners.vocals = [m => {
  if (S.vocKaraoke) {  // the model downloaded for a karaoke version: carry on with it (Clean vocals stays as it was)
    const id = S.vocKaraoke;
    if (m.done) { S.vocKaraoke = null; if (id !== '-') call('make_karaoke', { id }); (S.karaWait || []).forEach(x => call('make_karaoke', { id: x })); S.karaWait = []; return; }
    if (m.error) { S.vocKaraoke = null; S.karaWait = []; const b = $('#kara-box'); if (b) b.innerHTML = ''; toast(m.step, 'bad'); return; }
    const e = $('#kara-eta'), f = $('#kara-fill'); if (f) f.style.width = Math.round((m.progress || 0) * 100) + '%';
    if (e) e.textContent = `${tr('Downloading the voice model…')} ${Math.round((m.progress || 0) * 100)}%${m.eta > 0 ? ' · ' + tr(etaWords(m.eta)) : ''}`;
    return;
  }
  $$('#voc-step, #wvoc-step').forEach(el => el.textContent = m.done || m.error ? m.step : `${Math.round((m.progress || 0) * 100)}% · ${m.step}${m.eta > 0 ? ' · ' + etaWords(m.eta) : ''}`);
  if (m.done) { api('settings_update', { values: { clean_vocals: true } }).then(x => { S.boot.settings = x; drawVocals(); }); toast(m.step); }
  if (m.error) { toast(m.step, 'bad'); drawVocals(); }
}];

// ---------- karaoke version: the song without the singer ----------
function karaBar(v) {
  const pct = Math.round((v.progress || 0) * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('mic', 16)} ${tr('Making the karaoke version')}</span>
    <button class="icon-btn" id="kara-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="kara-fill" style="width:${pct}%"></span></div>
    <div class="faint mono ellipsis" id="kara-eta" style="max-width:260px">${pct}%${v.eta != null ? ' · ' + tr(etaWords(v.eta)) : ''}</div></div>`;
}
function bindKara() { const b = $('#kara-stop'); if (b) b.onclick = () => api('stop_karaoke', { id: S.song.song.id }); }
async function karaokeSheet(id) {
  const v = await api('vocals_status');
  const sh = sheet(`<h2>Make a karaoke version?</h2><p class="muted">Kashimochi takes the singer's voice out and keeps the music. In Karaoke, the song plays without the voice${S.song?.song?.video ? ', with its video,' : ''} and the lyrics light up as they're sung.</p>
    <div class="faint" style="margin-top:10px;font-size:13.5px">It takes about a minute with a good graphics card, and several minutes on the processor. You can keep using the app meanwhile.</div>
    ${v.have ? '' : `<div class="ask-box" style="margin-top:12px">First, the voice separation model downloads once (${Math.round((v.size || 165612636) / 1e6)} MB). It's also what Clean vocals uses.</div>`}
    <div class="actions"><button class="btn" data-close>Not now</button><button class="btn primary" id="kara-go">${icon('mic', 18)} Make it</button></div>`);
  $('#kara-go', sh.el).onclick = async () => {
    sh.close();
    const box = $('#kara-box'); if (box) { box.innerHTML = karaBar({ progress: 0 }); bindKara(); }
    if (!v.have) { S.vocKaraoke = id; $('#kara-eta') && ($('#kara-eta').textContent = tr('Downloading the voice model…')); await call('download_vocal_model'); return; }
    const r = await call('make_karaoke', { id });
    if (r && r.waiting) { if (box) box.innerHTML = ''; toast(tr('It starts as soon as the song is ready.')); }
  };
}
S.listeners.kara = [m => {
  if (!playingPage() || S.song?.song?.id !== m.id) { if (m.done) toast('The karaoke version is ready.'); return; }
  const box = $('#kara-box'); if (!box) return;
  if (m.stopped) { box.innerHTML = ''; toast('Stopped.'); return; }
  if (m.error) { box.innerHTML = ''; toast(m.error, 'bad'); return; }
  if (m.done) { box.innerHTML = ''; toast('The karaoke version is ready.'); (S.page === 'sing' ? pageSing : pageSong)({ id: m.id }); return; }
  if (!$('#kara-fill')) { box.innerHTML = karaBar(m); bindKara(); }
  const pct = Math.round((m.progress || 0) * 100);
  $('#kara-fill').style.width = pct + '%';
  $('#kara-eta').textContent = `${pct}%${m.eta != null ? ' · ' + tr(etaWords(m.eta)) : ''}${m.step ? ' · ' + tr(m.step) : ''}`;
}];
// downloading the video of a song already in the library: a bar above the Video / Audio buttons
function vdlBar(v) {
  const pct = Math.round((v.progress || 0) * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('download', 16)} ${tr('Downloading the video')}</span>
    <button class="icon-btn" id="vdl-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="vdl-fill" style="width:${pct}%"></span></div>
    <div class="faint mono" id="vdl-eta">${pct}%${v.eta != null ? ' · ' + tr(etaWords(v.eta)) : ''}</div></div>`;
}
function bindVdl() { const b = $('#vdl-stop'); if (b) b.onclick = () => api('stop_video', { id: S.song.song.id }); }
S.listeners.vdl = [m => {
  if (S.page !== 'song' || S.song?.song?.id !== m.id) return;
  const box = $('#vdl-box'); if (!box) return;
  if (m.stopped) { box.innerHTML = ''; toast('Video download stopped.'); return; }
  if (!$('#vdl-fill')) { box.innerHTML = vdlBar(m); bindVdl(); return; }
  const pct = Math.round((m.progress || 0) * 100);
  $('#vdl-fill').style.width = pct + '%';
  $('#vdl-eta').textContent = `${pct}%${m.eta != null ? ' · ' + tr(etaWords(m.eta)) : ''}`;
}];

// ---------------------------------------------------------------- the mini player
// Leaving a song (Study) or the singing screen while it plays keeps it playing in a small player in a corner: the
// video (or cover) with the line being sung, play/pause, back to the song, close. Drag it anywhere; its top-left
// corner resizes it.
function miniOpen() {
  const d = S.song; if (!d) return;
  S.mini = { page: S.page, params: S.params, d };
  const p = player(), s = d.song;
  p.ontimeupdate = () => { miniTick(); savePosition(); };
  p.onplay = p.onpause = () => { miniTick(); if (p.paused) savePosition(true); };
  p.onended = () => miniTick();
  p.onseeking = null;
  $('#mini')?.remove();
  const el = document.createElement('div'); el.id = 'mini'; el.className = 'mini';
  let pos = {}; try { pos = JSON.parse(localStorage.getItem('lyricards.mini') || '{}'); } catch (e) { }
  el.style.width = Math.max(220, Math.min(720, pos.w || 340)) + 'px';
  if (pos.r != null) { el.style.right = pos.r + 'px'; el.style.bottom = pos.b + 'px'; }
  const cover = s.thumb ? media(`/media/covers/${s.thumb}`) : '';
  el.innerHTML = `<div class="mini-v">${d.video ? `<video id="mv" src="${media(d.video)}" muted playsinline preload="auto"></video>` : `<div class="mini-cover" style="${cover ? `background-image:url('${cover}')` : ''}"></div>`}
      <div class="mini-line notr" lang="${esc(s.lang || '')}"></div><div class="mini-rs" title="${tr('Resize')}"></div></div>
    <div class="mini-prog"><i></i></div>
    <div class="mini-bar"><button class="icon-btn" data-pp></button><div class="mini-t"><b class="notr">${nmH(s)}</b><div class="faint notr">${nmH(s, 'artist')}</div></div>
      <button class="icon-btn" data-open title="${tr('Back to the song')}">${icon('expand', 18)}</button><button class="icon-btn" data-x title="${tr('Close')}">${icon('close', 18)}</button></div>`;
  document.body.appendChild(el);
  el.querySelector('[data-pp]').onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  el.querySelector('[data-open]').onclick = () => go(S.mini.page, S.mini.params);
  el.querySelector('[data-x]').onclick = () => miniClose();
  el.querySelector('.mini-prog').onclick = e => { const r = e.currentTarget.getBoundingClientRect(); if (p.duration) p.currentTime = (e.clientX - r.left) / r.width * p.duration; };
  el.querySelector('.mini-v').ondblclick = () => go(S.mini.page, S.mini.params);
  miniDrag(el);
  miniTick();
  requestAnimationFrame(miniFollow);
}
function miniSave(el) {
  const r = el.getBoundingClientRect();
  try { localStorage.setItem('lyricards.mini', JSON.stringify({ w: Math.round(r.width), r: Math.round(innerWidth - r.right), b: Math.round(innerHeight - r.bottom) })); } catch (e) { }
}
// move it by dragging the picture; resize from the top-left corner (it stays put by its bottom-right corner)
function miniDrag(el) {
  const v = el.querySelector('.mini-v'), rs = el.querySelector('.mini-rs');
  v.onpointerdown = e => {
    if (e.target === rs || e.button !== 0) return;
    const r = el.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, R = innerWidth - r.right, B = innerHeight - r.bottom;
    v.setPointerCapture(e.pointerId); el.classList.add('moving');
    v.onpointermove = m => {
      el.style.right = Math.max(0, Math.min(innerWidth - r.width, R - (m.clientX - x0))) + 'px';
      el.style.bottom = Math.max(0, Math.min(innerHeight - r.height, B - (m.clientY - y0))) + 'px';
    };
    v.onpointerup = () => { v.onpointermove = v.onpointerup = null; el.classList.remove('moving'); miniSave(el); };
  };
  rs.onpointerdown = e => {
    e.stopPropagation();
    const w0 = el.getBoundingClientRect().width, x0 = e.clientX;
    rs.setPointerCapture(e.pointerId);
    rs.onpointermove = m => { el.style.width = Math.max(220, Math.min(Math.min(720, innerWidth - 40), w0 - (m.clientX - x0))) + 'px'; };
    rs.onpointerup = () => { rs.onpointermove = rs.onpointerup = null; miniSave(el); };
  };
}
function miniTick() {
  const el = $('#mini'); if (!el || !S.mini) return;
  const p = player(), d = S.mini.d, t = p.currentTime - (d.song.sync || 0);
  const pp = el.querySelector('[data-pp]'), want = p.paused ? 'play' : 'pause';
  if (pp.dataset.i !== want) { pp.dataset.i = want; pp.innerHTML = icon(want, 20); }
  el.querySelector('.mini-prog i').style.width = (p.duration ? p.currentTime / p.duration * 100 : 0) + '%';
  const lines = (d.lines || []).filter(l => l.start != null);
  let cur = null; for (const l of lines) { if (l.start <= t + 0.15) cur = l; else break; }
  if (cur && cur.end != null && t > cur.end + 2) cur = null;  // a break: nothing shown
  const txt = cur ? cur.text || '' : '', box = el.querySelector('.mini-line');
  if (box.textContent !== txt) { box.textContent = txt; box.hidden = !txt; }
}
// its video follows the sound
function miniFollow() {
  const mv = $('#mv'); if (!$('#mini')) return;
  requestAnimationFrame(miniFollow);
  if (!mv) return;
  const p = player();
  if (p.paused && !mv.paused) mv.pause();
  if (!p.paused && mv.paused && mv.readyState >= 2) mv.play().catch(() => { });
  if (!mv.seeking && mv.readyState >= 1 && Math.abs(mv.currentTime - p.currentTime) > (p.paused ? 0.04 : 0.3)) mv.currentTime = p.currentTime;
}
// back on the song's page (or another one): the page takes over the sound
function miniHide() { $('#mini')?.remove(); S.mini = null; }
function miniClose() { if (!$('#mini')) return; miniHide(); stopPlayer(); }

// ---------------------------------------------------------------- tag suggestions
// Under a tag field: the tags you already use (matching what's typed, most used first). Click or Enter adds one;
// the × deletes that tag from every song, after asking.
function tagSuggest(input, pick, current, onDelete) {
  let box = null, at = -1;
  const all = () => {
    const n = {};
    (S.songs || []).forEach(x => (x.tags || []).forEach(t => n[t] = (n[t] || 0) + 1));
    return Object.entries(n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  };
  const close = () => { box?.remove(); box = null; at = -1; };
  const draw = () => {
    const q = input.value.trim().toLowerCase(), have = current();
    const list = all().filter(([t]) => !have.includes(t) && (!q || t.toLowerCase().includes(q))).slice(0, 12);
    if (!list.length) return close();
    if (!box) { box = document.createElement('div'); box.className = 'tag-sug'; document.body.appendChild(box); }
    const r = input.getBoundingClientRect();
    Object.assign(box.style, { left: r.left + 'px', top: (r.bottom + 4) + 'px', width: r.width + 'px' });
    at = Math.min(at, list.length - 1);
    box.innerHTML = list.map(([t, n], i) => `<div class="tag-sug-row ${i === at ? 'on' : ''}" data-t="${esc(t)}"><span class="notr">${esc(t)}</span><span class="faint mono">${n}</span>
      <button class="icon-btn" data-del title="${tr('Delete this tag from every song')}">${icon('close', 14)}</button></div>`).join('');
    $$('.tag-sug-row', box).forEach(row => row.onmousedown = async e => {
      e.preventDefault();  // keep the focus in the field
      const t = row.dataset.t;
      if (e.target.closest('[data-del]')) {
        const n = all().find(x => x[0] === t)?.[1] || 0;
        close();
        if (!await confirmSheet(tr('Delete the tag "{x}"?').replace('{x}', t), tr('It comes off {n} songs. The songs stay.').replace('{n}', n), tr('Delete'), true)) return;
        await call('rename_tag', { old: t, new: '' });
        (S.songs || []).forEach(x => { if (x.tags) x.tags = x.tags.filter(y => y !== t); });
        onDelete?.(t); toast(tr('Tag deleted.'));
        return;
      }
      pick(t); close(); input.focus();
    });
  };
  input.addEventListener('focus', draw); input.addEventListener('click', () => box || draw());
  input.addEventListener('input', () => { at = -1; draw(); });
  input.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== input) close(); }, 150));
  input.addEventListener('keydown', e => {
    if (!box) return;
    const rows = $$('.tag-sug-row', box);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = Math.max(-1, Math.min(rows.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1))); draw(); }
    else if (e.key === 'Enter' && at >= 0 && rows[at]) { e.preventDefault(); e.stopImmediatePropagation(); pick(rows[at].dataset.t); close(); }
    else if (e.key === 'Escape') { e.stopPropagation(); close(); }
  }, true);
  const obs = new MutationObserver(() => { if (!input.isConnected) { close(); obs.disconnect(); } });
  obs.observe(document.body, { childList: true, subtree: true });
}

// ---------------------------------------------------------------- review the song (after singing it)
// What the song means (the local AI, when there is one), the lines that carry it and the words that matter,
// each one playable, clickable and ready to become a card.
const SR_REASON = { repeated: 'Chorus', title: 'Title', words: 'Stand-out words', chorus: 'In the chorus' };
const srReason = r => S.song?.song.kind === 'video' ? ({ repeated: 'Repeated', chorus: 'Repeated' }[r] || SR_REASON[r] || r) : SR_REASON[r] || r;
async function pageSongReview({ id }) {
  let d;
  try { d = await api('song_review', { id }); } catch (e) { toast(e.message || String(e), 'bad'); return go('song', { id }); }
  if (S.page !== 'sreview' || S.params.id !== id) return;
  S.song = d;
  const s = d.song, lang = s.lang, isVid = s.kind === 'video';
  if (d.ai && !d.meaning && !d.meaning_busy && !S.srAsked?.has(id)) { (S.srAsked ||= new Set()).add(id); api('song_meaning', { id }).catch(() => { }); d.meaning_busy = true; }
  S.srPick = new Set(d.key_words.filter(w => w.lemma && w.status === 'new').map(w => w.lemma));
  $('#main').innerHTML = `<div class="page" style="max-width:920px">
    <div class="song-head" style="padding-top:34px;padding-bottom:18px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><div class="faint">${tr(isVid ? 'Review the video' : 'Review the song')}</div>
        <h1 class="notr" style="font-size:28px">${nmH(s)}</h1><div class="artist notr">${nmH(s, 'artist')}</div></div>
      <div class="row">${!isVid && s.audio && s.status === 'ready' ? `<button class="btn" id="sr-sing">${icon('mic', 18)} ${tr('Sing it again')}</button>` : ''}
        <button class="btn tonal" id="sr-song">${icon(isVid ? 'film' : 'music', 18)} ${tr(isVid ? 'Open the video' : 'Open the song')}</button></div>
    </div>
    <div class="card sr-card" id="sr-meaning"></div>
    <div class="card sr-card"><div class="row"><h2>${tr('Key lines')}</h2><span class="spacer"></span><span class="faint">${esc(d.translation || '')}</span></div>
      <div class="faint" style="font-size:13px">${tr(isVid ? 'The lines that carry the video. Click one to hear it, a word to look it up.' : 'The lines that carry the song. Click one to hear it, a word to look it up.')}</div>
      <div id="sr-lines" lang="${lang}"></div></div>
    <div class="card sr-card"><div class="row"><h2>${tr('Key words')}</h2></div>
      <div class="faint" style="font-size:13px">${tr(isVid ? 'The words that matter most in this video. Tick the ones you want as cards.' : 'The words that matter most to this song. Tick the ones you want as cards.')}</div>
      <div class="word-list" id="sr-words"></div>
      <div class="side-actions"><button class="btn primary" id="sr-add" style="flex:1"></button></div></div>
  </div>`;
  hydrate($('#main'));
  $('#back').onclick = () => go('song', { id });
  $('#sr-song').onclick = () => go('song', { id });
  $('#sr-sing') && ($('#sr-sing').onclick = () => go('sing', { id }));
  srMeaning(); srLines(); srWords();
}
function srMeaning() {
  const d = S.song, box = $('#sr-meaning'); if (!box) return;
  const m = d.meaning;
  box.innerHTML = `<div class="row"><h2>${tr('What it\'s about')}</h2><span class="spacer"></span>
      ${m && d.ai && !d.meaning_busy ? `<button class="btn small" id="sr-again">${icon('sparkle', 15)} ${tr('Explain again')}</button>` : ''}</div>
    ${m ? `<p class="sr-summary notr">${esc(m.summary)}</p><div class="faint" style="font-size:12.5px">${tr('Explained by the local AI: it can be wrong.')}</div>` :
      d.meaning_busy ? `<div class="busy-note"><span class="spin"></span>${tr(S.song.song.kind === 'video' ? 'The local AI is reading the video… The key lines and words are below already.' : 'The local AI is reading the song… The key lines and words are below already.')}</div>` :
      d.ai ? `<p class="muted">${tr(S.song.song.kind === 'video' ? 'The local AI can explain what the video is about and why its key lines matter.' : 'The local AI can explain what the song means and why its key lines matter.')}</p><button class="btn tonal" id="sr-go">${icon('sparkle', 18)} ${tr('Explain the meaning')}</button>` :
      `<p class="muted">${tr(S.song.song.kind === 'video' ? 'Set up the local AI to get the video explained. The key lines and words below are found without it.' : 'Set up the local AI to get the song\'s meaning explained. The key lines and words below are found without it.')}</p><button class="btn" id="sr-set">${icon('settings', 18)} ${tr('Settings › Translations')}</button>`}`;
  hydrate(box);
  const ask = () => { d.meaning_busy = true; srMeaning(); api('song_meaning', { id: d.song.id }).catch(e => { d.meaning_busy = false; toast(e.message || String(e), 'bad'); srMeaning(); }); };
  $('#sr-go', box) && ($('#sr-go', box).onclick = ask);
  $('#sr-again', box) && ($('#sr-again', box).onclick = ask);
  $('#sr-set', box) && ($('#sr-set', box).onclick = () => go('settings'));
}
function srLines() {
  const d = S.song, lang = d.song.lang, box = $('#sr-lines'); if (!box) return;
  const byIdx = Object.fromEntries(d.lines.map(l => [l.idx, l]));
  box.innerHTML = d.key_lines.length ? d.key_lines.map(k => { const l = byIdx[k.idx]; if (!l) return ''; return `<div class="sr-line ${topOn(lang) ? '' : 'no-ruby'}" data-idx="${l.idx}">
      <button class="icon-btn sr-play" title="${tr('Play this line')}" ${l.start == null || !d.audio ? 'disabled' : ''}>${icon('play', 18)}</button>
      <div style="flex:1;min-width:0"><div class="vtext">${segsHtml(l, lang)}</div>${roLineOn(lang) ? `<div class="vro">${esc(roLine(l, lang))}</div>` : ''}
        ${l.tr ? `<div class="vtr notr">${esc(l.tr)}</div>` : ''}${l.tr2 ? `<div class="vtr notr tr2">${esc(l.tr2)}</div>` : ''}${k.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(k.why)}</div>` : ''}
        <div class="chips sr-tags">${(k.reasons || []).map(r => `<span class="tag">${tr(srReason(r))}${r === 'repeated' && k.count > 1 ? ` ×${k.count}` : ''}</span>`).join('')}</div></div>
      <button class="icon-btn" data-add="${l.idx}" title="${tr('Make a sentence card')}">${icon('plus', 18)}</button></div>`; }).join('') :
    `<div class="empty" style="padding:24px 10px">${tr(S.song.song.kind === 'video' ? 'No key lines found in this video.' : 'No key lines found in this song.')}</div>`;
  hydrate(box);
  $$('.sr-line', box).forEach(el => el.onclick = e => {
    const idx = +el.dataset.idx, w = e.target.closest('.seg-w');
    if (w) return wordSheet(JSON.parse(w.dataset.ks), idx, JSON.parse(w.dataset.rs || '[]'));
    if (e.target.closest('[data-add]')) return sentenceCardSheet(idx);
    srPlay(byIdx[idx]);
  });
}
function srPlay(l) {
  const d = S.song, p = player();
  if (!l || l.start == null || !d.audio) return;
  loadSong({ song: { ...d.song, position: 0 }, audio: d.audio });
  const at = () => { p.currentTime = Math.max(0, l.start - 0.05); S.srEnd = l.end + 0.2; p.play().catch(() => { }); };
  if (p.readyState >= 1) at(); else p.addEventListener('loadedmetadata', at, { once: true });
  if (!p._srStop) { p._srStop = true; p.addEventListener('timeupdate', () => { if (S.srEnd && p.currentTime >= S.srEnd) { p.pause(); S.srEnd = 0; } }); }
}
function srWords() {
  const d = S.song, lang = d.song.lang, box = $('#sr-words'); if (!box) return;
  const kw = d.key_words;
  box.innerHTML = kw.length ? kw.map(w => w.lemma ? `<div class="word-row" data-k="${esc(w.lemma)}">
      <button class="check ${S.srPick.has(w.lemma) ? 'on' : ''}" ${w.status === 'deck' ? 'disabled' : ''}>${icon('check', 15)}</button>
      <div style="min-width:0;flex:1"><div class="w" lang="${lang}">${esc(w.form || w.lemma)}${w.form && w.form !== w.lemma ? ` <span class="w-dict">${esc(w.lemma)}</span>` : ''}</div>
        <div class="g notr" data-g="${esc(w.lemma)}"></div>${w.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(w.why)}</div>` : ''}</div>
      <span class="n">${(w.reasons || []).filter(r => r !== 'repeated').map(r => `<span class="tag">${tr(srReason(r))}</span>`).join(' ')} ${w.count > 1 ? `×${w.count}` : ''} ${w.status !== 'new' ? statusTag(w.status) : ''}</span></div>` :
    `<div class="word-row"><div style="min-width:0;flex:1"><div class="w" lang="${lang}">${esc(w.word)}</div>${w.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(w.why)}</div>` : ''}</div></div>`).join('') :
    `<div class="empty" style="padding:24px 10px">${tr(S.song.song.kind === 'video' ? 'No key words found in this video.' : 'No key words found in this song.')}</div>`;
  hydrate(box);
  const btn = () => { const b = $('#sr-add'); if (b) { b.innerHTML = `${icon('plus', 18)} ${tr(`Add ${S.srPick.size} to deck`)}`; b.disabled = !S.srPick.size; } };
  btn();
  $('#sr-add').onclick = () => addCardsSheet([...S.srPick], null, Object.fromEntries(kw.filter(w => w.lemma).map(w => [w.lemma, w.r || ''])), { after: added => added && pageSongReview({ id: d.song.id }) });
  const list = kw.filter(w => w.lemma);
  $$('.word-row[data-k]', box).forEach(r => {
    const k = r.dataset.k, chk = $('.check', r);
    chk.onclick = e => { e.stopPropagation(); if (chk.disabled) return; S.srPick.has(k) ? S.srPick.delete(k) : S.srPick.add(k); chk.classList.toggle('on'); btn(); };
    r.onclick = () => { const items = list.map(w => ({ lemma: w.lemma, line: w.lines?.[0], r: w.r || '' })); wordSheet(null, null, [], { items, pos: items.findIndex(x => x.lemma === k) }); };
  });
  for (const w of list) {
    api('word', { lang, lemma: w.lemma, reading: w.r || null }).then(r => {
      const g = $(`#sr-words .g[data-g="${CSS.escape(w.lemma)}"]`);
      if (g) g.textContent = (r.reading && lang !== 'ko' ? r.reading + ' · ' : '') + (r.entries[0] ? r.entries[0].glosses.slice(0, 2).join('; ') : '');
    }).catch(() => { });
  }
}
S.listeners.meaning = [m => {
  if (S.page !== 'sreview' || S.song?.song.id !== m.id) return;
  if (m.error) { S.song.meaning_busy = false; toast(m.error, 'bad'); srMeaning(); return; }
  if (m.done) pageSongReview({ id: m.id });
}];
