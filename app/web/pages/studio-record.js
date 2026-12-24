// Studio: recording a layer, the timeline's own rows, word timings. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------- recording a new layer ----------
// The mix plays from where you are (a bar earlier with a count-in) while the microphone records; the new take
// becomes a layer at that place. From a section's menu: that section only (it stops at the section's end).
async function studioRecStart(opts = {}) {
  if (!S.mic && !(await micOn())) return;
  if (ST.playing) studioPause();
  // with the loop on (and no section asked for): round and round the loop, every time round kept as a take
  const loopRec = opts.from == null && opts.to == null && ST.loop?.on && ST.loop.b - ST.loop.a >= 1;
  const from = loopRec ? ST.loop.a : opts.from ?? ST.t, b = beatLen(from), pre = ST.countin && b ? meter().bpb * b : 0;
  const lead = loopRec ? Math.max(pre, loopLead()) : pre;  // round the loop: its run-up comes first time round too
  const recFrom = Math.max(0, from - lead);  // the take starts here (the count-in is trimmed off)
  const playFrom = from - lead;              // below 0: the count-in plays before the song
  const rec = ST.rec = { from, recFrom, stopAt: opts.to ?? null, t0: 0, started: false, loop: loopRec ? { a: ST.loop.a, b: ST.loop.b, passes: [] } : null };
  // the audio clock's time when the loop's start is heard, first time round (the next ones are added as it loops)
  const firstPass = () => { if (rec.loop) rec.loop.passes = [ST.start.ctx + (from - ST.start.t)]; };
  const markOn = () => { $('#s-rec').classList.add('on'); if (rec.loop) toast(tr('Recording round the loop: every time round is kept as a take. R or Space stops.')); };
  if (S.mic.native) {
    rec.native = true;
    rec.begin = async (start = Math.max(0, studioNow()), lead = 0) => {  // lead: playback starts this much after
      rec.started = true; rec.t0 = performance.now(); rec.recFrom = start;
      const ctx = studioCtx();
      try { await api('mic_record_start', { id: ST.id, start, lead, out_latency: (ctx.baseLatency || 0) + (ctx.outputLatency || 0) + lead }); }
      catch (e) { ST.rec = null; studioPause(); toast(e.message, 'bad'); }
    };
    if (playFrom >= 0) { await rec.begin(recFrom, STUDIO_LEAD); if (!ST.rec) return; studioPlay(playFrom, pre && lead); }
    else { rec.startAt = 0; studioPlay(playFrom, pre && lead); }
    firstPass();
    markOn();
    return;
  }
  const m = S.mic, mr = new MediaRecorder(m.rec.stream), chunks = [];
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  Object.assign(rec, { rec: mr, chunks });
  const lat = () => (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (ST.ctx?.baseLatency || 0) + (ST.ctx?.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
  if (playFrom >= 0) {
    mr.onstart = () => { rec.started = true; rec.t0 = performance.now(); rec.offset = lat(); studioPlay(playFrom, pre && lead); firstPass(); };
    mr.start(1000);
  } else {  // the count-in comes before the song: start writing when the song starts
    rec.startAt = 0;
    rec.begin = () => { rec.started = true; mr.onstart = () => { rec.t0 = performance.now(); rec.recFrom = Math.max(0, studioNow()); rec.offset = lat(); }; mr.start(1000); };
    studioPlay(playFrom, pre && lead); firstPass();
  }
  markOn();
}
function recPassNote() { toast(tr('Take {n}').replace('{n}', ST.rec.loop.passes.length)); }
async function studioRecStop() {
  const r = ST.rec; if (!r) return;
  ST.rec = null;
  if (r.loop) {  // only the time rounds sung right through are kept
    const end = ST.ctx?.currentTime ?? 0, L = r.loop.b - r.loop.a;
    r.loop.passes = r.loop.passes.filter(p => end >= p + L - 0.05);
    if (!r.loop.passes.length) r.loop = null;
  }
  $('#s-rec')?.classList.remove('on');
  if (ST.playing) { ST.t = Math.max(0, studioNow()); studioStopSources(); ST.playing = false; if ($('#st-pp')) $('#st-pp').innerHTML = icon('play', 26); }
  if (!r.started) return;
  const dur = (performance.now() - r.t0) / 1000;
  // the take starts at recFrom; what's before `from` (the count-in) is trimmed off
  // recorded again into a track: a new take of it, on top; else a track of its own, where the next ones go
  const keep = async t => {
    if (into && !laneObj(into).inst) return takeRecorded(t, r.from, into);
    const l = await addLayer(t.name, name, place, into);
    ST.arm = l.lane; drawStudio();
    toast(tr('New track added. Record again for another take of it; its ● button ends that.'));
  };
  const place = l => { const skip = Math.max(0, r.from - r.recFrom); return { at: r.from, trim_start: (l.trim_start || 0) + skip }; };
  const name = tr('Layer') + ' ' + (ST.proj.lanes.length + 1), into = ST.arm && laneObj(ST.arm) ? ST.arm : null;
  if (r.native) {
    if (dur < 1.5) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop'); if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn();
      takeReport(t);
      ST.d.takes.unshift(t);
      if (r.loop && await compFromTake(t, r, into)) return;
      await keep(t);
    } catch (e) { toast(e.message, 'bad'); }
    return;
  }
  if (r.rec.state !== 'inactive') { const done = new Promise(x => r.rec.onstop = x); r.rec.stop(); await done; }
  if (dur < 1) return toast('Too short to keep.');
  const type = r.rec.mimeType || 'audio/webm', ext = type.includes('mp4') ? '.m4a' : type.includes('ogg') ? '.ogg' : '.webm';
  toast('Saving the take…');
  try {
    const token = await upload(new File([new Blob(r.chunks, { type })], 'layer' + ext, { type }));
    const t = await api('save_take', { id: ST.id, token, start: r.recFrom, offset: r.offset, duration: dur });
    if (t.bleed > 0.25) bleedWarn();
    ST.d.takes.unshift(t);
    if (r.loop && await compFromTake(t, r, into)) return;
    await keep(t);
  } catch (e) { toast(e.message, 'bad'); }
}
document.addEventListener('keydown', e => {
  if (S.page !== 'studio' || e.target.closest('input,textarea,select') || $('.scrim')) return;
  const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
  if (notesKey(e)) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  if (e.code === 'Space') { e.preventDefault(); $('#st-pp').click(); }
  else if (mod && k === 'z') { e.preventDefault(); e.shiftKey ? stRedo() : stUndo(); }
  else if (mod && k === 'y') { e.preventDefault(); stRedo(); }
  else if (mod && k === 'c' && ST.selClip != null) { e.preventDefault(); clipCopy(ST.selClip); }
  else if (mod && k === 'v' && ST.clipboard) { e.preventDefault(); clipPaste(); }
  else if (mod && k === 'd' && ST.selClip != null) { e.preventDefault(); clipCopy(ST.selClip, true); clipPaste(ST.proj.layers[ST.selClip]); }
  else if (mod) return;
  else if (k === 'r') $('#s-rec').click();
  else if (k === 'm') $('#s-mic').click();
  else if (k === 'k') $('#st-click').click();
  else if (k === 'l') loopToggle();
  else if (k === 'f') $('#st-fs').click();
  else if (e.key === 'Escape' && ST.full && !$('.vlook-pop, .menu')) studioFull(false);
  else if (k === 'v') previewToggle();
  else if (k === 's') splitAt(ST.t);
  else if (e.key === 'Delete' || e.key === 'Backspace') {
    if (ST.selClip != null) deleteClip(ST.selClip);
    else return;
  }
  else if (e.key === 'Home') studioSeek(0);
  else return;
  e.stopImmediatePropagation();
}, true);

// ---------- the timeline's own rows: sections, the outro, lyric lines ----------
function bindTimeline() {
  // sections: drag to move; click for jump / record / rename / delete
  $$('#st-canvas .st-sec').forEach(el => {
    const outro = el.classList.contains('outro'), i = +el.dataset.i;
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const x0 = e.clientX, t0 = outro ? ST.meta.outro : ST.meta.sections[i].t; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        if (!moved && Math.abs(ev.clientX - x0) > 3) { moved = true; snapshot(); } if (!moved) return;
        const t = ev.altKey ? t0 + (ev.clientX - x0) / ST.pps : snapBeat(t0 + (ev.clientX - x0) / ST.pps); el.style.left = t * ST.pps + 'px';
        if (outro) ST.meta.outro = t; else ST.meta.sections[i].t = t;
      };
      el.onpointerup = ev => {
        el.onpointermove = el.onpointerup = null;
        if (moved) { if (!outro) ST.meta.sections.sort((a, b) => a.t - b.t); saveMeta(outro ? { outro: ST.meta.outro } : { sections: ST.meta.sections }); drawStudio(); return; }
        menu({ x: ev.clientX, y: ev.clientY }, outro ? [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.outro, true) }, { label: tr('No outro mark'), icon: 'close', danger: true, run: () => { snapshot(); ST.meta.outro = null; saveMeta({ outro: null }); drawStudio(); } }]
          : [{ label: tr('Jump here'), icon: 'play', run: () => studioSeek(ST.meta.sections[i].t, true) },
            { label: tr('Record this section'), icon: 'record', run: () => { ST.t = ST.meta.sections[i].t; studioRecStart({ from: ST.meta.sections[i].t, to: sectionEnd(i) }); } },
            { label: tr('Loop this section'), icon: 'loop', run: () => setLoop(ST.meta.sections[i].t, sectionEnd(i)) },
            { label: tr('Rename'), icon: 'edit', run: async () => { const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { snapshot(); ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } } },
            { label: tr('Delete'), icon: 'trash', danger: true, run: () => { snapshot(); ST.meta.sections.splice(i, 1); saveMeta({ sections: ST.meta.sections }); drawStudio(); } }]);
      };
    };
    el.ondblclick = async () => { if (outro) return; const n = await askText(tr('Section name'), ST.meta.sections[i].name); if (n) { snapshot(); ST.meta.sections[i].name = n; saveMeta({ sections: ST.meta.sections }); drawStudio(); } };
  });
  $$('#st-canvas .st-tempo').forEach(el => el.onclick = e => {
    e.stopPropagation(); const i = +el.dataset.i, x = ST.meta.tempos[i];
    menu({ x: e.clientX, y: e.clientY }, [
      { label: tr('Jump here'), icon: 'play', run: () => studioSeek(x.t, true) },
      { label: tr('Change the tempo…'), icon: 'edit', run: async () => { const v = await askText(tr('Tempo from here (BPM)'), String(x.bpm)); if (v && +v > 20) { snapshot(); x.bpm = +v; saveMeta({ tempos: ST.meta.tempos }); gridChanged(); } } },
      { label: tr('Delete'), icon: 'trash', danger: true, run: () => { snapshot(); ST.meta.tempos.splice(i, 1); saveMeta({ tempos: ST.meta.tempos }); gridChanged(); } }]);
  });
  $('.st-secs').onclick = e => { if (e.target.classList.contains('st-secs')) { const r = $('#st-canvas').getBoundingClientRect(); studioSeek((e.clientX - r.left) / ST.pps, true); } };
  // lyric lines: drag to move, edges to re-time, double-click to change the words
  $$('#st-canvas .st-line').forEach(el => {
    const l = ST.song.lines.find(x => x.idx === +el.dataset.idx); if (!l) return;
    el.oncontextmenu = e => { e.preventDefault(); lineMenu(l, e); };
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const o = { x: e.clientX, s: l.start, e: l.end, kt: JSON.stringify(l.kt || []) }; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (!moved && Math.abs(ev.clientX - o.x) > 3) { moved = true; snapshot(); } if (!moved) return;
        if (mode === 'move') { const s2 = snap(o.s + dt, 2, ev.altKey); l.start = s2; l.end = s2 + (o.e - o.s); }
        else if (mode === 'l') l.start = Math.min(o.e - 0.2, snap(o.s + dt, 2, ev.altKey));
        else l.end = Math.max(o.s + 0.2, snap(o.e + dt, 2, ev.altKey));
        el.style.left = l.start * ST.pps + 'px'; el.style.width = Math.max(8, (l.end - l.start) * ST.pps) + 'px';
      };
      el.onpointerup = () => {
        el.onpointermove = el.onpointerup = null;
        if (!moved) { studioSeek(l.start, true); return; }
        // the words go with the line (moved: shifted; stretched: spread again by the app)
        if (mode === 'move') { const d = l.start - o.s; l.kt = JSON.parse(o.kt).map(seg => seg.map(([a, b]) => [a + d, b + d])); }
        api('set_line_times', { id: ST.id, changes: [{ idx: l.idx, start: l.start, end: l.end }] }).then(() => mode === 'move' ? drawStudio() : refreshLines()).catch(err => toast(err.message, 'bad'));
      };
    };
    el.ondblclick = async () => {
      const t = await askText(tr('The words of this line'), l.text); if (t == null || t === l.text) return;
      snapshot();
      try { const r = await api('edit_line', { id: ST.id, idx: l.idx, text: t }); Object.assign(l, r); await refreshLines(); } catch (err) { toast(err.message, 'bad'); }
    };
  });
}
async function refreshLines() {
  try { const s = await api('song', { id: ST.id }); ST.song.lines = s.lines; S.song = s; ST.song = s; } catch (e) { }
  if (S.page === 'studio') drawStudio();
}
function lineMenu(l, e) {
  menu({ x: e.clientX, y: e.clientY }, [
    { label: tr('Jump here'), icon: 'play', run: () => studioSeek(l.start, true) },
    { label: tr('Change the words…'), icon: 'edit', run: () => $(`.st-line[data-idx="${l.idx}"]`)?.dispatchEvent(new MouseEvent('dblclick')) },
    ...(l.kt_hand ? [{ label: tr('Words back to automatic timing'), icon: 'undo', run: async () => { snapshot(); await api('set_word_times', { id: ST.id, idx: l.idx, words: null }); refreshLines(); } }] : [])]);
}

