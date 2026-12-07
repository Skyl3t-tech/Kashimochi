// A–B loop. Part of the window's scripts (index.html loads them in order; they share one global scope).
// One button on the song page, the video study page and the singing screen: press to set A where you are, again to set B (the part
// between then plays again and again), again to stop. The part shows as a band over the progress bar.
const abHtml = () => `<button class="icon-btn ab-btn" id="ab" title="${tr('Loop from A to B: press for A, again for B, again to stop')}"><span class="ab-t">A–B</span></button>`;
function abBind(btn, seek, songId, p = player()) {  // p: the sound or video that plays
  if (!btn || !seek) return;
  if (S.ab?.song !== songId) abClear();
  const dur = () => p.duration || 1;
  const draw = () => {
    const ab = S.ab, band = abBand(seek);
    btn.classList.toggle('on', ab?.b != null);
    btn.classList.toggle('half', ab?.a != null && ab?.b == null);
    btn.querySelector('.ab-t').textContent = ab?.a != null && ab?.b == null ? 'A…' : 'A–B';
    if (!ab || ab.a == null) { band.hidden = true; return; }
    const x0 = seek.offsetLeft, w = seek.offsetWidth, b = ab.b ?? p.currentTime;
    Object.assign(band.style, { left: x0 + Math.min(ab.a, b) / dur() * w + 'px', width: Math.max(2, Math.abs(b - ab.a) / dur() * w) + 'px',
      top: seek.offsetTop + seek.offsetHeight / 2 - 4 + 'px' });
    band.hidden = false;
  };
  btn.onclick = () => {
    const t = p.currentTime;
    if (!S.ab || S.ab.a == null) S.ab = { song: songId, a: t, b: null };
    else if (S.ab.b == null) {
      if (Math.abs(t - S.ab.a) < 0.5) return toast(tr('Play a little further, then press again for B.'));
      const [a, b] = [Math.min(S.ab.a, t), Math.max(S.ab.a, t)];
      S.ab = { song: songId, a, b }; S.loopLine = null; $('#loop')?.classList.remove('on');
      p.currentTime = a; if (p.paused) p.play().catch(() => { });
    } else abClear();
    draw();
  };
  // checked often (the player's own time events come only 4 times a second)
  clearInterval(S.abT);
  S.abT = setInterval(() => {
    if (!btn.isConnected) { clearInterval(S.abT); return; }
    const ab = S.ab;
    if (ab?.b != null && !S.prac?.on && !p.paused && (p.currentTime >= ab.b || p.currentTime < ab.a - 0.5)) p.currentTime = ab.a;
    if (ab?.a != null) draw();
  }, 40);
  draw();
}
function abBand(seek) {
  const host = seek.parentElement;
  let band = host.querySelector(':scope > .ab-band');
  if (!band) {
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    band = document.createElement('i'); band.className = 'ab-band'; band.hidden = true; host.appendChild(band);
  }
  return band;
}
function abClear() { S.ab = null; }
