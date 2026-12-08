// The window's sound goes where you hear yourself: the music, previews, the Studio and the beeps that line takes up
// all play through the "Hear yourself through" output (settings: mic_out_name, "name|host API"); Windows' default
// output when none is picked. Loaded before the pages: every AudioContext made after this follows it, and so does
// every <audio>/<video> element, now or added later.
const OUT = { key: null, p: Promise.resolve(''), ctxs: new Set() };

// the browser's id for that output, found by its name (Windows gives both the same name)
function outSinkId() {
  const key = (typeof S !== 'undefined' && S.boot?.settings?.mic_out_name) || '';  // (an iPhone's #player is made before S)
  if (key !== OUT.key) {  // once per choice (calls at once share it)
    const [name, api] = key.split('|');
    // the window can't play through ASIO: through the same box's Windows output instead ("Focusrite USB ASIO" ->
    // "Haut-parleurs (Focusrite USB Audio)"), found by the ASIO name's first word; Windows' default if none
    OUT.key = key; OUT.p = outFind(api && api.includes('ASIO') ? { brand: name.split(/\s+/)[0] } : name);
  }
  return OUT.p;
}
async function outFind(name) {
  const brand = typeof name === 'object' ? name.brand.toLowerCase() : null;
  if ((!name && !brand) || !navigator.mediaDevices?.enumerateDevices) return '';
  const outs = async () => (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audiooutput' && !['default', 'communications'].includes(d.deviceId));
  let list = await outs();
  if (list.length && !list.some(d => d.label)) {  // names are only given once the microphone was allowed (the app allows it)
    try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach(t => t.stop()); list = await outs(); } catch (e) { }
  }
  const d = brand ? list.find(x => x.label.toLowerCase().includes(brand))
    : list.find(x => x.label === name) || list.find(x => x.label && (x.label.includes(name) || name.includes(x.label)));
  if (!d) console.warn('output not found for the window:', name, list.map(x => x.label));
  return d ? d.deviceId : '';
}
async function outSinkCtx(ctx) {
  const id = await outSinkId();
  if (ctx.setSinkId && ctx.state !== 'closed' && (ctx.sinkId || '') !== id) {
    try { await ctx.setSinkId(id); } catch (e) { console.warn('output for sound:', e); }
  }
}
async function outSinkEl(el) {
  const id = await outSinkId();
  if (el.setSinkId && (el.sinkId || '') !== id) {
    try { await el.setSinkId(id); } catch (e) { console.warn('output for media:', e); }
  }
}
// after a change of output: everything playing moves to it
async function outSinkRefresh() {
  await outSinkId();
  document.querySelectorAll('audio, video').forEach(outSinkEl);
  for (const r of [...OUT.ctxs]) { const c = r.deref(); if (!c || c.state === 'closed') OUT.ctxs.delete(r); else outSinkCtx(c); }
}
(() => {
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;
  class SinkAudioContext extends AC {
    constructor(o) { super(o); OUT.ctxs.add(new WeakRef(this)); outSinkCtx(this); }
  }
  window.AudioContext = window.webkitAudioContext = SinkAudioContext;
  new MutationObserver(list => {
    for (const m of list) for (const n of m.addedNodes) {
      if (n.nodeType !== 1) continue;
      if (n.matches('audio, video')) outSinkEl(n);
      n.querySelectorAll?.('audio, video').forEach(outSinkEl);
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
