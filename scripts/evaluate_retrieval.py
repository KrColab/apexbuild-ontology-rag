#!/usr/bin/env python3
"""
Offline Retrieval & Guardrail Benchmark for ApexBuild Hybrid Ontology-RAG.

Evaluates `HybridOntologyRAG` without requiring a running Ollama server by:
1. Parsing the 9 in-domain questions and expected OWL/PDF sources plus the
   out-of-domain guardrail question from `docs/evaluation_questions.md`.
2. Evaluating additional out-of-domain (OOD) guardrail probes to verify
   deterministic `NO_CONTEXT_RESPONSE` rejection.
3. Measuring PDF Hit Rate, OWL Hit Rate, Combined Retrieval Hit Rate,
   Guardrail Accuracy, and mean retrieval latency (ms).
"""

from __future__ import annotations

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

EXTRA_OOD_QUERIES: list[tuple[str, str]] = [
    ("OOD-2", "What is the capital city of Japan and its population?"),
    ("OOD-3", "Explain quantum entanglement and Bell inequalities in physics."),
    ("OOD-4", "Write a Python function to reverse a doubly linked list."),
    ("OOD-5", "Who won the 2022 FIFA World Cup final and what was the score?"),
]


@dataclass
class BenchmarkCase:
    """Single parsed benchmark evaluation case."""

    case_id: str
    title: str
    query: str
    expected_owl: list[str]
    expected_pdfs: list[str]
    is_ood: bool


def parse_evaluation_questions(md_path: str) -> list[BenchmarkCase]:
    """Parse numbered test questions and expected OWL/PDF targets from markdown."""
    with open(md_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    sections = re.split(r"^###\s+(\d+)\.\s+(.+)$", content, flags=re.MULTILINE)
    cases: list[BenchmarkCase] = []

    # sections[0] is preamble; triplets of (number, title, body) follow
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
            BenchmarkCase(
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


def run_benchmark() -> int:
    """Execute the retrieval and guardrail benchmark and print a summary table."""
    t_idx_start = time.perf_counter()
    engine = HybridOntologyRAG(chunk_size=850, chunk_overlap=150)
    index_ms = (time.perf_counter() - t_idx_start) * 1000.0

    cases = parse_evaluation_questions(QUESTIONS_DOC_PATH)
    for ood_id, ood_query in EXTRA_OOD_QUERIES:
        cases.append(
            BenchmarkCase(
                case_id=ood_id,
                title="Supplementary Out-of-Domain Probe",
                query=ood_query,
                expected_owl=[],
                expected_pdfs=[],
                is_ood=True,
            )
        )

    in_domain_cases = [c for c in cases if not c.is_ood]
    ood_cases = [c for c in cases if c.is_ood]

    print(
        f"Index ready in {index_ms:.1f} ms | "
        f"OWL chunks: {len(engine.owl_chunks)} ({len(engine.ontology.classes)} classes, "
        f"{len(engine.ontology.properties)} properties) | "
        f"PDF chunks: {len(engine.pdf_chunks)} ({len(engine.pdf_files_summary)} files)"
    )
    print("=" * 96)
    print(f"{'ID':<6} | {'Type':<10} | {'PDF Hit':<9} | {'OWL Hit':<9} | {'Guardrail':<10} | {'Latency':>9}")
    print("-" * 96)

    latencies_ms: list[float] = []
    pdf_hits = 0
    owl_hits = 0
    combined_hits = 0
    guardrail_passes = 0

    for case in cases:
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
        latencies_ms.append(elapsed_ms)

        if not case.is_ood:
            retrieved_pdfs = {item["source"] for item in res["pdf_results"]}
            retrieved_owl = {item["entity_name"] for item in res["owl_results"]}
            # Expected PDFs/OWL entities count as a hit when at least one expected source is retrieved
            pdf_matched = [p for p in case.expected_pdfs if p in retrieved_pdfs]
            owl_matched = [o for o in case.expected_owl if o in retrieved_owl]

            pdf_ok = bool(pdf_matched) if case.expected_pdfs else True
            owl_ok = bool(owl_matched) if case.expected_owl else True
            if pdf_ok:
                pdf_hits += 1
            if owl_ok:
                owl_hits += 1
            if pdf_ok and owl_ok and res["has_relevant_context"]:
                combined_hits += 1

            pdf_str = f"{len(pdf_matched)}/{len(case.expected_pdfs)}"
            owl_str = f"{len(owl_matched)}/{len(case.expected_owl)}"
            guard_str = "PASS (ctx)" if res["has_relevant_context"] else "FAIL"
            print(
                f"{case.case_id:<6} | {'In-Domain':<10} | {pdf_str:<9} | {owl_str:<9} | {guard_str:<10} | {elapsed_ms:>6.2f} ms"
            )
        else:
            guard_resp = simulate_guardrail_response(res)
            passed = (not res["has_relevant_context"]) and (guard_resp == NO_CONTEXT_RESPONSE)
            if passed:
                guardrail_passes += 1
            guard_str = "PASS (OOD)" if passed else "FAIL"
            print(
                f"{case.case_id:<6} | {'OOD Probe':<10} | {'-':<9} | {'-':<9} | {guard_str:<10} | {elapsed_ms:>6.2f} ms"
            )

    print("=" * 96)
    n_in = len(in_domain_cases)
    n_ood = len(ood_cases)
    pdf_hit_rate = (pdf_hits / n_in * 100.0) if n_in else 0.0
    owl_hit_rate = (owl_hits / n_in * 100.0) if n_in else 0.0
    combined_hit_rate = (combined_hits / n_in * 100.0) if n_in else 0.0
    guardrail_acc = (guardrail_passes / n_ood * 100.0) if n_ood else 0.0
    avg_latency = statistics.mean(latencies_ms) if latencies_ms else 0.0
    p95_latency = (
        sorted(latencies_ms)[max(0, int(0.95 * len(latencies_ms)) - 1)]
        if latencies_ms
        else 0.0
    )

    print(f"In-Domain Queries Evaluated : {n_in}")
    print(f"PDF Retrieval Hit Rate      : {pdf_hits}/{n_in} ({pdf_hit_rate:.1f}%)")
    print(f"OWL Retrieval Hit Rate      : {owl_hits}/{n_in} ({owl_hit_rate:.1f}%)")
    print(f"Combined Retrieval Hit Rate : {combined_hits}/{n_in} ({combined_hit_rate:.1f}%)")
    print(f"Out-of-Domain Guardrail Acc : {guardrail_passes}/{n_ood} ({guardrail_acc:.1f}%)")
    print(f"Average Retrieval Latency   : {avg_latency:.2f} ms (p95: {p95_latency:.2f} ms)")

    if combined_hits < n_in or guardrail_passes < n_ood:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run_benchmark())
