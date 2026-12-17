"""``/compact`` on the built-in ``saokhue-cli`` server.

The membership of ``saokhue`` in ``ACP_BACKENDS_COMPACT`` rests on the drive at the end
of this file: the real server process, spawned as Crew spawns it, against a scripted
OpenAI-compatible endpoint that reports the size of what it was sent.
"""

from __future__ import annotations

import asyncio
import json
import os
import queue
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from kiro_crew.acp import saokhue_server
from kiro_crew.saokhue_cli import compaction
from kiro_crew.saokhue_cli.turns import SaokhueSession
from kiro_crew.subprocess_utf8 import UTF8_TEXT


@pytest.mark.parametrize(
    ("content", "focus"),
    [
        ("/compact", ""),
        ("  /compact \n", ""),
        ("/COMPACT", ""),
        ("/compact keep the API key names", "keep the API key names"),
        ("/compact\nline one\nline two", "line one\nline two"),
        ("/compaction", None),
        ("/compact-all", None),
        ("please /compact", None),
        ("/clear", None),
        ("", None),
        ([{"type": "text", "text": "/compact"}], None),
    ],
)
def test_only_a_prompt_that_opens_with_the_command_is_the_command(
    content: Any, focus: str | None
) -> None:
    assert compaction.compact_focus(content) == focus


def test_the_transcript_is_flattened_so_the_request_needs_no_tool_schema() -> None:
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": "read the file"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "c1", "function": {"name": "fs_read", "arguments": '{"path": "a.txt"}'}}
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "x" * 5000},
        {"role": "assistant", "content": "done"},
    ]

    request = compaction.summary_request(messages, "")

    assert [m["role"] for m in request] == ["system", "user"]
    assert all("tool_calls" not in m and "tool_call_id" not in m for m in request)
    body = request[1]["content"]
    assert "[user] read the file" in body
    assert 'fs_read({"path": "a.txt"})' in body
    assert "more characters cut" in body, "a long tool result is clipped"
    assert "[assistant] done" in body


def test_a_focus_is_passed_on_to_the_summary_request() -> None:
    request = compaction.summary_request([{"role": "user", "content": "hi"}], "the API names")

    assert "the API names" in request[1]["content"]


def test_an_over_long_transcript_loses_its_oldest_messages_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(compaction, "_TRANSCRIPT_BUDGET_CHARS", 400)
    messages = [{"role": "user", "content": f"message-{n} " + "y" * 90} for n in range(10)]

    text = compaction.render_transcript(messages)

    assert "message-9" in text and "message-0" not in text
    assert "earlier message(s) omitted" in text


def test_the_summary_of_an_earlier_compaction_survives_a_second_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(compaction, "_TRANSCRIPT_BUDGET_CHARS", 400)
    messages = [
        *compaction.compacted_messages("the first summary"),
        *({"role": "user", "content": f"turn-{n} " + "z" * 90} for n in range(10)),
    ]

    text = compaction.render_transcript(messages)

    assert "the first summary" in text
    assert "turn-9" in text and "turn-0" not in text


def _session(tmp_path: Path, messages: list[dict[str, Any]]) -> SaokhueSession:
    return SaokhueSession(
        session_id="sid-1",
        cwd=str(tmp_path),
        agent_name="kirocrew",
        system_prompt="sys",
        model="model-a",
        available_models=["model-a"],
        messages=messages,
        models_listed=True,
    )


def _server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, list[dict[str, Any]]]:
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "crew_home"))
    server = saokhue_server.SaokhueAcpServer()
    frames: list[dict[str, Any]] = []

    async def _capture(payload: dict[str, Any]) -> None:
        frames.append(payload)

    server.send_message = _capture  # type: ignore[method-assign]
    return server, frames


def _history() -> list[dict[str, Any]]:
    return [
        {"role": "user", "content": "first question " + "a" * 800},
        {"role": "assistant", "content": "first answer " + "b" * 800},
    ]


def _used(frames: list[dict[str, Any]]) -> list[int]:
    return [
        f["params"]["update"]["used"]
        for f in frames
        if f.get("method") == "session/update"
        and f["params"]["update"].get("sessionUpdate") == "usage_update"
    ]


