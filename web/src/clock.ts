// The one clock the whole map goes by: the day and the time in Paris. It runs with the real time, wherever
// the visitor is, unless it has been set to an hour (the menu's Day, Dusk and Night, or ?when=thu-0930 in the
// address). The light, the sun and its shadows, the moon, the season of the trees and the markets all read it.
import { sunAt } from './sun';

export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const SHORT = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export interface Moment {
  day: number;        // Monday = 0
  minutes: number;    // after midnight
  month: number;      // 1 to 12
  date: Date;         // the instant, for the sun and the moon
  live: boolean;      // the real time, not a set one
  text: string;       // "Sun 16:42"
}

const paris = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', weekday: 'short', month: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });

function read(date: Date): { day: number; minutes: number; month: number } {
  const p = Object.fromEntries(paris.formatToParts(date).map((x) => [x.type, x.value]));
  return { day: Math.max(0, SHORT.indexOf(String(p.weekday).toLowerCase().slice(0, 3))), minutes: (Number(p.hour) % 24) * 60 + Number(p.minute), month: Number(p.month) };
}

class Clock {
  private set_: { day: number | null; minutes: number } | null = null;   // day null: today
  private kept: Moment | null = null;
  private at = 0;
  private heard: (() => void)[] = [];
  private sun = { key: '', rise: 8 * 60, set: 18 * 60 };
  /** Set from the address: the menu does not move it. */
  pinned = false;

  get live(): boolean { return !this.set_; }

  /** The moment the map shows. Looked up at most every few seconds. */
  now(): Moment {
    const t = Date.now();
    if (this.kept && t - this.at < 4000) return this.kept;
    const real = new Date(t), r = read(real);
    let m: Moment;
    if (!this.set_) m = { ...r, date: real, live: true, text: '' };
    else {
      // the set day and hour, in the week that is running
      const day = this.set_.day ?? r.day, by = (day - r.day) * 1440 + this.set_.minutes - r.minutes;
      const date = new Date(t + by * 60000);
      m = { day, minutes: this.set_.minutes, month: read(date).month, date, live: false, text: '' };
    }
    m.text = `${DAYS[m.day].slice(0, 3)} ${Math.floor(m.minutes / 60)}:${String(m.minutes % 60).padStart(2, '0')}`;
    this.kept = m; this.at = t;
    return m;
  }

  /** Stop the clock at an hour of today, or of a day of this week. */
  set(minutes: number, day: number | null = null) {
    this.set_ = { day, minutes: ((Math.round(minutes) % 1440) + 1440) % 1440 };
    this.changed();
  }

  /** Back to the real time. */
  release() {
    if (!this.set_) return;
    this.set_ = null;
    this.changed();
  }

  /** "thu-0930": a day and an hour from the address. */
  parse(text: string | null): boolean {
    const t = text?.toLowerCase().match(/^(mon|tue|wed|thu|fri|sat|sun)\D?(\d{1,2})\D?(\d{2})$/);
    if (!t) return false;
    this.set(Number(t[2]) * 60 + Number(t[3]), SHORT.indexOf(t[1]));
    this.pinned = true;
    return true;
  }

  onChange(fn: () => void) { this.heard.push(fn); }

  private changed() { this.kept = null; for (const fn of this.heard) fn(); }

  /** When the sun rises and sets on the clock's day, in minutes after midnight in Paris. */
  sunTimes(): { rise: number; set: number } {
    const m = this.now(), midnight = m.date.getTime() - m.minutes * 60000, key = String(Math.round(midnight / 3600000));
    if (key === this.sun.key) return this.sun;
    const up = (min: number) => sunAt(new Date(midnight + min * 60000)).el * 180 / Math.PI + 0.83;   // the upper rim on the horizon
    let rise = 8 * 60, set = 18 * 60, was = up(0);
    for (let min = 5; min <= 1440; min += 5) {
      const is = up(min);
      if (was < 0 && is >= 0) rise = min - 5 + (5 * -was) / (is - was);
      if (was >= 0 && is < 0) set = min - 5 + (5 * was) / (was - is);
      was = is;
    }
    this.sun = { key, rise, set };
    return this.sun;
  }
}

export const clock = new Clock();
