// A quiet way into the guides from the viewer: a "Guide" link at the end of the seasons' row, top left. The guides
// (docs/guide, written by pipeline/arrguide.py) stand beside the demo on GitHub Pages at guide/; the link shows itself
// only when that folder is served next to this build, so a local build without it shows nothing.
export function guideLink(base: string): void {
  const row = document.querySelector('#sky .seasons');
  if (!row) return;
  const a = document.createElement('a');
  a.id = 'guide';
  a.href = `${base}guide/`;
  a.textContent = 'Guide';
  a.title = 'The guides: each arrondissement, its notable sites and everything made by hand';
  a.hidden = true;
  row.appendChild(a);
  fetch(`${base}guide/index.html`, { cache: 'no-cache' })
    .then((r) => (r.ok ? r.text() : ''))
    .then((t) => { a.hidden = !t.includes('popincourt-guide'); })   // a dev server answers any path with the viewer itself
    .catch(() => {});
}
