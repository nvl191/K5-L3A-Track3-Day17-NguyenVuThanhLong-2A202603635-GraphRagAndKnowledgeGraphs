# Benchmark results

25 questions · generator = MODEL_STRONG (`claude-haiku-5-5`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 0.1 / 0.5 · fast 0.1 / 0.5

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 10% | 0% | 3.99 | 1.0 | 80 / 428 | 0.0002 | 0 |
| flat | 90% | 93% | 1.96 | 1.0 | 1583 / 299 | 0.0003 | 0 |
| agentic | 86% | 92% | 3.64 | 2.2 | 3053 / 451 | 0.0005 | 0 |
| wiki | 92% | 98% | 2.25 | 1.0 | 5080 / 367 | 0.0007 | 0 |
| graph | 80% | 90% | 2.45 | 1.0 | 4381 / 397 | 0.0006 | 0 |
| hybrid | 84% | 98% | 2.25 | 1.0 | 4550 / 351 | 0.0006 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 75% | 100% | 75% | 100% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 0% |
| cross_component (n=3) | 0% | 83% | 67% | 83% | 67% | 83% |
| multi_hop (n=4) | 12% | 88% | 75% | 100% | 75% | 62% |
| single_hop (n=13) | 4% | 96% | 96% | 88% | 85% | 92% |
| unanswerable (n=2) | 75% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 132 | 303794 / 168707 | 710.6 | 0.1147 |
| graph | 110 | 214930 / 174227 | 720.7 | 0.1086 |
| communities | 17 | 67976 / 44964 | 187.0 | 0.0293 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q03 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.5 | 0.5 |
| q04 | single_hop | 0.0 | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 |
| q05 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q07 | aggregation | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 1.0 |
| q08 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q09 | cross_component | 0.0 | 0.5 | 0.5 | 0.5 | 1.0 | 1.0 |
| q10 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.0 |
| q12 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q13 | single_hop | 0.0 | 1.0 | 0.5 | 0.5 | 1.0 | 0.5 |
| q14 | cross_component | 0.0 | 1.0 | 0.5 | 1.0 | 0.0 | 0.5 |
| q15 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q16 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q17 | multi_hop | 0.5 | 1.0 | 0.5 | 1.0 | 0.5 | 0.5 |
| q18 | multi_hop | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q19 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 0.5 | 1.0 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 |
| q21 | aggregation | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q22 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q23 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| q24 | unanswerable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
