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
  const last = (S.lastPage || {})[sec];
  go(last ? last.page : (sec === 'karaoke' ? 'karaoke' : 'home'), last ? last.params : {});
  api('settings_update', { values: { section: sec } }).then(x => S.boot.settings = x).catch(() => { });
});

// ---------------------------------------------------------------- the songs to sing
const songBusy = s => ['working', 'queued'].includes(s.status);
function singable(s) { return (s.kind || 'song') !== 'video' && !String(s.id).startsWith('pending-x') && ((s.status === 'ready' && s.audio) || songBusy(s)); }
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
  if (songBusy(s)) return `<span class="k-busy"><span class="step ellipsis faint">${esc(s.step || 'Waiting…')}</span>${progressBar(s)}</span>`;
  if (s.kara) return `<span class="tag good">${tr('Ready to sing')}</span>`;
  const b = m || s.kara_busy;
  if (b) {
    const pct = Math.round((b.progress || 0) * 100);
    return `<span class="k-busy"><span class="row" style="gap:8px"><span class="k-bar"><i style="width:${pct}%"></i></span><span class="mono faint">${pct}%</span></span><span class="faint ellipsis">${b.model ? tr('Downloading the voice model…') : tr('Making the karaoke version…')}</span></span>`;
  }
  return `<button class="tag k-make" data-make title="${tr('Takes the singer\'s voice out, once for this song')}">${icon('mic', 13)} ${tr('Make the karaoke version')}</button>`;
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
      <button class="btn tonal" id="k-add" style="margin-left:auto;align-self:center">${icon('plus', 18)} Add a song</button></div>
    <div class="row k-filters" style="margin-bottom:18px;flex-wrap:wrap;gap:10px"><input class="input" id="k-q" placeholder="Search your songs" style="max-width:300px">
      <div class="seg" id="k-f"><button data-f="all" class="on">All</button><button data-f="ready">Ready to sing</button></div>
      <select class="input" id="k-lang"></select><select class="input notr" id="k-tag"></select><select class="input notr" id="k-artist"></select>
      <select class="input" id="k-sort">${[['added', 'Recently added'], ['sung', 'Recently sung'], ['most', 'Most sung'], ['az', 'A–Z']].map(([k, l]) => `<option value="${k}" ${(S.boot.settings.kara_sort || 'added') === k ? 'selected' : ''}>${tr(l)}</option>`).join('')}</select>
      <button class="btn small tonal" id="k-rand" title="Pick a song for me">${icon('sparkle', 15)} ${tr('Surprise me')}</button>
      <button class="btn small" id="k-genres" hidden>${icon('search', 15)} ${tr('Find missing genres')}</button></div>
    <div class="songs" id="k-grid"></div>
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
    filters();
    const list = S.songs.filter(singable).filter(s => f === 'all' || s.kara)
      .filter(s => (!KF.lang || s.lang === KF.lang) && (!KF.tag || (s.tags || []).includes(KF.tag)) && (!KF.artist || s.artist === KF.artist))
      .filter(s => !q || `${nmAll(s)} ${(s.tags || []).join(' ')}`.toLowerCase().includes(q));
    const sort = S.boot.settings.kara_sort || 'added';
    if (sort === 'sung') list.sort((a, b) => (b.sung_at || 0) - (a.sung_at || 0));
    else if (sort === 'most') list.sort((a, b) => (b.sung_count || 0) - (a.sung_count || 0) || (b.sung_at || 0) - (a.sung_at || 0));
    else if (sort === 'az') list.sort((a, b) => nm(a).localeCompare(nm(b)));
    S.kvisible = list;
    $('#k-grid').innerHTML = list.length ? list.map(karaTile).join('') :
      `<div class="card empty" style="grid-column:1/-1"><div class="big">🎤</div>${S.songs.some(singable) ? 'No song matches.' : 'Songs you add show up here, ready to sing.'}</div>`;
    $$('#k-grid .k-tile').forEach(t => {
      const s = S.songs.find(x => x.id === t.dataset.id);
      t.onclick = e => { if (songBusy(s)) return toast('It shows up ready to sing once its lyrics and karaoke version are done.'); if (e.target.closest('[data-make]')) { e.stopPropagation(); return startKaraoke(s.id); } if (e.target.closest('[data-more]')) { e.stopPropagation(); return karaTileMenu(e.target.closest('[data-more]'), s); } go('sing', { id: s.id }); };
      t.oncontextmenu = e => { e.preventDefault(); karaTileMenu({ x: e.clientX, y: e.clientY }, s); };
    });
  };
  S.kdraw = draw;
  $('#k-q').oninput = draw;
  $('#k-sort').onchange = e => { S.boot.settings.kara_sort = e.target.value; api('settings_update', { values: { kara_sort: e.target.value } }).catch(() => { }); draw(); };
  $('#k-rand').onclick = () => {  // among the songs shown, the ready ones first
    const pool = (S.kvisible || []).filter(s => s.kara); const any = pool.length ? pool : (S.kvisible || []).filter(s => !songBusy(s));
    if (!any.length) return toast('No song to pick yet.');
    go('sing', { id: any[Math.floor(Math.random() * any.length)].id });
  };
  [['#k-lang', 'lang'], ['#k-tag', 'tag'], ['#k-artist', 'artist']].forEach(([sel, k]) => $(sel).onchange = e => { KF[k] = e.target.value; draw(); });
  $('#k-genres').onclick = async () => { const n = await api('find_missing_genres'); $('#k-genres').disabled = true; toast(tr('Looking up the genre of {n} songs…').replace('{n}', n)); };
  $$('#k-f button').forEach(b => b.onclick = () => { f = b.dataset.f; $$('#k-f button').forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $('#k-add').onclick = () => {
    const sh = sheet(`<h2>Add a song</h2><div id="k-addf">${addFormHtml()}</div>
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
function karaTileMenu(anchor, s) {
  menu(anchor, [
    { icon: 'mic', label: 'Sing', run: () => go('sing', { id: s.id }) },
    { icon: 'plus', label: 'Add to the queue', run: () => queueAdd(s.id) },
    { icon: 'next', label: 'Play next', run: () => queueAdd(s.id, true) },
    { icon: 'decks', label: 'Add to a playlist', run: () => playlistPick(anchor, s.id) },
    { icon: 'edit', label: 'Edit the details', run: () => editSongInfo(s, () => S.kdraw ? loadSongs().then(S.kdraw) : null) },
    ...(s.status === 'ready' ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s, () => loadSongs().then(() => S.kdraw && S.kdraw())) }] : []),
    { icon: 'cards', label: 'Study this song', run: () => go('song', { id: s.id }) },
  ]);
}

// ---------------------------------------------------------------- singing a song
// Only what's needed to sing: the karaoke lyrics, the guide vocal, the key. No word cards, no translation.
async function pageSing({ id, practice }) {
  const navAt = S.nav;
  let d;
  const back = S.backFrom?.song?.id === id ? S.backFrom : null; S.backFrom = null;
  if (back && S.songs?.length) d = back;
  else try { [d] = await Promise.all([api('song', { id }), S.songs?.length ? null : loadSongs()]); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  if (isClip(d) || !d.song.audio) return go('song', { id });
  const s = d.song, st = S.boot.settings, ready = !!d.karaoke?.ready;
  d.karaoke_view = ready;  // always karaoke here, without changing the view saved for Study
  S.song = d;
  S.vid = { hide: false, cur: -1, full: false };
  if (!(S.sungMark === id && player().dataset.song === id)) S.sungMark = null;  // back from the mini player: still counted
  const cover = s.thumb ? media(`/media/covers/${s.thumb}`) : '';
  $('#main').innerHTML = `<div class="page sing" style="max-width:1400px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 class="notr" style="font-size:26px">${nmH(s)}</h1><div class="artist notr">${nmH(s, 'artist')}</div></div>
      <div class="sing-actions"><div id="kara-box" class="float-box">${d.karaoke?.busy ? karaBar(d.karaoke.busy) : ''}</div>
        <div class="row" style="gap:8px"><button class="icon-btn" id="s-help" title="Keyboard shortcuts (?)"><b style="font-size:16px">?</b></button><button class="btn tonal" id="s-save" title="Save the instrumental or a karaoke video">${icon('download', 18)} Save</button><button class="btn tonal" id="to-study">${icon('cards', 18)} Study this song</button></div></div>
    </div>
    <div id="vstage">
      <div class="vbox ${d.video ? '' : 'novideo'}" id="vbox">
        ${d.video ? `<video id="vv" src="${media(d.video)}" preload="auto" muted></video>` : `<div class="sing-bg" style="${cover ? `background-image:url('${cover}')` : ''}"></div>`}
        <div class="vsub kara away ${topOn(s.lang) ? '' : 'no-ruby'}" id="vsub" lang="${s.lang}" style="--sub-scale:${lk('sub_scale') || 1}"></div>
        <div class="sing-title" id="s-title" hidden><div class="t">${nmH(s)}</div><div class="a">${nmH(s, 'artist')}</div>${titleNext()}</div>
        <div class="sing-count" id="s-count" hidden><span></span><span></span><span></span></div>
        <div class="sing-break" id="s-break" hidden><span class="faint">${icon('music', 16)}</span><div class="bar"><i></i></div><span class="mono" id="s-break-t"></span></div>
        <button class="btn tonal sing-skip" id="s-skip" hidden></button>
        <canvas class="sing-pitch" id="s-pitch" hidden></canvas>
        <div class="prac-chip" id="s-pracind" hidden></div>
        <div class="sing-rec" id="s-recind" hidden><b>●</b> REC <span class="mono" id="s-rect">0:00</span></div>
        ${ready ? '' : `<div class="sing-make"><div class="card" style="max-width:440px;text-align:center">
          <h2>Make the karaoke version</h2><p class="muted">Kashimochi takes the singer's voice out and keeps the music. It's made once for this song.</p>
          <button class="btn primary" id="sing-make">${icon('mic', 18)} Make it</button></div></div>`}
      </div>
      <div class="vcontrols">
        <button class="icon-btn filled" id="v-pp" ${ready ? '' : 'disabled'}>${icon('play', 26)}</button>
        <button class="icon-btn" id="s-restart" title="From the start">${icon('replay')}</button>
        <span class="time mono muted" id="v-time">0:00 / ${fmtTime(s.duration)}</span>
        <input type="range" id="v-seek" min="0" max="1000" value="0">
        <span class="vlook-wrap mix-wrap"><button class="icon-btn" id="s-mix" title="Music and guide vocal volume">${icon('speaker')}</button></span>${keyCtl(d)}
        <span class="mic-ctl ${S.mic ? 'on' : ''}"><button class="icon-btn" id="s-mic" title="Microphone on or off (M)">${icon('mic')}</button><span class="mic-meter"><i id="s-level"></i></span>
          <span class="vlook-wrap mic-wrap rec-wrap"><button class="icon-btn rec-menu ${S.take ? 'rec-on' : ''}" id="s-recmenu" title="${tr('Recording: takes, pitch, Studio and the microphone')}">${icon('record')}</button></span></span>
        <span class="sync-ctl" title="Size of the lyrics (- and +)"><button class="icon-btn" data-subsz="-1" title="Smaller">A−</button><span class="mono" id="subsz-v">${Math.round((lk('sub_scale') || 1) * 100)}%</span><button class="icon-btn" data-subsz="1" title="Bigger">A+</button></span>
        <span class="vlook-wrap"><button class="icon-btn" id="v-look" title="Lyrics: what's shown, style, sizes, position and sync">${icon('subtitles')}</button></span>
        <span class="vlook-wrap prac-wrap"><button class="icon-btn ${S.prac?.on ? 'on' : ''}" id="s-prac" title="${tr('Practice: loop a part, listen then sing, learn the words (T)')}">${icon('practice')}</button></span>
        <button class="icon-btn sq-btn" id="s-q" title="Queue (Q)">${icon('library')}<b class="sq-badge" id="s-qn"></b></button>
        <button class="icon-btn" id="v-full" title="Full screen (F)">${icon('expand')}</button>
      </div>
    </div>
  </div>`;
  $('#back').onclick = () => go('karaoke');
  $('#to-study').onclick = () => go('song', { id });
  if ($('#sing-make')) $('#sing-make').onclick = () => karaokeSheet(id);
  bindKara();
  const p = player(), seek = $('#v-seek'), pp = $('#v-pp');
  // a song is sung from the start (from Study, the same song goes on where it is)
  loadSong({ ...d, song: { ...s, position: 0 } });
  pp.onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  if ($('#vv')) { $('#vv').onclick = () => pp.click(); $('#vv').ondblclick = e => { e.preventDefault(); videoFull(); }; }
  $('#s-restart').onclick = () => { p.currentTime = 0; S.vid.ka = undefined; singLyrics(true); };
  $('#v-full').onclick = () => videoFull();
  $$('[data-subsz]').forEach(b => b.onclick = () => subSize(+b.dataset.subsz));
  applySubLook(); bindSubDrag(); bindGuide(); bindKey();
  $('#v-look').onclick = e => { e.stopPropagation(); lookPop(); };
  const lang = s.lang;
  const setIcon = () => pp.innerHTML = icon(p.paused ? 'play' : 'pause', 26);
  p.onplay = p.onpause = () => { setIcon(); if (p.paused) { savePosition(true); takeStop(); } };
  p.onseeking = () => { if (S.take && !S.take.starting) takeStop(); pitchRun(); };
  const ready0 = ready; $('#s-recmenu').onclick = e => { e.stopPropagation(); recPop(id, ready0); };
  pitchLoad(id);
  if (ready) api('retime_check', { id }).catch(() => { });
  $('#s-mic').onclick = () => S.mic ? micOff() : micOn();

  $('#s-mix').onclick = e => { e.stopPropagation(); mixPop(); };
  $('#s-help').onclick = () => shortcutsSheet();
  $('#s-q').onclick = () => sqToggle();
  $('#s-prac').onclick = e => { e.stopPropagation(); pracPop(); };
  if (S.prac && S.prac.song !== id) pracStop(true); else if (S.prac) pracChip();
  if (practice && !S.prac) setTimeout(() => { if (S.page === 'sing' && !$('.prac-pop')) pracPop(); }, 400);
  sqBadge(); if (S.sqOpen) sqPanel();
  $('#s-save').onclick = e => menu(e.currentTarget, [
    { icon: 'music', label: 'The instrumental (.m4a)', run: () => saveInstrumental(id) },
    { icon: 'film', label: 'A karaoke video (.mp4)', run: () => saveKaraokeVideo(id) },
    { icon: 'record', label: 'My takes', run: () => go('kstudio', { tab: 'takes', id }) },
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
  else if (k === 'p') togglePitch();
  else if (e.key === '?') shortcutsSheet();
  else if (k === 'n' && queue().length) queueNext();
  else if (k === 'q') sqToggle();
  else if (k === 't') $('#s-prac')?.click();
  else if (k === 'r') { if (S.take) takeStop(); else if (S.song?.karaoke_view) takeStart(); }
  else if (e.key === 'ArrowLeft') p.currentTime -= 5;
  else if (e.key === 'ArrowRight') p.currentTime += 5;
  else return;
  e.stopImmediatePropagation();
}, true);

// ---------------------------------------------------------------- practice
// Loop a part (a Studio section, a few lines, the current line), or "listen, then sing" line by line: each line
// plays with the singer, then again without. The words can be hidden bit by bit to learn them by heart; a word
// shows as it's sung. With the pitch lane on, each pass of a loop gets a score.
const MEM_LEVELS = [['All the words', 0], ['Hints', 1], ['Gaps', 2], ['From memory', 3]];
function pracParts() {
  const s = S.song.song, end = s.outro ?? (player().duration || s.duration || 0);
  const lines = S.song.lines.filter(l => l.start != null).sort((a, b) => a.start - b.start);
  let secs = []; try { secs = JSON.parse(s.sections || '[]'); } catch (e) { }
  const parts = [];
  if (secs.length) secs.forEach((x, i) => parts.push({ label: x.name || tr('Section'), from: x.t, to: secs[i + 1]?.t ?? end }));
  else for (let i = 0; i < lines.length; i += 4) {
    const grp = lines.slice(i, i + 4);
    parts.push({ label: grp.length > 1 ? tr('Lines {a}–{b}').replace('{a}', i + 1).replace('{b}', i + grp.length) : tr('Line {a}').replace('{a}', i + 1), from: grp[0].start, to: lines[i + 4]?.start ?? Math.max(...grp.map(l => l.end ?? l.start)) + 1 });
  }
  return parts.filter(x => x.to > x.from + 0.5);
}
function pracLineNow() {
  const t = player().currentTime - (S.song.song.sync || 0);
  const lines = S.song.lines.filter(l => l.start != null).sort((a, b) => a.start - b.start);
  const l = [...lines].reverse().find(x => x.start <= t + 0.2) || lines[0];
  return l ? { label: tr('This line'), from: l.start, to: (l.end ?? l.start + 3) + 0.4 } : null;
}
function pracPop() {
  const old = $('.prac-pop'); if (old) { old.remove(); return; }
  $$('.vlook-pop').forEach(x => x.remove());
  const pr = S.prac || {}, parts = pracParts(), mem = S.boot.settings.prac_mem ?? 0, mode = pr.mode || 'loop';
  const pop = document.createElement('div'); pop.className = 'vlook-pop prac-pop';
  pop.innerHTML = `<div class="t">${tr('Practise a part')}</div>
    <div class="prac-parts">${parts.map((x, i) => `<button class="chip ${pr.on && Math.abs(pr.from - x.from) < 0.05 ? 'on' : ''}" data-i="${i}">${esc(x.label)} <span class="faint mono">${fmtTime(x.from)}</span></button>`).join('')}
      <button class="chip" data-line>${tr('This line')}</button></div>
    ${parts.length ? '' : `<div class="faint" style="margin-top:4px">${tr('Mark sections in the Studio to practise them by name.')}</div>`}
    <div class="t" style="margin-top:14px">${tr('How')}</div>
    <div class="seg prac-mode"><button data-m="loop" class="${mode === 'loop' ? 'on' : ''}">${tr('Loop')}</button><button data-m="echo" class="${mode === 'echo' ? 'on' : ''}">${tr('Listen, then sing')}</button></div>
    <div class="faint" style="margin-top:4px" id="pp-mdesc"></div>
    <label class="row rp-row" style="padding:8px 2px"><span style="flex:1">${tr('Guide vocal while practising')}</span><label class="switch"><input type="checkbox" id="pp-guide" ${pr.guide ?? true ? 'checked' : ''}><span></span></label></label>
    <div class="t" style="margin-top:6px">${tr('The words')}</div>
    <div class="seg prac-mem">${MEM_LEVELS.map(([n, v]) => `<button data-v="${v}" class="${mem === v ? 'on' : ''}">${tr(n)}</button>`).join('')}</div>
    <div class="faint" style="margin-top:4px">${tr('Hide words to learn them by heart; each one shows as it is sung.')}</div>
    <div class="t" style="margin-top:14px">${tr('Speed')} <span class="mono faint" id="pp-sv">${Math.round(player().playbackRate * 100)}%</span></div><input type="range" id="pp-s" min="50" max="125" step="5" value="${Math.round(player().playbackRate * 100)}">
    ${pr.on ? `<button class="btn danger rp-big" id="pp-stop" style="margin-top:14px">${icon('stop', 18)} ${tr('Stop practising')}</button>` : ''}`;
  $('.prac-wrap').appendChild(pop); hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  const desc = m => { $('#pp-mdesc', pop).textContent = m === 'echo' ? tr('Each line plays with the singer, then again for you to sing.') : tr('The part plays again and again; with the pitch lane on, each pass gets a score.'); };
  desc(mode);
  let curMode = mode;
  $$('.prac-mode button', pop).forEach(b => b.onclick = () => { curMode = b.dataset.m; $$('.prac-mode button', pop).forEach(x => x.classList.toggle('on', x === b)); desc(curMode); if (S.prac?.on) pracStart({ ...S.prac, mode: curMode }); });
  const go = part => { pracStart({ ...part, mode: curMode, guide: $('#pp-guide', pop).checked }); pop.remove(); };
  $$('.prac-parts [data-i]', pop).forEach(b => b.onclick = () => go(parts[+b.dataset.i]));
  $('.prac-parts [data-line]', pop).onclick = () => { const l = pracLineNow(); if (l) go(l); };
  $('#pp-guide', pop).onchange = e => { if (S.prac?.on) { S.prac.guide = e.target.checked; pracGuide(); } };
  $$('.prac-mem button', pop).forEach(b => b.onclick = () => {
    $$('.prac-mem button', pop).forEach(x => x.classList.toggle('on', x === b));
    S.boot.settings.prac_mem = +b.dataset.v; api('settings_update', { values: { prac_mem: +b.dataset.v } }).catch(() => { }); singLyrics(true);
  });
  $('#pp-s', pop).oninput = e => { fillRange(e.target); $('#pp-sv').textContent = e.target.value + '%'; const p = player(); p.preservesPitch = true; p.playbackRate = +e.target.value / 100; S.player_speed = p.playbackRate; };
  if ($('#pp-stop', pop)) $('#pp-stop', pop).onclick = () => { pracStop(); pop.remove(); };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
function pracStart(part) {
  const p = player(), sync = S.song.song.sync || 0;
  const lines = S.song.lines.filter(l => l.start != null && l.start >= part.from - 0.05 && l.start < part.to).sort((a, b) => a.start - b.start);
  S.prac = { ...part, on: true, song: S.song.song.id, pass: 1, scores: [], lines, li: 0, phase: 'listen', guide: part.guide ?? true };
  p.currentTime = Math.max(0, part.from - 1 + sync);
  S.prac.seekAt = p.currentTime;
  pracGuide(); pracChip();
  $('#s-prac')?.classList.add('on');
  if (p.paused && S.song.karaoke_view) p.play().catch(() => { });
  pracSave();
}
function pracSave() {
  const pr = S.prac; if (!pr) return;
  const h = pracHist(), old = h[pr.song] || {};
  const best = pr.scores.length ? Math.max(...pr.scores, old.part === pr.label ? old.best ?? 0 : 0) : (old.part === pr.label ? old.best : null);
  h[pr.song] = { at: Date.now(), part: pr.label, mode: pr.mode, best: best ?? null };
  pracHist(h);
}
function pracStop(quiet) {
  if (!S.prac) return;
  S.prac = null; S.guideOverride = null; applyMix();
  $('#s-prac')?.classList.remove('on');
  const c = $('#s-pracind'); if (c) c.hidden = true;
  if (!quiet) toast(tr('Practice over.'));
}
// the singer's voice: up while listening, as set (or off) while you sing
function pracGuide() {
  const pr = S.prac; if (!pr) return;
  if (pr.mode === 'echo') S.guideOverride = pr.phase === 'listen' ? 1 : 0;
  else S.guideOverride = pr.guide ? Math.max(0.6, +(S.boot.settings.guide_vocal ?? 0)) : null;
  applyMix();
}
function pracChip() {
  const pr = S.prac, c = $('#s-pracind'); if (!c || !pr) return;
  const sc = pr.scores.length ? ` · ${tr('last pass')} ${pr.scores[pr.scores.length - 1]}%` : '';
  const what = pr.mode === 'echo' ? (pr.phase === 'listen' ? tr('Listen') : tr('Your turn')) + ` · ${tr('line')} ${pr.li + 1}/${pr.lines.length || 1}` : `${tr('pass')} ${pr.pass}${sc}`;
  c.innerHTML = `${icon('practice', 16)} <b>${esc(pr.label)}</b> <span>${esc(what)}</span><button class="icon-btn" title="${tr('Stop practising')}">${icon('close', 16)}</button>`;
  c.hidden = false;
  c.classList.toggle('turn', pr.mode === 'echo' && pr.phase === 'sing');
  c.querySelector('button').onclick = () => pracStop();
}
function pracTick(p) {
  const pr = S.prac, sync = S.song.song.sync || 0, t = p.currentTime - sync;
  if (p.paused || p.seeking || Math.abs(p.currentTime - pr.seekAt) < 0.05) return;
  const end = Math.min(pr.to, (p.duration || 1e9) - 0.4);
  const jump = to => { p.currentTime = Math.max(0, to + sync); pr.seekAt = p.currentTime; };
  if (pr.mode === 'echo' && pr.lines.length) {
    const l = pr.lines[pr.li], lend = (l.end ?? l.start + 3) + 0.3;
    if (t >= lend) {
      if (pr.phase === 'listen') { pr.phase = 'sing'; jump(l.start - 0.8); }
      else { pr.phase = 'listen'; pr.li = (pr.li + 1) % pr.lines.length; if (pr.li === 0) pr.pass++; jump(pr.lines[pr.li].start - 0.8); }
      pracGuide(); pracChip();
    }
    return;
  }
  if (t >= end) {
    const run = typeof PT !== 'undefined' && PT.run;
    if (run && run.ref > 20) { pr.scores.push(Math.round(run.hits / run.ref * 100)); pracSave(); }
    pr.pass++; jump(pr.from - 1); pracChip();
  }
}
// hidden words for learning them by heart: every other word (hints blur it, gaps leave a blank), or all of them
function memMark() {
  const lv = S.boot.settings.prac_mem ?? 0, box = $('#vsub');
  if (!box) return;
  for (let i = 0; i < 4; i++) box.classList.toggle('mem-' + i, lv === i);
  if (!lv) return;
  $$('.vsub-line', box).forEach(line => {
    const idx = +line.dataset.idx || 0; let j = 0;
    $$('.ks', line).forEach(k => {
      if (!/[\p{L}\p{N}]/u.test(k.textContent)) return;
      k.classList.toggle('mh', lv === 3 || (j + idx) % 2 === 1); j++;
    });
  });
}

// ---------------------------------------------------------------- the microphone
// Your voice goes through a small effects chain: dry + reverb + echo. You can hear it (with headphones: through
// speakers the microphone hears them too), and a take records exactly that, then is mixed with the music.
function micSettings() {
  const st = S.boot.settings;
  return { monitor: !!st.mic_monitor, echo: st.mic_echo ?? 0.3, clean: st.mic_clean ?? true, device: st.mic_device || '', vol: st.mic_vol ?? 1, channel: st.mic_channel || 'both' };
}
function saveMic(v) {
  Object.assign(S.boot.settings, v);
  clearTimeout(S.micT); S.micT = setTimeout(() => api('settings_update', { values: v }).then(x => S.boot.settings = x).catch(() => { }), 400);
}
function impulse(ctx, secs = 2.2, decay = 2.6) {
  const n = Math.round(ctx.sampleRate * secs), b = ctx.createBuffer(2, n, ctx.sampleRate);
  for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, decay); }
  return b;
}
// the app's own microphone (low delay, one input of an interface), when it's available and chosen
const micNative = () => S.boot.settings.mic_engine !== 'window' && !!S.micApp?.available;
async function micAppLoad() { try { S.micApp = await api('mic_devices'); } catch (e) { S.micApp = { available: false, devices: [] }; } return S.micApp; }
setTimeout(micAppLoad, 1200);
S.listeners.mic = [m => { if (S.mic?.native) { S.mic.level = m.level; S.mic.pitch = m.pitch; } }];
async function micOn() {
  if (!S.micApp) await micAppLoad();
  if (micNative()) {
    micOff(true);
    const st = S.boot.settings, ms = micSettings();
    try {
      const info = await api('mic_start', { device: st.mic_dev_app ?? null, channels: st.mic_chans || [0], monitor: ms.monitor, echo: ms.echo, vol: ms.vol });
      S.mic = { native: true, info, level: 0, pitch: 0 };
    } catch (e) {
      if (st.mic_dev_app != null) { saveMic({ mic_dev_app: null }); toast("The chosen microphone isn't available: using the default one."); return micOn(); }
      toast(e.message, 'bad'); return false;
    }
    $$('.mic-ctl').forEach(x => x.classList.add('on'));
    return true;
  }
  const ms = micSettings();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: ms.device ? { exact: ms.device } : undefined,
      echoCancellation: ms.clean, noiseSuppression: false, autoGainControl: false, channelCount: ms.channel === 'both' ? 1 : 2, latency: 0 } });
  } catch (e) {
    if (ms.device) {  // the chosen microphone isn't there any more (unplugged, renamed): the default one
      saveMic({ mic_device: '' }); toast("The chosen microphone isn't available: using the default one.");
      return micOn();
    }
    toast('No microphone available (or it was not allowed).', 'bad'); return false;
  }
  micOff(true);
  // hearing yourself: as little delay as the sound system allows (the smallest buffer, no resampling)
  const rate = stream.getAudioTracks()[0]?.getSettings().sampleRate;
  let ctx;
  try { ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 0, ...(rate ? { sampleRate: rate } : {}) }); }
  catch (e) { ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' }); }
  const src = ctx.createMediaStreamSource(stream), input = ctx.createGain(), bus = ctx.createGain();
  // one channel: some microphones send two different ones (the voice on one side only); heard on both sides
  input.channelCount = 1; input.channelCountMode = 'explicit'; input.channelInterpretation = 'speakers';
  const rev = ctx.createConvolver(); rev.buffer = impulse(ctx);
  const revGain = ctx.createGain(), delay = ctx.createDelay(1), fb = ctx.createGain(), echoGain = ctx.createGain();
  delay.delayTime.value = 0.28; fb.gain.value = 0.32;
  const analyser = ctx.createAnalyser(); analyser.fftSize = 2048;
  const monitor = ctx.createGain(), rec = ctx.createMediaStreamDestination();
  // an interface with two inputs (a Scarlett, say): only the one the microphone is plugged into
  if (ms.channel !== 'both' && src.channelCount >= 2) { const sp = ctx.createChannelSplitter(2); src.connect(sp); sp.connect(input, ms.channel === '2' ? 1 : 0); }
  else src.connect(input);
  input.connect(analyser); input.connect(bus);
  input.connect(rev); rev.connect(revGain); revGain.connect(bus);
  input.connect(delay); delay.connect(fb); fb.connect(delay); delay.connect(echoGain); echoGain.connect(bus);
  bus.connect(monitor); monitor.connect(ctx.destination); bus.connect(rec);
  S.mic = { ctx, stream, input, revGain, echoGain, monitor, rec, analyser, buf: new Float32Array(2048) };
  micApply();
  $$('.mic-ctl').forEach(x => x.classList.add('on'));
  return true;
}
// how late you hear yourself: the microphone coming in, plus the sound going out (in ms)
function micDelay() {
  const m = S.mic; if (!m) return null;
  if (m.native) return Math.round(((m.info.in || 0) + (m.info.out || 0)) * 1000);
  const inLat = m.stream.getAudioTracks()[0]?.getSettings().latency || 0;
  return Math.round(((m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + inLat) * 1000);
}
function micApply() {
  const m = S.mic; if (!m) return;
  const ms = micSettings();
  if (m.native) { clearTimeout(S.micSetT); S.micSetT = setTimeout(() => api('mic_set', { monitor: ms.monitor, echo: ms.echo, vol: ms.vol }).catch(() => { }), 80); return; }
  m.input.gain.value = ms.vol;
  m.revGain.gain.value = 0.55 * ms.echo; m.echoGain.gain.value = 0.35 * ms.echo;
  m.monitor.gain.value = ms.monitor ? 1 : 0;
}
function micOff(quiet) {
  if (S.take) takeStop();
  const m = S.mic; if (!m) return;
  if (m.native) { S.mic = null; api('mic_stop').catch(() => { }); if (!quiet) $$('.mic-ctl').forEach(x => x.classList.remove('on')); return; }
  m.stream.getTracks().forEach(t => t.stop());
  m.ctx.close().catch(() => { });
  S.mic = null;
  if (!quiet) $$('.mic-ctl').forEach(x => x.classList.remove('on'));
}
// the level of your voice, under the microphone button
function micLoop() {
  requestAnimationFrame(micLoop);
  if (S.mic && !['sing', 'studio', 'settings'].includes(S.page) && !S.take) return micOff();
  const el = document.getElementById('s-level'); if (!el || !S.mic) return;
  let peak = 0;
  if (S.mic.native) peak = S.mic.level || 0;
  else { S.mic.analyser.getFloatTimeDomainData(S.mic.buf); for (const v of S.mic.buf) peak = Math.max(peak, Math.abs(v)); }
  el.style.width = Math.min(100, Math.sqrt(peak) * 110).toFixed(0) + '%';
  el.classList.toggle('hot', peak > 0.9);
  if (S.take) { const t = (performance.now() - S.take.t0) / 1000; const x = document.getElementById('s-rect'); if (x) x.textContent = fmtTime(t); }
}
requestAnimationFrame(micLoop);
async function micPop(refresh) {
  const old = $('.mic-pop');
  if (old && !refresh) { old.remove(); return; }
  old?.remove();
  const ms = micSettings();
  let devs = [];
  try { devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput'); } catch (e) { }
  const pop = document.createElement('div');
  pop.className = 'vlook-pop mic-pop';
  pop.innerHTML = `<label class="row" style="gap:10px;cursor:pointer"><input type="checkbox" id="mp-mon" ${ms.monitor ? 'checked' : ''}> <b>Hear yourself</b></label>
    <div class="faint" style="margin:4px 0 0 26px">With headphones. Through speakers the microphone hears them too.${S.mic ? ' ' + tr('Delay when hearing yourself: about {n} ms').replace('{n}', micDelay()) + '.' : ''}</div>
    <div class="t" style="margin-top:14px">Echo <span class="mono faint" id="mp-ev">${Math.round(ms.echo * 100)}%</span></div>
    <input type="range" id="mp-echo" min="0" max="100" step="5" value="${Math.round(ms.echo * 100)}">
    <div class="t" style="margin-top:12px">Microphone volume <span class="mono faint" id="mp-vv">${Math.round(ms.vol * 100)}%</span></div>
    <input type="range" id="mp-vol" min="20" max="300" step="10" value="${Math.round(ms.vol * 100)}">
    <label class="row" style="gap:10px;cursor:pointer;margin-top:12px" ${micNative() ? 'hidden' : ''}><input type="checkbox" id="mp-clean" ${ms.clean ? 'checked' : ''}> <b>Remove the music from the microphone</b></label>
    <div class="faint" style="margin:4px 0 0 26px" ${micNative() ? 'hidden' : ''}>For speakers. With headphones, turn it off for a cleaner voice.</div>
    <div ${micNative() ? 'hidden' : ''}><div class="t" style="margin-top:12px">Microphone input</div>
    <div class="seg" id="mp-ch">${[['both', 'Both'], ['1', 'Input 1'], ['2', 'Input 2']].map(([k, l]) => `<button data-c="${k}" class="${ms.channel === k ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div class="faint" style="margin-top:4px">With an audio interface (two inputs), pick the one your microphone is plugged into.</div></div>
    ${micNative() ? `<div class="faint" style="margin-top:12px">${tr('Microphone and input: Settings › Karaoke and microphone.')}</div>` : ''}
    ${!micNative() && devs.length > 1 ? `<div class="t" style="margin-top:12px">Microphone</div><select class="input" id="mp-dev">${devs.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === ms.device ? 'selected' : ''}>${esc(d.label || 'Microphone ' + (i + 1))}</option>`).join('')}</select>` : ''}`;
  $('.mic-wrap').appendChild(pop);
  hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  $('#mp-mon', pop).onchange = e => { saveMic({ mic_monitor: e.target.checked }); micApply(); };
  $('#mp-echo', pop).oninput = e => { $('#mp-ev').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_echo: +e.target.value / 100 }); micApply(); };
  $('#mp-vol', pop).oninput = e => { $('#mp-vv').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_vol: +e.target.value / 100 }); micApply(); };
  $('#mp-clean', pop).onchange = e => { saveMic({ mic_clean: e.target.checked }); if (S.mic && !S.take) micOn(); };
  $$('#mp-ch button', pop).forEach(b => b.onclick = () => { saveMic({ mic_channel: b.dataset.c }); $$('#mp-ch button', pop).forEach(x => x.classList.toggle('on', x === b)); if (S.mic && !S.take) micOn(); });
  if ($('#mp-dev', pop)) $('#mp-dev', pop).onchange = e => { saveMic({ mic_device: e.target.value }); if (S.mic && !S.take) micOn(); };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}

// ---------------------------------------------------------------- takes
// A take records your voice (with its echo) from where the song is; it stops on pause, a jump or the end of the
// song, and is then mixed with the music you sang over, in its key.
// how late the window plays the sound (to line a take up with the music)
function outLatency() {
  try { if (!S.outCtx) S.outCtx = new (window.AudioContext || window.webkitAudioContext)(); return (S.outCtx.baseLatency || 0) + (S.outCtx.outputLatency || 0); } catch (e) { return 0.02; }
}
function recInd(on) { $('#s-rec')?.classList.toggle('on', on); $('#s-recmenu')?.classList.toggle('rec-on', on); const r = $('#rp-rec'); if (r) r.innerHTML = on ? `${icon('stop', 18)} ${tr('Stop recording')}` : `${icon('record', 18)} ${tr('Record a take')} <span class="kbd">R</span>`; }
function togglePitch() { const on = S.boot.settings.sing_pitch === false; saveMic({ sing_pitch: on }); $('#s-pt')?.classList.toggle('on', on); const c = $('#rp-pt'); if (c) c.checked = on; }
// everything about recording, in one menu: record a take, the pitch lane, the microphone's settings, takes, Studio
function recPop(id, ready) {
  const old = $('.rec-pop'); if (old) { old.remove(); return; }
  $('.mic-pop')?.remove();
  const pop = document.createElement('div'); pop.className = 'vlook-pop rec-pop';
  pop.innerHTML = `<button class="btn ${S.take ? 'danger' : 'primary'} rp-big" id="rp-rec" ${ready ? '' : 'disabled'}>${S.take ? `${icon('stop', 18)} ${tr('Stop recording')}` : `${icon('record', 18)} ${tr('Record a take')} <span class="kbd">R</span>`}</button>
    ${S.player_speed && S.player_speed !== 1 ? `<div class="faint" style="margin:6px 2px 0">${tr('Takes are recorded at normal speed.')}</div>` : ''}
    <label class="row rp-row"><span>${icon('chart', 18)}</span><span style="flex:1">${tr('Pitch lane')} <span class="kbd">P</span></span><label class="switch"><input type="checkbox" id="rp-pt" ${S.boot.settings.sing_pitch !== false ? 'checked' : ''}><span></span></label></label>
    <button class="rp-row" id="rp-mic"><span>${icon('headphones', 18)}</span><span style="flex:1">${tr('Hear yourself, echo, microphone…')}</span></button>
    <button class="rp-row" id="rp-takes"><span>${icon('music', 18)}</span><span style="flex:1">${tr('Takes of this song')}</span></button>
    <button class="rp-row" id="rp-studio"><span>${icon('sliders', 18)}</span><span style="flex:1">${tr('Studio')}</span><span class="faint" style="font-size:12px">${tr('layers, grid, lyrics timing')}</span></button>`;
  $('.rec-wrap').appendChild(pop); hydrate(pop);
  pop.onclick = e => e.stopPropagation();
  $('#rp-rec', pop).onclick = () => { if (S.take) takeStop(); else { pop.remove(); takeStart(); } };
  $('#rp-pt', pop).onchange = () => togglePitch();
  $('#rp-mic', pop).onclick = () => { pop.remove(); micPop(); };
  $('#rp-takes', pop).onclick = () => { pop.remove(); takesSheet(id); };
  $('#rp-studio', pop).onclick = () => { pop.remove(); go('studio', { id }); };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
async function takeStart() {
  if (player().playbackRate !== 1) { player().playbackRate = 1; S.player_speed = 1; toast(tr('Back to normal speed to record.')); }
  if (!S.mic && !(await micOn())) return;
  const p = player(), m = S.mic;
  if (m.native) {
    S.take = { native: true, id: S.song.song.id, t0: performance.now(), starting: true };
    try { await api('mic_record_start', { id: S.take.id, start: p.currentTime, out_latency: outLatency() }); }
    catch (e) { S.take = null; return toast(e.message, 'bad'); }
    S.take.start = p.currentTime; S.take.starting = false;
    if (p.paused) await p.play().catch(() => { });
    recInd(true); if ($('#s-recind')) $('#s-recind').hidden = false;
    return;
  }
  const rec = new MediaRecorder(m.rec.stream), chunks = [];
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  S.take = { rec, chunks, id: S.song.song.id, starting: true, t0: performance.now() };
  rec.onstart = () => {
    S.take.start = p.currentTime; S.take.t0 = performance.now();
    // how late your voice reaches the recording: the sound going out, plus the microphone coming in
    S.take.offset = (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
    S.take.starting = false;
  };
  rec.start(1000);
  if (p.paused) await p.play().catch(() => { });
  recInd(true); if ($('#s-recind')) $('#s-recind').hidden = false;
}
async function takeStop() {
  const tk = S.take; if (!tk) return;
  S.take = null;
  recInd(false); if ($('#s-recind')) $('#s-recind').hidden = true;
  const dur = (performance.now() - tk.t0) / 1000;
  if (tk.native) {
    if (dur < 2) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop');
      if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn(); else toast('Take saved.', '', { label: 'Listen', run: () => takesSheet(tk.id, t.name) });
    } catch (e) { toast(e.message, 'bad'); }
    return;
  }
  if (tk.rec.state !== 'inactive') { const done = new Promise(r => tk.rec.onstop = r); tk.rec.stop(); await done; }
  if (dur < 2 || tk.start == null) return toast('Too short to keep.');
  const type = tk.rec.mimeType || 'audio/webm';
  const blob = new Blob(tk.chunks, { type });
  const ext = type.includes('mp4') ? '.m4a' : type.includes('ogg') ? '.ogg' : '.webm';
  toast('Saving the take…');
  try {
    const token = await upload(new File([blob], 'take' + ext, { type }));
    const t = await api('save_take', { id: tk.id, token, start: tk.start, offset: tk.offset, duration: dur });
    if (t.bleed > 0.25) bleedWarn();
    else toast('Take saved.', '', { label: 'Listen', run: () => takesSheet(tk.id, t.name) });
  } catch (e) { toast(e.message, 'bad'); }
}
async function takesSheet(id, play) {
  const list = await api('takes', { id });
  const sh = sheet(`<h2>Your takes</h2>
    ${list.length ? `<div class="takes">${list.map(t => `<div class="take" data-n="${esc(t.name)}">
      <div class="row" style="gap:10px"><b>${esc(new Date(t.created * 1000).toLocaleString())}</b><span class="faint mono">${fmtTime(t.duration)}</span>
        ${t.key ? `<span class="tag">${tr('Key')} ${keyText(t.key)}</span>` : ''}${t.start > 1 ? `<span class="faint">${tr('from')} ${fmtTime(t.start)}</span>` : ''}
        <span class="spacer"></span><button class="icon-btn" data-show title="Show in folder">${icon('folder', 18)}</button><button class="icon-btn" data-del title="Delete">${icon('trash', 18)}</button></div>
      <audio controls preload="none" src="${media(t.url)}"></audio></div>`).join('')}</div>` :
      `<p class="muted">No takes yet. Press the record button (or R) while singing: your voice is recorded with its echo, then mixed with the music.</p>`}
    <div class="actions">${list.length ? `<button class="btn tonal" id="tk-studio">${icon('sliders', 18)} ${tr('Open in Studio')}</button>` : ''}<button class="btn primary" data-close>Close</button></div>`, { wide: true, onClose: () => $$('.take audio').forEach(a => a.pause()) });
  if ($('#tk-studio', sh.el)) $('#tk-studio', sh.el).onclick = () => { sh.close(); go('studio', { id }); };
  $$('.take', sh.el).forEach(el => {
    const t = list.find(x => x.name === el.dataset.n), a = $('audio', el);
    a.onplay = () => { player().pause(); $$('.take audio', sh.el).forEach(x => x !== a && x.pause()); };
    $('[data-show]', el).onclick = () => api('show_in_folder', { path: t.path });
    $('[data-del]', el).onclick = async () => { if (await confirmSheet('Delete this take?', 'The recording is removed from your computer.', 'Delete', true)) { await call('delete_take', { name: t.name }); el.remove(); } };
    if (t.name === play) a.play().catch(() => { });
  });
}

// the microphone recorded the music too: say how to avoid it
function bleedWarn() {
  sheet(`<h2>The microphone also recorded the music</h2>
    <p class="muted">Your take is saved, but the music can be heard twice in it: once as the karaoke, once through the microphone.</p>
    <ul class="muted" style="line-height:1.7;padding-left:20px">
      <li>Sing with headphones, so the microphone only hears you.</li>
      <li>With speakers, turn on <b>Remove the music from the microphone</b> in the microphone settings (next to the microphone button).</li>
      <li>If your microphone setting picks up what the computer plays (a "Stereo Mix" or loopback input, or some headsets), choose another one there.</li></ul>
    <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}

// Settings › Karaoke and microphone
// which inputs the app's microphone can use: Input 1, Input 2…, or 1+2 (a stereo microphone)
function chanChoices(n) {
  const out = [];
  for (let c = 0; c < Math.min(n || 2, 8); c++) out.push([[c], tr('Input {n}').replace('{n}', c + 1)]);
  if ((n || 2) >= 2) out.push([[0, 1], tr('Inputs 1+2')]);
  return out;
}
function appDevice() {
  const st = S.boot.settings, list = S.micApp?.devices || [];
  return list.find(d => d.id === st.mic_dev_app) || list.find(d => d.id === S.micApp?.default) || list[0];
}
async function drawMicSettings() {
  const box = $('#mic-set'); if (!box) return;
  if (!S.micApp) await micAppLoad();
  const ms = micSettings(), st = S.boot.settings, native = micNative();
  let devs = [];
  if (!native) try { devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput' && d.deviceId !== 'default' && d.deviceId !== 'communications'); } catch (e) { }
  const named = devs.some(d => d.label);
  const sw = (id, on) => `<label class="switch"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}><span></span></label>`;
  const dev = appDevice(), chans = JSON.stringify(st.mic_chans || [0]);
  box.innerHTML = `
    <div class="setting"><div><div class="t">Next song in the queue</div><div class="d">Its card shows during the end of a song, with a 10-second countdown. It starts this long after the song ends.</div></div>
      <div class="c"><div class="seg" id="ms-next">${[0, 1, 2, 3, 5].map(n => `<button data-n="${n}" class="${+(st.next_offset ?? 1) === n ? 'on' : ''}">${n} s</button>`).join('')}</div></div></div>
    ${st.labs ? `<div class="setting"><div><div class="t">${tr('Guide voice in other keys')} <span class="tag">${tr('Experimental')}</span></div><div class="d">${tr('When you change the key, the guide vocal is sung again by a guide voice (a male or a female singer, picked to match the song) in that key, instead of the singer sped up or slowed down. The key changes at once; the guide voice takes its place later: several minutes per song with a graphics card, much longer on the processor alone. About 2 GB, downloaded the first time.')}</div><div class="d" id="nk-step"></div></div><div class="c">${sw('ms-nk', st.natural_voice ?? false)}</div></div>` : ''}
    ${S.micApp?.available ? `<div class="setting"><div><div class="t">Microphone handled by</div><div class="d">Kashimochi takes the sound straight from the sound card: less delay when you hear yourself, and only the input you sing into. The window's microphone is the simpler way, if the other doesn't work for you.</div></div>
      <div class="c"><div class="seg" id="ms-eng">${[['app', 'Kashimochi (less delay)'], ['window', 'The window']].map(([k, l]) => `<button data-e="${k}" class="${(st.mic_engine || 'app') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>` : ''}
    <div class="setting"><div><div class="t">Microphone</div><div class="d">${native || named ? 'The one you sing into' : 'Allow the microphone once to see the names of your microphones'}</div></div>
      <div class="c">${native ? `<select class="input notr" id="ms-dev" style="width:340px"><option value="">${tr('Default microphone')}</option>${(S.micApp.devices || []).map(d => `<option value="${d.id}" ${d.id === st.mic_dev_app ? 'selected' : ''}>${esc(d.name)} · ${esc(d.api.replace('Windows ', ''))}</option>`).join('')}</select>`
        : named ? `<select class="input notr" id="ms-dev" style="width:320px"><option value="">${tr('Default microphone')}</option>${devs.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === ms.device ? 'selected' : ''}>${esc(d.label || 'Microphone ' + (i + 1))}</option>`).join('')}</select>`
        : `<button class="btn tonal" id="ms-allow">${icon('mic', 18)} Show my microphones</button>`}</div></div>
    <div class="setting"><div><div class="t">Test it</div><div class="d">Sing or speak: the bar moves with your voice</div>${S.mic ? `<div class="d">${tr('Delay when hearing yourself: about {n} ms').replace('{n}', micDelay())}${!native && ms.clean ? ' · ' + tr('Remove the music adds some') : ''}</div>` : ''}</div>
      <div class="c"><span class="mic-ctl ${S.mic ? 'on' : ''}" style="gap:10px"><button class="btn small tonal" id="ms-test">${S.mic ? tr('Stop') : tr('Test')}</button><span class="mic-meter" style="width:180px"><i id="s-level"></i></span></span></div></div>
    <div class="setting"><div><div class="t">Microphone input</div><div class="d">${native ? (dev ? tr('{x} has {n} inputs: pick the one your microphone is plugged into.').replace('{x}', dev.name).replace('{n}', dev.channels) : '') : 'With an audio interface (two inputs), pick the one your microphone is plugged into.'}</div></div>
      <div class="c">${native ? `<div class="seg" id="ms-chn">${chanChoices(dev?.channels).map(([c, l]) => `<button data-c='${JSON.stringify(c)}' class="${JSON.stringify(c) === chans ? 'on' : ''}">${l}</button>`).join('')}</div>`
        : `<div class="seg" id="ms-ch">${[['both', 'Both'], ['1', 'Input 1'], ['2', 'Input 2']].map(([k, l]) => `<button data-c="${k}" class="${ms.channel === k ? 'on' : ''}">${l}</button>`).join('')}</div>`}</div></div>
    ${native ? '' : `<div class="setting"><div><div class="t">Remove the music from the microphone</div><div class="d">For speakers. With headphones, turn it off for a cleaner voice.</div></div><div class="c">${sw('ms-clean', ms.clean)}</div></div>`}
    <div class="setting"><div><div class="t">Hear yourself</div><div class="d">With headphones. Through speakers the microphone hears them too.</div></div><div class="c">${sw('ms-mon', ms.monitor)}</div></div>
    <div class="setting"><div><div class="t">Echo</div></div><div class="c" style="width:260px"><input type="range" id="ms-echo" min="0" max="100" step="5" value="${Math.round(ms.echo * 100)}"><span class="mono" id="ms-ev" style="width:46px">${Math.round(ms.echo * 100)}%</span></div></div>
    <div class="setting"><div><div class="t">Microphone volume</div></div><div class="c" style="width:260px"><input type="range" id="ms-vol" min="20" max="300" step="10" value="${Math.round(ms.vol * 100)}"><span class="mono" id="ms-vv" style="width:46px">${Math.round(ms.vol * 100)}%</span></div></div>
    ${native && !isMac() ? `<div class="setting"><div><div class="t">Use ASIO</div><div class="d">For audio interfaces with an ASIO driver (Focusrite, Steinberg, Behringer…): the least delay. You hear yourself through the interface's own outputs. Takes effect when Kashimochi starts again.</div></div><div class="c">${sw('ms-asio', !!st.mic_asio)}</div></div>` : ''}`;
  hydrate(box);
  $$('input[type=range]', box).forEach(fillRange);
  const restart = () => { if (S.mic) micOn().then(() => drawMicSettings()); };
  if ($('#ms-eng')) $$('#ms-eng button').forEach(b => b.onclick = () => { const was = !!S.mic; micOff(); saveMic({ mic_engine: b.dataset.e }); setTimeout(async () => { if (was) await micOn(); drawMicSettings(); }, 150); });
  if ($('#ms-allow')) $('#ms-allow').onclick = async () => {
    try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach(t => t.stop()); } catch (e) { return toast('No microphone available (or it was not allowed).', 'bad'); }
    drawMicSettings();
  };
  if ($('#ms-dev')) $('#ms-dev').onchange = e => { native ? saveMic({ mic_dev_app: e.target.value === '' ? null : +e.target.value, mic_chans: [0] }) : saveMic({ mic_device: e.target.value }); native ? (S.mic ? restart() : drawMicSettings()) : restart(); };
  $$('#ms-next button').forEach(b => b.onclick = () => { saveMic({ next_offset: +b.dataset.n }); $$('#ms-next button').forEach(x => x.classList.toggle('on', x === b)); });
  $('#ms-test').onclick = async () => { if (S.mic) micOff(); else await micOn(); drawMicSettings(); };
  $$('#ms-ch button').forEach(b => b.onclick = () => { saveMic({ mic_channel: b.dataset.c }); $$('#ms-ch button').forEach(x => x.classList.toggle('on', x === b)); restart(); });
  $$('#ms-chn button').forEach(b => b.onclick = () => { saveMic({ mic_chans: JSON.parse(b.dataset.c) }); $$('#ms-chn button').forEach(x => x.classList.toggle('on', x === b)); restart(); });
  if ($('#ms-clean')) $('#ms-clean').onchange = e => { saveMic({ mic_clean: e.target.checked }); restart(); };
  if ($('#ms-asio')) $('#ms-asio').onchange = e => { saveMic({ mic_asio: e.target.checked }); toast('Takes effect when Kashimochi starts again.'); };
  if ($('#ms-nk')) $('#ms-nk').onchange = e => saveMic({ natural_voice: e.target.checked });
  $('#ms-mon').onchange = e => { saveMic({ mic_monitor: e.target.checked }); micApply(); };
  $('#ms-echo').oninput = e => { $('#ms-ev').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_echo: +e.target.value / 100 }); micApply(); };
  $('#ms-vol').oninput = e => { $('#ms-vv').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_vol: +e.target.value / 100 }); micApply(); };
}

