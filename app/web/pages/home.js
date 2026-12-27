// Home. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ HOME
async function pageHome() {
  const navAt = S.nav;
  const [st, songs] = await Promise.all([api('stats'), loadSongs()]), sum = st.summary;
  const fmax = Math.max(1, ...st.forecast.map(d => d.due)), well = st.langs.reduce((n, l) => n + l.mature, 0);
  const dayName = iso => new Date(iso + 'T12:00').toLocaleDateString(uiLocale(), { weekday: 'narrow' });
  const ready = songs.filter(s => s.status === 'ready'), mine = ready.filter(s => learnLangs().includes(s.lang));
  const recent = (mine.length ? mine : ready).slice(0, 4);
  const working = songs.filter(s => ['working', 'queued'].includes(s.status));
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page home">
    <div class="hero"><div><h1>${greeting()}</h1><div class="sub">${sum.streak ? `${icon('flame', 16).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-3px;color:var(--warn)"')} ${plural(sum.streak, 'day')} in a row. Keep it going!` : 'Learn a language one song at a time.'}</div></div></div>
    <div class="grid cols-2">
      <div class="add-card">
        <h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or clip</div>
        <div class="muted" style="margin-top:var(--sp-2)">${ADD_DESC}</div>
        <div id="home-add">${addFormHtml()}</div>
        <div class="row" style="gap:var(--sp-2);justify-content:flex-end;margin-top:var(--sp-4)"><button class="btn tonal" id="add-batch" data-tu="magnetic">${icon('paste', 18)} Batch links</button><button class="btn primary" id="add-go" data-tu="magnetic">${icon('plus', 18)} Add</button></div>
      </div>
      <div class="card rv">
        <h2>Today's review</h2>
        <div class="kpis">
          <div><div class="stat-big">${sum.due}</div><div class="stat-label">cards due</div></div>
          <div><div class="stat-big">${sum.new}</div><div class="stat-label">new cards</div></div>
          <div><div class="stat-big">${sum.words}</div><div class="stat-label">words in decks</div></div>
        </div>
        <button class="btn primary big" id="start-review" ${sum.due + sum.new ? '' : 'disabled'}>${icon('cards', 20)} ${sum.due + sum.new ? 'Start review' : 'All done for today'}</button>
        <div class="fc-h"><b>Coming up</b><span class="muted">Cards due in the next 2 weeks</span></div>
        <div class="fc">${st.forecast.map((d, i) => `<div class="${i ? '' : 'now'}"><span>${d.due || ''}</span><i style="height:${d.due / fmax * 62}%"></i><span>${dayName(d.day)}</span></div>`).join('')}</div>
        <div class="kpis sm">
          <div><div class="stat-big">${st.today.reviews}</div><div class="stat-label">reviews today</div></div>
          <div><div class="stat-big">${st.accuracy == null ? '—' : Math.round(st.accuracy * 100) + '%'}</div><div class="stat-label">answers remembered</div></div>
          <div><div class="stat-big">${well}</div><div class="stat-label">well learned</div></div>
        </div>
      </div>
    </div>
    ${working.length ? `<div class="section-title">Working on</div><div class="songs">${working.map(songTile).join('')}</div>` : ''}
    <div class="section-title">Continue</div>
    ${recent.length ? `<div class="songs">${recent.map(songTile).join('')}</div>` :
      `<div class="card empty">Your songs will show up here. Add one above to start.</div>`}
  </div>`;
  const af = bindAddForm($('#home-add'), $('#add-go'), { added: () => pageHome() });
  $('#add-batch').onclick = () => batchSheet(af.url.value, af.lang());
  $('#start-review').onclick = () => go('review');
  bindTiles();
  refreshBadge();
}
