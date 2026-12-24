"""Off-the-shelf sentence encoders on TBO room names, as downloaded and fine-tuned on our own labels. Runs locally; nothing is uploaded.

The fine-tuned encoder is cross-fitted: the train hotels are cut in three, and each third is scored by an encoder that never saw it, so the
pair model on top learns how far the encoder can be trusted on new hotels. Threshold and test hotels use the average of the three.

Output: data/interim/room_emb.npz          baselines as downloaded, names of the labelled pairs
        data/interim/room_vec_{0,1,2}.npy   fine-tuned vectors of every room name (float16, order of data/interim/room_vec_names.parquet)
        data/processed/room_group/encoder_{0,1,2}/  the three encoders
Usage : python -X utf8 scripts/train/room_encoders.py   (in an environment with torch, transformers and a GPU)
"""
import hashlib
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet")
names = sorted(set(P["name_a"]) | set(P["name_b"]))
DEV = "cuda" if torch.cuda.is_available() else "cpu"
torch.manual_seed(7)
random.seed(7)


def pool(m, b):
    o, k = m(**b).last_hidden_state, b["attention_mask"][..., None]
    return torch.nn.functional.normalize((o * k).sum(1) / k.sum(1), dim=1)


def encode(m, tok, xs):
    m.eval()
    order, out = np.argsort([len(x) for x in xs]), None
    with torch.inference_mode(), torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
        for s in range(0, len(xs), 256):
            ix = order[s:s + 256]
            e = pool(m, tok(["query: " + xs[i] for i in ix], padding=True, truncation=True, max_length=64, return_tensors="pt").to(DEV)).float().cpu().numpy()
            out = np.empty((len(xs), e.shape[1]), dtype=np.float32) if out is None else out
            out[ix] = e
    return out


Z = {"names": np.array(names, dtype=object)}
for short in ("small", "base"):
    t = time.time()
    nm = f"intfloat/multilingual-e5-{short}"
    tok, m = AutoTokenizer.from_pretrained(nm), AutoModel.from_pretrained(nm).to(DEV)
    Z[f"e5-{short}, as downloaded"] = encode(m, tok, names)
    print(short, "encoded", len(names), f"{time.time() - t:.0f}s", flush=True)
    del m
    torch.cuda.empty_cache()


def fold_of(code: str) -> int:
    return int(hashlib.md5(("fold" + code).encode()).hexdigest()[:8], 16) % 3


ALL = sorted(set(pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["name"])["name"]) | set(names))
pd.DataFrame({"name": ALL}).to_parquet(ROOT / "data/interim/room_vec_names.parquet")
tok = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-small")
TR = P[P["split"] == "train"]
TR = TR.assign(fold=TR["code"].map(fold_of))
for f in range(3):
    t = time.time()
    torch.manual_seed(7 + f)
    random.seed(7 + f)
    m = AutoModel.from_pretrained("intfloat/multilingual-e5-small").to(DEV)
    tr = TR[TR["fold"] != f]
    A, B, Y = tr["name_a"].tolist(), tr["name_b"].tolist(), tr["y"].to_numpy(np.float32)
    scale, bias = torch.nn.Parameter(torch.tensor(20.0, device=DEV)), torch.nn.Parameter(torch.tensor(-17.0, device=DEV))
    opt = torch.optim.AdamW([{"params": m.parameters(), "lr": 3e-5}, {"params": [scale, bias], "lr": 1e-2}])
    bs, ep_n = 64, 3
    steps, k = ep_n * (len(A) // bs), 0
    amp = torch.amp.GradScaler(enabled=DEV == "cuda")
    for ep in range(ep_n):
        m.train()
        o, run = list(range(len(A))), 0.0
        random.shuffle(o)
        for s in range(0, len(o) - bs + 1, bs):
            ix = o[s:s + bs]
            for g, base in zip(opt.param_groups, (3e-5, 1e-2)):
                g["lr"] = base * min(1.0, (k + 1) / 100) * max(0.02, 1 - k / steps)
            with torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
                e = pool(m, tok(["query: " + A[i] for i in ix] + ["query: " + B[i] for i in ix], padding=True, truncation=True, max_length=64, return_tensors="pt").to(DEV))
            c = (e[:bs].float() * e[bs:].float()).sum(1)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(c * scale + bias, torch.tensor(Y[ix], device=DEV))
            opt.zero_grad()
            amp.scale(loss).backward()
            amp.step(opt)
            amp.update()
            run += float(loss)
            k += 1
        print(f"fold {f} epoch {ep + 1} loss {run / (len(o) // bs):.4f} {time.time() - t:.0f}s", flush=True)
    V = encode(m, tok, ALL)
    if not np.isfinite(V).all():
        sys.exit(f"fold {f}: non-finite vectors, stopped")
    np.save(ROOT / f"data/interim/room_vec_{f}.npy", V.astype(np.float16))
    m.save_pretrained(ROOT / f"data/processed/room_group/encoder_{f}")
    tok.save_pretrained(ROOT / f"data/processed/room_group/encoder_{f}")
    print(f"fold {f}: {len(ALL)} names encoded, {time.time() - t:.0f}s", flush=True)
    del m, opt
    torch.cuda.empty_cache()
if not all(np.isfinite(v).all() for n, v in Z.items() if n != "names"):
    sys.exit("non-finite vectors, nothing written")
np.savez(ROOT / "data/interim/room_emb.npz", **Z)
print("saved", [k for k in Z])
