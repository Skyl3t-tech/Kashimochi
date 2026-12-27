// Video clips: the clip maker (pick a source, mark parts, cut). Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ CLIP MAKER
async function pageClipper(params = {}) {
  const navAt = S.nav;
  S.clip = { source: null, clips: [], tab: S.clip?.tab || 'link', inAt: null, ...(params.keep ? S.clip : {}) };
  const recent = await api('recent_sources').catch(() => []);
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><button class="icon-btn" data-goto="library" title="Back" style="align-self:center">${icon('back')}</button>
      <div><h1>Make video clips</h1><div class="sub">Pick a video, mark the parts you want, and each part becomes a clip to study.</div></div></div>
    <div id="clip-body"></div></div>`;
  S.clip.recent = recent;
  params.source ? openSource(params.source) : drawSourcePicker();
}
function drawSourcePicker() {
  const tab = S.clip.tab;
  $('#clip-body').innerHTML = `<div class="card">
    <div class="seg" id="src-tabs">${[['link', 'Link'], ['file', 'File on this PC']].map(([k, l]) => `<button data-t="${k}" class="${tab === k ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div id="src-pane" style="margin-top:18px"></div></div>
    ${S.clip.recent.length ? `<div class="section-title">Recently opened</div><div class="card"><div class="list">${S.clip.recent.map(r => `<div class="list-row click" data-src="${r.id}">
      ${icon({ link: 'link', file: 'folder' }[r.kind] || 'film', 20)}<div style="min-width:0"><div class="ellipsis" style="font-weight:600">${esc(r.title)}</div><div class="faint" style="font-size:13px">${fmtTime(r.duration)}</div></div></div>`).join('')}</div></div>` : ''}`;
  $$('#src-tabs button').forEach(b => b.onclick = () => { S.clip.tab = b.dataset.t; drawSourcePicker(); });
  $$('[data-src]').forEach(r => r.onclick = () => openSource(r.dataset.src));
  const pane = $('#src-pane');
  if (tab === 'link') {
    pane.innerHTML = `<div class="row"><input class="input" id="src-url" placeholder="https://www.youtube.com/watch?v=…"><button class="btn primary" id="src-go">Open</button></div>
      <div class="faint" style="font-size:13px;margin:10px 6px 0">A small preview downloads first so you can pick the parts. Only the parts you keep are downloaded in good quality.</div>`;
    const goLink = async () => { const ref = $('#src-url').value.trim(); if (!ref) return; const r = await call('source_open', { kind: 'link', ref }); openSource(r.id); };
    $('#src-go').onclick = goLink;
    $('#src-url').onkeydown = e => { if (e.key === 'Enter') goLink(); };
    $('#src-url').focus();
  }
  if (tab === 'file') {
    pane.innerHTML = `<div class="row"><button class="btn primary" id="src-pick">${icon('folder', 18)} Choose a video file</button><span class="faint">or paste its full path:</span></div>
      <div class="row" style="margin-top:12px"><input class="input" id="src-path" placeholder="D:\\Videos\\Episode 01.mkv"><button class="btn" id="src-path-go">Open</button></div>
      <div class="faint" style="font-size:13px;margin:10px 6px 0">Subtitle files next to the video (same name, .srt/.ass) and subtitles built into the file are found automatically.</div>`;
    const goFile = async ref => { if (!ref) return; const r = await call('source_open', { kind: 'file', ref }); openSource(r.id); };
    $('#src-pick').onclick = async () => goFile(await api('pick_file'));
    $('#src-path-go').onclick = () => goFile($('#src-path').value.trim());
  }
}

async function openSource(id) {
  S.clip.sourceId = id;
  const src = await api('source', { id });
  S.clip.source = src;
  if (src.status === 'working') {
    $('#clip-body').innerHTML = `<div class="card"><div class="row"><b class="step">${esc(src.step || 'Getting the video ready…')}</b><span class="spacer"></span>
      <span class="live-time muted" data-live="src:${esc(id)}"></span><button class="btn small" id="src-stop">Stop</button></div>
      <div style="margin-top:14px">${src.live && src.live.progress != null ? `<div class="progress"><div style="width:${src.live.progress * 100}%"></div></div>` : '<div class="progress indet"><div></div></div>'}</div></div>`;
    if (src.live) S.live['src:' + id] = src.live;
    $('#src-stop').onclick = async () => { await call('source_cancel', { id }); drawSourcePicker(); };
    tickLive();
    return;
  }
  if (src.status === 'failed') {
    $('#clip-body').innerHTML = `<div class="card"><div class="row"><span class="tag bad">Didn't work</span><span>${esc(src.error)}</span><span class="spacer"></span><button class="btn small" id="src-back">Back</button></div></div>`;
    $('#src-back').onclick = drawSourcePicker;
    return;
  }
  drawClipEditor();
}
S.listeners.source = [m => {
  if (S.page !== 'clipper' || !S.clip || S.clip.sourceId !== m.id) return;
  if (m.status === 'working') {
    S.live['src:' + m.id] = m;
    const st = $('#clip-body .step'); if (st && m.step) st.textContent = m.step;
    const bar = $('#clip-body .progress'); if (bar && m.progress != null) { bar.classList.remove('indet'); bar.firstElementChild.style.width = (m.progress * 100) + '%'; }
    if (!st) openSource(m.id);
  } else { delete S.live['src:' + m.id]; openSource(m.id); }
}];

function clipTime(t) {
  t = Math.max(0, t || 0);
  const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = (t % 60).toFixed(1).padStart(4, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}
function parseClipTime(str) {
  const p = String(str).trim().split(':').map(Number);
  if (p.some(isNaN)) return null;
  return p.reduce((a, x) => a * 60 + x, 0);
}
function drawClipEditor() {
  const src = S.clip.source, st = S.boot.settings;
  const subs = src.subs || [];
  const subOpts = (english) => `<option value="auto">Automatic${english ? ' (English if there is some)' : ' (people-made subtitles if there are some)'}</option>
    ${subs.map((x, i) => `<option value="${i}">${esc(x.label)}${x.lang ? ' · ' + esc(x.lang) : ''}</option>`).join('')}<option value="none">${english ? 'No English' : 'None: write them down from the sound'}</option>`;
  $('#clip-body').innerHTML = `<div class="clip-grid">
    <div class="card" style="padding:16px">
      <div class="row" style="margin-bottom:12px"><b class="ellipsis" style="font-size:17px">${esc(src.title)}</b><span class="spacer"></span><span class="faint">${fmtTime(src.duration)}</span>
        <button class="btn small" id="src-change">Another video</button></div>
      ${src.preview_url ? `<video id="cv" class="clip-video" src="${media(src.preview_url)}" preload="auto" playsinline></video>` :
      `<div class="clip-video empty-video"><div style="text-align:center"><div class="muted" style="max-width:420px;margin:0 auto 14px">${'The window can\'t play this file as it is, so it needs a light preview copy.'} You can also type the times below without a preview.</div>
        <button class="btn primary" id="mk-preview">${icon('film', 18)} Make a preview</button></div></div>`}
      <div class="timeline" id="tl"><div class="tl-marks" id="tl-marks"></div><div class="tl-head" id="tl-head"></div></div>
      <div class="row wrap" style="margin-top:12px">
        <button class="icon-btn filled" id="cv-pp">${icon('play', 26)}</button>
        <button class="icon-btn" id="cv-back5" title="Back 5 s (←)"><b style="font-size:12px">-5</b></button>
        <button class="icon-btn" id="cv-fwd5" title="Forward 5 s (→)"><b style="font-size:12px">+5</b></button>
        <span class="mono muted" id="cv-time">0:00.0</span><span class="spacer"></span>
        <button class="btn tonal" id="mark-in">Start here <span class="kbd">I</span></button>
        <button class="btn tonal" id="mark-out">End here <span class="kbd">O</span></button>
      </div>
      <div class="row" style="margin-top:12px"><div class="field" style="flex:1"><label>Start</label><input class="input" id="in-t" placeholder="0:00.0" value="${S.clip.inAt != null ? clipTime(S.clip.inAt) : ''}"></div>
        <div class="field" style="flex:1"><label>End</label><input class="input" id="out-t" placeholder="0:30.0"></div>
        <div class="field" style="flex:2"><label>Name (optional)</label><input class="input" id="clip-name" placeholder="e.g. Café scene"></div>
        <button class="btn primary" id="add-clip" style="align-self:flex-end">${icon('scissors', 18)} Add clip</button></div>
    </div>
    <div class="side"><div class="card">
      <h2>Clips to make</h2><div class="faint" style="font-size:13px">Short parts work best: up to a few minutes each.</div>
      <div class="list" id="clip-list" style="margin:10px 0"></div>
      <div class="field"><label>Language</label>${langChips(S.clip.lang || 'auto', true, 'cl')}</div>
      <div class="field" style="margin-top:12px"><label>Subtitles in the language</label><select class="input" id="sub-t">${subOpts(false)}</select></div>
      <div class="field" style="margin-top:12px"><label>English line by line</label><select class="input" id="sub-e">${subOpts(true)}</select></div>
      ${(src.audio || []).length > 1 ? `<div class="field" style="margin-top:12px"><label>Sound track</label><select class="input" id="aud">${src.audio.map(a => `<option value="${a.n}">${esc(a.label || a.lang || 'Track ' + (a.n + 1))}</option>`).join('')}</select></div>` : ''}
      <button class="btn primary big" id="make" style="width:100%;margin-top:18px" ${S.clip.clips.length ? '' : 'disabled'}>${icon('film', 20)} Make ${plural(S.clip.clips.length, 'clip')}</button>
      ${subs.length ? '' : '<div class="faint" style="font-size:12.5px;margin-top:10px">No subtitles came with this video: the words will be written down from the sound.</div>'}
    </div></div></div>`;
  hydrate($('#clip-body'));
  bindChips($('#clip-body'), '.cl button', b => S.clip.lang = b.dataset.lang);
  $('#src-change').onclick = () => { S.clip.clips = []; drawSourcePicker(); };
  if ($('#mk-preview')) $('#mk-preview').onclick = async () => { await call('source_proxy', { id: src.id }); openSource(src.id); };
  const v = $('#cv');
  const dur = () => (v && v.duration) || src.duration || 1;
  const drawMarks = () => {
    $('#tl-marks').innerHTML = S.clip.clips.map(c => `<div class="tl-clip" style="left:${c.start / dur() * 100}%;width:${(c.end - c.start) / dur() * 100}%"></div>`).join('') +
      (S.clip.inAt != null ? `<div class="tl-in" style="left:${S.clip.inAt / dur() * 100}%"></div>` : '');
    $('#clip-list').innerHTML = S.clip.clips.length ? S.clip.clips.map((c, i) => `<div class="list-row"><div style="min-width:0;flex:1"><input class="cell-edit" data-name="${i}" value="${esc(c.title)}" placeholder="Clip ${i + 1}">
        <div class="faint mono" style="font-size:12.5px;padding-left:8px">${clipTime(c.start)} – ${clipTime(c.end)} · ${fmtTime(c.end - c.start)}</div></div>
        ${v ? `<button class="icon-btn" data-play="${i}" title="Play this part">${icon('play', 18)}</button>` : ''}<button class="icon-btn" data-del="${i}">${icon('close', 18)}</button></div>`).join('') :
      '<div class="faint" style="padding:10px 4px">None yet. Mark a start and an end, then Add clip.</div>';
    $$('[data-name]').forEach(inp => inp.oninput = () => S.clip.clips[+inp.dataset.name].title = inp.value);
    $$('[data-del]').forEach(b => b.onclick = () => { S.clip.clips.splice(+b.dataset.del, 1); drawMarks(); });
    $$('[data-play]').forEach(b => b.onclick = () => { const c = S.clip.clips[+b.dataset.play]; S.clip.playTo = c.end; v.currentTime = c.start; v.play(); });
    const mk = $('#make'); mk.disabled = !S.clip.clips.length; mk.innerHTML = `${icon('film', 20)} Make ${plural(S.clip.clips.length, 'clip')}`;
  };
  const now = () => v ? v.currentTime : 0;
  $('#mark-in').onclick = () => { S.clip.inAt = now(); $('#in-t').value = clipTime(S.clip.inAt); drawMarks(); };
  $('#mark-out').onclick = () => { $('#out-t').value = clipTime(now()); };
  $('#in-t').onchange = e => { const t = parseClipTime(e.target.value); S.clip.inAt = t; drawMarks(); };
  $('#add-clip').onclick = () => {
    const a = parseClipTime($('#in-t').value), b = parseClipTime($('#out-t').value);
    if (a == null || b == null || !(b > a)) return toast('Set a start and an end after it.');
    if (src.duration && b > src.duration + 1) return toast('The end is after the end of the video.');
    if (b - a > 600) toast('That clip is long (over 10 min). It will work, but short parts are easier to study.');
    S.clip.clips.push({ start: a, end: b, title: $('#clip-name').value.trim() });
    S.clip.clips.sort((x, y) => x.start - y.start);
    S.clip.inAt = null; $('#in-t').value = ''; $('#out-t').value = ''; $('#clip-name').value = '';
    drawMarks();
  };
  $('#make').onclick = async () => {
    const r = await call('make_clips', { source_id: src.id, clips: S.clip.clips, lang: S.clip.lang || 'auto', target_sub: $('#sub-t').value, english_sub: $('#sub-e').value, audio_track: $('#aud') ? +$('#aud').value : 0 });
    toast(`${plural(r.ids.length, 'clip')} on the way. They'll be ready in the library.`);
    S.clip.clips = [];
    S.libFilter = { ...(S.libFilter || { lang: 'all', q: '' }), kind: 'video' };
    go('library');
  };
  // player
  const tl = $('#tl');
  tl.onclick = e => { if (!v) return; const r = tl.getBoundingClientRect(); v.currentTime = (e.clientX - r.left) / r.width * dur(); };
  if (v) {
    const pp = $('#cv-pp');
    pp.onclick = () => v.paused ? v.play() : v.pause();
    v.onplay = v.onpause = () => pp.innerHTML = icon(v.paused ? 'play' : 'pause', 26);
    v.onclick = () => pp.click();
    v.ontimeupdate = () => {
      $('#cv-time').textContent = `${clipTime(v.currentTime)} / ${clipTime(dur())}`;
      $('#tl-head').style.left = (v.currentTime / dur() * 100) + '%';
      if (S.clip.playTo && v.currentTime >= S.clip.playTo) { v.pause(); S.clip.playTo = null; }
    };
    v.onloadedmetadata = drawMarks;
    v.onerror = () => {
      if (src.kind === 'link') return toast('The preview didn\'t load.', 'bad');
      $('#cv').outerHTML = `<div class="clip-video empty-video"><div style="text-align:center"><div class="muted" style="margin-bottom:14px">The window can't play this file as it is.</div><button class="btn primary" id="mk-preview">${icon('film', 18)} Make a preview</button></div></div>`;
      $('#mk-preview').onclick = async () => { await call('source_proxy', { id: src.id }); openSource(src.id); };
    };
    $('#cv-back5').onclick = () => v.currentTime -= 5;
    $('#cv-fwd5').onclick = () => v.currentTime += 5;
  } else { $('#cv-pp').disabled = true; }
  drawMarks();
}
document.addEventListener('keydown', e => {
  if (S.page !== 'clipper' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const v = $('#cv');
  if (e.key === 'i' || e.key === 'I') $('#mark-in')?.click();
  if (e.key === 'o' || e.key === 'O') $('#mark-out')?.click();
  if (!v) return;
  if (e.code === 'Space') { e.preventDefault(); v.paused ? v.play() : v.pause(); }
  if (e.key === 'ArrowLeft') v.currentTime -= e.shiftKey ? 0.2 : 5;
  if (e.key === 'ArrowRight') v.currentTime += e.shiftKey ? 0.2 : 5;
});
