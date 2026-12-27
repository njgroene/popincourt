// A ride on the métro, as a few seconds of drawing: the platform of the station left behind, seen from across
// the tracks; a train stands in it, pulls out into the tunnel, and the wall behind it shows the station's name.
// Then the page goes back to paper and the walker comes up elsewhere. It is drawn here, in the map's ink and
// washes: a plain train of no particular make, no livery, no signs but the station's name and the line's number.

const PAPER = '#f4efe4', INK = '#3c455d', ACCENT = '#b5482f';
const WALL = '#ece5d3', CEILING = '#d8d0bd', FLOOR = '#d3cbb7', PIT = '#676c7c', NEAR = '#ddd5c2';
const BODY = '#e9e2cf', BAND = '#8496aa', GLASS = '#cfdde3', UNDER = '#4b5163';
const CARS = 5;
const T_IN = 0.25, T_WAIT = 0.45, T_RUN = 1.75, T_SEEN = 0.35, T_OUT = 0.35;    // seconds: fade in, stand, pull out, the empty platform, fade to paper

function car(c: CanvasRenderingContext2D, x: number, y: number, len: number, u: number, last: boolean) {
  const h = 34 * u, r = 2.2 * u;
  c.lineWidth = 0.45 * u; c.strokeStyle = INK; c.lineJoin = 'round';
  c.fillStyle = UNDER; c.fillRect(x + 3 * u, y + h - 0.5 * u, len - 6 * u, 3.6 * u);             // the frame under the floor
  for (const f of [0.14, 0.26, 0.74, 0.86]) { c.beginPath(); c.arc(x + len * f, y + h + 3.4 * u, 2.3 * u, 0, 7); c.fill(); }
  c.beginPath(); c.roundRect(x, y, len, h, [r * 1.6, r * 1.6, r * 0.5, r * 0.5]); c.fillStyle = BODY; c.fill(); c.stroke();
  c.save(); c.beginPath(); c.roundRect(x, y, len, h, [r * 1.6, r * 1.6, r * 0.5, r * 0.5]); c.clip();
  c.fillStyle = BAND; c.fillRect(x, y + h * 0.66, len, h * 0.2);
  c.fillStyle = 'rgba(60,69,93,0.10)'; c.fillRect(x, y, len, h * 0.09);                          // the roof's edge
  c.restore();
  const door = 7.2 * u, win = h * 0.34, wy = y + h * 0.2;
  const doors = [0.2, 0.5, 0.8].map((f) => x + len * f - door / 2);
  c.fillStyle = GLASS;
  let from = x + 3.2 * u;                                                                       // windows between the doors
  for (const d of [...doors, x + len - 3.2 * u + 1.6 * u]) {
    const to = d - 1.6 * u;
    if (to - from > 3 * u) { c.beginPath(); c.roundRect(from, wy, to - from, win, 0.8 * u); c.fill(); c.stroke(); }
    from = d + door + 1.6 * u;
  }
  for (const d of doors) {                                                                      // a pair of leaves, a pane in each
    c.fillStyle = BODY; c.beginPath(); c.rect(d, y + h * 0.13, door, h * 0.82); c.fill(); c.stroke();
    c.beginPath(); c.moveTo(d + door / 2, y + h * 0.13); c.lineTo(d + door / 2, y + h * 0.95); c.stroke();
    c.fillStyle = GLASS;
    for (const k of [0, 1]) { c.beginPath(); c.roundRect(d + 0.8 * u + k * (door / 2), wy, door / 2 - 1.6 * u, win * 1.25, 0.6 * u); c.fill(); c.stroke(); }
  }
  if (last) { c.fillStyle = ACCENT; for (const f of [0.3, 0.74]) { c.beginPath(); c.arc(x + 1.6 * u, y + h * f, 0.9 * u, 0, 7); c.fill(); } }
}

const unit = (w: number, h: number) => Math.min(h / 100, w / 110);

