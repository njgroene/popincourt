// A press on a control that counts even while another finger rests on the screen. The walking thumb is such a
// finger, and a tap made beside it never becomes a click: so a touch is taken from its own down and up, and
// only the mouse and the keyboard from the click.
let last = -1e9;   // when a touch was last taken, on any control

export function onTap(el: HTMLElement, fn: () => void) {
  let down: { id: number; x: number; y: number } | null = null;
  el.addEventListener('pointerdown', (e) => { if (e.pointerType !== 'mouse') down = { id: e.pointerId, x: e.clientX, y: e.clientY }; });
  el.addEventListener('pointerup', (e) => {
    const d = down;
    down = null;
    if (d && e.pointerId === d.id && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 14) { last = performance.now(); fn(); }   // not a drag of the sheet
  });
  el.addEventListener('pointercancel', () => { down = null; });
  // a lone touch would send a click as well, and by then something else may lie under the finger: it is not sent,
  // and one that comes all the same is not counted
  el.addEventListener('touchend', (e) => { if (e.cancelable) e.preventDefault(); });
  el.addEventListener('click', () => { if (performance.now() - last > 700) fn(); });
}
