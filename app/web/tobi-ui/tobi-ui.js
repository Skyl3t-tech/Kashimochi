// Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
// Tobi UI: twenty-six shared transitions for the Tobiume apps. See README.md.
// A plain script with no dependencies: load it after tobi-ui.css, then use the global TobiUI.
// Mark elements with data-tu="toggle|hold|magnetic|tabs|handoff|progress|menu|search|tilt|heart|pulse|expand|icons|
// rubber|reveal|stage|wipe|odometer|decode|lift|fan|swipe|check|carousel|collapse" and call TobiUI.init(),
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
    pulse: { duration: 886, ring: 12, scale: 1.04 },
    expand: { duration: 520, stagger: 60, rise: 10 },
    icons: { pace: 1.42, blur: 4, scale: 0.7 },
    rubber: { give: 0.4, stiffness: 170, damping: 22 },
    reveal: { duration: 900, stagger: 90, edge: 0.35 },
    stage: { pace: 1, dim: 0.4, blur: 1.5, scale: 0.97 },
    wipe: { duration: 760 },
    odometer: { duration: 900, stagger: 70 },
    decode: { duration: 900, step: 45 },
    lift: { pace: 1.42, scale: 1.04, turn: 1.5 },
    fan: { pace: 2.03, gap: 24, turn: 5 },
    toast: { pace: 1.42, time: 6000, peek: 10, shrink: 0.05, show: 3 },
    swipe: { stiffness: 142, damping: 14.3, open: 0.4 },
    check: { pace: 1.01 },
    carousel: { scale: 0.82, turn: 28, dim: 0.45, blur: 2.5, pull: 0.24 },
    collapse: { duration: 560 },
    horizon: { duration: 1100, far: 0.05, gap: 380 },
    within: { duration: 1000, far: 0.05, blur: 2, gap: 380 },
    shatter: { pace: 1, gravity: 2800, pieces: 22, bounce: 0.35, friction: 0.4, burst: 0.45, rest: 1300, gap: 380 },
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

  /* ---------- 11. pulse to confirm ---------- */
  // <button data-tu="pulse">Copy</button>  One ring leaves the element: "done". With data-on="call" only play() does it.
  const pulse = part('pulse', (el, options, on) => {
    let anim = null;
    const play = () => {
      const P = MOTION.pulse, style = getComputedStyle(el);
      const own = style.boxShadow === 'none' ? '' : `, ${style.boxShadow}`;  // the element keeps its own shadow
      const color = 'var(--tu-pulse, var(--tu-good))';
      if (anim) anim.cancel();
      anim = el.animate(reduced()
        ? [{ boxShadow: `0 0 0 3px ${color}${own}` }, { boxShadow: `0 0 0 3px transparent${own}` }]
        : [{ boxShadow: `0 0 0 0 ${color}${own}`, scale: 1 }, { scale: P.scale, offset: 0.25 }, { boxShadow: `0 0 0 ${P.ring}px transparent${own}`, scale: 1 }],
      { duration: P.duration, easing: OUT });
    };
    if ((options.on ?? el.dataset.on) !== 'call') on(el, 'click', play);
    return { play, destroy() { if (anim) anim.cancel(); } };
  });

  /* ---------- 12. expand the same element ---------- */
  // <button class="card" data-tu="expand" data-panel="song">…</button>
  // <dialog class="tu-expand" id="song" aria-label="Song">… <button data-close>Close</button></dialog>
  // The card itself seems to grow into the dialog. data-slot="art" on both sides makes that piece travel too.
  const expand = part('expand', (el, options, on) => {
    const panel = options.panel ?? document.getElementById(el.dataset.panel);
    if (!panel) throw new Error('TobiUI.expand: no dialog (data-panel="id" or { panel })');
    el.setAttribute('aria-haspopup', 'dialog');
    let anims = [], closing = false, size = '';
    const windowSize = () => `${global.innerWidth}x${global.innerHeight}`;
    const finish = () => {
      closing = false;
      anims.forEach(a => a.cancel());
      anims = [];
      delete panel.dataset.state;
      el.style.visibility = '';  // before close(), which gives it the focus back
      if (panel.open) panel.close();
      emit(el, 'close');
    };
    const open = () => {
      if (panel.open) return;
      const E = MOTION.expand, from = el.getBoundingClientRect();
      const slots = new Map(Array.from(el.querySelectorAll('[data-slot]'), n => [n.dataset.slot, n.getBoundingClientRect()]));
      const round = getComputedStyle(el).borderTopLeftRadius;
      panel.showModal();
      size = windowSize();
      emit(el, 'open');
      if (reduced()) { anims = [panel.animate([{ opacity: 0 }, { opacity: 1 }], { duration: MOTION.duration.base })]; return; }
      const to = panel.getBoundingClientRect(), time = { duration: E.duration, easing: OUT, fill: 'backwards' };
      const dx = from.left - to.left, dy = from.top - to.top;
      const pieces = Array.from(panel.querySelectorAll('[data-slot]')).filter(n => slots.has(n.dataset.slot));
      const places = pieces.map(n => n.getBoundingClientRect());
      el.style.visibility = 'hidden';
      // a window the size of the card opens to the size of the dialog, so nothing inside is squeezed
      anims = [panel.animate([
        { translate: `${dx}px ${dy}px`, clipPath: `inset(0 ${Math.max(0, to.width - from.width)}px ${Math.max(0, to.height - from.height)}px 0 round ${round})` },
        { translate: '0 0', clipPath: `inset(0 0 0 0 round ${getComputedStyle(panel).borderTopLeftRadius})` }], time)];
      pieces.forEach((n, i) => {
        const a = slots.get(n.dataset.slot), b = places[i];
        // text keeps its shape: only its height sets the scale
        const s = b.height ? a.height / b.height : 1;
        anims.push(n.animate([{ transformOrigin: '0 0', transform: `translate(${a.left - b.left - dx}px, ${a.top - b.top - dy}px) scale(${s})` },
          { transformOrigin: '0 0', transform: 'none' }], time));
      });
      Array.from(panel.querySelectorAll('[data-more]')).forEach((n, i) => anims.push(n.animate(
        [{ opacity: 0, translate: `0 ${E.rise}px` }, { opacity: 1, translate: '0 0' }],
        { duration: E.duration * 0.7, delay: E.duration * 0.3 + i * E.stagger, easing: OUT, fill: 'backwards' })));
    };
    const close = () => {
      if (!panel.open || closing) return;
      closing = true;
      panel.dataset.state = 'closing';  // the dimmed page behind clears
      if (reduced() || size !== windowSize()) {  // the card may have moved: just fade
        const fade = panel.animate([{ opacity: 1 }, { opacity: 0 }], { duration: MOTION.duration.base, fill: 'forwards' });
        anims.push(fade);
        fade.onfinish = finish;
        return;
      }
      // the same way back, also from halfway
      anims.forEach(a => { a.effect.updateTiming({ fill: 'both' }); a.reverse(); });
      Promise.allSettled(anims.map(a => a.finished)).then(() => { if (closing) finish(); });
    };
    on(el, 'click', open);
    on(panel, 'cancel', e => { if (e.target === panel) { e.preventDefault(); close(); } });
    on(panel, 'click', e => {
      if (e.target.closest('[data-close]')) { close(); return; }
      if (e.target !== panel) return;
      const r = panel.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close();
    });
    // closed some other way (a form, the app's own close(), Android's back button)
    on(panel, 'close', () => { if (anims.length) finish(); });
    return { open, close, destroy() { if (panel.open) finish(); } };
  });

  /* ---------- 13. icon crossfade with blur ---------- */
  // <button class="tu-icons" data-tu="icons"><svg data-icon="play" data-label="Play">…</svg><svg data-icon="pause" data-label="Pause">…</svg></button>
  // A click shows the next icon; with data-on="call" only show(name) does.
  const icons = part('icons', (el, options, on) => {
    const all = Array.from(el.querySelectorAll('[data-icon]'));
    let now = Math.max(0, all.findIndex(n => 'shown' in n.dataset));
    const mark = () => {
      all.forEach((n, i) => { n.toggleAttribute('data-shown', i === now); n.setAttribute('aria-hidden', 'true'); });
      if (all[now].dataset.label) el.setAttribute('aria-label', all[now].dataset.label);
    };
    const show = (name, { silent = false } = {}) => {
      const next = all.findIndex(n => n.dataset.icon === name);
      if (next < 0 || next === now) return;
      now = next;
      mark();
      if (!silent) emit(el, 'change', { value: name });
    };
    mark();
    if ((options.on ?? el.dataset.on) !== 'call') on(el, 'click', () => show(all[(now + 1) % all.length].dataset.icon));
    return { show, get shown() { return all[now].dataset.icon; } };
  });

  /* ---------- 14. rubber band past the edge ---------- */
  // <div class="tu-rubber" data-tu="rubber" tabindex="0"><div>…a long list…</div></div>
  // The box scrolls as usual. Pulled past its end, the content follows less and less, then springs back.
  const rubber = part('rubber', (el, options, on) => {
    const inner = el.firstElementChild;
    const side = (options.axis ?? el.dataset.axis) === 'x';
    if (side) el.dataset.axis = 'x';
    const s = { x: 0, v: 0 };
    let pull = 0, touch = null, idle = 0;
    const room = () => (side ? el.clientWidth : el.clientHeight);
    const give = p => Math.sign(p) * (1 - 1 / (Math.abs(p) * MOTION.rubber.give / room() + 1)) * room();
    const draw = () => { inner.style.translate = s.x ? (side ? `${s.x.toFixed(2)}px 0` : `0 ${s.x.toFixed(2)}px`) : ''; };
    const run = loop(dt => {
      springStep(s, 0, MOTION.rubber.stiffness, MOTION.rubber.damping, dt);
      if (Math.abs(s.x) < 0.2 && Math.abs(s.v) < 4) s.x = s.v = 0;
      draw();
      return s.x !== 0;
    });
    const letGo = () => { pull = 0; s.v = 0; if (reduced()) { s.x = 0; draw(); } else run.start(); };
    // by: how far the content is asked to move (down or right is positive). Only what the scroll can't use becomes a pull.
    const drag = by => {
      const at = Math.abs(side ? el.scrollLeft : el.scrollTop), most = side ? el.scrollWidth - el.clientWidth : el.scrollHeight - el.clientHeight;
      const start = by > 0 && at <= 0.5, end = by < 0 && at >= most - 1;
      if (!pull && !start && !end) return;
      const next = pull + by;
      pull = pull && Math.sign(next) !== Math.sign(pull) ? 0 : next;  // pulled back to the edge: scrolling takes over
      run.stop();
      s.x = reduced() ? 0 : give(pull);
      draw();
    };
    on(el, 'touchstart', e => {
      const t = e.touches[0];
      touch = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null;
    }, { passive: true });
    on(el, 'touchmove', e => {
      if (!touch) return;
      const t = e.touches[0], dx = t.clientX - touch.x, dy = t.clientY - touch.y;
      touch = { x: t.clientX, y: t.clientY };
      const pulling = pull !== 0;
      drag(side ? dx : dy);
      if (pulling && e.cancelable) e.preventDefault();  // the list must not scroll under the pull
    }, { passive: false });
    for (const type of ['touchend', 'touchcancel']) on(el, type, () => { touch = null; if (pull) letGo(); });
    on(el, 'wheel', e => {
      if (e.ctrlKey) return;  // zooming
      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? room() : 1;
      const by = -(side ? e.deltaX || (e.shiftKey ? e.deltaY : 0) : e.deltaY) * unit;
      if (!by) return;
      drag(by * 0.5);
      clearTimeout(idle);
      if (pull) idle = setTimeout(letGo, 90);
    }, { passive: true });
    return { destroy() { clearTimeout(idle); run.stop(); inner.style.translate = ''; } };
  });

  /* ---------- 15. reveal with a mask ---------- */
  // <h2 data-tu="reveal">…</h2>  Uncovered from one side by a soft edge the first time it is on screen.
  // data-from="left|right|top|bottom", data-lines (children one after the other), data-on="call" (only play() does it).
  const reveal = part('reveal', (el, options, on) => {
    const side = options.from ?? el.dataset.from ?? 'left';
    const lines = options.lines ?? 'lines' in el.dataset;
    const direction = { left: 'to right', right: 'to left', top: 'to bottom', bottom: 'to top' }[side] || 'to right';
    const across = side === 'left' || side === 'right';
    let anims = [], watch = null;
    const stop = () => {
      anims.forEach(a => a.cancel());
      anims = [];
    };
    const start = paused => {
      stop();
      const R = MOTION.reveal, calm = reduced();
      const targets = lines ? Array.from(el.children) : [el];
      // the mask is a band as long as the element twice over plus the soft edge, slid from "all hidden" to "all shown"
      const solid = 100 / (2 + R.edge), clear = 100 * (1 + R.edge) / (2 + R.edge);
      const image = `linear-gradient(${direction}, #000 ${solid}%, transparent ${clear}%)`;
      const long = `${(2 + R.edge) * 100}%`, sizeOf = across ? `${long} 100%` : `100% ${long}`;
      const at = n => (across ? `${n}% 0` : `0 ${n}%`);
      const first = side === 'left' || side === 'top' ? 100 : 0;
      const key = n => ({ maskImage: image, webkitMaskImage: image, maskSize: sizeOf, webkitMaskSize: sizeOf,
        maskRepeat: 'no-repeat', webkitMaskRepeat: 'no-repeat', maskPosition: at(n), webkitMaskPosition: at(n) });
      anims = targets.map((n, i) => {
        const a = n.animate(calm ? [{ opacity: 0 }, { opacity: 1 }] : [key(first), key(100 - first)],
          { duration: calm ? MOTION.duration.base : R.duration, delay: calm ? 0 : i * R.stagger, easing: calm ? 'ease' : 'cubic-bezier(.4, 0, .2, 1)', fill: 'backwards' });
        if (paused) a.pause();
        return a;
      });
    };
    const play = () => { if (watch) { watch.disconnect(); watch = null; } start(false); };
    if ((options.on ?? el.dataset.on) !== 'call') {
      watch = new IntersectionObserver(seen => { if (seen.some(x => x.isIntersecting)) play(); });
      watch.observe(el);
      start(true);
    }
    return { play, destroy() { if (watch) watch.disconnect(); stop(); } };
  });

  /* ---------- 16. stage the focus ---------- */
  // <ul data-tu="stage"><li><button>…</button></li>…</ul>  The chosen child stays clear, the others step back.
  // Pressing it again, Escape or a press outside brings everything back.
  const stage = part('stage', (el, options, on) => {
    el.classList.add('tu-stage');
    const focus = item => {
      const now = el.querySelector(':scope > [data-lit]');
      if (now === (item || null)) return;
      if (now) now.removeAttribute('data-lit');
      if (item) item.setAttribute('data-lit', '');
      el.toggleAttribute('data-staged', Boolean(item));
      emit(el, 'stage', { item: item || null, index: item ? Array.from(el.children).indexOf(item) : -1 });
    };
    const clear = () => focus(null);
    on(el, 'click', e => {
      const item = Array.from(el.children).find(n => n.contains(e.target));
      if (item) focus(item.hasAttribute('data-lit') ? null : item);
    });
    on(document, 'keydown', e => { if (e.key === 'Escape' && !e.defaultPrevented) clear(); });
    on(document, 'pointerdown', e => { if (!el.contains(e.target)) clear(); });
    return { focus, clear, destroy() { clear(); el.classList.remove('tu-stage'); } };
  });

  /* ---------- 17. dark mode wipe ---------- */
  // <button data-tu="wipe" aria-label="Dark mode">…</button>  The new look spreads over the page in a circle from the button.
  // By itself it switches <html data-theme> between light and dark; an app with its own theme code passes { change }.
  const wipe = part('wipe', (el, options, on) => {
    const root = document.documentElement;
    let busy = false;
    const flip = () => {
      root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      emit(el, 'change', { theme: root.dataset.theme });
    };
    const play = async (change = options.change || flip) => {
      if (busy) return;
      if (!document.startViewTransition || reduced()) { change(); return; }  // older browsers simply switch
      busy = true;
      const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
      const far = Math.hypot(Math.max(x, global.innerWidth - x), Math.max(y, global.innerHeight - y));
      root.dataset.tuWipe = '';
      try {
        const view = document.startViewTransition(change);
        await view.ready;
        root.animate([{ clipPath: `circle(0 at ${x}px ${y}px)` }, { clipPath: `circle(${far}px at ${x}px ${y}px)` }],
          { duration: MOTION.wipe.duration, easing: 'cubic-bezier(.4, 0, .2, 1)', fill: 'both', pseudoElement: '::view-transition-new(root)' });
        await view.finished;
      } catch (e) { /* skipped (a hidden window): the change itself was still made */ }
      delete root.dataset.tuWipe;
      busy = false;
    };
    on(el, 'click', () => play());
    return { play };
  });

  /* ---------- 18. number odometer ---------- */
  // <span data-tu="odometer">1240</span>  TobiUI.get(el, 'odometer').set(1318)  Each digit rolls to its new place.
  const odometer = part('odometer', (el, options) => {
    const lang = el.closest('[lang]')?.lang || undefined;
    const format = options.format || (n => n.toLocaleString(lang));
    let value = number(options.value ?? el.dataset.value ?? el.textContent.trim(), 0);
    const spoken = make('span', 'tu-sr'), wheels = make('span', 'tu-odometer');
    wheels.setAttribute('aria-hidden', 'true');
    el.replaceChildren(spoken, wheels);
    let columns = [];  // from the right, so that units stay units when the number gets longer
    const place = (strip, digit) => { strip.style.translate = `0 ${-digit * 10}%`; };
    const draw = animate => {
      const text = Array.from(format(value)).reverse();
      spoken.textContent = format(value);
      text.forEach((char, i) => {
        const isDigit = /^[0-9]$/.test(char);
        let c = columns[i];
        if (!c || c.isDigit !== isDigit) {
          const node = make('span', isDigit ? 'tu-odometer-digit' : '');
          c = { node, isDigit, strip: null };
          if (isDigit) {
            c.strip = make('span');
            c.strip.append(...Array.from('0123456789', d => { const n = make('span'); n.textContent = d; return n; }));
            node.append(c.strip);
          }
          if (columns[i]) columns[i].node.replaceWith(node); else wheels.prepend(node);
          columns[i] = c;
          if (animate) node.animate([{ opacity: 0 }, { opacity: 1 }], { duration: MOTION.odometer.duration / 2 });
        }
        if (!isDigit) { c.node.textContent = char; return; }
        const from = getComputedStyle(c.strip).translate;
        c.strip.getAnimations().forEach(a => a.cancel());
        place(c.strip, char);
        if (animate) {
          c.strip.animate([{ translate: from === 'none' ? '0 0' : from }, { translate: `0 ${-char * 10}%` }],
            { duration: MOTION.odometer.duration, delay: i * MOTION.odometer.stagger, easing: OUT, fill: 'backwards' });
        }
      });
      columns.splice(text.length).forEach(c => c.node.remove());
    };
    draw(false);
    return {
      set(n) { if (n !== value) { value = n; draw(!reduced()); } },
      get value() { return value; },
      destroy() { el.textContent = format(value); },
    };
  });

  /* ---------- 19. text decode ---------- */
  // <span data-tu="decode">Evening train</span>  Letters shuffle, then settle from the start of the line to its end.
  // Its own letters mixed with numbers and signs, so it works in every alphabet. set(text) decodes into something new.
  const decode = part('decode', (el, options, on) => {
    const spoken = make('span', 'tu-sr'), shown = make('span');
    let text = el.textContent, watch = null, started = 0, last = 0;
    shown.setAttribute('aria-hidden', 'true');
    spoken.textContent = shown.textContent = text;
    el.replaceChildren(spoken, shown);
    const run = loop((dt, now) => {
      const D = MOTION.decode, t = (now - started) / D.duration, letters = Array.from(text);
      if (t >= 1 || !el.isConnected) { shown.textContent = text; return false; }
      if (now - last < D.step) return true;
      last = now;
      const pool = letters.filter(c => c.trim()).concat(...'0123456789#%&@$*+=?!/<>'), done = Math.floor(letters.length * t * t);
      shown.textContent = letters.map((c, i) => (i < done || !c.trim() ? c : pool[Math.floor(Math.random() * pool.length)])).join('');
      return true;
    });
    const play = () => {
      if (watch) { watch.disconnect(); watch = null; }
      if (reduced()) { shown.textContent = text; return; }
      started = performance.now();
      last = 0;
      run.start();
    };
    if ((options.on ?? el.dataset.on) !== 'call') {
      watch = new IntersectionObserver(seen => { if (seen.some(x => x.isIntersecting)) play(); });
      watch.observe(el);
    }
    return {
      play,
      set(next) { text = String(next); spoken.textContent = text; play(); },
      destroy() { if (watch) watch.disconnect(); run.stop(); el.textContent = text; },
    };
  });

  /* ---------- 20. drag lift ---------- */
  // <ul data-tu="lift"><li>…<button data-grip aria-label="Move Evening train">⠿</button></li>…</ul>
  // Dragged by its grip, a row lifts off the list and the others make room. Arrow keys on the grip move it too.
  // tu:move is sent with { item, from, to } once the row has its new place in the page.
  const lift = part('lift', (el, options, on) => {
    el.classList.add('tu-lift');
    let held = null;
    const rows = () => Array.from(el.children);
    const land = (item, from, to) => {
      const list = rows().filter(n => n !== item);
      el.insertBefore(item, list[to] || null);
      emit(el, 'move', { item, from, to });
    };
    // settles the row and puts it in its new place in one go, so nothing jumps
    const drop = async cancelled => {
      const h = held;
      held = null;
      if (cancelled) { h.to = h.from; h.boxes.forEach(b => { b.el.style.translate = ''; }); }
      const target = h.boxes[h.to], own = h.boxes[h.from];
      const end = h.to > h.from ? target.bottom - own.bottom : target.top - own.top;
      h.item.dataset.state = 'landing';
      h.item.style.translate = `0 ${end}px`;
      await Promise.allSettled(h.item.getAnimations().map(a => a.finished));
      el.dataset.still = '';
      h.boxes.forEach(b => { b.el.style.translate = ''; });
      delete h.item.dataset.state;
      delete el.dataset.lifting;
      if (h.to !== h.from) land(h.item, h.from, h.to);
      void el.offsetHeight;  // the places count before motion is allowed again
      delete el.dataset.still;
      h.grip.focus({ preventScroll: true });
    };
    on(el, 'pointerdown', e => {
      const grip = e.target.closest('[data-grip]');
      if (!grip || held || 'lifting' in el.dataset || e.button !== 0 || !e.isPrimary) return;
      const item = rows().find(n => n.contains(grip)), boxes = rows().map(n => {
        const r = n.getBoundingClientRect();
        return { el: n, top: r.top, bottom: r.bottom, middle: (r.top + r.bottom) / 2 };
      });
      const from = rows().indexOf(item);
      const next = boxes[from + 1], before = boxes[from - 1], own = boxes[from];
      const gap = next ? next.top - own.bottom : before ? own.top - before.bottom : 0;
      held = { id: e.pointerId, item, grip, boxes, from, to: from, y: e.clientY, step: own.bottom - own.top + gap };
      grip.setPointerCapture(e.pointerId);
      item.dataset.state = 'lifted';
      el.dataset.lifting = '';
      e.preventDefault();
    });
    on(el, 'pointermove', e => {
      if (!held || e.pointerId !== held.id) return;
      const h = held, own = h.boxes[h.from], first = h.boxes[0], last = h.boxes[h.boxes.length - 1];
      const by = clamp(e.clientY - h.y, first.top - own.top - 12, last.bottom - own.bottom + 12);
      h.item.style.translate = `0 ${by}px`;
      const top = own.top + by, bottom = own.bottom + by;
      h.to = h.from;
      h.boxes.forEach((b, i) => {
        if (i > h.from && bottom > b.middle) h.to = Math.max(h.to, i);
        if (i < h.from && top < b.middle) h.to = Math.min(h.to, i);
      });
      h.boxes.forEach((b, i) => {
        if (i === h.from) return;
        const move = i > h.from && i <= h.to ? -h.step : i < h.from && i >= h.to ? h.step : 0;
        b.el.style.translate = move ? `0 ${move}px` : '';
      });
    });
    on(el, 'pointerup', e => { if (held && e.pointerId === held.id) drop(false); });
    on(el, 'pointercancel', e => { if (held && e.pointerId === held.id) drop(true); });
    on(el, 'keydown', e => {
      const grip = e.target.closest('[data-grip]');
      if (!grip) return;
      if (held) { if (e.key === 'Escape') { e.preventDefault(); drop(true); } return; }
      const by = { ArrowUp: -1, ArrowDown: 1 }[e.key];
      if (!by || 'lifting' in el.dataset) return;
      e.preventDefault();
      const list = rows(), item = list.find(n => n.contains(grip)), from = list.indexOf(item), to = from + by;
      if (to < 0 || to >= list.length) return;
      const was = new Map(list.map(n => [n, n.getBoundingClientRect().top]));
      land(item, from, to);
      grip.focus();
      if (reduced()) return;
      for (const n of [item, list[to]]) {
        n.animate([{ translate: `0 ${was.get(n) - n.getBoundingClientRect().top}px` }, { translate: '0 0' }],
          { duration: MOTION.duration.base * MOTION.lift.pace, easing: OUT });
      }
    });
    return { destroy() { el.classList.remove('tu-lift'); } };
  });

  /* ---------- 21. avatar fan-out ---------- */
  // <div class="tu-fan" data-tu="fan"><img …><img …>…</div>  A stack of pictures that spreads under the mouse, on focus or on a tap.
  const fan = part('fan', (el, options, on) => {
    const count = el.children.length;
    el.style.setProperty('--tu-fan-count', count);
    Array.from(el.children).forEach((n, i) => {
      n.style.setProperty('--tu-fan-i', i);
      n.style.setProperty('--tu-fan-side', count > 1 ? (i / (count - 1)) * 2 - 1 : 0);  // -1 at one end, 1 at the other
    });
    const set = open => {
      if (open === (el.dataset.state === 'open')) return;
      if (open) el.dataset.state = 'open'; else delete el.dataset.state;
      emit(el, open ? 'open' : 'close');
    };
    let touched = false;
    on(el, 'pointerenter', e => { if (e.pointerType !== 'touch') set(true); });
    on(el, 'pointerleave', e => { if (e.pointerType !== 'touch' && !el.matches(':focus-within')) set(false); });
    on(el, 'pointerdown', e => { touched = e.pointerType === 'touch'; });
    on(el, 'click', e => {
      if (!touched) return;
      const was = el.dataset.state === 'open';
      if (!was) { e.preventDefault(); e.stopPropagation(); }  // the first tap only opens it
      if (!was || !e.target.closest('a, button')) set(!was);
    }, { capture: true });
    on(el, 'focusin', () => { if (!touched) set(true); });
    on(el, 'focusout', e => { if (!el.contains(e.relatedTarget)) set(false); });
    on(document, 'pointerdown', e => { if (!el.contains(e.target)) set(false); });
    return { open: () => set(true), close: () => set(false) };
  });

  /* ---------- 22. toast stack ---------- */
  // TobiUI.toast('12 songs deleted', { action: 'Undo', onAction: bringBack })
  // New messages push the older ones back. The stack opens under the mouse, on focus or on a tap, and waits while it is open.
  let stack = null;
  const toasts = [];
  const arrange = () => {
    const T = MOTION.toast, open = stack.dataset.state === 'open';
    let up = 0;
    toasts.forEach((t, i) => {  // the newest comes first
      const hidden = i >= T.show && !open;
      t.el.style.zIndex = String(100 - i);
      t.el.style.translate = open ? `0 ${-up}px` : `0 ${-i * T.peek}px`;
      t.el.style.scale = open ? '1' : String(1 - Math.min(i, T.show) * T.shrink);
      t.el.style.opacity = hidden ? '0' : '1';
      t.el.inert = hidden;
      up += t.el.offsetHeight + 8;
    });
    stack.style.height = toasts.length ? `${open ? up : toasts[0].el.offsetHeight + (Math.min(toasts.length, T.show) - 1) * T.peek}px` : '0';
  };
  const openStack = open => {
    if (!stack || open === (stack.dataset.state === 'open')) return;
    if (open) stack.dataset.state = 'open'; else delete stack.dataset.state;
    for (const t of toasts) if (open) t.hold(); else t.go();
    arrange();
  };
  const makeStack = () => {
    stack = make('div', 'tu-toasts');
    stack.setAttribute('role', 'status');
    stack.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch') openStack(true); });
    stack.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch' && !stack.matches(':focus-within')) openStack(false); });
    stack.addEventListener('click', () => { if (toasts.length > 1) openStack(true); });
    stack.addEventListener('focusin', () => openStack(true));
    stack.addEventListener('focusout', e => { if (!stack.contains(e.relatedTarget)) openStack(false); });
    document.addEventListener('pointerdown', e => { if (!stack.contains(e.target)) openStack(false); }, { capture: true });
  };
  const toast = (text, { action = '', onAction = null, time = MOTION.toast.time } = {}) => {
    if (!stack) makeStack();
    const home = Array.from(document.querySelectorAll('dialog[open]')).pop() || document.body;  // over an open dialog too
    if (stack.parentNode !== home) home.append(stack);
    const el = make('div', 'tu-toast'), words = make('span');
    words.textContent = text;
    el.append(words);
    let timer = 0, left = time, since = 0, gone = false;
    const self = {
      el,
      hold() { if (!timer) return; clearTimeout(timer); timer = 0; left -= performance.now() - since; },
      go() { if (timer || gone || !time) return; since = performance.now(); timer = setTimeout(close, Math.max(left, 1200)); },
    };
    const close = (sideways = 0) => {
      if (gone) return;
      gone = true;
      clearTimeout(timer);
      const hadFocus = el.contains(document.activeElement);
      toasts.splice(toasts.indexOf(self), 1);
      const s = getComputedStyle(el), way = reduced() ? s.translate : sideways ? `${sideways * 120}% ${s.translate.split(' ')[1] || 0}` : `0 60%`;
      el.inert = true;
      el.animate([{ opacity: s.opacity, translate: s.translate }, { opacity: 0, translate: way }],
        { duration: MOTION.duration.base * MOTION.toast.pace, easing: IN, fill: 'forwards' }).onfinish = () => el.remove();
      if (hadFocus && !stack.contains(document.activeElement)) openStack(false);
      if (!toasts.length) openStack(false);
      arrange();
    };
    if (action) {
      const b = make('button');
      b.type = 'button';
      b.textContent = action;
      b.addEventListener('click', e => { e.stopPropagation(); if (gone) return; if (onAction) onAction(); close(); });
      el.append(b);
    }
    // pushed aside to dismiss
    let grab = null;
    el.addEventListener('pointerdown', e => { if (!e.target.closest('button') && e.isPrimary) grab = { id: e.pointerId, x: e.clientX, by: 0 }; });
    el.addEventListener('pointermove', e => {
      if (!grab || e.pointerId !== grab.id || gone) return;
      grab.by = e.clientX - grab.x;
      if (Math.abs(grab.by) < 6) return;
      el.setPointerCapture(e.pointerId);
      el.style.transition = 'none';
      el.style.translate = `${grab.by}px ${el.style.translate.split(' ')[1] || 0}`;
    });
    const release = () => {
      if (!grab) return;
      const by = grab.by;
      grab = null;
      el.style.transition = '';
      if (Math.abs(by) > 70) close(Math.sign(by)); else arrange();
    };
    el.addEventListener('pointerup', release);
    el.addEventListener('pointercancel', release);
    stack.prepend(el);
    toasts.unshift(self);
    arrange();
    el.animate([{ opacity: 0, translate: reduced() ? '0 0' : '0 100%' }, { opacity: 1, translate: '0 0' }],
      { duration: MOTION.duration.slow * MOTION.toast.pace, easing: OUT });
    if (stack.dataset.state !== 'open') self.go();
    return { close: () => close(), el };
  };

  /* ---------- 23. swipe actions ---------- */
  // <div class="tu-swipe" data-tu="swipe"><div class="tu-swipe-row">Song</div>
  //   <div class="tu-swipe-actions"><button>Share</button><button class="tu-danger">Delete</button></div></div>
  let openSwipe = null;
  const swipe = part('swipe', (el, options, on) => {
    const row = el.querySelector('.tu-swipe-row'), actions = el.querySelector('.tu-swipe-actions');
    const sign = getComputedStyle(el).direction === 'rtl' ? 1 : -1;  // which way the row moves to open
    let held = null, isOpen = false, dragged = false;
    const width = () => actions.offsetWidth;
    const s = { x: 0, v: 0 };  // how far it is open, and how fast that changes
    const draw = () => { row.style.translate = s.x ? `${(sign * s.x).toFixed(2)}px 0` : ''; };
    const run = loop(dt => {
      const goal = isOpen ? width() : 0;
      for (let i = 0; i < 4; i++) springStep(s, goal, MOTION.swipe.stiffness, MOTION.swipe.damping, dt / 4);
      const still = Math.abs(s.x - goal) < 0.2 && Math.abs(s.v) < 4;
      if (still) { s.x = goal; s.v = 0; }
      draw();
      return !still;
    });
    const set = open => {
      if (open && openSwipe && openSwipe !== control) openSwipe.close();
      const changed = open !== isOpen;
      isOpen = open;
      if (open) { el.dataset.state = 'open'; openSwipe = control; } else { delete el.dataset.state; if (openSwipe === control) openSwipe = null; }
      if (reduced()) { s.x = open ? width() : 0; s.v = 0; draw(); } else run.start();  // springs past and back
      if (changed) emit(el, open ? 'open' : 'close');
    };
    on(row, 'pointerdown', e => {
      if (e.button !== 0 || !e.isPrimary) return;
      dragged = false;
      held = { id: e.pointerId, x: e.clientX, from: isOpen ? width() : 0, now: isOpen ? width() : 0, v: 0, lx: e.clientX, t: e.timeStamp };
    });
    on(row, 'pointermove', e => {
      if (!held || e.pointerId !== held.id) return;
      const by = (e.clientX - held.x) * sign;
      if (!dragged) {
        if (Math.abs(by) < 6) return;
        dragged = true;
        row.setPointerCapture(e.pointerId);
        run.stop();
      }
      const w = width(), x = held.from + by;
      held.now = x < 0 ? 0 : x > w ? w + (x - w) * 0.25 : x;  // resists past the buttons
      held.v = (e.clientX - held.lx) * sign / Math.max(1, e.timeStamp - held.t);
      held.lx = e.clientX;
      held.t = e.timeStamp;
      s.x = held.now;
      draw();
    });
    const release = e => {
      if (!held || e.pointerId !== held.id) return;
      const h = held;
      held = null;
      if (!dragged) return;
      const flick = e.timeStamp - h.t < 80 && Math.abs(h.v) > 0.4;
      s.v = flick ? clamp(h.v * 1000, -1200, 1200) : 0;  // it leaves the finger at the finger's speed
      set(flick ? h.v > 0 : h.now > width() * (h.from ? 1 - MOTION.swipe.open : MOTION.swipe.open));
    };
    on(row, 'pointerup', release);
    on(row, 'pointercancel', release);
    on(row, 'dragstart', e => e.preventDefault());
    on(row, 'click', e => {
      if (!dragged && !isOpen) return;
      if (!dragged) set(false);  // a tap on an open row closes it
      dragged = false;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, { capture: true });
    on(row, 'click', e => { if (e.target.closest('[data-actions]')) set(true); });  // the same without swiping
    on(actions, 'focusin', () => set(true));  // reached with the keyboard
    on(actions, 'click', e => { if (e.target.closest('button, a')) set(false); });
    on(el, 'focusout', e => { if (isOpen && e.relatedTarget && !el.contains(e.relatedTarget)) set(false); });
    on(el, 'keydown', e => { if (e.key === 'Escape' && isOpen) { e.stopPropagation(); set(false); } });
    on(document, 'pointerdown', e => { if (isOpen && !el.contains(e.target)) set(false); });
    const control = { open: () => set(true), close: () => set(false), get isOpen() { return isOpen; }, destroy() { set(false); run.stop(); s.x = 0; draw(); } };
    return control;
  });

  /* ---------- 24. checkmark draw ---------- */
  // <label class="tu-check" data-tu="check"><input type="checkbox"> Learn the chorus</label>
  const check = part('check', el => {
    const input = el.querySelector('input');
    const svg = makeSvg('svg', { viewBox: '0 0 28 28', 'aria-hidden': 'true' });
    svg.append(makeSvg('rect', { x: 1.5, y: 1.5, width: 25, height: 25, rx: 8 }), makeSvg('path', { d: 'M8 14.6l4.2 4.2L20.4 10', pathLength: 1 }));
    input.after(svg);
    return { destroy() { svg.remove(); } };
  });

  /* ---------- 25. carousel depth ---------- */
  // <div class="tu-carousel" data-tu="carousel" tabindex="0" role="group" aria-label="Covers"><div><img …></div>…</div>
  // An ordinary sideways scroller that stops on each item; the item in the middle stands in front, over the
  // edges of its neighbours, which turn away and blur a little.
  const carousel = part('carousel', (el, options, on) => {
    const list = () => Array.from(el.children);
    let index = -1, waiting = 0;
    const draw = () => {
      waiting = 0;
      const C = MOTION.carousel, items = list(), flat = reduced(), middle = el.scrollLeft + el.clientWidth / 2;
      let best = 0, near = Infinity;
      const places = items.map(n => (n.offsetLeft + n.offsetWidth / 2 - middle) / n.offsetWidth);
      items.forEach((n, i) => {
        const d = places[i], face = n.firstElementChild, far = Math.min(Math.abs(d), 1.5) / 1.5;
        if (Math.abs(d) < near) { near = Math.abs(d); best = i; }
        n.style.zIndex = String(10 - Math.round(Math.min(Math.abs(d), 9)));
        // on the item's child, so that turning it doesn't move the places where the scroll stops
        face.style.transform = flat ? '' : `translateX(${(-d * C.pull * n.offsetWidth).toFixed(1)}px) perspective(700px) rotateY(${(-clamp(d, -1, 1) * C.turn).toFixed(2)}deg) scale(${(1 - far * (1 - C.scale)).toFixed(4)})`;
        face.style.opacity = flat ? '' : (1 - far * C.dim).toFixed(3);
        face.style.filter = flat || far < 0.02 ? '' : `blur(${(far * C.blur).toFixed(1)}px)`;
      });
      if (best !== index) {
        const first = index < 0;
        index = best;
        items.forEach((n, i) => { if (i === best) n.setAttribute('aria-current', 'true'); else n.removeAttribute('aria-current'); });
        if (!first) emit(el, 'change', { index });
      }
    };
    const later = () => { if (!waiting) waiting = requestAnimationFrame(draw); };
    const room = () => {  // enough on both sides for the first and last item to reach the middle
      const items = list();
      if (!items.length) return;
      el.style.setProperty('--tu-carousel-side', `${Math.max(0, (el.clientWidth - items[0].offsetWidth) / 2)}px`);
      later();
    };
    const go = (i, { smooth = true } = {}) => {
      const n = list()[clamp(i, 0, list().length - 1)];
      el.scrollTo({ left: n.offsetLeft + n.offsetWidth / 2 - el.clientWidth / 2, behavior: smooth && !reduced() ? 'smooth' : 'auto' });
    };
    const next = () => go(index + 1), previous = () => go(index - 1);
    on(el, 'scroll', later, { passive: true });
    on(el, 'keydown', e => {
      const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!by || e.target !== el) return;
      e.preventDefault();
      go(index + by);
    });
    on(el, 'click', e => {  // pressing one at the side brings it to the middle
      const i = list().findIndex(n => n.contains(e.target));
      if (i >= 0 && i !== index) { e.preventDefault(); e.stopPropagation(); go(i); }
    }, { capture: true });
    const watch = new ResizeObserver(room);
    watch.observe(el);
    room();
    draw();
    return {
      go, next, previous, refresh: draw, get index() { return index; },
      destroy() { watch.disconnect(); cancelAnimationFrame(waiting); list().forEach(n => { n.style.zIndex = ''; Object.assign(n.firstElementChild.style, { transform: '', opacity: '', filter: '' }); }); },
    };
  });

  /* ---------- what leaves the list (26) ---------- */
  // A copy of an element that looks the same anywhere on the page, in a layer over everything else.
  const lookAlike = (from, to) => {
    const a = getComputedStyle(from), b = getComputedStyle(to), other = [];
    for (const p of a) {
      if (/^(transition|animation|-webkit-(transition|animation)|will-change)/.test(p)) continue;
      const v = a.getPropertyValue(p);
      if (v !== b.getPropertyValue(p)) other.push([p, v]);
    }
    for (const [p, v] of other) to.style.setProperty(p, v);
    to.removeAttribute('id');
    Array.from(from.children).forEach((n, i) => lookAlike(n, to.children[i]));
  };
  // a see-through row takes the colour of what it lies on
  const solidColour = el => {
    let under = el;
    while (under && /^(transparent|rgba\(.*, 0\))$/.test(getComputedStyle(under).backgroundColor)) under = under.parentElement;
    return under ? getComputedStyle(under).backgroundColor : '';
  };
  const takeOff = el => {
    const box = el.getBoundingClientRect(), layer = make('div', 'tu-flight'), body = make('div'), copy = el.cloneNode(true);
    layer.setAttribute('aria-hidden', 'true');
    layer.inert = true;
    body.append(copy);
    layer.append(body);
    (el.closest('dialog[open]') || document.body).append(layer);
    lookAlike(el, copy);
    Object.assign(copy.style, { position: 'absolute', inset: '0', margin: '0', boxSizing: 'border-box', width: '100%', height: '100%' });
    copy.style.backgroundColor = solidColour(el);
    Object.assign(body.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px`, boxShadow: 'var(--tu-shadow)' });
    return { layer, body, copy, box };
  };
  const clear = layer => {
    layer.animate([{ opacity: getComputedStyle(layer).opacity }, { opacity: 0 }], { duration: MOTION.duration.fast, fill: 'forwards' }).onfinish = () => layer.remove();
  };

  // Speeding up along the ground away from us: its size and its distance to the horizon both go with 1 / distance.
  // With blur (px on the screen, at the horizon) it also goes out of focus and fades all the way, not only at the end.
  const recede = (far, blur = 0) => Array.from({ length: 41 }, (_, i) => {
    const t = i / 40, scale = 1 / (1 + (1 / far - 1) * t * t);
    if (blur) {  // the blur shrinks with the row, so it is made larger by as much
      return { transform: `scale(${scale.toFixed(5)})`, opacity: (((scale - far) / (1 - far)) ** 0.6).toFixed(3), filter: `blur(${Math.min(24, blur * (1 - scale) / scale).toFixed(2)}px)` };
    }
    return { transform: `scale(${scale.toFixed(5)})`, opacity: clamp((scale - far) * 10, 0, 1).toFixed(3) };  // lost in the haze at the end
  });
  const toHorizon = (el, back) => {
    const { layer, body, box } = takeOff(el), { duration, far } = MOTION.horizon;
    const x = global.innerWidth / 2, y = Math.max(24, box.top + box.height / 2 - Math.max(120, global.innerHeight * 0.35));
    body.style.transformOrigin = `${x - box.left}px ${y - box.top}px`;  // the vanishing point
    const frames = recede(far);
    const run = body.animate(back ? frames.reverse() : frames, { duration, fill: 'both' });
    const done = run.finished.then(() => layer.remove(), () => {});
    return { done, stop: () => clear(layer) };
  };

  // Cuts a w × h box into pieces, each the ground nearest to one of the points (a Voronoi diagram).
  const cut = (w, h, points) => points.map((p, i) => {
    let shape = [[0, 0], [w, 0], [w, h], [0, h]];
    points.forEach((q, j) => {
      if (i === j) return;
      const nx = q[0] - p[0], ny = q[1] - p[1], limit = (q[0] * q[0] + q[1] * q[1] - p[0] * p[0] - p[1] * p[1]) / 2;
      const side = v => v[0] * nx + v[1] * ny - limit, kept = [];
      shape.forEach((a, k) => {
        const b = shape[(k + 1) % shape.length], da = side(a), db = side(b);
        if (da <= 0) kept.push(a);
        if (da * db < 0) kept.push([a[0] + (b[0] - a[0]) * da / (da - db), a[1] + (b[1] - a[1]) * da / (da - db)]);
      });
      shape = kept;
    });
    return shape;
  }).filter(shape => shape.length > 2);

  // Falls under gravity, turning a little, and breaks where its corner meets the bottom of the window. Each piece is
  // then a solid body of its own: it keeps the speed it had, gets a push from the blow, and bounces, turns and slides to rest.
  const toShatter = el => {
    const S = MOTION.shatter, { layer, body, copy, box } = takeOff(el), w = box.width, h = box.height, floor = global.innerHeight;
    const cx = box.left + w / 2, start = box.top + h / 2, way = Math.random() < 0.5 ? -1 : 1;
    const fallTime = Math.max(0.05, Math.sqrt(2 * Math.max(0, floor - box.bottom) / S.gravity));
    const spin = way * Math.min(0.17, 60 / w) / fallTime, hit = [way > 0 ? w : 0, h];
    const points = Array.from({ length: S.pieces }, (_, i) => {  // smaller pieces near the blow
      const x = i % 2 ? Math.random() : Math.random() ** 2 * 0.6;
      return [Math.abs(hit[0] - x * w), Math.random() * h];
    });
    const pieces = cut(w, h, points).map(shape => {
      const xs = shape.map(v => v[0]), ys = shape.map(v => v[1]), left = Math.min(...xs), top = Math.min(...ys);
      let area = 0, mx = 0, my = 0;
      shape.forEach((a, k) => {
        const b = shape[(k + 1) % shape.length], c = a[0] * b[1] - b[0] * a[1];
        area += c; mx += (a[0] + b[0]) * c; my += (a[1] + b[1]) * c;
      });
      const mid = Math.abs(area) < 0.5 ? [left, top] : [mx / area / 3, my / area / 3];
      const wide = Math.max(...xs) - left, high = Math.max(...ys) - top, node = make('div'), inside = copy.cloneNode(true), shade = make('i');
      Object.assign(node.style, { width: `${wide}px`, height: `${high}px`, visibility: 'hidden', transformOrigin: `${mid[0] - left}px ${mid[1] - top}px`,
        clipPath: `polygon(${shape.map(v => `${(v[0] - left).toFixed(1)}px ${(v[1] - top).toFixed(1)}px`).join(', ')})` });
      Object.assign(inside.style, { inset: `${-top}px auto auto ${-left}px`, width: `${w}px`, height: `${h}px` });
      shade.style.opacity = (0.03 + Math.random() * 0.13).toFixed(2);  // each catches the light a little differently
      node.append(inside, shade);
      layer.append(node);
      return { node, mid, from: [mid[0] - left, mid[1] - top], corners: shape.map(v => [v[0] - mid[0], v[1] - mid[1]]), ease: 12 / (wide * wide + high * high + 1) };
    });
    let y = start, v = 0, a = 0, broken = false, rest = 0;
    const smash = () => {
      broken = true;
      body.remove();
      const cos = Math.cos(a), sin = Math.sin(a), world = (px, py) => [cx + (px - w / 2) * cos - (py - h / 2) * sin, y + (px - w / 2) * sin + (py - h / 2) * cos];
      const blow = world(...hit), force = S.burst * Math.max(v, 600);
      for (const p of pieces) {
        [p.x, p.y] = world(...p.mid);
        const dx = p.x - blow[0], dy = p.y - blow[1] - 30, far = Math.hypot(dx, dy) || 1;
        const push = force * (0.5 + Math.random() * 0.8) * (0.35 + 0.65 * Math.exp(-far / (w * 0.4)));
        p.a = a;
        p.vx = -spin * (p.y - y) + dx / far * push;
        p.vy = v + spin * (p.x - cx) + dy / far * push;
        p.spin = spin + (Math.random() - 0.5) * 16;
        p.node.style.visibility = '';
      }
      layer.dataset.state = 'broken';
    };
    const settle = (p, dt) => {
      p.vy += S.gravity * dt;
      p.x += p.vx * dt; p.y += p.vy * dt; p.a += p.spin * dt;
      const cos = Math.cos(p.a), sin = Math.sin(p.a);
      let deep = 0;
      for (const [px, py] of p.corners) {
        const rx = px * cos - py * sin, ry = px * sin + py * cos, under = p.y + ry - floor;
        if (under <= 0) continue;
        deep = Math.max(deep, under);
        const down = p.vy + p.spin * rx;
        if (down <= 0) continue;
        // the floor pushes back at this corner, and rubs along it
        const push = (1 + (down > 90 ? S.bounce : 0)) * down / (1 + rx * rx * p.ease);
        p.vy -= push; p.spin -= rx * push * p.ease;
        const along = p.vx - p.spin * ry, rub = clamp(along / (1 + ry * ry * p.ease), -S.friction * push, S.friction * push);
        p.vx -= rub; p.spin += ry * rub * p.ease;
      }
      p.y -= deep;
    };
    const place = (node, x, top, turn) => { node.style.transform = `translate(${x.toFixed(2)}px, ${top.toFixed(2)}px) rotate(${turn.toFixed(4)}rad)`; };
    let finish;
    const done = new Promise(r => { finish = r; });
    const run = loop(dt => {
      const time = dt / S.pace, steps = Math.max(1, Math.ceil(time * 240)), part = time / steps;
      for (let i = 0; i < steps; i++) {
        if (broken) { for (const p of pieces) settle(p, part); continue; }
        v += S.gravity * part; y += v * part; a += spin * part;
        if (y + Math.abs(Math.sin(a)) * w / 2 + Math.cos(a) * h / 2 >= floor) smash();
      }
      if (!broken) { place(body, 0, y - start, a); return true; }
      for (const p of pieces) place(p.node, p.x - p.from[0], p.y - p.from[1], p.a);
      rest += time * 1000;
      layer.style.opacity = clamp((S.rest - rest) / 300, 0, 1);
      if (rest < S.rest) return true;
      layer.remove();
      finish();
      return false;
    });
    run.start();
    return { done, stop: () => { run.stop(); clear(layer); finish(); } };
  };

  /* ---------- 26. delete collapse ---------- */
  // await TobiUI.collapse(row).play()  The row folds shut like a letter and the ones below move up. Then remove it,
  // or keep it for Undo: restore() unfolds it again.
  // Other ways to go: horizon, within and shatter, with <li data-look="horizon"> or TobiUI.collapse(row, { look: 'shatter' }).
  const collapse = part('collapse', (el, options) => {
    let shut = false, turn = 0, flight = null;
    // the row's place in the list closes up, or opens again
    const gap = async (closing, duration) => {
      const s = getComputedStyle(el), look = el.getAttribute('style') || '', full = { height: `${el.offsetHeight}px` }, none = { height: '0px' };
      for (const p of ['paddingTop', 'paddingBottom', 'marginTop', 'marginBottom', 'borderTopWidth', 'borderBottomWidth']) { full[p] = s[p]; none[p] = '0px'; }
      Object.assign(el.style, { visibility: 'hidden', overflow: 'clip', boxSizing: 'border-box', minHeight: '0' });
      el.inert = true;
      const run = el.animate(closing ? [full, none] : [none, full], { duration, easing: 'cubic-bezier(.45, 0, .2, 1)', fill: 'both' });
      await run.finished;
      return () => { if (closing) el.style.display = 'none'; run.cancel(); el.setAttribute('style', look); el.inert = false; };
    };
    const fly = async (closing, look) => {
      if (flight) { flight.stop(); flight = null; }
      const time = MOTION[look].gap;
      if (closing) {
        const mine = flight = look === 'horizon' ? toHorizon(el) : toShatter(el);
        mine.done.then(() => { if (flight === mine) flight = null; });
        (await gap(true, time))();  // the list is ready before the row is out of sight
        return;
      }
      const back = look === 'horizon' ? toHorizon(el, true) : null;
      const show = await gap(false, time);
      if (back) await back.done;
      show();
      if (!back) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: MOTION.duration.base });
    };
    const move = async closing => {
      const mine = ++turn, C = MOTION.collapse;
      el.style.display = '';
      if (reduced()) {
        await el.animate(closing ? [{ opacity: 1 }, { opacity: 0 }] : [{ opacity: 0 }, { opacity: 1 }], { duration: MOTION.duration.base }).finished;
        return mine === turn;
      }
      const way = options.look || el.dataset.look;
      if (way === 'horizon' || way === 'shatter') return fly(closing, way);
      const style = getComputedStyle(el), h = el.offsetHeight, w = el.offsetWidth;
      const margin = [style.marginTop, style.marginBottom], shadow = el.cloneNode(true);
      shadow.querySelectorAll('[id]').forEach(n => n.removeAttribute('id'));
      shadow.removeAttribute('id');
      for (const p of ['display', 'padding', 'border', 'borderRadius', 'background', 'gridTemplateColumns', 'columnGap', 'alignItems']) shadow.style[p] = style[p];
      Object.assign(shadow.style, { boxSizing: 'border-box', width: `${w}px`, height: `${h}px`, margin: '0', position: 'absolute', left: '0' });
      // two halves, hinged on the row's top and bottom edges, meeting in the middle
      const box = make('div', 'tu-fold'), halves = [make('div'), make('div')];
      halves.forEach((half, i) => {
        const copy = i ? shadow : shadow.cloneNode(true);
        copy.style.top = i ? `${-h / 2}px` : '0';
        half.style.height = `${h / 2}px`;
        half.append(copy, make('i'));  // the <i> is the shade that falls on it
        box.append(half);
      });
      box.setAttribute('aria-hidden', 'true');
      // or the row goes off to a horizon inside its own place
      const scene = make('div', 'tu-within');
      if (way === 'within') {
        Object.assign(shadow.style, { top: '0', transformOrigin: '50% 50%' });
        scene.append(shadow);
        scene.style.height = `${h}px`;
        scene.setAttribute('aria-hidden', 'true');
      }
      const kept = Array.from(el.childNodes), look = el.getAttribute('style') || '';
      el.replaceChildren(way === 'within' ? scene : box);
      el.inert = true;
      Object.assign(el.style, { display: 'block', position: 'relative', padding: '0', border: '0', background: 'none', boxShadow: 'none', overflow: 'clip', minHeight: '0' });
      const finish = async anims => {
        await Promise.allSettled(anims.map(a => a.finished));
        if (closing) el.style.display = 'none';
        anims.forEach(a => a.cancel());
        el.replaceChildren(...kept);
        el.setAttribute('style', look);
        el.inert = false;
        return mine === turn;
      };
      if (way === 'within') {
        const W = MOTION.within, late = W.duration * 0.55, total = Math.max(W.duration, late + W.gap);
        const anims = [
          shadow.animate(recede(W.far, W.blur), { duration: W.duration, endDelay: total - W.duration, fill: 'both' }),
          el.animate([{ height: `${h}px`, marginTop: margin[0], marginBottom: margin[1] }, { height: '0px', marginTop: '0px', marginBottom: '0px' }],
            { delay: late, duration: W.gap, endDelay: total - late - W.gap, easing: 'cubic-bezier(.45, 0, .2, 1)', fill: 'both' }),
        ];
        if (!closing) for (const a of anims) { a.currentTime = total; a.playbackRate = -1; }  // Undo is the same film backwards
        return finish(anims);
      }
      const steps = Array.from({ length: 13 }, (_, i) => i / 12), order = closing ? steps : steps.slice().reverse();
      const time = { duration: C.duration, easing: 'cubic-bezier(.45, 0, .4, 1)', fill: 'both' };
      // the height follows the halves as they are seen, further away and so a little shorter, so they always just touch
      const anims = [el.animate(order.map(t => {
        const a = t * Math.PI / 2, c = Math.cos(a) * 600 / (600 + h / 2 * Math.sin(a));
        return { height: `${h * c}px`, marginTop: `${parseFloat(margin[0]) * c}px`, marginBottom: `${parseFloat(margin[1]) * c}px` };
      }), time)];
      const angle = (deg, i) => ({ transform: `perspective(600px) rotateX(${i ? deg : -deg}deg)` });
      halves.forEach((half, i) => {
        anims.push(half.animate(closing ? [angle(0, i), angle(90, i)] : [angle(90, i), angle(0, i)], time));
        anims.push(half.lastChild.animate(closing ? [{ opacity: 0 }, { opacity: 0.35 }] : [{ opacity: 0.35 }, { opacity: 0 }], time));
      });
      return finish(anims);
    };
    let work = Promise.resolve();
    // one after the other: an Undo pressed while it folds unfolds it right after
    const queue = closing => (work = work.then(async () => {
      if (shut === closing) return;
      shut = closing;
      await move(closing);
      if (closing) el.style.display = 'none';
      emit(el, closing ? 'collapsed' : 'restored');
    }));
    return { play: () => queue(true), restore: () => queue(false) };
  });

  /* ---------- setting up ---------- */
  const PARTS = { toggle, hold, magnetic, tabs, handoff, progress, menu, search, tilt, heart,
    pulse, expand, icons, rubber, reveal, stage,
    wipe, odometer, decode, lift, fan, swipe, check, carousel, collapse };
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

  global.TobiUI = { version: '1.7.1', motion: MOTION, init, get, reduced, toast, ...PARTS };
})(window);
