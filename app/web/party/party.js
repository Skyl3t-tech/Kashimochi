// KM remote, the karaoke party (party.html; features/party): join with the party's code and a name tag, then the
// queue (move, take out, who added what) and every song of the library to add; a song the library doesn't have can
// be found on YouTube, and the computer downloads it and makes its karaoke version while it waits in the queue.
// Its own small page (no app code): the guest's key is kept here and as a cookie, until the party ends.
const P = { key: localStorage.getItem('km_party') || '', tab: 'queue', state: null, lib: null, q: '', yt: null, ytQ: '', busy: false };
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// the remote in the phone's language, from the app's translations (web/i18n), English otherwise
const T = { dict: {} };
async function loadWords() {
  const l = (navigator.language || 'en').toLowerCase();
  const lang = l.startsWith('zh') ? (/(tw|hk|mo|hant)/.test(l) ? 'zh-Hant' : 'zh-Hans') : ['fr', 'es', 'ja', 'ko'].find(x => l.startsWith(x));
  if (!lang) return;
  try { const r = await fetch(`i18n/${lang}.json`); if (r.ok) T.dict = await r.json(); } catch (e) { }
}
const tr = (s, x = {}) => Object.entries(x).reduce((t, [k, v]) => t.replace(`{${k}}`, v), T.dict[s] || s);

