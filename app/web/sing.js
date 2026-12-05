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
      <div class="foot"><span class="k-state">${karaState(s)}</span><span class="spacer"></span><span class="faint mono">${fmtTime(s.duration)}</span></div>
    </div></div>`;
}
// the card's karaoke state: ready, being made (with its progress), or a button that makes it
function karaState(s, m) {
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
    await call('make_karaoke', { id });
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
      t.onclick = e => { if (e.target.closest('[data-make]')) { e.stopPropagation(); return startKaraoke(s.id); } if (e.target.closest('[data-more]')) { e.stopPropagation(); return karaTileMenu(e.target.closest('[data-more]'), s); } go('sing', { id: s.id }); };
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
        <div class="sing-title" id="s-title" hidden><div class="t">${esc(s.title)}</div><div class="a">${esc(s.artist || '')}</div></div>
        <div class="sing-count" id="s-count" hidden><span></span><span></span><span></span></div>
        <div class="sing-break" id="s-break" hidden><span class="faint">${icon('music', 16)}</span><div class="bar"><i></i></div><span class="mono" id="s-break-t"></span></div>
        <button class="btn tonal sing-skip" id="s-skip" hidden></button>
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
// ---------- intro and breaks ----------
// The title card shows at the start; when there's a gap of music before the next line, a bar shows how long is
// left, the next line already shows, three dots count down its last 3 seconds, and a long gap can be skipped.
const SING_GAP = 5, SING_SKIP = 10;
function singGaps() {
  const timed = S.song.lines.filter(l => l.start != null).sort((x, y) => x.start - y.start);
  const gaps = [];
  let prev = 0;
  timed.forEach((l, i) => { if (l.start - prev >= SING_GAP) gaps.push({ from: prev, to: l.start, intro: i === 0 }); prev = Math.max(prev, l.end ?? l.start); });
  return { gaps, first: timed[0]?.start ?? 0 };
}
function singLoop() {
  requestAnimationFrame(singLoop);
  if (S.page !== 'sing' || !S.song?.lines || !$('#s-count')) return;
  const sg = S.sing ||= {};
  if (sg.song !== S.song.song.id) Object.assign(sg, { song: S.song.song.id }, singGaps());
  const p = player(), t = p.currentTime - (S.song.song.sync || 0);
  const gap = sg.gaps.find(g => t >= g.from - 0.05 && t < g.to);
  // title card: the first seconds, gone before the singing starts
  const titleOn = t < Math.min(8, Math.max(2.5, sg.first - 3)) && (p.currentTime > 0 || p.paused);
  $('#s-title').hidden = !titleOn;
  // the last 3 seconds before a line that comes after a gap: ● ● ●, one goes out each second
  const left = gap ? gap.to - t : 0;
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
  else if (e.key === 'ArrowLeft') p.currentTime -= 5;
  else if (e.key === 'ArrowRight') p.currentTime += 5;
  else return;
  e.stopImmediatePropagation();
}, true);
