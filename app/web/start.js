// Start-up: loaded after every other script, so the first page can use them all. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ start
(async function start() {
  if (await phoneJoin()) return;  // a phone that scanned the QR code: it gets its key, then opens again
  if (REMOTE && !(await phoneKeyWorks())) return phoneGate();  // not joined (or forgotten on the computer)
  document.body.classList.toggle('remote', REMOTE);
  document.body.classList.toggle('secure', window.isSecureContext);
  document.body.classList.toggle('ios', IOS);
  hydrate();
  try { await reloadBoot(); await loadI18n(S.boot.settings.ui_lang); await basicsSetup(); translateTree(document.body); followSystemLang(); } catch (e) { document.body.innerHTML = `<div class="empty">Couldn't start: ${esc(e.message)}</div>`; return; }
  connectEvents();
  const origGo = go;
  window.go = (p, params) => { S.prevPage = !['song', 'sreview'].includes(S.page) ? S.page : S.prevPage; origGo(p, params); };  // a song's own pages don't count as where you came from
  go(S.boot.settings.section === 'karaoke' ? 'karaoke' : 'home');
  await Promise.race([S.drawn, new Promise(res => setTimeout(res, 20000))]);  // the loading screen stays until there's something to see
  splashDone();
  refreshBadge();
  const again = sessionStorage.getItem('lyricards-wz') != null;  // (the setup, back after a change of language)
  if (!S.boot.settings.setup_done || again) { if (REMOTE || again || !(await oldLibraryOffer(setupWizard))) setupWizard(); }
  else if (!S.boot.settings.section_asked) askSection();
  else { if (S.boot.settings.update_check) checkUpdate(false); mochiStart(); }
  tutorialResume();
  setTimeout(crashNote, 2500);
  if (!REMOTE) api('restore_result').then(restoreNote).catch(() => { });  // (V, 22 Dec) after a start that restored a backup
  if (!REMOTE) setTimeout(missingSongs, 4000);  // songs whose sound file is gone: you choose what happens (F07)
  if (!REMOTE) setTimeout(samePending, 6000);  // the same song twice, not answered yet (F06)
})();
