// Video clips: the clip maker (pick a source, mark parts, cut) and the video study page.

// ================================================================ CLIP MAKER
async function pageClipper(params = {}) {
  const navAt = S.nav;
  S.clip = { source: null, clips: [], tab: S.clip?.tab || 'link', inAt: null, ...(params.keep ? S.clip : {}) };
  const recent = await api('recent_sources').catch(() => []);
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page">
    <div class="hero"><button class="icon-btn" onclick="go('library')" style="align-self:center">${icon('back')}</button>
      <div><h1>Make video clips</h1><div class="sub">Pick a video, mark the parts you want, and each part becomes a clip to study.</div></div></div>
    <div id="clip-body"></div></div>`;
  S.clip.recent = recent;
  params.source ? openSource(params.source) : drawSourcePicker();
}
function drawSourcePicker() {
  const tab = S.clip.tab;
  $('#clip-body').innerHTML = `<div class="card">
    <div class="seg" id="src-tabs">${[['link', 'Link'], ['file', 'File on this PC'], ['jellyfin', 'Jellyfin']].map(([k, l]) => `<button data-t="${k}" class="${tab === k ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div id="src-pane" style="margin-top:18px"></div></div>
    ${S.clip.recent.length ? `<div class="section-title">Recently opened</div><div class="card"><div class="list">${S.clip.recent.map(r => `<div class="list-row click" data-src="${r.id}">
      ${icon({ link: 'link', file: 'folder', jellyfin: 'film' }[r.kind] || 'film', 20)}<div style="min-width:0"><div class="ellipsis" style="font-weight:600">${esc(r.title)}</div><div class="faint" style="font-size:13px">${fmtTime(r.duration)}</div></div></div>`).join('')}</div></div>` : ''}`;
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
    pane.innerHTML = `<div class="row"><button class="btn primary" id="src-pick">${icon('folder', 18)} Choose a video file…</button><span class="faint">or paste its full path:</span></div>
      <div class="row" style="margin-top:12px"><input class="input" id="src-path" placeholder="D:\\Videos\\Episode 01.mkv"><button class="btn" id="src-path-go">Open</button></div>
      <div class="faint" style="font-size:13px;margin:10px 6px 0">Subtitle files next to the video (same name, .srt/.ass) and subtitles built into the file are found automatically.</div>`;
    const goFile = async ref => { if (!ref) return; const r = await call('source_open', { kind: 'file', ref }); openSource(r.id); };
    $('#src-pick').onclick = async () => goFile(await api('pick_file'));
    $('#src-path-go').onclick = () => goFile($('#src-path').value.trim());
  }
  if (tab === 'jellyfin') drawJellyfin(pane);
}
async function drawJellyfin(pane, parent = null, parentName = '') {
  const st = S.boot.settings;
  if (!st.jellyfin_url || !st.jellyfin_key) {
    pane.innerHTML = `<div class="hint">Connect your Jellyfin server in <b>Settings → Video → Jellyfin</b> (its address and an API key from Jellyfin's Dashboard → API Keys).</div>
      <div style="margin-top:12px"><button class="btn tonal" onclick="go('settings')">Open Settings</button></div>`;
    return;
  }
  pane.innerHTML = `<div class="row">${parent ? `<button class="icon-btn" id="jf-up">${icon('back')}</button><b>${esc(parentName)}</b><span class="spacer"></span>` : `<input class="input" id="jf-q" placeholder="Search your Jellyfin library" value="${esc(S.clip.jfq || '')}">`}</div>
    <div id="jf-list" style="margin-top:14px"><div class="faint">Loading…</div></div>`;
  const list = async () => {
    try {
      const items = await api('jellyfin_browse', { term: S.clip.jfq || '', parent });
      $('#jf-list').innerHTML = items.length ? `<div class="jf-grid">${items.map((it, i) => `<div class="jf-item" data-i="${i}">
        <div class="jf-img" style="background-image:url('${esc(it.image)}')"></div>
        <div class="ellipsis" style="font-weight:600;font-size:13.5px">${esc(it.name)}</div>
        <div class="faint ellipsis" style="font-size:12px">${esc(it.type === 'Episode' ? it.series : it.type === 'Series' ? 'Series' : (it.year || ''))}${it.duration ? ' · ' + fmtTime(it.duration) : ''}</div></div>`).join('')}</div>` :
        '<div class="faint">Nothing found.</div>';
      $$('.jf-item').forEach(el => el.onclick = async () => {
        const it = items[+el.dataset.i];
        if (it.type === 'Series') return drawJellyfin(pane, it.id, it.name);
        const r = await call('source_open', { kind: 'jellyfin', ref: it.id });
        openSource(r.id);
      });
    } catch (e) { $('#jf-list').innerHTML = `<div class="hint">${esc(e.message)}</div>`; }
  };
  if ($('#jf-up')) $('#jf-up').onclick = () => drawJellyfin(pane);
  if ($('#jf-q')) { let t; $('#jf-q').oninput = e => { S.clip.jfq = e.target.value; clearTimeout(t); t = setTimeout(list, 350); }; }
  list();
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
      ${src.preview_url ? `<video id="cv" class="clip-video" src="${media(src.preview_url)}" preload="auto"></video>` :
      `<div class="clip-video empty-video"><div style="text-align:center"><div class="muted" style="max-width:420px;margin:0 auto 14px">${src.kind === 'jellyfin' ? 'Jellyfin videos need a light preview copy to pick the parts from.' : 'The window can\'t play this file as it is, so it needs a light preview copy.'} You can also type the times below without a preview.</div>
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
  bindChips($('#clip-body'), '.cl .chip', b => S.clip.lang = b.dataset.lang);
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

// ================================================================ VIDEO STUDY PAGE
function pageVideo(data) {
  const s = data.song, st = S.boot.settings, id = s.id;
  const busy = ['working', 'queued'].includes(s.status);
  if (s.live) S.live[s.id] = s.live;
  S.vid = { autoPause: S.vid?.autoPause ?? !!st.auto_pause, hide: false, tab: S.vid?.tab || 'lines', cur: -1, pausedAt: -1 };
  const isSong = s.kind !== 'video';
  $('#main').innerHTML = `<div class="page" style="max-width:1400px">
    <div class="song-head" style="padding-top:34px;padding-bottom:18px">
      <button class="icon-btn" id="back" style="align-self:center">${icon('back')}</button>
      <div style="min-width:0;flex:1">
        <div class="row" style="margin-bottom:8px">
          <button class="chip" id="lang-btn" lang="${s.lang}">${LANG_NAME[s.lang] ? LANG_LABEL[s.lang] : 'Pick the language'}</button>
          ${s.lyrics_source ? `<span class="tag">${esc(s.lyrics_source)}</span>` : ''}
          ${data.lines.length ? trChip(data) : ''}
          ${s.known != null ? `<span class="tag good">${Math.round(s.known * 100)}% of words known</span>` : ''}</div>
        <h1 id="song-title" class="notr" style="font-size:28px">${nmH(s)}</h1>
        <div class="artist notr">${isSong ? nmH(s, 'artist') : esc( (s.source_title && s.source_title !== s.title ? s.source_title : ''))}</div>
      </div>
      <div class="stack" style="align-items:flex-end;gap:10px"><div id="kara-box">${data.karaoke?.busy ? karaBar(data.karaoke.busy) : ''}</div><div class="row">${isSong ? viewSwitch(data.karaoke_view ? 'karaoke' : 'video', data) : ''}<button class="btn tonal" id="lyrics-btn" ${data.lines.length || s.audio ? '' : 'disabled'}>${icon('edit', 18)} ${isSong ? 'Lyrics' : 'Subtitles'}</button><button class="icon-btn" id="song-more">${icon('more')}</button></div></div>
    </div>
    ${busy ? `<div class="status-bar" id="song-status"><div class="row"><b class="step">${esc(s.step || 'Waiting…')}</b><span class="spacer"></span><span class="live-time muted" data-live="${esc(id)}"></span><button class="btn small" id="cancel">Stop</button></div><div style="margin-top:14px">${progressBar(s)}</div></div>` : ''}
    ${['failed', 'stopped'].includes(s.status) ? `<div class="status-bar"><div class="row"><span class="tag ${s.status === 'stopped' ? '' : 'bad'}">${s.status === 'stopped' ? 'Stopped' : 'Didn\'t work'}</span><span>${esc(s.error)}</span><span class="spacer"></span><button class="btn small" id="retry">Try again</button></div></div>` : ''}
    ${data.video ? `<div class="video-body">
      <div id="vstage">
        <div class="vbox" id="vbox">
          <video id="vv" src="${media(data.video)}" preload="auto" ${isSong ? 'muted' : ''}></video>
          <div class="vsub ${topOn(s.lang) ? '' : 'no-ruby'}" id="vsub" lang="${s.lang}" style="--sub-scale:${lk('sub_scale') || 1}" title="Drag to move the lyrics"></div>
        </div>
        <div class="vcontrols">
          <button class="icon-btn filled" id="v-pp">${icon('play', 26)}</button>
          <button class="icon-btn" id="v-prev" title="Previous line (A)">${icon('prev')}</button>
          <button class="icon-btn" id="v-rep" title="Play this line again (S)">${icon('replay')}</button>
          <button class="icon-btn" id="v-next" title="Next line (D)">${icon('next')}</button>
          <span class="time mono muted" id="v-time">0:00 / ${fmtTime(s.duration)}</span>
          <input type="range" id="v-seek" min="0" max="1000" value="0">
          <button class="chip speed" id="v-speed">1×</button>
          <button class="chip ${S.vid.autoPause ? 'on' : ''}" id="v-auto" title="Pause after each line (P)">${icon('pause', 14)} Each line</button>
          <span class="sync-ctl" title="Size of the lyrics on the video (- and +)"><button class="icon-btn" data-subsz="-1" title="Smaller">A−</button><span class="mono" id="subsz-v">${Math.round((lk('sub_scale') || 1) * 100)}%</span><button class="icon-btn" data-subsz="1" title="Bigger">A+</button></span>
          <span class="guide-ctl" ${data.karaoke_view ? '' : 'hidden'} title="How much of the singer's voice to keep in Karaoke">${icon('mic', 15)}<span class="faint">Guide vocal</span><input type="range" class="guide-range" min="0" max="100" step="5" value="${Math.round((st.guide_vocal ?? 0) * 100)}"><span class="mono faint guide-v">${Math.round((st.guide_vocal ?? 0) * 100)}%</span></span>${keyCtl(data)}
          <span class="vlook-wrap"><button class="icon-btn" id="v-look" title="Lyrics position and background">${icon('subtitles')}</button></span>
          <button class="icon-btn" id="v-hide" title="Hide the subtitles until you reveal them (H)">${icon('eyeoff')}</button>
          <button class="icon-btn ${lk('show_translation') ? 'on' : ''}" id="v-tr" title="Show the translation (T)" ${data.translation ? '' : 'disabled'}>${icon('translate')}</button>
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
  $('#lyrics-btn').onclick = () => lyricsSheet();
  $('#song-more').onclick = e => menu(e.currentTarget, [
    { icon: 'sparkle', label: 'Analyze the words again', run: () => reanalyze(id) },
    { icon: 'mic', label: isSong ? 'Transcribe again' : 'Write the subtitles from the sound again', run: () => retranscribeSheet(id) },
    ...(isSong && s.audio && s.status === 'ready' ? [{ icon: 'mic', label: 'Sing it (Karaoke)', run: () => go('sing', { id }) }] : []),
    ...(isSong ? [{ icon: 'globe', label: 'Open the song page', run: () => api('open_url', { url: s.url }) }] : []),
    ...(isSong && s.url ? [{ icon: 'film', label: 'It\'s a video, not a song', run: () => notSongSheet(s) }] : []),
    { icon: 'download', label: 'Save subtitles as .srt', run: async () => { const r = await call('export_srt', { id }); toast(`Saved to ${r.path}`, '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); } },
    { icon: 'edit', label: 'Rename', run: editSongInfo },
    '-',
    ...(isSong && s.status === 'ready' ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s) }] : []),
    { icon: 'edit', label: 'Tags…', run: () => tagsSheet(id) },
    { icon: 'trash', label: isSong ? 'Delete song' : 'Delete clip', danger: true, run: async () => { if (await confirmSheet(isSong ? 'Delete this song?' : 'Delete this clip?', 'The video, sound and lyrics are removed. Cards you made from it stay in your decks.', 'Delete', true)) { await call('delete_song', { id }); go('library'); } } },
  ]);
  bindTrChip(data);
  bindViewSwitch(id); bindKara();
  if ($('#cancel')) $('#cancel').onclick = async () => { $('#cancel').disabled = true; await call('cancel', { id }); pageSong({ id }); };
  if ($('#retry')) $('#retry').onclick = () => { call('retry_song', { id }); setTimeout(() => pageSong({ id }), 300); };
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
      <div style="flex:1;min-width:0"><div class="vtext">${segsHtml(l, d.song.lang)}</div>${roLineOn(d.song.lang) ? `<div class="vro">${esc(roLine(l, d.song.lang))}</div>` : ''}${showTr && l.tr ? `<div class="vtr">${esc(l.tr)}</div>` : ''}</div>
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
    `<div class="vsub-line">${segsHtml(l, S.song.song.lang)}</div>${roLineOn(S.song.song.lang) ? `<div class="vsub-ro">${esc(roLine(l, S.song.song.lang))}</div>` : ''}${lk('show_translation') && l.tr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}`;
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
    const words = !sing || lk('sing_lyrics') !== false, showTr = sing ? lk('sing_tr') : lk('show_translation');
    const slot = p => {
      const l = timed[p]; if (!l) return '';
      return `${words ? `<div class="vsub-line" data-idx="${l.idx}">${segsHtml(l, lang)}</div>` : ''}${roLineOn(lang) ? `<div class="vsub-ro">${esc(roLine(l, lang))}</div>` : ''}${showTr && l.tr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}`;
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
    if (el && !v.paused) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
}
function playLine(idx) {
  const v = $('#vv') && songClock(), l = S.song.lines.find(x => x.idx === idx);
  if (!v || !l || l.start == null) return;
  S.vid.stopAt = S.vid.autoPause ? l.end + 0.15 : null;
  v.currentTime = Math.max(0, l.start - 0.05);
  v.play();
}
function setupVideo(d) {
  // a song's clock is its sound (#player), its video follows; a clip plays from its own video
  const vv = $('#vv'), v = isClip(d) ? vv : player(), seek = $('#v-seek'), pp = $('#v-pp');
  const scroll = () => { highlightVideoLine(true); $('#vlines .vline.now')?.scrollIntoView({ block: 'center', behavior: 'smooth' }); };
  if (isClip(d)) { player().pause(); vv.playbackRate = langSpeed(d.song.lang); resumeAt(vv, d, scroll); }
  else if (!loadSong(d, scroll)) { vv.currentTime = player().currentTime || 0; setTimeout(scroll, 60); }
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
  $('#v-tr').onclick = async () => { S.boot.settings = await api('settings_update', { values: lookValues({ show_translation: !lk('show_translation') }) }); $('#v-tr').classList.toggle('on', !!lk('show_translation')); drawVideoPane(); highlightVideoLine(true); };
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
  catch (e) { return toast('No microphone available (or it was not allowed).', 'bad'); }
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
    <div class="field" style="margin-top:12px"><label>Deck</label><select class="input" id="sc-d">${decks.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}<option value="">A new deck: ${esc(LANG_NAME[lang] || '')} lyrics</option></select></div>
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
  if (m.status === 'video-ready') { toast('The video is ready.'); if (S.page === 'song' && S.params.id === m.id) pageSong({ id: m.id }); }
  if (m.status === 'video-failed') toast('Couldn\'t download the video for this song.', 'bad');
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
  api('window_fullscreen', { on }).catch(() => {});
  clearTimeout(S.vid.idleT);
  const wake = () => {
    st?.classList.remove('idle');
    clearTimeout(S.vid.idleT);
    S.vid.idleT = setTimeout(() => { if (S.vid.full && !songClock()?.paused && !st.querySelector('.vcontrols:hover')) st.classList.add('idle'); }, 2500);
  };
  if (on) { st.onmousemove = wake; wake(); } else if (st) { st.onmousemove = null; st.classList.remove('idle'); }
  setTimeout(() => highlightVideoLine(true), 50);
}

// size of the lyrics over the video, in steps of 10 %, remembered for every video
let subSizeT;
function subSize(dir) {
  const val = Math.round(Math.max(0.5, Math.min(2, (lk('sub_scale') || 1) + dir * 0.1)) * 10) / 10;
  $('#subsz-v') && ($('#subsz-v').textContent = Math.round(val * 100) + '%');
  saveSubLook({ sub_scale: val });
  if ($('.vlook-pop.look')) lookPop(true);
}

// ---------------------------------------------------------------- lyrics look on the video
// position (bottom, top, or dragged anywhere) and how dark the box behind the lyrics is
// a look painted on a lyrics box: position, background, sizes, outline, shadow, dimming; the style, font and colours
// go on the box around it (the player's #vbox, or the preview in Settings)
function paintLook(box, L, lang, mode = lookMode()) {
  const holder = box.closest('#vbox, .look-prev') || box.parentElement;
  const pos = L.sub_pos || 'bottom';
  box.classList.toggle('pos-top', pos === 'top');
  box.classList.toggle('pos-custom', pos === 'custom');
  const [x, y] = L.sub_xy || [50, 82];
  box.style.left = pos === 'custom' ? x + '%' : '';
  box.style.top = pos === 'custom' ? y + '%' : '';
  box.style.setProperty('--sub-bg', L.sub_bg ?? 0.62);
  box.style.setProperty('--sub-scale', L.sub_scale || 1);
  [['--rt-scale', 'sub_rt'], ['--ro-scale', 'sub_ro'], ['--tr-scale', 'sub_tr'], ['--k-ol', 'kara_outline'], ['--k-sh', 'kara_shadow']]
    .forEach(([v, k]) => box.style.setProperty(v, L[k] ?? 1));
  box.classList.toggle('no-ruby', !topOn(lang, mode));
  holder.dataset.kstyle = L.kara_style || 'outline';
  holder.dataset.kfont = L.kara_font || 'karaoke';
  holder.style.setProperty('--k-fill', L.kara_fill || '#ffd84d');
  holder.style.setProperty('--k-rest', L.kara_rest || '#ffffff');
  holder.style.setProperty('--k-edge', L.kara_edge || '#1b2a6b');
  const dim = +L.video_dim || 0;
  $$('video, .sing-bg', holder).forEach(e => e.style.filter = e.classList.contains('sing-bg') ? `blur(28px) brightness(${(0.45 * (1 - dim)).toFixed(3)})` : dim ? `brightness(${(1 - dim).toFixed(2)})` : '');
}
function applySubLook() {
  const box = $('#vsub'); if (!box || box.closest('.look-prev')) return;
  paintLook(box, lookOf(), S.song?.song?.lang, lookMode());
}
// changes to the look: shown at once, saved a moment later (all of them, for the mode they belong to)
const lookPending = {};
let subLookT;
function saveSubLook(v, mode = lookMode()) {
  const st = S.boot.settings;
  for (const [k, x] of Object.entries(v)) {
    if (LOOK_KEYS.includes(k)) st['look_' + mode] = { ...lookOf(mode), [k]: x };
    else st[k] = x;
  }
  Object.assign(lookPending, lookValues({}, mode), Object.fromEntries(Object.entries(v).filter(([k]) => !LOOK_KEYS.includes(k))));
  if (Object.keys(v).some(k => LOOK_KEYS.includes(k))) lookPending['look_' + mode] = st['look_' + mode];
  applySubLook(); applyTheme();
  clearTimeout(subLookT);
  subLookT = setTimeout(() => { const send = { ...lookPending }; Object.keys(lookPending).forEach(k => delete lookPending[k]); api('settings_update', { values: send }).then(x => S.boot.settings = x); }, 400);
}
// looks: the whole look saved under a name ("Study", "Sing-along"…), applied to the Study or Karaoke look in one click
function lookProfiles() {
  const saved = S.boot.settings.look_profiles;
  if (Array.isArray(saved)) return saved;
  const all = (ruby, ro) => Object.fromEntries(S.boot.languages.map(l => [l.code, { ruby, ro }]));
  return [  // the two to start with; they can be changed or deleted
    { name: tr('Study'), v: { ...lookOf('study'), readings: all(true, true), sing_lyrics: true, sing_tr: true, show_translation: true, kara_style: 'fill', sub_bg: 0.62, video_dim: 0.35 } },
    { name: tr('Sing-along'), v: { ...lookOf('karaoke'), readings: all(true, false), sing_lyrics: true, sing_tr: false, kara_style: 'outline', sub_bg: 0, video_dim: 0 } },
  ];
}
const sameLook = (a, b) => LOOK_KEYS.every(k => JSON.stringify(a[k] ?? null) === JSON.stringify(b[k] ?? null));
function saveLookAs(mode, after) {
  const list = lookProfiles();
  const sh = sheet(`<h2>${tr('Save this look')}</h2><p class="muted">${tr("What's shown, the karaoke style, sizes, position, background and colours, under a name. The same name replaces it.")}</p>
    <div class="field" style="margin-top:12px"><input class="input" id="lk-name" maxlength="30" placeholder="${tr('Name, e.g. Practice')}"></div>
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="lk-ok">${tr('Save')}</button></div>`);
  const inp = $('#lk-name', sh.el); inp.focus();
  const ok = async () => {
    const name = inp.value.trim(); if (!name) return;
    const next = list.filter(p => p.name.toLowerCase() !== name.toLowerCase()).concat({ name, v: lookOf(mode) });
    S.boot.settings = await api('settings_update', { values: { look_profiles: next } });
    sh.close(); toast(tr('Saved.')); after && after();
  };
  $('#lk-ok', sh.el).onclick = ok; inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
}
async function dropLook(name, after) {
  S.boot.settings = await api('settings_update', { values: { look_profiles: lookProfiles().filter(p => p.name !== name) } });
  after && after();
}
// The look's controls, in the player's lyrics menu and in Settings › Lyrics look. o: { mode, lang, player (in the
// player: sync, no colours), hasTr (the song has a translation), changed() after each change }
const KSTYLES = [['outline', 'Outline fills'], ['fill', 'Words fill'], ['word', 'Whole word'], ['dot', 'Bouncing dot']];
function lookControls(host, o) {
  const draw = () => {
    const L = lookOf(o.mode), kara = o.mode === 'karaoke', lang = o.lang, scroll = host.scrollTop;
    const pct = v => Math.round((v ?? 1) * 100);
    const trKey = kara ? 'sing_tr' : 'show_translation';
    const on = { lyrics: !kara || L.sing_lyrics !== false, ruby: rdg(lang, 'ruby', o.mode), ro: rdg(lang, 'ro', o.mode), tr: !!L[trKey],
      top: topOn(lang, o.mode), line: roLineOn(lang, o.mode) };
    const tgl = (k, label, val, off) => `<label class="row rp-row lk-tg ${off ? 'off' : ''}"><span style="flex:1">${tr(label)}</span><label class="switch"><input type="checkbox" data-show="${k}" ${val ? 'checked' : ''} ${off ? 'disabled' : ''}><span></span></label></label>`;
    const sl = (k, label, v, min, max) => `<div class="lk-sl"><span>${tr(label)}</span><span class="mono faint" data-slv="${k}">${pct(v)}%</span></div><input type="range" data-sl="${k}" min="${min}" max="${max}" step="5" value="${pct(v)}">`;
    const rubyName = lang === 'zh' ? 'Pinyin' : 'Furigana';
    const profs = lookProfiles();
    const pos = L.sub_pos || 'bottom', bg = Math.round((L.sub_bg ?? 0.62) * 100);
    host.innerHTML = `<div class="lk-group"><div class="t">${tr('Looks')}</div>
      <div class="lk-profs">${profs.map((p, i) => `<button class="chip ${sameLook(L, p.v) ? 'on' : ''}" data-prof="${i}" title="${tr('Right-click to delete')}">${esc(p.name)}</button>`).join('')}<button class="chip" data-lksave>+ ${tr('Save this look')}</button></div></div>
      <div class="lk-group"><div class="t lk-h">${tr("What's shown")}</div>
      ${kara ? tgl('lyrics', 'Lyrics', on.lyrics) : ''}
      ${hasRuby(lang) ? tgl('ruby', rubyName, on.ruby) : ''}
      ${hasRo(lang) ? tgl('ro', lang === 'ko' ? 'Romanization' : 'Rōmaji', on.ro) : ''}
      ${hasRo(lang) || hasRuby(lang) ? `<div class="faint lk-note">${tr(lang === 'ko' ? 'Romanization goes above the words.' : lang === 'ja' ? 'Above the words; with both on, rōmaji goes under the line.' : 'Above the words.')}</div>` : ''}
      ${tgl('tr', 'Translation', on.tr, o.player && !o.hasTr)}
      ${o.player && !o.hasTr ? `<div class="faint lk-note">${tr('No translation for this song yet (Study › Translation).')}</div>` : ''}</div>
      <div class="lk-group"><div class="t lk-h">${tr('Sizes')}</div>
      ${on.lyrics ? sl('sub_scale', 'Lyrics', L.sub_scale, 50, 200) : ''}
      ${on.top ? sl('sub_rt', topName(lang, o.mode), L.sub_rt, 50, 200) : ''}
      ${on.line ? sl('sub_ro', 'Rōmaji', L.sub_ro, 50, 200) : ''}
      ${on.tr ? sl('sub_tr', 'Translation', L.sub_tr, 50, 200) : ''}</div>
      <div class="lk-group"><div class="t lk-h">${tr('Karaoke style')}</div>
      <div class="seg lk-ks">${KSTYLES.map(([k, l]) => `<button data-ks="${k}" class="${(L.kara_style || 'outline') === k ? 'on' : ''}">${tr(l)}</button>`).join('')}</div>
      ${sl('kara_outline', 'Outline', L.kara_outline, 0, 200)}${sl('kara_shadow', 'Shadow', L.kara_shadow, 0, 200)}
      ${o.player ? '' : `<div class="lk-sl"><span>${tr('Font')}</span></div><div class="seg lk-font">${KARA_FONTS.map(([k, l]) => `<button data-kf="${k}" class="${(L.kara_font || 'karaoke') === k ? 'on' : ''}">${tr(l)}</button>`).join('')}</div>
      <div class="lk-sl"><span>${tr('Colours')}</span></div><div class="kcols lk-cols">${KARA_PRESETS.map(c => `<button class="kswatch ${(L.kara_fill || '#ffd84d').toLowerCase() === c ? 'on' : ''}" data-kc="${c}" style="background:${c}" title="${c}"></button>`).join('')}
        <label class="kpick" title="${tr('Fill colour')}">${tr('Fill')} <input type="color" data-kcol="kara_fill" value="${L.kara_fill || '#ffd84d'}"></label>
        <label class="kpick" title="${tr('Colour before it fills')}">${tr('Before')} <input type="color" data-kcol="kara_rest" value="${L.kara_rest || '#ffffff'}"></label>
        <label class="kpick" title="${tr('Outline')}">${tr('Outline')} <input type="color" data-kcol="kara_edge" value="${L.kara_edge || '#1b2a6b'}"></label>
        <button class="btn small" data-kreset>${tr('Reset')}</button></div>`}</div>
      <div class="lk-group"><div class="t lk-h">${tr('Position')}</div>
      <div class="seg lk-pos">${[['bottom', 'Bottom'], ['top', 'Top']].map(([k, l]) => `<button data-pos="${k}" class="${pos === k ? 'on' : ''}">${tr(l)}</button>`).join('')}${pos === 'custom' ? `<button class="on" disabled>${tr('Moved')}</button>` : ''}</div>
      <div class="faint" style="margin-top:6px">${tr('Or drag the lyrics anywhere on the video')}</div>
      <div class="lk-sl"><span>${tr('Background')}</span><span class="mono faint" data-slv="sub_bg">${bg}%</span></div><input type="range" data-sl="sub_bg" min="0" max="100" step="5" value="${bg}">
      <div class="faint" style="margin-top:4px">${tr('At 0 the words get an outline instead of a box')}</div>
      ${sl('video_dim', 'Dim the video', L.video_dim ?? 0, 0, 80)}</div>
      ${o.player && kara ? `<div class="lk-group"><div class="t lk-h">${tr('Karaoke sync')}</div><div class="row look-sync">${syncCtl(true)}</div>
      <div class="faint" style="margin-top:4px">${tr('Earlier or later, for this song')}</div></div>` : ''}`;
    host.scrollTop = scroll;
    $$('input[type=range]', host).forEach(fillRange);
    if (o.player && kara) bindSync();
    const save = v => { saveSubLook(v, o.mode); o.changed && o.changed(); };
    $$('[data-show]', host).forEach(c => c.onchange = async () => {
      const k = c.dataset.show;
      if (k === 'lyrics') save({ sing_lyrics: c.checked });
      else if (k === 'tr') save({ [trKey]: c.checked });
      else { await setRdg(lang, k, c.checked, o.mode); applySubLook(); o.changed && o.changed(); }
      draw();
    });
    $$('[data-ks]', host).forEach(b => b.onclick = () => { save({ kara_style: b.dataset.ks }); draw(); });
    $$('[data-kf]', host).forEach(b => b.onclick = () => { save({ kara_font: b.dataset.kf }); draw(); });
    $$('[data-kc]', host).forEach(b => b.onclick = () => { save({ kara_fill: b.dataset.kc }); draw(); });
    $$('[data-kcol]', host).forEach(i => i.oninput = () => save({ [i.dataset.kcol]: i.value }));
    $$('[data-kreset]', host).forEach(b => b.onclick = () => { save({ kara_fill: '#ffd84d', kara_rest: '#ffffff', kara_edge: '#1b2a6b' }); draw(); });
    $$('[data-pos]', host).forEach(b => b.onclick = () => { save({ sub_pos: b.dataset.pos }); draw(); });
    $$('[data-sl]', host).forEach(r => r.oninput = () => {
      const k = r.dataset.sl, v = +r.value / 100;
      $(`[data-slv="${k}"]`, host).textContent = r.value + '%'; fillRange(r);
      if (k === 'sub_scale' && o.player) $('#subsz-v') && ($('#subsz-v').textContent = r.value + '%');
      save({ [k]: v });
    });
    $$('[data-prof]', host).forEach(b => {
      const p = profs[+b.dataset.prof];
      b.onclick = () => { save(JSON.parse(JSON.stringify(p.v))); toast(tr('Look: {n}').replace('{n}', p.name)); draw(); };
      b.oncontextmenu = e => { e.preventDefault(); menu({ x: e.clientX, y: e.clientY }, [{ icon: 'trash', label: tr('Delete “{n}”').replace('{n}', p.name), danger: true, run: () => dropLook(p.name, draw) }]); };
    });
    $('[data-lksave]', host).onclick = () => saveLookAs(o.mode, draw);
  };
  draw();
  return draw;
}
function bindSubDrag() {
  const box = $('#vsub'), vb = $('#vbox'); if (!box || !vb) return;
  let start = null;
  box.addEventListener('pointerdown', e => {
    if (e.button !== 0 || !e.target.closest('.vsub-line, .vsub-tr, .vsub-ro')) return;
    const r = box.getBoundingClientRect();
    start = { x: e.clientX, y: e.clientY, cx: r.left + r.width / 2, cy: r.top + r.height / 2, moved: false, id: e.pointerId };
  });
  window.addEventListener('pointermove', e => {
    if (!start || e.pointerId !== start.id) return;
    if (!start.moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6) return;
    if (!start.moved) { start.moved = true; box.classList.add('dragging'); }
    const R = vb.getBoundingClientRect(), cl = v => Math.max(5, Math.min(95, v));
    const x = cl((start.cx + e.clientX - start.x - R.left) / R.width * 100), y = cl((start.cy + e.clientY - start.y - R.top) / R.height * 100);
    const m = lookMode(); S.boot.settings['look_' + m] = { ...lookOf(m), sub_pos: 'custom', sub_xy: [Math.round(x * 10) / 10, Math.round(y * 10) / 10] }; applySubLook();
  });
  window.addEventListener('pointerup', () => {
    if (!start) return;
    if (start.moved) {
      S.vid.dragged = Date.now(); box.classList.remove('dragging');
      saveSubLook({ sub_pos: 'custom', sub_xy: lk('sub_xy') });
      $('.vlook-pop') && lookPop(true);
    }
    start = null;
  });
  // a drag isn't a click on a word
  box.addEventListener('click', e => { if (Date.now() - (S.vid.dragged || 0) < 300) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
}
// the lyrics button by the player: the look of this mode (Karaoke on the singing screen, Study elsewhere)
function lookPop(refresh) {
  const old = $('.vlook-pop.look');
  if (old && !refresh) { old.remove(); return; }
  const scroll = old ? old.scrollTop : 0;
  old?.remove(); $$('.vlook-pop').forEach(x => x.remove());
  const pop = document.createElement('div');
  pop.className = 'vlook-pop look';
  $('#v-look').parentElement.appendChild(pop);
  lookControls(pop, { mode: lookMode(), lang: S.song?.song?.lang, player: true, hasTr: !!S.song?.translation,
    changed: () => { S.vid.ka = undefined; highlightVideoLine(true); } });
  pop.scrollTop = scroll;
  pop.onclick = e => e.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target) && !e.target.closest('.menu, .scrim')) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
// Settings › Lyrics look: Study or Karaoke, a sample line in the chosen language playing in a little player, the controls
const LOOK_SAMPLES = {
  ja: [[['春', 'はる', 'haru'], ['の', '', 'no'], ['駅', 'えき', 'eki'], ['で', '', 'de'], ['君', 'きみ', 'kimi'], ['を', '', 'o'], ['待', 'ま', 'ma'], ['っていた', '', 'tteita']], 'I was waiting for you at the spring station',
    [['桜', 'さくら', 'sakura'], ['が', '', 'ga'], ['静', 'しず', 'shizu'], ['かに', '', 'kani'], ['散', 'ち', 'chi'], ['っていく', '', 'tteiku']], 'The cherry blossoms quietly fall'],
  ko: [[['하늘에', '', 'haneure'], [' ', '', ''], ['노래를', '', 'noraereul'], [' ', '', ''], ['불러요', '', 'bulleoyo']], 'I sing a song to the sky',
    [['너를', '', 'neoreul'], [' ', '', ''], ['기다릴게', '', 'gidarilge']], "I'll wait for you"],
  en: [[['I', '', ''], [' ', '', ''], ['was', '', ''], [' ', '', ''], ['waiting', '', ''], [' ', '', ''], ['for', '', ''], [' ', '', ''], ['you', '', ''], [' ', '', ''], ['tonight', '', '']], "Je t'attendais ce soir",
    [['under', '', ''], [' ', '', ''], ['the', '', ''], [' ', '', ''], ['falling', '', ''], [' ', '', ''], ['stars', '', '']], 'sous les étoiles filantes'],
  zh: [[['我', 'wǒ', 'wǒ'], ['们', 'men', 'men'], ['一', 'yì', 'yì'], ['起', 'qǐ', 'qǐ'], ['唱', 'chàng', 'chàng'], ['歌', 'gē', 'gē']], "Let's sing together",
    [['春', 'chūn', 'chūn'], ['天', 'tiān', 'tiān'], ['的', 'de', 'de'], ['风', 'fēng', 'fēng']], 'The spring wind'],
};
function lookSampleLine(lang, n, t0) {
  const [segs, trText] = [LOOK_SAMPLES[lang][n * 2], LOOK_SAMPLES[lang][n * 2 + 1]];
  let t = t0;
  const html = segs.map(([text, r, ro]) => {
    const chars = [...text].length, ks = [];
    for (let i = 0; i < chars; i++) { ks.push(`${t.toFixed(2)}-${(t + 0.28).toFixed(2)}`); t += 0.3; }
    const top = roOnTop(lang, S.lookSetMode || 'study') ? ro : rdg(lang, 'ruby', S.lookSetMode || 'study') ? r : '';
    const body = top ? `<ruby>${esc(text)}<rt>${esc(top)}</rt></ruby>` : esc(text);
    return text.trim() ? `<span class="ks" data-k="${ks.join(',')}">${body}</span>` : ' ';
  }).join('');
  const roText = segs.map(s => s[2]).filter(Boolean).join(' ');
  return { html, ro: roText, tr: trText, end: t };
}
function lookSettings(card) {
  if (!card) return;
  let mode = S.lookSetMode || 'study', lang = S.lookSetLang || (S.boot.languages.some(l => l.code === 'ja') ? 'ja' : S.boot.languages[0]?.code || 'ja');
  card.innerHTML = `<div class="row lk-top"><div class="seg" id="lk-mode"><button data-m="study">${tr('Study')}</button><button data-m="karaoke">${tr('Karaoke')}</button></div>
      <span class="faint lk-desc" id="lk-desc"></span><span class="spacer"></span>
      <div class="seg" id="lk-lang">${S.boot.languages.map(l => `<button data-l="${l.code}">${LANG_LABEL[l.code] || l.code}</button>`).join('')}</div></div>
    <div class="lk-body"><div class="lk-prev-col"><div class="lk-frame"><div class="vbox look-prev" id="lk-prev"><div class="sing-bg"></div><div class="vsub" id="vsub"></div></div></div>
      <div class="faint" style="margin-top:8px">${tr('A sample line, playing as it would in the player.')}</div></div>
      <div class="lk-ctl" id="lk-ctl"></div></div>`;
  const prev = $('#lk-prev', card), box = $('#vsub', prev);
  // the preview is a player-sized stage (800 × 450) shrunk to fit, so sizes look as they will in the player
  const frame = $('.lk-frame', card), fit = () => { prev.style.transform = `scale(${(frame.clientWidth || 480) / 800})`; };
  new ResizeObserver(fit).observe(frame); fit();
  let lines = [];
  const render = () => {
    const L = lookOf(mode), kara = mode === 'karaoke';
    prev.classList.toggle('sing', kara);
    box.className = 'vsub' + (kara ? ' kara' : ''); box.setAttribute('lang', lang);
    const a = lookSampleLine(lang, 0, 0.4), b = lookSampleLine(lang, 1, a.end + 0.6);
    lines = [a, b];
    const showTr = kara ? L.sing_tr : L.show_translation, ro = roLineOn(lang, mode), words = !kara || L.sing_lyrics !== false;
    const one = l => `${words ? `<div class="vsub-line">${l.html}</div>` : ''}${ro ? `<div class="vsub-ro">${esc(l.ro)}</div>` : ''}${showTr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}`;
    box.innerHTML = kara ? `<div class="kara-row top cur">${one(a)}</div><div class="kara-row bottom">${one(b)}</div>` : one(a);
    paintLook(box, L, lang, mode);
  };
  const tick = () => {
    if (!prev.isConnected) return;
    requestAnimationFrame(tick);
    const total = (lines[1]?.end || 6) + 1.2, t = (performance.now() / 1000) % total;
    const kara = mode === 'karaoke';
    if (kara) { const second = t > lines[0].end + 0.3; $$('.kara-row', box).forEach((r, i) => r.classList.toggle('cur', i === (second ? 1 : 0))); }
    for (const k of box.querySelectorAll('.ks')) {
      if (!k._k) k._k = k.dataset.k.split(',').map(x => x.split('-').map(Number));
      let p = 0; for (const [s, e] of k._k) p += Math.max(0, Math.min(1, (t - s) / (e - s)));
      k.style.setProperty('--p', (p / k._k.length * 100).toFixed(1) + '%');
      if (k._s !== p > 0) { k._s = p > 0; k.classList.toggle('sung', k._s); }
    }
    if (prev.dataset.kstyle === 'dot' && kara) {
      const line = box.querySelector('.kara-row.cur .vsub-line');
      if (line) {  // the same hop as in the player
        let dot = line.querySelector('.kdot'); if (!dot) { dot = document.createElement('i'); dot.className = 'kdot'; line.appendChild(dot); }
        const lr = line.getBoundingClientRect(), z = line.offsetWidth / (lr.width || 1); let x = null, hop = 0, kEl = null;
        for (const k of line.querySelectorAll('.ks')) { const n = k._k.length; for (let i = 0; i < n; i++) { const [s, e] = k._k[i]; if (t < s) { x = i / n; kEl = k; break; } if (t < e) { const f = (t - s) / (e - s); x = (i + f) / n; hop = Math.sin(Math.PI * f); kEl = k; break; } } if (kEl) break; }
        if (kEl) { const r = kEl.getBoundingClientRect(); dot.style.opacity = 1; dot.style.left = ((r.left - lr.left + r.width * x) * z) + 'px'; dot.style.top = ((r.top - lr.top) * z) + 'px'; dot.style.setProperty('--hop', hop.toFixed(3)); } else dot.style.opacity = 0;
      }
    }
  };
  const setMode = m => {
    mode = S.lookSetMode = m;
    $$('#lk-mode button', card).forEach(b => b.classList.toggle('on', b.dataset.m === m));
    $('#lk-desc', card).textContent = tr(m === 'karaoke' ? 'The singing screen' : 'Song pages and clips');
    lookControls($('#lk-ctl', card), { mode, lang, player: false, changed: render });
    render();
  };
  $$('#lk-mode button', card).forEach(b => b.onclick = () => setMode(b.dataset.m));
  $$('#lk-lang button', card).forEach(b => b.onclick = () => { lang = S.lookSetLang = b.dataset.l; $$('#lk-lang button', card).forEach(x => x.classList.toggle('on', x === b)); setMode(mode); });
  $$('#lk-lang button', card).forEach(b => b.classList.toggle('on', b.dataset.l === lang));
  setMode(mode);
  requestAnimationFrame(tick);
}
