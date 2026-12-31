// Publishes the built viewer (web/dist) to the repository's gh-pages branch, which GitHub Pages serves.
// The branch holds one commit, replaced on every run, so the repository does not grow with each update.
// Usage: npm run build && node scripts/deploy.mjs      (needs push rights on origin)
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const dist = resolve(web, 'dist');
if (!existsSync(join(dist, 'index.html')) || !existsSync(join(dist, 'data/areas.json'))) throw new Error('no build in web/dist: run npm run build first');
const git = (cwd, ...args) => execFileSync('git', args, { cwd, encoding: 'utf8' }).trim();
const remote = git(web, 'remote', 'get-url', 'origin');
const source = git(web, 'rev-parse', '--short', 'HEAD');
const tmp = mkdtempSync(join(tmpdir(), 'pages-'));
try {
  cpSync(dist, tmp, { recursive: true });
  const guide = resolve(web, '../docs/landmarks');      // the landmark guide, served at /landmarks/
  if (existsSync(join(guide, 'index.html'))) cpSync(guide, join(tmp, 'landmarks'), { recursive: true });
  const shops = resolve(web, '../docs/shops');         // the guide to the shops and restaurants, served at /shops/
  if (existsSync(join(shops, 'index.html'))) cpSync(shops, join(tmp, 'shops'), { recursive: true });
  const quays = resolve(web, '../docs/quays');         // the report on how the quays were drawn, served at /quays/
  if (existsSync(join(quays, 'index.html'))) cpSync(quays, join(tmp, 'quays'), { recursive: true });
  const guides = resolve(web, '../docs/guide');        // the guides' front page and one guide per arrondissement, at /guide/
  if (existsSync(join(guides, 'index.html'))) cpSync(guides, join(tmp, 'guide'), { recursive: true });
  writeFileSync(join(tmp, '.nojekyll'), '');          // serve the files as they are
  git(tmp, 'init', '-q', '-b', 'gh-pages');
  git(tmp, 'add', '-A');
  git(tmp, 'commit', '-q', '-m', `Built viewer from ${source}`);
  git(tmp, 'push', '-q', '--force', remote, 'gh-pages');
  console.log(`published ${source} to gh-pages`);
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
