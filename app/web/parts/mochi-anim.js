// Mochi's body and moods. Part of the window's scripts (index.html loads them in order; they share one global scope).
// mochiFigure(mood) draws Mochi (a round mochi with two little soft arms) as an SVG whose parts css/mochi.css animates:
//   idle: breathing and blinking · joy: bouncing, eyes closed tight (> <) · surprised: a little jump, round eyes,
//   arms up · cheer: clapping, happy closed eyes · sign: holding up a sign with both arms (the message is on it).
// The colours are the --mochi-* design tokens.
let mochiN = 0;
const MOCHI_MOODS = ['joy', 'surprised', 'cheer'];
function mochiFace(mood) {
  if (mood === 'joy' || mood === 'sign') return `<g class="m-eyes"><path d="M80 94l14 8-14 8"/><path d="M160 94l-14 8 14 8"/></g>
    <path class="m-mouth open" d="M108 114q12 14 24 0z"/>`;
  if (mood === 'surprised') return `<g class="m-eyes"><circle cx="94" cy="100" r="9"/><circle cx="146" cy="100" r="9"/>
    <circle class="m-glint" cx="97" cy="97" r="3"/><circle class="m-glint" cx="149" cy="97" r="3"/></g>
    <ellipse class="m-mouth open" cx="120" cy="120" rx="6" ry="7"/>`;
  if (mood === 'sorry') return `<g class="m-eyes"><ellipse cx="94" cy="104" rx="6" ry="7"/><ellipse cx="146" cy="104" rx="6" ry="7"/>
    <path class="m-arc" d="M82 92l20-7"/><path class="m-arc" d="M158 92l-20-7"/></g>
    <path class="m-mouth line" d="M110 122q10-8 20 0"/>`;
  if (mood === 'cheer') return `<g class="m-eyes"><path class="m-arc" d="M84 104q10-12 20 0"/><path class="m-arc" d="M136 104q10-12 20 0"/></g>
    <path class="m-mouth open" d="M104 112q16 20 32 0z"/>`;
  return `<g class="m-eyes"><ellipse cx="94" cy="100" rx="6" ry="8"/><ellipse cx="146" cy="100" rx="6" ry="8"/></g>
    <path class="m-mouth line" d="M110 114q10 9 20 0"/>`;
}
function mochiFigure(mood = 'idle') {
  const g = 'mg' + (++mochiN);
  return `<svg class="mochi-fig ${mood}" viewBox="0 0 240 200" aria-hidden="true">
    <defs><radialGradient id="${g}" cx="50%" cy="35%" r="70%"><stop offset="0" class="ms1"/><stop offset=".7" class="ms2"/><stop offset="1" class="ms3"/></radialGradient></defs>
    <ellipse class="m-ground" cx="120" cy="186" rx="78" ry="10"/>
    <g class="m-all">
      <path class="m-body" d="M120 46C174 46 208 86 210 138C211 174 182 184 120 184C58 184 29 174 30 138C32 86 66 46 120 46Z" fill="url(#${g})"/>
      <ellipse class="m-shine" cx="92" cy="70" rx="22" ry="9" transform="rotate(-18 92 70)"/>
      <g class="m-face">${mochiFace(mood)}</g>
      <ellipse class="m-blush" cx="72" cy="124" rx="13" ry="7"/><ellipse class="m-blush" cx="168" cy="124" rx="13" ry="7"/>
      <ellipse class="m-arm m-arm-l" cx="40" cy="150" rx="20" ry="13" fill="url(#${g})"/>
      <ellipse class="m-arm m-arm-r" cx="200" cy="150" rx="20" ry="13" fill="url(#${g})"/>
    </g></svg>`;
}
// changes the mood of a figure already on screen
function mochiMood(fig, mood) {
  fig.setAttribute('class', `mochi-fig ${mood}`);
  fig.querySelector('.m-face').innerHTML = mochiFace(mood);
}
// a mood for a message: mostly joy, cheering or surprise; sometimes the message on a sign
function mochiPickMood() {
  return Math.random() < 0.3 ? 'sign' : MOCHI_MOODS[Math.floor(Math.random() * MOCHI_MOODS.length)];
}
