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
(each says the fix); run_studies with order (the names in the order they run: they may reach instront sorted
alphabetically); study_status(request, wait_s=40) until it ends. A study Bluehill's state does not allow now (no
sample open, a test running) ends incomplete with not_possible: tell the person what to do in Bluehill.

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
- left_changed in a result: what differs in Bluehill from before the request (instront changes nothing: the operator
  did, during the request): tell the person, word for word.
- compacted in an answer: those lists are evenly spaced items of longer ones (shown of how many, the first and the
  last among them; a read's count is readings_total, and the statistics in channels use every reading), the full
  data in the request's results on the instrument PC: never present them as every value, nor compute a result from
  them as if complete. A results table is never compacted.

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


TABLE_KEYS = ("columns", "formatted", "values", "specimens")    # a results table: its rows are specimens, not a series


def _compacted(out: dict) -> dict:
    """Long lists (a read's readings) cut to evenly spaced items, said in `compacted` (labt's compact); the full data
    stays in the request's folder and in the CLI's answer. A results table is kept whole: its rows are specimens and
    its last rows the statistics, which evenly spaced items would drop."""
    from lab_translator import compact
    if not isinstance(out, dict):
        return out
    kept = {}
    res = out.get("results")
    if isinstance(res, dict):
        res = dict(res)
        for name, r in res.items():
            if isinstance(r, dict) and any(k in r for k in TABLE_KEYS) and "readings" not in r:
                kept[name] = r
                res[name] = {}
        out = {**out, "results": res}
    f = api.STORE.find(out.get("request")) if out.get("request") else None
    new = compact.answer(out, full_in=str(f) if f else None)
    if kept:
        new["results"] = {**new["results"], **kept}
    return new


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
def validate_studies(studies: dict, order: list[str] | None = None) -> dict:
    """Static checks of {name: study}: {ok, studies: {name: {ok, kind, errors (each says the fix), estimate_s}},
    order, minutes, errors}. order: the names in the order they run (as run_studies')."""
    return api.validate_request(studies, order)


@tool
def instrument() -> dict:
    """The instrument now, read only: whether Bluehill can be reached, its state, whether a sample is open (and how
    many specimens are tested), each channel's value and unit, Bluehill's recent dialogs, and the request that holds
    it."""
    return api.instrument()


@tool
def run_studies(studies: dict, order: list[str] | None = None, wait_s: float = 40) -> dict:
    """Validate {name: study} and start the request in its own process; returns within wait_s (<= 45) with the
    request id and its progress (or awaiting_confirmation, or the refusal with every error). order: the names in the
    order they run; give it whenever the order matters: the names may reach instront sorted alphabetically, and
    without order they run as they arrive."""
    return _compacted(api.run_studies(studies, wait_s=min(float(wait_s), wait_cap(45)), by="chat", order=order))


@tool
def study_status(request: str, wait_s: float = 40) -> dict:
    """Progress (state, stage, study i of n) or, once it ended, each study's result and what was put back.
    awaiting_confirmation when the go-ahead waits. Waits up to wait_s (<= 50) for a change."""
    return _compacted(api.study_status(request, wait_s=min(float(wait_s), wait_cap(50))))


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
