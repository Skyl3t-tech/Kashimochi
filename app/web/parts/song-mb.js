// Find a song's details (report C item 3): MusicBrainz's matches for the title and artist, in the original script,
// with the album and year; picking one fills the details sheet's names, keeps the album and (if ticked) the album's
// cover from the Cover Art Archive for this song, and adds a genre from Wikidata as a tag when the song has none.
// Asked only when pressed (MusicBrainz allows one request a second).
async function mbFind(s, form, addTag) {
  const val = id => ($(id, form.el) || {}).value || '';
  const sh = sheet(`<h2>${tr('Find the details')}</h2><div class="muted" id="mb-list">${tr('Looking on MusicBrainz…')}</div>
    <label class="row" style="gap:var(--sp-2);margin-top:var(--sp-3);cursor:pointer"><input type="checkbox" id="mb-cover" checked> <span>${tr('Use the album’s cover')}</span></label>
    <div class="faint" style="font-size:var(--fs-s);margin-top:var(--sp-3)">${tr('Details from MusicBrainz (CC0), covers from the Cover Art Archive (they belong to their owners and stay on this device), genres from Wikidata (CC0).')}</div>
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button></div>`, { wide: true });
  let found;
  try { found = await api('mb_search', { id: s.id, title: val('#tn') || val('#t'), artist: val('#an') || val('#a') }); }
  catch (e) { $('#mb-list', sh.el).textContent = e.message; return; }
  if (!found.length) { $('#mb-list', sh.el).textContent = tr('Nothing found on MusicBrainz for this title and artist.'); return; }
  const mmss = t => t ? `${Math.floor(t / 60)}:${String(Math.round(t % 60)).padStart(2, '0')}` : '';
  const coverNote = found.some(c => c.cover_of) ? `<div class="muted" style="margin-bottom:var(--sp-2)">${tr('This looks like a cover: here is the song it covers. Picking it keeps the singer’s name as the artist.')}</div>` : '';
  $('#mb-list', sh.el).outerHTML = `${coverNote}<div class="list" id="mb-list" style="max-height:46vh;overflow-y:auto">${found.map((c, i) => `<button class="list-row mb-row" data-i="${i}" style="text-align:left;width:100%">
    <div style="min-width:0;flex:1"><div class="notr" style="font-weight:600" lang="${esc(s.lang || '')}">${esc(c.title)}</div>
    <div class="faint notr" lang="${esc(s.lang || '')}">${esc(c.artist)}${c.artist_alphabet && c.artist_alphabet !== c.artist ? ` · ${esc(c.artist_alphabet)}` : ''}</div>
    <div class="faint notr" style="font-size:var(--fs-s)">${esc([c.album, c.year, mmss(c.length)].filter(Boolean).join(' · '))}</div></div></button>`).join('')}</div>`;
  $$('.mb-row', sh.el).forEach(b => b.onclick = async () => {
    $$('.mb-row', sh.el).forEach(x => { x.disabled = true; });
    try {
      const r = await call('mb_apply', { id: s.id, pick: found[+b.dataset.i], cover: $('#mb-cover', sh.el).checked });
      const put = (sel, v) => { const el = $(sel, form.el); if (el && v) el.value = v; };
      if ($('#tn', form.el)) { put('#tn', r.title_native); put('#an', r.artist_native); } else { put('#t', r.title_native); put('#a', r.artist_native); }
      put('#t', r.title); put('#a', r.artist);
      if (r.genre) addTag(r.genre);
      sh.close();
      toast(r.cover ? tr('Album and cover saved. Check the names, then press Save.') : tr('Album saved. Check the names, then press Save.'));
    } catch (e) { $$('.mb-row', sh.el).forEach(x => { x.disabled = false; }); }
  });
}
