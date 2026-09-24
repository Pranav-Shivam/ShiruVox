from pydantic import BaseModel

from app.eval.schema import Latency, Run, Scores


class RunSummaryResponse(BaseModel):
    run_id: str
    created_at: str
    config_name: str
    judge_model: str
    n_items: int
    aggregate: Scores
    latency: Latency

    @classmethod
    def from_run(cls, run: Run) -> "RunSummaryResponse":
        return cls(
            run_id=run.run_id,
            created_at=run.created_at,
            config_name=run.config.name,
            judge_model=run.judge.model,
            n_items=run.dataset.n_items,
            aggregate=run.metrics.aggregate,
            latency=run.latency,
        )


RunResponse = Run
