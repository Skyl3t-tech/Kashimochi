// Keyboard shortcuts, everywhere (ui-ux: a list of the keys, and the same few keys on every page). Part of the window's
// scripts (index.html loads them in order; they share one global scope).
// - ? shows the keys of the page you're on, then the ones that work everywhere
// - Ctrl+F (⌘F on a Mac) goes to the page's search box (the Library's when the page has none)
// - Ctrl+, (⌘,) opens Settings
// Each page still handles its own keys (sing.js, review.js, video.js, clip-maker.js, studio-record.js); this list only
// describes them, so a key added there is added here too.

const SHORTCUTS = {
  everywhere: [['?', 'These shortcuts'], ['Ctrl F', 'Search this page'], ['Ctrl ,', 'Settings'], ['Esc', 'Close a dialog or menu'],
    ['↑ ↓', 'Move in a menu']],
  sing: () => [['Space', 'Play or pause'], ['← →', 'Back or forward 5 seconds'], ['M', 'Microphone on or off'], ...(S.partyOn ? [] : [['R', 'Record a take'], ['P', 'Pitch lane']]),
    ['S', 'Skip the intro or a long break'], ['N', 'Next song in the queue'], ['Q', 'Show or hide the queue'], ...(S.pracSong ? [['T', 'Practice']] : []), ['F', 'Full screen'],
    ['− +', 'Smaller or bigger lyrics']],
  song: () => $('#vv') ? [['Space', 'Play or pause'], ['← →', 'Back or forward 3 seconds'], ['A', 'Previous line'], ['S', 'Play this line again'], ['D', 'Next line'],
    ['P', 'Pause after each line'], ['H', 'Hide the subtitles until you reveal them'], ['T', 'Show the translation'], ['R', 'Shadowing: say the line after it'],
    ['F', 'Full screen'], ['− +', 'Smaller or bigger lyrics']]
    : [['Space', 'Play or pause'], ['← →', 'Back or forward 5 seconds']],
  review: () => [['Space', 'Show the answer, then Good'], ['Enter', 'Show the answer, then Good'], ['1 2 3 4', 'Again, Hard, Good, Easy (or pick an answer)'],
    ['R', 'Hear it again'], ['Ctrl Z', 'Undo the last answer']],
  clipper: () => [['Space', 'Play or pause'], ['I', 'Clip starts here'], ['O', 'Clip ends here'], ['← →', 'Back or forward 5 seconds'], ['Shift ← →', 'Back or forward 0.2 seconds']],
  studio: () => [['Space', 'Play or pause'], ['R', 'Record a new layer from here'], ['M', 'Microphone on or off'], ['K', 'A click on every beat'], ['L', 'Loop on or off'],
    ['S', 'Split the clip here'], ['Delete', 'Delete the selected clip'], ['V', 'Watch the video with the lyrics'], ['F', 'Full screen'],
    ['Ctrl Z', 'Undo'], ['Ctrl Y', 'Redo'], ['Ctrl C', 'Copy the clip'], ['Ctrl V', 'Paste'], ['Ctrl D', 'Duplicate the clip']],
};
const SEARCH_BOX = { library: '#lib-q', karaoke: '#k-q', deck: '#dq', kstudio: '#sh-q', kpractice: '#pr-q' };
const modKey = k => k.replace(/^Ctrl /, isMac() ? '⌘ ' : 'Ctrl ');

function shortcutsSheet() {
  if ($('.scrim')) return;
  const page = SHORTCUTS[S.page]?.() || [];
  const rows = list => `<div class="kb-list">${list.map(([k, t]) => `<div class="kb-row"><span class="kbd">${esc(modKey(k))}</span><span>${tr(t)}</span></div>`).join('')}</div>`;
  sheet(`<h2>Keyboard shortcuts</h2>${page.length ? `${rows(page)}<div class="section-title" style="margin-top:18px">${tr('Everywhere')}</div>` : ''}${rows(SHORTCUTS.everywhere)}
    <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}

document.addEventListener('keydown', e => {
  if (!S.boot || e.defaultPrevented) return;
  const mod = isMac() ? e.metaKey : e.ctrlKey;
  if (mod && !e.shiftKey && !e.altKey && (e.key === 'f' || e.key === 'F')) {
    e.preventDefault();
    if ($('.scrim')) return;
    const sel = SEARCH_BOX[S.page];
    const box = sel && $(sel);
    if (box) { TobiUI.get(box.closest('form'), 'search')?.open(); box.focus(); box.select(); }
    else { S.libFocus = true; go('library'); }
    return;
  }
  if (mod && !e.shiftKey && !e.altKey && e.key === ',') { e.preventDefault(); if (!$('.scrim')) go('settings'); return; }
  if (e.key === '?' && !mod && !e.altKey && !e.target.closest('input,textarea,select,[contenteditable]')) { e.preventDefault(); shortcutsSheet(); }
});
