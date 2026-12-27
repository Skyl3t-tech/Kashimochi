// Stats. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ STATS
async function pageStats() {
  const navAt = S.nav;
  const st = await api('stats');
  const max = Math.max(1, ...st.days.map(d => d.reviews));
  const fmax = Math.max(1, ...st.forecast.map(d => d.due));
  const hmax = Math.max(1, ...st.heat.map(d => d.n));
  const dayName = iso => new Date(iso + 'T12:00').toLocaleDateString(uiLocale(), { weekday: 'short' });
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page"><div class="hero"><div><h1>Progress</h1><div class="sub">Every word you learn from a song counts.</div></div></div>
    <div class="grid cols-3">
      <div class="card"><div class="stat-big" data-roll="${st.streak}"></div><div class="stat-label">${st.streak === 1 ? 'day' : 'days'} in a row · best ${st.best_streak}</div></div>
      <div class="card"><div class="stat-big" data-roll="${st.today.reviews}"></div><div class="stat-label">reviews today · ${st.today.minutes} min · ${st.reviews} in total</div></div>
      <div class="card"><div class="stat-big" ${st.accuracy == null ? '' : `data-roll="${Math.round(st.accuracy * 100)}" data-unit="%"`}>—</div><div class="stat-label">answers remembered</div></div>
    </div>
    <div class="section-title">Languages</div>
    <div class="grid cols-3">${st.langs.map(l => `<div class="card"><div class="row" style="flex-wrap:wrap;row-gap:var(--sp-2)"><h2 lang="${l.lang}" style="white-space:nowrap">${LANG_LABEL[l.lang]}</h2><span class="faint" style="white-space:nowrap">${tr(LANG_NAME[l.lang]) === LANG_LABEL[l.lang] ? '' : LANG_NAME[l.lang]}</span><span class="spacer"></span>
      <button class="btn small" data-known="${l.lang}">Known words</button></div>
      <div class="kpis" style="gap:var(--sp-2) var(--sp-4);margin-bottom:var(--sp-1);flex-wrap:wrap"><div><div class="stat-big" data-roll="${l.learning}" style="font-size:30px"></div><div class="stat-label">learning</div></div>
      <div><div class="stat-big" data-roll="${l.mature}" style="font-size:30px"></div><div class="stat-label">well learned</div></div>
      <div><div class="stat-big" data-roll="${l.known}" style="font-size:30px"></div><div class="stat-label">known</div></div>
      <div><div class="stat-big" data-roll="${l.songs}" style="font-size:30px"></div><div class="stat-label">songs</div></div></div></div>`).join('')}</div>
    <div class="grid cols-2" style="margin-top:var(--sp-4)">
      <div class="card"><h2>Last 30 days</h2><div class="muted">Reviews per day</div>
        <div class="bars">${st.days.map(d => `<div class="b ${d.reviews ? '' : 'zero'}" style="height:${(d.reviews / max) * 100}%" data-tip="${d.day}: ${d.reviews} reviews"></div>`).join('')}</div></div>
      <div class="card"><h2>Coming up</h2><div class="muted">Cards due in the next 2 weeks</div>
        <div class="bars">${st.forecast.map(d => `<div class="b ${d.due ? '' : 'zero'}" style="height:${(d.due / fmax) * 100}%" data-tip="${d.day}: ${d.due} due"></div>`).join('')}</div>
        <div class="row faint" style="font-size:var(--fs-s);margin-top:var(--sp-2)">${st.forecast.map((d, i) => `<span style="flex:1;text-align:center">${i % 2 ? '' : dayName(d.day)}</span>`).join('')}</div></div>
    </div>
    <div class="card" style="margin-top:var(--sp-4)"><h2>Study calendar</h2><div class="muted">The last 20 weeks — darker days had more reviews</div>
      <div class="heat">${st.heat.map(d => `<i style="--a:${d.n ? Math.min(1, .25 + d.n / hmax * .75) : 0}" data-tip="${d.day}: ${d.n} reviews"></i>`).join('')}</div></div>
    <div class="grid cols-2" style="margin-top:var(--sp-4)">
      <div class="card"><h2>Words per song</h2><div class="muted">Saved words, and how many are well learned</div>
        ${st.songs.length ? st.songs.map(x => `<div class="list-row click" data-song="${esc(x.song_id)}"><div class="mini-cover" style="${x.cover ? `background-image:url('${media(x.cover)}')` : ''}"></div>
          <div style="flex:1;min-width:0"><div class="ellipsis"><b>${esc(x.title)}</b> <span class="faint">${esc(x.artist || '')}</span></div>
          <div class="meter"><span style="width:${x.words ? x.mature / x.words * 100 : 0}%"></span></div></div><span class="faint mono">${x.mature}/${x.words}</span></div>`).join('') : '<div class="faint" style="margin-top:var(--sp-3)">Words you save from songs show up here.</div>'}</div>
      <div class="card"><h2>Tricky words</h2><div class="muted">Forgotten most often in the last 2 months</div>
        ${st.hard.length ? st.hard.map(h => `<div class="list-row"><b lang="${h.lang}" style="font-size:var(--fs-m)">${esc(h.lemma)}</b><span class="faint">${esc(h.reading || '')}</span>
          <span class="ellipsis" style="flex:1;min-width:0">${esc(h.meaning || '')}</span><span class="tag warn">${plural(h.misses, 'miss', 'misses')}</span></div>`).join('') : '<div class="faint" style="margin-top:var(--sp-3)">Nothing yet — nice.</div>'}</div>
    </div></div>`;
  $$('[data-roll]').forEach(e => rollIn(e, '{n}' + (e.dataset.unit || ''), +e.dataset.roll));
  $$('[data-song]').forEach(r => r.onclick = () => go('song', { id: r.dataset.song }));
  $$('[data-known]').forEach(b => b.onclick = () => knownSheet(b.dataset.known));
}
async function knownSheet(lang) {
  let status = 'known';
  const sh = sheet(`<h2>${LANG_NAME[lang]} words</h2><div class="seg" style="margin:var(--sp-3) 0" id="ks"><button class="on" data-s="known">Known</button><button data-s="ignored">Ignored</button></div><div id="kl" class="list" style="max-height:55vh;overflow-y:auto"></div>
    <div class="actions"><button class="btn" data-close>Close</button></div>`);
  const draw = async () => {
    const rows = await api('known_words', { lang, status });
    $('#kl', sh.el).innerHTML = rows.length ? rows.map(r => `<div class="list-row"><span style="font-size:var(--fs-m);font-weight:var(--fw-bold)" lang="${lang}">${esc(r.lemma)}</span><span class="spacer"></span><button class="btn small" data-k="${esc(r.lemma)}">Unmark</button></div>`).join('') : '<div class="empty">None yet.</div>';
    $$('[data-k]', sh.el).forEach(b => b.onclick = async () => { await call('set_word_status', { lang, lemmas: [b.dataset.k], status: 'new' }); draw(); });
  };
  $$('#ks button', sh.el).forEach(b => b.onclick = () => { status = b.dataset.s; $$('#ks button', sh.el).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw();
}
