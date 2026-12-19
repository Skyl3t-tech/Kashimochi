// The same song twice (F06; server: features/samesong, songmatch.py). A song that sounds or is named like another is
// asked about in a sheet, one pair at a time: "Same song" shows the newer one as the older (one tile in the library;
// nothing is deleted), "Not the same" is kept so the pair isn't asked again; closing the sheet asks again another time.
// Settings › Storage › "Look for them" checks the whole library in the background (a progress card with Stop), then
// asks each pair the same way. Not on a phone. Part of the window's scripts (index.html loads them in order).
// Provenance: tobi-engine 0.72.0, tobi_engine/web/parts/same-song.js lines 1–90, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F06 "publish")
// (adapted: this window's sheet, card and events; the folder-import chips of that file were not taken: own-files.js has its own).
const SAME = { asks: [], open: false };
function sameAsk(song, others) {
  if (REMOTE) return;
  for (const o of others || []) if (!SAME.asks.some(p => p.a.id === song.id && p.b.id === o.id)) SAME.asks.push({ a: song, b: o });
  sameNext();
}
function sameNext() {
  if (SAME.open || !SAME.asks.length) return;
  SAME.open = true;
  const { a, b } = SAME.asks.shift();
  const line = s => `<b>${esc(s.title || tr('Untitled'))}</b>${s.artist ? ` <span class="muted">· ${esc(s.artist)}</span>` : ''}`
    + (s.from ? ` <span class="faint">· ${esc(s.from === 'link' ? tr('From a link') : tr('From a file'))}</span>` : '');
  const sh = sheet(`<h2>${esc(tr('Same song as “{t}”?').replace('{t}', b.title || tr('Untitled')))}</h2>
    <p class="muted">${esc(b.how === 'sound' ? tr('It sounds like the same recording.') : tr('These two look like the same song:'))}</p>
    <p class="notr">${line(a)}<br>${line(b)}</p>
    <p class="faint">${esc(tr('Same song: the library shows them as one. Nothing is deleted.'))}</p>
    <div class="actions"><button class="btn" id="sm-no">${esc(tr('Not the same'))}</button><button class="btn primary" id="sm-yes">${esc(tr('Same song'))}</button></div>`,
  { onClose: () => { SAME.open = false; setTimeout(sameNext, 300); } });
  const reply = same => async () => {
    try { await api('same_answer', { a: a.id, b: b.id, same }); if (same) toast(tr('They show as one song now.')); }
    catch (e) { toast(e.message, 'bad'); }
    sh.close();
  };
  $('#sm-yes', sh.el).onclick = reply(true);
  $('#sm-no', sh.el).onclick = reply(false);
}
// the questions not answered yet (a song found while the window was closed): asked once the app has started
async function samePending() {
  if (REMOTE) return;
  try { for (const q of await api('same_pending')) sameAsk(q, q.others); } catch (e) { console.warn(e); }
}
// the songs shown as one with this one (its song menu: "Other versions…"); each can be opened or set apart again
async function sameVersions(s) {
  let list = [];
  try { list = await api('versions_of', { id: s.id }); } catch (e) { return toast(e.message, 'bad'); }
  const from = v => esc(v.from === 'link' ? tr('From a link') : tr('From a file'));
  const sh = sheet(`<h2>${esc(tr('Other versions'))}</h2><p class="muted">${esc(tr('You said these are the same song. The library shows them as one.'))}</p>
    ${list.map(v => `<div class="setting"><div><div class="t notr">${esc(v.title || tr('Untitled'))}</div><div class="d notr">${esc(v.artist || '')}${v.artist ? ' · ' : ''}${from(v)}</div></div>
      <div class="c"><button class="btn small" data-open="${esc(v.id)}">${esc(tr('Open'))}</button><button class="btn small" data-apart="${esc(v.id)}">${esc(tr('Not the same'))}</button></div></div>`).join('')
      || `<p class="muted">${esc(tr('No other version.'))}</p>`}
    <div class="actions"><button class="btn" data-close>${esc(tr('Close'))}</button></div>`);
  $$('[data-open]', sh.el).forEach(b => b.onclick = () => { sh.close(); go('song', { id: b.dataset.open }); });
  $$('[data-apart]', sh.el).forEach(b => b.onclick = async () => {
    try { await api('same_answer', { a: s.id, b: b.dataset.apart, same: false }); toast(tr('They show as two songs again.')); } catch (e) { toast(e.message, 'bad'); }
    sh.close();
  });
}
const hasVersions = s => !!s.same_as || (S.songs || []).some(o => o.same_as === s.id);

// ---------------------------------------------------------------- the whole library
function drawSameSet() {
  const box = $('#same-set'); if (!box) return;
  box.innerHTML = `<div class="setting"><div><div class="t">${esc(tr('The same song twice'))}</div>
    <div class="d">${esc(tr('Finds songs that are in the library twice, by their sound or their names. You decide each time; nothing is deleted.'))}</div></div>
    <div class="c"><button class="btn small" id="same-scan">${icon('search', 15)} ${esc(tr('Look for them'))}</button></div></div>`;
  hydrate(box);
  $('#same-scan').onclick = async () => { try { await api('dupes_scan'); dupesCard({ progress: 0 }); } catch (e) { toast(e.message, 'bad'); } };
}
function dupesCard(m) {
  let el = $('#same-card');
  if (m.done || m.error || m.stopped) {
    if (el) el.remove();
    if (m.error) toast(m.error, 'bad');
    if (m.done) {
      const groups = m.groups || [];
      if (!groups.length) toast(tr('No song is there twice.'));
      for (const g of groups) for (const o of g.slice(1)) sameAsk(o, [g[0]]);
    }
    return;
  }
  if (!el) {
    el = document.createElement('div'); el.id = 'same-card'; el.className = 'own-import card';
    el.innerHTML = `<div class="t">${esc(tr('Looking for the same song twice'))}</div><div class="bar"><i></i></div>
      <div class="row" style="justify-content:flex-end"><button class="btn small danger" id="same-stop">${icon('stop', 14)} ${esc(tr('Stop'))}</button></div>`;
    document.body.append(el);
    hydrate(el);
    $('#same-stop', el).onclick = e => { e.currentTarget.disabled = true; api('dupes_stop').catch(() => { }); };
  }
  $('.bar i', el).style.width = Math.round((m.progress || 0) * 100) + '%';
}
S.listeners.same_ask = [m => sameAsk(m, m.others)];
S.listeners.dupes = [dupesCard];
