// A short film of the built viewer, cut from several scenes: each a scripted flight of its own, at its own day, hour
// and weather, rendered frame by frame (the street life moves by the film's clock, not by the time the capture takes)
// and joined with cross-fades. Usage:
//   node scripts/film.mjs <scenes.json> <out.mp4> [area]        DIST=<folder> PORT=<port> ONLY=<scene name> STILLS=<dir>
// scenes.json: { "fps": 30, "size": [1280, 720], "fade": 0.6, "scenes": [ { "name": "...", "when": "sat-1030",
//   "sky": "clear,green", "keys": [[t, x, y, h, tx, ty, th], ...] } ] }
// A key is the camera's place and what it looks at, at t seconds into the scene: x east and y north of the map's
// origin in metres, h above the ground at that place (th above the ground at the place looked at). The scene lasts
// as long as its last key says; scenes overlap by `fade` seconds where one fades into the next, and a scene with
// "cut": true starts on a plain cut; one with "heights": "map" gives h and th above the map's origin (the ground at
// place de la République), for a flight low over water or under a bridge. STILLS=<dir> writes the first, middle and last frame of each scene as pictures
// and no film: for looking at the framing before the long render. ffmpeg must be on the path.
import { execFileSync, spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [file, out, area = 'paris'] = process.argv.slice(2);
const spec = JSON.parse(readFileSync(resolve(file), 'utf8'));
const FPS = spec.fps ?? 30, [W, H] = spec.size ?? [1280, 720], FADE = spec.fade ?? 0.6;
const scenes = spec.scenes.filter((s) => !process.env.ONLY || process.env.ONLY.split(',').includes(s.name));
const stills = process.env.STILLS ? resolve(process.env.STILLS) : null;
if (stills) mkdirSync(stills, { recursive: true });
const PORT = Number(process.env.PORT || 4188), dir = mkdtempSync(join(tmpdir(), 'film-'));
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const parts = [];
try {
  for (const [k, sc] of scenes.entries()) {
    const context = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
    const page = await context.newPage();
    page.on('pageerror', (e) => console.error(`[${sc.name}]`, String(e)));
    const q = new URLSearchParams({ area, fly: 'film', shot: '1', veil: '0', sound: 'off' });
    if (sc.when) q.set('when', sc.when);
    if (sc.sky) q.set('sky', sc.sky);
    for (const [key, v] of new URLSearchParams(sc.query || '')) q.set(key, v);
    await page.goto(`http://localhost:${PORT}/?${q}`);
    await page.waitForFunction(() => typeof window.__flyKeys === 'function' && window.__state?.ready === true, null, { timeout: 180000 });
    // heights above the ground become heights in the map's frame
    // (a scene with "heights": "map" gives them in the map's frame already: over a river or under a bridge the
    // ground under the camera is the streets' sheet or the deck, not the water)
    const keys = sc.heights === 'map' ? sc.keys
      : await page.evaluate((ks) => ks.map(([t, x, y, h, tx, ty, th]) => [t, x, y, window.__groundAt(x, y) + h, tx, ty, window.__groundAt(tx, ty) + th]), sc.keys);
    await page.evaluate((ks) => { window.__flyKeys(ks); window.__flyTime(0); }, keys);
    const at = async (t) => {
      await page.evaluate((v) => window.__flyTime(v), t);
      await page.waitForFunction(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(window.__state.settled >= 2)))), null, { timeout: 120000 });
    };
    const seconds = sc.keys.at(-1)[0], n = Math.round(seconds * FPS);
    await at(0);
    await page.waitForTimeout(1500);                       // the first cells' textures and the trees' leaves
    if (stills) {
      for (const [tag, t] of [['a', 0], ['b', seconds / 2], ['c', seconds]]) { await at(t); await page.screenshot({ path: join(stills, `${String(k).padStart(2, '0')}_${sc.name}_${tag}.png`) }); }
      await context.close();
      continue;
    }
    const part = join(dir, `${String(k).padStart(2, '0')}.mp4`);
    const ff = spawn('ffmpeg', ['-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', 'pipe:0', '-y', '-an', '-r', String(FPS),
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', part], { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise((res, rej) => ff.on('close', (c) => (c ? rej(new Error(`ffmpeg exited ${c}`)) : res())));
    for (let i = 0; i < n; i++) {
      await at(i / FPS);
      const buf = await page.screenshot({ type: 'jpeg', quality: 96 });
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    await done;
    await context.close();
    parts.push({ part, seconds: n / FPS, cut: !!sc.cut });
    console.log(`${sc.name}: ${n} frames`);
  }
  if (!stills && parts.length) {
    // one filter graph: each scene fades into the next (xfade), or is cut in where the scene says so
    const args = ['-y', '-loglevel', 'error'];
    for (const p of parts) args.push('-i', p.part);
    let graph = '', last = '[0:v]', length = parts[0].seconds;
    for (let i = 1; i < parts.length; i++) {
      const d = parts[i].cut ? 1 / FPS : FADE, name = `[v${i}]`;
      graph += `${last}[${i}:v]xfade=transition=fade:duration=${d.toFixed(3)}:offset=${(length - d).toFixed(3)}${name};`;
      last = name; length += parts[i].seconds - d;
    }
    // the film itself fades up from paper and down to it
    graph += `${last}fade=t=in:st=0:d=0.5:color=0xf4efe4,fade=t=out:st=${(length - 0.7).toFixed(3)}:d=0.7:color=0xf4efe4[out]`;
    args.push('-filter_complex', graph, '-map', '[out]', '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-r', String(FPS), resolve(out));
    execFileSync('ffmpeg', args, { stdio: 'inherit' });
    console.log(`${out}: ${length.toFixed(1)} s, ${parts.length} scene(s)`);
  }
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
  rmSync(dir, { recursive: true, force: true });
}
