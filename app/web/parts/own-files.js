// Songs from your own files (F01–F04): pick files or a folder (Add a song), a folder's size and free space shown
// first, its progress with a hard Stop (keep or remove what was added), files dropped on the window, files handed over
// by "Open with", and Settings › Your own files (copy into the library or leave in place; watched folders).
// Not on a phone: these take the computer's files. Part of the window's scripts (index.html loads them in order).
// The drop card: Provenance: tobi-engine 0.72.0, tobi_engine/web/parts/drop-files.js lines 1–48, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F04 "publish")
// (adapted: the window adds dropped files itself through handoff_files; no page-specific drop handler).
const OWN = { batch: null };
const fmtSize = b => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.round((b || 0) / 1e3) + ' KB';

// the row under the link box in Add a song
function ownFilesRow() {
  if (REMOTE) return '';
  return `<div class="own-row"><span class="muted">${tr('Or from your own files:')}</span>
    <button class="btn small tonal" id="own-files">${icon('music', 16)} ${tr('Music or video files…')}</button>
    <button class="btn small" id="own-folder">${icon('folder', 16)} ${tr('A whole folder…')}</button></div>`;
}
function bindOwnFiles(root, done = () => {}) {
  const f = $('#own-files', root), d = $('#own-folder', root);
  if (f) f.onclick = async () => { done(); await pickOwnFiles(); };
  if (d) d.onclick = async () => { done(); await pickOwnFolder(); };
}
function addedToast(files) {
  const ok = files.filter(x => x.id && !x.already).length, already = files.filter(x => x.already).length, bad = files.filter(x => x.error);
  if (ok) toast(ok === 1 ? tr('Added 1 song.') : tr('Added {n} songs.').replace('{n}', ok), '', ok === 1 ? { label: tr('Open'), run: () => go('song', { id: files.find(x => x.id && !x.already).id }) } : null);
  if (already && !ok) toast(already === 1 ? tr('It\'s already in your songs.') : tr('They\'re already in your songs.'));
  if (bad.length) mochiHelp(bad[0].error, { code: bad[0].code });
}
async function pickOwnFiles() {
  try {
    const r = await api('pick_songs', {});
    if (!r.picked) return;
    if (r.added) toast(r.added === 1 ? tr('Added 1 song.') : tr('Added {n} songs.').replace('{n}', r.added), '', r.added === 1 && r.first ? { label: tr('Open'), run: () => go('song', { id: r.first }) } : null);
    else if (r.already) toast(r.already === 1 ? tr('It\'s already in your songs.') : tr('They\'re already in your songs.'));
    if (r.skipped?.length) mochiHelp(r.skipped[0].error, { code: r.skipped[0].code });
  } catch (e) { mochiHelp(e.message, { code: e.code, detail: e.detail }); }
}
async function pickOwnFolder() {
  let r;
  try { r = await api('pick_songs', { folder: true, ask: true }); } catch (e) { return mochiHelp(e.message, { code: e.code, detail: e.detail }); }
  if (r.ask) folderAsk(r.ask);
}
// before a folder is added: how many songs, how big, and whether the library's drive has room
function folderAsk(info) {
  if (!info.files) return toast(tr('No music or video files in that folder.'), 'bad');
  const copy = info.copy;
  const sh = sheet(`<h2>${tr('Add this folder?')}</h2><p class="muted notr" style="word-break:break-all">${esc(info.path)}</p>
    <div class="setting"><div><div class="t">${tr('{n} songs').replace('{n}', info.files)} · ${fmtSize(info.size)}</div>
      <div class="d">${copy ? tr('They are copied into the library.') : tr('They stay where they are; the library only notes where.')}
        ${info.free != null ? ' ' + tr('Free on the library\'s drive: {x}.').replace('{x}', fmtSize(info.free)) : ''}</div></div></div>
    ${info.fits ? '' : `<div class="ask-box bad">${tr('There isn\'t enough room to copy them.')}</div>`}
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="fa-go" ${info.fits ? '' : 'disabled'}>${tr('Add the songs')}</button></div>`);
  $('#fa-go', sh.el).onclick = async () => {
    sh.close();
    try { const r = await api('add_folder', { path: info.path }); OWN.batch = r.batch; importCard({ id: r.batch, total: r.files, done: 0, added: 0, already: 0, skipped: [] }); }
    catch (e) { toast(e.message, 'bad'); }
  };
}
// a folder being added: progress, then a summary; Stop asks whether to keep or remove what was added
function importCard(m) {
  let el = $('#own-import');
  if (!el) {
    el = document.createElement('div'); el.id = 'own-import'; el.className = 'own-import card';
    document.body.append(el);
  }
  const pct = m.total ? Math.round(100 * (m.done || 0) / m.total) : 0;
  const end = m.finished;
  el.innerHTML = `<div class="t">${end ? (m.stopped ? tr('Adding the folder was stopped') : tr('The folder is added')) : tr('Adding the folder…')}</div>
    <div class="d">${tr('{n} added').replace('{n}', m.added || 0)} · ${tr('{n} already there').replace('{n}', m.already || 0)}${m.skipped?.length ? ' · ' + tr('{n} skipped').replace('{n}', m.skipped.length) : ''}</div>
    ${m.error ? `<div class="d bad">${esc(m.error)}</div>` : ''}
    ${end ? '' : `<div class="bar"><i style="width:${pct}%"></i></div>`}
    <div class="row" style="justify-content:flex-end;gap:var(--sp-2)">
      ${m.stopped_songs == null && m.id ? `<button class="btn small danger" id="imp-stop">${icon('stop', 14)} ${tr('Stop')}</button>` : ''}
      ${end ? `<button class="btn small" id="imp-close">${tr('Close')}</button>` : ''}</div>`;
  hydrate(el);
  const stop = $('#imp-stop', el), close = $('#imp-close', el);
  if (stop) stop.onclick = () => stopImport(m.id);
  if (close) close.onclick = () => el.remove();
}
function stopImport(batch) {
  const sh = sheet(`<h2>${tr('Stop adding this folder?')}</h2><p class="muted">${tr('Nothing more is added. The songs it added so far can stay or be taken out of the library. Your own files are never touched.')}</p>
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn" id="st-keep">${tr('Stop, keep them')}</button><button class="btn danger" id="st-rm">${tr('Stop and remove them')}</button></div>`);
  const go_ = async remove => { sh.close(); try { await api('stop_import', { batch, remove }); } catch (e) { toast(e.message, 'bad'); } };
  $('#st-keep', sh.el).onclick = () => go_(false);
  $('#st-rm', sh.el).onclick = () => go_(true);
}
S.listeners.import = [m => {
  if (m.stopped_songs != null) {
    $('#own-import')?.remove();
    toast(m.removed ? tr('Stopped. {n} songs taken out of the library.').replace('{n}', m.removed) : tr('Stopped. The songs added so far stay.'));
    return;
  }
  importCard(m);
}];
// files dropped on the window, or handed over by "Open with": added by the app (event "files")
S.listeners.files = [m => {
  OWN_DROP.depth = 0; dropCard(false);  // the window took the drop itself (pywebview), so no drop event reached the page
  if (m.files?.length) addedToast(m.files);
  if (m.folders?.length) toast(tr('Looking for songs in the folder…'));
}];
const OWN_DROP = { depth: 0, timer: 0 };
const hasFiles = e => Array.from(e.dataTransfer?.types || []).includes('Files');
function dropCard(on) {
  let el = $('#drop-card');
  if (!on) { el?.remove(); return; }
  if (el) return;
  el = document.createElement('div'); el.id = 'drop-card'; el.className = 'drop-card';
  el.innerHTML = `<div class="card">${icon('plus', 28)}<b>${esc(tr('Drop to add to your songs'))}</b></div>`;
  el.onclick = () => { OWN_DROP.depth = 0; dropCard(false); };
  document.body.append(el);
}
if (!REMOTE) {
  addEventListener('dragenter', e => { if (hasFiles(e)) { OWN_DROP.depth++; dropCard(true); } });
  addEventListener('dragleave', e => { if (hasFiles(e) && --OWN_DROP.depth <= 0) { OWN_DROP.depth = 0; dropCard(false); } });
  addEventListener('dragover', e => {
    if (!hasFiles(e)) return;
    e.preventDefault();  // (else the window opens the file)
    // dragover comes every few ms while files hover; when it stops (dropped, or the drop was taken by the window
    // itself without a drop/dragleave event, as WebView2 does), the card goes
    clearTimeout(OWN_DROP.timer);
    OWN_DROP.timer = setTimeout(() => { OWN_DROP.depth = 0; dropCard(false); }, 600);
  });
  addEventListener('drop', e => {
    if (!hasFiles(e)) return;
    e.preventDefault(); OWN_DROP.depth = 0; dropCard(false);
    if (!window.pywebview) toast(tr('In the web browser, use Add a song to pick your files.'));
  });
}
// Settings › Your own files
async function drawOwnFiles() {
  const box = $('#files-set'); if (!box) return;
  let ws = [];
  try { ws = await api('watch_folders'); } catch (e) { box.innerHTML = `<div class="muted">${esc(e.message)}</div>`; return; }
  if (!box.isConnected) return;  // (on a phone a card has taken its place: parts/android.js)
  const copy = S.boot.settings.file_copy !== false;
  box.innerHTML = `<div class="setting"><div><div class="t">${tr('Copy files into the library')}</div><div class="d">${tr('On: songs keep playing if you move or delete your files. Off: they stay where they are and take no extra room; a moved file is found again.')}</div></div>
      <div class="c"><label class="switch"><input type="checkbox" id="own-copy" ${copy ? 'checked' : ''}><span></span></label></div></div>
    <div class="setting"><div><div class="t">${tr('Watched folders')}</div><div class="d">${tr('Music and videos saved into these folders are added by themselves.')}</div>
      ${ws.map(w => `<div class="row own-watch"><span class="notr mono" style="word-break:break-all">${esc(w.path)}</span><button class="icon-btn" data-unwatch="${esc(w.path)}" title="${tr('Stop watching')}" aria-label="${tr('Stop watching')}">${icon('close', 16)}</button></div>`).join('')}</div>
      <div class="c"><button class="btn small" id="own-watch">${icon('folder', 15)} ${tr('Add a folder…')}</button></div></div>`;
  hydrate(box);
  $('#own-copy').onchange = async e => { await call('settings_update', { values: { file_copy: e.target.checked } }); S.boot.settings.file_copy = e.target.checked; };
  $('#own-watch').onclick = async () => {
    const path = await api('pick_folder'); if (!path) return;
    try { await api('watch_add', { path }); drawOwnFiles(); } catch (e) { toast(e.message, 'bad'); }
  };
  $$('[data-unwatch]', box).forEach(b => b.onclick = async () => { await api('watch_remove', { path: b.dataset.unwatch }); drawOwnFiles(); });
}
