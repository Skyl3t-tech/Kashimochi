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
        <span class="grow"><b class="st-take-name" title="${tr('Double-click to rename')}">${esc(t.label || new Date(t.created * 1000).toLocaleString(uiLocale()))}</b><span class="faint"> · ${fmtTime(t.duration || 0)} · ${tr('at')} ${fmtTime(t.start || 0)}</span>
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
        const b = $('.st-take-name', row), inp = Object.assign(document.createElement('input'), { className: 'st-take-ren', value: t.label || '', placeholder: new Date(t.created * 1000).toLocaleString(uiLocale()), maxLength: 80 });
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
    if (one) {  // sung takes: each a take of the track, where they overlap the last recorded is used
      const c = takesFor(ln.key);
      for (const t of list.filter(x => x.kind !== 'import').sort((a, b) => a.created - b.created)) { const tk = takeRow(c, t); takePlace(ln.key, tk, tk.lo, tk.hi); }
    }
    for (const t of one ? list.filter(x => x.kind === 'import') : list) {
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
        (ST.proj.comps || []).forEach(c => { c.takes = c.takes.filter(x => x.take !== t.name); });
        sel.delete(t.name);
      } catch (e) { toast(e.message, 'bad'); }
    }
    drawStudio(); saveProject(); draw();
    toast(list.length === 1 ? tr('Take deleted.') : tr('{n} takes deleted.').replace('{n}', list.length));
  };
  draw();
}

// ---------- versions: named copies of the project ("Final", "Version for Mum"); the one you're on keeps your changes ----------
// Each version is the whole project (tracks, clips, effects, volume lines, the loop); the takes and the song's melody
// are shared by all of them. Opening another version opens the Studio again on it.
function versionsSheet() {
  const sh = sheet(`<h2>${tr('Versions')}</h2><div class="faint" style="margin-top:4px">${tr('Named copies of this project, to try things and switch back. The version you\'re on keeps your changes as you work; the takes and the melody are shared by all of them.')}</div>
    <div id="vs-list" class="st-takes"></div>
    <div class="row" style="gap:8px;margin-top:14px"><input id="vs-name" class="input" style="flex:1;width:auto" maxlength="60" placeholder="${tr('Name of a new version, like Final')}">
      <button class="btn primary" id="vs-new">${icon('plus', 16)} ${tr('Save as a new version')}</button></div>
    <div class="actions"><button class="btn" data-close>${tr('Close')}</button></div>`, { wide: true });
  const v = () => ST.versions || { current: null, items: [] };
  const draw = () => {
    const list = v().items;
    $('#vs-list', sh.el).innerHTML = list.length ? list.map(x => {
      const cur = x.name === v().current;
      return `<div class="st-take-item ${cur ? 'sel' : ''}" data-n="${esc(x.name)}">
        <span class="st-take-ic">${icon(cur ? 'check' : 'copy', 15)}</span>
        <span class="grow"><b>${esc(x.name)}</b><span class="faint"> · ${new Date(x.saved * 1000).toLocaleString(uiLocale())}</span>${cur ? `<span class="chip on st-take-use">${tr('You\'re on this one')}</span>` : ''}</span>
        ${cur ? '' : `<button class="btn tonal small" data-open>${tr('Open')}</button>`}
        <button class="icon-btn" data-ren title="${tr('Rename')}">${icon('edit', 16)}</button>
        ${cur ? '' : `<button class="icon-btn" data-del title="${tr('Delete')}">${icon('trash', 16)}</button>`}</div>`;
    }).join('') : `<div class="faint" style="padding:14px 0">${tr('No versions yet. Name this one below to keep it, then try things in a copy.')}</div>`;
    $$('.st-take-item', sh.el).forEach(row => {
      const name = row.dataset.n;
      if ($('[data-open]', row)) $('[data-open]', row).onclick = async () => {
        try {
          clearTimeout(projT); await api('studio_save', { id: ST.id, project: ST.proj });  // the one you're on, as it is now
          await api('studio_version_open', { id: ST.id, name });
          sh.close(); if (ST.playing) studioPause(); pageStudio({ id: ST.id });
          toast(tr('Version opened: {name}').replace('{name}', name));
        } catch (e) { toast(e.message, 'bad'); }
      };
      $('[data-ren]', row).onclick = () => {
        const b = $('b', row), inp = Object.assign(document.createElement('input'), { className: 'st-take-ren', value: name, maxLength: 60 });
        b.replaceWith(inp); inp.focus(); inp.select();
        let done = false;
        const save = async keep => {
          if (done) return; done = true;
          if (keep && inp.value.trim() && inp.value.trim() !== name) {
            try { ST.versions = await api('studio_version_rename', { id: ST.id, name, new: inp.value }); } catch (e) { toast(e.message, 'bad'); }
          }
          draw(); verName();
        };
        inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') save(true); if (e.key === 'Escape') { e.preventDefault(); save(false); } };
        inp.onblur = () => save(true);
      };
      if ($('[data-del]', row)) $('[data-del]', row).onclick = async () => {
        if (!(await confirmSheet(tr('Delete this version?'), name, tr('Delete'), true))) return;
        try { ST.versions = await api('studio_version_delete', { id: ST.id, name }); draw(); } catch (e) { toast(e.message, 'bad'); }
      };
    });
  };
  const make = async () => {
    const name = $('#vs-name', sh.el).value.trim(); if (!name) return $('#vs-name', sh.el).focus();
    if (v().items.some(x => x.name === name) && !(await confirmSheet(tr('Replace this version?'), tr('{name} becomes a copy of the project as it is now.').replace('{name}', name), tr('Replace'), true))) return;
    try {
      clearTimeout(projT); await api('studio_save', { id: ST.id, project: ST.proj });
      ST.versions = await api('studio_version_new', { id: ST.id, name, project: ST.proj, first: tr('First version') });
      $('#vs-name', sh.el).value = ''; draw(); verName();
      toast(tr('Saved as {name}. You\'re on it now: your changes go into it.').replace('{name}', name));
    } catch (e) { toast(e.message, 'bad'); }
  };
  $('#vs-new', sh.el).onclick = make;
  $('#vs-name', sh.el).onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') make(); };
  draw();
}
function verName() {  // the version's name under the song's title
  const a = $('.page.studio .song-head .artist'); if (!a) return;
  $('.st-vername', a)?.remove();
  if (ST.versions?.current) a.insertAdjacentHTML('beforeend', `<span class="st-vername"> · ${esc(ST.versions.current)}</span>`);
}
