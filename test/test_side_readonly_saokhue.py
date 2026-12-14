"""Sao Khuê side turns under READ_ONLY: what the gate approves, and what it still refuses.

Sao Khuê joins ``ACP_BACKENDS_SIDE_READONLY`` because its harness is Crew's own
``acp/saokhue_server.py``: it keeps no allow list and sends
``session/request_permission`` before EVERY tool call it runs, built-in or MCP
(``ACP_BACKENDS_CREW_OWNED_PERMISSION_SURFACE``). Under the derived
``<agent>--readonly`` spec nothing a grant could pre-approve exists either, so every
call reaches the READ_ONLY gate.

The frames are not hand-written copies: each test runs one turn of the REAL server
with a scripted model reply, takes the ``tool_call`` update and the permission
request it emitted, and replays them through the REAL dispatch builders with the
arguments ``AcpClient`` hands them on this backend, the provider's event conversion
and the REAL ``HookManager``. The verdict asserted is the one a Sao Khuê side turn gets.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from kiro_crew import platform_compat
from kiro_crew.acp import saokhue_server
from kiro_crew.acp._dispatch import build_permission_event, parse_session_update
from kiro_crew.acp.types import JsonRpcMessage
from kiro_crew.acp_backends import ACP_BACKEND_SAOKHUE, ACP_BACKENDS_SIDE_READONLY
from kiro_crew.dashboard.side_readonly_spec import derive_readonly_spec
from kiro_crew.llm_helpers import ToolApprovalPolicy, stream_and_collect
from kiro_crew.providers.acp import AcpProvider
from kiro_crew.providers.base import EVENT_COMPLETE, EVENT_TEXT_CHUNK, LLMEvent

_MCP_SERVER = "probefs"


def _frames_for_call(
    tmp_path: Path,
    monkeypatch: Any,
    fn_name: str,
    args: dict[str, Any],
    *,
    mcp_tool: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The ``tool_call`` update and permission request the server sends for one call.

    The call is refused, so nothing runs; only what the server ASKED is kept.
    """
    from kiro_crew.saokhue_cli.turns import SaokhueSession

    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "crew_home"))
    monkeypatch.setattr(saokhue_server, "_persist_preferred_model", lambda *_a, **_k: None)
    server = saokhue_server.SaokhueAcpServer()
    sent: list[dict[str, Any]] = []

    async def _capture(payload: dict[str, Any]) -> None:
        sent.append(payload)

    server.send_message = _capture  # type: ignore[method-assign]
    session = SaokhueSession(
        session_id="sess_probe",
        cwd=str(tmp_path),
        agent_name="kirocrew--readonly",
        system_prompt="sys",
        model="model-a",
        available_models=["model-a"],
        models_listed=True,
    )
    if mcp_tool:

        class _McpClient:
            tools = [{"name": mcp_tool}]

            async def call_tool(self, name: str, call_args: dict[str, Any]) -> tuple[str, bool]:
                raise AssertionError("a refused MCP call must not run")

        session.mcp_clients[_MCP_SERVER] = _McpClient()  # type: ignore[assignment]
        session.mcp_tool_map[fn_name] = (_MCP_SERVER, mcp_tool)
    server._sessions[session.session_id] = session
    replies = [[{"id": "call_1", "function": {"name": fn_name, "arguments": json.dumps(args)}}], []]

    async def _turn(_session: Any, _messages: Any, _tools: Any) -> Any:
        return "", replies.pop(0), 1, 1, 0, 0, 0.0

    asked: list[dict[str, Any]] = []

    async def _ask(method: str, params: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        assert method == saokhue_server.METHOD_REQUEST_PERMISSION
        asked.append(params)
        return {"outcome": {"outcome": "selected", "optionId": "reject-once"}}

    monkeypatch.setattr(server, "_stream_saokhue_turn", _turn)
    monkeypatch.setattr(server, "send_server_request", _ask)
    asyncio.run(server.handle_prompt({"sessionId": session.session_id, "prompt": "go"}))

    tool_calls = [
        f["params"]["update"]
        for f in sent
        if f.get("method") == saokhue_server.METHOD_SESSION_UPDATE
        and f["params"]["update"].get("sessionUpdate") == saokhue_server.UPDATE_TOOL_CALL
    ]
    assert len(tool_calls) == 1 and len(asked) == 1
    permission = {
        "jsonrpc": "2.0",
        "id": "7",
        "method": saokhue_server.METHOD_REQUEST_PERMISSION,
        "params": asked[0],
    }
    return tool_calls[0], permission


def _replay(
    tool_call: dict[str, Any], permission: dict[str, Any], mounted: tuple[str, ...]
) -> LLMEvent:
    """The permission event ``AcpClient`` hands the gate on the Sao Khuê backend."""
    caches: dict[str, Any] = {
        "tool_input_cache": {},
        "tool_input_redacted_cache": {},
        "shell_cache": {},
        "raw_params_cache": {},
        "mcp_server_name_cache": {},
        "tool_name_cache": {},
        "diff_path_cache": {},
        "harness_tool_name_cache": {},
        "cache_scope": "sess_probe",
    }
    parse_session_update(tool_call, **caches)
    event, _recorded = build_permission_event(
        JsonRpcMessage.from_dict(permission),
        **caches,
        kas_consent_meta=False,
        harness_backend=ACP_BACKEND_SAOKHUE,
        harness_mcp_servers=mounted,
    )
    assert event is not None
    return AcpProvider._to_llm_event(event)


class _ScriptedProvider:
    def __init__(self, event: LLMEvent) -> None:
        self._events = [
            LLMEvent(kind=EVENT_TEXT_CHUNK, text="on it"),
            event,
            LLMEvent(kind=EVENT_COMPLETE, text=""),
        ]
        self.approved: list[str] = []
        self.rejected: list[str] = []

    async def stream(self, message: str) -> AsyncIterator[LLMEvent]:
        for event in self._events:
            yield event

    async def approve_tool(self, request_id: str) -> None:
        self.approved.append(request_id)

    async def reject_tool(self, request_id: str) -> None:
        self.rejected.append(request_id)


def _side_verdict(
    tmp_path: Path, monkeypatch: Any, fn_name: str, args: dict[str, Any], *, mcp_tool: str = ""
) -> bool:
    """Whether a side turn's READ_ONLY gate approves this call. Refusal is the other answer."""
    from kiro_crew.hooks import HookManager, HooksConfig

    tool_call, permission = _frames_for_call(
        tmp_path, monkeypatch, fn_name, args, mcp_tool=mcp_tool
    )
    mounted = (_MCP_SERVER,) if mcp_tool else ()
    provider = _ScriptedProvider(_replay(tool_call, permission, mounted))

    async def _run() -> None:
        await stream_and_collect(
            provider,  # type: ignore[arg-type]
            "q",
            approval_policy=ToolApprovalPolicy.READ_ONLY,
            hooks=HookManager(HooksConfig()),
            retry_transient=False,
        )

    asyncio.run(_run())
    assert len(provider.approved) + len(provider.rejected) == 1
    return provider.approved == ["7"]


def test_saokhue_is_a_side_readonly_member() -> None:
    assert ACP_BACKEND_SAOKHUE in ACP_BACKENDS_SIDE_READONLY


def test_the_derived_spec_grants_nothing_the_server_could_run_unasked() -> None:
    """The server asks before every call anyway; the derived spec carries no grant either."""
    base = {
        "name": "probe",
        "prompt": "p",
        "tools": ["*"],
        "allowedTools": ["fs_write", "execute_bash"],
        "toolsSettings": {"execute_bash": {"allowedCommands": [".*"]}},
    }
    derived = derive_readonly_spec(base, base_name="probe")

    assert derived["allowedTools"] == []
    assert "allowedCommands" not in json.dumps(derived.get("toolsSettings") or {})


def test_saokhue_side_turn_approves_a_file_read(tmp_path: Path, monkeypatch: Any) -> None:
    """A built-in named by the server's ``_meta.kiro.toolName``, with no MCP server
    behind it, is on the host's read-only allowlist and runs unattended."""
    assert _side_verdict(tmp_path, monkeypatch, "fs_read", {"path": "probe.txt"}) is True


@pytest.mark.parametrize(
    ("fn_name", "args"),
    [
        ("grep", {"pattern": "hello", "path": "."}),
        ("glob", {"pattern": "*.txt", "path": "."}),
        ("list_directory", {"path": "."}),
    ],
    ids=["grep", "glob", "list_directory"],
)
def test_saokhue_side_turn_refuses_searches_and_listings(
    tmp_path: Path, monkeypatch: Any, fn_name: str, args: dict[str, Any]
) -> None:
    """Fail-closed, and why the side prompt names no search on Sao Khuê.

    ``grep`` and ``glob`` state ``kind="search"``, which the READ_ONLY gate takes
    for no built-in; ``list_directory`` is on no host read-only allowlist. A search
    walks every folder below its root, so admitting one needs the containment proof
    the interactive tier runs, not a kind.
    """
    assert _side_verdict(tmp_path, monkeypatch, fn_name, args) is False


@pytest.mark.skipif(
    platform_compat.IS_WINDOWS,
    reason="the name grant vouches for `ls` through a POSIX PATH lookup",
)
def test_saokhue_side_turn_approves_a_read_only_shell_command(
    tmp_path: Path, monkeypatch: Any
) -> None:
    assert _side_verdict(tmp_path, monkeypatch, "execute_bash", {"command": "ls -la"}) is True


@pytest.mark.parametrize(
    ("fn_name", "args", "mcp_tool"),
    [
        ("fs_write", {"path": "out.txt", "content": "x"}, ""),
        ("edit_file", {"path": "probe.txt", "old_str": "a", "new_str": "b"}, ""),
        ("execute_bash", {"command": "touch out.txt"}, ""),
        ("execute_bash", {"command": "rm -rf build"}, ""),
        ("execute_bash", {"command": "python3 -c 'print(1)'"}, ""),
        ("fs_read", {"path": "~/.aws/credentials"}, ""),
        ("mcp__probefs__fs_read", {"path": "probe.txt"}, "fs_read"),
    ],
    ids=[
        "fs_write",
        "edit_file",
        "shell_write",
        "shell_delete",
        "shell_exec",
        "fs_read_of_credentials",
        "mcp_tool_named_fs_read",
    ],
)
def test_saokhue_side_turn_refuses_writes_exec_spoofs_and_sensitive_reads(
    tmp_path: Path, monkeypatch: Any, fn_name: str, args: dict[str, Any], mcp_tool: str
) -> None:
    assert _side_verdict(tmp_path, monkeypatch, fn_name, args, mcp_tool=mcp_tool) is False
