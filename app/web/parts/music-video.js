// Find the music video (song menus): for a song whose video is only its cover art, a lyric video or nothing, its music
// video from YouTube plays under it. The song's own sound and timings stay; the server lines the video up with the
// sound (features/video, mv_use). Part of the window's scripts (index.html loads them in order).
function mvSheet(s) {
  const sh = sheet(`<h2>${tr('Find the music video')}</h2>
    <p class="muted">${tr('The music video plays under the song, lined up with its sound. The song itself, its lyrics and timings stay as they are.')}${s.video ? ' ' + tr('It replaces the video the song has now.') : ''}</p>
    <div id="mv-list" class="mv-list"><div class="muted" style="margin:18px 4px">${busy('Looking on YouTube…')}</div></div>
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button></div>`, { wide: true });
  api('mv_search', { id: s.id }).then(list => {
    const box = $('#mv-list', sh.el); if (!box) return;
    box.innerHTML = list.length ? list.map((v, i) => `<div class="mv-item" data-i="${i}">
        <img src="${esc(v.thumb)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'">
        <div class="mv-txt"><b class="notr">${esc(v.title)}</b><div class="faint notr">${esc(v.channel)}${v.duration ? ' · ' + fmtTime(v.duration) : ''}</div>
          <div class="row" style="gap:6px;margin-top:6px">${v.likely ? `<span class="tag good">${tr('Likely the music video')}</span>` : ''}${v.current ? `<span class="tag">${tr("The song's own link")}</span>` : ''}</div></div>
        <button class="btn small primary">${tr('Use this one')}</button></div>`).join('')
      : `<div class="muted" style="margin:18px 4px">${tr('No video found for this song.')}</div>`;
    $$('.mv-item', box).forEach(el => {
      const v = list[+el.dataset.i];
      $('button', el).onclick = async () => {
        await call('mv_use', { id: s.id, url: v.url }); sh.close();
        toast(tr('Downloading the music video. It plays under the song once it\'s lined up.'), '', { label: tr('Open'), run: () => go('song', { id: s.id }) });
      };
      $('img', el).onclick = () => api('open_url', { url: v.url });
      $('img', el).title = tr('Watch it on YouTube');
    });
  }).catch(e => { const box = $('#mv-list', sh.el); if (box) box.innerHTML = `<div class="muted" style="margin:18px 4px;color:var(--bad)">${esc(e.message)}</div>`; });
}