// ---------------------------------------------------------------- pitch and score
// The singer's melody (worked out once by the app from the separated voice) scrolls as notes; your voice, heard
// through the microphone, is the dot. A note counts as sung when you're within a semitone of it, in any octave
// (so anyone can sing along with any singer). The score is the share of the melody you sang.
const PT = { ref: null, notes: [], trail: [] };
async function pitchLoad(id) {
  PT.ref = null; PT.notes = []; PT.trail = []; PT.id = id; pitchRun();
  try {
    const [r, mel] = await Promise.all([api('pitch', { id }), api('notes_of', { id }).catch(() => null)]);
    if (PT.id !== id || !r) return;
    PT.ref = r; PT.voiced = r.frames.filter(Boolean).length;
    // the melody as the Studio shows it: fixed by hand, or the detected one tidied to the song's grid
    const notes = mel ? (mel.edited ? mel.notes : (S.song?.song?.id === id ? melodyFor(S.song, mel.detected || []) : mel.notes)) : null;
    if (notes && notes.length) {
      const hop = r.hop, ref = new Float32Array(r.frames.length);
      PT.notes = notes.map(([a, b, m]) => ({ i0: Math.max(0, Math.round(a / hop)), i1: Math.max(0, Math.round(b / hop) - 1), m: Math.round(m) })).filter(n => n.i1 >= n.i0);
      for (const n of PT.notes) for (let i = n.i0; i <= n.i1 && i < ref.length; i++) ref[i] = n.m;
      PT.melody = ref;
    } else { PT.notes = notesOf(r); PT.melody = null; }
  }
  catch (e) { }
}
function pitchRun() { PT.run = { hits: 0, ref: 0, last: -1 }; PT.hitAt = new Uint8Array(PT.ref ? PT.ref.frames.length : 0); }
function notesOf(ref) {
  const f = ref.frames, out = []; let cur = null;
  for (let i = 0; i < f.length; i++) {
    const v = f[i] / 10;
    if (!v) { cur = null; continue; }
    if (cur && Math.abs(v - cur.m) < 0.7) { cur.i1 = i; cur.sum += v; cur.n++; cur.m = cur.sum / cur.n; }
    else { cur = { i0: i, i1: i, sum: v, n: 1, m: v }; out.push(cur); }
  }
  return out.filter(n => n.i1 - n.i0 >= 3).map(n => ({ i0: n.i0, i1: n.i1, m: Math.round(n.m) }));
}
// YIN on the microphone (brought down to about 16 kHz): the note being sung, or 0
function detectPitch(buf, rate) {
  const ds = Math.max(1, Math.round(rate / 16000)), sr = rate / ds, n = Math.floor(buf.length / ds);
  const x = PT.x && PT.x.length === n ? PT.x : (PT.x = new Float32Array(n));
  let e = 0;
  for (let i = 0; i < n; i++) { let s = 0; for (let k = 0; k < ds; k++) s += buf[i * ds + k]; x[i] = s / ds; e += x[i] * x[i]; }
  if (Math.sqrt(e / n) < 0.008) return 0;
  const tmin = Math.floor(sr / 1000), tmax = Math.min(Math.floor(sr / 70), Math.floor(n / 2)), W = n - tmax;
  const dn = PT.dn && PT.dn.length === tmax + 2 ? PT.dn : (PT.dn = new Float32Array(tmax + 2));
  let cum = 0; dn[0] = 1;
  for (let t = 1; t <= tmax; t++) { let s = 0; for (let i = 0; i < W; i++) { const v = x[i] - x[i + t]; s += v * v; } cum += s; dn[t] = cum ? s * t / cum : 1; }
  let tau = -1;
  for (let t = tmin; t < tmax; t++) if (dn[t] < 0.15) { while (t + 1 < tmax && dn[t + 1] < dn[t]) t++; tau = t; break; }
  if (tau < 1) return 0;
  const y0 = dn[tau - 1], y1 = dn[tau], y2 = dn[tau + 1], den = y0 - 2 * y1 + y2;
  const tt = den ? tau + 0.5 * (y0 - y2) / den : tau;
  return tt > 0 ? 69 + 12 * Math.log2(sr / tt / 440) : 0;
}
function pitchLoop() {
  requestAnimationFrame(pitchLoop);
  const cv = document.getElementById('s-pitch');
  const show = S.page === 'sing' && cv && PT.ref && S.mic && S.boot.settings.sing_pitch !== false;
  if (cv) cv.hidden = !show;
  if (!show) return;
  const p = player(), hop = PT.ref.hop, t = p.currentTime - (S.song.song.sync || 0);
  const key = S.song.stems_key ? (S.song.karaoke?.key || 0) : 0;
  const refAt = i => { const v = PT.melody ? PT.melody[i] : PT.ref.frames[i] / 10; return v ? v + key : 0; };
  const idx = Math.round(t / hop), ref = refAt(idx);
  // your voice, brought to the octave of the melody
  let me;
  if (S.mic.native) me = S.mic.pitch || 0;
  else { S.mic.analyser.getFloatTimeDomainData(S.mic.buf); me = detectPitch(S.mic.buf, S.mic.ctx.sampleRate); }
  const target = ref || PT.lastRef || 60;
  if (me) me += 12 * Math.round((target - me) / 12);
  if (ref) PT.lastRef = ref;
  const hit = !!(ref && me && Math.abs(me - ref) <= 1);
  if (!p.paused && idx !== PT.run.last && idx >= 0) {
    PT.run.last = idx;
    if (ref) { PT.run.ref++; if (hit) { PT.run.hits++; PT.hitAt[idx] = 1; } }
    PT.trail.push({ t, m: me, hit });
  }
  PT.trail = PT.trail.filter(x => x.t > t - 2 && x.t <= t + 0.05);
  // draw: 6 seconds, the playhead at a quarter
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== W * dpr || cv.height !== H * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
  const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
  const span = 6, x0 = W * 0.25, pps = W / span, tA = t - span * 0.25, tB = tA + span;
  const vis = PT.notes.filter(n => n.i1 * hop >= tA && n.i0 * hop <= tB);
  let lo = Math.min(...vis.map(n => n.m + key), (me || 99)), hi = Math.max(...vis.map(n => n.m + key), (me || 0));
  if (!isFinite(lo) || !isFinite(hi) || lo > hi) { lo = (PT.lo ?? 55); hi = (PT.hi ?? 67); }
  if (hi - lo < 12) { const mid = (hi + lo) / 2; lo = mid - 6; hi = mid + 6; }
  PT.lo = PT.lo == null ? lo - 1 : PT.lo + (lo - 1 - PT.lo) * 0.08; PT.hi = PT.hi == null ? hi + 1 : PT.hi + (hi + 1 - PT.hi) * 0.08;
  const y = m => 8 + (H - 16) * (1 - (m - PT.lo) / (PT.hi - PT.lo)), bh = Math.max(5, (H - 16) / (PT.hi - PT.lo) * 0.7);
  const X = tt => x0 + (tt - t) * pps;
  const fill = getComputedStyle(document.documentElement).getPropertyValue('--k-fill').trim() || '#ffd84d';
  for (const n of vis) {
    const m = n.m + key, yy = y(m) - bh / 2;
    c.fillStyle = 'rgba(255,255,255,.28)'; roundRect(c, X(n.i0 * hop), yy, (n.i1 - n.i0 + 1) * hop * pps, bh, bh / 2); c.fill();
    c.fillStyle = fill;  // the parts you sang
    for (let i = n.i0; i <= n.i1; i++) if (PT.hitAt[i]) c.fillRect(X(i * hop), yy, hop * pps + 0.5, bh);
  }
  c.fillStyle = 'rgba(255,255,255,.55)'; c.fillRect(x0 - 1, 0, 2, H);
  for (const d of PT.trail) if (d.m) { c.fillStyle = d.hit ? '#3ddc84' : 'rgba(255,120,110,.85)'; c.beginPath(); c.arc(X(d.t), y(d.m), 2.6, 0, 7); c.fill(); }
  if (me) { c.fillStyle = hit ? '#3ddc84' : '#ff786e'; c.beginPath(); c.arc(x0, y(me), 6, 0, 7); c.fill(); }

}
function roundRect(c, x, y, w, h, r) { r = Math.min(r, w / 2, h / 2); c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath(); }
requestAnimationFrame(pitchLoop);

