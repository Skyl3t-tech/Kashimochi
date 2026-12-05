// ================================================================ KARAOKE SECTION
// Two sections share the app: Study (everything to learn from a song) and Karaoke (only what's needed to sing).
// The rail shows the pages of the section you're in; each section remembers the page you were on.
const PAGE_SEC = { karaoke: 'karaoke', sing: 'karaoke' };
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
function singable(s) { return (s.kind || 'song') !== 'video' && s.status === 'ready' && s.audio; }
function karaTile(s) {
  return `<div class="song-tile k-tile" data-id="${esc(s.id)}">
    <div class="cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}">${s.cover ? '' : icon('music', 34)}
      ${s.lang && LANG_LABEL[s.lang] ? `<span class="lang-pill" lang="${s.lang}">${LANG_LABEL[s.lang]}</span>` : ''}
      <span class="k-play">${icon('play', 34)}</span></div>
    <div class="meta">
      <div class="row" style="gap:6px;align-items:flex-start"><div style="flex:1;min-width:0"><div class="title notr">${esc(s.title)}</div>
      <div class="artist notr">${esc(s.artist || '')}</div></div><button class="icon-btn tile-more" data-more title="More">${icon('more', 20)}</button></div>
      <div class="foot">${s.kara ? `<span class="tag good">Ready to sing</span>` : `<span class="tag">Needs a karaoke version</span>`}<span class="spacer"></span><span class="faint mono">${fmtTime(s.duration)}</span></div>
    </div></div>`;
}
async function pageKaraoke() {
  const navAt = S.nav;
  await loadSongs();
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><div><h1>Sing</h1><div class="sub">Pick a song and sing along: the singer's voice is taken out and the lyrics light up as they're sung.</div></div>
      <button class="btn tonal" id="k-add" style="margin-left:auto;align-self:center">${icon('plus', 18)} Add a song</button></div>
    <div class="row" style="margin-bottom:18px"><input class="input" id="k-q" placeholder="Search your songs" style="max-width:360px">
      <div class="seg" id="k-f"><button data-f="all" class="on">All</button><button data-f="ready">Ready to sing</button></div></div>
    <div class="songs" id="k-grid"></div>
  </div>`;
  let f = 'all';
  const draw = () => {
    const q = $('#k-q').value.trim().toLowerCase();
    const list = S.songs.filter(singable).filter(s => f === 'all' || s.kara)
      .filter(s => !q || `${s.title} ${s.artist || ''}`.toLowerCase().includes(q));
    $('#k-grid').innerHTML = list.length ? list.map(karaTile).join('') :
      `<div class="card empty" style="grid-column:1/-1"><div class="big">🎤</div>${S.songs.some(singable) ? 'No song matches.' : 'Songs you add show up here, ready to sing.'}</div>`;
    $$('#k-grid .k-tile').forEach(t => {
      const s = S.songs.find(x => x.id === t.dataset.id);
      t.onclick = e => { if (e.target.closest('[data-more]')) { e.stopPropagation(); return karaTileMenu(e.target.closest('[data-more]'), s); } go('sing', { id: s.id }); };
      t.oncontextmenu = e => { e.preventDefault(); karaTileMenu({ x: e.clientX, y: e.clientY }, s); };
    });
  };
  $('#k-q').oninput = draw;
  $$('#k-f button').forEach(b => b.onclick = () => { f = b.dataset.f; $$('#k-f button').forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $('#k-add').onclick = () => {
    const sh = sheet(`<h2>Add a song</h2><div id="k-addf">${addFormHtml()}</div>
      <div class="row" style="justify-content:flex-end;margin-top:16px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="k-add-go">${icon('plus', 18)} Add</button></div>`);
    bindAddForm($('#k-addf'), $('#k-add-go'), { leave: () => sh.close?.(), added: () => { sh.close?.(); $('.scrim')?.remove(); toast('Added. It shows up here once its lyrics are ready.'); } });
  };
  draw();
}
function karaTileMenu(anchor, s) {
  menu(anchor, [
    { icon: 'mic', label: 'Sing', run: () => go('sing', { id: s.id }) },
    { icon: 'cards', label: 'Study this song', run: () => go('song', { id: s.id }) },
  ]);
}

