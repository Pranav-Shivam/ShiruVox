from pydantic import BaseModel

from app.eval.schema import Config, Dataset, Judge, Latency, Metrics, Run


class RunSummaryResponse(BaseModel):
    """A run without its samples: same nested shape as the run file, so the list and detail routes agree."""

    run_id: str
    created_at: str
    dataset: Dataset
    config: Config
    judge: Judge
    metrics: Metrics
    latency: Latency

    @classmethod
    def from_run(cls, run: Run) -> "RunSummaryResponse":
        return cls(
            run_id=run.run_id,
            created_at=run.created_at,
            dataset=run.dataset,
            config=run.config,
            judge=run.judge,
            metrics=run.metrics,
            latency=run.latency,
        )


RunResponse = Run
