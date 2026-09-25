"""Print a markdown metric table and per-metric deltas vs a baseline run.

    python eval/compare.py [--baseline baseline]

Reads eval/results/*.json (skipping the schema). "Overall" is the unweighted mean of
the four aggregate metrics; it is only a ranking aid, not a RAGAS metric.
"""
import argparse
import json
import random
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
METRICS = ("faithfulness", "context_precision", "context_recall", "answer_relevancy")


def load_runs() -> dict[str, dict]:
    runs = {}
    for path in sorted(RESULTS.glob("*.json")):
        if path.name == "run.schema.json":
            continue
        run = json.loads(path.read_text(encoding="utf-8"))
        runs[run["run_id"]] = run
    return runs


def overall(agg: dict) -> float:
    vals = [agg[m] for m in METRICS if agg[m] is not None]
    return sum(vals) / len(vals)


def sample_means(run: dict) -> dict[str, float]:
    out = {}
    for s in run["samples"]:
        vals = [v for v in s["scores"].values() if v is not None]
        out[s["id"]] = sum(vals) / len(vals)
    return out


def paired_ci(base: dict, run: dict, iters: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean per-sample score difference (run - base) with a 95% paired bootstrap CI."""
    a, b = sample_means(base), sample_means(run)
    diffs = [b[i] - a[i] for i in a]
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(iters))
    return sum(diffs) / len(diffs), means[int(0.025 * iters)], means[int(0.975 * iters)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default="baseline")
    args = ap.parse_args()
    runs = load_runs()
    base = runs[args.baseline]["metrics"]["aggregate"]
    print("| Run | Faithfulness | Ctx precision | Ctx recall | Answer relevancy | Overall | Overall delta vs baseline (95% CI) | Mean latency (s) |")
    print("|---|---|---|---|---|---|---|---|")
    for rid, run in sorted(runs.items(), key=lambda kv: -overall(kv[1]["metrics"]["aggregate"])):
        agg = run["metrics"]["aggregate"]
        cells = []
        for m in METRICS:
            delta = "" if rid == args.baseline else f" ({agg[m] - base[m]:+.3f})"
            cells.append(f"{agg[m]:.3f}{delta}")
        if rid == args.baseline:
            ci = "-"
        else:
            d, lo, hi = paired_ci(runs[args.baseline], run)
            ci = f"{d:+.3f} [{lo:+.3f}, {hi:+.3f}]" + ("" if lo <= 0 <= hi else " *")
        print(f"| {rid} | " + " | ".join(cells) + f" | {overall(agg):.3f} | {ci} | {run['latency']['mean_ms'] / 1000:.1f} |")


if __name__ == "__main__":
    main()
