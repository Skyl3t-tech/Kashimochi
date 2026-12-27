// A small player for one sound (the takes lists), the app's own on every system instead of the browser's: play, the
// position, the time. Part of the window's scripts (index.html loads them in order; they share one global scope).
// soundBar(url, seconds) is its HTML; nothing to bind: the presses and the sound's own events are heard on the document.
const soundBar = (url, seconds) => `<div class="sound-bar"><button class="icon-btn" data-sb-play title="Play">${icon('play', 20)}</button>
  <input type="range" min="0" max="1000" value="0" data-sb-seek aria-label="${tr('Position in the song')}"><span class="mono faint" data-sb-time>0:00 / ${fmtTime(seconds)}</span>
  <audio preload="none" src="${url}" data-secs="${+seconds || 0}"></audio></div>`;
(() => {
  const secs = a => Number.isFinite(a.duration) && a.duration ? a.duration : +a.dataset.secs;
  const draw = e => {
    const a = e.target, bar = a.closest?.('.sound-bar'); if (!bar) return;
    const seek = $('[data-sb-seek]', bar), b = $('[data-sb-play]', bar), on = !a.paused && !a.ended;
    if (!seek.matches(':active')) { seek.value = secs(a) ? a.currentTime / secs(a) * 1000 : 0; fillRange(seek); }
    $('[data-sb-time]', bar).textContent = `${fmtTime(a.currentTime)} / ${fmtTime(secs(a))}`;
    if (b.dataset.on !== String(on)) { b.dataset.on = on; b.innerHTML = icon(on ? 'pause' : 'play', 20); b.title = tr(on ? 'Pause' : 'Play'); b.setAttribute('aria-label', b.title); }
  };
  ['play', 'pause', 'ended', 'timeupdate', 'loadedmetadata'].forEach(k => document.addEventListener(k, draw, true));  // (they don't bubble)
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-sb-play]'); if (!b) return;
    const a = $('audio', b.parentElement);
    a.paused ? a.play().catch(() => { }) : a.pause();
  });
  document.addEventListener('change', e => {
    if (!e.target.matches?.('[data-sb-seek]')) return;
    const a = $('audio', e.target.parentElement), to = e.target.value / 1000 * secs(a);
    if (a.readyState) a.currentTime = to;
    else { a.preload = 'metadata'; a.addEventListener('loadedmetadata', () => { a.currentTime = to; }, { once: true }); a.load(); }
  });
})();
