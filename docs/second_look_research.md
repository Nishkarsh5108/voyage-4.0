# The second look: what others did, and what we took

Read on 20 Dec 2026, before the second look was built. The question: which open model should decide the hotel and room pairs that our small model is unsure about?

"Read" means the page itself was opened. "Summary" means the figure comes from a machine-made summary of a long page and was not checked line by line.

## What the winners really did

**Foursquare Location Matching 2022** (places, the contest closest to ours; 1,079 teams). Read: [1st place](https://www.kaggle.com/competitions/foursquare-location-matching/writeups/re-waiwai-1st-place-solution).
- Four steps: candidates by distance and by name, LightGBM, then transformers on what is left, then a post-process that merges groups which share more than half of their members.
- LightGBM keeps about 10 % of the candidates, so the expensive models read few pairs. This is our design too.
- The transformers (xlm-roberta-large, mdeberta-v3-base) read name, category, address and city **together with 70 to 90 of the LightGBM features**.
- Score on their own folds: LightGBM 0.875, mdeberta 0.907, all together 0.911, after the post-process 0.9166. The weights of the mix were 0.38 mdeberta, 0.32 CatBoost, 0.29 xlm-roberta, 0.01 LightGBM.
- Their public score of 0.97 came from a leak, not from models.

**Shopee Product Matching 2021.** Read: [1st](https://www.kaggle.com/competitions/shopee-product-matching/writeups/upstage-making-ai-beneficial-1st-place-solution-fr), [2nd](https://www.kaggle.com/competitions/shopee-product-matching/writeups/lyaka-tkm-2nd-place-solution-matching-prediction-b).
- 1st: embeddings trained with ArcFace. The jump came from using the neighbours of a product (0.757 to 0.793), not from better encoders.
- 2nd: LightGBM and a small graph network over text and image similarities, with features such as the mean similarity of an item's nearest neighbours. **How strong the rivals are is evidence.**

**Eedi Misconceptions 2024.** Read: [1st place](https://www.kaggle.com/competitions/eedi-mining-misconceptions-in-mathematics/writeups/mth-101-1st-place-detailed-solution), [code](https://github.com/rbiswasfc/eedi-mining-misconceptions).
- A chain of judges, each larger and each reading fewer candidates: Qwen2.5 14B, then 32B (+0.010), then 72B (+0.013). Read as the odds of one answer token.
- Trained with teacher scores (distillation) and much synthetic data. LoRA, not QLoRA, for speed. The author's advice: choose the backbone, then work on the data; distillation "almost always" helps.
- The [8th place](https://www.kaggle.com/competitions/eedi-mining-misconceptions-in-mathematics/writeups/yannan-chen-8th-place-solution) reports a gain from shrinking the LoRA weights when merging (search result only, not read).

**KDD Cup 2022, Amazon ESCI** (query and product pairs). Read: [1st place, task 1](https://arxiv.org/abs/2208.02958).
- Cross-encoders. mDeBERTa alone 0.8930; cleaning 0.8960; self-distillation and pseudo-labels 0.8982; label smoothing "because of noisy labels" 0.8990; larger model with adversarial training 0.9022; ensemble 0.9057.
- Self-distillation: target = 0.7 x label + 0.3 x the model's own out-of-fold opinion.

**KDD Cup 2024.** Read: [winner](https://arxiv.org/abs/2408.04658): Qwen2-72B with QLoRA (rank 64), one model per track, adapters scaled down by "wise-ft" against a shift in the data. Eight A100 for a day: out of our reach.

**Quora Question Pairs 2017.** Read: [1st place](https://www.kaggle.com/competitions/quora-question-pairs/writeups/dl-guys-1st-place-solution): the best single models were networks that read the text **and** the hand-made features; counts of neighbours in the graph of pairs were the strongest features.

**Avito Duplicate Ads 2016.** Read: [2nd place](https://www.kaggle.com/competitions/avito-duplicate-ads-detection/writeups/thequants-2nd-place-solution-thequants): 587 hand-made features. They also report that a random validation split misled them until no item was on both sides.

**SIGMOD contests.** Read: [2021](https://transactionalblog.pages.dev/sigmod-contest/2021.html), [2022](https://transactionalblog.pages.dev/sigmod-contest/2022.html). 2021 was matching, 2022 only candidate search. The pages name the winners but not the methods, so nothing is taken from them.

**Hotels and rooms.** We found no paper on matching hotels or rooms with a language model. What exists comes from vendors:
- [Cupid's room matching](https://docs.cupid.travel/reference/roommatch) scores every supplier room against every reference room with a "multilingual cross-encoder", then calibrates. No accuracy is given.
- [Overture](https://docs.overturemaps.org/guides/places/), one of our two open sources, matches places with embeddings for candidates and an XGBoost classifier for pairs, trained on labels from people and from two language models that must agree. So the provider of 3 million of our records also uses a small tree model for the pairs.

## Papers

| Paper | What it says for us |
|---|---|
| [Beyond Scale and Generation, 2026](https://arxiv.org/abs/2607.24688): 1,215 fine-tuned Qwen3 models on 9 matching sets (partly summary) | After fine-tuning, 0.6B reaches F1 84.4, 4B 86.8, 8B 87.7 when read as yes / no, against 83.0 / 84.1 / 84.1 with a classification head. **4B is nearly as good as 8B.** LoRA of rank 8 is enough. Yes / no also carries over better to other data |
| [Fine-tuning LLMs for entity matching, 2024](https://arxiv.org/abs/2409.08185) | Fine-tuning lifts small models a lot (Llama 8B), large ones little. It hurts on data of another kind |
| [AnyMatch, 2024](https://arxiv.org/abs/2409.04073) | A tuned GPT-2 of 124 M parameters comes within 4.4 % of GPT-4 at a tiny part of the cost. Train on the hard pairs, show both orders of a pair |
| [MatchGPT](https://arxiv.org/abs/2310.11244) | Untrained large models do well; tuned small ones fall 36 to 56 F1 points on kinds of records they never saw |
| [WDC Products](https://arxiv.org/abs/2301.09521) | Every matcher drops on unseen things and on hard pairs. So: split by place, judge inside the uncertain band |
| [OpenSanctions Pairs, 2026](https://arxiv.org/abs/2603.11051) (partly summary) | An 8B model drops from 88 to 59 F1 when the two names are in different scripts |
| [Omni, 2025](https://arxiv.org/abs/2508.06584) (summary) | On place records a 132 M model beats fine-tuned 8B models, at about 1/150 of the time |
| [Jellyfish](https://arxiv.org/abs/2312.01678) | 7B to 13B. The paper is under a non-commercial licence and we did not find a clear one for the weights: not taken |
| Ditto | Known only through the papers above, where newer small models beat it |

## Models and licences

Checked on the model cards on 20 Dec 2026.

| Model | Size | Licence | Note |
|---|---:|---|---|
| [Qwen3-Reranker-4B](https://huggingface.co/Qwen/Qwen3-Reranker-4B) / [0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) | 4 B / 0.6 B | Apache-2.0 | 100+ languages, read as yes / no |
| [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | 0.57 B | Apache-2.0 | multilingual cross-encoder on XLM-RoBERTa large |
| [mmBERT-small](https://huggingface.co/jhu-clsp/mmBERT-small) / [base](https://huggingface.co/jhu-clsp/mmBERT-base) | 0.14 / 0.31 B | MIT | 2025, 1,800 languages, plain encoder |
| [mDeBERTa-v3-base](https://huggingface.co/microsoft/mdeberta-v3-base) | 0.28 B | MIT | winner in 2022, known trouble in 16-bit training |
| [gte-multilingual-reranker-base](https://huggingface.co/Alibaba-NLP/gte-multilingual-reranker-base) | 0.31 B | Apache-2.0 | needs code from the model page, so not taken |
| [mxbai-rerank-base-v2](https://huggingface.co/mixedbread-ai/mxbai-rerank-base-v2) | 0.5 B | Apache-2.0 | Qwen2 based, no clear advantage over Qwen3 |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) / 2B | 4 B / 2 B | Apache-2.0 | Feb 2026, newer, but a vision model of a new design; not proven on the old T4 cards of Kaggle |
| jina-reranker-v2-base-multilingual | 0.28 B | CC BY-NC | not for commercial use: excluded |

We found no official reranker of the Qwen3.5 family.

## What we take

| Idea | Who won with it | Fits our data and time? | Take it? |
|---|---|---|---|
| Small model first, expensive judge only on the uncertain rest | Foursquare 1st, Eedi 1st | yes, we already have the first half | **yes** |
| Fine-tuned 4B reranker, LoRA, read as yes / no | Eedi 1st (14B to 72B), 2026 Qwen3 study | 4B fits a Kaggle T4; 14B and up do not fit the time | **yes, as teacher** |
| Distil the large judge into a small one | Eedi 1st, ESCI 1st | yes: 700,000 unlabelled uncertain pairs are exported for it | **yes** |
| Mix judge and tree model in a second small model | Foursquare 1st, Quora 1st, Shopee 2nd | yes | **yes** |
| Strength of the rival candidates as features | Shopee 1st and 2nd, Quora 1st | yes, free of charge | **yes, also as a control without any language model** |
| Address, brand and kind of place in the text | Foursquare 1st | yes; today's model does not read them | **yes, and in the control too**, or the judge gets credit for the address |
| Label smoothing against noisy labels | ESCI 1st | yes, our labels are noisy | **yes** |
| Adversarial training (FGM, AWP) | Foursquare 1st, ESCI 1st | about doubles training time | only if time is left |
| Listwise judging of all candidates together | Eedi 1st | most hotels have few candidates | no |
| Synthetic data from a paid model | Eedi 1st, 2nd | no paid APIs | no |
| Ensemble of many large models | all winners | cost counts against us | no |

## The three candidates

1. **Qwen3-Reranker-4B**, LoRA: the large judge and the teacher.
2. **bge-reranker-v2-m3**, fully fine-tuned: the middle size, an encoder of the kind that won Foursquare.
3. **mmBERT-small**, distilled from the best of the two: the one that has to run on the laptop.

Our old recipe (xlm-roberta-base, as in `kaggle/city_xenc`) is trained again on the same pairs as the yardstick.

What the reading makes us expect: a gain inside the uncertain band, a small one on the whole, because our labels are already the limit at the top. The largest risk is the one the
papers repeat: a tuned model loses much on data of another kind, and TBO's records are of another kind than open map data. So TBO gets its own test.
