// KM component gallery: the shared pieces of the interface (buttons, inputs, chips, tags, rows, cards, progress,
// sheets, menus, toasts, empty and busy states) in their states, with the flavour, light/dark and roundness
// switchable at the top. Uses the app's own stylesheet and design tokens, and no data: it's a page for looking.
(function () {
  const q = new URLSearchParams(location.search);
  const root = document.documentElement;
  const state = { palette: q.get('palette') || 'tobiume', theme: q.get('theme') || 'light', round: q.get('round') || '1.2' };
  const apply = () => {
    root.dataset.palette = state.palette; root.dataset.theme = state.theme;
    root.style.setProperty('--round', state.round);
  };
  const card = (title, body, cap = '') => `<div class="card"><h2>${title}</h2>${body}${cap ? `<div class="gal-cap">${cap}</div>` : ''}</div>`;
  const row = html => `<div class="gal-row">${html}</div>`;
  const sw = on => `<label class="switch"><input type="checkbox" ${on ? 'checked' : ''}><span></span></label>`;
  const VARS = ['accent', 'accent-2', 'accent-ink', 'on-accent', 'bg', 'surface', 'surface-2', 'surface-3', 'text', 'text-2', 'text-3', 'line',
    'good', 'good-2', 'warn', 'warn-2', 'bad', 'bad-2'];
  function draw() {
    apply();
    document.getElementById('gal').innerHTML = `
    <div class="gal-bar">
      <b style="font-size:18px">Component gallery</b><span class="spacer"></span>
      <div class="seg" id="g-pal">${PALETTES.map(([k, l]) => `<button data-v="${k}" class="${state.palette === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <div class="seg" id="g-theme">${['light', 'dark'].map(t => `<button data-v="${t}" class="${state.theme === t ? 'on' : ''}">${t === 'dark' ? 'Kurogoma (dark)' : 'Light'}</button>`).join('')}</div>
      <div class="seg" id="g-round">${[['0.6', 'Less round'], ['1.2', 'Round'], ['1.8', 'Rounder']].map(([v, l]) => `<button data-v="${v}" class="${state.round === v ? 'on' : ''}">${l}</button>`).join('')}</div>
    </div>
    <div class="gal-grid">
      ${card('Colours (semantic tokens)', `<div class="gal-swatches">${VARS.map(v => `<div class="gal-sw"><i style="background:var(--${v})"></i><div>--${v}</div></div>`).join('')}</div>`,
        'From tokens/tokens.json. Components only use these names.')}
      ${card('Buttons', row(`<button class="btn primary">${icon('plus', 18)} Primary</button><button class="btn tonal">Tonal</button><button class="btn">Secondary</button><button class="btn danger">${icon('trash', 18)} Danger</button>`)
        + row(`<button class="btn primary small">Small</button><button class="btn primary big">Big</button><button class="btn primary" disabled>Disabled</button><button class="btn tonal" disabled>Disabled</button>`),
        'One primary action per screen. Disabled: 45% opacity, no pointer.')}
      ${card('Icon buttons', row(['play', 'pause', 'replay', 'mic', 'translate', 'eye', 'settings', 'more', 'close'].map(n => `<button class="icon-btn" title="${n}">${icon(n)}</button>`).join('')
        + `<button class="icon-btn on" title="on">${icon('subtitles')}</button><button class="icon-btn" disabled>${icon('trash')}</button>`), 'The last two: on, disabled.')}
      ${card('Chips and segmented control', row(`<button class="chip">Chip</button><button class="chip on">Chip on</button><button class="chip">${icon('translate', 15)} With icon</button>`)
        + row(`<div class="seg"><button class="on">Lines</button><button>Stand-out words</button><button>Meaning</button></div>`))}
      ${card('Tags', row(`<span class="tag">Plain</span><span class="tag accent">Accent</span><span class="tag good">Good</span><span class="tag warn">Warning</span><span class="tag bad">Bad</span>`))}
      ${card('Inputs', `<div class="stack" style="gap:12px">
          <div class="field"><label>Text field</label><input class="input" placeholder="https://…"></div>
          <div class="field"><label>With a value</label><input class="input" value="밤하늘 편지"></div>
          <div class="field"><label>Select</label><select class="input"><option>Korean</option><option>Japanese</option></select></div>
          <div class="field"><label>Disabled</label><input class="input" value="Can't change this" disabled></div></div>`)}
      ${card('Toggles, checks and slider', `
          <div class="setting"><div><div class="t">Setting on</div><div class="d">With a description under it</div></div><div class="c">${sw(true)}</div></div>
          <div class="setting"><div><div class="t">Setting off</div><div class="d">The switch is the control</div></div><div class="c">${sw(false)}</div></div>
          ${row(`<button class="check on">${icon('check', 15)}</button><button class="check">${icon('check', 15)}</button><span class="muted">Tick boxes (word lists)</span>`)}
          ${row(`<input type="range" min="0" max="100" value="60" style="--fill:60%;flex:1"><span class="mono">60%</span>`)}`)}
      ${card('Progress and busy', `<div class="stack" style="gap:12px">
          <div class="progress"><div style="width:42%"></div></div>
          <div class="progress indet"><div></div></div>
          <div class="row muted" style="gap:10px"><span class="spin"></span>Inline busy line</div>
          <div class="busy-note gal-static">${'<span class="spin"></span>'}Floating busy note (bottom of the window)</div></div>`, 'Determinate, indeterminate, inline busy, floating busy note.')}
      ${card('Rows', `<div class="list"><div class="list-row click"><div style="flex:1"><b>List row</b><div class="faint">Clickable, with a secondary line</div></div><span class="tag good">Ready</span></div>
          <div class="list-row"><div style="flex:1"><b>Second row</b><div class="faint">Separated by a line</div></div><button class="icon-btn">${icon('more')}</button></div></div>
          <div class="word-list"><div class="word-row"><button class="check on">${icon('check', 15)}</button><div style="min-width:0"><div class="w" lang="ko">기다릴게 <span class="w-dict">기다리다</span> <span class="w-kind">Verb</span></div><div class="g">to wait</div></div><span class="n">×2</span></div></div>`)}
      ${card('Processing (jobs)', `<div class="proc-row"><div class="proc-cover">${icon('music', 18)}</div><div style="flex:1;min-width:0"><b>Song title</b><div class="faint step">Transcribing…</div><div class="progress"><div style="width:42%"></div></div></div><button class="icon-btn">${icon('close', 18)}</button></div>`)}
      ${card('Empty state', `<div class="empty" style="padding:24px 10px"><div class="big">🎵</div>No songs yet. Add one with its link.</div>`)}
      ${card('Status bar', `<div class="status-bar" style="margin:0"><div class="row"><b class="step">Downloading…</b><span class="spacer"></span><button class="btn small">Stop</button></div><div class="progress" style="margin-top:10px"><div style="width:30%"></div></div></div>`)}
      ${card('Menu', `<div class="menu gal-static"><button>${icon('edit', 18)} Rename</button><button>${icon('eye', 18)} Review the song</button><hr><button class="danger">${icon('trash', 18)} Delete song</button></div>`)}
      ${card('Toasts', `<div class="stack" style="gap:10px;align-items:flex-start"><div class="toast gal-static">Translating… <button>Undo</button></div><div class="toast bad gal-static">Couldn't download the song.</div></div>`)}
      ${card('Sheet (dialog)', `<div class="sheet gal-static" style="width:100%;max-height:none;box-shadow:none;border:1px solid var(--line)"><h2>Delete this song?</h2><p class="muted">The video, sound and lyrics are removed. Cards you made from it stay in your decks.</p><div class="actions"><button class="btn">Cancel</button><button class="btn danger">Delete</button></div></div>`)}
      ${card('Type', `<div class="hero" style="padding:0;min-height:0"><div><h1 style="font-size:30px">Page title</h1><div class="sub">Subtitle under it</div></div></div><div class="section-title" style="margin:14px 0 6px">Section title</div><p>Body text, with <span class="muted">muted</span> and <span class="faint">faint</span> text.</p><p lang="ja" style="font-size:20px">春の駅で君を待っていた</p><p lang="ko" style="font-size:20px">오늘 밤 하늘에 별이 빛나요</p><p lang="zh" style="font-size:20px">月光照亮回家的小路</p>`)}
    </div>`;
    const bind = (id, key) => document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => { state[key] = b.dataset.v; history.replaceState(null, '', '?' + new URLSearchParams(state)); draw(); });
    bind('g-pal', 'palette'); bind('g-theme', 'theme'); bind('g-round', 'round');
  }
  draw();
})();
