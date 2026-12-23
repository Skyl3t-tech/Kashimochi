// Karaoke: the queue, my takes, the Studio and Practice tabs, playlists, the queue panel. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- the queue
// The songs to sing next, in order (kept between sessions). When a song ends, the next one starts after a few
// seconds; a song leaves the queue when it starts.
const queue = () => S.boot.settings.kara_queue || [];
function saveQueue(q) {
  S.boot.settings.kara_queue = q;
  api('settings_update', { values: { kara_queue: q } }).catch(() => { });
  const b = $('#badge-queue'); if (b) { b.textContent = q.length; b.classList.toggle('show', q.length > 0); }
  sqBadge(); if ($('#sq')) sqDraw();
}
function queueAdd(id, next) {
  const q = queue().filter(x => x !== id);
  next ? q.unshift(id) : q.push(id);
  saveQueue(q);
  toast(next ? 'It plays next.' : 'Added to the queue.', '', { label: 'See the queue', run: () => go('kqueue') });
  if (S.page === 'kqueue') pageQueue();
}
function queueNext() {
  const q = queue(); if (!q.length) return;
  // the first song that's ready to sing (a party guest's song may still be downloading or getting its karaoke version)
  const id = q.find(x => (S.songs || []).find(s => s.id === x)?.kara) || q[0], rest = q.filter(x => x !== id);
  saveQueue(rest);
  S.autoplay = id; go('sing', { id });
}
// the end of a song: the next one in the queue after a few seconds (unless you cancel), or sing it again;
// and a way to learn the words you just sang
function afterSong() {
  if (S.page !== 'sing') return;
  $('.up-next')?.remove(); $('#vbox .nx-card')?.remove();
  const id = queue()[0], cur = S.song.song.id, s = id && S.songs.find(x => x.id === id);
  const el = document.createElement('div'); el.className = 'up-next';
  el.innerHTML = (id ? `<div><div class="faint">${tr('Up next')}</div><b class="notr">${s ? nmH(s) : esc(id)}</b> <span class="faint notr">${s ? nmH(s, 'artist') : ''}</span></div>
      <button class="btn small primary" data-go>Sing now</button>` : '')
    + `<button class="btn small" data-again>${icon('replay', 15)} Sing again</button><button class="btn small tonal" data-review>${icon('eye', 15)} Review the song</button><button class="btn small" data-learn>${icon('cards', 15)} Learn the words</button>`;
  $('#vbox')?.appendChild(el);
  el.onclick = e => {
    if (e.target.closest('[data-go]')) { el.remove(); queueNext(); }
    if (e.target.closest('[data-again]')) { el.remove(); if (S.sing) S.sing.endedAt = 0; player().currentTime = 0; player().play(); }
    if (e.target.closest('[data-learn]')) learnWords(cur);
    if (e.target.closest('[data-review]')) go('sreview', { id: cur });
  };
}
// Karaoke → Study: the song's page, on its stand-out words
function learnWords(id) { S.vid = { ...(S.vid || {}), tab: 'words' }; go('song', { id }); }
function titleNext() {
  const id = queue()[0]; if (!id) return '';
  const s = S.songs.find(x => x.id === id);
  return `<div class="nx">${tr('Up next')}: <b class="notr">${s ? nmH(s) : ''}</b></div>`;
}
function mixPop(refresh) {
  const old = $('.mix-pop'); if (old && !refresh) { old.remove(); return; } old?.remove();
  const st = S.boot.settings, mv = Math.round((st.music_vol ?? 1) * 100), gv = Math.round((st.guide_vocal ?? 0) * 100);
  const pop = document.createElement('div'); pop.className = 'vlook-pop mix-pop';
  pop.innerHTML = `<div ${IOS ? 'hidden' : ''}><div class="t">Music <span class="mono faint" id="mx-mv">${mv}%</span></div><input type="range" id="mx-m" min="0" max="100" step="5" value="${mv}"></div>
    ${IOS ? `<div class="t row" style="margin-top:14px;justify-content:space-between;align-items:center">Guide vocal ${guideSwitch(gv > 0, 'mx-g')}</div>` : `<div class="t" style="margin-top:14px">Guide vocal <span class="mono faint" id="mx-gv">${gv}%</span></div><input type="range" id="mx-g" min="0" max="100" step="5" value="${gv}">`}
    <div class="faint" style="margin-top:4px" ${IOS ? 'hidden' : ''}>How much of the singer's voice to keep</div>
    <div class="t" style="margin-top:14px">${tr('Speed')} <span class="mono faint" id="mx-sv">${Math.round(player().playbackRate * 100)}%</span></div><input type="range" id="mx-s" min="50" max="125" step="5" value="${Math.round(player().playbackRate * 100)}">
    <div class="faint" style="margin-top:4px">${tr('Slower to practise; the key stays the same')}</div>`;
  $('.mix-wrap').appendChild(pop); hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  const save = v => { Object.assign(S.boot.settings, v); applyMix(); clearTimeout(S.mixT); S.mixT = setTimeout(() => api('settings_update', { values: v }).catch(() => { }), 400); };
  $('#mx-m', pop).oninput = e => { fillRange(e.target); $('#mx-mv').textContent = e.target.value + '%'; save({ music_vol: +e.target.value / 100 }); };
  if (IOS) $('#mx-g', pop).onchange = e => save({ guide_vocal: e.target.checked ? 1 : 0 });  // an iPhone: on or off
  else $('#mx-g', pop).oninput = e => { fillRange(e.target); $('#mx-gv').textContent = e.target.value + '%'; save({ guide_vocal: +e.target.value / 100 }); };
  $('#mx-s', pop).oninput = e => { fillRange(e.target); $('#mx-sv').textContent = e.target.value + '%'; const p = player(); p.preservesPitch = true; p.playbackRate = +e.target.value / 100; S.player_speed = p.playbackRate; };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
async function pageQueue() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  const q = queue().filter(id => S.songs.some(s => s.id === id));
  if (q.length !== queue().length) saveQueue(q);
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Queue</h1><div class="sub">The songs to sing next, in order. When a song ends, the next one starts.</div></div>
      <div class="row" style="gap:8px;margin-left:auto;align-self:center"><button class="btn tonal" id="q-party">🎉 ${tr('Party')}</button>${q.length ? `<button class="btn" id="q-clear">Clear</button><button class="btn primary" id="q-go">${icon('play', 18)} Start</button>` : ''}</div></div>
    ${q.length ? `<div class="card q-list">${q.map((id, i) => { const s = S.songs.find(x => x.id === id);
      return `<div class="q-row" data-id="${esc(id)}"><span class="mono faint" style="width:24px">${i + 1}</span>
        <div class="q-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
        <div style="flex:1;min-width:0"><b class="notr">${nmH(s)}</b><div class="faint notr">${nmH(s, 'artist')}</div>${qBar(s)}</div>
        ${byTag(id)}
        <button class="icon-btn" data-up title="Move up" ${i ? '' : 'disabled'}>↑</button><button class="icon-btn" data-down title="Move down" ${i < q.length - 1 ? '' : 'disabled'}>↓</button>
        <button class="icon-btn" data-rm title="Remove">${icon('close', 16)}</button></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎤</div>The queue is empty. In Sing, open a song's menu (⋯ or right-click) and choose Add to the queue.</div>`}
  </div>`;
  $('#q-party').onclick = () => partySheet();
  if (!q.length) return;
  $('#q-go').onclick = () => queueNext();
  $('#q-clear').onclick = () => { saveQueue([]); pageQueue(); };
  $$('.q-row').forEach(r => {
    const id = r.dataset.id, i = q.indexOf(id);
    const move = d => { const x = [...q]; x.splice(i, 1); x.splice(i + d, 0, id); saveQueue(x); pageQueue(); };
    $('[data-up]', r).onclick = () => move(-1);
    $('[data-down]', r).onclick = () => move(1);
    $('[data-rm]', r).onclick = () => { saveQueue(q.filter(x => x !== id)); pageQueue(); };
  });
}

// ---------------------------------------------------------------- my takes
// My takes: now inside the Studio tab
const pageTakes = (p = {}) => pageStudioHome({ ...p, tab: 'takes' });
function renderTakes(box, list, id) {
  const groups = {};
  list.forEach(t => (groups[t.song] ||= []).push(t));
  const order = Object.keys(groups).sort((a, b) => (a === id ? -1 : b === id ? 1 : groups[b][0].created - groups[a][0].created));
  box.innerHTML = `<div>
    ${order.length ? order.map(sid => { const s = S.songs.find(x => x.id === sid) || { title: groups[sid][0].title, artist: groups[sid][0].artist };
      return `<div class="section-title notr">${nmH(s)} <span class="faint">${nmH(s, 'artist')}</span></div>
      <div class="takes">${groups[sid].map(t => `<div class="take" data-n="${esc(t.name)}">
        <div class="row" style="gap:10px">${t.kind === 'mix' ? `<span class="tag accent">${tr('Studio mix')}</span>` : ''}<b>${esc(new Date(t.created * 1000).toLocaleString(uiLocale()))}</b><span class="faint mono">${fmtTime(t.duration)}</span>
          ${t.key ? `<span class="tag">${tr('Key')} ${keyText(t.key)}</span>` : ''}
          <span class="spacer"></span><button class="btn small tonal" data-save>${icon('download', 15)} ${tr('Save a copy')}</button><button class="icon-btn" data-show title="Show in folder">${icon('folder', 18)}</button><button class="icon-btn" data-del title="Delete">${icon('trash', 18)}</button></div>
        <audio controls preload="none" src="${media(t.url)}"></audio></div>`).join('')}</div>`; }).join('')
      : `<div class="card empty"><div class="big">🎙️</div>No takes yet. While singing, turn the microphone on and press the record button (or R).</div>`}
  </div>`;
  hydrate(box);
  $$('.take', box).forEach(el => {
    const t = list.find(x => x.name === el.dataset.n), a = $('audio', el);
    a.onplay = () => { player().pause(); $$('.take audio').forEach(x => x !== a && x.pause()); };
    $('[data-save]', el).onclick = async () => { try { const r = await api('export_take', { name: t.name }); toast('Saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); } catch (e) { toast(e.message, 'bad'); } };
    $('[data-show]', el).onclick = () => api('show_in_folder', { path: t.path });
    $('[data-del]', el).onclick = async () => { if (await confirmSheet('Delete this take?', 'The recording is removed from your computer.', 'Delete', true)) { await call('delete_take', { name: t.name }); el.remove(); } };
  });
}
// ---------------------------------------------------------------- the Studio tab: projects and takes
async function pageStudioHome({ tab = 'projects', id } = {}) {
  const navAt = S.nav;
  const [projects, takes] = await Promise.all([api('studio_projects').catch(() => []), api('takes', {}).catch(() => []), loadSongs()]);
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Studio</h1><div class="sub">${tr('Layer your takes over the music: harmonies, ad-libs; fix the timing of the lyrics and the melody; make a mix.')}</div></div></div>
    <div class="row" style="margin-bottom:18px;gap:10px;flex-wrap:wrap"><div class="seg" id="sh-tab"><button data-t="projects" class="${tab === 'projects' ? 'on' : ''}">${tr('Projects')}</button><button data-t="takes" class="${tab === 'takes' ? 'on' : ''}">${tr('My takes')} <span class="faint">${takes.length || ''}</span></button></div>
      <input class="input" id="sh-q" placeholder="${tr('Search your songs')}" style="max-width:280px" ${tab === 'takes' ? 'hidden' : ''}></div>
    <div id="sh-body"></div></div>`;
  $$('#sh-tab button').forEach(b => b.onclick = () => pageStudioHome({ tab: b.dataset.t }));
  const body = $('#sh-body');
  if (tab === 'takes') return renderTakes(body, takes, id);
  const has = new Map(projects.map(p => [p.id, p]));
  const draw = () => {
    const q = $('#sh-q').value.trim().toLowerCase(), m = s => !q || nmAll(s).toLowerCase().includes(q);
    const mine = projects.map(p => S.songs.find(s => s.id === p.id)).filter(s => s && m(s));
    const ready = S.songs.filter(s => s.kara && !has.has(s.id) && m(s));
    body.innerHTML = `${mine.length ? `<div class="section-title">${tr('Your projects')}</div><div class="songs">${mine.map(s => studioTile(s, has.get(s.id))).join('')}</div>` : ''}
      <div class="section-title" style="margin-top:${mine.length ? 26 : 0}px">${tr('Start a project')}</div>
      ${ready.length ? `<div class="songs">${ready.map(s => studioTile(s)).join('')}</div>` : `<div class="card empty"><div class="big">🎚️</div>${tr('Songs with a karaoke version show up here. Make one from Sing.')}</div>`}`;
    hydrate(body);
    $$('.k-tile', body).forEach(t => {
      const s = S.songs.find(x => x.id === t.dataset.id), p = has.get(t.dataset.id);
      t.onclick = e => { if (e.target.closest('[data-more]')) { e.stopPropagation(); return studioTileMenu(e.target.closest('[data-more]'), s, p); } go('studio', { id: s.id }); };
      t.oncontextmenu = e => { e.preventDefault(); studioTileMenu({ x: e.clientX, y: e.clientY }, s, p); };
    });
  };
  $('#sh-q').oninput = draw;
  draw();
}
function studioTile(s, p) {
  return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      <span class="k-play">${icon('sliders', 34)}</span></div>
    <div class="meta"><div class="row" style="gap:6px;align-items:flex-start"><div style="flex:1;min-width:0"><div class="title notr">${nmH(s)}</div>
      <div class="artist notr">${nmH(s, 'artist')}</div></div><button class="icon-btn tile-more" data-more title="More">${icon('more', 20)}</button></div>
      <div class="foot">${p ? `<span class="tag accent">${plural(p.layers, 'layer')}</span><span class="spacer"></span><span class="faint">${new Date(p.updated * 1000).toLocaleDateString(uiLocale())}</span>` : `<span class="faint">${tr('Open in the Studio')}</span>`}</div></div></div>`;
}

// a project's (or a song's) menu: the ⋯ button and a right click
function studioTileMenu(anchor, s, p) {
  menu(anchor, [
    { icon: 'sliders', label: p ? 'Open the project' : 'Start a project', run: () => go('studio', { id: s.id }) },
    { icon: 'mic', label: 'Sing', run: () => go('sing', { id: s.id }) },
    { icon: 'cards', label: 'Study this song', run: () => go('song', { id: s.id }) },
    ...(p ? ['-', { icon: 'trash', label: 'Delete the project', danger: true, run: async () => {
      if (!(await confirmSheet('Delete this project?', 'Its layers, sections and mix settings are removed. Your takes and saved mixes stay in My takes.', 'Delete', true))) return;
      try { await api('studio_delete', { id: s.id }); toast(tr('Project deleted.')); pageStudioHome(); } catch (e) { toast(e.message, 'bad'); }
    } }] : []),
  ]);
}

// ---------------------------------------------------------------- the Practice tab
// What was practised lately (this computer only): song → {at, part, mode, best, passes}
const pracHist = (v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('lyricards.prac') || '{}'); localStorage.setItem('lyricards.prac', JSON.stringify(v)); } catch (e) { return {}; } };
async function pagePractice() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  const hist = pracHist();
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>${tr('Practice')}</h1><div class="sub">${tr('Learn a song part by part: loop a verse or the chorus, hear a line then sing it back, hide the words bit by bit, slow it down.')}</div></div></div>
    ${xbanner('practice-how', tr('What can you do here?'), `<div class="xb-list">${[
      ['loop', 'Loop a part', 'A section, a few lines or the line you are on, again and again.'],
      ['headphones', 'Listen, then sing', 'Each line plays with the singer, then again for you to sing.'],
      ['next', 'Line drill', 'Each line plays a few times, then the next one.'],
      ['eye', 'Learn the words', 'Hints, gaps, then from memory: each word shows as it is sung.'],
      ['speaker', 'Fade the singer out', 'Quieter each time round, until you sing alone.'],
      ['replay', 'Start slow, speed up', 'From 70% speed, 10% faster each time round, up to normal speed.'],
      ['', 'A–B loop', 'Any part you choose, again and again: press for A, again for B.'],
    ].map(([ic, t, d]) => `<div class="xb-item">${ic ? icon(ic, 18) : '<span class="xb-ab">A–B</span>'}<b>${tr(t)}</b><span class="faint">${tr(d)}</span></div>`).join('')}</div>`)}
    <div class="row" style="margin:22px 0 14px;gap:10px"><input class="input" id="pr-q" placeholder="${tr('Search your songs')}" style="max-width:280px"></div>
    <div id="pr-body"></div></div>`;
  const draw = () => {
    const q = $('#pr-q').value.trim().toLowerCase(), m = s => !q || nmAll(s).toLowerCase().includes(q);
    const ready = S.songs.filter(s => s.kara && m(s));
    const recent = ready.filter(s => hist[s.id]).sort((a, b) => hist[b.id].at - hist[a.id].at);
    const rest = ready.filter(s => !hist[s.id]);
    const tile = s => { const h = hist[s.id]; return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
      <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}<span class="k-play">${icon('practice', 34)}</span></div>
      <div class="meta"><div class="title notr">${nmH(s)}</div><div class="artist notr">${nmH(s, 'artist')}</div>
        <div class="foot">${h ? `<span class="tag accent">${esc(h.part || '')}</span>${h.best != null ? `<span class="faint">${tr('best')} ${h.best}%</span>` : ''}<span class="spacer"></span><span class="faint">${new Date(h.at).toLocaleDateString(uiLocale())}</span>` : `<span class="faint">${tr('Not practised yet')}</span>`}</div></div></div>`; };
    $('#pr-body').innerHTML = (recent.length ? `<div class="section-title">${tr('Keep practising')}</div><div class="songs">${recent.map(tile).join('')}</div>` : '')
      + `<div class="section-title" style="margin-top:${recent.length ? 26 : 0}px">${recent.length ? tr('Other songs') : tr('Pick a song')}</div>`
      + (rest.length ? `<div class="songs">${rest.map(tile).join('')}</div>` : recent.length ? '' : `<div class="card empty"><div class="big">🎤</div>${tr('Songs with a karaoke version show up here. Make one from Sing.')}</div>`);
    hydrate($('#pr-body'));
    $$('#pr-body .k-tile').forEach(t => t.onclick = () => go('sing', { id: t.dataset.id, practice: true }));
  };
  $('#pr-q').oninput = draw;
  draw();
}

// the queue's count on the side bar, from the start
setTimeout(() => { try { const q = queue(); const b = $('#badge-queue'); if (b) { b.textContent = q.length; b.classList.toggle('show', q.length > 0); } } catch (e) { } }, 1500);

S.listeners.lighter_model = [() => toast(tr('This phone was short of memory, so a smaller speech model wrote the lyrics down. They may have more mistakes.'))];
S.listeners.genres = [m => { if (m.done) toast(tr('Found the genre of {n} of {m} songs.').replace('{n}', m.found).replace('{m}', m.total)); }];

// ---------------------------------------------------------------- playlists
async function playlistPick(anchor, songId) {
  const pls = await api('playlists');
  const add = async id => { await call('playlist_add', { id, song: songId }); toast('Added to the playlist.'); };
  menu(anchor, [
    ...pls.map(p => ({ icon: p.songs.includes(songId) ? 'check' : 'decks', label: `${p.name} (${p.songs.length})`, run: () => add(p.id) })),
    ...(pls.length ? ['-'] : []),
    { icon: 'plus', label: 'New playlist…', run: () => playlistNew([songId]) },
  ]);
}
function playlistNew(songs = [], after) {
  const sh = sheet(`<h2>New playlist</h2><div class="field" style="margin-top:14px"><label>Name</label><input class="input" id="pl-n" placeholder="${tr('e.g. Friday night')}"></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Create</button></div>`);
  const ok = async () => { const id = await call('playlist_save', { name: $('#pl-n', sh.el).value, songs }); sh.close(); toast(songs.length ? 'Added to the playlist.' : 'Playlist created.'); after ? after(id) : (S.page === 'kplaylists' && pagePlaylists()); };
  $('#ok', sh.el).onclick = ok; $('#pl-n', sh.el).onkeydown = e => { if (e.key === 'Enter') ok(); }; $('#pl-n', sh.el).focus();
}
const singAll = (ids, shuffle) => {
  const list = ids.filter(id => S.songs.some(s => s.id === id && s.status === 'ready'));
  if (!list.length) return toast('No song in this playlist is ready yet.');
  if (shuffle) for (let i = list.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [list[i], list[j]] = [list[j], list[i]]; }
  saveQueue(list); queueNext();
};
async function pagePlaylists() {
  const navAt = S.nav;
  const [pls] = await Promise.all([api('playlists'), loadSongs()]);
  if (navAt !== S.nav) return;
  const cover = id => S.songs.find(s => s.id === id)?.cover;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Playlists</h1><div class="sub">Your songs grouped for a night of singing. Sing a whole playlist in order, or shuffled.</div></div>
      <button class="btn tonal" id="pl-new" style="margin-left:auto;align-self:center">${icon('plus', 18)} New playlist</button></div>
    ${pls.length ? `<div class="songs">${pls.map(p => { const ids = p.songs.filter(id => S.songs.some(s => s.id === id)); const cv = ids.map(cover).filter(Boolean).slice(0, 4);
      return `<div class="song-tile pl-tile" data-id="${p.id}"><div class="cover pl-cover ${cv.length >= 4 ? 'grid4' : ''}">${cv.length >= 4 ? cv.map(c => `<i style="background-image:url('${media(c)}')"></i>`).join('') : cv.length ? `<i style="background-image:url('${media(cv[0])}')"></i>` : icon('music', 34)}</div>
        <div class="meta"><div class="title notr">${esc(p.name)}</div><div class="artist">${tr('{n} songs').replace('{n}', ids.length)}</div></div></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎶</div>No playlists yet. Make one here, or from a song's menu in Sing (⋯ or right-click) › Add to a playlist.</div>`}
  </div>`;
  $('#pl-new').onclick = () => playlistNew([], id => go('kplaylist', { id }));
  $$('.pl-tile').forEach(t => t.onclick = () => go('kplaylist', { id: +t.dataset.id }));
}
async function pagePlaylist({ id }) {
  const navAt = S.nav;
  const [pls] = await Promise.all([api('playlists'), loadSongs()]);
  if (navAt !== S.nav) return;
  const p = pls.find(x => x.id === id); if (!p) return go('kplaylists');
  const ids = p.songs.filter(x => S.songs.some(s => s.id === x));
  const save = songs => api('playlist_save', { id, name: p.name, songs }).then(() => pagePlaylist({ id }));
  $('#main').innerHTML = `<div class="page">
    <div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div><h1 class="notr">${esc(p.name)}</h1><div class="sub">${tr('{n} songs').replace('{n}', ids.length)}</div></div>
      <div class="row" style="gap:8px;margin-left:auto;align-self:center"><button class="icon-btn" id="pl-more">${icon('more')}</button><button class="btn tonal" id="pl-add">${icon('plus', 18)} Add songs</button>
        ${ids.length ? `<button class="btn tonal" id="pl-shuf">Shuffle</button><button class="btn primary" id="pl-go">${icon('play', 18)} Sing all</button>` : ''}</div></div>
    ${ids.length ? `<div class="card q-list">${ids.map((sid, i) => { const s = S.songs.find(x => x.id === sid);
      return `<div class="q-row" data-id="${esc(sid)}"><span class="mono faint" style="width:24px">${i + 1}</span>
        <div class="q-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
        <div style="flex:1;min-width:0;cursor:pointer" data-sing><b class="notr">${nmH(s)}</b><div class="faint notr">${[nmH(s, 'artist'), esc((s.tags || []).join(', '))].filter(Boolean).join(' · ')}</div></div>
        ${s.kara ? '' : `<span class="tag">${tr('Needs a karaoke version')}</span>`}
        <button class="icon-btn" data-up title="Move up" ${i ? '' : 'disabled'}>↑</button><button class="icon-btn" data-down title="Move down" ${i < ids.length - 1 ? '' : 'disabled'}>↓</button>
        <button class="icon-btn" data-rm title="Remove from the playlist">${icon('close', 16)}</button></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎶</div>This playlist is empty. Add songs with the button above.</div>`}
  </div>`;
  $('#back').onclick = () => go('kplaylists');
  if ($('#pl-go')) { $('#pl-go').onclick = () => singAll(ids); $('#pl-shuf').onclick = () => singAll(ids, true); }
  $('#pl-more').onclick = e => menu(e.currentTarget, [
    { icon: 'edit', label: 'Rename', run: () => { const sh = sheet(`<h2>Rename</h2><input class="input" id="pl-n" value="${esc(p.name)}" style="margin-top:14px"><div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
      $('#ok', sh.el).onclick = async () => { p.name = $('#pl-n', sh.el).value.trim() || p.name; sh.close(); await save(ids); }; } },
    { icon: 'next', label: 'Add all to the queue', run: () => { saveQueue([...queue(), ...ids.filter(x => !queue().includes(x))]); toast('Added to the queue.'); } },
    '-',
    { icon: 'trash', label: 'Delete the playlist', danger: true, run: async () => { if (await confirmSheet('Delete this playlist?', 'Its songs stay in your library.', 'Delete', true)) { await call('playlist_delete', { id }); go('kplaylists'); } } },
  ]);
  $('#pl-add').onclick = () => {
    const cand = S.songs.filter(s => singable(s) && !songFailed(s));
    const sh = sheet(`<h2>Add songs</h2><input class="input" id="pa-q" placeholder="${tr('Search your songs')}" style="margin-top:12px">
      <div class="pa-list" id="pa-list"></div><div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Add</button></div>`, { wide: true });
    const picked = new Set();
    const draw = () => {
      const q = $('#pa-q', sh.el).value.trim().toLowerCase();
      $('#pa-list', sh.el).innerHTML = cand.filter(s => !q || `${nmAll(s)} ${(s.tags || []).join(' ')}`.toLowerCase().includes(q)).map(s =>
        `<label class="pa-row notr"><input type="checkbox" value="${esc(s.id)}" ${ids.includes(s.id) ? 'checked disabled' : picked.has(s.id) ? 'checked' : ''}><b>${nmH(s)}</b><span class="faint">${nmH(s, 'artist')}</span></label>`).join('');
      $$('#pa-list input', sh.el).forEach(c => c.onchange = () => c.checked ? picked.add(c.value) : picked.delete(c.value));
    };
    $('#pa-q', sh.el).oninput = draw; draw();
    $('#ok', sh.el).onclick = async () => { sh.close(); await save([...ids, ...picked]); };
  };
  $$('.q-row').forEach(r => {
    const sid = r.dataset.id, i = ids.indexOf(sid);
    const move = d => { const x = [...ids]; x.splice(i, 1); x.splice(i + d, 0, sid); save(x); };
    $('[data-up]', r).onclick = () => move(-1);
    $('[data-down]', r).onclick = () => move(1);
    $('[data-rm]', r).onclick = () => save(ids.filter(x => x !== sid));
    $('[data-sing]', r).onclick = () => go('sing', { id: sid });
  });
}

// ---------------------------------------------------------------- the queue panel (singing screen, Q)
// On the right of the video: search your songs, suggestions, and the queue. A song is added at the end, or to play
// next. The queue shows its next few songs (or all of them), can be reordered by dragging, and each song has a menu
// (right-click): play next, sing now, key, add to a playlist, remove.
const SQ_SHOW = 4;
function sqBadge() { const b = $('#s-qn'); if (b) b.textContent = queue().length || ''; }
function sqToggle(on = !$('#sq')) {
  S.sqOpen = on;
  if (on) sqPanel(); else { $('#sq')?.remove(); $('#vbox')?.classList.remove('sq-open'); }
  $('#s-q')?.classList.toggle('on', on);
}
function sqPanel() {
  if (S.page !== 'sing' || !$('#vbox')) return;
  $('#sq')?.remove();
  const el = document.createElement('div'); el.id = 'sq'; el.className = 'sq';
  el.innerHTML = `<div class="sq-head"><b>${tr('Queue')}</b><span class="spacer"></span>
      <button class="icon-btn" id="sq-skip" title="${tr('Skip to the next song')} (N)">${icon('next', 18)}</button>
      <button class="icon-btn" id="sq-x" title="${tr('Close')} (Q)">${icon('close', 18)}</button></div>
    <div class="sq-search">${icon('search', 16)}<input class="notr" id="sq-q" placeholder="${tr('Search your songs')}" autocomplete="off"></div>
    <div class="sq-body" id="sq-body"></div><div class="sq-party" id="sq-party" hidden></div>`;
  $('#vbox').appendChild(el); $('#vbox').classList.add('sq-open');
  partyQr();  // a karaoke party: its QR code stays here, so others can join while singing (parts/party-host.js)
  $('#s-q')?.classList.add('on');
  ['keydown', 'keyup', 'keypress'].forEach(t => $('#sq-q', el).addEventListener(t, e => e.stopPropagation()));
  $('#sq-q', el).oninput = () => sqDraw();
  $('#sq-q', el).onkeydown = e => { if (e.key === 'Escape') { e.target.value ? (e.target.value = '', sqDraw()) : e.target.blur(); }
    if (e.key === 'Enter' && $('.sq-empty', el)) $('#sq-yt', el)?.click(); };  // not in the library: Enter looks on YouTube
  $('#sq-x', el).onclick = () => sqToggle(false);
  $('#sq-skip', el).onclick = () => queue().length ? queueNext() : toast(tr('The queue is empty.'));
  el.addEventListener('mousedown', e => e.stopPropagation());
  el.addEventListener('click', e => e.stopPropagation());
  sqDraw();
}
// songs to suggest: same artist, then shared tags, then language as the song being sung; ready to sing first
function sqSuggest(n = 6) {
  const cur = S.song?.song || {}, q = new Set(queue()), seen = new Set([cur.id, ...q]);
  const pool = (S.songs || []).filter(x => !seen.has(x.id) && (x.kind || 'song') === 'song' && x.status === 'ready');
  const score = x => (x.artist && x.artist === cur.artist ? 8 : 0) + Math.min(6, (x.tags || []).filter(t => (cur.tags || []).includes(t)).length * 3) + (x.lang === cur.lang ? 2 : 0) + (x.kara ? 1 : 0) + Math.random() * 1.5;
  return pool.map(x => [score(x), x]).sort((a, b) => b[0] - a[0]).slice(0, n).map(a => a[1]);
}
function sqRow(s, kind, i) {
  const cover = s.cover ? `background-image:url('${media(s.cover)}')` : '';
  return `<div class="sq-row ${kind}" data-id="${esc(s.id)}" ${kind === 'q' ? 'draggable="true"' : ''}>
    ${kind === 'q' ? `<span class="sq-n mono faint">${i + 1}</span>` : ''}<div class="q-cover" style="${cover}"></div>
    <div class="sq-t"><b class="notr ellipsis">${nmH(s)}</b><div class="faint notr ellipsis">${nmH(s, 'artist')}${s.kara_key ? ` · ${tr('Key')} ${keyText(s.kara_key)}` : ''}</div>${kind === 'q' ? byTag(s.id) + qBar(s) : ''}</div>
    ${kind === 'q' ? `<button class="icon-btn" data-more title="${tr('More')}">${icon('more', 18)}</button>`
      : `<button class="icon-btn" data-next title="${tr('Play next')}">${icon('next', 17)}</button><button class="icon-btn" data-add title="${tr('Add to the queue')}">${icon('plus', 17)}</button>`}</div>`;
}
function sqDraw() {
  const box = $('#sq-body'); if (!box) return;
  const all = S.songs || [], q = queue().filter(id => all.some(x => x.id === id)), text = ($('#sq-q')?.value || '').trim().toLowerCase();
  const find = id => all.find(x => x.id === id);
  let html = '';
  if (text) {
    const hits = all.filter(x => (x.kind || 'song') === 'song' && x.status === 'ready' && `${nmAll(x)} ${(x.tags || []).join(' ')}`.toLowerCase().includes(text)).slice(0, 30);
    html = (hits.length ? hits.map(x => sqRow(x, 'add')).join('') : `<div class="faint sq-empty">${tr('No song matches.')}</div>`) + sqYtHtml(text);
  } else {
    const open = S.sqAll || q.length <= SQ_SHOW + 1, shown = open ? q : q.slice(0, SQ_SHOW);
    html = `<div class="sq-sec">${tr('Up next')}</div>` + (q.length ? `<div class="sq-list" id="sq-list">${shown.map((id, i) => sqRow(find(id), 'q', i)).join('')}</div>`
      + (q.length > SQ_SHOW + 1 ? `<button class="btn small sq-more" id="sq-all">${S.sqAll ? tr('Show less') : tr('Show all ({n})').replace('{n}', q.length)}</button>` : '')
      : `<div class="faint sq-empty">${tr('Nothing yet: search above, or add a suggestion.')}</div>`);
    const sug = sqSuggest();
    if (sug.length) html += `<div class="sq-sec">${tr('Suggested')}</div>` + sug.map(x => sqRow(x, 'add')).join('');
  }
  box.innerHTML = html;
  sqYtBind(box);
  $('#sq-all', box)?.addEventListener('click', () => { S.sqAll = !S.sqAll; sqDraw(); });
  $$('.sq-row', box).forEach(r => {
    const id = r.dataset.id;
    $('[data-add]', r)?.addEventListener('click', () => sqAdd(id, false));
    $('[data-next]', r)?.addEventListener('click', () => sqAdd(id, true));
    $('[data-more]', r)?.addEventListener('click', e => sqMenu(r, id, e.currentTarget));
    r.addEventListener('contextmenu', e => { e.preventDefault(); sqMenu(r, id, { x: e.clientX, y: e.clientY }); });
    if (r.classList.contains('add')) r.addEventListener('dblclick', () => sqAdd(id, false));
  });
  sqDrag($('#sq-list', box));
}
// a song the library doesn't have, looked up on YouTube without leaving the song being sung (as KM remote does on a
// guest's phone): it's downloaded and made into a karaoke version in the background, in the queue meanwhile
function sqYtHtml(text) {
  if (text.length < 2) return '';
  const y = S.sqYt || {}, mine = y.q === text;
  if (mine && y.rows) return `<div class="sq-sec">YouTube</div>` + (y.rows.map((x, i) => `<div class="sq-row yt"><div class="q-cover" style="background-image:url('${esc(x.thumb)}')"></div>
    <div class="sq-t"><b class="notr ellipsis">${esc(x.title)}</b><div class="faint notr ellipsis">${esc(x.channel)}${x.duration ? ` · ${fmtTime(x.duration)}` : ''}</div></div>
    <button class="icon-btn" data-yt="${i}" ${x.added ? 'disabled' : ''} title="${tr('Add to the queue')}">${icon(x.added ? 'check' : 'plus', 17)}</button></div>`).join('') || `<div class="faint sq-empty">${tr('No results.')}</div>`);
  const busy = mine && y.busy;
  return `<button class="btn small tonal sq-more" id="sq-yt" ${busy ? 'disabled' : ''}>${busy ? tr('Searching YouTube…') : tr('Search YouTube')}</button>`;
}
function sqYtBind(box) {
  const b = $('#sq-yt', box);
  if (b) b.onclick = async () => {
    const q = $('#sq-q').value.trim().toLowerCase(), y = S.sqYt = { q, busy: true };
    sqDraw();
    try { y.rows = await api('queue_search', { q }); } catch (e) { toast(e.message, 'bad'); }
    y.busy = false; sqDraw();
  };
  $$('[data-yt]', box).forEach(a => a.onclick = async () => {
    const x = S.sqYt.rows[+a.dataset.yt]; a.disabled = true;
    try {
      await api('queue_add_link', { url: x.url });  // (the 'queue' event draws it in the queue)
      x.added = true; toast(tr('Added: it’s being downloaded and made into a karaoke version.')); sqDraw();
    } catch (e) { a.disabled = false; toast(e.message, 'bad'); }
  });
}
function sqAdd(id, next) {
  const q = queue().filter(x => x !== id);
  next ? q.unshift(id) : q.push(id);
  saveQueue(q);
  toast(next ? tr('It plays next.') : tr('Added to the queue.'));
}
// the right-click menu of a song in the panel; it slides in
function sqMenu(row, id, at) {
  const q = queue(), i = q.indexOf(id), s = (S.songs || []).find(x => x.id === id) || {};
  const items = [];
  if (i !== 0) items.push({ label: tr('Play next'), icon: 'next', run: () => sqAdd(id, true) });
  if (i < 0) items.push({ label: tr('Add to the queue'), icon: 'plus', run: () => sqAdd(id, false) });
  items.push({ label: tr('Sing now'), icon: 'play', run: () => { if (i >= 0) saveQueue(q.filter(x => x !== id)); S.autoplay = id; go('sing', { id }); } });
  if (s.kara) items.push({ label: tr('Set the key') + (s.kara_key ? ` (${keyText(s.kara_key)})` : ''), icon: 'music', run: () => sqKey(row, id) });
  items.push({ label: tr('Add to a playlist'), icon: 'plus', run: () => playlistPick(row, id) });
  if (i >= 0) items.push('-', { label: tr('Remove from the queue'), icon: 'trash', danger: true, run: () => saveQueue(queue().filter(x => x !== id)) });
  menu(at, items);
  $('.menu')?.classList.add('slide');
}
// key of a song further down the queue: − key + (prepared in the background, so it's ready when the song starts)
function sqKey(row, id) {
  const s = (S.songs || []).find(x => x.id === id); if (!s) return;
  $$('.menu').forEach(m => m.remove());
  const m = document.createElement('div'); m.className = 'menu slide sq-key';
  const draw = () => m.innerHTML = `<div class="t">${tr('Key')}</div><div class="row" style="gap:8px;justify-content:center">
    <button class="icon-btn" data-k="-1">−</button><b class="mono" style="min-width:44px;text-align:center">${keyText(s.kara_key || 0)}</b><button class="icon-btn" data-k="1">+</button></div>
    <button class="btn small" data-k="0" style="margin-top:8px;width:100%">${tr('Original key')}</button>`;
  draw(); document.body.appendChild(m);
  const r = row.getBoundingClientRect();
  m.style.left = Math.max(10, r.left - m.offsetWidth - 8) + 'px'; m.style.top = Math.min(innerHeight - m.offsetHeight - 10, r.top) + 'px';
  m.onclick = async e => {
    const b = e.target.closest('[data-k]'); if (!b) return;
    const k = b.dataset.k === '0' ? 0 : Math.max(-6, Math.min(6, (s.kara_key || 0) + +b.dataset.k));
    if (k === (s.kara_key || 0) && b.dataset.k !== '0') return;
    try { await api('set_key', { id, semi: k }); s.kara_key = k; draw(); sqDraw(); } catch (err) { toast(err.message, 'bad'); }
  };
  setTimeout(() => document.addEventListener('mousedown', function off(e) { if (!m.contains(e.target)) { m.remove(); document.removeEventListener('mousedown', off); } }), 0);
}
// drag a song up or down the queue
function sqDrag(list) {
  if (!list) return;
  let drag = null;
  list.addEventListener('dragstart', e => { drag = e.target.closest('.sq-row'); if (!drag) return; drag.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', drag.dataset.id); });
  list.addEventListener('dragover', e => {
    if (!drag) return; e.preventDefault();
    const after = [...list.querySelectorAll('.sq-row:not(.dragging)')].find(r => { const b = r.getBoundingClientRect(); return e.clientY < b.top + b.height / 2; });
    after ? list.insertBefore(drag, after) : list.appendChild(drag);
  });
  list.addEventListener('dragend', () => {
    if (!drag) return; drag.classList.remove('dragging'); drag = null;
    const shown = [...list.querySelectorAll('.sq-row')].map(r => r.dataset.id), q = queue();
    saveQueue([...shown, ...q.filter(id => !shown.includes(id))]);
  });
}
// a song in the queue that isn't ready to sing yet: a bar with what's being done (downloading it, then making its
// karaoke version), kept up to date from the computer's progress (the 'song' and 'kara' events)
function qBarParts(s) {
  const b = s.kara_busy || (s.status !== 'ready' ? s.live : null);
  const pct = b && b.progress != null ? Math.round(b.progress * 100) : null;
  const what = b?.step ? tr(b.step) : s.status !== 'ready' ? tr('Downloading…') : s.kara_busy ? tr('Making the karaoke version…') : tr('Needs a karaoke version');
  return { pct, label: what + (pct != null ? ` · ${pct}%` : '') };
}
function qBar(s) {
  if (!s || s.kara || s.status === 'failed') return '';
  const { pct, label } = qBarParts(s);
  return `<div class="q-prog ${pct == null ? 'indet' : ''}" data-qp="${esc(s.id)}"><i style="width:${pct ?? 30}%"></i></div><div class="q-pt faint" data-qpt="${esc(s.id)}">${label}</div>`;
}
function qBarUpdate(id) {
  const s = (S.songs || []).find(x => x.id === id); if (!s) return;
  const { pct, label } = qBarParts(s);
  $$(`[data-qp="${CSS.escape(id)}"]`).forEach(b => { b.classList.toggle('indet', pct == null); b.firstElementChild.style.width = (pct ?? 30) + '%'; });
  $$(`[data-qpt="${CSS.escape(id)}"]`).forEach(t => { t.textContent = label; });
}
addEventListener('DOMContentLoaded', () => {
  (S.listeners.kara ||= []).push(m => {
    const s = (S.songs || []).find(x => x.id === m.id);
    if (m.done || m.error || m.stopped) {  // ready (or not): the queue drawn again, whatever order the news came in
      if (s) s.kara_busy = null;
      loadSongs().then(() => { if (S.page === 'kqueue') pageQueue(); if ($('#sq')) sqDraw(); });
      return;
    }
    if (!s) return;
    s.kara_busy = { progress: m.progress, step: m.step }; qBarUpdate(m.id);
  });
  (S.listeners.song ||= []).push(m => {
    if (!queue().includes(m.id) && !queue().includes(m.replaced_by)) return;
    const s = (S.songs || []).find(x => x.id === m.id);
    if (m.status === 'working' && s) { s.live = { progress: m.progress, step: m.step }; qBarUpdate(m.id); }
    else if (m.status !== 'working') loadSongs().then(() => { if (S.page === 'kqueue') pageQueue(); if ($('#sq')) sqDraw(); });
  });
});
