// Karaoke: takes, pitch and score, saving files. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- takes
// A take records your voice (with its echo) from where the song is; it stops on pause, a jump or the end of the
// song, and is then mixed with the music you sang over, in its key.
// how late the window plays the sound (to line a take up with the music)
function outLatency() {
  try { if (!S.outCtx) S.outCtx = new (window.AudioContext || window.webkitAudioContext)(); return (S.outCtx.baseLatency || 0) + (S.outCtx.outputLatency || 0); } catch (e) { return 0.02; }
}
// the record button of the player: the recording menu, and Stop while a take is recorded (V, 24 Dec)
const recTitle = () => S.take ? `${tr('Stop recording')} (R)` : tr('Recording: takes, pitch, Studio and the microphone');
function recInd(on) {
  $('#s-rec')?.classList.toggle('on', on);
  const b = $('#s-recmenu');
  if (b) { b.classList.toggle('rec-on', on); b.innerHTML = icon(on ? 'stop' : 'record'); b.title = recTitle(); if (b.hasAttribute('aria-label')) b.setAttribute('aria-label', b.title); }
  const r = $('#rp-rec'); if (r) r.innerHTML = on ? `${icon('stop', 18)} ${tr('Stop recording')}` : `${icon('record', 18)} ${tr('Record a take')} <span class="kbd">R</span>`;
}
// (V, 22 Dec) the pitch lane is parked until after the beta: it needs the least delay on any microphone first.
// Recording stays, lined up with the measured delay. Set to false to bring the lane (and practice scores) back.
const PITCH_PARKED = true;
function togglePitch() { if (PITCH_PARKED) return;
  const on = S.boot.settings.sing_pitch === false; saveMic({ sing_pitch: on }); $('#s-pt')?.classList.toggle('on', on); const c = $('#rp-pt'); if (c) c.checked = on; }
