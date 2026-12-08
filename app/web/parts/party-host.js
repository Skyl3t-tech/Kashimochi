// KM remote, the karaoke party, on the computer (features/party; the guests' page is party.html): Karaoke › Queue ›
// Party starts it and shows its QR code, the address and code to type, and who joined; ending it signs every guest
// out. Guests change the queue from their phones: it updates here as they do, with who added each song. Part of the
// window's scripts (index.html loads them in order).
const byTag = id => { const n = (S.boot.settings.kara_queue_by || {})[id]; return n ? `<span class="tag notr" title="${tr('added by {x}').replace('{x}', esc(n))}">🏷️ ${esc(n)}</span>` : ''; };
async function partySheet() {
  let st;
  try { st = await api('party_status'); } catch (e) { return toast(e.message, 'bad'); }
  $('.party-sheet')?.closest('.scrim')?.remove();
  const sh = sheet(`<div class="party-sheet"><h2>${tr('Karaoke party')}</h2>
    <p class="muted">${tr('KM remote: phones on the same Wi-Fi join with this QR code and a name tag, then add songs to the queue, move them or take them out. They can also find songs on YouTube: those are downloaded and made into karaoke versions here.')}</p>
    ${st.on ? `<div class="ph-qr" id="pa-qr"></div>
      <div class="faint" style="margin-top:6px">${tr('Or open this address on a phone and type the code:')}</div>
      <div class="ph-code notr"><span class="mono">${esc(st.urls[0] || '')}</span><b class="mono">${esc(st.code)}</b></div>
      <div class="t" style="margin-top:14px"><b>${tr('Guests')}</b> <span class="faint">${st.guests.length}</span></div>
      <div class="row notr" style="gap:6px;flex-wrap:wrap;margin-top:6px">${st.guests.length ? st.guests.map(n => `<span class="tag">🏷️ ${esc(n)}</span>`).join('') : `<span class="faint">${tr('No one has joined yet.')}</span>`}</div>` : ''}
    <div class="actions">${st.on ? `<button class="btn danger" id="pa-stop">${tr('End the party')}</button>` : `<button class="btn primary" id="pa-go">${tr('Start the party')}</button>`}<button class="btn" data-close>${tr('Close')}</button></div></div>`);
  $('#pa-go', sh.el)?.addEventListener('click', async () => { try { await api('party_start'); } catch (e) { return mochiHelp(e.message); } partySheet(); });
  $('#pa-stop', sh.el)?.addEventListener('click', async () => { await call('party_stop'); partySheet(); });
  if (st.on && st.join[0]) {
    try { await qrScript(); const q = window.qrcode(0, 'M'); q.addData(st.join[0]); q.make(); $('#pa-qr', sh.el).innerHTML = q.createSvgTag({ cellSize: 5, margin: 3, scalable: true }); }
    catch (e) { $('#pa-qr', sh.el).textContent = 'QR code unavailable'; }
  }
}
// (registered once the app's state exists: app.js loads after this file)
addEventListener('DOMContentLoaded', () => {
  // a guest joined, or the party started or ended: the sheet, if it's open
  S.listeners.party = [() => { partyCheck(); if ($('.party-sheet')) partySheet(); }];
  // the phones' control bar (the Sing page's own, but the queue and recording)
  S.listeners.party_ctl = [m => { partyControl(m.what, m.value); setTimeout(partyReport, 300); }];
  partyCheck();
  // a guest pressed the skip button (the intro, or a long break): here too
  S.listeners.party_skip = [() => { const b = $('#s-skip'); if (S.page === 'sing' && b && !b.hidden) b.click(); }];
  // a guest chose Sing now: it starts here
  S.listeners.party_sing = [m => { S.autoplay = m.id; go('sing', { id: m.id }); }];
  // the queue changed on a guest's phone: here too
  S.listeners.queue = [m => {
    S.boot.settings.kara_queue = m.queue; S.boot.settings.kara_queue_by = m.by || {};
    const b = $('#badge-queue'); if (b) { b.textContent = m.queue.length; b.classList.toggle('show', m.queue.length > 0); }
    sqBadge(); if ($('#sq')) sqDraw();
    if (S.page === 'kqueue') pageQueue();
    else if (m.queue.some(id => !(S.songs || []).some(s => s.id === id))) loadSongs();  // a guest's song from YouTube
  }];
});

// a party on: no recording and no Studio (body.party, css/pages.css), the player sent to the phones
async function partyCheck() {
  try { S.partyOn = !!(await api('party_status')).on; } catch (e) { S.partyOn = false; }
  document.body.classList.toggle('party', S.partyOn);
  partyQr();
  if (S.partyOn && S.take) takeStop();
  if (S.partyOn && S.page === 'kstudio') go('karaoke');
}
function partyReport() {
  if (!S.partyOn || S.page !== 'sing' || !S.song) return;
  const p = player(); if (!p) return;
  const st = S.boot.settings, k = parseInt(($('.key-v')?.textContent || '0').replace('+', ''), 10) || 0;
  api('party_player', { playing: !p.paused, t: p.currentTime || 0, dur: p.duration || S.song.song.duration || 0, rate: p.playbackRate,
    guide: +(st.guide_vocal ?? 0), music: +(st.music_vol ?? 1), key: k, mic: !!S.mic, subsz: +(lk('sub_scale') || 1), full: !!S.vid?.full }).catch(() => { });
}
setInterval(partyReport, 1500);
function partyControl(what, v) {
  if (S.page !== 'sing') return;
  const p = player(), mix = val => { Object.assign(S.boot.settings, val); applyMix(); api('settings_update', { values: val }).catch(() => { }); };
  if (what === 'pp') $('#v-pp')?.click();
  else if (what === 'restart') $('#s-restart')?.click();
  else if (what === 'seek' && p && v != null) p.currentTime = Math.max(0, Math.min(p.duration || v, v));
  else if (what === 'guide' && v != null) mix({ guide_vocal: Math.max(0, Math.min(1, v)) });
  else if (what === 'music' && v != null) mix({ music_vol: Math.max(0, Math.min(1, v)) });
  else if (what === 'speed' && p && v != null) { p.preservesPitch = true; p.playbackRate = Math.max(0.5, Math.min(1.25, v)); S.player_speed = p.playbackRate; }
  else if (what === 'key') $(v > 0 ? '.key-up' : '.key-dn')?.click();
  else if (what === 'mic') $('#s-mic')?.click();
  else if (what === 'subsz') subSize(v > 0 ? 1 : -1);
  $('.mix-pop') && mixPop(true);  // an open sound panel shows the new values
}
// the party's QR code at the bottom of the Sing page's queue panel, while a party is on
async function partyQr() {
  const box = $('#sq-party'); if (!box) return;
  if (!S.partyOn) { box.hidden = true; box.innerHTML = ''; return; }
  let st; try { st = await api('party_status'); } catch (e) { return; }
  if (!st.on || !st.join[0]) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<div class="sq-pqr" id="sq-pqr"></div><div><b>${tr('Join the party')}</b><div class="faint">${tr('Scan with a phone on the same Wi-Fi.')}</div><div class="mono notr" style="margin-top:4px">${esc(st.code)}</div></div>`;
  try { await qrScript(); const q = window.qrcode(0, 'M'); q.addData(st.join[0]); q.make(); $('#sq-pqr', box).innerHTML = q.createSvgTag({ cellSize: 3, margin: 2, scalable: true }); }
  catch (e) { $('#sq-pqr', box).remove(); }
}
