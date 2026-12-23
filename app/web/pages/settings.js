// Settings. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ================================================================ SETTINGS
// (V, 22 Dec) after the start that put a chosen backup in place: say it worked (or why not)
function restoreNote(r) {
  if (!r) return;
  const when = r.created ? new Date(r.created * 1000).toLocaleString(uiLocale()) : '';
  if (r.ok) sheet(`<h2>${tr('Backup restored')}</h2><p class="muted">${when ? tr('{app} opened on your backup from {x}.').replace('{app}', appName()).replace('{x}', esc(when)) : tr('{app} opened on your backup.').replace('{app}', appName())} ${tr('The library you had before is kept aside in the data folder.')}</p>
      <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
  else sheet(`<h2>${tr('The backup wasn\'t restored')}</h2><p class="muted">${tr('{app} opened on the library you already had, unchanged.').replace('{app}', appName())} ${esc(r.error || '')}</p>
      <div class="actions"><button class="btn primary" data-close>OK</button></div>`);
}
async function restartApp() {
  if (!(await api('quit_now', { restart: true }).catch(() => false))) toast('Close かしもち and open it again to finish.');
}
async function reloadBoot() { S.boot = await api('boot'); applyName(); applyTheme(); langLabels(); outSinkRefresh(); }
async function pageSettings() {
  const st = S.boot.settings, gpu = S.boot.gpu;
  const sw = (k, on) => `<label class="switch"><input type="checkbox" data-s="${k}" ${on ? 'checked' : ''}><span></span></label>`;
  $('#main').innerHTML = `<div class="page"><div class="hero" style="justify-content:flex-start;gap:var(--sp-4)"><button class="icon-btn" id="set-back" title="Back">${icon('back')}</button><div><h1>Settings</h1></div></div>
    <div class="section-title" data-sec="look">Look</div>
    <div class="card">
      <div class="setting"><div><div class="t">App language</div><div class="d">Translations of the app's own words. Lyrics and dictionaries don't change.</div></div><div class="c"><select class="input notr" id="ui-lang" style="width:220px"><option value="" ${!st.ui_lang ? 'selected' : ''}>${esc(sameAsDevice())}</option>${UI_LANGS.map(([c, n]) => `<option value="${c}" ${st.ui_lang === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Theme</div></div><div class="c"><div class="seg" id="theme">${['auto', 'light', 'dark'].map(t => `<button data-v="${t}" class="${st.theme === t ? 'on' : ''}">${{ auto: 'Follow Windows', light: 'Light', dark: 'Kurogoma (dark)' }[t]}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Flavour</div><div class="d">The app's colours, each like a kind of mochi</div></div><div class="c"><div class="pal-row" id="palette">${PALETTES.map(([k, l, c, , m]) => `<button class="pal ${(st.palette || 'sakura') === k && !st.accent_custom ? 'on' : ''}" data-v="${k}" title="${l}"><i style="background:linear-gradient(180deg, ${m} 0 62%, ${c} 62%)"></i>${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Your own colour</div><div class="d">Instead of the flavour's colour, for buttons and highlights</div></div><div class="c" style="gap:var(--sp-3)"><input type="color" id="acc-custom" value="${st.accent_custom || '#e2587a'}" style="width:46px;height:34px;border:0;background:none;cursor:pointer">${st.accent_custom ? `<button class="btn small" id="acc-reset">Use the flavour's colour</button>` : ''}</div></div>
      <div class="setting"><div><div class="t">Roundness</div><div class="d">How soft the corners are</div></div><div class="c" style="width:260px"><input type="range" min="0.6" max="1.6" step="0.1" value="${st.roundness ?? 1.2}" id="round"><span class="mono" id="roundv" style="width:46px">${Math.round((st.roundness ?? 1.2) * 100)}%</span></div></div>
      <div class="setting"><div><div class="t">Song names</div><div class="d">On the cards and song pages: in the native script (kana and kanji, Chinese characters, hangul), in the alphabet, or both. Set a song's names in its menu › Edit the details.</div></div>
        <div class="c"><select class="input" id="song-names" style="width:260px">${[['both', 'Both (native script first)'], ['latin_first', 'Both (alphabet first)'], ['native', 'Only the native script'], ['latin', 'Only the alphabet']].map(([k, l]) => `<option value="${k}" ${(st.song_names || 'both') === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Text size</div><div class="d">Lyrics and cards</div></div><div class="c" style="width:260px"><input type="range" min="80" max="140" step="5" value="${st.font_size}" id="fs"><span class="mono" id="fsv" style="width:46px">${st.font_size}%</span></div></div>
    </div>
    <div class="section-title" data-sec="languages">${tr('Your languages')}</div>
    <div class="card">
      <div class="setting"><div><div class="t">${tr('Learning from')}</div><div class="d">${tr('Meanings, translations and new cards are written in this language. It starts as the app language; changing it here leaves the app language as it is.')}</div><div class="d" id="mean-step"></div></div>
        <div class="c"><select class="input notr" id="base-lang" style="width:220px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${baseLang() === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">${tr("I'm learning")}</div><div class="d">${tr('Home, the Library and new songs start with these languages; the others stay one click away.')}</div></div>
        <div class="c"><div class="chips" id="learn-langs">${allLangs().map(c => `<button class="chip ${learnLangs().includes(c) ? 'on' : ''}" data-l="${c}">${LANG_LABEL[c]}</button>`).join('')}</div></div></div>
    </div>
    <div class="section-title" data-sec="lyrics">Lyrics</div>
    <div class="card">
      ${S.boot.languages.map(l => `<div class="setting"><div><div class="t">${LANG_LABEL[l.code]} ${(LANG_NAME[l.code] || l.name) !== LANG_LABEL[l.code] ? `<span class="faint">${LANG_NAME[l.code] || l.name}</span>` : ''}</div><div class="d">${tr('The speed its songs and clips start at, keeping the key. Readings and romanization are in the lyrics look below.')}</div></div>
        <div class="c"><label class="row faint" style="gap:var(--sp-2);margin-left:var(--sp-4)" title="${tr('The speed its songs and clips start at')}">${tr('Speed')} <select class="input small" data-lspeed="${l.code}" style="width:84px">${SPEEDS.map(v => `<option value="${v}" ${langSpeed(l.code) === v ? 'selected' : ''}>${Math.round(v * 100)}%</option>`).join('')}</select></label></div></div>`).join('')}
      <div class="setting"><div><div class="t">Karaoke highlighting</div><div class="d">Light up each word as it's sung. Most precise on transcribed songs; on pasted lyrics and subtitles it's an estimate.</div></div><div class="c">${sw('karaoke', st.karaoke)}</div></div>
      <div class="setting"><div><div class="t">${tr('Get the lyrics from LRCLIB')}</div><div class="d">${tr('A free lyrics library, used for new songs whose video has no subtitles in the song’s language.')}</div></div><div class="c">${sw('check_lrclib', st.check_lrclib)}</div></div>
      <div class="setting"><div><div class="t">${tr('When no lyrics are found')}</div><div class="d">${tr('Ask me: the song’s page offers to look them up, paste them or write them down from the singing. Songs added to be sung are always written down.')}</div></div><div class="c"><div class="seg" id="no-lyr">${[['ask', 'Ask me'], ['write', 'Write them down']].map(([k, l]) => `<button data-v="${k}" class="${(st.no_lyrics || 'ask') === k ? 'on' : ''}">${tr(l)}</button>`).join('')}</div></div></div>
    </div>
    <div class="section-title" data-sec="lyricslook">${tr('Lyrics look')}</div>
    <div class="card" id="look-set"></div>
    <div class="section-title" data-sec="sites">Lyrics sites</div>
    <div class="card"><div class="muted" style="margin:var(--sp-1) var(--sp-1) var(--sp-3)">Searched from a song's Lyrics → Lyrics sites. Sites change their pages and some turn away automatic visits, so switch off the ones that don't work for you, and add the ones you use.</div>
      <div id="sites"></div><div class="row" style="margin-top:var(--sp-3)"><button class="btn tonal" id="site-add">${icon('plus', 18)} Add a site</button><button class="btn" id="site-reset">Restore the suggestions</button></div></div>
    <div class="section-title" data-sec="transcription">Transcription</div>
    <div class="card">
      <div class="setting"><div><div class="t">Speech model</div><div class="d">Downloads once, the first time it's used</div></div><div class="c"><select class="input" id="model" style="width:390px">${S.boot.models.map(m => `<option value="${m.id}" ${m.id === st.model ? 'selected' : ''}>${modelLabel(m)}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Songs at a time</div><div class="d">One at a time finishes each song sooner; the rest wait in line (their audio still downloads meanwhile). Several at once share the processor, so each one takes longer.</div></div>
        <div class="c"><div class="seg" id="parallel">${[1, 2, 3].map(n => `<button data-v="${n}" class="${(+st.parallel || 1) === n ? 'on' : ''}">${n === 1 ? 'One at a time' : n + ' at once'}</button>`).join('')}</div></div></div>
      ${isMac() ? '' : `<div class="setting"><div><div class="t">Graphics card</div><div class="d">${gpu.ready ? 'NVIDIA support is installed. Transcriptions use the graphics card when it can.' : gpu.nvidia ? 'An NVIDIA card was found. Setting it up (about 1.5 GB) makes transcriptions and clean vocals several times faster.' : 'Transcription runs on the processor. NVIDIA cards can be set up for speed.'}</div><div class="d" id="gpu-step"></div></div>
        <div class="c">${gpu.ready ? `<div class="seg" id="gpu">${['auto', 'off'].map(v => `<button data-v="${v}" class="${(st.gpu || 'auto') === v ? 'on' : ''}">${v === 'auto' ? 'Use it' : 'Don\'t use it'}</button>`).join('')}</div>` : `<button class="btn tonal" id="gpu-install" ${gpu.busy ? 'disabled' : ''}>${icon('chip', 18)} Set up graphics card</button>`}</div></div>`}
      <div class="setting"><div><div class="t">${tr('Precise lyric timing')}</div><div class="d">${tr('Once a song has its karaoke version, each syllable of the lyrics is placed where it\'s sung in the singer\'s voice (a forced-alignment model, about 355 MB, downloaded the first time). Lines it isn\'t sure about keep their usual timing.')}</div><div class="d" id="align-step"></div></div><div class="c">${sw('precise_timing', st.precise_timing ?? true)}</div></div>
      <div class="setting"><div><div class="t">Clean vocals</div><div class="d">Separates the voice from the music before transcribing, in the background, for better lyrics and karaoke timing. ${isMac() ? 'On a Mac it runs on the processor: it works, but takes a while for each song.' : 'Needs a powerful graphics card to be fast (an NVIDIA card set up above); on the processor it works, but much more slowly.'}</div><div class="d" id="voc-step"></div></div>
        <div class="c" id="voc-c"></div></div>
    </div>
    <div class="section-title" data-sec="video">Video</div>
    <div class="card">
      <div class="setting"><div><div class="t">Download songs with their video</div><div class="d">Off: songs are downloaded as sound only (smaller)</div></div><div class="c">${sw('song_video', st.song_video)}</div></div>
      <div class="setting"><div><div class="t">Open songs in</div><div class="d">Each song can switch with its Video / Audio button</div></div><div class="c"><div class="seg" id="song-view">${[['video', 'Video'], ['audio', 'Audio']].map(([k, l]) => `<button data-v="${k}" class="${(st.song_view || 'video') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Video quality</div><div class="d">For songs and clips. Higher looks better and takes more space</div></div><div class="c"><div class="seg" id="vq">${[480, 720, 1080].map(q => `<button data-v="${q}" class="${+st.video_quality === q ? 'on' : ''}">${q}p</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">Use people-made subtitles when a video has them</div><div class="d">More accurate than writing them down from the sound, and already timed</div></div><div class="c">${sw('prefer_subs', st.prefer_subs)}</div></div>
      <div class="setting"><div><div class="t">Pause after each line</div><div class="d">Also with P while watching</div></div><div class="c">${sw('auto_pause', st.auto_pause)}</div></div>
    </div>
    <div class="section-title" data-sec="karaoke">Karaoke and microphone</div>
    <div class="card" id="mic-set"></div>
    <div class="section-title" data-sec="translations">Translations</div>
    <div class="card">
      <div class="muted" style="font-size:13.5px;margin-bottom:var(--sp-2)">${TR_NOTE}</div>
      <div class="setting"><div><div class="t">Translate with</div><div class="d">The service used by default; each song can switch with its Translation button</div></div><div class="c"><div class="seg" id="tr-def">${[['builtin', 'Built-in (works offline)'], ['deepl', 'DeepL'], ['ms', 'Microsoft'], ...(androidOn() ? [] : [['llm', 'Local AI']])].map(([k, l]) => `<button data-v="${k}" class="${(st.tr_default || 'deepl') === k ? 'on' : ''}">${l}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">${tr('Translate into')}</div><div class="d">${tr('The language you learn from (Settings › Your languages). Each song can also switch to English with its Translation button.')}</div></div><div class="c">${baseLang() === 'en' ? `<div class="seg" id="dl-target">${[['EN-US', 'English (US)'], ['EN-GB', 'English (UK)']].map(([k, l]) => `<button data-v="${k}" class="${(st.deepl_target === 'EN-GB' ? 'EN-GB' : 'EN-US') === k ? 'on' : ''}">${l}</button>`).join('')}</div>` : `<span class="notr">${UI_LANGS.find(([c]) => c === baseLang())[1]}</span>`}</div></div>
      <div class="setting"><div><div class="t">Translate new songs and clips automatically</div><div class="d">Off: translate a song when you pick a service on its Translation button</div></div><div class="c">${sw('deepl_auto', st.deepl_auto)}</div></div>
    </div>
    ${MT_CARD()}
    <div class="card" ${androidOn() ? 'hidden' : ''}>
      <h2>Local AI (Ollama)</h2><div class="muted" style="font-size:13.5px">${TR_INFO.llm.what}</div>${trInfoHtml('llm')}
      <div class="setting"><div><div class="t">Ollama</div><div class="d" id="llm-state">${busy('Checking…')}</div><div class="d" id="llm-step"></div></div><div class="c" id="llm-actions"></div></div>
      <div class="setting"><div><div class="t">Model</div><div class="d">${LLM_CHOICES.map(([id, l, d]) => `<b>${l}</b> <span>${d}</span>`).join('<br>')}</div></div>
        <div class="c"><input class="input" id="llm-model" value="${esc(st.llm_model || 'qwen3:8b')}" list="llm-models" style="width:200px"><datalist id="llm-models"><option value="qwen3:8b"><option value="qwen3:14b"><option value="qwen3:4b"></datalist></div></div>
    </div>
    <div class="card">
      <h2>Microsoft Translator</h2><div class="muted" style="font-size:13.5px">${TR_INFO.ms.what}</div>${trInfoHtml('ms')}
      <ol class="tr-steps"><li>Sign in to the Azure portal (or create a free Azure account).</li><li>Create a resource: search for Translator, and pick the Free F0 pricing tier.</li><li>Open the new resource › Keys and Endpoint, and copy KEY 1 and the Location/Region here.</li></ol>
      <div class="row" style="gap:var(--sp-2);margin:var(--sp-1) 0 var(--sp-2)"><button class="btn small tonal" data-open="https://portal.azure.com/">${icon('globe', 15)} Azure portal</button><button class="btn small" data-open="https://azure.microsoft.com/pricing/details/translator/">Prices</button></div>
      <div class="setting"><div><div class="t">Key and region</div><div class="d" id="ms-state"></div></div>
        <div class="c"><input class="input" id="ms-key" type="password" value="${esc(st.ms_key)}" placeholder="Key" style="width:240px"><input class="input" id="ms-region" value="${esc(st.ms_region)}" placeholder="Region, e.g. westeurope" style="width:180px"><button class="btn" id="ms-test">Test</button></div></div>
    </div>
    <div class="card">
      <h2>DeepL</h2><div class="muted" style="font-size:13.5px">${TR_INFO.deepl.what}</div>${trInfoHtml('deepl')}
      <ol class="tr-steps"><li>On DeepL's API page, sign up for the free API plan (not the DeepL Translator app plans).</li><li>Open your account › API Keys and copy the key here.</li></ol>
      <div class="row" style="gap:var(--sp-2);margin:var(--sp-1) 0 var(--sp-2)"><button class="btn small tonal" data-open="https://www.deepl.com/pro-api">${icon('globe', 15)} DeepL API</button><button class="btn small" data-open="https://support.deepl.com/hc/en-us/articles/360021200939">Plans and limits</button></div>
      <div class="setting"><div><div class="t">API key</div><div class="d" id="dl-usage"></div></div>
        <div class="c"><input class="input" id="dl-key" type="password" value="${esc(st.deepl_key)}" placeholder="xxxxxxxx-…:fx" style="width:300px"><button class="btn" id="dl-test">Test</button></div></div>
    </div>
    <div class="section-title" data-sec="standout">Stand-out words</div>
    <div class="card">
      ${S.boot.languages.map(l => `<div class="setting"><div><div class="t"><span lang="${l.code}">${l.native}</span> level</div></div><div class="c"><select class="input" data-level="${l.code}" style="width:330px">${S.boot.levels.map(([k, lab]) => `<option value="${k}" ${st.level[l.code] === k ? 'selected' : ''}>${esc(lab)}</option>`).join('')}</select></div></div>`).join('')}
      <div class="setting"><div><div class="t">Words to pick per song</div></div><div class="c" style="width:260px"><input type="range" min="4" max="30" value="${st.picks}" id="picks"><span class="mono" id="pv" style="width:30px">${st.picks}</span></div></div>
      <div class="setting"><div><div class="t">Suggest names</div><div class="d">People and places mentioned in songs</div></div><div class="c">${sw('include_names', st.include_names)}</div></div>
    </div>
    <div class="section-title" data-sec="review">Review</div>
    <div class="card">
      <div class="setting"><div><div class="t">New cards per day</div></div><div class="c" style="width:260px"><input type="range" min="0" max="100" step="5" value="${st.new_per_day}" id="npd"><span class="mono" id="npdv" style="width:30px">${st.new_per_day}</span></div></div>
      <div class="setting"><div><div class="t">Space out cards of the same word</div><div class="d">Once you've seen a word today, its other cards (other card types, other lyrics it was saved from) wait until tomorrow.</div></div><div class="c">${sw('bury_siblings', st.bury_siblings !== false)}</div></div>
      <div class="setting"><div><div class="t">How much to remember</div><div class="d">Higher means more reviews. 90% is a good balance.</div></div><div class="c" style="width:260px"><input type="range" min="80" max="97" value="${Math.round(st.retention * 100)}" id="ret"><span class="mono" id="retv" style="width:40px">${Math.round(st.retention * 100)}%</span></div></div>
      <div class="setting"><div><div class="t">Card types for new decks</div></div><div class="c"><div class="chips" id="defkinds">${Object.entries(S.boot.kinds).filter(([k]) => S.boot.word_kinds.includes(k)).map(([k, l]) => `<button class="chip ${st.kinds.includes(k) ? 'on' : ''}" data-k="${k}">${esc(l)}</button>`).join('')}</div></div></div>
    </div>
    <div class="section-title" data-sec="anki">Anki</div>
    <div class="card">
      <div class="setting"><div><div class="t">AnkiConnect address</div><div class="d">When Anki is open, it needs the AnkiConnect add-on. When it's closed, かしもち writes to it directly.</div></div><div class="c"><input class="input" id="aurl" value="${esc(st.anki_url)}" style="width:260px"><button class="btn" id="atest">Test</button></div></div>
      <div class="setting" id="aprof" hidden><div><div class="t">Anki profile</div><div class="d">The one written to while Anki is closed</div></div><div class="c"><select class="input notr" id="aprof-s" style="width:220px"></select></div></div>
      <div class="setting"><div><div class="t">Count a word as known in Anki after</div><div class="d">Used when syncing and when bringing words from Anki</div></div><div class="c"><select class="input" id="akd" style="width:160px">${[7, 14, 21, 30, 60].map(n => `<option ${+st.anki_known_days === n ? 'selected' : ''} value="${n}">${n} days</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Save exported decks to</div><div class="d mono">${esc(st.export_folder || 'Downloads')}</div></div><div class="c"><button class="btn" id="expf">${icon('folder', 18)} Change</button></div></div>
    </div>
    <div class="section-title" data-sec="dicts">Dictionaries</div>
    <div class="card">
      <div class="muted" style="font-size:13.5px;margin:var(--sp-1) var(--sp-1) var(--sp-3)">${tr('Yomitan .zip is optional: it adds a dictionary of your own. Yomitan is a browser extension for looking up words, and dictionaries made for it come as .zip files. If you don’t have one, you don’t need it.')}</div>
      ${Object.entries(S.boot.dicts).map(([c, d]) => `<div class="setting"><div style="min-width:0"><div class="t"><span lang="${c}">${LANG_LABEL[c]}</span> <span class="faint" style="font-weight:500">${LANG_NAME[c]}</span></div>
        <div class="d">Built in: ${d.installed ? `${esc(d.source)} · ${(d.entries || 0).toLocaleString()} entries` : 'missing'}</div>
        <div class="d">${d.extra ? `Looked up first: ${esc(d.extra.source)} · ${(d.extra.entries || 0).toLocaleString()} entries` : 'Add the Wiktionary dictionary for fuller meanings' + (c === 'ko' ? ' (recommended for Korean)' : '') + '.'}</div>
        <div class="d" id="dict-step-${c}"></div>${c === 'ja' ? `<div class="d">${S.boot.kanjium?.ready ? tr('Pitch accent and kanji details: ready (Kanjium, with KANJIDIC and KRADFILE; CC BY-SA 4.0).') : tr('Pitch accent and kanji details: not downloaded yet (about 5 MB).')}</div><div class="d" id="dict-step-ja-kanji"></div>` : ''}</div>
        <div class="c">${d.extra ? `<button class="btn small" data-dict-rm="${c}">Remove</button>` : `<button class="btn small tonal" data-dict-dl="${c}">${icon('download', 16)} Wiktionary</button>`}
          <button class="btn small" data-dict-imp="${c}" title="Import a Yomitan dictionary (.zip)">${icon('upload', 16)} Yomitan .zip</button>
          ${c !== 'ja' ? '' : S.boot.kanjium?.ready ? `<button class="btn small" id="kj-rm">${tr('Remove pitch accent')}</button>` : `<button class="btn small tonal" id="kj-dl">${icon('download', 16)} ${tr('Pitch accent and kanji')}</button>`}</div></div>`).join('')}
      ${REMOTE ? '' : `<div class="setting"><div><div class="t">${tr('Check the dictionaries')}</div><div class="d">${tr('Each dictionary added is listed with its source and licence in NOTICES.md beside it, and with a fingerprint that shows whether it changed since.')}</div><div class="d" id="dict-check-res"></div></div>
        <div class="c"><button class="btn small" id="dict-check">${tr('Check')}</button><button class="btn small" id="dict-notices" hidden>${icon('folder', 16)} NOTICES.md</button></div></div>`}
    </div>
    ${REMOTE ? '' : `<div class="section-title" data-sec="files">${tr('Your own files')}</div><div class="card" id="files-set"></div>`}
    <div class="section-title" data-sec="storage">Storage</div>
    <div class="card" id="storage-set"><div class="muted">Measuring…</div></div>
    ${REMOTE ? '' : '<div class="card" id="same-set" style="margin-top:var(--sp-3)"></div>'}
    ${REMOTE ? '' : `<div class="section-title" data-sec="phone">${tr('Your phone')}</div><div class="card" id="phone-set"></div>`}
    <div class="section-title" data-sec="backup">Backup</div>
    <div class="card">
      <div class="setting"><div><div class="t">Make a backup</div><div class="d">One file with your songs list, lyrics, decks and cards, playlists, settings, covers and takes, saved in the export folder.</div>
        <label class="row" style="gap:var(--sp-2);margin-top:var(--sp-2);cursor:pointer"><input type="checkbox" id="bk-media"> <span class="d" style="margin:0">Include the songs' sound and videos (much larger; otherwise they download again after a restore)</span></label><div class="d" id="bk-step"></div></div>
        <div class="c"><button class="btn tonal" id="bk-make">${icon('download', 18)} Make a backup</button></div></div>
${REMOTE ? '' : `      <div class="setting"><div><div class="t">Restore a backup</div><div class="d">Replaces your library with the one in the backup, the next time かしもち starts. The library you have now is kept aside, in a folder next to it.</div></div>
        <div class="c"><button class="btn" id="bk-restore">${icon('upload', 18)} Restore…</button><input type="file" id="bk-file" accept=".zip" hidden></div></div>`}
    </div>
    <div class="section-title" data-sec="about">About</div>
    <div class="card">
      ${S.boot.dev ? `<div class="setting notr"><div><div class="t">Developer tools</div><div class="d">Only on this computer (data/dev.txt). Ctrl+Shift+D</div></div><div class="c"><button class="btn" id="dev-open">Open</button></div></div>` : ''}
      <div class="setting"><div class="row" style="gap:var(--sp-4);align-items:center"><img src="logo.svg" alt="" style="width:52px;height:52px"><div><div class="t">${esc(appName())} ${esc(verLabel(S.boot.version))}</div><div class="d">${tr('Lyrics that stick. Learn the words, sing the song.')}</div></div></div></div>
      <div class="setting"><div class="row" style="gap:var(--sp-3);align-items:center"><img src="mochi.svg" alt="" style="width:40px"><div><div class="t">Mochi</div><div class="d">${tr('What changed in the latest version.')}</div></div></div><div class="c"><button class="btn small" id="mochi-news">${tr("What's new")}</button></div></div>
      <div class="setting"><div><div class="t">${tr("Mochi's messages")}</div><div class="d">${tr('A few kind words in a corner when かしもち opens.')}</div></div><div class="c"><div class="seg" id="mochi-cheer">${[['always', 'Every time'], ['random', 'Sometimes'], ['off', 'Never']].map(([k, l]) => `<button data-v="${k}" class="${(S.boot.settings.mochi_cheer || 'always') === k ? 'on' : ''}">${tr(l)}</button>`).join('')}</div></div></div>
      <div class="setting"><div><div class="t">${tr('Updates')}</div><div class="d" id="upd-step">${S.boot.settings.update_check ? 'Checks for a new version once a day.' : 'Automatic update checks are off.'}</div></div><div class="c"><button class="btn small" id="upd">Check for updates</button>${sw('update_check', st.update_check)}</div></div>
      <div class="setting"><div><div class="t">Downloader (yt-dlp)</div><div class="d" id="ytv">Sites change often; if songs stop downloading, update it.</div></div><div class="c"><button class="btn small" id="ytu">${icon('download', 16)} Update</button></div></div>
      <div class="setting"><div><div class="t">${tr("Use a browser's YouTube sign-in")}</div><div class="d">${tr("Only if YouTube asks to confirm you're not a bot (a VPN often causes it). The downloader reads that browser's sign-in for each download; the app keeps nothing. Firefox works best on Windows.")}</div></div><div class="c"><select class="input" id="ytb">${[['', 'Off'], ['firefox', 'Firefox'], ['chrome', 'Chrome'], ['edge', 'Edge'], ['brave', 'Brave'], ['opera', 'Opera'], ['vivaldi', 'Vivaldi'], ['safari', 'Safari']].map(([k, l]) => `<option value="${k}" ${(S.boot.settings.yt_browser || '') === k ? 'selected' : ''}>${tr(l)}</option>`).join('')}</select></div></div>
      <div class="setting"><div><div class="t">Something not working?</div><div class="d">Copy a report (versions and the end of the log — no keys or personal paths) to paste into a bug report.</div></div><div class="c"><button class="btn small" id="rep">Copy a report</button><button class="btn small" id="logs">Open the log</button></div></div>
      <div class="setting"><div><div class="t">Free and open source</div><div class="d">かしもち is free software under the GNU GPL v3. Its code, releases and bug reports are on GitHub.</div></div><div class="c"><button class="btn small" id="gh">GitHub</button></div></div>
      <div class="setting"><div><div class="t">Credits and licenses</div><div class="d">The programs, packages and dictionaries かしもち is built on.</div></div><div class="c"><button class="btn small" id="credits">Show</button></div></div>
      <div class="setting"><div><div class="t">Keyboard shortcuts</div><div class="d">${tr('Press ? on any page to see its keys.')}</div></div><div class="c"><button class="btn small" id="keys">Show</button></div></div>
      <div class="setting"><div><div class="t">Welcome tour</div><div class="d">The first-run setup: languages, speech model, translations.</div></div><div class="c"><button class="btn small" id="tour">Run it again</button></div></div>
      ${REMOTE ? '' : `<div class="setting"><div><div class="t">${tr('Tutorial')}</div><div class="d">${tr('Adding a song from a link and setting it up, step by step.')}</div></div><div class="c"><button class="btn small" id="tuto-run">${tr('Show me')}</button></div></div>`}
      <div class="faint" style="font-size:var(--fs-s);margin-top:var(--sp-3)">Dictionaries: JMdict (EDRDG, CC BY-SA 4.0), CC-CEDICT (MDBG, CC BY-SA 4.0), Kengdic (MPL 2.0); Wiktionary data via kaikki.org and kaikki-to-yomitan (CC BY-SA). Pitch accent and kanji details: Kanjium by Uros O., with KANJIDIC and KRADFILE (EDRDG), CC BY-SA 4.0.</div>
      <div class="faint" style="font-size:var(--fs-s);margin-top:var(--sp-3)">Word frequencies from wordfreq (CC BY-SA 4.0). Transcription with Whisper (OpenAI) through faster-whisper. Downloads with yt-dlp.</div></div>
  </div>`;
  const save = async v => { S.boot.settings = await api('settings_update', { values: v }); applyTheme(); };
  drawMeanings();
  $('#base-lang').onchange = async e => { await save({ base_lang: e.target.value === (S.boot.settings.ui_lang || I18N.lang) ? '' : e.target.value }); baseChanged(); };
  $$('#learn-langs .chip').forEach(b => b.onclick = async () => {
    const on = learnLangs().includes(b.dataset.l), next = on ? learnLangs().filter(c => c !== b.dataset.l) : [...learnLangs(), b.dataset.l];
    if (!next.length) return toast(tr('Keep at least one language.'));
    await save({ learn_langs: next.length === allLangs().length ? [] : allLangs().filter(c => next.includes(c)) });
    $$('#learn-langs .chip').forEach(x => x.classList.toggle('on', learnLangs().includes(x.dataset.l)));
    S.libFilter = null;
  });
  $$('#theme button').forEach(b => b.onclick = () => { $$('#theme button').forEach(x => x.classList.toggle('on', x === b)); save({ theme: b.dataset.v }); });
  $$('#palette .pal').forEach(b => b.onclick = async () => { await save({ palette: b.dataset.v, accent_custom: '' }); pageSettings(); });
  $('#acc-custom').onchange = async e => { await save({ accent_custom: e.target.value }); pageSettings(); };
  $('#acc-reset')?.addEventListener('click', async () => { await save({ accent_custom: '' }); pageSettings(); });
  $('#round').oninput = e => { document.documentElement.style.setProperty('--round', e.target.value); $('#roundv').textContent = Math.round(e.target.value * 100) + '%'; };
  $('#round').onchange = e => save({ roundness: +e.target.value });
  $$('[data-s]').forEach(i => i.onchange = () => save({ [i.dataset.s]: i.checked }));
  $('#ui-lang').onchange = async e => { await save({ ui_lang: e.target.value }); location.reload(); };
  drawSites();
  // the downloader: up to date, or a newer version to update to
  const ytShow = r => {
    if (!$('#ytv')) return;
    const b = $('#ytu');
    if (r.newer) { $('#ytv').textContent = tr('Version {v}. A newer version ({n}) is out: update it if songs stop downloading.').replace('{v}', r.version).replace('{n}', r.latest); b.style.display = ''; }
    else if (r.latest) { $('#ytv').innerHTML = `${esc(tr('Version {v}.').replace('{v}', r.version))} <span class="tag good">${icon('check', 13)} ${esc(tr('Up to date'))}</span>`; b.style.display = 'none'; }
    else { $('#ytv').textContent = tr('Version {v}. Sites change often; if songs stop downloading, update it.').replace('{v}', r.version || '?'); b.style.display = ''; }
  };
  api('ytdlp_check').then(ytShow).catch(() => { });
  $('#ytb').onchange = e => { S.boot.settings.yt_browser = e.target.value; api('settings_update', { values: { yt_browser: e.target.value } }).catch(() => { }); };
  $('#ytu').onclick = async () => { const b = $('#ytu'); b.disabled = true; b.textContent = tr('Updating…'); const r = await call('update_ytdlp'); b.disabled = false; b.innerHTML = `${icon('download', 16)} ${tr('Update')}`; if (r) { toast(r.message); api('ytdlp_check').then(ytShow).catch(() => { }); } };
  $('#upd').onclick = () => checkUpdate(true);
  $('#rep').onclick = async () => { const r = await api('problem_report'); try { await navigator.clipboard.writeText(r.text); toast('Report copied. Paste it into your bug report.'); } catch { sheet(`<h2>Problem report</h2><textarea class="input" style="min-height:360px" readonly>${esc(r.text)}</textarea><div class="actions"><button class="btn" data-close>Close</button></div>`, { wide: true }); } };
  $('#logs').onclick = () => api('open_logs');
  $('#tour').onclick = () => setupWizard();
  if ($('#tuto-run')) $('#tuto-run').onclick = () => tutorialStart();
  $('#keys').onclick = () => shortcutsSheet();
  $('#mochi-news').onclick = () => mochiNews(true);
  $$('#mochi-cheer button').forEach(b => b.onclick = () => {
    $$('#mochi-cheer button').forEach(x => x.classList.toggle('on', x === b));
    mochiSave({ mochi_cheer: b.dataset.v }); if (b.dataset.v !== 'off') mochiCheer(true); else mochiAway();
  });
  $('#gh').onclick = () => api('open_url', { url: S.boot.app.homepage });
  $('#credits').onclick = async () => { const r = await api('notices'); sheet(`<div class="md notr">${mdLite(r.text) || 'THIRD_PARTY_NOTICES.md is missing.'}</div><div class="actions"><button class="btn" data-close>Close</button></div>`, { wide: true }); };
  $('#site-add').onclick = () => siteSheet();
  $('#site-reset').onclick = async () => { S.boot.settings = await api('settings_update', { values: { lyric_sites: null } }); drawSites(); };
  lookSettings($('#look-set'));
  $$('[data-lspeed]').forEach(i => i.onchange = async () => { S.boot.settings = await api('settings_update', { values: { lang_speed: { ...(S.boot.settings.lang_speed || {}), [i.dataset.lspeed]: +i.value } } }); });
  const slider = (id, out, key, f = x => +x, label = x => x) => { $(id).oninput = e => $(out).textContent = label(e.target.value); $(id).onchange = e => save({ [key]: f(e.target.value) }); };
  slider('#fs', '#fsv', 'font_size', x => +x, x => x + '%');
  slider('#picks', '#pv', 'picks');
  slider('#npd', '#npdv', 'new_per_day');
  slider('#ret', '#retv', 'retention', x => x / 100, x => x + '%');
  $('#model').onchange = e => save({ model: e.target.value });
  const showUsage = async () => { if (!S.boot.settings.deepl_key) return; const u = await api('deepl_usage'); $('#dl-usage').textContent = u.ok ? `Used so far: ${u.used.toLocaleString()} of ${u.limit.toLocaleString()} characters.` : u.error; };
  $$('[data-open]').forEach(b => b.onclick = () => api('open_url', { url: b.dataset.open }));
  $('#dl-key').onchange = async e => { await save({ deepl_key: e.target.value.trim() }); showUsage(); };
  $('#dl-test').onclick = async () => { await save({ deepl_key: $('#dl-key').value.trim() }); const u = await api('deepl_usage'); toast(u.ok ? 'DeepL is connected.' : u.error, u.ok ? '' : 'bad'); showUsage(); };
  $$('#dl-target button').forEach(b => b.onclick = () => { $$('#dl-target button').forEach(x => x.classList.toggle('on', x === b)); save({ deepl_target: b.dataset.v }); });
  showUsage();
  $$('#tr-def button').forEach(b => b.onclick = () => { $$('#tr-def button').forEach(x => x.classList.toggle('on', x === b)); save({ tr_default: b.dataset.v }); });
  $('#ms-test').onclick = async () => { await save({ ms_key: $('#ms-key').value.trim(), ms_region: $('#ms-region').value.trim() }); const r = await api('ms_test'); $('#ms-state').textContent = r.ok ? `Connected. 안녕하세요 → "${r.sample}"` : r.error; toast(r.ok ? 'Microsoft Translator is connected.' : r.error, r.ok ? '' : 'bad'); };
  $('#ms-key').onchange = e => save({ ms_key: e.target.value.trim() });
  $('#ms-region').onchange = e => save({ ms_region: e.target.value.trim() });
  $('#llm-model').onchange = async e => { await save({ llm_model: e.target.value.trim() || 'qwen3:8b' }); drawLlm(); };
  drawLlm(); drawMt();
  $('#song-names').onchange = e => save({ song_names: e.target.value });
  $$('#song-view button').forEach(b => b.onclick = () => { $$('#song-view button').forEach(x => x.classList.toggle('on', x === b)); save({ song_view: b.dataset.v }); });
  $$('#vq button').forEach(b => b.onclick = () => { $$('#vq button').forEach(x => x.classList.toggle('on', x === b)); save({ video_quality: +b.dataset.v }); });
  $$('#parallel button').forEach(b => b.onclick = () => { $$('#parallel button').forEach(x => x.classList.toggle('on', x === b)); save({ parallel: +b.dataset.v }); });
  $$('[data-level]').forEach(s => s.onchange = () => save({ level: { ...S.boot.settings.level, [s.dataset.level]: s.value } }));
  $$('#defkinds .chip').forEach(c => c.onclick = () => { c.classList.toggle('on'); save({ kinds: $$('#defkinds .chip.on').map(x => x.dataset.k) }); });
  drawVocals();
  $('#gpu-install') && ($('#gpu-install').onclick = async () => { await call('install_gpu'); $('#gpu-install').disabled = true; $('#gpu-step').textContent = 'Starting…'; });
  $$('#no-lyr button').forEach(b => b.onclick = () => { $$('#no-lyr button').forEach(x => x.classList.toggle('on', x === b)); save({ no_lyrics: b.dataset.v }); });
  $$('#gpu button').forEach(b => b.onclick = () => { $$('#gpu button').forEach(x => x.classList.toggle('on', x === b)); save({ gpu: b.dataset.v }); });
  $('#aurl').onchange = e => save({ anki_url: e.target.value.trim() });
  $('#akd').onchange = e => save({ anki_known_days: +e.target.value });
  const ankiSaid = r => r.via === 'direct' ? tr('Anki is closed: かしもち writes to its profile "{x}" directly.').replace('{x}', r.profile) : `Connected (AnkiConnect ${r.version}).`;
  $('#atest').onclick = async () => { await save({ anki_url: $('#aurl').value.trim() }); const r = await api('anki_status'); toast(r.ok ? ankiSaid(r) : r.error, r.ok ? '' : 'bad'); };
  api('anki_status').then(r => {  // several Anki profiles: which one to write to while Anki is closed
    if ((r.profiles || []).length < 2 || !$('#aprof')) return;
    const cur = S.boot.settings.anki_profile || '';
    $('#aprof-s').innerHTML = `<option value="">${esc(tr('The one used last'))}</option>` + r.profiles.map(n => `<option value="${esc(n)}" ${n === cur ? 'selected' : ''}>${esc(n)}</option>`).join('');
    $('#aprof').hidden = false;
    $('#aprof-s').onchange = e => save({ anki_profile: e.target.value });
  }).catch(() => { });
  $$('[data-dict-dl]').forEach(b => b.onclick = async () => { b.disabled = true; $('#dict-step-' + b.dataset.dictDl).textContent = 'Starting…'; try { await call('dict_download', { lang: b.dataset.dictDl }); } catch (e) { b.disabled = false; } });
  api('dict_queue').then(q => q.forEach((c, i) => {  // the page drawn again meanwhile: what's downloading, and what waits
    const b = c === 'ja-kanji' ? $('#kj-dl') : $(`[data-dict-dl="${c}"]`), el = $('#dict-step-' + c);
    if (!b) return;
    b.disabled = true;
    if (el && !el.textContent) el.textContent = tr(i ? 'Waiting: it downloads after the dictionary before it.' : 'Downloading…');
  })).catch(() => { });
  $$('[data-dict-rm]').forEach(b => b.onclick = async () => { await call('dict_remove', { lang: b.dataset.dictRm }); await reloadBoot(); pageSettings(); });
  if ($('#dict-check')) $('#dict-check').onclick = () => dictCheck();
  if ($('#kj-dl')) $('#kj-dl').onclick = async () => { $('#kj-dl').disabled = true; $('#dict-step-ja-kanji').textContent = tr('Starting…'); try { await call('kanji_download'); } catch (e) { if ($('#kj-dl')) $('#kj-dl').disabled = false; } };
  if ($('#kj-rm')) $('#kj-rm').onclick = async () => { await call('kanji_remove'); await reloadBoot(); pageSettings(); };
  $$('[data-dict-imp]').forEach(b => b.onclick = () => {
    const inp = document.createElement('input'); inp.type = 'file'; inp.accept = '.zip';
    inp.onchange = async () => { const f = inp.files[0]; if (!f) return; $('#dict-step-' + b.dataset.dictImp).textContent = 'Building the dictionary…';
      const tok = await upload(f); try { const r = await call('dict_import', { token: tok, lang: b.dataset.dictImp }); toast(`Dictionary added: ${r.entries.toLocaleString()} entries.`); await reloadBoot(); pageSettings(); } catch (e) { $('#dict-step-' + b.dataset.dictImp).textContent = ''; } };
    inp.click(); });
  $('#expf').onclick = async () => { const f = await api('pick_folder'); if (f) { await save({ export_folder: f }); pageSettings(); } };
  // back to where you were in the section you came from
  $('#dev-open') && ($('#dev-open').onclick = () => go('dev'));
  $('#set-back').onclick = () => { const l = (S.lastPage || {})[S.sec]; go(l ? l.page : (S.sec === 'karaoke' ? 'karaoke' : 'home'), l ? l.params : {}); };
  drawMicSettings();
  drawStorage();
  drawSameSet();
  drawOwnFiles();
  drawPhone();
  $('#bk-make').onclick = async () => { $('#bk-make').disabled = true; $('#bk-step').textContent = tr('Making the backup…'); try { await api('export_backup', { media: $('#bk-media').checked }); } catch (e) { toast(e.message, 'bad'); $('#bk-make').disabled = false; } };
  if (!REMOTE) $('#bk-restore').onclick = () => $('#bk-file').click();  // (restoring is the computer's own: not on a phone)
  if (!REMOTE) $('#bk-file').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    toast('Checking the backup…');
    try {
      const r = await api('restore_backup', { token: await upload(f) });
      const sh = sheet(`<h2>Ready to restore</h2><p class="muted">${tr('Backup from {x}.').replace('{x}', new Date(r.created * 1000).toLocaleString(uiLocale()))} ${tr('It replaces your library when かしもち starts again. The library you have now is kept aside.')}</p>
        <div class="actions"><button class="btn" id="rs-cancel">Cancel the restore</button><button class="btn primary" id="rs-quit">${S.boot.android ? 'Close かしもち now' : tr('Restart {app} now').replace('{app}', appName())}</button></div>`);
      $('#rs-cancel', sh.el).onclick = async () => { await api('cancel_restore'); sh.close(); toast('Restore cancelled.'); };
      $('#rs-quit', sh.el).onclick = restartApp;
    } catch (err) { toast(err.message, 'bad'); }
    e.target.value = '';
  };
  settingsTabs();
}
// Settings › Dictionaries › Check: each added dictionary against its folder's manifest.json (F36)
async function dictCheck() {
  const out = $('#dict-check-res'), btn = $('#dict-check'); if (!out) return;
  btn.disabled = true; out.textContent = tr('Checking…');
  try {
    const r = await api('dict_check', { full: true });
    const bad = r.files.filter(f => f.state === 'changed' || f.state === 'missing');
    if (!r.files.length) out.textContent = tr('No dictionaries added yet: the built-in ones come with the app.');
    else if (!bad.length) out.textContent = tr('All {n} added dictionaries are as they were installed.').replace('{n}', r.files.length);
    else out.innerHTML = bad.map(f => `<div style="color:var(--bad)">${esc(f.title || f.file)}: ${esc(tr(f.state === 'missing' ? 'listed, but the file is gone' : 'changed since it was installed (damaged, or replaced outside the app): remove it and add it again'))}</div>`).join('');
    const n = $('#dict-notices');
    if (n && r.notices) { n.hidden = false; n.onclick = () => api('show_in_folder', { path: r.notices }); }
  } catch (e) { out.textContent = e.message; }
  btn.disabled = false;
}
