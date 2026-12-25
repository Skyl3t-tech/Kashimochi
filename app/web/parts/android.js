// The app inside the Android shell (spec §7; boot.android). Nothing here runs on a computer or a paired phone's browser.
// - Back button: closes the top sheet, else goes back to the section's main page; at a main page the shell sends the
//   app to the background (it keeps working).
// - Share › this app: the shared link opens the Add a song sheet, filled in.
// - The screen stays on while singing.
// - "Coming soon" (V, 24 Dec; "On a computer for now", D3): a small card in place of what a phone can't do yet, so no
//   button is dead. The calls behind them also answer that line (app/main_android.py).
const ANDROID_PC = {
  anki: 'Decks with review progress and AnkiConnect: on a computer for now. Plain .apkg export works here.',
  files: 'Adding your own music files and watched folders: on a computer for now. Add songs from a link here.',
  mic: "Recording and hearing yourself with the microphone: not on Android yet, on a computer for now.",
  phone: 'Pairing a phone and hosting a party work from a computer. This phone can join a computer\'s party in its browser.',
};
const ANDROID_UP = { song: 'library', sreview: 'library', deck: 'decks', sing: 'karaoke', kplaylist: 'kplaylists', ktakes: 'karaoke', clipper: 'library', stats: 'home', settings: 'home' };
if (window.AndroidShell) document.documentElement.classList.add('android-shell');  // (phone.css: the bars are outside the window)
const sameAsDevice = () => window.AndroidShell ? tr('Same as this phone') : tr('Same as this computer');
if (window.AndroidShell) Object.assign(TR_INFO.builtin, {  // the same model as on a computer, run by the phone itself
  what: 'A translation model that runs inside the app, on this phone.',
  mind: 'Downloads about 1.1 GB the first time you translate. Slower than the online services, and it needs a phone with plenty of memory.' });
const androidOn = () => !!(window.AndroidShell && S.boot?.android);
function androidCard(text) {
  return `<div class="card android-pc" data-pc><div class="setting"><div><div class="t">${esc(tr('Coming soon'))}</div><div class="d">${esc(tr(text))}</div></div></div></div>`;
}
// the microphone couldn't be opened: on Android the app can't ask for it yet, elsewhere it's missing or refused
function noMic() {
  if (androidOn()) return mochiHelp(ANDROID_PC.mic, { code: 'SOON' });
  toast('No microphone available (or it was not allowed).', 'bad');
}
function androidBack() {
  const top = $$('#sheet-root .scrim').pop();
  if (top) { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); return true; }
  if (S.page === 'settings' && S.setOpen) { $('#set-back').click(); return true; }  // a section: back to the list
  const up = ANDROID_UP[S.page];
  if (up) { go(up); return true; }
  return false;
}
function androidShared() {
  const got = window.AndroidShell?.takeShared() || '';
  if (got.startsWith('kashimochi://pair?')) return androidPair(new URLSearchParams(got.slice(got.indexOf('?') + 1)));
  const link = got.match(/https?:\/\/[^\s<>"']+/);
  if (!link) return;
  if (!$('#sheet-root .scrim .af-url')) addSongSheet();
  const box = $('#sheet-root .scrim .af-url');
  if (box) box.value = link[0];
}
// the computer's QR code, scanned with the phone's camera (parts/phone-pair.js phoneChoice): asked first, as any page
// could open such a link
async function androidPair(q) {
  const address = q.get('at') || '', code = q.get('code') || '';
  if (!address || !code) return;
  if (!(await confirmSheet(tr('Link this phone with your computer?'), tr('The code comes from the computer at {x}. Once linked, this phone can get its songs without a code.').replace('{x}', address), tr('Link this phone')))) return;
  try { await api('pull_pair', { address, code }); } catch (e) { return mochiHelp(e.message, { detail: e.detail }); }
  toast(tr('Linked with your computer.'));
  go('settings', { sec: 'phone' });
}
// ---------- a file the app saved for you (a backup, a deck, subtitles) ----------
// Android hides the app's own folder from the other apps, so the phone asks where the file goes, such as Download (V, 24
// Dec). Picking nothing keeps it in the app, and the message offers it again. On a computer: Show opens its folder.
const unsavedFiles = {};
function savedFile(note, path, ms = 4200) {
  if (!androidOn() || !window.AndroidShell.saveFile) return toast(note, '', { label: tr('Show'), run: () => api('show_in_folder', { path }) }, ms);
  unsavedFiles[path] = note;
  // (the app isn't on the screen: Android lets it open the window only once it's back)
  if (document.hidden) return document.addEventListener('visibilitychange', () => savedFile(note, path, ms), { once: true });
  if (!window.AndroidShell.saveFile(path, path.endsWith('.zip') ? 'application/zip' : 'application/octet-stream')) window.__saved('failed', path);
}
window.__saved = (how, path) => {
  const note = unsavedFiles[path] || tr('Saved.');
  if (how === 'ok') { delete unsavedFiles[path]; backupLeft(); return toast(note.includes(path) ? tr('Saved.') : note); }
  backupLeft();
  toast(how === 'no' ? tr('Not saved to a folder yet.') : tr("It couldn't be saved there. Try another folder."), '', { label: tr('Choose a folder'), run: () => savedFile(note, path) }, 12000);
};
// Settings › Backup: a backup still without a folder is offered there until it has one
function backupLeft() {
  const path = Object.keys(unsavedFiles).filter(p => p.endsWith('.zip')).pop(), el = $('#bk-step'); if (!el) return;
  $('.bk-left', el)?.remove(); if (!path) return;
  el.insertAdjacentHTML('beforeend', `<div class="bk-left row" style="gap:var(--sp-2);margin-top:var(--sp-2)"><span>${tr('Not saved to a folder yet.')}</span><button class="btn small">${tr('Choose a folder')}</button></div>`);
  $('.bk-left button', el).onclick = () => savedFile(unsavedFiles[path], path);
}
function androidCards(root) {
  // Settings: the sections a phone can't use yet
  $$('.section-title[data-sec]', root).forEach(t => {
    const text = ANDROID_PC[t.dataset.sec], card = t.nextElementSibling;
    if (text && card && !card.hasAttribute('data-pc') && t.dataset.sec !== 'phone') card.outerHTML = androidCard(text);  // (Your phone: parts/transfer.js)
  });
  // Add a song: no own files (yet)
  $$('.own-row', root).forEach(r => { r.outerHTML = `<div class="faint android-pc" data-pc style="font-size:var(--fs-s)"><b>${esc(tr('Coming soon'))}</b> · ${esc(tr(ANDROID_PC.files))}</div>`; });
}
function androidStart() {
  if (!androidOn()) return;
  document.body.classList.add('android');
  window.__back = androidBack;
  window.__shared = androidShared;
  let busy = false;
  const fix = () => { if (busy) return; busy = true; try { androidCards(document.body); } finally { busy = false; } };
  new MutationObserver(fix).observe(document.body, { childList: true, subtree: true });
  window.addEventListener('lyricards:page', () => window.AndroidShell.keepScreenOn(S.page === 'sing'));
  fix();
  androidShared();
}
// after start.js has the boot (it runs last): a few tries, as the boot call takes a moment
(function androidWait(n) { if (S.boot) androidStart(); else if (n < 100) setTimeout(() => androidWait(n + 1), 100); })(0);
