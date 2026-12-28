// A short film of the built viewer from one place. Usage:
//   QUERY='walk=walker_a,child' node scripts/clip.mjs <out.mp4> <area> x:y:yaw:pitch[:eye[:fov]] [seconds]
// ffmpeg must be on the path.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [out, area, view, seconds = '8'] = process.argv.slice(2);
const [x, y, yaw, pitch, eye, fov] = view.split(':');
const PORT = Number(process.env.PORT || 4189), dir = mkdtempSync(join(tmpdir(), 'clip-'));
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const q = new URLSearchParams({ area, x, y, yaw, pitch, shot: 1 });
  if (eye) q.set('eye', eye);
  if (fov) q.set('fov', fov);
  for (const [k, v] of new URLSearchParams(process.env.QUERY || '')) q.set(k, v);
  const size = { width: 960, height: 600 };
  const context = await browser.newContext({ viewport: size, recordVideo: { dir, size } });
  const page = await context.newPage();
  page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text()); });
  const t0 = Date.now();
  await page.goto(`http://localhost:${PORT}/?${q}`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
  await page.waitForTimeout(1500);
  const lead = (Date.now() - t0) / 1000;                     // the film starts with the page: cut what came before the scene stood
  await page.waitForTimeout(Number(seconds) * 1000);
  const fps = await page.evaluate(() => 1000 / window.__state.frameMs);
  await context.close();
  const webm = join(dir, readdirSync(dir).find((f) => f.endsWith('.webm')));
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-ss', lead.toFixed(2), '-i', webm, '-t', seconds, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', resolve(out)]);
  console.log(`${out}: ${seconds} s, the page ran at ${fps.toFixed(0)} frames a second`);
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
  rmSync(dir, { recursive: true, force: true });
}
