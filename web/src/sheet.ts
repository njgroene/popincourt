// A design sheet: every design of a trade's shopfronts side by side, front-on, drawn by the viewer's own
// facade shader on flat walls. Served by `vite` only (sheet.html is not part of the build); scripts/sheet.mjs
// takes the pictures. ?trades or ?galleries for those sets, &arcade for a single 3.9 m bay.
// ?mode=day|night|shut, ?cols=4, ?scale=56 (pixels a metre), ?bays=3, ?only=7, &ruler for a 10 cm grid with a heavier line every metre.
import * as pc from 'playcanvas';
import { FAR, Look, PAPER } from './look';

/** The bakery fronts, in the order of the shader's table (look.ts: BK_A, BK_B, BK_C): name, what sets it apart,
 *  the name lettered on its fascia in the sheet, the letters (0 pale, 1 dark, 2 gilt: export.py BAKERY_LETTERS),
 *  and a period of building it is shown under. */
export const BAKERY: [string, string, string, number, number][] = [
  ['Grenat', 'garnet wood, amber fanlights and woven bread baskets', 'AU LEVAIN', 2, 1],
  ['Toile de lin', 'linen hood, walnut boards and two ranks of country loaves', 'PAIN DE CAMPAGNE', 0, 1],
  ['Céladon', 'celadon tiles, round corners and cakes on raised stands', 'PATISSERIE', 1, 4],
  ['Le moulin', 'blue joinery, striped festoons and a panelled door', 'LE MOULIN', 0, 2],
  ['Épis', 'honey mosaic and a frieze of gold ears over the bread', 'AUX EPIS', 1, 3],
  ['Fleur de sel', 'white wood, a coral bonnet over each window and fruit tarts', 'FLEUR DE SEL', 1, 3],
  ['Laiton', 'ink-black glass, brass sunbursts and a double door', 'BOULANGERIE', 2, 4],
  ['Les halles', 'bottle-green frames, diamond lights and a tiled dado', 'PAIN DES HALLES', 0, 2],
  ['Pistache', 'pistachio stone, stepped corners and a plum border', 'PATISSERIE', 1, 5],
  ['Les vagues', 'cobalt faience, white wave band and a round door light', 'LA FOURNEE', 0, 5],
  ['Ruban', 'terracotta piers, luminous ribbon and a long pastry case', 'BOULANGERIE', 1, 6],
  ['Soleil', 'butter-yellow enamel, broad ochre stripes and low bread racks', 'LE SOLEIL', 1, 6],
  ['Comptoir', 'dark red tiles, a serving hatch and a cream trade blind', 'PAIN CHAUD', 0, 6],
  ['Clair de lune', 'plum stone, curved corners and opaline globe clusters', 'PATISSERIE', 0, 7],
  ['Brique', 'clay slats, orange folded shade and a glazed side door', 'LE FOUR', 0, 7],
  ['Verrière', 'thin steel grid and bread on long shelves', 'ARTISAN BOULANGER', 0, 8],
  ['Frêne', 'ash fins, a generous rounded opening and black cone lamps', 'PAIN AU LEVAIN', 1, 8],
  ['Guimauve', 'rose tiles, plum bonnet blinds and twin pastry shelves', 'PATISSERIE', 1, 8],
  ['Le jardin', 'olive shutters, painted wheat and deep fielded panels', 'LE JARDIN', 0, 3],
  ['Matin', 'white mosaic, blue canvas and a low scallop border', 'BON MATIN', 1, 8],
];

