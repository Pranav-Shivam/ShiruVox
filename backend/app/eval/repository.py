import json
import re
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from app.eval.schema import RUN_ID_PATTERN, Run

_RUN_ID_RE = re.compile(RUN_ID_PATTERN)


class EvalRunRepository:
    """Read-only access to eval/results/<run_id>.json files."""

    def __init__(self, results_dir: str):
        self._dir = Path(results_dir)

    def list_runs(self) -> list[Run]:
        """All valid runs, newest first. Files that are not valid runs are skipped."""
        if not self._dir.is_dir():
            return []
        runs = [run for path in self._dir.glob("*.json") if (run := self._load(path)) is not None]
        return sorted(runs, key=lambda r: (r.created_at, r.run_id), reverse=True)

    def get_run(self, run_id: str) -> Optional[Run]:
        if not _RUN_ID_RE.fullmatch(run_id):
            return None
        return self._load(self._dir / f"{run_id}.json")

    @staticmethod
    def _load(path: Path) -> Optional[Run]:
        try:
            run = Run.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError):
            return None
        return run if run.run_id == path.stem else None
