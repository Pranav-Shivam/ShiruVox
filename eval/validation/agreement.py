"""Compute judge-vs-human agreement per metric (Task 7).

    python eval/validation/agreement.py [--run-id baseline]

Reads the filled eval/validation/label_sheet.csv and the scored run, writes
eval/validation/agreement.json and prints a table. Rows with a blank label for a
metric are skipped for that metric. Study rows only carry faithfulness/precision.
"""
import argparse
import csv
import json
import statistics
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent
METRICS = ("faithfulness", "context_precision", "context_recall", "answer_relevancy")
CLOSE = 0.25  # "agrees" = judge within one half-step of the human label


def pearson(xs: list[float], ys: list[float]):
    if len(xs) < 3 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    return round(statistics.correlation(xs, ys), 3)


def agreement(pairs: list[tuple[float, float]]) -> dict:
    human = [h for h, _ in pairs]
    judge = [j for _, j in pairs]
    diffs = [abs(h - j) for h, j in pairs]
    return {
        "n": len(pairs),
        "pearson": pearson(human, judge),
        "mean_abs_diff": round(statistics.mean(diffs), 3) if diffs else None,
        "within_0.25": round(sum(d <= CLOSE for d in diffs) / len(diffs), 3) if diffs else None,
    }


def collect(labels: list[dict], samples: dict[str, dict]) -> dict[str, list[tuple[float, float]]]:
    out: dict[str, list[tuple[float, float]]] = {m: [] for m in METRICS}
    for row in labels:
        judged = samples[row["id"]]["scores"]
        for m in METRICS:
            raw = (row.get(f"human_{m}") or "").strip()
            if raw and judged[m] is not None:
                out[m].append((float(raw), float(judged[m])))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="baseline")
    args = ap.parse_args()
    run = json.loads((EVAL / "results" / f"{args.run_id}.json").read_text(encoding="utf-8"))
    samples = {s["id"]: s for s in run["samples"]}
    with (EVAL / "validation" / "label_sheet.csv").open(newline="", encoding="utf-8-sig") as fh:
        labels = list(csv.DictReader(fh))
    result = {"run_id": args.run_id, "judge": run["judge"], "metrics": {m: agreement(p) for m, p in collect(labels, samples).items()}}
    (EVAL / "validation" / "agreement.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"{'metric':18} {'n':>3} {'pearson':>8} {'mean|diff|':>11} {'within 0.25':>12}")
    for m, a in result["metrics"].items():
        print(f"{m:18} {a['n']:>3} {str(a['pearson']):>8} {str(a['mean_abs_diff']):>11} {str(a['within_0.25']):>12}")


if __name__ == "__main__":
    main()
