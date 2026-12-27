// On a song's page: lyrics sources, the word sheet, adding cards. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------- lyrics sources ----------
function lyricsSheet(tab = 'paste') {
  const s = S.song.song, id = s.id;
  const sh = sheet(`<h2>Lyrics</h2><p class="muted">${tr(S.song.lines.length ? 'If the transcription isn’t right, fix it here, paste the lyrics, or take synced ones from LRCLIB. They’re timed to the song automatically.' : 'Paste the lyrics, or search LRCLIB. They’re timed to the song for you.')}</p>
    <div class="seg" style="margin-top:14px" id="ltabs">
      <button data-t="paste">${'Paste or edit'}</button>${LYRICS_SITES ? '<button data-t="sites">Lyrics sites</button><button data-t="page">From a lyrics page</button>' : ''}<button data-t="lrclib">LRCLIB</button>${s.video ? `<button data-t="video">${tr("From the video's text")}</button>` : ''}</div>
    <div id="lbody" style="margin-top:16px"></div>
    <div class="field" style="margin-top:16px"><label>Lyrics (one line per line; [mm:ss] time tags are kept)</label><textarea class="input" id="ltext" lang="${s.lang}" placeholder="Lyrics…"></textarea></div>
    <div class="actions">${s.lang === 'ja' && S.song.lines.length ? `<button class="btn tonal" id="lfuri">${icon('edit', 18)} ${tr('Edit furigana')}</button>` : ''}<span class="faint" id="lsrc" style="margin-right:auto;align-self:center;font-size:13px"></span><button class="btn" data-close>Cancel</button><button class="btn primary" id="lsave">Use these lyrics</button></div>`, { wide: true, canClose: async () => !lyricsUnsaved() ||
    confirmSheet(tr('Leave without saving?'), tr('Your changes to the lyrics will be lost.'), tr('Leave'), true) });  // (F30: Escape or a press outside)
  let source = 'Pasted', page = '', retime = false, cur = tab, loaded = '';
  const lyricsUnsaved = () => ($('#ltext', sh.el)?.value || '').trim() !== loaded.trim();
  api('lyrics_text', { id }).then(t => { if (!$('#ltext', sh.el).value) { $('#ltext', sh.el).value = t; loaded = t; } });
  const showTab = t => {
    cur = t; $$('#ltabs button', sh.el).forEach(b => b.classList.toggle('on', b.dataset.t === t));
    const body = $('#lbody', sh.el);
    if (t === 'paste') { body.innerHTML = `<div class="hint">Paste the lyrics, or fix the ones below. Lines without time tags get their timing from the transcription.</div>`; source = 'Pasted'; retime = false; }
    if (t === 'video') videoTextTab(body, sh, s, (src) => { source = src; page = ''; retime = true; });
    if (t === 'page') {
      body.innerHTML = `<div class="row"><input class="input" id="purl" placeholder="Link to the lyrics page you found (e.g. on Genius, Bugs, Uta-Net, Mojim…)" value="${esc(s.lyrics_page || '')}"><button class="btn tonal" id="pget">${icon('download', 18)} Get</button></div>
        <div class="faint" style="font-size:13px;margin:8px 6px 0">The lyrics block is found on the page and put below so you can check it.</div>`;
      $('#pget', sh.el).onclick = async () => {
        const url = $('#purl', sh.el).value.trim(); if (!url) return;
        $('#pget', sh.el).disabled = true; $('#pget', sh.el).textContent = 'Reading the page';
        try { const r = await call('page_lyrics', { id, url }); $('#ltext', sh.el).value = r.text; source = 'Lyrics page'; page = url; $('#lsrc', sh.el).textContent = 'From ' + new URL(url).hostname; }
        finally { $('#pget', sh.el).disabled = false; $('#pget', sh.el).innerHTML = `${icon('download', 18)} Get`; }
      };
      $('#purl', sh.el).onkeydown = e => { if (e.key === 'Enter') $('#pget', sh.el).click(); };
    }
    if (t === 'sites') {
      body.innerHTML = `<div class="row"><input class="input" id="st" value="${esc(s.title_native || s.title)}" placeholder="Title"><input class="input" id="sa" value="${esc(s.artist_native || s.artist || '')}" placeholder="Artist"><button class="btn tonal" id="sgo">${icon('search', 18)} Search</button></div>
        <div class="faint" style="font-size:13px;margin:8px 6px 0">Searches the lyrics sites switched on for ${LANG_NAME[s.lang] || 'this language'} (Settings → Lyrics sites). The title in its original script finds more.</div><div id="sres" class="list" style="margin-top:10px"></div>`;
      const search = async () => {
        $('#sres', sh.el).innerHTML = '<div class="faint" style="padding:10px">Searching the sites…</div>';
        try {
          const res = await api('site_lyrics', { id, title: $('#st', sh.el).value, artist: $('#sa', sh.el).value });
          $('#sres', sh.el).innerHTML = res.map((r, i) => r.text ? `<div class="list-row click" data-i="${i}"><div style="min-width:0;flex:1"><div style="font-weight:600">${esc(r.site)} <span class="faint">· ${esc(r.found || '')}</span></div>
            <div class="faint ellipsis" style="font-size:13px" lang="${s.lang}">${esc(r.text.split('\n').slice(0, 2).join(' / '))}</div></div><span class="tag good">${plural(r.lines, 'line')}</span></div>` :
            `<div class="list-row"><div style="flex:1"><b>${esc(r.site)}</b> <span class="faint">· ${esc(r.error)}</span></div>${r.url ? `<button class="btn small" data-open="${esc(r.url)}">Use the page</button>` : ''}</div>`).join('');
          $$('#sres .list-row.click', sh.el).forEach(row => row.onclick = () => { const r = res[+row.dataset.i]; $('#ltext', sh.el).value = r.text; source = 'Lyrics site: ' + r.site; page = r.url; $('#lsrc', sh.el).textContent = `${r.site}: ${new URL(r.url).hostname}`; $$('#sres .list-row', sh.el).forEach(x => x.style.background = x === row ? 'var(--accent-2)' : ''); });
          $$('[data-open]', sh.el).forEach(b => b.onclick = () => { s.lyrics_page = b.dataset.open; showTab('page'); });
        } catch (e) { $('#sres', sh.el).innerHTML = `<div class="faint" style="padding:10px">${esc(e.message)}</div>`; }
      };
      $('#sgo', sh.el).onclick = search; search();
    }
    if (t === 'lrclib') {
      body.innerHTML = `<div class="row"><input class="input" id="lt" value="${esc(s.title_native || s.title)}" placeholder="Title"><input class="input" id="la" value="${esc(s.artist_native || s.artist || '')}" placeholder="Artist"><button class="btn tonal" id="lgo">${icon('search', 18)} Search</button></div><div id="lres" class="list" style="margin-top:10px"><div class="faint" style="padding:10px">Searching…</div></div>`;
      const search = async () => {
        $('#lres', sh.el).innerHTML = '<div class="faint" style="padding:10px">Searching…</div>';
        try {
          const res = await api('search_lrclib', { title: $('#lt', sh.el).value, artist: $('#la', sh.el).value, duration: s.duration, lang: s.lang });
          $('#lres', sh.el).innerHTML = res.length ? res.map((r, i) => `<div class="list-row click" data-i="${i}"><div style="min-width:0"><div style="font-weight:600">${esc(r.title)} <span class="faint">· ${esc(r.artist)}</span></div><div class="faint" style="font-size:13px">${esc(r.album || '')} ${r.duration ? '· ' + fmtTime(r.duration) : ''}</div></div><span class="spacer"></span>${r.synced ? '<span class="tag good">Synced</span>' : '<span class="tag">Plain</span>'}${s.duration && r.duration && Math.abs(r.duration - s.duration) > 8 ? '<span class="tag warn">Length differs</span>' : ''}</div>`).join('') : '<div class="faint" style="padding:10px">Nothing found. Try the title in its original script.</div>';
          $$('#lres .list-row', sh.el).forEach(row => row.onclick = () => { const r = res[+row.dataset.i]; $('#ltext', sh.el).value = r.text; source = 'LRCLIB' + (r.synced ? ' (synced)' : ''); page = ''; $('#lsrc', sh.el).textContent = `LRCLIB: ${r.title} · ${r.artist}`; $$('#lres .list-row', sh.el).forEach(x => x.style.background = x === row ? 'var(--accent-2)' : ''); });
        } catch (e) { $('#lres', sh.el).innerHTML = `<div class="faint" style="padding:10px">${esc(e.message)}</div>`; }
      };
      $('#lgo', sh.el).onclick = search; search();
    }
  };
  $$('#ltabs button', sh.el).forEach(b => b.onclick = () => showTab(b.dataset.t));
  showTab(tab);
  if ($('#lfuri', sh.el)) $('#lfuri', sh.el).onclick = async () => {  // (V, 23 Dec: it was only in the song's menu)
    if (lyricsUnsaved() && !(await confirmSheet(tr('Leave without saving?'), tr('Your changes to the lyrics will be lost.'), tr('Leave'), true))) return;
    loaded = $('#ltext', sh.el).value; sh.close(); furiganaSheet(id, () => S.page === 'sing' ? pageSing({ id }) : pageSong({ id }));
  };
  $('#lsave', sh.el).onclick = async () => {
    const text = $('#ltext', sh.el).value.trim(); if (!text) return;
    $('#lsave', sh.el).disabled = true; $('#lsave', sh.el).textContent = 'Analyzing';
    const stop = busyNote();
    try {
      // fixing the lyrics already there (F19): unchanged and reworded lines keep their time, [mm:ss] places a new line
      const editing = cur === 'paste' && source === 'Pasted' && S.song.lines.length;
      const fresh = editing ? (await call('lyrics_edit', { id, text }), await api('song', { id }))
        : await call('use_lyrics', { id, text, source, page, retime: retime && /^\[\d/.test(text) });
      if (!fresh) throw new Error('not saved');
      sh.close(); S.selectedSong = null; await (S.page === 'sing' ? pageSing({ id }) : pageSong({ id, preload: fresh })); toast('Lyrics updated.');
    } catch (e) { $('#lsave', sh.el).disabled = false; $('#lsave', sh.el).textContent = 'Use these lyrics'; }
    finally { stop(); }
  };
}

// lyrics burnt into the video's picture, read with text recognition
async function videoTextTab(body, sh, s, chosen) {
  const id = s.id;
  const ts = t => { const m = Math.floor(t / 60), x = t - m * 60; return `[${String(m).padStart(2, '0')}:${x.toFixed(2).padStart(5, '0')}]`; };
  const misread = l => l.check ? ` <span class="faint" title="${tr('May be misread')}">${icon('edit', 14)}</span>` : '';
  const show = lines => {
    const checks = lines.filter(l => l.check);
    if (!lines.length) { body.querySelector('#vt-res').innerHTML = `<div class="faint" style="padding:10px">${tr("No lyrics found in the video's picture.")}</div>`; return; }
    body.querySelector('#vt-res').innerHTML = `<div class="row" style="gap:10px;align-items:center"><span class="tag good">${plural(lines.length, 'line')}</span><span class="faint" style="flex:1;font-size:13px">${tr('Check them below; the times are when each line shows, then fitted to the singing.')}</span><button class="btn tonal small" id="vt-use">${tr('Put them below')}</button></div>
      <div class="vt-list" lang="${s.lang}">${lines.slice(0, 6).map(l => `<div><span class="mono faint">${fmtTime(l.start)}</span> ${esc(l.text)}${misread(l)}</div>`).join('')}${lines.length > 6 ? '<div class="faint">…</div>' : ''}</div>${checks.length ? `
      <div class="faint" style="font-size:var(--fs-s);margin-top:6px">${icon('edit', 14)} ${tr('Lines that may be misread: {n}. Check them in the text below.').replace('{n}', checks.length)}</div>
      <div class="vt-list" lang="${s.lang}">${checks.slice(0, 3).map(l => `<div><span class="mono faint">${fmtTime(l.start)}</span> ${esc(l.text)}${misread(l)}</div>`).join('')}</div>` : ''}`;
    const put = () => { $('#ltext', sh.el).value = lines.map(l => ts(l.start) + l.text).join('\n'); chosen(tr("Video's text")); $('#lsrc', sh.el).textContent = tr("From the video's text"); };
    $('#vt-use', body).onclick = put;
    put();
  };
  body.innerHTML = `<div class="hint">${tr("Some videos show the lyrics on screen. かしもち can read them, in the song's own script, with the time each line appears.")}</div>
    <div class="row" style="margin-top:10px;gap:10px;align-items:center"><button class="btn tonal" id="vt-go">${icon('subtitles', 18)} ${tr('Read the video')}</button><span class="faint" id="vt-note" style="font-size:13px"></span></div>
    <div id="vt-res" style="margin-top:10px"></div>`;
  const st = await api('video_text_status', { id }).catch(() => ({}));
  if (!st.models) $('#vt-note', body).textContent = tr('The first time, the text reader is downloaded (about 30 MB).');
  const listen = m => {
    if (m.id !== id || !body.isConnected) return;
    const n = $('#vt-note', body);
    if (m.done || m.error) { $('#vt-go', body).disabled = false; n.textContent = tr(m.step).replace('{n}', (m.lines || []).length); if (m.lines) show(m.lines); }
    else n.textContent = `${Math.round((m.progress || 0) * 100)}% · ${tr(m.step)}`;
  };
  S.listeners.ocr = (S.listeners.ocr || []).filter(f => f.vt !== 1).concat(Object.assign(listen, { vt: 1 }));
  if (st.busy) { $('#vt-go', body).disabled = true; $('#vt-note', body).textContent = tr('Reading the video…'); }
  else if (st.lines) show(st.lines);
  $('#vt-go', body).onclick = async () => { $('#vt-go', body).disabled = true; $('#vt-note', body).textContent = tr('Reading the video…'); try { await call('read_video_text', { id }); } catch (e) { $('#vt-go', body).disabled = false; $('#vt-note', body).textContent = ''; } };
}

// ---------- word sheet ----------
// what tells a word from the others written alike: its reading, or the kanji a word in kana stands for in its line
const wordHint = w => w?.r || w?.h || '';
async function wordSheet(lemmas, lineIdx, readings = [], nav = null) {
  const lang = S.song?.song.lang || S.params.lang;
  if (nav) { const it = nav.items[nav.pos]; lemmas = [it.lemma]; lineIdx = it.line; readings = [it.r]; }
  let i = 0, leaving = false;
  const onKey = e => {
    if (!nav || e.target.closest('input,textarea,select')) return;
    if (e.key === 'ArrowRight') { e.preventDefault(); step(1); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
  };
  const sh = sheet('<div class="faint">Looking it up…</div>', { onClose: () => document.removeEventListener('keydown', onKey) });
  if (nav) document.addEventListener('keydown', onKey);
  // to another word of the list in the same window; past the last one, the window closes
  const step = d => {
    const p = nav.pos + d;
    if (p < 0) return;
    if (p >= nav.items.length) return sh.close();
    nav.pos = p; const it = nav.items[p]; lemmas = [it.lemma]; lineIdx = it.line; readings = [it.r]; i = 0; draw();
  };
  const draw = async () => {
    const k = lemmas[i], at = nav?.pos;
    const [r, f] = await Promise.all([api('word', { lang, lemma: k, reading: readings[i] || null }),
      S.song && lineIdx != null ? api('word_form', { song_id: S.song.song.id, line_idx: lineIdx, lemma: k }).catch(() => null) : null]);
    if (nav && at !== nav.pos) return; // moved on while this was loading
    const line = S.song?.lines.find(l => l.idx === lineIdx);
    sh.el.innerHTML = `
      ${nav ? `<div class="wnav"><button class="icon-btn" id="wn-prev" title="Previous word (←)" ${nav.pos ? '' : 'disabled'}>${icon('back', 20)}</button>
        <span class="faint mono">${nav.pos + 1} / ${nav.items.length}</span>
        <button class="icon-btn" id="wn-next" title="Next word (→)" ${nav.pos < nav.items.length - 1 ? '' : 'disabled'}>${icon('back', 20).replace('<svg', '<svg style="transform:scaleX(-1)"')}</button></div>` : ''}
      ${lemmas.length > 1 ? `<div class="seg long" id="w-one" style="margin-bottom:14px">${lemmas.map((x, j) => `<button class="${j === i ? 'on' : ''}" data-j="${j}" lang="${lang}">${esc(x)}</button>`).join('')}</div>` : ''}
      <div class="dict-head"><span class="w" lang="${lang}">${esc(f && f.form ? f.form : k)}</span>${f && f.form && f.form !== k ? '' : `<span class="r">${esc(r.reading || '')}</span>`}
        ${sayButton((lang === 'ja' && jaSpoken(line?.segs, k)) || (f && f.form ? f.form : k), lang)}<span class="spacer"></span>${statusTag(r.status)}</div>${lang === 'ja' ? jaExtras(r) : ''}
      ${f && (f.form !== k || f.pos || f.parts) ? `<div class="dict-sub">${f.form !== k ? `<span class="faint">Dictionary form</span> <b lang="${lang}">${esc(k)}</b> <span class="faint">${esc(r.reading || '')}</span>` : ''}${typeChips(f.pos, f.how)}</div>${contrLine(f.parts, lang)}` : ''}
      ${r.entries.length ? r.entries.map(e => `<div class="entry notr">${e.head !== k || e.reading ? `<div class="faint" lang="${lang}">${esc(e.head)}${e.reading && lang !== 'ko' ? ' · ' + esc(e.reading) : e.reading ? ' · ' + esc(e.reading) : ''}${e.pos ? ' · ' + esc(e.pos) : ''}</div>` : ''}
        <ol>${e.glosses.slice(0, 6).map(g => `<li>${esc(g)}</li>`).join('')}</ol>${e.src === 'mt' ? `<div class="faint tr-note">${tr('Translated from the English meanings')}</div>` : e.src === 'en' && baseLang() !== 'en' ? `<div class="faint tr-note">${tr('In English: no dictionary or translation service for {x} yet').replace('{x}', UI_LANGS.find(([c]) => c === baseLang())[1])}</div>` : ''}</div>`).join('') :
        `<div class="entry muted">Not in the dictionary. You can still add it and write the meaning yourself.</div>`}
      ${line ? `<div class="hint say-line" style="margin-top:6px"><span lang="${lang}">${esc(line.text)}</span>${sayButton((lang === 'ja' && jaSpoken(line.segs)) || line.text, lang, 16)}</div>` : ''}
      ${r.songs.length > 1 ? `<div class="section-title" style="margin-left:0">Also in</div><div class="faint">${r.songs.filter(x => x.id !== S.song?.song.id).slice(0, 4).map(x => esc(x.title)).join(' · ')}</div>` : ''}
      <div class="actions" style="flex-wrap:wrap">
        ${r.status !== 'known' ? `<button class="btn" id="w-known">${icon('check', 18)} I know it</button>` : `<button class="btn" id="w-unknown">Not known</button>`}
        ${r.status !== 'ignored' ? `<button class="btn" id="w-ignore">${icon('ban', 18)} Ignore</button>` : ''}
        ${r.status === 'deck' ? `<button class="btn tonal" data-close>In ${esc(r.notes[0]?.deck || 'a deck')}</button>` : `<button class="btn primary" id="w-add">${icon('plus', 18)} Add card</button>`}
      </div>`;
    hydrate(sh.el);
    $$('[data-j]', sh.el).forEach(b => b.onclick = () => { i = +b.dataset.j; draw(); });
    $$('[data-close]', sh.el).forEach(b => b.onclick = sh.close);
    const set = async st => { await call('set_word_status', { lang, lemmas: [k], status: st }); if (S.page === 'song') refreshWords(); nav && st !== 'new' ? step(1) : draw(); };
    $('#w-known', sh.el) && ($('#w-known', sh.el).onclick = () => set('known'));
    $('#w-unknown', sh.el) && ($('#w-unknown', sh.el).onclick = () => set('new'));
    $('#w-ignore', sh.el) && ($('#w-ignore', sh.el).onclick = () => set('ignored'));
    $('#w-add', sh.el) && ($('#w-add', sh.el).onclick = () => {
      sh.close();
      // from the list: after adding, the next word opens; on Cancel, this one comes back
      const back = nav && (added => wordSheet(null, null, [], { items: nav.items, pos: nav.pos + (added ? 1 : 0) }));
      if (nav && nav.pos + 1 >= nav.items.length) addCardsSheet([k], lineIdx, { [k]: readings[i] || '' }, { after: added => !added && back(false) });
      else addCardsSheet([k], lineIdx, { [k]: readings[i] || '' }, back ? { after: back } : {});
    });
    if (nav) { $('#wn-prev', sh.el).onclick = () => step(-1); $('#wn-next', sh.el).onclick = () => step(1); }
  };
  draw();
}
function statusTag(st) { return { known: '<span class="tag good">Known</span>', ignored: '<span class="tag">Ignored</span>', deck: '<span class="tag accent">In a deck</span>' }[st] || '<span class="tag warn">New</span>'; }

// ---------- add cards ----------
async function addCardsSheet(lemmas, lineIdx, hints = {}, { after } = {}) {
  let added = false;
  if (!lemmas.length) return toast('Tick some words first.');
  const d = S.song, lang = d.song.lang;
  const decks = (await api('decks')).filter(x => x.lang === lang);
  const rows = await Promise.all(lemmas.map(async k => {
    const w = d.words.find(x => x.lemma === k);
    const hint = hints[k] || wordHint(w);
    const r = await api('word', { lang, lemma: k, reading: hint || null });
    const li = lineIdx ?? w?.lines[0];
    const f = await api('word_form', { song_id: d.song.id, line_idx: li ?? null, lemma: k }).catch(() => ({}));
    return { lemma: k, hint, reading: r.reading, meaning: r.entries[0] ? r.entries[0].glosses.slice(0, 3).join('; ') : '', line_idx: li, pos: f.pos || w?.pos || '', form: f.form || k, how: f.how || '', parts: f.parts || '', options: r.entries.slice(0, 8), picked: r.entries.length ? [0] : [] };
  }));
  const sh = sheet(`<h2>Add ${plural(rows.length, 'card')}</h2><p class="muted">Check the meanings. Each word gets the lyric line and its audio as an example.</p>
    <div class="row" style="margin:16px 0 6px"><div class="field" style="flex:1"><label>Deck</label><select class="input" id="deck">
      ${decks.map(x => `<option class="notr" value="${x.id}">${esc(x.name)}</option>`).join('')}<option value="new">New deck</option></select></div></div>
    <div class="list" style="max-height:46vh;overflow-y:auto">${rows.map((r, i) => `<div class="list-row" style="align-items:flex-start">
      <div style="width:170px;flex:none"><div style="font-size:20px;font-weight:600" lang="${lang}">${esc(r.form)}</div>${r.form !== r.lemma ? `<div class="faint" style="font-size:13px"><span lang="${lang}">${esc(r.lemma)}</span></div>` : ''}<div class="faint" style="font-size:13px">${esc(r.reading)}</div>${typeChips(r.pos, r.how)}${contrLine(r.parts, lang)}</div>
      <div style="flex:1" class="stack">
      ${r.options.length > 1 ? `<div class="faint" style="font-size:13px">${r.options.length} meanings — click to add or remove them:</div><div class="defs notr">${r.options.map((o, j) => `<button class="def ${r.picked.includes(j) ? 'on' : ''}" data-i="${i}" data-o="${j}"><span class="n">${j + 1}</span><span class="t">${esc(o.glosses.slice(0, 3).join('; '))}${o.pos ? ` <span class="faint">${esc(o.pos)}</span>` : ''}</span><span class="ck">${icon('check', 14)}</span></button>`).join('')}</div>` : ''}
      <textarea class="input notr" data-i="${i}" data-f="meaning" rows="${Math.max(1, r.picked.length)}" placeholder="Meaning" style="min-height:0;resize:vertical">${esc(r.meaning)}</textarea></div></div>`).join('')}</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">${icon('plus', 18)} Add</button></div>`, { wide: true, onClose: () => after && after(added) });
  const last = (S.boot.settings.last_deck || {})[lang];
  if (!decks.length) $('#deck', sh.el).value = 'new';
  else if (decks.some(x => x.id === last)) $('#deck', sh.el).value = String(last);
  // several meanings can go on one card: picked ones are numbered in the order of the dictionary
  $$('[data-o]', sh.el).forEach(b => b.onclick = () => {
    const r = rows[+b.dataset.i], j = +b.dataset.o;
    r.picked = r.picked.includes(j) ? r.picked.filter(x => x !== j) : [...r.picked, j].sort((a, c) => a - c);
    b.classList.toggle('on', r.picked.includes(j));
    const g = o => o.glosses.slice(0, 3).join('; ');
    const ta = $(`textarea[data-i="${b.dataset.i}"]`, sh.el);
    ta.value = r.picked.length === 1 ? g(r.options[r.picked[0]]) : r.picked.map((x, n) => `${n + 1}. ${g(r.options[x])}`).join('\n');
    fit(ta);
  });
  const fit = ta => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 4 + 'px'; };
  $$('textarea[data-f]', sh.el).forEach(ta => { fit(ta); ta.oninput = () => fit(ta); });
  $('#ok', sh.el).onclick = async () => {
    $$('[data-f]', sh.el).forEach(inp => rows[+inp.dataset.i].meaning = inp.value.trim());
    const bare = rows.filter(r => !r.meaning).length;  // a card with nothing on its back, never without a word
    if (bare && !(await confirmSheet(tr('Add cards without a meaning?'), tr('{n} of {m} have no meaning, so their cards would show nothing as the answer. Type one, or download a dictionary in Settings › Lyrics & languages › Dictionaries.').replace('{n}', bare).replace('{m}', rows.length), tr('Add anyway')))) return;
    let deck = $('#deck', sh.el).value;
    if (deck === 'new') {
      const name = await askText(tr('Name of the new deck'), `${LANG_NAME[lang]} lyrics`);
      if (!name) return;
      try { deck = (await call('create_deck', { name, lang })).id; } catch (e) { return; }  // Mochi says why
    }
    $('#ok', sh.el).disabled = true; $('#ok', sh.el).textContent = 'Adding';
    try {
      const r = await call('add_cards', { song_id: d.song.id, items: rows.map(({ options, picked, ...x }) => x), deck_id: +deck });
      S.boot.settings.last_deck = { ...(S.boot.settings.last_deck || {}), [lang]: r.deck_id };
      added = true; sh.close();
      toast(`${plural(r.added, 'word')} added${r.skipped ? `, ${r.skipped} already in the deck` : ''}.`, '', { label: 'Review now', run: () => go('review') });
      refreshWords(); refreshBadge();
    } catch (e) { $('#ok', sh.el).disabled = false; $('#ok', sh.el).textContent = 'Add'; }
  };
}
