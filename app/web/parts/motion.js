// The app's own controls moved by Tobi UI (tobi-ui/, unedited: change it in its own folder, not here). Part of the
// window's scripts (index.html loads them in order; they share one global scope).
// Everything drawn later is set up by itself: switches squash (toggle), the pill of a choice glides (tabs), a page's
// main button leans to the mouse (magnetic), anything marked data-tu. Menus grow out of what opened them (menuOpens,
// menuCloses; app.js menu()), a dangerous choice is held (app.js confirmSheet), windows that are dragged lean
// (parts/mini-player.js, studio-lanes.js). Less motion: as the device asks (prefers-reduced-motion).
const MOVED = '.switch, .seg, .btn.primary.big, [data-tu]';

// a switch: <label class="switch"><input type="checkbox"><span></span></label>
function moveSwitch(el) {
  const track = $(':scope > span', el); if (!track || $('.tu-toggle-thumb', track)) return;
  TobiUI.get(el, 'toggle')?.destroy();  // redrawn (morph): its thumb is a new one
  el.classList.add('tu-toggle'); track.classList.add('tu-toggle-track');
  track.appendChild(Object.assign(document.createElement('i'), { className: 'tu-toggle-thumb' }));
  TobiUI.toggle(el);
}

// a choice between a few (.seg): its buttons as tabs, the one that's on under the pill. The page's own code still
// decides which is on (the class "on"); the pill follows it.
const segWas = new Map();  // the choice a .seg had, by its id: drawn again with another one on, the pill glides from there
const segKey = el => el.id || [...el.classList].find(c => c !== 'seg') || '';
function moveSeg(el) {
  const btns = $$(':scope > button', el); if (btns.length < 2) return;
  const on = btns.find(b => b.classList.contains('on')), had = TobiUI.get(el, 'tabs');
  if (had && $(':scope > .tu-tabs-pill', el)) return segFollow(el);
  had?.destroy();
  el.setAttribute('role', 'tablist');
  const key = segKey(el), was = key && segWas.get(key), from = was && performance.now() - was.at < 600 ? btns[was.i] : null, start = from || on;
  btns.forEach(b => { b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(b === start)); });
  const t = TobiUI.tabs(el);
  el.classList.toggle('none', !on); el.classList.add('moved');
  if (from && on && from !== on) t.select(on, { silent: true });
  segWraps(el); segSizes.observe(el);
  segOn.observe(el, { subtree: true, attributes: true, attributeFilter: ['class'] });
  if (el._moved) return; el._moved = true;
  let keys = false;
  el.addEventListener('keydown', () => { keys = true; setTimeout(() => { keys = false; }); }, true);
  el.addEventListener('tu:change', e => { if (keys && !e.detail.tab.classList.contains('on')) e.detail.tab.click(); });  // the arrow keys choose too
  el.addEventListener('click', () => setTimeout(() => el.isConnected && segFollow(el), 60));  // the page said no: back to the one that's on
}
function segFollow(el) {
  const btns = $$(':scope > button', el), on = btns.find(b => b.classList.contains('on')), t = TobiUI.get(el, 'tabs');
  el.classList.toggle('none', !on);
  if (!t || !on) return;
  if (segKey(el)) segWas.set(segKey(el), { i: btns.indexOf(on), at: performance.now() });
  t.select(on, { silent: true });
}
const segWraps = el => { const b = $$(':scope > button', el); el.classList.toggle('wraps', b.some(x => Math.abs(x.offsetTop - b[0].offsetTop) > 4)); };  // on two lines: no pill, the one that's on is filled as before
const segSizes = new ResizeObserver(es => es.forEach(e => segWraps(e.target)));
const segOn = new MutationObserver(ms => new Set(ms.filter(m => m.target.parentElement?.classList.contains('seg')).map(m => m.target.parentElement)).forEach(segFollow));

function moveIn(root) {
  for (const el of [...(root.matches?.(MOVED) ? [root] : []), ...$$(MOVED, root)]) {
    if (el.matches('.switch')) moveSwitch(el);
    else if (el.matches('.seg')) moveSeg(el);
    else if (el.dataset.tu) TobiUI.init(el);
    else TobiUI.magnetic(el);
  }
}
new MutationObserver(ms => {
  const seen = new Set();
  for (const m of ms) {
    for (const n of m.addedNodes) if (n.nodeType === 1 && n.isConnected) seen.add(n);
    if (m.removedNodes.length && m.target.isConnected && m.target.matches?.('.switch, .switch > span, .seg')) seen.add(m.target.closest('.switch, .seg'));
  }
  seen.forEach(moveIn);
}).observe(document.documentElement, { childList: true, subtree: true });
moveIn(document);

// a menu grows out of the button (or the place) that opened it, and goes back into it
function menuOpens(m, anchor) {
  requestAnimationFrame(() => {
    if (!m.isConnected) return;
    fitPop(m);
    const a = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: anchor.x, right: anchor.x, top: anchor.y, bottom: anchor.y }, r = m.getBoundingClientRect();
    const at = (v, max) => Math.max(0, Math.min(max, v));
    m.style.transformOrigin = `${at((a.left + a.right) / 2 - r.left, r.width)}px ${at((a.top + a.bottom) / 2 - r.top, r.height)}px`;
    const M = TobiUI.motion.menu, less = TobiUI.reduced();
    m.animate([less ? { opacity: 0 } : { opacity: 0, scale: M.scale }, less ? { opacity: 1 } : { opacity: 1, scale: 1 }], { duration: M.open, easing: `cubic-bezier(${TobiUI.motion.easing.out})` });
  });
}
function menuCloses(m) {  // it's gone for the page at once (no longer a .menu); what's seen fades back
  m.classList.replace('menu', 'menu-out'); m.removeAttribute('role'); m.inert = true;
  const M = TobiUI.motion.menu, less = TobiUI.reduced();
  m.animate([{ opacity: 1, scale: 1 }, less ? { opacity: 0 } : { opacity: 0, scale: M.scale }], { duration: M.close, easing: `cubic-bezier(${TobiUI.motion.easing.in})`, fill: 'forwards' })
    .finished.catch(() => { }).then(() => m.remove());
}

// a window dragged across the page leans the way it goes: call the result with each pointermove
function leans(el) {
  const t = TobiUI.tilt(el, { drag: false, max: 6 });
  let x = null, at = 0;
  return e => { if (x != null) t.push((e.clientX - x) / Math.max(1, e.timeStamp - at)); x = e.clientX; at = e.timeStamp; };
}
