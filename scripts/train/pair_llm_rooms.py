"""Fine-tunes a room judge on the laptop: are two room names of one hotel the same room? Nothing is uploaded, TBO's data stays here.

Cross-fitted like scripts/train/room_encoders.py: three judges, each trained without a third of the training hotels. Every pair is scored by all three; the report uses, for a training
hotel, only the judge that never saw it, and for threshold and test hotels the mean.

Input : data/interim/room_pairs.parquet (labels from photos and sizes), data/interim/pair_llm/room_need.parquet
Output: data/interim/pair_llm/room_<name>_<fold>.parquet (one score per row of room_need), reports only as aggregates
Usage : .venv-llm\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms.py --base Qwen/Qwen3-Reranker-0.6B --gen --name qwen06 [--fold 0] [--four-bit] [--limit 400]
"""
import argparse
import hashlib
import math
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score

os.environ["USE_HUB_KERNELS"] = "0"  # transformers would otherwise download and run optional code from the Hub
from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True)
ap.add_argument("--name", required=True)
ap.add_argument("--gen", action="store_true")
ap.add_argument("--four-bit", action="store_true")
ap.add_argument("--zero", action="store_true", help="score the threshold pairs with the model as downloaded")
ap.add_argument("--fold", type=int, default=-1)
ap.add_argument("--bs", type=int, default=16)
ap.add_argument("--eval-bs", type=int, default=64)
ap.add_argument("--epochs", type=float, default=2)
ap.add_argument("--lr", type=float, default=1e-4)
ap.add_argument("--rank", type=int, default=16)
ap.add_argument("--smooth", type=float, default=0.05)
ap.add_argument("--labels", choices=["all", "real"], default="all", help="all: the labels of room_truth.py; real: those of pair_llm_rooms_evidence.py, pairs the rules allow to be joined")
ap.add_argument("--seeds", type=int, default=1, help="judges per fold; their scores are averaged, because single runs differ by 2 to 3 points")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--full", action="store_true", help="train all weights instead of LoRA; for small encoders")
ap.add_argument("--freeze-words", action="store_true", help="keep the word table as it is; saves memory")
ap.add_argument("--watch", type=float, default=0, help="score the threshold hotels after every such part of an epoch and stop there: for choosing a setting, nothing is written")
a = ap.parse_args()
ROOT = Path(__file__).resolve().parents[2]
D, DEV = ROOT / "data/interim/pair_llm", "cuda"
torch.cuda.set_per_process_memory_fraction(0.92)  # Windows would otherwise spill into main memory and run 50 times slower
OFFICIAL = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n'
            "<|im_start|>user\n<Instruct>: Both texts are room names of the hotel {h}. Answer yes only if a guest who books one gets the same room as with the other; bed and view may differ.\n"
            "<Query>: {a}\n<Document>: {b}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
fold_of = lambda c: int(hashlib.md5(("fold" + c).encode()).hexdigest()[:8], 16) % 3  # noqa: E731  same as room_encoders.py
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet") if a.labels == "all" else pd.read_parquet(D / "room_evidence_pairs.parquet")
P["w"] = 1.0 if a.labels == "all" else 1 / P.groupby("family_pair")["y"].transform("size")  # one vote for each pair of families
N = pd.read_parquet(D / "room_need.parquet")
P["hotel"] = P["code"].map(N.drop_duplicates("code").set_index("code")["hotel"]).fillna("")
P["fold"] = P["code"].map(fold_of)
VA, TR = P[P["split"] == "val"], P[P["split"] == "train"]
tok = AutoTokenizer.from_pretrained(a.base)
T0 = time.time()
log = lambda *x: print(f"[{a.name} {time.time() - T0:6.0f}s]", *x, flush=True)  # noqa: E731


def encode(h, x, y):
    if a.gen:
        t = [OFFICIAL.format(h=u[:60], a=v, b=w) for u, v, w in zip(h, x, y)] if a.zero else [f"Hotel: {u[:60]}\nA: {v}\nB: {w}\nSame room (yes or no):" for u, v, w in zip(h, x, y)]
        return tok(t, truncation=True, max_length=220, add_special_tokens=False)["input_ids"]
    return tok([f"{v} | {u[:60]}" for u, v in zip(h, x)], list(y), truncation="longest_first", max_length=128)["input_ids"]


