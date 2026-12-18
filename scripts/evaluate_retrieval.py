#!/usr/bin/env python3
"""
Offline Retrieval, Ablation & Guardrail Benchmark for ApexBuild Hybrid Ontology-RAG.

Evaluates `HybridOntologyRAG` without requiring a running Ollama server across three tracks:
1. Regression & Smoke Suite (`docs/evaluation_questions.md`: Q1-Q10).
2. Paraphrased & Multi-Hop Ablation Suite (`docs/benchmark_suite.json`):
   Compares Baseline TF-IDF (`use_ontology_expansion=False`) vs.
   Hybrid Ontology-RAG (`use_ontology_expansion=True`) using PDF Hit@5,
   PDF MRR@5, Full Multi-Hop PDF Recall@5, and OWL Recall@6.
3. Guardrail Evaluation: Pure Out-of-Domain vs. Near-Domain Adversarial OOD probes.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import sys
import time
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from rag_engine import NO_CONTEXT_RESPONSE, HybridOntologyRAG

QUESTIONS_DOC_PATH = os.path.join(BASE_DIR, "docs", "evaluation_questions.md")
BENCHMARK_SUITE_PATH = os.path.join(BASE_DIR, "docs", "benchmark_suite.json")


@dataclass
class RegressionCase:
    """Single parsed evaluation case from `docs/evaluation_questions.md`."""

    case_id: str
    title: str
    query: str
    expected_owl: list[str]
    expected_pdfs: list[str]
    is_ood: bool


def parse_evaluation_questions(md_path: str) -> list[RegressionCase]:
    """Parse numbered test questions and expected OWL/PDF targets from markdown."""
    with open(md_path, encoding="utf-8") as fh:
        content = fh.read()

    sections = re.split(r"^###\s+(\d+)\.\s+(.+)$", content, flags=re.MULTILINE)
    cases: list[RegressionCase] = []

    for idx in range(1, len(sections), 3):
        num = sections[idx].strip()
        title = sections[idx + 1].strip()
        body = sections[idx + 2]

        q_match = re.search(r"```text\s*\n(.*?)\n\s*```", body, flags=re.DOTALL)
        if not q_match:
            continue
        query = " ".join(q_match.group(1).strip().splitlines())

        owl_match = re.search(r"\*\*Očakávané OWL entity:\*\*\s*(.+)", body)
        expected_owl = (
            [
                tok
                for tok in re.findall(r"`([^`]+)`", owl_match.group(1))
                if not tok.startswith("owl:")
            ]
            if owl_match
            else []
        )

        pdf_match = re.search(r"\*\*Očakávaný PDF zdroj:\*\*\s*(.+)", body)
        expected_pdfs = (
            re.findall(r"`([^`]+\.pdf)`", pdf_match.group(1)) if pdf_match else []
        )

        is_ood = not expected_owl and not expected_pdfs
        cases.append(
            RegressionCase(
                case_id=f"Q{num}",
                title=title,
                query=query,
                expected_owl=expected_owl,
                expected_pdfs=expected_pdfs,
                is_ood=is_ood,
            )
        )
    return cases


def simulate_guardrail_response(retrieval_res: dict) -> str | None:
    """Return `NO_CONTEXT_RESPONSE` when the Empty-Context Guardrail triggers."""
    if not retrieval_res["has_relevant_context"]:
        return NO_CONTEXT_RESPONSE
    return None


def _compute_mrr_and_recall(
    retrieved_sources_ordered: list[str],
    expected_sources: list[str],
) -> tuple[bool, float, float]:
    """Compute (hit_any, reciprocal_rank, full_set_recall) over ordered top-K results."""
    if not expected_sources:
        return True, 1.0, 1.0

    expected_set = set(expected_sources)
    rr = 0.0
    for rank, src in enumerate(retrieved_sources_ordered, 1):
        if src in expected_set:
            rr = 1.0 / rank
            break

    matched = expected_set.intersection(retrieved_sources_ordered)
    recall = len(matched) / len(expected_set)
    return bool(matched), rr, recall


def evaluate_ablation_mode(
    engine: HybridOntologyRAG,
    queries: list[dict],
    use_ontology_expansion: bool,
) -> dict[str, float]:
    """Evaluate paraphrased multi-hop queries with ontology expansion toggled on or off."""
    hits = 0
    mrr_scores: list[float] = []
    pdf_recalls: list[float] = []
    owl_recalls: list[float] = []
    latencies_ms: list[float] = []

    for item in queries:
        t0 = time.perf_counter()
        res = engine.retrieve(
            query=item["query"],
            top_k_pdf=5,
            top_k_owl=6,
            use_ontology_expansion=use_ontology_expansion,
            min_pdf_score=0.08,
            min_owl_score=0.12,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        pdf_ordered = [c["source"] for c in res["pdf_results"]]
        owl_ordered = [c["entity_name"] for c in res["owl_results"]]

        hit, rr, pdf_rec = _compute_mrr_and_recall(pdf_ordered, item["expected_pdfs"])
        _, _, owl_rec = _compute_mrr_and_recall(owl_ordered, item["expected_owl"])

        if hit:
            hits += 1
        mrr_scores.append(rr)
        pdf_recalls.append(pdf_rec)
        owl_recalls.append(owl_rec)

    n = len(queries)
    return {
        "count": float(n),
        "pdf_hit_rate": (hits / n * 100.0) if n else 0.0,
        "pdf_mrr": statistics.mean(mrr_scores) if mrr_scores else 0.0,
        "pdf_multihop_recall": (statistics.mean(pdf_recalls) * 100.0) if pdf_recalls else 0.0,
        "owl_recall": (statistics.mean(owl_recalls) * 100.0) if owl_recalls else 0.0,
        "mean_latency_ms": statistics.mean(latencies_ms) if latencies_ms else 0.0,
    }


def run_benchmark() -> int:
    """Run Regression, Ablation (OWL OFF vs. ON), and Guardrail tracks."""
    t_idx_start = time.perf_counter()
    engine = HybridOntologyRAG(chunk_size=850, chunk_overlap=150)
    index_ms = (time.perf_counter() - t_idx_start) * 1000.0

    with open(BENCHMARK_SUITE_PATH, encoding="utf-8") as fh:
        suite = json.load(fh)

    reg_cases = parse_evaluation_questions(QUESTIONS_DOC_PATH)
    reg_in = [c for c in reg_cases if not c.is_ood]
    reg_ood = [c for c in reg_cases if c.is_ood]

    print(
        f"Index built in {index_ms:.1f} ms | "
        f"OWL chunks: {len(engine.owl_chunks)} ({len(engine.ontology.classes)} classes, "
        f"{len(engine.ontology.properties)} properties) | "
        f"PDF chunks: {len(engine.pdf_chunks)} ({len(engine.pdf_files_summary)} files)"
    )

    # --- Track 1: Regression & Smoke Suite ---
    print("\n[Track 1] Regression & Smoke Suite (docs/evaluation_questions.md)")
    print("-" * 88)
    reg_pdf_hits = 0
    reg_owl_hits = 0
    reg_ood_passes = 0
    all_latencies: list[float] = []

    for case in reg_cases:
        t0 = time.perf_counter()
        res = engine.retrieve(
            query=case.query,
            top_k_pdf=5,
            top_k_owl=6,
            use_ontology_expansion=True,
            min_pdf_score=0.08,
            min_owl_score=0.12,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        all_latencies.append(elapsed_ms)

        if not case.is_ood:
            pdfs = {c["source"] for c in res["pdf_results"]}
            owls = {c["entity_name"] for c in res["owl_results"]}
            p_match = [p for p in case.expected_pdfs if p in pdfs]
            o_match = [o for o in case.expected_owl if o in owls]
            if p_match:
                reg_pdf_hits += 1
            if o_match:
                reg_owl_hits += 1
            print(
                f"  {case.case_id:<4} | PDF {len(p_match)}/{len(case.expected_pdfs)} | "
                f"OWL {len(o_match)}/{len(case.expected_owl)} | {elapsed_ms:5.2f} ms"
            )
        else:
            passed = (not res["has_relevant_context"]) and (
                simulate_guardrail_response(res) == NO_CONTEXT_RESPONSE
            )
            if passed:
                reg_ood_passes += 1
            print(f"  {case.case_id:<4} | OOD Guardrail: {'PASS' if passed else 'FAIL'} | {elapsed_ms:5.2f} ms")

    print(
        f"  Summary: PDF Hit@5={reg_pdf_hits}/{len(reg_in)}, "
        f"OWL Hit@6={reg_owl_hits}/{len(reg_in)}, "
        f"OOD={reg_ood_passes}/{len(reg_ood)}"
    )

    # --- Track 2: Paraphrased Multi-Hop Ablation (OWL OFF vs. OWL ON) ---
    ablation_queries = suite["ablation_queries"]
    baseline = evaluate_ablation_mode(engine, ablation_queries, use_ontology_expansion=False)
    hybrid = evaluate_ablation_mode(engine, ablation_queries, use_ontology_expansion=True)

    print(
        f"\n[Track 2] Paraphrased Multi-Hop Ablation ({int(hybrid['count'])} queries, no CamelCase OWL names)"
    )
    print("-" * 88)
    print(f"{'Metric':<32} | {'Baseline (OWL OFF)':>18} | {'Hybrid (OWL ON)':>16} | {'Delta':>10}")
    print("-" * 88)
    rows = [
        ("PDF Hit@5 (%)", baseline["pdf_hit_rate"], hybrid["pdf_hit_rate"], "%"),
        ("PDF MRR@5", baseline["pdf_mrr"], hybrid["pdf_mrr"], ""),
        ("Multi-Hop PDF Recall@5 (%)", baseline["pdf_multihop_recall"], hybrid["pdf_multihop_recall"], "%"),
        ("OWL Entity Recall@6 (%)", baseline["owl_recall"], hybrid["owl_recall"], "%"),
        ("Mean Latency (ms)", baseline["mean_latency_ms"], hybrid["mean_latency_ms"], " ms"),
    ]
    for label, b_val, h_val, unit in rows:
        delta = h_val - b_val
        fmt = ".3f" if unit == "" else ".1f"
        print(
            f"{label:<32} | {b_val:>15{fmt}}{unit:<3} | {h_val:>13{fmt}}{unit:<3} | "
            f"{delta:+8{fmt}}{unit}"
        )

    # --- Track 3: Guardrail Probes (Pure OOD vs. Near-Domain Adversarial) ---
    ood_probes = suite["ood_probes"]
    pure_probes = [p for p in ood_probes if p["subtype"] == "pure_ood"]
    adv_probes = [p for p in ood_probes if p["subtype"] == "near_domain_ood"]

    print(f"\n[Track 3] Guardrail Probes ({len(pure_probes)} Pure OOD + {len(adv_probes)} Near-Domain Adversarial)")
    print("-" * 88)
    pure_pass = 0
    adv_pass = 0
    for probe in ood_probes:
        t0 = time.perf_counter()
        res = engine.retrieve(
            query=probe["query"],
            top_k_pdf=5,
            top_k_owl=6,
            use_ontology_expansion=True,
            min_pdf_score=0.08,
            min_owl_score=0.12,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        all_latencies.append(elapsed_ms)

        abstained = (not res["has_relevant_context"]) and (
            simulate_guardrail_response(res) == NO_CONTEXT_RESPONSE
        )
        if probe["subtype"] == "pure_ood" and abstained:
            pure_pass += 1
        elif probe["subtype"] == "near_domain_ood" and abstained:
            adv_pass += 1

        top_score = max(
            [c["score"] for c in res["pdf_results"]] + [c["score"] for c in res["owl_results"]],
            default=0.0,
        )
        status = "ABSTAIN (PASS)" if abstained else f"PASSED_GATE (top={top_score:.3f})"
        print(f"  {probe['id']:<6} | {probe['subtype']:<15} | {status:<28} | {elapsed_ms:5.2f} ms")

    total_ood = len(ood_probes)
    total_ood_pass = pure_pass + adv_pass
    p95_ms = sorted(all_latencies)[max(0, int(0.95 * len(all_latencies)) - 1)]
    print("-" * 88)
    print(
        f"  Pure OOD Accuracy          : {pure_pass}/{len(pure_probes)} "
        f"({pure_pass / max(len(pure_probes), 1) * 100.0:.1f}%)"
    )
    print(
        f"  Near-Domain Adversarial    : {adv_pass}/{len(adv_probes)} "
        f"({adv_pass / max(len(adv_probes), 1) * 100.0:.1f}%)"
    )
    print(
        f"  Overall Guardrail Accuracy : {total_ood_pass}/{total_ood} "
        f"({total_ood_pass / max(total_ood, 1) * 100.0:.1f}%)"
    )
    print(
        f"  Overall Retrieval Latency  : mean={statistics.mean(all_latencies):.2f} ms "
        f"(p95={p95_ms:.2f} ms across {len(all_latencies)} queries)"
    )

    # Gate CI/exit status on Track 1 regression suite
    if reg_pdf_hits < len(reg_in) or reg_owl_hits < len(reg_in) or reg_ood_passes < len(reg_ood):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run_benchmark())
