"""Build the human-labeling sheet for judge validation (Task 7).

    python eval/validation/make_sheet.py [--run-id baseline] [--n 40] [--seed 42]

Writes eval/validation/label_sheet.csv from a scored run. Judge scores are left out on
purpose so labels are independent. Fill the four `human_*` columns with 0, 0.5 or 1
using the definitions in eval/judge/rubric.md, then run agreement.py.
"""
import argparse
import csv
import json
import random
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent
QUOTAS = {"document_chat": 22, "youtube_chat": 12, "study": 6}  # scaled to --n below
COLUMNS = ["id", "surface", "question", "ground_truth", "contexts", "answer",
           "human_faithfulness", "human_context_precision", "human_context_recall", "human_answer_relevancy"]


def pick(samples: list[dict], n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    scale = n / sum(QUOTAS.values())
    chosen: list[dict] = []
    for surface, quota in QUOTAS.items():
        pool = [s for s in samples if s["surface"] == surface]
        unanswerable = [s for s in pool if s["ground_truth"].startswith("NOT ANSWERABLE")]
        rest = [s for s in pool if s not in unanswerable]
        take = round(quota * scale)
        keep = rng.sample(unanswerable, min(len(unanswerable), max(1, take // 5)))
        chosen += keep + rng.sample(rest, min(len(rest), take - len(keep)))
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="baseline")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    run = json.loads((EVAL / "results" / f"{args.run_id}.json").read_text(encoding="utf-8"))
    rows = pick(run["samples"], args.n, args.seed)
    out = EVAL / "validation" / "label_sheet.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for s in rows:
            ctx = "\n---\n".join(f"[{i + 1}] {c}" for i, c in enumerate(s["contexts"])) or "(no contexts retrieved)"
            w.writerow({"id": s["id"], "surface": s["surface"], "question": s["question"],
                        "ground_truth": s["ground_truth"], "contexts": ctx, "answer": s["answer"]})
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