// finer timing arrived (worked out again on the separated voice): the fill follows it at once
S.listeners.timing.push(m => {
  if (S.page !== 'sing' || S.song?.song?.id !== m.id) return;
  api('song', { id: m.id }).then(d => {
    if (S.song?.song?.id !== m.id) return;
    d.lines.forEach((l, i) => { if (S.song.lines[i]) S.song.lines[i].kt = l.kt; });
    S.song.song.sync = d.song.sync; S.vid.ka = undefined; singLyrics(true);
  }).catch(() => { });
});

// ---------------------------------------------------------------- saving files
async function saveInstrumental(id) {
  try { const r = await api('export_instrumental', { id }); toast('The instrumental is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); }
  catch (e) { toast(e.message, 'bad'); }
}
async function saveKaraokeVideo(id) {
  try { await api('export_karaoke_video', { id }); } catch (e) { return toast(e.message, 'bad'); }
  const box = $('#kara-box');
  if (box) box.innerHTML = kvidBar(0);
  toast('Making the karaoke video… You can keep singing meanwhile.');
}
function kvidBar(p) {
  const pct = Math.round(p * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('film', 16)} ${tr('Making the karaoke video')}</span>
    <button class="icon-btn" id="kv-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="kv-fill" style="width:${pct}%"></span></div><div class="faint mono" id="kv-eta">${pct}%</div></div>`;
}
S.listeners.kvid = [m => {
  if (m.done) toast('The karaoke video is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: m.path }) });
  if (m.error) toast(m.error, 'bad');
  if (m.stopped) toast('Stopped.');
  const box = $('#kara-box');
  if (!box || S.song?.song?.id !== m.id || S.page !== 'sing') return;
  if (m.done || m.error || m.stopped) { box.innerHTML = ''; return; }
  if (!$('#kv-fill')) box.innerHTML = kvidBar(m.progress || 0);
  $('#kv-fill').style.width = Math.round((m.progress || 0) * 100) + '%'; $('#kv-eta').textContent = Math.round((m.progress || 0) * 100) + '%';
  $('#kv-stop').onclick = () => api('stop_karaoke_video', { id: m.id });
}];

// ---------------------------------------------------------------- the queue
// The songs to sing next, in order (kept between sessions). When a song ends, the next one starts after a few
// seconds; a song leaves the queue when it starts.
const queue = () => S.boot.settings.kara_queue || [];
function saveQueue(q) {
  S.boot.settings.kara_queue = q;
  api('settings_update', { values: { kara_queue: q } }).catch(() => { });
  const b = $('#badge-queue'); if (b) { b.textContent = q.length; b.classList.toggle('show', q.length > 0); }
  sqBadge(); if ($('#sq')) sqDraw();
}
function queueAdd(id, next) {
  const q = queue().filter(x => x !== id);
  next ? q.unshift(id) : q.push(id);
  saveQueue(q);
  toast(next ? 'It plays next.' : 'Added to the queue.', '', { label: 'See the queue', run: () => go('kqueue') });
  if (S.page === 'kqueue') pageQueue();
}
function queueNext() {
  const q = queue(); if (!q.length) return;
  const [id, ...rest] = q; saveQueue(rest);
  S.autoplay = id; go('sing', { id });
}
// the end of a song: the next one in the queue after a few seconds (unless you cancel), or sing it again;
// and a way to learn the words you just sang
function afterSong() {
  if (S.page !== 'sing') return;
  $('.up-next')?.remove(); $('#vbox .nx-card')?.remove();
  const id = queue()[0], cur = S.song.song.id, s = id && S.songs.find(x => x.id === id);
  const el = document.createElement('div'); el.className = 'up-next';
  el.innerHTML = (id ? `<div><div class="faint">${tr('Up next')}</div><b class="notr">${s ? nmH(s) : esc(id)}</b> <span class="faint notr">${s ? nmH(s, 'artist') : ''}</span></div>
      <button class="btn small primary" data-go>Sing now</button>` : '')
    + `<button class="btn small" data-again>${icon('replay', 15)} Sing again</button><button class="btn small tonal" data-review>${icon('eye', 15)} Review the song</button><button class="btn small" data-learn>${icon('cards', 15)} Learn the words</button>`;
  $('#vbox')?.appendChild(el);
  el.onclick = e => {
    if (e.target.closest('[data-go]')) { el.remove(); queueNext(); }
    if (e.target.closest('[data-again]')) { el.remove(); if (S.sing) S.sing.endedAt = 0; player().currentTime = 0; player().play(); }
    if (e.target.closest('[data-learn]')) learnWords(cur);
    if (e.target.closest('[data-review]')) go('sreview', { id: cur });
  };
}
// Karaoke → Study: the song's page, on its stand-out words
function learnWords(id) { S.vid = { ...(S.vid || {}), tab: 'words' }; go('song', { id }); }
function titleNext() {
  const id = queue()[0]; if (!id) return '';
  const s = S.songs.find(x => x.id === id);
  return `<div class="nx">${tr('Up next')}: <b class="notr">${s ? nmH(s) : ''}</b></div>`;
}
function mixPop(refresh) {
  const old = $('.mix-pop'); if (old && !refresh) { old.remove(); return; } old?.remove();
  const st = S.boot.settings, mv = Math.round((st.music_vol ?? 1) * 100), gv = Math.round((st.guide_vocal ?? 0) * 100);
  const pop = document.createElement('div'); pop.className = 'vlook-pop mix-pop';
  pop.innerHTML = `<div class="t">Music <span class="mono faint" id="mx-mv">${mv}%</span></div><input type="range" id="mx-m" min="0" max="100" step="5" value="${mv}">
    <div class="t" style="margin-top:14px">Guide vocal <span class="mono faint" id="mx-gv">${gv}%</span></div><input type="range" id="mx-g" min="0" max="100" step="5" value="${gv}">
    <div class="faint" style="margin-top:4px">How much of the singer's voice to keep</div>
    <div class="t" style="margin-top:14px">${tr('Speed')} <span class="mono faint" id="mx-sv">${Math.round(player().playbackRate * 100)}%</span></div><input type="range" id="mx-s" min="50" max="125" step="5" value="${Math.round(player().playbackRate * 100)}">
    <div class="faint" style="margin-top:4px">${tr('Slower to practise; the key stays the same')}</div>`;
  $('.mix-wrap').appendChild(pop); hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  const save = v => { Object.assign(S.boot.settings, v); applyMix(); clearTimeout(S.mixT); S.mixT = setTimeout(() => api('settings_update', { values: v }).catch(() => { }), 400); };
  $('#mx-m', pop).oninput = e => { fillRange(e.target); $('#mx-mv').textContent = e.target.value + '%'; save({ music_vol: +e.target.value / 100 }); };
  $('#mx-g', pop).oninput = e => { fillRange(e.target); $('#mx-gv').textContent = e.target.value + '%'; save({ guide_vocal: +e.target.value / 100 }); };
  $('#mx-s', pop).oninput = e => { fillRange(e.target); $('#mx-sv').textContent = e.target.value + '%'; const p = player(); p.preservesPitch = true; p.playbackRate = +e.target.value / 100; S.player_speed = p.playbackRate; };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
function shortcutsSheet() {
  if ($('.scrim')) return;
  const rows = [['Space', 'Play or pause'], ['← →', 'Back or forward 5 seconds'], ['M', 'Microphone on or off'], ['R', 'Record a take'], ['P', 'Pitch lane'],
    ['S', 'Skip the intro or a long break'], ['N', 'Next song in the queue'], ['Q', 'Show or hide the queue'], ['T', 'Practice'], ['F', 'Full screen'], ['− +', 'Smaller or bigger lyrics'], ['?', 'These shortcuts']];
  sheet(`<h2>Keyboard shortcuts</h2><div class="kb-list">${rows.map(([k, t]) => `<div class="kb-row"><span class="kbd">${k}</span><span>${tr(t)}</span></div>`).join('')}</div>
    <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}
async function pageQueue() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  const q = queue().filter(id => S.songs.some(s => s.id === id));
  if (q.length !== queue().length) saveQueue(q);
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Queue</h1><div class="sub">The songs to sing next, in order. When a song ends, the next one starts.</div></div>
      <div class="row" style="gap:8px;margin-left:auto;align-self:center">${q.length ? `<button class="btn" id="q-clear">Clear</button><button class="btn primary" id="q-go">${icon('play', 18)} Start</button>` : ''}</div></div>
    ${q.length ? `<div class="card q-list">${q.map((id, i) => { const s = S.songs.find(x => x.id === id);
      return `<div class="q-row" data-id="${esc(id)}"><span class="mono faint" style="width:24px">${i + 1}</span>
        <div class="q-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
        <div style="flex:1;min-width:0"><b class="notr">${nmH(s)}</b><div class="faint notr">${nmH(s, 'artist')}</div></div>
        ${s.kara ? '' : `<span class="tag">${tr('Needs a karaoke version')}</span>`}
        <button class="icon-btn" data-up title="Move up" ${i ? '' : 'disabled'}>↑</button><button class="icon-btn" data-down title="Move down" ${i < q.length - 1 ? '' : 'disabled'}>↓</button>
        <button class="icon-btn" data-rm title="Remove">${icon('close', 16)}</button></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎤</div>The queue is empty. In Sing, open a song's menu (⋯ or right-click) and choose Add to the queue.</div>`}
  </div>`;
  if (!q.length) return;
  $('#q-go').onclick = () => queueNext();
  $('#q-clear').onclick = () => { saveQueue([]); pageQueue(); };
  $$('.q-row').forEach(r => {
    const id = r.dataset.id, i = q.indexOf(id);
    const move = d => { const x = [...q]; x.splice(i, 1); x.splice(i + d, 0, id); saveQueue(x); pageQueue(); };
    $('[data-up]', r).onclick = () => move(-1);
    $('[data-down]', r).onclick = () => move(1);
    $('[data-rm]', r).onclick = () => { saveQueue(q.filter(x => x !== id)); pageQueue(); };
  });
}

// ---------------------------------------------------------------- my takes
// My takes: now inside the Studio tab
const pageTakes = (p = {}) => pageStudioHome({ ...p, tab: 'takes' });
function renderTakes(box, list, id) {
  const groups = {};
  list.forEach(t => (groups[t.song] ||= []).push(t));
  const order = Object.keys(groups).sort((a, b) => (a === id ? -1 : b === id ? 1 : groups[b][0].created - groups[a][0].created));
  box.innerHTML = `<div>
    ${order.length ? order.map(sid => { const s = S.songs.find(x => x.id === sid) || { title: groups[sid][0].title, artist: groups[sid][0].artist };
      return `<div class="section-title notr">${nmH(s)} <span class="faint">${nmH(s, 'artist')}</span></div>
      <div class="takes">${groups[sid].map(t => `<div class="take" data-n="${esc(t.name)}">
        <div class="row" style="gap:10px">${t.kind === 'mix' ? `<span class="tag accent">${tr('Studio mix')}</span>` : ''}<b>${esc(new Date(t.created * 1000).toLocaleString())}</b><span class="faint mono">${fmtTime(t.duration)}</span>
          ${t.key ? `<span class="tag">${tr('Key')} ${keyText(t.key)}</span>` : ''}
          <span class="spacer"></span><button class="btn small tonal" data-save>${icon('download', 15)} ${tr('Save a copy')}</button><button class="icon-btn" data-show title="Show in folder">${icon('folder', 18)}</button><button class="icon-btn" data-del title="Delete">${icon('trash', 18)}</button></div>
        <audio controls preload="none" src="${media(t.url)}"></audio></div>`).join('')}</div>`; }).join('')
      : `<div class="card empty"><div class="big">🎙️</div>No takes yet. While singing, turn the microphone on and press the record button (or R).</div>`}
  </div>`;
  hydrate(box);
  $$('.take', box).forEach(el => {
    const t = list.find(x => x.name === el.dataset.n), a = $('audio', el);
    a.onplay = () => { player().pause(); $$('.take audio').forEach(x => x !== a && x.pause()); };
    $('[data-save]', el).onclick = async () => { try { const r = await api('export_take', { name: t.name }); toast('Saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); } catch (e) { toast(e.message, 'bad'); } };
    $('[data-show]', el).onclick = () => api('show_in_folder', { path: t.path });
    $('[data-del]', el).onclick = async () => { if (await confirmSheet('Delete this take?', 'The recording is removed from your computer.', 'Delete', true)) { await call('delete_take', { name: t.name }); el.remove(); } };
  });
}
// ---------------------------------------------------------------- the Studio tab: projects and takes
async function pageStudioHome({ tab = 'projects', id } = {}) {
  const navAt = S.nav;
  const [projects, takes] = await Promise.all([api('studio_projects').catch(() => []), api('takes', {}).catch(() => []), loadSongs()]);
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Studio</h1><div class="sub">${tr('Layer your takes over the music: harmonies, ad-libs; fix the timing of the lyrics and the melody; make a mix.')}</div></div></div>
    <div class="row" style="margin-bottom:18px;gap:10px;flex-wrap:wrap"><div class="seg" id="sh-tab"><button data-t="projects" class="${tab === 'projects' ? 'on' : ''}">${tr('Projects')}</button><button data-t="takes" class="${tab === 'takes' ? 'on' : ''}">${tr('My takes')} <span class="faint">${takes.length || ''}</span></button></div>
      <input class="input" id="sh-q" placeholder="${tr('Search your songs')}" style="max-width:280px" ${tab === 'takes' ? 'hidden' : ''}></div>
    <div id="sh-body"></div></div>`;
  $$('#sh-tab button').forEach(b => b.onclick = () => pageStudioHome({ tab: b.dataset.t }));
  const body = $('#sh-body');
  if (tab === 'takes') return renderTakes(body, takes, id);
  const has = new Map(projects.map(p => [p.id, p]));
  const draw = () => {
    const q = $('#sh-q').value.trim().toLowerCase(), m = s => !q || nmAll(s).toLowerCase().includes(q);
    const mine = projects.map(p => S.songs.find(s => s.id === p.id)).filter(s => s && m(s));
    const ready = S.songs.filter(s => s.kara && !has.has(s.id) && m(s));
    body.innerHTML = `${mine.length ? `<div class="section-title">${tr('Your projects')}</div><div class="songs">${mine.map(s => studioTile(s, has.get(s.id))).join('')}</div>` : ''}
      <div class="section-title" style="margin-top:${mine.length ? 26 : 0}px">${tr('Start a project')}</div>
      ${ready.length ? `<div class="songs">${ready.map(s => studioTile(s)).join('')}</div>` : `<div class="card empty"><div class="big">🎚️</div>${tr('Songs with a karaoke version show up here. Make one from Sing.')}</div>`}`;
    hydrate(body);
    $$('.k-tile', body).forEach(t => t.onclick = () => go('studio', { id: t.dataset.id }));
  };
  $('#sh-q').oninput = draw;
  draw();
}
function studioTile(s, p) {
  return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      <span class="k-play">${icon('sliders', 34)}</span></div>
    <div class="meta"><div class="title notr">${nmH(s)}</div><div class="artist notr">${nmH(s, 'artist')}</div>
      <div class="foot">${p ? `<span class="tag accent">${plural(p.layers, 'layer')}</span><span class="spacer"></span><span class="faint">${new Date(p.updated * 1000).toLocaleDateString()}</span>` : `<span class="faint">${tr('Open in the Studio')}</span>`}</div></div></div>`;
}

// ---------------------------------------------------------------- the Practice tab
// What was practised lately (this computer only): song → {at, part, mode, best, passes}
const pracHist = (v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('lyricards.prac') || '{}'); localStorage.setItem('lyricards.prac', JSON.stringify(v)); } catch (e) { return {}; } };
async function pagePractice() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  const hist = pracHist();
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>${tr('Practice')}</h1><div class="sub">${tr('Learn a song part by part: loop a verse or the chorus, hear a line then sing it back, hide the words bit by bit, slow it down.')}</div></div></div>
    <div class="prac-how">
      <div class="card"><b>${icon('loop', 18)} ${tr('Loop a part')}</b><div class="faint">${tr('A section from the Studio, a few lines, or the line you are on, again and again, with a score for each pass.')}</div></div>
      <div class="card"><b>${icon('headphones', 18)} ${tr('Listen, then sing')}</b><div class="faint">${tr('Each line plays with the singer, then again for you to sing.')}</div></div>
      <div class="card"><b>${icon('eye', 18)} ${tr('Learn the words')}</b><div class="faint">${tr('Hints, gaps, then from memory: each word shows as it is sung.')}</div></div>
    </div>
    <div class="row" style="margin:22px 0 14px;gap:10px"><input class="input" id="pr-q" placeholder="${tr('Search your songs')}" style="max-width:280px"></div>
    <div id="pr-body"></div></div>`;
  const draw = () => {
    const q = $('#pr-q').value.trim().toLowerCase(), m = s => !q || nmAll(s).toLowerCase().includes(q);
    const ready = S.songs.filter(s => s.kara && m(s));
    const recent = ready.filter(s => hist[s.id]).sort((a, b) => hist[b.id].at - hist[a.id].at);
    const rest = ready.filter(s => !hist[s.id]);
    const tile = s => { const h = hist[s.id]; return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
      <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}<span class="k-play">${icon('practice', 34)}</span></div>
      <div class="meta"><div class="title notr">${nmH(s)}</div><div class="artist notr">${nmH(s, 'artist')}</div>
        <div class="foot">${h ? `<span class="tag accent">${esc(h.part || '')}</span>${h.best != null ? `<span class="faint">${tr('best')} ${h.best}%</span>` : ''}<span class="spacer"></span><span class="faint">${new Date(h.at).toLocaleDateString()}</span>` : `<span class="faint">${tr('Not practised yet')}</span>`}</div></div></div>`; };
    $('#pr-body').innerHTML = (recent.length ? `<div class="section-title">${tr('Keep practising')}</div><div class="songs">${recent.map(tile).join('')}</div>` : '')
      + `<div class="section-title" style="margin-top:${recent.length ? 26 : 0}px">${recent.length ? tr('Other songs') : tr('Pick a song')}</div>`
      + (rest.length ? `<div class="songs">${rest.map(tile).join('')}</div>` : recent.length ? '' : `<div class="card empty"><div class="big">🎤</div>${tr('Songs with a karaoke version show up here. Make one from Sing.')}</div>`);
    hydrate($('#pr-body'));
    $$('#pr-body .k-tile').forEach(t => t.onclick = () => go('sing', { id: t.dataset.id, practice: true }));
  };
  $('#pr-q').oninput = draw;
  draw();
}

// the queue's count on the side bar, from the start
setTimeout(() => { try { const q = queue(); const b = $('#badge-queue'); if (b) { b.textContent = q.length; b.classList.toggle('show', q.length > 0); } } catch (e) { } }, 1500);

S.listeners.genres = [m => { if (m.done) toast(tr('Found the genre of {n} of {m} songs.').replace('{n}', m.found).replace('{m}', m.total)); }];

// ---------------------------------------------------------------- playlists
async function playlistPick(anchor, songId) {
  const pls = await api('playlists');
  const add = async id => { await call('playlist_add', { id, song: songId }); toast('Added to the playlist.'); };
  menu(anchor, [
    ...pls.map(p => ({ icon: p.songs.includes(songId) ? 'check' : 'decks', label: `${p.name} (${p.songs.length})`, run: () => add(p.id) })),
    ...(pls.length ? ['-'] : []),
    { icon: 'plus', label: 'New playlist…', run: () => playlistNew([songId]) },
  ]);
}
function playlistNew(songs = [], after) {
  const sh = sheet(`<h2>New playlist</h2><div class="field" style="margin-top:14px"><label>Name</label><input class="input" id="pl-n" placeholder="${tr('e.g. Friday night')}"></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Create</button></div>`);
  const ok = async () => { const id = await call('playlist_save', { name: $('#pl-n', sh.el).value, songs }); sh.close(); toast(songs.length ? 'Added to the playlist.' : 'Playlist created.'); after ? after(id) : (S.page === 'kplaylists' && pagePlaylists()); };
  $('#ok', sh.el).onclick = ok; $('#pl-n', sh.el).onkeydown = e => e.key === 'Enter' && ok(); $('#pl-n', sh.el).focus();
}
const singAll = (ids, shuffle) => {
  const list = ids.filter(id => S.songs.some(s => s.id === id && s.status === 'ready'));
  if (!list.length) return toast('No song in this playlist is ready yet.');
  if (shuffle) for (let i = list.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [list[i], list[j]] = [list[j], list[i]]; }
  saveQueue(list); queueNext();
};
async function pagePlaylists() {
  const navAt = S.nav;
  const [pls] = await Promise.all([api('playlists'), loadSongs()]);
  if (navAt !== S.nav) return;
  const cover = id => S.songs.find(s => s.id === id)?.cover;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Playlists</h1><div class="sub">Your songs grouped for a night of singing. Sing a whole playlist in order, or shuffled.</div></div>
      <button class="btn tonal" id="pl-new" style="margin-left:auto;align-self:center">${icon('plus', 18)} New playlist</button></div>
    ${pls.length ? `<div class="songs">${pls.map(p => { const ids = p.songs.filter(id => S.songs.some(s => s.id === id)); const cv = ids.map(cover).filter(Boolean).slice(0, 4);
      return `<div class="song-tile pl-tile" data-id="${p.id}"><div class="cover pl-cover ${cv.length >= 4 ? 'grid4' : ''}">${cv.length >= 4 ? cv.map(c => `<i style="background-image:url('${media(c)}')"></i>`).join('') : cv.length ? `<i style="background-image:url('${media(cv[0])}')"></i>` : icon('music', 34)}</div>
        <div class="meta"><div class="title notr">${esc(p.name)}</div><div class="artist">${tr('{n} songs').replace('{n}', ids.length)}</div></div></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎶</div>No playlists yet. Make one here, or from a song's menu in Sing (⋯ or right-click) › Add to a playlist.</div>`}
  </div>`;
  $('#pl-new').onclick = () => playlistNew([], id => go('kplaylist', { id }));
  $$('.pl-tile').forEach(t => t.onclick = () => go('kplaylist', { id: +t.dataset.id }));
}
async function pagePlaylist({ id }) {
  const navAt = S.nav;
  const [pls] = await Promise.all([api('playlists'), loadSongs()]);
  if (navAt !== S.nav) return;
  const p = pls.find(x => x.id === id); if (!p) return go('kplaylists');
  const ids = p.songs.filter(x => S.songs.some(s => s.id === x));
  const save = songs => api('playlist_save', { id, name: p.name, songs }).then(() => pagePlaylist({ id }));
  $('#main').innerHTML = `<div class="page">
    <div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div><h1 class="notr">${esc(p.name)}</h1><div class="sub">${tr('{n} songs').replace('{n}', ids.length)}</div></div>
      <div class="row" style="gap:8px;margin-left:auto;align-self:center"><button class="icon-btn" id="pl-more">${icon('more')}</button><button class="btn tonal" id="pl-add">${icon('plus', 18)} Add songs</button>
        ${ids.length ? `<button class="btn tonal" id="pl-shuf">Shuffle</button><button class="btn primary" id="pl-go">${icon('play', 18)} Sing all</button>` : ''}</div></div>
    ${ids.length ? `<div class="card q-list">${ids.map((sid, i) => { const s = S.songs.find(x => x.id === sid);
      return `<div class="q-row" data-id="${esc(sid)}"><span class="mono faint" style="width:24px">${i + 1}</span>
        <div class="q-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
        <div style="flex:1;min-width:0;cursor:pointer" data-sing><b class="notr">${nmH(s)}</b><div class="faint notr">${[nmH(s, 'artist'), esc((s.tags || []).join(', '))].filter(Boolean).join(' · ')}</div></div>
        ${s.kara ? '' : `<span class="tag">${tr('Needs a karaoke version')}</span>`}
        <button class="icon-btn" data-up title="Move up" ${i ? '' : 'disabled'}>↑</button><button class="icon-btn" data-down title="Move down" ${i < ids.length - 1 ? '' : 'disabled'}>↓</button>
        <button class="icon-btn" data-rm title="Remove from the playlist">${icon('close', 16)}</button></div>`; }).join('')}</div>`
      : `<div class="card empty"><div class="big">🎶</div>This playlist is empty. Add songs with the button above.</div>`}
  </div>`;
  $('#back').onclick = () => go('kplaylists');
  if ($('#pl-go')) { $('#pl-go').onclick = () => singAll(ids); $('#pl-shuf').onclick = () => singAll(ids, true); }
  $('#pl-more').onclick = e => menu(e.currentTarget, [
    { icon: 'edit', label: 'Rename', run: () => { const sh = sheet(`<h2>Rename</h2><input class="input" id="pl-n" value="${esc(p.name)}" style="margin-top:14px"><div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button></div>`);
      $('#ok', sh.el).onclick = async () => { p.name = $('#pl-n', sh.el).value.trim() || p.name; sh.close(); await save(ids); }; } },
    { icon: 'next', label: 'Add all to the queue', run: () => { saveQueue([...queue(), ...ids.filter(x => !queue().includes(x))]); toast('Added to the queue.'); } },
    '-',
    { icon: 'trash', label: 'Delete the playlist', danger: true, run: async () => { if (await confirmSheet('Delete this playlist?', 'Its songs stay in your library.', 'Delete', true)) { await call('playlist_delete', { id }); go('kplaylists'); } } },
  ]);
  $('#pl-add').onclick = () => {
    const cand = S.songs.filter(singable);
    const sh = sheet(`<h2>Add songs</h2><input class="input" id="pa-q" placeholder="${tr('Search your songs')}" style="margin-top:12px">
      <div class="pa-list" id="pa-list"></div><div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Add</button></div>`, { wide: true });
    const picked = new Set();
    const draw = () => {
      const q = $('#pa-q', sh.el).value.trim().toLowerCase();
      $('#pa-list', sh.el).innerHTML = cand.filter(s => !q || `${nmAll(s)} ${(s.tags || []).join(' ')}`.toLowerCase().includes(q)).map(s =>
        `<label class="pa-row notr"><input type="checkbox" value="${esc(s.id)}" ${ids.includes(s.id) ? 'checked disabled' : picked.has(s.id) ? 'checked' : ''}><b>${nmH(s)}</b><span class="faint">${nmH(s, 'artist')}</span></label>`).join('');
      $$('#pa-list input', sh.el).forEach(c => c.onchange = () => c.checked ? picked.add(c.value) : picked.delete(c.value));
    };
    $('#pa-q', sh.el).oninput = draw; draw();
    $('#ok', sh.el).onclick = async () => { sh.close(); await save([...ids, ...picked]); };
  };
  $$('.q-row').forEach(r => {
    const sid = r.dataset.id, i = ids.indexOf(sid);
    const move = d => { const x = [...ids]; x.splice(i, 1); x.splice(i + d, 0, sid); save(x); };
    $('[data-up]', r).onclick = () => move(-1);
    $('[data-down]', r).onclick = () => move(1);
    $('[data-rm]', r).onclick = () => save(ids.filter(x => x !== sid));
    $('[data-sing]', r).onclick = () => go('sing', { id: sid });
  });
}

// ---------------------------------------------------------------- the queue panel (singing screen, Q)
// On the right of the video: search your songs, suggestions, and the queue. A song is added at the end, or to play
// next. The queue shows its next few songs (or all of them), can be reordered by dragging, and each song has a menu
// (right-click): play next, sing now, key, add to a playlist, remove.
const SQ_SHOW = 4;
function sqBadge() { const b = $('#s-qn'); if (b) b.textContent = queue().length || ''; }
function sqToggle(on = !$('#sq')) {
  S.sqOpen = on;
  if (on) sqPanel(); else { $('#sq')?.remove(); $('#vbox')?.classList.remove('sq-open'); }
  $('#s-q')?.classList.toggle('on', on);
}
function sqPanel() {
  if (S.page !== 'sing' || !$('#vbox')) return;
  $('#sq')?.remove();
  const el = document.createElement('div'); el.id = 'sq'; el.className = 'sq';
  el.innerHTML = `<div class="sq-head"><b>${tr('Queue')}</b><span class="spacer"></span>
      <button class="icon-btn" id="sq-skip" title="${tr('Skip to the next song')} (N)">${icon('next', 18)}</button>
      <button class="icon-btn" id="sq-x" title="${tr('Close')} (Q)">${icon('close', 18)}</button></div>
    <div class="sq-search">${icon('search', 16)}<input class="notr" id="sq-q" placeholder="${tr('Search your songs')}" autocomplete="off"></div>
    <div class="sq-body" id="sq-body"></div>`;
  $('#vbox').appendChild(el); $('#vbox').classList.add('sq-open');
  $('#s-q')?.classList.add('on');
  ['keydown', 'keyup', 'keypress'].forEach(t => $('#sq-q', el).addEventListener(t, e => e.stopPropagation()));
  $('#sq-q', el).oninput = () => sqDraw();
  $('#sq-q', el).onkeydown = e => { if (e.key === 'Escape') { e.target.value ? (e.target.value = '', sqDraw()) : e.target.blur(); } };
  $('#sq-x', el).onclick = () => sqToggle(false);
  $('#sq-skip', el).onclick = () => queue().length ? queueNext() : toast(tr('The queue is empty.'));
  el.addEventListener('mousedown', e => e.stopPropagation());
  el.addEventListener('click', e => e.stopPropagation());
  sqDraw();
}
// songs to suggest: same artist, then shared tags, then language as the song being sung; ready to sing first
function sqSuggest(n = 6) {
  const cur = S.song?.song || {}, q = new Set(queue()), seen = new Set([cur.id, ...q]);
  const pool = (S.songs || []).filter(x => !seen.has(x.id) && (x.kind || 'song') === 'song' && x.status === 'ready');
  const score = x => (x.artist && x.artist === cur.artist ? 8 : 0) + Math.min(6, (x.tags || []).filter(t => (cur.tags || []).includes(t)).length * 3) + (x.lang === cur.lang ? 2 : 0) + (x.kara ? 1 : 0) + Math.random() * 1.5;
  return pool.map(x => [score(x), x]).sort((a, b) => b[0] - a[0]).slice(0, n).map(a => a[1]);
}
function sqRow(s, kind, i) {
  const cover = s.cover ? `background-image:url('${media(s.cover)}')` : '';
  return `<div class="sq-row ${kind}" data-id="${esc(s.id)}" ${kind === 'q' ? 'draggable="true"' : ''}>
    ${kind === 'q' ? `<span class="sq-n mono faint">${i + 1}</span>` : ''}<div class="q-cover" style="${cover}"></div>
    <div class="sq-t"><b class="notr ellipsis">${nmH(s)}</b><div class="faint notr ellipsis">${nmH(s, 'artist')}${s.kara_key ? ` · ${tr('Key')} ${keyText(s.kara_key)}` : ''}</div></div>
    ${kind === 'q' ? `<button class="icon-btn" data-more title="${tr('More')}">${icon('more', 18)}</button>`
      : `<button class="icon-btn" data-next title="${tr('Play next')}">${icon('next', 17)}</button><button class="icon-btn" data-add title="${tr('Add to the queue')}">${icon('plus', 17)}</button>`}</div>`;
}
function sqDraw() {
  const box = $('#sq-body'); if (!box) return;
  const all = S.songs || [], q = queue().filter(id => all.some(x => x.id === id)), text = ($('#sq-q')?.value || '').trim().toLowerCase();
  const find = id => all.find(x => x.id === id);
  let html = '';
  if (text) {
    const hits = all.filter(x => (x.kind || 'song') === 'song' && x.status === 'ready' && `${nmAll(x)} ${(x.tags || []).join(' ')}`.toLowerCase().includes(text)).slice(0, 30);
    html = hits.length ? hits.map(x => sqRow(x, 'add')).join('') : `<div class="faint sq-empty">${tr('No song matches.')}</div>`;
  } else {
    const open = S.sqAll || q.length <= SQ_SHOW + 1, shown = open ? q : q.slice(0, SQ_SHOW);
    html = `<div class="sq-sec">${tr('Up next')}</div>` + (q.length ? `<div class="sq-list" id="sq-list">${shown.map((id, i) => sqRow(find(id), 'q', i)).join('')}</div>`
      + (q.length > SQ_SHOW + 1 ? `<button class="btn small sq-more" id="sq-all">${S.sqAll ? tr('Show less') : tr('Show all ({n})').replace('{n}', q.length)}</button>` : '')
      : `<div class="faint sq-empty">${tr('Nothing yet: search above, or add a suggestion.')}</div>`);
    const sug = sqSuggest();
    if (sug.length) html += `<div class="sq-sec">${tr('Suggested')}</div>` + sug.map(x => sqRow(x, 'add')).join('');
  }
  box.innerHTML = html;
  $('#sq-all', box)?.addEventListener('click', () => { S.sqAll = !S.sqAll; sqDraw(); });
  $$('.sq-row', box).forEach(r => {
    const id = r.dataset.id;
    $('[data-add]', r)?.addEventListener('click', () => sqAdd(id, false));
    $('[data-next]', r)?.addEventListener('click', () => sqAdd(id, true));
    $('[data-more]', r)?.addEventListener('click', e => sqMenu(r, id, e.currentTarget));
    r.addEventListener('contextmenu', e => { e.preventDefault(); sqMenu(r, id, { x: e.clientX, y: e.clientY }); });
    if (r.classList.contains('add')) r.addEventListener('dblclick', () => sqAdd(id, false));
  });
  sqDrag($('#sq-list', box));
}
function sqAdd(id, next) {
  const q = queue().filter(x => x !== id);
  next ? q.unshift(id) : q.push(id);
  saveQueue(q);
  toast(next ? tr('It plays next.') : tr('Added to the queue.'));
}
// the right-click menu of a song in the panel; it slides in
function sqMenu(row, id, at) {
  const q = queue(), i = q.indexOf(id), s = (S.songs || []).find(x => x.id === id) || {};
  const items = [];
  if (i !== 0) items.push({ label: tr('Play next'), icon: 'next', run: () => sqAdd(id, true) });
  if (i < 0) items.push({ label: tr('Add to the queue'), icon: 'plus', run: () => sqAdd(id, false) });
  items.push({ label: tr('Sing now'), icon: 'play', run: () => { if (i >= 0) saveQueue(q.filter(x => x !== id)); S.autoplay = id; go('sing', { id }); } });
  if (s.kara) items.push({ label: tr('Set the key') + (s.kara_key ? ` (${keyText(s.kara_key)})` : ''), icon: 'music', run: () => sqKey(row, id) });
  items.push({ label: tr('Add to a playlist'), icon: 'plus', run: () => playlistPick(row, id) });
  if (i >= 0) items.push('-', { label: tr('Remove from the queue'), icon: 'trash', danger: true, run: () => saveQueue(queue().filter(x => x !== id)) });
  menu(at, items);
  $('.menu')?.classList.add('slide');
}
// key of a song further down the queue: − key + (prepared in the background, so it's ready when the song starts)
function sqKey(row, id) {
  const s = (S.songs || []).find(x => x.id === id); if (!s) return;
  $$('.menu').forEach(m => m.remove());
  const m = document.createElement('div'); m.className = 'menu slide sq-key';
  const draw = () => m.innerHTML = `<div class="t">${tr('Key')}</div><div class="row" style="gap:8px;justify-content:center">
    <button class="icon-btn" data-k="-1">−</button><b class="mono" style="min-width:44px;text-align:center">${keyText(s.kara_key || 0)}</b><button class="icon-btn" data-k="1">+</button></div>
    <button class="btn small" data-k="0" style="margin-top:8px;width:100%">${tr('Original key')}</button>`;
  draw(); document.body.appendChild(m);
  const r = row.getBoundingClientRect();
  m.style.left = Math.max(10, r.left - m.offsetWidth - 8) + 'px'; m.style.top = Math.min(innerHeight - m.offsetHeight - 10, r.top) + 'px';
  m.onclick = async e => {
    const b = e.target.closest('[data-k]'); if (!b) return;
    const k = b.dataset.k === '0' ? 0 : Math.max(-6, Math.min(6, (s.kara_key || 0) + +b.dataset.k));
    if (k === (s.kara_key || 0) && b.dataset.k !== '0') return;
    try { await api('set_key', { id, semi: k }); s.kara_key = k; draw(); sqDraw(); } catch (err) { toast(err.message, 'bad'); }
  };
  setTimeout(() => document.addEventListener('mousedown', function off(e) { if (!m.contains(e.target)) { m.remove(); document.removeEventListener('mousedown', off); } }), 0);
}
// drag a song up or down the queue
function sqDrag(list) {
  if (!list) return;
  let drag = null;
  list.addEventListener('dragstart', e => { drag = e.target.closest('.sq-row'); if (!drag) return; drag.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', drag.dataset.id); });
  list.addEventListener('dragover', e => {
    if (!drag) return; e.preventDefault();
    const after = [...list.querySelectorAll('.sq-row:not(.dragging)')].find(r => { const b = r.getBoundingClientRect(); return e.clientY < b.top + b.height / 2; });
    after ? list.insertBefore(drag, after) : list.appendChild(drag);
  });
  list.addEventListener('dragend', () => {
    if (!drag) return; drag.classList.remove('dragging'); drag = null;
    const shown = [...list.querySelectorAll('.sq-row')].map(r => r.dataset.id), q = queue();
    saveQueue([...shown, ...q.filter(id => !shown.includes(id))]);
  });
}
