// First-person input: WASD + mouse on desktop; left-thumb joystick + right-thumb drag-look on touch.

/** `pace`: 0 is a walk, 1 a full run. */
export interface Intent { forward: number; strafe: number; pace: number }

const TAP_MS = 280, TAP_MOVE = 14, MULTI_TAP_GAP = 420, STICK_RADIUS = 55;

export class Controls {
  yaw = 0;   // radians, 0 = north, positive = turning left (west)
  pitch = 0;
  onToggleHud = () => {};
  onToggleLook = () => {};
  private keys = new Set<string>();
  // a finger's identifier is any integer (Safari hands out large and negative ones), so "no finger" is null
  private stick: { id: number | null; ox: number; oy: number; x: number; y: number } = { id: null, ox: 0, oy: 0, x: 0, y: 0 };
  private look: { id: number | null; x: number; y: number } = { id: null, x: 0, y: 0 };
  private taps: number[] = [];
  private touchStart = new Map<number, { t: number; x: number; y: number }>();
  private fourDown = 0;
  private base = document.getElementById('stick-base')!;
  private knob = document.getElementById('stick-knob')!;

  constructor(canvas: HTMLCanvasElement) {
    window.addEventListener('keydown', (e) => {
      if (e.repeat) return;
      this.keys.add(e.code);
      if (e.code === 'KeyH') this.onToggleHud();
      if (e.code === 'KeyL') this.onToggleLook();
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.code));
    window.addEventListener('blur', () => this.keys.clear());

    canvas.addEventListener('click', () => {
      if (!('ontouchstart' in window) && document.pointerLockElement !== canvas) canvas.requestPointerLock?.();
    });
    document.addEventListener('mousemove', (e) => {
      if (document.pointerLockElement === canvas) this.turn(e.movementX * 0.0022, e.movementY * 0.0022);
    });

    const opts = { passive: false } as const;
    canvas.addEventListener('touchstart', (e) => this.touchStartEv(e), opts);
    canvas.addEventListener('touchmove', (e) => this.touchMoveEv(e), opts);
    canvas.addEventListener('touchend', (e) => this.touchEndEv(e), opts);
    canvas.addEventListener('touchcancel', (e) => this.touchEndEv(e), opts);
  }

  private turn(dx: number, dy: number) {
    this.yaw -= dx;
    this.pitch = Math.min(1.45, Math.max(-1.45, this.pitch - dy));
  }

  private touchStartEv(e: TouchEvent) {
    e.preventDefault();
    const now = performance.now();
    for (const t of Array.from(e.changedTouches)) {
      this.touchStart.set(t.identifier, { t: now, x: t.clientX, y: t.clientY });
      if (t.clientX < window.innerWidth * 0.5 && this.stick.id === null) {
        this.stick = { id: t.identifier, ox: t.clientX, oy: t.clientY, x: 0, y: 0 };
        this.showStick(true);
      } else if (this.look.id === null) {
        this.look = { id: t.identifier, x: t.clientX, y: t.clientY };
      }
    }
    if (e.touches.length === 4) this.fourDown = now;
  }

  private touchMoveEv(e: TouchEvent) {
    e.preventDefault();
    for (const t of Array.from(e.changedTouches)) {
      if (t.identifier === this.stick.id) {
        let dx = t.clientX - this.stick.ox, dy = t.clientY - this.stick.oy;
        const len = Math.hypot(dx, dy);
        if (len > STICK_RADIUS) { dx *= STICK_RADIUS / len; dy *= STICK_RADIUS / len; }
        this.stick.x = dx / STICK_RADIUS; this.stick.y = dy / STICK_RADIUS;
        this.showStick(true);
      } else if (t.identifier === this.look.id) {
        this.turn((t.clientX - this.look.x) * 0.0052, (t.clientY - this.look.y) * 0.0052);
        this.look.x = t.clientX; this.look.y = t.clientY;
      }
    }
  }

  private touchEndEv(e: TouchEvent) {
    e.preventDefault();
    const now = performance.now();
    let tapped = false;
    for (const t of Array.from(e.changedTouches)) {
      const s = this.touchStart.get(t.identifier);
      this.touchStart.delete(t.identifier);
      if (s && now - s.t < TAP_MS && Math.hypot(t.clientX - s.x, t.clientY - s.y) < TAP_MOVE) tapped = true;
      if (t.identifier === this.stick.id) { this.stick.id = null; this.stick.x = this.stick.y = 0; this.showStick(false); }
      if (t.identifier === this.look.id) this.look.id = null;
    }
    if (e.touches.length > 0) return;
    // all fingers are up: one gesture is judged per release, not per finger
    if (this.fourDown && now - this.fourDown < TAP_MS * 1.5) {
      this.taps = [];
      this.onToggleLook(); // four-finger tap: look pass / grey-box
    } else if (tapped) {
      this.taps = this.taps.filter((x) => now - x < MULTI_TAP_GAP * 2);
      this.taps.push(now);
      if (this.taps.length >= 3) {
        this.taps = [];
        this.onToggleHud(); // triple tap
      }
    }
    this.fourDown = 0;
  }

  private showStick(on: boolean) {
    this.base.style.display = this.knob.style.display = on ? 'block' : 'none';
    if (!on) return;
    this.base.style.left = `${this.stick.ox}px`; this.base.style.top = `${this.stick.oy}px`;
    this.knob.style.left = `${this.stick.ox + this.stick.x * STICK_RADIUS}px`;
    this.knob.style.top = `${this.stick.oy + this.stick.y * STICK_RADIUS}px`;
  }

  /** Movement intent in the player's frame, each axis in -1..1. */
  intent(): Intent {
    const k = this.keys;
    let forward = (k.has('KeyW') || k.has('ArrowUp') ? 1 : 0) - (k.has('KeyS') || k.has('ArrowDown') ? 1 : 0);
    let strafe = (k.has('KeyD') || k.has('ArrowRight') ? 1 : 0) - (k.has('KeyA') || k.has('ArrowLeft') ? 1 : 0);
    let pace = k.has('ShiftLeft') || k.has('ShiftRight') ? 1 : 0;
    if (this.stick.id !== null) {
      const m = Math.hypot(this.stick.x, this.stick.y);
      if (m > 0.12) {
        forward = -this.stick.y / m; strafe = this.stick.x / m;
        pace = Math.min(1, Math.max(0, (m - 0.45) / 0.45)); // the further out the thumb, the faster; a run well before the rim
      }
    }
    const len = Math.hypot(forward, strafe);
    if (len > 1) { forward /= len; strafe /= len; }
    return { forward, strafe, pace };
  }
}