// The galleries (GA_JOIN, GA_HANG, GA_WORK in look.ts). The signs here are examples.
const GALLERY: typeof BAKERY = [
  ['Grand blanc', 'white walls and one broad, unframed canvas', 'GALERIE', 1, 8],
  ['Cabinet vert', 'bottle-green panels and two tiers of small oils', 'LE CABINET', 2, 1],
  ['Taille-douce', 'mounted prints above a sloping rack of sheets', 'ESTAMPES', 0, 3],
  ['Les fontes', 'bronzes on chalk plinths behind a single pane', 'LES FONTES', 1, 2],
  ['Argentique', 'a hanging line of black and white photographs', 'ARGENTIQUE', 0, 6],
  ['Fil de lumière', 'a bent neon tube against an aubergine wall', 'FIL', 0, 7],
  ['La moulure', 'stacks of mitred samples beside a framed painting', 'ENCADREMENT', 2, 2],
  ['Le marchand', 'gilt mouldings and landscapes under arched heads', 'TABLEAUX', 2, 1],
  ['La cour', 'a glazed carriage entrance and carved stone', 'LA COUR', 2, 1],
  ['Le pli', 'ash battens and a folded red slab on the floor', 'LE PLI', 1, 8],
  ['Marée basse', 'a wide seascape in a deep blue surround', 'MAREE BASSE', 0, 5],
  ['Terres roses', 'still lifes in rose bays with round corners', 'TERRES', 1, 4],
  ['Cadence', 'tall striped panels in a yellow frame', 'CADENCE', 1, 6],
  ['La forge', 'a steel grid and pale forms on dark stands', 'LA FORGE', 0, 5],
  ['Le verger', 'a landscape and a bronze in sage joinery', 'LE VERGER', 1, 3],
  ['La torsade', 'a twisting ochre column in a cobalt reveal', 'TORSADE', 0, 8],
];

const TRADES: typeof BAKERY = [
  ['Fleuriste', 'zinc pails of cut flowers', 'FLEURS', 0, 2],
  ['Librairie', 'full shelves and a box of second-hand books', 'LIBRAIRIE', 0, 1],
  ['Boucherie', 'a hanging rail and a marble slab', 'BOUCHERIE', 0, 3],
  ['Fromagerie', 'wheels and wedges', 'FROMAGERIE', 0, 2],
  ['Poissonnerie', 'silver fish on ice and blue tiles', 'POISSONNERIE', 0, 5],
  ['Primeur', 'stepped crates of fruit', 'PRIMEUR', 0, 1],
  ['Caviste', 'bottles with foil capsules', 'CAVE', 0, 3],
  ['Chocolaterie', 'ribboned ballotins', 'CONFISERIE', 0, 4],
  ['Tabac', 'a red lozenge against the pigeonholes', 'TABAC', 0, 6],
  ['Presse', 'illustrated covers on wire racks', 'PRESSE', 0, 4],
  ['Coiffeur', 'pier glasses and hydraulic chairs', 'COIFFURE', 0, 2],
  ['Opticien', 'three rows of spectacle frames', 'OPTIQUE', 0, 8],
  ['Prêt-à-porter', 'two dress forms on stands', 'MODE', 0, 2],
  ['Chaussures', 'ankle boots and low shoes', 'CHAUSSURES', 0, 5],
  ['Bijouterie', 'gold chains on velvet busts', 'BIJOUTERIE', 0, 3],
  ['Laverie', 'steel drums and glass portholes', 'LAVERIE', 0, 7],
  ['Banque', 'a recessed cash machine', 'BANQUE', 0, 7],
  ['Agence immobilière', 'cards hung on wires', 'IMMOBILIER', 0, 4],
  ['Téléphonie', 'illuminated screens on stands', 'TELEPHONIE', 0, 8],
  ['Épicerie', 'sliding doors and fruit boxes', 'EPICERIE', 0, 6],
  ['Cycles', 'steel frames and swept bars', 'CYCLES', 0, 3],
  ['Jouets', 'painted blocks and wooden trains', 'JOUETS', 0, 1],
  ['Décoration', 'floor lamp and settee', 'DECORATION', 0, 6],
  ['Parfumerie', 'flacons with faceted stoppers', 'PARFUMERIE', 0, 4],
];

