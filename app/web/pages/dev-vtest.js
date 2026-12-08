// TEMPORARY developer test (data/dev.txt; iPhone not playing, 2026-12-08): the same song in two plain Safari players,
// with none of the app's player code: the iPhone copy (picture and sound in one file) and the original video. Remove
// once fixed. Not translated (.notr). Part of the window's scripts (index.html loads them in order).
async function pageVideoTest() {
  if (!S.boot.dev) return go('settings');
  stopPlayer();
  const navAt = S.nav, songs = (await loadSongs(), S.songs || []).filter(s => s.video && (s.kind || 'song') === 'song');
  if (navAt !== S.nav) return;
  const pick = S.vtest || songs[0]?.id || '';
  $('#main').innerHTML = `<div class="page notr"><div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="vt-back" title="Back">${icon('back')}</button><div><h1>Video test</h1><div class="sub">Plain Safari players, no app code. Only on this copy (data/dev.txt).</div></div></div>
    <div class="card" style="padding:16px"><select class="input" id="vt-song">${songs.map(s => `<option value="${esc(s.id)}" ${s.id === pick ? 'selected' : ''}>${esc(s.title || s.id)}</option>`).join('')}</select>
      <div class="t" style="margin-top:14px">1. iPhone copy (one file)</div><video id="vt-a" controls playsinline preload="auto" style="width:100%;background:#000;border-radius:10px"></video>
      <div class="t" style="margin-top:14px">2. Original video</div><video id="vt-b" controls playsinline preload="auto" style="width:100%;background:#000;border-radius:10px"></video>
      <div class="mono faint" id="vt-log" style="margin-top:10px;font-size:12px;white-space:pre-wrap"></div></div></div>`;
  $('#vt-back').onclick = () => go('settings');
  const load = async id => {
    S.vtest = id;
    const d = await api('song', { id });
    $('#vt-a').src = `/media/iosv/${id}~full.mp4`;
    $('#vt-b').src = media(d.video);
  };
  $('#vt-song').onchange = e => load(e.target.value);
  [['vt-a', 'copy'], ['vt-b', 'original']].forEach(([el, name]) => {
    const v = $('#' + el); let t0 = 0;
    const note = m => { $('#vt-log').textContent = `${name}: ${m}\n` + $('#vt-log').textContent; phoneLog(`video test ${name}: ${m}`); };
    ['play', 'playing', 'pause', 'waiting', 'stalled'].forEach(ev => v.addEventListener(ev, () => note(`${ev} at ${v.currentTime.toFixed(2)} s`)));
    v.addEventListener('error', () => note(`error ${v.error?.code} ${v.error?.message || ''}`));
    v.addEventListener('playing', () => { t0 = v.currentTime; setTimeout(() => note(`2 s after playing: moved ${(v.currentTime - t0).toFixed(2)} s`), 2000); });
  });
  if (pick) load(pick);
}
