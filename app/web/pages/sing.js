// Karaoke section: the songs to sing, singing a song, intro and breaks. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ KARAOKE SECTION
// Two sections share the app: Study (everything to learn from a song) and Karaoke (only what's needed to sing).
// The rail shows the pages of the section you're in; each section remembers the page you were on.
const PAGE_SEC = { karaoke: 'karaoke', sing: 'karaoke', studio: 'karaoke', kqueue: 'karaoke', ktakes: 'karaoke', kstudio: 'karaoke', kpractice: 'karaoke', kplaylists: 'karaoke', kplaylist: 'karaoke' };
const pageSection = p => PAGE_SEC[p] || (p === 'settings' ? (S.sec || 'study') : 'study');
const playingPage = () => S.page === 'song' || S.page === 'sing';
function showSection(sec) {
  S.sec = sec;
  $('#app').dataset.sec = sec;
  $$('#sec-sw button').forEach(b => b.classList.toggle('on', b.dataset.sec === sec));
}
$$('#sec-sw button').forEach(b => b.onclick = () => {
  const sec = b.dataset.sec;
  if (sec === S.sec && S.page !== 'settings') return;
  // (V, 19 Dec) a song playing (on its page or in the mini player) goes on in the other mode: its Karaoke page or its
  // Study page, where it is, instead of the page last open there (an older song, paused)
  api('settings_update', { values: { section: sec } }).then(x => S.boot.settings = x).catch(() => { });
  const d = playingPage() ? S.song : S.mini?.d, on = d && !isClip(d) && !player().paused ? d.song : null;
  if (on && sec === 'karaoke' && on.kind !== 'video' && on.audio) return go('sing', { id: on.id });
  if (on && sec === 'study') return go('song', { id: on.id });
  const last = (S.lastPage || {})[sec];
  go(last ? last.page : (sec === 'karaoke' ? 'karaoke' : 'home'), last ? last.params : {});
});

