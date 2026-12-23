// The built-in translator (Hy-MT2 run by llama.cpp, inside かしもち): its card in Settings › Translations, and its
// progress ("mt" events) on the song being translated. Part of the window's scripts (index.html loads them in order).
const MT_CARD = () => `<div class="card" id="mt-card">
      <h2>${tr('Built-in translator')}</h2><div class="muted" style="font-size:13.5px">${tr(TR_INFO.builtin.what)}</div>${trInfoHtml('builtin')}
      <div class="setting"><div><div class="t">${tr('Translation model')}</div><div class="d" id="mt-state">${busy('Checking…')}</div><div class="d" id="mt-step"></div></div><div class="c" id="mt-actions"></div></div>
    </div>`;
async function drawMt() {
  const box = $('#mt-actions'); if (!box) return;
  const r = await api('mt_status').catch(() => ({}));
  if (!box.isConnected) return;
  if (!r.supported) { $('#mt-state').textContent = tr('Not available on this device yet.'); box.innerHTML = ''; return; }
  if (r.busy) { $('#mt-state').textContent = tr('Downloading… It carries on if you leave this page.'); box.innerHTML = '<span class="spin"></span>'; return; }
  if (!r.installed && r.partial > 0) {  // (V, 22 Dec) cut off: carries on from where it stopped
    $('#mt-state').textContent = tr('Stopped at {a} of {b} GB. It carries on from there:').replace('{a}', (r.partial / 1e9).toFixed(2)).replace('{b}', ((r.size || 1.13e9) / 1e9).toFixed(2));
    box.innerHTML = `<button class="btn tonal" id="mt-get">${icon('download', 18)} ${tr('Continue')}</button>`;
    $('#mt-get').onclick = async () => { await call('mt_install'); if ($('#mt-step')) $('#mt-step').textContent = tr('Starting…'); drawMt(); };
    return;
  }
  if (!r.installed) {
    $('#mt-state').textContent = tr('Not downloaded yet (about 1.1 GB). It downloads by itself the first time you translate a song with it, or now:');
    box.innerHTML = `<button class="btn tonal" id="mt-get">${icon('download', 18)} ${tr('Download now')}</button>`;
    $('#mt-get').onclick = async () => { await call('mt_install'); if ($('#mt-step')) $('#mt-step').textContent = tr('Starting…'); drawMt(); };
    return;
  }
  $('#mt-state').textContent = tr('Hy-MT2 (Tencent) is ready. Translations work offline.');
  box.innerHTML = `<span class="tag good">${tr('Ready')}</span><button class="btn small" id="mt-rm" title="${tr('Removes the built-in translator')}">${icon('trash', 16)}</button>`;
  $('#mt-rm').onclick = async () => {
    if (!(await confirmSheet(tr('Remove the built-in translator?'), tr('Its model is deleted from かしもち\'s folder (about 1.1 GB). Translations already made stay. It downloads again the next time you use it.'), tr('Remove'), true))) return;
    await call('mt_remove'); toast(tr('The built-in translator is removed.')); drawMt();
  };
}
(S.listeners.mt ||= []).push(m => {  // (library.js adds its own: Processing)
  const left = m.eta != null && m.eta >= 0 ? ' · ' + etaWords(m.eta) : '';
  const el = $('#mt-step');
  if (el && !m.id) { el.textContent = tr(m.step || '') + left; if (m.done || m.error) drawMt(); }
  if (!m.id && (m.done || m.error)) toast(m.step, m.error ? 'bad' : '');
  if (!m.id) return;
  if (m.error) { toast(m.step, 'bad'); }
  const b = $('#tr-btn');
  if (b && S.page === 'song' && S.params.id === m.id && (m.done || m.error)) {  // (V, 23 Dec: it stayed on "Translating…" after a translation that didn't work)
    b.disabled = false; b.title = ''; b.innerHTML = `${icon('translate', 15)} ${tr('Translate')}`;
  } else if (b && S.page === 'song' && S.params.id === m.id) {
    b.disabled = true;
    // (V, 19 Dec) short on the chip, whatever the language's name: the full step is its tooltip and in Processing
    b.textContent = `${tr('Translating…')} ${m.progress ? Math.round(m.progress * 100) + '%' : ''}${left}`;
    b.title = tr(m.step || 'Translating…');
  }
});
