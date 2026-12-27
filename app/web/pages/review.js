// Review: cards due. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ REVIEW
async function pageReview(params = {}) {
  const navAt = S.nav;
  const decks = await api('decks');
  S.review = { deck: params.deck ?? S.review?.deck ?? null, group: S.review?.group || null, lang: S.review?.lang || null, shown: false, history: [], start: 0 };
  const rlangs = allLangs().filter(c => decks.some(d => d.lang === c));
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Review</h1><div class="sub" id="rv-counts"></div></div>
    <div class="end"><button class="icon-btn" id="rv-undo" title="Undo (Ctrl+Z)" disabled>${icon('undo')}</button></div></div>
    <div class="review-wrap">
      ${rlangs.length > 1 ? `<div class="seg long" style="margin-bottom:var(--sp-3)" id="rv-langs"><button class="${!S.review.lang ? 'on' : ''}" data-l="">${tr('All languages')}</button>${rlangs.map(c => `<button class="${S.review.lang === c ? 'on' : ''}" data-l="${c}">${LANG_LABEL[c]}</button>`).join('')}</div>` : ''}
      <div class="seg long" style="margin-bottom:var(--sp-3)" id="rv-decks"><button class="${!S.review.deck ? 'on' : ''}" data-d="">All decks</button>
        ${decks.map(d => `<button class="${S.review.deck === d.id ? 'on' : ''}" data-d="${d.id}"><span class="notr">${esc(d.name)}</span> <span class="faint">${d.due + d.new || ''}</span></button>`).join('')}</div>
      <div class="seg long" style="margin-bottom:var(--sp-5)" id="rv-groups">${REVIEW_GROUPS.map(([k, l]) => `<button class="${(S.review.group || '') === k ? 'on' : ''}" data-g="${k}">${l} <span class="faint" data-gc="${k}"></span></button>`).join('')}</div>
      <div id="fmt-banner"></div>
      <div id="rv-card"></div></div></div>`;
  bindChips($('#main'), '#rv-decks button', b => { S.review.deck = b.dataset.d ? +b.dataset.d : null; nextCard(); });
  bindChips($('#main'), '#rv-groups button', b => { S.review.group = b.dataset.g || null; nextCard(); });
  const deckShow = () => $$('#rv-decks button[data-d]').forEach(b => { const d = decks.find(x => x.id === +b.dataset.d); b.hidden = !!(d && S.review.lang && d.lang !== S.review.lang); });
  bindChips($('#main'), '#rv-langs button', b => {
    S.review.lang = b.dataset.l || null;
    const d = decks.find(x => x.id === S.review.deck);
    if (d && S.review.lang && d.lang !== S.review.lang) { S.review.deck = null; $$('#rv-decks button').forEach(x => x.classList.toggle('on', !x.dataset.d)); }
    deckShow(); nextCard();
  });
  deckShow();
  formatBanner($('#fmt-banner'));
  $('#rv-undo').onclick = undo;
  nextCard();
}
async function nextCard() {
  const navAt = S.nav, r = await api('review_next', { deck_id: S.review.deck, group: S.review.group, lang: S.review.lang });
  if (navAt !== S.nav || !$('#rv-counts')) return;  // another page was opened meanwhile
  api('review_groups', { deck_id: S.review.deck, lang: S.review.lang }).then(g => Object.entries(g).forEach(([k, n]) => { const el = $(`[data-gc="${k}"]`); if (el) el.textContent = n || ''; }));
  S.review.cur = r; S.review.shown = false; S.review.pick = null; S.review.start = Date.now();
  if (!$('#rv-new')) $('#rv-counts').innerHTML = '<span class="tag accent" id="rv-new"></span> <span class="tag good" id="rv-due"></span>';
  rollIn($('#rv-new'), '{n} new', r.counts.new); rollIn($('#rv-due'), '{n} to review', r.counts.due);
  $('#rv-undo').disabled = !S.review.history.length;
  refreshBadge();
  if (!r.card) {
    $('#rv-card').innerHTML = `<div class="flash">${S.review.history.length ? doneCheck() : '<div style="font-size:54px">🎉</div>'}<div class="big-word" style="font-size:var(--fs-xl)">All done</div>
      <div class="muted">${r.counts.new_total > r.counts.new ? tr('You\'ve seen today\'s new cards. Waiting for tomorrow: {n}.').replace('{n}', r.counts.new_total) : 'Add words from a song to get more cards.'}</div>
      <div class="row" style="margin-top:var(--sp-5)"><button class="btn tonal" data-goto="library">Go to the library</button></div></div>`;
    return;
  }
  drawCard();
}
function exampleHtml(note, blank) {
  const lang = note.lang, surf = note.surface || note.lemma;
  const segHit = (note.segs || []).some(sg => (sg.w || []).some(w => w.k === note.lemma));
  if (note.segs && note.segs.length && segHit) {
    return note.segs.map(sg => {
      const hit = (sg.w || []).some(w => w.k === note.lemma);
      if (hit && blank) return `<span class="blank">${'　'.repeat(Math.min(3, Math.max(1, sg.t.length)))}</span>`;
      const inner = segHtml({ ...sg, w: null }, lang);
      return hit ? `<span class="hl">${inner}</span>` : inner;
    }).join('');
  }
  const ex = esc(note.example || '');
  if (!surf || !ex.includes(esc(surf))) return ex;
  return ex.replace(esc(surf), blank ? '<span class="blank">　　</span>' : `<span class="hl">${esc(surf)}</span>`);
}
// the word said by the device's own voice (parts/speak.js), on the back of word cards
const hearWord = note => `<button class="btn small tonal" data-say="${esc(note.form || note.lemma)}" data-say-lang="${esc(note.lang)}" style="margin:var(--sp-2) 0">${icon('speaker', 16)} Hear the word</button>`;
function drawCard() {
  const { card, note } = S.review.cur, shown = S.review.shown, lang = note.lang;
  const kind = card.kind;
  const kindLabel = S.boot.kinds[kind];
  const ruby = topOn(lang) ? '' : 'no-ruby';
  let front = '';
  const nf = newFmt(note);
  if (kind === 'recognition') front = nf ? `<div class="big-word" lang="${lang}">${esc(note.form)}</div>${typeChips(note.pos, note.form_how)}${contrLine(note.form_parts, lang)}` : `<div class="big-word" lang="${lang}">${esc(note.lemma)}</div>`;
  if (kind === 'production') front = `<div class="meaning notr">${esc(note.meaning)}</div>${nf ? typeChips(note.pos, note.form_how) : `<div class="faint">${esc(POS_LABEL[note.pos] || note.pos || '')}</div>`}`;
  if (kind === 'listening') front = `<button class="icon-btn filled" id="rv-play" style="width:84px;height:84px">${icon('speaker', 34)}</button><div class="muted" style="margin-top:var(--sp-3)">What word do you hear?</div>`;
  if (kind === 'cloze') {
    const ch = note.choices, pick = S.review.pick;
    front = `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, !shown)}</div><div class="muted" style="margin-top:var(--sp-2)">${esc(note.meaning)}</div>
      ${ch && ch.options.length > 1 ? `<div class="mcq">${ch.options.map((o, i) => {
        const st = pick == null && !shown ? '' : o === ch.answer ? 'right' : o === pick ? 'wrong' : 'dim';
        return `<button class="mcq-opt ${st}" data-opt="${i}" ${pick != null || shown ? 'disabled' : ''}><span class="kbd">${i + 1}</span><span lang="${lang}">${esc(o)}</span></button>`;
      }).join('')}</div>` : ''}`;
  }
  if (kind === 'sentence') front = `<div class="example ${ruby}" lang="${lang}" style="font-size:calc(30px * var(--scale))">${note.segs && note.segs.length ? note.segs.map(sg => segHtml({ ...sg, w: null }, lang)).join('') : esc(note.lemma)}</div>`;
  if (kind === 'scene') front = `${note.image_url ? `<img class="card-img" src="${media(note.image_url)}">` : ''}<button class="icon-btn filled" id="rv-play" style="width:64px;height:64px">${icon('speaker', 28)}</button><div class="muted" style="margin-top:var(--sp-3)">What's being said?</div>`;
  const back = note.kind === 'sentence' ? `<hr>${kind === 'scene' ? `<div class="example ${ruby}" lang="${lang}">${note.segs && note.segs.length ? note.segs.map(sg => segHtml({ ...sg, w: null }, lang)).join('') : esc(note.lemma)}</div>` : ''}
    <div class="example-ro">${esc(note.reading || '')}</div><div class="meaning notr">${esc(note.meaning || note.translation || '')}</div>
    ${kind === 'sentence' && note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:220px">` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:var(--sp-3)">${icon('speaker', 16)} Play the line</button>` : ''}` :
    nf ? `<hr>${kind === 'recognition' ? '' : `<div class="big-word" lang="${lang}" style="font-size:44px">${esc(note.form)}</div>${kind === 'production' ? '' : typeChips(note.pos, note.form_how) + contrLine(note.form_parts, lang)}`}${kind === 'production' ? contrLine(note.form_parts, lang) : ''}${dictLine(note) || `<div class="reading">${esc(note.reading || '')}</div>`}
    ${hearWord(note)}<div class="meaning notr">${esc(note.meaning)}</div>${note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:200px;margin-top:var(--sp-4)">` : ''}${note.translation && kind !== 'cloze' ? `<div class="tr notr">${esc(note.translation)}</div>` : ''}
    ${kind !== 'cloze' && note.example ? `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, false)}</div><div class="example-ro">${esc(note.example_reading || '')}</div>` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:var(--sp-3)">${icon('speaker', 16)} Play the line</button>` : ''}` :
    `<hr>${kind === 'recognition' ? '' : `<div class="big-word" lang="${lang}" style="font-size:44px">${esc(note.lemma)}</div>`}<div class="reading">${esc(note.reading || '')}</div>
    ${hearWord(note)}<div class="meaning notr">${esc(note.meaning)}</div>${note.image_url ? `<img class="card-img" src="${media(note.image_url)}" style="max-height:200px;margin-top:var(--sp-4)">` : ''}${note.translation && kind !== 'cloze' ? `<div class="tr notr">${esc(note.translation)}</div>` : ''}
    ${kind !== 'cloze' && note.example ? `<div class="example ${ruby}" lang="${lang}">${exampleHtml(note, false)}</div><div class="example-ro">${esc(note.example_reading || '')}</div>` : ''}
    ${note.audio_url ? `<button class="btn small tonal" id="rv-clip" style="margin-top:var(--sp-3)">${icon('speaker', 16)} Play the line</button>` : ''}`;
  $('#rv-card').innerHTML = `<div class="flash">
      <span class="kind tag ${card.new ? 'accent' : ''}">${card.new ? 'New · ' : ''}${esc(kindLabel)}</span>
      ${front}${shown ? back : ''}
      ${note.song_title ? `<div class="song-ref">${icon('music', 14).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-2px"')} ${esc(note.song_title)}${note.song_artist ? ' · ' + esc(note.song_artist) : ''}</div>` : ''}
    </div>
    <div class="rv-acts">${shown ? `<div class="answer-row">
      ${[[1, 'again', 'Again'], [2, 'hard', 'Hard'], [3, 'good', 'Good'], [4, 'easy', 'Easy']].map(([n, c, l]) => `<button class="btn ${c} ${S.review.pick != null && kind === 'cloze' && n === (S.review.pick === note.choices?.answer ? 3 : 1) ? 'suggest' : ''}" data-r="${n}"><span>${l}</span><small>${card.preview[n]}</small><span class="kbd">${n}</span></button>`).join('')}</div>`
      : `<div style="display:flex;justify-content:center;margin-top:var(--sp-5)"><button class="btn primary big" id="rv-show" style="min-width:280px">Show answer <span class="kbd" style="margin-left:var(--sp-2)">Space</span></button></div>`}</div>`;
  cardInSight();
  const clip = $('#clip');
  if (note.audio_url) { clip.src = media(note.audio_url); }
  $('#rv-play') && ($('#rv-play').onclick = () => clip.play());
  $('#rv-clip') && ($('#rv-clip').onclick = () => { clip.currentTime = 0; clip.play(); });
  if ((kind === 'listening' || kind === 'scene') && !shown) setTimeout(() => clip.play().catch(() => { }), 150);
  if (shown && note.audio_url && kind !== 'listening' && kind !== 'scene') { clip.currentTime = 0; clip.play().catch(() => { }); }
  $('#rv-show') && ($('#rv-show').onclick = reveal);
  $$('[data-opt]').forEach(b => b.onclick = () => pickOption(+b.dataset.opt));
  $$('[data-r]').forEach(b => b.onclick = () => rate(+b.dataset.r));
}
// the card moves up as far as it takes to read it above the answer buttons, which stay at the bottom (css/cards.css)
function cardInSight() {
  const m = $('#main'), card = $('#rv-card .flash').getBoundingClientRect(), acts = $('#rv-card .rv-acts').offsetHeight;
  const over = card.bottom + acts - (isPhone() ? $('#rail').getBoundingClientRect().top : m.getBoundingClientRect().bottom);
  if (over > 0) m.scrollTo({ top: m.scrollTop + Math.min(over, card.top - (isPhone() ? 64 : 12)), behavior: 'instant' });
}
function reveal() { S.review.shown = true; drawCard(); }
// fill-in cards: choosing one of the four words shows the answer (right in green, a wrong pick in red)
function pickOption(i) { const ch = S.review.cur?.note?.choices; if (!ch || S.review.pick != null || S.review.shown) return; S.review.pick = ch.options[i]; reveal(); }
async function rate(n) {
  const { card } = S.review.cur;
  const before = await api('card_state', { card_id: card.id });
  await api('answer', { card_id: card.id, rating: n, ms: Date.now() - S.review.start });
  S.review.history.push({ card_id: card.id, ...before });
  nextCard();
}
async function undo() {
  const h = S.review.history.pop(); if (!h) return;
  await api('undo_answer', { card_id: h.card_id, card_json: h.fsrs, due: h.due, state: h.state, reps: h.reps, first_review: h.first_review });
  toast('Answer undone.');
  nextCard();
}
document.addEventListener('keydown', e => {
  if (S.page !== 'review' || !S.review?.cur?.card || e.target.closest('input,textarea') || $('.scrim')) return;
  if (e.code === 'Space' || e.key === 'Enter') { e.preventDefault(); if (!S.review.shown) reveal(); else rate(3); }
  if (!S.review.shown && S.review.cur.card.kind === 'cloze' && S.review.cur.note.choices && ['1', '2', '3', '4'].includes(e.key)) return pickOption(+e.key - 1);
  if (S.review.shown && ['1', '2', '3', '4'].includes(e.key)) rate(+e.key);
  if (e.key === 'r') $('#clip').play();
  if (e.key === 'z' && (e.ctrlKey || e.metaKey)) undo();
});
