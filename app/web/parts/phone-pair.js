// Settings › Your phone (computer only): かしもち on a phone on the same Wi-Fi, served by this computer
// (features/phone). The switch, the QR code a phone scans to join (a code good for 5 minutes), and the phones that
// joined, each one can be forgotten. On a phone (S.remote): pairing from the QR code's link, before anything else.
const REMOTE = !['127.0.0.1', 'localhost', '::1', '[::1]'].includes(location.hostname);

// on a phone: is it joined? (its key in the page's storage, or the cookie the computer gave it)
async function phoneKeyWorks() {
  try {
    const r = await fetch('/api/boot', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN }, body: '{}' });
    return r.ok && (await r.json()).ok;
  } catch (e) { return false; }
}
// on a phone: the QR code's link (?pair=…) for a key of its own, kept in the browser (and as a cookie). Opened again
// once joined (a reload, "desktop site", the link scanned twice): the key it has is kept and the code is dropped.
async function phoneJoin(typed) {
  const code = typed || new URLSearchParams(location.search).get('pair');
  if (!REMOTE || !code) return false;
  if (!typed && /Android/.test(navigator.userAgent) && !S.pairHere) { phoneChoice(code); return true; }
  const name = /iPhone|iPad/.test(navigator.userAgent) ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android phone' : 'Phone';
  try {
    const r = await fetch('/pair', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code, name }) });
    const j = await r.json();
    if (!j.token) throw new Error(j.error || 'Pairing failed');
    if (j.joined && TOKEN) { history.replaceState(null, '', '/'); return false; }  // nothing to change
    try { localStorage.setItem('km_key', j.token); } catch (e) { }
    location.replace('/');
  } catch (e) {
    phoneGate(e.message === 'Pairing failed' ? '' : e.message);
  }
  return true;
}
// an Android phone that scanned the QR code: the code links the phone app (kashimochi://pair, opened by the app:
// android.js androidPair) or this browser, not both: asked before it's used (V, 22 Dec)
async function phoneChoice(code) {
  await loadI18n('').catch(() => { }); await basicsSetup();
  const link = 'kashimochi://pair?' + new URLSearchParams({ at: location.host, code });
  document.body.innerHTML = `<div class="phone-gate"><img src="logo.svg" alt=""><h1>${esc(tr('Add {app} to this phone').replace('{app}', appName()))}</h1>
    <p>${tr('The app gets this computer’s songs and plays them anywhere. The browser plays them from the computer, on the same Wi-Fi.')}</p>
    <a class="btn primary" id="pg-app" href="${esc(link)}">${tr('Link the app')}</a>
    <button class="btn" id="pg-here">${tr('Use it in this browser')}</button>
    <p class="faint">${tr('Nothing happens? Install the app, or update it to the newest version.')}</p></div>`;
  $('#pg-here').onclick = async () => { S.pairHere = true; if (!(await phoneJoin())) location.replace('/'); };
}
// on a phone without a key: how to get one (scan the QR code, or type the code shown under it)
function phoneGate(error = '') {
  document.body.innerHTML = `<div class="phone-gate"><img src="logo.svg" alt=""><h1>かしもち</h1>
    <p>On the computer, open かしもち › Settings › Your phone, then scan the QR code with this phone.</p>
    <p>Or type the code shown under it:</p>
    <form class="pg-form"><input class="input" id="pg-code" placeholder="ABCD-EFGH" autocomplete="one-time-code" autocapitalize="characters" spellcheck="false" maxlength="12">
      <button class="btn primary" type="submit">Join</button></form>
    ${error ? `<p class="pg-err">${esc(error)}</p>` : ''}</div>`;
  const f = $('.pg-form');
  f.onsubmit = e => { e.preventDefault(); const v = $('#pg-code').value.trim(); if (v) phoneJoin(v); };
}

