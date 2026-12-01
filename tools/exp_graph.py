"""Checkpoint 5: node/edge statistics per layer and triple rejection rates (cached calls).

    python -m tools.exp_graph                     # statistics + rejection rates
    python -m tools.exp_graph --sample 40         # random accepted triples to review by hand
    python -m tools.exp_graph --grep "map mode"   # accepted triples mentioning a term
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter

from kb import graph_build, llm
from kb.crawl import load_pages


def statistics() -> None:
    g = graph_build.load()
    print(f"nodes {g.number_of_nodes()}  edges {g.number_of_edges()}")
    print("node types:", dict(Counter(d.get("type") for _, d in g.nodes(data=True)).most_common()))
    layers = Counter((d.get("layer"), d["relation"]) for *_, d in g.edges(data=True))
    for layer in ("deterministic", "llm", "derived"):
        rows = {r: n for (lay, r), n in layers.most_common() if lay == layer}
        print(f"layer {layer:13s} {sum(rows.values()):5d}  {rows}")
    print("busiest nodes:", sorted(((g.degree(n), n) for n in g), reverse=True)[:12])
    print("nodes with degree > 40 (hubs):", sum(g.degree(n) > 40 for n in g))


def rejections() -> None:
    pages = load_pages()
    raw = llm.pmap(graph_build.raw_triples, pages)
    reasons: Counter = Counter()
    total = unknown_type = 0
    examples: dict[str, list] = {}
    for page, items in zip(pages, raw):
        for item in items:
            total += 1
            why = graph_build.triple_problem(item, page["markdown"])
            reasons[why or "accepted"] += 1
            if why:
                examples.setdefault(why, []).append((page["slug"], item))
            elif (item.get("head_type") not in graph_build.ENTITY_TYPES
                  or item.get("tail_type") not in graph_build.ENTITY_TYPES):
                unknown_type += 1
    print(f"\nraw triples: {total} from {len(pages)} pages; pages with no raw triple: "
          f"{[p['slug'] for p, items in zip(pages, raw) if not items]}")
    for name, n in reasons.most_common():
        print(f"  {name:10s} {n:5d}  {100 * n / total:5.1f}%")
    print(f"  accepted with an unknown entity type mapped to Feature: {unknown_type}")
    for why, rows in examples.items():
        print(f"\nexamples rejected for {why}:")
        for slug, item in rows[:5]:
            print("  ", slug, json.dumps(item, ensure_ascii=False)[:300])


def accepted() -> list[dict]:
    return [json.loads(line) for line in graph_build.TRIPLE_FILE.read_text().splitlines()]


def show(rows: list[dict]) -> None:
    for t in rows:
        print(f"{t['head']} -[{t['relation']}]-> {t['tail']}  [{t['source']}]\n      \"{t['evidence']}\"")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int)
    ap.add_argument("--grep")
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args()
    if args.sample:
        show(random.Random(args.seed).sample(accepted(), args.sample))
    elif args.grep:
        show([t for t in accepted() if args.grep.lower() in json.dumps(t).lower()])
    else:
        statistics()
        rejections()
