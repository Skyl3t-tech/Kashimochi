// The loading screen: Mochi holding up a sign while the app starts (removed by splashDone() in start.js, once the first page is drawn). Loaded
// right after parts/mochi-anim.js at the top of the page, before everything else, so it shows at once. The app's
// language and colours aren't known yet, so the last run's are kept in localStorage ('lyricards.splash').
const SPLASH_MSGS = ['Warming up my voice', 'Tuning the microphone', 'Stretching the mochi', 'Finding your songs', 'Polishing the lyrics',
  'Shuffling your cards', 'Fluffing the cushions', 'Almost there'];
const mochiSign = () => `<div class="sp-mochi"><div class="sp-sign"><span class="sp-txt"></span><span class="sp-dots"><i></i><i></i><i></i></span></div>${mochiFigure('sign')}</div>`;
const SPLASH = { t0: performance.now(), timer: null };
(function splash() {
  let c = {};
  try { c = JSON.parse(localStorage.getItem('lyricards.splash') || '{}'); } catch (e) { c = {}; }
  const el = document.getElementById('splash'); if (!el) return;
  for (const [k, v] of Object.entries(c.colors || {})) el.style.setProperty(k, v);
  const msgs = c.msgs?.length === SPLASH_MSGS.length ? c.msgs : SPLASH_MSGS;
  let i = Math.floor(Math.random() * (msgs.length - 1));  // "Almost there" comes last, not first
  el.innerHTML = mochiSign();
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
// (V, 29 Dec) a page that takes a moment (its songs still being read) says so: Mochi's sign over it until it's drawn.
// p: what the page's function gave back; drawn = it finished, or it put its content in #main. -> a promise of that
const PAGE_WAIT = { n: 0, ms: 350 };
function pageWait(p) {
  const n = ++PAGE_WAIT.n, main = document.getElementById('main');
  document.getElementById('page-wait')?.remove();
  if (!p?.then) return Promise.resolve();
  return new Promise(res => {
    const seen = new MutationObserver(() => done());
    const show = setTimeout(() => {
      if (document.getElementById('splash')) return;  // the loading screen is still there
      const el = document.createElement('div');
      el.id = 'page-wait'; el.setAttribute('role', 'status');
      el.innerHTML = mochiSign(); el.querySelector('.sp-txt').textContent = tr('Loading');
      document.body.appendChild(el); place();
    }, PAGE_WAIT.ms);
    function place() {  // over the page only: the menu stays in use
      const el = document.getElementById('page-wait'), r = main.getBoundingClientRect();
      if (el) Object.assign(el.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' });
    }
    addEventListener('resize', place);
    function done() {
      clearTimeout(show); seen.disconnect(); removeEventListener('resize', place); res();
      if (n === PAGE_WAIT.n) document.getElementById('page-wait')?.remove();
    }
    seen.observe(main, { childList: true });
    p.finally(done);  // (not then(done, done): a page's error still has to reach the log and Mochi, app.js)
  });
}
