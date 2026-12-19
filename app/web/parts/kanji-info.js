// Japanese pitch accent and kanji details in the word sheet (report C item 2), from Kanjium (Uros O.) with KANJIDIC
// and KRADFILE (EDRDG), all CC BY-SA 4.0, downloaded in Settings › Dictionaries. The pitch is drawn over the kana:
// a line on top for high morae, a step down where the pitch drops; a word that never drops (heiban) keeps the
// following particle high.
const PITCH_KIND = { heiban: 'Flat (heiban)', atamadaka: 'Drops after the first (atamadaka)', nakadaka: 'Drops in the middle (nakadaka)', odaka: 'Drops after the word (odaka)' };
function pitchHtml(a) {
  // drawn like a dictionary's pitch graph (V, 19 Dec): a dot per mora, high or low, joined by flat and slanted lines,
  // and a hollow dot for the particle after the word
  const ms = a.morae, FS = 18, HI = 5, LO = 19;
  const widths = ms.map(m => Math.max(1, [...m.m].length) * FS + 6);
  const xs = [];
  let x = 0;
  widths.forEach(w => { xs.push(x + w / 2); x += w; });
  const pw = FS + 6; xs.push(x + pw / 2); x += pw;  // (the particle)
  const highs = [...ms.map(m => m.high), a.particle_high];
  const pts = highs.map((h, i) => `${xs[i].toFixed(1)},${h ? HI : LO}`).join(' ');
  const dots = highs.map((h, i) => `<circle cx="${xs[i].toFixed(1)}" cy="${h ? HI : LO}" r="3.2" ${i === ms.length ? 'class="pa-pdot"' : ''}/>`).join('');
  const svg = `<svg class="pa-svg" width="${x}" height="24" viewBox="0 0 ${x} 24" aria-hidden="true"><polyline points="${pts}"/>${dots}</svg>`;
  const kana = ms.map((m, i) => `<span class="pa-k" style="width:${widths[i]}px">${esc(m.m)}</span>`).join('') + `<span class="pa-k pa-p" style="width:${pw}px"></span>`;
  return `<span class="pa" lang="ja" title="${esc(tr(PITCH_KIND[a.kind] || ''))}">${svg}<span class="pa-kana">${kana}</span></span><span class="pa-n mono">[${a.drop}]</span>`;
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
