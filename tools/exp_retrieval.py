"""Checkpoints 1 and 2: corpus statistics and chunking comparison. No LLM calls.

    python -m tools.exp_retrieval
"""
from __future__ import annotations

import re
from collections import Counter

from kb import retriever
from kb.benchmark import load_questions
from kb.chunking import build_chunks
from kb.compile_wiki import find_near_duplicates, shingles
from kb.crawl import load_pages

K = 6


def corpus_stats() -> None:
    pages = load_pages()
    print("== Part 1: corpus ==")
    print("pages per section:", dict(Counter(p["section"] for p in pages).most_common()))
    by_len = sorted(pages, key=lambda p: len(p["markdown"]))
    for label, group in (("shortest", by_len[:3]), ("longest", by_len[::-1][:3])):
        print(label, [(p["slug"], len(p["markdown"])) for p in group])
    print("top symbols:", Counter(s for p in pages for s in set(p["symbols"])).most_common(12))
    sh = {p["slug"]: shingles(p["markdown"]) for p in pages}
    pairs = []
    for i, a in enumerate(pages):
        for b in pages[i + 1:]:
            x, y = sh[a["slug"]], sh[b["slug"]]
            j = len(x & y) / len(x | y) if x | y else 0.0
            if j >= 0.5:
                pairs.append((round(j, 2), a["slug"], b["slug"]))
    print(f"near-duplicate pairs (Jaccard >= 0.5, any section): {len(pairs)}")
    js_react = [p for p in pairs if "timeline-js" in p[1] and "timeline-react" in p[2]]
    print("  timeline-js <-> timeline-react pairs:", len(js_react))
    for row in sorted(pairs, reverse=True)[:4]:
        print("  ", row)
    print("  other pairs:", [p for p in pairs if p not in js_react])
    print("  duplicate pages found by find_near_duplicates:", len(find_near_duplicates(pages)))


def recall_at_k(chunks: list[dict], questions: list[dict], k: int = K) -> dict[str, tuple[float, list[str]]]:
    r = retriever.Retriever(chunks, use_embeddings=False)
    out = {}
    for q in questions:
        slugs = list(dict.fromkeys(h["slug"] for h in r.search(q["question"], k)))
        gold = q["gold_pages"]
        out[q["id"]] = (len(set(gold) & set(slugs)) / len(gold), slugs)
    return out


def depth_table(variants: dict[str, tuple], questions: list[dict]) -> None:
    """Mean recall at several depths, and MRR of the first gold page among the top 20 chunks."""
    print("\nvariant                     recall@1  recall@3  recall@6    MRR")
    for name, (chunks, tok) in variants.items():
        original = retriever.tokenize
        retriever.tokenize = tok
        try:
            cells = []
            for k in (1, 3, 6):
                vals = [v for v, _ in recall_at_k(chunks, questions, k).values()]
                cells.append(100 * sum(vals) / len(vals))
            rr = []
            for q, (_, slugs) in zip(questions, recall_at_k(chunks, questions, 20).values()):
                rank = next((i for i, s in enumerate(slugs, 1) if s in q["gold_pages"]), None)
                rr.append(1 / rank if rank else 0.0)
        finally:
            retriever.tokenize = original
        print(f"{name:26s} {cells[0]:8.1f}% {cells[1]:8.1f}% {cells[2]:8.1f}%  {sum(rr) / len(rr):.3f}")


def no_camel_tokenize(text: str) -> list[str]:
    """Ablation: whole words and dotted names only, no splitting."""
    return [w.lower() for w in re.findall(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*", text)
            if w.lower() not in retriever.STOP]


def chunking_comparison() -> None:
    questions = [q for q in load_questions() if q["gold_pages"]]
    fixed = build_chunks("fixed")
    heading = build_chunks("heading")
    bare = [{**c, "text": c["text"].split("\n\n", 1)[1]} for c in heading]      # ablation: no breadcrumb
    results = {"fixed": recall_at_k(fixed, questions), "heading": recall_at_k(heading, questions),
               "heading_no_breadcrumb": recall_at_k(bare, questions)}
    original = retriever.tokenize
    retriever.tokenize = no_camel_tokenize
    try:
        results["heading_no_camel_split"] = recall_at_k(heading, questions)
    finally:
        retriever.tokenize = original

    print(f"\n== Part 2: gold-page recall@{K} on {len(questions)} answerable questions ==")
    print(f"{'variant':26s} mean recall   all gold found   no gold found")
    for name, res in results.items():
        vals = [v for v, _ in res.values()]
        print(f"{name:26s} {100 * sum(vals) / len(vals):8.1f}%   {sum(v == 1 for v in vals):8d}/{len(vals)}"
              f"   {sum(v == 0 for v in vals):6d}")
    print("\nquestions where any variant differs from heading:")
    for q in questions:
        row = {n: round(res[q["id"]][0], 2) for n, res in results.items()}
        if len(set(row.values())) > 1:
            print(" ", q["id"], q["type"], row)
    depth_table({"fixed": (fixed, original), "heading": (heading, original),
                 "heading_no_breadcrumb": (bare, original),
                 "heading_no_camel_split": (heading, no_camel_tokenize)}, questions)
    print("\nquestions where heading misses some gold page:")
    for q in questions:
        v, slugs = results["heading"][q["id"]]
        if v < 1:
            print(" ", q["id"], "missing:", sorted(set(q["gold_pages"]) - set(slugs)))


if __name__ == "__main__":
    corpus_stats()
    chunking_comparison()