let qrLoad = null;
function qrScript() {  // the QR code library (MIT, Kazuhiko Arase), only when needed
  return qrLoad ||= new Promise((ok, no) => { const s = document.createElement('script'); s.src = 'vendor/qrcode.js'; s.onload = ok; s.onerror = no; document.head.appendChild(s); });
}
async function drawPhone() {
  const box = $('#phone-set'); if (!box || REMOTE) return;
  if (typeof androidOn === 'function' && androidOn()) return drawPull(box);  // the Android app: get songs from a computer (parts/transfer.js)
  let st;
  try { st = await api('phone_status'); } catch (e) { box.innerHTML = `<div class="setting"><div class="d">${esc(e.message)}</div></div>`; return; }
  const when = t => t ? new Date(t * 1000).toLocaleDateString(uiLocale()) : '';
  // the address in the QR code: the likeliest home-network one first (features/phone/net.py); another can be picked
  // when the phone can't connect (a VPN or a virtual adapter, task #64)
  const pick = S.phoneAddr < st.urls.length ? S.phoneAddr : 0;
  box.innerHTML = `<div class="setting"><div><div class="t">${tr('Use かしもち on your phone')}</div>
      <div class="d">${tr('Your phone opens かしもち from this computer, on the same Wi-Fi: nothing goes through the internet. かしもち has to stay open here. Windows may ask to allow it on your network: allow private networks.')}</div></div>
      <div class="c"><label class="switch"><input type="checkbox" id="ph-on" ${st.on ? 'checked' : ''}><span></span></label></div></div>
    ${st.error ? `<div class="setting"><div class="d" style="color:var(--bad)">${esc(st.error)}</div></div>` : ''}
    ${st.on ? `<div class="setting"><div><div class="t">${tr('Add a phone')}</div>
      <div class="d">${st.pair ? tr('Scan this with the phone’s camera. It works for one phone, for 5 minutes.') : tr('Show a QR code, then scan it with the phone’s camera.')} ${tr('On an Android phone, it can link the app too.')}</div>
      ${st.pair ? `<div class="ph-qr" id="ph-qr"></div>
        <div class="d">${tr('If the camera can’t read it: open this address on the phone, then type the code.')}</div>
        <div class="ph-code notr"><span class="mono">${esc(st.urls[pick] || '')}</span><b class="mono">${esc(st.pair.code)}</b></div>
        ${st.urls.length > 1 ? `<div class="d">${tr('Phone can’t connect? Try another address of this computer:')}</div>
          <div class="row notr" style="gap:6px;flex-wrap:wrap;margin-top:4px">${st.urls.map((u, n) => n === pick ? '' : `<button class="btn small tonal mono" data-addr="${n}">${esc(u.replace(/^https?:\/\/|\/$/g, ''))}</button>`).join('')}</div>` : ''}
        <div class="d">${tr('A VPN on this computer or on the phone can block the connection: in the VPN app, allow local network access (often called LAN access or local network sharing).')}</div>` : ''}
      ${st.urls.length ? '' : `<div class="d" style="color:var(--bad)">${tr('This computer doesn’t seem to be on a network.')}</div>`}</div>
      <div class="c"><button class="btn" id="ph-pair">${st.pair ? tr('New code') : tr('Show the QR code')}</button></div></div>` : ''}
    ${st.devices.length ? `<div class="setting"><div style="flex:1"><div class="t">${tr('Phones')}</div>
      ${st.devices.map(d => `<div class="row" style="gap:10px;margin-top:8px"><span>${esc(tr(d.name))}</span><span class="faint">${tr('added {x}').replace('{x}', when(d.added))} · ${tr('last used {x}').replace('{x}', when(d.seen))}</span><span class="spacer"></span><button class="btn small tonal" data-forget="${esc(d.id)}">${tr('Forget')}</button></div>`).join('')}</div></div>` : ''}`;
  if (st.on) drawIphoneSpace(box);
  drawTransfer(box);  // send the songs to the phone app (parts/transfer.js)
  $('#ph-on', box).onchange = async e => { try { await api('phone_set', { on: e.target.checked }); } catch (x) { mochiHelp(x.message, { detail: x.detail }); } drawPhone(); };
  $$('[data-addr]', box).forEach(b => b.onclick = () => { S.phoneAddr = +b.dataset.addr; drawPhone(); });
  if ($('#ph-pair', box)) $('#ph-pair', box).onclick = async () => { await call('phone_pair'); drawPhone(); };
  $$('[data-forget]', box).forEach(b => b.onclick = async () => { await call('phone_forget', { id: b.dataset.forget }); drawPhone(); });
  if (st.pair) {
    try {
      await qrScript();
      const q = window.qrcode(0, 'M'); q.addData(st.pair.urls[pick]); q.make();
      $('#ph-qr', box).innerHTML = q.createSvgTag({ cellSize: 5, margin: 3, scalable: true });
    } catch (e) { $('#ph-qr', box).textContent = 'QR code unavailable'; }
    clearTimeout(S.phoneT); S.phoneT = setTimeout(() => $('#phone-set') && drawPhone(), (st.pair.left + 1) * 1000);  // the code runs out
  }
}
// how much room the iPhone copies may take on this computer (features/karaoke/ios.py: one file per song with the
// video and the sound in it, made when an iPhone plays it; past this size the ones played longest ago go)
async function drawIphoneSpace(box) {
  let sp; try { sp = await api('iphone_space'); } catch (e) { return; }
  const row = document.createElement('div'); row.className = 'setting';
  const gb = n => (n / 1024 ** 3).toFixed(n < 1024 ** 3 ? 2 : 1) + ' GB';
  row.innerHTML = `<div><div class="t">${tr('Room for iPhone videos')}</div>
    <div class="d">${tr('An iPhone plays each song as one file with the video and the sound in it, made on this computer when it’s played. Past this size, the ones played longest ago are removed (made again in a few seconds if played).')}</div>
    ${/Mac/.test(navigator.platform) && !REMOTE ? `<div class="d">${tr('On this Mac, the sounds made for the guide vocal’s levels (up to 3 per song) count here too.')}</div>` : ''}
    <div class="d">${tr('{x} used').replace('{x}', gb(sp.used))}</div></div>
    <div class="c"><select class="input notr" id="ph-space" style="width:120px">${[1, 2, 5, 10, 20].map(n => `<option value="${n}" ${+sp.gb === n ? 'selected' : ''}>${n} GB</option>`).join('')}</select></div>`;
  box.appendChild(row);
  $('#ph-space', row).onchange = e => api('settings_update', { values: { iphone_cache_gb: +e.target.value } }).then(v => { S.boot.settings = v; });
}
