// The app's own words in other languages. The interface is written in English; this swaps each piece of
// interface text for its translation as it appears on screen, from web/i18n/<lang>.json:
//   "English text": "translation"              exact pieces of text
//   "{n} songs": "{n} chansons"                  with {n}, {x}… standing for numbers or names
// Lyrics, dictionary meanings and anything inside an element with a lang="…" attribute are never touched.
// To add a language: copy web/i18n/fr.json, translate the right-hand side, add it to UI_LANGS in app.js.
const I18N = { lang: 'en', dict: null, pats: [] };

async function loadI18n(lang) {
  I18N.lang = lang || 'en';
  I18N.dict = null; I18N.pats = [];
  if (I18N.lang === 'en') return;
  if (I18N.lang === 'collect') { I18N.dict = new Map(); window.__miss = new Set(); return; } // for finding untranslated text
  try {
    const r = await fetch(`i18n/${I18N.lang}.json`);
    if (!r.ok) return;
    const all = await r.json();
    I18N.dict = new Map();
    for (const [k, v] of Object.entries(all)) {
      if (!v || k.startsWith('_')) continue;
      if (/\{\w+\}/.test(k)) {
        const names = [];
        const rx = k.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\\?\{(\w+)\\?\}/g, (_, n) => { names.push(n); return /^[nmk]$/.test(n) ? '(\\d[\\d,.]*)' : n === 't' ? '([\\d:]+)' : '(.+?)'; });
        I18N.pats.push({ rx: new RegExp('^' + rx + '$'), names, out: v });
      } else I18N.dict.set(k, v);
    }
    document.documentElement.lang = { 'zh-Hans': 'zh-CN', 'zh-Hant': 'zh-TW' }[I18N.lang] || I18N.lang;
  } catch (e) { console.warn('translations', e); }
}

// one piece of text -> its translation (or itself)
function tr(s) {
  if (!I18N.dict || !s) return s;
  const core = s.trim();
  if (!core || !/[A-Za-z]/.test(core)) return s;
  const pre = s.slice(0, s.indexOf(core)), post = s.slice(s.indexOf(core) + core.length);
  const one = t => {
    const d = I18N.dict.get(t);
    if (d) return d;
    for (const p of I18N.pats) {
      const m = t.match(p.rx);
      if (m) return p.names.reduce((o, n, i) => o.replace('{' + n + '}', tr(m[i + 1])), p.out);
    }
    return null;
  };
  let out = one(core);
  if (out == null && core.includes(' · ')) { // "3 songs · 2 clips": each part on its own
    const parts = core.split(' · ').map(p => one(p) ?? p);
    out = parts.join(' · ');
  }
  if (out == null) {
    const m = core.match(/^(.*?)([.:…!?]+)$/); // same text with its end punctuation
    if (m && m[1]) { const o = one(m[1]); if (o != null) out = o + m[2]; }
  }
  if (out == null && window.__miss) window.__miss.add(core);
  return out == null ? s : pre + out + post;
}

const I18N_ATTRS = ['title', 'placeholder', 'aria-label', 'data-tip'];
function skipI18n(el) { return !el || el.closest('[lang]:not(html), .notr, textarea, script, style, code, .lyrics'); }
function translateTree(root) {
  if (!I18N.dict || !root) return;
  if (root.nodeType === 3) { if (!skipI18n(root.parentElement)) { const t = tr(root.nodeValue); if (t !== root.nodeValue) root.nodeValue = t; } return; }
  if (root.nodeType !== 1 || skipI18n(root)) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
    acceptNode: n => n.nodeType === 1 ? (skipI18n(n) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_SKIP) : NodeFilter.FILTER_ACCEPT });
  const els = [root, ...root.querySelectorAll('[title],[placeholder],[aria-label],[data-tip],option')];
  let n;
  while ((n = walker.nextNode())) { const t = tr(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; }
  for (const el of els) {
    if (skipI18n(el)) continue;
    for (const a of I18N_ATTRS) if (el.hasAttribute(a)) { const v = el.getAttribute(a), t = tr(v); if (t !== v) el.setAttribute(a, t); }
  }
}
new MutationObserver(list => {
  if (!I18N.dict) return;
  for (const m of list) {
    if (m.type === 'characterData') translateTree(m.target);
    else if (m.type === 'attributes') translateTree(m.target.nodeType === 1 && !m.target.children.length ? m.target : null);
    else m.addedNodes.forEach(translateTree);
  }
}).observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: I18N_ATTRS });
