"""Split generated.jsonl into judge batches.

    python eval/judge/make_batches.py --run-id ID [--size 10]

Writes eval/results/.work/<run_id>/batches/batch_NN.json (a JSON list of items with
id, surface, difficulty, question, ground_truth, answerable, contexts, answer).
"""
import argparse
import json
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent / "results" / ".work"
FIELDS = ("id", "surface", "difficulty", "question", "ground_truth", "answerable", "contexts", "answer")


def make_batches(run_dir: Path, size: int) -> list[Path]:
    rows = [json.loads(l) for l in (run_dir / "generated.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    out = run_dir / "batches"
    out.mkdir(exist_ok=True)
    paths = []
    for i in range(0, len(rows), size):
        path = out / f"batch_{i // size + 1:02d}.json"
        path.write_text(json.dumps([{k: r[k] for k in FIELDS} for r in rows[i:i + size]],
                                   indent=2, ensure_ascii=False), encoding="utf-8")
        paths.append(path)
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--size", type=int, default=10)
    args = parser.parse_args()
    made = make_batches(WORK / args.run_id, args.size)
    print(f"wrote {len(made)} batches to {made[0].parent}")
