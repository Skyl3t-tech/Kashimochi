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

function toast(msg, bad) {
  const el = document.createElement('div'); el.className = 'pt-toast' + (bad ? ' bad' : ''); el.textContent = msg;
  $('#toasts').appendChild(el); setTimeout(() => el.remove(), 3500);
}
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
  h.dataset.theme = dark ? 'dark' : 'light'; h.dataset.palette = s.look.palette || 'sakura';
  if (s.look.accent) { h.dataset.custom = '1'; h.style.setProperty('--custom', s.look.accent); }
};

// ---------------------------------------------------------------- joining
function drawJoin(err) {
  const code = new URLSearchParams(location.search).get('code') || '';
  $('#pt').innerHTML = `<div class="pt-join"><div class="mic">🎤</div><h1>${tr('Karaoke party')}</h1>
    <p class="faint">${tr('Pick a name the others will see next to the songs you add.')}</p>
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
const status = s => s.status === 'ready' ? '' : `<span class="pt-st ${s.status === 'failed' ? 'bad' : ''}">${tr(STATUS[s.status] || 'Getting ready…')}</span>`;
const cover = (url, wide) => `<div class="pt-cover ${wide ? 'wide' : ''}" style="${url ? `background-image:url('${esc(url)}')` : ''}"></div>`;

function draw() {
  const s = P.state; if (!s) return;
  const top = `<div class="pt-top"><div><div class="logo-t">KM remote</div><div class="sub">${tr('Karaoke party')}</div></div>
    <button class="pt-tag" id="p-tag" title="${tr('Change')}">🏷️ ${esc(s.name)}</button></div>
    <div class="pt-tabs"><button data-tab="queue" class="${P.tab === 'queue' ? 'on' : ''}">${tr('Queue')} (${s.queue.length})</button><button data-tab="add" class="${P.tab === 'add' ? 'on' : ''}">${tr('Add songs')}</button></div>`;
  $('#pt').innerHTML = top + (P.tab === 'queue' ? drawQueue(s) : drawAdd(s));
  document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { P.tab = b.dataset.tab; draw(); if (P.tab === 'add') { loadLib(); setTimeout(() => $('#p-q')?.focus(), 50); } });
  $('#p-tag').onclick = async () => {
    const n = (prompt(tr('Your name tag'), s.name) || '').trim();
    if (n && n !== s.name) { P.state = await call('rename', { tag: n }).catch(e => (toast(e.message, true), P.state)); draw(); }
  };
  bindRows();
  $('#p-skip')?.addEventListener('click', async () => { try { P.state = await call('skip'); P.state.skip = null; draw(); } catch (e) { toast(e.message, true); } });
}
function drawQueue(s) {
  const skip = s.skip ? `<button class="btn primary pt-skip" id="p-skip">⏭ ${tr(s.skip === 'intro' ? 'Skip the intro' : 'Skip to the next line')}</button>` : '';
  const now = s.now ? `<div class="pt-now">${cover(s.now.cover)}<div class="pt-t"><div class="k">${tr('Now singing')}</div><b>${esc(s.now.title)}</b><span class="a">${esc(s.now.artist)}</span></div></div>${skip}` : '';
  if (!s.queue.length) return now + `<div class="pt-card"><div class="pt-empty">${tr('Nothing in the queue yet. Add a song!')}<br><br><button class="btn primary" data-tab="add">${tr('Add songs')}</button></div></div>`;
  return now + `<div class="pt-card">${s.queue.map((x, i) => `<div class="pt-row" data-id="${esc(x.id)}">${cover(x.cover)}
    <div class="pt-t"><b>${i + 1}. ${esc(x.title)}</b><span class="a">${esc(x.artist)}</span>${x.by ? `<span class="pt-by">${esc(tr('added by {x}', { x: x.by }))}</span>` : ''}${status(x)}</div>
    <button class="pt-btn" data-more title="${tr('More')}">⋯</button>
    <button class="pt-btn" data-rm title="${tr('Remove')}">✕</button>
    <span class="pt-grip" data-grip title="${tr('Drag to change the order')}">⠿</span></div>`).join('')}</div>`;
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
    ${P.lib == null ? `<div class="pt-empty">…</div>` : `<div class="pt-card">${hits.length ? hits.map(row).join('') : `<div class="pt-empty">${tr('No song matches.')}</div>`}</div>`}
    ${q.length >= 2 ? `<button class="btn tonal pt-yt" id="p-yt" ${P.busy ? 'disabled' : ''}>${P.busy ? tr('Searching YouTube…') : tr('Not here? Search YouTube for “{x}”', { x: esc(P.q.trim()) })}</button>` : ''}${yt}`;
}
function bindRows() {
  const act = async (name, args, msg) => {
    try { P.state = await call(name, args); if (msg) toast(msg); draw(); } catch (e) { toast(e.message, true); }
  };
  document.querySelectorAll('.pt-row').forEach(r => {
    const id = r.dataset.id;
    r.querySelector('[data-more]')?.addEventListener('click', () => songMenu(id));
    const grip = r.querySelector('[data-grip]'); if (grip) grip.onpointerdown = e => dragRow(e, r, act);
    r.querySelector('[data-rm]')?.addEventListener('click', () => act('remove', { id }));
    r.querySelector('[data-add]')?.addEventListener('click', () => act('add', { id }, tr('Added to the queue.')));
  });
  document.querySelectorAll('[data-yt]').forEach(b => b.onclick = () => {
    const x = P.yt[+b.dataset.yt]; b.disabled = true;
    act('add_link', { url: x.url, title: x.title }, tr('Added: it’s being downloaded and made into a karaoke version.'));
  });
  const box = $('#p-q');
  if (box) {
    box.oninput = () => { P.q = box.value; const pos = box.selectionStart; draw(); const b = $('#p-q'); b.focus(); b.setSelectionRange(pos, pos); };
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
    const act = async (name, args, msg) => { try { const r = await call(name, args); if (r && r.queue) P.state = r; if (msg) toast(msg); draw(); } catch (err) { toast(err.message, true); } };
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
        <button class="pt-item" data-pl="new">➕ ${tr('New playlist…')}</button><button class="pt-item cancel" data-a="x">${tr('Cancel')}</button>`;
      $$('[data-pl]', el).forEach(b => b.onclick = async ev => {
        ev.stopPropagation();
        if (b.dataset.pl === 'new') {
          const plname = (prompt(tr('New playlist…')) || '').trim(); if (!plname) return;
          await call('playlist_new', { id, plname }).then(() => toast(tr('Added to the playlist.'))).catch(err => toast(err.message, true));
        } else await call('playlist_add', { id, pl: +b.dataset.pl }).then(() => toast(tr('Added to the playlist.'))).catch(err => toast(err.message, true));
        close();
      });
    }
  };
}
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
// the queue's order by dragging a song by its handle: it follows the finger, the others make room
function dragRow(e, row, act) {
  e.preventDefault();
  const rows = [...row.parentElement.querySelectorAll('.pt-row')], from = rows.indexOf(row);
  const tops = rows.map(r => r.getBoundingClientRect()), h = tops[from].height, y0 = e.clientY;
  let to = from;
  P.dragging = true; row.classList.add('drag'); row.setPointerCapture(e.pointerId);
  const move = ev => {
    const dy = ev.clientY - y0, mid = tops[from].top + h / 2 + dy;
    row.style.transform = `translateY(${dy}px)`;
    to = rows.filter((r, i) => i !== from && tops[i].top + tops[i].height / 2 < mid).length;
    rows.forEach((r, i) => {
      if (r === row) return;
      const shift = from < to && i > from && i <= to ? -h : from > to && i >= to && i < from ? h : 0;
      r.style.transform = shift ? `translateY(${shift}px)` : '';
    });
  };
  const end = () => {
    row.removeEventListener('pointermove', move); row.removeEventListener('pointerup', end); row.removeEventListener('pointercancel', end);
    P.dragging = false;
    if (to !== from) act('move', { id: row.dataset.id, to });
    else { row.classList.remove('drag'); rows.forEach(r => { r.style.transform = ''; }); }
  };
  row.addEventListener('pointermove', move); row.addEventListener('pointerup', end); row.addEventListener('pointercancel', end);
}
async function loadLib() {
  try { P.lib = await call('library'); } catch (e) { toast(e.message, true); P.lib = []; }
  if (P.tab === 'add') { const pos = $('#p-q')?.selectionStart; draw(); if (pos != null) { $('#p-q').focus(); $('#p-q').setSelectionRange(pos, pos); } }
}

// the queue as it is now, every few seconds (others change it too); not while typing a search
async function refresh() {
  try {
    const s = await call('state');
    look(s); P.state = s; P.fails = 0;
    if (!P.dragging && (P.tab === 'queue' || !document.activeElement || document.activeElement.id !== 'p-q')) draw();
  } catch (e) {
    if (/ended|isn’t in it|isn't in it/.test(e.message)) { clearInterval(P.timer); localStorage.removeItem('km_party'); P.key = ''; drawJoin(tr('The party has ended.')); }
    else if (++P.fails === 3) toast(tr('The computer didn’t answer. Is かしもち still open?'), true);  // (it keeps trying)
  }
}
async function start() {
  try { P.state = await call('state'); look(P.state); } catch (e) { localStorage.removeItem('km_party'); P.key = ''; return drawJoin(); }
  draw();
  clearInterval(P.timer); P.timer = setInterval(refresh, 2000);
}
loadWords().then(() => P.key ? start() : drawJoin());
