import { Hours, type HoursFile } from './hours';
import { Life } from './life';
import { Sound } from './sound';
import { Parks } from './parks';
import * as pc from 'playcanvas';
import { MeshoptDecoder } from 'meshoptimizer/decoder';
import { clock } from './clock';
import { Collision } from './collision';
import type { Quarter } from './minimap';
import { Sky } from './sky';
import { Controls } from './controls';
import { FLY_DURATION, flyPose, setFlyKeys } from './flyover';
import { FAR, Look, PAPER } from './look';
import { MiniMap, type MapData } from './minimap';
import { Metro, type Net } from './metro';
import { Markets, when, type Market } from './markets';
import { World } from './world';
import { guideLink } from './guide';

const EYE = 1.65, WALK = 1.4, RUN = 6.0, RADIUS = 0.3;
const params = new URLSearchParams(location.search);
const num = (k: string, d: number) => (params.has(k) ? Number(params.get(k)) : d);

interface AreaEntry { name: string; title: string }

const slug = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

declare const __BUILD__: string;

/** The address suffix that names the published build. version.json is asked for past every cache; when it
 *  names a newer build than this code, the page is opened again under that number, which fetches it fresh. */
const liveBuild = (): Promise<string | undefined> => fetch(`${import.meta.env.BASE_URL}version.json?t=${Date.now()}`, { cache: 'no-store' })
  .then((r) => (r.ok ? r.json() : null)).then((j) => j?.v).catch(() => undefined);

async function version(): Promise<string> {
  if (!__BUILD__) return '';
  const live = await liveBuild();
  if (live && live !== __BUILD__ && params.get('v') !== live) {
    params.set('v', live);
    location.replace(`${location.pathname}?${params}${location.hash}`);
    await new Promise(() => {});
  }
  return `?v=${live ?? __BUILD__}`;
}

