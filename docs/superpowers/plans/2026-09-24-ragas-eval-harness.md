# RAGAS Eval Harness + Dashboard Implementation Plan

> **Update 2026-09-25:** the judge is Claude agents scoring in batches (`claude-sonnet-5`, rubric v1), not the OpenAI judge described below, and answer relevancy is LLM-rated rather than embedding-based. Task 4 ran a reduced matrix of 7 tuning runs. See `eval/README.md` for what was actually built and measured.

**Goal:** Measure ShiruVox RAG quality with RAGAS (faithfulness, context precision, context recall, answer relevancy), show results in an in-app dashboard, and publish a README with a metric table and before/after retrieval-tuning numbers.

**Scope decisions (agreed 2026-09-24)**
- Same repo. Eval code in top-level `eval/`; backend routes in `backend/api/v1/eval/`; page in `frontend/src/pages/Eval.tsx`.
- Corpus: public-domain only (Gutenberg text, public-domain/CC YouTube transcript). Committed to repo.
- Judge + embeddings: OpenAI (`gpt-4o-mini` dev, stronger model for reported runs). Model recorded in every run.
- Dashboard: React, login-protected, Recharts.
- No Laya in this version.
- Surfaces evaluated: document chat, YouTube chat, study features (faithfulness + precision only). OCR/TTS/voice audio out of scope (stated in README).

**Pipeline under test:** `RetrievalService.hybrid_search` (HyDE -> vector + keyword -> RRF) then chat prompt in `ChatService`.

---

## Task 1: Corpus and dataset
- Pick and verify license of 2-3 public-domain docs + 1-2 YouTube transcripts; commit under `eval/corpus/` with a LICENSES note.
- Ingest through the normal document/YouTube services into an eval user/source.
- Generate ~100-150 Q&A (`question`, `ground_truth`, `source_type`, `source_id`, `surface`, `difficulty`) synthetically, hand-review, include multi-chunk and unanswerable items.
- Store `eval/datasets/*.jsonl`; record dataset hash.
- **Done when:** dataset file validates against a schema test; every item's source exists.

## Task 2: Parameterize retrieval knobs
- Add optional params to `hybrid_search`: `use_hyde`, `rrf_k`, `overfetch`, `mode` (hybrid|vector|keyword). Defaults reproduce current behavior exactly.
- **Done when:** existing retrieval tests pass unchanged; new tests cover each knob.

## Task 3: Eval runner
- `eval/run.py --config <yaml> --dataset <jsonl>`: per item run retrieval + answer generation via the chat prompt path; collect question, contexts, answer, ground truth.
- Score with RAGAS (four metrics), judge/embeddings configurable.
- Write `eval/results/<run_id>.json`: config, judge model, git sha, dataset hash, per-sample scores, aggregates, latency, token cost.
- **Done when:** baseline run completes end to end on a small slice and the JSON matches a schema test.

## Task 4: Baseline + tuning runs
- Runs: baseline; no-HyDE; vector-only; keyword-only; RRF_K sweep; n_results sweep; overfetch sweep.
- Pick best config = "after". Cost estimate approved before full runs.
- **Done when:** results committed; before/after delta computed per metric.

## Task 5: Backend eval routes
- `GET /api/v1/eval/runs`, `GET /api/v1/eval/runs/{id}`; read-only over `eval/results/`; same auth as other routes; follow backend layer order in the backend structure doc.
- **Done when:** pytest covers list, get, 404, auth required.

## Task 6: Frontend dashboard
- `lib/evalApi.ts`, `pages/Eval.tsx`, route in `App.tsx`, add Recharts.
- Views: Overview table, Compare (baseline vs candidate + deltas), History trend, Drill-down (worst samples with question, contexts, answer, ground truth).
- **Done when:** Vitest passes, `npm run build` and `npm run lint` clean, page verified in browser against committed sample results.

## Task 7: Judge validation
- Hand-label 30-50 samples; compute judge-vs-human agreement per metric; store in `eval/validation/`.
- **Done when:** agreement numbers appear in README.

## Task 8: README and publish prep
- README section: metric definitions, metric table, before/after table, method, judge validation, limitations, reproduce steps, dashboard screenshots.
- Repo hygiene before public: scan for secrets/`.env`, review `.superpowers/` and the git stash entry, confirm sample `results/` lets dashboard run with no API key.
- **Done when:** fresh clone runs dashboard from committed results.

## Optional (later)
- GitHub Action running a small eval on PRs.

## Risks
- Judge noise -> mitigated by Task 7 and reporting judge model.
- Synthetic dataset bias -> hand review, unanswerable items, say so in limitations.
- OpenAI cost -> estimate first, cache per-run outputs so scoring can rerun without regenerating.
