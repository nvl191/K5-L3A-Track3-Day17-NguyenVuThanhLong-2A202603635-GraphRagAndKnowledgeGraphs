"""Checkpoint 6: what q11 retrieves, and what happens without the hub cut-off.

    python -m tools.exp_graphrag                 # q11 inspection + subgraph sizes (no LLM calls)
    python -m tools.exp_graphrag --answers       # also answer and judge all questions without the cut-off
"""
from __future__ import annotations

import argparse
import re

from kb import flat_rag, graph_rag, llm
from kb.benchmark import judge, load_questions, page_recall
from kb.retriever import get_retriever

CUTOFF = graph_rag.HUB_DEGREE
NO_CUTOFF = 10**9


def retrieve(question: str) -> dict:
    g = graph_rag.graph()
    start = graph_rag.seeds(question, g)
    nodes, edges = graph_rag.expand(g, start)
    context, pages = graph_rag.textualize(g, question, nodes, edges)
    return {"seeds": start, "nodes": nodes, "edges": edges, "context": context, "pages": pages}


def inspect(qid: str) -> None:
    q = next(q for q in load_questions() if q["id"] == qid)
    out = retrieve(q["question"])
    subgraph_pages = {n[5:] for n in out["nodes"] if n.startswith("page:")}
    flat = get_retriever().search(q["question"], 6)
    print(f"== {qid}: {q['question']}")
    print("seeds:", out["seeds"])
    print(f"subgraph: {len(out['nodes'])} nodes, {len(out['edges'])} edges, {len(subgraph_pages)} pages")
    for gold in q["gold_pages"]:
        # a passage starts a line as "[slug] Breadcrumb"; fact lines only end with "[slug]"
        match = re.search(rf"^\[{re.escape(gold)}\] (.*)$", out["context"], re.M)
        flat_hits = [c["breadcrumb"] for c in flat if c["slug"] == gold]
        print(f"  gold {gold}\n     in subgraph={gold in subgraph_pages}  in context={gold in out['pages']}"
              f"  graph passage={match.group(1) if match else None!r}  flat chunks={flat_hits}")
    print("graph context pages:", out["pages"])
    print("flat top-6 chunks :", [c["id"] for c in flat])
    facts = out["context"].split("\n\nPassages:")[0].splitlines()[1:]
    print("facts mentioning PDF:")
    for line in facts:
        if "pdf" in line.lower():
            print("  ", line[:200])
    print("'writer is built into' reaches the generator: graph", "writer is built into" in out["context"],
          "| flat", "writer is built into" in flat_rag.format_chunks(flat))


def compare_cutoff(with_answers: bool) -> None:
    questions = load_questions()
    table = {}
    for name, limit in (("cut-off 40", CUTOFF), ("no cut-off", NO_CUTOFF)):
        graph_rag.HUB_DEGREE = limit
        outs = [retrieve(q["question"]) for q in questions]
        recalls = [r for q, o in zip(questions, outs) if (r := page_recall(o["pages"], q["gold_pages"])) is not None]
        n = len(outs)
        table[name] = (sum(len(o["nodes"]) for o in outs) / n, sum(len(o["edges"]) for o in outs) / n,
                       sum(llm.approx_tokens(o["context"]) for o in outs) / n, sum(recalls) / len(recalls),
                       [o["pages"] for o in outs])
        if with_answers:
            answers = llm.pmap(lambda q: graph_rag.answer(q["question"]), questions)
            verdicts = llm.pmap(lambda pair: judge(pair[0], pair[1]["answer"]), list(zip(questions, answers)))
            scores = {q["id"]: v["score"] for q, v in zip(questions, verdicts)}
            print(f"{name}: accuracy {100 * sum(scores.values()) / n:.1f}%  scores below 1: "
                  f"{ {k: s for k, s in scores.items() if s < 1} }")
    graph_rag.HUB_DEGREE = CUTOFF
    print(f"\n{'variant':12s} {'nodes':>7s} {'edges':>7s} {'ctx tokens':>11s} {'page recall':>12s}   (means over 25 q)")
    for name, (nodes, edges, tokens, recall, _) in table.items():
        print(f"{name:12s} {nodes:7.0f} {edges:7.0f} {tokens:11.0f} {100 * recall:11.1f}%")
    changed = [q["id"] for q, a, b in zip(questions, table["cut-off 40"][4], table["no cut-off"][4]) if a != b]
    print("questions whose context pages change:", changed)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--answers", action="store_true")
    ap.add_argument("--inspect", nargs="+", default=["q11"])
    args = ap.parse_args()
    for qid in args.inspect:
        inspect(qid)
    compare_cutoff(args.answers)
