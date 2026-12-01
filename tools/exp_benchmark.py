"""Checkpoint 7: break-even, bootstrap intervals, recall vs accuracy. Reads results, no LLM calls.

    python -m tools.exp_benchmark                       # numbers for the report
    python -m tools.exp_benchmark --failures            # every retrieval answer scored below 1
    python -m tools.exp_benchmark --show wiki:q13 ...   # one answer with reference and judge reason
"""
from __future__ import annotations

import argparse
import json
import random

from kb import config
from kb.benchmark import RESULTS, load_questions

SYSTEMS = ["closed_book", "flat", "agentic", "wiki", "graph", "hybrid"]
HARD = ("multi_hop", "cross_component", "conflict")


def rows() -> dict[tuple[str, str], dict]:
    return {(r["system"], r["id"]): r for r in map(json.loads, RESULTS.read_text().splitlines())}


def mean(xs) -> float:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


def summary(res: dict) -> None:
    ids = [q["id"] for q in load_questions()]
    types = {q["id"]: q["type"] for q in load_questions()}
    score = {s: [res[s, i]["score"] for i in ids] for s in SYSTEMS}

    print("== per system (exact means) ==")
    for s in SYSTEMS:
        rs = [res[s, i] for i in ids]
        print(f"{s:12s} acc {100 * mean(score[s]):5.1f}  hard-group acc "
              f"{100 * mean(res[s, i]['score'] for i in ids if types[i] in HARD):5.1f}  "
              f"cost/q {mean(r['cost_usd'] for r in rs):.6f}  in {mean(r['input_tokens'] for r in rs):6.0f}  "
              f"out {mean(r['output_tokens'] for r in rs):4.0f}  calls {mean(r['calls'] for r in rs):.2f}  "
              f"empty answers {sum(not r['answer'].strip() for r in rs)}")

    print("\n== break-even: index cost / (per-question saving) ==")
    index = json.loads((config.OUT / "index_costs.json").read_text())
    for system, name in (("wiki", "wiki"), ("graph", "graph"), ("hybrid", "graph")):
        for baseline in ("flat", "agentic"):
            saving = (mean(res[baseline, i]["cost_usd"] for i in ids) - mean(res[system, i]["cost_usd"] for i in ids))
            verdict = f"{index[name]['cost_usd'] / saving:.0f} questions" if saving > 0 else "never"
            print(f"{system:7s} vs {baseline:8s} index ${index[name]['cost_usd']:.4f}  "
                  f"saving/q ${saving:+.6f}  -> {verdict}")

    print("\n== paired bootstrap, 1000 resamples of the 25 questions, accuracy difference (points) ==")
    rng = random.Random(17)
    samples = [[rng.randrange(len(ids)) for _ in ids] for _ in range(1000)]
    for a, b in (("wiki", "flat"), ("agentic", "flat"), ("graph", "flat"), ("hybrid", "flat"),
                 ("wiki", "graph"), ("wiki", "hybrid"), ("hybrid", "graph"), ("flat", "closed_book")):
        diffs = sorted(100 * mean(score[a][i] - score[b][i] for i in sample) for sample in samples)
        print(f"{a:7s} - {b:11s} {100 * (mean(score[a]) - mean(score[b])):+6.1f}   95% CI "
              f"[{diffs[24]:+6.1f}, {diffs[974]:+6.1f}]")

    print("\n== recall vs accuracy (retrieval systems, questions with gold pages) ==")
    scored = [r for (s, _), r in res.items() if s != "closed_book" and r["recall"] is not None]
    for label, group in (("recall = 1", [r for r in scored if r["recall"] == 1]),
                         ("recall < 1", [r for r in scored if r["recall"] < 1])):
        print(f"{label}: n={len(group):3d}  mean score {mean(r['score'] for r in group):.3f}  "
              f"below 1.0: {sum(r['score'] < 1 for r in group)}")
    print("recall < 1 yet score 1:", [f"{r['system']}:{r['id']}" for r in scored if r["recall"] < 1 and r["score"] == 1])
    print("recall = 1 yet score < 1:",
          [f"{r['system']}:{r['id']}={r['score']}" for r in scored if r["recall"] == 1 and r["score"] < 1])


def show(res: dict, keys: list[str]) -> None:
    questions = {q["id"]: q for q in load_questions()}
    for key in keys:
        system, qid = key.split(":")
        r, q = res[system, qid], questions[qid]
        print(f"\n### {system} {qid} ({q['type']}) judge={r['score']} recall={r['recall']}\nQ: {q['question']}")
        print("reference:", " | ".join(q["expected"]))
        print("answer:", r["answer"])
        print("judge reason:", r["reason"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--failures", action="store_true")
    ap.add_argument("--show", nargs="+")
    args = ap.parse_args()
    results = rows()
    if args.show:
        show(results, args.show)
    elif args.failures:
        show(results, [f"{s}:{i}" for (s, i), r in sorted(results.items())
                       if s != "closed_book" and r["score"] < 1])
    else:
        summary(results)
