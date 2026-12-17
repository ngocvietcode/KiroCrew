"""``/compact`` of ``saokhue-cli``: summarise a session's transcript in place.

An owner of :mod:`kiro_crew.acp.saokhue_server`; it never imports that facade.

A Chat Completions endpoint keeps no conversation, so the whole transcript is sent
on every call and the context only ever grows. ``/compact`` is the one way to bound
it: the transcript is rendered as text, the model is asked (with no tools) for a
summary, and the session's history is replaced by that summary. Nothing is replaced
until the summary has arrived, so a refused request, an empty answer or a Stop leaves
the conversation exactly as it was.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from typing import TYPE_CHECKING, Any

from kiro_crew.saokhue_cli.base import (
    METHOD_SESSION_UPDATE,
    STOP_REASON_CANCELLED,
    UPDATE_AGENT_MESSAGE_CHUNK,
)
from kiro_crew.saokhue_cli.turns import SaokhueSession, _estimate_messages_tokens

if TYPE_CHECKING:
    from kiro_crew.acp.saokhue_server import SaokhueAcpServer

#: What opens a prompt that is the command and not a message for the model.
_COMPACT_COMMAND = re.compile(r"/compact(?:\s+(?P<focus>.*))?", re.IGNORECASE | re.DOTALL)

#: Longest text kept of one message when the transcript is rendered for the summary.
_MAX_MESSAGE_CHARS = 6_000
#: Longest text kept of one tool result: output, not conversation, and the bulk of it.
_MAX_TOOL_RESULT_CHARS = 2_000
#: Longest transcript sent to be summarised (about 50k tokens at ~4 characters each).
#: A longer one loses its OLDEST messages first, which the summary already carried.
_TRANSCRIPT_BUDGET_CHARS = 200_000

#: First line of the user message a compacted history opens with.
SUMMARY_MARKER = "[Summary of the earlier conversation]"
#: The assistant turn after it, so the next user message keeps the roles alternating.
SUMMARY_ACK = (
    "Understood. I have the summary of our earlier conversation and will continue from it."
)

_SUMMARY_SYSTEM_PROMPT = (
    "You compress a conversation between a user and an AI assistant into a summary "
    "that lets the assistant carry on the work without the original messages. "
    "Do not call tools and do not continue the conversation; answer with the summary only."
)
_SUMMARY_REQUEST = (
    "Summarise the conversation above so the assistant can continue it. Write in the "
    "language the user wrote in. Cover, in this order:\n"
    "1. What the user asked for, and any preferences or constraints they set.\n"
    "2. What has been done: files read or changed, commands run, decisions made and why.\n"
    "3. What is still open: unfinished work, pending questions, the next step.\n"
    "4. Facts that must survive verbatim: paths, names, identifiers, numbers, error "
    "messages, configuration values.\n"
    "Be concise and complete; drop pleasantries and anything already resolved."
)


def compact_focus(content: Any) -> str | None:
    """The instructions after ``/compact`` when *content* is that command, else ``None``.

    The command is a prompt whose text opens with ``/compact`` (a bare ``/compact``
    gives ``""``). A prompt carrying an image, a different command and any text that
    only mentions the word are messages for the model.
    """
    if not isinstance(content, str):
        return None
    match = _COMPACT_COMMAND.fullmatch(content.strip())
    if match is None:
        return None
    return (match.group("focus") or "").strip()


def _text_of(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            str(part["text"])
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        images = sum(
            1 for part in content if isinstance(part, dict) and part.get("type") == "image_url"
        )
        if images:
            parts.append(f"[{images} image(s) not carried into the summary]")
        return "\n".join(parts)
    return ""


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}... [{len(text) - limit} more characters cut]"


def _render_message(message: dict[str, Any]) -> str:
    role = str(message.get("role") or "")
    if role == "tool":
        return f"[tool result] {_clip(_text_of(message), _MAX_TOOL_RESULT_CHARS)}"
    lines = []
    text = _text_of(message).strip()
    if text:
        lines.append(f"[{role}] {_clip(text, _MAX_MESSAGE_CHARS)}")
    calls = message.get("tool_calls")
    if isinstance(calls, list):
        for call in calls:
            fn = call.get("function") if isinstance(call, dict) else None
            if isinstance(fn, dict):
                arguments = _clip(str(fn.get("arguments") or ""), _MAX_TOOL_RESULT_CHARS)
                lines.append(f"[assistant tool call] {fn.get('name')}({arguments})")
    return "\n".join(lines)


def _is_summary(message: dict[str, Any]) -> bool:
    return message.get("role") == "user" and _text_of(message).startswith(SUMMARY_MARKER)


def render_transcript(messages: list[dict[str, Any]]) -> str:
    """*messages* as one text, so the request needs no tool schema to be valid.

    Tool calls and results are flattened into text: a transcript carrying them is
    refused by a gateway that is not also given the tools. A transcript over the
    budget loses its oldest messages, except a first message that is itself the
    summary of an earlier compaction, which is all that is left of what came before.
    """
    rendered = [line for line in (_render_message(m) for m in messages) if line]
    keep = 1 if messages and _is_summary(messages[0]) and rendered else 0
    omitted = 0
    while len(rendered) > keep + 1 and sum(len(r) + 1 for r in rendered) > _TRANSCRIPT_BUDGET_CHARS:
        del rendered[keep]
        omitted += 1
    if omitted:
        rendered.insert(keep, f"[{omitted} earlier message(s) omitted for length]")
    return "\n".join(rendered)


def summary_request(messages: list[dict[str, Any]], focus: str) -> list[dict[str, Any]]:
    """The Chat Completions messages that ask the model to summarise *messages*."""
    instruction = _SUMMARY_REQUEST
    if focus:
        instruction += f"\nPay particular attention to: {focus}"
    return [
        {"role": "system", "content": _SUMMARY_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"<conversation>\n{render_transcript(messages)}\n</conversation>\n\n{instruction}",
        },
    ]


def compacted_messages(summary: str) -> list[dict[str, Any]]:
    """The history a session holds after compaction: the summary and its acknowledgement."""
    return [
        {"role": "user", "content": f"{SUMMARY_MARKER}\n{summary.strip()}"},
        {"role": "assistant", "content": SUMMARY_ACK},
    ]


async def _notice(self: SaokhueAcpServer, session: SaokhueSession, text: str) -> None:
    """Say *text* as a message of its own, named like every chunk the model streams."""
    await self.send_notification(
        METHOD_SESSION_UPDATE,
        {
            "sessionId": session.session_id,
            "update": {
                "sessionUpdate": UPDATE_AGENT_MESSAGE_CHUNK,
                "messageId": uuid.uuid4().hex,
                "content": {"type": "text", "text": text},
            },
        },
    )


async def _compact_session(
    self: SaokhueAcpServer, session: SaokhueSession, focus: str
) -> dict[str, Any]:
    """Run ``/compact`` as one prompt turn and answer it like any other.

    The compaction finishes INSIDE this turn: the summary streams as the turn's reply,
    the session's history is replaced, and the turn ends ``end_turn`` with a
    ``usage_update`` whose ``used`` is the smaller context. There is no separate
    status to wait for (``ACP_BACKENDS_INLINE_COMPACTION``).
    """
    if not session.messages:
        await _notice(self, session, "Nothing to compact yet.")
        return await self._end_turn(session, used_tokens=context_tokens(session))

    before = len(session.messages)
    try:
        summary, _calls, in_tok, out_tok, c_read, c_write, cost = await self._stream_saokhue_turn(
            session, summary_request(session.messages, focus), []
        )
    except asyncio.CancelledError:
        return {"stopReason": STOP_REASON_CANCELLED}
    if session.cancelled:
        return {"stopReason": STOP_REASON_CANCELLED}
    if not summary.strip():
        raise RuntimeError(
            "The model returned an empty summary, so the conversation was left as it was."
        )

    session.messages[:] = compacted_messages(summary)
    self._save_transcript(session)
    await _notice(
        self, session, f"\n\nCompacted conversation history: {before} messages summarised."
    )
    return await self._end_turn(
        session,
        used_tokens=context_tokens(session),
        total_in=in_tok,
        total_out=out_tok,
        cache_read=c_read,
        cache_write=c_write,
        cost_usd=cost,
    )


def context_tokens(session: SaokhueSession) -> int:
    """What the next request will hold, estimated; the endpoint's own count replaces it.

    ~4 characters a token over the system prompt and the history. It under-counts the
    tool schemas, which only the endpoint knows the size of, and is read only until
    the next ordinary turn reports the real figure.
    """
    return _estimate_messages_tokens(
        [{"role": "system", "content": session.system_prompt}, *session.messages]
    )


__all__ = [
    "SUMMARY_ACK",
    "SUMMARY_MARKER",
    "_compact_session",
    "compact_focus",
    "compacted_messages",
    "context_tokens",
    "render_transcript",
    "summary_request",
]
