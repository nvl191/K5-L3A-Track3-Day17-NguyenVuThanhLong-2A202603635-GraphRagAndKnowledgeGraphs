"""Bonus: global search against the six benchmark systems on the aggregation questions.

    python -m kb.global_rag --build      # community reports (once)
    python -m tools.exp_global           # measure; writes out/global_results.jsonl
    python -m tools.exp_global --probes  # also two corpus-wide questions (no reference answer)

Latency: other systems use the benchmark definition (max of wall and recorded LLM time). Global runs its
map calls in parallel, so its column is wall time, meaningful only on a first, uncached run.

Uses benchmark.run_one, so accuracy, recall, tokens and cost are measured as in the main benchmark.
The other systems' rows are read from out/bench_results.jsonl.
"""
from __future__ import annotations

import argparse
import json

from kb import config, flat_rag, global_rag, graph_rag, llm
from kb.benchmark import RESULTS, load_questions, run_one

OUT_FILE = config.OUT / "global_results.jsonl"
ORDER = ["closed_book", "flat", "agentic", "wiki", "graph", "hybrid", "global"]

# Questions about the whole corpus, outside the benchmark: only coverage can be compared.
PROBES = [
    "What are the main areas of functionality that the Graph Nexus documentation covers?",
    "Which third-party libraries are mentioned anywhere in the documentation, and what is each one used for?",
]


def measure() -> None:
    questions = [q for q in load_questions() if q["type"] == "aggregation"]
    rows = [run_one("global", global_rag.answer, q) for q in questions]     # one at a time: wall latency is real
    OUT_FILE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    base = [json.loads(line) for line in RESULTS.read_text().splitlines()]
    base = [r for r in base if r["type"] == "aggregation"]

    print("system       " + "  ".join(f"{q['id']} score/recall" for q in questions)
          + "   accuracy  calls  tokens in/out     cost/q    latency  llm time")
    for system in ORDER:
        rs = {r["id"]: r for r in base + rows if r["system"] == system}
        if not rs:
            continue
        n = len(rs)
        avg = lambda key: sum(r[key] for r in rs.values()) / n
        cells = "  ".join(f"{rs[q['id']]['score']:>5} / {rs[q['id']]['recall']:<7.2f}" for q in questions)
        print(f"{system:12s} {cells}   {100 * avg('score'):6.0f}%  {avg('calls'):5.1f}  "
              f"{avg('input_tokens'):6.0f}/{avg('output_tokens'):<6.0f}  {avg('cost_usd'):.5f}  "
              f"{sum(max(r['latency_s'], r['llm_seconds']) if system != 'global' else r['latency_s'] for r in rs.values()) / n:6.2f}s"
              f"  {avg('llm_seconds'):6.2f}s")
    for q, r in zip(questions, rows):
        print(f"\n### global {q['id']} score={r['score']} error={r['error']}\nQ: {q['question']}\n"
              f"reference: {' | '.join(q['expected'])}\nanswer: {r['answer']}\njudge: {r['reason']}\npages: {r['pages']}")


def probes() -> None:
    for question in PROBES:
        print(f"\n== probe: {question}")
        for name, fn in (("flat", flat_rag.answer), ("graph", graph_rag.answer), ("global", global_rag.answer)):
            llm.reset_usage()
            out = fn(question)
            u = llm.reset_usage()
            print(f"-- {name}: pages in context {len(out['pages'])}, calls {u.calls}, "
                  f"tokens {u.input_tokens}/{u.output_tokens}\n{out['answer']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--probes", action="store_true")
    args = ap.parse_args()
    measure()
    if args.probes:
        probes()
