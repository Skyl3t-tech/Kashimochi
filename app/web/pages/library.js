// Library: songs, videos, tags, playlists, the processing list. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ LIBRARY
async function loadSongs() {
  const asked = Date.now();
  S.songs = await api('songs');
  S.songs.forEach(x => {
    if (x.live) S.live[x.id] = x.live;
    // a step that came as an event while this list was on its way is newer ("1 song ahead" over "2 songs ahead")
    const e = S.stepAt?.[x.id];
    if (e && e.at > asked && ['queued', 'working'].includes(x.status)) x.step = e.step;
  });
  return S.songs;
}
function songTile(s) {
  const busy = ['working', 'queued'].includes(s.status);
  const known = s.known != null ? Math.round(s.known * 100) : null;
  return `<div class="song-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      ${s.lang && LANG_LABEL[s.lang] && s.lang !== 'auto' ? `<span class="lang-pill" lang="${s.lang}">${LANG_LABEL[s.lang]}</span>` : ''}
      ${s.kind === 'video' ? `<span class="lang-pill" style="left:auto;right:12px">${icon('film', 13).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-2px"')} ${fmtTime(s.duration)}</span>` : ''}</div>
    <div class="meta">
      <div class="row" style="gap:var(--sp-2);align-items:flex-start"><div style="flex:1;min-width:0"><div class="title notr">${nmH(s)}</div>
      <div class="artist notr">${nmH(s, 'artist')}</div></div><button class="icon-btn tile-more" data-more title="More">${icon('more', 20)}</button></div>
      ${busy ? `<div class="foot" style="flex-direction:column;align-items:stretch;gap:var(--sp-2)"><span class="step ellipsis">${esc(s.step || 'Waiting…')}</span>${progressBar(s)}<span class="live-time faint" data-live="${esc(s.id)}"></span></div>` :
      ['failed', 'stopped'].includes(s.status) ? `<div class="foot"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span class="ellipsis">${esc(s.error || '')}</span></div>` :
        `<div class="foot">${s.no_lyrics ? `<span class="tag">${tr('No lyrics yet')}</span>` : known != null ? `<div class="ring-wrap"><div class="ring" style="--p:${known}"></div><b>${known}</b></div><span>% of words known</span>` : ''}
         <span class="spacer"></span>${s.cards ? `<span class="tag accent">${plural(s.cards, 'card')}</span>` : ''}</div>`}
    </div></div>`;
}
// work on a song that is already usable (Re-analyze › Lyric timing, precise timing, the built-in translator): shown
// in Processing too, with its own bar from the runner's "job" events
const BG_STEP = { relisten: 'Timing the lyrics again…', timing: 'Timing the lyrics…', retime: 'Timing the lyrics…', translate: 'Translating…' };
function bgJob(s) {
  if (['working', 'queued'].includes(s.status)) return '';
  if (S.mtLive?.[s.id]) return 'mt';  // a translation (any service): from its "mt" events
  return s.job && BG_STEP[s.job] ? s.job : '';
}
function bgStep(s) {
  if (bgJob(s) === 'mt') return tr(S.mtLive[s.id].step || 'Translating…');
  const j = S.jobLive?.[s.id]; return tr(BG_STEP[s.job]) + (j?.state === 'queued' ? ' · ' + tr('Waiting…') : ''); }
function bgBar(s) {
  const j = bgJob(s) === 'mt' ? { state: 'running', progress: S.mtLive[s.id].progress } : S.jobLive?.[s.id];
  return j && j.state === 'running' && j.progress > 0 ? `<div class="progress"><div style="width:${j.progress * 100}%"></div></div>` : '<div class="progress indet"><div></div></div>';
}
(S.listeners.mt ||= []).push(m => {  // translations in Processing, whichever service makes them
  if (!m.id) return;
  const was = !!S.mtLive?.[m.id];
  if (m.done || m.error) delete (S.mtLive ||= {})[m.id]; else (S.mtLive ||= {})[m.id] = m;
  const row = $(`.proc-row[data-id="${CSS.escape(m.id)}"]`);
  if (was && row && !m.done && !m.error) {
    $('.step', row).textContent = tr(m.step || 'Translating…');
    const bar = $('.progress', row); if (bar && m.progress > 0) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
  } else if (S.songs) drawProcessing();
});
S.listeners.job = [m => {
  (S.jobLive ||= {})[m.song] = m;
  const shown = (S.songs || []).find(x => x.id === m.song);
  if (!shown || ['working', 'queued'].includes(shown.status)) return;  // (its own "song" events draw it)
  const live = ['running', 'queued'].includes(m.state);
  if (live === !!bgJob(shown) && (!live || shown.job === m.step)) {  // the same work: only its bar moves
    const bar = $(`.proc-row[data-id="${CSS.escape(m.song)}"] .progress`);
    if (bar && m.state === 'running' && m.progress > 0) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    return;
  }
  clearTimeout(S.jobRedraw);  // started or ended: the list again (once for several at a time)
  S.jobRedraw = setTimeout(() => loadSongs().then(() => S.page === 'karaoke' ? S.kdraw?.() : S.page === 'library' && drawSongGrid()), 150);
}];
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
function tileMenu(anchor, s) { studySongMenu(anchor, s, 'card'); }  // parts/song-menu.js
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
    <div class="row wrap" style="margin:0 var(--sp-2) var(--sp-4)">
      <div class="seg" id="lib-kind">${[['all', 'Everything'], ['song', 'Songs'], ['video', 'Videos']].map(([k, l]) => `<button data-k="${k}" class="${f.kind === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <div class="chips" id="lib-langs">${[...(learnsSome() ? ['mine'] : []), 'all', ...learnLangs(), ...allLangs().filter(c => !learnLangs().includes(c) && S.songs.some(x => x.lang === c))].map(c => `<button class="chip ${f.lang === c ? 'on' : ''} ${c !== 'mine' && c !== 'all' && !learnLangs().includes(c) ? 'faint' : ''}" data-lang="${c}">${c === 'all' ? tr('All') : c === 'mine' ? tr('My languages') : LANG_LABEL[c]}</button>`).join('')}</div>
      <div class="spacer"></div>
      <button class="btn small notr" id="lib-filt" hidden>${icon('close', 16)} ${tr('Clear filters')}</button>
      <select class="input" id="lib-sort" style="width:auto">${[['recent', 'Recently opened'], ['added', 'Recently added'], ['title', 'Title'], ['artist', 'Artist'], ['known', 'Most words known'], ['unknown', 'Fewest words known']].map(([k, l]) => `<option value="${k}" ${f.sort === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <div style="width:min(280px, 100%);position:relative"><input class="input" id="lib-q" type="search" placeholder="Search titles, artists, tags" value="${esc(f.q)}" style="padding-left:46px;padding-right:44px" aria-label="${tr('Search titles, artists, tags')}">
        <span style="position:absolute;left:16px;top:13px;color:var(--text-3)">${icon('search', 20)}</span>
        <button class="icon-btn" id="lib-qx" title="${tr('Clear search')}" aria-label="${tr('Clear search')}" style="position:absolute;right:8px;top:50%;transform:translateY(-50%)" ${f.q ? '' : 'hidden'}>${icon('close', 16)}</button></div>
    </div>
    ${tags.length || attention ? `<div class="chips" id="lib-tags" style="margin:0 var(--sp-2) var(--sp-5)">
      <button class="chip ${!f.tag && f.status === 'all' ? 'on' : ''}" data-tag="">All</button>
      ${attention ? `<button class="chip ${f.status === 'attention' ? 'on' : ''}" data-status="attention">${icon('ban', 14)} Needs attention (${attention})</button>` : ''}
      ${tags.map(t => `<button class="chip ${f.tag === t.name ? 'on' : ''}" data-tag="${esc(t.name)}" title="${t.playlist ? 'Playlist' : 'Tag'}">${t.playlist ? icon('folder', 14) : '#'} <span class="notr">${esc(t.name)}</span> <span class="faint">${t.count}</span></button>`).join('')}
</div>` : ''}
    <div class="proc-slot"></div><div id="song-grid"></div></div>`;
  bindChips($('#main'), '#lib-langs .chip', b => { f.lang = b.dataset.lang; drawSongGrid(); });
  const setQ = v => { f.q = v; $('#lib-q').value = v; $('#lib-qx').hidden = !v; drawSongGrid(); };
  $('#lib-q').oninput = e => setQ(e.target.value);
  $('#lib-q').onkeydown = e => { if (e.key === 'Escape' && f.q) { e.preventDefault(); e.stopPropagation(); setQ(''); } };
  $('#lib-qx').onclick = () => { setQ(''); $('#lib-q').focus(); };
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
  if (S.libFocus) { S.libFocus = false; $('#lib-q').focus(); }  // Ctrl+F from a page with no search box (parts/shortcuts.js)
}
// songs and clips being made, whatever the filters (in the library and on the Sing page): one compact row each, with
// the step and its progress, in an expandable banner (open until it's closed)
function drawProcessing() {
  const box = $('.proc-slot'); if (!box) return;
  const work = S.songs.filter(s => ['working', 'queued'].includes(s.status) || bgJob(s))
    .map((s, i) => [s, s.queue_at ?? 1e6 + i]).sort((a, b) => a[1] - b[1]).map(x => x[0]);  // in the work's order
  morph(box, work.length ? xbanner('processing', `<span class="row" style="gap:var(--sp-2)">${icon('sync', 18)}${tr('Processing')}<span class="faint" style="font-weight:400">${work.length}</span></span>`,
    `${work.map(s => `<div class="proc-row" data-id="${esc(s.id)}">
      <div class="proc-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon(s.kind === 'video' ? 'film' : 'music', 18)}</div>
      <div style="flex:1;min-width:0"><div class="row" style="gap:var(--sp-2)"><b class="notr ellipsis">${nmH(s)}</b><span class="spacer"></span><span class="live-time faint" data-live="${esc(s.id)}"></span></div>
        <div class="faint step ellipsis">${esc(bgJob(s) ? bgStep(s) : s.step || (s.status === 'queued' ? 'Waiting…' : ''))}</div>${bgJob(s) ? bgBar(s) : progressBar(s)}</div>
      <button class="icon-btn" data-stop title="${tr('Stop')}">${icon('close', 18)}</button></div>`).join('')}`, true) : '');
  $('.xbanner', box)?.classList.add('proc-card');
  $$('.proc-row', box).forEach(r => r.onclick = async e => {
    if (e.target.closest('[data-stop]')) { e.stopPropagation(); await call('cancel', { id: r.dataset.id }); loadSongs().then(() => S.page === 'karaoke' ? S.kdraw?.() : drawSongGrid()); return; }
    go('song', { id: r.dataset.id });
  });
  tickLive();
}
// the filters that are on, in words ("" when none): shown when nothing matches, with a button to clear them all
function libFiltered() {
  const f = S.libFilter || {}, on = [];
  if (f.q) on.push(tr('search “{x}”').replace('{x}', f.q));
  if (f.kind && f.kind !== 'all') on.push(tr(f.kind === 'video' ? 'Videos' : 'Songs'));
  if (f.lang && f.lang !== (learnsSome() ? 'mine' : 'all')) on.push(f.lang === 'mine' ? tr('My languages') : f.lang === 'all' ? tr('All') : LANG_LABEL[f.lang] || f.lang);
  if (f.tag) on.push('#' + f.tag);
  if (f.status === 'attention') on.push(tr('Needs attention'));
  return on.join(', ');
}
function drawSongGrid() {
  drawProcessing();
  const g = $('#song-grid');
  if (!g) return;
  const f = S.libFilter || { lang: 'all', q: '' };
  const q = (f.q || '').toLowerCase();
  const ids = new Set(S.songs.map(s => s.id));  // the same song twice (F06): the newer one is shown as the older
  let list = S.songs.filter(s => !(s.same_as && ids.has(s.same_as)) && (f.lang === 'all' || s.lang === f.lang || (f.lang === 'mine' && learnLangs().includes(s.lang))) && (!f.kind || f.kind === 'all' || (s.kind || 'song') === f.kind)
    && (!f.tag || (s.tags || []).includes(f.tag)) && (f.status !== 'attention' || ['failed', 'stopped'].includes(s.status))
    && (!q || [nmAll(s), s.source_title, ...(s.tags || [])].join(' ').toLowerCase().includes(q)));
  const by = { title: (a, b) => nm(a).localeCompare(nm(b)), artist: (a, b) => nm(a, 'artist').localeCompare(nm(b, 'artist')) || nm(a).localeCompare(nm(b)),
    added: (a, b) => (b.created || 0) - (a.created || 0), known: (a, b) => (b.known ?? -1) - (a.known ?? -1), unknown: (a, b) => (a.known ?? 2) - (b.known ?? 2) }[f.sort];
  if (by) list = [...list].sort(by);
  const filtered = libFiltered();
  const tb = $('#lib-filt');  // filters on: a button in the toolbar says so, and clears them
  if (tb) { tb.hidden = !filtered; tb.title = filtered; tb.onclick = () => { S.libFilter = null; pageLibrary(); }; }
  morph(g, list.length ? `<div class="songs">${list.map(songTile).join('')}</div>` : !S.songs.length
    ? `<div class="card empty"><div class="big">🎵</div>No songs yet. Add one with its link, or paste several with Batch links.</div>`
    : `<div class="card empty"><div class="big">🔍</div><div>No songs match.</div>${filtered ? `<div class="muted notr" style="margin-top:var(--sp-2)">${tr('Filters are on: {x}.').replace('{x}', filtered)}</div>
      <div class="row" style="margin-top:var(--sp-4);justify-content:center"><button class="btn primary" id="lib-clear">${tr('Show everything')}</button></div>` : ''}</div>`);  // (no flicker while songs are made: F30)
  bindTiles(g);
  $('#lib-clear') && ($('#lib-clear').onclick = () => { S.libFilter = null; pageLibrary(); });
}
// the "Add a song or video" form, shared by the Home card and the Library sheet
const ADD_DESC = 'Paste the link (YouTube, YouTube Music, Spotify, SoundCloud, Bilibili, Niconico…). A playlist link opens Batch links.';
function addFormHtml() {
  return `<div class="stack af" style="margin-top:var(--sp-4)"><input class="input af-url" placeholder="https://…" autocomplete="off">
    <div class="field"><label>What is it?</label><div class="seg af-kind">${[['detect', 'Find out'], ['song', 'Song'], ['video', 'Video']].map(([k, l]) => `<button data-k="${k}">${l}</button>`).join('')}</div>
      <div class="faint af-d" style="font-size:var(--fs-s);margin-top:var(--sp-2)"></div></div>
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
  const asSong = async (url, hint) => {  // hint: the song's own names, when it was matched from Spotify
    const r = await call('add_song', { url, lang, ...extra, ...(hint || {}) }); if (!r) return;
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
    const label = goBtn.innerHTML; goBtn.disabled = true; goBtn.innerHTML = busy('Checking…');
    let it;
    try { it = (await api('check_links', { text: url })).items[0]; } catch (e) { it = { kind: 'error', error: e.message }; }
    goBtn.disabled = false; goBtn.innerHTML = label;
    if (it.kind === 'error') { q('.af-ask').innerHTML = `<div class="ask-box bad">${esc(it.error)}</div>`; return; }
    if (it.kind === 'playlist') { leave(); return batchSheet(url, lang); }
    if (it.in_library || it.music !== false) return asSong(it.url || url, it.hint);
    q('.af-ask').innerHTML = `<div class="ask-box"><b>This looks like a regular video, not a song</b>${it.category ? ` <span class="faint">(${esc(it.category)})</span>` : ''}
      <div class="muted" style="margin:var(--sp-2) 0 var(--sp-3)">Videos become study clips: you mark the parts you want to keep.</div>
      <div class="row" style="gap:var(--sp-2);justify-content:flex-end"><button class="btn af-song">It's a song</button><button class="btn primary af-video">${icon('film', 16)} Make clips</button></div></div>`;
    q('.af-song').onclick = () => asSong(url);
    q('.af-video').onclick = () => { leave(); openAsVideo(url); };
  };
  goBtn.onclick = run;
  url_.onkeydown = e => { if (e.key === 'Enter') run(); };
  return { url: url_, lang: () => lang };
}
function addSongSheet() {
  const s = sheet(`<h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or video</div><p class="muted" style="margin-top:var(--sp-2)">${ADD_DESC}</p>
    ${addFormHtml()}${ownFilesRow()}
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="go">Add</button></div>`);
  bindAddForm(s.el, $('#go', s.el), { leave: () => s.close(), added: () => { s.close(); loadSongs().then(drawSongGrid); } });
  bindOwnFiles(s.el, () => s.close());
  $('.af-url', s.el).focus();
}
async function openAsVideo(url) {
  const r = await call('source_open', { kind: 'link', ref: url });
  if (r?.id) go('clipper', { source: r.id });
}
function notSongSheet(s) {
  const sh = sheet(`<h2>It's a video, not a song</h2><p class="muted">Opens it in Make video clips, where you mark the parts you want and each becomes a clip to study.</p>
    <label class="row" style="gap:var(--sp-2);margin-top:var(--sp-3)"><input type="checkbox" id="ns-del" checked> Remove it from the songs in the library</label>
    <div class="faint" style="font-size:var(--fs-s);margin-top:var(--sp-1)">Cards you made from it stay in your decks.</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ns-go">${icon('film', 16)} Make clips</button></div>`);
  $('#ns-go', sh.el).onclick = async () => {
    const del = $('#ns-del', sh.el).checked; sh.close();
    if (del) { releaseSong(s.id); await call('delete_song', { id: s.id }); }
    openAsVideo(s.url);
  };
}
function batchSheet(text = '', lang = 'auto') {
  const s = sheet(`<h2>Batch links</h2><div class="b-form"><p class="muted">Paste song or playlist links — one per line, or any text that has links in it. They're checked before anything is added.</p>
    <div class="stack" style="margin-top:var(--sp-4)"><textarea class="input" id="bt" style="min-height:180px" placeholder="https://youtu.be/…&#10;https://www.youtube.com/playlist?list=…&#10;https://open.spotify.com/playlist/…">${esc(text)}</textarea>
    <div class="field"><label>Language</label>${langChips(lang, true, 'bl')}</div></div></div>
    <div id="bres"></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn tonal" id="bcheck">${icon('search', 18)} Check links</button><button class="btn primary" id="badd" disabled>Add</button></div>`, { wide: true });
  bindChips(s.el, '.bl .chip', b => lang = b.dataset.lang);
  let res = null, grown = false;
  const picked = () => {
    const out = []; let col = null;
    (res?.items || []).forEach((it, i) => {
      if (it.kind === 'song') { if ($(`#bi-${i}`, s.el)?.classList.contains('on')) out.push({ url: it.url, hint: it.hint }); }
      else if (it.kind === 'playlist') {
        const mode = $(`#bm-${i} .on`, s.el)?.dataset.m || 'all';
        if (mode === 'one' && it.single) out.push({ url: it.single.url });
        else it.entries.forEach((e, k) => { if ($(`#be-${i}-${k}`, s.el)?.classList.contains('on')) out.push({ url: e.url, col: i, hint: e.hint }); else if (e.in_library && !e.unavailable) out.push({ url: e.url, col: i, have: true }); });
      }
    });
    return out;
  };
  const count = () => { const n = picked().filter(o => !o.have).length; const b = $('#badd', s.el); b.disabled = !n; b.textContent = n ? `Add ${plural(n, 'song')}` : 'Add'; };
  const row = (id, e, extra = '') => {
    const bad = e.unavailable || e.repeat, vid = e.music === false && !e.in_library;
    const state = e.not_found ? `<span class="tag bad" title="${esc(tr('No YouTube video looked like this song'))}">${tr('Not found')}</span>` : e.unavailable ? '<span class="tag bad">Unavailable</span>' : e.in_library ? '<span class="tag good">In your library</span>' : e.repeat ? '<span class="tag">Listed twice</span>' : vid ? `<span class="tag" title="Looks like a regular video, not a song. Tick it to add it as a song anyway, or open it with Make video clips">${icon('film', 12)} Video</span>` : '';
    return `<div class="list-row ${bad ? '' : 'click'}" data-row="${id}"><span class="check ${!bad && !e.in_library && !vid ? 'on' : ''}" id="${id}" ${bad ? 'style="opacity:.3"' : ''}>${icon('check', 14)}</span>
      <div style="flex:1;min-width:0"><div class="ellipsis"><b>${esc(e.title || e.url)}</b></div><div class="faint ellipsis">${[esc(e.artist || ''), e.duration ? fmtTime(e.duration) : ''].filter(Boolean).join(' · ')}${extra}</div>${e.match ? `<div class="faint ellipsis" style="font-size:var(--fs-s)">${tr('YouTube:')} ${esc(e.match)}</div>` : ''}</div>${state}</div>`;
  };
  const draw = () => {
    const items = res.items;
    const songs = items.filter(x => x.kind === 'song').length, lists = items.filter(x => x.kind === 'playlist'), bad = items.filter(x => x.kind === 'error');
    $('#bres', s.el).innerHTML = `<div class="muted" style="margin:var(--sp-4) var(--sp-1) var(--sp-2)">${[songs && plural(songs, 'song'), lists.length && plural(lists.length, 'playlist'), bad.length && `${bad.length} not working`].filter(Boolean).join(' · ')}</div>
      ${items.some(x => x.kind === 'song' && x.music === false && !x.in_library) ? `<div class="faint" style="font-size:var(--fs-s);margin:0 var(--sp-1) var(--sp-2)">Links that look like regular videos are left unticked. Add those with Make video clips, or tick them to add them as songs.</div>` : ''}
      <div class="b-list-wrap"><button class="icon-btn b-grow" title="${tr(grown ? 'Show less' : 'Show more')}">${icon(grown ? 'minus' : 'plus', 18)}</button>
      <div class="card b-list">${items.map((it, i) => it.kind === 'error' ?
        `<div class="list-row"><span class="tag bad">Won't work</span><div style="flex:1;min-width:0"><div class="ellipsis">${esc(it.url)}</div><div class="faint">${esc(it.error)}</div></div></div>` :
        it.kind === 'song' ? row(`bi-${i}`, it) :
        `<div style="padding:var(--sp-3) var(--sp-2) var(--sp-1)"><div class="row">${icon('folder', 18)}<b class="ellipsis" style="flex:1">${esc(it.title)}</b><span class="faint">${plural(it.entries.length, 'song')}</span></div>
          ${it.source === 'spotify' ? `<div class="faint" style="font-size:13px;margin-top:var(--sp-2)">${tr('From Spotify: each song is matched to a YouTube video, shown under it. Untick any that look wrong.')}${it.capped ? ' ' + tr('Spotify shares the first 100 songs of a playlist.') : ''}</div>` : ''}
          ${it.single ? `<div class="seg" id="bm-${i}" style="margin:var(--sp-3) 0"><button data-m="one">Just this video</button><button data-m="all" class="on">Whole playlist</button></div>` : ''}
          <div class="row" style="margin:var(--sp-2) 0"><label class="row faint" style="gap:var(--sp-2)"><input type="checkbox" id="bc-${i}" checked> Keep together as a collection named</label>
            <input class="input" id="bn-${i}" value="${esc(it.title)}" style="flex:1;padding:var(--sp-2) var(--sp-4)"></div>
          <div id="bl-${i}">${it.entries.map((e, k) => row(`be-${i}-${k}`, e)).join('')}</div></div>`).join('')}</div></div>`;
    // the + in the list's corner makes it fill the window (the links and language are put away); − brings them back
    $('.b-grow', s.el).onclick = () => {
      grown = !grown; s.el.classList.toggle('b-grown', grown);
      const b = $('.b-grow', s.el); b.innerHTML = icon(grown ? 'minus' : 'plus', 18); b.title = tr(grown ? 'Show less' : 'Show more');
    };
    $$('[data-row]', s.el).forEach(r => { if (r.classList.contains('click')) r.onclick = () => { $('#' + r.dataset.row, s.el).classList.toggle('on'); count(); }; });
    $$('[id^="bm-"] button', s.el).forEach(b => b.onclick = () => {
      $$('button', b.parentNode).forEach(x => x.classList.toggle('on', x === b));
      $('#bl-' + b.parentNode.id.slice(3), s.el).style.display = b.dataset.m === 'one' ? 'none' : ''; count();
    });
    count();
  };
  $('#bcheck', s.el).onclick = async () => {
    const t = $('#bt', s.el).value; if (!t.trim()) return;
    const b = $('#bcheck', s.el); b.disabled = true; b.innerHTML = `${icon('search', 18)} ${busy('Checking…')}`;
    $('#bres', s.el).innerHTML = `<div class="muted" style="margin:var(--sp-4) var(--sp-1)">${/spotify\.com/.test(t) ? tr('Looking up the links. Spotify playlists take a minute or two: each song is found on YouTube.') : 'Looking up the links — playlists can take a little while.'}</div>`;
    try { res = await api('check_links', { text: t }); draw(); } catch (e) { $('#bres', s.el).innerHTML = `<div class="muted" style="margin:var(--sp-4) var(--sp-1);color:var(--bad)">${esc(e.message)}</div>`; }
    b.disabled = false; b.innerHTML = `${icon('search', 18)} Check again`;
  };
  $('#badd', s.el).onclick = async () => {
    const out = picked(); if (!out.some(o => !o.have)) return;
    let added = 0, existing = 0;
    const groups = {};
    out.forEach(o => (groups[o.col ?? ''] = groups[o.col ?? ''] || []).push(o.hint ? { url: o.url, ...o.hint } : o.url));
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
    <div class="chips" id="tg" style="margin:var(--sp-4) 0"></div>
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
    <input class="input" id="rn" value="${esc(name)}" style="margin-top:var(--sp-4)">
    <div class="actions"><button class="btn danger" id="rd">Remove tag</button><span class="spacer"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="rs">Rename</button></div>`);
  $('#rs', s.el).onclick = async () => { const v = $('#rn', s.el).value.trim(); if (!v) return; await call('rename_tag', { old: name, new: v }); S.libFilter.tag = v; s.close(); pageLibrary(); };
  $('#rd', s.el).onclick = async () => { await call('rename_tag', { old: name, new: '' }); S.libFilter.tag = ''; s.close(); pageLibrary(); };
}
