// Developer test (only where data/dev.txt exists; features/dev/hls.py): a song as HLS on an iPhone, with the singer's
// voice as a second sound track Safari switches while it plays. Shows (and sends to the computer's log) how long each
// switch and skip takes and whether the picture or sound waited. Not translated (.notr): it's for us. Part of the
// window's scripts (index.html loads them in order).
async function pageHlsTest() {
  const navAt = S.nav;
  if (!S.boot.dev) return go('settings');
  stopPlayer();
  const songs = await api('hlstest_songs').catch(e => { toast(e.message, 'bad'); return []; });
  if (navAt !== S.nav) return;
  $('#main').innerHTML = `<div class="page notr"><div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="ht-back" title="Back">${icon('back')}</button><div><h1>HLS test</h1><div class="sub">One video, two sound tracks (guide off / on), switched by Safari. Only on this copy (data/dev.txt).</div></div></div>
    <div class="card" style="padding:16px">
      <div class="row" style="gap:8px;flex-wrap:wrap"><select class="input" id="ht-song" style="max-width:260px">${songs.map(s => `<option value="${esc(s.id)}">${esc(s.title || s.id)}</option>`).join('')}</select><button class="btn primary" id="ht-make">Prepare</button></div>
      ${songs.length ? '' : '<div class="faint" style="margin-top:8px">No song with both a video and a karaoke version.</div>'}
      <label class="row" style="gap:10px;margin-top:12px;align-items:center"><span class="switch"><input type="checkbox" id="ht-use" ${localStorage.getItem('km_hls') === '1' ? 'checked' : ''}><span></span></span>Use HLS in the karaoke player on this phone (the song's own key)</label>
      <video id="ht-v" playsinline controls style="width:100%;margin-top:12px;background:#000;border-radius:12px"></video>
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:10px">
        <button class="btn" data-tr="0">Guide off</button><button class="btn" data-tr="1">Guide on</button>
        <button class="btn tonal" data-sk="-10">−10 s</button><button class="btn tonal" data-sk="10">+10 s</button></div>
      <div class="mono faint" id="ht-st" style="margin-top:10px;font-size:12px"></div>
      <div class="mono" id="ht-log" style="margin-top:10px;font-size:12px;white-space:pre-wrap;max-height:260px;overflow:auto"></div></div></div>`;
  const v = $('#ht-v'), logEl = $('#ht-log');
  let mark = null;  // the last action: what and when, to time how long until the video moves again
  const log = msg => { logEl.textContent = msg + '\n' + logEl.textContent; phoneLog('HLS test: ' + msg); };
  const tracks = () => [...(v.audioTracks || [])];
  const act = (what) => { mark = { what, at: performance.now(), t: v.currentTime, waited: false }; };
  ['waiting', 'stalled'].forEach(ev => v.addEventListener(ev, () => { if (mark) mark.waited = true; log(`${ev} at ${v.currentTime.toFixed(2)} s`); }));
  v.addEventListener('error', () => log('error ' + (v.error?.code || '') + ' ' + (v.error?.message || '')));
  $('#ht-use').onchange = e => { localStorage.setItem('km_hls', e.target.checked ? '1' : '0'); log('HLS in the player: ' + (e.target.checked ? 'on' : 'off')); };
  $('#ht-back').onclick = () => history.length > 1 ? history.back() : go('settings');
  $('#ht-make').onclick = async () => {
    const id = $('#ht-song').value; if (!id) return;
    $('#ht-make').disabled = true; log('preparing ' + id + '…');
    const t0 = performance.now();
    try { v.src = await api('hlstest_make', { id }) + '?v=' + Date.now(); log(`ready in ${((performance.now() - t0) / 1000).toFixed(1)} s`); }
    catch (e) { log('failed: ' + e.message); }
    $('#ht-make').disabled = false;
  };
  $$('[data-tr]').forEach(b => b.onclick = () => {
    const ts = tracks(), n = +b.dataset.tr;
    if (!ts.length) return log(`no sound tracks seen (audioTracks: ${v.audioTracks ? 'empty' : 'not supported'})`);
    if (!ts[n]) return log(`no track ${n} (${ts.length} tracks)`);
    act(`switch to ${ts[n].label || n}`); ts.forEach((t, i) => { t.enabled = i === n; });
  });
  $$('[data-sk]').forEach(b => b.onclick = () => { act(`skip ${b.dataset.sk} s`); v.currentTime = Math.max(0, v.currentTime + +b.dataset.sk); });
  // the status, and how long each action took until the video moved on again
  let last = 0;
  const tick = () => {
    if (!document.body.contains(v)) return;
    requestAnimationFrame(tick);
    if (mark && !v.paused && v.currentTime !== last && !v.seeking && performance.now() - mark.at > 30) {
      log(`${mark.what}: moving again after ${Math.round(performance.now() - mark.at)} ms${mark.waited ? ', it waited' : ''}`);
      mark = null;
    }
    last = v.currentTime;
    const ts = tracks().map(t => `${t.label || '?'}${t.enabled ? ' ●' : ''}`).join(', ');
    $('#ht-st').textContent = `${v.currentTime.toFixed(2)} s · ${v.paused ? 'paused' : 'playing'} · ready ${v.readyState} · tracks: ${ts || 'none'}`;
  };
  requestAnimationFrame(tick);
}
