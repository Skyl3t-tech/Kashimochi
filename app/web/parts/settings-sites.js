// Settings: lyrics sites, clean vocals. Part of the window's scripts (index.html loads them in order; they share one global scope).
// (V, 25 Dec) Lyrics sites and "From a lyrics page" are off: many of those sites ask for a captcha, which needs a person.
// Everything behind them is kept: true brings back the Settings section, the two tabs of the lyrics window and the
// button on a song without lyrics.
const LYRICS_SITES = false;
// ---------- lyrics sites (settings) ----------
async function drawSites() {
  const box = $('#sites'); if (!box) return;
  const sites = await api('lyric_sites');
  box.innerHTML = sites.map((x, i) => `<div class="setting"><div style="min-width:0"><div class="t">${esc(x.name)} <span class="faint">${x.langs.map(l => LANG_LABEL[l]).join(' · ')}</span></div><div class="d ellipsis">${esc(x.search)}</div></div>
    <div class="c"><button class="icon-btn" data-edit="${i}" title="Edit">${icon('edit', 18)}</button><button class="icon-btn" data-del="${i}" title="Remove">${icon('trash', 18)}</button><label class="switch"><input type="checkbox" data-on="${i}" ${x.on ? 'checked' : ''}><span></span></label></div></div>`).join('') || '<div class="faint">No sites.</div>';
  const save = async list => { await call('save_lyric_sites', { sites: list }); drawSites(); };
  $$('[data-on]', box).forEach(c => c.onchange = () => { sites[+c.dataset.on].on = c.checked; save(sites); });
  $$('[data-del]', box).forEach(b => b.onclick = () => { sites.splice(+b.dataset.del, 1); save(sites); });
  $$('[data-edit]', box).forEach(b => b.onclick = () => siteSheet(sites, +b.dataset.edit));
}
async function siteSheet(sites, i) {
  sites = sites || await api('lyric_sites');
  const x = i != null ? sites[i] : { name: '', langs: S.boot.languages.map(l => l.code), search: '', on: true };
  const sh = sheet(`<h2>${i != null ? 'Edit' : 'Add'} a lyrics site</h2>
    <p class="muted">On the site, search for any song. Copy the address of the results page, paste it here, and type the words you searched — the app works out the rest.</p>
    <div class="stack" style="margin-top:var(--sp-4)">
      <div class="row"><input class="input" id="ex" placeholder="Address of the results page"><input class="input" id="exw" placeholder="Words you searched" style="width:220px"><button class="btn tonal" id="exgo">Work it out</button></div>
      <div class="field"><label>Search address ({q} = title and artist, {title}, {artist})</label><input class="input" id="srch" value="${esc(x.search)}" placeholder="https://site/search?q={q}"></div>
      <div class="field"><label>Name</label><input class="input" id="nm" value="${esc(x.name)}"></div>
      <div class="field"><label>Languages</label><div class="chips" id="lg">${S.boot.languages.map(l => `<button class="chip ${x.langs.includes(l.code) ? 'on' : ''}" data-l="${l.code}">${LANG_LABEL[l.code]}</button>`).join('')}</div></div>
    </div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ssave">Save</button></div>`);
  $$('#lg .chip', sh.el).forEach(b => b.onclick = () => b.classList.toggle('on'));
  $('#exgo', sh.el).onclick = async () => { const r = await call('site_template', { url: $('#ex', sh.el).value, words: $('#exw', sh.el).value }); if (r) { $('#srch', sh.el).value = r.search; if (!$('#nm', sh.el).value) $('#nm', sh.el).value = r.name; } };
  $('#ssave', sh.el).onclick = async () => {
    const y = { name: $('#nm', sh.el).value.trim(), search: $('#srch', sh.el).value.trim(), langs: $$('#lg .chip.on', sh.el).map(b => b.dataset.l), on: x.on };
    const list = [...sites]; if (i != null) list[i] = y; else list.push(y);
    if (await call('save_lyric_sites', { sites: list })) { sh.close(); drawSites(); }
  };
}

