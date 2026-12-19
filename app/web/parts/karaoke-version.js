// Making the karaoke version: its progress bar. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------- karaoke version: the song without the singer ----------
function karaBar(v) {
  const pct = Math.round((v.progress || 0) * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('mic', 16)} ${tr('Making the karaoke version')}</span>
    <button class="icon-btn" id="kara-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="kara-fill" style="width:${pct}%"></span></div>
    <div class="faint mono" id="kara-eta" style="margin-top:6px;overflow-wrap:anywhere">${pct}%${v.eta != null ? ' · ' + tr(etaWords(v.eta)) : ''}</div></div>`;
}
// the singing screen's "Make the karaoke version" card, once it's started: what's happening instead of the button
function karaMaking() {
  return `<h2>${tr('Making the karaoke version…')}</h2><p class="muted">${tr('Its progress is at the top. You can leave this page: it carries on, and the song plays here once it’s ready.')}</p>`;
}
function bindKara() { const b = $('#kara-stop'); if (b) b.onclick = () => api('stop_karaoke', { id: S.song.song.id }); }
// the "Make a karaoke version?" window once started: the same progress, with Stop and Close
function karaSheetBody() {
  return `<h2>${tr('Making the karaoke version…')}</h2>
    <div class="vdl-track" style="margin-top:12px"><span id="kara-sh-fill" style="width:0%"></span></div>
    <div class="faint mono" id="kara-sh-eta" style="margin-top:6px;overflow-wrap:anywhere">0%</div>
    <p class="muted" style="margin-top:10px">${tr('You can close this window: it carries on, and the song plays here once it’s ready.')}</p>
    <div class="actions"><button class="btn" id="kara-sh-stop">${tr('Stop')}</button><button class="btn primary" id="kara-sh-close">${tr('Close')}</button></div>`;
}
function karaSheetEnd() { const c = $('#kara-sh-close'); if (c) c.click(); }
async function karaokeSheet(id) {
  const v = await api('vocals_status');
  const sh = sheet(`<h2>Make a karaoke version?</h2><p class="muted">かしもち takes the singer's voice out and keeps the music. In Karaoke, the song plays without the voice${S.song?.song?.video ? ', with its video,' : ''} and the lyrics light up as they're sung.</p>
    <div class="faint" style="margin-top:10px;font-size:13.5px">It takes about a minute with a good graphics card, and several minutes on the processor. You can keep using the app meanwhile.</div>
    ${v.have ? '' : `<div class="ask-box" style="margin-top:12px">First, the voice separation model downloads once (${Math.round((v.size || 165612636) / 1e6)} MB). It's also what Clean vocals uses.</div>`}
    <div class="actions"><button class="btn" data-close>Not now</button><button class="btn primary" id="kara-go">${icon('mic', 18)} Make it</button></div>`);
  $('#kara-go', sh.el).onclick = async () => {
    // (V, 19 Dec) the window stays open and shows the progress; outside click, Escape or Close shut it, the work carries on
    sh.el.innerHTML = karaSheetBody();
    $('#kara-sh-close', sh.el).onclick = sh.close;
    $('#kara-sh-stop', sh.el).onclick = () => api('stop_karaoke', { id });
    $('#kara-sh-close', sh.el).focus({ preventScroll: true });
    const box = $('#kara-box'); if (box) { box.innerHTML = karaBar({ progress: 0 }); bindKara(); }
    if (!v.have) { S.vocKaraoke = id; for (const e of $$('#kara-eta, #kara-sh-eta')) e.textContent = tr('Downloading the voice model…'); await call('download_vocal_model'); return; }
    const r = await call('make_karaoke', { id });
    if (r && r.waiting) { if (box) box.innerHTML = ''; sh.close(); toast(tr('It starts as soon as the song is ready.')); }
  };
}
S.listeners.kara = [m => {
  if (m.stopped || m.error || m.done) karaSheetEnd();
  else if ($('#kara-sh-fill')) {
    const pct = Math.round((m.progress || 0) * 100);
    $('#kara-sh-fill').style.width = pct + '%';
    $('#kara-sh-eta').textContent = `${pct}%${m.eta != null ? ' · ' + tr(etaWords(m.eta)) : ''}${m.step ? ' · ' + tr(m.step) : ''}`;
  }
  if (!playingPage() || S.song?.song?.id !== m.id) { if (m.done) toast('The karaoke version is ready.'); return; }
  const box = $('#kara-box'); if (!box) return;
  const again = () => { if (S.page === 'sing') pageSing({ id: m.id }); };  // (the card asks again)
  if (m.stopped) { box.innerHTML = ''; toast('Stopped.'); again(); return; }
  if (m.error) { box.innerHTML = ''; toast(m.error, 'bad'); again(); return; }
  if (m.done) { box.innerHTML = ''; toast('The karaoke version is ready.'); (S.page === 'sing' ? pageSing : pageSong)({ id: m.id }); return; }
  if (!$('#kara-fill')) { box.innerHTML = karaBar(m); bindKara(); }
  const mk = $('.sing-make .card'); if (mk && $('#sing-make', mk)) mk.innerHTML = karaMaking();  // (V, 19 Dec: the card went on asking)
  const pct = Math.round((m.progress || 0) * 100);
  $('#kara-fill').style.width = pct + '%';
  $('#kara-eta').textContent = `${pct}%${m.eta != null ? ' · ' + tr(etaWords(m.eta)) : ''}${m.step ? ' · ' + tr(m.step) : ''}`;
}];
// downloading the video of a song already in the library: a bar above the Video / Audio buttons
function vdlBar(v) {
  const pct = Math.round((v.progress || 0) * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('download', 16)} ${tr('Downloading the video')}</span>
    <button class="icon-btn" id="vdl-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="vdl-fill" style="width:${pct}%"></span></div>
    <div class="faint mono" id="vdl-eta">${pct}%${v.eta != null ? ' · ' + tr(etaWords(v.eta)) : ''}</div></div>`;
}
function bindVdl() { const b = $('#vdl-stop'); if (b) b.onclick = () => api('stop_video', { id: S.song.song.id }); }
S.listeners.vdl = [m => {
  if (S.page !== 'song' || S.song?.song?.id !== m.id) return;
  const box = $('#vdl-box'); if (!box) return;
  if (m.stopped) { box.innerHTML = ''; toast('Video download stopped.'); return; }
  if (!$('#vdl-fill')) { box.innerHTML = vdlBar(m); bindVdl(); return; }
  const pct = Math.round((m.progress || 0) * 100);
  $('#vdl-fill').style.width = pct + '%';
  $('#vdl-eta').textContent = `${pct}%${m.eta != null ? ' · ' + tr(etaWords(m.eta)) : ''}`;
}];
