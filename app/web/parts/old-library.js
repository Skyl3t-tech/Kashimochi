// A library from version 1 on this computer (features/storage oldlib_*, app/libmove.py): offered at the first start, and
// from Settings › App › Storage while this library is empty. It's copied and checked; the old one is only read. The copy
// is opened when the app starts again. Part of the window's scripts (index.html loads them in order; one global scope).
const oldText = f => tr('{n} songs and {m} cards ({x}). {app} copies them with your lyrics, decks, review progress and settings. Version 1 and its library stay as they are.')
  .replace('{n}', f.songs).replace('{m}', f.cards).replace('{x}', fmtBytes(f.size)).replace('{app}', appName());

// at the first start: -> true when the library is offered (then `skip` goes on with the setup)
async function oldLibraryOffer(skip) {
  const st = await api('oldlib_find').catch(() => null);
  if (!st || st.songs_here) return false;
  const f = st.found.filter(x => x.songs).sort((a, b) => b.songs - a.songs)[0];
  if (!f && st.waiting == null) return false;
  oldLibrarySheet(st, f, skip);
  return true;
}

function oldLibrarySheet(st, f, skip) {
  let leaving = false, copying = false;
  const sh = sheet('<div id="oldlib"></div>', { canClose: () => !copying, onClose: () => { S.listeners.oldlib = []; if (!leaving) skip?.(); } });
  const box = $('#oldlib', sh.el);
  const ready = n => {
    copying = false;
    box.innerHTML = `<h2>${tr('Your songs are ready')}</h2><p class="muted">${tr('{n} songs were copied and checked. They open when {app} restarts.').replace('{n}', n).replace('{app}', appName())}</p>
      <div class="actions"><button class="btn primary" id="old-open">${tr('Restart {app} now').replace('{app}', appName())}</button></div>`;
    $('#old-open', box).onclick = () => { leaving = true; restartApp(); };
  };
  const busy = x => {
    copying = true;
    if (!$('#old-bar', box)) box.innerHTML = `<h2>${tr('Copying your songs')}</h2><p class="muted">${tr('Each file is checked. Keep {app} open until it’s done.').replace('{app}', appName())}</p>
      <div class="progress" id="old-bar"><div style="width:0"></div></div>`;
    $('#old-bar div', box).style.width = x * 100 + '%';
  };
  const ask = error => {
    copying = false;
    box.innerHTML = `<h2>${tr('Your songs from version 1 are on this computer')}</h2><p class="muted">${oldText(f)}</p>
      ${f.models ? `<label class="row" style="gap:var(--sp-2);cursor:pointer"><input type="checkbox" id="old-models" checked> <span>${tr('Also copy the speech models ({x}), so they don’t download again').replace('{x}', fmtBytes(f.models))}</span></label>` : ''}
      ${error ? `<p style="color:var(--bad)">${esc(tr(error))}</p>` : ''}
      ${skip ? `<p class="faint">${tr('You can also do this later in Settings › App › Storage, while this library is still empty.')}</p>` : ''}
      <div class="actions"><button class="btn" id="old-skip">${tr(skip ? 'Not now' : 'Cancel')}</button><button class="btn primary" id="old-go">${tr('Copy my songs')}</button></div>`;
    $('#old-skip', box).onclick = () => sh.close();
    $('#old-go', box).onclick = async () => {
      const models = !!$('#old-models', box)?.checked;
      busy(0);
      try { await api('oldlib_move', { n: f.n, models }); } catch (e) { ask(e.message); }
    };
  };
  S.listeners.oldlib = [m => {
    if (m.error) ask(m.error);
    else if (m.done) ready(m.songs);
    else busy(m.progress || 0);
  }];
  if (st.waiting != null) ready(st.waiting); else if (st.busy) busy(0); else ask();
}

// Settings › App › Storage: the row about version 1's library (none when there never was one)
async function drawOldLibrary() {
  const box = $('#storage-set'); if (REMOTE || !box) return;
  const st = await api('oldlib_find').catch(() => null); if (!st || !box.isConnected) return;
  const f = st.found.filter(x => x.songs).sort((a, b) => b.songs - a.songs)[0];
  let text = '', button = '';
  if (st.moved) {
    if (!st.moved.still_there) return;
    text = tr('Copied here on {d}. The old library still takes {x}: once you’ve checked your songs here, you can delete it.').replace('{d}', new Date(st.moved.copied.replace(' ', 'T')).toLocaleDateString(uiLocale())).replace('{x}', fmtBytes(st.moved.size))
      + `<div class="d mono notr">${esc(st.moved.from)}</div>`;
  } else if (st.waiting == null && !f) return;
  else if (st.songs_here) text = tr('It’s still on this computer ({n} songs). It can only be copied into an empty library, and this one has songs.').replace('{n}', f ? f.songs : st.waiting);
  else { text = f ? oldText(f) : ''; button = `<button class="btn small tonal" id="old-copy">${tr('Copy my songs')}</button>`; }
  $('#old-row')?.remove();
  const row = document.createElement('div'); row.className = 'setting'; row.id = 'old-row';
  row.innerHTML = `<div><div class="t">${tr('Your library from version 1')}</div><div class="d">${text}</div></div><div class="c">${button}</div>`;
  box.appendChild(row);
  if (button) $('#old-copy', row).onclick = () => oldLibrarySheet(st, f);
}