type Font = { grid: number; cell: number; origin: number; glyphs: { c: string; w: number }[] };
const SPACING = 0.17, SPACE = 0.36;                       // pipeline/lettering.py
const BAY: [number, number][] = [[2.30, 0.22], [1.90, 0.12], [2.45, 0.12], [2.35, 0.14], [2.50, 0.16], [3.00, 0.24], [3.40, 0.34], [3.00, 0.28], [3.20, 0.36]];
const MARGIN = 0.55, SHOWN = 4.75, HEIGHT = 15, LETTER = [212, 222, 217];

class Batch {
  pos: number[] = []; nrm: number[] = []; col: number[] = []; uv0: number[] = []; uv1: number[] = []; idx: number[] = [];
  quad(x0: number, y0: number, x1: number, y1: number, z: number, col: number[], uv0: number[], uv1: number[]) {
    const n = this.pos.length / 3;
    this.pos.push(x0, y0, z, x1, y0, z, x1, y1, z, x0, y1, z);
    for (let i = 0; i < 4; i++) { this.nrm.push(0, 0, 1); this.col.push(...col); this.uv1.push(...uv1); }
    this.uv0.push(uv0[0], uv0[1], uv0[2], uv0[1], uv0[2], uv0[3], uv0[0], uv0[3]);
    this.idx.push(n, n + 1, n + 2, n, n + 2, n + 3);
  }
  mesh(device: pc.GraphicsDevice): pc.Mesh {
    const m = new pc.Mesh(device);
    m.setPositions(this.pos); m.setNormals(this.nrm); m.setColors32(new Uint8Array(this.col));
    m.setUvs(0, this.uv0); m.setUvs(1, this.uv1); m.setIndices(this.idx);
    m.update();
    return m;
  }
}

/** One building front with a shop: `bays` bays for the shop and one for the building's own door. */
function tile(b: Batch, font: Font | null, x: number, y: number, era: number, seed: number, bays: number, name: string, letters: number, row: number, code: number, arcade: boolean) {
  const h1 = arcade ? 6 : (seed * 37 + 5) % 256;
  const w = BAY[era][0] + (h1 % 4) * BAY[era][1], nb = bays + 1;
  // Two bays of 3.89 m, the shop and the house door. Period 2 at h1=6 fits exactly two.
  const U = arcade ? 8.875 : Math.floor((2 * MARGIN + nb * w + 0.3) * 16) / 16;
  let h2 = 16 * 4 + (seed % 16);                           // four upper floors
  while (h2 % nb !== nb - 1) h2 = 16 * 4 + ((h2 + 1) % 16);  // the building's door in the last bay
  const bw = (U - 2 * MARGIN) / nb, cut = MARGIN + bays * bw;
  const wall = (u0: number, u1: number, alpha: number, seg: number, r: number) =>
    b.quad(x + u0, y - 0.3, x + u1, y + SHOWN, 0, [era, h1, h2, alpha], [u0, -0.3, u1, SHOWN], [U + 512 * r, HEIGHT + 128 * seg]);
  wall(0, cut, code, 128 * bays, row);
  wall(cut, U, 255, 0, 0);
  b.quad(x - 0.4, y - 0.42, x + U + 0.4, y - 0.3, 0.02, [120, 0, 0, 255], [0, 0, 1, 1], [0, 0]);   // the pavement, edge on
  if (font && name) {
    const at = (c: string) => font.glyphs.findIndex((g) => g.c === c);
    const width = [...name].reduce((s, c) => s + (c === ' ' ? SPACE : font.glyphs[at(c)].w) + SPACING, -SPACING);
    const cap = Math.min(0.32, (bays * bw - 0.5) / width);
    let lx = x + MARGIN + (bays * bw - width * cap) / 2;
    const z0 = y + 3.7 - 0.47 - cap / 2, g = font.grid;
    for (const c of name) {
      if (c !== ' ') {
        const gi = at(c), cx = gi % g, cy = Math.floor(gi / g);
        b.quad(lx - font.origin * cap, z0 - font.origin * cap, lx + (font.cell - font.origin) * cap, z0 + (font.cell - font.origin) * cap, 0.03,
          [240, h1, h2, LETTER[letters]], [cx / g, cy / g, (cx + 1) / g, (cy + 1) / g], row ? [row, 8] : [0, 0]);
      }
      lx += ((c === ' ' ? SPACE : font.glyphs[at(c)].w) + SPACING) * cap;
    }
  }
  return U;
}

