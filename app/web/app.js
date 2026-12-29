// Kashimochi window. Talks to server.py over /api, /upload and /events.
// the window's key: in the address on this computer; a phone keeps the one it got when it joined (parts/phone-pair.js)
const TOKEN = new URLSearchParams(location.search).get('t') || (() => { try { return localStorage.getItem('km_key') || ''; } catch (e) { return ''; } })();
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// the app's name comes from the server (app/appname.py, in boot): the static one in index.html is only the first paint
const appName = () => (S.boot && S.boot.app && S.boot.app.native) || document.title;
function applyName() { const n = appName(); document.title = n; const b = document.querySelector('.brand span'); if (b) b.textContent = n; }
// a label for work in progress (as HTML): the words, then three dots that bounce on the baseline, not the … character
// (which some fonts draw in the middle of the line)
const busy = text => `<span class="busy">${esc(tr(String(text).replace(/…$/, '')))}<span class="busy-dots" aria-hidden="true"><i></i><i></i><i></i></span></span>`;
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
// languages not studied yet (Spanish…) get their names once the app has started (S.boot.other_languages)
const langLabels = () => (S.boot?.other_languages || []).forEach(l => { LANG_LABEL[l.code] ||= l.native; });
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
const SPEEDS = [1, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7];
const rubyGlyph = lang => lang === 'zh' ? '<span style="font-weight:700;font-size:12px">pīn</span>' : '<span style="font-weight:700;font-size:13px" lang="ja">あ</span>';
function segsHtml(l, lang) {
  if (!l.segs?.length) return esc(l.text || '');  // a line with no pieces yet: its words as they are
  const kt = S.song?.karaoke_view && l.kt;  // (V, 25 Dec: no setting for it any more, it's what Karaoke does)
  if (!kt) return l.segs.map(sg => segHtml(sg, lang)).join('');
  // each piece carries when each of its characters is sung ("start-end,start-end"); spaces and punctuation
  // fill together with what comes before them
  let last = l.start ?? 0;
  return l.segs.map((sg, i) => {
    const cs = kt[i] || [];
    if (cs.length) last = cs[cs.length - 1][1];
    const k = cs.length ? cs.map(c => c.join('-')).join(',') : `${last}-${last}`;
    return `<span class="ks" data-k="${k}"${l.kt_guess ? ' data-whole' : ''}>${segHtml(sg, lang)}</span>`;
  }).join('');
}
function roLine(l, lang) { return l.segs.map(sg => sg.ro || (sg.t.trim() ? sg.t : ' ')).join(lang === 'ko' ? '' : ' ').replace(/\s+/g, ' ').trim(); }
// word-by-word highlighting while a song plays
function karaokeLoop() {
  requestAnimationFrame(karaokeLoop);
  if (!S.song?.karaoke_view || !playingPage()) return;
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
  // (its time is a guess, on a phone before the karaoke version: the whole word lights when it starts)
  if ('whole' in k.dataset) p = t >= k._k[0][0] ? k._k.length : 0;
  else for (const [s, e] of k._k) p += e > s ? Math.max(0, Math.min(1, (t - s) / (e - s))) : t >= s ? 1 : 0;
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

// (V, 24 Dec) No button that does nothing: when what a press started fails and no code says so, the window does
// ("Currently unavailable", "Coming soon"). What the app does by itself in the background stays quiet.
let pressedAt = -1e9, pressing = false;
const justPressed = () => performance.now() - pressedAt < 1000;
// (V, 25 Dec) Only when the press itself did nothing: once it opened a page, a dialog or a message, or closed one, a part
// of the page that fails after it goes to the problem report and nobody is told off for it.
const stirred = () => { pressedAt = -1e9; pressing = false; };
for (const ev of ['click', 'change', 'keydown']) document.addEventListener(ev, () => { pressedAt = performance.now(); pressing = true; setTimeout(() => { pressing = false; }); }, true);
let errorsNoted = 0;
function noteError(e) {  // a page's own error, for the log the problem report carries
  console.error(e);
  if (++errorsNoted > 40 || !S.boot) return;
  const at = String(e.stack || '').split('\n').filter(x => /\.js:\d/.test(x)).slice(0, 3).map(x => x.replace(/^.*\/(?=[^/]+\.js)|\)$/g, '')).join(' < ');
  api('page_error', { text: `${e.message} (${S.page}) ${at}` }).catch(() => { });
}
function tellFailed(e) {
  if (!(e instanceof Error) || e instanceof DOMException || e.told) return;  // (DOMException: a sound's play() cut short…)
  if (!('asked' in e)) noteError(e);
  if (!('asked' in e ? e.asked && e.nav === S.nav : pressing || justPressed())) return;
  e.told = true;
  const msg = 'asked' in e ? e.message : "This didn't work. Try again.";
  if ($$('#toasts .mochi-help .mh-say').some(x => x.textContent === tr(msg))) return;
  mochiHelp(msg, { detail: 'asked' in e ? e.detail : String(e.message), code: e.code || ('asked' in e ? '' : 'UNEXPECTED') });
}
window.addEventListener('unhandledrejection', ev => tellFailed(ev.reason));
window.addEventListener('error', ev => tellFailed(ev.error));
async function api(name, args = {}) {
  const asked = justPressed(), nav = S.nav;  // (nav: a page left since then doesn't complain)
  let j;
  try {
    const r = await fetch('/api/' + name, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN }, body: JSON.stringify(args) });
    j = await r.json();
  } catch (e) { throw Object.assign(new Error("The app didn't answer."), { detail: `${name}: ${e.message}`, code: 'NO-ANSWER', asked, nav }); }
  if (!j.ok) throw Object.assign(new Error(j.error || 'Something went wrong'), { detail: j.detail || '', code: j.code || '', asked, nav });
  return j.result;
}
async function call(name, args, okMsg) {
  try { const r = await api(name, args); if (okMsg) toast(okMsg); return r; }
  catch (e) { mochiHelp(e.message, { detail: e.detail, code: e.code }); e.told = true; throw e; }
}
async function upload(file) {
  const r = await fetch('/upload', { method: 'POST', headers: { 'X-Token': TOKEN, 'X-Name': encodeURIComponent(file.name) }, body: file });
  return (await r.json()).token;
}
// in place of inline handlers (the window's Content-Security-Policy allows no inline scripts): data-goto="page" opens a
// page, img[data-hide-broken] hides itself when it can't load
document.addEventListener('click', e => { const b = e.target.closest?.('[data-goto]'); if (b) go(b.dataset.goto); });
document.addEventListener('error', e => { if (e.target?.matches?.('img[data-hide-broken]')) e.target.style.visibility = 'hidden'; }, true);
function media(url) { return url ? url + (url.includes('?') ? '&' : '?') + 't=' + TOKEN : ''; }