// short news stack up (Tobi UI's toasts, as in the app); when something fails, Mochi says it
function toast(msg, bad) { if (bad) mochiSay(msg, { mood: 'sorry' }); else TobiUI.toast(msg); }
async function call(name, args = {}) {
  const r = await fetch(`party/api/${name}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Party': P.key }, body: JSON.stringify(args) })
    .catch(() => { throw new Error(tr('The computer didn’t answer. Is かしもち still open?')); });
  const d = await r.json().catch(() => ({ ok: false, error: tr('The computer didn’t answer. Is かしもち still open?') }));
  if (!d.ok) throw new Error(d.error || 'Error');
  return d.result;
}
const fmt = s => s ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}` : '';
const look = s => {  // the computer's colours
  if (!s?.look) return;
  const h = document.documentElement, dark = s.look.theme === 'dark' || (s.look.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  h.dataset.theme = dark ? 'dark' : 'light'; h.dataset.palette = s.look.palette || 'tobiume';
  if (s.look.accent) { h.dataset.custom = '1'; h.style.setProperty('--custom', s.look.accent); }
};

// KM remote's logo: Mochi with a remote in his hand (its signal and "KM" in the flavour's colour), at the top; the
// letters are the app's rounded font made as heavy as かしもち on the app's icon (logo.svg)
const LOGO = `<svg class="km-logo" viewBox="0 0 264 72" role="img" aria-label="KM remote">
  <defs><radialGradient id="kmg" cx="50%" cy="35%" r="70%"><stop offset="0" stop-color="var(--mochi-skin-1)"/><stop offset=".7" stop-color="var(--mochi-skin-2)"/><stop offset="1" stop-color="var(--mochi-skin-3)"/></radialGradient></defs>
  <ellipse cx="34" cy="66" rx="24" ry="3.5" fill="var(--mochi-ground)" opacity=".18"/>
  <path d="M34 16C52 16 63 29 64 46C64.5 58 55 62 34 62C13 62 3.5 58 4 46C5 29 16 16 34 16Z" fill="url(#kmg)" stroke="var(--mochi-edge)" stroke-width="1.6"/>
  <ellipse cx="25" cy="24" rx="7" ry="3" fill="var(--mochi-skin-1)" opacity=".85" transform="rotate(-18 25 24)"/>
  <path d="M20 37q4-4.5 8 0M40 37q4-4.5 8 0" fill="none" stroke="var(--mochi-ink)" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M29 43q5 6 10 0z" fill="var(--mochi-ink)"/>
  <ellipse cx="15" cy="46" rx="4.5" ry="2.6" fill="var(--mochi-blush)" opacity=".6"/><ellipse cx="53" cy="46" rx="4.5" ry="2.6" fill="var(--mochi-blush)" opacity=".6"/>
  <rect x="55" y="33" width="9" height="19" rx="3.4" transform="rotate(18 59.5 42.5)" fill="var(--accent)"/>
  <circle cx="61.2" cy="37.6" r="1.7" fill="var(--on-accent)"/>
  <ellipse cx="57" cy="50" rx="7" ry="4.6" fill="url(#kmg)" stroke="var(--mochi-edge)" stroke-width="1.2"/>
  <path d="M66 26q4 3 4 8M70 20q7 5 7 14" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/>
  <text x="87" y="49" style="font-family: 'M PLUS Rounded 1c', var(--font-display)" font-weight="800" font-size="31" letter-spacing=".3" stroke-width="1.6" stroke-linejoin="round" paint-order="stroke"><tspan fill="var(--accent)" stroke="var(--accent)">KM</tspan><tspan fill="var(--mochi-ink)" stroke="var(--mochi-ink)" dx="7">remote</tspan></text>
</svg>`;

// Mochi brings the app's messages: in a corner, with a bubble (and a button when there's something to do)
function mochiSay(text, { mood = 'joy', action, stay } = {}) {
  let box = $('#pm');
  if (!box) {
    box = document.createElement('div'); box.id = 'pm'; box.className = 'pm';
    box.innerHTML = `<div class="pm-fig"></div><div class="pm-bubble"><div class="pm-t"></div><div class="pm-a"></div></div>`;
    document.body.appendChild(box);
    box.querySelector('.pm-fig').innerHTML = mochiFigure(mood);
    box.onclick = e => { if (!e.target.closest('button')) box.classList.remove('on'); };
  } else mochiMood(box.querySelector('.mochi-fig'), mood);
  box.querySelector('.pm-t').textContent = text;
  const a = box.querySelector('.pm-a');
  a.innerHTML = action ? `<button class="btn primary small">${esc(action.label)}</button>` : '';
  if (action) a.firstChild.onclick = () => { box.classList.remove('on'); action.run(); };
  box.classList.remove('on'); void box.offsetWidth; box.classList.add('on');
  clearTimeout(P.mochiT);
  if (!stay) P.mochiT = setTimeout(() => box.classList.remove('on'), action ? 9000 : 4500);
}

// ---------------------------------------------------------------- joining
function drawJoin(err) {
  const code = new URLSearchParams(location.search).get('code') || '';
  $('#pt').innerHTML = `<div class="pt-join"><div class="pt-logo">${LOGO}</div>
    <div class="pt-welcome"><div class="pt-wb">${tr('Welcome to the karaoke party! Pick a name tag: everyone will see it next to the songs you add.')}</div>${mochiFigure('cheer')}</div>
    <input class="input" id="j-name" maxlength="24" placeholder="${tr('Your name tag')}" autocomplete="nickname">
    <input class="input" id="j-code" placeholder="${tr('Party code')}" value="${esc(code)}" ${code ? 'hidden' : ''} autocapitalize="characters">
    <button class="btn primary" id="j-go" style="width:100%;justify-content:center;margin-top:6px">${tr('Join')}</button>
    <div class="err" id="j-err">${esc(err || '')}</div></div>`;
  const go = async () => {
    const name = $('#j-name').value.trim(), c = $('#j-code').value.trim();
    if (!name) return $('#j-name').focus();
    try {
      const r = await fetch('party/join', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: c, name }) });
      const d = await r.json();
      if (!d.ok) throw new Error(d.error);
      P.key = d.key; localStorage.setItem('km_party', P.key);
      history.replaceState(null, '', location.pathname);
      start();
    } catch (e) { $('#j-err').textContent = e.message || tr('This party has ended, or the code isn’t right.'); }
  };
  $('#j-go').onclick = go;
  $('#j-name').onkeydown = e => { if (e.key === 'Enter') go(); };
  $('#j-name').focus();
}

