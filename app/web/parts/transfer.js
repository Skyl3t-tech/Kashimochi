// Computer → phone app (features/transfer, spec §4). On a computer: Settings › Your phone › "Send my songs to the phone
// app" opens a 30-minute window with an address and a code. In the Android app: the same section is "Get songs from my
// computer": type them, the songs come over the Wi-Fi (resumable, each file checked), and are added to the
// phone's or replace them, as the person chooses (V, 23 Dec); the songs a replaced library held can be brought back.
const gbs = n => (n / 1024 ** 3).toFixed(n < 10 * 1024 ** 3 ? 2 : 1) + ' GB';

// ---- the computer
async function drawTransfer(box) {
  let st; try { st = await api('transfer_status'); } catch (e) { return; }
  let row = $('#xfer-row', box);
  if (!row) { row = document.createElement('div'); row.className = 'setting'; row.id = 'xfer-row'; box.appendChild(row); }
  if (!st.open) {
    row.innerHTML = `<div><div class="t">${tr('Send my songs to the phone app')}</div>
      <div class="d">${tr('The Android app gets this computer’s songs with their lyrics, timings, translations, decks, cards and review progress, over the same Wi-Fi. On the phone, you choose whether they are added to its songs or replace them. Settings and keys stay here.')}</div></div>
      <div class="c"><button class="btn" id="xfer-open">${tr('Open for 30 minutes')}</button></div>`;
    $('#xfer-open', row).onclick = async () => { await call('transfer_open'); drawTransfer(box); };
    clearInterval(S.xferT); return;
  }
  const mins = Math.max(1, Math.round(st.left / 60));
  const ready = st.state === 'ready';
  row.innerHTML = `<div style="flex:1"><div class="t">${tr('Send my songs to the phone app')}</div>
    ${st.state === 'error' ? `<div class="d" style="color:var(--bad)">${esc(st.error)}</div>` : ''}
    ${st.state === 'preparing' ? `<div class="d">${tr('Getting the songs ready…')} ${Math.round(st.progress * 100)}%</div>
      <div class="progress"><div style="width:${st.progress * 100}%"></div></div>` : ''}
    ${ready ? `<div class="d">${tr('Ready: {n} files, {x}.').replace('{n}', st.files).replace('{x}', gbs(st.size))}${st.served ? ' ' + tr('Sent: {x}.').replace('{x}', gbs(st.served)) : ''}</div>` : ''}
    <div class="d">${tr('In the phone app: Settings › Your phone › Get songs from my computer, then type this address and code:')}</div>
    <div class="ph-code notr"><span class="mono">${esc((st.urls[0] || '').replace(/^https?:\/\/|\/$/g, ''))}</span><b class="mono">${esc(st.pair?.code || '')}</b></div>
    ${st.urls.length > 1 ? `<div class="d">${tr('Phone can’t connect? Try another address of this computer:')} <span class="mono notr">${st.urls.slice(1).map(u => esc(u.replace(/^https?:\/\/|\/$/g, ''))).join(' · ')}</span></div>` : ''}
    <div class="d">${tr('A phone app that’s already paired needs no code: just press Get the songs there.')}</div>
    <div class="d">${tr('Open for {n} more minutes. A code works for one phone, for 5 minutes; a new one shows by itself.').replace('{n}', mins)}</div></div>
    <div class="c"><button class="btn" id="xfer-close">${tr('Stop sending')}</button></div>`;
  $('#xfer-close', row).onclick = async () => { await call('transfer_close'); drawTransfer(box); };
  clearInterval(S.xferT);
  S.xferT = setInterval(() => { if ($('#xfer-row')) drawTransfer(box); else clearInterval(S.xferT); }, 3000);
}