def batch(ids):
    n = max(map(len, ids))
    n += (-n) % 8
    t, m = torch.full((len(ids), n), tok.pad_token_id), torch.zeros((len(ids), n), dtype=torch.long)
    for k, x in enumerate(ids):
        t[k, :len(x)], m[k, :len(x)] = torch.tensor(x), 1
    return t.to(DEV), m.to(DEV)


def load(seed=7):
    torch.manual_seed(seed)
    if a.gen:
        kw = {}
        if a.four_bit:
            from transformers import BitsAndBytesConfig
            kw = {"quantization_config": BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True), "device_map": {"": 0}}
        m = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, attn_implementation="sdpa", **kw)
        m = m if a.four_bit else m.to(DEV)
        W = m.get_output_embeddings().weight
        d = W[tok.convert_tokens_to_ids("yes")].detach().float() - W[tok.convert_tokens_to_ids("no")].detach().float()
        m.config.use_cache = False
    else:
        m, d = AutoModelForSequenceClassification.from_pretrained(a.base, num_labels=1, dtype=torch.float32).to(DEV), None
    if a.freeze_words:
        m.get_input_embeddings().weight.requires_grad_(False)
    if not a.zero and not a.full:
        from peft import LoraConfig, get_peft_model
        if a.four_bit:
            from peft import prepare_model_for_kbit_training
            m = prepare_model_for_kbit_training(m, use_gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False})
        target = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"] if a.gen else ["query", "key", "value", "dense"]
        m = get_peft_model(m, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules=target, bias="none", task_type="CAUSAL_LM" if a.gen else "SEQ_CLS"))
        for q in m.parameters():
            if q.requires_grad:
                q.data = q.data.float()
        if not a.four_bit:
            m.enable_input_require_grads()
            m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    body = (m if a.zero else m.base_model.model).model if a.gen else None

    def forward(ids, k):
        if not a.gen:
            with torch.autocast("cuda", dtype=torch.float16 if a.full else torch.bfloat16):
                return m(input_ids=ids, attention_mask=k).logits.squeeze(-1).float()
        with torch.autocast("cuda", dtype=torch.bfloat16):
            h = body(input_ids=ids, attention_mask=k).last_hidden_state
        return h[torch.arange(len(ids), device=ids.device), k.sum(1) - 1].float() @ d
    return m, forward


@torch.inference_mode()
def score(m, forward, G, both=True):
    """Mean of both reading orders, or one order only."""
    m.eval()
    torch.cuda.empty_cache()
    out = np.zeros(len(G), np.float32)
    for x, y in (("name_a", "name_b"), ("name_b", "name_a"))[:2 if both else 1]:
        ids = encode(G["hotel"].tolist(), G[x].tolist(), G[y].tolist())
        o = np.argsort([-len(i) for i in ids], kind="stable")
        for s in range(0, len(o), a.eval_bs):
            k = o[s:s + a.eval_bs]
            out[k] += forward(*batch([ids[i] for i in k])).float().cpu().numpy() / (2 if both else 1)
    if not np.isfinite(out).all():
        raise SystemExit("non-finite scores")
    return out


if a.limit:
    VA, TR, N = VA.sample(a.limit, random_state=1), TR.sample(3 * a.limit, random_state=1), N.sample(a.limit, random_state=1)
if a.zero:
    m, f = load()
    z = score(m, f, VA)
    log("as downloaded, threshold hotels: average precision", round(average_precision_score(VA["y"], z, sample_weight=VA["w"]), 4), "pairs", len(VA))
    raise SystemExit
