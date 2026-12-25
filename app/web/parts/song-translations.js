// The song page's translations: the Translate button, the chip that picks the ones shown, swapping them in place. Part of the window's scripts (index.html loads them in order; they share one global scope).
// Translations: "Translate" makes them (one or several languages at once, with a service set up here);
// the chip next to it picks the ones shown under the lyrics, two at most
const trLangName = (d, id) => { const a = (d.tr_available || []).find(x => x.id === id); return !a ? '' : a.id === 'subs' ? tr('Subtitles') : (UI_LANGS.find(([c]) => c === a.lang) || [, a.lang])[1]; };
// the shown translations swapped in each lyric line as it is: nothing else redrawn or scrolled (V, 19 Dec)
function trInPlace() {
  const by = Object.fromEntries(S.song.lines.map(l => [l.idx, l]));
  const add = (box, before, t, cls, tag = 'span') => { if (!t) return; const x = document.createElement(tag); x.className = cls; x.textContent = t; box.insertBefore(x, before || null); };
  $$('#lyrics .line').forEach(el => {  // Study
    $$('.ltr', el).forEach(x => x.remove());
    const l = by[el.dataset.idx]; if (!l) return;
    const at = $('.ro', el); add(el, at, l.tr, 'ltr'); add(el, at, l.tr2, 'ltr tr2');
  });
  const showTr = lk('show_translation');
  $$('#vlines .vline').forEach(el => {  // the Video view's list of lines
    $$('.vtr', el).forEach(x => x.remove());
    const l = by[el.dataset.idx], box = $('.vtext', el)?.parentNode; if (!l || !box || !showTr) return;
    add(box, null, l.tr, 'vtr', 'div'); add(box, null, l.tr2, 'vtr tr2', 'div');
  });
  if (!$('#vsub')) return;  // the subtitle under the video, drawn again on its own
  if (S.song.karaoke_view) { const { a, timed } = karaokeAt(songClock().currentTime); drawKaraokeSub(a, timed); } else drawVideoSub(S.vid?.shown ?? -1);
}
function trChip(data) {
  const shown = (data.tr_shown || []).map(c => trLangName(data, c)).filter(Boolean);
  return `<button class="chip" id="tr-btn">${icon('translate', 15)} ${tr('Translate')}</button>` +
    ((data.tr_available || []).length ? `<button class="chip ${shown.length ? 'on' : ''}" id="tr-show" aria-haspopup="menu" title="${tr('Pick the translations shown under the lyrics (two at most)')}">${icon('eye', 15)} <span class="notr">${esc(shown.join(' · ') || tr('Hidden'))}</span>` +
      `${data.tr_available.length > 1 ? ` <span class="faint">· ${data.tr_available.length} ${tr('translations')}</span>` : ''} <span style="display:inline-flex;transform:rotate(90deg)">${icon('chevron', 13)}</span></button>` : '');  // (V, 19 Dec: show plainly there's a choice)
}
function bindTrChip(data) {
  const b = $('#tr-btn'); if (!b) return;
  b.onclick = () => translateSheet(data);
  const sh = $('#tr-show');
  if (sh) sh.onclick = e => {
    const cur = data.tr_shown || [];
    const set = async list => {
      const fresh = await call('set_shown', { id: data.song.id, choices: list });
      if (list.length && !lk('show_translation', 'study')) S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: true }, 'study') });
      if (S.page !== 'song' || S.song?.song?.id !== fresh.song.id || !($('#lyrics') || $('#vlines')) || !$('#tr-btn')) return pageSong({ id: fresh.song.id });
      // (V, 19 Dec) only the lyrics and these chips are drawn again, so the page doesn't move
      Object.assign(S.song, { lines: fresh.lines, tr_shown: fresh.tr_shown, tr_available: fresh.tr_available, translation: fresh.translation }); trInPlace();
      const vt = $('#v-tr'); if (vt) { vt.disabled = !fresh.translation; vt.classList.toggle('on', !!fresh.translation && lk('show_translation')); }
      $('#tr-show')?.remove(); $('#tr-btn').outerHTML = trChip(S.song); bindTrChip(S.song);
    };
    menu(e.currentTarget, [
      ...data.tr_available.map(a => ({ label: (cur.includes(a.id) ? '✓ ' : '') + `${trLangName(data, a.id)} (${a.id === 'subs' ? a.label : a.label.split(' → ')[0]})`,
        run: () => set(cur.includes(a.id) ? cur.filter(x => x !== a.id) : [...cur, a.id].slice(-2)) })),
    ]);  // (V, 19 Dec: no "Hide the translations" here: unticking does it)
  };
}
function translateSheet(data) {
  const provs = data.tr_providers || [], have = new Set((data.tr_available || []).map(a => a.lang));
  const langs = data.tr_langs || [];
  const pick = new Set([langs.some(l => l.code === data.tr_base) ? data.tr_base : (langs[0] || {}).code].filter(Boolean));
  let prov = provs[0]?.id;
  const sh = sheet(`<h2>${tr('Translate')}</h2>
    ${provs.length ? `<p class="muted">${tr('Into the languages you pick: each line is translated once and kept.')}</p>
      ${provs.length > 1 ? `<div class="seg" id="tr-prov" style="margin-top:12px">${provs.map((p, i) => `<button data-p="${p.id}" class="${i ? '' : 'on'}">${tr(p.label)}</button>`).join('')}</div>` : `<div class="faint" style="margin-top:8px">${tr('With')} ${tr(provs[0].label)}</div>`}
      <div class="tr-langs" id="tr-langs">${langs.map(l => `<button class="tr-lang ${pick.has(l.code) ? 'on' : ''}" data-l="${l.code}"><span class="check">${icon('check', 14)}</span><span class="notr">${esc(l.native)}</span>${have.has(l.code) ? `<span class="tag good">${tr('Translated')}</span>` : ''}</button>`).join('')}</div>
      <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="tr-go">${icon('translate', 18)} ${tr('Translate')}</button></div>` :
      `<p class="muted">${tr('No translation service is set up yet: the local AI, DeepL or Microsoft.')}</p>
      <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="tr-set">${icon('settings', 18)} ${tr('Settings › Translations')}</button></div>`}`);
  $$('[data-close]', sh.el).forEach(x => x.onclick = sh.close);
  if (!provs.length) { $('#tr-set', sh.el).onclick = () => { sh.close(); go('settings'); }; return; }
  $$('#tr-prov button', sh.el).forEach(x => x.onclick = () => { prov = x.dataset.p; $$('#tr-prov button', sh.el).forEach(y => y.classList.toggle('on', y === x)); });
  $$('.tr-lang', sh.el).forEach(x => x.onclick = () => { const c = x.dataset.l; pick.has(c) ? pick.delete(c) : pick.add(c); x.classList.toggle('on', pick.has(c)); $('#tr-go', sh.el).disabled = !pick.size; });
  $('#tr-go', sh.el).onclick = async () => {
    const list = langs.map(l => l.code).filter(c => pick.has(c));
    sh.close();
    toast(prov === 'llm' ? tr('The local AI is translating. This can take a minute…') : prov === 'builtin' ? tr('Translating in the background. The lyrics update when it\'s done.') : tr('Translating…'), '', null, 9000);
    const fresh = await call('translate_song', { id: data.song.id, langs: list, provider: prov });
    if (!lk('show_translation', 'study')) S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: true }, 'study') });
    if (fresh.mt_queued) return;
    pageSong({ id: fresh.song.id });
  };
}
