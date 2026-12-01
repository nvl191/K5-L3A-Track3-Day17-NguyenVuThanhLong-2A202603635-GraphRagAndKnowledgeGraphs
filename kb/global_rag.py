"""Bonus — GraphRAG *global* search over community summaries (Edge et al., 2024, arXiv:2404.16130).

graph_rag.py walks outwards from the entities named in a question (local search). Questions about
the corpus as a whole have no good starting point, so here the reading is organised in advance:

    build    Louvain communities of the knowledge graph -> one report per community (strong model)
    map      each report is asked for the points that help with the question, with a 0-100 score
    reduce   the best points become the context of the shared generate()

    python -m kb.global_rag --build
    python -m kb.global_rag "Which centrality measures take link direction into account?"

Needs the full graph (`python -m kb.graph_build`). Outputs out/communities.json and a
"communities" row in out/index_costs.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from functools import lru_cache

import networkx as nx

from . import config, graph_build, llm
from .compile_wiki import _save_index_cost
from .crawl import load_pages
from .flat_rag import generate
from .graph_rag import SKIP_RELATIONS

COMMUNITY_FILE = config.OUT / "communities.json"
SEED = 17                       # Louvain is randomised; a fixed seed gives the same communities again
MIN_NODES = 3                   # smaller communities carry too little to summarise
MAX_FACTS = 200                 # facts per report prompt
MAX_NAMES = 40                  # concept names per report prompt
MAX_CONTEXT_CHARS = 8000        # map points handed to the generator

SUMMARY_SYSTEM = """You write a report on one community (cluster) of a knowledge graph built from the
Graph Nexus JavaScript SDK docs. Use ONLY the material provided.
Reply in markdown: a "# title" line, a 2-3 sentence summary, then at most 20 bullet findings, most
important first. Every bullet ends with its source slug(s) in square brackets. Keep exact API names,
complete lists, defaults and limitations. If two sources disagree, say so and cite both."""

MAP_SYSTEM = """You are given one community report about the Graph Nexus JavaScript SDK and a question.
Extract only the information in the report that helps answer the question.
Reply with one JSON object and nothing else:
{"score": <0-100, how useful this report is for the question>,
 "points": ["<self-contained fact ending with its [source-slug]>", ...]}