// ---------------------------------------------------------------- ui helpers
function toast(msg, kind = '', action = null, ms = 4200) {
  stirred();
  if (kind === 'bad') return mochiHelp(msg, { action, ms });  // when something fails, Mochi says it (parts/mochi.js)
  const t = TobiUI.toast(tr(String(msg)), { action: action ? tr(action.label) : '', onAction: action?.run, time: action ? Math.max(ms, 6000) : ms });  // a new one pushes the others back
  if (action) S.offers = [...(S.offers || []).filter(o => o.el.isConnected), { ...t, at: Date.now() }];
}
// a message with a button belongs to the page it came from: another page closes it (not one that came with the change)
function offersGo() { (S.offers || []).forEach(o => Date.now() - o.at > 700 && o.close()); }
// A dialog (docs/DESIGN.md): role=dialog and aria-modal, named by its first heading; focus moves into it, Tab stays
// inside it, Escape or a click outside closes it, and focus goes back to whatever opened it.
const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
// canClose (F30): asked before Escape or a press on the dimmed area closes the sheet (false, or a promise of false,
// keeps it open: "Leave without saving?"); its own buttons call close() as before. Sheets stack: only the top one
// answers Escape.
function sheet(html, { wide = false, onClose, canClose } = {}) {
  stirred();
  const opener = document.activeElement;
  const scrim = document.createElement('div');
  scrim.className = 'scrim';
  scrim.innerHTML = `<div class="sheet ${wide ? 'wide' : ''}" role="dialog" aria-modal="true" tabindex="-1">${html}</div>`;
  let closed = false;
  const close = () => {
    if (closed) return; closed = true; stirred();
    scrim.remove(); document.removeEventListener('keydown', onKey, true); onClose && onClose();
    if (opener && opener.isConnected) opener.focus?.({ preventScroll: true });
  };
  const onKey = e => {
    if (scrim !== $$('#sheet-root .scrim').pop()) return;  // only the dialog on top
    if (e.key === 'Escape') { e.stopPropagation(); ask(); return; }
    if (e.key !== 'Tab') return;
    const f = $$(FOCUSABLE, el).filter(x => x.offsetParent !== null);
    if (!f.length) { e.preventDefault(); el.focus(); return; }
    const first = f[0], last = f[f.length - 1];
    if (!el.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const ask = async () => { if (!canClose || (await canClose()) !== false) close(); };
  scrim.addEventListener('mousedown', e => { if (e.target === scrim && scrim === $$('#sheet-root .scrim').pop()) ask(); });
  document.addEventListener('keydown', onKey, true);
  $('#sheet-root').appendChild(scrim);
  const el = $('.sheet', scrim);
  const h = $('h1, h2, h3', el);
  if (h) { h.id = h.id || 'sh-' + Math.random().toString(36).slice(2, 8); el.setAttribute('aria-labelledby', h.id); }
  $$('[data-close]', el).forEach(b => b.onclick = close);
  hydrate(el);
  // focus the first text box (not on touch screens, where that opens the keyboard), else the main button, else the
  // dialog itself; a caller can still focus something else after
  const typing = matchMedia('(pointer: coarse)').matches ? null
    : $$('input:not([type]), input[type=text], input[type=search], input[type=number], input[type=url], textarea', el).find(x => x.offsetParent !== null);
  // a dangerous one (Delete…) starts on Cancel, so Enter never deletes by accident
  (typing || $('.btn.primary', el) || ($('.btn.danger', el) && $('[data-close]', el)) || el).focus({ preventScroll: true });
  return { el, close };
}
// Redrawing without flicker (F30): morph(el, html) puts html in el by changing only what differs, so covers aren't
// loaded again, spinners and progress bars carry on, and the scroll, focus and an open menu stay. Children are matched
// by data-id / data-song / id when they have one, else by position. Handlers set with .onclick stay on reused nodes.
// Provenance: tobi-engine 0.72.0, tobi_engine/web/core/core.js lines 129–157 and 291–325, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F30 "publish")
// (adapted: canClose and the stacking went into this app's own accessible sheet(); the pop-up rules of those lines were
// not taken: 1.10.2's menus keep theirs).
function morph(el, html) {
  if (!el) return;
  const t = document.createElement('template');
  t.innerHTML = html;
  morphKids(el, t.content);
}
const morphKey = n => n.nodeType === 1 ? (n.dataset.id || n.dataset.song || n.id || null) : null;
function morphKids(old, nu) {
  const keyed = new Map();
  [...old.childNodes].forEach(c => { const k = morphKey(c); if (k != null) keyed.set(k, c); });
  let at = old.firstChild;
  for (const n of [...nu.childNodes]) {
    const k = morphKey(n);
    let match = k != null ? keyed.get(k) : at && morphKey(at) == null && at.nodeType === n.nodeType && at.nodeName === n.nodeName ? at : null;
    if (match && match.nodeName !== n.nodeName) match = null;
    if (match) {
      if (match !== at) old.insertBefore(match, at);
      morphNode(match, n);
      at = match.nextSibling;
    } else old.insertBefore(n, at);
  }
  while (at) { const next = at.nextSibling; old.removeChild(at); at = next; }
}
function morphNode(a, b) {
  if (a.nodeType !== 1) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
  if (a.isEqualNode(b)) return;
  for (const { name } of [...a.attributes]) if (!b.hasAttribute(name)) a.removeAttribute(name);
  for (const { name, value } of [...b.attributes]) if (a.getAttribute(name) !== value) a.setAttribute(name, value);
  if ('value' in a && a !== document.activeElement && b.getAttribute('value') != null) a.value = b.getAttribute('value');
  morphKids(a, b);
}
// a line of text to type (a name…): the text, or null if cancelled
function askText(title, value = '', choices = []) {
  return new Promise(res => {
    let done = false;
    // choices: suggestions shown as chips above the box (a press fills it in)
    const chips = choices.length ? `<div class="row" style="gap:var(--sp-2);flex-wrap:wrap;margin-top:14px">${choices.map(c => `<button class="chip" data-pick="${esc(c)}">${esc(c)}</button>`).join('')}</div>` : '';
    const sh = sheet(`<h2>${esc(title)}</h2>${chips}<input class="input" id="at" value="${esc(value)}" style="margin-top:14px;width:100%">
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">OK</button></div>`, { onClose: () => { if (!done) res(null); } });
    const inp = $('#at', sh.el); inp.focus(); inp.select();
    const ok = () => { done = true; res(inp.value.trim()); sh.close(); };
    $('#ok', sh.el).onclick = ok; inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
    $$('[data-pick]', sh.el).forEach(b => b.onclick = () => { inp.value = b.dataset.pick; inp.focus(); });
  });
}
function confirmSheet(title, text, okLabel = 'OK', danger = false) {
  return new Promise(res => {
    const s = sheet(`<h2>${esc(title)}</h2><p class="muted">${esc(text)}</p>${danger ? `<p class="faint hold-note">${tr('Press and hold the button to go ahead.')}</p>` : ''}
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn ${danger ? 'danger tu-hold' : 'primary'}" id="ok" type="button">${esc(tr(okLabel))}</button></div>`,
      { onClose: () => res(false) });
    const ok = $('#ok', s.el), go = () => { res(true); s.close(); };
    if (!danger) { ok.onclick = go; return; }
    TobiUI.hold(ok, { hint: tr('Keep holding to go ahead'), again: tr('Press again to go ahead') });  // what can't be undone is held, not clicked
    ok.addEventListener('tu:confirm', go);
    ok.addEventListener('tu:hint', () => { const n = $('.hold-note', s.el); n.classList.remove('faint'); n.classList.add('on'); });
  });
}
// A menu (⋯ or right-click): arrow keys, Home/End and the first letter move between items; Enter runs one; Escape or
// Tab closes it and focus goes back to the button that opened it.
function menu(anchor, items) {
  stirred();
  $$('.menu').forEach(m => m.remove());
  const opener = anchor instanceof Element ? anchor : document.activeElement;
  const m = document.createElement('div');
  m.className = 'menu'; m.setAttribute('role', 'menu');
  const close = (back = true) => {
    if (m.isConnected) menuCloses(m);
    document.removeEventListener('mousedown', off); document.removeEventListener('keydown', onKey, true);
    if (back && opener && opener.isConnected) opener.focus?.({ preventScroll: true });
  };
  for (const it of items) {
    if (it === '-') { m.appendChild(document.createElement('hr')); continue; }
    const b = document.createElement('button');
    b.setAttribute('role', 'menuitem'); b.tabIndex = -1;
    if (it.danger) b.className = 'danger';
    b.innerHTML = (it.icon ? icon(it.icon, 20) : '') + `<span>${it.html ? it.label : esc(it.label)}</span>`;
    b.onclick = () => { close(false); it.run(); };
    m.appendChild(b);
  }
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: anchor.x, right: anchor.x + (m.offsetWidth || 0), top: anchor.y, bottom: anchor.y }; // an element, or a point {x, y}
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(10, Math.min(r.right - w, innerWidth - w - 10)) + 'px';
  m.style.top = (r.bottom + 6 + h > innerHeight ? r.top - h - 6 : r.bottom + 6) + 'px';
  const btns = $$('button', m), at = () => btns.indexOf(document.activeElement);
  const onKey = e => {
    if (!m.isConnected) { document.removeEventListener('keydown', onKey, true); return; }  // removed by other code
    const i = at(), k = e.key;
    if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (k === 'Tab') close();
    else if (k === 'ArrowDown') { e.preventDefault(); btns[(i + 1) % btns.length]?.focus(); }
    else if (k === 'ArrowUp') { e.preventDefault(); btns[(i - 1 + btns.length) % btns.length]?.focus(); }
    else if (k === 'Home') { e.preventDefault(); btns[0]?.focus(); }
    else if (k === 'End') { e.preventDefault(); btns[btns.length - 1]?.focus(); }
    else if (k.length === 1 && /\S/.test(k) && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const from = i < 0 ? 0 : i + 1, n = btns.length, c = k.toLowerCase();
      for (let j = 0; j < n; j++) { const b = btns[(from + j) % n]; if (b.textContent.trim().toLowerCase().startsWith(c)) { b.focus(); break; } }
    }
  };
  const off = e => { if (!m.contains(e.target)) close(false); };
  menuOpens(m, anchor);
  setTimeout(() => document.addEventListener('mousedown', off), 0);
  document.addEventListener('keydown', onKey, true);
  btns[0]?.focus({ preventScroll: true });
}
// Popups and menus stay inside the window (docs/DESIGN.md). Any .vlook-pop or .menu is fitted when it appears, when
// its content changes size and when the window is resized: a popup opening upward that would be cut off at the top
// opens downward instead (or the other way), one too wide is moved sideways, and one taller than the room it has
// scrolls inside.
const POP_SEL = '.vlook-pop, .menu', POP_GAP = 10;
function fitPop(el) {
  if (!el.isConnected) return;
  const sig = `${innerWidth}x${innerHeight} ${el.scrollWidth}x${el.scrollHeight}`;
  if (el._fit === sig) return;  // nothing changed since the last fit (its own max-height doesn't count)
  el.style.maxHeight = ''; el.style.overflowY = ''; el.style.marginLeft = '';
  let r = el.getBoundingClientRect();
  if (!r.width && !r.height) return;
  const fixed = getComputedStyle(el).position === 'fixed';
  if (r.top < POP_GAP || r.bottom > innerHeight - POP_GAP) {
    if (!fixed && el.offsetParent) {  // placed against its button: above or below it, whichever has room
      const a = el.offsetParent.getBoundingClientRect();
      const up = a.top - POP_GAP - 12, down = innerHeight - a.bottom - POP_GAP - 12;
      const below = r.height > up && down > up;
      Object.assign(el.style, below ? { top: 'calc(100% + 12px)', bottom: 'auto' } : { bottom: 'calc(100% + 12px)', top: 'auto' });
      const room = below ? down : up;
      if (r.height > room) { el.style.maxHeight = Math.max(120, room) + 'px'; el.style.overflowY = 'auto'; }
    } else {  // placed on the page: moved up or down, scrolling if it's taller than the window
      const h = Math.min(r.height, innerHeight - 2 * POP_GAP);
      el.style.top = Math.max(POP_GAP, Math.min(r.top, innerHeight - POP_GAP - h)) + 'px'; el.style.bottom = 'auto';
      if (r.height > h) { el.style.maxHeight = h + 'px'; el.style.overflowY = 'auto'; }
    }
    r = el.getBoundingClientRect();
  }
  const dx = r.left < POP_GAP ? POP_GAP - r.left : r.right > innerWidth - POP_GAP ? innerWidth - POP_GAP - r.right : 0;
  if (dx) el.style.marginLeft = dx + 'px';
  el._fit = `${innerWidth}x${innerHeight} ${el.scrollWidth}x${el.scrollHeight}`;
}
const popSizes = new ResizeObserver(es => es.forEach(e => requestAnimationFrame(() => fitPop(e.target))));
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType !== 1) return;
  [...(n.matches(POP_SEL) ? [n] : []), ...n.querySelectorAll(POP_SEL)].forEach(el => { popSizes.observe(el); requestAnimationFrame(() => fitPop(el)); });
}))).observe(document.documentElement, { childList: true, subtree: true });
addEventListener('resize', () => $$(POP_SEL).forEach(fitPop));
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
const baseLang = () => { const b = S.boot.settings.base_lang || S.boot.settings.ui_lang || I18N.lang || 'en'; return UI_LANGS.some(([c]) => c === b) ? b : 'en'; };
// a new song's language: the one being learnt when there's only one, otherwise found by listening
const newSongLang = () => learnLangs().length === 1 ? learnLangs()[0] : 'auto';
function langChips(selected, withAuto = true, cls = '') {
  const codes = (withAuto ? ['auto'] : []).concat(learnLangs(), allLangs().filter(c => !learnLangs().includes(c)));
  return `<div class="seg langs ${cls}">${codes.map(c => `<button type="button" class="${c === selected ? 'on' : ''}" data-lang="${c}">${LANG_LABEL[c] || c}</button>`).join('')}</div>`;
}
// (V, 25 Dec) Choosing one of several: a bar with a background, and a pill that glides to the choice (.seg; .seg.long scrolls
// sideways when there are many). Choosing several: separate chips, without a bar (.chips).
// A page's search: a round button that opens into the field (Tobi UI search). onSearch: told as you type, and when cleared.
const searchBox = (id, label, value = '') => `<form class="tu-search" role="search" data-tu="search" data-clear="${esc(tr('Clear the search'))}"><button type="button" aria-label="${esc(tr(label))}" title="${esc(tr(label))}">${icon('search', 20)}</button><input type="search" id="${id}" autocomplete="off" aria-label="${esc(tr(label))}" placeholder="${esc(tr(label))}" value="${esc(value)}"></form>`;
const onSearch = (id, fn) => $('#' + id).closest('form').addEventListener('tu:search', e => fn(e.detail.value));
function bindChips(root, sel, cb) {
  $$(sel, root).forEach(b => b.onclick = () => { $$(sel, root).forEach(x => x.classList.toggle('on', x === b)); cb(b); });
}

