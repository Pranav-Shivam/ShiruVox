# Context Engineering — Study & Reference

Primary source: [Anthropic, *Effective Context Engineering for AI Agents*](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents). Supporting: [Liu et al., *Lost in the Middle* (TACL 2024)](https://arxiv.org/abs/2307.03172), [Anthropic *Contextual Retrieval*](https://www.anthropic.com/news/contextual-retrieval), [Microsoft LLMLingua](https://www.microsoft.com/en-us/research/project/llmlingua/).

**The one-line thesis (Anthropic's):** context engineering is *"finding the smallest set of high-signal tokens that maximize the likelihood of some desired outcome."* Prompt engineering optimizes one string; context engineering optimizes *what state exists in the window at each inference turn* across a whole agent loop.

Interview framing to memorize: prompt engineering is a function; context engineering is a **resource allocation policy over a scarce, degrading, per-turn-recomputed buffer**.

---

## 1. Context-Window Budgeting

### Why the window is costed, not free

Three independent costs, and you should be able to name all three:

1. **Money/latency** — tokens are billed per turn, and in an agent loop the whole window is re-sent every step. A 40K-token context over a 20-step loop is 800K tokens of prefill. (Prompt caching changes the economics but not the attention economics.)
2. **Attention dilution** — Anthropic's term is **attention budget**. Self-attention is n² pairwise relations over n tokens; every token you add spends from a finite pool. Models are also trained predominantly on shorter sequences, so long-range dependency handling is out-of-distribution.
3. **Context rot** — accuracy degrades as the window fills, independent of the limit. A 200K window does not mean 200K usable tokens. Related failure: **context pollution**, where stale or irrelevant material (a failed tool call, a superseded plan, an old retrieval) keeps steering the model.

### How to actually build a budget

Write it as a table with hard caps per compartment, then enforce the caps in code — not as a guideline.

| Compartment | Typical share | Behavior when over cap |
|---|---|---|
| System prompt + tool schemas | 5–10% | Hard-fixed; changes go through review |
| Retrieved context (RAG) | 40–60% | Drop lowest-reranked chunks |
| Conversation / agent history | 15–25% | Rolling summarization (compaction) |
| Tool outputs / observations | 10–20% | Truncate + clear oldest results |
| Scratchpad / working memory | 5–10% | Persist to file/DB, re-read on demand |
| **Headroom for output** | 10% | Never allocate |

```python
BUDGET = {  # tokens, model window = 128k, usable target = 60k
    "system": 4_000, "tools_schema": 3_000, "retrieved": 30_000,
    "history": 12_000, "tool_outputs": 8_000, "scratchpad": 3_000,
}
def assemble(parts):
    for name, cap in BUDGET.items():
        parts[name] = truncate_to(parts[name], cap, policy=POLICY[name])
    assert count_tokens(parts) <= 60_000
    return render(parts)
```

Key practices:
- **Measure the ceiling empirically.** Run a needle-in-haystack or a domain eval at 10K/30K/60K/120K fill and find where accuracy knees over. That knee, not the model's advertised limit, is your usable budget.
- **Budget per *turn*, not per session.** In an agent loop the per-turn window is what matters; session totals go to cost dashboards.
- **Instrument it.** Log `tokens_by_compartment` on every request. You cannot tune what you do not trace.
- **System prompt "right altitude"** (Anthropic): not brittle hardcoded if/else logic, not vague "be helpful" gesturing — *"specific enough to guide behavior effectively, yet flexible enough to provide the model with strong heuristics."* Structure with XML tags or Markdown headers (`<background>`, `<instructions>`, `## Tool guidance`). Start minimal with your strongest model, add instructions only in response to observed failure modes.
- **Tools are context too.** Overlapping tools burn schema tokens *and* cause selection errors. Anthropic: *"If a human engineer can't definitively say which tool should be used in a given situation, an AI agent can't be expected to do better."*
- **Few-shot: canonical, not exhaustive.** Curate a small diverse set; do not stuff edge cases. Examples are the "pictures worth a thousand words."

---

## 2. Chunking Strategies

Chunking is a *lossy pre-commitment*: you decide at index time what the retriever is allowed to see as an atomic unit.

| Strategy | How | Best for | Failure mode |
|---|---|---|---|
| **Fixed-size** | N tokens, fixed overlap | Homogeneous text, fast baselines | Splits mid-sentence/mid-table; severs entity from its definition |
| **Recursive character** | Split on `\n\n` → `\n` → `. ` → chars until under size | General default (LangChain's `RecursiveCharacterTextSplitter`) | Still structure-blind for tables/code |
| **Semantic** | Embed sentences, cut where cosine similarity between adjacent windows drops past a percentile threshold | Narrative docs with topic shifts | Embedding cost at index time; threshold tuning; unstable on terse/listy text |
| **Document-structure-aware** | Split on headings, sections, table boundaries, clause numbers; carry heading path into chunk | Specs, contracts, RFQs, API docs | Needs a real parser (Unstructured, layout models) per format |
| **Late chunking** | Embed the *whole* document with a long-context embedder, then pool token embeddings per chunk | Preserves cross-chunk context in the vector itself | Requires long-context embedding model |
| **Contextual retrieval** | LLM prepends a 50–100 token situating blurb to each chunk before embedding | Highest-value production fix | One-time indexing cost (~$1.02 per million doc tokens with caching) |

### Size and overlap trade-offs
- **Small chunks (128–256 tok):** precise embeddings, high retrieval precision, but fragments meaning — the LLM gets shards it must reassemble. Needs higher top-K.
- **Large chunks (1000–2000 tok):** self-contained, fewer needed, but the embedding averages multiple topics into a mushy vector → recall drops for specific queries.
- **Sweet spot in most production RAG: 300–800 tokens, 10–20% overlap.** Anthropic's contextual retrieval work uses chunks of "no more than a few hundred tokens."
- **Overlap** is insurance against boundary loss, and is a pure tax on index size and on dedup effort downstream. Zero overlap + structure-aware splitting often beats high overlap + fixed-size.

### The decoupling trick
Retrieve on one representation, pack another. Index small precise units (a sentence, a hypothetical question, a summary), but at pack time substitute the **parent chunk** or a window around the hit. This gets precision at retrieval and completeness at generation. (Small-to-big / parent-document retrieval.)

### Downstream impact
Chunking errors are *unrecoverable* by the generator. If the price table is split from its header row, no amount of reranking or prompting fixes it. Evaluate chunking with a retrieval-only metric (recall@K on a labeled query→gold-chunk set) *before* touching the generation prompt.

---

## 3. Retrieval Packing

You have K reranked chunks and a budget. How they enter the prompt matters measurably.

**Lost in the middle** (Liu et al.): performance is highest when relevant information sits at the **beginning or end** of the context and degrades significantly in the middle — a U-shaped curve, reproduced across models *including* explicitly long-context ones. Tested on multi-document QA and key-value retrieval.

### Packing rules
1. **Rerank before packing, always.** A cross-encoder or a hosted reranker (Cohere, Voyage, bge-reranker) over top-50..100 candidates, then keep top-5..20. Anthropic's numbers: contextual embeddings alone cut top-20 retrieval failure 35% (5.7%→3.7%); + contextual BM25 → 49% (→2.9%); + reranking → **67% (→1.9%)**.
2. **Hybrid retrieval.** Dense + BM25 with reciprocal rank fusion. BM25 catches exact identifiers (part numbers, SKUs, clause IDs) that embeddings smear.
3. **Order for the U-curve.** Put the single strongest chunk first and the second-strongest *last*; bury weaker ones in the middle. Equivalently: sort descending, then "fold" — `[1,3,5,...,6,4,2]`.
4. **Put the question after the context** for long packs (recency advantage), and restate the task instruction at the end.
5. **Deduplicate.** Overlapping chunks and near-duplicate documents waste budget and bias the model toward repeated claims. MinHash/SimHash at the paragraph level, or embedding cosine > 0.95 → drop.
6. **Diversity vs relevance.** Pure top-K relevance returns five paraphrases of the same passage. **MMR** (maximal marginal relevance) trades a tuned λ between query similarity and novelty vs already-selected chunks. Rule of thumb: for single-fact lookups favor relevance (λ≈0.8); for synthesis/comparison queries favor diversity (λ≈0.5). For multi-source questions, enforce a per-document cap (max 2 chunks per source doc).
7. **Label every chunk.** Source id, title, date, and a stable citation key. Unlabeled blobs make grounding and citation impossible and encourage fabrication.

```
<context>
<doc id="RFQ-8821" source="spec_v3.pdf" section="4.2 Tolerances" date="2025-11-03">
...
</doc>
</context>
```

8. **Just-in-time over pre-loading.** Anthropic's point: rather than stuffing everything upfront, give the agent lightweight identifiers (file paths, record IDs, URLs) and *tools* to load content on demand. Claude Code is the worked example — `CLAUDE.md` loads upfront, `glob`/`grep` fetch at runtime, "effectively bypassing the issues of stale indexing." Hybrid is usually best: preload the few things always needed for latency, let the agent pull the rest.

---

## 4. Context Compression

### Summarization-based (semantic compression)
An LLM rewrites a long span into a shorter one. Applies to tool outputs, retrieved docs, and conversation history. Design decisions:
- **What to preserve explicitly.** Anthropic's compaction guidance: preserve architectural decisions and unresolved bugs; discard redundant tool outputs. Give the summarizer a *schema*, not "summarize this."
- **Recall-first, then precision.** Anthropic: maximize recall first (capture everything relevant), then iterate to tighten. A compaction prompt that drops a constraint silently is worse than one that's verbose.
- **Cheapest safe form: tool-result clearing.** Drop the bodies of old tool calls, keep the call signature and a one-line outcome. Anthropic calls this "the safest" lightweight compaction.

### Token-level prompt compression (LLMLingua family)
A small model (GPT-2/LLaMA-7B scale) computes token perplexity and **deletes low-information tokens**, exploiting the fact that LLMs recover meaning from degraded text. Roughly:
- **LLMLingua:** budget controller allocates compression across prompt components, iterative token-level compression, 2–20x compression with limited loss.
- **LongLLMLingua:** adds *question-aware* compression — scores tokens by relevance to the query, and reorders documents — explicitly targeting lost-in-the-middle. Reports accuracy *gains* alongside compression on long-context QA.
- **LLMLingua-2:** distilled token-classification model, much faster, task-agnostic.

Trade-offs: compression costs an extra model call (latency), output is unreadable to humans (hurts debugging/audit), and it's dangerous for content where exact strings matter — numbers, part codes, legal clauses, SQL. **Never token-compress quantitative or contractual content.**

### Selective / hierarchical inclusion
- **Tiered detail:** full text for top-2 chunks, one-line summary for ranks 3–10, title-only index for the rest. The model can request expansion via a tool.
- **Document skeletons:** include the table of contents / heading tree always, bodies on demand.
- **Field projection:** for structured tool outputs, return only the columns the task needs. A 40-column Snowflake row dump compresses 10x by selecting 4 columns.

### Fidelity trade-off, stated plainly
Every compression step is a lossy commit you cannot undo mid-task. Mitigations: keep the uncompressed artifact addressable (file path, row id) so the agent can re-fetch; never compress the *current* turn's working set; run an eval that specifically probes for post-compaction information loss ("does the agent still honor constraint X after compaction?").

---

## 5. Memory: Short-Term and Long-Term

**Short-term / session-scoped:** the conversation buffer and scratchpad. Lives in the window, dies with the session, cheap to write, expensive to keep.

**Long-term / persistent:** survives sessions, lives *outside* the window, retrieved on demand. Anthropic's framing here is **structured note-taking (agentic memory)** — the agent writes durable notes to files and pulls them back later. Their Pokémon example: maintaining precise state across thousands of steps and multi-hour sequences that far exceed any window. Anthropic shipped a file-based memory tool for exactly this.

### Storage choices
| Backing store | Good for | Weak at |
|---|---|---|
| **Files / markdown notes** | Agent-authored plans, progress logs, decisions; human-auditable; diffable | Fuzzy recall across many files |
| **Vector store** (Qdrant) | "Have we seen something like this before?" episodic recall, semantic similarity | Exactness, counting, updates/deletes, contradiction resolution |
| **Relational / KV** (Snowflake, Postgres) | Facts with identity: user prefs, entity attributes, prices, SLAs | Open-ended recall, paraphrase matching |
| **Knowledge graph** | Multi-hop entity relations, provenance | Write complexity, extraction quality ceiling |

Production answer is usually **all three**: structured DB for facts, vectors for episodes, files for agent plans.

### Write patterns
- **Write-on-conclusion** (safest): persist only when a turn ends with a durable fact or decision. Avoids memorizing the model's own speculation.
- **Write-on-extract:** an LLM pass extracts `{entity, attribute, value, source, confidence}` triples after each session.
- **Reflection/consolidation:** a periodic batch job merges, dedups, and resolves contradictions (newer wins, or higher-confidence wins). Without this, long-lived memory rots into a contradictory pile.
- Always store **provenance and timestamp**. Memory without a source is unverifiable and unfixable.

### Read patterns
- Retrieve memory the same way you retrieve documents: query → rerank → budget-capped pack, in its own compartment with its own cap.
- Mark memory as lower-authority than retrieved ground truth in the prompt: *"Prior session notes (may be stale; defer to retrieved documents on conflict)."*

### Summarize vs retain verbatim
Retain **verbatim** when the exact string is the value: identifiers, prices, quantities, tolerances, code, user-stated constraints, quoted requirements. **Summarize** narrative, reasoning traces, exploratory tool output, and superseded discussion. Practical rule: *verbatim for anything you'd have to be right about in front of a customer; summary for everything else.*

---

## 6. Managing Multi-Turn State Without Bloat

The failure mode in agentic loops is monotonic growth: every tool call appends, nothing is ever removed, and by step 30 the window is 80% stale observations.

### Techniques
1. **Sliding window + pinned head.** Keep the system prompt, the original task statement, and the last N turns verbatim. Everything between gets compacted. Pinning the original task prevents goal drift — the most common long-loop failure.
2. **Rolling compaction at a threshold.** When history exceeds its cap, summarize the oldest 50% into a structured state block and replace it:
```
<session_state>
Goal: ...
Decisions made: ...
Constraints discovered: ...
Open questions / unresolved errors: ...
Artifacts written: [paths]
</session_state>
```
3. **Tool-output truncation policy.** Cap every tool result at index time (e.g., 2K tokens), return `…truncated, N more rows; call get_rows(offset)` — the agent can paginate if it needs to. Stderr/stack traces: keep head + tail, drop the middle.
4. **Tool-result clearing.** After a tool result has been acted on, replace its body with a one-line outcome. Safest compaction with the least semantic risk.
5. **Externalize working memory.** The agent writes its plan/progress to a file (`todo.md`, a scratch table) and re-reads it. The window holds a pointer; the file holds the state. This is the single biggest lever for long-horizon runs.
6. **Sub-agent architectures.** A coordinator holds the high-level plan; specialized sub-agents each get a *clean* window for a focused task and return a condensed result. Anthropic's numbers: a sub-agent may burn tens of thousands of tokens internally and return **1,000–2,000 tokens** of summary. Clear separation of concerns; substantial gains on complex research tasks. Cost: latency, orchestration complexity, and lossy hand-offs — specify the return schema tightly.
7. **Loop guards.** Cap steps, detect repeated identical tool calls (same args twice → stop or force a different action), and set a token ceiling that triggers forced compaction rather than a hard failure.
8. **Fresh-context restart.** For very long jobs, periodically start a new session seeded only with the persisted state file. Bounded context by construction.

---

## Where This Lands in Your Work

- **Graph-RAG/HyDE + Qdrant is a packing problem as much as a retrieval one.** HyDE improves candidate recall; it does nothing about *order*. Adding a cross-encoder rerank over top-50 and U-curve ordering (best chunk first, second-best last) is a cheap, measurable win — Anthropic's own numbers put reranking at the difference between a 49% and a 67% failure-rate reduction. If Graph-RAG is expanding neighborhoods, you especially need a per-entity cap so one hub node doesn't crowd out the window.
- **RFQ documents are structure-heavy — spec tables, line items, tolerance clauses.** Fixed-size chunking is actively harmful here; document-structure-aware chunking with the heading/clause path prepended, plus contextual-retrieval-style blurbs, is the right default. And RFQ content is exactly where token-level compression must be forbidden: quantities and part numbers are the payload.
- **At 100K+ requests, context budget is a unit-cost line item.** Tokens-per-RFQ × request volume is a number a hiring manager will find credible and specific. If you can say "I cut mean context from 48K to 22K tokens per RFQ with no drop in extraction F1," that's the strongest sentence in the writeup.
- **Verbatim vs summary maps directly onto your domain.** Line items, prices, quantities, delivery dates, and customer-stated constraints stay verbatim with provenance back to the source PDF page. Buyer email threads, negotiation history, and prior-RFQ context get summarized. That's a one-line policy you can defend in an interview.
- **Long-running RFQ agents want externalized state.** A per-RFQ state record in Snowflake (extracted fields, open questions, decisions) that the agent reads and writes beats keeping the whole thread in the window — and gives you an audit trail, which matters for a procurement workflow.

### Drafting the "Context Budget" section of the RFQ writeup

**Suggested structure:**

1. **Why it exists** — one paragraph. Frame the window as a costed, degrading resource; cite context rot and lost-in-the-middle; state the target (e.g. "60K usable of a 128K window, validated by eval knee-point at ~70K").
2. **The budget table** — compartments, token caps, % share, and the enforcement policy when over cap. Make it a real table.
3. **How each compartment is enforced** — one line each, naming the mechanism (structure-aware chunking + rerank cap for retrieved; rolling compaction for history; field projection + truncation for tool outputs; Snowflake state record for scratchpad).
4. **What was measured** — before/after mean and p95 tokens per RFQ, cost per 1K RFQs, latency, and the quality metric that held flat (extraction F1 / answer accuracy / citation precision).
5. **Trade-offs and what you deliberately did not do** — e.g. no token-level compression on quantitative fields; no aggressive chunk-size reduction because it broke spec tables.

**Example content you can adapt:**

> **Context budget.** Each RFQ is processed by a multi-step extraction-and-quoting agent against a 128K-token window. Empirically, retrieval accuracy on our labeled RFQ set degrades past roughly 70K tokens of fill, so we budget to 60K per turn and enforce it in the assembly layer rather than relying on the model limit.
>
> | Compartment | Cap | Enforcement |
> |---|---|---|
> | System prompt + tool schemas | 4K | Fixed, reviewed on change |
> | Retrieved spec/catalog context | 28K | Hybrid dense+BM25 → cross-encoder rerank → top-12, max 2 chunks/source doc |
> | RFQ thread history | 10K | Rolling compaction into a structured `<session_state>` block at 80% of cap |
> | Tool outputs (Snowflake, pricing) | 8K | Column projection + 2K-per-result truncation with paginated re-fetch |
> | Per-RFQ working state | 4K | Persisted to Snowflake; only the current slice is loaded |
> | Output headroom | 6K | Never allocated |
>
> Chunking is document-structure-aware (heading/clause path retained, tables kept atomic) at 400–600 tokens with 15% overlap; each chunk carries an LLM-generated situating line at index time. Chunks are packed best-first/second-best-last to mitigate the lost-in-the-middle effect, deduplicated at cosine > 0.95, and labeled with source, page, and section for citation.
>
> Verbatim-retention policy: quantities, part numbers, prices, tolerances and customer-stated constraints are never summarized or token-compressed; narrative correspondence and superseded negotiation history are. Result: mean context per RFQ fell from ~48K to ~22K tokens (p95 61K → 34K) with extraction F1 flat at 0.9x, cutting inference cost per RFQ by ~55% and p95 latency by ~40%.

Replace the numbers with your real ones — but keep the shape: *target, table, enforcement, measured delta, explicit trade-off.* That's the version that reads as production engineering rather than a blog summary.

---

### Sources
- [Anthropic — Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Liu et al. — Lost in the Middle: How Language Models Use Long Contexts (TACL 2024)](https://arxiv.org/abs/2307.03172)
- [Anthropic — Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval)
- [Microsoft Research — LLMLingua Project](https://www.microsoft.com/en-us/research/project/llmlingua/)