// ---------------------------------------------------------------- the remote
const STATUS = { downloading: 'Downloading…', making: 'Making the karaoke version…', failed: 'Couldn’t be prepared' };
// a song not ready yet: what's being done and a bar (downloading, then its karaoke version)
const status = s => {
  if (s.status === 'ready') return '';
  if (s.status === 'failed') return `<span class="pt-st bad">${tr(STATUS.failed)}</span>`;
  const pct = s.progress != null ? Math.round(s.progress * 100) : null;
  return `<div class="pt-prog ${pct == null ? 'indet' : ''}"><i style="width:${pct ?? 30}%"></i></div>
    <span class="pt-pt">${s.step ? tr(s.step) : tr(STATUS[s.status] || 'Getting ready…')}${pct != null ? ` · ${pct}%` : ''}</span>`;
};
const cover = (url, wide) => `<div class="pt-cover ${wide ? 'wide' : ''}" style="${url ? `background-image:url('${esc(url)}')` : ''}"></div>`;

// The page is drawn in four parts, each only when it changed: the state comes every 2 seconds, and drawing it all again
// would stop what is moving (the pill, a swiped song, a song on its way out) and take the button from under a finger.
const drawn = {};
function part(id, html, bind, sig = html) {
  const el = $('#' + id); if (drawn[id] === sig && el.firstChild) return;
  drawn[id] = sig; el.innerHTML = html; bind?.(el);
}
function frame() {
  if ($('#p-tabs')) return;
  Object.keys(drawn).forEach(k => delete drawn[k]);
  $('#pt').innerHTML = `<div class="pt-top"><div class="pt-logo">${LOGO}</div><button class="pt-tag" id="p-tag" title="${tr('Change')}"></button></div>
    <div class="seg moved pt-tabs" id="p-tabs" role="tablist">${['queue', 'add'].map(t => `<button role="tab" data-value="${t}" aria-selected="${P.tab === t}"></button>`).join('')}</div>
    <div id="p-now"></div><div id="p-body"></div>`;
  TobiUI.tabs($('#p-tabs')); $('#p-tabs').addEventListener('tu:change', e => openTab(e.detail.value));
  $('#p-tag').onclick = async () => {
    const n = (prompt(tr('Your name tag'), P.state.name) || '').trim();
    if (n && n !== P.state.name) { P.state = await call('rename', { tag: n }).catch(e => (toast(e.message, true), P.state)); draw(); }
  };
}
function openTab(tab) {
  P.tab = tab; TobiUI.get($('#p-tabs'), 'tabs').select(tab, { silent: true }); draw();
  if (tab === 'add') { loadLib(); setTimeout(() => $('#p-q')?.focus(), 50); }
}
function draw() {
  const s = P.state; if (!s) return;
  frame();
  $('#p-tag').textContent = `🏷️ ${s.name}`;
  const names = { queue: `${tr('Queue')} (${s.queue.length})`, add: tr('Add songs') };
  $$('#p-tabs button').forEach(b => { if (b.textContent !== names[b.dataset.value]) b.textContent = names[b.dataset.value]; b.classList.toggle('on', b.dataset.value === P.tab); });
  const pl = s.player;  // (its time moves by itself, below: not a reason to draw the buttons again)
  part('p-now', P.tab === 'queue' ? drawNow(s) : '', bindNow, P.tab === 'queue' ? JSON.stringify([s.now && [s.now.id, s.now.title, s.now.artist, s.now.cover], s.skip, pl && { ...pl, t: 0, age: 0, at: 0 }]) : '');
  if (P.tab === 'queue') drawQueue(s);
  else part('p-body', drawAdd(s), bindRows);
}
function bindNow() {
  document.querySelectorAll('[data-c]').forEach(b => b.onclick = () => control(b.dataset.c, b.dataset.v != null ? +b.dataset.v : null));
  $('#pc-sound')?.addEventListener('click', soundSheet);
  document.querySelectorAll('[data-step]').forEach(b => {  // a tap jumps; holding picks how far (the computer keeps it)
    let t = null, held = false;
    b.onpointerdown = () => { held = false; t = setTimeout(() => { held = true; stepSheet(); }, 500); };
    b.onpointerup = b.onpointerleave = b.onpointercancel = () => clearTimeout(t);
    b.oncontextmenu = e => e.preventDefault();
    b.onclick = () => { if (!held) control(b.dataset.step); };
  });
  const seek = $('#pc-seek');
  if (seek) {
    seek.onpointerdown = () => { P.seeking = true; };
    seek.oninput = () => { $('#pc-t').textContent = fmt(+seek.value / 10); };
    seek.onchange = () => { P.seeking = false; control('seek', +seek.value / 10); };
  }
  $('#p-skip')?.addEventListener('click', async () => { try { P.state = await call('skip'); P.state.skip = null; draw(); } catch (e) { toast(e.message, true); } });
}
function drawNow(s) {
  const skip = s.skip ? `<button class="btn primary pt-skip" id="p-skip">⏭ ${tr(s.skip === 'intro' ? 'Skip the intro' : 'Skip to the next line')}</button>` : '';
  return s.now ? `<div class="pt-now"><div class="pt-now-h">${cover(s.now.cover)}<div class="pt-t"><div class="k">${tr('Now singing')}</div><b>${esc(s.now.title)}</b><span class="a">${esc(s.now.artist)}</span></div></div>${controls(s.player)}</div>${skip}` : '';
}
const act = async (name, args, msg) => {
  try { P.state = await call(name, args); if (msg) toast(msg); } catch (e) { toast(e.message, true); }
  draw();
};
// The queue: each song keeps its own row from one state to the next. A song that left goes off to the horizon while the
// others close up; one is moved by its handle, or swiped to the left to take it out (its ✕ and its ⋯ do it too).
const queueRow = (x, i) => `${cover(x.cover)}
    <div class="pt-t"><b>${i + 1}. ${esc(x.title)}</b><span class="a">${esc(x.artist)}</span>${x.by ? `<span class="pt-by">${esc(tr('added by {x}', { x: x.by }))}</span>` : ''}${status(x)}</div>
    <button class="pt-btn" data-more title="${tr('More')}">⋯</button>
    <button class="pt-btn" data-rm title="${tr('Remove')}">✕</button>`;