At most 8 points. If the report does not help, reply {"score": 0, "points": []}. Never use outside knowledge."""


# --------------------------------------------------------------------------- build
def detect_communities(g: nx.MultiDiGraph) -> list[list[str]]:
    """Louvain on the undirected graph without structural edges; weight = number of parallel edges."""
    weights: dict[tuple[str, str], int] = {}
    for u, v, d in g.edges(data=True):
        if d["relation"] not in SKIP_RELATIONS and u != v:
            pair = (u, v) if u < v else (v, u)
            weights[pair] = weights.get(pair, 0) + 1
    undirected = nx.Graph()
    for (u, v), weight in sorted(weights.items()):      # fixed insertion order -> reproducible
        undirected.add_edge(u, v, weight=weight)
    found = nx.community.louvain_communities(undirected, weight="weight", seed=SEED)
    groups = [sorted(c) for c in found if len(c) >= MIN_NODES]
    return sorted(groups, key=lambda c: (-len(c), c[0]))


def material(g: nx.MultiDiGraph, members: list[str]) -> tuple[str, int]:
    """Prompt text for one community and the number of facts in it. A fact belongs to the community
    of its head, so every llm triple is summarised at most once."""
    inside = set(members)
    facts = [(u, v, d) for u, v, d in g.edges(data=True) if d.get("layer") == "llm" and u in inside]
    facts.sort(key=lambda e: (-(g.degree(e[0]) + g.degree(e[1])), e[0], e[1], e[2]["relation"], e[2]["source"]))
    facts = facts[:MAX_FACTS]
    pages = [f"- {n[len('page:'):]}: {g.nodes[n].get('label', '')}" for n in members if n.startswith("page:")]
    concepts = sorted((n for n in members if not n.startswith("page:")), key=lambda n: (-g.degree(n), n))
    names = ", ".join(str(g.nodes[n].get("label", n)) for n in concepts[:MAX_NAMES])
    lines = [f"{g.nodes[u].get('label', u)} -[{d['relation']}]-> {g.nodes[v].get('label', v)}   "
             f"[{d['source']}] \"{d['evidence']}\"" for u, v, d in facts]
    text = ("Pages in this community:\n" + ("\n".join(pages) or "(none)")
            + f"\n\nMain concepts: {names or '(none)'}"
            + "\n\nFacts:\n" + ("\n".join(lines) or "(none)"))
    return text, len(facts)


def _graph_hash() -> str:
    return hashlib.md5((config.OUT / "graph.json").read_bytes()).hexdigest()


def build() -> dict:
    g = graph_build.load()
    groups = detect_communities(g)
    materials = [material(g, members) for members in groups]
    llm.reset_usage()
    print(f"  summarising {len(groups)} communities ...")
    reports = llm.pmap(lambda m: llm.chat(m[0], system=SUMMARY_SYSTEM, tier="strong", max_tokens=8000).strip(),
                       materials)
    u = llm.reset_usage()
    rows = [{"id": i, "nodes": len(members), "pages": sum(n.startswith("page:") for n in members),
             "facts": n_facts, "report": report}
            for i, (members, (_, n_facts), report) in enumerate(zip(groups, materials, reports))]
    COMMUNITY_FILE.write_text(json.dumps({"graph": _graph_hash(), "seed": SEED, "communities": rows},
                                         indent=1, ensure_ascii=False))
    stats = {"communities": len(rows), "facts": sum(r["facts"] for r in rows),
             "calls": u.calls, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "llm_seconds": round(u.seconds, 1), "cost_usd": round(u.cost_usd(), 4)}
    _save_index_cost("communities", stats)      # on top of the graph index, which it needs
    load_reports.cache_clear()
    return stats


@lru_cache(maxsize=1)
def load_reports() -> list[dict]:
    if not COMMUNITY_FILE.exists():
        raise SystemExit("out/communities.json missing: run `python -m kb.global_rag --build` first")
    data = json.loads(COMMUNITY_FILE.read_text())
    if data["graph"] != _graph_hash():
        raise SystemExit("out/communities.json is older than out/graph.json: rerun `python -m kb.global_rag --build`")
    return data["communities"]


# --------------------------------------------------------------------------- query
def map_report(question: str, community: dict) -> dict:
    """Points of one report that help with the question. Unusable replies count as 'no help'."""
    reply = llm.chat(f"Community report:\n{community['report']}\n\nQuestion: {question}\n\nJSON:",
                     system=MAP_SYSTEM, tier="fast", max_tokens=2000)
    raw = llm.parse_json(reply, default={})
    if not isinstance(raw, dict):
        raw = {}
    try:
        score = float(raw.get("score"))
    except (TypeError, ValueError):
        score = 0.0
    score = min(max(score, 0.0), 100.0) if math.isfinite(score) else 0.0
    points = raw.get("points") if isinstance(raw.get("points"), list) else []
    return {"id": community["id"], "score": score,
            "points": [p.strip() for p in points if isinstance(p, str) and p.strip()]}


def reduce_points(mapped: list[dict]) -> tuple[list[str], list[int]]:
    """Best-scored points first, until the context budget is full. Returns (lines, community ids)."""
    lines: list[str] = []
    used: list[int] = []
    size = 0
    for result in sorted((m for m in mapped if m["score"] > 0), key=lambda m: (-m["score"], m["id"])):
        for point in result["points"]:
            line = f"- {point}"
            if size + len(line) > MAX_CONTEXT_CHARS:
                return lines, used
            lines.append(line)
            size += len(line) + 1
            if result["id"] not in used:
                used.append(result["id"])
    return lines, used


@lru_cache(maxsize=1)
def _slugs() -> frozenset[str]:
    return frozenset(p["slug"] for p in load_pages())


def cited_pages(lines: list[str]) -> list[str]:
    """Real page slugs cited in square brackets, in order of first appearance."""
    out: list[str] = []
    for bracket in re.findall(r"\[([^\[\]]+)\]", "\n".join(lines)):
        out.extend(s for s in (part.strip() for part in re.split(r"[,;]", bracket)) if s in _slugs())
    return list(dict.fromkeys(out))


def answer(question: str) -> dict:
    mapped = llm.pmap(lambda community: map_report(question, community), load_reports())
    lines, used = reduce_points(mapped)
    context = "\n".join(lines) or "(no community report has information on this question)"
    return {"answer": generate(question, context), "pages": cited_pages(lines), "communities": used,
            "context_tokens": llm.approx_tokens(context)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--build", action="store_true", help="detect communities and write their reports")
    args = ap.parse_args()
    if args.build:
        print(json.dumps(build(), indent=2))
    if args.question or not args.build:
        q = " ".join(args.question) or "Which centrality measures take link direction into account?"
        out = answer(q)
        print(out["answer"], "\n\ncommunities:", out["communities"], "\npages:", ", ".join(out["pages"]))