// ---------- the words of each line: when each one is sung (the karaoke fill) ----------
function wordSpans(l) {  // per seg: [start, end] or null (punctuation, spaces)
  return (l.segs || []).map((sg, si) => { const k = l.kt?.[si]; return k && k.length ? [k[0][0], k[k.length - 1][1]] : null; });
}
function wordsHtml(lines) {
  if (ST.pps < 25) return `<div class="faint st-empty-lane" style="padding:7px 12px">${tr('Zoom in to time the words.')}</div>`;
  return lines.map(l => wordSpans(l).map((w, si) => w ? `<div class="st-word ${l.kt_hand ? 'hand' : ''}" data-idx="${l.idx}" data-si="${si}" style="left:${w[0] * ST.pps}px;width:${Math.max(4, (w[1] - w[0]) * ST.pps)}px" title="${esc(l.segs[si].t)}"><span lang="${ST.song.song.lang}">${esc(l.segs[si].t)}</span><i class="edge l"></i><i class="edge r"></i></div>` : '').join('')).join('');
}
function bindWords() {
  $$('#st-canvas .st-word').forEach(el => {
    const l = ST.song.lines.find(x => x.idx === +el.dataset.idx), si = +el.dataset.si; if (!l) return;
    el.oncontextmenu = e => { e.preventDefault(); lineMenu(l, e); };
    el.onpointerdown = e => {
      if (e.button !== 0) return;
      const spans = wordSpans(l), w = spans[si], mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
      const prev = spans.slice(0, si).reverse().find(Boolean), next = spans.slice(si + 1).find(Boolean);
      const lo = prev ? prev[0] + 0.03 : l.start - 2, hi = next ? next[1] - 0.03 : l.end + 2;
      const o = { x: e.clientX, a: w[0], b: w[1] }; let moved = false;
      el.setPointerCapture(e.pointerId);
      el.onpointermove = ev => {
        const dt = (ev.clientX - o.x) / ST.pps; if (!moved && Math.abs(ev.clientX - o.x) > 2) { moved = true; snapshot(); } if (!moved) return;
        if (mode === 'move') { const d = Math.max(lo - o.a, Math.min(hi - o.b, dt)); w[0] = o.a + d; w[1] = o.b + d; }
        else if (mode === 'l') w[0] = Math.max(lo, Math.min(o.b - 0.03, o.a + dt));
        else w[1] = Math.min(hi, Math.max(o.a + 0.03, o.b + dt));
        // the neighbours give way: a word can't overlap the next one
        if (prev && prev[1] > w[0]) prev[1] = w[0];
        if (next && next[0] < w[1]) next[0] = w[1];
        el.style.left = w[0] * ST.pps + 'px'; el.style.width = Math.max(4, (w[1] - w[0]) * ST.pps) + 'px';
      };
      el.onpointerup = () => {
        el.onpointermove = el.onpointerup = null;
        if (!moved) { studioSeek(w[0], true); return; }
        const words = spans.map(x => x ? [Math.round(x[0] * 1000) / 1000, Math.round(x[1] * 1000) / 1000] : null);
        // the same even spread over each word's characters as the app, so the karaoke shows it right away
        l.kt = (l.segs || []).map((sg, k) => { const x = words[k], n = l.kt?.[k]?.length || 0; return x && n ? Array.from({ length: n }, (_, j) => [x[0] + (x[1] - x[0]) * j / n, x[0] + (x[1] - x[0]) * (j + 1) / n]) : (l.kt?.[k] || []); });
        l.kt_hand = true;
        api('set_word_times', { id: ST.id, idx: l.idx, words }).catch(err => toast(err.message, 'bad'));
        drawStudio();
      };
    };
  });
}
