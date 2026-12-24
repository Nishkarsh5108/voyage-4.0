"""Builds one self-contained Kaggle script (the repo's own modules are embedded) and pushes it as a private kernel of the account whose token is set.

Usage: python kaggle/pair_llm/push.py export.py --user <kaggle user> --title canon-pair-export --embed canon/scale.py --source canon-scale [--gpu] [--env SMOKE=1] [--no-push]
The built folder is data/interim/pair_llm/push/<title>/, which is not committed. KAGGLE_API_TOKEN must be set by the caller and is never printed.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("script")
ap.add_argument("--title", required=True)
ap.add_argument("--embed", action="append", default=[], help="repo file to place next to the script, path relative to the repo")
ap.add_argument("--source", action="append", default=[], help="kernel of the same account whose output is the input")
ap.add_argument("--dataset", action="append", default=[])
ap.add_argument("--env", action="append", default=[])
ap.add_argument("--gpu", action="store_true")
ap.add_argument("--jobs", default="", help="job file of run_jobs.py, for example kaggle/pair_llm/jobs/zero.json")
ap.add_argument("--user", required=True, help="Kaggle user name of the account whose token is set")
ap.add_argument("--timeout", type=int, default=0)
ap.add_argument("--no-push", action="store_true")
a = ap.parse_args()
files = {f: (ROOT / f).read_text(encoding="utf-8") for f in a.embed}
files = {(k.split("/")[-1] if k.startswith("kaggle/") else k): v for k, v in files.items()}
head = ["# built by kaggle/pair_llm/push.py from the repository, do not edit", "import os, sys", "from pathlib import Path", "_W = Path('/tmp/canon_pair')", "_F = {"]
head += [f"  {k!r}: {v!r}," for k, v in files.items()] + ["}", "for _k, _v in _F.items():", "    (_W / _k).parent.mkdir(parents=True, exist_ok=True)",
         "    (_W / _k).write_text(_v, encoding='utf-8')", "    if '/' in _k: (_W / _k).with_name('__init__.py').touch()", "sys.path.insert(0, str(_W))",
         "os.environ['PYTHONPATH'] = str(_W)"]
if a.jobs:
    a.env.append("CANON_JOBS=" + json.dumps(json.loads((ROOT / a.jobs).read_text(encoding="utf-8"))))
head += [f"os.environ[{e.split('=', 1)[0]!r}] = {e.split('=', 1)[1]!r}" for e in a.env]
body = (ROOT / "kaggle/pair_llm" / a.script).read_text(encoding="utf-8")
out = ROOT / "data/interim/pair_llm/push" / a.title
out.mkdir(parents=True, exist_ok=True)
(out / "kernel.py").write_text("\n".join(head) + "\n" + body, encoding="utf-8", newline="\n")
meta = {"id": f"{a.user}/{a.title}", "title": a.title, "code_file": "kernel.py", "language": "python", "kernel_type": "script", "is_private": "true",
        "enable_gpu": str(a.gpu).lower(), "enable_internet": "true", "dataset_sources": [f"{a.user}/{d}" for d in a.dataset], "competition_sources": [],
        "kernel_sources": [f"{a.user}/{s}" for s in a.source]}
(out / "kernel-metadata.json").write_text(json.dumps(meta, indent=1))
print("built", out / "kernel.py", (out / "kernel.py").stat().st_size)
if not a.no_push:
    exe = Path(sys.executable).with_name("kaggle.exe")
    cmd = [str(exe), "kernels", "push", "-p", str(out)] + (["--accelerator", "NvidiaTeslaT4"] if a.gpu else []) + (["-t", str(a.timeout)] if a.timeout else [])
    raise SystemExit(subprocess.run(cmd).returncode)
