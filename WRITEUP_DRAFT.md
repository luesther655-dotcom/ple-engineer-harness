# Constraint-First Plan–Execute–Audit Harness for Physical-Engineering's Last Exam

**Repository:** `<TODO: https://github.com/<your-username>/ple-engineer-harness>`  
**Commit SHA (40-char):** `<TODO: output of git rev-parse HEAD after committing artifacts/>`  
**Declared Model:** `google-cloud/gemini-3.8-flash`  
**License:** Apache 2.0

---

## 1. Motivation & Design Philosophy

Physical-Engineering's Last Exam (PLE) evaluates autonomous agents on long-horizon, real-world tasks across structural, civil, electrical, and mechanical engineering. Under PLE's scoring function,

$$s = 0.4\,p + 0.6\,G\,O'$$

breaking even a **single hard safety, code, or feasibility constraint** sets $G = 0$ and caps the deliverable item at `0.4`. At the same time, Stage 2 ranking sits on the **performance–cost Pareto frontier**, penalizing bloated loops that repeatedly re-read large project folders or over-spend reasoning tokens on routine reconnaissance.

`ple-engineer-harness` addresses both axes directly with a compact, general-purpose **4-phase architecture**:
1. **Hard-constraint-first correctness** via an explicit Engineering Contract and an independent read-only adversarial audit (`VERIFIER`).
2. **Cost efficiency** via effort routing, prompt-cache preservation, middle-out observation pruning, and lazy MCP tool discovery.

---

## 2. System Architecture

```text
Task Prompt + /app Workspace + MCP Servers
                  │
                  ▼
   ┌─────────────────────────────┐
   │ Phase 1: PLANNER (read-only)│  PLANNER_EFFORT=medium (10% time budget)
   │ Maps files & MCP tools;     │  -> Structured Engineering Contract
   │ extracts deliverables,      │     (Hard constraints G=1, objectives O',
   │ constraints, & checks.      │      data plan, verification plan)
   └──────────────┬──────────────┘
                  ▼
   ┌─────────────────────────────┐
   │ Phase 2: WORKER (full tools)│  WORKER_EFFORT=high (65% time budget)
   │ Code-first calculations,    │  -> Deliverables in exact paths/formats
   │ exact units & citations,    │     + self-check on disk
   │ constraint tracking.        │
   └──────────────┬──────────────┘
                  ▼
   ┌─────────────────────────────┐
   │ Phase 3: VERIFIER (fresh,   │  VERIFIER_EFFORT=high (up to 2 rounds)
   │ read-only adversarial QA)   │  -> Re-opens deliverables from disk;
   │ Audits [HARD]/[OPT]/[FORMAT]│     emits PASS or targeted fix list
   └──────────────┬──────────────┘
                  │ (if defects remain & time permits -> FIX round)
                  ▼
   ┌─────────────────────────────┐
   │ Phase 4: Summary            │  -> Concise rubric-ready final_message
   └─────────────────────────────┘
```

### Key Technical Details
- **Zero-dependency protocol layer**: Built on the official `taskbridge.py` WebSocket serve protocol (v1) with `bash`, `read_file`, `write_file`, and exact `edit_file` tools.
- **Lazy MCP discovery**: For small catalogs (≤ 40 KB JSON), MCP tools are exposed directly as functions; for large world-environment catalogs (~500 KB), the harness exposes three compact meta-tools (`mcp_search_tools`, `mcp_describe_tool`, `mcp_call_tool`) to avoid inflating every turn's prompt.
- **Streaming & model-safety**: Preserves provider-specific tool-call metadata (including Gemini `extra_content` thought signatures), attaches explicit `cache_control: {"type": "ephemeral"}` breakpoints when run on Claude models, clamps `reasoning_effort` safely (never sending `max` to Gemini or forbidden sampling/budget params), discards partial turns on stream failures, and retries `429`/`5xx`/timeouts with exponential backoff.
- **Context compaction & deadline awareness**: Middle-out truncation trims older tool results while preserving the most recent 12 full results before `COMPACT_AT_TOKENS` (`120,000`). Remaining `limits.agent_timeout_sec` is tracked on every turn to trigger graceful wrap-up and preserve deliverables on cancellation.
- **Fair-play compliance**: Zero task-specific branching or hard-coded answers; no access to external hosts or provider-hosted tools; no API keys in the repository; all deliverables generated solely by the declared `google-cloud/*` model.

---

## 3. Dev-Set Evaluation (29 Public Tasks)

> `<TODO: Replace this section after running eval/run.py on the 29 public dev tasks and committing artifacts/.>`

| Metric | Value |
|---|---|
| Mean normalized score (29 dev tasks) | `<TODO>` |
| Total tokens (input / cached / output) | `<TODO>` |
| Mean cost per task (USD) | `<TODO>` |
| Median / P90 runtime per task | `<TODO>` |
| Tasks passing `VERIFIER` on round 1 | `<TODO>` |

### Score-vs-Cost Plot & Discipline Breakdown
- `<TODO: Insert score-vs-cost Pareto scatter plot comparing minimal baseline vs ple-engineer-harness.>`
- Structural (4 tasks): `<TODO>`
- Civil (8 tasks): `<TODO>`
- Electrical (8 tasks): `<TODO>`
- Mechanical (9 tasks): `<TODO>`

---

## 4. Failure Analysis & Key Lessons

`<TODO: Summarize the top 3-5 failure modes observed on the 29 dev tasks (e.g., unit conversion, spreadsheet formula errors, missed drawing annotation, context truncation, or MCP tool argument mismatch) and what changes improved score/cost.>`

---

## 5. Reproduction

```bash
git clone <your-repo-url> ple-engineer-harness
cd google-research-ple
uv run python -m kit check ../ple-engineer-harness
uv run python eval/run.py ../ple-engineer-harness
```
