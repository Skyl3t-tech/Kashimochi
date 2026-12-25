// The lyrics look on the video. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------------------------------------------------------------- lyrics look on the video
// position (bottom, top, or dragged anywhere: on the video, or in Settings' preview, F27) and how dark the box behind the lyrics is
// a look painted on a lyrics box: position, background, sizes, outline, shadow, dimming; the style, font and colours
// go on the box around it (the player's #vbox, or the preview in Settings)
function paintLook(box, L, lang, mode = lookMode()) {
  const holder = box.closest('#vbox, .look-prev') || box.parentElement;
  const pos = L.sub_pos || 'bottom';
  box.classList.toggle('pos-top', pos === 'top');
  box.classList.toggle('pos-custom', pos === 'custom');
  const [x, y] = L.sub_xy || [50, 82];
  box.style.left = pos === 'custom' ? x + '%' : '';
  box.style.top = pos === 'custom' ? y + '%' : '';
  box.style.setProperty('--sub-bg', L.sub_bg ?? 0.62);
  box.style.setProperty('--sub-scale', L.sub_scale || 1);
  [['--rt-scale', 'sub_rt'], ['--ro-scale', 'sub_ro'], ['--tr-scale', 'sub_tr'], ['--k-ol', 'kara_outline'], ['--k-sh', 'kara_shadow']]
    .forEach(([v, k]) => box.style.setProperty(v, L[k] ?? 1));
  box.classList.toggle('no-ruby', !topOn(lang, mode));
  holder.dataset.kstyle = (mode === 'karaoke' ? L.kara_style : lk('kara_style', 'karaoke')) || 'outline';  // the style is set in the Karaoke look only
  const f = lyricFont(lang, mode);
  holder.style.setProperty('--lyr-font', fontStack(lang, f));
  holder.style.setProperty('--lyr-weight', f.weight || 400);
  holder.style.setProperty('--k-fill', L.kara_fill || '#ffd84d');
  holder.style.setProperty('--k-rest', L.kara_rest || '#ffffff');
  holder.style.setProperty('--k-edge', L.kara_edge || '#1b2a6b');
  const dim = +L.video_dim || 0;
  $$('video, .sing-bg', holder).forEach(e => e.style.filter = e.classList.contains('sing-bg') ? `blur(28px) brightness(${(0.45 * (1 - dim)).toFixed(3)})` : dim ? `brightness(${(1 - dim).toFixed(2)})` : '');
}
function applySubLook() {
  const box = $('#vsub'); if (!box || box.closest('.look-prev')) return;
  paintLook(box, lookOf(), S.song?.song?.lang, lookMode());
}
// changes to the look: shown at once, saved a moment later (all of them, for the mode they belong to)
const lookPending = {};
let subLookT;
function saveSubLook(v, mode = lookMode()) {
  const st = S.boot.settings;
  for (const [k, x] of Object.entries(v)) {
    if (LOOK_KEYS.includes(k)) st['look_' + mode] = { ...lookOf(mode), [k]: x };
    else st[k] = x;
  }
  Object.assign(lookPending, lookValues({}, mode), Object.fromEntries(Object.entries(v).filter(([k]) => !LOOK_KEYS.includes(k))));
  if (Object.keys(v).some(k => LOOK_KEYS.includes(k))) lookPending['look_' + mode] = st['look_' + mode];
  applySubLook(); applyTheme();
  clearTimeout(subLookT);
  subLookT = setTimeout(() => { const send = { ...lookPending }; Object.keys(lookPending).forEach(k => delete lookPending[k]); api('settings_update', { values: send }).then(x => S.boot.settings = x); }, 400);
}
// looks: the whole look saved under a name, kept apart for Study and Karaoke; "Default" puts the look back as it
// came. (Saved looks from before were one list for both: each mode starts with a copy of it.)
const LOOK_DEFAULTS = { readings: {}, sing_lyrics: true, sing_tr: false, show_translation: true, kara_style: 'outline', kara_outline: 1,
  kara_shadow: 1, sub_scale: 1, sub_rt: 1, sub_ro: 1, sub_tr: 1, sub_pos: 'bottom', sub_xy: [50, 82], sub_bg: 0.62, video_dim: 0,
  kara_fill: '#ffd84d', kara_rest: '#ffffff', kara_edge: '#1b2a6b', fonts: {} };
