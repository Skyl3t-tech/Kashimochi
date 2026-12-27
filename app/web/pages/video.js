// The video study page, and songs as video or sound only. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ VIDEO STUDY PAGE
function pageVideo(data) {
  const s = data.song, st = S.boot.settings, id = s.id;
  const busy = ['working', 'queued'].includes(s.status);
  if (s.live) S.live[s.id] = s.live;
  S.vid = { autoPause: S.vid?.autoPause ?? !!st.auto_pause, hide: false, tab: S.vid?.tab || 'lines', cur: -1, pausedAt: -1 };
  const isSong = s.kind !== 'video';
  $('#main').innerHTML = `<div class="page" style="max-width:1400px">
    <div class="song-head song-top" style="padding-top:34px;padding-bottom:18px">
      <button class="icon-btn" id="back" title="Back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1">
        <div class="row" style="margin-bottom:8px">
          <button class="chip" id="lang-btn" lang="${s.lang}">${LANG_NAME[s.lang] ? LANG_LABEL[s.lang] : 'Pick the language'}</button>
          ${s.lyrics_source ? `<span class="tag">${esc(s.lyrics_source)}</span>` : ''}
          ${data.lines.length ? trChip(data) : ''}
          ${s.known != null ? `<span class="tag good">${Math.round(s.known * 100)}% of words known</span>` : ''}</div>${langAsk(s)}
        <h1 id="song-title" class="notr" style="font-size:28px">${nmH(s)}</h1>
        <div class="artist notr">${isSong ? nmH(s, 'artist') : esc( (s.source_title && s.source_title !== s.title ? s.source_title : ''))}</div>
      </div>
      <div class="stack" style="align-items:flex-end;gap:10px"><div id="kara-box">${data.karaoke?.busy ? karaBar(data.karaoke.busy) : ''}</div><div class="row">${isSong ? viewSwitch(data.karaoke_view ? 'karaoke' : 'video', data) : ''}<button class="btn tonal" id="lyrics-btn" ${data.lines.length || s.audio ? '' : 'disabled'}>${icon('edit', 18)} ${isSong ? 'Lyrics' : 'Subtitles'}</button><button class="icon-btn" id="song-more" title="More">${icon('more')}</button></div></div>
    </div>
    ${busy ? `<div class="status-bar" id="song-status"><div class="row"><b class="step">${esc(s.step || 'Waiting…')}</b><span class="spacer"></span><span class="live-time muted" data-live="${esc(id)}"></span><button class="btn small" id="cancel">Stop</button></div><div style="margin-top:14px">${progressBar(s)}</div></div>` : ''}
    ${['failed', 'stopped'].includes(s.status) ? `<div class="status-bar"><div class="row"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span>${esc(s.error)}</span><span class="spacer"></span><button class="btn small" id="retry">Try again</button></div></div>` : ''}
    ${isSong && s.no_lyrics ? noLyricsCard(s) + '<div style="height:var(--sp-4)"></div>' : ''}
    ${data.video ? `<div class="video-body">
      <div id="vstage">
        <div class="vbox" id="vbox">
          <video id="vv" ${IOS && isSong ? '' : `src="${media(data.video)}"`} preload="auto" playsinline ${isSong ? 'muted' : ''}></video>
          <div class="vsub ${topOn(s.lang) ? '' : 'no-ruby'}" id="vsub" lang="${s.lang}" style="--sub-scale:${lk('sub_scale') || 1}" title="Drag to move the lyrics"></div>
        </div>
        <div class="vcontrols">
          <button class="icon-btn filled" id="v-pp" title="Play or pause">${icon('play', 26)}</button>
          <button class="icon-btn" id="v-prev" title="Previous line (A)">${icon('prev')}</button>
          <button class="icon-btn" id="v-rep" title="Play this line again (S)">${icon('replay')}</button>
          <button class="icon-btn" id="v-next" title="Next line (D)">${icon('next')}</button>
          <span class="time mono muted" id="v-time">0:00 / ${fmtTime(s.duration)}</span>
          <input type="range" id="v-seek" aria-label="Position in the song" min="0" max="1000" value="0">${abHtml()}
          <button class="chip speed" id="v-speed">1×</button>
          <button class="chip ${S.vid.autoPause ? 'on' : ''}" id="v-auto" title="Pause after each line (P)">${icon('pause', 14)} Each line</button>
          <span class="sync-ctl" title="Size of the lyrics on the video (- and +)"><button class="icon-btn" data-subsz="-1" title="Smaller">A−</button><span class="mono" id="subsz-v">${Math.round((lk('sub_scale') || 1) * 100)}%</span><button class="icon-btn" data-subsz="1" title="Bigger">A+</button></span>
          <span class="guide-ctl" ${data.karaoke_view ? '' : 'hidden'} title="How much of the singer's voice to keep in Karaoke">${icon('mic', 15)}<span class="faint">Guide vocal</span>${IOS ? guideSwitch(st.guide_vocal > 0) : `<input type="range" class="guide-range" aria-label="Guide vocal" min="0" max="100" step="${GUIDE_STEP}" value="${Math.round((st.guide_vocal ?? 0) * 100)}"><span class="mono faint guide-v">${Math.round((st.guide_vocal ?? 0) * 100)}%</span>`}</span>${keyCtl(data)}
          <span class="vlook-wrap"><button class="icon-btn" id="v-look" title="Lyrics position and background">${icon('subtitles')}</button></span>
          <button class="icon-btn" id="v-hide" title="Hide the subtitles until you reveal them (H)">${icon('eyeoff')}</button>
          <button class="icon-btn ${lk('show_translation') && data.translation ? 'on' : ''}" id="v-tr" title="${data.translation ? 'Show the translation (T)' : 'No translation for this song yet'}" ${data.translation ? '' : 'disabled'}>${icon('translate')}</button>
          ${hasRuby(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ruby') ? 'on' : ''}" id="v-ruby" title="${s.lang === 'zh' ? 'Pinyin' : 'Furigana'}">${rubyGlyph(s.lang)}</button>` : ''}
          ${hasRo(s.lang) ? `<button class="icon-btn ${rdg(s.lang, 'ro') ? 'on' : ''}" id="v-ro" title="${s.lang === 'ko' ? 'Romanization' : 'Rōmaji'}"><span style="font-weight:700;font-size:13px">Aa</span></button>` : ''}
          <button class="icon-btn" id="v-shadow" title="Shadowing: say the line after it (R)">${icon('mic')}</button>
          <button class="icon-btn" id="v-full" title="Full screen (F)">${icon('expand')}</button>
          ${syncCtl()}
        </div>
      </div>
      <div class="side" style="top:18px"><div class="card" style="padding:18px">
        <div class="seg" id="vtabs"><button data-t="lines" class="${S.vid.tab === 'lines' ? 'on' : ''}">Lines</button><button data-t="words" class="${S.vid.tab === 'words' ? 'on' : ''}">Stand-out words</button></div>
        <div id="vpane" style="margin-top:12px;min-height:0;display:flex;flex-direction:column;flex:1"></div>
      </div></div>
    </div>` : ''}
  </div>`;
  $('#back').onclick = () => go(S.prevPage && S.prevPage !== 'song' ? S.prevPage : 'library');
  $('#lang-btn').onclick = e => menu(e.currentTarget, S.boot.languages.map(l => ({ label: `${l.native} — ${l.name}`, run: async () => { await call('set_language', { id, lang: l.code }); pageSong({ id }); } })));
  $('#lyrics-btn').onclick = () => lyricsSheet(); bindLangAsk(s);  // (the language question shows in Video too)
  $('#song-more').onclick = e => studySongMenu(e.currentTarget, s, 'page');  // the same menu as its card (parts/song-menu.js)
  bindTrChip(data);
  bindViewSwitch(id); bindKara();
  if ($('#cancel')) $('#cancel').onclick = async () => { $('#cancel').disabled = true; await call('cancel', { id }); pageSong({ id }); };
  if ($('#retry')) $('#retry').onclick = () => { call('retry_song', { id }); setTimeout(() => pageSong({ id }), 300); };
  bindNoLyrics(s);
  if (!data.video) return;
  data.wordMap = Object.fromEntries(data.words.map(w => [w.lemma, w]));
  setupVideo(data);
  drawVideoPane();
  $$('#vtabs button').forEach(b => b.onclick = () => { S.vid.tab = b.dataset.t; $$('#vtabs button').forEach(x => x.classList.toggle('on', x === b)); drawVideoPane(); });
}
function drawVideoPane() {
  const d = S.song, pane = $('#vpane');
  if (!pane) return;
  if (S.vid.tab === 'words') {
    pane.innerHTML = '<div id="words-card" style="display:flex;flex-direction:column;min-height:0"></div>';
    drawWords();
    return;
  }
  const showTr = lk('show_translation');
  pane.innerHTML = `<div class="vlines ${topOn(d.song.lang) ? '' : 'no-ruby'}" id="vlines" lang="${d.song.lang}">${d.lines.map(l => `<div class="vline" data-idx="${l.idx}" data-start="${l.start ?? ''}" data-end="${l.end ?? ''}">
      <span class="vt mono">${fmtTime(l.start)}</span>
      <div style="flex:1;min-width:0"><div class="vtext">${segsHtml(l, d.song.lang)}</div>${roLineOn(d.song.lang) ? `<div class="vro">${esc(roLine(l, d.song.lang))}</div>` : ''}${showTr && l.tr ? `<div class="vtr">${esc(l.tr)}</div>` : ''}${showTr && l.tr2 ? `<div class="vtr tr2">${esc(l.tr2)}</div>` : ''}</div>
      <button class="icon-btn vadd" data-add="${l.idx}" title="Make a sentence card">${icon('plus', 18)}</button></div>`).join('')}</div>
    <div class="faint" style="font-size:12.5px;padding-top:10px">Click a line to play it, a word to look it up, + to make a sentence card.</div>`;
  $$('.vline', pane).forEach(el => {
    el.onclick = e => {
      const w = e.target.closest('.seg-w');
      if (w) { e.stopPropagation(); songClock().pause(); return wordSheet(JSON.parse(w.dataset.ks), +el.dataset.idx, JSON.parse(w.dataset.rs || '[]')); }
      if (e.target.closest('[data-add]')) return;
      playLine(+el.dataset.idx);
    };
  });
  $$('[data-add]', pane).forEach(b => b.onclick = () => sentenceCardSheet(+b.dataset.add));
  highlightVideoLine(true);
}
function lineAt(t) {
  const lines = S.song.lines;
  let cur = -1;
  for (const l of lines) { if (l.start != null && l.start <= t + 0.05) cur = l.idx; }
  const l = lines.find(x => x.idx === cur);
  if (l && t > l.end + 0.6) return { idx: cur, inside: false };
  return { idx: cur, inside: !!l };
}
function drawVideoSub(idx) {
  const box = $('#vsub'); if (!box) return;
  const l = S.song.lines.find(x => x.idx === idx);
  if (!l) { box.innerHTML = ''; return; }
  const hidden = S.vid.hide && !S.vid.revealed?.has(idx);
  box.innerHTML = hidden ? `<span class="vsub-hidden">${icon('eyeoff', 18)} Press H or click to show</span>` :
    `<div class="vsub-line">${segsHtml(l, S.song.song.lang)}</div>${roLineOn(S.song.song.lang) ? `<div class="vsub-ro">${esc(roLine(l, S.song.song.lang))}</div>` : ''}${lk('show_translation') && l.tr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}${lk('show_translation') && l.tr2 ? `<div class="vsub-tr tr2">${esc(l.tr2)}</div>` : ''}`;
  box.onclick = e => {
    if (hidden) { (S.vid.revealed ||= new Set()).add(idx); drawVideoSub(idx); return; }
    const w = e.target.closest('.seg-w');
    if (w) { songClock().pause(); wordSheet(JSON.parse(w.dataset.ks), idx, JSON.parse(w.dataset.rs || '[]')); }
  };
}
// karaoke-style on-screen lyrics: two lines, the upper one on the left and the lower one on the right;
// while one is sung the other already shows what comes next, and each swaps once it has been sung
function karaokeAt(t) {
  const timed = S.song.lines.filter(l => l.start != null);
  let i = -1;
  timed.forEach((l, k) => { if (l.start <= t + 0.05) i = k; });
  const a = i < 0 ? 0 : (t <= timed[i].end + 0.3 || i === timed.length - 1 ? i : i + 1);
  return { a, timed };
}
function drawKaraokeSub(a, timed) {
  const box = $('#vsub'); if (!box) return;
  box.classList.add('kara');
  const lang = S.song.song.lang;
  const hidden = S.vid.hide && !S.vid.revealed?.has(-2);
  if (hidden) { box.innerHTML = `<span class="vsub-hidden">${icon('eyeoff', 18)} Press H or click to show</span>`; }
  else {
    const st = S.boot.settings, sing = S.page === 'sing';
    const words = true, showTr = sing ? lk('sing_tr') : lk('show_translation');
    const slot = p => {
      const l = timed[p]; if (!l) return '';
      return `${words ? `<div class="vsub-line" data-idx="${l.idx}">${segsHtml(l, lang)}</div>` : ''}${roLineOn(lang) ? `<div class="vsub-ro">${esc(roLine(l, lang))}</div>` : ''}${showTr && l.tr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}${showTr && l.tr2 ? `<div class="vsub-tr tr2">${esc(l.tr2)}</div>` : ''}`;
    };
    const top = a % 2 === 0 ? a : a + 1, bottom = a % 2 === 0 ? a + 1 : a; // even lines above, odd lines below
    box.innerHTML = `<div class="kara-row top ${top === a ? 'cur' : ''}">${slot(top)}</div><div class="kara-row bottom ${bottom === a ? 'cur' : ''}">${slot(bottom)}</div>`;
  }
  box.onclick = e => {
    if (hidden) { (S.vid.revealed ||= new Set()).add(-2); drawKaraokeSub(a, timed); return; }
    const w = e.target.closest('.seg-w'), line = e.target.closest('.vsub-line');
    if (w && line) { songClock().pause(); wordSheet(JSON.parse(w.dataset.ks), +line.dataset.idx, JSON.parse(w.dataset.rs || '[]')); }
  };
}
function highlightVideoLine(force) {
  if (S.page === 'sing') return singLyrics(force);
  if (!$('#vv')) return;
  const v = songClock();
  const { idx, inside } = lineAt(v.currentTime);
  const shown = inside ? idx : -1;
  if (S.song?.karaoke_view) {
    const { a, timed } = karaokeAt(v.currentTime);
    if (a !== S.vid.ka || force) { S.vid.ka = a; drawKaraokeSub(a, timed); }
  } else if (shown !== S.vid.shown || force) { $('#vsub')?.classList.remove('kara'); S.vid.shown = shown; drawVideoSub(shown); }
  if (idx !== S.vid.cur || force) {
    S.vid.cur = idx;
    $$('#vlines .vline').forEach(el => el.classList.toggle('now', +el.dataset.idx === idx));
    const el = $(`#vlines .vline[data-idx="${idx}"]`);
    if (el && !v.paused) isPhone() ? followLine(el, el.closest('.vlines')) : lineInView(el, 'nearest');
  }
}
function playLine(idx) {
  const v = $('#vv') && songClock(), l = S.song.lines.find(x => x.idx === idx);
  if (!v || !l || l.start == null) return;
  S.vid.stopAt = S.vid.autoPause ? l.end + 0.15 : null;
  v.currentTime = Math.max(0, l.start - 0.05);
  v.play();
}
// The lyrics follow the song: every new line glides to the middle of its list (V, 23 Dec: on a phone the list stayed
// still, then jumped a whole page). Your own scrolling wins: it waits 4 s after your finger or the wheel.
let followOff = 0;
for (const t of ['touchmove', 'wheel']) document.addEventListener(t, () => { followOff = performance.now(); }, { passive: true });
function followLine(el, box) {
  if (!box || performance.now() - followOff < 4000) return;
  const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
  const top = Math.max(0, Math.min(box.scrollHeight - box.clientHeight, box.scrollTop + a.top - b.top - (box.clientHeight - a.height) / 2));
  if (Math.abs(top - box.scrollTop) > 1) glideTo(box, top);
}
// The browser's own smooth scroll takes 0.1 s for a line's height, which looked like a jerk at each line (V, 23 Dec):
// this one takes half a second, slow at both ends. A new line turns it towards the new place; your finger stops it.
const GLIDE_MS = 600;
let glide = null;
function glideTo(box, top) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return box.scrollTo({ top, behavior: 'instant' });
  const g = glide = { from: box.scrollTop, t0: null, off: followOff };
  requestAnimationFrame(function step(now) {
    if (glide !== g || followOff !== g.off || !box.isConnected) return;
    g.t0 ??= now;
    const x = Math.min(1, (now - g.t0) / GLIDE_MS), e = (1 - Math.cos(Math.PI * x)) / 2;
    box.scrollTo({ top: g.from + (top - g.from) * e, behavior: 'instant' });  // (#main scrolls smoothly by its style)
    if (x < 1) requestAnimationFrame(step); else glide = null;
  });
}
// a line brought into view in the list of lines; on a phone only the list moves, the page stays on the player
function lineInView(el, block) {
  if (!el) return;
  const box = el.closest('.vlines');
  if (!isPhone() || !box) return el.scrollIntoView({ block, behavior: 'smooth' });
  const top = el.offsetTop - box.offsetTop, want = block === 'center' ? top - box.clientHeight / 2 + el.clientHeight / 2 : null;
  if (want != null) box.scrollTo({ top: want, behavior: 'smooth' });
  else if (top < box.scrollTop || top + el.clientHeight > box.scrollTop + box.clientHeight) box.scrollTo({ top: top - 8, behavior: 'smooth' });
}
function setupVideo(d) {
  // a song's clock is its sound (#player), its video follows; a clip plays from its own video
  iosAdopt();  // an iPhone: the page's video plays the song, with its sound (parts/media-mix.js)
  const vv = $('#vv'), v = isClip(d) ? vv : player(), seek = $('#v-seek'), pp = $('#v-pp');
  const scroll = () => { highlightVideoLine(true); lineInView($('#vlines .vline.now'), 'center'); };
  if (isClip(d)) { player().pause(); vv.playbackRate = 1; resumeAt(vv, d, scroll); }
  else if (!loadSong(d, scroll)) { if (vv !== player()) vv.currentTime = Math.max(0, videoAt(player().currentTime || 0)); setTimeout(scroll, 60); }
  pp.onclick = () => v.paused ? v.play() : v.pause();
  vv.onclick = () => pp.click();
  $('#v-full').onclick = () => videoFull();
  $$('[data-subsz]').forEach(b => b.onclick = () => subSize(+b.dataset.subsz));
  applySubLook(); bindSubDrag(); bindGuide(); bindKey();
  $('#v-look').onclick = e => { e.stopPropagation(); lookPop(); };
  vv.ondblclick = e => { e.preventDefault(); videoFull(); };
  v.onplay = v.onpause = () => { pp.innerHTML = icon(v.paused ? 'play' : 'pause', 26); if (v.paused) savePosition(true); };
  v.ontimeupdate = () => {
    const dur = v.duration || d.song.duration || 1;
    if (!seek.matches(':active')) { seek.value = v.currentTime / dur * 1000; fillRange(seek); }
    $('#v-time').textContent = `${fmtTime(v.currentTime)} / ${fmtTime(dur)}`;
    if (S.vid.stopAt != null && v.currentTime >= S.vid.stopAt) { v.pause(); S.vid.stopAt = null; }
    else if (S.vid.autoPause && !v.paused && S.vid.stopAt == null) {
      // pause at the end of the line being played
      const l = d.lines.find(x => x.start != null && x.start <= v.currentTime && v.currentTime < x.end);
      if (l && S.vid.pausedAt !== l.idx) S.vid.stopAt = l.end + 0.15, S.vid.pausedAt = l.idx;
    }
    highlightVideoLine();
    savePosition();
  };
  seek.oninput = () => { v.currentTime = seek.value / 1000 * (v.duration || d.song.duration); S.vid.stopAt = null; };
  abBind($('#ab'), seek, d.song.id, v);
  const speeds = [1, 0.85, 0.7];
  $('#v-speed').textContent = v.playbackRate + '×';
  $('#v-speed').onclick = () => { const i = (speeds.indexOf(v.playbackRate) + 1) % speeds.length; v.playbackRate = speeds[i]; $('#v-speed').textContent = speeds[i] + '×'; };
  const step = dir => {
    const { idx } = lineAt(v.currentTime);
    const pos = d.lines.findIndex(x => x.idx === idx);
    const target = d.lines[Math.max(0, Math.min(d.lines.length - 1, (pos < 0 ? 0 : pos) + dir))];
    if (target) playLine(target.idx);
  };
  $('#v-prev').onclick = () => step(-1);
  $('#v-next').onclick = () => step(1);
  $('#v-rep').onclick = () => { const { idx } = lineAt(v.currentTime); playLine(idx >= 0 ? idx : d.lines[0]?.idx); };
  $('#v-auto').onclick = async () => { S.vid.autoPause = !S.vid.autoPause; $('#v-auto').classList.toggle('on', S.vid.autoPause); S.vid.stopAt = null; S.vid.pausedAt = -1; S.boot.settings = await api('settings_update', { values: { auto_pause: S.vid.autoPause } }); };
  $('#v-hide').onclick = () => { S.vid.hide = !S.vid.hide; S.vid.revealed = new Set(); $('#v-hide').classList.toggle('on', S.vid.hide); highlightVideoLine(true); };
  $('#v-tr').onclick = async () => {
    if (!d.translation) return;  // (none yet: the button stays off)
    S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: !lk('show_translation') }) }); $('#v-tr').classList.toggle('on', !!lk('show_translation')); drawVideoPane(); highlightVideoLine(true); };
  const lang = d.song.lang;
  if ($('#v-ruby')) $('#v-ruby').onclick = async () => { await setRdg(lang, 'ruby', !rdg(lang, 'ruby')); $('#v-ruby').classList.toggle('on', rdg(lang, 'ruby')); applySubLook(); drawVideoPane(); S.vid.ka = undefined; S.vid.shown = undefined; highlightVideoLine(true); };
  bindSync();
  if ($('#v-ro')) $('#v-ro').onclick = async () => { await setRdg(lang, 'ro', !rdg(lang, 'ro')); $('#v-ro').classList.toggle('on', rdg(lang, 'ro')); applySubLook(); drawVideoPane(); S.vid.ka = undefined; S.vid.shown = undefined; highlightVideoLine(true); };
  $('#v-shadow').onclick = shadowLine;
  highlightVideoLine(true);
}
document.addEventListener('keydown', e => {
  if (S.page !== 'song' || !$('#vv') || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const v = songClock(), k = e.key.toLowerCase();
  if (e.code === 'Space') { e.preventDefault(); v.paused ? v.play() : v.pause(); }
  else if (k === 'a') $('#v-prev').click();
  else if (k === 'd') $('#v-next').click();
  else if (k === 's') $('#v-rep').click();
  else if (k === 'p') $('#v-auto').click();
  else if (k === 'h') { if (S.vid.hide && S.vid.shown >= 0 && !S.vid.revealed?.has(S.vid.shown)) { S.vid.revealed.add(S.vid.shown); drawVideoSub(S.vid.shown); } else $('#v-hide').click(); }
  else if (k === 't') $('#v-tr').click();
  else if (k === 'r') shadowLine();
  else if (k === 'f') videoFull();
  else if (e.key === '-' || e.key === '_') subSize(-1);
  else if (e.key === '+' || e.key === '=') subSize(1);
  else if (e.key === 'Escape' && S.vid.full) videoFull(false);
  else if (e.key === 'ArrowLeft') v.currentTime -= 3;
  else if (e.key === 'ArrowRight') v.currentTime += 3;
  else return;
  e.stopImmediatePropagation();
}, true);

// shadowing: hear the line, say it, hear both
async function shadowLine() {
  const v = $('#vv') && songClock(); if (!v) return;
  let { idx } = lineAt(v.currentTime);
  const l = S.song.lines.find(x => x.idx === idx) || S.song.lines[0];
  if (!l) return;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch (e) { return noMic(); }
  const len = Math.max(1.2, l.end - l.start + 0.8);
  const sh = sheet(`<h2>Shadowing</h2><div class="hint" lang="${S.song.song.lang}" style="font-size:20px">${esc(l.text)}</div>
    <div class="row" style="margin-top:18px"><b id="sh-step">Listen…</b><span class="spacer"></span></div>
    <div class="progress" style="margin-top:12px"><div id="sh-bar" style="width:0"></div></div>
    <div class="actions"><button class="btn" id="sh-again" disabled>Again</button><button class="btn primary" data-close>Done</button></div>`,
    { onClose: () => { stream.getTracks().forEach(t => t.stop()); v.pause(); } });
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const playOriginal = () => new Promise(res => { S.vid.stopAt = l.end + 0.1; v.currentTime = l.start; v.play(); const t = setInterval(() => { if (v.paused) { clearInterval(t); res(); } }, 100); });
  const run = async () => {
    $('#sh-again', sh.el).disabled = true;
    $('#sh-step', sh.el).textContent = 'Listen…'; await playOriginal();
    $('#sh-step', sh.el).innerHTML = `<span style="color:var(--bad)">●</span> Your turn: say it now`;
    const rec = new MediaRecorder(stream), chunks = [];
    rec.ondataavailable = e => chunks.push(e.data);
    rec.start();
    const t0 = Date.now(); const bar = setInterval(() => $('#sh-bar', sh.el).style.width = Math.min(100, (Date.now() - t0) / (len * 10)) + '%', 50);
    await wait(len * 1000); rec.stop(); clearInterval(bar);
    await new Promise(r => rec.onstop = r);
    const mine = new Audio(URL.createObjectURL(new Blob(chunks, { type: rec.mimeType })));
    $('#sh-step', sh.el).textContent = 'The original…'; await playOriginal();
    $('#sh-step', sh.el).textContent = 'You…'; await new Promise(r => { mine.onended = r; mine.play(); });
    $('#sh-step', sh.el).textContent = 'How close was it?';
    $('#sh-again', sh.el).disabled = false;
  };
  $('#sh-again', sh.el).onclick = run;
  run();
}

async function sentenceCardSheet(idx) {
  const d = S.song, l = d.lines.find(x => x.idx === idx), lang = d.song.lang;
  const decks = (await api('decks')).filter(x => x.lang === lang);
  const sh = sheet(`<h2>Sentence card</h2><p class="muted">You'll get the line to read, and a still from the scene with its sound to recall what was said.</p>
    <div class="hint" lang="${lang}" style="font-size:20px;margin-top:14px">${esc(l.text)}</div>
    <div class="field" style="margin-top:14px"><label>Meaning</label><input class="input" id="sc-m" value="${esc(l.tr || '')}" placeholder="What it means (optional)"></div>
    <div class="field" style="margin-top:12px"><label>Deck</label><select class="input" id="sc-d">${decks.map(x => `<option class="notr" value="${x.id}">${esc(x.name)}</option>`).join('')}<option value="">A new deck: ${esc(LANG_NAME[lang] || '')} lyrics</option></select></div>
    <div class="actions"><button class="btn" data-close>Cancel</button><button class="btn primary" id="sc-ok">${icon('plus', 18)} Add</button></div>`);
  const last = (S.boot.settings.last_deck || {})[lang];
  if (decks.some(x => x.id === last)) $('#sc-d', sh.el).value = String(last);
  $('#sc-ok', sh.el).onclick = async () => {
    const deck = $('#sc-d', sh.el).value;
    const r = await call('add_cards', { song_id: d.song.id, items: [{ sentence: true, line_idx: idx, meaning: $('#sc-m', sh.el).value }], deck_id: deck ? +deck : null });
    S.boot.settings.last_deck = { ...(S.boot.settings.last_deck || {}), [lang]: r.deck_id };
    sh.close();
    toast(r.added ? 'Sentence card added.' : 'That line is already a card in this deck.', '', r.added ? { label: 'Review now', run: () => go('review') } : null);
    refreshBadge();
  };
}

// ---------------------------------------------------------------- songs: video or sound only
function viewSwitch(current, data) {
  const s = data?.song || {};
  const opts = [...(s.video ? [['video', 'film', 'Video']] : []), ['audio', 'music', 'Audio'], ['karaoke', 'mic', 'Karaoke']];
  return `<div class="seg" id="view-sw">${opts.map(([v, ic, l]) => `<button data-v="${v}" class="${current === v ? 'on' : ''}" ${v === 'karaoke' ? 'title="The song without the singer, with the lyrics lighting up"' : ''}>${icon(ic, 15)} ${l}</button>`).join('')}</div>`;
}
// Video / Audio / Karaoke: the song keeps playing; only the voice's volume and, when needed, the layout change
function bindViewSwitch(id) {
  $$('#view-sw button').forEach(b => b.onclick = () => {
    if (b.classList.contains('on')) return;
    const view = b.dataset.v, d = S.song;
    if (view === 'karaoke' && !d?.karaoke?.ready) return karaokeSheet(id);
    api('set_view', { id, view });
    d.song.view = view; d.karaoke_view = view === 'karaoke';
    applyMix(); if ((view === 'video' || view === 'karaoke') === !!$('#vv') || !d.video) loadSong(d);
    $$('#view-sw button').forEach(x => x.classList.toggle('on', x === b));
    $$('.guide-ctl, .key-ctl, .kara-ctl-row').forEach(x => x.hidden = !d.karaoke_view);
    const wantVideo = !!d.video && (view === 'video' || view === 'karaoke');
    if (wantVideo !== !!$('#vv')) return pageSong({ id, preload: d });
    if ($('#vv')) {  // same video page: karaoke lyrics on or off
      S.vid.ka = S.vid.shown = undefined; highlightVideoLine(true);
    } else { drawLyrics(); highlightNow(true); }
  });
}
S.listeners.song = [m => {
  if (m.status === 'video-ready') { toast(m.message ? `${tr('The video is ready.')} ${tr(m.message)}` : 'The video is ready.'); if (S.page === 'song' && S.params.id === m.id) pageSong({ id: m.id }); if (S.page === 'sing' && S.params.id === m.id) pageSing({ id: m.id }); }
  if (m.status === 'video-failed') toast(m.message ? tr(m.message) : 'Couldn\'t download the video for this song.', 'bad');
}];

// full screen: the video fills the window (and the window fills the screen), with the subtitles and every
// control still there; the controls fade while playing and come back when the mouse moves
function videoFull(on = !S.vid?.full) {
  const st = $('#vstage');
  if (!st && on) return;
  S.vid.full = on;
  st?.classList.toggle('vfull', on);
  document.body.classList.toggle('vfull-on', on);
  if ($('#v-full')) { $('#v-full').innerHTML = icon(on ? 'shrink' : 'expand'); $('#v-full').title = on ? tr('Leave full screen (F or Esc)') : tr('Full screen (F)'); }
  if (REMOTE) {  // a phone's browser: its own full screen hides the address bar (not on iPhones: Safari only does it for a bare video)
    if (on && !document.fullscreenElement) document.documentElement.requestFullscreen?.({ navigationUI: 'hide' })?.catch(() => { });
    if (!on && document.fullscreenElement) document.exitFullscreen?.().catch(() => { });
  } else api('window_fullscreen', { on }).catch(() => {});
  clearTimeout(S.vid.idleT);
  const wake = () => {
    st?.classList.remove('idle');
    clearTimeout(S.vid.idleT);
    S.vid.idleT = setTimeout(() => { if (S.vid.full && !songClock()?.paused && !st.querySelector('.vcontrols:hover')) st.classList.add('idle'); }, 2500);
  };
  if (on) { st.onmousemove = st.onpointerdown = wake; wake(); } else if (st) { st.onmousemove = st.onpointerdown = null; st.classList.remove('idle'); }  // a tap shows the controls again
  setTimeout(() => highlightVideoLine(true), 50);
}

// size of the lyrics over the video, in steps of 10 %, remembered for every video
function subSize(dir) {
  const val = Math.round(Math.max(0.5, Math.min(2, (lk('sub_scale') || 1) + dir * 0.1)) * 10) / 10;
  $('#subsz-v') && ($('#subsz-v').textContent = Math.round(val * 100) + '%');
  saveSubLook({ sub_scale: val });
  if ($('.vlook-pop.look')) lookPop(true);
}

// the phone's own full screen left with its back gesture: the page's full screen too
document.addEventListener('fullscreenchange', () => { if (REMOTE && !document.fullscreenElement && S.vid?.full) videoFull(false); });