// a small Markdown reader for the credits: headings, tables, links, paragraphs
function mdLite(src) {
  const inline = t => esc(t).replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, (_, a, u) => `<a href="#" data-url="${u}">${a}</a>`).replace(/`([^`]+)`/g, '<code>$1</code>');
  const out = []; let table = null;
  for (const line of (src || '').split('\n')) {
    if (/^\|/.test(line)) {
      const cells = line.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      if (cells.every(c => /^-+$/.test(c))) continue;
      if (!table) { table = []; out.push(table); }
      table.push(cells); continue;
    }
    table = null;
    const h = line.match(/^(#{1,3}) (.*)/);
    if (h) out.push(`<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`);
    else if (/^\s*[-*] /.test(line)) out.push(`<p class="md-li">• ${inline(line.replace(/^\s*[-*] /, '').replace(/\*\*/g, ''))}</p>`);
    else if (line.trim()) out.push(`<p>${inline(line.replace(/\*\*/g, ''))}</p>`);
  }
  const html = out.map(x => Array.isArray(x) ? `<table class="tbl">${x.map((r, i) => `<tr>${r.map(c => i ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join('')}</tr>`).join('')}</table>` : x).join('');
  setTimeout(() => $$('.md a[data-url]').forEach(a => a.onclick = e => { e.preventDefault(); api('open_url', { url: a.dataset.url }); }), 0);
  return html;
}

function addLabel() { return `<span class="two-line"><span>Add a song</span><small>or clip</small></span>`; }

// karaoke sync: one song's lyrics earlier or later. The arrows nudge it; its value opens the rest: bigger steps, and
// "press the line you hear", which moves any distance at once
const syncText = v => `${v > 0 ? '+' : ''}${(v || 0).toFixed(1)}s`;
function syncCtl(short) {
  if (!S.song?.karaoke_view) return '';
  return `<span class="sync-ctl" title="Karaoke timing: earlier or later for this song">${short ? '' : `<span class="faint" style="font-size:12px;padding-left:var(--sp-3)">Karaoke sync</span>`}<button class="icon-btn" data-sync="-0.1" title="Earlier">‹</button><button class="mono sync-v" data-sync-more title="${tr('Move the lyrics further')}">${syncText(S.song?.song?.sync)}</button><button class="icon-btn" data-sync="0.1" title="Later">›</button></span>`;
}
let syncT;
function setSync(v) {  // shown at once, saved when the presses stop
  const s = S.song.song;
  s.sync = Math.round(Math.max(-300, Math.min(300, v)) * 100) / 100;
  $$('.sync-v').forEach(x => { x.textContent = syncText(s.sync); });
  if (S.page === 'sing') { if (S.sing) S.sing.song = null; singLyrics(true); }
  clearTimeout(syncT);
  syncT = setTimeout(() => call('set_sync', { id: s.id, sync: s.sync }), 250);
}
function bindSync() {
  $$('[data-sync]').forEach(b => { b.onclick = () => setSync((S.song.song.sync || 0) + +b.dataset.sync); });
  $$('[data-sync-more]').forEach(b => { b.onclick = syncSheet; });
}
function syncSheet() {
  const lines = S.song.lines.filter(l => l.start != null), steps = [-10, -1, -0.1, 0.1, 1, 10], id = S.song.song.id;
  const sh = sheet(`<h2>${tr('Karaoke sync')}</h2><p class="muted">${tr('Press the line you hear right now, and the whole song’s lyrics move to it.')}</p>
    <div class="row" style="gap:var(--sp-2);margin:var(--sp-3) 0"><button class="icon-btn filled" data-pp title="Play or pause">${icon(player().paused ? 'play' : 'pause', 22)}</button><b class="mono sync-v">${syncText(S.song.song.sync)}</b><span class="spacer"></span><button class="btn small" data-zero>${tr('Back to 0')}</button></div>
    <div class="sync-steps">${steps.map(n => `<button class="btn small tonal mono" data-by="${n}">${n > 0 ? '+' : '−'}${Math.abs(n)}s</button>`).join('')}</div>
    <div class="sync-lines" lang="${S.song.song.lang}">${lines.map((l, i) => `<button data-i="${i}">${esc(l.text)}</button>`).join('')}</div>
    <div class="actions"><button class="btn primary" data-close>Done</button></div>`);
  const list = $('.sync-lines', sh.el), rows = $$('button', list);
  const mark = follow => {  // the line the lyrics are at now
    if (S.song?.song?.id !== id) return sh.close();  // (the queue moved on to the next song)
    const t = player().currentTime - (S.song.song.sync || 0), at = lines.filter(l => l.start <= t).length - 1;  // (findLastIndex isn't on macOS 12.0 to 12.2)
    rows.forEach((b, i) => b.classList.toggle('on', i === at));
    if (follow && at > 0) list.scrollTop = rows[at].offsetTop - list.offsetTop - 60;
  };
  $('[data-pp]', sh.el).onclick = async e => {
    const b = e.currentTarget, p = player();
    if (p.paused) await p.play().catch(() => { }); else p.pause();
    b.innerHTML = icon(p.paused ? 'play' : 'pause', 22);
  };
  $('[data-zero]', sh.el).onclick = () => { setSync(0); mark(true); };
  $$('[data-by]', sh.el).forEach(b => { b.onclick = () => { setSync((S.song.song.sync || 0) + +b.dataset.by); mark(true); }; });
  rows.forEach(b => { b.onclick = () => { setSync(player().currentTime - lines[+b.dataset.i].start - 0.2); mark(); }; });  // (a finger comes a moment after the ear)
  mark(true);
  const timer = setInterval(() => { if (sh.el.isConnected) mark(); else clearInterval(timer); }, 250);
}
S.listeners.timing = [m => { if (S.page === 'song' && S.song?.song?.id === m.id) api('song', { id: m.id }).then(d => { if (S.song?.song?.id !== m.id) return; S.song.song.sync = d.song.sync; $$('.sync-v').forEach(x => { x.textContent = syncText(d.song.sync); }); d.lines.forEach((l, i) => { if (S.song.lines[i]) Object.assign(S.song.lines[i], { kt: l.kt, kt_guess: l.kt_guess, start: l.start, end: l.end }); }); (window.drawLyrics && $('#lyrics')) ? (drawLyrics(), highlightNow(true)) : (window.drawVideoPane && (drawVideoPane(), highlightVideoLine(true))); }); }];

// while an edit is being saved: says so, with a countdown based on how long the last one took
function busyNote() {
  const t0 = Date.now(), guess = Math.max(1500, +localStorage.getItem('lyricards-edit-ms') || 3000);
  const el = document.createElement('div');
  el.className = 'busy-note';
  document.body.appendChild(el);
  const draw = () => {
    const left = Math.ceil((guess - (Date.now() - t0)) / 1000);
    el.innerHTML = `<span class="spin"></span><span>${tr('Adding your edit. The song will be ready to play again')} <b class="mono">${left > 0 ? tr('in about {n} s').replace('{n}', left) : tr('in a moment…')}</b></span>`;
  };
  draw();
  const timer = setInterval(draw, 250);
  return () => { clearInterval(timer); el.remove(); try { localStorage.setItem('lyricards-edit-ms', Math.round(0.5 * guess + 0.5 * (Date.now() - t0))); } catch {} };
}

// ---------- clean vocals (settings and welcome tour) ----------
async function drawVocals() {
  const box = $('#voc-c'); if (!box) return;
  const v = await api('vocals_status'), mb = Math.round(v.size / 1048576);
  box.innerHTML = !v.have ? `<button class="btn tonal" id="voc-dl" ${v.busy ? 'disabled' : ''}>${icon('download', 18)} Download the model (${mb} MB)</button>`
    : `${S.boot.gpu.ready && !v.gpu ? `<button class="btn small" id="voc-gpu" title="Lets clean vocals use the graphics card">${icon('chip', 16)} Graphics card support</button>` : ''}<label class="switch"><input type="checkbox" id="voc-on" ${v.on ? 'checked' : ''}><span></span></label>`;
  if ($('#voc-dl')) $('#voc-dl').onclick = () => { api('download_vocal_model'); $('#voc-dl').disabled = true; $('#voc-step').textContent = tr('Starting…'); };
  if ($('#voc-on')) $('#voc-on').onchange = e => api('settings_update', { values: { clean_vocals: e.target.checked } }).then(x => S.boot.settings = x);
  if ($('#voc-gpu')) $('#voc-gpu').onclick = async () => { await call('install_gpu'); $('#voc-gpu').disabled = true; $('#gpu-step').textContent = tr('Starting…'); };
}
S.listeners.vocals = [m => {
  if (S.vocKaraoke) {  // the model downloaded for a karaoke version: carry on with it (Clean vocals stays as it was)
    const id = S.vocKaraoke;
    if (m.done) { S.vocKaraoke = null; if (id !== '-') call('make_karaoke', { id }); (S.karaWait || []).forEach(x => call('make_karaoke', { id: x })); S.karaWait = []; return; }
    if (m.error) { S.vocKaraoke = null; S.karaWait = []; const b = $('#kara-box'); if (b) b.innerHTML = ''; toast(m.step, 'bad'); return; }
    const e = $('#kara-eta'), f = $('#kara-fill'); if (f) f.style.width = Math.round((m.progress || 0) * 100) + '%';
    if (e) e.textContent = `${tr('Downloading the voice model…')} ${Math.round((m.progress || 0) * 100)}%${m.eta > 0 ? ' · ' + tr(etaWords(m.eta)) : ''}`;
    return;
  }
  $$('#voc-step, #wvoc-step').forEach(el => el.textContent = m.done || m.error ? m.step : `${Math.round((m.progress || 0) * 100)}% · ${m.step}${m.eta > 0 ? ' · ' + etaWords(m.eta) : ''}`);
  if (m.done) { api('settings_update', { values: { clean_vocals: true } }).then(x => { S.boot.settings = x; drawVocals(); }); toast(m.step); }
  if (m.error) { toast(m.step, 'bad'); drawVocals(); }
}];