// everything about recording, in one menu: record a take, the pitch lane, the microphone's settings, takes, Studio
function recPop(id, ready) {
  const old = $('.rec-pop'); if (old) { old.remove(); return; }
  $('.mic-pop')?.remove();
  const pop = document.createElement('div'); pop.className = 'vlook-pop rec-pop';
  pop.innerHTML = `<button class="btn ${S.take ? 'danger' : 'primary'} rp-big" id="rp-rec" ${ready ? '' : 'disabled'}>${S.take ? `${icon('stop', 18)} ${tr('Stop recording')}` : `${icon('record', 18)} ${tr('Record a take')} <span class="kbd">R</span>`}</button>
    ${S.player_speed && S.player_speed !== 1 ? `<div class="faint" style="margin:6px 2px 0">${tr('Takes are recorded at normal speed.')}</div>` : ''}
    ${PITCH_PARKED ? '' : `<label class="row rp-row"><span>${icon('chart', 18)}</span><span style="flex:1">${tr('Pitch lane')} <span class="kbd">P</span></span><label class="switch"><input type="checkbox" id="rp-pt" ${S.boot.settings.sing_pitch !== false ? 'checked' : ''}><span></span></label></label>`}
    <button class="rp-row" id="rp-mic"><span>${icon('headphones', 18)}</span><span style="flex:1">${tr('Hear yourself, echo, microphone…')}</span></button>
    <button class="rp-row" id="rp-takes"><span>${icon('music', 18)}</span><span style="flex:1">${tr('Takes of this song')}</span></button>
    <button class="rp-row" id="rp-studio"><span>${icon('sliders', 18)}</span><span style="flex:1">${tr('Studio')}</span><span class="faint" style="font-size:12px">${tr('layers, grid, lyrics timing')}</span></button>`;
  $('.rec-wrap').appendChild(pop); hydrate(pop);
  pop.onclick = e => e.stopPropagation();
  $('#rp-rec', pop).onclick = () => { if (S.take) takeStop(); else { pop.remove(); takeStart(); } };
  $('#rp-pt', pop)?.addEventListener('change', togglePitch);
  $('#rp-mic', pop).onclick = () => { pop.remove(); micPop(); };
  $('#rp-takes', pop).onclick = () => { pop.remove(); takesSheet(id); };
  $('#rp-studio', pop).onclick = () => { pop.remove(); go('studio', { id }); };
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
// (V, 22 Dec) takes must sit on the music: before the first take with a microphone whose delay was never measured,
// offer to measure it (a few clicks out of the speakers, heard back by the microphone). -> false: don't record now
async function delayMeasured() {
  const dev = S.mic?.info?.device, kept = S.boot.settings.mic_take_offset || {};
  if (dev == null || kept[dev] != null || S.delaySkipped?.[dev]) return true;
  return new Promise(res => {
    let done = false;
    const sh = sheet(`<h2>${tr('Measure the delay first?')}</h2>
      <p class="muted">${tr('So your takes sit right on the music, the app plays a few clicks and listens for them with the microphone. It takes a few seconds. Turn the speakers up a little, or hold one earcup against the microphone.')}</p>
      <div class="faint" id="dm-res" style="min-height:1.4em"></div>
      <div class="actions"><button class="btn" id="dm-skip">${tr('Record anyway')}</button><button class="btn primary" id="dm-go">${tr('Measure')}</button></div>`,
      { onClose: () => { if (!done) res(false); } });
    $('#dm-skip', sh.el).onclick = () => { done = true; (S.delaySkipped ||= {})[dev] = true; sh.close(); res(true); };
    $('#dm-go', sh.el).onclick = async () => {
      const btn = $('#dm-go', sh.el);
      await measureDelay(btn, $('#dm-res', sh.el));
      if ((S.boot.settings.mic_take_offset || {})[dev] != null) { btn.textContent = tr('Record'); btn.onclick = () => { done = true; sh.close(); res(true); }; }
    };
  });
}
async function takeStart() {
  if (player().playbackRate !== 1) { player().playbackRate = 1; S.player_speed = 1; toast(tr('Back to normal speed to record.')); }
  if (!S.mic && !(await micOn())) return;
  const p = player(), m = S.mic;
  if (m.native && !(await delayMeasured())) return;
  if (m.native) {
    S.take = { native: true, id: S.song.song.id, t0: performance.now(), starting: true };
    try { await api('mic_record_start', { id: S.take.id, start: p.currentTime, out_latency: outLatency() }); }
    catch (e) { S.take = null; return toast(e.message, 'bad'); }
    S.take.start = p.currentTime; S.take.starting = false;
    if (p.paused) await p.play().catch(() => { });
    recInd(true); if ($('#s-recind')) $('#s-recind').hidden = false;
    return;
  }
  const rec = new MediaRecorder(m.rec.stream), chunks = [];
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  S.take = { rec, chunks, id: S.song.song.id, starting: true, t0: performance.now() };
  rec.onstart = () => {
    S.take.start = p.currentTime; S.take.t0 = performance.now();
    // how late your voice reaches the recording: the sound going out, plus the microphone coming in
    S.take.offset = (m.ctx.baseLatency || 0) + (m.ctx.outputLatency || 0) + (m.stream.getAudioTracks()[0]?.getSettings().latency || 0.01);
    S.take.starting = false;
  };
  rec.start(1000);
  if (p.paused) await p.play().catch(() => { });
  recInd(true); if ($('#s-recind')) $('#s-recind').hidden = false;
}
async function takeStop() {
  const tk = S.take; if (!tk) return;
  S.take = null;
  recInd(false); if ($('#s-recind')) $('#s-recind').hidden = true;
  const dur = (performance.now() - tk.t0) / 1000;
  if (tk.native) {
    if (dur < 2) { api('mic_record_stop', { save: false }).catch(() => { }); return toast('Too short to keep.'); }
    toast('Saving the take…');
    try {
      const t = await api('mic_record_stop');
      if (!t) return toast('Too short to keep.');
      if (t.bleed > 0.25) bleedWarn(); else toast('Take saved.', '', { label: 'Listen', run: () => takesSheet(tk.id, t.name) });
      takeReport(t);
    } catch (e) { toast(e.message, 'bad'); }
    return;
  }
  if (tk.rec.state !== 'inactive') { const done = new Promise(r => tk.rec.onstop = r); tk.rec.stop(); await done; }
  if (dur < 2 || tk.start == null) return toast('Too short to keep.');
  const type = tk.rec.mimeType || 'audio/webm';
  const blob = new Blob(tk.chunks, { type });
  const ext = type.includes('mp4') ? '.m4a' : type.includes('ogg') ? '.ogg' : '.webm';
  toast('Saving the take…');
  try {
    const token = await upload(new File([blob], 'take' + ext, { type }));
    const t = await api('save_take', { id: tk.id, token, start: tk.start, offset: tk.offset, duration: dur });
    if (t.bleed > 0.25) bleedWarn();
    else toast('Take saved.', '', { label: 'Listen', run: () => takesSheet(tk.id, t.name) });
  } catch (e) { toast(e.message, 'bad'); }
}
async function takesSheet(id, play) {
  const list = await api('takes', { id });
  const sh = sheet(`<h2>Your takes</h2>
    ${list.length ? `<div class="takes">${list.map(t => `<div class="take" data-n="${esc(t.name)}">
      <div class="row" style="gap:10px"><b>${esc(t.label || new Date(t.created * 1000).toLocaleString(uiLocale()))}</b><span class="faint mono">${fmtTime(t.duration)}</span>
        ${t.key ? `<span class="tag">${tr('Key')} ${keyText(t.key)}</span>` : ''}${t.dropouts > 0 ? `<span class="tag" title="${esc(tr('Some sound was lost while recording'))}">${esc(tr('Gaps'))}</span>` : ''}${t.clipped > 0 ? `<span class="tag" title="${esc(tr('Too loud for the microphone in places'))}">${esc(tr('Too loud'))}</span>` : ''}${t.start > 1 ? `<span class="faint">${tr('from')} ${fmtTime(t.start)}</span>` : ''}
        <span class="spacer"></span><button class="icon-btn" data-show title="Show in folder">${icon('folder', 18)}</button>${t.locked ? `<span class="faint" title="${tr('Locked in the Studio: unlock it there to delete it')}">${icon('lock', 18)}</span>` : `<button class="icon-btn" data-del title="Delete">${icon('trash', 18)}</button>`}</div>
      <audio controls preload="none" src="${media(t.url)}"></audio></div>`).join('')}</div>` :
      `<p class="muted">No takes yet. Press the record button (or R) while singing: your voice is recorded with its echo, then mixed with the music.</p>`}
    <div class="actions">${list.length ? `<button class="btn tonal" id="tk-studio">${icon('sliders', 18)} ${tr('Open in Studio')}</button>` : ''}<button class="btn primary" data-close>Close</button></div>`, { wide: true, onClose: () => $$('.take audio').forEach(a => a.pause()) });
  if ($('#tk-studio', sh.el)) $('#tk-studio', sh.el).onclick = () => { sh.close(); go('studio', { id }); };
  $$('.take', sh.el).forEach(el => {
    const t = list.find(x => x.name === el.dataset.n), a = $('audio', el);
    a.onplay = () => { player().pause(); $$('.take audio', sh.el).forEach(x => x !== a && x.pause()); };
    $('[data-show]', el).onclick = () => api('show_in_folder', { path: t.path });
    if ($('[data-del]', el)) $('[data-del]', el).onclick = async () => { if (await confirmSheet('Delete this take?', 'The recording is removed from your computer.', 'Delete', true)) { await call('delete_take', { name: t.name }); el.remove(); } };
    if (t.name === play) a.play().catch(() => { });
  });
}

// the microphone recorded the music too: say how to avoid it
function bleedWarn() {
  sheet(`<h2>The microphone also recorded the music</h2>
    <p class="muted">Your take is saved, but the music can be heard twice in it: once as the karaoke, once through the microphone.</p>
    <ul class="muted" style="line-height:1.7;padding-left:20px">
      <li>Sing with headphones, so the microphone only hears you.</li>
      <li>With speakers, turn on <b>Remove the music from the microphone</b> in the microphone settings (next to the microphone button).</li>
      <li>If your microphone setting picks up what the computer plays (a "Stereo Mix" or loopback input, or some headsets), choose another one there.</li></ul>
    <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}

// Settings › Karaoke and microphone
// which inputs the app's microphone can use: Input 1, Input 2…, or 1+2 (a stereo microphone)
function chanChoices(n) {
  const out = [];
  for (let c = 0; c < Math.min(n || 2, 8); c++) out.push([[c], tr('Input {n}').replace('{n}', c + 1)]);
  if ((n || 2) >= 2) out.push([[0, 1], tr('Inputs 1+2')]);
  return out;
}
function appDevice() {
  const st = S.boot.settings, list = S.micApp?.devices || [];
  return (st.mic_dev_key && list.find(d => d.name + '|' + d.api === st.mic_dev_key)) || list.find(d => d.id === st.mic_dev_app)
    || list.find(d => d.id === S.micApp?.default) || list[0];
}
async function drawMicSettings() {
  const box = $('#mic-set'); if (!box) return;
  if (!S.micApp) await micAppLoad();
  const ms = micSettings(), st = S.boot.settings, native = micNative();
  let devs = [];
  if (!native) try { devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput' && d.deviceId !== 'default' && d.deviceId !== 'communications'); } catch (e) { }
  const named = devs.some(d => d.label);
  const sw = (id, on) => `<label class="switch"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}><span></span></label>`;
  const dev = appDevice(), chans = JSON.stringify(st.mic_chans || [0]);
  box.innerHTML = `
    <div class="setting"><div><div class="t">Next song in the queue</div><div class="d">Its card shows during the end of a song, with a 10-second countdown. It starts this long after the song ends.</div></div>
      <div class="c"><div class="seg" id="ms-next">${[0, 1, 2, 3, 5].map(n => `<button data-n="${n}" class="${+(st.next_offset ?? 1) === n ? 'on' : ''}">${n} s</button>`).join('')}</div></div></div>
    ${S.micApp?.available ? `<div class="setting"><div><div class="t">Microphone handled by</div><div class="d">かしもち takes the sound straight from the sound card: less delay when you hear yourself, and only the input you sing into. The window's microphone is the simpler way, if the other doesn't work for you.</div></div>
      <div class="c"><div class="seg" id="ms-eng">${[['app', 'かしもち (less delay)'], ['window', 'The window']].map(([k, l]) => `<button data-e="${k}" class="${(st.mic_engine || 'app') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>` : ''}
    <div class="setting"><div><div class="t">Microphone</div><div class="d">${native || named ? 'The one you sing into' : 'Allow the microphone once to see the names of your microphones'}</div></div>
      <div class="c">${native ? `<select class="input notr" id="ms-dev" style="width:340px"><option value="">${tr('Default microphone')}</option>${(S.micApp.devices || []).map(d => `<option value="${d.id}" ${(st.mic_dev_key ? st.mic_dev_key === d.name + '|' + d.api : d.id === st.mic_dev_app) ? 'selected' : ''}>${esc(d.name)} · ${esc(d.api.replace('Windows ', ''))}</option>`).join('')}</select>`
        : named ? `<select class="input notr" id="ms-dev" style="width:320px"><option value="">${tr('Default microphone')}</option>${devs.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === ms.device ? 'selected' : ''}>${esc(d.label || 'Microphone ' + (i + 1))}</option>`).join('')}</select>`
        : `<button class="btn tonal" id="ms-allow">${icon('mic', 18)} Show my microphones</button>`}</div></div>
    <div class="setting"><div><div class="t">Test it</div><div class="d">Sing or speak: the bar moves with your voice</div>${S.mic ? `<div class="d">${tr('Delay when hearing yourself: about {n} ms').replace('{n}', micDelay())}${!native && ms.clean ? ' · ' + tr('Remove the music adds some') : ''}</div>` : ''}</div>
      <div class="c"><span class="mic-ctl ${S.mic ? 'on' : ''}" style="gap:10px"><button class="btn small tonal" id="ms-test">${S.mic ? tr('Stop') : tr('Test')}</button><span class="mic-meter" style="width:180px"><i id="s-level"></i></span></span></div></div>
    ${native ? `<div class="setting"><div><div class="t">${tr('Measure the delay')}</div><div class="d">${tr('A click goes out of the speakers and the microphone listens for it: how late you hear yourself, and how much takes move to sit on the music. Turn the speakers up a little.')}</div><div class="d" id="ms-mres"></div></div><div class="c" style="gap:8px"><button class="btn small" id="ms-meas">${tr('Measure')}</button></div></div>` : ''}
    <div class="setting"><div><div class="t">Microphone input</div><div class="d">${native ? (dev ? tr('{x} has {n} inputs: pick the one your microphone is plugged into.').replace('{x}', dev.name).replace('{n}', dev.channels) : '') : 'With an audio interface (two inputs), pick the one your microphone is plugged into.'}</div></div>
      <div class="c">${native ? `<div class="seg" id="ms-chn">${chanChoices(dev?.channels).map(([c, l]) => `<button data-c='${JSON.stringify(c)}' class="${JSON.stringify(c) === chans ? 'on' : ''}">${l}</button>`).join('')}</div>`
        : `<div class="seg" id="ms-ch">${[['both', 'Both'], ['1', 'Input 1'], ['2', 'Input 2']].map(([k, l]) => `<button data-c="${k}" class="${ms.channel === k ? 'on' : ''}">${l}</button>`).join('')}</div>`}</div></div>
    ${native ? '' : `<div class="setting"><div><div class="t">Remove the music from the microphone</div><div class="d">For speakers. With headphones, turn it off for a cleaner voice.</div></div><div class="c">${sw('ms-clean', ms.clean)}</div></div>`}
    <div class="setting"><div><div class="t">Hear yourself</div><div class="d">With headphones. Through speakers the microphone hears them too.</div></div><div class="c">${sw('ms-mon', ms.monitor)}</div></div>
    ${native && !isMac() && (S.micApp?.outputs || []).length && appDevice()?.api !== 'ASIO' ? `<div class="setting"><div><div class="t">${tr('Hear yourself through')}</div><div class="d">${tr('The music and your voice both play here, so they stay together. Some outputs add more delay than others: Measure the delay tells.')}</div></div><div class="c"><select class="input notr" id="ms-out" style="width:340px"><option value="">${tr("Windows' default output")}</option>${S.micApp.outputs.filter(o => o.api.includes('WASAPI') || o.api.includes('ASIO')).map(o => { const k = o.name + '|' + o.api; return `<option value="${esc(k)}" ${k === st.mic_out_name || o.name === st.mic_out_name ? 'selected' : ''}>${esc(o.name)}${o.api.includes('ASIO') ? ' · ASIO' : ''}</option>`; }).join('')}</select>${S.micApp.asio ? '' : `<div class="d" style="margin-top:6px">${tr('To hear yourself through an ASIO output (the least delay), turn on Use ASIO below.')}</div>`}</div></div>` : ''}
    <div class="setting"><div><div class="t">Echo</div></div><div class="c" style="width:260px"><input type="range" id="ms-echo" min="0" max="100" step="5" value="${Math.round(ms.echo * 100)}"><span class="mono" id="ms-ev" style="width:46px">${Math.round(ms.echo * 100)}%</span></div></div>
    <div class="setting"><div><div class="t">Microphone volume</div></div><div class="c" style="width:260px"><input type="range" id="ms-vol" min="20" max="300" step="10" value="${Math.round(ms.vol * 100)}"><span class="mono" id="ms-vv" style="width:46px">${Math.round(ms.vol * 100)}%</span></div></div>
    ${native && !isMac() ? `<div class="setting"><div><div class="t">Use ASIO</div><div class="d">For audio interfaces with an ASIO driver (Focusrite, Steinberg, Behringer…): the least delay. You hear yourself through the interface's own outputs. Takes effect when かしもち starts again.</div>${st.mic_asio && S.micApp?.asio && !S.micApp?.asio_inputs ? `<div class="d" style="color:var(--warn)">${tr("ASIO is on, but no ASIO driver was found. Install your interface's driver (Focusrite: Focusrite Control 2 or the Focusrite USB ASIO driver), then start かしもち again.")}</div>` : ''}</div><div class="c">${sw('ms-asio', !!st.mic_asio)}</div></div>` : ''}
    ${native && !isMac() ? `<div class="setting"><div><div class="t">${tr('Microphone for かしもち alone')}</div><div class="d">${tr('For USB microphones without ASIO: much less delay when hearing yourself. Other apps can\'t use the microphone while it\'s on here.')}</div></div><div class="c">${sw('ms-excl', !!st.mic_exclusive)}</div></div>
    <div class="setting"><div><div class="t">${tr('Microphone and speakers apart')}</div><div class="d">${tr('Less delay when hearing yourself through Windows. Turn it off if you hear crackles.')}</div></div><div class="c">${sw('ms-split', st.mic_split !== false)}</div></div>` : ''}`;
  hydrate(box);
  $$('input[type=range]', box).forEach(fillRange);
  if (androidOn()) {  // (the rows about the microphone: not on a phone yet)
    $$('.setting', box).slice(1).forEach(x => x.remove());
    box.insertAdjacentHTML('beforeend', `<div class="setting"><div><div class="t">${tr('Microphone')} · ${tr('Coming soon')}</div><div class="d">${esc(tr(ANDROID_PC.mic))}</div></div></div>`);
    $$('#ms-next button').forEach(b => b.onclick = () => { saveMic({ next_offset: +b.dataset.n }); $$('#ms-next button').forEach(x => x.classList.toggle('on', x === b)); });
    return;
  }
  const restart = () => { if (S.mic) micOn().then(() => drawMicSettings()); };
  if ($('#ms-eng')) $$('#ms-eng button').forEach(b => b.onclick = () => { const was = !!S.mic; micOff(); saveMic({ mic_engine: b.dataset.e }); setTimeout(async () => { if (was) await micOn(); drawMicSettings(); }, 150); });
  if ($('#ms-allow')) $('#ms-allow').onclick = async () => {
    try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach(t => t.stop()); } catch (e) { return noMic(); }
    drawMicSettings();
  };
  if ($('#ms-dev')) $('#ms-dev').onchange = e => { native ? saveMic((() => { const d = (S.micApp.devices || []).find(x => x.id === +e.target.value); return { mic_dev_app: e.target.value === '' ? null : +e.target.value, mic_dev_key: e.target.value === '' || !d ? '' : d.name + '|' + d.api, mic_chans: [0] }; })()) : saveMic({ mic_device: e.target.value }); native ? (S.mic ? restart() : drawMicSettings()) : restart(); };
  $$('#ms-next button').forEach(b => b.onclick = () => { saveMic({ next_offset: +b.dataset.n }); $$('#ms-next button').forEach(x => x.classList.toggle('on', x === b)); });
  $('#ms-test').onclick = async () => { if (S.mic) micOff(); else await micOn(); drawMicSettings(); };
  if ($('#ms-meas')) $('#ms-meas').onclick = () => measureDelay($('#ms-meas'), $('#ms-mres'));
  $$('#ms-ch button').forEach(b => b.onclick = () => { saveMic({ mic_channel: b.dataset.c }); $$('#ms-ch button').forEach(x => x.classList.toggle('on', x === b)); restart(); });
  $$('#ms-chn button').forEach(b => b.onclick = () => { saveMic({ mic_chans: JSON.parse(b.dataset.c) }); $$('#ms-chn button').forEach(x => x.classList.toggle('on', x === b)); restart(); });
  if ($('#ms-clean')) $('#ms-clean').onchange = e => { saveMic({ mic_clean: e.target.checked }); restart(); };
  if ($('#ms-excl')) $('#ms-excl').onchange = e => { saveMic({ mic_exclusive: e.target.checked }); restart(); };
  if ($('#ms-out')) $('#ms-out').onchange = e => { saveMic({ mic_out_name: e.target.value }); outSinkRefresh(); restart(); };  // the music follows (parts/out-sink.js)
  if ($('#ms-split')) $('#ms-split').onchange = e => { saveMic({ mic_split: e.target.checked }); restart(); };
  if ($('#ms-asio')) $('#ms-asio').onchange = e => { saveMic({ mic_asio: e.target.checked }); toast('Takes effect when かしもち starts again.'); };
  $('#ms-mon').onchange = e => { saveMic({ mic_monitor: e.target.checked }); micApply(); };
  $('#ms-echo').oninput = e => { $('#ms-ev').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_echo: +e.target.value / 100 }); micApply(); };
  $('#ms-vol').oninput = e => { $('#ms-vv').textContent = e.target.value + '%'; fillRange(e.target); saveMic({ mic_vol: +e.target.value / 100 }); micApply(); };
}

// ---------------------------------------------------------------- pitch and score
// The singer's melody (worked out once by the app from the separated voice) scrolls as notes; your voice, heard
// through the microphone, is the dot. A note counts as sung when you're within a semitone of it, in any octave
// (so anyone can sing along with any singer). The score is the share of the melody you sang.
const PT = { ref: null, notes: [], trail: [] };
async function pitchLoad(id) {
  PT.ref = null; PT.notes = []; PT.trail = []; PT.id = id; pitchRun();
  try {
    const [r, mel] = await Promise.all([api('pitch', { id }), api('notes_of', { id }).catch(() => null)]);
    if (PT.id !== id || !r) return;
    PT.ref = r; PT.voiced = r.frames.filter(Boolean).length;
    // the melody as the Studio shows it: fixed by hand, or the detected one tidied to the song's grid
    const notes = mel ? (mel.edited ? mel.notes : (S.song?.song?.id === id ? melodyFor(S.song, mel.detected || []) : mel.notes)) : null;
    if (notes && notes.length) {
      const hop = r.hop, ref = new Float32Array(r.frames.length);
      PT.notes = notes.map(([a, b, m]) => ({ i0: Math.max(0, Math.round(a / hop)), i1: Math.max(0, Math.round(b / hop) - 1), m: Math.round(m) })).filter(n => n.i1 >= n.i0);
      for (const n of PT.notes) for (let i = n.i0; i <= n.i1 && i < ref.length; i++) ref[i] = n.m;
      PT.melody = ref;
    } else { PT.notes = notesOf(r); PT.melody = null; }
  }
  catch (e) { }
}
function pitchRun() { PT.run = { hits: 0, ref: 0, last: -1 }; PT.hitAt = new Uint8Array(PT.ref ? PT.ref.frames.length : 0); }
function notesOf(ref) {
  const f = ref.frames, out = []; let cur = null;
  for (let i = 0; i < f.length; i++) {
    const v = f[i] / 10;
    if (!v) { cur = null; continue; }
    if (cur && Math.abs(v - cur.m) < 0.7) { cur.i1 = i; cur.sum += v; cur.n++; cur.m = cur.sum / cur.n; }
    else { cur = { i0: i, i1: i, sum: v, n: 1, m: v }; out.push(cur); }
  }
  return out.filter(n => n.i1 - n.i0 >= 3).map(n => ({ i0: n.i0, i1: n.i1, m: Math.round(n.m) }));
}
// YIN on the microphone (brought down to about 16 kHz): the note being sung, or 0
function detectPitch(buf, rate) {
  const ds = Math.max(1, Math.round(rate / 16000)), sr = rate / ds, n = Math.floor(buf.length / ds);
  const x = PT.x && PT.x.length === n ? PT.x : (PT.x = new Float32Array(n));
  let e = 0;
  for (let i = 0; i < n; i++) { let s = 0; for (let k = 0; k < ds; k++) s += buf[i * ds + k]; x[i] = s / ds; e += x[i] * x[i]; }
  if (Math.sqrt(e / n) < 0.008) return 0;
  const tmin = Math.floor(sr / 1000), tmax = Math.min(Math.floor(sr / 70), Math.floor(n / 2)), W = n - tmax;
  const dn = PT.dn && PT.dn.length === tmax + 2 ? PT.dn : (PT.dn = new Float32Array(tmax + 2));
  let cum = 0; dn[0] = 1;
  for (let t = 1; t <= tmax; t++) { let s = 0; for (let i = 0; i < W; i++) { const v = x[i] - x[i + t]; s += v * v; } cum += s; dn[t] = cum ? s * t / cum : 1; }
  let tau = -1;
  for (let t = tmin; t < tmax; t++) if (dn[t] < 0.15) { while (t + 1 < tmax && dn[t + 1] < dn[t]) t++; tau = t; break; }
  if (tau < 1) return 0;
  const y0 = dn[tau - 1], y1 = dn[tau], y2 = dn[tau + 1], den = y0 - 2 * y1 + y2;
  const tt = den ? tau + 0.5 * (y0 - y2) / den : tau;
  return tt > 0 ? 69 + 12 * Math.log2(sr / tt / 440) : 0;
}
function pitchLoop() {
  requestAnimationFrame(pitchLoop);
  const cv = document.getElementById('s-pitch');
  const show = !PITCH_PARKED && S.page === 'sing' && cv && PT.ref && S.mic && S.boot.settings.sing_pitch !== false;
  if (cv) cv.hidden = !show;
  if (!show) return;
  const p = player(), hop = PT.ref.hop, t = p.currentTime - (S.song.song.sync || 0);
  const key = S.song.stems_key ? (S.song.karaoke?.key || 0) : 0;
  const refAt = i => { const v = PT.melody ? PT.melody[i] : PT.ref.frames[i] / 10; return v ? v + key : 0; };
  const idx = Math.round(t / hop), ref = refAt(idx);
  // your voice, brought to the octave of the melody
  let me;
  if (S.mic.native) me = S.mic.pitch || 0;
  else { S.mic.analyser.getFloatTimeDomainData(S.mic.buf); me = detectPitch(S.mic.buf, S.mic.ctx.sampleRate); }
  const target = ref || PT.lastRef || 60;
  if (me) me += 12 * Math.round((target - me) / 12);
  if (ref) PT.lastRef = ref;
  const hit = !!(ref && me && Math.abs(me - ref) <= 1);
  if (!p.paused && idx !== PT.run.last && idx >= 0) {
    PT.run.last = idx;
    if (ref) { PT.run.ref++; if (hit) { PT.run.hits++; PT.hitAt[idx] = 1; } }
    PT.trail.push({ t, m: me, hit });
  }
  PT.trail = PT.trail.filter(x => x.t > t - 2 && x.t <= t + 0.05);
  // draw: 6 seconds, the playhead at a quarter
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== W * dpr || cv.height !== H * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
  const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
  const span = 6, x0 = W * 0.25, pps = W / span, tA = t - span * 0.25, tB = tA + span;
  const vis = PT.notes.filter(n => n.i1 * hop >= tA && n.i0 * hop <= tB);
  let lo = Math.min(...vis.map(n => n.m + key), (me || 99)), hi = Math.max(...vis.map(n => n.m + key), (me || 0));
  if (!isFinite(lo) || !isFinite(hi) || lo > hi) { lo = (PT.lo ?? 55); hi = (PT.hi ?? 67); }
  if (hi - lo < 12) { const mid = (hi + lo) / 2; lo = mid - 6; hi = mid + 6; }
  PT.lo = PT.lo == null ? lo - 1 : PT.lo + (lo - 1 - PT.lo) * 0.08; PT.hi = PT.hi == null ? hi + 1 : PT.hi + (hi + 1 - PT.hi) * 0.08;
  const y = m => 8 + (H - 16) * (1 - (m - PT.lo) / (PT.hi - PT.lo)), bh = Math.max(5, (H - 16) / (PT.hi - PT.lo) * 0.7);
  const X = tt => x0 + (tt - t) * pps;
  const fill = getComputedStyle(document.documentElement).getPropertyValue('--k-fill').trim() || '#ffd84d';
  for (const n of vis) {
    const m = n.m + key, yy = y(m) - bh / 2;
    c.fillStyle = 'rgba(255,255,255,.28)'; roundRect(c, X(n.i0 * hop), yy, (n.i1 - n.i0 + 1) * hop * pps, bh, bh / 2); c.fill();
    c.fillStyle = fill;  // the parts you sang
    for (let i = n.i0; i <= n.i1; i++) if (PT.hitAt[i]) c.fillRect(X(i * hop), yy, hop * pps + 0.5, bh);
  }
  c.fillStyle = 'rgba(255,255,255,.55)'; c.fillRect(x0 - 1, 0, 2, H);
  for (const d of PT.trail) if (d.m) { c.fillStyle = d.hit ? '#3ddc84' : 'rgba(255,120,110,.85)'; c.beginPath(); c.arc(X(d.t), y(d.m), 2.6, 0, 7); c.fill(); }
  if (me) { c.fillStyle = hit ? '#3ddc84' : '#ff786e'; c.beginPath(); c.arc(x0, y(me), 6, 0, 7); c.fill(); }

}
function roundRect(c, x, y, w, h, r) { r = Math.min(r, w / 2, h / 2); c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath(); }
requestAnimationFrame(pitchLoop);

// finer timing arrived (worked out again on the separated voice): the fill follows it at once
S.listeners.timing.push(m => {
  if (S.page !== 'sing' || S.song?.song?.id !== m.id) return;
  api('song', { id: m.id }).then(d => {
    if (S.song?.song?.id !== m.id) return;
    d.lines.forEach((l, i) => { if (S.song.lines[i]) Object.assign(S.song.lines[i], { kt: l.kt, start: l.start, end: l.end }); });  // (F17: lines moved out of breaks)
    S.song.song.sync = d.song.sync; S.vid.ka = undefined; singLyrics(true);
  }).catch(() => { });
});

// ---------------------------------------------------------------- saving files
async function saveInstrumental(id) {
  try { const r = await api('export_instrumental', { id }); toast('The instrumental is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: r.path }) }); }
  catch (e) { toast(e.message, 'bad'); }
}
async function saveKaraokePack(id) {  // for other karaoke players: the music and its .lrc, side by side
  try { const r = await api('export_karaoke_pack', { id }); toast(tr('The instrumental and its timed lyrics are saved.'), '', { label: tr('Show'), run: () => api('show_in_folder', { path: r.path }) }); }
  catch (e) { toast(e.message, 'bad'); }
}
async function saveKaraokeVideo(id) {
  try { await api('export_karaoke_video', { id }); } catch (e) { return toast(e.message, 'bad'); }
  const box = $('#kara-box');
  if (box) box.innerHTML = kvidBar(0);
  toast('Making the karaoke video… You can keep singing meanwhile.');
}
function kvidBar(p) {
  const pct = Math.round(p * 100);
  return `<div class="vdl"><div class="vdl-head"><span class="vdl-t">${icon('film', 16)} ${tr('Making the karaoke video')}</span>
    <button class="icon-btn" id="kv-stop" title="Stop" style="width:28px;height:28px">${icon('close', 14)}</button></div>
    <div class="vdl-track"><span id="kv-fill" style="width:${pct}%"></span></div><div class="faint mono" id="kv-eta">${pct}%</div></div>`;
}
S.listeners.kvid = [m => {
  if (m.done) toast('The karaoke video is saved.', '', { label: 'Show', run: () => api('show_in_folder', { path: m.path }) });
  if (m.error) toast(m.error, 'bad');
  if (m.stopped) toast('Stopped.');
  const box = $('#kara-box');
  if (!box || S.song?.song?.id !== m.id || S.page !== 'sing') return;
  if (m.done || m.error || m.stopped) { box.innerHTML = ''; return; }
  if (!$('#kv-fill')) box.innerHTML = kvidBar(m.progress || 0);
  $('#kv-fill').style.width = Math.round((m.progress || 0) * 100) + '%'; $('#kv-eta').textContent = Math.round((m.progress || 0) * 100) + '%';
  $('#kv-stop').onclick = () => api('stop_karaoke_video', { id: m.id });
}];
