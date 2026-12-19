# ple-engineer-harness

An open-source (Apache 2.0) **Constraint-First Plan–Execute–Audit** agent harness built for **Google - Agent Harness on Physical-Engineering's Last Exam (PLE)**.

## Architecture

Designed specifically for PLE's scoring function (`s = 0.4p + 0.6 · G · O'`) and the **performance–cost Pareto frontier**:

1. **Phase 1 — `PLANNER` (read-only, cost-aware effort)**: Maps the workspace, drawings, specs, spreadsheets, and MCP servers into a structured **Engineering Contract** covering exact deliverable paths/formats, hard constraints (`G=1`), optimization objectives (`O'`), and verification checks.
2. **Phase 2 — `WORKER` (full tools, high effort)**: Computes all numbers in Python/scripts (never by hand), maintains compliance with every hard constraint, and builds the requested deliverables.
3. **Phase 3 — `VERIFIER` (fresh read-only context, up to `MAX_FIX_ROUNDS`)**: Adversarially re-opens every deliverable from disk, checks formulas, units, safety margins, and formats, and outputs `PASS` or prioritized `[HARD]` / `[OPT]` / `[FORMAT]` defects for targeted fix rounds.
4. **Phase 4 — Summary**: Produces a concise, rubric-ready `final_message` citing deliverable paths, key metrics, and constraint pass/fail status.

### Key engineering features
- **Model-safe OpenAI-compatible client**: Works with any of the 11 Google-sponsored `google-cloud/<id>` models via `submission.yaml` (`MODEL_NAME`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`).
- **Prompt caching & cost control**: Explicit `cache_control: {"type": "ephemeral"}` breakpoints for Claude; automatic prefix caching for Gemini/OpenAI; dynamic reasoning effort (`PLANNER_EFFORT` vs `WORKER_EFFORT` / `VERIFIER_EFFORT`); never sends forbidden parameters (`temperature`, `top_p`, `thinkingBudget`, or provider-hosted search/code-exec tools).
- **Streaming & thought signatures**: Preserves non-standard tool-call fields (such as Gemini's `extra_content` thought signature), discards partial turns on dropped streams, and retries transient `429`/`5xx`/timeouts with exponential backoff.
- **Smart MCP discovery**: Exposes small MCP catalogs directly and switches to compact lazy meta-tools (`mcp_search_tools`, `mcp_describe_tool`, `mcp_call_tool`) when catalogs exceed `DIRECT_MCP_CHARS`.
- **Context compaction & deadline safety**: Middle-out observation pruning before `COMPACT_AT_TOKENS`, graceful wrap-up before the 6-hour limit, and full `Cancelled` handling.

## Quick start (Linux / WSL 2 with Docker & uv)

```bash
# 1. Start the official model proxy in google-research/ple
gcloud auth application-default login
export VERTEXAI_PROJECT=<your-gcp-project> MODEL_PROXY_KEY=$(openssl rand -hex 24)
./ple/kit/model_proxy/start.sh &
export MODEL_PROXY_URL=http://localhost:4000
export HF_TOKEN=<your-huggingface-read-token>

# 2. Validate, build, smoke-test, and MCP-test
cd ple
uv run python -m kit check ../ple-engineer-harness

# 3. Run all 29 public dev tasks and export artifacts/
uv run python eval/run.py ../ple-engineer-harness

# 4. Commit harness + artifacts and verify readiness
git -C ../ple-engineer-harness add -A
git -C ../ple-engineer-harness commit -m "PLE harness and dev artifacts"
uv run python -m kit check ../ple-engineer-harness
```

## Switching models

Edit `model_api` in `submission.yaml` (no code changes required). Example alternatives:
- `google-cloud/gemini-4-argon` (default — 1M context, strong cost/performance)
- `google-cloud/gemini-4-carbon` / `google-cloud/gemini-4-neon` / `google-cloud/gemini-3.8-flash`
- `google-cloud/claude-opus-5-5`
- `google-cloud/gpt-oss-120b` (lower `COMPACT_AT_TOKENS` to `"90000"`)

Always regenerate `artifacts/` with the exact `model_api` declared in `submission.yaml`.

## Local unit & protocol tests (no Docker required)

```bash
python -m unittest discover -s tests -v
```

## License

Apache 2.0. See [LICENSE](LICENSE).