// ---- the Android app
async function drawPull(box) {
  // two draws can cross (the press of the button and the event that comes right after): only the newest one draws
  // (V, 22 Dec: an answer from before the error put "Connecting…" back for good)
  const turn = S.pullTurn = (S.pullTurn || 0) + 1;
  let st, err; try { st = await api('pull_status'); } catch (e) { err = e; }
  if (turn !== S.pullTurn) return;
  clearTimeout(S.pullT);
  if (err) { const e = err; box.innerHTML = `<div class="setting"><div class="d">${esc(e.message)}</div></div>`; return; }
  box.setAttribute('data-pc', '');  // (not replaced by android.js's "on a computer" card)
  const note = `<div class="setting"><div><div class="d faint">${esc(tr(ANDROID_PC.phone))}</div></div></div>`;
  const head = `<div class="t">${tr('Get songs from my computer')}</div>`;
  if (st.state === 'working') {
    const frac = st.progress || 0;
    box.innerHTML = `<div class="setting"><div style="flex:1">${head}
      <div class="d" id="pull-step">${esc(tr(st.step || ''))}</div>
      <div class="progress" id="pull-bar"><div style="width:${frac * 100}%"></div></div>
      <div class="d" id="pull-size">${st.total ? tr('{a} of {b}').replace('{a}', gbs(st.done)).replace('{b}', gbs(st.total)) : ''}</div></div>
      <div class="c"><button class="btn" id="pull-stop">${tr('Stop')}</button></div></div>${note}`;
    $('#pull-stop', box).onclick = async e => { e.currentTarget.disabled = true; await api('pull_stop').catch(() => { }); drawPull(box); };
    const look = () => { S.pullT = setTimeout(async () => {  // (should an event be missed)
      const now = await api('pull_status').catch(() => null);
      if (turn !== S.pullTurn || !box.isConnected) return;
      if (now) S.listeners.pull[0](now);
      if (turn === S.pullTurn) look();
    }, 2000); };
    look();
    return;
  }
  if (st.state === 'done' && st.placed && !S.pullAgain) {  // (V, 22 Dec) in place without closing the app
    box.innerHTML = `<div class="setting"><div style="flex:1">${head}
      <div class="d">${esc(pullDone(st))}</div></div>
      <div class="c" style="gap:8px"><button class="btn" id="pull-again">${tr('Get the songs again')}</button><button class="btn primary" id="pull-open">${tr('Open the library')}</button></div></div>${note}`;
    $('#pull-again', box).onclick = () => { S.pullAgain = true; drawPull(box); };
    $('#pull-open', box).onclick = () => go('library');
    drawKept(box, turn);
    return;
  }
  if (st.waiting && st.state !== 'stopped') {
    box.innerHTML = `<div class="setting"><div style="flex:1">${head}
      <div class="d">${st.songs != null ? tr('{n} songs are here.').replace('{n}', st.songs) + ' ' : ''}${tr('They replace this phone’s library as soon as the song being processed is done (the library here now is kept aside).')}</div></div>
      <div class="c"><button class="btn" id="pull-cancel">${tr('Cancel')}</button></div></div>${note}`;
    $('#pull-cancel', box).onclick = async () => { if (await call('cancel_restore')) toast(tr('Cancelled: this phone keeps its own library.')); drawPull(box); };
    return;
  }
  const again = st.paired && ['error', 'stopped'].includes(st.state), asks = !st.paired || S.pullOther;
  box.innerHTML = `<div class="setting"><div style="flex:1">${head}
    <div class="d">${st.paired ? tr('This phone is paired with your computer ({x}). On the computer, open Settings › Your phone › Send my songs to the phone app, then press Get the songs here: no code needed. Both on the same Wi-Fi. If this phone has songs already, you choose: add the computer’s songs to them, or replace them.').replace('{x}', `<span class="mono notr">${esc(st.from)}</span>`) : tr('On the computer: Settings › Your phone › Send my songs to the phone app. Then type here the address and the code it shows. Both on the same Wi-Fi. If this phone has songs already, you choose: add the computer’s songs to them, or replace them.')}</div>
    ${st.paired ? '' : `<div class="d">${tr('Quicker: on the computer, open Settings › Your phone › Add a phone, scan the QR code with this phone’s camera, then choose Link the app.')}</div>`}
    ${st.error ? `<div class="d" style="color:var(--bad)">${esc(tr(st.error))}</div>` : ''}
    ${st.state === 'stopped' ? `<div class="d">${tr('Stopped. Continue carries on from where it stopped.')}</div>` : ''}
    ${asks ? `${st.paired ? `<div class="d">${tr('Same computer with a new address: leave the code empty. Another computer: type its code.')}</div>` : ''}<div class="row notr" style="gap:8px;flex-wrap:wrap;margin-top:8px">
      <input class="input mono" id="pull-addr" placeholder="192.168.1.20:47280" inputmode="url" autocapitalize="off" spellcheck="false" style="flex:2;min-width:180px" value="${esc(st.from || '')}">
      <input class="input mono" id="pull-code" placeholder="ABCD-EFGH" autocapitalize="characters" spellcheck="false" maxlength="12" style="flex:1;min-width:110px"></div>` : `<button class="btn small tonal" id="pull-other" style="margin-top:8px">${tr('Another address or computer…')}</button>`}</div>
    <div class="c" style="gap:8px"><button class="btn primary" id="pull-go">${again && !asks ? tr('Continue') : tr('Get the songs')}</button></div></div>${note}`;
  $('#pull-go', box).onclick = async () => {
    const to = asks ? { address: $('#pull-addr', box).value, code: $('#pull-code', box).value } : {};
    const how = again && st.how ? st.how : st.has_own ? await askHow(st.own) : 'replace';  // (Continue: as chosen before)
    if (!how) return;
    try { await api('pull_start', { ...to, how }); S.pullOther = S.pullAgain = false; } catch (e) { mochiHelp(e.message, { detail: e.detail }); }
    drawPull(box);
  };
  if (!asks) $('#pull-other', box).onclick = () => { S.pullOther = true; drawPull(box); };
  drawKept(box, turn);
}
const pullDone = st => (st.how === 'add' ? tr('{n} songs were added to this phone’s library.') : tr('{n} songs are in this phone’s library now. The library it had is kept aside.')).replace('{n}', st.songs);
const boldLabel = s => esc(s).replace(/^[^:：]+/, '<b>$&</b>');  // "Add: …" with its first word in bold
// The phone has songs or words of its own: add to them, or replace them (asked a second time). -> 'add', 'replace', null
function askHow(own) {
  return new Promise(res => {
    let how = null;
    const s = sheet(`<h2>${esc(own ? tr('This phone already has songs: {n}').replace('{n}', own) : tr('This phone already has cards'))}</h2>
      <p class="muted">${boldLabel(tr('Add: the computer’s songs, cards and review progress join the ones on this phone. A song that is on both stays as it is here.'))}</p>
      <p class="muted">${boldLabel(tr('Replace: this phone gets the computer’s library, and its own songs, cards and review progress leave it.'))}</p>
      <div class="actions" style="flex-wrap:wrap"><button class="btn" data-close>${esc(tr('Cancel'))}</button><button class="btn danger" id="how-replace">${esc(tr('Replace…'))}</button><button class="btn primary" id="how-add">${esc(tr('Add'))}</button></div>`,
      { onClose: () => res(how) });
    $('#how-add', s.el).onclick = () => { how = 'add'; s.close(); };
    $('#how-replace', s.el).onclick = async () => {
      if (!await confirmSheet(tr('Replace this phone’s songs?'), tr('Songs that leave this phone’s library: {n}, with their cards and review progress. They are kept aside, and can be brought back from this page.').replace('{n}', own), tr('Replace them'), true)) return;
      how = 'replace'; s.close();
    };
  });
}
// the songs a replaced library held: still on the phone, brought back with one press
async function drawKept(box, turn) {
  const k = await api('kept_songs').catch(() => null);
  if (!k || !(k.songs || k.words) || turn !== S.pullTurn || !box.isConnected) return;
  $('#kept-row', box)?.remove();
  const row = document.createElement('div'); row.className = 'setting'; row.id = 'kept-row';
  row.innerHTML = `<div><div class="t">${tr('Songs from before an import')}</div>
    <div class="d">${esc(tr('Kept on this phone, not in the library now: {n} songs. Words in their decks: {w}. Bringing them back adds them, with their cards and review progress; nothing is replaced.').replace('{n}', k.songs).replace('{w}', k.words))}</div></div>
    <div class="c"><button class="btn" id="kept-add">${tr('Bring them back')}</button></div>`;
  box.firstElementChild.after(row);  // (right under the import, before the note)
  $('#kept-add', row).onclick = async e => {
    e.currentTarget.disabled = true;
    const got = await call('kept_add');
    if (got) toast(tr('Brought back: {n} songs, {w} words.'.replace('{n}', got.songs).replace('{w}', got.words)) + (got.missing ? ' ' + tr('Songs whose sound file is gone: {n}.'.replace('{n}', got.missing)) : ''), '', { label: tr('Open the library'), run: () => go('library') });
    drawPull(box);
  };
}
S.listeners.pull = [m => {
  if (m.placed && androidOn() && S.page !== 'settings') toast(pullDone(m), '', { label: tr('Open the library'), run: () => go('library') });
  const box = $('#phone-set'); if (!box || !androidOn()) return;
  if (m.state === 'working' && $('#pull-bar', box)) {
    if (m.step) $('#pull-step', box).textContent = tr(m.step);
    $('#pull-bar', box).firstElementChild.style.width = ((m.progress || 0) * 100) + '%';
    if (m.total) $('#pull-size', box).textContent = tr('{a} of {b}').replace('{a}', gbs(m.done)).replace('{b}', gbs(m.total));
    return;
  }
  drawPull(box);
}];
S.listeners.transfer = [() => { const box = $('#phone-set'); if (box && !androidOn() && $('#xfer-row', box)) drawTransfer(box); }];
