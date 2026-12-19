// Editing a song (B5): Edit furigana (F20). Press a word with kanji, write how it's read; the reading is kept over
// the one the app works out, also after the song is analysed again. Empty goes back to the worked-out reading.
// Part of the window's scripts (index.html loads them in order; they share one global scope).
async function furiganaSheet(id, done = () => {}) {
  let d;
  try { d = await api('song_details', { id }); } catch (e) { return toast(e.message, 'bad'); }
  const ruby = w => w.rb.map(([b, r]) => r ? `<ruby>${esc(b)}<rt>${esc(r)}</rt></ruby>` : esc(b)).join('');
  const sh = sheet(`<h2>${tr('Edit furigana')}</h2><p class="muted">${tr('Press a word to write how it is read in this song. Leave it empty to go back to the usual reading.')}</p>
    <div class="furi-lines" lang="ja">${d.lines.map(l => `<div class="furi-line">${(l.words || []).map((w, i) => w.k
      ? `<button class="furi-w ${w.fixed ? 'fixed' : ''}" data-line="${l.idx}" data-i="${i}">${ruby(w)}</button>` : `<span>${esc(w.t)}</span>`).join('')}</div>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>${tr('Close')}</button></div>`, { wide: true, onClose: done });
  $$('.furi-w', sh.el).forEach(b => b.onclick = async () => {
    const l = d.lines[+b.dataset.line], w = l.words[+b.dataset.i];
    const now = w.rb.map(([, r]) => r).join('');
    const lemma = w.l || '';
    const choices = await api('reading_choices', { word: w.t, lemma }).catch(() => []);
    const r = await askText(tr('How is {x} read here?').replace('{x}', w.t), now, choices.filter(c => c !== now));
    if (r === null) return;
    try {
      d = await api('readings_save', { id, fixes: [{ text: l.text, seg: +b.dataset.i, r }] });
      const nw = d.lines[+b.dataset.line].words[+b.dataset.i];
      b.innerHTML = ruby(nw); b.classList.toggle('fixed', nw.fixed);
    } catch (e) { toast(e.message, 'bad'); }
  });
}