for fold in range(3) if a.fold < 0 else [a.fold]:
    done = D / f"room_{a.name}_{fold}.parquet"
    if done.exists() and not a.limit:
        log("fold", fold, "exists")
        continue
    T = TR[TR["fold"] != fold]
    H, A, B, y = T["hotel"].tolist(), T["name_a"].tolist(), T["name_b"].tolist(), T["y"].to_numpy(np.float32) * (1 - a.smooth) + a.smooth / 2
    W = T["w"].to_numpy(np.float32) / T["w"].mean()
    Zv, Zn = [], []
    for seed in range(a.seeds):
        m, forward = load(7 + seed)
        par = [q for q in m.parameters() if q.requires_grad]
        opt = torch.optim.AdamW(par, lr=a.lr, weight_decay=0.01)
        steps, g = int(len(T) // a.bs * a.epochs), np.random.default_rng(7 + fold + 100 * seed)
        warm, step, t0, run, amp = max(1, int(0.06 * steps)), 0, time.time(), 0.0, torch.amp.GradScaler('cuda', init_scale=1024, enabled=a.full)
        look = max(1, int(len(T) // a.bs * a.watch)) if a.watch else 0
        while step < steps:
            order = g.permutation(len(T))
            for c0 in range(0, len(order) - a.bs + 1, a.bs * 40):
                c = order[c0:c0 + a.bs * 40]
                sw = g.random(len(c)) < 0.5
                ids = encode([H[i] for i in c], [B[i] if s else A[i] for i, s in zip(c, sw)], [A[i] if s else B[i] for i, s in zip(c, sw)])
                o = np.argsort([len(x) for x in ids], kind="stable")
                for s in g.permutation(len(o) // a.bs):
                    if step >= steps:
                        break
                    k = o[s * a.bs:(s + 1) * a.bs]
                    m.train()
                    loss = torch.nn.functional.binary_cross_entropy_with_logits(forward(*batch([ids[i] for i in k])), torch.from_numpy(y[c[k]]).to(DEV), weight=torch.from_numpy(W[c[k]]).to(DEV))
                    for q in opt.param_groups:
                        q["lr"] = a.lr * min((step + 1) / warm, max(0.02, 0.5 * (1 + math.cos(math.pi * max(0, step - warm) / max(1, steps - warm)))))
                    opt.zero_grad(set_to_none=True)
                    amp.scale(loss).backward()
                    amp.unscale_(opt)
                    torch.nn.utils.clip_grad_norm_(par, 1.0)
                    amp.step(opt)
                    amp.update()
                    step += 1
                    if look and step % look == 0:
                        log(f"fold {fold} epoch {step * a.bs / len(T):.2f}: threshold hotels, average precision {average_precision_score(VA['y'], score(m, forward, VA), sample_weight=VA['w']):.4f}, loss {run:.4f}")
                    run = 0.98 * run + 0.02 * loss.item() if run else loss.item()
                    if step % 100 == 0 or step == 10:
                        v = step * a.bs / (time.time() - t0)
                        log(f"fold {fold} step {step}/{steps} loss {run:.4f} {v:.0f} pairs/s, {(steps - step) * a.bs / v / 60:.0f} min left, {torch.cuda.max_memory_allocated() / 2**30:.1f} GB")
        if a.watch:
            del m, forward, opt, par
            torch.cuda.empty_cache()
            continue
        z = score(m, forward, VA)
        Zv.append(z)
        log(f"fold {fold} seed {seed}: threshold hotels, average precision {average_precision_score(VA['y'], z, sample_weight=VA['w']):.4f}, mean so far {average_precision_score(VA['y'], np.mean(Zv, axis=0), sample_weight=VA['w']):.4f}")
        t = time.time()
        Zn.append(score(m, forward, N, both=False))
        log(f"fold {fold} seed {seed}: {len(N):,} pairs read in {time.time() - t:.0f}s")
        if not a.limit:
            m.save_pretrained(ROOT / f"data/processed/pair_llm/room_{a.name}_{fold}_{seed}")
        del m, forward, opt, par
        torch.cuda.empty_cache()
    if not a.limit and not a.watch:
        N[["code", "name_a", "name_b"]].assign(logit=np.mean(Zn, axis=0)).to_parquet(done, index=False)
log("done")
