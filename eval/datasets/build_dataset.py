"""Merge eval/datasets/src/*.jsonl into eval_v1.jsonl and record its sha256.

Run from repo root: python eval/datasets/build_dataset.py
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "eval_v1.jsonl"


def main() -> None:
    lines = []
    for src in sorted((HERE / "src").glob("*.jsonl")):
        for raw in src.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                lines.append(json.dumps(json.loads(raw), ensure_ascii=False))
    OUT.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    (HERE / "eval_v1.sha256").write_text(f"{digest}  {OUT.name}\n", encoding="utf-8")
    print(f"{len(lines)} items, sha256 {digest}")


if __name__ == "__main__":
    main()
