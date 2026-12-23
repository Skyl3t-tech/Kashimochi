// First run: the welcome tour. Part of the window's scripts (index.html loads them in order; they share one global scope).
async function setupWizard() {
  const st = S.boot.settings;
  // after the app language changes, the page reloads in the new language and the tour comes back at the same step
  let step = +(sessionStorage.getItem('lyricards-wz') || 0);
  sessionStorage.removeItem('lyricards-wz');
  const steps = ['welcome', 'levels', 'model', 'translate', 'ollama', 'done'];
  let olTimer = null, olReady = false;
  const save = v => api('settings_update', { values: v }).then(x => S.boot.settings = x);
  // a new install: nothing counts as new, so What's new waits for the next update (the tour comes after the setup)
  const sh = sheet('<div id="wz"></div>', { wide: true, onClose: () => {
    save({ setup_done: true, ...(S.boot.settings.news_seen ? {} : { news_seen: S.boot.version }) });
    if (!S.skipAsk) setTimeout(askSection, 350);
  } });
  const nav = (back = true, next = 'Next') => `<div class="actions">${back && step ? '<button class="btn" id="wb">Back</button>' : '<button class="btn" id="wskip">Skip setup</button>'}<button class="btn primary" id="wn">${next}</button></div>
    <div class="row" style="justify-content:center;gap:6px;margin-top:6px">${steps.map((_, i) => `<i style="width:8px;height:8px;border-radius:4px;background:${i === step ? 'var(--accent)' : 'var(--line)'}"></i>`).join('')}</div>`;
  const draw = async () => {
    const box = $('#wz', sh.el), k = steps[step];
    clearInterval(olTimer);
    if (k === 'welcome') box.innerHTML = `<img class="wz-logo" src="logo.svg" alt=""><h2 style="text-align:center">Welcome to かしもち</h2>
      <div class="tagline">${tr('Lyrics that stick. Learn the words, sing the song.')}</div>
      <p class="muted">Learn Korean, Japanese, Chinese and English from songs and videos you love: paste a link, read the lyrics as they play, and keep the words you want in review decks.</p>
      <div class="field" style="margin-top:18px"><label>App language</label><select class="input notr" id="wl" style="width:260px"><option value="" ${!st.ui_lang ? 'selected' : ''}>${esc(sameAsDevice())}</option>${UI_LANGS.map(([c, n]) => `<option value="${c}" ${st.ui_lang === c ? 'selected' : ''}>${n}</option>`).join('')}</select>
        <div class="hint" style="margin-top:12px">${tr('The app is made in English. The other languages are machine translated for now, so they may sound unnatural. We recommend English for the best experience.')}</div></div>${nav()}`;
    if (k === 'levels') {
      box.innerHTML = `<h2>${tr('Your languages')}</h2><p class="muted">${tr('Pick the languages you\'re learning and your level in each: stand-out words are picked for that level. You can change all of this any time in Settings.')}</p>
      <div class="setting" style="margin-top:14px"><div><div class="t">${tr('Learning from')}</div><div class="d">${tr('Meanings, translations and cards are written in this language.')}</div></div>
        <div class="c"><select class="input notr" id="wbase" style="width:220px">${UI_LANGS.map(([c, n]) => `<option value="${c}" ${baseLang() === c ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      <div class="stack" style="margin-top:6px">${S.boot.languages.map(l => `<div class="setting"><div class="row" style="gap:10px"><input type="checkbox" data-wl="${l.code}" ${learnsSome() && !learnLangs().includes(l.code) ? '' : 'checked'}><div class="t">${LANG_LABEL[l.code]} <span class="faint">${LANG_NAME[l.code]}</span></div></div>
        <div class="c"><div class="seg" data-lv="${l.code}">${S.boot.levels.map(([v, label]) => `<button data-v="${v}" class="${(st.level?.[l.code] || 'beginner') === v ? 'on' : ''}">${label.split(' — ')[0]}</button>`).join('')}</div></div></div>`).join('')}</div>${nav()}`;
      const learnSync = () => {
        const on = $$('[data-wl]', box).filter(c => c.checked).map(c => c.dataset.wl);
        $$('[data-wl]', box).forEach(c => { c.closest('.setting').querySelector('.seg').style.visibility = c.checked ? '' : 'hidden'; });
        if (on.length) save({ learn_langs: on.length === allLangs().length ? [] : on });
      };
      $$('[data-wl]', box).forEach(c => c.onchange = () => { if (!$$('[data-wl]', box).some(x => x.checked)) c.checked = true; learnSync(); });
      $('#wbase', box).onchange = e => save({ base_lang: e.target.value === (st.ui_lang || I18N.lang) ? '' : e.target.value });
      learnSync();
    }
    if (k === 'model') {
      const ms = await api('model_status');
      box.innerHTML = `<h2>Speech model</h2><p class="muted">${S.boot.android ? 'It writes down the lyrics of each song, on your phone. It downloads once; until then the first song takes longer.' : 'It writes down the lyrics of each song, on your computer. It downloads once; until then the first song takes longer.'}</p>
        <div class="stack" style="margin-top:14px">${S.boot.models.map(m => `<label class="setting" style="cursor:pointer"><div><div class="t">${modelLabel(m)}</div></div><div class="c">${ms.have.includes(m.id) ? '<span class="tag good">Downloaded</span>' : ''}<input type="radio" name="wm" value="${m.id}" ${st.model === m.id ? 'checked' : ''}></div></label>`).join('')}</div>
        <div class="row" style="margin-top:12px"><button class="btn tonal" id="wdl">${icon('download', 18)} Download it now</button><span class="faint" id="wdls">${ms.busy ? 'Downloading…' : ''}</span></div>
        ${S.boot.gpu.nvidia && !S.boot.gpu.ready ? '<div class="hint" style="margin-top:12px">You have an NVIDIA graphics card: Settings → Transcription can set it up to transcribe several times faster.</div>' : ''}
        <label class="setting" style="cursor:pointer;margin-top:14px"><div><div class="t">Clean vocals</div><div class="d">${S.boot.android ? 'Separates the voice from the music before transcribing, in the background, for better lyrics and karaoke timing. On a phone it works, but takes a while for each song.' : 'Separates the voice from the music before transcribing, in the background, for better lyrics and karaoke timing. Needs a powerful graphics card to be fast; on the processor it works, but much more slowly. You can change this later in Settings.'}</div><div class="d" id="wvoc-step"></div></div>
          <div class="c"><input type="checkbox" id="wvoc" ${st.clean_vocals ? 'checked' : ''}></div></label>${nav()}`;
      $('#wvoc', box).onchange = async e => { await save({ clean_vocals: e.target.checked }); if (e.target.checked) { const v = await api('vocals_status'); if (!v.have) { api('download_vocal_model'); $('#wvoc-step', box).textContent = tr('Starting…'); } } };
      $$('[name=wm]', box).forEach(r => r.onchange = () => save({ model: r.value }));
      $('#wdl', box).onclick = () => { api('download_model', { name: $('[name=wm]:checked', box).value }); $('#wdls', box).textContent = 'Starting…'; };
    }
    if (k === 'translate') {
      const llm = await api('llm_status').catch(() => ({})), mt = await api('mt_status').catch(() => ({}));
      box.innerHTML = `<h2>Translations</h2><p class="muted">Pick how lines are translated. You can change it any time in Settings, and each song can switch.</p>
        <div class="stack" style="margin-top:12px;gap:8px">${[...(mt.supported ? ['builtin'] : []), ...(androidOn() ? [] : ['llm']), 'deepl', 'ms'].map(k => `<label class="setting tr-pick" style="cursor:pointer"><div style="flex:1;min-width:0"><div class="t">${TR_INFO[k].name}${k === 'llm' && llm.running ? ' <span class="tag good">Running on this computer</span>' : ''}</div><div class="d">${TR_INFO[k].what}</div>${trInfoHtml(k)}</div><div class="c"><input type="radio" name="wt" value="${k}" ${st.tr_default === k ? 'checked' : ''}></div></label>`).join('')}</div>
        <div class="faint" style="margin-top:10px;font-size:13px"><div>${TR_NOTE}</div><div style="margin-top:4px">Songs whose videos have English subtitles use those, whatever you pick here.</div></div>${nav()}`;
      $$('[name=wt]', box).forEach(r => r.onchange = () => save({ tr_default: r.value }));
    }
    if (k === 'ollama') {
      const llm = await api('llm_status').catch(() => ({}));
      const model = S.boot.settings.llm_model || 'qwen3:8b';
      olReady = !!(llm.running && llm.has_model);
      const own = llm.running && !llm.builtin;  // an Ollama installed separately: only the model to get
      const size = isMac() ? '' : tr(', about 1.7 GB');
      box.innerHTML = `<h2>${tr('Set up the local AI')}</h2><p class="muted">${tr('かしもち translates lyrics with an AI that runs on your computer, privately and without an account. One button: it downloads the AI engine (Ollama{size}) and a translation model into its own folder, then keeps them up and running by itself.').replace('{size}', size)}</p>
        <div class="wz-steps"><div class="wz-step ${olReady ? 'done' : 'cur'}"><span class="num">${olReady ? icon('check', 16) : '1'}</span><div style="flex:1;min-width:0">
          <div class="t">${tr(olReady ? 'The local AI is ready' : 'Choose a translation model')}</div>
          ${olReady ? `<div class="d">${esc(model)} ${tr('is ready. Translations work offline.')}</div>` : `
          <div class="stack" style="margin-top:8px;gap:6px">${LLM_CHOICES.map(([id, label, d]) => `<label class="wz-opt"><input type="radio" name="olm" value="${id}" ${model === id ? 'checked' : ''} ${llm.busy ? 'disabled' : ''}><div><b>${tr(label)}</b> <span class="faint">${tr(d)}</span></div></label>`).join('')}</div>
          <div class="row" style="margin-top:10px;gap:10px"><button class="btn primary" id="ol-go" ${llm.busy ? 'disabled' : ''}>${icon('download', 18)} ${tr(own ? 'Download the model' : 'Set up the local AI')}</button><span class="faint" id="ol-step">${llm.busy ? tr('Downloading…') : ''}</span></div>
          <div class="progress" id="ol-bar" style="margin-top:10px;${llm.busy ? '' : 'display:none'}"><div style="width:0"></div></div>
          <div class="faint" style="font-size:12.5px;margin-top:8px">${tr('It keeps downloading in the background: you can go on with the setup and use the app meanwhile.')}</div>`}</div></div></div>
        <div class="faint" style="font-size:13px;margin-top:12px">${tr('You can also do this later in Settings › Translations.')}</div>${nav(true, olReady ? 'Next' : llm.busy ? 'Next' : 'Skip for now')}`;
      $$('[name=olm]', box).forEach(r => r.onchange = () => save({ llm_model: r.value }));
      if ($('#ol-go', box)) $('#ol-go', box).onclick = async () => {
        await save({ llm_model: $('[name=olm]:checked', box)?.value || model });
        await call(own || !llm.can_builtin ? 'llm_pull' : 'llm_install');
        if ($('#ol-go', box)) { $('#ol-go', box).disabled = true; $('#ol-step', box).textContent = tr('Starting…'); $('#ol-bar', box).style.display = ''; }
      };
    }
    if (k === 'done') box.innerHTML = `<h2>All set</h2><p class="muted">Add a song with its link, or paste several links — or a whole playlist — with Batch links. The lyrics are written down, the stand-out words are underlined, and anything you click can become a card.</p>
      <div class="row" style="margin-top:18px"><button class="btn primary" id="wtuto">${tr('Show me how')}</button><button class="btn tonal" id="wadd">${icon('plus', 18)} ${addLabel()}</button><button class="btn tonal" id="wbatch">${icon('paste', 18)} Batch links</button></div>
      <div class="actions"><button class="btn" id="wb">Back</button><button class="btn" id="wn">Close</button></div>`;
    $('#wb', box) && ($('#wb', box).onclick = () => { step--; if (steps[step] === 'ollama' && S.boot.settings.tr_default !== 'llm') step--; draw(); });
    $('#wskip', box) && ($('#wskip', box).onclick = () => { save({ setup_done: true }); sh.close(); });
    $('#wn', box).onclick = async () => {
      if (k === 'levels') { const lv = { ...(st.level || {}) }; $$('[data-lv]', box).forEach(g => lv[g.dataset.lv] = $('.on', g)?.dataset.v || 'beginner'); await save({ level: lv }); }
      if (k === 'done') { await save({ setup_done: true }); return sh.close(); }
      step++; if (steps[step] === 'ollama' && S.boot.settings.tr_default !== 'llm') step++;
      draw();
    };
    if ($('#wl', box)) $('#wl', box).onchange = async e => { await save({ ui_lang: e.target.value, ui_lang_set: true }); sessionStorage.setItem('lyricards-wz', step); location.reload(); };
    $$('[data-lv] button', box).forEach(b => b.onclick = () => $$('button', b.parentNode).forEach(x => x.classList.toggle('on', x === b)));
    if (k === 'done') { $('#wadd', box).onclick = () => { S.skipAsk = true; save({ setup_done: true, section_asked: true }); sh.close(); go('library'); addSongSheet(); }; $('#wtuto', box).onclick = () => { S.skipAsk = true; save({ setup_done: true, section_asked: true }); sh.close(); tutorialStart(); }; $('#wbatch', box).onclick = () => { S.skipAsk = true; save({ setup_done: true, section_asked: true }); sh.close(); go('library'); batchSheet(); }; }
  };
  const olListen = Object.assign(m => {
    const el = $('#ol-step'); if (!el) return;
    const left = m.eta != null && m.eta >= 0 ? ' · ' + etaWords(m.eta) : '';
    el.textContent = m.step + left;
    if (m.progress != null && $('#ol-bar div')) $('#ol-bar div').style.width = m.progress * 100 + '%';
    if (m.done || m.error) draw();
  }, { wz: 1 });
  S.listeners.llm = (S.listeners.llm || []).filter(f => !f.wz).concat(olListen);
  S.listeners.model = [m => { const el = $('#wdls'); if (el) el.textContent = m.done || m.error ? m.step : `${Math.round((m.progress || 0) * 100)}% · ${m.step}`; if (m.done || m.error) toast(m.step, m.error ? 'bad' : ''); }];
  draw();
}
