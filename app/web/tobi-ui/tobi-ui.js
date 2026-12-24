// Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
// Tobi UI: ten shared transitions for the Tobiume apps. See README.md.
// A plain script with no dependencies: load it after tobi-ui.css, then use the global TobiUI.
// Mark elements with data-tu="toggle|hold|magnetic|tabs|handoff|progress|menu|search|tilt|heart" and call TobiUI.init(),
// or call one part directly: TobiUI.menu(button, { menu }).
(function (global) {
  'use strict';

  // the same numbers as motion.json (the tests compare them)
  const MOTION = {
    duration: { fast: 120, base: 220, slow: 380 },
    easing: { out: [0.22, 1, 0.36, 1], in: [0.5, 0, 0.75, 0], spring: [0.28, 1.35, 0.5, 1] },
    toggle: { pace: 2.03, duration: 770, scale: [[1, 1], [1.175, 0.89], [0.94, 1.05], [1, 1]], at: [0, 0.35, 0.7, 1] },
    hold: { duration: 1200, rewind: 6, tap: 250, armed: 5000 },
    magnetic: { radius: 48, strength: 0.15, max: 5, label: 0.4, stiffness: 108, damping: 12.6 },
    tabs: { duration: 380, turn: 0.45, lead: 0.85, lag: 0.25 },
    handoff: { duration: 1080, fade: 620, delay: 120, minimum: 300, stagger: 90, rise: 8 },
    progress: { pace: 2.03, hold: 1400 },
    menu: { open: 310, close: 170, scale: 0.85, gap: 6, margin: 8 },
    search: { pace: 2, debounce: 150 },
    tilt: { max: 14, perVelocity: 9, threshold: 4, stiffness: 260, damping: 20 },
    heart: { fill: 1100, drain: 520, wave: 0.65, slope: 0.07 },
  };
  const bezier = name => `cubic-bezier(${MOTION.easing[name].join(',')})`;
  const OUT = bezier('out'), IN = bezier('in');
  const SVG = 'http://www.w3.org/2000/svg';
  const systemReduce = global.matchMedia('(prefers-reduced-motion: reduce)');

  /* ---------- shared helpers ---------- */
  const reduced = () => {
    const own = document.documentElement.dataset.tuMotion;
    return own ? own === 'reduce' : systemReduce.matches;
  };
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const emit = (el, type, detail, cancelable = false) =>
    el.dispatchEvent(new CustomEvent('tu:' + type, { bubbles: true, cancelable, detail }));
  const make = (tag, cls) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    return el;
  };
  const makeSvg = (tag, attrs) => {
    const el = document.createElementNS(SVG, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    return el;
  };
  const number = (value, fallback) => (value === undefined || value === '' || isNaN(value) ? fallback : Number(value));
  // moves an element's own children into a new span
  const wrap = (el, cls) => {
    const span = make('span', cls);
    span.append(...el.childNodes);
    el.append(span);
    return span;
  };
  let live;
  // tells screen readers something that sighted people see happen
  const say = text => {
    if (!text) return;
    if (!live || !live.isConnected) {
      live = make('div', 'tu-sr');
      live.setAttribute('aria-live', 'polite');
      document.body.append(live);
    }
    live.textContent = '';
    setTimeout(() => { live.textContent = text; }, 30);
  };

  // One spring step (semi-implicit Euler). s = { x, v }, dt in seconds.
  const springStep = (s, target, stiffness, damping, dt) => {
    s.v += ((target - s.x) * stiffness - s.v * damping) * dt;
    s.x += s.v * dt;
  };
  // Runs step(dt) every frame until it returns false. start() while running does nothing.
  const loop = step => {
    let id = 0, last = 0;
    const frame = now => {
      const dt = Math.min((now - last) / 1000, 1 / 30);
      last = now;
      id = step(dt, now) === false ? 0 : requestAnimationFrame(frame);
    };
    return {
      start() { if (!id) { last = performance.now(); id = requestAnimationFrame(frame); } },
      stop() { cancelAnimationFrame(id); id = 0; },
    };
  };

  // Each part is set up once per element: asking again returns the same controller.
  const made = new WeakMap();
  const part = (name, build) => (el, options = {}) => {
    if (!el) throw new TypeError(`TobiUI.${name}: no element`);
    const have = made.get(el) || {};
    if (have[name]) return have[name];
    const ac = new AbortController();
    const on = (target, type, fn, opts) => target.addEventListener(type, fn, { ...opts, signal: ac.signal });
    const control = build(el, options, on);
    const undo = control.destroy;
    control.el = el;
    control.destroy = () => {
      ac.abort();
      if (undo) undo();
      delete have[name];
    };
    have[name] = control;
    made.set(el, have);
    return control;
  };

  /* ---------- 1. toggle squash ---------- */
  // <label class="tu-toggle" data-tu="toggle"><input type="checkbox" role="switch"><span class="tu-toggle-track">
  //   <span class="tu-toggle-thumb"></span></span> Label</label>
  const toggle = part('toggle', (el, options, on) => {
    const thumb = el.querySelector('.tu-toggle-thumb');
    on(el, 'change', () => {
      if (reduced()) return;
      const { duration, scale, at } = MOTION.toggle;
      thumb.animate(scale.map((s, i) => ({ scale: s.join(' '), offset: at[i] })), { duration, easing: 'ease-out' });
    });
    return {};
  });

  /* ---------- 2. hold to confirm ---------- */
  // <button class="tu-hold" data-tu="hold" data-hint="Keep holding to delete" data-again="Press again to delete">Delete</button>
  // Listen for tu:confirm, not click: clicks are swallowed.
  const hold = part('hold', (el, options, on) => {
    const hint = options.hint ?? el.dataset.hint ?? 'Keep holding to confirm';
    const again = options.again ?? el.dataset.again ?? 'Press again to confirm';
    const label = wrap(el, 'tu-hold-label');
    const fill = make('span', 'tu-hold-fill');
    fill.setAttribute('aria-hidden', 'true');
    el.append(fill);
    el.setAttribute('aria-description', hint);
    let anim = null, startedAt = 0, armed = 0, original = null;

    const disarm = () => {
      if (!armed) return;
      clearTimeout(armed);
      armed = 0;
      label.replaceChildren(...original);
    };
    const clear = () => {
      if (anim) { anim.onfinish = null; anim.cancel(); anim = null; }
      delete el.dataset.state;
    };
    const confirm = () => {
      disarm();
      clear();
      emit(el, 'confirm');
    };
    const start = () => {
      if (el.disabled || el.dataset.state === 'holding') return;
      startedAt = performance.now();
      el.dataset.state = 'holding';
      if (!anim) {
        fill.replaceChildren(...Array.from(label.childNodes, n => n.cloneNode(true)));
        const duration = number(options.duration ?? el.dataset.duration, MOTION.hold.duration);
        anim = fill.animate([{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0% 0 0)' }], { duration, fill: 'both' });
      }
      anim.playbackRate = 1;
      anim.onfinish = confirm;
      anim.play();
    };
    // let go early: the fill runs back, faster than it came
    const stop = () => {
      if (el.dataset.state !== 'holding') return;
      delete el.dataset.state;
      if (performance.now() - startedAt < MOTION.hold.tap) {
        say(hint);
        emit(el, 'hint', { text: hint });
      }
      anim.onfinish = clear;
      anim.playbackRate = -MOTION.hold.rewind;
      if (anim.currentTime > 0) anim.play(); else clear();
    };
    const isKey = e => e.key === ' ' || e.key === 'Enter';
    on(el, 'pointerdown', e => {
      if (e.button !== 0 || !e.isPrimary) return;
      el.setPointerCapture(e.pointerId);
      start();
    });
    on(el, 'pointermove', e => {
      if (el.dataset.state !== 'holding' || !el.hasPointerCapture(e.pointerId)) return;
      const r = el.getBoundingClientRect(), slack = 12;
      if (e.clientX < r.left - slack || e.clientX > r.right + slack || e.clientY < r.top - slack || e.clientY > r.bottom + slack) stop();
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) on(el, type, stop);
    on(el, 'keydown', e => {
      if (e.key === 'Escape') { stop(); disarm(); }
      if (!isKey(e)) return;
      e.preventDefault();
      if (!e.repeat) start();
    });
    on(el, 'keyup', e => { if (isKey(e)) { e.preventDefault(); stop(); } });
    on(el, 'contextmenu', e => e.preventDefault());
    // A click with no press behind it comes from a screen reader or voice control, which can't hold: ask for a second one.
    on(el, 'click', e => {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (e.detail !== 0 || el.disabled) return;
      if (armed) { confirm(); return; }
      original = Array.from(label.childNodes);
      label.textContent = again;
      say(again);
      armed = setTimeout(disarm, MOTION.hold.armed);
    }, { capture: true });
    return {
      destroy() {
        disarm();
        clear();
        fill.remove();
        label.replaceWith(...label.childNodes);
        el.removeAttribute('aria-description');
      },
    };
  });

  /* ---------- 3. magnetic button ---------- */
  // <button class="tu-btn" data-tu="magnetic">Start</button>  Mouse and pen only.
  const magnets = new Set();
  let pointer = null, magnetsBound = false;
  const bindMagnets = () => {
    if (magnetsBound) return;
    magnetsBound = true;
    const wake = () => { for (const m of magnets) m.wake(); };
    document.addEventListener('pointermove', e => {
      pointer = e.pointerType === 'touch' ? null : { x: e.clientX, y: e.clientY };
      wake();
    }, { passive: true });
    document.documentElement.addEventListener('pointerleave', () => { pointer = null; wake(); });
  };
  const magnetic = part('magnetic', (el, options) => {
    const M = MOTION.magnetic;
    const radius = number(options.radius ?? el.dataset.radius, M.radius);
    const label = wrap(el, 'tu-magnetic-label');
    const sx = { x: 0, v: 0 }, sy = { x: 0, v: 0 };
    const target = () => {
      if (!pointer || el.disabled || reduced()) return [0, 0];
      const r = el.getBoundingClientRect();
      const left = r.left - sx.x, top = r.top - sy.x;  // where it sits without the pull
      const outX = Math.max(left - pointer.x, 0, pointer.x - left - r.width);
      const outY = Math.max(top - pointer.y, 0, pointer.y - top - r.height);
      if (Math.hypot(outX, outY) > radius) return [0, 0];
      const strength = number(options.strength ?? el.dataset.strength, M.strength);
      return [clamp((pointer.x - left - r.width / 2) * strength, -M.max, M.max),
        clamp((pointer.y - top - r.height / 2) * strength, -M.max, M.max)];
    };
    const run = loop(dt => {
      if (!el.isConnected) { magnets.delete(self); return false; }
      const [tx, ty] = target();
      springStep(sx, tx, M.stiffness, M.damping, dt);
      springStep(sy, ty, M.stiffness, M.damping, dt);
      const rest = Math.abs(tx - sx.x) + Math.abs(ty - sy.x) < 0.05 && Math.abs(sx.v) + Math.abs(sy.v) < 0.5;
      if (rest) { sx.x = tx; sy.x = ty; sx.v = sy.v = 0; }
      const still = rest && !tx && !ty;
      el.style.translate = still ? '' : `${sx.x.toFixed(2)}px ${sy.x.toFixed(2)}px`;
      label.style.translate = still ? '' : `${(sx.x * M.label).toFixed(2)}px ${(sy.x * M.label).toFixed(2)}px`;
      return !rest;
    });
    const self = { wake: () => { if (sx.x || sy.x || pointer) run.start(); } };
    magnets.add(self);
    bindMagnets();
    return {
      destroy() {
        run.stop();
        magnets.delete(self);
        el.style.translate = '';
        label.replaceWith(...label.childNodes);
      },
    };
  });

  /* ---------- 4. tab pill glide ---------- */
  // <div class="tu-tabs" role="tablist" aria-label="View" data-tu="tabs"><button role="tab" aria-controls="panel-id">…
  const tabs = part('tabs', (el, options, on) => {
    const pill = make('span', 'tu-tabs-pill');
    pill.setAttribute('aria-hidden', 'true');
    pill.setAttribute('role', 'presentation');
    el.prepend(pill);
    const all = () => Array.from(el.querySelectorAll('[role="tab"]'));
    const enabled = () => all().filter(t => !t.disabled);
    const current = () => all().find(t => t.getAttribute('aria-selected') === 'true');
    let anim = null;
    const box = tab => ({ x: tab.offsetLeft, w: tab.offsetWidth });
    const place = ({ x, w }) => { pill.style.translate = `${x}px 0`; pill.style.width = `${w}px`; };
    const glide = tab => {
      const to = box(tab);
      const p = pill.getBoundingClientRect(), r = el.getBoundingClientRect();
      const from = { x: p.left - r.left - el.clientLeft + el.scrollLeft, w: p.width };  // also right in mid-flight
      if (anim) anim.cancel();
      place(to);
      if (reduced() || !from.w) return;
      // the front edge leaves first and the back edge catches up, so the pill stretches on the way
      const { lead, lag } = MOTION.tabs, right = to.x > from.x;
      const mix = (a, b, t) => a + (b - a) * t;
      const x = mix(from.x, to.x, right ? lag : lead);
      const end = mix(from.x + from.w, to.x + to.w, right ? lead : lag);
      const key = (b, offset, easing) => ({ translate: `${b.x}px 0`, width: `${b.w}px`, offset, easing });
      anim = pill.animate([key(from, 0, 'cubic-bezier(.4,0,.8,.6)'), key({ x, w: end - x }, MOTION.tabs.turn, OUT), key(to, 1)],
        { duration: MOTION.tabs.duration });
    };
    const mark = tab => {
      for (const t of all()) {
        const yes = t === tab;
        t.setAttribute('aria-selected', String(yes));
        t.tabIndex = yes ? 0 : -1;
        const id = t.getAttribute('aria-controls'), panel = id && document.getElementById(id);
        if (panel) panel.hidden = !yes;
      }
    };
    const select = (which, { silent = false } = {}) => {
      const tab = typeof which === 'number' ? all()[which] : typeof which === 'string' ? all().find(t => t.dataset.value === which) : which;
      if (!tab || tab.disabled || tab === current()) return;
      mark(tab);
      glide(tab);
      const left = tab.offsetLeft, over = left + tab.offsetWidth - el.clientWidth;
      if (left < el.scrollLeft || over > el.scrollLeft)
        el.scrollTo({ left: left < el.scrollLeft ? left - 4 : over + 4, behavior: reduced() ? 'auto' : 'smooth' });
      if (!silent) emit(el, 'change', { tab, index: all().indexOf(tab), value: tab.dataset.value });
    };
    on(el, 'click', e => {
      const tab = e.target.closest('[role="tab"]');
      if (tab) select(tab);
    });
    on(el, 'keydown', e => {
      const list = enabled(), i = list.indexOf(document.activeElement);
      if (i < 0) return;
      const step = getComputedStyle(el).direction === 'rtl' ? -1 : 1;
      const next = { ArrowRight: i + step, ArrowLeft: i - step, Home: 0, End: list.length - 1 }[e.key];
      if (next === undefined) return;
      e.preventDefault();
      const tab = list[(next + list.length) % list.length];
      tab.focus();
      select(tab);
    });
    const first = current() || enabled()[0];
    if (first) { mark(first); place(box(first)); }
    // text size, language or window changes: the pill follows at once, without gliding
    const watch = new ResizeObserver(() => {
      const tab = current();
      if (tab && !(anim && anim.playState === 'running')) place(box(tab));
    });
    watch.observe(el);
    all().forEach(t => watch.observe(t));
    return { select, destroy() { watch.disconnect(); pill.remove(); } };
  });

  /* ---------- 5. skeleton handoff ---------- */
  // <div class="tu-handoff" data-tu="handoff"><div class="tu-skeleton">bones…</div><div class="tu-content">…</div></div>
  // data-slot="title" on a bone and on the real element makes the element start from its bone's place.
  const handoff = part('handoff', (el, options, on) => {
    const skeleton = el.querySelector(':scope > .tu-skeleton'), content = el.querySelector(':scope > .tu-content');
    skeleton.setAttribute('aria-hidden', 'true');
    let since = 0, turn = 0, running = [];
    const settle = () => {
      running.forEach(a => a.cancel());
      running = [];
      el.style.overflow = '';
      skeleton.style.cssText = '';
    };
    const loading = () => {
      turn++;
      settle();
      since = performance.now();
      el.dataset.state = 'loading';
      el.setAttribute('aria-busy', 'true');
      skeleton.hidden = false;
      content.hidden = true;
    };
    const ready = async node => {
      if (el.dataset.state !== 'loading') return;
      const mine = ++turn, H = MOTION.handoff;
      const shown = performance.now() - since;
      // a skeleton that has just appeared stays a moment, so it doesn't flash
      if (shown > H.delay && shown < H.delay + H.minimum) await new Promise(r => setTimeout(r, H.delay + H.minimum - shown));
      if (mine !== turn) return;
      const seen = shown > H.delay;
      const from = el.getBoundingClientRect();
      const bones = new Map(Array.from(skeleton.querySelectorAll('[data-slot]'), b => [b.dataset.slot, b.getBoundingClientRect()]));
      if (node) content.replaceChildren(node);
      content.hidden = false;
      skeleton.hidden = true;
      el.dataset.state = 'ready';
      el.removeAttribute('aria-busy');
      emit(el, 'ready');
      if (!seen) return;
      const calm = reduced(), { fade, duration } = H;
      const to = el.getBoundingClientRect();
      const slots = Array.from(content.querySelectorAll('[data-slot]'));
      const items = slots.length ? slots : Array.from(content.children);
      const places = items.map(n => n.getBoundingClientRect());
      skeleton.hidden = false;
      skeleton.style.cssText = 'position:absolute;inset:0 0 auto 0;pointer-events:none';
      running.push(skeleton.animate([{ opacity: 1 }, { opacity: 0 }], { duration: fade, easing: 'ease-out', fill: 'forwards' }));
      if (!calm && Math.abs(from.height - to.height) > 1) {
        el.style.overflow = 'hidden';
        running.push(el.animate([{ height: `${from.height}px` }, { height: `${to.height}px` }], { duration, easing: OUT }));
      }
      items.forEach((n, i) => {
        const bone = bones.get(n.dataset.slot);
        const dx = bone ? bone.left - places[i].left : 0, dy = bone ? bone.top - places[i].top : H.rise;
        const keys = calm ? [{ opacity: 0 }, { opacity: 1 }]
          : [{ opacity: 0, translate: `${dx}px ${dy}px` }, { opacity: 1, translate: '0 0' }];
        running.push(n.animate(keys, { duration, delay: calm ? 0 : Math.min(i, 8) * H.stagger, easing: OUT, fill: 'backwards' }));
      });
      await Promise.allSettled(running.map(a => a.finished));
      if (mine !== turn) return;
      settle();
      skeleton.hidden = true;
    };
    if (el.dataset.state !== 'ready') loading();
    else { skeleton.hidden = true; }
    return { loading, ready, destroy: settle };
  });

  /* ---------- 6. button to progress ---------- */
  // <button class="tu-progress" data-tu="progress" data-busy="Downloading" data-done="Downloaded" data-failed="Try again">Download</button>
  const progress = part('progress', (el, options, on) => {
    const text = key => options[key] ?? el.dataset[key] ?? '';
    const label = wrap(el, 'tu-progress-label');
    const face = make('span', 'tu-progress-face'), fill = make('span', 'tu-progress-fill');
    const check = makeSvg('svg', { class: 'tu-progress-check', viewBox: '0 0 24 24', 'aria-hidden': 'true' });
    check.append(makeSvg('path', { d: 'M5 12.5l4.7 4.7L19 7.5', pathLength: 1 }));
    face.append(fill);
    el.append(face, check);
    const original = Array.from(label.childNodes);
    let timer = 0, value = 0;
    const state = name => {
      clearTimeout(timer);
      if (name) el.dataset.state = name; else delete el.dataset.state;
    };
    const reset = () => {
      state('');
      delete el.dataset.known;
      el.removeAttribute('aria-disabled');
      el.removeAttribute('aria-label');
      label.replaceChildren(...original);
    };
    const start = () => {
      reset();
      // keeps the button's place on the page while its face changes shape
      el.style.setProperty('--tu-h', `${el.offsetHeight}px`);
      el.style.setProperty('--tu-value', value = 0);
      el.setAttribute('aria-disabled', 'true');
      if (text('busy')) el.setAttribute('aria-label', text('busy'));
      say(text('busy'));
      state('busy');
    };
    const set = v => {
      if (el.dataset.state !== 'busy') return;
      value = clamp(Number(v) || 0, 0, 1);
      el.dataset.known = '';
      el.style.setProperty('--tu-value', value);
      if (text('busy')) el.setAttribute('aria-label', `${text('busy')} ${Math.round(value * 100)}%`);
    };
    const done = ({ keep = options.keep ?? 'keep' in el.dataset } = {}) => {
      if (el.dataset.state !== 'busy') return;
      set(1);
      if (text('done')) el.setAttribute('aria-label', text('done'));
      say(text('done'));
      state('done');
      emit(el, 'done');
      if (!keep) timer = setTimeout(reset, MOTION.progress.hold);
    };
    const fail = (message = text('failed')) => {
      if (el.dataset.state !== 'busy') return;
      reset();
      state('failed');
      if (message) label.textContent = message;
      say(message);
      emit(el, 'failed');
    };
    // run(async set => …): the whole story in one call. A thrown error shows the failed state and is passed on.
    const run = async work => {
      if (el.dataset.state === 'busy') return undefined;
      start();
      try {
        const result = await work(set);
        done();
        return result;
      } catch (error) {
        fail();
        throw error;
      }
    };
    on(el, 'click', e => {
      if (el.dataset.state === 'busy' || el.dataset.state === 'done') { e.preventDefault(); e.stopImmediatePropagation(); }
    }, { capture: true });
    return {
      start, set, done, fail, reset, run,
      destroy() { reset(); face.remove(); check.remove(); label.replaceWith(...original); },
    };
  });

  /* ---------- 7. origin aware menu ---------- */
  // <button data-tu="menu" data-menu="song-menu">More</button>
  // <div class="tu-menu" id="song-menu" role="menu" hidden><button role="menuitem">…</button></div>
  let openMenu = null;
  const menu = part('menu', (el, options, on) => {
    const panel = options.menu ?? document.getElementById(el.dataset.menu);
    if (!panel) throw new Error('TobiUI.menu: no menu element (data-menu="id" or { menu })');
    panel.hidden = true;
    el.setAttribute('aria-haspopup', 'menu');
    el.setAttribute('aria-expanded', 'false');
    if (panel.id) el.setAttribute('aria-controls', panel.id);
    const items = () => Array.from(panel.querySelectorAll('[role="menuitem"]:not(:disabled)'));
    let anim = null, isOpen = false, typed = '', typedAt = 0;

    // point: { x, y } for a right-click menu; without it, the menu belongs to its button
    const place = point => {
      const { gap, margin } = MOTION.menu;
      const a = point ? { left: point.x, right: point.x, top: point.y, bottom: point.y, width: 0 } : el.getBoundingClientRect();
      const w = panel.offsetWidth, h = panel.offsetHeight, vw = document.documentElement.clientWidth, vh = global.innerHeight;
      const space = point ? 0 : gap;
      const rtl = getComputedStyle(el).direction === 'rtl';
      let left = rtl ? a.right - w : a.left;
      if (left + w > vw - margin) left = a.right - w;
      if (left < margin) left = a.left;
      left = clamp(left, margin, Math.max(margin, vw - w - margin));
      const below = a.bottom + space;
      const up = below + h > vh - margin && a.top - space - h >= margin;
      const top = clamp(up ? a.top - space - h : below, margin, Math.max(margin, vh - h - margin));
      panel.style.left = `${left}px`;
      panel.style.top = `${top}px`;
      // it grows out of the middle of its button, whichever side it landed on
      const cx = clamp(a.left + a.width / 2 - left, 0, w), cy = clamp((a.top + a.bottom) / 2 - top, 0, h);
      panel.style.transformOrigin = `${cx}px ${cy}px`;
    };
    const small = () => (reduced() ? { opacity: 0 } : { opacity: 0, scale: MOTION.menu.scale });
    const full = () => (reduced() ? { opacity: 1 } : { opacity: 1, scale: 1 });
    const open = ({ x, y, focus = 'first' } = {}) => {
      if (isOpen) return;
      if (openMenu) openMenu.close({ refocus: false });
      isOpen = true;
      openMenu = control;
      if (anim) { anim.onfinish = null; anim.cancel(); }
      const home = el.closest('dialog[open]') || document.body;  // not inside a clipped or transformed box
      if (panel.parentNode !== home) home.append(panel);
      panel.hidden = false;
      place(x === undefined ? null : { x, y });
      el.setAttribute('aria-expanded', 'true');
      anim = panel.animate([small(), full()], { duration: MOTION.menu.open, easing: OUT });
      const list = items();
      const target = focus === 'last' ? list[list.length - 1] : list[0];
      if (target) target.focus({ preventScroll: true });
      emit(el, 'open');
    };
    const close = ({ refocus = true } = {}) => {
      if (!isOpen) return;
      isOpen = false;
      if (openMenu === control) openMenu = null;
      el.setAttribute('aria-expanded', 'false');
      if (refocus) el.focus({ preventScroll: true });
      if (anim) anim.cancel();
      anim = panel.animate([full(), small()], { duration: MOTION.menu.close, easing: IN, fill: 'forwards' });
      anim.onfinish = () => { panel.hidden = true; anim.cancel(); };
      emit(el, 'close');
    };
    on(el, 'click', () => (isOpen ? close() : open()));
    on(el, 'keydown', e => {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      e.preventDefault();
      open({ focus: e.key === 'ArrowUp' ? 'last' : 'first' });
    });
    on(panel, 'click', e => {
      const item = e.target.closest('[role="menuitem"]');
      if (item && !item.disabled) close();
    });
    on(panel, 'keydown', e => {
      const list = items(), i = list.indexOf(document.activeElement);
      const next = { ArrowDown: i + 1, ArrowUp: i < 0 ? list.length - 1 : i - 1, Home: 0, End: list.length - 1 }[e.key];
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key === 'Tab') { close(); return; }
      if (next !== undefined && list.length) { e.preventDefault(); list[(next + list.length) % list.length].focus(); return; }
      if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const now = performance.now();
        typed = now - typedAt < 600 ? typed + e.key.toLowerCase() : e.key.toLowerCase();
        typedAt = now;
        const hit = list.find(t => t.textContent.trim().toLowerCase().startsWith(typed));
        if (hit) hit.focus();
      }
    });
    const outside = e => !panel.contains(e.target) && !el.contains(e.target);
    on(document, 'pointerdown', e => { if (isOpen && outside(e)) close({ refocus: false }); }, { capture: true });
    on(document, 'scroll', e => { if (isOpen && !panel.contains(e.target)) close({ refocus: false }); }, { capture: true, passive: true });
    on(global, 'resize', () => close({ refocus: false }));
    const control = { open, close, get isOpen() { return isOpen; }, destroy() { if (isOpen) close({ refocus: false }); } };
    return control;
  });

  /* ---------- 8. search expand ---------- */
  // <form class="tu-search" role="search" data-tu="search" data-clear="Clear search">
  //   <button type="button" aria-label="Search">icon</button><input type="search" aria-label="Search songs"></form>
  const search = part('search', (el, options, on) => {
    const button = el.querySelector('button'), input = el.querySelector('input');
    const clear = make('button', 'tu-search-clear');
    clear.type = 'button';
    clear.setAttribute('aria-label', options.clear ?? el.dataset.clear ?? 'Clear search');
    const cross = makeSvg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
    cross.append(makeSvg('path', { d: 'M7 7l10 10M17 7L7 17' }));
    clear.append(cross);
    el.append(clear);
    let timer = 0, sent = input.value, composing = false;
    const isOpen = () => el.dataset.state === 'open';
    const send = () => {
      clearTimeout(timer);
      if (input.value === sent) return;
      sent = input.value;
      emit(el, 'search', { value: sent });
    };
    const filled = () => el.toggleAttribute('data-filled', input.value !== '');
    const open = () => {
      el.dataset.state = 'open';
      button.setAttribute('aria-expanded', 'true');
      input.focus({ preventScroll: true });
    };
    const close = ({ refocus = false } = {}) => {
      input.value = '';
      filled();
      send();
      el.dataset.state = 'closed';
      button.setAttribute('aria-expanded', 'false');
      if (refocus) button.focus({ preventScroll: true });
    };
    // pressing a button must not blur the field first, or it would fold and open again
    on(el, 'pointerdown', e => { if (isOpen() && e.target.closest('button')) e.preventDefault(); });
    on(button, 'click', () => {
      if (!isOpen()) open();
      else if (input.value === '') close({ refocus: true });
      else { send(); input.focus(); }
    });
    on(clear, 'click', () => { input.value = ''; filled(); send(); input.focus(); });
    on(input, 'input', () => {
      filled();
      clearTimeout(timer);
      if (!composing) timer = setTimeout(send, MOTION.search.debounce);
    });
    // Japanese, Korean and Chinese keyboards: wait until the word is chosen
    on(input, 'compositionstart', () => { composing = true; clearTimeout(timer); });
    on(input, 'compositionend', () => { composing = false; timer = setTimeout(send, MOTION.search.debounce); });
    on(input, 'keydown', e => {
      if (e.key !== 'Escape' || e.isComposing) return;
      e.preventDefault();
      e.stopPropagation();
      close({ refocus: true });
    });
    on(el, 'submit', e => { e.preventDefault(); send(); });
    on(el, 'focusout', e => { if (isOpen() && !el.contains(e.relatedTarget) && input.value === '' && document.hasFocus()) close(); });
    if (input.value) { filled(); el.dataset.state = 'open'; } else el.dataset.state = 'closed';
    button.setAttribute('aria-expanded', String(isOpen()));
    return { open, close, destroy() { clearTimeout(timer); clear.remove(); } };
  });

  /* ---------- 9. velocity tilt ---------- */
  // <div class="tu-tilt" data-tu="tilt">card</div>  Leans into the direction it is dragged, by its speed, then springs home.
  // tu:drop is sent on release with { x, y, dx, dy }; preventDefault() on it leaves the card to the app (then call home()).
  // An app with its own dragging or a scrolling row uses { drag: false } and calls push(pixels per ms).
  const tilt = part('tilt', (el, options, on) => {
    const T = MOTION.tilt;
    const axis = options.axis ?? el.dataset.axis ?? 'both';
    const drag = options.drag ?? el.dataset.drag !== 'false';
    if (axis === 'x') el.dataset.axis = 'x';
    const px = { x: 0, v: 0 }, py = { x: 0, v: 0 }, rot = { x: 0, v: 0 };
    let speed = 0, held = null, away = false, dragged = false;
    const draw = () => {
      el.style.translate = px.x || py.x ? `${px.x.toFixed(2)}px ${py.x.toFixed(2)}px` : '';
      el.style.rotate = rot.x ? `${rot.x.toFixed(2)}deg` : '';
    };
    const run = loop(dt => {
      speed *= Math.exp(-dt * 9);  // no movement: the lean eases off by itself
      const max = number(options.max ?? el.dataset.max, T.max);
      const lean = reduced() ? 0 : clamp(speed * T.perVelocity, -max, max);
      springStep(rot, lean, T.stiffness, T.damping, dt);
      if (!held && !away) {
        springStep(px, 0, T.stiffness, T.damping, dt);
        springStep(py, 0, T.stiffness, T.damping, dt);
      }
      const moving = Math.abs(rot.x) + Math.abs(rot.v) * 0.1 + Math.abs(speed) > 0.05 ||
        (!held && !away && Math.abs(px.x) + Math.abs(py.x) + (Math.abs(px.v) + Math.abs(py.v)) * 0.05 > 0.1);
      if (!moving) {
        rot.x = rot.v = speed = 0;
        if (!held && !away) px.x = py.x = px.v = py.v = 0;
      }
      draw();
      return moving && el.isConnected;
    });
    const push = v => { speed = speed * 0.6 + v * 0.4; run.start(); };
    const home = () => {
      away = false;
      if (reduced()) { px.x = py.x = rot.x = 0; draw(); } else run.start();
    };
    if (drag) {
      on(el, 'pointerdown', e => {
        if (e.button !== 0 || !e.isPrimary || e.target.closest('button, a, input, select, textarea')) return;
        dragged = away = false;
        held = { id: e.pointerId, x: e.clientX - px.x, y: e.clientY - py.x, sx: e.clientX, sy: e.clientY, lx: e.clientX, t: e.timeStamp, vx: 0, vy: 0, ly: e.clientY };
      });
      on(el, 'pointermove', e => {
        if (!held || e.pointerId !== held.id) return;
        if (!dragged) {
          if (Math.hypot(e.clientX - held.sx, axis === 'x' ? 0 : e.clientY - held.sy) < T.threshold) return;
          dragged = true;
          el.setPointerCapture(e.pointerId);
          el.dataset.state = 'dragging';
        }
        const dt = Math.max(e.timeStamp - held.t, 1);
        held.vx = (e.clientX - held.lx) / dt;
        held.vy = (e.clientY - held.ly) / dt;
        held.lx = e.clientX; held.ly = e.clientY; held.t = e.timeStamp;
        px.x = e.clientX - held.x;
        if (axis !== 'x') py.x = e.clientY - held.y;
        push(held.vx);
        draw();
      });
      const release = e => {
        if (!held || e.pointerId !== held.id) return;
        const was = held;
        held = null;
        delete el.dataset.state;
        if (!dragged) return;
        const fresh = e.timeStamp - was.t < 80;  // stopped before letting go: no throw
        px.v = fresh ? clamp(was.vx * 1000, -2500, 2500) : 0;
        py.v = fresh && axis !== 'x' ? clamp(was.vy * 1000, -2500, 2500) : 0;
        if (e.type === 'pointerup') away = !emit(el, 'drop', { x: e.clientX, y: e.clientY, dx: px.x, dy: py.x }, true);
        if (!away) home();
      };
      on(el, 'pointerup', release);
      on(el, 'pointercancel', release);
      on(el, 'dragstart', e => e.preventDefault());
      on(el, 'click', e => { if (dragged) { dragged = false; e.preventDefault(); e.stopImmediatePropagation(); } }, { capture: true });
    }
    return { push, home, destroy() { run.stop(); el.style.translate = el.style.rotate = ''; } };
  });

  /* ---------- 10. liquid heart ---------- */
  // <button class="tu-heart" data-tu="heart" aria-pressed="false" aria-label="Favourite"></button>
  const HEART = 'M24 42C14 34 4.5 26 4.5 16.5C4.5 10 9.3 6 14.5 6C19 6 22 8.5 24 12C26 8.5 29 6 33.5 6C38.7 6 43.5 10 43.5 16.5C43.5 26 34 34 24 42Z';
  const EMPTY = 44, FULL = 2;  // where the surface sits, in the drawing's 48 units
  let hearts = 0;
  const heart = part('heart', (el, options, on) => {
    const H = MOTION.heart, id = `tu-heart-${++hearts}`;
    const svg = makeSvg('svg', { viewBox: '0 0 48 48', 'aria-hidden': 'true' });
    const clip = makeSvg('clipPath', { id });
    clip.append(makeSvg('path', { d: HEART }));
    const inside = makeSvg('g', { 'clip-path': `url(#${id})` });
    const liquid = makeSvg('path', { class: 'tu-heart-liquid' });
    inside.append(liquid);
    svg.append(clip, inside, makeSvg('path', { class: 'tu-heart-line', d: HEART }));
    el.append(svg);
    const isOn = () => el.getAttribute('aria-pressed') === 'true';
    let level = isOn() ? 1 : 0, from = level, t = 1, side = 1, phase = 0;
    const draw = (wave, slope) => {
      const y = EMPTY + (FULL - EMPTY) * level;
      let d = 'M0 48';
      for (let x = 0; x <= 48; x += 3) d += `L${x} ${(y + Math.sin(x * 0.2 + phase) * wave + (24 - x) * slope).toFixed(2)}`;
      liquid.setAttribute('d', level > 0 ? d + 'L48 48Z' : 'M0 0');
    };
    const run = loop(dt => {
      const to = isOn() ? 1 : 0;
      t = Math.min(1, t + dt * 1000 / (to ? H.fill : H.drain));
      const eased = t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2;
      level = from + (to - from) * eased;
      phase += dt * 11;
      const calm = 1 - t;  // the slosh dies down as it arrives
      draw(H.wave * Math.sqrt(calm) * Math.min(1, t * 6), side * H.slope * calm * Math.cos(t * 9));
      if (t < 1) return true;
      if (to) svg.animate([{ scale: 1 }, { scale: 1.16 }, { scale: 0.96 }, { scale: 1 }], { duration: MOTION.duration.slow, easing: 'ease-out' });
      return false;
    });
    const set = (value, { silent = false, tiltSide = 1 } = {}) => {
      if (value === isOn()) return;
      el.setAttribute('aria-pressed', String(value));
      side = tiltSide;
      from = level;
      t = 0;
      if (reduced()) {
        run.stop();
        t = 1;
        level = value ? 1 : 0;
        draw(0, 0);
        if (value) inside.animate([{ opacity: 0 }, { opacity: 1 }], { duration: MOTION.duration.base });
      } else run.start();
      if (!silent) emit(el, 'change', { on: value });
    };
    if (!el.hasAttribute('aria-pressed')) el.setAttribute('aria-pressed', 'false');
    on(el, 'click', e => {
      const r = el.getBoundingClientRect();
      // the liquid climbs first on the side that was pressed
      set(!isOn(), { tiltSide: e.detail && e.clientX < r.left + r.width / 2 ? -1 : 1 });
    });
    draw(0, 0);
    return { set, get on() { return isOn(); }, destroy() { run.stop(); svg.remove(); } };
  });

  /* ---------- setting up ---------- */
  const PARTS = { toggle, hold, magnetic, tabs, handoff, progress, menu, search, tilt, heart };
  // Sets up every marked element in root (root included). Safe to call again after drawing more of the page.
  const init = (root = document) => {
    const found = Array.from(root.querySelectorAll('[data-tu]'));
    if (root.matches && root.matches('[data-tu]')) found.unshift(root);
    for (const el of found) {
      for (const name of el.dataset.tu.split(/\s+/)) {
        if (PARTS[name]) PARTS[name](el);
        else if (name) console.warn(`TobiUI: unknown part "${name}"`, el);
      }
    }
  };
  // The controller of an element that is already set up: TobiUI.get(button, 'progress').start()
  const get = (el, name) => (made.get(el) || {})[name];

  global.TobiUI = { version: '1.3.0', motion: MOTION, init, get, reduced, ...PARTS };
})(window);