// ---------------------------------------------------------------- the songs to sing
const songBusy = s => ['working', 'queued'].includes(s.status);
const songFailed = s => ['failed', 'stopped'].includes(s.status);
// a song added from here that didn't work stays in view (with why), instead of only showing up in the Study library
function singable(s) { return (s.kind || 'song') !== 'video' && !String(s.id).startsWith('pending-x') && ((s.status === 'ready' && s.audio) || songBusy(s) || songFailed(s)); }
function karaTile(s) {
  return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      ${s.lang && LANG_LABEL[s.lang] ? `<span class="lang-pill" lang="${s.lang}">${LANG_LABEL[s.lang]}</span>` : ''}
      <span class="k-play">${icon('play', 34)}</span></div>
    <div class="meta">
      <div class="row" style="gap:6px;align-items:flex-start"><div style="flex:1;min-width:0"><div class="title notr">${nmH(s)}</div>
      <div class="artist notr">${nmH(s, 'artist')}</div></div><button class="icon-btn tile-more" data-more title="More">${icon('more', 20)}</button></div>
      <div class="foot"><span class="k-state">${karaState(s)}</span><span class="spacer"></span><span class="faint mono">${s.duration ? fmtTime(s.duration) : ""}</span></div>
    </div></div>`;
}
// the card's karaoke state: ready, being made (with its progress), or a button that makes it
function karaState(s, m) {
  // still being downloaded and written down: the same progress as in the Library, then the karaoke version
  if (songFailed(s)) return `<span class="tag ${s.status === 'stopped' ? '' : 'bad'}" title="${esc(s.error || '')}">${tr(s.status === 'stopped' ? 'Stopped' : 'Didn\'t work')}</span>`;
  if (songBusy(s)) return `<span class="k-busy"><span class="step ellipsis faint">${esc(s.step || 'Waiting…')}</span>${progressBar(s)}</span>`;
  if (s.kara) return `<span class="tag good">${tr('Ready to sing')}</span>`;
  const b = m || s.kara_busy;
  if (b) {
    const pct = Math.round((b.progress || 0) * 100);
    return `<span class="k-busy"><span class="row" style="gap:8px"><span class="k-bar"><i style="width:${pct}%"></i></span><span class="mono faint">${pct}%</span></span><span class="faint ellipsis">${b.model ? tr('Downloading the voice model…') : tr('Making the karaoke version…')}</span></span>`;
  }
  return `<button class="tag k-make" data-make title="${tr('Takes the singer\'s voice out, once for this song')}">${icon('mic', 13)} ${tr('Make karaoke')}</button>`;
}
function setKaraState(id, m) {
  const s = S.songs.find(x => x.id === id), el = $(`.k-tile[data-id="${CSS.escape(id)}"] .k-state`);
  if (!s || !el) return;
  el.innerHTML = karaState(s, m);
}
async function startKaraoke(id) {
  const s = S.songs.find(x => x.id === id);
  setKaraState(id, { progress: 0 });
  try {
    const v = await api('vocals_status');
    if (!v.have) {  // the separation model first (once), then the karaoke versions asked for meanwhile
      if (S.vocKaraoke) (S.karaWait ||= []).push(id);
      else { S.vocKaraoke = id; await call('download_vocal_model'); }
      if (s) s.kara_busy = { progress: 0, model: true };
      setKaraState(id);
      return;
    }
    const r = await call('make_karaoke', { id });
    if (r && r.waiting) { if (s) s.kara_busy = null; setKaraState(id); toast(tr('It starts as soon as the song is ready.')); }
  } catch (e) { if (s) s.kara_busy = null; setKaraState(id); }
}
S.listeners.kara.push(m => {
  const s = S.songs?.find(x => x.id === m.id); if (!s) return;
  if (m.done) { s.kara = true; s.kara_busy = null; }
  else if (m.error || m.stopped) s.kara_busy = null;
  else s.kara_busy = m;
  if (S.page === 'karaoke') setKaraState(m.id);
});
S.listeners.vocals.push(m => {
  if (S.page !== 'karaoke') return;
  [S.vocKaraoke, ...(S.karaWait || [])].filter(Boolean).forEach(id => {
    const s = S.songs.find(x => x.id === id); if (!s || s.kara) return;
    s.kara_busy = m.error ? null : { progress: m.progress || 0, model: true };
    setKaraState(id);
  });
});
async function pageKaraoke() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Sing</h1><div class="sub">Pick a song and sing along: the singer's voice is taken out and the lyrics light up as they're sung.</div></div>
      <button class="btn primary" id="k-add" data-tu="magnetic" style="margin-left:auto;align-self:center">${icon('plus', 18)} Add a song</button></div>
    <div class="row k-filters" style="margin-bottom:18px;flex-wrap:wrap;gap:10px">${searchBox('k-q', 'Search your songs')}
      <div class="seg" id="k-f"><button data-f="all" class="on">All</button><button data-f="ready">Ready to sing</button></div>
      <select class="input" id="k-lang" aria-label="Languages"></select><select class="input notr" id="k-tag" aria-label="Tags"></select><select class="input notr" id="k-artist" aria-label="Artist"></select>
      <select class="input" id="k-sort" aria-label="Sort">${[['added', 'Recently added'], ['sung', 'Recently sung'], ['most', 'Most sung'], ['az', 'A–Z']].map(([k, l]) => `<option value="${k}" ${(S.boot.settings.kara_sort || 'added') === k ? 'selected' : ''}>${tr(l)}</option>`).join('')}</select>
      <button class="btn small tonal" id="k-rand" title="Pick a song for me">${icon('sparkle', 15)} ${tr('Surprise me')}</button>
      <button class="btn small" id="k-genres" hidden>${icon('search', 15)} ${tr('Find missing genres')}</button></div>
    <div class="proc-slot"></div><div class="songs" id="k-grid"></div>
  </div>`;
  let f = 'all';
  const KF = S.kf ||= { lang: '', tag: '', artist: '' };
  const fillSel = (sel, label, values, cur, name = x => x) => {
    sel.innerHTML = `<option value="">${tr(label)}</option>` + values.map(v => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(name(v))}</option>`).join('');
    sel.classList.toggle('on', !!cur);
  };
  const filters = () => {
    const all = S.songs.filter(singable);
    const uniq = k => [...new Set(all.map(s => s[k]).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    fillSel($('#k-lang'), 'All languages', uniq('lang').filter(l => l !== 'auto'), KF.lang, l => LANG_LABEL[l] || l);
    fillSel($('#k-tag'), 'All tags', [...new Set(all.flatMap(s => s.tags || []))].sort((a, b) => a.localeCompare(b)), KF.tag);
    fillSel($('#k-artist'), 'All artists', uniq('artist'), KF.artist);
    $('#k-genres').hidden = !all.some(s => s.status === 'ready' && !s.genre && !s.genre_tagged);
  };
  const draw = () => {
    const q = $('#k-q').value.trim().toLowerCase();
    filters(); drawProcessing();
    const list = S.songs.filter(singable).filter(s => f === 'all' || s.kara)
      .filter(s => (!KF.lang || s.lang === KF.lang) && (!KF.tag || (s.tags || []).includes(KF.tag)) && (!KF.artist || s.artist === KF.artist))
      .filter(s => !q || `${nmAll(s)} ${(s.tags || []).join(' ')}`.toLowerCase().includes(q));
    const sort = S.boot.settings.kara_sort || 'added';
    if (sort === 'sung') list.sort((a, b) => (b.sung_at || 0) - (a.sung_at || 0));
    else if (sort === 'most') list.sort((a, b) => (b.sung_count || 0) - (a.sung_count || 0) || (b.sung_at || 0) - (a.sung_at || 0));
    else if (sort === 'az') list.sort((a, b) => nm(a).localeCompare(nm(b)));
    S.kvisible = list;
    $('#k-grid').innerHTML = list.length ? list.map(karaTile).join('') :
      `<div class="card empty" style="grid-column:1/-1">${S.songs.some(singable) ? 'No song matches.' : 'Songs you add show up here, ready to sing.'}</div>`;
    $$('#k-grid .k-tile').forEach(t => {
      const s = S.songs.find(x => x.id === t.dataset.id);
      t.onclick = e => { if (songFailed(s) && !e.target.closest('[data-more]')) return go('song', { id: s.id }); if (songBusy(s)) return toast('It shows up ready to sing once its lyrics and karaoke version are done.'); if (e.target.closest('[data-make]')) { e.stopPropagation(); return startKaraoke(s.id); } if (e.target.closest('[data-more]')) { e.stopPropagation(); return karaTileMenu(e.target.closest('[data-more]'), s); } go('sing', { id: s.id }); };
      t.oncontextmenu = e => { e.preventDefault(); karaTileMenu({ x: e.clientX, y: e.clientY }, s); };
    });
  };
  S.kdraw = draw;
  onSearch('k-q', draw);
  $('#k-sort').onchange = e => { S.boot.settings.kara_sort = e.target.value; api('settings_update', { values: { kara_sort: e.target.value } }).catch(() => { }); draw(); };
  $('#k-rand').onclick = () => {  // among the songs shown, the ready ones first
    const pool = (S.kvisible || []).filter(s => s.kara); const any = pool.length ? pool : (S.kvisible || []).filter(s => !songBusy(s) && !songFailed(s));
    if (!any.length) return toast('No song to pick yet.');
    go('sing', { id: any[Math.floor(Math.random() * any.length)].id });
  };
  [['#k-lang', 'lang'], ['#k-tag', 'tag'], ['#k-artist', 'artist']].forEach(([sel, k]) => $(sel).onchange = e => { KF[k] = e.target.value; draw(); });
  $('#k-genres').onclick = async () => { const n = await api('find_missing_genres'); $('#k-genres').disabled = true; toast(tr('Looking up the genre of {n} songs…').replace('{n}', n)); };
  $$('#k-f button').forEach(b => b.onclick = () => { f = b.dataset.f; $$('#k-f button').forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $('#k-add').onclick = () => {
    const sh = sheet(`<h2 style="margin-bottom:0">Add a song</h2><div class="or-video">or clip</div><div id="k-addf">${addFormHtml()}</div>
      <div class="row" style="justify-content:flex-end;margin-top:16px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="k-add-go">${icon('plus', 18)} Add</button></div>`);
    // added from here: its karaoke version is made as soon as its lyrics are ready (the voice model first, if needed)
    bindAddForm($('#k-addf'), $('#k-add-go'), { extra: { karaoke: true }, leave: () => sh.close?.(), added: async () => {
      sh.close?.(); $('.scrim')?.remove();
      await loadSongs(); draw();
      try { const v = await api('vocals_status'); if (!v.have && !S.vocKaraoke) { S.vocKaraoke = '-'; api('download_vocal_model'); } } catch (e) { }  // '-': the app makes the version itself
    } });
  };
  draw();
}
function karaTileMenu(anchor, s) { karaSongMenu(anchor, s, 'card'); }  // parts/song-menu.js

