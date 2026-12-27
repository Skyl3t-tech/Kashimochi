// Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
// App basics, the window's side: plain error messages by code, and problem reports (copy, or send by email).
// A plain script with no dependencies, like Tobi UI: load it after app-basics.css, then AppBasics.configure({...}).
// From the free Kashimochi 0.5 (parts/error-help.js) and tobi-engine 0.72.0, written by V.
(function (global) {
  'use strict';
  const cfg = {
    app: 'the app',             // the app's name in sentences (e.g. かしもち)
    lang: 'en',                 // the window's language: es, fr, ja, ko, zh-Hans, zh-Hant (else English)
    base: '',                   // where this file's folder is served, for i18n/<lang>.json
    tr: null,                   // the app's own translator for its words (optional): text -> text
    sections: {},               // Settings sections a message can open: {Storage: 'storage', ...}
    openSettings: null,         // key -> opens that section
    open: null,                 // url -> opens a mailto: link (a window that can't follow one itself); else location.href
    btn: 'ab-btn', primary: 'ab-btn primary',  // the classes of the buttons (the app's own, when it has some)
    report: null,               // async () -> {text, url, whole}: the server's report (app_basics.report)
    codes: {},                  // the app's own codes: {CODE: {msg, title?, section?, report?}}
  };
  let texts = {};

  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  // the library's own words in the window's language; then the app's translator; else as written
  const t = s => texts[s] || (cfg.tr ? cfg.tr(s) : s);
  const fill = (s, v) => s.replace(/\{(\w+)\}/g, (m, k) => (k in v ? v[k] : m));

  async function configure(o = {}) {
    Object.assign(cfg, o);
    texts = {};
    if (cfg.lang && cfg.lang !== 'en') {
      try {
        const r = await fetch(`${cfg.base}i18n/${cfg.lang}.json`);
        if (r.ok) texts = await r.json();
      } catch (e) { /* English then */ }
    }
    return cfg;
  }

  // ---- errors: code -> {title?, msg, action?} or null (show the message as it came)
  const BASE = {
    'SOON': { title: 'Coming soon', keep: true },
    'UNAVAILABLE': { title: 'Currently unavailable', keep: true },
    'NO-ANSWER': { title: 'Currently unavailable', msg: "The app didn't answer. Try again; if it stays like this, close the app and open it again." },
    'FILE-MISSING': { msg: "A file isn't where it was (moved, renamed, or its drive unplugged). Put it back, then try again." },
    'DISK-FULL': { msg: 'The drive is full. Free some space, then try again.', section: 'Storage' },
    'MEMORY': { msg: 'The computer ran out of memory. Close other programs, then try again.' },
    'FILE-IN-USE': { msg: 'Another program has the file open. Close it, then try again.' },
    'NETWORK': { msg: "The internet couldn't be reached. Check the connection, then try again." },
    'HELPER-STOPPED': { title: 'Currently unavailable', msg: 'A helper program stopped halfway. Try again; if it happens again, send a problem report.', report: true },
    'UNEXPECTED': { title: 'Currently unavailable', keep: true, report: true },
    'BACKUP-DAMAGED': { msg: 'This backup is damaged. Nothing was restored.' },
    'BACKUP-NEWER': { msg: 'This backup was made by a newer version. Install the newest version to restore it. Nothing was restored.' },
    'NOT-A-BACKUP': { msg: "This file isn't a backup of {app}, or it's damaged." },
  };

  function errorHelp(code, msg) {
    const e = cfg.codes[code] || BASE[code];
    if (!e) return null;
    const out = { msg: e.keep || !e.msg ? t(msg || 'Something went wrong') : fill(t(e.msg), { app: cfg.app }) };
    if (e.title) out.title = t(e.title);
    if (e.report) out.action = { label: t('Send a problem report'), run: () => reportSheet() };
    else if (e.section && cfg.sections[e.section] && cfg.openSettings) {
      out.action = { label: `${t('Open Settings')} › ${t(e.section)}`, run: () => cfg.openSettings(cfg.sections[e.section]) };
    }
    return out;
  }

  // ---- problem reports: the person sees the text, then copies it or sends it by email (V, 25 Dec 2026)
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { return false; }
  }

  // opens a small window over the page; returns it. The app's own sheet() can be passed as cfg.sheet instead.
  function sheet(html) {
    if (cfg.sheet) return cfg.sheet(html);
    const back = document.createElement('div');
    back.className = 'ab-scrim';
    back.innerHTML = `<div class="ab-sheet" role="dialog" aria-modal="true">${html}</div>`;
    const close = () => { back.remove(); document.removeEventListener('keydown', key); };
    const key = e => { if (e.key === 'Escape') close(); };
    back.addEventListener('click', e => { if (e.target === back || e.target.closest('[data-close]')) close(); });
    document.addEventListener('keydown', key);
    document.body.appendChild(back);
    return { el: back.firstElementChild, close };
  }

  // The window is there at once, with a waiting line until the report comes; pressing the button again meanwhile does
  // nothing (a person whose report took 30 seconds pressed it ten times and more).
  let open = null;
  async function reportSheet() {
    if (!cfg.report || (open && open.el.isConnected)) return open;
    const s = open = sheet(`<h2>${esc(t('Problem report'))}</h2>
      <p class="ab-muted">${esc(t('Versions, your system and the end of the log. No keys and no personal folders. Nothing is sent until you press Send.'))}</p>
      <textarea class="ab-report" readonly aria-label="${esc(t('Problem report'))}" placeholder="${esc(t('Getting the report…'))}"></textarea>
      <p class="ab-muted ab-note" data-ab="note" role="status" hidden></p>
      <div class="ab-actions"><button type="button" class="${esc(cfg.btn)}" data-close>${esc(t('Close'))}</button>
        <button type="button" class="${esc(cfg.btn)}" data-ab="copy" disabled>${esc(t('Copy'))}</button>
        <button type="button" class="${esc(cfg.primary)}" data-ab="mail" disabled>${esc(t('Send by email'))}</button></div>`);
    const note = s.el.querySelector('[data-ab="note"]');
    const say = x => { note.textContent = x; note.hidden = false; };
    let r;
    try { r = await cfg.report(); } catch (e) { say(t("The report couldn't be made. Close this and try again.")); return s; }
    s.el.querySelector('.ab-report').value = r.text;
    s.el.querySelectorAll('[data-ab]:disabled').forEach(b => { b.disabled = false; });
    s.el.querySelector('[data-ab="copy"]').addEventListener('click', async () => say(await copy(r.text) ? t('Copied.') : t("Couldn't copy: select the text and copy it.")));
    s.el.querySelector('[data-ab="mail"]').addEventListener('click', async () => {
      if (!r.whole) await copy(r.text);  // too long for the email link: pasted by the person
      say(r.whole ? fill(t('Your mail app opens with the report. Add what happened, then send it to {to}.'), { to: r.to || '' })
                  : fill(t('The report is copied. Your mail app opens: paste it, add what happened, then send it to {to}.'), { to: r.to || '' }));
      if (cfg.open) cfg.open(r.url); else location.href = r.url;
    });
    return s;
  }

  global.AppBasics = { VERSION: '0.2.0', configure, errorHelp, reportSheet, t, esc };
})(typeof window !== 'undefined' ? window : globalThis);