async function songGoes(el) {
  el.dataset.gone = '';
  if (el.contains(document.activeElement)) document.activeElement.blur();
  await TobiUI.collapse(el, { look: 'horizon' }).play();
  el.remove();
  if (P.tab === 'queue' && P.state) draw();
}
function drawQueue(s) {
  let list = $('#p-list');
  if (!list) {
    if (!s.queue.length) return part('p-body', `<div class="pt-card"><div class="pt-empty">${tr('Nothing in the queue yet. Add a song!')}<br><br><button class="btn primary" id="p-first">${tr('Add songs')}</button></div></div>`, () => { $('#p-first').onclick = () => openTab('add'); });
    drawn['p-body'] = 'queue'; $('#p-body').innerHTML = '<div class="pt-card" id="p-list"></div>'; list = $('#p-list');
    TobiUI.lift(list);
    // (counted without a song that is still on its way out)
    list.addEventListener('tu:move', e => act('move', { id: e.detail.item.dataset.id, to: $$('.pt-song:not([data-gone])', list).indexOf(e.detail.item) }));
    list.onclick = e => {
      const id = e.target.closest('.pt-song')?.dataset.id; if (!id) return;
      if (e.target.closest('[data-more]')) songMenu(id);
      if (e.target.closest('[data-rm]')) act('remove', { id });
    };
  }
  if ('lifting' in list.dataset) return;  // a song is in the hand
  const rows = $$('.pt-song:not([data-gone])', list), ids = s.queue.map(x => x.id);
  rows.filter(r => !ids.includes(r.dataset.id)).forEach(songGoes);
  const kept = rows.filter(r => ids.includes(r.dataset.id)), was = new Map(kept.map(r => [r, r.getBoundingClientRect().top]));
  let after = null;
  s.queue.forEach((x, i) => {
    let r = kept.find(k => k.dataset.id === x.id);
    if (!r) {
      r = document.createElement('div'); r.className = 'pt-song tu-swipe'; r.dataset.id = x.id;
      r.innerHTML = `<div class="pt-row tu-swipe-row"></div><span class="pt-grip" data-grip tabindex="0" role="button" title="${tr('Drag to change the order')}">⠿</span>
        <div class="tu-swipe-actions"><button class="tu-danger" data-rm>${tr('Remove')}</button></div>`;
      list.append(r); TobiUI.swipe(r);
      if (kept.length) r.animate([{ opacity: 0, translate: '0 12px' }, { opacity: 1, translate: '0 0' }], { duration: TobiUI.reduced() ? 0 : 260, easing: 'ease-out' });
    }
    const html = queueRow(x, i);
    if (r._html !== html) { r._html = html; $('.pt-row', r).innerHTML = html; }
    let next = after ? after.nextElementSibling : list.firstElementChild;
    while (next && 'gone' in next.dataset) next = next.nextElementSibling;
    if (next !== r) list.insertBefore(r, next);
    after = r;
  });
  if (rows.length === kept.length && !TobiUI.reduced()) kept.forEach(r => {  // moved by someone else: it glides to its place
    const by = was.get(r) - r.getBoundingClientRect().top;
    if (Math.abs(by) > 2) r.animate([{ translate: `0 ${by}px` }, { translate: '0 0' }], { duration: 260, easing: 'ease-out' });
  });
  if (!s.queue.length && !$('.pt-song', list)) { list.remove(); drawn['p-body'] = null; drawQueue(s); }
}
const SVG = {
  play: '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M8 5v14l11-7z" fill="currentColor"/></svg>',
  pause: '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M7 5h4v14H7zM13 5h4v14h-4z" fill="currentColor"/></svg>',
  back: '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 12a8 8 0 1 0 2.5-5.8"/><path d="M6 2v5h5"/></svg>',
  fwd: '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M20 12a8 8 0 1 1-2.5-5.8"/><path d="M18 2v5h-5"/></svg>',
  restart: '<svg viewBox="0 0 24 24" width="18" height="18"><path d="M6 5h2v14H6zM20 5v14L9 12z" fill="currentColor"/></svg>',
};
// the Sing page's control bar (but the queue, which is right here, recording, and full screen): sent to the computer, which does it
function controls(pl) {
  if (!pl) return '';
  const k = pl.key || 0, on = (x, cls = 'on') => x ? cls : '';
  return `<div class="pt-seek"><span class="mono" id="pc-t">${fmt(plTime())}</span><input type="range" id="pc-seek" min="0" max="${Math.round((pl.dur || 0) * 10)}" value="${Math.round(plTime() * 10)}"><span class="mono">${fmt(pl.dur)}</span></div>
    <div class="pt-main">
      <button class="pt-btn" data-c="restart" title="${tr('From the start')}">${SVG.restart}</button>
      <button class="pt-btn pt-step" data-step="back" title="${tr('Back {n} s (hold to change)', { n: pl.step || 10 })}">${SVG.back}<b>${pl.step || 10}</b></button>
      <button class="pt-btn big" data-c="pp" title="${tr('Play or pause')}">${pl.playing ? SVG.pause : SVG.play}</button>
      <button class="pt-btn pt-step" data-step="fwd" title="${tr('Forward {n} s (hold to change)', { n: pl.step || 10 })}">${SVG.fwd}<b>${pl.step || 10}</b></button>
    </div>
    <div class="pt-ctl">
      <button class="pt-btn" id="pc-sound" title="${tr('Music and guide vocal volume')}">🔊</button>
      <span class="pt-pair"><button class="pt-btn" data-c="key" data-v="-1" title="${tr('Key')} −">−</button><b class="mono" title="${tr('Key')}">${k > 0 ? '+' + k : k}</b><button class="pt-btn" data-c="key" data-v="1" title="${tr('Key')} +">+</button></span>
      <button class="pt-btn ${on(pl.mic)}" data-c="mic" title="${tr('Microphone on or off')}">🎤</button>
      <span class="pt-pair"><button class="pt-btn" data-c="subsz" data-v="-1" title="${tr('Smaller')}">A−</button><button class="pt-btn" data-c="subsz" data-v="1" title="${tr('Bigger')}">A+</button></span>
    </div>`;
}
// the computer's time, moved on since it said it (it says it every second or so)
function plTime() {
  const pl = P.state?.player; if (!pl) return 0;
  const t = pl.t + (pl.playing ? ((performance.now() - P.plAt) / 1000 + (pl.age || 0)) * (pl.rate || 1) : 0);
  return Math.max(0, Math.min(pl.dur || t, t));
}
const control = (what, value) => call('control', { what, value }).then(() => setTimeout(refresh, 400)).catch(e => toast(e.message, true));
// the sound: music, guide vocal and speed, like the computer's sound panel
function soundSheet() {
  const pl = P.state?.player; if (!pl) return;
  $('.pt-scrim')?.remove();
  const el = document.createElement('div'); el.className = 'pt-scrim';
  const row = (id, label, v, min, max, unit) => `<div class="pt-sl"><div class="row"><b>${label}</b><span class="mono" id="${id}-v">${Math.round(v)}${unit}</span></div><input type="range" id="${id}" min="${min}" max="${max}" step="5" value="${Math.round(v)}"></div>`;
  el.innerHTML = `<div class="pt-sheet">${row('ps-music', tr('Music'), (pl.music ?? 1) * 100, 0, 100, '%')}${row('ps-guide', tr('Guide vocal'), (pl.guide ?? 0) * 100, 0, 100, '%')}${row('ps-speed', tr('Speed'), (pl.rate || 1) * 100, 50, 125, '%')}
    <button class="pt-item cancel" data-x>${tr('Close')}</button></div>`;
  document.body.appendChild(el);
  el.onclick = e => { if (e.target === el || e.target.closest('[data-x]')) el.remove(); };
  [['ps-music', 'music'], ['ps-guide', 'guide'], ['ps-speed', 'speed']].forEach(([id, what]) => {
    const r = $('#' + id, el); let t;
    r.oninput = () => { $('#' + id + '-v', el).textContent = r.value + '%'; clearTimeout(t); t = setTimeout(() => control(what, +r.value / 100), 200); };
  });
}
// how far back and forward jump: 5 to 60 s
function stepSheet() {
  const cur = P.state?.player?.step || 10;
  $('.pt-scrim')?.remove();
  const el = document.createElement('div'); el.className = 'pt-scrim';
  el.innerHTML = `<div class="pt-sheet"><div class="pt-sh-h"><div class="pt-t"><b>${tr('Back and forward')}</b><span class="a">${tr('How far a tap jumps')}</span></div></div>
    ${[5, 10, 15, 30, 60].map(n => `<button class="pt-item" data-n="${n}">${n === cur ? '✓' : '⏱️'} ${n} s</button>`).join('')}
    <button class="pt-item cancel" data-x>${tr('Cancel')}</button></div>`;
  document.body.appendChild(el);
  el.onclick = e => {
    const n = e.target.closest('[data-n]');
    if (n) { control('stepsize', +n.dataset.n); if (P.state.player) P.state.player.step = +n.dataset.n; draw(); }
    if (n || e.target === el || e.target.closest('[data-x]')) el.remove();
  };
}
function drawAdd(s) {
  const inQ = new Set(s.queue.map(x => x.id)), q = P.q.trim().toLowerCase();
  const lib = P.lib || [];
  const hits = (q ? lib.filter(x => `${x.title} ${x.artist} ${x.latin}`.toLowerCase().includes(q)) : lib).slice(0, 80);
  const row = x => `<div class="pt-row" data-id="${esc(x.id)}">${cover(x.cover)}<div class="pt-t"><b>${esc(x.title)}</b><span class="a">${esc(x.artist)}</span>${x.status === 'ready' ? '' : `<span class="pt-st">${tr('No karaoke version yet: it’ll be made')}</span>`}</div>
    <button class="pt-btn" data-more title="${tr('More')}">⋯</button>
    <button class="pt-btn add" data-add ${inQ.has(x.id) ? 'disabled' : ''} title="${inQ.has(x.id) ? tr('Already in the queue') : tr('Add')}">${inQ.has(x.id) ? '✓' : '+'}</button></div>`;
  const yt = P.yt && P.ytQ === P.q.trim() ? (P.yt.length ? `<div class="pt-sec">YouTube</div><div class="pt-card">${P.yt.map((x, i) => `<div class="pt-row">${cover(x.thumb, true)}
      <div class="pt-t"><b>${esc(x.title)}</b><span class="a">${esc(x.channel)}${x.duration ? ` · ${fmt(x.duration)}` : ''}</span></div>
      <button class="pt-btn add" data-yt="${i}" title="${tr('Add')}">+</button></div>`).join('')}</div>` : `<div class="pt-empty">${tr('No results.')}</div>`) : '';
  return `<div class="pt-search"><input class="input" id="p-q" type="search" placeholder="${tr('Search the library')}" value="${esc(P.q)}"></div>
    ${P.lib == null ? `<div class="pt-empty">…</div>` : hits.length ? `<div class="pt-card">${hits.map(row).join('')}</div>`
      : `<div class="pm-inline">${mochiFigure(P.busy ? 'idle' : 'surprised')}<div class="pm-bubble"><div class="pm-t">${q.length >= 2 ? tr('“{x}” isn’t in the library. Let’s look for it on YouTube!', { x: esc(P.q.trim()) }) : tr('No song matches.')}</div>
          ${q.length >= 2 ? `<div class="pm-a"><button class="btn primary small" id="p-yt" ${P.busy ? 'disabled' : ''}>${P.busy ? tr('Searching YouTube') : tr('Search YouTube')}</button></div>` : ''}</div></div>`}
    ${q.length >= 2 && hits.length ? `<button class="btn tonal pt-yt" id="p-yt" ${P.busy ? 'disabled' : ''}>${P.busy ? tr('Searching YouTube') : tr('Not here? Search YouTube for “{x}”', { x: esc(P.q.trim()) })}</button>` : ''}${yt}`;
}
function bindRows() {
  document.querySelectorAll('.pt-row').forEach(r => {
    const id = r.dataset.id;
    r.querySelector('[data-more]')?.addEventListener('click', () => songMenu(id));
    r.querySelector('[data-add]')?.addEventListener('click', () => act('add', { id }, tr('Added to the queue.')));
  });
  document.querySelectorAll('[data-yt]').forEach(b => b.onclick = () => {
    const x = P.yt[+b.dataset.yt]; b.disabled = true;
    act('add_link', { url: x.url, title: x.title }, tr('Added: it’s being downloaded and made into a karaoke version.'));
  });
  const box = $('#p-q');
  if (box) {
    box.oninput = () => {
      P.q = box.value; const pos = box.selectionStart; draw(); const b = $('#p-q'); b.focus(); b.setSelectionRange(pos, pos);
    };
    box.onkeydown = e => { if (e.key === 'Enter' && P.q.trim().length >= 2 && !(P.lib || []).some(x => `${x.title} ${x.artist} ${x.latin}`.toLowerCase().includes(P.q.trim().toLowerCase()))) $('#p-yt')?.click(); };
  }
  $('#p-yt')?.addEventListener('click', async () => {
    P.busy = true; draw();
    try { P.yt = await call('search', { q: P.q.trim() }); P.ytQ = P.q.trim(); } catch (e) { toast(e.message, true); }
    P.busy = false; draw();
  });
}
// a song's menu, like the app's queue menu: play next, sing now, the key, a playlist, out of the queue
function songMenu(id) {
  const s = P.state, inQ = s.queue.findIndex(x => x.id === id), song = s.queue[inQ] || (P.lib || []).find(x => x.id === id);
  if (!song) return;
  const ready = song.status === 'ready';
  const close = () => $('.pt-scrim')?.remove();
  close();
  const el = document.createElement('div'); el.className = 'pt-scrim';
  const items = () => `<div class="pt-sheet"><div class="pt-sh-h">${cover(song.cover)}<div class="pt-t"><b>${esc(song.title)}</b><span class="a">${esc(song.artist)}</span></div></div>
    ${inQ !== 0 ? `<button class="pt-item" data-a="next">⏭️ ${tr('Play next')}</button>` : ''}
    ${inQ < 0 ? `<button class="pt-item" data-a="add">➕ ${tr('Add to the queue')}</button>` : ''}
    <button class="pt-item" data-a="sing" ${ready ? '' : 'disabled'}>🎤 ${tr('Sing now')}</button>
    <div class="pt-item pt-key ${ready ? '' : 'off'}">🎵 ${tr('Key')}<span class="spacer"></span><button class="pt-btn" data-k="-1" ${ready ? '' : 'disabled'}>−</button><b class="mono" id="pk-v">${song.key > 0 ? '+' + song.key : song.key || 0}</b><button class="pt-btn" data-k="1" ${ready ? '' : 'disabled'}>+</button></div>
    <button class="pt-item" data-a="pl">📃 ${tr('Add to a playlist')}</button>
    ${inQ >= 0 ? `<button class="pt-item bad" data-a="rm">🗑️ ${tr('Remove from the queue')}</button>` : ''}
    <button class="pt-item cancel" data-a="x">${tr('Cancel')}</button></div>`;
  el.innerHTML = items(); document.body.appendChild(el);
  el.onclick = async e => {
    if (e.target === el) return close();
    const k = e.target.closest('[data-k]');
    if (k) {
      const semi = Math.max(-6, Math.min(6, (song.key || 0) + +k.dataset.k));
      try {
        const r = await call('key', { id, semi }); song.key = r.key; P.state = r.state;
        $('#pk-v').textContent = song.key > 0 ? '+' + song.key : song.key;
        if (!r.ready) toast(tr('Getting this key ready…'));
      } catch (err) { toast(err.message, true); }
      return;
    }
    const a = e.target.closest('[data-a]')?.dataset.a; if (!a) return;
    if (a === 'x') return close();
    if (a === 'next') { close(); return act('next', { id }, tr('It plays next.')); }
    if (a === 'add') { close(); return act('add', { id }, tr('Added to the queue.')); }
    if (a === 'sing') { close(); return act('sing', { id }, tr('It starts on the computer.')); }
    if (a === 'rm') { close(); return act('remove', { id }); }
    if (a === 'pl') {  // the playlists, then back
      let pls = [];
      try { pls = await call('playlists'); } catch (err) { return toast(err.message, true); }
      $('.pt-sheet', el).innerHTML = `<div class="pt-sh-h"><div class="pt-t"><b>${tr('Add to a playlist')}</b><span class="a">${esc(song.title)}</span></div></div>
        ${pls.map(p => `<button class="pt-item" data-pl="${p.id}">${p.songs.includes(id) ? '✓' : '📃'} ${esc(p.name)} <span class="faint">(${p.n})</span></button>`).join('')}
        <button class="pt-item" data-pl="new">➕ ${tr('New playlist')}</button><button class="pt-item cancel" data-a="x">${tr('Cancel')}</button>`;
      $$('[data-pl]', el).forEach(b => b.onclick = async ev => {
        ev.stopPropagation();
        if (b.dataset.pl === 'new') {
          const plname = (prompt(tr('New playlist')) || '').trim(); if (!plname) return;
          await call('playlist_new', { id, plname }).then(() => toast(tr('Added to the playlist.'))).catch(err => toast(err.message, true));
        } else await call('playlist_add', { id, pl: +b.dataset.pl }).then(() => toast(tr('Added to the playlist.'))).catch(err => toast(err.message, true));
        close();
      });
    }
  };
}
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
async function loadLib() {
  try { P.lib = await call('library'); } catch (e) { toast(e.message, true); P.lib = []; }
  if (P.tab === 'add') { const pos = $('#p-q')?.selectionStart; draw(); if (pos != null) { $('#p-q').focus(); $('#p-q').setSelectionRange(pos, pos); } }
}