// ---------------------------------------------------------------- singing a song
// Only what's needed to sing: the karaoke lyrics, the guide vocal, the key. No word cards, no translation.
async function pageSing({ id, practice }) {
  const navAt = S.nav;
  let d;
  const back = S.backFrom?.song?.id === id ? S.backFrom : null; S.backFrom = null;
  if (back && S.songs?.length) d = back;
  else try { [d] = await Promise.all([api('song', { id }), S.songs?.length ? null : loadSongs()]); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  api('party_now', { id }).catch(() => { });  // (KM remote shows it: parts/party-host.js)
  if (isClip(d) || !d.song.audio) return go('song', { id });
  // practice tools (practise a part, A–B loop) only when the song is opened from the Practice tab
  const pracMode = !!practice || (S.prac?.on && S.prac.song === id) || (!!back && S.pracSong === id);
  S.pracSong = pracMode ? id : null;
  if (!pracMode) { if (S.prac?.on) pracStop(true); abClear(); }
  const s = d.song, st = S.boot.settings, ready = !!d.karaoke?.ready;
  d.karaoke_view = ready;  // always karaoke here, without changing the view saved for Study
  S.song = d;
  S.vid = { hide: false, cur: -1, full: false };
  if (!(S.sungMark === id && player().dataset.song === id)) S.sungMark = null;  // back from the mini player: still counted
  const cover = s.thumb ? media(`/media/covers/${s.thumb}`) : '';
  $('#main').innerHTML = `<div class="page sing" style="max-width:1400px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" title="Back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 class="notr" style="font-size:26px">${nmH(s)}</h1><div class="artist notr">${nmH(s, 'artist')}</div>${langAsk(s)}</div>
      <div class="sing-actions"><div id="kara-box" class="float-box">${d.karaoke?.busy ? karaBar(d.karaoke.busy) : ''}</div>
        <div class="row" style="gap:8px"><button class="icon-btn" id="s-help" title="Keyboard shortcuts (?)">${icon('keyboard', 20)}</button><button class="btn tonal" id="lyrics-btn">${icon('edit', 18)} Lyrics</button><button class="btn tonal" id="s-save" title="Save the instrumental or a karaoke video">${icon('download', 18)} Save</button><button class="btn tonal" id="to-study">${icon('cards', 18)} Study this song</button><button class="icon-btn" id="s-more" title="${tr('More')}">${icon('more')}</button></div></div>
    </div>
    ${pracMode ? '<div class="prac-layout">' : ''}<div id="vstage">
      <div class="vbox ${d.video ? '' : 'novideo'}" id="vbox">
        ${d.video ? `<video id="vv" ${IOS ? '' : `src="${media(d.video)}"`} preload="auto" muted playsinline></video>` : `<div class="sing-bg" style="${cover ? `background-image:url('${cover}')` : ''}"></div>`}
        <div class="vsub kara away ${topOn(s.lang) ? '' : 'no-ruby'}" id="vsub" lang="${s.lang}" style="--sub-scale:${lk('sub_scale') || 1}"></div>
        <div class="sing-title" id="s-title" hidden><div class="t">${nmH(s)}</div><div class="a">${nmH(s, 'artist')}</div>${titleNext()}</div>
        <div class="sing-count" id="s-count" hidden><span></span><span></span><span></span></div>
        <div class="sing-break" id="s-break" hidden><span class="faint">${icon('music', 16)}</span><div class="bar"><i></i></div><span class="mono" id="s-break-t"></span></div>
        <button class="btn tonal sing-skip" id="s-skip" hidden></button>
        <canvas class="sing-pitch" id="s-pitch" hidden></canvas>
        <div class="prac-chip" id="s-pracind" hidden></div>
        <div class="sing-rec" id="s-recind" hidden><b>●</b> REC <span class="mono" id="s-rect">0:00</span></div>
        ${ready ? '' : `<div class="sing-make"><div class="card" style="max-width:440px;text-align:center">${d.karaoke?.busy ? karaMaking() : `
          <h2>Make the karaoke version</h2><p class="muted">かしもち takes the singer's voice out and keeps the music. It's made once for this song.</p>
          <button class="btn primary" id="sing-make">${icon('mic', 18)} Make it</button>`}</div></div>`}
      </div>
      <div class="vcontrols">
        <button class="icon-btn filled" id="v-pp" title="Play or pause" ${ready ? '' : 'disabled'}>${icon('play', 26)}</button>
        <button class="icon-btn" id="s-restart" title="From the start"><svg class="ic" viewBox="0 0 24 24" width="22" height="22"><path d="M6 5h2.2v14H6zM19 5v14L9 12z" fill="currentColor"/></svg></button>${stepBtns()}
        <span class="time mono muted" id="v-time">0:00 / ${fmtTime(s.duration)}</span>
        <input type="range" id="v-seek" aria-label="Position in the song" min="0" max="1000" value="0">${ready && pracMode ? abHtml() : ''}
        <span class="vlook-wrap mix-wrap"><button class="icon-btn" id="s-mix" title="Music and guide vocal volume">${icon('speaker')}</button></span>${keyCtl(d)}
        <span class="mic-ctl ${S.mic ? 'on' : ''}"><button class="icon-btn" id="s-mic" title="Microphone on or off (M)">${icon('mic')}</button><span class="mic-meter"><i id="s-level"></i></span>
          <span class="vlook-wrap mic-wrap rec-wrap"><button class="icon-btn rec-menu ${S.take ? 'rec-on' : ''}" id="s-recmenu" title="${recTitle()}">${icon(S.take ? 'stop' : 'record')}</button></span></span>
        <span class="sync-ctl" title="Size of the lyrics (- and +)"><button class="icon-btn" data-subsz="-1" title="Smaller">A−</button><span class="mono" id="subsz-v">${Math.round((lk('sub_scale') || 1) * 100)}%</span><button class="icon-btn" data-subsz="1" title="Bigger">A+</button></span>
        <span class="vlook-wrap"><button class="icon-btn" id="v-look" title="Lyrics: what's shown, style, sizes, position and sync">${icon('subtitles')}</button></span>
        <button class="icon-btn sq-btn" id="s-q" title="Queue (Q)">${icon('library')}<b class="sq-badge" id="s-qn"></b></button>
        <button class="icon-btn" id="v-full" title="Full screen (F)">${icon('expand')}</button>
      </div>
    </div>${pracMode ? '<section id="prac-side" aria-label="Practice"></section><aside id="prac-lyrics" aria-label="Lyrics"></aside></div>' : ''}
  </div>`;
  $('#back').onclick = () => go('karaoke'); bindLangAsk(s);  // (a song whose language wasn't sure: asked here too)
  $('#to-study').onclick = () => go('song', { id });
  if ($('#sing-make')) $('#sing-make').onclick = () => karaokeSheet(id);
  bindKara();
  iosAdopt();  // an iPhone: the page's video plays the song, with its sound (parts/media-mix.js)
  const p = player(), seek = $('#v-seek'), pp = $('#v-pp');
  // a song is sung from the start (from Study, the same song goes on where it is)
  loadSong({ ...d, song: { ...s, position: 0 } });
  pp.onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  if ($('#vv')) { $('#vv').onclick = () => pp.click(); $('#vv').ondblclick = e => { e.preventDefault(); videoFull(); }; }
  $('#s-restart').onclick = () => { p.currentTime = 0; S.vid.ka = undefined; singLyrics(true); };
  bindStep(p);
  $('#v-full').onclick = () => videoFull();
  if (S.keepFull) { S.keepFull = false; videoFull(true); }  // the next song of the queue, still in full screen (app.js go)
  $$('[data-subsz]').forEach(b => b.onclick = () => subSize(+b.dataset.subsz));
  applySubLook(); bindSubDrag(); bindGuide(); bindKey();
  $('#v-look').onclick = e => { e.stopPropagation(); lookPop(); };
  const lang = s.lang;
  const setIcon = () => pp.innerHTML = icon(p.paused ? 'play' : 'pause', 26);
  p.onplay = p.onpause = () => { setIcon(); if (p.paused) { savePosition(true); takeStop(); } };
  p.onseeking = () => { if (S.take && !S.take.starting) takeStop(); pitchRun(); };
  const ready0 = ready; $('#s-recmenu').onclick = e => { e.stopPropagation(); if (!S.take) recPop(id, ready0); else if (!S.take.starting) takeStop(); };
  if (!PITCH_PARKED) pitchLoad(id);
  if (ready) api('retime_check', { id }).catch(() => { });
  $('#s-mic').onclick = () => S.mic ? micOff() : micOn();

  $('#s-mix').onclick = e => { e.stopPropagation(); mixPop(); };
  $('#s-help').onclick = () => shortcutsSheet();
  $('#lyrics-btn').onclick = () => lyricsSheet();
  $('#s-q').onclick = () => sqToggle();
  if ($('#s-prac')) $('#s-prac').onclick = e => { e.stopPropagation(); pracPop(); };
  if (S.prac && S.prac.song !== id) pracStop(true); else if (S.prac) pracChip();
  if ($('#prac-side')) pracPop();  // Practice: its settings beside the player
  sqBadge(); if (S.sqOpen) sqPanel();
  $('#s-more').onclick = e => karaSongMenu(e.currentTarget, S.songs.find(x => x.id === id) || s, 'page');  // the same menu as its card
  $('#s-save').onclick = e => menu(e.currentTarget, [
    { icon: 'music', label: 'The instrumental (.m4a)', run: () => saveInstrumental(id) },
    { icon: 'subtitles', label: tr('The instrumental with timed lyrics (.m4a + .lrc)'), run: () => saveKaraokePack(id) },
    { icon: 'film', label: 'A karaoke video (.mp4)', run: () => saveKaraokeVideo(id) },
    ...(isPhone() ? [] : [{ icon: 'record', label: 'My takes', run: () => go('kstudio', { tab: 'takes', id }) }]),  // in the Studio
  ]);
  if (S.autoplay === id) { S.autoplay = null; setTimeout(() => { if (S.page === 'sing' && S.song?.song?.id === id && ready) p.play().catch(() => { }); }, 1200); }
  p.ontimeupdate = () => {
    if (S.page !== 'sing') return;
    const dur = p.duration || s.duration || 1;
    if (!seek.matches(':active')) { seek.value = p.currentTime / dur * 1000; fillRange(seek); }
    $('#v-time').textContent = `${fmtTime(p.currentTime)} / ${fmtTime(dur)}`;
    if (!S.sungMark && ready && !p.paused && p.currentTime > Math.min(30, dur / 2)) { S.sungMark = id; api('song_sung', { id }).catch(() => { }); }
    singLyrics();
    savePosition();
  };
  p.onended = () => {
    takeStop();
    const sg = S.sing || {};
    if (queue()[0] && !sg.noNext && sg.song === id) sg.endedAt = performance.now();  // the Up next card counts on
    else afterSong();
  };
  seek.oninput = () => { p.currentTime = seek.value / 1000 * (p.duration || s.duration); };
  abBind($('#ab'), seek, id);
  setIcon();
  singLyrics(true);
}
// ---------- intro and breaks ----------
// The title card shows at the start; when there's a gap of music before the next line, a bar shows how long is
// left, the next line already shows, three dots count down its last 3 seconds, and a long gap can be skipped.
const SING_GAP = 5, SING_SKIP = 10;
function singGaps() {
  const timed = S.song.lines.filter(l => l.start != null).sort((x, y) => x.start - y.start);
  const gaps = [];
  let prev = 0;
  // before the first line there's always a gap (however short): the lyrics only come in as the singing nears
  timed.forEach((l, i) => { if (i === 0 ? l.start > 0.2 : l.start - prev >= SING_GAP) gaps.push({ from: i === 0 ? -1 : prev, to: l.start, intro: i === 0 }); prev = Math.max(prev, l.end ?? l.start); });
  const outro = S.song.song.outro;  // set in the Studio: the song's end starts there
  return { gaps, first: timed[0]?.start ?? 0, last: outro != null ? Math.max(0, outro - 1) : Math.max(0, ...timed.map(l => l.end ?? l.start)) };
}
function singLoop() {
  requestAnimationFrame(singLoop);
  if (S.page !== 'sing' || !S.song?.lines || !$('#s-count')) return;
  const sg = S.sing ||= {};
  if (sg.song !== S.song.song.id) Object.assign(sg, { song: S.song.song.id, noNext: false, endedAt: 0, ready: false }, singGaps());
  const p = player(), t = p.currentTime - (S.song.song.sync || 0);
  const gap = sg.gaps.find(g => t >= g.from - 0.05 && t < g.to);
  // title card: the first seconds, gone before the singing starts
  const titleOn = t < Math.min(8, Math.max(2.5, sg.first - 3)) && (p.currentTime > 0 || p.paused);
  $('#s-title').hidden = !titleOn;
  // the last 3 seconds before a line that comes after a gap: ● ● ●, one goes out each second
  const left = gap ? gap.to - t : 0;
  // the lyrics come in 5 seconds before the singing (at the start, and after a long break)
  // …and go away after the last line, in the outro
  const outro = sg.last > 0 && t > sg.last + 1.5;
  const lead = gap?.intro ? Math.min(3, Math.max(0, gap.to - 0.5)) : 5;  // the first line shows 3 s before it's sung
  $('#vsub')?.classList.toggle('away', !!(gap && left > lead) || outro || !sg.ready);
  sg.ready = true;
  const count = $('#s-count');
  count.hidden = !(gap && left <= 3 && left > 0);
  if (!count.hidden) {
    [...count.children].forEach((d, i) => d.classList.toggle('on', i < Math.ceil(left)));
    // just above the start of the line about to be sung
    const line = $('#vsub .kara-row.cur .vsub-line'), box = $('#vbox');
    if (line && box) {
      const r = line.getBoundingClientRect(), R = box.getBoundingClientRect();
      count.style.left = (r.left - R.left + 6) + 'px'; count.style.top = (r.top - R.top - 30) + 'px';
    }
  }
  // a longer gap: a bar with the time left until the next line
  const br = $('#s-break');
  br.hidden = !(gap && gap.to - gap.from >= 8 && left > 3 && !titleOn);
  if (!br.hidden) {
    br.querySelector('i').style.width = ((t - gap.from) / (gap.to - gap.from) * 100).toFixed(1) + '%';
    $('#s-break-t').textContent = fmtTime(Math.ceil(left));
  }
  // skip the intro or a long break: lands 3 seconds before the line, on the countdown
  const sk = $('#s-skip'), canSkip = gap && gap.to - gap.from >= SING_SKIP && left > 5;
  sk.hidden = !canSkip;
  const skip = canSkip ? (gap.intro ? 'intro' : 'break') : null;  // for KM remote's phones (features/party)
  if (sg.pSkip !== skip) { sg.pSkip = skip; api('party_now', { id: S.song.song.id, skip }).catch(() => { }); }
  if (canSkip) {
    const label = gap.intro ? tr('Skip the intro') : tr('Skip to the next line');
    if (sk.dataset.l !== label) { sk.dataset.l = label; sk.innerHTML = `${icon('next', 18)} ${esc(label)}`; }
    sk.onclick = () => { p.currentTime = gap.to - 3 + (S.song.song.sync || 0); };
  }
  if (S.prac?.on) pracTick(p); else upNextCard(sg, t, p);
}
// The outro: a small "Up next" card, the song's name and buttons on hover. The countdown to the next song runs its
// last 10 seconds, ending a little after this song ends (Settings › Karaoke and microphone; 1 second by default).
function upNextCard(sg, t, p) {
  const id = queue()[0], end = p.duration || S.song.song.duration || 0;
  const off = Math.max(0, +(S.boot.settings.next_offset ?? 1));
  const left = sg.endedAt ? -(performance.now() - sg.endedAt) / 1000 : end - p.currentTime;  // song left (< 0: ended)
  const toNext = left + off;
  let el = $('#vbox .nx-card');
  const show = id && end && !sg.noNext && (left <= 10 || (sg.last && t >= sg.last + 1)) && !$('.up-next');
  if (!show) { el?.remove(); return; }
  if (!el || el.dataset.id !== id) {
    el?.remove();
    const s = S.songs.find(x => x.id === id);
    el = document.createElement('div'); el.className = 'nx-card'; el.dataset.id = id;
    el.innerHTML = `<div class="nx-h"><span>${tr('Up next')}</span><span class="mono up-n"></span></div>
      <div class="nx-d"><div class="row" style="gap:10px;align-items:center"><div class="q-cover nx-cover" style="${s?.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
        <div style="min-width:0"><b class="notr">${s ? nmH(s) : esc(id)}</b><div class="faint notr">${s ? nmH(s, 'artist') : ''}</div></div></div>
      <div class="row" style="gap:8px;margin-top:10px"><button class="btn small" data-x>${tr('Cancel')}</button><button class="btn small primary" data-go>${tr('Sing now')}</button></div></div>`;
    el.onclick = e => {
      if (e.target.closest('[data-x]')) { sg.noNext = true; el.remove(); if (sg.endedAt) afterSong(); }
      if (e.target.closest('[data-go]')) { el.remove(); queueNext(); }
    };
    $('#vbox')?.appendChild(el);
  }
  const counting = toNext <= 10 && !(p.paused && !sg.endedAt);
  const n = el.querySelector('.up-n'), v = counting ? String(Math.max(1, Math.ceil(toNext))) : '';
  if (n.textContent !== v) n.textContent = v;
  el.classList.toggle('counting', counting);
  if (toNext <= 0 && sg.endedAt && !$('.scrim')) { el.remove(); sg.endedAt = 0; queueNext(); }
}
requestAnimationFrame(singLoop);

// the two staggered karaoke lines; here a click on a word doesn't open its card
function singLyrics(force) {
  if (S.page !== 'sing' || !S.song) return;
  const { a, timed } = karaokeAt(player().currentTime - (S.song.song.sync || 0));
  if (a === S.vid.ka && !force) return;
  S.vid.ka = a;
  drawKaraokeSub(a, timed);
  const box = $('#vsub'); if (box) box.onclick = null;
  memMark();
}
document.addEventListener('keydown', e => {
  if (S.page !== 'sing' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const p = player(), k = e.key.toLowerCase();
  if (e.code === 'Space') { e.preventDefault(); if (!$('#v-pp')?.disabled) p.paused ? p.play() : p.pause(); }
  else if (k === 'f') videoFull();
  else if (e.key === 'Escape' && S.vid.full) videoFull(false);
  else if (e.key === '-' || e.key === '_') subSize(-1);
  else if (e.key === '+' || e.key === '=') subSize(1);
  else if (k === 's' && !$('#s-skip')?.hidden) $('#s-skip').click();
  else if (k === 'm') $('#s-mic')?.click();
  else if (k === 'p' && !S.partyOn) togglePitch();
  else if (e.key === '?') shortcutsSheet();
  else if (k === 'n' && queue().length) queueNext();
  else if (k === 'q') sqToggle();
  else if (k === 't') $('#s-prac')?.click();
  else if (k === 'r' && !S.partyOn) { if (S.take) takeStop(); else if (S.song?.karaoke_view) takeStart(); }  // (no recording at a party)
  else if (e.key === 'ArrowLeft') p.currentTime -= 5;
  else if (e.key === 'ArrowRight') p.currentTime += 5;
  else return;
  e.stopImmediatePropagation();
}, true);
