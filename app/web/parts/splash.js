// The loading screen: Mochi holding up a sign while the app starts (removed by splashDone() in start.js). Loaded
// right after parts/mochi-anim.js at the top of the page, before everything else, so it shows at once. The app's
// language and colours aren't known yet, so the last run's are kept in localStorage ('lyricards.splash').
const SPLASH_MSGS = ['Warming up my voice', 'Tuning the microphone', 'Stretching the mochi', 'Finding your songs', 'Polishing the lyrics',
  'Shuffling your cards', 'Fluffing the cushions', 'Almost there'];
const SPLASH = { t0: performance.now(), timer: null };
(function splash() {
  let c = {};
  try { c = JSON.parse(localStorage.getItem('lyricards.splash') || '{}'); } catch (e) { c = {}; }
  const el = document.getElementById('splash'); if (!el) return;
  for (const [k, v] of Object.entries(c.colors || {})) el.style.setProperty(k, v);
  const msgs = c.msgs?.length === SPLASH_MSGS.length ? c.msgs : SPLASH_MSGS;
  let i = Math.floor(Math.random() * (msgs.length - 1));  // "Almost there" comes last, not first
  el.innerHTML = `<div class="sp-mochi"><div class="sp-sign"><span class="sp-txt"></span><span class="sp-dots"><i></i><i></i><i></i></span></div>${mochiFigure('sign')}</div>`;
  const txt = el.querySelector('.sp-txt');
  txt.textContent = msgs[i];
  SPLASH.timer = setInterval(() => {
    txt.classList.add('swap');
    setTimeout(() => { i = (i + 1) % msgs.length; txt.textContent = msgs[i]; txt.classList.remove('swap'); }, 250);
  }, 2200);
})();
// the app is ready: the loading screen fades away (shown at least a moment, so it doesn't flicker), and this run's
// language and colours are kept for the next one
function splashDone() {
  const el = document.getElementById('splash'); if (!el || el.classList.contains('out')) return;
  try {
    const css = getComputedStyle(document.documentElement), colors = {};
    for (const k of ['--bg', '--surface', '--text', '--text-2', '--accent', '--shadow']) colors[k] = css.getPropertyValue(k).trim();
    localStorage.setItem('lyricards.splash', JSON.stringify({ msgs: SPLASH_MSGS.map(m => typeof tr === 'function' ? tr(m) : m), colors }));
  } catch (e) { /* only a nicety */ }
  setTimeout(() => {
    el.classList.add('out');
    setTimeout(() => { clearInterval(SPLASH.timer); el.remove(); }, 500);
  }, Math.max(0, 900 - (performance.now() - SPLASH.t0)));
}
