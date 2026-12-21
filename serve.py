# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""PLE Engineer Harness: Constraint-First Plan-Execute-Audit Agent Server.

Designed for Physical-Engineering's Last Exam (PLE) on the performance-cost
Pareto frontier. Runs a 4-phase engineering workflow over the PLE WebSocket
serve protocol (v1) using any Google-sponsored OpenAI-compatible model:

  1. PLANNER  (read-only, cost-aware effort): Indexes the workspace, files, and
     MCP servers; extracts deliverables, hard constraints (G=1), and objectives.
  2. WORKER   (full tools, high effort): Computes everything in code, tracks a
     constraint register, and builds deliverables in exact requested formats.
  3. VERIFIER (fresh read-only context, up to MAX_FIX_ROUNDS): Adversarially
     re-opens deliverables from disk, verifies hard constraints, units, signs,
     and formulas, returning prioritized [HARD]/[OPT]/[FORMAT] gaps or PASS.
  4. SUMMARY  (final_message): Concise, rubric-ready deliverable summary.

Key engineering features:
  - Explicit Claude prompt caching breakpoints (skipped for Gemini/OpenAI).
  - Model-safe reasoning_effort clamping (never sends "max" to Gemini, never
    sends forbidden sampling/budget parameters or provider-hosted tools).
  - Streaming completions with extra_content preservation (Gemini thought
    signatures), partial-turn discard, and exponential backoff retries.
  - Smart MCP integration: direct tool exposure for small catalogs, lazy
    search/describe/call meta-tools for large world-environment catalogs.
  - Middle-out tool output pruning & context compaction to control token cost.
  - Time-budgeted graceful wrap-up and full cancellation safety.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
from typing import Any

import openai
import taskbridge

# ---------------------------------------------------------------------------
# Configuration (all non-secret settings come from submission.yaml `env:`)
# ---------------------------------------------------------------------------

MODEL = os.environ.get("MODEL_NAME", "")
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
IS_CLAUDE = "claude" in MODEL.lower()
SUPPORTS_MAX = any(m in MODEL.lower() for m in MAX_EFFORT_MODELS)

DEFAULT_HIGH = "max" if SUPPORTS_MAX else "high"
PLANNER_EFFORT = os.environ.get("PLANNER_EFFORT") or (
    "high" if IS_CLAUDE else "medium"
)
WORKER_EFFORT = os.environ.get("WORKER_EFFORT") or DEFAULT_HIGH
VERIFIER_EFFORT = os.environ.get("VERIFIER_EFFORT") or DEFAULT_HIGH

MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
MODEL_TIMEOUT_SEC = float(os.environ.get("MODEL_TIMEOUT_SEC", "600"))
USE_STREAM = os.environ.get("USE_STREAM", "false").lower() in ("1", "true", "yes")
COMPACT_AT_TOKENS = int(os.environ.get("COMPACT_AT_TOKENS", "120000"))
MAX_REQUEST_BYTES = int(os.environ.get("MAX_REQUEST_BYTES", "0"))
KEEP_RECENT_RESULTS = int(os.environ.get("KEEP_RECENT_RESULTS", "12"))
DIRECT_MCP_CHARS = int(os.environ.get("DIRECT_MCP_CHARS", "40000"))
MAX_TOOLS = 128
RESULT_CHARS = int(os.environ.get("RESULT_CHARS", "24000"))
UNREAD_KEEP = 800
CUT_KEEP = 1_000
MAX_FIX_ROUNDS = int(os.environ.get("MAX_FIX_ROUNDS", "2"))
MAX_NUDGES = 3

PLAN_SHARE = 0.10
CHECK_SHARE = 0.25
MIN_STEP_SEC = 120
WRAP_UP_SEC = 240
RETRY_WAITS = (5, 15, 30, 60, 120)
RATE_LIMIT_BASE_SEC = 10.0
RATE_LIMIT_MAX_SEC = 180.0
RATE_LIMIT_RESERVE_SEC = 300.0
MAX_TRANSIENT_RETRIES = 12
RATE_LIMIT_RE = re.compile(r"\b429\b|resource[_\s-]?exhausted|rate[_\s-]?limit|too many requests", re.I)

CACHE_MARKER = {"type": "ephemeral"}

