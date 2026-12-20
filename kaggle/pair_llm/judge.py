"""Scores or fine-tunes one judge on the uncertain hotel pairs. Runs on one GPU, or on two with torchrun. Started by run_jobs.py.

zero   score the band of the development and threshold tiles with a model as downloaded
train  fine-tune (encoder: all weights; generative: LoRA), then score development and threshold tiles, and with --test also the test tiles. The scores of the test
       tiles are written to a file of their own and never compared with the labels here: scripts/train/pair_llm_report.py opens them, once per final candidate.
Every number printed here is from the development and threshold tiles.
"""
import argparse
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.distributed as dist
from sklearn.metrics import average_precision_score, roc_auc_score
from transformers import AutoModel, AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer

from canon.pair_llm import fields, in_band, metres, prompt, say

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["zero", "train"])
ap.add_argument("--base", required=True)
ap.add_argument("--name", required=True)
ap.add_argument("--gen", action="store_true", help="generative model read as yes against no; otherwise an encoder with one output")
ap.add_argument("--style", default="short")
ap.add_argument("--max-len", type=int, default=160)
ap.add_argument("--bs", type=int, default=32, help="per GPU")
ap.add_argument("--eval-bs", type=int, default=128)
ap.add_argument("--lr", type=float, default=2e-5)
ap.add_argument("--epochs", type=float, default=2)
ap.add_argument("--easy", type=int, default=40_000, help="pairs from outside the band added to the training pairs")
ap.add_argument("--old-recipe", action="store_true", help="the cross-encoder of Round 1: band plus half of the rest, no swapping, no dropped fields, hard labels")
ap.add_argument("--rank", type=int, default=16)
ap.add_argument("--smooth", type=float, default=0.05)
ap.add_argument("--drop", type=float, default=0.15, help="share of training pairs that lose a field")
ap.add_argument("--soft", default="", help="parquet a, b, logit of a teacher")
ap.add_argument("--soft-weight", type=float, default=0.7)
ap.add_argument("--score-extra", type=int, default=0, help="also score this many unlabelled uncertain pairs of the train tiles, for distillation")
ap.add_argument("--limit", type=int, default=0, help="smoke test")
ap.add_argument("--minutes", type=float, default=600, help="stop training after this time and go on with scoring")
ap.add_argument("--watch", type=float, default=0, help="score the development tiles after every such part of an epoch and keep the best weights; threshold and test tiles play no part")
ap.add_argument("--test", action="store_true")
ap.add_argument("--swap-eval", action="store_true", help="read every pair in both orders and average")
ap.add_argument("--seed", type=int, default=7)
a = ap.parse_args()
RANK, WORLD = int(os.environ.get("RANK", 0)), int(os.environ.get("WORLD_SIZE", 1))
DEV = f"cuda:{os.environ.get('LOCAL_RANK', 0)}" if torch.cuda.is_available() else "cpu"
if WORLD > 1:
    dist.init_process_group("nccl")
if DEV != "cpu":
    torch.cuda.set_device(DEV)
OUT = Path(os.environ.get("CANON_OUT", "/kaggle/working"))
T0 = time.time()


def log(*x):
    if RANK == 0:
        print(f"[{a.name} {time.time() - T0:6.0f}s]", *x, flush=True)


def find(name):
    hits = [p for r in (os.environ.get("CANON_IN", "/kaggle/input"), str(OUT)) for p in Path(r).rglob(name)]
    if not hits:
        raise SystemExit(f"{name} not found")
    return hits[0]


