// Studio: automation, a volume line drawn over a track. Part of the window's scripts (index.html loads them in order; they share one global scope).
// x.auto = [[song time, dB], ...] on a track (a lane, the music or the singer): the track's level follows the line,
// in a straight line (in gain) between points, the first point's level before it and the last one's after it.
// -36 dB at the bottom = silent; 0 dB = as the track's own volume. The exported mix follows the same line
// (features/studio/fx.py studio_auto). The ⌇ button in a track's head shows the line to edit: click adds a point
// (and drags it), drag a point to move it (on the grid; Alt for free), double-click or right-click a point removes it.
const AUTO_TOP = 6, AUTO_FLOOR = -36;
const autoGain = db => db <= AUTO_FLOOR ? 0 : Math.pow(10, Math.min(AUTO_TOP, db) / 20);
function autoAt(pts, t) {  // the gain at song time t (as the ramps make it)
  if (!pts?.length) return 1;
  if (t <= pts[0][0]) return autoGain(pts[0][1]);
  for (let i = 1; i < pts.length; i++) {
    const [t1, d1] = pts[i]; if (t > t1) continue;
    const [t0, d0] = pts[i - 1], g0 = autoGain(d0), g1 = autoGain(d1);
    return t1 - t0 < 1e-4 ? g1 : g0 + (g1 - g0) * (t - t0) / (t1 - t0);
  }
  return autoGain(pts[pts.length - 1][1]);
}
// a gain node following the line, from song time `from` heard at audio time t0
function autoNode(ctx, x, from, t0) {
  const g = ctx.createGain(), pts = x.auto;
  if (!pts?.length) return g;
  const when = s => t0 + (s - from);
  g.gain.setValueAtTime(autoAt(pts, Math.max(0, from)), Math.max(ctx.currentTime, when(Math.max(0, from))));
  for (const [t, db] of pts) if (t > from) g.gain.linearRampToValueAtTime(autoGain(db), when(t));
  return g;
}
// ---------- drawing and editing ----------
const autoKeyOf = x => x === ST.proj.music ? 'music' : x === ST.proj.singer ? 'singer' : x.key;
const autoTrack = key => key === 'music' ? ST.proj.music : key === 'singer' ? ST.proj.singer : laneObj(key);
function autoSvg(x, key, W) {
  const on = ST.autoOn?.has(key), pts = x?.auto || [];
  if (!on && !pts.length) return '';
  const h = laneH(key), y = db => (4 + (AUTO_TOP - Math.max(AUTO_FLOOR, db)) / (AUTO_TOP - AUTO_FLOOR) * (h - 8)).toFixed(1), X = t => (t * ST.pps).toFixed(1);
  const line = pts.length ? `M0,${y(pts[0][1])} ` + pts.map(([t, d]) => `L${X(t)},${y(d)}`).join(' ') + ` L${W},${y(pts[pts.length - 1][1])}` : `M0,${y(0)} L${W},${y(0)}`;
  return `<svg class="st-auto ${on ? 'on' : ''}" data-auto="${esc(key)}" width="${W}" height="${h}">
    ${on ? `<line class="zero" x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/>` : ''}<path d="${line}"/>
    ${on ? pts.map(([t, d], i) => `<circle data-p="${i}" cx="${X(t)}" cy="${y(d)}" r="5"><title>${fmtTime(t)} · ${d <= AUTO_FLOOR ? tr('silent') : (d > 0 ? '+' : '') + d + ' dB'}</title></circle>`).join('') : ''}</svg>`;
}
function autoToggle(key) {
  ST.autoOn ||= new Set();
  ST.autoOn.has(key) ? ST.autoOn.delete(key) : ST.autoOn.add(key);
  drawStudio();
}
function autoSet(key, pts) {
  const x = autoTrack(key); if (!x) return;
  if (pts.length) x.auto = pts; else delete x.auto;
  if (x.key) laneOf(key).forEach(l => { if (pts.length) l.auto = pts; else delete l.auto; });  // the clips carry it for the export
}
function autoBind() {
  $$('#st-heads [data-autob]').forEach(b => b.onclick = () => { const h = b.closest('.st-head'); autoToggle(h.dataset.lane || (h.hasAttribute('data-singer') ? 'singer' : 'music')); });
  $$('#st-canvas svg.st-auto.on').forEach(svg => {
    const key = svg.dataset.auto, x = autoTrack(key); if (!x) return;
    const h = laneH(key), cur = () => $(`#st-canvas svg.st-auto[data-auto="${CSS.escape(key)}"]`) || svg, box = () => cur().getBoundingClientRect();
    const redraw = () => { const el = cur(); el.outerHTML = autoSvg(x, key, +el.getAttribute('width')); };  // just the line, while dragging
    const dbAt = cy => { const d = AUTO_TOP - (cy - 4) / (h - 8) * (AUTO_TOP - AUTO_FLOOR); return d <= AUTO_FLOOR + 0.5 ? AUTO_FLOOR : Math.round(Math.min(AUTO_TOP, d) * 2) / 2; };
    const drag = (i, e) => {
      const pts = x.auto.map(p => [...p]);
      const mv = ev => {
        const r = box(), lo = i > 0 ? pts[i - 1][0] + 0.01 : 0, hi = i < pts.length - 1 ? pts[i + 1][0] - 0.01 : ST.dur;
        pts[i] = [Math.max(lo, Math.min(hi, snap((ev.clientX - r.left) / ST.pps, 4, ev.altKey))), dbAt(ev.clientY - r.top)];
        autoSet(key, pts); redraw();
      };
      const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); drawStudio(); studioRefresh(); };
      addEventListener('pointermove', mv); addEventListener('pointerup', up);
      mv(e);
    };
    svg.onpointerdown = e => {
      if (e.button !== 0) return;
      e.preventDefault(); e.stopPropagation(); snapshot();
      const c = e.target.closest('circle');
      if (c) return drag(+c.dataset.p, e);
      const r = box(), t = snap((e.clientX - r.left) / ST.pps, 4, e.altKey), pts = (x.auto || []).map(p => [...p]);
      if (!pts.length) pts.push([0, 0]);  // the first point: the line starts level, at the track's own volume
      pts.push([t, dbAt(e.clientY - r.top)]); pts.sort((a, b) => a[0] - b[0]);
      autoSet(key, pts); redraw();
      drag(x.auto.findIndex(p => p[0] === t), e);
    };
    svg.ondblclick = e => { const c = e.target.closest('circle'); if (!c) return; snapshot(); autoSet(key, x.auto.filter((_, i) => i !== +c.dataset.p)); drawStudio(); studioRefresh(); };
    svg.oncontextmenu = e => {
      e.preventDefault(); e.stopPropagation();
      const c = e.target.closest('circle');
      if (c) { snapshot(); autoSet(key, x.auto.filter((_, i) => i !== +c.dataset.p)); drawStudio(); studioRefresh(); return; }
      menu({ x: e.clientX, y: e.clientY }, [
        { icon: 'close', label: tr('Clear the volume line'), run: () => { snapshot(); autoSet(key, []); drawStudio(); studioRefresh(); } },
        { icon: 'check', label: tr('Done drawing'), run: () => autoToggle(key) }]);
    };
  });
}
