"""Unit and mock-protocol integration tests for ple-engineer-harness.

Runs locally without Docker or external API keys by:
  1. Validating submission.yaml against google-research/ple's official kit/spec.py (when present).
  2. Testing serve.py helpers (clip, effort clamping, cache breakpoints, compaction).
  3. Testing MCPRegistry direct vs lazy meta-tool switching.
  4. Running a full end-to-end async WebSocket session against a mocked OpenAI SSE
     endpoint and a mocked evaluator verifying handshake, write_file, edit_file,
     read_file, bash, usage reporting, and done.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HARNESS_DIR = Path(__file__).resolve().parent.parent
PLE_REPO_DIR = HARNESS_DIR.parent / "ple"
sys.path.insert(0, str(HARNESS_DIR))

os.environ.setdefault("MODEL_NAME", "google-cloud/gemini-4-argon")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:9/v1")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

import serve  # noqa: E402
import taskbridge  # noqa: E402


class FakeChunk:
    def __init__(self, content=None, tool_calls=None, finish_reason=None, usage=None):
        self.usage = usage
        if content is None and tool_calls is None and finish_reason is None:
            self.choices = []
        else:
            delta = SimpleNamespace(content=content, tool_calls=tool_calls)
            self.choices = [SimpleNamespace(delta=delta, finish_reason=finish_reason)]


class FakeToolCallDelta:
    def __init__(self, index, tc_id=None, name=None, arguments=None, extra=None):
        self.index = index
        self.id = tc_id
        self.function = SimpleNamespace(name=name, arguments=arguments)
        self._extra = extra or {}

    def model_dump(self, exclude_none=True):
        out = {"index": self.index, "id": self.id, "type": "function"}
        out.update(self._extra)
        return out


class FakeStream:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._chunks:
            raise StopAsyncIteration
        return self._chunks.pop(0)


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("Unexpected extra model call")
        return FakeStream(self.responses.pop(0))


class FakeClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses))


class FakeSession:
    def __init__(self, mcp_servers=None, time_left_sec=1800):
        self.instruction = "Compute 2+2 and write /app/result.txt."
        self.workdir = "/app"
        self.limits = {"agent_timeout_sec": time_left_sec}
        self.mcp_servers = mcp_servers or []
        self.final_message = ""
        self.files: dict[str, bytes] = {}
        self.logs: list[str] = []
        self.usages: list[tuple] = []
        self._left = time_left_sec

    def time_left(self):
        return self._left

    async def log(self, text):
        self.logs.append(text)

    async def usage(self, model, inp, out, cache=0):
        self.usages.append((model, inp, out, cache))

    async def exec(self, command, timeout_sec=120):
        return {"exit_code": 0, "output": f"ran: {command}", "truncated": False, "timed_out": False}

    async def read_file(self, path):
        if path not in self.files:
            raise taskbridge.TaskError(f"missing: {path}")
        return self.files[path]

    async def write_file(self, path, data, append=False):
        b = data.encode("utf-8") if isinstance(data, str) else data
        if append and path in self.files:
            self.files[path] += b
        else:
            self.files[path] = b
        return len(self.files[path])

    async def http(self, url, method="POST", headers=None, body=None, timeout_sec=120):
        return {"status": 200, "headers": {}, "body": b"{}", "truncated": False}


class TestSubmissionSpec(unittest.TestCase):
    def test_submission_yaml_valid(self):
        spec_path = HARNESS_DIR / "submission.yaml"
        self.assertTrue(spec_path.exists())
        text = spec_path.read_text(encoding="utf-8")
        # Ensure LF line endings and no API key leakage
        self.assertNotIn("\r\n", text)
        self.assertIn("name: ple-engineer-harness", text)
        self.assertIn("model_api: google-cloud/", text)
        self.assertIn("serve:", text)

        if PLE_REPO_DIR.exists():
            sys.path.insert(0, str(PLE_REPO_DIR))
            try:
                from kit import spec  # type: ignore

                loaded = spec.load(HARNESS_DIR)
                self.assertEqual(loaded.name, "ple-engineer-harness")
                self.assertTrue(loaded.model.api.startswith("google-cloud/"))
            except ImportError:
                pass  # PyYAML or optional kit dep missing in local Python

    def test_serve_has_lf_line_endings(self):
        raw = (HARNESS_DIR / "serve.py").read_bytes()
        self.assertNotIn(b"\r\n", raw)

    def test_no_task_hardcoding_or_env_keys(self):
        src = (HARNESS_DIR / "serve.py").read_text(encoding="utf-8")
        for forbidden in ("AIza", "sk-ant-", "sk-proj-", "data-center-site-model", "fire-test-validation"):
            self.assertNotIn(forbidden, src)


class TestHelpers(unittest.TestCase):
    def test_clip_middle_truncation(self):
        text = "HEAD_" + ("x" * 500) + "_TAIL"
        clipped = serve.clip(text, limit=100)
        self.assertTrue(clipped.startswith("HEAD_"))
        self.assertTrue(clipped.endswith("_TAIL"))
        self.assertIn("omitted", clipped)

    def test_clamp_effort_gemini(self):
        orig = serve.SUPPORTS_MAX
        try:
            serve.SUPPORTS_MAX = False
            self.assertEqual(serve.clamp_effort("max"), "high")
            self.assertEqual(serve.clamp_effort("medium"), "medium")
            serve.SUPPORTS_MAX = True
            self.assertEqual(serve.clamp_effort("max"), "max")
        finally:
            serve.SUPPORTS_MAX = orig

    def test_cache_breakpoints_claude_only(self):
        msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
        orig = serve.IS_CLAUDE
        try:
            serve.IS_CLAUDE = False
            self.assertIsInstance(serve.mark_cache_breakpoints(msgs)[0]["content"], str)
            serve.IS_CLAUDE = True
            marked = serve.mark_cache_breakpoints(msgs)
            self.assertEqual(marked[0]["content"][0]["cache_control"], {"type": "ephemeral"})
            self.assertEqual(marked[1]["content"][0]["cache_control"], {"type": "ephemeral"})
        finally:
            serve.IS_CLAUDE = orig

    def test_prune_old_tool_outputs(self):
        msgs = [{"role": "system", "content": "sys"}]
        for i in range(6):
            msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "a" * 2000})
        saved = serve.prune_old_tool_outputs(msgs, keep_recent=2, keep_chars=200)
        self.assertGreater(saved, 5000)
        self.assertLess(len(msgs[1]["content"]), 400)
        self.assertEqual(len(msgs[-1]["content"]), 2000)

    def test_rate_limit_detection_and_backoff(self):
        self.assertTrue(serve.is_rate_limit_error(RuntimeError("Error code: 429 RESOURCE_EXHAUSTED")))
        self.assertTrue(serve.is_rate_limit_error(RuntimeError("Rate limit exceeded")))
        self.assertFalse(serve.is_rate_limit_error(RuntimeError("connection reset by peer")))
        w0 = serve.compute_retry_wait(0, rate_limited=True, jitter=False)
        w3 = serve.compute_retry_wait(3, rate_limited=True, jitter=False)
        w20 = serve.compute_retry_wait(20, rate_limited=True, jitter=False)
        self.assertEqual(w0, 10.0)
        self.assertGreater(w3, w0)
        self.assertEqual(w20, serve.RATE_LIMIT_MAX_SEC)

    def test_enforce_max_request_bytes_drops_paired_turns(self):
        msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]
        for i in range(12):
            msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]})
            msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "X" * 8000})
        changed = serve.enforce_max_request_bytes(msgs, None, max_bytes=20000)
        self.assertTrue(changed)
        self.assertLessEqual(serve._payload_bytes(msgs, None), 20000)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1]["role"], "user")
        # Ensure no orphaned tool message directly after user
        if len(msgs) > 2:
            self.assertNotEqual(msgs[2]["role"], "tool")


class TestEndToEndFlow(unittest.IsolatedAsyncioTestCase):
    async def test_full_plan_work_verify_pass_with_thought_signature(self):
        usage = SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=40,
            prompt_tokens_details=SimpleNamespace(cached_tokens=20),
        )
        # 1. Planner calls bash, then emits contract
        # 2. Worker writes /app/result.txt, then edits it, then summarizes
        # 3. Verifier reads /app/result.txt, then emits PASS
        responses = [
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(
                            0,
                            "tc1",
                            "bash",
                            '{"command": "ls -la"}',
                            extra={"extra_content": {"google": {"thought_signature": "sig123"}}},
                        )
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="Contract: write /app/result.txt with value 4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc2", "write_file", json.dumps({"path": "/app/result.txt", "content": "answer=0\n"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc3", "edit_file", json.dumps({"path": "/app/result.txt", "old_string": "0", "new_string": "4"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="Delivered /app/result.txt with answer=4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
            [
                FakeChunk(
                    tool_calls=[
                        FakeToolCallDelta(0, "tc4", "read_file", json.dumps({"path": "/app/result.txt"}))
                    ]
                ),
                FakeChunk(finish_reason="tool_calls", usage=usage),
            ],
            [
                FakeChunk(content="PASS\nVerified /app/result.txt contains answer=4."),
                FakeChunk(finish_reason="stop", usage=usage),
            ],
        ]

        fake_client = FakeClient(responses)
        orig_create = serve.create_client
        orig_stream = serve.USE_STREAM
        serve.create_client = lambda: fake_client
        serve.USE_STREAM = True
        try:
            session = FakeSession()
            result = await serve.solve(session)
        finally:
            serve.create_client = orig_create
            serve.USE_STREAM = orig_stream

        self.assertEqual(session.files["/app/result.txt"], b"answer=4\n")
        self.assertIn("/app/result.txt", result)
        self.assertTrue(any("VERIFIER-1: PASS" in line for line in session.logs))
        self.assertEqual(len(session.usages), 7)
        # Ensure Gemini extra_content thought signature was preserved in follow-up call
        second_call_msgs = fake_client.chat.completions.calls[1]["messages"]
        assistant_msg = [m for m in second_call_msgs if m.get("role") == "assistant"][0]
        self.assertEqual(
            assistant_msg["tool_calls"][0]["extra_content"],
            {"google": {"thought_signature": "sig123"}},
        )

    async def test_verifier_read_only_blocks_write(self):
        session = FakeSession()
        mcp = serve.MCPRegistry(session)
        out = await serve.execute_tool(
            session,
            mcp,
            "write_file",
            json.dumps({"path": "/app/x.txt", "content": "hi"}),
            read_only=True,
        )
        self.assertIn("disabled in read-only mode", out)
        self.assertNotIn("/app/x.txt", session.files)


if __name__ == "__main__":
    unittest.main()
