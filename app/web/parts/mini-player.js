// The mini player. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- the mini player
// Leaving a song (Study) or the singing screen while it plays keeps it playing in a small player in a corner: the
// video (or cover) with the line being sung, play/pause, back to the song, close. Drag it anywhere; its top-left
// corner resizes it.
function miniOpen() {
  const d = S.song; if (!d) return;
  S.mini = { page: S.page, params: S.params, d };
  const p = player(), s = d.song;
  p.ontimeupdate = () => { miniTick(); savePosition(); };
  p.onplay = p.onpause = () => { miniTick(); if (p.paused) savePosition(true); };
  p.onended = () => miniTick();
  p.onseeking = null;
  $('#mini')?.remove();
  const el = document.createElement('div'); el.id = 'mini'; el.className = 'mini';
  const cover = s.thumb ? media(`/media/covers/${s.thumb}`) : '';
  el.innerHTML = `<div class="mini-v">${d.video ? `<video id="mv" src="${media(d.video)}" muted playsinline preload="auto"></video>` : `<div class="mini-cover" style="${cover ? `background-image:url('${cover}')` : ''}"></div>`}
      <div class="mini-line notr" lang="${esc(s.lang || '')}"></div><div class="mini-rs" title="${tr('Resize')}"></div></div>
    <div class="mini-prog"><i></i></div>
    <div class="mini-bar"><button class="icon-btn" data-pp></button><div class="mini-t"><b class="notr">${nmH(s)}</b><div class="faint notr">${nmH(s, 'artist')}</div></div>
      <button class="icon-btn" data-back title="${tr('Back to the song')}">${icon('expand', 18)}</button><button class="icon-btn" data-x title="${tr('Close')}">${icon('close', 18)}</button></div>`;
  document.body.appendChild(el);
  miniPlace(el);
  el.querySelector('[data-pp]').onclick = () => p.paused ? p.play().catch(() => { }) : p.pause();
  el.querySelector('[data-back]').onclick = () => go(S.mini.page, S.mini.params);
  el.querySelector('[data-x]').onclick = () => miniClose();
  el.querySelector('.mini-prog').onclick = e => { const r = e.currentTarget.getBoundingClientRect(); if (p.duration) p.currentTime = (e.clientX - r.left) / r.width * p.duration; };
  el.querySelector('.mini-v').ondblclick = () => go(S.mini.page, S.mini.params);
  miniDrag(el);
  miniTick();
  requestAnimationFrame(miniFollow);
}
// where it was left, always inside the window: a place saved in a larger window (maximized) can be outside this one
function miniPlace(el) {
  let pos = {}; try { pos = JSON.parse(localStorage.getItem('lyricards.mini') || '{}') || {}; } catch (e) { }
  el.style.width = Math.max(220, Math.min(720, innerWidth - 40, pos.w || 340)) + 'px';
  if (pos.r == null) return;
  el.style.right = Math.max(0, Math.min(innerWidth - el.offsetWidth, pos.r)) + 'px';
  el.style.bottom = Math.max(0, Math.min(innerHeight - el.offsetHeight, pos.b || 0)) + 'px';
}
addEventListener('resize', () => { const el = $('#mini'); if (el && !el.classList.contains('moving')) miniPlace(el); });
function miniSave(el) {  // (offset…: its size and place without the tilt of the drag)
  const { offsetWidth: w, offsetHeight: h, offsetLeft: x, offsetTop: y } = el;
  try { localStorage.setItem('lyricards.mini', JSON.stringify({ w, r: innerWidth - x - w, b: innerHeight - y - h })); } catch (e) { }
}
// move it by dragging the picture; resize from the top-left corner (it stays put by its bottom-right corner)
function miniDrag(el) {
  const v = el.querySelector('.mini-v'), rs = el.querySelector('.mini-rs');
  v.onpointerdown = e => {
    if (e.target === rs || e.button !== 0) return;
    const r = el.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, R = innerWidth - r.right, B = innerHeight - r.bottom;
    v.setPointerCapture(e.pointerId); el.classList.add('moving');
    const lean = leans(el);
    v.onpointermove = m => {
      lean(m);
      el.style.right = Math.max(0, Math.min(innerWidth - r.width, R - (m.clientX - x0))) + 'px';
      el.style.bottom = Math.max(0, Math.min(innerHeight - r.height, B - (m.clientY - y0))) + 'px';
    };
    v.onpointerup = () => { v.onpointermove = v.onpointerup = null; el.classList.remove('moving'); miniSave(el); };
  };
  rs.onpointerdown = e => {
    e.stopPropagation();
    const w0 = el.getBoundingClientRect().width, x0 = e.clientX;
    rs.setPointerCapture(e.pointerId);
    rs.onpointermove = m => { el.style.width = Math.max(220, Math.min(Math.min(720, innerWidth - 40), w0 - (m.clientX - x0))) + 'px'; };
    rs.onpointerup = () => { rs.onpointermove = rs.onpointerup = null; miniSave(el); };
  };
}
function miniTick() {
  const el = $('#mini'); if (!el || !S.mini) return;
  const p = player(), d = S.mini.d, t = p.currentTime - (d.song.sync || 0);
  const pp = el.querySelector('[data-pp]'), want = p.paused ? 'play' : 'pause';
  if (pp.dataset.i !== want) { pp.dataset.i = want; pp.innerHTML = icon(want, 20); }
  el.querySelector('.mini-prog i').style.width = (p.duration ? p.currentTime / p.duration * 100 : 0) + '%';
  const lines = (d.lines || []).filter(l => l.start != null);
  let cur = null; for (const l of lines) { if (l.start <= t + 0.15) cur = l; else break; }
  if (cur && cur.end != null && t > cur.end + 2) cur = null;  // a break: nothing shown
  const txt = cur ? cur.text || '' : '', box = el.querySelector('.mini-line');
  if (box.textContent !== txt) { box.textContent = txt; box.hidden = !txt; }
}
// its video follows the sound
function miniFollow() {
  const mv = $('#mv'); if (!$('#mini')) return;
  requestAnimationFrame(miniFollow);
  if (!mv) return;
  const p = player();
  if (p.paused && !mv.paused) mv.pause();
  if (!p.paused && mv.paused && mv.readyState >= 2) mv.play().catch(() => { });
  if (!mv.seeking && mv.readyState >= 1 && Math.abs(mv.currentTime - p.currentTime) > (p.paused ? 0.04 : 0.3)) mv.currentTime = p.currentTime;
}
// back on the song's page (or another one): the page takes over the sound
function miniHide() { $('#mini')?.remove(); S.mini = null; }
function miniClose() { if (!$('#mini')) return; miniHide(); stopPlayer(); }