async function sheet() {
  const q = new URLSearchParams(location.search);
  const num = (k: string, d: number) => (q.has(k) ? Number(q.get(k)) : d);
  const mode = q.get('mode') ?? 'day', cols = num('cols', 4), scale = num('scale', 50), bays = num('bays', 0);
  const gallery = q.has('galleries'), arcade = q.has('arcade');
  const trades = q.has('trades');
  const designs = trades ? TRADES : gallery ? GALLERY : BAKERY;
  const only = q.has('only') ? [Number(q.get('only'))] : designs.map((_, i) => i);
  const canvas = document.getElementById('app') as HTMLCanvasElement;
  const device = await pc.createGraphicsDevice(canvas, { deviceTypes: ['webgl2'], antialias: false, alpha: false, depth: false, stencil: false });
  device.maxPixelRatio = 1;
  const options = new pc.AppOptions();
  options.graphicsDevice = device;
  options.componentSystems = [pc.RenderComponentSystem, pc.CameraComponentSystem];
  const app = new pc.AppBase(canvas);
  app.init(options);
  app.setCanvasFillMode(pc.FILLMODE_NONE);
  app.setCanvasResolution(pc.RESOLUTION_AUTO);

  const TW = num('tile', 14.4), TH = gallery || trades ? 6.85 : 6.3, rows = Math.ceil(only.length / cols);
  const PAD = 2.2, W = cols * TW + 2 * PAD, H = rows * TH + 0.4 + 2 * PAD;
  canvas.style.width = `${W * scale}px`; canvas.style.height = `${H * scale}px`;
  app.resizeCanvas(W * scale, H * scale);

  const camera = new pc.Entity('camera');
  camera.addComponent('camera', {
    projection: pc.PROJECTION_ORTHOGRAPHIC, orthoHeight: H / 2, nearClip: 0.15, farClip: FAR, clearColor: new pc.Color(1, 1, 1, 0),
  });
  camera.setPosition(W / 2, H / 2, num('far', 9));          // as far off as a walker across the street
  app.root.addChild(camera);
  const look = new Look(app, camera);
  const areas: { name: string }[] = await fetch(`${import.meta.env.BASE_URL}data/areas.json`).then((r) => r.json()).catch(() => []);
  const source = areas.length ? `data/${areas[0].name}/lettering.json` : 'sheet-lettering.json';
  const font: Font | null = await fetch(import.meta.env.BASE_URL + source).then((r) => r.ok ? r.json() : null).catch(() => null);
  if (font) look.setLettering(font);

  // the sky and the hour, as sky.ts and sun.ts would give them: a plain day, or night with every lamp lit
  const s = device.scope, night = mode === 'night';
  const black = new pc.Texture(device, { name: 'none', width: 1, height: 1, format: pc.PIXELFORMAT_R8, mipmaps: false, levels: [new Uint8Array(1)] });
  const set = (k: string, v: number | number[] | pc.Texture) => s.resolve(k).setValue(v);
  set('uFloodOn', 0);
  set('uAmbient', night ? [0.36, 0.42, 0.62] : [1, 1, 1]); set('uGlow', night ? 1 : 0); set('uHome', 0.3);
  set('uSkyLow', night ? [0.33, 0.38, 0.58] : [...PAPER]); set('uSkyHigh', night ? [0.17, 0.21, 0.40] : [...PAPER]); set('uSkyRef', [1, 1, 1]);
  set('uSeason', [0, 0, 0, 0]); set('uFx', [0, 0, 0, 0]); set('uCloud', [0, 0, 0]); set('uMoon', [0, 1, 0, 0]);
  set('uCamRot', [1, 0, 0, 0, 1, 0, 0, 0, 1]);
  set('uSun', [0.42, 0.80, 0.43, 0]); set('uSunTint', [1, 1, 1]);
  for (const k of ['uLights', 'uShade', 'uTreeShade', 'uFloods']) set(k, black);
  for (const k of ['uLightBox', 'uShadeBox', 'uShear']) set(k, [0, 0, 0, 0]);
  // Hours: one row per trade. On the other sheets place 1 is open, place 2 is shut.
  const px = new Uint8Array(256 * 4).fill(255);
  px.fill(0, 8, 12);
  if (trades) TRADES.forEach((_, i) => {
    px[4*(i+1)] = mode === 'shut' ? 0 : 255;
    px[4*(i+1)+1] = i+1;
  });
  const hours = new pc.Texture(device, { name: 'hours', width: 256, height: 1, format: pc.PIXELFORMAT_RGBA8, mipmaps: false, minFilter: pc.FILTER_NEAREST, magFilter: pc.FILTER_NEAREST, levels: [px] });
  look.meshMaterial.setParameter('uHours', hours);
  look.meshMaterial.setParameter('uHoursRows', 1);
  look.meshMaterial.update();

  const labels = document.getElementById('labels')!;
  only.forEach((d, i) => {
    const [name, line, sign, letters, era] = designs[d];
    const cx = i % cols, cy = rows - 1 - Math.floor(i / cols);
    const b = new Batch();
    const n = arcade ? 1 : bays || (era > 4 ? 2 : 3);
    const U = tile(b, font, 0, 0, arcade ? 2 : era, d * 7 + 3, n, sign, letters, trades ? d+1 : mode === 'shut' ? 2 : 1, (trades ? 202 : gallery ? 250 : 244) + num('corner', 0), arcade);
    const e = new pc.Entity(`front-${d}`);
    const mi = new pc.MeshInstance(b.mesh(device), look.meshMaterial);
    mi.cull = false;
    mi.setParameter('uFront', [d, gallery ? 2 : 0]);
    e.addComponent('render', { type: 'asset', castShadows: false });
    e.render!.meshInstances = [mi];
    const x0 = PAD + cx * TW + (TW - U) / 2, y0 = PAD + cy * TH + 1.25;
    e.setPosition(x0, y0, 0);
    app.root.addChild(e);
    const el = document.createElement('div');
    el.className = 'label';
    el.style.left = `${(PAD + cx * TW) * scale}px`; el.style.width = `${TW * scale}px`; el.style.top = `${(H - y0 + 0.52) * scale}px`;
    el.innerHTML = `<b>${d + 1}. ${name}</b><span>${line}</span>`;
    labels.appendChild(el);
    if (q.has('ruler')) {
      const grid = document.createElement('div');
      const lines = (step: number, colour: string) => ['right', 'top'].map(dir =>
        `linear-gradient(to ${dir}, ${colour} 1px, transparent 1px) left bottom / ${step}px ${step}px`);
      grid.style.position = 'absolute';
      grid.style.left = `${(x0 + MARGIN) * scale}px`;
      grid.style.top = `${(H - y0 - 3) * scale}px`;
      grid.style.width = `${(U - 2 * MARGIN) * n / (n + 1) * scale}px`;
      grid.style.height = `${3 * scale}px`;
      grid.style.background = [...lines(scale, '#812b2b80'), ...lines(scale / 10, '#293a5a36')].join(',');
      labels.appendChild(grid);
    }
  });
  if (night) document.body.classList.add('night');

  let frames = 0;
  app.on('update', () => { look.resize(); (window as never as Record<string, unknown>).__state = { ready: ++frames > 12 }; });
  app.start();
}

sheet();