// ---------------------------------------------------------------- theme
// A custom accent colour gets the same contrast rule as the flavours (build/tokens.py): the filled accent with its text,
// and the accent as text on the page, reach 4.5:1 (WCAG AA; computed for 4.6, so rounding can't drop them under).
const cRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const cHex = c => '#' + c.map(x => Math.round(Math.max(0, Math.min(1, x)) * 255).toString(16).padStart(2, '0')).join('');
const cLum = h => { const l = cRgb(h).map(x => x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4); return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]; };
const cCon = (a, b) => { const [x, y] = [cLum(a), cLum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const cMix = (a, b, t) => cHex(cRgb(a).map((x, i) => x * t + cRgb(b)[i] * (1 - t)));
const cPush = (c, to, against) => { for (let i = 0; i <= 100; i++) { const x = cMix(to, c, i / 100); if (against.every(a => cCon(x, a) >= 4.6)) return x; } return to; };
function customAccent(hex, dark) {
  const root = document.documentElement.style, names = ['--accent-fill', '--on-accent', '--accent-ink'];
  if (!/^#[0-9a-f]{6}$/i.test(hex || '')) { names.forEach(n => root.removeProperty(n)); return; }
  names.forEach(n => root.removeProperty(n));
  const css = getComputedStyle(document.documentElement), v = n => css.getPropertyValue(n).trim();
  const surface = v('--surface'), bg = v('--bg'), surface2 = v('--surface-2');
  if (![surface, bg, surface2].every(c => /^#[0-9a-f]{6}$/i.test(c))) return;  // the theme's colours aren't plain: leave the flavour's
  const [W, K] = ['#ffffff', '#000000'];  // white and black, the ends a colour is pushed toward (check: allow, contrast maths)
  const on = dark ? bg : W, tint = cMix(hex, dark ? surface : W, dark ? 0.22 : 0.16);
  root.setProperty('--on-accent', on);
  root.setProperty('--accent-fill', cCon(on, hex) >= 4.6 ? hex : cPush(hex, dark ? W : K, [on]));
  root.setProperty('--accent-ink', cPush(hex, dark ? W : K, [surface, surface2, bg, tint]));
}
// mochi flavours (PALETTES): tokens/palettes.js, generated from tokens/tokens.json
// light and dark spread out from the button that was pressed (Tobi UI's wipe)
function themeWipe(button, theme) {
  const was = document.documentElement.dataset.theme, dark = theme === 'dark' || (theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  S.boot.settings.theme = theme;
  if ((was === 'dark') === dark) return;
  const w = TobiUI.wipe(button);
  w.play(applyTheme).finally(() => w.destroy());
}
function applyTheme() {
  const st = S.boot.settings;
  const dark = st.theme === 'dark' || (st.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.dataset.palette = PALETTES.some(p => p[0] === st.palette) ? st.palette : PALETTES[0][0];
  if (st.accent_custom) { document.documentElement.dataset.custom = '1'; document.documentElement.style.setProperty('--custom', st.accent_custom); }
  else delete document.documentElement.dataset.custom;
  customAccent(st.accent_custom, dark);
  window.AndroidShell?.bars?.(dark, getComputedStyle(document.body).backgroundColor);  // the clock and the battery readable on it (V, 23 Dec: white on white)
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
// a phone-sized window (css/phone.css uses the same sizes): the Studio isn't offered there, it's made for a computer
const PHONE_MQ = matchMedia('(max-width: 760px), (max-height: 500px) and (pointer: coarse), (pointer: coarse) and (max-width: 1100px)');
const isPhone = () => PHONE_MQ.matches;
PHONE_MQ.addEventListener('change', () => { if (S.page === 'settings') pageSettings(); });  // (its sections: a list on a phone, a side menu on a computer)
function go(page, params = {}) {
  if (isPhone() && (page === 'studio' || page === 'kstudio')) return toast(tr('The Studio is on the computer.'));
  if (S.partyOn && ['studio', 'kstudio', 'ktakes'].includes(page)) return toast(tr('The Studio and recording are off during a karaoke party.'));
  // from one song to the next while singing (the queue moving on): full screen stays (pageSing puts it back)
  S.keepFull = !!S.vid?.full && S.page === 'sing' && page === 'sing';
  if (S.vid?.full && !S.keepFull) videoFull(false);
  if (playingPage() && page !== 'song' && page !== 'sing') {
    // still playing: it goes on in the mini player (not into the Studio, which plays on its own)
    if (S.page === 'sing') takeStop();
    const mini = page !== 'studio' && !player().paused && S.song && !isClip(S.song);
    if (IOS) iosRelease(mini);  // an iPhone: the video page's sound goes on in #player (parts/media-mix.js), if it plays on
    if (mini) miniOpen(); else stopPlayer();
  }
  // back to the song from the mini player: its page opens at once from what's already loaded
  S.backFrom = (page === 'song' || page === 'sing') && S.mini?.d?.song?.id === params.id ? S.mini.d : null;
  if (page === 'song' || page === 'sing') miniHide();
  if (page === 'studio') miniClose();
  if (S.page === 'studio' && page !== 'studio') studioStop();
  if (page === 'settings') { S.setOpen = !!params.sec; if (params.sec) S.setTab = params.sec; }  // a phone: the list, or the section asked for
  if (page !== S.page) offersGo();
  S.page = page; S.params = params; S.nav = (S.nav || 0) + 1; stirred();
  const sec = pageSection(page);
  showSection(sec); if (page !== 'settings') (S.lastPage ||= {})[sec] = { page, params };
  $$('.nav').forEach(n => n.classList.toggle('on', n.dataset.page === page || ((page === 'song' || page === 'sreview') && n.dataset.page === 'library') || (page === 'deck' && n.dataset.page === 'decks') || ((page === 'sing' && !params.practice) && n.dataset.page === 'karaoke') || ((page === 'studio' || page === 'ktakes') && n.dataset.page === 'kstudio') || (page === 'sing' && params.practice && n.dataset.page === 'kpractice') || (page === 'kplaylist' && n.dataset.page === 'kplaylists')));
  $('#main').scrollTop = 0;
  window.dispatchEvent(new Event('lyricards:page'));
  render();
}
function render() {
  const fn = { home: pageHome, library: pageLibrary, song: pageSong, sreview: pageSongReview, review: pageReview, decks: pageDecks, deck: pageDeck, stats: pageStats, settings: pageSettings, clipper: pageClipper, karaoke: pageKaraoke, sing: pageSing, studio: pageStudio, kqueue: pageQueue, ktakes: pageTakes, kstudio: pageStudioHome, kpractice: pagePractice, kplaylists: pagePlaylists, kplaylist: pagePlaylist, dev: pageDev }[S.page];
  S.drawn = pageWait(fn(S.params));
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
// After a dropped connection the window asks for what it missed (since=); when the app no longer has it, "missed"
// comes instead and the lists are drawn again (F30).
let EVENTS_LAST = null;
function connectEvents() {
  const es = new EventSource('/events?t=' + TOKEN + (EVENTS_LAST != null ? '&since=' + EVENTS_LAST : ''));
  es.onmessage = e => {
    if (e.lastEventId) EVENTS_LAST = +e.lastEventId;
    let m = JSON.parse(e.data);
    if (m.type === 'missed') m = { type: 'songs' };  // (the lists and the page's songs drawn again)
    (S.listeners[m.type] || []).forEach(f => f(m));
    if (m.type === 'song') onSongEvent(m);
    if (m.type === 'songs' && S.page === 'library') loadSongs().then(drawSongGrid);
    if (m.type === 'songs' && S.page === 'home') pageHome();
    if (m.type === 'songs' && S.page === 'karaoke') loadSongs().then(() => S.kdraw && S.kdraw());
    if (m.type === 'decks') refreshBadge();
    if (m.type === 'phone') drawPhone();  // a phone joined
    if (m.type === 'dict') { const el = $('#dict-step-' + m.lang); if (el) el.textContent = m.step; if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); reloadBoot().then(() => S.page === 'settings' && pageSettings()); } }
    if (m.type === 'gpu') { const el = $('#gpu-step'); if (el) el.textContent = m.step; if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); reloadBoot().then(() => S.page === 'settings' && pageSettings()); } }
  };
  es.onerror = () => { es.close(); setTimeout(connectEvents, 2000); };
}
function onSongEvent(m) {
  if (m.step) (S.stepAt ||= {})[m.id] = { step: m.step, at: Date.now() };  // (loadSongs: newer than a list asked before it)
  if (m.status === 'working' && m.started) S.live[m.id] = m; else if (m.status !== 'working') delete S.live[m.id];
  if (m.no_lyrics && !(S.page === 'song' && S.params.id === m.id)) toast(tr('No lyrics were found for a song.'), '', { label: tr('Open'), run: () => go('song', { id: m.id }) });
  const row = $(`.proc-row[data-id="${CSS.escape(m.id)}"]`);
  if (row) {
    const bar = $('.progress', row), step = $('.step', row);
    if (step && m.step) step.textContent = m.step;
    if (bar && m.progress != null) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    if (['ready', 'failed', 'stopped'].includes(m.status) && S.page === 'library') loadSongs().then(drawSongGrid);
    if (['ready', 'failed', 'stopped'].includes(m.status) && S.page === 'karaoke') loadSongs().then(() => S.kdraw?.());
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
      if (m.step) { $('.step', st).textContent = m.step; const h = $('#first-song-hint', st); if (h) h.hidden = !speechModelStep(m.step); }
      if (m.progress != null) { const bar = $('.progress', st); bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    }
  }
  if (S.page === 'song' && S.params.id && m.status === 'renamed' && S.params.id === m.id) go('song', { id: m.replaced_by });
}

// developer tools (only where data/dev.txt exists): Ctrl+Shift+D
document.addEventListener('keydown', e => { if (S.boot?.dev && e.ctrlKey && e.shiftKey && (e.key === 'D' || e.key === 'd')) { e.preventDefault(); go('dev'); } });
