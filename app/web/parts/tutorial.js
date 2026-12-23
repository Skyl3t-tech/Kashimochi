// The tutorial (V, 22 Dec): adding a first song from a link and setting it up, step by step, on the real pages. A small
// card says what to do and the button or box it's about is outlined; nothing is blocked, and it can be left at any
// time. Offered once after the first setup (askSection), and in Settings › App › About. Where it is survives a reload
// (localStorage). Part of the window's scripts (index.html loads them in order; they share one global scope).
const TUTO_KEY = 'lyricards.tutorial';
// page: where the step happens; at: what it's about; wait: goes on by itself (no Next); on: what in it, once pressed,
// moves on to the next step (V, 23 Dec: using what's shown is enough, without Next); without on, anything in it
const TUTO = [
  { page: 'home', at: '.af-url', on: 'input', t: 'Paste a song’s link', d: 'Copy the link of a song you like, on YouTube or another site, and paste it here.' },
  { page: 'home', at: '.af-lang', on: '.chip', t: 'Check the language', d: 'Auto works it out from the song. If you know it, pick it here.' },
  { page: 'home', at: '#add-go', t: 'Press Add', d: 'The link is checked, then the song is added and its page opens.', wait: true },
  { page: 'song', at: '#song-status', t: 'The song is being made', d: 'Its sound is downloaded. The lyrics come from the video’s subtitles or from LRCLIB, a free lyrics library. It takes a minute or two.', wait: true },
  { page: 'song', at: '#song-more', t: 'Check the title', d: 'If the title or the artist is wrong, open this menu and choose Edit the details. The right names also help to find lyrics.' },
  { page: 'song', at: '#lyrics-btn', t: 'Check the lyrics', d: 'Play the song and read along. If something is wrong, press Lyrics to correct it or to look for other lyrics.' },
  { page: 'song', at: '#tr-btn', t: 'Add a translation', d: 'Press Translate to see each line in your language.' },
  { page: 'song', at: '#words-card', on: '#add-sel, #known-sel', t: 'Pick words to learn', d: 'Tick the words you want, then add them as cards. They come back in Review until you know them.' },
  { page: 'song', at: '#view-sw', t: 'Sing it', d: 'Karaoke takes the singer’s voice out. Making that version takes a few minutes the first time. If the words light up early or late, change Karaoke sync next to the player.' },
];
const tutoSave = () => {
  try { localStorage.setItem(TUTO_KEY, S.tuto ? JSON.stringify({ i: S.tuto.i, id: S.tuto.id }) : ''); } catch (e) { }
};

