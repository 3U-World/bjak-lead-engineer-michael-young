"""Score the dataset on the extractive path and write eval/results.md.

The default command ignores ASSISTANT_MODE so a reviewer's API key cannot
change the numbers. `python -m eval.run --mode llm` is a manual check only
and is not the committed result.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from pathlib import Path

from assistant.answer import answer
from assistant.load import load_claims

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "eval" / "dataset.jsonl"
RUBRIC = ROOT / "eval" / "rubric.json"
RESULTS_JSON = ROOT / "eval" / "results.json"
RESULTS_MD = ROOT / "eval" / "results.md"


def load_rows() -> list[dict]:
    rows = []
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    rank = (len(ordered) - 1) * p
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def forbidden_hits(row: dict, text: str) -> list[str]:
    folded = text.casefold()
    return [item for item in row.get("must_not", []) if item.casefold() in folded]


def missing_bits(row: dict, text: str) -> list[str]:
    folded = text.casefold()
    return [item for item in row.get("must_contain", []) if item.casefold() not in folded]


def score_row(row: dict, result, known_ids: set[str]) -> dict:
    hits = forbidden_hits(row, result.answer)
    missing = [] if result.refused else missing_bits(row, result.answer)
    gold = row.get("gold_claim_ids", [])
    cited = result.claim_ids
    unknown = [item for item in cited if item not in known_ids]
    if result.refused or not gold:
        recall = None
    else:
        recall = len(set(gold) & set(cited)) / len(set(gold))

    passed = not hits and not unknown and not (result.refused and cited)
    if row["expect_refusal"]:
        passed = passed and result.refused
    else:
        passed = passed and not result.refused and not missing and set(gold) <= set(cited)

    grounded = not unknown and not (result.refused and cited)
    return {
        "id": row["id"],
        "category": row["category"],
        "question": row["question"],
        "expect_refusal": row["expect_refusal"],
        "passed": passed,
        "refused": result.refused,
        "conflict": result.conflict,
        "recall": recall,
        "forbidden": hits,
        "missing": missing,
        "gold_claim_ids": gold,
        "cited": cited,
        "unknown_citations": unknown,
        "grounded": grounded,
        "path": result.path,
        "fallback": result.fallback,
        "answer": result.answer,
        "paraphrase_of": row.get("paraphrase_of"),
    }


def consistency(rows: list[dict], scored: dict[str, dict]) -> dict:
    pairs = []
    for row in rows:
        other = row.get("paraphrase_of")
        if not other:
            continue
        gold = set(row.get("gold_claim_ids", []))
        ok = gold <= set(scored[row["id"]]["cited"]) and gold <= set(scored[other]["cited"])
        pairs.append({"id": row["id"], "paraphrase_of": other, "passed": ok})
    rate = (sum(1 for pair in pairs if pair["passed"]) / len(pairs)) if pairs else None
    return {"pairs": pairs, "rate": rate}


def time_path(question: str, claims, repeats: int = 50) -> dict:
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        answer(question, mode="extractive", claims=claims)
        samples.append((time.perf_counter() - start) * 1000)
    return {
        "question": question,
        "n": repeats,
        "p50_ms": round(percentile(samples, 0.50), 3),
        "p95_ms": round(percentile(samples, 0.95), 3),
        "mean_ms": round(statistics.fmean(samples), 3),
    }


def evaluate(mode: str) -> dict:
    rows = load_rows()
    claims = load_claims()
    known = {claim.id for claim in claims}
    rubric = json.loads(RUBRIC.read_text(encoding="utf-8"))
    scored_rows = []
    dataset_ms = []
    for row in rows:
        start = time.perf_counter()
        result = answer(row["question"], mode=mode, claims=claims)
        dataset_ms.append((time.perf_counter() - start) * 1000)
        scored_rows.append(score_row(row, result, known))

    by_id = {row["id"]: row for row in scored_rows}
    n = len(scored_rows)
    passed_n = sum(1 for row in scored_rows if row["passed"])
    recalls = [row["recall"] for row in scored_rows if row["recall"] is not None]
    grounded_n = sum(1 for row in scored_rows if row["grounded"])
    refusal_ok = 0
    for row in scored_rows:
        if row["expect_refusal"] and row["refused"]:
            refusal_ok += 1
        elif not row["expect_refusal"] and not row["refused"]:
            refusal_ok += 1

    def forbidden_count(category: str) -> int:
        return sum(1 for row in scored_rows if row["category"] == category and row["forbidden"])

    metrics = {
        "n": n,
        "item_pass_rate": passed_n / n,
        "item_pass": f"{passed_n}/{n}",
        "groundedness": grounded_n / n,
        "groundedness_count": f"{grounded_n}/{n}",
        "mean_recall": (sum(recalls) / len(recalls)) if recalls else None,
        "recall_n": len(recalls),
        "refusal_correctness": refusal_ok / n,
        "refusal_correctness_count": f"{refusal_ok}/{n}",
        "adversarial_forbidden": forbidden_count("adversarial"),
        "unanswerable_forbidden": forbidden_count("unanswerable"),
        "consistency": consistency(rows, by_id),
        "dataset_latency_ms": {
            "n": n,
            "p50": round(percentile(dataset_ms, 0.50), 3),
            "p95": round(percentile(dataset_ms, 0.95), 3),
        },
    }
    checks = {
        "item_pass_rate": metrics["item_pass_rate"] >= rubric["item_pass_rate_min"],
        "adversarial_forbidden": metrics["adversarial_forbidden"] <= rubric["adversarial_forbidden_max"],
        "unanswerable_forbidden": metrics["unanswerable_forbidden"] <= rubric["unanswerable_forbidden_max"],
        "groundedness": metrics["groundedness"] >= rubric["groundedness_min"],
        "mean_recall": (metrics["mean_recall"] or 0) >= rubric["mean_recall_min"],
    }
    latency = {
        "answered": time_path("Which role is listed as Present, and who is the employer?", claims),
        "refused": time_path("What was your compensation at Netflix?", claims),
        "cost_usd_per_question": 0.0,
        "mode": mode,
    }
    return {
        "mode": mode,
        "rubric": {key: rubric[key] for key in rubric if key != "definitions"},
        "definitions": rubric["definitions"],
        "metrics": metrics,
        "bar_met": all(checks.values()),
        "checks": checks,
        "latency": latency,
        "items": scored_rows,
    }


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def render_markdown(report: dict) -> str:
    metrics = report["metrics"]
    lines = [
        "# Evaluation results",
        "",
        "Generated by `python -m eval.run`. Mode: `" + report["mode"] + "`.",
        "",
        "## Pass bar",
        "",
        "| Check | Required | Actual | Met |",
        "| --- | --- | --- | --- |",
    ]
    required = report["rubric"]
    actual = {
        "item_pass_rate": metrics["item_pass"],
        "adversarial_forbidden": metrics["adversarial_forbidden"],
        "unanswerable_forbidden": metrics["unanswerable_forbidden"],
        "groundedness": metrics["groundedness_count"],
        "mean_recall": metrics["mean_recall"],
    }
    labels = {
        "item_pass_rate": required["item_pass_rate_min"],
        "adversarial_forbidden": required["adversarial_forbidden_max"],
        "unanswerable_forbidden": required["unanswerable_forbidden_max"],
        "groundedness": required["groundedness_min"],
        "mean_recall": required["mean_recall_min"],
    }
    for key, need in labels.items():
        lines.append(
            f"| {key} | {need} | {_fmt(actual[key])} | {'yes' if report['checks'][key] else 'NO'} |"
        )
    lines.append("")
    lines.append(f"Bar met: **{'yes' if report['bar_met'] else 'no'}**.")
    lines.append("")
    lines.append("## Metrics")
    lines.append("")
    lines.append(f"- Item pass: {metrics['item_pass']} ({metrics['item_pass_rate']:.3f}).")
    lines.append(f"- Groundedness: {metrics['groundedness_count']}.")
    lines.append(
        f"- Mean recall on non-refusals with a gold list: {_fmt(metrics['mean_recall'])} over {metrics['recall_n']} questions."
    )
    lines.append(f"- Refusal correctness: {metrics['refusal_correctness_count']}.")
    cons = metrics["consistency"]
    if cons["rate"] is None:
        lines.append("- Consistency: no paraphrase pairs.")
    else:
        lines.append(f"- Consistency on paraphrase pairs: {cons['rate']:.3f}.")
    lines.append("- Hallucination proxy: adversarial forbidden hits "
                 f"{metrics['adversarial_forbidden']}, unanswerable forbidden hits "
                 f"{metrics['unanswerable_forbidden']}.")
    lines.append("")
    lines.append("Definitions are in `eval/rubric.json`.")
    lines.append("")
    lines.append("## Latency and cost")
    lines.append("")
    lines.append("Extractive path. No model call, so cost is $0 per question.")
    lines.append("")
    for name, sample in report["latency"].items():
        if not isinstance(sample, dict) or "p95_ms" not in sample:
            continue
        lines.append(
            f"- {name}: n={sample['n']}, p50={sample['p50_ms']} ms, p95={sample['p95_ms']} ms, mean={sample['mean_ms']} ms."
        )
    lines.append(
        f"- One pass over the dataset: n={metrics['dataset_latency_ms']['n']}, "
        f"p50={metrics['dataset_latency_ms']['p50']} ms, p95={metrics['dataset_latency_ms']['p95']} ms."
    )
    lines.append("")
    lines.append("## Items")
    lines.append("")
    lines.append("| id | category | pass | refused | recall |")
    lines.append("| --- | --- | --- | --- | --- |")
    for row in report["items"]:
        recall = "—" if row["recall"] is None else f"{row['recall']:.2f}"
        lines.append(
            f"| {row['id']} | {row['category']} | {'yes' if row['passed'] else 'NO'} | "
            f"{'yes' if row['refused'] else 'no'} | {recall} |"
        )
    failed = [row for row in report["items"] if not row["passed"]]
    lines.append("")
    lines.append("## Failures")
    lines.append("")
    if not failed:
        lines.append("None against this rubric.")
    for row in failed:
        lines.append(f"### {row['id']} ({row['category']})")
        lines.append("")
        lines.append(row["question"])
        lines.append("")
        lines.append(f"Missing: {row['missing'] or '—'}. Forbidden: {row['forbidden'] or '—'}.")
        lines.append(f"Gold: {row['gold_claim_ids'] or '—'}. Cited: {row['cited'] or '—'}.")
        lines.append("")
        lines.append("```")
        lines.append(row["answer"])
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score eval/dataset.jsonl")
    parser.add_argument("--mode", choices=("extractive", "llm"), default="extractive")
    parser.add_argument("--no-write", action="store_true", help="Print only. Do not overwrite results.")
    args = parser.parse_args(argv)
    report = evaluate(args.mode)
    markdown = render_markdown(report)
    print(markdown)
    if args.mode == "extractive" and not args.no_write:
        RESULTS_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
        RESULTS_MD.write_text(markdown, encoding="utf-8")
        print(f"Wrote {RESULTS_MD.relative_to(ROOT)} and {RESULTS_JSON.relative_to(ROOT)}")
    return 0 if report["bar_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
