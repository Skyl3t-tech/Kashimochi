// Rows of songs in an order (the queue, a playlist), and rows that go away. Part of the window's scripts
// (index.html loads them in order; they share one global scope).
// - a row is dragged by its handle, or moved with its arrows (Tobi UI's lift; the up and down keys on the handle too)
// - on a touch screen a row is swiped to the left for its buttons; its ⋯ opens the same ones without swiping
// - what's deleted goes off to the horizon while the others close up (Tobi UI's collapse)
const touchScreen = () => matchMedia('(pointer: coarse)').matches;
const horizons = new WeakSet();  // the rows on their way out

// a row, a tile or a card that was just deleted
async function rowGoes(el) {
  if (!el?.isConnected || horizons.has(el)) return;
  horizons.add(el);
  if (el.contains(document.activeElement)) document.activeElement.blur();
  await TobiUI.collapse(el, { look: 'horizon' }).play();
  el.remove();
}
const tileGoes = id => rowGoes($(`#main .song-tile[data-id="${CSS.escape(String(id))}"]`));

// extra: more under the title or before the buttons; sing: a press on the title sings it
function songRow(s, i, n, { under = '', tag = '', sing = false, rm }) {
  const swipe = touchScreen(), arrows = `<button class="icon-btn" data-up title="Move up" ${i ? '' : 'disabled'}>↑</button><button class="icon-btn" data-down title="Move down" ${i < n - 1 ? '' : 'disabled'}>↓</button>`;
  return `<div class="q-item ${swipe ? 'tu-swipe' : ''}" data-id="${esc(s.id)}" ${swipe ? 'data-tu="swipe"' : ''}>
    <button class="icon-btn q-grip" data-grip title="${tr('Drag to move')}">${icon('grip', 18)}</button>
    <div class="q-row ${swipe ? 'tu-swipe-row' : ''}"><span class="mono faint q-n">${i + 1}</span>
      <div class="q-cover" style="${s.cover ? `background-image:url('${media(s.cover)}')` : ''}"></div>
      <div class="q-t" ${sing ? 'data-sing' : ''}><b class="notr">${nmH(s)}</b><div class="faint notr">${nmH(s, 'artist')}</div>${under}</div>
      ${tag}${swipe ? `<button class="icon-btn" data-actions title="More">${icon('more', 18)}</button>` : `${arrows}<button class="icon-btn" data-rm title="${rm}">${icon('close', 16)}</button>`}</div>
    ${swipe ? `<div class="tu-swipe-actions">${arrows}<button class="tu-danger" data-rm>${tr('Remove')}</button></div>` : ''}</div>`;
}
// save(ids): the new order; empty(): the last one is gone
function bindSongRows(list, { save, empty }) {
  if (!list) return;
  const rows = () => $$(':scope > .q-item', list).filter(r => !horizons.has(r));
  const changed = () => {
    const all = rows();
    all.forEach((r, i) => { $('.q-n', r).textContent = i + 1; $('[data-up]', r).disabled = !i; $('[data-down]', r).disabled = i === all.length - 1; });
    save(all.map(r => r.dataset.id));
  };
  TobiUI.lift(list);
  list.addEventListener('tu:move', changed);
  rows().forEach(r => {
    const step = d => {
      const all = rows(), to = all[all.indexOf(r) + d]; if (!to) return;
      const was = [r, to].map(x => x.getBoundingClientRect().top);
      d < 0 ? to.before(r) : to.after(r);
      changed();
      if (TobiUI.reduced()) return;
      [r, to].forEach((x, i) => x.animate([{ translate: `0 ${was[i] - x.getBoundingClientRect().top}px` }, { translate: '0 0' }],
        { duration: TobiUI.motion.duration.base * TobiUI.motion.lift.pace, easing: `cubic-bezier(${TobiUI.motion.easing.out})` }));
    };
    $('[data-up]', r).onclick = () => step(-1);
    $('[data-down]', r).onclick = () => step(1);
    $('[data-rm]', r).onclick = async () => {
      const gone = rowGoes(r);  // counted out at once, whatever is pressed next
      changed();
      await gone;
      if (list.isConnected && !rows().length) empty();
    };
  });
}
// a number that rolls to its new value (Tobi UI's odometer) inside a translated text: "{n} due"
function rollIn(el, text, n, from = 0) {
  if (!el) return;
  const [before, after = ''] = tr(text.replace('{n}', n)).split(String(n));
  let o = el._roll;
  if (!o || !el.contains(o.el)) {
    el.classList.add('notr');
    el.innerHTML = '<span></span><span class="roll"></span><span></span>';
    o = el._roll = { el: el.children[1] };
    o.roll = TobiUI.odometer(o.el, { value: from, format: String });
  }
  el.children[0].textContent = before; el.children[2].textContent = after;
  requestAnimationFrame(() => o.roll.set(n));
}
// a check mark that draws itself: something is finished
const doneCheck = () => { requestAnimationFrame(() => requestAnimationFrame(() => $$('.done-check input:not(:checked)').forEach(i => { i.checked = true; })));
  return '<span class="tu-check done-check" data-tu="check" aria-hidden="true"><input type="checkbox" tabindex="-1"></span>'; };
