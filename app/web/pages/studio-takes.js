// Studio: the song's takes (everything recorded or brought in for it), in a sheet. Part of the window's scripts (index.html loads them in order; they share one global scope).
// Tick several, then add them as one track (each where it was sung) or as a track each, or delete them. A locked
// take can't be deleted (here or on the Takes page) until it's unlocked. ▶ plays a take on its own.
function studioTakesSheet() {
  const sel = new Set();
  let audio = null, playing = null;
  const stop = () => { audio?.pause(); audio = null; playing = null; };
  const sh = sheet(`<h2>${tr('Takes')}</h2><div class="faint" style="margin-top:4px">${tr('Everything recorded or brought in for this song. Tick takes to add them to the Studio or delete them; a locked take can\'t be deleted.')}</div>
    <div id="tk-list" class="st-takes"></div>
    <div class="actions st-takes-act">
      <label class="row" style="gap:6px;margin-right:auto"><input type="checkbox" id="tk-all"> ${tr('All')}</label>
      <button class="btn danger" id="tk-del" disabled>${icon('trash', 16)} ${tr('Delete')}</button>
      <button class="btn tonal" id="tk-sep" disabled>${tr('Add as separate tracks')}</button>
      <button class="btn primary" id="tk-one" disabled>${tr('Add as one track')}</button></div>`, { wide: true, onClose: stop });
  const takes = () => ST.d.takes.filter(t => t.kind !== 'mix');
  const usedBy = name => ST.proj.layers.filter(l => l.take === name).length;
  const draw = () => {
    const list = takes();
    for (const n of [...sel]) if (!list.some(t => t.name === n)) sel.delete(n);
    $('#tk-list', sh.el).innerHTML = list.length ? list.map(t => {
      const u = usedBy(t.name);
      return `<div class="st-take-item ${sel.has(t.name) ? 'sel' : ''}" data-n="${esc(t.name)}">
        <input type="checkbox" ${sel.has(t.name) ? 'checked' : ''}>
        <button class="icon-btn" data-play title="${tr('Play this take')}">${icon(playing === t.name ? 'stop' : 'play', 16)}</button>
        <span class="st-take-ic">${icon(t.kind === 'import' ? 'music' : 'record', 15)}</span>
        <span class="grow"><b class="st-take-name" title="${tr('Double-click to rename')}">${esc(t.label || new Date(t.created * 1000).toLocaleString())}</b><span class="faint"> · ${fmtTime(t.duration || 0)} · ${tr('at')} ${fmtTime(t.start || 0)}</span>
          ${u ? `<span class="chip on st-take-use">${tr('In the Studio')}${u > 1 ? ' ×' + u : ''}</span>` : ''}</span>
        <button class="icon-btn" data-ren title="${tr('Rename')}">${icon('edit', 16)}</button>
        <button class="icon-btn ${t.locked ? 'on' : ''}" data-lock title="${t.locked ? tr('Locked: click to unlock') : tr('Lock: keep it from being deleted')}">${icon(t.locked ? 'lock' : 'unlock', 16)}</button></div>`;
    }).join('') : `<div class="faint" style="padding:14px 0">${tr('No takes yet: record one with R.')}</div>`;
    const n = sel.size, lockedSel = [...sel].filter(x => takes().find(t => t.name === x)?.locked).length;
    $('#tk-one', sh.el).disabled = $('#tk-sep', sh.el).disabled = !n;
    $('#tk-del', sh.el).disabled = !n || lockedSel === n;
    $('#tk-all', sh.el).checked = n > 0 && n === list.length;
    $$('.st-take-item', sh.el).forEach(row => {
      const name = row.dataset.n, t = takes().find(x => x.name === name);
      $('input', row).onchange = e => { e.target.checked ? sel.add(name) : sel.delete(name); draw(); };
      $('[data-lock]', row).onclick = async () => {
        try { Object.assign(t, await api('take_lock', { name, on: !t.locked })); if (!t.locked) delete t.locked; draw(); } catch (e) { toast(e.message, 'bad'); }
      };
      const rename = () => {
        const b = $('.st-take-name', row), inp = Object.assign(document.createElement('input'), { className: 'st-take-ren', value: t.label || '', placeholder: new Date(t.created * 1000).toLocaleString(), maxLength: 80 });
        b.replaceWith(inp); inp.focus(); inp.select();
        let done = false;
        const save = async keep => {
          if (done) return; done = true;
          if (keep && inp.value.trim() !== (t.label || '')) {
            try { const r = await api('take_rename', { name, label: inp.value }); if (r.label) t.label = r.label; else delete t.label; }
            catch (e) { toast(e.message, 'bad'); }
          }
          draw();
        };
        inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') save(true); if (e.key === 'Escape') { e.preventDefault(); save(false); } };
        inp.onblur = () => save(true);
      };
      $('[data-ren]', row).onclick = rename;
      $('.st-take-name', row).ondblclick = rename;
      $('[data-play]', row).onclick = () => {
        const was = playing; stop();
        if (was !== name) { audio = new Audio(media(t.url)); audio.onended = () => { stop(); draw(); }; audio.play().catch(() => { }); playing = name; }
        draw();
      };
    });
  };
  $('#tk-all', sh.el).onchange = e => { sel.clear(); if (e.target.checked) takes().forEach(t => sel.add(t.name)); draw(); };
  const chosen = () => takes().filter(t => sel.has(t.name)).sort((a, b) => (a.start || 0) - (b.start || 0));
  const add = async one => {
    stop();
    const list = chosen(); if (!list.length) return;
    snapshot();
    let ln = one ? newLane(list.length > 1 ? tr('Takes') : null) : null;
    for (const t of list) {
      const l = await api('studio_layer', { id: ST.id, take: t.name, name: tr('Layer') });
      if (t.kind === 'import') l.stereo = true;
      const lane = one ? ln : newLane(t.label || null);
      l.lane = lane.key; l.name = lane.name;
      for (const k of LANE_KEYS) l[k] = lane[k];
      ST.proj.layers.push(l);
    }
    sh.close(); drawStudio(); saveProject(); await loadBuffers();
    toast(list.length === 1 ? tr('Take added.') : (one ? tr('{n} takes added on one track.') : tr('{n} takes added, a track each.')).replace('{n}', list.length));
  };
  $('#tk-one', sh.el).onclick = () => add(true);
  $('#tk-sep', sh.el).onclick = () => add(false);
  $('#tk-del', sh.el).onclick = async () => {
    const list = chosen().filter(t => !t.locked), skipped = chosen().length - list.length;
    const inUse = list.filter(t => usedBy(t.name)).length;
    const text = (inUse ? tr('Takes used in the Studio lose their clips there too.') + ' ' : '')
      + (skipped ? tr('Locked takes stay: {n}.').replace('{n}', skipped) + ' ' : '') + tr('This can\'t be undone.');
    if (!(await confirmSheet(list.length === 1 ? tr('Delete this take?') : tr('Delete {n} takes?').replace('{n}', list.length), text, tr('Delete'), true))) return;
    stop();
    for (const t of list) {
      try {
        await api('delete_take', { name: t.name });
        ST.d.takes = ST.d.takes.filter(x => x.name !== t.name);
        ST.proj.layers = ST.proj.layers.filter(l => l.take !== t.name);
        ST.proj.comps = (ST.proj.comps || []).filter(c => c.take !== t.name);
        sel.delete(t.name);
      } catch (e) { toast(e.message, 'bad'); }
    }
    drawStudio(); saveProject(); draw();
    toast(list.length === 1 ? tr('Take deleted.') : tr('{n} takes deleted.').replace('{n}', list.length));
  };
  draw();
}
