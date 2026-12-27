// A song's menu, one per mode (docs/DESIGN.md rule): Study's is the same from the song's card in the library and from
// the ⋯ inside the song; Karaoke's the same from its card on the Sing page and from the ⋯ on the singing screen.
// where: 'card' or 'page'. Part of the window's scripts (index.html loads them in order).
function studySongMenu(anchor, s, where) {
  const id = s.id, isSong = (s.kind || 'song') !== 'video', ready = s.status === 'ready', busy = ['working', 'queued'].includes(s.status);
  const onPage = where === 'page';
  const again = () => onPage ? pageSong({ id }) : loadSongs().then(drawSongGrid);
  menu(anchor, [
    ...(!onPage ? [{ icon: 'play', label: 'Open', run: () => go('song', { id }) }] : []),
    ...(isSong && ready && s.audio ? [{ icon: 'mic', label: 'Sing it (Karaoke)', run: () => go('sing', { id }) }] : []),
    ...(ready && LANG_NAME[s.lang] ? [{ icon: 'eye', label: isSong ? 'Review the song: meaning, key lines and words' : 'Review the video: meaning, key lines and words', run: () => go('sreview', { id }) }] : []),
    ...(!busy ? [{ icon: 'edit', label: isSong ? 'Edit the details' : 'Rename', run: () => editSongInfo(s, again) }] : []),
    ...(ready && !isSong && LANG_NAME[s.lang] ? [{ icon: 'sparkle', label: 'Analyze the words again', run: () => reanalyze(id) }] : []),
    ...(ready ? [{ icon: 'mic', label: isSong ? 'Transcribe again' : 'Write the subtitles from the sound again', run: () => retranscribeSheet(id) }] : []),
    ...(isSong && ready && s.audio ? [{ icon: 'film', label: tr('Find the music video'), run: () => mvSheet(s) }] : []),
    ...(ready && s.lang === 'ja' ? [{ icon: 'edit', label: tr('Edit furigana'), run: () => furiganaSheet(id, again) }] : []),
    ...(isSong && !REMOTE && hasVersions(s) ? [{ icon: 'music', label: tr('Other versions'), run: () => sameVersions(s) }] : []),
    ...(isSong && s.audio && !REMOTE && !androidOn() ? [{ icon: 'folder', label: tr('Show the file'), run: () => call('song_show_file', { id }) }] : []),
    ...(isSong && ready && !s.video && s.url ? [{ icon: 'film', label: 'Download the video', run: async () => {
      await call('add_video', { id });
      const b = onPage && $('#vdl-box'); if (b) { b.innerHTML = vdlBar({ progress: 0 }); bindVdl(); }
      else toast('Downloading the video…', '', { label: 'Open', run: () => go('song', { id }) });
    } }] : []),
    ...(isSong && s.url ? [{ icon: 'globe', label: 'Open the song page', run: () => api('open_url', { url: s.url }) }] : []),
    ...(isSong && s.url ? [{ icon: 'film', label: 'It\'s a video, not a song', run: () => notSongSheet(s) }] : []),
    ...(ready ? [{ icon: 'download', label: 'Copy lyrics (timed)', run: async () => { await navigator.clipboard.writeText(await api('lyrics_text', { id, timed: true })); toast('Lyrics copied.'); } }] : []),
    ...(ready && !isSong ? [{ icon: 'download', label: 'Save subtitles as .srt', run: async () => { const r = await call('export_srt', { id }); savedFile(`Saved to ${r.path}`, r.path); } }] : []),
    '-',
    ...(isSong && (s.url || ready) && !busy ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s, again) }] : []),
    { icon: 'edit', label: 'Tags', run: () => tagsSheet(id) },
    { icon: 'trash', label: isSong ? 'Delete song' : 'Delete clip', danger: true, run: async () => {
      if (!(await confirmSheet(isSong ? 'Delete this song?' : 'Delete this clip?', 'Its audio and lyrics are removed. Cards you made from it stay in your decks.', 'Delete', true))) return;
      releaseSong(id); await call('delete_song', { id }); onPage ? go('library') : tileGoes(id).then(loadSongs).then(drawSongGrid);
    } },
  ]);
}
function karaSongMenu(anchor, s, where) {
  // the same song items as Study's menu wherever they make sense (V, 19 Dec), in the same order; Karaoke's own first
  const id = s.id, onPage = where === 'page', ready = s.status === 'ready', busy = ['working', 'queued'].includes(s.status);
  const again = () => onPage ? pageSing({ id }) : (S.kdraw ? loadSongs().then(S.kdraw) : null);
  menu(anchor, [
    ...(!onPage ? [{ icon: 'mic', label: 'Sing', run: () => go('sing', { id }) }] : []),
    { icon: 'plus', label: 'Add to the queue', run: () => queueAdd(id) },
    { icon: 'next', label: 'Play next', run: () => queueAdd(id, true) },
    { icon: 'decks', label: 'Add to a playlist', run: () => playlistPick(anchor, id) },
    { icon: 'cards', label: 'Study this song', run: () => go('song', { id }) },
    '-',
    ...(!busy ? [{ icon: 'edit', label: 'Edit the details', run: () => editSongInfo(s, again) }] : []),
    ...(ready && onPage && S.song?.song?.id === id ? [{ icon: 'edit', label: tr('Edit lyrics'), run: () => lyricsSheet() }] : []),
    ...(ready && s.lang === 'ja' ? [{ icon: 'edit', label: tr('Edit furigana'), run: () => furiganaSheet(id, again) }] : []),
    ...(ready && s.audio ? [{ icon: 'film', label: tr('Find the music video'), run: () => mvSheet(s) }] : []),
    ...(!REMOTE && hasVersions(s) ? [{ icon: 'music', label: tr('Other versions'), run: () => sameVersions(s) }] : []),
    ...(s.audio && !REMOTE && !androidOn() ? [{ icon: 'folder', label: tr('Show the file'), run: () => call('song_show_file', { id }) }] : []),
    ...(ready && !s.video && s.url ? [{ icon: 'film', label: 'Download the video', run: async () => {
      await call('add_video', { id }); toast('Downloading the video…');
    } }] : []),
    ...(s.url ? [{ icon: 'globe', label: 'Open the song page', run: () => api('open_url', { url: s.url }) }] : []),
    ...(ready ? [{ icon: 'download', label: 'Copy lyrics (timed)', run: async () => { await navigator.clipboard.writeText(await api('lyrics_text', { id, timed: true })); toast('Lyrics copied.'); } }] : []),
    '-',
    ...((s.url || ready) && !busy ? [{ icon: 'undo', label: 'Re-analyze song', run: () => resetSong(s, again) }] : []),
    { icon: 'edit', label: 'Tags', run: () => tagsSheet(id) },
    { icon: 'trash', label: 'Delete song', danger: true, run: async () => {
      if (!(await confirmSheet('Delete this song?', 'Its audio and lyrics are removed. Cards you made from it stay in your decks.', 'Delete', true))) return;
      releaseSong(id); await call('delete_song', { id }); onPage ? go('karaoke') : tileGoes(id).then(loadSongs).then(() => S.kdraw?.());
    } },
  ]);
}