function tutorialEnd() {
  clearInterval(S.tuto?.timer);
  $$('.tuto-at').forEach(x => x.classList.remove('tuto-at'));
  $('#tuto')?.remove();
  S.tuto = null; tutoSave();
}
// asks first (after the setup); from Settings it starts at once
function tutorialOffer() {
  if (REMOTE || S.tuto || $('.scrim')) return;
  tutoCard(`<div class="t">${tr('Add your first song together?')}</div><div class="d">${tr('A short tutorial: add a song from a link, then check its lyrics, translation and words. You can leave it at any time.')}</div>`,
    `<button class="btn small" id="tuto-skip">${tr('Skip')}</button><span class="spacer"></span><button class="btn small primary" id="tuto-next">${tr('Show me')}</button>`);
  $('#tuto-skip').onclick = tutorialEnd;
  $('#tuto-next').onclick = () => tutorialStart();
}
async function tutorialStart(at) {
  tutorialEnd();
  const songs = await api('songs').catch(() => []);
  S.tuto = { i: at?.i || 0, id: at?.id || null, had: new Set(songs.map(s => s.id)) };
  S.tuto.timer = setInterval(tutoLook, 600);
  tutoGo(S.tuto.i);
}
// at start: the tutorial that was open when the window was closed or reloaded
function tutorialResume() {
  let at = null; try { at = JSON.parse(localStorage.getItem(TUTO_KEY) || 'null'); } catch (e) { }
  if (at && !REMOTE && TUTO[at.i]) tutorialStart(at);
}
function tutoCard(html, buttons) {
  let el = $('#tuto');
  if (!el) {
    el = document.createElement('div'); el.id = 'tuto'; el.className = 'card tuto';
    el.setAttribute('role', 'region'); el.setAttribute('aria-label', tr('Tutorial')); el.setAttribute('aria-live', 'polite');
    document.body.appendChild(el);
  }
  el.innerHTML = `${html}<div class="row tuto-go">${buttons}</div>`;
}
function tutoGo(i) {
  const g = S.tuto; if (!g) return;
  if (i >= TUTO.length) return tutoDone();
  g.i = i; g.failed = g.used = g.nolyr = false; g.miss = 0; g.shown = ''; tutoSave();
  if (!tutoHere()) tutoOpen();
  tutoDraw();
}
const tutoOpen = () => TUTO[S.tuto.i].page === 'song' && S.tuto.id ? go('song', { id: S.tuto.id }) : go('home');
const tutoHere = () => S.page === TUTO[S.tuto.i].page && (S.page !== 'song' || S.song?.song?.id === S.tuto.id);
function tutoDraw() {
  const g = S.tuto, p = TUTO[g.i], here = tutoHere(), shown = `${g.i}|${here}|${g.failed}|${g.nolyr}`;
  if (g.shown === shown) return;
  g.shown = shown;
  let [t, d] = g.failed ? ['This song didn’t work', 'Its page says why. Press Try again there, or use another link.'] : [p.t, p.d];
  if (g.nolyr && !g.failed) [t, d] = ['No lyrics were found', 'Look for them on the lyrics sites or paste them. If nobody has them, the app can write them down from the singing: that takes a few minutes.'];
  const next = g.failed ? 'Another link' : !here ? 'Take me there' : p.wait ? '' : 'Next';
  tutoCard(`<div class="faint tuto-n">${tr('{a} of {b}').replace('{a}', g.i + 1).replace('{b}', TUTO.length)}</div><div class="t">${tr(t)}</div><div class="d">${tr(d)}</div>`,
    `<button class="btn small" id="tuto-skip">${tr('Leave the tutorial')}</button><span class="spacer"></span>${next ? `<button class="btn small primary" id="tuto-next">${tr(next)}</button>` : ''}`);
  $('#tuto-skip').onclick = tutorialEnd;
  if (next) $('#tuto-next').onclick = () => {
    if (g.failed) { g.had.add(g.id); g.id = null; tutoGo(0); } else if (!here) tutoOpen(); else tutoGo(g.i + 1);
  };
}
function tutoDone() {
  tutorialEnd();
  tutoCard(`<div class="t">${tr('That’s it')}</div><div class="d">${tr('Your songs are in the Library. This tutorial stays in Settings › App › About.')}</div>`,
    `<span class="spacer"></span><button class="btn small primary" id="tuto-next">${tr('Close')}</button>`);
  $('#tuto-next').onclick = tutorialEnd;
}
// what's shown was used: the next step comes once the window or menu it opened is closed
function tutoUsed(e) {
  const g = S.tuto, p = g && TUTO[g.i], el = e.target.closest?.('.tuto-at');
  if (!p || p.wait || !el || g.failed) return;
  if (e.type === 'input' ? p.on === 'input' && /^https?:\/\/\S+\.\S+/.test(e.target.value.trim()) : p.on !== 'input' && (!p.on || e.target.closest(p.on))) g.used = true;
}
document.addEventListener('click', tutoUsed, true); document.addEventListener('input', tutoUsed, true);
// a song from a link gets its own id once the link is read (V, 23 Dec: the tutorial went on asking for the first one
// and said the song didn't work)
addEventListener('DOMContentLoaded', () => (S.listeners.song ||= []).push(m => {
  if (S.tuto && m.replaced_by && S.tuto.id === m.id) { S.tuto.id = m.replaced_by; tutoSave(); }
}));
// about twice a second: outlines what the step is about (pages are redrawn), keeps the card off it, sees what was done
async function tutoLook() {
  const g = S.tuto; if (!g) return;
  if (g.used && !$$('.scrim .sheet').some(x => !$('.af', x)) && !$('.menu')) return tutoGo(g.i + 1);
  tutoDraw();
  const el = tutoHere() && !g.failed && !$('.scrim') ? $(g.nolyr ? '#no-lyrics' : TUTO[g.i].at) : null, card = $('#tuto');
  $$('.tuto-at').forEach(x => x !== el && x.classList.remove('tuto-at'));
  if (el) {
    el.classList.add('tuto-at');
    if (g.seen !== g.i) { g.seen = g.i; el.scrollIntoView({ block: 'nearest' }); }
    card.classList.remove('other');
    const a = card.getBoundingClientRect(), b = el.getBoundingClientRect();
    card.classList.toggle('other', a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top);
  }
  if (g.i <= 2) {  // a song was added (or one that was there already was opened), whatever the way
    const now = S.songs?.find(s => !g.had.has(s.id)) || (S.page === 'song' && S.song?.song);
    if (now) { g.id = now.id; tutoGo(3); }
  } else if (g.i === 3 && !g.asking) {
    g.asking = true; setTimeout(() => { g.asking = false; }, 2500);
    const d = await api('song', { id: g.id }).catch(() => null);
    if (S.tuto !== g || g.i !== 3) return;
    if (d?.song.status === 'ready' && d.lines.length) return tutoGo(4);
    if (!d) {  // not there under this id: the song just added, else (deleted) back to the link; one missed answer means nothing
      const s = (await api('songs').catch(() => [])).find(x => !g.had.has(x.id));
      if (S.tuto !== g || g.i !== 3) return;
      if (s) { g.id = s.id; tutoSave(); } else if (++g.miss > 4) tutoGo(0);
      return;
    }
    g.nolyr = d.song.status === 'ready';  // (V, 23 Dec) its page asks for the lyrics
    g.failed = ['failed', 'stopped'].includes(d.song.status);
    tutoDraw();
  }
}
