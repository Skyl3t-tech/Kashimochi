// Settings parts (storage, languages, the side menu), Re-analyze song, deleting a deck, updates. Part of the window's scripts (index.html loads them in order; they share one global scope).
// Settings › Storage: what the app keeps, and ways to free space
const fmtBytes = b => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.round(b / 1e3) + ' KB';
async function drawStorage() {
  const box = $('#storage-set'); if (!box) return;
  let st; try { st = await api('storage'); } catch (e) { box.innerHTML = `<div class="muted">${esc(e.message)}</div>`; return; }
  if (!box.isConnected) return;  // Settings was left meanwhile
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
    <div class="d" style="margin-top:var(--sp-3)">To make one song again (its timing, melody, translation… or all of it), use Re-analyze song in its menu.</div>`;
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
  drawOldLibrary();
}
S.listeners.backup = [m => {
  const el = $('#bk-step'), b = $('#bk-make') && TobiUI.progress($('#bk-make'));
  if (b && b.el.dataset.state !== 'busy' && !m.done && !m.error) b.start();  // the page was opened again meanwhile
  if (m.done) {
    savedFile(tr('The backup is saved.') + (m.left ? ' ' + tr('{n} songs whose file stays in its own folder aren\'t in it: keep those files too.').replace('{n}', m.left) : ''), m.path, m.left ? 9000 : 4200); if (el) el.textContent = ''; b?.done(); }
  else if (m.error) { toast(m.error, 'bad'); if (el) el.textContent = ''; b?.fail(); }
  else if (el) { b.set(m.progress || 0); el.textContent = `${tr('Making the backup…')} ${Math.round((m.progress || 0) * 100)}%`; }
}];
// Re-analyze song: choose what to make again; "Everything" is the former Start over
const REANALYZE = [
  ['lyrics', 'Lyrics', 'Writes the lyrics down again from the singing, in the song\'s language (after changing it, for example). Lyrics you pasted or edited are replaced; your cards stay.'],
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
  if (m.done) { S.decksHidden?.delete(m.id); if (!S.decksQuiet?.delete(m.id)) toast(tr('“{n}” is deleted.').replace('{n}', m.name || '')); if (S.page === 'decks') pageDecks(); return; }  // after an Undo toast, nothing more to say
  const c = $(`[data-del="${m.id}"]`); if (!c) return;
  $('[data-delbar]', c).style.width = (m.progress * 100) + '%';
  $('[data-delv]', c).textContent = Math.round(m.progress * 100) + '%';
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
    <div class="stack" style="margin-top:var(--sp-3)">${decks.map(d => `<label class="setting" style="cursor:pointer"><div><div class="t notr">${esc(d.name)}</div></div><div class="c"><input type="checkbox" data-cd="${d.id}" checked></div></label>`).join('')}</div>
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
  ['study', 'Review & Anki', 'decks', ['review', 'anki']],
  ['app', 'App', 'settings', ['phone', 'storage', 'backup', 'about']],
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
  if (isPhone()) return settingsList(page, lay, groups.filter(g => g.list.length), secs);
  const show = x => {
    if (!secs[x]) x = order[0];
    S.setTab = x;
    const g = groupOf(x);
    $$('.set-grp', lay).forEach(e => e.classList.toggle('open', e.dataset.g === g?.k));
    $$('.set-sub', lay).forEach(b => b.classList.toggle('on', b.dataset.s === x));
    $$('.set-panel', lay).forEach(p => p.hidden = p.dataset.s !== x);
  };
  $$('.set-g', lay).forEach(b => b.onclick = () => { const g = groups.find(y => y.k === b.dataset.g); show(g.list.includes(S.setTab) ? S.setTab : g.list[0]); $('#main').scrollTop = 0; });
  $$('.set-nav .set-sub', lay).forEach(b => b.onclick = () => { show(b.dataset.s); $('#main').scrollTop = 0; });
  show(typeof S.setTab === 'string' ? S.setTab : order[0]);
}

// a phone (V, 25 Dec: "like the settings on android itself"): a list of the sections under their groups; each opens as a
// page of its own, and the arrow (or Android's Back) returns to the list. S.setOpen: a section is open, not the list.
const SET_ICONS = { look: 'palette', lyricslook: 'subtitles', languages: 'globe', lyrics: 'edit', sites: 'search', translations: 'translate', standout: 'sparkle',
  dicts: 'decks', karaoke: 'mic', video: 'film', transcription: 'headphones', review: 'cards', anki: 'decks', files: 'folder', phone: 'phone', storage: 'chip', backup: 'download', about: 'info' };
function settingsList(page, lay, groups, secs) {
  lay.className = 'set-phone';
  const body = $('.set-body', lay), list = document.createElement('div'), h1 = $('.hero h1', page), back = $('#set-back', page), title = h1.innerHTML, leave = back.onclick;
  list.className = 'set-list';
  list.innerHTML = groups.map(g => `<div class="set-lh">${tr(g.label)}</div><div class="card set-lc">${g.list.map(x => `<button class="set-li" data-s="${x}">${icon(SET_ICONS[x] || g.ic, 20)}<span>${secs[x].title.innerHTML}</span>${icon('chevron', 16)}</button>`).join('')}</div>`).join('');
  $('.set-nav', lay).remove(); lay.prepend(list);
  let at = 0;
  const show = (open, moved) => {
    S.setOpen = open && !!secs[S.setTab];
    list.hidden = S.setOpen; body.hidden = !S.setOpen;
    $$('.set-panel', body).forEach(p => { p.hidden = p.dataset.s !== S.setTab; });
    h1.innerHTML = S.setOpen ? secs[S.setTab].title.innerHTML : title;
    if (!moved) return;
    if (S.setOpen) at = $('#main').scrollTop;
    $('#main').scrollTop = S.setOpen ? 0 : at;
    if (!TobiUI.reduced()) (S.setOpen ? body : list).animate([{ opacity: 0, translate: S.setOpen ? '28px 0' : '-28px 0' }, { opacity: 1, translate: '0 0' }], { duration: 240, easing: `cubic-bezier(${TobiUI.motion.easing.out})` });
    (S.setOpen ? back : $(`.set-li[data-s="${S.setTab}"]`, list))?.focus({ preventScroll: true });
  };
  $$('.set-li', list).forEach(b => b.onclick = () => { S.setTab = b.dataset.s; show(true, true); });
  back.onclick = () => S.setOpen ? show(false, true) : leave();
  show(S.setOpen);
}

// once: sing or study first? (the other is one click away, at the top of the side bar)
function askSection() {
  if (S.boot.settings.section_asked || $('.scrim')) return;
  api('settings_update', { values: { section_asked: true } }).then(x => S.boot.settings = x).catch(() => { });
  const sh = sheet(`<h2>What would you like to do first?</h2><p class="muted">You can switch any time with Study and Karaoke at the top of the side bar.</p>
    <div class="ask-sec"><button class="ask-card" data-s="karaoke"><span class="big">🎤</span><b>Sing</b><span class="faint">Karaoke: the singer's voice taken out, the lyrics lighting up, your takes and playlists</span></button>
      <button class="ask-card" data-s="study"><span class="big">📚</span><b>Study</b><span class="faint">Learn the language of your songs: the words, their meaning and review cards</span></button></div>`);
  $$('.ask-card', sh.el).forEach(b => b.onclick = () => { sh.close(); mochiFirstRun(); go(b.dataset.s === 'karaoke' ? 'karaoke' : 'home'); setTimeout(tutorialOffer, 600); api('settings_update', { values: { section: b.dataset.s } }).catch(() => { }); });
}

async function checkUpdate(manual) {
  if (!manual) { const last = +localStorage.getItem('lyricards-upd') || 0; if (Date.now() - last < 86400000) return; localStorage.setItem('lyricards-upd', Date.now()); }
  try {
    const r = await api('check_update');
    if (r.newer && manual) updateSheet(r);
    else if (r.newer) toast(`${appName()} ${verLabel(r.latest)} is available.`, '', { label: 'See what\'s new', run: () => updateSheet(r) }, 10000);
    else if (manual) { toast(r.url ? 'You have the latest version.' : 'Update checks start once the app is published.'); }
  } catch (e) { if (manual) toast(e.message, 'bad'); }
}
// a version as people read it: "Beta 0.5" for 0.5.0 (app/version.py label())
const verLabel = v => /^0\.\d+\.\d+$/.test(v || '') ? `Beta ${v.replace(/\.0$/, '')}` : String(v || '');
// a new version: what's in it, then download and install without leaving the app
function updateSheet(r) {
  const mb = r.file ? Math.round(r.file.size / 1e6) : 0;
  const how = (isMac() ? '{app} closes, replaces itself with the new version and opens again. Your songs, decks and settings stay.'
    : '{app} closes, installs the new version and opens again. Your songs, decks and settings stay.').replace('{app}', appName());
  const sh = sheet(`<h2>${esc(appName())} ${esc(verLabel(r.latest))} is available</h2><div class="muted">You have ${esc(verLabel(r.current || S.boot.version))}.</div>
    ${r.notes ? `<div class="md upd-notes">${mdLite(r.notes)}</div>` : ''}
    <div id="upd-box" style="margin-top:var(--sp-4)">${r.can_install ? `<div class="faint" style="font-size:var(--fs-s)">${how}</div>` : `<div class="faint" style="font-size:var(--fs-s)">Download the new version from the release page and install it over this one. Your songs, decks and settings stay.</div>`}</div>
    <div class="actions"><button class="btn" data-close>Not now</button>${r.can_install
      ? `<button class="btn primary" id="upd-go">${icon('download', 18)} Download and install${mb ? ` (${mb} MB)` : ''}</button>`
      : `<button class="btn primary" id="upd-page">${icon('globe', 18)} Open the release page</button>`}</div>`, { wide: true });
  $('#upd-page', sh.el) && ($('#upd-page', sh.el).onclick = () => { api('open_url', { url: r.url }); sh.close(); });
  const go = $('#upd-go', sh.el);
  if (!go) return;
  const box = $('#upd-box', sh.el);
  const ready = () => {
    box.innerHTML = `<div class="ask-box"><b>Ready to install</b><div class="muted" style="margin-top:var(--sp-1)">${how}</div></div>`;
    go.disabled = false; go.innerHTML = `${icon('sync', 18)} Install and restart`;
    go.onclick = async () => { go.disabled = true; go.textContent = 'Closing'; await call('install_update'); };
  };
  S.listeners.upd = [m => {
    if (!$('#upd-bar', sh.el)) return;
    if (m.error) { box.innerHTML = `<div class="ask-box bad">${esc(m.step)}</div>`; go.disabled = false; go.innerHTML = `${icon('download', 18)} Try again`; return; }
    if (m.done) return ready();
    $('#upd-bar div', sh.el).style.width = (m.progress * 100).toFixed(1) + '%';
    $('#upd-step', sh.el).textContent = m.step + (m.eta > 0 ? ' · ' + etaWords(m.eta) : '');
  }];
  go.onclick = async () => {
    go.disabled = true; go.textContent = 'Downloading';
    box.innerHTML = `<div class="progress" id="upd-bar"><div style="width:0"></div></div><div class="faint" id="upd-step" style="font-size:var(--fs-s);margin-top:var(--sp-2)">Starting…</div>`;
    if (!(await call('download_update'))) { go.disabled = false; go.innerHTML = `${icon('download', 18)} Download and install`; }
  };
}

// After the window turned black last time because another program hooked into it (support.window_crash): what
// happened, and how to keep it out of かしもち's window.
async function crashNote() {
  if (REMOTE) return;  // the computer's window, not a phone's
  const c = await api('window_crash').catch(() => null); if (!c) return;
  sheet(`<h2>${tr('Last time, the window turned black')}</h2>
    <p class="muted">${tr('{app} hooked into the window and made it crash. It shows its overlay in games, and does the same to apps that draw with the graphics card.').replace('{app}', `<b>${esc(c.by)}</b>`)}</p>
    <div class="card" style="padding:var(--sp-3) var(--sp-4);margin-top:var(--sp-3)"><b>${tr('To keep it out of this window')}</b>
      <ol style="margin:var(--sp-2) 0 0 var(--sp-5);padding:0;line-height:1.7">
        <li>${tr('Open RivaTuner Statistics Server (its icon is next to the clock).')}</li>
        <li>${tr('Click Add at the bottom left and pick msedgewebview2.exe in C:\\Program Files (x86)\\Microsoft\\EdgeWebView\\Application\\(version).')}</li>
        <li>${tr('With it selected, set Application detection level to None.')}</li>
      </ol></div>
    <div class="actions"><button class="btn primary" data-close>${tr('Got it')}</button></div>`, { wide: true, onClose: () => api('window_crash_seen') });
}
