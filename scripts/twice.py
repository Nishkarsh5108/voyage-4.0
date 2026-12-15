"""Run a command twice and accept its output files only when both runs produced the same content.

Guards numbers against silent memory corruption on a faulty machine. The command must be deterministic.
Parquet files are compared by value, everything else byte for byte. Up to 4 runs; the first two that agree win.

Usage: python scripts/twice.py --out FILE [--out FILE ...] -- script.py args   (runs under the same Python interpreter)
"""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(p: Path) -> str:
    if p.suffix == ".parquet":  # parquet bytes may differ between equal runs
        import pandas as pd
        d = pd.read_parquet(p)
        return hashlib.sha256(d.to_json(orient="split", double_precision=10).encode()).hexdigest()
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", action="append", required=True)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = [sys.executable, "-X", "utf8"] + (a.cmd[1:] if a.cmd[:1] == ["--"] else a.cmd)
    outs = [Path(o) for o in a.out]
    seen: dict[tuple, int] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for run in range(1, 5):
            for o in outs:
                o.unlink(missing_ok=True)
            r = subprocess.run(cmd, stdout=None if run == 1 else subprocess.DEVNULL)
            if r.returncode or not all(o.exists() for o in outs):
                print(f"[twice] run {run}: failed with exit code {r.returncode}", flush=True)
                continue
            key = tuple(digest(o) for o in outs)
            if key in seen:
                print(f"[twice] runs {seen[key]} and {run} agree", flush=True)
                return
            seen[key] = run
            print(f"[twice] run {run}: {'done' if len(seen) == 1 else 'DIFFERENT from every earlier run'}", flush=True)
            for o in outs:
                shutil.copy2(o, Path(tmp) / f"{run}_{o.name}")
    for o in outs:
        o.unlink(missing_ok=True)
    sys.exit("[twice] no two runs agreed; outputs removed")


if __name__ == "__main__":
    main()
