// Expandable banners (docs/DESIGN.md rule). Part of the window's scripts (index.html loads them in order).
// A banner shows its title; a small + in its corner opens it, the same button (now −) closes it. Whether each one
// is open is remembered on this computer.
// def: open or not before the person has chosen (most banners start closed; a list of work in progress starts open)
const xbOpen = (id, v, def = false) => { const k = 'lyricards.xb.' + id; try { if (v === undefined) { const g = localStorage.getItem(k); return g === null ? def : g === '1'; } localStorage.setItem(k, v ? '1' : '0'); } catch (e) { } return v === undefined ? def : !!v; };
function xbanner(id, title, body, def = false) {
  const open = xbOpen(id, undefined, def);
  return `<div class="xbanner card ${open ? 'open' : ''}" data-xb="${esc(id)}">
    <div class="xb-head"><b>${title}</b><button class="icon-btn xb-toggle" title="${open ? tr('Show less') : tr('Show more')}">${icon(open ? 'minus' : 'plus', 18)}</button></div>
    <div class="xb-body">${body}</div></div>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('.xb-toggle'); if (!b) return;
  const box = b.closest('.xbanner'), open = !box.classList.contains('open');
  box.classList.toggle('open', open); xbOpen(box.dataset.xb, open);
  b.innerHTML = icon(open ? 'minus' : 'plus', 18); b.title = open ? tr('Show less') : tr('Show more');
});
