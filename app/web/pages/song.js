// A song's page: lyrics, the sound, translations, readings. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ SONG
const player = () => (IOS && S.iosVv?.isConnected) ? S.iosVv : $('#player');  // (an iPhone's video page: its video, parts/media-mix.js)
const voiceEl = () => $('#voice');
function stopPlayer() {
  const p = player(); p.pause(); S.loopLine = null; savePosition(true);
  p.ontimeupdate = p.onplay = p.onpause = p.onended = p.onseeking = null;  // the page that set them is gone
}
// lets go of a song's files (Windows keeps a playing file locked): before it's deleted or started over
function releaseSong(id) {
  savePosition(true);
  const mine = !player().dataset.song || player().dataset.song === id;
  for (const el of [...(mine ? [player(), voiceEl()] : []), $('#vv')]) {
    if (!el) continue;
    el.pause(); el.removeAttribute('src'); el.load(); delete el.dataset.key; delete el.dataset.src; delete el.dataset.song;
  }
  if (mine) miniClose();
}
// ---------- the song's sound ----------
// A song plays from #player: its original sound, or once the karaoke version exists, the music without the voice,
// with the voice alone on #voice following it. The voice's volume makes it the original song (Video, Audio) or
// the karaoke (the guide vocal level), so switching between them never stops the song. A song's video plays muted
// and follows #player too.
const isClip = d => (d?.song?.kind || 'song') === 'video';
const songClock = () => (S.song && !isClip(S.song) && playingPage()) ? player() : ($('#vv') || player());
function loadSong(d, scrollFn) {
  const p = player(), vo = voiceEl();
  const st = (d.karaoke_view && d.stems_key) || d.stems;
  let music = st ? st.music : d.audio, voice = st ? st.voice : '';
  const plain = music;
  if (IOS) {  // one sound on iPhones (parts/media-mix.js); null: its video file is being made, the player waits (F26)
    music = iosSource(d, music, voice); voice = '';
    if (music === null) { iosHold(d); vo.pause(); vo.removeAttribute('src'); delete vo.dataset.src; return true; }
  }
  const key = `${d.song.id}|${music}`;
  if (p.dataset.key === key) {  // same music: only the voice may have changed
    if (voice && vo.dataset.src !== voice) { vo.src = media(voice); vo.dataset.src = voice; }
    applyMix(); return false;
  }
  const same = p.dataset.song === d.song.id, w = same ? p._want : p._carry;  // _want: a reload still on its way; _carry: an iPhone's sound taken over by the page's video
  p._carry = null;
  const t = w ? w.t : same && !isNaN(p.currentTime) ? p.currentTime : null, playing = w ? w.playing : same && !p.paused;
  p.src = media(music); p.dataset.song = d.song.id; p.dataset.key = key;
  if (music !== plain) p.addEventListener('error', () => {  // the mix couldn't be made (or the computer's かしもち is older): the music alone
    if (p.dataset.key !== key) return;
    iosLost(music);  // an iPhone file let go to keep within the size: asked for again next time
    const at = p.currentTime || 0; p.src = media(plain); p.dataset.key = `${d.song.id}|${plain}`;
    p.addEventListener('loadedmetadata', () => { p.currentTime = at; }, { once: true });
  }, { once: true });
  p._want = t == null ? null : { t, playing };
  if (voice) { vo.src = media(voice); vo.dataset.src = voice; } else { vo.pause(); vo.removeAttribute('src'); vo.load(); delete vo.dataset.src; }
  if (t == null) { p.playbackRate = langSpeed(d.song.lang); p.preservesPitch = true; S.player_speed = p.playbackRate; resumeAt(p, d, scrollFn); }
  else p.addEventListener('loadedmetadata', () => {
    if (p.dataset.key !== key) return;
    p._want = null; p.currentTime = t; if (playing) p.play().catch(() => { });
  }, { once: true });
  applyMix();
  return true;
}
// Karaoke: how much of the singer's voice to keep (0 = none), to help while learning a song
function guideCtl(d) {
  const g = Math.round((S.boot.settings.guide_vocal ?? 0) * 100);
  return `<span class="guide-ctl" ${d.karaoke_view ? '' : 'hidden'} title="How much of the singer's voice to keep in Karaoke">${icon('mic', 15)}<span class="faint">Guide vocal</span>${IOS ? guideSwitch(g > 0) : `<input type="range" class="guide-range" min="0" max="100" step="5" value="${g}"><span class="mono faint guide-v">${g}%</span>`}</span>`;
}
// Karaoke key: −6 to +6 semitones, each made once and kept
const keyText = k => k > 0 ? `+${k}` : `${k}`;
function keyCtl(d) {
  const k = d.karaoke?.key || 0;
  return `<span class="key-ctl" ${d.karaoke_view ? '' : 'hidden'} title="Sing higher or lower: changes the key of the music and the guide vocal"><span class="faint">Key</span><button class="icon-btn small key-dn" ${k <= -6 ? 'disabled' : ''}>−</button><span class="mono key-v">${keyText(k)}</span><button class="icon-btn small key-up" ${k >= 6 ? 'disabled' : ''}>+</button></span>`;
}
function showKey(k, busy) {
  $$('.key-v').forEach(x => { x.textContent = keyText(k); x.classList.toggle('busy', !!busy); });
  $$('.key-dn').forEach(x => x.disabled = k <= -6); $$('.key-up').forEach(x => x.disabled = k >= 6);
}
async function refreshStems(id) {
  if (S.song?.song?.id !== id) return;
  try {
    const d = await api('song', { id });
    if (S.song?.song?.id !== id) return;
    S.song.stems = d.stems; S.song.stems_key = d.stems_key; S.song.karaoke = d.karaoke;
    showKey(d.karaoke?.key || 0); loadSong(S.song);
  } catch (e) { toast(e.message, 'bad'); }
}
let keyT;
function bindKey() {
  const step = n => () => {
    const d = S.song, id = d.song.id, k = Math.max(-6, Math.min(6, (d.karaoke?.key || 0) + n));
    d.karaoke.key = k; showKey(k, true);
    clearTimeout(keyT); keyT = setTimeout(() => sendKey(id, k), 400);  // a few clicks in a row: only the last key is made
  };
  const sendKey = async (id, k) => {
    try {
      const r = await api('set_key', { id, semi: k });
      if (r.ready) refreshStems(id);
    } catch (e) { toast(e.message, 'bad'); showKey(k); }
  };
  $$('.key-dn').forEach(b => b.onclick = step(-1)); $$('.key-up').forEach(b => b.onclick = step(1));
}
S.listeners.key = [m => {
  if (m.error) toast(m.error, 'bad');
  if (S.song?.song?.id === m.id) refreshStems(m.id);
}];
let guideT;
function bindGuide() {
  $$('.guide-range').forEach(r => r.oninput = () => {
    S.boot.settings.guide_vocal = +r.value / 100; applyMix();
    $$('.guide-range').forEach(x => { x.value = r.value; fillRange(x); }); $$('.guide-v').forEach(x => x.textContent = r.value + '%');
    clearTimeout(guideT); guideT = setTimeout(() => api('settings_update', { values: { guide_vocal: S.boot.settings.guide_vocal } }), 400);
  });
  $$('.guide-sw').forEach(c => c.onchange = () => {  // an iPhone: on or off
    S.boot.settings.guide_vocal = c.checked ? 1 : 0; applyMix();
    $$('.guide-sw').forEach(x => { x.checked = c.checked; });
    api('settings_update', { values: { guide_vocal: S.boot.settings.guide_vocal } }).catch(() => { });
  });
}
function applyMix() {
  // an iPhone plays one file: guide vocal on or off is another file (loadSong switches at the same moment)
  if (IOS && S.song && !isClip(S.song) && player().dataset.song === S.song.song.id) {
    const st0 = (S.song.karaoke_view && S.song.stems_key) || S.song.stems;
    if (st0 && player().dataset.key !== `${S.song.song.id}|${iosSource(S.song, st0.music, st0.voice)}`) { loadSong(S.song); return; }
  }
  const vo = voiceEl(), st = S.boot.settings, kara = !!S.song?.karaoke_view;
  const music = kara ? Math.max(0, Math.min(1, +(st.music_vol ?? 1))) : 1;
  mediaVolume(player(), music);  // (parts/media-mix.js: iPhones set it through Web Audio)
  // the guide vocal follows the music's volume, so the Music slider is the song's overall level
  mediaVolume(vo, kara ? Math.max(0, Math.min(1, +(S.guideOverride ?? st.guide_vocal ?? 0))) * music : 1);
}
// remembers where you were in a song or clip (saved every few seconds, on pause and when leaving)
function savePosition(now) {
  if (!player()) return;  // the page isn't there (a phone's join page)
  const vvClock = $('#vv') && S.song && isClip(S.song);
  const el = vvClock ? $('#vv') : (player().dataset.song && player());
  const id = vvClock ? S.song?.song.id : player().dataset.song;
  if (!el || !id || isNaN(el.currentTime)) return;
  const t = el.currentTime;
  if (!now && S.lastSaved && S.lastSaved.id === id && Math.abs(S.lastSaved.t - t) < 4) return;
  S.lastSaved = { id, t };
  api('save_position', { id, t }).catch(() => { });
  if (S.song && S.song.song.id === id) S.song.song.position = t;
}
// where to pick up: the saved spot, unless it's in the last few seconds (then from the start)
function resumeAt(el, d, scrollFn) {
  const pos = d.song.position;
  const apply = () => {
    const dur = el.duration || d.song.duration || 0;
    if (pos > 2 && (!dur || pos < dur - 3)) {
      el.currentTime = pos;
      scrollFn && setTimeout(scrollFn, 50);
      toast(`Picked up where you left off (${fmtTime(pos)}).`, '', { label: 'From the start', run: () => { el.currentTime = 0; scrollFn && scrollFn(); } });
    }
  };
  if (el.readyState >= 1) apply(); else el.addEventListener('loadedmetadata', apply, { once: true });
}
window.addEventListener('beforeunload', () => savePosition(true));
async function pageSong({ id, preload }) {
  const navAt = S.nav;
  let data = preload && preload.song?.id === id ? preload : S.backFrom?.song?.id === id ? S.backFrom : null;
  S.backFrom = null;
  if (!data) try { data = await api('song', { id }); } catch (e) { toast(e.message, 'bad'); return go('library'); }
  if (navAt !== S.nav) return;
  S.song = data;
  if (data.song.kind === 'video') return pageVideo(data);
  if (data.video && (data.karaoke_view || (data.song.view || S.boot.settings.song_view || 'video') === 'video')) return pageVideo(data);
  const s = data.song, st = S.boot.settings;
  const busy = ['working', 'queued'].includes(s.status);
  if (s.live) S.live[s.id] = s.live;
  const langKnown = !!LANG_NAME[s.lang];
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="song-head">
      <button class="icon-btn" id="back" style="align-self:flex-start;margin-top:-20px">${icon('back')}</button>
      <div class="art" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
      <div style="min-width:0;flex:1">
        <div class="row" style="margin-bottom:10px">
          <button class="chip" id="lang-btn" lang="${s.lang}">${langKnown ? LANG_LABEL[s.lang] : 'Pick the language'}</button>
          ${s.lyrics_source ? `<span class="tag">${esc(s.lyrics_source)}</span>` : ''}
          ${data.lines.length ? trChip(data) : ''}
          ${s.known != null ? `<span class="tag good">${Math.round(s.known * 100)}% of words known</span>` : ''}
        </div>${langAsk(s)}
        <h1 id="song-title" class="notr">${nmH(s)}</h1>
        <div class="artist notr" id="song-artist">${nmH(s, 'artist')}</div>
      </div>
      <div class="stack" style="align-items:flex-end;gap:10px">
      <div id="vdl-box">${data.vdl ? vdlBar(data.vdl) : ''}</div>
      <div id="kara-box">${data.karaoke?.busy ? karaBar(data.karaoke.busy) : ''}</div>
      <div class="row">
        ${s.status === 'ready' && s.audio ? viewSwitch(data.karaoke_view ? 'karaoke' : 'audio', data) : ''}
        <button class="btn tonal" id="lyrics-btn" ${!s.audio && !data.lines.length ? 'disabled' : ''}>${icon('edit', 18)} Lyrics</button>
        <button class="icon-btn" id="song-more">${icon('more')}</button>
      </div></div>
    </div>
    ${busy ? `<div class="status-bar" id="song-status"><div class="row"><b class="step">${esc(s.step || 'Waiting…')}</b><span class="spacer"></span><span class="live-time muted" data-live="${esc(s.id)}"></span><button class="btn small" id="cancel">Stop</button></div><div style="margin-top:14px">${progressBar(s)}</div>
      <div class="hint" style="margin-top:16px">The first song takes longer: the speech model (about 1.6 GB) downloads once. You can keep using the app meanwhile.</div></div>` : ''}
    ${['failed', 'stopped'].includes(s.status) ? `<div class="status-bar"><div class="row"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span>${esc(s.error)}</span><span class="spacer"></span>
      ${mochiSection(s.error) ? `<button class="btn small tonal" id="fail-set">${esc(tr('Open Settings'))} › ${esc(tr(mochiSection(s.error).name))}</button>` : ''}<button class="btn small" id="retry">Try again</button><button class="btn small tonal" id="paste-instead">Paste lyrics</button></div></div>` : ''}
    ${data.lines.length ? `<div class="song-body">
      <div>
        <div class="card lyrics ${topOn(s.lang) ? '' : 'no-ruby'}" id="lyrics" lang="${s.lang}"></div>
        ${data.audio ? `<div class="player-wrap"><div class="kara-ctl-row" ${data.karaoke_view ? '' : 'hidden'}>${guideCtl(data)}${keyCtl(data)}</div><div class="player">
          <button class="icon-btn filled" id="pp">${icon('play', 26)}</button>
          <span class="time" id="ptime">0:00 / ${fmtTime(s.duration)}</span>
          <input type="range" id="seek" min="0" max="1000" value="0">
          <button class="chip speed" id="speed">1×</button>
          <button class="icon-btn" id="loop" title="Repeat the current line">${icon('loop')}</button>${abHtml()}
          ${hasRuby(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ruby') ? 'on' : ''}" id="ruby" title="${s.lang === 'zh' ? 'Pinyin' : 'Furigana'} above the words">${rubyGlyph(s.lang)}</button>` : ''}
          ${syncCtl()}
          ${hasRo(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ro') ? 'on' : ''}" id="roman" title="${s.lang === 'ko' ? 'Romanization above the words' : 'Rōmaji'}"><span style="font-weight:700;font-size:13px">Aa</span></button>` : ''}
        </div></div>` : ''}
      </div>
      <div class="side"><div class="card" id="words-card"></div></div>
    </div>` : (!busy && !['failed', 'stopped'].includes(s.status) ? `<div class="card empty"><div class="big">📝</div>No lyrics yet.<div style="margin-top:16px"><button class="btn primary" id="add-lyrics">Add lyrics</button></div></div>` : '')}
  </div>`;
  $('#back').onclick = () => history.length && S.prevPage ? go(S.prevPage) : go('library');
  $('#lang-btn').onclick = e => menu(e.currentTarget, S.boot.languages.map(l => ({ label: `${l.native} — ${l.name}`, run: async () => { await call('set_language', { id, lang: l.code }); pageSong({ id }); } })));
  $('#lyrics-btn').onclick = () => lyricsSheet(); bindLangAsk(s);
  bindVdl(); bindKara();
  $('#song-more').onclick = e => studySongMenu(e.currentTarget, s, 'page');  // the same menu as its card (parts/song-menu.js)
  if ($('#cancel')) $('#cancel').onclick = async () => { $('#cancel').disabled = true; $('#cancel').textContent = 'Stopping…'; await call('cancel', { id }); pageSong({ id }); };
  if ($('#retry')) $('#retry').onclick = () => { call('retry_song', { id }); pageSong({ id }); };
  $('#fail-set') && ($('#fail-set').onclick = () => mochiOpenSettings(mochiSection(s.error).sec));
  if ($('#paste-instead')) $('#paste-instead').onclick = () => lyricsSheet('paste');
  if ($('#add-lyrics')) $('#add-lyrics').onclick = () => lyricsSheet('paste');
  bindTrChip(data);
  bindViewSwitch(id);
  if (!data.lines.length) return;
  drawLyrics();
  drawWords();
  if (data.audio) setupPlayer(data);
}
function wordClass(k) {
  const w = S.song.wordMap?.[k];
  if (!w) return '';
  return w.status === 'deck' ? 'deck' : w.picked ? 'pick' : w.status === 'new' ? 'new' : '';
}
function segHtml(sg, lang) {
  const text = roOnTop(lang) && sg.ro && sg.t.trim() ? `<ruby>${esc(sg.t)}<rt>${esc(sg.ro)}</rt></ruby>` : sg.rb ? `<ruby>${sg.rb.map(([t, r]) => r ? `${esc(t)}<rt>${esc(r)}</rt>` : `${esc(t)}<rt></rt>`).join('')}</ruby>` : esc(sg.t);
  if (!sg.w || !sg.w.length) return text;
  const k = sg.w[0].k;
  return `<span class="seg-w ${sg.w.map(w => wordClass(w.k)).join(' ')}" data-k="${esc(k)}" data-ks="${esc(JSON.stringify(sg.w.map(w => w.k)))}" data-rs="${esc(JSON.stringify(sg.w.map(w => w.r || '')))}">${text}</span>`;
}
function drawLyrics() {
  const d = S.song, el = $('#lyrics'), st = S.boot.settings;
  d.wordMap = Object.fromEntries(d.words.map(w => [w.lemma, w]));
  if (!el) return;
  el.innerHTML = d.lines.map(l => `<div class="line" data-idx="${l.idx}" data-start="${l.start ?? ''}" data-end="${l.end ?? ''}">${segsHtml(l, d.song.lang)}
    ${l.tr ? `<span class="ltr">${esc(l.tr)}</span>` : ''}
    ${l.tr2 ? `<span class="ltr tr2">${esc(l.tr2)}</span>` : ''}
    ${roLineOn(d.song.lang) ? `<span class="ro">${esc(roLine(l, d.song.lang))}</span>` : ''}</div>`).join('');
  $$('.line', el).forEach(line => {
    line.onclick = e => {
      const w = e.target.closest('.seg-w');
      if (w) { e.stopPropagation(); return wordSheet(JSON.parse(w.dataset.ks), +line.dataset.idx, JSON.parse(w.dataset.rs || '[]')); }
      const t = parseFloat(line.dataset.start);
      if (!isNaN(t) && player().src) { player().currentTime = t; player().play(); }
    };
    line.ondblclick = e => { if (!e.target.closest('.seg-w')) editLine(line); };
  });
}
function editLine(line) {
  const idx = +line.dataset.idx, l = S.song.lines.find(x => x.idx === idx);
  line.classList.add('editing');
  line.innerHTML = `<input class="input" value="${esc(l.text)}" style="font-size:inherit">`;
  const inp = $('input', line); inp.focus();
  const done = async save => {
    if (save && inp.value.trim() && inp.value !== l.text) {
      const stop = busyNote();
      try {
        const r = await call('edit_line', { id: S.song.song.id, idx, text: inp.value.trim() });
        Object.assign(l, r);
        const fresh = await api('song', { id: S.song.song.id }); S.song.words = fresh.words; drawWords();
      } finally { stop(); }
    }
    drawLyrics();
  };
  inp.onkeydown = e => { if (e.key === 'Enter') done(true); if (e.key === 'Escape') done(false); };
  inp.onblur = () => done(true);
}
async function drawWords() {
  const d = S.song, card = $('#words-card');
  const picked = d.words.filter(w => w.picked);
  const rest = d.words.filter(w => !w.picked && w.status === 'new' && !w.name);
  const tab = S.wordTab || 'picks';
  const list = tab === 'picks' ? picked.concat(rest) : tab === 'deck' ? d.words.filter(w => w.status === 'deck') : d.words.filter(w => ['known', 'ignored'].includes(w.status));
  S.selected = S.selected || new Set(picked.map(w => w.lemma));
  if (S.selectedSong !== d.song.id) { S.selected = new Set(picked.map(w => w.lemma)); S.selectedSong = d.song.id; }
  card.innerHTML = `<div class="row"><h2>Stand-out words</h2><span class="spacer"></span>
      <button class="icon-btn" id="lvl" title="Level">${icon('settings', 20)}</button></div>
    <div class="faint" style="font-size:13px">${esc(levelName(d.song.lang))} · tick the ones you want as cards</div>
    <div class="seg" style="margin-top:14px" id="wtabs">
      <button data-t="picks" class="${tab === 'picks' ? 'on' : ''}">New (${picked.length + rest.length})</button>
      <button data-t="deck" class="${tab === 'deck' ? 'on' : ''}">In decks (${d.words.filter(w => w.status === 'deck').length})</button>
      <button data-t="known" class="${tab === 'known' ? 'on' : ''}">Known (${d.words.filter(w => ['known', 'ignored'].includes(w.status)).length})</button></div>
    <div class="word-list">${list.length ? list.map((w, i) => `${tab === 'picks' && i === picked.length && rest.length ? '<div class="section-title" style="margin:14px 8px 4px">More words from the song</div>' : ''}
      <div class="word-row" data-k="${esc(w.lemma)}">
        ${tab === 'picks' ? `<button class="check ${S.selected.has(w.lemma) ? 'on' : ''}">${icon('check', 15)}</button>` : ''}
        <div style="min-width:0"><div class="w" lang="${d.song.lang}">${esc(w.form || w.lemma)}${w.form && w.form !== w.lemma ? ` <span class="w-dict">${esc(w.lemma)}</span>` : ''}${w.kind ? ` <span class="w-kind">${esc(POS_LABEL[posKind(w.kind)] || w.kind)}</span>` : ''}${w.parts ? ` <span class="w-dict">${esc(w.parts.split(' = ')[0])}</span>` : ''}</div><div class="g notr" data-g="${esc(w.lemma)}"></div></div>
        <span class="n">${w.count > 1 ? `×${w.count}` : ''} ${w.status === 'ignored' ? '<span class="tag">ignored</span>' : ''}</span></div>`).join('') :
      `<div class="empty" style="padding:30px 10px">${tab === 'picks' ? 'You know every word here! 🎉' : 'None yet.'}</div>`}</div>
    ${tab === 'picks' && list.length ? `<div class="side-actions">
      <button class="btn primary" id="add-sel" style="flex:1">${icon('plus', 18)} Add ${S.selected.size} to deck</button>
      <button class="btn" id="known-sel" title="Mark the ticked words as known">Known</button>
      <button class="icon-btn" id="sel-more">${icon('more')}</button></div>` : ''}`;
  hydrate(card);
  $$('#wtabs button', card).forEach(b => b.onclick = () => { S.wordTab = b.dataset.t; drawWords(); });
  $('#lvl', card).onclick = e => menu(e.currentTarget, S.boot.levels.map(([k, label]) => ({ label: (S.boot.settings.level[d.song.lang] === k ? '✓ ' : '') + label, run: async () => {
    const level = { ...S.boot.settings.level, [d.song.lang]: k }; S.boot.settings = await api('settings_update', { values: { level } });
    const fresh = await api('song', { id: d.song.id }); S.song.words = fresh.words; S.selectedSong = null; if (d.song.kind === 'video') { S.song.wordMap = Object.fromEntries(fresh.words.map(w => [w.lemma, w])); drawWords(); highlightVideoLine(true); } else { drawLyrics(); drawWords(); } } })));
  $$('.word-row', card).forEach(r => {
    const k = r.dataset.k;
    const chk = $('.check', r);
    if (chk) chk.onclick = e => { e.stopPropagation(); S.selected.has(k) ? S.selected.delete(k) : S.selected.add(k); chk.classList.toggle('on'); const b = $('#add-sel'); if (b) b.innerHTML = `${icon('plus', 18)} Add ${S.selected.size} to deck`; };
    // from the stand-out words: the sheet can step through the whole list (arrows, ← →), and moves on after I know it / Add card
    r.onclick = () => { const items = list.map(w => ({ lemma: w.lemma, line: w.lines?.[0], r: w.r || '' })); wordSheet(null, null, [], { items, pos: items.findIndex(x => x.lemma === k) }); };
  });
  if ($('#add-sel', card)) {
    $('#add-sel', card).onclick = () => addCardsSheet([...S.selected]);
    $('#known-sel', card).onclick = async () => { if (!S.selected.size) return; await call('set_word_status', { lang: d.song.lang, lemmas: [...S.selected], status: 'known' }, `${plural(S.selected.size, 'word')} marked as known.`); refreshWords(); };
    $('#sel-more', card).onclick = e => menu(e.currentTarget, [
      { label: 'Tick all', run: () => { list.forEach(w => S.selected.add(w.lemma)); drawWords(); } },
      { label: 'Untick all', run: () => { S.selected.clear(); drawWords(); } },
      { icon: 'ban', label: 'Ignore the ticked words', run: async () => { await call('set_word_status', { lang: d.song.lang, lemmas: [...S.selected], status: 'ignored' }, 'Ignored. They won\'t be suggested again.'); refreshWords(); } },
    ]);
  }
  // meanings load after the list shows
  const need = list.slice(0, 60);
  for (const w of need) {
    if (w._gloss === undefined) {
      api('word', { lang: d.song.lang, lemma: w.lemma, reading: w.r || null }).then(r => {
        w._gloss = r.entries[0] ? r.entries[0].glosses.slice(0, 2).join('; ') : '';
        w._reading = r.reading;
        const g = $(`.g[data-g="${CSS.escape(w.lemma)}"]`); if (g) g.textContent = (w._reading && d.song.lang !== 'ko' ? w._reading + ' · ' : '') + w._gloss;
      }).catch(() => { });
    } else {
      const g = $(`.g[data-g="${CSS.escape(w.lemma)}"]`); if (g) g.textContent = (w._reading && d.song.lang !== 'ko' ? w._reading + ' · ' : '') + w._gloss;
    }
  }
}
function levelName(lang) { const k = S.boot.settings.level?.[lang] || 'beginner'; return (S.boot.levels.find(l => l[0] === k) || ['', 'Beginner'])[1].split(' — ')[0]; }
async function refreshWords() {
  const fresh = await api('song', { id: S.song.song.id });
  const glosses = Object.fromEntries(S.song.words.map(w => [w.lemma, [w._gloss, w._reading]]));
  fresh.words.forEach(w => { if (glosses[w.lemma]) [w._gloss, w._reading] = glosses[w.lemma]; });
  S.song.words = fresh.words; S.song.song = fresh.song;
  S.selected = new Set([...(S.selected || [])].filter(k => fresh.words.find(w => w.lemma === k && w.status === 'new')));
  if (S.song.song.kind === 'video') { S.song.wordMap = Object.fromEntries(S.song.words.map(w => [w.lemma, w])); drawVideoPane(); highlightVideoLine(true); return; }
  drawLyrics(); drawWords(); highlightNow(true);
}
function setupPlayer(d) {
  const p = player(), seek = $('#seek');
  // a song played partly before: its line lit up; on a computer the page goes to it, on a phone it stays on the player
  loadSong(d, () => { highlightNow(true); if (!isPhone()) $('#lyrics .line.now')?.scrollIntoView({ block: 'center', behavior: 'smooth' }); });
  const lines = $$('#lyrics .line');
  const pp = $('#pp');
  const setIcon = () => pp.innerHTML = icon(p.paused ? 'play' : 'pause', 26);
  pp.onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  const markPlaying = () => $('#lyrics')?.classList.toggle('playing', !p.paused || p.currentTime > 0);
  p.onplay = p.onpause = () => { setIcon(); markPlaying(); if (p.paused) savePosition(true); };
  markPlaying();  // a page drawn while the song plays (Video › Audio, Karaoke › Audio) gets no play event: the lit line needs it now
  p.ontimeupdate = () => {
    const dur = p.duration || d.song.duration || 1;
    if (!seek.matches(':active')) { seek.value = (p.currentTime / dur) * 1000; fillRange(seek); }
    $('#ptime').textContent = `${fmtTime(p.currentTime)} / ${fmtTime(dur)}`;
    if (S.loopLine && p.currentTime >= S.loopLine.end) p.currentTime = S.loopLine.start;
    highlightNow();
    savePosition();
  };
  seek.oninput = () => { p.currentTime = (seek.value / 1000) * (p.duration || d.song.duration); };
  abBind($('#ab'), seek, d.song.id);
  const speeds = [1, 0.85, 0.7];
  $('#speed').textContent = p.playbackRate + '×';
  $('#speed').onclick = () => { const i = (speeds.indexOf(p.playbackRate) + 1) % speeds.length; p.playbackRate = speeds[i]; p.preservesPitch = true; $('#speed').textContent = speeds[i] + '×'; };
  $('#loop').onclick = () => {
    if (S.loopLine) { S.loopLine = null; $('#loop').classList.remove('on'); return; }
    if (S.ab) { abClear(); abBind($('#ab'), seek, d.song.id); }  // one loop at a time
    const now = $('#lyrics .line.now') || lines[0];
    const s = parseFloat(now.dataset.start), e = parseFloat(now.dataset.end);
    if (isNaN(s)) return toast('This line has no timing.');
    S.loopLine = { start: Math.max(0, s - 0.2), end: e + 0.3 }; $('#loop').classList.add('on');
    if (p.paused) { p.currentTime = S.loopLine.start; p.play(); }
  };
  const lang = d.song.lang;
  const toggle = async (k, btn) => { await setRdg(lang, k, !rdg(lang, k)); btn.classList.toggle('on', rdg(lang, k)); $('#lyrics').classList.toggle('no-ruby', !topOn(lang)); drawLyrics(); highlightNow(true); };
  if ($('#ruby')) $('#ruby').onclick = e => toggle('ruby', e.currentTarget);
  bindSync(); bindGuide(); bindKey();
  if ($('#roman')) $('#roman').onclick = e => toggle('ro', e.currentTarget);
  setIcon();
}
function highlightNow(force) {
  const p = player(), t = p.currentTime;
  const lines = $$('#lyrics .line');
  let cur = null;
  for (const l of lines) { const s = parseFloat(l.dataset.start); if (!isNaN(s) && s <= t + 0.15) cur = l; }
  if (cur && parseFloat(cur.dataset.end) + 1.2 < t) { const next = cur.nextElementSibling; if (!next || parseFloat(next.dataset.start) > t + 1.5) cur = cur; }
  const prev = $('#lyrics .line.now');
  if (prev !== cur || force) {
    prev?.classList.remove('now');
    if (cur) { cur.classList.add('now'); if (!p.paused) cur.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
  }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'song' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const p = player();
  if (e.code === 'Space' && p.src) { e.preventDefault(); p.paused ? p.play() : p.pause(); }
  if (e.key === 'ArrowLeft') p.currentTime -= 5;
  if (e.key === 'ArrowRight') p.currentTime += 5;
});
async function drawLlm() {
  const box = $('#llm-actions'); if (!box) return;
  const r = await api('llm_status');
  if (!box.isConnected) return;
  const model = S.boot.settings.llm_model || 'qwen3:8b';
  const size = isMac() ? '' : tr(', about 1.7 GB');
  if (r.busy) {
    $('#llm-state').textContent = tr('Setting up the local AI… It carries on if you leave this page.');
    box.innerHTML = '<span class="spin"></span>';
    return;
  }
  if (!r.running) {
    if (r.can_builtin) {
      $('#llm-state').textContent = r.builtin ? tr("The local AI is installed but didn't start.") + (r.error ? ' ' + r.error : '')
        : tr('Not set up yet. One button: かしもち downloads the local AI (Ollama{size}) and the translation model into its own folder. Nothing else to install.').replace('{size}', size);
      box.innerHTML = `<button class="btn primary" id="llm-install">${icon('download', 18)} ${tr(r.builtin ? 'Try again' : 'Set up the local AI')}</button>`;
      $('#llm-install').onclick = async () => { await call('llm_install'); if ($('#llm-step')) $('#llm-step').textContent = tr('Starting…'); drawLlm(); };
    } else {
      $('#llm-state').textContent = tr('Not running. Install Ollama (free), open it, then press Check again.');
      box.innerHTML = `<button class="btn tonal" id="llm-get">${icon('download', 18)} Get Ollama</button><button class="btn" id="llm-check">${tr('Check again')}</button>`;
      $('#llm-get').onclick = () => api('open_url', { url: 'https://ollama.com/download' });
      $('#llm-check').onclick = drawLlm;
    }
    return;
  }
  const where = r.builtin ? tr('Built in') : tr('Your Ollama');
  $('#llm-state').textContent = r.has_model ? tr('{w}, with {m} ready.').replace('{w}', where).replace('{m}', model) : tr("{w}. {m} isn't downloaded yet.").replace('{w}', where).replace('{m}', model);
  box.innerHTML = (r.has_model ? `<span class="tag good">${tr('Ready')}</span>` : `<button class="btn primary" id="llm-pull">${icon('download', 18)} ${tr('Download {m}').replace('{m}', esc(model))}</button>`) +
    (r.builtin ? `<button class="btn small" id="llm-rm" title="${tr('Removes the built-in local AI and its models')}">${icon('trash', 16)}</button>` : '');
  if ($('#llm-pull')) $('#llm-pull').onclick = async () => { await call(r.builtin ? 'llm_install' : 'llm_pull'); if ($('#llm-pull')) $('#llm-pull').disabled = true; if ($('#llm-step')) $('#llm-step').textContent = tr('Starting…'); };
  if ($('#llm-rm')) $('#llm-rm').onclick = async () => {
    if (!(await confirmSheet(tr('Remove the local AI?'), tr('Its engine and models are deleted from かしもち\'s folder. Translations with the local AI stop until you set it up again.'), tr('Remove'), true))) return;
    await call('llm_remove'); toast(tr('The local AI is removed.')); drawLlm();
  };
}
S.listeners.llm = [m => {
  const el = $('#llm-step'); if (!el) return;
  const left = m.eta != null && m.eta >= 0 ? ' · ' + etaWords(m.eta) : '';
  el.textContent = m.step + left;
  if (m.done || m.error) { toast(m.step, m.error ? 'bad' : ''); drawLlm(); }
}];
// Translations: "Translate" makes them (one or several languages at once, with a service set up here);
// the chip next to it picks the ones shown under the lyrics, two at most
const trLangName = (d, id) => { const a = (d.tr_available || []).find(x => x.id === id); return !a ? '' : a.id === 'subs' ? tr('Subtitles') : (UI_LANGS.find(([c]) => c === a.lang) || [, a.lang])[1]; };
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
      if (S.page !== 'song' || S.song?.song?.kind === 'video' || !$('#lyrics') || !$('#tr-btn')) return pageSong({ id: fresh.song.id });
      // (V, 19 Dec) only the lyrics and these chips are drawn again, so the page doesn't move
      Object.assign(S.song, { lines: fresh.lines, tr_shown: fresh.tr_shown, tr_available: fresh.tr_available }); drawLyrics(); highlightNow();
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
async function reanalyze(id) {
  toast('Analyzing the words again…');
  const fresh = await call('reanalyze', { id });
  if (S.song?.song?.id !== id || !['song', 'video'].includes(S.page)) {  // from the song's card: nothing on screen to redraw
    return toast(`Done: ${plural(fresh.words.filter(w => w.picked).length, 'word')} picked for ${levelName(fresh.song.lang)}.`);
  }
  S.song.lines = fresh.lines; S.song.words = fresh.words; S.song.song = fresh.song;
  S.selectedSong = null;
  if (S.song.song.kind === 'video') { pageVideo(fresh); } else { drawLyrics(); drawWords(); highlightNow(true); }
  toast(`Done: ${plural(fresh.words.filter(w => w.picked).length, 'word')} picked for ${levelName(fresh.song.lang)}.`);
}
function editSongInfo(song, after) {
  const s = song && song.id ? song : S.song.song;
  const native = ['ko', 'ja', 'zh'].includes(s.lang);
  const hasNative = t => /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]/.test(t || '');
  // a title still in the native script (as most sites give it) starts the native fields
  const tn = s.title_native || (hasNative(s.title) ? s.title : ''), an = s.artist_native || (hasNative(s.artist) ? s.artist : '');
  const sh = sheet(`<div class="row" style="justify-content:space-between;align-items:center"><h2>Song details</h2><button class="btn small tonal" id="mb-find">${icon('search', 16)} ${tr('Find the details')}</button></div><div class="stack" style="margin-top:14px">
    <div class="field"><label>${tr('Title')} <span class="faint">${tr('(alphabet)')}</span></label><input class="input notr" id="t" value="${esc(s.title)}"></div>
    <div class="field"><label>${tr('Artist')} <span class="faint">${tr('(alphabet)')}</span></label><input class="input notr" id="a" value="${esc(s.artist || '')}"></div>
    ${native ? `<div class="section-title" style="margin:6px 0 -4px">${tr('Native script (optional)')}</div>
    <div class="hint" style="margin:0 4px">${tr('As written in the song\'s language: kana and kanji, Chinese characters, hangul…')}</div>
    <div class="field"><label>Title</label><input class="input notr" id="tn" lang="${esc(s.lang)}" value="${esc(tn)}"></div>
    <div class="field"><label>Artist</label><div class="row" style="gap:8px"><input class="input notr" id="an" lang="${esc(s.lang)}" value="${esc(an)}" style="flex:1">
      <button class="btn tonal" id="nm-fill" title="${tr('Write the native names in the alphabet, in the fields above')}">${icon('sparkle', 16)} ${tr('Write in the alphabet')}</button></div></div>` : ''}
    <div class="field"><label>${tr('Language')}</label><select class="input" id="lg">
      <option value="auto" ${!s.lang || s.lang === 'auto' ? 'selected' : ''}>${tr('Not recognised')}</option>
      <optgroup label="${tr('Studied: words, cards and lyrics')}">${(S.boot.languages || []).map(l => `<option value="${l.code}" ${s.lang === l.code ? 'selected' : ''}>${esc(l.native)} · ${tr(l.name)}</option>`).join('')}</optgroup>
      <optgroup label="${tr('Lyrics and karaoke only (not studied yet)')}">${(S.boot.other_languages || []).map(l => `<option value="${l.code}" ${s.lang === l.code ? 'selected' : ''}>${esc(l.native)} · ${tr(l.name)}</option>`).join('')}</optgroup>
    </select><div class="faint" style="font-size:13px;margin-top:4px">${tr('If the lyrics were written down in the wrong language, use Transcribe again after changing it.')}</div></div>
    <div class="field"><label>Tags</label><div class="chips" id="tg" style="margin:2px 0 8px"></div>
      <div class="row" style="gap:8px"><input class="input" id="tgn" placeholder="${tr('Add a tag: a genre, an album, a drama, a mood…')}" autocomplete="off" style="flex:1">
      <button class="btn tonal" id="g-find" title="${tr('Look up the genre and add it as a tag')}">${icon('search', 16)} ${tr('Genre')}</button></div></div></div>
    <div class="hint" style="margin-top:14px">The title and artist are used to find synced lyrics online. Tags group your songs: search and filter by them in the Library and in Karaoke. Which names show on the cards is set in Settings › Look.</div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
  const fill = $('#nm-fill', sh.el);
  if (fill) fill.onclick = async () => {
    fill.disabled = true;
    try {
      const r = await api('romanize_names', { id: s.id, title: $('#tn', sh.el).value, artist: $('#an', sh.el).value });
      if (r.title) $('#t', sh.el).value = r.title;
      if (r.artist) $('#a', sh.el).value = r.artist;
      if (!r.title && !r.artist) toast("Nothing to write in the alphabet.");
    } catch (e) { toast(e.message, 'bad'); }
    fill.disabled = false;
  };
  let tags = (() => { const fromList = (S.songs || []).find(x => x.id === s.id)?.tags; let t = fromList || s.tags || [];
    if (typeof t === 'string') try { t = JSON.parse(t); } catch (e) { t = []; } return [...t]; })();
  const drawTags = () => {
    $('#tg', sh.el).innerHTML = tags.length ? tags.map((t, i) => `<button class="chip on" data-i="${i}" title="${tr('Remove')}">${esc(t)} ${icon('close', 12)}</button>`).join('') : `<span class="faint">${tr('No tags yet.')}</span>`;
    $$('#tg .chip', sh.el).forEach(b => b.onclick = () => { tags.splice(+b.dataset.i, 1); drawTags(); });
  };
  const addTag = v => { v = (v ?? $('#tgn', sh.el).value).trim(); if (v && !tags.includes(v)) tags.push(v); $('#tgn', sh.el).value = ''; drawTags(); };
  $('#tgn', sh.el).onkeydown = e => { if ((e.key === 'Enter' && !$('.tag-sug .on')) || e.key === ',') { e.preventDefault(); addTag(); } };
  tagSuggest($('#tgn', sh.el), v => addTag(v), () => tags, gone => { tags = tags.filter(t => t !== gone); drawTags(); });
  drawTags();
  $('#mb-find', sh.el).onclick = () => mbFind(s, sh, addTag);  // MusicBrainz, covers, Wikidata (parts/song-mb.js)
  $('#g-find', sh.el).onclick = async () => {
    const b = $('#g-find', sh.el); b.disabled = true;
    try { const g = await api('find_genre', { id: s.id, title: $('#t', sh.el).value, artist: $('#a', sh.el).value }); if (g) addTag(g); else toast("No genre found for this song. You can type one."); }
    catch (e) { toast(e.message, 'bad'); }
    b.disabled = false;
  };
  $('#ok', sh.el).onclick = async () => {
    if (!$('#t', sh.el).value.trim()) { toast(tr('A song needs a title.'), 'bad'); return; }
    addTag();
    await call('update_song', { id: s.id, title: $('#t', sh.el).value, artist: $('#a', sh.el).value,
      ...(native ? { title_native: $('#tn', sh.el).value, artist_native: $('#an', sh.el).value } : {}) });
    await call('set_tags', { id: s.id, tags });
    const lg = $('#lg', sh.el).value;
    if (lg !== (s.lang || 'auto')) {
      await call('set_language', { id: s.id, lang: lg }); s.lang = lg; await loadSongs();
      // lyrics written down from the singing were written in the language the app thought it was: offer to redo them
      if (/^(Transcription|Subtitles)/.test(s.lyrics_source || '') && lg !== 'auto' && s.status === 'ready') {
        sh.close();
        const name = LANG_LABEL[lg] || lg;
        if (await confirmSheet(tr('Write the lyrics down again in {lang}?').replace('{lang}', name),
          tr('They were written down from the singing in the language the app thought the song was in. Your cards stay; lyrics you edited are replaced.'), tr('Write them again'))) {
          await call('retranscribe', { id: s.id });
          toast(tr('Writing the lyrics down again…'));
        }
        return typeof after === 'function' ? after() : pageSong({ id: s.id });
      }
    }
    sh.close(); typeof after === 'function' ? after() : pageSong({ id: s.id });
  };
}
function retranscribeSheet(id) {
  const models = S.boot.models;
  const sh = sheet(`<h2>Transcribe again</h2><p class="muted">Writes the lyrics down again from the audio. Your cards stay as they are.</p>
    <div class="field" style="margin-top:14px"><label>Speech model</label><select class="input" id="m">${models.map(m => `<option value="${m.id}" ${m.id === S.boot.settings.model ? 'selected' : ''}>${modelLabel(m)}</option>`).join('')}</select></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Start</button></div>`);
  $('#ok', sh.el).onclick = async () => { await call('retranscribe', { id, model: $('#m', sh.el).value }); sh.close(); pageSong({ id }); };
}
function modelLabel(m) { return ({ turbo: 'Turbo — accurate and fast (recommended)', small: 'Small — quickest, less accurate', medium: 'Medium', 'large-v3': 'Large — most accurate, slowest', base: 'Base — for phones with less memory', tiny: 'Tiny — quickest, least accurate' }[m.id] || m.id) + (m.size ? ` · ${m.size}` : ''); }

