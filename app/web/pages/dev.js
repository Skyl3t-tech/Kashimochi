// Developer tools: only where data/dev.txt exists (S.boot.dev); Ctrl+Shift+D, or Settings › About. Not translated
// (the whole page is .notr): it's for us. Part of the window's scripts (index.html loads them in order).
// ================================================================ DEV
async function pageDev() {
  const navAt = S.nav;
  if (!S.boot.dev) return go('settings');
  const info = await api('dev_info').catch(e => ({ error: e.message }));
  if (navAt !== S.nav) return;
  const a = info.audio || {}, i = a.info || {};
  const row = (k, v) => `<tr><td class="faint" style="padding:2px 14px 2px 0;white-space:nowrap">${esc(k)}</td><td class="mono">${esc(v ?? '')}</td></tr>`;
  $('#main').innerHTML = `<div class="page notr"><div class="hero" style="justify-content:flex-start;gap:14px"><button class="icon-btn" id="dv-back" title="Back">${icon('back')}</button><div><h1>Developer tools</h1><div class="sub">Only on this computer (data/dev.txt). Not in releases.</div></div></div>
    <div class="section-title">This copy</div>
    <div class="card"><table>${row('Version', info.version)}${row('Python', info.python)}${row('System', info.os)}${row('Data', info.data)}${row('ASIO loaded', info.asio_env ? 'yes' : 'no')}</table>
      <div class="row" style="gap:8px;margin-top:12px"><button class="btn small" id="dv-reload">Reload the window</button><button class="btn small tonal" id="dv-logs">Open the log folder</button></div></div>
    <div class="section-title">Microphone</div>
    <div class="card">
      <table>${a.running ? row('Device', i.device) + row('Rate', i.rate + ' Hz') + row('Ways', [i.exclusive ? 'alone' : 'shared', i.split ? 'two streams, out: ' + (i.out_device || '') : 'one stream'].join(' · ')) + row('Reported', a.report?.text) : row('State', 'off')}</table>
      <div class="row" style="gap:8px;margin-top:12px;flex-wrap:wrap">
        <button class="btn small" id="dv-mic">${S.mic ? 'Microphone off' : 'Microphone on'}</button>
        <button class="btn small" id="dv-meas">Measure the delay</button>
        <button class="btn small" id="dv-cmp">Compare ways (~15 s)</button>
      </div>
      <div class="mono" id="dv-mres" style="margin-top:10px;white-space:pre-wrap"></div>
      <div class="row" style="gap:18px;margin-top:12px;flex-wrap:wrap">
        ${[['mic_split', 'Two streams'], ['mic_exclusive', 'Microphone alone'], ['mic_asio', 'ASIO (at next start)']].map(([k, l]) => `<label class="row" style="gap:8px"><input type="checkbox" data-dvs="${k}" ${S.boot.settings[k] ? 'checked' : ''}> ${l}</label>`).join('')}
      </div>
      <details style="margin-top:12px"><summary>Devices</summary><pre class="mono" style="font-size:12px;white-space:pre-wrap">${esc(JSON.stringify(a.devices, null, 1))}</pre></details>
    </div>
    <div class="section-title">Log</div>
    <div class="card">
      <div class="row" style="gap:8px"><input class="input" id="dv-grep" placeholder="Only lines with… (e.g. audio)" value="${esc(S.devGrep || '')}" style="width:280px"><button class="btn small" id="dv-lref">Refresh</button><label class="row" style="gap:6px"><input type="checkbox" id="dv-auto"> every 2 s</label></div>
      <pre id="dv-log" class="mono" style="font-size:12px;max-height:420px;overflow:auto;white-space:pre-wrap;margin-top:10px"></pre>
    </div>
    <div class="section-title">Settings, as stored</div>
    <div class="card">
      <div class="row" style="gap:8px;flex-wrap:wrap"><input class="input" id="dv-key" placeholder="key" style="width:220px" list="dv-keys"><datalist id="dv-keys">${Object.keys(S.boot.settings).sort().map(k => `<option value="${esc(k)}">`).join('')}</datalist>
        <input class="input mono" id="dv-val" placeholder="JSON value" style="width:320px"><button class="btn small" id="dv-set">Set</button></div>
      <div class="faint" id="dv-cur" style="margin-top:8px"></div>
    </div>
    <div class="section-title">Mochi</div>
    <div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">
      <button class="btn small" data-m="help">Help message</button><button class="btn small" data-m="help2">Help with a Settings link</button>
      <button class="btn small" data-m="cheer">Messages</button><button class="btn small" data-m="tour">Tour</button><button class="btn small" data-m="news">What's new</button>
    </div></div></div>`;
  hydrate($('#main'));
  $('#dv-back').onclick = () => go('settings');
  $('#dv-reload').onclick = () => location.reload();
  $('#dv-logs').onclick = () => api('open_logs');
  const res = $('#dv-mres');
  $('#dv-mic').onclick = async () => { if (S.mic) micOff(); else await micOn(); pageDev(); };
  $('#dv-meas').onclick = () => measureDelay($('#dv-meas'), res);
  $('#dv-cmp').onclick = async () => {
    const b = $('#dv-cmp'); b.disabled = true; res.textContent = 'Measuring…';
    try {
      if (!S.mic) await micOn();
      const r = await api('dev_mic_compare');
      res.textContent = r.rows.map(x => `${x.way.padEnd(32)} ${x.ms ? x.ms + ' ms' : 'not heard'}   (reported ${x.reported ?? '?'} ms${x.way.includes('alone') && !x.exclusive ? ', refused' : ''})${x.error ? '  ' + x.error : ''}`).join('\n');
    } catch (e) { res.textContent = e.message; }
    b.disabled = false;
  };
  $$('[data-dvs]').forEach(c => c.onchange = async () => {
    S.boot.settings = await api('settings_update', { values: { [c.dataset.dvs]: c.checked } });
    if (S.mic && c.dataset.dvs !== 'mic_asio') { await micOn(); pageDev(); }
  });
  // the log
  const log = $('#dv-log');
  const loadLog = async () => {
    S.devGrep = $('#dv-grep')?.value || '';
    const r = await api('dev_log', { grep: S.devGrep }).catch(e => ({ text: e.message }));
    if (!log.isConnected) return;
    const end = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
    log.textContent = r.text;
    if (end) log.scrollTop = log.scrollHeight;
  };
  $('#dv-lref').onclick = loadLog;
  $('#dv-grep').onkeydown = e => { if (e.key === 'Enter') loadLog(); };
  $('#dv-auto').onchange = e => {
    clearInterval(S.devTimer);
    if (e.target.checked) S.devTimer = setInterval(() => log.isConnected ? loadLog() : clearInterval(S.devTimer), 2000);
  };
  loadLog().then(() => { log.scrollTop = log.scrollHeight; });
  // raw settings
  const showCur = () => { const k = $('#dv-key').value.trim(); $('#dv-cur').textContent = k in S.boot.settings ? 'now: ' + JSON.stringify(S.boot.settings[k]) : ''; };
  $('#dv-key').oninput = showCur;
  $('#dv-set').onclick = async () => {
    const k = $('#dv-key').value.trim(); if (!k) return;
    let v; try { v = JSON.parse($('#dv-val').value); } catch { return toast('Not JSON (strings need quotes).', 'bad'); }
    await api('dev_setting', { key: k, value: v });
    await reloadBoot(); showCur(); toast(`${k} set.`);
  };
  // Mochi
  $$('[data-m]').forEach(b => b.onclick = () => ({
    help: () => mochiHelp('Something went wrong. Try again. If it happens again, send a problem report from Settings › About.', { detail: 'KeyError: test' }),
    help2: () => mochiHelp('Set up a translation service first (Settings › Translations).'),
    cheer: () => mochiCheer(true), tour: () => mochiTour(), news: () => mochiNews(true),
  })[b.dataset.m]());
}
