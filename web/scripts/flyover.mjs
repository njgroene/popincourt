// Renders the scripted flight (?fly=1) frame by frame into a WebM, with the encoder that ships with Playwright.
// Usage: node scripts/flyover.mjs <out dir> video|stills [fps]   (the built viewer must be served on 127.0.0.1:4173)
import { chromium } from 'playwright';
import { homedir } from 'node:os';
import { readdirSync } from 'node:fs';
import { spawn } from 'node:child_process';
const [out, mode, fpsArg] = process.argv.slice(2);
const CACHE = `${homedir()}/Library/Caches/ms-playwright`;
const FFMPEG = process.env.FFMPEG || `${CACHE}/${readdirSync(CACHE).find((d) => d.startsWith('ffmpeg-'))}/ffmpeg-mac`;
const FPS = Number(fpsArg || 30);
const b = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const p = await (await b.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 })).newPage();
const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
await p.goto('http://127.0.0.1:4173/?fly=1&shot=1');
await p.waitForFunction(() => typeof window.__flyTime === 'function', null, { timeout: 60000 }); await p.evaluate(() => window.__flyTime(0));
await p.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
const DUR = await p.evaluate(() => window.__flyDuration);   // the flight is the area's own (config/areas/<name>.yaml)
const at = async (t) => {
  await p.evaluate((t) => window.__flyTime(t), t);
  // wait until the cells around the new position are loaded and two frames have been drawn with them
  await p.waitForFunction(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(window.__state.settled >= 2)))), null, { timeout: 60000 });
};
if (mode === 'stills') {
  for (const t of [1, 4, 10, 16, 22, 27, 31, 35, 39, 43, 47, 51, 56, 59]) { await at(t); await p.screenshot({ path: `${out}/t${String(t).padStart(2, '0')}.png` }); }
} else {
  // FFMPEG=ffmpeg MP4=1 encodes H.264 (needs a full ffmpeg); otherwise VP9 with the encoder Playwright ships
  const mp4 = !!process.env.MP4;
  const enc = mp4 ? ['-c:v', 'libx264', '-preset', 'slow', '-crf', '25', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', `${out}/flyover.mp4`]
    : ['-c:v', 'libvpx-vp9', '-crf', '33', '-b:v', '4500k', '-deadline', 'good', '-cpu-used', '3', '-row-mt', '1', '-threads', '8', '-pix_fmt', 'yuv420p', `${out}/flyover.webm`];
  const ff = spawn(FFMPEG, ['-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', 'pipe:0', '-y', '-an', '-r', String(FPS), ...enc], { stdio: ['pipe', 'inherit', 'inherit'] });
  ff.on('exit', (c) => { if (c) { console.log('ffmpeg exited', c); process.exit(1); } });
  const n = DUR * FPS;
  for (let i = 0; i <= n; i++) {
    await at(i / FPS);
    const buf = await p.screenshot({ type: 'jpeg', quality: 95 });
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    if (i % 150 === 0) console.log('frame', i, '/', n);
  }
  ff.stdin.end();
  await new Promise((r) => ff.on('close', r));
}
console.log('errors:', errs);
await b.close();