function scene(c: CanvasRenderingContext2D, w: number, h: number, station: string, line: string, to: string, run: number) {
  // The scene is 100 units tall. On an upright phone it is a band across the screen, so that more than one
  // car shows: the vault's colour goes on above it and the platform's below.
  const u = unit(w, h), top = (h - 100 * u) * 0.45;
  c.fillStyle = CEILING; c.fillRect(0, 0, w, h);
  c.fillStyle = NEAR; c.fillRect(0, top + 81 * u, w, h);
  c.save(); c.translate(0, Math.round(top));
  c.fillStyle = WALL; c.fillRect(0, 0, w, 81 * u);
  // the far wall's tiles, laid like bricks
  c.strokeStyle = 'rgba(60,69,93,0.13)'; c.lineWidth = Math.max(1, 0.12 * u);
  c.beginPath();
  for (let j = 0, y = 9 * u; y < 63 * u; y += 3.6 * u, j++) {
    c.moveTo(0, y); c.lineTo(w, y);
    for (let x = (j % 2) * 3.6 * u; x < w; x += 7.2 * u) { c.moveTo(x, y); c.lineTo(x, y + 3.6 * u); }
  }
  c.stroke();
  // the vault overhead
  c.fillStyle = CEILING; c.beginPath(); c.moveTo(0, 0); c.lineTo(w, 0); c.lineTo(w, 13 * u); c.quadraticCurveTo(w / 2, 3 * u, 0, 13 * u); c.closePath(); c.fill();
  c.strokeStyle = INK; c.lineWidth = 0.4 * u; c.beginPath(); c.moveTo(w, 13 * u); c.quadraticCurveTo(w / 2, 3 * u, 0, 13 * u); c.stroke();
  // the station's name on the wall, above the train's roof
  c.font = `bold ${6 * u}px Georgia,serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
  const pw = Math.min(w * 0.8, c.measureText(station).width + 9 * u), px = w * 0.46 - pw / 2, py = 21 * u;
  c.fillStyle = INK; c.beginPath(); c.roundRect(px, py, pw, 11 * u, 0.8 * u); c.fill();
  c.strokeStyle = PAPER; c.lineWidth = 0.3 * u; c.beginPath(); c.roundRect(px + 0.9 * u, py + 0.9 * u, pw - 1.8 * u, 9.2 * u, 0.5 * u); c.stroke();
  c.fillStyle = PAPER; c.fillText(station, w * 0.46, py + 5.8 * u, pw - 5 * u);
  // empty frames on the wall, seen once the train has left
  for (const f of [0.3, 0.52]) {
    c.fillStyle = '#e2dac6'; c.strokeStyle = INK; c.lineWidth = 0.4 * u;
    c.beginPath(); c.rect(w * f, 43 * u, 18 * u, 13 * u); c.fill(); c.stroke();
    c.strokeStyle = 'rgba(60,69,93,0.25)'; c.beginPath(); c.rect(w * f + 1.2 * u, 44.2 * u, 15.6 * u, 10.6 * u); c.stroke();
  }
  // the far platform, with two benches against the wall
  c.fillStyle = FLOOR; c.fillRect(0, 63 * u, w, 5 * u);
  c.strokeStyle = INK; c.lineWidth = 0.4 * u; c.beginPath(); c.moveTo(0, 63 * u); c.lineTo(w, 63 * u); c.stroke();
  for (const f of [0.12, 0.72]) {
    c.fillStyle = BAND; c.beginPath(); c.roundRect(w * f, 58.2 * u, 13 * u, 1.6 * u, 0.5 * u); c.fill(); c.stroke();
    c.beginPath(); c.moveTo(w * f + 1.5 * u, 59.8 * u); c.lineTo(w * f + 1.5 * u, 63 * u); c.moveTo(w * f + 11.5 * u, 59.8 * u); c.lineTo(w * f + 11.5 * u, 63 * u); c.stroke();
  }
  // the track
  c.fillStyle = PIT; c.fillRect(0, 68 * u, w, 13 * u);
  c.strokeStyle = 'rgba(244,239,228,0.5)'; c.lineWidth = 0.35 * u; c.beginPath(); c.moveTo(0, 77.2 * u); c.lineTo(w, 77.2 * u); c.moveTo(0, 79 * u); c.lineTo(w, 79 * u); c.stroke();
  // the train: its front stands at the tunnel's mouth, and it leaves to the right
  const len = 62 * u, gap = 1.6 * u, front = w * 0.9 + run;
  for (let i = 0; i < CARS; i++) {
    const x = front - (i + 1) * len - i * gap;
    if (x < w && x + len > 0) car(c, x, 40.5 * u, len, u, i === CARS - 1);
  }
  // the tunnel it runs into
  const dark = c.createLinearGradient(w * 0.86, 0, w, 0);
  dark.addColorStop(0, 'rgba(46,50,64,0)'); dark.addColorStop(0.45, 'rgba(46,50,64,0.92)'); dark.addColorStop(1, 'rgba(46,50,64,1)');
  c.fillStyle = dark; c.fillRect(w * 0.86, 13 * u, w * 0.14 + 1, 68 * u);
  // the platform the walker stands on, with its edge strip
  c.fillStyle = NEAR; c.fillRect(0, 81 * u, w, 19 * u + h);
  c.strokeStyle = INK; c.lineWidth = 0.5 * u; c.beginPath(); c.moveTo(0, 81 * u); c.lineTo(w, 81 * u); c.stroke();
  c.strokeStyle = 'rgba(244,239,228,0.9)'; c.lineWidth = 1.3 * u; c.setLineDash([1.3 * u, 1.3 * u]); c.beginPath(); c.moveTo(0, 84 * u); c.lineTo(w, 84 * u); c.stroke(); c.setLineDash([]);
  // where to: the line's number and the stop
  c.font = `italic bold ${4.4 * u}px Georgia,serif`;
  const text = `to ${to}`, tw = c.measureText(text).width, bx = w / 2 - (tw + 9 * u) / 2;
  c.fillStyle = INK; c.beginPath(); c.arc(bx + 3.4 * u, 92.5 * u, 3.4 * u, 0, 7); c.fill();
  c.fillStyle = PAPER; c.font = `bold ${(line.length > 2 ? 3 : 4) * u}px Georgia,serif`; c.fillText(line, bx + 3.4 * u, 92.7 * u);
  c.fillStyle = INK; c.font = `italic bold ${4.4 * u}px Georgia,serif`; c.textAlign = 'left'; c.fillText(text, bx + 9 * u, 92.7 * u, w - bx - 10 * u);
  c.restore();
}

/** Play the departure from `station` on `line` towards `to`. `covered` is called once the page is plain paper
 *  (the moment to move the walker); the drawing then fades away over the street. `?ride=<seconds>` freezes it. */
export function departure(station: string, line: string, to: string, covered: () => void) {
  const held = new URLSearchParams(location.search).get('ride'), freeze = held === null ? null : Number(held);
  const el = document.createElement('canvas');
  el.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;z-index:8;transition:opacity .45s;touch-action:none';
  document.body.appendChild(el);
  for (const t of ['touchstart', 'touchmove', 'touchend', 'pointerdown', 'mousedown', 'click']) el.addEventListener(t, (e) => { e.stopPropagation(); e.preventDefault(); });
  const dpr = Math.min(window.devicePixelRatio || 1, 2), c = el.getContext('2d')!;
  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const end = T_IN + T_WAIT + T_RUN + T_SEEN + T_OUT;
  let t0 = 0, done = false;
  const frame = (now: number) => {
    if (!t0) t0 = now;
    const t = freeze ?? (now - t0) / 1000;
    const w = (el.width = Math.round(window.innerWidth * dpr)), h = (el.height = Math.round(window.innerHeight * dpr));
    const moving = Math.max(0, Math.min(T_RUN, t - T_IN - T_WAIT));
    // the whole train has to pass: it gathers speed all the way
    const far = w + CARS * 63.6 * unit(w, h), run = still ? (t > end / 2 ? far : 0) : far * (moving / T_RUN) ** 2;
    scene(c, w, h, station, line, to, run);
    const veil = Math.max(1 - t / T_IN, (t - (end - T_OUT)) / T_OUT, 0);
    if (veil > 0) { c.globalAlpha = Math.min(1, veil); c.fillStyle = PAPER; c.fillRect(0, 0, w, h); c.globalAlpha = 1; }
    if (t >= end && !done && freeze === null) {
      done = true;
      covered();
      setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 480); }, 140);
      return;
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