CONTEXT_FULL = re.compile(
    r"context.?(length|window|size|limit)|maximum context|too many"
    r" tokens|prompt is too long|maximum prompt length"
    r"|(input|prompt|request|messages?)\b[^.]{0,40}(too long|exceed)"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
UNSUPPORTED_PARAM = re.compile(
    r"unsupported|unrecogni[sz]ed|unknown|not supported|does not support"
    r"|not (allowed|permitted)|extra (inputs|fields)|unexpected",
    re.I,
)

# Extra fields preserved on streamed tool calls (e.g., Gemini thought signature).
CALL_FIELDS = {"index", "id", "type", "function"}
FUNCTION_FIELDS = {"name", "arguments"}


def clamp_effort(effort: str | None) -> str | None:
    """Clamps reasoning_effort so unsupported values are never sent."""
    if not effort:
        return None
    val = effort.strip().lower()
    if val == "max" and not SUPPORTS_MAX:
        return "high"
    return val


def create_client() -> openai.AsyncOpenAI:
    """Creates an OpenAI-compatible async client from gateway env vars."""
    base_url = os.environ.get("OPENAI_BASE_URL") or os.environ.get(
        "MODEL_BASE_URL"
    )
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get(
        "MODEL_API_KEY", "not-set"
    )
    return openai.AsyncOpenAI(
        base_url=base_url,
        api_key=api_key,
        max_retries=0,
        timeout=MODEL_TIMEOUT_SEC,
    )


# ---------------------------------------------------------------------------
# System prompts (general physical engineering discipline — no task hardcoding)
# ---------------------------------------------------------------------------

PLANNER_PROMPT = """You are a senior principal engineer planning a physical-engineering task inside an isolated Linux container (no internet access). Bash starts in `{workdir}`.

Your job is READ-ONLY reconnaissance: inspect the workspace, data files, drawings/specs/spreadsheets, installed Python packages, and any listed MCP tools. Do NOT create or modify any files.

Produce a concise, structured **Engineering Contract** covering:
1. **Deliverables**: Exact file path, format (prefer `.md`, `.txt`, `.csv`, `.json`, `.xlsx`, `.docx`, `.pdf`, `.ifc`, or what the prompt specifies), and required contents/sections.
2. **Hard Constraints (Safety / Code / Feasibility)**: Every mandatory requirement. Breaking even ONE hard constraint caps the score at 0.4 (`G=0`). List each with its exact value, unit, and source document.
3. **Optimization Objectives**: What should be minimized/maximized (cost, weight, loss, clashes, margin) once all hard constraints pass.
4. **Data & Tool Plan**: Which files/MCP tools to read, which Python libraries/scripts to run for exact calculations (never hand-calculate).
5. **Verification Plan**: Programmatic checks to run on every deliverable before finishing."""

WORKER_PROMPT = """You are an expert physical engineer executing a real-world engineering deliverable inside an isolated Linux container (no internet access). Bash starts in `{workdir}`.

Follow these strict engineering principles:
1. **Hard Constraints First**: PLE scoring penalizes any single violated hard constraint (`G=0` caps score at 0.4). Satisfy every code, safety, geometry, and feasibility constraint BEFORE optimizing cost/objective.
2. **Code-Driven Precision**: Always compute numbers, load paths, hydraulics, circuits, costs, and geometry checks in Python/scripts—never by hand. Cross-check units, sign conventions, and rounding.
3. **Write Early, Modular Scripts**: Keep individual tool calls compact (<200 lines each) by splitting code into small modular scripts (e.g. `model.py`, `solve.py`, `export.py`). Save a valid first-pass package of ALL requested deliverables to their exact output paths as soon as the baseline calculation works, then verify and optimize them in place. Do not keep all calculations in memory until the very end.
4. **Verify Source Documents**: Use the Engineering Contract as a guide, but verify every number directly against the project files and MCP tools; update the contract if source files say otherwise.
5. **Exact Deliverable Paths & Formats**: Write each deliverable exactly where the task specifies. Use clean, auditable formats (`.md`, `.csv`, `.json`, `.xlsx`, `.docx`, `.pdf`, `.ifc`, `.zip` as asked) with no formula errors (`#REF!`, `#DIV/0!`, `#VALUE!`).
6. **Self-Check Before Finishing**: Re-open every deliverable from disk and verify it matches the task prompt.
7. **Final Message**: When done, reply WITHOUT calling a tool: list every deliverable path, key calculated results, constraint pass/fail status, and design basis.

Never attempt external network calls or read files outside the task workspace."""

VERIFIER_PROMPT = """You are an independent peer-review engineer conducting an adversarial QA audit inside an isolated Linux container (no internet access). Bash starts in `{workdir}`.

You are READ-ONLY: do NOT create or modify any files. Open and inspect EVERY deliverable from disk and run read-only verification scripts (e.g., check file existence/sizes, re-run calculations, inspect spreadsheets/PDFs/IFC/Memos, check units and bounds).

Audit strictly in this order:
1. **[HARD]** Hard constraints, safety factors, code compliance, required deliverable paths & formats, missing files, corrupted outputs, spreadsheet errors.
2. **[OPT]** Objective optimality (cost, sizing, margin) and whether an unoptimized baseline can be clearly improved without risking any hard constraint.
3. **[FORMAT]** Clarity, traceability, complete citations to source drawings/specs, and accuracy of the worker's summary.

If every deliverable exists, is valid, and satisfies every hard constraint with no material defects, reply with exactly:
PASS
(followed by a 2-3 sentence verification summary).

Otherwise, reply with a prioritized, actionable list of concrete defects tagged `[HARD]`, `[OPT]`, or `[FORMAT]`, specifying the exact file, discrepancy, and how to fix it."""


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

def _fn_tool(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


READ_ONLY_TOOLS = [
    _fn_tool(
        "bash",
        "Run a read-only bash command in the task container (max 600s, default 120s). Returns exit code and stdout/stderr.",
        {
            "command": {"type": "string", "description": "Shell command to run."},
            "timeout_sec": {"type": "integer", "description": "Optional timeout in seconds (1-600)."},
        },
        ["command"],
    ),
    _fn_tool(
        "read_file",
        "Read a UTF-8 text file from the task container (up to 10 MB).",
        {"path": {"type": "string", "description": "Absolute or workdir-relative file path."}},
        ["path"],
    ),
]

WORKER_TOOLS = READ_ONLY_TOOLS + [
    _fn_tool(
        "write_file",
        "Create or overwrite a text file in the task container. Parent directories are created automatically.",
        {
            "path": {"type": "string", "description": "Destination file path."},
            "content": {"type": "string", "description": "Full text content to write."},
        },
        ["path", "content"],
    ),
    _fn_tool(
        "edit_file",
        "Replace an exact unique string inside an existing text file in the task container.",
        {
            "path": {"type": "string", "description": "Path to existing file."},
            "old_string": {"type": "string", "description": "Exact substring to replace."},
            "new_string": {"type": "string", "description": "Replacement text."},
        },
        ["path", "old_string", "new_string"],
    ),
]

MCP_META_TOOLS = [
    _fn_tool(
        "mcp_search_tools",
        "Search available task MCP tools by keyword (case-insensitive) across server name, tool name, and description.",
        {
            "query": {"type": "string", "description": "Keyword to search (empty string lists up to limit)."},
            "limit": {"type": "integer", "description": "Max results to return (default 25)."},
        },
        ["query"],
    ),
    _fn_tool(
        "mcp_describe_tool",
        "Return the full JSON input schema for a specific task MCP tool.",
        {
            "server": {"type": "string", "description": "MCP server name."},
            "tool": {"type": "string", "description": "Exact tool name on that server."},
        },
        ["server", "tool"],
    ),
    _fn_tool(
        "mcp_call_tool",
        "Invoke a task MCP tool with a JSON object of arguments.",
        {
            "server": {"type": "string", "description": "MCP server name."},
            "tool": {"type": "string", "description": "Exact tool name."},
            "arguments": {"type": "object", "description": "JSON arguments matching the tool schema."},
        },
        ["server", "tool", "arguments"],
    ),
]


# ---------------------------------------------------------------------------
# Helpers: clipping, prompt caching, token estimation, context compaction
# ---------------------------------------------------------------------------

def clip(text: str, limit: int = RESULT_CHARS) -> str:
    """Middle-truncates long text so both header/head and error tail remain visible."""
    if len(text) <= limit:
        return text
    head = limit // 2
    tail = limit - head
    omitted = len(text) - limit
    return f"{text[:head]}\n\n... [{omitted} chars omitted] ...\n\n{text[-tail:]}"


def estimate_tokens(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> int:
    """Conservative ~3.5 chars/token heuristic for compaction triggering."""
    chars = len(json.dumps(messages, ensure_ascii=False))
    if tools:
        chars += len(json.dumps(tools, ensure_ascii=False))
    return chars // 3


def mark_cache_breakpoints(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Adds Anthropic cache_control breakpoints for Claude models only."""
    if not IS_CLAUDE or not messages:
        return messages
    out = list(messages)
    for idx in {0, len(out) - 1}:
        msg = out[idx]
        content = msg.get("content")
        if isinstance(content, str) and content:
            out[idx] = {
                **msg,
                "content": [
                    {
                        "type": "text",
                        "text": content,
                        "cache_control": CACHE_MARKER,
                    }
                ],
            }
    return out


def prune_old_tool_outputs(
    messages: list[dict[str, Any]],
    keep_recent: int = KEEP_RECENT_RESULTS,
    keep_chars: int = UNREAD_KEEP,
) -> int:
    """Trims old tool-result messages in place while preserving recent ones."""
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    if len(tool_indices) <= keep_recent:
        return 0
    to_prune = tool_indices[: len(tool_indices) - keep_recent]
    saved = 0
    for idx in to_prune:
        content = messages[idx].get("content")
        if isinstance(content, str) and len(content) > keep_chars + 100:
            new_content = clip(content, keep_chars)
            saved += len(content) - len(new_content)
            messages[idx] = {**messages[idx], "content": new_content}
    return saved


def compact_if_needed(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    force: bool = False,
) -> bool:
    """Compacts old tool outputs and, if MAX_REQUEST_BYTES is set, enforces a byte cap."""
    est = estimate_tokens(messages, tools)
    changed = False
    if force or est >= COMPACT_AT_TOKENS:
        saved = prune_old_tool_outputs(
            messages,
            keep_recent=4 if force else KEEP_RECENT_RESULTS,
            keep_chars=CUT_KEEP if force else UNREAD_KEEP,
        )
        if saved == 0 and force:
            prune_old_tool_outputs(messages, keep_recent=1, keep_chars=400)
        changed = True

    if MAX_REQUEST_BYTES > 0:
        if enforce_max_request_bytes(messages, tools, MAX_REQUEST_BYTES):
            changed = True
    return changed


def _payload_bytes(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> int:
    return len(json.dumps({"messages": messages, "tools": tools or []}, ensure_ascii=False).encode("utf-8"))


def enforce_max_request_bytes(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    max_bytes: int,
) -> bool:
    """Progressively trims old tool results, then drops oldest complete turns to fit max_bytes."""
    if _payload_bytes(messages, tools) <= max_bytes:
        return False

    # Pass 1: tighten old tool outputs progressively.
    for keep_recent, keep_chars in ((4, 800), (2, 400), (1, 250)):
        prune_old_tool_outputs(messages, keep_recent=keep_recent, keep_chars=keep_chars)
        if _payload_bytes(messages, tools) <= max_bytes:
            return True

    # Pass 2: drop oldest complete assistant+tool turn groups after system+initial user.
    while _payload_bytes(messages, tools) > max_bytes and len(messages) > 4:
        # Keep index 0 (system) and 1 (initial user task/contract).
        idx = 2
        msg = messages[idx]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            end = idx + 1
            while end < len(messages) and messages[end].get("role") == "tool":
                end += 1
            if end < len(messages):
                del messages[idx:end]
                continue
        if len(messages) > 3:
            del messages[idx]
        else:
            break

    # Pass 3: truncate very large initial user text if still over budget.
    if _payload_bytes(messages, tools) > max_bytes and len(messages) > 1:
        c = messages[1].get("content")
        if isinstance(c, str) and len(c) > 2000:
            messages[1] = {**messages[1], "content": clip(c, 2000)}
    return True


# ---------------------------------------------------------------------------
# MCP catalog manager (direct vs lazy meta-tools)
# ---------------------------------------------------------------------------

class MCPRegistry:
    """Discovers task MCP servers and exposes tools either directly or lazily."""

    def __init__(self, session: taskbridge.Session) -> None:
        self.session = session
        self.clients: dict[str, taskbridge.MCPClient] = {}
        self.catalog: list[dict[str, Any]] = []
        self.direct_map: dict[str, tuple[str, str]] = {}
        self.direct_tools: list[dict[str, Any]] = []
        self.use_meta: bool = False

    async def initialize(self) -> None:
        if not self.session.mcp_servers:
            return
        for srv in self.session.mcp_servers:
            name = srv.get("name", "mcp")
            url = srv.get("url", "")
            if not url:
                continue
            client = taskbridge.MCPClient(self.session, url)
            try:
                await client.initialize()
                tools = await client.list_tools()
                self.clients[name] = client
                for t in tools:
                    self.catalog.append({"server": name, **t})
                await self.session.log(f"MCP '{name}': discovered {len(tools)} tools")
            except Exception as exc:
                await self.session.log(f"MCP '{name}' init failed: {exc}")

        if not self.catalog:
            return

        total_chars = len(json.dumps(self.catalog, ensure_ascii=False))
        max_direct = MAX_TOOLS - len(WORKER_TOOLS)
        if total_chars <= DIRECT_MCP_CHARS and len(self.catalog) <= max_direct:
            used_names: set[str] = {t["function"]["name"] for t in WORKER_TOOLS}
            for item in self.catalog:
                srv = item["server"]
                tname = item.get("name", "tool")
                safe = re.sub(r"[^a-zA-Z0-9_-]", "_", f"mcp_{srv}_{tname}")[:64]
                if safe in used_names:
                    safe = f"{safe[:58]}_{len(used_names)}"
                used_names.add(safe)
                self.direct_map[safe] = (srv, tname)
                schema = item.get("inputSchema") or {"type": "object", "properties": {}}
                self.direct_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": safe,
                            "description": (item.get("description") or f"{srv}.{tname}")[:1024],
                            "parameters": schema,
                        },
                    }
                )
            self.use_meta = False
        else:
            self.use_meta = True

    def tool_specs(self) -> list[dict[str, Any]]:
        if not self.catalog:
            return []
        return MCP_META_TOOLS if self.use_meta else self.direct_tools

    def summary_text(self) -> str:
        if not self.catalog:
            return ""
        servers = sorted(self.clients.keys())
        if self.use_meta:
            return (
                f"\n\nAvailable MCP servers ({', '.join(servers)}, {len(self.catalog)} tools total). "
                "Use `mcp_search_tools`, `mcp_describe_tool`, and `mcp_call_tool` to discover and call them."
            )
        return (
            f"\n\nAvailable MCP servers ({', '.join(servers)}, {len(self.catalog)} tools exposed directly)."
        )

    async def execute_meta_or_direct(self, name: str, args: dict[str, Any]) -> str | None:
        if name in self.direct_map:
            srv, tname = self.direct_map[name]
            return await self._call(srv, tname, args)
        if name == "mcp_search_tools":
            q = (args.get("query") or "").lower()
            limit = int(args.get("limit") or 25)
            matches = []
            for item in self.catalog:
                hay = f"{item['server']} {item.get('name', '')} {item.get('description', '')}".lower()
                if not q or q in hay:
                    matches.append(
                        {
                            "server": item["server"],
                            "name": item.get("name"),
                            "description": (item.get("description") or "")[:240],
                        }
                    )
                if len(matches) >= limit:
                    break
            return json.dumps({"total_matches": len(matches), "tools": matches}, ensure_ascii=False)
        if name == "mcp_describe_tool":
            srv, tname = args.get("server", ""), args.get("tool", "")
            for item in self.catalog:
                if item["server"] == srv and item.get("name") == tname:
                    return json.dumps(item, ensure_ascii=False)
            return f"Tool not found: {srv}/{tname}"
        if name == "mcp_call_tool":
            return await self._call(
                args.get("server", ""),
                args.get("tool", ""),
                args.get("arguments") or {},
            )
        return None

    async def _call(self, server: str, tool_name: str, arguments: dict[str, Any]) -> str:
        client = self.clients.get(server)
        if not client:
            return f"Unknown MCP server: {server}. Available: {sorted(self.clients)}"
        try:
            res = await client.call_tool(tool_name, arguments)
            return json.dumps(res, ensure_ascii=False) if not isinstance(res, str) else res
        except Exception as exc:
            return f"MCP error ({server}/{tool_name}): {exc}"


# ---------------------------------------------------------------------------
# Tool execution inside the task container
# ---------------------------------------------------------------------------

async def execute_tool(
    session: taskbridge.Session,
    mcp: MCPRegistry,
    name: str,
    raw_args: str,
    read_only: bool = False,
) -> str:
    try:
        args = json.loads(raw_args) if raw_args else {}
        if not isinstance(args, dict):
            return "ERROR: tool arguments must be a JSON object."
    except json.JSONDecodeError as exc:
        return f"ERROR: invalid JSON arguments: {exc}"

    try:
        if name == "bash":
            cmd = str(args.get("command", ""))
            if not cmd:
                return "ERROR: command is required."
            timeout = min(max(int(args.get("timeout_sec") or 120), 1), 600)
            res = await session.exec(cmd, timeout_sec=timeout)
            status = f"[exit_code={res['exit_code']}"
            if res.get("timed_out"):
                status += " TIMED_OUT"
            if res.get("truncated"):
                status += " TRUNCATED"
            status += "]"
            return clip(f"{status}\n{res.get('output', '')}")

        if name == "read_file":
            path = str(args.get("path", ""))
            if not path:
                return "ERROR: path is required."
            data = await session.read_file(path)
            return clip(data.decode("utf-8", errors="replace"))

        if name == "write_file":
            if read_only:
                return "ERROR: write_file is disabled in read-only mode."
            path = str(args.get("path", ""))
            content = str(args.get("content", ""))
            if not path:
                return "ERROR: path is required."
            size = await session.write_file(path, content)
            return f"OK: wrote {size} bytes to {path}"

        if name == "edit_file":
            if read_only:
                return "ERROR: edit_file is disabled in read-only mode."
            path = str(args.get("path", ""))
            old = str(args.get("old_string", ""))
            new = str(args.get("new_string", ""))
            if not path or not old:
                return "ERROR: path and old_string are required."
            raw = await session.read_file(path)
            text = raw.decode("utf-8", errors="replace")
            count = text.count(old)
            if count == 0:
                return f"ERROR: old_string not found in {path}"
            if count > 1:
                return f"ERROR: old_string matched {count} times in {path}; provide more context."
            updated = text.replace(old, new, 1)
            size = await session.write_file(path, updated)
            return f"OK: edited {path} ({size} bytes)"

        mcp_res = await mcp.execute_meta_or_direct(name, args)
        if mcp_res is not None:
            return clip(mcp_res)

        return f"ERROR: unknown tool '{name}'"
    except taskbridge.Cancelled:
        raise
    except taskbridge.TaskError as exc:
        return f"ERROR: {exc}"
    except Exception as exc:
        return f"ERROR: unexpected tool failure: {exc}"


def is_rate_limit_error(exc: BaseException) -> bool:
    """Returns True when an exception indicates HTTP 429 / quota exhaustion."""
    if getattr(exc, "status_code", None) == 429:
        return True
    return bool(RATE_LIMIT_RE.search(str(exc)))


def compute_retry_wait(attempt: int, rate_limited: bool, jitter: bool = True) -> float:
    """Computes exponential backoff with optional jitter for retries."""
    if rate_limited:
        base = min(RATE_LIMIT_BASE_SEC * (1.8 ** min(attempt, 8)), RATE_LIMIT_MAX_SEC)
    else:
        idx = min(attempt, len(RETRY_WAITS) - 1)
        base = float(RETRY_WAITS[idx])
    if jitter:
        return round(base * random.uniform(0.8, 1.2), 1)
    return base


# ---------------------------------------------------------------------------
# Streaming model call with retry, partial-turn discard, and extra_content
# ---------------------------------------------------------------------------

async def call_model(
    client: openai.AsyncOpenAI,
    session: taskbridge.Session,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    effort: str | None,
) -> dict[str, Any]:
    """Calls the model with streaming, retries, and thought-signature preservation."""
    use_effort = clamp_effort(effort)
    send_effort = use_effort is not None
    send_stream_opts = True
    transient_attempts = 0
    rate_limit_attempts = 0

    while True:
        compact_if_needed(messages, tools)
        kwargs: dict[str, Any] = {
            "model": MODEL,
            "messages": mark_cache_breakpoints(messages),
            "max_tokens": MAX_OUTPUT_TOKENS,
            "stream": USE_STREAM,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if send_effort and use_effort:
            kwargs["reasoning_effort"] = use_effort
        if USE_STREAM and send_stream_opts:
            kwargs["stream_options"] = {"include_usage": True}

        try:
            if not USE_STREAM:
                resp = await client.chat.completions.create(**kwargs)
                if getattr(resp, "usage", None):
                    u = resp.usage
                    cached = 0
                    details = getattr(u, "prompt_tokens_details", None)
                    if details is not None:
                        cached = getattr(details, "cached_tokens", 0) or 0
                    await session.usage(
                        MODEL,
                        int(getattr(u, "prompt_tokens", 0) or 0),
                        int(getattr(u, "completion_tokens", 0) or 0),
                        int(cached),
                    )
                choice = resp.choices[0]
                m = choice.message
                msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": m.content or "",
                }
                if getattr(m, "tool_calls", None):
                    out_tcs = []
                    for tc in m.tool_calls:
                        entry = {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        raw_tc = tc.model_dump(exclude_none=True) if hasattr(tc, "model_dump") else {}
                        for k, v in raw_tc.items():
                            if k not in CALL_FIELDS:
                                entry[k] = v
                        out_tcs.append(entry)
                    msg["tool_calls"] = out_tcs
                return msg

            stream = await client.chat.completions.create(**kwargs)
            content_parts: list[str] = []
            tool_calls_acc: dict[int, dict[str, Any]] = {}
            finish_reason: str | None = None
            usage_info: dict[str, int] | None = None

            async for chunk in stream:
                if getattr(chunk, "usage", None):
                    u = chunk.usage
                    cached = 0
                    details = getattr(u, "prompt_tokens_details", None)
                    if details is not None:
                        cached = getattr(details, "cached_tokens", 0) or 0
                    usage_info = {
                        "input_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
                        "output_tokens": int(getattr(u, "completion_tokens", 0) or 0),
                        "cache_read_tokens": int(cached),
                    }
                if not getattr(chunk, "choices", None):
                    continue
                choice = chunk.choices[0]
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
                delta = choice.delta
                if not delta:
                    continue
                if getattr(delta, "content", None):
                    content_parts.append(delta.content)
                if getattr(delta, "tool_calls", None):
                    for tc in delta.tool_calls:
                        idx = tc.index if tc.index is not None else 0
                        entry = tool_calls_acc.setdefault(
                            idx,
                            {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            },
                        )
                        if tc.id:
                            entry["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                entry["function"]["name"] += tc.function.name
                            if tc.function.arguments:
                                entry["function"]["arguments"] += tc.function.arguments
                        # Preserve non-standard fields (e.g. Gemini extra_content thought signature)
                        raw_tc = tc.model_dump(exclude_none=True) if hasattr(tc, "model_dump") else {}
                        for k, v in raw_tc.items():
                            if k not in CALL_FIELDS:
                                entry[k] = v

            if usage_info:
                await session.usage(
                    MODEL,
                    usage_info["input_tokens"],
                    usage_info["output_tokens"],
                    usage_info["cache_read_tokens"],
                )

            if finish_reason is None:
                raise RuntimeError("Stream ended without finish_reason")

            msg: dict[str, Any] = {
                "role": "assistant",
                "content": "".join(content_parts),
            }
            if tool_calls_acc:
                msg["tool_calls"] = [
                    tool_calls_acc[i] for i in sorted(tool_calls_acc)
                ]
            return msg

        except taskbridge.Cancelled:
            raise
        except openai.BadRequestError as exc:
            body = str(exc)
            if CONTEXT_FULL.search(body):
                await session.log("Context full; aggressively pruning old tool outputs.")
                compact_if_needed(messages, tools, force=True)
                continue
            if send_effort and "reasoning_effort" in body.lower() and UNSUPPORTED_PARAM.search(body):
                await session.log("Endpoint rejected reasoning_effort; retrying without it.")
                send_effort = False
                continue
            if send_stream_opts and "stream_options" in body.lower() and UNSUPPORTED_PARAM.search(body):
                send_stream_opts = False
                continue
            raise
        except Exception as exc:
            rate_limited = is_rate_limit_error(exc)
            is_timeout = isinstance(exc, (openai.APITimeoutError, TimeoutError, asyncio.TimeoutError))
            left = session.time_left()
            if rate_limited:
                # Deadline-aware retry for 429 / RESOURCE_EXHAUSTED on long tasks.
                if left is not None and left <= RATE_LIMIT_RESERVE_SEC:
                    await session.log(
                        f"Rate limited ({rate_limit_attempts + 1}) with only {left:.0f}s left; stopping retries."
                    )
                    raise
                wait = compute_retry_wait(rate_limit_attempts, rate_limited=True)
                rate_limit_attempts += 1
                left_str = f"{left:.0f}s" if left is not None else "untimed"
                await session.log(
                    f"Model rate-limited (429 #{rate_limit_attempts}, time_left={left_str}); "
                    f"retrying in {wait:.1f}s"
                )
                await asyncio.sleep(wait)
                continue

            if is_timeout:
                # Compact context and step down reasoning effort on repeated timeouts.
                compact_if_needed(messages, tools, force=True)
                if use_effort == "high":
                    use_effort = "medium"
                    await session.log("Timeout recovery: stepping down reasoning_effort to 'medium'.")
                elif use_effort == "medium" and transient_attempts >= 1:
                    use_effort = "low"
                    await session.log("Timeout recovery: stepping down reasoning_effort to 'low'.")
                if left is not None and left <= RATE_LIMIT_RESERVE_SEC:
                    await session.log(f"Timeout with only {left:.0f}s left; stopping retries.")
                    raise

            if transient_attempts >= MAX_TRANSIENT_RETRIES:
                raise
            wait = compute_retry_wait(transient_attempts, rate_limited=False)
            transient_attempts += 1
            await session.log(
                f"Model call error ({transient_attempts}/{MAX_TRANSIENT_RETRIES}): "
                f"{exc}; retrying in {wait:.1f}s"
            )
            await asyncio.sleep(wait)


# ---------------------------------------------------------------------------
# Generic agent loop for Planner / Worker / Verifier
# ---------------------------------------------------------------------------

async def run_phase(
    client: openai.AsyncOpenAI,
    session: taskbridge.Session,
    mcp: MCPRegistry,
    phase_name: str,
    system_prompt: str,
    user_prompt: str,
    tools: list[dict[str, Any]],
    effort: str | None,
    deadline_left_target: float,
    read_only: bool = False,
) -> str:
    """Runs one tool-calling phase until the model replies without tools or wraps up."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    nudges = 0
    wrapped_up = False
    last_text = ""

    await session.log(f"=== Starting phase: {phase_name} (effort={clamp_effort(effort)}) ===")

    while True:
        left = session.time_left()
        if left is not None and not wrapped_up and left <= deadline_left_target + WRAP_UP_SEC:
            wrapped_up = True
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Time budget for phase '{phase_name}' is nearly up. "
                        "Stop calling tools and reply with your concise final summary/output for this phase."
                    ),
                }
            )
            await session.log(f"Phase {phase_name}: requesting wrap-up (time_left={left:.0f}s)")

        active_tools = None if wrapped_up else tools
        reply = await call_model(client, session, messages, active_tools, effort)
        messages.append(reply)

        text = (reply.get("content") or "").strip()
        if text:
            last_text = text

        tool_calls = reply.get("tool_calls") or []
        if not tool_calls:
            if not text and nudges < MAX_NUDGES and not wrapped_up:
                nudges += 1
                messages.append(
                    {"role": "user", "content": "Your last reply was empty. Please continue."}
                )
                continue
            await session.log(f"=== Finished phase: {phase_name} ===")
            return last_text

        nudges = 0
        for tc in tool_calls:
            fn = tc.get("function") or {}
            tname = fn.get("name", "")
            raw_args = fn.get("arguments", "{}")
            call_id = tc.get("id") or "call"
            output = await execute_tool(session, mcp, tname, raw_args, read_only=read_only)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": output,
                }
            )


