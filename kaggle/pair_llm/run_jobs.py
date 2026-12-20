"""Starts the jobs of one kernel: CANON_JOBS is {"0": [[args], [args]], "1": [...], "both": [[args]]}. Jobs of one GPU run one after another, "both" uses two GPUs."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers>=4.57", "peft", "accelerate"], check=True)
subprocess.run("nvidia-smi -L || echo no GPU", shell=True)
subprocess.run([sys.executable, "-c", "import torch, transformers, peft; print('torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__)"])
W = Path("/tmp/canon_pair")
JOBS = json.loads(os.environ["CANON_JOBS"])
bad = []


def chain(gpu, jobs):
    for n, job in enumerate(jobs):
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": "0,1" if gpu == "both" else gpu, "TOKENIZERS_PARALLELISM": "true", "USE_HUB_KERNELS": "0", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
        cmd = [sys.executable, "-m", "torch.distributed.run", "--standalone", "--nproc_per_node=2", "judge.py"] if gpu == "both" else [sys.executable, "judge.py"]
        t = time.time()
        r = subprocess.run(cmd + [str(x) for x in job], cwd=W, env=env)
        print(f"== GPU {gpu}: job {n + 1}/{len(jobs)} {job[:6]} exit {r.returncode} after {(time.time() - t) / 60:.1f} min", flush=True)
        if r.returncode:
            bad.append(job)


th = [threading.Thread(target=chain, args=kv) for kv in JOBS.items() if kv[0] != "both"]
for t in th:
    t.start()
for t in th:
    t.join()
if "both" in JOBS:
    chain("both", JOBS["both"])
print("failed jobs:", bad, flush=True)
if bad:
    raise SystemExit(1)
