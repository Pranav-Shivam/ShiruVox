import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Layout } from "../components/Layout";
import { Card } from "../components/ui/Card";
import { Select } from "../components/ui/Select";
import {
  getEvalRun,
  listEvalRuns,
  METRIC_KEYS,
  type EvalRun,
  type EvalRunSummary,
  type MetricKey,
} from "../lib/evalApi";

const METRIC_LABELS: Record<MetricKey, string> = {
  faithfulness: "Faithfulness",
  context_precision: "Context precision",
  context_recall: "Context recall",
  answer_relevancy: "Answer relevancy",
};
// Theme tokens so charts follow light/dark.
const SERIES_COLORS = ["var(--color-accent)", "var(--color-info-fg)", "var(--color-success-fg)", "var(--color-danger-fg)"];
const TOOLTIP_STYLE = { background: "var(--color-surface)", border: "1px solid var(--color-border)" };
const TABS = ["Overview", "Compare", "History", "Drill-down"] as const;
type Tab = (typeof TABS)[number];

const fmt = (v: number | null | undefined) => (v == null ? "n/a" : v.toFixed(3));
const fmtDelta = (v: number | null) => (v == null ? "n/a" : `${v > 0 ? "+" : ""}${v.toFixed(3)}`);
const fmtDate = (iso: string) => new Date(iso).toLocaleString();
const byTime = (a: EvalRunSummary, b: EvalRunSummary) => Date.parse(a.created_at) - Date.parse(b.created_at);
const runLabel = (r: EvalRunSummary) => `${r.config.name} (${r.run_id})`;

function computeDelta(base: number | null, cand: number | null): number | null {
  return base == null || cand == null ? null : cand - base;
}

function Note({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "danger" }) {
  return tone === "danger" ? (
    <p role="alert" className="rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">
      {children}
    </p>
  ) : (
    <p className="text-sm text-fg-muted">{children}</p>
  );
}

function RunSelect({
  label,
  runs,
  value,
  onChange,
}: {
  label: string;
  runs: EvalRunSummary[];
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs text-fg-muted">
      {label}
      <Select value={value} onChange={(e) => onChange(e.target.value)}>
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id}>
            {runLabel(r)}
          </option>
        ))}
      </Select>
    </label>
  );
}

type SortKey = "created_at" | "name" | "latency" | MetricKey;