# ---------------------------------------------------------------------------
# Entry point: 4-phase solve(session)
# ---------------------------------------------------------------------------

async def solve(session: taskbridge.Session) -> str:
    client = create_client()
    mcp = MCPRegistry(session)
    await mcp.initialize()

    total_time = session.time_left() or 21600
    mcp_note = mcp.summary_text()
    workdir = session.workdir

    # Phase 1: Read-only reconnaissance & Engineering Contract
    plan_target_left = total_time * (1.0 - PLAN_SHARE)
    contract = ""
    if total_time > MIN_STEP_SEC * 3:
        contract = await run_phase(
            client=client,
            session=session,
            mcp=mcp,
            phase_name="PLANNER",
            system_prompt=PLANNER_PROMPT.format(workdir=workdir) + mcp_note,
            user_prompt=(
                f"TASK:\n{session.instruction}\n\n"
                "Inspect the workspace and produce the structured Engineering Contract."
            ),
            tools=READ_ONLY_TOOLS + mcp.tool_specs(),
            effort=PLANNER_EFFORT,
            deadline_left_target=plan_target_left,
            read_only=True,
        )
        session.final_message = f"Planning completed.\n\n{contract}"

    # Phase 2: Execution (code-first engineering work)
    check_target_left = total_time * CHECK_SHARE
    worker_user = f"TASK:\n{session.instruction}"
    if contract:
        worker_user += f"\n\nENGINEERING CONTRACT (verify against source files):\n{contract}"

    summary = await run_phase(
        client=client,
        session=session,
        mcp=mcp,
        phase_name="WORKER",
        system_prompt=WORKER_PROMPT.format(workdir=workdir) + mcp_note,
        user_prompt=worker_user,
        tools=WORKER_TOOLS + mcp.tool_specs(),
        effort=WORKER_EFFORT,
        deadline_left_target=check_target_left,
        read_only=False,
    )
    session.final_message = summary or session.final_message

    # Phase 3: Independent Adversarial Audit & targeted fix rounds
    for round_idx in range(1, MAX_FIX_ROUNDS + 1):
        left = session.time_left()
        if left is not None and left < MIN_STEP_SEC * 2 + WRAP_UP_SEC:
            await session.log(f"Skipping VERIFIER round {round_idx} (time_left={left:.0f}s)")
            break

        audit = await run_phase(
            client=client,
            session=session,
            mcp=mcp,
            phase_name=f"VERIFIER-{round_idx}",
            system_prompt=VERIFIER_PROMPT.format(workdir=workdir) + mcp_note,
            user_prompt=(
                f"TASK:\n{session.instruction}\n\n"
                f"ENGINEERING CONTRACT:\n{contract}\n\n"
                f"WORKER SUMMARY:\n{summary}\n\n"
                "Perform your independent read-only audit of all deliverables on disk."
            ),
            tools=READ_ONLY_TOOLS + mcp.tool_specs(),
            effort=VERIFIER_EFFORT,
            deadline_left_target=max((left or 600) * 0.5, WRAP_UP_SEC),
            read_only=True,
        )

        if audit.strip().upper().startswith("PASS"):
            await session.log(f"VERIFIER-{round_idx}: PASS")
            break

        left_after = session.time_left()
        if left_after is not None and left_after < MIN_STEP_SEC + WRAP_UP_SEC:
            await session.log(f"Skipping FIX-{round_idx} (time_left={left_after:.0f}s)")
            break

        summary = await run_phase(
            client=client,
            session=session,
            mcp=mcp,
            phase_name=f"FIX-{round_idx}",
            system_prompt=WORKER_PROMPT.format(workdir=workdir) + mcp_note,
            user_prompt=(
                f"TASK:\n{session.instruction}\n\n"
                f"PREVIOUS SUMMARY:\n{summary}\n\n"
                f"INDEPENDENT AUDIT DEFECTS TO FIX (prioritize [HARD] first):\n{audit}\n\n"
                "Fix every defect, re-verify affected deliverables on disk, and provide an updated summary."
            ),
            tools=WORKER_TOOLS + mcp.tool_specs(),
            effort=WORKER_EFFORT,
            deadline_left_target=WRAP_UP_SEC,
            read_only=False,
        )
        session.final_message = summary or session.final_message

    return summary or session.final_message or "Completed without a text summary."


if __name__ == "__main__":
    taskbridge.run(solve)
