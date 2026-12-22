// Karaoke: practice, and the microphone. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- practice
// Loop a part (a Studio section, a few lines, the current line), "listen, then sing" line by line (each line plays
// with the singer, then again without), or a line drill (each line a few times, then the next). The singer can fade
// out a little more each time round, and the speed can start slow and go up each time round. The words can be hidden bit by bit to learn them by heart; a word
// shows as it's sung. With the pitch lane on, each pass of a loop gets a score.
const MEM_LEVELS = [['All the words', 0], ['Hints', 1], ['Gaps', 2], ['From memory', 3]];
// a section found from the lyrics (F14) or from the sound (song_parts): its name in the app's language
function sectionName(x) {
  const fixed = { intro: 'Intro', break: 'Break', outro: 'Outro', prechorus: 'Pre-chorus', bridge: 'Bridge', instrumental: 'Instrumental' }[x.kind];
  if (fixed) return tr(fixed);
  const pat = x.kind === 'verse' ? 'Verse {n}' : x.kind === 'chorus' ? (x.n > 1 ? 'Chorus {n}' : 'Chorus') : 'Part {n}';
  return tr(pat).replace('{n}', x.n);
}
// (V, 22 Dec) the song's parts found from its sound and its lyrics (Verse 1, Chorus…), asked once per song; the
// person's own parts (saved as the song's sections, shared with the Studio) always come first
const SP = { got: {}, asks: {}, err: {}, editing: null };  // editing: the song whose parts box stays in edit mode when drawn again
function pracFindParts() {
  const id = S.song?.song?.id; if (!id) return Promise.resolve(false);
  if (SP.got[id]) return Promise.resolve(true);
  if (SP.asks[id]) return SP.asks[id];
  delete SP.err[id];
  return SP.asks[id] = api('song_parts', { id }).then(r => { SP.got[id] = r.parts || []; return true; })
    .catch(e => { SP.err[id] = e?.message || ' '; return false; }).finally(() => { delete SP.asks[id]; });
}
function pracOwnParts() { try { return JSON.parse(S.song.song.sections || '[]'); } catch (e) { return []; } }
function pracParts() {
  const s = S.song.song, end = s.outro ?? (player().duration || s.duration || 0);
  const lines = S.song.lines.filter(l => l.start != null).sort((a, b) => a.start - b.start);
  const secs = pracOwnParts(), found = SP.got[s.id] || [];
  const parts = [];
  if (secs.length) secs.forEach((x, i) => parts.push({ label: x.name || tr('Section'), from: x.t, to: secs[i + 1]?.t ?? end }));
  else if (found.length) found.forEach(x => parts.push({ label: sectionName(x), from: x.t, to: x.end }));  // from the sound
  else if ((S.song.sections_auto || []).some(x => x.kind !== 'part')) S.song.sections_auto.forEach(x => parts.push({ label: sectionName(x), from: x.t, to: x.end }));  // found from the lyrics (F14)
  else for (let i = 0; i < lines.length; i += 4) {
    const grp = lines.slice(i, i + 4);
    parts.push({ label: grp.length > 1 ? tr('Lines {a}–{b}').replace('{a}', i + 1).replace('{b}', i + grp.length) : tr('Line {a}').replace('{a}', i + 1), from: grp[0].start, to: lines[i + 4]?.start ?? Math.max(...grp.map(l => l.end ?? l.start)) + 1 });
  }
  return parts.filter(x => x.to > x.from + 0.5);
}
// (V, 19 Dec) any lines picked from the lyrics, first to last, like a part
const pracTimed = () => S.song.lines.filter(l => l.start != null).sort((a, b) => a.start - b.start);
// (V, 19 Dec) the lyrics in their own box beside the player, as in Study: the line singing now lights up; click the
// first line then the last to practise them
function pracLyricsBox(go) {
  const box = $('#prac-lyrics'); if (!box) return;
  box.innerHTML = `<div class="t">${tr('Lyrics')}</div>
    <div class="prac-lines" id="pp-lines">${pracTimed().map((l, i) => `<button class="prac-line" data-n="${i}"><span class="mono faint">${fmtTime(l.start)}</span> <span class="notr">${esc(l.text || '')}</span></button>`).join('')}</div>
    <div class="faint" style="margin-top:6px" id="pp-lhint">${tr('Click the first line, then the last one.')}</div>
    <button class="btn primary rp-big" id="pp-lgo" style="margin-top:8px" disabled>${icon('loop', 18)} ${tr('Practise these lines')}</button>`;
  pracLinePick(box, go);
  const p = player();
  if (!p._pracNow) { p._pracNow = true; p.addEventListener('timeupdate', pracNowMark); }
  pracNowMark();
}
function pracNowMark() {
  const box = $('#pp-lines'); if (!box) return;
  const t = player().currentTime - (S.song.song.sync || 0), lines = pracTimed();
  let n = -1; lines.forEach((l, i) => { if (l.start <= t + 0.15) n = i; });
  const el = box.children[n], old = $('.prac-line.now', box);
  if (old === el) return;
  old?.classList.remove('now'); if (!el) return;
  el.classList.add('now');
  if (!player().paused && (el.offsetTop < box.scrollTop || el.offsetTop + el.offsetHeight > box.scrollTop + box.clientHeight))  // the box only, never the page
    box.scrollTo({ top: el.offsetTop - box.clientHeight / 3, behavior: 'smooth' });
}
function pracLinePick(pop, go) {
  const lines = pracTimed(), btns = $$('#pp-lines .prac-line', pop), goBtn = $('#pp-lgo', pop);
  let a = null, b = null;
  const draw = () => {
    const lo = a == null ? -1 : Math.min(a, b ?? a), hi = a == null ? -1 : Math.max(a, b ?? a);
    btns.forEach((x, i) => x.classList.toggle('on', i >= lo && i <= hi));
    goBtn.disabled = a == null;
    $('#pp-lhint', pop).textContent = a == null ? tr('Click the first line, then the last one.') : b == null ? tr('Now the last line (or practise this one).') : tr('{n} lines').replace('{n}', hi - lo + 1);
  };
  btns.forEach((x, i) => x.onclick = () => { if (a == null || b != null) { a = i; b = null; } else b = i; draw(); });
  if (S.prac?.on) { const inside = lines.map((l, i) => l.start >= S.prac.from - 0.05 && l.start < S.prac.to ? i : -1).filter(i => i >= 0); if (inside.length) { a = inside[0]; b = inside[inside.length - 1]; draw(); } }
  goBtn.onclick = () => {
    const lo = Math.min(a, b ?? a), hi = Math.max(a, b ?? a), last = lines[hi];
    go({ label: hi > lo ? tr('Lines {a}–{b}').replace('{a}', lo + 1).replace('{b}', hi + 1) : tr('Line {a}').replace('{a}', lo + 1),
      from: lines[lo].start, to: lines[hi + 1]?.start ?? (last.end ?? last.start + 3) + 0.4 });
  };
  const cur = $('.prac-line.on', pop) || btns[Math.max(0, lines.findIndex(l => l.start > player().currentTime - (S.song.song.sync || 0)) - 1)];
  if (cur) { const box = $('#pp-lines', pop); box.scrollTop = cur.offsetTop - 40; }  // (the box only, not the page)
}
function pracLineNow() {
  const t = player().currentTime - (S.song.song.sync || 0);
  const lines = S.song.lines.filter(l => l.start != null).sort((a, b) => a.start - b.start);
  const l = [...lines].reverse().find(x => x.start <= t + 0.2) || lines[0];
  return l ? { label: tr('This line'), from: l.start, to: (l.end ?? l.start + 3) + 0.4 } : null;
}
// the practice box drawn again where it is (beside the player, or the pop-up if it's open)
function pracRedraw() {
  if ($('#prac-side')) return pracPop();
  const old = $('.prac-pop'); if (old) { old.remove(); pracPop(); }
}
// (V, 22 Dec) correct the parts: rename, start at the line playing now, delete, add. Saved as the song's sections
// (the Studio shows the same ones); "Back to the suggestion" forgets them.
function partNames() {
  return [tr('Intro'), ...[1, 2, 3].map(n => tr('Verse {n}').replace('{n}', n)), tr('Pre-chorus'), tr('Chorus'), tr('Bridge'), tr('Instrumental'), tr('Outro')];
}
async function pracSaveParts(list) {
  const secs = list.map(x => ({ t: Math.round(x.t * 100) / 100, name: x.name })).sort((a, b) => a.t - b.t)
    .filter((x, i, a) => !i || x.t > a[i - 1].t + 0.2);
  try { await api('song_meta', { id: S.song.song.id, values: { sections: secs } }); }
  catch (e) { toast(e?.message || tr('Couldn\'t save.'), 'bad'); return; }
  S.song.song.sections = JSON.stringify(secs);
  pracRedraw();
}
function pracEditParts(pop) {
  const parts = pracParts(), box = $('.prac-parts', pop), own = pracOwnParts().length > 0;
  const list = parts.map(x => ({ t: x.from, name: x.label }));
  const lineNow = () => { const l = pracLineNow(); return l ? l.from : null; };
  box.classList.add('editing');
  box.innerHTML = list.map((x, i) => `<div class="row prac-part-row" data-i="${i}">
      <button class="chip" data-ren title="${tr('Rename')}">${esc(x.name)}</button><span class="faint mono">${fmtTime(x.t)}</span><span style="flex:1"></span>
      <button class="btn small" data-here title="${tr('Start at the line playing now')}">${tr('Start here')}</button>
      <button class="btn small" data-del title="${tr('Delete')}" ${list.length < 2 ? 'disabled' : ''}>${icon('trash', 15)}</button></div>`).join('')
    + `<div class="row" style="gap:6px;flex-wrap:wrap;margin-top:6px"><button class="chip" data-add>${icon('plus', 14)} ${tr('New part at the line playing now')}</button>
      ${own ? `<button class="chip" data-reset>${tr('Back to the suggestion')}</button>` : ''}<button class="chip on" data-done>${tr('Done')}</button></div>
      <div class="faint" style="margin-top:4px">${tr('Play the song to the line where a part starts, then press Start here.')}</div>`;
  hydrate(box);
  $$('.prac-part-row', box).forEach(r => {
    const i = +r.dataset.i;
    $('[data-ren]', r).onclick = async () => { const n = await askText(tr('Part name'), list[i].name, partNames()); if (n) { list[i].name = n.slice(0, 40); pracSaveParts(list); } };
    $('[data-here]', r).onclick = () => { const t = lineNow(); if (t == null) return; list[i].t = t; pracSaveParts(list); };
    $('[data-del]', r).onclick = () => { if (list.length < 2) return; const t0 = list[0].t; list.splice(i, 1); if (i === 0) list[0].t = t0; pracSaveParts(list); };
  });
  $('[data-add]', box).onclick = async () => { const t = lineNow(); if (t == null) return; const n = await askText(tr('Part name'), '', partNames()); if (n) { list.push({ t, name: n.slice(0, 40) }); pracSaveParts(list); } };
  $('[data-done]', box).onclick = () => { SP.editing = null; if (!own) pracSaveParts(list); else pracRedraw(); };
  const reset = $('[data-reset]', box);
  if (reset) reset.onclick = async () => { if (await confirmSheet(tr('Back to the suggestion?'), tr('Your own names and starts for this song\'s parts are forgotten.'), tr('Forget them'), true)) { SP.editing = null; pracSaveParts([]); } };
}
function pracPop() {
  // (V, 19 Dec) beside the player in Practice: always there, drawn again after each choice
  const side = $('#prac-side');
  if (!side) { const old = $('.prac-pop'); if (old) { old.remove(); return; } $$('.vlook-pop').forEach(x => x.remove()); }
  const pr = S.prac || {}, parts = pracParts(), mem = S.boot.settings.prac_mem ?? 0, mode = pr.mode || 'loop';
  const pop = side || document.createElement('div'); pop.className = side ? 'prac-side prac-pop' : 'vlook-pop prac-pop';
  const done = () => side ? pracPop() : pop.remove();
  pop.innerHTML = `<div class="pc"><div class="t">${tr('Practise a part')}</div>
    <div class="prac-parts">${parts.map((x, i) => `<button class="chip ${pr.on && Math.abs(pr.from - x.from) < 0.05 ? 'on' : ''}" data-i="${i}">${esc(x.label)} <span class="faint mono">${fmtTime(x.from)}</span></button>`).join('')}
      <button class="chip" data-line>${tr('This line')}</button></div>
    ${pracOwnParts().length || SP.got[S.song.song.id] ? '' : `<div class="faint" style="margin-top:4px">${SP.err[S.song.song.id] ? esc(tr('Couldn\'t find the song\'s parts.') + ' ' + SP.err[S.song.song.id]) : tr('Finding the song\'s parts…')}</div>`}
    ${parts.length && !REMOTE ? `<button class="btn small" id="pp-edit" style="margin-top:6px">${icon('edit', 13)} ${tr('Edit parts')}</button>` : ''}
    ${side ? `<div class="faint" style="margin-top:4px">${tr('Or pick lines in the lyrics.')}</div>` : ''}
    <div class="t" style="margin-top:14px">${tr('How')}</div>
    <div class="seg prac-mode"><button data-m="loop" class="${mode === 'loop' ? 'on' : ''}">${tr('Loop')}</button><button data-m="echo" class="${mode === 'echo' ? 'on' : ''}">${tr('Listen, then sing')}</button><button data-m="drill" class="${mode === 'drill' ? 'on' : ''}">${tr('Line drill')}</button></div>
    <div class="faint" style="margin-top:4px" id="pp-mdesc"></div>
    <div class="row" style="gap:10px;margin-top:8px" id="pp-repsrow" ${mode === 'drill' ? '' : 'hidden'}><span style="flex:1">${tr('Times per line')}</span><div class="seg" id="pp-reps">${[2, 3, 5].map(n => `<button data-n="${n}" class="${(S.boot.settings.prac_reps ?? 3) === n ? 'on' : ''}">${n}</button>`).join('')}</div></div>
    </div><div class="pc"><label class="row rp-row" style="padding:8px 2px"><span style="flex:1">${tr('Guide vocal while practising')}</span><label class="switch"><input type="checkbox" id="pp-guide" ${pr.guide ?? true ? 'checked' : ''}><span></span></label></label>
    <label class="row rp-row" style="padding:2px 2px 0" title="${tr('Quieter each time round, until you sing alone.')}"><span style="flex:1">${tr('Fade the singer out')}</span><label class="switch"><input type="checkbox" id="pp-fade" ${S.boot.settings.prac_fade ? 'checked' : ''}><span></span></label></label>
    <div class="faint" style="margin:0 2px 6px">${tr('Quieter each time round, until you sing alone.')}</div>
    <label class="row rp-row" style="padding:2px 2px 0" title="${tr('From 70% speed, 10% faster each time round, up to normal speed.')}"><span style="flex:1">${tr('Start slow, speed up')}</span><label class="switch"><input type="checkbox" id="pp-ramp" ${S.boot.settings.prac_ramp ? 'checked' : ''}><span></span></label></label>
    <div class="faint" style="margin:0 2px 6px">${tr('From 70% speed, 10% faster each time round, up to normal speed.')}</div>
    <label class="row rp-row" style="padding:2px 2px 0" title="${tr('One bar of metronome clicks after each pass, then the part again on the beat. Parts start and end on a bar line.')}"><span style="flex:1">${tr('A bar between passes')}</span><label class="switch"><input type="checkbox" id="pp-gap" ${S.boot.settings.prac_gap ? 'checked' : ''}><span></span></label></label>
    <label class="row rp-row" style="padding:2px 2px 0" title="${tr('A click on every beat while practising, louder on the first beat of a bar.')}"><span style="flex:1">${icon('metronome', 15)} ${tr('Metronome')}</span><label class="switch"><input type="checkbox" id="pp-click" ${S.boot.settings.prac_click ? 'checked' : ''}><span></span></label></label>
    </div><div class="pc"><div class="t">${tr('The words')}</div>
    <div class="seg prac-mem" title="${tr('Hide words to learn them by heart; each one shows as it is sung.')}">${MEM_LEVELS.map(([n, v]) => `<button data-v="${v}" class="${mem === v ? 'on' : ''}">${tr(n)}</button>`).join('')}</div>
    <div class="faint" style="margin-top:4px">${tr('Hide words to learn them by heart; each one shows as it is sung.')}</div>
    <div class="t" style="margin-top:14px">${tr('Speed')} <span class="mono faint" id="pp-sv">${Math.round(player().playbackRate * 100)}%</span></div><input type="range" id="pp-s" min="50" max="125" step="5" value="${Math.round(player().playbackRate * 100)}">
    ${pr.on ? `<button class="btn danger rp-big" id="pp-stop" style="margin-top:14px">${icon('stop', 18)} ${tr('Stop practising')}</button>` : ''}</div>`;
  if (!side) $('.prac-wrap').appendChild(pop);
  hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  const desc = m => {
    $('#pp-mdesc', pop).textContent = m === 'echo' ? tr('Each line plays with the singer, then again for you to sing.') : m === 'drill' ? tr('Each line plays a few times, then the next one.') : (PITCH_PARKED ? tr('The part plays again and again.') : tr('The part plays again and again; with the pitch lane on, each pass gets a score.'));
    $('#pp-repsrow', pop).hidden = m !== 'drill';
    $('.prac-mode', pop).title = $('#pp-mdesc', pop).textContent;  // (the box under the player shows it as a tooltip: compact)
  };
  desc(mode);
  let curMode = mode;
  $$('.prac-mode button', pop).forEach(b => b.onclick = () => { curMode = b.dataset.m; $$('.prac-mode button', pop).forEach(x => x.classList.toggle('on', x === b)); desc(curMode); if (S.prac?.on) pracStart({ ...S.prac, mode: curMode }); });
  const go = part => { pracStart({ ...part, mode: curMode, guide: $('#pp-guide', pop).checked }); done(); };
  $$('.prac-parts [data-i]', pop).forEach(b => b.onclick = () => go(parts[+b.dataset.i]));
  $('.prac-parts [data-line]', pop).onclick = () => { const l = pracLineNow(); if (l) go(l); };
  const ed = $('#pp-edit', pop); if (ed) ed.onclick = () => { SP.editing = S.song.song.id; ed.hidden = true; pracEditParts(pop); };
  if (ed && SP.editing === S.song.song.id) { ed.hidden = true; pracEditParts(pop); }
  if (!pracOwnParts().length && !SP.got[S.song.song.id] && !SP.err[S.song.song.id]) {  // the parts from the sound: found once, then drawn
    const id = S.song.song.id;
    pracFindParts().then(() => { if (S.song?.song?.id === id && !$('.prac-parts.editing')) pracRedraw(); });
  }
  if (side) pracLyricsBox(go);
  $('#pp-guide', pop).onchange = e => { if (S.prac?.on) { S.prac.guide = e.target.checked; pracGuide(); } };
  const keep = v => { Object.assign(S.boot.settings, v); api('settings_update', { values: v }).catch(() => { }); if (S.prac?.on) { Object.assign(S.prac, { fade: !!S.boot.settings.prac_fade, ramp: !!S.boot.settings.prac_ramp, reps: S.boot.settings.prac_reps ?? 3 }); pracGuide(); pracSpeed(); pracChip(); } };
  $('#pp-fade', pop).onchange = e => keep({ prac_fade: e.target.checked });
  $('#pp-ramp', pop).onchange = e => keep({ prac_ramp: e.target.checked });
  const beatsFor = async e => {  // the song's beats, found the first time (the model may download first)
    if (!e.target.checked || pbKnown()) return;
    toast(tr('Finding the song\'s beats… The first time, the beat model downloads first (15 MB).'), '', null, 8000);
    if (!(await pracBeats())) { toast(tr('Couldn\'t find the beats of this song.') + (PB.err ? ' ' + PB.err : ''), 'bad', null, 8000); e.target.checked = false; keep({ [e.target.id === 'pp-gap' ? 'prac_gap' : 'prac_click']: false }); }
    else if (S.prac?.on && e.target.id === 'pp-gap') pracStart({ ...S.prac });  // the part again, on bar lines
  };
  $('#pp-gap', pop).onchange = e => { keep({ prac_gap: e.target.checked }); beatsFor(e); };
  $('#pp-click', pop).onchange = e => { keep({ prac_click: e.target.checked }); beatsFor(e); };
  if (S.boot.settings.prac_gap || S.boot.settings.prac_click) pracBeats();
  $$('#pp-reps button', pop).forEach(b => b.onclick = () => { $$('#pp-reps button', pop).forEach(x => x.classList.toggle('on', x === b)); keep({ prac_reps: +b.dataset.n }); });
  $$('.prac-mem button', pop).forEach(b => b.onclick = () => {
    $$('.prac-mem button', pop).forEach(x => x.classList.toggle('on', x === b));
    S.boot.settings.prac_mem = +b.dataset.v; api('settings_update', { values: { prac_mem: +b.dataset.v } }).catch(() => { }); singLyrics(true);
  });
  $('#pp-s', pop).oninput = e => { fillRange(e.target); $('#pp-sv').textContent = e.target.value + '%'; const p = player(); p.preservesPitch = true; p.playbackRate = +e.target.value / 100; S.player_speed = p.playbackRate; };
  if ($('#pp-stop', pop)) $('#pp-stop', pop).onclick = () => { pracStop(); done(); };
  if (!side) setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
function pracStart(part) {
  if ((S.boot.settings.prac_gap || S.boot.settings.prac_click) && !part.label?.startsWith?.(tr('This line'))) part = pbSnap(part);  // on bar lines (parts/prac-beats.js)
  const p = player(), sync = S.song.song.sync || 0;
  const lines = S.song.lines.filter(l => l.start != null && l.start >= part.from - 0.05 && l.start < part.to).sort((a, b) => a.start - b.start);
  const st = S.boot.settings, speed0 = S.prac?.on ? S.prac.speed0 : p.playbackRate;
  S.prac = { ...part, on: true, song: S.song.song.id, pass: 1, rep: 1, scores: [], lines, li: 0, phase: 'listen', guide: part.guide ?? true,
    fade: !!st.prac_fade, ramp: !!st.prac_ramp, reps: st.prac_reps ?? 3, speed0 };
  p.currentTime = Math.max(0, part.from - 1 + sync);
  S.prac.seekAt = p.currentTime;
  pracGuide(); pracSpeed(); pracChip();
  $('#s-prac')?.classList.add('on');
  if (p.paused && S.song.karaoke_view) p.play().catch(() => { });
  pracSave();
}
function pracSave() {
  const pr = S.prac; if (!pr) return;
  const h = pracHist(), old = h[pr.song] || {};
  const best = pr.scores.length ? Math.max(...pr.scores, old.part === pr.label ? old.best ?? 0 : 0) : (old.part === pr.label ? old.best : null);
  h[pr.song] = { at: Date.now(), part: pr.label, mode: pr.mode, best: best ?? null };
  pracHist(h);
}
function pracStop(quiet) {
  if (!S.prac) return;
  const speed0 = S.prac.ramp ? S.prac.speed0 : null;
  clearTimeout(PB.timer); S.prac = null; S.guideOverride = null; applyMix();
  if (speed0) { const p = player(); p.playbackRate = speed0; S.player_speed = speed0; }
  $('#s-prac')?.classList.remove('on');
  const c = $('#s-pracind'); if (c) c.hidden = true;
  if (!quiet) toast(tr('Practice over.'));
  if ($('#prac-side')) pracPop();  // its Stop button goes
}
// how many times round so far: passes of a loop, repeats of a line in a drill
const pracRound = pr => pr.mode === 'drill' ? pr.rep : pr.pass;
// the singer's voice: up while listening, as set (or off) while you sing; fading out a third each time round
function pracGuide() {
  const pr = S.prac; if (!pr) return;
  if (pr.mode === 'echo') S.guideOverride = pr.phase === 'listen' ? 1 : 0;
  else if (pr.guide && pr.fade) S.guideOverride = Math.max(0, 1 - (pracRound(pr) - 1) / 3);
  else S.guideOverride = pr.guide ? Math.max(0.6, +(S.boot.settings.guide_vocal ?? 0)) : null;
  applyMix();
}
// start slow, speed up: 70 % the first time round, 10 % more each time, up to normal speed (the pitch stays)
function pracSpeed() {
  const pr = S.prac; if (!pr) return;
  const p = player();
  if (!pr.ramp) { if (p.playbackRate !== pr.speed0) { p.playbackRate = pr.speed0; S.player_speed = pr.speed0; } return; }
  const rate = Math.min(1, 0.7 + 0.1 * (pracRound(pr) - 1));
  p.preservesPitch = true; p.playbackRate = rate; S.player_speed = rate;
}
function pracChip() {
  const pr = S.prac, c = $('#s-pracind'); if (!c || !pr) return;
  const sc = pr.scores.length ? ` · ${tr('last pass')} ${pr.scores[pr.scores.length - 1]}%` : '';
  const extra = (pr.ramp ? ` · ${Math.round(player().playbackRate * 100)}%` : '') + (pr.fade && pr.guide && pr.mode !== 'echo' ? ` · ${tr('singer')} ${Math.round((S.guideOverride ?? 0) * 100)}%` : '');
  const what = (pr.mode === 'echo' ? (pr.phase === 'listen' ? tr('Listen') : tr('Your turn')) + ` · ${tr('line')} ${pr.li + 1}/${pr.lines.length || 1}`
    : pr.mode === 'drill' ? `${tr('line')} ${pr.li + 1}/${pr.lines.length || 1} · ${pr.rep}/${pr.reps}` : `${tr('pass')} ${pr.pass}${sc}`) + extra;
  c.innerHTML = `${icon('practice', 16)} <b>${esc(pr.label)}</b> <span>${esc(what)}</span><button class="icon-btn" title="${tr('Stop practising')}">${icon('close', 16)}</button>`;
  c.hidden = false;
  c.classList.toggle('turn', pr.mode === 'echo' && pr.phase === 'sing');
  c.querySelector('button').onclick = () => pracStop();
}
function pracTick(p) {
  const pr = S.prac, sync = S.song.song.sync || 0, t = p.currentTime - sync;
  if (p.paused || p.seeking || Math.abs(p.currentTime - pr.seekAt) < 0.05) return;
  const end = Math.min(pr.to, (p.duration || 1e9) - 0.4);
  const jump = to => { p.currentTime = Math.max(0, to + sync); pr.seekAt = p.currentTime; };
  if (pr.mode === 'echo' && pr.lines.length) {
    const l = pr.lines[pr.li], lend = (l.end ?? l.start + 3) + 0.3;
    if (t >= lend) {
      if (pr.phase === 'listen') { pr.phase = 'sing'; jump(l.start - 0.8); }
      else { pr.phase = 'listen'; pr.li = (pr.li + 1) % pr.lines.length; if (pr.li === 0) pr.pass++; jump(pr.lines[pr.li].start - 0.8); }
      pracGuide(); pracChip();
    }
    return;
  }
  if (pr.mode === 'drill' && pr.lines.length) {
    const l = pr.lines[pr.li], lend = (l.end ?? l.start + 3) + 0.3;
    if (t >= lend) {
      if (pr.rep < pr.reps) pr.rep++;
      else { pr.rep = 1; pr.li = (pr.li + 1) % pr.lines.length; if (pr.li === 0) pr.pass++; }
      jump(pr.lines[pr.li].start - 0.8); pracGuide(); pracSpeed(); pracChip();
    }
    return;
  }
  if (t >= end) {
    const run = typeof PT !== 'undefined' && PT.run;
    if (run && run.ref > 20) { pr.scores.push(Math.round(run.hits / run.ref * 100)); pracSave(); }
    pr.pass++;
    if (S.boot.settings.prac_gap) pracGap(p, pr.from); else jump(pr.from - 1);  // (V, 19 Dec) one bar of clicks, then on the beat
    pracGuide(); pracSpeed(); pracChip();
  }
}
// hidden words for learning them by heart: every other word (hints blur it, gaps leave a blank), or all of them
function memMark() {
  const lv = S.boot.settings.prac_mem ?? 0, box = $('#vsub');
  if (!box) return;
  for (let i = 0; i < 4; i++) box.classList.toggle('mem-' + i, lv === i);
  if (!lv) return;
  $$('.vsub-line', box).forEach(line => {
    const idx = +line.dataset.idx || 0; let j = 0;
    $$('.ks', line).forEach(k => {
      if (!/[\p{L}\p{N}]/u.test(k.textContent)) return;
      k.classList.toggle('mh', lv === 3 || (j + idx) % 2 === 1); j++;
    });
  });
}

// ---------------------------------------------------------------- the microphone
// Your voice goes through a small effects chain: dry + reverb + echo. You can hear it (with headphones: through
// speakers the microphone hears them too), and a take records exactly that, then is mixed with the music.
function micSettings() {
  const st = S.boot.settings;
  return { monitor: !!st.mic_monitor, echo: st.mic_echo ?? 0.3, clean: st.mic_clean ?? true, device: st.mic_device || '', vol: st.mic_vol ?? 1, channel: st.mic_channel || 'both' };
}
// microphone settings: kept at once in the window, saved a moment later in one go (sliders send many). micOn saves
// what's waiting first, since the microphone opens with the saved settings (the output to hear yourself through, …)
function saveMic(v) {
  Object.assign(S.boot.settings, v);
  S.micPending = { ...(S.micPending || {}), ...v };
  clearTimeout(S.micT); S.micT = setTimeout(micFlush, 400);
}
async function micFlush() {
  clearTimeout(S.micT);
  const v = S.micPending; S.micPending = null;
  if (!v) return;
  try { const x = await api('settings_update', { values: v }); S.boot.settings = { ...x, ...(S.micPending || {}) }; } catch (e) { }
}
function impulse(ctx, secs = 2.2, decay = 2.6) {
  const n = Math.round(ctx.sampleRate * secs), b = ctx.createBuffer(2, n, ctx.sampleRate);
  for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, decay); }
  return b;
}
// the app's own microphone (low delay, one input of an interface), when it's available and chosen
const micNative = () => !REMOTE && S.boot.settings.mic_engine !== 'window' && !!S.micApp?.available;  // a phone's own microphone isn't the computer's
async function micAppLoad() { if (REMOTE) return S.micApp = { available: false, devices: [] }; try { S.micApp = await api('mic_devices'); } catch (e) { S.micApp = { available: false, devices: [] }; } return S.micApp; }
setTimeout(micAppLoad, 1200);
S.listeners.mic = [m => { if (S.mic?.native) { S.mic.level = m.level; S.mic.pitch = m.pitch; } }];
async function micOn() {
  await micFlush();
  if (!S.micApp) await micAppLoad();
  if (micNative()) {
    micOff(true);
    const st = S.boot.settings, ms = micSettings();
    try {
      const info = await api('mic_start', { device: (st.mic_dev_key && (S.micApp?.devices || []).find(d => d.name + '|' + d.api === st.mic_dev_key)?.id) ?? st.mic_dev_app ?? null, channels: st.mic_chans || [0], monitor: ms.monitor, echo: ms.echo, vol: ms.vol });
      S.mic = { native: true, info, level: 0, pitch: 0 };
    } catch (e) {
      if (st.mic_dev_app != null) { saveMic({ mic_dev_app: null }); toast("The chosen microphone isn't available: using the default one."); return micOn(); }
      toast(e.message, 'bad'); return false;
    }
    $$('.mic-ctl').forEach(x => x.classList.add('on'));
    return true;
  }
  const ms = micSettings();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: ms.device ? { exact: ms.device } : undefined,
      echoCancellation: ms.clean, noiseSuppression: false, autoGainControl: false, channelCount: ms.channel === 'both' ? 1 : 2, latency: 0 } });
  } catch (e) {
    if (ms.device) {  // the chosen microphone isn't there any more (unplugged, renamed): the default one
      saveMic({ mic_device: '' }); toast("The chosen microphone isn't available: using the default one.");
      return micOn();
    }
    toast('No microphone available (or it was not allowed).', 'bad'); return false;
  }
  micOff(true);
  // hearing yourself: as little delay as the sound system allows (the smallest buffer, no resampling)
  const rate = stream.getAudioTracks()[0]?.getSettings().sampleRate;
  let ctx;
  try { ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 0, ...(rate ? { sampleRate: rate } : {}) }); }
  catch (e) { ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' }); }
  const src = ctx.createMediaStreamSource(stream), input = ctx.createGain(), bus = ctx.createGain();
  // one channel: some microphones send two different ones (the voice on one side only); heard on both sides
  input.channelCount = 1; input.channelCountMode = 'explicit'; input.channelInterpretation = 'speakers';
  const rev = ctx.createConvolver(); rev.buffer = impulse(ctx);
  const revGain = ctx.createGain(), delay = ctx.createDelay(1), fb = ctx.createGain(), echoGain = ctx.createGain();
  delay.delayTime.value = 0.28; fb.gain.value = 0.32;
  const analyser = ctx.createAnalyser(); analyser.fftSize = 2048;
  const monitor = ctx.createGain(), rec = ctx.createMediaStreamDestination();
  // an interface with two inputs (a Scarlett, say): only the one the microphone is plugged into
  if (ms.channel !== 'both' && src.channelCount >= 2) { const sp = ctx.createChannelSplitter(2); src.connect(sp); sp.connect(input, ms.channel === '2' ? 1 : 0); }
  else src.connect(input);
  input.connect(analyser); input.connect(bus);
  input.connect(rev); rev.connect(revGain); revGain.connect(bus);
  input.connect(delay); delay.connect(fb); fb.connect(delay); delay.connect(echoGain); echoGain.connect(bus);
  bus.connect(monitor); monitor.connect(ctx.destination); bus.connect(rec);
  S.mic = { ctx, stream, input, revGain, echoGain, monitor, rec, analyser, buf: new Float32Array(2048) };
  micApply();
  $$('.mic-ctl').forEach(x => x.classList.add('on'));
  return true;
}
// three clicks played the way Studio plays the music (Web Audio, right after the call that starts a take), timed by the
// microphone: what a take needs to move to sit on the music
async function windowClicks(quiet = false) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
  try {
    await outSinkCtx(ctx);  // the same output as hearing yourself and the music (parts/out-sink.js)
    await ctx.resume();
    const sr = ctx.sampleRate, buf = ctx.createBuffer(1, Math.round(sr * 2.2), sr), d = buf.getChannelData(0);
    for (const t of [0.5, 1.0, 1.5]) for (let i = 0; i < sr * 0.012; i++) d[Math.round(t * sr) + i] = Math.sin(2 * Math.PI * 1000 * i / sr);
    const lead = 0.05;  // like Studio's playback; taken out of the result, and each take adds its own (mic_record_start)
    await api('mic_sync', { step: 'begin' });
    const src = ctx.createBufferSource(); src.buffer = buf; src.connect(ctx.destination); src.start(ctx.currentTime + lead);
    await new Promise(r => setTimeout(r, 2400));
    return await api('mic_sync', { step: 'end', lead, quiet });
  } finally { ctx.close(); }
}
// how late you hear yourself: the microphone coming in, plus the sound going out (in ms)
function micDelay() {
  const m = S.mic; if (!m) return null;
  if (m.native) return Math.round(((m.info.in || 0) + (m.info.out || 0)) * 1000);
  const inLat = m.stream.getAudioTracks()[0]?.getSettings().latency || 0;
  return Math.round(((m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + inLat) * 1000);
}
function micApply() {
  const m = S.mic; if (!m) return;
  const ms = micSettings();
  if (m.native) { clearTimeout(S.micSetT); S.micSetT = setTimeout(() => api('mic_set', { monitor: ms.monitor, echo: ms.echo, vol: ms.vol }).catch(() => { }), 80); return; }
  m.input.gain.value = ms.vol;
  m.revGain.gain.value = 0.55 * ms.echo; m.echoGain.gain.value = 0.35 * ms.echo;
  m.monitor.gain.value = ms.monitor ? 1 : 0;
}
function micOff(quiet) {
  if (S.take) takeStop();
  const m = S.mic; if (!m) return;
  if (m.native) { S.mic = null; api('mic_stop').catch(() => { }); if (!quiet) $$('.mic-ctl').forEach(x => x.classList.remove('on')); return; }
  m.stream.getTracks().forEach(t => t.stop());
  m.ctx.close().catch(() => { });
  S.mic = null;
  if (!quiet) $$('.mic-ctl').forEach(x => x.classList.remove('on'));
}
// the level of your voice, under the microphone button
function micLoop() {
  requestAnimationFrame(micLoop);
  if (S.mic && !['sing', 'studio', 'settings', 'dev'].includes(S.page) && !S.take) return micOff();  // only where it's used
  const el = document.getElementById('s-level'); if (!el || !S.mic) return;
  let peak = 0;
  if (S.mic.native) peak = S.mic.level || 0;
  else { S.mic.analyser.getFloatTimeDomainData(S.mic.buf); for (const v of S.mic.buf) peak = Math.max(peak, Math.abs(v)); }
  el.style.width = Math.min(100, Math.sqrt(peak) * 110).toFixed(0) + '%';
  el.classList.toggle('hot', peak > 0.9);
  if (S.take) { const t = (performance.now() - S.take.t0) / 1000; const x = document.getElementById('s-rect'); if (x) x.textContent = fmtTime(t); }
}
requestAnimationFrame(micLoop);
// Measure the delay (written to the log too): first how late you hear yourself (clicks from the microphone's own
// process), then how much takes must move to sit on the grid: clicks played by the window, as it plays the music.
// From the microphone menu and from Settings › Karaoke and microphone (which turns the microphone on for it).
// With headphones (quiet): one earcup held against the microphone, which then listens for much quieter clicks (F38).
async function measureDelay(btn, out, quiet = false) {
  btn.disabled = true; out.textContent = tr(quiet ? 'Hold one earcup against the microphone. Measuring…' : 'Measuring…');
  try {
    if (!S.mic) await micOn();
    const r = await api('mic_latency', { measure: true, quiet });
    const lines = [r.ms ? tr('Hearing yourself: {n} ms').replace('{n}', r.ms) : tr(quiet ? "The click wasn't heard back. Hold the earcup right on the microphone and turn the volume up a little." : "The click wasn't heard back. Measuring needs the microphone to hear the speakers.")];
    if (r.ms) {
      const t = await windowClicks(quiet);
      if (t.ms != null && S.mic?.info) S.boot.settings.mic_take_offset = { ...(S.boot.settings.mic_take_offset || {}), [S.mic.info.device]: t.ms };  // (the window's copy too)
      lines.push(t.ms != null ? tr('Takes are moved {n} ms earlier to sit on the music (average of {k} clicks).').replace('{n}', t.ms).replace('{k}', t.heard) : tr("The window's clicks weren't heard: takes keep the delay the sound card reports."));
    }
    out.textContent = lines.join(' · ');
    if (!r.ms && !quiet) {  // headphones on: the speakers are silent, so the clicks are listened for through an earcup
      const b = document.createElement('button');
      b.className = 'btn small'; b.style.marginLeft = '8px'; b.textContent = tr('With headphones');
      b.title = tr('Hold one earcup against the microphone, then press');
      b.onclick = () => measureDelay(btn, out, true);
      out.append(' ', b);
    }
  } catch (e) { out.textContent = e.message; }
  btn.disabled = false;
}
// a take recorded by the app's microphone says when sound was lost or the voice was too loud (F38)
function takeReport(t) {
  if (!t) return;
  if (t.dropouts > 0) mochiHelp(tr('Some sound was lost while recording ({n} times). Close other programs while you record, then try again.').replace('{n}', t.dropouts));
  else if (t.clipped > 0) mochiHelp(tr('Your voice was too loud for the microphone in places. Turn the microphone level down a little, or sing a bit further away.'));
}
async function micPop(refresh) {
  const old = $('.mic-pop');
  if (old && !refresh) { old.remove(); return; }
  old?.remove();
  const ms = micSettings();
  let devs = [];
  try { devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput'); } catch (e) { }
  const pop = document.createElement('div');
  pop.className = 'vlook-pop mic-pop';
  pop.innerHTML = `<label class="row" style="gap:10px;cursor:pointer"><input type="checkbox" id="mp-mon" ${ms.monitor ? 'checked' : ''}> <b>Hear yourself</b></label>
    <div class="faint" style="margin:4px 0 0 26px">With headphones. Through speakers the microphone hears them too.${S.mic ? ' ' + tr('Delay when hearing yourself: about {n} ms').replace('{n}', micDelay()) + '.' : ''}</div>
    <div class="t" style="margin-top:14px">Echo <span class="mono faint" id="mp-ev">${Math.round(ms.echo * 100)}%</span></div>
    <input type="range" id="mp-echo" min="0" max="100" step="5" value="${Math.round(ms.echo * 100)}">
    <div class="t" style="margin-top:12px">Microphone volume <span class="mono faint" id="mp-vv">${Math.round(ms.vol * 100)}%</span></div>
    <input type="range" id="mp-vol" min="20" max="300" step="10" value="${Math.round(ms.vol * 100)}">
    <label class="row" style="gap:10px;cursor:pointer;margin-top:12px" ${micNative() ? 'hidden' : ''}><input type="checkbox" id="mp-clean" ${ms.clean ? 'checked' : ''}> <b>Remove the music from the microphone</b></label>
    <div class="faint" style="margin:4px 0 0 26px" ${micNative() ? 'hidden' : ''}>For speakers. With headphones, turn it off for a cleaner voice.</div>
    <div ${micNative() ? 'hidden' : ''}><div class="t" style="margin-top:12px">Microphone input</div>
    <div class="seg" id="mp-ch">${[['both', 'Both'], ['1', 'Input 1'], ['2', 'Input 2']].map(([k, l]) => `<button data-c="${k}" class="${ms.channel === k ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div class="faint" style="margin-top:4px">With an audio interface (two inputs), pick the one your microphone is plugged into.</div></div>
    ${micNative() ? `<div class="faint" style="margin-top:12px">${tr('Microphone and input: Settings › Karaoke and microphone.')}</div>` : ''}
    ${micNative() && S.mic ? `<div class="row" style="gap:10px;margin-top:10px"><button class="btn small" id="mp-meas">${tr('Measure the delay')}</button><span class="faint" id="mp-mres"></span></div>` : ''}
    ${!micNative() && devs.length > 1 ? `<div class="t" style="margin-top:12px">Microphone</div><select class="input" id="mp-dev">${devs.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === ms.device ? 'selected' : ''}>${esc(d.label || 'Microphone ' + (i + 1))}</option>`).join('')}</select>` : ''}`;
  $('.mic-wrap').appendChild(pop);
  hydrate(pop);
  $$('input[type=range]', pop).forEach(fillRange);
  pop.onclick = e => e.stopPropagation();
  $('#mp-mon', pop).onchange = e => { saveMic({ mic_monitor: e.target.checked }); micApply(); };
  // Measure the delay (written to the log too): first how late you hear yourself (clicks from the microphone's own
  // process), then how much takes must move to sit on the grid: clicks played by the window, as it plays the music
  const meas = $('#mp-meas', pop);
  if (meas) meas.onclick = () => measureDelay(meas, $('#mp-mres', pop));
  $('#mp-echo', pop).oninput = e => { $('#mp-ev').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_echo: +e.target.value / 100 }); micApply(); };
  $('#mp-vol', pop).oninput = e => { $('#mp-vv').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_vol: +e.target.value / 100 }); micApply(); };
  $('#mp-clean', pop).onchange = e => { saveMic({ mic_clean: e.target.checked }); if (S.mic && !S.take) micOn(); };
  $$('#mp-ch button', pop).forEach(b => b.onclick = () => { saveMic({ mic_channel: b.dataset.c }); $$('#mp-ch button', pop).forEach(x => x.classList.toggle('on', x === b)); if (S.mic && !S.take) micOn(); });
  if ($('#mp-dev', pop)) $('#mp-dev', pop).onchange = e => { saveMic({ mic_device: e.target.value }); if (S.mic && !S.take) micOn(); };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
