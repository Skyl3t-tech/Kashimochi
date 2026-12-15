// Songs whose sound file is gone (F07): listed once at start, and you choose: download them again, remove them, or keep
// them as they are. Nothing is reset or downloaded again by itself (server: features/library missing_songs/missing_fix).
async function missingSongs() {
  let list;
  try { list = await api('missing_songs'); } catch (e) { return; }
  if (!list || !list.length) return;
  const more = list.length - 12;
  const rows = list.slice(0, 12).map(s => `<li>${esc(s.title || s.id)}${s.artist ? ' · ' + esc(s.artist) : ''}</li>`).join('')
    + (more > 0 ? `<li class="muted">${esc(tr('and {n} more').replace('{n}', more))}</li>` : '');
  const canDownload = list.some(s => s.can_download);
  const sh = sheet(`<h2>${esc(tr('Some songs lost their sound file'))}</h2>
    <p class="muted">${esc(tr('Their sound file isn\'t in the library folder anymore. Nothing was changed. What should happen to them?'))}</p>
    <ul>${rows}</ul>
    <div class="actions"><button class="btn" data-act="keep">${esc(tr('Keep them as they are'))}</button>
      <button class="btn" data-act="remove">${esc(tr('Remove them'))}</button>
      ${canDownload ? `<button class="btn primary" data-act="again">${esc(tr('Download them again'))}</button>` : ''}</div>`);
  $$('[data-act]', sh.el).forEach(b => b.onclick = async () => {
    const action = b.dataset.act;
    if (action === 'remove' && !(await confirmSheet(tr('Remove these songs?'), tr('They leave the library. Your cards and takes stay.'), tr('Remove'), true))) return;
    sh.close();
    try { await call('missing_fix', { ids: list.map(s => s.id), action }); } catch (e) { /* call() showed it */ }
  });
}
