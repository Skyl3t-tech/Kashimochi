// Decks. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ DECKS
async function pageDecks() {
  const navAt = S.nav;
  // loading: the page's own shape right away (ui-ux §8), so the previous page never stays on screen
  // and when it takes a moment, the decks glide in from where the shapes were
  $('#main').innerHTML = `<div class="page"><div id="dk-hero"><div class="hero"><div><h1>Decks</h1></div></div></div>
    <div class="tu-handoff" id="dk-hand"><div class="tu-skeleton grid cols-3">${[0, 1, 2].map(i => `<div class="card skel" data-slot="${i}"><i></i><i></i><i></i></div>`).join('')}</div><div class="tu-content"></div></div><div id="dk-rest"></div></div>`;
  const hand = TobiUI.handoff($('#dk-hand'));
  let decks;
  try {
    decks = (await api('decks')).filter(d => !S.decksHidden?.has(d.id));  // hidden: deleted, Undo still offered (deleteDeck)
    // Anki's status comes after: reaching it can take a moment when it's closed
  } catch (e) {
    if (navAt !== S.nav) return;
    $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Decks</h1></div></div>
      <div class="card empty-error" role="alert"><h2>${tr('Couldn’t load your decks.')}</h2>
      <div class="muted notr">${esc(e.message || String(e))}</div>
      <div class="row" style="margin-top:var(--sp-4);justify-content:center"><button class="btn primary" id="retry">${icon('sync', 18)} ${tr('Try again')}</button></div></div></div>`;
    $('#retry').onclick = pageDecks;
    return;
  }
  S.decks = decks;
  if (navAt !== S.nav) return;
  $('#dk-hero').innerHTML = `<div class="hero"><div><h1>Decks</h1><div class="sub">${plural(decks.length, 'deck')}</div></div>
    <div class="end"><button class="btn" id="imp">${icon('upload', 18)} Import .apkg</button><button class="btn primary" id="nd" data-tu="magnetic">${icon('plus', 18)} New deck</button></div></div>`;
  $('#dk-hand .tu-content').innerHTML = `${decks.length ? `<div class="grid cols-3">${decks.map((d, i) => d.deleting != null ? `<div class="card deck-del" data-slot="${i}" data-del="${d.id}">
      <div class="row"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang] || d.lang}</span></div>
      <h2 class="notr" style="margin-top:var(--sp-4)">${esc(d.name)}</h2><div class="muted">${tr('Deleting…')} <span class="mono" data-delv>${Math.round(d.deleting * 100)}%</span></div>
      <div class="meter" style="margin-top:var(--sp-4)"><span data-delbar style="width:${d.deleting * 100}%"></span></div></div>` : `<div class="card" style="cursor:pointer" data-slot="${i}" data-d="${d.id}" role="link" tabindex="0" aria-label="${esc(d.name)}">
      <div class="row"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang] || d.lang}</span><span class="spacer"></span>${d.anki_deck ? `<span class="tag accent">${icon('sync', 13)} Anki</span>` : ''}</div>
      <h2 class="notr" style="margin-top:var(--sp-4)">${esc(d.name)}</h2><div class="muted">${plural(d.notes, 'word')}</div>
      <div class="row" style="margin-top:var(--sp-4)"><span class="tag accent">${d.new} new</span><span class="tag good">${d.due} due</span><span class="spacer"></span>
      <button class="btn small primary" data-tu="magnetic" data-review="${d.id}" ${d.new + d.due ? '' : 'disabled'}>Review</button></div></div>`).join('')}</div>` :
      `<div class="card empty"><div>${tr('Your word decks will live here. Add words from a song, make a deck yourself, or import one from Anki.')}</div>
      <div class="row" style="margin-top:var(--sp-4);justify-content:center;gap:8px;flex-wrap:wrap"><button class="btn" data-imp>${icon('upload', 18)} Import .apkg</button><button class="btn primary" data-nd>${icon('plus', 18)} New deck</button></div></div>`}`;
  $('#dk-rest').innerHTML = `<div id="fmt-banner"></div>
    <div class="section-title">Anki</div>
    <div class="card" id="anki-card"><div class="row"><div><h2>${tr('Looking for Anki…')}</h2></div></div></div>`;
  hand.ready();
  $$('[data-d]').forEach(c => {
    c.onclick = e => { if (!e.target.closest('[data-review]')) go('deck', { id: +c.dataset.d }); };
    c.onkeydown = e => { if ((e.key === 'Enter' || e.key === ' ') && e.target === c) { e.preventDefault(); go('deck', { id: +c.dataset.d }); } };
    c.oncontextmenu = e => {
      const d = decks.find(x => x.id === +c.dataset.d); if (!d) return;
      e.preventDefault(); deckMenu({ x: e.clientX, y: e.clientY }, d, pageDecks);
    };
  });
  $$('[data-nd]').forEach(b => b.onclick = newDeckSheet);
  $$('[data-imp]').forEach(b => b.onclick = importApkg);
  $$('[data-review]').forEach(b => b.onclick = () => go('review', { deck: +b.dataset.review }));
  $('#nd').onclick = newDeckSheet;
  $('#imp').onclick = importApkg;
  formatBanner($('#fmt-banner'));
  ankiCard();
}
async function ankiCard() {
  const card = $('#anki-card'); if (!card) return;
  const anki = await api('anki_status').catch(() => ({ ok: false }));
  if (!card.isConnected) return;
  card.innerHTML = `<div class="row"><div><h2>${anki.ok ? 'Connected to Anki' : 'Anki isn\'t connected'}</h2>
      <div class="muted">${anki.ok ? (anki.via === 'direct' ? tr('Anki is closed: かしもち writes to its profile "{x}" directly.').replace('{x}', anki.profile) + ' ' + tr('Open a deck to sync it, or bring words you already know from Anki.') : `AnkiConnect ${anki.version}. Open a deck to sync it, or bring words you already know from Anki.`) : esc(tr(anki.error || 'To sync, open Anki with the AnkiConnect add-on (code 2055492159). Export and import of .apkg files work without it.'))}</div></div>
      <span class="spacer"></span>${anki.ok ? `<button class="btn tonal" id="from-anki">${icon('download', 18)} Bring words from Anki</button>` : `<button class="btn" id="anki-retry">${icon('sync', 18)} Check again</button>`}</div>`;
  hydrate(card);
  $('#anki-retry') && ($('#anki-retry').onclick = () => { card.innerHTML = `<div class="row"><div><h2>${tr('Looking for Anki…')}</h2></div></div>`; ankiCard(); });
  $('#from-anki') && ($('#from-anki').onclick = () => fromAnkiSheet(anki.decks));
}
function newDeckSheet() {
  let lang = S.boot.languages[0].code;
  const sh = sheet(`<div class="row"><h2>New deck</h2><span class="spacer"></span><button class="icon-btn" data-close title="${tr('Close')}" aria-label="${tr('Close')}">${icon('close', 18)}</button></div>
    <div class="stack" style="margin-top:var(--sp-4)"><div class="field"><label for="n">Name</label><input class="input" id="n" placeholder="e.g. K-pop words" aria-describedby="n-err">
    <div class="field-error" id="n-err" role="alert"></div></div>
    <div class="field"><label>Language</label>${langChips(lang, false, 'nl')}</div></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Create</button></div>`);
  bindChips(sh.el, '.nl button', b => lang = b.dataset.lang);
  const inp = $('#n', sh.el), err = $('#n-err', sh.el);
  const fail = msg => { err.textContent = tr(msg); inp.setAttribute('aria-invalid', 'true'); inp.focus(); };
  inp.oninput = () => { err.textContent = ''; inp.removeAttribute('aria-invalid'); };
  const ok = async () => {
    const name = inp.value.trim();
    if (!name) return fail('Give the deck a name.');
    if ((S.decks || []).some(d => d.name.toLowerCase() === name.toLowerCase())) return fail('There\'s already a deck with that name.');
    let r;
    try { r = await api('create_deck', { name, lang }); } catch (e) { return fail(e.message); }
    sh.close(); go('deck', { id: r.id });
  };
  $('#ok', sh.el).onclick = ok;
  inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
  inp.focus();
}
// Deleting a deck (ui-ux: Undo rather than a confirmation): it disappears at once, with Undo for 8 seconds; only then
// is it really deleted. If the app closes before that, the deck is simply still there.
function deleteDeck(d) {
  S.decksHidden = S.decksHidden || new Set(); S.decksQuiet = S.decksQuiet || new Set();
  S.decksHidden.add(d.id);
  let undone = false;
  const t = setTimeout(async () => {
    if (undone) return;
    S.decksQuiet.add(d.id);
    try { await call('delete_deck', { id: d.id }); } catch (e) { S.decksQuiet.delete(d.id); S.decksHidden.delete(d.id); if (S.page === 'decks') pageDecks(); }
    // stays hidden until the deletion is done (the deck_delete listener in settings-more.js)
  }, 8000);
  toast(tr('“{n}” is deleted.').replace('{n}', d.name), '', { label: tr('Undo'), run: () => {
    undone = true; clearTimeout(t); S.decksHidden.delete(d.id);
    if (S.page === 'decks') pageDecks(); else go('deck', { id: d.id });
  } }, 4000);
  go('decks');
}
// the deck menu (⋯ on the deck page, right-click on a deck card)
function deckMenu(anchor, d, after) {
  menu(anchor, [
    { icon: 'edit', label: 'Rename', run: async () => {
      const n = await askText(tr('Rename deck'), d.name);
      if (n && n !== d.name) { await call('update_deck', { id: d.id, name: n }); after(); }
    } },
    '-', { icon: 'trash', label: 'Delete deck', danger: true, run: () => deleteDeck(d) }]);
}
function mappingForm(model, root) {
  const roles = [['word', 'Word'], ['reading', 'Reading'], ['meaning', 'Meaning'], ['example', 'Example sentence']];
  root.innerHTML = `<div class="grid cols-2" style="margin-top:12px">${roles.map(([k, l]) => `<div class="field"><label>${l}</label><select class="input" data-role="${k}">
      <option value="">—</option>${model.fields.map((f, i) => `<option value="${i}" ${model.mapping[k] === i ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select></div>`).join('')}</div>
    <div class="hint" style="margin-top:12px">Example: ${model.sample[0] ? esc(model.sample[0].slice(0, 4).filter(Boolean).join('  ·  ')) : ''}</div>`;
  return () => Object.fromEntries($$('select[data-role]', root).map(s => [s.dataset.role, s.value === '' ? null : +s.value]));
}
function importApkg() {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = '.apkg,.colpkg';
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    toast('Reading the deck…');
    const tok = await upload(f);
    let p; try { p = await call('import_preview', { token: tok }); } catch (e) { return; }
    if (!p.models.length) return toast('This deck has no notes.', 'bad');
    let lang = p.lang || 'ko', model = p.models[0], getMap;
    const decks = await api('decks');
    const sh = sheet(`<h2>Import ${esc(p.name)}</h2><p class="muted">${plural(p.models.reduce((a, m) => a + m.count, 0), 'note')}. Pick which fields hold the word and its meaning.</p>
      ${p.models.length > 1 ? `<div class="field" style="margin-top:12px"><label>Note type</label><select class="input" id="mdl">${p.models.map((m, i) => `<option value="${i}">${esc(m.name)} (${m.count})</option>`).join('')}</select></div>` : ''}
      <div id="map"></div>
      <div class="grid cols-2" style="margin-top:var(--sp-4)"><div class="field"><label>Language</label>${langChips(lang, false, 'il')}</div>
      <div class="field"><label>Into</label><select class="input" id="tgt"><option value="">A new deck: ${esc(p.name.replace(/\.apkg$/i, ''))}</option>${decks.map(d => `<option class="notr" value="${d.id}">${esc(d.name)}</option>`).join('')}</select></div></div>
      <div class="setting" style="margin-top:6px"><div><div class="t">Mark these words as known</div><div class="d">They won't be suggested as stand-out words in songs.</div></div><div class="c"><label class="switch"><input type="checkbox" id="mk" checked><span></span></label></div></div>
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Import</button></div>`, { wide: true });
    bindChips(sh.el, '.il button', b => lang = b.dataset.lang);
    getMap = mappingForm(model, $('#map', sh.el));
    $('#mdl', sh.el) && ($('#mdl', sh.el).onchange = e => { model = p.models[+e.target.value]; getMap = mappingForm(model, $('#map', sh.el)); });
    $('#ok', sh.el).onclick = async () => {
      const tgt = $('#tgt', sh.el).value;
      const r = await call('import_commit', { token: tok, model_id: model.id, mapping: getMap(), lang, deck_id: tgt ? +tgt : null, deck_name: p.name.replace(/\.apkg$/i, ''), mark_known: $('#mk', sh.el).checked });
      sh.close(); toast(`${plural(r.added, 'word')} imported.`); go('deck', { id: r.deck_id });
    };
  };
  inp.click();
}
function fromAnkiSheet(ankiDecks) {
  let lang = 'ko', info = null, getMap, model;
  const sh = sheet(`<h2>Bring words from Anki</h2><p class="muted">Use a deck you already study in Anki, so the app knows which words you've learned.</p>
    <div class="field" style="margin-top:var(--sp-4)"><label>Anki deck</label><select class="input" id="ad"><option value="">Pick a deck</option>${ankiDecks.map(d => `<option>${esc(d)}</option>`).join('')}</select></div>
    <div id="ab"></div>`, { wide: true });
  $('#ad', sh.el).onchange = async e => {
    const deck = e.target.value; if (!deck) return;
    $('#ab', sh.el).innerHTML = '<div class="faint" style="padding:14px">Reading the deck…</div>';
    info = await call('anki_deck_fields', { deck });
    if (!info.models.length) { $('#ab', sh.el).innerHTML = '<div class="faint" style="padding:14px">This deck is empty.</div>'; return; }
    lang = info.lang || 'ko'; model = info.models[0];
    $('#ab', sh.el).innerHTML = `${info.models.length > 1 ? `<div class="field" style="margin-top:12px"><label>Note type</label><select class="input" id="mdl">${info.models.map((m, i) => `<option value="${i}">${esc(m.name)} (${m.count})</option>`).join('')}</select></div>` : ''}
      <div id="map"></div><div class="field" style="margin-top:var(--sp-4)"><label>Language</label>${langChips(lang, false, 'al')}</div>
      <div class="field" style="margin-top:var(--sp-4)"><label>What to do</label><div class="seg" id="mode"><button data-m="cards">Copy into a deck here</button><button data-m="known">Mark as known only</button></div>
        <div class="d faint" id="mode-d" style="margin-top:6px">Choose one.</div></div>
      <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok" disabled>Go</button></div>`;
    hydrate($('#ab', sh.el));
    $$('[data-close]', sh.el).forEach(b => b.onclick = sh.close);
    bindChips(sh.el, '.al button', b => lang = b.dataset.lang);
    $$('#mode button', sh.el).forEach(b => b.onclick = () => {
      $$('#mode button', sh.el).forEach(x => x.classList.toggle('on', x === b));
      $('#mode-d', sh.el).textContent = tr(b.dataset.m === 'cards' ? 'Makes a deck here with these words (and marks nothing as known).' : 'Only marks these words as known here: no deck is made.');
      $('#ok', sh.el).disabled = false;
    });
    getMap = mappingForm(model, $('#map', sh.el));
    $('#mdl', sh.el) && ($('#mdl', sh.el).onchange = ev => { model = info.models[+ev.target.value]; getMap = mappingForm(model, $('#map', sh.el)); });
    $('#ok', sh.el).onclick = async () => {
      const mode = $('#mode .on', sh.el).dataset.m;
      const r = await call('anki_import', { deck, model: model.name, mapping: getMap(), lang, mode });
      sh.close(); toast(mode === 'known' ? `${plural(r.words, 'word')} marked as known.` : `${plural(r.added, 'word')} copied.`); pageDecks();
    };
  };
}

async function pageDeck({ id }) {
  const navAt = S.nav;
  const decks = await api('decks');
  const d = decks.find(x => x.id === id);
  if (!d) return go('decks');
  const notes = await api('deck_notes', { id });
  S.deckNotes = notes; S.deckQ = S.deckQ || '';
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero">
      <button class="icon-btn" data-goto="decks" title="Back" style="align-self:center">${icon('back')}</button>
      <div><h1 class="notr">${esc(d.name)}</h1><div class="sub"><span class="tag" lang="${d.lang}">${LANG_LABEL[d.lang]}</span> ${plural(d.notes, 'word')} · ${d.new} new · ${d.due} due</div></div>
      <div class="end"><button class="btn" id="sync">${icon('sync', 18)} Sync with Anki</button><button class="btn" id="exp">${icon('download', 18)} Export .apkg</button>
      <button class="btn primary" id="rev" data-tu="magnetic" ${d.new + d.due ? '' : 'disabled'}>Review</button><button class="icon-btn" id="dmore" title="More">${icon('more')}</button></div></div>
    <div class="card"><div class="row wrap"><div><h2>Card types</h2><div class="muted">Which cards each word gets.</div></div><span class="spacer"></span>
      <div class="chips" id="kinds">${Object.entries(S.boot.kinds).filter(([k]) => S.boot.word_kinds.includes(k)).map(([k, l]) => `<button class="chip ${d.kinds.includes(k) ? 'on' : ''}" data-k="${k}">${esc(l)}</button>`).join('')}</div></div></div>
    <div class="card"><div class="row" style="margin-bottom:8px"><h2>Words</h2><span class="spacer"></span>
      <form class="tu-search" role="search" data-tu="search" data-clear="${tr('Clear the search')}"><button type="button" aria-label="${tr('Search')}" title="${tr('Search')}">${icon('search', 20)}</button><input type="search" id="dq" aria-label="${tr('Search')}" placeholder="${tr('Search')}" value="${esc(S.deckQ)}"></form></div>
      <div class="seg long" id="dgroups" style="margin:4px 0 12px">${REVIEW_GROUPS.map(([k, l]) => `<button class="${(S.deckGroup || '') === k ? 'on' : ''}" data-g="${k}">${l}</button>`).join('')}</div>
      <div id="ntable"></div></div></div>`;
  $('#rev').onclick = () => go('review', { deck: id });
  $('#exp').onclick = async () => { const r = await call('export_deck', { id }); savedFile(`Saved ${plural(r.count, 'word')} to ${r.path}`, r.path); };
  $('#sync').onclick = async () => {
    $('#sync').disabled = true; $('#sync').innerHTML = `${icon('sync', 18)} Syncing`;
    try { const r = await call('anki_sync', { id }); toast(`Synced with "${r.deck}": ${r.sent} sent, ${r.updated} updated, ${r.pulled} brought back, ${r.known} known in Anki.`); pageDeck({ id }); }
    catch (e) { $('#sync').disabled = false; $('#sync').innerHTML = `${icon('sync', 18)} Sync with Anki`; }
  };
  $('#dmore').onclick = e => deckMenu(e.currentTarget, { ...d, id }, () => pageDeck({ id }));
  $$('#kinds .chip').forEach(c => c.onclick = async () => {
    c.classList.toggle('on');
    const kinds = $$('#kinds .chip.on').map(x => x.dataset.k);
    if (!kinds.length) { c.classList.add('on'); return toast('Keep at least one card type.'); }
    await call('update_deck', { id, kinds });
  });
  $('#dq').closest('form').addEventListener('tu:search', e => { S.deckQ = e.detail.value; drawNotes(d); });
  bindChips($('#main'), '#dgroups button', b => { S.deckGroup = b.dataset.g || null; drawNotes(d); });
  drawNotes(d);
}
function strength(cards) {
  const s = Math.max(0, ...cards.filter(c => c.reps).map(c => c.stability));
  const lv = s >= 90 ? 5 : s >= 21 ? 4 : s >= 7 ? 3 : s >= 2 ? 2 : cards.some(c => c.reps) ? 1 : 0;
  return `<span class="strength" title="${cards.some(c => c.reps) ? 'Remembered for about ' + Math.round(s) + ' days' : 'Not studied yet'}">${[1, 2, 3, 4, 5].map(i => `<i class="${i <= lv ? 'on' : ''}"></i>`).join('')}</span>`;
}
const noteGroup = n => n.kind === 'sentence' ? 'sentences' : ({ noun: 'nouns', pronoun: 'nouns', name: 'nouns', verb: 'verbs', auxiliary: 'verbs', adjective: 'adjectives', 'na-adjective': 'adjectives', adverb: 'adverbs' }[posKind(n.pos)] || 'other');
// older cards (dictionary form only) -> the new format, with a look first, and Keep / Revert after
async function formatBanner(box) {
  if (!box) return;
  const st = await api('format_status').catch(() => null);
  if (!st) return;
  if (st.pending) {
    box.innerHTML = `<div class="card fmt-banner"><div style="flex:1"><b>${plural(st.pending, 'card')} updated to the new format</b>
      <div class="muted">Each card now shows the word as it is in the lyrics, its dictionary form and its type. Keep it, or go back to how they were.</div></div>
      <button class="btn" id="fmt-revert">${icon('undo', 18)} Revert</button><button class="btn primary" id="fmt-keep">${icon('check', 18)} Save</button></div>`;
    $('#fmt-revert', box).onclick = async () => { await call('format_revert'); toast('Your cards are back to how they were.'); S.page === 'review' ? pageReview() : go(S.page, S.params); };
    $('#fmt-keep', box).onclick = async () => { await call('format_keep'); box.innerHTML = ''; toast('Saved.'); };
  } else if (st.old) {
    box.innerHTML = `<div class="card fmt-banner"><div style="flex:1"><b>Update ${plural(st.old, 'card')} to the new format?</b>
      <div class="muted">Cards made before now show only the dictionary form. You can revert it if you don't like it.</div></div>
      <button class="btn tonal" id="fmt-see">See the change</button></div>`;
    $('#fmt-see', box).onclick = () => formatSheet(box);
  } else box.innerHTML = '';
}
async function formatSheet(box) {
  const ex = await api('format_preview');
  const sh = sheet(`<h2>Update your cards to the new format?</h2><p class="muted">The word as it is in the lyrics comes first, with its dictionary form and its type (noun, verb, adjective…). The type also lets you review one kind of word at a time.</p>
    <table class="table fmt-prev"><thead><tr><th>Now</th><th>New format</th></tr></thead><tbody>${ex.map(n => `<tr>
      <td><div class="word" lang="${n.lang}">${esc(n.lemma)}</div><div class="faint notr" style="font-size:13px">${esc(n.meaning)}</div></td>
      <td><div class="word" lang="${n.lang}">${esc(n.form)}</div>${n.form !== n.lemma ? `<div class="faint" style="font-size:13px"><span>Dictionary form</span> <span lang="${n.lang}">${esc(n.lemma)}</span></div>` : ''}${typeChips(n.pos, n.how)}${contrLine(n.parts, n.lang)}</td></tr>`).join('')}</tbody></table>
    <div class="faint" style="font-size:13px;margin-top:10px">Your progress on each card stays the same. After updating, you can revert it if you don't like it.</div>
    <div class="actions"><button class="btn" data-close>Not now</button><button class="btn primary" id="fmt-go">Update my cards</button></div>`, { wide: true });
  $('#fmt-go', sh.el).onclick = async () => { const r = await call('format_update'); sh.close(); toast(`${plural(r.updated, 'card')} updated.`); formatBanner(box); };
}
function drawNotes(d) {
  const q = (S.deckQ || '').toLowerCase();
  const list = S.deckNotes.filter(n => (!S.deckGroup || noteGroup(n) === S.deckGroup) && (!q || (n.lemma + (n.form || '') + n.meaning + (n.reading || '')).toLowerCase().includes(q)));
  const swipe = touchScreen();  // on a touch screen a word is swiped to the left: Edit, Delete
  $('#ntable').innerHTML = list.length ? `<div class="nt-list" role="table"><div class="nt-row nt-head" role="row">${['Word', 'Meaning', 'From', 'Strength', ''].map(h => `<span role="columnheader">${h}</span>`).join('')}</div>
    ${list.map(n => `<div class="nt-item ${swipe ? 'tu-swipe' : ''}" ${swipe ? 'data-tu="swipe"' : ''} data-n="${n.id}"><div class="nt-row ${swipe ? 'tu-swipe-row' : ''}" role="row">
      <div role="cell"><div class="word" lang="${d.lang}">${esc(newFmt(n) ? n.form : n.lemma)}</div>${newFmt(n) && n.form !== n.lemma ? `<div class="faint small" lang="${d.lang}">${esc(n.lemma)}</div>` : ''}<div class="faint small">${esc(n.reading || '')}</div>${n.kind !== 'sentence' ? typeChips(n.pos, newFmt(n) ? n.form_how : '') : ''}</div>
      <div role="cell"><textarea class="cell-edit" rows="1" data-f="meaning" aria-label="Meaning">${esc(n.meaning)}</textarea></div>
      <div role="cell" class="faint nt-from notr">${esc(n.song_title || '')}</div>
      <div role="cell">${strength(n.cards)}${n.cards.some(c => c.suspended === 1) ? ' <span class="tag">paused</span>' : ''}</div>
      <div role="cell"><button class="icon-btn" data-more="${n.id}" title="More">${icon('more', 20)}</button></div></div>
      ${swipe ? `<div class="tu-swipe-actions"><button data-ned="${n.id}">Edit</button><button class="tu-danger" data-ndel="${n.id}">Delete</button></div>` : ''}</div>`).join('')}</div>` :
    `<div class="empty">${S.deckNotes.length ? 'No words match.' : 'No words yet. Open a song and add some.'}</div>`;
  // a long meaning is shown whole, on as many lines as it needs; Enter saves it
  $$('.cell-edit').forEach(t => {
    const fit = () => { if (!CSS.supports('field-sizing', 'content')) { t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; } };
    fit(); t.oninput = fit; t.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); t.blur(); } };
  });
  $$('.cell-edit').forEach(inp => inp.onchange = async () => { const id = +inp.closest('.nt-item').dataset.n; await call('update_note', { id, [inp.dataset.f]: inp.value }); toast('Saved.'); });
  $$('[data-more]').forEach(b => b.onclick = e => {
    const n = S.deckNotes.find(x => x.id === +b.dataset.more);
    const paused = n.cards.some(c => c.suspended === 1);
    menu(e.currentTarget, [
      { icon: 'edit', label: 'Edit', run: () => editNoteSheet(n, d) },
      { icon: paused ? 'play' : 'pause', label: paused ? 'Resume' : 'Pause (skip in reviews)', run: async () => { await call('suspend_cards', { ids: n.cards.filter(c => c.suspended !== 2).map(c => c.id), on: !paused }); pageDeck({ id: d.id }); } },
      { icon: 'undo', label: 'Start over (forget progress)', run: async () => { await call('reset_cards', { note_ids: [n.id] }); pageDeck({ id: d.id }); } },
      ...(n.song_id ? [{ icon: 'music', label: 'Open the song', run: () => go('song', { id: n.song_id }) }] : []),
      '-', { icon: 'trash', label: 'Delete', danger: true, run: () => noteGoes(n, d) }]);
  });
  $$('[data-ned]').forEach(b => b.onclick = () => editNoteSheet(S.deckNotes.find(x => x.id === +b.dataset.ned), d));
  $$('[data-ndel]').forEach(b => b.onclick = () => noteGoes(S.deckNotes.find(x => x.id === +b.dataset.ndel), d));
}
async function noteGoes(n, d) {
  if (!(await confirmSheet('Delete this word?', 'Its cards and your progress on them are removed.', 'Delete', true))) return;
  await call('delete_notes', { ids: [n.id] });
  await rowGoes($(`.nt-item[data-n="${n.id}"]`)); if (S.page === 'deck') pageDeck({ id: d.id });
}
function editNoteSheet(n, d) {
  const f = [['lemma', 'Word'], ['reading', 'Reading'], ['meaning', 'Meaning'], ['pos', 'Part of speech'], ['example', 'Example (lyric line)'], ['example_reading', 'Example reading']];
  const sh = sheet(`<h2>Edit word</h2><div class="stack" style="margin-top:var(--sp-4)">${f.map(([k, l]) => `<div class="field"><label>${l}</label><input class="input" data-f="${k}" value="${esc(n[k] || '')}" ${['lemma', 'example'].includes(k) ? `lang="${d.lang}"` : ''}></div>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
  $('#ok', sh.el).onclick = async () => { const v = Object.fromEntries($$('[data-f]', sh.el).map(i => [i.dataset.f, i.value])); await call('update_note', { id: n.id, ...v }); sh.close(); pageDeck({ id: d.id }); };
}