// ---------------------------------------------------------------- singing a song
// Only what's needed to sing: the karaoke lyrics, the guide vocal, the key. No word cards, no translation.
async function pageSing({ id }) {
  const navAt = S.nav;
  let d;
  try { d = await api('song', { id }); } catch (e) { toast(e.message, 'bad'); return go('karaoke'); }
  if (navAt !== S.nav) return;
  if (isClip(d) || !d.song.audio) return go('song', { id });
  const s = d.song, st = S.boot.settings, ready = !!d.karaoke?.ready;
  d.karaoke_view = ready;  // always karaoke here, without changing the view saved for Study
  S.song = d;
  S.vid = { hide: false, cur: -1, full: false };
  const cover = s.thumb ? media(`/media/covers/${s.thumb}`) : '';
  $('#main').innerHTML = `<div class="page sing" style="max-width:1400px">
    <div class="song-head" style="padding-top:26px;padding-bottom:14px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1"><h1 style="font-size:26px">${esc(s.title)}</h1><div class="artist">${esc(s.artist || '')}</div></div>
      <div class="stack" style="align-items:flex-end;gap:10px"><div id="kara-box">${d.karaoke?.busy ? karaBar(d.karaoke.busy) : ''}</div>
        <button class="btn tonal" id="to-study">${icon('cards', 18)} Study this song</button></div>
    </div>
    <div id="vstage">
      <div class="vbox ${d.video ? '' : 'novideo'}" id="vbox">
        ${d.video ? `<video id="vv" src="${media(d.video)}" preload="auto" muted></video>` : `<div class="sing-bg" style="${cover ? `background-image:url('${cover}')` : ''}"></div>`}
        <div class="vsub kara ${rdg(s.lang, 'ruby') ? '' : 'no-ruby'}" id="vsub" lang="${s.lang}" style="--sub-scale:${st.sub_scale || 1}"></div>
        ${ready ? '' : `<div class="sing-make"><div class="card" style="max-width:440px;text-align:center">
          <h2>Make the karaoke version</h2><p class="muted">Lyricards takes the singer's voice out and keeps the music. It's made once for this song.</p>
          <button class="btn primary" id="sing-make">${icon('mic', 18)} Make it</button></div></div>`}
      </div>
      <div class="vcontrols">
        <button class="icon-btn filled" id="v-pp" ${ready ? '' : 'disabled'}>${icon('play', 26)}</button>
        <button class="icon-btn" id="s-restart" title="From the start">${icon('replay')}</button>
        <span class="time mono muted" id="v-time">0:00 / ${fmtTime(s.duration)}</span>
        <input type="range" id="v-seek" min="0" max="1000" value="0">
        ${guideCtl(d)}${keyCtl(d)}
        <span class="sync-ctl" title="Size of the lyrics (- and +)"><button class="icon-btn" data-subsz="-1" title="Smaller">A−</button><span class="mono" id="subsz-v">${Math.round((st.sub_scale || 1) * 100)}%</span><button class="icon-btn" data-subsz="1" title="Bigger">A+</button></span>
        <span class="vlook-wrap"><button class="icon-btn" id="v-look" title="Lyrics position and background">${icon('sliders')}</button></span>
        ${hasRuby(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ruby') ? 'on' : ''}" id="v-ruby" title="${s.lang === 'zh' ? 'Pinyin' : 'Furigana'}">${rubyGlyph(s.lang)}</button>` : ''}
        <button class="icon-btn ${rdg(s.lang, 'ro') ? 'on' : ''}" id="v-ro" title="Romanization"><span style="font-weight:700;font-size:13px">Aa</span></button>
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
  pp.onclick = () => p.paused ? p.play() : p.pause();
  if ($('#vv')) { $('#vv').onclick = () => pp.click(); $('#vv').ondblclick = e => { e.preventDefault(); videoFull(); }; }
  $('#s-restart').onclick = () => { p.currentTime = 0; S.vid.ka = undefined; singLyrics(true); };
  $('#v-full').onclick = () => videoFull();
  $$('[data-subsz]').forEach(b => b.onclick = () => subSize(+b.dataset.subsz));
  applySubLook(); bindSubDrag(); bindGuide(); bindKey();
  $('#v-look').onclick = e => { e.stopPropagation(); lookPop(); };
  const lang = s.lang;
  if ($('#v-ruby')) $('#v-ruby').onclick = async () => { await setRdg(lang, 'ruby', !rdg(lang, 'ruby')); const on = rdg(lang, 'ruby'); $('#v-ruby').classList.toggle('on', on); $('#vsub').classList.toggle('no-ruby', !on); };
  $('#v-ro').onclick = async () => { await setRdg(lang, 'ro', !rdg(lang, 'ro')); $('#v-ro').classList.toggle('on', rdg(lang, 'ro')); singLyrics(true); };
  const setIcon = () => pp.innerHTML = icon(p.paused ? 'play' : 'pause', 26);
  p.onplay = p.onpause = () => { setIcon(); if (p.paused) savePosition(true); };
  p.ontimeupdate = () => {
    if (S.page !== 'sing') return;
    const dur = p.duration || s.duration || 1;
    if (!seek.matches(':active')) { seek.value = p.currentTime / dur * 1000; fillRange(seek); }
    $('#v-time').textContent = `${fmtTime(p.currentTime)} / ${fmtTime(dur)}`;
    singLyrics();
    savePosition();
  };
  p.onended = null;
  seek.oninput = () => { p.currentTime = seek.value / 1000 * (p.duration || s.duration); };
  setIcon();
  singLyrics(true);
}
// the two staggered karaoke lines; here a click on a word doesn't open its card
function singLyrics(force) {
  if (S.page !== 'sing' || !S.song) return;
  const { a, timed } = karaokeAt(player().currentTime - (S.song.song.sync || 0));
  if (a === S.vid.ka && !force) return;
  S.vid.ka = a;
  drawKaraokeSub(a, timed);
  const box = $('#vsub'); if (box) box.onclick = null;
}
document.addEventListener('keydown', e => {
  if (S.page !== 'sing' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const p = player(), k = e.key.toLowerCase();
  if (e.code === 'Space') { e.preventDefault(); if (!$('#v-pp')?.disabled) p.paused ? p.play() : p.pause(); }
  else if (k === 'f') videoFull();
  else if (e.key === 'Escape' && S.vid.full) videoFull(false);
  else if (e.key === '-' || e.key === '_') subSize(-1);
  else if (e.key === '+' || e.key === '=') subSize(1);
  else if (e.key === 'ArrowLeft') p.currentTime -= 5;
  else if (e.key === 'ArrowRight') p.currentTime += 5;
  else return;
  e.stopImmediatePropagation();
}, true);
