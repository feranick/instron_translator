"""mcp_server.py: the MCP server: lets LLM-based tools run the Instron's studies.

Tools: study_format, validate_studies, instrument, run_studies, study_status, confirm, cancel, jobs.

Run:  instront-mcp            (stdio: what a chat app starts, also over SSH)
      instront-mcp --http 8780 [--host 127.0.0.1]
A facility session (`instront session`) serves the same tools to paired chats (labt).
"""
from __future__ import annotations

import argparse
import functools
import inspect

from . import api

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

INSTRUCTIONS = """instront runs studies on the Instron (Instron 68TM-50 universal testing frame, 50 kN), driven by
Bluehill Universal at its PC. This version reads only: live readings of Bluehill's channels (force, displacement,
strain, time) and the results tables of the sample the operator has open in Bluehill. It starts no test, moves nothing,
opens no sample and answers none of Bluehill's dialogs: those stay with the person at the frame, in Bluehill.

Only these tools reach the instrument. Never use scripts, shell commands, UI automation, Bluehill's API or its files
yourself: they bypass instront's checks and the operator. If no tool does it, say so; do not look for a way.

Workflow: study_format once; instrument (Bluehill's state, whether a sample is open, the channels with their units;
report its warnings, such as a dialog waiting in Bluehill); write {name: study}; validate_studies and fix every error
(each says the fix); run_studies; study_status(request, wait_s=40) until it ends. A study Bluehill's state does not
allow now (no sample open, a test running) ends incomplete with not_possible: tell the person what to do in Bluehill.

Reporting: what the tools returned, and nothing presented as more than that.
- Values in the unit Bluehill shows (returned with each value, e.g. KiloNewtons), as on Bluehill's screen; a
  conversion only beside it, never in its place.
- Results as Bluehill gives them (formatted: its first row the headings; values: unformatted): never recompute or
  round them into new results without saying so.
- A channel's or a study's error: Bluehill's own words, as returned. instront does not know their cause (Bluehill's
  event log may: an extensometer not connected, the frame disabled): do not guess one, and say it is not known.
- What to do in Bluehill: only what instront's answers say (a not_possible's text, a warning). Bluehill's menus, the
  method's procedure (balancing, zeroing, mounting) and its settings are not known to instront: anything you add is
  your suggestion, said as such, never as an instruction.

STOP: cancel, at once, whenever the person asks; never ask "are you sure" first.

Limits come from the profile a person reviewed; you cannot change them. On a shared facility PC (a session paired
through labt-client) the limits are this account's, set by the instrument's admin: a refusal says so and whom to
ask; never suggest a way around it."""

server = _Server("instront", instructions=INSTRUCTIONS)
USER_TOOLS = ("study_format", "validate_studies", "instrument", "run_studies", "study_status", "confirm", "cancel",
              "jobs")       # what a facility user's session serves (labt.sessions.MCPTools)


def _errors_said(fn):
    """A tool's failure with its text (SDK 2.x otherwise answers 'Error executing tool X' only)."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ToolError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ToolError(f"{fn.__name__} failed: {type(exc).__name__}: {exc}"[:2000]) from exc
    assert not inspect.iscoroutinefunction(fn)
    return wrapper


def tool(fn):
    return server.tool()(_errors_said(fn))


def wait_cap(limit: float) -> float:
    """In a facility session a tool answers within labt's TOOL_WAIT_S (labt-client gives up after 70 s)."""
    from lab_translator import sessions
    return min(limit, sessions.TOOL_WAIT_S) if sessions.active() is not None else limit


@tool
def study_format(kind: str = "") -> dict:
    """The study format (the kinds, their keys and an example of each), this account's limits, which kinds need a
    person's go-ahead, and instront's status. Optional kind (e.g. 'read' or 'read,results') returns only those
    kinds. Read it first."""
    return api.study_format(kind=kind or None)


@tool
def validate_studies(studies: dict) -> dict:
    """Static checks of {name: study}: {ok, studies: {name: {ok, kind, errors (each says the fix), estimate_s}},
    order, minutes, errors}."""
    return api.validate_request(studies)


@tool
def instrument() -> dict:
    """The instrument now, read only: whether Bluehill can be reached, its state, whether a sample is open (and how
    many specimens are tested), each channel's value and unit, Bluehill's recent dialogs, and the request that holds
    it."""
    return api.instrument()


MCP_READINGS_MAX = 30


def _compact_status(out: dict) -> dict:
    """Keep MCP tool responses lean: compact long `readings` arrays (>30 points) to evenly spaced samples while
    leaving `channels` statistics, `readings_total`, `results.json`, and `api.study_status()` untouched."""
    results = out.get("results")
    if not isinstance(results, dict):
        return out
    compacted = None
    for name, res in results.items():
        if isinstance(res, dict) and isinstance(res.get("readings"), list) and len(res["readings"]) > MCP_READINGS_MAX:
            if compacted is None:
                compacted = dict(results)
            rows = res["readings"]
            n = len(rows)
            idx = [round(i * (n - 1) / (MCP_READINGS_MAX - 1)) for i in range(MCP_READINGS_MAX)]
            compacted[name] = {**res, "readings": [rows[i] for i in idx], "readings_compacted": True,
                               "readings_shown": MCP_READINGS_MAX}
    return {**out, "results": compacted} if compacted is not None else out


@tool
def run_studies(studies: dict, wait_s: float = 40) -> dict:
    """Validate {name: study} and start the request in its own process; returns within wait_s (<= 45) with the
    request id and its progress (or awaiting_confirmation, or the refusal with every error)."""
    return _compact_status(api.run_studies(studies, wait_s=min(float(wait_s), wait_cap(45)), by="chat"))


@tool
def study_status(request: str, wait_s: float = 40) -> dict:
    """Progress (state, stage, study i of n) or, once it ended, each study's result and what was put back.
    awaiting_confirmation when the go-ahead waits. Waits up to wait_s (<= 50) for a change."""
    return _compact_status(api.study_status(request, wait_s=min(float(wait_s), wait_cap(50))))


@tool
def confirm(request: str, answer: str, question_id: str = "") -> dict:
    """The person's own answer (yes or no) to the go-ahead, only when awaiting_confirmation.answer_in lists the chat.
    Show the person the question word for word and call this only with the answer they gave: never answer for the
    person. In a facility session: this account's requests only."""
    return api.confirm(request, answer, question_id or None, by="chat")


@tool
def cancel(request: str) -> dict:
    """STOP a request: it stops at once, puts the set-up back and keeps what is done. No question first."""
    return api.cancel(request, by="the chat (cancel)")


@tool
def jobs() -> dict:
    """Recent requests (state, who, studies) and who holds the instrument."""
    return api.jobs()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="instront-mcp")
    ap.add_argument("--http", type=int, help="serve Streamable HTTP on this port instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    from .runner import LIFE
    LIFE.watch_exit()                           # the setup's request to end
    if a.http:
        server.settings.host, server.settings.port = a.host, a.http
        server.run(transport="streamable-http")
    else:
        LIFE.watch_parents()                    # over SSH: end with the connection that started it
        server.run()


if __name__ == "__main__":
    main()
