"""The standing exam of the kept steps (pipeline/kept.py) and of the nodes of the build (make/prepare.py): for each edit,
the runner's default run against every step run with the nodes off, the audit of the kept steps, and the edit taken
back against the baseline; the edits marked G also against the switch (OLD_EXPORT=1 KEPT_OFF=1) in a second copy.

    uv run python -m pipeline.make.exams.kept <copy> [--switch <copy>] [--edits h,d,6,...] [--fresh-store] [--fault]

<copy> and the switch's copy are copies of the repository with their own data (APFS clones: scratchpad/mkcopy.sh in the
notes); a git checkout is refused, and nothing is downloaded (run it behind a dead proxy). Each run is the runner on the
whole area but the review. For each edit, in its arrondissement:

  1. the default run (what the edit changed against the baseline);
  2. KEPT_AUDIT=1: every step that would be kept run and compared; it must exit 0 and find nothing;
  3. the export made to look with the nodes off (`MAKE_NODES=0 python -m pipeline.export`: a plain run finds the gate
     holding and does not look), then the files that make a step give back what stands taken away (kept.outputs), then
     the runner with every step run and the nodes off (KEPT_OFF=1 MAKE_NODES=0): its out/ and interim/ must be the
     default run's;
  4. G: the switch's copy, the same edit, OLD_EXPORT=1 KEPT_OFF=1: the same files;
  5. the edit taken back, the default run: the baseline's files.

`--fresh-store`: the copy's stores of the arrondissements in play emptied first, the baseline built by the runner from
nothing, and every trace of a node that reads files must list them. `--fault`: a file taken out of a kept step's record by
hand (config/graffiti.yaml from graffiti_rule's), the graffiti volume changed: the step is kept wrongly, and the audit must
say so and exit non-zero.

Against the switch out/records is left out, less the walls' own (the switch writes none). Compared: every file of out/ and interim/ but the runner's bookkeeping, and the files that carry a run's time (STAMPED).
Writes data/exams/kept/summary.txt and a log per run in the default copy.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# (edit, arrondissement, against the switch too)
EDITS = [("h", "paris11", False), ("d", "paris11", False), ("6", "paris11", False), ("10a", "paris11", False),
         ("11", "paris11", False), ("volume", "paris11", False), ("bundles", "paris11", False), ("osmpark", "paris11", False),
         ("7", "paris11", True), ("quay", "paris4", True), ("const", "paris11", True)]
BOOK = {"issues.json", "run.json", "report.json", "kept.json", "refresh.json", "consent.json", "built_for.json", "plan.json",
        "compose.json"}
STAMPED = {"ground_classes.gpkg", "graffiti_rule_stats.json", "walk.png"}     # a run's time in them (and walk.png's PNG)
DEAD = {"HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "", "no_proxy": ""}


class Exam:
    def __init__(self, root: Path, switch: Path | None):
        for r in (root, switch):
            if r is not None and (r / ".git").exists():
                raise SystemExit(f"{r} is a git checkout: the exam edits its files and data; give it a copy")
        self.root, self.switch = root, switch
        self.home = root / "data" / "exams" / "kept"
        self.home.mkdir(parents=True, exist_ok=True)
        self.sumf = self.home / "summary.txt"
        self.sumf.write_text("")
        self.faults = 0

    def say(self, s: str) -> None:
        print(s, flush=True)
        with open(self.sumf, "a") as f:
            f.write(s + "\n")

    def sh(self, label: str, args: list[str], root: Path | None = None, **env) -> tuple[int, float, str]:
        root = root or self.root
        e = {k: v for k, v in os.environ.items() if k not in ("AREA", "OLD_EXPORT", "KEPT_OFF", "KEPT_AUDIT", "MAKE_NODES")}
        t = time.time()
        p = subprocess.run(args, cwd=root, env={**e, **DEAD, "PORT": "4472", **env}, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True)
        s = round(time.time() - t, 1)
        log = p.stdout + p.stderr
        (self.home / f"{label}.log").write_text(log)
        return p.returncode, s, log

    def run(self, label: str, area: str, root: Path | None = None, **env) -> tuple[int, str]:
        rc, s, log = self.sh(label, ["uv", "run", "python", "-m", "pipeline.run", "--area", area, "--skip", "review"], root, **env)
        kept = len(re.findall(r" kept: ", log))
        ran = [m.group(1) for m in re.finditer(r"(?m)^([a-z_]+) +([0-9.]+) s$", log) if float(m.group(2)) >= 0.5]
        ex = (re.findall(r"(?m)^(export: .*|compose: .*)$", log) or [""])[-1][:140]
        tag = " ".join(f"{k}={v}" for k, v in env.items())
        self.say(f"{label} | {tag or 'default'} | exit {rc} | {s} s | kept {kept} | ran (0.5 s or more): {' '.join(ran)} | {ex}")
        return rc, log

    @staticmethod
    def snap(root: Path, area: str) -> dict:
        base = root / "data" / "areas" / area
        out = {}
        for sub in ("out", "interim"):
            for d, _, fs in os.walk(base / sub):
                for f in fs:
                    p = os.path.join(d, f)
                    if f.endswith(".tmp"):
                        continue
                    h = hashlib.blake2b(digest_size=12)
                    with open(p, "rb") as fh:
                        for b in iter(lambda: fh.read(1 << 22), b""):
                            h.update(b)
                    out[os.path.relpath(p, base)] = h.hexdigest()
        return out

    def cmp(self, a: dict, b: dict, label: str, must_be_same: bool = True, switch: bool = False) -> int:
        if switch:                                        # the switch writes no records of its own (make/records.py), and leaves those it finds
            a, b = ({p: h for p, h in d.items() if not p.startswith("out/records/") or p.endswith(".walls.json")} for d in (a, b))
        def kind(p):
            n = os.path.basename(p)
            if n in BOOK and p.startswith("interim/"):
                return "book"
            return "stamped" if n in STAMPED or n.startswith("_made_from") else "other"
        diff = sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))
        other = [p + ("" if p in a and p in b else "  (only in the first)" if p in a else "  (only in the second)")
                 for p in diff if kind(p) == "other"]
        self.say(f"  {label}: {len(a)}/{len(b)} files, {len(diff)} differ, of which OTHER {len(other)}"
                 + (" (must be 0)" if must_be_same else ""))
        for p in other[:20]:
            self.say(f"      {p}")
        if must_be_same and other:
            self.faults += 1
        return len(other)

    def edits(self, verb: str, n: str, area: str, root: Path) -> None:
        rc, _, log = self.sh(f"edit_{n}_{verb}_{root.name}", ["uv", "run", "python", "-m", "pipeline.make.exams.edits", verb, n], root, AREA=area)
        if rc:
            raise SystemExit(f"edit {n} {verb} in {root}: exit {rc}\n{log[-800:]}")

    def audit(self, label: str, area: str, expect_faults: bool = False) -> None:
        rc, log = self.run(label, area, KEPT_AUDIT="1")
        lines = [ln for ln in log.splitlines() if "audit of a kept step" in ln]
        bad = [ln for ln in lines if "differ" in ln]
        self.say(f"  audit: {len(lines)} kept step(s) run again, {len(bad)} with a difference, exit {rc}")
        for ln in bad:
            self.say(f"      {ln.strip()[:300]}")
        if expect_faults != bool(bad or rc):
            self.faults += 1
            self.say("      FAULT: " + ("the audit found nothing where a step was kept wrongly" if expect_faults else "the audit found a step kept wrongly"))

    def give_back(self, area: str, root: Path | None = None) -> int:
        """The files that make a step give back its old output instead of working (kept.outputs), taken away."""
        rc, _, log = self.sh(f"give_back_{area}", ["uv", "run", "python", "-c", "from pipeline import kept\n"
                             "print('\\n'.join(str(p) for s in sorted(kept.KEPT) for p in kept.outputs(s) if p.exists()))"], root, AREA=area)
        n = 0
        for ln in log.splitlines() if rc == 0 else []:
            p = Path(ln.strip())
            if p.is_absolute() and p.is_file() and str(p).startswith(str(root or self.root)):
                p.unlink()
                n += 1
        return n

    def nodes(self, area: str) -> None:
        """Every trace of a node that reads files lists them (the ground, the zebras); those that read none are said."""
        d = self.root / "data" / "store" / area / "records" / "node" / "main"
        for f in sorted(d.glob("*.json")) if d.exists() else []:
            r = json.loads(f.read_text())
            tr = r if isinstance(r, list) else r.get("traces", [])
            rows = [(t.get("version"), len(t.get("files", []))) for t in tr]
            reads = f.stem in ("terrain.ground", "kerbs.zebra")
            empty = [x for x in rows if x[1] == 0]
            self.say(f"  node {f.stem}: traces (version, files) {rows}" + ("" if reads else " (reads no file by design)"))
            if reads and empty:
                self.faults += 1
                self.say("      FAULT: a trace of a node that reads files lists none")


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    root = Path(argv[0]).resolve()
    switch = Path(argv[argv.index("--switch") + 1]).resolve() if "--switch" in argv else None
    pick = argv[argv.index("--edits") + 1].split(",") if "--edits" in argv else None
    edits = [e for e in EDITS if pick is None or e[0] in pick]
    if switch is None:
        edits = [(n, a, False) for n, a, g in edits]
    x = Exam(root, switch)
    areas = sorted({a for _, a, _ in edits} | {"paris11"})
    x.say(f"=== {time.strftime('%Y-%m-%d %H:%M')} the exam of the kept steps in {root.name}"
          + (f", the switch in {switch.name}" if switch else "") + f"; edits {[e[0] for e in edits]}")
    if "--fresh-store" in argv:
        for a in areas:
            shutil.rmtree(root / "data" / "store" / a, ignore_errors=True)
        x.say(f"stores emptied: {areas}")
    base, base_s = {}, {}
    for a in areas:
        x.run(f"settle_{a}", a)
        if "--fresh-store" in argv:
            x.nodes(a)
        x.run(f"noop_{a}", a)
        base[a] = x.snap(root, a)
        if switch and any(g and ea == a for _, ea, g in edits):
            x.give_back(a, switch)
            x.run(f"settle_switch_{a}", a, switch, OLD_EXPORT="1", KEPT_OFF="1")
            base_s[a] = x.snap(switch, a)
            x.cmp(base[a], base_s[a], f"{a}: the baseline, the default copy against the switch's", switch=True)
        x.audit(f"audit0_{a}", a)
    for n, a, g in edits:
        x.say(f"--- {time.strftime('%H:%M')} edit {n} in {a}" + (" (G)" if g else ""))
        x.edits("apply", n, a, root)
        x.run(f"e_{n}_default", a)
        A = x.snap(root, a)
        x.cmp(base[a], A, f"{n}: what the edit changed (the baseline against the default run)", must_be_same=False)
        x.audit(f"e_{n}_audit", a)
        x.cmp(A, x.snap(root, a), f"{n}: the default run against the audit's")
        rc, s, log = x.sh(f"e_{n}_export_look", ["uv", "run", "python", "-m", "pipeline.export"], AREA=a, MAKE_NODES="0")
        x.say(f"  the export made to look, the nodes off: exit {rc}, {s} s | "
              + (re.findall(r"(?m)^export: .*$", log) or [""])[-1][:140])
        gone = x.give_back(a)
        x.say(f"  taken away, so that every step works and none gives back what stands: {gone} file(s)")
        x.run(f"e_{n}_off", a, KEPT_OFF="1", MAKE_NODES="0")
        x.cmp(A, x.snap(root, a), f"{n}: the default run against every step run, the nodes off")
        if g:
            x.edits("apply", n, a, switch)
            x.give_back(a, switch)
            x.run(f"e_{n}_switch", a, switch, OLD_EXPORT="1", KEPT_OFF="1")
            x.cmp(A, x.snap(switch, a), f"{n}: the default run against the switch's", switch=True)
        x.edits("revert", n, a, root)
        x.run(f"e_{n}_back", a)
        x.cmp(base[a], x.snap(root, a), f"{n} taken back: the baseline against the default run")
        if g:
            x.edits("revert", n, a, switch)
            x.give_back(a, switch)
            x.run(f"e_{n}_switch_back", a, switch, OLD_EXPORT="1", KEPT_OFF="1")
            x.cmp(base_s[a], x.snap(switch, a), f"{n} taken back, the switch: its baseline against its run")
        if "--fresh-store" in argv:
            x.nodes(a)
    if "--fault" in argv:
        a = "paris11"
        x.say(f"--- {time.strftime('%H:%M')} a fault made on purpose: config/graffiti.yaml taken out of graffiti_rule's record")
        k = root / "data" / "areas" / a / "interim" / "kept.json"
        r = json.loads(k.read_text())
        had = r["graffiti_rule"]["read"].pop("config/graffiti.yaml", None)
        x.say(f"  the record held it: {had is not None}")
        k.write_text(json.dumps(r, separators=(",", ":")))
        x.edits("apply", "volume", a, root)
        rc, log = x.run("fault_default", a)
        wrong = bool(re.search(r"(?m)^graffiti_rule .* kept: ", log))
        x.say(f"  graffiti_rule kept although its config changed: {wrong}")
        x.audit("fault_audit", a, expect_faults=True)
        x.edits("revert", "volume", a, root)
        x.run("fault_back", a)
        x.cmp(base[a], x.snap(root, a), "the fault's edit taken back: the baseline against the default run")
    x.say(f"=== {time.strftime('%H:%M')} done: {x.faults} fault(s)")
    return 1 if x.faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
