// The app inside the Android shell (spec §7; boot.android). Nothing here runs on a computer or a paired phone's browser.
// - Back button: closes the top sheet, else goes back to the section's main page; at a main page the shell sends the
//   app to the background (it keeps working).
// - Share › this app: the shared link opens the Add a song sheet, filled in.
// - The screen stays on while singing.
// - "On a computer for now" (D3): a small card in place of what a phone can't do yet, so no button is dead. The calls
//   behind them also answer that line (app/main_android.py).
const ANDROID_PC = {
  anki: 'Decks with review progress and AnkiConnect: on a computer for now. Plain .apkg export works here.',
  files: 'Adding your own music files and watched folders: on a computer for now. Add songs from a link here.',
  phone: 'Pairing a phone and hosting a party work from a computer. This phone can join a computer\'s party in its browser.',
  llm: 'Local AI runs on a computer for now. DeepL or Microsoft keys work here.',
};
const ANDROID_UP = { song: 'library', sreview: 'library', deck: 'decks', sing: 'karaoke', kplaylist: 'kplaylists', ktakes: 'karaoke', clipper: 'library', stats: 'home', settings: 'home' };
if (window.AndroidShell) document.documentElement.classList.add('android-shell');  // (phone.css: the bars are outside the window)
const androidOn = () => !!(window.AndroidShell && S.boot?.android);
function androidCard(text) {
  return `<div class="card android-pc" data-pc><div class="setting"><div><div class="t">${esc(tr('On a computer for now'))}</div><div class="d">${esc(tr(text))}</div></div></div></div>`;
}
function androidBack() {
  const top = $$('#sheet-root .scrim').pop();
  if (top) { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); return true; }
  const up = ANDROID_UP[S.page];
  if (up) { go(up); return true; }
  return false;
}
function androidShared() {
  const link = (window.AndroidShell?.takeShared() || '').match(/https?:\/\/[^\s<>"']+/);
  if (!link) return;
  if (!$('#sheet-root .scrim .af-url')) addSongSheet();
  const box = $('#sheet-root .scrim .af-url');
  if (box) box.value = link[0];
}
function androidCards(root) {
  // Settings: the sections a phone can't use yet
  $$('.section-title[data-sec]', root).forEach(t => {
    const text = ANDROID_PC[t.dataset.sec], card = t.nextElementSibling;
    if (text && card && !card.hasAttribute('data-pc') && t.dataset.sec !== 'phone') card.outerHTML = androidCard(text);  // (Your phone: parts/transfer.js)
  });
  $$('.card h2', root).forEach(h => {
    if (/^Local AI/.test(h.textContent.trim()) && !h.closest('[data-pc]')) h.closest('.card').outerHTML = androidCard(ANDROID_PC.llm);
  });
  // Add a song: no own files (yet)
  $$('.own-row', root).forEach(r => { r.outerHTML = `<div class="faint android-pc" data-pc style="font-size:var(--fs-s)">${esc(tr(ANDROID_PC.files))}</div>`; });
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
