// "What can you do here?": a small ? at the top right of the main pages (left of the page's own buttons) that opens a
// window with what the page is for. Part of the window's scripts (index.html loads them in order; one global scope).
// Added by itself each time one of these pages is drawn, so the pages don't have to know about it.
const HELP = {
  home: [['plus', 'Add a song or clip', 'Paste a link: the song is added and its lyrics are looked up for you.'],
    ['paste', 'Batch links', 'Add many songs at once, or a whole playlist.'],
    ['cards', 'Today\'s review', 'The cards due today, from the songs you studied.'],
    ['play', 'Continue', 'The songs you opened last.']],
  library: [['music', 'Open a song', 'Study its lyrics: what each word means, how it is read, and the translation.'],
    ['search', 'Find a song', 'Search, or show only one language, one tag, or the clips.'],
    ['film', 'Make video clips', 'Cut the parts you like out of a video, to study them.'],
    ['more', 'A song\'s menu', 'Press ⋯ on a song to edit its details, tag it or delete it.']],
  review: [['eye', 'Show the answer', 'Think of the answer first, then look.'],
    ['cards', 'Again, Hard, Good, Easy', 'Say how well you knew it: that decides when the card comes back.'],
    ['decks', 'Choose what to review', 'One language, one deck, or only the nouns, the verbs or the sentences.'],
    ['undo', 'Undo', 'Takes back your last answer.']],
  decks: [['cards', 'Open a deck', 'See its words, correct a meaning, and choose which cards each word gets.'],
    ['plus', 'New deck', 'Then pick it when you add words from a song.'],
    ['upload', 'Import .apkg', 'Bring in a deck made with Anki.'],
    ['download', 'Export .apkg', 'In a deck: save it as a file that Anki can open.']],
  stats: [['flame', 'Days in a row', 'Review at least one card a day to keep it going.'],
    ['chart', 'Last 30 days', 'How many cards you reviewed each day, and what is coming up.'],
    ['music', 'Words per song', 'The words you saved from each song, and how many you know well.'],
    ['check', 'Known words', 'The words you marked as known, for each language.']],
  karaoke: [['mic', 'Sing a song', 'Press a song: the lyrics light up as they are sung.'],
    ['sparkle', 'Karaoke version', 'A song needs one before you can sing it: the singer\'s voice is taken out, once.'],
    ['next', 'Line up songs', 'Press ⋯ on a song to add it to the queue or to a playlist.'],
    ['sliders', 'While you sing', 'Change the key, the speed, the guide vocal and the look of the lyrics.']],
  kplaylists: [['plus', 'New playlist', 'Group songs for an evening, a theme or a singer.'],
    ['play', 'Sing all', 'All its songs in order, or press Shuffle.'],
    ['grip', 'Change the order', 'Drag a song by its handle, or press the arrows.']],
  kqueue: [['play', 'Start', 'Sing the first song. When it ends, the next one starts.'],
    ['plus', 'Add a song', 'In Sing, press ⋯ on a song and choose Add to the queue.'],
    ['grip', 'Change the order', 'Drag a song by its handle, or press the arrows.'],
    ['phone', 'Party', 'Friends add songs from their own phones.']],
  kstudio: [['record', 'Record in layers', 'Sing over the music as many times as you like: harmonies, doubles, ad-libs.'],
    ['sliders', 'Mix', 'Balance the voices and the music, and add effects.'],
    ['scissors', 'Fix the timing', 'Move the lyrics, the melody or a recording.'],
    ['mic', 'My takes', 'What you recorded while singing. Save a copy of any of them.']],
  kpractice: [['loop', 'Loop a part', 'A section, a few lines or the line you are on, again and again.'],
    ['headphones', 'Listen, then sing', 'Each line plays with the singer, then again for you to sing.'],
    ['next', 'Line drill', 'Each line plays a few times, then the next one.'],
    ['eye', 'Learn the words', 'Hints, gaps, then from memory: each word shows as it is sung.'],
    ['speaker', 'Fade the singer out', 'Quieter each time round, until you sing alone.'],
    ['replay', 'Start slow, speed up', 'From 70% speed, 10% faster each time round, up to normal speed.'],
    ['', 'A–B loop', 'Any part you choose, again and again: press for A, again for B.']],
};
function helpSheet(page) {
  sheet(`<h2>${tr('What can you do here?')}</h2><div class="help-list">${HELP[page].map(([ic, t, d]) =>
    `<div class="help-item"><span class="help-ic">${ic ? icon(ic, 20) : 'A–B'}</span><div><b>${tr(t)}</b><div class="muted">${tr(d)}</div></div></div>`).join('')}</div>
    <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}
function helpButton() {
  const page = S.page, hero = HELP[page] && $('#main .page .hero');
  if (!hero || $('.help-btn', hero)) return;
  const b = Object.assign(document.createElement('button'), { className: 'icon-btn help-btn', textContent: '?', title: tr('What can you do here?') });
  b.setAttribute('aria-label', b.title); b.onclick = () => helpSheet(page);
  // left of the page's own buttons; alone at the right when it has none
  let end = $(':scope > .end, :scope > .row', hero);
  if (!end) {
    end = Object.assign(document.createElement('div'), { className: 'end' });
    const own = $(':scope > .btn', hero);
    hero.append(end);
    if (own) { own.style.margin = ''; end.append(own); }
  }
  hero.classList.add('has-help'); end.prepend(b);
}
new MutationObserver(helpButton).observe($('#main'), { childList: true, subtree: true });