P = pd.read_parquet(find("pairs.parquet"))
P["band"] = in_band(P.p)
R = pd.read_parquet(find("records.parquet"))
X = pd.read_parquet(find("extra.parquet"), columns=["a", "b", "p", "f_dist_m"]) if (a.score_extra or a.soft) else None
F = {r[0]: fields(*r[1:]) for r in R[["id", "name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]].itertuples(index=False)}
rng = np.random.default_rng(a.seed)
tok = AutoTokenizer.from_pretrained(a.base)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token


def encode(A, B, D, swap=None, drop=None):
    """Token ids of the pairs. swap and drop: arrays of booleans; a dropped field is the kind, the address or the distance."""
    ta, tb, td = [], [], []
    for k, (i, j, d) in enumerate(zip(A, B, D)):
        w = -1 if drop is None or not drop[k] else int(drop_what[k % len(drop_what)])
        x, y = say(F[i], kind=w not in (0, 3), address=w not in (1, 3)), say(F[j], kind=w not in (0, 3), address=w not in (2, 3))
        if swap is not None and swap[k]:
            x, y = y, x
        ta.append(x)
        tb.append(y)
        td.append("an unknown distance" if w == 4 else metres(d))
    if a.gen:
        return tok([prompt(x, y, d, a.style) for x, y, d in zip(ta, tb, td)], truncation=True, max_length=a.max_len + (100 if a.style == "official" else 0), add_special_tokens=False)["input_ids"]
    return tok([f"{d} ; {x}" for x, d in zip(ta, td)], tb, truncation="longest_first", max_length=a.max_len)["input_ids"]


def batch(ids):
    n = max(len(x) for x in ids)
    n = min(n + (-n) % 8, 4096)
    t = torch.full((len(ids), n), tok.pad_token_id)
    m = torch.zeros((len(ids), n), dtype=torch.long)
    for k, x in enumerate(ids):
        t[k, :len(x)], m[k, :len(x)] = torch.tensor(x), 1
    return t.to(DEV, non_blocking=True), m.to(DEV, non_blocking=True)


# ---------------------------------------------------------------------------- model
HALF = torch.float16
if a.gen:
    M = AutoModelForCausalLM.from_pretrained(a.base, dtype=HALF, attn_implementation="sdpa").to(DEV)
    W = M.get_output_embeddings().weight
    yes, no = tok.convert_tokens_to_ids("yes"), tok.convert_tokens_to_ids("no")
    DIFF = (W[yes].detach().float() - W[no].detach().float())
    M.config.use_cache = False
    if a.mode == "train":
        from peft import LoraConfig, get_peft_model
        M = get_peft_model(M, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"], bias="none", task_type="CAUSAL_LM"))
        for q in M.parameters():
            if q.requires_grad:
                q.data = q.data.float()
        M.enable_input_require_grads()
        M.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    body = (M.base_model.model if a.mode == "train" else M).model

    def forward(ids, m):
        h = body(input_ids=ids, attention_mask=m).last_hidden_state
        return (h[torch.arange(len(ids), device=ids.device), m.sum(1) - 1].float() @ DIFF)
else:
    M = AutoModelForSequenceClassification.from_pretrained(a.base, num_labels=1, dtype=torch.float32, trust_remote_code=False).to(DEV)

    def forward(ids, m):
        return M(input_ids=ids, attention_mask=m).logits.squeeze(-1).float()


class Net(torch.nn.Module):  # DDP needs one module whose forward is the whole step
    def __init__(self):
        super().__init__()
        self.m = M

    def forward(self, ids, m):
        return forward(ids, m)


params = [q for q in M.parameters() if q.requires_grad]
log(f"{a.base}: {sum(q.numel() for q in M.parameters()) / 1e6:.0f} M parameters, {sum(q.numel() for q in params) / 1e6:.1f} M trained, world {WORLD}, "
    f"{torch.cuda.get_device_name() if DEV != 'cpu' else 'cpu'}")


@torch.inference_mode()
def score(A, B, D):
    """Scores on all GPUs, longest first so that a batch that does not fit shows at once."""
    M.eval()
    mine = np.arange(RANK, len(A), WORLD)
    out = np.zeros(len(A), np.float32)
    for sw in ((False, True) if a.swap_eval else (False,)):
        ids = encode(A[mine], B[mine], D[mine], swap=np.full(len(mine), sw))
        o = np.argsort([-len(x) for x in ids], kind="stable")
        for s in range(0, len(o), a.eval_bs):
            k = o[s:s + a.eval_bs]
            with torch.autocast("cuda", dtype=HALF, enabled=DEV != "cpu"):
                z = forward(*batch([ids[i] for i in k]))
            out[mine[k]] += z.float().cpu().numpy() / (2 if a.swap_eval else 1)
    if WORLD > 1:
        t = torch.from_numpy(out).to(DEV)
        dist.all_reduce(t)
        out = t.cpu().numpy()
    if not np.isfinite(out).all():
        log("NON-FINITE scores:", int((~np.isfinite(out)).sum()), "of", len(out))
        out = np.nan_to_num(out, nan=0.0, posinf=30, neginf=-30)
    return out


def lgt(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def report(G, z):
    """Development and threshold tiles only."""
    r = {}
    for nme, k in (("development", (G.part == 0) & (G.fold == 4)), ("threshold", G.part == 1)):
        y, p, s = G.y[k].to_numpy(), G.p[k].to_numpy(), z[k.to_numpy()]
        if len(y) and 0 < y.mean() < 1:
            r[nme] = {"pairs": len(y), "matches": float(y.mean())}
            for w, v in (("today", p), ("judge", s), ("both, plain sum of log odds", lgt(p) + s)):
                r[nme][w] = {"ap": round(float(average_precision_score(y, v)), 4), "auc": round(float(roc_auc_score(y, v)), 4)}
    return r


DEV_PAIRS = P[P.band & (((P.part == 0) & (P.fold == 4)) | (P.part == 1))]
if a.limit:
    DEV_PAIRS = DEV_PAIRS.sample(min(a.limit, len(DEV_PAIRS)), random_state=1)


def final(model_saved=None):
    G = DEV_PAIRS
    t = time.time()
    z = score(G.a.to_numpy(), G.b.to_numpy(), G.f_dist_m.to_numpy())
    speed = len(G) * (2 if a.swap_eval else 1) / (time.time() - t)
    res = {"name": a.name, "base": a.base, "args": vars(a), "band": report(G, z), "pairs_per_second": round(speed, 1), "gpus": WORLD, "minutes": round((time.time() - T0) / 60, 1), **INFO}
    if RANK == 0:
        G[["a", "b", "part", "fold"]].assign(logit=z).to_parquet(OUT / f"{a.name}_scores.parquet", index=False)
        (OUT / f"{a.name}_metrics.json").write_text(json.dumps(res, indent=1))
    log(json.dumps(res["band"]), f"{speed:.0f} pairs/s")
    if a.test:
        G = P[P.band & (P.part == 2)]
        G = G.iloc[:a.limit] if a.limit else G
        z = score(G.a.to_numpy(), G.b.to_numpy(), G.f_dist_m.to_numpy())
        if RANK == 0:
            G[["a", "b", "part", "fold"]].assign(logit=z).to_parquet(OUT / f"{a.name}_sealed_test.parquet", index=False)
        log("test tiles scored, not opened:", len(G))
    if a.score_extra:
        G = X[in_band(X.p)]
        G = G.sample(min(a.limit or a.score_extra, len(G)), random_state=3)
        z = score(G.a.to_numpy(), G.b.to_numpy(), G.f_dist_m.to_numpy())
        if RANK == 0:
            G[["a", "b"]].assign(logit=z).to_parquet(OUT / f"{a.name}_extra.parquet", index=False)
        log("unlabelled pairs scored:", len(G))


INFO: dict = {}
if a.mode == "zero":
    final()
    raise SystemExit

# ---------------------------------------------------------------------------- training pairs: train tiles, groups 0 to 3
T = P[(P.part == 0) & (P.fold != 4)]
if a.old_recipe:
    T = T[T.band | (rng.random(len(T)) < 0.5)]
    a.smooth = a.drop = 0.0
else:
    rest = T[~T.band]
    T = pd.concat([T[T.band], rest.sample(min(a.easy, len(rest)), random_state=a.seed)])
T = T[["a", "b", "f_dist_m", "y"]].assign(w=1.0)
target = T.y.to_numpy(np.float32) * (1 - a.smooth) + a.smooth / 2
if a.soft:  # a teacher's opinion: mixed with the label where there is one, alone on the unlabelled pairs
    S = pd.concat([pd.read_parquet(q) for q in sorted(find(a.soft).parent.glob(a.soft))]).drop_duplicates(["a", "b"])
    t = T.merge(S, on=["a", "b"], how="left")
    q = 1 / (1 + np.exp(-t.logit.to_numpy()))
    target = np.where(np.isfinite(q), (1 - a.soft_weight) * target + a.soft_weight * np.nan_to_num(q), target).astype(np.float32)
    U = X.merge(S, on=["a", "b"])
    INFO["soft"] = {"labelled_with_teacher": int(np.isfinite(q).sum()), "unlabelled": len(U)}
    T = pd.concat([T, U[["a", "b", "f_dist_m"]].assign(y=-1, w=1.0)])
    target = np.concatenate([target, 1 / (1 + np.exp(-U.logit.to_numpy()))]).astype(np.float32)
if a.limit:
    k = rng.choice(len(T), min(a.limit * 4, len(T)), replace=False)
    T, target = T.iloc[k], target[k]
A, B, D = T.a.to_numpy(), T.b.to_numpy(), T.f_dist_m.to_numpy()
INFO["training_pairs"] = len(T)
net = torch.nn.parallel.DistributedDataParallel(Net(), device_ids=[DEV]) if WORLD > 1 else Net()
decay = [q for q in params if q.ndim > 1]
opt = torch.optim.AdamW([{"params": decay, "weight_decay": 0.01}, {"params": [q for q in params if q.ndim <= 1], "weight_decay": 0.0}], lr=a.lr)
per_epoch = len(T) // (a.bs * WORLD)
steps = int(per_epoch * a.epochs)
warm = max(1, int(0.06 * steps))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / warm, max(0.02, 0.5 * (1 + math.cos(math.pi * max(0, s - warm) / max(1, steps - warm))))))
amp = torch.amp.GradScaler("cuda", init_scale=1024, enabled=DEV != "cpu")
log(f"{len(T):,} training pairs, {steps} steps of {a.bs} x {WORLD}")
CK = OUT / f"{a.name}_resume.pt"
start = 0
old = [p for r in ("/kaggle/input", str(OUT)) for p in Path(r).rglob(f"{a.name}_resume.pt")] if not a.limit else []
if old:
    c = torch.load(old[0], map_location="cpu")
    for q, v in zip(params, c["params"]):
        q.data.copy_(v.to(q.device))
    opt.load_state_dict(c["opt"])
    sched.load_state_dict(c["sched"])
    start = c["step"]
    log("resumed at step", start)
step, t0, seen, run, saved, stop = 0, time.time(), 0, 0.0, time.time(), False
look, best, kept, seen_dev = int(per_epoch * a.watch), -1.0, None, []
DV = DEV_PAIRS[(DEV_PAIRS.part == 0) & (DEV_PAIRS.fold == 4)]


def peek():
    """Development tiles only. Every process scores its share, so all of them keep the same weights."""
    global best, kept
    z = score(DV.a.to_numpy(), DV.b.to_numpy(), DV.f_dist_m.to_numpy())
    v = float(average_precision_score(DV.y, z))
    seen_dev.append([round(step / per_epoch, 2), round(v, 4)])
    log(f"epoch {step / per_epoch:.2f}: development tiles, average precision in the band {v:.4f}")
    if v > best:
        best, kept = v, [q.detach().cpu().clone() for q in params]


for ep in range(math.ceil(a.epochs)):
    g = np.random.default_rng(1000 * a.seed + ep)
    order = g.permutation(len(T))
    swap = np.zeros(len(T), bool) if a.old_recipe else g.random(len(T)) < 0.5
    drop = g.random(len(T)) < a.drop
    drop_what = g.integers(0, 5, 99_991)
    big = a.bs * WORLD * 40
    for c0 in range(0, len(order), big):
        chunk = order[c0:c0 + big]
        if stop or step >= steps or len(chunk) < a.bs * WORLD:
            break
        if step + len(chunk) // (a.bs * WORLD) <= start:  # already done before the restart
            step += len(chunk) // (a.bs * WORLD)
            continue
        ids = encode(A[chunk], B[chunk], D[chunk], swap[chunk], drop[chunk])
        o = np.argsort([len(x) for x in ids], kind="stable")
        groups = [o[s:s + a.bs * WORLD] for s in range(0, len(o) - a.bs * WORLD + 1, a.bs * WORLD)]  # similar lengths together, equal work for both GPUs
        for k in g.permutation(len(groups)):
            if step >= steps:
                break
            M.train()
            sel = groups[k][RANK::WORLD]
            with torch.autocast("cuda", dtype=HALF, enabled=DEV != "cpu"):
                z = net(*batch([ids[i] for i in sel]))
            loss = torch.nn.functional.binary_cross_entropy_with_logits(z.float(), torch.from_numpy(target[chunk[sel]]).to(DEV))
            opt.zero_grad(set_to_none=True)
            amp.scale(loss).backward()
            amp.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            amp.step(opt)
            amp.update()
            sched.step()
            step += 1
            seen += a.bs * WORLD
            run = 0.98 * run + 0.02 * float(loss) if run else float(loss)
            if look and step % look == 0:
                peek()
            if step % 200 == 0 or step == 20:
                sp = seen / (time.time() - t0)
                log(f"step {step}/{steps} loss {run:.4f} {sp:.0f} pairs/s, {(steps - step) * a.bs * WORLD / sp / 60:.0f} min left, scale {amp.get_scale():.0f}")
                if not math.isfinite(run):
                    raise SystemExit("loss is not finite")
        late = torch.tensor([float((time.time() - t0) / 60 > a.minutes)], device=DEV)
        if WORLD > 1:
            dist.broadcast(late, 0)
        stop = bool(late.item())
        if RANK == 0 and time.time() - saved > 1200 and not a.limit:
            torch.save({"params": [q.data.cpu() for q in params], "opt": opt.state_dict(), "sched": sched.state_dict(), "step": step}, str(CK) + ".tmp")
            os.replace(str(CK) + ".tmp", CK)
            saved = time.time()
            log("checkpoint at step", step)
if look:
    if step % look:
        peek()
    for q, v in zip(params, kept):
        q.data.copy_(v.to(q.device))
    INFO["development_by_epoch"], INFO["kept"] = seen_dev, best
INFO.update(steps=step, training_minutes=round((time.time() - t0) / 60, 1), stopped_early=stop, last_loss=run)
if RANK == 0:
    d = OUT / f"{a.name}_model"
    if a.gen:
        M.save_pretrained(d)
    else:
        M.half().save_pretrained(d)
        M.float()
    tok.save_pretrained(d)
    CK.unlink(missing_ok=True)
log("trained", INFO)
final()
if WORLD > 1:
    dist.barrier()
    dist.destroy_process_group()