async function main() {
  const canvas = document.getElementById('app') as HTMLCanvasElement;
  const hud = document.getElementById('hud')!;
  const hint = document.getElementById('hint')!;

  // WebGL2 is the baseline. `?webgpu` asks for WebGPU first and falls back to WebGL2.
  const device = await pc.createGraphicsDevice(canvas, {
    deviceTypes: params.has('webgpu') ? ['webgpu', 'webgl2'] : ['webgl2'],
    antialias: false, alpha: false, depth: false, stencil: false, powerPreference: 'high-performance',
  });
  device.maxPixelRatio = Math.min(window.devicePixelRatio, num('dpr', 2));

  const options = new pc.AppOptions();
  options.graphicsDevice = device;
  options.componentSystems = [pc.RenderComponentSystem, pc.CameraComponentSystem];
  options.resourceHandlers = [pc.ContainerHandler, pc.TextureHandler];
  const app = new pc.AppBase(canvas);
  app.init(options);
  app.setCanvasFillMode(pc.FILLMODE_FILL_WINDOW);
  app.setCanvasResolution(pc.RESOLUTION_AUTO);
  pc.meshoptInitialize({ decoder: MeshoptDecoder as never });

  const camera = new pc.Entity('camera');
  camera.addComponent('camera', {
    fov: num('fov', 64), nearClip: 0.15, farClip: FAR,
    clearColor: new pc.Color(1, 1, 1, 0), // rgb = unpainted (white = bare paper), a = 0 marks "no surface"
  });
  app.root.addChild(camera);

  const look = new Look(app, camera);
  // For pictures in old cells, try galleries, bakeries or trades by lot.
  const trade = params.has('galleries') ? 2 : params.has('bakeries') ? 1 : params.has('trades') ? 3 : 0;
  if (trade || params.has('design')) look.meshMaterial.setParameter('uFront', [num('design', -1), trade]);
  // one build holds every exported area: the first in the list unless the address names another
  const ver = await version();
  const areas: AreaEntry[] = await fetch(`${import.meta.env.BASE_URL}data/areas.json${ver}`).then((r) => r.json());
  const area = areas.find((a) => a.name === params.get('area')) ?? areas[0];
  if (!area) throw new Error('no area in this build');
  const base = `${import.meta.env.BASE_URL}data/${area.name}/`;
  const world = new World(app, base, look.meshMaterial, ver);
  const [collision] = await Promise.all([Collision.load(`${base}collision.json${ver}`), world.init()]);
  world.setLow(collision.shapes.low ?? []);
  if (world.index.title) document.title = world.index.title;   // the area names the page
  const mapData: MapData = await fetch(`${base}minimap.json${ver}`).then((r) => r.json());
  fetch(`${base}lettering.json${ver}`).then((r) => (r.ok ? r.json() : null)).then((f) => f && look.setLettering(f)).catch(() => {});
  fetch(`${base}doors.json${ver}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && look.setDoors(d)).catch(() => {});
  const minimap = new MiniMap(mapData, collision.shapes);
  const quarters: Quarter[] = await fetch(`${base}quarters.json${ver}`).then((r) => (r.ok ? r.json() : [])).catch(() => []);
  minimap.setQuarters(quarters);
  if (params.has('shot') && !params.has('map')) minimap.hide();
  if (params.get('map') === 'full') minimap.toggle();

  // player state in the local frame: x east, y north (metres from RL)
  let px = num('x', world.index.start.x), py = num('y', world.index.start.y);
  const controls = new Controls(canvas);
  controls.yaw = (num('yaw', world.index.start.yaw ?? 20) * Math.PI) / 180;     // degrees, 0 = north, positive = towards west
  controls.pitch = (num('pitch', 0) * Math.PI) / 180;
  let standZ: number | null = null;
  // on a river's lower quay: the walls that are walls there, and not those of the bridge overhead (collision.ts)
  const down = () => { const low = world.lowAt(px, py); return low !== null && standZ !== null && standZ - low < 1.5; };
  // A tab left open, or one a phone brings back from memory, never starts again and so never asks which build is
  // published. Ask each time the page comes back to the front; a newer build is opened where the walker stands.
  const renew = async () => {
    if (!__BUILD__ || document.hidden || params.has('shot')) return;
    const live = await liveBuild();
    if (!live || `?v=${live}` === ver) return;
    params.set('v', live); params.set('x', px.toFixed(1)); params.set('y', py.toFixed(1));
    params.set('yaw', ((controls.yaw * 180) / Math.PI).toFixed(0));
    location.replace(`${location.pathname}?${params}${location.hash}`);
  };
  document.addEventListener('visibilitychange', renew);
  window.addEventListener('pageshow', (e) => { if (e.persisted) renew(); });
  const eye = num('eye', EYE);                           // eye height; raise it (?eye=60) to inspect roofs
  const asked = quarters.find((q) => slug(q.name) === params.get('quarter'));   // ?quarter=saint-ambroise starts there
  if (asked && !params.has('x')) { px = asked.x; py = asked.y; if (!params.has('yaw')) controls.yaw = (asked.yaw * Math.PI) / 180; }
  // the métro: ?station=voltaire starts at the head of that station's stairs, as a ride from another area ends
  const net: Net = await fetch(`${base}metro.json${ver}`).then((r) => (r.ok ? r.json() : null)).catch(() => null) ?? { lines: [], stations: [] };
  const metro = net.stations.length && !params.has('shot') && !params.has('fly')
    ? new Metro(net, area, areas, (name) => `${import.meta.env.BASE_URL}data/${name}/metro.json${ver}`) : null;
  minimap.setLines(net.lines);
  const arrive = metro?.station(params.get('station'));
  if (arrive && !params.has('x')) { px = arrive.at[0]; py = arrive.at[1]; if (!params.has('yaw')) controls.yaw = (arrive.at[2] * Math.PI) / 180; }
  [px, py] = collision.move(px, py, 0, 0, RADIUS);
  minimap.onTeleport = (x, y) => { [px, py] = collision.move(x, y, 0, 0, RADIUS); standZ = null; world.update(px, py); };
  if (metro) {
    metro.onRide = (s) => {
      [px, py] = collision.move(s.at[0], s.at[1], 0, 0, RADIUS); standZ = null;
      controls.yaw = (s.at[2] * Math.PI) / 180; controls.pitch = 0;
      world.update(px, py);
      if (minimap.open) minimap.toggle();
    };
    minimap.onStation = (name) => metro.fromMap(name, px, py);
    metro.pick = (refs, from, done, strip) => minimap.choose(refs, from, done, strip);
    metro.refit = (strip) => minimap.refit(strip);
    metro.unpick = () => minimap.endChoice();
  }

  let showHud = params.get('hud') === '1';
  hud.style.display = showHud ? 'block' : 'none';
  controls.onToggleHud = () => { showHud = !showHud; hud.style.display = showHud ? 'block' : 'none'; };
  controls.onToggleLook = () => look.setEnabled(!look.enabled);
  if (params.get('look') === '0') look.setEnabled(false);

  const touch = 'ontouchstart' in window;
  hint.textContent = touch
    ? 'Left thumb: walk, push further to run · right thumb: look · tap the map to open it, pinch it to zoom, drag it to move it, hold it to aim and let go to jump there'
    : 'Click to look · WASD to walk · Shift to run · H: readout · L: look pass / grey-box · M: map · K: markets outside their hours · N: sound · E at a métro entrance: ride · wheel on the map to zoom, drag to move it, hold to aim and release to jump there';
  const credit = document.getElementById('credit')!;   // the data's attribution stays on screen
  const sources = credit.textContent ?? '';
  clock.parse(params.get('when'));   // ?when=thu-0930: the one clock, stopped at a day and an hour
  const sky = new Sky(device, camera, `${base}lamps.json${ver}`, `${base}shade.*${ver}`, params.get('sky'), !params.has('shot') && !params.has('fly'));
  sky.onCredit = (t) => { credit.textContent = sources + t; };
  if (!params.has('shot') && !params.has('fly')) guideLink(import.meta.env.BASE_URL);   // the guides, where they stand beside the build
  // the open-air markets: their stalls come and go with the hour in Paris, or stand always when the menu says so
  const pitches: Market[] = await fetch(`${base}markets.json${ver}`).then((r) => (r.ok ? r.json() : null)).then((j) => j?.markets ?? []).catch(() => []);
  const markets = new Markets(app, base, ver, look.meshMaterial, collision, pitches, params.get('markets'), !params.has('shot') && !params.has('fly'));
  const onMap = pitches.map((m) => ({ name: m.name, rings: m.rings, at: m.at, when: when(m, true), market: m }));
  minimap.setMarkets(onMap, (p) => markets.stands((p as typeof onMap[number]).market));
  markets.onChange = () => minimap.redraw();
  // the shops, cafés and restaurants: open and shut by the same clock, their terraces out or taken in
  const weeks: HoursFile | null = await fetch(`${base}hours.json${ver}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const hours = weeks?.places ? new Hours(device, look.meshMaterial, collision, weeks, () => sky.scripted && !clock.pinned) : null;
  // the parks: railed in, their gates shut at night (parks.ts)
  const parks = new Parks(app, base, ver, look.meshMaterial, collision, (x, y) => world.drawnAt(x, y));
  parks.init().catch((e) => console.error(e));
  // what moves in the street (life.ts); ?show= sets its models out in a row for a picture
  const life = new Life(app, base, ver, look.meshMaterial, (x, y, low) => world.levelAt(x, y, low));
  const sound = new Sound(collision.shapes.trees ?? [], !params.has('shot') && !params.has('fly') && params.get('sound') !== 'off', `${base}life/bells.json${ver}`);
  let shown = !(params.has('show') || params.has('walk') || params.has('drive'));
  life.init().then(async (ok) => {
    if (!ok) return;
    life.open = (row) => hours?.isOpen(row) ?? true;
    life.winter = () => sky.state.trees === 'bare';
    life.weather = () => sky.weather;
    life.closed = (x, y) => parks.closedAt(x, y);
    life.on = params.get('life') !== 'off' && shown;
    await life.start();
    const list = (k: string) => params.get(k)!.split(',');
    if (params.has('show')) await life.show(list('show'), num('sx', px), num('sy', py), num('syaw', 0), num('sgap', 0.6), num('sface', num('syaw', 0)), num('sz', 0));
    if (params.has('walk')) await life.parade(list('walk'), num('sx', px), num('sy', py), num('syaw', 0), num('span', 30), true, num('sz', 0));
    if (params.has('drive')) await life.parade(list('drive'), num('dx', px), num('dy', py), num('dyaw', 0), num('dspan', 90), false, num('dz', 0));
  }).catch((e) => console.error(e)).then(() => { shown = true; });
  if (params.has('shot')) hint.style.display = credit.style.display = 'none';
  setTimeout(() => { hint.style.opacity = '0'; setTimeout(() => (hint.style.display = 'none'), 700); }, 9000);   // gone, so that what stands above it comes down

  const onResize = () => { app.resizeCanvas(); look.resize(); };
  window.addEventListener('resize', onResize);
  window.addEventListener('orientationchange', onResize);

  // ?fly=1 plays the scripted flight in a loop; a capture script can instead set the time frame by frame

  // ?fly=film: no flight of the area's own; a film script sets the keys of each scene itself (__flyKeys)
  const fly = params.has('fly') && setFlyKeys(params.get('fly') === 'film' ? [[0, 0, 0, 80, 0, 100, 0], [1, 0, 0, 80, 0, 100, 0]]
    : await fetch(`${base}flyover.json${ver}`).then((r) => (r.ok ? r.json() : [])).catch(() => []));
  let flyClock = 0, flyManual: number | null = null;
  const quat = new pc.Quat(), qPitch = new pc.Quat(), qRoll = new pc.Quat();
  let veil: HTMLDivElement | null = null;
  if (fly) {
    minimap.hide();
    credit.style.display = 'none';
    hint.style.display = 'none';
    veil = document.createElement('div');
    veil.style.cssText = `position:fixed;inset:0;pointer-events:none;background:rgb(${PAPER.map((v) => Math.round(v * 255)).join(',')})`;
    document.body.appendChild(veil);
    (window as never as Record<string, unknown>).__flyTime = (t: number) => { flyManual = t; };
    (window as never as Record<string, unknown>).__flyDuration = FLY_DURATION;
    (window as never as Record<string, unknown>).__flyKeys = (keys: Parameters<typeof setFlyKeys>[0]) => setFlyKeys(keys);
    (window as never as Record<string, unknown>).__groundAt = (x: number, y: number) => world.groundAt(x, y);     // a scene's heights are set above the ground it flies over
  }

  let streamTimer = 0, frameMs = 16.7, frames = 0, settledFrames = 0, vx = 0, vy = 0;
  const stats = { draws: 0, tris: 0 };
  (window as never as Record<string, unknown>).__mapAt = (x: number, y: number) => minimap.screenOf(x, y);                        // for the métro test
  (window as never as Record<string, unknown>).__turn = (deg: number) => { controls.yaw = (deg * Math.PI) / 180; };   // for the walking test
  (window as never as Record<string, unknown>).__life = () => life.all;                                       // for the street life test
  (window as never as Record<string, unknown>).__place = (x: number, y: number) => { [px, py] = [x, y]; vx = vy = 0; standZ = null; };
  // for the check scripts: what the ground is at a place, on each of its levels, for one who stands at `from`
  (window as never as Record<string, unknown>).__levels = (x: number, y: number, from: number | null) => ({ low: world.lowAt(x, y), ground: world.groundAt(x, y), stand: world.standAt(x, y, from) });
  // for the bridges check: the walker set down at (x, y) and walked `metres` in the heading (ux, uy), moved as the loop
  // below moves them (the walls of their level, the level they stand on), without a frame drawn; [x, y, z, the level
  // under them] each step
  (window as never as Record<string, unknown>).__probe = (x: number, y: number, ux: number, uy: number, metres: number) => {
    const dt = 0.05;
    let [qx, qy] = collision.move(x, y, 0, 0, RADIUS), z = world.standAt(qx, qy, null);
    const track: [number, number, number, number][] = [[qx, qy, z, z]];
    for (let i = 0; i < Math.ceil(metres / (WALK * dt)); i++) {
      const low = world.lowAt(qx, qy);
      [qx, qy] = collision.move(qx, qy, ux * WALK * dt, uy * WALK * dt, RADIUS, low !== null && z - low < 1.5);
      const under = world.standAt(qx, qy, z);
      z = Math.abs(under - z) > 2.5 ? under : z + (under - z) * Math.min(1, dt * 10);
      track.push([qx, qy, z, under]);
    }
    for (let i = 0; i < 20; i++) { const under = world.standAt(qx, qy, z); z = Math.abs(under - z) > 2.5 ? under : z + (under - z) * 0.5; }
    track.push([qx, qy, z, world.standAt(qx, qy, z)]);
    return track;
  };
  let flyLast: number | null = null;
  app.on('update', (dt: number) => {
    dt = Math.min(dt, 0.1);
    // a flight set frame by frame (a capture script): the street's time is the film's, not the time the capture takes
    if (fly && flyManual !== null) { dt = flyLast === null ? 0 : Math.max(0, Math.min(0.1, flyManual - flyLast)); flyLast = flyManual; }
    look.resize();
    sky.update(dt);
    const i = controls.intent();
    const speed = WALK + (RUN - WALK) * i.pace;
    // yaw 0 faces north (+y); forward = (-sin yaw, cos yaw), right = (cos yaw, sin yaw)
    const s = Math.sin(controls.yaw), c = Math.cos(controls.yaw);
    // the walker has a little weight: the pace is taken up in a tenth of a second and let go in two, so a step
    // does not start or stop dead, and a run winds down
    const wx = (-s * i.forward + c * i.strafe) * speed, wy = (c * i.forward + s * i.strafe) * speed;
    const ease = Math.min(1, dt * (wx || wy ? 14 : 7));
    vx += (wx - vx) * ease; vy += (wy - vy) * ease;
    if (!wx && !wy && Math.hypot(vx, vy) < 0.05) vx = vy = 0;
    const dx = vx * dt, dy = vy * dt;
    if (dx || dy) {
      const [qx, qy] = collision.move(px, py, dx, dy, RADIUS, down());
      // against a wall the pace along it is kept and the pace into it is lost: one slides, and does not push on
      if (dt > 0) { vx = (qx - px) / dt; vy = (qy - py) / dt; }
      [px, py] = [qx, qy];
    }
    if (fly) {
      if (flyManual === null && settledFrames > 20) flyClock = (flyClock + dt) % (FLY_DURATION + 1.5);
      const t = flyManual ?? flyClock;
      const p = flyPose(t);
      camera.setPosition(p.x, p.z, -p.y);
      quat.setFromEulerAngles(0, (p.yaw * 180) / Math.PI, 0);
      qPitch.setFromEulerAngles((p.pitch * 180) / Math.PI, 0, 0);
      qRoll.setFromEulerAngles(0, 0, (p.roll * 180) / Math.PI);
      camera.setRotation(quat.mul(qPitch).mul(qRoll));
      [px, py] = [p.ax, p.ay];
      veil!.style.opacity = params.get('veil') === '0' ? '0' : String(Math.max(0, 1 - t / 1.6, (t - (FLY_DURATION - 1.6)) / 1.6));   // ?veil=0: a scene cut by the film's own fades
    } else {
      // the height the walker stands at follows the ground and the steps of a bridge without jolts; a jump further than a
      // flight of steps is a teleport and is taken at once
      const under = world.standAt(px, py, standZ);
      standZ = standZ === null || Math.abs(under - standZ) > 2.5 ? under : standZ + (under - standZ) * Math.min(1, dt * 10);
      camera.setPosition(px, standZ + eye, -py);
      camera.setEulerAngles((controls.pitch * 180) / Math.PI, (controls.yaw * 180) / Math.PI, 0);
    }

    { const out = life.push(px, py, standZ); if (out) [px, py] = collision.move(out[0], out[1], 0, 0, RADIUS, down()); }
    parks.update(dt, px, py);
    if (frames % 12 === 0 && hours) { const out = hours.update(px, py); if (out) [px, py] = collision.move(out[0], out[1], 0, 0, RADIUS, down()); }
    life.update(dt, px, py, fly ? flyPose(flyManual ?? flyClock).yaw : controls.yaw);
    sound.update(dt, px, py, controls.yaw, life.heard, sky.weather, sky.state.night, life.traffic);
    if (!fly) minimap.update(px, py, controls.yaw);
    if (metro && frames % 12 === 0) metro.update(px, py);
    if (frames % 10 === 3) { const cp = camera.getPosition(); look.doorsNear(cp.x, -cp.z); }
    if (frames % 12 === 6) { const out = markets.update(px, py); if (out) [px, py] = collision.move(out[0], out[1], 0, 0, RADIUS, down()); }

    streamTimer -= fly && flyManual !== null ? 0.05 : dt;      // a flight set frame by frame streams by the frame, whatever the film's time
    if (streamTimer <= 0) { world.update(px, py); streamTimer = 0.25; }

    frames++;
    frameMs += (dt * 1000 - frameMs) * 0.05;
    settledFrames = world.settled(px, py) && markets.settled && shown ? settledFrames + 1 : 0;
    (window as never as Record<string, unknown>).__state = {
      ready: settledFrames > 20, settled: settledFrames, frames, frameMs, x: px, y: py, z: standZ, draws: stats.draws, tris: stats.tris,
      map: minimap.open, markets: markets.state, hours: hours?.state ?? null, life: life.state, sound: sound.state, parks: parks.state, cells: world.counts, passes: look.fullScreenPasses, look: look.enabled, device: device.deviceType, sun: sky.sunState, clock: clock.now().text, live: clock.now().live, sky: sky.state,
    };
    if (showHud && frames % 10 === 0) {
      const n = world.counts;
      hud.textContent =
        `frame   ${frameMs.toFixed(1)} ms  (${(1000 / frameMs).toFixed(0)} fps)\n` +
        `draws   ${stats.draws}\n` +
        `tris    ${stats.tris.toLocaleString()}\n` +
        `cells   ${n.ready}/${n.total}${n.loading ? ` (+${n.loading})` : ''}\n` +
        `pos     ${px.toFixed(1)} E  ${py.toFixed(1)} N\n` +
        `canvas  ${device.width}x${device.height}  ${device.deviceType}\n` +
        `look    ${look.enabled ? 'ink + wash' : 'grey-box'}` +
        (hours ? `\nopen    ${hours.state.open} of ${hours.state.open + hours.state.shut} places, ${hours.state.terraces} terraces out  (${clock.now().text})` : '');
    }
  });
  app.on('frameend', () => {
    // the release engine build counts draw calls but not triangles, so those are summed from the
    // cells that passed frustum culling this frame (plus the composite quad)
    stats.draws = app.stats.drawCalls.total || stats.draws;
    stats.tris = world.visibleTriangles() + markets.visibleTriangles() + 2;
  });

  document.body.style.background = `rgb(${PAPER.map((v) => Math.round(v * 255)).join(',')})`;
  app.start();
  onResize();
}

main().catch((err) => {
  console.error(err);
  document.getElementById('hint')!.textContent = `Could not start: ${err?.message ?? err}`;
});