def test_compacting_replaces_the_history_and_reports_the_smaller_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server, frames = _server(tmp_path, monkeypatch)
    session = _session(tmp_path, _history())
    server._sessions[session.session_id] = session
    asked: list[tuple[list[dict[str, Any]], Any]] = []

    async def _turn(_session: Any, messages: list[dict[str, Any]], tools: Any) -> Any:
        asked.append((messages, tools))
        return "the summary", [], 700, 40, 0, 0, 0.0

    monkeypatch.setattr(server, "_stream_saokhue_turn", _turn)

    result = asyncio.run(server.handle_prompt({"sessionId": "sid-1", "prompt": "/compact"}))

    assert result["stopReason"] == "end_turn"
    assert result["usage"]["inputTokens"] == 700 and result["usage"]["outputTokens"] == 40
    assert asked[0][1] == [], "the summary is asked for with no tools"
    assert session.messages == compaction.compacted_messages("the summary")
    (used,) = _used(frames)
    assert used < 700, "the meter reads the compacted context, not the request that made it"
    saved = json.loads(
        (tmp_path / "crew_home" / "saokhue_sessions" / "sid-1.json").read_text(encoding="utf-8")
    )
    assert saved["messages"] == session.messages


def test_a_bare_session_has_nothing_to_compact_and_asks_no_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server, frames = _server(tmp_path, monkeypatch)
    session = _session(tmp_path, [])
    server._sessions[session.session_id] = session

    async def _never(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("an empty conversation must not be sent to the model")

    monkeypatch.setattr(server, "_stream_saokhue_turn", _never)

    result = asyncio.run(server.handle_prompt({"sessionId": "sid-1", "prompt": "/compact"}))

    assert result["stopReason"] == "end_turn"
    assert session.messages == []
    texts = [
        f["params"]["update"]["content"]["text"]
        for f in frames
        if f.get("method") == "session/update"
        and f["params"]["update"].get("sessionUpdate") == "agent_message_chunk"
    ]
    assert texts == ["Nothing to compact yet."]


@pytest.mark.parametrize("outcome", ["error", "empty", "stopped"])
def test_a_compaction_that_does_not_complete_leaves_the_history_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    server, _frames = _server(tmp_path, monkeypatch)
    before = _history()
    session = _session(tmp_path, [dict(m) for m in before])
    server._sessions[session.session_id] = session

    async def _turn(_session: Any, _messages: Any, _tools: Any) -> Any:
        if outcome == "error":
            raise RuntimeError("endpoint refused the request")
        if outcome == "stopped":
            _session.cancelled = True
            return "a half summary", [], 1, 1, 0, 0, 0.0
        return "   ", [], 1, 1, 0, 0, 0.0

    monkeypatch.setattr(server, "_stream_saokhue_turn", _turn)

    async def _run() -> dict[str, Any] | None:
        try:
            return await server.handle_prompt({"sessionId": "sid-1", "prompt": "/compact"})
        except RuntimeError:
            return None

    result = asyncio.run(_run())

    assert session.messages == before
    if outcome == "stopped":
        assert result == {"stopReason": "cancelled"}
    else:
        assert result is None, "the failure reaches the client as the prompt's error"


def test_the_next_message_after_a_compaction_carries_the_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server, _frames = _server(tmp_path, monkeypatch)
    session = _session(tmp_path, _history())
    server._sessions[session.session_id] = session
    sent: list[list[dict[str, Any]]] = []

    async def _turn(_session: Any, messages: list[dict[str, Any]], _tools: Any) -> Any:
        sent.append(messages)
        return "the summary" if len(sent) == 1 else "reply", [], 5, 5, 0, 0, 0.0

    monkeypatch.setattr(server, "_stream_saokhue_turn", _turn)

    asyncio.run(server.handle_prompt({"sessionId": "sid-1", "prompt": "/compact"}))
    asyncio.run(server.handle_prompt({"sessionId": "sid-1", "prompt": "carry on"}))

    assert [m["role"] for m in sent[1]] == ["system", "user", "assistant", "user"]
    assert sent[1][1]["content"].startswith(compaction.SUMMARY_MARKER)
    assert sent[1][3]["content"] == "carry on"


# ── the drive ────────────────────────────────────────────────────────────────


class _ScriptedEndpoint:
    """An OpenAI-compatible endpoint on the loopback that reports what it was sent.

    ``prompt_tokens`` is a quarter of the characters of the request's messages, so the
    ``used`` the server reports follows the conversation it really sent, and a summary
    request (one that carries the ``<conversation>`` block) is answered with a short
    summary while every other request is answered with ~400 characters.
    """

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        endpoint = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                return None

            def _send(self, body: bytes, content_type: str) -> None:
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802 - http.server's name
                self._send(
                    json.dumps({"data": [{"id": "scripted-model"}]}).encode(), "application/json"
                )

            def do_POST(self) -> None:  # noqa: N802 - http.server's name
                length = int(self.headers.get("Content-Length") or 0)
                request = json.loads(self.rfile.read(length))
                endpoint.requests.append(request)
                messages = request["messages"]
                last = str(messages[-1].get("content") or "")
                text = (
                    "SUMMARY: the user sent numbered probes and each was acknowledged."
                    if "<conversation>" in last
                    else "ok " * 130
                )
                usage = {
                    "prompt_tokens": len(json.dumps(messages)) // 4,
                    "completion_tokens": len(text) // 4,
                }
                frames = [
                    {"choices": [{"delta": {"content": text}}]},
                    {"choices": [], "usage": usage},
                ]
                body = "".join(f"data: {json.dumps(f)}\n\n" for f in frames) + "data: [DONE]\n\n"
                self._send(body.encode(), "text/event-stream")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def __enter__(self) -> "_ScriptedEndpoint":
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


class _StdioDrive:
    """Just enough of an ACP client to prompt the real server and read what it sends."""

    def __init__(self, base_url: str, home: Path) -> None:
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper() not in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")
        }
        env.update(
            {
                "KIROCREW_HOME": str(home / "crew_home"),
                "SAOKHUE_CLI_HOME": str(home / "cli_home"),
                "SAOKHUE_BASE_URL": base_url,
                "SAOKHUE_ACCESS_TOKEN": "scripted-token",
                "HOME": str(home),
                "USERPROFILE": str(home),
                "NO_PROXY": "127.0.0.1,localhost",
                "PYTHONIOENCODING": "utf-8",
            }
        )
        # An agent with no spec: the drive measures compaction, and a spec would mount
        # Crew's MCP servers first, which this measurement neither needs nor reads.
        self._proc = subprocess.Popen(  # noqa: S603 - argv is this interpreter and this module
            [
                sys.executable,
                "-m",
                "kiro_crew.acp.saokhue_server",
                "acp",
                "--agent",
                "compaction-probe",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=str(home),
            **UTF8_TEXT,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        threading.Thread(target=self._proc.stderr.read, daemon=True).start()  # type: ignore[union-attr]
        self._next_id = 0
        self.updates: list[dict[str, Any]] = []
        self.session_id = ""

    def _pump(self) -> None:
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        assert self._proc.stdin is not None
        self._proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
            + "\n"
        )
        self._proc.stdin.flush()
        while True:
            line = self._lines.get(timeout=90)
            assert line is not None, f"the server exited during {method}"
            frame = json.loads(line)
            if frame.get("id") == request_id and "method" not in frame:
                assert "error" not in frame, frame["error"]
                return frame["result"]
            self.updates.append(frame)

    def prompt(self, text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        start = len(self.updates)
        result = self.request(
            "session/prompt",
            {"sessionId": self.session_id, "prompt": [{"type": "text", "text": text}]},
        )
        return result, self.updates[start:]

    def close(self) -> None:
        assert self._proc.stdin is not None
        self._proc.stdin.close()
        try:
            self._proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=20)


def _used_in(updates: list[dict[str, Any]]) -> int:
    (value,) = _used(updates)
    return value


def test_a_driven_server_ends_below_its_peak_after_compact(tmp_path: Path) -> None:
    """Three turns grow the context, ``/compact`` shrinks it, and the next turn proves it.

    The number that counts is the one on the ORDINARY turn after the command, which the
    endpoint sized from the messages it really received: it shows the smaller context
    was carried forward and not only announced once.
    """
    with _ScriptedEndpoint() as endpoint:
        drive = _StdioDrive(endpoint.url, tmp_path)
        try:
            drive.request("initialize", {"protocolVersion": "2025-08-22"})
            drive.session_id = drive.request(
                "session/new", {"cwd": str(tmp_path), "mcpServers": []}
            )["sessionId"]

            ordinary: list[int] = []
            for n in range(1, 4):
                result, updates = drive.prompt(f"probe turn {n}: " + "lorem ipsum " * 300)
                assert result["stopReason"] == "end_turn"
                ordinary.append(_used_in(updates))
            assert ordinary == sorted(ordinary) and ordinary[0] < ordinary[-1]
            peak = max(ordinary)

            result, updates = drive.prompt("/compact")
            assert result["stopReason"] == "end_turn"
            during = _used_in(updates)
            assert during < peak
            streamed = "".join(
                u["params"]["update"]["content"]["text"]
                for u in updates
                if u.get("method") == "session/update"
                and u["params"]["update"].get("sessionUpdate") == "agent_message_chunk"
            )
            assert "SUMMARY:" in streamed

            result, updates = drive.prompt("probe turn 4")
            after = _used_in(updates)
        finally:
            drive.close()

        assert after < peak, f"used did not fall: {ordinary} -> {during} -> {after}"
        summary_request = endpoint.requests[3]
        assert "tools" not in summary_request
        assert [m["role"] for m in summary_request["messages"]] == ["system", "user"]
        assert "probe turn 1" in summary_request["messages"][1]["content"]
        carried = endpoint.requests[4]["messages"]
        assert [m["role"] for m in carried] == ["system", "user", "assistant", "user"]
        assert carried[1]["content"].startswith(compaction.SUMMARY_MARKER)
