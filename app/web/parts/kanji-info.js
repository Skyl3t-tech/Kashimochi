// Japanese pitch accent and kanji details in the word sheet (report C item 2), from Kanjium (Uros O.) with KANJIDIC
// and KRADFILE (EDRDG), all CC BY-SA 4.0, downloaded in Settings › Dictionaries. The pitch is drawn over the kana:
// a line on top for high morae, a step down where the pitch drops; a word that never drops (heiban) keeps the
// following particle high.
const PITCH_KIND = { heiban: 'Flat (heiban)', atamadaka: 'Drops after the first (atamadaka)', nakadaka: 'Drops in the middle (nakadaka)', odaka: 'Drops after the word (odaka)' };
function pitchHtml(a) {
  const ms = a.morae;
  const cells = ms.map((m, i) => {
    const next = i + 1 < ms.length ? ms[i + 1].high : a.particle_high;
    return `<span class="pa-m ${m.high ? 'h' : 'l'} ${m.high && !next ? 'dn' : ''} ${!m.high && next ? 'up' : ''}">${esc(m.m)}</span>`;
  }).join('');
  return `<span class="pa" lang="ja" title="${esc(tr(PITCH_KIND[a.kind] || ''))}">${cells}<span class="pa-m pa-p ${a.particle_high ? 'h' : 'l'}">${'\u25b8'}</span></span><span class="pa-n mono">[${a.drop}]</span>`;
}
function jaExtras(r) {
  if (!r.kanjium) return `<div class="ja-more faint"><button class="btn small" id="w-kanjium">${icon('download', 16)} ${tr('Pitch accent and kanji details')}</button></div>`;
  const pitch = (r.pitch || []).flatMap(p => p.accents.slice(0, 2));
  const kanji = r.kanji || [];
  return `<div class="ja-more">${pitch.length ? `<div class="pa-row"><span class="faint">${tr('Pitch accent')}</span> ${pitch.map(pitchHtml).join(' ')}</div>` : ''}
    ${kanji.length ? `<div class="kj-list">${kanji.map(k => `<div class="kj">
      <div class="kj-c" lang="ja">${esc(k.c)}</div>
      <div class="kj-t"><div class="notr">${esc(k.meanings.slice(0, 4).join(', '))}</div>
        <div class="faint" lang="ja">${k.on.length ? esc(k.on.slice(0, 4).join('、')) : ''}${k.on.length && k.kun.length ? ' · ' : ''}${esc(k.kun.slice(0, 4).join('、'))}</div>
        <div class="faint">${tr('{n} strokes').replace('{n}', k.strokes || '?')}${k.jlpt ? ' · ' + esc(k.jlpt.split(' ')[0]) : ''}${k.parts.length ? ` · ${tr('Parts')} <span lang="ja">${esc(k.parts.join(' '))}</span>` : ''}</div></div></div>`).join('')}</div>` : ''}</div>`;
}
document.addEventListener('click', e => {
  if (!e.target.closest || !e.target.closest('#w-kanjium')) return;
  mochiOpenSettings('dicts');
});
