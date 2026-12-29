// The number of a métro line in its ink disc, wherever it is shown: on the map, on the sheet of lines, under the
// train. The digits are set by their ink, not by the line of text they stand on, so that they sit in the middle
// of the disc whatever their shape; and in a face with figures of one height, which Georgia's are not (its 2 is
// short and its 9 hangs below the line, and no setting by the text line centres both).

/** The inks of the lines one can board at a station, in the order the station lists them: the map draws each line
 *  in its ink and the strip under it shows the same disc. They are the map's own washes, not any operator's
 *  colours: a line is known by its number, which stands on its disc at each end. */
export const LINE_INKS = ['#b5482f', '#2f5f8a', '#5d7a3a', '#8a4f7d', '#b07c16', '#2e7f7a', '#6b5a48'];

const FACE = '"Times New Roman", Times, "Noto Serif", "Liberation Serif", serif';

/** Draw the disc of radius `r` round (cx, cy) on a canvas, with the line's number in it. */
export function lineDisc(c: CanvasRenderingContext2D, ref: string, cx: number, cy: number, r: number, fill: string, ink: string) {
  c.save();
  c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = fill; c.fill();
  c.font = `bold ${r * (ref.length > 2 ? 0.85 : ref.length > 1 ? 1.15 : 1.3)}px ${FACE}`;
  c.textAlign = 'left'; c.textBaseline = 'alphabetic';
  const m = c.measureText(ref);      // the ink runs from x - left to x + right, and from y - ascent to y + descent
  c.fillStyle = ink;
  c.fillText(ref, cx - (m.actualBoundingBoxRight - m.actualBoundingBoxLeft) / 2, cy + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
  c.restore();
}

/** The same disc as an element of the page, `size` CSS pixels across. */
export function lineDiscElement(ref: string, size: number, fill: string, ink: string): HTMLCanvasElement {
  const el = document.createElement('canvas'), k = Math.min(window.devicePixelRatio || 1, 3);
  el.width = el.height = Math.round(size * k);
  el.style.cssText = `flex:none;width:${size}px;height:${size}px`;
  el.className = 'disc';
  el.setAttribute('role', 'img'); el.setAttribute('aria-label', `line ${ref}`);
  lineDisc(el.getContext('2d')!, ref, el.width / 2, el.height / 2, el.width / 2, fill, ink);
  return el;
}
