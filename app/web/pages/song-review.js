// Review the song (after singing it). Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- review the song (after singing it)
// What the song means (the local AI, when there is one), the lines that carry it and the words that matter,
// each one playable, clickable and ready to become a card.
const SR_REASON = { repeated: 'Chorus', title: 'Title', words: 'Stand-out words', chorus: 'In the chorus' };
const srReason = r => S.song?.song.kind === 'video' ? ({ repeated: 'Repeated', chorus: 'Repeated' }[r] || SR_REASON[r] || r) : SR_REASON[r] || r;
async function pageSongReview({ id }) {
  let d;
  try { d = await api('song_review', { id }); } catch (e) { toast(e.message || String(e), 'bad'); return go('song', { id }); }
  if (S.page !== 'sreview' || S.params.id !== id) return;
  S.song = d;
  const s = d.song, lang = s.lang, isVid = s.kind === 'video';
  if (d.ai && !d.meaning && !d.meaning_busy && !S.srAsked?.has(id)) { (S.srAsked ||= new Set()).add(id); api('song_meaning', { id }).catch(() => { }); d.meaning_busy = true; }
  S.srPick = new Set(d.key_words.filter(w => w.lemma && w.status === 'new').map(w => w.lemma));
  $('#main').innerHTML = `<div class="page" style="max-width:920px">
    <div class="song-head" style="padding-top:34px;padding-bottom:18px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><div class="faint">${tr(isVid ? 'Review the video' : 'Review the song')}</div>
        <h1 class="notr" style="font-size:28px">${nmH(s)}</h1><div class="artist notr">${nmH(s, 'artist')}</div></div>
      <div class="row">${!isVid && s.audio && s.status === 'ready' ? `<button class="btn" id="sr-sing">${icon('mic', 18)} ${tr('Sing it again')}</button>` : ''}
        <button class="btn tonal" id="sr-song">${icon(isVid ? 'film' : 'music', 18)} ${tr(isVid ? 'Open the video' : 'Open the song')}</button></div>
    </div>
    <div class="card sr-card" id="sr-meaning"></div>
    <div class="card sr-card"><div class="row"><h2>${tr('Key lines')}</h2><span class="spacer"></span><span class="faint">${esc(d.translation || '')}</span></div>
      <div class="faint" style="font-size:13px">${tr(isVid ? 'The lines that carry the video. Click one to hear it, a word to look it up.' : 'The lines that carry the song. Click one to hear it, a word to look it up.')}</div>
      <div id="sr-lines" lang="${lang}"></div></div>
    <div class="card sr-card"><div class="row"><h2>${tr('Key words')}</h2></div>
      <div class="faint" style="font-size:13px">${tr(isVid ? 'The words that matter most in this video. Tick the ones you want as cards.' : 'The words that matter most to this song. Tick the ones you want as cards.')}</div>
      <div class="word-list" id="sr-words"></div>
      <div class="side-actions"><button class="btn primary" id="sr-add" style="flex:1"></button></div></div>
  </div>`;
  hydrate($('#main'));
  $('#back').onclick = () => go('song', { id });
  $('#sr-song').onclick = () => go('song', { id });
  $('#sr-sing') && ($('#sr-sing').onclick = () => go('sing', { id }));
  srMeaning(); srLines(); srWords();
}
function srMeaning() {
  const d = S.song, box = $('#sr-meaning'); if (!box) return;
  const m = d.meaning;
  box.innerHTML = `<div class="row"><h2>${tr('What it\'s about')}</h2><span class="spacer"></span>
      ${m && d.ai && !d.meaning_busy ? `<button class="btn small" id="sr-again">${icon('sparkle', 15)} ${tr('Explain again')}</button>` : ''}</div>
    ${m ? `<p class="sr-summary notr">${esc(m.summary)}</p><div class="faint" style="font-size:12.5px">${tr('Explained by the local AI: it can be wrong.')}</div>` :
      d.meaning_busy ? `<div class="row muted" style="gap:10px;margin-top:8px"><span class="spin"></span>${tr(S.song.song.kind === 'video' ? 'The local AI is reading the video… The key lines and words are below already.' : 'The local AI is reading the song… The key lines and words are below already.')}</div>` :
      d.ai ? `<p class="muted">${tr(S.song.song.kind === 'video' ? 'The local AI can explain what the video is about and why its key lines matter.' : 'The local AI can explain what the song means and why its key lines matter.')}</p><button class="btn tonal" id="sr-go">${icon('sparkle', 18)} ${tr('Explain the meaning')}</button>` :
      `<p class="muted">${tr(S.song.song.kind === 'video' ? 'Set up the local AI to get the video explained. The key lines and words below are found without it.' : 'Set up the local AI to get the song\'s meaning explained. The key lines and words below are found without it.')}</p><button class="btn" id="sr-set">${icon('settings', 18)} ${tr('Settings › Translations')}</button>`}`;
  hydrate(box);
  const ask = () => { d.meaning_busy = true; srMeaning(); api('song_meaning', { id: d.song.id }).catch(e => { d.meaning_busy = false; toast(e.message || String(e), 'bad'); srMeaning(); }); };
  $('#sr-go', box) && ($('#sr-go', box).onclick = ask);
  $('#sr-again', box) && ($('#sr-again', box).onclick = ask);
  $('#sr-set', box) && ($('#sr-set', box).onclick = () => go('settings'));
}
function srLines() {
  const d = S.song, lang = d.song.lang, box = $('#sr-lines'); if (!box) return;
  const byIdx = Object.fromEntries(d.lines.map(l => [l.idx, l]));
  box.innerHTML = d.key_lines.length ? d.key_lines.map(k => { const l = byIdx[k.idx]; if (!l) return ''; return `<div class="sr-line ${topOn(lang) ? '' : 'no-ruby'}" data-idx="${l.idx}">
      <button class="icon-btn sr-play" title="${tr('Play this line')}" ${l.start == null || !d.audio ? 'disabled' : ''}>${icon('play', 18)}</button>
      <div style="flex:1;min-width:0"><div class="vtext">${segsHtml(l, lang)}</div>${roLineOn(lang) ? `<div class="vro">${esc(roLine(l, lang))}</div>` : ''}
        ${l.tr ? `<div class="vtr notr">${esc(l.tr)}</div>` : ''}${l.tr2 ? `<div class="vtr notr tr2">${esc(l.tr2)}</div>` : ''}${k.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(k.why)}</div>` : ''}
        <div class="chips sr-tags">${(k.reasons || []).map(r => `<span class="tag">${tr(srReason(r))}${r === 'repeated' && k.count > 1 ? ` ×${k.count}` : ''}</span>`).join('')}</div></div>
      <button class="icon-btn" data-add="${l.idx}" title="${tr('Make a sentence card')}">${icon('plus', 18)}</button></div>`; }).join('') :
    `<div class="empty" style="padding:24px 10px">${tr(S.song.song.kind === 'video' ? 'No key lines found in this video.' : 'No key lines found in this song.')}</div>`;
  hydrate(box);
  $$('.sr-line', box).forEach(el => el.onclick = e => {
    const idx = +el.dataset.idx, w = e.target.closest('.seg-w');
    if (w) return wordSheet(JSON.parse(w.dataset.ks), idx, JSON.parse(w.dataset.rs || '[]'));
    if (e.target.closest('[data-add]')) return sentenceCardSheet(idx);
    srPlay(byIdx[idx]);
  });
}
function srPlay(l) {
  const d = S.song, p = player();
  if (!l || l.start == null || !d.audio) return;
  loadSong({ song: { ...d.song, position: 0 }, audio: d.audio });
  const at = () => { p.currentTime = Math.max(0, l.start - 0.05); S.srEnd = l.end + 0.2; p.play().catch(() => { }); };
  if (p.readyState >= 1) at(); else p.addEventListener('loadedmetadata', at, { once: true });
  if (!p._srStop) { p._srStop = true; p.addEventListener('timeupdate', () => { if (S.srEnd && p.currentTime >= S.srEnd) { p.pause(); S.srEnd = 0; } }); }
}
function srWords() {
  const d = S.song, lang = d.song.lang, box = $('#sr-words'); if (!box) return;
  const kw = d.key_words;
  box.innerHTML = kw.length ? kw.map(w => w.lemma ? `<div class="word-row" data-k="${esc(w.lemma)}">
      <button class="check ${S.srPick.has(w.lemma) ? 'on' : ''}" ${w.status === 'deck' ? 'disabled' : ''}>${icon('check', 15)}</button>
      <div style="min-width:0;flex:1"><div class="w" lang="${lang}">${esc(w.form || w.lemma)}${w.form && w.form !== w.lemma ? ` <span class="w-dict">${esc(w.lemma)}</span>` : ''}</div>
        <div class="g notr" data-g="${esc(w.lemma)}"></div>${w.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(w.why)}</div>` : ''}</div>
      <span class="n">${(w.reasons || []).filter(r => r !== 'repeated').map(r => `<span class="tag">${tr(srReason(r))}</span>`).join(' ')} ${w.count > 1 ? `×${w.count}` : ''} ${w.status !== 'new' ? statusTag(w.status) : ''}</span></div>` :
    `<div class="word-row"><div style="min-width:0;flex:1"><div class="w" lang="${lang}">${esc(w.word)}</div>${w.why ? `<div class="sr-why notr">${icon('sparkle', 14)} ${esc(w.why)}</div>` : ''}</div></div>`).join('') :
    `<div class="empty" style="padding:24px 10px">${tr(S.song.song.kind === 'video' ? 'No key words found in this video.' : 'No key words found in this song.')}</div>`;
  hydrate(box);
  const btn = () => { const b = $('#sr-add'); if (b) { b.innerHTML = `${icon('plus', 18)} ${tr(`Add ${S.srPick.size} to deck`)}`; b.disabled = !S.srPick.size; } };
  btn();
  $('#sr-add').onclick = () => addCardsSheet([...S.srPick], null, Object.fromEntries(kw.filter(w => w.lemma).map(w => [w.lemma, wordHint(w)])), { after: added => added && pageSongReview({ id: d.song.id }) });
  const list = kw.filter(w => w.lemma);
  $$('.word-row[data-k]', box).forEach(r => {
    const k = r.dataset.k, chk = $('.check', r);
    chk.onclick = e => { e.stopPropagation(); if (chk.disabled) return; S.srPick.has(k) ? S.srPick.delete(k) : S.srPick.add(k); chk.classList.toggle('on'); btn(); };
    r.onclick = () => { const items = list.map(w => ({ lemma: w.lemma, line: w.lines?.[0], r: wordHint(w) })); wordSheet(null, null, [], { items, pos: items.findIndex(x => x.lemma === k) }); };
  });
  for (const w of list) {
    api('word', { lang, lemma: w.lemma, reading: wordHint(w) || null }).then(r => {
      const g = $(`#sr-words .g[data-g="${CSS.escape(w.lemma)}"]`);
      if (g) g.textContent = (r.reading && lang !== 'ko' ? r.reading + ' · ' : '') + (r.entries[0] ? r.entries[0].glosses.slice(0, 2).join('; ') : '');
    }).catch(() => { });
  }
}
S.listeners.meaning = [m => {
  if (S.page !== 'sreview' || S.song?.song.id !== m.id) return;
  if (m.error) { S.song.meaning_busy = false; toast(m.error, 'bad'); srMeaning(); return; }
  if (m.done) pageSongReview({ id: m.id });
}];
