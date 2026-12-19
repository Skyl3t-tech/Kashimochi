// "Which language is this song in?" (F13): when the parts of a song didn't agree on its language, the song page asks.
// Yes keeps it; another language writes the lyrics down again in that language when they came from the singing.
// Part of the window's scripts (index.html loads them in order; they share one global scope).
function langAsk(s) {
  if (!s.lang_unsure || s.status !== 'ready') return '';
  const name = LANG_NAME[s.lang] || s.lang;
  return `<div class="ask-box lang-ask" style="margin-top:var(--sp-3)"><b>${esc(tr('Not sure which language this song is in.'))}</b>
    <span class="muted">${esc(tr('Is it {lang}?').replace('{lang}', tr(name)))}</span>
    <div class="row" style="gap:var(--sp-2);margin-top:var(--sp-2)"><button class="btn small primary" id="lang-yes">${esc(tr('Yes'))}</button>
    <button class="btn small" id="lang-other">${esc(tr('Another language…'))}</button></div></div>`;
}
function bindLangAsk(s) {
  const redraw = () => (S.page === 'sing' ? pageSing : pageSong)({ id: s.id });  // (asked in Karaoke too)
  const yes = $('#lang-yes'), other = $('#lang-other');
  if (yes) yes.onclick = async () => { await call('set_language', { id: s.id, lang: s.lang }); redraw(); };
  if (other) other.onclick = e => menu(e.currentTarget, S.boot.languages.filter(l => l.code !== s.lang).map(l => ({ label: `${l.native} — ${l.name}`, run: async () => {
    await call('set_language', { id: s.id, lang: l.code });
    if (/^Transcription/.test(s.lyrics_source || '')) await call('reanalyze_song', { id: s.id, parts: ['lyrics'] });  // written down again in it
    redraw();
  } })));
}
S.listeners.lang_unsure = [m => {
  if (S.song?.song?.id === m.id) (S.page === 'sing' ? pageSing : pageSong)({ id: m.id });
}];