// the queue as it is now, every few seconds (others change it too); not while typing a search
async function refresh() {
  try {
    const s = await call('state');
    look(s); P.state = s; P.fails = 0; P.plAt = performance.now();
    if (!P.seeking && (P.tab === 'queue' || !document.activeElement || document.activeElement.id !== 'p-q')) draw();
  } catch (e) {
    if (/ended|isn’t in it|isn't in it/.test(e.message)) { clearInterval(P.timer); localStorage.removeItem('km_party'); P.key = ''; drawJoin(tr('The party has ended.')); }
    else if (++P.fails === 3) toast(tr('The computer didn’t answer. Is かしもち still open?'), true);  // (it keeps trying)
  }
}
async function start() {
  try { P.state = await call('state'); look(P.state); P.plAt = performance.now(); } catch (e) { localStorage.removeItem('km_party'); P.key = ''; return drawJoin(); }
  draw();
  clearInterval(P.timer); P.timer = setInterval(refresh, 2000);
}
loadWords().then(() => P.key ? start() : drawJoin());
setInterval(() => {
  if (P.seeking || !$('#pc-seek') || !P.state?.player) return;
  const t = plTime(); $('#pc-t').textContent = fmt(t); $('#pc-seek').value = Math.round(t * 10);
}, 250);