function Overview({ runs }: { runs: EvalRunSummary[] }) {
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "created_at", dir: "desc" });

  const rows = useMemo(() => {
    const value = (r: EvalRunSummary): number | string | null =>
      sort.key === "created_at"
        ? Date.parse(r.created_at)
        : sort.key === "name"
          ? r.config.name
          : sort.key === "latency"
            ? r.latency.p50_ms
            : r.metrics.aggregate[sort.key];
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...runs].sort((a, b) => {
      const [x, y] = [value(a), value(b)];
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1; // nulls always last
      return (typeof x === "string" ? x.localeCompare(y as string) : x - (y as number)) * sign;
    });
  }, [runs, sort]);

  const head = (key: SortKey, label: string) => (
    <th
      scope="col"
      aria-sort={sort.key === key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
      className="px-3 py-2 text-left font-medium"
    >
      <button
        type="button"
        className="hover:text-fg"
        onClick={() => setSort((s) => ({ key, dir: s.key === key && s.dir === "desc" ? "asc" : "desc" }))}
      >
        {label}
        {sort.key === key && <span aria-hidden="true">{sort.dir === "asc" ? " ▲" : " ▼"}</span>}
      </button>
    </th>
  );

  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Eval runs with aggregate metrics</caption>
        <thead className="border-b border-border text-fg-muted">
          <tr>
            {head("created_at", "Date")}
            {head("name", "Config")}
            <th scope="col" className="px-3 py-2 text-left font-medium">
              Judge
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Items
            </th>
            {METRIC_KEYS.map((k) => head(k, METRIC_LABELS[k]))}
            {head("latency", "p50 ms")}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.run_id} className="border-b border-border last:border-0">
              <td className="px-3 py-2 text-fg">{fmtDate(r.created_at)}</td>
              <td className="px-3 py-2 text-fg">{r.config.name}</td>
              <td className="px-3 py-2 text-fg-muted">{r.judge.model}</td>
              <td className="px-3 py-2 text-right text-fg-muted">{r.dataset.n_items}</td>
              {METRIC_KEYS.map((k) => (
                <td key={k} className="px-3 py-2 text-right tabular-nums text-fg">
                  {fmt(r.metrics.aggregate[k])}
                </td>
              ))}
              <td className="px-3 py-2 text-right tabular-nums text-fg-muted">{Math.round(r.latency.p50_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Compare({ runs }: { runs: EvalRunSummary[] }) {
  const [baseId, setBaseId] = useState(runs[1]?.run_id ?? runs[0].run_id);
  const [candId, setCandId] = useState(runs[0].run_id);
  const base = runs.find((r) => r.run_id === baseId) ?? runs[0];
  const cand = runs.find((r) => r.run_id === candId) ?? runs[0];

  const rows = METRIC_KEYS.map((k) => ({
    key: k,
    label: METRIC_LABELS[k],
    base: base.metrics.aggregate[k],
    cand: cand.metrics.aggregate[k],
    delta: computeDelta(base.metrics.aggregate[k], cand.metrics.aggregate[k]),
  }));
  // Null scores become undefined so Recharts draws no bar for them.
  const chartData = rows.map((r) => ({ metric: r.label, Baseline: r.base ?? undefined, Candidate: r.cand ?? undefined }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4">
        <RunSelect label="Baseline" runs={runs} value={baseId} onChange={setBaseId} />
        <RunSelect label="Candidate" runs={runs} value={candId} onChange={setCandId} />
      </div>
      <Card className="p-4" role="img" aria-label="Bar chart comparing baseline and candidate metrics">
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid stroke="var(--color-border)" vertical={false} />
              <XAxis dataKey="metric" stroke="var(--color-fg-muted)" fontSize={12} />
              <YAxis domain={[0, 1]} stroke="var(--color-fg-muted)" fontSize={12} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Legend />
              <Bar dataKey="Baseline" fill={SERIES_COLORS[1]} />
              <Bar dataKey="Candidate" fill={SERIES_COLORS[0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Metric deltas, candidate minus baseline</caption>
          <thead className="border-b border-border text-fg-muted">
            <tr>
              <th scope="col" className="px-3 py-2 text-left font-medium">
                Metric
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Baseline
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Candidate
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Delta
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-b border-border last:border-0">
                <th scope="row" className="px-3 py-2 text-left font-normal text-fg">
                  {r.label}
                </th>
                <td className="px-3 py-2 text-right tabular-nums text-fg">{fmt(r.base)}</td>
                <td className="px-3 py-2 text-right tabular-nums text-fg">{fmt(r.cand)}</td>
                <td
                  data-testid={`delta-${r.key}`}
                  className={`px-3 py-2 text-right tabular-nums ${
                    r.delta == null || r.delta === 0 ? "text-fg-muted" : r.delta > 0 ? "text-success-fg" : "text-danger-fg"
                  }`}
                >
                  {fmtDelta(r.delta)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function History({ runs }: { runs: EvalRunSummary[] }) {
  const data = useMemo(
    () =>
      [...runs].sort(byTime).map((r) => ({
        date: new Date(r.created_at).toLocaleDateString(),
        ...Object.fromEntries(METRIC_KEYS.map((k) => [k, r.metrics.aggregate[k] ?? undefined])),
      })),
    [runs],
  );
  return (
    <Card className="p-4" role="img" aria-label="Line chart of each metric across runs over time">
      <div className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data}>
            <CartesianGrid stroke="var(--color-border)" />
            <XAxis dataKey="date" stroke="var(--color-fg-muted)" fontSize={12} />
            <YAxis domain={[0, 1]} stroke="var(--color-fg-muted)" fontSize={12} />
            <Tooltip contentStyle={TOOLTIP_STYLE} />
            <Legend />
            {METRIC_KEYS.map((k, i) => (
              <Line key={k} type="monotone" dataKey={k} name={METRIC_LABELS[k]} stroke={SERIES_COLORS[i]} connectNulls dot />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

const DRILL_LIMIT = 25;

// Lowest score first; samples with a null score for the metric are excluded and counted.
function worstSamples(run: EvalRun, metric: MetricKey, surface: string, difficulty: string) {
  const filtered = run.samples.filter(
    (s) => (!surface || s.surface === surface) && (!difficulty || s.difficulty === difficulty),
  );
  const scored = filtered.filter((s) => s.scores[metric] != null);
  scored.sort((a, b) => (a.scores[metric] as number) - (b.scores[metric] as number));
  return { scored, unscored: filtered.length - scored.length };
}

function DrillDown({ runs }: { runs: EvalRunSummary[] }) {
  const [runId, setRunId] = useState(runs[0].run_id);
  const [metric, setMetric] = useState<MetricKey>("faithfulness");
  const [surface, setSurface] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [state, setState] = useState<{ id: string; run?: EvalRun; error?: string } | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getEvalRun(runId).then(
      (run) => !cancelled && setState({ id: runId, run }),
      (err) => !cancelled && setState({ id: runId, error: err instanceof Error ? err.message : "Failed to load run." }),
    );
    return () => {
      cancelled = true;
    };
  }, [runId]);

  const current = state?.id === runId ? state : null;
  const run = current?.run;
  const surfaces = useMemo(() => [...new Set(run?.samples.map((s) => s.surface))], [run]);
  const difficulties = useMemo(() => [...new Set(run?.samples.map((s) => s.difficulty))], [run]);
  const { scored, unscored } = useMemo(
    () => (run ? worstSamples(run, metric, surface, difficulty) : { scored: [], unscored: 0 }),
    [run, metric, surface, difficulty],
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4">
        <RunSelect
          label="Run"
          runs={runs}
          value={runId}
          onChange={(id) => {
            setRunId(id);
            setSurface("");
            setDifficulty("");
            setOpen(null);
          }}
        />
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          Metric
          <Select value={metric} onChange={(e) => setMetric(e.target.value as MetricKey)}>
            {METRIC_KEYS.map((k) => (
              <option key={k} value={k}>
                {METRIC_LABELS[k]}
              </option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          Surface
          <Select value={surface} onChange={(e) => setSurface(e.target.value)}>
            <option value="">All</option>
            {surfaces.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          Difficulty
          <Select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="">All</option>
            {difficulties.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </Select>
        </label>
      </div>

      {!current && <Note>Loading run...</Note>}
      {current?.error && <Note tone="danger">{current.error}</Note>}
      {run && (
        <>
          <Note>
            Worst {Math.min(scored.length, DRILL_LIMIT)} of {scored.length} samples by {METRIC_LABELS[metric].toLowerCase()}
            {unscored > 0 && ` (${unscored} without a score excluded)`}.
          </Note>
          {scored.length === 0 && <Note>No scored samples match these filters.</Note>}
          <ol className="space-y-2">
            {scored.slice(0, DRILL_LIMIT).map((s) => {
              const isOpen = open === s.id;
              return (
                <li key={s.id}>
                  <Card>
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      aria-controls={`sample-${s.id}`}
                      onClick={() => setOpen(isOpen ? null : s.id)}
                      className="flex w-full items-start justify-between gap-4 px-4 py-3 text-left"
                    >
                      <span className="text-sm text-fg">{s.question}</span>
                      <span className="flex-shrink-0 text-right text-xs text-fg-muted">
                        <span className="block tabular-nums text-fg">{fmt(s.scores[metric])}</span>
                        {s.surface} · {s.difficulty}
                      </span>
                    </button>
                    {isOpen && (
                      <div id={`sample-${s.id}`} className="space-y-3 border-t border-border px-4 py-3 text-sm">
                        <section>
                          <h3 className="text-xs font-medium text-fg-muted">Answer</h3>
                          <p className="whitespace-pre-wrap text-fg">{s.answer}</p>
                        </section>
                        <section>
                          <h3 className="text-xs font-medium text-fg-muted">Ground truth</h3>
                          <p className="whitespace-pre-wrap text-fg">{s.ground_truth}</p>
                        </section>
                        <section>
                          <h3 className="text-xs font-medium text-fg-muted">Contexts ({s.contexts.length})</h3>
                          <ol className="list-decimal space-y-1 pl-5 text-fg-muted">
                            {s.contexts.map((c, i) => (
                              <li key={i} className="whitespace-pre-wrap">
                                {c}
                              </li>
                            ))}
                          </ol>
                        </section>
                        <p className="text-xs text-fg-muted">
                          {METRIC_KEYS.map((k) => `${METRIC_LABELS[k]}: ${fmt(s.scores[k])}`).join(" · ")}
                        </p>
                      </div>
                    )}
                  </Card>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </div>
  );
}

export function Eval() {
  const [tab, setTab] = useState<Tab>("Overview");
  const [runs, setRuns] = useState<EvalRunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listEvalRuns().then(
      (list) => !cancelled && setRuns([...list].sort((a, b) => byTime(b, a))),
      (err) => !cancelled && setError(err instanceof Error ? err.message : "Failed to load eval runs."),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <Layout>
      <div className="mx-auto max-w-6xl p-8">
        <h1 className="text-2xl font-semibold text-fg">RAG Eval</h1>
        <p className="mt-1 text-sm text-fg-muted">
          Retrieval and answer quality across eval runs. Scores range 0 to 1, higher is better.
        </p>

        <div role="tablist" aria-label="Eval views" className="mt-4 flex gap-1 border-b border-border">
          {TABS.map((t) => (
            <button
              key={t}
              type="button"
              role="tab"
              id={`tab-${t}`}
              aria-selected={tab === t}
              aria-controls="eval-panel"
              onClick={() => setTab(t)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition ${
                tab === t ? "border-accent text-fg" : "border-transparent text-fg-muted hover:text-fg"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        <div role="tabpanel" id="eval-panel" aria-labelledby={`tab-${tab}`} className="mt-6">
          {error && <Note tone="danger">{error}</Note>}
          {!error && !runs && <Note>Loading eval runs...</Note>}
          {runs && runs.length === 0 && <Note>No eval runs yet. Run the eval harness to produce one.</Note>}
          {runs && runs.length > 0 && (
            <>
              {tab === "Overview" && <Overview runs={runs} />}
              {tab === "Compare" && <Compare runs={runs} />}
              {tab === "History" && <History runs={runs} />}
              {tab === "Drill-down" && <DrillDown runs={runs} />}
            </>
          )}
        </div>
      </div>
    </Layout>
  );
}
