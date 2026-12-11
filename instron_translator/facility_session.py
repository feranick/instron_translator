"""facility_session.py: `instront session` on a facility PC: labt's session window with instront's part.

labt's window shows whose session it is, the line to pair a chat (with its QR code), End session, and instront's part
through `Panel`: the instrument now, the request with its go-ahead question (Yes / No) and STOP.
"""
from __future__ import annotations

from lab_translator import goahead
from lab_translator import requests as R

from . import api, instrument
from .facility import FAC, _holder, with_instructions

WHERE = "the session window at the PC"


class Panel:
    """What labt's session window shows of instront (labt.sessionui: view, stop, answer, close)."""

    def view(self) -> dict:
        try:
            st = instrument.connect().status()
            rows = [["the Instron", "reachable" if st.get("reachable") else f"not reachable: {st.get('why')}"]]
            if st.get("reachable"):
                rows.append(["Bluehill", f"{st.get('state')}; " + (f"sample open, {st.get('tested')} tested"
                                                                   if st.get("sample_open") else "no sample open")])
                rows += [[c["name"], f"{c['value']:.4g} {c['unit']}" if isinstance(c.get("value"), (int, float))
                          else f"- {c.get('unit') or ''}"] for c in st.get("channels", [])[:3]]
        except Exception as ex:  # noqa: BLE001
            rows = [["the Instron", f"not reachable: {ex}"]]
        out = {"rows": rows, "warnings": [], "request": {}}
        h = _holder()
        f = api.STORE.find(h["request"]) if h and h.get("request") else None
        if f:
            st, q = R.state(f), goahead.pending(f)
            out["request"] = {"request": h["request"], "question": (q or {}).get("text") or "",
                              "line": f"{h['request']} ({h.get('user') or '?'}): {st.get('state')} "
                                      f"{st.get('study') or ''}".strip(),
                              "can_answer": bool(q), "can_stop": True}
        return out

    def stop(self, request: str) -> None:
        api.cancel(request, by=WHERE)

    def answer(self, request: str, yes: bool) -> None:
        f = api.STORE.find(request)
        q = goahead.pending(f) if f else None
        if q:
            goahead.answer(f, q["id"], "yes" if yes else "no", "window")

    def close(self) -> None:
        pass


def main() -> int:
    from lab_translator import sessions, sessionui
    from .runner import LIFE
    if not FAC.active():
        print("instront session is for a facility PC: instront admin init first (an Administrator, once)")
        return 1
    LIFE.watch_exit()
    with_instructions()
    return sessionui.main(lambda: sessions.Session(FAC), Panel())
