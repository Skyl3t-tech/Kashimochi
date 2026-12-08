// Touch screens: a long press opens the same menu as a right-click (song tiles, queue rows, tags…). Android's
// browsers already turn a long press into a right-click; iPhones and iPads don't, so it's made here, once per press,
// only when the browser didn't do it itself. The click that follows the press is swallowed.
(() => {
  if (!('ontouchstart' in window)) return;
  let timer = null, start = null, fired = false, native = false;
  const cancel = () => { clearTimeout(timer); timer = null; };
  document.addEventListener('contextmenu', e => { if (!e.isTrusted) return; native = true; }, true);
  document.addEventListener('touchstart', e => {
    if (e.touches.length !== 1) return cancel();
    const t = e.touches[0];
    start = { x: t.clientX, y: t.clientY, el: e.target };
    fired = false; native = false;
    cancel();
    timer = setTimeout(() => {
      timer = null;
      if (native) return;  // the browser opened it already
      fired = true;
      start.el.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: start.x, clientY: start.y, button: 2 }));
      navigator.vibrate?.(10);
    }, 550);
  }, { passive: true });
  document.addEventListener('touchmove', e => {
    if (!start || !timer) return;
    const t = e.touches[0];
    if (Math.hypot(t.clientX - start.x, t.clientY - start.y) > 10) cancel();
  }, { passive: true });
  document.addEventListener('touchend', cancel, { passive: true });
  document.addEventListener('touchcancel', cancel, { passive: true });
  document.addEventListener('click', e => { if (fired) { fired = false; e.stopPropagation(); e.preventDefault(); } }, true);
})();