function lookProfiles(mode = lookMode()) {
  const saved = S.boot.settings.look_profiles;
  if (Array.isArray(saved)) return saved.filter(p => !['Study', 'Sing-along', tr('Study'), tr('Sing-along')].includes(p.name));
  return (saved && saved[mode]) || [];
}
function lookProfilesSet(mode, list) {
  const saved = S.boot.settings.look_profiles;
  const all = Array.isArray(saved) ? { study: lookProfiles('study'), karaoke: lookProfiles('karaoke') } : { study: [], karaoke: [], ...(saved || {}) };
  all[mode] = list;
  return api('settings_update', { values: { look_profiles: all } }).then(x => S.boot.settings = x);
}
const sameLook = (a, b) => LOOK_KEYS.every(k => JSON.stringify(a[k] ?? null) === JSON.stringify(b[k] ?? null));
function saveLookAs(mode, after) {
  const list = lookProfiles(mode);
  const sh = sheet(`<h2>${tr('Save this look')}</h2><p class="muted">${tr("What's shown, the karaoke style, sizes, position, background and colours, under a name. The same name replaces it.")}</p>
    <div class="field" style="margin-top:12px"><input class="input" id="lk-name" maxlength="30" placeholder="${tr('Name, e.g. Practice')}"></div>
    <div class="actions"><button class="btn" data-close>${tr('Cancel')}</button><button class="btn primary" id="lk-ok">${tr('Save')}</button></div>`);
  const inp = $('#lk-name', sh.el); inp.focus();
  const ok = async () => {
    const name = inp.value.trim(); if (!name) return;
    await lookProfilesSet(mode, list.filter(p => p.name.toLowerCase() !== name.toLowerCase()).concat({ name, v: lookOf(mode) }));
    sh.close(); toast(tr('Saved.')); after && after();
  };
  $('#lk-ok', sh.el).onclick = ok; inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
}
async function dropLook(mode, name, after) {
  await lookProfilesSet(mode, lookProfiles(mode).filter(p => p.name !== name));
  after && after();
}
// a font's button is written in the font once it's on this computer
const fontStackLabel = (lang, f) => !f.family ? (f.stack || '') : fontsReady[f.key] || !f.file ? `"${f.family}", ${(S.boot.fonts[lang] || [])[0]?.stack || 'sans-serif'}` : 'inherit';
// The look's controls, in the player's lyrics menu and in Settings › Lyrics look. o: { mode, lang, player (in the
// player: sync, no colours), hasTr (the song has a translation), changed() after each change }
const KSTYLES = [['outline', 'Outline fills'], ['fill', 'Words fill'], ['word', 'Whole word'], ['dot', 'Bouncing dot']];
function lookControls(host, o) {
  const draw = () => {
    const L = lookOf(o.mode), kara = o.mode === 'karaoke', lang = o.lang, scroll = host.scrollTop;
    const pct = v => Math.round((v ?? 1) * 100);
    const trKey = kara ? 'sing_tr' : 'show_translation';
    const on = { lyrics: true, ruby: rdg(lang, 'ruby', o.mode), ro: rdg(lang, 'ro', o.mode), tr: !!L[trKey],
      top: topOn(lang, o.mode), line: roLineOn(lang, o.mode) };
    const tgl = (k, label, val, off) => `<label class="row rp-row lk-tg ${off ? 'off' : ''}"><span style="flex:1">${tr(label)}</span><label class="switch"><input type="checkbox" data-show="${k}" ${val ? 'checked' : ''} ${off ? 'disabled' : ''}><span></span></label></label>`;
    const sl = (k, label, v, min, max) => `<div class="lk-sl"><span>${tr(label)}</span><span class="mono faint" data-slv="${k}">${pct(v)}%</span></div><input type="range" data-sl="${k}" min="${min}" max="${max}" step="5" value="${pct(v)}">`;
    const rubyName = lang === 'zh' ? 'Pinyin' : 'Furigana';
    const profs = lookProfiles(o.mode);
    const pos = L.sub_pos || 'bottom', bg = Math.round((L.sub_bg ?? 0.62) * 100);
    host.innerHTML = `<div class="lk-group"><div class="t">${tr('Looks')}</div>
      <div class="lk-profs"><div class="seg long" id="lk-prof-${o.mode}${o.player ? '-p' : ''}"><button class="${sameLook(L, LOOK_DEFAULTS) ? 'on' : ''}" data-lkdef>${tr('Default')}</button>${profs.map((p, i) => `<button class="${sameLook(L, p.v) ? 'on' : ''}" data-prof="${i}" title="${tr('Right-click to delete')}">${esc(p.name)}</button>`).join('')}</div><button class="btn small" data-lksave>${icon('plus', 14)} ${tr('Save this look')}</button></div></div>
      <div class="lk-group"><div class="t lk-h">${tr("What's shown")}</div>
      ${hasRuby(lang) ? tgl('ruby', rubyName, on.ruby) : ''}
      ${hasRo(lang) ? tgl('ro', lang === 'ko' ? 'Romanization' : 'Rōmaji', on.ro) : ''}
      ${hasRo(lang) || hasRuby(lang) ? `<div class="faint lk-note">${tr(lang === 'ko' ? 'Romanization goes above the words.' : lang === 'ja' ? 'Above the words; with both on, rōmaji goes under the line.' : 'Above the words.')}</div>` : ''}
      ${tgl('tr', 'Translation', on.tr, o.player && !o.hasTr)}
      ${o.player && !o.hasTr ? `<div class="faint lk-note">${tr('No translation for this song yet (Study › Translation).')}</div>` : ''}</div>
      <div class="lk-group"><div class="t lk-h">${tr('Sizes')}</div>
      ${on.lyrics ? sl('sub_scale', 'Lyrics', L.sub_scale, 50, 200) : ''}
      ${on.top ? sl('sub_rt', topName(lang, o.mode), L.sub_rt, 50, 200) : ''}
      ${on.line ? sl('sub_ro', 'Rōmaji', L.sub_ro, 50, 200) : ''}
      ${on.tr ? sl('sub_tr', 'Translation', L.sub_tr, 50, 200) : ''}</div>
      <div class="lk-group"><div class="t lk-h">${tr(kara ? 'Karaoke style' : 'Text')}</div>
      ${kara ? `<div class="seg lk-ks">${KSTYLES.map(([k, l]) => `<button data-ks="${k}" class="${(L.kara_style || 'outline') === k ? 'on' : ''}">${tr(l)}</button>`).join('')}</div>` : ''}
      ${sl('kara_outline', 'Outline', L.kara_outline, 0, 200)}${sl('kara_shadow', 'Shadow', L.kara_shadow, 0, 200)}
      ${o.player ? '' : `<div class="lk-sl"><span>${tr('Font')} · ${esc(LANG_LABEL[lang] || lang)}</span></div><div class="seg lk-font">${(S.boot.fonts[lang] || []).map(f => `<button data-kf="${f.key}" class="${lyricFont(lang, o.mode).key === f.key ? 'on' : ''}" style="font-family:${esc(fontStackLabel(lang, f))};font-weight:${f.weight || 400}">${esc(tr(f.label))}</button>`).join('')}</div>
      <div class="faint lk-note">${tr('Each language has its own fonts. Fonts from Google Fonts download the first time you pick them.')}</div>
      <div class="lk-sl"><span>${tr('Colours')}</span></div><div class="kcols lk-cols">${KARA_PRESETS.map(c => `<button class="kswatch ${(L.kara_fill || '#ffd84d').toLowerCase() === c ? 'on' : ''}" data-kc="${c}" style="background:${c}" title="${c}"></button>`).join('')}
        <label class="kpick" title="${tr('Fill colour')}">${tr('Fill')} <input type="color" data-kcol="kara_fill" value="${L.kara_fill || '#ffd84d'}"></label>
        <label class="kpick" title="${tr('Colour before it fills')}">${tr('Before')} <input type="color" data-kcol="kara_rest" value="${L.kara_rest || '#ffffff'}"></label>
        <label class="kpick" title="${tr('Outline')}">${tr('Outline')} <input type="color" data-kcol="kara_edge" value="${L.kara_edge || '#1b2a6b'}"></label>
        <button class="btn small" data-kreset>${tr('Reset')}</button></div>`}</div>
      <div class="lk-group"><div class="t lk-h">${tr('Position')}</div>
      <div class="seg lk-pos">${[['bottom', 'Bottom'], ['top', 'Top']].map(([k, l]) => `<button data-pos="${k}" class="${pos === k ? 'on' : ''}">${tr(l)}</button>`).join('')}${pos === 'custom' ? `<button class="on" disabled>${tr('Moved')}</button>` : ''}</div>
      <div class="faint" style="margin-top:6px">${tr(o.player ? 'Or drag the lyrics anywhere on the video' : 'Or drag the lyrics anywhere in the preview')}</div>
      <div class="lk-sl"><span>${tr('Background')}</span><span class="mono faint" data-slv="sub_bg">${bg}%</span></div><input type="range" data-sl="sub_bg" min="0" max="100" step="5" value="${bg}">
      <div class="faint" style="margin-top:4px">${tr('At 0 the words get an outline instead of a box')}</div>
      ${sl('video_dim', 'Dim the video', L.video_dim ?? 0, 0, 80)}</div>
      ${o.player && kara ? `<div class="lk-group"><div class="t lk-h">${tr('Karaoke sync')}</div><div class="row look-sync">${syncCtl(true)}</div>
      <div class="faint" style="margin-top:4px">${tr('Earlier or later, for this song')}</div></div>` : ''}`;
    host.scrollTop = scroll;
    $$('input[type=range]', host).forEach(fillRange);
    if (o.player && kara) bindSync();
    const save = v => { saveSubLook(v, o.mode); o.changed && o.changed(); };
    $$('[data-show]', host).forEach(c => c.onchange = async () => {
      const k = c.dataset.show;
      if (k === 'tr') save({ [trKey]: c.checked });
      else { await setRdg(lang, k, c.checked, o.mode); applySubLook(); o.changed && o.changed(); }
      draw();
    });
    $$('[data-ks]', host).forEach(b => b.onclick = () => { save({ kara_style: b.dataset.ks }); draw(); });
    $$('[data-kf]', host).forEach(b => b.onclick = async () => {
      const f = (S.boot.fonts[lang] || []).find(x => x.key === b.dataset.kf);
      if (f?.file && !fontsReady[f.key]) toast(tr('Getting the font…'));
      await ensureFont(f || {});
      save({ fonts: { ...(lookOf(o.mode).fonts || {}), [lang]: b.dataset.kf } }); draw();
    });
    $$('[data-kc]', host).forEach(b => b.onclick = () => { save({ kara_fill: b.dataset.kc }); draw(); });
    $$('[data-kcol]', host).forEach(i => i.oninput = () => save({ [i.dataset.kcol]: i.value }));
    $$('[data-kreset]', host).forEach(b => b.onclick = () => { save({ kara_fill: '#ffd84d', kara_rest: '#ffffff', kara_edge: '#1b2a6b' }); draw(); });
    $$('[data-pos]', host).forEach(b => b.onclick = () => { save({ sub_pos: b.dataset.pos }); draw(); });
    $$('[data-sl]', host).forEach(r => r.oninput = () => {
      const k = r.dataset.sl, v = +r.value / 100;
      $(`[data-slv="${k}"]`, host).textContent = r.value + '%'; fillRange(r);
      if (k === 'sub_scale' && o.player) $('#subsz-v') && ($('#subsz-v').textContent = r.value + '%');
      save({ [k]: v });
    });
    $$('[data-prof]', host).forEach(b => {
      const p = profs[+b.dataset.prof];
      b.onclick = () => { save(JSON.parse(JSON.stringify(p.v))); toast(tr('Look: {n}').replace('{n}', p.name)); draw(); };
      b.oncontextmenu = e => { e.preventDefault(); menu({ x: e.clientX, y: e.clientY }, [{ icon: 'trash', label: tr('Delete “{n}”').replace('{n}', p.name), danger: true, run: () => dropLook(o.mode, p.name, draw) }]); };
    });
    $('[data-lkdef]', host).onclick = () => { save(JSON.parse(JSON.stringify(LOOK_DEFAULTS))); toast(tr('Look: {n}').replace('{n}', tr('Default'))); draw(); };
    $('[data-lksave]', host).onclick = () => saveLookAs(o.mode, draw);
  };
  draw();
  return draw;
}
function bindSubDrag() {
  const box = $('#vsub'), vb = $('#vbox'); if (!box || !vb) return;
  let start = null;
  box.addEventListener('pointerdown', e => {
    if (e.button !== 0 || !e.target.closest('.vsub-line, .vsub-tr, .vsub-ro')) return;
    const r = box.getBoundingClientRect();
    start = { x: e.clientX, y: e.clientY, cx: r.left + r.width / 2, cy: r.top + r.height / 2, moved: false, id: e.pointerId };
  });
  window.addEventListener('pointermove', e => {
    if (!start || e.pointerId !== start.id) return;
    if (!start.moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6) return;
    if (!start.moved) { start.moved = true; box.classList.add('dragging'); }
    const R = vb.getBoundingClientRect(), cl = v => Math.max(5, Math.min(95, v));
    const x = cl((start.cx + e.clientX - start.x - R.left) / R.width * 100), y = cl((start.cy + e.clientY - start.y - R.top) / R.height * 100);
    const m = lookMode(); S.boot.settings['look_' + m] = { ...lookOf(m), sub_pos: 'custom', sub_xy: [Math.round(x * 10) / 10, Math.round(y * 10) / 10] }; applySubLook();
  });
  window.addEventListener('pointerup', () => {
    if (!start) return;
    if (start.moved) {
      S.vid.dragged = Date.now(); box.classList.remove('dragging');
      saveSubLook({ sub_pos: 'custom', sub_xy: lk('sub_xy') });
      $('.vlook-pop') && lookPop(true);
    }
    start = null;
  });
  // a drag isn't a click on a word
  box.addEventListener('click', e => { if (Date.now() - (S.vid.dragged || 0) < 300) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
}
// the lyrics button by the player: the look of this mode (Karaoke on the singing screen, Study elsewhere)
function lookPop(refresh) {
  const old = $('.vlook-pop.look');
  if (old && !refresh) { old.remove(); return; }
  const scroll = old ? old.scrollTop : 0;
  old?.remove(); $$('.vlook-pop').forEach(x => x.remove());
  const pop = document.createElement('div');
  pop.className = 'vlook-pop look';
  $('#v-look').parentElement.appendChild(pop);
  lookControls(pop, { mode: lookMode(), lang: S.song?.song?.lang, player: true, hasTr: !!S.song?.translation,
    changed: () => { S.vid.ka = undefined; highlightVideoLine(true); } });
  pop.scrollTop = scroll;
  pop.onclick = e => e.stopPropagation();
  setTimeout(() => document.addEventListener('click', function off(e) { if (!pop.contains(e.target) && !e.target.closest('.menu, .scrim')) { pop.remove(); document.removeEventListener('click', off); } }), 0);
}
// Settings › Lyrics look: Study or Karaoke, a sample line in the chosen language playing in a little player, the controls
const LOOK_SAMPLES = {
  ja: [[['春', 'はる', 'haru'], ['の', '', 'no'], ['駅', 'えき', 'eki'], ['で', '', 'de'], ['君', 'きみ', 'kimi'], ['を', '', 'o'], ['待', 'ま', 'ma'], ['っていた', '', 'tteita']], 'I was waiting for you at the spring station',
    [['桜', 'さくら', 'sakura'], ['が', '', 'ga'], ['静', 'しず', 'shizu'], ['かに', '', 'kani'], ['散', 'ち', 'chi'], ['っていく', '', 'tteiku']], 'The cherry blossoms quietly fall'],
  ko: [[['하늘에', '', 'haneure'], [' ', '', ''], ['노래를', '', 'noraereul'], [' ', '', ''], ['불러요', '', 'bulleoyo']], 'I sing a song to the sky',
    [['너를', '', 'neoreul'], [' ', '', ''], ['기다릴게', '', 'gidarilge']], "I'll wait for you"],
  en: [[['I', '', ''], [' ', '', ''], ['was', '', ''], [' ', '', ''], ['waiting', '', ''], [' ', '', ''], ['for', '', ''], [' ', '', ''], ['you', '', ''], [' ', '', ''], ['tonight', '', '']], "Je t'attendais ce soir",
    [['under', '', ''], [' ', '', ''], ['the', '', ''], [' ', '', ''], ['falling', '', ''], [' ', '', ''], ['stars', '', '']], 'sous les étoiles filantes'],
  zh: [[['我', 'wǒ', 'wǒ'], ['们', 'men', 'men'], ['一', 'yì', 'yì'], ['起', 'qǐ', 'qǐ'], ['唱', 'chàng', 'chàng'], ['歌', 'gē', 'gē']], "Let's sing together",
    [['春', 'chūn', 'chūn'], ['天', 'tiān', 'tiān'], ['的', 'de', 'de'], ['风', 'fēng', 'fēng']], 'The spring wind'],
};
function lookSampleLine(lang, n, t0) {
  const [segs, trText] = [LOOK_SAMPLES[lang][n * 2], LOOK_SAMPLES[lang][n * 2 + 1]];
  let t = t0;
  const html = segs.map(([text, r, ro]) => {
    const chars = [...text].length, ks = [];
    for (let i = 0; i < chars; i++) { ks.push(`${t.toFixed(2)}-${(t + 0.28).toFixed(2)}`); t += 0.3; }
    const top = roOnTop(lang, S.lookSetMode || 'study') ? ro : rdg(lang, 'ruby', S.lookSetMode || 'study') ? r : '';
    const body = top ? `<ruby>${esc(text)}<rt>${esc(top)}</rt></ruby>` : esc(text);
    return text.trim() ? `<span class="ks" data-k="${ks.join(',')}">${body}</span>` : ' ';
  }).join('');
  const roText = segs.map(s => s[2]).filter(Boolean).join(' ');
  return { html, ro: roText, tr: trText, end: t };
}
function lookSettings(card) {
  if (!card) return;
  let mode = S.lookSetMode || 'study', lang = S.lookSetLang || (S.boot.languages.some(l => l.code === 'ja') ? 'ja' : S.boot.languages[0]?.code || 'ja');
  card.innerHTML = `<div class="row lk-top"><div class="seg" id="lk-mode"><button data-m="study">${tr('Study')}</button><button data-m="karaoke">${tr('Karaoke')}</button></div>
      <span class="faint lk-desc" id="lk-desc"></span><span class="spacer"></span>
      <div class="seg" id="lk-lang">${S.boot.languages.map(l => `<button data-l="${l.code}">${LANG_LABEL[l.code] || l.code}</button>`).join('')}</div></div>
    <div class="lk-body"><div class="lk-prev-col"><div class="lk-frame"><div class="vbox look-prev" id="lk-prev"><div class="sing-bg"></div><div class="vsub" id="vsub"></div></div></div>
      <div class="faint" style="margin-top:8px">${tr('A sample line, playing as it would in the player. Drag it to place the lyrics.')}</div></div>
      <div class="lk-ctl" id="lk-ctl"></div></div>`;
  const prev = $('#lk-prev', card), box = $('#vsub', prev);
  // the preview is a player-sized stage (800 × 450) shrunk to fit, so sizes look as they will in the player
  const frame = $('.lk-frame', card), fit = () => { prev.style.transform = `scale(${(frame.clientWidth || 480) / 800})`; };
  new ResizeObserver(fit).observe(frame); fit();
  let lines = [];
  const render = () => {
    const L = lookOf(mode), kara = mode === 'karaoke';
    prev.classList.toggle('sing', kara);
    box.className = 'vsub' + (kara ? ' kara' : ''); box.setAttribute('lang', lang);
    const a = lookSampleLine(lang, 0, 0.4), b = lookSampleLine(lang, 1, a.end + 0.6);
    lines = [a, b];
    const showTr = kara ? L.sing_tr : L.show_translation, ro = roLineOn(lang, mode), words = true;
    const one = l => `${words ? `<div class="vsub-line">${l.html}</div>` : ''}${ro ? `<div class="vsub-ro">${esc(l.ro)}</div>` : ''}${showTr ? `<div class="vsub-tr">${esc(l.tr)}</div>` : ''}`;
    box.innerHTML = kara ? `<div class="kara-row top cur">${one(a)}</div><div class="kara-row bottom">${one(b)}</div>` : one(a);
    paintLook(box, L, lang, mode);
  };
  const tick = () => {
    if (!prev.isConnected) return;
    requestAnimationFrame(tick);
    const total = (lines[1]?.end || 6) + 1.2, t = (performance.now() / 1000) % total;
    const kara = mode === 'karaoke';
    if (kara) { const second = t > lines[0].end + 0.3; $$('.kara-row', box).forEach((r, i) => r.classList.toggle('cur', i === (second ? 1 : 0))); }
    for (const k of box.querySelectorAll('.ks')) ksFill(k, t);
    if (prev.dataset.kstyle === 'dot' && kara) kdot(t, box.querySelector('.kara-row.cur .vsub-line'));
  };
  const setMode = m => {
    mode = S.lookSetMode = m;
    $$('#lk-mode button', card).forEach(b => b.classList.toggle('on', b.dataset.m === m));
    $('#lk-desc', card).textContent = tr(m === 'karaoke' ? 'The singing screen' : 'Song pages and clips');
    redrawCtl = lookControls($('#lk-ctl', card), { mode, lang, player: false, changed: render });
    render();
  };
  let redrawCtl = () => { };
  // drag the sample anywhere in the preview, as on the video: where the lyrics go, in % of the picture (F27)
  // Provenance: tobi-engine 0.72.0, tobi_engine/web/parts/look-editor.js lines 201–221, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F27 "publish")
  box.style.pointerEvents = 'auto'; box.style.cursor = 'grab'; box.style.touchAction = 'none';
  box.onpointerdown = e => {
    if (e.button !== 0) return;
    box.setPointerCapture(e.pointerId);
    const r = box.getBoundingClientRect(), cx = r.left + r.width / 2 - e.clientX, cy = r.top + r.height / 2 - e.clientY;
    let moved = false;
    box.onpointermove = m => {
      const R = prev.getBoundingClientRect(), cl = (v, a, b) => Math.max(a, Math.min(b, v));
      let x = cl((m.clientX + cx - R.left) / R.width * 100, 5, 95);
      const y = cl((m.clientY + cy - R.top) / R.height * 100, 8, 92);
      if (Math.abs(x - 50) < 3) x = 50;  // centred, when close
      if (!moved) box.classList.add('dragging');
      moved = true;
      S.boot.settings['look_' + mode] = { ...lookOf(mode), sub_pos: 'custom', sub_xy: [Math.round(x * 10) / 10, Math.round(y * 10) / 10] };
      paintLook(box, lookOf(mode), lang, mode);
    };
    box.onpointerup = box.onpointercancel = () => {
      box.onpointermove = box.onpointerup = box.onpointercancel = null;
      box.classList.remove('dragging');
      if (moved) { saveSubLook({ sub_pos: 'custom', sub_xy: lk('sub_xy', mode) }, mode); redrawCtl(); }
    };
  };
  $$('#lk-mode button', card).forEach(b => b.onclick = () => setMode(b.dataset.m));
  $$('#lk-lang button', card).forEach(b => b.onclick = () => { lang = S.lookSetLang = b.dataset.l; $$('#lk-lang button', card).forEach(x => x.classList.toggle('on', x === b)); setMode(mode); });
  $$('#lk-lang button', card).forEach(b => b.classList.toggle('on', b.dataset.l === lang));
  setMode(mode);
  requestAnimationFrame(tick);
}
