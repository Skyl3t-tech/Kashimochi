// Tag suggestions. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- tag suggestions
// Under a tag field: the tags you already use (matching what's typed, most used first). Click or Enter adds one;
// the × deletes that tag from every song, after asking.
function tagSuggest(input, pick, current, onDelete) {
  let box = null, at = -1;
  const all = () => {
    const n = {};
    (S.songs || []).forEach(x => (x.tags || []).forEach(t => n[t] = (n[t] || 0) + 1));
    return Object.entries(n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  };
  const close = () => { box?.remove(); box = null; at = -1; };
  const draw = () => {
    const q = input.value.trim().toLowerCase(), have = current();
    const list = all().filter(([t]) => !have.includes(t) && (!q || t.toLowerCase().includes(q))).slice(0, 12);
    if (!list.length) return close();
    if (!box) { box = document.createElement('div'); box.className = 'tag-sug'; document.body.appendChild(box); }
    const r = input.getBoundingClientRect();
    Object.assign(box.style, { left: r.left + 'px', top: (r.bottom + 4) + 'px', width: r.width + 'px' });
    at = Math.min(at, list.length - 1);
    box.innerHTML = list.map(([t, n], i) => `<div class="tag-sug-row ${i === at ? 'on' : ''}" data-t="${esc(t)}"><span class="notr">${esc(t)}</span><span class="faint mono">${n}</span>
      <button class="icon-btn" data-del title="${tr('Delete this tag from every song')}">${icon('close', 14)}</button></div>`).join('');
    $$('.tag-sug-row', box).forEach(row => row.onmousedown = async e => {
      e.preventDefault();  // keep the focus in the field
      const t = row.dataset.t;
      if (e.target.closest('[data-del]')) {
        const n = all().find(x => x[0] === t)?.[1] || 0;
        close();
        if (!await confirmSheet(tr('Delete the tag "{x}"?').replace('{x}', t), tr('It comes off {n} songs. The songs stay.').replace('{n}', n), tr('Delete'), true)) return;
        await call('rename_tag', { old: t, new: '' });
        (S.songs || []).forEach(x => { if (x.tags) x.tags = x.tags.filter(y => y !== t); });
        onDelete?.(t); toast(tr('Tag deleted.'));
        return;
      }
      pick(t); close(); input.focus();
    });
  };
  input.addEventListener('focus', draw); input.addEventListener('click', () => box || draw());
  input.addEventListener('input', () => { at = -1; draw(); });
  input.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== input) close(); }, 150));
  input.addEventListener('keydown', e => {
    if (!box) return;
    const rows = $$('.tag-sug-row', box);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = Math.max(-1, Math.min(rows.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1))); draw(); }
    else if (e.key === 'Enter' && at >= 0 && rows[at]) { e.preventDefault(); e.stopImmediatePropagation(); pick(rows[at].dataset.t); close(); }
    else if (e.key === 'Escape') { e.stopPropagation(); close(); }
  }, true);
  const obs = new MutationObserver(() => { if (!input.isConnected) { close(); obs.disconnect(); } });
  obs.observe(document.body, { childList: true, subtree: true });
}
