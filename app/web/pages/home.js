// Home. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ HOME
async function pageHome() {
  const navAt = S.nav;
  const [sum, songs] = await Promise.all([api('summary'), loadSongs()]);
  const ready = songs.filter(s => s.status === 'ready'), mine = ready.filter(s => learnLangs().includes(s.lang));
  const recent = (mine.length ? mine : ready).slice(0, 4);
  const working = songs.filter(s => ['working', 'queued'].includes(s.status));
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>${greeting()}</h1><div class="sub">${sum.streak ? `${icon('flame', 16).replace('class="ic"', 'class="ic" style="display:inline;vertical-align:-3px;color:var(--warn)"')} ${plural(sum.streak, 'day')} in a row. Keep it going!` : 'Learn a language one song at a time.'}</div></div></div>
    <div class="grid cols-2">
      <div class="add-card">
        <h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or clip</div>
        <div class="muted" style="margin-top:var(--sp-2)">${ADD_DESC}</div>
        <div id="home-add">${addFormHtml()}</div>
        <div class="row" style="gap:var(--sp-2);justify-content:flex-end;margin-top:var(--sp-4)"><button class="btn tonal" id="add-batch" data-tu="magnetic">${icon('paste', 18)} Batch links</button><button class="btn primary" id="add-go" data-tu="magnetic">${icon('plus', 18)} Add</button></div>
      </div>
      <div class="card">
        <h2>Today's review</h2>
        <div class="kpis">
          <div><div class="stat-big">${sum.due}</div><div class="stat-label">cards due</div></div>
          <div><div class="stat-big">${sum.new}</div><div class="stat-label">new cards</div></div>
          <div><div class="stat-big">${sum.words}</div><div class="stat-label">words in decks</div></div>
        </div>
        <button class="btn primary big" id="start-review" ${sum.due + sum.new ? '' : 'disabled'}>${icon('cards', 20)} ${sum.due + sum.new ? 'Start review' : 'All done for today'}</button>
      </div>
    </div>
    ${working.length ? `<div class="section-title">Working on</div><div class="songs">${working.map(songTile).join('')}</div>` : ''}
    <div class="section-title">Continue</div>
    ${recent.length ? `<div class="songs">${recent.map(songTile).join('')}</div>` :
      `<div class="card empty"><div class="big">🎧</div>Your songs will show up here. Add one above to start.</div>`}
  </div>`;
  const af = bindAddForm($('#home-add'), $('#add-go'), { added: () => pageHome() });
  $('#add-batch').onclick = () => batchSheet(af.url.value, af.lang());
  $('#start-review').onclick = () => go('review');
  bindTiles();
  refreshBadge();
}
