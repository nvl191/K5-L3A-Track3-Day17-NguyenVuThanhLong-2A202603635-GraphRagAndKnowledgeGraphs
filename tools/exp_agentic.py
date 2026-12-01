"""Checkpoint 3: agent traces for every question and extra cost against flat RAG.

    python -m tools.exp_agentic

Writes out/agentic_traces.json. Calls are cached, so the benchmark reuses them.
"""
from __future__ import annotations

import json

from kb import agentic_rag, config, llm
from kb.benchmark import load_questions


def main() -> None:
    questions = load_questions()
    outputs = llm.pmap(lambda q: agentic_rag.answer(q["question"]), questions)
    rows = [{"id": q["id"], "type": q["type"], **out} for q, out in zip(questions, outputs)]
    (config.OUT / "agentic_traces.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    print("id   type             steps stop          sufficient  actions")
    for r in rows:
        actions = " -> ".join(f"{t['action']}({t['arg'][:50]})" if t["arg"] else t["action"] for t in r["trace"])
        print(f"{r['id']}  {r['type']:16s} {r['steps']:^5d} {r['stop']:13s} {str(r['sufficient']):10s}  {actions}")
    for qid in ("q24", "q25"):
        row = next(r for r in rows if r["id"] == qid)
        print(f"\n{qid} answer: {row['answer']}")

    print("\nstopped at step 1 as 'sufficient' although a gold page was missing from the initial search:")
    done_early = [(q, r) for q, r in zip(questions, rows)
                  if q["gold_pages"] and r["steps"] == 1 and r["sufficient"]]
    lenient = []
    for q, r in done_early:
        first = {item["slug"] for item in agentic_rag.tool_search(q["question"])}
        missing = sorted(set(q["gold_pages"]) - first)
        if missing:
            lenient.append(q["id"])
            print(f"  {q['id']} missing {missing}\n      answer: {r['answer'][:260]!r}")
    print(f"  -> {len(lenient)} of {len(done_early)} early stops")


# Questions outside the benchmark, used only to observe the follow_links action.
PROBES = [
    "Which pages should I read next after the PDF export page to handle images from another origin?",
    "The Chart Export page mentions a separate page about PDF. What other limits does that page list?",
    "Which framework integration pages does the Nexus API page point to, and what does the Vue one require?",
    "What does the documentation page linked as next after Map Mode say about timing and dates?",
    "Starting from the Third-party Libraries page, which linked page explains how to enable maps and what must be imported?",
]


def probes() -> None:
    print("\n== extra probe questions (not in the benchmark) ==")
    for question, out in zip(PROBES, llm.pmap(agentic_rag.answer, PROBES)):
        actions = " -> ".join(f"{t['action']}({t['arg'][:60]}) +{len(t['added'])}" for t in out["trace"])
        print(f"- {question}\n    steps={out['steps']} stop={out['stop']} sufficient={out['sufficient']}: {actions}")


if __name__ == "__main__":
    main()
    probes()
